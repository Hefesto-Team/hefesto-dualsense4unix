from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig

logger = get_logger(__name__)

_ORCAMENTO_COM_TETO = "economia"

POLITICA_PADRAO = "balanceado"

NIVEL_PLENO_DO_AUTO_PCT = 50
NIVEL_POUPADOR_DO_AUTO_PCT = 20


def vale_o_padrao(politica: str | None) -> bool:
    return politica == POLITICA_PADRAO


SEM_TETO = "Sem teto"


def teto_do_orcamento(orcamento: str | None) -> float | None:
    if orcamento != _ORCAMENTO_COM_TETO:
        return None
    from hefesto_dualsense4unix.daemon.subsystems.rumble import RUMBLE_POLICY_MULT

    return RUMBLE_POLICY_MULT[_ORCAMENTO_COM_TETO]


def _sob_o_teto(mult: float, teto: float | None) -> float:
    if teto is None:
        return mult
    return min(mult, teto)


def forca_do_global(
    policy: str | None,
    orcamento: str | None,
    custom_mult: float | None = None,
) -> float | None:
    from hefesto_dualsense4unix.daemon.subsystems.rumble import RUMBLE_POLICY_MULT

    teto = teto_do_orcamento(orcamento)
    if policy == "custom":
        if custom_mult is None:
            return None
        return _sob_o_teto(float(custom_mult), teto)
    if policy in RUMBLE_POLICY_MULT:
        return _sob_o_teto(RUMBLE_POLICY_MULT[policy], teto)
    return None


def _orcamento_declarado(config: Any) -> str | None:
    fonte = getattr(config, "orcamento_da_mesa", None)
    if fonte is None:
        return None
    valor: Any = None
    with contextlib.suppress(Exception):
        valor = fonte()
    return valor if isinstance(valor, str) else None


def _effective_mult(
    config: DaemonConfig,
    battery_pct: int,
    now: float,
    last_auto_mult: float,
    last_auto_change_at: float,
    auto_debounce_sec: float = 5.0,
) -> tuple[float, float, float]:
    return _degrau_da_politica(
        config,
        _orcamento_declarado(config),
        battery_pct,
        now,
        last_auto_mult,
        last_auto_change_at,
        auto_debounce_sec,
    )


def _degrau_da_politica(
    config: DaemonConfig,
    orcamento: str | None,
    battery_pct: int,
    now: float,
    last_auto_mult: float,
    last_auto_change_at: float,
    auto_debounce_sec: float,
) -> tuple[float, float, float]:
    from hefesto_dualsense4unix.daemon.lifecycle import RUMBLE_POLICY_MULT

    policy = config.rumble_policy
    teto = teto_do_orcamento(orcamento)

    if policy == "custom" or policy in RUMBLE_POLICY_MULT:
        mult = forca_do_global(policy, orcamento, config.rumble_policy_custom_mult)
        if mult is not None:
            return mult, mult, last_auto_change_at

    if policy == "auto":
        if battery_pct > NIVEL_PLENO_DO_AUTO_PCT:
            target = 1.0
        elif battery_pct >= NIVEL_POUPADOR_DO_AUTO_PCT:
            target = 0.7
        else:
            target = 0.3

        target = _sob_o_teto(target, teto)

        if target != last_auto_mult:
            elapsed = now - last_auto_change_at
            if elapsed >= auto_debounce_sec or last_auto_change_at == 0.0:
                if target != last_auto_mult:
                    logger.info(
                        "rumble_auto_policy_change",
                        mult=target,
                        battery_pct=battery_pct,
                    )
                return target, target, now
            return last_auto_mult, last_auto_mult, last_auto_change_at

        return last_auto_mult, last_auto_mult, last_auto_change_at

    fallback = _sob_o_teto(RUMBLE_POLICY_MULT["balanceado"], teto)
    logger.warning("rumble_policy_desconhecida", policy=policy)
    return fallback, fallback, last_auto_change_at


BATERIA_SEM_LEITURA = 50


def forca_do_controle(
    config: DaemonConfig,
    uniq: str | None,
    bateria: int | None,
    memoria: dict[str, tuple[float, float]],
    agora: float,
    *,
    escala: float | None = None,
    auto_debounce_sec: float = 5.0,
    com_o_teto: bool = True,
) -> float:
    chave = uniq or ""
    ancora, quando = memoria.get(chave, (0.7, 0.0))
    mult, nova_ancora, novo_quando = _degrau_da_politica(
        config,
        None,
        BATERIA_SEM_LEITURA if bateria is None else int(bateria),
        agora,
        ancora,
        quando,
        auto_debounce_sec,
    )
    memoria[chave] = (nova_ancora, novo_quando)
    if escala is not None:
        mult *= float(escala)
    if not com_o_teto:
        return mult
    return _sob_o_teto(mult, teto_do_orcamento(_orcamento_declarado(config)))


PISO_DO_JOGO_NA_ECONOMIA = 0.5

GANHO_NEUTRO_DA_VIA = 1.0


def fracao_do_jogo_na_economia(com_a_economia: float, sem_a_economia: float) -> float:
    return max(com_a_economia, min(sem_a_economia, PISO_DO_JOGO_NA_ECONOMIA))


def ganho_da_via_no_xbox(sem_a_economia: float) -> float:
    return min(sem_a_economia, GANHO_NEUTRO_DA_VIA)


def pedido_mais_forte(
    atual: tuple[int, int], novo: tuple[int, int]
) -> tuple[int, int]:
    if (max(novo), sum(novo)) > (max(atual), sum(atual)):
        return novo
    return atual


__all__ = [
    "BATERIA_SEM_LEITURA",
    "GANHO_NEUTRO_DA_VIA",
    "PISO_DO_JOGO_NA_ECONOMIA",
    "_effective_mult",
    "forca_do_controle",
    "fracao_do_jogo_na_economia",
    "ganho_da_via_no_xbox",
    "pedido_mais_forte",
    "teto_do_orcamento",
]
