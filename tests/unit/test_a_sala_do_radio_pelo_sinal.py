"""A sala do rádio da 08 relê o BlueZ, a máquina, o Wi-Fi e as quedas pelo sinal, não pelo relógio.

Medido em 06/12/2026 (interface-08): 1.562 linhas `[08 lento]`, a parte «rádio» com 254 ms de parede
contra 21 ms de CPU, e cada leitura em fundo soltando um fio novo no seu prazo (o BlueZ a cada 3 s,
a máquina a cada 5 s, o Wi-Fi a cada 10 s). A linha `[08 lento]` agora diz as subpartes do rádio.

MORDIDAS: o BlueZ de volta aos 3 s relê sem sinal; a máquina de volta aos 5 s relê sem o arquivo
mudar; o Wi-Fi de volta aos 10 s relê dentro do minuto; a linha sem as subpartes não diz quem pesa.
"""
from __future__ import annotations

import inspect
import time
import types
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import bluez_dbus
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from hefesto_dualsense4unix.interface.pacotes import em_fundo


class _Relogio:
    def __init__(self) -> None:
        self.agora = 5000.0

    def __call__(self) -> float:
        return self.agora


@pytest.fixture
def relogio(monkeypatch: pytest.MonkeyPatch) -> _Relogio:
    """O fundo lido na hora, com o relógio na mão, e o cache limpo."""
    r = _Relogio()
    falso = types.SimpleNamespace(
        **{n: getattr(time, n) for n in dir(time) if not n.startswith("_")})
    falso.monotonic = r
    monkeypatch.setattr(em_fundo, "time", falso)
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "_GERACAO", {})
    monkeypatch.setattr(em_fundo, "_MUDANCAS_VISTAS", [None])
    monkeypatch.setattr(a08, "_SELO_DA_MAQUINA", [None])
    return r


def _cem_tiques(relogio: _Relogio, pergunta: Any) -> None:
    for _ in range(100):
        pergunta()
        relogio.agora += 0.1


def test_o_bluez_se_rele_so_quando_a_foto_do_dono_muda(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch,
) -> None:
    mudancas = {"n": 7}
    lidas: list[int] = []
    monkeypatch.setattr(bluez_dbus, "mudancas_do_dono", lambda: mudancas["n"])
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: lidas.append(1) or ((), ()))
    _cem_tiques(relogio, em_fundo.o_bluez)
    assert len(lidas) == 1, f"{len(lidas)} leituras do BlueZ em 10 s sem sinal"
    mudancas["n"] += 1
    _cem_tiques(relogio, em_fundo.o_bluez)
    assert len(lidas) == 2


def test_sem_o_dono_vivo_o_bluez_segue_nos_3_s(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lidas: list[int] = []
    monkeypatch.setattr(bluez_dbus, "mudancas_do_dono", lambda: None)
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: lidas.append(1) or ((), ()))
    _cem_tiques(relogio, em_fundo.o_bluez)
    assert len(lidas) == 4


def test_o_sinal_aplicado_muda_a_foto_do_dono() -> None:
    dono = bluez_dbus.DonoVivo(types.SimpleNamespace(e_do_sistema=False))  # type: ignore[arg-type]
    antes = dono.mudancas
    dono._ao_sinal(bluez_dbus.Sinal(tipo="mudou", caminho="/org/bluez/hci0/dev_AA_BB_CC_00_00_01",
                                    interface=bluez_dbus.APARELHO, mudadas={"RSSI": -60}))
    assert dono.mudancas == antes + 1


def test_a_maquina_se_rele_so_quando_o_arquivo_muda(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    arquivo = tmp_path / "maquina.json"
    arquivo.write_text("{}")
    lidas: list[int] = []
    monkeypatch.setattr("hefesto_dualsense4unix.utils.maquina.caminho_da_maquina", lambda: arquivo)
    monkeypatch.setattr(a08, "_ler_a_maquina", lambda: lidas.append(1) or (None, {}))
    _cem_tiques(relogio, a08._a_maquina_pelo_selo)
    assert len(lidas) == 1, f"{len(lidas)} leituras da máquina em 10 s sem o arquivo mudar"
    arquivo.write_text('{"versao": 1}')
    a08._a_maquina_pelo_selo()
    assert len(lidas) == 2


def test_o_wifi_e_as_quedas_na_rede_de_um_minuto(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lidas: list[str] = []

    def ler(chave: str) -> Any:
        return em_fundo.em_fundo(chave, lambda: lidas.append(chave) or [], a08.REDE_DO_WIFI_S)

    _cem_tiques(relogio, lambda: (ler("wifi"), ler("wifi-quedas")))
    assert lidas == ["wifi", "wifi-quedas"]
    assert a08.REDE_DO_WIFI_S == 60.0
    fonte = inspect.getsource(a08.cena_do_radio)
    assert '"wifi", _ler_o_wifi, REDE_DO_WIFI_S' in fonte, "o Wi-Fi da cena saiu da rede de 60 s"
    assert "_ler_as_quedas,\n" in fonte and fonte.count("REDE_DO_WIFI_S") == 2, (
        "as quedas da cena saíram da rede de 60 s")


def test_a_linha_do_08_lento_diz_as_subpartes_do_radio() -> None:
    medida = a08._MedidaDoTique()
    medida.total = 300.0
    medida.partes = {"rádio": 250.0, "cena": 240.0, "bluez": 200.0, "seção": 9.0}
    linha = medida.linha()
    assert "rádio 250" in linha and "(rádio: cena 240 · bluez 200 · seção 9)" in linha
    assert "resto 50" in linha


def test_a_cena_mede_dentro_do_tique_que_monta_o_pacote() -> None:
    assert isinstance(a08._a_medida(), a08._SemMedida)
    with a08._MedidaDoTique() as medida:
        assert a08._a_medida() is medida
        with a08._a_medida().parte("bluez"):
            time.sleep(0.002)
    assert medida.partes.get("bluez", 0.0) > 0.0
    assert isinstance(a08._a_medida(), a08._SemMedida)
