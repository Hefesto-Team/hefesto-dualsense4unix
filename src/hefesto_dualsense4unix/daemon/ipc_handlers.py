from __future__ import annotations

import asyncio
import contextlib
import functools
import inspect
import json
import os
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import asdict, dataclass, replace
from typing import TYPE_CHECKING, Any, Literal, TypeVar, cast, get_args, get_type_hints

from hefesto_dualsense4unix.core import escritor_cru as _escritor_cru
from hefesto_dualsense4unix.core.numeros_da_sony import VID_SONY_TEXTO
from hefesto_dualsense4unix.core.trigger_effects import build_from_name
from hefesto_dualsense4unix.core.trigger_effects import off as trigger_off
from hefesto_dualsense4unix.daemon.ipc_rumble_policy import (
    apply_rumble_policy,
    uniq_do_alvo_de_output,
)
from hefesto_dualsense4unix.daemon.subsystems import navegacao_interna, recado_do_microfone
from hefesto_dualsense4unix.integrations import sinal_da_barra as _sinal_da_barra
from hefesto_dualsense4unix.integrations.no_do_vpad import (
    NO_DESCONHECIDO,
    no_ainda_vale,
    resolver_no_do_vpad,
)
from hefesto_dualsense4unix.integrations.uinput_mouse import (
    DEFAULT_MOUSE_SPEED,
    DEFAULT_SCROLL_SPEED,
)
from hefesto_dualsense4unix.profiles.schema import (
    MOTOR_PCT_PADRAO,
    RUMBLE_CUSTOM_MULT_MAX,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger


def _config_que_viaja(cfg: object) -> dict[str, Any]:
    fora: dict[str, Any] = {}
    for chave, valor in asdict(cfg).items():  # type: ignore[call-overload]
        try:
            json.dumps(valor)
        except (TypeError, ValueError):
            fora[chave] = "<não viaja por IPC>"
            continue
        fora[chave] = valor
    return fora


def _caminho_publicado(daemon: object) -> str | None:
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        CAMINHO_DUALSENSE,
        normalizar_caminho,
    )

    cfg = getattr(daemon, "config", None)
    if cfg is None:
        return None
    return normalizar_caminho(getattr(cfg, "gamepad_caminho", None)) or CAMINHO_DUALSENSE


def _mascaras_por_aparelho(handlers: object) -> dict[str, str]:
    fora: dict[str, str] = {}
    try:
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            mascara_efetiva,
        )

        daemon_cfg = getattr(getattr(handlers, "daemon", None), "config", None)
        da_sessao = str(getattr(daemon_cfg, "gamepad_flavor", "dualsense"))
        describe = getattr(getattr(handlers, "controller", None),
                           "describe_controllers", None)
        if not callable(describe):
            return fora
        for entrada in describe() or ():
            if not isinstance(entrada, dict) or not entrada.get("connected"):
                continue
            uniq = str(entrada.get("uniq") or "")
            if not uniq:
                continue
            fora[uniq] = str(mascara_efetiva(uniq, da_sessao))
    except Exception:  # pragma: no cover
        return fora
    return fora


if TYPE_CHECKING:
    from hefesto_dualsense4unix.core.controller import IController
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol, GravaOModo
    from hefesto_dualsense4unix.daemon.state_store import StateStore


def _porta_que_grava(origem: str) -> GravaOModo:
    return "ipc" if origem == "manual" else False


def origem_do_pedido(params: dict[str, Any] | None) -> Literal["manual", "profile"]:
    bruto = (params or {}).get("origin")
    if bruto is None:
        return "profile"
    if bruto not in ("manual", "profile"):
        raise ValueError("'origin' precisa ser 'manual' ou 'profile'")
    return cast('Literal["manual", "profile"]', bruto)


_Handler = TypeVar("_Handler", bound=Callable[..., Any])


def diz_se_guardou(handler: _Handler) -> _Handler:
    @functools.wraps(handler)
    async def com_o_guardado(self: Any, params: dict[str, Any]) -> Any:
        from hefesto_dualsense4unix.utils.session import contando_as_falhas_de_gravacao

        with contando_as_falhas_de_gravacao() as falhas:
            resposta = await handler(self, params)
        if isinstance(resposta, dict) and "guardado" not in resposta:
            resposta["guardado"] = not falhas
        return resposta

    return cast(_Handler, com_o_guardado)


logger = get_logger(__name__)

le_so_do_guardado: ContextVar[bool] = ContextVar("hefesto_le_so_do_guardado", default=False)
"""Ligada pelo servidor durante a pergunta do estado: as leituras de ``/sys`` e do HCI respondem
do guardado, e cada uma corre num fio, sem parar o laço."""

_LEITURAS_POR_CHAVE_MAX = 64
_BARRA_E_AR_VALIDADE_S = 0.5
_TETO_DA_LEITURA_FRIA_S = 0.25


def _as_str_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) else None


_LIGHTBAR_READ_TTL_SEC = 1.0

CAMADA_DA_EXTENSAO = "extensao"

_IDENTITY_RENUMBER_LOCK_TIMEOUT_SEC = 5.0

COOP_SEMPRE_LIGADO_MOTIVO = (
    "o co-op local é sempre ligado: cada controle conectado é um jogador. "
    "Para um controle de reserva, deixe-o desconectado."
)


def _pontes_confirmadas_seguro() -> dict[str, Any]:
    try:
        from hefesto_dualsense4unix.profiles import loader as _pl
        from hefesto_dualsense4unix.profiles import manager as _pm

        fn = getattr(_pm, "pontes_confirmadas", None)
        if fn is None:
            return {}
        return dict(fn(_pl.perfis_para_consulta()) or {})
    except Exception:
        return {}


CHAVES_DO_PEDIDO_DO_ESTADO = ("entradas", "saude", "contadores")


def _o_pedido_do_estado(params: dict[str, Any]) -> dict[str, bool]:
    pedido = {}
    for chave in CHAVES_DO_PEDIDO_DO_ESTADO:
        valor = params.get(chave, True)
        if not isinstance(valor, bool):
            raise ValueError(f"daemon.state_full: '{chave}' precisa ser boolean")
        pedido[chave] = valor
    return pedido


class _LeituraForaDoLaco:
    def __init__(self, ler: Callable[..., Any], vazio: Any, validade_s: float | None) -> None:
        self._ler = ler
        self._vazio = vazio
        self._validade_s = validade_s
        self._valor = vazio
        self._chave: tuple[Any, ...] | None = None
        self._lido_em: float | None = None
        self._esquecimentos = 0
        self._corrida: asyncio.Task[None] | None = None

    def _vale(self, chave: tuple[Any, ...]) -> bool:
        if self._lido_em is None or chave != self._chave:
            return False
        return self._validade_s is None or time.monotonic() - self._lido_em < self._validade_s

    def _disparar(self, chave: tuple[Any, ...]) -> None:
        if self._corrida is None:
            with contextlib.suppress(RuntimeError):
                self._corrida = asyncio.get_running_loop().create_task(self._correr(chave))

    async def _correr(self, chave: tuple[Any, ...]) -> None:
        esquecimentos = self._esquecimentos
        try:
            valor = await asyncio.to_thread(self._ler, *chave)
        except Exception as exc:
            leitor = getattr(self._ler, "__name__", type(self._ler).__name__)
            logger.warning("leitura_fora_do_laco_falhou", leitor=leitor, err=str(exc))
            valor = self._valor if chave == self._chave else self._vazio
        finally:
            self._corrida = None
        self._valor = valor
        self._chave = chave
        self._lido_em = time.monotonic() if esquecimentos == self._esquecimentos else None

    def agora(self, *chave: Any) -> Any:
        if not self._vale(chave):
            self._disparar(chave)
        return self._valor

    def e_de(self, *chave: Any) -> bool:
        return chave == self._chave

    def lendo(self) -> bool:
        return self._corrida is not None

    def ja_leu(self) -> bool:
        return self._lido_em is not None

    def esquecer(self) -> None:
        self._lido_em = None
        self._esquecimentos += 1

    async def sem_leitura_correndo(self) -> None:
        while self._corrida is not None:
            await asyncio.shield(self._corrida)

    async def em_dia(self, *chave: Any) -> Any:
        await self.sem_leitura_correndo()
        self._disparar(chave)
        if self._corrida is not None:
            await asyncio.shield(self._corrida)
        return self._valor

    async def de_novo(self) -> None:
        await self.em_dia(*(self._chave or ()))


def _o_marker_do_disco() -> tuple[int, int] | None:
    from hefesto_dualsense4unix.daemon.launch_env import read_last_run_marker

    return read_last_run_marker()


def _o_que_nao_entrou_neste_jogo(
    wm_class: str, wm_name: str, exe_basename: str
) -> list[dict[str, str]]:
    from hefesto_dualsense4unix.profiles.loader import load_all_profiles
    from hefesto_dualsense4unix.profiles.porque_nao_entrou import (
        frase_do_perfil_que_nao_entrou,
        perfis_que_nao_entraram,
    )

    info = {"wm_class": wm_class, "wm_name": wm_name, "exe_basename": exe_basename}
    return [
        {"nome": a.nome, "frase": frase_do_perfil_que_nao_entrou(a)}
        for a in perfis_que_nao_entraram(info, load_all_profiles())
        if a.e_regra_deste_jogo
    ]


class _RenumberAuthorityChangedError(Exception):
    ...


class _NumeroAlvoAusenteError(Exception):
    ...


class _NumeroForaDaMesaError(Exception):
    def __init__(self, maximo: int) -> None:
        super().__init__(f"numero fora da mesa (max={maximo})")
        self.maximo = maximo


_WRAPPER_MARKER_TTL_SEC = 2.0

_PONTES_CONFIRMADAS_TTL_SEC = 5.0

_MOTORES_DO_PERFIL_TTL_SEC = 1.0

_OSK_DISPONIVEL_TTL_SEC = 10.0


_HID_DEVICES_DIR = "/sys/bus/hid/devices"

_HID_ORFAO_BUS = "0005"

_HID_ORFAO_VID = VID_SONY_TEXTO.upper()

_HID_ORFAOS_TTL_SEC = 2.0

_NO_DO_VPAD_TTL_SEC = 2.0


def _e_dualsense_por_bluetooth(id_do_device: str) -> bool:
    partes = id_do_device.split(":")
    if len(partes) < 3:
        return False
    return partes[0] == _HID_ORFAO_BUS and partes[1].upper() == _HID_ORFAO_VID


def dualsense_sem_driver(devices_dir: str | None = None) -> list[str]:
    alvo = devices_dir if devices_dir is not None else _HID_DEVICES_DIR
    try:
        entradas = sorted(os.listdir(alvo))
    except OSError:
        return []
    achados: list[str] = []
    for id_do_device in entradas:
        if os.path.exists(os.path.join(alvo, id_do_device, "driver")):
            continue
        if _e_dualsense_por_bluetooth(id_do_device):
            achados.append(id_do_device)
    return achados


def _visto_ha_s(vp: Any) -> dict[str, float]:
    cru = getattr(vp, "visto_ha_s", None)
    if not isinstance(cru, dict):
        return {}
    return {
        str(k): float(v)
        for k, v in cru.items()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    }


def _audio_do_jogo_amostra(vp: Any) -> dict[str, int] | None:
    cru = getattr(vp, "audio_do_jogo_amostra", None)
    if not isinstance(cru, dict):
        return None
    return {
        str(k): int(v)
        for k, v in cru.items()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    }


def _par_de_motores(cru: Any) -> list[int] | None:
    if not isinstance(cru, tuple) or len(cru) != 2:
        return None
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in cru):
        return None
    return [int(cru[0]), int(cru[1])]


def _contador_do_vpad(vp: Any, nome: str) -> int:
    valor = getattr(vp, nome, 0)
    if isinstance(valor, bool) or not isinstance(valor, int):
        return 0
    return valor


def _idade_ou_none(cru: Any) -> float | None:
    if isinstance(cru, bool) or not isinstance(cru, (int, float)):
        return None
    return float(cru)


def _jack_do_vpad(vp: Any) -> dict[str, bool] | None:
    cru = getattr(vp, "jack", None)
    if not isinstance(cru, dict):
        return None
    return {
        str(k): bool(v) for k, v in cru.items() if isinstance(v, bool)
    }


def _bateria_do_vpad(vp: Any) -> dict[str, Any] | None:
    cru = getattr(vp, "bateria_anunciada", None)
    if not isinstance(cru, tuple) or len(cru) != 2:
        return None
    pct, carregando = cru
    if pct is not None and (isinstance(pct, bool) or not isinstance(pct, int)):
        return None
    if not isinstance(carregando, bool):
        return None
    return {"pct": pct, "carregando": carregando}


def _amostra_de_descarte(cru: Any) -> dict[str, int] | None:
    if not isinstance(cru, tuple) or len(cru) != 5:
        return None
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in cru):
        return None
    nomes = ("flag0", "flag1", "flag2", "weak", "strong")
    return dict(zip(nomes, (int(v) for v in cru), strict=True))


def _anel_de_vibracao(cru: Any) -> list[dict[str, Any]] | None:
    if not isinstance(cru, list):
        return None
    nomes = ("ha_s", "flag0", "flag1", "flag2", "weak", "strong", "ramo")
    itens: list[dict[str, Any]] = []
    for entrada in cru:
        if not isinstance(entrada, tuple) or len(entrada) != 7:
            return None
        *numeros, ramo = entrada
        if not isinstance(ramo, str):
            return None
        if not all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in numeros
        ):
            return None
        itens.append(dict(zip(nomes, (*numeros, ramo), strict=True)))
    return itens


def _report_estranho(cru: Any) -> dict[str, int] | None:
    if not isinstance(cru, tuple) or len(cru) != 2:
        return None
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in cru):
        return None
    return {"report_id": int(cru[0]), "tamanho": int(cru[1])}


