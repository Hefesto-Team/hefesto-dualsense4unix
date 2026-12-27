from __future__ import annotations

from typing import NamedTuple, TypeVar

from hefesto_dualsense4unix.integrations.bluez_dbus import observar_o_gesto_da_vaga
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

BATTERY_DEBOUNCE_SEC = 5.0
BATTERY_MIN_INTERVAL_SEC = 0.1
BATTERY_DELTA_THRESHOLD_PCT = 1


class BatteryDebouncer:
    def __init__(self) -> None:
        self.last_emitted_value: int | None = None
        self.last_emit_at: float = 0.0

    def should_emit(self, value: int, now: float) -> bool:
        if self.last_emitted_value is None:
            return True
        interval = now - self.last_emit_at
        if interval < BATTERY_MIN_INTERVAL_SEC:
            return False
        delta = abs(value - self.last_emitted_value)
        return delta >= BATTERY_DELTA_THRESHOLD_PCT or interval >= BATTERY_DEBOUNCE_SEC

    def mark_emitted(self, value: int, now: float) -> None:
        self.last_emitted_value = value
        self.last_emit_at = now


def evdev_buttons_once(daemon: object) -> frozenset[str]:
    evdev = getattr(getattr(daemon, "controller", None), "_evdev", None)
    if evdev is None or not evdev.is_available():
        return frozenset()
    try:
        return frozenset(evdev.snapshot().buttons_pressed)
    except Exception as exc:
        logger.debug("evdev_snapshot_falhou", err=str(exc))
        return frozenset()


def abrir_a_volta_dos_gestos(daemon: object) -> None:
    gerente = getattr(daemon, "_hotkey_manager", None)
    volta = getattr(gerente, "volta", None)
    if gerente is not None and isinstance(volta, int):
        gerente.volta = volta + 1


def observar_os_atalhos(
    daemon: object,
    buttons_pressed: frozenset[str],
    *,
    now: float,
    gatilhos_do_posto: tuple[int, int] | None = None,
) -> str | None:
    gerente = getattr(daemon, "_hotkey_manager", None)
    if gerente is None:
        return None
    maos = botoes_de_cada_controle(daemon, buttons_pressed)
    lidos = getattr(maos, "lidos", None)
    observar_o_gesto_da_vaga(maos, lidos)
    gatilhos = _gatilhos_dos_gestos(daemon, gerente, maos, gatilhos_do_posto)
    resultado: str | None = None
    for quem, botoes in maos.items():
        lido = lidos is None or quem in lidos
        extras: dict[str, object] = {}
        if (pressao := gatilhos.get(quem)) is not None:
            extras["gatilhos"] = pressao
        if segurados := da_abertura_de(daemon, quem):
            extras["da_abertura"] = segurados
        if (leitor := leitor_de(daemon, quem)) is not None:
            extras["leitor"] = leitor
        disparou: str | None = gerente.observe(botoes, now=now, de=quem, lido=lido, **extras)
        if resultado is None:
            resultado = disparou
    soltar = getattr(gerente, "soltar_quem_saiu", None)
    if callable(soltar):
        soltar(maos)
    return resultado


def _gatilhos_dos_gestos(
    daemon: object,
    gerente: object,
    maos: dict[str | None, frozenset[str]],
    do_posto: tuple[int, int] | None,
) -> dict[str | None, tuple[int, int]]:
    valem = getattr(gerente, "gestos_valem_agora", None)
    if not callable(valem) or not valem():
        return {}
    saida: dict[str | None, tuple[int, int]] = {}
    dono = _mac_ou_none(getattr(getattr(daemon, "controller", None), "primary_uniq", None))
    if do_posto is not None:
        saida[dono] = do_posto
    for uniq, (_botoes, l2, r2) in gatilhos_de_cada_controle(daemon).items():
        saida[uniq] = (l2, r2)
    return saida


class MaosDosControles(dict[str | None, frozenset[str]]):
    lidos: frozenset[str | None] = frozenset()


