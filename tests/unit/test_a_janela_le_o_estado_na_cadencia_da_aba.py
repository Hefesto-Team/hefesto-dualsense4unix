"""A janela lê o estado na cadência da aba (A-JANELA-LE-O-ESTADO-NA-CADENCIA-DA-ABA-01).

A aba viva lê a cada tique nominal e monta a cada estado novo; a outra, no tique lento, e o gesto
que volta lê já. O piloto oculto corre a 05 parada e a 03 com os analógicos andando: a medida dura
`TIQUES_DA_MEDIDA` passos, as leituras contam por tique nominal (`TIQUE_MS`), as montagens da 03
por tique decidido, até juntar as decisões. A mordida: sem o `definir_intervalo` do `_tique`, a 05
lê a cada tique nominal e reprova; a carga da aba viva pedida só no tique lento reprova a 03. A
história: docs/research/o-porque-dos-modulos.md.
"""
from __future__ import annotations

import pathlib
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

from tests.unit.janela_aberta_comum import (
    _correr,
    _fase,
    _nominal_s,
    _sem_fome,
    _teto_da_fase_s,
    publicar_as_de_hoje,
)

TIQUES_DA_MEDIDA = 80

TETO_SEM_O_APARELHO_VIVO = 0.35

PISO_COM_O_APARELHO_VIVO = 0.6

MINIMO_DE_DECIDIDOS = TIQUES_DA_MEDIDA // 4


@pytest.fixture(scope="module")
def publicado_de_hoje(tmp_path_factory: pytest.TempPathFactory) -> pathlib.Path:
    return publicar_as_de_hoje(tmp_path_factory)


def _medir(publicado: pathlib.Path, pagina: str, decisoes: int = 0,
           anda: str = "") -> SimpleNamespace:
    montagens = [0]
    decididos = [0]

    def ajuste(mp: pytest.MonkeyPatch, hv: Any) -> None:
        original = hv._a_carga_na_hora
        devida = hv.a_carga_e_devida

        def contar(*a: Any, **k: Any) -> Any:
            montagens[0] += 1
            return original(*a, **k)

        def decidir(*a: Any, **k: Any) -> bool:
            decididos[0] += 1
            return bool(devida(*a, **k))

        mp.setattr(hv, "_a_carga_na_hora", contar)
        mp.setattr(hv, "a_carga_e_devida", decidir)

    def roteiro(fora: Any, _piloto: Any, _t: float) -> bool:
        if "de" not in fora.marcos:
            fora.marcos["de"] = time.monotonic()
            fora.marcos["montagens"] = montagens[0]
            fora.marcos["decididos"] = decididos[0]
        teto = _teto_da_fase_s(fora, TIQUES_DA_MEDIDA)
        if not _fase(fora, "medida", fora.marcos["de"], TIQUES_DA_MEDIDA, teto, pelo_passo=True):
            return True
        poucas = decididos[0] - fora.marcos["decididos"] < decisoes
        return poucas and time.monotonic() - fora.marcos["de"] < 2 * teto

    fora = _correr(publicado, pagina, 2, roteiro, ajuste=ajuste, anda=anda)
    _sem_fome(fora, "medida")
    passos = [x for x in fora.no_passo if fora.marcos["de"] <= x.t <= fora.drenando]
    tiques = max(1.0, (passos[-1].t - passos[0].t) / _nominal_s(1, fora))
    feitas = montagens[0] - fora.marcos["montagens"]
    decidiu = decididos[0] - fora.marcos["decididos"]
    assert decidiu >= decisoes, (
        f"o piloto decidiu {decidiu} carga(s) no dobro do teto da fase (os outros tiques, pulados "
        "pela pintura no ar ou pelo custo): o laço andou devagar demais para medir a cadência")
    return SimpleNamespace(
        tiques=round(tiques), decididos=decidiu,
        leituras=(passos[-1].leituras - passos[0].leituras) / tiques,
        montagens=feitas / tiques, montagens_por_decidido=feitas / max(decidiu, 1),
        pedido=fora.estado.pedidos[-1] if fora.estado.pedidos else None)


