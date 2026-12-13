from __future__ import annotations

import asyncio
import contextlib
import os
import struct
import subprocess
from typing import Any, cast

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.subsystems import SUBSYSTEM_REGISTRY
from hefesto_dualsense4unix.daemon.subsystems import som_do_sistema as mod
from hefesto_dualsense4unix.integrations import alto_falante_bt
from hefesto_dualsense4unix.integrations.nivel_do_microfone import (
    NivelDoMicrofone,
    argv_do_medidor,
)

HDMI = "alsa_output.pci-0000_0a_00.1.hdmi-stereo"
FONE = "alsa_output.usb-Fone_De_Mentira-00.analog-stereo"
CABO = ("alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
        "Controller_HEFESTOaabbcc0000f1-00.HiFi__Speaker__sink")
RADIO = "hefesto_som_aabbcc0000ff"


class _Fluxo:

    def __init__(self, fonte: str) -> None:
        self.fonte = fonte
        self._r, self.w = os.pipe()
        os.set_blocking(self._r, False)
        self.parado = False

    @property
    def fd(self) -> int:
        return self._r

    def vivo(self) -> bool:
        return not self.parado

    def parar(self) -> None:
        if self.parado:
            return
        self.parado = True
        for fd in (self._r, self.w):
            with contextlib.suppress(OSError):
                os.close(fd)

    def picos(self, *valores: float) -> None:
        os.write(self.w, b"".join(struct.pack("<f", v) for v in valores))


class _Cena:

    def __init__(self, saida: str | None = HDMI) -> None:
        self.saida = saida
        self.relogio = 100.0
        self.fluxos: list[_Fluxo] = []
        self.medidores: list[NivelDoMicrofone] = []
        self.perguntas: list[list[str]] = []
        self.bus = EventBus()
        self.publicados: list[dict[str, Any]] = []
        publicar = self.bus.publish

        def _espiar(topico: str, carga: Any) -> None:
            if topico == mod.TOPICO:
                self.publicados.append(carga)
            publicar(topico, carga)

        self.bus.publish = _espiar  # type: ignore[method-assign,assignment]
        self.som = mod.SomDoSistema(
            self.bus, novo_medidor=self._novo, runner=self._runner, agora=lambda: self.relogio)

    def _abrir(self, fonte: str, uniq: str) -> _Fluxo:
        assert uniq == mod.CHAVE
        fluxo = _Fluxo(fonte)
        self.fluxos.append(fluxo)
        return fluxo

    def _novo(self) -> NivelDoMicrofone:
        medidor = NivelDoMicrofone(abrir=self._abrir, agora=lambda: self.relogio, automatico=False)
        self.medidores.append(medidor)
        return medidor

    def _runner(self, argv: list[str]) -> str | None:
        self.perguntas.append(list(argv))
        assert argv == ["pactl", "get-default-sink"]
        return None if self.saida is None else f"{self.saida}\n"

    def bombear(self) -> None:
        if self.som.medindo:
            self.medidores[-1].bombear(timeout_s=0.0)

    def volta(self, passo: float = mod.PASSO_S) -> float:
        dormir = self.som.volta()
        self.bombear()
        self.relogio += passo
        return dormir

    def aberto(self) -> _Fluxo:
        vivos = [f for f in self.fluxos if not f.parado]
        assert len(vivos) == 1, [f.fonte for f in self.fluxos]
        return vivos[0]


def _assinar(bus: EventBus) -> Any:
    return bus.subscribe(mod.TOPICO)


def test_o_som_do_sistema_esta_na_lista_dos_subsistemas() -> None:
    nomes = [p.nome for p in SUBSYSTEM_REGISTRY]
    assert "som_do_sistema" in nomes
    assert nomes.index("luz_do_mic") < nomes.index("som_do_sistema")


def test_sem_assinante_nada_abre_e_nada_sai() -> None:
    b = _Cena()
    for _ in range(20):
        assert b.volta() == mod.VIGIA_S
    assert b.medidores == [] and b.fluxos == [] and b.perguntas == []
    assert b.publicados == []
    assert b.bus.contagem_por_topico().get(mod.TOPICO, 0) == 0


def test_com_assinante_sai_o_pico_a_cada_passo_de_0_a_1() -> None:
    b = _Cena()
    fila = _assinar(b.bus)
    assert b.volta() == mod.PASSO_S
    fluxo = b.aberto()
    assert fluxo.fonte == f"{HDMI}.monitor"
    for pico, esperado in ((0.5, 0.5), (-0.25, 0.25), (1.7, 1.0), (float("nan"), 0.0)):
        fluxo.picos(pico)
        b.bombear()
        assert b.volta() == mod.PASSO_S
        assert b.publicados[-1]["nivel"] == esperado
    cargas = [fila.get_nowait() for _ in range(fila.qsize())]
    assert all(set(c) == {"t", "nivel"} for c in cargas)
    assert all(0.0 <= c["nivel"] <= 1.0 for c in cargas)
    assert [c["t"] for c in cargas] == sorted(c["t"] for c in cargas)


def test_o_ultimo_assinante_sai_e_o_medidor_fecha_com_um_zero() -> None:
    b = _Cena()
    um, outro = _assinar(b.bus), _assinar(b.bus)
    b.volta()
    b.aberto().picos(0.8)
    b.bombear()
    b.volta()
    assert b.publicados[-1]["nivel"] == 0.8
    b.bus.unsubscribe(mod.TOPICO, um)
    b.aberto().picos(0.6)
    b.bombear()
    b.volta()
    assert b.publicados[-1]["nivel"] == 0.6 and b.som.medindo
    b.bus.unsubscribe(mod.TOPICO, outro)
    antes = len(b.publicados)
    assert b.volta() == mod.VIGIA_S
    assert not b.som.medindo
    assert all(f.parado for f in b.fluxos)
    assert b.publicados[antes:] == [{"t": b.publicados[-1]["t"], "nivel": 0.0}]
    b.volta()
    assert len(b.publicados) == antes + 1


