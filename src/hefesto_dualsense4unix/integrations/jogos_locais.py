"""Os jogos que JÁ ESTÃO nesta máquina, para o campo "Nome do jogo:"."""
from __future__ import annotations

import asyncio
import configparser
import contextlib
import os
import re
import shlex
import threading
import time
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from hefesto_dualsense4unix.integrations.steam_launch_options import (
    _PAR_ACF,
    _desescapar_acf,
    atalhos_das_contas,
    atalhos_de_fora,
    leitura_das_pastas_steamapps,
    pastas_steamapps,
)
from hefesto_dualsense4unix.profiles.steam_app import (
    JANELAS_DE_LANCADOR,
    parece_endereco,
    steam_appid_de_texto,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

PASTAS_DE_ATALHOS: tuple[str, ...] = (
    "~/.local/share/applications",
    "/usr/share/applications",
)


def pastas_de_atalhos() -> list[Path]:
    """Os diretórios de `.desktop` DESTA máquina, na ordem da spec XDG."""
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
    """Um jogo achado no disco: o número, o nome e de onde veio o nome."""

    appid: str
    nome: str
    fonte: str
    lancador: str = ""
    chave: str = ""

    @property
    def rotulo(self) -> str:
        """Como ele aparece na lista da completação: nome e endereço juntos."""
        if self.lancador:
            return f"{self.nome} ({self.lancador})"
        return f"{self.nome} (appid {self.appid})"

    @property
    def valor(self) -> str:
        """O que o CAMPO grava quando o usuário escolhe esta linha."""
        return self.chave or self.appid

    @property
    def forma(self) -> str:
        """A chave de `simple_match.from_simple_choice` para esta linha.

        ``"steam_game"`` guarda ``steam_app_<id>``; ``"janela"`` guarda a
        `wm_class` crua — a sexta forma, nascida na ONDA5-10-01 para o jogo de
        fora da Steam. **São o MESMO campo do perfil** (`window_class`), que é
        o que o critério de pronto desta sprint exige: *"nunca um campo novo"*.
        """
        return "janela" if self.chave else "steam_game"


def e_ferramenta_da_steam(nome: str) -> bool:
    """O `.acf` é de infraestrutura (Proton, runtime, redistribuíveis)?"""
    return _FERRAMENTA_RE.match(nome.strip()) is not None


def chave_de_busca(texto: str) -> str:
    """Texto achatado para comparar: sem acento, sem caixa, sem espaço em volta."""
    decomposto = unicodedata.normalize("NFD", texto)
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return sem_acento.casefold().strip()


def _campos_do_acf(texto: str) -> dict[str, str]:
    """Os pares `"chave" "valor"` de PRIMEIRO nível úteis aqui (appid, name)."""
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
    """Os jogos dos `appmanifest_*.acf` de toda biblioteca e os de fora adicionados à Steam."""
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
    """Os appids com `appmanifest_<N>.acf` em toda biblioteca, pelo NOME do arquivo.

    ``None`` diz que a biblioteca não se leu: nenhuma `steamapps` existe, alguma não se lista
    (o `glob` devolve vazio calado na pasta sem permissão; o `listdir` levanta), ou o
    `libraryfolders.vdf` não se lê ou lista uma biblioteca fora do disco. O manifesto que não
    se lê ainda conta como instalado.
    """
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
    """O filtro do dono do evento para UMA `steamapps`: conta o `appmanifest_<N>.acf` que entra
    ou sai e o `libraryfolders.vdf`. O temporário da Steam e o `rename` sobre um manifesto que já
    existia (a Steam regrava o manifesto a cada jogo aberto ou fechado) não contam."""

    def __init__(self) -> None:
        self._nomes: set[str] = set()

    def acertar(self, nomes: Iterable[str]) -> None:
        """Os manifestos que a pasta tem agora, lidos por quem calculou a assinatura."""
        self._nomes = set(nomes)

    def __call__(self, nome: str, mascara: int) -> bool:
        from hefesto_dualsense4unix.core import o_dono_do_evento as _ode

        if nome == "libraryfolders.vdf":
            return True
        if _MANIFESTO_DA_STEAM_RE.match(nome) is None:
            return False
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
    """O filtro único de cada `steamapps` (o dono do evento não soma o mesmo olhar duas vezes)."""
    return _FILTROS_DOS_MANIFESTOS.setdefault(os.path.normpath(pasta), OsManifestosDaPasta())


def _mtime(caminho: Path) -> tuple[str, int]:
    try:
        return (str(caminho), os.stat(caminho).st_mtime_ns)
    except OSError:
        return (str(caminho), -1)


def assinatura_da_biblioteca(home: Path | None = None) -> tuple[tuple[str, object], ...]:
    """Impressão BARATA da biblioteca da Steam: muda quando um jogo entra ou sai.

    De cada `steamapps`, o CONJUNTO dos nomes `appmanifest_<N>.acf` e o mtime do
    `libraryfolders.vdf`; de cada conta, o mtime do `shortcuts.vdf`, onde moram os jogos de fora.
    ``-1`` no que não existe. O mtime da pasta `steamapps` ficou de fora: a Steam regrava cada
    manifesto por temporário e `rename` a cada jogo aberto ou fechado, e a pasta mudava sem
    jogo nenhum entrar nem sair.
    """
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
        linhas.append(_mtime(pasta / "libraryfolders.vdf"))
    linhas.extend(_mtime(atalho) for atalho in atalhos_das_contas(home))
    return tuple(linhas)


def _linhas_do_desktop(texto: str) -> list[str]:
    """As linhas de um `.desktop`: o fim de linha é só o LF, e o CR do fim sai.

    O `splitlines` parte também em VT, FF, FS, GS, RS, NEL, U+2028 e U+2029, que a especificação
    não conhece: o título de um jogo com um deles abriria uma linha nova.
    """
    return [linha.removesuffix("\r") for linha in texto.split("\n")]


def _nome_do_desktop(texto: str) -> str:
    """O `Name=` do grupo `[Desktop Entry]`, sem as variantes de idioma."""
    for linha in _linhas_do_desktop(texto):
        crua = linha.strip()
        if crua.startswith("Name="):
            return crua[len("Name=") :].strip()
    return ""


_CATEGORIAS_DE_LANCADOR = frozenset({"PackageManager", "Emulator"})

_NAO_E_JOGO = frozenset({"TerminalEmulator"})


def _campo_do_desktop(texto: str, campo: str) -> str:
    """O valor de `campo=` no `.desktop`, sem as variantes de idioma."""
    alvo = f"{campo}="
    for linha in _linhas_do_desktop(texto):
        crua = linha.strip()
        if crua.startswith(alvo):
            return crua[len(alvo):].strip()
    return ""


def _categorias(texto: str) -> frozenset[str]:
    """As `Categories` deste `.desktop`, como CONJUNTO de itens inteiros."""
    cru = _campo_do_desktop(texto, "Categories")
    return frozenset(p.strip() for p in cru.split(";") if p.strip())


def e_lancador_de_jogos(texto: str) -> bool:
    """Este `.desktop` se declara um lançador de jogos?"""
    cats = _categorias(texto)
    if cats & _NAO_E_JOGO:
        return False
    if "Game" not in cats:
        return False
    if _campo_do_desktop(texto, "NoDisplay").lower() == "true":
        return False
    return bool(cats & _CATEGORIAS_DE_LANCADOR)


def lancadores_por_conteudo(
    pastas: Sequence[Path] | None = None,
) -> dict[str, str]:
    """`{stem do .desktop: Name=}` de todo lançador de jogos DESTA máquina."""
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
    """Os jogos dos `.desktop` que apontam para `steam://rungameid/<id>` no `Exec=` ou no `URL=`
    (o mesmo endereço no `Name=` não conta), ou que declaram `X-SteamAppId=`."""
    alvos = list(pastas) if pastas is not None else pastas_de_atalhos()
    achados: dict[str, JogoLocal] = {}
    for pasta in alvos:
        try:
            arquivos = sorted(pasta.glob("*.desktop"))
        except OSError:
            continue
        for arquivo in arquivos:
            try:
                texto = arquivo.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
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
    """As duas fontes juntas, em ordem alfabética e sem appid repetido."""
    por_appid: dict[str, JogoLocal] = {}
    for jogo in jogos_da_biblioteca_steam(home):
        por_appid.setdefault(jogo.appid, jogo)
    for jogo in jogos_dos_atalhos_desktop(pastas_de_atalhos):
        por_appid.setdefault(jogo.appid, jogo)
    return sorted(por_appid.values(), key=lambda j: (chave_de_busca(j.nome), j.appid))


@dataclass(frozen=True)
class LeituraDosJogos:
    """Os jogos de uma origem e se a origem se leu inteira (``lida`` falso: algo tropeçou)."""

    jogos: list[JogoLocal]
    lida: bool


def _leitura_dos_lancadores(lar: Path | None) -> LeituraDosJogos:
    """A SEGUNDA ORIGEM — os jogos dos cinco lançadores que não são a Steam."""
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import (
        leitura_das_chaves_de_janela,
    )

    lidos, lida = leitura_das_chaves_de_janela(lar)
    achados: dict[str, JogoLocal] = {}
    for lancador, jogo in lidos:
        classe = jogo.classe_de_janela
        achados.setdefault(classe, JogoLocal(
            appid="", nome=jogo.nome, fonte=lancador.casefold(),
            lancador=lancador, chave=classe))
    return LeituraDosJogos(
        sorted(achados.values(), key=lambda j: (chave_de_busca(j.nome), j.chave)), lida)


_CATEGORIA_QUE_NAO_E_JOGO = "packagemanager"

_CLIENTES_DE_LOJA = frozenset({"rare"})


LANCADOR_DIRETO = "Instalado aqui"


_CATEGORIAS_DE_FERRAMENTA = frozenset(
    {"utility", "network", "filetransfer", "system", "settings", "development"}
)

_PROGRAMAS_QUE_ABREM_OUTRO = frozenset(
    {"xdg-open", "gio", "gtk-launch", "kde-open", "kde-open5"}
)

_LOJAS_SEM_CLASSE = JANELAS_DE_LANCADOR


_PROGRAMAS_DE_LOJA = _LOJAS_SEM_CLASSE | {"bottles-cli", "legendary", "gogdl"}

_ENDERECO_COM_ESQUEMA = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]+:")


