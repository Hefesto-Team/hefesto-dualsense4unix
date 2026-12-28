from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)

AUTO_DEBOUNCE_SEC = 5.0

TETO_DO_RUMBLE_FIXADO_S = 3.0

RUMBLE_POLICY_MULT: dict[str, float] = {
    "economia": 0.3,
    "balanceado": 1.0,
    "max": 1.5,
}


def sem_dono_do_rumble(
    *, native: bool, backends: Sequence[str], emulacao: bool
) -> bool:
    return emulacao and not native and not backends


def escrever_rumble_no_dono(
    controller: Any, dono: str | None, weak: int, strong: int
) -> None:
    if isinstance(dono, str) and dono:
        mirar = getattr(controller, "set_rumble_for", None)
        if callable(mirar):
            if not mirar(dono, weak, strong):
                logger.debug("rumble_dono_fora_da_mesa", uniq=dono)
            return
    controller.set_rumble(weak=weak, strong=strong)


def levar_ao_som(daemon: Any, dono: str | None, weak: int, strong: int) -> bool:
    if not isinstance(dono, str) or not dono:
        return False
    levar = getattr(
        getattr(daemon, "_alto_falante_subsystem", None), "levar_o_pedido_da_tela", None
    )
    if not callable(levar):
        return False
    try:
        return levar(dono, weak, strong) is True
    except Exception as exc:
        logger.debug("rumble_pelo_som_falhou", err=str(exc))
        return False


def escrever_com_a_forca(
    daemon: Any,
    dono: str | None,
    weak: int,
    strong: int,
    agora: float | None = None,
) -> bool:
    from hefesto_dualsense4unix.daemon.ipc_rumble_policy import (
        forca_para,
        quem_recebe_sem_dono,
    )

    def _par(uniq: str | None) -> tuple[int, int]:
        mult = forca_para(daemon, uniq, agora)
        return (
            max(0, min(255, round(weak * mult))),
            max(0, min(255, round(strong * mult))),
        )

    controller = daemon.controller
    if isinstance(dono, str) and dono:
        par = _par(dono)
        escrever_rumble_no_dono(controller, dono, *par)
        levar_ao_som(daemon, dono, *par)
        return any(par)
    mesa = quem_recebe_sem_dono(controller)
    if not mesa:
        par = _par(None)
        controller.set_rumble(weak=par[0], strong=par[1])
        return any(par)
    vibrou = False
    for uniq in mesa:
        par = _par(uniq)
        escrever_rumble_no_dono(controller, uniq, *par)
        levar_ao_som(daemon, uniq, *par)
        vibrou = vibrou or any(par)
    return vibrou


def pares_fixados(cfg: Any) -> dict[str | None, tuple[int, int, float | None]]:
    registro = getattr(cfg, "rumble_fixados", None)
    if not isinstance(registro, dict):
        registro = {}
        try:
            cfg.rumble_fixados = registro
        except Exception:  # pragma: no cover
            logger.debug("rumble_fixados_nao_gravado", exc_info=True)
    return registro


def _publicar_o_resumo(cfg: Any) -> None:
    registro = pares_fixados(cfg)
    if not registro:
        cfg.rumble_active = None
        cfg.rumble_active_uniq = None
        cfg.rumble_active_em = None
        return
    dono, (weak, strong, em) = max(registro.items(), key=lambda item: item[1][2] or 0.0)
    cfg.rumble_active = (weak, strong)
    cfg.rumble_active_uniq = dono
    cfg.rumble_active_em = em


def fixar_par(
    cfg: Any,
    dono: str | None,
    weak: int,
    strong: int,
    agora: float | None,
    *,
    so_este: bool,
) -> list[str | None]:
    registro = pares_fixados(cfg)
    if getattr(cfg, "rumble_active", None) is None:
        registro.clear()
    largados: list[str | None] = []
    if not so_este:
        do_resumo = getattr(cfg, "rumble_active_uniq", None)
        for outro, (w, s, _em) in list(registro.items()):
            if outro != dono:
                del registro[outro]
                if (w or s) and dono is not None and outro != do_resumo:
                    largados.append(outro)
    registro[dono] = (weak, strong, agora)
    _publicar_o_resumo(cfg)
    return largados


