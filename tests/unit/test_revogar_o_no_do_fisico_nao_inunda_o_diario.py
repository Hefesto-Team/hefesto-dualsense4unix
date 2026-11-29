"""Revogar o nó do físico não inunda o diário: o aparelho revogado volta, e só ele.

REVOGAR-O-NO-DO-FISICO-NAO-INUNDA-O-DIARIO-01 (D-2811-O-REVOGADO-RELIGA-SO-O-APARELHO-SEM-DONO):
o ``EVIOCREVOKE`` no descritor do ``cosmic-osk`` deixa o ``gilrs`` dele recebendo ``ENODEV`` a cada
tique de 50 ms até o nó sumir: em 06/11/2026, 379.767 linhas no diário de usuário. Quem fecha o
físico de volta (``retomar_o_esconderijo``, antes do pedido que o anunciou) religa o driver HID do
aparelho cujo nó foi revogado, e só dele; o nó some, o ``gilrs`` o larga, e o nó novo nasce fechado.
Não religa com lease, com cliente do Hefesto ou o broker no aparelho, com segurador que o revoke não
alcança (o jogo no ``jsN``), nem duas vezes dentro da janela. Tudo num ``/proc``, ``/dev`` e
``/sys`` de mentira, com o ``unbind``/``bind`` anotados: a medida no aparelho fica para a prova
com o controle de verdade.
"""

from __future__ import annotations

import errno
import json
import os
import stat
from pathlib import Path

import pytest

from hefesto_dualsense4unix.broker import hidraw_broker as hb

NOME_DO_GAMEPAD = "Sony Interactive Entertainment DualSense Wireless Controller"
UID = 1000
DAEMON, TECLADO, JOGO = 5000, 4242, 6000
CABO, RADIO = ("0003", "0CE6"), ("0005", "0CE6")
CABO_EDGE, RADIO_EDGE = ("0003", "0DF2"), ("0005", "0DF2")
DRIVER = "playstation"


class _Mundo:
    """O ``/dev``, o ``/sys`` e o ``/proc`` de mentira, com os físicos e quem os segura."""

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

    def fisico(self, n: int, bus: str, produto: str) -> str:
        """Um DualSense físico (``0005`` rádio, ``0003`` cabo); devolve o hidraw."""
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

    def abrir_a_sessao(self) -> None:
        for no in (*self.dev.iterdir(), *self.dev_input.iterdir()):
            no.chmod(0o660)

    def processo(self, pid: int, comm: str, *, uid: int = UID) -> None:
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

    def js(self, n: int) -> str:
        return str(self.dev_input / f"js{n}")


class _Ops(hb.FsAclOps):
    """O ``FsAclOps`` de verdade, o ``0660`` no lugar da ACL, o kernel e o sysfs anotados."""

    _e_char_device = staticmethod(stat.S_ISREG)

    def __init__(self, mundo: _Mundo) -> None:
        super().__init__(
            sys_class_hidraw=str(mundo.sys_hidraw), dev_input_root=str(mundo.dev_input),
            sys_class_input=str(mundo.sys_input), sys_class_bluetooth=str(mundo.raiz / "bt"),
            sys_bus_hid_drivers=str(mundo.drivers), proc_root=str(mundo.proc))
        self.mundo = mundo
        self.tomados: list[tuple[int, int]] = []
        self.revogados: list[tuple[int, int]] = []
        self.soltos: list[str] = []
        self.presos: list[str] = []
        self.falha_do_unbind = False
        self.falhas_do_bind = 0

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
        return False

    def open_entrada(self, node: str, base: str) -> int:
        return os.open(node, os.O_RDONLY | os.O_CLOEXEC)

    def is_exposed_to(self, node: str, uid: int | None) -> bool:
        return stat.S_IMODE(os.stat(node).st_mode) == 0o660

    def soltar_driver_hid(self, aparelho: str, driver: str) -> None:
        if self.falha_do_unbind:
            raise OSError(errno.EBUSY, os.strerror(errno.EBUSY))
        assert driver == DRIVER
        self.soltos.append(aparelho)

    def prender_driver_hid(self, aparelho: str, driver: str) -> None:
        if self.falhas_do_bind:
            self.falhas_do_bind -= 1
            raise OSError(errno.EBUSY, os.strerror(errno.EBUSY))
        self.presos.append(aparelho)


