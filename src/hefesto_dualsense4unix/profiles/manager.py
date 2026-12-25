from __future__ import annotations

import asyncio
import contextlib
import contextvars
import math
import threading
from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, TypeVar

from hefesto_dualsense4unix.core.controller import IController, OutputSpec, TriggerEffect
from hefesto_dualsense4unix.core.keyboard_mappings import DEFAULT_BUTTON_BINDINGS, KeyBinding
from hefesto_dualsense4unix.core.led_control import (
    LEGADO,
    LedSettings,
    cor_escolhida,
    degrau_do_brilho_das_luzes,
)
from hefesto_dualsense4unix.core.speaker_scale import volume_do_percentual
from hefesto_dualsense4unix.core.trigger_effects import build_from_name
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_CHAVE as ESTILOS_POR_CHAVE
from hefesto_dualsense4unix.profiles.estilos_de_jogo import chave_do_catalogo
from hefesto_dualsense4unix.profiles.loader import (
    e_perfil_de_jogo_automatico,
    load_all_profiles,
    load_profile,
    perfil_criado_pela_semeadura,
    perfis_para_consulta,
    save_profile,
)
from hefesto_dualsense4unix.profiles.loader import (
    mudar_o_perfil as _mudar_no_arquivo,
)
from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale
from hefesto_dualsense4unix.profiles.schema import (
    CONFIRMADA_POR_ESCOLHA,
    CONFIRMADA_POR_GESTO,
    MODO_AUTOMATICO,
    ControllerOverrides,
    LedsConfig,
    MatchCriteria,
    PonteConfirmada,
    Profile,
    ProfileModeConfig,
    ProfileMouseConfig,
    ProfileSpeakerConfig,
    _mult_da_vibracao,
    a_mascara_de_cada_controle_no_modo,
    controles_em_economia,
    e_endereco_de_jogo,
    economia_da_mesa,
    economia_vale,
    gatilhos_do_perfil_na_economia,
    gatilhos_na_economia,
    leds_do_perfil_na_economia,
    leds_na_economia,
    normalizar_gamepad_flavor,
    o_jogo_manda_na_luz,
    perfil_e_de_jogo,
    perfil_no_modo,
    vibracao_na_economia,
)
from hefesto_dualsense4unix.profiles.steam_app import (
    e_janela_de_lancador,
    steam_appid_from_wm_class,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.session import ARRANJOS_DO_DESKTOP

logger = get_logger(__name__)


MOTIVO_SELECIONADO = "selecionado"
MOTIVO_SEM_CANDIDATO = "sem_candidato"
MOTIVO_JOGO_SEM_PERFIL_PROPRIO = "jogo_sem_perfil_proprio"


_SECOES_DA_SAIDA = frozenset({"trigger", "led"})

_RESULTADO_PARA_RELATORIO: dict[str, str] = {
    "escreveu": "aplicado",
    "registrado": "adiado_sem_controle",
    "falhou": "falhou_escrita",
    "sem_alvo": "ignorado_sem_alvo",
    "nada_a_fazer": "ignorado_sem_pedido",
}


class OFreestyleMandaError(RuntimeError):
    ...


class OFreestyleDesligadoError(RuntimeError):
    ...


class OutraAtivacaoEntrouError(RuntimeError):
    ...


def o_modo_do_jogo_sem_mode(
    profile: Any, mode: Any | None, mascara: Callable[[], str] | None = None
) -> Any | None:
    if mode is not None:
        return mode
    if not perfil_e_de_jogo(profile):
        return None
    estilo = ESTILOS_POR_CHAVE.get(str(getattr(profile, "estilo", None) or ""))
    receita = getattr(estilo, "receita_invisivel", None)
    if getattr(receita, "modo", None) == "desktop":
        return ProfileModeConfig(kind="desktop", arranjo=getattr(receita, "arranjo", None))
    flavor = normalizar_gamepad_flavor(mascara()) if mascara is not None else None
    return ProfileModeConfig(kind="gamepad", gamepad_flavor=flavor)


def o_perfil_diz_navegacao(profile: Any) -> bool:
    mode = o_modo_do_jogo_sem_mode(profile, getattr(profile, "mode", None))
    return getattr(mode, "kind", None) == "desktop"


def e_o_freestyle(nome: object) -> bool:
    from hefesto_dualsense4unix.profiles.loader import SLUG_DO_PADRAO
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    return isinstance(nome, str) and mesmo_slug(nome, SLUG_DO_PADRAO)


def esquecer_o_perfil_apagado(nome: str) -> None:
    from hefesto_dualsense4unix.utils.maquina import gravar_os_comandos_dos_eventos
    from hefesto_dualsense4unix.utils.session import (
        esquecer_a_escolha,
        esquecer_o_ultimo_jogo,
        save_freestyle_ligado,
    )

    if e_o_freestyle(nome):
        save_freestyle_ligado(False)
    esquecer_a_escolha(nome)
    esquecer_o_ultimo_jogo(nome)
    if not gravar_os_comandos_dos_eventos({nome: None}):
        logger.warning("comando_do_evento_nao_esquecido", name=nome)
    _levar_o_point_and_click(nome, None, origem="apagar")
    logger.info("profile_deleted", name=nome)


def _levar_o_point_and_click(era: str, destino: str | None, *, origem: str) -> None:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug
    from hefesto_dualsense4unix.utils.maquina import gravar_o_computador

    prefixo = "perfil:"

    def _aponta_era(escolha: object) -> bool:
        if not (isinstance(escolha, str) and escolha.startswith(prefixo)):
            return False
        alvo = escolha[len(prefixo):].strip()
        return alvo == era or mesmo_slug(alvo, era)

    documento = o_computador().model_dump(mode="json")
    mouse = (documento.get("global") or {}).get("mouse") or {}
    if _aponta_era(mouse.get("point_and_click")):
        mouse["point_and_click"] = destino
        if not gravar_o_computador(documento):
            logger.warning("point_and_click_do_computador_nao_levado", era=era, destino=destino)
    for perfil in load_all_profiles():
        if perfil.mouse is not None and _aponta_era(perfil.mouse.point_and_click):
            secao = perfil.mouse.model_copy(update={"point_and_click": destino})
            save_profile(perfil.model_copy(update={"mouse": secao}), origem=origem)


def levar_o_perfil_renomeado(era: str, novo: str) -> None:
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug
    from hefesto_dualsense4unix.utils.maquina import (
        comando_do_evento,
        gravar_os_comandos_dos_eventos,
    )
    from hefesto_dualsense4unix.utils.session import (
        _ultimo_jogo_cru,
        espelhar_a_escolha,
        lembrar_o_ultimo_jogo,
        load_last_profile,
        save_last_profile,
    )

    def _era(nome: object) -> bool:
        return isinstance(nome, str) and (nome == era or mesmo_slug(nome, era))

    if _era(load_last_profile()):
        save_last_profile(novo)
        espelhar_a_escolha()
    if _era(_ultimo_jogo_cru()):
        lembrar_o_ultimo_jogo(novo)
    comando = comando_do_evento(era)
    if comando and not gravar_os_comandos_dos_eventos({era: None, novo: comando}):
        logger.warning("comando_do_evento_nao_levado", era=era, novo=novo)
    _levar_o_point_and_click(era, "perfil:" + novo, origem="renomear")
    logger.info("profile_renamed", era=era, novo=novo)


def os_perfis_de_escolher(perfis: Iterable[Any]) -> list[Any]:
    return [p for p in perfis if not e_o_freestyle(getattr(p, "name", None))]


def o_freestyle_manda(store: object | None) -> bool:
    return getattr(store, "freestyle_ligado", False) is True


def ligar_o_freestyle(store: object | None, ligado: bool) -> None:
    from hefesto_dualsense4unix.utils.session import (
        espelhar_a_escolha,
        save_freestyle_ligado,
    )

    antes = o_freestyle_manda(store)
    setter = getattr(store, "set_freestyle_ligado", None)
    if callable(setter):
        setter(bool(ligado))
    save_freestyle_ligado(bool(ligado))
    with contextlib.suppress(Exception):
        espelhar_a_escolha()
    if antes != bool(ligado):
        logger.info("freestyle_ligado" if ligado else "freestyle_desligado")


def armar_a_trava_da_mao(store: object | None) -> None:
    marcar = getattr(store, "mark_manual_profile_lock", None)
    if callable(marcar):
        with contextlib.suppress(Exception):
            marcar(math.inf)


def soltar_a_trava_da_mao(store: object | None, motivo: str, **contexto: object) -> bool:
    import time as _time

    ativa = getattr(store, "manual_profile_lock_active", None)
    marcar = getattr(store, "mark_manual_profile_lock", None)
    if not callable(ativa) or not callable(marcar):
        return False
    try:
        if not ativa(_time.monotonic()):
            return False
        marcar(0.0)
    except Exception:
        return False
    logger.info("trava_da_troca_a_mao_solta", motivo=motivo, **contexto)
    return True


@dataclass(frozen=True)
class PontesDoSom:
    conectados: Callable[[], list[str]]
    fone: Callable[[str], bool | None]
    jogo_no_alto_falante: Callable[[str], bool]
    escolher_a_fonte: Callable[[str, str], bool]
    abrir_o_microfone: Callable[[str], object]
    do_estilo: dict[str, str] = field(default_factory=dict)


@dataclass
class ProfileManager:
    controller: IController
    store: StateStore = field(default_factory=StateStore)
    keyboard_device: object | None = None
    keyboard_device_provider: Callable[[], object | None] | None = None
    mouse_device_provider: Callable[[], object | None] | None = None
    ps_action_sink: Callable[[str | None], object] | None = None
    mouse_applier: Callable[..., object] | None = None
    suppression_applier: Callable[..., object] | None = None
    mode_applier: Callable[..., object] | None = None
    rumble_policy_applier: Callable[..., object] | None = None
    rumble_passthrough_applier: Callable[[bool], None] | None = None
    speaker_applier: Callable[..., object] | None = None
    mic_applier: Callable[..., object] | None = None
    som_do_estilo: PontesDoSom | None = None
    modo_em_vigor: Callable[[], dict[str, Any] | None] | None = None
    _ultimo_veto_catch_all: str | None = field(default=None, repr=False)
    _ultimo_empate_logado: tuple[str, str] | None = field(default=None, repr=False)

    def list_profiles(self) -> list[Profile]:
        return perfis_para_consulta()

    def get(self, name: str) -> Profile:
        return load_profile(name)

    def create(self, profile: Profile) -> None:
        save_profile(profile)
        logger.info("profile_created", name=profile.name)

    @staticmethod
    def _refers_same_profile(active: str, name: str) -> bool:
        from hefesto_dualsense4unix.profiles.slug import slugify

        try:
            return slugify(active) == slugify(name)
        except ValueError:
            return active == name

    def activate(
        self,
        name: str,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
        ja_lido: tuple[Profile, Profile] | None = None,
        so_se: Callable[[], bool] | None = None,
    ) -> Profile:
        return self._ativar(
            name, origin=origin, relatorio=relatorio, e_a_escolha=origin == "manual",
            ja_lido=ja_lido, so_se=so_se,
        )

    def reaplicar(
        self,
        name: str,
        *,
        relatorio: dict[str, str] | None = None,
        prender: bool = False,
    ) -> Profile:
        return self._ativar(
            name, origin="manual", relatorio=relatorio, e_a_escolha=False, prender=prender
        )

    def apagar_o_freestyle(
        self,
        name: str | None,
        *,
        origin: str = "system",
        relatorio: dict[str, str] | None = None,
    ) -> Profile | None:
        if name and not e_o_freestyle(name):
            try:
                return self._ativar(
                    name, origin=origin, relatorio=relatorio,
                    e_a_escolha=False, apagando_o_freestyle=True,
                )
            except Exception as exc:
                logger.warning("freestyle_apagado_sem_o_perfil_que_volta",
                               name=name, err=str(exc))
        self.soltar_o_perfil()
        ligar_o_freestyle(self.store, False)
        return None

    def soltar_o_perfil(self) -> None:
        from hefesto_dualsense4unix.core import (
            ativacao_de_botao,
            curva_do_analogico,
            filtro_de_botao,
        )
        from hefesto_dualsense4unix.integrations import uinput_mouse
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            o_perfil_sem_perfil_ativo,
        )

        ativacao_de_botao.definir_ativo(self.store, None)
        filtro_de_botao.definir_ativo(self.store, None)
        curva_do_analogico.definir_ativo(self.store, None)
        uinput_mouse.definir_ajuste_ativo(self.store, None)
        self.store.set_active_profile(None)
        self.apply_controller_sensores(o_perfil_sem_perfil_ativo(), origin="system")

    def _ativar(
        self,
        name: str,
        *,
        origin: str,
        relatorio: dict[str, str] | None,
        e_a_escolha: bool,
        apagando_o_freestyle: bool = False,
        prender: bool = False,
        ja_lido: tuple[Profile, Profile] | None = None,
        so_se: Callable[[], bool] | None = None,
    ) -> Profile:
        with _TRAVA_DA_ATIVACAO:
            if so_se is not None and not so_se():
                logger.info("ativacao_barrada_outra_entrou", pedido=name, origin=origin)
                raise OutraAtivacaoEntrouError(f"outra ativação entrou antes de {name!r}")
            return self._ativar_na_vez(
                name, origin=origin, relatorio=relatorio, e_a_escolha=e_a_escolha,
                apagando_o_freestyle=apagando_o_freestyle, prender=prender, ja_lido=ja_lido,
            )

    def _ativar_na_vez(
        self,
        name: str,
        *,
        origin: str,
        relatorio: dict[str, str] | None,
        e_a_escolha: bool,
        apagando_o_freestyle: bool,
        prender: bool,
        ja_lido: tuple[Profile, Profile] | None,
    ) -> Profile:
        manda = o_freestyle_manda(self.store)
        if not e_a_escolha and manda and not apagando_o_freestyle and not e_o_freestyle(name):
            logger.info("perfil_recusado_o_freestyle_manda", pedido=name, origin=origin)
            raise OFreestyleMandaError(
                f"o Modo Freestyle está ligado: {name!r} não entra por {origin!r}"
            )
        if not e_a_escolha and not manda and e_o_freestyle(name):
            logger.info("perfil_recusado_o_freestyle_desligado", pedido=name, origin=origin)
            raise OFreestyleDesligadoError(
                f"o Modo Freestyle está desligado: {name!r} não entra por {origin!r}"
            )
        carregado, profile = _o_perfil_lido(name) if ja_lido is None else ja_lido
        if apagando_o_freestyle or (e_a_escolha and not manda and e_o_freestyle(name)):
            carregado, profile = self._no_modo_em_vigor(
                carregado, profile, gravar=not apagando_o_freestyle)
        self.apply(
            profile, origin=origin, relatorio=relatorio,
            recusados=_gatilhos_recusados(carregado),
        )
        self.apply_keyboard(profile, relatorio=relatorio)
        self.apply_button_actions(profile, relatorio=relatorio)
        self.apply_remapeamento(profile, relatorio=relatorio)
        self.apply_movimento(profile, relatorio=relatorio)
        self.apply_acessibilidade(profile, relatorio=relatorio)
        self.apply_emulation(profile, origin=origin, relatorio=relatorio)
        if e_a_escolha and e_o_freestyle(profile.name):
            ligar_o_freestyle(self.store, True)
        self.store.set_active_profile(profile.name)
        if apagando_o_freestyle:
            ligar_o_freestyle(self.store, False)
        reaplicacao = origin == "manual" and not e_a_escolha
        self.store.bump("profile.reaplicado" if reaplicacao else "profile.activated")
        logger.info(
            "perfil_reaplicado" if reaplicacao else "profile_activated",
            name=profile.name,
            priority=profile.priority,
            origin=origin,
        )
        if e_a_escolha:
            from hefesto_dualsense4unix.utils.session import gravar_a_escolha

            if not e_o_freestyle(profile.name):
                ligar_o_freestyle(self.store, False)
            gravar_a_escolha(profile.name)
            armar_a_trava_da_mao(self.store)
        elif reaplicacao and prender:
            armar_a_trava_da_mao(self.store)
        elif origin == "launch":
            soltar_a_trava_da_mao(
                self.store, "lancamento_de_jogo_com_perfil", perfil=profile.name
            )
            _lembrar_o_ultimo_jogo_fora_do_laco(profile.name)
        return profile

    def _no_modo_em_vigor(
        self, carregado: Profile, profile: Profile, *, gravar: bool
    ) -> tuple[Profile, Profile]:
        ler = self.modo_em_vigor
        try:
            campos = ler() if callable(ler) else None
        except Exception as exc:
            logger.warning("modo_em_vigor_ilegivel", profile=carregado.name, err=str(exc))
            return carregado, profile
        if not campos:
            return carregado, profile
        vale = secao_do_modo_com_o_caminho(None, **campos)
        if carregado.mode == vale:
            return carregado, profile
        novo = carregado.model_copy(update={"mode": vale})
        if gravar:
            save_profile(novo, origem="modo_em_vigor")
        logger.info(
            "perfil_no_modo_em_vigor",
            profile=novo.name,
            gravado=gravar,
            era=carregado.mode.model_dump() if carregado.mode is not None else None,
            fica=vale.model_dump(),
        )
        return novo, o_que_vale(novo)

    def apply(
        self,
        profile: Profile,
        *,
        origin: str = "auto",
        relatorio: dict[str, str] | None = None,
        recusados: list[str] | None = None,
    ) -> None:
        if recusados is None:
            recusados = _gatilhos_recusados(profile)
        if recusados:
            logger.warning(
                "perfil_com_gatilho_recusado", name=profile.name, gatilhos=recusados
            )
        if origin == "manual":
            soltar = getattr(self.controller, "clear_user_output_overrides", None)
            if callable(soltar):
                soltar()

        quem_manda_na_luz = getattr(self.controller, "set_quem_manda_na_luz", None)
        if callable(quem_manda_na_luz):
            quem_manda_na_luz(*o_jogo_manda_na_luz(profile))
        from hefesto_dualsense4unix.mods.porta import extensoes_vivas
        profile = _perfil_na_economia(perfil_no_modo(profile, extensoes_vivas()),
                                      economia_da_mesa(), controles_em_economia())
        left = build_from_name(profile.triggers.left.mode, profile.triggers.left.params)
        right = build_from_name(profile.triggers.right.mode, profile.triggers.right.params)
        settings = _to_led_settings(profile.leds)
        effective = settings.apply_brightness(settings.brightness_level)
        cor_do_global = cor_escolhida(settings.lightbar)
        self._configure_auto_player_colors(profile)
        resultado_da_saida = self.controller.apply_output_defaults(
            OutputSpec(
                trigger_left=left,
                trigger_right=right,
                led=None if cor_do_global is None else effective.lightbar,
                player_leds=settings.player_leds,
                player_led_brightness=(
                    degrau_do_brilho_das_luzes(profile.leds.player_led_brightness)
                    if self._o_todos_das_luzes_vai_cru(profile)
                    else None
                ),
            )
        )
        overrides = _controllers_to_specs(profile.controllers, profile.leds)
        procedencias = _controllers_to_procedencias(profile.controllers)
        escalas = _controllers_to_led_scales(profile.controllers, profile.leds)
        escalar = getattr(self.controller, "set_led_scales", None)
        if callable(escalar):
            try:
                escalar(
                    escalas or None,
                    brilho_do_perfil=float(profile.leds.lightbar_brightness),
                    cor_do_perfil=cor_do_global,
                )
            except TypeError:
                escalar(escalas or None)
        escalas_rumble = _controllers_to_rumble_scales(
            profile.controllers, getattr(profile, "rumble", None)
        )
        escalar_rumble = getattr(self.controller, "set_rumble_scales", None)
        if callable(escalar_rumble):
            escalar_rumble(escalas_rumble or None)
        base_da_vibracao = getattr(self.controller, "set_rumble_base", None)
        if callable(base_da_vibracao):
            base_da_vibracao(_base_da_vibracao(getattr(profile, "rumble", None)))
        escalar_gatilho = getattr(self.controller, "set_trigger_scales", None)
        if callable(escalar_gatilho):
            escalar_gatilho(_controllers_to_trigger_scales(profile.controllers) or None)
        publicar = getattr(self.controller, "reset_profile_overrides", None)
        if callable(publicar):
            _publicar_camada(publicar, overrides, procedencias)
        else:
            _publicar_camada(
                self.controller.reset_output_overrides, overrides, procedencias
            )
            for uniq, spec in overrides.items():
                _aplicar_com_procedencia(
                    self.controller.apply_output_for,
                    uniq,
                    spec,
                    procedencias.get(uniq, LEGADO),
                )
        reassert = getattr(self.controller, "reassert_resolved_outputs", None)
        if callable(reassert):
            reassert()
        if relatorio is not None:
            palavra = _RESULTADO_PARA_RELATORIO.get(
                resultado_da_saida if isinstance(resultado_da_saida, str) else "",
                "aplicado",
            )
            if recusados:
                relatorio["trigger"] = "recusado: " + "; ".join(recusados)
            for categoria in sorted(_SECOES_DA_SAIDA):
                relatorio.setdefault(categoria, palavra)

    def apply_gatilhos_do_computador(self) -> str:
        from hefesto_dualsense4unix.mods.porta import extensoes_vivas
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            o_perfil_sem_perfil_ativo,
        )

        vista = _perfil_na_economia(
            perfil_no_modo(o_perfil_sem_perfil_ativo(), extensoes_vivas()),
            economia_da_mesa(), controles_em_economia())
        self.controller.apply_output_defaults(OutputSpec(
            trigger_left=build_from_name(
                vista.triggers.left.mode, vista.triggers.left.params),
            trigger_right=build_from_name(
                vista.triggers.right.mode, vista.triggers.right.params)))
        so_gatilhos = {
            uniq: OutputSpec(trigger_left=spec.trigger_left, trigger_right=spec.trigger_right)
            for uniq, spec in _controllers_to_specs(vista.controllers, None).items()
            if spec.trigger_left is not None or spec.trigger_right is not None}
        publicar = getattr(self.controller, "reset_profile_overrides", None)
        if callable(publicar):
            _publicar_camada(publicar, so_gatilhos, {})
        else:
            for uniq, spec in so_gatilhos.items():
                self.controller.apply_output_for(uniq, spec)
        escalar_gatilho = getattr(self.controller, "set_trigger_scales", None)
        if callable(escalar_gatilho):
            escalar_gatilho(_controllers_to_trigger_scales(vista.controllers) or None)
        return "aplicado"

    def _o_todos_das_luzes_vai_cru(self, profile: Profile) -> bool:
        if not self._refers_same_profile(
            str(getattr(self.store, "active_profile", "") or ""), profile.name
        ):
            return True
        global_ = profile.leds.player_led_brightness
        for override in (profile.controllers or {}).values():
            leds = getattr(override, "leds", None)
            if (
                leds is not None
                and "player_led_brightness" in leds.model_fields_set
                and leds.player_led_brightness != global_
            ):
                return False
        return True


    @staticmethod
    def _configure_auto_player_colors(profile: Profile) -> None:
        try:
            from hefesto_dualsense4unix.daemon.subsystems.identity import (
                get_identity_registry,
            )

            get_identity_registry().configure(
                enabled=bool(profile.leds.auto_player_colors),
                brightness=float(profile.leds.lightbar_brightness),
                estilo=str(getattr(profile, "estilo", None) or ""),
            )
        except Exception as exc:
            logger.debug("auto_player_colors_configure_falhou", err=str(exc))

    def _empurrar_o_ps(self, profile: Profile) -> None:
        empurrar = self.ps_action_sink
        if empurrar is None:
            return
        from hefesto_dualsense4unix.core.acoes_de_botao import acao_do_ps

        try:
            empurrar(acao_do_ps(profile.button_actions))
        except Exception as exc:
            logger.warning(
                "ps_action_push_failed", profile=profile.name, err=str(exc))

    def apply_button_actions(
        self, profile: Profile, *, relatorio: dict[str, str] | None = None
    ) -> None:
        self._empurrar_o_ps(profile)
        if profile.button_actions is None:
            self._mouse_ao_de_fabrica(profile)
            if relatorio is not None:
                relatorio["button_actions"] = "de_fabrica"
            return

        from hefesto_dualsense4unix.core.acoes_de_botao import (
            botoes_calados,
            resolver,
        )

        do_mouse, do_teclado, sem_dono = resolver(
            profile.button_actions, profile.key_bindings)
        calados = botoes_calados(profile.button_actions, profile.key_bindings)
        if sem_dono:
            logger.info(
                "button_actions_sem_atendente",
                profile=profile.name,
                botoes=sorted(sem_dono),
            )

        provider = self.mouse_device_provider
        device = provider() if provider is not None else None
        if device is None:
            if relatorio is not None:
                relatorio["button_actions"] = "ignorado_sem_device"
            return
        teclado_provider = self.keyboard_device_provider

        def _o_que_o_teclado_emite() -> frozenset[str]:
            vivo = (teclado_provider() if teclado_provider is not None
                    else self.keyboard_device)
            ligacoes = getattr(vivo, "bindings", None) or {}
            return frozenset(b for b, toks in ligacoes.items() if toks)

        try:
            device.set_button_actions(  # type: ignore[attr-defined]
                do_mouse, calados)
            teclado = (teclado_provider() if teclado_provider is not None
                       else self.keyboard_device)
            if teclado is not None:
                teclado.set_bindings(  # type: ignore[attr-defined]
                    resolve_key_bindings(dict(
                        (b, list(toks)) for b, toks in do_teclado.items())))
            ceder = getattr(device, "ceder_ao_teclado", None)
            if callable(ceder):
                ceder(frozenset(do_teclado), _o_que_o_teclado_emite)
        except Exception as exc:
            logger.warning(
                "button_actions_apply_failed", profile=profile.name, err=str(exc))
            if relatorio is not None:
                relatorio["button_actions"] = "falhou"
            return
        if relatorio is not None:
            relatorio["button_actions"] = "aplicado"

    def _mouse_ao_de_fabrica(self, profile: Profile) -> None:
        provider = self.mouse_device_provider
        device = provider() if provider is not None else None
        if device is None:
            return
        try:
            device.set_button_actions(None)  # type: ignore[attr-defined]
        except Exception as exc:
            logger.warning("button_actions_de_fabrica_falhou",
                           profile=profile.name, err=str(exc))

    def apply_remapeamento(
        self, profile: Profile, *, relatorio: dict[str, str] | None = None
    ) -> None:
        from hefesto_dualsense4unix.core.remapeamento_de_botao import (
            definir_ativo,
            juntar,
            resolver,
        )

        try:
            mapa = resolver(profile.remapeamento)
        except ValueError as exc:
            logger.warning(
                "remapeamento_recusado", profile=profile.name, err=str(exc))
            mapa = {}
            if relatorio is not None:
                relatorio["remapeamento"] = "falhou"
        por_peca = {
            str(uniq): juntar(mapa, cfg.remapeamento)
            for uniq, cfg in (profile.controllers or {}).items()
            if getattr(cfg, "remapeamento", None)
        }
        definir_ativo(self.store, mapa or None, por_peca)
        ligado = bool(mapa) or any(por_peca.values())
        if relatorio is not None and "remapeamento" not in relatorio:
            relatorio["remapeamento"] = "aplicado" if ligado else "de_fabrica"

    def apply_movimento(
        self, profile: Profile, *, relatorio: dict[str, str] | None = None
    ) -> None:
        from hefesto_dualsense4unix.core.roteador_de_movimento import (
            ArranjoRecusadoError,
            definir_ativo,
            definir_por_peca,
            montar,
            sincronizar_o_filtro,
        )

        arranjo = None
        try:
            arranjo = montar(profile.movimento) if profile.movimento is not None else None
        except ArranjoRecusadoError as exc:
            logger.warning("movimento_recusado", profile=profile.name, err=str(exc))
            if relatorio is not None:
                relatorio["movimento"] = "falhou"
        definir_ativo(self.store, arranjo)
        por_peca = _controllers_to_miras(
            profile.controllers, profile.movimento, relatorio=relatorio
        )
        definir_por_peca(self.store, por_peca)
        sincronizar_o_filtro(self.store)
        ligado = arranjo is not None and arranjo.ligado
        if relatorio is not None and "movimento" not in relatorio:
            relatorio["movimento"] = "aplicado" if ligado else "desligado"
        if ligado and arranjo is not None:
            logger.info(
                "roteador_de_movimento_ligado",
                profile=profile.name,
                destino=arranjo.destino,
                gatilho=arranjo.gatilho or "sempre",
            )

    def apply_acessibilidade(
        self, profile: Profile, *, relatorio: dict[str, str] | None = None
    ) -> None:
        from hefesto_dualsense4unix.core import (
            ativacao_de_botao,
            curva_do_analogico,
            filtro_de_botao,
        )

        pecas = {
            str(uniq): cfg
            for uniq, cfg in (profile.controllers or {}).items()
            if getattr(cfg, "ativacao", None) is not None
        }
        modo = ativacao_de_botao.montar(profile.ativacao)
        modo_por_peca = {
            u: ativacao_de_botao.montar(profile.ativacao, c.ativacao) for u, c in pecas.items()}
        filtro = filtro_de_botao.montar(profile.ativacao)
        filtro_por_peca = {
            u: filtro_de_botao.montar(profile.ativacao, c.ativacao) for u, c in pecas.items()}
        ativacao_de_botao.definir_ativo(self.store, modo, modo_por_peca)
        filtro_de_botao.definir_ativo(self.store, filtro, filtro_por_peca)
        analogicos = profile.analogicos
        curva = curva_do_analogico.montar(analogicos)
        curva_por_peca = {
            str(uniq): curva_do_analogico.montar(analogicos, cfg.analogicos)
            for uniq, cfg in (profile.controllers or {}).items()
            if getattr(cfg, "analogicos", None) is not None
        }
        curva_do_analogico.definir_ativo(self.store, curva, curva_por_peca)
        from hefesto_dualsense4unix.integrations import uinput_mouse

        cursor = uinput_mouse.montar_o_ajuste(profile.cursor)
        uinput_mouse.definir_ajuste_ativo(self.store, cursor)
        if relatorio is not None:
            ligado = any(
                v is not None for v in (modo, filtro, curva, cursor, *modo_por_peca.values(),
                                        *filtro_por_peca.values(), *curva_por_peca.values()))
            relatorio["acessibilidade"] = "aplicado" if ligado else "de_fabrica"

    def apply_keyboard(
        self, profile: Profile, *, relatorio: dict[str, str] | None = None
    ) -> None:
        provider = self.keyboard_device_provider
        device = provider() if provider is not None else self.keyboard_device
        if device is None:
            if relatorio is not None:
                relatorio["keyboard"] = "ignorado_sem_device"
            return
        resolved = _to_key_bindings(profile)
        try:
            device.set_bindings(resolved)  # type: ignore[attr-defined]
        except Exception as exc:
            logger.warning(
                "keyboard_device_apply_failed",
                profile=profile.name,
                err=str(exc),
            )
            if relatorio is not None:
                relatorio["keyboard"] = "falhou"
            return
        if relatorio is not None:
            relatorio["keyboard"] = "aplicado"

    def apply_emulation(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
    ) -> dict[str, str]:
        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        secao_mouse = profile.mouse
        if self.mouse_applier is not None and (
            secao_mouse is not None or o_perfil_diz_navegacao(profile)
        ):
            try:
                resultado["mouse"] = _estado_da_secao(
                    self.mouse_applier(
                        secao_mouse.enabled if secao_mouse is not None else True,
                        secao_mouse.speed if secao_mouse is not None else None,
                        secao_mouse.scroll_speed if secao_mouse is not None else None,
                        origin=origin,
                        profile=profile,
                    )
                )
            except Exception as exc:
                resultado["mouse"] = "falhou"
                logger.warning(
                    "profile_mouse_apply_failed",
                    profile=profile.name,
                    err=str(exc),
                )
        if self.suppression_applier is not None:
            try:
                resultado["suppression"] = _estado_da_secao(
                    self.suppression_applier(
                        profile.suppress_desktop_emulation,
                        profile=profile,
                        origin=origin,
                    )
                )
            except Exception as exc:
                resultado["suppression"] = "falhou"
                logger.warning(
                    "profile_suppression_apply_failed",
                    profile=profile.name,
                    err=str(exc),
                )
        if self.mode_applier is not None:
            try:
                resultado["mode"] = _estado_da_secao(
                    self.mode_applier(
                        getattr(profile, "mode", None),
                        profile=profile,
                        origin=origin,
                    )
                )
            except Exception as exc:
                resultado["mode"] = "falhou"
                logger.warning(
                    "profile_mode_apply_failed",
                    profile=profile.name,
                    err=str(exc),
                )
        if self.rumble_policy_applier is not None:
            rumble_cfg = getattr(profile, "rumble", None)
            try:
                resultado["rumble_policy"] = _estado_da_secao(
                    self.rumble_policy_applier(
                        getattr(rumble_cfg, "policy", None),
                        getattr(rumble_cfg, "custom_mult", None),
                        profile=profile,
                        origin=origin,
                    )
                )
            except Exception as exc:
                resultado["rumble_policy"] = "falhou"
                logger.warning(
                    "profile_rumble_policy_apply_failed",
                    profile=profile.name,
                    err=str(exc),
                )
        if self.rumble_passthrough_applier is not None:
            rumble_cfg = getattr(profile, "rumble", None)
            try:
                estado_passthrough = self.rumble_passthrough_applier(
                    bool(getattr(rumble_cfg, "passthrough", True))
                )
                if isinstance(estado_passthrough, str):
                    resultado["rumble_passthrough"] = estado_passthrough
            except Exception as exc:
                resultado["rumble_passthrough"] = "falhou"
                logger.warning(
                    "profile_rumble_passthrough_apply_failed",
                    profile=profile.name,
                    err=str(exc),
                )
        self.apply_speaker(profile, origin=origin, relatorio=resultado)
        self.apply_controller_speakers(profile, origin=origin, relatorio=resultado)
        self.apply_mic(profile, origin=origin, relatorio=resultado)
        self.apply_controller_mics(profile, origin=origin, relatorio=resultado)
        self.apply_controller_sensores(profile, origin=origin, relatorio=resultado)
        _faltas_do_som_do_estilo(self.apply_som_do_estilo(profile, origin=origin), resultado)
        return resultado

    def apply_controller_sensores(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
    ) -> dict[str, str]:
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO, chave_de_sensor

        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        controllers = getattr(profile, "controllers", None) or {}
        alvo: dict[str, tuple[bool, bool, bool]] = {}
        falaram: dict[str, Any] = {}
        for uniq, cfg in controllers.items():
            secao = getattr(cfg, "sensores", None)
            alvo[str(uniq)] = (
                getattr(secao, "giroscopio", None) is not False,
                getattr(secao, "acelerometro", None) is not False,
                getattr(secao, "touchpad", "ligado") != "desligado",
            )
            if secao is not None:
                falaram[str(uniq)] = secao
        estavam_fora = REGISTRO.trocar_os_sensores(alvo)
        for uniq, secao in falaram.items():
            estado = REGISTRO.estado(uniq)
            resultado[f"sensores:{uniq}"] = (
                f"giro={'on' if estado.giroscopio else 'off'} "
                f"accel={'on' if estado.acelerometro else 'off'}"
            )
            if "touchpad" in getattr(secao, "model_fields_set", ()):
                resultado[f"sensores:{uniq}"] += (
                    f" touchpad={'on' if REGISTRO.touchpad_ligado(uniq) else 'off'}"
                )
        citadas = {chave_de_sensor(uniq) for uniq in falaram}
        for chave in sorted(estavam_fora - citadas):
            resultado[f"sensores:{chave}"] = "giro=on accel=on"
        for uniq in sorted({*falaram, *(estavam_fora - citadas)}):
            estado = REGISTRO.estado(uniq)
            logger.info(
                "profile_sensores_por_peca",
                profile=getattr(profile, "name", None),
                uniq=uniq,
                origin=origin,
                giroscopio=estado.giroscopio,
                acelerometro=estado.acelerometro,
                touchpad=REGISTRO.touchpad_ligado(uniq),
            )
        return resultado

    def apply_controller_speakers(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
    ) -> dict[str, str]:
        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        controllers = getattr(profile, "controllers", None)
        if not controllers:
            return resultado
        for uniq, cfg in controllers.items():
            secao = getattr(cfg, "speaker", None)
            if secao is None:
                continue
            vista = profile.model_copy(update={"speaker": secao})
            estado = self.apply_speaker(vista, origin=origin, uniq=str(uniq))
            if estado is not None:
                resultado[f"speaker:{uniq}"] = estado
        return resultado

    def apply_controller_mics(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
    ) -> dict[str, str]:
        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        controllers = getattr(profile, "controllers", None)
        if not controllers:
            return resultado
        for uniq, cfg in controllers.items():
            secao = getattr(cfg, "mic", None)
            if secao is None:
                continue
            vista = profile.model_copy(update={"mic": secao})
            estado = self.apply_mic(vista, origin=origin, uniq=str(uniq))
            if estado is not None:
                resultado[f"mic:{uniq}"] = estado
        return resultado

    def apply_som_do_estilo(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        so_uniq: str | None = None,
        com_microfone: bool = True,
    ) -> dict[str, str]:
        resultado: dict[str, str] = {}
        pontes = self.som_do_estilo
        if pontes is None:
            return resultado
        receita = _receita_do_estilo_no_automatico(profile)
        querido = getattr(receita, "alto_falante", None)
        abrir = getattr(receita, "microfone_ligado", None) is True and com_microfone
        if querido is None and not abrir and not pontes.do_estilo:
            return resultado
        try:
            uniqs = [so_uniq] if so_uniq else list(pontes.conectados())
        except Exception as exc:
            logger.warning("som_do_estilo_sem_conectados", err=str(exc))
            return resultado
        for uniq in dict.fromkeys(str(u) for u in uniqs if u):
            if querido is not None:
                resultado[f"som_estilo:{uniq}"] = self._alto_falante_do_estilo(
                    profile, querido, pontes, uniq, origin
                )
            else:
                self._devolver_a_fonte(profile, pontes, uniq, resultado)
            if abrir:
                resultado[f"mic_estilo:{uniq}"] = self._abrir_o_microfone_do_estilo(
                    pontes, uniq
                )
        return resultado

    def _alto_falante_do_estilo(
        self, profile: Profile, querido: Any, pontes: PontesDoSom, uniq: str, origin: str
    ) -> str:
        try:
            if pontes.jogo_no_alto_falante(uniq):
                self._devolver_a_fonte(profile, pontes, uniq, {})
                return "ignorado_o_jogo_manda"
            if querido.fonte == "mix" and pontes.fone(uniq) is True:
                self._devolver_a_fonte(profile, pontes, uniq, {})
                return "ignorado_com_fone"
        except Exception as exc:
            logger.warning("som_do_estilo_leitura_falhou", uniq=uniq, err=str(exc))
            return "falhou"
        estado = "aplicado"
        if querido.rota is not None:
            secao = _secao_de_som_do_controle(profile, uniq)
            vista = profile.model_copy(update={"speaker": ProfileSpeakerConfig(
                volume=VOLUME_DO_PADRAO if secao is None else int(secao.volume),
                muted=bool(getattr(secao, "muted", False)),
                rota=querido.rota,
                fonte=querido.fonte,
                volume_padrao=True if secao is None else secao.volume_padrao,
            )})
            estado = self.apply_speaker(vista, origin=origin, uniq=uniq) or "sem_applier"
        try:
            if pontes.escolher_a_fonte(uniq, querido.fonte):
                pontes.do_estilo[uniq] = querido.fonte
            elif estado == "aplicado":
                estado = "fonte_nao_escrita"
        except Exception as exc:
            logger.warning("som_do_estilo_fonte_falhou", uniq=uniq, err=str(exc))
            return "falhou"
        return estado

    def _devolver_a_fonte(
        self, profile: Profile, pontes: PontesDoSom, uniq: str, resultado: dict[str, str]
    ) -> None:
        if uniq not in pontes.do_estilo:
            return
        secao = _secao_de_som_do_controle(profile, uniq)
        volta = getattr(secao, "fonte", None) or "sfx"
        try:
            if pontes.escolher_a_fonte(uniq, volta):
                pontes.do_estilo.pop(uniq, None)
                resultado[f"som_estilo:{uniq}"] = "devolvido"
        except Exception as exc:
            logger.warning("som_do_estilo_devolver_falhou", uniq=uniq, err=str(exc))

    @staticmethod
    def _abrir_o_microfone_do_estilo(pontes: PontesDoSom, uniq: str) -> str:
        try:
            pontes.abrir_o_microfone(uniq)
        except Exception as exc:
            logger.warning("som_do_estilo_microfone_falhou", uniq=uniq, err=str(exc))
            return "falhou"
        return "pedido"

    def apply_speaker(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        uniq: str | None = None,
        relatorio: dict[str, str] | None = None,
    ) -> str | None:
        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        secao = getattr(profile, "speaker", None)
        if self.speaker_applier is None or secao is None:
            return None
        estados: list[str] = []
        for alvo in self._alvos_da_secao(uniq):
            try:
                estados.append(_estado_da_secao(
                    self.speaker_applier(
                        VOLUME_DO_PADRAO if getattr(secao, "volume_padrao", None) is True
                        else int(secao.volume),
                        bool(secao.muted),
                        uniq=alvo,
                        origin=origin,
                        rota=getattr(secao, "rota", None),
                    )
                ))
            except Exception as exc:
                estados.append("falhou")
                logger.warning(
                    "profile_speaker_apply_failed",
                    profile=profile.name,
                    uniq=alvo,
                    err=str(exc),
                )
        estado = _o_estado_da_mesa(estados)
        resultado["speaker"] = estado
        return estado

    def _alvos_da_secao(self, uniq: str | None) -> list[str | None]:
        if uniq:
            return [uniq]
        listar = getattr(getattr(self, "controller", None), "alvos_conectados", None)
        if not callable(listar):
            return [None]
        try:
            vistos = listar()
        except Exception as exc:
            logger.debug("alvos_da_secao_ilegiveis", err=str(exc))
            return [None]
        if not isinstance(vistos, dict):
            return [None]
        uniqs: list[str | None] = list(dict.fromkeys(str(u) for u in vistos.values() if u))
        if not uniqs or not all(vistos.values()):
            return [None, *uniqs]
        return uniqs

    def apply_mic(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        uniq: str | None = None,
        relatorio: dict[str, str] | None = None,
    ) -> str | None:
        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        secao = getattr(profile, "mic", None)
        if self.mic_applier is None or secao is None:
            return None
        volume = getattr(secao, "volume", None)
        muted = getattr(secao, "muted", None)
        muted = True if (origin == "replug" and muted is True) else None
        alvos = self._alvos_da_secao(uniq)
        estados_do_ganho = [self._aplicar_ganho_do_mic(secao, alvo, resultado) for alvo in alvos]
        if volume is None and muted is None:
            ganhos = [e for e in estados_do_ganho if e is not None]
            return _o_estado_da_mesa(ganhos) if ganhos else None
        estados: list[str] = []
        for alvo in alvos:
            try:
                estados.append(_estado_da_secao(
                    self.mic_applier(
                        None if volume is None else int(volume),
                        None if muted is None else bool(muted),
                        uniq=alvo,
                        origin=origin,
                    )
                ))
            except Exception as exc:
                estados.append("falhou")
                logger.warning(
                    "profile_mic_apply_failed",
                    profile=profile.name,
                    uniq=alvo,
                    err=str(exc),
                )
        estado = _o_estado_da_mesa(estados)
        resultado["mic"] = estado
        return estado

    def _aplicar_ganho_do_mic(
        self,
        secao: Any,
        uniq: str | None,
        resultado: dict[str, str],
    ) -> str | None:
        pedido = getattr(secao, "gain", None)
        if pedido is None:
            return None
        if not uniq:
            resultado["mic:ganho"] = "sem_uniq"
            return "sem_uniq"
        PEDIDOS_DO_GANHO.pedir(str(uniq), int(pedido))
        resultado[f"mic:ganho:{uniq}"] = GANHO_PEDIDO
        return GANHO_PEDIDO

    def reapply_speaker_on_connect(self, uniq: str | None = None) -> str | None:
        return self._cada_um_por_cima(uniq, self._reaplicar_o_som)

    def _cada_um_por_cima(
        self, uniq: str | None, reaplicar: Callable[[str | None], str | None]
    ) -> str | None:
        estado = reaplicar(uniq)
        if uniq:
            return estado
        for alvo in self._alvos_da_secao(None):
            if alvo:
                estado = reaplicar(alvo) or estado
        return estado

    def _reaplicar_o_som(self, uniq: str | None) -> str | None:
        nome = getattr(getattr(self, "store", None), "active_profile", None)
        if not nome:
            return None
        try:
            profile = o_que_vale(load_profile(str(nome)))
        except Exception as exc:
            logger.warning(
                "profile_speaker_reapply_load_failed", name=str(nome), err=str(exc)
            )
            return None
        override = None
        if uniq:
            from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

            chave = norm_mac(str(uniq)) or str(uniq)
            cfg = (getattr(profile, "controllers", None) or {}).get(chave)
            override = getattr(cfg, "speaker", None) if cfg is not None else None
        global_ = getattr(profile, "speaker", None)
        estado = None
        if global_ is not None:
            estado = self.apply_speaker(profile, origin="system", uniq=uniq)
        if override is not None:
            vista = profile.model_copy(update={"speaker": override})
            estado = self.apply_speaker(vista, origin="system", uniq=uniq)
        do_estilo = self.apply_som_do_estilo(
            profile, origin="system", so_uniq=uniq, com_microfone=False
        )
        for chave_do_estilo, valor in do_estilo.items():
            if chave_do_estilo.startswith("som_estilo:"):
                estado = valor
        return estado

    def reapply_mic_on_connect(self, uniq: str | None = None) -> str | None:
        return self._cada_um_por_cima(uniq, self._reaplicar_o_microfone)

    def _reaplicar_o_microfone(self, uniq: str | None) -> str | None:
        mudo = self._mudo_do_controle(uniq)
        lido = self._mic_do_perfil_ativo(uniq)
        if lido is None:
            if mudo is not True:
                return None
            profile = self._perfil_ativo_carregado()
            if profile is None:
                from hefesto_dualsense4unix.profiles.schema import MatchManual

                profile = Profile(name="o mudo do controle", match=MatchManual())
            global_, override = None, None
        else:
            profile, global_, override = lido
        estado = None
        if global_ is not None:
            secao = global_
            if getattr(global_, "muted", None) is not None:
                secao = global_.model_copy(update={"muted": None})
            estado = self.apply_mic(
                profile.model_copy(update={"mic": secao}), origin="replug", uniq=uniq
            )
        if override is not None or mudo is not None:
            from hefesto_dualsense4unix.profiles.schema import ControllerMicOverride

            peca = override if override is not None else ControllerMicOverride()
            peca = peca.model_copy(update={"muted": mudo})
            vista = profile.model_copy(update={"mic": peca})
            escrito = self.apply_mic(vista, origin="replug", uniq=uniq)
            if escrito is not None:
                estado = escrito
        return estado

    def _mudo_do_controle(self, uniq: str | None) -> bool | None:
        if not uniq:
            return None
        from hefesto_dualsense4unix.utils.maquina import mudo_do_microfone

        try:
            return mudo_do_microfone(str(uniq))
        except Exception:
            logger.debug("mic_mudo_do_controle_ilegivel", exc_info=True)
            return None

    def _perfil_ativo_carregado(self) -> Any:
        nome = getattr(getattr(self, "store", None), "active_profile", None)
        if not nome:
            return None
        try:
            return o_que_vale(load_profile(str(nome)))
        except Exception as exc:
            logger.warning(
                "profile_mic_reapply_load_failed", name=str(nome), err=str(exc)
            )
            return None

    def _mic_do_perfil_ativo(
        self, uniq: str | None = None
    ) -> tuple[Any, Any, Any] | None:
        profile = self._perfil_ativo_carregado()
        if profile is None:
            return None
        override = None
        if uniq:
            from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

            chave = norm_mac(str(uniq)) or str(uniq)
            cfg = (getattr(profile, "controllers", None) or {}).get(chave)
            override = getattr(cfg, "mic", None) if cfg is not None else None
        global_ = getattr(profile, "mic", None)
        if override is None and global_ is None:
            return None
        return profile, global_, override

    def o_controle_pede_silencio(self, uniq: str | None = None) -> bool:
        return self._mudo_do_controle(uniq) is True

    def select_for_window(self, window_info: dict[str, object]) -> Profile | None:
        profile, _motivo = self.select_for_window_ex(window_info)
        return profile

    def select_for_window_ex(
        self, window_info: dict[str, object]
    ) -> tuple[Profile | None, str]:
        wm_class = str(window_info.get("wm_class") or "")
        casaram = [p for p in perfis_para_consulta()
                   if not p.so_entra_por_evento and p.matches(dict(window_info))]
        candidates = [p for p in casaram if not p.e_catch_all]
        if e_janela_de_lancador(wm_class):
            candidates = []
        e_janela_de_jogo = e_endereco_de_jogo(wm_class)
        if not candidates:
            if not e_janela_de_jogo:
                self._ultimo_veto_catch_all = None
                return None, MOTIVO_SEM_CANDIDATO
            if casaram and self._ultimo_veto_catch_all != wm_class:
                self._ultimo_veto_catch_all = wm_class
                logger.info(
                    "profile_select_catch_all_sem_autoridade_em_jogo",
                    wm_class=wm_class,
                    candidatos=sorted(p.name for p in casaram),
                )
            return None, MOTIVO_JOGO_SEM_PERFIL_PROPRIO
        self._ultimo_veto_catch_all = None
        escolhido = self._melhor_candidato(candidates, wm_class)
        return escolhido.model_copy(deep=True), MOTIVO_SELECIONADO

    @staticmethod
    def _chave_de_selecao(profile: Profile) -> tuple[bool, bool, int, int, bool]:
        criado = perfil_criado_pela_semeadura(profile)
        titulo = profile.match.window_title_regex if isinstance(
            profile.match, MatchCriteria) else None
        return (
            not profile.e_catch_all,
            criado,
            len(titulo or "") if criado else 0,
            profile.priority,
            e_perfil_de_jogo_automatico(profile),
        )

    def _nome_do_incumbente(self) -> str | None:
        nome = getattr(self.store, "active_profile", None)
        return nome if isinstance(nome, str) and nome else None

    def _melhor_candidato(
        self, candidates: list[Profile], wm_class: str
    ) -> Profile:
        incumbente = self._nome_do_incumbente()
        vencedor, empatados = _eleger_o_vencedor(
            candidates, self._chave_de_selecao, incumbente=incumbente
        )
        if len(empatados) == 1:
            return vencedor
        chave_log = (wm_class, vencedor.name)
        if self._ultimo_empate_logado != chave_log:
            self._ultimo_empate_logado = chave_log
            logger.info(
                "profile_select_empate_resolvido",
                wm_class=wm_class,
                empatados=sorted(p.name for p in empatados),
                vencedor=vencedor.name,
                incumbente=incumbente,
                prioridade=vencedor.priority,
            )
        return vencedor

    def perfil_do_appid(self, appid: object) -> Profile | None:
        return perfil_do_appid(appid, incumbente=self._nome_do_incumbente())

    def ponte_confirmada(self, appid: object) -> PonteConfirmada | None:
        return ponte_confirmada_do_appid(appid)

    def confirmar_ponte(
        self,
        appid: object,
        *,
        kind: str,
        gamepad_flavor: object = None,
        steam_input: bool = False,
        por: str = CONFIRMADA_POR_GESTO,
        quando: str | None = None,
        alinhar_o_modo: bool = False,
    ) -> Profile | None:
        alinhou: list[bool] = []

        def _carimbar(profile: Profile) -> Profile:
            if _a_escolha_do_usuario_ja_carimbou(profile, kind, gamepad_flavor, steam_input):
                return profile
            carimbado = carimbar_ponte(
                profile,
                kind=kind,
                gamepad_flavor=gamepad_flavor,
                steam_input=steam_input,
                por=por,
                quando=quando,
            )
            if not (alinhar_o_modo or o_carimbo_leva_o_modo(profile, kind)):
                return carimbado
            alinhou.append(True)
            return alinhar_o_modo_com_a_ponte(
                carimbado, kind=kind, caminho=gamepad_flavor
            )

        salvo = self._gravar_no_perfil_do_appid(
            appid, _carimbar, origem="ponte_confirmada", evento="ponte_confirmada_sem_perfil"
        )
        if salvo is None:
            return None
        if salvo.ponte is not None and salvo.ponte.confirmada_por == CONFIRMADA_POR_ESCOLHA:
            logger.info(
                "ponte_ja_confirmada_pela_escolha_do_usuario",
                appid=str(appid),
                profile=salvo.name,
                pedida_por=por,
            )
            return salvo
        logger.info(
            "ponte_confirmada",
            appid=str(appid),
            profile=salvo.name,
            kind=kind,
            gamepad_flavor=salvo.ponte.gamepad_flavor if salvo.ponte else None,
            steam_input=steam_input,
            por=por,
            modo_alinhado=bool(alinhou),
        )
        return salvo

    def alinhar_o_modo_do_appid(
        self, appid: object, *, kind: str, caminho: object = None
    ) -> Profile | None:
        salvo = self._gravar_no_perfil_do_appid(
            appid,
            lambda profile: alinhar_o_modo_com_a_ponte(
                profile, kind=kind, caminho=caminho
            ),
            origem="ponte_de_pe",
            evento="ponte_de_pe_sem_perfil",
        )
        if salvo is None:
            return None
        logger.info(
            "ponte_de_pe_alinhada_no_perfil",
            appid=str(appid),
            profile=salvo.name,
            kind=kind,
            caminho=salvo.mode.caminho if salvo.mode else None,
        )
        return salvo

    @staticmethod
    def _gravar_no_perfil_do_appid(
        appid: object,
        transformar: Callable[[Profile], Profile],
        *,
        origem: str,
        evento: str,
    ) -> Profile | None:
        with _TRAVA_DA_MUDANCA_NO_PERFIL:
            profile = perfil_do_appid(appid)
            if profile is None:
                logger.info(evento, appid=str(appid))
                return None
            novo = transformar(profile)
            if novo is profile:
                return profile
            save_profile(novo, origem=origem)
            return novo

    @staticmethod
    def pontes_confirmadas() -> dict[str, dict[str, object]]:
        return pontes_confirmadas()


