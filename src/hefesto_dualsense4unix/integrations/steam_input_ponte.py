from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

try:
    from .proton_pin import (
        cache_de_apps_da_raiz,
        steam_input_do_desenvolvedor,
    )
    from .steam_launch_options import (
        discover_vdfs,
        is_sandboxed_layout,
        parse_steam_input_allowlist,
        rotulo_do_jogo,
        steam_game_running,
        steam_input_allowlist_path,
        steam_running,
    )
    from .vigia_do_jogo_novo import jogos_novos_a_receber
except ImportError:  # pragma: no cover
    from proton_pin import (  # type: ignore[no-redef]
        cache_de_apps_da_raiz,
        steam_input_do_desenvolvedor,
    )
    from steam_launch_options import (  # type: ignore[no-redef]
        discover_vdfs,
        is_sandboxed_layout,
        parse_steam_input_allowlist,
        rotulo_do_jogo,
        steam_game_running,
        steam_input_allowlist_path,
        steam_running,
    )
    from vigia_do_jogo_novo import jogos_novos_a_receber  # type: ignore[no-redef]

try:
    from ..utils.arquivo_de_terceiro import escrever as escrever_de_terceiro
    from ..utils.arquivo_de_terceiro import ler as ler_de_terceiro
except ImportError:  # pragma: no cover
    sys.path.insert(1, str(Path(__file__).resolve().parents[2]))
    from hefesto_dualsense4unix.utils.arquivo_de_terceiro import (
        escrever as escrever_de_terceiro,
    )
    from hefesto_dualsense4unix.utils.arquivo_de_terceiro import (
        ler as ler_de_terceiro,
    )

CHAVE = "UseSteamControllerConfig"
_CHAVE_MIN = CHAVE.lower()
LIGADO = "2"
DESLIGADO = "0"

_PS_SUPPORT_GLOBAL = "steamcontroller_pssupport"

_PAR_RE = re.compile(r'^\s*"(?P<chave>[^"]*)"\s+"(?P<valor>.*)"\s*$')
_SO_CHAVE_RE = re.compile(r'^\s*"([^"]*)"\s*$')
_CHAVE_CRUA_RE = re.compile(
    r'^\s*"' + CHAVE + r'"\s+"[^"]*"\s*$', re.IGNORECASE | re.MULTILINE
)
_LINHA_CHAVE_RE = re.compile(
    r'^(?P<prefixo>\s*"' + CHAVE + r'"\s+")(?P<valor>[^"]*)(?P<sufixo>"\s*)$',
    re.IGNORECASE,
)


PONTE_NADA = "nada_a_fazer"
PONTE_LIGADA = "ligado"
PONTE_ADIADA_JOGO = "adiado_jogo_aberto"
PONTE_ADIADA_STEAM = "adiado_steam_aberta"
PONTE_INCERTA = "nao_sei_onde_escrever"
PONTE_ERRO = "erro"

JA_LIGADO = "ja_ligado"
JOGO_DESCONHECIDO = "jogo_desconhecido_neste_vdf"
REGUAS_DIVERGEM = "reguas_divergem"
ARVORE_DESCONHECIDA = "arvore_viva_desconhecida"
SANDBOX = "sandbox"


PONTE_DESLIGADA = "desligado"
JA_DESLIGADO = "ja_desligado"
CONFIG_ILEGIVEL = "configuracao_por_jogo_ilegivel"
LISTA_ILEGIVEL = "lista_de_excecoes_ilegivel"
CACHE_DE_APPS_ILEGIVEL = "cache_de_apps_ilegivel"

_PASTA_DAS_CONFIGS = ("steamapps", "common", "Steam Controller Configs")
_AUTOSAVE = "autosave"
_APPID_RE = re.compile(r"[0-9]+")


@dataclass(frozen=True)
class ArvoreApps:
    caminho: str
    pai: str = ""
    chaves: dict[str, tuple[str, int]] = field(default_factory=dict)
    blocos: dict[str, tuple[int, int]] = field(default_factory=dict)
    fim: int = -1
    irma_do_pssupport: bool = False


def contar_chave_cru(texto: str) -> int:
    return len(_CHAVE_CRUA_RE.findall(texto))


