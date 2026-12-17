from __future__ import annotations

import signal
from dataclasses import dataclass
from typing import Any

import pytest

from hefesto_dualsense4unix.cli import cmd_mic

UNIQ_A = "e8:47:3a:00:00:11"
UNIQ_B = "e8:47:3a:00:00:22"


@dataclass
class _No:
    caminho: str
    uniq: str


@dataclass
class _Diag:
    controles: list[_No]
    libopus: str | None = "libopus.so.0"
    pactl: bool = True
    pipe_source: bool = True
    broker: bool = True
    pronto_: bool = True

    @property
    def pronto(self) -> bool:
        return self.pronto_

    @property
    def impedimentos(self) -> list[str]:
        return [] if self.pronto_ else ["libopus ausente"]


class _GerenciadorFalso:
    def __init__(self) -> None:
        self.alvos: list[list[str]] = []
        self.parou = False

    def reconciliar(self, nos: list[Any] | None = None) -> None:
        self.alvos.append([getattr(n, "uniq", "") for n in (nos or [])])

    @property
    def pontes(self) -> dict[str, Any]:
        return {}

    def dormir(self, _s: float) -> bool:
        return True

    def parar(self) -> None:
        self.parou = True


@pytest.fixture
def sinais_intactos():
    antes = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    yield
    for sig, handler in antes.items():
        signal.signal(sig, handler)


def _montar(monkeypatch, *, controles: list[_No], daemon: tuple[frozenset[str], str]):
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as ponte

    gerenciador = _GerenciadorFalso()
    monkeypatch.setattr(ponte, "diagnosticar", lambda: _Diag(controles=controles))
    monkeypatch.setattr(ponte, "GerenciadorMicBluetooth", lambda: gerenciador)
    monkeypatch.setattr(ponte, "nos_dualsense_bluetooth", lambda: list(controles))
    monkeypatch.setattr(cmd_mic, "_pontes_ja_de_pe", lambda: daemon)
    return gerenciador


def test_a_regua_sabe_dizer_quem_ja_tem_ponte():
    uniqs, situacao = cmd_mic._ler_bloco_bt_mic(
        {"bt_mic": {"enabled": True, "running": True, "uniqs": [UNIQ_A]}}
    )
    assert situacao == cmd_mic._DAEMON_RESPONDE
    assert uniqs == frozenset({"e8473a000011"}), "o uniq chega normalizado"


def test_a_regua_sabe_dizer_ninguem():
    uniqs, situacao = cmd_mic._ler_bloco_bt_mic(
        {"bt_mic": {"enabled": False, "running": False}}
    )
    assert (uniqs, situacao) == (frozenset(), cmd_mic._DAEMON_RESPONDE)


def test_a_regua_sabe_dizer_nao_sei():
    assert cmd_mic._ler_bloco_bt_mic({"bt_mic": {"running": True}})[1] == (
        cmd_mic._DAEMON_VELHO
    )
    assert cmd_mic._ler_bloco_bt_mic({})[1] == cmd_mic._DAEMON_VELHO


def test_a_reparticao_separa_livre_de_tomado():
    livres, tomados = _livres_de([_No("/dev/hidraw3", UNIQ_A), _No("/dev/hidraw4", UNIQ_B)])
    assert [n.uniq for n in livres] == [UNIQ_B]
    assert [n.uniq for n in tomados] == [UNIQ_A]


def _livres_de(nos: list[_No]):
    return cmd_mic._livres(nos, frozenset({"e8473a000011"}))


def test_recusa_quando_o_daemon_nao_diz_de_quem_sao_as_pontes(monkeypatch, capsys):
    gerenciador = _montar(
        monkeypatch,
        controles=[_No("/dev/hidraw3", UNIQ_A)],
        daemon=(frozenset(), cmd_mic._DAEMON_VELHO),
    )
    rc = cmd_mic._mic_bt(status_apenas=False)
    saida = capsys.readouterr().out
    assert rc == 1, "não sei quem segura o nó -> não subo"
    assert gerenciador.alvos == [], "nenhuma ponte foi tentada"
    assert "0x32" in saida and "daemon restart" in saida, "o quê, por quê e o que fazer"


def test_recusa_quando_todo_controle_ja_tem_ponte_do_daemon(monkeypatch, capsys):
    gerenciador = _montar(
        monkeypatch,
        controles=[_No("/dev/hidraw3", UNIQ_A)],
        daemon=(frozenset({"e8473a000011"}), cmd_mic._DAEMON_RESPONDE),
    )
    rc = cmd_mic._mic_bt(status_apenas=False)
    saida = capsys.readouterr().out
    assert rc == 0, "não é erro da usuária: está tudo ligado, só não por nós"
    assert gerenciador.alvos == []
    corrida = " ".join(saida.split())
    assert "botão do próprio controle" in corrida, "diz o gesto que cala"
    assert "quem subiu é quem derruba" in corrida


def test_sobe_so_no_controle_que_o_daemon_nao_segura(
    monkeypatch, capsys, sinais_intactos
):
    gerenciador = _montar(
        monkeypatch,
        controles=[_No("/dev/hidraw3", UNIQ_A), _No("/dev/hidraw4", UNIQ_B)],
        daemon=(frozenset({"e8473a000011"}), cmd_mic._DAEMON_RESPONDE),
    )
    rc = cmd_mic._mic_bt(status_apenas=False)
    saida = capsys.readouterr().out
    assert rc == 0
    assert gerenciador.alvos == [[UNIQ_B]], "o A é do daemon; só o B é nosso"
    assert UNIQ_A in saida and "pulo" in saida, "a tela diz quem ficou de fora"
    assert gerenciador.parou, "o `finally` desliga o que subimos"


def test_sem_daemon_o_caminho_a_mao_continua_livre(
    monkeypatch, capsys, sinais_intactos
):
    gerenciador = _montar(
        monkeypatch,
        controles=[_No("/dev/hidraw3", UNIQ_A), _No("/dev/hidraw4", UNIQ_B)],
        daemon=(frozenset(), cmd_mic._SEM_DAEMON),
    )
    rc = cmd_mic._mic_bt(status_apenas=False)
    assert rc == 0
    assert gerenciador.alvos == [[UNIQ_A, UNIQ_B]], "os dois, como sempre foi"
    assert "pontes do daemon ... nenhuma" in capsys.readouterr().out


def test_bt_status_mostra_quem_ja_segura_e_nao_mexe_em_nada(monkeypatch, capsys):
    gerenciador = _montar(
        monkeypatch,
        controles=[_No("/dev/hidraw3", UNIQ_A)],
        daemon=(frozenset({"e8473a000011"}), cmd_mic._DAEMON_RESPONDE),
    )
    rc = cmd_mic._mic_bt(status_apenas=True)
    assert rc == 0
    assert gerenciador.alvos == [], "`bt-status` diagnostica, nunca sobe"
    assert "e8473a000011" in capsys.readouterr().out
