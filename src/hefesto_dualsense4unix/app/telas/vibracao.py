from __future__ import annotations

from typing import Any

LADO_PARA_MOTOR: dict[str, str] = {"e": "strong", "d": "weak"}

MOTOR_PARA_BARRA: dict[str, str] = {"strong": "forte_pct", "weak": "fraco_pct"}

FORCA_SEM_MULTIPLICADOR = "auto"


def _escada() -> dict[str, float]:
    from hefesto_dualsense4unix.app.actions.rumble_actions import _POLICY_MULT

    return _POLICY_MULT


def teto_da_barra() -> int:
    return round(_escada()["max"] * 100)


def degraus_da_forca() -> tuple[str, ...]:
    escada = _escada()
    return tuple(sorted(
        (k for k in escada if k != FORCA_SEM_MULTIPLICADOR),
        key=lambda k: escada[k],
    ))


DICA_DO_TETO_DA_MESA = (
    "O perfil de bateria pode impor um teto: a escolha continua valendo, "
    "só não passa dele."
)

DICA_DOS_VALORES_QUE_PASSAM = (
    "Esses valores ainda passam pelo degrau da coluna."
)


SEM_FONTE: dict[str, str] = {
    "forca:por-controle": "O degrau é da MESA. `daemon.config.rumble_policy` é um "
    "campo só, lido por três rotas (`ipc_rumble_policy.apply_rumble_policy`, "
    "`subsystems/rumble.reassert_rumble` e `subsystems/gamepad._game_rumble_mult`). "
    "As quatro colunas mostram o MESMO valor porque é o que existe. "
    "Fecha: MIGRA-VIBRACAO-04.",
    "estado:da-vibracao": "O produto de hoje tem uma LINHA DE ESTADO da vibração e "
    "um aviso de teto do orçamento (`rumble_state_label`, `rumble_policy_aviso` "
    "no `gui/main.glade`); o desenho aprovado não tem onde pô-los. "
    "Fecha: MIGRA-VIBRACAO-08.",
}

NAO_SEI = "—"

_ZERO = "0%"


def _inteiro(valor: Any) -> int | None:
    if isinstance(valor, bool) or not isinstance(valor, int):
        return None
    return valor


def motores_do_controle(entrada: dict[str, Any], state: dict[str, Any]) -> dict[str, int | None]:
    from hefesto_dualsense4unix.interface.cartao_do_controle import (
        _item_do_vpad,
        motores_no_fisico,
    )

    item = _item_do_vpad(entrada, state)
    par = motores_no_fisico(item) if isinstance(item, dict) else None
    if par is None:
        return {"e": None, "d": None}
    weak, strong = par
    por_motor = {"weak": weak, "strong": strong}
    return {lado: por_motor[motor] for lado, motor in LADO_PARA_MOTOR.items()}


def _barra(valor: int | None, teto: int, sufixo: str = "") -> dict[str, str]:
    if valor is None:
        return {"w": _ZERO, "n": NAO_SEI, "sabe": ""}
    largura = max(0.0, min(100.0, 100.0 * valor / teto))
    return {"w": f"{round(largura, 1)}%", "n": f"{valor}{sufixo}", "sabe": "1"}


def pacote_da_coluna(
    controle: dict[str, Any],
    entrada: dict[str, Any],
    state: dict[str, Any],
) -> dict[str, Any]:
    politica = str(state.get("rumble_policy") or "")
    aplicado = state.get("rumble_mult_applied")
    pct = None if not isinstance(aplicado, (int, float)) else round(float(aplicado) * 100)
    motores = motores_do_controle(entrada, state)
    return {
        "identidade": (
            f'P{controle["jogador"]} <span class="pt">•</span> {controle["nome"]}'
            f' <span class="pt">•</span> {controle["via"]}'
        ),
        "plastico": controle.get("plastico") or "",
        "forca": politica,
        "pct": _barra(pct, teto_da_barra(), sufixo="%"),
        "motores": {lado: _barra(motores[lado], 255) for lado in LADO_PARA_MOTOR},
        "treme": {lado: bool(motores[lado]) for lado in LADO_PARA_MOTOR},
    }


def pacote_da_mesa(
    state: dict[str, Any],
    mesa: list[dict[str, Any]],
    conectados: list[dict[str, Any]],
    *,
    contagem: tuple[str, str] = ("", ""),
) -> dict[str, Any]:
    por_uniq = {str(e.get("uniq") or ""): e for e in conectados}
    colunas = {
        c["uniq"]: pacote_da_coluna(c, por_uniq.get(c["uniq"], {}), state)
        for c in mesa
        if c["uniq"] in por_uniq
    }
    conta, conta_b = contagem
    return {
        "conta": conta,
        "conta_b": conta_b,
        "conta_cor": "var(--green)",
        "bolinha": "●",
        "perfil": str(state.get("active_profile") or NAO_SEI),
        "colunas": colunas,
    }


ALERTA = "alerta"
INFO = "info"


def _pedido_da_politica(state: dict[str, Any]) -> float | None:
    politica = str(state.get("rumble_policy") or "")
    if politica == "custom":
        aplicado = state.get("rumble_mult_applied")
        if isinstance(aplicado, bool) or not isinstance(aplicado, (int, float)):
            return None
        return float(aplicado)
    return _escada().get(politica)


def _orcamento_da_maquina() -> str | None:
    import contextlib

    from hefesto_dualsense4unix.app.actions.config.secao_orcamento import (
        orcamento_em_vigor,
    )

    with contextlib.suppress(Exception):
        return orcamento_em_vigor()
    return None


def textos_do_estado(
    state: dict[str, Any], *, alvo: Any = None
) -> list[tuple[str, str]]:
    from hefesto_dualsense4unix.app.actions import rumble_actions as _ra
    from hefesto_dualsense4unix.app.alvo_de_edicao import AlvoDeEdicao, EstadoDoAlvo

    linhas: list[tuple[str, str]] = []
    alcance = _ra.texto_do_alcance_da_intensidade(state)
    if alcance:
        linhas.append((ALERTA, alcance))
    teto = _ra.texto_do_teto_do_orcamento(
        _pedido_da_politica(state), _orcamento_da_maquina()
    )
    if teto:
        linhas.append((ALERTA, teto))
    onde = _ra.texto_de_onde_grava_e_onde_manda(
        alvo if alvo is not None else AlvoDeEdicao(estado=EstadoDoAlvo.TODOS)
    )
    if onde:
        linhas.append((INFO, onde))
    return linhas


def html_do_estado(linhas: list[tuple[str, str]]) -> str:
    import html as _html

    return "".join(
        f'<div class="est {_html.escape(tom)}">'
        f'<span class="sinal">{"▲" if tom == ALERTA else "●"}</span>'
        f"<span>{_html.escape(frase, quote=False)}</span></div>"
        for tom, frase in linhas
    )
