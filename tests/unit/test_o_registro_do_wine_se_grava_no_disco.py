"""O registro do Wine se grava no disco e o prefixo se reconhece por onde se chega nele.

``_gravar_com_backup`` põe o backup, o temporário e a pasta no disco antes de voltar, e
``wineserver_do_prefixo_vivo`` compara o diretório (``st_dev``, ``st_ino``) e não o texto: o mesmo
prefixo alcançado por um link ou um bind da biblioteca é o mesmo, e escrever nele com o
``wineserver`` vivo seria perder a escrita quando ele sair.

TUDO É DE MENTIRA: o prefixo, o link e o ``/proc`` moram em ``tmp_path``.

AS MORDIDAS: o ``normpath`` sozinho de volta reprova o prefixo alcançado por link; sem o ``fsync``
do backup, do temporário ou da pasta, o espião reprova.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import audio_ks_dualsense as ks


def _proc(raiz: Path, prefixo: str, comm: str = "wineserver") -> Path:
    proc = raiz / "proc"
    pasta = proc / "4242"
    pasta.mkdir(parents=True)
    (pasta / "comm").write_text(f"{comm}\n", encoding="utf-8")
    (pasta / "environ").write_bytes(f"HOME=/x\0WINEPREFIX={prefixo}\0".encode())
    return proc


@pytest.fixture()
def prefixo(tmp_path: Path) -> Path:
    pfx = tmp_path / "biblioteca" / "compatdata" / "1" / "pfx"
    pfx.mkdir(parents=True)
    (pfx / "system.reg").write_text("WINE REGISTRY Version 2\n", encoding="utf-8")
    return pfx


def test_o_prefixo_alcancado_por_link_conta_como_ocupado(tmp_path: Path, prefixo: Path) -> None:
    (tmp_path / "atalho").symlink_to(tmp_path / "biblioteca")
    pelo_link = tmp_path / "atalho" / "compatdata" / "1" / "pfx"
    assert os.path.normpath(pelo_link) != os.path.normpath(prefixo)
    proc = _proc(tmp_path, str(pelo_link))
    assert ks.wineserver_do_prefixo_vivo(prefixo, proc) is True
    resultado = ks.aplicar(prefixo.parent, controles=[], proc=proc)
    assert resultado.motivo == "ocupado" and resultado.escreveu is False
    assert (prefixo / "system.reg").read_text(encoding="utf-8") == "WINE REGISTRY Version 2\n"


def test_o_mesmo_texto_e_outro_prefixo(tmp_path: Path, prefixo: Path) -> None:
    outro = tmp_path / "biblioteca" / "compatdata" / "2" / "pfx"
    outro.mkdir(parents=True)
    assert ks.wineserver_do_prefixo_vivo(prefixo, _proc(tmp_path, str(prefixo))) is True
    assert ks.wineserver_do_prefixo_vivo(outro, _proc(tmp_path / "x", str(prefixo))) is False


def test_outro_processo_com_o_mesmo_prefixo_nao_conta(tmp_path: Path, prefixo: Path) -> None:
    assert ks.wineserver_do_prefixo_vivo(prefixo, _proc(tmp_path, str(prefixo), "bash")) is False


def test_sem_stat_o_texto_e_a_reserva(tmp_path: Path) -> None:
    sumido = tmp_path / "sumiu" / "pfx"
    assert ks.wineserver_do_prefixo_vivo(sumido, _proc(tmp_path, f"{sumido}/../pfx")) is True
    assert ks.wineserver_do_prefixo_vivo(sumido, _proc(tmp_path / "y", "/outro/pfx")) is False


def _espiao(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    visto: list[str] = []
    real = os.fsync

    def _fsync(fd: int) -> None:
        visto.append(os.readlink(f"/proc/self/fd/{fd}"))
        real(fd)

    monkeypatch.setattr(os, "fsync", _fsync)
    return visto


def test_o_registro_so_volta_com_o_backup_o_temporario_e_a_pasta_no_disco(
    tmp_path: Path, prefixo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registro = prefixo / "system.reg"
    visto = _espiao(monkeypatch)
    ks._gravar_com_backup(registro, "novo\n")
    assert registro.read_text(encoding="utf-8") == "novo\n"
    assert (prefixo / ("system.reg" + ks._BACKUP)).read_text(encoding="utf-8") == (
        "WINE REGISTRY Version 2\n")
    assert not (prefixo / ("system.reg" + ks._TMP)).exists()
    assert visto == [
        str(prefixo / ("system.reg" + ks._BACKUP)),
        str(prefixo / ("system.reg" + ks._TMP)),
        str(prefixo),
    ]


def test_o_byte_fora_de_utf8_passa_igual(tmp_path: Path, prefixo: Path) -> None:
    registro = prefixo / "system.reg"
    bruto = b"WINE\n\"nome\"=\"caf\xe9\"\n"
    registro.write_bytes(bruto)
    texto = registro.read_text(encoding="utf-8", errors="surrogateescape")
    ks._gravar_com_backup(registro, texto + "[novo]\n")
    assert registro.read_bytes() == bruto + b"[novo]\n"
    assert (prefixo / ("system.reg" + ks._BACKUP)).read_bytes() == bruto


def test_a_pasta_que_nao_aceita_fsync_nao_derruba_a_gravacao(
    prefixo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = os.fsync

    def _fsync(fd: int) -> None:
        if os.path.isdir(f"/proc/self/fd/{fd}"):
            raise OSError(22, "sem fsync de diretório")
        real(fd)

    monkeypatch.setattr(os, "fsync", _fsync)
    ks._gravar_com_backup(prefixo / "system.reg", "novo\n")
    assert (prefixo / "system.reg").read_text(encoding="utf-8") == "novo\n"
