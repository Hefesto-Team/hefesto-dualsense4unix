from __future__ import annotations

import contextlib
import json
import math
import re
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.linhagem_nintendo import (
    OUI_PRO_DESTE_ENSAIO,
    e_pro_genuino,
)
from hefesto_dualsense4unix.daemon.passos_do_laco import FALHOU, passos_do_daemon
from hefesto_dualsense4unix.daemon.subsystems.identity import (
    CONTROLLERS_FILE_LOCK,
    CONTROLLERS_SCHEMA_VERSION,
    KIND_DUALSENSE,
    KIND_EXTERNAL,
    ORDER_FIELD,
    GravaAFilaAoSoltar,
    RelatorDaGravacao,
    TravaDaFila,
    _read_machine_id,
    merged_order_payload,
    order_entries,
)
from hefesto_dualsense4unix.utils.escrita_inteira import escrever_inteiro
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

logger = get_logger(__name__)

_CONTROLLERS_FILE = "controllers.json"

_MAC_RE = re.compile(
    r"^(?:[0-9a-fA-F]{12}|(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2})$"
)

_SYNTHESIZED_MAC_FIRST_OCTET = "02"

VOLATILE_ABSENCE_LIMIT = 2

LED_MIN_INTERVAL_SEC = 2.0

EXTERNAL_PLAYER_LED_ENABLED = False

NINTENDO_REAL_OUI = OUI_PRO_DESTE_ENSAIO

_IMU_ENABLE_ALLOWED_BUS = "usb"

IMU_ENABLE_MAX_ATTEMPTS = 2
IMU_ENABLE_BACKOFF_SEC = 2.0


def _read_boot_id() -> str | None:
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="utf-8") as fh:
            value = fh.read().strip()
        return value or None
    except OSError:
        return None


def _is_synthesized_mac(key: str) -> bool:
    return key[:2] == _SYNTHESIZED_MAC_FIRST_OCTET


def _present_ranks_of(registry: Any) -> set[int]:
    for nome in ("lugares_da_mesa", "present_ranks"):
        fn = getattr(registry, nome, None)
        if callable(fn):
            with contextlib.suppress(Exception):
                return {int(r) for r in fn()}
    snap = getattr(registry, "snapshot", None)
    if not callable(snap):
        return set()
    mapa: dict[str, int] = {}
    with contextlib.suppress(Exception):
        bruto = snap()
        if isinstance(bruto, dict):
            mapa = {
                str(k): int(v)
                for k, v in bruto.items()
                if isinstance(v, int) and not isinstance(v, bool)
            }
    conectados = getattr(registry, "snapshot_connected", None)
    if callable(conectados):
        with contextlib.suppress(Exception):
            vivos = {str(k) for k in conectados()}
            return {rank for key, rank in mapa.items() if key in vivos}
    return set(mapa.values())


def _session_anchor() -> str | None:
    valor = _read_boot_id()
    if valor:
        return valor
    machine_id = _read_machine_id()
    return f"machine:{machine_id}" if machine_id else None


EXTERNAL_IDENTITY_FIELD = "identity"


def _vid_pid_de(entry: dict[str, Any]) -> tuple[int, int] | None:
    try:
        return int(str(entry["vid"]), 16), int(str(entry["pid"]), 16)
    except (KeyError, TypeError, ValueError):
        return None


def identity_for_entry(entry: dict[str, Any]) -> str:
    pronta = entry.get(EXTERNAL_IDENTITY_FIELD)
    if isinstance(pronta, str) and pronta:
        return pronta

    from hefesto_dualsense4unix.core.evdev_reader import _external_dedup_key
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    bruto_path = entry.get("evdev_path")
    caminho = bruto_path if isinstance(bruto_path, str) else ""
    bruto_uniq = entry.get("uniq")
    uniq = bruto_uniq if isinstance(bruto_uniq, str) else ""
    par = _vid_pid_de(entry)
    if par is None:
        return norm_mac(uniq) or f"path:{caminho}"
    return _external_dedup_key(caminho, uniq, par[0], par[1])


