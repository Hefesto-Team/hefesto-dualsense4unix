from __future__ import annotations

import asyncio
import contextlib
import datetime as _dt
import itertools
import os
import threading
import time
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
from hefesto_dualsense4unix.core.numeros_da_sony import (
    PAR_DUALSENSE_FISICO,
    PAR_NINTENDO_PRO,
    PAR_XBOX360,
    ROUPA_COMUM,
    ROUPA_EDGE,
    ROUPA_FORA_DO_JOGO,
    VENDOR_SONY,
    roupa_normalizada,
)
from hefesto_dualsense4unix.integrations import ponte_escada, ponte_tentativa
from hefesto_dualsense4unix.integrations.envs_do_lancamento import ENV_ALLOWLIST
from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class
from hefesto_dualsense4unix.utils.leitura_pela_assinatura import (
    Assinatura,
    LeituraPelaAssinatura,
    assinatura,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.processos import pid_vivo
from hefesto_dualsense4unix.utils.xdg_paths import launch_env_dir

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)

PAR_STEAM_INPUT_VIRTUAL = (0x28DE, 0x11FF)

_MASCARAS_SO_EVDEV = frozenset({"xbox", "nintendo"})


def _par_vidpid(par: Any) -> tuple[int, int] | None:
    try:
        vid, pid = par
    except (TypeError, ValueError):
        return None
    if isinstance(vid, bool) or isinstance(pid, bool):
        return None
    if not isinstance(vid, int) or not isinstance(pid, int):
        return None
    if not (0 <= vid <= 0xFFFF) or not (0 <= pid <= 0xFFFF):
        return None
    return vid, pid


def compor_lista_vidpid(pares: Iterable[tuple[int, int]], *, maiusculas: bool) -> str:
    molde = "0x%04X/0x%04X" if maiusculas else "0x%04x/0x%04x"
    vistos: set[tuple[int, int]] = set()
    saida: list[str] = []
    for par in pares:
        normal = _par_vidpid(par)
        if normal is None:
            logger.warning("launch_env_par_vidpid_descartado", par=str(par))
            continue
        if normal in vistos:
            continue
        vistos.add(normal)
        saida.append(molde % normal)
    return ",".join(saida)


def valor_ignore_devices(pares: Iterable[tuple[int, int]]) -> str:
    return compor_lista_vidpid(pares, maiusculas=False)


def valor_disable_hidraw(pares: Iterable[tuple[int, int]]) -> str:
    return compor_lista_vidpid(pares, maiusculas=True)


_IGNORE_VALUE = valor_ignore_devices(
    (PAR_DUALSENSE_FISICO, PAR_STEAM_INPUT_VIRTUAL)
)

_DISABLE_HIDRAW_VALUE = valor_disable_hidraw((PAR_DUALSENSE_FISICO,))


def _listas_sem_a_roupa(roupa: int) -> tuple[str, str]:
    par_da_roupa = (VENDOR_SONY, roupa_normalizada(roupa))
    pares = (PAR_DUALSENSE_FISICO, PAR_STEAM_INPUT_VIRTUAL)
    ignore = [p for p in pares if p != par_da_roupa]
    disable = [p for p in (PAR_DUALSENSE_FISICO,) if p != par_da_roupa]
    return valor_ignore_devices(ignore), valor_disable_hidraw(disable)


PAR_DA_MASCARA: dict[str, tuple[int, int]] = {
    "xbox": PAR_XBOX360,
    "nintendo": PAR_NINTENDO_PRO,
}


def _com_os_de_fora(
    ignore: str, externos: Sequence[tuple[int, int]], vestido: tuple[int, int]
) -> str:
    extra = valor_ignore_devices(p for p in externos if p != vestido)
    if not extra:
        return ignore
    return ",".join(v for v in (ignore, extra) if v)


WRAPPER_MARKER_WINDOW_SEC = 900.0

LAUNCH_ARM_WINDOW_SEC = 60.0

JANELA_DE_SOSSEGO_SEC = 0.6


IGNORADO_DISPUTA_DA_ALLOWLIST = "ignorado_disputa_allowlist"


def _read_kv_int_fields(path: Path) -> dict[str, int]:
    if _ode.armado():
        try:
            return _MARCADORES_PELA_ASSINATURA.ler(path)
        except OSError:
            return {}
        except Exception:
            logger.debug("wrapper_marker_read_falhou", exc_info=True)
            return {}
    return _read_kv_int_fields_do_disco(path)


def _read_kv_int_fields_do_disco(path: Path) -> dict[str, int]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    except Exception:
        logger.debug("wrapper_marker_read_falhou", exc_info=True)
        return {}
    return _campos_do_marker(text)


def _decodificar_o_marker(path: Path) -> dict[str, int]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    return _campos_do_marker(text)


def _campos_do_marker(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for line in text.splitlines():
        key, _, value = line.partition("=")
        value = value.strip()
        if value.isdigit():
            out[key] = int(value)
    return out


_MARCADORES_PELA_ASSINATURA: LeituraPelaAssinatura[dict[str, int]] = LeituraPelaAssinatura(
    _decodificar_o_marker, copiar=dict
)
_ode.ao_desarmar(_MARCADORES_PELA_ASSINATURA.esquecer)


def assinatura_do_ultimo_lancamento(base_dir: Path | None = None) -> Assinatura | None:
    return assinatura((base_dir if base_dir is not None else launch_env_dir()) / "last_run")


def read_last_run_marker(base_dir: Path | None = None) -> tuple[int, int] | None:
    path = (base_dir if base_dir is not None else launch_env_dir()) / "last_run"
    return _o_marker_dos_campos(_read_kv_int_fields(path))


def _o_marker_dos_campos(fields: Mapping[str, int]) -> tuple[int, int] | None:
    appid = fields.get("appid")
    epoch = fields.get("epoch")
    if appid is None or epoch is None or appid <= 0:
        return None
    return appid, epoch


def read_last_run_pid(base_dir: Path | None = None) -> int | None:
    path = (base_dir if base_dir is not None else launch_env_dir()) / "last_run"
    return _read_kv_int_fields(path).get("pid")


def read_last_exit_marker(base_dir: Path | None = None) -> int | None:
    path = (base_dir if base_dir is not None else launch_env_dir()) / "last_exit"
    return _read_kv_int_fields(path).get("epoch")


def read_last_exit_pid(base_dir: Path | None = None) -> int | None:
    path = (base_dir if base_dir is not None else launch_env_dir()) / "last_exit"
    return _read_kv_int_fields(path).get("pid")


ARQUIVO_DA_ENTREGA = "entregue"

ARQUIVO_DA_FONTE = "fonte_do_ambiente"

FONTE_DO_DAEMON = "daemon"


@dataclass(frozen=True)
class EntregaDoAmbiente:
    appid: int
    epoch: int
    cobertura: bool
    vpads: int
    fisicos: int

    def como_texto(self) -> str:
        return (
            f"appid={self.appid}\nepoch={self.epoch}\ncobertura={int(self.cobertura)}\n"
            f"vpads={self.vpads}\nfisicos={self.fisicos}\n"
        )


def read_a_entrega(base_dir: Path | None = None) -> EntregaDoAmbiente | None:
    path = (base_dir if base_dir is not None else launch_env_dir()) / ARQUIVO_DA_ENTREGA
    campos = _read_kv_int_fields(path)
    if not {"appid", "epoch", "cobertura", "vpads", "fisicos"} <= campos.keys():
        return None
    return EntregaDoAmbiente(
        campos["appid"], campos["epoch"], bool(campos["cobertura"]),
        campos["vpads"], campos["fisicos"],
    )


def _decodificar_a_fonte(path: Path) -> dict[str, str]:
    try:
        texto = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    return dict(linha.partition("=")[::2] for linha in texto.splitlines() if "=" in linha)


_FONTE_PELA_ASSINATURA: LeituraPelaAssinatura[dict[str, str]] = LeituraPelaAssinatura(
    _decodificar_a_fonte, copiar=dict
)
_ode.ao_desarmar(_FONTE_PELA_ASSINATURA.esquecer)


def _ler_os_campos_da_fonte(path: Path) -> dict[str, str]:
    try:
        if _ode.armado():
            return _FONTE_PELA_ASSINATURA.ler(path)
        return _decodificar_a_fonte(path)
    except OSError:
        return {}


def read_a_fonte(base_dir: Path | None = None) -> tuple[int, str, int] | None:
    path = (base_dir if base_dir is not None else launch_env_dir()) / ARQUIVO_DA_FONTE
    campos = _ler_os_campos_da_fonte(path)
    appid, fonte, epoch = (campos.get(k, "").strip() for k in ("appid", "fonte", "epoch"))
    if not (appid.isdigit() and epoch.isdigit() and fonte):
        return None
    return int(appid), fonte, int(epoch)


def pid_is_alive(pid: int | None) -> bool:
    return pid_vivo(pid)


def wrapper_game_running(
    *,
    marker: tuple[int, int] | None,
    exit_marker: int | None,
    pid_alive: bool,
    marker_pid: int | None = None,
    exit_pid: int | None = None,
    now: float | None = None,
    window_sec: float = WRAPPER_MARKER_WINDOW_SEC,
) -> bool:
    if marker is None:
        return False
    _, marker_epoch = marker
    moment = now if now is not None else time.time()
    if (moment - marker_epoch) > window_sec:
        return False
    if not pid_alive:
        return False
    if exit_marker is None or exit_marker < marker_epoch:
        return True
    if marker_pid is None or exit_pid is None:
        return False
    return exit_pid != marker_pid


def wrapper_used_state(
    *,
    appid: int,
    marker: tuple[int, int] | None,
    first_seen_epoch: float,
    window_sec: float = WRAPPER_MARKER_WINDOW_SEC,
) -> bool:
    if marker is None:
        return False
    marker_appid, marker_epoch = marker
    if marker_appid != appid:
        return False
    return (first_seen_epoch - marker_epoch) <= window_sec


def steam_input_appids(path: Path | None = None) -> set[int]:
    try:
        from hefesto_dualsense4unix.integrations.steam_launch_options import (
            steam_input_allowlist_path,
        )

        caminho = path if path is not None else steam_input_allowlist_path()
        if _ode.armado():
            return _ALLOWLIST_PELA_ASSINATURA.ler(caminho)
        return _decodificar_a_allowlist(caminho)
    except Exception:
        logger.debug("steam_input_allowlist_indisponivel", exc_info=True)
        return set()


def _decodificar_a_allowlist(path: Path) -> set[int]:
    from hefesto_dualsense4unix.integrations.steam_launch_options import (
        parse_steam_input_allowlist,
    )
    try:
        texto = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return set()
    return {int(token) for token in parse_steam_input_allowlist(texto) if token.isdigit()}


_ALLOWLIST_PELA_ASSINATURA: LeituraPelaAssinatura[set[int]] = LeituraPelaAssinatura(
    _decodificar_a_allowlist, copiar=set
)
_ode.ao_desarmar(_ALLOWLIST_PELA_ASSINATURA.esquecer)


def launch_session_appid(
    *, base_dir: Path | None = None, now: float | None = None
) -> int | None:
    marker = read_last_run_marker(base_dir)
    if marker is None:
        return None
    return _appid_da_sessao(
        marker,
        read_last_run_pid(base_dir),
        read_last_exit_marker(base_dir),
        read_last_exit_pid(base_dir),
        now,
    )


def _appid_da_sessao(
    marker: tuple[int, int],
    marker_pid: int | None,
    exit_marker: int | None,
    exit_pid: int | None,
    now: float | None,
) -> int | None:
    vivo = wrapper_game_running(
        marker=marker,
        exit_marker=exit_marker,
        pid_alive=pid_is_alive(marker_pid),
        marker_pid=marker_pid,
        exit_pid=exit_pid,
        now=now,
    )
    return marker[0] if vivo else None


def _sessao_da_folha(folha: FolhaDoLancamento, now: float | None) -> int | None:
    if folha.marker is None:
        return None
    return _appid_da_sessao(
        folha.marker, folha.marker_pid, folha.exit_marker, folha.exit_pid, now
    )


_CLASSES_CEGAS: frozenset[str] = frozenset({"", "unknown"})


def _leitura_cega(wm_class: str | None) -> bool:
    if wm_class is None:
        return True
    normalizada = wm_class.strip().casefold()
    if normalizada in _CLASSES_CEGAS:
        return True
    from hefesto_dualsense4unix.profiles.autoswitch import OWN_GUI_WM_CLASSES

    return normalizada in OWN_GUI_WM_CLASSES


def steam_input_exception_appid(
    daemon: Any | None = None,
    *,
    base_dir: Path | None = None,
    now: float | None = None,
    allowlist: set[int] | None = None,
    folha: FolhaDoLancamento | None = None,
) -> int | None:
    appids: Collection[int]
    if allowlist is not None:
        appids = allowlist
    elif folha is not None:
        appids = folha.allowlist
    else:
        appids = steam_input_appids()
    if not appids:
        return None
    if folha is None:
        sessao = launch_session_appid(base_dir=base_dir, now=now)
    else:
        sessao = _sessao_da_folha(folha, now)
    if sessao is not None and sessao in appids:
        return sessao
    foco = appid_em_foco(daemon)
    if foco is not None and foco in appids:
        return foco
    return None


def appid_em_foco(daemon: Any | None) -> int | None:
    store = getattr(daemon, "store", None)
    wm_class = getattr(store, "window_detect_current_class", None)
    crua = wm_class if isinstance(wm_class, str) else None
    if _leitura_cega(crua):
        sticky = getattr(store, "window_detect_last_class", None)
        crua = sticky if isinstance(sticky, str) else None
    return steam_appid_from_wm_class(crua)


def appid_do_jogo_da_vez(daemon: Any | None) -> int | None:
    sessao = launch_session_appid()
    return sessao if sessao is not None else appid_em_foco(daemon)


def _modo_da_ponte(ponte: ponte_escada.Ponte) -> Any:
    from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho
    from hefesto_dualsense4unix.profiles.schema import (
        ProfileModeConfig,
        normalizar_gamepad_flavor,
    )

    if ponte.kind == ponte_escada.KIND_GAMEPAD:
        return ProfileModeConfig(
            kind="gamepad",
            gamepad_flavor=normalizar_gamepad_flavor(ponte.mascara),
            caminho=normalizar_caminho(ponte.mascara),  # type: ignore[arg-type]
        )
    return ProfileModeConfig(kind="native")


def ponte_do_lancamento(
    profile: Any, *, na_allowlist: bool
) -> ponte_escada.Ponte | None:
    return ponte_escada.ponte_do_perfil(profile, na_allowlist=na_allowlist)


def _jogo_na_autoridade(daemon: DaemonProtocol) -> bool:
    return getattr(daemon, "display_authority", "unknown") == "game"


def _com_o_modo_que_vale(profile: Any, computador: Any) -> Any:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
        o_computador,
        o_modo_que_vale,
    )

    if profile is None:
        return None
    if computador is None:
        try:
            computador = o_computador()
        except Exception as exc:
            logger.warning("launch_arm_computador_nao_lido", err=str(exc))
            return profile
    modo = o_modo_que_vale(profile, computador)
    if modo is getattr(profile, "mode", None):
        return profile
    logger.debug(
        "launch_modo_escolhido_vence_o_do_jogo",
        profile=getattr(profile, "name", None),
        do_jogo=getattr(getattr(profile, "mode", None), "kind", None),
        escolhido=getattr(modo, "kind", None),
    )
    return profile.model_copy(update={"mode": modo})


