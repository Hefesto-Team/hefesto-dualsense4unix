"""Auto-switch de perfil conforme janela X11 ativa."""
from __future__ import annotations

import asyncio
import contextlib
import math
import os
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles.jogo_desinstalado import VigiaDoPadrao
from hefesto_dualsense4unix.profiles.manager import (
    MOTIVO_JOGO_SEM_PERFIL_PROPRIO,
    MOTIVO_SEM_CANDIDATO,
    ProfileManager,
    _estado_da_secao,
    e_o_freestyle,
    o_freestyle_manda,
    perfil_do_appid,
    soltar_a_trava_da_mao,
)
from hefesto_dualsense4unix.profiles.schema import (
    Profile,
    e_endereco_de_jogo,
    perfil_declara_modo_de_jogo,
    perfil_e_de_jogo,
    perfil_e_regra_de_jogo,
)
from hefesto_dualsense4unix.profiles.steam_app import (
    e_janela_de_lancador,
    steam_appid_from_wm_class,
)
from hefesto_dualsense4unix.utils import identidade
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

DEFAULT_POLL_INTERVAL_SEC = 2.0
"""A sondagem do backend de janela que não avisa a troca (wlrctl, KWin, null, X sem conexão)."""

REDE_SEM_EVENTO_SEC = 30.0
"""Com o backend que avisa, a volta sem evento nenhum: a rede do evento perdido de janela ou de
pasta."""

DEFAULT_DEBOUNCE_SEC = 0.5

DEFAULT_DEBOUNCE_SAIDA_SEC = 12.0

OWN_GUI_WM_CLASSES: frozenset[str] = frozenset(
    {
        "main.py",
    }
    | {
        nome.casefold()
        for nome in (
            identidade.HEFESTO.wm_instance,
            identidade.HEFESTO.wm_class,
            identidade.HEFESTO.entrypoint_gui,
        )
    }
)


WindowReader = Callable[[], dict[str, Any]]

DESPERTAR_DE_CADA_ENTRADA: dict[str, str] = {
    "perfis": "a pasta dos perfis, pelo dono do evento",
    "janela": "o descritor do backend da janela (o X e o compositor)",
    "na_exclusao": "a pasta da configuração, pelo dono do evento",
    "escolha": "a pasta da configuração (a sessão), pelo dono do evento",
    "freestyle_diz_o_modo": "a pasta dos perfis e o aviso do serviço",
    "o_desinstalado_sai": "a biblioteca que muda (jogo_desinstalado.ao_mexer_na_biblioteca)",
    "active_profile": "o aviso do serviço (o caderno do tique)",
    "freestyle_ligado": "o aviso do serviço",
    "manual_profile_lock_active": "o aviso do serviço",
    "native_mode_active": "o aviso do serviço",
    "native_mode_origin": "o aviso do serviço",
    "window_detect_last_class": "o próprio leitor da janela, que grava na leitura",
    "window_detect_current_class": "o próprio leitor da janela, que grava na leitura",
    "jogo_em_cena": "o aviso do serviço (o jogo em cena e a autoridade)",
    "jogo_vivo": "a pasta do lançamento, pelo dono do evento, e o aviso do serviço",
}
"""Cada entrada do `_tick` e quem acorda o fio da troca automática na mudança."""


def _pastas_das_entradas() -> list[str]:
    """As pastas de onde o `_tick` lê: os perfis, a configuração (a sessão, a escolha, a lista de
    exclusão) e o lançamento (o jogo do wrapper)."""
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.utils import xdg_paths

    pastas: list[str] = []
    perfis: Callable[..., Path] = getattr(loader, "profiles_dir")  # noqa: B009
    for ler in (perfis, xdg_paths.config_dir, xdg_paths.launch_env_dir):
        try:
            pastas.append(str(ler(ensure=True)))
        except OSError as exc:
            logger.debug("autoswitch_pasta_sem_olhar", err=str(exc))
    return pastas


def _ligar_os_fds(
    laco: asyncio.AbstractEventLoop, fds: Any, avisar: Callable[[], None]
) -> list[int]:
    """Pendura cada descritor no laço enquanto se dorme; o que não se pendura fica de fora."""
    ligados: list[int] = []
    for fd in fds:
        try:
            laco.add_reader(fd, avisar)
        except (OSError, ValueError, NotImplementedError) as exc:
            logger.debug("autoswitch_fd_nao_pendurou", fd=fd, err=str(exc))
            continue
        ligados.append(fd)
    return ligados


def _cmdline_confirma_appid(
    pid: int, appid: int, proc_dir: Path | None = None
) -> bool:
    """A linha de comando de `pid` anuncia `AppId=<appid>`? (FOCO-ERRANTE-01)"""
    base = proc_dir if proc_dir is not None else Path("/proc")
    try:
        bruto = (base / str(pid) / "cmdline").read_bytes()
    except OSError:
        return False
    except Exception:
        logger.debug("cmdline_do_jogo_ilegivel", exc_info=True)
        return False
    texto = bruto.decode("utf-8", "replace").replace("\0", " ")
    return (
        re.search(
            rf"(?<![0-9A-Za-z_])appid={appid}(?![0-9])", texto, re.IGNORECASE
        )
        is not None
    )


def jogo_do_wrapper_vivo(
    *,
    base_dir: Path | None = None,
    proc_dir: Path | None = None,
    now: float | None = None,
) -> int | None:
    """Appid do jogo do wrapper que ainda está RODANDO agora, ou None."""
    from hefesto_dualsense4unix.daemon.launch_env import (
        pid_is_alive,
        read_last_exit_marker,
        read_last_exit_pid,
        read_last_run_marker,
        read_last_run_pid,
        wrapper_game_running,
    )

    marker = read_last_run_marker(base_dir)
    if marker is None:
        return None
    marker_pid = read_last_run_pid(base_dir)
    if marker_pid is None:
        return None
    vivo = wrapper_game_running(
        marker=marker,
        exit_marker=read_last_exit_marker(base_dir),
        pid_alive=pid_is_alive(marker_pid),
        marker_pid=marker_pid,
        exit_pid=read_last_exit_pid(base_dir),
        now=now,
        window_sec=math.inf,
    )
    if not vivo:
        return None
    appid = marker[0]
    if not _cmdline_confirma_appid(marker_pid, appid, proc_dir):
        return None
    return appid


