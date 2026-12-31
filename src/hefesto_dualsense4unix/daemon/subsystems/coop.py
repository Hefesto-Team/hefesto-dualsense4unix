from __future__ import annotations

import asyncio
import contextlib
import functools
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from hefesto_dualsense4unix.core.led_control import player_led_pattern
from hefesto_dualsense4unix.core.o_dono_do_evento import armado as _ha_aviso_de_no
from hefesto_dualsense4unix.daemon.subsystems.quem_joga_no_pad import QuemJogaNoPad
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from hefesto_dualsense4unix.core.evdev_reader import EvdevReader, EvdevSnapshot
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol
    from hefesto_dualsense4unix.integrations.virtual_pad import VirtualPad

logger = get_logger(__name__)

EntradaDeFora = tuple[str, str | None, tuple[int, int] | None]

_CALIB_PRAZO_S = 2.0

ESPERA_PELA_ORDEM_S = 4.0
_ENTRE_AS_PASSADAS_ADIANTADAS_S = 0.25
_PAD_A_CAMINHO_S = _CALIB_PRAZO_S + ESPERA_PELA_ORDEM_S + 4.0
_A_MESA_VALE_S = 5.0
PEDIDO_DE_RECONECTAR = "reconectar"
O_NO_FECHADO_SE_RELE_S = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0)


class NosVistos(NamedTuple):
    dualsenses: dict[str, Path]
    de_fora: dict[str, EntradaDeFora]
    fechados: frozenset[str] = frozenset()


def _texto_ou_none(valor: Any) -> str | None:
    return valor if isinstance(valor, str) and valor else None


def _inteiro_ou_none(valor: Any) -> int | None:
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None


def identidade_do_vpad(vpad: Any) -> dict[str, Any]:
    return {
        "vpad_backend": _texto_ou_none(getattr(vpad, "backend", None)),
        "vpad_uniq": _texto_ou_none(getattr(vpad, "mac", None)),
        "vpad_nome": _texto_ou_none(getattr(vpad, "name", None)),
        "vpad_indice": _inteiro_ou_none(getattr(vpad, "player", None)),
    }


def _item_da_mesa(
    *,
    player: Any,
    uniq: str | None,
    is_primary: bool,
    vpad: Any,
    aguardando_grab: bool,
) -> dict[str, Any]:
    numero = _inteiro_ou_none(player) or 0
    identidade = identidade_do_vpad(vpad)
    indice = identidade["vpad_indice"]
    return {
        "uniq": _texto_ou_none(uniq),
        "player": numero,
        "is_primary": bool(is_primary),
        **identidade,
        "aguardando_grab": bool(aguardando_grab),
        "nome_divergente": bool(indice is not None and numero and indice != numero),
    }


def calibration_cache(daemon: Any) -> dict[str, bytes]:
    cache = getattr(daemon, "_calibration_by_uniq", None)
    if isinstance(cache, dict):
        return cache
    cache = {}
    with contextlib.suppress(Exception):
        daemon._calibration_by_uniq = cache
    return cache


_RELOGIO_DO_DE_FORA_TENTA_S = 10.0
_O_PEDIDO_ESPERA_OS_PADS_S = 10.0


@dataclass
class _SecondaryPlayer:
    identity: str
    evdev_path: str
    reader: EvdevReader
    player_index: int
    vpad: VirtualPad | None = None
    cedido_ao_primario: bool = False
    motion_reader: Any = None
    relogio_do_mudo: Any = None
    relogio_surdo: bool = False
    calou_pelo_relogio: bool = False
    a_espera: bool = False
    externo: bool = False
    no_p1: bool = False
    ralo_do_p1: Any = None


@dataclass(frozen=True)
class PadEmVoo:
    chave: str
    p1: bool
    mascara: str
    caminho: str | None
    permite_uhid: bool


