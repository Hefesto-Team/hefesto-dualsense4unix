from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.app.alvo_de_edicao import (
    AlvoDeEdicao,
    EstadoDoAlvo,
)
from hefesto_dualsense4unix.daemon.subsystems.rumble import (
    RUMBLE_POLICY_MULT,
    sem_dono_do_rumble,
)

_POLICY_MULT: dict[str, float] = {
    **RUMBLE_POLICY_MULT,
    "auto": 1.0,
}


_POLICY_LABEL: dict[str, str] = {
    "economia": "Economia",
    "balanceado": "Padrão",
    "max": "Máximo",
    "auto": "Auto",
}

ROTULOS_DO_ORCAMENTO: dict[str, str] = dict(_POLICY_LABEL)


_ALCANCE_O_QUE_ACONTECE = "A intensidade não está chegando a jogo nenhum: "

_ALCANCE_O_QUE_SOBRA = " Aqui embaixo a intensidade ainda vale."

_CAUSA_O_GAMEPAD_VIRTUAL_NAO_SUBIU = (
    "o Status já está em “Ligado”, e o sistema não deixou o Hefesto criar o "
    "gamepad virtual."
)


def _emulacao_ligada(state: dict[str, Any]) -> bool | None:
    bloco = state.get("gamepad_emulation")
    if not isinstance(bloco, dict) or "enabled" not in bloco:
        return None
    return bool(bloco["enabled"])


def o_pad_nasce(state: dict[str, Any] | None) -> bool:
    bloco = (state or {}).get("gamepad_emulation")
    return isinstance(bloco, dict) and bloco.get("nascendo") is True


def texto_do_alcance_da_intensidade(state: dict[str, Any]) -> str | None:
    ff = state.get("rumble_ff")
    if not isinstance(ff, dict):
        return None
    vpads = ff.get("vpads")
    if not isinstance(vpads, int) or isinstance(vpads, bool):
        return None
    native = bool(state.get("native_mode"))
    emulacao = _emulacao_ligada(state)
    backends = ("vpad",) * max(0, vpads)
    if emulacao is not None and not o_pad_nasce(state) and sem_dono_do_rumble(
        native=native, backends=backends, emulacao=emulacao
    ):
        return (
            _ALCANCE_O_QUE_ACONTECE
            + _CAUSA_O_GAMEPAD_VIRTUAL_NAO_SUBIU
            + _ALCANCE_O_QUE_SOBRA
        )
    return None


def texto_do_teto_do_orcamento(
    pedido: float | None, orcamento: str | None
) -> str | None:
    from hefesto_dualsense4unix.core.rumble import teto_do_orcamento

    if pedido is None:
        return None
    teto = teto_do_orcamento(orcamento)
    if teto is None or pedido <= teto:
        return None
    return (
        f"{round(pedido * 100)}% · limitado a {round(teto * 100)}% pelo orçamento"
    )


TEXTO_ONDE_GRAVA_E_ONDE_MANDA = (
    "Com um controle escolhido: a intensidade acima vale agora para todos os "
    "controles ligados — só o que você salvar no perfil fica deste controle."
)


def texto_de_onde_grava_e_onde_manda(alvo: AlvoDeEdicao) -> str | None:
    if alvo.estado is EstadoDoAlvo.CONTROLE:
        return TEXTO_ONDE_GRAVA_E_ONDE_MANDA
    return None


def _inteiro(valor: Any) -> int | None:
    if isinstance(valor, int) and not isinstance(valor, bool):
        return valor
    return None


