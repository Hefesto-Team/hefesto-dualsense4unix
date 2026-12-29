from __future__ import annotations

import contextlib
from typing import Any

from hefesto_dualsense4unix.core.formas_do_endereco import mascarar_endereco
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


def o_posto_mudou_de_dono(ctrl: Any, prev: str | None) -> None:
    ctrl._avisar_troca_de_primario(ctrl._key_to_uniq(prev) if prev else None, ctrl.primary_uniq)
    if prev is not None and prev in ctrl._handles:
        ctrl.force_rumble_stop(prev)
    if ctrl._primary_key is not None:
        ctrl._transport = ctrl._detect_transport(ctrl._handles[ctrl._primary_key])
    ctrl._evdev_por_ligar = True
    if ctrl._motion_reader is not None:
        with contextlib.suppress(Exception):
            ctrl._motion_reader.request_reopen("primary_changed")


def passar_o_posto_no_pedido(ctrl: Any, pedidos: set[str]) -> bool:
    reserva = ctrl._primario_deposto
    dono = ctrl._primary_key or (reserva[0] if reserva is not None else None)
    novo = _o_da_carta_menor(ctrl, dono, pedidos)
    if (
        dono is None
        or novo is None
        or novo == dono
        or (dono in ctrl._handles and novo in ctrl._handles)
        or pedidos.isdisjoint({ctrl._key_to_uniq(dono), ctrl._key_to_uniq(novo)})
        or ctrl._o_posto_segue_com_o_de_fora_locked()
    ):
        return False
    prev, presente = ctrl._primary_key, novo in ctrl._handles
    ctrl._primario_deposto = None if presente else (novo, ctrl._relogio())
    ctrl._primary_key, ctrl._posto_vago_de = (novo, None) if presente else (None, novo)
    logger.info(
        "posto_do_p1_passa_no_pedido",
        uniq=mascarar_endereco(ctrl._key_to_uniq(novo)),
        antes=mascarar_endereco(ctrl._key_to_uniq(dono)),
        na_mesa=presente,
    )
    o_posto_mudou_de_dono(ctrl, prev)
    return True


def _o_da_carta_menor(ctrl: Any, dono: str | None, pedidos: set[str]) -> str | None:
    fora = {
        chave
        for chave in (ctrl._transportes_da_sessao or {})
        if chave not in ctrl._handles
        and ctrl._key_to_uniq(chave) in pedidos
        and ctrl._o_lugar_do_deposto_espera_locked(chave)
    }
    chaves = {*ctrl._handles, *fora, *([dono] if dono else [])}
    cartas = ctrl._mesa_que_vai_sentar({k: ctrl._key_to_uniq(k) for k in chaves})
    return min(chaves, key=cartas.__getitem__) if chaves and len(cartas) == len(chaves) else None
