import math
from array import array

from hefesto_dualsense4unix.integrations import haptica_bt as hb


def _onda(amplitude: int, ciclos: int, n: int = 480) -> bytes:
    return array(
        "h", (round(amplitude * math.sin(2 * math.pi * ciclos * i / n)) for i in range(n))
    ).tobytes()


def _amostras(pcm: bytes) -> list[int]:
    lidas = array("h")
    lidas.frombytes(pcm)
    return list(lidas)


def test_a_soma_baixa_sai_igual():
    saida = _amostras(hb.somar_com_saturacao(_onda(8000, 3), _onda(8000, 3)))
    esperado = [2 * v for v in _amostras(_onda(8000, 3))]
    assert saida == esperado


def test_duas_ondas_altas_nao_achatam_o_topo():
    saida = _amostras(hb.somar_com_saturacao(_onda(30000, 3), _onda(30000, 3)))
    no_teto = sum(1 for v in saida if abs(v) >= 32767)
    assert no_teto == 0
    assert max(saida) > 24000


def test_a_ordem_das_amostras_se_mantem():
    assert hb._com_joelho(40000) < hb._com_joelho(50000) <= 32767
    assert hb._com_joelho(-50000) == -hb._com_joelho(50000)
