from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Protocol

from hefesto_dualsense4unix.integrations import faixas_do_ar
from hefesto_dualsense4unix.integrations.ar_do_adaptador import EnlaceLido
from hefesto_dualsense4unix.integrations.bluez_dbus import AparelhoDoBluez
from hefesto_dualsense4unix.integrations.diario_do_radio import PONTE_DESCEU
from hefesto_dualsense4unix.integrations.exame_da_mesa import LaudoDoStorm, cadeia_da_porta
from hefesto_dualsense4unix.integrations.faixa_do_wifi import (
    PROVAVEL,
    RedeSemFio,
    faixa_no_bluetooth,
)
from hefesto_dualsense4unix.integrations.gesto_de_pareamento import e_controle
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

CANAIS_DO_BT = 79

LIGACAO_EM_USO = "em_uso"
LIGACAO_CONECTADA = "conectada"
LIGACAO_OUVIDA = "ouvida"
LIGACAO_NA_PORTA = "porta_usb"
LIGACAO_SEM_DONO = "sem_dono"

COMO_ANUNCIADO = "anunciado"
COMO_MEDIDO = "medido"
COMO_DESCOBERTO = "descoberto"
COMO_PELO_PADRAO = "pelo_padrao"
COMO_ESTIMADO = "estimado"

BANDA_2_4_GHZ = "2,4 GHz"
BANDA_5_GHZ = "5 GHz"
BANDA_6_GHZ = "6 GHz"

PRAZO_DOS_OUVIDOS_S = 300.0
JANELA_DA_COINCIDENCIA_S = 15.0

CANAIS_DO_ANUNCIO_NA_REGUA = frozenset(
    c for c in range(CANAIS_DO_BT)
    if faixas_do_ar.canal_le_da_celula(c) in faixas_do_ar.CANAIS_DE_ANUNCIO_LE)
TODOS_OS_CANAIS = frozenset(range(CANAIS_DO_BT))

TIPO_PELO_ICONE = {
    "input-keyboard": "teclado", "input-mouse": "mouse", "input-tablet": "mouse",
    "audio-headset": "fone", "audio-headphones": "fone", "audio-card": "caixa",
    "camera-video": "webcam", "camera-photo": "webcam", "phone": "celular",
    "input-gaming": "gamepad",
}
TIPO_PELA_APARENCIA = {
    0x0086: "relogio", 0x03C1: "teclado", 0x03C2: "mouse", 0x03C3: "controle",
    0x03C4: "controle", 0x03C5: "mouse", 0x03C9: "mouse",
}
TIPO_PELA_CATEGORIA_DO_GAP = {
    0x01: "celular", 0x03: "relogio", 0x21: "caixa", 0x25: "fone", 0x29: "fone",
}
DESENHO_PELA_APARENCIA = {0x0086: "", 0x0A01: "tv"}
VIDEO_NA_CLASSE = frozenset({0x09, 0x0B, 0x0E, 0x0F})
DESENHO_PELA_CATEGORIA_DO_GAP = {
    0x02: "computador", 0x05: "tv", 0x0C: "saude", 0x0D: "saude", 0x0E: "saude", 0x10: "saude",
    0x16: "luz", 0x1F: "luz", 0x21: "caixa", 0x25: "fone", 0x31: "saude", 0x32: "balanca",
    0x34: "saude", 0x35: "saude", 0x36: "saude", 0x37: "saude",
}
DESENHO_PELA_PALAVRA_DO_NOME = (
    (("band", "pulseira"), "pulseira"), (("watch", "relógio", "relogio"), "relogio"),
    (("scale", "balança", "balanca"), "balanca"), (("tv", "television"), "tv"),
    (("buds", "earbuds", "headphone", "headphones", "headset", "fone"), "fone"),
    (("speaker", "soundbar", "caixa"), "caixa"), (("keyboard", "teclado"), "teclado"),
    (("mouse",), "mouse"), (("phone", "celular"), "celular"),
    (("lamp", "bulb", "lâmpada", "lampada"), "luz"),
    (("laptop", "notebook", "desktop"), "computador"),
)
SERVICOS_DA_BALANCA = frozenset({
    "0000181b-0000-1000-8000-00805f9b34fb", "0000181d-0000-1000-8000-00805f9b34fb"})
TIPOS_QUE_O_DESENHO_AFINA = frozenset({"outro", "caixa", "relogio"})


