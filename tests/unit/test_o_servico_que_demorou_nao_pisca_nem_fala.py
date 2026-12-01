"""O serviço que demorou a responder não pisca o botão nem fala na tela: só o diário o diz.

O `Piloto._gesto` de produção roda com um piloto mínimo e a fila do GTK anotada numa lista; o
gesto é o `parar` da aba 05, o real, contra um serviço de mentira. Com o serviço de pé que aceita e
não responde no prazo, o botão pousa sem sinal (`None`: nem recusa, nem acerto), o desfecho é
`demorou` e o diário diz `[gesto demorou]`. Sem o serviço, o botão pisca a recusa como sempre.

MORDIDA: troque o `erro_sem_resposta` por um `RuntimeError` com a frase da demora, ou tire o
`except ServicoDemorouError` do `Piloto._gesto`, e o botão do mudo pisca a recusa.
"""
from __future__ import annotations

import sys
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

from tests.unit.test_o_prazo_de_cada_metodo_tem_um_dono import _ServicoLento

PAGINA = "05-vibracao.html"
U = "aa:bb:cc:00:00:01"
PRAZO_S = 5.0
PRAZO_CURTO_S = 0.2


class _Piloto:
    """O mínimo que `Piloto._gesto` lê, com o pouso e a recusa de cada botão anotados."""

    def __init__(self) -> None:
        from hefesto_dualsense4unix.interface.pacotes import Contexto

        self.gestos: list[dict[str, Any]] = []
        self.recusados: list[str] = []
        self.desfechos: dict[str, tuple[str, str]] = {}
        self.pagina = PAGINA
        self.pousos: list[tuple[str, object]] = []
        self.recusas: list[str] = []
        self._mesa_de_agora: list[dict[str, Any]] = []
        self._ctx_de_agora = Contexto(state={})
        self._pintada = None

    def _com_uniq(self, o: dict[str, Any]) -> dict[str, Any]:
        return {**o, "uniq": U}

    def _pousou(self, voo: str, certo: object = None) -> bool:
        self.pousos.append((voo, certo))
        return False

    def _recusou_dizendo(self, _aba: str, _nome: str, _alvo: str, erro: BaseException) -> bool:
        self.recusas.append(str(erro))
        return False

    def _deu_certo_dizendo(self, *_: Any) -> bool:
        return False

    def _o_arranjo_relido(self, _pagina: str, resposta: Any) -> Any:
        return resposta


@pytest.fixture
def arnes(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    pytest.importorskip("gi", reason="o piloto importa o GTK")
    import hefesto_vivo as hv

    from hefesto_dualsense4unix.app import ipc_bridge

    fila: list[Any] = []
    monkeypatch.setattr(hv, "GLib", SimpleNamespace(idle_add=fila.append))
    monkeypatch.setattr(ipc_bridge, "teto", lambda _metodo: PRAZO_CURTO_S)

    def parar(piloto: _Piloto, na_fila: int) -> None:
        hv.Piloto._gesto(
            piloto, {"gesto": "parar", "voo": "1", "pagina": PAGINA})  # (noqa-acento)
        fim = time.monotonic() + PRAZO_S
        while len(fila) < na_fila and time.monotonic() < fim:
            time.sleep(0.005)
        assert len(fila) == na_fila, f"a fila do GTK tem {len(fila)} de {na_fila}"
        while fila:
            fila.pop(0)()

    return SimpleNamespace(parar=parar, ponte=ipc_bridge)


@pytest.fixture
def mudo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from hefesto_dualsense4unix.cli import ipc_client

    caminho = tmp_path / "s"
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: caminho)
    servico = _ServicoLento(caminho, None)
    try:
        yield
    finally:
        servico.parar()


@pytest.fixture
def parado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.cli import ipc_client

    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: tmp_path / "ninguem")


def test_o_servico_que_demorou_pousa_o_botao_sem_sinal_e_o_diario_diz(
    arnes: SimpleNamespace, mudo: None, capsys: pytest.CaptureFixture[str],
) -> None:
    piloto = _Piloto()

    arnes.parar(piloto, 1)

    assert piloto.pousos == [("1", None)], (
        f"o botão pousou {piloto.pousos}: com `False` ele pisca a recusa de um pedido que segue")
    assert piloto.recusas == [], f"a recusa foi dita à tela: {piloto.recusas}"
    assert piloto.desfechos == {
        f"{PAGINA}:parar": ("demorou", arnes.ponte.FRASE_DO_SERVICO_QUE_DEMOROU)}, piloto.desfechos
    assert (f"[gesto demorou] {PAGINA} · parar: {arnes.ponte.FRASE_DO_SERVICO_QUE_DEMOROU}"
            in capsys.readouterr().err)


def test_sem_o_servico_o_botao_pisca_a_recusa_de_sempre(
    arnes: SimpleNamespace, parado: None, capsys: pytest.CaptureFixture[str],
) -> None:
    piloto = _Piloto()

    arnes.parar(piloto, 2)

    assert piloto.pousos == [("1", False)], piloto.pousos
    assert piloto.recusas == [arnes.ponte.FRASE_DO_SERVICO_PARADO], piloto.recusas
    assert piloto.desfechos[f"{PAGINA}:parar"][0] == "recusou dizendo"
    assert "[gesto demorou]" not in capsys.readouterr().err