def _mode_applier_so_a_mascara(daemon: DaemonProtocol) -> Callable[..., str]:
    def aplicar(
        mode: Any | None,
        *,
        profile: Any | None = None,
        origin: str = "launch",
    ) -> str:
        kind = getattr(mode, "kind", None) if mode is not None else None
        nome = getattr(profile, "name", None)
        if kind != "gamepad":
            logger.info(
                "launch_allowlist_mode_barrado",
                motivo="kind_e_disputa",
                kind=kind,
                profile=nome,
            )
            return IGNORADO_DISPUTA_DA_ALLOWLIST
        native, emulacao, flavor_vivo, _backends, _fisicos = _snapshot(daemon)
        tem_vpad = getattr(daemon, "_gamepad_device", None) is not None
        if native or not emulacao or not tem_vpad:
            logger.info(
                "launch_allowlist_mode_barrado",
                motivo="vpad_nao_esta_de_pe",
                native=native,
                emulacao=emulacao,
                tem_vpad=tem_vpad,
                profile=nome,
            )
            return IGNORADO_DISPUTA_DA_ALLOWLIST
        applier = getattr(daemon, "apply_profile_mode", None)
        if not callable(applier):
            return IGNORADO_DISPUTA_DA_ALLOWLIST
        logger.info(
            "launch_allowlist_so_a_mascara",
            profile=nome,
            mascara_do_perfil=getattr(mode, "gamepad_flavor", None),
            mascara_viva=flavor_vivo,
        )
        return str(applier(mode, profile=profile, origin=origin))

    return aplicar


def _ativar_o_perfil_do_lancamento(
    daemon: DaemonProtocol, profile: Any, *, appid: int, na_allowlist: bool = False,
    ja_lido: tuple[Any, Any] | None = None,
) -> dict[str, str]:
    nome = getattr(profile, "name", None)
    if not nome:
        return {}
    relatorio: dict[str, str] = {}
    try:
        from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

        desvio: dict[str, Any] = (
            {"mode_applier": _mode_applier_so_a_mascara(daemon)}
            if na_allowlist
            else {}
        )
        gerente_do_daemon(
            daemon, store=getattr(daemon, "store", None), **desvio
        ).activate(str(nome), origin="launch", relatorio=relatorio, ja_lido=ja_lido)
    except Exception as exc:
        logger.warning(
            "launch_ativacao_do_perfil_falhou",
            appid=appid,
            profile=nome,
            err=str(exc),
        )
        return {}
    logger.info(
        "launch_perfil_ativado",
        appid=appid,
        profile=nome,
        secoes=relatorio,
    )
    return relatorio


def tique_da_escada(
    daemon: DaemonProtocol, *, agora: float | None = None
) -> str | None:
    resultado = ponte_tentativa.tique(
        daemon, jogo_vivo=_jogo_na_autoridade(daemon), agora=agora
    )
    ponte = resultado.carimbar if resultado.carimbar is not None else resultado.alinhar
    if ponte is None or resultado.appid is None:
        return resultado.fim
    controle = daemon.controller

    def gravar() -> None:
        _gravar_o_carimbo(controle, resultado, ponte)

    escrevente = _ESCREVENTE
    if escrevente is not None and escrevente.vivo() and escrevente.atende_aqui():
        escrevente.pedir_o_carimbo(
            (resultado.appid, ponte.chave, resultado.por, resultado.carimbar is None), gravar
        )
    else:
        gravar()
    return resultado.fim


def _gravar_o_carimbo(
    controle: Any, resultado: ponte_tentativa.Tique, ponte: ponte_escada.Ponte
) -> None:
    try:
        from hefesto_dualsense4unix.profiles.manager import ProfileManager

        gerente = ProfileManager(controller=controle)
        if resultado.carimbar is None:
            salvo = gerente.alinhar_o_modo_do_appid(
                resultado.appid, kind=ponte.kind, caminho=ponte.mascara
            )
        else:
            salvo = gerente.confirmar_ponte(
                resultado.appid,
                kind=ponte.kind,
                gamepad_flavor=ponte.mascara,
                steam_input=ponte.steam_input,
                por=resultado.por or ponte_escada.POR_SILENCIO,
                alinhar_o_modo=resultado.alinhar is not None,
            )
    except Exception as exc:
        logger.warning(
            "ponte_escada_carimbo_falhou",
            appid=resultado.appid,
            ponte=ponte.chave,
            err=str(exc),
        )
        return
    if salvo is None:
        logger.info("ponte_escada_sem_perfil_para_carimbar", appid=resultado.appid)
        return
    if resultado.carimbar is not None:
        logger.info(
            "ponte_escada_carimbada",
            appid=resultado.appid,
            ponte=ponte.chave,
            perfil=getattr(salvo, "name", None),
            por=resultado.por,
            modo_alinhado=_o_modo_e_o_da_ponte(salvo, ponte),
        )


def _soltar_a_trava_do_lancamento(daemon: DaemonProtocol) -> None:
    daemon._pad_travado_pelo_lancamento = None


def _ha_outro_jogo_vivo(daemon: Any, appid: int) -> tuple[bool, list[int]]:
    from hefesto_dualsense4unix.daemon.subsystems.game_signal import outro_jogo_vivo
    from hefesto_dualsense4unix.integrations.steam_launch_options import appids_de_jogo_vivos

    outros = sorted(appids_de_jogo_vivos() - {appid})
    return bool(outros) or outro_jogo_vivo(daemon._gather_game_signal_inputs(), appid), outros


def _appid_da_autoridade(daemon: Any) -> int | None:
    from hefesto_dualsense4unix.daemon.subsystems.game_signal import appid_da_autoridade

    return appid_da_autoridade(daemon)


def _a_autoridade_e_do_proprio_jogo(
    daemon: Any, appid: int, outro_jogo: Callable[[], tuple[bool, list[int]]]
) -> bool:
    if getattr(daemon, "display_authority", "unknown") != "game":
        return False
    if _appid_da_autoridade(daemon) != appid:
        return False
    if not callable(getattr(daemon, "_gather_game_signal_inputs", None)):
        return False
    try:
        return not outro_jogo()[0]
    except Exception as exc:
        logger.warning("launch_arm_autoridade_nao_lida", appid=appid, err=str(exc))
        return False


def _encerrar_a_autoridade_do_jogo_que_acabou(
    daemon: Any, appid: int, anterior: object,
    outro_jogo: Callable[[], tuple[bool, list[int]]],
) -> bool:
    if getattr(daemon, "display_authority", "unknown") != "game":
        return False
    ler = getattr(daemon, "_gather_game_signal_inputs", None)
    encerrar = getattr(daemon, "encerrar_a_autoridade_do_jogo", None)
    if not (callable(ler) and callable(encerrar)):
        return False
    try:
        travado = getattr(daemon, "_pad_travado_pelo_lancamento", None)
        for lancado in (anterior, travado):
            if isinstance(lancado, tuple) and lancado and int(lancado[0]) == appid:
                logger.info("launch_arm_autoridade_mantida_mesmo_jogo", appid=appid)
                return False
        if _appid_da_autoridade(daemon) == appid:
            logger.info("launch_arm_autoridade_mantida_mesmo_jogo", appid=appid)
            return False
        ha_outro, outros = outro_jogo()
        if ha_outro:
            logger.info(
                "launch_arm_autoridade_mantida_outro_jogo_vivo", appid=appid, outros=outros
            )
            return False
        return bool(encerrar("daemon_outro_lancamento"))
    except Exception as exc:
        logger.warning("launch_arm_autoridade_nao_encerrada", appid=appid, err=str(exc))
        return False


def _travar_o_pad_que_o_jogo_vai_abrir(daemon: DaemonProtocol, appid: int, epoch: float) -> None:
    daemon._pad_travado_pelo_lancamento = (int(appid), epoch)
    logger.info("pad_travado_pelo_lancamento", appid=appid, epoch=epoch)


def _vestir_para_o_jogo(daemon: Any, appid: int, roupa: int) -> None:
    if roupa == ROUPA_FORA_DO_JOGO == getattr(daemon, "roupa_do_pad", None):
        return
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import vestir_a_roupa

    try:
        vestem = vestir_a_roupa(daemon, roupa)
    except Exception as exc:
        logger.warning("launch_arm_roupa_falhou", appid=appid, err=str(exc))
        return
    logger.info("launch_arm_roupa", appid=appid, roupa=f"{roupa:04x}", vestem=vestem)


def arm_launch_profile(
    daemon: DaemonProtocol,
    *,
    base_dir: Path | None = None,
    now: float | None = None,
    folha: FolhaDoLancamento | None = None,
) -> dict[str, Any] | None:
    with contextlib.suppress(Exception):
        tique_da_escada(daemon)
    o_fim_do_jogo_devolve_o_modo(daemon)

    marker = read_last_run_marker(base_dir) if folha is None else folha.marker
    if marker is None:
        return None
    appid, epoch = marker
    moment = now if now is not None else time.time()
    if (moment - epoch) > LAUNCH_ARM_WINDOW_SEC:
        _rearmar_a_roupa_do_jogo_vivo(daemon, (appid, epoch), base_dir)
        return None
    armado_antes = getattr(daemon, "_launch_armed_for", None)
    if armado_antes == (appid, epoch):
        return None
    if folha is not None and _a_folha_nao_viu_o_arme(armado_antes, epoch):
        return None
    leitura = (
        _ler_o_arme(daemon, marker, steam_input_appids(), base_dir=base_dir)
        if folha is None else folha.arme
    )
    if leitura is None or leitura.marker != marker:
        return None
    daemon._launch_armed_for = (appid, epoch)
    _gravar_fora_do_laco(
        lambda: _guardar_a_roupa_da_largada((appid, epoch), leitura.roupa, base_dir))
    _encerrar_a_autoridade_do_jogo_que_acabou(
        daemon, appid, armado_antes, leitura.outro_jogo)
    _soltar_a_trava_do_lancamento(daemon)

    from hefesto_dualsense4unix.daemon.subsystems.game_signal import o_arme_do_proprio_jogo

    do_proprio = _a_autoridade_e_do_proprio_jogo(daemon, appid, leitura.outro_jogo)
    with o_arme_do_proprio_jogo(appid if do_proprio else None), _o_que_o_arme_leu(daemon, leitura):
        return _armar_o_jogo(daemon, appid, epoch, leitura)


@contextlib.contextmanager
def _o_que_o_arme_leu(daemon: Any, leitura: LeituraDoArme) -> Iterator[None]:
    if leitura.arranjo is None or leitura.bandeiras is None:
        yield
        return
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import com_o_computador_lido
    from hefesto_dualsense4unix.utils.session import com_as_bandeiras_lidas

    daemon._arranjo_lido_no_arme = (leitura.arranjo[0], leitura.perfis)
    try:
        with com_o_computador_lido(leitura.computador), com_as_bandeiras_lidas(
            leitura.bandeiras, _gravar_fora_do_laco
        ):
            yield
    finally:
        daemon._arranjo_lido_no_arme = None


def _gravar_fora_do_laco(gravar: Callable[[], None]) -> None:
    from hefesto_dualsense4unix.profiles.manager import FIO_DO_PERFIL

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        gravar()
        return
    FIO_DO_PERFIL.submit(gravar)


def _a_folha_nao_viu_o_arme(armado: Any, epoch: int) -> bool:
    return isinstance(armado, tuple) and epoch < armado[1]


def _guardar_o_modo_do_arme(daemon: Any, appid: int, mode: Any) -> None:
    modos = getattr(daemon, "_modos_dos_armes", None)
    if not isinstance(modos, dict):
        modos = {}
        daemon._modos_dos_armes = modos
    if mode is None:
        modos.pop(int(appid), None)
    else:
        modos[int(appid)] = mode


def _os_modos_dos_armes(daemon: Any) -> dict[int, Any]:
    modos = getattr(daemon, "_modos_dos_armes", None)
    return dict(modos) if isinstance(modos, dict) else {}


def _guardar_a_roupa_do_arme(daemon: Any, appid: int, roupa: int) -> None:
    roupas = getattr(daemon, "_roupas_dos_armes", None)
    if not isinstance(roupas, dict):
        roupas = {}
        daemon._roupas_dos_armes = roupas
    roupas[int(appid)] = roupa_normalizada(roupa)


def _as_roupas_dos_armes(daemon: Any) -> dict[int, int]:
    roupas = getattr(daemon, "_roupas_dos_armes", None)
    return dict(roupas) if isinstance(roupas, dict) else {}


@dataclass(frozen=True)
class ParDoComputador:
    native: bool
    enabled: bool
    caminho: str | None
    flavor: str
    mascara: str
    mouse: bool = False


@dataclass
class _OModoDoComputador:
    par: ParDoComputador
    jogos: set[int]
    volta_pendente: bool = False


def _o_par_vivo(daemon: Any) -> ParDoComputador:
    cfg = getattr(daemon, "config", None)
    ler_o_nativo = getattr(daemon, "is_native_mode", None)
    native = bool(ler_o_nativo()) if callable(ler_o_nativo) else False
    caminho = getattr(cfg, "gamepad_caminho", None)
    return ParDoComputador(
        native=native,
        enabled=bool(getattr(cfg, "gamepad_emulation_enabled", False)),
        caminho=caminho if isinstance(caminho, str) else None,
        flavor=str(getattr(cfg, "gamepad_flavor", "dualsense") or "dualsense"),
        mascara=_mascara_do_primario(daemon, cfg),
        mouse=bool(getattr(cfg, "mouse_emulation_enabled", False))
        and getattr(daemon, "_mouse_device", None) is not None,
    )


def _o_modo_guardado(daemon: Any) -> _OModoDoComputador | None:
    guardado = getattr(daemon, "_par_do_computador", None)
    return guardado if isinstance(guardado, _OModoDoComputador) else None


