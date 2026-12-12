from __future__ import annotations

import contextlib
import time
from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.integrations import ponte_escada
from hefesto_dualsense4unix.integrations.virtual_pad import (
    CAMINHO_DUALSENSE,
    CAMINHO_XBOX,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

ATRIBUTO_DA_TENTATIVA = "_ponte_tentativa"

ATRIBUTO_DO_GESTO = "_ponte_do_gesto"

COMECO_PRODUTO_JA_SABE = "produto_ja_sabe"
COMECO_FORA_DA_ESCADA = "fora_da_escada"
COMECO_ESCADA_ACABOU = "escada_acabou"
COMECO_DEGRAU_CARO = "degrau_caro"
COMECO_JOGO_VIVO = "jogo_vivo"
COMECO_PRIMEIRO_DEGRAU = "primeiro_degrau"
COMECO_PERFIL_MANDA = "perfil_manda"

PASSO_SUBIU = "subiu"
PASSO_PULOU = "pulou"
PASSO_ESCADA_ACABOU = "escada_acabou"

FIM_CONFIRMADA = "confirmada_por_silencio"
FIM_JOGO_FECHOU = "jogo_fechou"
FIM_ESCADA_ACABOU = "escada_acabou"
FIM_DEGRAU_CARO = "degrau_caro"
FIM_OUTRA_TENTATIVA = "outra_tentativa"

CAMINHOS_AO_VIVO = frozenset({CAMINHO_DUALSENSE, CAMINHO_XBOX})


@dataclass
class Tentativa:
    appid: int
    epoch: int
    degrau: ponte_escada.Degrau
    ultimo_gesto: float
    viu_o_jogo: bool = False
    gestos: int = 0

    @property
    def ponte(self) -> ponte_escada.Ponte:
        return self.degrau.ponte


@dataclass(frozen=True)
class Comeco:
    tentativa: Tentativa | None
    armar: ponte_escada.Degrau | None
    motivo: str


@dataclass(frozen=True)
class Passo:
    degrau: ponte_escada.Degrau | None
    caminho: str | None
    preco: str | None
    motivo: str
    pulados: tuple[ponte_escada.Degrau, ...] = ()


@dataclass
class GestoDoUsuario:
    appid: int
    ponte: ponte_escada.Ponte
    ultimo_gesto: float
    gestos: int = 1
    a_registrar: bool = False


@dataclass(frozen=True)
class Tique:
    carimbar: ponte_escada.Ponte | None = None
    alinhar: ponte_escada.Ponte | None = None
    appid: int | None = None
    por: str | None = None
    fim: str | None = None


def _agora(agora: float | None) -> float:
    return time.monotonic() if agora is None else agora


def em_curso(daemon: Any) -> Tentativa | None:
    valor = getattr(daemon, ATRIBUTO_DA_TENTATIVA, None)
    return valor if isinstance(valor, Tentativa) else None


def gesto_em_curso(daemon: Any) -> GestoDoUsuario | None:
    valor = getattr(daemon, ATRIBUTO_DO_GESTO, None)
    return valor if isinstance(valor, GestoDoUsuario) else None


def _guardar_o_gesto(daemon: Any, gesto: GestoDoUsuario | None) -> None:
    with contextlib.suppress(Exception):
        setattr(daemon, ATRIBUTO_DO_GESTO, gesto)


def esquecer_o_gesto(daemon: Any) -> GestoDoUsuario | None:
    gesto = gesto_em_curso(daemon)
    _guardar_o_gesto(daemon, None)
    return gesto


def _anotar_o_gesto(
    daemon: Any,
    *,
    appid: int,
    ponte: ponte_escada.Ponte,
    momento: float,
    gestos: int | None = None,
    a_registrar: bool = False,
) -> GestoDoUsuario:
    anterior = gesto_em_curso(daemon)
    if anterior is not None and anterior.appid == appid:
        anterior.ponte = ponte
        anterior.ultimo_gesto = momento
        anterior.gestos = anterior.gestos + 1 if gestos is None else gestos
        anterior.a_registrar = anterior.a_registrar or a_registrar
        return anterior
    novo = GestoDoUsuario(
        appid=appid,
        ponte=ponte,
        ultimo_gesto=momento,
        gestos=1 if gestos is None else gestos,
        a_registrar=a_registrar,
    )
    _guardar_o_gesto(daemon, novo)
    return novo


def gesto_deixou_de_pe(
    daemon: Any,
    *,
    appid: int | None,
    caminho: str | None,
    jogo_vivo: bool,
    agora: float | None = None,
) -> GestoDoUsuario | None:
    if not jogo_vivo or appid is None or caminho not in CAMINHOS_AO_VIVO:
        return None
    if em_curso(daemon) is not None:
        return None
    gesto = _anotar_o_gesto(
        daemon,
        appid=appid,
        ponte=ponte_escada.Ponte(ponte_escada.KIND_GAMEPAD, caminho),
        momento=_agora(agora),
    )
    logger.info(
        "ponte_do_gesto_anotada",
        appid=gesto.appid,
        ponte=gesto.ponte.chave,
        gestos=gesto.gestos,
        segundos=ponte_escada.SILENCIO_CONFIRMA_SEC,
    )
    return gesto


def _guardar(daemon: Any, tentativa: Tentativa | None) -> None:
    with contextlib.suppress(Exception):
        setattr(daemon, ATRIBUTO_DA_TENTATIVA, tentativa)


def encerrar(daemon: Any, *, motivo: str) -> Tentativa | None:
    tentativa = em_curso(daemon)
    _guardar(daemon, None)
    if tentativa is not None:
        logger.info(
            "ponte_escada_encerrada",
            appid=tentativa.appid,
            degrau=tentativa.ponte.chave,
            gestos=tentativa.gestos,
            motivo=motivo,
        )
    return tentativa


def comecar(
    daemon: Any,
    *,
    appid: int,
    epoch: int,
    ponte_do_perfil: ponte_escada.Ponte | None,
    confirmada: ponte_escada.Ponte | None,
    jogo_vivo: bool,
    agora: float | None = None,
) -> Comeco:
    momento = _agora(agora)
    anterior = em_curso(daemon)
    if anterior is not None and (anterior.appid, anterior.epoch) != (appid, epoch):
        encerrar(daemon, motivo=FIM_OUTRA_TENTATIVA)

    degrau = ponte_escada.proximo_degrau(
        ponte_atual=ponte_do_perfil, confirmada=confirmada
    )
    if degrau is None:
        if confirmada is not None:
            motivo = COMECO_PRODUTO_JA_SABE
        elif ponte_do_perfil is not None and ponte_escada.indice_do_degrau(
            ponte_do_perfil
        ) < 0:
            motivo = COMECO_FORA_DA_ESCADA
        else:
            motivo = COMECO_ESCADA_ACABOU
        _guardar(daemon, None)
        logger.info("ponte_escada_nao_roda", appid=appid, motivo=motivo)
        return Comeco(tentativa=None, armar=None, motivo=motivo)

    if ponte_do_perfil is not None:
        posicao = ponte_escada.indice_do_degrau(ponte_do_perfil)
        tentativa = Tentativa(
            appid=appid,
            epoch=epoch,
            degrau=ponte_escada.ESCADA[posicao],
            ultimo_gesto=momento,
        )
        _guardar(daemon, tentativa)
        logger.info(
            "ponte_escada_aberta",
            appid=appid,
            degrau=tentativa.ponte.chave,
            motivo=COMECO_PERFIL_MANDA,
        )
        return Comeco(tentativa=tentativa, armar=None, motivo=COMECO_PERFIL_MANDA)

    preco = ponte_escada.como_subir(degrau, jogo_vivo=jogo_vivo)
    if preco != ponte_escada.SUBIR_AGORA:
        motivo = COMECO_JOGO_VIVO if jogo_vivo else COMECO_DEGRAU_CARO
        _guardar(daemon, None)
        logger.info(
            "ponte_escada_nao_arma",
            appid=appid,
            degrau=degrau.ponte.chave,
            preco=preco,
            motivo=motivo,
        )
        return Comeco(tentativa=None, armar=None, motivo=motivo)

    tentativa = Tentativa(
        appid=appid, epoch=epoch, degrau=degrau, ultimo_gesto=momento
    )
    _guardar(daemon, tentativa)
    logger.info(
        "ponte_escada_aberta",
        appid=appid,
        degrau=degrau.ponte.chave,
        porque=degrau.porque,
        motivo=COMECO_PRIMEIRO_DEGRAU,
    )
    return Comeco(
        tentativa=tentativa, armar=degrau, motivo=COMECO_PRIMEIRO_DEGRAU
    )


def avancar_por_gesto(
    daemon: Any, *, jogo_vivo: bool, agora: float | None = None
) -> Passo | None:
    tentativa = em_curso(daemon)
    if tentativa is None:
        return None
    momento = _agora(agora)
    tentativa.ultimo_gesto = momento
    tentativa.gestos += 1

    de_onde = tentativa.ponte
    pulados: list[ponte_escada.Degrau] = []
    while True:
        degrau = ponte_escada.proximo_degrau(
            ponte_atual=de_onde,
            confirmada=None,
        )
        if degrau is None:
            break
        preco = ponte_escada.como_subir(degrau, jogo_vivo=jogo_vivo)
        caminho = degrau.ponte.mascara
        alcancavel = (
            degrau.ao_vivo
            and degrau.ponte.kind == ponte_escada.KIND_GAMEPAD
            and caminho in CAMINHOS_AO_VIVO
        )
        if alcancavel:
            logger.info(
                "ponte_escada_degrau_pedido",
                appid=tentativa.appid,
                de=tentativa.ponte.chave,
                para=degrau.ponte.chave,
                preco=preco,
                pulados=[d.ponte.chave for d in pulados],
                gestos=tentativa.gestos,
            )
            return Passo(
                degrau=degrau,
                caminho=caminho,
                preco=preco,
                motivo=PASSO_PULOU if pulados else PASSO_SUBIU,
                pulados=tuple(pulados),
            )
        logger.warning(
            "ponte_escada_pulou_o_degrau_caro",
            appid=tentativa.appid,
            de=tentativa.ponte.chave,
            pulado=degrau.ponte.chave,
            preco=preco,
            porque=degrau.porque,
            fica_para_o_lancamento=True,
        )
        pulados.append(degrau)
        de_onde = degrau.ponte

    _anotar_o_gesto(
        daemon,
        appid=tentativa.appid,
        ponte=tentativa.ponte,
        momento=momento,
        gestos=tentativa.gestos,
        a_registrar=bool(pulados),
    )
    encerrar(daemon, motivo=FIM_DEGRAU_CARO if pulados else FIM_ESCADA_ACABOU)
    logger.info(
        "ponte_escada_esgotada",
        appid=tentativa.appid,
        de=tentativa.ponte.chave,
        pulados=[d.ponte.chave for d in pulados],
    )
    return Passo(
        degrau=pulados[-1] if pulados else None,
        caminho=None,
        preco=None,
        motivo=PASSO_ESCADA_ACABOU,
        pulados=tuple(pulados),
    )


def degrau_subiu(daemon: Any, degrau: ponte_escada.Degrau) -> bool:
    tentativa = em_curso(daemon)
    if tentativa is None:
        return False
    tentativa.degrau = degrau
    return True


def ver_o_jogo(
    daemon: Any, *, jogo_vivo: bool, agora: float | None = None
) -> str | None:
    tentativa = em_curso(daemon)
    if tentativa is None:
        return None
    if jogo_vivo:
        if not tentativa.viu_o_jogo:
            tentativa.viu_o_jogo = True
            tentativa.ultimo_gesto = _agora(agora)
            logger.info(
                "ponte_escada_jogo_apareceu",
                appid=tentativa.appid,
                degrau=tentativa.ponte.chave,
            )
        return None
    if tentativa.viu_o_jogo:
        encerrar(daemon, motivo=FIM_JOGO_FECHOU)
        return FIM_JOGO_FECHOU
    return None


def silencio_confirma(
    daemon: Any, *, jogo_vivo: bool, agora: float | None = None
) -> ponte_escada.Ponte | None:
    tentativa = em_curso(daemon)
    if tentativa is None:
        return None
    return ponte_escada.confirmacao_por_silencio(
        ponte_atual=tentativa.ponte,
        ultimo_gesto=tentativa.ultimo_gesto,
        agora=_agora(agora),
        jogo_vivo=jogo_vivo,
        confirmada=None,
        gestos=tentativa.gestos,
    )


def tique(daemon: Any, *, jogo_vivo: bool, agora: float | None = None) -> Tique:
    momento = _agora(agora)
    tentativa = em_curso(daemon)
    if tentativa is None:
        return _tique_do_gesto(daemon, jogo_vivo=jogo_vivo, momento=momento)
    fim = ver_o_jogo(daemon, jogo_vivo=jogo_vivo, agora=momento)
    if fim is not None:
        return Tique(appid=tentativa.appid, fim=fim)
    ponte = silencio_confirma(daemon, jogo_vivo=jogo_vivo, agora=momento)
    if ponte is None:
        return Tique()
    encerrar(daemon, motivo=FIM_CONFIRMADA)
    esquecer_o_gesto(daemon)
    por = ponte_escada.por_que_confirmou(tentativa.gestos)
    logger.info(
        "ponte_escada_confirmada_por_silencio",
        appid=tentativa.appid,
        ponte=ponte.chave,
        gestos=tentativa.gestos,
        por=por,
        segundos=ponte_escada.SILENCIO_CONFIRMA_SEC,
    )
    return Tique(
        carimbar=ponte,
        alinhar=ponte if por == ponte_escada.POR_GESTO else None,
        appid=tentativa.appid,
        por=por,
        fim=FIM_CONFIRMADA,
    )


def _tique_do_gesto(daemon: Any, *, jogo_vivo: bool, momento: float) -> Tique:
    gesto = gesto_em_curso(daemon)
    if gesto is None:
        return Tique()
    if gesto.a_registrar:
        esquecer_o_gesto(daemon)
        logger.info(
            "ponte_de_pe_a_registrar",
            appid=gesto.appid,
            ponte=gesto.ponte.chave,
            gestos=gesto.gestos,
        )
        return Tique(alinhar=gesto.ponte, appid=gesto.appid)
    if not jogo_vivo:
        esquecer_o_gesto(daemon)
        logger.info(
            "ponte_do_gesto_esquecida",
            appid=gesto.appid,
            ponte=gesto.ponte.chave,
            motivo=FIM_JOGO_FECHOU,
        )
        return Tique(appid=gesto.appid, fim=FIM_JOGO_FECHOU)
    ponte = ponte_escada.confirmacao_por_silencio(
        ponte_atual=gesto.ponte,
        ultimo_gesto=gesto.ultimo_gesto,
        agora=momento,
        jogo_vivo=jogo_vivo,
        confirmada=None,
        gestos=gesto.gestos,
    )
    if ponte is None:
        return Tique()
    esquecer_o_gesto(daemon)
    por = ponte_escada.por_que_confirmou(gesto.gestos)
    logger.info(
        "ponte_do_gesto_confirmada",
        appid=gesto.appid,
        ponte=ponte.chave,
        gestos=gesto.gestos,
        por=por,
        segundos=ponte_escada.SILENCIO_CONFIRMA_SEC,
    )
    return Tique(
        carimbar=ponte,
        alinhar=ponte,
        appid=gesto.appid,
        por=por,
        fim=FIM_CONFIRMADA,
    )


__all__ = [
    "ATRIBUTO_DA_TENTATIVA",
    "ATRIBUTO_DO_GESTO",
    "CAMINHOS_AO_VIVO",
    "COMECO_DEGRAU_CARO",
    "COMECO_ESCADA_ACABOU",
    "COMECO_FORA_DA_ESCADA",
    "COMECO_JOGO_VIVO",
    "COMECO_PERFIL_MANDA",
    "COMECO_PRIMEIRO_DEGRAU",
    "COMECO_PRODUTO_JA_SABE",
    "FIM_CONFIRMADA",
    "FIM_DEGRAU_CARO",
    "FIM_ESCADA_ACABOU",
    "FIM_JOGO_FECHOU",
    "FIM_OUTRA_TENTATIVA",
    "PASSO_ESCADA_ACABOU",
    "PASSO_PULOU",
    "PASSO_SUBIU",
    "Comeco",
    "GestoDoUsuario",
    "Passo",
    "Tentativa",
    "Tique",
    "avancar_por_gesto",
    "comecar",
    "degrau_subiu",
    "em_curso",
    "encerrar",
    "esquecer_o_gesto",
    "gesto_deixou_de_pe",
    "gesto_em_curso",
    "silencio_confirma",
    "tique",
    "ver_o_jogo",
]
