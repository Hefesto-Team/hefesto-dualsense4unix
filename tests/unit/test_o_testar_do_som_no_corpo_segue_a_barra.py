"""O Testar do Som no corpo segue a barra do Sensor háptico.

O-TESTAR-DO-SOM-NO-CORPO-SEGUE-A-BARRA-01.

O grave do teste vai pelo ``TocadorDoRumble`` de cada um dos quatro controles, com o limitador da
mistura e o ganho de verdade, e daí pelas duas vias: no cabo, o volume do laço e a placa em s16;
no rádio, o nó em s16 e o ``ConversorDeHaptica``. Antes da cura o grave nascia no
``TETO_DO_CORPO`` (0,7 antes do ganho), e o limitador o segurava em 0,9 da barra 65 até a 100.

MORDIDA:
- volte o grave do ``_grave_do_teste`` a ``formas_de_haptica.TETO_DO_CORPO`` e
  ``test_o_testar_do_som_no_corpo_cai_com_a_barra_no_cabo_e_no_radio`` reprova: o 100 e o 75
  empatam em 0,9.
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO
from hefesto_dualsense4unix.daemon.subsystems import alto_falante as af
from hefesto_dualsense4unix.daemon.subsystems.alto_falante import AltoFalanteSubsystem
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as ep
from hefesto_dualsense4unix.integrations.haptica_bt import ConversorDeHaptica
from hefesto_dualsense4unix.profiles import formas_de_haptica as fh

P = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(1, 5))
BARRAS = (100, 75, 38, 0)
BLOCOS = 40


def _testar(monkeypatch: pytest.MonkeyPatch, barras: tuple[int, ...]) -> dict[str, np.ndarray]:
    """O bloco de quatro canais que o tocador de cada controle escreve no nó com o teste em laço."""
    barra_de = dict(zip(P, barras, strict=True))
    monkeypatch.setattr(GANHO, "pct", lambda uniq: barra_de.get(uniq, 0))
    monkeypatch.setattr(GANHO, "_teto_de", lambda _uniq: None)
    saidas = {}
    for uniq in P:
        tocador = ep.TocadorDoRumble(uniq, ganho_da_via=GANHO.fator)
        tocador._garantir_o_fio = lambda: None
        tocador.tocar_em_laco(af._amostras_do_teste(fh.SOM_NO_CORPO), "centro", sink="s",
                              dono=uniq, forma=fh.SOM_NO_CORPO)
        blocos = [tocador.proximo_bloco((0, 0), (0, 0), 0) for _ in range(BLOCOS)]
        saidas[uniq] = np.frombuffer(b"".join(blocos), dtype="<f4").reshape(-1, 4).astype(
            np.float64)
    return saidas


def _pico_no_cabo(no: np.ndarray, uniq: str) -> float:
    ganho = AltoFalanteSubsystem._ganhos_das_rotas({"m": SimpleNamespace(dono=uniq)})["m"]
    return float(np.abs(np.clip(np.round(no[:, 2:4] * ganho * 32767), -32768, 32767)).max()) / 32767


def _pico_no_radio(no: np.ndarray, uniq: str) -> float:
    s16 = np.clip(np.round(no * 32767), -32768, 32767).astype("<i2")
    conversor = ConversorDeHaptica(ganho=GANHO.fator(uniq))
    saida = np.frombuffer(b"".join(conversor.alimentar(s16.tobytes())), dtype=np.int8)
    return float(np.abs(saida.astype(np.float64)).max()) / 127


@pytest.mark.parametrize("giro", range(4))
def test_o_testar_do_som_no_corpo_cai_com_a_barra_no_cabo_e_no_radio(
        giro: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """O teste sai no pico do susto do jogo, 70% no 100, e cai com a barra; o 0 cala.

    Cada controle numa barra (100, 75, 38, 0), girando entre P1 e P4, no cabo e no rádio.
    """
    barras = BARRAS[giro:] + BARRAS[:giro]
    saidas = _testar(monkeypatch, barras)
    picos = {}
    for uniq, barra in zip(P, barras, strict=True):
        esperado = fh.FRACAO_DO_SUSTO * barra / 100
        cabo, radio = _pico_no_cabo(saidas[uniq], uniq), _pico_no_radio(saidas[uniq], uniq)
        assert cabo == pytest.approx(esperado, abs=0.01), (uniq, barra, "cabo")
        assert radio == pytest.approx(esperado, abs=0.02), (uniq, barra, "rádio")
        picos[barra] = cabo
    assert picos[100] > picos[75] > picos[38] > picos[0] == 0.0
