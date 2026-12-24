from __future__ import annotations

import asyncio
import concurrent.futures
import sys
import threading
from collections.abc import Callable
from typing import Any, NamedTuple

from hefesto_dualsense4unix.cli.ipc_client import IpcClient, IpcError
from hefesto_dualsense4unix.daemon.protocolo_do_ipc import (
    CODE_INVALID_PARAMS,
    TETO_DO_GESTO_QUE_PEDE_O_P1_S,
)
from hefesto_dualsense4unix.integrations.central_do_radio import (
    PRAZO_DA_TRAVA_DO_GESTO_S,
)
from hefesto_dualsense4unix.integrations.eleicao_de_microfone import TETO_DA_ELEICAO_S
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

_EXECUTOR: concurrent.futures.ThreadPoolExecutor | None = None

_IPC_TRANSPORT_ERRORS: tuple[type[BaseException], ...] = (
    FileNotFoundError,
    ConnectionError,
    IpcError,
    OSError,
)

PROFILE_SWITCH_TIMEOUT_S: float = 3.0

_TETO_DO_ATO_DE_AUDIO = 6.0
_TETO_DE_LIGAR_O_MICROFONE = TETO_DA_ELEICAO_S + 1.0

PRAZO_DO_GESTO_S: float = 3.0

PRAZO_DE_QUEM_GRAVA_S: float = PRAZO_DO_GESTO_S

METODOS_QUE_GRAVAM_O_PERFIL: frozenset[str] = frozenset({
    "rumble.motores.set", "sensor.set", "mira.set",
    "perfil.analogicos.set", "perfil.ativacao.set",
})

TETOS: dict[str, float] = {
    **dict.fromkeys(METODOS_QUE_GRAVAM_O_PERFIL, PRAZO_DE_QUEM_GRAVA_S),
    "gamepad.emulation.set": TETO_DO_GESTO_QUE_PEDE_O_P1_S, "native.mode.set": 2.0,
    "mouse.emulation.set": 2.0, "keyboard.emulation.set": 2.0,
    "desktop.status.set": 2.0,
    "navegacao.interna.set": 2.0, "navegacao.foco": 0.5,
    "mouse.emulation.restore": 2.0, "daemon.emulation.suppress": 2.0,
    "desktop.arranjo.apply": 3.0, "desktop.arranjo.repor": 3.0,
    "profile.switch": PROFILE_SWITCH_TIMEOUT_S,
    "freestyle.set": PROFILE_SWITCH_TIMEOUT_S,
    "profile.reaplicar": PROFILE_SWITCH_TIMEOUT_S,
    "coop.set": 2.0, "coop.sync": 2.0, "identity.renumber": 2.0,
    "gamepad.mask.set": TETO_DO_GESTO_QUE_PEDE_O_P1_S,
    "identity.number.set": 2.0,
    **dict.fromkeys(("radio.busca.set", "radio.mover"),
                    2 * PRAZO_DA_TRAVA_DO_GESTO_S + 3.0),
    "daemon.reload": 15.0,
    "machine.declare": 1.0,
    "lightbar.reset": 2.0,
    "debug.player_leds": 3.0,
    "mic.canal.set": _TETO_DE_LIGAR_O_MICROFONE, "mic.volume.set": _TETO_DO_ATO_DE_AUDIO,
    "speaker.set": _TETO_DO_ATO_DE_AUDIO,
}

TETO_PADRAO_S: float = 0.25

PERGUNTAS: frozenset[str] = frozenset({
    "daemon.status", "daemon.state_full", "controller.list", "profile.list",
    "mods.agora", "mods.jogos",
})

ARRASTOS: frozenset[str] = frozenset({"mods.livre", "mods.opcao"})

METODO_QUE_ESPERA_A_EXTENSAO = "mods.acao"
FOLGA_DA_RESPOSTA_DA_EXTENSAO_S: float = 0.5

PISO_DA_LINHA_DE_COMANDO_S: float = 1.0

FRASE_DO_PRAZO_VENCIDO = (
    "sem resposta a tempo; confira com `hefesto-dualsense4unix status`"
)