class CoopManager:
    _fio_do_laco: int | None = None
    _ordem_pendente: bool = False
    _fila_do_nascimento: tuple[str, ...] = ()
    _renascem_ate: float | None = None
    a_foto_espera_os_pads: bool = False
    _enumerando: Any = None
    _nascendo: tuple[str, _SecondaryPlayer | None, Any] | None = None
    _instalando: tuple[str, _SecondaryPlayer | None, Any, Any] | None = None
    _p1_que_nasce: Any = None
    _p1_cede_desde: float | None = None
    _a_proxima_passada_adiantada: float = 0.0
    _descobrindo: bool = False
    _redescobrir: bool = False
    _pedido_dos_nos: tuple[bool, str | None] = (False, None)
    _nos_vistos: NosVistos | None = None
    _jogadores_em_falha: frozenset[tuple[str, str]] = frozenset()
    _recusas_ditas: frozenset[tuple[str, str, str]] = frozenset()

    def __init__(self, daemon: DaemonProtocol) -> None:
        self._daemon = daemon
        self._players: dict[str, _SecondaryPlayer] = {}
        from hefesto_dualsense4unix.core.evdev_reader import InputDirWatch

        self._watch = InputDirWatch()
        self._aviso_da_volta = InputDirWatch()
        self._quem_joga = QuemJogaNoPad(daemon, self._adiantar_a_passada)
        self._was_active = False
        self._leds_overridden = False
        self._camada_coop: dict[str, tuple[bool, bool, bool, bool, bool]] = {}
        self._retry_spawn = False
        self._calib_prazo: dict[str, float] = {}
        self._calib_sem_leitura: set[str] = set()
        self._backend_avisado: Any = None
        self._pronto_desde: dict[str, float] = {}
        self._mesa_do_jogo: dict[int, str] = {}
        self._nascido_em: dict[str, int] = {}
        self._nascimentos = 0
        self._vpad_do_p1_visto: Any = None
        self._fio_do_laco: int | None = None
        self._ordem_pendente = False
        self._ultima_recriacao: tuple[Any, ...] | None = None
        self._ordem_travada = False
        self._p1_espera_o_jogo = False
        self._esconderijo: dict[str, bool | None] = {}
        self._hidraw_dos_externos: dict[str, str] = {}
        self._relogio_tentado_em: dict[str, float] = {}
        self._pares_de_fora: dict[str, tuple[int, int] | None] = {}
        self._releituras = 0
        self._reler_em: float | None = None

    def should_be_active(self) -> bool:
        cfg = getattr(self._daemon, "config", None)
        if not bool(getattr(cfg, "coop_enabled", False)):
            return False
        return (
            getattr(self._daemon, "_gamepad_device", None) is not None
            or self._p1_que_nasce is not None
        )

    def player_count(self) -> int:
        return 1 + len(self._players)

    def player_indexes(self) -> dict[str, int]:
        numeros = self.numeros_de_jogador()
        out: dict[str, int] = {}
        primary = self._primary_identity()
        if primary is not None and not primary.startswith("path:"):
            out[primary] = numeros.get(primary, 1)
        for mac, player in self._players.items():
            if player.vpad is not None and not mac.startswith("path:"):
                out[mac] = numeros.get(mac, player.player_index)
        return out

    def live_snapshots(self) -> dict[str, EvdevSnapshot]:
        out: dict[str, EvdevSnapshot] = {}
        for mac, player in list(self._players.items()):
            if player.vpad is None or self._espera(player) or mac.startswith("path:"):
                continue
            try:
                out[mac] = player.reader.snapshot()
            except Exception as exc:
                logger.debug("coop_live_snapshot_falhou", identity=mac, err=str(exc))
        return out

    def mesa(self) -> list[dict[str, Any]]:
        numeros = self.numeros_de_jogador()
        itens: list[dict[str, Any]] = []
        primary = self._primary_identity()
        if primary is not None:
            itens.append(
                _item_da_mesa(
                    player=numeros.get(primary, 1),
                    uniq=None if primary.startswith("path:") else primary,
                    is_primary=True,
                    vpad=getattr(self._daemon, "_gamepad_device", None),
                    aguardando_grab=False,
                )
            )
        for mac, jogador in self._players.items():
            itens.append(
                _item_da_mesa(
                    player=numeros.get(mac, jogador.player_index),
                    uniq=None if mac.startswith("path:") else mac,
                    is_primary=False,
                    vpad=jogador.vpad,
                    aguardando_grab=jogador.vpad is None,
                )
            )
        return itens

    def _primary_evdev_path(self) -> str | None:
        ev = getattr(getattr(self._daemon, "controller", None), "_evdev", None)
        path = getattr(ev, "_device_path", None)
        return str(path) if path is not None else None

    def _primary_identity(self) -> str | None:
        ctrl = getattr(self._daemon, "controller", None)
        uniq = getattr(ctrl, "primary_uniq", None)
        if uniq:
            return str(uniq)
        path = self._primary_evdev_path()
        return f"path:{path}" if path else None


    def _garantir_aviso_de_primario(self) -> None:
        ctrl = getattr(self._daemon, "controller", None)
        if ctrl is None or ctrl is self._backend_avisado:
            return
        fn = getattr(ctrl, "set_primary_change_observer", None)
        if not callable(fn):
            self._backend_avisado = ctrl
            logger.debug("coop_aviso_de_primario_indisponivel")
            return
        fn(self.ceder_ao_primario)
        self._backend_avisado = ctrl
        self._pendurar_a_espera_do_posto(ctrl)

    def ceder_ao_primario(self, anterior: str | None, novo: str | None) -> None:
        if novo is None:
            return
        _largar_o_p1_do_de_fora(self)
        player = self._players.get(novo)
        if player is None or player.cedido_ao_primario:
            return
        player.cedido_ao_primario = True
        with contextlib.suppress(Exception):
            player.reader.set_grab(False)
        self._calar_o_motor_que_o_pad_deixou(novo, player)
        self._retry_spawn = True
        logger.info(
            "coop_player_cedido_ao_primario",
            identity=novo, anterior=anterior,
            **self._numero_e_indice(player),
        )

    def _calar_o_motor_que_o_pad_deixou(self, identity: str, player: Any) -> None:
        if identity.startswith("path:"):
            return
        ultimo = getattr(player.vpad, "ff_last_sent", (0, 0))
        if not isinstance(ultimo, tuple) or tuple(ultimo) == (0, 0):
            return
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import apply_game_rumble

        with contextlib.suppress(Exception):
            apply_game_rumble(self._daemon, 0, 0, target_uniq=identity, vpad=player.vpad)

    def _recolher_os_cedidos(self) -> None:
        for identity in [
            mac for mac, p in self._players.items() if p.cedido_ao_primario
        ]:
            if not getattr(self._players[identity], "no_p1", False):
                _soltar_o_pad(self._players[identity].vpad)
            self._isolar("cedido", identity, functools.partial(self._teardown_player, identity))

    def _isolar(self, passo: str, identity: str, fn: Callable[[], Any]) -> None:
        chave = (passo, identity)
        try:
            fn()
        except Exception as exc:
            if chave not in self._jogadores_em_falha:
                self._jogadores_em_falha = self._jogadores_em_falha | {chave}
                logger.warning(
                    "coop_jogador_falhou", passo=passo, identity=identity, err=str(exc),
                    exc_info=exc,
                )
            return
        if chave in self._jogadores_em_falha:
            self._jogadores_em_falha = self._jogadores_em_falha - {chave}


    def sync(
        self, *, force: bool = False, origem: str | None = None, nos: NosVistos | None = None
    ) -> None:
        self._garantir_aviso_de_primario()
        self._o_prazo_do_lugar_guardado_espera_o_jogo()
        if not self.should_be_active():
            self._was_active = False
            self._nos_vistos = None
            self._reler_em = None
            self._renascem_ate = None
            self._publicar_a_mesa(None, ativa=False)
            if self._players or self._leds_overridden:
                self.disable()
            return
        if self._renascem_ate is not None and not self._no_fio_do_laco():
            self._retry_spawn = True
            return

        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            os_nos_da_troca_chegaram,
            vpad_vivo,
        )

        activated = not self._was_active
        self._was_active = True
        self._arrumar_a_mesa_antes_da_ordem()
        self._renascer_no_lugar_pedido()
        self._promote_pending()
        if self._renascem_ate is None:
            self._corrigir_a_ordem()
        retry_needed = self._retry_spawn
        self._retry_spawn = False
        grab_degraded = any(
            p.reader.grab_state == "failed" for p in self._players.values()
        )
        vpad_morto = any(
            p.vpad is not None and not vpad_vivo(p.vpad)
            for p in self._players.values()
        )
        a_pasta_mudou = self._watch.poll()
        if a_pasta_mudou:
            self._releituras = 0
            self._retry_spawn = self._retry_spawn or nos is not None
        if not (
            a_pasta_mudou
            or self._e_hora_de_reler()
            or activated
            or grab_degraded
            or vpad_morto
            or retry_needed
            or force
            or nos is not None
        ):
            self._publicar_a_mesa(None)
            self._repintar_se_o_numero_mudou()
            return
        primary = self._primary_identity()
        if _o_posto_espera_o_mac(self, primary):
            self._seguir_o_p1_emprestado(False)
            logger.debug("coop_sync_defer_primary_sem_mac", primary=primary)
            self._retry_spawn = True
            return
        achados = nos if nos is not None else self._nos_de_agora(force, origem)
        if achados is None:
            self._publicar_a_mesa(None)
            self._repintar_se_o_numero_mudou()
            return
        leitura_nova, self._nos_vistos = achados is not self._nos_vistos, achados
        os_nos_da_troca_chegaram(self._daemon, achados)
        vistos = achados.dualsenses
        sozinho = not vistos and not _a_mesa_tem_dualsense(self)
        self._seguir_o_p1_emprestado(sozinho)
        if not sozinho and _o_posto_sem_mac(self, primary):
            logger.debug("coop_sync_defer_primary_sem_mac", primary=primary)
            self._retry_spawn = True
            return
        want = {mac: str(path) for mac, path in vistos.items() if mac != primary}
        dualsenses = set(want)
        externos = self._externos_escondidos(achados.de_fora)
        if leitura_nova:
            self._marcar_a_releitura({*achados.fechados, *self._recusados().values()})
        want.update(externos)
        desired_flavor = self._flavor()
        desired_caminho = self._caminho()

        mascara_espera = origem if force else "coop_tique"
        for mac in list(self._players):
            if mac not in self._players:
                continue
            self._isolar("sync", mac, functools.partial(
                self._reconciliar_o_jogador, mac, want.get(mac), desired_flavor,
                desired_caminho, mascara_espera,
            ))

        for mac in self._na_ordem_da_carta(want):
            if not self._was_active:
                return
            if mac not in self._players:
                self._isolar("nascer", mac, functools.partial(
                    self._spawn_player,
                    mac,
                    want[mac],
                    externo=mac in externos,
                    no_p1=sozinho and mac in externos and self._o_p1_esta_livre(),
                ))
        if not self._was_active:
            return
        self._sentar_o_de_fora_no_p1(sozinho)
        self._publicar_a_mesa({*dualsenses, *([primary] if primary else [])})

        self._apply_coop_player_leds()

    def _e_hora_de_reler(self) -> bool:
        if self._reler_em is None or time.monotonic() < self._reler_em:
            return False
        self._reler_em = None
        for chave in self._recusados():
            self._soltar_o_esconderijo(chave)
        return True

    def _recusados(self) -> dict[str, str]:
        return {
            chave: hidraw for chave, hidraw in self._hidraw_dos_externos.items()
            if self._esconderijo.get(chave) is False
        }

    def _marcar_a_releitura(self, fechados: Iterable[str]) -> None:
        self._reler_em = None
        if not fechados:
            if None not in self._esconderijo.values():
                self._releituras = 0
        elif self._releituras < len(O_NO_FECHADO_SE_RELE_S):
            self._reler_em = time.monotonic() + O_NO_FECHADO_SE_RELE_S[self._releituras]
            self._releituras += 1
        elif self._releituras == len(O_NO_FECHADO_SE_RELE_S):
            self._releituras += 1
            logger.info("coop_no_de_controle_segue_fechado", nos=sorted(fechados))

    def _reconciliar_o_jogador(
        self, mac: str, caminho: str | None, desired_flavor: Any, desired_caminho: Any,
        mascara_espera: str | None,
    ) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            mascara_efetiva,
            vpad_ficou_para_tras,
        )
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import vpad_vivo

        player = self._players[mac]
        if self._segura_ou_espera_no_lugar(player, caminho):
            return
        proprio = None if player.no_p1 else player.vpad
        if caminho is None:
            self._teardown_player(mac)
        elif player.evdev_path != caminho:
            logger.info(
                "coop_player_node_changed",
                identity=mac,
                old=player.evdev_path,
                new=caminho,
            )
            self._teardown_player(mac)
        elif player.reader.grab_state == "failed":
            logger.warning("coop_player_grab_failed_retry", identity=mac)
            self._teardown_player(mac)
        elif proprio is not None and not vpad_vivo(proprio):
            logger.warning("coop_player_vpad_morto_respawn", identity=mac)
            self._teardown_player(mac)
        elif proprio is not None and vpad_ficou_para_tras(
            getattr(proprio, "flavor", None),
            mac,
            desired_flavor,
            vpad=proprio,
            caminho=desired_caminho,
        ):
            if self._a_mascara_espera_o_jogo(mac, mascara_espera):
                return
            logger.info(
                "coop_player_flavor_changed",
                identity=mac,
                old=getattr(player.vpad, "flavor", None),
                new=mascara_efetiva(mac, desired_flavor),
            )
            self._teardown_player(mac)

    def _nos_de_agora(self, force: bool, origem: str | None) -> NosVistos | None:
        try:
            laco = asyncio.get_running_loop()
        except RuntimeError:
            return descobrir_os_nos()
        self._pedido_dos_nos = (force or self._pedido_dos_nos[0], origem or self._pedido_dos_nos[1])
        if self._descobrindo:
            self._redescobrir = True
        else:
            self._descobrindo = True
            threading.Thread(
                target=self._descobrir, args=(laco,), name="hefesto-nos-do-coop", daemon=True
            ).start()
        return self._nos_vistos if force else None

    def _descobrir(self, laco: asyncio.AbstractEventLoop) -> None:
        nos: NosVistos | None = None
        try:
            while True:
                self._redescobrir = False
                nos = descobrir_os_nos()
                if not self._redescobrir:
                    break
        except Exception as exc:
            nos = None
            logger.warning("coop_descoberta_falhou", err=str(exc))
        try:
            laco.call_soon_threadsafe(self._os_nos_chegaram, nos)
        except RuntimeError:
            self._descobrindo = False

    def _os_nos_chegaram(self, nos: NosVistos | None) -> None:
        self._descobrindo = False
        atrasados = self._redescobrir
        force, origem = self._pedido_dos_nos
        self._pedido_dos_nos = (False, None)
        if nos is None:
            self._retry_spawn = True
            return
        try:
            self.sync(force=force, origem=origem, nos=nos)
        except Exception as exc:
            logger.warning("coop_sync_da_descoberta_falhou", err=str(exc))
        if atrasados:
            self._retry_spawn = True

    def o_numero_pedido_pela_tela(self, chaves: Iterable[str]) -> None:
        pedidas = frozenset(h for h in (_so_hex(str(c)) for c in chaves) if h)
        self._lembrar_a_calibracao_do_p1()
        self._o_posto_segue_o_pedido(pedidas)
        no_jogo = self._jogo_com_a_autoridade()
        for identity in sorted(self.quem_espera_no_lugar()):
            if _so_hex(identity) not in pedidas or (
                no_jogo and (self._assento_guardado(identity) or 0) > 1
            ):
                continue
            logger.info("coop_lugar_passa_no_pedido", identity=identity)
            self._isolar("pedido", identity, functools.partial(self._teardown_player, identity))
        if no_jogo and (self.quem_espera_no_lugar() or self._ausentes_por_assento()):
            self._renascem_ate = time.monotonic() + _O_PEDIDO_ESPERA_OS_PADS_S
            self._adiantar_a_passada()

    def _ausentes_por_assento(self) -> dict[int, str]:
        guardados = getattr(getattr(self._daemon, "identity_registry", None), "guardados", None)
        fora = guardados() if callable(guardados) else ()
        return {
            assento: chave for chave in fora
            if chave not in self._players and len(_so_hex(chave)) == 12
            and (assento := self._assento_guardado(chave)) is not None
        }

    def _falta_um_pad(self) -> bool:
        vistos = set(self._nos_vistos.dualsenses) if self._nos_vistos is not None else set()
        return (
            self._nascendo is not None
            or bool(self._fila_do_nascimento)
            or any(p.vpad is None or p.cedido_ao_primario for p in self._players.values())
            or bool(vistos - {self._primary_identity()} - set(self._players))
        )

    def _lembrar_a_calibracao_do_p1(self) -> None:
        dono = self._primary_identity()
        calib = getattr(getattr(self._daemon, "_gamepad_device", None), "calibration_0x05", None)
        if dono is not None and isinstance(calib, bytes) and calib:
            calibration_cache(self._daemon).setdefault(dono, calib)

    def _renascer_no_lugar_pedido(self) -> None:
        if self._renascem_ate is None or not self._no_fio_do_laco():
            return
        if not self._jogo_com_a_autoridade() or time.monotonic() > self._renascem_ate:
            self._renascem_ate = None
            return
        if self._falta_um_pad() or not self._trocar_os_pads_de_lugar():
            self._retry_spawn = True
            return
        self._renascem_ate = None

    def _trocar_os_pads_de_lugar(self) -> bool:
        trocam = {
            chave: assento for lugar, chave in self._mesa_do_jogo.items()
            if chave != _CHAVE_DO_P1
            and (assento := self._assento_guardado(chave)) not in (None, lugar + 1)
        }
        if 1 in trocam.values():
            return False
        ficam = {n + 1 for n, chave in self._mesa_do_jogo.items() if chave not in trocam}
        ausentes = self._ausentes_por_assento()
        vagos = set(range(1, max(trocam.values(), default=0))) - ficam - set(trocam.values())
        if not trocam or ficam & set(trocam.values()) or not vagos <= set(ausentes):
            return True
        guardam = {ausentes[n]: n for n in vagos}
        if not all([self._calibration_pronta(chave)[0] for chave in guardam]):
            return False
        for chave in trocam:
            self._isolar("descer", chave, functools.partial(self._derrubar_para_renascer, chave))
        for chave in guardam:
            self._players[chave] = self._jogador_de_fora_da_mesa(chave)
        ordem = sorted([*trocam, *guardam], key={**trocam, **guardam}.__getitem__)
        logger.info("coop_lugares_trocam_no_pedido", ordem=ordem, guardam=sorted(guardam))
        for chave in ordem:
            self._isolar("renascer", chave, functools.partial(
                self._promote_player, self._players[chave]))
        return True

    def _jogador_de_fora_da_mesa(self, identity: str) -> _SecondaryPlayer:
        from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

        return _SecondaryPlayer(
            identity=identity, evdev_path="", reader=EvdevReader(target_uniq=identity),
            player_index=self._next_player_index(), a_espera=True,
        )

    def _o_posto_segue_o_pedido(self, chaves: frozenset[str]) -> None:
        seguir = getattr(getattr(self._daemon, "controller", None), "seguir_o_numero_pedido", None)
        if not chaves or not callable(seguir):
            return
        self._garantir_aviso_de_primario()
        try:
            seguir(chaves)
        except Exception as exc:
            logger.warning("o_posto_nao_seguiu_o_pedido", err=str(exc))

    @staticmethod
    def _publicar_a_mesa(vistos: Iterable[str] | None, *, ativa: bool = True) -> None:
        from hefesto_dualsense4unix.integrations import pad_usb

        if ativa:
            pad_usb.a_mesa_viu(vistos, _A_MESA_VALE_S)
        else:
            pad_usb.a_mesa_saiu()

    def _a_mascara_espera_o_jogo(self, mac: str, origem: str | None) -> bool:
        if origem is None:
            return False
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            _recriacao_bloqueada_por_jogo,
        )

        return _recriacao_bloqueada_por_jogo(
            self._daemon, origin=origem, motivo=f"mascara_do_secundario:{_rotulo(mac)}"
        )

    def _segura_na_troca_de_transporte(
        self, player: _SecondaryPlayer, no_de_agora: str | None
    ) -> bool:
        if no_de_agora is not None and no_de_agora == player.evdev_path:
            return False
        pergunta = getattr(
            getattr(self._daemon, "controller", None), "em_troca_de_transporte", None
        )
        if not callable(pergunta):
            return False
        try:
            em_troca = bool(pergunta(player.identity))
        except Exception as exc:
            logger.debug("coop_troca_de_transporte_pergunta_falhou", err=str(exc))
            return False
        if not em_troca:
            return False
        if no_de_agora is None:
            logger.debug("coop_player_segura_na_troca", identity=player.identity)
            self._retry_spawn = True
            return True
        logger.info(
            "coop_player_reapontado_na_troca",
            identity=player.identity,
            old=player.evdev_path,
            new=no_de_agora,
        )
        player.evdev_path = no_de_agora
        with contextlib.suppress(Exception):
            player.reader.request_reopen("troca_de_transporte")
        self._broker_hide_player(player)
        return True


    def algum_boneco_ficou_para_tras(self) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            vpad_ficou_para_tras,
        )

        jogadores = list(self._players.items())
        if not jogadores:
            return False
        flavor = self._flavor()
        caminho = self._caminho()
        return any(
            player.vpad is not None
            and vpad_ficou_para_tras(
                getattr(player.vpad, "flavor", None),
                mac,
                flavor,
                vpad=player.vpad,
                caminho=caminho,
            )
            for mac, player in jogadores
        )

    def _os_pads_proprios(self) -> list[str]:
        p1 = getattr(self._daemon, "_gamepad_device", None)
        return [
            chave for chave, jogador in self._players.items()
            if jogador.vpad is not None and jogador.vpad is not p1
            and not jogador.cedido_ao_primario
        ]

    def _largar_os_secundarios_da_fila(self) -> list[str]:
        largados = [c for c in self._fila_do_nascimento if c != _CHAVE_DO_P1]
        for chave in largados:
            self._tirar_da_fila(chave)
        if self._nascendo is not None and self._nascendo[0] != _CHAVE_DO_P1:
            largados.append(self._nascendo[0])
            self._nascendo[2].descartar()
            self._nascendo = None
        return largados

    def recriar_os_pads_na_ordem(
        self, *, motivo: str, reerguer: Callable[[], object] | None = None
    ) -> list[str]:
        p1 = getattr(self._daemon, "_gamepad_device", None)
        dos_pads = {*self._os_pads_proprios(), *self._largar_os_secundarios_da_fila()}
        proprios = [chave for chave in self._players if chave in dos_pads]
        ordem = [
            *([_CHAVE_DO_P1] if p1 is not None or reerguer is not None else []),
            *self._na_ordem_da_carta(proprios),
        ]
        if not ordem:
            return []
        logger.info(
            "coop_pads_recriados_na_ordem", motivo=motivo, ordem=[_rotulo(c) for c in ordem]
        )
        self.a_foto_espera_os_pads = True
        try:
            for chave in ordem:
                self._derrubar_para_renascer(chave, estacionar=False)
            for chave in ordem:
                if chave == _CHAVE_DO_P1:
                    if reerguer is None:
                        self._reerguer_o_p1(motivo)
                    else:
                        reerguer()
                        self._acompanhar_o_p1()
                    continue
                jogador = self._players.get(chave)
                if jogador is not None and jogador.vpad is None:
                    self._promote_player(jogador)
        finally:
            self.a_foto_espera_os_pads = False
        self._andar_a_fila()
        self._materialize_launch_env()
        return ordem

    def atender_o_reconectar(self, params: object) -> list[str]:
        if not isinstance(params, dict) or params.get(PEDIDO_DE_RECONECTAR) is not True:
            return []
        return self.reconectar_com_o_jogo_aberto()

    def reconectar_com_o_jogo_aberto(self) -> list[str]:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            ORIGEM_DO_RECONECTAR,
            _recriacao_bloqueada_por_jogo,
        )

        if not self._jogo_com_a_autoridade():
            return []
        if _recriacao_bloqueada_por_jogo(
            self._daemon, origin=ORIGEM_DO_RECONECTAR, motivo=ORIGEM_DO_RECONECTAR
        ):
            return []
        with getattr(self._daemon, "_emu_lock", contextlib.nullcontext()):
            return self.recriar_os_pads_na_ordem(motivo=ORIGEM_DO_RECONECTAR)

    def _flavor(self) -> str:
        from hefesto_dualsense4unix.integrations.uinput_gamepad import normalize_flavor

        if self._p1_que_nasce is not None:
            return normalize_flavor(self._p1_que_nasce.key)
        cfg = getattr(self._daemon, "config", None)
        return normalize_flavor(getattr(cfg, "gamepad_flavor", None))

    def _caminho(self) -> str | None:
        from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

        if self._p1_que_nasce is not None:
            return normalizar_caminho(self._p1_que_nasce.caminho_pedido)
        cfg = getattr(self._daemon, "config", None)
        return normalizar_caminho(getattr(cfg, "gamepad_caminho", None))

    def _next_player_index(self) -> int:
        used = {p.player_index for p in self._players.values()}
        index = 2
        while index in used:
            index += 1
        return index

    def numero_para_o_nome(self, identity: str, fallback: int) -> int:
        numeros = self.numeros_de_jogador()
        numero = numeros.get(identity)
        if isinstance(numero, int) and not isinstance(numero, bool) and numero >= 1:
            return numero
        return fallback

    def _externos_escondidos(
        self, externos: Mapping[str, EntradaDeFora]
    ) -> dict[str, str]:
        for chave in [c for c in self._esconderijo if c not in externos and c not in self._players]:
            self._soltar_o_esconderijo(chave)
        self._pares_de_fora = {chave: entrada[2] for chave, entrada in externos.items()}
        prontos: dict[str, str] = {}
        for chave, (no, hidraw, _par) in externos.items():
            if chave not in self._esconderijo:
                self._pedir_o_esconderijo(chave, hidraw)
            if self._esconderijo.get(chave):
                prontos[chave] = no
        return prontos

    def _pedir_o_esconderijo(self, chave: str, hidraw: str | None) -> None:
        if not hidraw:
            self._esconderijo[chave] = False
            logger.info("coop_externo_sem_hidraw_fica_nativo", identity=chave)
            return
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_call_nonblocking,
            broker_client_for,
        )

        self._esconderijo[chave] = None
        self._hidraw_dos_externos[chave] = hidraw
        client = broker_client_for(self._daemon)

        def _esconder() -> None:
            escondeu = False
            try:
                escondeu = bool(client.hide(hidraw))
            finally:
                if chave not in self._esconderijo:
                    if escondeu:
                        client.restore(hidraw)
                else:
                    self._esconderijo[chave] = escondeu
                    self._retry_spawn = True
                    if not escondeu:
                        logger.info(
                            "coop_externo_fica_nativo_sem_esconderijo",
                            identity=chave,
                            hidraw=hidraw,
                        )

        broker_call_nonblocking(self._daemon, _esconder)

    def _soltar_o_esconderijo(self, chave: str) -> None:
        escondido = self._esconderijo.pop(chave, None)
        hidraw = self._hidraw_dos_externos.pop(chave, None)
        if not escondido or not hidraw:
            return
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_call_nonblocking,
            broker_client_for,
        )

        client = broker_client_for(self._daemon)
        broker_call_nonblocking(self._daemon, lambda: client.restore(hidraw))

    def _algum_dualsense_conectado(self) -> bool:
        ctrl = getattr(self._daemon, "controller", None)
        conectado = getattr(ctrl, "is_connected", None)
        if not callable(conectado):
            return False
        try:
            return bool(conectado())
        except Exception:
            return False

    def _o_p1_esta_livre(self) -> bool:
        return getattr(self._daemon, "_gamepad_device", None) is not None and not any(
            getattr(p, "no_p1", False) for p in self._players.values()
        ) and not _o_lugar_1_guardado(self._daemon)

    def o_de_fora_no_p1(self) -> _SecondaryPlayer | None:
        return next((p for p in self._players.values() if getattr(p, "no_p1", False)), None)

    def _sentar_o_de_fora_no_p1(self, sozinho: bool) -> None:
        if not sozinho or not self._o_p1_esta_livre():
            return
        de_fora = _quem_senta_no_p1_vago(self)
        if not de_fora:
            return
        player = self._players[de_fora[0]]
        _assumir_o_p1(player)
        player.no_p1 = True
        player.player_index = 1
        if player.reader.grab_state == "held":
            self._emprestar_o_p1(player)

    def _emprestar_o_p1(self, player: _SecondaryPlayer) -> None:
        dev = getattr(self._daemon, "_gamepad_device", None)
        if dev is None:
            return
        player.vpad = dev
        player.ralo_do_p1 = self._ralo_do_rumble_do_externo(player.identity, player)
        self._pronto_desde.pop(player.identity, None)
        logger.info("coop_externo_dirige_o_p1", identity=player.identity)
        self._materialize_launch_env()

    def _seguir_o_p1_emprestado(self, sozinho: bool) -> None:
        player = self.o_de_fora_no_p1()
        if player is None:
            return
        if not sozinho and not o_p1_fica_com_o_de_fora(self):
            self._devolver_o_p1(player)
            return
        dev = getattr(self._daemon, "_gamepad_device", None)
        if player.vpad is not None and player.vpad is not dev:
            player.vpad = dev
            player.ralo_do_p1 = (
                self._ralo_do_rumble_do_externo(player.identity, player) if dev else None
            )

    def _devolver_o_p1(self, player: _SecondaryPlayer) -> None:
        if player.a_espera:
            self._teardown_player(player.identity)
            return
        _soltar_o_pad(player.vpad)
        player.vpad = None
        player.no_p1 = False
        player.ralo_do_p1 = None
        player.player_index = self._next_player_index()
        self._retry_spawn = True
        logger.info("coop_externo_larga_o_p1", identity=player.identity)
        self._materialize_launch_env()

    def externos_sentados(self) -> int:
        return sum(1 for p in self._players.values() if p.externo)

    def pares_de_fora_escondidos(self) -> tuple[tuple[int, int], ...]:
        from hefesto_dualsense4unix.daemon.launch_env import PAR_DA_MASCARA

        vestidos = {PAR_DA_MASCARA.get(f) for f in self._mascaras_vestidas()}
        grupos: dict[tuple[int, int], list[str]] = {}
        for chave, par in self._pares_de_fora.items():
            if par is not None:
                grupos.setdefault(par, []).append(chave)
        return tuple(
            sorted(
                par
                for par, chaves in grupos.items()
                if par not in vestidos
                and all(
                    (p := self._players.get(c)) is not None and p.externo and p.vpad is not None
                    for c in chaves
                )
            )
        )

    def _mascaras_vestidas(self) -> set[str]:
        vpads = [getattr(self._daemon, "_gamepad_device", None)]
        vpads += [p.vpad for p in self._players.values()]
        return {str(getattr(v, "flavor", "") or "") for v in vpads if v is not None}

    def _e_externo(self, identity: str) -> bool:
        return bool(getattr(self._players.get(identity), "externo", False))

    def _tentar_de_novo(self, recusa: str, identity: str, no: str) -> None:
        self._retry_spawn = True
        if (recusa, identity, no) not in self._recusas_ditas:
            self._recusas_ditas |= {(recusa, identity, no)}
            logger.warning(recusa, identity=identity, evdev=no)

    def _spawn_player(
        self, identity: str, path: str, *, externo: bool = False, no_p1: bool = False
    ) -> None:
        from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

        target = None if identity.startswith("path:") else identity
        reader = EvdevReader(device_path=Path(path), target_uniq=target)
        if not reader.start():
            self._tentar_de_novo("coop_player_reader_unavailable", identity, path)
            return
        if not reader.set_grab(True):
            self._tentar_de_novo("coop_player_grab_refused", identity, path)
            reader.stop()
            return
        self._recusas_ditas = frozenset(r for r in self._recusas_ditas if r[1] != identity)
        player = _SecondaryPlayer(
            identity=identity,
            evdev_path=path,
            reader=reader,
            player_index=1 if no_p1 else self._next_player_index(),
            externo=externo,
            no_p1=no_p1,
        )
        self._players[identity] = player
        self._armar_o_relogio_do_de_fora(player)
        if not identity.startswith("path:") and not externo:
            from hefesto_dualsense4unix.integrations import pad_usb

            pad_usb.anotar_pad_a_caminho(identity, _PAD_A_CAMINHO_S)
        self._prefetch_calibration(identity)
        if reader.grab_state == "held" and self._pode_nascer_na_ordem(player):
            self._nascer_na_ordem(player)
        elif reader.grab_state == "held":
            logger.info(
                "coop_player_espera_a_ordem",
                identity=identity,
                carta=self._numero_da_carta(identity),
            )
            self._armar_sossego_do_launch_env("jogador de co-op esperando a ordem")
        else:
            logger.info(
                "coop_player_grab_pending",
                identity=identity,
                evdev=path,
                **self._numero_e_indice(player),
            )
            self._armar_sossego_do_launch_env("jogador de co-op aguardando grab")

    def _promote_pending(self) -> None:
        self._rearmar_os_relogios_dos_de_fora()
        pendentes = [
            i for i, p in self._players.items() if p.vpad is None and not self._na_fila(i)
        ]
        for identity in self._na_ordem_da_carta(pendentes):
            self._isolar("promover", identity, functools.partial(self._promover_um, identity))

    def _promover_um(self, identity: str) -> None:
        player = self._players.get(identity)
        if player is None or player.vpad is not None or self._na_fila(identity):
            return
        state = player.reader.grab_state
        if state == "held":
            if self._pode_nascer_na_ordem(player):
                self._nascer_na_ordem(player)
        elif state == "failed":
            logger.warning(
                "coop_player_grab_failed_drop",
                identity=identity,
                evdev=player.evdev_path,
            )
            self._teardown_player(identity)
            self._retry_spawn = True

    def _make_player_rumble_sink(self, identity: str) -> Callable[[int, int], None]:
        daemon = self._daemon
        dono = self._players.get(identity)
        if dono is not None and getattr(dono, "externo", False):
            return self._ralo_do_rumble_do_externo(identity, dono)

        def _sink(weak: int, strong: int) -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                anotar_rumble_no_vpad,
                apply_game_rumble,
            )

            target = None if identity.startswith("path:") else identity
            if self._o_pad_sem_dono(identity, dono):
                logger.debug(
                    "coop_rumble_do_cedido_descartado", identity=identity,
                    weak=weak, strong=strong,
                )
                return
            vpad = getattr(self._players.get(identity), "vpad", None)
            efetivo = apply_game_rumble(daemon, weak, strong, target_uniq=target, vpad=vpad)
            anotar_rumble_no_vpad(vpad, efetivo)

        return _sink

    def _ralo_do_rumble_do_externo(
        self, identity: str, dono: _SecondaryPlayer
    ) -> Callable[[int, int], None]:
        from hefesto_dualsense4unix.core.motor_do_no import MotorDoNo

        daemon = self._daemon
        motor = MotorDoNo(dono.reader)

        def _sink(weak: int, strong: int) -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                anotar_rumble_no_vpad,
                vibrar_o_externo,
            )

            efetivo = vibrar_o_externo(daemon, motor, identity, weak, strong)
            anotar_rumble_no_vpad(dono.vpad, efetivo)

        return _sink

    def _o_pad_sem_dono(self, identity: str, dono: Any = None) -> bool:
        jogador = dono if dono is not None else self._players.get(identity)
        return bool(getattr(jogador, "cedido_ao_primario", False))

    def _make_player_replica_sinks(self, identity: str) -> dict[str, Any]:
        daemon = self._daemon
        target = None if identity.startswith("path:") else identity

        def _trigger(side: str, block: bytes) -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                apply_game_trigger,
            )

            apply_game_trigger(daemon, side, block, target_uniq=target)

        def _lightbar(r: int, g: int, b: int) -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                apply_game_lightbar,
            )

            apply_game_lightbar(daemon, (r, g, b), target_uniq=target)

        def _player_leds(bits: tuple[bool, bool, bool, bool, bool]) -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                apply_game_player_leds,
            )

            apply_game_player_leds(daemon, bits, target_uniq=target)

        def _session_end() -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import end_game_output_session

            end_game_output_session(daemon, target_uniq=target)

        ralos: dict[str, Any] = {
            "trigger_sink": _trigger,
            "lightbar_sink": _lightbar,
            "player_led_sink": _player_leds,
            "session_end_sink": _session_end,
            **ralos_do_mic(daemon, lambda: target),
        }
        dono = self._players.get(identity)

        def _calado_se_cedeu(nome: str, ralo: Callable[..., Any]) -> Callable[..., Any]:
            def _ralo(*args: Any, **kwargs: Any) -> Any:
                if self._o_pad_sem_dono(identity, dono):
                    logger.debug("coop_saida_do_cedido_descartada", identity=identity,
                                 ralo=nome)
                    return None
                return ralo(*args, **kwargs)

            return _ralo

        return {nome: _calado_se_cedeu(nome, ralo) for nome, ralo in ralos.items()}

    def _promote_player(self, player: _SecondaryPlayer) -> None:
        from hefesto_dualsense4unix.integrations.virtual_pad import (
            make_virtual_pad,
            o_fio_de_nascimento,
        )

        if player.no_p1:
            self._emprestar_o_p1(player)
            return
        if self._na_fila(player.identity):
            return
        calib_pronta, calib = self._calibration_pronta(player.identity)
        if not calib_pronta:
            logger.debug(
                "coop_player_calibracao_pendente",
                identity=player.identity,
                **self._numero_e_indice(player),
            )
            return
        if o_fio_de_nascimento(self._daemon) is not None and self._no_fio_do_laco():
            self._fila_do_nascimento = (*self._fila_do_nascimento, player.identity)
            self._andar_a_fila()
            return
        flavor, kwargs = self._pedido_do_pad(player, calib)
        vpad = make_virtual_pad(flavor, identity=player.identity, **kwargs)
        self._instalar_o_pad(player, vpad, None)

    def _pedido_do_pad(
        self, player: _SecondaryPlayer, calib: bytes | None
    ) -> tuple[str | None, dict[str, Any]]:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import controller_allows_uhid

        return self._flavor(), {
            "rumble_sink": self._make_player_rumble_sink(player.identity),
            "player": self.numero_para_o_nome(player.identity, player.player_index),
            "allow_uhid": controller_allows_uhid(self._daemon),
            "calibration_0x05": calib,
            "caminho": self._caminho(),
            **self._make_player_replica_sinks(player.identity),
        }

    def _na_fila(self, chave: str) -> bool:
        if self._nascendo is not None and self._nascendo[0] == chave:
            return True
        return chave in self._fila_do_nascimento

    def _tirar_da_fila(self, chave: str) -> None:
        self._fila_do_nascimento = tuple(c for c in self._fila_do_nascimento if c != chave)

    def pedir_o_p1(self, contexto: Any) -> None:
        self._largar_o_p1_que_nasce(no_lugar_de=contexto)
        self._p1_cede_desde = None
        self._fila_do_nascimento = (_CHAVE_DO_P1, *self._fila_do_nascimento)
        self._andar_a_fila()

    def o_p1_que_nasce(self) -> tuple[str, str | None, bool] | None:
        contexto = self._o_contexto_do_p1_em_voo()
        if contexto is None:
            return None
        return (
            str(contexto.mascara_do_p1),
            contexto.caminho_pedido,
            bool(contexto.kwargs.get("allow_uhid", False)),
        )

    def _o_contexto_do_p1_em_voo(self) -> Any:
        contexto = self._p1_que_nasce
        if contexto is not None:
            return contexto
        instalando = self._instalando
        if instalando is None or instalando[0] != _CHAVE_DO_P1:
            return None
        return instalando[2] if instalando[3].pad is not None else None

    def os_pads_em_voo(self) -> tuple[PadEmVoo, ...]:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import controller_allows_uhid

        contexto = self._p1_que_nasce
        fila = self._fila_do_nascimento
        nascendo = self._nascendo
        instalando = self._instalando
        if contexto is None:
            contexto = self._o_contexto_do_p1_em_voo()
        permite = controller_allows_uhid(self._daemon)
        if contexto is not None:
            mascara = str(contexto.mascara_do_p1)
            caminho = contexto.caminho_pedido
        else:
            mascara, caminho = self._flavor(), self._caminho()
        em_voo: list[PadEmVoo] = []
        if contexto is not None:
            em_voo.append(
                PadEmVoo(
                    _CHAVE_DO_P1, True, mascara, caminho,
                    bool(contexto.kwargs.get("allow_uhid", permite)),
                )
            )
        chaves = list(fila)
        if nascendo is not None:
            chaves.append(nascendo[0])
        if instalando is not None and instalando[3].pad is not None:
            chaves.append(instalando[0])
        for chave in dict.fromkeys(chaves):
            jogador = self._players.get(chave)
            if chave == _CHAVE_DO_P1 or jogador is None or jogador.cedido_ao_primario:
                continue
            em_voo.append(PadEmVoo(chave, False, mascara, caminho, permite))
        return tuple(em_voo)

    def _largar_o_p1_que_nasce(self, no_lugar_de: Any = None) -> None:
        contexto, self._p1_que_nasce = self._p1_que_nasce, no_lugar_de
        self._tirar_da_fila(_CHAVE_DO_P1)
        if self._nascendo is not None and self._nascendo[0] == _CHAVE_DO_P1:
            self._nascendo[2].descartar()
            self._nascendo = None
        pedido = getattr(contexto, "pedido", None)
        if pedido is not None:
            pedido.descartar()

    def _andar_a_fila(self) -> None:
        if self.a_foto_espera_os_pads or not self._no_fio_do_laco():
            return
        if self._nascendo is not None:
            chave, jogador, pedido = self._nascendo
            if not pedido.pronto:
                return
            self._instalando = (
                chave, jogador, self._p1_que_nasce if chave == _CHAVE_DO_P1 else None, pedido
            )
            self._nascendo = None
            self._enumerando = pedido.pad
            try:
                self._entregar(chave, jogador, pedido)
            finally:
                self._instalando = None
            if self._nascendo is not None:
                return
        if getattr(self._enumerando, "gadget_enumerando", False) is True:
            return
        self._enumerando = None
        from hefesto_dualsense4unix.integrations.virtual_pad import o_fio_de_nascimento

        while self._fila_do_nascimento:
            fio = o_fio_de_nascimento(self._daemon)
            chave, *resto = self._fila_do_nascimento
            if chave == _CHAVE_DO_P1:
                contexto = self._p1_que_nasce
                if contexto is None or fio is None:
                    self._p1_que_nasce = None
                    self._fila_do_nascimento = tuple(resto)
                    continue
                na_frente = self._quem_nasce_antes_do_p1()
                if na_fila := [c for c in resto if c in na_frente]:
                    self._fila_do_nascimento = (
                        *self._na_ordem_da_carta(na_fila),
                        *(c for c in self._fila_do_nascimento if c not in na_fila),
                    )
                    continue
                if na_frente and self._o_p1_cede_a_vez(na_frente):
                    return
                contexto.pedido = fio.pedir(
                    contexto.key, identity=contexto.identity, **contexto.kwargs
                )
                self._nascendo = (chave, None, contexto.pedido)
                self._fila_do_nascimento = tuple(resto)
                return
            jogador = self._players.get(chave)
            if jogador is None or jogador.vpad is not None or jogador.cedido_ao_primario:
                self._fila_do_nascimento = tuple(resto)
                continue
            if fio is None:
                self._fila_do_nascimento = tuple(resto)
                self._promote_player(jogador)
                continue
            flavor, kwargs = self._pedido_do_pad(
                jogador, self._calibration_pronta(chave)[1]
            )
            self._nascendo = (chave, jogador, fio.pedir(flavor, identity=chave, **kwargs))
            self._fila_do_nascimento = tuple(resto)
            return

    def _quem_nasce_antes_do_p1(self) -> list[str]:
        carta = self._carta_da_chave(_CHAVE_DO_P1)
        if carta is None:
            return []
        faltam = [
            chave for chave, jogador in self._players.items()
            if jogador.vpad is None and not jogador.cedido_ao_primario
            and jogador.reader.grab_state != "failed"
        ]
        faltam += [
            chave for chave in self._de_fora_na_mesa()
            if chave not in self._players and self._esconderijo.get(chave) is not False
        ]
        return [
            chave for chave in faltam
            if (n := self._numero_da_carta(chave)) is not None and n < carta
        ]

    def _o_p1_cede_a_vez(self, na_frente: list[str]) -> bool:
        if self._jogo_com_a_autoridade():
            return False
        agora = time.monotonic()
        if self._p1_cede_desde is None:
            self._p1_cede_desde = agora
            self._adiantar_a_passada()
            logger.info("coop_p1_cede_a_vez", na_frente=sorted(na_frente))
        elif agora - self._p1_cede_desde >= ESPERA_PELA_ORDEM_S:
            logger.info("coop_p1_nao_esperou", na_frente=sorted(na_frente))
            return False
        if self._retry_spawn and agora >= self._a_proxima_passada_adiantada:
            self._a_proxima_passada_adiantada = agora + _ENTRE_AS_PASSADAS_ADIANTADAS_S
            self._adiantar_a_passada()
        return True

    def _entregar(self, chave: str, jogador: _SecondaryPlayer | None, pedido: Any) -> None:
        if chave == _CHAVE_DO_P1:
            contexto = self._p1_que_nasce
            if contexto is None or contexto.pedido is not pedido:
                pedido.descartar()
                return
            self._p1_que_nasce = None
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import instalar_o_p1

            instalar_o_p1(self._daemon, pedido.pad, contexto, pedido.ms)
            self._acompanhar_o_p1()
            return
        if (
            jogador is None
            or self._players.get(chave) is not jogador
            or jogador.vpad is not None
            or jogador.cedido_ao_primario
        ):
            pedido.descartar()
            logger.info("coop_pad_nasceu_sem_jogador", identity=chave)
            return
        self._instalar_o_pad(jogador, pedido.pad, pedido.ms)

    def _instalar_o_pad(
        self, player: _SecondaryPlayer, vpad: VirtualPad | None, ms: float | None
    ) -> None:
        anotar_o_nascimento(self._daemon, ms)
        from hefesto_dualsense4unix.integrations import pad_usb

        pad_usb.pad_decidido(player.identity)
        if vpad is None:
            logger.warning(
                "coop_player_vpad_failed",
                identity=player.identity,
                evdev=player.evdev_path,
            )
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                voltar_ao_modo_de_antes,
            )

            self._fila_do_nascimento = (player.identity, *self._fila_do_nascimento)
            if voltar_ao_modo_de_antes(self._daemon, gravou=True, quem=player.identity):
                return
            self._tirar_da_fila(player.identity)
            self._teardown_player(player.identity)
            self._retry_spawn = True
            return
        player.vpad = vpad
        self._assentar(player.identity)
        if not player.a_espera:
            self._start_player_motion_reader(player)
        logger.info(
            "coop_player_added",
            identity=player.identity,
            evdev=player.evdev_path,
            **self._numero_e_indice(player),
            players=self.player_count(),
        )
        from hefesto_dualsense4unix.integrations.virtual_pad import motivo_da_degradacao

        motivo = motivo_da_degradacao(vpad)
        if motivo is not None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                notify_vpad_degradado,
            )

            with contextlib.suppress(Exception):
                notify_vpad_degradado(
                    self._daemon, motivo=motivo, **self._numero_e_indice(player)
                )
        self._materialize_launch_env()
        self._broker_hide_player(player)


    def _calibration_pronta(self, identity: str) -> tuple[bool, bytes | None]:
        if identity.startswith("path:") or self._e_externo(identity):
            return True, None
        cache = calibration_cache(self._daemon)
        hit = cache.get(identity)
        if hit is not None:
            return True, hit
        if identity in self._calib_sem_leitura:
            return True, None
        prazo = self._calib_prazo.get(identity)
        if prazo is None:
            self._schedule_calibration(identity)
            hit = cache.get(identity)
            if hit is not None or identity in self._calib_sem_leitura:
                self._calib_prazo.pop(identity, None)
                return True, hit
            return False, None
        if time.monotonic() < prazo:
            return False, None
        self._calib_prazo.pop(identity, None)
        self._calib_sem_leitura.add(identity)
        logger.warning("coop_calibracao_prazo_estourado", identity=identity)
        return True, None

    def _prefetch_calibration(self, identity: str) -> None:
        if identity.startswith("path:") or self._e_externo(identity):
            return
        if identity in self._calib_sem_leitura or identity in self._calib_prazo:
            return
        if calibration_cache(self._daemon).get(identity) is not None:
            return
        self._schedule_calibration(identity)

    def _schedule_calibration(self, identity: str) -> None:
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_call_nonblocking,
        )

        self._calib_prazo[identity] = time.monotonic() + _CALIB_PRAZO_S
        broker_call_nonblocking(self._daemon, lambda: self._fill_calibration(identity))

    def _fill_calibration(self, identity: str) -> None:
        data: Any = None
        fn = getattr(self._daemon.controller, "read_calibration", None)
        if callable(fn):
            try:
                data = fn(identity)
            except Exception as exc:
                logger.warning(
                    "coop_calibration_read_failed", identity=identity, err=str(exc)
                )
                data = None
        if isinstance(data, bytes) and data:
            calibration_cache(self._daemon)[identity] = data
        else:
            self._calib_sem_leitura.add(identity)

    def _armar_o_relogio_do_de_fora(self, player: _SecondaryPlayer) -> None:
        if not player.externo or player.relogio_do_mudo is not None:
            return
        if player.identity.startswith("path:"):
            return
        self._relogio_tentado_em[player.identity] = time.monotonic()
        from hefesto_dualsense4unix.core.evdev_reader import MotionSensorReader

        try:
            leitor = MotionSensorReader(target_uniq=player.identity)
            if not leitor.start():
                return
        except Exception as exc:
            logger.warning("coop_relogio_do_de_fora_nao_subiu", identity=player.identity,
                           err=str(exc))
            return
        player.relogio_do_mudo = leitor

    def _rearmar_os_relogios_dos_de_fora(self) -> None:
        agora = time.monotonic()
        for player in list(self._players.values()):
            if not player.externo or player.a_espera:
                continue
            relogio = player.relogio_do_mudo
            if relogio is not None:
                surdo = _o_hub_segura_o_no_de_movimento(self._daemon, player.identity)
                if surdo:
                    relogio.esquecer_o_silencio()
                player.relogio_surdo = surdo
                continue
            tentado = self._relogio_tentado_em.get(player.identity)
            if tentado is None or agora - tentado >= _RELOGIO_DO_DE_FORA_TENTA_S:
                self._armar_o_relogio_do_de_fora(player)

    def _parar_o_relogio_do_de_fora(self, player: _SecondaryPlayer) -> None:
        self._relogio_tentado_em.pop(player.identity, None)
        leitor, player.relogio_do_mudo = player.relogio_do_mudo, None
        player.relogio_surdo = False
        if leitor is not None:
            try:
                leitor.stop()
            except Exception as exc:
                logger.warning("coop_relogio_do_de_fora_nao_parou", identity=player.identity,
                               err=str(exc))
        _o_de_fora_calou_ou_voltou(player, None)

    def _start_player_motion_reader(self, player: _SecondaryPlayer) -> None:
        vpad = player.vpad
        if vpad is None:
            return
        identity = player.identity
        if identity.startswith("path:") or self._e_externo(identity):
            return
        hidraw_fn = getattr(self._daemon.controller, "hidraw_path", None)
        if not callable(hidraw_fn):
            return
        from hefesto_dualsense4unix.core.physical_report_reader import (
            PhysicalReportReader,
        )

        def _player_hidraw() -> str | None:
            try:
                path = hidraw_fn(identity)
            except Exception:
                return None
            return path if isinstance(path, str) else None

        from hefesto_dualsense4unix.daemon.subsystems.gamepad import _autoridade_do_jogo
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            make_broker_opener,
        )
        from hefesto_dualsense4unix.integrations.quem_segura_o_pad import (
            quem_le_o_movimento,
        )

        daemon = self._daemon
        reader = PhysicalReportReader(
            path_provider=_player_hidraw,
            vpad=vpad,
            opener=make_broker_opener(daemon),
            jogo_aberto=lambda: _autoridade_do_jogo(daemon),
            pad_lido=quem_le_o_movimento(daemon, vpad),
        )
        reader.start()
        player.motion_reader = reader
        logger.info(
            "coop_motion_reader_spawned",
            identity=identity,
            **self._numero_e_indice(player),
        )


    def _player_hidraw_node(self, identity: str) -> str | None:
        if identity.startswith("path:"):
            return None
        hidraw_fn = getattr(self._daemon.controller, "hidraw_path", None)
        if not callable(hidraw_fn):
            return None
        with contextlib.suppress(Exception):
            node = hidraw_fn(identity)
            return node if isinstance(node, str) and node else None
        return None

    def _broker_hide_player(self, player: _SecondaryPlayer) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import esconder_o_no, vpad_vivo

        if self._e_externo(player.identity) or not vpad_vivo(player.vpad):
            return
        with contextlib.suppress(Exception):
            if self._daemon.is_native_mode():
                return
            node = self._player_hidraw_node(player.identity)
            if node is None:
                return
            from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
                broker_call_nonblocking,
            )

            broker_call_nonblocking(
                self._daemon, lambda: esconder_o_no(self._daemon, node, player.identity))

    def _broker_restore_player(self, identity: str) -> None:
        with contextlib.suppress(Exception):
            node = self._player_hidraw_node(identity)
            if node is None:
                return
            from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
                broker_call_nonblocking,
                broker_client_for,
            )

            client = broker_client_for(self._daemon)
            broker_call_nonblocking(self._daemon, lambda: client.restore(node))

    def _materialize_launch_env(self) -> None:
        if self.a_foto_espera_os_pads:
            return
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.launch_env import (
                armar_rematerializacao,
                materialize_launch_env,
            )

            materialize_launch_env(self._daemon)
            armar_rematerializacao(self._daemon, motivo="borda de jogador de co-op")

    def _armar_sossego_do_launch_env(self, motivo: str) -> None:
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.launch_env import (
                armar_rematerializacao,
            )

            armar_rematerializacao(self._daemon, motivo=motivo)

    def _teardown_player(self, identity: str, *, estacionar: bool = True) -> None:
        player = self._players.pop(identity, None)
        if player is None:
            return
        externo = bool(getattr(player, "externo", False))
        from hefesto_dualsense4unix.integrations import pad_usb

        pad_usb.pad_decidido(identity)
        self._calib_prazo.pop(identity, None)
        self._calib_sem_leitura.discard(identity)
        self._pronto_desde.pop(identity, None)
        self._tirar_da_fila(identity)
        if player.vpad is not None:
            self._quem_joga.esquecer(player.vpad)
        if self._nascendo is not None and self._nascendo[0] == identity:
            self._nascendo[2].descartar()
            self._nascendo = None
        if externo:
            self._soltar_o_esconderijo(identity)
        elif not player.cedido_ao_primario:
            self._broker_restore_player(identity)
        with contextlib.suppress(Exception):
            player.reader.set_grab(False)
        with contextlib.suppress(Exception):
            player.reader.stop()
        if player.motion_reader is not None:
            with contextlib.suppress(Exception):
                player.motion_reader.stop()
            player.motion_reader = None
        self._parar_o_relogio_do_de_fora(player)
        calado = player.cedido_ao_primario
        if calado:
            logger.info("coop_cedido_recolhido_sem_parada", identity=identity)
        elif not externo:
            self._zerar_rumble_do_jogador(identity)
        if getattr(player, "no_p1", False):
            _soltar_o_pad(player.vpad)
        elif player.vpad is not None:
            if calado:
                with contextlib.suppress(Exception):
                    player.vpad.rumble_sink = None  # type: ignore[attr-defined]
            else:
                _soltar_o_pad(player.vpad)
            with contextlib.suppress(Exception):
                _parar_fora_do_tique(player.vpad, estacionar=estacionar)
        self._levantar(identity)
        if not calado:
            self._revert_single_player_led(identity)
        self._materialize_launch_env()
        logger.info("coop_player_removed", identity=identity, players=self.player_count())

    def _zerar_rumble_do_jogador(self, identity: str) -> None:
        if identity.startswith("path:"):
            return
        force = getattr(self._daemon.controller, "force_rumble_stop", None)
        if not callable(force):
            return
        try:
            force(identity)
        except Exception as exc:
            logger.warning(
                "coop_rumble_stop_na_borda_falhou", identity=identity, err=str(exc)
            )


    def _apply_coop_player_leds(self) -> None:
        if not self._players:
            logger.debug("coop_sem_secundario_nao_escreve_player_led")
            if self._camada_coop:
                self._publicar_camada_coop({})
            return
        padroes = self._luzes_dos_dualsense()
        if self._publicar_camada_coop(padroes):
            return
        from hefesto_dualsense4unix.core import sysfs_leds

        nodes = self._os_nos_do_sysfs(sysfs_leds.discover)
        if nodes is None:
            return
        for mac, bits in padroes.items():
            if self._o_led_acendeu(mac, nodes.get(mac), bits):
                self._leds_overridden = True
        self._led_indisponivel &= frozenset(padroes)

    def _luzes_dos_dualsense(self) -> dict[str, tuple[bool, bool, bool, bool, bool]]:
        return {
            mac: player_led_pattern(numero)
            for mac, numero in self.numeros_de_jogador().items()
            if not self._e_externo(mac)
        }

    def _alvos_de_numeracao(self) -> list[tuple[str, int]]:
        alvos: list[tuple[str, int]] = []
        primary = self._primary_identity()
        if primary is not None and not primary.startswith("path:"):
            alvos.append((primary, 1))
        for mac, player in self._players.items():
            if mac.startswith("path:"):
                logger.debug(
                    "coop_player_led_sem_mac",
                    identity=mac,
                    player=player.player_index,
                )
                continue
            alvos.append((mac, player.player_index))
        return alvos

    def numeros_de_jogador(self) -> dict[str, int]:
        return self._numeros_em_duas_passadas()

    def _numero_exibido(self, identity: str, fallback: int, usados: set[int]) -> int:
        numero = self._numero_da_carta(identity)
        if numero is None or numero in usados:
            numero = fallback
        while numero in usados:
            numero += 1
        return numero

    def _numero_da_carta(self, identity: str) -> int | None:
        numero = self._numero_da_lampada(identity)
        return numero if numero is not None else self._numero_ao_sentar(identity)

    def _numero_ao_sentar(self, identity: str) -> int | None:
        vistos = self._nos_vistos[0] if self._nos_vistos is not None else {}
        if identity not in vistos:
            return None
        registry = getattr(self._daemon, "identity_registry", None)
        prever = getattr(registry, "numeros_ao_sentar", None)
        if not callable(prever):
            return None
        primario = self._primary_identity()
        previstos: Any = None
        with contextlib.suppress(Exception):
            previstos = prever([*vistos, *([primario] if primario else [])])
        numero = previstos.get(identity) if isinstance(previstos, dict) else None
        if isinstance(numero, int) and not isinstance(numero, bool) and numero >= 1:
            return numero
        return None

    def _numero_da_lampada(self, identity: str) -> int | None:
        registry = getattr(self._daemon, "identity_registry", None)
        lampada = (
            getattr(registry, "numero_da_lampada", None) if registry is not None else None
        )
        slot_for = getattr(registry, "slot_for", None) if registry is not None else None
        consulta = lampada if callable(lampada) else slot_for
        if callable(consulta):
            with contextlib.suppress(Exception):
                bruto = consulta(identity, assign=False)
                if isinstance(bruto, int) and not isinstance(bruto, bool) and bruto >= 1:
                    return bruto
        return self._numero_do_de_fora(identity)

    def _de_fora_na_mesa(self) -> list[str]:
        if self._nos_vistos is not None:
            return list(self._nos_vistos.de_fora)
        conectados = getattr(
            getattr(self._daemon, "external_registry", None), "snapshot_connected", None
        )
        return sorted(conectados()) if callable(conectados) else []

    def _numero_do_de_fora(self, identity: str) -> int | None:
        if identity not in self._de_fora_na_mesa() and not self._e_externo(identity):
            return None
        registro = getattr(self._daemon, "external_registry", None)
        numero: Any = None
        if registro is not None:
            with contextlib.suppress(Exception):
                numero = registro.numero_ao_sentar(identity)
        if isinstance(numero, int) and not isinstance(numero, bool) and numero >= 1:
            return numero
        return None

    def _na_ordem_da_carta(self, identidades: Iterable[str]) -> list[str]:
        lista = list(identidades)
        sem_numero = float("inf")
        return sorted(
            lista,
            key=lambda mac: (
                n if (n := self._numero_da_carta(mac)) is not None else sem_numero
            ),
        )

    def _pode_nascer_na_ordem(self, player: _SecondaryPlayer) -> bool:
        carta = self._numero_da_carta(player.identity)
        agora = time.monotonic()
        desde = self._pronto_desde.setdefault(player.identity, agora)
        if carta is None:
            return True
        na_frente = [
            outro.identity
            for outro in self._players.values()
            if outro.identity != player.identity
            and outro.vpad is None
            and not outro.cedido_ao_primario
            and outro.reader.grab_state != "failed"
            and (n := self._numero_da_carta(outro.identity)) is not None
            and n < carta
        ]
        if not na_frente:
            self._pronto_desde.pop(player.identity, None)
            return True
        if agora - desde >= ESPERA_PELA_ORDEM_S:
            logger.info(
                "coop_ordem_nao_esperou",
                identity=player.identity,
                carta=carta,
                na_frente=sorted(na_frente),
                esperou_s=round(agora - desde, 2),
            )
            self._pronto_desde.pop(player.identity, None)
            return True
        return False

    def _publicar_camada_coop(
        self, padroes: dict[str, tuple[bool, bool, bool, bool, bool]], *, escrever: bool = True
    ) -> bool:
        ctrl = getattr(self._daemon, "controller", None)
        publicar = getattr(ctrl, "set_coop_outputs", None)
        if not callable(publicar):
            return False
        if padroes == self._camada_coop:
            return True
        from hefesto_dualsense4unix.core.controller import OutputSpec

        try:
            publicar(
                {mac: OutputSpec(player_leds=bits) for mac, bits in padroes.items()}
                or None,
                **({} if escrever else {"escrever": False}),
            )
        except Exception as exc:
            logger.warning("coop_publicar_camada_falhou", err=str(exc))
            return True
        self._camada_coop, self._led_indisponivel = dict(padroes), frozenset()
        self._leds_overridden = bool(padroes)
        return True

    def _profile_player_leds(self) -> tuple[bool, bool, bool, bool, bool] | None:
        ctrl = getattr(self._daemon, "controller", None)
        bits = getattr(getattr(ctrl, "_desired", None), "player_leds", None)
        if bits is None or len(bits) != 5:
            return None
        return (bool(bits[0]), bool(bits[1]), bool(bits[2]), bool(bits[3]), bool(bits[4]))

    def _resolved_player_leds(
        self, mac: str
    ) -> tuple[bool, bool, bool, bool, bool] | None:
        ctrl = getattr(self._daemon, "controller", None)
        reader = getattr(ctrl, "resolved_player_leds_for", None)
        if not callable(reader):
            return self._profile_player_leds()
        try:
            bits = reader(mac)
        except Exception as exc:
            logger.warning(
                "coop_player_led_resolucao_falhou", identity=mac, err=str(exc)
            )
            return None
        if bits is None or len(bits) != 5:
            return None
        return (bool(bits[0]), bool(bits[1]), bool(bits[2]), bool(bits[3]), bool(bits[4]))

    def _revert_single_player_led(self, mac: str) -> None:
        if callable(getattr(getattr(self._daemon, "controller", None),
                            "set_coop_outputs", None)):
            return
        if not self._leds_overridden or mac.startswith("path:"):
            return
        bits = self._resolved_player_leds(mac)
        if bits is None:
            return
        from hefesto_dualsense4unix.core import sysfs_leds

        try:
            node = sysfs_leds.discover().get(mac)
        except Exception:
            node = None
        if node is None or not node.set_players(bits):
            logger.debug("coop_player_led_revert_indisponivel", identity=mac)

    def _revert_player_leds(self) -> None:
        if not self._leds_overridden:
            return
        self._leds_overridden = False
        ctrl = getattr(self._daemon, "controller", None)
        if ctrl is None:
            logger.debug("coop_player_led_revert_sem_padrao")
            return
        if self._camada_coop and self._publicar_camada_coop({}):
            return
        bits = self._profile_player_leds()
        if not callable(getattr(ctrl, "resolved_player_leds_for", None)):
            if bits is None:
                logger.debug("coop_player_led_revert_sem_padrao")
                return
            try:
                ctrl.set_player_leds(bits)
            except Exception as exc:
                logger.warning("coop_player_led_revert_falhou", err=str(exc))
            return
        if bits is not None:
            from hefesto_dualsense4unix.core.controller import OutputSpec

            try:
                ctrl.apply_output_defaults(OutputSpec(player_leds=bits))
            except Exception as exc:
                logger.warning("coop_player_led_revert_falhou", err=str(exc))
        self._reassert_overridden_player_leds(default=bits)

    def _reassert_overridden_player_leds(
        self, default: tuple[bool, bool, bool, bool, bool] | None
    ) -> None:
        ctrl = getattr(self._daemon, "controller", None)
        describe = getattr(ctrl, "describe_controllers", None)
        if not callable(describe):
            return
        try:
            infos = describe()
        except Exception as exc:
            logger.warning("coop_player_led_revert_describe_falhou", err=str(exc))
            return
        pending: list[tuple[str, tuple[bool, bool, bool, bool, bool]]] = []
        for info in infos:
            if not info.get("connected"):
                continue
            uniq = info.get("uniq")
            if not isinstance(uniq, str) or not uniq:
                continue
            bits = self._resolved_player_leds(uniq)
            if bits is None or bits == default:
                continue
            pending.append((uniq, bits))
        if not pending:
            return
        from hefesto_dualsense4unix.core import sysfs_leds

        nodes = self._os_nos_do_sysfs(sysfs_leds.discover)
        if nodes is None:
            return
        for mac, bits in pending:
            node = nodes.get(mac)
            if node is None or not node.set_players(bits):
                logger.debug("coop_player_led_revert_indisponivel", identity=mac)


    def forward_all(self, *, manter: bool = True) -> None:
        if manter:
            self._fio_do_laco = threading.get_ident()
            if self._ordem_pendente:
                self._ordem_pendente = False
                if self.should_be_active():
                    self._corrigir_a_ordem()
            self._recolher_os_cedidos()
            self._andar_a_fila()
            self._promote_pending()
            if not any(player.vpad is not None for player in self._players.values()):
                return
            if a_entrega_acordou(self._daemon):
                return
        with trava_da_entrada(self._daemon):
            store = getattr(self._daemon, "store", None)
            com_modo = alguma_ativacao(store)
            com_filtro = alguma_filtro(store)
            com_curva = alguma_curva(store)
            arranjo_de_movimento = roteador_ativo(store)
            for player in list(self._players.values()):
                if player.vpad is None or player.cedido_ao_primario:
                    continue
                if self._espera(player) and not _o_leitor_ja_ouve(player.reader):
                    continue
                try:
                    leitor_do_mudo = player.motion_reader or _o_relogio_que_ouve(player)
                    _o_de_fora_calou_ou_voltou(player, leitor_do_mudo)
                    if o_pad_da_peca_muda_repousa(player.vpad, leitor_do_mudo):
                        continue
                    snap = player.reader.snapshot()
                    botoes = crus = snap.buttons_pressed
                    do_edge, tocados_do_edge = self._pecas_do_edge(player)
                    if do_edge:
                        botoes = botoes | do_edge
                    botoes = com_os_acionadores(self._daemon, player.identity, botoes, player.vpad)
                    l2, r2 = cortar_pelo_limiar(store, player.identity, snap.l2_raw, snap.r2_raw)
                    lx, ly, rx, ry = snap.lx, snap.ly, snap.rx, snap.ry
                    soltos = self._apertos_vistos_de(player.identity).soltos(
                        leitor=player.reader,
                        pad=player.vpad,
                        pronto_em=getattr(self._daemon, "_input_ready_at", None),
                        apertos=getattr(snap, "apertos", None),
                        apertados=botoes,
                    ) | tocados_do_edge
                    com_o_ps = botoes
                    botoes = sem_o_gesto_do_ps(self._daemon, player.identity, botoes)
                    l2, r2 = sem_o_eixo_do_gesto(
                        self._daemon, player.identity, com_o_ps, (snap.l2_raw, snap.r2_raw), l2, r2
                    )
                    l2, r2 = gatilhos_dos_acionadores(self._daemon, player.identity, l2, r2)
                    gatilhos_crus = (l2, r2) == (snap.l2_raw, snap.r2_raw)
                    botoes, soltos = roubar_o_que_navega(self._daemon, botoes, soltos)
                    botoes, soltos = levar_o_big_picture(
                        self._daemon, player.identity, botoes, soltos
                    )
                    if arranjo_de_movimento is not None:
                        botoes, l2 = aplicar_o_toque(
                            self._daemon,
                            arranjo_de_movimento,
                            uniq=player.identity,
                            botoes=botoes,
                            l2=l2,
                            r2=r2,
                        )
                    if com_filtro:
                        botoes, l2, r2, soltos = filtrar_o_botao(
                            store, player.identity, botoes, l2, r2, soltos,
                            segurados_na_volta(self._daemon, player.identity))
                    if com_curva:
                        lx, ly, rx, ry = moldar_os_analogicos(
                            store, player.identity, lx, ly, rx, ry)
                    if arranjo_de_movimento is not None:
                        lx, ly, rx, ry = aplicar_o_movimento(
                            self._daemon,
                            arranjo_de_movimento,
                            uniq=player.identity,
                            lx=lx,
                            ly=ly,
                            rx=rx,
                            ry=ry,
                            botoes=botoes,
                        )
                    da_mao = botoes
                    troca = remapeamento_da_peca(store, player.identity)
                    if troca:
                        botoes, l2, r2 = traduzir_remapeamento(botoes, l2, r2, troca)
                    if com_modo:
                        tocados = traduzir_remapeamento(soltos, 0, 0, troca)[0] if troca else soltos
                        botoes, l2, r2, tocados = ativar_o_botao(
                            store, player.identity, botoes, l2, r2, tocados,
                            segurados_na_volta(self._daemon, player.identity, troca))
                    if com_curva:
                        lx, ly, rx, ry, l2, r2 = entregar_os_analogicos(
                            store, player.identity, lx, ly, rx, ry, l2, r2)
                    if hasattr(player.vpad, "combinar"):
                        passa = o_que_passa_direto(
                            self._daemon, player.identity, crus, arranjo_de_movimento,
                            gatilhos_crus)
                        soltos = player.vpad.combinar(passa, soltos)
                    player.vpad.forward_analog(
                        lx=lx,
                        ly=ly,
                        rx=rx,
                        ry=ry,
                        l2=l2,
                        r2=r2,
                    )
                    if com_modo:
                        if tocados:
                            player.vpad.forward_buttons(botoes | tocados)
                    elif soltos:
                        com_soltos = da_mao | soltos
                        if troca:
                            com_soltos = traduzir_remapeamento(com_soltos, l2, r2, troca)[0]
                        player.vpad.forward_buttons(com_soltos)
                    player.vpad.forward_buttons(botoes)
                    pump = getattr(player.vpad, "pump_ff", None)
                    if pump is not None:
                        pump()
                except Exception as exc:
                    logger.warning("coop_forward_failed", evdev=player.evdev_path, err=str(exc))


    def _jogo_com_a_autoridade(self) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            _autoridade_do_jogo,
        )

        return _autoridade_do_jogo(self._daemon)

    def _o_prazo_do_lugar_guardado_espera_o_jogo(self) -> None:
        registro = getattr(self._daemon, "identity_registry", None)
        segurar = getattr(registro, "segurar_os_prazos", None)
        if not callable(segurar):
            return
        try:
            segurar(self._jogo_com_a_autoridade())
        except Exception as exc:
            logger.warning("lugar_guardado_sem_a_espera_do_jogo", err=str(exc))

    def _no_fio_do_laco(self) -> bool:
        fio = self._fio_do_laco
        return fio is None or fio == threading.get_ident()

    def _assentar(self, chave: str) -> None:
        if chave != _CHAVE_DO_P1:
            self._acompanhar_o_p1()
        self._levantar(chave)
        self._nascimentos += 1
        self._nascido_em[chave] = self._nascimentos
        if self._jogo_com_a_autoridade():
            lugar = 0
            while lugar in self._mesa_do_jogo:
                lugar += 1
        else:
            self._compactar()
            lugar = len(self._mesa_do_jogo)
        self._mesa_do_jogo[lugar] = chave

    def _levantar(self, chave: str) -> None:
        for lugar, quem in list(self._mesa_do_jogo.items()):
            if quem == chave:
                del self._mesa_do_jogo[lugar]
        self._nascido_em.pop(chave, None)
        if chave != _CHAVE_DO_P1:
            soltar_a_ativacao(self._daemon, chave)

    def _compactar(self) -> None:
        ordem = sorted(
            self._mesa_do_jogo.values(), key=lambda c: self._nascido_em.get(c, 0)
        )
        self._mesa_do_jogo = dict(enumerate(ordem))

    def _acompanhar_o_p1(self) -> None:
        atual = getattr(self._daemon, "_gamepad_device", None)
        if atual is self._vpad_do_p1_visto:
            return
        self._vpad_do_p1_visto = atual
        if atual is None:
            self._levantar(_CHAVE_DO_P1)
        else:
            self._assentar(_CHAVE_DO_P1)

    def _carta_da_chave(self, chave: str) -> int | None:
        if chave != _CHAVE_DO_P1:
            return self._numero_da_carta(chave)
        primario = self._primary_identity()
        if primario is None or primario.startswith("path:"):
            return None
        return self._numero_da_carta(primario)

    def _posto_vago(self, chave: str, autoridade: bool) -> bool:
        if chave != _CHAVE_DO_P1 or not autoridade:
            return False
        primario = self._primary_identity()
        if primario is None or primario.startswith("path:"):
            return False
        return self.o_posto_do_p1_espera(primario)

    def _nascer_na_ordem(self, player: _SecondaryPlayer) -> None:
        if player.no_p1:
            self._emprestar_o_p1(player)
            return
        if not self._no_fio_do_laco():
            self._promote_player(player)
            self._ordem_pendente = True
            return
        if not self._calibration_pronta(player.identity)[0]:
            self._promote_player(player)
            return
        self._corrigir_a_ordem(nascer=player)

    def _corrigir_a_ordem(self, nascer: _SecondaryPlayer | None = None) -> None:
        if not self._no_fio_do_laco():
            self._ordem_pendente = True
            return
        try:
            self._ordenar(nascer)
        except Exception as exc:
            logger.warning("coop_ordem_falhou", err=str(exc))
            if nascer is not None and nascer.vpad is None and (
                self._players.get(nascer.identity) is nascer
            ):
                self._promote_player(nascer)

    def _ordenar(self, nascer: _SecondaryPlayer | None) -> None:
        self._acompanhar_o_p1()
        autoridade = self._jogo_com_a_autoridade()
        if not autoridade:
            self._compactar()
        chaves_novas = [nascer.identity] if nascer is not None else []
        cartas: dict[str, int] = {}
        vago = False
        for lugar, chave in [
            *self._mesa_do_jogo.items(),
            *((None, c) for c in chaves_novas),
        ]:
            carta = self._carta_da_chave(chave) or self._carta_de_quem_espera(chave, lugar)
            if carta is None and lugar is not None and self._posto_vago(chave, autoridade):
                vago = True
                carta = lugar + 1
            elif carta is None:
                if nascer is not None:
                    self._promote_player(nascer)
                return
            cartas[chave] = carta
        recriar, inteira = planejar_a_ordem(
            self._mesa_do_jogo,
            cartas,
            chaves_novas,
            fixos=self.quem_espera_no_lugar() | {_CHAVE_DO_P1} if autoridade else frozenset(),
            compacta=not autoridade,
        )
        if not autoridade:
            recriar = self._com_os_nomes_velhos(recriar, cartas)
        if vago:
            cartas_no_diario = {_rotulo(c): n for c, n in cartas.items() if c != _CHAVE_DO_P1}
        else:
            cartas_no_diario = {_rotulo(c): n for c, n in cartas.items()}
        if not vago and inteira != (not self._p1_espera_o_jogo):
            self._p1_espera_o_jogo = not inteira
            logger.info(
                "coop_ordem_do_p1_espera_o_jogo"
                if not inteira
                else "coop_ordem_do_p1_voltou",
                cartas=cartas_no_diario,
            )
        if recriar:
            assinatura = (tuple(sorted(cartas.items())), tuple(recriar))
            if assinatura == self._ultima_recriacao:
                if not self._ordem_travada:
                    self._ordem_travada = True
                    logger.warning(
                        "coop_ordem_nao_convergiu",
                        recriar=[_rotulo(c) for c in recriar],
                    )
                recriar = []
            else:
                self._ultima_recriacao = assinatura
                logger.info(
                    "coop_ordem_recriada",
                    recriar=[_rotulo(c) for c in recriar],
                    cartas=cartas_no_diario,
                    jogo=autoridade,
                )
                from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                    _recriacao_bloqueada_por_jogo,
                )

                _recriacao_bloqueada_por_jogo(
                    self._daemon,
                    origin="ordem_do_coop",
                    motivo="ordem:" + ",".join(_rotulo(c) for c in recriar),
                )
        elif not chaves_novas:
            self._ultima_recriacao = None
            self._ordem_travada = False
        for chave in recriar:
            self._derrubar_para_renascer(chave)
        for chave in sorted([*recriar, *chaves_novas], key=cartas.__getitem__):
            if chave == _CHAVE_DO_P1:
                self._reerguer_o_p1()
                continue
            jogador = self._players.get(chave)
            if jogador is not None and jogador.vpad is None:
                self._promote_player(jogador)

    def _derrubar_para_renascer(self, chave: str, *, estacionar: bool = True) -> None:
        if chave == _CHAVE_DO_P1:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                stop_gamepad_emulation,
            )

            stop_gamepad_emulation(
                self._daemon, persist=False, release_grab=False, materializar=False,
                estacionar=estacionar,
            )
            self._acompanhar_o_p1()
            return
        jogador = self._players.get(chave)
        if jogador is None or jogador.vpad is None:
            return
        if jogador.motion_reader is not None:
            with contextlib.suppress(Exception):
                jogador.motion_reader.stop()
            jogador.motion_reader = None
        self._zerar_rumble_do_jogador(chave)
        _soltar_o_pad(jogador.vpad)
        with contextlib.suppress(Exception):
            _parar_fora_do_tique(jogador.vpad, estacionar=estacionar)
        jogador.vpad = None
        self._levantar(chave)

    def _reerguer_o_p1(self, motivo: str = "ordem_do_coop") -> None:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            DESFECHOS_EMULACAO_ATIVA,
            reerguer_o_p1,
        )

        desfecho = reerguer_o_p1(self._daemon, motivo=motivo)
        if desfecho not in DESFECHOS_EMULACAO_ATIVA:
            logger.warning("coop_ordem_o_p1_nao_voltou", desfecho=desfecho)
        self._acompanhar_o_p1()


    def disable(self, *, estacionar: bool = True) -> None:
        for key in self._na_ordem_da_carta(self._players):
            self._teardown_player(key, estacionar=estacionar)
        for chave in list(self._esconderijo):
            self._soltar_o_esconderijo(chave)
        self._quem_joga.esquecer()
        self._revert_player_leds()
        self._led_indisponivel = frozenset()
        self._discover_falhou = False

    def desmontar_na_saida_da_frente(self, *, estacionar: bool = True) -> None:
        self._was_active = False
        self._nos_vistos = None
        self._reler_em = None
        self._publicar_a_mesa(None, ativa=False)
        self.disable(estacionar=estacionar)

    @staticmethod
    def esperar_as_descidas() -> None:
        _esperar_as_descidas()

    def _pendurar_a_espera_do_posto(self, ctrl: Any) -> None:
        pendurar = getattr(ctrl, "set_espera_do_posto", None)
        if callable(pendurar):
            pendurar(self.o_posto_do_p1_espera)
        segurar = getattr(ctrl, "set_o_posto_fica_no_jogo", None)
        if callable(segurar):
            segurar(self.o_posto_fica_no_jogo)
        _pendurar_o_de_fora(self, ctrl)
        logger.debug("coop_aviso_de_primario_ligado")

    def o_posto_do_p1_espera(self, uniq: str) -> bool:
        return self._o_lugar_espera(uniq, getattr(self._daemon, "_gamepad_device", None))

    def o_posto_fica_no_jogo(self) -> bool:
        return self._o_co_op_de_pe() and self._jogo_com_a_autoridade()

    def o_lugar_do_jogador_espera(self, uniq: str) -> bool:
        return self._o_lugar_espera(uniq, getattr(self._players.get(uniq), "vpad", None))

    def _o_lugar_espera(self, uniq: str, pad: Any) -> bool:
        if not self._o_co_op_de_pe():
            return False
        if not self._jogo_com_a_autoridade() and not self._quem_joga.segura_ou_nao_se_sabe(pad):
            return False
        registry = getattr(self._daemon, "identity_registry", None)
        pergunta = getattr(registry, "o_lugar_espera", None)
        return callable(pergunta) and bool(pergunta(uniq))

    def _o_co_op_de_pe(self) -> bool:
        if self.should_be_active():
            return True
        cfg = getattr(self._daemon, "config", None)
        return self._was_active and bool(getattr(cfg, "coop_enabled", False))

    @staticmethod
    def _espera(player: Any) -> bool:
        return bool(getattr(player, "a_espera", False))

    def _adiantar_a_passada(self) -> None:
        self._daemon._coop_adiantado = True

    def nasceu_um_no_para_quem_espera(self) -> bool:
        if not self.quem_espera_no_lugar() or not _ha_aviso_de_no():
            return False
        return self._aviso_da_volta.poll()

    def quem_espera_no_lugar(self) -> frozenset[str]:
        return frozenset(m for m, p in self._players.items() if self._espera(p))

    def _arrumar_a_mesa_antes_da_ordem(self) -> None:
        self._recolher_os_cedidos()
        self._soltar_quem_nao_espera_mais()
        self.promover_os_degradados()

    def _soltar_quem_nao_espera_mais(self) -> None:
        for identity in sorted(self.quem_espera_no_lugar()):
            if not self.o_lugar_do_jogador_espera(identity):
                logger.info("coop_lugar_guardado_venceu", identity=identity)
                self._teardown_player(identity)

    def _segura_ou_espera_no_lugar(
        self, player: _SecondaryPlayer, no_de_agora: str | None
    ) -> bool:
        if self._segura_na_troca_de_transporte(player, no_de_agora):
            return True
        return self._o_lugar_espera_no_vpad(player, no_de_agora)

    def _o_lugar_espera_no_vpad(
        self, player: _SecondaryPlayer, no_de_agora: str | None
    ) -> bool:
        if player.a_espera and self._na_fila(player.identity):
            self._retry_spawn = True
            return True
        if player.vpad is None or player.cedido_ao_primario:
            return False
        if no_de_agora is not None and no_de_agora == player.evdev_path and not player.a_espera:
            return False
        if not self.o_lugar_do_jogador_espera(player.identity):
            return False
        if no_de_agora is None and not player.a_espera and player.reader.ouve_o_no(None):
            self._retry_spawn = True
            return True
        if not player.a_espera:
            self._parar_no_lugar(player, no_de_agora)
        if no_de_agora is None:
            self._retry_spawn = True
            return True
        self._reabrir_no_lugar(player, no_de_agora)
        return True

    def _parar_no_lugar(self, player: _SecondaryPlayer, no: str | None = None) -> None:
        player.a_espera = True
        ja_ouve = player.reader.ouve_o_no(Path(no) if no is not None else None)
        if _so_tem_o_caminho(player):
            paradas = [lambda: player.reader.set_grab(False), player.reader.stop]
        elif ja_ouve or player.reader.largou_o_no():
            paradas = []
        else:
            paradas = [lambda: player.reader.request_reopen("espera_no_lugar")]
        if player.motion_reader is not None:
            paradas.append(player.motion_reader.stop)
        for parar in paradas:
            try:
                parar()
            except Exception as exc:
                logger.warning("coop_leitor_nao_parou", identity=player.identity, err=str(exc))
        player.motion_reader = None
        self._parar_o_relogio_do_de_fora(player)
        self._zerar_rumble_do_jogador(player.identity)
        vpad = player.vpad
        if vpad is not None and not ja_ouve:
            try:
                vpad.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=0, r2=0)
                vpad.forward_buttons(frozenset())
            except Exception as exc:
                logger.warning("coop_quadro_neutro_falhou", identity=player.identity,
                               err=str(exc))
        logger.info(
            "coop_player_espera_no_lugar",
            identity=player.identity,
            evdev=player.evdev_path,
            **self._numero_e_indice(player),
        )

    def _reabrir_no_lugar(self, player: _SecondaryPlayer, no: str) -> None:
        if _so_tem_o_caminho(player) or not player.evdev_path:
            from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

            player.reader = EvdevReader(
                device_path=Path(no),
                target_uniq=None if _so_tem_o_caminho(player) else player.identity,
            )
            if not player.reader.start():
                self._tentar_de_novo("coop_player_reader_unavailable", player.identity, no)
                return
        else:
            player.reader.o_no_voltou(Path(no))
        if not player.reader.set_grab(True):
            self._tentar_de_novo("coop_player_grab_refused", player.identity, no)
            if _so_tem_o_caminho(player) or not player.evdev_path:
                player.reader.stop()
            return
        self._recusas_ditas = frozenset(r for r in self._recusas_ditas if r[1] != player.identity)
        logger.info(
            "coop_player_volta_ao_lugar",
            identity=player.identity,
            old=player.evdev_path,
            new=no,
        )
        player.evdev_path = no
        player.a_espera = False
        self._start_player_motion_reader(player)
        self._armar_o_relogio_do_de_fora(player)
        self._broker_hide_player(player)

    def promover_os_degradados(self) -> list[str]:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            REBACKEND_COOLDOWN_SEC,
            _recriacao_bloqueada_por_jogo,
            controller_allows_uhid,
        )
        from hefesto_dualsense4unix.integrations.uhid_gamepad import uhid_available
        from hefesto_dualsense4unix.integrations.virtual_pad import motivo_da_degradacao

        degradados = [
            (mac, motivo)
            for mac, p in self._players.items()
            if p.vpad is not None
            and not p.cedido_ao_primario
            and not self._espera(p)
            and (motivo := motivo_da_degradacao(p.vpad)) is not None
        ]
        renascidos: set[str] = self.__dict__.setdefault("_renasceu_da_promocao", set())
        sem_volta: set[str] = self.__dict__.setdefault("_promocao_sem_volta", set())
        sem_volta &= set(self._players)
        renascidos -= {m for m, p in self._players.items() if p.vpad is not None} - {
            m for m, _ in degradados
        }
        if not degradados or not controller_allows_uhid(self._daemon) or not uhid_available():
            return []
        carimbos: dict[str, float] = self.__dict__.setdefault("_promovido_em", {})
        agora = time.monotonic()
        promovidos: list[str] = []
        for mac, motivo in degradados:
            if mac in renascidos and motivo != "uhid_indisponivel":
                renascidos.discard(mac)
                sem_volta.add(mac)
                logger.info("vpad_promocao_sem_volta", motivo=motivo, identity=mac)
            if mac in sem_volta:
                continue
            if agora - carimbos.get(mac, float("-inf")) < REBACKEND_COOLDOWN_SEC:
                continue
            player = self._players[mac]
            rotulo = f"P{self.numero_para_o_nome(mac, player.player_index)}"
            if _recriacao_bloqueada_por_jogo(
                self._daemon, origin="hotplug", motivo=f"promocao_uhid:{rotulo}"
            ):
                continue
            carimbos[mac] = agora
            logger.info(
                "vpad_promovendo_para_uhid",
                motivo=motivo,
                identity=mac,
                **self._numero_e_indice(player),
            )
            self._teardown_player(mac)
            renascidos.add(mac)
            promovidos.append(mac)
        if promovidos:
            self._retry_spawn = True
        return promovidos


    def _numeros_em_duas_passadas(self) -> dict[str, int]:
        alvos = self._alvos_de_numeracao()
        lampadas = {mac: self._numero_da_lampada(mac) for mac, _fallback in alvos}
        cartas = {
            mac: lampada if lampada is not None else self._numero_ao_sentar(mac)
            for mac, lampada in lampadas.items()
        }
        numeros: dict[str, int] = {}
        usados: set[int] = set()
        acesos = [mac for mac, _fallback in alvos if lampadas[mac] is not None]
        for mac in [*acesos, *(m for m, _fallback in alvos if m not in acesos)]:
            carta = cartas[mac]
            if carta is not None and carta not in usados:
                numeros[mac] = carta
                usados.add(carta)
        for mac, fallback in alvos:
            if mac in numeros:
                continue
            numero = self._assento_guardado(mac)
            if numero is None or numero in usados:
                numero = fallback
            while numero in usados:
                numero += 1
            numeros[mac] = numero
            usados.add(numero)
        return {mac: numeros[mac] for mac, _fallback in alvos}

    def _assento_guardado(self, identity: str) -> int | None:
        registry = getattr(self._daemon, "identity_registry", None)
        slot_for = getattr(registry, "slot_for", None) if registry is not None else None
        if not callable(slot_for):
            return None
        bruto: Any = None
        with contextlib.suppress(Exception):
            bruto = slot_for(identity, assign=False)
        if isinstance(bruto, int) and not isinstance(bruto, bool) and bruto >= 1:
            return bruto
        return None

    def _repintar_se_o_numero_mudou(self) -> None:
        self.publicar_os_numeros(escrever=True)
        self._acender_quem_espera_o_no()


    _nomes_velhos_ditos: list[tuple[int, int]] | None = None

    def _nomes_que_ficaram_para_tras(self, cartas: Mapping[str, int]) -> dict[str, tuple[int, int]]:
        numeros = self.numeros_de_jogador()
        primario = self._primary_identity()
        velhos: dict[str, tuple[int, int]] = {}
        for chave in self._mesa_do_jogo.values():
            if chave not in cartas:
                continue
            if chave == _CHAVE_DO_P1:
                vpad = getattr(self._daemon, "_gamepad_device", None)
                dono = primario
            else:
                jogador = self._players.get(chave)
                if jogador is None or jogador.cedido_ao_primario:
                    continue
                vpad, dono = jogador.vpad, chave
            if vpad is None or dono is None or dono.startswith("path:"):
                continue
            no_nome = identidade_do_vpad(vpad)["vpad_indice"]
            agora = numeros.get(dono)
            if no_nome is not None and agora is not None and no_nome != agora:
                velhos[chave] = (no_nome, agora)
        return velhos

    def _a_mesa_esta_assentada(self) -> bool:
        if not self._sem_lugar_guardado_e_com_os_virtuais():
            self._lampada_atrasada_desde = None
            return False
        return self._a_lampada_alcancou_a_mesa()

    def _sem_lugar_guardado_e_com_os_virtuais(self) -> bool:
        registro = getattr(self._daemon, "identity_registry", None)
        guardados = getattr(registro, "guardados", None)
        conectados = getattr(registro, "snapshot_connected", None)
        if not callable(guardados) or not callable(conectados):
            return True
        try:
            if guardados():
                return False
            na_mesa = len(conectados())
        except Exception:
            return False
        com_virtual = sum(
            1
            for jogador in self._players.values()
            if jogador.vpad is not None and not jogador.cedido_ao_primario
        )
        if (
            getattr(self._daemon, "_gamepad_device", None) is not None
            and self._primary_identity() is not None
        ):
            com_virtual += 1
        return com_virtual >= na_mesa

    _lampada_atrasada_desde: float | None = None

    def _a_lampada_alcancou_a_mesa(self) -> bool:
        defasados = [
            identity
            for identity in self.lugares_no_jogo()
            if (lampada := self._numero_da_lampada(identity)) is not None
            and (mesa := self._assento_guardado(identity)) is not None
            and lampada != mesa
        ]
        if not defasados:
            self._lampada_atrasada_desde = None
            return True
        from hefesto_dualsense4unix.daemon.subsystems.identity import (
            prazo_do_lugar_guardado,
        )

        agora = time.monotonic()
        if self._lampada_atrasada_desde is None:
            self._lampada_atrasada_desde = agora
        return agora - self._lampada_atrasada_desde >= prazo_do_lugar_guardado()

    def lugares_no_jogo(self) -> dict[str, int]:
        lugares: dict[str, int] = {}
        for lugar, chave in sorted(self._mesa_do_jogo.items()):
            identidade = self._primary_identity() if chave == _CHAVE_DO_P1 else chave
            if identidade is not None and not identidade.startswith("path:"):
                lugares.setdefault(identidade, lugar)
        return lugares

    def _com_os_nomes_velhos(self, recriar: list[str], cartas: Mapping[str, int]) -> list[str]:
        if not self._a_mesa_esta_assentada():
            return recriar
        velhos = self._nomes_que_ficaram_para_tras(cartas)
        if not velhos:
            self._nomes_velhos_ditos = None
            return recriar
        piso = min(cartas[chave] for chave in velhos)
        sentados = [chave for _lugar, chave in sorted(self._mesa_do_jogo.items())]
        juntos = [c for c in sentados if c in recriar or cartas.get(c, 0) >= piso]
        nomes = sorted(velhos.values())
        if nomes != self._nomes_velhos_ditos:
            self._nomes_velhos_ditos = nomes
            logger.info("coop_nome_do_virtual_renasce", nomes=nomes, recriados=len(juntos))
        return juntos


    def numero_do_diario(self, identity: str | None, indice: int) -> int:
        if not identity or identity.startswith("path:"):
            return indice
        return self.numero_para_o_nome(identity, indice)

    def numero_do_primario_no_diario(self) -> int:
        return self.numero_do_diario(self._primary_identity(), 1)

    def _numero_e_indice(self, player: _SecondaryPlayer) -> dict[str, int]:
        return {
            "player": self.numero_do_diario(player.identity, player.player_index),
            "indice": player.player_index,
        }


    def publicar_os_numeros(self, *, escrever: bool) -> bool:
        if not self._players:
            return False
        ctrl = getattr(self._daemon, "controller", None)
        if not callable(getattr(ctrl, "set_coop_outputs", None)):
            return False
        padroes = self._luzes_dos_dualsense()
        if padroes == self._camada_coop:
            return False
        from hefesto_dualsense4unix.daemon.battery_journal import mascarar_endereco

        diario = logger.info if escrever else logger.debug
        diario(
            "coop_numero_repintado" if escrever else "coop_numero_republicado",
            numeros={mascarar_endereco(m): n for m, n in self.numeros_de_jogador().items()},
        )
        return self._publicar_camada_coop(padroes, escrever=escrever)


    _apertos_vistos: dict[str, ApertosVistos] | None = None

    def _pecas_do_edge(self, player: _SecondaryPlayer) -> tuple[frozenset[str], frozenset[str]]:
        nada = frozenset[str](), frozenset[str]()
        identidade = getattr(player, "identity", None)
        if getattr(player, "externo", False) or not isinstance(identidade, str):
            return nada
        if identidade.startswith("path:"):
            return nada
        ler = getattr(getattr(self._daemon, "controller", None), "pecas_do_edge_agora", None)
        if not callable(ler):
            return nada
        try:
            return self._apertos_vistos_de(f"edge:{identidade}").das_pecas(
                ler(identidade), player.vpad, getattr(self._daemon, "_input_ready_at", None))
        except Exception:
            return nada

    def _apertos_vistos_de(self, identity: str) -> ApertosVistos:
        if self._apertos_vistos is None:
            self._apertos_vistos = {}
        vistos = self._apertos_vistos.get(identity)
        if vistos is None:
            vistos = self._apertos_vistos[identity] = ApertosVistos()
        return vistos

    _led_indisponivel: frozenset[str] = frozenset()

    def _o_led_acendeu(
        self, mac: str, node: Any, bits: tuple[bool, bool, bool, bool, bool]
    ) -> bool:
        if self._espera(self._players.get(mac)):
            self._led_indisponivel -= {mac}
            return False
        if node is not None and node.set_players(bits):
            self._led_indisponivel -= {mac}
            return True
        if mac not in self._led_indisponivel:
            self._led_indisponivel |= {mac}
            logger.warning("coop_player_led_indisponivel", identity=mac)
        return False

    _discover_falhou = False

    def _os_nos_do_sysfs(
        self, discover: Callable[[], dict[str, Any]]
    ) -> dict[str, Any] | None:
        try:
            nodes = discover()
        except Exception as exc:
            if not self._discover_falhou:
                self._discover_falhou = True
                logger.warning("coop_player_led_discover_falhou", err=str(exc))
            return None
        self._discover_falhou = False
        return nodes

    def _acender_quem_espera_o_no(self) -> None:
        if not self._led_indisponivel or not self._players:
            return
        ctrl = getattr(self._daemon, "controller", None)
        if callable(getattr(ctrl, "set_coop_outputs", None)):
            return
        from hefesto_dualsense4unix.core import sysfs_leds

        nodes = self._os_nos_do_sysfs(sysfs_leds.discover)
        if nodes is None:
            return
        numeros = self.numeros_de_jogador()
        self._led_indisponivel &= frozenset(numeros)
        for mac in sorted(self._led_indisponivel):
            bits = player_led_pattern(numeros[mac])
            if self._o_led_acendeu(mac, nodes.get(mac), bits):
                self._leds_overridden = True

    def _carta_de_quem_espera(self, chave: str, lugar: int | None) -> int | None:
        if lugar is None or chave not in self.quem_espera_no_lugar():
            return None
        if not self._jogo_com_a_autoridade():
            return None
        return lugar + 1


