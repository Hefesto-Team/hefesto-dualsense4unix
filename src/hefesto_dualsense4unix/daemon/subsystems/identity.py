from __future__ import annotations

import contextlib
import errno
import functools
import json
import os
import re
import threading
from concurrent.futures import Future
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.numeros_da_sony import PREFIXO_DO_UNIQ_DO_PAD
from hefesto_dualsense4unix.utils.escrita_inteira import (
    correr_fora_do_laco,
    escrever_inteiro,
    gravar_sem_parar_o_laco,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from hefesto_dualsense4unix.core.backend_pydualsense import _DesiredOutput

logger = get_logger(__name__)

_CONTROLLERS_FILE = "controllers.json"

CONTROLLERS_SCHEMA_VERSION = 3

ORDER_FIELD = "order"

KIND_DUALSENSE = "dualsense"
KIND_EXTERNAL = "external"

_MAX_PERSISTED_SLOTS = 16

JANELA_DE_ONDA_SEC = 0.5

JANELA_MESA_ESTAVEL_SEC = 4.0


def prazo_do_lugar_guardado() -> float:
    from hefesto_dualsense4unix.core.backend_pydualsense import PRIMARIO_RESERVA_SEC

    return float(PRIMARIO_RESERVA_SEC)


_MACHINE_ID_PATHS = ("/etc/machine-id", "/var/lib/dbus/machine-id")

_MAC_RE = re.compile(
    r"^(?:[0-9a-fA-F]{12}|(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2})$"
)

_VPAD_MAC_PREFIX = PREFIXO_DO_UNIQ_DO_PAD

FRASE_SEM_CRACHA = (
    "Este controle não tem identificação estável: o Hefesto não vai "
    "lembrar dele no próximo jogo."
)

CONTROLLERS_FILE_LOCK = threading.Lock()


def _read_boot_id() -> str | None:
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="utf-8") as fh:
            value = fh.read().strip()
        return value or None
    except OSError:
        return None


def _read_machine_id() -> str | None:
    for caminho in _MACHINE_ID_PATHS:
        try:
            with open(caminho, encoding="utf-8") as fh:
                bruto = fh.read().strip()
        except OSError:
            continue
        if bruto:
            return bruto
    return None


def order_entries(data: Any) -> list[tuple[str, str, int]]:
    if not isinstance(data, dict):
        return []
    bruto = data.get(ORDER_FIELD)
    if not isinstance(bruto, list):
        return []
    entradas: list[tuple[str, str, int]] = []
    for item in bruto:
        if not isinstance(item, dict):
            continue
        addr = item.get("addr")
        kind = item.get("kind")
        rank = item.get("rank")
        if not isinstance(addr, str) or not addr:
            continue
        if kind not in (KIND_DUALSENSE, KIND_EXTERNAL):
            continue
        if not isinstance(rank, int) or isinstance(rank, bool) or rank < 1:
            continue
        entradas.append((addr, kind, rank))
    entradas.sort(key=lambda e: (e[2], 0 if e[1] == KIND_DUALSENSE else 1, e[0]))
    return entradas


def merged_order_payload(
    existente: Any, kind: str, ranks: dict[str, int]
) -> list[dict[str, Any]]:
    meus = {str(addr): int(rank) for addr, rank in ranks.items()}
    juntos: list[tuple[str, str, int]] = [
        (addr, k, rank)
        for addr, k, rank in order_entries(existente)
        if k != kind and addr not in meus
    ]
    juntos.extend((addr, kind, rank) for addr, rank in meus.items())
    juntos.sort(key=lambda e: (e[2], 0 if e[1] == KIND_DUALSENSE else 1, e[0]))
    return [{"addr": addr, "kind": k, "rank": rank} for addr, k, rank in juntos]


def _session_anchor() -> str | None:
    valor = _read_boot_id()
    if valor:
        return valor
    machine_id = _read_machine_id()
    return f"machine:{machine_id}" if machine_id else None


def motivo_da_falha_de_gravacao(erro: BaseException) -> str:
    tipo = type(erro).__name__
    if isinstance(erro, OSError) and erro.errno:
        nome = errno.errorcode.get(erro.errno, str(erro.errno))
        return f"{tipo} {nome} ({os.strerror(erro.errno)})"
    return tipo


class RelatorDaGravacao:
    def __init__(self, evento: str) -> None:
        self._evento = evento
        self._motivo: str | None = None
        self._trava = threading.Lock()

    @property
    def nao_gravado(self) -> bool:
        return self._motivo is not None

    def falhou(self, erro: BaseException) -> None:
        motivo = motivo_da_falha_de_gravacao(erro)
        with self._trava:
            igual = self._motivo == motivo
            self._motivo = motivo
        if not igual:
            logger.warning(f"{self._evento}_falhou", motivo=motivo)

    def gravou(self) -> None:
        with self._trava:
            antes, self._motivo = self._motivo, None
        if antes is not None:
            logger.info(f"{self._evento}_voltou", motivo_de_antes=antes)


class _MaosDoFio(threading.local):
    def __init__(self) -> None:
        self.travas = 0
        self.depois: list[Callable[[], object]] = []


_MAOS_DO_FIO = _MaosDoFio()


class TravaDaFila:
    def __init__(self) -> None:
        self._trava = threading.RLock()

    def __enter__(self) -> TravaDaFila:
        self._trava.acquire()
        _MAOS_DO_FIO.travas += 1
        return self

    def __exit__(self, *_exc: object) -> None:
        self._trava.release()
        _MAOS_DO_FIO.travas -= 1
        if _MAOS_DO_FIO.travas == 0 and _MAOS_DO_FIO.depois:
            depois, _MAOS_DO_FIO.depois = _MAOS_DO_FIO.depois, []
            for trabalho in depois:
                trabalho()