def teto(metodo: str) -> float:
    if metodo == METODO_QUE_ESPERA_A_EXTENSAO:
        from hefesto_dualsense4unix.mods.porta import PRAZO_DA_RESPOSTA_S

        return PRAZO_DA_RESPOSTA_S + FOLGA_DA_RESPOSTA_DA_EXTENSAO_S
    if metodo in TETOS:
        return TETOS[metodo]
    if metodo in PERGUNTAS or metodo in ARRASTOS:
        return TETO_PADRAO_S
    return PRAZO_DO_GESTO_S


def teto_da_linha_de_comando(metodo: str) -> float:
    return max(teto(metodo), PISO_DA_LINHA_DE_COMANDO_S)


def no_laco_da_tela() -> bool:
    glib = sys.modules.get("gi.repository.GLib")
    if glib is None or threading.current_thread() is not threading.main_thread():
        return False
    return bool(glib.main_depth() > 0)


def _prazo(metodo: str, timeout: float | None) -> float:
    prazo = teto(metodo) if timeout is None else timeout
    if prazo > TETO_PADRAO_S and no_laco_da_tela():
        logger.warning("ipc_bridge_gesto_no_laco_da_tela", method=metodo, prazo=prazo)
        return TETO_PADRAO_S
    return prazo


PRAZO_VENCIDO = (TimeoutError, asyncio.TimeoutError)


def prazo_vencido(exc: BaseException) -> bool:
    return isinstance(exc, IpcError) and isinstance(exc.__cause__, PRAZO_VENCIDO)


def _get_executor() -> concurrent.futures.ThreadPoolExecutor:
    global _EXECUTOR
    if _EXECUTOR is None:
        _EXECUTOR = concurrent.futures.ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="hefesto-ipc",
        )
    return _EXECUTOR


def _run_call(
    method: str,
    params: dict[str, Any] | None = None,
    timeout: float | None = None,
) -> Any:
    prazo = _prazo(method, timeout)

    async def _do() -> Any:
        async with IpcClient.connect(timeout=prazo) as client:
            return await client.call(method, params or {}, timeout=prazo)

    try:
        resultado = asyncio.run(_do())
    except BaseException as exc:
        _O_DESFECHO_DO_FIO.estado = _estado_do_erro(exc)
        raise
    _O_DESFECHO_DO_FIO.estado = ATENDEU
    return resultado


def _safe_call(
    method: str,
    params: dict[str, Any] | None = None,
    timeout: float | None = None,
) -> tuple[bool, Any]:
    try:
        result = _run_call(method, params, timeout=_prazo(method, timeout))
    except _IPC_TRANSPORT_ERRORS as exc:
        logger.debug(
            "ipc_bridge falha esperada de transporte",
            method=method,
            erro_tipo=type(exc).__name__,
            erro=str(exc),
        )
        return False, None
    return True, result


ATENDEU = "atendeu"
PARADO = "parado"
RECUSOU = "recusou"
MUDO = "mudo"

_SERVICO_PARADO: tuple[type[BaseException], ...] = (FileNotFoundError, ConnectionRefusedError)

_CODIGO_DO_CLIENTE = -1


def servico_mudo(exc: IpcError) -> bool:
    return prazo_vencido(exc) or exc.code == _CODIGO_DO_CLIENTE


def _estado_do_erro(exc: BaseException) -> str:
    if isinstance(exc, IpcError):
        return MUDO if servico_mudo(exc) else RECUSOU
    if isinstance(exc, _SERVICO_PARADO):
        return PARADO
    if isinstance(exc, _IPC_TRANSPORT_ERRORS):
        return MUDO
    return RECUSOU


_O_DESFECHO_DO_FIO = threading.local()

FRASE_DO_SERVICO_PARADO = "o Hefesto não está rodando — ligue na aba Sistema"

FRASE_DO_SERVICO_QUE_DEMOROU = "o Hefesto demorou a responder; o pedido segue"


def desfecho_da_ultima_chamada() -> str:
    return str(getattr(_O_DESFECHO_DO_FIO, "estado", ATENDEU))


class ServicoDemorouError(RuntimeError):
    ...


