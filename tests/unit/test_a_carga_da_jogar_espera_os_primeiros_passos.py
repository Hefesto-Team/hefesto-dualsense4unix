"""A carga do tique da Jogar sai sem controle enquanto a seção dos Primeiros passos está na tela.

`hefesto_vivo._a_carga_na_hora` pergunta ao `pacotes.contexto_da_aba` antes do pacote, da fita e
dos lugares vazios: com a marca do «Fazer depois» e as entradas por medir, nada do controle chega à
página; com as entradas medidas, o controle volta. Mordida: tirar a pergunta do
`_a_carga_na_hora` deixa o controle na carga com a seção na tela.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.integrations import registro_da_instalacao as rdi
from hefesto_dualsense4unix.interface import hefesto_vivo, mesa_viva, pacotes
from hefesto_dualsense4unix.interface.pacotes import a01_jogar as jogar
from hefesto_dualsense4unix.interface.pacotes import primeiros_passos as pp

UNIQ = "aa:bb:cc:00:00:01"


@pytest.fixture(autouse=True)
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setattr(rdi, "boot_de_agora", lambda raiz=None: "boot-a")
    return casa


def _carga() -> dict[str, object]:
    controle = {"index": 0, "connected": True, "transport": "usb", "is_primary": True,
                "uniq": UNIQ, "player": 1, "player_slot": 1, "battery_pct": 80}
    state = {"active_profile": "Padrão", "controllers": [controle]}
    mesa = mesa_viva.mesa_do_estado(state, {})
    ctx = pacotes.Contexto(state=state, mesa=mesa, conectados=[controle], estados={},
                           externos=[])
    carga = hefesto_vivo._a_carga_na_hora(jogar.PAGINA, ctx, {UNIQ: mesa[0]["pref"]})
    assert carga is not None
    return carga


def test_com_a_secao_na_tela_o_controle_nao_chega_a_jogar() -> None:
    pp.gravar_a_marca(pp.Marca(faixa=True))
    carga = _carga()
    assert carga["ocupados"] == [] and carga["vazios"] == ["p1", "p2", "p3", "p4"]
    assert UNIQ not in json.dumps(carga, default=str)
    assert carga["mesa"][jogar.CAMPO_DOS_PRIMEIROS_PASSOS] == jogar.PRIMEIROS_PASSOS_FALTANDO


def test_com_as_entradas_medidas_o_controle_volta() -> None:
    pp.gravar_a_marca(pp.Marca(faixa=True, entradas=True))
    carga = _carga()
    assert carga["ocupados"] == ["p1"]
    assert carga["mesa"][jogar.CAMPO_DOS_PRIMEIROS_PASSOS] == jogar.PRIMEIROS_PASSOS_PRONTOS
