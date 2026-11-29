"""O Som no corpo sai limpo e obedece o Sensor háptico.

O-SOM-NO-CORPO-SAI-LIMPO-E-OBEDECE-O-SENSOR-HAPTICO-01.

O som de mentira do jogo vai pelo ``Passo`` do produto até o ``TocadorDoRumble`` de cada um dos
quatro controles, e daí pelas duas vias: no cabo, o volume do laço que o
``AltoFalanteSubsystem._ganhos_das_rotas`` dá e a placa em s16; no rádio, o nó em s16 e o
``ConversorDeHaptica`` com o ganho que a ponte põe. O ganho é o ``GANHO`` de verdade, pela barra
de cada controle. Antes da cura o grave do jogo a -12 dBFS já ficava no teto, com a cauda de
50 Hz no lugar do som, e o pico saía o mesmo no 100 e no 75.

MORDIDAS:
- volte ``GANHO_DO_CORPO`` a ``4.0`` e ``test_o_grave_do_jogo_passa_limpo_em_toda_barra``
  reprova: o corpo vira a cauda e o teto;
- troque o ``alvo`` do ``TetoDoCorpo.passar`` por ``1.0`` e
  ``test_o_pico_cai_junto_com_a_barra_no_cabo_e_no_radio`` reprova: o 100 passa dos 70%;
- arranque a cura inteira (o teto pelo ganho de cada controle e o ganho de entrada 4) e
  ``test_o_pico_cai_junto_com_a_barra_no_cabo_e_no_radio`` reprova: o 100 e o 75 empatam.
"""
from __future__ import annotations

import math
from array import array
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon import state_store
from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO
from hefesto_dualsense4unix.daemon.subsystems import diario_do_corpo as dc
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.daemon.subsystems.alto_falante import AltoFalanteSubsystem
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as ep
from hefesto_dualsense4unix.integrations.haptica_bt import ConversorDeHaptica
from hefesto_dualsense4unix.profiles import formas_de_haptica as fh
from hefesto_dualsense4unix.profiles.schema import HAPTICA_FATOR_MAX

P = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(1, 5))
BARRAS = (100, 75, 38, 0)
MESAS = {
    "xbox": (tv.MODO_XBOX,) * 4,
    "dualsense": (tv.MODO_DUALSENSE,) * 4,
    "misturada": (tv.MODO_DUALSENSE, tv.MODO_XBOX, tv.MODO_XBOX, tv.MODO_DUALSENSE),
}
QUADROS_DO_TIQUE = fh.TAXA // ep.TIQUES_DO_TATO_POR_S
SEGUNDOS = 2.0
TETO_NO_TOPO = fh.FRACAO_DO_SUSTO * 1.0


def _pcm_do_jogo(dbfs: float, tipo: str) -> bytes:
    n = round(fh.TAXA * SEGUNDOS)
    t = np.arange(n) / fh.TAXA
    onda = np.sin(2.0 * math.pi * 80.0 * t)
    if tipo == "fala":
        onda = onda * (0.5 + 0.5 * np.sin(2.0 * math.pi * 1.3 * t)) ** 2
    onda = onda / np.abs(onda).max() * 10.0 ** (dbfs / 20.0)
    s16 = np.clip(np.round(onda * 32767), -32768, 32767).astype("<i2")
    return np.stack([s16, s16], axis=1).tobytes()


class _Via:
    """O ``tocar_o_corpo`` do alto-falante: cada controle no tocador do aparelho dele."""

    def __init__(self) -> None:
        self.tocadores = {u: ep.TocadorDoRumble(u, ganho_da_via=GANHO.fator) for u in P}
        for tocador in self.tocadores.values():
            tocador._garantir_o_fio = lambda: None

    def tocar_o_corpo(
        self, uniq: str, amostras: Any, lado: str = "centro", *, fonte: str = ""
    ) -> dc.DesfechoDoCorpo:
        self.tocadores[uniq].levar_o_corpo(amostras, lado, sink="s", dono=uniq, fonte=fonte)
        return dc.DesfechoDoCorpo(None)


