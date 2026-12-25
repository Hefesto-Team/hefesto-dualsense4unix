from __future__ import annotations

import asyncio
import configparser
import contextlib
import functools
import os
import re
import shlex
import threading
import time
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from hefesto_dualsense4unix.integrations.quem_o_jogo_le import ESQUEMA_DE_LINK
from hefesto_dualsense4unix.integrations.steam_launch_options import (
    _PAR_ACF,
    _desescapar_acf,
    atalhos_das_contas,
    atalhos_de_fora,
    leitura_das_pastas_steamapps,
    pastas_steamapps,
)
from hefesto_dualsense4unix.profiles.steam_app import (
    e_janela_de_lancador,
    parece_endereco,
    steam_appid_de_texto,
)
from hefesto_dualsense4unix.utils.escrita_inteira import correr_fora_do_laco
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:  # pragma: no cover
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import JogoDoLancador

logger = get_logger(__name__)

PASTAS_DE_ATALHOS: tuple[str, ...] = (
    "~/.local/share/applications",
    "/usr/share/applications",
)


def pastas_de_atalhos() -> list[Path]:
    def real(caminho: Path) -> Path:
        try:
            return caminho.resolve()
        except OSError:  # pragma: no cover
            return caminho

    candidatos: list[Path] = []
    data_home = os.environ.get("XDG_DATA_HOME", "").strip()
    candidatos.append(
        Path(data_home).expanduser() / "applications"
        if data_home
        else Path("~/.local/share/applications").expanduser()
    )
    data_dirs = os.environ.get("XDG_DATA_DIRS", "").strip()
    for bruto in (data_dirs or "/usr/local/share:/usr/share").split(":"):
        limpo = bruto.strip()
        if limpo:
            candidatos.append(Path(limpo).expanduser() / "applications")
    candidatos.extend(Path(p).expanduser() for p in PASTAS_DE_ATALHOS)

    alvos: list[Path] = []
    vistos: set[Path] = set()
    for candidato in candidatos:
        if not candidato.is_dir():
            continue
        chave = real(candidato)
        if chave in vistos:
            continue
        vistos.add(chave)
        alvos.append(candidato)
    return alvos


_EXEC_RUNGAMEID_RE = re.compile(r"steam://rungameid/(\d+)", re.IGNORECASE)

CAMPO_DO_ATALHO_DO_HEFESTO = "X-Hefesto-Extensao"

_FERRAMENTA_RE = re.compile(
    r"^(?:Proton (?:Experimental|Hotfix|\d)"
    r"|Steam Linux Runtime\b"
    r"|Steamworks Common Redistributables$)",
)


@dataclass(frozen=True)
class JogoLocal:
    appid: str
    nome: str
    fonte: str
    lancador: str = ""
    chave: str = ""
    jogo: str = ""
    titulo: str = ""
    janelas: tuple[str, ...] = ()
    programa: bool = False

    @property
    def rotulo(self) -> str:
        if self.lancador:
            return f"{self.nome} ({self.lancador})"
        return f"{self.nome} (appid {self.appid})"

    @property
    def valor(self) -> str:
        return self.chave or self.appid

    @property
    def forma(self) -> str:
        return "janela" if self.chave else "steam_game"


def e_ferramenta_da_steam(nome: str) -> bool:
    return _FERRAMENTA_RE.match(nome.strip()) is not None


def chave_de_busca(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto)
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return sem_acento.casefold().strip()


def _campos_do_acf(texto: str) -> dict[str, str]:
    campos: dict[str, str] = {}
    for linha in texto.splitlines():
        par = _PAR_ACF.match(linha)
        if par is None:
            continue
        chave = par.group("chave").lower()
        if chave in {"appid", "name"} and chave not in campos:
            campos[chave] = _desescapar_acf(par.group("valor")).strip()
    return campos