def ler_arvores(texto: str) -> list[ArvoreApps]:
    linhas = texto.splitlines()
    pilha: list[str] = []
    pendente: str | None = None
    arvores_abertas: dict[int, ArvoreApps] = {}
    escalares: dict[str, set[str]] = {}
    app_atual: tuple[str, int, int] | None = None
    saida: list[ArvoreApps] = []

    for idx, cru in enumerate(linhas):
        linha = cru.strip()
        if not linha:
            continue
        if linha == "{":
            pilha.append(pendente if pendente is not None else "")
            pendente = None
            if pilha[-1].lower() == "apps":
                arvores_abertas[len(pilha)] = ArvoreApps(
                    caminho="/".join(pilha), pai="/".join(pilha[:-1])
                )
            elif (
                app_atual is None
                and len(pilha) >= 2
                and (len(pilha) - 1) in arvores_abertas
                and pilha[-2].lower() == "apps"
                and pilha[-1].isdigit()
            ):
                app_atual = (pilha[-1], len(pilha), idx)
            continue
        if linha == "}":
            if app_atual is not None and len(pilha) == app_atual[1]:
                arvore = arvores_abertas.get(len(pilha) - 1)
                if arvore is not None:
                    arvore.blocos[app_atual[0]] = (app_atual[2], idx)
                app_atual = None
            fechada = arvores_abertas.pop(len(pilha), None)
            if fechada is not None:
                saida.append(
                    ArvoreApps(
                        caminho=fechada.caminho,
                        pai=fechada.pai,
                        chaves=fechada.chaves,
                        blocos=fechada.blocos,
                        fim=idx,
                    )
                )
            if pilha:
                pilha.pop()
            pendente = None
            continue
        par = _PAR_RE.match(cru)
        if par is not None:
            pendente = None
            chave = par.group("chave").lower()
            escalares.setdefault("/".join(pilha), set()).add(chave)
            if (
                chave == _CHAVE_MIN
                and app_atual is not None
                and len(pilha) == app_atual[1]
            ):
                arvore = arvores_abertas.get(len(pilha) - 1)
                if arvore is not None:
                    arvore.chaves[app_atual[0]] = (par.group("valor"), idx)
            continue
        so_chave = _SO_CHAVE_RE.match(cru)
        if so_chave is not None:
            pendente = so_chave.group(1)
    return [
        ArvoreApps(
            caminho=a.caminho,
            pai=a.pai,
            chaves=a.chaves,
            blocos=a.blocos,
            fim=a.fim,
            irma_do_pssupport=_PS_SUPPORT_GLOBAL in escalares.get(a.pai, set()),
        )
        for a in saida
    ]


def arvore_viva(arvores: Sequence[ArvoreApps]) -> ArvoreApps | None:
    com_a_chave = [a for a in arvores if a.chaves]
    if len(com_a_chave) == 1:
        return com_a_chave[0]
    if com_a_chave:
        return None
    irmas = [a for a in arvores if a.irma_do_pssupport]
    if len(irmas) == 1:
        return irmas[0]
    return None


def conferir_reguas(texto: str, arvores: Sequence[ArvoreApps]) -> str | None:
    estrutural = sum(len(a.chaves) for a in arvores)
    if estrutural != contar_chave_cru(texto):
        return REGUAS_DIVERGEM
    return None


def _linha_com_valor(cru: str, valor: str) -> str:
    m = _LINHA_CHAVE_RE.match(cru)
    if m is None:  # pragma: no cover
        return cru
    return m.group("prefixo") + valor + m.group("sufixo")


def ligar_no_texto(
    texto: str, appids: Sequence[str], instalados: Sequence[str] = ()
) -> tuple[str, list[str], list[tuple[str, str]]]:
    return _garantir_no_texto(texto, appids, LIGADO, instalados)


def desligar_no_texto(
    texto: str, appids: Sequence[str], instalados: Sequence[str] = ()
) -> tuple[str, list[str], list[tuple[str, str]]]:
    return _garantir_no_texto(texto, appids, DESLIGADO, instalados)


