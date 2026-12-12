#!/usr/bin/env python3
from __future__ import annotations

import functools
from typing import Any

import calibrar
import mesa_viva

from hefesto_dualsense4unix.interface.cartao_do_controle import (
    accel_do_inputs,
    gyro_do_inputs,
)
from hefesto_dualsense4unix.interface.monta import quem_joga_com_o_numero
from hefesto_dualsense4unix.interface.sensores import (
    ESCALA_ACCEL_G,
    ESCALA_GYRO_GRAUS_S,
    texto_eixo,
    texto_eixo_g,
)

from . import Contexto, gesto, registrar
from .a02_controles import (
    MIRA_SEM_O_CONTROLE,
    SEM_LEITURA_DA_MIRA,
    _corpo,
    _selo_do_sensor,
    _uniq,
    meias_da_barra,
    nomes_de_quem_joga,
)

PAGINA = "calibrar-sensores.html"

BLOCO_DOS_CONTROLES = '[data-bloco="controles"]'

SENSORES = (
    ("giro", gyro_do_inputs, ESCALA_GYRO_GRAUS_S, texto_eixo),
    ("accel", accel_do_inputs, ESCALA_ACCEL_G, texto_eixo_g),
)

BLOCO_DAS_MIRAS = '[data-bloco="miras"]'

PONTO = " • "

def _campos_da_mira(entrada: dict[str, Any]) -> dict[str, Any]:
    bloco = entrada.get("mira")
    b: dict[str, Any] = bloco if isinstance(bloco, dict) else {}
    campos: dict[str, Any] = {}
    deslizantes = [(gesto, chave) for gesto, _rotulo, chave, _dica in calibrar.EIXOS_DA_MIRA]
    for campo, chave in (*deslizantes, ("mira-tremor", "zona_morta_graus_s")):
        valor = b.get(chave)
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            campos[campo] = str(round(valor))
            campos[f"{campo}-num"] = str(round(valor))
        else:
            campos[f"{campo}-num"] = calibrar.SEM_LEITURA
    if "gatilho" in b:
        gatilho = b.get("gatilho")
        if gatilho is None:
            campos["mira-segurar"] = (calibrar.MESMO_PARADO if b.get("mesmo_parado") is True
                                      else calibrar.SEMPRE)
        elif gatilho in calibrar.REMAPEAVEIS:
            campos["mira-segurar"] = str(gatilho)
    for qual, _rotulo, chave in calibrar.INVERTER:
        valor = b.get(chave)
        campos[f"mira-inverter-{qual}"] = _selo_do_sensor(
            valor if isinstance(valor, bool) else None)
    return campos


CHAVES_DOS_AJUSTES = ("sensibilidade_h", "sensibilidade_v", "zona_morta_graus_s", "gatilho",
                      "inverter_horizontal", "inverter_vertical")


def bloco_de_nascenca(ligada: bool = True) -> dict[str, Any]:
    from hefesto_dualsense4unix.core import roteador_de_movimento as rot

    return {"ligada": ligada, "virtual": ligada, "lado": rot.DESTINO_ANALOGICO_DIREITO,
            "sensibilidade_h": calibrar.EIXO_DA_MIRA[2],
            "sensibilidade_v": calibrar.EIXO_DA_MIRA[2],
            "zona_morta_graus_s": calibrar.TREMOR[2], "gatilho": None,
            "inverter_horizontal": False, "inverter_vertical": False}


@functools.lru_cache(maxsize=1)
def _pecas_do_mapa() -> dict[str, Any]:
    return dict(calibrar._pecas())


def _numero(valor: Any) -> str:
    ok = isinstance(valor, (int, float)) and not isinstance(valor, bool)
    return str(round(valor)) if ok else str(calibrar.SEM_LEITURA)


def _o_segurar(b: dict[str, Any]) -> str:
    if "gatilho" not in b:
        return str(calibrar.SEM_LEITURA)
    gatilho = b["gatilho"]
    if gatilho is None and b.get("mesmo_parado") is True:
        return str(calibrar.ROTULO_MESMO_PARADO)
    if gatilho is None:
        return str(calibrar.ROTULO_SEMPRE)
    if gatilho in calibrar.REMAPEAVEIS:
        return str(calibrar.nome_do_botao(gatilho, _pecas_do_mapa()))
    return str(calibrar.SEM_LEITURA)