def botoes_de_cada_controle(
    daemon: object, botoes_do_posto: frozenset[str]
) -> MaosDosControles:
    controller = getattr(daemon, "controller", None)
    dono = _mac_ou_none(getattr(controller, "primary_uniq", None))
    maos = MaosDosControles({dono: botoes_do_posto})
    lidos: set[str | None] = {dono} if _o_posto_foi_lido(daemon) else set()
    vivos = _botoes_do_coop(daemon)
    outros = [u for u in dict.fromkeys([*_na_mesa(controller), *vivos]) if u != dono]
    if outros:
        sem_leitor = [u for u in outros if u not in vivos]
        sentados = _sentados_no_coop(daemon) if sem_leitor else frozenset()
        passivos = [u for u in sem_leitor if u not in sentados]
        entradas = _entradas_do_hub(daemon) if passivos else None
        for uniq in outros:
            if uniq in vivos:
                maos[uniq] = vivos[uniq]
                if _o_coop_foi_lido(daemon, uniq):
                    lidos.add(uniq)
            elif uniq in sentados or entradas is None:
                maos[uniq] = frozenset()
            else:
                leitura = _leitura_passiva(entradas, uniq)
                maos[uniq] = frozenset() if leitura is None else leitura
                if leitura is not None and _o_passivo_foi_lido(entradas, uniq):
                    lidos.add(uniq)
    maos.lidos = frozenset(lidos)
    return _maos_com_os_acionadores(daemon, maos)


class EntradasDoControle(NamedTuple):
    botoes: frozenset[str]
    lx: int
    ly: int
    rx: int
    ry: int
    l2: int
    r2: int


PARADO = EntradasDoControle(frozenset(), 128, 128, 128, 128, 0, 0)


def entradas_de_cada_controle(daemon: object) -> dict[str, EntradasDoControle]:
    controller = getattr(daemon, "controller", None)
    dono = _mac_ou_none(getattr(controller, "primary_uniq", None))
    vivos = _snapshots_do_coop(daemon)
    outros = [u for u in dict.fromkeys([*_na_mesa(controller), *vivos]) if u != dono]
    if not outros:
        return {}
    sem_leitor = [u for u in outros if u not in vivos]
    sentados = _sentados_no_coop(daemon) if sem_leitor else frozenset()
    passivos = [u for u in sem_leitor if u not in sentados]
    entradas = _entradas_do_hub(daemon) if passivos else None
    maos: dict[str, EntradasDoControle] = {}
    for uniq in outros:
        if uniq in vivos:
            snap = vivos[uniq]
            maos[uniq] = _entradas_de(
                getattr(snap, "buttons_pressed", ()),
                {campo: getattr(snap, campo, None) for campo in _CAMPOS_DAS_ENTRADAS},
            )
        elif uniq in sentados or entradas is None:
            maos[uniq] = PARADO
        else:
            maos[uniq] = _entradas_passivas(entradas, uniq)
    return _entradas_com_os_acionadores(daemon, maos)


def gatilhos_de_cada_controle(
    daemon: object,
) -> dict[str, tuple[frozenset[str], int, int]]:
    return {u: (e.botoes, e.l2, e.r2) for u, e in entradas_de_cada_controle(daemon).items()}


_CAMPOS_DAS_ENTRADAS = ("lx", "ly", "rx", "ry", "l2_raw", "r2_raw")


def _como_inteiro(valor: object, padrao: int = 0) -> int:
    if not isinstance(valor, int) or isinstance(valor, bool):
        return padrao
    return min(255, max(0, valor))


def _entradas_de(botoes: object, campos: dict[str, object]) -> EntradasDoControle:
    conjunto = (
        frozenset(str(b) for b in botoes)
        if isinstance(botoes, (list, tuple, set, frozenset)) else frozenset()
    )
    return EntradasDoControle(conjunto, *(
        _como_inteiro(campos.get(campo), padrao)
        for campo, padrao in zip(_CAMPOS_DAS_ENTRADAS, PARADO[1:], strict=True)
    ))


def _entradas_passivas(entradas: object, uniq: str) -> EntradasDoControle:
    if not callable(entradas):
        return PARADO
    try:
        leitura = entradas(uniq)
    except Exception as exc:
        logger.debug("leitura_passiva_das_entradas_falhou", identity=uniq, err=str(exc))
        return PARADO
    if not isinstance(leitura, dict):
        return PARADO
    return _entradas_de(leitura.get("buttons"), leitura)


def quem_segura_os_atalhos(daemon: object) -> str | None:
    from hefesto_dualsense4unix.integrations.hotkey_daemon import quem_faz_o_gesto

    feito_por = quem_faz_o_gesto()
    if feito_por is not None:
        return feito_por
    if _o_posto_esta_vago(daemon):
        return _o_proximo_da_fila(daemon)
    return _mac_ou_none(getattr(getattr(daemon, "controller", None), "primary_uniq", None))


def _mac_ou_none(valor: object) -> str | None:
    return valor if isinstance(valor, str) and valor else None


def _o_posto_esta_vago(daemon: object) -> bool:
    controller = getattr(daemon, "controller", None)
    return isinstance(getattr(controller, "_posto_vago_de", None), str)


