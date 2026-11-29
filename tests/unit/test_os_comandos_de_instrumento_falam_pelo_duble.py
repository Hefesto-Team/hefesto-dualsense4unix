"""Os comandos `lightbar-reset`, `player-leds` e `native` falam com o daemon pelo dublê.

Em 19/11/2026 o piso de cobertura de 70% passava com `cli/cmd_lightbar_reset.py` em 0% e
`cli/cmd_native.py` em 32%: nenhum teste exercia o que os comandos dizem a quem os roda. Aqui o
`IpcClient.connect` é trocado por um cliente de mentira (nunca o socket de verdade) e cada comando
é rodado pela linha de comando do produto, com a mesa de controles no cabo, no rádio e nos dois, de
P1 a P4: as chaves são `aa:bb:cc:00:00:0N` e o corpo da resposta é o que o handler devolve.
"""

from __future__ import annotations

import json
import subprocess
import sys
import types
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
import typer
from typer.testing import CliRunner

from hefesto_dualsense4unix.app import ipc_bridge
from hefesto_dualsense4unix.cli import cmd_tray, ipc_client
from hefesto_dualsense4unix.cli.app import app

CABO, RADIO = "cabo", "rádio"
MESAS = {
    "p1-cabo": {"aa:bb:cc:00:00:01": CABO},
    "p2-radio": {"aa:bb:cc:00:00:02": RADIO},
    "p1-cabo-p3-radio": {"aa:bb:cc:00:00:01": CABO, "aa:bb:cc:00:00:03": RADIO},
    "quatro-misturados": {
        "aa:bb:cc:00:00:01": RADIO,
        "aa:bb:cc:00:00:02": CABO,
        "aa:bb:cc:00:00:03": RADIO,
        "aa:bb:cc:00:00:04": CABO,
    },
}


class _Daemon:
    """O daemon de mentira: guarda cada chamada e responde pelo que o teste combinou."""

    def __init__(
        self, respostas: dict[str, Any] | None = None, erro: BaseException | None = None
    ) -> None:
        self.respostas = respostas or {}
        self.erro = erro
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    @asynccontextmanager
    async def connect(self, *_a: Any, **_k: Any) -> AsyncIterator[_Daemon]:
        if isinstance(self.erro, (FileNotFoundError, ConnectionError, OSError)):
            raise self.erro
        yield self

    async def call(self, metodo: str, params: dict[str, Any] | None = None, **_k: Any) -> Any:
        self.chamadas.append((metodo, dict(params or {})))
        if isinstance(self.erro, ipc_client.IpcError):
            raise self.erro
        return self.respostas.get(metodo, {})


@pytest.fixture
def daemon(monkeypatch: pytest.MonkeyPatch) -> Any:
    def _preparar(
        respostas: dict[str, Any] | None = None, erro: BaseException | None = None
    ) -> _Daemon:
        falso = _Daemon(respostas, erro)
        monkeypatch.setattr(ipc_client.IpcClient, "connect", falso.connect)
        return falso

    return _preparar


def _roda(*argumentos: str) -> Any:
    return CliRunner().invoke(app, list(argumentos), catch_exceptions=False)


@pytest.mark.parametrize("mesa", MESAS)
def test_o_reset_da_barra_conta_cada_controle_do_cabo_e_do_radio(daemon: Any, mesa: str) -> None:
    enviados = {chave: transporte == CABO for chave, transporte in MESAS[mesa].items()}
    falso = daemon({"lightbar.reset": {"enviados": enviados}})
    feito = _roda("lightbar-reset")
    assert falso.chamadas == [("lightbar.reset", {})]
    for chave, ok in enviados.items():
        assert f"{chave}: {'enviado' if ok else 'falhou'}" in feito.output
    assert ("Olhe a barra de luz agora" in feito.output) == any(enviados.values())
    assert feito.exit_code == 0


