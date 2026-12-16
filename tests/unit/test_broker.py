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
                        velho = morto / f"{os.path.basename(alvo)} (deleted)"
                        os.link(alvo, velho)
                    else:
                        velho = morto / os.path.basename(alvo)
                        velho.write_bytes(b"")
                    link.unlink()
                    link.symlink_to(velho)


class _Cena:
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

    def esconder(self, n: int) -> None:
        resposta, fd = self.estado.handle_line(
            1, UID, json.dumps({"cmd": "hide", "node": self.nos[n - 1]}).encode())
        if fd is not None:
            os.close(fd)
        assert resposta["ok"] is True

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
    assert m.vivos_de(JOGO) == []
    cena.agora += hb.JANELA_DO_RELIGAR_REVOGADO_S + 1
    m.segura(DAEMON, 12, cena.nos[0])
    for _volta in range(3):
        cena.esconder(1)
    assert cena.ops.soltos == [m.aparelhos[1]]
    assert cena.linhas("religar_adiado") == []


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