def _tipo_pela_classe(classe: int | None) -> str:
    if not isinstance(classe, int) or isinstance(classe, bool):
        return "outro"
    if e_controle(classe):
        return "gamepad"
    maior, menor = (classe >> 8) & 0x1F, (classe >> 2) & 0x3F
    if maior == 0x02:
        return "celular"
    if maior == 0x04:
        return "fone" if menor in (0x01, 0x06) else "caixa"
    if maior == 0x05:
        return {0x10: "teclado", 0x20: "mouse", 0x30: "teclado"}.get(menor & 0x30, "outro")
    if maior == 0x06 and menor & 0x08:
        return "webcam"
    if maior == 0x07:
        return "relogio"
    return "outro"


def _tipo_pela_aparencia(aparencia: int | None) -> str:
    if not isinstance(aparencia, int) or isinstance(aparencia, bool):
        return "outro"
    return (TIPO_PELA_APARENCIA.get(aparencia)
            or TIPO_PELA_CATEGORIA_DO_GAP.get(aparencia >> 6, "outro"))


def _desenho_pela_aparencia(aparencia: int | None) -> str:
    if not isinstance(aparencia, int) or isinstance(aparencia, bool):
        return ""
    return DESENHO_PELA_APARENCIA.get(
        aparencia, DESENHO_PELA_CATEGORIA_DO_GAP.get(aparencia >> 6, ""))


def tipo_do_aparelho(icone: str, classe: int | None, aparencia: int | None = None) -> str:
    pelo_icone = TIPO_PELO_ICONE.get(str(icone or ""))
    if pelo_icone:
        return pelo_icone
    pela_classe = _tipo_pela_classe(classe)
    return pela_classe if pela_classe != "outro" else _tipo_pela_aparencia(aparencia)


def _desenho_pela_classe(classe: int | None) -> str:
    if not isinstance(classe, int) or isinstance(classe, bool):
        return ""
    maior, menor = (classe >> 8) & 0x1F, (classe >> 2) & 0x3F
    if maior == 0x01:
        return "computador"
    if maior == 0x04 and menor in VIDEO_NA_CLASSE:
        return "tv"
    if maior == 0x09:
        return "balanca" if menor == 0x03 else "saude"
    return ""


def desenho_do_aparelho(tipo: str, classe: int | None, aparencia: int | None,
                        nome: object, servicos: Iterable[str] = ()) -> str:
    if tipo not in TIPOS_QUE_O_DESENHO_AFINA:
        return tipo
    palavras = set(re.findall(r"[a-zà-ú]+", str(nome or "").lower()))
    pelo_nome = next((d for chaves, d in DESENHO_PELA_PALAVRA_DO_NOME if palavras & set(chaves)),
                     "")
    pelo_servico = ("balanca" if tipo == "outro" and SERVICOS_DA_BALANCA.intersection(servicos)
                    else "")
    declarado = _desenho_pela_classe(classe) or _desenho_pela_aparencia(aparencia)
    if declarado == "saude":
        return pelo_servico or declarado
    return declarado or pelo_nome or pelo_servico or tipo


@dataclass(frozen=True)
class QuedasDaPorta:

    na_porta: int
    ultima: str = ""
    pontes_desceram: int | None = None
    logo_depois_do_71: int | None = None


@dataclass(frozen=True)
class ImpactoNoAdaptador:

    pontes: int
    teto: int | None
    custo_por_ponte: float | None = None
    entrada_livre: float | None = None


@dataclass(frozen=True)
class OndaNoAr:

    tipo: str
    nome: str
    ligacao: str
    banda: str
    como: str
    canais: frozenset[int] | None = None
    canal_do_wifi: int | None = None
    desenho: str = ""
    quedas: QuedasDaPorta | None = None
    no_adaptador: ImpactoNoAdaptador | None = None
    hz_de_entrada: float | None = None
    ouvida_ha_s: float | None = None
    chave: str = field(default="", repr=False)
    adaptador: str = field(default="", repr=False)
    porta: str = field(default="", repr=False)
    tira_de: Mapping[str, int] = field(default_factory=dict, repr=False, compare=False)

    def como_dicionario(self) -> dict[str, Any]:
        return {
            "tipo": self.tipo,
            "nome": self.nome,
            "desenho": self.desenho or self.tipo,
            "ligacao": self.ligacao,
            "banda": self.banda,
            "como": self.como,
            "canais": None if self.canais is None else sorted(self.canais),
            "canal_do_wifi": self.canal_do_wifi,
            "quedas": None if self.quedas is None else vars(self.quedas).copy(),
            "no_adaptador": None if self.no_adaptador is None else vars(self.no_adaptador).copy(),
            "hz_de_entrada": self.hz_de_entrada,
            "ouvida_ha_s": self.ouvida_ha_s,
            "controles_que_perdem": len([n for n in self.tira_de.values() if n]),
        }


