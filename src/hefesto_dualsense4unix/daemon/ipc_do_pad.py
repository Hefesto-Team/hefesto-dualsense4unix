from __future__ import annotations

from typing import Any


def _caminho_publicado(daemon: object) -> str | None:
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        CAMINHO_DUALSENSE,
        normalizar_caminho,
    )

    cfg = getattr(daemon, "config", None)
    if cfg is None:
        return None
    return normalizar_caminho(getattr(cfg, "gamepad_caminho", None)) or CAMINHO_DUALSENSE


def _o_pad_publicado(daemon: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import o_p1_que_nasce
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        CAMINHO_DUALSENSE,
        normalizar_caminho,
    )

    nascendo = o_p1_que_nasce(daemon)
    if nascendo is not None:
        return {
            "enabled": True,
            "flavor": nascendo.key,
            "caminho": normalizar_caminho(nascendo.caminho_pedido) or CAMINHO_DUALSENSE,
            "nascendo": True,
        }
    cfg = getattr(daemon, "config", None)
    return {
        "enabled": bool(getattr(cfg, "gamepad_emulation_enabled", False)),
        "flavor": str(getattr(cfg, "gamepad_flavor", "dualsense")),
        "caminho": _caminho_publicado(daemon),
        "nascendo": False,
    }


def _mascaras_por_aparelho(
    handlers: object, da_sessao: str | None = None,
) -> dict[str, str]:
    fora: dict[str, str] = {}
    try:
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            mascara_efetiva,
        )

        daemon_cfg = getattr(getattr(handlers, "daemon", None), "config", None)
        da_sessao = da_sessao or str(getattr(daemon_cfg, "gamepad_flavor", "dualsense"))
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
