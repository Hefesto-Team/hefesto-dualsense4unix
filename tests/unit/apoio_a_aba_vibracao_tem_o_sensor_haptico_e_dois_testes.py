from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest


from hefesto_dualsense4unix.daemon.subsystems import tato_vivo
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05
from hefesto_dualsense4unix.profiles import formas_de_haptica as formas
from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import mesa  # noqa: F401
from tests.unit.apoio_a_linha_da_haptica_por_audio_na_vibracao import (  # noqa: F401
    UNIQ,
    _PonteQueGrava,
    perfis,
)
from tests.unit.apoio_no_modo_xbox_a_haptica_fina import (  # noqa: F401
    _ABERTO,
    _QUATRO,
    _motores,
    _Mundo,
    _no_cabo_os_quatro,
    _no_radio_os_quatro,
    _PonteDeMentira,
    _Tocador,
    mundo,
)


@pytest.fixture(autouse=True)
def _sem_teste_ligado() -> Any:
    a05.parar_o_teste()
    a05.parar_o_teste_da_haptica()
    yield
    a05.parar_o_teste()
    a05.parar_o_teste_da_haptica()


class _TocadorComToque(_Tocador):
    def __init__(self, marca: str, **k: Any) -> None:
        super().__init__(marca, **k)
        self.toques: list[tuple[str, float, str, int, str, str]] = []
        self.corpos: list[list[float]] = []

    def _de_pe(self, sink: str, dono: str) -> None:
        self._sink, self._dono = sink, dono
        if not self._vivo and not self.parou:
            self._vivo = True
            if self.fluxos is not None:
                self.fluxos.tocando[self.marca] = "69"
            if self.ao_mudar is not None:
                self.ao_mudar()

    def tocar_o_toque(
        self, energia: float, lado: str, duracao_ms: int, *, sink: str, dono: str,
        forma: str = "toque",
    ) -> None:
        self.toques.append((forma, energia, lado, duracao_ms, sink, dono))
        self._de_pe(sink, dono)

    def levar_o_corpo(
        self, amostras: Any, lado: str, *, sink: str, dono: str, fonte: str = ""
    ) -> None:
        self.corpos.append(list(amostras))
        self._de_pe(sink, dono)

    def tocar_em_laco(
        self, amostras: Any, lado: str, *, sink: str, dono: str, forma: str
    ) -> None:
        if forma == formas.SOM_NO_CORPO:
            self.corpos.append(list(amostras))
        else:
            self.toques.append((forma, max(abs(x) for x in amostras), "centro",
                                len(amostras) * 1000 // formas.TAXA, sink, dono))
        self.em_laco = True
        self._de_pe(sink, dono)

    def soltar_o_laco(self) -> None:
        self.em_laco = False

    @property
    def tocando_em_laco(self) -> bool:
        return getattr(self, "em_laco", False)


@pytest.fixture
def com_toque(mundo: _Mundo, monkeypatch: pytest.MonkeyPatch) -> _Mundo:
    monkeypatch.setattr(eh, "TocadorDoRumble", _TocadorComToque)
    mundo.sub._daemon = SimpleNamespace(store=SimpleNamespace(active_profile="prova"))
    vista = {"controllers": {u: {"rumble": {"efeito_haptico": formas.DO_ESTILO}} for u in _QUATRO}}
    monkeypatch.setattr(tato_vivo, "_VISTA_LIDA", ("prova", vista))
    return mundo