class _Cena:
    """Um broker sobre o mundo de mentira, o relógio dele e o diário."""

    def __init__(self, tmp_path: Path, fisicos: tuple[tuple[str, str], ...]) -> None:
        self.mundo = _Mundo(tmp_path / "mundo")
        self.nos = [self.mundo.fisico(n, bus, produto)
                    for n, (bus, produto) in enumerate(fisicos, start=1)]
        self.ops = _Ops(self.mundo)
        self.diario: list[tuple[str, dict[str, object]]] = []
        self.agora = 1000.0
        m = self.mundo
        self.estado = hb.BrokerState(
            allowed_uid=UID, ops=self.ops, dev_root=str(m.dev),
            dev_input_root=str(m.dev_input), sys_class_hidraw=str(m.sys_hidraw),
            sys_class_input=str(m.sys_input), sys_class_bluetooth=str(m.raiz / "bt"),
            no_nasce_fechado=True, log=lambda e, **c: self.diario.append((e, c)),
            sleep_fn=lambda _s: None, relogio=lambda: self.agora,
            validator=lambda no: os.path.basename(no) if os.path.dirname(no) == str(m.dev)
            else None,
            validator_entrada=lambda no: os.path.basename(no),
        )

    def a_janela(self, *, osk_nos: tuple[int, ...]) -> None:
        """O físico entregue ao Linux, e o teclado da tela abre o ``eventN`` dos ``osk_nos``."""
        m = self.mundo
        m.abrir_a_sessao()
        self.estado.entregue = True
        m.processo(TECLADO, "cosmic-osk")
        for n in osk_nos:
            m.segura(TECLADO, 30 + n, m.ev(n))
            m.segura(TECLADO, 40 + n, m.ev(n))

    def o_hefesto_volta(self) -> None:
        resposta, fd = self.estado.handle_line(
            1, UID, json.dumps({"cmd": "hide", "node": self.nos[0]}).encode())
        if fd is not None:
            os.close(fd)
        assert resposta["ok"] is True

    def linhas(self, evento: str) -> list[dict[str, object]]:
        return [c for e, c in self.diario if e == evento]


def _aparelho(cena: _Cena, n: int) -> str:
    return cena.mundo.aparelhos[n]


@pytest.mark.parametrize("modelo", [CABO, RADIO, CABO_EDGE, RADIO_EDGE],
                         ids=["cabo", "radio", "cabo-edge", "radio-edge"])
def test_o_no_revogado_religa_o_driver_do_aparelho_e_o_diario_diz(
    tmp_path: Path, modelo: tuple[str, str]
) -> None:
    cena = _Cena(tmp_path, (modelo,))
    cena.a_janela(osk_nos=(1,))
    cena.o_hefesto_volta()
    assert cena.ops.revogados == [(TECLADO, 31), (TECLADO, 41)]
    assert cena.ops.soltos == [_aparelho(cena, 1)]
    assert cena.ops.presos == [_aparelho(cena, 1)]
    assert cena.linhas("driver_hid_religado_apos_revogar") == [{"nodes": cena.nos[0]}]
    assert cena.linhas("religar_adiado") == []


@pytest.mark.parametrize(
    ("mesa", "com_osk"),
    [
        ((CABO, CABO, CABO, RADIO), (1, 2, 3, 4)),
        ((CABO, RADIO, RADIO, RADIO), (1, 2, 3, 4)),
        ((CABO, CABO, RADIO, RADIO), (1, 2, 3, 4)),
        ((CABO, CABO, RADIO, RADIO), (3,)),
        ((CABO_EDGE, RADIO, CABO, RADIO_EDGE), (2, 4)),
    ],
    ids=["3cabos-1radio", "1cabo-3radios", "2e2", "so-o-P3", "mista-com-edge"],
)
def test_cada_aparelho_revogado_religa_so_o_dele_e_os_outros_ficam_de_pe(
    tmp_path: Path, mesa: tuple[tuple[str, str], ...], com_osk: tuple[int, ...]
) -> None:
    cena = _Cena(tmp_path, mesa)
    cena.a_janela(osk_nos=com_osk)
    cena.o_hefesto_volta()
    esperados = sorted(_aparelho(cena, n) for n in com_osk)
    assert sorted(cena.ops.soltos) == esperados
    assert sorted(cena.ops.presos) == esperados
    de_pe = {_aparelho(cena, n) for n in range(1, len(mesa) + 1)} - set(esperados)
    assert de_pe.isdisjoint(cena.ops.soltos)