def jogos_da_biblioteca_steam(home: Path | None = None) -> list[JogoLocal]:
    vistas: set[Path] = set()
    achados: dict[str, JogoLocal] = {}
    for pasta in pastas_steamapps(home):
        real = pasta
        with contextlib.suppress(OSError):
            real = pasta.resolve()
        if real in vistas:
            continue
        vistas.add(real)
        try:
            manifests = sorted(real.glob("appmanifest_*.acf"))
        except OSError:
            continue
        for manifesto in manifests:
            try:
                texto = manifesto.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            campos = _campos_do_acf(texto)
            appid = campos.get("appid", "")
            nome = campos.get("name", "")
            if not appid.isdigit() or not nome:
                continue
            if e_ferramenta_da_steam(nome):
                continue
            achados.setdefault(appid, JogoLocal(appid=appid, nome=nome, fonte="steam"))
    for atalho in atalhos_de_fora(home):
        if atalho.nome.strip():
            achados.setdefault(
                atalho.appid, JogoLocal(appid=atalho.appid, nome=atalho.nome.strip(), fonte="steam")
            )
    return list(achados.values())


_MANIFESTO_DA_STEAM_RE = re.compile(r"^appmanifest_(\d+)\.acf$")


def appids_instalados_na_steam(home: Path | None = None) -> frozenset[str] | None:
    pastas, alcancadas = leitura_das_pastas_steamapps(home)
    if not alcancadas:
        return None
    appids: set[str] = set()
    for pasta in pastas:
        try:
            nomes = os.listdir(pasta)
        except OSError:
            return None
        for nome in nomes:
            achado = _MANIFESTO_DA_STEAM_RE.match(nome)
            if achado is not None:
                appids.add(achado.group(1))
    return frozenset(appids) if pastas else None


class OsManifestosDaPasta:
    def __init__(self) -> None:
        self._nomes: set[str] = set()

    def acertar(self, nomes: Iterable[str]) -> None:
        self._nomes = set(nomes)

    def __call__(self, nome: str, mascara: int) -> bool:
        from hefesto_dualsense4unix.core import o_dono_do_evento as _ode

        if mascara & _ode.IN_ISDIR:
            return False
        if _MANIFESTO_DA_STEAM_RE.match(nome) is None:
            return not nome.startswith("appmanifest_")
        if mascara & (_ode.IN_CREATE | _ode.IN_MOVED_TO):
            novo = nome not in self._nomes
            self._nomes.add(nome)
            return novo
        if mascara & (_ode.IN_DELETE | _ode.IN_MOVED_FROM):
            saiu = nome in self._nomes
            self._nomes.discard(nome)
            return saiu
        return False


_FILTROS_DOS_MANIFESTOS: dict[str, OsManifestosDaPasta] = {}


def filtro_dos_manifestos(pasta: str) -> OsManifestosDaPasta:
    return _FILTROS_DOS_MANIFESTOS.setdefault(os.path.normpath(pasta), OsManifestosDaPasta())


def _mtime(caminho: Path) -> tuple[str, int]:
    try:
        return (str(caminho), os.stat(caminho).st_mtime_ns)
    except OSError:
        return (str(caminho), -1)


def assinatura_da_biblioteca(home: Path | None = None) -> tuple[tuple[str, object], ...]:
    linhas: list[tuple[str, object]] = []
    for pasta in pastas_steamapps(home):
        try:
            nomes: object = frozenset(
                n for n in os.listdir(pasta) if _MANIFESTO_DA_STEAM_RE.match(n))
        except OSError:
            nomes = -1
        if isinstance(nomes, frozenset):
            filtro_dos_manifestos(str(pasta)).acertar(nomes)
        linhas.append((str(pasta), nomes))
    linhas.extend(_mtime(atalho) for atalho in atalhos_das_contas(home))
    return tuple(linhas)


def _linhas_do_desktop(texto: str) -> list[str]:
    return [linha.removesuffix("\r") for linha in texto.split("\n")]


def _nome_do_desktop(texto: str) -> str:
    for linha in _linhas_do_desktop(texto):
        crua = linha.strip()
        if crua.startswith("Name="):
            return crua[len("Name=") :].strip()
    return ""


_CATEGORIAS_DE_LANCADOR = frozenset({"PackageManager", "Emulator"})

