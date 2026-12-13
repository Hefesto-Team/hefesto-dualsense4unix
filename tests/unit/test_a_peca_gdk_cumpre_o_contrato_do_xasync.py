from __future__ import annotations

import importlib.util
import shutil
import struct
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

from hefesto_dualsense4unix.integrations import receitas_de_ambiente as rda

_RAIZ = Path(__file__).resolve().parents[2]
_FONTE = _RAIZ / "assets" / "gdk-runtime"
_CONSTRUIR = _FONTE / "construir.sh"
_ENSAIO = _RAIZ / "scripts" / "ensaios" / "o_contrato_da_peca_gdk.py"
_CC = "x86_64-w64-mingw32-gcc-posix"


def _ensaio() -> ModuleType:
    spec = importlib.util.spec_from_file_location("o_contrato_da_peca_gdk", _ENSAIO)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def test_o_pino_sem_sha256_valido_nao_aceita_peca_nenhuma(tmp_path: Path) -> None:
    pino = tmp_path / "pino.txt"
    pino.write_text("sha256=nao-e-hex\n", encoding="utf-8")
    dll = rda.pasta_da_peca(tmp_path) / "x86_64-windows" / "xgameruntime.dll"
    dll.parent.mkdir(parents=True)
    dll.write_bytes(b"MZ")
    assert not rda.peca_do_hefesto_instalada(tmp_path, pino)
    assert not rda.peca_do_hefesto_instalada(tmp_path, tmp_path / "nao-existe.txt")


def _pe_de_mentira(caminho: Path, lfanew: int) -> bytes:
    corpo = bytearray(b"MZ" + b"\0" * 254)
    corpo[60:64] = struct.pack("<I", lfanew)
    caminho.write_bytes(bytes(corpo))
    return bytes(corpo)


def _marcar(dll: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(_CONSTRUIR), "--marcar", str(dll)],
        capture_output=True, text=True, timeout=20, check=False,
    )


def test_a_marca_builtin_do_wine_vai_no_0x40(tmp_path: Path) -> None:
    dll = tmp_path / "x.dll"
    antes = _pe_de_mentira(dll, 128)
    assert _marcar(dll).returncode == 0
    depois = dll.read_bytes()
    assert depois[0x40:0x51] == b"Wine builtin DLL\0"
    assert depois[:0x40] == antes[:0x40] and depois[0x51:] == antes[0x51:]


def test_a_marca_recusa_o_pe_cujo_cabecalho_o_usuario_cobriria(tmp_path: Path) -> None:
    dll = tmp_path / "x.dll"
    antes = _pe_de_mentira(dll, 64)
    feito = _marcar(dll)
    assert feito.returncode != 0 and "cobriria" in feito.stderr
    assert dll.read_bytes() == antes, "a recusa escreveu no arquivo"


def test_a_marca_recusa_o_que_nao_e_pe(tmp_path: Path) -> None:
    dll = tmp_path / "x.dll"
    dll.write_bytes(b"\x7fELF" + b"\0" * 200)
    assert _marcar(dll).returncode != 0


def test_o_juiz_passa_so_a_prova_que_apareceu_com_ok() -> None:
    ensaio = _ensaio()
    linhas = [
        "lixo do wine que não é JSON",
        '{"prova": "fila_nula", "ok": true}',
        '{"prova": "sem_fila_do_processo", "ok": false}',
        '{"prova": "duplicate_close", "ok": "true"}',
        "{quebrado",
        '{"fim": true}',
    ]
    veredito = ensaio.julgar(linhas)
    assert set(veredito) == set(ensaio.PROVAS)
    assert veredito["fila_nula"] is True
    assert veredito["sem_fila_do_processo"] is False
    assert veredito["duplicate_close"] is False, "só o booleano true conta"
    assert veredito["terminate_espera"] is False, "a prova que não apareceu reprova"


def test_o_ensaio_recusa_prefixo_no_home(tmp_path: Path) -> None:
    ensaio = _ensaio()
    with pytest.raises(SystemExit):
        ensaio.prefixo_seguro(Path.home())
    with pytest.raises(SystemExit):
        ensaio.prefixo_seguro(Path.home() / ".wine")
    assert ensaio.prefixo_seguro(Path("/tmp/vz-prefixo-de-teste")) == Path(
        "/tmp/vz-prefixo-de-teste"
    ).resolve()


@pytest.mark.skipif(shutil.which(_CC) is None, reason="sem o mingw-w64 no PATH")
def test_o_fonte_de_hoje_compila_no_binario_do_pino(tmp_path: Path) -> None:
    feito = subprocess.run(
        ["bash", str(_CONSTRUIR), str(tmp_path / "saida"), "--conferir"],
        capture_output=True, text=True, timeout=300, check=False,
    )
    assert feito.returncode == 0, feito.stderr
    dll = (tmp_path / "saida" / "xgameruntime.dll").read_bytes()
    assert dll[0x40:0x51] == b"Wine builtin DLL\0"


_WINE = _ensaio().WINE_PADRAO

_precisa_do_wine = pytest.mark.skipif(
    shutil.which(_CC) is None or not _WINE.exists(),
    reason="sem o mingw-w64 no PATH ou sem um GE-Proton na Steam",
)


@pytest.fixture(scope="module")
def _prefixo_do_ensaio() -> Iterator[Path]:
    ensaio = _ensaio()
    raiz = Path(tempfile.mkdtemp(prefix="gdkcontrato-", dir="/tmp"))
    try:
        yield ensaio.prefixo_seguro(raiz / "pfx")
    finally:
        env = ensaio.ambiente_wine(raiz / "pfx")
        subprocess.run([str(_WINE.with_name("wineserver")), "-k"], env=env, check=False,
                       timeout=60, capture_output=True)
        shutil.rmtree(raiz, ignore_errors=True)


@_precisa_do_wine
def test_o_ensaio_do_contrato_passa_no_wine(
    _prefixo_do_ensaio: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    feito = _ensaio().main(["--wine", str(_WINE), "--prefixo", str(_prefixo_do_ensaio)])
    saida = capsys.readouterr().out
    assert feito == 0, saida
    assert "PASSA  dados_do_provedor_vivem" in saida, saida
    assert "PASSA  dowork_sem_pendente_conclui" in saida, saida


@_precisa_do_wine
@pytest.mark.parametrize("mordida", ["provedor", "dowork"])
def test_a_cura_da_saida_do_dungeons_ii_morde_no_wine(
    _prefixo_do_ensaio: Path, capsys: pytest.CaptureFixture[str], mordida: str
) -> None:
    feito = _ensaio().main(["--wine", str(_WINE), "--prefixo", str(_prefixo_do_ensaio),
                            "--mordida", mordida])
    saida = capsys.readouterr().out
    assert feito == 0, f"com a mordida {mordida} a prova devia reprovar:\n{saida}"


def test_o_wine_do_ensaio_nasce_sem_enxergar_os_controles(tmp_path: Path) -> None:
    dito = tmp_path / "dito"
    for nome in ("wine", "wineserver"):
        falso = tmp_path / nome
        falso.write_text(f'#!/bin/sh\necho "$WINEDLLOVERRIDES" >> "{dito}"\n', encoding="utf-8")
        falso.chmod(0o755)
    _ensaio().preparar_prefixo(tmp_path / "wine", tmp_path / "pfx")
    pedidos = dito.read_text(encoding="utf-8").split()
    assert pedidos, "o Wine de mentira não foi chamado"
    for pedido in pedidos:
        desligados = next(p for p in pedido.split(";") if p.endswith("="))
        assert "winebus.sys" in desligados[:-1].split(","), pedido