def _tocar(
    monkeypatch: pytest.MonkeyPatch, pcm: bytes, barras: tuple[int, ...],
    modos: tuple[str, ...] = MESAS["xbox"],
) -> dict[str, np.ndarray]:
    """O bloco de quatro canais que cada tocador escreve no nó, em ``float64``."""
    barra_de = dict(zip(P, barras, strict=True))
    estado_de = {u: tv.EstadoDoCanal(modo=m, ha_jogo=True) for u, m in zip(P, modos, strict=True)}
    monkeypatch.setattr(GANHO, "pct", lambda uniq: barra_de.get(uniq, 0))
    monkeypatch.setattr(GANHO, "_teto_de", lambda _uniq: None)
    via = _Via()
    motor = tv.TatoVivo([])
    motor.escolhas = {norm_mac(u): fh.SOM_NO_CORPO for u in P}
    daemon = SimpleNamespace(_alto_falante_subsystem=via, store=state_store.StateStore())
    passo = tv.Passo(daemon, motor)
    passo.receita_vigente = tv.Receita(som_no_corpo_escolhido=True)
    blocos: dict[str, list[bytes]] = {u: [] for u in P}
    largura = QUADROS_DO_TIQUE * 4
    pendente = 0
    for de in range(0, len(pcm), largura):
        passo.alimentar_o_corpo(pcm[de:de + largura])
        passo._levar_o_corpo(passo.receita_vigente, P, estado_de.get)
        pendente += QUADROS_DO_TIQUE
        while pendente >= ep.QUADROS_POR_BLOCO:
            pendente -= ep.QUADROS_POR_BLOCO
            for uniq, tocador in via.tocadores.items():
                blocos[uniq].append(tocador.proximo_bloco((0, 0), (0, 0), 0))
    return {
        u: np.frombuffer(b"".join(b), dtype="<f4").reshape(-1, 4).astype(np.float64)
        for u, b in blocos.items()
    }


def _no_cabo(no: np.ndarray, uniq: str) -> np.ndarray:
    """A placa em s16: o laço multiplica os motores pelo ganho da rota do dono, e a placa corta."""
    ganho = AltoFalanteSubsystem._ganhos_das_rotas({"m": SimpleNamespace(dono=uniq)})["m"]
    return np.clip(np.round(no[:, 2:4] * ganho * 32767), -32768, 32767)


def _no_radio(no: np.ndarray, uniq: str) -> np.ndarray:
    """O nó em s16 e a ponte: o ``ConversorDeHaptica`` com o ganho de agora do controle."""
    s16 = np.clip(np.round(no * 32767), -32768, 32767).astype("<i2")
    conversor = ConversorDeHaptica(ganho=GANHO.fator(uniq))
    return np.frombuffer(b"".join(conversor.alimentar(s16.tobytes())), dtype=np.int8).astype(
        np.float64)


def _picos(saidas: dict[str, np.ndarray]) -> dict[str, tuple[float, float]]:
    return {
        u: (float(np.abs(_no_cabo(no, u)).max()) / 32767,
            float(np.abs(_no_radio(no, u)).max()) / 127)
        for u, no in saidas.items()
    }