_NAO_E_JOGO = frozenset({"TerminalEmulator"})


def _campo_do_desktop(texto: str, campo: str) -> str:
    alvo = f"{campo}="
    for linha in _linhas_do_desktop(texto):
        crua = linha.strip()
        if crua.startswith(alvo):
            return crua[len(alvo):].strip()
    return ""


def _categorias(texto: str) -> frozenset[str]:
    cru = _campo_do_desktop(texto, "Categories")
    return frozenset(p.strip() for p in cru.split(";") if p.strip())


def e_lancador_de_jogos(texto: str) -> bool:
    cats = _categorias(texto)
    if cats & _NAO_E_JOGO:
        return False
    if "Game" not in cats:
        return False
    if _campo_do_desktop(texto, "NoDisplay").lower() == "true":
        return False
    return bool(cats & _CATEGORIAS_DE_LANCADOR)


_ATALHOS_LIDOS: tuple[object, dict[Path, str | None]] | None = None
_TRAVA_DOS_ATALHOS = threading.Lock()


def _atalhos_de_jogo(pastas: Sequence[Path] | None) -> tuple[list[tuple[Path, str]], bool]:
    global _ATALHOS_LIDOS
    alvos = list(pastas) if pastas is not None else pastas_de_atalhos()
    with _TRAVA_DOS_ATALHOS:
        assinatura = assinatura_dos_atalhos(alvos)
        lida = True
        if _ATALHOS_LIDOS is not None and _ATALHOS_LIDOS[0] == assinatura:
            textos = _ATALHOS_LIDOS[1]
        else:
            textos = {}
            for pasta in alvos:
                try:
                    nomes = sorted(n for n in os.listdir(pasta) if n.endswith(".desktop"))
                except FileNotFoundError:
                    continue
                except OSError:
                    lida = False
                    continue
                textos.update((pasta / nome, None) for nome in nomes)
            _ATALHOS_LIDOS = (assinatura, textos) if lida else None
        for arquivo in [a for a, texto in textos.items() if texto is None]:
            try:
                texto = arquivo.read_text(encoding="utf-8", errors="replace")
            except OSError:
                lida = False
                continue
            baixo = texto.casefold()
            textos[arquivo] = texto if "game" in baixo or "x-steamappid=" in baixo else ""
        return [(a, texto) for a, texto in textos.items() if texto], lida


def lancadores_por_conteudo(
    pastas: Sequence[Path] | None = None,
) -> dict[str, str]:
    achados: dict[str, str] = {}
    for pasta in (pastas if pastas is not None else pastas_de_atalhos()):
        try:
            arquivos = sorted(pasta.glob("*.desktop"))
        except OSError:  # pragma: no cover
            continue
        for arq in arquivos:
            if arq.stem in achados:
                continue
            try:
                texto = arq.read_text(encoding="utf-8", errors="replace")
            except OSError:  # pragma: no cover
                continue
            if e_lancador_de_jogos(texto):
                achados[arq.stem] = _nome_do_desktop(texto) or arq.stem
    return achados


def jogos_dos_atalhos_desktop(
    pastas: Sequence[Path] | None = None,
) -> list[JogoLocal]:
    achados: dict[str, JogoLocal] = {}
    for _arquivo, texto in _atalhos_de_jogo(pastas)[0]:
        if _campo_do_desktop(texto, "NoDisplay") == "true":
            continue
        achado = (_EXEC_RUNGAMEID_RE.search(_campo_do_desktop(texto, "Exec"))
                  or _EXEC_RUNGAMEID_RE.search(_campo_do_desktop(texto, "URL")))
        appid = achado.group(1) if achado is not None else ""
        if not appid:
            for linha in _linhas_do_desktop(texto):
                if linha.strip().startswith("X-SteamAppId="):
                    appid = linha.split("=", 1)[1].strip()
                    break
        if not appid.isdigit():
            continue
        nome = _nome_do_desktop(texto)
        if not nome:
            continue
        achados.setdefault(
            appid, JogoLocal(appid=appid, nome=nome, fonte="desktop")
        )
    return list(achados.values())