def _guardar_o_par_do_computador(daemon: Any, appid: int, antes: ParDoComputador) -> None:
    guardado = _o_modo_guardado(daemon)
    if guardado is None:
        daemon._par_do_computador = _OModoDoComputador(par=antes, jogos={int(appid)})
        return
    guardado.jogos.add(int(appid))
    guardado.volta_pendente = False


def _os_jogos_que_fecharam(daemon: Any) -> list[int]:
    fila = getattr(daemon, "_fila_do_jogo_que_fechou", None)
    if fila is None:
        assinar = getattr(getattr(daemon, "bus", None), "subscribe", None)
        if not callable(assinar):
            return []
        from hefesto_dualsense4unix.core.events import EventTopic

        fila = assinar(EventTopic.JOGO_FECHOU)
        daemon._fila_do_jogo_que_fechou = fila
    fechados: list[int] = []
    while isinstance(fila, asyncio.Queue) and not fila.empty():
        evento = fila.get_nowait()
        appid = evento.get("appid") if isinstance(evento, dict) else None
        if isinstance(appid, int) and not isinstance(appid, bool):
            fechados.append(appid)
    return fechados


def o_fim_do_jogo_devolve_o_modo(daemon: Any) -> str | None:
    fechados = _os_jogos_que_fecharam(daemon)
    guardado = _o_modo_guardado(daemon)
    if guardado is None:
        return None
    if fechados and guardado.jogos & set(fechados):
        guardado.jogos.difference_update(fechados)
        guardado.volta_pendente = not guardado.jogos
    if not guardado.volta_pendente:
        return None
    em_cena = getattr(daemon, "appid_em_cena", None)
    if (isinstance(em_cena, int) and not isinstance(em_cena, bool) and em_cena > 0
            and em_cena not in fechados):
        return None
    vivo = _o_par_vivo(daemon)
    if vivo == guardado.par:
        daemon._par_do_computador = None
        return None
    try:
        desfecho = _pedir_o_par(daemon, guardado.par)
    except Exception as exc:
        daemon._par_do_computador = None
        logger.warning("modo_do_computador_nao_voltou", err=str(exc))
        return None
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import EMU_BLOQUEADO_POR_JOGO

    if desfecho == EMU_BLOQUEADO_POR_JOGO:
        return desfecho
    daemon._par_do_computador = None
    daemon._mode_from_profile = None
    logger.info(
        "modo_do_computador_devolvido",
        de=vivo.mascara if not vivo.native else "nativo",
        para=guardado.par.mascara if not guardado.par.native else "nativo",
        ligado=guardado.par.enabled,
        desfecho=desfecho,
    )
    return str(desfecho)


def _pedir_o_par(daemon: Any, par: ParDoComputador) -> str:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
        EMU_APLICADO,
        EMU_BLOQUEADO_POR_JOGO,
        _recriacao_bloqueada_por_jogo,
    )

    if (par.native or not par.enabled) and getattr(
        daemon, "_gamepad_device", None
    ) is not None and _recriacao_bloqueada_por_jogo(
        daemon, origin="profile", motivo="volta_do_modo_do_computador"
    ):
        return EMU_BLOQUEADO_POR_JOGO
    if par.native:
        daemon.set_native_mode(True, origin="profile")
        return EMU_APLICADO
    if daemon.is_native_mode():
        daemon.set_native_mode(False, reapply=False, origin="profile")
    if not par.enabled:
        desfecho = str(daemon.set_gamepad_emulation_desfecho(False, origin="profile"))
        if not par.mouse:
            return desfecho
        return str(daemon.aplicar_o_arranjo_do_desktop(origin="profile").get("mouse"))
    return str(daemon.set_gamepad_emulation_desfecho(
        True, par.flavor, origin="profile", caminho=par.caminho, caminho_e_escolha=False))


def _armar_o_jogo(
    daemon: DaemonProtocol, appid: int, epoch: int, leitura: LeituraDoArme
) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.daemon.lifecycle import APLICADO
    from hefesto_dualsense4unix.profiles.manager import o_freestyle_manda

    _guardar_o_modo_do_arme(daemon, appid, None)
    if o_freestyle_manda(getattr(daemon, "store", None)):
        logger.info("launch_arm_pulado_freestyle_ligado", appid=appid)
        _guardar_a_roupa_do_arme(daemon, appid, ROUPA_EDGE)
        _vestir_para_o_jogo(daemon, appid, ROUPA_EDGE)
        return {"appid": appid, "armado": False, "motivo": "freestyle_ligado"}

    na_allowlist = leitura.na_allowlist
    roupa = leitura.roupa
    _guardar_a_roupa_do_arme(daemon, appid, roupa)

    profile = _com_o_modo_que_vale(leitura.perfil, leitura.computador)
    if profile is None:
        logger.info(
            "launch_arm_pulado_allowlist_steam_input"
            if na_allowlist
            else "launch_arm_sem_perfil",
            appid=appid,
        )
        _vestir_para_o_jogo(daemon, appid, roupa)
        _travar_o_pad_que_o_jogo_vai_abrir(daemon, appid, epoch)
        return {
            "appid": appid,
            "armado": False,
            "motivo": "allowlist_steam_input" if na_allowlist else "sem_perfil",
        }

    supressao: object | None = None
    aplicar_supressao = getattr(daemon, "apply_profile_suppression", None)
    if callable(aplicar_supressao):
        try:
            supressao = aplicar_supressao(
                bool(getattr(profile, "suppress_desktop_emulation", False)),
                profile=profile,
                origin="launch",
            )
        except Exception as exc:
            logger.warning(
                "launch_arm_supressao_falhou",
                appid=appid,
                profile=getattr(profile, "name", None),
                err=str(exc),
            )

    ativacao = _ativar_o_perfil_do_lancamento(
        daemon, profile, appid=appid, na_allowlist=na_allowlist, ja_lido=leitura.ja_lido
    )

    if na_allowlist:
        logger.info(
            "launch_arm_pulado_allowlist_steam_input",
            appid=appid,
            profile=getattr(profile, "name", None),
            supressao=supressao,
            ativacao=ativacao,
        )
        _vestir_para_o_jogo(daemon, appid, roupa)
        _travar_o_pad_que_o_jogo_vai_abrir(daemon, appid, epoch)
        return {
            "appid": appid,
            "armado": False,
            "motivo": "allowlist_steam_input",
            "supressao": supressao,
            "ativacao": ativacao,
        }

    mode = getattr(profile, "mode", None)
    ponte_perfil = ponte_do_lancamento(profile, na_allowlist=na_allowlist)
    ponte_gravada = ponte_escada.ponte_do_carimbo(getattr(profile, "ponte", None))

    ponte_de_pe = ponte_perfil
    if ponte_de_pe is None and mode is not None:
        ponte_de_pe = ponte_escada.Ponte(kind=str(getattr(mode, "kind", "?")))
    comeco = ponte_tentativa.comecar(
        daemon,
        appid=appid,
        epoch=epoch,
        ponte_do_perfil=ponte_de_pe,
        confirmada=ponte_gravada,
        jogo_vivo=_jogo_na_autoridade(daemon),
    )

    veio_do_carimbo = False
    if (
        mode is None
        and ponte_gravada is not None
        and ponte_gravada.kind != ponte_escada.KIND_DESKTOP
    ):
        mode = _modo_da_ponte(ponte_gravada)
        veio_do_carimbo = True
        logger.info(
            "launch_arm_ponte_confirmada",
            appid=appid,
            profile=getattr(profile, "name", None),
            ponte=ponte_gravada.chave,
        )
    veio_da_escada = False
    if mode is None and comeco.armar is not None:
        mode = _modo_da_ponte(comeco.armar.ponte)
        veio_da_escada = True
        logger.info(
            "launch_arm_primeiro_degrau",
            appid=appid,
            profile=getattr(profile, "name", None),
            ponte=comeco.armar.ponte.chave,
        )

    if mode is None:
        logger.info(
            "launch_arm_perfil_sem_modo", appid=appid,
            profile=getattr(profile, "name", None),
            escada=comeco.motivo,
        )
        _vestir_para_o_jogo(daemon, appid, roupa)
        _travar_o_pad_que_o_jogo_vai_abrir(daemon, appid, epoch)
        return {
            "appid": appid,
            "armado": False,
            "motivo": "perfil_sem_modo",
            "escada": comeco.motivo,
        }

    if ponte_gravada is not None and not veio_do_carimbo:
        discordancia = ponte_escada.divergencia_com_o_carimbo(
            profile, ponte_gravada, na_allowlist=na_allowlist
        )
        if discordancia is not None:
            termo, do_perfil, gravado = discordancia
            logger.warning(
                "ponte_confirmada_diverge_do_perfil",
                appid=appid,
                profile=getattr(profile, "name", None),
                termo=termo,
                do_perfil=do_perfil,
                gravado=gravado,
            )

    applier = getattr(daemon, "apply_profile_mode", None)
    if not callable(applier):
        return {"appid": appid, "armado": False, "motivo": "daemon_sem_applier"}
    logger.info(
        "launch_arm_modo_do_perfil",
        appid=appid,
        profile=getattr(profile, "name", None),
        kind=getattr(mode, "kind", None),
    )
    _vestir_para_o_jogo(daemon, appid, roupa)
    _guardar_o_par_do_computador(daemon, appid, _o_par_vivo(daemon))
    resultado = applier(mode, profile=profile, origin="launch")
    native_pos, enabled_pos, flavor_pos, backends_pos, fisicos_pos = _snapshot(daemon)
    modo_antecipado = _modo_antecipado(
        profile,
        flavor_atual=flavor_pos,
        backends=backends_pos,
        identidade=_identidade_do_primario(daemon),
        permite_uhid=_permite_uhid(daemon),
        fisicos=fisicos_pos,
        vpads_previstos=_vpads_previstos(daemon, fisicos_pos),
    )
    divergencia = divergencia_de_mascara(
        modo_antecipado,
        native_vivo=native_pos,
        emulacao_viva=enabled_pos,
        flavor_vivo=flavor_pos,
    )
    if divergencia is not None and not em_transito(daemon):
        logger.warning(
            "launch_arm_mascara_nao_convergiu",
            appid=appid,
            profile=getattr(profile, "name", None),
            mascara_perfil=getattr(modo_antecipado, "mascara", None),
            mascara_viva=flavor_pos,
            motivo=divergencia,
        )
    if resultado == APLICADO:
        _guardar_o_modo_do_arme(daemon, appid, mode)
    materialize_launch_env(daemon)
    ponte_entregue = ponte_gravada if veio_do_carimbo else ponte_perfil
    if veio_da_escada and comeco.armar is not None:
        ponte_entregue = comeco.armar.ponte
    if divergencia is not None:
        ponte_entregue = None
        if veio_da_escada:
            ponte_tentativa.encerrar(daemon, motivo="degrau_nao_subiu")
    _travar_o_pad_que_o_jogo_vai_abrir(daemon, appid, epoch)
    return {
        "appid": appid,
        "armado": True,
        "profile": getattr(profile, "name", None),
        "resultado": resultado,
        "convergiu": divergencia is None,
        "divergente": divergencia,
        "ponte": ponte_entregue.chave if ponte_entregue is not None else None,
        "ponte_do_carimbo": veio_do_carimbo,
        "ponte_da_escada": veio_da_escada,
        "escada": comeco.motivo,
        "ponte_confirmada": (
            ponte_gravada.chave if ponte_gravada is not None else None
        ),
        "ativacao": ativacao,
    }


def cobertura_total(*, backends: Sequence[str], fisicos: int) -> bool:
    return fisicos <= 0 or len(backends) >= fisicos


def compose_env(
    *,
    native_mode: bool,
    emulation_enabled: bool,
    flavor: str,
    backends: Sequence[str],
    fisicos: int = 0,
    roupa: int = ROUPA_EDGE,
) -> dict[str, str]:
    env: dict[str, str] = {}
    tem_cobertura = cobertura_total(backends=backends, fisicos=fisicos)
    if not native_mode and emulation_enabled and backends:
        if flavor in _MASCARAS_SO_EVDEV:
            env["SDL_JOYSTICK_HIDAPI"] = "0"
            env["PROTON_DISABLE_HIDRAW"] = _DISABLE_HIDRAW_VALUE
            if tem_cobertura:
                env["SDL_GAMECONTROLLER_IGNORE_DEVICES"] = _IGNORE_VALUE
        elif flavor == "dualsense":
            ignore, disable = _listas_sem_a_roupa(roupa)
            if disable:
                env["PROTON_DISABLE_HIDRAW"] = disable
            if tem_cobertura:
                env["SDL_GAMECONTROLLER_IGNORE_DEVICES"] = ignore
        if not tem_cobertura:
            logger.info(
                "launch_env_ignore_omitido_sem_cobertura",
                fisicos=fisicos,
                vpads=len(backends),
                motivo="um vpad por DualSense físico é requisito do IGNORE",
            )
    env["__GL_SHADER_DISK_CACHE"] = "1"
    env["__GL_SHADER_DISK_CACHE_SKIP_CLEANUP"] = "1"
    env["SDL_GAMECONTROLLER_USE_BUTTON_LABELS"] = "0"
    env["SDL_ACCELEROMETER_AS_JOYSTICK"] = "0"
    env["PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE"] = "1"
    env["PROTON_ENABLE_MHWILDS_USB_AUDIO"] = "1"
    return env


def _fisicos_na_mesa(daemon: DaemonProtocol) -> int:
    describe = getattr(getattr(daemon, "controller", None), "describe_controllers", None)
    if not callable(describe):
        return 0
    try:
        entradas = describe()
    except Exception:
        logger.debug("launch_env_fisicos_indisponiveis", exc_info=True)
        return 0
    if not isinstance(entradas, list):
        return 0
    return sum(
        1 for e in entradas if isinstance(e, dict) and e.get("connected")
    )