def soltar_par(cfg: Any, dono: str | None) -> None:
    pares_fixados(cfg).pop(dono, None)
    _publicar_o_resumo(cfg)


def soltar_todos(cfg: Any) -> None:
    pares_fixados(cfg).clear()
    _publicar_o_resumo(cfg)


def soltar_os_que_vibram(cfg: Any) -> list[str | None]:
    pares = _pares_de_pe(cfg)
    vibram = [dono for dono, (weak, strong), _em in pares if weak or strong]
    if not vibram:
        return []
    registro = pares_fixados(cfg)
    for dono in vibram:
        registro.pop(dono, None)
    if registro or getattr(cfg, "rumble_active", None) != (0, 0):
        _publicar_o_resumo(cfg)
    return vibram


def par_fixado_vale_para(cfg: Any, uniq: str | None) -> bool:
    if getattr(cfg, "rumble_active", None) is None:
        return False
    if uniq is None:
        return True
    registro = getattr(cfg, "rumble_fixados", None)
    donos = set(registro) if isinstance(registro, dict) else set()
    donos.add(getattr(cfg, "rumble_active_uniq", None))
    return None in donos or uniq in donos


def _pares_de_pe(cfg: Any) -> list[tuple[str | None, tuple[int, int], float | None]]:
    ativo = getattr(cfg, "rumble_active", None)
    registro = pares_fixados(cfg)
    if ativo is None:
        registro.clear()
        return []
    pares = [(dono, (w, s), em) for dono, (w, s, em) in registro.items()]
    dono_do_resumo = getattr(cfg, "rumble_active_uniq", None)
    if dono_do_resumo not in registro:
        pares.append((dono_do_resumo, (ativo[0], ativo[1]), getattr(cfg, "rumble_active_em", None)))
    return pares


def par_fixado_nos_motores(
    daemon: Any, uniq: str, agora: float | None = None
) -> tuple[int, int] | None:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
    from hefesto_dualsense4unix.daemon.ipc_rumble_policy import forca_para

    cfg = getattr(daemon, "config", None)
    if getattr(cfg, "rumble_active", None) is None:
        return None
    alvo = norm_mac(uniq) or uniq
    do_controle: tuple[int, int] | None = None
    da_mesa: tuple[int, int] | None = None
    for dono, par, _em in _pares_de_pe(cfg):
        if dono is None:
            da_mesa = par
        elif (norm_mac(dono) or dono) == alvo:
            do_controle = par
    escolhido = do_controle if do_controle is not None else da_mesa
    if escolhido is None:
        return None
    mult = forca_para(daemon, uniq, agora)
    return (
        max(0, min(255, round(escolhido[0] * mult))),
        max(0, min(255, round(escolhido[1] * mult))),
    )


def _lembrar_dono_vibrando(cfg: Any, uniq: str | None) -> None:
    try:
        cfg.rumble_dono_vibrando = uniq
    except Exception:  # pragma: no cover
        logger.debug("rumble_dono_vibrando_nao_gravado", exc_info=True)


def silenciar_dono_abandonado(
    controller: Any, abandonado: str | None, dono_de_agora: str | None
) -> bool:
    if not isinstance(abandonado, str) or not abandonado:
        return False
    if not isinstance(dono_de_agora, str) or not dono_de_agora:
        return False
    if abandonado == dono_de_agora:
        return False
    escrever_rumble_no_dono(controller, abandonado, 0, 0)
    logger.info(
        "rumble_dono_abandonado_silenciado", anterior=abandonado, agora=dono_de_agora
    )
    return True