def catalogo_de_jogos(
    home: Path | None = None,
    pastas_de_atalhos: Sequence[Path] | None = None,
) -> list[JogoLocal]:
    por_appid: dict[str, JogoLocal] = {}
    for jogo in jogos_da_biblioteca_steam(home):
        por_appid.setdefault(jogo.appid, jogo)
    for jogo in jogos_dos_atalhos_desktop(pastas_de_atalhos):
        por_appid.setdefault(jogo.appid, jogo)
    return sorted(por_appid.values(), key=lambda j: (chave_de_busca(j.nome), j.appid))


@dataclass(frozen=True)
class LeituraDosJogos:
    jogos: list[JogoLocal]
    lida: bool
    lancadores: frozenset[str] = frozenset()


def jogo_local_do_lancador(lancador: str, jogo: JogoDoLancador) -> JogoLocal | None:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import chave_de_jogo_do

    classe = jogo.classe_de_janela
    if not classe and not chave_de_jogo_do(jogo):
        return None
    return JogoLocal(
        appid="", nome=jogo.nome, fonte=lancador.casefold(), lancador=lancador, chave=classe,
        jogo=chave_de_jogo_do(jogo), titulo="" if classe else jogo.titulo_do_jogo,
        janelas=() if classe else jogo.janelas_do_emulador)


def _leitura_dos_lancadores(lar: Path | None) -> LeituraDosJogos:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import (
        leitura_das_chaves_de_janela,
    )

    lidos, lida = leitura_das_chaves_de_janela(lar)
    achados: dict[str, JogoLocal] = {}
    for lancador, jogo in lidos:
        local = jogo_local_do_lancador(lancador, jogo)
        if local is not None:
            achados.setdefault(local.chave.casefold() or local.jogo, local)
    return LeituraDosJogos(
        sorted(achados.values(), key=lambda j: (chave_de_busca(j.nome), j.chave, j.jogo)), lida)


_CATEGORIA_QUE_NAO_E_JOGO = "packagemanager"
_CATEGORIA_DE_EMULADOR = "emulator"


LANCADOR_DIRETO = "Instalado aqui"


_CATEGORIAS_DE_FERRAMENTA = frozenset(
    {"utility", "network", "filetransfer", "system", "settings", "development"}
)

_PROGRAMAS_QUE_ABREM_OUTRO = frozenset(
    {"xdg-open", "gio", "gtk-launch", "kde-open", "kde-open5"}
)

_PROGRAMAS_DE_LOJA = frozenset({"legendary", "gogdl"})

_ENDERECO_COM_ESQUEMA = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]+:")


def _e_atalho_para_outro_programa(comando: str) -> bool:
    try:
        partes = shlex.split(comando)
    except ValueError:
        return False
    if not partes:
        return False
    programas = {parte.rsplit("/", 1)[-1].casefold() for parte in partes}
    if programas & (_PROGRAMAS_QUE_ABREM_OUTRO | _PROGRAMAS_DE_LOJA) or any(
            e_janela_de_lancador(p) for p in programas):
        return True
    return any(_ENDERECO_COM_ESQUEMA.match(parte) for parte in partes[1:])


def _chave_do_atalho_sem_classe(
    arquivo: Path, texto: str, categorias: frozenset[str], comando: str
) -> str:
    if categorias & _CATEGORIAS_DE_FERRAMENTA:
        return ""
    if e_lancador_de_jogos(texto):
        return ""
    if _e_atalho_para_outro_programa(comando):
        return ""
    return arquivo.stem.strip()


def _e_atalho_de_lancador(arquivo: Path, categorias: set[str], classe: str) -> bool:
    return (
        _CATEGORIA_QUE_NAO_E_JOGO in categorias
        or any(e_janela_de_lancador(nome) for nome in (classe, arquivo.stem))
    )