def _snapshot(daemon: DaemonProtocol) -> tuple[bool, bool, str, list[str], int]:
    em_voo = _os_pads_em_voo(daemon)
    native = False
    with contextlib.suppress(Exception):
        native = bool(daemon.is_native_mode())
    cfg = getattr(daemon, "config", None)
    enabled = bool(getattr(cfg, "gamepad_emulation_enabled", False))
    flavor = _mascara_do_primario(daemon, cfg)

    backends: list[str] = []
    primary = getattr(daemon, "_gamepad_device", None)
    p1_em_voo = next((pad for pad in em_voo if pad.p1), None)
    if p1_em_voo is not None:
        enabled, flavor = True, str(p1_em_voo.mascara)
    if primary is not None:
        backends.append(str(getattr(primary, "backend", "") or ""))
    elif p1_em_voo is not None:
        backends.extend(
            _backends_da_troca(flavor, p1_em_voo.caminho, p1_em_voo.permite_uhid)
        )
    coop = getattr(daemon, "_coop_manager", None)
    players = getattr(coop, "_players", None)
    cedidos = False
    if isinstance(players, dict):
        secundarios = {pad.chave: pad for pad in em_voo if not pad.p1}
        for chave, player in list(players.items()):
            cedidos = cedidos or bool(getattr(player, "cedido_ao_primario", False))
            vpad = getattr(player, "vpad", None)
            if vpad is not None and vpad is not primary:
                backends.append(str(getattr(vpad, "backend", "") or ""))
            elif vpad is None and chave in secundarios:
                pad = secundarios[chave]
                backends.extend(_backends_da_troca(pad.mascara, pad.caminho, pad.permite_uhid))
    fisicos = _fisicos_na_mesa(daemon)
    if fisicos > 0:
        fisicos += _de_fora(daemon, "externos_sentados", 0)
    if em_voo and not cedidos:
        faltam = _vpads_previstos(daemon, fisicos) - len(backends)
        if faltam > 0:
            pad = em_voo[0]
            canal = _backends_da_troca(pad.mascara, pad.caminho, pad.permite_uhid)
            backends.extend(canal * faltam)
    logger.debug(
        "launch_env_foto",
        fio=threading.current_thread().name,
        em_voo=[pad.chave for pad in em_voo],
        p1_que_nasce=p1_em_voo is not None,
        emulacao=enabled,
        backends=backends,
        fisicos=fisicos,
    )
    return native, enabled, flavor, backends, fisicos


def _os_pads_em_voo(daemon: Any) -> tuple[Any, ...]:
    em_voo = _de_fora(daemon, "os_pads_em_voo", ())
    return tuple(em_voo) if isinstance(em_voo, tuple) else ()


def _de_fora(daemon: Any, pergunta: str, vazio: Any) -> Any:
    coop = getattr(daemon, "_coop_manager", None)
    metodo = getattr(coop, pergunta, None)
    if not callable(metodo):
        return vazio
    try:
        return metodo()
    except Exception:
        logger.debug("launch_env_de_fora_indisponivel", pergunta=pergunta, exc_info=True)
        return vazio


def _pares_de_fora(daemon: Any) -> tuple[tuple[int, int], ...]:
    pares = _de_fora(daemon, "pares_de_fora_escondidos", ())
    return tuple(p for p in pares if _par_vidpid(p) is not None) if isinstance(pares, tuple) else ()


SeloDosPerfis = tuple[tuple[str, int, int], ...]

AssinaturaDaMesa = tuple[
    bool, bool, str, tuple[str, ...], int, bool, SeloDosPerfis, tuple[tuple[int, int], ...]
]


def _o_freestyle_na_assinatura(daemon: Any) -> bool:
    from hefesto_dualsense4unix.profiles.manager import o_freestyle_manda

    return o_freestyle_manda(getattr(daemon, "store", None))


def selo_dos_perfis() -> SeloDosPerfis:
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    selo: list[tuple[str, int, int]] = []
    try:
        for entrada in sorted(profiles_dir().glob("*.json")):
            try:
                st = entrada.stat()
            except OSError:
                selo.append((entrada.name, -1, -1))
                continue
            selo.append((entrada.name, st.st_mtime_ns, st.st_size))
    except OSError:
        return ()
    return tuple(selo)


def a_assinatura(
    daemon: Any,
    native: bool,
    enabled: bool,
    flavor: str,
    backends: Sequence[str],
    fisicos: int,
) -> AssinaturaDaMesa:
    return (
        native, enabled, flavor, tuple(backends), fisicos,
        _o_freestyle_na_assinatura(daemon), _o_selo_do_laco(daemon), _pares_de_fora(daemon),
    )


def _a_folha_pronta(daemon: Any) -> FolhaDoLancamento | None:
    caderno = getattr(daemon, "_caderno_do_lancamento", None)
    if isinstance(caderno, CadernoDoLancamento) and caderno.atende_aqui():
        return caderno.folha()
    return None


def _o_selo_do_laco(daemon: Any) -> SeloDosPerfis:
    folha = _a_folha_pronta(daemon)
    return selo_dos_perfis() if folha is None else folha.selo


def _assinatura_da_mesa(daemon: DaemonProtocol) -> AssinaturaDaMesa:
    native, enabled, flavor, backends, fisicos = _snapshot(daemon)
    return a_assinatura(daemon, native, enabled, flavor, backends, fisicos)


def armar_rematerializacao(
    daemon: Any, *, motivo: str, agora: float | None = None
) -> None:
    momento = agora if agora is not None else time.monotonic()
    with contextlib.suppress(Exception):
        daemon._launch_env_sossego_em = momento + JANELA_DE_SOSSEGO_SEC
        logger.debug("launch_env_sossego_armado", motivo=motivo)


def vigiar_a_mesa(daemon: Any, *, agora: float | None = None) -> None:
    with contextlib.suppress(Exception):
        if getattr(daemon, "_launch_env_sossego_em", None) is not None:
            return
        if _assinatura_da_mesa(daemon) == getattr(
            daemon, "_launch_env_assinatura", None
        ):
            return
        armar_rematerializacao(daemon, motivo="a mesa mudou sem borda", agora=agora)


def rematerializar_se_sossegou(daemon: Any, *, agora: float | None = None) -> bool:
    try:
        prazo = getattr(daemon, "_launch_env_sossego_em", None)
        if prazo is None:
            return False
        momento = agora if agora is not None else time.monotonic()
        if momento < float(prazo):
            return False
        if _a_escrita_em_voo():
            return False
        if em_transito(daemon, momento):
            armar_rematerializacao(daemon, motivo="a troca ainda não assentou", agora=momento)
            return False
        daemon._launch_env_sossego_em = None
        assinatura = _assinatura_da_mesa(daemon)
        anterior = getattr(daemon, "_launch_env_assinatura", None)
        sem_foto_assentada = getattr(daemon, "_foto_em_transito", False) is True
        daemon._foto_em_transito = False
        _avisar_se_o_jogo_ja_congelou(daemon, assinatura, agora=momento)
        if assinatura == anterior and not sem_foto_assentada:
            return False
    except Exception:
        logger.debug("launch_env_sossego_indisponivel", exc_info=True)
        return False
    logger.info(
        "launch_env_rematerializado_no_sossego",
        vpads=len(assinatura[3]),
        fisicos=assinatura[4],
        cobertura=cobertura_total(
            backends=list(assinatura[3]), fisicos=assinatura[4]
        ),
    )
    materialize_launch_env(daemon)
    return True


def _a_entrega_da_sessao(
    daemon: Any, folha: FolhaDoLancamento | None, appid: int, marker: tuple[int, int]
) -> EntregaDoAmbiente | None:
    fonte = read_a_fonte() if folha is None else folha.fonte
    if fonte is None or fonte[0] != appid or fonte[1] != FONTE_DO_DAEMON or fonte[2] < marker[1]:
        return None
    do_disco = read_a_entrega() if folha is None else folha.entrega
    for candidata in (getattr(daemon, "_launch_env_entregue", None), do_disco):
        if (
            isinstance(candidata, EntregaDoAmbiente)
            and candidata.appid == appid
            and candidata.epoch == marker[1]
        ):
            return candidata
    return None


PRAZO_DA_FONTE_DO_AMBIENTE_SEC = 10.0


def _esperar_a_fonte_da_entrega(
    daemon: Any, folha: FolhaDoLancamento | None, appid: int, marker: tuple[int, int],
    agora: float,
) -> None:
    entregue = getattr(daemon, "_launch_env_entregue", None)
    if not (
        isinstance(entregue, EntregaDoAmbiente)
        and entregue.appid == appid
        and entregue.epoch == marker[1]
    ):
        return
    fonte = read_a_fonte() if folha is None else folha.fonte
    if fonte is not None and fonte[0] == appid and fonte[2] >= marker[1]:
        return
    sessao = (appid, marker[1])
    espera = getattr(daemon, "_launch_env_espera_da_fonte", None)
    if not (isinstance(espera, tuple) and espera[0] == sessao):
        espera = (sessao, agora + PRAZO_DA_FONTE_DO_AMBIENTE_SEC)
        daemon._launch_env_espera_da_fonte = espera
    if agora < espera[1]:
        armar_rematerializacao(daemon, motivo="a fonte do ambiente ainda não chegou", agora=agora)


def _avisar_se_o_jogo_ja_congelou(
    daemon: Any, atual: AssinaturaDaMesa, *, agora: float | None = None
) -> None:
    with contextlib.suppress(Exception):
        folha = _a_folha_pronta(daemon)
        marker = read_last_run_marker() if folha is None else folha.marker
        appid = launch_session_appid() if folha is None else _sessao_da_folha(folha, None)
        if appid is None or marker is None:
            return
        entrega = _a_entrega_da_sessao(daemon, folha, appid, marker)
        if entrega is None:
            momento = agora if agora is not None else time.monotonic()
            _esperar_a_fonte_da_entrega(daemon, folha, appid, marker, momento)
            return
        if entrega.fisicos <= 0 or atual[4] <= 0:
            return
        agora_tem = cobertura_total(backends=list(atual[3]), fisicos=atual[4])
        if agora_tem == entrega.cobertura:
            daemon._launch_env_avisou = None
            return
        avisado = (appid, entrega.epoch, agora_tem)
        if getattr(daemon, "_launch_env_avisou", None) == avisado:
            return
        daemon._launch_env_avisou = avisado
        logger.warning(
            "launch_env_mudou_depois_do_exec",
            appid=appid,
            cobertura_entregue=entrega.cobertura,
            cobertura_agora=agora_tem,
            vpads=len(atual[3]),
            fisicos=atual[4],
            motivo=(
                "o jogo congelou a env que o arme entregou; a regravação vale "
                "para o PRÓXIMO lançamento, não para esta sessão"
            ),
        )


def _load_profiles(daemon: DaemonProtocol) -> list[Any]:
    lidos = getattr(daemon, "perfis_lidos", None)
    if lidos is not None:
        return list(lidos)
    try:
        from hefesto_dualsense4unix.profiles.manager import ProfileManager

        return list(ProfileManager(controller=daemon.controller).list_profiles())
    except Exception:
        logger.debug("launch_env_perfis_indisponiveis", exc_info=True)
        return []


def _o_freestyle_que_manda(daemon: DaemonProtocol) -> Any | None:
    from hefesto_dualsense4unix.profiles.manager import e_o_freestyle, o_freestyle_manda

    if not o_freestyle_manda(getattr(daemon, "store", None)):
        return None
    for profile in _load_profiles(daemon):
        if e_o_freestyle(getattr(profile, "name", None)):
            return profile
    return None


def _steam_profiles(daemon: DaemonProtocol) -> list[tuple[int, Any]]:
    out: list[tuple[int, Any]] = []
    for profile in _load_profiles(daemon):
        match = getattr(profile, "match", None)
        for wc in getattr(match, "window_class", None) or []:
            appid = steam_appid_from_wm_class(str(wc))
            if appid is not None:
                out.append((appid, profile))
    return out


def _nativos_fora_da_antecipacao(profiles: Sequence[Any]) -> list[str]:
    out: list[str] = []
    for profile in profiles:
        kind = getattr(getattr(profile, "mode", None), "kind", None)
        if kind != "native":
            continue
        match = getattr(profile, "match", None)
        wcs = [str(wc) for wc in getattr(match, "window_class", None) or []]
        coberto = (
            bool(wcs)
            and all(steam_appid_from_wm_class(wc) is not None for wc in wcs)
            and not getattr(match, "window_title_regex", None)
            and not (getattr(match, "process_name", None) or [])
        )
        if not coberto:
            out.append(str(getattr(profile, "name", "?")))
    return out


def _permite_uhid(daemon: Any) -> bool:
    try:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            controller_allows_uhid,
        )

        return bool(controller_allows_uhid(daemon))
    except Exception:
        return False


@dataclass(frozen=True)
class ModoAntecipado:
    native: bool
    emulacao: bool
    mascara: str
    backends: tuple[str, ...]
    motivo: str
    fisicos: int = 0
    pronto_para_troca: bool = False
    roupa: int = ROUPA_EDGE

    def como_estado(self) -> str:
        pronto = " pronto_para_troca=True" if self.pronto_para_troca else ""
        roupa = f" roupa={self.roupa:04x}" if self.roupa != ROUPA_EDGE else ""
        return (
            f"native={self.native} emulacao={self.emulacao} "
            f"mascara={self.mascara} backends={list(self.backends) or '[]'}{pronto}{roupa}"
        )

    @property
    def veste_roupa(self) -> bool:
        return (
            not self.native
            and (self.emulacao or self.pronto_para_troca)
            and self.mascara == "dualsense"
            and bool(self.backends)
            and all(b == "uhid" for b in self.backends)
        )


TTL_DA_MARCA_DO_ESCRITOR_SEC = 15.0


class MarcaDoEscritor:
    __slots__ = ("_daemon", "ate", "entregue")

    def __init__(self, daemon: Any, ate: float) -> None:
        self._daemon = daemon
        self.ate = ate
        self.entregue = False

    def entregar(self) -> None:
        self.entregue = True

    def soltar(self) -> None:
        marcas = getattr(self._daemon, "_marcas_do_escritor", None)
        if isinstance(marcas, set):
            marcas.discard(self)

    def soltar_se_nao_entregue(self) -> None:
        if not self.entregue:
            self.soltar()


def acender_o_escritor(daemon: Any, porta: object) -> MarcaDoEscritor | None:
    if not porta:
        return None
    marca = MarcaDoEscritor(daemon, time.monotonic() + TTL_DA_MARCA_DO_ESCRITOR_SEC)
    marcas = getattr(daemon, "_marcas_do_escritor", None)
    if not isinstance(marcas, set):
        marcas = set()
        daemon._marcas_do_escritor = marcas
    marcas.add(marca)
    return marca


def em_transito(daemon: Any, agora: float | None = None) -> bool:
    parando = getattr(daemon, "_is_stopping", None)
    if callable(parando) and parando() is True:
        return True
    momento = agora if agora is not None else time.monotonic()
    marcas = getattr(daemon, "_marcas_do_escritor", None)
    return isinstance(marcas, set) and any(marca.ate > momento for marca in tuple(marcas))


