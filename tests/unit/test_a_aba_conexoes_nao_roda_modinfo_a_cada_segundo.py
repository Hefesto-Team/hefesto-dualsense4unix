"""O `modinfo` do driver da casa roda uma vez, não a cada leitura da aba Conexões."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import curas_da_casa, exame_da_mesa

KERNEL = "0.0.0-teste"
LEITURAS = 60


@pytest.fixture(autouse=True)
def _sem_memoria() -> None:
    curas_da_casa._modinfos_lembrados.clear()


class _Lar:
    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz
        self.modinfos = 0
        self.srcversion = "INSTALADO"
        dkms = raiz / "dkms"
        self.ko = raiz / "lib" / "modules" / KERNEL / "updates" / "dkms" / "hid_playstation.ko"
        self.ko.parent.mkdir(parents=True)
        self.ko.write_bytes(b"ko")
        copia = dkms / "hefesto-hid-playstation" / "kernel-x" / "module"
        copia.mkdir(parents=True)
        (copia / "hid_playstation.ko").write_bytes(b"ko")
        (dkms / "hefesto-hid-playstation" / "1.0.0").mkdir(parents=True)
        sys_module = raiz / "sys" / "module" / "hid_playstation"
        sys_module.mkdir(parents=True)
        (sys_module / "srcversion").write_text("INSTALADO\n", encoding="utf-8")
        self.modulos = raiz / "modules"
        self.modulos.write_text("hid_playstation 1 0 - Live 0x0\n", encoding="utf-8")
        self.maquina = curas_da_casa.Maquina(
            sys_module=raiz / "sys" / "module", dkms=dkms, raiz=raiz, kernel=KERNEL,
            comando=self.comando)

    def comando(self, argv: object) -> str | None:
        lista = list(argv)  # type: ignore[call-overload]
        assert lista[0] == "modinfo"
        self.modinfos += 1
        return f"filename:       {self.ko}\nsrcversion:     {self.srcversion}\n"

    def ler(self) -> object:
        return exame_da_mesa.suporte_ao_controle(
            modulos=self.modulos, diretorio_do_modulo=self.raiz / "ausente", maquina=self.maquina)


def test_sessenta_leituras_dao_um_modinfo(tmp_path: Path) -> None:
    lar = _Lar(tmp_path)
    estados = {lar.ler().estado for _ in range(LEITURAS)}  # type: ignore[attr-defined]
    assert lar.modinfos == 1
    assert estados == {exame_da_mesa.ESTADO_CERTO}


def test_o_mtime_do_ko_que_muda_relê(tmp_path: Path) -> None:
    lar = _Lar(tmp_path)
    for _ in range(LEITURAS):
        lar.ler()
    marca = lar.ko.stat().st_mtime_ns + 5_000_000_000
    os.utime(lar.ko, ns=(marca, marca))
    for _ in range(LEITURAS):
        lar.ler()
    assert lar.modinfos == 2


def test_o_modulo_novo_pelo_depmod_relê(tmp_path: Path) -> None:
    lar = _Lar(tmp_path)
    lar.ler()
    dep = lar.raiz / "lib" / "modules" / KERNEL / "modules.dep"
    dep.write_text("novo\n", encoding="utf-8")
    lar.ler()
    lar.ler()
    assert lar.modinfos == 2


def test_o_ko_que_some_nao_fica_lembrado(tmp_path: Path) -> None:
    lar = _Lar(tmp_path)
    lar.ler()
    lar.ko.unlink()
    lar.ler()
    lar.ler()
    assert lar.modinfos == 3


def test_o_kernel_novo_relê(tmp_path: Path) -> None:
    lar = _Lar(tmp_path)
    lar.ler()
    outra = curas_da_casa.Maquina(
        sys_module=lar.maquina.sys_module, dkms=lar.maquina.dkms, raiz=lar.raiz,
        kernel="1.1.1-outro", comando=lar.comando)
    curas_da_casa.modulo(outra, *curas_da_casa.MODULOS[0])
    curas_da_casa.modulo(outra, *curas_da_casa.MODULOS[0])
    assert lar.modinfos == 2


def test_o_driver_que_caiu_continua_caido_do_cache(tmp_path: Path) -> None:
    lar = _Lar(tmp_path)
    (lar.maquina.sys_module / "hid_playstation" / "srcversion").write_text(
        "OUTRO\n", encoding="utf-8")
    for _ in range(3):
        assert lar.ler().estado == exame_da_mesa.ESTADO_ATENCAO  # type: ignore[attr-defined]
    assert lar.modinfos == 1