def _appids_de_jogo_do_perfil(profile: object) -> frozenset[int]:
    """Os appids de que este perfil é a regra PRÓPRIA (FOCO-ERRANTE-01)."""
    match = getattr(profile, "match", None)
    classes = getattr(match, "window_class", None)
    if not isinstance(classes, (list, tuple, set, frozenset)):
        return frozenset()
    achados = set()
    for classe in classes:
        appid = steam_appid_from_wm_class(classe if isinstance(classe, str) else None)
        if appid is not None:
            achados.add(appid)
    return frozenset(achados)


@dataclass(frozen=True)
class _ODesinstaladoSai:
    """O perfil ativo de jogo fora do disco e o que o sistema devolve no lugar dele."""

    perfil: str
    o_que_volta: str | None


@dataclass(frozen=True)
class _OQueOTiqueLeu:
    """O que o `_tick` pergunta ao disco, lido antes dele, no executor do `run()`."""

    perfis: list[Profile]
    janela: str
    na_exclusao: bool
    escolha: Profile | None
    freestyle_diz_o_modo: bool
    o_desinstalado_sai: _ODesinstaladoSai | None = None


@dataclass
class AutoSwitcher:
    manager: ProfileManager
    window_reader: WindowReader
    poll_interval_sec: float = DEFAULT_POLL_INTERVAL_SEC
    debounce_sec: float = DEFAULT_DEBOUNCE_SEC
    debounce_saida_sec: float = DEFAULT_DEBOUNCE_SAIDA_SEC
    store: StateStore | None = None
    modo_jogo_padrao_applier: Callable[..., object] | None = None
    modo_jogo_padrao_reverter: Callable[..., object] | None = None
    jogo_vivo_reader: Callable[[], int | None] | None = None
    jogo_em_cena_reader: Callable[[], int | None] | None = None
    exclusao_applier: Callable[..., object] | None = None
    exclusao_reverter: Callable[..., object] | None = None
    exclusao_reader: Callable[[str], bool] | None = None
    despertar: Any = None
    rede_sec: float = REDE_SEM_EVENTO_SEC

    _last_candidate: str | None = None
    _candidate_since: float = 0.0
    _current_profile: str | None = None
    _stop_event: asyncio.Event | None = None
    _task: asyncio.Task[Any] | None = None
    _suppress_log_key: tuple[str, str] | None = None
    _info_gap_active: bool = False
    _current_especifico: bool = False
    _freestyle_log_key: str | None = None
    _fica_log_key: str | None = None
    _lancador_log_key: str | None = None
    _perfil_do_ultimo_jogo: str | None = None
    _ultimo_jogo_lido: bool = False
    _ultimo_jogo_perfil: Profile | None = None
    _estado_modo_jogo_padrao: str = ""
    _exclusao_em_foco: str | None = None
    _recusa_log_key: tuple[str, str] | None = None
    _appids_do_perfil_nome: str | None = None
    _appids_do_perfil_valor: frozenset[int] = frozenset()
    _foco_do_negativo: tuple[object, str] | None = None
    _escolha_nome: str | None = None
    _escolha_perfil: Profile | None = None
    _trava_vista: bool = False
    _jogo_da_trava: str | None = None
    _appids_da_trava: frozenset[int] = frozenset()
    _antes_da_mao: str | None = None
    _ativo_da_trava: str | None = None
    _jogo_da_trava_visto_vivo: bool = False
    _ultima_janela: str = ""
    _entrou_pelo_jogo: str | None = None
    _lido: _OQueOTiqueLeu | None = None
    _vigia_do_padrao: VigiaDoPadrao = field(default_factory=VigiaDoPadrao, repr=False)
    _laco: asyncio.AbstractEventLoop | None = None
    _acordou: asyncio.Event | None = None
    _prazo_do_debounce: float | None = None
    _ouvidas: tuple[int, list[Callable[[], None]]] | None = None

    def disabled(self) -> bool:
        return os.environ.get("HEFESTO_DUALSENSE4UNIX_NO_WINDOW_DETECT") == "1"

    async def run(self) -> None:
        if self.disabled():
            logger.info("autoswitch_disabled_via_env")
            return

        self._stop_event = asyncio.Event()
        self._acordou = asyncio.Event()
        loop = asyncio.get_running_loop()
        self._laco = loop
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hefesto-autoswitch")
        soltar = self._ouvir_a_biblioteca()
        try:
            while not self._stop_event.is_set():
                self._acordou.clear()
                try:
                    info = await loop.run_in_executor(executor, self._ler_fora_do_laco)
                except Exception as exc:
                    logger.warning("autoswitch_window_read_failed", err=str(exc))
                    info = {}

                try:
                    self._tick(info, loop.time())
                except Exception as exc:
                    logger.warning(
                        "autoswitch_tick_falhou", err=str(exc), tipo=type(exc).__name__
                    )

                await self._esperar(loop, executor)
        finally:
            for passo in [*soltar, *(self._ouvidas[1] if self._ouvidas else ())]:
                passo()
            self._ouvidas = None
            self._laco = None
            executor.shutdown(wait=False, cancel_futures=True)

    def acordar(self) -> None:
        """Uma entrada do `_tick` mudou: a volta seguinte sai já. De qualquer fio, sem demora."""
        laco, acordou = self._laco, self._acordou
        if laco is None or acordou is None or laco.is_closed():
            return
        with contextlib.suppress(RuntimeError):
            laco.call_soon_threadsafe(acordou.set)

    def _ouvir_a_biblioteca(self) -> list[Callable[[], None]]:
        """A biblioteca que muda acorda (o perfil de jogo desinstalado sai)."""
        from hefesto_dualsense4unix.profiles.jogo_desinstalado import ao_mexer_na_biblioteca

        return [ao_mexer_na_biblioteca(self.acordar)]

    def _ouvir_as_pastas(self) -> bool:
        """Liga as pastas das entradas do `_tick` ao `acordar` a cada dono novo (o serviço sobe a
        troca antes de a volta da conexão armá-lo); False = sem dono, e a espera é a da sondagem."""
        dono = _ode.dono_armado()
        if dono is not None and self._ouvidas is not None and self._ouvidas[0] == dono.epoca:
            return True
        for passo in self._ouvidas[1] if self._ouvidas else ():
            passo()
        self._ouvidas = None
        if dono is None:
            return False
        soltar = [dono.ouvir_a_pasta(pasta, self.acordar)
                  for pasta in _pastas_das_entradas() if dono.olhar_a_pasta(pasta)]
        self._ouvidas = (dono.epoca, soltar)
        return True

    def _drenar_e_os_fds(self) -> tuple[bool, list[int] | None]:
        """Roda no executor: consome os avisos da janela e diz os descritores de agora."""
        from hefesto_dualsense4unix.integrations.window_detect import drenar_o, fds_de

        if self.despertar is None:
            return False, None
        return drenar_o(self.despertar), fds_de(self.despertar)

    def _proximo_prazo(self) -> float | None:
        """O próximo instante (relógio monotônico) em que o `_tick` decide sem evento novo."""
        from hefesto_dualsense4unix.profiles.loader import prazo_da_semeadura

        prazos = [p for p in (self._prazo_do_debounce, self._vigia_do_padrao.prazo(),
                              prazo_da_semeadura()) if p is not None]
        return min(prazos) if prazos else None

    async def _esperar(
        self, loop: asyncio.AbstractEventLoop, executor: ThreadPoolExecutor
    ) -> None:
        """Dorme até uma entrada do `_tick` mudar, o próximo prazo dele ou a rede.

        O backend que avisa a troca de janela entra pelo descritor; o aviso que não muda a janela
        nem o título volta a dormir. O backend que não avisa se sonda a `poll_interval_sec`.
        """
        assert self._stop_event is not None and self._acordou is not None
        legivel = asyncio.Event()
        while not (self._stop_event.is_set() or self._acordou.is_set()):
            try:
                mudou, fds = await loop.run_in_executor(executor, self._drenar_e_os_fds)
            except Exception as exc:
                logger.debug("autoswitch_despertar_falhou", err=str(exc))
                mudou, fds = False, None
            if mudou:
                return
            espera = self.poll_interval_sec if fds is None else self.rede_sec
            if not self._ouvir_as_pastas():
                espera = min(espera, self.poll_interval_sec)
            prazo = self._proximo_prazo()
            if prazo is not None:
                espera = min(espera, max(0.0, prazo - loop.time()))
            legivel.clear()
            ligados = _ligar_os_fds(loop, fds or (), legivel.set)
            if fds and not ligados:
                espera = min(espera, self.poll_interval_sec)
            esperas = [asyncio.ensure_future(e.wait())
                       for e in (self._stop_event, self._acordou, legivel)]
            try:
                await asyncio.wait(esperas, timeout=espera, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for tarefa in esperas:
                    tarefa.cancel()
                for fd in ligados:
                    loop.remove_reader(fd)
            if not legivel.is_set():
                return

    def _ler_fora_do_laco(self) -> dict[str, Any]:
        """O passo do tique que bloqueia: a janela e tudo o que o `_tick` pergunta ao disco.

        Roda no executor do `run()`. A leitura dos perfis daqui é a que semeia os jogos quando é a
        vez (no serviço, a leitura feita no laço não semeia) e a que decodifica o arquivo mudado;
        o `_tick` que vem depois, no laço, só lê memória.
        """
        from hefesto_dualsense4unix.profiles.loader import perfis_para_consulta

        perfis = perfis_para_consulta()
        info = self.window_reader()
        janela = str(info.get("wm_class") or "").strip()
        sai = self._o_desinstalado_que_sai(perfis, janela)
        self._lido = _OQueOTiqueLeu(
            perfis, janela, self._na_lista_de_exclusao(janela), self._perfil_da_escolha(),
            self.freestyle_ligado() and self._o_freestyle_diz_o_modo(), sai)
        return info

    def _o_desinstalado_que_sai(
        self, perfis: list[Profile], janela: str
    ) -> _ODesinstaladoSai | None:
        """O perfil ativo de jogo fora do disco sai das memórias do boot (leitura do disco).

        O que volta é o que o restore devolveria: o último jogo e, sem ele, a escolha do usuário.
        """
        store = self._store_de_estado()
        ativo = getattr(store, "active_profile", None)
        if not isinstance(ativo, str) or not ativo or e_o_freestyle(ativo):
            return None
        try:
            em_cena = janela
            for chave in ("window_detect_last_class", "window_detect_current_class"):
                classe = str(getattr(store, chave, "") or "").strip()
                if classe and classe != "unknown" and classe.casefold() not in OWN_GUI_WM_CLASSES:
                    em_cena = em_cena or classe
            if not self._vigia_do_padrao.decidir(ativo, perfis, em_cena):
                return None
            from hefesto_dualsense4unix.utils.session import (
                a_escolha_do_usuario,
                esquecer_a_escolha,
                esquecer_o_ultimo_jogo,
                o_ultimo_jogo,
            )

            esquecer_o_ultimo_jogo(ativo)
            esquecer_a_escolha(ativo)
            volta = o_ultimo_jogo() or a_escolha_do_usuario(freestyle_ligado=False)
        except Exception as exc:
            self._vigia_do_padrao.falhou()
            logger.warning("autoswitch_desinstalado_nao_decidiu", err=str(exc))
            return None
        return _ODesinstaladoSai(ativo, volta)

    def _o_desinstalado_sai(self, sai: _ODesinstaladoSai) -> None:
        """O sistema devolve o que o restore devolveria; sem nada, nenhum perfil fica ativo.

        A origem é a do restore: não liga o Modo Freestyle, não arma a trava da mão e não grava
        a escolha, e o próximo jogo que abrir troca o perfil.
        """
        store = self._store_de_estado()
        if store is not None and getattr(store, "native_mode_active", False):
            self._vigia_do_padrao.falhou()
            return
        try:
            if sai.o_que_volta:
                self.manager.activate(sai.o_que_volta, origin="system")
            else:
                self.manager.soltar_o_perfil()
        except Exception as exc:
            self._vigia_do_padrao.falhou()
            logger.warning("autoswitch_desinstalado_nao_saiu", perfil=sai.perfil, err=str(exc))
            return
        self._ultimo_jogo_lido = False
        self._current_profile = sai.o_que_volta
        self._entrou_pelo_jogo = None
        logger.info("autoswitch_desinstalado_saiu", perfil=sai.perfil,
                    volta=sai.o_que_volta or "")

    def freestyle_ligado(self) -> bool:
        """True quando o Modo Freestyle está ligado: o tique não casa a janela."""
        return o_freestyle_manda(self._store_de_estado())

    def _store_de_estado(self) -> Any | None:
        """O store onde mora o perfil REALMENTE ativo (nunca `None` em produção)."""
        if self.store is not None:
            return self.store
        return getattr(self.manager, "store", None)

    def _perfil_corrente(self) -> str | None:
        """O perfil ativo de verdade (`store.active_profile`); a crença do autoswitch se acerta
        por ele, e a crença divergente vira específica. O porquê: `o-porque-dos-modulos.md`."""
        store = self._store_de_estado()
        if store is None:
            return self._current_profile
        ativo = getattr(store, "active_profile", None)
        if not isinstance(ativo, str) or not ativo:
            return self._current_profile
        if ativo != self._current_profile:
            anterior = self._current_profile
            self._antes_da_mao = anterior
            self._current_profile = ativo
            self._current_especifico = True
            if ativo != self._entrou_pelo_jogo:
                self._entrou_pelo_jogo = None
            self._ultimo_jogo_lido = False
            logger.info(
                "autoswitch_crenca_sincronizada",
                de=anterior or "",
                para=ativo,
            )
        return self._current_profile

    def _outra_janela_invalida_o_negativo(self, info: dict[str, Any]) -> None:
        """Outra janela em foco joga fora o «não há jogo» da varredura de `/proc`."""
        if not _ode.armado():
            return
        wm_class = str(info.get("wm_class") or "")
        pid = info.get("pid") or None
        if not pid and wm_class in ("", "unknown"):
            return
        chave = (pid, wm_class)
        if chave == self._foco_do_negativo:
            return
        self._foco_do_negativo = chave
        from hefesto_dualsense4unix.integrations.steam_launch_options import (
            invalidar_varredura_de_proc,
        )

        invalidar_varredura_de_proc()

    def _tick(self, info: dict[str, Any], now: float) -> None:
        """Um ciclo de decisão do autoswitch (leitura já feita pelo caller)."""
        from hefesto_dualsense4unix.profiles.loader import com_os_perfis_lidos

        self._prazo_do_debounce = None
        try:
            if self._lido is not None and self._lido.o_desinstalado_sai is not None:
                self._o_desinstalado_sai(self._lido.o_desinstalado_sai)
            with com_os_perfis_lidos(None if self._lido is None else self._lido.perfis):
                self._decidir(info, now)
        finally:
            self._lido = None

    def _decidir(self, info: dict[str, Any], now: float) -> None:
        self._perfil_corrente()
        self._acompanhar_a_trava_da_mao()
        self._outra_janela_invalida_o_negativo(info)
        eh_propria = self._janela_propria(info)
        sem_informacao = self._tick_sem_informacao(info)
        do_jogo: Profile | None = None
        saindo_do_jogo = False
        if sem_informacao and not eh_propria:
            do_jogo = self._perfil_do_jogo_em_cena()
            saindo_do_jogo = (
                do_jogo is None
                and self._current_profile is not None
                and self._current_profile == self._entrou_pelo_jogo
            )
        if eh_propria or (sem_informacao and do_jogo is None and not saindo_do_jogo):
            if not self._info_gap_active:
                self._info_gap_active = True
                logger.info(
                    "autoswitch_janela_propria_ignorada"
                    if eh_propria
                    else "autoswitch_window_info_unavailable",
                    wm_class=str(info.get("wm_class", "")),
                    current=self._current_profile or "",
                )
            if not self._suppression_active():
                self._suppress_log_key = None
            return

        resumed = self._info_gap_active
        self._info_gap_active = False
        self._ultima_janela = str(info.get("wm_class") or "")

        if self._na_exclusao(info):
            self._last_candidate = None
            if not self._suppression_active():
                self._suppress_log_key = None
            return

        if self.freestyle_ligado():
            self._log_freestyle_uma_vez(info)
            self._modo_jogo_padrao_sob_o_freestyle(info)
            self._last_candidate = None
            if not self._suppression_active():
                self._suppress_log_key = None
            return
        self._freestyle_log_key = None

        veio_do_jogo = False
        if sem_informacao:
            profile, motivo = do_jogo, MOTIVO_SEM_CANDIDATO
            veio_do_jogo = do_jogo is not None
        else:
            profile, motivo = self._selecionar_com_motivo(info)
            if motivo != MOTIVO_JOGO_SEM_PERFIL_PROPRIO and not (
                perfil_e_regra_de_jogo(profile, info)
                or perfil_declara_modo_de_jogo(profile)
            ):
                do_jogo = self._perfil_do_jogo_em_cena()
                if do_jogo is not None:
                    profile, motivo, veio_do_jogo = do_jogo, MOTIVO_SEM_CANDIDATO, True
        veio_do_ultimo_jogo = veio_da_escolha = False
        if profile is None and motivo == MOTIVO_SEM_CANDIDATO:
            profile = self._o_ultimo_jogo_que_vale()
            veio_do_ultimo_jogo = profile is not None
            if profile is not None and profile.name == self._current_profile:
                self._fica_no_ultimo_jogo(info, profile.name)
                return
        if not sem_informacao and not veio_do_jogo and self._o_lancador_nao_ativa(info):
            return
        self._fica_log_key = None
        self._lancador_log_key = None
        if profile is None and motivo == MOTIVO_SEM_CANDIDATO:
            profile = self._perfil_da_escolha() if self._lido is None else self._lido.escolha
            veio_da_escolha = profile is not None
        candidate = profile.name if profile else None

        if candidate is not None and candidate == self._current_profile:
            self._current_especifico = not bool(getattr(profile, "e_catch_all", True))
            if not veio_da_escolha and (veio_do_jogo or perfil_e_de_jogo(profile)):
                self._o_ultimo_jogo_passa_a(candidate)

        self._sincronizar_modo_jogo_padrao(motivo, info)

        if self._recusa_a_troca_com_o_jogo_vivo(
            candidate, profile, info, veio_da_escolha=veio_da_escolha
        ):
            self._last_candidate = None
            if not self._suppression_active():
                self._suppress_log_key = None
            return
        self._recusa_log_key = None

        if candidate != self._last_candidate or resumed:
            self._last_candidate = candidate
            self._candidate_since = now

        limite = self.debounce_sec
        if self._saida_para_a_escolha(profile, veio_da_escolha):
            limite = max(self.debounce_sec, self.debounce_saida_sec)
        stable = now - self._candidate_since >= limite
        if not stable and candidate and candidate != self._current_profile:
            self._prazo_do_debounce = self._candidate_since + limite
        if not self._suppression_active():
            self._suppress_log_key = None
        if stable and candidate and candidate != self._current_profile:
            self._activate(
                candidate,
                info,
                profile,
                veio_da_escolha=veio_da_escolha,
                veio_do_jogo=veio_do_jogo,
                veio_do_ultimo_jogo=veio_do_ultimo_jogo,
            )

    def _o_ultimo_jogo_que_vale(self) -> Profile | None:
        """O perfil do último jogo, que vale antes da escolha quando a janela não tem perfil.

        O dono da queda do «sem candidato» (D-1410-O-PERFIL-FICA-NO-ULTIMO-JOGO):
        só sem último jogo a escolha entra, também com a crença ``None``. A memória
        espelha o disco (`utils.session.o_ultimo_jogo`), relido no primeiro tique
        e quando outro troca o perfil; o disco vale com a crença vazia ou quando
        aponta o perfil que vale. Nunca levanta. O porquê está em
        `docs/research/o-porque-dos-modulos.md` («o boot e o último jogo»).
        """
        if not self._ultimo_jogo_lido:
            self._ultimo_jogo_lido = True
            from hefesto_dualsense4unix.utils.session import o_ultimo_jogo

            do_disco = o_ultimo_jogo()
            corrente = self._current_profile
            self._perfil_do_ultimo_jogo = (
                do_disco if corrente is None or corrente == do_disco else None
            )
        nome = self._perfil_do_ultimo_jogo
        if nome is None:
            self._ultimo_jogo_perfil = None
            return None
        if self._ultimo_jogo_perfil is not None and self._ultimo_jogo_perfil.name == nome:
            return self._ultimo_jogo_perfil
        getter = getattr(self.manager, "get", None)
        perfil: object = None
        if callable(getter):
            try:
                perfil = getter(nome)
            except Exception as exc:
                logger.debug("ultimo_jogo_ilegivel", name=nome, err=str(exc))
        if not isinstance(perfil, Profile) or e_o_freestyle(perfil.name):
            self._perfil_do_ultimo_jogo = None
            self._ultimo_jogo_perfil = None
            return None
        self._ultimo_jogo_perfil = perfil
        return perfil

    def _fica_no_ultimo_jogo(self, info: dict[str, Any], corrente: str) -> None:
        """O perfil do último jogo, que é o que vale, FICA com a janela sem perfil próprio.

        OS-QUATRO-EM-HARMONIA-01, item 4 (14/10/2026): o perfil fica no último
        jogo até o usuário mudar ou outro jogo iniciar. Quem o tira é o usuário (a crença
        sincroniza pelo store), outro jogo (a regra dele ou o jogo em cena) ou a
        janela com perfil próprio que não é de jogo nem de lançador.
        """
        self._last_candidate = None
        if not self._suppression_active():
            self._suppress_log_key = None
        chave = str(info.get("wm_class") or "")
        if self._fica_log_key != chave:
            self._fica_log_key = chave
            logger.info("autoswitch_fica_no_ultimo_jogo", wm_class=chave, current=corrente)

    def _o_ultimo_jogo_passa_a(self, nome: str | None) -> None:
        """O perfil do último jogo muda, e a memória do disco muda junto (só na troca).

        D-1410-O-PERFIL-FICA-NO-ULTIMO-JOGO: o reinício do serviço volta a ele
        (`utils.session.o_ultimo_jogo`); sem a gravação, o boot subia na escolha
        à mão. Perfil que não é de jogo, posto por regra de janela, tira a memória,
        também a que o boot restaurou sem a crença do autoswitch saber da restauração.
        """
        anterior = self._perfil_do_ultimo_jogo if self._ultimo_jogo_lido else None
        self._ultimo_jogo_lido = True
        if nome is not None and nome == anterior:
            return
        self._perfil_do_ultimo_jogo = nome
        from hefesto_dualsense4unix.utils.session import (
            esquecer_o_ultimo_jogo,
            lembrar_o_ultimo_jogo,
        )

        if nome is not None:
            lembrar_o_ultimo_jogo(nome)
        else:
            esquecer_o_ultimo_jogo()

    def _o_lancador_nao_ativa(self, info: dict[str, Any]) -> bool:
        """A janela em foco é de lançador? Então nada muda: nem perfil, nem modo.

        D-1410-O-PERFIL-FICA-NO-ULTIMO-JOGO (14/10/2026): a janela da Steam, do
        Heroic, do Lutris… não ativa perfil nenhum, nem o Navegação, nem a volta
        à escolha do usuário, e não solta o modo jogo padrão. Fica o que vale agora: o
        do último jogo, o que o usuário ativou à mão ou o do boot. O jogo em cena
        (``veio_do_jogo``) não passa por aqui: outro jogo que inicia leva o perfil.
        """
        wm_class = str(info.get("wm_class") or "")
        if not e_janela_de_lancador(wm_class):
            return False
        self._last_candidate = None
        if not self._suppression_active():
            self._suppress_log_key = None
        if self._lancador_log_key != wm_class:
            self._lancador_log_key = wm_class
            logger.info(
                "autoswitch_lancador_nao_ativa_perfil",
                wm_class=wm_class,
                current=self._current_profile or "",
            )
        return True

    def _perfil_do_jogo_em_cena(self) -> Profile | None:
        """O perfil PRÓPRIO do jogo que o serviço diz estar em cena, ou ``None``.

        É a contraparte da recusa: a prova que segura o perfil do jogo quando o foco sai dele
        também o faz entrar quando a janela não o aponta (leitura vazia, janela sem regra de jogo).
        Nunca levanta, e não toca o disco fora do cache de consulta.
        """
        leitor = self.jogo_em_cena_reader
        if leitor is None:
            return None
        try:
            appid = leitor()
        except Exception as exc:
            logger.debug("jogo_em_cena_indisponivel", err=str(exc))
            return None
        if not isinstance(appid, int) or isinstance(appid, bool) or appid <= 0:
            return None
        try:
            from hefesto_dualsense4unix.profiles.loader import perfis_para_consulta

            perfil = perfil_do_appid(appid, profiles=perfis_para_consulta())
        except Exception as exc:
            logger.debug("perfil_do_jogo_em_cena_ilegivel", appid=appid, err=str(exc))
            return None
        if perfil is None or e_o_freestyle(perfil.name):
            return None
        return perfil

    def _selecionar_com_motivo(
        self, info: dict[str, Any]
    ) -> tuple[Profile | None, str]:
        """Seleciona o perfil da janela e traz junto o MOTIVO (MODO-01/B3)."""
        seletor = getattr(self.manager, "select_for_window_ex", None)
        if callable(seletor):
            resultado = seletor(info)
            if isinstance(resultado, tuple) and len(resultado) == 2:
                perfil, motivo = resultado
                return perfil, str(motivo)
        perfil_legado = self.manager.select_for_window(info)
        return perfil_legado, MOTIVO_SEM_CANDIDATO

    def _na_exclusao(self, info: dict[str, Any]) -> bool:
        """A janela em foco está na lista de exclusão? Aplica ou solta (E3)."""
        wm_class = str(info.get("wm_class") or "").strip()
        lido = self._lido
        excluida = (
            lido.na_exclusao if lido is not None and lido.janela == wm_class
            else self._na_lista_de_exclusao(wm_class))
        if excluida:
            if self._exclusao_em_foco != wm_class:
                logger.info("autoswitch_janela_excluida", wm_class=wm_class)
            self._exclusao_em_foco = wm_class
            applier = self.exclusao_applier
            if applier is not None:
                try:
                    applier(chave=wm_class)
                except Exception as exc:
                    logger.warning("exclusao_falhou", err=str(exc))
            return True
        if self._exclusao_em_foco is not None:
            reverter = self.exclusao_reverter
            if reverter is not None:
                try:
                    reverter()
                except Exception as exc:
                    logger.warning("exclusao_revert_falhou", err=str(exc))
            self._exclusao_em_foco = None
        return False

    def _na_lista_de_exclusao(self, wm_class: str) -> bool:
        """A pergunta à lista de exclusão. Nunca levanta."""
        reader = self.exclusao_reader
        if not wm_class or reader is None:
            return False
        try:
            return bool(reader(wm_class))
        except Exception as exc:
            logger.warning("exclusao_leitura_falhou", err=str(exc))
            return False

    def _sincronizar_modo_jogo_padrao(
        self, motivo: str, info: dict[str, Any]
    ) -> None:
        """Liga/solta o MODO JOGO PADRÃO conforme o motivo da seleção (B3)."""
        wm_class = str(info.get("wm_class") or "")
        if motivo == MOTIVO_JOGO_SEM_PERFIL_PROPRIO:
            applier = self.modo_jogo_padrao_applier
            if applier is None:
                return
            try:
                self._estado_modo_jogo_padrao = _estado_da_secao(
                    applier(wm_class=wm_class)
                )
            except Exception as exc:
                self._estado_modo_jogo_padrao = "falhou"
                logger.warning("modo_jogo_padrao_falhou", err=str(exc))
            return
        reverter = self.modo_jogo_padrao_reverter
        if reverter is None:
            return
        try:
            self._estado_modo_jogo_padrao = _estado_da_secao(
                reverter(wm_class=wm_class)
            )
        except Exception as exc:
            self._estado_modo_jogo_padrao = "falhou"
            logger.warning("modo_jogo_padrao_revert_falhou", err=str(exc))

    def _modo_jogo_padrao_sob_o_freestyle(self, info: dict[str, Any]) -> None:
        """O modo jogo padrão com o Freestyle ligado: só quando ele não diz o modo."""
        lido = self._lido
        if self._o_freestyle_diz_o_modo() if lido is None else lido.freestyle_diz_o_modo:
            return
        motivo = (
            MOTIVO_JOGO_SEM_PERFIL_PROPRIO
            if e_endereco_de_jogo(info.get("wm_class"))
            else MOTIVO_SEM_CANDIDATO
        )
        self._sincronizar_modo_jogo_padrao(motivo, info)

    @staticmethod
    def _o_freestyle_diz_o_modo() -> bool:
        """O Freestyle do disco tem a seção `mode`? Sem o arquivo, não diz."""
        from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO, perfil_em_disco

        freestyle = perfil_em_disco(NOME_DO_PADRAO)
        return freestyle is not None and freestyle.mode is not None

    def _saida_para_a_escolha(
        self, profile: Profile | None, veio_da_escolha: bool
    ) -> bool:
        """True quando a troca é SAÍDA de um perfil específico rumo à escolha do usuário."""
        if profile is None or not veio_da_escolha or not self._current_especifico:
            return False
        return self._current_profile is not None and profile.name != self._current_profile

    def _perfil_da_escolha(self) -> Profile | None:
        """O perfil da escolha do usuário, pelo dono (`a_escolha_do_usuario`). Nunca levanta."""
        from hefesto_dualsense4unix.utils.session import a_escolha_do_usuario

        nome = a_escolha_do_usuario(freestyle_ligado=self.freestyle_ligado())
        if not nome:
            self._escolha_nome = None
            self._escolha_perfil = None
            return None
        if nome == self._escolha_nome and self._escolha_perfil is not None:
            return self._escolha_perfil
        getter = getattr(self.manager, "get", None)
        if not callable(getter):
            return None
        try:
            perfil = getter(nome)
        except Exception as exc:
            logger.debug("escolha_ilegivel", name=nome, err=str(exc))
            return None
        if not isinstance(perfil, Profile):
            return None
        self._escolha_nome = nome
        self._escolha_perfil = perfil
        return perfil

    def _recusa_a_troca_com_o_jogo_vivo(
        self,
        candidate: str | None,
        profile: Profile | None,
        info: dict[str, Any],
        *,
        veio_da_escolha: bool = False,
    ) -> bool:
        """A troca de perfil tem de ser RECUSADA neste tique? (FOCO-ERRANTE-01)"""
        corrente = self._current_profile
        if candidate is None or corrente is None or candidate == corrente:
            return False
        if not veio_da_escolha and (
            perfil_e_regra_de_jogo(profile, info) or perfil_declara_modo_de_jogo(profile)
        ):
            return False
        appids = self._appids_do_perfil_corrente(corrente)
        if not appids:
            return False
        appid_vivo = self._appid_do_jogo_vivo()
        if appid_vivo is None or appid_vivo not in appids:
            return False
        self._log_recusa_uma_vez(candidate, corrente, appid_vivo, info)
        return True

    def _appid_do_jogo_vivo(self) -> int | None:
        """Appid do jogo do wrapper vivo agora, pelo leitor injetado ou o real."""
        leitor = self.jogo_vivo_reader
        try:
            return jogo_do_wrapper_vivo() if leitor is None else leitor()
        except Exception as exc:
            logger.debug("jogo_vivo_indisponivel", err=str(exc))
            return None

    def _appids_do_perfil_corrente(self, nome: str) -> frozenset[int]:
        """Appids de que o perfil CORRENTE é a regra própria, com cache por nome."""
        if self._appids_do_perfil_nome == nome:
            return self._appids_do_perfil_valor
        getter = getattr(self.manager, "get", None)
        appids: frozenset[int] = frozenset()
        if callable(getter):
            try:
                appids = _appids_de_jogo_do_perfil(getter(nome))
            except Exception as exc:
                logger.debug("perfil_corrente_ilegivel", name=nome, err=str(exc))
                appids = frozenset()
        self._appids_do_perfil_nome = nome
        self._appids_do_perfil_valor = appids
        return appids

    def _log_recusa_uma_vez(
        self, candidate: str, corrente: str, appid: int, info: dict[str, Any]
    ) -> None:
        """Loga a recusa 1x por episódio (candidato, perfil corrente)."""
        key = (candidate, corrente)
        if self._recusa_log_key == key:
            return
        self._recusa_log_key = key
        logger.info(
            "autoswitch_recusou_a_troca_com_o_jogo_vivo",
            candidato=candidate,
            perfil_corrente=corrente,
            appid=appid,
            wm_class=str(info.get("wm_class") or ""),
        )

    def _log_freestyle_uma_vez(self, info: dict[str, Any]) -> None:
        """Loga a parada pelo Freestyle 1x por janela em foco."""
        chave = str(info.get("wm_class") or "")
        if self._freestyle_log_key == chave:
            return
        self._freestyle_log_key = chave
        logger.info(
            "autoswitch_parado_pelo_freestyle",
            wm_class=chave,
            current=self._current_profile or "",
        )

    @staticmethod
    def _tick_sem_informacao(info: dict[str, Any]) -> bool:
        """True quando a leitura de janela não carrega NENHUMA evidência."""
        if not info:
            return True
        wm_class = str(info.get("wm_class") or "")
        if wm_class not in ("", "unknown"):
            return False
        wm_name = str(info.get("wm_name") or "")
        exe_basename = str(info.get("exe_basename") or "")
        return not wm_name and not exe_basename

    @staticmethod
    def _janela_propria(info: dict[str, Any]) -> bool:
        """True quando a janela em foco é a própria interface do hefesto."""
        wm_class = str(info.get("wm_class") or "").strip().casefold()
        return wm_class in OWN_GUI_WM_CLASSES

    def start(self) -> asyncio.Task[Any]:
        self._task = asyncio.create_task(self.run(), name="autoswitch")
        self._task.add_done_callback(self._registrar_o_fim_da_tarefa)
        return self._task

    @staticmethod
    def _registrar_o_fim_da_tarefa(tarefa: asyncio.Task[Any]) -> None:
        """Registra a morte da tarefa por exceção; o fim pedido (stop ou cancelamento) é calado."""
        if tarefa.cancelled():
            return
        erro = tarefa.exception()
        if erro is not None:
            logger.error(
                "autoswitch_task_morreu", err=str(erro), tipo=type(erro).__name__
            )

    def stop(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()

    def _acompanhar_a_trava_da_mao(self) -> None:
        """Guarda, a cada troca à mão, o jogo em cena; e solta a trava quando ele fecha."""
        store = self.store
        if store is None:
            return
        try:
            armada = bool(store.manual_profile_lock_active(time.monotonic()))
        except Exception:
            armada = False
        if not armada:
            self._esquecer_o_jogo_da_trava()
            return
        if not self._trava_vista or self._current_profile != self._ativo_da_trava:
            self._trava_vista = True
            self._ativo_da_trava = self._current_profile
            if self._jogo_da_trava is None:
                self._guardar_o_jogo_em_cena(self._antes_da_mao)
            return
        if not (self._appids_da_trava and self._jogo_da_trava_visto_vivo):
            return
        vivo = self._appid_do_jogo_vivo()
        if vivo is not None and vivo in self._appids_da_trava:
            return
        jogo = self._jogo_da_trava or ""
        self._esquecer_o_jogo_da_trava()
        soltar_a_trava_da_mao(store, "o_jogo_em_cena_fechou", jogo=jogo, candidato="")

    def _guardar_o_jogo_em_cena(self, jogo: str | None) -> None:
        """O perfil que a mão tirou é o de um jogo ABERTO? Só então ele é guardado."""
        appids = self._appids_do_perfil_corrente(jogo) if jogo else frozenset()
        if not appids:
            return
        vivo = self._appid_do_jogo_vivo()
        visto_vivo = vivo is not None and vivo in appids
        em_foco = self._ultima_janela in {f"steam_app_{a}" for a in appids}
        if not (visto_vivo or (vivo is None and em_foco)):
            return
        self._jogo_da_trava = jogo
        self._appids_da_trava = appids
        self._jogo_da_trava_visto_vivo = visto_vivo

    def _esquecer_o_jogo_da_trava(self) -> None:
        self._trava_vista = False
        self._ativo_da_trava = None
        self._jogo_da_trava = None
        self._appids_da_trava = frozenset()
        self._jogo_da_trava_visto_vivo = False

    def _a_trava_da_mao_segura(
        self,
        name: str,
        profile: Profile | None,
        info: dict[str, Any],
        veio_da_escolha: bool,
        veio_do_jogo: bool = False,
    ) -> bool:
        """A trava da troca à mão segura ESTA troca? Solta-a no evento, com a linha."""
        store = self.store
        if store is None or not store.manual_profile_lock_active(time.monotonic()):
            return False
        jogo = self._jogo_da_trava
        if self._appids_da_trava and name != jogo:
            vivo = self._appid_do_jogo_vivo()
            if vivo is None or vivo not in self._appids_da_trava:
                self._esquecer_o_jogo_da_trava()
                soltar_a_trava_da_mao(
                    store, "o_jogo_em_cena_fechou", jogo=jogo or "", candidato=name
                )
                return False
        e_outro_jogo = (
            not veio_da_escolha
            and not veio_do_jogo
            and profile is not None
            and name != jogo
            and (perfil_e_regra_de_jogo(profile, info) or perfil_declara_modo_de_jogo(profile))
        )
        if e_outro_jogo:
            soltar_a_trava_da_mao(
                store, "jogo_com_perfil_em_foco", candidato=name, jogo=jogo or "",
                wm_class=str(info.get("wm_class") or ""),
            )
            return False
        return True

    def _suppression_active(self) -> bool:
        """True se alguma fonte de supressão do autoswitch está ativa agora."""
        if self.store is None:
            return False
        return self.store.manual_profile_lock_active(time.monotonic())

    def _activate(
        self,
        name: str,
        info: dict[str, Any],
        profile: Profile | None = None,
        *,
        veio_da_escolha: bool = False,
        veio_do_jogo: bool = False,
        veio_do_ultimo_jogo: bool = False,
    ) -> None:
        self._perfil_corrente()
        if (
            self.store is not None
            and self.store.native_mode_active
            and getattr(self.store, "native_mode_origin", None) != "profile"
        ):
            return
        if self._a_trava_da_mao_segura(name, profile, info, veio_da_escolha, veio_do_jogo):
            self._log_suppressed_once(
                "autoswitch_suppressed_by_manual_profile_lock", name, info
            )
            return
        self._suppress_log_key = None
        from_profile = self._current_profile
        relatorio: dict[str, str] = {}
        try:
            self.manager.activate(name, origin="autoswitch", relatorio=relatorio)
        except Exception as exc:
            logger.warning("autoswitch_activate_failed", name=name, err=str(exc))
            return
        self._current_profile = name
        self._entrou_pelo_jogo = name if veio_do_jogo else None
        if not veio_da_escolha:
            self._o_ultimo_jogo_passa_a(
                name if veio_do_jogo or veio_do_ultimo_jogo or perfil_e_de_jogo(profile)
                else None
            )
        if profile is not None:
            self._appids_do_perfil_nome = name
            self._appids_do_perfil_valor = _appids_de_jogo_do_perfil(profile)
        else:
            self._appids_do_perfil_nome = None
        self._current_especifico = profile is not None and not bool(
            getattr(profile, "e_catch_all", True)
        )
        if self._estado_modo_jogo_padrao:
            relatorio["modo_jogo_padrao"] = self._estado_modo_jogo_padrao
        logger.info(
            "profile_autoswitch",
            from_=from_profile,
            to=name,
            pelo_jogo_em_cena=veio_do_jogo,
            wm_class=info.get("wm_class", ""),
            wm_name=info.get("wm_name", ""),
            adiado=sorted(
                secao
                for secao, estado in relatorio.items()
                if estado.startswith("adiado")
            ),
            secoes=sorted(
                f"{secao}={estado}" for secao, estado in relatorio.items()
            ),
        )

    def _log_suppressed_once(
        self, event: str, name: str, info: dict[str, Any]
    ) -> None:
        """Loga a supressão do autoswitch 1x por (motivo, candidato)."""
        key = (event, name)
        if self._suppress_log_key == key:
            return
        self._suppress_log_key = key
        logger.info(event, candidate=name, wm_class=info.get("wm_class", ""))


__all__ = [
    "DEFAULT_DEBOUNCE_SAIDA_SEC",
    "DEFAULT_DEBOUNCE_SEC",
    "DEFAULT_POLL_INTERVAL_SEC",
    "OWN_GUI_WM_CLASSES",
    "AutoSwitcher",
    "WindowReader",
    "jogo_do_wrapper_vivo",
]