@pytest.mark.parametrize("mesa", sorted(MESAS))
@pytest.mark.parametrize("giro", range(4))
@pytest.mark.parametrize("dbfs", [0.0, -6.0])
def test_o_pico_cai_junto_com_a_barra_no_cabo_e_no_radio(
        giro: int, dbfs: float, mesa: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-O-SOM-NO-CORPO-SEGUE-A-BARRA-INTEIRA: o pico do corpo é 70% no 100 e cai com a barra.

    Cada controle numa barra (100, 75, 38, 0), girando entre P1 e P4, no modo Xbox, no DualSense
    e na mesa misturada; o mesmo pico no cabo e no rádio, e o 0 cala.
    """
    barras = BARRAS[giro:] + BARRAS[:giro]
    picos = _picos(_tocar(monkeypatch, _pcm_do_jogo(dbfs, "seno"), barras, MESAS[mesa]))
    for uniq, barra in zip(P, barras, strict=True):
        esperado = TETO_NO_TOPO * barra / 100
        cabo, radio = picos[uniq]
        assert cabo == pytest.approx(esperado, abs=0.01), (uniq, barra, "cabo")
        assert radio == pytest.approx(esperado, abs=0.02), (uniq, barra, "rádio")
    por_barra = {b: picos[u][0] for u, b in zip(P, barras, strict=True)}
    assert por_barra[100] > por_barra[75] > por_barra[38] > por_barra[0] == 0.0


def test_nenhuma_amostra_bate_no_teto_do_int16_em_100_com_sinal_em_0_dbfs(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """No 100 e com o jogo em 0 dBFS, nem a placa, nem o nó, nem a ponte encostam no teto."""
    saidas = _tocar(monkeypatch, _pcm_do_jogo(0.0, "seno"), (100, 100, 100, 100))
    for uniq, no in saidas.items():
        assert int((np.abs(_no_cabo(no, uniq)) >= 32767).sum()) == 0, uniq
        assert float(np.abs(no).max()) < 1.0, uniq
        assert int((np.abs(_no_radio(no, uniq)) >= 127).sum()) == 0, uniq


def _desvio(saida: np.ndarray, referência: np.ndarray) -> float:
    """O quanto ``saida`` foge de ``referência`` na melhor escala (0 = a mesma onda)."""
    k = float(np.dot(saida, referência) / max(float(np.dot(referência, referência)), 1e-12))
    resto = float(np.sqrt(((saida - k * referência) ** 2).mean()))
    return resto / max(float(np.sqrt((saida ** 2).mean())), 1e-12)


@pytest.mark.parametrize("dbfs", [-12.0, -20.0])
def test_o_grave_do_jogo_passa_limpo_em_toda_barra(
        dbfs: float, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-O-SOM-NO-CORPO-SEGUE-A-BARRA-INTEIRA: o grave do jogo chega como o jogo mandou.

    Sem teto, sem cauda e na escala da barra: o que sai no cabo e no rádio é o grave filtrado vezes
    o fator.
    """
    pcm = _pcm_do_jogo(dbfs, "fala")
    referência = np.asarray(fh.FiltroDoCorpo().processar(pcm), dtype=np.float64)
    saidas = _tocar(monkeypatch, pcm, (100, 75, 38, 0))
    for uniq, barra in zip(P[:3], (100, 75, 38), strict=True):
        cabo = _no_cabo(saidas[uniq], uniq)[:, 0] / 32767
        ref = referência[:len(cabo)]
        assert _desvio(cabo, ref) < 0.02, (uniq, barra)
        fator = barra / 100 * HAPTICA_FATOR_MAX
        assert float(np.abs(cabo).max()) == pytest.approx(
            float(np.abs(ref).max()) * fator, rel=0.03), (uniq, barra)
        radio = float(np.abs(_no_radio(saidas[uniq], uniq)).max()) / 127
        assert radio == pytest.approx(float(np.abs(ref).max()) * fator, abs=0.02), (uniq, barra)


def test_o_teto_do_corpo_e_o_mesmo_em_toda_barra() -> None:
    """O teto antes do ganho não depende do controle: o ganho de cada um vem depois, na via."""
    assert fh.teto_do_susto() == pytest.approx(TETO_NO_TOPO / HAPTICA_FATOR_MAX)
    assert fh.TetoDoCorpo().teto == fh.teto_do_susto()


def _grave(nivel: float) -> array[float]:
    return array("f", [nivel * math.sin(2.0 * math.pi * 80 * i / fh.TAXA) for i in range(4800)])


def test_o_teto_age_so_no_que_grita() -> None:
    """Abaixo do teto o pedaço sai o mesmo; acima, sai no teto e a cauda arma."""
    baixo = fh.TetoDoCorpo()
    assert list(baixo.passar(_grave(0.3))) == pytest.approx(list(_grave(0.3)), abs=1e-6)
    assert not baixo.soltando
    alto = fh.TetoDoCorpo()
    saida = alto.passar(_grave(0.9))
    assert max(map(abs, saida)) <= alto.teto + 1e-6
    assert alto.soltando
