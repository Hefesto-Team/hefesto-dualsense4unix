"""O `HEFESTO_DUALSENSE4UNIX_FAKE` em zero é desligado em todo leitor da chave.

O `_start_touchpad_reader` testava «tem valor» e os outros leitores `== "1"`: com a chave em `0`
no ambiente do serviço o backend, o soquete e o hub eram os reais, mas o leitor do touchpad
voltava cedo e o cursor pelo touchpad nunca andava. Todo leitor passa por `fake_mode_enabled()`,
o dono da chave em `utils/xdg_paths.py`.

MORDIDA: devolver o teste de «tem valor» em `keyboard.py` reprova a régua do `0`; devolver uma
leitura direta da chave em qualquer arquivo de `src/` reprova a régua do grep.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[2]
CHAVE = "HEFESTO_DUALSENSE4UNIX_FAKE"


class _LeitorDeMentira:
    criados = 0

    def __init__(self) -> None:
        type(self).criados += 1

    def is_available(self) -> bool:
        return True

    def start(self) -> bool:
        return True


@pytest.fixture
def leitor(monkeypatch: pytest.MonkeyPatch) -> type[_LeitorDeMentira]:
    from hefesto_dualsense4unix.core import evdev_reader

    _LeitorDeMentira.criados = 0
    monkeypatch.setattr(evdev_reader, "TouchpadReader", _LeitorDeMentira)
    return _LeitorDeMentira


@pytest.mark.parametrize("valor,sobe", [("0", True), ("", True), ("1", False)])
def test_o_leitor_do_touchpad_sobe_so_com_a_chave_em_um(
    valor: str, sobe: bool, monkeypatch: pytest.MonkeyPatch, leitor: type[_LeitorDeMentira],
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.keyboard import _start_touchpad_reader

    monkeypatch.setenv(CHAVE, valor)
    daemon = SimpleNamespace(_touchpad_reader=None)

    _start_touchpad_reader(daemon)  # type: ignore[arg-type]

    assert (daemon._touchpad_reader is not None) is sobe
    assert leitor.criados == (1 if sobe else 0)


@pytest.mark.parametrize("valor,abre", [("0", True), ("1", False)])
def test_o_hub_de_sensores_vigia_so_com_a_chave_em_um(
    valor: str, abre: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.ipc import _o_hub_vigia_desde_o_arranque

    monkeypatch.setenv(CHAVE, valor)
    vigiou: list[str] = []
    hub = SimpleNamespace(vigiar=lambda: vigiou.append("vigiou"))
    servidor = SimpleNamespace(_garantir_sensor_hub=lambda: hub)

    _o_hub_vigia_desde_o_arranque(servidor)

    assert bool(vigiou) is abre


@pytest.mark.parametrize("valor,sobe", [("0", True), ("1", False)])
def test_a_central_do_radio_sobe_so_com_a_chave_em_um(
    valor: str, sobe: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.integrations import central_do_radio

    ligou: list[str] = []

    class _Central:
        def __init__(self, **_k: Any) -> None:
            pass

        def ligar(self) -> None:
            ligou.append("ligou")

        def comecar_a_faxina(self) -> None:
            ligou.append("faxina")

    monkeypatch.setattr(central_do_radio, "CentralDoRadio", _Central)
    monkeypatch.setenv(CHAVE, valor)
    daemon = SimpleNamespace(_central_do_radio=None, _movimento_para_a_central=lambda _u: None)

    asyncio.run(Daemon._start_central_do_radio(daemon))  # type: ignore[arg-type]

    assert bool(ligou) is sobe
    assert (daemon._central_do_radio is not None) is sobe


@pytest.mark.parametrize("valor,e_fake", [("0", False), ("1", True)])
def test_o_controle_e_o_fake_so_com_a_chave_em_um(
    valor: str, e_fake: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.core import backend_pydualsense
    from hefesto_dualsense4unix.daemon.main import build_controller
    from hefesto_dualsense4unix.testing import FakeController

    class _Real:
        pass

    monkeypatch.setattr(backend_pydualsense, "PyDualSenseController", _Real)
    monkeypatch.setenv(CHAVE, valor)

    assert isinstance(build_controller(), FakeController) is e_fake


def test_a_chave_so_e_lida_pelo_dono() -> None:
    leitura = re.compile(re.escape(CHAVE) + r'"')
    achados = []
    for arquivo in sorted((RAIZ / "src").rglob("*.py")):
        if arquivo.name == "xdg_paths.py":
            continue
        if leitura.search(arquivo.read_text(encoding="utf-8", errors="ignore")):
            achados.append(str(arquivo.relative_to(RAIZ)))
    assert achados == []