def divergencia_de_mascara(
    modo: ModoAntecipado | None,
    *,
    native_vivo: bool,
    emulacao_viva: bool,
    flavor_vivo: str,
) -> str | None:
    if modo is None or modo.native or not modo.emulacao:
        return None
    if native_vivo:
        return f"perfil_{modo.mascara}_vs_vivo_nativo"
    if not emulacao_viva:
        return f"perfil_{modo.mascara}_vs_vivo_sem_emulacao"
    if modo.mascara != flavor_vivo:
        return f"perfil_{modo.mascara}_vs_vivo_{flavor_vivo}"
    return None


def _modo_antecipado(
    profile: Any,
    *,
    flavor_atual: str,
    backends: list[str],
    permite_uhid: bool = False,
    fisicos: int = 0,
    identidade: str | None = None,
    vpads_previstos: int = 1,
    modo: Any = None,
) -> ModoAntecipado | None:
    mode = modo if modo is not None else getattr(profile, "mode", None)
    if mode is None:
        return None
    kind = getattr(mode, "kind", None)
    if kind == "native":
        return ModoAntecipado(
            native=True, emulacao=False, mascara=flavor_atual,
            backends=(), motivo="perfil nativo",
        )
    mascara = _mascara_prevista(profile, mode, flavor_atual=flavor_atual, identidade=identidade)
    if kind == "desktop":
        return ModoAntecipado(
            native=False, emulacao=False, mascara=mascara,
            backends=_backends_da_troca(
                mascara, getattr(mode, "caminho", None), permite_uhid,
                quantos=vpads_previstos,
            ),
            motivo="perfil desktop (pronto para o PS + R3)",
            fisicos=fisicos, pronto_para_troca=True,
        )
    if kind == "gamepad":
        from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

        flavor = mascara
        if flavor in _MASCARAS_SO_EVDEV:
            return ModoAntecipado(
                native=False, emulacao=True, mascara=flavor,
                backends=("uinput",), motivo=f"perfil gamepad {flavor}",
            )
        if normalizar_caminho(getattr(mode, "caminho", None)) == "xbox":
            return ModoAntecipado(
                native=False, emulacao=True, mascara=flavor,
                backends=("uinput",), motivo="perfil gamepad dualsense (caminho xbox)",
            )
        backends_efetivos = backends
        fisicos_efetivos = fisicos
        motivo = "perfil gamepad dualsense (backends reais)"
        if flavor != flavor_atual or not backends:
            from hefesto_dualsense4unix.integrations.uhid_gamepad import uhid_available

            prognostico_uhid = uhid_available() and permite_uhid
            backends_efetivos = ["uhid"] if prognostico_uhid else backends
            fisicos_efetivos = 0
            motivo = (
                "perfil gamepad dualsense (prognóstico uhid)"
                if prognostico_uhid
                else "perfil gamepad dualsense (prognóstico conservador)"
            )
        return ModoAntecipado(
            native=False, emulacao=True, mascara=flavor,
            backends=tuple(backends_efetivos), motivo=motivo,
            fisicos=fisicos_efetivos,
        )
    return None


def env_do_modo(
    modo: ModoAntecipado, *, externos: Sequence[tuple[int, int]] = ()
) -> dict[str, str]:
    env = compose_env(
        native_mode=modo.native,
        emulation_enabled=modo.emulacao or modo.pronto_para_troca,
        flavor=modo.mascara,
        backends=list(modo.backends),
        fisicos=modo.fisicos,
        roupa=modo.roupa,
    )
    ignore = env.get("SDL_GAMECONTROLLER_IGNORE_DEVICES")
    if ignore and externos:
        vestido = PAR_DA_MASCARA.get(modo.mascara, (VENDOR_SONY, roupa_normalizada(modo.roupa)))
        env["SDL_GAMECONTROLLER_IGNORE_DEVICES"] = _com_os_de_fora(ignore, externos, vestido)
    return env


def _em_cena_de_memoria(daemon: Any) -> frozenset[int]:
    with contextlib.suppress(Exception):
        store = getattr(daemon, "store", None)
        wm_class = getattr(store, "window_detect_current_class", None)
        foco = steam_appid_from_wm_class(wm_class if isinstance(wm_class, str) else None)
        if foco is not None:
            return frozenset({foco})
    return frozenset()


def _em_cena_com_a_sessao(de_memoria: frozenset[int]) -> set[int]:
    out = set(de_memoria)
    with contextlib.suppress(Exception):
        sessao = launch_session_appid()
        if sessao is not None:
            out.add(sessao)
    return out


def divergencias_publicadas(daemon: Any) -> list[dict[str, Any]]:
    valor = getattr(daemon, "_mascara_divergencias", None)
    if not isinstance(valor, list):
        return []
    return [item for item in valor if isinstance(item, dict)]


def _publicar_divergencias(
    daemon: Any, divergencias: list[dict[str, Any]]
) -> None:
    anteriores = {
        (item.get("appid"), item.get("motivo"))
        for item in divergencias_publicadas(daemon)
    }
    atuais = {(item["appid"], item["motivo"]) for item in divergencias}
    with contextlib.suppress(Exception):
        daemon._mascara_divergencias = divergencias
    for item in divergencias:
        if (item["appid"], item["motivo"]) in anteriores:
            continue
        if item["em_cena"]:
            logger.warning(
                "mascara_do_perfil_divergente",
                appid=item["appid"],
                profile=item["profile"],
                mascara_perfil=item["mascara_perfil"],
                mascara_viva=item["mascara_viva"],
                motivo=item["motivo"],
            )
        else:
            logger.debug(
                "mascara_do_perfil_antecipada",
                appid=item["appid"],
                profile=item["profile"],
                mascara_perfil=item["mascara_perfil"],
                mascara_viva=item["mascara_viva"],
            )
    for appid, motivo in sorted(
        anteriores - atuais, key=lambda par: (par[0] or 0, par[1] or "")
    ):
        logger.info("mascara_do_perfil_convergiu", appid=appid, motivo=motivo)


def _render(env: dict[str, str], estado: str, roupa: tuple[int, str] | None = None) -> str:
    ts = _dt.datetime.now().isoformat(timespec="seconds")
    lines = [
        "# Materializado pelo daemon do Hefesto (DEDUP-04). Não edite:",
        "# é regravado a cada transição de estado do gamepad virtual.",
        f"# estado: {estado} | {ts}",
    ]
    if roupa is not None:
        lines.append(f"{_LINHA_DA_ROUPA}{roupa[0]:04x} ({roupa[1]})")
    lines.extend(f"{key}={value}" for key, value in env.items())
    return "\n".join(lines) + "\n"


_LINHA_DA_ROUPA = "# roupa: "


def roupa_gravada(
    appid: int, base_dir: Path | None = None, *, lido_ate: float | None = None
) -> int:
    caminho = (base_dir or launch_env_dir()) / f"steam_app_{int(appid)}.env"
    try:
        if lido_ate is not None and caminho.stat().st_mtime > lido_ate:
            logger.info("launch_arm_roupa_regravada_depois", appid=appid)
            return ROUPA_EDGE
        texto = caminho.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return ROUPA_EDGE
    for linha in texto.splitlines():
        if linha.startswith(_LINHA_DA_ROUPA):
            valor = linha[len(_LINHA_DA_ROUPA):].split(" ", 1)[0]
            try:
                return roupa_normalizada(int(valor, 16))
            except ValueError:
                return ROUPA_EDGE
        if not linha.startswith("#"):
            break
    return ROUPA_EDGE


def _jogos_do_comum(foto: _FotoDoLancamento) -> dict[str, str]:
    if not foto.o_dono_esconde():
        return {}
    if foto.comuns is not None:
        return dict(foto.comuns)
    return _ler_os_comuns(
        steam_input_appids(), so_o_cache=_no_laco_do_servico(), ao_aquecer=foto.a_roupa_aqueceu)


def _ler_os_comuns(
    allowlist: Collection[int], *, so_o_cache: bool, ao_aquecer: Callable[[], None]
) -> dict[str, str]:
    try:
        from hefesto_dualsense4unix.integrations.a_roupa_do_jogo import (
            ROUPA_DO_COMUM,
            roupas_dos_jogos,
        )

        roupas = roupas_dos_jogos(
            steam_input=allowlist, so_o_cache=so_o_cache, ao_aquecer=ao_aquecer)
    except Exception:
        logger.debug("roupa_dos_jogos_falhou", exc_info=True)
        return {}
    return {a: fonte for a, (roupa, fonte) in roupas.items() if roupa == ROUPA_DO_COMUM}


def _no_laco_do_servico() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _a_roupa_aqueceu(daemon: Any) -> None:
    daemon._launch_env_assinatura = None
    armar_rematerializacao(daemon, motivo="a roupa dos jogos aqueceu")


