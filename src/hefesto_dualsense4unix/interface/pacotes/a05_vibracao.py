#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import functools
import sys
import threading
from time import monotonic as _monotonic
from time import sleep as _dormir
from typing import Any

from hefesto_dualsense4unix.app.ipc_bridge import erro_sem_resposta
from hefesto_dualsense4unix.app.telas import vibracao as _tela
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar
from hefesto_dualsense4unix.core.rumble import vale_o_padrao
from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao as _padroes
from hefesto_dualsense4unix.interface import a_chegada as _a_chegada
from hefesto_dualsense4unix.interface.monta import MODO_AUTOMATICO, partes_do_modelo
from hefesto_dualsense4unix.profiles import formas_de_haptica as _formas
from hefesto_dualsense4unix.profiles import sem_efeito as _sem_efeito

from . import LUGAR_VAZIO, Contexto, fios, registrar
from . import perfil as _perfil
from .nome_do_jogador import nomes_dos_donos, o_nome_de

SEM_DONO: dict[str, str] = {}


def _plastico_do_item(controle: dict[str, Any]) -> str:
    slug = str(controle.get("cor") or "")
    if not slug:
        return ""
    try:
        import monta

        return str(monta.cor_da_zona(slug))
    except (Exception, SystemExit):
        return ""


def teto_da_barra() -> int:
    from hefesto_dualsense4unix.profiles.schema import RUMBLE_CUSTOM_MULT_MAX

    return round(RUMBLE_CUSTOM_MULT_MAX * 100)


def _escolha_da_lista(overrides: dict[str, Any], uniq: str, campo: str,
                      lista: tuple[str, ...], estilo: object) -> str:
    dele = overrides.get(_chave_no_perfil(uniq)) or overrides.get(uniq) or {}
    seu = dele.get("rumble") if isinstance(dele, dict) else None
    valor = seu.get(campo) if isinstance(seu, dict) else None
    return _formas.escolha_que_vale(valor, estilo, lista)


def _chave_no_perfil(uniq: str) -> str:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    return norm_mac(str(uniq or "").strip()) or ""


def _haptica_do_controle(state: dict[str, Any], uniq: str) -> tuple[int, bool]:
    padrao = state.get("haptica_pct_padrao")
    if not isinstance(padrao, int) or isinstance(padrao, bool):
        from hefesto_dualsense4unix.profiles.schema import HAPTICA_PCT_PADRAO

        padrao = HAPTICA_PCT_PADRAO
    chave = _chave_no_perfil(uniq)
    for c in state.get("controllers") or ():
        if not isinstance(c, dict):
            continue
        dele = str(c.get("uniq") or "")
        if not dele or (dele != uniq and _chave_no_perfil(dele) != chave):
            continue
        valor = c.get("haptica_pct")
        pct = (int(valor) if isinstance(valor, int) and not isinstance(valor, bool)
               else int(padrao))
        return pct, c.get("haptica_alcanca") is not False
    return int(padrao), True


def _haptica_no_ar(state: dict[str, Any], uniq: str) -> bool:
    chave = _chave_no_perfil(uniq)
    for c in state.get("controllers") or ():
        if not isinstance(c, dict):
            continue
        dele = str(c.get("uniq") or "")
        if dele and (dele == uniq or _chave_no_perfil(dele) == chave):
            return c.get("haptica_no_ar") is True
    return False


def _perfil_ativo(ctx: Contexto) -> dict[str, Any]:
    return _perfil.ativo_que_vale(_perfil.nome_do_ativo(getattr(ctx, "state", None)))


def _ressalva_da_mesa(perfil: dict[str, Any], mesa: list[dict[str, Any]]) -> str:
    from hefesto_dualsense4unix.profiles.manager import peca_com_forca_propria

    if str((perfil.get("rumble") or {}).get("policy") or "") != "auto":
        return ""
    dos_controles = perfil.get("controllers")
    if not isinstance(dos_controles, dict):
        return ""
    quantos = 0
    for c in mesa:
        uniq = str(c.get("uniq") or "")
        if not uniq:
            continue
        dele = dos_controles.get(_chave_no_perfil(uniq)) or dos_controles.get(uniq) or {}
        if isinstance(dele, dict) and peca_com_forca_propria(dele.get("rumble")):
            quantos += 1
    if not quantos:
        return ""
    return (f"a força geral está no automático, e por isso a força própria de "
            f"{quantos} controle(s) fica guardada sem chegar ao motor. Escolha "
            f"Economia, Padrão ou Máximo e as forças voltam a valer.")


def _quanto_multiplica(pct: dict[str, Any], barra: int | None) -> str:
    if not pct.get("sabe") or barra is None:
        return ""
    degrau = float(str(pct.get("n", "")).rstrip("%") or 0)
    efetivo = degrau * int(barra) / 100.0
    def _n(v: float) -> str:
        return f"{v:.0f}" if abs(v - round(v)) < 0.05 else f"{v:.1f}"
    return (f"Este motor a {barra}%, força {_n(degrau)}% — sai "
            f"{_n(efetivo)}% do que o jogo pedir.")


PALAVRA_DO_PADRAO = "Padrão"

PALAVRA_DO_ZERO = "Desligado"

FRASE_DO_PADRAO = (
    "Padrão: o sinal chega como o jogo mandou. Escolha Economia ou Máximo para ajustar.")


def _texto_da_barra(valor: int, padrao: bool) -> str:
    if padrao:
        return PALAVRA_DO_PADRAO
    return PALAVRA_DO_ZERO if int(valor) <= 0 else str(valor)


