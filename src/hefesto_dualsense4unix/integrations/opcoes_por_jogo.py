#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Any, TypedDict

try:
    from .steam_launch_options import (
        _vdf_unescape,
        com_o_atalho,
        discover_vdfs,
        e_a_arvore_canonica,
        garantir_blocos_no_texto,
        inicio_do_trecho_do_jogo,
        is_sandboxed_layout,
        ler_jogos_sem_wrapper,
        sem_o_atalho,
        sem_wrapper_path,
        steam_game_running,
        steam_running,
        tem_o_atalho,
    )
    from .vigia_do_jogo_novo import jogos_novos_a_receber
except ImportError:  # pragma: no cover
    from steam_launch_options import (  # type: ignore[no-redef]
        _vdf_unescape,
        com_o_atalho,
        discover_vdfs,
        e_a_arvore_canonica,
        garantir_blocos_no_texto,
        inicio_do_trecho_do_jogo,
        is_sandboxed_layout,
        ler_jogos_sem_wrapper,
        sem_o_atalho,
        sem_wrapper_path,
        steam_game_running,
        steam_running,
        tem_o_atalho,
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

try:
    from ..utils.saida_do_diario import escreve_no_diario
except ImportError:  # pragma: no cover
    from hefesto_dualsense4unix.utils.saida_do_diario import escreve_no_diario

TABELA_RELPATH = "hefesto-dualsense4unix/opcoes_por_jogo.txt"

CABECALHO = """\
# As opções de inicialização que você quer em cada jogo da Steam.
#
# Formato:  <appid><TAB><opções, terminando em %command%>
# Linhas começando com # são comentário.
#
# O Hefesto compõe UMA linha só no localconfig.vdf: o atalho dele na frente
# (que é o que faz o controle chegar no rádio) e as suas opções atrás. O jogo
# que estiver no `jogos_sem_wrapper.txt` recebe as suas opções SEM o atalho.
#
# Quem aplica é o vigia `hefesto-steam-input-guard`, com a Steam fechada.
# Pela linha de comando:  python3 -m hefesto_dualsense4unix.integrations.opcoes_por_jogo --listar
"""

APLICADO = "aplicado"
DESFEITO = "desfeito_pela_steam"
NADA = "nada_a_fazer"
ADIADO_JOGO = "adiado_jogo_aberto"
ADIADO_STEAM = "adiado_steam_aberta"
ERRO = "erro"
SEM_CONTA = "conta_logada_desconhecida"
LINHA_DO_USUARIO_DIVERGE = "linha_do_usuario_diverge"

OK = "ok"
NOVO = "novo"
DESFEITO_NA_ESCRITA = "desfeito_na_escrita"
DESFEITO_DEPOIS = "desfeito"
FORA_DO_LUGAR = "fora_do_lugar"

DEFEITOS = (DESFEITO_NA_ESCRITA, DESFEITO_DEPOIS, FORA_DO_LUGAR, SEM_CONTA)

AVISO_DO_DEFEITO = {
    DESFEITO_NA_ESCRITA: (
        "a Steam não guardou a opção que o Hefesto escreveu; ele tenta de novo quando a Steam "
        "fechar, e se repetir confira o localconfig.vdf"
    ),
    DESFEITO_DEPOIS: (
        "a opção que o Hefesto pôs foi reescrita (pela Steam ou à mão); o Hefesto repõe "
        "assim que a Steam fechar"
    ),
    FORA_DO_LUGAR: (
        "a opção está num bloco que a Steam não lê; o Hefesto alinha na próxima aplicação, "
        "com a Steam fechada"
    ),
    SEM_CONTA: (
        "o Hefesto não sabe qual conta a Steam abre (config/loginusers.vdf), e por isso não "
        "escreve as opções por jogo; abra a Steam uma vez com a sua conta"
    ),
}

REGISTRO_BASENAME = "opcoes-escritas.json"
ESCRITO_E_CONFERIDO = "aplicado"
ESCRITO_E_DESFEITO = "desfeito"
A_TIRAR = "a_tirar"

_APPID = re.compile(r"^[0-9]{1,10}$")

CONTRATO_DA_LINHA = (
    "contrato:steam-localconfig — a Steam lê a opção de cada jogo na LaunchOptions "
    "filha direta de Software/Valve/Steam/apps/<appid>, no localconfig.vdf da conta logada"
)

_BASE_DO_STEAMID64 = 76561197960265728

_PAR_DO_VDF = re.compile(r'^\s*"((?:[^"\\]|\\.)*)"\s+"((?:[^"\\]|\\.)*)"\s*$')
_CHAVE_DO_VDF = re.compile(r'^\s*"((?:[^"\\]|\\.)*)"\s*$')


def tabela_path(config_home: Path | None = None) -> Path:
    if config_home is not None:
        base = config_home
    else:
        env = os.environ.get("XDG_CONFIG_HOME")
        base = Path(env) if env else Path.home() / ".config"
    return base / TABELA_RELPATH


def parse(texto: str) -> dict[str, str]:
    achadas: dict[str, str] = {}
    for linha in texto.splitlines():
        crua = linha.strip()
        if not crua or crua.startswith("#"):
            continue
        partes = crua.split("\t", 1) if "\t" in crua else crua.split(None, 1)
        if len(partes) != 2:
            continue
        appid, opcoes = partes[0].strip(), partes[1].strip()
        if not _APPID.match(appid) or not opcoes:
            continue
        achadas[appid] = opcoes
    return achadas


def ler(config_home: Path | None = None) -> dict[str, str]:
    return parse(ler_de_terceiro(tabela_path(config_home)).texto or "")


class TabelaIlegivelError(ValueError):
    ...


def _texto_para_escrever(config_home: Path | None) -> str:
    leitura = ler_de_terceiro(tabela_path(config_home))
    if leitura.ilegivel:
        raise TabelaIlegivelError(f"{leitura.motivo}; o Hefesto não grava por cima da tabela")
    return leitura.texto or CABECALHO


def _com_a_linha(texto: str, appid: str, opcoes: str | None) -> str:
    saida: list[str] = []
    achou = False
    for linha in texto.splitlines(keepends=True):
        if appid not in parse(linha):
            saida.append(linha)
            continue
        if opcoes is not None and not achou:
            saida.append(f"{appid}\t{opcoes}\n")
        achou = True
    if opcoes is not None and not achou:
        if saida and not saida[-1].endswith("\n"):
            saida[-1] += "\n"
        saida.append(f"{appid}\t{opcoes}\n")
    return "".join(saida)


def gravar(tabela: dict[str, str], config_home: Path | None = None) -> Path:
    destino = tabela_path(config_home)
    corpo = "".join(f"{a}\t{o}\n" for a, o in sorted(tabela.items(), key=lambda x: int(x[0])))
    escrever_de_terceiro(destino, CABECALHO + corpo, familia="hefesto-tabela")
    return destino


def definir(appid: int | str, opcoes: str, config_home: Path | None = None) -> str:
    chave = str(appid).strip()
    if not _APPID.match(chave):
        raise ValueError(f"appid inválido: {appid!r}")
    valor = opcoes.strip()
    if not valor:
        raise ValueError("opções vazias — para tirar o jogo da tabela, use `tirar`")
    texto = _texto_para_escrever(config_home)
    escrever_de_terceiro(
        tabela_path(config_home), _com_a_linha(texto, chave, valor), familia="hefesto-tabela")
    return valor


def tirar(
    appid: int | str,
    config_home: Path | None = None,
    estado_home: Path | None = None,
) -> bool:
    chave = str(appid).strip()
    texto = _texto_para_escrever(config_home)
    if chave not in parse(texto):
        return False
    escrever_de_terceiro(
        tabela_path(config_home), _com_a_linha(texto, chave, None), familia="hefesto-tabela")
    registro = ler_registro(estado_home)
    if chave in registro:
        registro[chave]["resultado"] = A_TIRAR
        gravar_registro(registro, estado_home)
    return True


def registro_path(estado_home: Path | None = None) -> Path:
    if estado_home is not None:
        base = estado_home
    else:
        env = os.environ.get("XDG_STATE_HOME", "").strip()
        base = Path(env) if env else Path.home() / ".local" / "state"
    return base / "hefesto-dualsense4unix" / REGISTRO_BASENAME


def ler_registro(estado_home: Path | None = None) -> dict[str, dict[str, str]]:
    try:
        caminho = registro_path(estado_home)
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    jogos = dados.get("jogos") if isinstance(dados, dict) else None
    if not isinstance(jogos, dict):
        return {}
    return {
        str(a): {str(k): str(v) for k, v in e.items()}
        for a, e in jogos.items()
        if str(a).isdigit() and isinstance(e, dict)
    }


def gravar_registro(
    registro: dict[str, dict[str, str]], estado_home: Path | None = None
) -> bool:
    destino = registro_path(estado_home)
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(destino.name + ".hefesto-tmp")
        tmp.write_text(
            json.dumps({"schema": 1, "jogos": registro}, ensure_ascii=False, indent=2,
                       sort_keys=True) + "\n",
            encoding="utf-8",
        )
        tmp.replace(destino)
    except OSError:
        return False
    return True


def linha_desejada(opcoes: str, *, com_atalho: bool) -> str:
    limpo = opcoes.strip()
    return (com_o_atalho(limpo) or limpo) if com_atalho else limpo


def _valor_do_vdf(bruto: str) -> str:
    return bruto.replace("\\", "\\\\").replace('"', '\\"')


def _e_chave(nu: str) -> bool:
    return nu.startswith('"') and nu.endswith('"') and nu.count('"') == 2


_TOKEN_DA_LINHA = re.compile(r"""(?:[^\s'"]|'[^']*'|"[^"]*")+""")
_COMANDO = "%command%"


def _tokens(linha: str) -> list[str]:
    return _TOKEN_DA_LINHA.findall(linha)


def _acha(tokens: list[str], trecho: list[str]) -> int | None:
    if not trecho:
        return None
    for i in range(len(tokens) - len(trecho) + 1):
        if tokens[i: i + len(trecho)] == trecho:
            return i
    return None


def _parte_antes_e_depois(tokens: list[str]) -> tuple[list[str], list[str], bool] | None:
    if tokens.count(_COMANDO) > 1:
        return None
    if _COMANDO not in tokens:
        return [], tokens, False
    i = tokens.index(_COMANDO)
    return tokens[:i], tokens[i + 1:], True


def _sem(tokens: list[str], tirar: list[str]) -> list[str]:
    resto = list(tokens)
    for t in tirar:
        if t in resto:
            resto.remove(t)
    return resto


_ATRIBUICAO = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _atribuicoes_e_resto(tokens: list[str]) -> tuple[list[str], list[str]]:
    i = 0
    while i < len(tokens) and _ATRIBUICAO.match(tokens[i]):
        i += 1
    return tokens[:i], tokens[i:]


def _opcoes_da_linha(linha: str) -> tuple[list[str], list[str]] | None:
    partes = _parte_antes_e_depois(_tokens(sem_o_atalho(linha)))
    return None if partes is None else (partes[0], partes[1])


def compor_linha(vivo: str, desejada: str, anterior: str = "") -> str | None:
    if vivo == desejada:
        return desejada
    if not vivo.strip() or vivo.strip() == _COMANDO:
        return desejada
    com_atalho = tem_o_atalho(desejada)
    vivo, quer = sem_o_atalho(vivo), _tokens(sem_o_atalho(desejada))
    vivos = _tokens(vivo)
    if anterior:
        antiga = _tokens(sem_o_atalho(anterior))
        i = _acha(vivos, antiga) if antiga else None
        if i is not None:
            spans = [m.span() for m in _TOKEN_DA_LINHA.finditer(vivo)]
            junta = vivo[: spans[i][0]] + " ".join(quer) + vivo[spans[i + len(antiga) - 1][1]:]
            return com_o_atalho(junta) if com_atalho else junta
    pos = 0
    if _COMANDO in vivo:
        lugar = inicio_do_trecho_do_jogo(vivo)
        if lugar is None or lugar[1]:
            return None
        pos = len(_tokens(vivo[: lugar[0]]))
    antes_do_trecho, resto = vivos[:pos], vivos[pos:]
    dele = _parte_antes_e_depois(resto)
    nosso = _opcoes_da_linha(desejada)
    if dele is None or nosso is None:
        return None
    antigo = _opcoes_da_linha(anterior) if anterior else ([], [])
    if antigo is None:
        antigo = ([], [])
    pre_dele = _sem(dele[0], nosso[0] + antigo[0])
    pos_dele = _sem(dele[1], nosso[1] + antigo[1])
    tinha_comando = dele[2] or _COMANDO in quer
    novo = list(antes_do_trecho)
    var_dele, cmd_dele = _atribuicoes_e_resto(pre_dele)
    var_nossa, cmd_nosso = _atribuicoes_e_resto(nosso[0])
    novo += var_dele + var_nossa + cmd_dele + cmd_nosso
    if tinha_comando:
        novo.append(_COMANDO)
    novo += pos_dele + nosso[1]
    return com_o_atalho(" ".join(novo)) if com_atalho else " ".join(novo)


def compor_opcoes_vdf_text(
    texto: str,
    desejadas: dict[str, str],
    escritas: dict[str, str] | None = None,
    instalados: Sequence[str] = (),
    a_desfazer: Collection[str] = (),
) -> tuple[str, list[str], list[tuple[str, str]], dict[str, str]]:
    escritas = escritas or {}
    texto, _ = garantir_blocos_no_texto(
        texto, [a for a in desejadas if a in instalados and a not in a_desfazer])
    pilha: list[str] = []
    saida: list[str] = []
    aplicados: list[str] = []
    pulados: list[tuple[str, str]] = []
    compostos: dict[str, str] = {}
    vistos: set[str] = set()
    quadro: dict[str, Any] | None = None

    def fechar() -> None:
        assert quadro is not None
        appid = str(quadro["appid"])
        vistos.add(appid)
        linhas: list[tuple[int, bool, re.Match[str]]] = quadro["linhas"]
        diretas = [v for v in linhas if v[1]]
        if not linhas and appid in a_desfazer:
            pulados.append((appid, "ja_e_o_desejado"))
            return
        referencia = (diretas or linhas)[0] if linhas else None
        vivo = _vdf_unescape(referencia[2].group(3)) if referencia else ""
        composto = compor_linha(vivo, desejadas[appid], escritas.get(appid, ""))
        if composto is None:
            pulados.append((appid, LINHA_DO_USUARIO_DIVERGE))
            return
        querido = _valor_do_vdf(composto)
        mudou = False
        for idx, _, casou in linhas:
            if casou.group(3) != querido:
                saida[idx] = (
                    f'{casou.group(1)}"LaunchOptions"{casou.group(2)}"{querido}"{casou.group(4)}'
                )
                mudou = True
        if not diretas:
            saida.append(f'{quadro["recuo"]}"LaunchOptions"\t\t"{querido}"\n')
            mudou = True
        compostos[appid] = composto
        if mudou:
            aplicados.append(appid)
        else:
            pulados.append((appid, "ja_e_o_desejado"))

    for linha in texto.splitlines(keepends=True):
        nu = linha.strip()
        if _e_chave(nu):
            pilha.append(nu.strip('"'))
            saida.append(linha)
            continue
        if nu == "{":
            saida.append(linha)
            if (
                quadro is None
                and pilha
                and _APPID.match(pilha[-1])
                and e_a_arvore_canonica(pilha[:-1])
            ):
                base = linha[: len(linha) - len(linha.lstrip())]
                quadro = {
                    "appid": pilha[-1], "fundo": len(pilha), "recuo": base + "\t",
                    "linhas": [],
                }
            continue
        if nu == "}":
            if quadro is not None and len(pilha) == quadro["fundo"]:
                if str(quadro["appid"]) in desejadas:
                    fechar()
                quadro = None
            if pilha:
                pilha.pop()
            saida.append(linha)
            continue
        casou = re.match(r'^(\s*)"LaunchOptions"(\s*)"((?:[^"\\]|\\.)*)"(\s*)$', linha)
        if casou and quadro is not None and str(quadro["appid"]) in desejadas:
            quadro["linhas"].append((len(saida), len(pilha) == quadro["fundo"], casou))
        saida.append(linha)

    for appid in desejadas:
        if appid not in vistos:
            pulados.append((appid, "jogo_nao_esta_neste_vdf"))
    return "".join(saida), aplicados, pulados, compostos


def lugares_das_opcoes(texto: str, appid: str) -> tuple[bool, list[tuple[bool, str]]]:
    pilha: list[str] = []
    achados: list[tuple[bool, str]] = []
    presente = False
    fundo: int | None = None
    for linha in texto.splitlines():
        nu = linha.strip()
        if _e_chave(nu):
            pilha.append(nu.strip('"'))
            continue
        if nu == "{":
            if (
                fundo is None
                and pilha
                and pilha[-1] == appid
                and e_a_arvore_canonica(pilha[:-1])
            ):
                fundo = len(pilha)
                presente = True
            continue
        if nu == "}":
            if fundo is not None and len(pilha) == fundo:
                fundo = None
            if pilha:
                pilha.pop()
            continue
        par = _PAR_DO_VDF.match(linha)
        if par and fundo is not None and par.group(1).lower() == "launchoptions":
            achados.append((len(pilha) == fundo, par.group(2)))
    return presente, achados


def opcoes_lidas_do_jogo(texto: str, appid: str) -> list[str]:
    return [valor for _, valor in lugares_das_opcoes(texto, appid)[1]]


def conta_logada(raiz: Path) -> str | None:
    texto = (raiz / "config" / "loginusers.vdf").read_text(
        encoding="utf-8", errors="replace")
    pilha: list[str] = []
    contas: dict[str, dict[str, str]] = {}
    for linha in texto.splitlines():
        nu = linha.strip()
        if _e_chave(nu):
            pilha.append(nu.strip('"'))
            continue
        if nu == "{":
            continue
        if nu == "}":
            if pilha:
                pilha.pop()
            continue
        par = _PAR_DO_VDF.match(linha)
        if par and len(pilha) == 2 and pilha[0].lower() == "users":
            contas.setdefault(pilha[1], {})[par.group(1).lower()] = par.group(2)
    contas = {c: d for c, d in contas.items() if c.isdigit()}
    if not contas:
        return None
    marcadas = [c for c, d in contas.items() if d.get("mostrecent") == "1"]

    def _quando(conta: str) -> int:
        bruto = contas[conta].get("timestamp", "")
        return int(bruto) if bruto.isdigit() else 0

    escolhida = max(marcadas or list(contas), key=_quando)
    numero = int(escolhida)
    return str(numero - _BASE_DO_STEAMID64 if numero > _BASE_DO_STEAMID64 else numero)


def so_a_conta_logada(
    alvos: list[Path],
) -> tuple[list[Path], list[dict[str, str]]]:
    por_raiz: dict[Path | None, list[Path]] = {}
    for vdf in alvos:
        forma = (
            len(vdf.parents) > 3
            and vdf.parent.name == "config"
            and vdf.parent.parent.parent.name == "userdata"
        )
        por_raiz.setdefault(vdf.parents[3] if forma else None, []).append(vdf)
    aceitos: list[Path] = []
    pulados: list[dict[str, str]] = []
    for raiz, vdfs in por_raiz.items():
        if raiz is None:
            aceitos.extend(vdfs)
            continue
        try:
            logada = conta_logada(raiz)
        except OSError:
            logada = None
        for vdf in vdfs:
            conta = vdf.parent.parent.name
            if (logada is not None and conta == logada) or (
                logada is None and len(vdfs) == 1
            ):
                aceitos.append(vdf)
            else:
                motivo = SEM_CONTA if logada is None else "conta_nao_logada"
                pulados.append({"vdf": str(vdf), "appid": "", "reason": motivo})
    return aceitos, pulados


class Relato(TypedDict):
    status: str
    aplicados: list[dict[str, str]]
    pulados: list[dict[str, str]]
    erros: list[dict[str, str]]
    desfeitos: list[dict[str, str]]
    vdfs: int


def aplicar(
    home: Path | None = None,
    vdfs: list[Path] | None = None,
    *,
    config_home: Path | None = None,
    estado_home: Path | None = None,
    dry_run: bool = False,
    sem_o_atalho_em_tudo: bool = False,
) -> Relato:
    tabela = ler(config_home)
    relato: Relato = {
        "status": NADA, "aplicados": [], "pulados": [], "erros": [],
        "desfeitos": [], "vdfs": 0,
    }
    registro = ler_registro(estado_home)
    a_desfazer = {
        a for a, e in registro.items() if e.get("resultado") == A_TIRAR and a not in tabela}
    if not tabela and not a_desfazer:
        return relato
    if steam_game_running():
        relato["status"] = ADIADO_JOGO
        return relato
    if steam_running():
        relato["status"] = ADIADO_STEAM
        return relato

    sem_atalho = set(ler_jogos_sem_wrapper())
    desejadas = {
        appid: linha_desejada(
            opcoes, com_atalho=appid not in sem_atalho and not sem_o_atalho_em_tudo)
        for appid, opcoes in [*tabela.items(), *((a, _COMANDO) for a in a_desfazer)]
    }
    todos = list(vdfs) if vdfs is not None else discover_vdfs(home)
    alvos, de_outra_conta = so_a_conta_logada(todos)
    aplicados: list[dict[str, str]] = []
    pulados = [p for p in de_outra_conta if p["reason"] != SEM_CONTA]
    erros = [
        {**p, "reason": f"{SEM_CONTA}: o config/loginusers.vdf não diz qual das contas "
                       f"a Steam abre ({p['vdf']})"}
        for p in de_outra_conta if p["reason"] == SEM_CONTA
    ]
    desfeitos: list[dict[str, str]] = []
    anotar: list[tuple[str, str, str]] = []
    escritas = {a: e.get("valor", "") for a, e in registro.items()}
    instalados = jogos_novos_a_receber(home, config_home=config_home)
    for vdf in alvos:
        if is_sandboxed_layout(vdf):
            pulados.append({"vdf": str(vdf), "appid": "", "reason": "vdf_sandbox"})
            continue
        try:
            texto = vdf.read_text(encoding="utf-8", errors="surrogateescape")
        except OSError as exc:
            erros.append({"vdf": str(vdf), "appid": "", "reason": str(exc)})
            continue
        novo, feitos, deixados, compostos = compor_opcoes_vdf_text(
            texto, desejadas, escritas, instalados, a_desfazer)
        relato["vdfs"] += 1
        pulados.extend(
            {"vdf": str(vdf), "appid": a, "reason": m} for a, m in deixados
        )
        anotar.extend(
            (a, str(vdf), ESCRITO_E_CONFERIDO) for a, m in deixados if m == "ja_e_o_desejado"
        )
        if not feitos or novo == texto:
            continue
        if dry_run:
            aplicados.extend({"vdf": str(vdf), "appid": a, "reason": "dry-run"} for a in feitos)
            continue
        try:
            escrever_de_terceiro(
                vdf, novo, familia="hefesto-opcoes", errors="surrogateescape", conferir=False)
            no_disco = vdf.read_text(encoding="utf-8", errors="surrogateescape")
        except OSError as exc:
            erros.append({"vdf": str(vdf), "appid": "", "reason": str(exc)})
            continue
        for appid in feitos:
            lidas = opcoes_lidas_do_jogo(no_disco, appid)
            querida = _valor_do_vdf(compostos[appid])
            if lidas and all(valor == querida for valor in lidas):
                aplicados.append({"vdf": str(vdf), "appid": appid, "reason": ""})
                anotar.append((appid, str(vdf), ESCRITO_E_CONFERIDO))
            else:
                desfeitos.append({
                    "vdf": str(vdf), "appid": appid, "reason": CONTRATO_DA_LINHA})
                anotar.append((appid, str(vdf), ESCRITO_E_DESFEITO))

    relato["aplicados"], relato["pulados"], relato["erros"] = aplicados, pulados, erros
    relato["desfeitos"] = desfeitos
    if anotar and not dry_run:
        _anotar_no_registro(anotar, desejadas, estado_home, a_desfazer)
    if erros:
        relato["status"] = ERRO
    elif desfeitos:
        relato["status"] = DESFEITO
    elif aplicados:
        relato["status"] = APLICADO
    return relato


def _conta_do_vdf(vdf: str) -> str:
    partes = Path(vdf).parts
    return partes[-3] if len(partes) >= 3 and partes[-3].isdigit() else ""


def _anotar_no_registro(
    anotar: list[tuple[str, str, str]],
    desejadas: dict[str, str],
    estado_home: Path | None,
    a_desfazer: Collection[str] = (),
) -> None:
    registro = ler_registro(estado_home)
    agora = time.strftime("%Y-%m-%dT%H:%M:%S")
    for appid, vdf, resultado in anotar:
        if appid in a_desfazer:
            if resultado == ESCRITO_E_CONFERIDO:
                registro.pop(appid, None)
            continue
        registro[appid] = {
            "valor": desejadas[appid], "conta": _conta_do_vdf(vdf),
            "quando": agora, "resultado": resultado,
        }
    gravar_registro(registro, estado_home)


def lembrar_a_linha(appid: str, valor: str, estado_home: Path | None = None) -> None:
    registro = ler_registro(estado_home)
    registro[appid] = {
        "valor": valor, "conta": "", "quando": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "resultado": ESCRITO_E_DESFEITO,
    }
    gravar_registro(registro, estado_home)


def conferir(
    home: Path | None = None,
    vdfs: list[Path] | None = None,
    *,
    config_home: Path | None = None,
    estado_home: Path | None = None,
) -> dict[str, Any]:
    resultado: dict[str, Any] = {"jogos": [], "defeitos": []}
    try:
        tabela = ler(config_home)
        if not tabela:
            return resultado
        sem_atalho = set(
            ler_jogos_sem_wrapper(sem_wrapper_path(config_home))
            if config_home is not None else ler_jogos_sem_wrapper()
        )
        todos = list(vdfs) if vdfs is not None else discover_vdfs(home)
        alvos, de_outra_conta = so_a_conta_logada(todos)
        registro = ler_registro(estado_home)
        for p in de_outra_conta:
            if p["reason"] == SEM_CONTA:
                resultado["defeitos"].append(
                    {"appid": "", "estado": SEM_CONTA, "vdf": p["vdf"]})
        for vdf in alvos:
            if is_sandboxed_layout(vdf):
                continue
            texto = vdf.read_text(encoding="utf-8", errors="surrogateescape")
            for appid, opcoes in tabela.items():
                presente, achados = lugares_das_opcoes(texto, appid)
                if not presente:
                    continue
                desejada = linha_desejada(opcoes, com_atalho=appid not in sem_atalho)
                diretas = [v for direta, v in achados if direta]
                if diretas and all(
                    compor_linha(_vdf_unescape(v), desejada, desejada) == _vdf_unescape(v)
                    for _, v in achados
                ):
                    estado = OK
                elif achados and not diretas:
                    estado = FORA_DO_LUGAR
                else:
                    anotado = registro.get(appid, {})
                    escrito = anotado.get("valor") == linha_desejada(
                        opcoes, com_atalho=appid not in sem_atalho
                    ) and anotado.get("conta") == _conta_do_vdf(str(vdf))
                    if escrito and anotado.get("resultado") == ESCRITO_E_DESFEITO:
                        estado = DESFEITO_NA_ESCRITA
                    elif escrito and anotado.get("resultado") == ESCRITO_E_CONFERIDO:
                        estado = DESFEITO_DEPOIS
                    else:
                        estado = NOVO
                item = {"appid": appid, "estado": estado, "vdf": str(vdf)}
                resultado["jogos"].append(item)
                if estado in DEFEITOS:
                    resultado["defeitos"].append(item)
    except OSError:
        return {"jogos": [], "defeitos": []}
    return resultado


def _imprimir(relato: Relato, *, quieto: bool = False) -> int:
    for item in relato["aplicados"]:
        print(f"[opcoes-por-jogo] {item['appid']}: aplicado")
    for item in relato["desfeitos"]:
        print(
            f"[opcoes-por-jogo] {item['appid']}: {DESFEITO} — o vdf não guarda a opção "
            f"onde a Steam a lê ({item['reason']})",
            file=sys.stderr,
        )
    for item in relato["pulados"]:
        if item["reason"] == LINHA_DO_USUARIO_DIVERGE:
            print(
                f"[opcoes-por-jogo] {item['appid']}: {LINHA_DO_USUARIO_DIVERGE} — a linha que "
                "você escreveu não cabe com a da tabela sem perder uma parte; ficou como estava",
                file=sys.stderr,
            )
    for item in relato["erros"]:
        print(f"[opcoes-por-jogo] erro: {item['reason']}", file=sys.stderr)
    if not (quieto and relato["status"] == NADA):
        print(f"[opcoes-por-jogo] resultado={relato['status']}")
    if relato["status"] in (ADIADO_JOGO, ADIADO_STEAM):
        return 3
    return 1 if relato["status"] in (ERRO, DESFEITO) else 0


def _correcoes_de_video(
    *, dry_run: bool = False, manter: bool = True, concluir: bool = False
) -> None:
    try:
        try:
            from . import correcoes_de_video as video
        except ImportError:  # pragma: no cover
            import correcoes_de_video as video  # type: ignore[no-redef]
        atos = video.manter(dry_run=dry_run)["atos"] if manter else []
        if concluir:
            atos = video.concluir()
        video.imprimir(atos)
    except (OSError, ValueError, KeyError, TabelaIlegivelError) as exc:
        print(f"[correcao-de-video] erro: {exc}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="opcoes_por_jogo",
        description=(
            "A tabela de opções de inicialização por jogo: o Hefesto compõe o "
            "atalho dele com as opções que você declarar. Sem argumentos, "
            "--listar."
        ),
    )
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--listar", action="store_true", help="a tabela (default)")
    grupo.add_argument("--json", action="store_true", help="a tabela em JSON")
    grupo.add_argument(
        "--aplicar", action="store_true",
        help="escreve a tabela no vdf (exige Steam fechada; adia se não der)",
    )
    grupo.add_argument(
        "--definir", nargs=2, metavar=("APPID", "OPCOES"),
        help="põe ou troca as opções de um jogo",
    )
    grupo.add_argument("--tirar", metavar="APPID", help="tira um jogo da tabela")
    grupo.add_argument(
        "--conferir", action="store_true",
        help="confere a tabela contra o que a Steam guarda agora (só lê; JSON)",
    )
    parser.add_argument("--dry-run", action="store_true", help="não escreve (com --aplicar)")
    parser.add_argument(
        "--vdf", action="append", type=Path, default=None, metavar="ARQUIVO",
        help="localconfig.vdf explícito (repetível; default: descoberta automática)",
    )
    args = parser.parse_args(argv)

    if args.definir:
        appid, opcoes = args.definir
        try:
            valor = definir(appid, opcoes)
        except ValueError as exc:
            print(f"[opcoes-por-jogo] recusado: {exc}", file=sys.stderr)
            return 2
        print(f"[opcoes-por-jogo] {appid}: {valor}")
        print(f"[opcoes-por-jogo] tabela em {tabela_path()}")
        return 0
    if args.tirar:
        try:
            tirou = tirar(args.tirar)
        except ValueError as exc:
            print(f"[opcoes-por-jogo] recusado: {exc}", file=sys.stderr)
            return 2
        print(f"[opcoes-por-jogo] {args.tirar}: " + ("tirado" if tirou else "não estava na tabela"))
        return 0
    if args.conferir:
        print(json.dumps(conferir(vdfs=args.vdf), ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if args.aplicar:
        _correcoes_de_video(dry_run=args.dry_run)
        codigo = _imprimir(
            aplicar(vdfs=args.vdf, dry_run=args.dry_run), quieto=escreve_no_diario())
        _correcoes_de_video(concluir=not args.dry_run, manter=False)
        return codigo
    tabela = ler()
    if args.json:
        print(json.dumps(tabela, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if not tabela:
        print(f"[opcoes-por-jogo] tabela vazia ({tabela_path()})")
        return 0
    sem_atalho = set(ler_jogos_sem_wrapper())
    for appid, opcoes in sorted(tabela.items(), key=lambda x: int(x[0])):
        marca = " (sem o atalho, por escolha sua)" if appid in sem_atalho else ""
        print(f"[opcoes-por-jogo] {appid}\t{opcoes}{marca}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