class _BluezQueLista(Protocol):
    def aparelhos(self, *, adaptador: str | None = None) -> tuple[AparelhoDoBluez, ...] | None: ...


class OuvidosNoAr:

    def __init__(self, prazo_s: float = PRAZO_DOS_OUVIDOS_S) -> None:
        self._prazo_s = float(prazo_s)
        self._ouvidos: dict[str, tuple[float, AparelhoDoBluez]] = {}

    def ver(self, aparelhos: Iterable[AparelhoDoBluez] | None, agora: float) -> None:
        for ap in aparelhos or ():
            if ap.rssi is not None and not ap.conectado:
                self._ouvidos[ap.endereco] = (agora, ap)

    def vivos(self, agora: float) -> list[tuple[AparelhoDoBluez, float]]:
        for chave in [c for c, (q, _a) in self._ouvidos.items() if agora - q > self._prazo_s]:
            del self._ouvidos[chave]
        return [(ap, agora - quando) for quando, ap in self._ouvidos.values()]


def _banda_e_canal(mhz: int) -> tuple[str, int | None]:
    if mhz < 2500:
        return BANDA_2_4_GHZ, 14 if mhz == 2484 else (mhz - 2407) // 5
    if mhz < 5925:
        return BANDA_5_GHZ, (mhz - 5000) // 5
    return BANDA_6_GHZ, (mhz - 5950) // 5


def _instante(texto: str) -> float | None:
    try:
        return datetime.fromisoformat(texto.strip()).timestamp()
    except ValueError:
        logger.debug("censo_instante_ilegivel", instante=texto[:32])
    return None


def _quedas(porta: str, storm: LaudoDoStorm | None, *, adaptador: str = "",
            diario: Sequence[Mapping[str, Any]] | None = None) -> QuedasDaPorta | None:
    if not porta or storm is None or storm.porque_nao:
        return None
    da_porta = next((p for p in storm.portas if p.porta == porta), None)
    na_porta = 0 if da_porta is None else da_porta.quantos
    ultima = "" if da_porta is None else (max(da_porta.instantes, default="") or da_porta.ultimo)
    if not adaptador or diario is None:
        return QuedasDaPorta(na_porta=na_porta, ultima=ultima)
    caminho = set(cadeia_da_porta(porta)) | {porta}
    quedas = sorted(t for p in storm.portas if p.porta in caminho
                    for t in (_instante(i) for i in p.instantes) if t is not None)
    descidas = [float(e.get("carimbo", 0.0)) for e in diario
                if e.get("o_que") == PONTE_DESCEU and str(e.get("adaptador") or "") == adaptador]
    logo = sum(1 for d in descidas
               if any(0.0 <= d - q <= JANELA_DA_COINCIDENCIA_S for q in quedas))
    return QuedasDaPorta(na_porta=na_porta, ultima=ultima, pontes_desceram=len(descidas),
                         logo_depois_do_71=logo)


def _a_faixa_do_wifi(rede: RedeSemFio, evitados: Iterable[frozenset[int] | None],
                     ) -> tuple[frozenset[int] | None, str]:
    faixa = faixa_no_bluetooth(rede)
    if faixa.como != PROVAVEL:
        return frozenset(), COMO_ANUNCIADO
    calculada = faixas_do_ar.banda_do_intervalo(faixa.ini, faixa.fim)
    lidos = [e for e in evitados if e is not None]
    if not lidos:
        return calculada, COMO_ESTIMADO
    return calculada & frozenset().union(*lidos), COMO_MEDIDO


def _impacto(publicado: Mapping[str, Any] | None) -> ImpactoNoAdaptador | None:
    if not publicado:
        return None
    medida = publicado.get("medida") or {}
    pontes = [p for p in publicado.get("pontes") or () if not p.get("cedendo")]
    return ImpactoNoAdaptador(
        pontes=len(pontes), teto=publicado.get("n_max"),
        custo_por_ponte=medida.get("custo_por_ponte"), entrada_livre=medida.get("entrada_livre"))