from hefesto_dualsense4unix.core.ativacao_de_botao import (  # noqa: E402
    alguma as alguma_ativacao,
)
from hefesto_dualsense4unix.core.curva_do_analogico import (  # noqa: E402
    alguma as alguma_curva,
)
from hefesto_dualsense4unix.core.filtro_de_botao import (  # noqa: E402
    alguma as alguma_filtro,
)
from hefesto_dualsense4unix.core.remapeamento_de_botao import (  # noqa: E402
    da_peca as remapeamento_da_peca,
)
from hefesto_dualsense4unix.core.remapeamento_de_botao import (  # noqa: E402
    traduzir as traduzir_remapeamento,
)
from hefesto_dualsense4unix.core.roteador_de_movimento import (  # noqa: E402
    ativo as roteador_ativo,
)
from hefesto_dualsense4unix.daemon.subsystems.big_picture import (  # noqa: E402
    levar_o_big_picture,
)
from hefesto_dualsense4unix.daemon.subsystems.gamepad import (  # noqa: E402
    ApertosVistos,
    a_entrega_acordou,
    aplicar_o_movimento,
    aplicar_o_toque,
    ativar_o_botao,
    com_os_acionadores,
    cortar_pelo_limiar,
    entregar_os_analogicos,
    filtrar_o_botao,
    gatilhos_dos_acionadores,
    moldar_os_analogicos,
    o_pad_da_peca_muda_repousa,
    o_que_passa_direto,
    ralos_do_mic,
    segurados_na_volta,
    sem_o_eixo_do_gesto,
    sem_o_gesto_do_ps,
    soltar_a_ativacao,
    trava_da_entrada,
)
from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import (  # noqa: E402
    roubar_o_que_navega,
)


