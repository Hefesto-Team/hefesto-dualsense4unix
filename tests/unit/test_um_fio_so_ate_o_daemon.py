"""Um fio só até o daemon — UM-FIO-SO-ATE-O-DAEMON-01.

Medido em 06/12/2026, antes da cura: com a aba viva, 20 conexões novas ao daemon por segundo (o
`state_full` abria e fechava um soquete por leitura e o `navegacao.foco` abria outro) e 10 laços
asyncio por segundo (um `asyncio.run` por foco), com o foco declarado a cada leitura mesmo com a
navegação travada. A cura: um canal que fica, o foco pelo mesmo canal, e no ritmo que importa: na
borda, a cada leitura com a Interna agindo, e a renovação a cada 0,4 s com a janela na frente.
"""
from __future__ import annotations

import contextlib
import itertools
import json
import os
import shutil
import socket
import tempfile
import threading
import time
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import mesa_viva

TRAVADA = {"navegacao": {"interna_ligada": False, "tipo": "interna", "interna": True}}
AGINDO = {"navegacao": {"interna_ligada": True, "tipo": "interna", "interna": True}}


class _Daemon:
    """O daemon de mentira: conta as conexões aceitas e os métodos, uma linha por pedido."""

    def __init__(self, *, fechar_depois_de: int | None = None) -> None:
        self.pasta = tempfile.mkdtemp(prefix="fio")
        self.caminho = os.path.join(self.pasta, "s")
        self.aceitas = 0
        self.metodos: list[str] = []
        self.params: list[dict[str, Any]] = []
        self.estado: dict[str, Any] = dict(TRAVADA)
        self._fechar_depois_de = fechar_depois_de
        self._srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._srv.bind(self.caminho)
        self._srv.listen(8)
        threading.Thread(target=self._aceitar, daemon=True).start()

    def _aceitar(self) -> None:
        while True:
            try:
                conn, _ = self._srv.accept()
            except OSError:
                return
            self.aceitas += 1
            threading.Thread(target=self._atender, args=(conn,), daemon=True).start()

    def _atender(self, conn: socket.socket) -> None:
        arq = conn.makefile("rb")
        respondidos = 0
        with contextlib.suppress(OSError):
            for linha in arq:
                pedido = json.loads(linha)
                self.metodos.append(pedido["method"])
                self.params.append(pedido.get("params"))
                resultado = self.estado if pedido["method"] == "daemon.state_full" else {
                    "toques": {}}
                conn.sendall((json.dumps({"jsonrpc": "2.0", "id": pedido["id"],
                                          "result": resultado}) + "\n").encode())
                respondidos += 1
                if self._fechar_depois_de and respondidos >= self._fechar_depois_de:
                    break
        conn.close()

    def desligar(self) -> None:
        self._srv.close()
        with contextlib.suppress(OSError):
            os.unlink(self.caminho)

    def limpar(self) -> None:
        self.desligar()
        shutil.rmtree(self.pasta, ignore_errors=True)


@pytest.fixture
def daemon(monkeypatch: pytest.MonkeyPatch) -> Any:
    d = _Daemon()
    monkeypatch.setattr(mesa_viva, "socket_do_daemon", lambda: d.caminho)
    yield d
    d.limpar()


def _hv() -> Any:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    return hv


def test_dez_leituras_uma_conexao(daemon: _Daemon) -> None:
    hv = _hv()
    leitor = hv.LeitorDoEstado()
    leitor.definir_ativa(True)
    for _ in range(10):
        leitor._uma_leitura()
    leitor._canal.fechar()
    assert leitor.ultimo()[1] is None, leitor.ultimo()[1]
    assert daemon.aceitas == 1, f"dez leituras abriram {daemon.aceitas} conexões"
    assert daemon.metodos.count("daemon.state_full") == 10
    assert "navegacao.foco" in daemon.metodos, "o foco não foi pelo canal"


