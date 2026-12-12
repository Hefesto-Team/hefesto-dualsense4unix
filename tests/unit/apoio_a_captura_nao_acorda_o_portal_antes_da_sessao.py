from __future__ import annotations

import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import tela_do_jogo as tj
from tests.unit.apoio_o_portal_da_tela_responde_ao_pedido_da_captura import (
    _SEM_DBUS,
    _SEM_INTERFACE,
    _ha_pipewiresrc,
)

_CONFIG = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-BUS Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:path={soquete}</listen>
  <auth>EXTERNAL</auth>
  <servicedir>{servicos}</servicedir>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
"""

_ATIVADOR = """#!/bin/sh
echo ativado >> "{contagem}"
exit 1
"""

_SERVICO = "[D-BUS Service]\nName={nome}\nExec=/bin/sh {ativador}\n"

_PASSO_S = 1.0 / tj.HZ_DA_TELA
_SYSTEMD = "org.freedesktop.systemd1"

_PRECISA_DO_PORTAL = pytest.mark.skipif(
    _SEM_DBUS or not _ha_pipewiresrc(),
    reason="sem dbus-daemon ou sem o pipewiresrc, a fonte nem chega a pedir")


class Barramento:
    def __init__(self, pasta: Path) -> None:
        servicos = pasta / "ativaveis"
        servicos.mkdir()
        self.contagem = pasta / "ativacoes"
        self.contagem_do_gerente = pasta / "ativacoes-do-gerente"
        for nome, contagem in ((tj._PORTAL, self.contagem),
                               (_SYSTEMD, self.contagem_do_gerente)):
            ativador = pasta / f"ativador-{nome}.sh"
            ativador.write_text(_ATIVADOR.format(contagem=contagem), encoding="utf-8")
            (servicos / f"{nome}.service").write_text(
                _SERVICO.format(nome=nome, ativador=ativador), encoding="utf-8")
        config = pasta / "barramento.conf"
        config.write_text(_CONFIG.format(soquete=pasta / "barramento", servicos=servicos),
                          encoding="utf-8")
        self._processo = subprocess.Popen(
            ["dbus-daemon", "--config-file", str(config), "--print-address", "--nofork",
             "--nopidfile"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        assert self._processo.stdout is not None
        self.endereco = self._processo.stdout.readline().strip()
        assert self.endereco, "o dbus-daemon particular não disse o endereço"

    def ativacoes(self) -> int:
        return _linhas(self.contagem)

    def ativacoes_do_gerente(self) -> int:
        return _linhas(self.contagem_do_gerente)

    def fechar(self) -> None:
        self._processo.terminate()
        self._processo.wait(timeout=5)


def _linhas(contagem: Path) -> int:
    if not contagem.exists():
        return 0
    return len(contagem.read_text(encoding="utf-8").splitlines())


class Atendente:
    def __init__(self, endereco: str, nome: str) -> None:
        from jeepney.bus_messages import message_bus
        from jeepney.io.blocking import open_dbus_connection

        self.pedidos: list[str] = []
        self._parar = threading.Event()
        self._conexao = open_dbus_connection(bus=endereco)
        self._conexao.send_and_get_reply(message_bus.RequestName(nome, 4), timeout=5)
        self._fio = threading.Thread(target=self._atender, name=f"atende-{nome}", daemon=True)
        self._fio.start()

    def _atender(self) -> None:
        from jeepney import HeaderFields, MessageType

        while not self._parar.is_set():
            try:
                mensagem = self._conexao.receive(timeout=0.2)
            except TimeoutError:
                continue
            except OSError:
                return
            if mensagem.header.message_type != MessageType.method_call:
                continue
            campos = mensagem.header.fields
            self.pedidos.append(
                f"{campos.get(HeaderFields.interface, '')}.{campos.get(HeaderFields.member, '')}")
            self.responder(mensagem)

    def responder(self, mensagem: Any) -> None:
        raise NotImplementedError

    def fechar(self) -> None:
        self._parar.set()
        self._fio.join(timeout=2)
        self._conexao.close()


class PortalDeTeste(Atendente):
    def __init__(self, endereco: str, *, respostas: dict[str, int | None] | None = None,
                 erro_em: frozenset[str] = frozenset(), sem_fluxo: bool = False) -> None:
        self.respostas = respostas or {}
        self.erro_em = erro_em
        self.sem_fluxo = sem_fluxo
        self.levados: list[tuple[str, dict[str, Any]]] = []
        super().__init__(endereco, tj._PORTAL)

    def responder(self, mensagem: Any) -> None:
        from jeepney import HeaderFields, new_error, new_method_return, new_signal
        from jeepney.wrappers import DBusAddress

        campos = mensagem.header.fields
        interface = campos.get(HeaderFields.interface, "")
        metodo = campos.get(HeaderFields.member, "")
        if interface != tj._SCREENCAST or metodo in self.erro_em or metodo not in (
                "CreateSession", "SelectSources", "Start"):
            self._conexao.send(new_error(mensagem, _SEM_INTERFACE, "s", (metodo,)))
            return
        opcoes = mensagem.body[-1]
        self.levados.append((metodo, dict(opcoes)))
        remetente = campos[HeaderFields.sender]
        caminho = tj._caminho_do_pedido(remetente, opcoes["handle_token"][1])
        self._conexao.send(new_method_return(mensagem, "o", (caminho,)))
        codigo = self.respostas.get(metodo, 0)
        if codigo is None:
            return
        resultados: dict[str, tuple[str, Any]] = {}
        if metodo == "CreateSession":
            token = opcoes["session_handle_token"][1]
            resultados["session_handle"] = ("o", f"{tj._CAMINHO_DO_PORTAL}/session/t/{token}")
        elif metodo == "Start" and not self.sem_fluxo:
            resultados["streams"] = ("a(ua{sv})", [(7, {})])
            resultados["restore_token"] = ("s", "ficha-nova")
        sinal = new_signal(DBusAddress(caminho, interface=tj._PEDIDO), "Response", "ua{sv}",
                           (codigo, resultados))
        sinal.header.fields[HeaderFields.destination] = remetente
        self._conexao.send(sinal)


class Cena:
    def __init__(self, fonte: tj.FonteDaTela) -> None:
        self.agora = [100.0]
        self.assinantes = [1]
        self.nascidas = [1]
        self.publicados: list[dict[str, Any]] = []
        self.captura = tj.Captura(fonte, tj.TelaDoJogo(relogio=lambda: self.agora[0]),
                                  publicar=self.publicados.append,
                                  assinantes=lambda: self.assinantes[0],
                                  nascidas=lambda: self.nascidas[0],
                                  relogio=lambda: self.agora[0])

    def fica(self, quantos: int) -> None:
        self.nascidas[0] += max(0, quantos - self.assinantes[0])
        self.assinantes[0] = quantos

    def correr(self, segundos: float) -> None:
        for _ in range(round(segundos / _PASSO_S)):
            self.captura.passo()
            self.agora[0] += _PASSO_S


@pytest.fixture
def barramento(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Barramento]:
    vivo = Barramento(tmp_path)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", vivo.endereco)
    try:
        yield vivo
    finally:
        vivo.fechar()