def test_sem_revogar_nada_nenhum_driver_se_religa(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO, RADIO))
    cena.a_janela(osk_nos=())
    cena.o_hefesto_volta()
    assert cena.ops.revogados == []
    assert cena.ops.soltos == []


def test_cliente_do_hefesto_no_aparelho_adia_o_religar(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO,))
    cena.a_janela(osk_nos=(1,))
    cena.mundo.processo(DAEMON, "hefesto-dualsen")
    cena.mundo.segura(DAEMON, 10, cena.mundo.ev(1))
    cena.estado.lembrar_o_cliente(1, DAEMON)
    cena.o_hefesto_volta()
    assert cena.ops.revogados == [(TECLADO, 31), (TECLADO, 41)]
    assert cena.ops.soltos == []
    assert cena.linhas("religar_adiado") == [{"node": cena.nos[0], "motivo": "cliente"}]


def test_o_jogo_no_jsn_que_o_revoke_nao_alcanca_adia_o_religar(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO,))
    cena.a_janela(osk_nos=(1,))
    cena.mundo.processo(JOGO, "game.exe")
    cena.mundo.segura(JOGO, 7, cena.mundo.js(1))
    cena.o_hefesto_volta()
    assert cena.ops.soltos == []
    assert cena.linhas("driver_hid_religado_apos_revogar") == []


def test_lease_no_aparelho_adia_o_religar(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO, RADIO))
    cena.a_janela(osk_nos=(1, 2))
    cena.estado.by_conn[9] = {cena.nos[1]}
    cena.estado.retomar_o_esconderijo()
    assert cena.ops.soltos == [_aparelho(cena, 1)]
    assert cena.linhas("religar_adiado") == [{"node": cena.nos[1], "motivo": "lease"}]


def test_o_mesmo_aparelho_nao_se_religa_duas_vezes_na_janela(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO,))
    cena.a_janela(osk_nos=(1,))
    cena.estado.retomar_o_esconderijo()
    cena.ops.revogados.clear()
    cena.estado._segurados.clear()
    cena.mundo.abrir_a_sessao()
    cena.estado.entregue = True
    cena.agora += hb.JANELA_DO_RELIGAR_REVOGADO_S - 1
    cena.estado.retomar_o_esconderijo()
    assert cena.ops.soltos == [_aparelho(cena, 1)]
    assert cena.linhas("religar_adiado") == [{"node": cena.nos[0], "motivo": "janela"}]
    cena.ops.revogados.clear()
    cena.mundo.abrir_a_sessao()
    cena.estado.entregue = True
    cena.agora += 2
    cena.estado.retomar_o_esconderijo()
    assert cena.ops.soltos == [_aparelho(cena, 1)] * 2


def test_falha_do_unbind_vai_ao_diario_e_nao_derruba_o_fechamento(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO,))
    cena.a_janela(osk_nos=(1,))
    cena.ops.falha_do_unbind = True
    cena.o_hefesto_volta()
    assert cena.linhas("religar_falhou")[0]["passo"] == "unbind"
    assert cena.linhas("driver_hid_religado_apos_revogar") == []
    assert cena.linhas("entrega_desfeita") != []


def test_o_bind_que_falha_uma_vez_tenta_de_novo(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO,))
    cena.a_janela(osk_nos=(1,))
    cena.ops.falhas_do_bind = 1
    cena.o_hefesto_volta()
    assert cena.ops.presos == [_aparelho(cena, 1)]
    assert cena.linhas("religar_falhou") == []


def test_so_o_retomar_religa_o_revogado_no_meio_de_uma_lease(tmp_path: Path) -> None:
    cena = _Cena(tmp_path, (CABO,))
    cena.mundo.abrir_a_sessao()
    cena.mundo.processo(TECLADO, "cosmic-osk")
    cena.mundo.segura(TECLADO, 31, cena.mundo.ev(1))
    for no in (*cena.mundo.dev.iterdir(), *cena.mundo.dev_input.iterdir()):
        no.chmod(0o600)
    cena.estado._aplicar_entradas(cena.nos[0])
    assert cena.ops.revogados == [(TECLADO, 31)]
    assert cena.ops.soltos == []