def _jogos_conhecidos(
    lar: Path | None, jogos: Sequence[JogoLocal]
) -> tuple[frozenset[str], bool]:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import nomes_da_ultima_leitura

    de_fora = {atalho.appid for atalho in atalhos_de_fora(lar)}
    da_steam = [j.nome for j in jogos_da_biblioteca_steam(lar) if j.appid not in de_fora]
    nomes = (*da_steam, *nomes_da_ultima_leitura(lar), *(j.nome for j in jogos))
    return (
        frozenset({chave_de_busca(nome) for nome in nomes}
                  | {j.chave.casefold() for j in jogos}) - {""},
        leitura_das_pastas_steamapps(lar)[1],
    )


def _leitura_dos_atalhos(
    pastas: Sequence[Path] | None, lar: Path | None = None, jogos: Sequence[JogoLocal] = ()
) -> LeituraDosJogos:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import o_que_se_declarou

    achados: dict[str, JogoLocal] = {}
    declarado = o_que_se_declarou()
    lancadores = set(declarado.programas)
    conhecidos = functools.cache(lambda: _jogos_conhecidos(lar, jogos))
    das_extensoes = {chave_de_busca(nome) for nome in declarado.nomes}
    lidos, lida = _atalhos_de_jogo(pastas)
    for arquivo, texto in lidos:
        cfg = configparser.ConfigParser(strict=False, interpolation=None)
        try:
            cfg.read_string(texto)
        except configparser.Error:
            continue
        if not cfg.has_section("Desktop Entry"):
            continue
        entrada = cfg["Desktop Entry"]
        if entrada.get("NoDisplay", "").strip().casefold() == "true":
            continue
        if entrada.get(CAMPO_DO_ATALHO_DO_HEFESTO, "").strip():
            continue
        classe = entrada.get("StartupWMClass", "").strip()
        categorias = {c.strip().casefold()
                      for c in entrada.get("Categories", "").split(";")}
        if "game" not in categorias:
            continue
        nome = _nome_do_desktop(texto)
        chaves = {(classe or arquivo.stem.strip()).casefold(), chave_de_busca(nome)} - {""}
        if _e_atalho_de_lancador(arquivo, categorias, classe):
            lancadores |= chaves
            continue
        dele = chaves | {arquivo.stem.strip().casefold()}
        programa = _CATEGORIA_DE_EMULADOR in categorias or bool(dele & declarado.programas)
        if ESQUEMA_DE_LINK in entrada.get("MimeType", "") or (
                not programa and dele & das_extensoes):
            sabidos, alcancou = conhecidos()
            if not dele & sabidos:
                lida = lida and alcancou
                lancadores |= chaves
                continue
        if programa:
            lancadores |= chaves
        if not classe:
            classe = _chave_do_atalho_sem_classe(
                arquivo, texto, frozenset(categorias),
                entrada.get("Exec", ""))
        if not classe:
            continue
        if steam_appid_de_texto(classe) is not None:
            continue
        if not nome:
            continue
        achados.setdefault(classe.casefold(), JogoLocal(
            appid="", nome=nome, fonte="desktop",
            lancador=LANCADOR_DIRETO, chave=classe, programa=programa))
    return LeituraDosJogos(
        sorted(achados.values(), key=lambda j: (chave_de_busca(j.nome), j.chave)), lida,
        frozenset(lancadores))


def jogos_com_janela(
    lar: Path | None = None,
    pastas: Sequence[Path] | None = None,
) -> list[JogoLocal]:
    return leitura_das_janelas(lar, pastas).jogos


def leitura_das_janelas(
    lar: Path | None = None,
    pastas: Sequence[Path] | None = None,
) -> LeituraDosJogos:
    lancadores = _leitura_dos_lancadores(lar)
    atalhos = _leitura_dos_atalhos(pastas, lar, lancadores.jogos)
    jogos = list(lancadores.jogos)
    vistos = {j.chave.casefold() for j in jogos}
    jogos += [j for j in atalhos.jogos if j.chave.casefold() not in vistos]
    return LeituraDosJogos(
        sorted(jogos, key=lambda j: (chave_de_busca(j.nome), j.chave)),
        lancadores.lida and atalhos.lida, atalhos.lancadores - vistos)