def _garantir_no_texto(
    texto: str,
    appids: Sequence[str],
    alvo_valor: str,
    instalados: Sequence[str] = (),
) -> tuple[str, list[str], list[tuple[str, str]]]:
    ja_esta = JA_LIGADO if alvo_valor == LIGADO else JA_DESLIGADO
    alvos = [str(a).strip() for a in appids if str(a).strip()]
    if not alvos:
        return texto, [], []
    arvores = ler_arvores(texto)
    divergencia = conferir_reguas(texto, arvores)
    if divergencia is not None:
        return texto, [], [(a, divergencia) for a in alvos]
    viva = arvore_viva(arvores)
    if viva is None:
        return texto, [], [(a, ARVORE_DESCONHECIDA) for a in alvos]

    conhecidos = {appid for arvore in arvores for appid in arvore.blocos}

    linhas = texto.splitlines(keepends=True)
    trocas: dict[int, str] = {}
    insercoes: dict[int, list[str]] = {}
    ligados: list[str] = []
    pulados: list[tuple[str, str]] = []

    for appid in alvos:
        atual = viva.chaves.get(appid)
        if atual is not None:
            valor, idx = atual
            if (valor.strip() != DESLIGADO) == (alvo_valor == LIGADO):
                pulados.append((appid, ja_esta))
                continue
            corpo = linhas[idx].rstrip("\r\n")
            eol = linhas[idx][len(corpo):] or "\n"
            trocas[idx] = _linha_com_valor(corpo, alvo_valor) + eol
            ligados.append(appid)
            continue
        bloco = viva.blocos.get(appid)
        if bloco is not None:
            abre, fecha = bloco
            recuo, eol = _recuo_de(linhas, abre)
            insercoes.setdefault(fecha, []).append(
                f'{recuo}\t"{CHAVE}"\t\t"{alvo_valor}"{eol}'
            )
            ligados.append(appid)
            continue
        if appid not in conhecidos and appid not in instalados:
            pulados.append((appid, JOGO_DESCONHECIDO))
            continue
        recuo, eol = _recuo_de(linhas, viva.fim)
        insercoes.setdefault(viva.fim, []).extend([
            f'{recuo}\t"{appid}"{eol}',
            f"{recuo}\t{{{eol}",
            f'{recuo}\t\t"{CHAVE}"\t\t"{alvo_valor}"{eol}',
            f"{recuo}\t}}{eol}",
        ])
        ligados.append(appid)

    if not trocas and not insercoes:
        return texto, ligados, pulados
    saida: list[str] = []
    for idx, cru in enumerate(linhas):
        for nova in insercoes.get(idx, ()):
            saida.append(nova)
        saida.append(trocas.get(idx, cru))
    return "".join(saida), ligados, pulados


def _recuo_de(linhas: Sequence[str], idx: int) -> tuple[str, str]:
    corpo = linhas[idx].rstrip("\r\n")
    eol = linhas[idx][len(corpo):] or "\n"
    return corpo[: len(corpo) - len(corpo.lstrip())], eol


def conferir_escrita(
    original: str, novo: str, ligados: Sequence[str], *, valor: str = LIGADO
) -> str | None:
    falha = "nao_ligou" if valor == LIGADO else "nao_desligou"
    arvores = ler_arvores(novo)
    divergencia = conferir_reguas(novo, arvores)
    if divergencia is not None:
        return divergencia
    viva = arvore_viva(arvores)
    if viva is None:
        return ARVORE_DESCONHECIDA
    antes = ler_arvores(original)
    viva_antes = arvore_viva(antes)
    tinham_chave = set(viva_antes.chaves) if viva_antes is not None else set()
    for appid in ligados:
        achado = viva.chaves.get(appid)
        if achado is None or achado[0].strip() != valor:
            return f"{falha}:{appid}"
    novas = len([a for a in ligados if a not in tinham_chave])
    if contar_chave_cru(novo) - contar_chave_cru(original) != novas:
        return REGUAS_DIVERGEM
    return None


@dataclass(frozen=True)
class Pendencia:
    appid: str
    rotulo: str
    valor: str | None
    vdf: str


