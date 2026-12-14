from itertools import pairwise

from hefesto_dualsense4unix.integrations import haptica_do_cabo as hc
from hefesto_dualsense4unix.profiles.schema import HAPTICA_PCT_MAX, fator_da_haptica


def _volume(pct: int) -> float:
    return float(hc.volume_dos_motores(fator_da_haptica(pct)))


def test_de_zero_a_cem_o_volume_do_cabo_sobe_sem_patamar_e_para_em_um():
    volumes = [_volume(pct) for pct in range(HAPTICA_PCT_MAX + 1)]
    assert all(a < b for a, b in pairwise(volumes))
    assert volumes[0] == 0.0
    assert volumes[-1] == 1.0
    assert _volume(75) == 0.75


def test_acima_da_tela_o_no_nao_passa_de_cem():
    assert hc.volume_dos_motores(fator_da_haptica(HAPTICA_PCT_MAX) * 3) == "1.0000"
    assert hc.volume_dos_motores(-3) == "0.0000"


def test_o_bruto_do_no_nunca_passa_do_normal():
    assert hc.bruto_do_fator(1.7) == hc.VOLUME_NORMAL
    assert hc.bruto_do_fator(1.0) == hc.VOLUME_NORMAL
    assert 0 < hc.bruto_do_fator(0.5) < hc.VOLUME_NORMAL
    assert hc.bruto_do_fator(0) == 0