def _numeros_sem_vpad(
    daemon: DaemonProtocol, controllers: Sequence[Mapping[str, object]]
) -> list[int | None]:
    vazio: list[int | None] = [None] * len(controllers)
    nativo = getattr(daemon, "is_native_mode", None)
    if not callable(nativo):
        return vazio
    ligado: Any = None
    with contextlib.suppress(Exception):
        ligado = nativo()
    if ligado is not True:
        return vazio
    registro = getattr(daemon, "identity_registry", None)
    slot_for = getattr(registro, "slot_for", None) if registro is not None else None
    if not callable(slot_for):
        return vazio
    fora: list[int | None] = []
    for ctrl in controllers:
        uniq = ctrl.get("uniq")
        if not bool(ctrl.get("connected")) or not isinstance(uniq, str):
            fora.append(None)
            continue
        bruto: Any = None
        with contextlib.suppress(Exception):
            bruto = slot_for(uniq, assign=False)
        certo = isinstance(bruto, int) and not isinstance(bruto, bool) and bruto > 0
        fora.append(bruto if certo else None)
    return fora


def resolve_player_numbers(
    daemon: DaemonProtocol, controllers: Sequence[Mapping[str, object]]
) -> list[int | None]:
    if getattr(daemon, "_gamepad_device", None) is None:
        return _numeros_sem_vpad(daemon, controllers)
    connected = [bool(c.get("connected")) for c in controllers]
    coop_on = bool(getattr(getattr(daemon, "config", None), "coop_enabled", False))
    manager = getattr(daemon, "_coop_manager", None)
    if not coop_on or manager is None:
        return [1 if ok else None for ok in connected]
    index_by_mac = manager.player_indexes()
    out: list[int | None] = []
    for ctrl, ok in zip(controllers, connected, strict=True):
        uniq = ctrl.get("uniq")
        number = index_by_mac.get(uniq) if ok and isinstance(uniq, str) else None
        out.append(
            number if isinstance(number, int) and not isinstance(number, bool) else None
        )
    return out