def test_o_pedido_da_aba_vai_no_fio(daemon: _Daemon) -> None:
    """O-ESTADO-QUE-A-ABA-PEDE-01 do lado do fio: o pedido da aba chega ao serviço no `params`."""
    hv = _hv()
    leitor = hv.LeitorDoEstado()
    pedido = {"entradas": False, "saude": True, "contadores": False}
    leitor.definir_pedido(pedido)
    leitor._uma_leitura()
    leitor._canal.fechar()
    estados = [p for m, p in zip(daemon.metodos, daemon.params, strict=True)
               if m == "daemon.state_full"]
    assert estados == [pedido], f"o serviço recebeu {estados}"


def test_o_daemon_que_reinicia_reconecta_uma_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    d = _Daemon(fechar_depois_de=1)
    monkeypatch.setattr(mesa_viva, "socket_do_daemon", lambda: d.caminho)
    canal = mesa_viva.CanalDoEstado(timeout=1.0)
    try:
        assert canal.pedir("daemon.state_full") == TRAVADA
        assert canal.pedir("daemon.state_full") == TRAVADA, "a conexão caída não reconectou"
        assert d.aceitas == 2
        d.desligar()
        with pytest.raises(mesa_viva.DaemonMudo):
            canal.pedir("daemon.state_full")
        with pytest.raises(mesa_viva.DaemonMudo):
            mesa_viva.estado_do_daemon(timeout=0.5)
    finally:
        canal.fechar()
        d.limpar()


def _contar_o_foco(estado: dict[str, Any], ativa: bool) -> list[float]:
    hv = _hv()
    agora = [0.0]
    mandados: list[float] = []
    leitor = hv.LeitorDoEstado(lambda: estado, relogio=lambda: agora[0],
                               declarar_foco=lambda _a: mandados.append(agora[0]) or {})
    leitor.definir_ativa(ativa)
    for k in range(10):
        agora[0] = k / 10
        leitor._uma_leitura()
    return mandados


def test_o_foco_vai_no_ritmo_que_importa() -> None:
    assert len(_contar_o_foco(AGINDO, True)) == 10, "a Interna agindo perdeu os toques"
    travada = _contar_o_foco(TRAVADA, True)
    assert 2 <= len(travada) <= 3, f"travada, {len(travada)} focos em 1 s"
    intervalos = [b - a for a, b in zip(travada, [*travada[1:], 1.0], strict=True)]
    assert max(intervalos) <= 0.5 + 1e-9, f"o foco venceria o prazo: {intervalos}"
    assert len(_contar_o_foco(AGINDO, False)) == 1, "sem foco vai só a borda"


def test_a_aba_lenta_renova_o_foco_entre_as_leituras() -> None:
    """A aba sem o aparelho vivo lê a cada 1 s; o foco travado renova sem esperar a leitura."""
    hv = _hv()
    mandados: list[float] = []
    leituras: list[float] = []

    def ler() -> dict[str, Any]:
        leituras.append(time.monotonic())
        return TRAVADA

    leitor = hv.LeitorDoEstado(ler, intervalo=1.0,
                               declarar_foco=lambda _a: mandados.append(time.monotonic()) or {})
    leitor.definir_ativa(True)
    leitor._pulso.clear()
    leitor.comecar()
    time.sleep(1.5)
    leitor.parar()
    assert len(leituras) == 2, f"{len(leituras)} leituras em 1,5 s com a cadência de 1 s"
    intervalos = [b - a for a, b in itertools.pairwise(mandados)]
    assert len(mandados) >= 3 and max(intervalos) < 0.5, (
        f"o foco travado não se renovou entre as leituras: {intervalos}")


def test_o_foco_nao_cria_laco_asyncio(
    daemon: _Daemon, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    hv = _hv()
    monkeypatch.setattr(asyncio, "run", lambda *_a, **_k: pytest.fail("o foco criou um laço"))
    daemon.estado = AGINDO
    leitor = hv.LeitorDoEstado()
    leitor.definir_ativa(True)
    for _ in range(10):
        leitor._uma_leitura()
    leitor._canal.fechar()
    assert daemon.metodos.count("navegacao.foco") == 10
    assert daemon.aceitas == 1