def erro_sem_resposta(motivo: str | None = None, parado: str | None = None) -> RuntimeError:
    if motivo:
        return RuntimeError(motivo)
    if desfecho_da_ultima_chamada() == MUDO:
        return ServicoDemorouError(FRASE_DO_SERVICO_QUE_DEMOROU)
    return RuntimeError(parado or FRASE_DO_SERVICO_PARADO)


class Desfecho(NamedTuple):
    estado: str
    corpo: Any = None
    motivo: str | None = None


def pedir_ao_servico(
    method: str,
    params: dict[str, Any] | None = None,
    timeout: float | None = None,
) -> Desfecho:
    prazo = teto_da_linha_de_comando(method) if timeout is None else timeout
    try:
        corpo = _run_call(method, params, timeout=prazo)
    except _IPC_TRANSPORT_ERRORS as exc:
        motivo = exc.message if isinstance(exc, IpcError) else str(exc)
        return Desfecho(_estado_do_erro(exc), motivo=motivo)
    if isinstance(corpo, dict) and corpo.get("status") == "recusado":
        return Desfecho(RECUSOU, corpo, _recusa_no_corpo(corpo))
    return Desfecho(ATENDEU, corpo)


def call_async(
    method: str,
    params: dict[str, Any] | None,
    on_success: Callable[[Any], bool],
    on_failure: Callable[[Exception], bool] | None = None,
    timeout_s: float | None = None,
) -> None:
    from gi.repository import GLib

    def _worker() -> None:
        try:
            result = _run_call(method, params, timeout=_prazo(method, timeout_s))
        except Exception as exc:
            if on_failure is not None:
                GLib.idle_add(on_failure, exc)
            else:
                logger.warning(
                    "ipc_bridge.call_async falhou sem handler de erro",
                    method=method,
                    erro=str(exc),
                )
            return
        GLib.idle_add(on_success, result)

    _get_executor().submit(_worker)


def run_in_thread(
    fn: Callable[[], Any],
    on_success: Callable[[Any], bool],
    on_failure: Callable[[Exception], bool] | None = None,
) -> None:
    from gi.repository import GLib

    def _worker() -> None:
        try:
            result = fn()
        except Exception as exc:
            if on_failure is not None:
                GLib.idle_add(on_failure, exc)
            else:
                logger.warning(
                    "ipc_bridge.run_in_thread falhou sem handler de erro",
                    erro=str(exc),
                )
            return
        GLib.idle_add(on_success, result)

    _get_executor().submit(_worker)


def daemon_state_full() -> dict[str, Any] | None:
    ok, result = _safe_call("daemon.state_full")
    if ok and isinstance(result, dict):
        return result
    return None


def freestyle_set(ligado: bool | None = None) -> bool | None:
    params: dict[str, Any] = {}
    if ligado is not None:
        params["ligado"] = bool(ligado)
    ok, result = _safe_call("freestyle.set", params)
    if ok and isinstance(result, dict):
        estado = result.get("freestyle_ligado")
        return bool(estado) if isinstance(estado, bool) else None
    return None


def daemon_status_basic() -> dict[str, Any] | None:
    ok, result = _safe_call("daemon.status")
    if ok and isinstance(result, dict):
        return result
    return None


def profile_list() -> list[dict[str, Any]]:
    ok, result = _safe_call("profile.list")
    if ok and isinstance(result, dict):
        profiles = list(result.get("profiles", []))
        if profiles:
            return profiles

    try:
        from hefesto_dualsense4unix.profiles.loader import load_all_profiles
        from hefesto_dualsense4unix.profiles.manager import os_perfis_de_escolher
        return [
            {
                "name": p.name,
                "priority": p.priority,
                "match_type": p.match.type,
                "active": False,
            }
            for p in os_perfis_de_escolher(load_all_profiles())
        ]
    except (FileNotFoundError, PermissionError, OSError) as exc:
        logger.warning(
            "profile_load_fallback_failed",
            err=str(exc),
            err_type=type(exc).__name__,
            exc_info=True,
        )
        return []


def profile_switch(name: str) -> bool:
    ok, _ = _safe_call("profile.switch", {"name": name})
    return ok