def _appids_do_perfil(profile: Profile) -> set[int]:
    if not isinstance(profile.match, MatchCriteria):
        return set()
    achados = {
        appid
        for wc in profile.match.window_class
        if (appid := steam_appid_from_wm_class(wc)) is not None
    }
    return achados


def _chave_do_appid(appid: object) -> int | None:
    if isinstance(appid, bool):
        return None
    if isinstance(appid, int):
        return appid if appid > 0 else None
    if isinstance(appid, str):
        texto = appid.strip()
        pela_classe = steam_appid_from_wm_class(texto)
        if pela_classe is not None:
            return pela_classe
        return int(texto) if texto.isdigit() and int(texto) > 0 else None
    return None


_TRAVA_DA_MUDANCA_NO_PERFIL = threading.Lock()
_TRAVA_DA_ATIVACAO = threading.RLock()
FIO_DO_PERFIL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hefesto-perfil")
GANHO_PEDIDO = "pedido"
_GRAVACAO_DO_PEDIDO: contextvars.ContextVar[Future[Any] | None] = contextvars.ContextVar(
    "gravacao_do_pedido", default=None
)


class PedidosEmFioProprio:
    def __init__(self, nome_do_fio: str) -> None:
        self._nome_do_fio = nome_do_fio
        self._trava = threading.Lock()
        self._pedidos: dict[str, Any] = {}
        self._fio: threading.Thread | None = None

    def pedir(self, chave: str, pedido: Any) -> None:
        with self._trava:
            self._pedidos[chave] = pedido
            if self._fio is None:
                self._fio = threading.Thread(
                    target=self._esvaziar, name=self._nome_do_fio, daemon=True
                )
                self._fio.start()

    def _atender(self, chave: str, pedido: Any) -> None:
        raise NotImplementedError

    def _esvaziar(self) -> None:
        while True:
            with self._trava:
                if not self._pedidos:
                    self._fio = None
                    return
                chave, pedido = self._pedidos.popitem()
            self._atender(chave, pedido)

    def esperar(self, teto_s: float) -> bool:
        with self._trava:
            fio = self._fio
        if fio is None:
            return True
        fio.join(teto_s)
        return not fio.is_alive()


