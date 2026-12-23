from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field

from hefesto_dualsense4unix.core import limites_do_mouse as _lim
from hefesto_dualsense4unix.integrations import uinput_mouse as _mouse
from hefesto_dualsense4unix.profiles.schema import RUMBLE_CUSTOM_MULT_MAX, LedsConfig, ModoDaAba

if TYPE_CHECKING:
    from hefesto_dualsense4unix.profiles.schema import Profile


class TriggerDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    mode: str = "Off"
    params: tuple[int, ...] = ()
    params_aninhado_original: tuple[tuple[int, ...], ...] | None = None


class TriggersDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    left: TriggerDraft = Field(default_factory=TriggerDraft)
    right: TriggerDraft = Field(default_factory=TriggerDraft)


class LedsDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    lightbar_rgb: tuple[int, int, int] | None = (255, 128, 0)
    lightbar_brightness: int = Field(default=100, ge=0, le=100)
    player_leds: tuple[bool, bool, bool, bool, bool] = (False, False, False, False, False)
    mic_led: bool = False
    auto_player_colors: bool = True
    player_led_brightness: str = str(
        LedsConfig.model_fields["player_led_brightness"].default
    )


class RumbleDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    weak: int = Field(default=0, ge=0, le=255)
    strong: int = Field(default=0, ge=0, le=255)
    policy: Literal["economia", "balanceado", "max", "auto", "custom"] | None = None
    custom_mult: float | None = Field(default=None, ge=0.0, le=RUMBLE_CUSTOM_MULT_MAX)
    passthrough: bool = True
    modo: ModoDaAba | None = None


class MouseDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    enabled: bool = False
    speed: int = Field(
        default=_mouse.DEFAULT_MOUSE_SPEED, ge=_lim.MOUSE_SPEED_MIN, le=_lim.MOUSE_SPEED_MAX)
    scroll_speed: int = Field(
        default=_mouse.DEFAULT_SCROLL_SPEED, ge=_lim.SCROLL_SPEED_MIN, le=_lim.SCROLL_SPEED_MAX)
    dirty: bool = False
    in_profile: bool = False


class EmulationDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    xbox360_enabled: bool = False


class MicDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    button_toggles_system: bool | None = None
    volume: int | None = Field(default=None, ge=0, le=100)
    muted: bool | None = None
    gain: int | None = Field(default=None, ge=0, le=100)
    dirty: bool = False
    in_profile: bool = False


class SpeakerDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    volume: int | None = Field(default=None, ge=0, le=255)
    muted: bool = False
    rota: int | None = Field(default=None, ge=0, le=3)
    fonte: Literal["mix", "sfx"] | None = None
    volume_padrao: bool | None = None
    dirty: bool = False
    in_profile: bool = False


def _leds_config_to_draft(leds_cfg: Any) -> LedsDraft:
    rgb_raw = leds_cfg.lightbar
    brightness_raw = float(leds_cfg.lightbar_brightness)
    brightness_pct = max(0, min(100, round(brightness_raw * 100)))
    player = tuple(bool(b) for b in leds_cfg.player_leds)
    while len(player) < 5:
        player = (*player, False)
    player_5: tuple[bool, bool, bool, bool, bool] = (
        player[0], player[1], player[2], player[3], player[4]
    )
    from hefesto_dualsense4unix.core.led_control import cor_escolhida

    lida = cor_escolhida((int(rgb_raw[0]), int(rgb_raw[1]), int(rgb_raw[2])))
    return LedsDraft(
        lightbar_rgb=lida,
        lightbar_brightness=brightness_pct,
        player_leds=player_5,
        auto_player_colors=bool(getattr(leds_cfg, "auto_player_colors", True)),
        player_led_brightness=str(getattr(
            leds_cfg, "player_led_brightness",
            LedsConfig.model_fields["player_led_brightness"].default)),
    )


def _leds_draft_to_config(
    leds: LedsDraft,
    *,
    include_auto: bool = False,
    only_fields: set[str] | None = None,
) -> Any:
    from hefesto_dualsense4unix.profiles.schema import LedsConfig

    rgb = leds.lightbar_rgb
    kwargs: dict[str, Any] = {
        "player_leds": list(leds.player_leds),
        "lightbar_brightness": leds.lightbar_brightness / 100.0,
    }
    if rgb is not None:
        kwargs["lightbar"] = rgb
    if include_auto:
        kwargs["auto_player_colors"] = leds.auto_player_colors
        kwargs["player_led_brightness"] = leds.player_led_brightness
    if only_fields is not None:
        kwargs = {nome: val for nome, val in kwargs.items() if nome in only_fields}
    return LedsConfig(**kwargs)