def _corpo_do_daemon(
    method: str,
    params: dict[str, Any] | None = None,
    *,
    timeout: float | None = None,
) -> dict[str, Any] | None:
    if timeout is None:
        ok, result = _safe_call(method, params)
    else:
        ok, result = _safe_call(method, params, timeout=timeout)
    if ok and isinstance(result, dict):
        return result
    return None


def _call_checked_detalhado(
    method: str,
    params: dict[str, Any],
    timeout: float | None = None,
) -> tuple[bool, str | None, dict[str, Any] | None]:
    try:
        resultado = _run_call(method, params, timeout=_prazo(method, timeout))
    except IpcError as exc:
        if exc.code == CODE_INVALID_PARAMS:
            return False, exc.message, None
        logger.debug(
            "ipc_bridge falha esperada de transporte",
            method=method,
            erro_tipo=type(exc).__name__,
            erro=str(exc),
        )
        return False, None, None
    except _IPC_TRANSPORT_ERRORS as exc:
        logger.debug(
            "ipc_bridge falha esperada de transporte",
            method=method,
            erro_tipo=type(exc).__name__,
            erro=str(exc),
        )
        return False, None, None
    corpo = resultado if isinstance(resultado, dict) else None
    return True, None, corpo


def _call_checked(
    method: str,
    params: dict[str, Any],
    timeout: float | None = None,
) -> tuple[bool, str | None]:
    ok, motivo, _corpo = _call_checked_detalhado(method, params, timeout=timeout)
    return ok, motivo


def _payload_trigger_set(
    side: str, mode: str, params: list[int], uniq: str | None, todos: bool = False
) -> dict[str, Any]:
    payload: dict[str, Any] = {"side": side, "mode": mode, "params": params}
    if uniq:
        payload["uniq"] = uniq
    if todos:
        payload["todos"] = True
    return payload


def trigger_set_detalhado(
    side: str,
    mode: str,
    params: list[int],
    uniq: str | None = None,
    *,
    todos: bool = False,
) -> tuple[bool, str | None, dict[str, Any] | None]:
    ok, motivo, corpo = _call_checked_detalhado(
        "trigger.set", _payload_trigger_set(side, mode, params, uniq, todos)
    )
    return ok, motivo or _recusa_no_corpo(corpo), corpo


def trigger_set_checked(
    side: str, mode: str, params: list[int], uniq: str | None = None
) -> tuple[bool, str | None]:
    return _call_checked("trigger.set", _payload_trigger_set(side, mode, params, uniq))


def trigger_set(side: str, mode: str, params: list[int]) -> bool:
    ok, _motivo = trigger_set_checked(side, mode, params)
    return ok