def anotar_o_nascimento(daemon: Any, ms: float | None) -> None:
    store = getattr(daemon, "store", None)
    bump = getattr(store, "bump", None)
    if not callable(bump) or ms is None:
        return
    try:
        bump("vpad.nascimentos")
        bump("vpad.nascimento_ms_total", round(ms))
    except Exception as exc:
        logger.debug("vpad_nascimento_nao_contado", err=str(exc))


def descobrir_os_nos() -> NosVistos:
    from hefesto_dualsense4unix.core.evdev_reader import discover_dualsense_evdevs

    fechados: set[str] = set()
    dualsenses = discover_dualsense_evdevs()
    return NosVistos(dualsenses, externos_que_ganham_virtual(fechados), frozenset(fechados))


def externos_que_ganham_virtual(fechados: set[str] | None = None) -> dict[str, EntradaDeFora]:
    from hefesto_dualsense4unix.core.evdev_reader import ESPECIE_EXTERNAL, discover_gamepads

    return os_que_ganham_virtual(discover_gamepads(especie=ESPECIE_EXTERNAL, fechados=fechados))


def os_que_ganham_virtual(vistos: Iterable[Any]) -> dict[str, EntradaDeFora]:
    from hefesto_dualsense4unix.app.actions.external_controllers import ganha_controle_virtual
    from hefesto_dualsense4unix.core.evdev_reader import ESPECIE_EXTERNAL

    de_fora = [gp for gp in vistos if gp.especie == ESPECIE_EXTERNAL]
    ganham = [
        gp
        for gp in de_fora
        if len(gp.identidade) == 12
        and all(c in "0123456789abcdef" for c in gp.identidade)
        and ganha_controle_virtual(gp.como_entrada_de_inventario())
    ]
    nativos = {_par_do_visto(gp) for gp in de_fora if gp not in ganham}
    return {
        gp.identidade: (
            gp.evdev_path,
            gp.hidraw,
            par if (par := _par_do_visto(gp)) not in nativos else None,
        )
        for gp in ganham
    }


