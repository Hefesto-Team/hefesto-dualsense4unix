"""O dublê do `/dev/uhid` só age no descritor falso; o `os` do resto do processo segue vivo.

Medida em 29/11/2026: o `os.open` trocado por um dublê que devolve um número em qualquer caminho
entregou ao `rmtree` do teardown um descritor que não existe (EBADF no `fstat`), em 24 casos.

MORDIDA: devolva o `lambda *_a, **_k: 4242` ao `os.open` de `trocar_o_os_do_uhid` e os dois
últimos reprovam.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from tests.unit.uhid_de_mentira import FD_FALSO, trocar_o_os_do_uhid


@pytest.fixture()
def armado(monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    escritos: list[bytes] = []

    def _escrever(dados: bytes) -> int:
        escritos.append(dados)
        return len(dados)

    def _ler() -> bytes:
        raise BlockingIOError

    trocar_o_os_do_uhid(monkeypatch, ao_escrever=_escrever, ao_ler=_ler)
    return escritos


def test_so_o_dev_uhid_devolve_o_descritor_falso(armado: list[bytes]) -> None:
    assert os.open("/dev/uhid", os.O_RDWR) == FD_FALSO
    os.write(FD_FALSO, b"abc")
    assert armado == [b"abc"]
    os.close(FD_FALSO)


def test_o_open_de_outro_caminho_devolve_um_descritor_de_verdade(
    armado: list[bytes], tmp_path: Path
) -> None:
    fd = os.open(str(tmp_path), os.O_RDONLY | os.O_NONBLOCK)
    try:
        assert fd != FD_FALSO
        os.fstat(fd)
    finally:
        os.close(fd)


def test_o_rmtree_com_o_uhid_armado_nao_cai_em_ebadf(armado: list[bytes], tmp_path: Path) -> None:
    pasta = tmp_path / "c1"
    (pasta / "dentro").mkdir(parents=True)
    shutil.rmtree(pasta)
    assert not pasta.exists()
