"""A frase e o rótulo de cada modo de gatilho têm UM dono: `trigger_specs.PRESETS` (01/12/2026)."""

from __future__ import annotations


def test_a_frase_e_o_rotulo_de_cada_modo_de_gatilho_vem_do_spec() -> None:
    from hefesto_dualsense4unix.app.actions.trigger_specs import PRESETS
    from hefesto_dualsense4unix.interface.pacotes import a03_gatilhos as a03

    assert len(PRESETS) == 11
    for preset in PRESETS:
        assert preset.description, preset.name
        assert a03.descricao_do_modo(preset.name) == preset.description
        assert a03._rotulo_do_modo(preset.name) == preset.label


def test_o_nenhum_efeito_do_gatilho_diz_o_travessao_no_spec() -> None:
    from hefesto_dualsense4unix.app.actions.trigger_specs import get_spec
    from hefesto_dualsense4unix.profiles import sem_efeito

    assert get_spec("Off").label == sem_efeito.ROTULO == "—"
