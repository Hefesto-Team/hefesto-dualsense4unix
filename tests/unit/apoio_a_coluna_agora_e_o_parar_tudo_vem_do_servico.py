from __future__ import annotations

import asyncio
import json
import os
import pathlib
import shutil
import socket
import tempfile
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.mods.porta import Porta
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    _a07,
    _fonte,
    _instalar,
    ctx,
    lar,
)
from tests.unit.apelidos_de_mentira import ApelidosQueLembram

P1 = "aa:bb:cc:00:00:01"
P2 = "aa:bb:cc:00:00:02"
GESTO = "ler:acessorios.gesto"
VIVO = {"ligado": True, "nivel": 4, "perfil": "Ondas", "aparelhos": ["Motor <b>", "Outro"]}


@pytest.fixture
def curto() -> Iterator[pathlib.Path]:
    base = "/var/tmp" if os.access("/var/tmp", os.W_OK) else None
    pasta = pathlib.Path(tempfile.mkdtemp(prefix="hc", dir=base))
    try:
        yield pasta
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


class _Extensao:
    def __init__(self, caminho: pathlib.Path) -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(str(caminho))
        self.arquivo = self.sock.makefile("rb")
        self.proximo = 0
        self.eventos: list[dict[str, Any]] = []

    def pedir(self, metodo: str, params: dict[str, Any]) -> dict[str, Any]:
        self.proximo += 1
        linha = {"jsonrpc": "2.0", "id": self.proximo, "method": metodo, "params": params}
        self.sock.sendall(json.dumps(linha).encode() + b"\n")
        while True:
            resposta: dict[str, Any] = json.loads(self.arquivo.readline())
            if resposta.get("id") == self.proximo:
                return resposta
            self.eventos.append(resposta)

    def esperar_evento(self, segundos: float) -> dict[str, Any] | None:
        if self.eventos:
            return self.eventos.pop(0)
        self.sock.settimeout(segundos)
        try:
            linha = self.arquivo.readline()
        except (TimeoutError, OSError):
            return None
        finally:
            self.sock.settimeout(None)
        return json.loads(linha) if linha else None

    def fechar(self) -> None:
        self.arquivo.close()
        self.sock.close()


async def _porta(curto: pathlib.Path, bus: EventBus) -> Porta:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    porta = Porta(curto / "mods.sock", bus, escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                  apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha-a", "acessorios", os.getpid(), [GESTO])
    porta.registrar("ficha-b", "outra", os.getpid(), [GESTO])
    return porta


async def _entrar(curto: pathlib.Path, ficha: str, estado: dict[str, Any]) -> _Extensao:
    ext = _Extensao(curto / "mods.sock")
    await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": ficha})
    assinou = await asyncio.to_thread(
        ext.pedir, "eventos.assinar", {"topicos": ["acessorios.gesto"]})
    assert "result" in assinou, assinou
    ok = await asyncio.to_thread(ext.pedir, "acessorios.estado", estado)
    assert ok.get("result") == {"recebido": True}, ok
    return ext


def _servico(supervisor: Any) -> Any:
    return SimpleNamespace(daemon=SimpleNamespace(_mods_supervisor=supervisor),
                           _mod_do_pedido=IpcHandlersMixin._mod_do_pedido)


def _instalada(lugares: Any, **extra: Any) -> None:
    pasta = lugares.codigo / "acessorios"
    pasta.mkdir(parents=True)
    manifesto = {"id": "acessorios", "nome": "Acessórios", "versao": "0.1",
                 "api": ">=1,<3",
                 "licenca": "MIT", "tipos": ["tema"], "tema": {},
                 "permissoes": [GESTO], **extra}
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")


class _Ponte:
    def __init__(self, estado: dict[str, Any] | None = None, *, falha: bool = False,
                 recusa: str | None = "recusado") -> None:
        self.estado = estado
        self.falha = falha
        self.recusa = recusa
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, **params: Any) -> Any:
        self.chamadas.append((metodo, params))
        if self.falha:
            raise RuntimeError(f"o daemon não respondeu a {metodo}")
        if metodo == "mods.parar_tudo":
            return {"parado": True}
        return {"mod": params.get("mod"), **(self.estado or {})}

    def chamar_detalhado(self, metodo: str, **params: Any) -> tuple[bool, str | None]:
        self.chamadas.append((metodo, params))
        return (not self.falha, "recusado" if self.falha else None)

    def chamar_com_o_corpo(self, metodo: str, **params: Any) -> tuple[bool, str | None, Any]:
        self.chamadas.append((metodo, params))
        if self.falha:
            return False, self.recusa, None
        return True, None, {"parado": True}

    def escolher_arquivo(self, *_: Any, **__: Any) -> str | None:
        return None


@pytest.fixture
def janela(lar, ctx, tmp_path, monkeypatch):
    a07 = _a07()
    monkeypatch.setattr(a07, "_AGORA", a07._Agora())

    def abrir(ponte: _Ponte, **extra: Any) -> dict[str, Any]:
        _instalar(a07, ctx, _fonte(tmp_path, permissoes=(GESTO,), extra=extra))
        return a07.configurar_modificacao(ctx, {"v": "toque"}, ponte)

    return a07, abrir


class _Relogio:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


async def _porta_do_ao_vivo(pasta: pathlib.Path, relogio: _Relogio, jogo_escreve: set[str],
                 mais: tuple[str, ...] = ()) -> Porta:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    fonte = tv.FonteDeFora(
        tv.Teto(), do_jogo=lambda _uniq, canal, _vaga: 1.0 if canal in jogo_escreve else 0.0)
    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: canal in jogo_escreve,
                  uniq_do_posto=lambda: P1, relogio=relogio,
                  controles=lambda: [{"uniq": P1, "jogador": 1, "cor": "Cosmic Red"},
                                     {"uniq": P2, "jogador": 2, "cor": ""}],
                  arbitro=lambda: fonte, apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(),
                    ["escrever:luz", "escrever:gatilho", "publicar:acessorios.estado", *mais])
    return porta