class GravaAFilaAoSoltar:
    _ordem: dict[str, int]
    _volatile: set[str]
    _dirty: bool
    _cartorio: RelatorDaGravacao
    _geracao_pedida: int = 0
    _geracao_gravada: int = 0

    def _gravar_a_fila(self, ordem: dict[str, int], geracao: int) -> None:
        raise NotImplementedError

    def _save_locked(self) -> None:
        self._dirty = False
        self._geracao_pedida += 1
        geracao = self._geracao_pedida
        ordem = {
            key: rank for key, rank in self._ordem.items() if key not in self._volatile
        }
        _MAOS_DO_FIO.depois.append(lambda: self._gravar_solta(ordem, geracao))

    def _gravar_solta(self, ordem: dict[str, int], geracao: int) -> None:
        try:
            futuro = gravar_sem_parar_o_laco(
                f"controllers:{id(self)}", lambda: self._gravar_a_fila(ordem, geracao)
            )
        except Exception as exc:
            self._nao_gravou(exc)
            return
        if futuro is not None:
            futuro.add_done_callback(self._dizer_a_falha_da_gravacao)

    @property
    def fila_nao_gravada(self) -> bool:
        return self._cartorio.nao_gravado

    def _dizer_a_falha_da_gravacao(self, futuro: Future[None]) -> None:
        erro = futuro.exception()
        if erro is not None:
            self._nao_gravou(erro)

    def _nao_gravou(self, erro: BaseException) -> None:
        self._cartorio.falhou(erro)
        self._dirty = True


