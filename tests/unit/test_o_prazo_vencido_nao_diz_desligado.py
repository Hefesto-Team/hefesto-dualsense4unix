"""O prazo vencido diz que o serviço demorou, e não que está desligado.

A-TELA-DIZ-DEMOROU-E-NAO-DESLIGADO-01: a ponte guarda, por fio, o desfecho da última chamada, e
os gestos da 04, da 05 e da 08 o leem pelo `erro_sem_resposta`. Contra um serviço de mentira
que aceita e não responde, cada gesto diz a demora e nenhum diz «não está rodando»; sem o
serviço, a de desligado. A mordida: o `erro_sem_resposta` que ignora o desfecho reprova o
mudo. A história: docs/research/o-porque-dos-modulos.md.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app import ipc_bridge
from hefesto_dualsense4unix.cli import ipc_client
from hefesto_dualsense4unix.interface.pacotes import Contexto, ponte
from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao as a04
from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from tests.unit.test_o_prazo_de_cada_metodo_tem_um_dono import _ServicoLento

U = "aa:bb:cc:00:00:01"

PRAZO_CURTO_S = 0.2

DESLIGADO = ("não está rodando", "pode estar desligado")


def _cor() -> None:
    if ponte.led_set_detalhado((1, 2, 3), uniq=U) is None:
        raise a04.sem_resposta_do_daemon()


GESTOS: dict[str, Callable[[], Any]] = {
    "05 parar": lambda: a05.parar(Contexto(state={}), {"uniq": U}, ponte),
    "05 testar-haptica": lambda: a05.testar_haptica(Contexto(state={}), {"uniq": U}, ponte),
    "05 motor": lambda: a05.motor(Contexto(state={}), {"uniq": U, "lado": "e", "valor": "40"},
                                  ponte),
    "08 teste-motores": lambda: a08._vibrar_os_dois(U, ponte),
    "04 cor": _cor,
}


@pytest.fixture(autouse=True)
def sem_desfecho_de_outro_teste(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ipc_bridge._O_DESFECHO_DO_FIO, "estado", ipc_bridge.ATENDEU, raising=False)


@pytest.fixture
def prazo_curto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ipc_bridge, "teto", lambda _metodo: PRAZO_CURTO_S)


@pytest.fixture
def mudo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prazo_curto: None) -> Iterator[Any]:
    caminho = tmp_path / "s"
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: caminho)
    servico = _ServicoLento(caminho, None)
    try:
        yield servico
    finally:
        servico.parar()


@pytest.fixture
def parado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prazo_curto: None) -> None:
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: tmp_path / "ninguem")


def _frases() -> dict[str, str]:
    frases = {}
    for nome, gesto in GESTOS.items():
        with pytest.raises(RuntimeError) as caiu:
            gesto()
        frases[nome] = str(caiu.value)
    return frases


def test_com_o_servico_mudo_cada_gesto_diz_que_demorou(mudo: Any) -> None:
    frases = _frases()
    desligado = {n: f for n, f in frases.items() if any(d in f for d in DESLIGADO)}
    assert not desligado, f"o serviço está de pé e só demorou, e a tela disse: {desligado}"
    fora = {n: f for n, f in frases.items() if f != ipc_bridge.FRASE_DO_SERVICO_QUE_DEMOROU}
    assert not fora, fora
    assert ipc_bridge.desfecho_da_ultima_chamada() == ipc_bridge.MUDO


def test_sem_o_servico_cada_gesto_diz_que_esta_desligado(parado: None) -> None:
    frases = _frases()
    sem = {n: f for n, f in frases.items() if not any(d in f for d in DESLIGADO)}
    assert not sem, f"sem o serviço, a tela não disse que ele está desligado: {sem}"
    assert ipc_bridge.desfecho_da_ultima_chamada() == ipc_bridge.PARADO


def test_o_desfecho_e_de_cada_fio(mudo: Any) -> None:
    import threading

    assert ponte.led_set_detalhado((1, 2, 3), uniq=U) is None
    assert ipc_bridge.desfecho_da_ultima_chamada() == ipc_bridge.MUDO
    visto: list[str] = []
    fio = threading.Thread(target=lambda: visto.append(ipc_bridge.desfecho_da_ultima_chamada()))
    fio.start()
    fio.join(5)
    assert visto == [ipc_bridge.ATENDEU], "o desfecho de um fio vazou para outro"
