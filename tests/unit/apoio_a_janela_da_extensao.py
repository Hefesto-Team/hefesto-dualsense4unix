from __future__ import annotations
import copy
import functools
import json
import pathlib
import socket
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import pytest
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from tests.unit.test_aba07_lancadores import _a07, _fonte, _instalar
import asyncio
import os
import tempfile
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.mods.porta import (
    Porta,
)
from tests.unit.apelidos_de_mentira import ApelidosQueLembram


ESTADO = "publicar:acessorios.estado"


_o_pacote: Callable[[], Any] = _a07


APARELHOS = [
    {"id": f"ap-{n}", "nome": f"Aparelho {n}", "estado": "ligado", "ligado": n != 4,
     "bateria": 20 * n, "forca": n / 10}
    for n in range(1, 5)
]


VIVO = {"ligado": True, "nivel": 3, "perfil": "Ondas", "aparelhos": APARELHOS, "serie": 1}


ACOES_DOS_APARELHOS = [{"id": "ligar", "rotulo": "Ligar", "icone": "ligar"},
                       {"id": "testar", "rotulo": "Testar", "icone": "testar"}]


TOQUES = {"id": "toques", "rotulo": "Toque de cada botão", "tipo": "por_botao",
          "grupo": "Toques", "botoes": ["cross", "circle"],
          "formas": {"Pulso": [[1.0, 0.2], [0.0, 0.2]], "Sem toque": []}}


LIVRE = {"id": "ao-vivo", "rotulo": "Ao vivo", "tipo": "livre"}


def _manifesto_e4(**extra: Any) -> dict[str, Any]:
    return {"id": "toque", "nome": "Toque", "versao": "0.1", "api": ">=1,<3",
            "licenca": "MIT", "tipos": ["tema"], "tema": {},
            "permissoes": [ESTADO], **extra}


def _pecas(grupo: str | None = "Aparelhos") -> dict[str, Any]:
    geridos: dict[str, Any] = {"acoes": copy.deepcopy(ACOES_DOS_APARELHOS)}
    extra: dict[str, Any] = {"acoes": [{"id": "parear", "rotulo": "Parear",
                                        "grupo": "Aparelhos", "icone": "procurar"}],
                             "opcoes": copy.deepcopy([TOQUES, LIVRE])}
    if grupo:
        geridos["grupo"] = grupo
    else:
        extra["agora"] = ["nivel", "aparelhos"]
    extra["aparelhos_acoes"] = geridos
    return extra


def _servico(supervisor: Any) -> Any:
    servico: Any = SimpleNamespace(daemon=SimpleNamespace(_mods_supervisor=supervisor),
                              _mod_do_pedido=IpcHandlersMixin._mod_do_pedido)
    servico._manifesto_da_janela = functools.partial(IpcHandlersMixin._manifesto_da_janela,
                                                     servico)
    return servico


class _PonteE4:
    def __init__(self, estado: dict[str, Any] | None = None, *, rodando: bool = True) -> None:
        self.estado = dict(estado or {})
        self.rodando = rodando
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, **params: Any) -> Any:
        if metodo == "mods.agora":
            return {"mod": params.get("mod"), **self.estado}
        self.chamadas.append((metodo, params))
        return None

    def chamar_com_o_corpo(self, metodo: str, **params: Any) -> tuple[bool, str | None, Any]:
        self.chamadas.append((metodo, params))
        chave = "enviada" if metodo == "mods.acao" else "enviado"
        return True, None, {chave: self.rodando}

    def escolher_arquivo(self, *_: Any, **__: Any) -> str | None:
        return None


@pytest.fixture
def janela(lar: Any, ctx: Any, tmp_path: pathlib.Path,
           monkeypatch: pytest.MonkeyPatch) -> Any:
    a07 = _o_pacote()
    monkeypatch.setattr(a07, "_AGORA", a07._Agora())
    monkeypatch.setattr(a07, "_VIVA", a07._Viva())
    monkeypatch.setattr(a07, "_OPCOES_VIVAS", a07._OpcoesVivas())

    def instalar(mod_id: str = "toque", **extra: Any) -> None:
        _instalar(ctx, _fonte(tmp_path, mod_id, nome=mod_id.title(),
                                   permissoes=(ESTADO,), extra=extra))

    def abrir(ponte: _PonteE4, mod_id: str = "toque") -> dict[str, Any]:
        return dict(a07.configurar_modificacao(ctx, {"v": mod_id}, ponte))

    return a07, instalar, abrir


class _Cliente:
    def __init__(self, caminho: Path) -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(str(caminho))
        self.arquivo = self.sock.makefile("rb")
        self.proximo = 0

    def pedir(self, metodo: str, params: dict[str, Any]) -> dict[str, Any]:
        self.proximo += 1
        linha = {"jsonrpc": "2.0", "id": self.proximo, "method": metodo, "params": params}
        self.sock.sendall(json.dumps(linha).encode() + b"\n")
        while True:
            resposta: dict[str, Any] = json.loads(self.arquivo.readline())
            if resposta.get("id") == self.proximo:
                return resposta

    def evento(self) -> dict[str, Any]:
        recebido: dict[str, Any] = json.loads(self.arquivo.readline())
        return recebido

    def fechar(self) -> None:
        self.arquivo.close()
        self.sock.close()


P = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(0x81, 0x85))
EXT = tv.PREFIXO_DA_EXTENSAO + "imersao"


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def _pela_porta(fonte: tv.FonteDeFora, roteiro: Callable[..., Any],
                permissoes: list[str]) -> Any:
    async def corrida() -> Any:
        with tempfile.TemporaryDirectory(prefix="pc") as pasta:
            caminho = Path(pasta) / "mods.sock"

            async def escritor(_m: str, _p: dict[str, Any]) -> Any:
                return {"status": "ok"}

            porta = Porta(caminho, EventBus(), escritor=escritor,
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P[0],
                          arbitro=lambda: fonte, apelidos=ApelidosQueLembram())
            await porta.iniciar()
            porta.registrar("ficha", "imersao", os.getpid(), permissoes)
            cliente = _Cliente(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})

                async def pedir(metodo: str, params: dict[str, Any]) -> dict[str, Any]:
                    return await asyncio.to_thread(cliente.pedir, metodo, params)

                return await roteiro(pedir)
            finally:
                cliente.fechar()
                await porta.parar()

    return asyncio.run(corrida())


