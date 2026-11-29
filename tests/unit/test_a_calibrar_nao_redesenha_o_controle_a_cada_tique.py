"""A Calibrar não redesenha o controle a cada tique (sprint
A-CALIBRAR-NAO-REDESENHA-O-CONTROLE-A-CADA-TIQUE-01).

O pacote da janela «Calibrar giroscópio» roda no fio da janela a cada 100 ms. Medido em 19/11/2026
em lar de mentira: 18 a 19 ms com 4 controles, porque `calibrar._svg` refazia `monta.svg` do zero
por cartão e por tique, e `calibrar._pecas` relia e interpretava o CSV das peças por controle.

A cura é na origem: `monta.svg` é função pura de argumentos imutáveis e guarda o resultado;
`calibrar._pecas` lê o CSV uma vez. A prova roda o pacote de verdade, dez tiques, quatro controles,
mesa parada, e conta quantas vezes o corpo de cada uma roda.
"""
from __future__ import annotations

import time
from typing import Any

import pytest

from hefesto_dualsense4unix.interface.pacotes import Contexto, PACOTES
from hefesto_dualsense4unix.interface.pacotes import a11_calibrar_sensores as a11

calibrar = a11.calibrar
monta = calibrar.monta
PAGINA = a11.PAGINA
CORES = ("cosmic-red", "nova-pink", "starlight-blue", "galactic-purple")
TIQUES = 10


def _mesa() -> list[dict[str, Any]]:
    return [{"pref": f"p{n}", "uniq": f"aa:bb:cc:00:00:0{n}", "jogador": n, "cor": CORES[n - 1]}
            for n in range(1, 5)]


def _ctx() -> Contexto:
    mesa = _mesa()
    return Contexto(state={}, mesa=mesa, conectados=[{"uniq": m["uniq"]} for m in mesa])


@pytest.fixture(autouse=True)
def _com_a_mira(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a11, "_TEM_A_MIRA", True)


def _zera() -> None:
    monta.svg.cache_clear()
    calibrar._pecas.cache_clear()
    a11._pecas_do_mapa.cache_clear()


def _dez_tiques() -> list[Any]:
    ctx = _ctx()
    return [PACOTES[PAGINA](ctx) for _ in range(TIQUES)]


def test_dez_tiques_com_quatro_controles_desenham_quatro_vezes_e_leem_o_csv_uma(
        monkeypatch: pytest.MonkeyPatch) -> None:
    _zera()
    aberturas: list[str] = []
    original = calibrar.ler_arquivo_do_repo

    def conta(caminho: str, *a: Any, **k: Any) -> Any:
        if caminho.endswith("pecas-do-dualsense.csv"):
            aberturas.append(caminho)
        return original(caminho, *a, **k)

    monkeypatch.setattr(calibrar, "ler_arquivo_do_repo", conta)
    pacotes = _dez_tiques()
    assert monta.svg.cache_info().misses == 4, (
        f"o corpo de monta.svg rodou {monta.svg.cache_info().misses} vezes em {TIQUES} tiques "
        f"com 4 controles (esperado 4, um por cor)")
    assert len(aberturas) == 1, f"o CSV das peças abriu {len(aberturas)} vezes (esperado 1)"
    assert pacotes[0] == pacotes[-1]


def test_o_desenho_guardado_e_igual_byte_a_byte_ao_refeito() -> None:
    _zera()
    guardado = monta.svg("cal-p1", "cosmic-red", lampadas=False)
    de_novo = monta.svg("cal-p1", "cosmic-red", lampadas=False)
    monta.svg.cache_clear()
    refeito = monta.svg("cal-p1", "cosmic-red", lampadas=False)
    assert guardado == de_novo == refeito
    assert monta.svg.cache_info().misses == 1


def test_o_pedido_contraditorio_continua_parando_e_nao_fica_guardado() -> None:
    _zera()
    for _ in range(2):
        with pytest.raises(SystemExit):
            monta.svg("cal-p1", "cosmic-red", jogador=1, lampadas=False)


def test_o_pacote_com_quatro_controles_custa_menos_de_tres_ms_de_mediana() -> None:
    _zera()
    ctx = _ctx()
    PACOTES[PAGINA](ctx)
    tempos = []
    for _ in range(30):
        t = time.perf_counter()
        PACOTES[PAGINA](ctx)
        tempos.append((time.perf_counter() - t) * 1000)
    tempos.sort()
    mediana = tempos[len(tempos) // 2]
    assert mediana < 3.0, f"mediana {mediana:.2f} ms com 4 controles"