@dataclass(frozen=True)
class Estado:
    lista: list[str] = field(default_factory=list)
    ligados: list[str] = field(default_factory=list)
    pendentes: list[Pendencia] = field(default_factory=list)
    sandbox: list[str] = field(default_factory=list)
    incertos: list[str] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)
    steam_aberta: bool = False
    jogo_aberto: bool = False

    def frase(self) -> str:
        if not self.lista:
            return "Nenhum jogo na lista de exceções do Steam Input."
        if not self.pendentes:
            return (
                f"{len(self.ligados)} jogo(s) da lista com o Steam Input "
                "ligado — a ponte está de pé."
            )
        nomes = ", ".join(p.rotulo for p in self.pendentes[:3])
        resto = (
            f" e mais {len(self.pendentes) - 3}" if len(self.pendentes) > 3 else ""
        )
        if self.jogo_aberto:
            quando = (
                " Ligo assim que o jogo e a Steam fecharem — não mexo agora "
                "porque fechar a Steam com um jogo aberto mata o jogo."
            )
        elif self.steam_aberta:
            quando = (
                " Ligo assim que a Steam fechar (com a Steam viva a edição é "
                "engolida na saída da Steam)."
            )
        else:
            quando = " Posso ligar agora."
        return (
            f"Na sua lista de exceções, mas com o Steam Input DESLIGADO: "
            f"{nomes}{resto}.{quando}"
        )

    def como_dicionario(self) -> dict[str, object]:
        return {
            "lista": list(self.lista),
            "ligados": list(self.ligados),
            "pendentes": [
                {
                    "appid": p.appid,
                    "rotulo": p.rotulo,
                    "valor": p.valor,
                    "vdf": p.vdf,
                }
                for p in self.pendentes
            ],
            "sandbox": list(self.sandbox),
            "incertos": list(self.incertos),
            "erros": list(self.erros),
            "steam_aberta": self.steam_aberta,
            "jogo_aberto": self.jogo_aberto,
            "frase": self.frase(),
        }


ERROS_DO_VDF = "surrogateescape"


def ler_vdf(vdf: Path) -> str:
    lido = ler_de_terceiro(vdf, errors=ERROS_DO_VDF)
    if lido.texto is None:
        raise OSError(lido.motivo or f"{Path(vdf).name} não existe")
    return lido.texto


def escrever_vdf(vdf: Path, texto: str, *, familia: str) -> Path | None:
    return escrever_de_terceiro(vdf, texto, familia=familia, errors=ERROS_DO_VDF)


def ler_allowlist(config_home: Path | None = None) -> list[str]:
    try:
        return parse_steam_input_allowlist(
            steam_input_allowlist_path(config_home).read_text(encoding="utf-8")
        )
    except OSError:
        return []


def estado_da_ponte(
    home: Path | None = None,
    vdfs: Sequence[Path] | None = None,
    *,
    allowlist: Sequence[str] | None = None,
    config_home: Path | None = None,
) -> Estado:
    alvos = (
        [str(a).strip() for a in allowlist if str(a).strip()]
        if allowlist is not None
        else ler_allowlist(config_home)
    )
    instalados = set(jogos_novos_a_receber(home, config_home=config_home))
    ligados: list[str] = []
    pendentes: list[Pendencia] = []
    sandbox: list[str] = []
    incertos: list[str] = []
    erros: list[str] = []
    vistos: set[str] = set()
    for vdf in vdfs if vdfs is not None else discover_vdfs(home):
        if is_sandboxed_layout(vdf):
            sandbox.append(str(vdf))
            continue
        try:
            texto = ler_vdf(vdf)
        except OSError as exc:
            erros.append(f"{vdf}: {exc}")
            continue
        arvores = ler_arvores(texto)
        if conferir_reguas(texto, arvores) is not None:
            incertos.append(str(vdf))
            continue
        viva = arvore_viva(arvores)
        if viva is None:
            incertos.append(str(vdf))
            continue
        conhecidos = {appid for arvore in arvores for appid in arvore.blocos}
        for appid in alvos:
            atual = viva.chaves.get(appid)
            if atual is not None and atual[0].strip() != DESLIGADO:
                if appid not in vistos:
                    vistos.add(appid)
                    ligados.append(appid)
                continue
            if appid in vistos:
                continue
            if appid not in conhecidos and appid not in instalados:
                continue
            vistos.add(appid)
            pendentes.append(
                Pendencia(
                    appid=appid,
                    rotulo=rotulo_do_jogo(appid, home),
                    valor=atual[0] if atual is not None else None,
                    vdf=str(vdf),
                )
            )
    return Estado(
        lista=alvos,
        ligados=ligados,
        pendentes=pendentes,
        sandbox=sandbox,
        incertos=incertos,
        erros=erros,
        steam_aberta=steam_running(),
        jogo_aberto=steam_game_running(),
    )


