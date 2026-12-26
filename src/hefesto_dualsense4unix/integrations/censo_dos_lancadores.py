from __future__ import annotations

import contextlib
import contextvars
import fnmatch
import glob
import json
import os
import re
import selectors
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, NamedTuple, cast

from hefesto_dualsense4unix.integrations.identidade_de_janela import umu_por_chave_do_heroic
from hefesto_dualsense4unix.integrations.steam_launch_options import (
    _pasta_dos_processos,
    e_deste_lar,
    pastas_steamapps,
)
from hefesto_dualsense4unix.utils.arquivo_de_terceiro import escrever as escrever_de_terceiro
from hefesto_dualsense4unix.utils.bwrap import bwrap_monta_pelo_descritor

NUNCA_ABERTO = "nunca_aberto"
LIDO = "lido"
ILEGIVEL = "ilegivel"

SEM_BIBLIOTECA = "sem_biblioteca"

FRASE_NUNCA_ABERTO = "Abra {nome} uma vez e o Hefesto lê a biblioteca."


@dataclass(frozen=True)
class JogoDoLancador:
    chave: str
    nome: str
    loja: str = ""
    instalado: bool = False
    caminho: Path | None = None
    executavel: str = ""
    umu_id: str = ""
    appid_da_steam: str = ""
    dlc: bool = False
    configuracao: Path | None = None
    pelo_proton: bool = False
    titulo_do_jogo: str = ""
    janela: str = ""
    proton: str = ""
    abrir: tuple[str, ...] = ()
    extensao: str = ""
    janelas_do_emulador: tuple[str, ...] = ()

    @property
    def classe_de_janela(self) -> str:
        from hefesto_dualsense4unix.integrations.identidade_de_janela import classe_de_janela

        if self.janela:
            return self.janela
        return classe_de_janela(
            umu_id=self.umu_id, appid_da_steam=self.appid_da_steam,
            executavel=self.executavel)

    @property
    def e_acessorio(self) -> bool:
        return self.dlc


@dataclass(frozen=True)
class BibliotecaDoLancador:
    lancador: str
    estado: str = NUNCA_ABERTO
    onde: Path | None = None
    jogos: list[JogoDoLancador] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)

    @property
    def instalados(self) -> list[JogoDoLancador]:
        return [j for j in self.jogos if j.instalado]

    @property
    def resumo(self) -> str:
        if self.estado == SEM_BIBLIOTECA:
            return ""
        if self.estado == NUNCA_ABERTO:
            return FRASE_NUNCA_ABERTO.format(nome=self.lancador)
        if self.estado == ILEGIVEL:
            return f"A biblioteca está aqui e não pôde ser lida: {self.erros[0]}" \
                if self.erros else "A biblioteca está aqui e não pôde ser lida."
        n, k = len(self.jogos), len(self.instalados)
        if not n:
            return "A biblioteca está vazia."
        return (f"{n} {'jogo' if n == 1 else 'jogos'} na biblioteca · "
                f"{k} {'instalado' if k == 1 else 'instalados'}")


@dataclass(frozen=True)
class _Onde:
    lar: Path
    config: Path
    dados: Path
    raiz_sistema: Path | None = None


def _do_ambiente(variavel: str) -> Path | None:
    valor = os.environ.get(variavel, "").strip()
    return Path(valor) if os.path.isabs(valor) else None


def _onde(lar: Path | None = None, xdg_config: Path | None = None,
          xdg_data: Path | None = None, raiz_sistema: Path | None = None) -> _Onde:
    if lar is None:
        lar = Path.home()
        xdg_config = xdg_config or _do_ambiente("XDG_CONFIG_HOME")
        xdg_data = xdg_data or _do_ambiente("XDG_DATA_HOME")
    return _Onde(lar, xdg_config or lar / ".config", xdg_data or lar / ".local/share",
                 raiz_sistema)


def _casas(lancador: str, onde: _Onde) -> tuple[tuple[Path, Path], ...]:
    app_id, sub = _ONDE.get(lancador, ("", ""))
    if not sub:
        return ()
    caixa = onde.lar / ".var/app" / app_id
    return ((caixa / "config" / sub, caixa / "data" / sub),
            (onde.config / sub, onde.dados / sub))


def _pasta_da_casa(lancador: str, config: Path, dados: Path) -> Path | None:
    if config.is_dir():
        return config
    if lancador in _CONFIG_CAI_NOS_DADOS and dados.is_dir():
        return dados
    return None


def _pastas_lidas(lancador: str, onde: _Onde) -> tuple[Path, ...]:
    achadas = [(i, pasta) for i, (config, dados) in enumerate(_casas(lancador, onde))
               if (pasta := _pasta_da_casa(lancador, config, dados)) is not None]
    if len(achadas) < 2:
        return tuple(pasta for _, pasta in achadas)
    instalados = _instalacoes(lancador, onde)
    escolhidas = tuple(pasta for i, pasta in achadas if instalados[i])
    return escolhidas or (achadas[0][1],)


def _instalacoes(lancador: str, onde: _Onde) -> tuple[bool, bool]:
    app_id, _sub = _ONDE[lancador]
    try:
        from hefesto_dualsense4unix.integrations import sandbox_dos_lancadores as caixa

        no_flatpak = bool(caixa.app_ids_instalados((app_id,), onde.lar, onde.raiz_sistema))
    except Exception:
        no_flatpak = False
    try:
        nativo = _instalado_no_nativo(lancador, onde)
    except Exception:
        nativo = False
    return no_flatpak, nativo


