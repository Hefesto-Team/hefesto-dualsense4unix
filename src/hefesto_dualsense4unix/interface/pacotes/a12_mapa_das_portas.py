#!/usr/bin/env python3
from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee
from hefesto_dualsense4unix.interface import arranjo_desta_maquina

from . import Contexto, gesto

PAGINA = "mapa-das-portas.html"

PISO_DA_ABA = 6

DIRETO = "direto"


def _a_entrada(o: dict[str, Any]) -> str:
    numero = str(o.get("entrada") or "").strip()
    if not numero:
        raise ValueError("o clique não disse qual entrada")
    return numero


def _a_mesa_de(ctx: Contexto | None) -> dict[str, Any]:
    mesa = list(ctx.mesa) if ctx is not None else []
    return {"os_controles": lambda: mesa}


def _gravou(recibo: Any, ctx: Contexto | None = None) -> dict[str, Any]:
    if not getattr(recibo, "gravou", False):
        raise RuntimeError(f"não gravei no mapa desta máquina ({recibo.motivo})")
    _o_rascunho_da_08_caducou()
    try:
        dado = arranjo_desta_maquina.depois_de_gravar(**_a_mesa_de(ctx))
    except Exception as erro:
        return arranjo_desta_maquina.a_leitura_falhou(erro)
    return {} if dado is None else {arranjo_desta_maquina.CHAVE_DEPOIS_DE_GRAVAR: dado}


def _o_rascunho_da_08_caducou() -> None:
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    a08_conexoes.esquecer_o_rascunho_do_mapa()


@gesto(PAGINA, "entrada-o-que-tem", grava="declarar_a_ligacao")
def entrada_o_que_tem(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    liga = str(o.get("liga") or "")
    if liga != DIRETO and liga not in ee.LIGACOES_DECLARAVEIS:
        raise ValueError(f"o clique não disse o que tem na entrada ({liga!r})")
    return _gravou(ee.declarar_a_ligacao(_a_entrada(o), None if liga == DIRETO else liga), ctx)


@gesto(PAGINA, "entrada-extensor", grava="declarar_o_extensor")
def entrada_extensor(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    ligado = str(o.get("ligado") or "").lower()
    if ligado not in ("true", "false"):
        raise ValueError("o clique não disse se o extensor liga ou desliga")
    return _gravou(ee.declarar_o_extensor(_a_entrada(o), ligado == "true"), ctx)


@gesto(PAGINA, "entrada-lugar", grava="declarar_o_lugar_da_entrada")
def entrada_lugar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    if str(o.get("evento") or "") == "click":
        return {"armou": True}
    face = str(o.get("valor") or "").strip()
    if not face:
        return None
    return _gravou(ee.declarar_o_lugar_da_entrada(_a_entrada(o), face), ctx)


def _o_modelo(o: dict[str, Any]) -> str:
    modelo = str(o.get("modelo") or "").strip()
    if not modelo:
        raise ValueError("o clique não disse qual aparelho")
    return modelo


@gesto(PAGINA, "aparelho-tipo", grava="declarar_o_aparelho")
def aparelho_tipo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    if str(o.get("evento") or "") == "click":
        return {"armou": True}
    tipo = str(o.get("tipodito") or o.get("valor") or "")
    return _gravou(ee.declarar_o_aparelho(_o_modelo(o), tipo=tipo), ctx)


@gesto(PAGINA, "aparelho-nome", grava="declarar_o_aparelho")
def aparelho_nome(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    if str(o.get("evento") or "") == "click":
        return {"armou": True}
    return _gravou(ee.declarar_o_aparelho(_o_modelo(o), apelido=str(o.get("valor") or "")), ctx)


@gesto(PAGINA, "voltar-ao-automatico", grava="voltar_ao_automatico")
def voltar_ao_automatico(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    modelo = str(o.get("modelo") or "").strip() or None
    entrada = str(o.get("entrada") or "").strip() or None
    return _gravou(ee.voltar_ao_automatico(numero=entrada, modelo=modelo), ctx)


@gesto(PAGINA, "entrada-velocidade", grava="declarar_a_velocidade")
def entrada_velocidade(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    try:
        usb = int(str(o.get("usb") or ""))
    except ValueError:
        raise ValueError("o clique não disse a velocidade") from None
    return _gravou(ee.declarar_a_velocidade(_a_entrada(o), usb), ctx)


@gesto(PAGINA, "entrada-nome", grava="dar_nome_a_entrada")
def entrada_nome(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    if str(o.get("evento") or "") == "click":
        return {"armou": True}
    return _gravou(ee.dar_nome_a_entrada(_a_entrada(o), str(o.get("valor") or "")), ctx)


@gesto(PAGINA, "entrada-trocar", grava="trocar_as_entradas")
def entrada_trocar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    if str(o.get("evento") or "") == "click":
        return {"armou": True}
    outra = str(o.get("valor") or "").strip()
    if not outra:
        return None
    return _gravou(ee.trocar_as_entradas(_a_entrada(o), outra), ctx)


@gesto(PAGINA, "entrada-ensinar", grava="ensinar_a_entrada")
def entrada_ensinar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    caminho = str(o.get("caminho") or "").strip()
    if not caminho:
        raise ValueError("o clique não disse qual aparelho")
    return _gravou(ee.ensinar_a_entrada(_a_entrada(o), caminho), ctx)


@gesto(PAGINA, "reexaminar")
def reexaminar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    try:
        dado = arranjo_desta_maquina.reexaminar(**_a_mesa_de(ctx))
    except Exception as erro:
        return arranjo_desta_maquina.a_leitura_falhou(erro)
    if dado is None:
        raise RuntimeError("não li o mapa deste computador de novo")
    return {arranjo_desta_maquina.CHAVE_DA_ENTREGA: dado}


PONTE: set[str] = set()
METODOS: set[str] = set()