def _e_atalho_para_outro_programa(comando: str) -> bool:
    """O `Exec=` só pede a OUTRO programa que abra o jogo (`xdg-open heroic://…`)?"""
    try:
        partes = shlex.split(comando)
    except ValueError:
        return False
    if not partes:
        return False
    programas = {parte.rsplit("/", 1)[-1].casefold() for parte in partes}
    if programas & (_PROGRAMAS_QUE_ABREM_OUTRO | _PROGRAMAS_DE_LOJA):
        return True
    return any(_ENDERECO_COM_ESQUEMA.match(parte) for parte in partes[1:])


def _chave_do_atalho_sem_classe(
    arquivo: Path, texto: str, categorias: frozenset[str], comando: str
) -> str:
    """A chave de janela de um jogo cujo `.desktop` NÃO traz `StartupWMClass`.

    É o **id do atalho** (o nome do arquivo sem `.desktop`): o que o compositor
    usa para casar a janela com o atalho quando o atalho não declara a classe, e
    a classe de janela é comparada sem distinguir maiúscula (`forja` casa a
    janela `FORJA`). Nunca é um nome inventado: é o que o atalho já se chama.

    Devolve `""` quando o atalho não é um jogo com janela própria: ferramenta
    (`Utility`…), lançador (`Emulator`/`PackageManager`, que têm a aba deles),
    cliente de loja ou um atalho que só manda OUTRO programa abrir o jogo.
    """
    if categorias & _CATEGORIAS_DE_FERRAMENTA:
        return ""
    if e_lancador_de_jogos(texto):
        return ""
    if _e_atalho_para_outro_programa(comando):
        return ""
    chave = arquivo.stem.strip()
    if chave.casefold() in _LOJAS_SEM_CLASSE or chave.casefold() in _CLIENTES_DE_LOJA:
        return ""
    return chave