def jogo_da_janela(
    classe: str | None,
    jogos: Iterable[JogoLocal],
) -> JogoLocal | None:
    alvo = (classe or "").strip().casefold()
    if not alvo or alvo == "unknown":
        return None
    for jogo in jogos:
        if jogo.chave and jogo.chave.casefold() == alvo:
            return jogo
    return None


_NOMES_DAS_JANELAS: tuple[object, list[JogoLocal], dict[str, str]] | None = None

RELOGIO_DO_CADERNO_S = 5.0
TETO_DA_RELEITURA_S = 10.0
FIO_DA_RELEITURA = "hefesto-caderno-das-janelas"

_TRAVA_DA_RELEITURA = threading.Lock()
_relendo = False
_relido_em = float("-inf")
_assinatura_que_estourou: object = None


def assinatura_das_janelas(
    lar: Path | None = None,
    pastas: Sequence[Path] | None = None,
) -> tuple[object, ...]:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import (
        assinatura_das_bibliotecas,
    )

    return (assinatura_das_bibliotecas(lar), *assinatura_dos_atalhos(pastas))


def assinatura_dos_atalhos(pastas: Sequence[Path] | None = None) -> tuple[tuple[str, int], ...]:
    alvos = list(pastas) if pastas is not None else pastas_de_atalhos()
    return tuple(_mtime(pasta) for pasta in alvos)


def _publicar_o_caderno(assinatura: object, jogos: list[JogoLocal]) -> tuple[
    list[JogoLocal], dict[str, str]
]:
    global _NOMES_DAS_JANELAS
    nomes = {j.chave.casefold(): j.nome for j in jogos if j.chave}
    for jogo in jogos:
        numero = steam_appid_de_texto(jogo.chave)
        if numero is not None:
            nomes.setdefault(str(numero), jogo.nome)
    _NOMES_DAS_JANELAS = (assinatura, jogos, nomes)
    return jogos, nomes


def _reler_o_caderno(
    lar: Path | None,
    pastas: Sequence[Path] | None,
) -> tuple[list[JogoLocal], dict[str, str]]:
    global _relido_em
    _relido_em = time.monotonic()
    try:
        assinatura = assinatura_das_janelas(lar, pastas)
        if _NOMES_DAS_JANELAS is not None and _NOMES_DAS_JANELAS[0] == assinatura:
            return _NOMES_DAS_JANELAS[1], _NOMES_DAS_JANELAS[2]
        jogos = list(jogos_com_janela(lar, pastas))
    except Exception:  # pragma: no cover
        return [], {}
    return _publicar_o_caderno(assinatura, jogos)


def _reler_em_fundo() -> None:
    global _assinatura_que_estourou, _relendo
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import teto_conjunto

    try:
        assinatura = assinatura_das_janelas()
        pronto = _NOMES_DAS_JANELAS
        if (pronto is None or pronto[0] != assinatura) and assinatura != _assinatura_que_estourou:
            with teto_conjunto(TETO_DA_RELEITURA_S) as teto:
                jogos = list(jogos_com_janela())
            if teto.estourou and pronto is not None:
                _assinatura_que_estourou = assinatura
            else:
                _publicar_o_caderno(assinatura, jogos)
    except Exception as exc:
        logger.warning("caderno_das_janelas_nao_releu", err=str(exc))
    finally:
        _relendo = False


def _pedir_a_releitura() -> None:
    global _relendo, _relido_em
    agora = time.monotonic()
    if agora - _relido_em < RELOGIO_DO_CADERNO_S:
        return
    with _TRAVA_DA_RELEITURA:
        if _relendo or agora - _relido_em < RELOGIO_DO_CADERNO_S:
            return
        _relendo, _relido_em = True, agora
    fio = threading.Thread(target=_reler_em_fundo, name=FIO_DA_RELEITURA, daemon=True)
    if not correr_fora_do_laco(fio.start):
        fio.start()