def _par_do_visto(gp: Any) -> tuple[int, int] | None:
    textos = (str(gp.vid), str(gp.pid))
    if not all(0 < len(t) <= 4 and all(c in "0123456789abcdefABCDEF" for c in t) for t in textos):
        return None
    vid, pid = (int(t, 16) for t in textos)
    return (vid, pid) if vid and pid else None


def get_coop_manager(daemon: DaemonProtocol) -> CoopManager:
    manager = getattr(daemon, "_coop_manager", None)
    if manager is None:
        manager = CoopManager(daemon)
        daemon._coop_manager = manager
    return manager


def numero_do_nome_do_primario(daemon: Any, fallback: int = 1) -> int:
    manager = getattr(daemon, "_coop_manager", None)
    if not isinstance(manager, CoopManager):
        return fallback
    try:
        identity = manager._primary_identity()
        if identity is None or identity.startswith("path:"):
            return fallback
        return manager.numero_para_o_nome(identity, fallback)
    except Exception as exc:
        logger.debug("numero_do_nome_do_primario_falhou", err=str(exc))
        return fallback


_CHAVE_DO_P1 = "<p1>"


def _so_hex(valor: str) -> str:
    return "".join(ch for ch in valor.lower() if ch in "0123456789abcdef")


def _rotulo(chave: str) -> str:
    return "p1" if chave == _CHAVE_DO_P1 else chave