def _leitura_dos_atalhos(pastas: Sequence[Path] | None) -> LeituraDosJogos:
    """A TERCEIRA ORIGEM — o jogo que não é de lançador nenhum, pelo `.desktop`.

    O atalho que declara `StartupWMClass` entra com essa classe. O que não declara (o
    jogo nativo comum) entra com o id do atalho como chave
    (:func:`_chave_do_atalho_sem_classe`). O atalho que o Hefesto escreveu para o jogo de uma
    extensão (`CAMPO_DO_ATALHO_DO_HEFESTO`) não entra: o jogo já vem da segunda origem.
    """
    alvos = list(pastas) if pastas is not None else pastas_de_atalhos()
    achados: dict[str, JogoLocal] = {}
    lida = True
    for pasta in alvos:
        try:
            arquivos = sorted(pasta / nome for nome in os.listdir(pasta)
                              if nome.endswith(".desktop"))
        except FileNotFoundError:
            continue
        except OSError:
            lida = False
            continue
        for arquivo in arquivos:
            try:
                texto = arquivo.read_text(encoding="utf-8", errors="replace")
            except OSError:
                lida = False
                continue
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
            if not classe:
                classe = _chave_do_atalho_sem_classe(
                    arquivo, texto, frozenset(categorias),
                    entrada.get("Exec", ""))
            if not classe:
                continue
            if _CATEGORIA_QUE_NAO_E_JOGO in categorias:
                continue
            if classe.casefold() in _CLIENTES_DE_LOJA:
                continue
            if steam_appid_de_texto(classe) is not None:
                continue
            nome = _nome_do_desktop(texto)
            if not nome:
                continue
            achados.setdefault(classe.casefold(), JogoLocal(
                appid="", nome=nome, fonte="desktop",
                lancador=LANCADOR_DIRETO, chave=classe))
    return LeituraDosJogos(
        sorted(achados.values(), key=lambda j: (chave_de_busca(j.nome), j.chave)), lida)


