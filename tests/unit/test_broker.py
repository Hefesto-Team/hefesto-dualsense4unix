from __future__ import annotations

import array
import errno
import os
from functools import partial
from pathlib import Path
from typing import Any
import pytest
from hefesto_dualsense4unix.integrations import cor_do_plastico as produto
from hefesto_dualsense4unix.integrations.cor_do_plastico import PedidoRecusadoError
from hefesto_dualsense4unix.integrations.cor_do_plastico import conferir_pedido
from hefesto_dualsense4unix.integrations.cor_do_plastico import ler_pelo_cabo
from hefesto_dualsense4unix.integrations.cor_do_plastico import montar_pedido
from hefesto_dualsense4unix.integrations.hidraw_broker_client import PORTA_BROKER
from hefesto_dualsense4unix.integrations.hidraw_broker_client import PORTA_DIRETA
from hefesto_dualsense4unix.integrations.hidraw_broker_client import NoAberto
from hefesto_dualsense4unix.integrations.hidraw_broker_client import PortaFechadaError
from hefesto_dualsense4unix.integrations.hidraw_broker_client import abrir_hidraw
import json
import stat
from hefesto_dualsense4unix.broker import hidraw_broker as hb
import contextlib
import struct
import time
from hefesto_dualsense4unix.core import evdev_reader as er
import shutil
import subprocess
from dataclasses import dataclass
from hefesto_dualsense4unix.broker.hidraw_broker import BrokerState
from hefesto_dualsense4unix.broker.hidraw_broker import FsAclOps
from hefesto_dualsense4unix.broker.hidraw_broker import StaleNodeError
from hefesto_dualsense4unix.broker.hidraw_broker import decode_acl_user_uids
from hefesto_dualsense4unix.broker.hidraw_broker import encode_access_acl
from hefesto_dualsense4unix.broker.hidraw_broker import fechar_todo_fisico
from hefesto_dualsense4unix.broker.hidraw_broker import reinicio_sem_abrir_pedido
from hefesto_dualsense4unix.broker.hidraw_broker import restore_all_physical
from hefesto_dualsense4unix.broker.hidraw_broker import validate_physical_input_node
import fcntl
import socket
import threading
from collections.abc import Callable
from hefesto_dualsense4unix.broker.hidraw_broker import Broker
from hefesto_dualsense4unix.integrations import hidraw_broker_client as hbc
from hefesto_dualsense4unix.utils.espera import prontos_para_ler
from hefesto_dualsense4unix.broker.hidraw_broker import MAX_LINE_BYTES
from hefesto_dualsense4unix.broker.hidraw_broker import peer_credentials
import tempfile
from collections.abc import Iterator
from hefesto_dualsense4unix.integrations import hidraw_broker_client as cliente_mod
from hefesto_dualsense4unix.integrations.hidraw_broker_client import HidrawBrokerClient
from tests.unit.apoio_o_broker_serve_quem_esta_na_frente import LogindFalso
import re
from types import SimpleNamespace
from hefesto_dualsense4unix.utils import maquina
from tests.unit import test_install_e_sistema as leitura
from hefesto_dualsense4unix.broker.hidraw_broker import VPAD_PHYS_PREFIX
from hefesto_dualsense4unix.broker.hidraw_broker import validate_external_node
import shlex
import sys
from hefesto_dualsense4unix.utils import identidade
from tests.unit import apoio_o_broker_esquece_o_controle_que_saiu as _mesa_de_mentira
from tests.unit.apoio_desligar_o_hefesto_devolve_o_controle_ao_linux import OS_SEIS
from tests.unit.apoio_desligar_o_hefesto_devolve_o_controle_ao_linux import Relogio
from tests.unit.apoio_desligar_o_hefesto_devolve_o_controle_ao_linux import _aberto_para_a_sessao
from tests.unit.apoio_desligar_o_hefesto_devolve_o_controle_ao_linux import _fechado
from tests.unit.apoio_desligar_o_hefesto_devolve_o_controle_ao_linux import _tudo_do_aparelho
from tests.unit.apoio_o_broker_esquece_o_controle_que_saiu import UID
from tests.unit.apoio_o_broker_esquece_o_controle_que_saiu import Mesa
from tests.unit.apoio_o_broker_esquece_o_controle_que_saiu import _retrato
from hefesto_dualsense4unix.core import backend_pydualsense as backend
from hefesto_dualsense4unix.integrations import hidraw_broker_client as cli
from types import ModuleType
import structlog.testing


SERIAL_FORJADO = "ZZ9Y02Q0000000000"


UNIQ = "aa:bb:cc:00:00:01"


HID_ID_DUALSENSE_NO_CABO = "0003:0000054C:00000CE6"


def sysfs_de_mentira(
    no: str = "hidraw9", hid_id: str = HID_ID_DUALSENSE_NO_CABO
) -> dict[str, Any]:
    uevent = (
        f"HID_ID={hid_id}\n"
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


@pytest.mark.parametrize(
    ("hid_id", "assinado"),
    [(HID_ID_DUALSENSE_NO_CABO, False), ("0005:0000054C:00000CE6", True)],
    ids=["cabo", "rádio"],
)
def test_a_cor_do_plastico_volta_do_aparelho_nos_dois_transportes(
    tmp_path: Path, hid_id: str, assinado: bool
) -> None:
    arquivo = tmp_path / "hidraw9"
    arquivo.write_bytes(b"")
    perguntar, _broker, aparelho = porta_do_broker(arquivo)

    cor = ler_pelo_cabo(UNIQ, **sysfs_de_mentira(hid_id=hid_id), perguntar=perguntar)

    assert cor is not None and cor.nome == "Cosmic Red", "identidade.cor_do_aparelho"
    assert len(aparelho.escritas) == 1
    assert any(aparelho.escritas[0][-4:]) is assinado, (
        "identidade.cor_do_aparelho: só o pedido do rádio leva a assinatura"
    )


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


NOME_DO_GAMEPAD = "Sony Interactive Entertainment DualSense Wireless Controller"


UID_B2 = 1000


DAEMON, TECLADO, STEAM, JOGO, LOGIND = 5000, 4242, 6100, 6200, 700


CABO, RADIO = ("0003", "0CE6"), ("0005", "0CE6")


CABO_EDGE, RADIO_EDGE = ("0003", "0DF2"), ("0005", "0DF2")


MODELOS = [CABO, RADIO, CABO_EDGE, RADIO_EDGE]


IDS_DOS_MODELOS = ["cabo", "radio", "cabo-edge", "radio-edge"]


DRIVER = "playstation"


class _Mundo:
    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz
        self.dev = raiz / "dev"
        self.dev_input = raiz / "dev-input"
        self.sys_hidraw = raiz / "hidraw"
        self.sys_input = raiz / "input"
        self.proc = raiz / "proc"
        self.drivers = raiz / "drivers"
        for pasta in (self.dev, self.dev_input, self.sys_hidraw, self.sys_input, self.proc,
                      self.drivers / DRIVER):
            pasta.mkdir(parents=True)
        self.aparelhos: dict[int, str] = {}
        self.renascidos: dict[str, str] = {}

    def fisico(self, n: int, bus: str, produto: str) -> str:
        id_hid = f"{bus}:054C:{produto}.000{n}"
        hid = self.raiz / "devices" / f"usb{n}" / id_hid
        entrada = hid / "input" / f"input{n}"
        entrada.mkdir(parents=True)
        (hid / "uevent").write_text(
            f"HID_ID={bus}:0000054C:0000{produto}\nHID_PHYS=usb-0000:00:14.0-{n}/input3\n"
            "HID_UNIQ=aa:bb:cc:00:00:0" + str(n) + "\n", encoding="ascii")
        (hid / "driver").symlink_to(self.drivers / DRIVER)
        (entrada / "name").write_text(NOME_DO_GAMEPAD + "\n", encoding="utf-8")
        classe = self.sys_hidraw / f"hidraw{n}"
        classe.mkdir()
        (classe / "device").symlink_to(hid)
        (classe / "dev").write_text("0:0\n", encoding="ascii")
        for nome in (f"event{n}", f"js{n}"):
            (entrada / nome).mkdir()
            (entrada / nome / "dev").write_text("0:0\n", encoding="ascii")
            (self.sys_input / nome).mkdir()
            (self.sys_input / nome / "dev").write_text("0:0\n", encoding="ascii")
            (self.dev_input / nome).write_bytes(b"")
        (self.dev / f"hidraw{n}").write_bytes(b"")
        self.aparelhos[n] = id_hid
        return str(self.dev / f"hidraw{n}")

    def renascer(self, n: int, numero: int) -> str:
        classe = self.sys_hidraw / f"hidraw{numero}"
        classe.mkdir()
        (classe / "device").symlink_to(self.raiz / "devices" / f"usb{n}" / self.aparelhos[n])
        (classe / "dev").write_text("0:0\n", encoding="ascii")
        (self.dev / f"hidraw{numero}").write_bytes(b"")
        self.renascidos[f"hidraw{numero}"] = self.aparelhos[n]
        return str(self.dev / f"hidraw{numero}")

    def abrir_a_sessao(self) -> None:
        for no in (*self.dev.iterdir(), *self.dev_input.iterdir()):
            no.chmod(0o660)

    def processo(self, pid: int, comm: str, *, uid: int = UID_B2) -> None:
        pasta = self.proc / str(pid)
        (pasta / "fd").mkdir(parents=True, exist_ok=True)
        campos = " ".join(["S", *["0"] * 18, "100", "0", "0"])
        (pasta / "stat").write_text(f"{pid} ({comm}) {campos}\n", encoding="ascii")
        (pasta / "status").write_text(
            f"Name:\t{comm}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n", encoding="ascii")
        (pasta / "comm").write_text(comm + "\n", encoding="utf-8")

    def segura(self, pid: int, fd: int, no: str) -> None:
        (self.proc / str(pid) / "fd" / str(fd)).symlink_to(no)

    def ev(self, n: int) -> str:
        return str(self.dev_input / f"event{n}")

    def vivos_de(self, pid: int) -> list[str]:
        vivos = {str(p) for p in (*self.dev.iterdir(), *self.dev_input.iterdir())}
        return [os.readlink(link) for link in (self.proc / str(pid) / "fd").iterdir()
                if os.readlink(link) in vivos]

    def aparelho_do_no(self, no: str) -> str | None:
        nome = os.path.basename(no)
        if nome in self.renascidos:
            return self.renascidos[nome]
        for n, aparelho in self.aparelhos.items():
            if nome in (f"hidraw{n}", f"event{n}", f"js{n}"):
                return aparelho
        return None


class _Ops(hb.FsAclOps):
    _e_char_device = staticmethod(stat.S_ISREG)

    def __init__(self, mundo: _Mundo) -> None:
        super().__init__(
            sys_class_hidraw=str(mundo.sys_hidraw), dev_input_root=str(mundo.dev_input),
            sys_class_input=str(mundo.sys_input), sys_class_bluetooth=str(mundo.raiz / "bt"),
            sys_bus_hid_drivers=str(mundo.drivers), proc_root=str(mundo.proc))
        self.mundo = mundo
        self.tomados: list[tuple[int, int]] = []
        self.revogados: list[tuple[int, int]] = []
        self.hidraw_revogados: list[tuple[int, int]] = []
        self.sem_hidiocrevoke: int | None = None
        self.soltos: list[str] = []
        self.presos: list[str] = []
        self.falha_do_unbind = False
        self.mesmo_numero = False
        self.pasta_das_marcas: Path | None = None
        self.marcas_no_unbind: list[list[str]] = []

    def _tomar_o_fd(self, pid: int, fd: int) -> int:  # type: ignore[override]
        self.tomados.append((pid, fd))
        return os.open(os.readlink(self.mundo.proc / str(pid) / "fd" / str(fd)), os.O_RDONLY)

    def _revogar_o_fd(self, fd: int) -> None:  # type: ignore[override]
        quem = self.tomados[-1]
        if quem in self.revogados:
            raise OSError(errno.ENODEV, os.strerror(errno.ENODEV))
        self.revogados.append(quem)

    def _revogar_o_hidraw(self, fd: int) -> None:  # type: ignore[override]
        if self.sem_hidiocrevoke is not None:
            raise OSError(self.sem_hidiocrevoke, os.strerror(self.sem_hidiocrevoke))
        quem = self.tomados[-1]
        if quem in self.hidraw_revogados:
            raise OSError(errno.ENODEV, os.strerror(errno.ENODEV))
        self.hidraw_revogados.append(quem)

    def _mesma_descricao(  # type: ignore[override]
        self, pid_a: int, fd_a: int, pid_b: int, fd_b: int
    ) -> bool:
        return False

    def is_exposed_to(self, node: str, uid: int | None) -> bool:
        return stat.S_IMODE(os.stat(node).st_mode) == 0o660

    def soltar_driver_hid(self, aparelho: str, driver: str) -> None:
        if self.falha_do_unbind:
            raise OSError(errno.EBUSY, os.strerror(errno.EBUSY))
        assert driver == DRIVER
        if self.pasta_das_marcas is not None:
            self.marcas_no_unbind.append(sorted(os.listdir(self.pasta_das_marcas)))
        self.soltos.append(aparelho)

    def prender_driver_hid(self, aparelho: str, driver: str) -> None:
        self.presos.append(aparelho)
        morto = self.mundo.raiz / "morto" / str(len(self.presos))
        morto.mkdir(parents=True)
        for pasta in self.mundo.proc.glob("*/fd"):
            for link in list(pasta.iterdir()):
                alvo = os.readlink(link)
                if self.mundo.aparelho_do_no(alvo) == aparelho:
                    if self.mesmo_numero:
                        de_quem = morto / f"{pasta.parent.name}-{link.name}"
                        de_quem.mkdir()
                        velho = de_quem / f"{os.path.basename(alvo)} (deleted)"
                        os.link(alvo, velho)
                    else:
                        velho = morto / os.path.basename(alvo)
                        velho.write_bytes(b"")
                    link.unlink()
                    link.symlink_to(velho)


class _Cena:
    def __init__(
        self, tmp_path: Path, fisicos: tuple[tuple[str, str], ...], *, fechado: bool = True
    ) -> None:
        self.mundo = _Mundo(tmp_path / "mundo")
        self.nos = [self.mundo.fisico(n, bus, produto)
                    for n, (bus, produto) in enumerate(fisicos, start=1)]
        self.ops = _Ops(self.mundo)
        self.marcas = tmp_path / "broker" / "renasce-fechado"
        self.ops.pasta_das_marcas = self.marcas
        self.diario: list[tuple[str, dict[str, object]]] = []
        self.agora = 1000.0
        m = self.mundo
        self.estado = hb.BrokerState(
            allowed_uid=UID_B2, ops=self.ops, dev_root=str(m.dev),
            dev_input_root=str(m.dev_input), sys_class_hidraw=str(m.sys_hidraw),
            sys_class_input=str(m.sys_input), sys_class_bluetooth=str(m.raiz / "bt"),
            no_nasce_fechado=fechado, log=lambda e, **c: self.diario.append((e, c)),
            sleep_fn=lambda _s: None, relogio=lambda: self.agora,
            validator=lambda no: os.path.basename(no) if os.path.dirname(no) == str(m.dev)
            else None,
            validator_entrada=lambda no: os.path.basename(no),
            pasta_do_renasce_fechado=str(self.marcas),
        )
        m.processo(DAEMON, "hefesto-dualsen")
        self.estado.lembrar_o_cliente(1, DAEMON)

    def o_servico_parado(self) -> None:
        self.mundo.abrir_a_sessao()
        self.estado.entregue = True

    def o_jogo_abre(self, n: int) -> None:
        m = self.mundo
        m.processo(STEAM, "steam")
        m.processo(JOGO, "winedevice.exe")
        m.segura(STEAM, 20 + n, self.nos[n - 1])
        m.segura(JOGO, 60 + n, self.nos[n - 1])

    def o_teclado_abre(self, n: int) -> None:
        self.mundo.processo(TECLADO, "cosmic-osk")
        self.mundo.segura(TECLADO, 30 + n, self.mundo.ev(n))

    def pedir(self, cmd: str, n: int | None = None, *, conn: int = 1) -> dict[str, object]:
        pedido: dict[str, object] = {"cmd": cmd}
        if n is not None:
            pedido["node"] = self.nos[n - 1]
        resposta, fd = self.estado.handle_line(conn, UID_B2, json.dumps(pedido).encode())
        if fd is not None:
            os.close(fd)
        return resposta

    def esconder(self, n: int, *, conn: int = 1) -> None:
        assert self.pedir("hide", n, conn=conn)["ok"] is True

    def marcadas(self) -> list[str]:
        return sorted(os.listdir(self.marcas))

    def linhas(self, evento: str) -> list[dict[str, object]]:
        return [c for e, c in self.diario if e == evento]


@pytest.mark.parametrize("modelo", MODELOS, ids=IDS_DOS_MODELOS)
def test_quem_abriu_o_hidraw_com_o_servico_parado_perde_o_no_quando_ele_volta(
    tmp_path: Path, modelo: tuple[str, str]
) -> None:
    cena = _Cena(tmp_path, (modelo,))
    cena.o_servico_parado()
    cena.o_jogo_abre(1)
    cena.o_teclado_abre(1)
    cena.esconder(1)
    assert sorted(cena.ops.hidraw_revogados) == [(STEAM, 21), (JOGO, 61)]
    assert cena.ops.revogados == [(TECLADO, 31)]
    assert cena.linhas("no_do_fisico_segurado") == []
    assert sorted(c["comm"] for c in cena.linhas("no_do_fisico_revogado")) == [
        "cosmic-osk", "steam", "winedevice.exe"]
    assert cena.ops.soltos == cena.ops.presos == [cena.mundo.aparelhos[1]]


@pytest.mark.parametrize("sem_o_ioctl", [errno.EINVAL, errno.ENOTTY], ids=["einval", "enotty"])
@pytest.mark.parametrize("modelo", MODELOS, ids=IDS_DOS_MODELOS)
def test_sem_o_ioctl_do_hidraw_o_aparelho_se_religa_e_o_descritor_velho_morre(
    tmp_path: Path, modelo: tuple[str, str], sem_o_ioctl: int
) -> None:
    cena = _Cena(tmp_path, (modelo,))
    cena.ops.sem_hidiocrevoke = sem_o_ioctl
    cena.o_servico_parado()
    cena.o_jogo_abre(1)
    cena.esconder(1)
    assert {c["motivo"] for c in cena.linhas("no_do_fisico_segurado")} == {"pede_religar"}
    assert cena.ops.soltos == cena.ops.presos == [cena.mundo.aparelhos[1]]
    assert cena.mundo.vivos_de(JOGO) == []
    assert cena.linhas("driver_hid_religado_apos_revogar") == [{"nodes": cena.nos[0]}]


def test_no_esconder_comum_o_religar_roda_com_o_servico_no_no_e_ele_reabre(
    tmp_path: Path,
) -> None:
    cena = _Cena(tmp_path, (RADIO,))
    m = cena.mundo
    m.segura(DAEMON, 10, cena.nos[0])
    m.segura(DAEMON, 11, m.ev(1))
    cena.o_jogo_abre(1)
    cena.esconder(1)
    assert sorted(cena.ops.hidraw_revogados) == [(STEAM, 21), (JOGO, 61)]
    assert all(pid != DAEMON for pid, _fd in cena.ops.tomados)
    assert cena.ops.soltos == [m.aparelhos[1]]
    assert cena.linhas("religar_adiado") == []
    assert m.vivos_de(DAEMON) == []
    assert m.vivos_de(JOGO) == []
    tomados = list(cena.ops.tomados)
    m.segura(DAEMON, 12, cena.nos[0])
    m.segura(DAEMON, 13, m.ev(1))
    cena.esconder(1)
    cena.agora += hb.JANELA_DO_RELIGAR_REVOGADO_S + 1
    for _volta in range(3):
        cena.estado._aplicar_entradas(cena.nos[0])
        cena.esconder(1)
    assert cena.ops.tomados == tomados
    assert cena.ops.soltos == [m.aparelhos[1]]
    assert cena.linhas("religar_adiado") == []
    assert cena.linhas("driver_hid_religado_apos_revogar") == [{"nodes": cena.nos[0]}]
    assert cena.nos[0] in cena.estado.hidden


def test_o_evento_revogado_religa_uma_vez_so_dentro_da_janela(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO,))
    cena.o_teclado_abre(1)
    cena.esconder(1)
    assert cena.ops.soltos == [cena.mundo.aparelhos[1]]
    cena.mundo.processo(TECLADO + 1, "cosmic-osk")
    cena.mundo.segura(TECLADO + 1, 33, cena.mundo.ev(1))
    cena.agora += hb.JANELA_DO_RELIGAR_REVOGADO_S - 1
    cena.esconder(1)
    cena.ops.sem_hidiocrevoke = errno.ENOTTY
    cena.mundo.processo(JOGO, "winedevice.exe")
    cena.mundo.segura(JOGO, 61, cena.nos[0])
    for _volta in range(3):
        cena.estado._aplicar_entradas(cena.nos[0])
    assert cena.ops.soltos == [cena.mundo.aparelhos[1]]
    assert cena.linhas("religar_adiado") == [{"node": cena.nos[0], "motivo": "janela"}]
    cena.agora += 2
    cena.estado._aplicar_entradas(cena.nos[0])
    assert cena.ops.soltos == [cena.mundo.aparelhos[1]] * 2


def test_o_unbind_que_falha_conta_como_a_vez_da_janela(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO,))
    cena.ops.sem_hidiocrevoke = errno.EINVAL
    cena.ops.falha_do_unbind = True
    cena.o_jogo_abre(1)
    cena.esconder(1)
    for _volta in range(3):
        cena.estado._aplicar_entradas(cena.nos[0])
    assert len(cena.linhas("religar_falhou")) == 1
    assert len(cena.linhas("religar_adiado")) == 1


@pytest.mark.parametrize("parado", [True, False], ids=["volta-do-servico", "esconder-comum"])
def test_sem_ninguem_de_fora_nada_se_toma_nem_se_religa(tmp_path: Path, parado: bool) -> None:
    cena = _Cena(tmp_path, (CABO, RADIO, CABO_EDGE, RADIO_EDGE))
    if parado:
        cena.o_servico_parado()
    m = cena.mundo
    m.processo(LOGIND, "systemd-logind", uid=0)
    for n in range(1, 5):
        m.segura(DAEMON, 10 + n, cena.nos[n - 1])
        m.segura(LOGIND, 40 + n, m.ev(n))
    for n in range(1, 5):
        cena.esconder(n)
    assert cena.ops.tomados == []
    assert cena.ops.soltos == []
    assert cena.linhas("religar_adiado") == []


def test_na_mesa_de_quatro_so_o_aparelho_de_quem_abriu_antes_se_religa(
    tmp_path: Path,
) -> None:
    cena = _Cena(tmp_path, (CABO, RADIO, CABO_EDGE, RADIO_EDGE))
    m = cena.mundo
    cena.o_servico_parado()
    m.processo(LOGIND, "systemd-logind", uid=0)
    m.processo(STEAM, "steam")
    m.processo(JOGO, "winedevice.exe")
    for n in range(1, 5):
        m.segura(DAEMON, 10 + n, cena.nos[n - 1])
        m.segura(LOGIND, 40 + n, cena.nos[n - 1])
    for n in (2, 4):
        m.segura(JOGO, 60 + n, cena.nos[n - 1])
    for n in range(1, 5):
        cena.esconder(n)
    assert sorted(cena.ops.hidraw_revogados) == [(JOGO, 62), (JOGO, 64)]
    assert {pid for pid, _fd in cena.ops.tomados} == {JOGO}
    assert sorted(cena.ops.soltos) == sorted(m.aparelhos[n] for n in (2, 4))


def test_o_no_que_renasce_com_outro_numero_nao_religa_de_novo_na_janela(
    tmp_path: Path,
) -> None:
    cena = _Cena(tmp_path, (RADIO,))
    m = cena.mundo
    m.segura(DAEMON, 10, cena.nos[0])
    cena.o_jogo_abre(1)
    cena.esconder(1)
    assert cena.ops.soltos == [m.aparelhos[1]]
    renascido = m.renascer(1, 9)
    cena.nos.append(renascido)
    m.segura(DAEMON, 12, renascido)
    m.processo(STEAM + 1, "steam")
    m.segura(STEAM + 1, 29, renascido)
    for _volta in range(3):
        cena.esconder(2)
    assert (STEAM + 1, 29) in cena.ops.hidraw_revogados
    assert all(pid != DAEMON for pid, _fd in cena.ops.tomados)
    assert cena.ops.soltos == [m.aparelhos[1]]
    assert cena.linhas("religar_adiado") == [{"node": renascido, "motivo": "janela"}]
    assert cena.linhas("driver_hid_religado_apos_revogar") == [{"nodes": cena.nos[0]}]


@pytest.mark.parametrize("erro", [errno.EPERM, errno.EBADF, errno.EACCES],
                         ids=["eperm", "ebadf", "eacces"])
def test_o_hidraw_que_o_kernel_recusa_por_outro_motivo_nao_conta_como_revogado(
    tmp_path: Path, erro: int
) -> None:
    cena = _Cena(tmp_path, (CABO,))
    cena.ops.sem_hidiocrevoke = erro
    cena.o_servico_parado()
    cena.o_jogo_abre(1)
    cena.esconder(1)
    motivo = f"falhou_{errno.errorcode[erro]}"
    assert {c["motivo"] for c in cena.linhas("no_do_fisico_segurado")} == {motivo}
    assert cena.linhas("no_do_fisico_revogado") == []
    assert cena.ops.soltos == []


def test_o_broker_e_o_root_no_hidraw_nunca_se_tomam_nem_religam(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (RADIO,))
    m = cena.mundo
    cena.o_servico_parado()
    m.processo(os.getpid(), "hefesto-hidraw-")
    m.processo(LOGIND, "systemd-logind", uid=0)
    m.segura(os.getpid(), 9, cena.nos[0])
    m.segura(LOGIND, 41, cena.nos[0])
    m.segura(DAEMON, 10, cena.nos[0])
    cena.esconder(1)
    assert cena.ops.tomados == []
    assert cena.ops.soltos == []
    assert cena.linhas("no_do_fisico_segurado") == []


def test_o_no_que_renasce_com_o_mesmo_numero_nao_religa_nem_depois_da_janela(
    tmp_path: Path,
) -> None:
    cena = _Cena(tmp_path, (CABO,))
    m = cena.mundo
    cena.ops.sem_hidiocrevoke = errno.ENOTTY
    cena.ops.mesmo_numero = True
    m.segura(DAEMON, 10, cena.nos[0])
    cena.o_jogo_abre(1)
    cena.esconder(1)
    assert cena.ops.soltos == [m.aparelhos[1]]
    assert m.vivos_de(JOGO) == m.vivos_de(STEAM) == []
    cena.agora += hb.JANELA_DO_RELIGAR_REVOGADO_S + 1
    m.segura(DAEMON, 12, cena.nos[0])
    for _volta in range(3):
        cena.esconder(1)
    assert cena.ops.soltos == cena.ops.presos == [m.aparelhos[1]]
    assert cena.linhas("religar_adiado") == cena.linhas("religar_falhou") == []


@pytest.mark.parametrize("modelo", MODELOS, ids=IDS_DOS_MODELOS)
def test_o_jogo_que_le_o_controle_real_pelo_js_perde_o_no_pelo_religar(
    tmp_path: Path, modelo: tuple[str, str]
) -> None:
    cena = _Cena(tmp_path, (modelo,))
    m = cena.mundo
    cena.o_servico_parado()
    m.processo(JOGO, "game.exe")
    m.segura(JOGO, 7, str(m.dev_input / "js1"))
    cena.esconder(1)
    assert {c["motivo"] for c in cena.linhas("no_do_fisico_segurado")} == {"pede_religar"}
    assert cena.ops.soltos == cena.ops.presos == [m.aparelhos[1]]
    assert m.vivos_de(JOGO) == []


def test_o_hidiocrevoke_e_o_ioctl_do_kernel() -> None:
    ioc_iow_h_0x0d_int = (1 << 30) | (4 << 16) | (ord("H") << 8) | 0x0D
    assert ioc_iow_h_0x0d_int == hb.HIDIOCREVOKE


@pytest.mark.parametrize("fechado", [True, False], ids=["no-fechado", "no-aberto"])
@pytest.mark.parametrize("modelo", MODELOS, ids=IDS_DOS_MODELOS)
def test_o_aparelho_escondido_tem_a_marca_do_renasce_fechado_ate_o_ultimo_soltar(
    tmp_path: Path, modelo: tuple[str, str], fechado: bool
) -> None:
    cena = _Cena(tmp_path, (modelo,), fechado=fechado)
    aparelho = cena.mundo.aparelhos[1]
    assert cena.marcadas() == []
    cena.esconder(1)
    assert cena.marcadas() == [aparelho]
    assert stat.S_IMODE((cena.marcas / aparelho).stat().st_mode) == 0o600
    cena.esconder(1, conn=2)
    assert cena.pedir("restore", 1)["ok"] is True
    assert cena.marcadas() == [aparelho]
    cena.esconder(1)
    cena.estado.on_conn_closed(2)
    assert cena.marcadas() == [aparelho]
    cena.estado.on_conn_closed(1)
    assert cena.marcadas() == []
    assert cena.nos[0] not in cena.estado.hidden


@pytest.mark.parametrize("modelo", MODELOS, ids=IDS_DOS_MODELOS)
def test_o_religar_solta_o_driver_com_a_marca_ja_posta(
    tmp_path: Path, modelo: tuple[str, str]
) -> None:
    cena = _Cena(tmp_path, (modelo,), fechado=False)
    cena.ops.sem_hidiocrevoke = errno.ENOTTY
    cena.o_servico_parado()
    cena.o_jogo_abre(1)
    cena.esconder(1)
    aparelho = cena.mundo.aparelhos[1]
    assert cena.ops.soltos == [aparelho]
    assert cena.ops.marcas_no_unbind == [[aparelho]]
    assert cena.marcadas() == [aparelho]


def test_dois_aparelhos_cada_um_com_a_sua_marca(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO, RADIO_EDGE, RADIO, CABO_EDGE))
    m = cena.mundo
    cena.esconder(1)
    cena.esconder(2)
    assert cena.marcadas() == sorted([m.aparelhos[1], m.aparelhos[2]])
    assert cena.pedir("restore", 1)["ok"] is True
    assert cena.marcadas() == [m.aparelhos[2]]
    cena.esconder(3)
    cena.esconder(4)
    assert cena.pedir("restore_all")["ok"] is True
    assert cena.marcadas() == []