class ExternalIdentityRegistry(GravaAFilaAoSoltar):
    def __init__(self, *, clock: Callable[[], float] | None = None) -> None:
        self._lock = TravaDaFila()
        self._clock: Callable[[], float] = clock or relogio_do_lugar_guardado
        self._guardados: dict[str, float] = {}
        self._soltar_os_dualsense: Callable[[], object] | None = None
        self._prazos_seguros_desde: float | None = None
        self._ordem: dict[str, int] = {}
        self._volatile: set[str] = set()
        self._connected: set[str] = set()
        self._volatile_absences: dict[str, int] = {}
        self._dirty = False
        self._cartorio = RelatorDaGravacao("external_identity_save")
        self._loaded = False
        self._ds_presence: Callable[[], set[int]] | None = None
        self._ds_numeros: Callable[[], set[int]] | None = None
        self._ultimo_piso = 0

    @staticmethod
    def _canonical(uniq: str) -> tuple[str, bool]:
        value = uniq.strip()
        if _MAC_RE.match(value):
            key = value.lower().replace(":", "").replace("-", "")
            return key, not _is_synthesized_mac(key)
        return value, False

    def set_dualsense_presence_provider(
        self, provider: Callable[[], set[int]] | None
    ) -> None:
        with self._lock:
            self._ds_presence = provider

    def set_dualsense_numbers_provider(
        self, provider: Callable[[], set[int]] | None
    ) -> None:
        with self._lock:
            self._ds_numeros = provider

    def set_dualsense_release_provider(
        self, provider: Callable[[], object] | None
    ) -> None:
        with self._lock:
            self._soltar_os_dualsense = provider

    def present_ranks(self) -> set[int]:
        with self._lock:
            return {
                rank
                for key, rank in self._ordem.items()
                if key in self._connected
            }

    def _guardados_locked(self) -> set[str]:
        if not self._guardados:
            return set()
        agora = self._agora_do_prazo_locked()
        return {
            key
            for key, ate in self._guardados.items()
            if ate > agora and key in self._ordem and key not in self._connected
        }

    def _agora_do_prazo_locked(self) -> float:
        seguro = self._prazos_seguros_desde
        return self._clock() if seguro is None else seguro

    def segurar_os_prazos(self, segura: bool) -> None:
        segura = bool(segura)
        with self._lock:
            seguro = self._prazos_seguros_desde
            if segura == (seguro is not None):
                return
            if segura:
                self._prazos_seguros_desde = self._clock()
                return
            assert seguro is not None
            segurado = max(0.0, self._clock() - seguro)
            for key in self._guardados:
                self._guardados[key] += segurado
            self._prazos_seguros_desde = None

    def lugares_da_mesa(self) -> set[int]:
        with self._lock:
            chaves = self._connected | self._guardados_locked()
            return {self._ordem[k] for k in chaves if k in self._ordem}

    def soltar_os_lugares_guardados(self) -> bool:
        with self._lock:
            havia = bool(self._guardados)
            self._guardados.clear()
        if havia:
            logger.info("external_lugares_guardados_soltos", motivo="dualsense")
        return havia

    def _ds_present_ranks(self, reserve: int = 0) -> set[int]:
        prov = self._ds_presence
        brutos: set[int] | None = None
        if prov is not None:
            with contextlib.suppress(Exception):
                brutos = {int(r) for r in prov()}
        with self._lock:
            if reserve and int(reserve) > 0:
                self._ultimo_piso = int(reserve)
            piso = self._ultimo_piso
            meus = set(self._ordem.values())
        if brutos is None:
            brutos = set(range(1, piso + 1))
        return brutos - meus

    def _numeros_dos_dualsense(self) -> set[int]:
        with contextlib.suppress(Exception):
            return {int(n) for n in self._ds_numeros()} if self._ds_numeros is not None else set()
        return set()

    def _numero_locked(self, key: str, ds_presentes: set[int], tomados: set[int]) -> int:
        na_mesa = {k for k in self._connected | self._guardados_locked() if k in self._ordem}
        numero = 0
        for outra in sorted({*na_mesa, key}, key=lambda k: self._ordem.get(k, math.inf)):
            numero = self._posicao_locked(outra, ds_presentes)
            while numero in tomados:
                numero += 1
            if outra == key:
                break
            tomados = {*tomados, numero}
        return numero

    def _posicao_locked(self, key: str, ds_presentes: set[int]) -> int:
        rank = self._ordem.get(key, math.inf)
        antes = sum(
            1
            for outra in self._connected | self._guardados_locked()
            if outra != key and self._ordem.get(outra, rank + 1) < rank
        )
        antes += sum(1 for r in ds_presentes if r <= rank)
        return antes + 1

    def slot_for(
        self, uniq: str | None, *, reserve: int = 0, assign: bool = True
    ) -> int | None:
        if not uniq or not isinstance(uniq, str):
            return None
        key, persistable = self._canonical(uniq)
        if not key:
            return None
        ds_presentes = self._ds_present_ranks(reserve)
        tomados = self._numeros_dos_dualsense()
        with self._lock:
            if key not in self._ordem:
                if not assign:
                    return None
                ocupados = set(self._ordem.values())
                rank = max([*ocupados, int(reserve), 0]) + 1
                self._ordem[key] = rank
                if persistable:
                    self._dirty = True
                else:
                    self._volatile.add(key)
                logger.info(
                    "external_lugar_atribuido",
                    uniq=key,
                    rank=rank,
                    reserva_dualsense=reserve,
                    volatil=not persistable,
                )
            if assign:
                self._connected.add(key)
                self._guardados.pop(key, None)
            return self._numero_locked(key, ds_presentes, tomados)

    def peek(self, uniq: str | None) -> int | None:
        return self.slot_for(uniq, assign=False)

    def numero_ao_sentar(self, uniq: str) -> int:
        key, _persistable = self._canonical(uniq)
        ds_presentes, tomados = self._ds_present_ranks(), self._numeros_dos_dualsense()
        with self._lock:
            return self._numero_locked(key, ds_presentes, tomados)

    def sync_connected(self, uniqs: Iterable[str]) -> None:
        vivos: set[str] = set()
        for uniq in uniqs:
            if not uniq or not isinstance(uniq, str):
                continue
            key, _ = self._canonical(uniq)
            vivos.add(key)
        with self._lock:
            from hefesto_dualsense4unix.daemon.subsystems.identity import (
                prazo_do_lugar_guardado,
            )

            agora = self._agora_do_prazo_locked()
            for key in [k for k, ate in self._guardados.items() if ate <= agora]:
                del self._guardados[key]
                logger.info("external_lugar_guardado_venceu", uniq=key)
            chegou_gente_nova = self._prazos_seguros_desde is None and bool(
                vivos - self._connected - self._guardados_locked()
            )
            if chegou_gente_nova:
                if self._guardados:
                    self._guardados.clear()
                    logger.info("external_lugares_guardados_soltos",
                                motivo="chegou_gente_nova")
            else:
                for key in self._connected - vivos:
                    if key in self._ordem and key not in self._volatile:
                        self._guardados[key] = agora + prazo_do_lugar_guardado()
                        logger.info("external_lugar_guardado", uniq=key)
            for key in vivos:
                self._guardados.pop(key, None)
            self._connected = vivos
            self._prune_volatile_locked(vivos)
            if self._dirty:
                self._save_locked()
            soltar_os_dualsense = self._soltar_os_dualsense
        if chegou_gente_nova and soltar_os_dualsense is not None:
            with contextlib.suppress(Exception):
                soltar_os_dualsense()

    def _prune_volatile_locked(self, vivos: set[str]) -> None:
        for key in list(self._volatile):
            if key in vivos:
                self._volatile_absences.pop(key, None)
                continue
            faltas = self._volatile_absences.get(key, 0) + 1
            if faltas < VOLATILE_ABSENCE_LIMIT:
                self._volatile_absences[key] = faltas
                continue
            self._volatile_absences.pop(key, None)
            self._volatile.discard(key)
            rank = self._ordem.pop(key, None)
            logger.info(
                "external_lugar_volatil_liberado", uniq=key, rank=rank
            )

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._ordem)

    def snapshot_connected(self) -> set[str]:
        with self._lock:
            return set(self._connected)

    def lock_for_renumber(self) -> TravaDaFila:
        return self._lock

    def compact(self, mapping: dict[str, int]) -> None:
        with self._lock:
            changed = False
            for key, novo_rank in mapping.items():
                if key in self._ordem and self._ordem[key] != novo_rank:
                    self._ordem[key] = novo_rank
                    changed = True
            if changed:
                self._dirty = True
                self._save_locked()


    def load(self) -> None:
        with self._lock:
            if self._loaded:
                return
            self._loaded = True
            try:
                with CONTROLLERS_FILE_LOCK:
                    data = ler_a_fila(self._path())
            except ArquivoDaFilaIlegivelError as exc:
                avisar_a_fila_ilegivel(exc, "externos")
                return
            if data is None:
                return
            if data.get("version") != CONTROLLERS_SCHEMA_VERSION:
                logger.info(
                    "external_arquivo_de_schema_antigo_descartado",
                    versao_arquivo=data.get("version"),
                    versao_atual=CONTROLLERS_SCHEMA_VERSION,
                )
                return
            entradas = order_entries(data)
            if not entradas:
                return
            lugares_do_dualsense = {
                rank for _addr, kind, rank in entradas if kind == KIND_DUALSENSE
            }
            usados: set[int] = set()
            descartadas = 0
            for raw_key, kind, raw_rank in entradas:
                if kind != KIND_EXTERNAL:
                    continue
                if raw_rank in lugares_do_dualsense:
                    logger.warning(
                        "controllers_json_colisao_descartada",
                        rank=raw_rank,
                        externo=raw_key,
                    )
                    continue
                key, persistable = self._canonical(raw_key)
                if not persistable:
                    descartadas += 1
                    logger.info(
                        "external_identidade_nao_persistivel_descartada", uniq=key
                    )
                    continue
                if key in self._ordem or raw_rank in usados:
                    continue
                self._ordem[key] = raw_rank
                usados.add(raw_rank)
            if descartadas:
                self._dirty = True
            if self._ordem:
                logger.info(
                    "external_fila_restaurada", ordem=dict(self._ordem)
                )

    @staticmethod
    def _path() -> Path:
        from hefesto_dualsense4unix.utils.xdg_paths import config_dir

        return config_dir(ensure=True) / _CONTROLLERS_FILE

    def _gravar_a_fila(self, ordem: dict[str, int], geracao: int) -> None:
        with CONTROLLERS_FILE_LOCK:
            if geracao < self._geracao_gravada:
                return
            path = self._path()
            data: dict[str, Any] = {}
            existente: Any = None
            loaded = ler_a_fila_para_gravar(path)
            if loaded is not None and loaded.get("version") == CONTROLLERS_SCHEMA_VERSION:
                data = loaded
                existente = loaded
            data["version"] = CONTROLLERS_SCHEMA_VERSION
            data["boot_id"] = _session_anchor()
            data[ORDER_FIELD] = merged_order_payload(existente, KIND_EXTERNAL, ordem)
            escrever_inteiro(path, json.dumps(data, ensure_ascii=False))
            self._geracao_gravada = geracao
            self._cartorio.gravou()
            logger.debug("external_fila_salva", ordem=data[ORDER_FIELD])


