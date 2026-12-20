from __future__ import annotations

import contextlib
import json
import os
import tempfile
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

try:
    from .envs_do_lancamento import VALORES_DA_ROTA, VARIAVEIS_DA_ROTA
    from .logger_do_avulso import get_logger
except ImportError:  # pragma: no cover
    from envs_do_lancamento import VALORES_DA_ROTA, VARIAVEIS_DA_ROTA  # type: ignore[no-redef]
    from logger_do_avulso import get_logger  # type: ignore[no-redef]

logger = get_logger(__name__)

MODO_DUALSENSE = "dualsense"
MODO_NATIVO = "nativo"
MODO_STEAM_INPUT = "steam_input"
MODOS_DA_ESCADA = frozenset({MODO_DUALSENSE, MODO_NATIVO, MODO_STEAM_INPUT})
MODOS_QUE_SOBEM = frozenset({MODO_DUALSENSE})

CABO = "usb"
RADIO = "bt"
MISTO = "misto"

SUBINDO = "subindo"
CONFIRMADA = "confirmada"
SEM_ROTA = "sem_rota"
ESTADOS = frozenset({SUBINDO, CONFIRMADA, SEM_ROTA})

NATIVO_CONFIRMADO = "confirmado"
NATIVO_PROCURANDO = "procurando"
NATIVO_DESLIGADO = "desligado"

CHAVE_TROCADA = "chave_trocada"

PROVA_GATILHO = "gatilho"
PROVA_HAPTICA = "haptica"

USO_PARA_SUBIR_S = 600.0
JANELA_DO_USO_S = 60.0
ARQUIVO = "escada_de_rotas.json"
ARQUIVO_DAS_CHAVES = "escada_de_rotas_chaves.json"


@dataclass(frozen=True)
class Rota:
    nome: str
    modo: str
    variaveis: tuple[tuple[str, str], ...]
    para_que: str

    @property
    def ambiente(self) -> dict[str, str]:
        return dict(self.variaveis)


ROTAS: tuple[Rota, ...] = (
    Rota("R0", MODO_DUALSENSE, (), "suporte completo ao DualSense"),
    Rota("R1", MODO_DUALSENSE, (("PROTON_SONY_WINDOWS_DEVICE_NAMES", "1"),),
         "procura o aparelho pelo nome do Windows"),
    Rota("R2", MODO_NATIVO, (("PROTON_SONY_WINDOWS_DEVICE_NAMES", "1"),),
         "exige o aparelho físico"),
    Rota("R3", MODO_STEAM_INPUT, (), "pede o gatilho pelo Steam Input"),
    Rota("R4", MODO_DUALSENSE, (("PROTON_SONY_DUALSENSE_AS_DUALSHOCK4", "1"),),
         "só conhece o DualShock 4: luz e vibração, sem gatilho"),
)


@dataclass(frozen=True)
class Degrau:
    indice: int = 0
    estado: str = SUBINDO
    prova: str | None = None
    quando: str | None = None

    @property
    def rota(self) -> Rota:
        return ROTAS[self.indice]

    def como_dicionario(self) -> dict[str, Any]:
        return {"degrau": self.rota.nome, "estado": self.estado, "prova": self.prova,
                "quando": self.quando}


Escada = dict[str, dict[str, Degrau]]


@dataclass(frozen=True)
class Mesa:
    transporte: str | None = None
    modos: frozenset[str] = frozenset()


_TRAVA = threading.Lock()
_MESA: list[Mesa] = [Mesa()]


def anotar_a_mesa(mesa: Mesa) -> None:
    with _TRAVA:
        _MESA[0] = mesa


def mesa_de_agora() -> Mesa:
    with _TRAVA:
        return _MESA[0]


def chave_do_transporte(transportes: Iterable[object]) -> str | None:
    from hefesto_dualsense4unix.core.controller import transporte_canonico

    vistos = {t for t in (transporte_canonico(v) for v in transportes) if t}
    if not vistos:
        return None
    return MISTO if len(vistos) > 1 else next(iter(vistos))


def caminho_da_escada() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    return state_dir() / ARQUIVO


def _degrau_lido(cru: object) -> Degrau | None:
    if not isinstance(cru, dict):
        return None
    nome, estado = cru.get("degrau"), cru.get("estado")
    indice = next((i for i, r in enumerate(ROTAS) if r.nome == nome), None)
    if indice is None or estado not in ESTADOS:
        return None
    prova = cru.get("prova") if cru.get("prova") in (PROVA_GATILHO, PROVA_HAPTICA) else None
    quando = cru.get("quando") if isinstance(cru.get("quando"), str) else None
    return Degrau(indice, str(estado), prova, quando)