def test_o_aparelho_que_saiu_leva_a_marca_e_o_fim_do_broker_tira_todas(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (RADIO, CABO_EDGE))
    m = cena.mundo
    cena.esconder(1)
    cena.esconder(2)
    (m.sys_hidraw / "hidraw1" / "device").unlink()
    (m.sys_hidraw / "hidraw1" / "dev").unlink()
    (m.sys_hidraw / "hidraw1").rmdir()
    assert cena.pedir("ping")["ok"] is True
    assert cena.marcadas() == [m.aparelhos[2]]
    assert cena.linhas("lease_do_aparelho_que_saiu")[0]["node"] == cena.nos[0]
    cena.estado.restore_everything()
    assert cena.marcadas() == []


def test_o_inicio_do_broker_esvazia_as_marcas_de_uma_queda(tmp_path: Path) -> None:
    pasta = tmp_path / "broker" / "renasce-fechado"
    pasta.mkdir(parents=True)
    (pasta / "0005:054C:0CE6.0007").write_bytes(b"")
    cena = _Cena(tmp_path, (RADIO,))
    assert cena.marcadas() == []
    cena.esconder(1)
    assert cena.marcadas() == [cena.mundo.aparelhos[1]]


def test_o_aparelho_fora_do_formato_nao_vira_arquivo(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (RADIO,))
    m = cena.mundo
    estranho = m.raiz / "devices" / "usb1" / "nao-e-um-aparelho"
    estranho.mkdir()
    classe = m.sys_hidraw / "hidraw1" / "device"
    classe.unlink()
    classe.symlink_to(estranho)
    cena.esconder(1)
    cena.estado._acertar_as_marcas(mais=frozenset({"..", "0005:054C:0CE6.0001/x"}))
    assert cena.marcadas() == []
    assert list(m.raiz.parent.glob("broker/*")) == [cena.marcas]


def test_o_no_exposto_nao_tem_marca_ate_a_exposicao_acabar(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO_EDGE,), fechado=False)
    aparelho = cena.mundo.aparelhos[1]
    assert cena.pedir("expose", 1, conn=2)["ok"] is True
    cena.esconder(1)
    assert cena.estado.hidden and cena.marcadas() == []
    assert cena.pedir("unexpose", 1, conn=2)["ok"] is True
    assert cena.marcadas() == [aparelho]


def _renascer_com_outro_numero(cena: _Cena, n: int, numero: int) -> Path:
    m = cena.mundo
    for nome in ("device", "dev"):
        (m.sys_hidraw / f"hidraw{n}" / nome).unlink()
    (m.sys_hidraw / f"hidraw{n}").rmdir()
    (m.dev / f"hidraw{n}").unlink()
    novo = Path(m.renascer(n, numero))
    novo.chmod(0o600)
    for nome in (f"event{n}", f"js{n}"):
        (m.dev_input / nome).chmod(0o600)
    return novo


@pytest.mark.parametrize("solta", ["conexao-cai", "restore-do-velho"])
@pytest.mark.parametrize("fechado", [True, False], ids=["no-fechado", "no-aberto"])
@pytest.mark.parametrize("modelo", MODELOS, ids=IDS_DOS_MODELOS)
def test_o_no_que_renasceu_com_outro_numero_segue_fechado_ate_o_servico_soltar(
    tmp_path: Path, modelo: tuple[str, str], fechado: bool, solta: str
) -> None:
    cena = _Cena(tmp_path, (modelo, CABO_EDGE), fechado=fechado)
    m = cena.mundo
    cena.esconder(1)
    cena.esconder(2)
    novo = _renascer_com_outro_numero(cena, 1, 9)
    for _ in range(3):
        cena.agora += 3600.0
        assert cena.pedir("ping")["ok"] is True
        cena.estado.on_conn_closed(7)
    assert cena.nos[0] in cena.estado.podados_by_conn[1]
    assert cena.marcadas() == sorted([m.aparelhos[1], m.aparelhos[2]])
    assert stat.S_IMODE(novo.stat().st_mode) == 0o600
    if solta == "conexao-cai":
        cena.estado.on_conn_closed(1)
        assert cena.marcadas() == []
    else:
        assert cena.pedir("restore", 1)["ok"] is True
        assert cena.marcadas() == [m.aparelhos[2]]
    esperado = 0o600 if fechado else 0o660
    for no in (novo, m.dev_input / "event1"):
        assert stat.S_IMODE(no.stat().st_mode) == esperado, no


def test_o_aparelho_podado_que_saiu_de_vez_leva_a_marca(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (RADIO,), fechado=False)
    cena.esconder(1)
    novo = _renascer_com_outro_numero(cena, 1, 9)
    assert cena.pedir("ping")["ok"] is True
    assert cena.marcadas() == [cena.mundo.aparelhos[1]]
    cena.nos.append(str(novo))
    cena.esconder(2)
    for nome in ("device", "dev"):
        (cena.mundo.sys_hidraw / "hidraw9" / nome).unlink()
    (cena.mundo.sys_hidraw / "hidraw9").rmdir()
    assert cena.pedir("ping")["ok"] is True
    assert cena.marcadas() == []


@pytest.mark.parametrize("modelo", MODELOS, ids=IDS_DOS_MODELOS)
def test_sem_disco_para_a_marca_o_esconder_e_o_religar_seguem(
    tmp_path: Path, modelo: tuple[str, str]
) -> None:
    (tmp_path / "broker").mkdir()
    (tmp_path / "broker" / "renasce-fechado").write_bytes(b"")
    cena = _Cena(tmp_path, (modelo,), fechado=False)
    cena.ops.pasta_das_marcas = None
    cena.ops.sem_hidiocrevoke = errno.ENOTTY
    cena.o_servico_parado()
    cena.o_jogo_abre(1)
    cena.esconder(1)
    aparelho = cena.mundo.aparelhos[1]
    assert cena.ops.soltos == [aparelho]
    assert cena.linhas("marca_do_renasce_falhou")[0]["aparelho"] == aparelho
    assert cena.linhas("marcas_do_renasce_ilegiveis")
    assert cena.pedir("restore", 1)["ok"] is True
    cena.estado.restore_everything()


@pytest.mark.parametrize("pedido", [False, True], ids=["parada", "reinicio-pedido"])
def test_o_execstoppost_tira_as_marcas_que_a_queda_deixou(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pedido: bool
) -> None:
    pasta = tmp_path / "renasce-fechado"
    pasta.mkdir()
    (pasta / "0005:054C:0CE6.0007").write_bytes(b"")
    monkeypatch.setattr(hb, "PASTA_DO_RENASCE_FECHADO", str(pasta))
    monkeypatch.setattr(hb, "EXTERNOS_PATH", str(tmp_path / "externos"))
    monkeypatch.setattr(hb, "restore_all_physical", lambda **_kw: [])
    monkeypatch.setattr(hb, "reinicio_sem_abrir_pedido", lambda *a, **k: pedido)
    monkeypatch.setenv(hb.ALLOWED_UID_ENV, str(UID_B2))
    assert hb.main(["--restore-all-and-exit"]) == 0
    assert sorted(os.listdir(pasta)) == (["0005:054C:0CE6.0007"] if pedido else [])


evdev = pytest.importorskip("evdev")


NO_TOUCHPAD = "/dev/input/event9029"


NO_GAMEPAD = "/dev/input/event9027"


NO_TECLADO = "/dev/input/event9003"


_FORMATO_DO_EVENTO = "llHHi"


def _evento(tipo: int, codigo: int, valor: int) -> bytes:
    return struct.pack(_FORMATO_DO_EVENTO, 0, 0, tipo, codigo, valor)


def _uniq_do_no(no: str) -> str:
    base = Path(no).name
    final = "07" if base == Path(NO_TOUCHPAD).name else f"{int(base[5:]) % 100:02d}"
    return f"e8:47:3a:00:00:{final}"


def _sysfs(raiz: Path, no: str, *, vendor: str, product: str, nome: str, teclas: str) -> None:
    base = Path(no).name
    dev = raiz / base / "device"
    (dev / "id").mkdir(parents=True)
    (dev / "id" / "vendor").write_text(vendor + "\n", encoding="ascii")
    (dev / "id" / "product").write_text(product + "\n", encoding="ascii")
    (dev / "id" / "bustype").write_text("0005\n", encoding="ascii")
    (dev / "name").write_text(nome + "\n", encoding="utf-8")
    (dev / "uniq").write_text(_uniq_do_no(no) + "\n", encoding="ascii")
    (dev / "capabilities").mkdir()
    (dev / "capabilities" / "key").write_text(teclas + "\n", encoding="ascii")


_TECLAS_DO_GAMEPAD = "7fdb000000000000 0 0 0 0"


_TECLAS_DO_TOUCHPAD = "e520 10000 0 0 0 0"


class _Recusa:
    def __init__(self, fechados: set[str]) -> None:
        self.fechados = fechados
        self.tentativas: list[str] = []

    def __call__(self, caminho: str) -> Any:
        self.tentativas.append(caminho)
        if caminho in self.fechados:
            raise PermissionError(13, "Permission denied", caminho)
        raise FileNotFoundError(2, "No such file or directory", caminho)


class _Broker:
    def __init__(self, servidos: set[str]) -> None:
        self.servidos = servidos
        self.pedidos: list[str] = []
        self.escritas: dict[str, int] = {}
        self.caminho_do_fd: dict[int, str] = {}

    def __call__(self, caminho: str) -> int | None:
        self.pedidos.append(caminho)
        if caminho not in self.servidos:
            return None
        leitura, escrita = os.pipe()
        self.escritas[caminho] = escrita
        self.caminho_do_fd[leitura] = caminho
        return leitura

    def fechar(self) -> None:
        for fd in self.escritas.values():
            with contextlib.suppress(OSError):
                os.close(fd)


@pytest.fixture
def mesa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    raiz = tmp_path / "sys-class-input"
    _sysfs(raiz, NO_TOUCHPAD, vendor="054c", product="0ce6",
           nome="DualSense Wireless Controller Touchpad", teclas=_TECLAS_DO_TOUCHPAD)
    _sysfs(raiz, NO_GAMEPAD, vendor="054c", product="0ce6",
           nome="DualSense Wireless Controller", teclas=_TECLAS_DO_GAMEPAD)
    _sysfs(raiz, NO_TECLADO, vendor="3554", product="fa09",
           nome="CX 2.4G Wireless Receiver Keyboard", teclas="1 0 0 0")
    monkeypatch.setattr(er, "SYS_CLASS_INPUT", str(raiz))

    recusa = _Recusa({NO_TOUCHPAD, NO_GAMEPAD, NO_TECLADO})
    monkeypatch.setattr("evdev.InputDevice.__init__", lambda self, dev: recusa(str(dev)))
    broker = _Broker({NO_TOUCHPAD, NO_GAMEPAD})
    monkeypatch.setattr(er, "_ABRIDOR_DO_BROKER", broker)

    from evdev import _input

    def _devinfo(fd: int) -> tuple[Any, ...]:
        return (0x0005, 0x054C, 0x0CE6, 0x8111, "DualSense Wireless Controller Touchpad",
                "", _uniq_do_no(broker.caminho_do_fd.get(fd, NO_TOUCHPAD)))

    monkeypatch.setattr(_input, "ioctl_devinfo", _devinfo)
    monkeypatch.setattr(_input, "ioctl_EVIOCGVERSION", lambda fd: 0x010001)
    monkeypatch.setattr(_input, "ioctl_capabilities", lambda fd: {})
    monkeypatch.setattr(_input, "ioctl_EVIOCGEFFECTS", lambda fd: 0)
    yield broker, recusa
    broker.fechar()