def _payload_trigger_reset(
    side: str | None, uniq: str | None, todos: bool = False
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if side:
        payload["side"] = side
    if uniq:
        payload["uniq"] = uniq
    if todos:
        payload["todos"] = True
    return payload


def trigger_reset_detalhado(
    side: str | None = None, uniq: str | None = None, *, todos: bool = False
) -> tuple[bool, str | None, dict[str, Any] | None]:
    ok, motivo, corpo = _call_checked_detalhado(
        "trigger.reset", _payload_trigger_reset(side, uniq, todos)
    )
    return ok, motivo or _recusa_no_corpo(corpo), corpo


def led_set(
    rgb: tuple[int, int, int],
    brightness: float | None = None,
    uniq: str | None = None,
) -> bool:
    ok, _ = _safe_call("led.set", _payload_led_set(rgb, brightness, uniq))
    return ok


def _payload_led_set(
    rgb: tuple[int, int, int], brightness: float | None, uniq: str | None
) -> dict[str, Any]:
    payload: dict[str, Any] = {"rgb": list(rgb)}
    if brightness is not None:
        payload["brightness"] = float(brightness)
    if uniq:
        payload["uniq"] = uniq
    return payload


def led_set_detalhado(
    rgb: tuple[int, int, int],
    brightness: float | None = None,
    uniq: str | None = None,
) -> dict[str, Any] | None:
    return _corpo_do_daemon("led.set", _payload_led_set(rgb, brightness, uniq))


def _recusa_no_corpo(resultado: Any) -> str | None:
    if not isinstance(resultado, dict):
        return None
    motivo = resultado.get("motivo")
    return motivo if isinstance(motivo, str) and motivo else None


def _com_o_controle(params: dict[str, Any], uniq: str | None) -> dict[str, Any]:
    if uniq:
        params["uniq"] = uniq
    return params


def rumble_set_checked(
    weak: int, strong: int, uniq: str | None = None
) -> tuple[bool, str | None]:
    ok, resultado = _safe_call(
        "rumble.set", _com_o_controle({"weak": weak, "strong": strong}, uniq)
    )
    if not ok:
        return False, None
    recusou = isinstance(resultado, dict) and resultado.get("status") == "recusado"
    return (not recusou), _recusa_no_corpo(resultado)


def rumble_set(weak: int, strong: int) -> bool:
    ok, _motivo = rumble_set_checked(weak, strong)
    return ok


def rumble_stop_checked(uniq: str | None = None) -> tuple[bool, str | None]:
    ok, resultado = _safe_call("rumble.stop", _com_o_controle({}, uniq))
    if not ok:
        return False, None
    return True, _recusa_no_corpo(resultado)


def rumble_stop(uniq: str | None = None) -> bool:
    ok, _motivo = rumble_stop_checked(uniq)
    return ok


def rumble_passthrough(enabled: bool = True, uniq: str | None = None) -> bool:
    ok, _ = _safe_call(
        "rumble.passthrough", _com_o_controle({"enabled": bool(enabled)}, uniq)
    )
    return ok


def rumble_motores_set(
    *,
    forte_pct: int | None = None,
    fraco_pct: int | None = None,
    uniq: str | None = None,
    haptica_pct: int | None = None,
    efeito_haptico: str | None = None,
    efeito_imersao: str | None = None,
    vibra_com: str | None = None,
) -> tuple[bool, dict[str, Any] | None]:
    params: dict[str, Any] = {}
    if forte_pct is not None:
        params["forte_pct"] = int(forte_pct)
    if fraco_pct is not None:
        params["fraco_pct"] = int(fraco_pct)
    if haptica_pct is not None:
        params["haptica_pct"] = int(haptica_pct)
    if efeito_haptico is not None:
        params["efeito_haptico"] = str(efeito_haptico)
    if efeito_imersao is not None:
        params["efeito_imersao"] = str(efeito_imersao)
    if vibra_com is not None:
        params["vibra_com"] = str(vibra_com)
    if uniq:
        params["uniq"] = uniq
    corpo = _corpo_do_daemon("rumble.motores.set", params)
    return corpo is not None, corpo


def rumble_policy_set_checked(
    policy: str, *, timeout: float | None = None
) -> tuple[bool, str | None]:
    return _call_checked("rumble.policy_set", {"policy": policy}, timeout=timeout)


def rumble_policy_custom(mult: float) -> bool:
    ok, _ = _safe_call("rumble.policy_custom", {"mult": float(mult)})
    return ok


_MOTIVOS_NUMERO: dict[str, str] = {
    "sessao_de_jogo_aberta": (
        "Feche o jogo antes de trocar o número — trocar agora repintaria "
        "o controle no meio da partida"
    ),
    "controle_ausente": (
        "Este controle não está ligado agora — só quem está ligado tem número"
    ),
    "numero_fora_da_mesa": (
        "Esse número é maior do que a quantidade de controles ligados"
    ),
    "lock_timeout": "O Hefesto está ocupado — tente de novo em um instante",
}


def identity_number_set(uniq: str, number: int) -> tuple[bool, str | None]:
    ok, result = _safe_call(
        "identity.number.set", {"uniq": uniq, "number": int(number)}
    )
    if not ok or not isinstance(result, dict):
        return False, None
    if result.get("ok"):
        return True, None
    reason = result.get("reason")
    motivo = _MOTIVOS_NUMERO.get(reason) if isinstance(reason, str) else None
    return False, motivo or "Não consegui trocar o número — tente de novo"


_MOTIVOS_MAQUINA: dict[str, str] = {
    "versao_desconhecida": (
        "O arquivo com o que você declarou sobre as entradas foi escrito por uma "
        "versão mais nova do Hefesto — não vou sobrescrever o que está lá"
    ),
    "falha_ao_gravar": (
        "Não consegui gravar o que você declarou — confira o espaço em disco"
    ),
    "declaracao_invalida": (
        "O Hefesto não entendeu o que você declarou. Isto é defeito nosso, e "
        "nada foi gravado"
    ),
}


_SECAO_DO_CAMPO: dict[str, str] = {
    "mesa": "secao_mesa",
    "controles": "secao_controles",
    "orcamento": "secao_orcamento",
}

_ROTULOS_SEM_SECAO: dict[str, str] = {
    "mapa": "O desenho das entradas",
    "lancadores": "Onde estão os seus lançadores",
    "adaptadores": "O nome de cada adaptador Bluetooth",
    "aparelhos": "O tipo de cada aparelho Bluetooth",
    "gestos": "O que cada gesto do controle faz",
    "computador": "O padrão do computador",
}


def _rotulos_dos_campos() -> dict[str, str]:
    from hefesto_dualsense4unix.app.actions.config import secoes

    por_modulo = {
        secao.__name__.rsplit(".", 1)[-1]: secao.TITULO
        for secao in secoes.SECOES_DA_ABA
    }
    rotulos = {
        campo: por_modulo[modulo]
        for campo, modulo in _SECAO_DO_CAMPO.items()
        if modulo in por_modulo
    }
    rotulos.update(_ROTULOS_SEM_SECAO)
    return rotulos


def _rotulos_dos_descartados(result: dict[str, Any]) -> tuple[str, ...]:
    descartados = result.get("descartados")
    if not isinstance(descartados, list):
        return ()
    rotulos = _rotulos_dos_campos()
    return tuple(
        rotulos.get(campo, campo)
        for campo in descartados
        if isinstance(campo, str) and campo
    )


def machine_declare(maquina: dict[str, Any]) -> tuple[bool, str | None]:
    ok, motivo, _descartados = machine_declare_detalhado(maquina)
    return ok, motivo


def machine_declare_detalhado(
    maquina: dict[str, Any],
) -> tuple[bool, str | None, tuple[str, ...]]:
    ok, result = _safe_call("machine.declare", {"maquina": maquina})
    if not ok or not isinstance(result, dict):
        return False, None, ()
    if result.get("ok"):
        return True, None, _rotulos_dos_descartados(result)
    reason = result.get("reason")
    motivo = _MOTIVOS_MAQUINA.get(reason) if isinstance(reason, str) else None
    return False, motivo or "Não consegui gravar o que você declarou", ()


def player_leds_set(
    bits: tuple[bool, bool, bool, bool, bool], uniq: str | None = None
) -> bool:
    ok, _ = _safe_call("led.player_set", _payload_player_leds(bits, uniq))
    return ok


def _payload_player_leds(
    bits: tuple[bool, bool, bool, bool, bool], uniq: str | None
) -> dict[str, Any]:
    payload: dict[str, Any] = {"bits": list(bits)}
    if uniq:
        payload["uniq"] = uniq
    return payload


def player_leds_set_detalhado(
    bits: tuple[bool, bool, bool, bool, bool], uniq: str | None = None
) -> dict[str, Any] | None:
    return _corpo_do_daemon("led.player_set", _payload_player_leds(bits, uniq))


def player_led_brightness_set_detalhado(
    brilho: str, uniq: str | None = None
) -> dict[str, Any] | None:
    payload: dict[str, Any] = {"brilho": brilho}
    if uniq:
        payload["uniq"] = uniq
    return _corpo_do_daemon("led.player_brightness_set", payload)


def destinos_da_aplicacao(resposta: Any) -> tuple[list[str], list[str]]:
    if not isinstance(resposta, dict):
        return [], []
    aplicado = resposta.get("aplicado_em")
    guardado = resposta.get("guardado_em")
    return (
        [m for m in aplicado if isinstance(m, str)] if isinstance(aplicado, list) else [],
        [m for m in guardado if isinstance(m, str)] if isinstance(guardado, list) else [],
    )


def alvo_honrado(resposta: Any) -> bool | None:
    if not isinstance(resposta, dict):
        return None
    valor = resposta.get("por_uniq")
    return valor if isinstance(valor, bool) else None


def mic_set(muted: bool | None, uniq: str | None = None) -> bool:
    corpo = mic_set_detalhado(muted, uniq)
    return corpo is not None and corpo.get("status") == "ok"


def mic_set_detalhado(
    muted: bool | None, uniq: str | None = None
) -> dict[str, Any] | None:
    if muted is None:
        payload: dict[str, Any] = {"muted": None}
        if uniq:
            payload["uniq"] = uniq
        return _corpo_do_daemon("mic.set", payload)
    corpo = mic_canal_set_detalhado(not muted, uniq)
    if corpo is None:
        return None
    corpo = dict(corpo)
    corpo["mic_mudo_desejado"] = muted
    corpo["status"] = "ok" if corpo.get("firmware_pedido") else corpo.get("status")
    return corpo


def mic_canal_set(ligado: bool, uniq: str | None = None) -> bool:
    corpo = mic_canal_set_detalhado(ligado, uniq)
    return corpo is not None and corpo.get("status") == "ok"


def mic_canal_set_detalhado(
    ligado: bool, uniq: str | None = None
) -> dict[str, Any] | None:
    payload: dict[str, Any] = {"ligado": bool(ligado)}
    if uniq:
        payload["uniq"] = uniq
    return _corpo_do_daemon("mic.canal.set", payload,
                             timeout=_TETO_DE_LIGAR_O_MICROFONE)


def sensor_set_detalhado(
    *,
    giroscopio: bool | None = None,
    acelerometro: bool | None = None,
    touchpad: str | None = None,
    uniq: str | None = None,
) -> dict[str, Any] | None:
    payload: dict[str, Any] = {}
    if giroscopio is not None:
        payload["giroscopio"] = bool(giroscopio)
    if acelerometro is not None:
        payload["acelerometro"] = bool(acelerometro)
    if touchpad is not None:
        payload["touchpad"] = touchpad
    if not payload:
        return None
    if uniq:
        payload["uniq"] = uniq
    return _corpo_do_daemon("sensor.set", payload)


def frase_do_interruptor_de_sensor(corpo: Any) -> str | None:
    if not isinstance(corpo, dict):
        return "o daemon não respondeu ao interruptor do sensor"
    status = corpo.get("status")
    if status != "ok":
        motivo = corpo.get("motivo")
        return str(motivo) if motivo else f"o daemon recusou: {status}"
    ressalva = corpo.get("ressalva")
    return str(ressalva) if ressalva else None


def frase_do_ato_do_microfone(corpo: Any) -> str | None:
    if not isinstance(corpo, dict):
        return None
    if corpo.get("status") == "ok":
        return None
    motivo = corpo.get("motivo")
    return motivo if isinstance(motivo, str) and motivo else None


def mic_volume_set(volume: int, uniq: str | None = None) -> bool:
    corpo = mic_volume_set_detalhado(volume, uniq)
    return corpo is not None and corpo.get("status") == "ok"


def mic_volume_set_detalhado(
    volume: int, uniq: str | None = None
) -> dict[str, Any] | None:
    volume = max(0, min(100, int(volume)))
    payload: dict[str, Any] = {"volume": volume}
    if uniq:
        payload["uniq"] = uniq
    return _corpo_do_daemon("mic.volume.set", payload,
                             timeout=_TETO_DO_ATO_DE_AUDIO)


def speaker_set(
    volume: int | None = None,
    muted: bool | None = None,
    uniq: str | None = None,
    release: bool = False,
    rota: int | None = None,
    fonte: str | None = None,
) -> bool:
    corpo = speaker_set_detalhado(volume, muted, uniq, release, rota, fonte)
    return corpo is not None and corpo.get("status") == "ok"


def speaker_set_detalhado(
    volume: int | None = None,
    muted: bool | None = None,
    uniq: str | None = None,
    release: bool = False,
    rota: int | None = None,
    fonte: str | None = None,
) -> dict[str, Any] | None:
    if release and (volume is not None or muted is not None):
        raise ValueError(
            "speaker_set: 'release' não combina com volume/muted — devolver a "
            "posse e mandar um valor na mesma chamada não tem significado "
            "honesto; faça duas chamadas"
        )
    payload: dict[str, Any] = {}
    if release:
        payload["release"] = True
    if volume is not None:
        payload["volume"] = int(volume)
    if muted is not None:
        payload["muted"] = bool(muted)
    if uniq:
        payload["uniq"] = uniq
    if rota is not None:
        payload["rota"] = int(rota)
    if fonte is not None:
        payload["fonte"] = str(fonte)
    return _corpo_do_daemon("speaker.set", payload,
                             timeout=_TETO_DO_ATO_DE_AUDIO)


def mira_set_detalhado(
    *,
    ligada: bool | None = None,
    sensibilidade_h: int | None = None,
    sensibilidade_v: int | None = None,
    piso: float | None = None,
    velocidade_do_jogo: float | None = None,
    zona_morta_graus_s: float | None = None,
    uniq: str | None = None,
    gatilho: str | None = None,
    inverter_horizontal: bool | None = None,
    inverter_vertical: bool | None = None,
    toque: str | None = None,
    mesmo_parado: bool | None = None,
    lado: str | None = None,
) -> dict[str, Any] | None:
    payload: dict[str, Any] = {}
    if ligada is not None:
        payload["ligada"] = bool(ligada)
    if sensibilidade_h is not None:
        payload["sensibilidade_h"] = int(sensibilidade_h)
    if sensibilidade_v is not None:
        payload["sensibilidade_v"] = int(sensibilidade_v)
    if piso is not None:
        payload["piso"] = float(piso)
    if velocidade_do_jogo is not None:
        payload["velocidade_do_jogo"] = float(velocidade_do_jogo)
    if zona_morta_graus_s is not None:
        payload["zona_morta_graus_s"] = float(zona_morta_graus_s)
    if gatilho is not None:
        payload["gatilho"] = gatilho or None
    if inverter_horizontal is not None:
        payload["inverter_horizontal"] = bool(inverter_horizontal)
    if inverter_vertical is not None:
        payload["inverter_vertical"] = bool(inverter_vertical)
    if toque is not None:
        payload["toque"] = str(toque)
    if mesmo_parado is not None:
        payload["mesmo_parado"] = bool(mesmo_parado)
    if lado is not None:
        payload["lado"] = str(lado)
    if not payload:
        return None
    if uniq:
        payload["uniq"] = uniq
    return _corpo_do_daemon("mira.set", payload)


def haptica_testar(uniq: str, ligado: bool) -> tuple[bool, dict[str, Any] | None]:
    corpo = _corpo_do_daemon("haptica.testar", {"uniq": uniq, "ligado": bool(ligado)})
    return corpo is not None, corpo


def rumble_padrao_provar(uniq: str) -> tuple[bool, dict[str, Any] | None]:
    corpo = _corpo_do_daemon("rumble.padrao.provar", {"uniq": uniq})
    return corpo is not None, corpo


__all__ = [
    "PROFILE_SWITCH_TIMEOUT_S",
    "ServicoDemorouError",
    "alvo_honrado",
    "call_async",
    "daemon_state_full",
    "daemon_status_basic",
    "desfecho_da_ultima_chamada",
    "destinos_da_aplicacao",
    "erro_sem_resposta",
    "frase_do_ato_do_microfone",
    "frase_do_interruptor_de_sensor",
    "freestyle_set",
    "haptica_testar",
    "identity_number_set",
    "led_set",
    "led_set_detalhado",
    "machine_declare",
    "machine_declare_detalhado",
    "mic_canal_set",
    "mic_canal_set_detalhado",
    "mic_set",
    "mic_set_detalhado",
    "mic_volume_set_detalhado",
    "mira_set_detalhado",
    "player_leds_set",
    "player_leds_set_detalhado",
    "profile_list",
    "profile_switch",
    "rumble_motores_set",
    "rumble_padrao_provar",
    "rumble_passthrough",
    "rumble_policy_custom",
    "rumble_policy_set_checked",
    "rumble_set",
    "rumble_stop",
    "run_in_thread",
    "sensor_set_detalhado",
    "speaker_set",
    "speaker_set_detalhado",
    "trigger_reset_detalhado",
    "trigger_set",
    "trigger_set_checked",
    "trigger_set_detalhado",
]