def _barras_dos_motores(state: dict[str, Any], uniq: str) -> dict[str, int]:
    padrao = state.get("rumble_motor_pct_padrao")
    if not isinstance(padrao, int) or isinstance(padrao, bool):
        from hefesto_dualsense4unix.profiles.schema import MOTOR_PCT_PADRAO

        padrao = MOTOR_PCT_PADRAO
    mapa = state.get("rumble_motores")
    dele = {}
    if isinstance(mapa, dict):
        achado = mapa.get(_chave_no_perfil(uniq)) or mapa.get(uniq) or {}
        if isinstance(achado, dict):
            dele = achado
    fora: dict[str, int] = {}
    for lado, motor in _tela.LADO_PARA_MOTOR.items():
        valor = dele.get(_tela.MOTOR_PARA_BARRA[motor])
        fora[lado] = (int(valor)
                      if isinstance(valor, int) and not isinstance(valor, bool)
                      else int(padrao))
    return fora


def _forca_propria(overrides: dict[str, Any], uniq: str) -> tuple[str, Any] | None:
    dele = overrides.get(_chave_no_perfil(uniq)) or overrides.get(uniq) or {}
    seu = dele.get("rumble") if isinstance(dele, dict) else None
    if isinstance(seu, dict) and seu.get("policy"):
        return str(seu["policy"]), seu.get("custom_mult")
    return None


def _forca_em_vigor(overrides: dict[str, Any], uniq: str,
                    state: dict[str, Any]) -> tuple[str, Any, bool]:
    propria = _forca_propria(overrides, uniq)
    if propria is not None:
        politica, custom = propria
        return politica, custom, True
    return (str(state.get("rumble_policy") or ""),
            state.get("rumble_mult_applied"), False)


def _pct_da_coluna(policy: str, custom: Any) -> dict[str, str]:
    pedido = _tela._pedido_da_politica(
        {"rumble_policy": policy, "rumble_mult_applied": custom})
    return _tela._barra(
        None if pedido is None else round(pedido * 100),
        teto_da_barra(),
        sufixo="%",
    )


CHEGADAS = ("haptica", "motores")