def _trigger_params_para_draft(
    raw: list[int] | list[list[int]],
) -> tuple[tuple[int, ...], tuple[tuple[int, ...], ...] | None]:
    from hefesto_dualsense4unix.core.trigger_effects import _flatten_multi_position

    if raw and isinstance(raw[0], list):
        nested = tuple(tuple(int(v) for v in sub) for sub in raw)
        flat = tuple(_flatten_multi_position([list(sub) for sub in nested]))
        return flat, nested
    return tuple(int(v) for v in cast("list[int]", raw)), None


def _triggers_config_to_draft(cfg: Any) -> TriggersDraft:
    left_flat, left_nested = _trigger_params_para_draft(cfg.left.params)
    right_flat, right_nested = _trigger_params_para_draft(cfg.right.params)
    return TriggersDraft(
        left=TriggerDraft(
            mode=cfg.left.mode,
            params=left_flat,
            params_aninhado_original=left_nested,
        ),
        right=TriggerDraft(
            mode=cfg.right.mode,
            params=right_flat,
            params_aninhado_original=right_nested,
        ),
    )


def _override_vazio(override: Any) -> bool:
    campos = getattr(type(override), "model_fields", None)
    if not campos:
        return False
    return all(getattr(override, nome, None) is None for nome in campos)


def _trigger_params_para_disco(trigger: TriggerDraft) -> list[int] | list[list[int]]:
    from hefesto_dualsense4unix.core.trigger_effects import _flatten_multi_position

    original = trigger.params_aninhado_original
    if original is not None:
        flat_do_original = tuple(
            _flatten_multi_position([list(sub) for sub in original])
        )
        if flat_do_original == trigger.params:
            return [list(sub) for sub in original]
    return list(trigger.params)


def _triggers_draft_to_config(triggers: TriggersDraft) -> Any:
    from hefesto_dualsense4unix.profiles.schema import TriggerConfig, TriggersConfig

    return TriggersConfig(
        left=TriggerConfig(
            mode=triggers.left.mode,
            params=_trigger_params_para_disco(triggers.left),
        ),
        right=TriggerConfig(
            mode=triggers.right.mode,
            params=_trigger_params_para_disco(triggers.right),
        ),
    )


CAMPOS_QUE_O_RASCUNHO_SO_DEVOLVE = (
    "estilo", "receita_do_tato", "alvo", "evento", "nome_do_jogo",
    "escolhas_de_fabrica",
)

CAMPOS_DA_SECAO_QUE_O_RASCUNHO_SO_DEVOLVE: dict[str, tuple[str, ...]] = {
    "triggers": ("modo", "intensidade"),
    "leds": ("lightbar_para_o_numero", "modo", "efeito"),
    "mouse": ("point_and_click",),
}


class DraftConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    triggers: TriggersDraft = Field(default_factory=TriggersDraft)
    leds: LedsDraft = Field(default_factory=LedsDraft)
    rumble: RumbleDraft = Field(default_factory=RumbleDraft)
    mouse: MouseDraft = Field(default_factory=MouseDraft)
    emulation: EmulationDraft = Field(default_factory=EmulationDraft)
    mic: MicDraft = Field(default_factory=MicDraft)
    speaker: SpeakerDraft = Field(default_factory=SpeakerDraft)
    key_bindings: dict[str, list[str]] | None = None

    source_match: Any | None = None
    source_mode: Any | None = None
    source_suppress: bool = False
    source_priority: int | None = None
    mode_dirty: bool = False
    suppress_dirty: bool = False
    source_controllers: Any | None = None
    controllers_esvaziados_nesta_edicao: bool = False
    source_ponte: Any | None = None
    source_controles_modo: ModoDaAba | None = None
    source_button_actions: Any | None = None
    source_teclado_emulado: bool | None = None
    source_teclado_so_no_jogo: bool | None = None
    source_teclado_sempre: bool | None = None
    source_tabela_no_jogo: bool | None = None
    source_remapeamento: dict[str, str] | None = None
    source_movimento: Any | None = None
    source_ativacao: Any | None = None
    source_analogicos: Any | None = None
    source_cursor: Any | None = None
    source_so_devolve: dict[str, Any] = Field(default_factory=dict)
    source_secoes_so_devolve: dict[str, dict[str, Any]] = Field(default_factory=dict)

    source_name: str | None = None


    @classmethod
    def default(cls) -> DraftConfig:
        return cls()

    @classmethod
    def from_profile(cls, profile: Profile) -> DraftConfig:
        triggers = _triggers_config_to_draft(profile.triggers)
        leds = _leds_config_to_draft(profile.leds)

        rumble = RumbleDraft(
            policy=profile.rumble.policy,
            custom_mult=profile.rumble.custom_mult,
            passthrough=profile.rumble.passthrough,
            modo=profile.rumble.modo,
        )

        if profile.mouse is not None:
            mouse = MouseDraft(
                enabled=profile.mouse.enabled,
                speed=profile.mouse.speed,
                scroll_speed=profile.mouse.scroll_speed,
                dirty=False,
                in_profile=True,
            )
        else:
            mouse = MouseDraft()
        emulation = EmulationDraft()

        if profile.mic is not None:
            mic = MicDraft(
                button_toggles_system=profile.mic.button_toggles_system,
                volume=profile.mic.volume,
                muted=profile.mic.muted,
                gain=profile.mic.gain,
                dirty=False,
                in_profile=True,
            )
        else:
            mic = MicDraft()

        if profile.speaker is not None:
            speaker = SpeakerDraft(
                volume=profile.speaker.volume,
                muted=profile.speaker.muted,
                rota=getattr(profile.speaker, "rota", None),
                fonte=getattr(profile.speaker, "fonte", None),
                volume_padrao=getattr(profile.speaker, "volume_padrao", None),
                dirty=False,
                in_profile=True,
            )
        else:
            speaker = SpeakerDraft()

        return cls(
            triggers=triggers,
            leds=leds,
            rumble=rumble,
            mouse=mouse,
            mic=mic,
            speaker=speaker,
            emulation=emulation,
            key_bindings=profile.key_bindings,
            source_match=profile.match,
            source_mode=profile.mode,
            source_suppress=profile.suppress_desktop_emulation,
            source_priority=profile.priority,
            source_controllers=profile.controllers,
            source_ponte=profile.ponte,
            source_controles_modo=profile.controles_modo,
            source_button_actions=profile.button_actions,
            source_teclado_emulado=profile.teclado_emulado,
            source_teclado_so_no_jogo=profile.teclado_so_no_jogo,
            source_teclado_sempre=profile.teclado_sempre,
            source_tabela_no_jogo=profile.tabela_no_jogo,
            source_remapeamento=profile.remapeamento,
            source_movimento=profile.movimento,
            source_ativacao=profile.ativacao,
            source_analogicos=profile.analogicos,
            source_cursor=profile.cursor,
            source_secoes_so_devolve={
                secao: {
                    campo: getattr(getattr(profile, secao), campo)
                    for campo in campos
                    if getattr(getattr(profile, secao, None), campo, None) is not None
                }
                for secao, campos in CAMPOS_DA_SECAO_QUE_O_RASCUNHO_SO_DEVOLVE.items()
            },
            source_so_devolve={
                campo: getattr(profile, campo)
                for campo in CAMPOS_QUE_O_RASCUNHO_SO_DEVOLVE
                if getattr(profile, campo, None) is not None
            },
            source_name=profile.name,
        )

    def to_profile(self, name: str, priority: int | None = None) -> Profile:
        from hefesto_dualsense4unix.profiles.schema import (
            MatchAny,
            Profile,
            ProfileMicConfig,
            ProfileMouseConfig,
            ProfileSpeakerConfig,
            RumbleConfig,
        )
        from hefesto_dualsense4unix.profiles.slug import mesmo_slug

        mouse_cfg = (
            ProfileMouseConfig(
                enabled=self.mouse.enabled,
                speed=self.mouse.speed,
                scroll_speed=self.mouse.scroll_speed,
            )
            if (self.mouse.dirty or self.mouse.in_profile)
            else None
        )
        mic_cfg = (
            ProfileMicConfig(
                button_toggles_system=(
                    True
                    if self.mic.button_toggles_system is None
                    else self.mic.button_toggles_system
                ),
                volume=self.mic.volume,
                muted=self.mic.muted,
                gain=self.mic.gain,
            )
            if (self.mic.dirty or self.mic.in_profile)
            else None
        )
        speaker_cfg = (
            ProfileSpeakerConfig(
                volume=self.speaker.volume,
                muted=self.speaker.muted,
                rota=self.speaker.rota,
                fonte=self.speaker.fonte,
                volume_padrao=self.speaker.volume_padrao,
            )
            if (
                self.speaker.volume is not None
                and (self.speaker.dirty or self.speaker.in_profile)
            )
            else None
        )

        mesmo_perfil = self.source_name is not None and (
            name == self.source_name or mesmo_slug(name, self.source_name)
        )
        prioridade_final: int
        if mesmo_perfil and self.source_priority is not None:
            prioridade_final = int(self.source_priority)
        elif priority is not None:
            prioridade_final = int(priority)
        else:
            prioridade_final = int(Profile.model_fields["priority"].default)
        profile = Profile(
            name=name,
            priority=prioridade_final,
            match=(
                self.source_match
                if (mesmo_perfil and self.source_match is not None)
                else MatchAny()
            ),
            mode=self.source_mode if (mesmo_perfil or self.mode_dirty) else None,
            suppress_desktop_emulation=(
                self.source_suppress
                if (mesmo_perfil or self.suppress_dirty)
                else False
            ),
            triggers=_triggers_draft_to_config(self.triggers),
            leds=_leds_draft_to_config(self.leds, include_auto=True),
            rumble=RumbleConfig(
                passthrough=self.rumble.passthrough,
                policy=self.rumble.policy,
                custom_mult=self.rumble.custom_mult,
                modo=self.rumble.modo,
            ),
            controles_modo=self.source_controles_modo,
            key_bindings=self.key_bindings,
            button_actions=self.source_button_actions,
            teclado_emulado=self.source_teclado_emulado,
            teclado_so_no_jogo=self.source_teclado_so_no_jogo,
            teclado_sempre=self.source_teclado_sempre,
            tabela_no_jogo=self.source_tabela_no_jogo,
            remapeamento=self.source_remapeamento,
            movimento=self.source_movimento,
            ativacao=self.source_ativacao,
            analogicos=self.source_analogicos,
            cursor=self.source_cursor,
            mouse=mouse_cfg,
            mic=mic_cfg,
            speaker=speaker_cfg,
            controllers=self.source_controllers,
            ponte=self.source_ponte if mesmo_perfil else None,
            **self.source_so_devolve,
        )
        payload = profile.model_dump(mode="python")
        for secao, campos in self.source_secoes_so_devolve.items():
            if campos:
                payload[secao].update(campos)
        payload["controllers"] = profile.controllers
        return Profile.model_validate(payload)


    def controller_override(self, uniq: str | None) -> Any | None:
        if not uniq:
            return None
        mapa = self.source_controllers
        if not isinstance(mapa, dict):
            return None
        entry = mapa.get(uniq)
        if entry is None:
            return None
        from hefesto_dualsense4unix.profiles.schema import ControllerOverrides

        if isinstance(entry, ControllerOverrides):
            return entry
        return ControllerOverrides.model_validate(entry)


    def with_controller_rumble(self, uniq: str, rumble: RumbleDraft) -> DraftConfig:
        from hefesto_dualsense4unix.profiles.schema import rumble_com_a_forca

        igual_ao_global = (
            rumble.policy == self.rumble.policy
            and rumble.custom_mult == self.rumble.custom_mult
        )
        if igual_ao_global or rumble.policy is None or rumble.policy == "auto":
            return self.with_controller_fields_cleared(
                uniq, "rumble", {"policy", "custom_mult"}
            )
        antes = getattr(self.controller_override(uniq), "rumble", None)
        return self._with_override_section(
            uniq, "rumble", rumble_com_a_forca(antes, rumble.policy, rumble.custom_mult)
        )

    def effective_speaker_for(self, uniq: str | None) -> SpeakerDraft:
        override = self.controller_override(uniq)
        cfg = getattr(override, "speaker", None)
        if cfg is None:
            return self.speaker
        return SpeakerDraft(
            volume=int(cfg.volume),
            muted=bool(cfg.muted),
            rota=getattr(cfg, "rota", None),
            fonte=getattr(cfg, "fonte", None),
            volume_padrao=getattr(cfg, "volume_padrao", None),
            dirty=self.speaker.dirty,
            in_profile=True,
        )

    def with_controller_speaker(self, uniq: str, speaker: SpeakerDraft) -> DraftConfig:
        from hefesto_dualsense4unix.profiles.schema import ProfileSpeakerConfig

        igual_ao_global = (
            speaker.volume == self.speaker.volume
            and speaker.muted == self.speaker.muted
            and speaker.rota == self.speaker.rota
            and speaker.fonte == self.speaker.fonte
            and speaker.volume_padrao == self.speaker.volume_padrao
        )
        if speaker.volume is None or igual_ao_global:
            return self.with_controller_fields_cleared(
                uniq, "speaker", {"volume", "muted", "rota", "fonte", "volume_padrao"}
            )
        return self._with_override_section(
            uniq,
            "speaker",
            ProfileSpeakerConfig(
                volume=int(speaker.volume),
                muted=bool(speaker.muted),
                rota=speaker.rota,
                fonte=speaker.fonte,
                volume_padrao=speaker.volume_padrao,
            ),
        )

    def effective_mic_for(self, uniq: str | None) -> MicDraft:
        override = self.controller_override(uniq)
        cfg = getattr(override, "mic", None)
        if cfg is None:
            return self.mic
        campos = cfg.model_fields_set
        return self.mic.model_copy(update={
            nome: getattr(cfg, nome)
            for nome in type(cfg).model_fields if nome in campos
        } | {"in_profile": True})

    def with_controller_mic(self, uniq: str, mic: MicDraft) -> DraftConfig:
        from hefesto_dualsense4unix.profiles.schema import ControllerMicOverride

        campos: dict[str, Any] = {}
        if mic.volume is not None and mic.volume != self.mic.volume:
            campos["volume"] = int(mic.volume)
        if mic.gain is not None and mic.gain != self.mic.gain:
            campos["gain"] = int(mic.gain)
        if not campos:
            return self.with_controller_fields_cleared(uniq, "mic", {"volume", "gain"})
        antes = getattr(self.controller_override(uniq), "mic", None)
        if antes is not None and "muted" in antes.model_fields_set:
            campos["muted"] = antes.muted
        return self._with_override_section(
            uniq, "mic", ControllerMicOverride(**campos)
        )


    def _with_override_section(
        self, uniq: str, section: str, value: Any
    ) -> DraftConfig:
        from hefesto_dualsense4unix.profiles.schema import ControllerOverrides

        mapa: dict[str, Any] = dict(self.source_controllers or {})
        atual = self.controller_override(uniq) or ControllerOverrides()
        mapa[uniq] = atual.model_copy(update={section: value})
        return self.model_copy(
            update={
                "source_controllers": mapa,
                "controllers_esvaziados_nesta_edicao": False,
            }
        )


    def with_controller_fields_cleared(
        self, uniq: str, section: str, fields: Iterable[str]
    ) -> DraftConfig:
        override = self.controller_override(uniq)
        if override is None:
            return self
        cfg = getattr(override, section, None)
        alvo_campos = set(fields)
        if cfg is None or not (cfg.model_fields_set & alvo_campos):
            return self
        restantes = cfg.model_fields_set - alvo_campos
        nova_secao = (
            type(cfg)(**{nome: getattr(cfg, nome) for nome in restantes})
            if restantes
            else None
        )
        novo_override = override.model_copy(update={section: nova_secao})
        mapa: dict[str, Any] = dict(self.source_controllers or {})
        if _override_vazio(novo_override):
            mapa.pop(uniq, None)
        else:
            mapa[uniq] = novo_override
        return self.model_copy(
            update={
                "source_controllers": mapa or None,
                "controllers_esvaziados_nesta_edicao": not mapa,
            }
        )


__all__ = [
    "DraftConfig",
    "EmulationDraft",
    "LedsDraft",
    "MicDraft",
    "MouseDraft",
    "RumbleDraft",
    "SpeakerDraft",
    "TriggerDraft",
    "TriggersDraft",
]
