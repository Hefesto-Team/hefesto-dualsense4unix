"""A-ABA-PERFIS-NAO-PINTA-NO-FIO-DO-GTK-01: o tique da 10 não espera a leitura dos perfis.

Quarenta e seis perfis numa pasta de mentira, a leitura pela assinatura ligada como na janela e
o pacote de verdade da 10, com a leitura dos perfis presa por 1 s: o tique da janela volta na
hora e a carga da 10 pinta depois, montada no fio `hefesto-pacote`.

O-PACOTE-DA-10-SO-CONSULTA-OS-PERFIS-01: com 46 perfis, depois do primeiro tique, zero
`Profile.model_copy` em 10 tiques do pacote, o perfil guardado sai intacto e a pintura é a da
leitura com cópia, com quatro controles (cabo e rádio). Mordida: devolver o `load_all_profiles`
ao pacote dá 460 cópias.

Mordida: devolver a montagem ao tique (`_a_carga_na_hora` no lugar de
`_a_carga_montada_no_fundo` em `Piloto._tique`) faz o tique durar 1 s.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.interface.pacotes import a10_perfis as a10
from hefesto_dualsense4unix.interface.pacotes import fios
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import MatchManual, Profile
from tests.unit.test_o_pacote_de_toda_aba_se_monta_fora_do_fio_do_gtk import (
    _esperar_a_montagem,
    _piloto,
    _tique,
)

PERFIS = 46
PRESA_S = 1.0
TETO_DO_TIQUE_S = 0.1
"""O que o tique gasta no fio do GTK, pelo relógio do fio: a parede cresce com a vez na fila do
núcleo (127 ms com 16 laços nice 19 no mesmo núcleo, 06/12/2026), e isso não é pintura."""
TETO_DA_TRAVA_S = PRESA_S / 2


@pytest.fixture
def pasta_cheia(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for i in range(PERFIS):
        loader.save_profile(Profile(name=f"Perfil {i:02d}", match=MatchManual(),
                                    remapeamento={"cross": "circle"}))
    monkeypatch.setattr(loader._PERFIS_PELA_ASSINATURA, "_recem_gravado_s", 0.0)
    loader.ligar_a_leitura_pela_assinatura()
    try:
        yield
    finally:
        loader.desligar_a_leitura_pela_assinatura()


def test_a_leitura_presa_dos_perfis_nao_prende_o_tique_da_janela(
        pasta_cheia: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """A leitura dos perfis presa por 1 s: o tique da 10 volta na hora e pinta depois."""
    lida = loader.perfis_para_consulta

    def presa() -> list[Profile]:
        time.sleep(PRESA_S)
        return lida()

    monkeypatch.setattr(loader, "perfis_para_consulta", presa)
    quem: list[str] = []

    def da_10(pagina: str, ctx: Any) -> dict[str, Any]:
        quem.append(threading.current_thread().name)
        return a10.pacote(ctx)

    fios.ligar_a_janela()
    try:
        piloto = _piloto(monkeypatch, da_10)  # type: ignore[arg-type]
        piloto.pagina = "10-perfis.html"
        t0, gasto_antes = time.perf_counter(), time.thread_time()
        _tique(piloto)
        gasto, parede = time.thread_time() - gasto_antes, time.perf_counter() - t0
        assert gasto < TETO_DO_TIQUE_S, f"o tique da 10 gastou {gasto * 1000:.0f} ms no fio"
        assert parede < TETO_DA_TRAVA_S, f"o tique da 10 esperou a leitura: {parede * 1000:.0f} ms"
        _esperar_a_montagem(piloto)
        _tique(piloto)
        _esperar_a_montagem(piloto)
    finally:
        fios.ligar_a_janela(False)
    assert quem and set(quem) == {"hefesto-pacote"}, quem
    assert "Perfil 45" in repr(piloto._carga_de_agora), "a carga da 10 não pintou os perfis"


def _mesa_dos_quatro() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    from hefesto_dualsense4unix.interface import mesa_viva

    entradas = [
        {"uniq": f"aabbcc00001{n}", "connected": True, "player": n, "player_slot": n,
         "transport": "usb" if n % 2 else "bt"}
        for n in range(1, 5)
    ]
    estado = {"active_profile": "Perfil 03", "connected": True, "controllers": entradas}
    return estado, mesa_viva.mesa_do_estado(estado, {})


def _o_pacote(estado: dict[str, Any], mesa: list[dict[str, Any]]) -> dict[str, Any]:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    return a10.pacote(Contexto(state=estado, mesa=mesa, conectados=[], estados={}))


def test_o_pacote_da_10_nao_copia_perfil_a_cada_tique(
        pasta_cheia: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """46 perfis, quatro controles em cabo e rádio: depois do primeiro tique, zero cópias."""
    estado, mesa = _mesa_dos_quatro()
    primeiro = _o_pacote(estado, mesa)
    assert "Perfil 45" in repr(primeiro), "o pacote não pintou os perfis"
    antes = {p.name: p.model_dump_json() for p in loader.perfis_para_consulta()}
    copias: list[str] = []
    original = Profile.model_copy

    def contada(self: Profile, *a: Any, **k: Any) -> Profile:
        copias.append(self.name)
        return original(self, *a, **k)

    monkeypatch.setattr(Profile, "model_copy", contada)
    for _ in range(10):
        _o_pacote(estado, mesa)
    monkeypatch.setattr(Profile, "model_copy", original)
    assert copias == [], f"{len(copias)} cópias de perfil em 10 tiques"
    depois = {p.name: p.model_dump_json() for p in loader.perfis_para_consulta()}
    assert depois == antes, "o pacote editou um perfil guardado"


def test_a_pintura_sem_a_copia_e_a_mesma_da_leitura_com_copia(
        pasta_cheia: None, monkeypatch: pytest.MonkeyPatch) -> None:
    estado, mesa = _mesa_dos_quatro()
    sem_copia = _o_pacote(estado, mesa)
    monkeypatch.setattr(loader, "perfis_para_consulta", loader.load_all_profiles)
    com_copia = _o_pacote(estado, mesa)
    assert repr(sem_copia) == repr(com_copia)