class _PedidosDoGanho(PedidosEmFioProprio):
    def __init__(self) -> None:
        super().__init__("hefesto-ganho-do-mic")

    def _atender(self, chave: str, pedido: Any) -> None:
        from hefesto_dualsense4unix.integrations import ganho_do_microfone

        try:
            ficou = ganho_do_microfone.definir(chave, pedido, [chave])
        except Exception as exc:
            logger.warning("profile_mic_gain_failed", uniq=chave, err=str(exc))
            return
        logger.info("profile_mic_gain", uniq=chave, pedido=pedido, ficou=ficou)


PEDIDOS_DO_GANHO = _PedidosDoGanho()

class _PedidosDoVolumeDoMic(PedidosEmFioProprio):
    def __init__(self) -> None:
        super().__init__("hefesto-volume-do-mic")

    def pedir(self, chave: str, pedido: Any) -> None:
        _controller, volume, uniq, _origin = pedido
        if uniq:
            from hefesto_dualsense4unix.integrations.audio_control import (
                guardar_o_volume_do_controle,
            )

            guardar_o_volume_do_controle(uniq, volume)
        super().pedir(chave, pedido)

    def _atender(self, chave: str, pedido: Any) -> None:
        controller, volume, uniq, origin = pedido
        from hefesto_dualsense4unix.integrations.audio_control import (
            definir_volume_da_captura,
            fonte_de_captura_do_controle,
            fonte_de_captura_do_uniq,
            no_de_captura_listado,
            registrar_o_desfecho_do_volume,
        )

        try:
            fonte = fonte_de_captura_do_uniq(uniq) if uniq else fonte_de_captura_do_controle()
            if not fonte:
                registrar_o_desfecho_do_volume(
                    uniq, "sem_fonte", volume=volume, origem=origin
                )
                return
            if not definir_volume_da_captura(volume, fonte=fonte):
                if not no_de_captura_listado(fonte):
                    registrar_o_desfecho_do_volume(
                        uniq, "sem_fonte", volume=volume, origem=origin, fonte=fonte
                    )
                    return
                logger.warning("profile_mic_volume_nao_aplicado", volume=volume, origin=origin)
                registrar_o_desfecho_do_volume(
                    uniq, "recusado", volume=volume, origem=origin, fonte=fonte
                )
                return
            aparelho = getattr(controller, "set_microphone_volume", None)
            if callable(aparelho):
                try:
                    aparelho(volume, uniq=uniq)
                except Exception as exc:
                    logger.warning("profile_mic_byte_do_aparelho_falhou", uniq=uniq, err=str(exc))
            logger.info("profile_mic_volume_applied", volume=volume, fonte=fonte, origin=origin)
            registrar_o_desfecho_do_volume(
                uniq, "aplicado", volume=volume, origem=origin, fonte=fonte
            )
        except Exception as exc:
            logger.warning(
                "profile_mic_volume_apply_failed", volume=volume, origin=origin, err=str(exc)
            )


