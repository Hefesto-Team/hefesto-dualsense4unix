from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.core.ritmo_do_fio import TETO_DA_VIBRACAO_S
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

PERIODO_DA_BATIDA_S = 0.25
INTERVALO_MINIMO_S = TETO_DA_VIBRACAO_S

_ATRIBUTO = "_vibracao_do_jogo_vista"
_TRAVA_DA_CRIACAO = threading.Lock()

Par = tuple[int, int]


@dataclass
class _Linha:
    jogador: int | None
    pedido: Par
    efetivo: Par
    enviado_em: float
    pendente: bool
    jogo: Par = (0, 0)
    motores: Par = (0, 0)


class _Vista:
    def __init__(self) -> None:
        self.linhas: dict[str, _Linha] = {}
        self.trava = threading.Lock()


def _vista_do(daemon: Any, *, criar: bool) -> _Vista | None:
    vista = getattr(daemon, _ATRIBUTO, None)
    if isinstance(vista, _Vista):
        return vista
    if not criar:
        return None
    with _TRAVA_DA_CRIACAO:
        vista = getattr(daemon, _ATRIBUTO, None)
        if isinstance(vista, _Vista):
            return vista
        vista = _Vista()
        try:
            setattr(daemon, _ATRIBUTO, vista)
        except AttributeError as exc:
            logger.debug("jogo_vibracao_sem_tabela", err=str(exc))
            return None
    return vista


def _par(valor: object) -> Par:
    if isinstance(valor, tuple) and len(valor) == 2:
        return (int(valor[0]), int(valor[1]))
    return (0, 0)


def _uniq_do_pedido(daemon: Any, target_uniq: str | None) -> str | None:
    if isinstance(target_uniq, str) and target_uniq:
        return target_uniq
    primario = getattr(getattr(daemon, "controller", None), "primary_uniq", None)
    if callable(primario):
        primario = primario()
    return primario if isinstance(primario, str) and primario else None


def _jogador_de(daemon: Any, uniq: str | None) -> int | None:
    if uniq is None:
        return None
    registro = getattr(daemon, "identity_registry", None)
    perguntar = getattr(registro, "numero_da_lampada", None)
    if callable(perguntar):
        try:
            bruto = perguntar(uniq, assign=False)
        except Exception as exc:
            logger.debug("jogo_vibracao_sem_numero", uniq=uniq, err=str(exc))
        else:
            if isinstance(bruto, int) and not isinstance(bruto, bool) and bruto >= 1:
                return bruto
    from hefesto_dualsense4unix.daemon.subsystems.base import slot_de_sessao

    slot = slot_de_sessao(daemon, uniq)
    return slot if slot is not None and slot >= 1 else None


def _publicar(daemon: Any, uniq: str | None, linha: _Linha, agora: float) -> None:
    publicar = getattr(getattr(daemon, "bus", None), "publish", None)
    if not callable(publicar):
        return
    try:
        publicar(
            EventTopic.JOGO_VIBRACAO,
            {
                "uniq": uniq,
                "jogador": linha.jogador,
                "pedido": list(linha.pedido),
                "efetivo": list(linha.efetivo),
                "jogo": list(linha.jogo),
                "t": agora,
            },
        )
    except Exception as exc:
        logger.debug("jogo_vibracao_nao_publicada", uniq=uniq, err=str(exc))


def dizer_a_vibracao(
    daemon: Any,
    target_uniq: str | None,
    pedido: Par,
    efetivo: Par | None,
    *,
    agora: float | None = None,
    motores: Par | None = None,
) -> None:
    try:
        _dizer(daemon, target_uniq, _par(pedido), _par(efetivo), agora, motores)
    except Exception as exc:
        logger.debug("jogo_vibracao_nao_dita", err=str(exc))


def _dizer(
    daemon: Any,
    target_uniq: str | None,
    pedido: Par,
    efetivo: Par,
    agora: float | None,
    motores: Par | None = None,
) -> None:
    uniq = _uniq_do_pedido(daemon, target_uniq)
    chave = uniq or ""
    agora = time.monotonic() if agora is None else agora
    vista = _vista_do(daemon, criar=True)
    if vista is None:
        return
    jogador = _jogador_de(daemon, uniq)
    lados = (efetivo[1], efetivo[0])
    nos_motores = _par(motores) if motores is not None and efetivo != (0, 0) else efetivo
    with vista.trava:
        linha = vista.linhas.get(chave)
        if linha is None and pedido == (0, 0) and efetivo == (0, 0):
            return
        if linha is None:
            linha = vista.linhas[chave] = _Linha(
                jogador, pedido, efetivo, enviado_em=agora - 1.0, pendente=True,
                jogo=lados, motores=nos_motores,
            )
        else:
            linha.jogador, linha.pedido, linha.efetivo, linha.pendente = (
                jogador, pedido, efetivo, True,
            )
            linha.jogo, linha.motores = lados, nos_motores
        if agora - linha.enviado_em < INTERVALO_MINIMO_S:
            return
        linha.enviado_em, linha.pendente = agora, False
        a_dizer = _Linha(**vars(linha))
        if efetivo == (0, 0):
            del vista.linhas[chave]
    _publicar(daemon, uniq or None, a_dizer, agora)


def par_nos_motores(daemon: Any, uniq: str) -> Par:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    vista = _vista_do(daemon, criar=False)
    alvo = norm_mac(uniq)
    if vista is None or alvo is None:
        return (0, 0)
    try:
        with vista.trava:
            for chave, linha in vista.linhas.items():
                if chave and norm_mac(chave) == alvo:
                    return linha.motores
    except Exception as exc:
        logger.debug("jogo_vibracao_par_ilegivel", err=str(exc))
    return (0, 0)


def bater_a_vibracao(daemon: Any, agora: float | None = None) -> None:
    vista = _vista_do(daemon, criar=False)
    if vista is None or not vista.linhas:
        return
    agora = time.monotonic() if agora is None else agora
    a_dizer: list[tuple[str, _Linha]] = []
    with vista.trava:
        for chave, linha in list(vista.linhas.items()):
            desde = agora - linha.enviado_em
            repete = linha.efetivo != (0, 0) and desde >= PERIODO_DA_BATIDA_S
            if not ((linha.pendente and desde >= INTERVALO_MINIMO_S) or repete):
                continue
            linha.enviado_em, linha.pendente = agora, False
            a_dizer.append((chave, _Linha(**vars(linha))))
            if linha.efetivo == (0, 0):
                del vista.linhas[chave]
    for chave, linha in a_dizer:
        _publicar(daemon, chave or None, linha, agora)


def esquecer_a_vibracao(
    daemon: Any, target_uniq: str | None = None, *, agora: float | None = None
) -> None:
    vista = _vista_do(daemon, criar=False)
    if vista is None or not vista.linhas:
        return
    agora = time.monotonic() if agora is None else agora
    if target_uniq is None:
        chaves = list(vista.linhas)
    else:
        chaves = [_uniq_do_pedido(daemon, target_uniq) or ""]
    zeros: list[tuple[str, _Linha]] = []
    with vista.trava:
        for chave in chaves:
            linha = vista.linhas.pop(chave, None)
            if linha is not None:
                zeros.append((chave, _Linha(linha.jogador, (0, 0), (0, 0), agora, False)))
    for chave, linha in zeros:
        _publicar(daemon, chave or None, linha, agora)