class ControllerIdentityRegistry(GravaAFilaAoSoltar):
    def __init__(self, *, clock: Callable[[], float] | None = None) -> None:
        self._lock = TravaDaFila()
        self._clock: Callable[[], float] = clock or relogio_do_lugar_guardado
        self._chegada: dict[str, int] = {}
        self._onda = 0
        self._onda_aberta_em: float | None = None
        self._mesa_mudou_em: float = self._clock()
        self._mesa_congelada = False
        self._ordem: dict[str, int] = {}
        self._volatile: set[str] = set()
        self._connected: set[str] = set()
        self._lampadas: dict[str, int] = {}
        self._guardados: dict[str, float] = {}
        self._voltaram_ao_lugar: set[str] = set()
        self._perderam_o_lugar: set[str] = set()
        self._entrada: dict[str, int] = {}
        self._entradas = 0
        self._entradas_no_ultimo_tique = 0
        self._dirty = False
        self._cartorio = RelatorDaGravacao("identity_save")
        self._loaded = False
        self._vpad_logged: set[str] = set()
        self._cracha_provider: Callable[[str], str | None] | None = None
        self._cracha: dict[str, str] = {}
        self._sem_cracha: set[str] = set()
        self._extra_reserved: Callable[[], set[int]] | None = None
        self._external_present: Callable[[], set[int]] | None = None
        self._soltar_os_externos: Callable[[], object] | None = None
        self._prazos_seguros_desde: float | None = None
        self._segurar_os_externos: Callable[[bool], object] | None = None
        self._auto_colors = True
        self._auto_numbers = True
        self._auto_brightness = 1.0
        self._estilo: str = ""
        self._fabrica: dict[str, Any] = {}
        self._modelos: dict[str, str] = {}
        self._agenda_da_fabrica: Any = None
        self._perguntar_a_fabrica: Callable[[str], Any] | None = None
        self._ao_chegar_o_plastico: Callable[[], object] | None = None


    def configure(
        self,
        *,
        enabled: bool | None = None,
        brightness: float | None = None,
        numbers: bool | None = None,
        estilo: str | None = None,
    ) -> None:
        with self._lock:
            if estilo is not None:
                self._estilo = str(estilo)
            if enabled is not None:
                self._auto_colors = bool(enabled)
            if numbers is not None:
                self._auto_numbers = bool(numbers)
            if brightness is not None:
                self._auto_brightness = max(0.0, min(1.0, float(brightness)))

    @property
    def auto_enabled(self) -> bool:
        with self._lock:
            return self._auto_colors

    @property
    def auto_numbers_enabled(self) -> bool:
        with self._lock:
            return self._auto_numbers

    @property
    def auto_brightness(self) -> float:
        with self._lock:
            return self._auto_brightness


    @staticmethod
    @functools.lru_cache(maxsize=256)
    def _canonical(uniq: str) -> tuple[str, bool]:
        value = uniq.strip()
        if _MAC_RE.match(value):
            return value.lower().replace(":", "").replace("-", ""), True
        return value, False

    def _chave(self, uniq: str) -> tuple[str, bool]:
        key, persistable = self._canonical(uniq)
        if persistable or not key:
            return key, persistable
        with self._lock:
            do_cracha = self._cracha.get(uniq)
        if do_cracha:
            return do_cracha, True
        return key, False

    def resolver_crachas(self, uniqs: Iterable[str]) -> None:
        with self._lock:
            provider = self._cracha_provider
            ja_sabidos = set(self._cracha)
        pendentes: list[str] = []
        for uniq in uniqs:
            if not uniq or not isinstance(uniq, str):
                continue
            _, persistable = self._canonical(uniq)
            if persistable or uniq in ja_sabidos or uniq in pendentes:
                continue
            pendentes.append(uniq)
        for uniq in pendentes:
            achado: str | None = None
            if provider is not None:
                try:
                    achado = provider(uniq)
                except Exception as exc:
                    logger.info("identity_cracha_falhou", uniq=uniq, err=str(exc))
                    achado = None
            key: str | None = None
            if achado and isinstance(achado, str):
                candidata, ok = self._canonical(achado)
                if ok and not candidata.startswith(_VPAD_MAC_PREFIX):
                    key = candidata
                elif achado:
                    logger.warning(
                        "identity_cracha_recusado — o crachá não é um "
                        "endereço de 12 hex de controle real",
                        uniq=uniq,
                    )
            if key is not None:
                with self._lock:
                    self._cracha[uniq] = key
                    self._sem_cracha.discard(uniq)
                logger.info("identity_cracha_resolvido", uniq=uniq, key=key)
                continue
            with self._lock:
                novo = uniq not in self._sem_cracha
                self._sem_cracha.add(uniq)
            if novo:
                logger.warning(
                    "identity_sem_cracha_nao_sera_lembrado",
                    uniq=uniq,
                    frase=FRASE_SEM_CRACHA,
                )

    def _esquecer_cracha_locked(self, uniqs_vivos: set[str]) -> None:
        for uniq in list(self._cracha):
            if uniq not in uniqs_vivos:
                del self._cracha[uniq]
        self._sem_cracha &= uniqs_vivos


    def set_cracha_provider(
        self, provider: Callable[[str], str | None] | None
    ) -> None:
        with self._lock:
            self._cracha_provider = provider

    def set_external_reserve_provider(
        self, provider: Callable[[], set[int]] | None
    ) -> None:
        with self._lock:
            self._extra_reserved = provider

    def set_external_presence_provider(
        self, provider: Callable[[], set[int]] | None
    ) -> None:
        with self._lock:
            self._external_present = provider

    def set_external_release_provider(
        self, provider: Callable[[], object] | None
    ) -> None:
        with self._lock:
            self._soltar_os_externos = provider

    def set_external_hold_provider(
        self, provider: Callable[[bool], object] | None
    ) -> None:
        with self._lock:
            self._segurar_os_externos = provider
            segura = self._prazos_seguros_desde is not None
        if provider is not None and segura:
            with contextlib.suppress(Exception):
                provider(True)

    def slot_for(
        self,
        uniq: str | None,
        *,
        assign: bool = True,
        autoridade_de_presenca: bool = True,
    ) -> int | None:
        return self._sentar(
            uniq, assign, autoridade_de_presenca, self._posicao_locked)

    def _sentar(
        self,
        uniq: str | None,
        assign: bool,
        autoridade_de_presenca: bool,
        numerar: Callable[[str], int | None],
    ) -> int | None:
        if not uniq or not isinstance(uniq, str):
            return None
        key, persistable = self._chave(uniq)
        if not key:
            return None
        if key.startswith(_VPAD_MAC_PREFIX) and persistable:
            with self._lock:
                if key not in self._vpad_logged:
                    self._vpad_logged.add(key)
                    logger.warning("identity_slot_vpad_ignorado", uniq=key)
            return None
        chegou_gente_nova = False
        with self._lock:
            self._avaliar_mesa_locked()
            estreia = key not in self._ordem
            if estreia:
                if not assign:
                    return None
                self._assign_locked(key, persistable)
            if (
                assign
                and key not in self._connected
                and (autoridade_de_presenca or estreia)
            ):
                self._vencer_os_guardados_locked()
                self._quem_perdeu_o_lugar_senta_no_fim_locked(key)
                dono_de_lugar = key in self._guardados_locked()
                self._connected.add(key)
                self._mesa_mexeu_locked()
                self._marcar_chegada_locked(key)
                self._entrou_na_mesa_locked(key)
                self._retomar_o_lugar_locked(key)
                if dono_de_lugar:
                    self._voltaram_ao_lugar.add(key)
                if (
                    not dono_de_lugar
                    and persistable
                    and self._prazos_seguros_desde is None
                ):
                    chegou_gente_nova = True
                    self._quem_chega_novo_refaz_a_mesa_locked()
            numero = numerar(key)
        if chegou_gente_nova:
            self._soltar_os_lugares_dos_externos()
        return numero

    def _assign_locked(self, key: str, persistable: bool) -> int:
        ocupados = set(self._ordem.values())
        prov = self._extra_reserved
        if prov is not None:
            with contextlib.suppress(Exception):
                ocupados |= {int(s) for s in prov()}
        rank = max(ocupados) + 1 if ocupados else 1
        self._ordem[key] = rank
        if persistable:
            self._dirty = True
        else:
            self._volatile.add(key)
        logger.info(
            "identity_lugar_atribuido",
            uniq=key,
            rank=rank,
            volatil=not persistable,
        )
        return rank


    def _mesa_mexeu_locked(self) -> None:
        self._mesa_mudou_em = self._clock()
        self._mesa_congelada = False

    def _onda_de_quem_chega_locked(self) -> int:
        aberta = self._onda_aberta_em
        if aberta is None or self._clock() - aberta >= JANELA_DE_ONDA_SEC:
            return self._onda + 1
        return self._onda

    def _marcar_chegada_locked(self, key: str) -> None:
        if key in self._chegada:
            return
        onda = self._onda_de_quem_chega_locked()
        if onda != self._onda:
            self._onda = onda
            self._onda_aberta_em = self._clock()
        self._chegada[key] = self._onda

    def _ordem_do_momento_locked(
        self, presentes: list[str], chegada: Mapping[str, int] | None = None
    ) -> list[str]:
        ondas = self._chegada if chegada is None else chegada
        return sorted(
            presentes,
            key=lambda k: (ondas.get(k, 0), self._ordem.get(k, 0), k),
        )

    def _avaliar_mesa_locked(self) -> bool:
        if self._mesa_congelada or not self._connected:
            return False
        if self._clock() - self._mesa_mudou_em < JANELA_MESA_ESTAVEL_SEC:
            return False
        self._mesa_congelada = True
        self._congelar_locked()
        return True

    def _congelar_locked(self, na_mesa: list[str] | None = None) -> None:
        presentes = (
            [k for k in self._connected if k in self._ordem]
            if na_mesa is None
            else na_mesa
        )
        if len(presentes) < 2:
            return
        postos = sorted(self._ordem[k] for k in presentes)
        mudou = False
        for key, posto in zip(
            self._ordem_do_momento_locked(presentes), postos, strict=True
        ):
            if self._ordem[key] != posto:
                self._ordem[key] = posto
                mudou = True
        if not mudou:
            return
        self._dirty = True
        logger.info(
            "identity_ordem_do_momento_congelada",
            ordem={k: self._ordem[k] for k in presentes},
        )


    def _guardar_o_lugar_locked(self, key: str) -> None:
        if key not in self._ordem or key in self._volatile:
            return
        prazo = prazo_do_lugar_guardado()
        self._guardados[key] = self._agora_do_prazo_locked() + prazo
        logger.info("lugar_guardado", uniq=key, prazo_s=prazo)

    def _retomar_o_lugar_locked(self, key: str) -> None:
        if self._guardados.pop(key, None) is not None:
            logger.info("lugar_guardado_retomado", uniq=key)

    def _agora_do_prazo_locked(self) -> float:
        seguro = self._prazos_seguros_desde
        return self._clock() if seguro is None else seguro

    def _guardados_locked(self) -> list[str]:
        if not self._guardados:
            return []
        agora = self._agora_do_prazo_locked()
        return [
            key
            for key, ate in self._guardados.items()
            if ate > agora and key in self._ordem and key not in self._connected
        ]

    def _vencer_os_guardados_locked(self) -> None:
        agora = self._agora_do_prazo_locked()
        for key in [k for k, ate in self._guardados.items() if ate <= agora]:
            del self._guardados[key]
            self._perderam_o_lugar.add(key)
            logger.info("lugar_guardado_venceu", uniq=key)

    def _quem_perdeu_o_lugar_senta_no_fim_locked(self, key: str) -> None:
        if key not in self._perderam_o_lugar or key in self._connected:
            return
        self._perderam_o_lugar.discard(key)
        self._chegada.pop(key, None)
        antes = self._ordem.pop(key, None)
        depois = self._assign_locked(key, key not in self._volatile)
        logger.info("quem_perdeu_o_lugar_senta_no_fim", uniq=key, antes=antes, depois=depois)

    def soltar_os_lugares_guardados(self, *, motivo: str = "renumerar") -> bool:
        with self._lock:
            if motivo == "chegou_gente_nova" and self._prazos_seguros_desde is not None:
                return False
            havia = bool(self._guardados)
            self._guardados.clear()
        if havia:
            logger.info("lugares_guardados_soltos", motivo=motivo)
        return self._soltar_os_lugares_dos_externos() or havia

    def _soltar_os_lugares_dos_externos(self) -> bool:
        externos = self._soltar_os_externos
        if externos is None:
            return False
        with contextlib.suppress(Exception):
            return bool(externos())
        return False

    def _entrou_na_mesa_locked(self, key: str) -> None:
        self._entradas += 1
        self._entrada[key] = self._entradas

    def _quem_chega_novo_refaz_a_mesa_locked(self) -> bool:
        if not self._guardados:
            return False
        self._guardados.clear()
        logger.info("lugares_guardados_soltos", motivo="chegou_gente_nova")
        return True

    def guardados(self) -> dict[str, float]:
        with self._lock:
            agora = self._agora_do_prazo_locked()
            return {k: self._guardados[k] - agora for k in self._guardados_locked()}

    def segurar_os_prazos(self, segura: bool) -> None:
        segura = bool(segura)
        with self._lock:
            seguro = self._prazos_seguros_desde
            if segura == (seguro is not None):
                return
            if segura:
                self._prazos_seguros_desde = self._clock()
                logger.info("lugares_guardados_esperam_o_jogo", guardados=len(self._guardados))
            else:
                assert seguro is not None
                segurado = max(0.0, self._clock() - seguro)
                for key in self._guardados:
                    self._guardados[key] += segurado
                self._prazos_seguros_desde = None
                logger.info(
                    "lugares_guardados_voltam_a_correr",
                    segurado_s=round(segurado, 1),
                    guardados=len(self._guardados),
                )
            externos = self._segurar_os_externos
        if externos is not None:
            with contextlib.suppress(Exception):
                externos(segura)

    def _external_present_ranks_locked(self) -> set[int]:
        bruto: set[int] = set()
        for prov in (self._external_present, self._extra_reserved):
            if prov is None:
                continue
            with contextlib.suppress(Exception):
                bruto = {int(s) for s in prov()}
                break
        return bruto - set(self._ordem.values())

    def _numeros_da_mesa_locked(self) -> dict[str, int]:
        return {
            chave: numero
            for chave, numero in self._assentos_locked().items()
            if chave in self._connected
        }

    def _assentos_locked(
        self,
        na_mesa: list[str] | None = None,
        chegada: Mapping[str, int] | None = None,
    ) -> dict[str, int]:
        if na_mesa is None:
            na_mesa = [k for k in self._connected if k in self._ordem]
            na_mesa += self._guardados_locked()
        if not na_mesa:
            return {}
        postos = sorted(self._ordem[k] for k in na_mesa)
        externos = self._external_present_ranks_locked()
        numeros: dict[str, int] = {}
        for posicao, (chave, posto) in enumerate(
            zip(self._ordem_do_momento_locked(na_mesa, chegada), postos, strict=True)
        ):
            numeros[chave] = posicao + sum(1 for r in externos if r < posto) + 1
        return numeros

    def numeros_da_mesa(self) -> dict[str, int]:
        with self._lock:
            self._avaliar_mesa_locked()
            return self._numeros_da_mesa_locked()

    def _numeros_das_lampadas_locked(self) -> dict[str, int]:
        agora = self._numeros_da_mesa_locked()
        for key in [k for k in self._lampadas if k not in agora]:
            del self._lampadas[key]
        if not self._lampadas:
            return agora
        fora = dict(self._lampadas)
        tomados = set(fora.values())
        for key, numero in agora.items():
            if key in fora or numero in tomados:
                continue
            fora[key] = numero
            tomados.add(numero)
        return fora

    def liberar_as_lampadas(self) -> bool:
        with self._lock:
            self._avaliar_mesa_locked()
            agora = self._numeros_da_mesa_locked()
            if agora == self._lampadas:
                return False
            self._lampadas = dict(agora)
        logger.info("lampadas_liberadas", numeros=dict(agora))
        return True

    def numero_da_lampada(
        self,
        uniq: str | None,
        *,
        assign: bool = True,
        autoridade_de_presenca: bool = True,
    ) -> int | None:
        if assign:
            self._sentar(uniq, True, autoridade_de_presenca, lambda _key: None)
        if not uniq or not isinstance(uniq, str):
            return None
        key, persistable = self._chave(uniq)
        if not key or (persistable and key.startswith(_VPAD_MAC_PREFIX)):
            return None
        with self._lock:
            self._avaliar_mesa_locked()
            return self._numeros_das_lampadas_locked().get(key)

    def numeros_de_jogador(self, uniqs: Iterable[str]) -> dict[str, int]:
        pedidos = list(dict.fromkeys(u for u in uniqs if u and isinstance(u, str)))
        acesos = {
            u: n for u in pedidos
            if (n := self.numero_da_lampada(u, assign=False)) is not None
        }
        if pedidos and len(acesos) == len(pedidos):
            return acesos
        return self.numeros_ao_sentar(pedidos)

    def numero_de_jogador(self, uniq: str | None) -> int | None:
        if not uniq or not isinstance(uniq, str):
            return None
        key, _persistable = self._chave(uniq)
        with self._lock:
            mesa = [k for k in self._connected if k != key]
        numero = self.numeros_de_jogador([*mesa, uniq]).get(uniq)
        return numero if numero is not None else self.slot_for(uniq, assign=False)

    def _posicao_locked(self, key: str) -> int | None:
        rank = self._ordem.get(key)
        if rank is None:
            return None
        numero = self._assentos_locked().get(key)
        if numero is not None:
            return numero
        presentes = [k for k in self._connected if k in self._ordem]
        presentes += self._guardados_locked()
        antes = sum(1 for k in presentes if self._ordem[k] < rank)
        antes += sum(1 for r in self._external_present_ranks_locked() if r < rank)
        return antes + 1

    def sync_connected(self, uniqs: Iterable[str]) -> None:
        na_mesa = [u for u in uniqs if u and isinstance(u, str)]
        self.resolver_crachas(na_mesa)
        vivos: list[tuple[str, bool]] = []
        vistos: set[str] = set()
        crus_vivos = set(na_mesa)
        a_perguntar: list[tuple[str, str]] = []
        for uniq in na_mesa:
            key, persistable = self._chave(uniq)
            if not key or key in vistos:
                continue
            if persistable and key.startswith(_VPAD_MAC_PREFIX):
                continue
            vistos.add(key)
            vivos.append((key, persistable))
            if persistable:
                a_perguntar.append((key, uniq))
        with self._lock:
            self._esquecer_cracha_locked(crus_vivos)
            self._avaliar_mesa_locked()
            anteriores = self._connected
            donos_de_lugar = set(self._guardados_locked()) | self._voltaram_ao_lugar
            self._voltaram_ao_lugar = set()
            self._vencer_os_guardados_locked()
            for key in sorted(vistos - anteriores, key=lambda k: (self._ordem.get(k, 0), k)):
                self._quem_perdeu_o_lugar_senta_no_fim_locked(key)
            self._connected = vistos
            if vistos != anteriores:
                self._mesa_mexeu_locked()
            for key in vistos - anteriores:
                self._entrou_na_mesa_locked(key)
            self._vencer_os_guardados_locked()
            chegou_gente_nova = any(
                key not in donos_de_lugar
                and self._entrada.get(key, 0) > self._entradas_no_ultimo_tique
                for key in vistos
            )
            if chegou_gente_nova and self._prazos_seguros_desde is not None:
                chegou_gente_nova = False
            if chegou_gente_nova:
                self._quem_chega_novo_refaz_a_mesa_locked()
            else:
                for key in anteriores - vistos:
                    self._guardar_o_lugar_locked(key)
            for key in vistos:
                self._retomar_o_lugar_locked(key)
            self._entradas_no_ultimo_tique = self._entradas
            for key, persistable in vivos:
                if key not in self._ordem:
                    self._assign_locked(key, persistable)
                if key not in anteriores:
                    self._marcar_chegada_locked(key)
            if self._dirty:
                self._save_locked()
        if chegou_gente_nova:
            self._soltar_os_lugares_dos_externos()
        for key, uniq in a_perguntar:
            self._agendar_a_pergunta_de_fabrica(key, uniq)

    def armar_a_pergunta_de_fabrica(
        self, perguntar: Callable[[str], Any] | None
    ) -> None:
        self._perguntar_a_fabrica = perguntar

    def avisar_quando_o_plastico_chegar(
        self, fn: Callable[[], object] | None
    ) -> None:
        self._ao_chegar_o_plastico = fn

    @property
    def pergunta_de_fabrica_armada(self) -> bool:
        return self._perguntar_a_fabrica is not None

    def _agenda_de_fabrica(self) -> Any:
        agenda = self._agenda_da_fabrica
        if agenda is None:
            from hefesto_dualsense4unix.integrations.cor_do_plastico import (
                AgendaDaPergunta,
            )

            agenda = AgendaDaPergunta()
            self._agenda_da_fabrica = agenda
        return agenda

    def identidade_de_fabrica(self, uniq: str | None) -> Any:
        if not uniq:
            return None
        key, _persistable = self._canonical(uniq)
        with self._lock:
            return self._fabrica.get(key)

    def modelo_de_fabrica(self, uniq: str) -> str:
        key, _persistable = self._canonical(uniq)
        with self._lock:
            return self._modelos.get(key, "")

    def tom_do_plastico(self, uniq: str) -> tuple[int, int, int] | None:
        achado = self.identidade_de_fabrica(uniq)
        if achado is None:
            return None
        from hefesto_dualsense4unix.integrations.cor_do_plastico import tom_da_luz

        return tom_da_luz(getattr(achado, "cor", None))

    def agendar_a_pergunta_de_fabrica(self, uniq: str) -> None:
        key, persistable = self._canonical(uniq)
        if key and persistable:
            self._agendar_a_pergunta_de_fabrica(key, uniq)

    def _agendar_a_pergunta_de_fabrica(self, key: str, uniq: str) -> None:
        perguntar = self._perguntar_a_fabrica
        if perguntar is None:
            return
        with self._lock:
            if key in self._fabrica:
                return
        if not self._agenda_de_fabrica().reservar(key):
            return
        try:
            trabalho = partial(self._perguntar_a_fabrica_agora, perguntar, key, uniq)
            if not correr_fora_do_laco(trabalho):
                threading.Thread(
                    target=trabalho, name=f"fabrica-{key[:6]}", daemon=True).start()
        except Exception:
            from hefesto_dualsense4unix.integrations.cor_do_plastico import (
                IdentidadeDeFabrica,
            )

            self._agenda_de_fabrica().registrar(
                key, IdentidadeDeFabrica(motivo="a thread não nasceu")
            )

    def _perguntar_a_fabrica_agora(
        self, perguntar: Callable[[str], Any], key: str, uniq: str
    ) -> None:
        from hefesto_dualsense4unix.integrations.cor_do_plastico import (
            IdentidadeDeFabrica,
        )

        achado: Any = IdentidadeDeFabrica(motivo="a leitura não devolveu")
        try:
            achado = perguntar(uniq)
        except Exception as erro:
            achado = IdentidadeDeFabrica(
                motivo=f"a leitura levantou {type(erro).__name__}"
            )
        finally:
            modelo = getattr(achado, "modelo", None)
            if modelo:
                with self._lock:
                    self._modelos[key] = modelo
            if getattr(achado, "definitiva", False):
                with self._lock:
                    self._fabrica[key] = achado
                logger.info(
                    "plastico_do_controle_lido",
                    modelo=getattr(getattr(achado, "cor", None), "nome", None),
                )
            self._agenda_de_fabrica().registrar(key, achado)
        aviso = self._ao_chegar_o_plastico
        if aviso is not None and getattr(achado, "definitiva", False):
            from hefesto_dualsense4unix.integrations.cor_do_plastico import tom_da_luz

            if tom_da_luz(getattr(achado, "cor", None)) is not None:
                try:
                    aviso()
                except Exception as erro:
                    logger.warning("plastico_aviso_falhou", err=str(erro))

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._ordem)

    def present_ranks(self) -> set[int]:
        with self._lock:
            return {
                rank
                for key, rank in self._ordem.items()
                if key in self._connected
            }

    def lugares_da_mesa(self) -> set[int]:
        with self._lock:
            chaves = [*self._connected, *self._guardados_locked()]
            return {self._ordem[k] for k in chaves if k in self._ordem}

    def snapshot_connected(self) -> set[str]:
        with self._lock:
            return set(self._connected)

    def lock_for_renumber(self) -> TravaDaFila:
        return self._lock

    def compact(self, mapping: dict[str, int]) -> None:
        self.soltar_os_lugares_guardados()
        with self._lock:
            changed = False
            for key, novo_rank in mapping.items():
                if key in self._ordem and self._ordem[key] != novo_rank:
                    self._ordem[key] = novo_rank
                    changed = True
            if changed:
                self._dirty = True
                self._save_locked()


    def alinhar_gravado_com_a_tela(self) -> bool:
        with self._lock:
            antes = dict(self._ordem)
            self._congelar_locked(
                [k for k in self._connected if k in self._ordem]
                + self._guardados_locked()
            )
            if self._ordem == antes:
                return False
            self._save_locked()
            return True

    def escolha_da_mao(self, ranks: dict[str, int]) -> None:
        with self._lock:
            changed = False
            for key, novo_rank in ranks.items():
                if key in self._ordem and self._ordem[key] != novo_rank:
                    self._ordem[key] = novo_rank
                    changed = True
            presentes = [
                k
                for k in [*self._connected, *self._guardados_locked()]
                if k in self._ordem and k in self._chegada
            ]
            if len(presentes) >= 2:
                ondas = sorted(self._chegada[k] for k in presentes)
                for key, onda in zip(
                    sorted(presentes, key=lambda k: self._ordem[k]),
                    ondas,
                    strict=True,
                ):
                    if self._chegada[key] != onda:
                        self._chegada[key] = onda
                        changed = True
            if not changed:
                return
            logger.info(
                "identity_escolha_da_mao",
                ordem={k: self._ordem[k] for k in presentes},
                chegada={k: self._chegada[k] for k in presentes},
            )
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
                avisar_a_fila_ilegivel(exc, "dualsense")
                return
            if data is None:
                return
            if data.get("version") != CONTROLLERS_SCHEMA_VERSION:
                logger.info(
                    "identity_arquivo_de_schema_antigo_descartado",
                    versao_arquivo=data.get("version"),
                    versao_atual=CONTROLLERS_SCHEMA_VERSION,
                )
                return
            entradas = [
                (addr, rank)
                for addr, kind, rank in order_entries(data)
                if kind == KIND_DUALSENSE
            ]
            if not entradas:
                return
            anchor = _session_anchor()
            if anchor is not None and data.get("boot_id") != anchor:
                logger.info(
                    "identity_slots_restaurados_de_outro_boot",
                    arquivo_boot=data.get("boot_id"),
                )
            usados: set[int] = set()
            for raw_key, raw_rank in entradas:
                key, persistable = self._canonical(raw_key)
                if not persistable or key.startswith(_VPAD_MAC_PREFIX):
                    continue
                if key in self._ordem or raw_rank in usados:
                    continue
                if len(self._ordem) >= _MAX_PERSISTED_SLOTS:
                    logger.warning(
                        "identity_slots_truncados", teto=_MAX_PERSISTED_SLOTS
                    )
                    break
                self._ordem[key] = raw_rank
                usados.add(raw_rank)
            if self._ordem:
                logger.info("identity_fila_restaurada", ordem=dict(self._ordem))

    @staticmethod
    def _path() -> Path:
        from hefesto_dualsense4unix.utils.xdg_paths import config_dir

        return config_dir(ensure=True) / _CONTROLLERS_FILE

    def _gravar_a_fila(self, ordem: dict[str, int], geracao: int) -> None:
        with CONTROLLERS_FILE_LOCK:
            if geracao < self._geracao_gravada:
                return
            path = self._path()
            existente: Any = None
            bruto = ler_a_fila_para_gravar(path)
            if bruto is not None and bruto.get("version") == CONTROLLERS_SCHEMA_VERSION:
                existente = bruto
            payload: dict[str, Any] = {}
            payload["version"] = CONTROLLERS_SCHEMA_VERSION
            payload["boot_id"] = _session_anchor()
            payload[ORDER_FIELD] = merged_order_payload(existente, KIND_DUALSENSE, ordem)
            escrever_inteiro(path, json.dumps(payload, ensure_ascii=False))
            self._geracao_gravada = geracao
            self._cartorio.gravou()
            logger.debug("identity_fila_salva", ordem=payload[ORDER_FIELD])

    def o_lugar_espera(self, uniq: str | None) -> bool:
        if not uniq or not isinstance(uniq, str):
            return False
        key, _persistable = self._chave(uniq)
        if not key:
            return False
        with self._lock:
            if key not in self._ordem:
                return False
            return key in self._connected or key in self._guardados_locked()

    def numeros_ao_sentar(self, uniqs: Iterable[str]) -> dict[str, int]:
        chaves: dict[str, str] = {}
        for uniq in uniqs:
            if not uniq or not isinstance(uniq, str):
                continue
            key, persistable = self._chave(uniq)
            if key and not (persistable and key.startswith(_VPAD_MAC_PREFIX)):
                chaves.setdefault(key, uniq)
        with self._lock:
            sentam = [k for k in chaves if k in self._ordem]
            chegam = [k for k in sentam if k not in self._connected]
            guardados = self._guardados_locked()
            gente_nova = any(k not in guardados for k in chegam)
            if gente_nova and self._prazos_seguros_desde is None:
                guardados = []
            na_mesa = [k for k in self._connected if k in self._ordem]
            na_mesa += [k for k in guardados if k not in chegam]
            na_mesa += chegam
            onda = self._onda_de_quem_chega_locked()
            chegada = {**{k: onda for k in chegam}, **self._chegada}
            vivos = set(self._guardados_locked())
            perderam = [k for k in chegam if k in self._perderam_o_lugar
                        or (k in self._guardados and k not in vivos)]
            fim = max([onda, *chegada.values()]) + 1
            chegada.update({k: fim for k in perderam})
            numeros = self._assentos_locked(na_mesa, chegada)
        return {chaves[k]: numeros[k] for k in sentam if k in numeros}

    def posto_na_fila(self, uniq: str | None) -> int | None:
        if not uniq or not isinstance(uniq, str):
            return None
        key, persistable = self._chave(uniq)
        if not key or (persistable and key.startswith(_VPAD_MAC_PREFIX)):
            return None
        with self._lock:
            return self._ordem.get(key)

    def o_lugar_1_espera(self) -> bool:
        with self._lock:
            guardados = set(self._guardados_locked())
            return any(n == 1 for k, n in self._assentos_locked().items() if k in guardados)


