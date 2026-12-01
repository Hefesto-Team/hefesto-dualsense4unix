#!/usr/bin/env python3
"""As correções de vídeo que o motor do jogo pede: reconhecidas pelo disco, postas pela tabela.

O dado é `docs/data/correcoes-de-video.csv`; o jogo se reconhece pelo `.pck` (`GDPC` e `ECFG`); a
linha entra por `opcoes_por_jogo.definir`, o único dono, e o registro `correcoes-de-video.json` a
separa do que a pessoa escreveu, que vence sempre. Fontes:
docs/research/2026-12-01-correcoes-de-video-pelo-motor.md.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import json
import math
import mmap
import os
import re
import struct
import sys
import time
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from . import opcoes_por_jogo as opj
    from .proton_pin import (
        _chave,
        _lido_do_appinfo,
        cache_de_apps_da_raiz,
        default_config_vdf,
        default_steam_root,
        extract_compat_tool_mapping,
    )
    from .steam_launch_options import (
        _vdf_unescape,
        discover_vdfs,
        ler_jogos_sem_wrapper,
        pastas_steamapps,
        sem_o_atalho,
    )
    from .vigia_do_jogo_novo import _RECUSAS, caminho_do_interruptor
except ImportError:  # pragma: no cover
    import opcoes_por_jogo as opj  # type: ignore[no-redef]
    from proton_pin import (  # type: ignore[no-redef]
        _chave,
        _lido_do_appinfo,
        cache_de_apps_da_raiz,
        default_config_vdf,
        default_steam_root,
        extract_compat_tool_mapping,
    )
    from steam_launch_options import (  # type: ignore[no-redef]
        _vdf_unescape,
        discover_vdfs,
        ler_jogos_sem_wrapper,
        pastas_steamapps,
        sem_o_atalho,
    )
    from vigia_do_jogo_novo import (  # type: ignore[no-redef]
        _RECUSAS,
        caminho_do_interruptor,
    )

_RAIZ = Path(__file__).resolve().parents[3]


def _do_repo(relpath: str) -> Path:
    """Onde ESTA instalação pôs o arquivo de dados: o clone, o `share/` ou o usuário."""
    try:
        from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo
    except ImportError:  # pragma: no cover
        return _RAIZ / relpath
    return encontrar_arquivo_do_repo(relpath) or _RAIZ / relpath


TABELA_DE_REGRAS = _do_repo("docs/data/correcoes-de-video.csv")
TABELA_DE_PLACAS = _do_repo("docs/data/placas-que-forcam-o-angle.csv")

REGISTRO_BASENAME = "correcoes-de-video.json"
INTERRUPTOR = "correcoes_de_video_automaticas"
PASTA_DO_DRM = Path("/sys/class/drm")

ORIGEM_REGRA = "regra"
ORIGEM_ADOTADA = "adotada"
SEM_OPCOES = "%command%"

MAGIA_DO_PCK = b"GDPC"
MAGIA_DO_PROJETO = b"ECFG"
TETO_DE_CHAVES = 100_000
TETO_DE_TENTATIVAS = 8
TETO_DO_LOG = 2_000_000
PROFUNDIDADE_DA_BUSCA = 3
TIPO_BOOL = 1
TIPO_TEXTO = 4

VENDOR_AMD = 0x1002
VENDOR_NVIDIA = 0x10DE

_VIDEO_NA_LINHA = re.compile(r"--rendering-(?:driver|method)|PROTON_USE_WINED3D|PROTON_NO_D3D1[01]")
_LOG_DIZ_ANGLE = re.compile(r"switching to ANGLE|OpenGL API.*ANGLE", re.IGNORECASE)
_PLACA = re.compile(r"^card[0-9]+$")

ATOS_QUIETOS = frozenset({"lapide_antiga", "linha_sua", "ja_tem_video"})

PLACA_TODAS = "todas"
PLACA_AMD = "amd"
PLACA_FORA_DA_LISTA = "exceto-lista-angle"
PLACA_DA_LISTA = "lista-angle"
CHAVE_DO_RECUO_AO_ANGLE = "rendering/gl_compatibility/fallback_to_angle"
VERSAO_QUE_PULA_A_LISTA_NO_WINE = (4, 6)
LUGAR_DO_ARGUMENTO = "depois"
_EXECUTAVEL_DO_WINDOWS = (".exe", ".bat", ".cmd")


@dataclass(frozen=True)
class Condicao:
    """Uma condição sobre o bloco ``ECFG``: a primeira chave que o projeto grava, ou o padrão."""

    chaves: tuple[str, ...]
    padrao: str | None
    valores: frozenset[str]


@dataclass(frozen=True)
class Degrau:
    """Uma linha de uma regra: o que a tabela recebe e em que placa vale."""

    regra: str
    degrau: int
    lugar: str
    texto: str
    placa: str
    fonte: str
    confianca: str


@dataclass(frozen=True)
class Regra:
    """A assinatura de um jogo e os degraus de correção, em ordem."""

    id: str
    motor: str
    versao_minima: tuple[int, int]
    condicoes: tuple[Condicao, ...]
    degraus: tuple[Degrau, ...]


@dataclass(frozen=True)
class Projeto:
    """O que o ``.pck`` diz: a versão do motor e o ``ECFG`` (``None`` se não se lê)."""

    pck: Path
    embutido: bool
    versao: tuple[int, int, int]
    tamanho: int
    mtime_ns: int
    config: dict[str, str] | None


@dataclass(frozen=True)
class Casamento:
    """Uma regra que casa com um jogo, o degrau por onde começa e o que o projeto disse."""

    regra: Regra
    degrau: Degrau
    projeto: Projeto
    motivos: tuple[str, ...]


def _condicao(texto: str) -> Condicao | None:
    esquerda, igual, direita = texto.partition("=")
    if not igual or not esquerda.strip() or not direita.strip():
        return None
    nomes, _, padrao = esquerda.partition(":")
    chaves = tuple(n.strip() for n in nomes.split("|") if n.strip())
    valores = frozenset(v.strip() for v in direita.split("/") if v.strip())
    if not chaves or not valores:
        return None
    return Condicao(chaves, padrao.strip() or None, valores)


def _linhas_do_dado(caminho: Path) -> list[dict[str, str]]:
    try:
        texto = caminho.read_text(encoding="utf-8")
    except OSError:
        return []
    vivas = [lin for lin in texto.splitlines() if lin.strip() and not lin.lstrip().startswith("#")]
    return [dict(linha) for linha in csv.DictReader(vivas)]


def regras(tabela: Path | None = None) -> tuple[Regra, ...]:
    """As regras do dado, na ordem do arquivo; linha torta custa só a linha."""
    por_id: dict[str, list[dict[str, str]]] = {}
    for linha in _linhas_do_dado(tabela if tabela is not None else TABELA_DE_REGRAS):
        if linha.get("id") and (linha.get("degrau") or "").isdigit() and linha.get("texto"):
            por_id.setdefault(linha["id"].strip(), []).append(linha)
    achadas: list[Regra] = []
    for nome, linhas in por_id.items():
        linhas.sort(key=lambda lin: int(lin["degrau"]))
        primeira = linhas[0]
        condicoes = tuple(
            c for c in (_condicao(t) for t in (primeira.get("chaves") or "").split(";")) if c
        )
        versao = re.match(r"^(\d+)\.(\d+)$", (primeira.get("versao_minima") or "").strip())
        if not condicoes or versao is None:
            continue
        degraus = tuple(
            Degrau(
                regra=nome,
                degrau=int(lin["degrau"]),
                lugar=lin["lugar"].strip(),
                texto=lin["texto"].strip(),
                placa=lin["placa"].strip(),
                fonte=lin["fonte"].strip(),
                confianca=lin["confianca"].strip(),
            )
            for lin in linhas
        )
        achadas.append(
            Regra(
                id=nome,
                motor=primeira["motor"].strip(),
                versao_minima=(int(versao.group(1)), int(versao.group(2))),
                condicoes=condicoes,
                degraus=degraus,
            )
        )
    return tuple(achadas)


def faixas_do_angle(tabela: Path | None = None) -> tuple[tuple[int, ...], ...]:
    """``(vendor, de, ate)`` de cada família Intel que o Godot força ao ANGLE."""
    linhas = _linhas_do_dado(tabela if tabela is not None else TABELA_DE_PLACAS)
    return tuple(faixa for faixa in map(_faixa, linhas) if faixa)


def _faixa(linha: dict[str, str]) -> tuple[int, ...]:
    try:
        return (int(linha["vendor"], 16), int(linha["de"], 16), int(linha["ate"], 16))
    except (KeyError, ValueError):
        return ()


def placas_da_maquina(drm: Path | None = None) -> list[tuple[int, int]]:
    """``(vendor, device)`` de cada placa de vídeo, do sysfs (só lê). Ilegível: vazio."""
    base = drm if drm is not None else PASTA_DO_DRM
    try:
        pastas = sorted(p for p in base.iterdir() if _PLACA.match(p.name))
    except OSError:
        return []
    return [(placa[0], placa[1]) for placa in map(_placa, pastas) if len(placa) == 2]


def _placa(pasta: Path) -> tuple[int, ...]:
    try:
        vendor = int((pasta / "device" / "vendor").read_text().strip(), 16)
        device = int((pasta / "device" / "device").read_text().strip(), 16)
    except (OSError, ValueError):
        return ()
    return (vendor, device)


def placa_serve(
    exigencia: str,
    placas: Sequence[tuple[int, int]],
    faixas: Sequence[tuple[int, int, int]] | None = None,
) -> bool:
    """O degrau vale nestas placas? Sem placa legível, só ``amd`` e ``lista-angle`` recusam."""
    if exigencia == PLACA_TODAS:
        return True
    if exigencia == PLACA_AMD:
        vendors = {v for v, _ in placas}
        return VENDOR_AMD in vendors and VENDOR_NVIDIA not in vendors
    if exigencia in (PLACA_FORA_DA_LISTA, PLACA_DA_LISTA):
        lista = faixas if faixas is not None else faixas_do_angle()
        na_lista = any(
            v == vendor and de <= d <= ate for v, d in placas for vendor, de, ate in lista
        )
        return na_lista == (exigencia == PLACA_DA_LISTA)
    return False


def degrau_inicial(
    regra: Regra,
    placas: Sequence[tuple[int, int]],
    faixas: Sequence[tuple[int, int, int]] | None = None,
    *,
    argumento_chega: bool = True,
) -> Degrau | None:
    """O primeiro degrau que vale nestas placas, ou ``None`` se nenhum vale."""
    return proximo_degrau(regra, 0, placas, faixas, argumento_chega=argumento_chega)


def proximo_degrau(
    regra: Regra,
    atual: int,
    placas: Sequence[tuple[int, int]],
    faixas: Sequence[tuple[int, int, int]] | None = None,
    *,
    argumento_chega: bool = True,
) -> Degrau | None:
    """O primeiro degrau depois de ``atual`` que vale nestas placas; o argumento depois do
    ``%command%`` só vale quando chega ao motor (``argumento_chega``)."""
    for degrau in regra.degraus:
        if degrau.degrau <= atual or not placa_serve(degrau.placa, placas, faixas):
            continue
        if degrau.lugar == LUGAR_DO_ARGUMENTO and not argumento_chega:
            continue
        return degrau
    return None


def _ler_ecfg(mm: mmap.mmap, inicio: int, com_enchimento: bool) -> dict[str, str]:
    """O bloco ``ECFG`` que começa em ``inicio``: ``{chave: valor}`` de texto e booleano."""
    tamanho = len(mm)
    try:
        (quantas,) = struct.unpack_from("<I", mm, inicio + 4)
        if not 0 < quantas < TETO_DE_CHAVES:
            return {}
        cursor = inicio + 8
        achadas: dict[str, str] = {}
        for _ in range(quantas):
            (do_nome,) = struct.unpack_from("<I", mm, cursor)
            if not 0 < do_nome < 512 or cursor + 4 + do_nome > tamanho:
                return {}
            nome = bytes(mm[cursor + 4 : cursor + 4 + do_nome]).decode("utf-8")
            cursor += 4 + do_nome + ((-do_nome) % 4 if com_enchimento else 0)
            (da_variante,) = struct.unpack_from("<I", mm, cursor)
            corpo = cursor + 4
            if da_variante < 4 or corpo + da_variante > tamanho:
                return {}
            (tipo,) = struct.unpack_from("<I", mm, corpo)
            tipo &= 0xFFFF
            if tipo == TIPO_TEXTO and da_variante >= 8:
                (do_texto,) = struct.unpack_from("<I", mm, corpo + 4)
                if do_texto > da_variante - 8:
                    return {}
                achadas[nome] = bytes(mm[corpo + 8 : corpo + 8 + do_texto]).decode("utf-8")
            elif tipo == TIPO_BOOL and da_variante >= 8:
                (valor,) = struct.unpack_from("<I", mm, corpo + 4)
                achadas[nome] = "true" if valor else "false"
            cursor = corpo + da_variante
    except (struct.error, UnicodeDecodeError):
        return {}
    return achadas


def _ecfg_do_mapa(mm: mmap.mmap, inicio: int) -> dict[str, str] | None:
    posicao = mm.find(MAGIA_DO_PROJETO, inicio)
    for _ in range(TETO_DE_TENTATIVAS):
        if posicao < 0:
            return None
        for com_enchimento in (False, True):
            lido = _ler_ecfg(mm, posicao, com_enchimento)
            if any("/" in chave for chave in lido):
                return lido
        posicao = mm.find(MAGIA_DO_PROJETO, posicao + 1)
    return None


def projetos_do_pck(caminho: Path, *, embutido: bool = False) -> list[Projeto]:
    """O ``.pck`` do Godot 4 (ao lado do exe ou embutido): lista vazia se não é; ``config`` é
    ``None`` se está cifrado ou o ``ECFG`` não se lê («não sei», e a regra nunca casa)."""
    try:
        estado = caminho.stat()
        with caminho.open("rb") as arquivo:
            inicio = 0
            if embutido:
                arquivo.seek(-12, os.SEEK_END)
                do_pacote = struct.unpack("<Q", arquivo.read(8))[0]
                inicio = estado.st_size - 12 - do_pacote
                if inicio < 0:
                    return []
            arquivo.seek(inicio)
            cabeca = arquivo.read(24)
            if len(cabeca) < 20 or cabeca[:4] != MAGIA_DO_PCK:
                return []
            formato, maior, menor, remendo = struct.unpack_from("<IIII", cabeca, 4)
            if maior < 4:
                return []
            cifrado = (
                formato >= 2 and len(cabeca) >= 24 and struct.unpack_from("<I", cabeca, 20)[0] & 1
            )
            config = None
            if not cifrado:
                with mmap.mmap(arquivo.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                    config = _ecfg_do_mapa(mm, inicio)
    except (OSError, ValueError, struct.error):
        return []
    return [
        Projeto(
            caminho, embutido, (maior, menor, remendo), estado.st_size, estado.st_mtime_ns, config
        )
    ]


def _termina_em_pck(exe: Path) -> bool:
    try:
        with exe.open("rb") as arquivo:
            arquivo.seek(-4, os.SEEK_END)
            return arquivo.read(4) == MAGIA_DO_PCK
    except OSError:
        return False


def projetos_do_jogo(raiz: Path) -> list[Projeto]:
    """Cada projeto Godot 4 de Windows da pasta; ``override.cfg`` que mexe no vídeo a exclui."""
    achados: list[Projeto] = []
    for pasta, subpastas, nomes in os.walk(raiz):
        if pasta[len(str(raiz)) :].count(os.sep) >= PROFUNDIDADE_DA_BUSCA:
            subpastas[:] = []
        dir_ = Path(pasta)
        por_nome = {n.lower(): n for n in nomes}
        if _override_mexe_no_video(dir_ / "override.cfg"):
            continue
        for nome in sorted(nomes):
            minusculo = nome.lower()
            if minusculo.endswith(".pck") and f"{minusculo[:-4]}.exe" in por_nome:
                achados += projetos_do_pck(dir_ / nome)
            elif (
                minusculo.endswith(".exe")
                and f"{minusculo[:-4]}.pck" not in por_nome
                and _termina_em_pck(dir_ / nome)
            ):
                achados += projetos_do_pck(dir_ / nome, embutido=True)
    return achados


def _override_mexe_no_video(caminho: Path) -> bool:
    try:
        return "rendering" in caminho.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _valor_da_condicao(condicao: Condicao, config: dict[str, str]) -> tuple[str, str] | None:
    for chave in condicao.chaves:
        if chave in config:
            return chave, config[chave]
    if condicao.padrao is not None:
        return condicao.chaves[0], condicao.padrao
    return None


def casa(regra: Regra, projeto: Projeto) -> tuple[str, ...] | None:
    """Os motivos (``chave=valor`` lidos do projeto) se a regra casa; ``None`` se não casa."""
    if projeto.config is None or projeto.versao[:2] < regra.versao_minima:
        return None
    motivos: list[str] = []
    for condicao in regra.condicoes:
        lido = _valor_da_condicao(condicao, projeto.config)
        if lido is None or lido[1] not in condicao.valores:
            return None
        motivos.append(f"{lido[0].rsplit('/', 1)[-1]}={lido[1]}")
    return tuple(motivos)


def avaliar(
    raiz: Path,
    placas: Sequence[tuple[int, int]],
    regras_: Sequence[Regra] | None = None,
    faixas: Sequence[tuple[int, int, int]] | None = None,
    lancados: Sequence[str] | None = None,
) -> Casamento | None:
    """A regra que casa com o jogo desta pasta e o degrau por onde começa nestas placas.

    ``lancados`` são os executáveis de Windows que a Steam lança (``appinfo.vdf``); ``None`` ou
    vazio é «não sei», e o degrau do argumento vale.
    """
    lista = regras_ if regras_ is not None else regras()
    for projeto in projetos_do_jogo(raiz):
        chega = o_argumento_chega(raiz, projeto, lancados)
        for regra in lista:
            motivos = casa(regra, projeto)
            if motivos is None:
                continue
            primeiro = degrau_inicial(
                regra, placas, _faixas_do_projeto(projeto, faixas), argumento_chega=chega
            )
            if primeiro is not None:
                return Casamento(regra, primeiro, projeto, motivos)
    return None


def _faixas_do_projeto(
    projeto: Projeto, faixas: Sequence[tuple[int, int, int]] | None
) -> Sequence[tuple[int, int, int]] | None:
    """As placas da lista que o motor deste projeto confere no Proton: nenhuma quando o projeto
    grava ``fallback_to_angle = false``, e nenhuma do Godot 4.6 em diante, que sob o Wine não
    confere a lista (PR 110268 do Godot)."""
    if projeto.config is not None and projeto.config.get(CHAVE_DO_RECUO_AO_ANGLE) == "false":
        return ()
    if projeto.versao[:2] >= VERSAO_QUE_PULA_A_LISTA_NO_WINE:
        return ()
    return faixas


def _sem_prefixo(caminho: str) -> str:
    texto = caminho.strip().replace("\\", "/")
    while texto.startswith("./"):
        texto = texto[2:]
    return texto.lower()


def o_argumento_chega(raiz: Path, projeto: Projeto, lancados: Sequence[str] | None) -> bool:
    """O argumento depois do ``%command%`` chega ao motor: a Steam lança o executável do projeto
    em toda entrada de Windows. Um lançador no meio recebe o argumento no lugar do jogo; a
    variável antes do ``%command%`` passa aos filhos. Sem o que a Steam lança: chega."""
    if not lancados:
        return True
    exe = projeto.pck if projeto.embutido else projeto.pck.with_suffix(".exe")
    try:
        alvo = exe.relative_to(raiz).as_posix().lower()
    except ValueError:
        return True
    return all(_sem_prefixo(lancado) == alvo for lancado in lancados)


def _executaveis_do_windows(vdf: object) -> tuple[str, ...]:
    lancamentos = _chave(_chave(_chave(vdf, "appinfo"), "config"), "launch")
    if not isinstance(lancamentos, dict):
        return ()
    achados: list[str] = []
    for entrada in lancamentos.values():
        executavel = _chave(entrada, "executable")
        if not isinstance(executavel, str) or not executavel.strip().lower().endswith(
            _EXECUTAVEL_DO_WINDOWS
        ):
            continue
        config = _chave(entrada, "config")
        if _chave(config, "betakey"):
            continue
        oslist = _chave(config, "oslist")
        sistemas = (
            {p.strip().lower() for p in oslist.split(",")} if isinstance(oslist, str) else set()
        )
        if sistemas - {""} and "windows" not in sistemas:
            continue
        achados.append(executavel.strip())
    return tuple(achados)


def lancamentos_do_windows(
    appids: Collection[str], home: Path | None = None
) -> dict[str, tuple[str, ...]]:
    """Os executáveis de Windows que a Steam lança, por appid, do ``appinfo.vdf`` (só lê): as
    entradas de ``config/launch`` sem ``oslist`` ou com ``windows``, fora as de beta. Cache
    ausente ou ilegível: vazio."""
    procurados = [a for a in appids if a.isdigit()]
    appinfo = cache_de_apps_da_raiz(default_steam_root(home))
    if not procurados or not appinfo.is_file():
        return {}
    return _lido_do_appinfo(appinfo, procurados, _executaveis_do_windows) or {}


def usa_proton(appid: str, home: Path | None = None) -> bool:
    """A Steam roda este jogo por uma ferramenta de compatibilidade (``CompatToolMapping``)."""
    try:
        texto = default_config_vdf(home).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    mapa = extract_compat_tool_mapping(texto)
    return bool(mapa.get(appid) or mapa.get("0"))


def caminho_do_registro(estado_home: Path | None = None) -> Path:
    """``correcoes-de-video.json`` ao lado do ``opcoes-escritas.json``, sem tocar no disco."""
    return opj.registro_path(estado_home).with_name(REGISTRO_BASENAME)


def ler_o_registro(estado_home: Path | None = None) -> dict[str, Any]:
    """``{"jogos": {appid: entrada}, "lapides": {appid: {regra: {...}}}}``. Nunca levanta."""
    vazio: dict[str, Any] = {"jogos": {}, "lapides": {}}
    try:
        dados = json.loads(caminho_do_registro(estado_home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return vazio
    if not isinstance(dados, dict):
        return vazio
    jogos = dados.get("jogos")
    lapides = dados.get("lapides")
    return {
        "jogos": {str(a): e for a, e in jogos.items() if str(a).isdigit() and isinstance(e, dict)}
        if isinstance(jogos, dict)
        else {},
        "lapides": {
            str(a): e for a, e in lapides.items() if str(a).isdigit() and isinstance(e, dict)
        }
        if isinstance(lapides, dict)
        else {},
    }


def gravar_o_registro(registro: dict[str, Any], estado_home: Path | None = None) -> bool:
    """Grava o registro inteiro, por arquivo temporário. Best-effort: ``False`` se falhar."""
    destino = caminho_do_registro(estado_home)
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(destino.name + ".hefesto-tmp")
        tmp.write_text(
            json.dumps({"schema": 1, **registro}, ensure_ascii=False, indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
        tmp.replace(destino)
    except OSError:
        return False
    return True


def caminho_do_interruptor_de_video(config_home: Path | None = None) -> Path:
    """``correcoes_de_video_automaticas`` ao lado do ``aplicar_a_cada_jogo_novo``."""
    return caminho_do_interruptor(config_home).with_name(INTERRUPTOR)


def interruptor_ligado(config_home: Path | None = None) -> bool:
    """Ligado por padrão. Só uma palavra de recusa na primeira linha viva o desliga."""
    try:
        texto = caminho_do_interruptor_de_video(config_home).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return True
    for linha in texto.splitlines():
        palavra = linha.split("#", 1)[0].strip().lower()
        if palavra:
            return palavra not in _RECUSAS
    return True


def _o_vivo_ja_tem_video(appid: str, home: Path | None) -> bool:
    """A linha viva do jogo, em alguma conta logada, já traz opção de vídeo escrita à mão."""
    alvos, _ = opj.so_a_conta_logada(discover_vdfs(home))
    for vdf in alvos:
        for bruto in opj.opcoes_lidas_do_jogo(_texto_de(vdf), appid):
            if _VIDEO_NA_LINHA.search(sem_o_atalho(_vdf_unescape(bruto))):
                return True
    return False


def _texto_de(caminho: Path, teto: int = -1) -> str:
    try:
        with caminho.open("rb") as arquivo:
            return arquivo.read(teto).decode("utf-8", errors="replace")
    except OSError:
        return ""


def _quando_a_steam_guardou(appid: str, linha: str, estado_home: Path | None) -> float:
    """Quando o ``aplicar`` conferiu a linha; ``inf`` sem registro (nenhum log é novo)."""
    anotado = opj.ler_registro(estado_home).get(appid)
    if not anotado or anotado.get("resultado") != opj.ESCRITO_E_CONFERIDO:
        return math.inf
    if sem_o_atalho(anotado.get("valor", "")).strip() != linha:
        return math.inf
    try:
        return time.mktime(time.strptime(anotado.get("quando", ""), "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return math.inf


def o_log_diz_angle(appid: str, desde: float, home: Path | None = None) -> bool:
    """Um ``godot.log`` do prefixo, mais novo que ``desde``, diz ANGLE (log vazio não diz nada)."""
    padrao = "pfx/drive_c/users/steamuser/AppData/Roaming/Godot/app_userdata/*/logs/godot.log"
    for pasta in pastas_steamapps(home):
        for log in (pasta / "compatdata" / appid).glob(padrao):
            if _mais_novo_que(log, desde) and _LOG_DIZ_ANGLE.search(_texto_de(log, TETO_DO_LOG)):
                return True
    return False


def _mais_novo_que(caminho: Path, instante: float) -> bool:
    try:
        estado = caminho.stat()
    except OSError:
        return False
    return estado.st_size > 0 and estado.st_mtime > instante


def _assinatura(projeto: Projeto) -> dict[str, Any]:
    return {
        "pck": projeto.pck.name,
        "tamanho": projeto.tamanho,
        "mtime_ns": projeto.mtime_ns,
        "motor": "godot " + ".".join(str(n) for n in projeto.versao),
    }


def _agora() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _regra_por_id(lista: Sequence[Regra], nome: str) -> Regra | None:
    return next((r for r in lista if r.id == nome), None)


def _degrau_pelo_texto(regra: Regra, texto: str) -> Degrau | None:
    return next((d for d in regra.degraus if d.texto == texto), None)


class _Pedido:
    """Tudo o que uma passada precisa, para as funções não carregarem dez argumentos."""

    def __init__(
        self,
        home: Path | None,
        config_home: Path | None,
        estado_home: Path | None,
        dry_run: bool,
        placas: Sequence[tuple[int, int]],
        lista: Sequence[Regra],
        faixas: Sequence[tuple[int, int, int]] | None,
    ) -> None:
        self.home, self.config_home, self.estado_home = home, config_home, estado_home
        self.dry_run, self.placas, self.lista, self.faixas = dry_run, placas, lista, faixas
        self.atos: list[dict[str, Any]] = []
        self.registro = ler_o_registro(estado_home)
        self.tabela = opj.ler(config_home)
        self.lancados: dict[str, tuple[str, ...]] = {}
        self.mudou = False

    def ato(self, appid: str, nome: str, feito: str, **extra: Any) -> None:
        self.atos.append({"appid": appid, "nome": nome, "feito": feito, **extra})

    def lapide(self, appid: str, regra: str, motivo: str) -> None:
        self.registro["lapides"].setdefault(appid, {})[regra] = {
            "motivo": motivo,
            "quando": _agora(),
        }
        self.mudou = True

    def soltar(self, appid: str) -> None:
        self.registro["jogos"].pop(appid, None)
        self.mudou = True

    def escrever_linha(self, appid: str, texto: str) -> None:
        if not self.dry_run:
            opj.definir(appid, texto, self.config_home)
            self.tabela[appid] = texto


def _dica_do_que_tirar(pedido: _Pedido, appid: str, linha: str) -> None:
    """Garante no registro do ``aplicar`` o texto que o desfazer vai subtrair da linha viva."""
    anotado = opj.ler_registro(pedido.estado_home).get(appid)
    if anotado and sem_o_atalho(anotado.get("valor", "")).strip() == linha:
        return
    sem_atalho = set(ler_jogos_sem_wrapper())
    valor = opj.linha_desejada(linha, com_atalho=appid not in sem_atalho)
    opj.lembrar_a_linha(appid, valor, pedido.estado_home)


def _desfazer(pedido: _Pedido, appid: str, nome: str, entrada: dict[str, Any], motivo: str) -> None:
    """Põe ``%command%`` no lugar da linha automática; ``aplicar`` e ``concluir`` fecham o resto."""
    if not pedido.dry_run:
        _dica_do_que_tirar(pedido, appid, entrada["linha"])
        opj.definir(appid, SEM_OPCOES, pedido.config_home)
        pedido.tabela[appid] = SEM_OPCOES
        entrada["desfazendo"] = True
        pedido.mudou = True
    pedido.ato(appid, nome, "desfeita", regra=entrada["regra"], motivo=motivo)


def _passo_de_um_jogo(pedido: _Pedido, appid: str, nome: str, raiz: Path, ligado: bool) -> None:
    entrada = pedido.registro["jogos"].get(appid)
    linha = pedido.tabela.get(appid)
    if entrada and entrada.get("desfazendo"):
        return
    achado = (
        avaliar(raiz, pedido.placas, pedido.lista, pedido.faixas, pedido.lancados.get(appid))
        if usa_proton(appid, pedido.home)
        else None
    )
    if entrada:
        _passo_de_um_registrado(pedido, appid, nome, entrada, linha, achado, ligado)
        return
    if achado is None or not ligado:
        return
    nome_da_regra = achado.regra.id
    if nome_da_regra in pedido.registro["lapides"].get(appid, {}):
        pedido.ato(appid, nome, "lapide_antiga", regra=nome_da_regra)
        return
    if linha is not None:
        adotado = _degrau_pelo_texto(achado.regra, linha)
        if adotado is None:
            pedido.ato(appid, nome, "linha_sua", regra=nome_da_regra)
            return
        pedido.registro["jogos"][appid] = _nova_entrada(achado, adotado, ORIGEM_ADOTADA)
        pedido.mudou = True
        pedido.ato(
            appid,
            nome,
            "adotada",
            regra=nome_da_regra,
            degrau=adotado.degrau,
            texto=adotado.texto,
            motivos=list(achado.motivos),
        )
        return
    if _o_vivo_ja_tem_video(appid, pedido.home):
        pedido.ato(appid, nome, "ja_tem_video", regra=nome_da_regra)
        return
    pedido.escrever_linha(appid, achado.degrau.texto)
    if not pedido.dry_run:
        pedido.registro["jogos"][appid] = _nova_entrada(achado, achado.degrau, ORIGEM_REGRA)
        pedido.mudou = True
    pedido.ato(
        appid,
        nome,
        "posta",
        regra=nome_da_regra,
        degrau=achado.degrau.degrau,
        texto=achado.degrau.texto,
        motivos=list(achado.motivos),
    )


def _nova_entrada(achado: Casamento, degrau: Degrau, origem: str) -> dict[str, Any]:
    return {
        "regra": achado.regra.id,
        "degrau": degrau.degrau,
        "linha": degrau.texto,
        "assinatura": _assinatura(achado.projeto),
        "origem": origem,
        "quando": _agora(),
    }


def _passo_de_um_registrado(
    pedido: _Pedido,
    appid: str,
    nome: str,
    entrada: dict[str, Any],
    linha: str | None,
    achado: Casamento | None,
    ligado: bool,
) -> None:
    regra = entrada.get("regra", "")
    if linha is None:
        pedido.lapide(appid, regra, "tirada_pela_pessoa")
        pedido.soltar(appid)
        pedido.ato(appid, nome, "lapide", regra=regra, motivo="tirada_pela_pessoa")
        return
    if linha != entrada.get("linha"):
        pedido.soltar(appid)
        pedido.ato(appid, nome, "solta", regra=regra, motivo="a linha é da pessoa")
        return
    sumiu = achado is None or achado.regra.id != regra
    if entrada.get("origem") == ORIGEM_REGRA and (sumiu or not ligado):
        _desfazer(
            pedido,
            appid,
            nome,
            entrada,
            "a regra não casa mais" if sumiu else "correções automáticas desligadas",
        )
        return
    if sumiu:
        pedido.soltar(appid)
        pedido.ato(appid, nome, "solta", regra=regra, motivo="a regra não casa mais")
        return
    assert achado is not None
    nova = _assinatura(achado.projeto)
    if entrada.get("assinatura") != nova:
        entrada["assinatura"] = nova
        pedido.mudou = True
    if not ligado:
        return
    if achado.degrau.degrau > int(entrada["degrau"]):
        _trocar_de_degrau(
            pedido, appid, nome, entrada, achado.degrau, "o degrau anterior não chega ao motor"
        )
        return
    _talvez_avancar(pedido, appid, nome, entrada, achado)


def _talvez_avancar(
    pedido: _Pedido, appid: str, nome: str, entrada: dict[str, Any], achado: Casamento
) -> None:
    desde = _quando_a_steam_guardou(appid, entrada["linha"], pedido.estado_home)
    if not o_log_diz_angle(appid, desde, pedido.home):
        return
    seguinte = proximo_degrau(achado.regra, int(entrada["degrau"]), pedido.placas, pedido.faixas)
    if seguinte is None:
        return
    _trocar_de_degrau(pedido, appid, nome, entrada, seguinte, "o godot.log diz ANGLE")


def _trocar_de_degrau(
    pedido: _Pedido,
    appid: str,
    nome: str,
    entrada: dict[str, Any],
    seguinte: Degrau,
    motivo: str,
) -> None:
    if not pedido.dry_run:
        _dica_do_que_tirar(pedido, appid, entrada["linha"])
        pedido.escrever_linha(appid, seguinte.texto)
        entrada.update({"degrau": seguinte.degrau, "linha": seguinte.texto, "quando": _agora()})
        pedido.mudou = True
    pedido.ato(
        appid,
        nome,
        "avancou",
        regra=entrada["regra"],
        degrau=seguinte.degrau,
        texto=seguinte.texto,
        motivo=motivo,
    )


def manter(
    home: Path | None = None,
    *,
    config_home: Path | None = None,
    estado_home: Path | None = None,
    dry_run: bool = False,
    drm: Path | None = None,
    regras_: Sequence[Regra] | None = None,
    faixas: Sequence[tuple[int, int, int]] | None = None,
) -> dict[str, Any]:
    """Reconhece cada jogo instalado e põe na tabela a linha da regra (e no registro)."""
    try:
        opj._texto_para_escrever(config_home)
    except opj.TabelaIlegivelError:
        return {"status": "tabela_ilegivel", "atos": []}
    except OSError:
        return {"status": "erro", "atos": []}
    try:
        from .prontuario_dos_jogos import jogos_instalados
    except ImportError:  # pragma: no cover
        from prontuario_dos_jogos import jogos_instalados  # type: ignore[no-redef]
    lista = regras_ if regras_ is not None else regras()
    pedido = _Pedido(home, config_home, estado_home, dry_run, placas_da_maquina(drm), lista, faixas)
    ligado = interruptor_ligado(config_home)
    try:
        instalados = [
            (a, n, r) for a, n, r in jogos_instalados(home) if r is not None and a.isdigit()
        ]
        pedido.lancados = lancamentos_do_windows([a for a, _, _ in instalados], home)
        for appid, nome, raiz in instalados:
            _passo_de_um_jogo(pedido, appid, nome, raiz, ligado)
        if pedido.mudou and not dry_run:
            gravar_o_registro(pedido.registro, estado_home)
    except (OSError, opj.TabelaIlegivelError):
        return {"status": "erro", "atos": pedido.atos}
    return {"status": "ok", "atos": pedido.atos}


def _tirou_da_tabela(appid: str, config_home: Path | None, estado_home: Path | None) -> bool:
    try:
        opj.tirar(appid, config_home, estado_home)
    except (OSError, opj.TabelaIlegivelError):
        return False
    return True


def concluir(
    *, config_home: Path | None = None, estado_home: Path | None = None
) -> list[dict[str, Any]]:
    """Fecha o desfazer: com o vdf já sem a linha, a tabela e o registro soltam o jogo."""
    registro = ler_o_registro(estado_home)
    tabela = opj.ler(config_home)
    anotados = opj.ler_registro(estado_home)
    atos: list[dict[str, Any]] = []
    for appid, entrada in list(registro["jogos"].items()):
        if not entrada.get("desfazendo"):
            continue
        if tabela.get(appid) != SEM_OPCOES:
            registro["jogos"].pop(appid)
            atos.append({"appid": appid, "feito": "solta", "regra": entrada.get("regra", "")})
            continue
        anotado = anotados.get(appid, {})
        if (
            anotado.get("resultado") == opj.ESCRITO_E_CONFERIDO
            and sem_o_atalho(anotado.get("valor", "")).strip() == SEM_OPCOES
        ):
            if not _tirou_da_tabela(appid, config_home, estado_home):
                continue
            registro["jogos"].pop(appid)
            atos.append({"appid": appid, "feito": "fechada", "regra": entrada.get("regra", "")})
    if atos:
        gravar_o_registro(registro, estado_home)
    return atos


def tirar(
    appid: str,
    home: Path | None = None,
    *,
    config_home: Path | None = None,
    estado_home: Path | None = None,
) -> str:
    """Desfaz a correção de UM jogo e deixa a lápide. ``sem_registro``: não há linha nossa."""
    registro = ler_o_registro(estado_home)
    entrada = registro["jogos"].get(appid)
    if not entrada:
        return "sem_registro"
    pedido = _Pedido(home, config_home, estado_home, False, [], [], None)
    pedido.registro = registro
    pedido.lapide(appid, entrada.get("regra", ""), "tirada_pela_pessoa")
    if pedido.tabela.get(appid) == entrada.get("linha"):
        _desfazer(pedido, appid, appid, entrada, "tirada pela pessoa")
    else:
        pedido.soltar(appid)
    gravar_o_registro(registro, estado_home)
    return "desfeita"


def liberar(appid: str, *, estado_home: Path | None = None) -> bool:
    """Tira a lápide do jogo: a regra volta a valer nele."""
    registro = ler_o_registro(estado_home)
    if registro["lapides"].pop(appid, None) is None:
        return False
    return gravar_o_registro(registro, estado_home)


def proxima(
    appid: str,
    home: Path | None = None,
    *,
    config_home: Path | None = None,
    estado_home: Path | None = None,
    drm: Path | None = None,
    regras_: Sequence[Regra] | None = None,
    faixas: Sequence[tuple[int, int, int]] | None = None,
) -> str:
    """Passa o jogo ao degrau seguinte da regra, pela mão. ``ultimo_degrau`` se não há outro."""
    registro = ler_o_registro(estado_home)
    entrada = registro["jogos"].get(appid)
    if not entrada or entrada.get("desfazendo"):
        return "sem_registro"
    lista = regras_ if regras_ is not None else regras()
    regra = _regra_por_id(lista, entrada.get("regra", ""))
    if regra is None:
        return "regra_desconhecida"
    if opj.ler(config_home).get(appid) != entrada.get("linha"):
        return "linha_da_pessoa"
    seguinte = proximo_degrau(regra, int(entrada["degrau"]), placas_da_maquina(drm), faixas)
    if seguinte is None:
        return "ultimo_degrau"
    pedido = _Pedido(home, config_home, estado_home, False, [], lista, faixas)
    pedido.registro = registro
    _trocar_de_degrau(pedido, appid, appid, entrada, seguinte, "pela mão")
    gravar_o_registro(registro, estado_home)
    return "avancou"


def desfazer_tudo(
    home: Path | None = None,
    *,
    config_home: Path | None = None,
    estado_home: Path | None = None,
) -> list[dict[str, Any]]:
    """Desfaz toda linha ``origem: regra`` cujo texto ainda é o do registro (a adotada fica)."""
    registro = ler_o_registro(estado_home)
    pedido = _Pedido(home, config_home, estado_home, False, [], [], None)
    pedido.registro = registro
    for appid, entrada in registro["jogos"].items():
        if entrada.get("origem") != ORIGEM_REGRA or entrada.get("desfazendo"):
            continue
        if pedido.tabela.get(appid) == entrada.get("linha"):
            _desfazer(pedido, appid, appid, entrada, "desfeito em bloco")
    gravar_o_registro(registro, estado_home)
    return pedido.atos


def relatar(
    home: Path | None = None,
    *,
    config_home: Path | None = None,
    estado_home: Path | None = None,
    drm: Path | None = None,
    regras_: Sequence[Regra] | None = None,
    faixas: Sequence[tuple[int, int, int]] | None = None,
) -> list[str]:
    """As frases do doctor: o que foi posto sozinho, por quê, e o que ficou para a pessoa."""
    try:
        from .prontuario_dos_jogos import jogos_instalados
    except ImportError:  # pragma: no cover
        from prontuario_dos_jogos import jogos_instalados  # type: ignore[no-redef]
    lista = regras_ if regras_ is not None else regras()
    registro = ler_o_registro(estado_home)
    tabela = opj.ler(config_home)
    placas = placas_da_maquina(drm)
    frases: list[str] = []
    instalados = [(a, n, r) for a, n, r in jogos_instalados(home) if r is not None and a.isdigit()]
    lancados = lancamentos_do_windows([a for a, _, _ in instalados], home)
    for appid, nome, raiz in instalados:
        entrada = registro["jogos"].get(appid)
        achado = (
            avaliar(raiz, placas, lista, faixas, lancados.get(appid))
            if usa_proton(appid, home)
            else None
        )
        quem = f"{nome} ({appid})"
        if entrada:
            frases.append(_frase_do_registrado(quem, entrada, achado, lista))
        elif achado is not None:
            frases.append(
                _frase_do_que_nao_se_pos(
                    quem, appid, achado, tabela, registro, interruptor_ligado(config_home)
                )
            )
    return frases


def _frase_do_registrado(
    quem: str, entrada: dict[str, Any], achado: Casamento | None, lista: Sequence[Regra]
) -> str:
    regra = _regra_por_id(lista, entrada.get("regra", ""))
    total = len(regra.degraus) if regra else "?"
    motor = entrada.get("assinatura", {}).get("motor", "").replace("godot", "Godot", 1)
    porque = f" porque o projeto grava {', '.join(achado.motivos)}" if achado else ""
    origem = (
        "posto pela regra"
        if entrada.get("origem") == ORIGEM_REGRA
        else "adotado: a linha já era a da regra"
    )
    fase = "; desfazendo" if entrada.get("desfazendo") else ""
    return (
        f"{quem}: {motor}{porque}; linha «{entrada.get('linha', '')}» "
        f"({entrada.get('regra', '')}, degrau {entrada.get('degrau', '?')} de {total}; "
        f"{origem}){fase}"
    )


def _frase_do_que_nao_se_pos(
    quem: str,
    appid: str,
    achado: Casamento,
    tabela: dict[str, str],
    registro: dict[str, Any],
    ligado: bool,
) -> str:
    regra = achado.regra.id
    if regra in registro["lapides"].get(appid, {}):
        return f"{quem}: a regra {regra} casa, e a correção foi tirada; não volta"
    adotavel = _degrau_pelo_texto(achado.regra, tabela.get(appid, ""))
    if adotavel is not None:
        return (
            f"{quem}: a regra {regra} casa, e a linha da tabela já é a do degrau "
            f"{adotavel.degrau}; "
            "o guarda a adota no próximo ciclo"
        )
    if appid in tabela:
        return f"{quem}: a regra {regra} casa, e a linha da tabela é sua; ficou como está"
    if not ligado:
        return f"{quem}: a regra {regra} casa, e as correções automáticas estão desligadas"
    return f"{quem}: a regra {regra} casa; a linha entra no próximo ciclo do guarda"


def imprimir(atos: list[dict[str, Any]]) -> None:
    """Uma linha por ato que mudou algo; o que só constata fica calado (o guarda roda sempre)."""
    for ato in atos:
        if ato["feito"] in ATOS_QUIETOS:
            continue
        detalhe = ato.get("texto") or ato.get("motivo") or ""
        print(
            f"[correcao-de-video] {ato['appid']}: {ato['feito']} "
            f"{ato.get('regra', '')} {detalhe}".rstrip()
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="correcoes_de_video",
        description=(
            "As correções de vídeo que o motor do jogo pede, reconhecidas pelo disco e postas na "
            "tabela de opções por jogo. Sem argumentos, --relatar."
        ),
    )
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--manter", action="store_true", help="reconhece e põe na tabela")
    grupo.add_argument("--relatar", action="store_true", help="o que foi posto e por quê (só lê)")
    grupo.add_argument("--tirar", metavar="APPID", help="desfaz a correção do jogo e não volta")
    grupo.add_argument("--liberar", metavar="APPID", help="tira a lápide do jogo")
    grupo.add_argument("--proxima", metavar="APPID", help="passa ao degrau seguinte, pela mão")
    grupo.add_argument("--desfazer-tudo", action="store_true", help="desfaz as postas pela regra")
    grupo.add_argument("--ligar", action="store_true", help="liga as correções automáticas")
    grupo.add_argument("--desligar", action="store_true", help="desliga as correções automáticas")
    parser.add_argument(
        "--sem-o-atalho",
        action="store_true",
        help="compõe sem o atalho (com --desfazer-tudo, depois de o desinstalar tirá-lo)",
    )
    parser.add_argument("--dry-run", action="store_true", help="não escreve (com --manter)")
    parser.add_argument("--json", action="store_true", help="a saída em JSON (com --relatar)")
    args = parser.parse_args(argv)

    if args.ligar or args.desligar:
        destino = caminho_do_interruptor_de_video()
        try:
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text("ligado\n" if args.ligar else "desligado\n", encoding="utf-8")
        except OSError as erro:
            print(f"[correcao-de-video] erro: {erro}", file=sys.stderr)
            return 1
        print(
            f"[correcao-de-video] correções automáticas: "
            f"{'ligadas' if args.ligar else 'desligadas'}"
        )
        return 0
    if args.tirar:
        print(f"[correcao-de-video] {args.tirar}: {tirar(args.tirar)}")
        return 0
    if args.liberar:
        print(
            f"[correcao-de-video] {args.liberar}: "
            f"{'liberado' if liberar(args.liberar) else 'sem lápide'}"
        )
        return 0
    if args.proxima:
        resultado = proxima(args.proxima)
        print(f"[correcao-de-video] {args.proxima}: {resultado}")
        return 0 if resultado == "avancou" else 1
    if args.desfazer_tudo:
        imprimir(desfazer_tudo())
        relato = opj.aplicar(sem_o_atalho_em_tudo=args.sem_o_atalho)
        imprimir(concluir())
        return 3 if relato["status"] in (opj.ADIADO_JOGO, opj.ADIADO_STEAM) else 0
    if args.manter:
        mantido = manter(dry_run=args.dry_run)
        imprimir(mantido["atos"])
        return 0 if mantido["status"] == "ok" else 1
    frases = relatar()
    if args.json:
        print(json.dumps(frases, ensure_ascii=False, indent=2))
    else:
        for frase in frases:
            print(frase)
    return 0


if __name__ == "__main__":  # pragma: no cover
    with contextlib.suppress(BrokenPipeError):
        sys.exit(main())