def _a_mesa_depois(
    mesa: Mapping[int, str],
    recriar: Sequence[str],
    nascer: Sequence[str],
    cartas: Mapping[str, int],
    *,
    compacta: bool,
) -> dict[int, str]:
    restam = {lugar: c for lugar, c in mesa.items() if c not in recriar}
    if compacta:
        restam = dict(enumerate(c for _lugar, c in sorted(restam.items())))
    livre = 0
    for chave in sorted([*recriar, *nascer], key=cartas.__getitem__):
        while livre in restam:
            livre += 1
        restam[livre] = chave
    return dict(sorted(restam.items()))


def _em_ordem(numeros: Sequence[int]) -> bool:
    return all(a <= b for a, b in pairwise(numeros))


def _fora_do_boneco(depois: Mapping[int, str], cartas: Mapping[str, int]) -> int:
    return sum(1 for lugar, chave in depois.items() if lugar != cartas[chave] - 1)


def _a_faixa(
    mesa: Mapping[int, str],
    cartas: Mapping[str, int],
    nascer: Sequence[str],
    fixos: frozenset[str],
    melhor: tuple[int, list[str], bool],
) -> tuple[int, list[str], bool]:
    sentados = [c for _lugar, c in sorted(mesa.items())]
    limites = sorted({*(cartas[c] for c in sentados), *(cartas[c] for c in nascer)})
    for i, piso in enumerate(limites):
        for teto in limites[i:]:
            faixa = [c for c in sentados if piso <= cartas[c] <= teto and c not in fixos]
            depois = _a_mesa_depois(mesa, faixa, nascer, cartas, compacta=False)
            if any(lugar != cartas[c] - 1 for lugar, c in depois.items() if c in faixa):
                continue
            if not _em_ordem([cartas[c] for c in depois.values() if c not in fixos]):
                continue
            fora = _fora_do_boneco(depois, cartas)
            if (fora, len(faixa)) < (melhor[0], len(melhor[1])):
                melhor = (fora, faixa, _em_ordem([cartas[c] for c in depois.values()]))
    return melhor