def jogos_com_janela(
    lar: Path | None = None,
    pastas: Sequence[Path] | None = None,
) -> list[JogoLocal]:
    """**AS TRÊS ORIGENS DE FORA DA STEAM, numa lista só** — o motor da sprint."""
    return leitura_das_janelas(lar, pastas).jogos


def leitura_das_janelas(
    lar: Path | None = None,
    pastas: Sequence[Path] | None = None,
) -> LeituraDosJogos:
    """Os jogos de :func:`jogos_com_janela` e se as três origens se leram inteiras."""
    lancadores = _leitura_dos_lancadores(lar)
    atalhos = _leitura_dos_atalhos(pastas)
    jogos = list(lancadores.jogos)
    vistos = {j.chave.casefold() for j in jogos}
    jogos += [j for j in atalhos.jogos if j.chave.casefold() not in vistos]
    return LeituraDosJogos(
        sorted(jogos, key=lambda j: (chave_de_busca(j.nome), j.chave)),
        lancadores.lida and atalhos.lida)


def jogo_da_janela(
    classe: str | None,
    jogos: Iterable[JogoLocal],
) -> JogoLocal | None:
    """**A FUNÇÃO QUE O «DETECTAR» PRECISAVA**: de uma `wm_class`, QUE JOGO É."""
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

