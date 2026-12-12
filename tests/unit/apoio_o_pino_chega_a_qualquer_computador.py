from __future__ import annotations

import socket
import struct
import tarfile
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import proton_pin as pp

RAIZ = Path(__file__).resolve().parents[2]

PINO = "GE-Proton11-7-x86_64"
_TAB = "\t"


def _tarball(onde: Path, nome: str = PINO) -> Path:
    src = onde / "tar-src" / nome
    src.mkdir(parents=True)
    (src / "proton").write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    (src / "version").write_text(f"1 {nome}\n", encoding="utf-8")
    tarball = onde / f"{nome}.tar.gz"
    with tarfile.open(tarball, "w:gz") as tar:
        tar.add(src, arcname=nome)
    return tarball


def _conf(tarball: Path, onde: Path) -> Path:
    conf = onde / "proton-pin.conf"
    conf.write_text(
        f"name={PINO}\nurl=https://exemplo.invalido/{PINO}.tar.gz\n"
        f"sha256={pp.sha256_of_file(tarball)}\n",
        encoding="utf-8",
    )
    return conf


def _config_vdf(entradas: dict[str, str] | None) -> str:
    ctm = ""
    if entradas is not None:
        blocos = "".join(
            f'{_TAB * 5}"{appid}"\n{_TAB * 5}{{\n'
            f'{_TAB * 6}"name"{_TAB * 2}"{nome}"\n'
            f'{_TAB * 6}"config"{_TAB * 2}""\n'
            f'{_TAB * 6}"priority"{_TAB * 2}"250"\n'
            f"{_TAB * 5}}}\n"
            for appid, nome in entradas.items()
        )
        ctm = f'{_TAB * 4}"CompatToolMapping"\n{_TAB * 4}{{\n{blocos}{_TAB * 4}}}\n'
    return (
        '"InstallConfigStore"\n{\n'
        f'{_TAB}"Software"\n{_TAB}{{\n'
        f'{_TAB * 2}"Valve"\n{_TAB * 2}{{\n'
        f'{_TAB * 3}"Steam"\n{_TAB * 3}{{\n'
        f"{ctm}"
        f"{_TAB * 3}}}\n{_TAB * 2}}}\n{_TAB}}}\n}}\n"
    )


def _appinfo(apps: dict[str, str | None], formato: int = 29) -> bytes:
    tabela: list[str] = []

    def chave(nome: str) -> bytes:
        if formato == 28:
            return nome.encode() + b"\0"
        if nome not in tabela:
            tabela.append(nome)
        return struct.pack("<I", tabela.index(nome))

    corpo = b""
    for appid, oslist in apps.items():
        comum = b"\x01" + chave("name") + b"Um Jogo\0"
        if oslist is not None:
            comum += b"\x01" + chave("oslist") + oslist.encode() + b"\0"
        vdf = (
            b"\x00" + chave("appinfo")
            + b"\x02" + chave("appid") + struct.pack("<i", int(appid))
            + b"\x00" + chave("common") + comum + b"\x08"
            + b"\x08" + b"\x08"
        )
        cabecalho = struct.pack("<IIQ", 2, 0, 0) + b"\0" * 20 + struct.pack("<I", 1) + b"\0" * 20
        entrada = cabecalho + vdf
        corpo += struct.pack("<II", int(appid), len(entrada)) + entrada
    corpo += struct.pack("<I", 0)
    magia = 0x07564429 if formato == 29 else 0x07564428
    if formato == 28:
        return struct.pack("<II", magia, 1) + corpo
    inicio = 16
    fim_do_corpo = inicio + len(corpo)
    strings = struct.pack("<I", len(tabela)) + b"".join(s.encode() + b"\0" for s in tabela)
    return struct.pack("<IIq", magia, 1, fim_do_corpo) + corpo + strings


def _steam_de_verdade(home: Path) -> Path:
    raiz = home / ".steam/steam"
    (raiz / "config").mkdir(parents=True)
    (raiz / "steamapps").mkdir(parents=True)
    (raiz / "steam.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    (raiz / "config" / "config.vdf").write_text(_config_vdf(None), encoding="utf-8")
    return raiz


def _jogo(raiz: Path, appid: str, nome: str = "Um Jogo") -> None:
    (raiz / "steamapps" / f"appmanifest_{appid}.acf").write_text(
        f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{nome}"\n}}\n',
        encoding="utf-8",
    )


def _pino_na(raiz: Path, nome: str = PINO) -> Path:
    pino = raiz / "compatibilitytools.d" / nome
    pino.mkdir(parents=True)
    (pino / "proton").write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    (pino / "version").write_text(f"1 {nome}\n", encoding="utf-8")
    return pino


@pytest.fixture(autouse=True)
def trava_da_rede(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    pedidos: list[object] = []
    conectar = socket.socket.connect

    def _conectar(sock: socket.socket, endereco: object) -> None:
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            pedidos.append(endereco)
            raise OSError(f"o teste do pino foi à rede: {endereco}")
        conectar(sock, endereco)

    def _resolver(host: object, *_a: object, **_k: object) -> list[object]:
        pedidos.append(host)
        raise OSError(f"o teste do pino foi à rede: {host}")

    monkeypatch.setattr(socket.socket, "connect", _conectar)
    monkeypatch.setattr(socket, "getaddrinfo", _resolver)
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge",
                        lambda *_a, **_k: pp.Atualizacao("nao_consultado"))
    yield pedidos
    assert not pedidos, f"o teste do pino pediu rede: {pedidos}"


@pytest.fixture()
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "lar"
    casa.mkdir()
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa / ".config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(casa / ".cache"))
    monkeypatch.setenv("XDG_STATE_HOME", str(casa / ".local/state"))
    monkeypatch.setattr(pp, "steam_running", lambda: False)
    monkeypatch.setattr(pp, "steam_game_running", lambda: False)
    return casa


@pytest.fixture()
def download_local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    tarball = _tarball(tmp_path / "release")
    estado = {"baixou": 0, "tarball": tarball, "conf": _conf(tarball, tmp_path)}

    def _baixar(_url: str, destino: Path) -> None:
        estado["baixou"] += 1
        destino.write_bytes(tarball.read_bytes())

    monkeypatch.setattr(pp, "baixar_a_release", _baixar)
    return estado


def _mapa(raiz: Path) -> dict[str, str]:
    return pp.extract_compat_tool_mapping(
        (raiz / "config" / "config.vdf").read_text(encoding="utf-8"))


@pytest.fixture()
def mesa(lar: Path) -> Path:
    raiz = _steam_de_verdade(lar)
    _pino_na(raiz)
    (raiz / "appcache").mkdir()
    (raiz / "appcache" / "appinfo.vdf").write_bytes(_appinfo({
        "9906335": "windows,macos,linux", "9949958": "windows"}))
    for appid in ("9906335", "9949958"):
        _jogo(raiz, appid)
    (raiz / "steamapps" / "compatdata" / "9949958").mkdir(parents=True)
    return raiz