PEDIDOS_DO_VOLUME_DO_MIC = _PedidosDoVolumeDoMic()


def _o_perfil_lido(name: str) -> tuple[Profile, Profile]:
    carregado = load_profile(name)
    return carregado, o_que_vale(carregado)


def _o_estado_da_mesa(estados: list[str]) -> str:
    for vence in ("falhou", "aplicado"):
        if vence in estados:
            return vence
    return estados[0]


def _lembrar_o_ultimo_jogo_fora_do_laco(nome: str) -> None:
    from hefesto_dualsense4unix.utils.session import lembrar_o_ultimo_jogo

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        lembrar_o_ultimo_jogo(nome)
        return
    FIO_DO_PERFIL.submit(lembrar_o_ultimo_jogo, nome)


def no_fio_do_perfil(fazer: Callable[..., _Extra], /, *args: Any, **kwargs: Any) -> Future[_Extra]:
    feito = FIO_DO_PERFIL.submit(fazer, *args, **kwargs)
    _GRAVACAO_DO_PEDIDO.set(feito)
    return feito


def gravacao_do_pedido() -> Future[Any] | None:
    feito = _GRAVACAO_DO_PEDIDO.get()
    return None if feito is None or feito.done() else feito


def sob_a_trava_do_perfil(fazer: Callable[..., _Extra], /, *args: Any, **kwargs: Any) -> _Extra:
    with _TRAVA_DA_MUDANCA_NO_PERFIL:
        return fazer(*args, **kwargs)