def reassert_rumble(daemon: DaemonProtocol, now: float) -> None:
    cfg = daemon.config
    pares = _pares_de_pe(cfg)
    if not pares:
        _lembrar_dono_vibrando(cfg, None)
        return
    vivos = []
    for dono, par, carimbo in pares:
        if isinstance(carimbo, (int, float)) and now - carimbo > TETO_DO_RUMBLE_FIXADO_S:
            if any(par):
                logger.info(
                    "rumble_fixado_solto_por_ociosidade",
                    parado_ha_s=round(now - carimbo, 1),
                    teto_s=TETO_DO_RUMBLE_FIXADO_S,
                    par=par,
                    dono=dono,
                )
            if dono in pares_fixados(cfg):
                del pares_fixados(cfg)[dono]
            continue
        vivos.append((dono, par))
    if len(vivos) != len(pares):
        _publicar_o_resumo(cfg)
        devolver_os_motores_ao_jogo(daemon, [d for d, p, _em in pares if (d, p) not in vivos])
    if not vivos:
        _lembrar_dono_vibrando(cfg, None)
        return

    vivos.sort(key=lambda item: item[0] is not None)
    vibrando: str | None = None
    for dono, (weak_raw, strong_raw) in vivos:
        vibrou = False
        try:
            if len(vivos) == 1:
                silenciar_dono_abandonado(
                    daemon.controller, getattr(cfg, "rumble_dono_vibrando", None), dono
                )
            vibrou = escrever_com_a_forca(daemon, dono, weak_raw, strong_raw, now)
        except Exception as exc:
            logger.warning("rumble_reassert_failed", err=str(exc), exc_info=True)
        if vibrou:
            vibrando = dono
    _lembrar_dono_vibrando(cfg, vibrando)


def donos_de_pe(cfg: Any) -> list[str | None]:
    return [dono for dono, _par, _em in _pares_de_pe(cfg)]


def _o_pedido_do_jogo(vpad: Any) -> tuple[int, int] | None:
    par = getattr(vpad, "ff_last_sent", None) if vpad is not None else None
    if (
        isinstance(par, tuple) and len(par) == 2
        and all(isinstance(x, int) and not isinstance(x, bool) for x in par)
    ):
        return (max(0, min(255, par[0])), max(0, min(255, par[1])))
    return None


def _o_pad_do_jogo_de(daemon: Any, uniq: str | None) -> Any:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    primario = getattr(daemon.controller, "primary_uniq", None)
    if uniq is None or (
        isinstance(primario, str) and primario
        and (norm_mac(primario) or primario) == (norm_mac(uniq) or uniq)
    ):
        return getattr(daemon, "_gamepad_device", None)
    from hefesto_dualsense4unix.daemon.subsystems.coop import pad_do_jogo_de

    return pad_do_jogo_de(daemon, uniq)


def _parar_os_motores_de(controller: Any, uniq: str | None) -> None:
    escrever_rumble_no_dono(controller, uniq, 0, 0)
    forcar = getattr(controller, "force_rumble_stop", None)
    if callable(forcar):
        if uniq is None:
            forcar()
        else:
            forcar(uniq)


def devolver_os_motores_ao_jogo(daemon: Any, donos: Iterable[str | None]) -> None:
    from hefesto_dualsense4unix.daemon.ipc_rumble_policy import quem_recebe_sem_dono
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
        anotar_rumble_no_vpad,
        apply_game_rumble,
    )

    if modo_nativo_manda_nos_motores(daemon):
        return
    controller = daemon.controller
    alvos: list[str | None] = []
    for dono in donos:
        if isinstance(dono, str) and dono:
            alvos.append(dono)
        else:
            alvos.extend(quem_recebe_sem_dono(controller) or [None])
    for uniq in dict.fromkeys(alvos):
        if par_fixado_vale_para(daemon.config, uniq):
            continue
        vpad = _o_pad_do_jogo_de(daemon, uniq)
        pedido = _o_pedido_do_jogo(vpad)
        try:
            if pedido is None:
                _parar_os_motores_de(controller, uniq)
                continue
            efetivo = apply_game_rumble(daemon, *pedido, target_uniq=uniq, vpad=vpad)
            anotar_rumble_no_vpad(vpad, efetivo)
            if pedido == (0, 0):
                _parar_os_motores_de(controller, uniq)
        except Exception as exc:
            logger.warning("rumble_devolucao_ao_jogo_falhou", uniq=uniq, err=str(exc))
        logger.debug("rumble_devolvido_ao_jogo", dono=uniq, pedido=pedido or (0, 0))


def zero_motors_on_mode_exit(daemon: DaemonProtocol) -> None:
    par = daemon.config.rumble_active
    if par is not None and any(par):
        return
    try:
        force = getattr(daemon.controller, "force_rumble_stop", None)
        if callable(force):
            force()
        else:
            daemon.controller.set_rumble(weak=0, strong=0)
    except Exception as exc:
        logger.warning("rumble_zero_on_mode_exit_failed", err=str(exc), exc_info=True)


