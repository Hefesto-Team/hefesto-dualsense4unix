from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from hefesto_dualsense4unix.integrations import (
    eleicao_de_microfone,
    porta_do_som,
    quem_o_jogo_le,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import (
    PREFIXO_SOURCE_CANAL_DO_MIC,
    PREFIXO_SOURCE_DA_CONVERSA,
    PREFIXO_SOURCE_PONTE_BT,
    CasamentoUSB,
    escolher_fonte,
    fonte_crua_da_voz,
    fontes_dualsense,
    sem_os_nos_nossos,
    sufixo_do_canal_do_mic,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


def _rodar(argv: list[str]) -> tuple[int, str]:
    return eleicao_de_microfone._rodar(argv)


def casamento_usb_agora(uniqs: list[str]) -> CasamentoUSB | None:
    return eleicao_de_microfone.casamento_usb_agora(uniqs)

MARCA_HEFESTO = "hefesto"

PREFIXO_PROPRIEDADE_HEFESTO = "hefesto."

CHAVE_DO_MODO_DE_PICO = "resample.peaks"

_MAX_ANCESTRAIS = 6


@dataclass(frozen=True)
class StreamDeCaptura:
    indice: int
    fonte: int
    corked: bool
    props: dict[str, str] = field(default_factory=dict)

    @property
    def nome_do_cliente(self) -> str:
        for chave in ("application.name", "node.name", "media.name"):
            valor = self.props.get(chave, "").strip()
            if valor:
                return valor
        return ""

    @property
    def pid(self) -> int | None:
        bruto = self.props.get("application.process.id", "").strip()
        try:
            return int(bruto)
        except ValueError:
            return None


@dataclass(frozen=True)
class LeituraDeOuvintes:
    por_uniq: dict[str, list[str]] = field(default_factory=dict)
    pausados_por_uniq: dict[str, list[str]] = field(default_factory=dict)
    sem_canal: tuple[str, ...] = ()
    lida: bool = True

    def alguem_ouve(self, uniq: str) -> bool | None:
        if not self.lida or uniq not in self.por_uniq:
            return None
        return bool(self.por_uniq[uniq])


def nomes_de_fonte_por_indice(saida_pactl: str) -> dict[int, str]:
    mapa: dict[int, str] = {}
    for linha in saida_pactl.splitlines():
        partes = linha.split("\t")
        if len(partes) < 2:
            continue
        try:
            indice = int(partes[0].strip())
        except ValueError:
            continue
        nome = partes[1].strip()
        if nome:
            mapa[indice] = nome
    return mapa


def streams_de_captura(saida_pactl: str) -> list[StreamDeCaptura]:
    saidas: list[StreamDeCaptura] = []
    for fluxo in porta_do_som.fluxos_do_texto(saida_pactl):
        if not fluxo.alvo.isdigit():
            continue
        saidas.append(
            StreamDeCaptura(
                indice=fluxo.indice,
                fonte=int(fluxo.alvo),
                corked=bool(fluxo.corked),
                props=dict(fluxo.propriedades),
            )
        )
    return saidas


_NOMES_DE_NO_DESTA_CASA = (PREFIXO_SOURCE_CANAL_DO_MIC, PREFIXO_SOURCE_PONTE_BT)


def _sem_os_nossos_nomes_de_no(cmdline: str) -> str:
    for prefixo in _NOMES_DE_NO_DESTA_CASA:
        cmdline = cmdline.replace(prefixo.lower(), "")
    return cmdline


def _cmdline(pid: int, raiz_proc: Path) -> str:
    try:
        bruto = (raiz_proc / str(pid) / "cmdline").read_bytes()
    except OSError:
        return ""
    return bruto.replace(b"\0", b" ").decode("utf-8", "replace").lower()


def _ppid(pid: int, raiz_proc: Path) -> int | None:
    try:
        stat = (raiz_proc / str(pid) / "stat").read_text(encoding="utf-8")
    except OSError:
        return None
    _, _, resto = stat.rpartition(")")
    campos = resto.split()
    if len(campos) < 2:
        return None
    try:
        return int(campos[1])
    except ValueError:
        return None


def descende_do_hefesto(pid: int | None, raiz_proc: Path | str = "/proc") -> bool:
    if pid is None:
        return False
    raiz = Path(raiz_proc)
    atual: int | None = pid
    for _ in range(_MAX_ANCESTRAIS):
        if atual is None or atual <= 1:
            return False
        if MARCA_HEFESTO in _sem_os_nossos_nomes_de_no(_cmdline(atual, raiz)):
            return True
        atual = _ppid(atual, raiz)
    return False


def e_stream_do_hefesto(stream: StreamDeCaptura, raiz_proc: Path | str = "/proc") -> bool:
    props = stream.props
    for chave, valor in props.items():
        if chave.lower().startswith(PREFIXO_PROPRIEDADE_HEFESTO) and valor.strip():
            return True
    if MARCA_HEFESTO in props.get("application.id", "").lower():
        return True
    if MARCA_HEFESTO in stream.nome_do_cliente.lower():
        return True
    if MARCA_HEFESTO in props.get("node.name", "").lower():
        return True
    if props.get(CHAVE_DO_MODO_DE_PICO, "").strip().lower() == "true":
        return True
    return descende_do_hefesto(stream.pid, raiz_proc)


def _fonte_do_fluxo(stream: StreamDeCaptura, nomes: dict[int, str]) -> str:
    from hefesto_dualsense4unix.integrations import microfone_filtrado

    return nomes.get(stream.fonte, "") or microfone_filtrado.conversa_do_fluxo(
        stream.props.get("object.id", ""))


def ouvintes_por_fonte(
    saida_source_outputs: str,
    saida_sources_short: str,
    raiz_proc: Path | str = "/proc",
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    nomes = nomes_de_fonte_por_indice(saida_sources_short)
    ouvindo: dict[str, list[str]] = {}
    pausados: dict[str, list[str]] = {}
    for stream in streams_de_captura(saida_source_outputs):
        nome_da_fonte = _fonte_do_fluxo(stream, nomes)
        if not nome_da_fonte:
            continue
        if e_stream_do_hefesto(stream, raiz_proc):
            continue
        alvo = pausados if stream.corked else ouvindo
        alvo.setdefault(nome_da_fonte, []).append(stream.nome_do_cliente)
    return ouvindo, pausados


_JA_VISTOS: dict[tuple[int, int | None], bool] = {}


def e_do_jogo(stream: StreamDeCaptura, raiz_proc: Path | str = "/proc") -> bool:
    if quem_o_jogo_le._e_do_wine(stream.props.get("application.process.binary", "")):
        return True
    if stream.pid is None:
        return False
    raiz = Path(raiz_proc)
    try:
        nome = (raiz / str(stream.pid) / "comm").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return False
    return quem_o_jogo_le.conta_como_jogo(
        nome, _cmdline(stream.pid, raiz), pid=stream.pid, meu_pid=os.getpid(), raiz_proc=str(raiz))


def _fluxos_e_fontes() -> tuple[str, str] | None:
    saida = porta_do_som.ler_a_lista("source-outputs", _ler_se_respondeu)
    curta = _ler_se_respondeu(["pactl", "list", "sources", "short"])
    if saida is None or curta is None or porta_do_som.lista_do_json(saida) is None:
        return None
    return saida, curta


def ninguem_ouve(fonte: str) -> bool:
    lido = _fluxos_e_fontes()
    return lido is not None and not any(fonte in quem for quem in ouvintes_por_fonte(*lido))


def conversas_por_fonte(raiz_proc: Path | str = "/proc") -> dict[str, list[str]] | None:
    lido = _fluxos_e_fontes()
    if lido is None:
        return None
    saida, curta = lido
    nomes = nomes_de_fonte_por_indice(curta)
    vistos: dict[tuple[int, int | None], bool] = {}
    conversas: dict[str, list[str]] = {}
    for stream in streams_de_captura(saida):
        chave = (stream.indice, stream.pid)
        if chave not in _JA_VISTOS:
            _JA_VISTOS[chave] = not (
                e_stream_do_hefesto(stream, raiz_proc) or e_do_jogo(stream, raiz_proc))
        vistos[chave] = _JA_VISTOS[chave]
        fluxo = stream.props.get("object.id", "")
        if vistos[chave] and fluxo and not stream.corked:
            conversas.setdefault(_fonte_do_fluxo(stream, nomes), []).append(fluxo)
    _JA_VISTOS.clear()
    _JA_VISTOS.update(vistos)
    return conversas


def _os_nos_que_carregam_a_voz(
    no_do_controle: str,
    fontes: list[str],
    uniq: str,
    uniqs: list[str],
    usb: CasamentoUSB | None,
) -> list[str]:
    nos = [no_do_controle]
    cru = fonte_crua_da_voz(no_do_controle)
    if cru not in nos:
        nos.append(cru)
    marca = sufixo_do_canal_do_mic(cru)
    if marca:
        nos.append(f"{PREFIXO_SOURCE_DA_CONVERSA}{marca}")
    do_kernel = escolher_fonte(sem_os_nos_nossos(fontes), uniq, uniqs, usb)
    if do_kernel is not None and do_kernel not in nos:
        nos.append(do_kernel)
    return nos


def _ler_se_respondeu(argv: list[str]) -> str | None:
    rc, saida = _rodar(argv)
    return saida if rc == 0 else None


def quem_ouve_agora(
    uniqs: list[str], raiz_proc: Path | str = "/proc"
) -> dict[str, list[str]] | None:
    leitura = ler_quem_ouve(uniqs, raiz_proc)
    return leitura.por_uniq if leitura.lida else None


def ler_quem_ouve(
    uniqs: list[str], raiz_proc: Path | str = "/proc"
) -> LeituraDeOuvintes:
    if not uniqs:
        return LeituraDeOuvintes(lida=True)

    saida_so = porta_do_som.ler_a_lista("source-outputs", _ler_se_respondeu)
    if saida_so is None or porta_do_som.lista_do_json(saida_so) is None:
        logger.debug("pactl list source-outputs sem JSON: não sei quem ouve")
        return LeituraDeOuvintes(lida=False)

    rc_short, saida_short = _rodar(["pactl", "list", "sources", "short"])
    if rc_short != 0:
        logger.debug("pactl list sources short falhou (rc=%s): não sei quem ouve", rc_short)
        return LeituraDeOuvintes(lida=False)

    fontes = fontes_dualsense(saida_short)
    if not fontes:
        return LeituraDeOuvintes(sem_canal=tuple(uniqs), lida=True)

    ouvindo, pausados = ouvintes_por_fonte(saida_so, saida_short, raiz_proc)
    usb = casamento_usb_agora(uniqs)

    por_uniq: dict[str, list[str]] = {}
    pausados_por_uniq: dict[str, list[str]] = {}
    sem_canal: list[str] = []
    for uniq in uniqs:
        fonte = escolher_fonte(fontes, uniq, uniqs, usb)
        if fonte is None:
            sem_canal.append(uniq)
            continue
        nos = _os_nos_que_carregam_a_voz(fonte, fontes, uniq, uniqs, usb)
        por_uniq[uniq] = [nome for no in nos for nome in ouvindo.get(no, ())]
        pausados_por_uniq[uniq] = [nome for no in nos for nome in pausados.get(no, ())]
    return LeituraDeOuvintes(
        por_uniq=por_uniq,
        pausados_por_uniq=pausados_por_uniq,
        sem_canal=tuple(sem_canal),
        lida=True,
    )


__all__ = [
    "CHAVE_DO_MODO_DE_PICO",
    "MARCA_HEFESTO",
    "PREFIXO_PROPRIEDADE_HEFESTO",
    "LeituraDeOuvintes",
    "StreamDeCaptura",
    "conversas_por_fonte",
    "descende_do_hefesto",
    "e_do_jogo",
    "e_stream_do_hefesto",
    "ler_quem_ouve",
    "ninguem_ouve",
    "nomes_de_fonte_por_indice",
    "ouvintes_por_fonte",
    "quem_ouve_agora",
    "streams_de_captura",
]