_Extra = TypeVar("_Extra")


def mudar_o_perfil(
    nome: str, mudar: Callable[[Profile], tuple[Profile | None, _Extra]]
) -> tuple[Profile, bool, _Extra]:
    with _TRAVA_DA_MUDANCA_NO_PERFIL:
        return _mudar_no_arquivo(nome, mudar)


def _eleger_o_vencedor(
    candidatos: list[Profile],
    chave: Callable[[Profile], Any],
    *,
    incumbente: str | None,
) -> tuple[Profile, list[Profile]]:
    melhor = max(chave(p) for p in candidatos)
    empatados = [p for p in candidatos if chave(p) == melhor]
    if len(empatados) > 1 and incumbente is not None:
        for candidato in empatados:
            if ProfileManager._refers_same_profile(incumbente, candidato.name):
                return candidato, empatados
    return empatados[0], empatados


def _o_perfil_ativo_do_processo() -> str | None:
    from hefesto_dualsense4unix.daemon import passos_do_laco

    store = passos_do_laco.store_do_processo()
    nome = getattr(store, "active_profile", None)
    return nome if isinstance(nome, str) and nome else None


_DO_PROCESSO: Any = object()


def perfil_do_appid(
    appid: object,
    *,
    profiles: list[Profile] | None = None,
    incumbente: Any = _DO_PROCESSO,
) -> Profile | None:
    alvo = _chave_do_appid(appid)
    if alvo is None:
        return None
    candidatos = [
        p
        for p in (profiles if profiles is not None else load_all_profiles())
        if alvo in _appids_do_perfil(p)
    ]
    if not candidatos:
        return None
    if len(candidatos) == 1:
        return candidatos[0]
    if incumbente is _DO_PROCESSO:
        incumbente = _o_perfil_ativo_do_processo()
    vencedor, _empatados = _eleger_o_vencedor(
        candidatos,
        lambda p: (p.ponte is not None, *ProfileManager._chave_de_selecao(p)),
        incumbente=incumbente,
    )
    return vencedor