def censo_das_ondas(
    *,
    redes: Sequence[RedeSemFio] | None,
    vizinhos: Sequence[Mapping[str, Any]] = (),
    enlaces: Mapping[str, Mapping[str, EnlaceLido]] | None = None,
    bluez: _BluezQueLista | None = None,
    ouvidos: OuvidosNoAr | None = None,
    governador: Mapping[str, Mapping[str, Any]] | None = None,
    hz_de_entrada: Mapping[str, float | None] | None = None,
    porta_do_adaptador: Mapping[str, str] | None = None,
    no_cabo: Mapping[str, str] | None = None,
    storm: LaudoDoStorm | None = None,
    diario: Sequence[Mapping[str, Any]] | None = None,
    agora: float,
    nome_do_aparelho: Callable[[AparelhoDoBluez], str] = lambda ap: ap.nome,
) -> tuple[OndaNoAr, ...]:
    enlaces = dict(enlaces or {})
    hz = dict(hz_de_entrada or {})
    portas = dict(porta_do_adaptador or {})
    publicado = dict(governador or {})
    aparelhos = list((bluez.aparelhos() if bluez is not None else None) or ())
    por_endereco = {ap.endereco.upper(): ap for ap in aparelhos}
    ondas: list[OndaNoAr] = []

    evitados_por_adaptador = {
        ad: (frozenset().union(*m) if (m := [e.canais_evitados for e in lidos.values()
                                              if e.canais_evitados is not None]) else None)
        for ad, lidos in enlaces.items()}
    ocupantes: list[faixas_do_ar.Ocupante] = []
    for i, rede in enumerate(redes or ()):
        banda, canal = _banda_e_canal(rede.frequencia_mhz)
        canais, como = _a_faixa_do_wifi(rede, evitados_por_adaptador.values())
        chave = rede.chave or f"wifi-{i}"
        ocupantes.append(faixas_do_ar.Ocupante(id=chave, tipo="wifi", nome="Wi-Fi",
                                               banda=canais))
        ondas.append(OndaNoAr(
            tipo="wifi", nome="Wi-Fi", ligacao=LIGACAO_EM_USO, banda=banda, como=como,
            canais=canais, canal_do_wifi=canal, chave=chave, porta=rede.no,
            quedas=_quedas(rede.no, storm)))
    da_rede = {r.no for r in redes or () if r.no}
    for viz in vizinhos:
        if str(viz.get("no") or "") in da_rede:
            continue
        faixa = viz.get("banda")
        canais = (faixas_do_ar.banda_do_intervalo(int(faixa[0]), int(faixa[1]))
                  if isinstance(faixa, (list, tuple)) and len(faixa) == 2 else None)
        tipo = str(viz.get("tipo") or viz.get("sugestao_tipo") or "outro")
        chave, porta = str(viz.get("id") or ""), str(viz.get("no") or "")
        if canais is not None:
            ocupantes.append(faixas_do_ar.Ocupante(id=chave, tipo=tipo, nome=tipo, banda=canais))
        ondas.append(OndaNoAr(
            tipo=tipo, nome=str(viz.get("nome") or tipo), ligacao=LIGACAO_NA_PORTA,
            banda=BANDA_2_4_GHZ, como=COMO_DESCOBERTO if canais is not None else COMO_ESTIMADO,
            canais=canais, chave=chave, porta=porta, quedas=_quedas(porta, storm)))

    adaptadores = []
    for ad, lidos in enlaces.items():
        aparelhos_no = []
        for endereco, enlace in lidos.items():
            ap = por_endereco.get(endereco.upper())
            tipo = (tipo_do_aparelho(ap.icone, ap.classe, ap.aparencia) if ap is not None
                    else "outro")
            aparelhos_no.append(faixas_do_ar.AparelhoNoAdaptador(
                id=endereco, tipo=tipo, nome=nome_do_aparelho(ap) if ap is not None else "",
                evitados=_evitados(enlace), le=enlace.le))
        adaptadores.append(faixas_do_ar.Adaptador(
            id=ad, nome=ad, evitados=evitados_por_adaptador.get(ad),
            aparelhos=tuple(aparelhos_no)))
    regua = faixas_do_ar.montar(adaptadores, ocupantes)
    perdidos_por_dono: dict[str, dict[str, int]] = {}
    for _ad, linhas in regua.grupos:
        for linha in linhas:
            for celula in linha.celulas:
                if celula.estado == faixas_do_ar.PERDIDO:
                    por_controle = perdidos_por_dono.setdefault(celula.dono, {})
                    por_controle[linha.id] = por_controle.get(linha.id, 0) + 1
    ondas = [_com_o_que_tira(o, perdidos_por_dono) for o in ondas]

    for ad, lidos in enlaces.items():
        porta = portas.get(ad, "")
        ondas.append(OndaNoAr(
            tipo="adaptador", nome="Adaptador Bluetooth", ligacao=LIGACAO_NA_PORTA,
            banda=BANDA_2_4_GHZ, como=COMO_MEDIDO if evitados_por_adaptador.get(ad) is not None
            else COMO_ESTIMADO, canais=None, chave=ad, adaptador=ad, porta=porta,
            quedas=_quedas(porta, storm, adaptador=ad, diario=diario),
            no_adaptador=_impacto(publicado.get(ad))))
        for endereco, enlace in lidos.items():
            ap = por_endereco.get(endereco.upper())
            tipo = (tipo_do_aparelho(ap.icone, ap.classe, ap.aparencia) if ap is not None
                    else "outro")
            if enlace.le:
                canais, como = TODOS_OS_CANAIS, COMO_PELO_PADRAO
            elif enlace.canais_evitados is not None:
                canais, como = TODOS_OS_CANAIS - frozenset(enlace.canais_evitados), COMO_MEDIDO
            else:
                canais, como = None, COMO_ESTIMADO
            ondas.append(OndaNoAr(
                tipo=tipo, nome=nome_do_aparelho(ap) if ap is not None else "",
                desenho=desenho_do_aparelho(tipo, ap.classe, ap.aparencia, ap.nome, ap.uuids)
                if ap is not None else tipo,
                ligacao=LIGACAO_CONECTADA, banda=BANDA_2_4_GHZ, como=como, canais=canais,
                chave=endereco, adaptador=ad, hz_de_entrada=hz.get(endereco)))

    if ouvidos is not None:
        ouvidos.ver(aparelhos, agora)
        for ap, ha_s in ouvidos.vivos(agora):
            tipo = tipo_do_aparelho(ap.icone, ap.classe, ap.aparencia)
            le = ap.aparencia is not None
            ondas.append(OndaNoAr(
                tipo=tipo, nome=nome_do_aparelho(ap),
                desenho=desenho_do_aparelho(tipo, ap.classe, ap.aparencia, ap.nome, ap.uuids),
                ligacao=LIGACAO_OUVIDA, banda=BANDA_2_4_GHZ,
                como=COMO_PELO_PADRAO if le else COMO_ESTIMADO,
                canais=CANAIS_DO_ANUNCIO_NA_REGUA if le else None,
                chave=ap.endereco, ouvida_ha_s=round(ha_s, 1)))

    for uniq, porta in (no_cabo or {}).items():
        ondas.append(OndaNoAr(
            tipo="gamepad", nome="Controle no cabo", ligacao=LIGACAO_NA_PORTA, banda="",
            como=COMO_MEDIDO, canais=None, chave=uniq, porta=porta,
            quedas=_quedas(porta, storm)))

    ruido = perdidos_por_dono.keys() - {o.chave for o in ondas}
    for dono in sorted(d for d in ruido if faixas_do_ar.e_ruido(d)):
        canais = frozenset(c.canal for _a, linhas in regua.grupos for ln in linhas
                           for c in ln.celulas if c.dono == dono)
        ondas.append(_com_o_que_tira(OndaNoAr(
            tipo=faixas_do_ar.RUIDO, nome=faixas_do_ar.nome_do_ruido(dono),
            ligacao=LIGACAO_SEM_DONO, banda=BANDA_2_4_GHZ, como=COMO_MEDIDO, canais=canais,
            chave=dono), perdidos_por_dono))
    return tuple(ondas)


