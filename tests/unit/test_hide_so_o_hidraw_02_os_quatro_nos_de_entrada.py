from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.broker import hidraw_broker as hb
from hefesto_dualsense4unix.broker.hidraw_broker import (
    BrokerState,
    FsAclOps,
    StaleNodeError,
    decode_acl_user_uids,
    encode_access_acl,
    fechar_todo_fisico,
    reinicio_sem_abrir_pedido,
    restore_all_physical,
    validate_physical_input_node,
)

RAIZ = Path(__file__).resolve().parents[2]
REGRA_72 = RAIZ / "assets" / "72-hefesto-touchpad-motion-uaccess.rules"
REGRA_73 = RAIZ / "assets" / "73-hefesto-ps5-controller.rules"
TRANSFORMA = RAIZ / "scripts" / "regra_do_no_aberta.sh"
DOCTOR = RAIZ / "scripts" / "doctor.sh"
TESTE_DA_MARCA = 'TEST=="/run/hefesto-hidraw-broker/renasce-fechado/$id"'

UID = os.getuid()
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
class Mesa:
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
) -> Mesa:
    mesa = Mesa(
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
        os.setxattr(sonda, "system.posix_acl_access", encode_access_acl(UID))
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
        os.setxattr(gamepad, "system.posix_acl_access", encode_access_acl(UID))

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

        mudados, falhos = ops.abrir_entradas("hidraw5", UID)
        assert falhos == []
        assert len(mudados) == 5
        assert _modo(gamepad) == 0o660
        assert UID in _acl_do(gamepad)
        assert ops.entradas_fechadas_para("hidraw5", UID) == []
        assert ops.abrir_entradas("hidraw5", UID) == ([], [])

    def test_um_0600_com_acl_velha_conta_como_fechado(
        self, tmp_path: Path, acl_funciona: None
    ) -> None:
        mesa = _montar(tmp_path)
        no = mesa.dev_input / "event29"
        os.setxattr(no, "system.posix_acl_access", encode_access_acl(UID))
        no.chmod(0o600)
        abertas = mesa.ops().entradas_abertas("hidraw5")
        assert str(no) not in abertas


class TestOValidadorDoNoDeEntrada:
    @staticmethod
    def _stat_de_char(caminho: str) -> Any:
        from types import SimpleNamespace

        os.stat(caminho)
        return SimpleNamespace(st_mode=stat.S_IFCHR | 0o600, st_rdev=os.makedev(0, 0))

    def _valida(self, mesa: Mesa, no: str) -> str | None:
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
        allowed_uid=UID,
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


def _pede(st: BrokerState, conn: int, payload: dict[str, Any]) -> dict[str, Any]:
    resposta, fd = st.handle_line(conn, UID, json.dumps(payload).encode())
    if fd is not None:
        os.close(fd)
    return dict(resposta)


class TestAsEntradasSeguemALease:
    def test_o_hide_fecha_os_nos_de_entrada(self) -> None:
        st, ops, diario = _estado(no_nasce_fechado=True)
        assert _pede(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})["ok"]
        assert not ops.aberta("hidraw3")
        transicao = {"node": "/dev/hidraw3", "nos": "/dev/input/event-de-hidraw3"}
        assert ("entradas_fechadas", transicao) in diario

    def test_a_exposicao_transitoria_nao_abre_os_nos_de_entrada(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        resposta = _pede(st, 1, {"cmd": "expose", "node": "/dev/hidraw3"})
        assert resposta["state"] == "exposed"
        assert "/dev/hidraw3" not in ops.fechados
        assert not ops.aberta("hidraw3")

    def test_so_o_pedido_do_nativo_devolve_os_quatro(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        _pede(st, 1, {"cmd": "expose", "node": "/dev/hidraw3", "entradas": True})
        assert ops.aberta("hidraw3")
        assert _pede(st, 1, {"cmd": "status"})["entradas_expostas"] == ["/dev/hidraw3"]

        _pede(st, 1, {"cmd": "unexpose", "node": "/dev/hidraw3"})
        assert not ops.aberta("hidraw3")
        assert "/dev/hidraw3" in ops.fechados
        assert _pede(st, 1, {"cmd": "status"})["entradas_expostas"] == []

    def test_o_daemon_que_morre_no_nativo_fecha_tudo(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        _pede(st, 1, {"cmd": "expose", "node": "/dev/hidraw3", "entradas": True})
        st.on_conn_closed(1)
        assert not ops.aberta("hidraw3")
        assert "/dev/hidraw3" in ops.fechados

    def test_o_pedido_explicito_vence_o_hide_de_outra_conexao(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        _pede(st, 1, {"cmd": "expose", "node": "/dev/hidraw3", "entradas": True})
        _pede(st, 2, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert ops.aberta("hidraw3")
        assert "/dev/hidraw3" not in ops.fechados
        st.on_conn_closed(1)
        assert not ops.aberta("hidraw3")
        assert "/dev/hidraw3" in ops.fechados

    def test_no_mundo_historico_o_restore_devolve_os_nos(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=False)
        _pede(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert not ops.aberta("hidraw3")
        _pede(st, 1, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert ops.aberta("hidraw3")

    def test_no_mundo_da_cura_o_restore_mantem_fechado(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        _pede(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        _pede(st, 1, {"cmd": "restore", "node": "/dev/hidraw3"})
        assert not ops.aberta("hidraw3")

    def test_recusa_nao_toca_nos_de_entrada(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        _pede(st, 1, {"cmd": "hide", "node": "/dev/hidraw9"})
        _pede(st, 1, {"cmd": "hide", "node": "/tmp/hidraw3"})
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
            allowed_uid=UID, ops=OpsAntigo(), validator=_validador, dev_root="/dev",
            log=lambda *a, **k: None, no_nasce_fechado=True,
        )
        resposta, _ = st.handle_line(1, UID, b'{"cmd": "hide", "node": "/dev/hidraw3"}')
        assert resposta["ok"] is True


class TestOOpenServeOEvdevDoFisico:
    def test_o_fd_do_evdev_sai_pelo_open(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True)
        resposta, fd = st.handle_line(
            1, UID, json.dumps({"cmd": "open", "node": "/dev/input/event29"}).encode()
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
            1, UID, json.dumps({"cmd": "open", "node": "/dev/input/event99"}).encode()
        )
        assert fd is None
        assert resposta["error"] == "reject_not_physical_dualsense"
        assert not any(c[0] == "open_entrada" for c in ops.chamadas)

    def test_js_e_caminho_torto_caem_na_recusa_do_hidraw(self) -> None:
        st, _, _ = _estado()
        for torto in ("/dev/input/js1", "/dev/input/../hidraw3", "/dev/input/event1x"):
            resposta, fd = st.handle_line(
                1, UID, json.dumps({"cmd": "open", "node": torto}).encode()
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
            uid=UID, ops=ops, dev_root="/dev", sys_class_hidraw=str(_lista(tmp_path, "hidraw3")),
            validator=_validador, log=lambda *a, **k: None,
        )
        assert not ops.aberta("hidraw3")

    def test_o_piso_de_recuperacao_abre_os_nos_de_entrada(self, tmp_path: Path) -> None:
        ops = OpsComEntradas(entradas_abertas=False)
        restore_all_physical(
            uid=UID, ops=ops, dev_root="/dev", sys_class_hidraw=str(_lista(tmp_path, "hidraw3")),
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
        assert reinicio_sem_abrir_pedido(str(arquivo), dono_esperado=UID) is True

    def test_pedido_velho_e_lixo(self, tmp_path: Path) -> None:
        arquivo = self._pedido(tmp_path, idade=hb.REINICIO_SEM_ABRIR_VALIDADE_S + 30)
        assert reinicio_sem_abrir_pedido(str(arquivo), dono_esperado=UID) is False

    def test_pedido_que_outro_escreveria_nao_vale(self, tmp_path: Path) -> None:
        arquivo = self._pedido(tmp_path, modo=0o666)
        assert reinicio_sem_abrir_pedido(str(arquivo), dono_esperado=UID) is False

    def test_pedido_de_outro_dono_nao_vale(self, tmp_path: Path) -> None:
        arquivo = self._pedido(tmp_path)
        assert reinicio_sem_abrir_pedido(str(arquivo), dono_esperado=UID + 1) is False

    def test_sem_pedido_nao_vale(self, tmp_path: Path) -> None:
        assert reinicio_sem_abrir_pedido(str(tmp_path / "nada"), dono_esperado=UID) is False

    def test_o_broker_que_sai_num_reinicio_pedido_nao_abre(self) -> None:
        st, ops, diario = _estado(no_nasce_fechado=True, reinicio_sem_abrir=lambda: True)
        _pede(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        ops.chamadas.clear()

        assert st.restore_everything() == []
        assert ops.chamadas == []
        assert "/dev/hidraw3" in ops.fechados
        assert any(evento == "reinicio_sem_abrir" for evento, _ in diario)

    def test_o_broker_que_para_de_verdade_abre_tudo(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True, reinicio_sem_abrir=lambda: False)
        _pede(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})

        assert st.restore_everything() == ["/dev/hidraw3"]
        assert "/dev/hidraw3" not in ops.fechados
        assert ops.aberta("hidraw3")

    def test_o_broker_que_para_abre_as_entradas_do_no_so_exposto(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=True, reinicio_sem_abrir=lambda: False)
        _pede(st, 1, {"cmd": "expose", "node": "/dev/hidraw3"})
        assert not ops.aberta("hidraw3")

        st.restore_everything()
        assert ops.aberta("hidraw3")

    def test_no_mundo_historico_o_pedido_tambem_segura(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=False, reinicio_sem_abrir=lambda: True)
        _pede(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
        assert st.restore_everything() == []
        assert "/dev/hidraw3" in ops.fechados

    def test_no_mundo_historico_a_parada_de_verdade_abre(self) -> None:
        st, ops, _ = _estado(no_nasce_fechado=False, reinicio_sem_abrir=lambda: False)
        _pede(st, 1, {"cmd": "hide", "node": "/dev/hidraw3"})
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