def _na_mesa(controller: object) -> list[str]:
    alvos = getattr(controller, "alvos_conectados", None)
    if not callable(alvos):
        return []
    try:
        conectados = alvos()
    except Exception as exc:
        logger.debug("atalhos_sem_a_mesa", err=str(exc))
        return []
    if not isinstance(conectados, dict):
        return []
    return [u for u in conectados.values() if isinstance(u, str) and u]


def _snapshots_do_coop(daemon: object) -> dict[str, object]:
    coop = getattr(daemon, "_coop_manager", None)
    vivos_de = getattr(coop, "live_snapshots", None)
    if not callable(vivos_de):
        return {}
    try:
        vivos = vivos_de()
        if not isinstance(vivos, dict):
            return {}
        return {mac: snap for mac, snap in vivos.items() if isinstance(mac, str) and mac}
    except Exception as exc:
        logger.debug("atalhos_sem_o_coop", err=str(exc))
        return {}


def _botoes_do_coop(daemon: object) -> dict[str, frozenset[str]]:
    return {
        mac: frozenset(getattr(snap, "buttons_pressed", ()) or ())
        for mac, snap in _snapshots_do_coop(daemon).items()
    }


def _sentados_no_coop(daemon: object) -> frozenset[str]:
    coop = getattr(daemon, "_coop_manager", None)
    numeros_de = getattr(coop, "numeros_de_jogador", None)
    if not callable(numeros_de):
        return frozenset()
    try:
        numeros = numeros_de()
    except Exception as exc:
        logger.debug("atalhos_sem_os_numeros", err=str(exc))
        return frozenset()
    if not isinstance(numeros, dict):
        return frozenset()
    return frozenset(m for m in numeros if isinstance(m, str))


def _entradas_do_hub(daemon: object) -> object | None:
    garantir = getattr(daemon, "_garantir_sensor_hub", None)
    if not callable(garantir):
        return None
    try:
        entradas = getattr(garantir(), "entradas", None)
    except Exception as exc:
        logger.debug("atalhos_sem_o_hub", err=str(exc))
        return None
    return entradas if callable(entradas) else None


def botoes_da_abertura(daemon: object) -> frozenset[str]:
    return _da_abertura(
        getattr(getattr(daemon, "controller", None), "_evdev", None),
        getattr(daemon, "_touchpad_reader", None),
        *(getattr(j, "reader", None) for j in _jogadores_do_coop(daemon).values()),
        *_leitores_passivos(daemon).values(),
    )


def leitor_de(daemon: object, uniq: str | None) -> object | None:
    controller = getattr(daemon, "controller", None)
    if uniq == _mac_ou_none(getattr(controller, "primary_uniq", None)):
        return getattr(controller, "_evdev", None)
    jogador = _jogadores_do_coop(daemon).get(uniq)
    if jogador is not None:
        return getattr(jogador, "reader", None)
    return _leitores_passivos(daemon).get(uniq)


def da_abertura_de(daemon: object, uniq: str | None) -> frozenset[str]:
    return _da_abertura(leitor_de(daemon, uniq))


def _jogadores_do_coop(daemon: object) -> dict[object, object]:
    return _mapa(getattr(getattr(daemon, "_coop_manager", None), "_players", None))


def _leitores_passivos(daemon: object) -> dict[object, object]:
    return _mapa(getattr(getattr(_entradas_do_hub(daemon), "__self__", None), "_gamepad", None))


def _da_abertura(*leitores: object) -> frozenset[str]:
    from hefesto_dualsense4unix.core.ativacao_de_botao import NOME_DO_GATILHO

    nomes: set[str] = set()
    for leitor in leitores:
        perguntar = getattr(leitor, "da_abertura", None)
        achados = perguntar() if callable(perguntar) else None
        if isinstance(achados, frozenset):
            nomes |= achados
    return frozenset(nomes | {NOME_DO_GATILHO.get(n, n) for n in nomes})


def _mapa(valor: object) -> dict[object, object]:
    return dict(valor) if isinstance(valor, dict) else {}


def _o_posto_foi_lido(daemon: object) -> bool:
    if _o_posto_esta_vago(daemon):
        return False
    return _leitor_de_pe(getattr(getattr(daemon, "controller", None), "_evdev", None))


def _leitor_de_pe(leitor: object) -> bool:
    disponivel = getattr(leitor, "is_available", None)
    if not callable(disponivel):
        return False
    try:
        return bool(disponivel())
    except Exception:
        return False


