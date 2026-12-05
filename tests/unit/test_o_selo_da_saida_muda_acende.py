"""O selo «Saída muda» acende — O-SELO-DA-SAIDA-MUDA-ACENDE-01 (05/12/2026).

O daemon publica, por controle, se a saída de som dele está muda no servidor de som;
o pacote da aba Jogar acende o `alto-selo` do cartão certo. O servidor de som é um
dublê: nada aqui chega ao `pactl` de verdade.

**MORDIDA:** arranque o `lido["saida_muda"] = ...` do `canal_do_microfone_loop`, ou
o `status["saida_muda"]` do `_merge_audio`, e o laço e a tela reprovam.
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import alto_falante_bt
from hefesto_dualsense4unix.integrations.alto_falante_bt import (
    nome_do_sink,
    saida_muda_do_controle,
)
from hefesto_dualsense4unix.interface.cartao_do_controle import TEXTO_SELO_SAIDA_MUDA

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "src/hefesto_dualsense4unix/interface") not in sys.path:
    sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

CABO = "aa:bb:cc:00:00:d8"
RADIO_1 = "02:fe:00:00:00:11"
RADIO_2 = "02:fe:00:00:00:12"

PLACA_SONY = (
    "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.analog-surround-40"
)


def _linha(indice: int, nome: str) -> str:
    return f"{indice}\t{nome}\tPipeWire\ts16le 2ch 48000Hz\tIDLE"


def _servidor(mudos: dict[str, bool]) -> Callable[[list[str]], str | None]:
    """Um servidor de som de mentira: os sinks de `mudos`, cada um com o seu mudo."""
    curtos = "\n".join(_linha(60 + i, nome) for i, nome in enumerate(mudos))

    def rodar(argv: list[str]) -> str | None:
        if argv[:4] == ["pactl", "list", "sinks", "short"]:
            return curtos
        if argv[:2] == ["pactl", "get-sink-mute"] and argv[2] in mudos:
            return f"Mute: {'yes' if mudos[argv[2]] else 'no'}\n"
        return None

    return rodar


def _sem_servidor(_argv: list[str]) -> str | None:
    return None


class TestODaemonLeASaidaDeCadaControle:
    def test_no_cabo_a_placa_muda_diz_verdadeiro(self) -> None:
        rodar = _servidor({PLACA_SONY: True})
        assert saida_muda_do_controle(CABO, (CABO,), runner=rodar) is True

    def test_no_cabo_a_placa_aberta_diz_falso(self) -> None:
        rodar = _servidor({PLACA_SONY: False})
        assert saida_muda_do_controle(CABO, (CABO,), runner=rodar) is False

    def test_sem_servidor_de_som_nao_sei_e_sem_erro(self) -> None:
        assert saida_muda_do_controle(CABO, (CABO,), runner=_sem_servidor) is None

    def test_sem_saida_do_controle_nao_sei(self) -> None:
        rodar = _servidor({"alsa_output.pci-0000_0a_00.1.hdmi-stereo": True})
        assert saida_muda_do_controle(RADIO_1, (RADIO_1,), runner=rodar) is None

    def test_dois_controles_no_radio_cada_um_tem_o_seu(self) -> None:
        mesa = (RADIO_1, RADIO_2)
        rodar = _servidor({nome_do_sink(RADIO_1): True, nome_do_sink(RADIO_2): False})
        assert saida_muda_do_controle(RADIO_1, mesa, runner=rodar) is True
        assert saida_muda_do_controle(RADIO_2, mesa, runner=rodar) is False


class _Daemon:
    def __init__(self) -> None:
        self.voltas = 0

    def _is_stopping(self) -> bool:
        return self.voltas >= 1

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)


def _uma_volta_do_laco(
    monkeypatch: pytest.MonkeyPatch, mesa: list[str], mudos: dict[str, bool | None]
) -> dict[str, dict[str, Any]]:
    from hefesto_dualsense4unix.daemon.subsystems import hotkey

    canal: dict[str, dict[str, Any]] = {}
    daemon = _Daemon()

    async def ler(_d: Any, _uniq: str) -> dict[str, Any]:
        return {"fonte": None, "canal_ativo": False, "canal_mudo": None,
                "volume_captura": None}

    async def esperar(_prazo: float, _d: Any = None) -> None:
        return None

    async def conferir(_d: Any, _uniqs: list[str]) -> list[str]:
        daemon.voltas += 1
        return []

    vistas: list[tuple[str, tuple[str, ...]]] = []

    def saida(uniq: str, na_mesa: tuple[str, ...] = ()) -> bool | None:
        vistas.append((uniq, na_mesa))
        return mudos.get(uniq)

    monkeypatch.setattr(hotkey, "_CANAL_POR_UNIQ", canal)
    monkeypatch.setattr(hotkey, "_uniqs_conectados", lambda _d: list(mesa))
    monkeypatch.setattr(hotkey, "_ler_o_canal_deste", ler)
    monkeypatch.setattr(hotkey, "_esperar_o_som_mudar", esperar)
    monkeypatch.setattr(hotkey, "_conferir_no_prazo", conferir)
    monkeypatch.setattr(alto_falante_bt, "saida_muda_do_controle", saida)
    asyncio.run(hotkey.canal_do_microfone_loop(daemon))  # type: ignore[arg-type]
    assert all(na_mesa == tuple(mesa) for _u, na_mesa in vistas), vistas
    return canal


class _Controle:
    def audio_status_for(self, _uniq: str) -> dict[str, Any]:
        return {"fone_plugado": False, "mic_externo": False, "mic_mudo": False}


def _entrada_do_daemon(uniq: str) -> dict[str, Any]:
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

    class _Handlers(IpcHandlersMixin):  # type: ignore[misc]
        def __init__(self) -> None:
            self.controller = _Controle()
            self.daemon = None

    entrada: dict[str, Any] = {"uniq": uniq, "player": 1, "connected": True,
                               "transport": "bt", "inputs": {}, "battery_pct": 64}
    _Handlers()._merge_audio(entrada, uniq)
    return entrada


class TestOLacoGuardaEOEstadoPublica:
    def test_cada_controle_guarda_a_sua_saida(self, monkeypatch: pytest.MonkeyPatch) -> None:
        canal = _uma_volta_do_laco(
            monkeypatch, [RADIO_1, RADIO_2], {RADIO_1: True, RADIO_2: False})
        assert canal[RADIO_1]["saida_muda"] is True
        assert canal[RADIO_2]["saida_muda"] is False

    def test_o_estado_publica_so_o_que_sabe(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _uma_volta_do_laco(monkeypatch, [RADIO_1, RADIO_2], {RADIO_1: True})
        assert _entrada_do_daemon(RADIO_1)["audio"]["saida_muda"] is True
        assert "saida_muda" not in _entrada_do_daemon(RADIO_2)["audio"]


def test_o_fato_do_daemon_acende_o_selo_do_cartao_certo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pacotes import Contexto
    from pacotes import a02_controles as a02

    _uma_volta_do_laco(monkeypatch, [RADIO_1, RADIO_2], {RADIO_1: True, RADIO_2: False})
    entradas = [_entrada_do_daemon(RADIO_1), _entrada_do_daemon(RADIO_2)]
    entradas[1]["player"] = 2
    mesa = [{"pref": f"p{i + 1}", "jogador": i + 1, "uniq": e["uniq"], "nome": "Régua",
             "via": "Bluetooth", "cor": "cosmic-red", "mascara": "DualSense"}
            for i, e in enumerate(entradas)]
    cards = a02.pacote(Contexto(state={"controllers": entradas}, mesa=mesa,
                                conectados=entradas))["cards"]
    assert cards[RADIO_1]["alto-selo"] == TEXTO_SELO_SAIDA_MUDA
    assert cards[RADIO_2]["alto-selo"] == a02.NADA_A_DIZER