def _agulhas_do_nativo(lancador: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    cartao = next((c for c, nomes in _DO_CARTAO.items() if lancador in nomes), "")
    item = next((f.bloco for f in DE_FABRICA if f.bloco.chave == cartao and not f.interior_lido),
                None)
    if item is None:
        return (), ()
    if len(_DO_CARTAO[cartao]) == 1:
        return item.atalhos, item.comandos
    app_id, sub = _ONDE[lancador]

    def dele(nome: str) -> bool:
        return nome == app_id or nome.casefold().startswith(sub.casefold())

    return (tuple(a for a in item.atalhos if dele(a)),
            tuple(c for c in item.comandos if dele(c)))


def comandos_dos_lancadores_de_fabrica() -> frozenset[str]:
    return frozenset(c for f in DE_FABRICA for c in f.bloco.comandos)


CATEGORIAS_DE_LANCADOR = frozenset({"Game", "Emulator"})


def _primeiro_termo(linha: str) -> str:
    try:
        termos = shlex.split(linha)
    except ValueError:
        return ""
    return termos[0] if termos else ""


def executaveis_dos_atalhos_de_jogo(caminho: str) -> frozenset[Path]:
    from hefesto_dualsense4unix.integrations import jogos_locais

    marca = jogos_locais.CAMPO_DO_ATALHO_DO_HEFESTO.lower()
    reais: set[Path] = set()
    for pasta in jogos_locais.pastas_de_atalhos():
        for arquivo in pasta.glob("*.desktop"):
            entrada = _entrada_do_atalho(arquivo)
            if not CATEGORIAS_DE_LANCADOR & set(entrada.get("categories", "").split(";")):
                continue
            if entrada.get(marca, "").strip():
                continue
            comando = _primeiro_termo(entrada.get("exec", ""))
            achado = shutil.which(comando, path=caminho) if comando else None
            if achado is not None:
                reais.add(Path(os.path.realpath(achado)))
    return frozenset(reais)


def _e_dos_exports_do_flatpak(pasta: Path) -> bool:
    partes = pasta.parts
    return any(partes[i:i + 2] == ("flatpak", "exports") for i in range(len(partes) - 1))


def _instalado_no_nativo(lancador: str, onde: _Onde) -> bool:
    import shutil

    atalhos, comandos = _agulhas_do_nativo(lancador)
    try:
        from hefesto_dualsense4unix.integrations import jogos_locais as jl

        do_motor = list(jl.pastas_de_atalhos())
    except Exception:
        do_motor = []
    pastas = list(dict.fromkeys([onde.dados / "applications", *do_motor]))
    for pasta in pastas:
        if _e_dos_exports_do_flatpak(pasta):
            continue
        for stem in atalhos:
            with contextlib.suppress(OSError):
                if (pasta / f"{stem}.desktop").is_file():
                    return True
    return any(shutil.which(comando) for comando in comandos)


def pastas_lidas(lancador: str, lar: Path | None = None, *,
                 xdg_config: Path | None = None, xdg_data: Path | None = None,
                 raiz_sistema: Path | None = None) -> tuple[Path, ...]:
    return _pastas_lidas(lancador, _onde(lar, xdg_config, xdg_data, raiz_sistema))


def pastas_que_existem(lancador: str, lar: Path | None = None, *,
                       xdg_config: Path | None = None,
                       xdg_data: Path | None = None) -> tuple[Path, ...]:
    return tuple(pasta for config, dados in _casas(lancador, _onde(lar, xdg_config, xdg_data))
                 if (pasta := _pasta_da_casa(lancador, config, dados)) is not None)


def _json(caminho: Path) -> object | None:
    try:
        return cast("object", json.loads(caminho.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


_REGISTROS_DO_HEROIC: dict[str, tuple[str, ...]] = {
    "legendary": ("legendaryConfig/legendary/installed.json",
                  "legendaryConfig/legendary/third-party-installed.json"),
    "gog": ("gog_store/installed.json",),
    "nile": ("nile_config/nile/installed.json",),
}


def _itens_do_registro(arq: str, rel: str, dado: object) -> dict[str, dict[str, object]] | None:
    fora: dict[str, dict[str, object]] = {}
    if rel.endswith("third-party-installed.json"):
        if not isinstance(dado, list):
            return None
        for par in dado:
            if isinstance(par, list) and par and isinstance(par[0], str) and par[0]:
                fora[par[0]] = {"app_name": par[0]}
        return fora
    if arq == "legendary":
        if not isinstance(dado, dict):
            return None
        return {str(k): (v if isinstance(v, dict) else {}) for k, v in dado.items()}
    if arq == "gog":
        lista = dado.get("installed", []) if isinstance(dado, dict) else None
        campo = "appName"
    else:
        lista, campo = dado, "id"
    if not isinstance(lista, list):
        return None
    for item in lista:
        chave = item.get(campo) if isinstance(item, dict) else None
        if isinstance(chave, str) and chave:
            fora[chave] = item
    return fora


def _registro_do_heroic(pasta: Path, arq: str
                        ) -> tuple[dict[str, dict[str, object]], bool, list[str]]:
    instalados: dict[str, dict[str, object]] = {}
    erros: list[str] = []
    principal, *outros = _REGISTROS_DO_HEROIC[arq]
    existe = os.path.lexists(pasta / principal)
    for rel in (principal, *outros):
        alvo = pasta / rel
        if not os.path.lexists(alvo):
            continue
        itens = _itens_do_registro(arq, rel, _json(alvo))
        if itens is None:
            erros.append(f"{rel} não se lê na forma que o Heroic grava")
            continue
        for chave, dado in itens.items():
            instalados.setdefault(chave, dado)
    return instalados, existe, erros


def _heroic(pasta: Path) -> BibliotecaDoLancador:
    cache = pasta / "store_cache"
    jogos: list[JogoDoLancador] = []
    erros: list[str] = []
    umu = umu_por_chave_do_heroic(cache)
    lojas = (("legendary", "Epic", "library", "app_name", "title"),
             ("gog", "GOG", "games", "app_name", "title"),
             ("nile", "Amazon", "library", "id", "product_title"))
    for arq, loja, campo, ch_id, ch_nome in lojas:
        dado = _json(cache / f"{arq}_library.json")
        if dado is None:
            continue
        if isinstance(dado, dict) and campo not in dado:
            continue
        itens = dado.get(campo) if isinstance(dado, dict) else None
        if not isinstance(itens, list):
            erros.append(f"{arq}_library.json não traz `{campo}` como lista")
            continue
        itens = [it for it in itens if isinstance(it, dict)]
        registro, existe, erros_da_loja = _registro_do_heroic(pasta, arq)
        if not existe and any(
                it.get("is_installed") and not _e_dlc_na_biblioteca(it)
                and _chave_do_heroic(it, ch_id) not in registro
                for it in itens):
            erros_da_loja.append(f"{_REGISTROS_DO_HEROIC[arq][0]} não existe, e a "
                                 f"biblioteca diz que há jogo instalado")
        erros.extend(erros_da_loja)
        for it in itens:
            chave = _chave_do_heroic(it, ch_id)
            if not chave:
                continue
            instalacao = it.get("install")
            instalacao = instalacao if isinstance(instalacao, dict) else {}
            do_registro = registro.get(chave)
            dele = do_registro if isinstance(do_registro, dict) else {}
            caminho = (instalacao.get("install_path") or dele.get("install_path")
                       or dele.get("path"))
            jogo = JogoDoLancador(
                chave=chave,
                nome=str(it.get(ch_nome) or it.get("title") or chave),
                loja=loja,
                instalado=do_registro is not None or (
                    bool(erros_da_loja) and bool(it.get("is_installed"))),
                caminho=Path(str(caminho)) if caminho else None,
                executavel=str(instalacao.get("executable") or dele.get("executable") or ""),
                umu_id=umu.get(chave, ""),
                dlc=bool(instalacao.get("is_dlc") or dele.get("is_dlc")))
            if jogo.e_acessorio:
                continue
            jogos.append(jogo)
    return BibliotecaDoLancador("Heroic", LIDO, pasta, jogos, erros)


def _chave_do_heroic(item: dict[str, object], ch_id: str) -> str:
    return str(item.get(ch_id) or item.get("app_name") or item.get("id") or "")


def _e_dlc_na_biblioteca(item: dict[str, object]) -> bool:
    instalacao = item.get("install")
    return isinstance(instalacao, dict) and bool(instalacao.get("is_dlc"))


_SERVICO_DA_STEAM = "steam"


@dataclass(frozen=True)
class ProtonEmUso:
    versoes: frozenset[str] = frozenset()
    duvida: tuple[str, ...] = ()


def _json_do_heroic(alvo: Path, duvida: list[str]) -> object:
    try:
        return cast("object", json.loads(alvo.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        duvida.append(str(alvo))
        return None


def _versoes_da_ferramenta(ferramenta: object) -> list[str]:
    if not isinstance(ferramenta, dict):
        return []
    achadas: list[str] = []
    nome = ferramenta.get("name")
    if isinstance(nome, str) and nome.strip():
        achadas.append(nome.strip())
    binario = ferramenta.get("bin")
    if isinstance(binario, str) and binario.strip():
        pasta = Path(binario.strip()).parent.name
        if pasta:
            achadas.append(pasta)
    return achadas


def _proton_do_heroic(pasta: Path) -> tuple[list[str], list[str]]:
    versoes: list[str] = []
    duvida: list[str] = []
    conf = pasta / "config.json"
    if conf.is_file():
        bruto = _json_do_heroic(conf, duvida)
        if bruto is not None and not isinstance(bruto, dict):
            duvida.append(str(conf))
        padroes = bruto.get("defaultSettings") if isinstance(bruto, dict) else None
        versoes += _versoes_da_ferramenta(
            padroes.get("wineVersion") if isinstance(padroes, dict) else None)
    jogos = pasta / "GamesConfig"
    if not os.path.lexists(jogos):
        return versoes, duvida
    try:
        arquivos = sorted(jogos.glob("*.json"))
    except OSError:
        return versoes, [*duvida, str(jogos)]
    for arquivo in arquivos:
        dado = _json_do_heroic(arquivo, duvida)
        if not isinstance(dado, dict):
            if dado is not None:
                duvida.append(str(arquivo))
            continue
        versoes += _versoes_da_ferramenta(dado.get("wineVersion"))
        for valor in dado.values():
            if isinstance(valor, dict):
                versoes += _versoes_da_ferramenta(valor.get("wineVersion"))
    return versoes, duvida


def _o_programa_do_processo(argv: list[str]) -> str:
    nomes = [Path(a).name.casefold() for a in argv if a]
    if not nomes or not nomes[0].startswith("python"):
        return nomes[0] if nomes else ""
    return next((Path(a).name.casefold() for a in argv[1:] if a and not a.startswith("-")), "")


def programa_aberto(comandos: Sequence[str], proc: Path | None = None) -> bool:
    nomes = {Path(c).name.casefold() for c in comandos if c}
    proc = _pasta_dos_processos(proc)
    for pid in os.listdir(proc) if nomes else ():
        if not pid.isdigit():
            continue
        with contextlib.suppress(OSError):
            argv = (proc / pid / "cmdline").read_bytes().decode("utf-8", "replace").split("\0")
            if _o_programa_do_processo(argv) in nomes and e_deste_lar(int(pid), proc):
                return True
    return False


def heroic_aberto(proc: Path | None = None) -> bool:
    return programa_aberto(("heroic", "heroic-games-launcher"), proc)


@dataclass(frozen=True)
class ForaDoPino:
    lancador: str
    jogo: str
    porque: str


PORQUE_PELO_WINE = "roda pelo Wine, e não pelo Proton"
PORQUE_ABERTO = "o {nome} está aberto: o Proton fixado entra quando ele fechar"
PORQUE_HEROIC_ABERTO = PORQUE_ABERTO.format(nome="Heroic")
PORQUE_SEM_O_PINO = "o Proton fixado ainda não chegou onde este lançador o enxerga"
PORQUE_AINDA_NAO = "ainda em outra versão: o Proton fixado entra na próxima volta"
PORQUE_ILEGIVEL = "a configuração do jogo não se lê"
PORQUE_SEM_FIXADOR = "a extensão não diz como fixar o Proton dos jogos"
PORQUE_SEM_A_EXTENSAO = "sem a extensão ligada, o Hefesto não fixa o Proton dos jogos dele"


@dataclass(frozen=True)
class FixadoNoLancador:
    reescritas: int = 0
    fora: tuple[ForaDoPino, ...] = ()
    proton_em: frozenset[str] = frozenset()


def e_da_caixa_do_flatpak(pasta: Path) -> bool:
    partes = pasta.parts
    return any(partes[i:i + 2] == (".var", "app") for i in range(len(partes) - 1))


def nativos_do_heroic(pasta: Path) -> frozenset[str]:
    nativos: set[str] = set()
    for arq in _REGISTROS_DO_HEROIC:
        registro, _existe, _erros = _registro_do_heroic(pasta, arq)
        nativos.update(chave for chave, dado in registro.items()
                       if str(dado.get("platform", "")).casefold() == "linux")
    return frozenset(nativos)


def _no_pino(ferramenta: object, binario: Path) -> bool:
    return (isinstance(ferramenta, dict)
            and str(ferramenta.get("type", "")).casefold() == "proton"
            and isinstance(ferramenta.get("bin"), str)
            and Path(str(ferramenta["bin"]).strip()) == binario)


def _apontar_para(ferramenta: dict[str, object], pino_dir: Path) -> None:
    binario, nome = ferramenta.get("bin"), ferramenta.get("name")
    antigo = (Path(binario.strip()).parent.name
              if isinstance(binario, str) and binario.strip() else "")
    nome = nome.strip() if isinstance(nome, str) else ""
    ferramenta["bin"] = str(pino_dir / "proton")
    ferramenta["name"] = (nome.replace(antigo, pino_dir.name) if antigo and antigo in nome
                          else pino_dir.name)
    ferramenta["type"] = "proton"


def _escrever_o_json(arquivo: Path, dado: object) -> None:
    escrever_de_terceiro(
        arquivo, json.dumps(dado, indent=2, ensure_ascii=False) + "\n", familia="hefesto-proton")


def _fixar_o_padrao(arquivo: Path, pino_dir: Path, escrever: bool) -> int:
    dado = json.loads(arquivo.read_text(encoding="utf-8"))
    if not isinstance(dado, dict):
        raise ValueError("config.json sem objeto")
    padroes = dado.setdefault("defaultSettings", {})
    if not isinstance(padroes, dict):
        raise ValueError("defaultSettings sem objeto")
    if _no_pino(padroes.get("wineVersion"), pino_dir / "proton"):
        return 0
    if escrever:
        ferramenta = padroes.get("wineVersion")
        if not isinstance(ferramenta, dict):
            ferramenta = padroes["wineVersion"] = {}
        _apontar_para(ferramenta, pino_dir)
        _escrever_o_json(arquivo, dado)
    return 1


def _fixar_um_jogo(arquivo: Path, pino_dir: Path, nativos: frozenset[str], escrever: bool,
                   ) -> tuple[int, list[tuple[str, str]]]:
    dado = json.loads(arquivo.read_text(encoding="utf-8"))
    if not isinstance(dado, dict):
        raise ValueError("configuração do jogo sem objeto")
    trocadas = 0
    fora: list[tuple[str, str]] = []
    for chave, valor in dado.items():
        if not isinstance(valor, dict) or chave in nativos:
            continue
        ferramenta = valor.get("wineVersion")
        if not isinstance(ferramenta, dict) or _no_pino(ferramenta, pino_dir / "proton"):
            continue
        if str(ferramenta.get("type", "")).casefold() != "proton":
            fora.append((chave, PORQUE_PELO_WINE))
            continue
        if not escrever:
            fora.append((chave, PORQUE_AINDA_NAO))
            continue
        _apontar_para(ferramenta, pino_dir)
        trocadas += 1
    if trocadas:
        _escrever_o_json(arquivo, dado)
    return trocadas, fora


def _titulos_do_heroic(pasta: Path) -> dict[str, str]:
    try:
        return {jogo.chave: jogo.nome for jogo in _heroic(pasta).jogos}
    except OSError:
        return {}


def casas_do_heroic(lar: Path | None = None) -> tuple[tuple[Path, ...], tuple[ForaDoPino, ...]]:
    try:
        return pastas_que_existem("Heroic", lar), ()
    except OSError:
        return (), (ForaDoPino("heroic", "", PORQUE_ILEGIVEL),)


def fixar_o_heroic(pasta: Path, pino_dir: Path | None, *, escrever: bool = True,
                   aberto: Callable[[], bool] | None = None) -> FixadoNoLancador:
    if pino_dir is None:
        return FixadoNoLancador(0, (ForaDoPino("heroic", "", PORQUE_SEM_O_PINO),))
    fora: list[ForaDoPino] = []
    if escrever and (aberto or heroic_aberto)():
        escrever = False
        fora.append(ForaDoPino("heroic", "", PORQUE_HEROIC_ABERTO))
    total = 0
    padrao = pasta / "config.json"
    if padrao.is_file():
        try:
            total += _fixar_o_padrao(padrao, pino_dir, escrever)
        except (OSError, ValueError):
            fora.append(ForaDoPino("heroic", "", PORQUE_ILEGIVEL))
    nativos = nativos_do_heroic(pasta)
    titulos = _titulos_do_heroic(pasta)
    arquivos: list[Path] = []
    with contextlib.suppress(OSError):
        arquivos = sorted((pasta / "GamesConfig").glob("*.json"))
    for arquivo in arquivos:
        try:
            trocadas, dele = _fixar_um_jogo(arquivo, pino_dir, nativos, escrever)
        except (OSError, ValueError):
            fora.append(ForaDoPino("heroic", titulos.get(arquivo.stem, arquivo.stem),
                                   PORQUE_ILEGIVEL))
            continue
        total += trocadas
        fora.extend(ForaDoPino("heroic", titulos.get(jogo, jogo), porque)
                    for jogo, porque in dele)
    return FixadoNoLancador(total if escrever else 0, tuple(fora))


def fora_do_pino_nos_jogos(chave: str, jogos: Sequence[JogoDoLancador], pino: str, *,
                           porque: str) -> tuple[ForaDoPino, ...]:
    alvo = pino.casefold()
    return tuple(ForaDoPino(chave, j.nome, porque) for j in jogos
                 if j.proton and alvo not in j.proton.casefold())


def proton_em_uso(lar: Path | None = None, *, xdg_config: Path | None = None,
                  xdg_data: Path | None = None) -> ProtonEmUso:
    versoes: set[str] = set()
    duvida: list[str] = []
    for lancador, leitor in (("Heroic", _proton_do_heroic),):
        try:
            pastas = pastas_que_existem(lancador, lar, xdg_config=xdg_config, xdg_data=xdg_data)
        except Exception:
            duvida.append(lancador)
            continue
        for pasta in pastas:
            try:
                achadas, duvidas = leitor(pasta)
            except Exception:
                achadas, duvidas = [], [str(pasta)]
            versoes.update(achadas)
            duvida.extend(duvidas)
    try:
        extensoes = lancadores_das_extensoes()
    except Exception:
        extensoes = ()
        duvida.append("extensões")
    lidas: set[str] = set()
    for ext in extensoes:
        if ext.bloco.leitor is None:
            continue
        lidas.add(ext.bloco.chave)
        biblioteca = ler_por_processo(ext.bloco.leitor)
        if biblioteca.estado != LIDO:
            duvida.append(ext.bloco.chave)
        versoes.update(j.proton for j in biblioteca.jogos if j.proton)
    for antigo in lancadores_que_viraram_extensao(lar, xdg_config=xdg_config,
                                                  xdg_data=xdg_data):
        if antigo.chave not in lidas and antigo.proton:
            duvida.append(antigo.chave)
    return ProtonEmUso(frozenset(versoes), tuple(duvida))


def _ler(lancador: str, pasta: Path, onde: _Onde) -> BibliotecaDoLancador:
    del onde
    try:
        return _LEITORES[lancador](pasta)
    except OSError as erro:
        return BibliotecaDoLancador(lancador, ILEGIVEL, pasta, [], [str(erro)])


def bibliotecas_por_casa(lancador: str, lar: Path | None = None, *,
                         xdg_config: Path | None = None, xdg_data: Path | None = None,
                         raiz_sistema: Path | None = None) -> list[BibliotecaDoLancador]:
    if lancador not in _LEITORES:
        return []
    onde = _onde(lar, xdg_config, xdg_data, raiz_sistema)
    return [_ler(lancador, pasta, onde) for pasta in _pastas_lidas(lancador, onde)]


def _uma_vez_por_jogo(jogos: list[JogoDoLancador]) -> list[JogoDoLancador]:
    fora: dict[tuple[str, str], JogoDoLancador] = {}
    for jogo in jogos:
        ja = fora.get((jogo.loja, jogo.chave))
        if ja is None or (jogo.instalado and not ja.instalado):
            fora[(jogo.loja, jogo.chave)] = jogo
    return list(fora.values())


def biblioteca_de(lancador: str, lar: Path | None = None, *,
                  xdg_config: Path | None = None, xdg_data: Path | None = None,
                  raiz_sistema: Path | None = None) -> BibliotecaDoLancador:
    if lancador not in _LEITORES:
        return BibliotecaDoLancador(lancador, SEM_BIBLIOTECA, None, [], [])
    partes = bibliotecas_por_casa(lancador, lar, xdg_config=xdg_config,
                                  xdg_data=xdg_data, raiz_sistema=raiz_sistema)
    if not partes:
        return BibliotecaDoLancador(lancador, NUNCA_ABERTO, None, [], [])
    if len(partes) == 1:
        return partes[0]
    lidas = [b for b in partes if b.estado == LIDO]
    jogos = [j for b in lidas for j in b.jogos]
    if lancador == "Heroic":
        jogos = _uma_vez_por_jogo(jogos)
    return BibliotecaDoLancador(
        lancador, LIDO if lidas else partes[0].estado,
        (lidas or partes)[0].onde, jogos, [e for b in partes for e in b.erros])


def biblioteca_do_cartao(chave: str, lar: Path | None = None, *,
                         leitor: LeitorPorProcesso | None = None,
                         ) -> BibliotecaDoLancador:
    nomes = _DO_CARTAO.get(chave)
    if nomes is None:
        if leitor is not None:
            return ler_por_processo(leitor)
        return BibliotecaDoLancador(chave, SEM_BIBLIOTECA, None, [], [])
    if not nomes:
        return BibliotecaDoLancador(chave, SEM_BIBLIOTECA, None, [], [])
    partes = [biblioteca_de(n, lar) for n in nomes]
    lidas = [b for b in partes if b.estado == LIDO]
    if not lidas:
        return partes[0]
    return BibliotecaDoLancador(
        lancador=" · ".join(nomes),
        estado=LIDO,
        onde=lidas[0].onde,
        jogos=[j for b in lidas for j in b.jogos],
        erros=[e for b in partes for e in b.erros])


CAMPOS_DO_LANCADOR = frozenset(
    {"rotulo", "atalhos", "comandos", "janelas", "titulo_do_jogo", "leitor", "fixador", "processos",
     "configuracao", "configurador", "aplicador", "atalhos_dos_jogos", "janelas_do_programa",
     "assinatura"})

ARGUMENTOS_DA_CONFIGURACAO = 8
TAMANHO_DE_UM_ARGUMENTO = 200

PRAZO_DO_LEITOR_S = 5.0
PRAZO_MAXIMO_DO_LEITOR_S = 10.0

SAIDA_MAXIMA_DO_LEITOR = 1 << 20
JOGOS_MAXIMOS_DO_LEITOR = 5000
ERRO_MAXIMO_DO_LEITOR = 4096
FRASE_DO_CORTE_DE_BYTES = "o leitor devolveu mais do que cabe"
PASTAS_MAXIMAS_DO_LEITOR = 64
_TAMANHO_MAXIMO_DA_PASTA = 4096
_PASTAS_DA_ULTIMA_LEITURA: dict[str, tuple[str, ...]] = {}

_MAXIMO_DE_AGULHAS = 16
FONTES_MAXIMAS_DO_LEITOR = 32
FONTES_MAXIMAS_DO_FIXADOR = 16
_CHAVE_DO_JOGO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_CHAVE_DA_PORTA = re.compile(r"^(?=.*\S)[^\x00-\x1f\x7f]{1,120}$")


@dataclass(frozen=True)
class LeitorPorProcesso:
    modificacao: str
    rotulo: str
    comando: tuple[str, ...]
    pasta: Path
    prazo_s: float = PRAZO_DO_LEITOR_S
    molde_do_titulo: str = ""
    fontes: tuple[str, ...] = ()
    sem_caixa: bool = False


@dataclass(frozen=True)
class FixadorPorProcesso:
    modificacao: str
    rotulo: str
    comando: tuple[str, ...]
    pasta: Path
    fontes: tuple[str, ...]
    prazo_s: float = PRAZO_DO_LEITOR_S
    sem_caixa: bool = False


@dataclass(frozen=True)
class ConfiguradorPorProcesso:
    modificacao: str
    rotulo: str
    comando: tuple[str, ...]
    pasta: Path
    fontes: tuple[str, ...]
    prazo_s: float = PRAZO_DO_LEITOR_S
    sem_caixa: bool = False


@dataclass(frozen=True)
class AplicadorPorProcesso:
    modificacao: str
    rotulo: str
    comando: tuple[str, ...]
    pasta: Path
    fontes: tuple[str, ...]
    leituras: tuple[str, ...] = ()
    prazo_s: float = PRAZO_DO_LEITOR_S
    sem_caixa: bool = False


ProcessoDaExtensao = (
    LeitorPorProcesso | FixadorPorProcesso | ConfiguradorPorProcesso | AplicadorPorProcesso)

ACOES_DO_CONFIGURADOR = ("estado", "ligar", "desfazer")
ACOES_DO_APLICADOR = ("estado", "aplicar", "devolver")
MOTIVO_MAXIMO_DO_CONFIGURADOR = 80
O_APLICADOR_NAO_RESPONDEU = "a extensão não respondeu"


class Configurado(NamedTuple):
    aplicado: bool | None
    motivo: str = ""


class AjusteDoJogo(NamedTuple):
    arquivo: str
    aplicado: bool | None = None
    motivo: str = ""
    registro: dict[str, object] | None = None


@dataclass(frozen=True)
class LancadorDaModificacao:
    chave: str
    rotulo: str
    atalhos: tuple[str, ...] = ()
    comandos: tuple[str, ...] = ()
    janelas: tuple[str, ...] = ()
    titulo_do_jogo: str = ""
    leitor: LeitorPorProcesso | None = None
    fixador: FixadorPorProcesso | None = None
    atalhos_dos_jogos: bool = False
    configurador: ConfiguradorPorProcesso | None = None
    aplicador: AplicadorPorProcesso | None = None


def _agulhas(bloco: dict[str, object], campo: str) -> tuple[str, ...]:
    bruto = bloco.get(campo, [])
    if not isinstance(bruto, list) or not all(isinstance(x, str) for x in bruto):
        raise ValueError(f"«{campo}» precisa ser uma lista de textos")
    limpas = tuple(dict.fromkeys(x.strip() for x in bruto if x.strip()))
    if len(limpas) > _MAXIMO_DE_AGULHAS:
        raise ValueError(f"«{campo}» passa de {_MAXIMO_DE_AGULHAS} itens")
    return limpas


FONTES_QUE_EXECUTAM: tuple[str, ...] = (
    ".bashrc", ".bash_profile", ".bash_login", ".bash_logout", ".profile", ".zshrc", ".zprofile",
    ".zshenv", ".zlogin", ".zlogout", ".cshrc", ".tcshrc", ".kshrc", ".mkshrc", ".xprofile",
    ".xsessionrc", ".xinitrc", ".xsession", ".pam_environment", ".config/autostart",
    ".config/systemd", ".config/environment.d", ".config/fish", ".config/zsh", ".config/bash",
    ".config/hefesto-dualsense4unix", ".local/share/hefesto-dualsense4unix",
    ".local/share/applications", ".local/share/systemd", ".local/share/flatpak",
    ".local/share/keyrings", ".local/bin", ".local/lib", ".ssh", ".gnupg",
)
PECAS_QUE_EXECUTAM = frozenset({
    "site-packages", "dist-packages", ".ssh", ".gnupg", ".pki", ".mozilla", ".thunderbird",
    "keyrings", "kwalletd"})
MARCAS_DE_NAVEGADOR_OU_EDITOR = (
    "cookies.sqlite", "key4.db", "key3.db", "logins.json", "Login Data", "browsedata.db",
    "globalStorage/state.vscdb")
FONTES_QUE_SO_SE_LEEM: tuple[str, ...] = (".config/Code - OSS", *(
    f"{casa}/{nome}" for casa, nomes in (
    (".config", """
        plasma-workspace plasmashellrc plasma-org.kde.plasma.desktop-appletsrc kwinrc
        kwinrulesrc kdeglobals kglobalshortcutsrc khotkeysrc ksmserverrc kded5rc kded6rc
        krunnerrc konsolerc kwalletd kwalletrc cosmic sway swaylock swayidle swaync hypr i3
        i3status i3blocks polybar waybar eww ags quickshell rofi wofi fuzzel tofi dunst mako
        picom openbox fluxbox labwc wayfire wayfire.ini river niri bspwm sxhkd qtile awesome
        xmonad herbstluftwm leftwm dwm spectrwm mango weston.ini gnome-session gnome-shell dconf
        cinnamon cinnamon-session mate xfce4 lxsession lxqt lxpanel budgie-desktop enlightenment
        moksha regolith regolith2 regolith3 autostart-scripts upstart uwsm xdg-desktop-portal
        xdg-desktop-portal-wlr user-dirs.dirs mimeapps.list menus gtk-2.0 gtk-3.0 gtk-4.0 qt5ct
        qt6ct Kvantum nautilus nemo caja Thunar ranger lf yazi nnn vifm mc kitty alacritty
        wezterm ghostty foot terminator tilix tmux zellij byobu starship.toml git gh glab hub jj
        lazygit nushell elvish xonsh powershell ion oh-my-zsh oh-my-posh direnv mise asdf nvim
        vim emacs doom helix kak micro nano zed Code VSCodium Cursor sublime-text JetBrains npm
        yarn pnpm pip pypoetry uv cargo containers docker podman distrobox nix nixpkgs
        home-manager pipewire wireplumber pulse ibus fcitx fcitx5 input-remapper-2 kanata keyd
        xremap espanso autokey ulauncher albert conky gamemode.ini gamescope mpv vlc obs-studio
        spicetify BetterDiscord Vencord Electron electron-flags.conf chromium google-chrome
        BraveSoftware microsoft-edge vivaldi opera mozilla 1Password Bitwarden KeePassXC
        keepassxc gnupg ssh rclone topgrade.toml topgrade.d hefesto
    """),
    (".local/share", """
        Steam dbus-1 plasma plasmashell kwin kservices5 kservices6 kio kxmlgui5 kxmlgui6 konsole
        kwalletd knewstuff3 gnome-shell cinnamon cinnamon-session cosmic nautilus
        nautilus-python nemo nemo-python caja caja-python Thunar fish bash bash-completion zsh
        oh-my-zsh nushell elvish xonsh nvim vim emacs helix kak zed JetBrains Code VSCodium pipx
        uv pnpm npm yarn cargo rustup mise asdf virtualenvs venvs python nix containers docker
        podman distrobox umu mime desktop-directories icons themes gtksourceview-3.0
        gtksourceview-4 gtksourceview-5 ibus fcitx fcitx5 ulauncher albert rofi autokey espanso
        pipewire wireplumber xorg wayland-sessions xsessions gvfs-metadata Trash
    """),
    (".var/app", "com.valvesoftware.Steam"),
) for nome in nomes.split()))
PECAS_QUE_SO_SE_LEEM = frozenset({
    "compatibilitytools.d", "steamapps", "autostart", "applications", "systemd"})
PASTAS_DE_DADOS = frozenset({
    "profile", "profiles", "perfis", "save", "saves", "savedata", "savegames", "savestates",
    "states", "screenshots", "settings", "presets"})
CASAS_DE_LANCADOR: tuple[tuple[str, ...], ...] = ((".config",), (".local", "share"),
                                                 (".var", "app"))


def _na_casa_de_um_lancador(partes: tuple[str, ...]) -> bool:
    if not partes[0].startswith("."):
        return len(partes) > 1 and "*" not in partes[0]
    return any(partes[:len(casa)] == casa and len(partes) > len(casa)
               and "*" not in partes[len(casa)] and not partes[len(casa)].startswith(".")
               for casa in CASAS_DE_LANCADOR)


XDG_DAS_FONTES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("$XDG_CONFIG_HOME/", "XDG_CONFIG_HOME", (".config",)),
    ("$XDG_DATA_HOME/", "XDG_DATA_HOME", (".local", "share")),
)


def _fonte_do_xdg(fonte: str) -> tuple[str, tuple[str, ...], str] | None:
    for prefixo, variavel, padrao in XDG_DAS_FONTES:
        if fonte.startswith(prefixo):
            return variavel, padrao, fonte[len(prefixo):]
    return None


def _dentro_do_que_executa(partes: tuple[str, ...]) -> bool:
    if PECAS_QUE_EXECUTAM.intersection(partes):
        return True
    return any(partes[:len(proibida)] == proibida
               for proibida in (Path(c).parts for c in FONTES_QUE_EXECUTAM))


def _pasta_do_xdg(variavel: str, padrao: tuple[str, ...], lar: Path,
                  dada: Path | None = None) -> tuple[str, ...] | None:
    bruto = dada if dada is not None else _do_ambiente(variavel)
    if bruto is None:
        return padrao
    partes = _relativo_a_casa(bruto, lar)
    if partes is None or _dentro_do_que_executa(partes):
        return None
    return partes


def _no_padrao(partes: tuple[str, ...], lar: Path) -> tuple[str, ...]:
    for _, variavel, padrao in XDG_DAS_FONTES:
        base = _pasta_do_xdg(variavel, padrao, lar)
        if base is not None and base != padrao and partes[:len(base)] == base:
            return (*padrao, *partes[len(base):])
    return partes


def _fonte_na_home(fonte: str, lar: Path, *, config: Path | None = None,
                   dados: Path | None = None) -> str | None:
    do_xdg = _fonte_do_xdg(fonte)
    if do_xdg is None:
        return fonte
    variavel, padrao, resto = do_xdg
    base = _pasta_do_xdg(variavel, padrao, lar, config if variavel == "XDG_CONFIG_HOME" else dados)
    return None if base is None else str(Path(*base, *Path(resto).parts))


def fonte_que_executa(fonte: str) -> bool:
    do_xdg = _fonte_do_xdg(fonte)
    partes = (*do_xdg[1], *Path(do_xdg[2]).parts) if do_xdg else Path(fonte).parts
    if not partes or _alcanca_o_que_executa(partes):
        return True
    return not _na_casa_de_um_lancador(partes)


def _alcanca(partes: tuple[str, ...], pecas: frozenset[str], caminhos: Sequence[str], *,
             por_cima: bool = True) -> bool:
    if pecas.intersection(partes):
        return True
    return any(all(fnmatch.fnmatchcase(proibida, parte) for proibida, parte
                   in zip(proibidas, partes, strict=False))
               for proibidas in (Path(caminho).parts for caminho in caminhos)
               if por_cima or len(partes) >= len(proibidas))


RAIZES_DO_FLATPAK: dict[str, tuple[str, ...]] = {"config": (".config",),
                                                 "data": (".local", "share")}


def _dentro_do_pacote(partes: tuple[str, ...]) -> tuple[str, ...] | None:
    if partes[:1] == ("snap",):
        return partes[3:]
    if partes[:2] != (".var", "app"):
        return None
    raiz, resto = partes[3:4], partes[4:]
    if not raiz or "*" in raiz[0]:
        return ()
    return (*RAIZES_DO_FLATPAK.get(raiz[0], raiz), *resto)


def _alcanca_o_que_executa(partes: tuple[str, ...]) -> bool:
    dentro = _dentro_do_pacote(partes)
    return _alcanca(partes, PECAS_QUE_EXECUTAM, FONTES_QUE_EXECUTAM) or (
        dentro is not None
        and _alcanca(dentro, PECAS_QUE_EXECUTAM, FONTES_QUE_EXECUTAM, por_cima=False))


def _alcanca_o_que_so_se_le(partes: tuple[str, ...]) -> bool:
    dentro = _dentro_do_pacote(partes)
    return _alcanca(partes, PECAS_QUE_SO_SE_LEEM, FONTES_QUE_SO_SE_LEEM) or (
        dentro is not None
        and _alcanca(dentro, PECAS_QUE_SO_SE_LEEM, (*FONTES_QUE_EXECUTAM, *FONTES_QUE_SO_SE_LEEM)))


def _de_dados(partes: tuple[str, ...]) -> bool:
    fundo = max((len(c) for c in CASAS_DE_LANCADOR if partes[:len(c)] == c), default=0) + 1
    return len(partes) > fundo and partes[-1].casefold() in PASTAS_DE_DADOS


def _fontes_do_leitor(bruto: object, campo: str = "leitor") -> tuple[str, ...]:
    if not isinstance(bruto, list) or not all(isinstance(x, str) for x in bruto):
        raise ValueError(f"«{campo}.fontes» precisa ser uma lista de textos")
    limpas = tuple(dict.fromkeys(x.strip() for x in bruto if x.strip()))
    maximo = FONTES_MAXIMAS_DO_LEITOR if campo == "leitor" else FONTES_MAXIMAS_DO_FIXADOR
    if len(limpas) > maximo:
        raise ValueError(f"«{campo}.fontes» passa de {maximo} itens")
    for fonte in limpas:
        partes = Path(fonte).parts
        do_xdg = _fonte_do_xdg(fonte)
        if fonte.startswith("$") and (do_xdg is None or not do_xdg[2]):
            raise ValueError(
                f"«{campo}.fontes» tem {fonte!r}: só `$XDG_CONFIG_HOME/` e `$XDG_DATA_HOME/`, "
                "seguidos do caminho, valem como variável")
        if (fonte.startswith(("/", "~")) or ".." in partes or len(fonte) > 200
                or not fonte.isprintable()
                or any("*" in parte for parte in partes[:-1])):
            raise ValueError(f"«{campo}.fontes» tem {fonte!r}, que não é um caminho da HOME")
        if fonte_que_executa(fonte):
            raise ValueError(
                f"«{campo}.fontes» tem {fonte!r}, fora da pasta de um lançador ou no que roda "
                "na sessão")
        partes = (*do_xdg[1], *Path(do_xdg[2]).parts) if do_xdg else partes
        if campo != "leitor" and _alcanca_o_que_so_se_le(partes):
            raise ValueError(
                f"«{campo}.fontes» tem {fonte!r}, que guarda o que a sessão ou a Steam executa: "
                "a extensão não escreve ali")
    return limpas


def fontes_do_processo(bruto: object) -> tuple[str, ...]:
    fontes = _fontes_do_leitor(bruto, "processo")
    for fonte in fontes:
        do_xdg = _fonte_do_xdg(fonte)
        if not _de_dados((*do_xdg[1], *Path(do_xdg[2]).parts) if do_xdg else Path(fonte).parts):
            raise ValueError(
                f"«processo.fontes» tem {fonte!r}: o processo só escreve numa pasta de dados de "
                f"um programa, de nome {', '.join(sorted(PASTAS_DE_DADOS))}")
    return fontes


def frase_do_fixador(lancador: object) -> str:
    fixador = lancador.get("fixador") if isinstance(lancador, dict) else None
    if not isinstance(fixador, dict):
        return ""
    try:
        fontes = _fontes_do_leitor(fixador.get("fontes", []), "fixador")
    except ValueError:
        return ""
    return f"Para fixar o Proton, a extensão escreve só: {', '.join(fontes)}." if fontes else ""


def _executar_e_prazo(bruto: object, campo: str) -> tuple[tuple[str, ...], float]:
    if not isinstance(bruto, dict) or set(bruto) - {"executar", "prazo_s", "fontes"}:
        raise ValueError(f"«{campo}» aceita só «executar», «prazo_s» e «fontes»")
    executar = bruto.get("executar")
    if (not isinstance(executar, list) or not executar
            or not all(isinstance(x, str) for x in executar) or not executar[0].strip()):
        raise ValueError(f"«{campo}.executar» precisa ser uma lista de textos")
    primeiro = executar[0]
    if primeiro.startswith("/") or ".." in Path(primeiro).parts:
        raise ValueError(f"«{campo}.executar» aponta para fora da pasta da modificação")
    prazo = bruto.get("prazo_s", PRAZO_DO_LEITOR_S)
    if (isinstance(prazo, bool) or not isinstance(prazo, (int, float))
            or not 0 < prazo <= PRAZO_MAXIMO_DO_LEITOR_S):
        raise ValueError(
            f"«{campo}.prazo_s» precisa estar entre 0 e {PRAZO_MAXIMO_DO_LEITOR_S:g} s")
    return tuple(executar), float(prazo)


def _leitor_do_bloco(mod_id: str, rotulo: str, bruto: object, pasta: Path,
                     molde: str) -> LeitorPorProcesso:
    executar, prazo = _executar_e_prazo(bruto, "leitor")
    return LeitorPorProcesso(mod_id, rotulo, executar, pasta, prazo, molde,
                             _fontes_do_leitor(cast("dict[str, object]", bruto).get("fontes", [])))


def _fixador_do_bloco(mod_id: str, rotulo: str, bruto: object, pasta: Path,
                      ) -> FixadorPorProcesso:
    executar, prazo = _executar_e_prazo(bruto, "fixador")
    fontes = _fontes_do_leitor(cast("dict[str, object]", bruto).get("fontes", []), "fixador")
    if not fontes:
        raise ValueError("«fixador.fontes» diz o que o fixador pode escrever, e está vazio")
    return FixadorPorProcesso(mod_id, rotulo, executar, pasta, fontes, prazo)


def _configurador_do_bloco(mod_id: str, rotulo: str, bruto: object, pasta: Path,
                           ) -> ConfiguradorPorProcesso:
    executar, prazo = _executar_e_prazo(bruto, "configurador")
    fontes = _fontes_do_leitor(cast("dict[str, object]", bruto).get("fontes", []),
                               "configurador")
    if not fontes:
        raise ValueError(
            "«configurador.fontes» diz o que o configurador pode escrever, e está vazio")
    return ConfiguradorPorProcesso(mod_id, rotulo, executar, pasta, fontes, prazo)


def _aplicador_do_bloco(mod_id: str, rotulo: str, bruto: object, pasta: Path,
                        leitor: LeitorPorProcesso | None) -> AplicadorPorProcesso:
    executar, prazo = _executar_e_prazo(bruto, "aplicador")
    fontes = _fontes_do_leitor(cast("dict[str, object]", bruto).get("fontes", []), "aplicador")
    if not fontes:
        raise ValueError("«aplicador.fontes» diz o que o aplicador pode escrever, e está vazio")
    return AplicadorPorProcesso(mod_id, rotulo, executar, pasta, fontes,
                                leitor.fontes if leitor else (), prazo)


def _conferir_a_configuracao(bloco: dict[str, object]) -> None:
    _conferir_o_programa(bloco)
    if "configuracao" not in bloco:
        return
    comando = bloco["configuracao"]
    if (not isinstance(comando, list) or not comando
            or len(comando) > ARGUMENTOS_DA_CONFIGURACAO
            or not all(isinstance(x, str) and x.strip() and len(x) <= TAMANHO_DE_UM_ARGUMENTO
                       and x.isprintable() for x in comando)):
        raise ValueError(
            f"«lancador.configuracao» precisa ser o comando, uma lista de 1 a "
            f"{ARGUMENTOS_DA_CONFIGURACAO} textos")
    primeiro = comando[0]
    if primeiro.startswith("/") or ".." in Path(primeiro).parts:
        raise ValueError("«lancador.configuracao» aponta para fora da pasta da modificação")
    if "/" in primeiro and not primeiro.startswith("./"):
        raise ValueError(
            "«lancador.configuracao» escreve o arquivo da modificação como ./caminho")


def resolver_a_configuracao(pasta: Path, comando: Sequence[str]) -> list[str] | None:
    primeiro = comando[0]
    if primeiro.startswith("./"):
        alvo = pasta / primeiro[2:]
        if not alvo.resolve().is_relative_to(pasta.resolve()) or not alvo.is_file():
            return None
        return [str(alvo), *comando[1:]]
    if "/" in primeiro:
        return None
    achado = shutil.which(primeiro, path=caminhos_absolutos_do_path())
    return [achado, *comando[1:]] if achado else None


def caminhos_absolutos_do_path() -> str:
    pastas = os.environ.get("PATH", "/usr/bin:/bin").split(os.pathsep)
    return os.pathsep.join(p for p in pastas if os.path.isabs(p)) or "/usr/bin:/bin"


def lancador_da_modificacao(mod_id: str, bloco: object, pasta: Path
                            ) -> LancadorDaModificacao:
    if not isinstance(bloco, dict):
        raise ValueError("«lancador» precisa ser um objeto")
    estranhos = sorted(set(bloco) - CAMPOS_DO_LANCADOR)
    if estranhos:
        raise ValueError(f"«lancador» tem o campo «{estranhos[0]}», que não existe")
    rotulo = bloco.get("rotulo")
    if not isinstance(rotulo, str) or not rotulo.strip() or len(rotulo.strip()) > 60:
        raise ValueError("«lancador.rotulo» precisa ter de 1 a 60 caracteres")
    rotulo = rotulo.strip()
    atalhos, comandos = _agulhas(bloco, "atalhos"), _agulhas(bloco, "comandos")
    if not atalhos and not comandos:
        raise ValueError("«lancador» não diz onde procurar: sem «atalhos» nem «comandos»")
    _conferir_a_configuracao(bloco)
    molde = bloco.get("titulo_do_jogo", "")
    if not isinstance(molde, str) or len(molde) > 200:
        raise ValueError("«lancador.titulo_do_jogo» precisa ser um texto curto")
    if molde:
        try:
            re.compile(molde)
        except re.error as erro:
            raise ValueError(f"«lancador.titulo_do_jogo» não é expressão válida: {erro}") from erro
    leitor = (None if "leitor" not in bloco
              else _leitor_do_bloco(mod_id, rotulo, bloco["leitor"], pasta, molde))
    fixador = (None if "fixador" not in bloco
               else _fixador_do_bloco(mod_id, rotulo, bloco["fixador"], pasta))
    configurador = (None if "configurador" not in bloco
                    else _configurador_do_bloco(mod_id, rotulo, bloco["configurador"], pasta))
    aplicador = (None if "aplicador" not in bloco
                 else _aplicador_do_bloco(mod_id, rotulo, bloco["aplicador"], pasta, leitor))
    no_menu = bloco.get("atalhos_dos_jogos", False)
    if not isinstance(no_menu, bool):
        raise ValueError("«lancador.atalhos_dos_jogos» precisa ser verdadeiro ou falso")
    if no_menu and (leitor is None or not comandos):
        raise ValueError(
            "«lancador.atalhos_dos_jogos» pede o «leitor» e os «comandos»: o atalho abre o jogo "
            "pelo comando que o leitor entrega")
    return LancadorDaModificacao(
        chave=mod_id, rotulo=rotulo, atalhos=atalhos, comandos=comandos,
        janelas=_agulhas(bloco, "janelas"), titulo_do_jogo=molde, leitor=leitor,
        fixador=fixador, atalhos_dos_jogos=no_menu, configurador=configurador,
        aplicador=aplicador)


ESCONDIDAS_NA_CAIXA_DO_LEITOR: tuple[str, ...] = ("/run",)


def _execucao_escondida() -> tuple[str, ...]:
    pastas = [*ESCONDIDAS_NA_CAIXA_DO_LEITOR, os.environ.get("XDG_RUNTIME_DIR", "")]
    return tuple(dict.fromkeys(p for p in pastas if p and os.path.isdir(p)
                               and not os.path.islink(p)))


DISCOS_REMOVIVEIS_NA_CAIXA: tuple[str, ...] = ("/run/media",)


def _discos_removiveis_na_caixa() -> list[str]:
    argv: list[str] = []
    for pasta in DISCOS_REMOVIVEIS_NA_CAIXA:
        if os.path.isdir(pasta) and not os.path.islink(pasta):
            argv += ["--ro-bind", pasta, pasta]
    return argv


def _lar_de_quem_roda() -> Path:
    return Path(os.environ.get("HOME") or str(Path.home()))


def _o_programa(partes: tuple[str, ...]) -> str | None:
    for casa in CASAS_DE_LANCADOR:
        if partes[:len(casa)] == casa and len(partes) > len(casa):
            return partes[len(casa)]
    return None


def _relativo_a_casa(caminho: Path, lar: Path) -> tuple[str, ...] | None:
    real, casa = Path(os.path.realpath(caminho)), Path(os.path.realpath(lar))
    if real == casa or not real.is_relative_to(casa):
        return None
    return real.relative_to(casa).parts


def _guarda_a_pasta_do_xdg(partes: tuple[str, ...], lar: Path) -> bool:
    return any(base is not None and base != padrao and base[:len(partes)] == partes
               for base, padrao in ((_pasta_do_xdg(variavel, padrao, lar), padrao)
                                    for _, variavel, padrao in XDG_DAS_FONTES))


def _partes_que_voltam(partes: tuple[str, ...], lar: Path, *, escrever: bool) -> bool:
    no_padrao = _no_padrao(partes, lar)
    return (not _alcanca_o_que_executa(partes) and not _guarda_a_pasta_do_xdg(partes, lar)
            and not fonte_que_executa(str(Path(*no_padrao)))
            and not (escrever and (_alcanca_o_que_so_se_le(partes)
                                   or _alcanca_o_que_so_se_le(no_padrao))))


def _alvos_da_fonte(declarada: str, lar: Path) -> list[Path]:
    fonte = _fonte_na_home(declarada, lar)
    if fonte is None:
        return []
    return sorted(lar.glob(fonte)) if "*" in fonte else [lar / fonte]


class PastaAberta(NamedTuple):
    caminho: Path
    descritor: int
    escondidos: tuple[str, ...] = ()


def _abrir_sem_atalho(lar: Path, partes: Sequence[str]) -> int:
    modo = os.O_PATH | os.O_CLOEXEC | os.O_NOFOLLOW
    atual = os.open(os.path.realpath(lar), modo | os.O_DIRECTORY)
    for n, parte in enumerate(partes, 1):
        no_meio = os.O_DIRECTORY if n < len(partes) else 0
        try:
            seguinte = os.open(parte, modo | no_meio, dir_fd=atual)
        finally:
            os.close(atual)
        atual = seguinte
    return atual


def bibliotecas_da_steam(lar: Path) -> tuple[Path, ...]:
    pastas: list[Path] = []
    for pasta in pastas_steamapps(lar):
        with contextlib.suppress(OSError):
            real = pasta.resolve()
            if real.is_dir() and real not in pastas:
                pastas.append(real)
    return tuple(pastas)


def _tem_marca_de_navegador_ou_editor(partes: tuple[str, ...], lar: Path) -> bool:
    pasta = Path(os.path.realpath(lar), *partes)
    vistas = [pasta, *pasta.parents[:len(partes) - 1]]
    with contextlib.suppress(OSError), os.scandir(pasta) as dentro:
        vistas += [Path(i.path) for i in dentro if i.is_dir()]
    return any(os.path.lexists(v / marca) for v in vistas
               for marca in MARCAS_DE_NAVEGADOR_OU_EDITOR)


def _abrir_a_fonte(alvo: Path, partes: tuple[str, ...], lar: Path, *,
                   jogos: Sequence[Path] | None, so_pasta: bool = False) -> PastaAberta | None:
    escrever = jogos is not None
    real = Path(os.path.realpath(lar), *partes)
    if (not _partes_que_voltam(partes, lar, escrever=escrever)
            or any(real.is_relative_to(j) or j.is_relative_to(real) for j in jogos or ())
            or (escrever and _tem_marca_de_navegador_ou_editor(partes, lar))):
        return None
    return _abrir_o_conferido(alvo, partes, lar, so_pasta=so_pasta)


def _abrir_o_conferido(alvo: Path, partes: tuple[str, ...], lar: Path, *,
                       so_pasta: bool = False) -> PastaAberta | None:
    try:
        aberto = _abrir_sem_atalho(lar, partes)
    except OSError:
        return None
    modo = os.fstat(aberto).st_mode
    if stat.S_ISDIR(modo) or (stat.S_ISREG(modo) and not so_pasta):
        return PastaAberta(alvo, aberto)
    os.close(aberto)
    return None


def abrir_as_pastas_do_processo(fontes: Sequence[str], lar: Path,
                                jogos: Sequence[Path] = ()) -> tuple[PastaAberta, ...]:
    alvos = dict.fromkeys(a for fonte in fontes for a in _alvos_da_fonte(fonte, lar))
    return tuple(
        aberta for alvo in alvos
        if _de_dados(_no_padrao(partes := alvo.relative_to(lar).parts, lar))
        and (aberta := _abrir_a_fonte(alvo, partes, lar, jogos=jogos, so_pasta=True)) is not None)


def _abrir_a_pasta_do_leitor(pasta: str, lar: Path, fontes: Sequence[str], *,
                             escrever: bool) -> PastaAberta | None:
    reais = _relativo_a_casa(Path(pasta), lar)
    if reais is None or _alcanca_o_que_executa(reais):
        return None
    partes = _no_padrao(reais, lar)
    if fonte_que_executa(str(Path(*partes))):
        return None
    if partes[0].startswith("."):
        programas = {_o_programa(_no_padrao(Path(achada).parts, lar)) for achada in
                     (_fonte_na_home(fonte, lar) for fonte in fontes) if achada}
        if _o_programa(partes) not in programas - {None}:
            return None
    elif not escrever:
        return None
    return _abrir_o_conferido(Path(pasta), reais, lar, so_pasta=True)


ALVOS_QUE_VAO_UM_A_UM = 64
DESCRITORES_POR_CAIXA = 512


def _com_os_irmaos(alvo: Path) -> list[Path]:
    fins = ("-wal", "-shm", "-journal") if alvo.is_file() else ()
    return [alvo, *(alvo.with_name(alvo.name + fim) for fim in fins)]


def _abrir_as_fontes(fontes: Sequence[str], lar: Path,
                     jogos: Sequence[Path] | None) -> Iterator[PastaAberta]:
    for fonte in fontes:
        itens = [i for alvo in _alvos_da_fonte(fonte, lar) for i in _com_os_irmaos(alvo)]
        junta = jogos is None and len({i.parent for i in itens}) == 1 and (
            len(itens) > ALVOS_QUE_VAO_UM_A_UM)
        for item in [itens[0].parent] if junta else itens:
            partes = None if item.is_symlink() else _relativo_a_casa(item, lar)
            if partes and (aberta := _abrir_a_fonte(item, partes, lar, jogos=jogos)):
                yield _so_com(aberta, {i.name for i in itens}) if junta else aberta


def _so_com(pasta: PastaAberta, nomes: set[str]) -> PastaAberta:
    argv: list[str] = []
    with os.scandir(f"/proc/self/fd/{pasta.descritor}") as vistos:
        for visto in vistos:
            if visto.name not in nomes and not visto.is_symlink():
                argv += ["--tmpfs"] if visto.is_dir() else ["--ro-bind", os.devnull]
                argv.append(str(pasta.caminho / visto.name))
    return pasta._replace(escondidos=tuple(argv))


def _a_casa_na_caixa(lar: Path, fontes: Sequence[str], pastas: Sequence[str], *,
                     escrever: bool, so_ler: Sequence[str] = (),
                     abertos: list[int] | None = None) -> list[str]:
    argv = ["--tmpfs", str(lar)]
    if not escrever:
        with contextlib.suppress(OSError):
            for item in sorted(lar.iterdir()):
                if item.name.startswith("."):
                    continue
                if item.is_symlink():
                    argv += ["--symlink", os.readlink(item), str(item)]
                else:
                    argv += ["--ro-bind", str(item), str(item)]
    if abertos is None:
        return argv

    def montar(modo: str, abertas: Iterable[PastaAberta | None]) -> None:
        for aberta in abertas:
            if aberta is not None and len(abertos) >= DESCRITORES_POR_CAIXA:
                os.close(aberta.descritor)
                _processo_mudo("mods_fontes_demais", str(aberta.caminho.parent),
                               f"mais de {DESCRITORES_POR_CAIXA}")
                break
            if aberta is not None:
                abertos.append(aberta.descritor)
                argv.extend((modo, str(aberta.descritor), str(aberta.caminho),
                             *aberta.escondidos))

    montar("--ro-bind-fd", _abrir_as_fontes(so_ler, lar, None))
    montar("--bind-fd" if escrever else "--ro-bind-fd",
           _abrir_as_fontes(fontes, lar, bibliotecas_da_steam(lar) if escrever else None))
    montar("--ro-bind-fd", (_abrir_a_pasta_do_leitor(p, lar, fontes, escrever=escrever)
                            for p in pastas))
    return argv


def _os_que_montam(bwrap: str, modificacao: str, abertos: list[int]) -> list[int] | None:
    if bwrap_monta_pelo_descritor(bwrap):
        return abertos
    _processo_mudo("mods_bwrap_sem_o_descritor", modificacao, bwrap)
    return None


@contextlib.contextmanager
def _descritores() -> Iterator[list[int]]:
    abertos: list[int] = []
    try:
        yield abertos
    finally:
        for aberto in abertos:
            os.close(aberto)


def _o_executavel_fora_da_casa(comando: list[str], lar: Path, argv: list[str]) -> list[str]:
    if not comando or not comando[0].startswith(f"{lar}/"):
        return comando
    real = os.path.realpath(comando[0])
    if real.startswith(f"{lar}/"):
        argv += ["--ro-bind", real, real]
    return [real, *comando[1:]]


def linha_do_leitor(leitor: LeitorPorProcesso, comando: list[str],
                    bwrap: str | None, abertos: list[int], lar: Path | None = None) -> list[str]:
    if not bwrap:
        return comando
    argv = [bwrap, "--ro-bind", "/", "/", "--unshare-all", "--die-with-parent",
            "--new-session", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    casa = lar or _lar_de_quem_roda()
    argv += _a_casa_na_caixa(casa, leitor.fontes, pastas_da_ultima_leitura(leitor.modificacao),
                             escrever=False,
                             abertos=_os_que_montam(bwrap, leitor.modificacao, abertos))
    for pasta in _execucao_escondida():
        argv += ["--tmpfs", pasta]
    argv += _discos_removiveis_na_caixa()
    comando = _o_executavel_fora_da_casa(comando, casa, argv)
    argv += ["--ro-bind", str(leitor.pasta), str(leitor.pasta),
             "--chdir", str(leitor.pasta), "--", *comando]
    return argv


def _comando_do_leitor(leitor: ProcessoDaExtensao) -> list[str] | None:
    primeiro = leitor.pasta / leitor.comando[0]
    if primeiro.is_file():
        return [str(primeiro), *leitor.comando[1:]]
    if "/" not in leitor.comando[0]:
        achado = shutil.which(leitor.comando[0]) or (
            sys.executable if leitor.comando[0] == "python3" else None)
        if achado:
            return [achado, *leitor.comando[1:]]
    return None


def _ambiente_do_leitor(leitor: ProcessoDaExtensao) -> dict[str, str]:
    ambiente = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "LANG": os.environ.get("LANG", "C.UTF-8"),
                "HOME": os.environ.get("HOME", str(Path.home())),
                "PYTHONDONTWRITEBYTECODE": "1",
                "HEFESTO_MOD_ID": leitor.modificacao}
    for nome in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        if os.environ.get(nome):
            ambiente[nome] = os.environ[nome]
    return ambiente


def _parar(processo: subprocess.Popen[bytes], prazo_s: float) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(processo.pid, signal.SIGKILL)
    with contextlib.suppress(subprocess.TimeoutExpired):
        processo.wait(timeout=prazo_s)


def _ultima_linha_do_erro(cauda: bytes | bytearray) -> str:
    linhas = [x.strip() for x in bytes(cauda).decode("utf-8", errors="replace").splitlines()
              if x.strip()]
    if not linhas:
        return ""
    linha = "".join(c if c.isprintable() else " " for c in linhas[-1])
    for lar in {os.environ.get("HOME", ""), str(Path.home())}:
        if lar.strip("/"):
            linha = re.sub(re.escape(lar.rstrip("/")) + r"[^\s'\"]*", "~", linha)
    return linha[:160]


def _saida_do_leitor(processo: subprocess.Popen[bytes], prazo_s: float, *,
                     aceita_o_corte: bool = False, cauda: bytearray | None = None
                     ) -> tuple[bytes | None, str]:
    assert processo.stdout is not None
    fim = time.monotonic() + prazo_s
    lido = bytearray()
    ouve_o_erro = cauda is not None and processo.stderr is not None

    def guardar_o_erro(bloco: bytes) -> None:
        assert cauda is not None
        cauda.extend(bloco)
        del cauda[:-ERRO_MAXIMO_DO_LEITOR]

    with selectors.DefaultSelector() as seletor:
        seletor.register(processo.stdout, selectors.EVENT_READ, "saida")
        if ouve_o_erro:
            assert processo.stderr is not None
            seletor.register(processo.stderr, selectors.EVENT_READ, "erro")
        saida_aberta = True
        while saida_aberta:
            resta = fim - time.monotonic()
            if resta <= 0:
                return None, f"o leitor passou de {prazo_s:g} s"
            for chave, _ in seletor.select(resta):
                bloco = os.read(chave.fd, 65536)
                if chave.data == "erro":
                    if bloco:
                        guardar_o_erro(bloco)
                    else:
                        seletor.unregister(chave.fileobj)
                    continue
                if not bloco:
                    saida_aberta = False
                    break
                lido += bloco
                if len(lido) > SAIDA_MAXIMA_DO_LEITOR:
                    if aceita_o_corte:
                        del lido[SAIDA_MAXIMA_DO_LEITOR:]
                        return bytes(lido), FRASE_DO_CORTE_DE_BYTES
                    return None, FRASE_DO_CORTE_DE_BYTES
        while ouve_o_erro and seletor.get_map() and seletor.select(0):
            for chave, _ in seletor.select(0):
                bloco = os.read(chave.fd, 65536)
                if chave.data == "erro" and bloco:
                    guardar_o_erro(bloco)
                else:
                    seletor.unregister(chave.fileobj)
    try:
        processo.wait(timeout=max(0.05, fim - time.monotonic()))
    except subprocess.TimeoutExpired:
        return None, f"o leitor passou de {prazo_s:g} s"
    if processo.returncode != 0:
        dito = _ultima_linha_do_erro(cauda) if cauda is not None else ""
        return None, " · ".join(
            x for x in (f"o leitor saiu com o código {processo.returncode}", dito) if x)
    return bytes(lido), ""


def _jogos_do_prefixo(dados: bytes) -> tuple[list[object], object]:
    texto = dados.decode("utf-8", errors="ignore")
    ponto = 0
    if texto.lstrip().startswith("{"):
        achada = re.search(r'"jogos"\s*:\s*\[', texto)
        if achada is None:
            return [], ()
        ponto = achada.end()
    else:
        ponto = texto.find("[") + 1
        if ponto == 0:
            return [], ()
    decodificador = json.JSONDecoder()
    jogos: list[object] = []
    while True:
        while ponto < len(texto) and texto[ponto] in " \t\r\n,":
            ponto += 1
        if ponto >= len(texto) or texto[ponto] == "]":
            break
        try:
            jogo, ponto = decodificador.raw_decode(texto, ponto)
        except ValueError:
            break
        jogos.append(jogo)
    return jogos, ()


_JANELA_DO_JOGO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def _texto_curto(valor: object, teto: int) -> str:
    if not isinstance(valor, str):
        return ""
    valor = valor.strip()
    return valor if len(valor) <= teto and valor.isprintable() else ""


TERMOS_MAXIMOS_DO_ABRIR = 64


def _abrir_do_leitor(bruto: object) -> tuple[str, ...]:
    if (not isinstance(bruto, list) or not 1 <= len(bruto) <= TERMOS_MAXIMOS_DO_ABRIR
            or not all(isinstance(t, str) and t and len(t) <= 4096 and t.isprintable()
                       for t in bruto)):
        return ()
    return tuple(bruto)


def _jogo_do_leitor(linha: object, molde: str,
                    forma_da_chave: re.Pattern[str] = _CHAVE_DO_JOGO) -> JogoDoLancador | None:
    if not isinstance(linha, dict):
        return None
    chave, nome = linha.get("chave"), linha.get("nome")
    caminho, titulo = linha.get("caminho", ""), linha.get("titulo_do_jogo", "")
    if not isinstance(chave, str) or not forma_da_chave.match(chave):
        return None
    if not isinstance(nome, str) or not nome.strip() or len(nome) > 200:
        return None
    if not isinstance(caminho, str) or not isinstance(titulo, str):
        return None
    titulo = titulo.strip()
    if (len(titulo) > 64 or not titulo.isprintable()
            or (titulo and molde and not re.search(molde, titulo))):
        titulo = ""
    janela = _texto_curto(linha.get("janela"), 128)
    instalado = linha.get("instalado", True)
    return JogoDoLancador(chave=chave, nome=nome.strip(),
                          instalado=instalado if isinstance(instalado, bool) else True,
                          caminho=Path(caminho) if caminho else None,
                          titulo_do_jogo=titulo,
                          janela=janela if _JANELA_DO_JOGO.match(janela) else "",
                          proton=_texto_curto(linha.get("proton"), 120),
                          abrir=_abrir_do_leitor(linha.get("abrir")))


def biblioteca_da_porta(rotulo: str, jogos: object) -> BibliotecaDoLancador:
    if not isinstance(jogos, list):
        return BibliotecaDoLancador(rotulo, ILEGIVEL, None, [],
                                    ["a extensão não entregou uma lista de jogos"])
    achados: dict[str, JogoDoLancador] = {}
    for linha in jogos[:JOGOS_MAXIMOS_DO_LEITOR]:
        jogo = _jogo_do_leitor(linha, "", _CHAVE_DA_PORTA)
        if jogo is not None and jogo.chave not in achados:
            achados[jogo.chave] = jogo
    fora = sorted(achados.values(), key=lambda j: (j.nome.casefold(), j.chave))
    return BibliotecaDoLancador(rotulo, LIDO, None, fora, [])


class TetoConjunto:
    def __init__(self, teto_s: float) -> None:
        self.fim = time.monotonic() + teto_s
        self.estourou = False

    def resto(self) -> float:
        return self.fim - time.monotonic()


_TETO_DA_RELEITURA: contextvars.ContextVar[TetoConjunto | None] = contextvars.ContextVar(
    "teto_da_releitura", default=None
)


@contextlib.contextmanager
def teto_conjunto(teto_s: float) -> Iterator[TetoConjunto]:
    teto = TetoConjunto(teto_s)
    marca = _TETO_DA_RELEITURA.set(teto)
    try:
        yield teto
    finally:
        _TETO_DA_RELEITURA.reset(marca)


def ler_por_processo(leitor: LeitorPorProcesso, *,
                     bwrap: str | bool | None = True) -> BibliotecaDoLancador:
    nome = leitor.rotulo
    comando = _comando_do_leitor(leitor)
    if comando is None:
        return BibliotecaDoLancador(nome, ILEGIVEL, leitor.pasta, [],
                                    ["o leitor da modificação não está na pasta da modificação"])
    teto = _TETO_DA_RELEITURA.get()
    prazo_s = leitor.prazo_s if teto is None else min(leitor.prazo_s, teto.resto())
    if prazo_s <= 0:
        if teto is not None:
            teto.estourou = True
        return BibliotecaDoLancador(nome, ILEGIVEL, leitor.pasta, [],
                                    ["a releitura passou do teto conjunto"])
    caixa = shutil.which("bwrap") if bwrap is True else (bwrap or None)
    if bwrap is True and caixa is None and not leitor.sem_caixa:
        return BibliotecaDoLancador(nome, ILEGIVEL, leitor.pasta, [], [FALTA_O_BWRAP_NO_LEITOR])
    try:
        with _descritores() as abertos:
            processo = subprocess.Popen(
                linha_do_leitor(leitor, comando, caixa, abertos), cwd=str(leitor.pasta),
                env=_ambiente_do_leitor(leitor), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=abertos,
                start_new_session=True)
    except OSError as erro:
        return BibliotecaDoLancador(nome, ILEGIVEL, leitor.pasta, [], [str(erro)])
    cauda = bytearray()
    try:
        saida, motivo = _saida_do_leitor(processo, prazo_s, aceita_o_corte=True, cauda=cauda)
    finally:
        _parar(processo, prazo_s)
        for aberto in (processo.stdout, processo.stderr):
            if aberto is not None:
                aberto.close()
    if saida is None:
        if teto is not None and teto.resto() <= 0:
            teto.estourou = True
        return BibliotecaDoLancador(nome, ILEGIVEL, leitor.pasta, [], [motivo])
    cortada = ""
    pastas: object = ()
    bruto: object
    if motivo:
        bruto, pastas = _jogos_do_prefixo(saida)
        if not bruto:
            return BibliotecaDoLancador(nome, ILEGIVEL, leitor.pasta, [], [motivo])
        cortada = motivo
    else:
        try:
            bruto = json.loads(saida.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return BibliotecaDoLancador(nome, ILEGIVEL, leitor.pasta, [],
                                        ["o leitor não devolveu JSON válido"])
        if isinstance(bruto, dict):
            pastas = bruto.get("pastas", ())
            cortada = _a_frase_do_corte(bruto.get("cortada"))
            bruto = bruto.get("jogos")
    if not isinstance(bruto, list):
        return BibliotecaDoLancador(nome, ILEGIVEL, leitor.pasta, [],
                                    ["o leitor não devolveu uma lista de jogos"])
    if len(bruto) > JOGOS_MAXIMOS_DO_LEITOR:
        bruto = bruto[:JOGOS_MAXIMOS_DO_LEITOR]
        cortada = cortada or f"o leitor passou de {JOGOS_MAXIMOS_DO_LEITOR} jogos"
    if not motivo:
        _PASTAS_DA_ULTIMA_LEITURA[leitor.modificacao] = _pastas_do_leitor(pastas)
    jogos: dict[str, JogoDoLancador] = {}
    for linha in bruto:
        jogo = _jogo_do_leitor(linha, leitor.molde_do_titulo)
        if jogo is not None and jogo.chave not in jogos:
            jogos[jogo.chave] = jogo
    fora = sorted(jogos.values(), key=lambda j: (j.nome.casefold(), j.chave))
    ignoradas = len(bruto) - len(fora)
    erros = [f"a lista veio cortada: {cortada}"] if cortada else []
    erros += [f"{ignoradas} linhas do leitor não serviam"] if ignoradas else []
    return BibliotecaDoLancador(nome, LIDO, leitor.pasta, fora, erros)


def _a_frase_do_corte(bruto: object) -> str:
    if bruto is True:
        return "o leitor parou antes de listar tudo"
    return _texto_curto(bruto, 120)


PORQUE_O_FIXADOR_FALHOU = "a extensão tentou fixar o Proton e não conseguiu"

FALTA_O_BWRAP_NO_LEITOR = "falta o bwrap: a extensão não abre sem a caixa"


def linha_do_fixador(
        fixador: FixadorPorProcesso | ConfiguradorPorProcesso | AplicadorPorProcesso,
        comando: list[str], bwrap: str | None, lar: Path, abertos: list[int],
        leituras: Sequence[Path] = ()) -> list[str]:
    if not bwrap:
        return comando
    argv = [bwrap, "--ro-bind", "/", "/", "--unshare-all", "--die-with-parent",
            "--new-session", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    argv += _a_casa_na_caixa(lar, fixador.fontes, pastas_da_ultima_leitura(fixador.modificacao),
                             escrever=True, so_ler=getattr(fixador, "leituras", ()),
                             abertos=_os_que_montam(bwrap, fixador.modificacao, abertos))
    for pasta in _execucao_escondida():
        argv += ["--tmpfs", pasta]
    argv += _discos_removiveis_na_caixa()
    comando = _o_executavel_fora_da_casa(comando, lar, argv)
    for leitura in leituras:
        if leitura.exists():
            argv += ["--ro-bind", str(leitura), str(leitura)]
    argv += ["--ro-bind", str(fixador.pasta), str(fixador.pasta),
             "--chdir", str(fixador.pasta), "--", *comando]
    return argv


RAZOES_DO_FIXADOR = {"aberto": PORQUE_ABERTO, "ainda_nao": PORQUE_AINDA_NAO,
                     "ilegivel": PORQUE_ILEGIVEL, "pelo_wine": PORQUE_PELO_WINE,
                     "sem_o_pino": PORQUE_SEM_O_PINO}


def _nome_que_se_mostra(valor: object) -> str:
    if not isinstance(valor, str):
        return ""
    return "".join(c if c.isprintable() else " " for c in valor)[:200].strip()


def _fora_do_fixador(fixador: FixadorPorProcesso, bruto: object) -> tuple[ForaDoPino, ...]:
    if not isinstance(bruto, list):
        return ()
    fora: list[ForaDoPino] = []
    for linha in bruto[:JOGOS_MAXIMOS_DO_LEITOR]:
        if not isinstance(linha, dict):
            continue
        nome = _nome_que_se_mostra(linha.get("nome"))
        porque = _texto_curto(linha.get("porque"), 200)
        razao = RAZOES_DO_FIXADOR.get(porque, "").format(nome=fixador.rotulo)
        if nome or (razao and not linha.get("nome")):
            fora.append(ForaDoPino(fixador.modificacao, nome,
                                   razao or porque or PORQUE_O_FIXADOR_FALHOU))
    return tuple(fora)


def fixar_por_processo(fixador: FixadorPorProcesso, *, nome: str, pino_dir: Path | None,
                       tarball: Path | None, lar: Path, bwrap: str | bool | None = True,
                       modo: str = "fixar", proton_em: Mapping[Path, Path | None] | None = None,
                       ) -> FixadoNoLancador:
    falhou = FixadoNoLancador(0, (ForaDoPino(fixador.modificacao, "", PORQUE_O_FIXADOR_FALHOU),))
    comando = _comando_do_leitor(fixador)
    if comando is None:
        return falhou
    ambiente = {**_ambiente_do_leitor(fixador),
                "HEFESTO_FIXADOR": modo,
                "HEFESTO_PROTON_EM": json.dumps(
                    {str(onde): str(pino or "") for onde, pino in (proton_em or {}).items()}),
                "HEFESTO_PROTON_NOME": nome,
                "HEFESTO_PROTON_PINO": str(pino_dir) if pino_dir is not None else "",
                "HEFESTO_PROTON_TARBALL": str(tarball) if tarball is not None else ""}
    leituras = [p for p in (pino_dir, tarball) if p is not None]
    caixa = shutil.which("bwrap") if bwrap is True else (bwrap or None)
    if bwrap is True and caixa is None and not fixador.sem_caixa:
        return FixadoNoLancador(
            0, (ForaDoPino(fixador.modificacao, "", FALTA_O_BWRAP_NO_LEITOR),))
    try:
        with _descritores() as abertos:
            processo = subprocess.Popen(
                linha_do_fixador(fixador, comando, caixa, lar, abertos, leituras),
                cwd=str(fixador.pasta), env=ambiente, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, pass_fds=abertos,
                start_new_session=True)
    except OSError:
        return falhou
    try:
        saida, _motivo = _saida_do_leitor(processo, fixador.prazo_s)
    finally:
        _parar(processo, fixador.prazo_s)
        if processo.stdout is not None:
            processo.stdout.close()
    if saida is None:
        return falhou
    try:
        bruto = json.loads(saida.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return falhou
    fixados = bruto.get("fixados") if isinstance(bruto, dict) else None
    if isinstance(fixados, bool) or not isinstance(fixados, int) or fixados < 0:
        return falhou
    pedem = bruto.get("proton_em")
    return FixadoNoLancador(
        fixados, _fora_do_fixador(fixador, bruto.get("fora")),
        frozenset(x for x in (pedem if isinstance(pedem, list) else ()) if isinstance(x, str)))


def configurar_por_processo(configurador: ConfiguradorPorProcesso, acao: str, *, lar: Path,
                            porta_dsu: int, bwrap: str | bool | None = True,
                            jogadores: Sequence[int] | None = None) -> Configurado:
    if acao not in ACOES_DO_CONFIGURADOR:
        return Configurado(None)
    comando = _comando_do_leitor(configurador)
    caixa = shutil.which("bwrap") if bwrap is True else (bwrap or None)
    if comando is None or (bwrap is True and caixa is None and not configurador.sem_caixa):
        return Configurado(None)
    ambiente = {**_ambiente_do_leitor(configurador), "HEFESTO_CONFIGURADOR": acao,
                "HEFESTO_DSU_PORTA": str(porta_dsu)}
    if jogadores is not None:
        ambiente["HEFESTO_DSU_JOGADORES"] = ",".join(map(str, jogadores))
    try:
        with _descritores() as abertos:
            processo = subprocess.Popen(
                linha_do_fixador(configurador, comando, caixa, lar, abertos),
                cwd=str(configurador.pasta), env=ambiente, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, pass_fds=abertos,
                start_new_session=True)
    except OSError as exc:
        _processo_mudo("configurador_sem_resposta", configurador.modificacao, str(exc))
        return Configurado(None)
    try:
        saida, _motivo = _saida_do_leitor(processo, configurador.prazo_s)
    finally:
        _parar(processo, configurador.prazo_s)
        if processo.stdout is not None:
            processo.stdout.close()
    try:
        bruto = json.loads(saida.decode("utf-8")) if saida is not None else None
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        _processo_mudo("configurador_sem_resposta", configurador.modificacao, str(exc))
        return Configurado(None)
    if not isinstance(bruto, dict):
        return Configurado(None)
    aplicado = bruto.get("aplicado")
    return Configurado(aplicado if isinstance(aplicado, bool) else None,
                       _texto_curto(bruto.get("motivo"), MOTIVO_MAXIMO_DO_CONFIGURADOR))


def _processo_mudo(evento: str, modificacao: str, motivo: str) -> None:
    from hefesto_dualsense4unix.utils.logging_config import get_logger

    get_logger(__name__).warning(evento, modificacao=modificacao, motivo=motivo)


def aplicar_por_processo(aplicador: AplicadorPorProcesso, acao: str,
                         jogos: Sequence[Mapping[str, object]], *, lar: Path,
                         pares: Mapping[str, str] | None = None,
                         pares_do_proton: Mapping[str, str] | None = None,
                         chaves_do_proton: Sequence[str] = (),
                         bwrap: str | bool | None = True) -> tuple[AjusteDoJogo, ...]:
    pedidos = [str(j["arquivo"]) for j in jogos]
    mudo = tuple(AjusteDoJogo(x, None, O_APLICADOR_NAO_RESPONDEU) for x in pedidos)
    comando = _comando_do_leitor(aplicador)
    caixa = shutil.which("bwrap") if bwrap is True else (bwrap or None)
    if (not pedidos or acao not in ACOES_DO_APLICADOR or comando is None
            or (bwrap is True and caixa is None and not aplicador.sem_caixa)):
        return mudo
    pedido = {"pares": dict(pares or {}), "pares_do_proton": dict(pares_do_proton or {}),
              "chaves_do_proton": list(chaves_do_proton), "jogos": [dict(j) for j in jogos]}
    try:
        with tempfile.TemporaryFile() as entrada, _descritores() as abertos:
            entrada.write(json.dumps(pedido, ensure_ascii=False).encode("utf-8"))
            entrada.seek(0)
            processo = subprocess.Popen(
                linha_do_fixador(aplicador, comando, caixa, lar, abertos), cwd=str(aplicador.pasta),
                env={**_ambiente_do_leitor(aplicador), "HEFESTO_APLICADOR": acao},
                stdin=entrada, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                pass_fds=abertos, start_new_session=True)
    except OSError as exc:
        _processo_mudo("aplicador_sem_resposta", aplicador.modificacao, str(exc))
        return mudo
    try:
        saida, motivo = _saida_do_leitor(processo, aplicador.prazo_s)
    finally:
        _parar(processo, aplicador.prazo_s)
        if processo.stdout is not None:
            processo.stdout.close()
    try:
        bruto = json.loads(saida.decode("utf-8")) if saida is not None else None
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        bruto, motivo = None, str(exc)
    linhas = bruto.get("jogos") if isinstance(bruto, dict) else None
    if not isinstance(linhas, list):
        _processo_mudo("aplicador_sem_resposta", aplicador.modificacao, motivo)
        return mudo
    ditos = {x["arquivo"]: x for x in linhas
             if isinstance(x, dict) and isinstance(x.get("arquivo"), str)}
    return tuple(_o_ajuste_dito(ditos[m.arquivo], m) if m.arquivo in ditos else m for m in mudo)


def _o_ajuste_dito(linha: dict[str, object], mudo: AjusteDoJogo) -> AjusteDoJogo:
    aplicado, registro = linha.get("aplicado"), linha.get("registro")
    if not isinstance(aplicado, bool):
        return mudo
    return AjusteDoJogo(
        mudo.arquivo, aplicado, _texto_curto(linha.get("motivo"), MOTIVO_MAXIMO_DO_CONFIGURADOR),
        {**registro, "arquivo": mudo.arquivo} if isinstance(registro, dict) else None)


def _pastas_do_leitor(bruto: object) -> tuple[str, ...]:
    if not isinstance(bruto, list):
        return ()
    fora: list[str] = []
    for pasta in bruto:
        if (isinstance(pasta, str) and pasta.startswith("/") and "\x00" not in pasta
                and len(pasta) <= _TAMANHO_MAXIMO_DA_PASTA and pasta not in fora):
            fora.append(pasta)
    return tuple(fora[:PASTAS_MAXIMAS_DO_LEITOR])


def pastas_da_ultima_leitura(modificacao: str) -> tuple[str, ...]:
    return _PASTAS_DA_ULTIMA_LEITURA.get(modificacao, ())


def jogos_com_chave_de_janela(
    lar: Path | None = None,
) -> list[tuple[str, JogoDoLancador]]:
    return leitura_das_chaves_de_janela(lar)[0]


def _lida_inteira(biblioteca: BibliotecaDoLancador) -> bool:
    return biblioteca.estado != ILEGIVEL and not biblioteca.erros


@dataclass
class _LeituraNoAr:
    pronta: threading.Event = field(default_factory=threading.Event)
    resultado: tuple[list[tuple[str, JogoDoLancador]], bool] | None = None


_TRAVA_DAS_CHAVES_DE_JANELA = threading.Lock()
_CHAVES_DE_JANELA_NO_AR: dict[str | None, _LeituraNoAr] = {}
_UMA_LEITURA_SO: contextvars.ContextVar[
    dict[str | None, tuple[list[tuple[str, JogoDoLancador]], bool]] | None
] = contextvars.ContextVar("uma_leitura_das_chaves_de_janela", default=None)


def leitura_das_chaves_de_janela(
    lar: Path | None = None,
) -> tuple[list[tuple[str, JogoDoLancador]], bool]:
    chave = None if lar is None else str(lar)
    do_bloco = _UMA_LEITURA_SO.get()
    if do_bloco is not None and chave in do_bloco:
        achados, lida = do_bloco[chave]
        return list(achados), lida
    with _TRAVA_DAS_CHAVES_DE_JANELA:
        no_ar = _CHAVES_DE_JANELA_NO_AR.get(chave)
        minha = no_ar is None
        if no_ar is None:
            no_ar = _CHAVES_DE_JANELA_NO_AR[chave] = _LeituraNoAr()
    if minha:
        try:
            no_ar.resultado = _ler_as_chaves_de_janela(lar)
        finally:
            with _TRAVA_DAS_CHAVES_DE_JANELA:
                _CHAVES_DE_JANELA_NO_AR.pop(chave, None)
            no_ar.pronta.set()
        resultado = no_ar.resultado
    else:
        no_ar.pronta.wait()
        do_outro = no_ar.resultado
        resultado = (do_outro if do_outro is not None and do_outro[1]
                     else _ler_as_chaves_de_janela(lar))
    if do_bloco is not None:
        do_bloco[chave] = (list(resultado[0]), resultado[1])
    return list(resultado[0]), resultado[1]


@contextlib.contextmanager
def uma_leitura_das_chaves_de_janela() -> Iterator[None]:
    if _UMA_LEITURA_SO.get() is not None:
        yield
        return
    marca = _UMA_LEITURA_SO.set({})
    try:
        yield
    finally:
        _UMA_LEITURA_SO.reset(marca)


def chave_de_jogo_do(jogo: JogoDoLancador) -> str:
    from hefesto_dualsense4unix.mods.manifesto import chave_do_jogo
    from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class

    appid = steam_appid_from_wm_class(jogo.classe_de_janela)
    if appid is not None:
        return f"steam_app_{appid}"
    return chave_do_jogo(jogo.extensao, jogo.chave) if jogo.extensao else ""


def janelas_do_emulador(atalhos: Sequence[str], comandos: Sequence[str],
                        janelas: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys((*atalhos, *comandos, *janelas)))


def com_as_janelas_do_emulador(extensao: str, jogos: Sequence[JogoDoLancador],
                               janelas: Sequence[str] = ()) -> list[JogoDoLancador]:
    vezes: dict[str, int] = {}
    for jogo in jogos:
        if jogo.janela:
            vezes[jogo.janela.casefold()] = vezes.get(jogo.janela.casefold(), 0) + 1
    fora: list[JogoDoLancador] = []
    for jogo in jogos:
        repetida = bool(jogo.janela) and vezes[jogo.janela.casefold()] > 1
        if jogo.janela and not repetida:
            fora.append(replace(jogo, extensao=extensao))
            continue
        do_emulador = tuple(dict.fromkeys(
            (*((jogo.janela,) if repetida else ()), *janelas)))
        fora.append(replace(jogo, extensao=extensao, janela="",
                            janelas_do_emulador=do_emulador))
    return fora


def _tem_regra(jogo: JogoDoLancador) -> bool:
    return bool(jogo.classe_de_janela or (jogo.titulo_do_jogo and jogo.janelas_do_emulador))


_NOMES_DA_ULTIMA_LEITURA: dict[str | None, frozenset[str]] = {}


def nomes_da_ultima_leitura(lar: Path | None = None) -> frozenset[str]:
    return _NOMES_DA_ULTIMA_LEITURA.get(None if lar is None else str(lar), frozenset())


_JOGOS_DA_PORTA: dict[str, list[dict[str, Any]]] = {}
_VOLTA_DA_PORTA = [0]


def guardar_os_jogos_da_porta(mod_id: str, jogos: list[dict[str, Any]]) -> None:
    if _JOGOS_DA_PORTA.get(mod_id) != jogos:
        _JOGOS_DA_PORTA[mod_id] = jogos
        _VOLTA_DA_PORTA[0] += 1


def volta_da_porta() -> int:
    return _VOLTA_DA_PORTA[0]


def extensoes_sem_a_lista() -> frozenset[str]:
    return frozenset(e.bloco.chave for e in lancadores_das_extensoes()
                     if e.so_pela_porta and e.bloco.chave not in _JOGOS_DA_PORTA)


def _ler_as_chaves_de_janela(
    lar: Path | None,
) -> tuple[list[tuple[str, JogoDoLancador]], bool]:
    achados: list[tuple[str, JogoDoLancador]] = []
    nomes: set[str] = set()
    lida = True
    for nome in _LEITORES:
        biblioteca = biblioteca_de(nome, lar)
        lida = lida and _lida_inteira(biblioteca)
        cartao = _CARTAO_DO_PROGRAMA.get(nome.casefold(), "")
        nomes.update(jogo.nome for jogo in biblioteca.jogos if jogo.instalado)
        for jogo in biblioteca.jogos:
            if jogo.instalado and jogo.classe_de_janela:
                achados.append((nome, replace(jogo, extensao=cartao)))
    listou = True
    try:
        extensoes = lancadores_das_extensoes()
    except Exception:
        extensoes = ()
        lida = listou = False
    for ext in extensoes:
        if ext.bloco.leitor is not None:
            biblioteca = ler_por_processo(ext.bloco.leitor)
        elif ext.so_pela_porta:
            biblioteca = biblioteca_da_porta(
                ext.bloco.rotulo, _JOGOS_DA_PORTA.get(ext.bloco.chave, []))
        else:
            continue
        lida = lida and _lida_inteira(biblioteca)
        nomes.update(jogo.nome for jogo in biblioteca.jogos if jogo.instalado)
        if ext.bloco.leitor is not None and ext.bloco.atalhos_dos_jogos:
            _manter_os_atalhos(ext.bloco, biblioteca, lar)
        do_emulador = janelas_do_emulador(ext.bloco.atalhos, ext.bloco.comandos, ext.bloco.janelas)
        for jogo in com_as_janelas_do_emulador(ext.bloco.chave, biblioteca.jogos, do_emulador):
            if jogo.instalado and _tem_regra(jogo):
                achados.append((ext.bloco.rotulo, jogo))
    if listou:
        _soltar_os_atalhos(extensoes, lar)
    _NOMES_DA_ULTIMA_LEITURA[None if lar is None else str(lar)] = frozenset(nomes)
    return achados, lida


def _manter_os_atalhos(bloco: LancadorDaModificacao, biblioteca: BibliotecaDoLancador,
                       lar: Path | None) -> None:
    from hefesto_dualsense4unix.integrations import atalhos_dos_lancadores
    from hefesto_dualsense4unix.utils.logging_config import get_logger

    try:
        atalhos_dos_lancadores.manter(bloco, biblioteca, lar=lar)
    except Exception as exc:
        get_logger(__name__).warning(
            "atalhos_dos_jogos_nao_mantidos", mod=bloco.chave, err=str(exc))


def _soltar_os_atalhos(extensoes: Sequence[LancadorDaExtensao], lar: Path | None) -> None:
    from hefesto_dualsense4unix.integrations import atalhos_dos_lancadores
    from hefesto_dualsense4unix.utils.logging_config import get_logger

    try:
        atalhos_dos_lancadores.soltar_as_que_sairam(
            [e.bloco.chave for e in extensoes
             if e.bloco.atalhos_dos_jogos and e.bloco.leitor is not None], lar=lar)
    except Exception as exc:
        get_logger(__name__).warning("atalhos_dos_jogos_nao_soltos", err=str(exc))


def chaves_de_janela_fora_do_disco(lar: Path | None = None) -> frozenset[str]:
    fora: set[str] = set()
    dentro: set[str] = set()
    for nome in _LEITORES:
        for jogo in biblioteca_de(nome, lar).jogos:
            chave = jogo.classe_de_janela.casefold()
            if chave:
                (dentro if jogo.instalado else fora).add(chave)
    return frozenset(fora - dentro)


_FONTES: dict[str, tuple[str, ...]] = {
    "Heroic": ("store_cache/*_library.json", "store_cache/umu.json",
               *(rel for rels in _REGISTROS_DO_HEROIC.values() for rel in rels)),
}


def _impressao(caminho: Path) -> tuple[str, int, int]:
    try:
        st = os.stat(caminho)
    except OSError:
        return (str(caminho), -1, -1)
    return (str(caminho), st.st_mtime_ns, st.st_size)


def assinatura_das_bibliotecas(
    lar: Path | None = None, *,
    xdg_config: Path | None = None, xdg_data: Path | None = None,
) -> tuple[tuple[str, int, int], ...]:
    linhas: list[tuple[str, int, int]] = []
    onde = _onde(lar, xdg_config, xdg_data)
    for nome in _LEITORES:
        pastas = _pastas_lidas(nome, onde)
        if not pastas:
            linhas.append((nome, -1, -1))
        for pasta in pastas:
            linhas.extend(_impressoes_da_pasta(nome, pasta))
    try:
        from hefesto_dualsense4unix.mods.instalador import Lugares

        linhas.append(_impressao(Lugares.do_xdg().registro))
        extensoes = lancadores_das_extensoes()
    except Exception:
        extensoes = ()
    for ext in extensoes:
        leitor = ext.bloco.leitor
        if leitor is None:
            linhas.append((ext.bloco.chave, volta_da_porta(), 0))
            continue
        linhas.append((ext.bloco.chave, len(leitor.fontes), 0))
        linhas.extend(_impressoes_das_fontes(leitor.fontes, onde))
        for declarada in pastas_da_ultima_leitura(leitor.modificacao):
            linhas.append(_impressao(Path(declarada)))
    return tuple(linhas)


def _impressoes_das_fontes(fontes: Sequence[str], onde: Any) -> list[tuple[str, int, int]]:
    linhas: list[tuple[str, int, int]] = []
    for declarada in fontes:
        fonte = _fonte_na_home(declarada, onde.lar, config=onde.config, dados=onde.dados)
        if fonte is not None:
            linhas.extend(_impressoes_do_padrao(onde.lar, fonte))
    return linhas


def assinatura_das_fontes(fontes: Sequence[str], menos: Sequence[str] = ()
                          ) -> tuple[tuple[str, int, int], ...]:
    onde = _onde(None, None, None)
    da_extensao = [onde.lar / f for d in menos if (
        f := _fonte_na_home(d, onde.lar, config=onde.config, dados=onde.dados)) is not None]
    return tuple(linha for linha in _impressoes_das_fontes(fontes, onde)
                 if not any(Path(linha[0]).is_relative_to(p) for p in da_extensao))


def _impressoes_do_padrao(base: Path, padrao: str) -> list[tuple[str, int, int]]:
    if "*" not in padrao:
        return [_impressao(base / padrao)]
    sub, _, molde = padrao.rpartition("/")
    alvo = base / sub if sub else base
    try:
        achados = sorted(alvo.glob(molde))
    except OSError:  # pragma: no cover
        achados = []
    return [_impressao(alvo), *(_impressao(a) for a in achados)]


def _impressoes_da_pasta(nome: str, pasta: Path) -> list[tuple[str, int, int]]:
    linhas = [_impressao(pasta)]
    for padrao in _FONTES.get(nome, ()):
        linhas.extend(_impressoes_do_padrao(pasta, padrao))
    return linhas


NOME_DO_MANIFESTO = "hefesto-mod.json"

PASTA_DE_FABRICA = Path(
    os.environ.get("HEFESTO_LANCADORES_DE_FABRICA")
    or Path(__file__).resolve().parent.parent / "mods" / "de_fabrica")

_ASSINATURA = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def _conferir_o_programa(bloco: dict[str, object]) -> None:
    _agulhas(bloco, "janelas_do_programa")
    _agulhas(bloco, "processos")
    assinatura = bloco.get("assinatura", "")
    if not isinstance(assinatura, str) or (assinatura and not _ASSINATURA.match(assinatura)):
        raise ValueError("«assinatura» é o nome de uma variável de ambiente")


CAMPOS_SO_DE_FABRICA = frozenset(
    {"ordem", "interior_lido", "programas", "reposicao", "cartao", "proton_em"})

_FUNCOES_DE_LEITURA = {"heroic": _heroic}


@dataclass(frozen=True)
class ProgramaDeFabrica:
    nome: str
    flatpak: str
    pasta: str
    leitor: str
    config_nos_dados: bool = False


@dataclass(frozen=True)
class ReposicaoDeFabrica:
    nome: str
    processos: tuple[str, ...]
    flatpak: str | None = None
    nativo: str | None = None


@dataclass(frozen=True)
class LancadorDeFabrica:
    bloco: LancadorDaModificacao
    ordem: int
    interior_lido: bool = False
    programas: tuple[ProgramaDeFabrica, ...] = ()
    reposicao: ReposicaoDeFabrica | None = None
    cartao: bool = True
    proton_em: tuple[str, ...] = ()


def _texto_de_fabrica(valor: object, onde: str) -> str:
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 120:
        raise ValueError(f"«{onde}» precisa ser um texto de 1 a 120 caracteres")
    return valor.strip()


def _programa_de_fabrica(bruto: object) -> ProgramaDeFabrica:
    exigidos = {"nome", "flatpak", "pasta", "leitor"}
    if (not isinstance(bruto, dict) or not exigidos <= set(bruto)
            or set(bruto) - exigidos - {"config_nos_dados"}):
        raise ValueError("«programas» aceita só nome, flatpak, pasta, leitor e config_nos_dados")
    leitor = _texto_de_fabrica(bruto["leitor"], "programas.leitor")
    if leitor not in _FUNCOES_DE_LEITURA:
        raise ValueError(f"«programas.leitor» {leitor!r} não é um leitor que o censo sabe")
    nos_dados = bruto.get("config_nos_dados", False)
    if not isinstance(nos_dados, bool):
        raise ValueError("«programas.config_nos_dados» precisa ser verdadeiro ou falso")
    return ProgramaDeFabrica(
        nome=_texto_de_fabrica(bruto["nome"], "programas.nome"),
        flatpak=_texto_de_fabrica(bruto["flatpak"], "programas.flatpak"),
        pasta=_texto_de_fabrica(bruto["pasta"], "programas.pasta"),
        leitor=leitor, config_nos_dados=nos_dados)


def _reposicao_de_fabrica(bruto: object) -> ReposicaoDeFabrica:
    if (not isinstance(bruto, dict) or not {"nome", "processos"} <= set(bruto)
            or set(bruto) - {"nome", "processos", "flatpak", "nativo"}):
        raise ValueError("«reposicao» aceita só nome, processos, flatpak e nativo")
    processos = bruto["processos"]
    if not isinstance(processos, list) or not processos:
        raise ValueError("«reposicao.processos» precisa ser uma lista de textos")
    return ReposicaoDeFabrica(
        nome=_texto_de_fabrica(bruto["nome"], "reposicao.nome"),
        processos=tuple(_texto_de_fabrica(x, "reposicao.processos") for x in processos),
        flatpak=(_texto_de_fabrica(bruto["flatpak"], "reposicao.flatpak")
                 if "flatpak" in bruto else None),
        nativo=(_texto_de_fabrica(bruto["nativo"], "reposicao.nativo")
                if "nativo" in bruto else None))


def _lancador_de_fabrica(mod_id: str, bloco: object, pasta: Path) -> LancadorDeFabrica:
    if not isinstance(bloco, dict):
        raise ValueError("«lancador» precisa ser um objeto")
    so_de_fabrica = {k: v for k, v in bloco.items() if k in CAMPOS_SO_DE_FABRICA}
    comum = lancador_da_modificacao(
        mod_id, {k: v for k, v in bloco.items() if k not in CAMPOS_SO_DE_FABRICA}, pasta)
    ordem = so_de_fabrica.get("ordem")
    if isinstance(ordem, bool) or not isinstance(ordem, int) or ordem < 0:
        raise ValueError("«lancador.ordem» precisa ser um inteiro a partir de 0")
    interior = so_de_fabrica.get("interior_lido", False)
    if not isinstance(interior, bool):
        raise ValueError("«lancador.interior_lido» precisa ser verdadeiro ou falso")
    programas = so_de_fabrica.get("programas", [])
    if not isinstance(programas, list):
        raise ValueError("«lancador.programas» precisa ser uma lista")
    cartao = so_de_fabrica.get("cartao", True)
    if not isinstance(cartao, bool):
        raise ValueError("«lancador.cartao» precisa ser verdadeiro ou falso")
    proton_em = so_de_fabrica.get("proton_em", [])
    fontes = comum.fixador.fontes if comum.fixador else ()
    if (not isinstance(proton_em, list) or bool(fontes) != bool(proton_em)
            or any(x not in fontes or "*" in x for x in proton_em)):
        raise ValueError("«lancador.proton_em» acompanha o «fixador» e só cita «fixador.fontes»")
    return LancadorDeFabrica(
        bloco=comum, ordem=ordem, interior_lido=interior, cartao=cartao,
        proton_em=tuple(proton_em),
        programas=tuple(_programa_de_fabrica(x) for x in programas),
        reposicao=(_reposicao_de_fabrica(so_de_fabrica["reposicao"])
                   if "reposicao" in so_de_fabrica else None))


def o_lancador_da_pasta(mod_id: str, bloco: object, pasta: Path) -> LancadorDaModificacao:
    if pasta.resolve().parent == PASTA_DE_FABRICA.resolve():
        return _lancador_de_fabrica(mod_id, bloco, pasta).bloco
    return lancador_da_modificacao(mod_id, bloco, pasta)


def _ler_de_fabrica(arquivo: Path) -> LancadorDeFabrica:
    try:
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
        pasta = arquivo.parent
        if not isinstance(bruto, dict) or bruto.get("id") != pasta.name:
            raise ValueError("o «id» precisa ser o nome da pasta")
        if bruto.get("tipos") != ["lancador"]:
            raise ValueError("o «tipos» de um lançador de fábrica é só «lancador»")
        return _lancador_de_fabrica(pasta.name, bruto.get("lancador"), pasta)
    except (OSError, ValueError) as erro:
        raise ValueError(f"{arquivo}: {erro}") from erro


def lancadores_de_fabrica(raiz: Path | None = None) -> tuple[LancadorDeFabrica, ...]:
    base = PASTA_DE_FABRICA if raiz is None else raiz
    try:
        pastas = sorted(p for p in base.iterdir() if p.is_dir())
    except OSError:
        return ()
    achados = [_ler_de_fabrica(p / NOME_DO_MANIFESTO) for p in pastas
               if (p / NOME_DO_MANIFESTO).is_file()]
    return tuple(sorted(achados, key=lambda f: (f.ordem, f.bloco.chave)))


_DO_DISCO = lancadores_de_fabrica()

DE_FABRICA: tuple[LancadorDeFabrica, ...] = tuple(f for f in _DO_DISCO if f.cartao)

SEM_CARTAO: tuple[LancadorDeFabrica, ...] = tuple(f for f in _DO_DISCO if not f.cartao)


def _pastas_das_fontes(fontes: Sequence[str], lar: Path | None) -> tuple[Path, ...]:
    onde = _onde(lar)
    bases = {"XDG_CONFIG_HOME": onde.config, "XDG_DATA_HOME": onde.dados}
    return tuple(bases[do_xdg[0]] / do_xdg[2] if (do_xdg := _fonte_do_xdg(x)) else onde.lar / x
                 for x in fontes)


def que_fixam_o_proton(lar: Path | None = None
                       ) -> Iterator[tuple[LancadorDaModificacao, tuple[Path, ...]]]:
    for item in (*DE_FABRICA, *SEM_CARTAO):
        fontes = item.bloco.fixador.fontes if item.bloco.fixador else ()
        tem_jogo = False
        for pasta in _pastas_das_fontes([x for x in fontes if x not in item.proton_em], lar):
            try:
                tem_jogo |= pasta.is_dir()
            except OSError:
                tem_jogo = True
        if tem_jogo:
            yield item.bloco, _pastas_das_fontes(item.proton_em, lar)


_PROGRAMAS = tuple(p for f in DE_FABRICA for p in f.programas)

_ONDE: dict[str, tuple[str, str]] = {p.nome: (p.flatpak, p.pasta) for p in _PROGRAMAS}

_CONFIG_CAI_NOS_DADOS = frozenset(p.nome for p in _PROGRAMAS if p.config_nos_dados)

_LEITORES = {p.nome: _FUNCOES_DE_LEITURA[p.leitor] for p in _PROGRAMAS}

_CARTAO_DO_PROGRAMA: dict[str, str] = {
    p.nome.casefold(): f.bloco.chave for f in DE_FABRICA for p in f.programas}

LANCADORES_COM_JOGOS: frozenset[str] = frozenset({_SERVICO_DA_STEAM, *_CARTAO_DO_PROGRAMA.values()})


def lancador_do_jogo(fonte: str, appid: str = "") -> str:
    if fonte == _SERVICO_DA_STEAM or (fonte == "desktop" and appid.isdigit()):
        return _SERVICO_DA_STEAM
    if fonte in _CARTAO_DO_PROGRAMA:
        return _CARTAO_DO_PROGRAMA[fonte]
    return _cartoes_das_extensoes().get(fonte, "")


def _cartoes_das_extensoes() -> dict[str, str]:
    try:
        extensoes = lancadores_das_extensoes()
    except Exception:
        return {}
    fora: dict[str, str] = {}
    for ext in extensoes:
        fora.setdefault(ext.bloco.rotulo.casefold(), ext.bloco.chave)
        fora.setdefault(ext.bloco.chave, ext.bloco.chave)
    return fora


def lancadores_com_jogos() -> frozenset[str]:
    return LANCADORES_COM_JOGOS | frozenset(_cartoes_das_extensoes().values())


_DO_CARTAO: dict[str, tuple[str, ...]] = {
    f.bloco.chave: tuple(p.nome for p in f.programas) for f in DE_FABRICA if not f.interior_lido}


@dataclass(frozen=True)
class LancadorDaExtensao:
    bloco: LancadorDaModificacao
    pela_porta: bool = False

    @property
    def so_pela_porta(self) -> bool:
        return self.pela_porta and self.bloco.leitor is None


def _molde_da_fonte(fonte: str, casa: Path) -> str | None:
    relativa = _fonte_na_home(fonte, casa)
    if not relativa:
        return None
    return os.path.join(glob.escape(str(casa)), relativa if "*" in relativa
                        else glob.escape(relativa))


def escritas_das_extensoes(lar: Path | None = None, blocos: Sequence[LancadorDaModificacao] = (),
                           lugares: Any = None) -> list[str]:
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        Lugares,
        ler_registro,
    )
    from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, ler_manifesto

    fontes = [f for bloco in blocos for peca in (bloco.fixador, bloco.configurador, bloco.aplicador)
              if peca is not None for f in peca.fontes]
    with contextlib.suppress(InstalacaoRecusadaError, OSError):
        lg = lugares or Lugares.do_xdg()
        for mod_id, entrada in sorted(ler_registro(lg.registro).items()):
            if not entrada.ligada:
                continue
            try:
                manifesto = ler_manifesto(lg.codigo / mod_id)
                if manifesto.processo is not None:
                    fontes += manifesto.processo.fontes
                if manifesto.lancador is None:
                    continue
                bloco = lancador_da_modificacao(mod_id, manifesto.lancador, lg.codigo / mod_id)
            except (ManifestoRecusadoError, ValueError, OSError):
                continue
            fontes += [f for peca in (bloco.fixador, bloco.configurador, bloco.aplicador)
                       if peca is not None for f in peca.fontes]
    casa = _onde(lar).lar
    return list(dict.fromkeys(m for f in fontes if (m := _molde_da_fonte(f, casa))))


def lancadores_das_extensoes(lugares: Any = None) -> tuple[LancadorDaExtensao, ...]:
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        Lugares,
        ler_registro,
    )
    from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, ler_manifesto

    try:
        lg = lugares or Lugares.do_xdg()
        registro = ler_registro(lg.registro)
    except (InstalacaoRecusadaError, OSError):
        return ()
    fora: list[LancadorDaExtensao] = []
    for mod_id, entrada in sorted(registro.items()):
        if not entrada.ligada or "lancador" not in entrada.permissoes_aceitas:
            continue
        pasta = lg.codigo / mod_id
        try:
            manifesto = ler_manifesto(pasta)
            if ("lancador" not in manifesto.tipos or manifesto.lancador is None
                    or "lancador" not in manifesto.permissoes or manifesto.id != mod_id):
                continue
            bloco = lancador_da_modificacao(mod_id, manifesto.lancador, pasta)
        except (ManifestoRecusadoError, ValueError, OSError):
            continue
        if entrada.sem_caixa:
            bloco = replace(
                bloco,
                leitor=replace(bloco.leitor, sem_caixa=True) if bloco.leitor else None,
                fixador=replace(bloco.fixador, sem_caixa=True) if bloco.fixador else None,
                configurador=(replace(bloco.configurador, sem_caixa=True)
                              if bloco.configurador else None),
                aplicador=replace(bloco.aplicador, sem_caixa=True) if bloco.aplicador else None)
        fora.append(LancadorDaExtensao(bloco, pela_porta="processo" in manifesto.tipos))
    return tuple(fora)


ARQUIVO_DOS_QUE_VIRARAM_EXTENSAO = (
    Path(__file__).resolve().parent.parent / "mods" / "viraram_extensao.json")


@dataclass(frozen=True)
class ViradoExtensao:
    chave: str
    nome: str
    endereco: str
    proton: bool = False


def _os_que_viraram_extensao() -> list[dict[str, object]]:
    bruto = _json(ARQUIVO_DOS_QUE_VIRARAM_EXTENSAO)
    linhas = bruto.get("lancadores") if isinstance(bruto, dict) else None
    return [x for x in linhas if isinstance(x, dict)] if isinstance(linhas, list) else []


def viraram_extensao_pelo_proton() -> frozenset[str]:
    return frozenset(str(x.get("id")) for x in _os_que_viraram_extensao()
                     if x.get("proton") is True and isinstance(x.get("id"), str))


def lancadores_que_viraram_extensao(lar: Path | None = None, *,
                                    xdg_config: Path | None = None,
                                    xdg_data: Path | None = None) -> tuple[ViradoExtensao, ...]:
    onde = _onde(lar, xdg_config, xdg_data)
    achados: list[ViradoExtensao] = []
    for linha in _os_que_viraram_extensao():
        chave, nome = linha.get("id"), linha.get("nome")
        endereco, app_id, sub = linha.get("endereco"), linha.get("flatpak"), linha.get("pasta")
        if not all(isinstance(x, str) and x for x in (chave, nome, endereco, app_id, sub)):
            continue
        casas = (onde.lar / ".var/app" / str(app_id), onde.config / str(sub),
                 onde.dados / str(sub))
        with contextlib.suppress(OSError):
            if any(casa.is_dir() for casa in casas):
                achados.append(ViradoExtensao(str(chave), str(nome), str(endereco),
                                              linha.get("proton") is True))
    return tuple(achados)


PORQUE_UMU_AVULSO = "pede outro Proton no próprio atalho"


_CHAMA_O_UMU = re.compile(r"(?:^|[\s/\"'=])umu-run(?:$|[\s\"';])")


def atalhos_do_umu_avulso(lar: Path | None = None) -> tuple[str, ...]:
    from hefesto_dualsense4unix.integrations import jogos_locais

    try:
        pastas = [_onde(lar).dados / "applications",
                  *(jogos_locais.pastas_de_atalhos() if lar is None else ())]
    except Exception:
        return ()
    atalhos: dict[str, Path] = {}
    for pasta in dict.fromkeys(pastas):
        for arquivo in sorted(pasta.glob("*.desktop")):
            atalhos.setdefault(arquivo.name, arquivo)
    nomes: list[str] = []
    for arquivo in atalhos.values():
        entrada = _entrada_do_atalho(arquivo)
        if entrada.get("hidden", "").strip().casefold() == "true":
            continue
        if _CHAMA_O_UMU.search(entrada.get("exec", "")):
            nomes.append(entrada.get("name", "").strip() or arquivo.stem)
    return tuple(nomes)


def _entrada_do_atalho(arquivo: Path) -> dict[str, str]:
    import configparser

    cfg = configparser.ConfigParser(strict=False, interpolation=None)
    try:
        cfg.read_string(arquivo.read_text(encoding="utf-8", errors="replace"))
    except (OSError, configparser.Error):
        return {}
    return dict(cfg["Desktop Entry"]) if cfg.has_section("Desktop Entry") else {}


@dataclass(frozen=True)
class OQueOsLancadoresDeclaram:

    janelas_do_programa: frozenset[str] = frozenset()
    processos: tuple[tuple[str, str], ...] = ()
    assinaturas: tuple[str, ...] = ()
    programas: frozenset[str] = frozenset()
    nomes: frozenset[str] = frozenset()


_DECLARADO: tuple[object, OQueOsLancadoresDeclaram] | None = None


def _blocos_crus(lugares: Any, *, so_de_fabrica: bool = False
                 ) -> list[tuple[str, dict[str, Any]]]:
    blocos: list[tuple[str, dict[str, Any]]] = []
    try:
        pastas = sorted(p for p in PASTA_DE_FABRICA.iterdir() if p.is_dir())
    except OSError:
        pastas = []
    for pasta in pastas:
        with contextlib.suppress(OSError, ValueError):
            bruto = json.loads((pasta / NOME_DO_MANIFESTO).read_text(encoding="utf-8"))
            blocos.append((pasta.name, dict(bruto.get("lancador") or {})))
    if so_de_fabrica:
        return blocos
    from hefesto_dualsense4unix.mods.manifesto import ler_manifesto

    for ext in lancadores_das_extensoes(lugares):
        with contextlib.suppress(OSError, ValueError):
            manifesto = ler_manifesto(lugares.codigo / ext.bloco.chave)
            blocos.append((ext.bloco.chave, dict(manifesto.lancador or {})))
    return blocos


def _nomes_das_extensoes(lugares: Any) -> frozenset[str]:
    from hefesto_dualsense4unix.mods.instalador import ler_registro
    from hefesto_dualsense4unix.mods.manifesto import ler_manifesto

    nomes: set[str] = set()
    for mod_id in ler_registro(lugares.registro):
        nomes.add(mod_id)
        with contextlib.suppress(OSError, ValueError):
            nomes.add(ler_manifesto(lugares.codigo / mod_id).nome)
    return frozenset(nomes)


def o_que_os_lancadores_declaram(lugares: Any = None) -> OQueOsLancadoresDeclaram:
    global _DECLARADO
    from hefesto_dualsense4unix.mods.instalador import Lugares

    try:
        lg = lugares or Lugares.do_xdg()
        try:
            carimbo: object = (str(lg.registro), lg.registro.stat().st_mtime_ns, str(lg.codigo))
        except OSError:
            carimbo = (str(lg.registro), None, str(lg.codigo))
        if _DECLARADO is not None and _DECLARADO[0] == carimbo:
            return _DECLARADO[1]
        janelas: dict[str, None] = {}
        processos: dict[str, str] = {}
        assinaturas: dict[str, None] = {}
        for mod_id, bloco in _blocos_crus(lg):
            with contextlib.suppress(ValueError):
                janelas.update(dict.fromkeys(
                    j.casefold() for j in _agulhas(bloco, "janelas_do_programa")))
                for processo in _agulhas(bloco, "processos"):
                    processos.setdefault(processo.casefold(), mod_id)
                assinatura = bloco.get("assinatura")
                if isinstance(assinatura, str) and _ASSINATURA.match(assinatura):
                    assinaturas[assinatura] = None
        programas = {
            programa.casefold() for ext in lancadores_das_extensoes(lg)
            for programa in janelas_do_emulador(
                ext.bloco.atalhos, ext.bloco.comandos, ext.bloco.janelas)}
        declarado = OQueOsLancadoresDeclaram(
            frozenset(janelas), tuple(processos.items()), tuple(assinaturas),
            frozenset(programas), _nomes_das_extensoes(lg))
    except Exception:
        return _DECLARADO[1] if _DECLARADO is not None else _DO_PACOTE
    _DECLARADO = (carimbo, declarado)
    return declarado


RELOGIO_DO_DECLARADO_S = 5.0
_RELIDO_O_DECLARADO_EM = float("-inf")
_TRAVA_DO_DECLARADO = threading.Lock()


def _no_fio_do_laco() -> bool:
    import asyncio

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _reler_o_declarado() -> None:
    with contextlib.suppress(OSError, ValueError):
        o_que_os_lancadores_declaram()


def o_que_se_declarou() -> OQueOsLancadoresDeclaram:
    global _RELIDO_O_DECLARADO_EM
    if not _no_fio_do_laco():
        return o_que_os_lancadores_declaram()
    pronto = _DECLARADO
    agora = time.monotonic()
    with _TRAVA_DO_DECLARADO:
        pedir = agora - _RELIDO_O_DECLARADO_EM >= RELOGIO_DO_DECLARADO_S
        if pedir:
            _RELIDO_O_DECLARADO_EM = agora
    if pedir:
        threading.Thread(target=_reler_o_declarado, name="hefesto-o-declarado",
                         daemon=True).start()
    return pronto[1] if pronto is not None else _DO_PACOTE


def _o_que_o_pacote_declara() -> OQueOsLancadoresDeclaram:
    janelas: dict[str, None] = {}
    for _mod_id, bloco in _blocos_crus(None, so_de_fabrica=True):
        with contextlib.suppress(ValueError):
            janelas.update(dict.fromkeys(
                j.casefold() for j in _agulhas(bloco, "janelas_do_programa")))
    return OQueOsLancadoresDeclaram(frozenset(janelas))


_DO_PACOTE = _o_que_o_pacote_declara()