def ler_a_escada(caminho: Path | None = None) -> Escada:
    try:
        dado = json.loads((caminho or caminho_da_escada()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    escada: Escada = {}
    for appid, por_transporte in (dado.items() if isinstance(dado, dict) else ()):
        if not str(appid).isdigit() or not isinstance(por_transporte, dict):
            continue
        lidos = {t: d for t, cru in por_transporte.items()
                 if t in (CABO, RADIO, MISTO) and (d := _degrau_lido(cru)) is not None}
        if lidos:
            escada[str(appid)] = lidos
    return escada


def gravar_a_escada(escada: Escada, caminho: Path | None = None) -> None:
    _gravar_o_json(caminho or caminho_da_escada(), {
        a: {t: d.como_dicionario() for t, d in sorted(ts.items())}
        for a, ts in sorted(escada.items()) if ts})


def caminho_das_chaves(caminho: Path | None = None) -> Path:
    return (caminho or caminho_da_escada()).with_name(ARQUIVO_DAS_CHAVES)


def jogos_desligados(caminho: Path | None = None) -> frozenset[str]:
    try:
        dado = json.loads(caminho_das_chaves(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset()
    return frozenset(
        str(appid) for appid, registro in (dado.items() if isinstance(dado, dict) else ())
        if str(appid).isdigit() and isinstance(registro, dict) and registro.get("ligada") is False)


def trilha_ligada(appid: object, caminho: Path | None = None) -> bool:
    return str(appid) not in jogos_desligados(caminho)


def gravar_a_chave(appid: object, ligada: bool, caminho: Path | None = None) -> bool:
    if not str(appid).isdigit():
        raise ValueError(f"a chave da rota pede o appid do jogo, não {appid!r}")
    desligados = jogos_desligados(caminho)
    if (str(appid) not in desligados) == bool(ligada):
        return False
    desligados = desligados - {str(appid)} if ligada else desligados | {str(appid)}
    _gravar_o_json(caminho_das_chaves(caminho),
                   {a: {"ligada": False} for a in sorted(desligados)})
    logger.info("rota_do_proton_chave", appid=str(appid), ligada=bool(ligada))
    return True


def _gravar_o_json(alvo: Path, dado: object) -> None:
    alvo.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(dado, ensure_ascii=False, indent=1, sort_keys=True)
    descritor, temporario = tempfile.mkstemp(dir=alvo.parent, prefix=f".{alvo.name}.")
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto + "\n")
        os.replace(temporario, alvo)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(temporario)
        raise


def rota_vale(indice: int, modos: frozenset[str]) -> bool:
    if indice == 0:
        return bool(modos & MODOS_DA_ESCADA)
    return ROTAS[indice].modo in modos


def proximo_degrau(indice: int, modos: frozenset[str]) -> int | None:
    for seguinte in range(indice + 1, len(ROTAS)):
        rota = ROTAS[seguinte]
        if rota.modo in modos and rota.variaveis:
            return seguinte
    return None


def degrau_de(escada: Escada, appid: object, transporte: str) -> Degrau:
    return escada.get(str(appid), {}).get(transporte, Degrau())


def ambiente_da_rota(
    appid: object, mesa: Mesa | None = None, escada: Escada | None = None,
    desligados: frozenset[str] | None = None,
) -> dict[str, str]:
    mesa = mesa_de_agora() if mesa is None else mesa
    if mesa.transporte is None:
        return {}
    if str(appid) in (jogos_desligados() if desligados is None else desligados):
        return {}
    degrau = degrau_de(ler_a_escada() if escada is None else escada, appid, mesa.transporte)
    if not rota_vale(degrau.indice, mesa.modos):
        return {}
    return degrau.rota.ambiente


def ambientes_das_rotas(
    appids: Iterable[str], mesa: Mesa | None = None
) -> dict[str, dict[str, str]]:
    mesa = mesa_de_agora() if mesa is None else mesa
    if mesa.transporte is None:
        return {}
    escada, desligados = ler_a_escada(), jogos_desligados()
    fora = {a: ambiente_da_rota(a, mesa, escada, desligados) for a in appids if a in escada}
    return {a: env for a, env in fora.items() if env}


def campos_da_identidade(
    appid: object, escada: Escada | None = None, desligados: frozenset[str] | None = None,
) -> dict[str, Any]:
    do_jogo = (ler_a_escada() if escada is None else escada).get(str(appid), {})
    desligado = str(appid) in (jogos_desligados() if desligados is None else desligados)
    if not do_jogo and not desligado:
        return {}
    estados = {d.estado for d in do_jogo.values()}
    if desligado:
        nativo = NATIVO_DESLIGADO
    elif CONFIRMADA in estados:
        nativo = NATIVO_CONFIRMADO
    elif estados == {SEM_ROTA}:
        nativo = SEM_ROTA
    else:
        nativo = NATIVO_PROCURANDO
    return {
        "dualsense_nativo": nativo,
        "rota_do_proton": [
            {"transporte": t, "degrau": d.rota.nome, "estado": d.estado}
            for t, d in sorted(do_jogo.items())],
    }


def desfazer(appid: object, transporte: str | None = None, caminho: Path | None = None) -> bool:
    escada = ler_a_escada(caminho)
    do_jogo = escada.get(str(appid))
    if not do_jogo or (transporte is not None and transporte not in do_jogo):
        return False
    if transporte is None:
        escada.pop(str(appid))
    else:
        do_jogo.pop(transporte)
    gravar_a_escada(escada, caminho)
    logger.info("rota_do_proton_desfeita", appid=str(appid), transporte=transporte or "todos")
    return True


@dataclass(frozen=True)
class Leitura:
    appid: int | None
    mesa: Mesa
    agora: float
    apertos: int = 0
    vibracoes: int = 0
    gatilho_aceso: bool = False
    haptica_viva: bool = False


@dataclass
class Abertura:
    appid: str
    transporte: str
    modos: frozenset[str]
    degrau: Degrau
    apertos: int
    vibracoes: int
    visto_em: float
    ultimo_aperto: float | None = None
    em_uso_s: float = 0.0
    viu_vibracao: bool = False
    acabou: bool = False


def _hoje() -> str:
    return time.strftime("%Y-%m-%d")


class EscadaDeRotas:
    def __init__(
        self, caminho: Path | None = None,
        rota_chegou: Callable[[int, Rota], bool] | None = None,
    ) -> None:
        self._caminho = caminho
        self._rota_chegou = rota_chegou or (lambda _appid, _rota: True)
        self._abertura: Abertura | None = None
        self._desligados: frozenset[str] = frozenset()
        self._chave_em_cena: tuple[str, bool] | None = None

    @property
    def abertura(self) -> Abertura | None:
        return self._abertura

    def tique(self, leitura: Leitura) -> str | None:
        anotar_a_mesa(leitura.mesa)
        mesa = leitura.mesa
        trocou = self._ver_a_chave(leitura.appid)
        if (leitura.appid is None or mesa.transporte is None or not mesa.modos & MODOS_DA_ESCADA
                or str(leitura.appid) in self._desligados):
            self._abertura = None
            return trocou
        abertura = self._abertura
        if (abertura is None or abertura.appid != str(leitura.appid)
                or abertura.transporte != mesa.transporte):
            degrau = degrau_de(ler_a_escada(self._caminho), leitura.appid, mesa.transporte)
            if not rota_vale(degrau.indice, mesa.modos):
                degrau = replace(degrau, indice=0)
            self._abertura = Abertura(
                str(leitura.appid), mesa.transporte, mesa.modos, degrau,
                leitura.apertos, leitura.vibracoes, leitura.agora)
            return trocou
        return self._seguir(abertura, leitura) or trocou

    def _ver_a_chave(self, appid: int | None) -> str | None:
        if appid is None:
            self._chave_em_cena = None
            return None
        self._desligados = jogos_desligados(self._caminho)
        agora = (str(appid), str(appid) not in self._desligados)
        antes, self._chave_em_cena = self._chave_em_cena, agora
        if antes is None or antes[0] != agora[0] or antes[1] == agora[1]:
            return None
        logger.info("rota_do_proton_chave_em_cena", appid=agora[0], ligada=agora[1])
        return CHAVE_TROCADA

    def _seguir(self, abertura: Abertura, leitura: Leitura) -> str | None:
        passo = min(max(leitura.agora - abertura.visto_em, 0.0), JANELA_DO_USO_S)
        abertura.visto_em = leitura.agora
        if leitura.apertos != abertura.apertos:
            abertura.apertos, abertura.ultimo_aperto = leitura.apertos, leitura.agora
        if (abertura.ultimo_aperto is not None
                and leitura.agora - abertura.ultimo_aperto <= JANELA_DO_USO_S):
            abertura.em_uso_s += passo
        if leitura.vibracoes != abertura.vibracoes:
            abertura.vibracoes, abertura.viu_vibracao = leitura.vibracoes, True
        if abertura.acabou:
            return None
        if leitura.gatilho_aceso or leitura.haptica_viva:
            abertura.acabou = True
            prova = PROVA_GATILHO if leitura.gatilho_aceso else PROVA_HAPTICA
            return self._confirmar(abertura, prova)
        if (abertura.degrau.estado != SUBINDO or not abertura.modos & MODOS_QUE_SOBEM
                or not abertura.viu_vibracao or abertura.em_uso_s < USO_PARA_SUBIR_S):
            return None
        abertura.acabou = True
        return self._subir(abertura)

    def _chegou(self, abertura: Abertura) -> bool:
        rota = abertura.degrau.rota
        return not rota.variaveis or bool(self._rota_chegou(int(abertura.appid), rota))

    def _gravar(self, abertura: Abertura, degrau: Degrau) -> None:
        escada = ler_a_escada(self._caminho)
        escada.setdefault(abertura.appid, {})[abertura.transporte] = degrau
        gravar_a_escada(escada, self._caminho)

    def _confirmar(self, abertura: Abertura, prova: str) -> str | None:
        indice = abertura.degrau.indice if self._chegou(abertura) else 0
        if abertura.degrau.estado == CONFIRMADA and abertura.degrau.indice == indice:
            return None
        degrau = Degrau(indice, CONFIRMADA, prova, _hoje())
        self._gravar(abertura, degrau)
        logger.info("rota_do_proton_confirmada", appid=abertura.appid,
                    transporte=abertura.transporte, degrau=degrau.rota.nome, prova=prova)
        return CONFIRMADA

    def _subir(self, abertura: Abertura) -> str | None:
        de = abertura.degrau.rota.nome
        if not self._chegou(abertura):
            logger.info("rota_do_proton_nao_chegou_ao_jogo", appid=abertura.appid,
                        transporte=abertura.transporte, degrau=de)
            return None
        seguinte = proximo_degrau(abertura.degrau.indice, abertura.modos)
        degrau = (Degrau(0, SEM_ROTA, None, _hoje()) if seguinte is None
                  else Degrau(seguinte, SUBINDO, None, _hoje()))
        self._gravar(abertura, degrau)
        if seguinte is None:
            logger.info("rota_do_proton_sem_rota", appid=abertura.appid,
                        transporte=abertura.transporte, ultimo=de)
            return SEM_ROTA
        logger.info("rota_do_proton_subiu", appid=abertura.appid,
                    transporte=abertura.transporte, de=de, para=degrau.rota.nome)
        return SUBINDO


def _conferir_as_rotas() -> None:
    for rota in ROTAS:
        for nome, valor in rota.variaveis:
            if nome not in VARIAVEIS_DA_ROTA or valor not in VALORES_DA_ROTA:
                raise ValueError(f"a rota {rota.nome} pede {nome}={valor}, fora da lista")


_conferir_as_rotas()


__all__ = [
    "ARQUIVO",
    "ARQUIVO_DAS_CHAVES",
    "CABO",
    "CHAVE_TROCADA",
    "CONFIRMADA",
    "JANELA_DO_USO_S",
    "MISTO",
    "MODOS_DA_ESCADA",
    "MODOS_QUE_SOBEM",
    "MODO_DUALSENSE",
    "MODO_NATIVO",
    "MODO_STEAM_INPUT",
    "NATIVO_CONFIRMADO",
    "NATIVO_DESLIGADO",
    "NATIVO_PROCURANDO",
    "PROVA_GATILHO",
    "PROVA_HAPTICA",
    "RADIO",
    "ROTAS",
    "SEM_ROTA",
    "SUBINDO",
    "USO_PARA_SUBIR_S",
    "Abertura",
    "Degrau",
    "EscadaDeRotas",
    "Leitura",
    "Mesa",
    "Rota",
    "ambiente_da_rota",
    "ambientes_das_rotas",
    "anotar_a_mesa",
    "caminho_da_escada",
    "caminho_das_chaves",
    "campos_da_identidade",
    "chave_do_transporte",
    "degrau_de",
    "desfazer",
    "gravar_a_chave",
    "gravar_a_escada",
    "jogos_desligados",
    "ler_a_escada",
    "mesa_de_agora",
    "proximo_degrau",
    "rota_vale",
    "trilha_ligada",
]