def test_o_reset_da_barra_num_controle_so_leva_o_uniq(daemon: Any) -> None:
    falso = daemon({"lightbar.reset": {"enviados": {"aa:bb:cc:00:00:03": True}}})
    feito = _roda("lightbar-reset", "--uniq", "aa:bb:cc:00:00:03")
    assert falso.chamadas == [("lightbar.reset", {"uniq": "aa:bb:cc:00:00:03"})]
    assert feito.exit_code == 0


@pytest.mark.parametrize("corpo", [{"enviados": {}}, {"enviados": "x"}, ["nada"]])
def test_o_reset_sem_controle_aberto_sai_com_um(daemon: Any, corpo: Any) -> None:
    daemon({"lightbar.reset": corpo})
    feito = _roda("lightbar-reset")
    assert feito.exit_code == 1
    assert "Nenhum controle com handle aberto" in feito.output


def test_o_reset_so_com_falhas_nao_manda_olhar_a_barra(daemon: Any) -> None:
    daemon({"lightbar.reset": {"enviados": {"aa:bb:cc:00:00:01": False}}})
    feito = _roda("lightbar-reset")
    assert feito.exit_code == 0
    assert "falhou" in feito.output and "Olhe a barra" not in feito.output


def test_o_reset_recusado_pelo_daemon_sai_com_dois(daemon: Any) -> None:
    daemon(erro=ipc_client.IpcError(-32003, "sem handle"))
    feito = _roda("lightbar-reset")
    assert feito.exit_code == 2 and "daemon recusou" in feito.output


def test_o_reset_com_o_daemon_fora_sai_com_tres(daemon: Any) -> None:
    daemon(erro=FileNotFoundError("sem socket"))
    feito = _roda("lightbar-reset")
    assert feito.exit_code == 3
    assert "daemon offline" in feito.output and "handle aberto" in feito.output


@pytest.mark.parametrize(("gesto", "suprimir"), [("off", True), ("OFF ", True), ("on", False)])
def test_o_led_de_jogador_manda_o_que_o_gesto_pediu(
    daemon: Any, gesto: str, suprimir: bool
) -> None:
    falso = daemon()
    feito = _roda("player-leds", gesto)
    assert falso.chamadas == [("debug.player_leds", {"suprimir": suprimir})]
    assert feito.exit_code == 0
    assert ("SUPRIMIDO" in feito.output) == suprimir
    assert ("devolvido" in feito.output) == (not suprimir)


def test_o_led_de_jogador_recusa_o_que_nao_e_on_nem_off(daemon: Any) -> None:
    falso = daemon()
    feito = _roda("player-leds", "talvez")
    assert feito.exit_code == 2 and falso.chamadas == []


def test_o_led_de_jogador_recusado_ou_fora_do_ar(daemon: Any) -> None:
    daemon(erro=ipc_client.IpcError(-32603, "falhou"))
    assert _roda("player-leds", "off").exit_code == 2
    daemon(erro=ConnectionRefusedError("recusada"))
    assert _roda("player-leds", "on").exit_code == 3


def test_o_nativo_liga_e_desliga_pelo_ipc_com_a_origem_manual(daemon: Any) -> None:
    falso = daemon({"native.mode.set": {"native_mode": True}})
    ligou = _roda("native", "on")
    assert ligou.exit_code == 0 and "LIGADO" in ligou.output
    falso.respostas["native.mode.set"] = {"native_mode": False}
    desligou = _roda("native", "off")
    assert desligou.exit_code == 0 and "DESLIGADO" in desligou.output
    assert falso.chamadas == [
        ("native.mode.set", {"enabled": True, "origin": "manual"}),
        ("native.mode.set", {"enabled": False, "origin": "manual"}),
    ]


def test_o_nativo_que_o_daemon_nao_ligou_sai_com_um(daemon: Any) -> None:
    daemon({"native.mode.set": {"native_mode": False}})
    feito = _roda("native", "on")
    assert feito.exit_code == 1 and "sem ligar" in feito.output