def garantir_ponte(
    home: Path | None = None,
    vdfs: Sequence[Path] | None = None,
    *,
    allowlist: Sequence[str] | None = None,
    config_home: Path | None = None,
    dry_run: bool = False,
) -> tuple[str, Estado, list[dict[str, str]]]:
    estado = estado_da_ponte(
        home, vdfs, allowlist=allowlist, config_home=config_home
    )
    detalhe: list[dict[str, str]] = []
    if not estado.pendentes:
        return PONTE_NADA, estado, detalhe
    if not dry_run and estado.jogo_aberto:
        return PONTE_ADIADA_JOGO, estado, detalhe
    if not dry_run and estado.steam_aberta:
        return PONTE_ADIADA_STEAM, estado, detalhe

    alvos = [p.appid for p in estado.pendentes]
    instalados = jogos_novos_a_receber(home, config_home=config_home)
    houve_incerteza = False
    houve_erro = False
    ligou = False
    for vdf in vdfs if vdfs is not None else discover_vdfs(home):
        if is_sandboxed_layout(vdf):
            detalhe.append({"vdf": str(vdf), "appid": "", "desfecho": SANDBOX})
            continue
        try:
            original = ler_vdf(vdf)
        except OSError as exc:
            detalhe.append({"vdf": str(vdf), "appid": "", "desfecho": str(exc)})
            houve_erro = True
            continue
        novo, ligados, pulados = ligar_no_texto(original, alvos, instalados)
        for appid, motivo in pulados:
            detalhe.append({"vdf": str(vdf), "appid": appid, "desfecho": motivo})
            if motivo in (REGUAS_DIVERGEM, ARVORE_DESCONHECIDA):
                houve_incerteza = True
        if not ligados:
            continue
        problema = conferir_escrita(original, novo, ligados)
        if problema is not None:
            detalhe.append({"vdf": str(vdf), "appid": "", "desfecho": problema})
            houve_incerteza = True
            continue
        if not dry_run:
            try:
                escrever_vdf(vdf, novo, familia="steam-input-ponte")
            except OSError as exc:
                detalhe.append({"vdf": str(vdf), "appid": "", "desfecho": str(exc)})
                houve_erro = True
                continue
        ligou = True
        for appid in ligados:
            detalhe.append({"vdf": str(vdf), "appid": appid, "desfecho": PONTE_LIGADA})
    if ligou:
        return PONTE_LIGADA, estado, detalhe
    if houve_erro:
        return PONTE_ERRO, estado, detalhe
    if houve_incerteza:
        return PONTE_INCERTA, estado, detalhe
    return PONTE_NADA, estado, detalhe


def appids_com_autosave(texto: str) -> set[str] | None:
    pilha: list[str] = []
    pendente: str | None = None
    raizes = 0
    achados: set[str] = set()
    for cru in texto.splitlines():
        linha = cru.strip()
        if not linha:
            continue
        if linha == "{":
            if pendente is None:
                return None
            if not pilha:
                raizes += 1
            pilha.append(pendente)
            pendente = None
            continue
        if pendente is not None:
            return None
        if linha == "}":
            if not pilha:
                return None
            pilha.pop()
            continue
        par = _PAR_RE.match(cru)
        if par is not None:
            if not pilha:
                return None
            if (
                len(pilha) == 2
                and par.group("chave").lower() == _AUTOSAVE
                and _APPID_RE.fullmatch(pilha[1])
            ):
                achados.add(pilha[1])
            continue
        so_chave = _SO_CHAVE_RE.match(cru)
        if so_chave is None:
            return None
        pendente = so_chave.group(1)
    if pilha or pendente is not None or raizes > 1:
        return None
    return achados


def pasta_das_configs_por_jogo(vdf: Path) -> Path | None:
    partes = vdf.parts
    if len(partes) < 5 or partes[-4] != "userdata" or partes[-2] != "config":
        return None
    return vdf.parents[3].joinpath(*_PASTA_DAS_CONFIGS, partes[-3], "config")


def configuracao_por_jogo(pasta: Path) -> set[str] | None:
    try:
        if not pasta.exists():
            return set()
        filhos = sorted(pasta.iterdir())
    except OSError:
        return None
    achados: set[str] = set()
    for filho in filhos:
        nome = filho.name
        try:
            if _APPID_RE.fullmatch(nome):
                if filho.is_dir():
                    achados.add(nome)
                continue
            if not (nome.startswith("configset_") and nome.endswith(".vdf")):
                continue
            texto = ler_vdf(filho)
        except (OSError, ValueError):
            return None
        do_arquivo = appids_com_autosave(texto)
        if do_arquivo is None:
            return None
        achados |= do_arquivo
    return achados


