"""A vitrine: as extensões que existem, de um catálogo assinado, para instalar com um clique.

O ``vitrine.json`` do repositório ``hefesto-vitrine`` vem com a assinatura ao lado (minisign, o
motor das receitas da comunidade). A :class:`Vitrine` o baixa de tempos em tempos e só o guarda se
a assinatura fecha com a :data:`CHAVE_PUBLICA`; a de outra chave, o corpo trocado e o catálogo mais
velho que o guardado recusam, e sem catálogo conferido a vitrine vem vazia. A entrada torta sai
sozinha. Instalar é o instalador de sempre, do endereço da entrada, e não liga.
"""
from __future__ import annotations

import contextlib
import http.client
import json
import os
import re
import threading
import time
import urllib.request
from collections.abc import Callable, Collection
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from hefesto_dualsense4unix.mods.manifesto import CorDaExtensao, IconeDaExtensao
from hefesto_dualsense4unix.mods.minisign import AssinaturaRecusadaError, conferir_minisign
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.maquina import _CHAVE_DE_LANCADOR

logger = get_logger(__name__)

ENDERECO = "https://raw.githubusercontent.com/Hefesto-Team/hefesto-vitrine/main/"
CHAVE_PUBLICA = "RWRsvpXda7nQaYoylSuh7T/EnLZkT+oVI+Snnok9KNqlRsrhojRS+rOF"
ARQUIVO_DO_CATALOGO = "vitrine.json"
ARQUIVO_DA_ASSINATURA = "vitrine.json.minisig"
PASTA_DA_VITRINE = "vitrine"
TETO_DO_CATALOGO = 256 * 1024
TETO_DA_ASSINATURA = 1024
PRAZO_DA_REDE_S = 15.0
UMA_HORA_S = 60 * 60
UM_DIA_S = 24 * UMA_HORA_S
ENTRADAS_NO_MAXIMO = 48
CONFIANCA_DO_CATALOGO = re.compile(
    r"vitrine ([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})Z")
ENDERECO_DE_EXTENSAO = re.compile(r"https://[^\s/]+/[^\s]{1,280}\Z")

Origem = Literal["oficial", "comunidade"]


