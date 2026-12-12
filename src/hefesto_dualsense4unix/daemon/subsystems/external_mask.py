from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.daemon.subsystems.external_identity import (
    ExternalIdentityRegistry,
)
from hefesto_dualsense4unix.integrations.uinput_gamepad import (
    FLAVORS,
    normalize_flavor,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

ARQUIVO_DE_MASCARAS_DE_ANTES = "controller_masks.json"


def mascaras_validas() -> frozenset[str]:
    return frozenset(FLAVORS)


def normalizar_mascara(valor: object) -> str | None:
    if not isinstance(valor, str):
        return None
    chave = valor.strip().lower()
    return chave if chave in mascaras_validas() else None


def mascara_efetiva(identity: str | None, flavor_do_jogo: object) -> str:
    del identity
    if isinstance(flavor_do_jogo, str):
        return normalize_flavor(flavor_do_jogo)
    return normalize_flavor(None)


def mesma_identidade(a: str | None, b: str | None) -> bool:
    chave_a = _chave(a)
    chave_b = _chave(b)
    return chave_a is not None and chave_a == chave_b


def _chave(identity: str | None) -> str | None:
    if not identity or not isinstance(identity, str):
        return None
    chave, _persistivel = ExternalIdentityRegistry._canonical(identity)
    return chave or None


def vpad_ficou_para_tras(
    flavor_do_vpad: object,
    identity: str | None,
    flavor_do_jogo: object,
    *,
    vpad: object = None,
    caminho: object = None,
) -> bool:
    mascara = mascara_efetiva(identity, flavor_do_jogo)
    if flavor_do_vpad != mascara:
        return True
    if vpad is None:
        return False
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        caminho_do_vpad,
        o_aparelho_mudou,
        quer_uhid,
    )

    return quer_uhid(caminho_do_vpad(vpad), mascara) != quer_uhid(
        caminho, mascara
    ) or o_aparelho_mudou(vpad, caminho, mascara)


def mascara_vestida(daemon: Any, uniq: str | None = None) -> str | None:
    primario = getattr(daemon, "_gamepad_device", None)
    if uniq is None or mesma_identidade(uniq, _identidade_do_primario(daemon)):
        flavor = getattr(primario, "flavor", None)
        return flavor if isinstance(flavor, str) and flavor else None
    players = getattr(getattr(daemon, "_coop_manager", None), "_players", None)
    if isinstance(players, dict):
        for chave, player in players.items():
            if not mesma_identidade(uniq, str(chave)):
                continue
            flavor = getattr(getattr(player, "vpad", None), "flavor", None)
            return flavor if isinstance(flavor, str) and flavor else None
    return None


def _identidade_do_primario(daemon: Any) -> str | None:
    return getattr(getattr(daemon, "controller", None), "primary_uniq", None)


def _o_arquivo_de_mascaras() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir

    return config_dir() / ARQUIVO_DE_MASCARAS_DE_ANTES


def _as_mascaras_do_arquivo(caminho: Path) -> list[str] | None:
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(bruto, dict) or not isinstance(bruto.get("masks"), list):
        return None
    achadas: list[str] = []
    for entrada in bruto["masks"]:
        if isinstance(entrada, dict):
            mascara = normalizar_mascara(entrada.get("flavor"))
            if mascara is not None:
                achadas.append(mascara)
    return achadas


def o_arquivo_de_mascaras_vira_o_modo(perfil_ativo: object) -> str | None:
    caminho = _o_arquivo_de_mascaras()
    if not caminho.exists():
        return None
    mascaras = _as_mascaras_do_arquivo(caminho)
    if mascaras is None:
        logger.warning("arquivo_de_mascaras_de_antes_ilegivel_fica", arquivo=str(caminho))
        return None
    levada: str | None = None
    if mascaras and not (isinstance(perfil_ativo, str) and perfil_ativo):
        from hefesto_dualsense4unix.profiles.schema import _a_mascara_que_fica
        from hefesto_dualsense4unix.utils.session import (
            load_gamepad_emulation,
            save_gamepad_emulation,
        )

        ligado, _antes = load_gamepad_emulation()
        if not ligado:
            logger.info("arquivo_de_mascaras_de_antes_espera_o_pad", mascaras=mascaras)
            return None
        levada = _a_mascara_que_fica(mascaras, None)
        save_gamepad_emulation(True, levada)
    caminho.unlink(missing_ok=True)
    logger.info(
        "arquivo_de_mascaras_de_antes_virou_o_modo",
        mascaras=mascaras, perfil=perfil_ativo, ao_computador=levada,
    )
    return levada


__all__ = [
    "ARQUIVO_DE_MASCARAS_DE_ANTES",
    "mascara_efetiva",
    "mascara_vestida",
    "mascaras_validas",
    "mesma_identidade",
    "normalizar_mascara",
    "o_arquivo_de_mascaras_vira_o_modo",
    "vpad_ficou_para_tras",
]