def cache_de_apps_da_conta(vdf: Path) -> Path | None:
    partes = vdf.parts
    if len(partes) < 5 or partes[-4] != "userdata" or partes[-2] != "config":
        return None
    return cache_de_apps_da_raiz(vdf.parents[3])


def _instalados(home: Path | None) -> list[str]:
    try:
        from .prontuario_dos_jogos import jogos_instalados
    except ImportError:  # pragma: no cover
        from prontuario_dos_jogos import jogos_instalados  # type: ignore[no-redef]
    return [appid for appid, _, _ in jogos_instalados(home) if appid.isdigit()]


def _ler_allowlist_estrita(config_home: Path | None = None) -> list[str] | None:
    caminho = steam_input_allowlist_path(config_home)
    try:
        if not caminho.exists():
            return []
        return parse_steam_input_allowlist(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def garantir_fora_da_lista_desligado(
    home: Path | None = None,
    vdfs: Sequence[Path] | None = None,
    *,
    allowlist: Sequence[str] | None = None,
    config_home: Path | None = None,
    dry_run: bool = False,
) -> tuple[str, list[dict[str, str]]]:
    detalhe: list[dict[str, str]] = []
    if allowlist is not None:
        lista: list[str] | None = [str(a).strip() for a in allowlist if str(a).strip()]
    else:
        lista = _ler_allowlist_estrita(config_home)
    if lista is None:
        detalhe.append({"vdf": "", "appid": "", "desfecho": LISTA_ILEGIVEL})
        return PONTE_INCERTA, detalhe
    na_lista = set(lista)

    planos: list[tuple[Path, str, list[str]]] = []
    houve_incerteza = False
    houve_erro = False
    instalados = _instalados(home)
    for vdf in vdfs if vdfs is not None else discover_vdfs(home):
        if is_sandboxed_layout(vdf):
            detalhe.append({"vdf": str(vdf), "appid": "", "desfecho": SANDBOX})
            continue
        pasta = pasta_das_configs_por_jogo(vdf)
        configurados = configuracao_por_jogo(pasta) if pasta is not None else None
        if configurados is None:
            detalhe.append({"vdf": str(vdf), "appid": "", "desfecho": CONFIG_ILEGIVEL})
            houve_incerteza = True
            continue
        try:
            original = ler_vdf(vdf)
        except OSError as exc:
            detalhe.append({"vdf": str(vdf), "appid": "", "desfecho": str(exc)})
            houve_erro = True
            continue
        conhecidos = {a for arvore in ler_arvores(original) for a in arvore.blocos}
        cache = cache_de_apps_da_conta(vdf)
        try:
            declarados = (
                steam_input_do_desenvolvedor(cache, conhecidos | set(instalados))
                if cache is not None
                else set()
            )
        except ValueError:
            detalhe.append(
                {"vdf": str(vdf), "appid": "", "desfecho": CACHE_DE_APPS_ILEGIVEL}
            )
            houve_incerteza = True
            declarados = set()
        alvos = sorted(a for a in configurados | declarados if a not in na_lista)
        if not alvos:
            continue
        novo, desligados, pulados = desligar_no_texto(original, alvos, instalados)
        for appid, motivo in pulados:
            detalhe.append({"vdf": str(vdf), "appid": appid, "desfecho": motivo})
            if motivo in (REGUAS_DIVERGEM, ARVORE_DESCONHECIDA):
                houve_incerteza = True
        if not desligados:
            continue
        problema = conferir_escrita(original, novo, desligados, valor=DESLIGADO)
        if problema is not None:
            detalhe.append({"vdf": str(vdf), "appid": "", "desfecho": problema})
            houve_incerteza = True
            continue
        planos.append((vdf, novo, desligados))

    if not planos:
        if houve_erro:
            return PONTE_ERRO, detalhe
        if houve_incerteza:
            return PONTE_INCERTA, detalhe
        return PONTE_NADA, detalhe
    if not dry_run and steam_game_running():
        return PONTE_ADIADA_JOGO, detalhe
    if not dry_run and steam_running():
        return PONTE_ADIADA_STEAM, detalhe

    desligou = False
    for vdf, novo, desligados in planos:
        if not dry_run:
            try:
                escrever_vdf(vdf, novo, familia="steam-input-fora-da-lista")
            except OSError as exc:
                detalhe.append({"vdf": str(vdf), "appid": "", "desfecho": str(exc)})
                houve_erro = True
                continue
        desligou = True
        for appid in desligados:
            detalhe.append(
                {"vdf": str(vdf), "appid": appid, "desfecho": PONTE_DESLIGADA}
            )
    if desligou:
        return PONTE_DESLIGADA, detalhe
    return PONTE_ERRO, detalhe


FAMILIA_DO_GUARDA = "steam-input"


def gravar_vdf(vdf: Path, origem: Path) -> Path | None:
    return escrever_vdf(vdf, ler_vdf(origem), familia=FAMILIA_DO_GUARDA)


_JA_ESTAVA = (JA_LIGADO, JA_DESLIGADO)


def _tem_o_que_dizer(status: str, so_o_que_mudou: bool) -> bool:
    return not (so_o_que_mudou and status == PONTE_NADA)


def _o_que_se_diz(
    detalhe: Sequence[dict[str, str]], so_o_que_mudou: bool
) -> list[dict[str, str]]:
    if not so_o_que_mudou:
        return list(detalhe)
    return [item for item in detalhe if item["desfecho"] not in _JA_ESTAVA]


_SAIDA = {
    PONTE_NADA: 0,
    PONTE_LIGADA: 0,
    PONTE_DESLIGADA: 0,
    PONTE_ADIADA_JOGO: 3,
    PONTE_ADIADA_STEAM: 3,
    PONTE_INCERTA: 4,
    PONTE_ERRO: 1,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="steam_input_ponte",
        description=(
            "Garante o Steam Input LIGADO para os jogos da lista de exceções "
            "(a lista deixa de só preservar e passa a construir a ponte). "
            "Sem argumentos, --estado."
        ),
    )
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--estado", action="store_true", help="o estado em JSON (default)")
    grupo.add_argument(
        "--ligar",
        action="store_true",
        help="liga o Steam Input dos jogos da lista (exige a Steam fechada)",
    )
    grupo.add_argument(
        "--desligar-fora-da-lista",
        action="store_true",
        help=(
            "desliga o Steam Input dos jogos fora da lista que a Steam configurou "
            "por jogo ou que o desenvolvedor pôs no Steam Input (exige a Steam fechada)"
        ),
    )
    grupo.add_argument(
        "--gravar-vdf",
        nargs=2,
        type=Path,
        metavar=("VDF", "ORIGEM"),
        help="troca o VDF pelo texto de ORIGEM, com a cópia de antes e a poda (uso do guarda)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="não escreve nada (com --ligar ou --desligar-fora-da-lista)",
    )
    parser.add_argument(
        "--so-o-que-mudou",
        action="store_true",
        help="diz só o que fez, adiou ou falhou: sem o «nada a fazer» nem o «já estava» por jogo",
    )
    parser.add_argument(
        "--vdf",
        action="append",
        type=Path,
        default=None,
        metavar="ARQUIVO",
        help="usa este localconfig.vdf em vez de procurar (repetível)",
    )
    args = parser.parse_args(argv)

    if args.gravar_vdf:
        try:
            copia = gravar_vdf(*args.gravar_vdf)
        except OSError as exc:
            print(f"[steam-input-ponte] ERRO: {exc}", file=sys.stderr)
            return 1
        print(copia or "")
        return 0

    if args.ligar:
        status, estado, detalhe = garantir_ponte(vdfs=args.vdf, dry_run=args.dry_run)
        if _tem_o_que_dizer(status, args.so_o_que_mudou):
            print(f"[steam-input-ponte] resultado={status}")
            for item in _o_que_se_diz(detalhe, args.so_o_que_mudou):
                alvo = item["appid"] or item["vdf"]
                print(f"[steam-input-ponte] {alvo}: {item['desfecho']}")
            if status != PONTE_LIGADA:
                print(f"[steam-input-ponte] {estado.frase()}")
        return _SAIDA.get(status, 1)

    if args.desligar_fora_da_lista:
        status, detalhe = garantir_fora_da_lista_desligado(
            vdfs=args.vdf, dry_run=args.dry_run
        )
        if _tem_o_que_dizer(status, args.so_o_que_mudou):
            print(f"[steam-input-fora-da-lista] resultado={status}")
            for item in _o_que_se_diz(detalhe, args.so_o_que_mudou):
                alvo = item["appid"] or item["vdf"] or "-"
                print(f"[steam-input-fora-da-lista] {alvo}: {item['desfecho']}")
        return _SAIDA.get(status, 1)

    estado = estado_da_ponte(vdfs=args.vdf)
    print(json.dumps(estado.como_dicionario(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
