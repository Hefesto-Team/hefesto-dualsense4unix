"""No processo da janela, a leitura dos perfis não espera a semeadura dos jogos (01/12/2026).

A semeadura lê o censo dos lançadores, um processo por leitor de extensão: medido no lar com os
perfis e a biblioteca reais, o primeiro pacote da aba Perfis gastava 0,66 s na semeadura, de 1,5 s.
Com a chave da janela ligada, a semeadura corre no fio `hefesto-semeadura` e a leitura volta;
fora da janela (o serviço, as réguas), a semeadura segue antes da leitura, como sempre.

MORDIDA: `_talvez_semear_jogos` sem o desvio para o fio faz a leitura esperar o sono inteiro.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from hefesto_dualsense4unix.profiles import loader

SONO_S = 1.5
TETO_S = 0.5


@pytest.fixture
def semeadura_que_dorme(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """A semeadura armada, numa pasta de perfis vazia, que dorme e anota o fio."""
    destino = tmp_path / "perfis"
    destino.mkdir()
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: destino)
    monkeypatch.setattr(loader, "_maybe_seed_presets", lambda: None)
    monkeypatch.delenv(loader.SEED_SKIP_ENV_VAR, raising=False)
    monkeypatch.setattr(loader, "_ultima_varredura_de_jogos", None)
    fios: list[str] = []

    def dormir() -> None:
        fios.append(threading.current_thread().name)
        time.sleep(SONO_S)

    monkeypatch.setattr(loader, "_semear_os_jogos_se_a_biblioteca_mudou", dormir)
    try:
        yield fios
    finally:
        loader.semear_os_jogos_em_fundo(False)
        with loader._SEMEADURA_NO_AR:
            pass


def test_na_janela_a_leitura_volta_e_a_semeadura_corre_no_fio(
        semeadura_que_dorme: list[str]) -> None:
    """Com a chave da janela, a leitura volta antes do sono e a semeadura anda num fio só."""
    loader.semear_os_jogos_em_fundo()
    t0 = time.perf_counter()
    assert loader.perfis_para_consulta() == []
    gasto = time.perf_counter() - t0
    assert gasto < TETO_S, f"a leitura esperou a semeadura: {gasto * 1000:.0f} ms"
    loader._ultima_varredura_de_jogos = None
    loader.perfis_para_consulta()
    with loader._SEMEADURA_NO_AR:
        pass
    assert semeadura_que_dorme == ["hefesto-semeadura"], semeadura_que_dorme


def test_fora_da_janela_a_semeadura_vem_antes_da_leitura(
        semeadura_que_dorme: list[str]) -> None:
    """Sem a chave, a semeadura corre no fio de quem lê, antes da leitura."""
    t0 = time.perf_counter()
    loader.perfis_para_consulta()
    assert time.perf_counter() - t0 >= SONO_S
    assert semeadura_que_dorme == [threading.current_thread().name]