def resumo_da_mira(bloco: Any) -> str | None:
    if not isinstance(bloco, dict) or not any(k in bloco for k in CHAVES_DOS_AJUSTES):
        return None
    eixos = [(rotulo, _numero(bloco.get(chave)))
             for _gesto, rotulo, chave, _dica in calibrar.EIXOS_DA_MIRA]
    tremor = f"{_numero(bloco.get('zona_morta_graus_s'))} {calibrar.UNIDADE_DO_TREMOR}"
    segurar = _o_segurar(bloco)
    anda = ", ".join(f"{rotulo[0].lower()}{rotulo[1:]} {n}" for rotulo, n in eixos)
    partes = [f"{calibrar.ROTULO_SENSIBILIDADE}: {anda}",
              f"{calibrar.ROTULO_TREMOR}: {tremor}",
              f"{calibrar.ROTULO_SEGURAR}: {segurar}"]
    lados = [rotulo[0].lower() + rotulo[1:] for qual, rotulo, chave in calibrar.INVERTER
             if bloco.get(chave) is True]
    if lados:
        partes.append(f"{calibrar.ROTULO_INVERTER}: {', '.join(lados)}")
    return PONTO.join(partes)


SEM_DONO: tuple[str, ...] = ()


def _eixos_do_controle(entrada: dict[str, Any]) -> dict[str, Any]:
    lido = entrada.get("inputs")
    e: dict[str, Any] = lido if isinstance(lido, dict) else {}
    campos: dict[str, Any] = {}
    for familia, leitor, escala, grafia in SENSORES:
        valores = leitor(e)
        for i, eixo in enumerate("xyz"):
            valor = valores[i] if valores is not None else None
            chave = f"{familia}-{eixo}"
            neg, pos, cor = meias_da_barra(mesa_viva._barra_bipolar(valor, escala))
            campos[chave] = grafia(valor) if valor is not None else calibrar.SEM_LEITURA
            campos[f"{chave}-neg"] = neg
            campos[f"{chave}-pos"] = pos
            campos[f"{chave}-cor"] = cor
    return campos


CAMPO_DO_ZERO = "zero-estado"


def estado_do_zero(entrada: dict[str, Any]) -> str:
    zero = entrada.get("zero")
    estado = zero.get("estado") if isinstance(zero, dict) else None
    return str(estado) if estado in calibrar.ESTADOS_DO_ZERO else str(calibrar.ZERO_PARADO)


def passos_da_fita(estados: list[str]) -> dict[str, str]:
    if calibrar.ZERO_MEDINDO in estados:
        aceso = calibrar.ZERO_MEDINDO
    elif estados and all(e == calibrar.ZERO_PRONTO for e in estados):
        aceso = calibrar.ZERO_PRONTO
    else:
        aceso = calibrar.ZERO_PARADO
    return {f"passo-{estado}": "sim" if estado == aceso else ""
            for estado in (calibrar.ZERO_PARADO, calibrar.ZERO_MEDINDO, calibrar.ZERO_PRONTO)}


def _a_conta_ou_a_falha(mesa: list[dict[str, Any]], colunas: dict[str, dict[str, Any]]) -> str:
    mexeram = [f"P{item.get('jogador')}" for item in mesa
               if colunas.get(str(item.get("pref") or ""), {}).get(CAMPO_DO_ZERO)
               == calibrar.ZERO_MEXEU]
    if mexeram:
        return f"{', '.join(mexeram)}: {calibrar.O_QUE_FAZER_QUANDO_MEXEU}"
    return str(calibrar.contagem(len(mesa)))


@registrar(PAGINA)
def pacote(ctx: Contexto) -> dict[str, Any]:
    colunas: dict[str, dict[str, Any]] = {}
    for item in ctx.mesa:
        pref = str(item.get("pref") or "")
        if not pref:
            continue
        dele = ctx.por_uniq(str(item.get("uniq") or ""))
        colunas[pref] = _eixos_do_controle(dele)
        colunas[pref][CAMPO_DO_ZERO] = estado_do_zero(dele)
        colunas[pref].update(_campos_da_mira(dele))
    nomes = nomes_de_quem_joga()
    com_quem = [{**item, "quem": quem_joga_com_o_numero(
        nomes, str(item.get("uniq") or ""), item.get("jogador"))} for item in ctx.mesa]
    blocos = {BLOCO_DOS_CONTROLES: calibrar.controles(com_quem),
              BLOCO_DAS_MIRAS: calibrar.miras(com_quem)}
    return {
        "blocos": blocos,
        "quantos": _a_conta_ou_a_falha(com_quem, colunas),
        **passos_da_fita([colunas[p][CAMPO_DO_ZERO] for p in colunas]),
        "colunas": colunas,
        "cobertura": {"pintados": sum(len(v) for v in colunas.values()) + 1
                      + len(calibrar.PASSOS),
                      "sem_dono": len(SEM_DONO)},
        "sem_dono": {chave: "" for chave in SEM_DONO},
    }


