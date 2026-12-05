"""O perfil da comunidade de UM jogo, buscado só pelo gesto de quem usa.

D-0512-OS-PERFIS-DA-COMUNIDADE-MORAM-NAS-RECEITAS-E-SE-BUSCAM-PELO-GESTO. O índice assinado do
repositório das receitas lista os perfis em ``perfis`` (``perfis/steam_app_<id>/<nome>.json``,
com o tamanho e a soma SHA-256). A busca confere a assinatura com a chave das receitas, baixa só o
perfil do appid pedido e o entrega a ``loader.aplicar_a_ponte_da_comunidade``; com o
``steam_input``, o appid entra na lista do Steam Input pelo dono da lista, sem tirar nada. Nada se
guarda: o índice e o perfil vivem só durante o gesto. Rede caída, índice ilegível ou perfil torto
não escrevem nada.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from hefesto_dualsense4unix.mods.minisign import AssinaturaRecusadaError, conferir_minisign
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import appid_do_perfil_da_comunidade
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

ENDERECO = "https://raw.githubusercontent.com/Hefesto-Team/hefesto-receitas-imersao/main/"
CHAVE_PUBLICA = "RWRsvpXda7nQaYoylSuh7T/EnLZkT+oVI+Snnok9KNqlRsrhojRS+rOF"
ARQUIVO_DO_INDICE = "indice.json"
ARQUIVO_DA_ASSINATURA = "indice.json.minisig"
TETO_DO_INDICE = 512 * 1024
TETO_DA_ASSINATURA = 1024
TETO_DO_PERFIL = 64 * 1024
PRAZO_DA_REDE_S = 15.0
NOTA_DA_COMUNIDADE = "trazido da comunidade com o perfil do jogo"
CONFIANCA_DO_INDICE = re.compile(r"indice \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
CAMINHO_DO_PERFIL = re.compile(r"perfis/(steam_app_\d{1,10})/[a-z0-9][a-z0-9-]{0,63}\.json")
SHA256 = re.compile(r"[0-9a-f]{64}")

Baixar = Callable[[str, int], bytes]

DesfechoDaBusca = Literal[
    "criada", "aplicada", "recusada", "sem_ponte", "ja_tem_ponte", "ja_tem_perfil",
    "nao_publicado", "sem_rede", "indice_recusado",
]


FRASES_DA_BUSCA: dict[str, str] = {
    "criada": "O jogo ganhou o perfil da comunidade",
    "aplicada": "O perfil do jogo ganhou o que a comunidade confirmou",
    "recusada": "O perfil da comunidade não serve para este jogo",
    "sem_ponte": "O perfil da comunidade não traz nada para este jogo",
    "ja_tem_ponte": "O jogo já tem o modo escolhido aqui",
    "ja_tem_perfil": "O jogo já tem um perfil feito aqui",
    "nao_publicado": "A comunidade ainda não tem perfil para este jogo",
    "sem_rede": "A comunidade não respondeu; nada mudou",
    "indice_recusado": "A lista da comunidade não confere; nada mudou",
}


@dataclass(frozen=True)
class EntradaDoPerfil:
    """Um perfil que o índice assinado lista."""

    chave: str
    arquivo: str
    tamanho: int
    sha256: str


@dataclass(frozen=True)
class BuscaDaComunidade:
    """O desfecho do gesto: o da ponte (``loader.PonteDaComunidade``) ou o da busca."""

    appid: str
    desfecho: DesfechoDaBusca
    arquivo: str = ""
    motivo: str = ""
    lista_do_steam_input: str = ""


def baixar_da_internet(endereco: str, teto: int) -> bytes:
    """O arquivo do repositório das receitas, até ``teto`` bytes; passar do teto recusa."""
    if not endereco.startswith(ENDERECO):
        raise ValueError("a busca só baixa do repositório das receitas")
    pedido = urllib.request.Request(endereco, headers={"User-Agent": "hefesto-dualsense4unix"})
    with urllib.request.urlopen(pedido, timeout=PRAZO_DA_REDE_S) as resposta:
        corpo: bytes = resposta.read(teto + 1)
    if len(corpo) > teto:
        raise ValueError(f"o arquivo passa de {teto} bytes")
    return corpo


def perfis_do_indice(
    bruto: bytes, minisig: bytes, chave_publica: str = CHAVE_PUBLICA
) -> tuple[EntradaDoPerfil, ...]:
    """Os perfis do índice, só depois de a assinatura fechar; a entrada torta cai calada.

    Assinatura que não fecha, sem a data no comentário de confiança ou corpo fora do formato
    levantam :class:`AssinaturaRecusadaError`.
    """
    if not CONFIANCA_DO_INDICE.fullmatch(conferir_minisign(bruto, minisig, chave_publica)):
        raise AssinaturaRecusadaError("o índice assinado não traz a data da assinatura")
    try:
        dados = json.loads(bruto)
        itens = dados.get("perfis", []) if dados.get("formato") == 1 else None
    except (ValueError, AttributeError) as exc:
        raise AssinaturaRecusadaError("o índice assinado não está no formato") from exc
    if not isinstance(itens, list):
        raise AssinaturaRecusadaError("o índice assinado não está no formato")
    entradas: list[EntradaDoPerfil] = []
    for item in itens:
        with contextlib.suppress(KeyError, TypeError, ValueError):
            achado = CAMINHO_DO_PERFIL.fullmatch(item["arquivo"])
            tamanho = item["tamanho"]
            if (achado and achado.group(1) == item["chave"] and SHA256.fullmatch(item["sha256"])
                    and isinstance(tamanho, int) and 0 < tamanho <= TETO_DO_PERFIL):
                entradas.append(
                    EntradaDoPerfil(item["chave"], item["arquivo"], tamanho, item["sha256"]))
    return tuple(entradas)


def _o_perfil_publicado(appid: str, baixar: Baixar) -> dict[str, object] | BuscaDaComunidade:
    """O perfil do appid conferido pela assinatura, pela soma e pelo jogo, ou o que barra."""
    try:
        indice = baixar(ENDERECO + ARQUIVO_DO_INDICE, TETO_DO_INDICE)
        minisig = baixar(ENDERECO + ARQUIVO_DA_ASSINATURA, TETO_DA_ASSINATURA)
        entrada = next((e for e in perfis_do_indice(indice, minisig, CHAVE_PUBLICA)
                        if e.chave == f"steam_app_{appid}"), None)
        if entrada is None:
            return BuscaDaComunidade(appid, "nao_publicado")
        bruto = baixar(ENDERECO + entrada.arquivo, TETO_DO_PERFIL)
    except AssinaturaRecusadaError as exc:
        logger.warning("perfis_da_comunidade_indice_recusado", appid=appid, err=str(exc)[:120])
        return BuscaDaComunidade(appid, "indice_recusado", motivo=str(exc))
    except (OSError, ValueError) as exc:
        logger.info("perfis_da_comunidade_sem_rede", appid=appid, err=str(exc)[:120])
        return BuscaDaComunidade(appid, "sem_rede", motivo=type(exc).__name__)
    if len(bruto) != entrada.tamanho or hashlib.sha256(bruto).hexdigest() != entrada.sha256:
        return BuscaDaComunidade(appid, "indice_recusado", entrada.arquivo,
                                 "o perfil não é o que o índice assinou")
    try:
        dados = json.loads(bruto)
    except (ValueError, UnicodeDecodeError):
        return BuscaDaComunidade(appid, "recusada", entrada.arquivo, "o perfil não se lê")
    if not isinstance(dados, dict) or appid_do_perfil_da_comunidade(dados) != appid:
        return BuscaDaComunidade(appid, "recusada", entrada.arquivo, "o perfil é de outro jogo")
    return dados


def buscar_o_perfil_da_comunidade(
    appid: str,
    *,
    baixar: Baixar | None = None,
    dest_dir: Path | None = None,
    home: Path | None = None,
    lista_do_steam_input: Path | None = None,
) -> BuscaDaComunidade:
    """O gesto de UM jogo: busca, confere e aplica só onde o jogo não tem escolha aqui.

    O jogo com perfil próprio ou com ponte daqui não baixa nada. NUNCA LEVANTA: quem chama é o
    gesto de quem usa.
    """
    alvo = str(appid).strip()
    if not alvo.isdigit():
        return BuscaDaComunidade(alvo, "recusada", motivo="o jogo não é da Steam")
    barrado = loader.o_que_barra_a_comunidade(alvo, dest_dir)
    if barrado is not None:
        return BuscaDaComunidade(alvo, barrado.desfecho, barrado.arquivo, barrado.motivo)
    publicado = _o_perfil_publicado(alvo, baixar or baixar_da_internet)
    if isinstance(publicado, BuscaDaComunidade):
        return publicado
    ponte = loader.aplicar_a_ponte_da_comunidade(publicado, dest_dir, home=home)
    lista = ""
    if ponte.desfecho in ("criada", "aplicada") and ponte.steam_input:
        from hefesto_dualsense4unix.integrations import steam_launch_options as slo

        lista = slo.add_appid_to_steam_input_allowlist(
            alvo, path=lista_do_steam_input, nota=NOTA_DA_COMUNIDADE)
    return BuscaDaComunidade(alvo, ponte.desfecho, ponte.arquivo, ponte.motivo, lista)


__all__ = [
    "FRASES_DA_BUSCA",
    "BuscaDaComunidade",
    "EntradaDoPerfil",
    "baixar_da_internet",
    "buscar_o_perfil_da_comunidade",
    "perfis_do_indice",
]