def make_auto_output_provider(
    registry: ControllerIdentityRegistry,
) -> Callable[[str], _DesiredOutput | None]:
    from hefesto_dualsense4unix.core.backend_pydualsense import _DesiredOutput
    from hefesto_dualsense4unix.core.led_control import (
        LedSettings,
        player_led_pattern,
        player_slot_color,
    )
    from hefesto_dualsense4unix.integrations import cor_do_plastico
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import luz_automatica

    registry.armar_a_pergunta_de_fabrica(
        lambda uniq: cor_do_plastico.ler_identidade_pelo_cabo(uniq)
    )

    def provider(uniq: str) -> _DesiredOutput | None:
        slot = registry.numero_da_lampada(uniq, autoridade_de_presenca=False)
        if slot is None:
            return None
        campos: dict[str, Any] = {}
        if registry.auto_enabled:
            cor, fator = luz_automatica(
                registry._estilo, slot, registry.tom_do_plastico(uniq))
            brilho = registry.auto_brightness * fator
            settings = LedSettings(
                lightbar=cor, brightness_level=brilho)
            campos["led"] = settings.apply_brightness(brilho).lightbar
        if registry.auto_numbers_enabled:
            campos["player_leds"] = player_led_pattern(slot)
        if not campos:
            return None
        return _DesiredOutput(**campos)

    def numero_do_slot(uniq: str) -> int | None:
        return registry.numero_da_lampada(uniq, autoridade_de_presenca=False)

    def uniqs_da_mesa() -> list[str]:
        return list(registry.numeros_da_mesa())

    def cor_do_numero(uniq: str) -> tuple[int, int, int] | None:
        slot = registry.numero_da_lampada(uniq, autoridade_de_presenca=False)
        if slot is None or not registry.auto_enabled:
            return None
        brilho = registry.auto_brightness
        return LedSettings(lightbar=player_slot_color(slot)).apply_brightness(
            brilho
        ).lightbar

    provider.chegou = registry.slot_for  # type: ignore[attr-defined]
    provider.numero_do_slot = numero_do_slot  # type: ignore[attr-defined]
    provider.uniqs_da_mesa = uniqs_da_mesa  # type: ignore[attr-defined]
    provider.tom_do_plastico = registry.tom_do_plastico  # type: ignore[attr-defined]
    provider.avisar_quando_a_automatica_mudar = (  # type: ignore[attr-defined]
        registry.avisar_quando_o_plastico_chegar
    )
    provider.cor_do_numero = cor_do_numero  # type: ignore[attr-defined]
    provider.posto_na_fila = registry.posto_na_fila  # type: ignore[attr-defined]
    provider.numeros_ao_sentar = registry.numeros_ao_sentar  # type: ignore[attr-defined]
    return provider