def test_a_saida_que_muda_reabre_o_fluxo_na_fonte_nova() -> None:
    b = _Cena(saida=HDMI)
    _assinar(b.bus)
    b.volta()
    velho = b.aberto()
    b.saida = FONE
    for _ in range(int(mod.RELER_A_SAIDA_S / mod.PASSO_S) + 1):
        b.volta()
    novo = b.aberto()
    assert velho.parado and novo is not velho
    assert novo.fonte == f"{FONE}.monitor"
    novo.picos(0.3)
    b.bombear()
    b.volta()
    assert b.publicados[-1]["nivel"] == 0.3


def test_a_saida_lida_pelo_dono_so_a_cada_dois_segundos() -> None:
    b = _Cena()
    _assinar(b.bus)
    for _ in range(int(4 * mod.RELER_A_SAIDA_S / mod.PASSO_S)):
        b.volta()
    assert 3 <= len(b.perguntas) <= 5


@pytest.mark.parametrize("resposta", [None, "", "@DEFAULT_SINK@"])
def test_sem_saida_padrao_sai_zero_e_nada_abre(resposta: str | None) -> None:
    b = _Cena(saida=resposta)
    _assinar(b.bus)
    for _ in range(5):
        assert b.volta() == mod.PASSO_S
    assert b.fluxos == [] and b.medidores == []
    assert [c["nivel"] for c in b.publicados] == [0.0] * 5


def test_a_saida_que_some_fecha_o_fluxo_e_publica_zero() -> None:
    b = _Cena(saida=HDMI)
    _assinar(b.bus)
    b.volta()
    fluxo = b.aberto()
    b.saida = None
    for _ in range(int(mod.RELER_A_SAIDA_S / mod.PASSO_S) + 1):
        b.volta()
    assert fluxo.parado and not b.som.medindo
    assert b.publicados[-1]["nivel"] == 0.0


def test_o_leitor_padrao_nao_pergunta_ao_servidor_por_conta_propria(
        monkeypatch: pytest.MonkeyPatch) -> None:

    def _proibido(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("o medidor perguntou ao servidor de som por conta própria")

    monkeypatch.setattr(subprocess, "Popen", _proibido)
    monkeypatch.setattr(subprocess, "run", _proibido)
    monkeypatch.setattr(subprocess, "check_output", _proibido)
    assert mod._pelo_retrato(["pactl", "get-default-sink"]) is None
    bus = EventBus()
    abertos: list[Any] = []
    som = mod.SomDoSistema(bus, novo_medidor=lambda: abertos.append(1))
    _assinar(bus)
    som.volta()
    assert abertos == []


def test_a_chave_sistema_nao_vira_marca_de_aparelho() -> None:
    argv = argv_do_medidor(f"{HDMI}.monitor", mod.CHAVE)
    assert not any("hefesto.controle" in a for a in argv)
    assert "--property=resample.peaks=true" in argv


@pytest.mark.parametrize(("saida", "controles", "modo"), [
    (HDMI, 0, "dualsense"), (HDMI, 4, "xbox"), (CABO, 1, "xbox"),
    (CABO, 4, "dualsense"), (RADIO, 0, "mouse"), (RADIO, 4, "xbox"),
])
def test_os_quatro_juntos_o_nivel_e_um_so_por_computador(
        saida: str, controles: int, modo: str, monkeypatch: pytest.MonkeyPatch) -> None:
    chamados: list[Any] = []

    def _laco(*a: Any, **_k: Any) -> bool:
        chamados.append(a)
        return True

    monkeypatch.setattr(alto_falante_bt, "o_mix_fecha_laco", _laco)
    uniqs = [f"aa:bb:cc:00:00:f{n}" for n in range(controles)]
    daemon = _Daemon(uniqs, modo)
    b = _Cena(saida=saida)
    fila = _assinar(b.bus)
    daemon.bus = b.bus

    async def corrida() -> None:
        b.bus.bind_loop(asyncio.get_running_loop())
        tarefa = asyncio.create_task(mod.som_do_sistema_loop(cast(Any, daemon), b.som))
        await asyncio.sleep(0.05)
        b.bombear()
        b.aberto().picos(0.5)
        b.bombear()
        await asyncio.sleep(mod.PASSO_S * 2)
        daemon.parando = True
        await asyncio.wait_for(tarefa, timeout=2.0)

    asyncio.run(corrida())
    cargas = [fila.get_nowait() for _ in range(fila.qsize())]
    assert 0.5 in [c["nivel"] for c in cargas]
    assert b.fluxos[0].fonte == f"{saida}.monitor"
    assert all(f.parado for f in b.fluxos)
    assert chamados == []


class _Daemon:

    def __init__(self, uniqs: list[str], modo: str) -> None:
        self.controller = type("C", (), {"uniqs": uniqs, "modo": modo})()
        self.bus: Any = None
        self.parando = False
        self._tasks: list[Any] = []

    def _is_stopping(self) -> bool:
        return self.parando


def test_o_nivel_publicado_e_finito_e_de_0_a_1_seja_qual_for_o_pico() -> None:
    picos = (0.5, -0.25, 1.7, float("nan"), float("inf"), float("-inf"), True, "0.4", None, 2)
    assert [mod.nivel_de(p) for p in picos] == [0.5, 0.25, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0]