def _o_coop_foi_lido(daemon: object, uniq: str) -> bool:
    jogadores = getattr(getattr(daemon, "_coop_manager", None), "_players", None)
    jogador = jogadores.get(uniq) if isinstance(jogadores, dict) else None
    return _leitor_de_pe(getattr(jogador, "reader", None))


def _o_passivo_foi_lido(entradas: object, uniq: str) -> bool:
    leitores = getattr(getattr(entradas, "__self__", None), "_gamepad", None)
    return isinstance(leitores, dict) and _leitor_de_pe(leitores.get(uniq))


def _leitura_passiva(entradas: object, uniq: str) -> frozenset[str] | None:
    if not callable(entradas):
        return None
    try:
        leitura = entradas(uniq)
    except Exception as exc:
        logger.debug("atalhos_leitura_passiva_falhou", identity=uniq, err=str(exc))
        return None
    if not isinstance(leitura, dict):
        return None
    botoes = leitura.get("buttons")
    if not isinstance(botoes, (list, tuple, set, frozenset)):
        return None
    return frozenset(str(b) for b in botoes)


def _o_proximo_da_fila(daemon: object) -> str | None:
    if not _o_posto_esta_vago(daemon):
        return None
    coop = getattr(daemon, "_coop_manager", None)
    if coop is None:
        return None
    try:
        dono = getattr(getattr(daemon, "controller", None), "primary_uniq", None)
        esperam = getattr(coop, "quem_espera_no_lugar", None)
        fora = esperam() if callable(esperam) else frozenset()
        sentados = {
            mac: numero
            for mac, numero in coop.numeros_de_jogador().items()
            if mac != dono and mac not in fora
        }
        if not sentados:
            return None
        return _mac_ou_none(min(sentados, key=sentados.__getitem__))
    except Exception as exc:
        logger.debug("atalhos_na_vaga_sem_fila", err=str(exc))
        return None


_Estado = TypeVar("_Estado")


def com_os_acionadores_nas_maos(
    daemon: object, botoes: frozenset[str], state: _Estado
) -> tuple[frozenset[str], _Estado]:
    import contextlib
    from dataclasses import replace
    from typing import Any, cast

    from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
        acionadores_nas_maos,
        primary_identity,
    )

    extra = acionadores_nas_maos(daemon, primary_identity(cast(Any, daemon)))
    if not extra:
        return botoes, state
    antes = (getattr(state, "l2_raw", 0), getattr(state, "r2_raw", 0))
    gatilhos = _gatilhos_com(extra, *antes)
    if gatilhos != antes:
        with contextlib.suppress(TypeError):
            state = cast(_Estado, replace(cast(Any, state), l2_raw=gatilhos[0], r2_raw=gatilhos[1]))
    return frozenset(botoes) | extra, state


def _gatilhos_com(extra: frozenset[str], l2: int, r2: int) -> tuple[int, int]:
    from hefesto_dualsense4unix.core.remapeamento_de_botao import FORCA_CHEIA, GATILHOS

    return (FORCA_CHEIA if GATILHOS["l2"] in extra else l2,
            FORCA_CHEIA if GATILHOS["r2"] in extra else r2)


def _maos_com_os_acionadores(daemon: object, maos: MaosDosControles) -> MaosDosControles:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import acionadores_nas_maos

    for uniq, botoes in list(maos.items()):
        extra = acionadores_nas_maos(daemon, uniq) if uniq else frozenset()
        if extra:
            maos[uniq] = botoes | extra
    return maos


def _entradas_com_os_acionadores(
    daemon: object, maos: dict[str, EntradasDoControle]
) -> dict[str, EntradasDoControle]:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import acionadores_nas_maos

    for uniq, entrada in list(maos.items()):
        extra = acionadores_nas_maos(daemon, uniq)
        if extra:
            l2, r2 = _gatilhos_com(extra, entrada.l2, entrada.r2)
            maos[uniq] = entrada._replace(botoes=entrada.botoes | extra, l2=l2, r2=r2)
    return maos


__all__ = [
    "BATTERY_DEBOUNCE_SEC",
    "BATTERY_DELTA_THRESHOLD_PCT",
    "BATTERY_MIN_INTERVAL_SEC",
    "PARADO",
    "BatteryDebouncer",
    "EntradasDoControle",
    "abrir_a_volta_dos_gestos",
    "botoes_da_abertura",
    "botoes_de_cada_controle",
    "com_os_acionadores_nas_maos",
    "da_abertura_de",
    "entradas_de_cada_controle",
    "evdev_buttons_once",
    "gatilhos_de_cada_controle",
    "leitor_de",
    "observar_os_atalhos",
    "quem_segura_os_atalhos",
]
