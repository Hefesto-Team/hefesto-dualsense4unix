from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import ar_do_adaptador as ar
from hefesto_dualsense4unix.integrations import conexao_zumbi as cz
from tests.unit.test_o_ar_do_adaptador import KernelDeMentira

DONGLE_A = "aa:bb:cc:00:00:11"
DONGLE_B = "aa:bb:cc:00:00:33"
SAO = "aa:bb:cc:00:00:22"
OUTRO = "aa:bb:cc:00:00:55"
FONE = "aa:bb:cc:00:00:66"
ZUMBI = "aa:bb:cc:00:00:44"

TIPO_SCO = 0x00


@pytest.fixture(autouse=True)
def _sem_hcitool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vazio = tmp_path / "bin-sem-hcitool"
    vazio.mkdir()
    monkeypatch.setenv("PATH", str(vazio))
    assert shutil.which("hcitool") is None


def _mesa() -> tuple[KernelDeMentira, ar.LeitorDoKernel]:
    kernel = KernelDeMentira()
    kernel.por(0, DONGLE_A)["enlaces"] = [
        (5, SAO, ar.TIPO_ACL),
        (6, OUTRO, ar.TIPO_ACL),
        (7, FONE, TIPO_SCO),
    ]
    kernel.por(1, DONGLE_B)["enlaces"] = [(9, ZUMBI, ar.TIPO_ACL)]
    return kernel, ar.LeitorDoKernel(ioctl=kernel.ioctl)


def _mudo(tmp_path: Path) -> Path:
    raiz = tmp_path / "bluetooth"
    (raiz / "hci0").mkdir(parents=True)
    (raiz / "hci0:5").mkdir()
    return raiz


def test_os_enlaces_acl_saem_do_kernel_cada_um_no_seu_adaptador() -> None:
    _kernel, leitor = _mesa()

    achados, impedimentos = cz.links_de_pe({"hci0": DONGLE_A, "hci1": DONGLE_B}, leitor=leitor)

    assert impedimentos == []
    assert sorted((link.hci, link.adaptador, link.controle) for link in achados) == [
        ("hci0", DONGLE_A, SAO),
        ("hci0", DONGLE_A, OUTRO),
        ("hci1", DONGLE_B, ZUMBI),
    ]


def test_o_sco_nao_e_controle() -> None:
    _kernel, leitor = _mesa()

    achados, _ = cz.links_de_pe({"hci0": DONGLE_A}, leitor=leitor)

    assert FONE not in {link.controle for link in achados}


def test_o_kernel_que_nao_responde_e_impedimento_e_nao_lista_vazia() -> None:
    kernel, leitor = _mesa()
    kernel.falhar.add(ar.HCIGETCONNLIST)

    achados, impedimentos = cz.links_de_pe({"hci0": DONGLE_A, "hci1": DONGLE_B}, leitor=leitor)

    assert achados == []
    assert impedimentos == [
        "o kernel não listou as conexões de rádio de hci0",
        "o kernel não listou as conexões de rádio de hci1",
    ]

    vazio = KernelDeMentira()
    vazio.por(0, DONGLE_A)
    assert cz.links_de_pe({"hci0": DONGLE_A}, leitor=ar.LeitorDoKernel(ioctl=vazio.ioctl)) == (
        [],
        [],
    )


def test_os_adaptadores_descem_para_o_kernel_quando_o_sysfs_cala(tmp_path: Path) -> None:
    kernel, leitor = _mesa()
    kernel.por(2, "aa:bb:cc:00:00:77", ligado=False)

    assert cz.adaptadores_na_mesa(_mudo(tmp_path), leitor=leitor) == {
        "hci0": DONGLE_A,
        "hci1": DONGLE_B,
    }


def test_o_sysfs_que_responde_nao_pergunta_ao_kernel(tmp_path: Path) -> None:
    kernel, leitor = _mesa()
    raiz = tmp_path / "bluetooth"
    (raiz / "hci0").mkdir(parents=True)
    (raiz / "hci0" / "address").write_text(DONGLE_A.upper() + "\n", encoding="utf-8")

    assert cz.adaptadores_na_mesa(raiz, leitor=leitor) == {"hci0": DONGLE_A}
    assert kernel.pedidos == []


def test_a_mesa_inteira_acha_o_zumbi_sem_o_hcitool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _kernel, leitor = _mesa()
    monkeypatch.setattr(
        cz,
        "enderecos_que_o_bluez_conhece",
        lambda **_k: {("hci0", SAO), ("hci0", OUTRO)},
    )

    links, com_hid, conhecidos, impedimentos = cz.olhar_a_mesa(
        raiz_adaptadores=_mudo(tmp_path),
        raiz_hidraw=tmp_path / "hidraw-vazio",
        leitor=leitor,
    )

    assert impedimentos == []
    assert cz.zumbis(links, com_hid, conhecidos) == [
        cz.LinkDeRadio(hci="hci1", adaptador=DONGLE_B, controle=ZUMBI)
    ]


