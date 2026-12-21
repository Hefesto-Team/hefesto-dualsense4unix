from __future__ import annotations

import asyncio
import os
import time
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable

    from hefesto_dualsense4unix.core.events import EventBus
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol
    from hefesto_dualsense4unix.daemon.state_store import StateStore

logger = get_logger(__name__)


_VARIAVEIS_DO_DISPLAY: tuple[str, ...] = ("WAYLAND_DISPLAY", "DISPLAY", "XAUTHORITY")


def _ensure_display_env() -> None:
    if all(os.environ.get(chave) for chave in _VARIAVEIS_DO_DISPLAY):
        return
    import shutil
    import subprocess

    systemctl = shutil.which("systemctl")
    if systemctl is None:
        return
    try:
        result = subprocess.run(
            [systemctl, "--user", "show-environment"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except Exception as exc:
        logger.debug("autoswitch_display_env_probe_failed", err=str(exc))
        return
    for line in result.stdout.splitlines():
        key, _, value = line.partition("=")
        if key in _VARIAVEIS_DO_DISPLAY and value and not os.environ.get(key):
            os.environ[key] = value
            logger.info("autoswitch_display_env_imported", var=key)


_TIQUES_DO_SINAL_DEPOIS_DO_ARME_SEC = 10.0


def _appid_valido(appid: object) -> int | None:
    return appid if isinstance(appid, int) and not isinstance(appid, bool) and appid > 0 else None


def _o_jogo_em_cena_do_servico(daemon: object) -> Callable[[], int | None]:
    from hefesto_dualsense4unix.daemon.launch_env import LAUNCH_ARM_WINDOW_SEC

    prazo = LAUNCH_ARM_WINDOW_SEC + _TIQUES_DO_SINAL_DEPOIS_DO_ARME_SEC

    def _ler() -> int | None:
        travado = getattr(daemon, "_pad_travado_pelo_lancamento", None)
        if isinstance(travado, tuple) and len(travado) == 2:
            lancado = _appid_valido(travado[0])
            epoch = travado[1]
            if (
                lancado is not None
                and isinstance(epoch, (int, float))
                and not isinstance(epoch, bool)
                and time.time() - epoch <= prazo
            ):
                return lancado
        return _appid_valido(getattr(daemon, "appid_em_cena", None))

    return _ler


class AnunciadorDoJogo:
    _NUNCA: object = object()

    def __init__(
        self,
        bus: EventBus,
        store: Any,
        daemon: Any,
        jogo_de: Callable[[str], int | str | None] | None = None,
    ) -> None:
        self._bus = bus
        self._store = store
        self._daemon = daemon
        self._jogo_de = jogo_de
        self._perfil: object = self._NUNCA
        self._arquivo: object = self._NUNCA
        self._estilo: str | None = None
        self._perfil_de_antes: str | None = None
        self._appid: int | None = None
        self._da_regra = _jogo_da_regra()

    def ver(self) -> None:
        for passo in (self._ver_o_jogo, self._ver_o_perfil):
            try:
                passo()
            except Exception as exc:
                logger.debug("anunciador_do_jogo_falhou", passo=passo.__name__, err=str(exc))

    def _ver_o_perfil(self) -> None:
        nome = _o_perfil_ativo(self._store)
        arquivo = (nome, _carimbo_do_perfil(nome))
        if arquivo != self._arquivo:
            self._estilo = _estilo_do_perfil(nome)
            self._arquivo = arquivo
        from hefesto_dualsense4unix.daemon.subsystems.identidade_do_jogo import nome_do_jogo

        em_cena, appid = self._ha_jogo(), _appid_valido(self._em_cena())
        jogo = nome_do_jogo(self._daemon, appid, None if appid else self._da_regra(nome))
        sem_appid = None if appid else jogo
        controles = self._controles(nome, em_cena, sem_appid)
        dito = (nome, self._estilo, jogo, controles, _memoria_ligada(jogo), em_cena)
        if dito == self._perfil:
            return
        if isinstance(self._perfil, tuple) and self._perfil[0] != nome:
            self._perfil_de_antes = self._perfil[0]
        self._perfil = dito
        self._bus.publish(
            EventTopic.PERFIL_TROCOU,
            {
                "perfil": dito[0],
                "perfil_de_antes": self._perfil_de_antes,
                "estilo": dito[1],
                "jogo": dito[2],
                "controles": [dict(c) for c in controles],
                "memoria": dito[4],
                "em_cena": dito[5],
                "t": time.monotonic(),
            },
        )

    def _em_cena(self) -> int | None:
        appid = getattr(self._daemon, "appid_em_cena", None)
        return appid if isinstance(appid, int) and not isinstance(appid, bool) else None

    def _ha_jogo(self) -> bool:
        from hefesto_dualsense4unix.daemon.lifecycle import ha_jogo_em_cena

        return ha_jogo_em_cena(self._daemon)

    def _controles(
        self, nome: str | None, em_cena: bool, sem_appid_chave: str | None = None
    ) -> tuple[tuple[tuple[str, Any], ...], ...]:
        from hefesto_dualsense4unix.daemon.subsystems.identidade_do_jogo import chave_do_appid
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import controles_do_daemon
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de

        itens = []
        jogo: str | None
        for controle in controles_do_daemon(self._daemon):
            proprio = None if self._jogo_de is None else self._jogo_de(controle.uniq)
            if isinstance(proprio, str) and proprio:
                jogo, no_jogo = proprio, True
            elif (chave := chave_do_appid(_appid_valido(proprio))) is not None:
                jogo, no_jogo = chave, True
            else:
                jogo = chave_do_appid(self._em_cena()) or sem_appid_chave
                no_jogo = em_cena
            itens.append((
                ("jogador", _jogador_de(self._daemon, controle.uniq)),
                ("perfil", nome),
                ("jogo", jogo),
                ("em_cena", no_jogo),
                ("estilo", self._estilo),
            ))
        return tuple(itens)

    def _ver_o_jogo(self) -> None:
        appid = self._em_cena()
        anterior, self._appid = self._appid, appid
        if anterior is None or appid == anterior:
            return
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import (
            esquecer_a_vibracao,
        )

        esquecer_a_vibracao(self._daemon)
        self._bus.publish(
            EventTopic.JOGO_FECHOU, {"appid": anterior, "t": time.monotonic()}
        )


def _jogo_da_regra() -> Any:
    from hefesto_dualsense4unix.daemon.subsystems.identidade_do_jogo import JogoDaRegra

    return JogoDaRegra(_carimbo_do_perfil)


def _o_perfil_ativo(store: Any) -> str | None:
    nome = getattr(store, "active_profile", None)
    return nome if isinstance(nome, str) and nome else None


def _carimbo_do_perfil(nome: str | None) -> int | None:
    if nome is None:
        return None
    from hefesto_dualsense4unix.profiles.slug import slugify
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    alvo = profiles_dir() / f"{slugify(nome)}.json"
    return alvo.stat().st_mtime_ns if alvo.exists() else None


def _perfil_que_so_se_le(nome: str) -> Any:
    from hefesto_dualsense4unix.profiles.loader import perfil_em_disco

    return perfil_em_disco(nome)


def _estilo_do_perfil(nome: str | None) -> str | None:
    if nome is None:
        return None
    from hefesto_dualsense4unix.profiles.loader import perfil_em_disco

    estilo = getattr(perfil_em_disco(nome), "estilo", None)
    return estilo if isinstance(estilo, str) and estilo else None


def _memoria_ligada(jogo: str | None) -> bool:
    if not jogo:
        return False
    from hefesto_dualsense4unix.integrations.leitor_do_estado import (
        ChavesDaMemoria,
        arquivo_das_chaves,
    )

    return ChavesDaMemoria(arquivo_das_chaves()).ligada(jogo)


RAIZ_PROC = "/proc"

TETO_DO_APPID = 0xFFFFFFFF


def _jogo_do_processo(pid: int) -> str | None:
    from hefesto_dualsense4unix.daemon.subsystems.identidade_do_jogo import CHAVES_DO_APPID
    from hefesto_dualsense4unix.integrations.leitor_do_estado import jogo_do_ambiente

    try:
        with open(os.path.join(RAIZ_PROC, str(pid), "environ"), "rb") as arquivo:
            cru = arquivo.read().decode("utf-8", "replace")
    except OSError:
        return None
    ambiente = dict(par.partition("=")[::2] for par in cru.split("\0") if "=" in par)
    for chave in CHAVES_DO_APPID:
        valor = ambiente.get(chave, "")
        if valor.isdigit() and 0 < int(valor) <= TETO_DO_APPID:
            return f"steam_app_{int(valor)}"
    return jogo_do_ambiente(ambiente) or None


def _o_jogo_de_cada_controle(daemon: Any) -> Callable[[str], str | None]:
    lidos: dict[int, str | None] = {}

    def _jogo_de(uniq: str) -> str | None:
        quem = getattr(daemon, "quem_segura_o_controle", None)
        segurador = quem(uniq) if callable(quem) else None
        pid = getattr(segurador, "pid", None)
        if not isinstance(pid, int) or pid <= 0:
            return None
        if pid not in lidos:
            if len(lidos) >= 16:
                lidos.clear()
            lidos[pid] = _jogo_do_processo(pid)
        return lidos[pid]

    return _jogo_de


def _anunciador_do(bus: object, store: Any, daemon: object) -> AnunciadorDoJogo | None:
    publicar = getattr(bus, "publish", None)
    if not callable(publicar):
        return None
    return AnunciadorDoJogo(bus, store, daemon, _o_jogo_de_cada_controle(daemon))  # type: ignore[arg-type]


def _anunciando(
    leitor: Callable[[], dict[str, Any]], anunciador: AnunciadorDoJogo | None
) -> Callable[[], dict[str, Any]]:
    if anunciador is None:
        return leitor

    def _le() -> dict[str, Any]:
        info = leitor()
        anunciador.ver()
        return info

    return _le


class _LeitorDaJanela:
    def __init__(self, ler: Callable[[], dict[str, Any]], reader: Any) -> None:
        self._ler = ler
        self._reader = reader

    def __call__(self) -> dict[str, Any]:
        return self._ler()

    def fds(self) -> list[int] | None:
        from hefesto_dualsense4unix.integrations.window_detect import fds_de

        precisa = getattr(self._reader, "precisa_de_resgate", None)
        if callable(precisa) and precisa():
            return None
        return fds_de(self._reader)

    def drenar(self) -> bool:
        from hefesto_dualsense4unix.integrations.window_detect import drenar_o

        return drenar_o(self._reader)


def _build_diag_window_reader(store: StateStore) -> _LeitorDaJanela:
    from hefesto_dualsense4unix.integrations.window_detect import build_window_reader

    reader = build_window_reader()

    def _backend_name() -> str | None:
        name = getattr(reader, "backend_name", None)
        return name if isinstance(name, str) else None

    def _saude_com_prova(backend: str | None) -> bool:
        if backend != "xlib":
            return False
        reader()
        conexao_provada = getattr(reader, "conexao_provada", None)
        return callable(conexao_provada) and conexao_provada() is True

    initial_backend = _backend_name()
    initial_healthy = _saude_com_prova(initial_backend)
    store.set_window_detect_backend(initial_backend, healthy=initial_healthy)
    logger.info(
        "window_detect_diag_seeded",
        backend=initial_backend,
        healthy=initial_healthy,
    )

    _recover_next = [0.0]

    def _read() -> dict[str, Any]:
        recover = getattr(reader, "maybe_recover", None)
        precisa = getattr(reader, "precisa_de_resgate", None)
        cego = precisa() if callable(precisa) else (_backend_name() == "null")
        if callable(recover) and cego:
            import time

            agora = time.monotonic()
            if agora >= _recover_next[0]:
                _recover_next[0] = agora + 15.0
                _ensure_display_env()
                if recover():
                    nome = _backend_name()
                    store.set_window_detect_backend(
                        nome, healthy=_saude_com_prova(nome)
                    )
                    logger.info(
                        "window_detect_backend_recuperado", backend=nome
                    )
        info = reader()
        wm_class = info.get("wm_class")
        store.record_window_detect_read(
            _backend_name(),
            wm_class if isinstance(wm_class, str) else None,
            reason=getattr(reader, "last_reason", None),
        )
        return info

    return _LeitorDaJanela(_read, reader)


def _o_que_o_tique_le_do_servico(daemon: Any, jogo_em_cena: Callable[[], int | None]) -> object:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import controles_do_daemon
    from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de

    store = daemon.store
    controles = tuple((c.uniq, _jogador_de(daemon, c.uniq)) for c in controles_do_daemon(daemon))
    return (
        store.active_profile, store.freestyle_ligado, store.native_mode_active,
        store.native_mode_origin, store.manual_profile_lock_active(time.monotonic()),
        jogo_em_cena(), getattr(daemon, "display_authority", None), controles,
    )


def _avisar_a_troca_automatica(daemon: Any, autoswitch: Any) -> None:
    from functools import partial

    from hefesto_dualsense4unix.daemon.caderno_do_tique import avisar_quem_espera

    leitor = autoswitch.jogo_em_cena_reader or (lambda: None)
    daemon._tirar_o_aviso_do_autoswitch = avisar_quem_espera(
        daemon, "autoswitch", autoswitch.acordar,
        partial(_o_que_o_tique_le_do_servico, daemon, leitor))


async def start_autoswitch(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.integrations import lista_de_exclusao
    from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher
    from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

    await asyncio.to_thread(_ensure_display_env)
    leitor_da_janela = await asyncio.to_thread(_build_diag_window_reader, daemon.store)
    manager = gerente_do_daemon(daemon, store=daemon.store)
    daemon._autoswitch = AutoSwitcher(
        manager=manager,
        window_reader=_anunciando(
            leitor_da_janela,
            _anunciador_do(getattr(daemon, "bus", None), daemon.store, daemon),
        ),
        store=daemon.store,
        modo_jogo_padrao_applier=getattr(daemon, "aplicar_modo_jogo_padrao", None),
        modo_jogo_padrao_reverter=getattr(daemon, "reverter_modo_jogo_padrao", None),
        exclusao_applier=getattr(daemon, "aplicar_a_exclusao", None),
        exclusao_reverter=getattr(daemon, "reverter_a_exclusao", None),
        exclusao_reader=lista_de_exclusao.contem,
        jogo_em_cena_reader=_o_jogo_em_cena_do_servico(daemon),
        despertar=leitor_da_janela,
    )
    if not daemon._autoswitch.disabled():
        daemon._autoswitch.start()
        _avisar_a_troca_automatica(daemon, daemon._autoswitch)


__all__ = ["AnunciadorDoJogo", "start_autoswitch"]
