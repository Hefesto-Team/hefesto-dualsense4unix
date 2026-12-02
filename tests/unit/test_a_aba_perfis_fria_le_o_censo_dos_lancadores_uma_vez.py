"""Na aba Perfis fria, a semeadura e o pacote dividem a leitura do censo (01/12/2026).

No piloto oculto (`--abre 10-perfis`), a primeira montagem lia o censo três vezes, em dois fios:
a semeadura (semear e reapontar) e o pacote (`jogos_de_janela`). A semeadura lê uma vez para os
dois passos, e o pacote que chega com a leitura no ar espera a mesma. No lar de mentira a leitura
dura poucos ms, as duas não se cruzam e o piloto conta duas; a régua força o cruzamento. A pedida
depois de outra terminar lê de novo: os atalhos de menu dos jogos seguem cada leitura.

MORDIDA: sem a leitura no ar ou sem o bloco da semeadura, o censo se lê mais de uma vez.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.profiles import loader

SONO_S = 1.0


@pytest.fixture
def leituras(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Um lar vazio, a semeadura e o caderno frios, e a leitura de verdade anotada por fio."""
    for var, rel in (("HOME", ""), ("XDG_CONFIG_HOME", ".config"),
                     ("XDG_DATA_HOME", ".local/share"), ("XDG_STATE_HOME", ".local/state")):
        (tmp_path / rel).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(tmp_path / rel))
    perfis = tmp_path / "perfis"
    perfis.mkdir()
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: perfis)
    monkeypatch.setattr(loader, "_maybe_seed_presets", lambda: None)
    monkeypatch.setattr(loader, "_assinatura_da_biblioteca_vista", None)
    monkeypatch.setattr(jogos_locais, "_NOMES_DAS_JANELAS", None)
    anotadas: list[str] = []
    real = censo._ler_as_chaves_de_janela

    def ler(lar: Path | None) -> tuple[list[tuple[str, censo.JogoDoLancador]], bool]:
        anotadas.append(threading.current_thread().name)
        time.sleep(SONO_S)
        return real(lar)

    monkeypatch.setattr(censo, "_ler_as_chaves_de_janela", ler)
    return anotadas


def test_a_semeadura_e_o_pacote_da_aba_fria_leem_o_censo_uma_vez(leituras: list[str]) -> None:
    """Os três chamadores da primeira montagem, em dois fios, fazem uma leitura só."""
    semeadura = threading.Thread(
        target=loader._semear_os_jogos_se_a_biblioteca_mudou, name="semeadura-da-regua")
    semeadura.start()
    jogos_locais.jogos_de_janela()
    semeadura.join(timeout=10)
    assert not semeadura.is_alive()
    assert len(leituras) == 1, f"o censo se leu {len(leituras)} vezes: {leituras}"


def test_dentro_do_bloco_a_leitura_vale_uma_vez(leituras: list[str]) -> None:
    """No bloco da semeadura, a segunda pergunta usa a primeira leitura."""
    with censo.uma_leitura_das_chaves_de_janela():
        censo.leitura_das_chaves_de_janela()
        censo.jogos_com_chave_de_janela()
    assert len(leituras) == 1


def test_a_leitura_pedida_depois_le_de_novo(leituras: list[str]) -> None:
    """Fora do bloco e sem leitura no ar, cada pergunta lê: os atalhos de menu seguem cada uma."""
    censo.leitura_das_chaves_de_janela()
    censo.leitura_das_chaves_de_janela()
    assert len(leituras) == 2


def test_quem_esperou_a_leitura_que_tropecou_le_de_novo(
        leituras: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """A leitura no ar que tropeçou não serve a quem esperava: ele lê a própria."""
    monkeypatch.setattr(censo, "_lida_inteira",
                        lambda _b: threading.current_thread().name != "dono-da-regua")
    dono = threading.Thread(target=censo.leitura_das_chaves_de_janela, name="dono-da-regua")
    dono.start()
    time.sleep(SONO_S / 4)
    assert censo.leitura_das_chaves_de_janela()[1] is True
    dono.join(timeout=10)
    assert leituras == ["dono-da-regua", threading.current_thread().name]