def _norm_uniq(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    normalized = norm_mac(value)
    if normalized is None or len(normalized) != 12:
        return None
    return normalized


def _rgb_or_none(value: Any) -> tuple[int, int, int] | None:
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        return None
    try:
        return (int(value[0]), int(value[1]), int(value[2]))
    except (TypeError, ValueError):
        return None


def _numero_de_exibicao(entry: dict[str, Any]) -> int:
    slot = entry.get("player_slot")
    if isinstance(slot, int) and not isinstance(slot, bool):
        return slot
    indice = entry.get("index")
    if isinstance(indice, int) and not isinstance(indice, bool):
        return indice + 1
    return 1


def controles_bt_frageis(controllers: Any, *, native_mode: bool) -> list[int]:
    if not native_mode or not isinstance(controllers, list):
        return []
    numeros: list[int] = []
    for entry in controllers:
        if not isinstance(entry, dict):
            continue
        if not entry.get("connected"):
            continue
        transporte = entry.get("transport")
        if not isinstance(transporte, str) or transporte.lower() != "bt":
            continue
        numero = _numero_de_exibicao(entry)
        if numero not in numeros:
            numeros.append(numero)
    return sorted(numeros)


def _steam_hidraw_holders() -> dict[str, list[int]]:
    from hefesto_dualsense4unix.core.escritor_cru import holders_de_hidraw

    return holders_de_hidraw()


def _external_inventory(
    dualsense_count: int = 0,
    slot_resolver: Callable[[str | None], int | None] | None = None,
) -> list[dict[str, Any]]:
    from hefesto_dualsense4unix.core.evdev_reader import discover_external_gamepads
    from hefesto_dualsense4unix.daemon.subsystems.external_identity import (
        EXTERNAL_IDENTITY_FIELD,
        identity_for_entry,
    )

    inventory = discover_external_gamepads()
    holders: dict[str, list[int]] = {}
    with contextlib.suppress(Exception):
        holders = _steam_hidraw_holders()
    for entry in inventory:
        hidraw = entry.get("hidraw")
        if holders and isinstance(hidraw, str) and hidraw in holders:
            entry["holders"] = {"steam_pids": holders[hidraw]}
        identity = identity_for_entry(entry)
        entry[EXTERNAL_IDENTITY_FIELD] = identity
        slot: int | None = None
        if slot_resolver is not None:
            with contextlib.suppress(Exception):
                raw = slot_resolver(identity)
                if isinstance(raw, int) and not isinstance(raw, bool):
                    slot = raw
        entry["player_slot"] = slot
    return inventory


def _alcance_do_toque(daemon: Any) -> str:
    nativo = bool(daemon is not None and getattr(daemon, "is_native_mode", bool)())
    steam_input = bool(getattr(daemon, "_steam_input_excecao", False))
    return "hidraw" if nativo or steam_input else "vpad"


class IpcHandlersMixin:
    controller: IController
    store: StateStore
    profile_manager: Any
    daemon: DaemonProtocol

    _lightbar_read_cache: (
        dict[str, tuple[float, tuple[int, int, int] | None, bool]] | None
    ) = None

    _wrapper_first_seen: tuple[int, float] | None = None

    _hid_orfaos_cache: tuple[float, list[str]] | None = None

    _leituras_por_chave: dict[tuple[str, Any], _LeituraForaDoLaco] | None = None

    _insumos_do_orcamento: Any = None

    _no_do_vpad_cache: (
        dict[tuple[str, str], tuple[float, tuple[int, ...] | None, dict[str, Any]]] | None
    ) = None

    _launch_arm_task: Any = None

    @functools.cached_property
    def _pontes_lidas(self) -> _LeituraForaDoLaco:
        return _LeituraForaDoLaco(_pontes_confirmadas_seguro, {}, _PONTES_CONFIRMADAS_TTL_SEC)

    @functools.cached_property
    def _marker_lido(self) -> _LeituraForaDoLaco:
        return _LeituraForaDoLaco(_o_marker_do_disco, None, _WRAPPER_MARKER_TTL_SEC)

    @functools.cached_property
    def _perfil_mudo_lido(self) -> _LeituraForaDoLaco:
        return _LeituraForaDoLaco(_o_que_nao_entrou_neste_jogo, [], None)

    @functools.cached_property
    def _motores_lidos(self) -> _LeituraForaDoLaco:
        return _LeituraForaDoLaco(self._ler_os_motores, {}, _MOTORES_DO_PERFIL_TTL_SEC)

    @functools.cached_property
    def _osk_lido(self) -> _LeituraForaDoLaco:
        return _LeituraForaDoLaco(self._ler_o_osk, False, _OSK_DISPONIVEL_TTL_SEC)

    def _leitura_de(
        self, familia: str, chave: Any, ler: Callable[..., Any], vazio: Any, validade_s: float
    ) -> _LeituraForaDoLaco:
        mapa = self._leituras_por_chave
        if mapa is None:
            mapa = self._leituras_por_chave = {}
        leitura = mapa.get((familia, chave))
        if leitura is None:
            if len(mapa) >= _LEITURAS_POR_CHAVE_MAX:
                for velha in [k for k, v in mapa.items() if not v.lendo()]:
                    del mapa[velha]
            leitura = mapa[(familia, chave)] = _LeituraForaDoLaco(ler, vazio, validade_s)
        return leitura

    async def _primeira_leitura(self, leitura: _LeituraForaDoLaco, *chave: Any) -> None:
        prazo = time.monotonic() + _TETO_DA_LEITURA_FRIA_S
        while not (leitura.e_de(*chave) and leitura.ja_leu()):
            leitura.agora(*chave)
            restante = prazo - time.monotonic()
            if restante <= 0:
                return
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(leitura.sem_leitura_correndo(), timeout=restante)

    def _nos_da_barra_de(self, entries: list[dict[str, Any]]) -> list[Any]:
        mapa = getattr(self.controller, "_sysfs", None)
        escrito = getattr(self.controller, "_sysfs_written", None)
        if not isinstance(mapa, dict) or not isinstance(escrito, dict):
            return []
        nos = {
            u: n for k, n in list(mapa.items())
            if (u := _norm_uniq(k)) is not None and n is not None
        }
        escritos = {
            u for k, raw in list(escrito.items())
            if (u := _norm_uniq(k)) is not None and _rgb_or_none(raw) is not None
        }
        uniqs = {e["uniq"] for e in entries if isinstance(e.get("uniq"), str)}
        return [nos[u] for u in uniqs if u in nos and u in escritos]

    async def _esperar_as_leituras_frias(self, entries: list[dict[str, Any]]) -> None:
        if not le_so_do_guardado.get():
            return
        pedidos = [self._primeira_leitura(self._sem_driver_lido)]
        no_radio = self._uniqs_no_radio(entries)
        if no_radio:
            pedidos.append(
                self._primeira_leitura(self._adaptadores_lidos, tuple(sorted(set(no_radio))))
            )
        pedidos.extend(
            self._primeira_leitura(self._a_barra_guardada(no))
            for no in self._nos_da_barra_de(entries)
        )
        await asyncio.gather(*pedidos, return_exceptions=True)

    async def _esperar_os_nos_frios(self, vpads: list[tuple[int, Any, Any, str | None]]) -> None:
        if not le_so_do_guardado.get():
            return
        from hefesto_dualsense4unix.daemon.subsystems.coop import identidade_do_vpad

        pedidos = []
        for _numero, vp, _leitor, _uniq in vpads:
            identidade = identidade_do_vpad(vp)
            leitura = self._o_no_guardado(identidade["vpad_uniq"], identidade["vpad_nome"])
            if leitura is not None:
                pedidos.append(self._primeira_leitura(leitura))
        await asyncio.gather(*pedidos, return_exceptions=True)

    async def _esperar_o_orcamento_frio(self, result: dict[str, Any]) -> None:
        if not le_so_do_guardado.get() or self._insumos_do_orcamento is None:
            return
        chave = self._chave_do_orcamento(self._insumos_do_orcamento[0])
        await self._primeira_leitura(self._orcamento_lido, chave)
        if "radio_ar" in result:
            result["radio_ar"] = dict(self._orcamento_lido.agora(chave))

    def _o_no_guardado(self, uniq: str | None, nome: str | None) -> _LeituraForaDoLaco | None:
        chave = ((uniq or "").strip().casefold(), (nome or "").strip())
        if chave == ("", ""):
            return None
        return self._leitura_de(
            "no_do_vpad",
            chave,
            lambda: self._ler_o_no_do_vpad(uniq, nome),
            dict(NO_DESCONHECIDO),
            _BARRA_E_AR_VALIDADE_S,
        )

    def _a_barra_guardada(self, node: Any) -> _LeituraForaDoLaco:
        cache_key = str(getattr(node, "indicator_dir", "") or f"id:{id(node)}")
        return self._leitura_de(
            "barra",
            cache_key,
            lambda: self._ler_a_barra_do_no(node, cache_key),
            (None, False),
            _LIGHTBAR_READ_TTL_SEC,
        )

    @staticmethod
    def _uniqs_no_radio(entries: list[dict[str, Any]]) -> list[str]:
        return [
            e["uniq"] for e in entries
            if e.get("transport") == "bt" and isinstance(e.get("uniq"), str) and e["uniq"]
        ]

    @staticmethod
    def _chave_do_orcamento(entries: list[dict[str, Any]]) -> tuple[tuple[str, str, bool], ...]:
        return tuple(
            sorted(
                (str(e.get("uniq")), str(e.get("transport")), bool(e.get("connected", True)))
                for e in entries
            )
        )

    @functools.cached_property
    def _sem_driver_lido(self) -> _LeituraForaDoLaco:
        return _LeituraForaDoLaco(
            self._ler_os_controles_sem_driver,
            {"quantidade": 0, "ids": []},
            _BARRA_E_AR_VALIDADE_S,
        )

    @functools.cached_property
    def _adaptadores_lidos(self) -> _LeituraForaDoLaco:
        return _LeituraForaDoLaco(
            lambda alvo: self._ler_os_adaptadores_do_radio(list(alvo)), {}, self._ADAPTADOR_TTL_S
        )

    @functools.cached_property
    def _orcamento_lido(self) -> _LeituraForaDoLaco:
        return _LeituraForaDoLaco(
            lambda *_chave: self._publicar_o_orcamento(*self._insumos_do_orcamento),
            {},
            _BARRA_E_AR_VALIDADE_S,
        )

    def aquecer_as_leituras(self) -> None:
        self._pontes_lidas.agora()
        self._marker_lido.agora()
        self._motores_lidos.agora(None)
        self._sem_driver_lido.agora()
        self._osk_lido.agora()

    _identidade_de_fabrica_cache: dict[str, dict[str, str | None]] | None = None
    _agenda_da_identidade: Any = None

    _sensor_hub: Any = None


    @diz_se_guardou
    async def _handle_profile_switch(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("profile.switch exige 'name' string")
        relatorio: dict[str, str] = {}
        import time as _time

        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )
        lock_antes = getattr(self.store, "_manual_profile_lock_until", 0.0)
        self.store.mark_manual_profile_lock(
            _time.monotonic() + MANUAL_PROFILE_LOCK_SEC
        )
        try:
            profile = self.profile_manager.activate(
                name, origin="manual", relatorio=relatorio
            )
        except Exception:
            self.store.mark_manual_profile_lock(lock_antes)
            raise
        if self.daemon is not None:
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    materialize_launch_env,
                )

                materialize_launch_env(self.daemon)
        estado_modo = relatorio.get("mode", "aplicado")
        resposta: dict[str, Any] = {
            "active_profile": profile.name,
            "mode_aplicado": estado_modo == "aplicado",
            "secoes": dict(relatorio),
        }
        if estado_modo != "aplicado":
            resposta["motivo"] = estado_modo
            if estado_modo.startswith("adiado"):
                deadline = getattr(
                    getattr(self.daemon, "_mode_pendente", None), "nao_antes_de", None
                )
                if isinstance(deadline, int | float):
                    import time as _t

                    resposta["expira_em_sec"] = round(
                        max(0.0, float(deadline) - _t.monotonic()), 1
                    )
        return resposta

    async def _handle_profile_list(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.profiles.manager import os_perfis_de_escolher

        def ler() -> list[Any]:
            return os_perfis_de_escolher(self.profile_manager.list_profiles())

        profiles = await asyncio.to_thread(ler)
        return {
            "profiles": [
                {
                    "name": p.name,
                    "priority": p.priority,
                    "match_type": getattr(p.match, "type", "criteria"),
                }
                for p in profiles
            ]
        }

    async def _handle_profile_reaplicar(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("profile.reaplicar exige 'name' string")
        relatorio: dict[str, str] = {}
        prender = params.get("prender") is True
        profile = self.profile_manager.reaplicar(name, relatorio=relatorio, prender=prender)
        if self.daemon is not None:
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    materialize_launch_env,
                )

                materialize_launch_env(self.daemon)
        estado_modo = relatorio.get("mode", "aplicado")
        resposta: dict[str, Any] = {
            "active_profile": profile.name,
            "mode_aplicado": estado_modo == "aplicado",
            "secoes": dict(relatorio),
        }
        if estado_modo != "aplicado":
            resposta["motivo"] = estado_modo
        return resposta


    async def _apply_por_uniq(
        self,
        params: dict[str, Any],
        *,
        brilho_da_cor: float | None = None,
        **campos: Any,
    ) -> str | None:
        alvo = params.get("uniq")
        if not isinstance(alvo, str) or not alvo:
            return None
        apply_for = getattr(self.controller, "apply_output_for", None)
        if not callable(apply_for):
            return None
        from hefesto_dualsense4unix.core.controller import OutputSpec

        spec = OutputSpec(**campos)
        if brilho_da_cor is None:
            resultado = await self._palavra_sem_parar_o_laco("apply_output_for", alvo, spec)
        else:
            try:
                resultado = await self._palavra_sem_parar_o_laco(
                    "apply_output_for", alvo, spec, brilho_da_cor=brilho_da_cor
                )
            except TypeError:
                resultado = await self._palavra_sem_parar_o_laco("apply_output_for", alvo, spec)
        return resultado if isinstance(resultado, str) and resultado else "escreveu"

    async def _palavra_sem_parar_o_laco(self, nome: str, *args: Any, **kwargs: Any) -> Any:
        from concurrent.futures import Future

        em_futuro = getattr(self.controller, f"{nome}_em_futuro", None)
        if callable(em_futuro):
            futuro = em_futuro(*args, **kwargs)
            if isinstance(futuro, Future):
                return await asyncio.wrap_future(futuro)
        return getattr(self.controller, nome)(*args, **kwargs)

    async def _escrever_na_extensao(
        self, params: dict[str, Any], **campos: Any
    ) -> dict[str, Any]:
        alvo = params.get("uniq")
        aplicar = getattr(self.controller, "apply_extension_output_for", None)
        if not isinstance(alvo, str) or not alvo or not callable(aplicar):
            raise ValueError("a camada da extensão pede o uniq de um controle com a camada")
        from hefesto_dualsense4unix.core.controller import OutputSpec

        resultado = await self._palavra_sem_parar_o_laco(
            "apply_extension_output_for", alvo, OutputSpec(**campos)
        )
        aplicado_em, guardado_em = self._destinos_por_uniq(
            resultado if isinstance(resultado, str) and resultado else "escreveu", alvo
        )
        return {"status": "ok", "aplicado_em": aplicado_em, "guardado_em": guardado_em}

    async def _soltar_a_extensao(self, params: dict[str, Any], campo: str) -> dict[str, Any]:
        alvo = params.get("uniq")
        soltar = getattr(self.controller, "release_extension_output_for", None)
        if not isinstance(alvo, str) or not alvo or not callable(soltar):
            raise ValueError("a camada da extensão pede o uniq de um controle com a camada")
        resultado = await self._palavra_sem_parar_o_laco(
            "release_extension_output_for", alvo, (campo,)
        )
        aplicado_em, guardado_em = self._destinos_por_uniq(
            resultado if isinstance(resultado, str) and resultado else "nada_a_fazer", alvo
        )
        return {"status": "ok", "aplicado_em": aplicado_em, "guardado_em": guardado_em}

    @staticmethod
    def _destinos_por_uniq(resultado: str | None, uniq: str) -> tuple[list[str], list[str]]:
        if resultado == "escreveu":
            return [uniq], []
        if resultado == "registrado":
            return [], [uniq]
        if resultado in (None, "sem_alvo", "nada_a_fazer", "falhou"):
            return [], []
        logger.warning(
            "destino_por_uniq_palavra_desconhecida", resultado=resultado, uniq=uniq
        )
        return [], []

    def _uniqs_conectados(self) -> list[str]:
        describe = getattr(self.controller, "describe_controllers", None)
        if not callable(describe):
            return []
        try:
            entradas = describe()
        except Exception as exc:
            logger.debug("uniqs_conectados_falhou", err=str(exc))
            return []
        if not isinstance(entradas, list):
            return []
        alvos: list[str] = []
        for entrada in entradas:
            if not isinstance(entrada, dict) or not entrada.get("connected"):
                continue
            uniq = entrada.get("uniq")
            if isinstance(uniq, str) and uniq and uniq not in alvos:
                alvos.append(uniq)
        return alvos

    async def _registrar_em_todos(
        self, *, brilho_da_cor: float | None = None, **campos: Any
    ) -> list[str]:
        apply_for = getattr(self.controller, "apply_output_for", None)
        if not callable(apply_for):
            return []
        alvo_uniq_fn = getattr(self.controller, "get_output_target_uniq", None)
        alvo_presente = alvo_uniq_fn() if callable(alvo_uniq_fn) else None
        if isinstance(alvo_presente, str) and alvo_presente:
            return [alvo_presente]
        alvo_ausente_fn = getattr(self.controller, "alvo_de_output_ausente", None)
        alvo_ausente = alvo_ausente_fn() if callable(alvo_ausente_fn) else None
        if isinstance(alvo_ausente, str) and alvo_ausente:
            return []
        alvos = self._uniqs_conectados()
        if not alvos:
            return []
        from hefesto_dualsense4unix.core.controller import OutputSpec
        from hefesto_dualsense4unix.core.led_control import DO_BROADCAST

        spec = OutputSpec(**campos)
        extra: dict[str, Any] = {"procedencia_da_cor": DO_BROADCAST}
        if brilho_da_cor is not None:
            extra["brilho_da_cor"] = brilho_da_cor

        async def _um(alvo: str) -> bool:
            try:
                await self._palavra_sem_parar_o_laco("apply_output_for", alvo, spec, **extra)
            except TypeError:
                await self._palavra_sem_parar_o_laco("apply_output_for", alvo, spec)
            except Exception as exc:
                logger.warning(
                    "registrar_em_todos_falhou", uniq=alvo, err=str(exc)
                )
                return False
            return True

        feitos = await asyncio.gather(*(_um(alvo) for alvo in alvos))
        return [alvo for alvo, feito in zip(alvos, feitos, strict=True) if feito]

    def _destinos_do_broadcast(self) -> tuple[list[str], list[str]]:
        alvos = self._uniqs_conectados()
        if not alvos:
            return [], []
        if self.daemon is not None and self.daemon.is_native_mode():
            return [], []
        alvo_ausente_fn = getattr(self.controller, "alvo_de_output_ausente", None)
        alvo_ausente = alvo_ausente_fn() if callable(alvo_ausente_fn) else None
        if isinstance(alvo_ausente, str) and alvo_ausente:
            return [], [alvo_ausente]
        onde_mira = getattr(self.controller, "get_output_target_index", None)
        if not callable(onde_mira):
            return [], []
        try:
            indice = onde_mira()
        except Exception as exc:
            logger.debug("destinos_do_broadcast_falhou", err=str(exc))
            return [], []
        if indice is None:
            return alvos, []
        nomear = getattr(self.controller, "get_output_target_uniq", None)
        alvo = nomear() if callable(nomear) else None
        if not isinstance(alvo, str) or not alvo:
            return [], []
        return [alvo], []

    async def _handle_trigger_set(self, params: dict[str, Any]) -> dict[str, Any]:
        side = params.get("side")
        mode = params.get("mode")
        if params.get("camada") == CAMADA_DA_EXTENSAO and params.get("soltar") is True:
            if side not in ("left", "right"):
                raise ValueError("trigger.set: side precisa ser 'left' ou 'right'")
            return await self._soltar_a_extensao(params, f"trigger_{side}")
        trigger_params = params.get("params", [])
        if side not in ("left", "right"):
            raise ValueError("trigger.set: side precisa ser 'left' ou 'right'")
        if not isinstance(mode, str):
            raise ValueError("trigger.set: mode precisa ser string")
        if not isinstance(trigger_params, list):
            raise ValueError("trigger.set: params precisa ser lista")
        effect = build_from_name(mode, trigger_params)
        if params.get("todos") is True:
            aplicado_em, guardado_em = self._gatilho_em_todos({side: effect})
            return {
                "status": "ok",
                "aplicado_em": aplicado_em,
                "guardado_em": guardado_em,
            }
        campos: dict[str, Any] = (
            {"trigger_left": effect} if side == "left" else {"trigger_right": effect}
        )
        if params.get("camada") == CAMADA_DA_EXTENSAO:
            return await self._escrever_na_extensao(params, **campos)
        resultado = await self._apply_por_uniq(params, **campos)
        if resultado is None:
            self.controller.set_trigger(side, effect)
            aplicado_em, guardado_em = self._destinos_do_broadcast()
        else:
            aplicado_em, guardado_em = self._destinos_por_uniq(
                resultado, str(params["uniq"])
            )
        return {
            "status": "ok",
            "aplicado_em": aplicado_em,
            "guardado_em": guardado_em,
        }

    async def _handle_trigger_reset(self, params: dict[str, Any]) -> dict[str, Any]:
        target = params.get("side", "both")
        if target not in ("left", "right", "both"):
            raise ValueError("trigger.reset: side deve ser left|right|both")
        campos: dict[str, Any] = {}
        if target in ("left", "both"):
            campos["trigger_left"] = trigger_off()
        if target in ("right", "both"):
            campos["trigger_right"] = trigger_off()
        if params.get("todos") is True:
            aplicado_em, guardado_em = self._gatilho_em_todos(
                {campo.removeprefix("trigger_"): efeito for campo, efeito in campos.items()}
            )
            return {
                "status": "ok",
                "aplicado_em": aplicado_em,
                "guardado_em": guardado_em,
            }
        resultado = await self._apply_por_uniq(params, **campos)
        if resultado is None:
            for lado in ("left", "right"):
                if f"trigger_{lado}" in campos:
                    self.controller.set_trigger(lado, campos[f"trigger_{lado}"])
            aplicado_em, guardado_em = self._destinos_do_broadcast()
        else:
            aplicado_em, guardado_em = self._destinos_por_uniq(
                resultado, str(params["uniq"])
            )
        return {
            "status": "ok",
            "aplicado_em": aplicado_em,
            "guardado_em": guardado_em,
        }

    def _gatilho_em_todos(self, efeitos: dict[str, Any]) -> tuple[list[str], list[str]]:
        dono = getattr(self.controller, "set_trigger_em_todos", None)
        if not callable(dono):
            for lado, efeito in efeitos.items():
                self.controller.set_trigger("left" if lado == "left" else "right", efeito)
            return self._destinos_do_broadcast()
        palavras: dict[str, str] = {}
        for lado, efeito in efeitos.items():
            for uniq, palavra in dict(dono(lado, efeito)).items():
                if palavras.get(uniq) != "escreveu":
                    palavras[uniq] = palavra
        aplicado_em: list[str] = []
        guardado_em: list[str] = []
        for uniq, palavra in palavras.items():
            aplicado, guardado = self._destinos_por_uniq(palavra, uniq)
            aplicado_em.extend(aplicado)
            guardado_em.extend(guardado)
        return aplicado_em, guardado_em


    async def _handle_led_set(self, params: dict[str, Any]) -> dict[str, Any]:
        if params.get("camada") == CAMADA_DA_EXTENSAO and params.get("soltar") is True:
            return await self._soltar_a_extensao(params, "led")
        rgb = params.get("rgb")
        if not isinstance(rgb, list) or len(rgb) != 3:
            raise ValueError("led.set: rgb precisa ser lista com 3 inteiros")
        for idx, v in enumerate(rgb):
            if not isinstance(v, int) or not (0 <= v <= 255):
                raise ValueError(f"led.set: rgb[{idx}] fora de byte")
        brightness_raw = params.get("brightness", 1.0)
        try:
            brightness = float(brightness_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("led.set: brightness precisa ser numerico") from exc
        if not (0.0 <= brightness <= 1.0):
            raise ValueError(
                f"led.set: brightness fora de [0.0, 1.0]: {brightness}"
            )
        from hefesto_dualsense4unix.core.led_control import LedSettings

        r, g, b = LedSettings(
            lightbar=(int(rgb[0]), int(rgb[1]), int(rgb[2]))
        ).apply_brightness(brightness).lightbar
        if params.get("camada") == CAMADA_DA_EXTENSAO:
            return await self._escrever_na_extensao(params, led=(r, g, b))
        resultado = await self._apply_por_uniq(params, brilho_da_cor=brightness, led=(r, g, b))
        guardado_em: list[str] = []
        if resultado is not None:
            aplicado_em, guardado_em = self._destinos_por_uniq(
                resultado, str(params["uniq"])
            )
        else:
            await asyncio.to_thread(self.controller.set_led, (r, g, b))
            aplicado_em = await self._registrar_em_todos(
                brilho_da_cor=brightness, led=(r, g, b)
            )
        reassert = getattr(self.controller, "reassert_resolved_outputs", None)
        if callable(reassert):
            reassert()
        return {
            "status": "ok",
            "aplicado_em": aplicado_em,
            "guardado_em": guardado_em,
        }

    async def _handle_led_player_set(self, params: dict[str, Any]) -> dict[str, Any]:
        bits_raw = params.get("bits")
        if not isinstance(bits_raw, list) or len(bits_raw) != 5:
            raise ValueError("led.player_set: 'bits' precisa ser lista com exatamente 5 booleanos")
        for idx, v in enumerate(bits_raw):
            if not isinstance(v, bool):
                raise ValueError(f"led.player_set: bits[{idx}] precisa ser booleano")
        bits: tuple[bool, bool, bool, bool, bool] = (
            bits_raw[0], bits_raw[1], bits_raw[2], bits_raw[3], bits_raw[4]
        )
        resultado = await self._apply_por_uniq(params, player_leds=bits)
        guardado_em: list[str] = []
        if resultado is not None:
            aplicado_em, guardado_em = self._destinos_por_uniq(
                resultado, str(params["uniq"])
            )
        else:
            await asyncio.to_thread(self.controller.set_player_leds, bits)
            aplicado_em = await self._registrar_em_todos(player_leds=bits)
        reassert = getattr(self.controller, "reassert_resolved_outputs", None)
        if callable(reassert):
            reassert()
        return {
            "status": "ok",
            "bits": list(bits),
            "aplicado_em": aplicado_em,
            "guardado_em": guardado_em,
        }

    async def _handle_led_player_brightness_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        from hefesto_dualsense4unix.core.led_control import (
            BRILHOS_DAS_LUZES,
            degrau_do_brilho_das_luzes,
        )

        brilho = params.get("brilho")
        if not isinstance(brilho, str):
            palavras = ", ".join(BRILHOS_DAS_LUZES)
            raise ValueError(
                f"led.player_brightness_set: 'brilho' precisa ser um de: {palavras}"
            )
        degrau = degrau_do_brilho_das_luzes(brilho)
        pedido = params
        if not params.get("uniq"):
            alvo_fn = getattr(self.controller, "get_output_target_uniq", None)
            ausente_fn = getattr(self.controller, "alvo_de_output_ausente", None)
            escolhido = alvo_fn() if callable(alvo_fn) else None
            if not (isinstance(escolhido, str) and escolhido):
                escolhido = ausente_fn() if callable(ausente_fn) else None
            if isinstance(escolhido, str) and escolhido:
                pedido = {**params, "uniq": escolhido}
        resultado = await self._apply_por_uniq(pedido, player_led_brightness=degrau)
        guardado_em: list[str] = []
        if resultado is not None:
            aplicado_em, guardado_em = self._destinos_por_uniq(
                resultado, str(pedido["uniq"])
            )
        else:
            from hefesto_dualsense4unix.core.controller import OutputSpec

            spec = OutputSpec(player_led_brightness=degrau)
            padrao = getattr(self.controller, "apply_output_defaults", None)
            if callable(padrao):
                padrao(spec)
            aplicado_em = []
            if callable(getattr(self.controller, "apply_output_for", None)):
                alvos = self._uniqs_conectados()
                ditas = await asyncio.gather(
                    *(self._palavra_sem_parar_o_laco("apply_output_for", alvo, spec)
                      for alvo in alvos),
                    return_exceptions=True,
                )
                for alvo, palavra in zip(alvos, ditas, strict=True):
                    if isinstance(palavra, Exception):
                        logger.warning(
                            "brilho_das_luzes_em_todos_falhou", uniq=alvo, err=str(palavra)
                        )
                    elif palavra == "escreveu":
                        aplicado_em.append(alvo)
        return {
            "status": "ok",
            "brilho": brilho,
            "aplicado_em": aplicado_em,
            "guardado_em": guardado_em,
        }

    async def _handle_led_auto_release(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        logger.info("led_auto_release", categoria="led")
        return {"status": "ok", "categoria": "led", "escopo": "o daemon inteiro"}


    async def _handle_identity_renumber(self, params: dict[str, Any]) -> dict[str, Any]:
        authority = (
            getattr(self.daemon, "display_authority", "unknown")
            if self.daemon is not None
            else "unknown"
        )
        if authority == "game":
            return {"ok": False, "reason": "sessao_de_jogo_aberta"}

        identity_registry = (
            getattr(self.daemon, "identity_registry", None)
            if self.daemon is not None
            else None
        )
        external_registry = (
            getattr(self.daemon, "external_registry", None)
            if self.daemon is not None
            else None
        )

        daemon = self.daemon

        def _authority_now() -> str:
            return (
                getattr(daemon, "display_authority", "unknown")
                if daemon is not None
                else "unknown"
            )

        try:
            renumbered = await asyncio.wait_for(
                asyncio.to_thread(
                    self._renumber_locked,
                    identity_registry,
                    external_registry,
                    authority_check=_authority_now,
                ),
                timeout=_IDENTITY_RENUMBER_LOCK_TIMEOUT_SEC,
            )
        except asyncio.TimeoutError:
            logger.warning(
                "identity_renumber_lock_timeout",
                timeout_sec=_IDENTITY_RENUMBER_LOCK_TIMEOUT_SEC,
            )
            return {"ok": False, "reason": "lock_timeout"}
        except _RenumberAuthorityChangedError:
            logger.info("identity_renumber_abortado_por_jogo")
            return {"ok": False, "reason": "sessao_de_jogo_aberta"}

        if not renumbered:
            return {"ok": True, "renumbered": {}}

        self._despachar_repintura("identity.renumber")

        return {"ok": True, "renumbered": renumbered}

    def _despachar_repintura(self, de_onde: str) -> None:
        try:
            laco = asyncio.get_running_loop()
        except RuntimeError:
            self._repintar_apos_renumeracao()
            return

        def _no_fio() -> None:
            try:
                self._repintar_apos_renumeracao(laco_do_daemon=laco)
            except Exception as exc:
                logger.warning("repintura_apos_renumeracao_falhou",
                               de_onde=de_onde, err=str(exc))

        tarefa = laco.create_task(asyncio.to_thread(_no_fio))
        em_voo = getattr(self, "_repinturas_em_voo", None)
        if em_voo is None:
            em_voo = set()
            self._repinturas_em_voo = em_voo
        em_voo.add(tarefa)
        tarefa.add_done_callback(em_voo.discard)

    def _repintar_apos_renumeracao(
        self, laco_do_daemon: asyncio.AbstractEventLoop | None = None
    ) -> None:
        if self.daemon is not None:
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.subsystems.coop import (
                    get_coop_manager,
                )

                get_coop_manager(self.daemon).sync(force=True)

        reassert = getattr(self.controller, "reassert_resolved_outputs", None)
        if callable(reassert):
            reassert()
        schedule_external_tick = (
            getattr(self.daemon, "_schedule_external_tick", None)
            if self.daemon is not None
            else None
        )
        if not callable(schedule_external_tick):
            return
        if laco_do_daemon is None:
            schedule_external_tick()
            return
        try:
            laco_do_daemon.call_soon_threadsafe(schedule_external_tick)
        except RuntimeError as exc:
            logger.warning("tique_externo_nao_agendado", err=str(exc))

    async def _handle_identity_number_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        uniq_raw = params.get("uniq")
        if not isinstance(uniq_raw, str) or not uniq_raw.strip():
            raise ValueError("identity.number.set: 'uniq' precisa ser string não vazia")
        numero = params.get("number")
        if not isinstance(numero, int) or isinstance(numero, bool) or numero < 1:
            raise ValueError(
                "identity.number.set: 'number' precisa ser inteiro >= 1"
            )
        alvo = _norm_uniq(uniq_raw) or uniq_raw.strip()

        identity_registry = (
            getattr(self.daemon, "identity_registry", None)
            if self.daemon is not None
            else None
        )
        external_registry = (
            getattr(self.daemon, "external_registry", None)
            if self.daemon is not None
            else None
        )
        coop = self._o_co_op_do_pedido_da_tela()
        marca = coop.o_numero_pedido_pela_tela((alvo,)) if coop is not None else None

        def _desfazer_a_marca() -> None:
            if coop is not None and marca is not None:
                coop.esquecer_o_pedido_da_tela(marca)

        try:
            changed = await asyncio.wait_for(
                asyncio.to_thread(
                    self._set_number_locked,
                    identity_registry,
                    external_registry,
                    alvo,
                    numero,
                ),
                timeout=_IDENTITY_RENUMBER_LOCK_TIMEOUT_SEC,
            )
        except asyncio.TimeoutError:
            _desfazer_a_marca()
            logger.warning(
                "identity_number_set_lock_timeout",
                timeout_sec=_IDENTITY_RENUMBER_LOCK_TIMEOUT_SEC,
            )
            return {"ok": False, "reason": "lock_timeout"}
        except _NumeroAlvoAusenteError:
            _desfazer_a_marca()
            logger.info("identity_number_set_alvo_ausente", uniq=alvo)
            return {"ok": False, "reason": "controle_ausente"}
        except _NumeroForaDaMesaError as exc:
            _desfazer_a_marca()
            logger.info(
                "identity_number_set_numero_fora_da_mesa",
                uniq=alvo,
                pedido=numero,
                maximo=exc.maximo,
            )
            return {
                "ok": False,
                "reason": "numero_fora_da_mesa",
                "max": exc.maximo,
            }
        except BaseException:
            _desfazer_a_marca()
            raise

        if changed:
            if coop is not None:
                coop.o_numero_pedido_pela_tela(tuple(changed))
        else:
            _desfazer_a_marca()
        self._despachar_repintura("identity.number.set")

        return {"ok": True, "number": numero, "changed": changed}

    def _o_co_op_do_pedido_da_tela(self) -> Any:
        from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager

        coop = getattr(self.daemon, "_coop_manager", None) if self.daemon is not None else None
        return coop if isinstance(coop, CoopManager) else None

    @staticmethod
    def _set_number_locked(
        identity_registry: Any,
        external_registry: Any,
        alvo: str,
        numero: int,
        authority_check: Callable[[], str] | None = None,
    ) -> dict[str, int]:
        with contextlib.ExitStack() as locks:
            for reg in (identity_registry, external_registry):
                acquire = getattr(reg, "lock_for_renumber", None)
                if callable(acquire):
                    locks.enter_context(acquire())

            if callable(authority_check) and authority_check() == "game":
                raise _RenumberAuthorityChangedError()

            def _mesa_presente() -> list[tuple[int, int, str, Any]]:
                mesa: list[tuple[int, int, str, Any]] = []
                for ordem_kind, registry in enumerate(
                    (identity_registry, external_registry)
                ):
                    if registry is None:
                        continue
                    conectados = _chaves_dos_assentos(registry)
                    mesa.extend(
                        (lugar, ordem_kind, key, registry)
                        for key, lugar in registry.snapshot().items()
                        if key in conectados
                    )
                mesa.sort(key=lambda e: (e[0], e[1], e[2]))
                return mesa

            presentes = _mesa_presente()

            if not any(e[2] == alvo and _ligado(e) for e in presentes):
                raise _NumeroAlvoAusenteError()
            if _fora_da_mesa(presentes, numero):
                raise _NumeroForaDaMesaError(sum(1 for e in presentes if _ligado(e)))

            alinhar = getattr(identity_registry, "alinhar_gravado_com_a_tela", None)
            if callable(alinhar) and alinhar():
                presentes = _mesa_presente()

            indice_atual = next(
                pos for pos, e in enumerate(presentes) if e[2] == alvo
            )

            lugares = [e[0] for e in presentes]
            nova_ordem = list(presentes)
            indice_alvo = numero - 1
            nova_ordem[indice_atual], nova_ordem[indice_alvo] = (
                nova_ordem[indice_alvo],
                nova_ordem[indice_atual],
            )

            mudou: dict[str, int] = {}
            por_registro: dict[int, dict[str, int]] = {}
            for pos, (lugar_atual, ordem_kind, key, registry) in enumerate(
                nova_ordem
            ):
                novo_lugar = lugares[pos]
                if novo_lugar != lugar_atual:
                    mudou[key] = novo_lugar
                por_registro.setdefault(ordem_kind, {})[key] = novo_lugar
                del registry

            if identity_registry is not None and por_registro.get(0):
                aplicar = getattr(identity_registry, "escolha_da_mao", None)
                if not callable(aplicar):
                    aplicar = identity_registry.compact
                aplicar(por_registro[0])
            if external_registry is not None and por_registro.get(1):
                external_registry.compact(por_registro[1])

            return mudou

    @staticmethod
    def _connected_keys(registry: Any) -> set[str]:
        if registry is None:
            return set()
        fn = getattr(registry, "snapshot_connected", None)
        if callable(fn):
            with contextlib.suppress(Exception):
                return {str(key) for key in fn()}
        with contextlib.suppress(Exception):
            return {str(key) for key in registry.snapshot()}
        return set()

    @staticmethod
    def _renumber_locked(
        identity_registry: Any,
        external_registry: Any,
        authority_check: Callable[[], str] | None = None,
    ) -> dict[str, int]:
        with contextlib.ExitStack() as locks:
            for reg in (identity_registry, external_registry):
                acquire = getattr(reg, "lock_for_renumber", None)
                if callable(acquire):
                    locks.enter_context(acquire())

            if callable(authority_check) and authority_check() == "game":
                raise _RenumberAuthorityChangedError()

            entries: list[tuple[bool, int, str, Any]] = []
            for registry in (identity_registry, external_registry):
                if registry is None:
                    continue
                conectados = IpcHandlersMixin._connected_keys(registry)
                entries.extend(
                    (key not in conectados, slot, key, registry)
                    for key, slot in registry.snapshot().items()
                )
            if not entries:
                return {}

            entries.sort(key=lambda entry: (entry[0], entry[1]))
            renumbered: dict[str, int] = {}
            identity_map: dict[str, int] = {}
            external_map: dict[str, int] = {}
            for novo_lugar, (_offline, lugar_atual, key, registry) in enumerate(
                entries, start=1
            ):
                if lugar_atual != novo_lugar:
                    renumbered[key] = novo_lugar
                if registry is identity_registry:
                    identity_map[key] = novo_lugar
                else:
                    external_map[key] = novo_lugar

            if identity_registry is not None and identity_map:
                identity_registry.compact(identity_map)
            if external_registry is not None and external_map:
                external_registry.compact(external_map)

            return renumbered


    async def _handle_daemon_status(self, params: dict[str, Any]) -> dict[str, Any]:
        pontes = await asyncio.to_thread(_pontes_confirmadas_seguro)
        await self._marker_lido.em_dia()
        ambiente = self._agendar_arming_do_launch(
            params, await self._receitas_do_pedido(params), await self._folha_do_pedido(params))
        snap = self.store.snapshot()
        controller = snap.controller
        return {
            "connected": bool(controller and controller.connected),
            "transport": controller.transport if controller else None,
            "active_profile": snap.active_profile,
            "pontes_confirmadas": pontes,
            "battery_pct": controller.battery_pct if controller else None,
            "paused": bool(self.daemon is not None and self.daemon.is_paused()),
            "freestyle_ligado": bool(self.store.freestyle_ligado),
            "native_mode": bool(
                self.daemon is not None and self.daemon.is_native_mode()
            ),
            "emulation_suppressed": bool(
                self.daemon is not None
                and getattr(self.daemon, "_emulation_suppressed", False)
            ),
            "keyboard_emulation": self._keyboard_emulation_payload(),
            **self._window_detect_payload(), **ambiente,
        }

    def _keyboard_emulation_payload(self) -> dict[str, Any]:
        daemon = self.daemon
        cfg = getattr(daemon, "config", None) if daemon is not None else None
        enabled = bool(getattr(cfg, "keyboard_emulation_enabled", False))
        device_ativo = bool(getattr(daemon, "_keyboard_device", None) is not None)
        bloqueio = self._bloqueio_da_emulacao_de_desktop(
            enabled=enabled, device_ativo=device_ativo
        )
        return {
            "enabled": enabled,
            "device_ativo": device_ativo,
            "despachando": bloqueio is None,
            "bloqueio": bloqueio,
            "osk_disponivel": self._osk_lido.agora(),
        }

    def _ler_o_osk(self) -> bool:
        controlador = getattr(self.daemon, "_osk_controller", None)
        if controlador is not None:
            return bool(controlador.disponivel())
        from hefesto_dualsense4unix.daemon.subsystems.keyboard import osk_disponivel_no_sistema

        return bool(osk_disponivel_no_sistema())

    def _bloqueio_da_emulacao_de_desktop(
        self, *, enabled: bool, device_ativo: bool
    ) -> str | None:
        daemon = self.daemon
        if not enabled:
            return "desligada"
        if not device_ativo:
            return "sem_device"
        if bool(getattr(daemon, "_emulation_suppressed", False)):
            return "modo_jogo"
        return None if navegacao_interna.uso_geral_vale(daemon) else "uso_geral_apagado"

    def _bloqueio_do_mouse(self) -> str | None:
        daemon = self.daemon
        cfg = getattr(daemon, "config", None) if daemon is not None else None
        return self._bloqueio_da_emulacao_de_desktop(
            enabled=bool(getattr(cfg, "mouse_emulation_enabled", False)),
            device_ativo=getattr(daemon, "_mouse_device", None) is not None,
        )

    def _mouse_emulation_payload(self) -> dict[str, Any]:
        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        bloqueio = self._bloqueio_do_mouse()
        return {
            "enabled": bool(getattr(daemon_cfg, "mouse_emulation_enabled", False)),
            "speed": int(getattr(daemon_cfg, "mouse_speed", DEFAULT_MOUSE_SPEED)),
            "scroll_speed": int(getattr(daemon_cfg, "mouse_scroll_speed", DEFAULT_SCROLL_SPEED)),
            "device_ativo": getattr(self.daemon, "_mouse_device", None) is not None,
            "despachando": bloqueio is None,
            "bloqueio": bloqueio,
        }

    def _steam_input_payload(self) -> dict[str, bool]:
        daemon = self.daemon
        return {
            "excecao_ativa": bool(getattr(daemon, "_steam_input_excecao", False)),
        }

    def _jogo_steam_payload(self) -> dict[str, Any]:
        lido = getattr(self.store, "steam_jogo_lido", None) is True
        appid_raw = getattr(self.store, "steam_jogo_appid", None)
        appid = (
            int(appid_raw)
            if isinstance(appid_raw, int) and not isinstance(appid_raw, bool)
            else None
        )
        return {"lido": lido, "appid": appid if lido else None}

    def _window_detect_payload(self) -> dict[str, Any]:
        idade_fn = getattr(self.store, "window_detect_useful_age", None)
        idade = idade_fn() if callable(idade_fn) else None
        seeing_fn = getattr(self.store, "window_detect_seeing", None)
        return {
            "window_detect_backend": _as_str_or_none(
                getattr(self.store, "window_detect_backend", None)
            ),
            "window_detect_healthy": bool(
                getattr(self.store, "window_detect_healthy", False)
            ),
            "window_detect_last_class": _as_str_or_none(
                getattr(self.store, "window_detect_last_class", None)
            ),
            "window_detect_current_class": _as_str_or_none(
                getattr(self.store, "window_detect_current_class", None)
            ),
            "window_detect_useful_age_sec": (
                round(float(idade), 1) if isinstance(idade, (int, float)) else None
            ),
            "window_detect_seeing": (
                bool(seeing_fn()) if callable(seeing_fn) else False
            ),
            "window_detect_reason": _as_str_or_none(
                getattr(self.store, "window_detect_reason", None)
            ),
        }

    @diz_se_guardou
    async def _handle_daemon_pause(self, params: dict[str, Any]) -> dict[str, Any]:
        self.daemon.pause()
        return {"status": "ok", "paused": True}

    @diz_se_guardou
    async def _handle_daemon_resume(self, params: dict[str, Any]) -> dict[str, Any]:
        self.daemon.resume()
        return {"status": "ok", "paused": False}

    async def _handle_freestyle_set(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO
        from hefesto_dualsense4unix.profiles.manager import (
            o_freestyle_manda,
            soltar_a_trava_da_mao,
        )
        from hefesto_dualsense4unix.utils.session import load_freestyle_ligado

        pedido = params.get("ligado")
        if pedido is not None and not isinstance(pedido, bool):
            raise ValueError("freestyle.set: 'ligado' precisa ser boolean")
        novo = (not o_freestyle_manda(self.store)) if pedido is None else pedido
        if novo:
            resposta = await self._handle_profile_switch({"name": NOME_DO_PADRAO})
        else:
            soltar_a_trava_da_mao(self.store, "freestyle_desligado")
            resposta = await self._o_que_volta_sem_o_freestyle()
        resposta["status"] = "ok"
        resposta["freestyle_ligado"] = o_freestyle_manda(self.store)
        resposta["guardado"] = (
            await asyncio.to_thread(load_freestyle_ligado) is resposta["freestyle_ligado"]
        )
        logger.info(
            "freestyle_set", ligado=resposta["freestyle_ligado"], guardado=resposta["guardado"]
        )
        return resposta

    async def _o_que_volta_sem_o_freestyle(self) -> dict[str, Any]:
        from hefesto_dualsense4unix.profiles.autoswitch import jogo_do_wrapper_vivo
        from hefesto_dualsense4unix.profiles.manager import perfil_do_appid
        from hefesto_dualsense4unix.utils.session import a_escolha_do_usuario

        perfil = None
        with contextlib.suppress(Exception):
            appid = jogo_do_wrapper_vivo()
            perfil = perfil_do_appid(appid) if appid is not None else None
        nome, origem = (perfil.name, "launch") if perfil is not None else (
            a_escolha_do_usuario(freestyle_ligado=False), "system")
        relatorio: dict[str, str] = {}
        self.profile_manager.apagar_o_freestyle(nome, origin=origem, relatorio=relatorio)
        if self.daemon is not None:
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    materialize_launch_env,
                )

                materialize_launch_env(self.daemon)
        return {"active_profile": self.store.active_profile, "secoes": dict(relatorio)}

    @diz_se_guardou
    async def _handle_native_mode_set(self, params: dict[str, Any]) -> dict[str, Any]:
        if self.daemon is None:
            raise RuntimeError("daemon indisponível")
        raw = params.get("enabled")
        if raw is None:
            enabled = not self.daemon.is_native_mode()
        elif isinstance(raw, bool):
            enabled = raw
        else:
            raise ValueError("native.mode.set exige 'enabled' boolean ou omitido")
        origem = origem_do_pedido(params)
        if enabled and origem == "manual":
            new_state = self.daemon.set_native_mode(
                enabled, origin=origem, grava_o_modo=_porta_que_grava(origem)
            )
        else:
            new_state = self.daemon.set_native_mode(enabled, origin=origem)
        return {"status": "ok", "native_mode": bool(new_state)}

    async def _handle_daemon_state_full(self, params: dict[str, Any]) -> dict[str, Any]:
        pedido = _o_pedido_do_estado(params)
        snap = self.store.snapshot()
        state = (
            getattr(self.daemon, "_last_state", None) if self.daemon else None
        ) or snap.controller

        buttons: list[str] = sorted(state.buttons_pressed) if state else []
        result: dict[str, Any] = {
            "connected": bool(state and state.connected),
            "transport": state.transport if state else None,
            "active_profile": snap.active_profile,
            "battery_pct": state.battery_pct if state else None,
            "l2_raw": state.l2_raw if state else 0,
            "r2_raw": state.r2_raw if state else 0,
            "lx": state.raw_lx if state else 128,
            "ly": state.raw_ly if state else 128,
            "rx": state.raw_rx if state else 128,
            "ry": state.raw_ry if state else 128,
            "buttons": buttons,
            **({"counters": snap.counters} if pedido["contadores"] else {}),
            "paused": bool(self.daemon is not None and self.daemon.is_paused()),
            "freestyle_ligado": bool(self.store.freestyle_ligado),
            "native_mode": bool(
                self.daemon is not None and self.daemon.is_native_mode()
            ),
            "native_mode_origin": _as_str_or_none(
                getattr(self.store, "native_mode_origin", None)
            ),
            "mode_from_profile": _as_str_or_none(
                getattr(self.daemon, "_mode_from_profile", None)
            ),
            "desktop_arranjo": _as_str_or_none(getattr(self.daemon, "arranjo_do_desktop", None)),
            "primary_grab_state": _as_str_or_none(
                getattr(
                    getattr(self.controller, "_evdev", None), "grab_state", None
                )
            ),
            "emulation_suppressed": bool(
                self.daemon is not None
                and getattr(self.daemon, "_emulation_suppressed", False)
            ),
            "keyboard_emulation": self._keyboard_emulation_payload(),
            "steam_input": self._steam_input_payload(),
            **self._window_detect_payload(),
        }
        result["game_signal"] = self._game_signal_snapshot()

        result["jogo_steam"] = self._jogo_steam_payload()

        result["pontes_confirmadas"] = self._pontes_confirmadas_no_tique()
        vigia = getattr(self.daemon, "_vigia_do_cabo_em_espera", None)
        result["cabos_esperando"] = list(vigia.para_a_tela()) if vigia is not None else []
        describe = getattr(self.controller, "describe_controllers", None)
        if callable(describe):
            controllers = describe()
            result["controllers"] = controllers
            if self.daemon is not None and isinstance(controllers, list):
                from hefesto_dualsense4unix.daemon.subsystems.coop import (
                    resolve_player_numbers,
                )

                entries = [c for c in controllers if isinstance(c, dict)]
                with contextlib.suppress(Exception):
                    for entry, number in zip(
                        entries,
                        resolve_player_numbers(self.daemon, entries),
                        strict=True,
                    ):
                        entry["player"] = number
            if isinstance(controllers, list):
                with contextlib.suppress(Exception):
                    entradas = [c for c in controllers if isinstance(c, dict)]
                    await self._esperar_as_leituras_frias(entradas)
                    self._enriquecer_e_medir_o_ar(result, entradas, state,
                                                  entradas=pedido["entradas"],
                                                  saude=pedido["saude"])
                    await self._esperar_o_orcamento_frio(result)

        entradas_de_controle = result.get("controllers")
        frageis = controles_bt_frageis(
            entradas_de_controle, native_mode=result["native_mode"]
        )
        conhece_a_mesa = isinstance(entradas_de_controle, list) and any(
            isinstance(e, dict) and e.get("connected") for e in entradas_de_controle
        )
        result["native_bt_fragil_controles"] = frageis
        result["native_bt_fragil"] = bool(
            frageis
            if conhece_a_mesa
            else (result["native_mode"] and result["transport"] == "bt")
        )

        result["controles_sem_driver"] = self._controles_sem_driver_payload()

        get_target = getattr(self.controller, "get_output_target_index", None)
        target_index: int | None = None
        if callable(get_target):
            raw_target = get_target()
            if isinstance(raw_target, int) and not isinstance(raw_target, bool):
                target_index = raw_target
        result["output_target_index"] = target_index

        from hefesto_dualsense4unix.daemon.subsystems.ouvinte_do_som import (
            som_do_sistema_payload,
        )

        result["som_do_sistema"] = som_do_sistema_payload(self.daemon)

        from hefesto_dualsense4unix.daemon.subsystems.intensidade_da_cena import (
            estado_do_daemon,
        )

        result["intensidade_da_cena"] = estado_do_daemon(self.daemon)

        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        if daemon_cfg is not None:
            result["mouse_emulation"] = self._mouse_emulation_payload()
            _flavor_da_sessao = str(getattr(daemon_cfg, "gamepad_flavor", "dualsense"))
            result["gamepad_emulation"] = {
                "enabled": bool(getattr(daemon_cfg, "gamepad_emulation_enabled", False)),
                "flavor": _flavor_da_sessao,
                "por_aparelho": _mascaras_por_aparelho(self),
                "caminho": _caminho_publicado(self.daemon),
            }
            gp_dev = getattr(self.daemon, "_gamepad_device", None)
            if gp_dev is not None:
                with contextlib.suppress(Exception):
                    result["gamepad_emulation"]["backend"] = str(
                        getattr(gp_dev, "backend", "") or ""
                    )
                with contextlib.suppress(Exception):
                    result["gamepad_emulation"]["ff_supported"] = bool(
                        getattr(gp_dev, "ff_supported", False)
                    )
                with contextlib.suppress(Exception):
                    from hefesto_dualsense4unix.integrations.virtual_pad import (
                        motivo_da_degradacao,
                    )

                    motivo = motivo_da_degradacao(gp_dev)
                    result["gamepad_emulation"]["degraded"] = motivo is not None
                    if motivo is not None:
                        result["gamepad_emulation"]["degraded_motivo"] = motivo
                with contextlib.suppress(Exception):
                    from hefesto_dualsense4unix.integrations import (
                        canal_sem_imu as _sem_imu,
                    )

                    sem_imu = _sem_imu.canal_sem_imu_do_vpad(gp_dev)
                    result["gamepad_emulation"]["canal_sem_imu"] = sem_imu
                    if sem_imu:
                        result["gamepad_emulation"]["canal_sem_imu_linhas"] = list(
                            _sem_imu.chaves_fora_do_ar()
                        )
                result["gamepad_emulation"]["o_que_o_jogo_ve"] = self._o_que_o_jogo_ve_de(
                    gp_dev,
                    _as_str_or_none(getattr(self.controller, "primary_uniq", None)),
                    result.get("transport"),
                )
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                    dedup_status,
                )

                dedup_ok, motivos = dedup_status(self.daemon)
                result["gamepad_emulation"]["dedup_ok"] = dedup_ok
                if motivos:
                    result["gamepad_emulation"]["dedup_motivo"] = ", ".join(motivos)
            result["gamepad_emulation"]["wrapper_used"] = None
            with contextlib.suppress(Exception):
                wrapper_used = self._wrapper_used_now()
                result["gamepad_emulation"]["wrapper_used"] = wrapper_used
                if (
                    wrapper_used is False
                    and result["gamepad_emulation"].get("enabled")
                    and not result.get("native_mode")
                    and result["gamepad_emulation"].get("dedup_ok", False)
                ):
                    result["gamepad_emulation"]["dedup_ok"] = False
                    motivo_atual = result["gamepad_emulation"].get("dedup_motivo")
                    result["gamepad_emulation"]["dedup_motivo"] = (
                        f"{motivo_atual}, jogo_sem_wrapper"
                        if motivo_atual
                        else "jogo_sem_wrapper"
                    )
            result["gamepad_emulation"]["mascara_divergente"] = None
            result["gamepad_emulation"]["mascara_divergencias"] = []
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    divergencias_publicadas,
                )

                divergencias = divergencias_publicadas(self.daemon)
                result["gamepad_emulation"]["mascara_divergencias"] = divergencias
                em_cena = [d for d in divergencias if d.get("em_cena")]
                if em_cena:
                    result["gamepad_emulation"]["mascara_divergente"] = em_cena[0]
            from hefesto_dualsense4unix.integrations.uhid_gamepad import filas_dos_gadgets

            result["gamepad_emulation"]["filas_do_gadget"] = filas_dos_gadgets()
            result["perfil_do_jogo_que_nao_entrou"] = self._perfil_que_nao_entrou()
            coop_mgr = getattr(self.daemon, "_coop_manager", None)
            players_raw = coop_mgr.player_count() if coop_mgr is not None else 1
            result["coop"] = {
                "enabled": bool(getattr(daemon_cfg, "coop_enabled", False)),
                "players": players_raw if isinstance(players_raw, int) else 1,
            }
            result["coop"]["mesa"] = []
            if coop_mgr is not None:
                with contextlib.suppress(Exception):
                    mesa = coop_mgr.mesa()
                    if isinstance(mesa, list):
                        result["coop"]["mesa"] = [
                            item for item in mesa if isinstance(item, dict)
                        ]
            registro_ext = getattr(self.daemon, "external_registry", None)
            conectados = getattr(registro_ext, "snapshot_connected", None)
            if callable(conectados):
                with contextlib.suppress(Exception):
                    vistos = conectados()
                    if isinstance(vistos, (set, frozenset)):
                        result["coop"]["externals"] = len(vistos)
            rumble_mult_applied = float(getattr(self.daemon, "_last_auto_mult", 1.0))
            result["rumble_policy"] = str(getattr(daemon_cfg, "rumble_policy", "balanceado"))
            result["rumble_policy_custom_mult"] = float(
                getattr(daemon_cfg, "rumble_policy_custom_mult", 0.7)
            )
            result["rumble_mult_applied"] = rumble_mult_applied
            result["rumble_motor_pct_padrao"] = MOTOR_PCT_PADRAO
            result["rumble_motores"] = self._motores_lidos.agora(snap.active_profile)

            vpads: list[tuple[int, Any, Any, str | None]] = []
            coop_mgr = getattr(self.daemon, "_coop_manager", None)
            numeros_por_mac: dict[str, int] = {}
            if (
                bool(getattr(getattr(self.daemon, "config", None), "coop_enabled", False))
                and coop_mgr is not None
            ):
                with contextlib.suppress(Exception):
                    numeros_por_mac = dict(coop_mgr.player_indexes())
            gp_device = getattr(self.daemon, "_gamepad_device", None)
            if gp_device is not None:
                primario = _as_str_or_none(
                    getattr(self.controller, "primary_uniq", None)
                )
                vpads.append(
                    (
                        int(numeros_por_mac.get(primario or "", 1) or 1),
                        gp_device,
                        getattr(self.daemon, "_motion_reader", None),
                        primario,
                    )
                )
            if coop_mgr is not None:
                players = getattr(coop_mgr, "_players", {})
                if isinstance(players, dict):
                    vpads.extend(
                        (
                            int(
                                numeros_por_mac.get(
                                    mac, getattr(p, "player_index", 0) or 0
                                )
                                or 0
                            ),
                            p.vpad,
                            getattr(p, "motion_reader", None),
                            _as_str_or_none(mac),
                        )
                        for mac, p in players.items()
                        if getattr(p, "vpad", None) is not None
                    )
            ff_plays = 0
            ff_nao_nulos = 0
            ff_descartados = 0
            ff_v2 = 0
            ff_paradas = 0
            ff_estranhos = 0
            ff_last: tuple[int, int] = (0, 0)
            per_vpad: list[dict[str, Any]] = []
            from hefesto_dualsense4unix.daemon.subsystems.coop import (
                identidade_do_vpad,
            )

            await self._esperar_os_nos_frios(vpads)
            for player_num, vp, motion_reader, uniq_do_fisico in vpads:
                with contextlib.suppress(Exception):
                    ff_plays += int(getattr(vp, "ff_play_count", 0) or 0)
                    ff_nao_nulos += int(getattr(vp, "ff_nao_nulo_count", 0) or 0)
                    ff_descartados += int(getattr(vp, "ff_descartado_count", 0) or 0)
                    ff_v2 += int(getattr(vp, "ff_v2_count", 0) or 0)
                    ff_paradas += int(getattr(vp, "ff_parada_sdl_count", 0) or 0)
                    ff_estranhos += int(
                        getattr(vp, "ff_report_estranho_count", 0) or 0
                    )
                    last = getattr(vp, "ff_last_sent", None)
                    if isinstance(last, tuple) and len(last) == 2 and last != (0, 0):
                        ff_last = (int(last[0]), int(last[1]))
                with contextlib.suppress(Exception):
                    backend = getattr(vp, "backend", None)
                    streaming = getattr(vp, "motion_streaming", False)
                    hz_raw = getattr(motion_reader, "emit_hz", 0.0)
                    identidade = identidade_do_vpad(vp)
                    no_do_vpad = self._no_do_vpad_cached(
                        identidade["vpad_uniq"], identidade["vpad_nome"]
                    )
                    per_vpad.append(
                        {
                            "player": player_num,
                            "uniq": uniq_do_fisico,
                            "vpad_uniq": identidade["vpad_uniq"],
                            "vpad_nome": identidade["vpad_nome"],
                            "vpad_indice": identidade["vpad_indice"],
                            "evdev": no_do_vpad["evdev"],
                            "hidraw": no_do_vpad["hidraw"],
                            "ino": no_do_vpad["ino"],
                            "hidraw_ino": no_do_vpad["hidraw_ino"],
                            "game_open": getattr(vp, "game_open", False) is True,
                            "backend": backend if isinstance(backend, str) else None,
                            "ff_play_count": int(getattr(vp, "ff_play_count", 0) or 0),
                            "ff_nao_nulo_count": int(
                                getattr(vp, "ff_nao_nulo_count", 0) or 0
                            ),
                            "ff_maior_pedido": _par_de_motores(
                                getattr(vp, "ff_maior_pedido", None)
                            ),
                            "ff_descartado_count": int(
                                getattr(vp, "ff_descartado_count", 0) or 0
                            ),
                            "ff_descartado_amostra": _amostra_de_descarte(
                                getattr(vp, "ff_descartado_amostra", None)
                            ),
                            "ff_v2_count": int(getattr(vp, "ff_v2_count", 0) or 0),
                            "ff_parada_sdl_count": int(
                                getattr(vp, "ff_parada_sdl_count", 0) or 0
                            ),
                            "ff_report_estranho_count": int(
                                getattr(vp, "ff_report_estranho_count", 0) or 0
                            ),
                            "ff_report_estranho_amostra": _report_estranho(
                                getattr(vp, "ff_report_estranho_amostra", None)
                            ),
                            "ff_ultimos_reports": _anel_de_vibracao(
                                getattr(vp, "ff_ultimos_reports", None)
                            ),
                            "ff_por_classe": (
                                {str(k): int(v) for k, v in classes.items()}
                                if isinstance(
                                    classes := getattr(vp, "ff_por_classe", None), dict
                                ) else None
                            ),
                            "ff_forma_do_periodico": (
                                dict(forma_p)
                                if isinstance(
                                    forma_p := getattr(vp, "ff_forma_do_periodico", None), dict
                                ) else None
                            ),
                            "ff_ultimos_trechos": (
                                [list(t) for t in trechos]
                                if isinstance(
                                    trechos := getattr(vp, "ff_ultimos_trechos", None), list
                                ) else None
                            ),
                            "ff_rota": self._rota_do_rumble(uniq_do_fisico, backend),
                            "output_count": int(getattr(vp, "output_count", 0) or 0),
                            "trigger_replicas": int(
                                getattr(vp, "trigger_replicas", 0) or 0
                            ),
                            "lightbar_replicas": int(
                                getattr(vp, "lightbar_replicas", 0) or 0
                            ),
                            "player_led_replicas": int(
                                getattr(vp, "player_led_replicas", 0) or 0
                            ),
                            "motion_streaming": (
                                streaming if isinstance(streaming, bool) else False
                            ),
                            "motion_hz": (
                                float(hz_raw)
                                if isinstance(hz_raw, (int, float))
                                and not isinstance(hz_raw, bool)
                                else 0.0
                            ),
                            "reports_perdidos": (
                                _contador_do_vpad(motion_reader, "reports_perdidos")
                                if motion_reader is not None
                                else None
                            ),
                            "reports_estragados": (
                                _contador_do_vpad(motion_reader, "reports_estragados")
                                if motion_reader is not None
                                else None
                            ),
                            "touchpad_clicks": int(
                                getattr(vp, "touchpad_click_count", 0) or 0
                            ),
                            "touchpad_pressionado": bool(
                                getattr(vp, "touchpad_click", False) is True
                            ),
                            "motion_forwards": _contador_do_vpad(
                                vp, "motion_forward_count"
                            ),
                            "jack": _jack_do_vpad(vp),
                            "jack_forwards": _contador_do_vpad(
                                vp, "jack_forward_count"
                            ),
                            "bateria_no_jogo": _bateria_do_vpad(vp),
                            "battery_forwards": _contador_do_vpad(
                                vp, "battery_forward_count"
                            ),
                            "mic_button_forwards": _contador_do_vpad(
                                vp, "mic_button_count"
                            ),
                            **_o_microfone_do_jogo_no_vpad(vp),
                            "rumble_no_fisico": _par_de_motores(
                                getattr(vp, "rumble_no_fisico", None)
                            ),
                            "rumble_no_fisico_ha_s": _idade_ou_none(
                                getattr(vp, "rumble_no_fisico_ha_s", None)
                            ),
                            "visto_ha_s": _visto_ha_s(vp),
                            "audio_do_jogo_amostra": _audio_do_jogo_amostra(vp),
                            "motion_amostras": _amostras_do_leitor(motion_reader),
                        }
                    )
            result["rumble_ff"] = {
                "plays": ff_plays,
                "nao_nulos": ff_nao_nulos,
                "descartados": ff_descartados,
                "v2": ff_v2,
                "paradas": ff_paradas,
                "estranhos": ff_estranhos,
                "last_weak": ff_last[0],
                "last_strong": ff_last[1],
                "vpads": len(vpads),
                "per_vpad": per_vpad,
            }
            hotkey_cfg = getattr(
                getattr(self.daemon, "_hotkey_manager", None), "config", None
            )
            if hotkey_cfg is not None:
                buffer_ms = getattr(hotkey_cfg, "buffer_ms", None)
                passthrough = getattr(hotkey_cfg, "passthrough_in_emulation", None)
                if isinstance(buffer_ms, int) and not isinstance(buffer_ms, bool):
                    result["hotkey"] = {
                        "buffer_ms": buffer_ms,
                        "passthrough_in_emulation": bool(passthrough),
                    }
            result["mic_button_toggles_system"] = bool(
                getattr(daemon_cfg, "mic_button_toggles_system", True)
            )
            from hefesto_dualsense4unix.daemon.subsystems.bt_mic import uniqs_pedidos

            bt_mic_sub = getattr(self.daemon, "_bt_mic_subsystem", None)
            com_ponte: list[str] = []
            motivo = ""
            if bt_mic_sub is not None:
                with contextlib.suppress(Exception):
                    com_ponte = sorted(bt_mic_sub.uniqs_com_ponte())
                with contextlib.suppress(Exception):
                    motivo = str(bt_mic_sub.motivo)
            result["bt_mic"] = {
                "enabled": bool(uniqs_pedidos(daemon_cfg)),
                "running": bt_mic_sub is not None,
                "uniqs": com_ponte,
                "motivo": motivo,
            }
            rumble_active = getattr(daemon_cfg, "rumble_active", None)
            result["rumble_passthrough"] = rumble_active is None
            result["rumble_active"] = (
                [int(rumble_active[0]), int(rumble_active[1])]
                if rumble_active is not None
                else None
            )

        result["mic_da_mesa"] = recado_do_microfone.publicar(self.daemon)

        navegacao = self._navegacao_payload()
        if navegacao is not None:
            result["navegacao"] = navegacao

        _com_a_marca_do_f_hid(result)
        return result

    def _rota_do_rumble(self, uniq: Any, backend: Any) -> dict[str, Any] | None:
        alto_falante = getattr(self.daemon, "_alto_falante_subsystem", None)
        rota = getattr(alto_falante, "por_onde_vai_o_rumble", None)
        if backend != "uinput" or not isinstance(uniq, str) or not uniq or not callable(rota):
            return None
        resposta = rota(uniq)
        return dict(resposta) if isinstance(resposta, dict) else None

    def _enrich_controllers_per_controller(
        self, entries: list[dict[str, Any]], state: Any, *, entradas: bool = True
    ) -> None:
        from hefesto_dualsense4unix.daemon.o_recibo_dos_efeitos import recibo_do_controle

        node_by_uniq, written_by_uniq = self._os_nos_da_barra()

        nos_por_uniq: dict[str, str] = {}
        mapear = getattr(self.controller, "nos_hidraw_por_uniq", None)
        if callable(mapear):
            with contextlib.suppress(Exception):
                nos_por_uniq = dict(mapear() or {})

        snapshots = self._coop_live_snapshots()
        com_leitor_coop = self._coop_uniqs_com_leitor()
        vpad_by_uniq = self._coop_vpads_by_uniq()
        gp_dev = (
            getattr(self.daemon, "_gamepad_device", None)
            if self.daemon is not None
            else None
        )

        cartas = self._numeros_das_cartas(entries)
        for entry in entries:
            uniq = entry.get("uniq")
            uniq = uniq if isinstance(uniq, str) and uniq else None

            entry["player_slot"] = (
                cartas[uniq] if uniq in cartas else self._player_slot_for(uniq)
            )

            entry.update(self._identidade_publicada(entry, uniq))

            rgb, on, source = self._lightbar_for_uniq(
                uniq, node_by_uniq, written_by_uniq
            )
            entry["lightbar_rgb"] = list(rgb) if rgb is not None else None
            entry["lightbar_on"] = on
            entry["lightbar_source"] = source
            entry["lightbar_disputada"] = self._lightbar_disputada(uniq, nos_por_uniq)
            entry["nascimento"] = self._nascimento_para(uniq)
            entry.update(self._brilhos_acesos(uniq))

            if not entradas:
                pass
            elif entry.get("is_primary") and state is not None:
                entry["inputs"] = self._inputs_from_state(state)
            elif uniq is not None and uniq in snapshots:
                entry["inputs"] = self._inputs_from_snapshot(snapshots[uniq])
            else:
                entry["inputs"] = self._inputs_passivos(entry, uniq, com_leitor_coop)
            if entradas:
                self._merge_sensores(entry, uniq)
            else:
                self._merge_sensores(entry, uniq, ler_o_hub=False)
            self._merge_audio(entry, uniq)
            entry["efeitos"] = recibo_do_controle(self.daemon, self.controller, uniq)

            backend, motivo = (None, None)
            if entry.get("is_primary") and gp_dev is not None:
                backend, motivo = self._vpad_backend_motivo(gp_dev)
            elif uniq is not None and uniq in vpad_by_uniq:
                backend, motivo = vpad_by_uniq[uniq]
            entry["vpad_backend"] = backend
            entry["vpad_motivo"] = motivo
            entry["o_que_o_jogo_ve"] = self._o_que_o_jogo_ve_de(
                gp_dev
                if entry.get("is_primary") and gp_dev is not None
                else self._coop_vpad_de(uniq),
                uniq,
                entry.get("transport"),
            )

        self._agenda_de_identidade().esquecer_ausentes(
            {
                str(entry["uniq"])
                for entry in entries
                if entry.get("connected") and isinstance(entry.get("uniq"), str)
            }
        )

    def _identidade_publicada(
        self, entry: dict[str, Any], uniq: str | None
    ) -> dict[str, str | None]:
        declarado: str | None = None
        maquina = getattr(self.daemon, "_maquina", None) if self.daemon else None
        controles = getattr(maquina, "controles", None)
        if uniq and isinstance(controles, dict):
            declaracao = controles.get(uniq)
            bruto = getattr(declaracao, "cor", None)
            declarado = bruto.strip() if isinstance(bruto, str) and bruto.strip() else None

        de_fabrica = self._identidade_de_fabrica(uniq, entry)
        return {
            "serial": de_fabrica["serial"],
            "modelo": de_fabrica["modelo"],
            "nome_declarado": declarado,
        }

    def _identidade_de_fabrica(
        self, uniq: str | None, entry: dict[str, Any]
    ) -> dict[str, str | None]:
        vazio: dict[str, str | None] = {"serial": None, "modelo": None}
        if not uniq or not entry.get("connected"):
            return dict(vazio)
        cache = self._identidade_de_fabrica_cache
        if cache is None:
            cache = {}
            self._identidade_de_fabrica_cache = cache
        pronto = cache.get(uniq)
        if pronto is not None:
            return dict(pronto)
        dono = getattr(self, "daemon", None)
        registro: Any = getattr(dono, "identity_registry", None) if dono else None
        if getattr(registro, "pergunta_de_fabrica_armada", False) is True:
            achado = registro.identidade_de_fabrica(uniq)
            if achado is None:
                registro.agendar_a_pergunta_de_fabrica(uniq)
                return dict(vazio)
            serial = getattr(achado, "serial", None)
            nome = getattr(getattr(achado, "cor", None), "nome", None)
            return {
                "serial": serial if isinstance(serial, str) else None,
                "modelo": nome if isinstance(nome, str) else None,
            }
        if self._agenda_de_identidade().reservar(uniq):
            try:
                import threading

                threading.Thread(
                    target=self._perguntar_identidade,
                    args=(uniq,),
                    name=f"identidade-{uniq[:6]}",
                    daemon=True,
                ).start()
            except Exception:
                with contextlib.suppress(Exception):
                    from hefesto_dualsense4unix.integrations.cor_do_plastico import (
                        IdentidadeDeFabrica,
                    )

                    self._agenda_de_identidade().registrar(
                        uniq, IdentidadeDeFabrica(motivo="a thread não nasceu")
                    )
        return dict(vazio)

    def _agenda_de_identidade(self) -> Any:
        agenda = getattr(self, "_agenda_da_identidade", None)
        if agenda is None:
            from hefesto_dualsense4unix.integrations.cor_do_plastico import (
                AgendaDaPergunta,
            )

            agenda = AgendaDaPergunta()
            self._agenda_da_identidade = agenda
        return agenda

    def _perguntar_identidade(self, uniq: str) -> None:
        from hefesto_dualsense4unix.integrations.cor_do_plastico import (
            IdentidadeDeFabrica,
            ler_identidade_pelo_cabo,
        )

        achado = IdentidadeDeFabrica(motivo="a leitura não devolveu")
        try:
            achado = ler_identidade_pelo_cabo(uniq)
        except Exception as erro:
            achado = IdentidadeDeFabrica(motivo=f"a leitura levantou {type(erro).__name__}")
        finally:
            if achado.definitiva:
                cache = self._identidade_de_fabrica_cache
                if cache is None:
                    cache = {}
                    self._identidade_de_fabrica_cache = cache
                cache[uniq] = {
                    "serial": achado.serial,
                    "modelo": None if achado.cor is None else achado.cor.nome,
                }
            self._agenda_de_identidade().registrar(uniq, achado)

    def _merge_sensores(self, entry: dict[str, Any], uniq: str | None, *,
                        ler_o_hub: bool = True) -> None:
        inputs = entry.get("inputs")
        if uniq is None or (ler_o_hub and not isinstance(inputs, dict)):
            return
        hub = self._sensor_hub or self._garantir_sensor_hub()
        leitura: Any = None
        if ler_o_hub:
            with contextlib.suppress(Exception):
                leitura = hub.leitura(uniq)
        if isinstance(leitura, dict) and isinstance(inputs, dict):
            inputs.update(leitura)
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.core.virtual_motion import REGISTRO

            estado = REGISTRO.estado(uniq)
            entry["sensores"] = {
                "giroscopio_ligado": estado.giroscopio,
                "acelerometro_ligado": estado.acelerometro,
                "grab_do_movimento": self._grab_do_movimento(hub, uniq),
                "touchpad": "ligado" if REGISTRO.touchpad_ligado(uniq) else "desligado",
                "touchpad_alcance": _alcance_do_toque(getattr(self, "daemon", None)),
            }

    @staticmethod
    def _grab_do_movimento(hub: Any, uniq: str) -> str:
        perguntar = getattr(hub, "grab_do_movimento", None)
        if not callable(perguntar):
            return "desconhecido"
        try:
            return str(perguntar(uniq))
        except Exception:
            return "desconhecido"

    def _garantir_sensor_hub(self) -> Any:
        hub = self._sensor_hub
        if hub is None:
            from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub

            hub = SensorHub()
            hub.perguntar_ao_daemon(
                ha_jogo=self._ha_jogo_para_o_toque,
                toque_proprio_do_jogo=self._jogo_tem_toque_proprio,
            )
            self._sensor_hub = hub
        return hub

    def _ha_jogo_para_o_toque(self) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import ha_jogo

        return bool(self.daemon is not None and ha_jogo(self.daemon))

    def _jogo_tem_toque_proprio(self, uniq: str) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import mascara_efetiva

        if bool(getattr(self.daemon, "is_native_mode", bool)()):
            return not _na_steam(self)
        cfg = getattr(self.daemon, "config", None)
        da_sessao = str(getattr(cfg, "gamepad_flavor", "dualsense"))
        pad = bool(getattr(cfg, "gamepad_emulation_enabled", True)) and _no_jogo_em_foco(self)
        return str(mascara_efetiva(uniq, da_sessao)) == "dualsense" and pad

    def _inputs_passivos(
        self, entry: dict[str, Any], uniq: str | None, com_leitor_coop: set[str]
    ) -> dict[str, Any] | None:
        if uniq is None or entry.get("is_primary") or not entry.get("connected"):
            return None
        if uniq in com_leitor_coop:
            return None
        leitura: Any = None
        with contextlib.suppress(Exception):
            leitura = self._garantir_sensor_hub().entradas(uniq)
        return leitura if isinstance(leitura, dict) else None

    def _coop_uniqs_com_leitor(self) -> set[str]:
        coop = (
            getattr(self.daemon, "_coop_manager", None)
            if self.daemon is not None
            else None
        )
        players = getattr(coop, "_players", None) if coop is not None else None
        if not isinstance(players, dict):
            return set()
        return {
            mac
            for mac in players
            if isinstance(mac, str) and mac and not mac.startswith("path:")
        }

    def _merge_audio(self, entry: dict[str, Any], uniq: str | None) -> None:
        status: Any = None
        status_fn = getattr(self.controller, "audio_status_for", None)
        if callable(status_fn):
            with contextlib.suppress(Exception):
                status = status_fn(uniq)
        if isinstance(status, dict):
            dono_fn = getattr(self.controller, "microphone_mute_for", None)
            if callable(dono_fn):
                desejado: Any = None
                with contextlib.suppress(Exception):
                    desejado = dono_fn(uniq)
                status["mic_mudo_desejado"] = (
                    bool(desejado) if isinstance(desejado, bool) else None
                )
            from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
                canal_do_microfone,
            )

            lido = canal_do_microfone(uniq)
            if isinstance(lido, dict):
                status["canal_ativo"] = bool(lido.get("canal_ativo"))
                status["canal_mudo"] = lido.get("canal_mudo")
                status["volume_captura"] = lido.get("volume_captura")
                status["canal_fonte"] = lido.get("fonte")
                if isinstance(lido.get("saida_muda"), bool):
                    status["saida_muda"] = lido["saida_muda"]
            from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import (
                estado_da_luz_do_mic,
                quem_ouve_este_mic,
            )

            luz = estado_da_luz_do_mic(str(uniq or ""))
            if luz is not None:
                status["luz_do_mic"] = int(luz)
            _a_luz_do_jogo_no_controle(status, uniq)
            ouvintes = quem_ouve_este_mic(str(uniq or ""))
            if ouvintes is not None:
                status["ouvintes_do_mic"] = list(ouvintes)
            entry["audio"] = status

        speaker: Any = None
        speaker_fn = getattr(self.controller, "speaker_state_for", None)
        if callable(speaker_fn):
            with contextlib.suppress(Exception):
                speaker = speaker_fn(uniq)
        if not isinstance(speaker, dict):
            return
        volume = speaker.get("volume")
        if not isinstance(volume, int) or isinstance(volume, bool):
            return
        bloco: dict[str, Any] = {
            "volume": max(0, min(255, volume)),
            "muted": bool(speaker.get("muted")),
        }
        rota = speaker.get("rota")
        if isinstance(rota, int) and not isinstance(rota, bool):
            bloco["rota"] = rota
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            fonte_publicada,
        )

        fonte = fonte_publicada(str(uniq or ""))
        if fonte:
            bloco["fonte"] = fonte
        if isinstance(status, dict):
            bloco.update(status)
        entry["speaker"] = bloco
        inputs = entry.get("inputs")
        if isinstance(inputs, dict):
            inputs["speaker"] = dict(bloco)

    def _os_nos_da_barra(self) -> tuple[dict[str, Any], dict[str, tuple[int, int, int]]]:
        sysfs_map = getattr(self.controller, "_sysfs", None)
        written_map = getattr(self.controller, "_sysfs_written", None)
        node_by_uniq: dict[str, Any] = {}
        written_by_uniq: dict[str, tuple[int, int, int]] = {}
        if isinstance(sysfs_map, dict):
            for key, node in sysfs_map.items():
                uniq = _norm_uniq(key)
                if uniq is not None and node is not None:
                    node_by_uniq[uniq] = node
        if isinstance(written_map, dict):
            for key, raw in written_map.items():
                uniq = _norm_uniq(key)
                rgb = _rgb_or_none(raw)
                if uniq is not None and rgb is not None:
                    written_by_uniq[uniq] = rgb
        return node_by_uniq, written_by_uniq

    def luz_acesa_de(self, uniqs: list[str]) -> dict[str, tuple[int, int, int] | None]:
        nos, escritos = self._os_nos_da_barra()
        saida: dict[str, tuple[int, int, int] | None] = {}
        for uniq in uniqs:
            rgb, aceso, _fonte = self._lightbar_for_uniq(uniq, nos, escritos)
            saida[uniq] = None if rgb is None else (rgb if aceso else (0, 0, 0))
        return saida

    def _lightbar_for_uniq(
        self,
        uniq: str | None,
        node_by_uniq: dict[str, Any],
        written_by_uniq: dict[str, tuple[int, int, int]],
    ) -> tuple[tuple[int, int, int] | None, bool, str]:
        if uniq is not None:
            node = node_by_uniq.get(uniq)
            if node is not None and uniq in written_by_uniq:
                rgb, node_on = self._lightbar_read_cached(node)
                if rgb is not None:
                    return rgb, bool(node_on and rgb != (0, 0, 0)), "sysfs"
            resolved = getattr(self.controller, "resolved_led_for", None)
            if callable(resolved):
                rgb = None
                with contextlib.suppress(Exception):
                    rgb = _rgb_or_none(resolved(uniq))
                if rgb is not None:
                    return rgb, rgb != (0, 0, 0), "desired"
        return None, False, "desconhecida"

    def _brilhos_acesos(self, uniq: str | None) -> dict[str, Any]:
        from hefesto_dualsense4unix.core.led_control import BRILHOS_DAS_LUZES

        saida: dict[str, Any] = {"brilho_da_barra": None, "brilho_das_luzes": None}
        if uniq is None:
            return saida
        barra = getattr(self.controller, "brilho_da_barra_para", None)
        if callable(barra):
            with contextlib.suppress(Exception):
                brilho = barra(uniq)
                if isinstance(brilho, (int, float)) and not isinstance(brilho, bool):
                    saida["brilho_da_barra"] = max(0.0, min(1.0, float(brilho)))
        luzes = getattr(self.controller, "brilho_das_luzes_para", None)
        if callable(luzes):
            with contextlib.suppress(Exception):
                degrau = luzes(uniq)
                if isinstance(degrau, int) and not isinstance(degrau, bool):
                    saida["brilho_das_luzes"] = next(
                        (p for p, d in BRILHOS_DAS_LUZES.items() if d == degrau), None
                    )
        return saida

    def _lightbar_disputada(
        self, uniq: str | None, nos_por_uniq: dict[str, str]
    ) -> bool:
        if uniq is None:
            return False
        no = nos_por_uniq.get(uniq)
        if not no or self.daemon is None:
            return False
        sentinela = getattr(self.daemon, "_sentinela_de_escritor_cru", None)
        if not isinstance(sentinela, _escritor_cru.SentinelaDeEscritorCru):
            return False
        return bool(sentinela.veredito.segurado_de_fato(no))

    def _nascimento_para(self, uniq: str | None) -> dict[str, Any] | None:
        if uniq is None or self.daemon is None:
            return None
        cartorio = getattr(self.daemon, "_cartorio_do_nascimento", None)
        if not isinstance(cartorio, _sinal_da_barra.CartorioDoNascimento):
            return None
        carimbo = cartorio.do_uniq(uniq)
        if carimbo is None:
            return None
        return {
            "confianca": str(carimbo.confianca),
            "porque": str(carimbo.porque),
            "pede_reconexao": bool(carimbo.pede_reconexao),
            "instancia": str(carimbo.instancia),
            "hw_version": str(carimbo.hw_version),
            "firme": bool(carimbo.firme),
        }

    def _lightbar_read_cached(
        self, node: Any
    ) -> tuple[tuple[int, int, int] | None, bool]:
        cache = self._lightbar_read_cache
        if cache is None:
            cache = {}
            self._lightbar_read_cache = cache
        cache_key = str(getattr(node, "indicator_dir", "") or f"id:{id(node)}")
        if le_so_do_guardado.get():
            lida = self._a_barra_guardada(node).agora()
            return lida[0], lida[1]
        now = time.monotonic()
        hit = cache.get(cache_key)
        if hit is not None and (now - hit[0]) < _LIGHTBAR_READ_TTL_SEC:
            return hit[1], hit[2]
        return self._ler_a_barra_do_no(node, cache_key)

    def _ler_a_barra_do_no(
        self, node: Any, cache_key: str
    ) -> tuple[tuple[int, int, int] | None, bool]:
        cache = self._lightbar_read_cache
        if cache is None:
            cache = {}
            self._lightbar_read_cache = cache
        rgb: tuple[int, int, int] | None = None
        on = False
        with contextlib.suppress(Exception):
            rgb = _rgb_or_none(node.get_rgb())
        with contextlib.suppress(Exception):
            on = bool(node.is_on())
        if len(cache) > 64:
            cache.clear()
        cache[cache_key] = (time.monotonic(), rgb, on)
        return rgb, on

    def _numeros_das_cartas(self, entries: list[Any]) -> dict[str | None, int]:
        uniqs = [
            e["uniq"]
            for e in entries
            if isinstance(e, dict) and e.get("connected") and isinstance(e.get("uniq"), str)
        ]
        registry = getattr(self.daemon, "identity_registry", None) if self.daemon else None
        prever = getattr(registry, "numeros_ao_sentar", None)
        if not uniqs or not callable(prever):
            return {}
        bruto: Any = None
        with contextlib.suppress(Exception):
            bruto = prever(uniqs)
        if not isinstance(bruto, dict):
            return {}
        return {
            u: n for u, n in bruto.items()
            if isinstance(n, int) and not isinstance(n, bool) and n >= 1
        }

    def _player_slot_for(self, uniq: str | None) -> int | None:
        if uniq is None or self.daemon is None:
            return None
        registry = getattr(self.daemon, "identity_registry", None)
        slot_for = getattr(registry, "slot_for", None) if registry is not None else None
        if not callable(slot_for):
            return None
        raw: Any = None
        with contextlib.suppress(Exception):
            raw = slot_for(uniq, assign=False)
        if isinstance(raw, int) and not isinstance(raw, bool):
            return raw
        return None

    @staticmethod
    def _inputs_from_state(state: Any) -> dict[str, Any] | None:
        try:
            return {
                "lx": int(state.raw_lx),
                "ly": int(state.raw_ly),
                "rx": int(state.raw_rx),
                "ry": int(state.raw_ry),
                "l2_raw": int(state.l2_raw),
                "r2_raw": int(state.r2_raw),
                "buttons": sorted(state.buttons_pressed),
            }
        except (AttributeError, TypeError, ValueError):
            return None

    @staticmethod
    def _inputs_from_snapshot(snap: Any) -> dict[str, Any] | None:
        try:
            return {
                "lx": int(snap.lx),
                "ly": int(snap.ly),
                "rx": int(snap.rx),
                "ry": int(snap.ry),
                "l2_raw": int(snap.l2_raw),
                "r2_raw": int(snap.r2_raw),
                "buttons": sorted(snap.buttons_pressed),
            }
        except (AttributeError, TypeError, ValueError):
            return None

    def _coop_live_snapshots(self) -> dict[str, Any]:
        coop = (
            getattr(self.daemon, "_coop_manager", None)
            if self.daemon is not None
            else None
        )
        live = getattr(coop, "live_snapshots", None) if coop is not None else None
        if not callable(live):
            return {}
        out: Any = None
        with contextlib.suppress(Exception):
            out = live()
        return out if isinstance(out, dict) else {}

    def _coop_vpads_by_uniq(self) -> dict[str, tuple[str | None, str | None]]:
        coop = (
            getattr(self.daemon, "_coop_manager", None)
            if self.daemon is not None
            else None
        )
        players = getattr(coop, "_players", None) if coop is not None else None
        if not isinstance(players, dict):
            return {}
        out: dict[str, tuple[str | None, str | None]] = {}
        for mac, player in players.items():
            if not isinstance(mac, str) or mac.startswith("path:"):
                continue
            vpad = getattr(player, "vpad", None)
            if vpad is None:
                continue
            out[mac] = self._vpad_backend_motivo(vpad)
        return out

    @staticmethod
    def _vpad_backend_motivo(vpad: Any) -> tuple[str | None, str | None]:
        from hefesto_dualsense4unix.integrations.virtual_pad import motivo_da_degradacao

        raw_backend = getattr(vpad, "backend", None)
        backend = raw_backend if isinstance(raw_backend, str) and raw_backend else None
        return backend, motivo_da_degradacao(vpad)

    def _coop_vpad_de(self, uniq: str | None) -> Any:
        coop = getattr(self.daemon, "_coop_manager", None) if self.daemon is not None else None
        players = getattr(coop, "_players", None) if coop is not None else None
        if not uniq or not isinstance(players, dict):
            return None
        return getattr(players.get(uniq), "vpad", None)

    def _o_que_o_jogo_ve_de(
        self, vpad: Any, uniq: str | None, transporte: object
    ) -> dict[str, Any] | None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as roteador
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
        from hefesto_dualsense4unix.integrations.o_que_o_jogo_ve import o_que_o_jogo_ve

        store, sensores = getattr(self, "store", None), REGISTRO.estado(uniq)
        movimento = roteador.da_peca(store, uniq, roteador.ativo(store))
        if (movimento is not None and uniq
                and self._o_que_falta_ao_movimento(uniq, idade_aceita=5.0) is not None):
            movimento = replace(movimento, destino=roteador.DESTINO_NENHUM)
        return o_que_o_jogo_ve(
            vpad, movimento,
            transporte=transporte,
            giro_ligado=sensores.giroscopio,
            toque_ligado=REGISTRO.touchpad_ligado(uniq),
        )


    _AUTHORITY_VALUES = ("game", "daemon", "unknown")

    def _game_signal_snapshot(self) -> dict[str, Any]:
        authority_raw = (
            getattr(self.daemon, "display_authority", None)
            if self.daemon is not None
            else None
        )
        wired = isinstance(authority_raw, str) and authority_raw in self._AUTHORITY_VALUES
        authority = authority_raw if wired else "unknown"

        evidencia: str | None = None
        motivo: str | None = None if wired else "sinal_nao_wireado"
        desde: float | None = None
        degradado = authority == "unknown"

        diag_source = (
            getattr(self.daemon, "_game_signal", None)
            if self.daemon is not None
            else None
        )
        diagnostico = getattr(diag_source, "diagnostico", None)
        if callable(diagnostico):
            with contextlib.suppress(Exception):
                raw_diag = diagnostico()
                if isinstance(raw_diag, dict):
                    evidencia = _as_str_or_none(raw_diag.get("evidencia"))
                    motivo = _as_str_or_none(raw_diag.get("motivo")) or motivo
                    desde_raw = raw_diag.get("desde")
                    if isinstance(desde_raw, (int, float)) and not isinstance(
                        desde_raw, bool
                    ):
                        desde = float(desde_raw)
                    degradado_raw = raw_diag.get("degradado")
                    if isinstance(degradado_raw, bool):
                        degradado = degradado_raw

        return {
            "authority": authority,
            "evidencia": evidencia,
            "motivo": motivo,
            "desde": desde,
            "degradado": degradado,
        }


    def _perfil_que_nao_entrou(self) -> list[dict[str, str]]:
        from hefesto_dualsense4unix.daemon.launch_env import steam_appid_from_wm_class

        def _txt(nome: str) -> str:
            valor = getattr(self.store, nome, None)
            return valor if isinstance(valor, str) else ""

        leitura = self._perfil_mudo_lido
        wm_class = _txt("window_detect_current_class")
        if steam_appid_from_wm_class(wm_class) is None:
            leitura.esquecer()
            return []
        chave = (wm_class, _txt("window_detect_current_name"), _txt("window_detect_current_exe"))
        achados = leitura.agora(*chave)
        return achados if leitura.e_de(*chave) else []

    def _wrapper_used_now(self) -> bool | None:
        from hefesto_dualsense4unix.daemon.launch_env import (
            steam_appid_from_wm_class,
            wrapper_used_state,
        )

        wm_class = getattr(self.store, "window_detect_last_class", None)
        appid = steam_appid_from_wm_class(
            wm_class if isinstance(wm_class, str) else None
        )
        if appid is None:
            self._wrapper_first_seen = None
            return None
        first = self._wrapper_first_seen
        if first is None or first[0] != appid:
            first = (appid, time.time())
            self._wrapper_first_seen = first
            self._marker_lido.esquecer()
        marker = self._wrapper_marker_cached()
        if not self._marker_lido.ja_leu():
            return None
        return wrapper_used_state(appid=appid, marker=marker, first_seen_epoch=first[1])

    @staticmethod
    async def _receitas_do_pedido(params: Any) -> dict[str, dict[str, str]] | None:
        if not isinstance(params, dict) or params.get("appid") is params.get("jogo") is None:
            return None
        from hefesto_dualsense4unix.daemon import launch_env

        return await asyncio.to_thread(launch_env._receitas_dos_jogos)

    async def _folha_do_pedido(self, params: Any) -> Any:
        if not isinstance(params, dict) or params.get("appid") is params.get("jogo") is None:
            return None
        from hefesto_dualsense4unix.daemon import launch_env

        try:
            return await asyncio.to_thread(launch_env.a_folha_do_pedido, self.daemon)
        except Exception as exc:
            logger.warning("launch_folha_do_pedido_falhou", err=str(exc))
            return None

    def _agendar_arming_do_launch(
        self, params: Any = None, receitas: dict[str, dict[str, str]] | None = None,
        folha: Any = None,
    ) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon import launch_env

        ambiente = launch_env.o_ambiente_no_status(self.daemon, params, receitas, folha)
        if self.daemon is None:
            return ambiente
        marker = self._wrapper_marker_cached()
        if marker is None or (time.time() - marker[1]) > launch_env.LAUNCH_ARM_WINDOW_SEC:
            return ambiente
        if getattr(self.daemon, "_launch_armed_for", None) == marker:
            return ambiente
        with contextlib.suppress(RuntimeError):
            tarefa = asyncio.get_running_loop().create_task(self._armar_launch())
            self._launch_arm_task = tarefa
            tarefa.add_done_callback(lambda _t: setattr(self, "_launch_arm_task", None))
        return ambiente

    async def _armar_launch(self) -> None:
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.launch_env import (
                a_folha_com_o_arme,
                arm_launch_profile,
            )

            folha = await asyncio.to_thread(a_folha_com_o_arme, self.daemon)
            resultado = arm_launch_profile(self.daemon, folha=folha)
            if isinstance(resultado, dict) and resultado.get("armado"):
                logger.info(
                    "launch_arm_pelo_ping_do_wrapper",
                    appid=resultado.get("appid"),
                    profile=resultado.get("profile"),
                    convergiu=resultado.get("convergiu"),
                    divergente=resultado.get("divergente"),
                )

    def _pontes_confirmadas_no_tique(self) -> dict[str, Any]:
        return cast("dict[str, Any]", self._pontes_lidas.agora())

    def _ler_os_motores(self, _perfil: str | None = None) -> dict[str, dict[str, int]]:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import _motores_do_perfil_ativo

        return {
            uniq: {"forte_pct": par[0], "fraco_pct": par[1]}
            for uniq, par in _motores_do_perfil_ativo(self.daemon).items()
        }

    def _wrapper_marker_cached(self) -> tuple[int, int] | None:
        return cast("tuple[int, int] | None", self._marker_lido.agora())

    def _no_do_vpad_cached(
        self, uniq: str | None, nome: str | None
    ) -> dict[str, Any]:
        chave = ((uniq or "").strip().casefold(), (nome or "").strip())
        if chave == ("", ""):
            return dict(NO_DESCONHECIDO)
        if le_so_do_guardado.get():
            leitura = self._o_no_guardado(uniq, nome)
            return dict(leitura.agora()) if leitura is not None else dict(NO_DESCONHECIDO)
        return self._ler_o_no_do_vpad(uniq, nome)

    def _ler_o_no_do_vpad(self, uniq: str | None, nome: str | None) -> dict[str, Any]:
        chave = ((uniq or "").strip().casefold(), (nome or "").strip())
        from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
        from hefesto_dualsense4unix.integrations import no_do_vpad as _ndv

        dono = _ode.dono_armado()
        ficha = None if dono is None else dono.ficha(
            (_ndv.RAIZ_DEV_INPUT, _ode.NOMES), (_ndv.RAIZ_DEV, _ode.NOMES)
        )
        cache = self._no_do_vpad_cache
        if cache is None:
            cache = self._no_do_vpad_cache = {}
        hit, now = cache.get(chave), time.monotonic()
        valido = hit is not None and (
            hit[1] == ficha if ficha is not None else now - hit[0] < _NO_DO_VPAD_TTL_SEC
        )
        if hit is not None and valido and no_ainda_vale(hit[2]):
            return dict(hit[2])
        no = resolver_no_do_vpad(uniq=uniq, nome=nome)
        cache[chave] = (now, ficha, no)
        return dict(no)


    def _controles_sem_driver_payload(self) -> dict[str, Any]:
        if le_so_do_guardado.get():
            lido = self._sem_driver_lido.agora()
            return {"quantidade": lido["quantidade"], "ids": list(lido["ids"])}
        return self._ler_os_controles_sem_driver()

    def _ler_os_controles_sem_driver(self) -> dict[str, Any]:
        now = time.monotonic()
        hit = self._hid_orfaos_cache
        if hit is not None and (now - hit[0]) < _HID_ORFAOS_TTL_SEC:
            ids = hit[1]
        else:
            ids = dualsense_sem_driver()
            self._hid_orfaos_cache = (now, ids)
        return {"quantidade": len(ids), "ids": list(ids)}

    async def _handle_controller_list(self, params: dict[str, Any]) -> dict[str, Any]:
        external_raw = params.get("external", False)
        if not isinstance(external_raw, bool):
            raise ValueError("controller.list: 'external' precisa ser boolean")
        describe = getattr(self.controller, "describe_controllers", None)
        if callable(describe):
            result: dict[str, Any] = {"controllers": describe()}
            self._carimbar_o_numero(result["controllers"])
        else:
            connected = self.controller.is_connected()
            result = {
                "controllers": [
                    {
                        "connected": connected,
                        "transport": self.controller.get_transport() if connected else None,
                    }
                ]
            }
        if external_raw:
            ds_count = sum(
                1
                for c in result["controllers"]
                if isinstance(c, dict) and c.get("connected")
            )
            registry = (
                getattr(self.daemon, "external_registry", None)
                if self.daemon is not None
                else None
            )
            peek = getattr(registry, "peek", None) if registry is not None else None
            resolver = peek if callable(peek) else None
            result["external"] = _a_mira_dos_externos(
                self, await asyncio.to_thread(_external_inventory, ds_count, resolver)
            )
        return result

    def _indice_do_alvo(self, *, jogador: int | None, uniq: str | None) -> int:
        describe = getattr(self.controller, "describe_controllers", None)
        entradas = describe() if callable(describe) else []
        if not isinstance(entradas, list):
            entradas = []
        entradas = [e for e in entradas if isinstance(e, dict)]
        self._carimbar_o_numero(entradas)
        if uniq is not None:
            from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

            procurado = (norm_mac(uniq) or "").lower()
            for entrada in entradas:
                if (norm_mac(str(entrada.get("uniq") or "")) or "").lower() == procurado:
                    indice = entrada.get("index")
                    if isinstance(indice, int) and not isinstance(indice, bool):
                        return indice
            raise ValueError(
                "controller.target.set: este controle não está na mesa"
            )
        for entrada in entradas:
            if entrada.get("numero") == jogador:
                indice = entrada.get("index")
                if isinstance(indice, int) and not isinstance(indice, bool):
                    return indice
        na_mesa = sorted(
            n for n in (e.get("numero") for e in entradas) if isinstance(n, int)
        )
        raise ValueError(
            f"controller.target.set: não há Controle {jogador} na mesa"
            + (f" — há {na_mesa}" if na_mesa else "")
        )

    def _carimbar_o_numero(self, entries: Any) -> None:
        if not isinstance(entries, list):
            return
        cartas = self._numeros_das_cartas(entries)
        for entrada in entries:
            if not isinstance(entrada, dict):
                continue
            with contextlib.suppress(Exception):
                if not isinstance(entrada.get("player_slot"), int) or isinstance(
                    entrada.get("player_slot"), bool
                ):
                    uniq = entrada.get("uniq")
                    entrada["player_slot"] = (
                        cartas[uniq] if uniq in cartas else self._player_slot_for(uniq)
                    )
                entrada["numero"] = _numero_de_exibicao(entrada)

    async def _handle_controller_target_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        index = params.get("index")
        jogador = params.get("jogador")
        uniq = params.get("uniq")
        if index is not None and (isinstance(index, bool) or not isinstance(index, int)):
            raise ValueError("controller.target.set: 'index' precisa ser int ou null")
        if jogador is not None and (
            isinstance(jogador, bool) or not isinstance(jogador, int)
        ):
            raise ValueError("controller.target.set: 'jogador' precisa ser int ou null")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("controller.target.set: 'uniq' precisa ser texto ou null")
        dados = [p for p in ("index", "jogador", "uniq") if params.get(p) is not None]
        if len(dados) > 1:
            raise ValueError(
                "controller.target.set: mande UM alvo só — "
                + ", ".join(dados)
                + " vieram juntos"
            )
        if jogador is not None or uniq is not None:
            index = self._indice_do_alvo(jogador=jogador, uniq=uniq)
        setter = getattr(self.controller, "set_output_target", None)
        if not callable(setter):
            return {"status": "ok", "target_index": None}
        effective = setter(index)
        target_index = (
            effective if isinstance(effective, int) and not isinstance(effective, bool) else None
        )
        return {"status": "ok", "target_index": target_index}


    async def _handle_lightbar_reset(self, params: dict[str, Any]) -> dict[str, Any]:
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("lightbar.reset: 'uniq' precisa ser texto")
        enviar = getattr(self.controller, "enviar_release_leds", None)
        if not callable(enviar):
            raise RuntimeError("backend sem suporte a lightbar.reset")
        enviados = enviar(uniq=uniq)
        return {"status": "ok", "enviados": enviados}

    async def _handle_debug_player_leds(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        suprimir = params.get("suprimir")
        if not isinstance(suprimir, bool):
            raise ValueError("debug.player_leds exige 'suprimir' booleano")
        alternar = getattr(self.controller, "suprimir_player_leds", None)
        if not callable(alternar):
            raise RuntimeError("backend sem suporte a debug.player_leds")
        return {"status": "ok", "suprimir": bool(alternar(suprimir))}

    async def _handle_rumble_set(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon.subsystems.rumble import (
            MOTIVO_ALVO_FORA_DA_MESA,
            MOTIVO_MODO_NATIVO_MANDA_NOS_MOTORES,
            RUMBLE_APLICADO,
            RUMBLE_RECUSADO_ALVO_AUSENTE,
            RUMBLE_RECUSADO_MODO_NATIVO,
            escrever_com_a_forca,
            escrever_rumble_no_dono,
            fixar_par,
            modo_nativo_manda_nos_motores,
        )

        weak = params.get("weak")
        strong = params.get("strong")
        if not isinstance(weak, int) or not isinstance(strong, int):
            raise ValueError("rumble.set exige 'weak' e 'strong' inteiros 0-255")
        weak = max(0, min(255, weak))
        strong = max(0, min(255, strong))
        uniq = _uniq_do_rumble(params, "rumble.set")
        anotar_quem_pede_a_vibracao(
            self, "rumble.set", uniq or uniq_do_alvo_de_output(self.controller), (weak, strong)
        )
        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        if modo_nativo_manda_nos_motores(self.daemon):
            par_de_pe = getattr(daemon_cfg, "rumble_active", None)
            logger.warning(
                "rumble_set_recusado_modo_nativo",
                weak=weak,
                strong=strong,
                par_de_pe=par_de_pe,
            )
            return {
                "status": "recusado",
                "desfecho": RUMBLE_RECUSADO_MODO_NATIVO,
                "motivo": MOTIVO_MODO_NATIVO_MANDA_NOS_MOTORES,
                "weak": par_de_pe[0] if par_de_pe else 0,
                "strong": par_de_pe[1] if par_de_pe else 0,
                "passthrough": par_de_pe is None,
            }
        if uniq is not None:
            eff_weak, eff_strong = apply_rumble_policy(self.daemon, weak, strong, uniq)
            mirar = getattr(self.controller, "set_rumble_for", None)
            if not callable(mirar) or not mirar(uniq, eff_weak, eff_strong):
                logger.warning(
                    "rumble_set_recusado_alvo_ausente", weak=weak, strong=strong,
                    alvo=uniq, par_de_pe=None,
                )
                return {
                    "status": "recusado",
                    "desfecho": RUMBLE_RECUSADO_ALVO_AUSENTE,
                    "motivo": MOTIVO_ALVO_FORA_DA_MESA,
                    "weak": 0,
                    "strong": 0,
                    "passthrough": True,
                }
            if daemon_cfg is not None:
                fixar_par(
                    daemon_cfg, uniq, weak, strong, time.monotonic(), so_este=True
                )
            return {
                "status": "ok",
                "desfecho": RUMBLE_APLICADO,
                "weak": weak,
                "strong": strong,
            }
        alvo_ausente_fn = getattr(self.controller, "alvo_de_output_ausente", None)
        alvo_ausente = alvo_ausente_fn() if callable(alvo_ausente_fn) else None
        if isinstance(alvo_ausente, str) and alvo_ausente:
            par_de_pe = getattr(daemon_cfg, "rumble_active", None)
            logger.warning(
                "rumble_set_recusado_alvo_ausente",
                weak=weak,
                strong=strong,
                alvo=alvo_ausente,
                par_de_pe=par_de_pe,
            )
            return {
                "status": "recusado",
                "desfecho": RUMBLE_RECUSADO_ALVO_AUSENTE,
                "motivo": MOTIVO_ALVO_FORA_DA_MESA,
                "weak": par_de_pe[0] if par_de_pe else 0,
                "strong": par_de_pe[1] if par_de_pe else 0,
                "passthrough": par_de_pe is None,
            }
        if daemon_cfg is not None:
            dono = uniq_do_alvo_de_output(self.controller)
            for largado in fixar_par(
                daemon_cfg, dono, weak, strong, time.monotonic(), so_este=False
            ):
                escrever_rumble_no_dono(self.controller, largado, 0, 0)
        escrever_com_a_forca(self.daemon, None, weak, strong)
        return {
            "status": "ok",
            "desfecho": RUMBLE_APLICADO,
            "weak": weak,
            "strong": strong,
        }

    async def _handle_rumble_stop(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon.subsystems.rumble import (
            MOTIVO_MODO_NATIVO_SOLTOU_O_PAR,
            RUMBLE_PARADO,
            RUMBLE_SOLTO_NO_MODO_NATIVO,
            escrever_rumble_no_dono,
            fixar_par,
            modo_nativo_manda_nos_motores,
            silenciar_dono_abandonado,
            soltar_todos,
        )

        uniq = _uniq_do_rumble(params, "rumble.stop")
        anotar_quem_pede_a_vibracao(
            self, "rumble.stop", uniq or uniq_do_alvo_de_output(self.controller), ("parar",)
        )
        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        dono_de_agora = uniq if uniq is not None else uniq_do_alvo_de_output(self.controller)
        if modo_nativo_manda_nos_motores(self.daemon):
            par_solto = getattr(daemon_cfg, "rumble_active", None)
            if daemon_cfg is not None:
                soltar_todos(daemon_cfg)
                daemon_cfg.rumble_dono_vibrando = None
            with contextlib.suppress(Exception):
                self.controller.set_rumble(weak=0, strong=0)
            logger.warning(
                "rumble_stop_soltou_o_par_no_modo_nativo",
                par_solto=par_solto,
            )
            return {
                "status": "ok",
                "desfecho": RUMBLE_SOLTO_NO_MODO_NATIVO,
                "motivo": MOTIVO_MODO_NATIVO_SOLTOU_O_PAR,
                "passthrough": True,
            }
        if uniq is not None:
            if daemon_cfg is not None:
                fixar_par(daemon_cfg, uniq, 0, 0, time.monotonic(), so_este=True)
            escrever_rumble_no_dono(self.controller, uniq, 0, 0)
            return {"status": "ok", "desfecho": RUMBLE_PARADO}
        if daemon_cfg is not None:
            par_velho = getattr(daemon_cfg, "rumble_active", None)
            dono_velho = getattr(daemon_cfg, "rumble_active_uniq", None)
            for largado in fixar_par(
                daemon_cfg, dono_de_agora, 0, 0, time.monotonic(), so_este=False
            ):
                escrever_rumble_no_dono(self.controller, largado, 0, 0)
            if par_velho is not None and any(par_velho):
                silenciar_dono_abandonado(self.controller, dono_velho, dono_de_agora)
            daemon_cfg.rumble_dono_vibrando = None
        self.controller.set_rumble(weak=0, strong=0)
        return {"status": "ok", "desfecho": RUMBLE_PARADO}

    async def _handle_rumble_passthrough(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon.subsystems.rumble import (
            devolver_os_motores_ao_jogo,
            donos_de_pe,
            soltar_par,
        )

        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("rumble.passthrough exige 'enabled' boolean")
        uniq = _uniq_do_rumble(params, "rumble.passthrough")
        anotar_quem_pede_a_vibracao(self, "rumble.passthrough", uniq, ("soltar", enabled))
        if enabled:
            daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
            if daemon_cfg is not None:
                soltos = [uniq] if uniq is not None else donos_de_pe(daemon_cfg)
                for dono in soltos:
                    soltar_par(daemon_cfg, dono)
                devolver_os_motores_ao_jogo(self.daemon, soltos)
        return {"status": "ok", "passthrough": enabled}

    async def _handle_rumble_policy_set(self, params: dict[str, Any]) -> dict[str, Any]:
        policy = params.get("policy")
        valid_policies = ("economia", "balanceado", "max", "auto", "custom")
        if policy not in valid_policies:
            raise ValueError(
                f"rumble.policy_set: policy deve ser um de {valid_policies}"
            )
        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        if daemon_cfg is None:
            raise ValueError("daemon não disponível para alterar política de rumble")
        daemon_cfg.rumble_policy = policy
        self._mark_rumble_policy_manual()
        logger.info("rumble_policy_alterada", policy=policy)
        return {"status": "ok", "policy": policy}

    async def _handle_rumble_policy_custom(self, params: dict[str, Any]) -> dict[str, Any]:
        mult_raw = params.get("mult")
        try:
            mult = float(mult_raw)  # type: ignore[arg-type]
        except (TypeError, ValueError) as exc:
            raise ValueError("rumble.policy_custom: 'mult' precisa ser float") from exc
        if not (0.0 <= mult <= RUMBLE_CUSTOM_MULT_MAX):
            raise ValueError(
                f"rumble.policy_custom: mult fora de [0.0, {RUMBLE_CUSTOM_MULT_MAX}]: {mult}"
            )
        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        if daemon_cfg is None:
            raise ValueError("daemon não disponível para alterar política de rumble")
        daemon_cfg.rumble_policy = "custom"
        daemon_cfg.rumble_policy_custom_mult = mult
        self._mark_rumble_policy_manual()
        logger.info("rumble_policy_custom_definida", mult=mult)
        return {"status": "ok", "mult": mult}

    @staticmethod
    def _chave_de_peca_que_grava(alvo: str) -> str | None:
        from hefesto_dualsense4unix.profiles.manager import chave_de_peca_que_grava

        return chave_de_peca_que_grava(alvo)

    def _perfil_que_grava(self) -> str | None:
        from hefesto_dualsense4unix.profiles.manager import nome_do_perfil_que_grava

        return nome_do_perfil_que_grava(getattr(self.store, "active_profile", None))

    async def _handle_rumble_motores_set(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO
        from hefesto_dualsense4unix.profiles.formas_de_haptica import (
            ESCOLHAS as FORMAS_DE_HAPTICA,
        )
        from hefesto_dualsense4unix.profiles.formas_de_haptica import (
            VIBRA_COM,
            VIBRA_COM_TUDO,
            escolha_que_vale,
        )
        from hefesto_dualsense4unix.profiles.manager import sob_a_trava_do_perfil
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            chave_no_perfil,
            gravar_pelo_gesto,
        )
        from hefesto_dualsense4unix.profiles.schema import (
            ESCOLHAS_DE_IMERSAO,
            HAPTICA_PCT_MAX,
            HAPTICA_PCT_PADRAO,
            MOTOR_PCT_MAX,
            ControllerOverrides,
            ControllerRumbleOverride,
            pct_da_haptica,
        )

        pedidos: dict[str, int] = {}
        for campo, chave_ipc, teto in (
            ("motor_forte_pct", "forte_pct", MOTOR_PCT_MAX),
            ("motor_fraco_pct", "fraco_pct", MOTOR_PCT_MAX),
            ("haptica", "haptica_pct", HAPTICA_PCT_MAX),
        ):
            if chave_ipc not in params:
                continue
            valor = params.get(chave_ipc)
            if not isinstance(valor, int) or isinstance(valor, bool):
                raise ValueError(
                    f"rumble.motores.set: '{chave_ipc}' precisa ser inteiro 0-{teto}"
                )
            pedidos[campo] = valor
        escolhas: dict[str, str] = {}
        for campo, vocabulario in (
            ("efeito_haptico", FORMAS_DE_HAPTICA),
            ("efeito_imersao", ESCOLHAS_DE_IMERSAO),
            ("vibra_com", VIBRA_COM),
        ):
            if campo not in params:
                continue
            valor = params.get(campo)
            if not isinstance(valor, str) or valor not in vocabulario:
                raise ValueError(
                    f"rumble.motores.set: '{campo}' precisa ser uma de {', '.join(vocabulario)}"
                )
            escolhas[campo] = valor
        if not pedidos and not escolhas:
            raise ValueError(
                "rumble.motores.set exige ao menos um de 'forte_pct', 'fraco_pct', "
                "'haptica_pct', 'efeito_haptico', 'efeito_imersao' ou 'vibra_com' — campo omitido "
                "NÃO mexe naquela barra"
            )
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("rumble.motores.set: 'uniq' precisa ser string ou omitido")
        ControllerRumbleOverride.model_validate({**pedidos, **escolhas})

        alvo = uniq or self._uniq_do_primario()
        anotar_quem_pede_a_vibracao(
            self, "rumble.motores.set", alvo, tuple(sorted({**pedidos, **escolhas}.items()))
        )
        if not alvo:
            return {
                "status": "sem_controle",
                "uniq": None,
                "motivo": (
                    "não há controle na mesa para guardar a barra de motor — a "
                    "barra é POR PEÇA, e cair no primeiro da lista é o que "
                    "faria a mesa cheia escrever sempre no mesmo"
                ),
            }
        chave = self._chave_de_peca_que_grava(alvo)
        if not chave:
            return {
                "status": "sem_endereco",
                "uniq": alvo,
                "motivo": (
                    f"{alvo!r} não é um endereço de rádio de uma peça de "
                    "plástico — sem MAC não há como mirar uma peça, e gravar "
                    "sob uma chave que o motor nunca casa faria a escolha "
                    "sumir calada"
                ),
            }
        nome = self._perfil_que_grava() or ""
        visto: dict[str, Any] = {}

        def _com_as_barras(perfil: Any) -> Any:
            visto["estilo"] = getattr(perfil, "estilo", None)
            atuais = dict(perfil.controllers or {})
            original = chave_no_perfil(perfil, chave)
            dele = atuais.get(original) or ControllerOverrides()
            antes = dele.rumble
            campos: dict[str, Any] = (
                dict(antes.model_dump(exclude_unset=True)) if antes is not None else {}
            )
            for campo, valor in pedidos.items():
                padrao = HAPTICA_PCT_PADRAO if campo == "haptica" else MOTOR_PCT_PADRAO
                if valor == padrao:
                    campos.pop(campo, None)
                else:
                    campos[campo] = valor
            for campo, escolha in escolhas.items():
                if campo == "vibra_com" and escolha == VIBRA_COM_TUDO:
                    campos.pop(campo, None)
                else:
                    campos[campo] = escolha
            novo = ControllerRumbleOverride.model_validate(campos) if campos else None
            visto["novo"] = novo
            antes_campos = (
                dict(antes.model_dump(exclude_unset=True)) if antes is not None else None
            )
            if antes_campos == (dict(campos) if campos else None):
                return None
            visto["gravado"] = True
            atuais[original] = dele.model_copy(update={"rumble": novo})
            return perfil.model_copy(update={"controllers": atuais})

        onde, _ = await asyncio.to_thread(
            sob_a_trava_do_perfil, gravar_pelo_gesto, "vibracao", nome, _com_as_barras,
            uniq=chave, origem="rumble.motores.set",
        )
        efetivos = self._pcts_efetivos(visto.get("novo"))
        haptica = pct_da_haptica(visto.get("novo"))
        efeitos = {
            campo: escolha_que_vale(
                getattr(visto.get("novo"), campo, None), visto.get("estilo"), vocabulario
            )
            for campo, vocabulario in (
                ("efeito_haptico", FORMAS_DE_HAPTICA),
                ("efeito_imersao", ESCOLHAS_DE_IMERSAO),
            )
        }
        efeitos["vibra_com"] = getattr(visto.get("novo"), "vibra_com", None) or VIBRA_COM_TUDO
        if not visto.get("gravado"):
            logger.info("rumble_motores_sem_mudanca", uniq=chave, perfil=nome, onde=onde)
            return {
                "status": "ok",
                "uniq": alvo,
                "perfil": nome or None,
                "onde": onde,
                "gravado": False,
                "forte_pct": efetivos[0],
                "fraco_pct": efetivos[1],
                "haptica_pct": haptica,
                **efeitos,
            }
        if self.daemon is not None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                esquecer_motores_do_perfil,
            )

            await self._motores_lidos.sem_leitura_correndo()
            esquecer_motores_do_perfil(self.daemon)
            await self._motores_lidos.de_novo()
        GANHO.ler_do_daemon(self.daemon, forcar=True)
        logger.info(
            "rumble_motores_gravados",
            uniq=chave,
            perfil=nome,
            onde=onde,
            forte_pct=efetivos[0],
            fraco_pct=efetivos[1],
            haptica_pct=haptica,
        )
        return {
            "status": "ok",
            "uniq": alvo,
            "perfil": nome or None,
            "onde": onde,
            "gravado": True,
            "forte_pct": efetivos[0],
            "fraco_pct": efetivos[1],
            "haptica_pct": haptica,
            **efeitos,
        }

    async def _handle_sensor_set(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
        from hefesto_dualsense4unix.profiles.schema import (
            ControllerOverrides,
            ControllerSensoresOverride,
        )

        pedidos: dict[str, bool] = {}
        for campo in ("giroscopio", "acelerometro"):
            if campo not in params:
                continue
            valor = params.get(campo)
            if not isinstance(valor, bool):
                raise ValueError(
                    f"sensor.set: '{campo}' precisa ser boolean — true liga o "
                    "sensor para o jogo, false o desliga"
                )
            pedidos[campo] = valor
        toque = params.get("touchpad")
        if "touchpad" in params and toque not in ("ligado", "desligado"):
            raise ValueError("sensor.set: 'touchpad' precisa ser 'ligado' ou 'desligado'")
        if not pedidos and toque is None:
            raise ValueError(
                "sensor.set exige ao menos um de 'giroscopio', 'acelerometro' ou "
                "'touchpad' — campo omitido NÃO mexe naquele sensor"
            )
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("sensor.set: 'uniq' precisa ser string ou omitido")

        alvo = uniq or self._uniq_do_primario()
        if not alvo:
            return {
                "status": "sem_controle",
                "uniq": None,
                "motivo": (
                    "não há controle na mesa para desligar sensor — o "
                    "interruptor é POR PEÇA, e cair no primeiro da lista é o "
                    "que faria a mesa cheia desligar sempre o mesmo giro"
                ),
            }
        chave = self._chave_de_peca_que_grava(alvo)
        if not chave:
            return {
                "status": "sem_endereco",
                "uniq": alvo,
                "motivo": (
                    f"{alvo!r} não é um endereço de rádio de uma peça de "
                    "plástico — sem MAC não há como mirar um sensor, e "
                    "desligar sob uma chave que o report nunca casa faria a "
                    "escolha sumir calada"
                ),
            }

        estado = REGISTRO.definir(
            chave,
            giroscopio=pedidos.get("giroscopio"),
            acelerometro=pedidos.get("acelerometro"),
        )
        if toque is not None:
            REGISTRO.definir_touchpad(chave, ligado=toque == "ligado")

        from hefesto_dualsense4unix.profiles.manager import sob_a_trava_do_perfil
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            chave_no_perfil,
            gravar_pelo_gesto,
        )

        nome = self._perfil_que_grava() or ""
        visto: dict[str, Any] = {}

        def _com_os_sensores(perfil: Any) -> Any:
            atuais = dict(perfil.controllers or {})
            original = chave_no_perfil(perfil, chave)
            dele = atuais.get(original) or ControllerOverrides()
            antes = dele.sensores
            campos = dict(antes.model_dump(exclude_unset=True)) if antes else {}
            for campo, valor in pedidos.items():
                if valor:
                    campos.pop(campo, None)
                else:
                    campos[campo] = False
            if toque == "desligado":
                campos["touchpad"] = "desligado"
            elif toque is not None:
                campos.pop("touchpad", None)
            novo = ControllerSensoresOverride.model_validate(campos) if campos else None
            antes_campos = dict(antes.model_dump(exclude_unset=True)) if antes else None
            if antes_campos == (dict(campos) if campos else None):
                return None
            visto["gravado"] = True
            atuais[original] = dele.model_copy(update={"sensores": novo})
            return perfil.model_copy(update={"controllers": atuais})

        onde, _ = await asyncio.to_thread(
            sob_a_trava_do_perfil, gravar_pelo_gesto, "sensores", nome, _com_os_sensores,
            uniq=chave, origem="sensor.set",
        )
        gravado = bool(visto.get("gravado"))

        hub = self._garantir_sensor_hub()
        with contextlib.suppress(Exception):
            hub.reconciliar()
        grab = self._grab_do_movimento(hub, chave)
        pergunta_do_toque = getattr(hub, "grab_do_toque", None)
        grab_do_toque = pergunta_do_toque(chave) if callable(pergunta_do_toque) else "desconhecido"

        nativo = bool(
            self.daemon is not None and getattr(self.daemon, "is_native_mode", bool)()
        )
        alcance = {
            "report": "nao_se_aplica" if nativo else "aplicado",
            "evdev": grab,
        }
        ressalva: str | None = None
        if nativo and not estado.tudo_ligado:
            ressalva = (
                "Modo Nativo: o jogo lê o movimento pelo hidraw do controle "
                "FÍSICO, e nesse caminho o daemon não escreve byte nenhum — o "
                "kernel entrega o report direto. O sensor fica escondido de "
                "quem lê o nó evdev, e continua chegando a quem lê pelo hidraw "
                "(o SDL lê por ali). Para desligar de verdade, o Modo Virtual."
            )
        elif not estado.tudo_ligado and grab not in ("held", "pending"):
            ressalva = (
                f"o nó de movimento não ficou exclusivo (grab={grab}): o jogo "
                "não recebe mais o sensor pelo vpad, mas quem ler o nó evdev "
                "do controle físico ainda o vê"
            )

        logger.info(
            "sensor_set",
            uniq=chave,
            perfil=nome,
            onde=onde,
            gravado=gravado,
            giroscopio=estado.giroscopio,
            acelerometro=estado.acelerometro,
            grab=grab,
            nativo=nativo,
        )
        return {
            "status": "ok",
            "uniq": alvo,
            "perfil": nome or None,
            "onde": onde,
            "gravado": gravado,
            "giroscopio": estado.giroscopio,
            "acelerometro": estado.acelerometro,
            "alcance": alcance,
            "ressalva": ressalva,
            "touchpad": "ligado" if REGISTRO.touchpad_ligado(chave) else "desligado",
            "touchpad_alcance": _alcance_do_toque(self.daemon),
            "touchpad_grab": grab_do_toque,
        }

    @staticmethod
    def _pcts_efetivos(rumble: Any) -> tuple[int, int]:
        from hefesto_dualsense4unix.profiles.schema import pcts_dos_motores

        return pcts_dos_motores(rumble)

    def _mark_rumble_policy_manual(self) -> None:
        mark_manual = getattr(self.daemon, "mark_rumble_policy_manual", None)
        if callable(mark_manual):
            mark_manual()


    async def _handle_daemon_reload(self, params: dict[str, Any]) -> dict[str, Any]:
        if self.daemon is None:
            raise ValueError("daemon não disponível para reload")

        from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig

        overrides = _sem_os_campos_aposentados(params.get("config_overrides", {}))
        if not isinstance(overrides, dict):
            raise ValueError("daemon.reload: 'config_overrides' deve ser objeto")

        known_fields = set(DaemonConfig.__dataclass_fields__)
        unknown = set(overrides) - known_fields
        if unknown:
            raise ValueError(
                f"daemon.reload: campos desconhecidos em config_overrides: {sorted(unknown)}"
            )

        new_cfg = replace(self.daemon.config, **config_do_reload_conferida(overrides))
        self.daemon.reload_config(new_cfg)
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.launch_env import (
                materialize_launch_env,
            )

            materialize_launch_env(self.daemon)
        return {"status": "ok", "config": _config_que_viaja(new_cfg)}

    async def _handle_launch_env_refresh(
        self, _params: dict[str, Any]
    ) -> dict[str, Any]:
        if self.daemon is None:
            return {"status": "failed"}
        from hefesto_dualsense4unix.daemon.launch_env import materialize_launch_env

        materialize_launch_env(self.daemon)
        return {"status": "ok"}

    async def _handle_speaker_set(self, params: dict[str, Any]) -> dict[str, Any]:
        volume = params.get("volume")
        muted = params.get("muted")
        release = params.get("release")
        uniq = params.get("uniq")
        rota = params.get("rota")
        fonte = params.get("fonte")
        if rota is not None:
            if not isinstance(rota, int) or isinstance(rota, bool):
                raise ValueError("speaker.set: 'rota' precisa ser int 0-3")
            if not 0 <= rota <= 3:
                raise ValueError(
                    "speaker.set: 'rota' fora de 0-3 (0=estéreo no fone, "
                    "1=mono no fone, 2=L no fone e R no alto-falante, "
                    "3=só no alto-falante)"
                )
        if volume is not None:
            if not isinstance(volume, int) or isinstance(volume, bool):
                raise ValueError("speaker.set: 'volume' precisa ser int 0-255")
            if not 0 <= volume <= 255:
                raise ValueError("speaker.set: 'volume' fora de 0-255")
        if muted is not None and not isinstance(muted, bool):
            raise ValueError("speaker.set: 'muted' precisa ser boolean ou omitido")
        if release is not None and not isinstance(release, bool):
            raise ValueError("speaker.set: 'release' precisa ser boolean ou omitido")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("speaker.set: 'uniq' precisa ser string ou omitido")
        if fonte is not None:
            from hefesto_dualsense4unix.integrations.alto_falante_bt import (
                FONTE_MIX,
                FONTE_SFX,
            )

            if not isinstance(fonte, str) or fonte not in (FONTE_MIX, FONTE_SFX):
                raise ValueError(
                    f"speaker.set: 'fonte' precisa ser {FONTE_SFX!r} (só o que "
                    f"o jogo envia para este controle) ou {FONTE_MIX!r} (todo "
                    f"o som da máquina cai nele também)"
                )
        if release and (
            volume is not None
            or muted is not None
            or rota is not None
            or fonte is not None
        ):
            raise ValueError(
                "speaker.set: 'release' não combina com 'volume'/'muted' — "
                "devolver a posse e mandar um valor na mesma chamada não tem "
                "significado honesto; mande dois pedidos"
            )

        if release:
            return await self._speaker_release(uniq)

        fonte_feita: str | None = None
        if fonte is not None:
            fonte_feita = self._speaker_fonte(uniq, str(fonte))

        if volume is None and muted is None and rota is None:
            corpo: dict[str, Any] = {
                "status": "ok" if fonte_feita else "sem_controle",
                "speaker": self._speaker_estado(uniq),
            }
            if fonte_feita:
                corpo["fonte"] = fonte_feita
            return corpo

        setter = getattr(self.controller, "set_speaker_volume", None)
        if not callable(setter):
            raise ValueError("backend sem suporte a volume de alto-falante")

        sem_volume_conhecido = self._speaker_estado(uniq) is None
        if muted is not None and volume is None and sem_volume_conhecido:
            raise ValueError(
                "speaker.set: 'muted' sem volume conhecido — mande um 'volume' "
                "antes (mudo como primeira escrita tranca o alto-falante em "
                "zero e o próprio mudo não o solta)"
            )
        extras: dict[str, Any] = {} if rota is None else {"rota": rota}
        ok = bool(setter(volume, muted=muted, uniq=uniq, **extras))
        corpo = {
            "status": "ok" if ok else "sem_controle",
            "speaker": self._speaker_estado(uniq),
        }
        if fonte_feita:
            corpo["fonte"] = fonte_feita
        return corpo

    def _speaker_fonte(self, uniq: str | None, fonte: str) -> str | None:
        sub: Any = getattr(self.daemon, "_alto_falante_subsystem", None)
        escolher = getattr(sub, "escolher_a_fonte", None)
        valendo = getattr(sub, "fonte_escolhida", None)
        if not uniq or not callable(escolher) or not callable(valendo):
            return None
        try:
            if not escolher(uniq, fonte):
                return None
            return str(valendo(uniq)) if sub.pedir_a_fonte(uniq, None) else None
        except Exception:  # pragma: no cover
            logger.debug("som_fonte_nao_escolhida", uniq=uniq, exc_info=True)
            return None

    async def _speaker_release(self, uniq: str | None) -> dict[str, Any]:
        soltar = getattr(self.controller, "release_speaker_volume", None)
        if not callable(soltar):
            raise ValueError("backend sem suporte a devolução do alto-falante")
        ok = bool(soltar(uniq=uniq))
        return {
            "status": "ok" if ok else "sem_controle",
            "speaker": self._speaker_estado(uniq),
        }

    def _speaker_estado(self, uniq: str | None) -> dict[str, Any] | None:
        leitor = getattr(self.controller, "speaker_state_for", None)
        if not callable(leitor):
            return None
        estado: Any = None
        with contextlib.suppress(Exception):
            estado = leitor(uniq)
        return estado if isinstance(estado, dict) else None


    async def _handle_mic_set(self, params: dict[str, Any]) -> dict[str, Any]:
        if "muted" not in params:
            raise ValueError(
                "mic.set: 'muted' é obrigatório — true muta, false desmuta, "
                "null devolve a posse ao kernel"
            )
        muted = params.get("muted")
        uniq = params.get("uniq")
        if muted is not None and not isinstance(muted, bool):
            raise ValueError("mic.set: 'muted' precisa ser boolean ou null")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("mic.set: 'uniq' precisa ser string ou omitido")
        setter = getattr(self.controller, "set_microphone_mute", None)
        if not callable(setter):
            raise ValueError("backend sem suporte a mudo de microfone")
        ok = bool(setter(muted, uniq=uniq))
        estado: Any = None
        leitor = getattr(self.controller, "audio_status_for", None)
        if callable(leitor):
            with contextlib.suppress(Exception):
                estado = leitor(uniq)
        return {
            "status": "ok" if ok else "sem_controle",
            "audio": estado if isinstance(estado, dict) else None,
            "mic_mudo_desejado": muted,
        }

    async def _handle_mic_canal_set(self, params: dict[str, Any]) -> dict[str, Any]:
        if "ligado" not in params:
            raise ValueError(
                "mic.canal.set: 'ligado' é obrigatório — true liga o microfone "
                "deste controle no canal dele, false o desliga"
            )
        ligado = params.get("ligado")
        if not isinstance(ligado, bool):
            raise ValueError("mic.canal.set: 'ligado' precisa ser boolean")
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("mic.canal.set: 'uniq' precisa ser string ou omitido")
        if self.daemon is None:
            raise RuntimeError("daemon indisponível")
        alvo = uniq or self._uniq_do_primario()
        if not alvo:
            return {
                "status": "sem_controle",
                "uniq": None,
                "ligado": ligado,
                "motivo": (
                    "não há controle na mesa para ligar o microfone — o ato "
                    "precisa de um endereço, e cair no primeiro da lista é o "
                    "que faria a mesa cheia eleger sempre o mesmo"
                ),
            }
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import ligar_o_microfone

        ato = await ligar_o_microfone(self.daemon, alvo, ligado=ligado)
        return ato.como_corpo()

    def _uniq_do_alvo_de_saida(self) -> str | None:
        alvo = getattr(self.controller, "get_output_target_uniq", None)
        if not callable(alvo):
            return None
        with contextlib.suppress(Exception):
            escolhido = alvo()
            if isinstance(escolhido, str) and escolhido:
                return escolhido
        return None

    def _uniq_do_primario(self) -> str | None:
        escolhido = self._uniq_do_alvo_de_saida()
        if escolhido:
            return escolhido
        listar = getattr(self.controller, "describe_controllers", None)
        if not callable(listar):
            return None
        with contextlib.suppress(Exception):
            for entrada in listar() or []:
                if not isinstance(entrada, dict):
                    continue
                if not entrada.get("connected"):
                    continue
                endereco = entrada.get("uniq")
                if isinstance(endereco, str) and endereco:
                    return endereco
        return None

    async def _handle_mic_led_set(self, params: dict[str, Any]) -> dict[str, Any]:
        if "aceso" not in params:
            raise ValueError(
                "mic.led.set: 'aceso' é obrigatório — true acende, false apaga, "
                "null devolve a posse ao kernel"
            )
        aceso = params.get("aceso")
        uniq = params.get("uniq")
        if aceso is not None and not isinstance(aceso, int):
            raise ValueError(
                "mic.led.set: 'aceso' precisa ser boolean, int 0-255 ou null"
            )
        if isinstance(aceso, int) and not isinstance(aceso, bool) and not 0 <= aceso <= 255:
            raise ValueError("mic.led.set: 'aceso' como nível vai de 0 a 255")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("mic.led.set: 'uniq' precisa ser string ou omitido")
        if params.get("de_fora") is True:
            from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import de_fora_pede_a_luz

            if aceso is not None and not isinstance(aceso, bool):
                raise ValueError("mic.led.set: de fora, 'aceso' é true, false ou null")
            return {"status": de_fora_pede_a_luz(self.daemon, uniq, aceso), "aceso": aceso}
        setter = getattr(self.controller, "set_microphone_led", None)
        if not callable(setter):
            raise ValueError("backend sem suporte a LED de microfone")
        ok = bool(setter(aceso, uniq=uniq))
        return {"status": "ok" if ok else "sem_controle", "aceso": aceso}

    async def _handle_mic_volume_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        if "volume" not in params:
            raise ValueError("mic.volume.set: 'volume' é obrigatório (0-100)")
        volume = params.get("volume")
        if isinstance(volume, bool) or not isinstance(volume, int):
            raise ValueError("mic.volume.set: 'volume' precisa ser inteiro")
        if not (0 <= volume <= 100):
            raise ValueError("mic.volume.set: 'volume' fora de 0-100")
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("mic.volume.set: 'uniq' precisa ser string ou omitido")
        if not uniq:
            uniq = self._uniq_do_alvo_de_saida()

        from hefesto_dualsense4unix.integrations.audio_control import (
            definir_volume_da_captura,
            fonte_de_captura_do_controle,
            fonte_de_captura_do_uniq,
            guardar_o_volume_do_controle,
            registrar_o_desfecho_do_volume,
            volume_da_captura,
        )

        if uniq:
            guardar_o_volume_do_controle(uniq, volume)
            fonte = await asyncio.to_thread(
                fonte_de_captura_do_uniq,
                uniq, mesa=recado_do_microfone.mesa_de_agora(self.daemon))
            if not fonte:
                registrar_o_desfecho_do_volume(uniq, "sem_fonte", volume=volume, origem="tela")
                return {"status": "sem_fonte", "fonte": None, "volume": None,
                        "por_uniq": True}
            por_uniq = True
        else:
            fonte = await asyncio.to_thread(fonte_de_captura_do_controle)
            por_uniq = False
        if not fonte:
            return {"status": "sem_fonte", "fonte": None, "volume": None}
        ok = await asyncio.to_thread(definir_volume_da_captura, volume, fonte=fonte)
        registrar_o_desfecho_do_volume(
            uniq, "aplicado" if ok else "recusado", volume=volume, origem="tela", fonte=fonte
        )
        aparelho = None
        escritor = getattr(self.controller, "set_microphone_volume", None)
        if callable(escritor):
            try:
                aparelho = bool(escritor(volume, uniq=uniq))
            except Exception as exc:  # pragma: no cover
                aparelho = False
                logger.warning("mic_volume_aparelho_falhou", err=str(exc))
        return {
            "status": "ok" if ok else "erro",
            "fonte": fonte,
            "volume": await asyncio.to_thread(volume_da_captura, fonte=fonte),
            "por_uniq": por_uniq,
            "aparelho": aparelho,
        }

    @diz_se_guardou
    async def _handle_mouse_emulation_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        enabled = params.get("enabled")
        if enabled is not None and not isinstance(enabled, bool):
            raise ValueError("mouse.emulation.set: 'enabled' precisa ser boolean ou omitido")
        speed = params.get("speed")
        scroll_speed = params.get("scroll_speed")
        if speed is not None and not isinstance(speed, int):
            raise ValueError("mouse.emulation.set: 'speed' precisa ser int")
        if scroll_speed is not None and not isinstance(scroll_speed, int):
            raise ValueError("mouse.emulation.set: 'scroll_speed' precisa ser int")

        if self.daemon is None:
            raise ValueError("daemon não disponível para alterar emulação de mouse")

        if enabled is None:
            ok = self.daemon.set_mouse_speed(speed=speed, scroll_speed=scroll_speed)
            resposta: dict[str, Any] = {
                "status": "ok" if ok else "failed",
                "enabled": bool(
                    getattr(self.daemon.config, "mouse_emulation_enabled", False)
                ),
            }
            if not ok:
                resposta["bloqueio"] = self._bloqueio_do_mouse()
            return resposta

        ok = self.daemon.set_mouse_emulation(
            enabled=enabled,
            speed=speed,
            scroll_speed=scroll_speed,
            origin=origem_do_pedido(params),
        )
        resposta = {"status": "ok" if ok else "failed", "enabled": enabled and ok}
        if not ok:
            resposta["bloqueio"] = self._bloqueio_da_recusa_do_mouse(enabled)
        return resposta

    def _bloqueio_da_recusa_do_mouse(self, pedia_ligar: bool) -> str | None:
        bloqueio = self._bloqueio_do_mouse()
        if pedia_ligar and bloqueio == "desligada":
            bloqueio = "sem_device"
        return bloqueio

    async def _handle_mouse_emulation_restore(
        self, _params: dict[str, Any]
    ) -> dict[str, Any]:
        if self.daemon is None:
            raise ValueError("daemon não disponível para restaurar emulação de mouse")
        restore = getattr(self.daemon, "restore_mouse_preference", None)
        if not callable(restore):
            return {"status": "failed", "enabled": False}
        enabled = bool(restore())
        return {"status": "ok", "enabled": enabled}

    @diz_se_guardou
    async def _handle_desktop_arranjo_apply(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        if self.daemon is None:
            raise ValueError("daemon não disponível para aplicar o arranjo do desktop")
        aplicar = getattr(self.daemon, "aplicar_o_arranjo_do_desktop", None)
        if not callable(aplicar):
            return {"status": "failed", "arranjo": {}}
        origem = origem_do_pedido(params)
        modo: dict[str, Any] = (
            {"grava_o_modo": _porta_que_grava(origem)} if origem == "manual" else {}
        )
        arranjo = aplicar(origin=origem, **modo, **_o_arranjo_pedido(params))
        return {"status": "ok", "arranjo": dict(arranjo or {})}

    @diz_se_guardou
    async def _handle_desktop_status_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("desktop.status.set exige 'enabled' boolean")
        if self.daemon is None:
            raise ValueError("daemon não disponível para o Status do Modo")
        definir = getattr(self.daemon, "definir_o_status_da_navegacao", None)
        if not callable(definir):
            raise ValueError("daemon sem suporte ao Status do Modo")
        origem = origem_do_pedido(params)
        desfecho = definir(enabled, origin=origem, grava=_porta_que_grava(origem))

        mouse_ok = bool(desfecho.get("mouse"))
        bloco_do_mouse = {
            **self._mouse_emulation_payload(),
            "status": "ok" if mouse_ok else "failed",
        }
        if not mouse_ok:
            bloco_do_mouse["bloqueio"] = self._bloqueio_da_recusa_do_mouse(enabled)
        teclado = desfecho.get("teclado")
        bloco_do_teclado = {
            **self._keyboard_emulation_payload(),
            "status": "nao_tentado" if teclado is None else ("ok" if teclado else "failed"),
        }
        ok = mouse_ok and bool(teclado)
        return {
            "status": "ok" if ok else "failed",
            "enabled": bool(enabled and ok),
            "mouse_emulation": bloco_do_mouse,
            "keyboard_emulation": bloco_do_teclado,
            "perfil": desfecho.get("perfil"),
            "gravado": bool(desfecho.get("gravado")),
        }

    @diz_se_guardou
    async def _handle_navegacao_interna_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        pedido = {k: params.get(k) for k in ("ligada", "interna", "uso_geral")}
        for chave, valor in pedido.items():
            if valor is not None and not isinstance(valor, bool):
                raise ValueError(f"navegacao.interna.set: '{chave}' tem de ser boolean")
        tipo = params.get("tipo")
        if tipo is not None and not isinstance(tipo, str):
            raise ValueError("navegacao.interna.set: 'tipo' tem de ser texto")
        if tipo is None and all(v is None for v in pedido.values()):
            raise ValueError(
                "navegacao.interna.set exige 'ligada', 'tipo', 'interna' ou 'uso_geral'")
        definir = getattr(self.daemon, "definir_a_navegacao_interna", None)
        if not callable(definir):
            raise ValueError("daemon sem suporte à Navegação Interna")
        bloco = definir(tipo=tipo, origin=origem_do_pedido(params),
                        **{k: v for k, v in pedido.items() if v is not None})
        return {"status": "ok", "navegacao": dict(bloco)}

    async def _handle_navegacao_foco(self, params: dict[str, Any]) -> dict[str, Any]:
        ativa = params.get("ativa")
        if not isinstance(ativa, bool):
            raise ValueError("navegacao.foco exige 'ativa' boolean")
        from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import (
            da_navegacao,
        )

        nav = da_navegacao(self.daemon)
        if nav is None:
            raise ValueError("daemon sem suporte à Navegação Interna")
        apertos, bordas = self._apertos_de_cada_controle()
        nav.contar(apertos, bordas, getattr(self.daemon, "store", None))
        nav.declarar_foco(ativa)
        return {"status": "ok", "foco": nav.foco_vivo(), "toques": nav.toques(apertos)}

    def _apertos_de_cada_controle(
        self,
    ) -> tuple[dict[str, dict[str, int] | None], dict[str, tuple[Any, ...]]]:
        describe = getattr(self.controller, "describe_controllers", None)
        entradas: list[Any] = []
        if callable(describe):
            with contextlib.suppress(Exception):
                entradas = list(describe() or [])
        coop = self._coop_live_snapshots()
        hub = self._sensor_hub
        out: dict[str, dict[str, int] | None] = {}
        bordas: dict[str, tuple[Any, ...]] = {}
        for entrada in entradas:
            if not isinstance(entrada, dict) or not entrada.get("connected"):
                continue
            uniq = entrada.get("uniq")
            if not isinstance(uniq, str) or not uniq:
                continue
            snap: Any = None
            if entrada.get("is_primary"):
                leitor = getattr(self.controller, "_evdev", None)
                with contextlib.suppress(Exception):
                    snap = leitor.snapshot() if leitor is not None else None
            elif uniq in coop:
                snap = coop[uniq]
            elif hub is not None:
                with contextlib.suppress(Exception):
                    out[uniq] = hub.apertos(uniq)
                    lidas = getattr(hub, "bordas", lambda _u: None)(uniq)
                    if isinstance(lidas, tuple):
                        bordas[uniq] = lidas
                continue
            apertos = getattr(snap, "apertos", None)
            out[uniq] = dict(apertos) if isinstance(apertos, dict) else None
            lidas = getattr(snap, "bordas", None)
            if isinstance(lidas, tuple):
                bordas[uniq] = lidas
        return out, bordas

    def _navegacao_payload(self) -> dict[str, Any] | None:
        from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import (
            da_navegacao,
        )

        nav = da_navegacao(self.daemon)
        bloco = nav.bloco() if nav is not None else None
        if bloco is None:
            return None
        from hefesto_dualsense4unix.daemon.subsystems.big_picture import da_big_picture

        bp = da_big_picture(self.daemon)
        if bp is not None:
            bloco = {**bloco, "big_picture": bp.bloco(self.daemon)}
        return bloco

    @diz_se_guardou
    async def _handle_navegacao_big_picture_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        ligado = params.get("ligado")
        if not isinstance(ligado, bool):
            raise ValueError("navegacao.big_picture.set exige 'ligado' boolean")
        from hefesto_dualsense4unix.utils.session import NA_STEAM_ACEITOS

        na_steam = params.get("na_steam")
        if na_steam is not None and na_steam not in NA_STEAM_ACEITOS:
            raise ValueError(
                f"navegacao.big_picture.set: na_steam é {' ou '.join(NA_STEAM_ACEITOS)}")
        definir = getattr(self.daemon, "definir_o_big_picture", None)
        if not callable(definir):
            raise ValueError("daemon sem suporte ao Modo Big Picture")
        bloco = definir(ligado, na_steam=na_steam, origin=origem_do_pedido(params))
        return {"status": "ok", "big_picture": dict(bloco)}

    @diz_se_guardou
    async def _handle_keyboard_emulation_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("keyboard.emulation.set exige 'enabled' boolean")
        if self.daemon is None:
            raise ValueError("daemon não disponível para alterar o teclado emulado")
        setter = getattr(self.daemon, "set_keyboard_emulation", None)
        if not callable(setter):
            raise ValueError("daemon sem suporte a alternar o teclado emulado")
        ok = bool(setter(enabled))
        return {
            "status": "ok" if ok else "failed",
            "enabled": bool(enabled and ok),
            "keyboard_emulation": self._keyboard_emulation_payload(),
        }

    async def _handle_gamepad_mask_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        from hefesto_dualsense4unix.integrations.virtual_pad import MODOS, normalizar_modo

        flavor = params.get("flavor")
        if normalizar_modo(flavor) is None:
            raise ValueError(
                f"gamepad.mask.set: modo desconhecido {flavor!r} — o modo vale para "
                f"todos os controles; aceito: {', '.join(MODOS)}"
            )
        resposta = await self._handle_gamepad_emulation_set(
            {"enabled": True, "flavor": flavor, "origin": "manual"}
        )
        if resposta.get("status") != "ok":
            resposta["motivo"] = "aparelho_nao_vestiu"
        return resposta

    @diz_se_guardou
    async def _handle_gamepad_emulation_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("gamepad.emulation.set exige 'enabled' boolean")
        flavor = params.get("flavor")
        if flavor is not None and not isinstance(flavor, str):
            raise ValueError("gamepad.emulation.set: 'flavor' precisa ser string")
        if flavor is not None:
            from hefesto_dualsense4unix.integrations.uinput_gamepad import (
                nomes_de_flavor_aceitos,
                resolver_flavor,
            )

            if resolver_flavor(flavor) is None:
                aceitos = ", ".join(nomes_de_flavor_aceitos())
                raise ValueError(
                    f"gamepad.emulation.set: máscara desconhecida {flavor!r} — "
                    f"aceito: {aceitos}"
                )
        caminho = params.get("caminho")
        if caminho is not None:
            from hefesto_dualsense4unix.integrations.virtual_pad import (
                CAMINHOS,
                normalizar_caminho,
            )

            if normalizar_caminho(caminho) is None:
                raise ValueError(
                    f"gamepad.emulation.set: caminho desconhecido {caminho!r} — "
                    f"aceito: {', '.join(CAMINHOS)}"
                )
            caminho = normalizar_caminho(caminho)
        if self.daemon is None:
            raise ValueError("daemon não disponível para alterar o gamepad virtual")

        origem = origem_do_pedido(params)
        if enabled and origem == "manual" and (flavor is not None or caminho is not None):
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                DESFECHOS_EMULACAO_ATIVA,
            )
            from hefesto_dualsense4unix.integrations.uinput_gamepad import resolver_flavor
            from hefesto_dualsense4unix.integrations.virtual_pad import modo_do_par

            pedido = resolver_flavor(flavor) if flavor is not None else caminho
            ok = self.daemon.escolher_o_modo_unico(
                modo_do_par(caminho, pedido), porta="ipc"
            ) in DESFECHOS_EMULACAO_ATIVA
        else:
            modo: dict[str, Any] = {"caminho": caminho} if caminho is not None else {}
            if enabled and caminho is None:
                do_dono = self._caminho_do_perfil_ativo()
                if do_dono is not None:
                    modo = {"caminho": do_dono, "caminho_e_escolha": False}
            if enabled and origem == "manual":
                modo["grava_o_modo"] = _porta_que_grava(origem)
            ok = self.daemon.set_gamepad_emulation(
                enabled=enabled,
                flavor=flavor,
                origin=origem,
                **modo,
            )
        if enabled and ok:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                EMU_APLICADO,
                depois_do_p1,
                esperar_o_p1_que_nasce,
            )

            nasceu = await esperar_o_p1_que_nasce(self.daemon, depois_do_p1(self.daemon))
            ok = ok if nasceu is None else nasceu == EMU_APLICADO
        active_flavor = getattr(self.daemon.config, "gamepad_flavor", None)
        resposta: dict[str, Any] = {
            "status": "ok" if ok else "failed",
            "enabled": enabled and ok,
            "flavor": active_flavor,
        }
        if caminho is not None or (enabled and origem == "manual" and flavor is not None):
            resposta["caminho"] = _caminho_publicado(self.daemon)
        return resposta

    def _caminho_do_perfil_ativo(self) -> str | None:
        from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

        nome = getattr(getattr(self, "store", None), "active_profile", None)
        if not isinstance(nome, str) or not nome:
            return None
        try:
            mode = self.profile_manager.get(nome).mode
        except Exception:
            return None
        if getattr(mode, "kind", None) != "gamepad":
            return None
        return normalizar_caminho(getattr(mode, "caminho", None))

    @diz_se_guardou
    async def _handle_coop_set(self, params: dict[str, Any]) -> dict[str, Any]:
        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("coop.set exige 'enabled' boolean")
        if self.daemon is None:
            raise ValueError("daemon não disponível para alterar o co-op")
        if not enabled:
            coop_recusa = getattr(self.daemon, "_coop_manager", None)
            players_recusa = (
                coop_recusa.player_count() if coop_recusa is not None else 1
            )
            logger.warning(
                "coop_set_desligar_recusado",
                motivo="coop_sempre_ligado",
                players=players_recusa,
            )
            return {
                "status": "recusado",
                "enabled": True,
                "players": players_recusa,
                "motivo": COOP_SEMPRE_LIGADO_MOTIVO,
            }
        effective = self.daemon.set_coop_enabled(
            enabled, origin=origem_do_pedido(params)
        )
        coop = getattr(self.daemon, "_coop_manager", None)
        players = coop.player_count() if coop is not None else 1
        return {"status": "ok", "enabled": bool(effective), "players": players}

    async def _handle_coop_sync(self, params: dict[str, Any]) -> dict[str, Any]:
        del params
        if self.daemon is None:
            raise ValueError("daemon não disponível para reconciliar o co-op")
        from hefesto_dualsense4unix.daemon.subsystems.coop import (
            descobrir_os_nos,
            get_coop_manager,
        )

        coop = get_coop_manager(self.daemon)
        coop.sync(force=True, nos=await asyncio.to_thread(descobrir_os_nos))
        players = coop.player_count()
        return {
            "status": "ok",
            "players": players if isinstance(players, int) else 1,
            "active": bool(coop.should_be_active()),
        }

    async def _handle_emulation_suppress(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        if self.daemon is None:
            raise ValueError("daemon não disponível para alterar modo jogo")
        suppressed = params.get("suppressed")
        if suppressed is not None and not isinstance(suppressed, bool):
            raise ValueError("emulation.suppress: 'suppressed' precisa ser bool")
        new_state = self.daemon.set_emulation_suppressed(suppressed, motor=True)
        return {"status": "ok", "emulation_suppressed": new_state}

    async def _handle_machine_declare(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        from hefesto_dualsense4unix.utils.maquina import (
            carregar_maquina,
            gravar_maquina_com_descartes,
        )

        declaracao = params.get("maquina")
        if not isinstance(declaracao, dict):
            return {"ok": False, "reason": "declaracao_invalida"}
        try:
            resultado = await asyncio.to_thread(
                gravar_maquina_com_descartes, declaracao
            )
        except ValueError as exc:
            logger.info("machine_declare_recusada_schema", err=str(exc))
            return {"ok": False, "reason": "declaracao_invalida"}
        except OSError as exc:
            logger.warning("machine_declare_falha_de_escrita", err=str(exc))
            return {"ok": False, "reason": "falha_ao_gravar"}
        if not resultado.gravou:
            return {"ok": False, "reason": "versao_desconhecida"}
        vivo: Any = self.daemon
        antes = getattr(vivo, "_maquina", None)
        vivo._maquina = await asyncio.to_thread(carregar_maquina)
        with contextlib.suppress(Exception):
            vivo.reaplicar_se_a_economia_mudou(antes)
        reconciliar = getattr(vivo, "reconciliar_bt_mic", None)
        if callable(reconciliar):
            try:
                _reconciliacao = reconciliar()
                if inspect.isawaitable(_reconciliacao):
                    await _reconciliacao
            except Exception as exc:
                logger.warning("machine_declare_bt_mic_nao_reconciliou", err=str(exc))
        if resultado.descartados:
            return {"ok": True, "descartados": list(resultado.descartados)}
        return {"ok": True}

    async def _handle_mods_agora(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.mods.porta import estado_vazio_dos_acessorios

        mod = self._mod_do_pedido(params)
        supervisor = getattr(self.daemon, "_mods_supervisor", None) if self.daemon else None
        if supervisor is None:
            return estado_vazio_dos_acessorios(mod)
        agora: dict[str, Any] = supervisor.porta.agora_de(mod)
        return agora

    async def _handle_mods_parar_tudo(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.mods.instalador import (
            InstalacaoRecusadaError,
            manifesto_instalado,
        )

        mod = self._mod_do_pedido(params)
        supervisor = getattr(self.daemon, "_mods_supervisor", None) if self.daemon else None
        if supervisor is None:
            return {"parado": False}
        try:
            manifesto = await asyncio.to_thread(
                manifesto_instalado, mod, lugares=supervisor.lugares
            )
        except InstalacaoRecusadaError as exc:
            raise ValueError(exc.frase) from exc
        if not (manifesto.parar_tudo or manifesto.chave):
            raise ValueError(f"«{manifesto.nome}» não declara o «Parar tudo».")
        if manifesto.chave:
            from hefesto_dualsense4unix.mods import opcoes

            try:
                await asyncio.to_thread(
                    opcoes.guardar, manifesto, manifesto.chave, False, supervisor.lugares
                )
            except (InstalacaoRecusadaError, OSError) as exc:
                raise ValueError(f"A chave de «{manifesto.nome}» não foi gravada: {exc}") from exc
        return {"parado": bool(supervisor.porta.parar_tudo(mod))}

    async def _handle_mods_jogos(self, params: dict[str, Any]) -> dict[str, Any]:
        mod = self._mod_do_pedido(params)
        supervisor = getattr(self.daemon, "_mods_supervisor", None) if self.daemon else None
        jogos = supervisor.porta.jogos_de(mod) if supervisor is not None else []
        return {"mod": mod, "jogos": jogos}

    @staticmethod
    def _mod_do_pedido(params: dict[str, Any]) -> str:
        mod = params.get("mod")
        if not isinstance(mod, str) or not mod.strip():
            raise ValueError("o pedido não diz de qual extensão se trata (mod)")
        return mod.strip()

    _medidor_de_ar: Any = None
    _adaptadores_em_cache: tuple[float, frozenset[str], dict[str, str]] | None = None
    _afh_evitados: dict[str, tuple[int, ...] | None] | None = None
    _enlaces_lidos: dict[str, dict[str, Any]] | None = None
    _ler_qualidade: Any = None
    _afh_lido_em: float = float("-inf")
    _afh_em_voo: bool = False
    _ler_afh: Any = None
    _sinal_dos_enlaces: dict[str, int | None] | None = None
    _ler_sinal: Any = None
    _leitor_proprio_do_sinal: Any = None
    _monitor_de_receptores: Any = None
    _varrer_os_receptores: Any = None
    _receptores_olhados_em: float = float("-inf")
    _prazo_dos_receptores: Any = None
    _receptores_parados = False
    PRAZO_DOS_RECEPTORES_S = 60.0
    _relogio_dos_receptores = staticmethod(time.monotonic)

    def _enriquecer_e_medir_o_ar(
        self, result: dict[str, Any], entries: list[dict[str, Any]], state: Any, *,
        entradas: bool = True, saude: bool = True,
    ) -> None:
        uma_mesa = getattr(type(self.controller), "uma_mesa_de_cores", None)
        with uma_mesa(self.controller) if callable(uma_mesa) else contextlib.nullcontext():
            self._enriquecer_e_medir_o_ar_com_uma_mesa(
                result, entries, state, entradas=entradas, saude=saude)

    def _enriquecer_e_medir_o_ar_com_uma_mesa(
        self, result: dict[str, Any], entries: list[dict[str, Any]], state: Any, *,
        entradas: bool, saude: bool,
    ) -> None:
        with contextlib.suppress(Exception):
            self._enrich_controllers_per_controller(entries, state, entradas=entradas)
        with contextlib.suppress(Exception):
            self._merge_radio(entries, saude=saude)
            result["radio_ar"] = self._ar_por_adaptador(entries)
        if saude:
            with contextlib.suppress(Exception):
                result["radio_receptores"] = self._os_receptores_publicam()
        from hefesto_dualsense4unix.profiles.schema import HAPTICA_PCT_PADRAO

        result["haptica_pct_padrao"] = HAPTICA_PCT_PADRAO
        with contextlib.suppress(Exception):
            result["radio_governador"] = self._o_governador_publica()
        with contextlib.suppress(Exception):
            result["radio_central"] = self._a_central_publica(entries)
        with contextlib.suppress(Exception):
            self._merge_mira(entries)
        self._merge_acessibilidade(entries)
        with contextlib.suppress(Exception):
            self._merge_no_jogo(entries)
        with contextlib.suppress(Exception):
            self._merge_zero(entries)
        self._merge_passos_da_calibrar(entries)

    def _os_receptores_publicam(self) -> dict[str, Any]:
        monitor = self._monitor_de_receptores
        if monitor is None:
            from hefesto_dualsense4unix.integrations import bluez_dbus, receptor_sem_fio
            from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

            varrer = self._varrer_os_receptores
            if varrer is None:
                if bluez_dbus.a_suite_esta_rodando() or fake_mode_enabled():
                    return {}
                varrer = self._receptores_do_censo
            monitor = receptor_sem_fio.MonitorDosReceptores(varrer)
            self._monitor_de_receptores = monitor
            monitor.iniciar()
        elif self._receptores_parados:
            monitor.iniciar()
        self._receptores_parados = False
        self._receptores_olhados_em = self._relogio_dos_receptores()
        if self._prazo_dos_receptores is None:
            self._prazo_dos_receptores = self._agendar_o_prazo_dos_receptores(
                self.PRAZO_DOS_RECEPTORES_S)
        publicado: dict[str, Any] = monitor.publicar()
        return publicado

    def _agendar_o_prazo_dos_receptores(self, segundos: float) -> Any:
        try:
            laco = asyncio.get_running_loop()
        except RuntimeError:
            import threading

            fora_do_laco = threading.Timer(segundos, self._o_prazo_dos_receptores_venceu)
            fora_do_laco.daemon = True
            fora_do_laco.start()
            return fora_do_laco
        return laco.call_later(segundos, self._o_prazo_dos_receptores_venceu)

    def _o_prazo_dos_receptores_venceu(self) -> None:
        self._prazo_dos_receptores = None
        prazo = self._receptores_olhados_em + self.PRAZO_DOS_RECEPTORES_S
        falta = prazo - self._relogio_dos_receptores()
        monitor = self._monitor_de_receptores
        if monitor is None:
            return
        if falta > 0:
            self._prazo_dos_receptores = self._agendar_o_prazo_dos_receptores(falta)
            return
        monitor.parar()
        self._receptores_parados = True

    @staticmethod
    def _receptores_do_censo() -> dict[str, tuple[str, ...]]:
        from hefesto_dualsense4unix.integrations import receptor_sem_fio
        from hefesto_dualsense4unix.integrations.censo_do_barramento import ler_o_barramento

        achados: dict[str, tuple[str, ...]] = {}
        for a in ler_o_barramento().conectados():
            if a.receptor and a.eventos:
                chave = receptor_sem_fio.chave_do_aparelho(a.vid, a.pid)
                achados[chave] = (*achados.get(chave, ()), *(f"/dev/input/{e}" for e in a.eventos))
        return achados

    @staticmethod
    def _hz_ou_none(valor: Any) -> float | None:
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            return None
        return float(valor)

    _ADAPTADOR_TTL_S = 2.0
    _AFH_PERIODO_S = 10.0

    def _merge_radio(self, entries: list[dict[str, Any]], *, saude: bool = True) -> None:
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        def chave(valor: Any) -> str:
            return (norm_mac(str(valor)) or "") if isinstance(valor, str) else ""

        no_radio = self._uniqs_no_radio(entries)
        enderecos = self._adaptadores_do_radio(no_radio)
        hub = self._sensor_hub
        if hub is None and saude:
            from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

            if not fake_mode_enabled():
                hub = self._garantir_sensor_hub()
        voz = getattr(getattr(self.daemon, "_bt_mic_subsystem", None), "hz_de_voz", None)
        pontes: dict[str, str] = {}
        pontes_fn = getattr(
            getattr(self.daemon, "_alto_falante_subsystem", None), "pontes_de_pe", None
        )
        if callable(pontes_fn):
            with contextlib.suppress(Exception):
                pontes = {chave(u): m for u, m in dict(pontes_fn()).items() if chave(u)}
        perguntar_hz = getattr(hub, "hz_do_movimento", None)
        if not saude:
            perguntar_hz = voz = None
        from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO

        nativo = False
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.subsystems import rumble

            nativo = bool(rumble.modo_nativo_manda_nos_motores(self.daemon))
        no_ar_fn = getattr(
            getattr(self.daemon, "_alto_falante_subsystem", None), "haptica_no_ar", None
        ) if saude else None
        porque_fn = getattr(
            getattr(self.daemon, "_alto_falante_subsystem", None), "por_que_sem_ponte", None
        )
        queda = getattr(getattr(getattr(self.daemon, "_tato_vivo", None), "queda", None),
                        "estados", None)
        pelo_motor = {chave(u): e for u, e in queda.items()} if queda else {}
        for entry in entries:
            uniq = entry.get("uniq") if isinstance(entry.get("uniq"), str) else None
            radio = entry.get("transport") == "bt"
            vivo = bool(uniq) and entry.get("connected", True) is not False
            entry["adaptador"] = (enderecos.get(uniq) or None) if radio and uniq else None
            hz: Any = None
            if vivo and callable(perguntar_hz):
                with contextlib.suppress(Exception):
                    hz = perguntar_hz(uniq)
            entry["hz_movimento"] = self._hz_ou_none(hz)
            hz_voz: Any = None
            if vivo and radio and callable(voz):
                with contextlib.suppress(Exception):
                    hz_voz = voz(uniq)
            entry["hz_voz"] = self._hz_ou_none(hz_voz)
            modo = pontes.get(chave(uniq)) if radio and uniq else None
            entry["ponte_do_radio"] = modo if modo in ("som", "haptica") else None
            porque: Any = None
            if radio and uniq and entry["ponte_do_radio"] is None and callable(porque_fn):
                with contextlib.suppress(Exception):
                    porque = porque_fn(uniq)
            entry["ponte_porque"] = porque if isinstance(porque, str) and porque else None
            entry["sinal_dbm"] = (
                (self._sinal_dos_enlaces or {}).get(chave(uniq)) if radio and uniq else None
            )
            entry["haptica_pct"] = GANHO.pct_guardado(uniq)
            entry["haptica_alcanca"] = not (radio and nativo and modo is None)
            entry["haptica_vale_pct"] = GANHO.pct_que_vale(uniq)
            no_ar = False
            if vivo and callable(no_ar_fn):
                with contextlib.suppress(Exception):
                    no_ar = no_ar_fn(uniq) is True
            entry["haptica_no_ar"] = no_ar
            entry["corpo_pelo_motor"] = pelo_motor.get(chave(uniq))

    def _adaptadores_do_radio(self, uniqs: list[str]) -> dict[str, str]:
        if le_so_do_guardado.get():
            return dict(self._adaptadores_lidos.agora(tuple(sorted(set(uniqs)))))
        return self._ler_os_adaptadores_do_radio(uniqs)

    def _ler_os_adaptadores_do_radio(self, uniqs: list[str]) -> dict[str, str]:
        from hefesto_dualsense4unix.integrations import radio_da_mesa

        agora = time.monotonic()
        alvo = frozenset(uniqs)
        cache = self._adaptadores_em_cache
        if cache is not None and cache[1] == alvo and agora - cache[0] < self._ADAPTADOR_TTL_S:
            return cache[2]
        enderecos = radio_da_mesa.adaptador_por_uniq(sorted(alvo)) if alvo else {}
        self._adaptadores_em_cache = (agora, alvo, dict(enderecos))
        return dict(enderecos)

    def _ar_por_adaptador(self, entries: list[dict[str, Any]]) -> dict[str, Any]:
        amostra: Any = None
        medidor, governador = self._medidor_de_ar, self._o_governador()
        if medidor is not None:
            amostra = medidor.amostrar()
        elif governador is not None:
            amostra = governador.ultima_amostra()
        ar: dict[str, Any] | None = None
        if amostra is not None:
            ar = {e: a for e, a in dict(amostra).items() if e}
            self._talvez_ler_o_afh(ar)
            self._talvez_ler_o_sinal(ar)
        insumos = {
            "ar": ar,
            "canais_evitados": dict(self._afh_evitados or {}),
            "enlaces": dict(self._enlaces_lidos or {}),
            "sinais": dict(self._sinal_dos_enlaces or {}),
            "n_max_medido": (None if medidor is not None or governador is None
                             else governador.tetos()),
        }
        if le_so_do_guardado.get():
            return self._o_orcamento_guardado(entries, insumos)
        return self._publicar_o_orcamento(entries, insumos)

    def _o_orcamento_guardado(
        self, entries: list[dict[str, Any]], insumos: dict[str, Any]
    ) -> dict[str, Any]:
        self._insumos_do_orcamento = ([dict(e) for e in entries], insumos)
        return dict(self._orcamento_lido.agora(self._chave_do_orcamento(entries)))

    def _publicar_o_orcamento(
        self, entries: list[dict[str, Any]], insumos: dict[str, Any]
    ) -> dict[str, Any]:
        from hefesto_dualsense4unix.integrations import radio_da_mesa

        orcamento = radio_da_mesa.orcamento_por_adaptador(entries, **insumos)
        return {endereco: o.publicar() for endereco, o in orcamento.items()}

    def _talvez_ler_o_afh(self, ar: dict[str, Any]) -> None:
        agora = time.monotonic()
        if self._afh_em_voo or agora - self._afh_lido_em < self._AFH_PERIODO_S:
            return
        ler = self._ler_afh
        if ler is None:
            from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

            if fake_mode_enabled():
                return
            from hefesto_dualsense4unix.integrations.ar_do_adaptador import ler_mapa_afh

            ler = ler_mapa_afh
        self._afh_em_voo = True
        self._afh_lido_em = agora
        leituras = dict(ar)

        a_qualidade = self._ler_qualidade
        if a_qualidade is None and self._ler_afh is not None:
            def a_qualidade(_hci: int, _handle: int) -> int | None:
                return None
        elif a_qualidade is None:
            from hefesto_dualsense4unix.integrations.ar_do_adaptador import ler_qualidade

            a_qualidade = ler_qualidade

        def perguntar() -> None:
            from hefesto_dualsense4unix.integrations.ar_do_adaptador import (
                canais_evitados_pelo_adaptador,
                enlaces_do_adaptador,
            )

            evitados: dict[str, tuple[int, ...] | None] = {}
            enlaces: dict[str, dict[str, Any]] = {}
            try:
                for endereco, leitura in leituras.items():
                    lidos = enlaces_do_adaptador(leitura, ler_mapa=ler, ler_qual=a_qualidade)
                    enlaces[endereco] = lidos
                    evitados[endereco] = canais_evitados_pelo_adaptador(lidos)
                self._afh_evitados = evitados
                self._enlaces_lidos = enlaces
            except Exception:  # pragma: no cover
                logger.debug("radio_afh_nao_lido", exc_info=True)
            finally:
                self._afh_em_voo = False

        try:
            import threading

            threading.Thread(target=perguntar, name="radio-afh", daemon=True).start()
        except Exception:
            self._afh_em_voo = False


    def _talvez_ler_o_sinal(self, ar: dict[str, Any]) -> None:
        from hefesto_dualsense4unix.integrations import radio_da_mesa

        leitor = getattr(self._o_governador(), "leitor_do_sinal", None)
        if not isinstance(leitor, radio_da_mesa.LeitorDoSinal) or self._ler_sinal is not None:
            if self._leitor_proprio_do_sinal is None:
                self._leitor_proprio_do_sinal = radio_da_mesa.LeitorDoSinal(self._ler_sinal)
            leitor = self._leitor_proprio_do_sinal
        leitor.talvez_ler(ar)
        self._sinal_dos_enlaces = leitor.sinais()

    def _o_governador(self) -> Any:
        subsystem = getattr(self.daemon, "_alto_falante_subsystem", None)
        return getattr(subsystem, "governador", None)

    def _o_governador_publica(self) -> dict[str, Any]:
        governador = self._o_governador()
        if governador is None:
            return {}
        publicado = governador.publicar()
        return dict(publicado) if isinstance(publicado, dict) else {}

    async def _handle_radio_ponte_ligar_aqui(self, params: dict[str, Any]) -> dict[str, Any]:
        uniq = params.get("uniq")
        if not isinstance(uniq, str) or not uniq.strip():
            raise ValueError("radio.ponte.ligar_aqui pede `uniq` do controle")
        governador = self._o_governador()
        if governador is None:
            return {"status": "sem_governador", "uniq": uniq}
        ligou = await asyncio.to_thread(governador.ligar_aqui, uniq.strip())
        return {"status": "ok" if ligou else "sem_adaptador", "uniq": uniq}


    def _a_central(self) -> Any:
        return getattr(self.daemon, "_central_do_radio", None)

    def _a_central_publica(self, entries: list[dict[str, Any]]) -> dict[str, Any]:
        central = self._a_central()
        if central is None:
            return {}
        publicado = central.publicar(entries)
        return dict(publicado) if isinstance(publicado, dict) else {}

    async def _handle_radio_mover(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.integrations.central_do_radio import MOTIVO_OCUPADO

        aparelho = params.get("aparelho")
        destino = params.get("destino")
        if aparelho is not None and not isinstance(aparelho, str):
            raise ValueError("radio.mover: `aparelho` é o endereço do aparelho")
        if destino is not None and not isinstance(destino, str):
            raise ValueError("radio.mover: `destino` é o endereço do adaptador")
        central = self._a_central()
        if central is None:
            return {"status": "sem_central"}
        if aparelho and aparelho.strip():
            movimento = await asyncio.to_thread(
                central.comecar_a_mover, aparelho.strip(), destino or None
            )
        else:
            movimento = await asyncio.to_thread(central.comecar_a_conectar, destino or None)
        status = "ocupado" if movimento.motivo == MOTIVO_OCUPADO else "ok"
        return {"status": status, "movimento": movimento.publicar()}


    _CAMPOS_DA_MIRA = ("ligada", "sensibilidade_h", "sensibilidade_v",
                       "zona_morta_graus_s", "gatilho", "inverter_horizontal", "inverter_vertical",
                       "toque", "mesmo_parado", "lado", "piso", "velocidade_do_jogo")

    def _merge_acessibilidade(self, entries: list[dict[str, Any]]) -> None:
        from hefesto_dualsense4unix.core import (
            ativacao_de_botao,
            curva_do_analogico,
            filtro_de_botao,
        )
        from hefesto_dualsense4unix.daemon.subsystems.mouse import ServicoAcessivel

        store = getattr(self, "store", None)
        daemon = getattr(self, "daemon", None)
        servico = ServicoAcessivel(daemon) if daemon is not None else None
        for entry in entries:
            uniq = entry.get("uniq")
            if not isinstance(uniq, str) or not uniq:
                continue
            tem_modo = (ativacao_de_botao.da_peca(store, uniq) is not None
                        or filtro_de_botao.da_peca(store, uniq) is not None)
            tem_curva = curva_do_analogico.da_peca(store, uniq) is not None
            entry["acessibilidade"] = {
                "ativacao": tem_modo,
                "analogicos": tem_curva,
            }
            uma = servico.publicar(uniq) if servico is not None else None
            if uma is not None:
                entry["acessibilidade"]["acessivel"] = uma

    def _merge_mira(self, entries: list[dict[str, Any]]) -> None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot

        store = getattr(self, "store", None)
        mesa = rot.ativo(store)
        agora = time.monotonic()
        for entry in entries:
            uniq = entry.get("uniq")
            if not isinstance(uniq, str) or not uniq:
                continue
            vale = rot.da_peca(store, uniq, mesa)
            numeros = rot.parametros_da_peca(store, uniq)
            falta = self._o_que_falta_ao_movimento(uniq, idade_aceita=5.0)
            mira = vale if vale is not None and vale.ligado and falta is None else None
            entry["mira"] = {
                "ligada": mira is not None,
                "virtual": mira is not None and rot.virtual_aceso(mira),
                "lado": rot.lado_do_virtual(vale if vale is not None else numeros),
                "destino": mira.destino if mira is not None else rot.DESTINO_NENHUM,
                "toque": vale.toque if vale is not None else rot.DESTINO_NENHUM,
                "sensibilidade_h": numeros.sensibilidade_h,
                "sensibilidade_v": numeros.sensibilidade_v,
                "zona_morta_graus_s": numeros.zona_morta_graus_s,
                "gatilho": numeros.gatilho,
                "inverter_horizontal": numeros.inverter_horizontal,
                "inverter_vertical": numeros.inverter_vertical,
                "parada": (
                    mira is not None and not mira.mesmo_parado
                    and rot.mira_parada(store, uniq, agora)
                ),
                "mesmo_parado": numeros.mesmo_parado,
                "piso": numeros.piso,
                "velocidade_do_jogo": numeros.velocidade_do_jogo,
                **({"motivo": falta} if falta is not None else {}),
            }

    def _o_que_falta_ao_movimento(self, uniq: str, *, idade_aceita: float = 0.0) -> str | None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        registro = getattr(self.daemon, "external_registry", None)
        conectados = registro.snapshot_connected() if registro is not None else ()
        if chave_de_sensor(uniq) not in {chave_de_sensor(u) for u in conectados}:
            return None
        familia = self._garantir_sensor_hub().familia_do_movimento(
            uniq, idade_aceita=idade_aceita
        )
        if familia is None:
            return rot.FRASE_SEM_SENSOR
        if rot.orientar(familia, (0.0, 0.0, 0.0)) is None:
            return rot.FRASE_SEM_MEDIDA
        return None

    async def _handle_mira_set(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.profiles.schema import (
            ControllerOverrides,
            ProfileMovimentoConfig,
        )

        if "inclinacao" in params:
            raise ValueError(
                "mira.set: a inclinação saiu da mira; a mira segue só o giro do controle"
            )
        desconhecidos = sorted(set(params) - {"uniq", *self._CAMPOS_DA_MIRA})
        if desconhecidos:
            raise ValueError(
                f"mira.set não conhece {desconhecidos}: a tela oferece o chip "
                "(`ligada`), o lado dele (`lado`), os deslizantes (`sensibilidade_h`, "
                "`sensibilidade_v`, `zona_morta_graus_s`, `piso`, `velocidade_do_jogo`), o "
                "`gatilho`, os dois `inverter_*`, o `toque` e o `mesmo_parado`, e o resto do "
                "arranjo "
                "mora no perfil"
            )
        pedidos: dict[str, Any] = {}
        if "ligada" in params and not isinstance(params["ligada"], bool):
            raise ValueError(
                "mira.set: 'ligada' precisa ser boolean — true acende o Analógico "
                "Virtual no lado guardado, false o apaga"
            )
        if "lado" in params and params["lado"] not in rot.LADOS_DO_VIRTUAL:
            raise ValueError(
                f"mira.set: 'lado' é um de {', '.join(rot.LADOS_DO_VIRTUAL)} — o "
                "analógico que o giro move"
            )
        o_virtual = "ligada" in params or "lado" in params
        for eixo in ("sensibilidade_h", "sensibilidade_v"):
            if eixo in params:
                valor = params[eixo]
                if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor <= 10:
                    raise ValueError(f"mira.set: '{eixo}' é um inteiro de 0 a 10; 0 desliga o eixo")
                pedidos[eixo] = valor
        if "zona_morta_graus_s" in params:
            valor = params["zona_morta_graus_s"]
            if isinstance(valor, bool) or not isinstance(valor, (int, float)):
                raise ValueError(
                    "mira.set: 'zona_morta_graus_s' é o «Ignorar tremor até», "
                    "em graus por segundo"
                )
            pedidos["zona_morta_graus_s"] = float(valor)
        if "piso" in params:
            valor = params["piso"]
            if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not (
                    0.0 <= valor <= 1.0):
                raise ValueError("mira.set: 'piso' é o início do analógico, de 0 a 1")
            pedidos["piso"] = float(valor)
        if "velocidade_do_jogo" in params:
            valor = params["velocidade_do_jogo"]
            if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not (
                    0.0 < valor <= 2000.0):
                raise ValueError(
                    "mira.set: 'velocidade_do_jogo' é a velocidade da câmera do jogo com o "
                    "analógico no fim, em graus por segundo, até 2000"
                )
            pedidos["velocidade_do_jogo"] = float(valor)
        if "gatilho" in params:
            valor = params["gatilho"]
            if valor is not None and not isinstance(valor, str):
                raise ValueError(
                    "mira.set: 'gatilho' é o botão do «Só enquanto eu segurar», "
                    "ou null para a mira andar sempre"
                )
            pedidos["gatilho"] = valor or None
        for lado in ("inverter_horizontal", "inverter_vertical"):
            if lado in params:
                valor = params[lado]
                if not isinstance(valor, bool):
                    raise ValueError(f"mira.set: '{lado}' precisa ser boolean")
                pedidos[lado] = valor
        if "toque" in params:
            valor = params["toque"]
            if valor not in rot.TOQUES:
                raise ValueError(
                    f"mira.set: 'toque' é um de {', '.join(rot.TOQUES)} — o "
                    "touchpad do computador, o cursor ou as zonas"
                )
            pedidos["toque"] = valor
        if "mesmo_parado" in params:
            valor = params["mesmo_parado"]
            if not isinstance(valor, bool):
                raise ValueError(
                    "mira.set: 'mesmo_parado' precisa ser boolean — o «Mesmo parado» "
                    "do «Só enquanto eu segurar»"
                )
            pedidos["mesmo_parado"] = valor
        if not pedidos and not o_virtual:
            raise ValueError(
                f"mira.set exige ao menos um de {', '.join(self._CAMPOS_DA_MIRA)} "
                "— campo omitido NÃO mexe na mira"
            )
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("mira.set: 'uniq' precisa ser string ou omitido")

        alvo = uniq or self._uniq_do_primario()
        if not alvo:
            return {
                "status": "sem_controle",
                "uniq": None,
                "motivo": (
                    "não há controle na mesa para mirar — a mira é POR PEÇA, e "
                    "cair no primeiro da lista faria a mesa cheia mirar sempre "
                    "com o mesmo controle"
                ),
            }
        chave = self._chave_de_peca_que_grava(alvo)
        if not chave:
            return {
                "status": "sem_endereco",
                "uniq": alvo,
                "motivo": (
                    f"{alvo!r} não é um endereço de rádio de uma peça de "
                    "plástico — sem MAC não há como mirar por um controle"
                ),
            }

        nativo = bool(
            self.daemon is not None and getattr(self.daemon, "is_native_mode", bool)()
        )
        if nativo and {"ligada", "lado", "toque"} & set(params):
            logger.info("mira_set_recusado_no_nativo", uniq=chave)
            return {
                "status": "nativo",
                "uniq": alvo,
                "motivo": (
                    "Modo Nativo: o jogo lê o controle físico direto e não há "
                    "gamepad virtual onde a mira escreva — o chip não grava"
                ),
            }

        falta = (self._o_que_falta_ao_movimento(alvo)
                 if params.get("ligada", "lado" in params) else None)
        if falta is not None:
            logger.info("mira_set_recusado_sem_movimento", uniq=chave)
            return {"status": "sem_movimento", "uniq": alvo, "motivo": falta}

        def o_arranjo(mesa: Any, escritos: dict[str, Any]) -> tuple[Any, Any, bool]:
            try:
                finais = pedidos
                if o_virtual:
                    atual = rot.arranjo_da_peca(
                        mesa, ProfileMovimentoConfig.model_validate(escritos))
                    lado = params.get("lado") or rot.lado_do_virtual(atual)
                    rota = lado if params.get("ligada", True) else rot.DESTINO_NENHUM
                    finais = {"lado": lado, "destino": rota, **pedidos}
                campos = {**escritos, **finais}
                secao = ProfileMovimentoConfig.model_validate(campos)
                return secao, rot.arranjo_da_peca(mesa, secao), escritos != campos
            except ValueError as exc:
                raise ValueError(f"mira.set recusado: {exc}") from exc

        def mudar(perfil: Any) -> tuple[Any, Any]:
            antes = getattr((perfil.controllers or {}).get(chave), "movimento", None)
            escritos = dict(antes.model_dump(exclude_unset=True)) if antes else {}
            secao, arranjo, mudou = o_arranjo(perfil.movimento, escritos)
            if not mudou:
                return None, arranjo
            atuais = dict(perfil.controllers or {})
            atuais[chave] = (atuais.get(chave) or ControllerOverrides()).model_copy(
                update={"movimento": secao})
            return perfil.model_copy(update={"controllers": atuais}), arranjo

        nome = self._perfil_que_grava()
        if nome:
            from hefesto_dualsense4unix.profiles.manager import mudar_o_perfil

            _perfil, gravado, arranjo = await asyncio.to_thread(mudar_o_perfil, nome, mudar)
        else:
            gravado, (_secao, arranjo, _mudou) = False, o_arranjo(
                rot.parametros_da_peca(self.store, chave), {})

        rot.definir_da_peca(self.store, chave, arranjo)
        rot.sincronizar_o_filtro(self.store)
        if {"inverter_horizontal", "inverter_vertical"} & set(params):
            self._esquecer_o_sinal(chave)

        ressalva: str | None = None
        if nativo:
            ressalva = (
                "Modo Nativo: o jogo lê o controle FÍSICO direto e não há gamepad "
                "virtual onde a mira escreva. Os ajustes ficam guardados e valem "
                "quando o modo voltar a Virtual ou Xbox."
            )
        logger.info(
            "mira_set",
            uniq=chave,
            perfil=nome,
            gravado=gravado,
            ligada=arranjo.ligado,
            lado=arranjo.lado,
            sensibilidade_h=arranjo.sensibilidade_h,
            sensibilidade_v=arranjo.sensibilidade_v,
            zona_morta_graus_s=arranjo.zona_morta_graus_s,
            gatilho=arranjo.gatilho,
            inverter_horizontal=arranjo.inverter_horizontal,
            inverter_vertical=arranjo.inverter_vertical,
            toque=arranjo.toque,
            mesmo_parado=arranjo.mesmo_parado,
            nativo=nativo,
        )
        return {
            "status": "ok",
            "uniq": alvo,
            "perfil": nome if isinstance(nome, str) else None,
            "gravado": gravado,
            "ligada": arranjo.ligado,
            "virtual": rot.virtual_aceso(arranjo),
            "lado": rot.lado_do_virtual(arranjo),
            "sensibilidade_h": arranjo.sensibilidade_h,
            "sensibilidade_v": arranjo.sensibilidade_v,
            "zona_morta_graus_s": arranjo.zona_morta_graus_s,
            "gatilho": arranjo.gatilho,
            "inverter_horizontal": arranjo.inverter_horizontal,
            "inverter_vertical": arranjo.inverter_vertical,
            "toque": arranjo.toque,
            "mesmo_parado": arranjo.mesmo_parado,
            "piso": arranjo.piso,
            "velocidade_do_jogo": arranjo.velocidade_do_jogo,
            "alcance": {"tique": "nao_se_aplica" if nativo else "aplicado"},
            "ressalva": ressalva,
        }

    async def _handle_haptica_testar(self, params: dict[str, Any]) -> dict[str, Any]:
        uniq = params.get("uniq")
        if not isinstance(uniq, str) or not uniq.strip():
            raise ValueError("haptica.testar exige 'uniq': o teste é de um controle")
        ligado = params.get("ligado")
        if not isinstance(ligado, bool):
            raise ValueError("haptica.testar exige 'ligado' verdadeiro ou falso")
        sub = getattr(self.daemon, "_alto_falante_subsystem", None)
        testar = getattr(sub, "testar_a_haptica", None)
        if not callable(testar):
            return {
                "status": "sem_som",
                "motivo": "o som do Hefesto não está no ar; reinicie o serviço",
            }
        resposta = testar(uniq.strip(), ligado)
        return dict(resposta) if isinstance(resposta, dict) else {"status": "sem_som"}


    async def _handle_radio_busca_set(self, params: dict[str, Any]) -> dict[str, Any]:
        ligada = params.get("ligada")
        destino = params.get("destino")
        if not isinstance(ligada, bool):
            raise ValueError("radio.busca.set: `ligada` é true ou false")
        if destino is not None and not isinstance(destino, str):
            raise ValueError("radio.busca.set: `destino` é o endereço do adaptador")
        central = self._a_central()
        if central is None:
            return {"status": "sem_central", "busca": None}
        resposta = await asyncio.to_thread(
            central.ligar_a_busca, ligada, (destino or "").strip() or None)
        return dict(resposta)

    async def _handle_radio_dispensar(self, params: dict[str, Any]) -> dict[str, Any]:
        aparelho = params.get("aparelho")
        if not isinstance(aparelho, str) or not aparelho.strip():
            raise ValueError("radio.dispensar: `aparelho` é o endereço do aparelho")
        central = self._a_central()
        if central is None:
            return {"status": "sem_central", "dispensado": False}
        feito = await asyncio.to_thread(central.dispensar, aparelho)
        atual = central.movimento_de(aparelho)
        if feito is None and atual is not None and atual.em_curso:
            return {"status": "ocupado", "dispensado": False}
        return {"status": "ok", "dispensado": feito is not None}

    def _merge_no_jogo(self, entries: list[dict[str, Any]]) -> None:
        primario = (
            getattr(self.daemon, "_gamepad_device", None) if self.daemon is not None else None
        )
        dos_outros = self._coop_pads_que_mandam()
        for entry in entries:
            uniq = entry.get("uniq")
            uniq = uniq if isinstance(uniq, str) and uniq else None
            if entry.get("is_primary"):
                pad = primario
            else:
                pad = dos_outros.get(uniq) if uniq is not None else None
            entry["no_jogo"] = self._eixos_do_pad(pad)

    def _coop_pads_que_mandam(self) -> dict[str, Any]:
        coop = getattr(self.daemon, "_coop_manager", None) if self.daemon is not None else None
        players = getattr(coop, "_players", None) if coop is not None else None
        if not isinstance(players, dict):
            return {}
        pads: dict[str, Any] = {}
        for mac, player in players.items():
            if not isinstance(mac, str) or mac.startswith("path:"):
                continue
            vpad = getattr(player, "vpad", None)
            if vpad is None or getattr(player, "cedido_ao_primario", False) is True:
                continue
            pads[mac] = vpad
        return pads

    @staticmethod
    def _eixos_do_pad(pad: Any) -> dict[str, int] | None:
        if pad is None:
            return None
        eixos = getattr(pad, "eixos_no_jogo", None)
        if not isinstance(eixos, tuple) or len(eixos) != 4:
            return None
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in eixos):
            return None
        return dict(zip(("lx", "ly", "rx", "ry"), eixos, strict=True))

    _ZERO_PARADO = "parado"
    _ZERO_MEDINDO = "medindo"
    _ZERO_PRONTO = "pronto"
    _ZERO_MEXEU = "mexeu"
    _INTERVALO_DO_ZERO_S = 0.02

    def _estados_do_zero(self) -> dict[str, str]:
        estados = getattr(self, "_estados_do_zero_por_chave", None)
        if not isinstance(estados, dict):
            estados = {}
            self._estados_do_zero_por_chave = estados
        return estados

    async def _handle_motion_calibrate(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        uniq = params.get("uniq")
        if not isinstance(uniq, str) or not chave_de_sensor(uniq):
            raise ValueError("motion.calibrate exige 'uniq': o zero é de um controle")
        uniq = uniq.strip()
        chave = chave_de_sensor(uniq)
        estados = self._estados_do_zero()
        resposta = {
            "status": self._ZERO_MEDINDO, "uniq": uniq, "segundos": float(rot.SEGUNDOS_DO_ZERO),
        }
        if estados.get(chave) == self._ZERO_MEDINDO:
            return resposta
        estados[chave] = self._ZERO_MEDINDO
        tarefa = asyncio.get_running_loop().create_task(self._medir_o_zero(uniq, chave))
        em_voo = getattr(self, "_medidas_do_zero_em_voo", None)
        if not isinstance(em_voo, set):
            em_voo = set()
            self._medidas_do_zero_em_voo = em_voo
        em_voo.add(tarefa)
        tarefa.add_done_callback(em_voo.discard)
        return resposta

    async def _medir_o_zero(self, uniq: str, chave: str) -> None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.utils.session import gravar_os_zeros

        estados = self._estados_do_zero()
        try:
            hub = self._garantir_sensor_hub()
            laco = asyncio.get_running_loop()
            fim = laco.time() + float(rot.SEGUNDOS_DO_ZERO)
            amostras: list[tuple[Any, Any]] = []
            while laco.time() < fim:
                giro = hub.velocidade_do_movimento(uniq)
                acel = hub.aceleracao_do_movimento(uniq)
                if giro is not None and acel is not None:
                    amostras.append((giro, acel))
                await asyncio.sleep(self._INTERVALO_DO_ZERO_S)
            zero = rot.medir_o_zero(amostras)
            if zero is None:
                lidas = len(amostras) >= rot.MINIMO_DE_AMOSTRAS_DO_ZERO
                estados[chave] = self._ZERO_MEXEU if lidas else self._ZERO_PARADO
                logger.info("zero_nao_guardado", uniq=uniq, amostras=len(amostras),
                            quieto=round(rot.fracao_quieta(amostras), 2))
                return
            anterior = rot.zero_de(self.store, uniq)
            rot.definir_o_zero(self.store, uniq, zero)
            gravou = await asyncio.to_thread(gravar_os_zeros, rot.zeros_para_gravar(self.store))
            if not gravou:
                rot.definir_o_zero(self.store, uniq, anterior)
                estados[chave] = self._ZERO_PARADO
                logger.warning("zero_nao_gravado", uniq=uniq)
                return
            estados[chave] = self._ZERO_PRONTO
            logger.info("zero_guardado", uniq=uniq, vies=[round(v, 3) for v in zero.giro])
        except asyncio.CancelledError:
            estados[chave] = self._ZERO_PARADO
            raise
        except Exception as exc:
            estados[chave] = self._ZERO_PARADO
            logger.warning("zero_falhou", uniq=uniq, err=str(exc))

    def _merge_zero(self, entries: list[dict[str, Any]]) -> None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        estados = self._estados_do_zero()
        for entry in entries:
            uniq = entry.get("uniq")
            if not isinstance(uniq, str) or not chave_de_sensor(uniq):
                entry["zero"] = None
                continue
            guardado = rot.zero_de(self.store, uniq) is not None
            estado = estados.get(chave_de_sensor(uniq))
            if estado is None:
                estado = self._ZERO_PRONTO if guardado else self._ZERO_PARADO
            entry["zero"] = {"estado": estado, "guardado": guardado}

    _SINAL_MEDINDO = "medindo"
    _SINAL_NAO_MEDIDO = "nao_medido"

    def _estados_do_sinal(self) -> dict[str, dict[str, str]]:
        estados = getattr(self, "_estados_do_sinal_por_chave", None)
        if not isinstance(estados, dict):
            estados = {}
            self._estados_do_sinal_por_chave = estados
        return estados

    def _esquecer_o_sinal(self, uniq: str) -> None:
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        estados = self._estados_do_sinal()
        chave = chave_de_sensor(uniq)
        if estados.get(chave, {}).get("estado") != self._SINAL_MEDINDO:
            estados.pop(chave, None)

    async def _handle_motion_sinal(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        uniq = params.get("uniq")
        if not isinstance(uniq, str) or not chave_de_sensor(uniq):
            raise ValueError("motion.sinal exige 'uniq': o sinal é de um controle")
        uniq = uniq.strip()
        chave = chave_de_sensor(uniq)
        estados = self._estados_do_sinal()
        resposta = {
            "status": self._SINAL_MEDINDO, "uniq": uniq, "segundos": float(rot.SEGUNDOS_DO_SINAL),
        }
        if estados.get(chave, {}).get("estado") == self._SINAL_MEDINDO:
            return resposta
        estados[chave] = {"estado": self._SINAL_MEDINDO}
        tarefa = asyncio.get_running_loop().create_task(self._medir_o_sinal(uniq, chave))
        em_voo = getattr(self, "_medidas_do_sinal_em_voo", None)
        if not isinstance(em_voo, set):
            em_voo = set()
            self._medidas_do_sinal_em_voo = em_voo
        em_voo.add(tarefa)
        tarefa.add_done_callback(em_voo.discard)
        return resposta

    async def _medir_o_sinal(self, uniq: str, chave: str) -> None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot

        estados = self._estados_do_sinal()
        try:
            hub = self._garantir_sensor_hub()
            laco = asyncio.get_running_loop()
            fim = laco.time() + float(rot.SEGUNDOS_DO_SINAL)
            amostras: list[tuple[Any, Any]] = []
            while laco.time() < fim:
                giro = rot.descontar_o_vies(self.store, uniq, hub.velocidade_do_movimento(uniq))
                if giro is not None:
                    amostras.append((giro, hub.aceleracao_do_movimento(uniq)))
                await asyncio.sleep(self._INTERVALO_DO_ZERO_S)
            arranjo = rot.parametros_da_peca(self.store, uniq)
            estados[chave] = rot.conferir_o_sinal(amostras, arranjo, self._INTERVALO_DO_ZERO_S)
            logger.info("sinal_conferido", uniq=uniq, **estados[chave])
        except asyncio.CancelledError:
            estados[chave] = {"estado": rot.SINAL_PARADO}
            raise
        except Exception as exc:
            estados[chave] = {"estado": rot.SINAL_PARADO}
            logger.warning("sinal_falhou", uniq=uniq, err=str(exc))

    async def _handle_motion_rampa(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO, chave_de_sensor

        uniq = params.get("uniq")
        pedido = params.get("pedido")
        if not isinstance(uniq, str) or not chave_de_sensor(uniq):
            raise ValueError("motion.rampa exige 'uniq': a rampa é de um controle")
        if pedido not in ("comecar", "andou", "parar"):
            raise ValueError("motion.rampa: 'pedido' é uma de comecar, andou, parar")
        uniq = uniq.strip()
        agora = time.monotonic()
        if pedido == "parar":
            rot.parar_a_rampa(self.store, uniq, agora)
            return {"status": "parada", "uniq": uniq}
        if pedido == "andou":
            valor = rot.parar_a_rampa(self.store, uniq, agora)
            if valor is None:
                return {"status": "parada", "uniq": uniq}
            piso = round(valor, 2)
            corpo = await self._handle_mira_set({"uniq": uniq, "piso": piso})
            return {"status": corpo.get("status"), "uniq": uniq, "piso": piso}
        if self.daemon is not None and getattr(self.daemon, "is_native_mode", bool)():
            return {"status": "nativo", "uniq": uniq}
        if not REGISTRO.jogo_aberto():
            return {"status": "sem_jogo", "uniq": uniq}
        vale = rot.da_peca(self.store, uniq, rot.ativo(self.store))
        if (vale is None or not rot.virtual_aceso(vale)
                or self._o_que_falta_ao_movimento(uniq) is not None):
            return {"status": "sem_mira", "uniq": uniq}
        rot.comecar_a_rampa(self.store, uniq, agora)
        return {"status": "subindo", "uniq": uniq, "segundos": float(rot.TEMPO_DA_RAMPA_S)}

    def _merge_passos_da_calibrar(self, entries: list[dict[str, Any]]) -> None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        estados = self._estados_do_sinal()
        agora = time.monotonic()
        for entry in entries:
            uniq = entry.get("uniq")
            if not isinstance(uniq, str) or not chave_de_sensor(uniq):
                entry["sinal"] = entry["rampa"] = None
                continue
            entry["sinal"] = estados.get(
                chave_de_sensor(uniq), {"estado": self._SINAL_NAO_MEDIDO})
            valor = rot.rampa_agora(self.store, uniq, agora)
            entry["rampa"] = {"subindo": valor is not None, "valor": valor}

    async def _grava_a_acessibilidade(
        self, metodo: str, secao: str, params: dict[str, Any], *, por_peca: bool
    ) -> dict[str, Any]:
        from hefesto_dualsense4unix.profiles import schema

        modelo: Any = {
            "ativacao": schema.ProfileAtivacaoConfig,
            "analogicos": schema.ProfileAnalogicosConfig,
            "cursor": schema.ProfileCursorConfig,
        }[secao]
        campos_do_modelo = set(modelo.model_fields)
        desconhecidos = sorted(set(params) - {"uniq", *campos_do_modelo})
        if desconhecidos:
            raise ValueError(
                f"{metodo} não conhece {desconhecidos}: os campos são "
                f"{', '.join(sorted(campos_do_modelo))}"
            )
        pedidos = {k: v for k, v in params.items() if k != "uniq"}
        if not pedidos:
            raise ValueError(
                f"{metodo} exige ao menos um de {', '.join(sorted(campos_do_modelo))} "
                "— campo omitido NÃO mexe na seção"
            )
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError(f"{metodo}: 'uniq' precisa ser string ou omitido")
        if uniq is not None and not por_peca:
            raise ValueError(f"{metodo}: o cursor é do perfil, não de uma peça")

        nome = self._perfil_que_grava()
        if not nome:
            return {"status": "sem_perfil", "uniq": uniq,
                    "motivo": "não há perfil valendo onde gravar a seção"}
        chave: str | None = None
        if uniq is not None:
            chave = self._chave_de_peca_que_grava(uniq)
            if not chave:
                return {"status": "sem_endereco", "uniq": uniq,
                        "motivo": f"{uniq!r} não é o endereço de rádio de uma peça de plástico"}

        from hefesto_dualsense4unix.profiles.manager import mudar_o_perfil

        def mudar(perfil: Any) -> tuple[Any, Any]:
            dele = (perfil.controllers or {}).get(chave) if chave else None
            antes = getattr(dele, secao, None) if chave else getattr(perfil, secao, None)
            escritos = dict(antes.model_dump(exclude_unset=True)) if antes is not None else {}
            campos = {**escritos, **pedidos}
            try:
                nova = modelo.model_validate(campos)
            except ValueError as exc:
                raise ValueError(f"{metodo} recusado: {exc}") from exc
            if escritos == campos:
                return None, nova
            if not chave:
                return perfil.model_copy(update={secao: nova}), nova
            atuais = dict(perfil.controllers or {})
            da_peca = atuais.get(chave) or schema.ControllerOverrides()
            atuais[chave] = da_peca.model_copy(update={secao: nova})
            return perfil.model_copy(update={"controllers": atuais}), nova

        perfil, gravado, nova = await asyncio.to_thread(
            mudar_o_perfil, nome, mudar)

        relatorio: dict[str, str] = {}
        aplicar = getattr(self.profile_manager, "apply_acessibilidade", None)
        if callable(aplicar):
            aplicar(perfil, relatorio=relatorio)
        logger.info("perfil_acessibilidade_set", metodo=metodo, perfil=nome, uniq=chave,
                    gravado=gravado)
        return {
            "status": "ok",
            "uniq": uniq,
            "perfil": nome,
            "gravado": gravado,
            secao: nova.model_dump(),
            "alcance": {"tique": relatorio.get("acessibilidade", "aplicado")},
        }

    async def _handle_perfil_ativacao_set(self, params: dict[str, Any]) -> dict[str, Any]:
        return await self._grava_a_acessibilidade(
            "perfil.ativacao.set", "ativacao", params, por_peca=True)

    async def _handle_perfil_analogicos_set(self, params: dict[str, Any]) -> dict[str, Any]:
        return await self._grava_a_acessibilidade(
            "perfil.analogicos.set", "analogicos", params, por_peca=True)

    async def _handle_perfil_cursor_set(self, params: dict[str, Any]) -> dict[str, Any]:
        return await self._grava_a_acessibilidade(
            "perfil.cursor.set", "cursor", params, por_peca=False)

    async def _handle_sequencia_gravar(self, params: dict[str, Any]) -> dict[str, Any]:
        import time

        from hefesto_dualsense4unix.core import ativacao_de_botao

        acao = str(params.get("acao") or "estado")
        if acao not in ("iniciar", "parar", "estado"):
            raise ValueError(
                "sequencia.gravar: 'acao' é iniciar, parar ou estado")
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("sequencia.gravar: 'uniq' precisa ser string ou omitido")
        if acao == "iniciar":
            ativacao_de_botao.gravar_iniciar(self.store, uniq, time.monotonic())
        if acao == "parar":
            passos = ativacao_de_botao.gravar_parar(self.store)
            return {"status": "ok", "gravando": False, "passos": passos}
        gravando, passos = ativacao_de_botao.gravar_estado(self.store)
        return {"status": "ok", "gravando": gravando, "passos": passos}

    async def _handle_sequencia_tocar(self, params: dict[str, Any]) -> dict[str, Any]:
        import time

        from hefesto_dualsense4unix.core import ativacao_de_botao
        from hefesto_dualsense4unix.profiles import schema

        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("sequencia.tocar: 'uniq' precisa ser string ou omitido")
        desconhecidos = sorted(set(params) - {"uniq", "passos", "jeito", "ritmo"})
        if desconhecidos:
            raise ValueError(f"sequencia.tocar não conhece {desconhecidos}")
        try:
            seq = schema.SequenciaDeBotao.model_validate(
                {k: v for k, v in params.items() if k != "uniq"})
        except ValueError as exc:
            raise ValueError(f"sequencia.tocar recusado: {exc}") from exc
        motivo = ativacao_de_botao.recusar((), (), {}, {}, (), {seq.passos[0].botao: seq})
        if motivo:
            raise ValueError(f"sequencia.tocar recusado: {motivo}")
        ativacao_de_botao.tocar_agora(self.store, uniq, seq, time.monotonic())
        return {"status": "ok", "passos": len(seq.passos)}

    async def _handle_desktop_arranjo_repor(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        repor = getattr(self.daemon, "_repor_o_point_and_click", None)
        if not callable(repor):
            return {"status": "failed", "reposto": False}
        return {"status": "ok", "reposto": bool(repor())}

    async def _manifesto_da_janela(self, mod: str) -> tuple[Any, Any] | None:
        from hefesto_dualsense4unix.mods.instalador import (
            InstalacaoRecusadaError,
            manifesto_instalado,
        )

        supervisor = getattr(self.daemon, "_mods_supervisor", None) if self.daemon else None
        if supervisor is None:
            return None
        try:
            manifesto = await asyncio.to_thread(
                manifesto_instalado, mod, lugares=supervisor.lugares)
        except InstalacaoRecusadaError as exc:
            raise ValueError(exc.frase) from exc
        return manifesto, supervisor.porta

    async def _handle_mods_acao(self, params: dict[str, Any]) -> dict[str, Any]:
        mod = self._mod_do_pedido(params)
        acao = params.get("acao")
        alvo, valor = params.get("alvo"), params.get("valor")
        if not isinstance(acao, str) or not acao:
            raise ValueError("o pedido não diz qual ação")
        if alvo is not None and (not isinstance(alvo, str) or not 1 <= len(alvo) <= 40):
            raise ValueError("o alvo é o id de um aparelho, de 1 a 40 letras")
        achado = await self._manifesto_da_janela(mod)
        if achado is None:
            return {"enviada": False}
        manifesto, porta = achado
        geridos = manifesto.aparelhos_acoes
        if alvo is not None and geridos is not None and geridos.barra is not None \
                and acao == geridos.barra.id:
            return _barra_do_aparelho(manifesto, porta, mod, alvo, valor, params.get("soltou"))
        if valor is not None and not isinstance(valor, (bool, str)):
            raise ValueError("o valor da ação é verdadeiro, falso ou o id de uma opção")
        declaradas = (geridos.acoes if geridos else []) if alvo is not None else manifesto.acoes
        conhecida = any(a.id == acao for a in declaradas)
        _conferir_a_acao(manifesto, porta, mod, alvo, acao, valor, conhecida)
        return await _enviar_a_acao(porta, mod, acao, alvo, valor, declaradas)

    async def _handle_mods_livre(self, params: dict[str, Any]) -> dict[str, Any]:
        mod = self._mod_do_pedido(params)
        opcao_id, valor, soltou = params.get("id"), params.get("valor"), params.get("soltou", False)
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not 0 <= valor <= 1:
            raise ValueError("o valor do livre vai de 0 a 1")
        if not isinstance(soltou, bool):
            raise ValueError("o soltou é verdadeiro ou falso")
        achado = await self._manifesto_da_janela(mod)
        if achado is None:
            return {"enviado": False}
        manifesto, porta = achado
        livre = manifesto.opcao_livre
        if livre is None or livre.id != opcao_id:
            raise ValueError(f"«{manifesto.nome}» não declara o controle livre «{opcao_id}».")
        from hefesto_dualsense4unix.mods.manifesto import MODOS_DO_LIVRE

        modo = params.get("modo", MODOS_DO_LIVRE[0] if livre.modos else None)
        if not livre.modos and modo is not None:
            raise ValueError(f"«{manifesto.nome}» não declara os modos do controle livre.")
        if livre.modos and modo not in MODOS_DO_LIVRE:
            raise ValueError("o modo do livre é soltar, segurar ou repetir")
        com_modo = {"modo": modo} if livre.modos else {}
        return {"enviado": bool(porta.livre(mod, livre.id, float(valor), soltou=soltou,
                                            **com_modo))}

    async def _handle_mods_opcao(self, params: dict[str, Any]) -> dict[str, Any]:
        mod = self._mod_do_pedido(params)
        opcao_id, valor = params.get("id"), params.get("valor")
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            raise ValueError("o valor do deslizante é um número")
        achado = await self._manifesto_da_janela(mod)
        if achado is None:
            return {"enviado": False}
        manifesto, porta = achado
        opcao = next((o for o in manifesto.opcoes
                      if o.id == opcao_id and o.tipo == "deslizante"), None)
        if opcao is None:
            raise ValueError(f"«{manifesto.nome}» não declara o deslizante «{opcao_id}».")
        if not opcao.minimo <= valor <= opcao.maximo:
            raise ValueError(f"o valor de «{opcao.id}» vai de {opcao.minimo:g} a {opcao.maximo:g}")
        return {"enviado": bool(porta.opcao_viva(mod, opcao.id, valor))}

    async def _handle_mods_mensagem(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.mods.porta import RecusaError

        mod = self._mod_do_pedido(params)
        achado = await self._manifesto_da_janela(mod)
        if achado is None:
            return {"enviada": False, "respondeu": False, "resposta": None}
        manifesto, porta = achado
        if manifesto.pagina is None:
            raise ValueError(f"«{manifesto.nome}» não declara página na janela.")
        try:
            return dict(await porta.mensagem(mod, params.get("dados")))
        except RecusaError as recusa:
            return {"enviada": False, "respondeu": False, "resposta": None,
                    "recusa": recusa.frase}

    async def _handle_rumble_padrao_provar(self, params: dict[str, Any]) -> dict[str, Any]:
        uniq = _uniq_do_rumble(params, "rumble.padrao.provar")
        if uniq is None:
            raise ValueError("rumble.padrao.provar exige 'uniq': a prévia é de um controle")
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import provar_o_padrao

        return await asyncio.to_thread(provar_o_padrao, self.daemon, uniq)


def _barra_do_aparelho(manifesto: Any, porta: Any, mod: str, alvo: str, valor: Any,
                       soltou: Any) -> dict[str, Any]:
    barra = manifesto.aparelhos_acoes.barra
    if not barra.valor_na_faixa(valor):
        raise ValueError(f"o valor de «{barra.id}» vai de {barra.minimo:g} a {barra.maximo:g}")
    if not isinstance(soltou, bool):
        raise ValueError("o soltou da barra é verdadeiro ou falso")
    return {"enviada": bool(porta.barra(mod, barra.id, alvo, float(valor), soltou=soltou))}


def _conferir_a_acao(manifesto: Any, porta: Any, mod: str, alvo: str | None, acao: str,
                     valor: Any, declarada: bool) -> None:
    if declarada:
        if valor is not None and not isinstance(valor, bool):
            raise ValueError("o valor da ação é verdadeiro ou falso")
        return
    controle = _controle_do_alvo(manifesto, porta, mod, alvo, acao)
    if controle is None:
        onde = "nos aparelhos" if alvo is not None else "na janela"
        raise ValueError(f"«{manifesto.nome}» não declara a ação «{acao}» {onde}.")
    _conferir_o_valor_do_controle(controle, valor)


async def _enviar_a_acao(porta: Any, mod: str, acao: str, alvo: str | None, valor: Any,
                         declaradas: list[Any]) -> dict[str, Any]:
    if any(a.id == acao and a.responde for a in declaradas):
        return dict(await porta.acao_com_resposta(mod, acao, alvo=alvo, valor=valor))
    return {"enviada": bool(porta.acao(mod, acao, alvo=alvo, valor=valor))}


def _controle_do_alvo(manifesto: Any, porta: Any, mod: str, alvo: str | None,
                      acao: str) -> dict[str, Any] | None:
    if alvo is None or manifesto.aparelhos_controles is None:
        return None
    estado = porta.agora_de(mod)
    aparelho = next((a for a in estado.get("aparelhos") or [] if a.get("id") == alvo), None)
    controles = (aparelho or {}).get("controles") or []
    return next((c for c in controles if c.get("id") == acao), None)


def _conferir_o_valor_do_controle(controle: dict[str, Any], valor: Any) -> None:
    if controle["tipo"] == "chave":
        if not isinstance(valor, bool):
            raise ValueError("o valor da chave é verdadeiro ou falso")
        return
    ids = [o["id"] for o in controle.get("opcoes") or []]
    if valor not in ids:
        raise ValueError(f"o valor de «{controle['id']}» é uma de: {', '.join(ids)}")


def _uniq_do_rumble(params: dict[str, Any], metodo: str) -> str | None:
    uniq = params.get("uniq")
    if uniq is None:
        return None
    if not isinstance(uniq, str) or not uniq.strip():
        raise ValueError(f"{metodo}: 'uniq' precisa ser o endereço do controle")
    return uniq.strip()


_PROC = "/proc"
_DESCONHECIDO = "desconhecido"
_INTERNO = "interno"
_TETO_DO_NOME = 60
_TETO_DE_QUEM_PEDE = 64
_INTERPRETES = ("python", "bash", "sh", "zsh", "node")


@dataclass
class Chamador:
    pid: int | None = None
    _nome: str | None = None

    @property
    def nome(self) -> str:
        if self._nome is None:
            self._nome = nome_do_processo(self.pid)
        return self._nome


chamador_de_agora: ContextVar[Chamador | None] = ContextVar(
    "hefesto_chamador_de_agora", default=None
)
"""Posta pelo servidor ao aceitar a conexão; vazia quando o pedido nasce dentro do serviço."""


def nome_do_processo(pid: int | None) -> str:
    if not isinstance(pid, int) or pid <= 0:
        return _DESCONHECIDO
    try:
        with open(os.path.join(_PROC, str(pid), "cmdline"), "rb") as arq:
            bruto = arq.read()
    except OSError:
        bruto = b""
    argv = [a.decode("utf-8", "replace") for a in bruto.split(b"\0") if a]
    nome = ""
    if argv:
        exe = os.path.basename(argv[0])
        nome = exe
        if exe.startswith(_INTERPRETES):
            resto = argv[1:]
            for i, arg in enumerate(resto):
                if arg == "-m" and i + 1 < len(resto):
                    nome = resto[i + 1]
                    break
                if not arg.startswith("-"):
                    nome = os.path.basename(arg)
                    break
    if not nome:
        try:
            with open(os.path.join(_PROC, str(pid), "comm"), encoding="utf-8") as arq:
                nome = arq.read().strip()
        except OSError:
            nome = ""
    return nome[:_TETO_DO_NOME] or _DESCONHECIDO


class QuemPedeAVibracao:
    def __init__(self) -> None:
        self._vistos: dict[tuple[str, str, int | None], list[Any]] = {}

    def anotar(
        self, controle: str, chamador: Chamador | None, metodo: str, par: Any
    ) -> None:
        pid = chamador.pid if chamador is not None else None
        nome = chamador.nome if chamador is not None else _INTERNO
        chave = (controle, nome, pid)
        visto = self._vistos.get(chave)
        if visto is not None and visto[0] == (metodo, par):
            visto[1] += 1
            n = visto[1]
            if n >= 2 and n & (n - 1) == 0:
                visto[2] = n
                self._escrever("vibracao_pedida_repetida", chave, metodo, par, repeticoes=n)
            return
        if visto is not None:
            if visto[1] > visto[2]:
                self._escrever(
                    "vibracao_pedida_repetida", chave, visto[0][0], visto[0][1],
                    repeticoes=visto[1],
                )
            del self._vistos[chave]
        elif len(self._vistos) >= _TETO_DE_QUEM_PEDE:
            self._vistos.pop(next(iter(self._vistos)))
        self._vistos[chave] = [(metodo, par), 0, 0]
        self._escrever("vibracao_pedida_por", chave, metodo, par)

    @staticmethod
    def _escrever(
        evento: str, chave: tuple[str, str, int | None], metodo: str, par: Any, **extra: Any
    ) -> None:
        controle, nome, pid = chave
        logger.info(
            evento, chamador=nome, pid=pid, controle=controle, pedido=metodo, par=par, **extra
        )


def _controle_do_diario(uniq: str | None) -> str:
    from hefesto_dualsense4unix.core.formas_do_endereco import mascarar, mascarar_endereco

    if not uniq:
        return "todos"
    return mascarar_endereco(uniq) or mascarar(uniq)


def anotar_quem_pede_a_vibracao(
    handlers: Any, metodo: str, uniq: str | None, par: Any
) -> None:
    try:
        registro = getattr(handlers, "_quem_pede_a_vibracao", None)
        if registro is None:
            registro = QuemPedeAVibracao()
            handlers._quem_pede_a_vibracao = registro
        registro.anotar(_controle_do_diario(uniq), chamador_de_agora.get(), metodo, par)
    except Exception:
        logger.debug("quem_pede_a_vibracao_falhou", exc_info=True)


def _chaves_dos_assentos(registry: Any) -> set[str]:
    ligados = IpcHandlersMixin._connected_keys(registry)
    lugares = getattr(registry, "lugares_da_mesa", None)
    if not callable(lugares):
        return ligados
    try:
        na_mesa = {int(r) for r in lugares()}
        postos = registry.snapshot().items()
    except Exception:
        return ligados
    return ligados | {str(k) for k, r in postos if r in na_mesa}


def _ligado(entrada: tuple[int, int, str, Any]) -> bool:
    return entrada[2] in IpcHandlersMixin._connected_keys(entrada[3])


def _fora_da_mesa(mesa: list[tuple[int, int, str, Any]], numero: int) -> bool:
    if numero <= sum(1 for e in mesa if _ligado(e)):
        return False
    return numero > len(mesa) or not _ligado(mesa[numero - 1])


def _amostra_da_luz_do_mic(cru: Any) -> int | None:
    if isinstance(cru, bool) or not isinstance(cru, int):
        return None
    return int(cru)


def _o_microfone_do_jogo_no_vpad(vp: Any) -> dict[str, Any]:
    mudo = getattr(vp, "mic_mudo_do_jogo_amostra", None)
    return {
        "mic_led_do_jogo": _contador_do_vpad(vp, "mic_led_do_jogo"),
        "mic_led_do_jogo_amostra": _amostra_da_luz_do_mic(
            getattr(vp, "mic_led_do_jogo_amostra", None)
        ),
        "mic_mudo_do_jogo": _contador_do_vpad(vp, "mic_mudo_do_jogo"),
        "mic_mudo_do_jogo_amostra": mudo if isinstance(mudo, bool) else None,
        "mic_eco_do_driver": _contador_do_vpad(vp, "mic_eco_do_driver"),
        "mic_do_jogo_retido": _contador_do_vpad(vp, "mic_do_jogo_retido"),
    }


def _a_luz_do_jogo_no_controle(status: dict[str, Any], uniq: Any) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import luz_do_mic_do_jogo

    do_jogo = luz_do_mic_do_jogo(str(uniq or ""))
    if do_jogo is not None:
        status["luz_do_mic_do_jogo"] = int(do_jogo)


def _com_a_marca_do_f_hid(result: dict[str, Any]) -> None:
    emulacao = result.get("gamepad_emulation")
    if isinstance(emulacao, dict):
        from hefesto_dualsense4unix.integrations import pad_usb

        emulacao["get_report_sized"] = pad_usb.marca_do_f_hid_medida()
        faltam = pad_usb.marcas_do_f_hid_que_faltaram()
        emulacao["f_hid_marcas_que_faltam"] = None if faltam is None else list(faltam)


def _na_steam(handlers: Any) -> bool:
    from hefesto_dualsense4unix.profiles.steam_app import e_janela_do_cliente_steam

    store = getattr(handlers, "store", None)
    return bool(e_janela_do_cliente_steam(getattr(store, "window_detect_current_class", None)))


def _no_jogo_em_foco(handlers: Any) -> bool:
    do_computador = getattr(getattr(handlers, "daemon", None), "toque_do_computador", False)
    return do_computador is not True and not _na_steam(handlers)


def _sem_os_campos_aposentados(overrides: Any) -> Any:
    if not isinstance(overrides, dict):
        return overrides
    for aposentado in sorted(CAMPOS_APOSENTADOS & set(overrides)):
        if aposentado not in _APOSENTADOS_AVISADOS:
            _APOSENTADOS_AVISADOS.add(aposentado)
            logger.warning("daemon.reload.campo_aposentado", campo=aposentado)
    return {k: v for k, v in overrides.items() if k not in CAMPOS_APOSENTADOS}


CAMPOS_APOSENTADOS = frozenset({"auto_reconnect", "reconnect_backoff_sec", "plugins_enabled"})
_APOSENTADOS_AVISADOS: set[str] = set()

CAMPOS_DE_SUBIDA = frozenset({
    "poll_hz", "ipc_enabled", "udp_enabled", "udp_host", "udp_port", "dsu_enabled", "dsu_port",
    "autoswitch_enabled", "metrics_enabled", "metrics_port", "mic_button_toggles_system",
})


def _o_booleano(campo: str, valor: Any) -> bool:
    if not isinstance(valor, bool):
        raise ValueError(f"daemon.reload: '{campo}' precisa ser booleano")
    return valor


def _o_inteiro_entre(minimo: int, maximo: int) -> Callable[[str, Any], int]:
    def _conferir(campo: str, valor: Any) -> int:
        if not isinstance(valor, int) or isinstance(valor, bool):
            raise ValueError(f"daemon.reload: '{campo}' precisa ser inteiro")
        if not minimo <= valor <= maximo:
            raise ValueError(f"daemon.reload: '{campo}' precisa ficar entre {minimo} e {maximo}")
        return valor

    return _conferir


def _um_de(opcoes: tuple[str, ...]) -> Callable[[str, Any], str]:
    def _conferir(campo: str, valor: Any) -> str:
        if not isinstance(valor, str) or valor not in opcoes:
            raise ValueError(f"daemon.reload: '{campo}' precisa ser um de {list(opcoes)}")
        return valor

    return _conferir


def _o_comando(campo: str, valor: Any) -> list[str]:
    if (
        not isinstance(valor, list)
        or len(valor) > 32
        or not all(isinstance(p, str) and 0 < len(p) <= 1024 for p in valor)
    ):
        raise ValueError(f"daemon.reload: '{campo}' precisa ser lista de até 32 textos")
    return list(valor)


def _o_multiplicador(campo: str, valor: Any) -> float:
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        raise ValueError(f"daemon.reload: '{campo}' precisa ser número")
    if not 0.0 <= valor <= RUMBLE_CUSTOM_MULT_MAX:
        raise ValueError(
            f"daemon.reload: '{campo}' precisa ficar entre 0.0 e {RUMBLE_CUSTOM_MULT_MAX}"
        )
    return float(valor)


def config_do_reload_conferida(overrides: dict[str, Any]) -> dict[str, Any]:
    from hefesto_dualsense4unix.core import limites_do_mouse as _um
    from hefesto_dualsense4unix.daemon.lifecycle import RUMBLE_POLICIES, DaemonConfig

    confere: dict[str, Callable[[str, Any], Any]] = {
        "mouse_emulation_enabled": _o_booleano,
        "keyboard_emulation_enabled": _o_booleano,
        "mouse_speed": _o_inteiro_entre(_um.MOUSE_SPEED_MIN, _um.MOUSE_SPEED_MAX),
        "mouse_scroll_speed": _o_inteiro_entre(_um.SCROLL_SPEED_MIN, _um.SCROLL_SPEED_MAX),
        "ps_button_action": _um_de(get_args(get_type_hints(DaemonConfig)["ps_button_action"])),
        "ps_button_command": _o_comando,
        "rumble_policy": _um_de(tuple(RUMBLE_POLICIES)),
        "rumble_policy_custom_mult": _o_multiplicador,
    }
    conferido: dict[str, Any] = {}
    for campo in sorted(overrides):
        if campo in CAMPOS_DE_SUBIDA:
            raise ValueError(f"daemon.reload: '{campo}' vale ao reiniciar o serviço")
        conferir = confere.get(campo)
        if conferir is None:
            raise ValueError(f"daemon.reload: '{campo}' não se muda por aqui")
        conferido[campo] = conferir(campo, overrides[campo])
    return conferido


def _o_arranjo_pedido(params: dict[str, Any]) -> dict[str, str]:
    from hefesto_dualsense4unix.utils.session import ARRANJOS_DO_DESKTOP

    pedido = params.get("arranjo")
    return {"arranjo": pedido} if pedido in ARRANJOS_DO_DESKTOP else {}


__all__ = ["IpcHandlersMixin"]


def _amostras_do_leitor(leitor: Any) -> dict[str, int] | None:
    amostras = getattr(leitor, "amostras", None) if leitor is not None else None
    if not isinstance(amostras, dict):
        return None
    return {
        str(nome): valor
        for nome, valor in amostras.items()
        if isinstance(valor, int) and not isinstance(valor, bool)
    }


def _a_mira_dos_externos(donos: Any, externos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    try:
        donos._merge_mira(externos)
    except Exception as exc:
        logger.warning("controller_list_sem_a_mira_dos_externos", erro=str(exc))
    return externos
