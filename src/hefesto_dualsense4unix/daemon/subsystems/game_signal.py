from __future__ import annotations

import contextlib
import time
from collections.abc import Callable, Iterator
from contextvars import ContextVar
from typing import Any, Literal

from hefesto_dualsense4unix.core.physical_report_reader import avisar_que_o_jogo_mudou
from hefesto_dualsense4unix.daemon.launch_env import (
    steam_appid_from_wm_class,
    wrapper_game_running,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

Authority = Literal["game", "daemon", "unknown"]

HYSTERESIS_SEC: float = 30.0


def classify(
    *,
    window_healthy: bool,
    window_class_current: str | None,
    window_seen_age: float | None,
    profile_rule_match: bool,
    marker: tuple[int, int] | None,
    marker_pid_alive: bool,
    exit_marker: int | None,
    session_open: bool,
    now: float,
    marker_pid: int | None = None,
    exit_pid: int | None = None,
    appid_de_jogo_vivo: int | None = None,
    processo_no_pad: str | None = None,
) -> Authority:
    ev_janela = (
        window_class_current is not None
        and steam_appid_from_wm_class(window_class_current) is not None
    ) or (window_seen_age is not None and window_seen_age <= HYSTERESIS_SEC)
    ev_perfil = bool(profile_rule_match)
    ev_marker = wrapper_game_running(
        marker=marker,
        exit_marker=exit_marker,
        pid_alive=marker_pid_alive,
        marker_pid=marker_pid,
        exit_pid=exit_pid,
        now=now,
    )
    ev_processo = appid_de_jogo_vivo is not None and appid_de_jogo_vivo > 0
    ev_pad = bool(processo_no_pad)
    if ev_janela or ev_perfil or ev_marker or ev_processo or ev_pad:
        return "game"
    if window_healthy:
        return "daemon"
    return "unknown"


def outro_jogo_vivo(inputs: dict[str, Any], appid_do_lancamento: int) -> bool:
    vivo = inputs.get("appid_de_jogo_vivo")
    if isinstance(vivo, int) and vivo > 0 and vivo != appid_do_lancamento:
        return True
    if inputs.get("processo_no_pad") and not (isinstance(vivo, int) and vivo > 0):
        return True
    marker = inputs.get("marker")
    if (
        marker is not None
        and int(marker[0]) != appid_do_lancamento
        and wrapper_game_running(
            marker=marker,
            exit_marker=inputs.get("exit_marker"),
            pid_alive=bool(inputs.get("marker_pid_alive")),
            marker_pid=inputs.get("marker_pid"),
            exit_pid=inputs.get("exit_pid"),
            now=float(inputs.get("now") or time.time()),
        )
    ):
        return True
    classe = inputs.get("window_class_current")
    da_janela = steam_appid_from_wm_class(classe) if classe is not None else None
    if da_janela is not None:
        return da_janela != appid_do_lancamento
    return bool(inputs.get("profile_rule_match"))


DECISAO_ARME_DO_PROPRIO_JOGO = "D-2310-O-ARME-NAO-ENCERRA-A-AUTORIDADE-DO-PROPRIO-JOGO"

_ARME_DO_PROPRIO_JOGO: ContextVar[tuple[int, object] | None] = ContextVar(
    "hefesto_arme_do_proprio_jogo", default=None
)
_ARMES_EM_CURSO: set[object] = set()


@contextlib.contextmanager
def o_arme_do_proprio_jogo(appid: int | None) -> Iterator[None]:
    if appid is None:
        yield
        return
    marca = object()
    token = _ARME_DO_PROPRIO_JOGO.set((appid, marca))
    _ARMES_EM_CURSO.add(marca)
    try:
        yield
    finally:
        _ARMES_EM_CURSO.discard(marca)
        _ARME_DO_PROPRIO_JOGO.reset(token)


def appid_da_autoridade(daemon: Any) -> int | None:
    appid = getattr(getattr(daemon, "_game_signal", None), "appid", None)
    return appid if isinstance(appid, int) else None


def decisao_do_arme(daemon: Any) -> str | None:
    arme = _ARME_DO_PROPRIO_JOGO.get()
    if arme is None or arme[1] not in _ARMES_EM_CURSO:
        return None
    appid = arme[0]
    if getattr(daemon, "display_authority", "unknown") != "game":
        return None
    return DECISAO_ARME_DO_PROPRIO_JOGO if appid_da_autoridade(daemon) == appid else None


def _sem_derrubar_o_tique(nome: str, acao: Callable[[], None]) -> None:
    try:
        acao()
    except Exception as exc:
        logger.warning("game_signal_borda_falhou", passo=nome, err=str(exc))


class GameSignal:
    def __init__(
        self,
        *,
        time_fn: Callable[[], float] = time.monotonic,
        hysteresis_sec: float = HYSTERESIS_SEC,
    ) -> None:
        self._time_fn = time_fn
        self._hysteresis_sec = hysteresis_sec
        self._authority: Authority = "unknown"
        self._non_game_since: float | None = None
        self._appid: int | None = None

    @property
    def authority(self) -> Authority:
        return self._authority

    @property
    def appid(self) -> int | None:
        return self._appid if self._authority == "game" else None

    def evaluate(
        self,
        raw: Authority,
        *,
        session_open: bool,
        appid: int | None = None,
        processo_no_pad: str | None = None,
    ) -> Authority:
        if raw != "daemon":
            self._non_game_since = None
            if raw == "game" and processo_no_pad:
                self._transition(raw, evidencia="processo_no_pad", processo=processo_no_pad)
            else:
                self._transition(raw, evidencia=raw)
            if raw == "game" and appid is not None and appid > 0:
                self._appid = appid
            return self._authority
        if not session_open:
            self._non_game_since = None
            self._transition("daemon", evidencia="daemon_sem_sessao")
            return self._authority
        now = self._time_fn()
        if self._non_game_since is None:
            self._non_game_since = now
        if (now - self._non_game_since) >= self._hysteresis_sec:
            self._transition("daemon", evidencia="daemon_histerese_expirada")
        return self._authority

    def encerrar(self, evidencia: str) -> bool:
        if self._authority != "game":
            return False
        self._non_game_since = None
        self._transition("daemon", evidencia=evidencia)
        return True

    def na_borda(self, daemon: Any, anterior: str, novo: str) -> None:
        def cor() -> None:
            from hefesto_dualsense4unix.daemon.connection import armar_gatilho_da_cor_por_evento

            armar_gatilho_da_cor_por_evento(daemon, f"game_signal:{anterior}->{novo}")

        def saida(nome: str) -> None:
            def chama() -> None:
                acao = getattr(daemon.controller, nome, None)
                if callable(acao):
                    acao()

            _sem_derrubar_o_tique(nome, chama)

        _sem_derrubar_o_tique("cor", cor)
        if novo == "daemon":
            saida("end_game_sessions_on_exit")
            saida("defend_display")
        elif anterior in ("daemon", "unknown"):
            saida("replay_retained_game_outputs")

    def mark_degraded(self, motivo: str) -> Authority:
        self._non_game_since = None
        self._transition("unknown", evidencia=f"degradado:{motivo}")
        return self._authority

    def _transition(
        self, novo: Authority, *, evidencia: str, processo: str | None = None
    ) -> None:
        anterior = self._authority
        if novo == anterior:
            return
        self._authority = novo
        if novo != "game":
            self._appid = None
        avisar_que_o_jogo_mudou()
        if processo:
            logger.info(
                "game_signal_transition",
                de=anterior,
                para=novo,
                evidencia=evidencia,
                processo=processo,
            )
            return
        logger.info("game_signal_transition", de=anterior, para=novo, evidencia=evidencia)


__all__ = [
    "DECISAO_ARME_DO_PROPRIO_JOGO",
    "HYSTERESIS_SEC",
    "Authority",
    "GameSignal",
    "appid_da_autoridade",
    "classify",
    "decisao_do_arme",
    "o_arme_do_proprio_jogo",
    "outro_jogo_vivo",
]