def _evitados(enlace: EnlaceLido) -> frozenset[int] | None:
    return None if enlace.canais_evitados is None else frozenset(enlace.canais_evitados)


def _com_o_que_tira(onda: OndaNoAr, perdidos: Mapping[str, Mapping[str, int]]) -> OndaNoAr:
    tirados = perdidos.get(onda.chave)
    if not tirados:
        return onda
    return replace(onda, tira_de=dict(tirados))


__all__ = [
    "BANDA_2_4_GHZ",
    "BANDA_5_GHZ",
    "BANDA_6_GHZ",
    "CANAIS_DO_ANUNCIO_NA_REGUA",
    "COMO_ANUNCIADO",
    "COMO_DESCOBERTO",
    "COMO_ESTIMADO",
    "COMO_MEDIDO",
    "COMO_PELO_PADRAO",
    "JANELA_DA_COINCIDENCIA_S",
    "LIGACAO_CONECTADA",
    "LIGACAO_EM_USO",
    "LIGACAO_NA_PORTA",
    "LIGACAO_OUVIDA",
    "LIGACAO_SEM_DONO",
    "PRAZO_DOS_OUVIDOS_S",
    "ImpactoNoAdaptador",
    "OndaNoAr",
    "OuvidosNoAr",
    "QuedasDaPorta",
    "censo_das_ondas",
    "desenho_do_aparelho",
    "tipo_do_aparelho",
]