@pytest.mark.parametrize("mesa", MESAS)
def test_o_estado_do_nativo_vale_para_toda_mesa(daemon: Any, mesa: str) -> None:
    controles = [{"uniq": chave, "transport": t} for chave, t in MESAS[mesa].items()]
    for ligado in (True, False):
        daemon({"daemon.state_full": {"native_mode": ligado, "controllers": controles}})
        simples = _roda("native", "status")
        assert ("Modo Nativo: ligado" in simples.output) == ligado
        assert json.loads(_roda("native", "status", "--json").output) == {"native_mode": ligado}


def test_o_estado_do_nativo_com_corpo_que_nao_e_dicionario_diz_desligado(daemon: Any) -> None:
    daemon({"daemon.state_full": ["x"]})
    assert "desligado" in _roda("native", "status").output


@pytest.mark.parametrize(
    ("erro", "saida", "frase"),
    [
        (ipc_client.IpcError(-32003, "recusado"), 2, "daemon recusou"),
        (FileNotFoundError("sem socket"), 3, "daemon offline"),
        (ConnectionResetError("caiu"), 3, "daemon offline"),
    ],
)
def test_o_nativo_diz_o_que_aconteceu_quando_o_daemon_falha(
    daemon: Any, erro: BaseException, saida: int, frase: str
) -> None:
    daemon(erro=erro)
    feito = _roda("native", "status")
    assert feito.exit_code == saida and frase in feito.output


def test_o_nativo_com_o_prazo_vencido_diz_a_frase_do_prazo(
    daemon: Any,
) -> None:
    from hefesto_dualsense4unix.app.ipc_bridge import FRASE_DO_PRAZO_VENCIDO

    erro = ipc_client.IpcError(-32000, "prazo")
    erro.__cause__ = TimeoutError("vencido")
    daemon(erro=erro)
    feito = _roda("native", "off")
    assert feito.exit_code == 2
    assert FRASE_DO_PRAZO_VENCIDO.split(";")[0] in " ".join(feito.output.split())


def test_a_chamada_da_bandeja_devolve_o_corpo_ou_nada(daemon: Any) -> None:
    falso = daemon({"profile.list": {"profiles": [{"name": "freestyle"}]}})
    assert cmd_tray._listar_perfis() == [{"name": "freestyle"}]
    assert falso.chamadas == [("profile.list", {})]
    for corpo in ({"profiles": "x"}, ["x"]):
        daemon({"profile.list": corpo})
        assert cmd_tray._listar_perfis() == []
    for erro in (ipc_client.IpcError(-32000, "x"), FileNotFoundError("sem socket")):
        daemon(erro=erro)
        assert cmd_tray._chamar("daemon.state_full") is None
        assert cmd_tray._estado() is None


def test_o_estado_da_bandeja_so_vale_dicionario(daemon: Any) -> None:
    daemon({"daemon.state_full": {"native_mode": False}})
    assert cmd_tray._estado() == {"native_mode": False}
    daemon({"daemon.state_full": "texto"})
    assert cmd_tray._estado() is None


@pytest.mark.parametrize("mesa", MESAS)
def test_reconectar_manda_os_dois_passos_para_toda_mesa(daemon: Any, mesa: str) -> None:
    falso = daemon({"coop.sync": {"ok": True}, "identity.renumber": {"ok": True}})
    assert cmd_tray._reconectar_os_controles() is True
    assert [m for m, _ in falso.chamadas] == ["coop.sync", "identity.renumber"]
    daemon(erro=FileNotFoundError("sem socket"))
    assert cmd_tray._reconectar_os_controles() is False