def _pedir_a_mira(p: Any, uniq: str, **campo: Any) -> None:
    corpo = _corpo(p.mira_set_detalhado(uniq=uniq, **campo))
    if corpo is None:
        raise RuntimeError(
            "o Hefesto não confirmou a mira: ou ele parou, ou este controle se "
            "desligou")
    if corpo.get("status") != "ok":
        raise RuntimeError(MIRA_SEM_O_CONTROLE)


def _numero_do_deslizante(o: dict[str, Any], nome: str, faixa: tuple[int, int, int]) -> int | None:
    if (str(o.get("tipo") or "").lower() == "input"
            and str(o.get("evento") or "").lower() == "click"):
        return None
    cru = str(o.get("valor") or o.get("v") or "").strip()
    try:
        n = int(float(cru))
    except (TypeError, ValueError):
        raise ValueError(f"{nome}: o deslizante mandou {cru!r}, que não é um "
                         f"número") from None
    minimo, maximo, _ = faixa
    if not minimo <= n <= maximo:
        raise ValueError(f"{nome}: {n} está fora de {minimo}-{maximo}")
    return n


def _o_eixo(o: dict[str, Any], p: Any, nome: str, campo: str) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise ValueError(f"{nome}: o clique não disse em qual controle")
    n = _numero_do_deslizante(o, nome, calibrar.EIXO_DA_MIRA)
    if n is not None:
        _pedir_a_mira(p, uniq, **{campo: n})


@gesto(PAGINA, "mira-sensibilidade-h", grava="mira_set_detalhado")
def mira_sensibilidade_h(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _o_eixo(o, p, "mira-sensibilidade-h", "sensibilidade_h")


@gesto(PAGINA, "mira-sensibilidade-v", grava="mira_set_detalhado")
def mira_sensibilidade_v(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _o_eixo(o, p, "mira-sensibilidade-v", "sensibilidade_v")


@gesto(PAGINA, "mira-tremor", grava="mira_set_detalhado")
def mira_tremor(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise ValueError("mira-tremor: o clique não disse em qual controle")
    n = _numero_do_deslizante(o, "mira-tremor", calibrar.TREMOR)
    if n is not None:
        _pedir_a_mira(p, uniq, zona_morta_graus_s=float(n))


@gesto(PAGINA, "mira-segurar", grava="mira_set_detalhado")
def mira_segurar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    uniq = _uniq(o)
    if not uniq:
        raise ValueError("mira-segurar: o clique não disse em qual controle")
    if str(o.get("evento") or "").lower() == "click":
        return {"armou": True}
    escolha = str(o.get("valor") or "").strip()
    if escolha in (calibrar.SEMPRE, calibrar.MESMO_PARADO):
        _pedir_a_mira(p, uniq, gatilho="", mesmo_parado=escolha == calibrar.MESMO_PARADO)
        return None
    if escolha not in calibrar.REMAPEAVEIS:
        raise ValueError(f"mira-segurar: {escolha!r} não é um botão da lista")
    _pedir_a_mira(p, uniq, gatilho=escolha, mesmo_parado=False)
    return None


@gesto(PAGINA, "mira-inverter", grava="mira_set_detalhado")
def mira_inverter(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise ValueError("mira-inverter: o clique não disse em qual controle")
    qual = str(o.get("inverter") or "")
    chave = next((c for q, _r, c in calibrar.INVERTER if q == qual), None)
    if chave is None:
        raise ValueError(f"mira-inverter: não conheço o lado {qual!r} — a página "
                         f"manda 'lado' ou 'cima-baixo'")
    bloco = ctx.por_uniq(uniq).get("mira")
    agora = bloco.get(chave) if isinstance(bloco, dict) else None
    if not isinstance(agora, bool):
        raise RuntimeError(SEM_LEITURA_DA_MIRA)
    _pedir_a_mira(p, uniq, **{chave: not agora})


@gesto(PAGINA, "calibrar-comecar", grava="motion.calibrate")
def calibrar_comecar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniqs = [str(item.get("uniq") or "") for item in ctx.mesa]
    uniqs = [u for u in uniqs if u]
    if not uniqs:
        raise ValueError("calibrar-comecar: nenhum controle conectado para medir")
    for uniq in uniqs:
        resposta = p.resultado("motion.calibrate", uniq=uniq)
        if not isinstance(resposta, dict) or resposta.get("status") != calibrar.ZERO_MEDINDO:
            raise RuntimeError(
                "a medida não começou: ou o Hefesto parou, ou este controle se desligou")