class TestAPortaDoNoFechado:
    def test_o_no_fechado_abre_pelo_broker(self, mesa: Any) -> None:
        broker, _ = mesa
        dev = er.abrir_input_device(NO_TOUCHPAD)
        try:
            assert broker.pedidos == [NO_TOUCHPAD]
            assert dev.path == NO_TOUCHPAD
            assert dev.info.vendor == 0x054C and dev.info.product == 0x0CE6
            assert dev.uniq == "e8:47:3a:00:00:07"
            assert os.get_blocking(dev.fd) is False
        finally:
            dev.close()

    def test_no_que_nao_e_dualsense_nunca_vai_ao_broker(self, mesa: Any) -> None:
        broker, _ = mesa
        with pytest.raises(PermissionError):
            er.abrir_input_device(NO_TECLADO)
        assert broker.pedidos == []

    def test_broker_que_recusa_devolve_a_permissao_negada(
        self, mesa: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        broker, _ = mesa
        broker.servidos.clear()
        with pytest.raises(PermissionError):
            er.abrir_input_device(NO_TOUCHPAD)
        assert broker.pedidos == [NO_TOUCHPAD]

    def test_o_filtro_do_chamador_poupa_o_broker(self, mesa: Any) -> None:
        broker, _ = mesa
        with pytest.raises(PermissionError):
            er.abrir_input_device(NO_TOUCHPAD, pede_ao_broker=lambda _c: False)
        assert broker.pedidos == []

    def test_no_aberto_nem_consulta_o_broker(
        self, mesa: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        broker, _ = mesa
        aberto = object()
        monkeypatch.setattr("evdev.InputDevice", lambda _c: aberto)
        assert er.abrir_input_device(NO_TOUCHPAD) is aberto
        assert broker.pedidos == []


def _list_devices_da_biblioteca(pasta: Path) -> list[str]:
    return [str(c) for c in sorted(pasta.glob("event*")) if os.access(c, os.R_OK | os.W_OK)]


@pytest.fixture
def dev_input(mesa: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, str]:
    if os.geteuid() == 0:  # pragma: no cover
        pytest.skip("como root todo nó abre")
    broker, recusa = mesa
    pasta = tmp_path / "dev-input"
    pasta.mkdir()
    caminhos: dict[str, str] = {}
    for no, modo in ((NO_GAMEPAD, 0o000), (NO_TOUCHPAD, 0o000), (NO_TECLADO, 0o660)):
        arquivo = pasta / Path(no).name
        arquivo.write_text("", encoding="ascii")
        arquivo.chmod(modo)
        caminhos[no] = str(arquivo)
    monkeypatch.setattr(er, "DEV_INPUT_DIR", str(pasta))
    monkeypatch.setattr("evdev.list_devices", lambda: _list_devices_da_biblioteca(pasta))
    socket_do_broker = tmp_path / "broker.sock"
    socket_do_broker.write_text("", encoding="ascii")
    monkeypatch.setenv("HEFESTO_BROKER_SOCKET", str(socket_do_broker))
    fisicos = {caminhos[NO_GAMEPAD], caminhos[NO_TOUCHPAD]}
    recusa.fechados |= fisicos
    broker.servidos |= fisicos
    return caminhos


class TestADescobertaAchaOFisicoFechado:

    def test_o_touchpad_fechado_entra_no_mapa(
        self, mesa: Any, dev_input: dict[str, str]
    ) -> None:
        broker, recusa = mesa
        mapa = er.discover_dualsense_touchpad_evdevs()
        assert list(mapa.values()) == [Path(dev_input[NO_TOUCHPAD])]
        assert broker.pedidos == []
        assert recusa.tentativas == [], "a descoberta tentou abrir um nó"

    def test_o_gamepad_fechado_entra_na_descoberta(
        self, mesa: Any, dev_input: dict[str, str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        broker, recusa = mesa
        from evdev import ecodes

        monkeypatch.setattr(
            "evdev._input.ioctl_capabilities",
            lambda fd: {ecodes.EV_KEY: [ecodes.BTN_SOUTH], ecodes.EV_ABS: []},
        )
        achados = er.discover_gamepads(com_sysfs=False)
        assert [g.evdev_path for g in achados] == [dev_input[NO_GAMEPAD]]
        assert [g.identidade for g in achados] == ["e8473a000027"]
        assert broker.pedidos == []
        assert recusa.tentativas == [], "a descoberta tentou abrir um nó"

    def test_o_gamepad_de_endereco_ilegivel_segue_pelo_broker(
        self, mesa: Any, dev_input: dict[str, str], monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        broker, _ = mesa
        from evdev import ecodes

        monkeypatch.setattr(
            "evdev._input.ioctl_capabilities",
            lambda fd: {ecodes.EV_KEY: [ecodes.BTN_SOUTH], ecodes.EV_ABS: []},
        )
        (tmp_path / "sys-class-input" / Path(NO_GAMEPAD).name / "device" / "uniq").unlink()
        achados = er.discover_gamepads(com_sysfs=False)
        assert [g.evdev_path for g in achados] == [dev_input[NO_GAMEPAD]]
        assert [g.identidade for g in achados] == ["e8473a000027"]
        assert broker.pedidos == [dev_input[NO_GAMEPAD]]

    def test_os_dois_do_radio_entram_cada_um_no_seu(
        self, mesa: Any, dev_input: dict[str, str], tmp_path: Path
    ) -> None:
        broker, recusa = mesa
        segundo = "/dev/input/event9031"
        _sysfs(tmp_path / "sys-class-input", segundo, vendor="054c", product="0ce6",
               nome="DualSense Wireless Controller Touchpad", teclas=_TECLAS_DO_TOUCHPAD)
        arquivo = tmp_path / "dev-input" / Path(segundo).name
        arquivo.write_text("", encoding="ascii")
        arquivo.chmod(0o000)
        recusa.fechados.add(str(arquivo))
        broker.servidos.add(str(arquivo))

        mapa = er.discover_dualsense_touchpad_evdevs()
        assert mapa == {
            "e8473a000007": Path(dev_input[NO_TOUCHPAD]),
            "e8473a000031": Path(str(arquivo)),
        }
        assert broker.pedidos == [], "a descoberta pediu ao broker o nó de outro controle"

    def test_sem_broker_o_no_fechado_fica_de_fora(
        self, mesa: Any, dev_input: dict[str, str], monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        broker, _ = mesa
        monkeypatch.setenv("HEFESTO_BROKER_SOCKET", str(tmp_path / "nao-ha.sock"))
        assert er.discover_dualsense_touchpad_evdevs() == {}
        assert broker.pedidos == []


class TestOCartaoDoTouchpadNaoFicaCego:
    def test_o_leitor_le_o_dedo_pelo_fd_do_broker(self, mesa: Any) -> None:
        broker, _ = mesa
        from evdev import ecodes

        leitor = er.TouchpadReader(device_path=Path(NO_TOUCHPAD), acumular_movimento=False)
        assert leitor.start()
        try:
            prazo = time.monotonic() + 3.0
            while NO_TOUCHPAD not in broker.escritas and time.monotonic() < prazo:
                time.sleep(0.02)
            assert NO_TOUCHPAD in broker.escritas, "o leitor nunca pediu o fd ao broker"
            os.write(
                broker.escritas[NO_TOUCHPAD],
                _evento(ecodes.EV_ABS, ecodes.ABS_X, 1500)
                + _evento(ecodes.EV_ABS, ecodes.ABS_Y, 300)
                + _evento(ecodes.EV_KEY, ecodes.BTN_TOUCH, 1)
                + _evento(ecodes.EV_SYN, ecodes.SYN_REPORT, 0),
            )
            prazo = time.monotonic() + 3.0
            estado = leitor.touch_state()
            while not estado.touching and time.monotonic() < prazo:
                time.sleep(0.02)
                estado = leitor.touch_state()
            assert estado.touching is True
            assert (estado.x, estado.y) == (1500, 300)
        finally:
            leitor.stop()


class TestONativoPedeOsQuatro:
    def test_o_pedido_do_modo_nativo_leva_os_nos_de_entrada(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.daemon import lifecycle as mod
        import hefesto_dualsense4unix.integrations.hidraw_broker_client as cli

        pedidos: list[tuple[str, str, bool]] = []

        class Cliente:
            def expor(self, no: str, *, entradas: bool = False) -> bool:
                pedidos.append(("expor", no, entradas))
                return True

            def desexpor(self, no: str) -> bool:
                pedidos.append(("desexpor", no, False))
                return True

        class Controller:
            def nos_hidraw_por_uniq(self) -> dict[str, str]:
                return {
                    "aabbcc000001": "/dev/hidraw3",
                    "aabbcc000002": "/dev/hidraw4",
                    "aabbcc000003": "/dev/hidraw7",
                    "aabbcc000004": "/dev/hidraw8",
                }

        monkeypatch.setattr(cli, "broker_client_for", lambda _d: Cliente())
        monkeypatch.setattr(cli, "broker_call_nonblocking", lambda _d, chamada: chamada())
        daemon = mod.Daemon.__new__(mod.Daemon)
        daemon.controller = Controller()  # type: ignore[assignment]
        daemon._exposicao_do_modo_nativo(True)
        daemon._exposicao_do_modo_nativo(False)
        nos = ["/dev/hidraw3", "/dev/hidraw4", "/dev/hidraw7", "/dev/hidraw8"]
        assert pedidos == [("expor", no, True) for no in nos] + [
            ("desexpor", no, False) for no in nos
        ]

    def test_o_payload_so_leva_o_campo_quando_e_verdade(self) -> None:
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            HidrawBrokerClient,
        )

        enviados: list[dict[str, Any]] = []

        class Cliente(HidrawBrokerClient):
            def _request(self, payload: dict[str, Any]) -> dict[str, Any] | None:
                enviados.append(dict(payload))
                return {"ok": True, "state": "exposed"}

        c = Cliente(socket_path="/nao/existe")
        c.expor("/dev/hidraw3")
        c.expor("/dev/hidraw3", entradas=True)
        assert enviados[0] == {"cmd": "expose", "node": "/dev/hidraw3"}
        assert enviados[1] == {"cmd": "expose", "node": "/dev/hidraw3", "entradas": True}
        assert len(enviados) == 2

    def test_a_reafirmacao_pergunta_aos_nos_de_entrada_tambem(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        from hefesto_dualsense4unix.daemon import lifecycle as mod
        import hefesto_dualsense4unix.integrations.hidraw_broker_client as cli

        hidraw = tmp_path / "hidraw3"
        hidraw.write_text("", encoding="ascii")
        entrada = tmp_path / "event27"
        entrada.write_text("", encoding="ascii")
        monkeypatch.setattr(cli, "nos_de_entrada_do_hidraw", lambda _no: [str(entrada)])
        assert mod.Daemon._no_de_fisico_esta_aberto(str(hidraw)) is True
        entrada.chmod(0o000)
        try:
            if os.access(entrada, os.R_OK):  # pragma: no cover
                pytest.skip("como root o chmod não fecha nada")
            assert mod.Daemon._no_de_fisico_esta_aberto(str(hidraw)) is False
        finally:
            entrada.chmod(0o600)


class TestOsNosDeEntradaDoHidraw:
    def test_o_mesmo_criterio_do_broker(self, tmp_path: Path) -> None:
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            nos_de_entrada_do_hidraw,
        )

        hid = tmp_path / "devices" / "0005:054C:0CE6.0006"
        for pasta, nome, filhos in (
            ("input45", "DualSense Wireless Controller", ("event27", "js1")),
            ("input46", "DualSense Wireless Controller Motion Sensors", ("event28", "js2")),
            ("input47", "DualSense Wireless Controller Touchpad", ("event29",)),
        ):
            d = hid / "input" / pasta
            d.mkdir(parents=True)
            (d / "name").write_text(nome + "\n", encoding="utf-8")
            for filho in filhos:
                (d / filho).mkdir()
        classe = tmp_path / "class"
        (classe / "hidraw5").mkdir(parents=True)
        (classe / "hidraw5" / "device").symlink_to(hid)
        nos = nos_de_entrada_do_hidraw(
            "/dev/hidraw5", sys_class_hidraw=str(classe), dev_input_root="/dev/input"
        )
        assert sorted(nos) == [
            "/dev/input/event27", "/dev/input/event28", "/dev/input/event29", "/dev/input/js1",
        ]


RAIZ = Path(__file__).resolve().parents[2]


REGRA_72 = RAIZ / "assets" / "72-hefesto-touchpad-motion-uaccess.rules"


REGRA_73 = RAIZ / "assets" / "73-hefesto-ps5-controller.rules"


TRANSFORMA = RAIZ / "scripts" / "regra_do_no_aberta.sh"


DOCTOR = RAIZ / "scripts" / "doctor.sh"


TESTE_DA_MARCA = 'TEST=="/run/hefesto-hidraw-broker/renasce-fechado/$id"'


UID_B4 = os.getuid()


MAC_DO_CONTROLE = "e8:47:3a:00:00:07"


MAC_DO_ADAPTADOR = "aa:bb:cc:00:00:01"


def _linhas_de_codigo(caminho: Path) -> list[str]:
    return [
        ln.strip()
        for ln in caminho.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.lstrip().startswith("#")
    ]


class TestARegraFechaOsNosDeEntrada:


    @staticmethod
    def _abrir(origem: Path, destino: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(TRANSFORMA), str(origem), str(destino)],
            capture_output=True,
            text=True,
            check=False,
        )

    @pytest.mark.parametrize("regra", [REGRA_72, REGRA_73], ids=["72", "73"])
    def test_a_regra_fecha_o_no_do_aparelho_marcado_depois_das_que_abrem(
        self, regra: Path
    ) -> None:
        linhas = _linhas_de_codigo(regra)
        da_marca = [i for i, ln in enumerate(linhas) if TESTE_DA_MARCA in ln]
        kernels: list[str] = []
        for i in da_marca:
            marca = linhas[i]
            dela = marca.split('KERNELS=="', 1)[1].split('"', 1)[0].split("|")
            kernels += dela
            assert 'MODE:="0600", OWNER:="root", GROUP:="root", TAG-="uaccess"' in marca
            do_cabo = all(k.startswith("0003:") for k in dela)
            assert do_cabo or all(k.startswith("0005:") for k in dela), marca
            for termo in ('DEVPATH!="/devices/virtual/*"', 'ENV{HEFESTO_PAD_USB}!="1"'):
                assert (termo in marca) == do_cabo, marca
        assert sorted(kernels) == sorted(
            f"{bus}:054C:{produto}.*" for bus in ("0003", "0005") for produto in ("0CE6", "0DF2")
        )
        que_mudam_o_modo = [i for i, ln in enumerate(linhas) if "MODE" in ln and "hidg" not in ln]
        assert min(da_marca) > max(set(que_mudam_o_modo) - set(da_marca))

    @pytest.mark.parametrize("aberta", [False, True], ids=["fechada", "aberta"])
    def test_o_hidraw_marcado_nasce_fechado_e_o_pad_virtual_nao(
        self, tmp_path: Path, aberta: bool
    ) -> None:
        from tests.unit import apoio_o_fisico_nasce_escondido_em_qualquer_maquina as udev

        texto = REGRA_73.read_text(encoding="utf-8")
        if aberta:
            assert self._abrir(REGRA_73, tmp_path / "73.rules").returncode == 0
            texto = (tmp_path / "73.rules").read_text(encoding="utf-8")
        raiz = udev.montar(tmp_path / "raiz", conteudo_da_regra=texto)
        marca = TESTE_DA_MARCA.split('"')[1]

        def no(devpath: str, hid: str, *pais: udev.Elo) -> udev.Aparelho:
            return udev.Aparelho(f"{devpath}/{hid}/hidraw/hidraw7",
                                 [udev.Elo(hid, "hid", "playstation"), *pais])

        def reais() -> dict[str, udev.Aparelho]:
            return {
                "cabo": udev.pelo_cabo("0ce6"),
                "cabo-edge": udev.pelo_cabo("0df2"),
                "radio": no("/devices/pci0000:00/0000:00:14.0/usb1/1-7/1-7:1.0/bluetooth/"
                            "hci0/hci0:256", "0005:054C:0CE6.0007"),
                "radio-uhid": no("/devices/virtual/misc/uhid", "0005:054C:0CE6.0008"),
                "radio-uhid-edge": no("/devices/virtual/misc/uhid", "0005:054C:0DF2.0009"),
            }
        for nome, ap in reais().items():
            fechado, motivo = udev._fechado(udev.rodar(ap, raiz, existentes={marca}))
            assert fechado, f"{nome}: {motivo}"
        virtuais = {
            "uhid": no("/devices/virtual/misc/uhid", "0003:054C:0CE6.000A"),
            "vhci": udev.Aparelho(
                "/devices/platform/vhci_hcd.0/usb9/9-1/9-1:1.3/0003:054C:0CE6.000B/hidraw/hidraw8",
                [udev.Elo("0003:054C:0CE6.000B", "hid", "playstation"),
                 udev.Elo("9-1:1.3", "usb", "usbhid"),
                 udev.Elo("9-1", "usb", "usb", {"idVendor": "054c", "idProduct": "0ce6",
                                                "serial": "hefesto-pad-1"})]),
        }
        for nome, ap in virtuais.items():
            assert not udev._fechado(udev.rodar(ap, raiz, existentes={marca}))[0], nome
        if aberta:
            for nome, ap in reais().items():
                assert not udev._fechado(udev.rodar(ap, raiz))[0], nome

    def test_quem_le_a_regra_fechada_nao_conta_a_linha_da_marca(self) -> None:
        for leitor in (DOCTOR, RAIZ / "uninstall.sh", TRANSFORMA):
            linhas = leitor.read_text(encoding="utf-8").splitlines()
            for i, ln in enumerate(linhas):
                if ln.lstrip().startswith("#") or "/renasce-fechado/" in ln:
                    continue
                if """'TAG-="uaccess"'""" in ln or """'MODE:="0600"'""" in ln:
                    janela = "\n".join(linhas[max(0, i - 2):i + 1])
                    assert "/renasce-fechado/" in janela, f"{leitor.name}:{i + 1}: {ln}"

    @pytest.mark.parametrize("regra", [REGRA_72, REGRA_73], ids=["72", "73"])
    def test_a_variante_aberta_sai_do_mesmo_script_e_guarda_a_linha_da_marca(
        self, tmp_path: Path, regra: Path
    ) -> None:
        destino = tmp_path / "aberta.rules"
        r = self._abrir(regra, destino)
        assert r.returncode == 0, r.stderr
        aberta = _linhas_de_codigo(destino)
        fechadas = [ln for ln in aberta if 'TAG-="uaccess"' in ln]
        assert fechadas == [ln for ln in _linhas_de_codigo(regra) if TESTE_DA_MARCA in ln]
        do_fisico = [ln for ln in aberta if "054C:0CE6" in ln and "DEVPATH==" not in ln
                     and TESTE_DA_MARCA not in ln]
        do_fisico += [ln for ln in aberta if 'idProduct}=="0ce6"' in ln]
        assert len(do_fisico) == 2
        for ln in do_fisico:
            assert 'MODE="0660"' in ln and 'TAG+="uaccess"' in ln, ln
        doctor = subprocess.run(
            ["bash", "-c", f'source <(sed -n "/^_regra_do_no_e_a_aberta()/,/^}}/p" "{DOCTOR}")'
             ' && _regra_do_no_e_a_aberta "$1" && ! _regra_do_no_e_a_aberta "$2"',
             "-", str(destino), str(regra)],
            capture_output=True, text=True, check=False,
        )
        assert doctor.returncode == 0, doctor.stderr

    def test_o_roteiro_recusa_a_linha_fechada_sem_a_marca(self, tmp_path: Path) -> None:
        origem = tmp_path / "73.rules"
        texto = REGRA_73.read_text(encoding="utf-8")
        origem.write_text(texto + 'KERNEL=="hidraw*", TAG-="uaccess", MODE:="0600"\n',
                          encoding="utf-8")
        destino = tmp_path / "aberta.rules"
        r = self._abrir(origem, destino)
        assert r.returncode == 1
        assert not destino.exists()

    @pytest.mark.skipif(shutil.which("udevadm") is None, reason="sem udevadm")
    def test_o_udev_aceita_as_regras_e_as_variantes_abertas(self, tmp_path: Path) -> None:
        arquivos = [REGRA_72, REGRA_73]
        for regra in (REGRA_72, REGRA_73):
            destino = tmp_path / f"aberta-{regra.name}"
            assert self._abrir(regra, destino).returncode == 0
            arquivos.append(destino)
        r = subprocess.run(["udevadm", "verify", *map(str, arquivos)],
                           capture_output=True, text=True, check=False)
        if "Unknown command verb" in r.stderr or "unrecognized" in r.stderr:
            pytest.skip("udevadm sem o verify")
        assert r.returncode == 0, r.stdout + r.stderr


@dataclass
class MesaB4:
    raiz: Path
    sys_hidraw: Path
    sys_input: Path
    dev: Path
    dev_input: Path
    bluetooth: Path

    def ops(self) -> _OpsDeArquivo:
        return _OpsDeArquivo(
            sys_class_hidraw=str(self.sys_hidraw),
            dev_input_root=str(self.dev_input),
            sys_class_input=str(self.sys_input),
            sys_class_bluetooth=str(self.bluetooth),
        )


class _OpsDeArquivo(FsAclOps):
    _e_char_device = staticmethod(stat.S_ISREG)
    input_id: tuple[int, int, int, int] = (0x0005, 0x054C, 0x0CE6, 0x8111)

    def _ler_input_id(self, fd: int) -> tuple[int, int, int, int]:
        return self.input_id


_INPUTS_DO_DUALSENSE = (
    ("input45", "DualSense Wireless Controller", ("event27", "js1")),
    ("input46", "DualSense Wireless Controller Motion Sensors", ("event28", "js2")),
    ("input47", "DualSense Wireless Controller Touchpad", ("event29",)),
    ("input48", "DualSense Wireless Controller Headset Jack", ("event30",)),
)


def _montar(
    tmp_path: Path,
    *,
    hid: str = "0005:054C:0CE6.0006",
    sob_uhid: bool = True,
    extra: str = f"HID_PHYS={MAC_DO_ADAPTADOR}\nHID_UNIQ={MAC_DO_CONTROLE}\n",
    base: str = "hidraw5",
    inputs: tuple[tuple[str, str, tuple[str, ...]], ...] = _INPUTS_DO_DUALSENSE,
) -> MesaB4:
    mesa = MesaB4(
        raiz=tmp_path,
        sys_hidraw=tmp_path / "sys" / "class" / "hidraw",
        sys_input=tmp_path / "sys" / "class" / "input",
        dev=tmp_path / "dev",
        dev_input=tmp_path / "dev" / "input",
        bluetooth=tmp_path / "sys" / "class" / "bluetooth-que-nao-existe",
    )
    for pasta in (mesa.sys_hidraw, mesa.sys_input, mesa.dev_input):
        pasta.mkdir(parents=True, exist_ok=True)
    topo = (
        tmp_path / "sys" / "devices" / "virtual" / "misc" / "uhid"
        if sob_uhid
        else tmp_path / "sys" / "devices" / "pci0000:00" / "usb1" / "1-4" / "1-4:1.3"
    )
    hid_dir = topo / hid
    hid_dir.mkdir(parents=True)
    bus, vendor, produto = hid[:4], hid[5:9], hid[10:14]
    (hid_dir / "uevent").write_text(
        f"DRIVER=playstation\nHID_ID={bus}:0000{vendor}:0000{produto}\nHID_NAME=x\n{extra}",
        encoding="ascii",
    )
    (mesa.sys_hidraw / base).mkdir()
    (mesa.sys_hidraw / base / "dev").write_text("0:0\n", encoding="ascii")
    (mesa.sys_hidraw / base / "device").symlink_to(hid_dir)
    (mesa.dev / base).write_text("", encoding="ascii")
    for pasta_input, nome, filhos in inputs:
        d = hid_dir / "input" / pasta_input
        d.mkdir(parents=True)
        (d / "name").write_text(nome + "\n", encoding="utf-8")
        (d / "device").symlink_to(hid_dir)
        for filho in filhos:
            (d / filho).mkdir()
            (d / filho / "dev").write_text("0:0\n", encoding="ascii")
            (d / filho / "device").symlink_to(d)
            (mesa.sys_input / filho).symlink_to(d / filho)
            no = mesa.dev_input / filho
            no.write_text("", encoding="ascii")
            no.chmod(0o660)
    return mesa


def _modo(caminho: Path) -> int:
    return stat.S_IMODE(caminho.stat().st_mode)


def _acl_do(caminho: Path) -> set[int]:
    try:
        return decode_acl_user_uids(os.getxattr(caminho, "system.posix_acl_access"))
    except OSError:
        return set()


@pytest.fixture
def acl_funciona(tmp_path: Path) -> None:
    sonda = tmp_path / "sonda-de-acl"
    sonda.write_text("", encoding="ascii")
    try:
        os.setxattr(sonda, "system.posix_acl_access", encode_access_acl(UID_B4))
    except OSError as exc:  # pragma: no cover
        pytest.skip(f"o fs de teste não guarda ACL POSIX: {exc}")
    finally:
        sonda.unlink()


class TestOsNosDeEntradaDoAparelho:
    def test_acha_os_quatro_eventos_e_o_joystick_mas_nao_o_js_do_movimento(
        self, tmp_path: Path
    ) -> None:
        mesa = _montar(tmp_path)
        nos = [no for no, _ in mesa.ops().entradas_do_no("hidraw5")]
        nomes = sorted(Path(no).name for no in nos)
        assert nomes == ["event27", "event28", "event29", "event30", "js1"]

    def test_pelo_cabo_tambem(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path, hid="0003:054C:0CE6.0008", sob_uhid=False, extra="")
        assert len(mesa.ops().entradas_do_no("hidraw5")) == 5

    def test_o_vpad_nao_tem_nos_de_entrada_para_o_broker(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path, hid="0003:054C:0DF2.001C", sob_uhid=True, extra="")
        assert mesa.ops().entradas_do_no("hidraw5") == []

    def test_nome_reciclado_para_um_teclado_nao_devolve_nada(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path, hid="0005:3554:FA09.0002", extra="HID_PHYS=x\n")
        assert mesa.ops().entradas_do_no("hidraw5") == []

    def test_fechar_e_abrir_de_verdade(self, tmp_path: Path, acl_funciona: None) -> None:
        mesa = _montar(tmp_path)
        ops = mesa.ops()
        gamepad = mesa.dev_input / "event27"
        os.setxattr(gamepad, "system.posix_acl_access", encode_access_acl(UID_B4))

        mudados, falhos = ops.fechar_entradas("hidraw5")

        assert falhos == []
        assert sorted(Path(n).name for n in mudados) == [
            "event27", "event28", "event29", "event30", "js1",
        ]
        for nome in ("event27", "event28", "event29", "event30", "js1"):
            assert _modo(mesa.dev_input / nome) == 0o600, nome
            assert _acl_do(mesa.dev_input / nome) == set(), nome
        assert _modo(mesa.dev_input / "js2") == 0o660, "o js do movimento é da regra 80"
        assert ops.entradas_abertas("hidraw5") == []

        assert ops.fechar_entradas("hidraw5") == ([], [])

        mudados, falhos = ops.abrir_entradas("hidraw5", UID_B4)
        assert falhos == []
        assert len(mudados) == 5
        assert _modo(gamepad) == 0o660
        assert UID_B4 in _acl_do(gamepad)
        assert ops.entradas_fechadas_para("hidraw5", UID_B4) == []
        assert ops.abrir_entradas("hidraw5", UID_B4) == ([], [])

    def test_um_0600_com_acl_velha_conta_como_fechado(
        self, tmp_path: Path, acl_funciona: None
    ) -> None:
        mesa = _montar(tmp_path)
        no = mesa.dev_input / "event29"
        os.setxattr(no, "system.posix_acl_access", encode_access_acl(UID_B4))
        no.chmod(0o600)
        abertas = mesa.ops().entradas_abertas("hidraw5")
        assert str(no) not in abertas


class TestOValidadorDoNoDeEntrada:
    @staticmethod
    def _stat_de_char(caminho: str) -> Any:
        from types import SimpleNamespace

        os.stat(caminho)
        return SimpleNamespace(st_mode=stat.S_IFCHR | 0o600, st_rdev=os.makedev(0, 0))

    def _valida(self, mesa: MesaB4, no: str) -> str | None:
        return validate_physical_input_node(
            no,
            dev_input_root=str(mesa.dev_input),
            sys_class_input=str(mesa.sys_input),
            sys_class_bluetooth=str(mesa.bluetooth),
            stat_fn=self._stat_de_char,
            lstat_fn=self._stat_de_char,
        )

    def test_o_fisico_pelo_radio_passa(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path)
        assert self._valida(mesa, f"{mesa.dev_input}/event29") == "event29"

    def test_o_fisico_pelo_cabo_passa(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path, hid="0003:054C:0CE6.0008", sob_uhid=False, extra="")
        assert self._valida(mesa, f"{mesa.dev_input}/event27") == "event27"

    def test_o_vpad_e_recusado_pela_topologia(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path, hid="0003:054C:0DF2.001C", extra="")
        assert self._valida(mesa, f"{mesa.dev_input}/event27") is None

    def test_o_vpad_e_recusado_pelas_marcas(self, tmp_path: Path) -> None:
        mesa = _montar(
            tmp_path,
            hid="0005:054C:0CE6.0006",
            extra="HID_PHYS=hefesto-vpad\nHID_UNIQ=02:fe:00:00:00:01\n",
        )
        assert self._valida(mesa, f"{mesa.dev_input}/event27") is None

    def test_js_nunca_e_servido(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path)
        assert self._valida(mesa, f"{mesa.dev_input}/js1") is None

    def test_caminho_torto_e_recusado(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path)
        assert self._valida(mesa, f"{mesa.dev_input}/../input/event27") is None
        assert self._valida(mesa, "/dev/hidraw5") is None

    def test_rdev_que_nao_casa_e_recusado(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path)
        (mesa.sys_input / "event27" / "dev").write_text("13:91\n", encoding="ascii")
        assert self._valida(mesa, f"{mesa.dev_input}/event27") is None


class TestOOpenDoNoDeEntrada:
    def test_serve_o_fd_do_fisico(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path)
        fd = mesa.ops().open_entrada(f"{mesa.dev_input}/event29", "event29")
        try:
            assert fd >= 0
        finally:
            os.close(fd)

    def test_o_eviocgid_de_outro_aparelho_e_recusado(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path)
        ops = mesa.ops()
        ops.input_id = (0x0005, 0x3554, 0xFA09, 1)
        with pytest.raises(StaleNodeError):
            ops.open_entrada(f"{mesa.dev_input}/event29", "event29")

    def test_o_vpad_pelo_cabo_e_recusado_mesmo_com_o_eviocgid_certo(
        self, tmp_path: Path
    ) -> None:
        mesa = _montar(tmp_path, hid="0003:054C:0DF2.001C", extra="HID_PHYS=hefesto-vpad\n")
        ops = mesa.ops()
        ops.input_id = (0x0003, 0x054C, 0x0DF2, 1)
        with pytest.raises(StaleNodeError):
            ops.open_entrada(f"{mesa.dev_input}/event27", "event27")

    def test_rdev_trocado_depois_de_validar_e_recusado(self, tmp_path: Path) -> None:
        mesa = _montar(tmp_path)
        (mesa.sys_input / "event29" / "dev").write_text("13:77\n", encoding="ascii")
        with pytest.raises(StaleNodeError):
            mesa.ops().open_entrada(f"{mesa.dev_input}/event29", "event29")


class OpsComEntradas:
    def __init__(self, *, entradas_abertas: bool = True) -> None:
        self.chamadas: list[tuple[Any, ...]] = []
        self.fechados: set[str] = set()
        self._abertas: dict[str, bool] = {}
        self._inicial = entradas_abertas
        self.fds: list[int] = []

    def _nos(self, base: str) -> list[str]:
        return [f"/dev/input/event-de-{base}"]

    def hide(self, node: str, base: str) -> None:
        self.chamadas.append(("hide", node))
        self.fechados.add(node)

    def restore(self, node: str, base: str, uid: int) -> None:
        self.chamadas.append(("restore", node))
        self.fechados.discard(node)

    def is_exposed_to(self, node: str, uid: int) -> bool:
        return node not in self.fechados

    def open_node(self, node: str, base: str) -> int:  # pragma: no cover
        raise AssertionError("o open do hidraw não pertence a esta suíte")

    def aberta(self, base: str) -> bool:
        return self._abertas.get(base, self._inicial)

    def fechar_entradas(self, base: str) -> tuple[list[str], list[str]]:
        self.chamadas.append(("fechar_entradas", base))
        antes = self.aberta(base)
        self._abertas[base] = False
        return (self._nos(base) if antes else [], [])

    def abrir_entradas(self, base: str, uid: int) -> tuple[list[str], list[str]]:
        self.chamadas.append(("abrir_entradas", base))
        antes = self.aberta(base)
        self._abertas[base] = True
        return ([] if antes else self._nos(base), [])

    def entradas_abertas(self, base: str) -> list[str]:
        return self._nos(base) if self.aberta(base) else []

    def entradas_fechadas_para(self, base: str, uid: int) -> list[str]:
        return [] if self.aberta(base) else self._nos(base)

    def open_entrada(self, node: str, base: str) -> int:
        self.chamadas.append(("open_entrada", node, base))
        fd = os.open(os.devnull, os.O_RDONLY | os.O_CLOEXEC)
        self.fds.append(fd)
        return fd


def _validador(node: str) -> str | None:
    base = node.rsplit("/", 1)[-1]
    return base if base in {"hidraw3", "hidraw7"} else None


def _validador_de_entrada(node: str) -> str | None:
    base = node.rsplit("/", 1)[-1]
    return base if base in {"event27", "event29"} else None


def _estado(**kw: Any) -> tuple[BrokerState, OpsComEntradas, list[tuple[Any, ...]]]:
    ops = kw.pop("ops", OpsComEntradas())
    diario: list[tuple[Any, ...]] = []
    st = BrokerState(
        allowed_uid=UID_B4,
        ops=ops,
        validator=_validador,
        validator_entrada=_validador_de_entrada,
        dev_root="/dev",
        dev_input_root="/dev/input",
        log=lambda evento, **campos: diario.append((evento, campos)),
        sleep_fn=lambda _s: None,
        **kw,
    )
    return st, ops, diario


def _pede_b4(st: BrokerState, conn: int, payload: dict[str, Any]) -> dict[str, Any]:
    resposta, fd = st.handle_line(conn, UID_B4, json.dumps(payload).encode())
    if fd is not None:
        os.close(fd)
    return dict(resposta)


class TestAsEntradasSeguemALease:
    def test_o_hide_fecha_os_nos_de_entrada(self) -> None:
        st, ops, diario = _estado(no_nasce_fechado=True)
        assert _pede_b4(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})["ok"]
        assert not ops.aberta("hidraw3")
        transicao = {"node": "/dev/hidraw3", "nos": "/dev/input/event-de-hidraw3"}
        assert ("entradas_fechadas", transicao) in diario

    def test_a_exposicao_transitoria_nao_abre_os_nos_de_entrada(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        resposta = _pede_b4(st, 1, {"cmd": "expose", "node": "/dev/hidraw3"})
        assert resposta["state"] == "exposed"
        assert "/dev/hidraw3" not in ops.fechados
        assert not ops.aberta("hidraw3")

    def test_so_o_pedido_do_nativo_devolve_os_quatro(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        _pede_b4(st, 1, {"cmd": "expose", "node": "/dev/hidraw3", "entradas": True})
        assert ops.aberta("hidraw3")
        assert _pede_b4(st, 1, {"cmd": "status"})["entradas_expostas"] == ["/dev/hidraw3"]

        _pede_b4(st, 1, {"cmd": "unexpose", "node": "/dev/hidraw3"})
        assert not ops.aberta("hidraw3")
        assert "/dev/hidraw3" in ops.fechados
        assert _pede_b4(st, 1, {"cmd": "status"})["entradas_expostas"] == []

    def test_o_daemon_que_morre_no_nativo_fecha_tudo(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        _pede_b4(st, 1, {"cmd": "expose", "node": "/dev/hidraw3", "entradas": True})
        st.on_conn_closed(1)
        assert not ops.aberta("hidraw3")
        assert "/dev/hidraw3" in ops.fechados

    def test_o_pedido_explicito_vence_o_hide_de_outra_conexao(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        _pede_b4(st, 1, {"cmd": "expose", "node": "/dev/hidraw3", "entradas": True})
        _pede_b4(st, 2, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert ops.aberta("hidraw3")
        assert "/dev/hidraw3" not in ops.fechados
        st.on_conn_closed(1)
        assert not ops.aberta("hidraw3")
        assert "/dev/hidraw3" in ops.fechados

    def test_no_mundo_historico_o_restore_devolve_os_nos(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=False)
        _pede_b4(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert not ops.aberta("hidraw3")
        _pede_b4(st, 1, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert ops.aberta("hidraw3")

    def test_no_mundo_da_cura_o_restore_mantem_fechado(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        _pede_b4(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        _pede_b4(st, 1, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert not ops.aberta("hidraw3")

    def test_recusa_nao_toca_nos_de_entrada(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        _pede_b4(st, 1, {"cmd": "hide", "node": "/dev/hidraw9"})
        _pede_b4(st, 1, {"cmd": "hide", "node": "/tmp/hidraw3"})
        assert not any(c[0].endswith("_entradas") for c in ops.chamadas)

    def test_dublê_antigo_sem_mecanica_de_entrada_segue_funcionando(self) -> None:
        class OpsAntigo:
            def hide(self, node: str, base: str) -> None:
                pass

            def restore(self, node: str, base: str, uid: int) -> None:
                pass

            def is_exposed_to(self, node: str, uid: int) -> bool:
                return True

        st = BrokerState(
            allowed_uid=UID_B4, ops=OpsAntigo(), validator=_validador, dev_root="/dev",
            log=lambda *a, **k: None, no_nasce_fechado=True,
        )
        resposta, _ = st.handle_line(1, UID_B4, b'{"cmd": "hide", "node": "/dev/hidraw3"}')
        assert resposta["ok"] is True


class TestOOpenServeOEvdevDoFisico:
    def test_o_fd_do_evdev_sai_pelo_open(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        resposta, fd = st.handle_line(
            1, UID_B4, json.dumps({"cmd": "open", "node": "/dev/input/event29"}).encode()
        )
        try:
            assert resposta == {
                "ok": True, "cmd": "open", "node": "/dev/input/event29", "state": "entrada",
            }
            assert fd is not None and fd >= 0
            assert ("open_entrada", "/dev/input/event29", "event29") in ops.chamadas
        finally:
            if fd is not None:
                os.close(fd)

    def test_no_de_entrada_que_nao_valida_e_recusado(self) -> None:
        st, ops, _ = _estado()
        resposta, fd = st.handle_line(
            1, UID_B4, json.dumps({"cmd": "open", "node": "/dev/input/event99"}).encode()
        )
        assert fd is None
        assert resposta["error"] == "reject_not_physical_dualsense"
        assert not any(c[0] == "open_entrada" for c in ops.chamadas)

    def test_js_e_caminho_torto_caem_na_recusa_do_hidraw(self) -> None:
        st, _, _ = _estado()
        for torto in ("/dev/input/js1", "/dev/input/../hidraw3", "/dev/input/event1x"):
            resposta, fd = st.handle_line(
                1, UID_B4, json.dumps({"cmd": "open", "node": torto}).encode()
            )
            assert fd is None and resposta["ok"] is False, torto


def _lista(tmp_path: Path, *bases: str) -> Path:
    pasta = tmp_path / "sys-class-hidraw"
    for base in bases:
        (pasta / base).mkdir(parents=True, exist_ok=True)
    return pasta


class TestOsBaselinesLevamOsNosDeEntrada:
    def test_o_start_fecha_os_nos_que_nasceram_abertos(self, tmp_path: Path) -> None:
        ops = OpsComEntradas(entradas_abertas=True)
        ops.fechados.add("/dev/hidraw3")
        fechar_todo_fisico(
            uid=UID_B4, ops=ops, dev_root="/dev", sys_class_hidraw=str(_lista(tmp_path, "hidraw3")),
            validator=_validador, log=lambda *a, **k: None,
        )
        assert not ops.aberta("hidraw3")

    def test_o_piso_de_recuperacao_abre_os_nos_de_entrada(self, tmp_path: Path) -> None:
        ops = OpsComEntradas(entradas_abertas=False)
        restore_all_physical(
            uid=UID_B4, ops=ops, dev_root="/dev", sys_class_hidraw=str(_lista(tmp_path, "hidraw3")),
            validator=_validador, log=lambda *a, **k: None,
        )
        assert ops.aberta("hidraw3")


class TestOReinicioPedidoNaoAbre:
    def _pedido(self, tmp_path: Path, *, modo: int = 0o644, idade: float = 0.0) -> Path:
        arquivo = tmp_path / "reinicio-sem-abrir"
        arquivo.write_text("", encoding="ascii")
        arquivo.chmod(modo)
        quando = time.time() - idade
        os.utime(arquivo, (quando, quando))
        return arquivo

    def test_o_pedido_recente_do_dono_vale(self, tmp_path: Path) -> None:
        arquivo = self._pedido(tmp_path)
        assert reinicio_sem_abrir_pedido(str(arquivo), dono_esperado=UID_B4) is True

    def test_pedido_velho_e_lixo(self, tmp_path: Path) -> None:
        arquivo = self._pedido(tmp_path, idade=hb.REINICIO_SEM_ABRIR_VALIDADE_S + 30)
        assert reinicio_sem_abrir_pedido(str(arquivo), dono_esperado=UID_B4) is False

    def test_pedido_que_outro_escreveria_nao_vale(self, tmp_path: Path) -> None:
        arquivo = self._pedido(tmp_path, modo=0o666)
        assert reinicio_sem_abrir_pedido(str(arquivo), dono_esperado=UID_B4) is False

    def test_pedido_de_outro_dono_nao_vale(self, tmp_path: Path) -> None:
        arquivo = self._pedido(tmp_path)
        assert reinicio_sem_abrir_pedido(str(arquivo), dono_esperado=UID_B4 + 1) is False

    def test_sem_pedido_nao_vale(self, tmp_path: Path) -> None:
        assert reinicio_sem_abrir_pedido(str(tmp_path / "nada"), dono_esperado=UID_B4) is False

    def test_o_broker_que_sai_num_reinicio_pedido_nao_abre(self) -> None:
        st, ops, diario = _estado(no_nasce_fechado=True, reinicio_sem_abrir=lambda: True)
        _pede_b4(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        ops.chamadas.clear()

        assert st.restore_everything() == []
        assert ops.chamadas == []
        assert "/dev/hidraw3" in ops.fechados
        assert any(evento == "reinicio_sem_abrir" for evento, _ in diario)

    def test_o_broker_que_para_de_verdade_abre_tudo(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True, reinicio_sem_abrir=lambda: False)
        _pede_b4(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})

        assert st.restore_everything() == ["/dev/hidraw3"]
        assert "/dev/hidraw3" not in ops.fechados
        assert ops.aberta("hidraw3")

    def test_o_broker_que_para_abre_as_entradas_do_no_so_exposto(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True, reinicio_sem_abrir=lambda: False)
        _pede_b4(st, 1, {"cmd": "expose", "node": "/dev/hidraw3"})
        assert not ops.aberta("hidraw3")

        st.restore_everything()
        assert ops.aberta("hidraw3")

    def test_no_mundo_historico_o_pedido_tambem_segura(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=False, reinicio_sem_abrir=lambda: True)
        _pede_b4(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert st.restore_everything() == []
        assert "/dev/hidraw3" in ops.fechados

    def test_no_mundo_historico_a_parada_de_verdade_abre(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=False, reinicio_sem_abrir=lambda: False)
        _pede_b4(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert st.restore_everything() == ["/dev/hidraw3"]
        assert ops.aberta("hidraw3")

    def test_o_execstoppost_do_reinicio_pedido_nao_abre(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        chamadas: list[str] = []

        def _restore_all(**_kw: Any) -> list[str]:
            chamadas.append("restore")
            return []

        monkeypatch.setenv(hb.ALLOWED_UID_ENV, "1000")
        monkeypatch.setenv(hb.NO_NASCE_FECHADO_ENV, "1")
        monkeypatch.setattr(hb, "reinicio_sem_abrir_pedido", lambda *a, **k: True)
        monkeypatch.setattr(hb, "restore_all_physical", _restore_all)
        assert hb.main(["--restore-all-and-exit"]) == 0
        assert chamadas == []

        monkeypatch.setattr(hb, "reinicio_sem_abrir_pedido", lambda *a, **k: False)
        assert hb.main(["--restore-all-and-exit"]) == 0
        assert chamadas == ["restore"]


class FakeOps:
    def __init__(self, target: str | None = None) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.target = target

    def hide(self, node: str, base: str) -> None:
        self.calls.append(("hide", node))

    def restore(self, node: str, base: str, uid: int) -> None:
        self.calls.append(("restore", node, uid))

    def is_exposed_to(self, node: str, uid: int) -> bool:
        return True

    def open_node(self, node: str, base: str) -> int:
        self.calls.append(("open_node", node))
        assert self.target is not None
        return os.open(self.target, os.O_RDONLY | os.O_CLOEXEC)


def _validator(node: str) -> str | None:
    base = node.rsplit("/", 1)[-1]
    return base if base in {"hidraw3", "hidraw7"} else None


def _espera(cond: Callable[[], bool], timeout: float = 2.0) -> bool:
    fim = time.monotonic() + timeout
    while time.monotonic() < fim:
        if cond():
            return True
        time.sleep(0.01)
    return False


def _eof_no_pipe(read_fd: int, timeout: float = 2.0) -> bool:
    def _ver() -> bool:
        pronto = prontos_para_ler([read_fd], 0)
        if not pronto:
            return False
        return os.read(read_fd, 1) == b""

    return _espera(_ver, timeout)


@pytest.fixture()
def live_broker(tmp_path: Path) -> Any:
    path = str(tmp_path / "broker.sock")
    target = tmp_path / "alvo-do-fd"
    target.write_bytes(b"hidraw fake")
    listen = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listen.bind(path)
    listen.listen(4)
    ops = FakeOps(target=str(target))
    state = BrokerState(
        allowed_uid=os.getuid(), ops=ops, validator=_validator, dev_root="/dev",
        log=lambda *a, **k: None,
    )
    broker = Broker(state, listen, log=lambda *a, **k: None)
    thread = threading.Thread(target=broker.run, daemon=True)
    thread.start()
    try:
        yield path, state, ops, str(target)
    finally:
        broker.stopping = True
        with (
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as poke,
            contextlib.suppress(OSError),
        ):
            poke.connect(path)
        thread.join(timeout=3.0)
        listen.close()


class TestClienteVivo:
    def test_hide_e_status(self, live_broker: Any) -> None:
        path, _state, ops, _target = live_broker
        cliente = hbc.HidrawBrokerClient(path)
        try:
            assert cliente.ping() is True
            assert cliente.hide("/dev/hidraw3") is True
            assert ("hide", "/dev/hidraw3") in ops.calls
            status = cliente.status()
            assert status is not None and status["hidden"] == ["/dev/hidraw3"]
        finally:
            cliente.close()

    def test_hide_recusado_para_nao_fisico(self, live_broker: Any) -> None:
        path, _state, ops, _target = live_broker
        cliente = hbc.HidrawBrokerClient(path)
        try:
            assert cliente.hide("/dev/hidraw6") is False
            assert ops.calls == []
        finally:
            cliente.close()

    def test_restore_e_restore_all(self, live_broker: Any) -> None:
        path, state, ops, _target = live_broker
        cliente = hbc.HidrawBrokerClient(path)
        try:
            cliente.hide("/dev/hidraw3")
            cliente.hide("/dev/hidraw7")
            assert cliente.restore("/dev/hidraw3") is True
            assert cliente.restore_all() is True
            assert state.hidden == {}
            assert len([c for c in ops.calls if c[0] == "restore"]) == 2
        finally:
            cliente.close()

    def test_close_da_lease_restaura_no_servidor(self, live_broker: Any) -> None:
        path, state, ops, _target = live_broker
        cliente = hbc.HidrawBrokerClient(path)
        cliente.hide("/dev/hidraw3")
        assert "/dev/hidraw3" in state.hidden
        cliente.close()
        assert _espera(lambda: state.hidden == {})
        assert ("restore", "/dev/hidraw3", os.getuid()) in ops.calls

    def test_conexao_unica_e_longeva(self, live_broker: Any) -> None:
        path, state, _ops, _target = live_broker
        cliente = hbc.HidrawBrokerClient(path)
        try:
            cliente.ping()
            cliente.hide("/dev/hidraw3")
            cliente.status()
            cliente.open_fd("/dev/hidraw6")
            assert _espera(lambda: len(state.by_conn) == 1)
        finally:
            cliente.close()


class TestOpenFdContraOBrokerReal:
    def test_fd_chega_cloexec_e_do_mesmo_inode(self, live_broker: Any) -> None:
        path, _state, ops, target = live_broker
        cliente = hbc.HidrawBrokerClient(path)
        try:
            fd = cliente.open_fd("/dev/hidraw3")
            assert fd is not None
            try:
                assert os.fstat(fd).st_ino == os.stat(target).st_ino
                assert fcntl.fcntl(fd, fcntl.F_GETFD) & fcntl.FD_CLOEXEC
            finally:
                os.close(fd)
            assert ("open_node", "/dev/hidraw3") in ops.calls
        finally:
            cliente.close()

    def test_open_funciona_com_o_no_escondido(self, live_broker: Any) -> None:
        path, state, _ops, target = live_broker
        cliente = hbc.HidrawBrokerClient(path)
        try:
            assert cliente.hide("/dev/hidraw3") is True
            assert "/dev/hidraw3" in state.hidden
            fd = cliente.open_fd("/dev/hidraw3")
            assert fd is not None
            assert os.fstat(fd).st_ino == os.stat(target).st_ino
            os.close(fd)
        finally:
            cliente.close()

    def test_recusa_devolve_none_sem_fd(self, live_broker: Any) -> None:
        path, _state, ops, _target = live_broker
        cliente = hbc.HidrawBrokerClient(path)
        try:
            assert cliente.open_fd("/dev/hidraw6") is None
            assert not any(c[0] == "open_node" for c in ops.calls)
        finally:
            cliente.close()


class _ServidorRoteirizado:
    def __init__(self, path: str, roteiro: dict[str, Any]) -> None:
        self.path = path
        self.roteiro = roteiro
        self._listen = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._listen.bind(path)
        self._listen.listen(2)
        self._listen.settimeout(0.2)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._listen.accept()
            except (TimeoutError, OSError):
                continue
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        buf = bytearray()
        try:
            while not self._stop.is_set():
                data = conn.recv(4096)
                if not data:
                    return
                buf.extend(data)
                while b"\n" in buf:
                    line, _, resto = bytes(buf).partition(b"\n")
                    buf = bytearray(resto)
                    request = json.loads(line)
                    cmd = request.get("cmd")
                    if cmd not in self.roteiro:
                        resposta = {"ok": False, "cmd": cmd, "error": "reject_unknown_cmd"}
                        conn.sendall(json.dumps(resposta).encode("utf-8") + b"\n")
                        continue
                    handler = self.roteiro[cmd]
                    if handler is None:
                        continue
                    handler(conn, request)
        except OSError:
            return
        finally:
            with contextlib.suppress(OSError):
                conn.close()

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.0)
        self._listen.close()
        with contextlib.suppress(OSError):
            os.unlink(self.path)


def _responde_ping(conn: socket.socket, _req: dict[str, Any]) -> None:
    conn.sendall(b'{"ok": true, "cmd": "ping"}\n')


def _handler_fds(payload: dict[str, Any], write_fd: int, copias: int) -> Any:
    def _h(conn: socket.socket, _req: dict[str, Any]) -> None:
        line = json.dumps(payload).encode("utf-8") + b"\n"
        packed = struct.pack(f"{copias}i", *([write_fd] * copias))
        conn.sendmsg([line], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, packed)])
        os.close(write_fd)

    return _h


@pytest.fixture()
def sock_path(tmp_path: Path) -> str:
    return str(tmp_path / "roteiro.sock")


class TestOpenFdAnomalias:
    def test_dois_fds_fecha_tudo_e_devolve_none(self, sock_path: str) -> None:
        lido, escrita = os.pipe()
        servidor = _ServidorRoteirizado(
            sock_path,
            {
                "ping": _responde_ping,
                "open": _handler_fds(
                    {"ok": True, "cmd": "open", "state": "exposed"}, escrita, 2
                ),
            },
        )
        cliente = hbc.HidrawBrokerClient(sock_path)
        try:
            assert cliente.ping() is True
            assert cliente.open_fd("/dev/hidraw3") is None
            assert _eof_no_pipe(lido)
        finally:
            cliente.close()
            servidor.close()
            with contextlib.suppress(OSError):
                os.close(lido)

    def test_msg_ctrunc_aborta_a_conexao_sem_vazar(self, sock_path: str) -> None:
        lido, escrita = os.pipe()
        servidor = _ServidorRoteirizado(
            sock_path,
            {
                "ping": _responde_ping,
                "open": _handler_fds(
                    {"ok": True, "cmd": "open", "state": "exposed"}, escrita, 3
                ),
            },
        )
        cliente = hbc.HidrawBrokerClient(sock_path)
        try:
            assert cliente.ping() is True
            assert cliente.open_fd("/dev/hidraw3") is None
            assert _eof_no_pipe(lido)
            assert cliente._sock is None
        finally:
            cliente.close()
            servidor.close()
            with contextlib.suppress(OSError):
                os.close(lido)

    def test_fd_junto_de_ok_false_e_fechado(self, sock_path: str) -> None:
        lido, escrita = os.pipe()
        servidor = _ServidorRoteirizado(
            sock_path,
            {
                "open": _handler_fds(
                    {"ok": False, "cmd": "open", "error": "open_failed"}, escrita, 1
                )
            },
        )
        cliente = hbc.HidrawBrokerClient(sock_path)
        try:
            assert cliente.open_fd("/dev/hidraw3") is None
            assert _eof_no_pipe(lido)
        finally:
            cliente.close()
            servidor.close()
            with contextlib.suppress(OSError):
                os.close(lido)

    def test_broker_velho_sem_cmd_open_vira_none(self, sock_path: str) -> None:
        servidor = _ServidorRoteirizado(sock_path, {"ping": _responde_ping})
        cliente = hbc.HidrawBrokerClient(sock_path)
        try:
            assert cliente.open_fd("/dev/hidraw3") is None
            assert cliente.ping() is True
        finally:
            cliente.close()
            servidor.close()

    def test_timeout_devolve_none_e_a_lease_fica(self, sock_path: str) -> None:
        servidor = _ServidorRoteirizado(
            sock_path, {"ping": _responde_ping, "open": None}
        )
        cliente = hbc.HidrawBrokerClient(sock_path, timeout_s=0.2)
        try:
            assert cliente.ping() is True
            inicio = time.monotonic()
            assert cliente.open_fd("/dev/hidraw3") is None
            assert (time.monotonic() - inicio) < 1.5
            assert cliente._sock is not None
        finally:
            cliente.close()
            servidor.close()

    def test_logger_quebrado_nao_vaza_o_fd(
        self, sock_path: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        lido, escrita = os.pipe()
        servidor = _ServidorRoteirizado(
            sock_path,
            {
                "ping": _responde_ping,
                "open": _handler_fds(
                    {"ok": True, "cmd": "open", "state": "hidden"}, escrita, 1
                ),
            },
        )
        cliente = hbc.HidrawBrokerClient(sock_path)
        assert cliente.ping() is True

        class _LoggerQuebrado:
            def info(self, *a: Any, **k: Any) -> None:
                raise OSError("stderr fechado")

            def debug(self, *a: Any, **k: Any) -> None: ...

            def warning(self, *a: Any, **k: Any) -> None: ...

        monkeypatch.setattr(hbc, "logger", _LoggerQuebrado())
        try:
            fd = cliente.open_fd("/dev/hidraw3")
            assert fd is not None
            os.close(fd)
            assert _eof_no_pipe(lido)
        finally:
            cliente.close()
            servidor.close()
            with contextlib.suppress(OSError):
                os.close(lido)

    def test_resposta_nao_json_fecha_fds(self, sock_path: str) -> None:
        lido, escrita = os.pipe()

        def _lixo(conn: socket.socket, _req: dict[str, Any]) -> None:
            packed = struct.pack("i", escrita)
            lixo = b"isto nao e json\n"
            conn.sendmsg(
                [lixo], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, packed)]
            )
            os.close(escrita)

        servidor = _ServidorRoteirizado(sock_path, {"open": _lixo})
        cliente = hbc.HidrawBrokerClient(sock_path)
        try:
            assert cliente.open_fd("/dev/hidraw3") is None
            assert _eof_no_pipe(lido)
        finally:
            cliente.close()
            servidor.close()
            with contextlib.suppress(OSError):
                os.close(lido)


class TestClienteSemBroker:
    def test_tudo_best_effort_sem_excecao(self, tmp_path: Path) -> None:
        cliente = hbc.HidrawBrokerClient(str(tmp_path / "nao-existe.sock"))
        assert cliente.is_available() is False
        assert cliente.hide("/dev/hidraw3") is False
        assert cliente.restore("/dev/hidraw3") is False
        assert cliente.restore_all() is False
        assert cliente.ping() is False
        assert cliente.status() is None
        assert cliente.open_fd("/dev/hidraw3") is None
        cliente.close()

    def test_default_honra_env_de_isolamento(self, tmp_path: Path) -> None:
        cliente = hbc.HidrawBrokerClient()
        assert cliente._path == os.environ["HEFESTO_BROKER_SOCKET"]
        assert cliente.is_available() is False


class TestBrokerClientFor:
    def test_respeita_duble_injetado(self) -> None:
        class Daemon:
            _hidraw_broker_client = "fake-injetado"

        assert hbc.broker_client_for(Daemon()) == "fake-injetado"

    def test_cria_e_cacheia_no_daemon(self) -> None:
        class Daemon:
            _hidraw_broker_client: Any = None

        daemon = Daemon()
        cliente = hbc.broker_client_for(daemon)
        assert isinstance(cliente, hbc.HidrawBrokerClient)
        assert daemon._hidraw_broker_client is cliente
        assert hbc.broker_client_for(daemon) is cliente

    def test_criacao_concorrente_produz_um_singleton(self) -> None:
        class Daemon:
            _hidraw_broker_client: Any = None

        daemon = Daemon()
        resultados: list[Any] = []
        barreira = threading.Barrier(8)

        def corrida() -> None:
            barreira.wait()
            resultados.append(hbc.broker_client_for(daemon))

        threads = [threading.Thread(target=corrida) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=2.0)
        assert len(resultados) == 8
        assert len({id(c) for c in resultados}) == 1
        assert daemon._hidraw_broker_client is resultados[0]

    def test_cliente_nao_tem_del(self) -> None:
        assert "__del__" not in hbc.HidrawBrokerClient.__dict__


UID_B6 = 1000


class FakeOpsB6:
    def __init__(
        self,
        *,
        fail_hide: bool = False,
        hide_gone: bool = False,
        fail_restore: Exception | None = None,
        restore_script: list[Exception | None] | None = None,
        exposed: bool = True,
    ) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.sleeps: list[float] = []
        self.fail_hide = fail_hide
        self.hide_gone = hide_gone
        self.fail_restore = fail_restore
        self.restore_script = list(restore_script or [])
        self.exposed = exposed

    def hide(self, node: str, base: str) -> None:
        if self.hide_gone:
            raise FileNotFoundError(node)
        if self.fail_hide:
            raise OSError(errno.EPERM, "EPERM")
        self.calls.append(("hide", node, base))

    def restore(self, node: str, base: str, uid: int) -> None:
        if self.restore_script:
            exc = self.restore_script.pop(0)
            if exc is not None:
                raise exc
        elif self.fail_restore is not None:
            raise self.fail_restore
        self.calls.append(("restore", node, base, uid))

    def is_exposed_to(self, node: str, uid: int) -> bool:
        return self.exposed

    def open_node(self, node: str, base: str) -> int:  # pragma: no cover
        raise AssertionError("open_node não pertence a esta suíte")


def make_state(**kw: Any) -> tuple[BrokerState, FakeOpsB6]:
    ops = kw.pop("ops", FakeOpsB6())
    state = BrokerState(
        allowed_uid=UID_B6,
        ops=ops,
        validator=_validator,
        dev_root="/dev",
        log=lambda *a, **k: None,
        sleep_fn=ops.sleeps.append,
        **kw,
    )
    return state, ops


def req(state: BrokerState, conn: int, payload: Any, uid: int = UID_B6) -> dict[str, Any]:
    line = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    response, fd = state.handle_line(conn, uid, line)
    assert fd is None
    return dict(response)


class TestProtocolo:
    def test_ping(self) -> None:
        state, _ = make_state()
        assert req(state, 1, {"cmd": "ping"}) == {"ok": True, "cmd": "ping", "peer_uid": UID_B6}

    def test_status_vazio_e_com_no(self) -> None:
        state, _ = make_state()
        assert req(state, 1, {"cmd": "status"})["hidden"] == []
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert req(state, 1, {"cmd": "status"})["hidden"] == ["/dev/hidraw3"]

    def test_hide_fisico_ok(self) -> None:
        state, ops = make_state()
        resposta = req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert resposta == {"ok": True, "cmd": "hide", "node": "/dev/hidraw3", "state": "hidden"}
        assert ops.calls == [("hide", "/dev/hidraw3", "hidraw3")]

    def test_hide_repetido_reaplica_o_fs(self) -> None:
        state, ops = make_state()
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        resposta = req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert resposta["ok"] is True and resposta["state"] == "hidden"
        assert ops.calls == [
            ("hide", "/dev/hidraw3", "hidraw3"),
            ("hide", "/dev/hidraw3", "hidraw3"),
        ]
        assert state.hidden["/dev/hidraw3"].refcount == 1
        assert req(state, 1, {"cmd": "restore", "node": "/dev/hidraw3"})["state"] == "exposed"
        assert state.hidden == {}

    def test_hide_caminho_ruim(self) -> None:
        state, ops = make_state()
        for ruim in ("/dev/foo/../hidraw3", "/etc/passwd", "hidraw3", "", None, 7):
            resposta = req(state, 1, {"cmd": "hide", "node": ruim})
            assert resposta["ok"] is False and resposta["error"] == "reject_bad_path"
        assert ops.calls == []

    def test_hide_nao_fisico(self) -> None:
        state, ops = make_state()
        resposta = req(state, 1, {"cmd": "hide", "node": "/dev/hidraw6"})
        assert resposta["ok"] is False
        assert resposta["error"] == "reject_not_physical_dualsense"
        assert ops.calls == []

    def test_hide_falha_de_fs_nao_rastreia(self) -> None:
        state, ops = make_state(ops=FakeOpsB6(fail_hide=True))
        resposta = req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert resposta["ok"] is False and resposta["error"] == "hide_failed"
        assert state.hidden == {} and ops.calls == []

    def test_hide_no_sumiu_nao_rastreia(self) -> None:
        state, ops = make_state(ops=FakeOpsB6(hide_gone=True))
        resposta = req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert resposta["ok"] is False and resposta["error"] == "hide_node_gone"
        assert state.hidden == {} and ops.calls == []

    def test_restore_devolve_com_uid_do_hide(self) -> None:
        state, ops = make_state()
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"}, uid=UID_B6)
        resposta = req(state, 1, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert resposta["state"] == "exposed"
        assert ("restore", "/dev/hidraw3", "hidraw3", UID_B6) in ops.calls
        assert state.hidden == {}

    def test_restore_nao_rastreado_valida_identidade(self) -> None:
        state, ops = make_state()
        ok = req(state, 1, {"cmd": "restore", "node": "/dev/hidraw7"})
        assert ok["ok"] is True and ok["state"] == "exposed"
        ruim = req(state, 1, {"cmd": "restore", "node": "/dev/hidraw6"})
        assert ruim["ok"] is False and ruim["error"] == "reject_not_physical_dualsense"
        assert ops.calls == [("restore", "/dev/hidraw7", "hidraw7", UID_B6)]

    def test_restore_node_sumiu_enoent(self) -> None:
        state, _ = make_state(ops=FakeOpsB6(fail_restore=FileNotFoundError()))
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        resposta = req(state, 1, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert resposta["ok"] is True and resposta["state"] == "gone"
        assert state.hidden == {}

    def test_restore_all_da_conexao(self) -> None:
        state, ops = make_state()
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw7"})
        resposta = req(state, 1, {"cmd": "restore_all"})
        assert resposta["ok"] is True
        assert resposta["restored"] == ["/dev/hidraw3", "/dev/hidraw7"]
        assert resposta["failed"] == []
        assert state.hidden == {}
        restores = [c for c in ops.calls if c[0] == "restore"]
        assert len(restores) == 2

    def test_comando_desconhecido(self) -> None:
        state, _ = make_state()
        resposta = req(state, 1, {"cmd": "format_disk"})
        assert resposta["ok"] is False and resposta["error"] == "reject_unknown_cmd"

    def test_malformado(self) -> None:
        state, _ = make_state()
        assert req(state, 1, b"{nao json")["error"] == "reject_malformed"
        assert req(state, 1, b"[1, 2]")["error"] == "reject_malformed"
        assert req(state, 1, b"\xff\xfe")["error"] == "reject_malformed"

    def test_oversize(self) -> None:
        state, _ = make_state()
        gigante = b'{"cmd": "hide", "node": "' + b"A" * MAX_LINE_BYTES + b'"}'
        assert req(state, 1, gigante)["error"] == "reject_oversize"


class TestRestoreResiliente:
    def test_restore_falho_mantem_rastreado_e_retry_posterior_cura(self) -> None:
        ops = FakeOpsB6(restore_script=[OSError(errno.EIO, "EIO")] * 3)
        state, _ = make_state(ops=ops)
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        resposta = req(state, 1, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert resposta["ok"] is False and resposta["error"] == "restore_failed"
        assert "/dev/hidraw3" in state.hidden
        assert "/dev/hidraw3" in state.by_conn[1]
        resposta = req(state, 1, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert resposta["ok"] is True and resposta["state"] == "exposed"
        assert state.hidden == {} and state.by_conn[1] == set()

    def test_retry_com_backoff_dentro_do_mesmo_restore(self) -> None:
        ops = FakeOpsB6(restore_script=[OSError(errno.EIO, "1"), OSError(errno.EIO, "2"), None])
        state, _ = make_state(ops=ops)
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        resposta = req(state, 1, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert resposta["ok"] is True and resposta["state"] == "exposed"
        assert state.hidden == {}
        assert ops.sleeps == [0.05, 0.2]

    def test_restore_verify_failed_mantem_rastreado(self) -> None:
        ops = FakeOpsB6(exposed=False)
        state, _ = make_state(ops=ops)
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        resposta = req(state, 1, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert resposta["ok"] is False and resposta["error"] == "restore_verify_failed"
        assert "/dev/hidraw3" in state.hidden

    def test_restore_all_parcial_nao_aborta_o_loop(self) -> None:
        class OpsParcial(FakeOpsB6):
            def restore(self, node: str, base: str, uid: int) -> None:
                if base == "hidraw3":
                    raise OSError(errno.EIO, "EIO")
                super().restore(node, base, uid)

        ops = OpsParcial()
        state, _ = make_state(ops=ops)
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw7"})
        resposta = req(state, 1, {"cmd": "restore_all"})
        assert resposta["ok"] is True
        assert resposta["restored"] == ["/dev/hidraw7"]
        assert resposta["failed"] == ["/dev/hidraw3"]
        assert "/dev/hidraw3" in state.hidden and "/dev/hidraw7" not in state.hidden
        assert state.by_conn[1] == {"/dev/hidraw3"}


class TestLeaseRefcount:
    def test_eof_restaura_tudo_da_conexao(self) -> None:
        state, ops = make_state()
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw7"})
        restaurados = state.on_conn_closed(1)
        assert restaurados == ["/dev/hidraw3", "/dev/hidraw7"]
        assert state.hidden == {} and state.by_conn == {}
        assert ("restore", "/dev/hidraw3", "hidraw3", UID_B6) in ops.calls
        assert ("restore", "/dev/hidraw7", "hidraw7", UID_B6) in ops.calls

    def test_eof_parcial_nao_aborta_nem_destrackea_o_falho(self) -> None:
        class OpsParcial(FakeOpsB6):
            def restore(self, node: str, base: str, uid: int) -> None:
                if base == "hidraw3":
                    raise OSError(errno.EIO, "EIO")
                super().restore(node, base, uid)

        ops = OpsParcial()
        state, _ = make_state(ops=ops)
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw7"})
        assert state.on_conn_closed(1) == ["/dev/hidraw7"]
        assert "/dev/hidraw3" in state.hidden
        assert state.by_conn == {}

    def test_refcount_duas_conexoes_takeover(self) -> None:
        state, ops = make_state()
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        req(state, 2, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert len([c for c in ops.calls if c[0] == "hide"]) == 2
        assert state.hidden["/dev/hidraw3"].refcount == 2
        assert state.on_conn_closed(1) == []
        assert "/dev/hidraw3" in state.hidden
        assert state.on_conn_closed(2) == ["/dev/hidraw3"]
        assert state.hidden == {}

    def test_restore_de_no_seguro_por_outra_conexao(self) -> None:
        state, ops = make_state()
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        resposta = req(state, 2, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert resposta["ok"] is True and resposta["state"] == "hidden"
        assert not any(c[0] == "restore" for c in ops.calls)

    def test_restore_everything_belt_do_shutdown(self) -> None:
        state, ops = make_state()
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        req(state, 2, {"cmd": "hide", "node": "/dev/hidraw7"})
        assert state.restore_everything() == ["/dev/hidraw3", "/dev/hidraw7"]
        assert state.hidden == {} and state.by_conn == {}
        assert len([c for c in ops.calls if c[0] == "restore"]) == 2


class TestLeaseOrfa:
    def _estado_com_orfao(self) -> tuple[BrokerState, FakeOpsB6]:
        ops = FakeOpsB6(restore_script=[OSError(errno.EIO, "EIO")] * 3)
        state, _ = make_state(ops=ops)
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert state.on_conn_closed(1) == []
        assert "/dev/hidraw3" in state.hidden
        assert all("/dev/hidraw3" not in held for held in state.by_conn.values())
        return state, ops

    def test_adocao_por_conexao_nova_nao_infla_o_refcount(self) -> None:
        state, _ops = self._estado_com_orfao()
        req(state, 2, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert state.hidden["/dev/hidraw3"].refcount == 1

    def test_restore_all_da_conexao_nova_restaura_o_orfao_adotado(self) -> None:
        state, ops = self._estado_com_orfao()
        req(state, 2, {"cmd": "hide", "node": "/dev/hidraw3"})
        resposta = req(state, 2, {"cmd": "restore_all"})
        assert resposta["restored"] == ["/dev/hidraw3"]
        assert state.hidden == {}
        assert any(c[0] == "restore" for c in ops.calls)

    def test_restore_explicito_de_orfao_toca_o_fs(self) -> None:
        state, ops = self._estado_com_orfao()
        resposta = req(state, 2, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert resposta["ok"] is True and resposta["state"] == "exposed"
        assert state.hidden == {}
        assert any(c[0] == "restore" for c in ops.calls)

    def test_no_seguro_por_lease_viva_segue_intocado(self) -> None:
        state, ops = make_state()
        req(state, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        resposta = req(state, 2, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert resposta["state"] == "hidden"
        assert not any(c[0] == "restore" for c in ops.calls)
        req(state, 2, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert state.hidden["/dev/hidraw3"].refcount == 2


class TestPeerCred:
    def test_socketpair_devolve_uid_real(self) -> None:
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            pid, uid, gid = peer_credentials(a)
            assert uid == os.getuid()
            assert gid == os.getgid()
            assert pid > 0
        finally:
            a.close()
            b.close()

    def test_broker_recusa_uid_errado(self) -> None:
        state, ops = make_state()
        state.allowed_uid = os.getuid() + 1
        broker = Broker(state, None, log=lambda *a, **k: None)
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            assert broker.register_client(a) is None
            b.settimeout(1.0)
            assert json.loads(b.recv(256)) == {
                "ok": False, "error": "reject_nao_e_quem_esta_na_frente"}
            assert b.recv(64) == b""
            assert ops.calls == []
        finally:
            b.close()

    def test_broker_aceita_uid_da_sessao(self) -> None:
        state, _ = make_state()
        state.allowed_uid = os.getuid()
        broker = Broker(state, None, log=lambda *a, **k: None)
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            assert broker.register_client(a) == 1
            b.settimeout(2.0)
            b.sendall(b'{"cmd": "ping"}\n')
            broker.step(timeout=2.0)
            resposta = json.loads(b.recv(4096).split(b"\n")[0])
            assert resposta["ok"] is True and resposta["peer_uid"] == os.getuid()
        finally:
            a.close()
            b.close()


class TestBrokerLoopEOF:
    def _wired(self) -> tuple[Broker, BrokerState, FakeOpsB6, socket.socket]:
        state, ops = make_state()
        state.allowed_uid = os.getuid()
        broker = Broker(state, None, log=lambda *a, **k: None)
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        assert broker.register_client(a) is not None
        b.settimeout(2.0)
        return broker, state, ops, b

    def test_eof_do_daemon_restaura(self) -> None:
        broker, state, ops, cliente = self._wired()
        cliente.sendall(b'{"cmd": "hide", "node": "/dev/hidraw3"}\n')
        broker.step(timeout=2.0)
        assert json.loads(cliente.recv(4096).split(b"\n")[0])["ok"] is True
        assert "/dev/hidraw3" in state.hidden
        cliente.close()
        broker.step(timeout=2.0)
        assert state.hidden == {}
        assert ("restore", "/dev/hidraw3", "hidraw3", os.getuid()) in ops.calls

    def test_linha_gigante_fecha_e_restaura(self) -> None:
        broker, state, ops, cliente = self._wired()
        cliente.sendall(b'{"cmd": "hide", "node": "/dev/hidraw3"}\n')
        broker.step(timeout=2.0)
        cliente.recv(4096)
        cliente.sendall(b"A" * (MAX_LINE_BYTES * 2))
        broker.step(timeout=2.0)
        broker.step(timeout=2.0)
        resposta = json.loads(cliente.recv(4096).split(b"\n")[0])
        assert resposta["error"] == "reject_oversize"
        assert state.hidden == {}
        assert any(c[0] == "restore" for c in ops.calls)
        cliente.close()

    def test_duas_requisicoes_na_mesma_leitura(self) -> None:
        broker, _state, _ops, cliente = self._wired()
        cliente.sendall(b'{"cmd": "ping"}\n{"cmd": "status"}\n')
        broker.step(timeout=2.0)
        linhas = cliente.recv(8192).split(b"\n")
        respostas = [json.loads(linha) for linha in linhas if linha.strip()]
        assert [r["cmd"] for r in respostas] == ["ping", "status"]
        cliente.close()


class TestAclBlob:
    def test_roundtrip_do_blob(self) -> None:
        blob = encode_access_acl(1000)
        assert len(blob) == 44
        assert decode_acl_user_uids(blob) == {1000}

    def test_blob_identico_ao_do_setfacl_real(self) -> None:
        esperado = bytes.fromhex(
            "0200000001000600ffffffff02000600e8030000"
            "04000600ffffffff10000600ffffffff20000000ffffffff"
        )
        assert encode_access_acl(1000) == esperado

    def test_decode_rejeita_versao_errada(self) -> None:
        assert decode_acl_user_uids(b"\x01\x00\x00\x00") == set()
        assert decode_acl_user_uids(b"") == set()


class TestRestoreAllPhysical:
    def test_baseline_restaura_so_fisico_nao_exposto(self, tmp_path: Any) -> None:
        sys_hidraw = tmp_path / "sys"
        for base in ("hidraw3", "hidraw6", "hidraw7"):
            (sys_hidraw / base).mkdir(parents=True)

        class Ops(FakeOpsB6):
            def is_exposed_to(self, node: str, uid: int) -> bool:
                return node.endswith("hidraw7")

        ops = Ops()
        restaurados = restore_all_physical(
            uid=UID_B6,
            ops=ops,
            dev_root="/dev",
            sys_class_hidraw=str(sys_hidraw),
            validator=_validator,
            log=lambda *a, **k: None,
        )
        assert restaurados == ["/dev/hidraw3"]
        assert ops.calls == [("restore", "/dev/hidraw3", "hidraw3", UID_B6)]

    def test_baseline_falha_num_no_segue_para_os_demais(self, tmp_path: Any) -> None:
        sys_hidraw = tmp_path / "sys"
        for base in ("hidraw3", "hidraw7"):
            (sys_hidraw / base).mkdir(parents=True)

        class Ops(FakeOpsB6):
            def is_exposed_to(self, node: str, uid: int) -> bool:
                return False

            def restore(self, node: str, base: str, uid: int) -> None:
                if base == "hidraw3":
                    raise OSError(errno.EIO, "EIO")
                super().restore(node, base, uid)

        ops = Ops()
        restaurados = restore_all_physical(
            uid=UID_B6,
            ops=ops,
            dev_root="/dev",
            sys_class_hidraw=str(sys_hidraw),
            validator=_validator,
            log=lambda *a, **k: None,
        )
        assert restaurados == ["/dev/hidraw7"]
        assert ops.calls == [("restore", "/dev/hidraw7", "hidraw7", UID_B6)]


O_USUARIO = 4001


OUTRA = 4000


@pytest.fixture
def logind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LogindFalso:
    falso = LogindFalso(tmp_path)
    monkeypatch.setenv(hb.LOGINCTL_ENV, str(falso.script))
    return falso


@pytest.fixture
def pasta_curta() -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix="b-") as pasta:
        yield Path(pasta)


def _estado_b7(
    agora: list[float], eventos: list[tuple[str, dict[str, object]]] | None = None,
    *, vazio: Path | None = None,
) -> hb.BrokerState:
    def log(evento: str, **campos: object) -> None:
        if eventos is not None:
            eventos.append((evento, campos))

    raizes: dict[str, Any] = {}
    if vazio is not None:
        raizes = dict(
            no_nasce_fechado=True, dev_root=str(vazio), dev_input_root=str(vazio),
            sys_class_input=str(vazio), sys_class_hidraw=str(vazio), sys_class_bluetooth=str(vazio),
        )
    return hb.BrokerState(
        allowed_uid=None, ops=object(), quem_esta_na_frente=hb.uid_da_sessao_ativa,
        relogio=lambda: agora[0], log=log, **raizes,
    )


class _Banca:
    def __init__(self, estado: hb.BrokerState, agora: list[float],
                 eventos: list[tuple[str, dict[str, object]]], graca: float = 0.0) -> None:
        self.uids: dict[int, int] = {}

        def peercred(sock: socket.socket) -> tuple[int, int, int]:
            return (1234, self.uids[sock.fileno()], 0)

        def log(evento: str, **campos: object) -> None:
            eventos.append((evento, campos))

        self.broker = hb.Broker(estado, None, peercred_fn=peercred, log=log,
                                graca_da_entrega_s=graca, relogio=lambda: agora[0])
        self.pontas: list[socket.socket] = []

    def cliente(self, uid: int) -> socket.socket:
        lado_broker, lado_cliente = socket.socketpair()
        self.uids[lado_broker.fileno()] = uid
        self.pontas.append(lado_cliente)
        self.broker.register_client(lado_broker)
        return lado_cliente


def _linhas_de(eventos: list[tuple[str, dict[str, object]]], nome: str) -> list[dict[str, object]]:
    return [campos for evento, campos in eventos if evento == nome]


def test_cem_pedidos_em_dez_segundos_viram_poucas_conexoes_e_uma_linha(
    logind: LogindFalso, pasta_curta: Path
) -> None:
    logind.na_frente("c9", os.getuid() + 1)
    eventos: list[tuple[str, dict[str, object]]] = []
    conexoes: list[int] = []

    def peercred(sock: socket.socket) -> tuple[int, int, int]:
        conexoes.append(1)
        return hb.peer_credentials(sock)

    caminho = str(pasta_curta / "s")
    escuta = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    escuta.bind(caminho)
    escuta.listen(8)
    agora = [100.0]
    broker = hb.Broker(
        _estado_b7(agora, eventos), escuta, peercred_fn=peercred,
        log=lambda e, **c: eventos.append((e, c)), graca_da_entrega_s=0,
    )
    parar = threading.Event()

    def laco() -> None:
        while not parar.is_set():
            broker.step(timeout=0.02)

    thread = threading.Thread(target=laco, daemon=True)
    thread.start()
    relogio = [0.0]
    cliente = HidrawBrokerClient(caminho, relogio=lambda: relogio[0])
    try:
        respostas = []
        for _ in range(100):
            respostas.append(cliente.ping())
            relogio[0] += 0.1
    finally:
        parar.set()
        thread.join(timeout=5)
        cliente.close()
        escuta.close()
    assert not any(respostas)
    assert 1 <= len(conexoes) <= 5, f"{len(conexoes)} conexões para 100 pedidos"
    recusas = _linhas_de(eventos, "peer_rejected")
    assert len(recusas) == 1 and recusas[0]["motivo"] == "nao_e_quem_esta_na_frente"


def test_a_recusa_diz_o_motivo_antes_de_fechar(logind: LogindFalso) -> None:
    logind.na_frente("c2", O_USUARIO)
    eventos: list[tuple[str, dict[str, object]]] = []
    estado = _estado_b7([100.0], eventos)
    banca = _Banca(estado, [100.0], eventos)
    ponta = banca.cliente(OUTRA)
    ponta.settimeout(2.0)
    assert json.loads(ponta.recv(256).split(b"\n")[0]) == {
        "ok": False, "error": "reject_nao_e_quem_esta_na_frente"}
    logind.vazio()
    estado.esquecer_a_sessao_lida()
    ponta = banca.cliente(O_USUARIO)
    ponta.settimeout(2.0)
    assert json.loads(ponta.recv(256).split(b"\n")[0])["error"] == "reject_sem_sessao_ativa"


def test_o_cliente_recua_cinco_segundos_depois_da_recusa(pasta_curta: Path) -> None:
    caminho = str(pasta_curta / "s")
    escuta = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    escuta.bind(caminho)
    escuta.listen(8)
    chegaram: list[int] = []

    def servidor() -> None:
        escuta.settimeout(2.0)
        while True:
            try:
                conexao, _ = escuta.accept()
            except OSError:
                return
            chegaram.append(1)
            conexao.recv(256)
            conexao.sendall(b'{"ok": false, "error": "reject_sem_sessao_ativa"}\n')
            conexao.close()

    thread = threading.Thread(target=servidor, daemon=True)
    thread.start()
    relogio = [10.0]
    cliente = HidrawBrokerClient(caminho, relogio=lambda: relogio[0])
    try:
        assert cliente.ping() is False
        relogio[0] += cliente_mod.RECUO_DA_RECUSA_S - 0.1
        assert cliente.ping() is False
        assert len(chegaram) == 1, "dentro do recuo o cliente não bate de novo"
        relogio[0] += 0.2
        assert cliente.ping() is False
        assert len(chegaram) == 2
    finally:
        cliente.close()
        escuta.close()
        thread.join(timeout=5)


def _conexoes_na_fila(escuta: socket.socket) -> int:
    escuta.setblocking(False)
    chegaram = 0
    while True:
        try:
            conexao, _ = escuta.accept()
        except BlockingIOError:
            return chegaram
        chegaram += 1
        conexao.close()


def test_a_recusa_que_chega_depois_do_prazo_tambem_liga_o_recuo(pasta_curta: Path) -> None:
    caminho = str(pasta_curta / "s")
    escuta = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    escuta.bind(caminho)
    escuta.listen(64)
    relogio = [10.0]
    cliente = HidrawBrokerClient(caminho, timeout_s=0.05, relogio=lambda: relogio[0])
    try:
        assert cliente.ping() is False
        conexao, _ = escuta.accept()
        assert conexao.recv(256) == b'{"cmd": "ping"}\n'
        conexao.sendall(b'{"ok": false, "error": "reject_sem_sessao_ativa"}\n')
        conexao.close()
        for _ in range(10):
            assert cliente.ping() is False
            assert cliente.abrir_no("/dev/hidraw0")[0] is None
            relogio[0] += 0.4
        assert _conexoes_na_fila(escuta) == 0, "a recusa atrasada liga o recuo"
    finally:
        cliente.close()
        escuta.close()


@pytest.mark.parametrize("pedido", ["ping", "abrir_no"])
def test_a_recusa_dita_antes_do_envio_tambem_liga_o_recuo(
    logind: LogindFalso, pasta_curta: Path, pedido: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    logind.na_frente("c9", os.getuid() + 1)
    eventos: list[tuple[str, dict[str, object]]] = []
    conexoes: list[int] = []

    def peercred(sock: socket.socket) -> tuple[int, int, int]:
        conexoes.append(1)
        return hb.peer_credentials(sock)

    caminho = str(pasta_curta / "s")
    escuta = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    escuta.bind(caminho)
    escuta.listen(8)
    broker = hb.Broker(
        _estado_b7([100.0], eventos), escuta, peercred_fn=peercred,
        log=lambda e, **c: eventos.append((e, c)), graca_da_entrega_s=0,
    )
    relogio = [0.0]
    cliente = HidrawBrokerClient(caminho, relogio=lambda: relogio[0])
    conectar = cliente._ensure_sock_locked

    def conectar_e_o_broker_atende_antes(*a: Any, **k: Any) -> socket.socket | None:
        antes = cliente._sock
        sock = conectar(*a, **k)
        if sock is not None and sock is not antes:
            broker.step(timeout=2.0)
        return sock

    monkeypatch.setattr(cliente, "_ensure_sock_locked", conectar_e_o_broker_atende_antes)
    pedir = (lambda: cliente.ping()) if pedido == "ping" else (
        lambda: cliente.abrir_no("/dev/hidraw0")[0] is not None)
    try:
        respostas = []
        for _ in range(40):
            respostas.append(pedir())
            relogio[0] += 0.1
    finally:
        cliente.close()
        escuta.close()
    assert not any(respostas)
    assert len(conexoes) == 1, f"{len(conexoes)} conexões para 40 pedidos em 4 s de recuo"


def test_o_envio_que_falha_com_o_broker_vivo_ouve_a_fila_sem_esperar_o_prazo(
    pasta_curta: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    caminho = str(pasta_curta / "s")
    escuta = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    escuta.bind(caminho)
    escuta.listen(8)

    def envio_que_trava(_sock: socket.socket, *_a: object) -> None:
        raise TimeoutError("timed out")

    cliente = HidrawBrokerClient(caminho, timeout_s=2.0)
    monkeypatch.setattr(socket.socket, "sendall", envio_que_trava)
    try:
        inicio = time.monotonic()
        assert cliente.ping() is False
        assert cliente.abrir_no("/dev/hidraw0")[0] is None
        gasto = time.monotonic() - inicio
        prazo_que_ficou = cliente._sock.gettimeout() if cliente._sock is not None else None
    finally:
        monkeypatch.undo()
        cliente.close()
        escuta.close()
    assert gasto < 1.5, f"{gasto:.1f} s para ouvir uma fila vazia"
    assert prazo_que_ficou == 2.0, "o socket que fica segue com o prazo do pedido"


def test_o_logind_que_demora_nao_prende_o_laco_nem_derruba_a_lease(logind: LogindFalso) -> None:
    logind.na_frente("c2", O_USUARIO)
    agora = [100.0]
    eventos: list[tuple[str, dict[str, object]]] = []
    banca = _Banca(_estado_b7(agora, eventos), agora, eventos)
    primeira = banca.cliente(O_USUARIO)
    assert _linhas_de(eventos, "peer_accepted")
    logind.script.write_text("#!/bin/sh\nsleep 2.5\nexit 1\n", encoding="utf-8")
    agora[0] += 5 * hb.VALIDADE_DA_SESSAO_S
    antes = time.monotonic()
    segunda = banca.cliente(O_USUARIO)
    gasto = time.monotonic() - antes
    assert gasto < 0.8, f"o laço esperou {gasto:.2f} s pelo logind"
    assert [c["peer_uid"] for c in _linhas_de(eventos, "peer_accepted")] == [O_USUARIO, O_USUARIO]
    assert not _linhas_de(eventos, "peer_rejected")
    assert not _linhas_de(eventos, "peer_solto")
    del primeira, segunda


def test_sessenta_e_quatro_conexoes_do_mesmo_uid_viram_dezesseis(logind: LogindFalso) -> None:
    logind.na_frente("c2", O_USUARIO)
    eventos: list[tuple[str, dict[str, object]]] = []
    banca = _Banca(_estado_b7([100.0], eventos), [100.0], eventos)
    pontas = [banca.cliente(O_USUARIO) for _ in range(64)]
    assert len(_linhas_de(eventos, "peer_accepted")) == hb.MAX_CONEXOES_POR_UID == 16
    recusas = _linhas_de(eventos, "peer_rejected")
    assert [c["motivo"] for c in recusas] == ["conexoes_demais"]
    pontas[-1].settimeout(2.0)
    assert json.loads(pontas[-1].recv(256))["error"] == "reject_conexoes_demais"


class _EscutaSemDescritor(socket.socket):
    chamadas = 0

    def accept(self) -> tuple[socket.socket, object]:
        self.chamadas += 1
        raise OSError(errno.EMFILE, "Too many open files")


def test_sem_descritor_o_accept_sai_do_seletor_e_o_laco_nao_gira(pasta_curta: Path) -> None:
    caminho = str(pasta_curta / "s")
    escuta = _EscutaSemDescritor(socket.AF_UNIX, socket.SOCK_STREAM)
    escuta.bind(caminho)
    escuta.listen(8)
    esperando = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    esperando.connect(caminho)
    agora = [100.0]
    eventos: list[tuple[str, dict[str, object]]] = []
    broker = hb.Broker(
        _estado_b7(agora, eventos), escuta, log=lambda e, **c: eventos.append((e, c)),
        graca_da_entrega_s=0, relogio=lambda: agora[0],
    )
    for _ in range(200):
        broker.step(timeout=0)
        agora[0] += 0.01
    assert escuta.chamadas <= 3, f"{escuta.chamadas} voltas em 2 s"
    assert escuta.chamadas >= 2, "a escuta não voltou ao seletor depois da pausa"
    assert _linhas_de(eventos, "accept_sem_descritor")
    esperando.close()
    escuta.close()


def test_conexao_muda_nao_segura_a_entrega_do_fisico_e_cai_no_prazo(
    logind: LogindFalso, tmp_path: Path
) -> None:
    logind.na_frente("c2", O_USUARIO)
    vazio = tmp_path / "hidraw"
    vazio.mkdir()
    agora = [100.0]
    eventos: list[tuple[str, dict[str, object]]] = []
    estado = _estado_b7(agora, eventos, vazio=vazio)
    banca = _Banca(estado, agora, eventos, graca=5.0)
    pedinte = banca.cliente(O_USUARIO)
    pedinte.sendall(b'{"cmd": "ping"}\n')
    banca.broker.step(timeout=0.5)
    pedinte.close()
    banca.broker.step(timeout=0.5)
    muda = banca.cliente(O_USUARIO)
    agora[0] += 5.0 + 1.0
    banca.broker.tique_da_entrega()
    assert estado.entregue, "a conexão que só chegou e calou segurou a graça"
    agora[0] += hb.PRAZO_DA_CONEXAO_MUDA_S
    banca.broker.tique_da_entrega()
    assert [c["motivo"] for c in _linhas_de(eventos, "peer_solto")] == ["sem_pedido_no_prazo"]
    muda.settimeout(2.0)
    assert muda.recv(16) == b""


def test_a_conexao_que_pediu_algo_nao_cai_por_prazo(logind: LogindFalso) -> None:
    logind.na_frente("c2", O_USUARIO)
    agora = [100.0]
    eventos: list[tuple[str, dict[str, object]]] = []
    banca = _Banca(_estado_b7(agora, eventos), agora, eventos, graca=30.0)
    ponta = banca.cliente(O_USUARIO)
    ponta.sendall(b'{"cmd": "ping"}\n')
    banca.broker.step(timeout=0.5)
    agora[0] += 10 * hb.PRAZO_DA_CONEXAO_MUDA_S
    banca.broker.tique_da_entrega()
    assert not _linhas_de(eventos, "peer_solto")


def test_o_timeout_de_uma_resposta_nao_fecha_a_lease(pasta_curta: Path) -> None:
    caminho = str(pasta_curta / "s")
    escuta = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    escuta.bind(caminho)
    escuta.listen(8)
    conexoes: list[int] = []

    def servidor() -> None:
        escuta.settimeout(5.0)
        try:
            conexao, _ = escuta.accept()
        except OSError:
            return
        conexoes.append(1)
        leitor = conexao.makefile("rb")
        leitor.readline()
        time.sleep(0.5)
        conexao.sendall(b'{"ok": false, "error": "atrasada"}\n')
        leitor.readline()
        conexao.sendall(b'{"ok": true}\n')
        try:
            escuta.settimeout(0.5)
            segunda, _ = escuta.accept()
            conexoes.append(1)
            segunda.close()
        except OSError:
            return

    thread = threading.Thread(target=servidor, daemon=True)
    thread.start()
    cliente = HidrawBrokerClient(caminho, timeout_s=0.2)
    try:
        assert cliente.ping() is False
        time.sleep(0.6)
        assert cliente.ping() is True, "a resposta atrasada tem de ser descartada, não lida"
    finally:
        cliente.close()
        thread.join(timeout=5)
        escuta.close()
    assert len(conexoes) == 1, "o timeout de uma resposta fechou a conexão, que é a lease"


CHAVE = leitura.CHAVE


QUADRO = struct.Struct("llHHi")


EV_KEY, EV_SYN = 1, 0


SYN_REPORT, SYN_DROPPED = 0, 3


TECLA_A, TECLA_B, TECLA_FORA = 30, 31, 44


class _OpsDePipe(hb.FsAclOps):
    def __init__(self, mesa: leitura._Mesa) -> None:
        super().__init__(dev_input_root=str(mesa.dev), sys_class_input=str(mesa.sys))
        self.escritas: list[int] = []
        self.prisoes: list[bool] = []
        self.no_do_kernel: set[int] = set()

    def open_acionador(self, node: str, base: str, chave: str) -> int:
        leitura_, escrita = os.pipe()
        self.escritas.append(escrita)
        return leitura_

    def prender_acionador(self, fd: int, prender: bool) -> None:
        self.prisoes.append(prender)

    def teclas_apertadas(self, fd: int) -> set[int]:
        return set(self.no_do_kernel)

    def escrever(self, *eventos: tuple[int, int, int]) -> None:
        dado = b"".join(QUADRO.pack(1, 2, tipo, codigo, valor) for tipo, codigo, valor in eventos)
        os.write(self.escritas[-1], dado)

    def fechar_tudo(self) -> None:
        for fd in self.escritas:
            with contextlib.suppress(OSError):
                os.close(fd)


class _CenaB8:
    def __init__(self, tmp_path: Path, linhas_da_lista: list[str]) -> None:
        self.mesa = leitura._Mesa(tmp_path)
        self.no = self.mesa.no("event3")
        self.lista = self.mesa.autorizados
        self.escrever_a_lista(linhas_da_lista)
        self.ops = _OpsDePipe(self.mesa)
        self.estado = self.mesa.broker()
        self.estado._ops = self.ops
        self.aberturas: list[socket.socket] = []

    def escrever_a_lista(self, linhas: list[str]) -> None:
        self.lista.write_text("".join(f"{linha}\n" for linha in linhas), encoding="ascii")
        self.lista.chmod(0o644)

    def pedir(self, *, aprender: bool = False) -> tuple[dict[str, Any], int | None]:
        pedido: dict[str, Any] = {"cmd": "open", "node": self.no, "acionador": CHAVE}
        if aprender:
            pedido["aprender"] = True
        resposta, fd = self.estado.handle_line(1, leitura.UID, json.dumps(pedido).encode())
        return dict(resposta), fd

    def abrir(self, *, aprender: bool = False) -> tuple[maquina.AparelhoRetransmitido, Any]:
        resposta, fd = self.pedir(aprender=aprender)
        assert resposta["ok"] and fd is not None, resposta
        (_rid, relay), = self.estado.retransmissores_novos()
        return maquina.AparelhoRetransmitido(socket.socket(fileno=fd), self.no), relay

    def encerrar(self) -> None:
        self.estado.soltar_os_retransmissores()
        self.ops.fechar_tudo()


def _lido(aparelho: maquina.AparelhoRetransmitido) -> list[tuple[int, int, int]]:
    achados: list[tuple[int, int, int]] = []
    while (ev := aparelho.read_one()) is not None:
        achados.append((ev.type, ev.code, ev.value))
    return achados


@pytest.fixture
def cena(tmp_path: Path):  # type: ignore[no-untyped-def]
    vivas: list[_CenaB8] = []

    def nova(linhas: list[str]) -> _CenaB8:
        c = _CenaB8(tmp_path, linhas)
        vivas.append(c)
        return c

    yield nova
    for c in vivas:
        c.encerrar()


def test_o_cliente_recebe_so_as_teclas_declaradas(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A},{TECLA_B}"])
    aparelho, relay = c.abrir()
    c.ops.escrever((EV_KEY, TECLA_FORA, 1), (EV_SYN, SYN_REPORT, 0),
                   (EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0),
                   (EV_KEY, TECLA_FORA, 0), (EV_SYN, SYN_REPORT, 0),
                   (EV_KEY, TECLA_B, 1), (EV_KEY, TECLA_B, 0), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert _lido(aparelho) == [
        (EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0),
        (EV_KEY, TECLA_B, 1), (EV_KEY, TECLA_B, 0), (EV_SYN, SYN_REPORT, 0)]
    assert aparelho.active_keys() == [TECLA_A]


def test_o_pedido_nao_manda_fd_de_evdev_e_o_laco_real_alimenta_o_fluxo(
        cena: Any, tmp_path: Path) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    nosso, do_cliente = socket.socketpair()
    broker = hb.Broker(c.estado, peercred_fn=lambda _s: (os.getpid(), leitura.UID, 0),
                       log=lambda *_a, **_k: None)
    assert broker.register_client(nosso) is not None
    do_cliente.send(json.dumps({"cmd": "open", "node": c.no, "acionador": CHAVE}).encode() + b"\n")
    broker.step(1.0)
    _dado, ancilar, _flags, _addr = do_cliente.recvmsg(4096, socket.CMSG_SPACE(4 * 4))
    fds = [fd for nivel, tipo, bruto in ancilar
           if (nivel, tipo) == (socket.SOL_SOCKET, socket.SCM_RIGHTS)
           for (fd,) in struct.iter_unpack("i", bruto[:len(bruto) - len(bruto) % 4])]
    assert len(fds) == 1
    modo = os.fstat(fds[0]).st_mode
    assert stat.S_ISSOCK(modo) and not stat.S_ISCHR(modo)
    aparelho = maquina.AparelhoRetransmitido(socket.socket(fileno=fds[0]), c.no)

    c.ops.escrever((EV_KEY, TECLA_A, 1), (EV_KEY, TECLA_FORA, 1), (EV_SYN, SYN_REPORT, 0))
    broker.step(1.0)
    assert _lido(aparelho) == [(EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0)]
    aparelho.close()
    broker.step(1.0)
    assert c.estado.retransmissor(1) is None, "o fim do socket do cliente tem de fechar o nó"
    c.estado.soltar_os_retransmissores()


def test_o_bilhete_ensina_uma_tecla_e_se_gasta(cena: Any) -> None:
    c = cena([f"{CHAVE} aprende={int(time.time()) + 60}"])
    aparelho, relay = c.abrir(aprender=True)
    c.ops.escrever((EV_KEY, TECLA_FORA, 1), (EV_SYN, SYN_REPORT, 0),
                   (EV_KEY, TECLA_FORA, 0), (EV_SYN, SYN_REPORT, 0),
                   (EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert _lido(aparelho) == [
        (EV_KEY, TECLA_FORA, 1), (EV_SYN, SYN_REPORT, 0),
        (EV_KEY, TECLA_FORA, 0), (EV_SYN, SYN_REPORT, 0)]
    assert hb.ler_a_lista_dos_acionadores(str(c.lista))[CHAVE] == hb.AutorizacaoDoAcionador(
        frozenset({TECLA_FORA}), None)
    c.ops.escrever((EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert _lido(aparelho) == []
    assert c.lista.read_text(encoding="ascii") == f"{CHAVE} {TECLA_FORA}\n"


def test_o_fluxo_de_uso_nao_aprende_nem_com_o_bilhete_de_pe(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A} aprende={int(time.time()) + 60}"])
    aparelho, relay = c.abrir()
    c.ops.escrever((EV_KEY, TECLA_FORA, 1), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert _lido(aparelho) == []
    assert c.lista.read_text(encoding="ascii").split()[1] == str(TECLA_A)
    assert hb.ler_a_lista_dos_acionadores(str(c.lista))[CHAVE].teclas == {TECLA_A}


@pytest.mark.parametrize("linha", [
    f"{CHAVE} {TECLA_A}", f"{CHAVE} aprende=1", f"{CHAVE}"], ids=["so-teclas", "vencido", "nu"])
def test_aprender_sem_o_bilhete_de_pe_e_recusado(cena: Any, linha: str) -> None:
    c = cena([linha])
    resposta, fd = c.pedir(aprender=True)
    assert fd is None and resposta["error"] == "reject_nao_autorizado", resposta


def test_so_o_bilhete_sem_teclas_nao_serve_o_uso_normal(cena: Any) -> None:
    c = cena([f"{CHAVE} aprende={int(time.time()) + 60}"])
    resposta, fd = c.pedir()
    assert fd is None and resposta["error"] == "reject_nao_autorizado", resposta


def test_o_syn_dropped_e_resolvido_no_broker_e_o_cliente_nunca_o_ve(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A},{TECLA_B}"])
    aparelho, relay = c.abrir()
    c.ops.escrever((EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert _lido(aparelho) == [(EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0)]

    c.ops.no_do_kernel = {TECLA_B, TECLA_FORA}
    c.ops.escrever((EV_SYN, SYN_DROPPED, 0), (EV_KEY, TECLA_FORA, 0), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    recebido = _lido(aparelho)
    assert (EV_SYN, SYN_DROPPED, 0) not in recebido
    assert recebido == [(EV_KEY, TECLA_A, 0), (EV_KEY, TECLA_B, 1), (EV_SYN, SYN_REPORT, 0)]
    assert aparelho.active_keys() == [TECLA_B]


def test_tirar_a_chave_da_lista_encerra_o_fluxo(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    aparelho, relay = c.abrir()
    agora = {"t": time.time()}
    relay._relogio = lambda: agora["t"]
    c.ops.escrever((EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert hb.retirar_o_acionador_autorizado(CHAVE, str(c.lista))
    agora["t"] += hb.RELER_A_LISTA_A_CADA_S + 1
    c.ops.escrever((EV_KEY, TECLA_A, 0), (EV_SYN, SYN_REPORT, 0))
    assert not relay.andar()
    assert _lido(aparelho)[:2] == [(EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0)]


def test_o_cliente_prende_e_solta_o_teclado_pelo_socket(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    aparelho, relay = c.abrir()
    aparelho.grab()
    assert relay.andar()
    aparelho.ungrab()
    assert relay.andar()
    assert c.ops.prisoes == [True, False]


def test_o_fim_do_fluxo_levanta_oserror_no_cliente(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    aparelho, relay = c.abrir()
    relay.fechar()
    with pytest.raises(OSError) as erro:
        aparelho.read_one()
    assert erro.value.errno == errno.ENODEV
    aparelho.close()


def test_o_aparelho_que_sai_do_nó_encerra_o_fluxo(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    _aparelho, relay = c.abrir()
    os.close(c.ops.escritas[-1])
    assert not relay.andar()


def test_o_fd_servido_que_nao_e_o_fluxo_e_recusado_no_cliente() -> None:
    leitura_, escrita = os.pipe()
    os.close(escrita)
    with pytest.raises(OSError) as erro:
        maquina._aparelho_retransmitido(leitura_, "/dev/input/event3")
    assert erro.value.errno in (errno.EPROTOTYPE, errno.ENOTSOCK)
    os.close(leitura_)


def test_o_socket_de_outro_tipo_recusado_fica_aberto_para_quem_chamou_fechar() -> None:
    errado, par = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    fd = errado.detach()
    try:
        with pytest.raises(OSError) as erro:
            maquina._aparelho_retransmitido(fd, "/dev/input/event3")
        assert erro.value.errno == errno.EPROTOTYPE
        assert stat.S_ISSOCK(os.fstat(fd).st_mode), "a recusa fechou o fd que é de quem chamou"
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)
        par.close()


def _broker_com_fluxo(c: Any) -> tuple[hb.Broker, socket.socket, maquina.AparelhoRetransmitido]:
    broker = hb.Broker(c.estado, peercred_fn=lambda _s: (os.getpid(), leitura.UID, 0),
                       log=lambda *_a, **_k: None)
    nosso, do_cliente = socket.socketpair()
    assert broker.register_client(nosso) is not None
    do_cliente.send(json.dumps({"cmd": "open", "node": c.no, "acionador": CHAVE}).encode() + b"\n")
    broker.step(1.0)
    _dado, ancilar, _flags, _addr = do_cliente.recvmsg(4096, socket.CMSG_SPACE(4))
    (fd,) = struct.unpack("i", ancilar[0][2][:4])
    return broker, do_cliente, maquina.AparelhoRetransmitido(socket.socket(fileno=fd), c.no)


def test_a_troca_de_usuario_fecha_o_fluxo_da_conta_que_ficou_atras(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    broker, conexao, aparelho = _broker_com_fluxo(c)
    try:
        c.estado.allowed_uid = None
        broker._soltar_quem_ficou_atras(leitura.UID + 1)
        assert c.estado.retransmissor(1) is None, "o fluxo da conta que ficou atrás seguiu vivo"
        with pytest.raises(OSError):
            aparelho.read_one()
    finally:
        aparelho.close()
        conexao.close()


def test_o_tique_da_troca_fecha_o_fluxo_mesmo_sem_conexao_nenhuma(
        cena: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    broker, conexao, aparelho = _broker_com_fluxo(c)
    try:
        conexao.close()
        broker.step(1.0)
        assert not broker._peer_uids and c.estado.retransmissor(1) is not None
        monkeypatch.setattr(broker, "_ficou_atras", lambda uid, *_a: uid == leitura.UID)
        broker._soltar_na_troca()
        assert c.estado.retransmissor(1) is None, "o fluxo sem conexão escapou do tique da troca"
    finally:
        aparelho.close()


def test_a_troca_poupa_o_fluxo_da_conta_da_frente(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    broker, conexao, aparelho = _broker_com_fluxo(c)
    try:
        c.estado.allowed_uid = None
        broker._soltar_quem_ficou_atras(leitura.UID)
        assert c.estado.retransmissor(1) is not None
    finally:
        aparelho.close()
        conexao.close()


def test_o_cliente_que_recebe_o_fd_errado_o_fecha_e_diz_a_frase_do_aparelho(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import evdev

    mesa = leitura._Mesa(tmp_path)
    mesa.no("event3")
    monkeypatch.setattr(maquina, "RAIZ_DAS_ENTRADAS", str(mesa.sys))
    monkeypatch.setattr(evdev, "InputDevice", leitura._recusar)
    leitura_, escrita = os.pipe()
    os.close(escrita)
    with pytest.raises(maquina.AparelhoNaoAbreError):
        maquina.abrir_o_aparelho_de_entrada(
            "event3", pedir_ao_broker=lambda _n, _c: (leitura_, ""))
    with pytest.raises(OSError):
        os.fstat(leitura_)


def test_o_teto_de_fluxos_recusa_o_de_alem(cena: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    monkeypatch.setattr(hb, "MAXIMO_DE_RETRANSMISSORES", 1)
    _aparelho, _relay = c.abrir()
    resposta, fd = c.pedir()
    assert fd is None and resposta["error"] == "reject_demais_acionadores"


def test_as_teclas_apertadas_do_kernel_saem_do_mapa_de_bits(
        monkeypatch: pytest.MonkeyPatch) -> None:
    def ioctl(_fd: int, _pedido: int, buf: bytearray, _mut: bool) -> None:
        buf[TECLA_A // 8] |= 1 << (TECLA_A % 8)
        buf[0x2FE // 8] |= 1 << (0x2FE % 8)

    monkeypatch.setattr(hb.fcntl, "ioctl", ioctl)
    assert hb.FsAclOps.teclas_apertadas(0) == {TECLA_A, 0x2FE}


def test_a_lista_le_as_teclas_o_bilhete_e_ignora_o_lixo(tmp_path: Path) -> None:
    lista = tmp_path / "autorizados"
    lista.write_text(
        f"{CHAVE} 30,31 aprende=99\nlixo\n046d:c31c:0123abcd 5 900 x\n0000:0000:00000000 1000\n",
        encoding="ascii")
    lista.chmod(0o644)
    lido = hb.ler_a_lista_dos_acionadores(str(lista))
    assert lido[CHAVE] == hb.AutorizacaoDoAcionador(frozenset({30, 31}), 99.0)
    assert lido["046d:c31c:0123abcd"].teclas == {5}
    assert lido["0000:0000:00000000"].teclas == frozenset()
    assert not lido[CHAVE].aprende(100.0) and lido[CHAVE].aprende(98.0)


def test_aprender_a_tecla_respeita_o_teto_e_o_bilhete(tmp_path: Path) -> None:
    lista = tmp_path / "autorizados"
    cheias = ",".join(str(n) for n in range(hb.MAXIMO_DE_TECLAS_DO_ACIONADOR))
    lista.write_text(f"{CHAVE} {cheias} aprende=2000\n", encoding="ascii")
    lista.chmod(0o644)
    assert not hb.aprender_a_tecla(CHAVE, 700, str(lista), 1000.0)
    assert not hb.aprender_a_tecla(CHAVE, 5, str(lista), 3000.0)
    assert hb.aprender_a_tecla(CHAVE, 5, str(lista), 1000.0)
    assert "aprende" not in lista.read_text(encoding="ascii")
    assert not hb.aprender_a_tecla(CHAVE, 6, str(lista), 1000.0)


def test_autorizar_com_teclas_passa_a_chave_e_os_codigos_pelo_stdin(tmp_path: Path) -> None:
    ajudante = tmp_path / "acionador-raiz"
    ajudante.write_text("#!/bin/sh\n")
    ajudante.chmod(0o755)
    chamadas: list[str] = []

    def rodar(_argv: list[str], **kw: Any) -> Any:
        chamadas.append(kw["input"])
        return SimpleNamespace(returncode=0)

    assert maquina.autorizar_o_acionador(
        CHAVE, [31, 30, 30], pkexec="/usr/bin/pkexec", ajudante=str(ajudante),
        rodar=rodar) is None
    assert chamadas == [f"{CHAVE} 30,31\n"]
    for torta in ([], [768], [-1], list(range(65))):
        assert maquina.autorizar_o_acionador(
            CHAVE, torta, pkexec="/usr/bin/pkexec", ajudante=str(ajudante),
            rodar=rodar) == maquina.FRASE_O_APARELHO_NAO_ABRE
    assert len(chamadas) == 1


def test_o_pedido_de_aprender_so_vai_ao_broker_quando_o_clique_pede(
        monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: list[tuple[str, str, bool]] = []

    class _Cliente:
        def __init__(self, **_kw: Any) -> None:
            pass

        def abrir_acionador(self, no: str, chave: str, *, aprender: bool = False) -> Any:
            pedidos.append((no, chave, aprender))
            return None, "recusado"

        def close(self) -> None:
            pass

    import hefesto_dualsense4unix.integrations.hidraw_broker_client as cliente

    monkeypatch.setattr(cliente, "HidrawBrokerClient", _Cliente)
    assert maquina._pedir_o_acionador_ao_broker("/dev/input/event3", CHAVE) == (None, "recusado")
    maquina._pedir_o_acionador_ao_broker("/dev/input/event3", CHAVE, True)
    assert [p[2] for p in pedidos] == [False, True]


def test_esperar_a_proxima_tecla_abre_o_aparelho_para_aprender(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
    from tests.unit import test_pads_virtuais as usb

    usb._cena(a08, monkeypatch, usb._declarado())
    monkeypatch.setattr(a08, "_RAIZ_DAS_ENTRADAS", str(usb._sys_de_mentira(tmp_path / "input")))
    chamadas: list[tuple[str, dict[str, Any]]] = []

    def abrir(evento: str, **kw: Any) -> Any:
        chamadas.append((evento, kw))
        return SimpleNamespace(fd=-1, close=lambda: None)

    monkeypatch.setattr(maquina, "abrir_o_aparelho_de_entrada", abrir)
    monkeypatch.setattr(a08, "_ABRIR_O_EVENTO", None)
    monkeypatch.setattr(a08.fios, "soltar", lambda *_a: None)
    a08.usar_como_botoes(None, {"alvo": usb.CHAVE}, None)
    assert a08.acionador_nova_tecla(None, {}, None) == {"armou": True}
    assert chamadas == [("event7", {"aprender": True})]


def _trecho_do_uninstall() -> str:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    marca = '        if [[ "${KEEP_CONFIG}" -eq 1 ]]; then\n            log "preservando a lista'
    inicio = texto.index(marca)
    fim = texto.index("\n        fi\n", inicio) + len("\n        fi\n")
    return texto[inicio:fim]


@pytest.mark.parametrize(("keep", "apaga"), [(1, False), (0, True)])
def test_o_uninstall_preserva_a_lista_sem_purge_config(keep: int, apaga: bool) -> None:
    roteiro = (
        "log() { :; }\nsudo() { printf '%s\\n' \"$*\"; }\n"
        f"KEEP_CONFIG={keep}\n{_trecho_do_uninstall()}")
    feito = subprocess.run(["bash", "-c", roteiro], capture_output=True, text=True, check=False,
                           timeout=30)
    assert feito.returncode == 0, feito.stderr
    assert ("rm -rf /var/lib/hefesto-dualsense4unix/acionadores" in feito.stdout) is apaga
    assert not re.search(r"^\s*sudo rm -rf /var/lib/hefesto-dualsense4unix/acionadores",
                         (RAIZ / "uninstall.sh").read_text(encoding="utf-8").replace(
                             _trecho_do_uninstall(), ""), re.M)


UID_B9 = os.getuid()


TECLAS_DE_CONTROLE = "7fdb000000000000 0 0 0 0"


TECLAS_DE_MOUSE = "1f0000 0 0 0 0"


MAC_ADAPTADOR = "aa:bb:cc:00:00:01"


MAC_CONTROLE = "e8:47:3a:00:00:07"


def _chr_stat(_caminho: str) -> Any:
    return SimpleNamespace(st_mode=stat.S_IFCHR | 0o660, st_rdev=os.makedev(237, 3))


def _arvore(
    tmp_path: Path,
    *,
    hid_id: str = "0003:0000057E:00002009",
    pai: str = "real",
    teclas: str | None = TECLAS_DE_CONTROLE,
    phys: str = "usb-0000:00:14.0-1/input0",
    uniq: str = "",
    adaptadores: tuple[str, ...] = (MAC_ADAPTADOR,),
) -> tuple[str, dict[str, str]]:
    dev = tmp_path / "dev"
    dev.mkdir()
    (dev / "hidraw3").touch()
    classe = tmp_path / "sys" / "class" / "hidraw" / "hidraw3"
    classe.mkdir(parents=True)
    (classe / "dev").write_text("237:3\n", encoding="ascii")
    if pai == "real":
        alvo = tmp_path / "sys" / "devices" / "pci0000:00" / "usb1" / "0003:057E:2009.0001"
    elif pai == "uhid":
        alvo = tmp_path / "sys" / "devices" / "virtual" / "misc" / "uhid" / "0005:057E:2009.0002"
    elif pai == "gadget":
        usb = tmp_path / "sys" / "devices" / "platform" / "vhci_hcd.0" / "usb3" / "3-1"
        usb.mkdir(parents=True)
        (usb / "serial").write_text("hefesto-pad-1\n", encoding="ascii")
        alvo = usb / "3-1:1.0" / "0003:057E:2009.0009"
    else:
        alvo = tmp_path / "sys" / "devices" / "virtual" / "input" / "input55"
    alvo.mkdir(parents=True)
    (classe / "device").symlink_to(alvo)
    (alvo / "uevent").write_text(
        f"DRIVER=nintendo\nHID_ID={hid_id}\nHID_NAME=Controle\nHID_PHYS={phys}\nHID_UNIQ={uniq}\n",
        encoding="ascii",
    )
    if teclas is not None:
        capacidades = alvo / "input" / "input20" / "capabilities"
        capacidades.mkdir(parents=True)
        (capacidades / "key").write_text(teclas + "\n", encoding="ascii")
    bluetooth = tmp_path / "sys" / "class" / "bluetooth"
    for indice, endereco in enumerate(adaptadores):
        (bluetooth / f"hci{indice}").mkdir(parents=True)
        (bluetooth / f"hci{indice}" / "address").write_text(endereco + "\n", encoding="ascii")
    return str(dev / "hidraw3"), {
        "dev_root": str(dev),
        "sys_class_hidraw": str(tmp_path / "sys" / "class" / "hidraw"),
        "sys_class_bluetooth": str(bluetooth),
    }


def _valida(no: str, raizes: dict[str, str]) -> str | None:
    return validate_external_node(
        no,
        dev_root=raizes["dev_root"],
        sys_class_hidraw=raizes["sys_class_hidraw"],
        sys_class_bluetooth=raizes["sys_class_bluetooth"],
        stat_fn=_chr_stat,
    )


@pytest.mark.parametrize(
    "hid_id",
    ["0003:0000057E:00002009", "0005:0000057E:00002009", "0003:00002DC8:00003106"],
)
def test_o_controle_de_fora_pelo_cabo_e_pelo_radio_e_aceito(tmp_path: Path, hid_id: str) -> None:
    no, raizes = _arvore(tmp_path, hid_id=hid_id)
    assert _valida(no, raizes) == "hidraw3"


def test_o_controle_de_fora_pelo_uhid_do_radio_e_aceito(tmp_path: Path) -> None:
    no, raizes = _arvore(
        tmp_path, hid_id="0005:0000057E:00002009", pai="uhid", phys=MAC_ADAPTADOR, uniq=MAC_CONTROLE
    )
    assert _valida(no, raizes) == "hidraw3"


@pytest.mark.parametrize(
    "hid_id", ["0003:0000054C:00000CE6", "0003:0000057E:00002009", "0003:00002DC8:00003106"]
)
def test_o_pad_virtual_do_hefesto_no_vhci_nunca_e_controle_de_fora(
    tmp_path: Path, hid_id: str
) -> None:
    no, raizes = _arvore(tmp_path, hid_id=hid_id, pai="gadget")
    assert _valida(no, raizes) is None


@pytest.mark.parametrize(
    ("motivo", "kwargs"),
    [
        ("mouse sem tecla de controle", {"teclas": TECLAS_DE_MOUSE}),
        ("sem nó de entrada", {"teclas": None}),
        ("o DualSense é do outro validador", {"hid_id": "0003:0000054C:00000CE6"}),
        ("barramento fora do USB e do rádio", {"hid_id": "0018:0000057E:00002009"}),
        ("entrada virtual do kernel", {"pai": "virtual"}),
        ("uhid que diz cabo", {"pai": "uhid", "phys": MAC_ADAPTADOR, "uniq": MAC_CONTROLE}),
        (
            "uhid com a marca do pad do Hefesto",
            {
                "hid_id": "0005:0000057E:00002009",
                "pai": "uhid",
                "phys": f"{VPAD_PHYS_PREFIX}0",
                "uniq": MAC_CONTROLE,
            },
        ),
        (
            "uhid sem endereço de rádio",
            {"hid_id": "0005:0000057E:00002009", "pai": "uhid", "phys": "x", "uniq": "y"},
        ),
        (
            "uhid de adaptador que não existe",
            {
                "hid_id": "0005:0000057E:00002009",
                "pai": "uhid",
                "phys": "aa:bb:cc:00:00:09",
                "uniq": MAC_CONTROLE,
            },
        ),
    ],
)
def test_o_que_nao_e_controle_de_fora_e_recusado(
    tmp_path: Path, motivo: str, kwargs: dict[str, Any]
) -> None:
    no, raizes = _arvore(tmp_path, **kwargs)
    assert _valida(no, raizes) is None, motivo


class _Disco:
    def __init__(self) -> None:
        self.modo = 0o660
        self.acl: bytes | None = b"acl-de-antes"
        self.pai = "/sys/devices/pro-controller"
        self.toques = 0

    def pai_hid_do_no(self, base: str) -> str:
        return self.pai

    def esconder_externo(self, node: str, base: str, pai: str) -> tuple[int, bytes | None]:
        if pai != self.pai:
            raise FileNotFoundError(node)
        antes = (self.modo, self.acl)
        self.modo, self.acl = 0o600, None
        self.toques += 1
        return antes

    def devolver_externo(
        self, node: str, base: str, pai: str, modo: int, acl: bytes | None
    ) -> None:
        if pai != self.pai:
            raise FileNotFoundError(node)
        self.modo, self.acl = modo, acl
        self.toques += 1


def _o_no(disco: _Disco) -> tuple[int, bytes | None]:
    return disco.modo, disco.acl


def _estado_b9(tmp_path: Path, disco: _Disco, **kwargs: Any) -> BrokerState:
    lista = tmp_path / "sys-class-hidraw"
    (lista / "hidraw3").mkdir(parents=True, exist_ok=True)
    return BrokerState(
        allowed_uid=UID_B9,
        ops=disco,
        validator=lambda _n: None,
        validator_externo=lambda n: "hidraw3" if n == "/dev/hidraw3" else None,
        externos_path=str(tmp_path / "externos"),
        dev_root="/dev",
        sys_class_hidraw=str(lista),
        log=lambda *_a, **_k: None,
        sleep_fn=lambda _s: None,
        **kwargs,
    )


def _pede_b9(st: BrokerState, conn: int, cmd: str) -> dict[str, Any]:
    pedido = json.dumps({"cmd": cmd, "node": "/dev/hidraw3"}).encode()
    resposta, fd = st.handle_line(conn, UID_B9, pedido)
    assert fd is None
    return dict(resposta)


def test_o_hide_fecha_e_o_ultimo_restore_devolve_o_que_havia(tmp_path: Path) -> None:
    disco = _Disco()
    st = _estado_b9(tmp_path, disco)
    assert _pede_b9(st, 1, "hide") == {
        "ok": True, "cmd": "hide", "node": "/dev/hidraw3", "state": "hidden"
    }
    assert (disco.modo, disco.acl) == (0o600, None)
    assert _pede_b9(st, 2, "hide")["state"] == "hidden"
    assert _pede_b9(st, 1, "restore")["state"] == "hidden"
    assert (disco.modo, disco.acl) == (0o600, None)
    assert _pede_b9(st, 2, "restore")["state"] == "exposed"
    assert (disco.modo, disco.acl) == (0o660, b"acl-de-antes")
    assert not (tmp_path / "externos").exists()


def test_o_hide_repetido_fecha_de_novo_sem_trocar_o_que_havia(tmp_path: Path) -> None:
    disco = _Disco()
    st = _estado_b9(tmp_path, disco)
    _pede_b9(st, 1, "hide")
    disco.modo, disco.acl = 0o660, b"acl-que-o-udev-repos"
    _pede_b9(st, 1, "hide")
    assert _o_no(disco) == (0o600, None)
    _pede_b9(st, 1, "restore")
    assert (disco.modo, disco.acl) == (0o660, b"acl-de-antes")


def test_a_conexao_que_fecha_devolve_o_controle(tmp_path: Path) -> None:
    disco = _Disco()
    st = _estado_b9(tmp_path, disco)
    _pede_b9(st, 7, "hide")
    st.on_conn_closed(7)
    assert (disco.modo, disco.acl) == (0o660, b"acl-de-antes")
    assert st.externos == {}


def test_o_nome_reciclado_por_outro_aparelho_nao_e_tocado(tmp_path: Path) -> None:
    disco = _Disco()
    st = _estado_b9(tmp_path, disco)
    _pede_b9(st, 1, "hide")
    disco.pai, disco.modo, disco.acl = "/sys/devices/outro-aparelho", 0o600, b"do-outro"
    toques = disco.toques
    assert _pede_b9(st, 1, "restore")["state"] == "gone"
    assert (disco.modo, disco.acl, disco.toques) == (0o600, b"do-outro", toques)
    assert st.externos == {}


def test_o_broker_novo_herda_a_lista_e_devolve_o_que_ficou_sem_dono(tmp_path: Path) -> None:
    disco = _Disco()
    velho = _estado_b9(tmp_path, disco)
    _pede_b9(velho, 1, "hide")
    gravado = json.loads((tmp_path / "externos").read_text(encoding="utf-8"))
    assert gravado["/dev/hidraw3"]["modo"] == 0o660
    novo = _estado_b9(tmp_path, disco)
    assert sorted(novo.externos) == ["/dev/hidraw3"]
    assert novo.devolver_os_externos_sem_dono() == ["/dev/hidraw3"]
    assert (disco.modo, disco.acl) == (0o660, b"acl-de-antes")
    assert not (tmp_path / "externos").exists()


def test_o_desligar_do_broker_devolve_e_o_reinicio_pedido_nao(tmp_path: Path) -> None:
    disco = _Disco()
    st = _estado_b9(tmp_path, disco, reinicio_sem_abrir=lambda: True)
    _pede_b9(st, 1, "hide")
    st.restore_everything()
    assert disco.modo == 0o600
    assert sorted(_estado_b9(tmp_path, disco).externos) == ["/dev/hidraw3"]
    st = _estado_b9(tmp_path, disco, reinicio_sem_abrir=lambda: False)
    assert st.restore_everything() == ["/dev/hidraw3"]
    assert (disco.modo, disco.acl) == (0o660, b"acl-de-antes")


def test_o_cinto_do_broker_morto_devolve_a_lista(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    disco = _Disco()
    caminho = tmp_path / "externos"
    _pede_b9(_estado_b9(tmp_path, disco), 1, "hide")
    monkeypatch.setenv(hb.ALLOWED_UID_ENV, str(UID_B9))
    monkeypatch.setattr(hb, "EXTERNOS_PATH", str(caminho))
    monkeypatch.setattr(hb, "DEV_ROOT", "/dev")
    monkeypatch.setattr(hb, "FsAclOps", lambda **_kw: disco)
    monkeypatch.setattr(hb, "reinicio_sem_abrir_pedido", lambda *a, **k: False)
    monkeypatch.setattr(hb, "restore_all_physical", lambda **_kw: [])
    monkeypatch.setattr(hb, "fechar_todo_fisico", lambda **_kw: [])
    monkeypatch.setattr(hb, "entrega_herdada", lambda *_a: False)
    assert hb.main(["--restore-all-and-exit"]) == 0
    assert (disco.modo, disco.acl) == (0o660, b"acl-de-antes")
    assert not caminho.exists()


class _DiscoComDualSense(_Disco):
    def __init__(self) -> None:
        super().__init__()
        self.fechados = 0

    def hide(self, node: str, base: str) -> None:
        self.fechados += 1

    def restore(self, node: str, base: str, uid: int) -> None:
        self.fechados -= 1

    def is_exposed_to(self, node: str, uid: int) -> bool:
        return True


def test_o_nome_do_controle_de_fora_que_virou_dualsense_restaura_pelo_caminho_dele(
    tmp_path: Path,
) -> None:
    disco = _DiscoComDualSense()
    lista = tmp_path / "sys-class-hidraw"
    (lista / "hidraw3").mkdir(parents=True)
    e_dualsense = {"agora": False}
    st = BrokerState(
        allowed_uid=UID_B9,
        ops=disco,
        validator=lambda n: "hidraw3" if e_dualsense["agora"] else None,
        validator_externo=lambda n: None if e_dualsense["agora"] else "hidraw3",
        externos_path=str(tmp_path / "externos"),
        dev_root="/dev",
        sys_class_hidraw=str(lista),
        log=lambda *_a, **_k: None,
        sleep_fn=lambda _s: None,
    )
    assert _pede_b9(st, 1, "hide")["state"] == "hidden"
    disco.pai, e_dualsense["agora"] = "/sys/devices/dualsense", True
    assert _pede_b9(st, 2, "hide")["state"] == "hidden"
    assert "/dev/hidraw3" in st.hidden
    resposta = _pede_b9(st, 2, "restore")
    assert resposta["ok"] is True
    assert resposta["state"] != "gone"
    assert "/dev/hidraw3" not in st.hidden
    assert st.externos == {}
    assert not (tmp_path / "externos").exists()


def test_o_dualsense_continua_no_caminho_dele(tmp_path: Path) -> None:
    disco = _Disco()
    st = _estado_b9(tmp_path, disco)
    st._validator_externo = lambda _n: None
    resposta = _pede_b9(st, 1, "hide")
    assert resposta["ok"] is False
    assert resposta["error"] == "reject_not_physical_dualsense"
    assert st.externos == {}


def test_as_operacoes_reais_guardam_e_devolvem_o_modo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = tmp_path / "hidraw3"
    no.touch()
    os.chmod(no, 0o664)
    classe = tmp_path / "classe" / "hidraw3"
    classe.mkdir(parents=True)
    (classe / "dev").write_text("0:0\n", encoding="ascii")
    ops = FsAclOps(sys_class_hidraw=str(tmp_path / "classe"))
    monkeypatch.setattr(FsAclOps, "_e_char_device", staticmethod(lambda _m: True))
    pai = {"agora": "/sys/devices/pro-controller"}
    monkeypatch.setattr(ops, "pai_hid_do_no", lambda _b: pai["agora"])
    modo, acl = ops.esconder_externo(str(no), "hidraw3", "/sys/devices/pro-controller")
    assert (modo, acl) == (0o664, None)
    assert stat.S_IMODE(no.stat().st_mode) == 0o600
    pai["agora"] = "/sys/devices/outro"
    with pytest.raises(FileNotFoundError):
        ops.devolver_externo(str(no), "hidraw3", "/sys/devices/pro-controller", modo, acl)
    assert stat.S_IMODE(no.stat().st_mode) == 0o600
    pai["agora"] = "/sys/devices/pro-controller"
    ops.devolver_externo(str(no), "hidraw3", "/sys/devices/pro-controller", modo, acl)
    assert stat.S_IMODE(no.stat().st_mode) == 0o664


def test_a_lista_torta_no_disco_nao_vira_esconderijo(tmp_path: Path) -> None:
    caminho = tmp_path / "externos"
    caminho.write_text(json.dumps({
        "/dev/hidraw3": {"pai": "/sys/devices/a", "modo": 0o660, "acl": "0g"},
        "/dev/hidraw4": {"pai": "/sys/devices/b", "modo": 0o660, "acl": "abc"},
        "/dev/hidraw5": {"pai": "", "modo": 0o660, "acl": None},
        "/dev/hidraw6": {"pai": "/sys/devices/c", "modo": 0o100660, "acl": "0a0b"},
    }), encoding="utf-8")
    lidos = hb.ler_os_externos(str(caminho))
    assert lidos == {"/dev/hidraw6": hb._ExternoEscondido("/sys/devices/c", 0o660, b"\x0a\x0b")}


UID_B10 = os.getuid()


NO = "/dev/hidraw3"


MODOS = {"padrão": True, "histórico": False}


class _DiscoB10:
    def __init__(self, *, aberto: bool) -> None:
        self.fechados: set[str] = set() if aberto else {NO}
        self.aberturas: list[str] = []

    def hide(self, node: str, base: str) -> None:
        self.fechados.add(node)

    def restore(self, node: str, base: str, uid: int) -> None:
        self.aberturas.append(node)
        self.fechados.discard(node)

    def is_exposed_to(self, node: str, uid: int) -> bool:
        return node not in self.fechados

    def open_node(self, node: str, base: str) -> int:
        return os.open(os.devnull, os.O_RDONLY | os.O_CLOEXEC)

    def fechar_entradas(self, base: str) -> tuple[list[str], list[str]]:
        return ([], [])

    def abrir_entradas(self, base: str, uid: int) -> tuple[list[str], list[str]]:
        return ([], [])

    def entradas_abertas(self, base: str) -> list[str]:
        return []

    def entradas_fechadas_para(self, base: str, uid: int) -> list[str]:
        return []


def _estado_b10(tmp_path: Path, disco: _DiscoB10, *, no_nasce_fechado: bool, pedido: bool) -> BrokerState:
    lista = tmp_path / "sys-class-hidraw"
    (lista / "hidraw3").mkdir(parents=True, exist_ok=True)
    return BrokerState(
        allowed_uid=UID_B10,
        ops=disco,
        validator=lambda n: n.rsplit("/", 1)[-1] if n == NO else None,
        dev_root="/dev",
        sys_class_hidraw=str(lista),
        log=lambda *_a, **_k: None,
        sleep_fn=lambda _s: None,
        no_nasce_fechado=no_nasce_fechado,
        reinicio_sem_abrir=lambda: pedido,
    )


def _pede_b10(st: BrokerState, conn: int, payload: dict[str, Any]) -> dict[str, Any]:
    resposta, fd = st.handle_line(conn, UID_B10, json.dumps(payload).encode())
    if fd is not None:
        os.close(fd)
    return dict(resposta)


def _cinto(monkeypatch: pytest.MonkeyPatch, disco: _DiscoB10, *, no_nasce_fechado: bool) -> None:
    def _abrir_tudo(**_kw: Any) -> list[str]:
        for no in sorted(disco.fechados):
            disco.restore(no, no.rsplit("/", 1)[-1], UID_B10)
        return [NO]

    monkeypatch.setenv(hb.ALLOWED_UID_ENV, str(UID_B10))
    monkeypatch.setenv(hb.NO_NASCE_FECHADO_ENV, "1" if no_nasce_fechado else "0")
    monkeypatch.setattr(hb, "reinicio_sem_abrir_pedido", lambda *a, **k: True)
    monkeypatch.setattr(hb, "restore_all_physical", _abrir_tudo)
    monkeypatch.setattr(hb, "fechar_todo_fisico", lambda **_kw: [])
    monkeypatch.setattr(hb, "entrega_herdada", lambda *_a: False)
    assert hb.main(["--restore-all-and-exit"]) == 0


@pytest.mark.parametrize("modo", sorted(MODOS))
def test_o_reinicio_pedido_nao_abre_o_no_ate_o_hide_do_daemon_novo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, modo: str
) -> None:
    fechado_de_nascenca = MODOS[modo]
    disco = _DiscoB10(aberto=not fechado_de_nascenca)
    velho = _estado_b10(tmp_path, disco, no_nasce_fechado=fechado_de_nascenca, pedido=True)
    assert _pede_b10(velho, 1, {"cmd": "hide", "node": NO})["state"] == "hidden"
    disco.aberturas.clear()

    _cinto(monkeypatch, disco, no_nasce_fechado=fechado_de_nascenca)
    herdar = hb.o_reinicio_herda(no_nasce_fechado=fechado_de_nascenca)
    assert herdar is (not fechado_de_nascenca)
    repouso = hb._o_repouso_do_inicio(UID_B10, no_nasce_fechado=fechado_de_nascenca, herdar=herdar)
    assert repouso is False
    novo = _estado_b10(tmp_path, disco, no_nasce_fechado=fechado_de_nascenca, pedido=True)
    broker = hb.Broker(novo, None, log=lambda *_a, **_k: None)
    herdados = hb.herdar_no_reinicio(novo, broker, herdar=herdar)
    assert herdados == ([] if fechado_de_nascenca else [NO])
    assert (broker._sem_cliente_desde is not None) is bool(herdados)

    aberto = _pede_b10(novo, 7, {"cmd": "open", "node": NO})
    assert aberto["ok"] is True and aberto["state"] == "fechado"
    assert _pede_b10(novo, 7, {"cmd": "hide", "node": NO})["state"] == "hidden"
    assert disco.aberturas == [], "o nó abriu entre a morte do broker velho e o hide do novo"
    assert NO in disco.fechados


def test_sem_cliente_na_graca_o_historico_devolve_o_herdado(tmp_path: Path) -> None:
    disco = _DiscoB10(aberto=False)
    novo = _estado_b10(tmp_path, disco, no_nasce_fechado=False, pedido=True)
    assert novo.herdar_os_escondidos() == [NO]
    assert novo.entregar_ao_linux() == [NO]
    assert NO not in disco.fechados and not novo.herdados
    assert _pede_b10(novo, 9, {"cmd": "open", "node": NO})["state"] == "exposed"
    assert novo.entregar_ao_linux() == []
    assert disco.aberturas == [NO]


def test_o_herdado_que_o_daemon_adota_nao_volta_na_graca(tmp_path: Path) -> None:
    disco = _DiscoB10(aberto=False)
    novo = _estado_b10(tmp_path, disco, no_nasce_fechado=False, pedido=True)
    novo.herdar_os_escondidos()
    _pede_b10(novo, 3, {"cmd": "hide", "node": NO})
    assert novo.herdados == set()
    assert novo.entregar_ao_linux() == []
    assert disco.aberturas == []


@pytest.mark.parametrize("modo", sorted(MODOS))
def test_a_parada_de_verdade_abre_nos_dois_modos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, modo: str
) -> None:
    disco = _DiscoB10(aberto=False)
    _cinto(monkeypatch, disco, no_nasce_fechado=MODOS[modo])
    assert disco.aberturas == []
    monkeypatch.setattr(hb, "reinicio_sem_abrir_pedido", lambda *a, **k: False)
    assert hb.main(["--restore-all-and-exit"]) == 0
    assert disco.aberturas == [NO]


mesa_b11 = _mesa_de_mentira.mesa


GRACA = hb.GRACA_DA_ENTREGA_S


PRESENCA = "hefesto-dualsense4unix-presenca.service"


UNIT_PRESENCA = RAIZ / "assets" / PRESENCA


OS_DE_FORA = (("hidraw11", "pad"), ("hidraw12", "teclado"))


def _estado_b11(mesa_b11: Mesa, *, marca: Path | None = None) -> tuple[BrokerState, list[str]]:
    diario: list[str] = []
    st = BrokerState(
        allowed_uid=UID,
        ops=mesa_b11.ops(),
        dev_root=str(mesa_b11.dev),
        sys_class_hidraw=str(mesa_b11.sys_hidraw),
        sys_class_bluetooth=str(mesa_b11.bluetooth),
        dev_input_root=str(mesa_b11.dev_input),
        sys_class_input=str(mesa_b11.sys_input),
        log=lambda evento, **_campos: diario.append(evento),
        sleep_fn=lambda _s: None,
        no_nasce_fechado=True,
        marca_da_entrega=None if marca is None else str(marca),
    )
    return st, diario


def _nascer_todos(mesa_b11: Mesa) -> None:
    for n, (base, tipo) in enumerate((*OS_SEIS, *OS_DE_FORA), start=1):
        mesa_b11.nascer(base, tipo, n)


def _retrato_de_fora(mesa_b11: Mesa) -> list[tuple[str, tuple[int, bytes | None]]]:
    return [
        (no.name, _retrato(no))
        for base, _ in OS_DE_FORA
        for no in [mesa_b11.dev / base, *mesa_b11.aparelhos[base].entradas]
    ]


class Ensaio:
    def __init__(self, mesa_b11: Mesa, pasta: Path) -> None:
        self.mesa = mesa_b11
        self.relogio = Relogio()
        self.st, _ = _estado_b11(mesa_b11)
        self.eventos: list[str] = []
        self.sock_path = pasta / "b.sock"
        escuta = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        escuta.bind(str(self.sock_path))
        escuta.listen(4)
        self.broker = Broker(
            self.st,
            escuta,
            peercred_fn=lambda _s: (4242, UID, UID),
            log=lambda evento, **_k: self.eventos.append(evento),
            graca_da_entrega_s=GRACA,
            relogio=self.relogio,
        )

    def ping(self, pasta: Path, *argumentos: str) -> int:
        casa = pasta / "casa"
        casa.mkdir(exist_ok=True)
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(casa),
            "XDG_STATE_HOME": str(casa / "estado"),
            "XDG_CONFIG_HOME": str(casa / "config"),
            "XDG_RUNTIME_DIR": str(casa / "run"),
            "PYTHONPATH": os.environ.get("PYTHONPATH", ""),
            "HEFESTO_BROKER_SOCKET": str(self.sock_path),
        }
        processo = subprocess.Popen(
            [sys.executable, "-m", "hefesto_dualsense4unix.integrations.hidraw_broker_client",
             *argumentos],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        abertos = self.eventos.count("peer_accepted") - self.eventos.count("peer_closed")
        prazo = time.monotonic() + 30
        while time.monotonic() < prazo:
            self.broker.step(timeout=0.05)
            if processo.poll() is not None and self.eventos.count("peer_accepted") - \
                    self.eventos.count("peer_closed") <= abertos:
                break
        else:
            processo.kill()
            pytest.fail("o --ping não terminou")
        for _ in range(5):
            self.broker.step(timeout=0.02)
        return int(processo.returncode)

    def tique(self, segundos: float) -> None:
        self.relogio.passa(segundos)
        self.broker.tique_da_entrega()


@pytest.fixture
def pasta(tmp_path: Path) -> Path:
    caminho = tmp_path / "pres"
    caminho.mkdir()
    return caminho


@pytest.fixture
def ensaio(mesa_b11: Mesa, pasta: Path) -> Ensaio:
    _nascer_todos(mesa_b11)
    return Ensaio(mesa_b11, pasta)


def _os_seis_fechados(mesa_b11: Mesa) -> bool:
    return all(_fechado(no) for base, _ in OS_SEIS for no in _tudo_do_aparelho(mesa_b11, base))


def test_o_boot_sem_login_nunca_entrega(ensaio: Ensaio) -> None:
    ensaio.tique(GRACA * 20)
    assert ensaio.st.entregue is False
    assert _os_seis_fechados(ensaio.mesa)


def test_o_ping_da_presenca_entrega_os_seis_depois_da_graca(
    ensaio: Ensaio, pasta: Path
) -> None:
    de_fora = _retrato_de_fora(ensaio.mesa)
    assert ensaio.ping(pasta, "--ping") == 0
    assert "peer_accepted" in ensaio.eventos, "o --ping não chegou ao broker"
    ensaio.tique(GRACA - 1)
    assert ensaio.st.entregue is False
    assert _os_seis_fechados(ensaio.mesa)
    ensaio.tique(1.0)
    assert ensaio.st.entregue is True
    for base, tipo in OS_SEIS:
        for no in _tudo_do_aparelho(ensaio.mesa, base):
            assert _aberto_para_a_sessao(no), f"{tipo} {no.name} não voltou à sessão"
    assert _retrato_de_fora(ensaio.mesa) == de_fora, "a entrega tocou o pad ou o externo"


def test_com_o_hefesto_de_pe_o_ping_nao_entrega(ensaio: Ensaio, pasta: Path) -> None:
    daemon, ponta = socket.socketpair()
    assert ensaio.broker.register_client(daemon) is not None
    ponta.sendall(b'{"cmd": "ping"}\n')
    ensaio.broker.step(timeout=1.0)
    assert ensaio.ping(pasta, "--ping") == 0
    ensaio.tique(GRACA * 3)
    assert ensaio.st.entregue is False
    assert _os_seis_fechados(ensaio.mesa)


def test_o_ping_sem_broker_diz_que_nao_chegou(pasta: Path, mesa_b11: Mesa) -> None:
    b = Ensaio(mesa_b11, pasta)
    b.sock_path.unlink()
    assert b.ping(pasta, "--ping") != 0


def _diretivas(unit: Path, chave: str) -> list[str]:
    return [
        linha.split("=", 1)[1].strip()
        for linha in unit.read_text(encoding="utf-8").splitlines()
        if linha.startswith(f"{chave}=")
    ]


_SYSTEMCTL = """#!/bin/sh
printf '%s\\n' "$*" >> "{log}"
case "$*" in
  *is-enabled*) [ "$ESTADO_HABILITADO" = 1 ] ;;
  *is-failed*) [ "$ESTADO_FALHOU" = 1 ] ;;
  *) exit 3 ;;
esac
"""


@pytest.mark.parametrize(("habilitado", "falhou", "roda"), [
    (True, False, False),
    (False, False, True),
    (True, True, True),
])
def test_a_condicao_da_presenca(tmp_path: Path, habilitado: bool, falhou: bool,
                                roda: bool) -> None:
    (condicao,) = _diretivas(UNIT_PRESENCA, "ExecCondition")
    falsos = tmp_path / "bin"
    falsos.mkdir()
    log = tmp_path / "systemctl.log"
    sc = falsos / "systemctl"
    sc.write_text(_SYSTEMCTL.format(log=log), encoding="utf-8")
    sc.chmod(0o755)
    env = {"PATH": f"{falsos}:/usr/bin:/bin", "ESTADO_HABILITADO": str(int(habilitado)),
           "ESTADO_FALHOU": str(int(falhou))}
    saida = subprocess.run(shlex.split(condicao), env=env, capture_output=True, timeout=30,
                           check=False)
    assert (saida.returncode == 0) is roda, (condicao, saida)
    perguntas = log.read_text(encoding="utf-8").splitlines()
    assert perguntas, "a condição não perguntou ao systemctl"
    unit_daemon = identidade.atual().unit_daemon
    for pergunta in perguntas:
        assert pergunta.split()[-1] == unit_daemon, pergunta
        assert "--user" in pergunta.split(), pergunta


def test_o_ping_nao_retoma_o_esconderijo() -> None:
    assert "ping" not in hb.PEDIDOS_QUE_RETOMAM


def _texto(caminho: str) -> str:
    return (RAIZ / caminho).read_text(encoding="utf-8")


def test_a_marca_nasce_com_a_entrega_e_some_com_a_retomada(mesa_b11: Mesa, tmp_path: Path) -> None:
    _nascer_todos(mesa_b11)
    marca = tmp_path / "run" / "entregue"
    marca.parent.mkdir()
    st, _ = _estado_b11(mesa_b11, marca=marca)
    st.entregar_ao_linux()
    assert marca.is_file()
    st.retomar_o_esconderijo()
    assert not marca.exists()


class _Gravador:
    def __init__(self) -> None:
        self.chamadas: list[str] = []

    def __call__(self, nome: str) -> Any:
        def gravar(*_a: Any, **_k: Any) -> list[str]:
            self.chamadas.append(nome)
            return []
        return gravar


@pytest.fixture
def sem_maquina(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Gravador:
    g = _Gravador()
    monkeypatch.setattr(hb, "fechar_todo_fisico", g("fechar"))
    monkeypatch.setattr(hb, "restore_all_physical", g("abrir"))
    monkeypatch.setattr(hb.PadUsbOps, "desmontar_todos", lambda _self: [])
    monkeypatch.setattr(hb, "MARCA_DA_ENTREGA_PATH", str(tmp_path / "entregue"))
    monkeypatch.setattr(hb, "_log", lambda *_a, **_k: None)
    monkeypatch.setenv(hb.ALLOWED_UID_ENV, str(UID))
    monkeypatch.setenv(hb.NO_NASCE_FECHADO_ENV, "1")
    return g


@pytest.mark.parametrize("com_marca", [False, True])
def test_o_broker_que_nasce_com_a_marca_nao_fecha(
    sem_maquina: _Gravador, tmp_path: Path, com_marca: bool
) -> None:
    if com_marca:
        (tmp_path / "entregue").write_text("", encoding="ascii")
    assert hb.main(["--fechar-tudo-e-sair"]) == 0
    assert hb._o_repouso_do_inicio(UID, no_nasce_fechado=True) is com_marca
    esperado = [] if com_marca else ["fechar", "fechar"]
    assert sem_maquina.chamadas == esperado


@pytest.mark.parametrize("com_marca", [False, True])
def test_o_broker_que_herda_a_entrega_retoma_quando_o_hefesto_volta(
    sem_maquina: _Gravador, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, com_marca: bool
) -> None:
    if com_marca:
        (tmp_path / "entregue").write_text("", encoding="ascii")
    vistos: list[BrokerState] = []

    class _BrokerQueGuarda:
        def __init__(self, state: BrokerState, _escuta: object, **_k: object) -> None:
            self._state = state
            self._graca_da_entrega_s = GRACA
            self.stopping = False

        def run(self) -> None:
            vistos.append(self._state)

    monkeypatch.setattr(hb, "Broker", _BrokerQueGuarda)
    monkeypatch.setattr(hb, "_sd_listen_socket", lambda: object())
    monkeypatch.setattr(hb, "_sd_notify", lambda _m: None)
    monkeypatch.setattr(hb.signal, "signal", lambda *_a: None)
    assert hb.main([]) == 0
    (state,) = vistos
    assert state.entregue is com_marca
    assert state._marca_da_entrega == hb.MARCA_DA_ENTREGA_PATH
    assert sem_maquina.chamadas == ([] if com_marca else ["fechar"])


def test_a_marca_e_um_arquivo_e_nao_um_link(sem_maquina: _Gravador, tmp_path: Path) -> None:
    (tmp_path / "alvo").write_text("", encoding="ascii")
    (tmp_path / "entregue").symlink_to(tmp_path / "alvo")
    assert hb._o_repouso_do_inicio(UID, no_nasce_fechado=True) is False
    assert sem_maquina.chamadas == ["fechar"]


def _bloco_da_presenca() -> str:
    texto = _texto("install.sh")
    definicoes = texto.index("readonly PARTIDA_DIR=")
    ate = texto.index("anotar_o_pedido_ao_servico() {", definicoes)
    corpo = texto.index("PRESENCA_UNIT_SRC=")
    fim = texto.index('\nif [[ "${SKIP_KERNEL_WATCH}" -eq 1 ]]; then', corpo)
    por = texto.index("\npor_o_executavel() {\n")
    fim_do_por = texto.index("\n}\n", por) + 3
    return (
        'DAEMON_UNIT_NAME="hefesto-dualsense4unix.service"\n'
        + texto[por:fim_do_por] + texto[definicoes:ate] + "\n" + texto[corpo:fim]
    )


@pytest.mark.parametrize("pular", [0, 1])
def test_o_install_poe_o_ping_pelo_python_do_sistema_e_habilita(
    tmp_path: Path, pular: int
) -> None:
    falsos = tmp_path / "bin"
    falsos.mkdir()
    log = tmp_path / "systemctl.log"
    sc = falsos / "systemctl"
    sc.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{log}"\nexit 0\n', encoding="utf-8")
    sc.chmod(0o755)
    destino = tmp_path / "casa" / ".config" / "systemd" / "user"
    script = (
        "set -euo pipefail\n"
        'warn() { printf "WARN: %s\\n" "$*"; }\n'
        '_faria() { printf "FARIA: %s\\n" "$*"; }\n'
        f"SKIP_SYSTEMD={pular}\nDRY_RUN=0\n"
        f"ROOT_DIR='{RAIZ}'\nVENV_DIR='/opt/venv-de-mentira'\n"
        f"DAEMON_USER_UNIT_DIR='{destino}'\n"
        f"{_bloco_da_presenca()}\n"
    )
    saida = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=30,
                           check=False, env={"PATH": f"{falsos}:/usr/bin:/bin",
                                             "HOME": str(tmp_path / "casa")})
    assert saida.returncode == 0, saida.stderr
    unit = destino / PRESENCA
    chamadas = log.read_text(encoding="utf-8") if log.exists() else ""
    if pular:
        assert not unit.exists() and chamadas == ""
        return
    texto = unit.read_text(encoding="utf-8")
    assert "__PYTHON__" not in texto
    ping = tmp_path / "casa/.local/share/hefesto-dualsense4unix/partida/ping_da_presenca.py"
    (execucao,) = [x for x in texto.splitlines() if x.startswith("ExecStart=")]
    assert execucao.startswith("ExecStart=-/"), execucao
    assert execucao.endswith(f" -I {ping}"), execucao
    assert "/opt/venv-de-mentira" not in texto
    assert ping.is_file() and os.access(ping, os.X_OK)
    assert f"--user enable --now {PRESENCA}" in chamadas


NOS = ("/dev/hidraw90", "/dev/hidraw91", "/dev/hidraw92", "/dev/hidraw93")


REPORT_DO_CABO = bytes([0x01, 0x80, 0x80, 0x80, 0x80, 0, 0, 0, 0x08]) + bytes(55)


REPORT_DO_RADIO = bytes([0x31, 0x00, 0x80, 0x80, 0x80, 0x80, 0, 0, 0, 0x08]) + bytes(68)


class FsQueGrava:
    def __init__(self) -> None:
        self.atos: list[tuple[str, str]] = []
        self.pontas: dict[str, socket.socket] = {}
        self.aparelhos: dict[str, socket.socket] = {}

    def ligar(self, no: str) -> socket.socket:
        fisico, aparelho = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        aparelho.settimeout(3.0)
        self.pontas[no] = fisico
        self.aparelhos[no] = aparelho
        return aparelho

    def hide(self, node: str, base: str) -> None:
        self.atos.append(("hide", node))

    def restore(self, node: str, base: str, uid: int) -> None:
        self.atos.append(("restore", node))

    def is_exposed_to(self, node: str, uid: int) -> bool:
        return any(ato == ("restore", node) for ato in self.atos)

    def open_node(self, node: str, base: str) -> int:
        self.atos.append(("open_node", node))
        return os.dup(self.pontas[node].fileno())

    def soltar_as_pontas(self) -> None:
        for ponta in self.pontas.values():
            ponta.close()

    def fechar(self) -> None:
        for sock in (*self.pontas.values(), *self.aparelhos.values()):
            with contextlib.suppress(OSError):
                sock.close()

    def atos_de_acl(self) -> list[tuple[str, str]]:
        return [ato for ato in self.atos if ato[0] != "open_node"]


class DaemonDeMentira:
    def __init__(self, cliente: Any) -> None:
        self._hidraw_broker_client = cliente


@contextlib.contextmanager
def broker_no_ar(tmp_path: Path) -> Iterator[tuple[BrokerState, FsQueGrava, Any]]:
    fs = FsQueGrava()
    estado = BrokerState(
        allowed_uid=os.getuid(),
        ops=fs,
        validator=lambda no: no.rsplit("/", 1)[-1] if no in NOS else None,
        dev_root="/dev",
        sys_class_hidraw=str(tmp_path / "sys-class-hidraw"),
        sys_class_bluetooth=str(tmp_path / "sys-class-bluetooth"),
        log=lambda *a, **k: None,
        sleep_fn=lambda _s: None,
        no_nasce_fechado=True,
    )
    broker = Broker(estado, None, log=lambda *a, **k: None)
    lado_do_broker, lado_do_daemon = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    assert broker.register_client(lado_do_broker) is not None
    parar = threading.Event()

    def _girar() -> None:
        while not parar.is_set():
            broker.step(timeout=0.02)

    girador = threading.Thread(target=_girar, daemon=True, name="broker-de-teste")
    girador.start()
    cliente = cli.HidrawBrokerClient(socket_path=str(tmp_path / "nao-existe.sock"))
    lado_do_daemon.settimeout(3.0)
    cliente._sock = lado_do_daemon
    try:
        yield estado, fs, cliente
    finally:
        parar.set()
        girador.join(timeout=2.0)
        with contextlib.suppress(OSError):
            lado_do_daemon.close()
        fs.fechar()


@pytest.fixture
def caminho_proibido(monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    import hidapi

    abertos: list[bytes] = []

    def _recusa(*_a: Any, path: bytes | None = None, **_k: Any) -> Any:
        abertos.append(path or b"")
        raise OSError("Could not open connection to device.")

    monkeypatch.setattr(hidapi, "Device", _recusa)
    return abertos


def controle_com_o_abridor(daemon: Any) -> backend.PyDualSenseController:
    ctl = backend.PyDualSenseController.__new__(backend.PyDualSenseController)
    ctl._io_lock = threading.RLock()
    ctl.set_abridor_do_handle(cli.make_abridor_do_handle(daemon))
    return ctl


def abrir(ctl: backend.PyDualSenseController, no: str) -> Any:
    return ctl._open_one(no.encode(), is_edge=False)


class TestOFisicoAbrePeloFdDoBroker:
    @pytest.mark.parametrize(
        ("report", "tamanho", "id_da_saida"),
        [(REPORT_DO_CABO, 64, 0x02), (REPORT_DO_RADIO, 78, 0x31)],
        ids=["cabo", "radio"],
    )
    def test_o_handle_abre_sem_nenhum_ato_de_acl_no_no(
        self,
        tmp_path: Path,
        caminho_proibido: list[bytes],
        report: bytes,
        tamanho: int,
        id_da_saida: int,
    ) -> None:
        with broker_no_ar(tmp_path) as (estado, fs, cliente):
            no = NOS[0]
            aparelho = fs.ligar(no)
            aparelho.send(report)
            ctl = controle_com_o_abridor(DaemonDeMentira(cliente))
            handle = abrir(ctl, no)
            fs.soltar_as_pontas()
            try:
                assert handle is not None, "o handle não abriu pelo fd do broker"
                assert fs.atos_de_acl() == [], (
                    f"o nó do /dev ganhou permissão de usuário: {fs.atos_de_acl()}"
                )
                assert fs.atos == [("open_node", no)]
                assert estado.expostos == {}
                assert caminho_proibido == [], "o handle abriu o nó por caminho"
                assert handle.input_report_length == tamanho
                saida = aparelho.recv(512)
                assert len(saida) == tamanho and saida[0] == id_da_saida
            finally:
                if handle is not None:
                    backend._fechar_os_handles_juntos([handle])
            while (resto := aparelho.recv(512)) != b"":
                assert resto[0] == id_da_saida, "o fd do handle ficou aberto depois do close"

    def test_os_quatro_controles_abrem_sem_acl_cabo_e_radio(
        self, tmp_path: Path, caminho_proibido: list[bytes]
    ) -> None:
        with broker_no_ar(tmp_path) as (_estado, fs, cliente):
            ctl = controle_com_o_abridor(DaemonDeMentira(cliente))
            handles = []
            try:
                for indice, no in enumerate(NOS):
                    aparelho = fs.ligar(no)
                    aparelho.send(REPORT_DO_CABO if indice % 2 == 0 else REPORT_DO_RADIO)
                    handles.append(abrir(ctl, no))
                fs.soltar_as_pontas()
                assert all(handle is not None for handle in handles)
                assert fs.atos_de_acl() == []
                assert [ato for ato in fs.atos] == [("open_node", no) for no in NOS]
                assert caminho_proibido == []
                assert [h.input_report_length for h in handles] == [64, 78, 64, 78]
            finally:
                backend._fechar_os_handles_juntos([h for h in handles if h is not None])

    def test_o_modo_nativo_segue_exposto_depois_do_handle_abrir(
        self, tmp_path: Path, caminho_proibido: list[bytes]
    ) -> None:
        with broker_no_ar(tmp_path) as (estado, fs, cliente):
            no = NOS[1]
            aparelho = fs.ligar(no)
            assert cliente.expor(no, entradas=True) is True
            atos_do_nativo = list(fs.atos)
            aparelho.send(REPORT_DO_RADIO)
            ctl = controle_com_o_abridor(DaemonDeMentira(cliente))
            handle = abrir(ctl, no)
            fs.soltar_as_pontas()
            try:
                assert handle is not None
                assert fs.atos == [*atos_do_nativo, ("open_node", no)]
                assert no in estado.expostos and estado.expostos[no].refcount == 1
                assert caminho_proibido == []
            finally:
                if handle is not None:
                    backend._fechar_os_handles_juntos([handle])


    def test_o_init_espera_o_primeiro_report_que_chega_depois_do_open(
        self, tmp_path: Path, caminho_proibido: list[bytes]
    ) -> None:
        with broker_no_ar(tmp_path) as (_estado, fs, cliente):
            no = NOS[3]
            aparelho = fs.ligar(no)
            atraso = threading.Timer(0.3, aparelho.send, args=(REPORT_DO_RADIO,))
            atraso.start()
            ctl = controle_com_o_abridor(DaemonDeMentira(cliente))
            try:
                handle = abrir(ctl, no)
            finally:
                atraso.join()
            fs.soltar_as_pontas()
            try:
                assert handle is not None
                assert handle.input_report_length == 78
                assert caminho_proibido == []
            finally:
                if handle is not None:
                    backend._fechar_os_handles_juntos([handle])

    def test_o_init_que_falha_fecha_o_fd_do_broker(
        self, tmp_path: Path, caminho_proibido: list[bytes]
    ) -> None:
        with broker_no_ar(tmp_path) as (_estado, fs, cliente):
            no = NOS[2]
            aparelho = fs.ligar(no)
            aparelho.send(bytes(10))
            ctl = controle_com_o_abridor(DaemonDeMentira(cliente))
            with pytest.raises(Exception, match="connection type") as falha:
                abrir(ctl, no)
            fs.soltar_as_pontas()
            assert falha.value is not None
            assert aparelho.recv(512) == b"", "o fd do broker vazou com o init que falhou"
            assert fs.atos_de_acl() == []
            assert caminho_proibido == []


class TestSemOFdDoBroker:
    def test_broker_ausente_abre_por_caminho_sem_pedir_exposicao(
        self, tmp_path: Path, caminho_proibido: list[bytes]
    ) -> None:
        cliente = cli.HidrawBrokerClient(socket_path=str(tmp_path / "nao-existe.sock"))
        ctl = controle_com_o_abridor(DaemonDeMentira(cliente))
        with pytest.raises(OSError):
            abrir(ctl, NOS[2])
        assert caminho_proibido == [NOS[2].encode()]

    def test_broker_que_recusa_o_no_nao_expoe_nada(
        self, tmp_path: Path, caminho_proibido: list[bytes]
    ) -> None:
        with broker_no_ar(tmp_path) as (estado, fs, cliente):
            ctl = controle_com_o_abridor(DaemonDeMentira(cliente))
            with pytest.raises(OSError):
                abrir(ctl, "/dev/hidraw89")
            assert fs.atos == []
            assert estado.expostos == {}
            assert caminho_proibido == [b"/dev/hidraw89"]

    def test_sem_fabrica_abre_por_caminho(self, caminho_proibido: list[bytes]) -> None:
        ctl = backend.PyDualSenseController.__new__(backend.PyDualSenseController)
        with pytest.raises(OSError):
            abrir(ctl, NOS[3])
        assert caminho_proibido == [NOS[3].encode()]


class TestODispositivoPorFd:
    def test_le_um_report_por_vez_e_none_sem_espera(self) -> None:
        fisico, aparelho = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        dispositivo = backend._DispositivoPorFd(os.dup(fisico.fileno()))
        fisico.close()
        try:
            aparelho.send(REPORT_DO_CABO)
            aparelho.send(REPORT_DO_RADIO)
            assert dispositivo.read(100) == REPORT_DO_CABO
            backend._ler_sem_espera(dispositivo)
            assert dispositivo.read(100) == REPORT_DO_RADIO
            assert dispositivo.read(100) is None
            assert dispositivo.write(b"\x02" + bytes(63)) == 64
            assert aparelho.recv(512) == b"\x02" + bytes(63)
        finally:
            dispositivo.close()
            aparelho.close()

    def test_o_aparelho_que_sai_vira_oserror(self) -> None:
        fisico, aparelho = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        dispositivo = backend._DispositivoPorFd(os.dup(fisico.fileno()))
        fisico.close()
        backend._ler_sem_espera(dispositivo)
        aparelho.close()
        try:
            with pytest.raises(OSError):
                dispositivo.read(100)
        finally:
            dispositivo.close()

    def test_fechado_recusa_como_o_hidapi(self) -> None:
        fisico, aparelho = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        dispositivo = backend._DispositivoPorFd(os.dup(fisico.fileno()))
        fisico.close()
        dispositivo.close()
        aparelho.close()
        for gesto in (
            lambda: dispositivo.read(100),
            lambda: dispositivo.write(b"\x02"),
            dispositivo.close,
            lambda: backend._ler_sem_espera(dispositivo),
        ):
            with pytest.raises(OSError):
                gesto()


UID_B13 = 1000


DAEMON_B13, TECLADO_B13, FILHO, LOGIND_B13, COMPOSITOR = 5000, 4242, 5001, 700, 7000


FISICOS = (("0005", "0CE6"), ("0005", "0DF2"), ("0003", "0CE6"), ("0003", "0DF2"))


class _MundoB13:
    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz
        self.dev = raiz / "dev"
        self.dev_input = raiz / "dev-input"
        self.sys_hidraw = raiz / "hidraw"
        self.sys_input = raiz / "input"
        self.proc = raiz / "proc"
        for pasta in (self.dev, self.dev_input, self.sys_hidraw, self.sys_input, self.proc):
            pasta.mkdir(parents=True)

    def fisico(self, n: int, bus: str, produto: str) -> str:
        hid = self.raiz / "devices" / f"usb{n}" / f"{bus}:054C:{produto}.000{n}"
        entrada = hid / "input" / f"input{n}"
        entrada.mkdir(parents=True)
        (hid / "uevent").write_text(
            f"HID_ID={bus}:0000054C:0000{produto}\nHID_PHYS=usb-0000:00:14.0-{n}/input3\n"
            "HID_UNIQ=aa:bb:cc:00:00:0" + str(n) + "\n", encoding="ascii")
        (entrada / "name").write_text(NOME_DO_GAMEPAD + "\n", encoding="utf-8")
        classe = self.sys_hidraw / f"hidraw{n}"
        classe.mkdir()
        (classe / "device").symlink_to(hid)
        (classe / "dev").write_text("0:0\n", encoding="ascii")
        for nome in (f"event{n}", f"js{n}"):
            (entrada / nome).mkdir()
            (entrada / nome / "dev").write_text("0:0\n", encoding="ascii")
            (self.sys_input / nome).mkdir()
            (self.sys_input / nome / "dev").write_text("0:0\n", encoding="ascii")
            (self.dev_input / nome).write_bytes(b"")
        (self.dev / f"hidraw{n}").write_bytes(b"")
        return str(self.dev / f"hidraw{n}")

    def abrir_a_sessao(self) -> None:
        for no in (*self.dev.iterdir(), *self.dev_input.iterdir()):
            no.chmod(0o660)

    def fechar(self) -> None:
        for no in (*self.dev.iterdir(), *self.dev_input.iterdir()):
            no.chmod(0o600)

    def processo(self, pid: int, comm: str, *, uid: int = UID_B13, inicio: int = 100) -> None:
        pasta = self.proc / str(pid)
        (pasta / "fd").mkdir(parents=True, exist_ok=True)
        campos = " ".join(["S", *["0"] * 18, str(inicio), "0", "0"])
        (pasta / "stat").write_text(f"{pid} ({comm}) {campos}\n", encoding="ascii")
        (pasta / "status").write_text(
            f"Name:\t{comm}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n", encoding="ascii")
        (pasta / "comm").write_text(comm + "\n", encoding="utf-8")

    def segura(self, pid: int, fd: int, no: str) -> None:
        (self.proc / str(pid) / "fd" / str(fd)).symlink_to(no)

    def ev(self, n: int) -> str:
        return str(self.dev_input / f"event{n}")

    def js(self, n: int) -> str:
        return str(self.dev_input / f"js{n}")


class _OpsB13(hb.FsAclOps):
    _e_char_device = staticmethod(stat.S_ISREG)

    def __init__(self, mundo: _MundoB13, mesmas: set[frozenset[tuple[int, int]]]) -> None:
        super().__init__(
            sys_class_hidraw=str(mundo.sys_hidraw), dev_input_root=str(mundo.dev_input),
            sys_class_input=str(mundo.sys_input), sys_class_bluetooth=str(mundo.raiz / "bt"),
            sys_bus_hid_drivers=str(mundo.raiz / "drivers"), proc_root=str(mundo.proc))
        self.mundo = mundo
        self.mesmas = mesmas
        self.kcmp_mudo = False
        self.tomados: list[tuple[int, int]] = []
        self.revogados: list[tuple[int, int]] = []

    def _tomar_o_fd(self, pid: int, fd: int) -> int:  # type: ignore[override]
        self.tomados.append((pid, fd))
        return os.open(os.readlink(self.mundo.proc / str(pid) / "fd" / str(fd)), os.O_RDONLY)

    def _revogar_o_fd(self, fd: int) -> None:  # type: ignore[override]
        quem = self.tomados[-1]
        if quem in self.revogados:
            raise OSError(errno.ENODEV, os.strerror(errno.ENODEV))
        self.revogados.append(quem)

    def _mesma_descricao(  # type: ignore[override]
        self, pid_a: int, fd_a: int, pid_b: int, fd_b: int
    ) -> bool:
        if self.kcmp_mudo:
            raise OSError(errno.ENOSYS, os.strerror(errno.ENOSYS))
        return frozenset({(pid_a, fd_a), (pid_b, fd_b)}) in self.mesmas

    def open_entrada(self, node: str, base: str) -> int:
        return os.open(node, os.O_RDONLY | os.O_CLOEXEC)

    def is_exposed_to(self, node: str, uid: int | None) -> bool:
        return stat.S_IMODE(os.stat(node).st_mode) == 0o660


class _CenaB13:
    def __init__(self, tmp_path: Path, fisicos: tuple[tuple[str, str], ...] = FISICOS[:1],
                 servidos: Path | None = None) -> None:
        self.mundo = _MundoB13(tmp_path / "mundo")
        self.nos = [self.mundo.fisico(n, bus, produto)
                    for n, (bus, produto) in enumerate(fisicos, start=1)]
        self.mesmas: set[frozenset[tuple[int, int]]] = set()
        self.ops = _OpsB13(self.mundo, self.mesmas)
        self.servidos = servidos or tmp_path / "servidos"
        self.diario: list[tuple[str, dict[str, object]]] = []
        self.estado = self.novo_broker()

    def novo_broker(self) -> hb.BrokerState:
        m = self.mundo
        return hb.BrokerState(
            allowed_uid=UID_B13, ops=self.ops, dev_root=str(m.dev),
            dev_input_root=str(m.dev_input), sys_class_hidraw=str(m.sys_hidraw),
            sys_class_input=str(m.sys_input), sys_class_bluetooth=str(m.raiz / "bt"),
            no_nasce_fechado=True, log=lambda e, **c: self.diario.append((e, c)),
            sleep_fn=lambda _s: None, servidos_path=str(self.servidos),
            validator=lambda no: os.path.basename(no) if os.path.dirname(no) == str(m.dev)
            else None,
            validator_entrada=lambda no: os.path.basename(no),
        )

    def pedir(self, conn: int, pedido: dict[str, object]) -> dict[str, object]:
        resposta, fd = self.estado.handle_line(conn, UID_B13, json.dumps(pedido).encode())
        if fd is not None:
            os.close(fd)
        return resposta

    def linhas(self, evento: str) -> list[dict[str, object]]:
        return [c for e, c in self.diario if e == evento]


def _a_janela_de_25_10(tmp_path: Path, fisicos: tuple[tuple[str, str], ...]) -> _CenaB13:
    cena = _CenaB13(tmp_path, fisicos)
    m = cena.mundo
    m.abrir_a_sessao()
    cena.estado.entregue = True
    m.processo(TECLADO_B13, "cosmic-osk")
    m.processo(DAEMON_B13, "hefesto-dualsen")
    for n in range(1, len(fisicos) + 1):
        m.segura(TECLADO_B13, 30 + n, m.ev(n))
        m.segura(TECLADO_B13, 40 + n, m.ev(n))
        m.segura(TECLADO_B13, 50 + n, m.js(n))
        m.segura(DAEMON_B13, 10 + n, m.ev(n))
    cena.estado.lembrar_o_cliente(1, DAEMON_B13)
    for no in cena.nos:
        assert cena.pedir(1, {"cmd": "hide", "node": no})["ok"] is True
    return cena


@pytest.mark.parametrize(("bus", "produto"), FISICOS, ids=["bt", "bt-edge", "cabo", "cabo-edge"])
def test_quem_abriu_o_evento_na_janela_perde_o_no_e_o_diario_diz_quem_era(
    tmp_path: Path, bus: str, produto: str
) -> None:
    cena = _a_janela_de_25_10(tmp_path, ((bus, produto),))
    assert sorted(cena.ops.revogados) == [(TECLADO_B13, 31), (TECLADO_B13, 41)]
    ev = cena.mundo.ev(1)
    assert cena.linhas("no_do_fisico_revogado") == [
        {"node": ev, "pid": TECLADO_B13, "comm": "cosmic-osk"}] * 2
    assert cena.linhas("no_do_fisico_segurado") == [
        {"node": cena.mundo.js(1), "pid": TECLADO_B13, "comm": "cosmic-osk", "motivo": "pede_religar"}]


def test_os_quatro_controles_nos_dois_transportes_ficam_so_com_o_hefesto(
    tmp_path: Path,
) -> None:
    cena = _a_janela_de_25_10(tmp_path, FISICOS)
    assert sorted(cena.ops.revogados) == sorted(
        (TECLADO_B13, base + n) for n in range(1, 5) for base in (30, 40))
    assert all(pid != DAEMON_B13 for pid, _fd in cena.ops.tomados)


def test_o_cliente_e_quem_divide_a_descricao_com_ele_ou_com_o_root_ficam(
    tmp_path: Path,
) -> None:
    cena = _CenaB13(tmp_path)
    m = cena.mundo
    m.processo(DAEMON_B13, "hefesto-dualsen")
    m.processo(FILHO, "python3")
    m.processo(LOGIND_B13, "systemd-logind", uid=0)
    m.processo(COMPOSITOR, "cosmic-comp")
    m.processo(os.getpid(), "hefesto-hidraw-")
    m.processo(TECLADO_B13, "cosmic-osk")
    for pid, fd in ((DAEMON_B13, 10), (FILHO, 3), (LOGIND_B13, 20), (COMPOSITOR, 30),
                    (os.getpid(), 9), (TECLADO_B13, 35)):
        m.segura(pid, fd, m.ev(1))
    cena.mesmas |= {frozenset({(FILHO, 3), (DAEMON_B13, 10)}),
                    frozenset({(COMPOSITOR, 30), (LOGIND_B13, 20)})}
    cena.estado.lembrar_o_cliente(1, DAEMON_B13)
    cena.estado._aplicar_entradas(cena.nos[0])
    assert cena.ops.revogados == [(TECLADO_B13, 35)]


def test_sem_resposta_do_kcmp_quem_divide_o_no_com_o_daemon_fica_e_vai_ao_diario(
    tmp_path: Path,
) -> None:
    cena = _CenaB13(tmp_path)
    m = cena.mundo
    m.fechar()
    cena.ops.kcmp_mudo = True
    m.processo(DAEMON_B13, "hefesto-dualsen")
    m.processo(TECLADO_B13, "cosmic-osk")
    m.segura(DAEMON_B13, 10, m.ev(1))
    m.segura(TECLADO_B13, 35, m.ev(1))
    cena.estado.lembrar_o_cliente(1, DAEMON_B13)
    cena.estado._aplicar_entradas(cena.nos[0])
    assert cena.ops.tomados == []
    assert cena.linhas("no_do_fisico_segurado") == [
        {"node": m.ev(1), "pid": TECLADO_B13, "comm": "cosmic-osk", "motivo": "sem_kcmp"}]


def test_o_kcmp_que_nao_responde_e_nao_sei(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hb, "_SYS_KCMP", None)
    assert hb.FsAclOps()._divide_a_descricao(1, 3, [(2, 4)]) is None


def test_a_volta_nao_repete_o_revoke_nem_a_linha_do_diario(tmp_path: Path) -> None:
    cena = _a_janela_de_25_10(tmp_path, FISICOS[:1])
    antes = (list(cena.ops.revogados), list(cena.diario))
    for _volta in range(3):
        cena.estado._aplicar_entradas(cena.nos[0])
    assert cena.ops.revogados == antes[0]
    novas = cena.diario[len(antes[1]):]
    assert [e for e, _c in novas if e.startswith("no_do_fisico")] == []


def test_a_volta_do_hefesto_tira_o_no_antes_do_pedido_que_a_anunciou(tmp_path: Path) -> None:
    cena = _CenaB13(tmp_path)
    m = cena.mundo
    m.abrir_a_sessao()
    cena.estado.entregue = True
    m.processo(TECLADO_B13, "cosmic-osk")
    m.segura(TECLADO_B13, 35, m.ev(1))
    assert cena.estado.retomar_o_esconderijo() == [cena.nos[0]]
    assert cena.ops.revogados == [(TECLADO_B13, 35)]


def test_o_hidraw_sem_o_ioctl_do_kernel_pede_religar(tmp_path: Path) -> None:
    cena = _CenaB13(tmp_path)
    m = cena.mundo
    m.fechar()
    m.processo(TECLADO_B13, "steam")
    m.segura(TECLADO_B13, 70, cena.nos[0])
    cena.estado._aplicar_entradas(cena.nos[0])
    assert cena.ops.tomados == [(TECLADO_B13, 70)]
    assert cena.linhas("no_do_fisico_segurado") == [
        {"node": cena.nos[0], "pid": TECLADO_B13, "comm": "steam", "motivo": "pede_religar"}]


def test_o_proc_que_nao_se_le_vai_ao_diario(tmp_path: Path) -> None:
    cena = _CenaB13(tmp_path)
    m = cena.mundo
    m.fechar()
    m.proc.rmdir()
    cena.estado._aplicar_entradas(cena.nos[0])
    assert [c["node"] for c in cena.linhas("revogar_falhou")] == [cena.nos[0]]


def test_o_no_aberto_a_sessao_nao_se_revoga(tmp_path: Path) -> None:
    cena = _CenaB13(tmp_path)
    m = cena.mundo
    m.abrir_a_sessao()
    m.processo(TECLADO_B13, "cosmic-osk")
    m.segura(TECLADO_B13, 35, m.ev(1))
    assert cena.ops.revogar_quem_escapou(cena.nos[0], "hidraw1", lambda _p, _i: False) == []
    assert cena.ops.tomados == []


def test_o_no_que_o_daemon_pede_sai_de_quem_o_segura_de_fora(tmp_path: Path) -> None:
    cena = _CenaB13(tmp_path)
    m = cena.mundo
    m.fechar()
    m.processo(TECLADO_B13, "cosmic-osk")
    m.processo(DAEMON_B13, "hefesto-dualsen")
    m.segura(TECLADO_B13, 35, m.ev(1))
    cena.estado.lembrar_o_cliente(1, DAEMON_B13)
    assert cena.pedir(1, {"cmd": "open", "node": m.ev(1)})["ok"] is True
    assert cena.ops.revogados == [(TECLADO_B13, 35)]


def test_depois_do_reinicio_do_broker_o_daemon_segue_com_o_no(tmp_path: Path) -> None:
    cena = _CenaB13(tmp_path)
    m = cena.mundo
    m.fechar()
    m.processo(DAEMON_B13, "hefesto-dualsen", inicio=4321)
    cena.estado.lembrar_o_cliente(1, DAEMON_B13)
    assert cena.pedir(1, {"cmd": "open", "node": m.ev(1)})["ok"] is True
    assert cena.servidos.read_text(encoding="ascii") == f"{DAEMON_B13} 4321\n"
    m.segura(DAEMON_B13, 10, m.ev(1))
    m.processo(TECLADO_B13, "cosmic-osk")
    m.segura(TECLADO_B13, 35, m.ev(1))
    cena.estado = cena.novo_broker()
    cena.estado._aplicar_entradas(cena.nos[0])
    assert cena.ops.revogados == [(TECLADO_B13, 35)]


def test_o_pid_reciclado_nao_herda_o_que_o_daemon_recebeu(tmp_path: Path) -> None:
    cena = _CenaB13(tmp_path)
    m = cena.mundo
    m.fechar()
    cena.servidos.write_text(f"{TECLADO_B13} 1\n", encoding="ascii")
    cena.estado = cena.novo_broker()
    m.processo(TECLADO_B13, "cosmic-osk", inicio=2)
    m.segura(TECLADO_B13, 35, m.ev(1))
    cena.estado._aplicar_entradas(cena.nos[0])
    assert cena.ops.revogados == [(TECLADO_B13, 35)]


def test_o_cliente_que_desconecta_deixa_de_ser_poupado(tmp_path: Path) -> None:
    cena = _CenaB13(tmp_path)
    cena.estado.lembrar_o_cliente(1, DAEMON_B13)
    cena.estado.on_conn_closed(1)
    assert cena.estado._poupado(DAEMON_B13, 100) is False


def test_o_broker_registra_o_pid_de_quem_conecta() -> None:
    estado = hb.BrokerState(allowed_uid=UID_B13, log=lambda *_a, **_k: None)
    broker = hb.Broker(estado, peercred_fn=lambda _s: (DAEMON_B13, UID_B13, UID_B13),
                       log=lambda *_a, **_k: None)

    class _Sock:
        def setblocking(self, _v: bool) -> None:
            pass

        def fileno(self) -> int:
            return lido

    lido, escrito = os.pipe()
    try:
        conn = broker.register_client(_Sock())  # type: ignore[arg-type]
    finally:
        os.close(lido)
        os.close(escrito)
    assert conn is not None and estado._poupado(DAEMON_B13, 0) is True


def test_dentro_da_suite_o_proc_do_broker_nao_e_o_da_maquina() -> None:
    assert not hb.PROC_ROOT.startswith("/proc")
    assert hb.FsAclOps()._proc_root == hb.PROC_ROOT


def test_o_eviocrevoke_e_o_ioctl_do_kernel() -> None:
    ioc_iow_e_0x91_int = (1 << 30) | (4 << 16) | (ord("E") << 8) | 0x91
    assert ioc_iow_e_0x91_int == hb.EVIOCREVOKE


@pytest.fixture
def filho_com_um_arquivo(tmp_path: Path) -> Any:
    arquivo = tmp_path / "segurado"
    arquivo.write_bytes(b"0123456789")
    filho = subprocess.Popen(
        [sys.executable, "-c",
         "import os,sys,time; fd=os.open(sys.argv[1], os.O_RDONLY); "
         "print(fd, flush=True); time.sleep(30)", str(arquivo)],
        stdout=subprocess.PIPE, text=True)
    assert filho.stdout is not None
    fd = int(filho.stdout.readline())
    try:
        yield filho.pid, fd, arquivo
    finally:
        filho.kill()
        filho.wait(timeout=5)


def test_o_pidfd_getfd_e_o_kcmp_de_verdade_tomam_a_mesma_descricao(
    filho_com_um_arquivo: tuple[int, int, Path],
) -> None:
    pid, fd, arquivo = filho_com_um_arquivo
    try:
        tomado = hb.FsAclOps._tomar_o_fd(pid, fd)
    except OSError as exc:
        if exc.errno in (errno.EPERM, errno.ENOSYS):
            pytest.skip(f"o kernel desta máquina recusa o pidfd_getfd: {exc}")
        raise
    outro = os.open(arquivo, os.O_RDONLY)
    try:
        os.lseek(tomado, 4, os.SEEK_SET)
        posicao = Path(f"/proc/{pid}/fdinfo/{fd}").read_text(encoding="ascii").split()[1]
        assert posicao == "4"
        assert hb.FsAclOps._mesma_descricao(pid, fd, os.getpid(), tomado) is True
        try:
            hb._syscall(hb._SYS_KCMP, pid, os.getpid(), hb._KCMP_FILE, fd, outro)
        except OSError as exc:
            pytest.skip(f"o kernel desta máquina recusa o kcmp: {exc}")
        assert hb.FsAclOps._mesma_descricao(pid, fd, os.getpid(), outro) is False
        with pytest.raises(OSError) as erro:
            hb.FsAclOps._revogar_o_fd(tomado)
        assert erro.value.errno == errno.ENOTTY
    finally:
        os.close(tomado)
        os.close(outro)


UID_B14 = os.getuid()


CONTROLES = (
    ("hidraw3", "cabo", "0003:054C:0CE6.0003", ""),
    ("hidraw5", "cabo", "0003:054C:0CE6.0005", ""),
    ("hidraw7", "radio", "0005:054C:0CE6.0007", "e8:47:3a:00:00:07"),
    ("hidraw9", "radio", "0005:054C:0CE6.0009", "e8:47:3a:00:00:09"),
)


@dataclass
class MesaB14:
    dev: Path
    dev_input: Path
    sys_hidraw: Path
    sys_input: Path
    bluetooth: Path

    def no(self, base: str) -> str:
        return f"{self.dev}/{base}"

    @property
    def nos(self) -> list[str]:
        return [self.no(base) for base, *_ in CONTROLES]

    def entradas(self, base: str) -> list[Path]:
        numero = int(base.removeprefix("hidraw"))
        return [self.dev_input / f"event{numero}{i}" for i in range(3)] + [
            self.dev_input / f"js{numero}0"
        ]


class _StatQueAceitaArquivo(ModuleType):
    def __init__(self) -> None:
        super().__init__("stat")

    def __getattr__(self, nome: str) -> Any:
        return getattr(stat, nome)

    @staticmethod
    def S_ISCHR(modo: int) -> bool:  # noqa: N802
        return stat.S_ISCHR(modo) or stat.S_ISREG(modo)


class _OpsDeArquivoB14(FsAclOps):
    _e_char_device = staticmethod(stat.S_ISREG)
    falhar_o_hide = False

    def hide(self, node: str, base: str) -> None:
        if self.falhar_o_hide:
            raise PermissionError(node)
        super().hide(node, base)


def _montar_b14(raiz: Path) -> MesaB14:
    mesa_b14 = MesaB14(
        dev=raiz / "dev",
        dev_input=raiz / "dev" / "input",
        sys_hidraw=raiz / "sys" / "class" / "hidraw",
        sys_input=raiz / "sys" / "class" / "input",
        bluetooth=raiz / "sys" / "class" / "bluetooth",
    )
    for pasta in (mesa_b14.dev_input, mesa_b14.sys_hidraw, mesa_b14.sys_input):
        pasta.mkdir(parents=True, exist_ok=True)
    (mesa_b14.bluetooth / "hci0").mkdir(parents=True)
    (mesa_b14.bluetooth / "hci0" / "address").write_text(MAC_DO_ADAPTADOR + "\n", encoding="ascii")
    for base, transporte, hid, mac in CONTROLES:
        if transporte == "radio":
            topo = raiz / "sys" / "devices" / "virtual" / "misc" / "uhid"
            extra = f"HID_PHYS={MAC_DO_ADAPTADOR}\nHID_UNIQ={mac}\n"
        else:
            porta = base.removeprefix("hidraw")
            topo = raiz / "sys" / "devices" / "pci0000:00" / "usb1" / f"1-{porta}"
            extra = ""
        hid_dir = topo / hid
        hid_dir.mkdir(parents=True)
        bus, vendor, produto = hid[:4], hid[5:9], hid[10:14]
        (hid_dir / "uevent").write_text(
            f"DRIVER=playstation\nHID_ID={bus}:0000{vendor}:0000{produto}\n"
            f"HID_NAME=x\n{extra}",
            encoding="ascii",
        )
        (mesa_b14.sys_hidraw / base).mkdir()
        (mesa_b14.sys_hidraw / base / "dev").write_text("0:0\n", encoding="ascii")
        (mesa_b14.sys_hidraw / base / "device").symlink_to(hid_dir)
        no = mesa_b14.dev / base
        no.write_text("", encoding="ascii")
        no.chmod(0o600)
        numero = int(base.removeprefix("hidraw"))
        filhos_por_input = (
            ("DualSense Wireless Controller", (f"event{numero}0", f"js{numero}0")),
            ("DualSense Wireless Controller Motion Sensors", (f"event{numero}1",)),
            ("DualSense Wireless Controller Touchpad", (f"event{numero}2",)),
        )
        for i, (nome, filhos) in enumerate(filhos_por_input):
            d = hid_dir / "input" / f"input{numero}{i}"
            d.mkdir(parents=True)
            (d / "name").write_text(nome + "\n", encoding="utf-8")
            for filho in filhos:
                (d / filho).mkdir()
                (d / filho / "dev").write_text("0:0\n", encoding="ascii")
                (mesa_b14.sys_input / filho).symlink_to(d / filho)
                entrada = mesa_b14.dev_input / filho
                entrada.write_text("", encoding="ascii")
                entrada.chmod(0o600)
    vpad = raiz / "sys" / "devices" / "virtual" / "misc" / "uhid" / "0003:054C:0DF2.0004"
    vpad.mkdir(parents=True)
    (vpad / "uevent").write_text(
        "HID_ID=0003:0000054C:00000DF2\nHID_NAME=x\n", encoding="ascii"
    )
    (mesa_b14.sys_hidraw / "hidraw4").mkdir()
    (mesa_b14.sys_hidraw / "hidraw4" / "dev").write_text("0:0\n", encoding="ascii")
    (mesa_b14.sys_hidraw / "hidraw4" / "device").symlink_to(vpad)
    (mesa_b14.dev / "hidraw4").write_text("", encoding="ascii")
    return mesa_b14


def _aberto_para_o_usuario(caminho: str | Path) -> bool:
    try:
        modo = stat.S_IMODE(os.stat(caminho).st_mode)
        acl = decode_acl_user_uids(os.getxattr(caminho, "system.posix_acl_access"))
    except OSError:
        return False
    return modo == 0o660 and UID_B14 in acl


def _fechado_b14(caminho: str | Path) -> bool:
    modo = stat.S_IMODE(os.stat(caminho).st_mode)
    try:
        acl = os.getxattr(caminho, "system.posix_acl_access")
    except OSError:
        acl = b""
    return modo == 0o600 and not acl


@pytest.fixture
def mesa_b14(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MesaB14:
    sonda = tmp_path / "sonda-de-acl"
    sonda.write_text("", encoding="ascii")
    try:
        os.setxattr(sonda, "system.posix_acl_access", encode_access_acl(UID_B14))
    except OSError as exc:  # pragma: no cover
        pytest.skip(f"o fs de teste não guarda ACL POSIX: {exc}")
    finally:
        sonda.unlink()
    monkeypatch.setattr(hb, "stat_mod", _StatQueAceitaArquivo())
    return _montar_b14(tmp_path)


def _estado_b14(
    mesa_b14: MesaB14, diario: list[tuple[str, dict[str, Any]]], *, no_nasce_fechado: bool = True
) -> BrokerState:
    return BrokerState(
        allowed_uid=UID_B14,
        ops=_OpsDeArquivoB14(
            sys_class_hidraw=str(mesa_b14.sys_hidraw),
            dev_input_root=str(mesa_b14.dev_input),
            sys_class_input=str(mesa_b14.sys_input),
            sys_class_bluetooth=str(mesa_b14.bluetooth),
        ),
        dev_root=str(mesa_b14.dev),
        sys_class_hidraw=str(mesa_b14.sys_hidraw),
        sys_class_bluetooth=str(mesa_b14.bluetooth),
        dev_input_root=str(mesa_b14.dev_input),
        sys_class_input=str(mesa_b14.sys_input),
        log=lambda evento, **campos: diario.append((evento, campos)),
        sleep_fn=lambda _s: None,
        no_nasce_fechado=no_nasce_fechado,
    )


def _pede(st: BrokerState, conn: int, payload: dict[str, Any]) -> dict[str, Any]:
    resposta, fd = st.handle_line(conn, UID_B14, json.dumps(payload).encode())
    if fd is not None:
        os.close(fd)
    return dict(resposta)


NATIVO, OUTRA_B14 = 1, 2


class TestAConexaoDoNativoQueMorre:
    def test_a_validacao_e_a_de_producao_nos_dois_transportes(self, mesa_b14: MesaB14) -> None:
        st = _estado_b14(mesa_b14, [])
        for no in mesa_b14.nos:
            assert _pede(st, NATIVO, {"cmd": "expose", "node": no, "entradas": True})["ok"], no
            assert _aberto_para_o_usuario(no), no
            assert all(_aberto_para_o_usuario(e) for e in mesa_b14.entradas(no.rsplit("/", 1)[-1])), no
        assert _pede(st, NATIVO, {"cmd": "expose", "node": mesa_b14.no("hidraw4")})[
            "error"
        ] == "reject_not_physical_dualsense"

    def test_os_quatro_voltam_a_esconder_na_hora(self, mesa_b14: MesaB14) -> None:
        diario: list[tuple[str, dict[str, Any]]] = []
        st = _estado_b14(mesa_b14, diario)
        for no in mesa_b14.nos:
            _pede(st, NATIVO, {"cmd": "expose", "node": no, "entradas": True})
        for no in mesa_b14.nos:
            resposta = _pede(st, OUTRA_B14, {"cmd": "hide", "node": no})
            assert resposta["state"] == "exposed", no
            assert _aberto_para_o_usuario(no), no
        assert sum(1 for e, _ in diario if e == "hide_adiado_por_exposicao") == 4

        st.on_conn_closed(NATIVO)

        for base, transporte, *_ in CONTROLES:
            assert _fechado_b14(mesa_b14.no(base)), f"{base} ({transporte}) ficou à mostra"
            for entrada in mesa_b14.entradas(base):
                assert _fechado_b14(entrada), f"{entrada} ({transporte})"
        assert sum(1 for e, _ in diario if e == "hide_adiado_cumprido") == 4
        status = _pede(st, OUTRA_B14, {"cmd": "status"})
        assert status["hidden"] == sorted(mesa_b14.nos)
        assert status["expostos"] == [] and status["entradas_expostas"] == []

    def test_a_outra_lease_segue_dona_do_no(self, mesa_b14: MesaB14) -> None:
        st = _estado_b14(mesa_b14, [])
        no = mesa_b14.no("hidraw7")
        _pede(st, NATIVO, {"cmd": "expose", "node": no, "entradas": True})
        _pede(st, OUTRA_B14, {"cmd": "hide", "node": no})
        st.on_conn_closed(NATIVO)
        assert _pede(st, OUTRA_B14, {"cmd": "restore", "node": no})["state"] == "fechado"
        st.on_conn_closed(OUTRA_B14)
        assert _fechado_b14(no)
        assert st.hidden == {} and st.expostos == {}

    def test_o_nativo_com_hide_proprio_e_a_outra_lease(self, mesa_b14: MesaB14) -> None:
        st = _estado_b14(mesa_b14, [])
        no = mesa_b14.no("hidraw3")
        _pede(st, NATIVO, {"cmd": "expose", "node": no, "entradas": True})
        _pede(st, NATIVO, {"cmd": "hide", "node": no})
        _pede(st, OUTRA_B14, {"cmd": "hide", "node": no})
        assert st.hidden[no].refcount == 2
        st.on_conn_closed(NATIVO)
        assert _fechado_b14(no)
        assert st.hidden[no].refcount == 1

    def test_sem_a_regra_da_cura_tambem(self, mesa_b14: MesaB14) -> None:
        st = _estado_b14(mesa_b14, [], no_nasce_fechado=False)
        no = mesa_b14.no("hidraw9")
        _pede(st, NATIVO, {"cmd": "expose", "node": no, "entradas": True})
        _pede(st, OUTRA_B14, {"cmd": "hide", "node": no})
        st.on_conn_closed(NATIVO)
        assert _fechado_b14(no)


class TestACuraNaoFechaDemais:
    def test_outro_nativo_vivo_segura_o_no_aberto(self, mesa_b14: MesaB14) -> None:
        st = _estado_b14(mesa_b14, [])
        no = mesa_b14.no("hidraw5")
        _pede(st, NATIVO, {"cmd": "expose", "node": no, "entradas": True})
        _pede(st, 3, {"cmd": "expose", "node": no, "entradas": True})
        _pede(st, OUTRA_B14, {"cmd": "hide", "node": no})
        st.on_conn_closed(NATIVO)
        assert _aberto_para_o_usuario(no)
        assert all(_aberto_para_o_usuario(e) for e in mesa_b14.entradas("hidraw5"))
        st.on_conn_closed(3)
        assert _fechado_b14(no)

    def test_quem_morre_primeiro_e_o_hide(self, mesa_b14: MesaB14) -> None:
        diario: list[tuple[str, dict[str, Any]]] = []
        st = _estado_b14(mesa_b14, diario)
        no = mesa_b14.no("hidraw7")
        _pede(st, NATIVO, {"cmd": "expose", "node": no, "entradas": True})
        _pede(st, OUTRA_B14, {"cmd": "hide", "node": no})
        st.on_conn_closed(OUTRA_B14)
        assert _aberto_para_o_usuario(no)
        st.on_conn_closed(NATIVO)
        assert _fechado_b14(no)
        assert not any(e == "hide_adiado_cumprido" for e, _ in diario)

    def test_o_orfao_que_o_nativo_expos_volta_ao_repouso(self, mesa_b14: MesaB14) -> None:
        diario: list[tuple[str, dict[str, Any]]] = []
        st = _estado_b14(mesa_b14, diario)
        ops = st._ops
        assert isinstance(ops, _OpsDeArquivoB14)
        no = mesa_b14.no("hidraw5")
        _pede(st, OUTRA_B14, {"cmd": "hide", "node": no})
        ops.falhar_o_hide = True
        st.on_conn_closed(OUTRA_B14)
        ops.falhar_o_hide = False
        assert no in st.hidden and st._lease_holders(no) == 0
        _pede(st, NATIVO, {"cmd": "expose", "node": no, "entradas": True})
        assert _aberto_para_o_usuario(no)
        st.on_conn_closed(NATIVO)
        assert _fechado_b14(no), "o órfão que o Nativo expôs ficou à mostra"
        assert all(_fechado_b14(e) for e in mesa_b14.entradas("hidraw5"))
        assert not any(e == "hide_adiado_cumprido" for e, _ in diario)

    def test_o_no_que_sumiu_nao_vira_cumprido(self, mesa_b14: MesaB14) -> None:
        diario: list[tuple[str, dict[str, Any]]] = []
        st = _estado_b14(mesa_b14, diario)
        no = mesa_b14.no("hidraw9")
        _pede(st, NATIVO, {"cmd": "expose", "node": no, "entradas": True})
        _pede(st, OUTRA_B14, {"cmd": "hide", "node": no})
        os.unlink(no)
        st.on_conn_closed(NATIVO)
        assert not any(e == "hide_adiado_cumprido" for e, _ in diario)

    def test_cada_no_vai_ao_repouso_uma_vez(self, mesa_b14: MesaB14) -> None:
        diario: list[tuple[str, dict[str, Any]]] = []
        st = _estado_b14(mesa_b14, diario)
        no = mesa_b14.no("hidraw3")
        _pede(st, NATIVO, {"cmd": "expose", "node": no, "entradas": True})
        _pede(st, NATIVO, {"cmd": "hide", "node": no})
        assert st.on_conn_closed(NATIVO) == [no]
        assert _fechado_b14(no)
        assert sum(1 for e, _ in diario if e == "node_em_repouso_fechado") == 1


def _espera_b14(cond: Callable[[], bool], timeout: float = 2.0) -> bool:
    fim = time.monotonic() + timeout
    while time.monotonic() < fim:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


@pytest.fixture
def broker_vivo(mesa_b14: MesaB14, tmp_path: Path) -> Any:
    caminho = str(tmp_path / "broker.sock")
    escuta = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    escuta.bind(caminho)
    escuta.listen(4)
    diario: list[tuple[str, dict[str, Any]]] = []
    st = _estado_b14(mesa_b14, diario)
    broker = Broker(st, escuta, log=lambda *a, **k: None)
    fio = threading.Thread(target=broker.run, daemon=True)
    fio.start()
    try:
        yield caminho, st, diario
    finally:
        broker.stopping = True
        with (
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as cutuca,
            contextlib.suppress(OSError),
        ):
            cutuca.connect(caminho)
        fio.join(timeout=3.0)
        escuta.close()


class TestPontaAPonta:
    def test_o_cliente_do_nativo_cai_e_o_broker_esconde_no_tique_seguinte(
        self, mesa_b14: MesaB14, broker_vivo: Any
    ) -> None:
        caminho, _st, diario = broker_vivo
        nativo = HidrawBrokerClient(caminho)
        outra = HidrawBrokerClient(caminho)
        try:
            for no in mesa_b14.nos:
                assert nativo.expor(no, entradas=True), no
            for no in mesa_b14.nos:
                assert outra.hide(no), no
            assert all(_aberto_para_o_usuario(no) for no in mesa_b14.nos)

            nativo.close()

            todos = [Path(no) for no in mesa_b14.nos] + [
                e for base, *_ in CONTROLES for e in mesa_b14.entradas(base)
            ]
            assert _espera_b14(lambda: all(_fechado_b14(n) for n in todos)), [
                str(n) for n in todos if not _fechado_b14(n)
            ]
            status = outra.status()
            assert status is not None
            assert status["hidden"] == sorted(mesa_b14.nos)
            assert status["expostos"] == []
            assert sum(1 for e, _ in diario if e == "hide_adiado_cumprido") == 4
        finally:
            nativo.close()
            outra.close()

    def test_o_diario_do_daemon_nao_diz_escondido_sobre_no_aberto(
        self, mesa_b14: MesaB14, broker_vivo: Any
    ) -> None:
        caminho, _st, _diario = broker_vivo
        nativo = HidrawBrokerClient(caminho)
        outra = HidrawBrokerClient(caminho)
        no = mesa_b14.no("hidraw7")
        try:
            assert nativo.expor(no, entradas=True)
            with structlog.testing.capture_logs() as adiado:
                assert outra.hide(no)
            assert _aberto_para_o_usuario(no)
            eventos = [r["event"] for r in adiado]
            assert "hidraw_broker_hidden" not in eventos, eventos
            assert "hidraw_broker_hide_adiado" in eventos, eventos

            nativo.close()
            assert _espera_b14(lambda: _fechado_b14(no))
            with structlog.testing.capture_logs() as depois:
                assert outra.hide(no)
            info = [r["event"] for r in depois if r.get("log_level") == "info"]
            assert "hidraw_broker_hidden" in info, depois
        finally:
            nativo.close()
            outra.close()






class _OpsFalso:
    def __init__(self, expostos: set[str]) -> None:
        self._expostos = expostos

    def is_exposed_to(self, node: str, uid: int) -> bool:
        return node in self._expostos


class TestExposicaoDoFisico:
    def test_lista_so_o_fisico_e_diz_quem_esta_exposto(
        self, tmp_path: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        for base in ("hidraw0", "hidraw1", "hidraw9"):
            (tmp_path / base).mkdir()

        def _validator(node: str) -> str | None:
            base = node.rsplit("/", 1)[-1]
            return base if base in ("hidraw0", "hidraw1") else None

        estado = hb.physical_nodes_exposure(
            1000,
            dev_root="/dev",
            sys_class_hidraw=str(tmp_path),
            ops=_OpsFalso({"/dev/hidraw0"}),
            validator=_validator,
        )

        assert estado == {"/dev/hidraw0": True, "/dev/hidraw1": False}

    def test_sysfs_ilegivel_devolve_vazio(self, tmp_path: Any) -> None:
        assert hb.physical_nodes_exposure(
            1000, sys_class_hidraw=str(tmp_path / "nao-existe")
        ) == {}