def test_o_interruptor_de_modo_segue_o_plano_e_conta_a_falha(
    daemon: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    servico: list[str] = []
    monkeypatch.setattr(cmd_tray, "_servico", servico.append)
    falso = daemon()
    assert cmd_tray._definir_o_modo(True) is True
    assert servico == ["start"] and falso.chamadas
    servico.clear()
    assert cmd_tray._definir_o_modo(False) is True and servico == []
    daemon(erro=FileNotFoundError("sem socket"))
    assert cmd_tray._definir_o_modo(False) is False
    monkeypatch.setattr(
        "hefesto_dualsense4unix.app.actions.jogar.painel.plano_do_modo", lambda *_a, **_k: None
    )
    assert cmd_tray._definir_o_modo(True) is False


def _desfecho(estado: str) -> Any:
    return ipc_bridge.Desfecho(estado, None, "")


def test_a_troca_de_perfil_so_sai_do_ipc_com_o_servico_parado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lancados: list[list[str]] = []
    monkeypatch.setattr(subprocess, "Popen", lambda argv, **_k: lancados.append(argv))
    for estado, esperado, lancou in (
        (ipc_bridge.ATENDEU, True, 0),
        (ipc_bridge.RECUSOU, False, 0),
        (ipc_bridge.MUDO, False, 0),
        (ipc_bridge.PARADO, True, 1),
    ):
        lancados.clear()
        monkeypatch.setattr(
            ipc_bridge, "pedir_ao_servico", lambda *_a, e=estado, **_k: _desfecho(e)
        )
        assert cmd_tray._trocar_de_perfil("fps") is esperado
        assert len(lancados) == lancou
    assert lancados[0][-3:] == ["profile", "activate", "fps"]

    def _sem_python(*_a: Any, **_k: Any) -> None:
        raise FileNotFoundError("sem python")

    monkeypatch.setattr(subprocess, "Popen", _sem_python)
    assert cmd_tray._trocar_de_perfil("fps") is False


class _Bandeja:
    sobe = True
    parou = False

    def __init__(self, **_k: Any) -> None:
        pass

    def start(self) -> bool:
        return self.sobe

    def stop(self) -> None:
        type(self).parou = True


@pytest.fixture
def bandeja(monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.app import tray

    gtk = types.SimpleNamespace(main_quit=lambda: None, main=lambda: None)
    repositorio = types.ModuleType("gi.repository")
    repositorio.Gtk = gtk  # type: ignore[attr-defined]
    gi = types.ModuleType("gi")
    gi.require_version = lambda *_a: None  # type: ignore[attr-defined]
    gi.repository = repositorio  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "gi", gi)
    monkeypatch.setitem(sys.modules, "gi.repository", repositorio)
    monkeypatch.setattr(tray, "AppTray", _Bandeja)
    monkeypatch.setattr(tray, "probe_gi_availability", lambda: (True, ""))
    monkeypatch.setattr(cmd_tray, "bandeja_desligada_pela_escolha", lambda: False)
    soltas: list[bool] = []
    monkeypatch.setattr(cmd_tray, "soltar_a_vez", lambda: soltas.append(True))
    monkeypatch.setattr(cmd_tray, "tomar_a_vez", lambda: True)
    _Bandeja.sobe, _Bandeja.parou = True, False
    return types.SimpleNamespace(gtk=gtk, soltas=soltas)


def test_a_bandeja_que_ja_tem_dono_sai_com_zero(
    bandeja: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cmd_tray, "tomar_a_vez", lambda: False)
    with pytest.raises(typer.Exit) as saiu:
        cmd_tray.tray_cmd()
    assert saiu.value.exit_code == 0 and not _Bandeja.parou


def test_a_bandeja_que_nao_sobe_solta_a_vez_e_sai_com_tres(bandeja: Any) -> None:
    _Bandeja.sobe = False
    with pytest.raises(typer.Exit) as saiu:
        cmd_tray.tray_cmd()
    assert saiu.value.exit_code == 3 and bandeja.soltas == [True]


def test_a_bandeja_que_sobe_para_e_solta_a_vez_ao_sair_ate_no_ctrl_c(bandeja: Any) -> None:
    cmd_tray.tray_cmd()
    assert _Bandeja.parou and bandeja.soltas == [True]
    _Bandeja.parou = False
    bandeja.soltas.clear()

    def _ctrl_c() -> None:
        raise KeyboardInterrupt

    bandeja.gtk.main = _ctrl_c
    cmd_tray.tray_cmd()
    assert _Bandeja.parou and bandeja.soltas == [True]


def test_a_bandeja_sem_hospedeiro_diz_e_o_processo_fica(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cmd_tray._sem_hospedeiro()
    assert "StatusNotifierWatcher" in capsys.readouterr().out