RUMBLE_APLICADO = "aplicado"
RUMBLE_PARADO = "parado"
RUMBLE_RECUSADO_MODO_NATIVO = "recusado_modo_nativo"
RUMBLE_SOLTO_NO_MODO_NATIVO = "solto_no_modo_nativo"
RUMBLE_RECUSADO_ALVO_AUSENTE = "recusado_alvo_ausente"

MOTIVO_MODO_NATIVO_MANDA_NOS_MOTORES = (
    "Vibração não aplicada: em Modo Nativo quem manda nos motores é o jogo. "
    "Saia do Modo Nativo para fixar a vibração por aqui."
)

MOTIVO_MODO_NATIVO_SOLTOU_O_PAR = (
    "Em Modo Nativo quem manda nos motores é o jogo, e o Hefesto não consegue "
    "pará-los. A vibração fixada por aqui foi solta e não volta quando o "
    "Modo Nativo sair."
)

MOTIVO_ALVO_FORA_DA_MESA = (
    "O controle escolhido não está na mesa — nada foi enviado."
)


CAMPO_DA_EXTENSAO = "extensao"
_ACESOS_PELA_EXTENSAO_NO_NATIVO: dict[str, str] = {}


def a_extensao_vence_o_nativo(daemon: Any, params: dict[str, Any], uniq: str | None) -> bool:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import (
        PREFIXO_DA_EXTENSAO,
        a_secao_e_da_extensao,
    )

    origem = params.get(CAMPO_DA_EXTENSAO)
    if not isinstance(origem, str) or not origem.startswith(PREFIXO_DA_EXTENSAO) or not uniq:
        return False
    if params.get("weak") == 0 and params.get("strong") == 0:
        if _ACESOS_PELA_EXTENSAO_NO_NATIVO.get(uniq) != origem:
            return False
        del _ACESOS_PELA_EXTENSAO_NO_NATIVO[uniq]
        return True
    if not a_secao_e_da_extensao(origem, "vibracao", uniq, daemon=daemon):
        return False
    _ACESOS_PELA_EXTENSAO_NO_NATIVO[uniq] = origem
    return True


def o_nativo_recusa_o_rumble(daemon: Any, params: dict[str, Any], uniq: str | None) -> bool:
    return modo_nativo_manda_nos_motores(daemon) and not a_extensao_vence_o_nativo(
        daemon, params, uniq)


def modo_nativo_manda_nos_motores(daemon: Any) -> bool:
    if daemon is None:
        return False
    pergunta = getattr(daemon, "is_native_mode", None)
    if not callable(pergunta):
        return False
    try:
        return pergunta() is True
    except Exception as exc:
        logger.debug("modo_nativo_manda_nos_motores_falhou", err=str(exc))
        return False


__all__ = [
    "AUTO_DEBOUNCE_SEC",
    "CAMPO_DA_EXTENSAO",
    "MOTIVO_ALVO_FORA_DA_MESA",
    "MOTIVO_MODO_NATIVO_MANDA_NOS_MOTORES",
    "MOTIVO_MODO_NATIVO_SOLTOU_O_PAR",
    "RUMBLE_APLICADO",
    "RUMBLE_PARADO",
    "RUMBLE_POLICY_MULT",
    "RUMBLE_RECUSADO_ALVO_AUSENTE",
    "RUMBLE_RECUSADO_MODO_NATIVO",
    "RUMBLE_SOLTO_NO_MODO_NATIVO",
    "a_extensao_vence_o_nativo",
    "devolver_os_motores_ao_jogo",
    "donos_de_pe",
    "escrever_com_a_forca",
    "escrever_rumble_no_dono",
    "fixar_par",
    "levar_ao_som",
    "modo_nativo_manda_nos_motores",
    "o_nativo_recusa_o_rumble",
    "par_fixado_vale_para",
    "pares_fixados",
    "reassert_rumble",
    "sem_dono_do_rumble",
    "silenciar_dono_abandonado",
    "soltar_os_que_vibram",
    "soltar_par",
    "soltar_todos",
    "zero_motors_on_mode_exit",
]