_TRAVA_DA_RELEITURA = threading.Lock()
_relendo = False
_relido_em = float("-inf")
_assinatura_que_estourou: object = None


def assinatura_das_janelas(
    lar: Path | None = None,
    pastas: Sequence[Path] | None = None,
) -> tuple[object, ...]:
    """Impressão BARATA das três origens de fora da Steam — o freio do caderno."""
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import (
        assinatura_das_bibliotecas,
    )

    return (assinatura_das_bibliotecas(lar), *assinatura_dos_atalhos(pastas))


def assinatura_dos_atalhos(pastas: Sequence[Path] | None = None) -> tuple[tuple[str, int], ...]:
    """``(pasta, mtime_ns)`` de cada pasta de `.desktop`, ``-1`` na que não existe."""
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
    """A leitura das três origens neste fio, freada pela assinatura."""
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
    """A releitura do relógio lento, em fio próprio e com teto conjunto.

    Teto estourado deixa o caderno anterior valendo, e a mesma assinatura não tenta de novo.
    """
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
    """Dispara a releitura de fundo, no máximo uma por relógio. Não toca o disco."""
    global _relendo, _relido_em
    agora = time.monotonic()
    if agora - _relido_em < RELOGIO_DO_CADERNO_S:
        return
    with _TRAVA_DA_RELEITURA:
        if _relendo or agora - _relido_em < RELOGIO_DO_CADERNO_S:
            return
        _relendo, _relido_em = True, agora
    threading.Thread(
        target=_reler_em_fundo, name="hefesto-caderno-das-janelas", daemon=True
    ).start()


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
    """A LISTA e o índice do caderno; o último pronto, com a releitura no relógio lento de fundo.

    Lê neste fio só quem nomeia o lar ou chega antes do primeiro caderno, fora do laço do serviço.
    """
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
    """``{wm_class: nome}`` das três origens — **o que o RÓTULO consulta**."""
    return _caderno_das_janelas(lar, pastas)[1]


def jogos_de_janela(
    lar: Path | None = None,
    pastas: Sequence[Path] | None = None,
) -> list[JogoLocal]:
    """A MESMA leitura na forma de LISTA — o que o `<datalist>` oferece."""
    return _caderno_das_janelas(lar, pastas)[0]


def jogos_de_janela_prontos() -> list[JogoLocal]:
    """A LISTA do último caderno pronto, sem ler neste fio: o que o laço do serviço consulta."""
    return _caderno_pronto()[0]


def ofertas_do_campo_do_jogo(
    da_steam: Iterable[JogoLocal],
    dos_lancadores: Iterable[JogoLocal],
) -> list[JogoLocal]:
    """AS DUAS ORIGENS JUNTAS — o que o campo «Nome do Jogo» oferece."""
    jogos = list(da_steam)
    vistos = {chave_de_busca(j.nome) for j in jogos}
    jogos += [j for j in dos_lancadores
              if chave_de_busca(j.nome) not in vistos]
    return sorted(jogos, key=lambda j: (chave_de_busca(j.nome), j.valor))


def nomes_por_appid(jogos: Iterable[JogoLocal]) -> dict[str, str]:
    """``{"9900010": "Jogo um"}`` — o que a frase da tela consulta."""
    return {jogo.appid: jogo.nome for jogo in jogos}


MSG_NAO_RECONHECI = "Não reconheci este endereço."

MSG_FORA_DA_MAQUINA = "Não instalado aqui (o número vale)."


def frase_do_campo_do_jogo(
    texto: str | None,
    nomes: Mapping[str, str],
    chaves: Mapping[str, str] | None = None,
) -> tuple[str, bool] | None:
    """O que fica ao lado do campo: ``(frase, é_alerta)``, ou ``None`` p/ esconder."""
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
    "jogos_com_janela",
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