class EntradaDaVitrine(BaseModel):
    """Uma extensão do catálogo, do jeito que o cartão a mostra."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    nome: str
    versao: str
    endereco: str
    toca: str
    icone: IconeDaExtensao = "tomada"
    cor: CorDaExtensao = "purple"
    origem: Origem = "comunidade"

    @field_validator("id")
    @classmethod
    def _id_e_chave(cls, valor: str) -> str:
        if not _CHAVE_DE_LANCADOR.match(valor):
            raise ValueError("id fora da forma")
        return valor

    @field_validator("nome", "versao", "toca")  # (noqa-acento)
    @classmethod
    def _uma_linha(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor or not valor.isprintable() or len(valor) > 80:
            raise ValueError("texto fora da forma")
        return valor

    @field_validator("endereco")
    @classmethod
    def _so_https(cls, valor: str) -> str:
        if not ENDERECO_DE_EXTENSAO.fullmatch(valor):
            raise ValueError("o endereço é https")
        return valor


class Catalogo(NamedTuple):
    data: datetime
    entradas: tuple[EntradaDaVitrine, ...]


def _data_assinada(confianca: str) -> datetime:
    achado = CONFIANCA_DO_CATALOGO.fullmatch(confianca)
    if achado is None:
        raise AssinaturaRecusadaError("o catálogo assinado não traz a data da assinatura")
    try:
        return datetime.strptime(achado.group(1), "%Y-%m-%dT%H:%M:%S").replace(
            tzinfo=timezone.utc)
    except ValueError as exc:
        raise AssinaturaRecusadaError("o catálogo assinado não traz a data da assinatura") from exc


def ler_o_catalogo(bruto: bytes, minisig: bytes, chave_publica: str = CHAVE_PUBLICA) -> Catalogo:
    """As entradas e a data assinada, só depois de a assinatura fechar com o arquivo.

    Sem a data na forma ``vitrine AAAA-MM-DDTHH:MM:SSZ`` no comentário de confiança, ou com o
    corpo fora da forma, recusa com :class:`AssinaturaRecusadaError`. A entrada torta é
    descartada, e as demais, de id único, ficam, até :data:`ENTRADAS_NO_MAXIMO`.
    """
    data = _data_assinada(conferir_minisign(bruto, minisig, chave_publica))
    try:
        dados = json.loads(bruto)
        itens = dados["extensoes"] if dados.get("formato") == 1 else None  # (noqa-acento)
    except (ValueError, AttributeError, KeyError, TypeError) as exc:
        raise AssinaturaRecusadaError("o catálogo assinado não está no formato") from exc
    if not isinstance(itens, list):
        raise AssinaturaRecusadaError("o catálogo assinado não está no formato")
    entradas: dict[str, EntradaDaVitrine] = {}
    for item in itens:
        with contextlib.suppress(ValidationError, TypeError):
            entrada = EntradaDaVitrine.model_validate(item)
            if entrada.id not in entradas and len(entradas) < ENTRADAS_NO_MAXIMO:
                entradas[entrada.id] = entrada
    return Catalogo(data, tuple(entradas.values()))


def baixar_da_internet(endereco: str, teto: int) -> bytes:
    """O arquivo do repositório da vitrine, até ``teto`` bytes; passar do teto recusa."""
    if not endereco.startswith(ENDERECO):
        raise ValueError("a vitrine só baixa do repositório da vitrine")
    pedido = urllib.request.Request(endereco, headers={"User-Agent": "hefesto-dualsense4unix"})
    with urllib.request.urlopen(pedido, timeout=PRAZO_DA_REDE_S) as resposta:
        corpo: bytes = resposta.read(teto + 1)
    if len(corpo) > teto:
        raise ValueError(f"o arquivo passa de {teto} bytes")
    return corpo


def _gravar(arquivo: Path, bruto: bytes) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_name(arquivo.name + ".novo")
    temporario.write_bytes(bruto)
    os.replace(temporario, arquivo)


class Vitrine:
    """O catálogo guardado numa pasta e a busca de um novo, sem nunca bloquear a tela.

    ``entradas`` só lê o que já foi conferido e guardado, e confere de novo a cada mudança do
    arquivo; ``pedir_a_busca`` dispara a busca numa thread, uma por vez, no máximo a cada dia
    (a hora seguinte a uma busca que falhou).
    """

    def __init__(self, pasta: Path, baixar: Callable[[str, int], bytes] | None = None,
                 chave_publica: str | None = None,
                 agora: Callable[[], float] = time.time) -> None:
        self.pasta = pasta
        self._baixar: Callable[[str, int], bytes] | None = baixar
        self.chave_publica = chave_publica or CHAVE_PUBLICA
        self._agora = agora
        self._lido: tuple[tuple[int, int, int, int], Catalogo | None] | None = None
        self._tranca = threading.Lock()
        self._fio: threading.Thread | None = None
        self._proxima_busca = 0.0

    def _arquivos(self) -> tuple[Path, Path]:
        return self.pasta / ARQUIVO_DO_CATALOGO, self.pasta / ARQUIVO_DA_ASSINATURA

    def _marca(self) -> tuple[int, int, int, int]:
        try:
            a, b = (x.stat() for x in self._arquivos())
        except OSError:
            return (0, 0, 0, 0)
        return (a.st_mtime_ns, a.st_size, b.st_mtime_ns, b.st_size)

    def catalogo(self) -> Catalogo | None:
        """O catálogo guardado e conferido, ou ``None`` sem ele ou sem assinatura que feche."""
        marca = self._marca()
        if self._lido is not None and self._lido[0] == marca:
            return self._lido[1]
        achado: Catalogo | None = None
        if marca != (0, 0, 0, 0):
            arquivo, assinatura = self._arquivos()
            try:
                achado = ler_o_catalogo(arquivo.read_bytes(), assinatura.read_bytes(),
                                        self.chave_publica)
            except (OSError, AssinaturaRecusadaError) as exc:
                logger.warning("vitrine_guardada_recusada", err=str(exc))
        self._lido = (marca, achado)
        return achado

    def entradas(self) -> tuple[EntradaDaVitrine, ...]:
        achado = self.catalogo()
        return achado.entradas if achado is not None else ()

    def para_instalar(self, instaladas: Collection[str]) -> tuple[EntradaDaVitrine, ...]:
        """As entradas de que ainda não há uma extensão com o mesmo id instalada."""
        return tuple(e for e in self.entradas() if e.id not in instaladas)

    def entrada(self, mod_id: str) -> EntradaDaVitrine | None:
        return next((e for e in self.entradas() if e.id == mod_id), None)

    def atualizar(self) -> Catalogo:
        """Baixa, confere e guarda o catálogo; o que não fecha ou é mais velho que o guardado
        recusa com :class:`AssinaturaRecusadaError`, e o guardado fica como estava."""
        baixar = self._baixar or baixar_da_internet
        bruto = baixar(ENDERECO + ARQUIVO_DO_CATALOGO, TETO_DO_CATALOGO)
        minisig = baixar(ENDERECO + ARQUIVO_DA_ASSINATURA, TETO_DA_ASSINATURA)
        novo = ler_o_catalogo(bruto, minisig, self.chave_publica)
        guardado = self.catalogo()
        if guardado is not None and novo.data < guardado.data:
            raise AssinaturaRecusadaError("o catálogo é mais velho que o guardado")
        arquivo, assinatura = self._arquivos()
        _gravar(arquivo, bruto)
        _gravar(assinatura, minisig)
        return novo

    def _buscar(self) -> None:
        try:
            self.atualizar()
            proxima = self._agora() + UM_DIA_S
        except (OSError, ValueError, http.client.HTTPException) as exc:
            logger.info("vitrine_nao_veio", err=str(exc))
            proxima = self._agora() + UMA_HORA_S
        with self._tranca:
            self._proxima_busca = proxima
            self._fio = None

    def pedir_a_busca(self) -> bool:
        """Dispara a busca se já é hora e não há outra em curso; devolve se disparou."""
        with self._tranca:
            if self._fio is not None or self._agora() < self._proxima_busca:
                return False
            self._fio = threading.Thread(target=self._buscar, name="vitrine-busca", daemon=True)
            self._fio.start()
            return True

    def esperar_a_busca(self, prazo_s: float = 10.0) -> None:
        fio = self._fio
        if fio is not None:
            fio.join(prazo_s)