class ExternalImuEnabler:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._attempts: dict[str, int] = {}
        self._last_attempt_at: dict[str, float] = {}
        self._done: set[str] = set()

    def tick(self, inventory: Iterable[dict[str, Any]], *, now: float | None = None) -> None:
        from hefesto_dualsense4unix.core.external_leds import enable_imu

        agora = time.monotonic() if now is None else now
        vivos: set[str] = set()
        with self._lock:
            for entry in inventory:
                uniq = entry.get("uniq")
                if not isinstance(uniq, str) or not uniq:
                    continue
                key, persistable = ExternalIdentityRegistry._canonical(uniq)
                if not persistable:
                    continue
                vivos.add(key)
                if key in self._done:
                    continue
                if not e_pro_genuino(
                    uniq=key,
                    nome=str(entry.get("name") or ""),
                    vid=str(entry.get("vid") or ""),
                    pid=str(entry.get("pid") or ""),
                ):
                    continue
                bus = str(entry.get("bus") or "").lower()
                if bus != _IMU_ENABLE_ALLOWED_BUS:
                    continue
                tentativas = self._attempts.get(key, 0)
                if tentativas >= IMU_ENABLE_MAX_ATTEMPTS:
                    continue
                ultima = self._last_attempt_at.get(key)
                if ultima is not None and (agora - ultima) < IMU_ENABLE_BACKOFF_SEC:
                    continue
                hidraw = entry.get("hidraw")
                if not isinstance(hidraw, str) or not hidraw:
                    continue
                self._attempts[key] = tentativas + 1
                self._last_attempt_at[key] = agora
                ok = False
                with contextlib.suppress(Exception):
                    ok = bool(enable_imu(hidraw))
                if ok:
                    self._done.add(key)
                    logger.info(
                        "external_imu_enable_enviado",
                        uniq=key,
                        bus=bus,
                        tentativa=tentativas + 1,
                    )
                else:
                    logger.warning(
                        "external_imu_enable_falhou",
                        uniq=key,
                        bus=bus,
                        tentativa=tentativas + 1,
                    )
            for key in list(self._attempts):
                if key not in vivos:
                    self._attempts.pop(key, None)
                    self._last_attempt_at.pop(key, None)
                    self._done.discard(key)


