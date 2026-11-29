"""Os três fios de fora passam pelo dono dos fios (sprint
OS-TRES-FIOS-DE-FORA-PASSAM-PELO-DONO-DOS-FIOS-01).

Três fios da interface nasciam por `threading.Thread` direto: a leitura da cor (`mesa_viva`), o
diário da janela (`abrir`) e o padrão em teste (`a05_vibracao`). Escapavam do registro que a fixture
de `tests/conftest.py` junta ao fim de cada teste (O-FIO-DE-FUNDO-NAO-SOBREVIVE-AO-TESTE-01).

Cada um monta o próprio `Thread` (o nome com o endereço segue mascarado, e a régua 4 o lê assim)
e o registra em `registro_dos_fios`, que `pacotes/fios.py` também usa. A prova solta cada um,
pergunta ao registro e à fixture se o veem e o espera. Mordida: sem o `registrar` de um deles,
o teste dele reprova com o nome do fio.
"""
from __future__ import annotations

import io
import threading
import time
from typing import Any

import pytest

from hefesto_dualsense4unix.core.formas_do_endereco import mascarar
from hefesto_dualsense4unix.daemon.subsystems.padroes_de_vibracao import AMBOS, PADROES
from hefesto_dualsense4unix.interface import abrir, mesa_viva, pacotes, registro_dos_fios
from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05
from hefesto_dualsense4unix.interface.pacotes import fios
from tests import conftest

UNIQ = "02:fe:00:12:34:02"


class _Ponte:
    def rumble_set_checked(self, weak: int, strong: int, uniq: str | None = None
                           ) -> tuple[bool, str | None]:
        return True, None

    def rumble_stop(self, uniq: str | None = None) -> bool:
        return True

    def rumble_passthrough(self, enabled: bool = True, uniq: str | None = None) -> bool:
        return True

    def haptica_testar(self, uniq: str, ligado: bool) -> tuple[bool, dict[str, Any] | None]:
        return True, {"status": "ok"}


def _ctx() -> pacotes.Contexto:
    mesa = [{"uniq": UNIQ, "pref": "p2", "jogador": 2, "nome": "Prova", "cor": "",
             "transporte": "usb", "via": "usb", "alvo": True, "mascara": "dualsense"}]
    conectados = [{"uniq": UNIQ, "connected": True, "player": 2, "transport": "usb", "index": 1}]
    return pacotes.Contexto(state={"controllers": conectados, "rumble_motor_pct_padrao": 100},
                            mesa=mesa, conectados=conectados, estados={}, externos=[])


def _nomes(lista: list[threading.Thread]) -> set[str]:
    return {fio.name for fio in lista}


def _os_dois_veem(nome: str) -> None:
    assert nome in _nomes(registro_dos_fios.vivos()), (
        f"o registro não vê o fio {nome!r}: {sorted(_nomes(registro_dos_fios.vivos()))}")
    assert nome in _nomes(conftest._fios_da_interface_vivos()), (
        f"a fixture dos fios não vê o fio {nome!r}")
    assert nome in _nomes(fios.vivos()), f"`fios.vivos` não vê o fio {nome!r}"


def test_a_leitura_da_cor_passa_pelo_dono() -> None:
    solta = threading.Event()
    leitor = mesa_viva.LeitorDeCor(leitor=lambda _uniq: solta.wait(5))
    nome = mascarar(f"cor-{UNIQ}")
    try:
        leitor.disparar([{"uniq": UNIQ, "transport": "usb"}])
        _os_dois_veem(nome)
    finally:
        solta.set()
        for fio in [f for f in registro_dos_fios.vivos() if f.name == nome]:
            fio.join(5)
    assert nome not in _nomes(registro_dos_fios.vivos())


def test_o_diario_da_janela_passa_pelo_dono() -> None:
    fila = abrir._FilaDoDiario(io.BytesIO())
    try:
        _os_dois_veem("diario-da-janela")
    finally:
        fila.close()
        for fio in [f for f in registro_dos_fios.vivos() if f.name == "diario-da-janela"]:
            fio.join(5)
    assert "diario-da-janela" not in _nomes(registro_dos_fios.vivos())


def test_o_padrao_em_teste_passa_pelo_dono() -> None:
    ponte: Any = _Ponte()
    nome = mascarar(f"padrao-em-teste-{UNIQ}")
    padrao = next(iter(PADROES))
    a05.parar_o_teste()
    try:
        a05._repetir_o_padrao(_ctx(), ponte, UNIQ, padrao, AMBOS)
        _os_dois_veem(nome)
    finally:
        a05.parar_o_teste()
    limite = time.monotonic() + 5
    while nome in _nomes(registro_dos_fios.vivos()) and time.monotonic() < limite:
        time.sleep(0.02)
    assert nome not in _nomes(registro_dos_fios.vivos())


@pytest.mark.parametrize("nome", ["cor-", "padrao-em-teste-"])
def test_o_nome_dos_dois_fios_com_endereco_segue_mascarado(nome: str) -> None:
    assert mascarar(f"{nome}{UNIQ}") != f"{nome}{UNIQ}"
