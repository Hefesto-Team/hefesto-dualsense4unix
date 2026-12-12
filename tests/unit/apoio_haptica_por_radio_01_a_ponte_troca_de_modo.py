from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod
from tests.unit.porta_de_mentira import todo_pad_tem_porta


@dataclass
class _Controle:
    uniq: str
    caminho: str
    transporte: str


class _PonteDeMentira:
    criadas: ClassVar[list[Any]] = []

    def __init__(self, **kw: Any) -> None:
        self.kw = kw
        self.uniq = kw["uniq"]
        self.fonte_de_haptica = kw.get("fonte_de_haptica")
        self.motivo = ""
        self.subiu = False
        self.desceu = False
        _PonteDeMentira.criadas.append(self)

    def subir(self) -> bool:
        self.subiu = True
        return True

    def descer(self, **_: Any) -> bool:
        self.desceu = True
        return True

    def esta_de_pe(self) -> bool:
        return self.subiu and not self.desceu

    @property
    def leva(self) -> bool:
        leva = self.kw.get("leva_a_haptica", False)
        return bool(leva() if callable(leva) else leva)


class _EndpointDeMentira:
    criados: ClassVar[list[Any]] = []
    quedas: ClassVar[list[str]] = []

    def __init__(self, *, uniq: str, ancora: Any, **_: Any) -> None:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            marca_do_aparelho,
        )

        self.uniq = uniq
        self.marca = marca_do_aparelho(uniq)
        self.ancora = ancora
        self.nome = f"endpoint::{uniq}"
        self.subiu = False
        _EndpointDeMentira.criados.append(self)

    @property
    def monitor(self) -> str:
        return self.nome + ".monitor"

    def iniciar(self) -> bool:
        self.subiu = True
        return True

    def parar(self) -> None:
        _EndpointDeMentira.quedas.append(self.uniq)


@dataclass
class _Estado:
    sub: Any
    controles: list[_Controle]
    tocando: dict[str, bool]
    monitores: list[str]

    def o_alto_falante_toca(self, uniq: str, sim: bool = True) -> None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        self.tocando[nome_do_sink(uniq)] = sim


@pytest.fixture
def ensaio(monkeypatch: pytest.MonkeyPatch) -> _Estado:
    from hefesto_dualsense4unix.integrations import alto_falante_bt as af
    from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as broker

    _PonteDeMentira.criadas = []
    _EndpointDeMentira.criados = []
    _EndpointDeMentira.quedas = []
    monitores: list[str] = []
    tocando: dict[str, bool] = {}

    def _fonte(id_do_no: str, **kw: Any) -> tuple[Any, Any, str]:
        monitores.append(f"{id_do_no}#{kw.get('canais', 2)}")
        return (lambda _n: b""), f"gravador:{id_do_no}", ""

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _fonte)
    monkeypatch.setattr(af, "PonteDeSomPorRadio", _PonteDeMentira)
    monkeypatch.setattr(af, "sink_esta_tocando", lambda nome, *a, **k: tocando.get(nome, False))
    monkeypatch.setattr(eh, "EndpointDeHaptica", _EndpointDeMentira)
    todo_pad_tem_porta(monkeypatch)
    monkeypatch.setattr(broker, "abrir_hidraw", lambda no, **_: type("N", (), {"fd": 7})())

    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_donos_dos_fluxos", lambda self: frozenset())
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_ha_jogo_aberto", lambda self: False)

    controles = [_Controle("aa:bb:cc:00:00:01", "/dev/hidraw1", "bluetooth")]

    class _Ger:
        def reconciliar(self, *_a: Any, **_k: Any) -> None:
            return None

        def dormir(self, _s: float) -> bool:
            return False

        def parar(self) -> None:
            return None

    sub = mod.AltoFalanteSubsystem(gerenciador=_Ger(), fonte_de_controles=lambda: list(controles))
    return _Estado(sub=sub, controles=controles, tocando=tocando, monitores=monitores)


