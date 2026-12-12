from __future__ import annotations


import pytest

from hefesto_dualsense4unix.app.actions.trigger_specs import (
    PRESETS,
    PRESETS_ANTIGOS,
    TriggerPresetSpec,
    preset_to_positional_params,
)
from hefesto_dualsense4unix.app.draft_config import DraftConfig
from hefesto_dualsense4unix.core.trigger_effects import build_from_name
from hefesto_dualsense4unix.profiles.schema import (
    MatchCriteria,
    Profile,
    TriggerConfig,
    TriggersConfig,
)


def _perfil_com_trigger(left: TriggerConfig) -> Profile:
    return Profile(
        name="teste-z4-conversor",
        match=MatchCriteria(window_class=["steam_app_0"]),
        priority=1,
        triggers=TriggersConfig(left=left, right=TriggerConfig(mode="Off", params=[])),
    )


def _params_para_disco(nome_preset: str, flat: list[int]) -> list[int] | list[list[int]]:
    if nome_preset == "MultiPositionFeedback":
        return [[v] for v in flat]
    if nome_preset == "MultiPositionVibration":
        return [[v] for v in flat[1:]]
    return flat


class TestOsDezenoveModosEntramEVoltam:
    @pytest.mark.parametrize(
        "spec", (*PRESETS, *PRESETS_ANTIGOS),
        ids=[s.name for s in (*PRESETS, *PRESETS_ANTIGOS)],
    )
    def test_o_modo_sobrevive_ao_ciclo_do_conversor(self, spec: TriggerPresetSpec) -> None:
        valores = {p.name: p.default for p in spec.params}
        flat = preset_to_positional_params(spec, valores)
        params_disco = _params_para_disco(spec.name, flat)

        perfil = _perfil_com_trigger(TriggerConfig(mode=spec.name, params=params_disco))
        draft = DraftConfig.from_profile(perfil)
        relido = draft.to_profile(perfil.name, priority=perfil.priority)

        antes = build_from_name(spec.name, params_disco)
        depois = build_from_name(relido.triggers.left.mode, relido.triggers.left.params)
        assert antes == depois, (
            f"{spec.name}: o efeito do gatilho mudou no ciclo — "
            f"antes={antes!r} depois={depois!r}"
        )

    def test_a_lista_tem_dezenove_hoje(self) -> None:
        assert (len(PRESETS), len(PRESETS_ANTIGOS)) == (11, 8), (
            f"trigger_specs tem {len(PRESETS)} modos na tela e {len(PRESETS_ANTIGOS)} chaves "
            "antigas — a sprint dos acionamentos fixou 11 e 8"
        )
