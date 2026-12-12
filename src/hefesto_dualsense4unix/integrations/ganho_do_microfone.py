from __future__ import annotations

import re
from collections.abc import Sequence

from hefesto_dualsense4unix.app import audio_saida
from hefesto_dualsense4unix.integrations import porta_do_som

_CAPACIDADE_DE_GANHO = "cvolume"


def _nome_do_scontrol(crua: str) -> str:
    achado = re.match(r"^\s*'(.*)',(\d+)\s*$", crua)
    return f"{achado.group(1)},{achado.group(2)}" if achado else crua.strip()


def elemento_e_ganho_do_scontents(texto: str) -> tuple[str, int, float] | None:
    tem_ganho = False
    nome = ""
    for linha in (texto or "").splitlines():
        crua = linha.strip()
        if crua.startswith("Simple mixer control "):
            tem_ganho = False
            nome = _nome_do_scontrol(crua[len("Simple mixer control "):])
            continue
        if crua.startswith("Capabilities:"):
            tem_ganho = _CAPACIDADE_DE_GANHO in crua
            continue
        if not tem_ganho or "Capture " not in crua:
            continue
        achado = re.search(r"\[(\d+)%\].*?\[(-?\d+(?:\.\d+)?)dB\]", crua)
        if achado:
            return (nome, max(0, min(100, int(achado.group(1)))),
                    float(achado.group(2)))
    return None


def placa_do_controle(uniq: str, na_mesa: Sequence[str]) -> str:
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone

    if not uniq:
        return ""
    mesa = [u for u in na_mesa if u] or [uniq]
    try:
        no = eleicao_de_microfone.fonte_nativa_do_controle(uniq, mesa)
    except Exception:
        return ""
    if not no:
        return ""
    try:
        placas = porta_do_som.placa_de_cada_fonte(audio_saida.rodar_leitura)
    except Exception:
        return ""
    return (placas or {}).get(no, "")


def definir(
    uniq: str, por_cento: int, na_mesa: Sequence[str]
) -> tuple[int, float] | None:
    placa = placa_do_controle(uniq, na_mesa)
    if not placa:
        return None
    try:
        antes = elemento_e_ganho_do_scontents(
            audio_saida.rodar_leitura(["amixer", "-c", placa, "scontents"]))
    except Exception:
        return None
    if antes is None:
        return None
    elemento = antes[0]
    alvo = max(0, min(100, int(por_cento)))
    try:
        audio_saida.rodar_leitura(
            ["amixer", "-c", placa, "sset", elemento, f"{alvo}%"])
        depois = elemento_e_ganho_do_scontents(
            audio_saida.rodar_leitura(["amixer", "-c", placa, "scontents"]))
    except Exception:
        return None
    if depois is None:
        return None
    return (depois[1], depois[2])