_registry: ControllerIdentityRegistry | None = None
_registry_lock = threading.Lock()


def get_identity_registry() -> ControllerIdentityRegistry:
    global _registry
    with _registry_lock:
        if _registry is None:
            _registry = ControllerIdentityRegistry()
        return _registry


def reset_identity_registry() -> None:
    global _registry
    with _registry_lock:
        _registry = None


def relogio_do_lugar_guardado() -> float:
    from hefesto_dualsense4unix.core.backend_pydualsense import relogio_do_prazo

    return relogio_do_prazo()


SUFIXO_DO_ILEGIVEL = ".ilegivel-"


class ArquivoDaFilaIlegivelError(ValueError):
    def __init__(self, caminho: Path, motivo: str) -> None:
        super().__init__(f"{caminho}: {motivo}")
        self.caminho = caminho
        self.motivo = motivo


def ler_a_fila(caminho: Path) -> dict[str, Any] | None:
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError):
        return None
    except ValueError as exc:
        raise ArquivoDaFilaIlegivelError(caminho, type(exc).__name__) from exc
    except Exception as exc:
        logger.debug("identity_load_falhou", err=str(exc))
        return None
    if not isinstance(bruto, dict):
        raise ArquivoDaFilaIlegivelError(caminho, f"documento {type(bruto).__name__}")
    return bruto