def _no_laco_asyncio() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _caderno_das_janelas(
    lar: Path | None,
    pastas: Sequence[Path] | None,
) -> tuple[list[JogoLocal], dict[str, str]]:
    if lar is not None or pastas is not None:
        return _reler_o_caderno(lar, pastas)
    if _NOMES_DAS_JANELAS is None and not _no_laco_asyncio():
        return _reler_o_caderno(None, None)
    return _caderno_pronto()


def _caderno_pronto() -> tuple[list[JogoLocal], dict[str, str]]:
    pronto = _NOMES_DAS_JANELAS
    _pedir_a_releitura()
    return ([], {}) if pronto is None else (pronto[1], pronto[2])


def nomes_das_janelas(
    lar: Path | None = None,
    pastas: Sequence[Path] | None = None,
) -> dict[str, str]:
    return _caderno_das_janelas(lar, pastas)[1]


def jogos_de_janela(
    lar: Path | None = None,
    pastas: Sequence[Path] | None = None,
) -> list[JogoLocal]:
    return [j for j in _caderno_das_janelas(lar, pastas)[0] if j.chave]


def jogos_com_regra(
    lar: Path | None = None,
    pastas: Sequence[Path] | None = None,
) -> list[JogoLocal]:
    return _caderno_das_janelas(lar, pastas)[0]


def jogos_de_janela_prontos() -> list[JogoLocal]:
    return _caderno_pronto()[0]


def ofertas_do_campo_do_jogo(
    da_steam: Iterable[JogoLocal],
    dos_lancadores: Iterable[JogoLocal],
) -> list[JogoLocal]:
    jogos = list(da_steam)
    vistos = {chave_de_busca(j.nome) for j in jogos}
    jogos += [j for j in dos_lancadores
              if chave_de_busca(j.nome) not in vistos]
    return sorted(jogos, key=lambda j: (chave_de_busca(j.nome), j.valor))


def nomes_por_appid(jogos: Iterable[JogoLocal]) -> dict[str, str]:
    return {jogo.appid: jogo.nome for jogo in jogos}


MSG_NAO_RECONHECI = "Não reconheci este endereço."

MSG_FORA_DA_MAQUINA = "Não instalado aqui (o número vale)."


def frase_do_campo_do_jogo(
    texto: str | None,
    nomes: Mapping[str, str],
    chaves: Mapping[str, str] | None = None,
) -> tuple[str, bool] | None:
    if not isinstance(texto, str) or not texto.strip():
        return None
    do_lancador = (chaves or {}).get(texto.strip().casefold())
    appid = steam_appid_de_texto(texto)
    if appid is not None:
        nome = nomes.get(str(appid))
        if nome:
            return (nome, False)
        if do_lancador:
            return (do_lancador, False)
        return (MSG_FORA_DA_MAQUINA, False)
    if do_lancador:
        return (do_lancador, False)
    if parece_endereco(texto):
        return (MSG_NAO_RECONHECI, True)
    return None


__all__ = [
    "FIO_DA_RELEITURA",
    "LANCADOR_DIRETO",
    "MSG_FORA_DA_MAQUINA",
    "MSG_NAO_RECONHECI",
    "PASTAS_DE_ATALHOS",
    "RELOGIO_DO_CADERNO_S",
    "TETO_DA_RELEITURA_S",
    "JogoLocal",
    "LeituraDosJogos",
    "OsManifestosDaPasta",
    "appids_instalados_na_steam",
    "assinatura_da_biblioteca",
    "assinatura_das_janelas",
    "assinatura_dos_atalhos",
    "catalogo_de_jogos",
    "chave_de_busca",
    "e_ferramenta_da_steam",
    "filtro_dos_manifestos",
    "frase_do_campo_do_jogo",
    "jogo_da_janela",
    "jogo_local_do_lancador",
    "jogos_com_janela",
    "jogos_com_regra",
    "jogos_da_biblioteca_steam",
    "jogos_de_janela",
    "jogos_de_janela_prontos",
    "jogos_dos_atalhos_desktop",
    "leitura_das_janelas",
    "nomes_das_janelas",
    "nomes_por_appid",
    "ofertas_do_campo_do_jogo",
    "pastas_de_atalhos",
]
