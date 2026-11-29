"""As extensões que o install traz de um endereço git, ao lado das de fábrica que moram no pacote.

A lista é dado (``de_fabrica_por_endereco.json``), nunca código: o produto não conhece o nome de
extensão nenhuma. Trazer é idempotente. A que falta se instala do endereço e se liga quando a lista
manda, mesmo se substitui uma desligada: vale o registro DESTA extensão, e a que quem usa desligou
fica desligada. A que nasceu desligada pela regra antiga se liga uma vez. A que veio de um endereço
antigo passa a apontar para o novo. Aviso nunca se aceita por quem usa: a que pede aviso fica
desligada. A que quem usa removeu não volta sozinha: as trazidas e as revistas ficam ao lado do
registro, e só o pedido explícito (``de_novo``, o ``--de-novo`` do comando) a traz; o boot
nunca o faz.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from hefesto_dualsense4unix.mods.instalador import (
    AvisoParaVerError,
    InstalacaoRecusadaError,
    Lugares,
    anotar_o_gesto,
    instalar,
    ler_registro,
    ligar,
    manifesto_instalado,
    mudar_o_registro,
)
from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim

ARQUIVO = Path(__file__).resolve().parent / "de_fabrica_por_endereco.json"
TRAZIDAS = "mods-de-fabrica.json"
REVISTAS = "revistas"
FRASE_DA_REMOVIDA = "Quem usa a removeu; não volta sozinha."
VERBO = "de-fabrica"

def frase_da_removida(mod_id: str) -> str:
    """A frase da extensão de fábrica removida: por que não volta e o gesto que a traz."""
    return (f"{FRASE_DA_REMOVIDA} Para trazer de novo: "
            f"hefesto-dualsense4unix mod de-fabrica --de-novo {mod_id}")


OQueFez = Literal["instalada", "ligada", "ja_estava", "endereco_novo", "recusada", "removida"]


class DeFabrica(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    endereco: str
    enderecos_antigos: list[str] = []
    ligar: bool = True


@dataclass(frozen=True)
class Feito:
    id: str
    o_que: OQueFez
    frase: str = ""


def ler(arquivo: Path = ARQUIVO) -> list[DeFabrica]:
    try:
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
        return [DeFabrica.model_validate(linha)
                for linha in bruto["extensoes"]]  # (noqa-acento)
    except (OSError, ValueError, KeyError, TypeError, ValidationError) as exc:
        raise InstalacaoRecusadaError(f"A lista {arquivo.name} não pôde ser lida.") from exc


def _o_mesmo(a: str, b: str) -> bool:
    def limpo(endereco: str) -> str:
        return endereco.strip().removesuffix("/").removesuffix(".git").lower()

    return limpo(a) == limpo(b)


def _caminho_das_trazidas(lg: Lugares) -> Path:
    return lg.registro.with_name(TRAZIDAS)


def _anotadas(lg: Lugares, chave: str) -> set[str]:
    try:
        bruto = json.loads(_caminho_das_trazidas(lg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    ids = bruto.get(chave) if isinstance(bruto, dict) else None
    return {str(i) for i in ids} if isinstance(ids, list) else set()


def _trazidas(lg: Lugares) -> set[str]:
    return _anotadas(lg, "trazidas")


def _anotar(lg: Lugares, mod_id: str) -> None:
    trazidas, revistas = _trazidas(lg), _anotadas(lg, REVISTAS)
    if mod_id in trazidas and mod_id in revistas:
        return
    alvo = _caminho_das_trazidas(lg)
    anotar_o_gesto(lg, VERBO, [mod_id], tocados=[alvo])
    alvo.parent.mkdir(parents=True, exist_ok=True)
    provisorio = alvo.with_suffix(".tmp")
    provisorio.write_text(json.dumps({"trazidas": sorted(trazidas | {mod_id}),
                                      REVISTAS: sorted(revistas | {mod_id})}), encoding="utf-8")
    provisorio.replace(alvo)


def _uma(item: DeFabrica, lg: Lugares, instalar_: Callable[..., Any],
         ligar_: Callable[..., Any], de_novo: bool = False) -> Feito:
    feito = _trazer_uma(item, lg, instalar_, ligar_, de_novo)
    if feito.o_que not in ("recusada", "removida"):
        _anotar(lg, item.id)
    return feito


def _ligar(item: DeFabrica, lg: Lugares, ligar_: Callable[..., Any], permissoes: list[str],
           sem_ligar: OQueFez) -> Feito:
    try:
        ligar_(item.id, permissoes_vistas=permissoes, aviso_visto="", lugares=lg)
    except AvisoParaVerError as aviso:
        return Feito(item.id, sem_ligar, aviso.frase)
    except InstalacaoRecusadaError as exc:
        return Feito(item.id, sem_ligar, exc.frase)
    return Feito(item.id, "ligada")


def _nasceu_desligada(item: DeFabrica, lg: Lugares, entrada: Any) -> bool:
    """A que a regra antiga deixou desligada: trazida, nunca revista e nunca ligada desde a
    instalação (desligar guarda o ``ligada_em``)."""
    return (item.ligar and not entrada.ligada and not entrada.ligada_em
            and item.id in _trazidas(lg) and item.id not in _anotadas(lg, REVISTAS))


def _trazer_uma(item: DeFabrica, lg: Lugares, instalar_: Callable[..., Any],
                ligar_: Callable[..., Any], de_novo: bool = False) -> Feito:
    registro = ler_registro(lg.registro)
    entrada = registro.get(item.id)
    if entrada is None and item.id in _trazidas(lg):
        if not de_novo:
            return Feito(item.id, "removida", frase_da_removida(item.id))
        anotar_o_gesto(lg, VERBO, [item.id], tocados=[lg.registro])
    if entrada is not None:
        o_que: OQueFez = "ja_estava"
        if entrada.origem != "local" and any(
                _o_mesmo(entrada.endereco, antigo) for antigo in item.enderecos_antigos):
            entrada.endereco = item.endereco
            anotar_o_gesto(lg, VERBO, [item.id], tocados=[lg.registro])
            mudar_o_registro(lg, lambda lido: setattr(lido[item.id], "endereco", item.endereco)
                             if item.id in lido else None)
            o_que = "endereco_novo"
        if not _nasceu_desligada(item, lg, entrada):
            return Feito(item.id, o_que)
        try:
            permissoes = pedidos_do_sim(manifesto_instalado(item.id, lugares=lg))
        except InstalacaoRecusadaError as exc:
            return Feito(item.id, o_que, exc.frase)
        return _ligar(item, lg, ligar_, permissoes, o_que)
    try:
        resultado = instalar_(item.endereco, lugares=lg, aviso_visto=None)
    except InstalacaoRecusadaError as exc:
        return Feito(item.id, "recusada", exc.frase)
    if resultado.entrada.ligada:
        return Feito(item.id, "ligada")
    if not item.ligar:
        return Feito(item.id, "instalada")
    return _ligar(item, lg, ligar_, pedidos_do_sim(resultado.manifesto), "instalada")


def trazer(*, lugares: Lugares | None = None, arquivo: Path = ARQUIVO,
           instalar_: Callable[..., Any] = instalar,
           ligar_: Callable[..., Any] = ligar,
           de_novo: Collection[str] = ()) -> list[Feito]:
    """Traz cada extensão da lista; a que falha não segura as outras.

    ``de_novo`` são os ids que quem usa pediu trazer mesmo removidos; só eles passam pela recusa
    da removida, e id fora da lista recusa o pedido inteiro, antes de tocar em qualquer uma.
    """
    lg = lugares or Lugares.do_xdg()
    itens = ler(arquivo)
    conhecidos = {item.id for item in itens}
    for pedido in de_novo:
        if pedido not in conhecidos:
            limpo = "".join(c for c in str(pedido) if c.isprintable())[:64]
            raise InstalacaoRecusadaError(f"«{limpo}» não está na lista de fábrica.")
    return [_uma(item, lg, instalar_, ligar_, item.id in de_novo) for item in itens]


__all__ = [
    "ARQUIVO", "FRASE_DA_REMOVIDA", "TRAZIDAS", "DeFabrica", "Feito", "frase_da_removida", "ler",
    "trazer",
]