def test_a_aba_sem_o_aparelho_vivo_le_e_monta_no_tique_lento(
        publicado_de_hoje: pathlib.Path) -> None:
    m = _medir(publicado_de_hoje, "05-vibracao.html")
    assert m.leituras <= TETO_SEM_O_APARELHO_VIVO, (
        f"a 05 leu o serviço {m.leituras:.2f} vez(es) por tique nominal em {m.tiques}: a aba "
        f"sem o aparelho vivo lê no tique lento")
    assert m.montagens <= TETO_SEM_O_APARELHO_VIVO, (
        f"a 05 montou o pacote {m.montagens:.2f} vez(es) por tique nominal em {m.tiques}")
    assert m.pedido == {"entradas": False, "saude": True, "contadores": False}, (
        f"a 05 pediu {m.pedido} ao serviço (O-ESTADO-QUE-A-ABA-PEDE-01): sem entradas, com a "
        "saúde, sem os contadores")


def test_a_aba_com_o_aparelho_vivo_le_a_cada_tique(publicado_de_hoje: pathlib.Path) -> None:
    m = _medir(publicado_de_hoje, "03-gatilhos.html", decisoes=MINIMO_DE_DECIDIDOS,
               anda="analogico")
    assert m.leituras >= PISO_COM_O_APARELHO_VIVO, (
        f"a 03 leu o serviço {m.leituras:.2f} vez(es) por tique nominal: o medidor do gatilho "
        "é vivo")
    assert m.montagens_por_decidido >= PISO_COM_O_APARELHO_VIVO, (
        f"a 03 montou {m.montagens_por_decidido:.2f} vez(es) por tique decidido "
        f"({m.decididos} decididos): a aba viva pede a carga a cada estado novo")
    assert m.pedido == {"entradas": True, "saude": False, "contadores": False}, (
        f"a 03 pediu {m.pedido} ao serviço (O-ESTADO-QUE-A-ABA-PEDE-01): as entradas, sem a "
        "saúde, sem os contadores")


def _leitor(hv: Any, intervalo: float) -> tuple[Any, list[float]]:
    lidas: list[float] = []
    primeira = threading.Event()

    def ler() -> dict[str, Any]:
        lidas.append(time.monotonic())
        primeira.set()
        return {}

    leitor = hv.LeitorDoEstado(ler, intervalo=intervalo, declarar_foco=lambda _a: None)
    leitor.comecar()
    assert primeira.wait(5), "o fio não leu"
    return leitor, lidas


def _esperar(condicao: Any) -> bool:
    fim = time.monotonic() + 5
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.01)
    return False


def test_a_cadencia_mais_curta_e_o_gesto_que_volta_leem_ja() -> None:
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    leitor, lidas = _leitor(hv, 30.0)
    try:
        leitor.ler_ja()
        assert _esperar(lambda: len(lidas) >= 2), "o gesto que voltou não fez o fio ler já"
        leitor.definir_intervalo(0.05)
        assert _esperar(lambda: len(lidas) >= 6), "a cadência curta não valeu"
        leitor.definir_intervalo(30.0)
        assert leitor.intervalo() == 30.0
        antes = len(lidas)
        time.sleep(0.3)
        assert len(lidas) - antes <= 2, "a cadência longa seguiu lendo depressa"
    finally:
        leitor.parar()


def test_a_navegacao_interna_na_frente_anda_a_cada_tique() -> None:
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    piloto = object.__new__(hv.Piloto)
    piloto.pagina = "05-vibracao.html"
    piloto._estado_vivo = SimpleNamespace(ativa=lambda: True)
    ligada = {"navegacao": {"interna_ligada": True}}
    assert hv.a_aba_mostra_o_aparelho_vivo(piloto, ligada)
    assert not hv.a_aba_mostra_o_aparelho_vivo(piloto, {})
    piloto._estado_vivo = SimpleNamespace(ativa=lambda: False)
    assert not hv.a_aba_mostra_o_aparelho_vivo(piloto, ligada)
    piloto.pagina = "03-gatilhos.html"
    assert hv.a_aba_mostra_o_aparelho_vivo(piloto, {})