class ExternalLedSync:
    def __init__(self, daemon: Any, registry: ExternalIdentityRegistry) -> None:
        self._daemon = daemon
        self._registry = registry
        self._wire_presence_providers()
        self._last_value: dict[tuple[str, str], int] = {}
        self._last_write_at: dict[tuple[str, str], float] = {}
        self._last_authority: str | None = None
        self._imu_enabler = ExternalImuEnabler()

    def _wire_presence_providers(self) -> None:
        ds = getattr(self._daemon, "identity_registry", None)
        if ds is None:
            return
        externo = self._registry
        set_ext = getattr(ds, "set_external_presence_provider", None)
        if callable(set_ext):
            with contextlib.suppress(Exception):
                set_ext(externo.lugares_da_mesa)
        soltar = getattr(ds, "set_external_release_provider", None)
        if callable(soltar):
            with contextlib.suppress(Exception):
                soltar(externo.soltar_os_lugares_guardados)
        segurar = getattr(ds, "set_external_hold_provider", None)
        if callable(segurar):
            with contextlib.suppress(Exception):
                segurar(externo.segurar_os_prazos)
        soltar_ds = getattr(ds, "soltar_os_lugares_guardados", None)
        set_soltar_ds = getattr(externo, "set_dualsense_release_provider", None)
        if callable(soltar_ds) and callable(set_soltar_ds):
            with contextlib.suppress(Exception):
                set_soltar_ds(lambda: soltar_ds(motivo="chegou_gente_nova"))
        set_ds = getattr(externo, "set_dualsense_presence_provider", None)
        if callable(set_ds):
            with contextlib.suppress(Exception):
                set_ds(lambda: _present_ranks_of(ds))
        dar_os_numeros = getattr(externo, "set_dualsense_numbers_provider", None)
        if callable(dar_os_numeros):
            dar_os_numeros(lambda: set(ds.numeros_de_jogador(ds.snapshot_connected()).values()))

    def _ds_reserve(self) -> int:
        piso = 0
        registry = getattr(self._daemon, "identity_registry", None)
        snap = getattr(registry, "snapshot", None) if registry is not None else None
        if callable(snap):
            with contextlib.suppress(Exception):
                slots = snap()
                if isinstance(slots, dict) and slots:
                    piso = max(int(v) for v in slots.values())
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager

            coop = get_coop_manager(self._daemon)
            if coop is not None and coop.should_be_active():
                jogadores = int(coop.player_count())
                if jogadores >= 2:
                    piso = max(piso, jogadores)
        return piso


    def _sentado(self, identity: str) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.coop import o_coop_entrega_a

        try:
            return bool(o_coop_entrega_a(self._daemon, identity))
        except Exception:
            return False

    def _display_authority(self) -> str:
        valor = getattr(self._daemon, "display_authority", "unknown")
        return valor if valor in ("game", "daemon", "unknown") else "unknown"

    def _auto_numbers_enabled(self) -> bool:
        registry = getattr(self._daemon, "identity_registry", None)
        if registry is None:
            return True
        return bool(getattr(registry, "auto_numbers_enabled", True))

    def tick(self, *, now: float | None = None) -> None:
        from hefesto_dualsense4unix.core.evdev_reader import (
            discover_external_gamepads,
        )
        from hefesto_dualsense4unix.core.external_leds import (
            apply_player_number,
            hid_instance_for_hidraw,
            read_player_pattern,
        )

        inventory = passos_do_daemon(self._daemon, "led_externo").passo(
            "enumeracao", discover_external_gamepads)
        if inventory is FALHOU:
            return
        agora = time.monotonic() if now is None else now
        reserve = self._ds_reserve()
        identidades = [identity_for_entry(entry) for entry in inventory]
        self._registry.sync_connected(identidades)

        atribuidos: list[tuple[str | None, str | None, int, str]] = []
        for entry, identity in zip(inventory, identidades, strict=True):
            uniq_raw = entry.get("uniq")
            uniq = uniq_raw if isinstance(uniq_raw, str) and uniq_raw else None
            hidraw_raw = entry.get("hidraw")
            hidraw = hidraw_raw if isinstance(hidraw_raw, str) and hidraw_raw else None
            slot = self._registry.slot_for(identity, reserve=reserve)
            if slot is None:
                continue
            atribuidos.append((uniq, hidraw, slot, identity))

        try:
            autoridade = self._display_authority()
            if autoridade == "daemon" and self._last_authority in ("game", "unknown"):
                self._last_value.clear()
                self._last_write_at.clear()
            self._last_authority = autoridade

            acesos = [
                (uniq, hidraw, slot)
                for uniq, hidraw, slot, identity in atribuidos
                if EXTERNAL_PLAYER_LED_ENABLED or self._sentado(identity)
            ]
            if not acesos:
                if self._last_value or self._last_write_at:
                    self._last_value.clear()
                    self._last_write_at.clear()
                return

            if not self._auto_numbers_enabled():
                if self._last_value or self._last_write_at:
                    self._last_value.clear()
                    self._last_write_at.clear()
                return

            vivos: set[tuple[str, str]] = set()
            for uniq, hidraw, slot in acesos:
                if hidraw is None:
                    continue
                key = (uniq or "", hidraw)
                vivos.add(key)
                ja_cacheado = key in self._last_value

                intruso: int | None = None
                if autoridade == "daemon" and ja_cacheado:
                    hid_instance = hid_instance_for_hidraw(hidraw)
                    if hid_instance:
                        padrao = read_player_pattern(hid_instance)
                        if padrao is not None and padrao != slot:
                            intruso = padrao

                if self._last_value.get(key) == slot and intruso is None:
                    continue
                if agora - self._last_write_at.get(key, float("-inf")) < (
                    LED_MIN_INTERVAL_SEC
                ):
                    continue
                self._last_write_at[key] = agora
                escreveu = False
                with contextlib.suppress(Exception):
                    escreveu = bool(apply_player_number(hidraw, slot))
                if escreveu:
                    self._last_value[key] = slot
                    logger.info(
                        "external_led_written", slot=slot, uniq=uniq, hidraw=hidraw
                    )
                    if intruso is not None:
                        logger.info(
                            "external_led_repintado", uniq=uniq, intruso=intruso
                        )
            for key in list(self._last_value):
                if key not in vivos:
                    self._last_value.pop(key, None)
                    self._last_write_at.pop(key, None)
        finally:
            with contextlib.suppress(Exception):
                self._imu_enabler.tick(inventory, now=agora)


from hefesto_dualsense4unix.daemon.subsystems.identity import (  # noqa: E402
    ArquivoDaFilaIlegivelError,
    avisar_a_fila_ilegivel,
    ler_a_fila,
    ler_a_fila_para_gravar,
    relogio_do_lugar_guardado,
)

__all__ = [
    "EXTERNAL_IDENTITY_FIELD",
    "EXTERNAL_PLAYER_LED_ENABLED",
    "IMU_ENABLE_BACKOFF_SEC",
    "IMU_ENABLE_MAX_ATTEMPTS",
    "LED_MIN_INTERVAL_SEC",
    "NINTENDO_REAL_OUI",
    "VOLATILE_ABSENCE_LIMIT",
    "ExternalIdentityRegistry",
    "ExternalImuEnabler",
    "ExternalLedSync",
    "identity_for_entry",
]