def _write_atomic(path: Path, content: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def _jogadores_sem_imu(daemon: DaemonProtocol) -> list[str]:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import _rotulo_do_jogador
    from hefesto_dualsense4unix.integrations.canal_sem_imu import canal_sem_imu_do_vpad

    fora: list[str] = []
    coop = getattr(daemon, "_coop_manager", None)
    if canal_sem_imu_do_vpad(getattr(daemon, "_gamepad_device", None)):
        primario = getattr(coop, "numero_do_primario_no_diario", None)
        numero = primario() if callable(primario) else 1
        valido = isinstance(numero, int) and not isinstance(numero, bool) and numero >= 1
        fora.append(str(numero) if valido else "1")
    jogadores = getattr(coop, "_players", None)
    if isinstance(jogadores, dict):
        for jogador in jogadores.values():
            if not canal_sem_imu_do_vpad(getattr(jogador, "vpad", None)):
                continue
            fora.append(_rotulo_do_jogador(coop, jogador))
    return fora


def _avisar_canal_sem_imu(
    daemon: DaemonProtocol, *, native: bool, enabled: bool
) -> None:
    if native or not enabled:
        return
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.integrations import canal_sem_imu as sem_imu
        from hefesto_dualsense4unix.integrations.virtual_pad import CAMINHO_XBOX

        jogadores = _jogadores_sem_imu(daemon)
        if not jogadores:
            return
        linhas = sem_imu.chaves_fora_do_ar()
        logger.warning(
            sem_imu.EVENTO,
            jogadores=jogadores,
            mascara=sem_imu.MASCARA_QUE_PROMETE,
            caminho=CAMINHO_XBOX,
            backend="uinput",
            quantas=len(linhas),
            linhas=list(linhas),
        )


def _device_ks_nos_lancadores() -> dict[str, int]:
    fora = {"escritos": 0, "ocupados": 0, "prefixos": 0}
    try:
        from hefesto_dualsense4unix.integrations import camadas_vulkan as cv
        from hefesto_dualsense4unix.integrations.audio_ks_dualsense import (
            aplicar,
            controles_do_registro,
        )
        from hefesto_dualsense4unix.integrations.lista_de_exclusao import (
            prefixos_excluidos,
        )

        fora_da_exclusao = prefixos_excluidos()
        prefixos = [
            p for p in cv.prefixos_dos_lancadores()
            if (p / "pfx" / "system.reg").is_file()
            and p.resolve() not in fora_da_exclusao
        ]
        fora["prefixos"] = len(prefixos)
        if not prefixos:
            return fora
        controles = controles_do_registro()
        for prefixo in prefixos:
            try:
                r = aplicar(prefixo, controles=controles)
            except OSError:
                continue
            if r.motivo == "ocupado":
                fora["ocupados"] += 1
            elif r.escreveu:
                fora["escritos"] += 1
    except Exception:
        logger.debug("device_ks_nos_lancadores_falhou", exc_info=True)
    return fora


def materialize_launch_env(daemon: DaemonProtocol) -> None:
    escrevente = _ESCREVENTE
    no_fio = escrevente is not None and escrevente.atende_aqui()
    foto = _a_foto_ou_nada(daemon, no_fio=no_fio)
    if foto is None:
        return
    if no_fio and escrevente is not None:
        escrevente.pedir(foto)
        return
    _escrever_o_lancamento(foto)


def _espelhar_nas_caixas(origem: Path, nomes: set[str]) -> None:
    try:
        from hefesto_dualsense4unix.integrations import steam_em_caixa

        steam_em_caixa.espelhar_o_ambiente(origem, nomes)
    except Exception:
        logger.warning("launch_env_caixa_falhou", exc_info=True)


def _a_parte_de_fora(
    foto: _FotoDoLancamento, devolver: Callable[[Callable[[], None]], None]
) -> None:
    t0 = time.perf_counter()
    target = launch_env_dir(ensure=True)
    native, enabled, flavor = foto.native, foto.enabled, foto.flavor
    backends = list(foto.backends)
    leitor = foto.leitor
    default_env, estado = _o_ambiente_padrao(foto)
    _write_atomic(target / "default.env", _render(default_env, estado))
    desired = {"default.env"}
    em_cena = _em_cena_com_a_sessao(foto.em_cena)
    divergencias: list[dict[str, Any]] = []
    freestyle = _o_freestyle_que_manda(leitor)
    receitas = _receitas_dos_jogos()
    comuns = _OsJogosDoComum(foto)
    perfis: dict[str, Any] = {}
    for appid, do_jogo in _steam_profiles(leitor):
        perfis.setdefault(str(appid), do_jogo)
    ordem = list(perfis)
    if freestyle is None and _o_modo_padrao(foto).veste_roupa:
        ordem += sorted(comuns())
    ordem += list(receitas)
    for chave in ordem:
        name = f"steam_app_{chave}.env"
        if name in desired:
            continue
        def roupa(chave: str = chave) -> tuple[int, str] | None:
            return comuns.roupa(chave)

        ambiente = o_ambiente_do_jogo(
            foto, chave, do_jogo=perfis.get(chave), freestyle=freestyle,
            padrao=(default_env, estado), receita=receitas.get(chave, {}), roupa=roupa,
        )
        if ambiente is None:
            continue
        if ambiente.modo is not None and ambiente.divergencia is not None:
            profile = freestyle if freestyle is not None else perfis.get(chave)
            divergencias.append(
                {
                    "appid": int(chave),
                    "profile": str(getattr(profile, "name", "?")),
                    "mascara_perfil": ambiente.modo.mascara,
                    "mascara_viva": flavor,
                    "motivo": ambiente.divergencia,
                    "em_cena": int(chave) in em_cena,
                }
            )
        _write_atomic(
            target / name, _render(ambiente.no_arquivo, ambiente.estado, ambiente.roupa))
        desired.add(name)
    devolver(lambda: foto.publicar(divergencias))
    for stale in target.glob("steam_app_*.env"):
        if stale.name not in desired:
            with contextlib.suppress(OSError):
                stale.unlink()
    _espelhar_nas_caixas(target, desired)
    devolver(foto.carimbar)
    from hefesto_dualsense4unix.integrations.cura_por_estrada import (
        curar_todas_as_estradas,
    )

    estradas = curar_todas_as_estradas()
    ks = _device_ks_nos_lancadores()
    logger.info(
        "launch_env_materializado",
        native=native,
        emulacao=enabled,
        mascara=flavor,
        backends=backends,
        arquivos=len(desired),
        estradas=list(estradas),
        device_ks=ks,
        foto_ms=round(foto.foto_ms, 1),
        fora_ms=round((time.perf_counter() - t0) * 1000, 1),
    )


def _o_modo_padrao(foto: _FotoDoLancamento) -> ModoAntecipado:
    return foto.modo_do_computador if foto.modo_do_computador is not None else foto.modo_vivo


def _o_ambiente_padrao(foto: _FotoDoLancamento) -> tuple[dict[str, str], str]:
    padrao = _o_modo_padrao(foto)
    estado = padrao.como_estado()
    default_env = env_do_modo(padrao, externos=foto.externos)
    if "SDL_GAMECONTROLLER_IGNORE_DEVICES" in default_env:
        arriscados = _nativos_fora_da_antecipacao(_load_profiles(foto.leitor))
        if arriscados:
            del default_env["SDL_GAMECONTROLLER_IGNORE_DEVICES"]
            estado += " ignore_omitido=perfil_nativo_sem_appid"
            logger.info(
                "launch_env_ignore_omitido_por_perfil_nativo",
                perfis=arriscados,
            )
    return default_env, estado


def _o_modo_do_jogo(
    foto: _FotoDoLancamento, appid: int, do_jogo: Any, freestyle: Any | None
) -> ModoAntecipado | None:
    perfil = _com_o_modo_que_vale(freestyle if freestyle is not None else do_jogo, foto.computador)
    do_arme = None
    if freestyle is None and getattr(perfil, "mode", None) is None:
        do_arme = foto.modos_do_arme.get(int(appid))
    return _modo_antecipado(
        perfil,
        flavor_atual=foto.flavor,
        backends=list(foto.backends),
        identidade=foto.identidade,
        permite_uhid=foto.permite_uhid,
        fisicos=foto.fisicos,
        vpads_previstos=foto.vpads_previstos,
        modo=do_arme,
    )


def _o_ambiente_do_comum(foto: _FotoDoLancamento, default_env: dict[str, str]) -> dict[str, str]:
    do_comum = env_do_modo(
        replace(_o_modo_padrao(foto), roupa=ROUPA_COMUM), externos=foto.externos
    )
    if "SDL_GAMECONTROLLER_IGNORE_DEVICES" not in default_env:
        do_comum.pop("SDL_GAMECONTROLLER_IGNORE_DEVICES", None)
    return do_comum


class _OsJogosDoComum:
    def __init__(self, foto: _FotoDoLancamento) -> None:
        self._foto = foto
        self._lidos: dict[str, str] | None = None

    def __call__(self) -> dict[str, str]:
        if self._lidos is None:
            self._lidos = _jogos_do_comum(self._foto)
        return self._lidos

    def roupa(self, appid: int | str) -> tuple[int, str] | None:
        fonte = self().get(str(appid))
        return (ROUPA_COMUM, fonte) if fonte is not None else None


def _a_roupa_do_jogo(
    foto: _FotoDoLancamento, comuns: _OsJogosDoComum, appid: int | str
) -> tuple[int, str] | None:
    do_arme = foto.roupas_do_arme.get(int(appid))
    if do_arme is None:
        return comuns.roupa(appid)
    if do_arme != ROUPA_COMUM:
        return None
    return comuns.roupa(appid) or (ROUPA_COMUM, "arme")


@dataclass(frozen=True)
class AmbienteDoJogo:
    env: dict[str, str]
    receita: dict[str, str]
    estado: str
    roupa: tuple[int, str] | None = None
    modo: ModoAntecipado | None = None
    divergencia: str | None = None

    @property
    def no_arquivo(self) -> dict[str, str]:
        return {**self.env, **self.receita}


def o_ambiente_do_jogo(
    foto: _FotoDoLancamento,
    appid: int | str,
    *,
    do_jogo: Any,
    freestyle: Any | None,
    padrao: tuple[dict[str, str], str],
    receita: Mapping[str, str],
    roupa: Callable[[], tuple[int, str] | None],
) -> AmbienteDoJogo | None:
    default_env, estado = padrao
    modo = _o_modo_do_jogo(foto, int(appid), do_jogo, freestyle) if do_jogo is not None else None
    if modo is not None:
        vestida = roupa() if freestyle is None and modo.veste_roupa else None
        if vestida is not None:
            modo = replace(modo, roupa=vestida[0])
        divergencia = divergencia_de_mascara(
            modo, native_vivo=foto.native, emulacao_viva=foto.enabled, flavor_vivo=foto.flavor,
        )
        do_perfil = f"{modo.motivo} | {modo.como_estado()}"
        if divergencia is not None:
            do_perfil += f" divergente={divergencia}"
        return AmbienteDoJogo(
            env_do_modo(modo, externos=foto.externos), dict(receita),
            f"{do_perfil} | vivo: {estado}",
            vestida, modo, divergencia,
        )
    vestida = roupa() if freestyle is None and _o_modo_padrao(foto).veste_roupa else None
    if vestida is not None:
        return AmbienteDoJogo(
            _o_ambiente_do_comum(foto, default_env), dict(receita),
            f"roupa do jogo | vivo: {estado}", vestida,
        )
    if receita:
        return AmbienteDoJogo(
            dict(default_env), dict(receita), f"receita de ambiente | vivo: {estado}")
    return None


def ambiente_do_lancamento(
    daemon: DaemonProtocol, appid: int, receitas: dict[str, dict[str, str]] | None = None,
    folha: FolhaDoLancamento | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    appid = int(appid)
    marker = read_last_run_marker() if folha is None else folha.marker
    armado: dict[str, Any] | None = None
    if marker is not None and marker[0] == appid:
        try:
            armado = arm_launch_profile(daemon, folha=folha)
        except Exception as exc:
            logger.warning("launch_ambiente_arme_falhou", appid=appid, err=str(exc))
    foto = _foto_do_lancamento(daemon, no_fio=folha is not None, com_as_vozes=False, folha=folha)
    if marker is not None and marker[0] == appid:
        try:
            _registrar_a_entrega(daemon, foto, appid, marker[1])
        except Exception as exc:
            logger.warning("launch_entrega_nao_registrada", appid=appid, err=str(exc))
    padrao = _o_ambiente_padrao(foto)
    comuns = _OsJogosDoComum(foto)
    ambiente = o_ambiente_do_jogo(
        foto, appid,
        do_jogo=next((p for a, p in _steam_profiles(foto.leitor) if a == appid), None),
        freestyle=_o_freestyle_que_manda(foto.leitor), padrao=padrao,
        receita=(_receitas_dos_jogos() if receitas is None else receitas).get(str(appid), {}),
        roupa=lambda: _a_roupa_do_jogo(foto, comuns, appid),
    )
    env, estado = padrao if ambiente is None else (ambiente.env, ambiente.estado)
    receita = {} if ambiente is None else ambiente.receita
    linhas = [f"{chave}={valor}" for chave, valor in env.items() if chave in ENV_ALLOWLIST]
    logger.info(
        "launch_ambiente_entregue",
        appid=appid,
        armado=bool(isinstance(armado, dict) and armado.get("armado")),
        estado=estado,
        ms=round((time.perf_counter() - t0) * 1000, 1),
    )
    return {
        "appid": appid,
        "linhas": linhas,
        "receita": [f"{chave}={valor}" for chave, valor in receita.items()],
        "estado": estado,
    }


def _registrar_a_entrega(
    daemon: DaemonProtocol, foto: _FotoDoLancamento, appid: int, epoch: int
) -> None:
    entrega = EntregaDoAmbiente(
        appid, epoch, cobertura_total(backends=foto.backends, fisicos=foto.fisicos),
        len(foto.backends), foto.fisicos,
    )
    daemon._launch_env_entregue = entrega  # type: ignore[attr-defined]

    def gravar() -> None:
        try:
            _write_atomic(launch_env_dir(ensure=True) / ARQUIVO_DA_ENTREGA, entrega.como_texto())
        except OSError as exc:
            logger.warning("launch_entrega_nao_gravou", appid=appid, err=str(exc))

    escrevente = _ESCREVENTE
    if escrevente is not None and escrevente.vivo() and escrevente.atende_aqui():
        escrevente.pedir_o_carimbo((appid, "entrega", epoch), gravar)
    else:
        gravar()
    previstos = _vpads_previstos(daemon, foto.fisicos)
    if not foto.native and foto.enabled and previstos > len(foto.backends):
        logger.warning(
            "launch_ambiente_entregue_sem_cobertura",
            appid=appid,
            vpads=len(foto.backends),
            previstos=previstos,
            fisicos=foto.fisicos,
        )


def o_ambiente_no_status(
    daemon: DaemonProtocol | None, params: Any,
    receitas: dict[str, dict[str, str]] | None = None,
    folha: FolhaDoLancamento | None = None,
) -> dict[str, Any]:
    appid = params.get("appid") if isinstance(params, dict) else None
    if appid is None:
        return _o_ambiente_da_chave_no_status(daemon, params, receitas, folha)
    if isinstance(appid, bool) or not isinstance(appid, int) or appid <= 0:
        raise ValueError("daemon.status: 'appid' deve ser inteiro positivo")
    if daemon is None:
        return {}
    try:
        return {"ambiente": ambiente_do_lancamento(daemon, appid, receitas, folha)}
    except Exception as exc:
        logger.warning("launch_ambiente_falhou", appid=appid, err=str(exc))
        return {}


def _o_jogo_do_pedido(params: Any) -> str | None:
    jogo = params.get("jogo") if isinstance(params, dict) else None
    if jogo is None:
        return None
    if not isinstance(jogo, str) or not e_jogo_de_fora(jogo):
        raise ValueError("daemon.status: 'jogo' deve ter a forma jogo:<id>:<chave>")
    return jogo


def _o_ambiente_da_chave_no_status(
    daemon: DaemonProtocol | None, params: Any,
    receitas: dict[str, dict[str, str]] | None, folha: FolhaDoLancamento | None,
) -> dict[str, Any]:
    jogo = _o_jogo_do_pedido(params)
    if jogo is None or daemon is None:
        return {}
    try:
        return {"ambiente": _ambiente_do_jogo_pela_chave(daemon, jogo, receitas, folha)}
    except Exception as exc:
        logger.warning("launch_ambiente_falhou", jogo=jogo, err=str(exc))
        return {}


def _ambiente_do_jogo_pela_chave(
    daemon: DaemonProtocol, jogo: str, receitas: dict[str, dict[str, str]] | None = None,
    folha: FolhaDoLancamento | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    foto = _foto_do_lancamento(daemon, no_fio=folha is not None, com_as_vozes=False, folha=folha)
    padrao = _o_ambiente_padrao(foto)
    comuns = _OsJogosDoComum(foto)
    ambiente = o_ambiente_do_jogo(
        foto, jogo,
        do_jogo=None,
        freestyle=_o_freestyle_que_manda(foto.leitor), padrao=padrao,
        receita=(_receitas_dos_jogos() if receitas is None else receitas).get(jogo, {}),
        roupa=lambda: comuns.roupa(jogo),
    )
    env, estado = padrao if ambiente is None else (ambiente.env, ambiente.estado)
    receita = {} if ambiente is None else ambiente.receita
    linhas = [f"{chave}={valor}" for chave, valor in env.items() if chave in ENV_ALLOWLIST]
    logger.info("launch_ambiente_entregue", jogo=jogo, armado=False, estado=estado,
                ms=round((time.perf_counter() - t0) * 1000, 1))
    return {"jogo": jogo, "linhas": linhas, "estado": estado,
            "receita": [f"{chave}={valor}" for chave, valor in receita.items()]}


def _receitas_dos_jogos() -> dict[str, dict[str, str]]:
    try:
        from hefesto_dualsense4unix.integrations import receitas_de_ambiente

        return receitas_de_ambiente.ambientes_dos_jogos()
    except Exception:
        logger.debug("receitas_de_ambiente_falhou", exc_info=True)
        return {}


def _rodar_na_hora(acao: Callable[[], None]) -> None:
    acao()


_TRAVA_DA_ESCRITA = threading.Lock()
_ULTIMA_ORDEM_ESCRITA = 0


def _escrever_o_lancamento(
    foto: _FotoDoLancamento,
    devolver: Callable[[Callable[[], None]], None] = _rodar_na_hora,
) -> bool:
    global _ULTIMA_ORDEM_ESCRITA
    with _TRAVA_DA_ESCRITA:
        if foto.ordem <= _ULTIMA_ORDEM_ESCRITA:
            return False
        try:
            _a_parte_de_fora(foto, devolver)
        except Exception:
            logger.warning("launch_env_materialize_falhou", exc_info=True)
        _ULTIMA_ORDEM_ESCRITA = foto.ordem
        return True


def _a_foto_ou_nada(daemon: DaemonProtocol, *, no_fio: bool) -> _FotoDoLancamento | None:
    try:
        return _foto_do_lancamento(daemon, no_fio=no_fio)
    except Exception:
        logger.warning("launch_env_materialize_falhou", exc_info=True)
        return None


class _OQueOFioLe:
    def __init__(
        self, freestyle_ligado: bool, perfis_lidos: tuple[Any, ...] | None = None
    ) -> None:
        self.controller = None
        self.store = _StoreDaFoto(freestyle_ligado)
        self.perfis_lidos = perfis_lidos


@dataclass(frozen=True)
class _StoreDaFoto:
    freestyle_ligado: bool


@dataclass(frozen=True)
class _FotoDoLancamento:
    ordem: int
    native: bool
    enabled: bool
    flavor: str
    backends: tuple[str, ...]
    fisicos: int
    modo_vivo: ModoAntecipado
    em_cena: frozenset[int]
    identidade: str | None
    permite_uhid: bool
    vpads_previstos: int
    leitor: Any
    publicar: Callable[[list[dict[str, Any]]], None]
    carimbar: Callable[[], None]
    foto_ms: float
    o_dono_esconde: Callable[[], bool] = lambda: False
    a_roupa_aqueceu: Callable[[], None] = lambda: None
    modos_do_arme: Mapping[int, Any] = field(default_factory=dict)
    roupas_do_arme: Mapping[int, int] = field(default_factory=dict)
    modo_do_computador: ModoAntecipado | None = None
    externos: tuple[tuple[int, int], ...] = ()
    comuns: Mapping[str, str] | None = None
    computador: Any = None


def _o_dono_esconde(daemon: Any) -> bool:
    if getattr(daemon, "_hidraw_broker_client", None) is None:
        return False
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import _o_broker_atende

    return _o_broker_atende(daemon)


_ORDEM_DAS_FOTOS = itertools.count(1)


def _foto_do_lancamento(
    daemon: DaemonProtocol, *, no_fio: bool, com_as_vozes: bool = True,
    folha: FolhaDoLancamento | None = None,
) -> _FotoDoLancamento:
    t0 = time.perf_counter()
    native, enabled, flavor, backends, fisicos = _snapshot(daemon)
    modo_vivo = modo_do_estado_vivo(
        daemon, native=native, enabled=enabled, flavor=flavor,
        backends=backends, fisicos=fisicos,
    )
    if com_as_vozes:
        _as_vozes_do_diagnostico(daemon, native=native, enabled=enabled, backends=backends)
    from hefesto_dualsense4unix.profiles.manager import o_freestyle_manda

    freestyle_ligado = o_freestyle_manda(getattr(daemon, "store", None))
    recibo = a_assinatura(daemon, native, enabled, flavor, backends, fisicos)
    em_transito_na_foto = em_transito(daemon)

    ordem = next(_ORDEM_DAS_FOTOS)

    def carimbar() -> None:
        if ordem < _ULTIMA_ORDEM_ESCRITA:
            return
        with contextlib.suppress(Exception):
            daemon._launch_env_assinatura = recibo  # type: ignore[attr-defined]

    def publicar(divergencias: list[dict[str, Any]]) -> None:
        if ordem < _ULTIMA_ORDEM_ESCRITA:
            return
        if em_transito_na_foto:
            daemon._foto_em_transito = True  # type: ignore[attr-defined]
            armar_rematerializacao(daemon, motivo="foto em trânsito sem divergência publicada")
            return
        _publicar_divergencias(daemon, divergencias)

    return _FotoDoLancamento(
        ordem=ordem,
        native=native,
        enabled=enabled,
        flavor=flavor,
        backends=tuple(backends),
        fisicos=fisicos,
        modo_vivo=modo_vivo,
        em_cena=_em_cena_de_memoria(daemon),
        identidade=_identidade_do_primario(daemon),
        permite_uhid=_permite_uhid(daemon),
        vpads_previstos=_vpads_previstos(daemon, fisicos),
        leitor=(
            _OQueOFioLe(freestyle_ligado, None if folha is None else folha.perfis)
            if no_fio else daemon
        ),
        publicar=publicar,
        carimbar=carimbar,
        foto_ms=(time.perf_counter() - t0) * 1000,
        o_dono_esconde=lambda: _o_dono_esconde(daemon),
        a_roupa_aqueceu=lambda: _a_roupa_aqueceu(daemon),
        modos_do_arme=_os_modos_dos_armes(daemon),
        roupas_do_arme=_as_roupas_dos_armes(daemon),
        modo_do_computador=modo_do_computador(daemon, modo_vivo=modo_vivo, fisicos=fisicos),
        externos=recibo[7],
        comuns=None if folha is None else folha.comuns,
        computador=None if folha is None else folha.computador,
    )


def _as_vozes_do_diagnostico(
    daemon: DaemonProtocol, *, native: bool, enabled: bool, backends: list[str]
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import dedup_status

    dedup_ok, dedup_motivos = dedup_status(daemon)
    if not dedup_ok and not native and enabled and backends:
        logger.warning("dedup_broken", motivos=dedup_motivos, backends=backends)
    _avisar_canal_sem_imu(daemon, native=native, enabled=enabled)
    from hefesto_dualsense4unix.daemon.subsystems.rumble import (
        sem_dono_do_rumble,
    )

    if sem_dono_do_rumble(
        native=native, backends=backends, emulacao=enabled
    ):
        logger.warning(
            "rumble_sem_dono",
            motivo="sem_vpad_e_sem_modo_nativo",
            native=native,
            emulacao=enabled,
            backends=backends,
        )


class EscreventeDoLancamento:
    def __init__(
        self,
        devolver: Callable[[Callable[[], None]], None],
        laco: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        self._devolver = devolver
        self._laco_que_armou = laco
        self._trava = threading.Lock()
        self._pendente: _FotoDoLancamento | None = None
        self._carimbos: dict[Any, Callable[[], None]] = {}
        self._carimbo_gravando: Any = None
        self._tem_pedido = threading.Event()
        self._parar = False
        self.escritas = 0
        self._pedida = 0
        self._pousada = 0
        self._fio = threading.Thread(
            target=self._laco, name="hefesto-lancamento", daemon=True
        )
        self._fio.start()

    def atende_aqui(self) -> bool:
        if self._laco_que_armou is None:
            return True
        try:
            return asyncio.get_running_loop() is self._laco_que_armou
        except RuntimeError:
            return False

    def vivo(self) -> bool:
        laco = self._laco_que_armou
        return laco is None or not laco.is_closed()

    def pedir(self, foto: _FotoDoLancamento) -> None:
        with self._trava:
            self._pendente = foto
            self._pedida = max(self._pedida, foto.ordem)
            self._tem_pedido.set()

    def pedir_o_carimbo(self, chave: Any, gravar: Callable[[], None]) -> bool:
        with self._trava:
            if chave in self._carimbos or chave == self._carimbo_gravando:
                return False
            appid = chave[0]
            for velha in [c for c in self._carimbos if c[0] == appid]:
                del self._carimbos[velha]
            self._carimbos[chave] = gravar
            self._tem_pedido.set()
            return True


    def em_voo(self) -> bool:
        with self._trava:
            return self._pedida > self._pousada

    def _pousou(self, ordem: int) -> None:
        with self._trava:
            self._pousada = max(self._pousada, ordem)

    def esvaziar_e_parar(self, teto_s: float = 5.0) -> None:
        with self._trava:
            self._parar = True
            self._tem_pedido.set()
        self._fio.join(teto_s)

    def _gravar_os_carimbos(self) -> None:
        while True:
            with self._trava:
                if not self._carimbos:
                    self._carimbo_gravando = None
                    return
                chave = next(iter(self._carimbos))
                gravar = self._carimbos.pop(chave)
                self._carimbo_gravando = chave
            try:
                gravar()
            except Exception as exc:
                logger.warning("ponte_escada_carimbo_falhou", chave=str(chave), err=str(exc))

    def _laco(self) -> None:
        while True:
            self._tem_pedido.wait()
            with self._trava:
                self._tem_pedido.clear()
            self._gravar_os_carimbos()
            with self._trava:
                foto, self._pendente = self._pendente, None
                parar = self._parar
            if foto is not None:
                try:
                    if _escrever_o_lancamento(foto, self._devolver):
                        self.escritas += 1
                finally:
                    def pousou(ordem: int = foto.ordem) -> None:
                        self._pousou(ordem)

                    with contextlib.suppress(Exception):
                        self._devolver(pousou)
            if not parar:
                continue
            with self._trava:
                if self._pendente is None and not self._carimbos:
                    return
                self._tem_pedido.set()


_ESCREVENTE: EscreventeDoLancamento | None = None


def _a_escrita_em_voo() -> bool:
    escrevente = _ESCREVENTE
    return escrevente is not None and escrevente.vivo() and escrevente.em_voo()


def armar_o_escrevente(
    devolver: Callable[[Callable[[], None]], None],
    laco: asyncio.AbstractEventLoop | None = None,
) -> EscreventeDoLancamento | None:
    global _ESCREVENTE
    velho = _ESCREVENTE
    if velho is not None and velho.vivo():
        return None
    _ESCREVENTE = EscreventeDoLancamento(devolver, laco)
    if velho is not None:
        velho.esvaziar_e_parar(teto_s=0.0)
    return _ESCREVENTE


def desarmar_o_escrevente(escrevente: EscreventeDoLancamento, teto_s: float = 5.0) -> None:
    global _ESCREVENTE
    if _ESCREVENTE is escrevente:
        _ESCREVENTE = None
    escrevente.esvaziar_e_parar(teto_s)


@dataclass(frozen=True)
class FolhaDoLancamento:
    marker: tuple[int, int] | None
    marker_pid: int | None
    exit_marker: int | None
    exit_pid: int | None
    allowlist: frozenset[int]
    selo: SeloDosPerfis
    perfis: tuple[Any, ...] | None = field(default=None, compare=False)
    arme: LeituraDoArme | None = field(default=None, compare=False)
    comuns: Mapping[str, str] | None = field(default=None, compare=False)
    entrega: EntregaDoAmbiente | None = None
    fonte: tuple[int, str, int] | None = None
    computador: Any = field(default=None, compare=False)


FOLHA_EM_BRANCO = FolhaDoLancamento(None, None, None, None, frozenset(), ())


@dataclass(frozen=True)
class LeituraDoArme:
    marker: tuple[int, int]
    na_allowlist: bool
    roupa: int
    perfil: Any | None
    ja_lido: tuple[Any, Any] | None
    outro_jogo: Callable[[], tuple[bool, list[int]]]
    arranjo: tuple[Any] | None = None
    perfis: tuple[Any, ...] = ()
    computador: Any = None
    bandeiras: Mapping[str, str | None] | None = None


def _ler_o_arme(
    daemon: Any, marker: tuple[int, int], allowlist: Collection[int], *,
    base_dir: Path | None = None, leitor: Any = None,
) -> LeituraDoArme:
    appid = marker[0]
    na_allowlist = appid in allowlist
    roupa = ROUPA_EDGE if na_allowlist else _a_roupa_da_largada(marker, base_dir)
    fonte = daemon if leitor is None else leitor
    perfil = next((p for a, p in _steam_profiles(fonte) if a == appid), None)
    if leitor is None:
        return LeituraDoArme(
            marker, na_allowlist, roupa, perfil, None, lambda: _ha_outro_jogo_vivo(daemon, appid))
    from hefesto_dualsense4unix.utils.session import ler_as_bandeiras_do_modo

    ja_lido = None if perfil is None else _o_perfil_que_vale(perfil)
    aquecer_a_sessao = getattr(daemon, "_arranjo_da_sessao", None)
    if callable(aquecer_a_sessao):
        aquecer_a_sessao()
    return LeituraDoArme(
        marker, na_allowlist, roupa, perfil, ja_lido,
        _a_resposta_do_outro_jogo(daemon, appid),
        (ja_lido[1] if ja_lido is not None else _o_perfil_do_arranjo(daemon),),
        tuple(_load_profiles(leitor)), _o_computador_lido(), ler_as_bandeiras_do_modo(),
    )


_ROUPA_DO_ARME = "roupa_do_arme"


def _a_roupa_que_o_arme_guardou(marker: tuple[int, int], base_dir: Path | None) -> int | None:
    campos = _read_kv_int_fields_do_disco((base_dir or launch_env_dir()) / _ROUPA_DO_ARME)
    if _o_marker_dos_campos(campos) != tuple(marker) or "roupa" not in campos:
        return None
    return roupa_normalizada(campos["roupa"])


def _a_roupa_da_largada(marker: tuple[int, int], base_dir: Path | None) -> int:
    guardada = _a_roupa_que_o_arme_guardou(marker, base_dir)
    if guardada is not None:
        logger.info("launch_arm_roupa_da_largada", appid=marker[0], roupa=f"{guardada:04x}")
        return guardada
    return roupa_gravada(marker[0], base_dir, lido_ate=marker[1])


def _guardar_a_roupa_da_largada(
    marker: tuple[int, int], roupa: int, base_dir: Path | None
) -> None:
    if _a_roupa_que_o_arme_guardou(marker, base_dir) == roupa:
        return
    pasta = base_dir if base_dir is not None else launch_env_dir(ensure=True)
    try:
        _write_atomic(
            pasta / _ROUPA_DO_ARME, f"appid={marker[0]}\nepoch={marker[1]}\nroupa={roupa}\n")
    except OSError as exc:
        logger.warning("launch_arm_roupa_da_largada_nao_guardada", appid=marker[0], err=str(exc))


def a_roupa_da_largada_viva(
    base_dir: Path | None = None,
) -> tuple[tuple[int, int], int] | None:
    marker = read_last_run_marker(base_dir)
    if marker is None:
        return None
    guardada = _a_roupa_que_o_arme_guardou(marker, base_dir)
    if guardada is None:
        return None
    from hefesto_dualsense4unix.integrations.steam_launch_options import appids_de_jogo_vivos

    if marker[0] not in appids_de_jogo_vivos():
        return None
    return marker, guardada


def _rearmar_a_roupa_do_jogo_vivo(
    daemon: Any, marker: tuple[int, int], base_dir: Path | None
) -> None:
    if getattr(daemon, "_launch_armed_for", None) is not None:
        return
    conferida = getattr(daemon, "_roupa_da_largada_conferida", None)
    if not (isinstance(conferida, tuple) and conferida[0] == marker):
        conferida = (marker, _ler_fora_do_laco(lambda: a_roupa_da_largada_viva(base_dir)))
        daemon._roupa_da_largada_conferida = conferida
        if _no_laco_do_servico():
            return
    pendente = conferida[1]
    if pendente is None or not pendente.done():
        return
    daemon._roupa_da_largada_conferida = (marker, None)
    try:
        viva = pendente.result()
    except Exception as exc:
        logger.warning("launch_arm_roupa_do_jogo_vivo_nao_lida", appid=marker[0], err=str(exc))
        return
    if viva is None or viva[0] != marker:
        if getattr(daemon, "_roupa_da_largada_no_boot", None) == marker:
            _soltar_a_trava_do_lancamento(daemon)
            _vestir_para_o_jogo(daemon, marker[0], ROUPA_FORA_DO_JOGO)
        return
    roupa = viva[1]
    if roupa == ROUPA_FORA_DO_JOGO:
        return
    daemon._launch_armed_for = marker
    logger.info("launch_arm_roupa_do_jogo_vivo", appid=marker[0], roupa=f"{roupa:04x}")
    _soltar_a_trava_do_lancamento(daemon)
    _vestir_para_o_jogo(daemon, marker[0], roupa)
    _travar_o_pad_que_o_jogo_vai_abrir(daemon, marker[0], marker[1])


def _ler_fora_do_laco(ler: Callable[[], Any]) -> Future[Any]:
    from hefesto_dualsense4unix.profiles.manager import FIO_DO_PERFIL

    if _no_laco_do_servico():
        return FIO_DO_PERFIL.submit(ler)
    lida: Future[Any] = Future()
    try:
        lida.set_result(ler())
    except Exception as exc:
        lida.set_exception(exc)
    return lida


def _o_computador_lido() -> Any:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador

    try:
        return o_computador()
    except Exception as exc:
        logger.warning("launch_arm_computador_nao_lido", err=str(exc))
        return None


def _o_perfil_que_vale(perfil: Any) -> tuple[Any, Any] | None:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale

    try:
        return perfil, o_que_vale(perfil)
    except Exception as exc:
        logger.warning("launch_arm_computador_nao_lido", err=str(exc))
        return None


def _a_resposta_do_outro_jogo(
    daemon: Any, appid: int
) -> Callable[[], tuple[bool, list[int]]]:
    try:
        resposta = _ha_outro_jogo_vivo(daemon, appid)
    except Exception as exc:
        erro = exc

        def levantar() -> tuple[bool, list[int]]:
            raise erro

        return levantar
    return lambda: resposta


def _o_perfil_do_arranjo(daemon: Any) -> Any:
    perguntar = getattr(daemon, "_perfil_do_arranjo", None)
    return perguntar() if callable(perguntar) else None


def _na_janela_do_arme(marker: tuple[int, int] | None) -> bool:
    return marker is not None and (time.time() - marker[1]) <= LAUNCH_ARM_WINDOW_SEC


def a_folha_com_o_arme(
    daemon: Any = None,
    anterior: FolhaDoLancamento | None = None,
    *,
    com_os_perfis: bool = False,
) -> FolhaDoLancamento:
    folha = ler_a_folha()
    no_prazo = _na_janela_do_arme(folha.marker)
    if not (no_prazo or com_os_perfis):
        return folha
    memoria = anterior if anterior is not None and anterior.selo == folha.selo else None
    perfis = memoria.perfis if memoria is not None else None
    if perfis is None:
        sem_lista: Any = _OQueOFioLe(False)
        perfis = tuple(_load_profiles(sem_lista))
    arme = memoria.arme if memoria is not None else None
    if not no_prazo or folha.marker is None:
        arme = None
    elif arme is None or arme.marker != folha.marker:
        arme = _ler_o_arme(
            daemon, folha.marker, folha.allowlist, leitor=_OQueOFioLe(False, perfis))
    return replace(folha, perfis=perfis, arme=arme)


def a_folha_do_pedido(daemon: Any) -> FolhaDoLancamento:
    folha = a_folha_com_o_arme(daemon, com_os_perfis=True)
    return replace(folha, comuns=_ler_os_comuns(
        folha.allowlist, so_o_cache=True, ao_aquecer=lambda: _a_roupa_aqueceu(daemon)),
        computador=folha.arme.computador if folha.arme is not None else _o_computador_lido())


def ler_a_folha() -> FolhaDoLancamento:
    base = launch_env_dir()
    rodou = _read_kv_int_fields(base / "last_run")
    saiu = _read_kv_int_fields(base / "last_exit")
    return FolhaDoLancamento(
        marker=_o_marker_dos_campos(rodou),
        marker_pid=rodou.get("pid"),
        exit_marker=saiu.get("epoch"),
        exit_pid=saiu.get("pid"),
        allowlist=frozenset(steam_input_appids()),
        selo=selo_dos_perfis(),
        entrega=read_a_entrega(),
        fonte=read_a_fonte(),
    )


REDE_DA_FOLHA_S = 60.0


def _a_ficha_das_pastas() -> tuple[Any, ...] | None:
    dono = _ode.dono_armado()
    if dono is None:
        return None
    from hefesto_dualsense4unix.integrations.steam_launch_options import (
        steam_input_allowlist_path,
    )
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    lista = steam_input_allowlist_path()
    pedidos: list[tuple[str, str]] = []
    ausentes: list[str] = []
    for pasta, prefixo in (
        (profiles_dir(), ""), (launch_env_dir(), ""), (lista.parent, lista.name),
    ):
        raiz = str(pasta)
        if dono.olhar_a_pasta(raiz, prefixo):
            pedidos.append((raiz, _ode.NOMES))
        elif pasta.is_dir():
            return None
        else:
            ausentes.append(raiz)
    ficha = dono.ficha(*pedidos)
    return None if ficha is None else (ficha, tuple(ausentes))


class CadernoDoLancamento:
    def __init__(
        self,
        laco: asyncio.AbstractEventLoop,
        ao_mudar: Callable[[], None],
        periodo_s: float,
        folha: FolhaDoLancamento | None = None,
        daemon: Any = None,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._relogio = relogio
        self._ficha: tuple[Any, ...] | None = None
        self._lida_em = float("-inf")
        self._laco = laco
        self._daemon = daemon
        self._ao_mudar = ao_mudar
        self._periodo_s = periodo_s
        self._folha = folha
        self._fio = threading.Thread(
            target=self._ler_sempre, name="hefesto-caderno-do-lancamento", daemon=True
        )
        self._fio.start()

    def atende_aqui(self) -> bool:
        try:
            return asyncio.get_running_loop() is self._laco
        except RuntimeError:
            return False

    def folha(self) -> FolhaDoLancamento | None:
        return self._folha

    def vivo(self) -> bool:
        return self._fio.is_alive()

    def _a_folha_de_agora(self, anterior: FolhaDoLancamento | None) -> FolhaDoLancamento:
        try:
            ficha = _a_ficha_das_pastas()
        except Exception:
            logger.debug("caderno_do_lancamento_ficha_falhou", exc_info=True)
            ficha = None
        agora = self._relogio()
        if (
            ficha is not None and ficha == self._ficha and anterior is not None
            and anterior.arme is None and not _na_janela_do_arme(anterior.marker)
            and agora - self._lida_em < REDE_DA_FOLHA_S
        ):
            return anterior
        nova = a_folha_com_o_arme(self._daemon, anterior)
        self._ficha, self._lida_em = ficha, agora
        return nova

    def _ler_sempre(self) -> None:
        while not self._laco.is_closed():
            anterior = self._folha
            nova = self._a_folha_de_agora(anterior)
            if nova != anterior or (anterior is not None and nova.arme is not anterior.arme):
                self._folha = nova
                with contextlib.suppress(RuntimeError):
                    self._laco.call_soon_threadsafe(self._ao_mudar)
            time.sleep(self._periodo_s)


def a_folha_do_relogio(
    daemon: Any, ao_mudar: Callable[[], None], periodo_s: float
) -> FolhaDoLancamento | None:
    try:
        laco = asyncio.get_running_loop()
    except RuntimeError:
        return a_folha_com_o_arme(daemon)
    caderno = getattr(daemon, "_caderno_do_lancamento", None)
    if not (isinstance(caderno, CadernoDoLancamento) and caderno.atende_aqui()):
        caderno = CadernoDoLancamento(laco, ao_mudar, periodo_s, daemon=daemon)
        daemon._caderno_do_lancamento = caderno
    elif not caderno.vivo():
        caderno = CadernoDoLancamento(laco, ao_mudar, periodo_s, caderno.folha(), daemon)
        daemon._caderno_do_lancamento = caderno
    return caderno.folha()


def _identidade_do_primario(daemon: Any) -> str | None:
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import primary_identity

        return primary_identity(daemon)
    return None


def _mascara_do_primario(daemon: Any, cfg: Any) -> str:
    sessao = str(getattr(cfg, "gamepad_flavor", "dualsense") or "dualsense")
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            mascara_efetiva,
            mascara_vestida,
        )

        vivo = mascara_vestida(daemon)
        if isinstance(vivo, str) and vivo:
            return vivo
        return mascara_efetiva(_identidade_do_primario(daemon), sessao)
    return sessao


def _mascara_do_cartao(profile: Any, identidade: str | None) -> str | None:
    if not identidade:
        return None
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import normalizar_mascara

    controles = getattr(profile, "controllers", None)
    if not isinstance(controles, dict):
        return None
    chave = norm_mac(identidade)
    dele = controles.get(chave) if chave else None
    return normalizar_mascara(getattr(dele, "mascara", None))


def _mascara_prevista(
    profile: Any, mode: Any, *, flavor_atual: str, identidade: str | None
) -> str:
    do_cartao = _mascara_do_cartao(profile, identidade)
    if do_cartao is not None:
        return do_cartao
    if getattr(mode, "kind", None) == "gamepad":
        from hefesto_dualsense4unix.daemon.lifecycle import _o_par_do_pad

        return _o_par_do_pad(mode)[1]
    return str(getattr(mode, "gamepad_flavor", None) or flavor_atual)


def _backends_da_troca(
    mascara: str, caminho: Any, permite_uhid: bool, *, quantos: int = 1
) -> tuple[str, ...]:
    from hefesto_dualsense4unix.integrations.uhid_gamepad import uhid_available
    from hefesto_dualsense4unix.integrations.virtual_pad import quer_uhid

    canal_proprio = quer_uhid(caminho, mascara)
    canal = "uhid" if (canal_proprio and permite_uhid and uhid_available()) else "uinput"
    return (canal,) * max(1, quantos)


def _vpads_previstos(daemon: Any, fisicos: int) -> int:
    cfg = getattr(daemon, "config", None)
    if fisicos > 1 and bool(getattr(cfg, "coop_enabled", False)):
        return fisicos
    return 1


def modo_do_estado_vivo(
    daemon: Any,
    *,
    native: bool,
    enabled: bool,
    flavor: str,
    backends: Sequence[str],
    fisicos: int,
) -> ModoAntecipado:
    fisicos = max(0, int(fisicos))
    if native:
        return ModoAntecipado(
            native=True, emulacao=False, mascara=flavor,
            backends=tuple(backends), motivo="modo nativo (o jogo vê o físico)",
            fisicos=fisicos,
        )
    if enabled and backends:
        return ModoAntecipado(
            native=False, emulacao=True, mascara=flavor,
            backends=tuple(backends), motivo="estado vivo",
            fisicos=fisicos,
        )
    if enabled:
        return ModoAntecipado(
            native=False, emulacao=False, mascara=flavor,
            backends=(), motivo="emulação ligada sem vpad (falha)",
            fisicos=fisicos,
        )
    cfg = getattr(daemon, "config", None)
    return ModoAntecipado(
        native=False, emulacao=False, mascara=flavor,
        backends=_backends_da_troca(
            flavor, getattr(cfg, "gamepad_caminho", None), _permite_uhid(daemon),
            quantos=_vpads_previstos(daemon, fisicos),
        ),
        motivo="pronto para o PS + R3 (sem vpad agora)",
        fisicos=fisicos, pronto_para_troca=True,
    )


def modo_do_computador(
    daemon: Any, *, modo_vivo: ModoAntecipado, fisicos: int
) -> ModoAntecipado:
    guardado = _o_modo_guardado(daemon)
    if guardado is None or guardado.par == _o_par_vivo(daemon):
        return modo_vivo
    par, fisicos = guardado.par, max(0, int(fisicos))
    if par.native:
        return ModoAntecipado(
            native=True, emulacao=False, mascara=par.mascara, backends=(),
            motivo="modo do computador: nativo", fisicos=fisicos,
        )
    return ModoAntecipado(
        native=False, emulacao=par.enabled, mascara=par.mascara,
        backends=_backends_da_troca(
            par.mascara, par.caminho, _permite_uhid(daemon),
            quantos=_vpads_previstos(daemon, fisicos),
        ),
        motivo="modo do computador" if par.enabled else "modo do computador: pronto para o PS + R3",
        fisicos=fisicos, pronto_para_troca=not par.enabled,
    )


def _o_modo_e_o_da_ponte(perfil: Any, ponte: ponte_escada.Ponte) -> bool:
    do_perfil = ponte_escada.ponte_do_perfil(perfil, na_allowlist=ponte.steam_input)
    if do_perfil is None:
        return False
    return (do_perfil.kind, do_perfil.mascara) == (ponte.kind, ponte.mascara)


VARIAVEL_DO_JOGO = "HEFESTO_JOGO"

def e_jogo_de_fora(jogo: object) -> bool:
    from hefesto_dualsense4unix.mods.manifesto import LOJA_DA_STEAM, loja_da_chave

    return isinstance(jogo, str) and loja_da_chave(jogo) not in (None, LOJA_DA_STEAM)


def jogo_de_fora(mod_id: str, chave: str) -> str | None:
    from hefesto_dualsense4unix.mods.manifesto import chave_do_jogo
    return chave_do_jogo(mod_id, chave) or None


def ambiente_do_jogo_de_fora(
    mod_id: str, chave: str, environ: Mapping[str, str] | None = None
) -> dict[str, str]:
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ambiente_limpo

    env = ambiente_limpo(os.environ if environ is None else environ)
    env.pop(VARIAVEL_DO_JOGO, None)
    jogo = jogo_de_fora(mod_id, chave) if chave else None
    if jogo is not None:
        env[VARIAVEL_DO_JOGO] = jogo
    elif chave:
        logger.info("launch_jogo_de_fora_sem_identidade", mod=mod_id)
    return env


__all__ = [
    "ENV_ALLOWLIST",
    "FOLHA_EM_BRANCO",
    "JANELA_DE_SOSSEGO_SEC",
    "LAUNCH_ARM_WINDOW_SEC",
    "PAR_DUALSENSE_FISICO",
    "VARIAVEL_DO_JOGO",
    "WRAPPER_MARKER_WINDOW_SEC",
    "CadernoDoLancamento",
    "FolhaDoLancamento",
    "ModoAntecipado",
    "ParDoComputador",
    "_receitas_dos_jogos",
    "a_folha_do_relogio",
    "ambiente_do_jogo_de_fora",
    "ambiente_do_lancamento",
    "appid_do_jogo_da_vez",
    "appid_em_foco",
    "arm_launch_profile",
    "armar_rematerializacao",
    "cobertura_total",
    "compor_lista_vidpid",
    "compose_env",
    "divergencia_de_mascara",
    "divergencias_publicadas",
    "e_jogo_de_fora",
    "env_do_modo",
    "jogo_de_fora",
    "launch_session_appid",
    "ler_a_folha",
    "materialize_launch_env",
    "modo_do_computador",
    "modo_do_estado_vivo",
    "o_ambiente_no_status",
    "o_fim_do_jogo_devolve_o_modo",
    "pid_is_alive",
    "ponte_do_lancamento",
    "read_last_exit_marker",
    "read_last_exit_pid",
    "read_last_run_marker",
    "read_last_run_pid",
    "rematerializar_se_sossegou",
    "steam_appid_from_wm_class",
    "steam_input_appids",
    "steam_input_exception_appid",
    "tique_da_escada",
    "valor_disable_hidraw",
    "valor_ignore_devices",
    "vigiar_a_mesa",
    "wrapper_game_running",
    "wrapper_used_state",
]