@registrar("05-vibracao.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    import mesa_viva


    mesa = [dict(c, plastico=_plastico_do_item(c)) for c in ctx.mesa]
    bruto = _tela.pacote_da_mesa(ctx.state, mesa, ctx.conectados,
                                 contagem=mesa_viva.texto_da_contagem(ctx.mesa))
    modelo_por_uniq = {
        str(c.get("uniq") or ""): str(c.get("cor") or "") for c in ctx.mesa
    }
    colunas: dict[str, dict[str, Any]] = {}
    nomes_do_usuario = nomes_dos_donos()
    da_mesa = {str(c.get("uniq") or ""): c for c in ctx.mesa}
    perfil_ativo = _perfil_ativo(ctx)
    bloco_dos_controles = perfil_ativo.get("controllers")
    overrides = bloco_dos_controles if isinstance(bloco_dos_controles, dict) else {}
    for uniq, col in (bruto.get("colunas") or {}).items():
        politica, custom, _propria = _forca_em_vigor(overrides, uniq, ctx.state)
        pct = _pct_da_coluna(politica, custom)
        barras = _barras_dos_motores(ctx.state, uniq)
        padrao = vale_o_padrao(politica)
        identidade = _identidade_do_modelo(da_mesa.get(uniq), nomes_do_usuario,
                                           _sem_marcacao(col.get("identidade", "")))
        plano = {
            "identidade": identidade,
            "identidade-titulo": identidade,
            "plastico": str(col.get("plastico") or ""),
            "colorway": modelo_por_uniq.get(uniq, ""),
            "mult": str(pct.get("n", "—")).rstrip("%"),
            "mult-pos": (str(pct.get("n", "")).rstrip("%")
                         if pct.get("sabe") else ""),
            "forca-pct": str(pct.get("w", "")).rstrip("%"),
            "em-teste": "1" if uniq and uniq in em_teste() else "",
            "padrao": "1" if padrao else "",
        }
        for lado, m in (col.get("motores") or {}).items():
            plano[f"motor-{lado}"] = m.get("n", "—")
            plano[f"motor-{lado}-pct"] = str(m.get("w", "")).rstrip("%")
            plano[f"motor-{lado}-pedido"] = (
                f'O jogo pediu {m.get("n")} de 255 neste motor agora.'
                if m.get("sabe") else FRASE_DO_PADRAO if padrao
                else _quanto_multiplica(pct, barras.get(lado)))
            plano[f"barra-{lado}"] = str(barras[lado])
            plano[f"barra-{lado}-pct"] = _texto_da_barra(barras[lado], padrao)
            plano[f"lado-{lado}"] = "1" if barras[lado] > 0 else ""
        haptica, alcanca = _haptica_do_controle(ctx.state, uniq)
        plano["barra-h"] = str(haptica)
        plano["barra-h-pct"] = _texto_da_barra(haptica, padrao)
        plano["lado-h"] = "1" if haptica > 0 else ""
        plano["haptica-fora"] = "" if alcanca else "1"
        plano["haptica-no-ar"] = "1" if _haptica_no_ar(ctx.state, uniq) else ""
        plano["em-teste-h"] = "1" if uniq and uniq in em_teste_da_haptica() else ""
        for campo, dica, lista, textos in (
            (CAMPO_DO_EFEITO_HAPTICO, CAMPO_DA_DICA_DO_HAPTICO, _formas.ESCOLHAS, _formas.DICAS),
            (CAMPO_DO_EFEITO_IMERSAO, CAMPO_DA_DICA_DA_IMERSAO, _padroes.ESCOLHAS, _padroes.DICAS),
        ):
            escolha = _escolha_da_lista(
                overrides, uniq, CHAVE_DO_PERFIL[campo], lista, perfil_ativo.get("estilo"))
            plano[campo] = escolha
            plano[dica] = textos[escolha]
        if _a_pagina_diz_o_estilo():
            plano.update(_o_do_estilo_da_coluna(perfil_ativo, uniq, plano))
        entrada = ctx.por_uniq(uniq)
        for sufixo in CHEGADAS:
            plano.update(_a_chegada.campos_da_coluna(
                sufixo, _a_chegada.chegada(ctx.state, entrada, sufixo)))
        for lado, treme in (col.get("treme") or {}).items():
            plano[f"treme-{lado}"] = "1" if treme else ""
        colunas[uniq] = plano
    linhas_do_estado = _tela.textos_do_estado(ctx.state)
    ressalva = _ressalva_da_mesa(perfil_ativo, ctx.mesa)
    if ressalva:
        linhas_do_estado.append((_tela.ALERTA, ressalva))
    estado = _tela.html_do_estado(linhas_do_estado)
    modo = _monta().modo_na_tela(modo_da_vibracao_do_perfil(perfil_ativo), ABA_DO_MODO)
    vazio = _a_chegada.do_lugar_vazio(ctx.state, CHEGADAS)
    if _a_pagina_diz_o_estilo():
        estilo = perfil_ativo.get("estilo")
        vazio.update({
            CAMPO_DO_DO_ESTILO_IMERSAO: do_estilo_dos_motores(
                estilo, _lados_do_ritmo(perfil_ativo, ""))[0],
            CAMPO_DO_DO_ESTILO_HAPTICO: do_estilo_do_haptico(estilo)[0]})
    return {
        "colunas": colunas,
        "mesa": {},
        LUGAR_VAZIO: vazio,
        "blocos": {"#vib-estado": estado},
        GESTO_DO_MODO: modo,
        f"{GESTO_DO_MODO}-automatico": "sim" if modo == MODO_AUTOMATICO else "",
        **_monta().campo_da_extensao(GESTO_DO_MODO, ABA_DO_MODO, modo),
        "sem_dono": dict(SEM_DONO),
        "cobertura": {"pintados": sum(len(v) for v in colunas.values()),
                      "sem_dono": len(SEM_DONO)},
    }


def _identidade_do_modelo(item: dict[str, Any] | None, nomes: dict[str, str], pronta: str) -> str:
    quem = o_nome_de(nomes, (item or {}).get("uniq"))
    if not item or not quem:
        return pronta
    return " · ".join(partes_do_modelo(dict(item, dono=quem)))


def _sem_marcacao(texto: str) -> str:
    import re as _re

    sem_tags = _re.sub(r"<[^>]+>", "", texto)
    return _re.sub(r"\s*•\s*", " · ", sem_tags).strip()


from . import Batimento, coracao, gesto, largada  # noqa: E402

PAR_DE_TESTE = (160, 220)


_EM_TESTE: set[str] = set()


def em_teste() -> frozenset[str]:
    return frozenset(_EM_TESTE)


_EM_TESTE_DA_HAPTICA: set[str] = set()


def em_teste_da_haptica() -> frozenset[str]:
    return frozenset(_EM_TESTE_DA_HAPTICA)


def parar_o_teste_da_haptica(uniq: str | None = None) -> None:
    if uniq is None:
        _EM_TESTE_DA_HAPTICA.clear()
        _BATEU_A_HAPTICA_EM.clear()
        return
    _EM_TESTE_DA_HAPTICA.discard(uniq)
    _BATEU_A_HAPTICA_EM.pop(uniq, None)


def parar_o_teste(uniq: str | None = None) -> None:
    if uniq is None:
        for um in list(_REPIQUE_DO_PADRAO):
            _cortar_o_repique(um)
        _EM_TESTE.clear()
        _BATEU_EM.clear()
        _O_GESTO_MANDOU_O_PAR_EM.clear()
        return
    _cortar_o_repique(uniq)
    _EM_TESTE.discard(uniq)
    _BATEU_EM.pop(uniq, None)
    _O_GESTO_MANDOU_O_PAR_EM.pop(uniq, None)


_REPIQUE_DO_PADRAO: dict[str, tuple[threading.Event, threading.Thread]] = {}
_PONTOS_AO_VIVO: dict[str, tuple[int, int]] = {}


def _cortar_o_repique(uniq: str) -> None:
    repique = _REPIQUE_DO_PADRAO.pop(uniq, None)
    _PONTOS_AO_VIVO.pop(uniq, None)
    if repique is None:
        return
    fim, fio = repique
    fim.set()
    if fio is not threading.current_thread():
        fio.join()


def _repetir_o_padrao(ctx: Contexto, p: Any, uniq: str, padrao: str, motores: str) -> None:
    _calar_o_teste_da_haptica(p, uniq)
    parar_o_teste(uniq)
    fim = threading.Event()
    _PONTOS_AO_VIVO[uniq] = _pontos_das_barras(ctx, uniq)

    def enviar(esq: int, dir_: int) -> None:
        if fim.is_set():
            return
        ok, motivo = _resposta(p.rumble_set_checked(dir_, esq, uniq=uniq))
        if not ok:
            raise erro_sem_resposta(motivo)

    def esperar(segundos: float) -> None:
        fim.wait(segundos)

    def voltas() -> None:
        try:
            while not fim.is_set():
                esquerdo, direito = _PONTOS_AO_VIVO.get(uniq, (100, 100))
                _padroes.tocar(padrao, motores, enviar, esperar,
                               pontos_esquerdo=esquerdo, pontos_direito=direito)
        except Exception as erro:
            print(f"[vibração] o padrão em teste parou: {erro}", file=sys.stderr)

    fio = threading.Thread(target=voltas, name=mascarar(f"padrao-em-teste-{uniq}"), daemon=True)
    _REPIQUE_DO_PADRAO[uniq] = (fim, fio)
    _EM_TESTE.add(uniq)
    fios.registro_dos_fios.registrar(fio).start()


SEGUNDOS_ENTRE_BATIMENTOS = 1.0

_BATEU_EM: dict[str, float] = {}


@coracao
def _bater_o_coracao_do_teste(ctx: Contexto, p: Any) -> dict[str, Batimento]:
    batidas: dict[str, Batimento] = {}
    agora = _monotonic()
    for uniq in sorted(_EM_TESTE):
        if agora - _BATEU_EM.get(uniq, 0.0) < SEGUNDOS_ENTRE_BATIMENTOS:
            continue
        _BATEU_EM[uniq] = agora
        if not any(str(c.get("uniq") or "") == uniq for c in ctx.mesa):
            parar_o_teste(uniq)
            continue
        if uniq in _REPIQUE_DO_PADRAO:
            continue
        weak, strong = _par_das_barras(ctx, uniq)
        batidas[uniq] = functools.partial(_rebater_o_teste, p, uniq, weak, strong, agora)
    return batidas


def _rebater_o_teste(p: Any, uniq: str, weak: int, strong: int, lido_em: float) -> str:
    if uniq not in _EM_TESTE or _O_GESTO_MANDOU_O_PAR_EM.get(uniq, 0.0) > lido_em:
        return ""
    ok, motivo = _resposta(p.rumble_set_checked(weak, strong, uniq=uniq))
    return "" if ok else (motivo or "o serviço não respondeu ao rumble.set")


_O_GESTO_MANDOU_O_PAR_EM: dict[str, float] = {}

_BATEU_A_HAPTICA_EM: dict[str, float] = {}


@coracao
def _bater_o_coracao_da_haptica(ctx: Contexto, p: Any) -> dict[str, Batimento]:
    batidas: dict[str, Batimento] = {}
    agora = _monotonic()
    for uniq in sorted(_EM_TESTE_DA_HAPTICA):
        if agora - _BATEU_A_HAPTICA_EM.get(uniq, 0.0) < SEGUNDOS_ENTRE_BATIMENTOS:
            continue
        _BATEU_A_HAPTICA_EM[uniq] = agora
        if not any(str(c.get("uniq") or "") == uniq for c in ctx.mesa):
            parar_o_teste_da_haptica(uniq)
            continue
        batidas[uniq] = functools.partial(_rebater_a_haptica, p, uniq)
    return batidas


def _rebater_a_haptica(p: Any, uniq: str) -> str:
    if uniq not in _EM_TESTE_DA_HAPTICA:
        return ""
    ok, corpo = p.haptica_testar(uniq, True)
    if not ok:
        return "o serviço não respondeu ao haptica.testar"
    resposta = corpo if isinstance(corpo, dict) else {}
    if str(resposta.get("status") or "") != "ok":
        return str(resposta.get("motivo") or resposta.get("status") or "recusado")
    return ""


@largada
def _largar_o_teste_da_haptica(p: Any) -> None:
    for uniq in sorted(_EM_TESTE_DA_HAPTICA):
        _calar_o_teste_da_haptica(p, uniq)


def _calar_o_teste_da_haptica(p: Any, uniq: str) -> None:
    if uniq not in _EM_TESTE_DA_HAPTICA:
        return
    parar_o_teste_da_haptica(uniq)
    with contextlib.suppress(Exception):
        p.haptica_testar(uniq, False)


def _devolver_ao_jogo(p: Any, uniq: str) -> None:
    with contextlib.suppress(Exception):
        p.rumble_stop(uniq)
    with contextlib.suppress(Exception):
        p.rumble_passthrough(True, uniq)


@largada
def _largar_o_teste(p: Any) -> None:
    for uniq in sorted(_EM_TESTE):
        parar_o_teste(uniq)
        _devolver_ao_jogo(p, uniq)


def _reduzido_pela_barra(valor: int, pontos: int) -> int:
    return max(0, min(255, round(valor * int(pontos) / 100.0)))


def _par_das_barras(
    ctx: Contexto, uniq: str, *, acabou_de_gravar: tuple[str, int] | None = None
) -> tuple[int, int]:
    weak, strong = PAR_DE_TESTE
    perfil = _perfil_ativo(ctx).get("controllers")
    politica, _, _ = _forca_em_vigor(perfil if isinstance(perfil, dict) else {}, uniq, ctx.state)
    if vale_o_padrao(politica):
        return (weak, strong)
    barras = dict(_barras_dos_motores(ctx.state, uniq))
    if acabou_de_gravar is not None:
        lado, pontos = acabou_de_gravar
        if lado in barras:
            barras[lado] = pontos
    return (
        _reduzido_pela_barra(weak, barras["d"]),
        _reduzido_pela_barra(strong, barras["e"]),
    )


def _refrescar_o_teste(
    ctx: Contexto, p: Any, uniq: str, *,
    acabou_de_gravar: tuple[str, int] | None = None,
) -> None:
    if not uniq or uniq not in _EM_TESTE:
        return
    if not any(str(c.get("uniq") or "") == uniq for c in ctx.mesa):
        parar_o_teste(uniq)
        return
    if uniq in _REPIQUE_DO_PADRAO:
        esquerdo, direito = _pontos_das_barras(ctx, uniq)
        if acabou_de_gravar is not None and acabou_de_gravar[0] in ("e", "d"):
            lado, pontos = acabou_de_gravar
            esquerdo, direito = (pontos, direito) if lado == "e" else (esquerdo, pontos)
        _PONTOS_AO_VIVO[uniq] = (esquerdo, direito)
        _O_GESTO_MANDOU_O_PAR_EM[uniq] = _monotonic()
        return
    weak, strong = _par_das_barras(ctx, uniq, acabou_de_gravar=acabou_de_gravar)
    with contextlib.suppress(Exception):
        p.rumble_set_checked(weak, strong, uniq=uniq)
    _O_GESTO_MANDOU_O_PAR_EM[uniq] = _monotonic()


FRASE_DO_CONTROLE_QUE_SAIU = (
    "este controle se desligou. Espere ele voltar e clique de novo.")


def _uniq(o: dict[str, Any]) -> str:
    uniq = str(o.get("uniq") or "")
    if uniq:
        return uniq
    if str(o.get("controle") or ""):
        raise RuntimeError(FRASE_DO_CONTROLE_QUE_SAIU)
    return ""


def _resposta(r: Any) -> tuple[bool, str | None]:
    if isinstance(r, tuple):
        ok = bool(r[0]) if r else False
        motivo = r[1] if len(r) > 1 else None
        return ok, (str(motivo) if motivo else None)
    return bool(r), None


SEPARADOR_DA_FAIXA = " · "


FATO_DO_AJUSTE_GERAL = "voltou ao ajuste geral"

FRASE_DA_MESA_EM_AUTO = (
    "guardei esta força, mas não chega ao motor enquanto a força geral "
    "estiver no automático. Escolha Economia, Padrão ou Máximo e a força vale."
)

FRASE_DO_QUE_A_COLUNA_MOSTRA = (
    "esta coluna vai continuar mostrando %s: a sua escolha é igual à força "
    "geral."
)

FRASE_DO_AJUSTE_GERAL = FATO_DO_AJUSTE_GERAL + ", e esta coluna vai mostrar %s."


def _fator_no_motor(global_do_perfil: Any, policy: str | None,
                    custom: float | None) -> float | None:
    from hefesto_dualsense4unix.profiles.manager import fator_da_unidade

    return fator_da_unidade(
        policy, getattr(global_do_perfil, "policy", None),
        custom, getattr(global_do_perfil, "custom_mult", None))


def _aplicar_a_forca(ctx: Contexto, p: Any, uniq: str,
                     policy: str, custom: float | None = None
                     ) -> dict[str, Any] | None:
    global_do_perfil, depois, _mudou = _gravar_a_forca(ctx, p, uniq, policy, custom)
    _refrescar_o_teste(ctx, p, uniq)
    mostra, _, _ = _forca_em_vigor(depois, uniq, ctx.state)
    if mostra != policy:
        modelo = (FRASE_DO_AJUSTE_GERAL if policy == "auto"
                  else FRASE_DO_QUE_A_COLUNA_MOSTRA)
        return {"recado": _na_faixa(ctx, uniq,
                                    modelo % _nome_do_degrau(mostra))}
    if _fator_no_motor(global_do_perfil, policy, custom) is None:
        return {"recado": _na_faixa(ctx, uniq, FRASE_DA_MESA_EM_AUTO)}
    return None


def _na_faixa(ctx: Contexto, uniq: str, frase: str) -> str:
    chave = _chave_no_perfil(uniq)
    for c in ctx.mesa:
        dele = str(c.get("uniq") or "")
        if dele != uniq and _chave_no_perfil(dele) != chave:
            continue
        jogador = c.get("jogador")
        if isinstance(jogador, int) and not isinstance(jogador, bool):
            return f"P{jogador}{SEPARADOR_DA_FAIXA}{frase}"
        break
    return frase


def _nome_do_degrau(chave: str) -> str:
    from hefesto_dualsense4unix.app.actions.rumble_actions import (
        ROTULOS_DO_ORCAMENTO,
    )

    if chave == "custom":
        return "o que a barra Personalizado marca"
    return ROTULOS_DO_ORCAMENTO.get(chave) or "o degrau da força geral"


def _como_a_tela_le(mapa: Any) -> dict[str, Any]:
    if not isinstance(mapa, dict):
        return {}
    fora: dict[str, Any] = {}
    for chave, valor in mapa.items():
        despejar = getattr(valor, "model_dump", None)
        fora[str(chave)] = despejar() if callable(despejar) else (valor or {})
    return fora


def _gravar_a_forca(ctx: Contexto, p: Any, uniq: str, policy: str | None,
                    custom: float | None = None
                    ) -> tuple[Any, dict[str, Any], bool]:
    from hefesto_dualsense4unix.app.draft_config import DraftConfig, RumbleDraft

    nome = _perfil.nome_do_ativo(getattr(ctx, "state", None)).strip()
    chave = _chave_no_perfil(uniq)
    if not chave:
        raise RuntimeError(
            "este controle não tem um endereço fixo, e sem ele o perfil não "
            "sabe guardar a força só dele — amanhã a força cairia em outro "
            "aparelho.")

    loader = _perfil._com_o_src()
    if nome:
        try:
            loader.load_profile(nome)
        except Exception as erro:
            raise RuntimeError(f"não consegui ler o perfil {nome!r}: {erro}") from erro

    resultado: dict[str, Any] = {}

    def _com_a_forca(prof: Any) -> Any:
        draft = DraftConfig.from_profile(prof)
        resultado["global"] = draft.rumble
        try:
            pedido = RumbleDraft.model_validate(
                {**draft.rumble.model_dump(), "policy": policy, "custom_mult": custom})
            novo = draft.with_controller_rumble(chave, pedido)
            if novo.source_controllers == draft.source_controllers:
                resultado["depois"] = _como_a_tela_le(draft.source_controllers)
                resultado["mudou"] = False
                return None
            resultado["depois"] = _como_a_tela_le(novo.source_controllers)
            resultado["mudou"] = True
            return novo.to_profile(prof.name, priority=prof.priority)
        except Exception as erro:
            raise RuntimeError(
                f"o produto recusou essa força para este controle: {erro}") from erro

    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    gravar_pelo_gesto("vibracao", nome, _com_a_forca, uniq=chave, origem="interface-nova")
    if resultado["mudou"]:
        _perfil.reaplicar(nome, ctx, p)
    return resultado["global"], resultado["depois"], resultado["mudou"]


@gesto("05-vibracao.html", "intensidade", grava="_gravar_a_forca")
def intensidade(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    uniq = _uniq(o)
    if not uniq:
        raise RuntimeError(
            "Use a barra dentro da coluna do controle que você quer mudar.")
    bruto = str(o.get("valor") or "").strip()
    if not bruto:
        raise RuntimeError(
            "Arraste o cursor da barra, em vez de clicar no número ao lado.")
    try:
        pontos = round(float(bruto))
    except ValueError as erro:
        raise RuntimeError(
            f"a barra mandou {bruto!r}, que não é um número de porcentagem"
        ) from erro
    return _aplicar_a_forca(ctx, p, uniq, "custom", custom=pontos / 100)


@gesto("05-vibracao.html", "motor", grava="rumble_motores_set")
def motor(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise RuntimeError(
            "Use a barra dentro da coluna do controle que você quer mudar.")
    lado = str(o.get("lado") or "")
    motor_do_lado = _tela.LADO_PARA_MOTOR.get(lado)
    if not motor_do_lado:
        raise RuntimeError(
            "Use a barra do motor esquerdo ou a do direito.")
    bruto = str(o.get("valor") or "").strip()
    if not bruto:
        raise RuntimeError(
            "Arraste o cursor da barra, em vez de clicar no número ao lado.")
    try:
        pontos = round(float(bruto))
    except ValueError as erro:
        raise RuntimeError(
            f"a barra mandou {bruto!r}, que não é um número de porcentagem"
        ) from erro
    campo = _tela.MOTOR_PARA_BARRA[motor_do_lado]
    ok, corpo = p.rumble_motores_set(**{campo: pontos}, uniq=uniq)
    if not ok:
        raise erro_sem_resposta()
    resposta = corpo if isinstance(corpo, dict) else {}
    if str(resposta.get("status") or "") != "ok":
        raise RuntimeError(
            str(resposta.get("motivo")
                or "o Hefesto não gravou esta barra. Tente de novo."))
    _refrescar_o_teste(ctx, p, uniq, acabou_de_gravar=(lado, pontos))


BARRA_CHEIA = 100

CAMPO_DA_HAPTICA = "haptica_pct"

GESTO_DO_EFEITO_HAPTICO = "efeito-haptico"
GESTO_DO_EFEITO_IMERSAO = "efeito-imersao"
CAMPO_DO_EFEITO_HAPTICO = "haptico-escolha"
CAMPO_DO_EFEITO_IMERSAO = "imersao-escolha"
CAMPO_DA_DICA_DO_HAPTICO = "haptico-dica"
CAMPO_DA_DICA_DA_IMERSAO = "imersao-dica"
CHAVE_DO_PERFIL = {
    CAMPO_DO_EFEITO_HAPTICO: "efeito_haptico",
    CAMPO_DO_EFEITO_IMERSAO: "efeito_imersao",
}
CAMPO_DO_DO_ESTILO_HAPTICO = "haptico-do-estilo"
CAMPO_DO_DO_ESTILO_IMERSAO = "imersao-do-estilo"
ROTULO_DO_DO_ESTILO = "Do estilo"
NOME_DO_GATILHO = {_padroes.ESQUERDO: "L2", _padroes.DIREITO: "R2"}


def do_estilo_dos_motores(estilo: object, lados_do_ritmo: tuple[str, ...] = ()) -> tuple[str, str]:
    if not _formas.tem_estilo(estilo):
        return ROTULO_DO_DO_ESTILO, _padroes.DICAS[_padroes.DO_ESTILO]
    padrao = _padroes.padrao_no_gatilho(_padroes.DO_ESTILO, estilo)
    lados = _padroes.lados_do_padrao(padrao, estilo, lados_do_ritmo)
    if padrao is None or not lados:
        return f"{ROTULO_DO_DO_ESTILO} · nenhum", "Este estilo não pede padrão"
    nome = _padroes.ROTULOS[padrao]
    if padrao in _padroes.DO_LADO_DO_SOM:
        return (f"{ROTULO_DO_DO_ESTILO} · {nome}",
                f"{nome} no gatilho do lado do golpe; os motores ficam quietos")
    onde = " e ".join(NOME_DO_GATILHO[lado] for lado in lados)
    quando = "ao soltar" if _padroes.toca_na_soltura(padrao, estilo) else "ao apertar"
    return (f"{ROTULO_DO_DO_ESTILO} · {nome} no {onde}",
            f"{nome} no gatilho {onde}, {quando}; os motores ficam quietos")


_ENDERECOS_DA_PAGINA: frozenset[str] | None = None


def _a_pagina_diz_o_estilo() -> bool:
    global _ENDERECOS_DA_PAGINA
    if _ENDERECOS_DA_PAGINA is None:
        import re

        from hefesto_dualsense4unix.interface import onde

        try:
            doc = onde.pagina("05-vibracao.html", publicado=True).read_text(encoding="utf-8")
        except OSError:
            doc = ""
        _ENDERECOS_DA_PAGINA = frozenset(re.findall(r'data-campo="([^"]+)"', doc))
    return CAMPO_DO_DO_ESTILO_IMERSAO in _ENDERECOS_DA_PAGINA


def _lados_do_ritmo(perfil: dict[str, Any], uniq: str) -> tuple[str, ...]:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import lados_do_ritmo_no_perfil

    try:
        return lados_do_ritmo_no_perfil(perfil, uniq)
    except Exception:
        return ()


def _o_do_estilo_da_coluna(
    perfil: dict[str, Any], uniq: str, plano: dict[str, Any]
) -> dict[str, str]:
    estilo = perfil.get("estilo")
    motores = do_estilo_dos_motores(estilo, _lados_do_ritmo(perfil, uniq))
    haptico = do_estilo_do_haptico(estilo)
    fora = {CAMPO_DO_DO_ESTILO_IMERSAO: motores[0], CAMPO_DO_DO_ESTILO_HAPTICO: haptico[0]}
    if plano.get(CAMPO_DO_EFEITO_IMERSAO) == _padroes.DO_ESTILO:
        fora[CAMPO_DA_DICA_DA_IMERSAO] = motores[1]
    if plano.get(CAMPO_DO_EFEITO_HAPTICO) == _formas.DO_ESTILO:
        fora[CAMPO_DA_DICA_DO_HAPTICO] = haptico[1]
    return fora


def do_estilo_do_haptico(estilo: object) -> tuple[str, str]:
    if not _formas.tem_estilo(estilo):
        return ROTULO_DO_DO_ESTILO, _formas.DICAS[_formas.DO_ESTILO]
    nome = _formas.ROTULOS[_formas.forma_do_estilo(estilo)]
    return f"{ROTULO_DO_DO_ESTILO} · {nome}", f"A forma {nome} do toque háptico"


@gesto("05-vibracao.html", "lado", grava="rumble_motores_set")
def lado(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise RuntimeError(
            "Use o interruptor dentro da coluna do controle que você quer mudar.")
    sigla = str(o.get("lado") or "")
    motor_do_lado = _tela.LADO_PARA_MOTOR.get(sigla)
    if not motor_do_lado:
        raise RuntimeError(
            "Use o interruptor do motor esquerdo ou o do direito.")
    barras = _barras_dos_motores(ctx.state, uniq)
    campo = _tela.MOTOR_PARA_BARRA[motor_do_lado]
    pontos = 0 if barras.get(sigla, 0) > 0 else BARRA_CHEIA
    ok, corpo = p.rumble_motores_set(**{campo: pontos}, uniq=uniq)
    if not ok:
        raise erro_sem_resposta()
    resposta = corpo if isinstance(corpo, dict) else {}
    if str(resposta.get("status") or "") != "ok":
        raise RuntimeError(
            str(resposta.get("motivo")
                or "o Hefesto não gravou esta barra. Tente de novo."))
    _refrescar_o_teste(ctx, p, uniq, acabou_de_gravar=(sigla, pontos))


@gesto("05-vibracao.html", "haptica", grava="rumble_motores_set")
def haptica(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise RuntimeError(
            "Use a barra dentro da coluna do controle que você quer mudar.")
    bruto = str(o.get("valor") or "").strip()
    if bruto:
        try:
            pontos = round(float(bruto))
        except ValueError as erro:
            raise RuntimeError(
                f"a barra mandou {bruto!r}, que não é um número de porcentagem"
            ) from erro
    else:
        atual, _alcanca = _haptica_do_controle(ctx.state, uniq)
        padrao = ctx.state.get("haptica_pct_padrao")
        if not isinstance(padrao, int) or isinstance(padrao, bool):
            from hefesto_dualsense4unix.profiles.schema import HAPTICA_PCT_PADRAO

            padrao = HAPTICA_PCT_PADRAO
        pontos = 0 if atual > 0 else int(padrao)
    ok, corpo = p.rumble_motores_set(**{CAMPO_DA_HAPTICA: pontos}, uniq=uniq)
    if not ok:
        raise erro_sem_resposta()
    resposta = corpo if isinstance(corpo, dict) else {}
    if str(resposta.get("status") or "") != "ok":
        raise RuntimeError(
            str(resposta.get("motivo")
                or "o Hefesto não gravou esta barra. Tente de novo."))
    if uniq in _EM_TESTE_DA_HAPTICA:
        with contextlib.suppress(Exception):
            p.haptica_testar(uniq, True)


def _gravar_a_escolha(o: dict[str, Any], p: Any, campo: str, lista: tuple[str, ...]) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise RuntimeError(
            "Use a lista dentro da coluna do controle que você quer mudar.")
    valor = str(_sem_efeito.do_clique(str(o.get("valor") or "").strip()))
    if valor not in lista:
        raise RuntimeError("Escolha uma das opções da lista.")
    ok, corpo = p.rumble_motores_set(**{campo: valor}, uniq=uniq)
    if not ok:
        raise erro_sem_resposta()
    resposta = corpo if isinstance(corpo, dict) else {}
    if str(resposta.get("status") or "") != "ok":
        raise RuntimeError(
            str(resposta.get("motivo")
                or "o Hefesto recusou esta escolha. Tente de novo."))


@gesto("05-vibracao.html", GESTO_DO_EFEITO_HAPTICO, grava="rumble_motores_set")
def efeito_haptico(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _gravar_a_escolha(o, p, "efeito_haptico", _formas.ESCOLHAS)
    _tocar_a_forma_uma_vez(p, _uniq(o))


@gesto("05-vibracao.html", GESTO_DO_EFEITO_IMERSAO, grava="rumble_motores_set")
def efeito_imersao(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _gravar_a_escolha(o, p, "efeito_imersao", _padroes.ESCOLHAS)
    uniq = _uniq(o)
    valor = str(_sem_efeito.do_clique(str(o.get("valor") or "").strip()))
    if valor == _padroes.DO_ESTILO and _a_pagina_diz_o_estilo():
        _provar_o_do_estilo(p, uniq)
        return
    padrao = _padroes.padrao_que_vale(valor, _perfil_ativo(ctx).get("estilo"))
    if padrao in _padroes.PADROES:
        _padrao_neste_controle(ctx, p, uniq, padrao, _padroes.AMBOS)


def _provar_o_do_estilo(p: Any, uniq: str) -> None:
    _calar_o_teste_da_haptica(p, uniq)
    if uniq in _EM_TESTE:
        parar_o_teste(uniq)
        _devolver_ao_jogo(p, uniq)
    p.rumble_padrao_provar(uniq)


SEGUNDOS_DA_FORMA_UNICA = 1.0


def _tocar_a_forma_uma_vez(p: Any, uniq: str) -> None:
    if uniq in _EM_TESTE:
        parar_o_teste(uniq)
        _devolver_ao_jogo(p, uniq)
    parar_o_teste_da_haptica(uniq)
    ok, corpo = p.haptica_testar(uniq, True)
    resposta = corpo if isinstance(corpo, dict) else {}
    if not ok or str(resposta.get("status") or "") != "ok":
        return
    try:
        _segurar(SEGUNDOS_DA_FORMA_UNICA)
    finally:
        p.haptica_testar(uniq, False)


def _a_escolha_dos_motores(ctx: Contexto, uniq: str) -> str:
    ativo = _perfil_ativo(ctx)
    perfil = ativo.get("controllers")
    return _escolha_da_lista(perfil if isinstance(perfil, dict) else {}, uniq,
                             "efeito_imersao", _padroes.ESCOLHAS, ativo.get("estilo"))


def _padrao_escolhido(ctx: Contexto, uniq: str) -> str:
    escolha = _a_escolha_dos_motores(ctx, uniq)
    return escolha if escolha in _padroes.PADROES else ""


@gesto("05-vibracao.html", "testar")
def testar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise RuntimeError(
            "Clique o botão dentro da coluna do controle que você quer sentir.")
    if _a_escolha_dos_motores(ctx, uniq) == _padroes.DO_ESTILO and _a_pagina_diz_o_estilo():
        _provar_o_do_estilo(p, uniq)
        return
    escolhido = _padrao_escolhido(ctx, uniq)
    if escolhido:
        _repetir_o_padrao(ctx, p, uniq, escolhido, _padroes.AMBOS)
        return
    _cortar_o_repique(uniq)
    _calar_o_teste_da_haptica(p, uniq)
    weak, strong = _par_das_barras(ctx, uniq)
    ok, motivo = _resposta(p.rumble_set_checked(weak, strong, uniq=uniq))
    if not ok:
        raise erro_sem_resposta(motivo)
    _EM_TESTE.add(uniq)


def _segurar(segundos: float) -> None:
    _dormir(segundos)


def _pontos_das_barras(ctx: Contexto, uniq: str) -> tuple[int, int]:
    perfil = _perfil_ativo(ctx).get("controllers")
    politica, _, _ = _forca_em_vigor(perfil if isinstance(perfil, dict) else {}, uniq, ctx.state)
    if vale_o_padrao(politica):
        return (100, 100)
    barras = _barras_dos_motores(ctx.state, uniq)
    return (barras["e"], barras["d"])


def _padrao_neste_controle(
    ctx: Contexto, p: Any, uniq: str, padrao: str, motores: str
) -> None:
    _calar_o_teste_da_haptica(p, uniq)
    parar_o_teste(uniq)
    esquerdo, direito = _pontos_das_barras(ctx, uniq)

    def enviar(esq: int, dir_: int) -> None:
        ok, motivo = _resposta(p.rumble_set_checked(dir_, esq, uniq=uniq))
        if not ok:
            raise erro_sem_resposta(motivo)

    try:
        _padroes.tocar(padrao, motores, enviar, _segurar,
                       pontos_esquerdo=esquerdo, pontos_direito=direito)
    finally:
        _devolver_ao_jogo(p, uniq)


@gesto("05-vibracao.html", "parar")
def parar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise RuntimeError(
            "Clique o botão dentro da coluna do controle que você quer sentir.")
    _cortar_o_repique(uniq)
    _calar_o_teste_da_haptica(p, uniq)
    ok, motivo = _resposta(p.rumble_stop_checked(uniq=uniq))
    if not ok:
        raise erro_sem_resposta(motivo)
    p.rumble_passthrough(True, uniq=uniq)
    parar_o_teste(uniq)
    if motivo:
        raise RuntimeError(motivo)


FRASE_SEM_HAPTICA_NESTE_CONTROLE = (
    "este controle não tem a háptica por áudio agora. Veja se ele é um "
    "DualSense e se o som do Hefesto está no ar, na aba Sistema.")


@gesto("05-vibracao.html", "testar-haptica")
def testar_haptica(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise RuntimeError(
            "Clique o botão dentro da coluna do controle que você quer sentir.")
    if uniq in _EM_TESTE:
        parar_o_teste(uniq)
        _devolver_ao_jogo(p, uniq)
    ok, corpo = p.haptica_testar(uniq, True)
    if not ok:
        raise erro_sem_resposta()
    resposta = corpo if isinstance(corpo, dict) else {}
    if str(resposta.get("status") or "") != "ok":
        raise RuntimeError(str(resposta.get("motivo") or FRASE_SEM_HAPTICA_NESTE_CONTROLE))
    _EM_TESTE_DA_HAPTICA.add(uniq)
    _BATEU_A_HAPTICA_EM[uniq] = _monotonic()


GESTO_DO_MODO = "modo-da-vibracao"
ABA_DO_MODO = "05"


def _monta() -> Any:
    import monta

    return monta


def modo_da_vibracao_do_perfil(p: dict[str, Any] | None) -> str:
    from hefesto_dualsense4unix.profiles.schema import (
        MODO_AUTOMATICO,
        MODO_PERSONALIZADO,
        extensao_do_modo,
    )

    rumble = p.get("rumble") if isinstance(p, dict) else None
    escrito = rumble.get("modo") if isinstance(rumble, dict) else None
    if escrito == MODO_AUTOMATICO or extensao_do_modo(escrito) is not None:
        return str(escrito)
    return MODO_PERSONALIZADO


@gesto("05-vibracao.html", GESTO_DO_MODO, grava="gravar_pelo_gesto")
def modo_da_vibracao(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    pedido = str(o.get("modo") or "")
    if not _monta().pedido_da_aba(pedido, ABA_DO_MODO):
        raise ValueError(
            f"{GESTO_DO_MODO}: o clique não disse qual modo. O botão manda o `data-modo`; "
            f"um pedido sem ele não vem da tela")
    nome = _perfil.nome_do_ativo(getattr(ctx, "state", None)).strip()
    if _monta().modo_na_tela(
            modo_da_vibracao_do_perfil(_perfil.ativo_que_vale(nome)), ABA_DO_MODO) == pedido:
        return
    gravar_pelo_gesto(
        "vibracao", nome,
        lambda prof: prof.model_copy(update={
            "rumble": prof.rumble.model_copy(update={"modo": pedido})}),
        origem="interface-nova")


PONTE = {"chamar", "profile_switch", "rumble_set_checked",
         "rumble_stop", "rumble_stop_checked", "rumble_passthrough",
         "rumble_motores_set", "rumble_policy_set_checked", "haptica_testar"}
METODOS: set[str] = set()


PAGINA = "05-vibracao.html"
PISO_DA_ABA = 5
PROVAS = [
    {"pagina": PAGINA, "gesto": "testar", "clique": {},
     "chama": [("rumble_set_checked", [160, 220], {"uniq": "aa:bb:cc:00:00:01"})]},
    {"pagina": PAGINA, "gesto": "parar", "clique": {},
     "chama": [("rumble_stop_checked", [], {"uniq": "aa:bb:cc:00:00:01"}),
               ("rumble_passthrough", [True], {"uniq": "aa:bb:cc:00:00:01"})]},
]

SEM_ECO = ("testar", "parar", "intensidade", "motor", "lado",
           "testar-haptica", GESTO_DO_EFEITO_HAPTICO, GESTO_DO_EFEITO_IMERSAO)