def avisar_a_fila_ilegivel(exc: ArquivoDaFilaIlegivelError, dono: str) -> None:
    logger.warning(
        "identidade_ilegivel", dono=dono, caminho=str(exc.caminho), motivo=exc.motivo
    )


def guardar_a_fila_ilegivel(caminho: Path) -> Path:
    import time

    base = f"{caminho.name}{SUFIXO_DO_ILEGIVEL}{time.strftime('%Y%m%d-%H%M%S')}"
    destino = caminho.with_name(base)
    n = 2
    while destino.exists():
        destino = caminho.with_name(f"{base}-{n}")
        n += 1
    os.replace(caminho, destino)
    logger.warning(
        "identidade_ilegivel_guardado", caminho=str(caminho), guardado_em=str(destino)
    )
    return destino


def ler_a_fila_para_gravar(caminho: Path) -> dict[str, Any] | None:
    try:
        return ler_a_fila(caminho)
    except ArquivoDaFilaIlegivelError as exc:
        try:
            guardar_a_fila_ilegivel(exc.caminho)
        except OSError as erro:
            logger.warning(
                "identidade_ilegivel_nao_guardado",
                caminho=str(exc.caminho),
                err=str(erro),
            )
            raise
        return None


__all__ = [
    "CONTROLLERS_FILE_LOCK",
    "CONTROLLERS_SCHEMA_VERSION",
    "JANELA_DE_ONDA_SEC",
    "JANELA_MESA_ESTAVEL_SEC",
    "KIND_DUALSENSE",
    "KIND_EXTERNAL",
    "ORDER_FIELD",
    "SUFIXO_DO_ILEGIVEL",
    "ArquivoDaFilaIlegivelError",
    "ControllerIdentityRegistry",
    "avisar_a_fila_ilegivel",
    "get_identity_registry",
    "guardar_a_fila_ilegivel",
    "ler_a_fila",
    "ler_a_fila_para_gravar",
    "make_auto_output_provider",
    "merged_order_payload",
    "order_entries",
    "reset_identity_registry",
]