def ponte_confirmada_do_appid(
    appid: object, *, profiles: list[Profile] | None = None
) -> PonteConfirmada | None:
    profile = perfil_do_appid(appid, profiles=profiles)
    return profile.ponte if profile is not None else None


def pontes_confirmadas(
    profiles: list[Profile] | None = None,
) -> dict[str, dict[str, object]]:
    todos = list(profiles if profiles is not None else load_all_profiles())
    com_carimbo = {
        appid
        for profile in todos
        if profile.ponte is not None
        for appid in _appids_do_perfil(profile)
    }
    saida: dict[str, dict[str, object]] = {}
    for appid in sorted(com_carimbo):
        ponte = ponte_confirmada_do_appid(appid, profiles=todos)
        if ponte is not None:
            saida[str(appid)] = ponte.model_dump(mode="json")
    return saida


def _a_escolha_do_usuario_ja_carimbou(
    profile: Profile, kind: str, gamepad_flavor: object, steam_input: bool
) -> bool:
    atual = profile.ponte
    if atual is None or atual.confirmada_por != CONFIRMADA_POR_ESCOLHA:
        return False
    pedida = carimbar_ponte(
        profile, kind=kind, gamepad_flavor=gamepad_flavor, steam_input=steam_input
    ).ponte
    return pedida is not None and _mesma_ponte_carimbada(atual, pedida)


def carimbar_ponte(
    profile: Profile,
    *,
    kind: str,
    gamepad_flavor: object = None,
    steam_input: bool = False,
    por: str = CONFIRMADA_POR_GESTO,
    quando: str | None = None,
) -> Profile:
    flavor = normalizar_gamepad_flavor(gamepad_flavor) if kind == "gamepad" else None
    dados: dict[str, object] = {
        "kind": kind,
        "gamepad_flavor": flavor,
        "steam_input": bool(steam_input),
        "confirmada_por": por,
    }
    if quando is not None:
        dados["confirmada_em"] = quando
    return profile.model_copy(update={"ponte": PonteConfirmada(**dados)})  # type: ignore[arg-type]


def alinhar_o_modo_com_a_ponte(
    profile: Profile, *, kind: str, caminho: object = None
) -> Profile:
    secao = secao_do_modo_com_o_caminho(
        profile.mode, kind=kind, caminho=caminho, mascara=caminho)
    return profile.model_copy(update={"mode": secao})


KINDS_DA_PONTE_QUE_VIRAM_MODO: frozenset[str] = frozenset({"gamepad", "native"})


def o_carimbo_leva_o_modo(profile: Profile, kind: str) -> bool:
    return profile.mode is None and kind in KINDS_DA_PONTE_QUE_VIRAM_MODO


def _secao_crua(secao: ProfileModeConfig) -> dict[str, Any]:
    return dict(secao.model_dump(mode="json"))


def perfil_no_formato_da_aba_jogar(dados: dict[str, Any]) -> dict[str, Any]:
    novo = a_mascara_de_cada_controle_no_modo(dados)
    bruto = novo.get("mode")
    if isinstance(bruto, dict):
        atual = ProfileModeConfig.model_validate(bruto)
        secao = secao_do_modo_com_o_caminho(
            atual, kind=atual.kind, caminho=atual.caminho, mascara=atual.gamepad_flavor)
        if novo is dados and secao.model_dump() == atual.model_dump():
            return dados
        return {**novo, "mode": _secao_crua(secao)}
    ponte = novo.get("ponte")
    if bruto is not None or not isinstance(ponte, dict):
        return novo
    kind = ponte.get("kind")
    if not isinstance(kind, str) or kind not in KINDS_DA_PONTE_QUE_VIRAM_MODO:
        return novo
    mascara = ponte.get("gamepad_flavor") if kind == "gamepad" else None
    secao = secao_do_modo_com_o_caminho(None, kind=kind, mascara=mascara)
    return {**novo, "mode": _secao_crua(secao)}


def secao_do_modo_com_o_caminho(
    atual: ProfileModeConfig | None,
    *,
    kind: str,
    caminho: object = None,
    mascara: object = None,
    arranjo: object = None,
) -> ProfileModeConfig:
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        normalizar_caminho,
        normalizar_modo,
        par_da_secao_do_gamepad,
    )

    campos: dict[str, object] = {} if atual is None else atual.model_dump()
    campos["kind"] = kind
    if kind == "gamepad":
        if normalizar_caminho(caminho) is None and normalizar_modo(mascara) is None:
            caminho, mascara = campos.get("caminho"), campos.get("gamepad_flavor")
        campos["caminho"], campos["gamepad_flavor"] = par_da_secao_do_gamepad(caminho, mascara)
    else:
        campos["caminho"] = None
    if kind == "desktop" and arranjo in ARRANJOS_DO_DESKTOP:
        campos["arranjo"] = arranjo
    return ProfileModeConfig(**campos)  # type: ignore[arg-type]


MODO_QUE_O_ESTILO_TIRA = "desktop"


def secao_do_modo_do_estilo(
    atual: ProfileModeConfig | None, modo_do_estilo: str | None, arranjo: str | None = None
) -> tuple[bool, ProfileModeConfig | None]:
    if modo_do_estilo:
        return True, secao_do_modo_com_o_caminho(atual, kind=modo_do_estilo, arranjo=arranjo)
    if getattr(atual, "kind", None) == MODO_QUE_O_ESTILO_TIRA:
        return True, None
    if atual is not None and atual.arranjo is not None:
        return True, atual.model_copy(update={"arranjo": None})
    return False, atual


def nome_do_perfil_que_grava(do_daemon: object) -> str | None:
    if isinstance(do_daemon, str) and do_daemon:
        return do_daemon
    try:
        from hefesto_dualsense4unix.profiles.loader import load_profile as _carregar
        from hefesto_dualsense4unix.utils.session import resolve_boot_profile

        do_disco = resolve_boot_profile()
        if not isinstance(do_disco, str) or not do_disco:
            return None
        _carregar(do_disco)
    except Exception as exc:
        logger.debug("perfil_que_grava_sem_perna_de_disco", err=str(exc))
        return None
    return do_disco


def secao_do_mouse_da_navegacao(
    atual: ProfileMouseConfig | None,
    *,
    ligado: bool,
    velocidades: tuple[int, int] | None = None,
) -> ProfileMouseConfig:
    if atual is not None:
        campos: dict[str, object] = atual.model_dump()
    elif velocidades is not None:
        campos = _velocidades_que_nao_sao_do_computador(velocidades)
    else:
        campos = {}
    campos["enabled"] = bool(ligado)
    return ProfileMouseConfig(**campos)  # type: ignore[arg-type]


def _velocidades_que_nao_sao_do_computador(
    velocidades: tuple[int, int],
) -> dict[str, object]:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
        velocidades_do_computador,
    )

    do_computador = velocidades_do_computador()
    return {
        campo: viva
        for campo, viva, do_pc in zip(
            ("speed", "scroll_speed"), velocidades, do_computador, strict=True)
        if do_pc is None
    }


def gravar_o_modo_no_perfil_ativo(
    nome: str | None,
    *,
    kind: str,
    caminho: object = None,
    mascara: object = None,
    arranjo: object = None,
    porta: str,
    mouse_ligado: bool | None = None,
    velocidades: tuple[int, int] | None = None,
    appid_do_jogo: object = None,
    steam_input: bool = False,
) -> Profile | None:
    if not nome:
        return None
    profile = load_profile(nome)
    antes = profile.mode
    depois = secao_do_modo_com_o_caminho(
        antes, kind=kind, caminho=caminho, mascara=mascara,
        arranjo=arranjo if getattr(antes, "arranjo", None) else None)
    mudou: dict[str, Any] = {}
    if antes is None or antes.model_dump() != depois.model_dump():
        mudou["mode"] = depois
    carimbo = _carimbo_da_escolha(
        profile, depois, appid_do_jogo=appid_do_jogo, steam_input=steam_input
    )
    if carimbo is not None:
        mudou["ponte"] = carimbo
    if mouse_ligado is not None:
        mouse = secao_do_mouse_da_navegacao(
            profile.mouse,
            ligado=mouse_ligado,
            velocidades=velocidades,
        )
        if profile.mouse is None or profile.mouse.model_dump() != mouse.model_dump():
            mudou["mouse"] = mouse
    if not mudou:
        return profile
    novo = profile.model_copy(update=mudou)
    save_profile(novo, origem=porta)
    logger.info(
        "modo_escolhido_gravado_no_perfil",
        profile=novo.name,
        kind=kind,
        caminho=depois.caminho,
        mascara=depois.gamepad_flavor,
        porta=porta,
        **({"mouse_enabled": mudou["mouse"].enabled} if "mouse" in mudou else {}),
        **({"ponte_confirmada_por": carimbo.confirmada_por} if carimbo else {}),
    )
    return novo