def planejar_a_ordem(
    mesa: Mapping[int, str],
    cartas: Mapping[str, int],
    nascer: Sequence[str] = (),
    *,
    fixos: frozenset[str] = frozenset(),
    compacta: bool = False,
) -> tuple[list[str], bool]:
    sentados = [c for _lugar, c in sorted(mesa.items())]
    lugar_de = {c: lugar for lugar, c in mesa.items()}
    limites = sorted({*(cartas[c] for c in sentados), *(cartas[c] for c in nascer)})
    candidatos = [max(limites, default=0) + 1, *reversed(limites)]
    melhor: tuple[int, list[str], bool] | None = None
    for t in candidatos:
        recriar = [c for c in sentados if cartas[c] >= t and c not in fixos]
        if melhor is not None and any(
            lugar_de[c] == cartas[c] - 1 for c in recriar if c not in melhor[1]
        ):
            break
        depois = _a_mesa_depois(mesa, recriar, nascer, cartas, compacta=compacta)
        if not _em_ordem([cartas[c] for c in depois.values() if c not in fixos]):
            continue
        fora = _fora_do_boneco(depois, cartas)
        if melhor is None or fora < melhor[0]:
            melhor = (fora, recriar, _em_ordem([cartas[c] for c in depois.values()]))
    if melhor is None:
        return [], False
    if melhor[0] and not compacta:
        melhor = _a_faixa(mesa, cartas, nascer, fixos, melhor)
    return melhor[1], melhor[2]


__all__ = [
    "PEDIDO_DE_RECONECTAR",
    "CoopManager",
    "calibration_cache",
    "descobrir_os_nos",
    "get_coop_manager",
    "numero_do_nome_do_primario",
    "planejar_a_ordem",
    "player_led_pattern",
    "resolve_player_numbers",
]


def _o_relogio_que_ouve(player: Any) -> Any:
    if getattr(player, "relogio_surdo", False):
        return None
    return getattr(player, "relogio_do_mudo", None)


def _o_hub_segura_o_no_de_movimento(daemon: Any, identity: str) -> bool:
    from hefesto_dualsense4unix.core.virtual_motion import REGISTRO, chave_de_sensor

    if chave_de_sensor(identity) in REGISTRO.desligados():
        return True
    garantir = getattr(daemon, "_garantir_sensor_hub", None)
    if not callable(garantir):
        return False
    try:
        grab = getattr(garantir(), "grab_do_movimento", None)
        estado = grab(identity) if callable(grab) else "off"
    except Exception as exc:
        logger.debug("coop_grab_do_movimento_ilegivel", identity=identity, err=str(exc))
        return False
    return estado in ("held", "pending")


def _o_de_fora_calou_ou_voltou(player: Any, leitor: Any) -> None:
    if not getattr(player, "externo", False):
        return
    from hefesto_dualsense4unix.core.physical_report_reader import a_peca_calou

    calou = a_peca_calou(leitor)
    if calou == getattr(player, "calou_pelo_relogio", False):
        return
    pad = getattr(player, "vpad", None)
    if pad is None:
        return
    player.calou_pelo_relogio = calou
    logger.info(
        "coop_de_fora_calou" if calou else "coop_de_fora_voltou",
        identity=getattr(player, "identity", "?"),
    )
    virar = getattr(pad, "soltar_por_mudo" if calou else "voltar_do_mudo", None)
    if not callable(virar):
        return
    try:
        virar()
    except Exception as exc:
        logger.warning("coop_de_fora_repouso_falhou", err=str(exc))


def _soltar_o_pad(vpad: Any) -> None:
    if vpad is None:
        return
    try:
        vpad.forward_buttons(frozenset())
        vpad.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=0, r2=0)
    except Exception as exc:
        logger.warning("coop_quadro_neutro_falhou", err=str(exc))


def ralo_do_p1_de_fora(daemon: Any) -> Callable[[int, int], None] | None:
    manager = getattr(daemon, "_coop_manager", None)
    if not isinstance(manager, CoopManager):
        return None
    player = manager.o_de_fora_no_p1()
    ralo = getattr(player, "ralo_do_p1", None)
    return ralo if callable(ralo) else None


def _parar_fora_do_tique(vpad: Any, estacionar: bool = True) -> None:
    from hefesto_dualsense4unix.integrations.uhid_gamepad import parar_fora_do_tique

    parar_fora_do_tique(vpad, estacionar=estacionar)


def _esperar_as_descidas() -> None:
    from hefesto_dualsense4unix.integrations.uhid_gamepad import esperar_as_descidas

    esperar_as_descidas()


def _so_tem_o_caminho(player: _SecondaryPlayer) -> bool:
    return player.identity.startswith("path:")


def _o_leitor_ja_ouve(leitor: Any) -> bool:
    return bool(leitor.is_available()) and leitor.grab_state == "held"


def _o_lugar_1_guardado(daemon: Any) -> bool:
    pergunta = getattr(getattr(daemon, "identity_registry", None), "o_lugar_1_espera", None)
    if not callable(pergunta):
        return False
    try:
        return bool(pergunta())
    except Exception as exc:
        logger.warning("coop_lugar_guardado_ilegivel", err=str(exc))
        return True


def _quem_senta_no_p1_vago(manager: CoopManager) -> list[str]:
    jogadores = [(m, p) for m, p in manager._players.items() if p.externo]
    sem_pad = [m for m, p in jogadores if p.vpad is None]
    proprio = [m for m, p in jogadores if p.vpad is not None and not manager._espera(p)]
    return manager._na_ordem_da_carta(sem_pad) or manager._na_ordem_da_carta(proprio)


def _assumir_o_p1(player: Any) -> None:
    if player.vpad is None:
        return
    logger.info("coop_externo_assume_o_p1", identity=player.identity)
    try:
        _parar_fora_do_tique(player.vpad)
    except Exception as exc:
        logger.warning("coop_pad_proprio_nao_desceu", identity=player.identity, err=str(exc))
    player.vpad = None


def o_p1_fica_com_o_de_fora(manager: CoopManager) -> bool:
    return manager.o_de_fora_no_p1() is not None and manager.o_posto_fica_no_jogo()


def _o_posto_sem_mac(manager: CoopManager, primary: str | None) -> bool:
    if primary is not None and not primary.startswith("path:"):
        return False
    ctrl = getattr(manager._daemon, "controller", None)
    return bool(getattr(ctrl, "primary_uniq", None)) or not o_p1_fica_com_o_de_fora(manager)


def _largar_o_p1_do_de_fora(manager: CoopManager) -> None:
    de_fora = manager.o_de_fora_no_p1()
    if de_fora is not None and not manager._espera(de_fora):
        manager._devolver_o_p1(de_fora)


def _pendurar_o_de_fora(manager: CoopManager, ctrl: Any) -> None:
    pendurar = getattr(ctrl, "set_o_p1_com_o_de_fora", None)
    if callable(pendurar):
        pendurar(lambda: o_p1_fica_com_o_de_fora(manager))


def o_p1_e_do_de_fora(daemon: Any) -> bool:
    manager = getattr(daemon, "_coop_manager", None)
    if not isinstance(manager, CoopManager):
        return False
    player = manager.o_de_fora_no_p1()
    if player is None or getattr(getattr(daemon, "controller", None), "primary_uniq", None):
        return False
    return player.vpad is not None and player.vpad is getattr(daemon, "_gamepad_device", None)


def _a_mesa_tem_dualsense(manager: CoopManager) -> bool:
    if manager._algum_dualsense_conectado():
        return True
    ctrl = getattr(manager._daemon, "controller", None)
    if callable(getattr(ctrl, "describe_controllers", None)):
        return False
    return any(not p.externo for p in manager._players.values())


def _o_posto_espera_o_mac(manager: CoopManager, primary: str | None) -> bool:
    return _o_posto_sem_mac(manager, primary) and _a_mesa_tem_dualsense(manager)


def pad_do_jogo_de(daemon: Any, uniq: str) -> Any:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    manager = getattr(daemon, "_coop_manager", None)
    if not isinstance(manager, CoopManager):
        return None
    alvo = norm_mac(uniq) or uniq
    for identity, player in list(manager._players.items()):
        if (norm_mac(identity) or identity) != alvo:
            continue
        if player.cedido_ao_primario or player.externo or player.no_p1:
            return None
        return player.vpad
    return None


def o_coop_entrega_a(daemon: Any, uniq: str) -> bool:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    manager = getattr(daemon, "_coop_manager", None)
    if not isinstance(manager, CoopManager):
        return False
    alvo = norm_mac(uniq) or uniq
    for identity, player in list(manager._players.items()):
        if (norm_mac(identity) or identity) == alvo:
            return player.vpad is not None and not (
                player.cedido_ao_primario or manager._espera(player))
    return False