def o_modo_vai_ao_computador(nome: object, appid_do_jogo: object) -> bool:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import COMPUTADOR
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    if appid_do_jogo is not None:
        return False
    return not nome or (isinstance(nome, str) and mesmo_slug(nome, COMPUTADOR))


def gravar_o_modo_escolhido_no_computador(
    nome: str | None,
    *,
    kind: str,
    caminho: object = None,
    mascara: object = None,
    arranjo: object = None,
) -> ProfileModeConfig | None:
    if e_o_freestyle(nome):
        return None
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    modo = secao_do_modo_com_o_caminho(
        opc.o_computador().global_.mode, kind=kind, caminho=caminho, mascara=mascara,
        arranjo=arranjo)
    if opc.gravar_o_modo_escolhido(modo):
        logger.info("modo_escolhido_gravado_no_computador", kind=modo.kind,
                    caminho=modo.caminho, mascara=modo.gamepad_flavor)
    return modo


def _carimbo_da_escolha(
    profile: Profile,
    modo: ProfileModeConfig,
    *,
    appid_do_jogo: object,
    steam_input: bool,
) -> PonteConfirmada | None:
    if appid_do_jogo is None:
        return None
    do_jogo = perfil_do_appid(appid_do_jogo)
    if do_jogo is None or do_jogo.name != profile.name:
        return None
    if modo.kind == "gamepad" and modo.caminho is None:
        return None
    novo = carimbar_ponte(
        profile,
        kind=modo.kind,
        gamepad_flavor=modo.caminho,
        steam_input=steam_input,
        por=CONFIRMADA_POR_ESCOLHA,
    ).ponte
    atual = profile.ponte
    if (
        novo is not None
        and atual is not None
        and atual.confirmada_por == CONFIRMADA_POR_ESCOLHA
        and _mesma_ponte_carimbada(atual, novo)
    ):
        return None
    return novo


def _mesma_ponte_carimbada(a: PonteConfirmada, b: PonteConfirmada) -> bool:
    return (a.kind, a.gamepad_flavor, a.steam_input) == (
        b.kind, b.gamepad_flavor, b.steam_input)


def gravar_a_navegacao_no_perfil_ativo(
    nome: str | None,
    *,
    ligado: bool,
    porta: str,
    velocidades: tuple[int, int] | None = None,
) -> Profile | None:
    if not nome:
        return None
    profile = load_profile(nome)
    mouse = secao_do_mouse_da_navegacao(
        profile.mouse, ligado=ligado, velocidades=velocidades
    )
    mudou: dict[str, Any] = {}
    if profile.mouse is None or profile.mouse.model_dump() != mouse.model_dump():
        mudou["mouse"] = mouse
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    if opc.sobrepoe(profile, "teclado"):
        if profile.teclado_emulado is not bool(ligado):
            mudou["teclado_emulado"] = bool(ligado)
    elif opc.o_computador().global_.teclado_emulado is not bool(ligado):
        opc.gravar("teclado", {"teclado_emulado": bool(ligado)}, origem=porta)
    if not mudou:
        return profile
    novo = profile.model_copy(update=mudou)
    save_profile(novo, origem=porta)
    logger.info(
        "status_da_navegacao_gravado_no_perfil",
        profile=novo.name,
        ligado=bool(ligado),
        porta=porta,
        secoes=sorted(mudou),
    )
    return novo


def chave_de_peca_que_grava(alvo: str) -> str | None:
    from hefesto_dualsense4unix.broker.hidraw_broker import VPAD_UNIQ_PREFIX
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    chave = norm_mac(alvo)
    if not chave or len(chave) != 12:
        return None
    if chave.startswith(VPAD_UNIQ_PREFIX):
        return None
    return chave


def _estado_da_secao(valor: object) -> str:
    return valor if isinstance(valor, str) else "aplicado"


def resolve_key_bindings(
    raw: dict[str, list[str]] | None,
) -> dict[str, KeyBinding]:
    if raw is None:
        return dict(DEFAULT_BUTTON_BINDINGS)
    return {button: tuple(tokens) for button, tokens in raw.items()}


def _to_key_bindings(profile: Profile) -> dict[str, KeyBinding]:
    return resolve_key_bindings(profile.key_bindings)


_LADOS_DO_GATILHO = (("left", "esquerdo"), ("right", "direito"))


def _gatilhos_recusados(profile: Profile) -> list[str]:
    recusados: list[str] = []
    for lado, nome in _LADOS_DO_GATILHO:
        motivo = getattr(profile.triggers, lado).motivo_da_recusa
        if motivo:
            recusados.append(f"{nome} ({motivo})")
    for uniq, cfg in sorted((profile.controllers or {}).items()):
        if cfg.triggers is None:
            continue
        for lado, nome in _LADOS_DO_GATILHO:
            if lado not in cfg.triggers.model_fields_set:
                continue
            motivo = getattr(cfg.triggers, lado).motivo_da_recusa
            if motivo:
                recusados.append(f"{uniq} {nome} ({motivo})")
    return recusados


def _controllers_to_specs(
    controllers: dict[str, ControllerOverrides] | None,
    global_leds: LedsConfig | None = None,
) -> dict[str, OutputSpec]:
    out: dict[str, OutputSpec] = {}
    for uniq, cfg in (controllers or {}).items():
        trigger_left: TriggerEffect | None = None
        trigger_right: TriggerEffect | None = None
        if cfg.triggers is not None:
            lados = cfg.triggers.model_fields_set
            if "left" in lados:
                trigger_left = build_from_name(
                    cfg.triggers.left.mode, cfg.triggers.left.params
                )
            if "right" in lados:
                trigger_right = build_from_name(
                    cfg.triggers.right.mode, cfg.triggers.right.params
                )
        led: tuple[int, int, int] | None = None
        player_leds: tuple[bool, bool, bool, bool, bool] | None = None
        brilho_das_luzes: int | None = None
        if cfg.leds is not None:
            campos = cfg.leds.model_fields_set
            if "lightbar" in campos or _brilho_materializa_cor(cfg, global_leds):
                rgb = (
                    cfg.leds.lightbar
                    if "lightbar" in campos or global_leds is None
                    else global_leds.lightbar
                )
                brilho = (
                    cfg.leds.lightbar_brightness
                    if "lightbar_brightness" in campos or global_leds is None
                    else global_leds.lightbar_brightness
                )
                settings = LedSettings(
                    lightbar=rgb, brightness_level=float(brilho)
                )
                led = (
                    None
                    if cor_escolhida(rgb) is None
                    else settings.apply_brightness(settings.brightness_level).lightbar
                )
            if "player_leds" in campos:
                player_leds = _to_led_settings(cfg.leds).player_leds
            if "player_led_brightness" in campos:
                brilho_das_luzes = degrau_do_brilho_das_luzes(
                    cfg.leds.player_led_brightness
                )
        if (
            trigger_left is None
            and trigger_right is None
            and led is None
            and player_leds is None
            and brilho_das_luzes is None
        ):
            continue
        out[uniq] = OutputSpec(
            trigger_left=trigger_left,
            trigger_right=trigger_right,
            led=led,
            player_leds=player_leds,
            player_led_brightness=brilho_das_luzes,
        )
    return out


def _controllers_na_economia(
    controllers: dict[str, ControllerOverrides] | None,
    profile: Profile,
    mesa: bool,
    em_economia: frozenset[str] = frozenset(),
) -> dict[str, ControllerOverrides]:
    herdar = not mesa
    rumble = getattr(profile, "rumble", None)
    politica = getattr(rumble, "policy", None)
    custom = getattr(rumble, "custom_mult", None)
    todos: dict[str, ControllerOverrides] = dict(controllers or {})
    for uniq in sorted(em_economia):
        todos.setdefault(uniq, ControllerOverrides())
    out: dict[str, ControllerOverrides] = {}
    for uniq, cfg in todos.items():
        if not economia_vale(uniq in em_economia, mesa):
            out[uniq] = cfg
            continue
        out[uniq] = cfg.model_copy(
            update={
                "leds": leds_na_economia(
                    cfg.leds, profile.leds if herdar else None
                ),
                "triggers": gatilhos_na_economia(
                    cfg.triggers, profile.triggers if herdar else None
                ),
                "rumble": vibracao_na_economia(
                    cfg.rumble, politica, custom, mesa=mesa
                ),
            }
        )
    return out


def _perfil_na_economia(
    profile: Profile,
    mesa: bool,
    em_economia: frozenset[str] = frozenset(),
) -> Profile:
    if not mesa and not em_economia:
        return profile
    update: dict[str, Any] = {
        "controllers": _controllers_na_economia(
            profile.controllers, profile, mesa, em_economia
        ),
    }
    if mesa:
        update["leds"] = leds_do_perfil_na_economia(profile.leds)
        update["triggers"] = gatilhos_do_perfil_na_economia(profile.triggers)
    return profile.model_copy(update=update)


def _controllers_to_procedencias(
    controllers: dict[str, ControllerOverrides] | None,
) -> dict[str, object]:
    out: dict[str, object] = {}
    for uniq, cfg in (controllers or {}).items():
        if cfg.leds is None or "lightbar" not in cfg.leds.model_fields_set:
            continue
        numero = cfg.leds.lightbar_para_o_numero
        out[uniq] = LEGADO if numero is None else int(numero)
    return out


def _publicar_camada(
    publicar: Any,
    overrides: dict[str, OutputSpec],
    procedencias: dict[str, object],
) -> None:
    try:
        publicar(overrides or None, procedencias=procedencias or None)
    except TypeError:
        publicar(overrides or None)


def _aplicar_com_procedencia(
    aplicar: Any, uniq: str, spec: OutputSpec, procedencia: object
) -> None:
    try:
        aplicar(uniq, spec, procedencia_da_cor=procedencia)
    except TypeError:
        aplicar(uniq, spec)


def _brilho_materializa_cor(
    cfg: ControllerOverrides, global_leds: LedsConfig | None
) -> bool:
    if cfg.leds is None or "lightbar_brightness" not in cfg.leds.model_fields_set:
        return False
    return global_leds is None or float(global_leds.lightbar_brightness) <= 0.0


def _controllers_to_led_scales(
    controllers: dict[str, ControllerOverrides] | None,
    global_leds: LedsConfig | None = None,
) -> dict[str, float]:
    out: dict[str, float] = {}
    if global_leds is None:
        return out
    base = float(global_leds.lightbar_brightness)
    if base <= 0.0:
        return out
    for uniq, cfg in (controllers or {}).items():
        if cfg.leds is None:
            continue
        if "lightbar_brightness" not in cfg.leds.model_fields_set:
            continue
        fator = float(cfg.leds.lightbar_brightness) / base
        if fator == 1.0:
            continue
        out[uniq] = fator
    return out


_RUMBLE_POLICY_PADRAO = "balanceado"

VOLUME_DO_PADRAO = volume_do_percentual(100)


def fator_da_unidade(
    policy_da_peca: str | None,
    policy_global: str | None,
    custom_da_peca: float | None = None,
    custom_global: float | None = None,
) -> float | None:
    base = _mult_da_vibracao(policy_global or _RUMBLE_POLICY_PADRAO, custom_global)
    if base is None or base <= 0.0:
        return None
    mult = _mult_da_vibracao(policy_da_peca, custom_da_peca)
    return None if mult is None else mult / base


def peca_com_forca_propria(rumble: Any) -> bool:
    if isinstance(rumble, dict):
        policy, custom = rumble.get("policy"), rumble.get("custom_mult")
    else:
        policy, custom = getattr(rumble, "policy", None), getattr(rumble, "custom_mult", None)
    try:
        return _mult_da_vibracao(policy, custom) is not None
    except (TypeError, ValueError):
        return False


def _controllers_to_rumble_scales(
    controllers: dict[str, ControllerOverrides] | None,
    global_rumble: Any | None = None,
) -> dict[str, float]:
    out: dict[str, float] = {}
    policy_global = getattr(global_rumble, "policy", None) or _RUMBLE_POLICY_PADRAO
    custom_global = getattr(global_rumble, "custom_mult", None)
    base = _mult_da_vibracao(policy_global, custom_global)
    for uniq, cfg in (controllers or {}).items():
        if cfg.rumble is None or not peca_com_forca_propria(cfg.rumble):
            continue
        if base is None or base <= 0.0:
            logger.info(
                "escala_de_vibracao_pulada_base_movel",
                uniq=uniq,
                policy_global=policy_global,
            )
            continue
        fator = fator_da_unidade(
            cfg.rumble.policy, policy_global, cfg.rumble.custom_mult, custom_global
        )
        if fator is None or fator == 1.0:
            continue
        out[uniq] = fator
    return out


def _base_da_vibracao(global_rumble: Any | None) -> float | None:
    policy_global = getattr(global_rumble, "policy", None) or _RUMBLE_POLICY_PADRAO
    return _mult_da_vibracao(policy_global, getattr(global_rumble, "custom_mult", None))


def _controllers_to_trigger_scales(
    controllers: dict[str, ControllerOverrides] | None,
) -> dict[str, float]:
    out: dict[str, float] = {}
    for uniq, cfg in (controllers or {}).items():
        intensidade = cfg.triggers.intensidade if cfg.triggers is not None else None
        if intensidade is None or intensidade == 1.0:
            continue
        out[uniq] = float(intensidade)
    return out


def _to_led_settings(leds: LedsConfig) -> LedSettings:
    player_leds_tuple: tuple[bool, bool, bool, bool, bool] = (
        leds.player_leds[0],
        leds.player_leds[1],
        leds.player_leds[2],
        leds.player_leds[3],
        leds.player_leds[4],
    )
    return LedSettings(
        lightbar=leds.lightbar,
        brightness_level=float(leds.lightbar_brightness),
        player_leds=player_leds_tuple,
    )


_O_SOM_DO_ESTILO_SEM_FALTA = frozenset(
    {"aplicado", "devolvido", "pedido", "ignorado_o_jogo_manda", "ignorado_com_fone"}
)


def _faltas_do_som_do_estilo(do_estilo: dict[str, str], relatorio: dict[str, str]) -> None:
    for chave, estado in do_estilo.items():
        if estado in _O_SOM_DO_ESTILO_SEM_FALTA:
            continue
        prefixo, _, uniq = chave.partition(":")
        relatorio[f"{'speaker' if prefixo == 'som_estilo' else 'mic'}:{uniq}"] = estado


def _receita_do_estilo_no_automatico(profile: Profile) -> Any:
    if getattr(profile, "controles_modo", None) != MODO_AUTOMATICO:
        return None
    chave = chave_do_catalogo(getattr(profile, "estilo", None))
    estilo = ESTILOS_POR_CHAVE.get(chave) if isinstance(chave, str) else None
    return getattr(estilo, "receita_invisivel", None)


def _secao_de_som_do_controle(profile: Profile, uniq: str) -> Any:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    chave = norm_mac(str(uniq)) or str(uniq)
    dele = (getattr(profile, "controllers", None) or {}).get(chave)
    doele = getattr(dele, "speaker", None) if dele is not None else None
    return doele if doele is not None else getattr(profile, "speaker", None)


def pontes_do_som_do_daemon(daemon: Any) -> PontesDoSom | None:
    if daemon is None:
        return None
    import asyncio
    from functools import partial

    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    def _mesmo(a: object, b: object) -> bool:
        return bool(a) and bool(b) and (
            a == b or (norm_mac(str(a)) is not None and norm_mac(str(a)) == norm_mac(str(b)))
        )

    def _vpad_de(uniq: str) -> Any:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import controles_do_daemon

        for controle in controles_do_daemon(daemon):
            if _mesmo(controle.uniq, uniq):
                return controle.vpad
        return None

    def conectados() -> list[str]:
        alvos = getattr(getattr(daemon, "controller", None), "alvos_conectados", None)
        if not callable(alvos):
            return []
        vistos = alvos()
        if not isinstance(vistos, dict):
            return []
        return list(dict.fromkeys(str(u) for u in vistos.values() if u))

    def fone(uniq: str) -> bool | None:
        jack = getattr(_vpad_de(uniq), "jack", None)
        if not isinstance(jack, dict) or "fone" not in jack:
            return None
        return bool(jack["fone"])

    def jogo_no_alto_falante(uniq: str) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import JANELA_DO_JOGO_S

        visto = getattr(_vpad_de(uniq), "visto_ha_s", None)
        ha = visto.get("audio_do_jogo") if isinstance(visto, dict) else None
        return ha is not None and float(ha) <= JANELA_DO_JOGO_S

    def escolher_a_fonte(uniq: str, fonte: str) -> bool:
        sub = getattr(daemon, "_alto_falante_subsystem", None)
        escolher = getattr(sub, "escolher_a_fonte", None)
        return bool(escolher(uniq, fonte)) if callable(escolher) else False

    def abrir_o_microfone(uniq: str) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
            agendar_o_nascimento_do_microfone,
        )

        try:
            asyncio.get_running_loop()
        except RuntimeError:
            laco = getattr(getattr(daemon, "bus", None), "_loop", None)
            if laco is None or laco.is_closed():
                return False
            laco.call_soon_threadsafe(
                partial(agendar_o_nascimento_do_microfone, daemon, uniq=uniq)
            )
            return True
        return agendar_o_nascimento_do_microfone(daemon, uniq=uniq) is not None

    memoria = getattr(daemon, "_fonte_posta_pelo_estilo", None)
    if not isinstance(memoria, dict):
        memoria = {}
        daemon._fonte_posta_pelo_estilo = memoria
    return PontesDoSom(
        conectados=conectados,
        fone=fone,
        jogo_no_alto_falante=jogo_no_alto_falante,
        escolher_a_fonte=escolher_a_fonte,
        abrir_o_microfone=abrir_o_microfone,
        do_estilo=memoria,
    )


APPLIERS_DO_DAEMON: tuple[tuple[str, str], ...] = (
    ("mouse_applier", "apply_profile_mouse"),
    ("suppression_applier", "apply_profile_suppression"),
    ("mode_applier", "apply_profile_mode"),
    ("rumble_policy_applier", "apply_profile_rumble_policy"),
    ("rumble_passthrough_applier", "apply_profile_rumble_passthrough"),
    ("speaker_applier", "apply_profile_speaker"),
    ("mic_applier", "apply_profile_mic"),
)


SECAO_DO_APPLIER: dict[str, str] = {
    "mouse_applier": "mouse",
    "suppression_applier": "suppress_desktop_emulation",
    "mode_applier": "mode",
    "rumble_policy_applier": "rumble.policy",
    "rumble_passthrough_applier": "rumble.passthrough",
    "speaker_applier": "speaker",
    "mic_applier": "mic",
}


HERDA_DO_DAEMON: Any = object()


def _o_modo_em_vigor_do_daemon(daemon: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.daemon.subsystems.hotkey import secao_do_modo_vigente

    return secao_do_modo_vigente(daemon)


def _canal_do_ps(daemon: Any) -> Callable[[str | None], None]:
    def _empurra(token: str | None) -> None:
        if daemon is None:
            return
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import definir_acao_do_ps

        definir_acao_do_ps(daemon, token)

    return _empurra


def gerente_do_daemon(
    daemon: Any,
    *,
    controller: Any = None,
    store: Any = None,
    mode_applier: Any = HERDA_DO_DAEMON,
) -> ProfileManager:
    argumentos: dict[str, Any] = {
        "controller": controller if controller is not None else daemon.controller,
        "keyboard_device_provider": lambda: getattr(daemon, "_keyboard_device", None),
        "mouse_device_provider": lambda: getattr(daemon, "_mouse_device", None),
        "ps_action_sink": _canal_do_ps(daemon),
    }
    if store is not None:
        argumentos["store"] = store
    for parametro, atributo in APPLIERS_DO_DAEMON:
        argumentos[parametro] = getattr(daemon, atributo, None)
    argumentos["som_do_estilo"] = pontes_do_som_do_daemon(daemon)
    argumentos["modo_em_vigor"] = lambda: _o_modo_em_vigor_do_daemon(daemon)
    if mode_applier is not HERDA_DO_DAEMON:
        argumentos["mode_applier"] = mode_applier
    _avisa_secoes_sem_applier(
        argumentos,
        declarados=(
            () if mode_applier is HERDA_DO_DAEMON else ("mode_applier",)
        ),
    )
    return ProfileManager(**argumentos)


def _controllers_to_miras(
    controllers: dict[str, Any] | None,
    movimento_do_perfil: Any,
    *,
    relatorio: dict[str, str] | None = None,
) -> dict[str, Any]:
    from hefesto_dualsense4unix.core.roteador_de_movimento import (
        ArranjoRecusadoError,
        arranjo_da_peca,
    )

    mapa: dict[str, Any] = {}
    for uniq, cfg in (controllers or {}).items():
        secao = getattr(cfg, "movimento", None)
        if secao is None:
            continue
        try:
            mapa[str(uniq)] = arranjo_da_peca(movimento_do_perfil, secao)
        except ArranjoRecusadoError as exc:
            logger.warning("movimento_da_peca_recusado", uniq=str(uniq), err=str(exc))
            mapa[str(uniq)] = None
            if relatorio is not None:
                relatorio[f"movimento:{uniq}"] = "falhou"
    return mapa


def _avisa_secoes_sem_applier(
    argumentos: dict[str, Any],
    *,
    declarados: tuple[str, ...] = (),
) -> list[str]:
    considerados = [
        parametro
        for parametro, _atributo in APPLIERS_DO_DAEMON
        if parametro not in declarados
    ]
    ausentes = [
        parametro for parametro in considerados if argumentos.get(parametro) is None
    ]
    orfas = sorted(
        SECAO_DO_APPLIER.get(parametro, parametro) for parametro in ausentes
    )
    if ausentes and len(ausentes) < len(considerados):
        logger.warning(
            "gerente_com_secao_sem_applier",
            secoes=orfas,
            appliers=sorted(ausentes),
        )
    return orfas


__all__ = [
    "APPLIERS_DO_DAEMON",
    "HERDA_DO_DAEMON",
    "MOTIVO_JOGO_SEM_PERFIL_PROPRIO",
    "MOTIVO_SELECIONADO",
    "MOTIVO_SEM_CANDIDATO",
    "SECAO_DO_APPLIER",
    "OFreestyleMandaError",
    "OutraAtivacaoEntrouError",
    "PontesDoSom",
    "ProfileManager",
    "_controllers_to_led_scales",
    "_controllers_to_procedencias",
    "_controllers_to_specs",
    "_estado_da_secao",
    "_to_key_bindings",
    "_to_led_settings",
    "e_o_freestyle",
    "gerente_do_daemon",
    "gravar_o_modo_escolhido_no_computador",
    "ligar_o_freestyle",
    "mudar_o_perfil",
    "o_carimbo_leva_o_modo",
    "o_freestyle_manda",
    "o_modo_vai_ao_computador",
    "os_perfis_de_escolher",
    "peca_com_forca_propria",
    "perfil_no_formato_da_aba_jogar",
    "pontes_do_som_do_daemon",
    "resolve_key_bindings",
]
