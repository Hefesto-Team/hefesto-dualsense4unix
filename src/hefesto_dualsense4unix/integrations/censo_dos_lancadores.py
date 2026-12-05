"""O censo dos lançadores que NÃO são a Steam — LANCADORES-ZERO-01, 09/09/2026."""
from __future__ import annotations

import contextlib
import contextvars
import fnmatch
import json
import os
import re
import selectors
import shlex
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, NamedTuple, cast

from hefesto_dualsense4unix.integrations.identidade_de_janela import (
    umu_por_chave_do_heroic,
)
from hefesto_dualsense4unix.integrations.steam_launch_options import (
    _pasta_dos_processos,
    e_deste_lar,
)
from hefesto_dualsense4unix.utils.arquivo_de_terceiro import escrever as escrever_de_terceiro

NUNCA_ABERTO = "nunca_aberto"
LIDO = "lido"
ILEGIVEL = "ilegivel"

SEM_BIBLIOTECA = "sem_biblioteca"

FRASE_NUNCA_ABERTO = "Abra {nome} uma vez e o Hefesto lê a biblioteca."


@dataclass(frozen=True)
class JogoDoLancador:
    """Um jogo na biblioteca de um lançador que não é a Steam."""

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

    @property
    def classe_de_janela(self) -> str:
        """A `wm_class` que este jogo vai anunciar — ou ``""`` quando não se sabe.

        **O CORPO MUDOU DE CASA EM 21/09/2026, E A DERIVAÇÃO CAIU JUNTO.** Quem
        responde é `integrations/identidade_de_janela.classe_de_janela`, e a
        razão inteira — com a medição que a derrubou — está escrita lá.

        O QUE ESTA PROPRIEDADE DIZIA, e por quê. A propriedade devolvia o basename do
        `install.executable`: `retail/gotg.exe` virava `gotg.exe`. A nota de
        11/09/2026 que morava aqui declarava que isso **nunca fora medido** —
        *"ninguém abriu Guardiões da Galáxia e leu a classe da janela viva"* —
        e escrevia o degrau que fecharia, com as duas respostas possíveis:

            *"resposta `gotg.exe` → a derivação vira medição e esta nota sai;
            resposta qualquer outra (o Heroic embrulha o jogo num script, e a
            janela pode anunciar o wrapper) → o `executavel` **deixa de ser a
            chave**."*

        **EM 21/09/2026 O JOGO FOI ABERTO E A RESPOSTA FOI A SEGUNDA:**
        ``WM_CLASS = "steam_app_9900010"``. O Heroic lança por `umu`, que monta
        a pilha da Steam e exporta `SteamAppId`; o Proton batiza a janela por
        ele. O `executavel` deixou de ser a chave no mesmo minuto.

        **O ESTRAGO ESTAVA MEDIDO NO PERFIL DO USUÁRIO:**
        ``window_class: ["gotg.exe"]`` é uma regra que nunca casa — nenhum
        perfil ativava, nenhuma feature chegava ao jogo, e a queixa de uso foi a
        leitura certa: *"o Hefesto não é identificado e não funciona lá"*.

        O QUE CONTINUA VALENDO da nota antiga: o emulador é **UM processo para
        todas as ROMs**, então a janela é a do emulador e não a do jogo. Sem
        `umu_id`, appid nem a ``janela`` da extensão, o jogo cai no «não sei», e
        quem chama não oferece a linha.
        """
        from hefesto_dualsense4unix.integrations.identidade_de_janela import (
            classe_de_janela,
        )

        if self.janela:
            return self.janela
        return classe_de_janela(
            umu_id=self.umu_id, appid_da_steam=self.appid_da_steam,
            executavel=self.executavel)

    @property
    def e_acessorio(self) -> bool:
        """Isto é conteúdo adicional, e não um jogo?"""
        return self.dlc


@dataclass(frozen=True)
class BibliotecaDoLancador:
    """O que se sabe da biblioteca de UM lançador."""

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
        """A linha que o cartão imprime debaixo do selo."""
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
    """Onde o censo procura: o lar, as duas pastas do XDG dele e a raiz do Flatpak."""

    lar: Path
    config: Path
    dados: Path
    raiz_sistema: Path | None = None


def _do_ambiente(variavel: str) -> Path | None:
    """A pasta desta variável do XDG, quando o ambiente a dá absoluta."""
    valor = os.environ.get(variavel, "").strip()
    return Path(valor) if os.path.isabs(valor) else None


def _onde(lar: Path | None = None, xdg_config: Path | None = None,
          xdg_data: Path | None = None, raiz_sistema: Path | None = None) -> _Onde:
    """O :class:`_Onde` de quem chama: o lar de verdade com o XDG do ambiente,"""
    if lar is None:
        lar = Path.home()
        xdg_config = xdg_config or _do_ambiente("XDG_CONFIG_HOME")
        xdg_data = xdg_data or _do_ambiente("XDG_DATA_HOME")
    return _Onde(lar, xdg_config or lar / ".config", xdg_data or lar / ".local/share",
                 raiz_sistema)


def _casas(lancador: str, onde: _Onde) -> tuple[tuple[Path, Path], ...]:
    """``((config, dados), ...)`` deste lançador: o Flatpak primeiro, o nativo depois."""
    app_id, sub = _ONDE.get(lancador, ("", ""))
    if not sub:
        return ()
    caixa = onde.lar / ".var/app" / app_id
    return ((caixa / "config" / sub, caixa / "data" / sub),
            (onde.config / sub, onde.dados / sub))


def _pasta_da_casa(lancador: str, config: Path, dados: Path) -> Path | None:
    """A pasta de configuração numa casa, pela regra do lançador; ``None`` = não há."""
    if config.is_dir():
        return config
    if lancador in _CONFIG_CAI_NOS_DADOS and dados.is_dir():
        return dados
    return None


def _pastas_lidas(lancador: str, onde: _Onde) -> tuple[Path, ...]:
    """As pastas de configuração que o censo lê, pela regra das duas casas."""
    achadas = [(i, pasta) for i, (config, dados) in enumerate(_casas(lancador, onde))
               if (pasta := _pasta_da_casa(lancador, config, dados)) is not None]
    if len(achadas) < 2:
        return tuple(pasta for _, pasta in achadas)
    instalados = _instalacoes(lancador, onde)
    escolhidas = tuple(pasta for i, pasta in achadas if instalados[i])
    return escolhidas or (achadas[0][1],)


def _instalacoes(lancador: str, onde: _Onde) -> tuple[bool, bool]:
    """``(o Flatpak está instalado, o nativo está instalado)`` — e nunca levanta."""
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
    """``(atalhos, comandos)`` do programa nativo deste lançador."""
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
    """O comando nativo de cada lançador de fábrica."""
    return frozenset(c for f in DE_FABRICA for c in f.bloco.comandos)


CATEGORIAS_DE_LANCADOR = frozenset({"Game", "Emulator"})


def _primeiro_termo(linha: str) -> str:
    try:
        termos = shlex.split(linha)
    except ValueError:
        return ""
    return termos[0] if termos else ""


def executaveis_dos_atalhos_de_jogo(caminho: str) -> frozenset[Path]:
    """O arquivo real que o ``Exec`` de cada atalho ``.desktop`` de jogo ou emulador
    (``CATEGORIAS_DE_LANCADOR``) abre, achado no ``caminho``. O atalho que o Hefesto escreveu
    (``jogos_locais.CAMPO_DO_ATALHO_DO_HEFESTO``) não conta: ele não atesta o próprio comando."""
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
    """A pasta de `.desktop` que o Flatpak exporta (`…/flatpak/exports/share/applications`)."""
    partes = pasta.parts
    return any(partes[i:i + 2] == ("flatpak", "exports") for i in range(len(partes) - 1))


def _instalado_no_nativo(lancador: str, onde: _Onde) -> bool:
    """O programa nativo deste lançador está instalado nesta máquina?

    Como o procurador da aba Lançadores acha o programa: o `.desktop` numa pasta
    de atalhos (`jogos_locais.pastas_de_atalhos`, mais a `applications` do XDG
    deste lar), ou o comando no `PATH`. **A pasta de exports do Flatpak não
    conta:** o `net.lutris.Lutris.desktop` tem o mesmo nome nas duas
    instalações, e é a pasta que diz qual. **E o `PATH` sozinho não basta:** o
    censo também roda no serviço, com o `PATH` do systemd de usuário, e a
    distribuição põe o `lutris` e a `steam` em `/usr/games`; o `.desktop` é o
    que acha o nativo ali.
    """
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


def _pasta_de_config(lancador: str, lar: Path | None = None) -> Path | None:
    """A primeira pasta que o censo lê deste lançador (:func:`_pastas_lidas`);"""
    pastas = _pastas_lidas(lancador, _onde(lar))
    return pastas[0] if pastas else None


def pastas_lidas(lancador: str, lar: Path | None = None, *,
                 xdg_config: Path | None = None, xdg_data: Path | None = None,
                 raiz_sistema: Path | None = None) -> tuple[Path, ...]:
    """As pastas de configuração que o censo lê deste lançador — a regra das"""
    return _pastas_lidas(lancador, _onde(lar, xdg_config, xdg_data, raiz_sistema))


def pastas_que_existem(lancador: str, lar: Path | None = None, *,
                       xdg_config: Path | None = None,
                       xdg_data: Path | None = None) -> tuple[Path, ...]:
    """Toda pasta de configuração deste lançador que existe, instalado ou não."""
    return tuple(pasta for config, dados in _casas(lancador, _onde(lar, xdg_config, xdg_data))
                 if (pasta := _pasta_da_casa(lancador, config, dados)) is not None)


def _json(caminho: Path) -> object | None:
    """O JSON deste arquivo, ou `None` — e NUNCA levanta."""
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
    """``{chave: o que o registro diz do jogo}`` na forma que o Heroic grava;"""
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
    """``(os instalados desta loja, o registro da loja existe, erros)``."""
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
    """As TRÊS lojas do Heroic — Epic (legendary), GOG e Amazon (nile)."""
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
    """A chave de um item da biblioteca do Heroic (`app_name`, ou o `id` da Amazon)."""
    return str(item.get(ch_id) or item.get("app_name") or item.get("id") or "")


def _e_dlc_na_biblioteca(item: dict[str, object]) -> bool:
    """O item da biblioteca se declara acessório (`install.is_dlc`)."""
    instalacao = item.get("install")
    return isinstance(instalacao, dict) and bool(instalacao.get("is_dlc"))


_SERVICO_DA_STEAM = "steam"


@dataclass(frozen=True)
class ProtonEmUso:
    """Que versões de Proton os lançadores de fora da Steam usam, e o que não se conseguiu ler.

    O campo das versões traz os nomes como o lançador os grava (a pasta de
    ``compatibilitytools.d`` ou o nome da ferramenta). ``duvida`` lista o que existe e não se lê:
    com dúvida, quem decide apagar uma versão NÃO apaga (a pasta a mais custa disco; a que saiu a
    menos custa um jogo).
    """

    versoes: frozenset[str] = frozenset()
    duvida: tuple[str, ...] = ()


def _json_do_heroic(alvo: Path, duvida: list[str]) -> object:
    """O JSON de um arquivo do Heroic que EXISTE; ilegível conta como dúvida."""
    try:
        return cast("object", json.loads(alvo.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        duvida.append(str(alvo))
        return None


def _versoes_da_ferramenta(ferramenta: object) -> list[str]:
    """Do ``wineVersion`` do Heroic (``{bin, name, type}``): o nome e a pasta do ``bin``."""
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
    """``(versões, dúvidas)`` do Heroic desta pasta, no formato que ele grava (medido em 16/10).

    ``config.json`` traz o padrão em ``defaultSettings.wineVersion``; cada
    ``GamesConfig/<jogo>.json``
    traz o de um jogo em ``{<jogo>: {wineVersion: {bin, name, type}}}``.
    """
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


def programa_aberto(comandos: Sequence[str], proc: Path | None = None) -> bool:
    """Um processo deste lar roda um dos ``comandos`` (o nome do executável, pelo ``argv[0]``)?"""
    nomes = {Path(c).name.casefold() for c in comandos if c}
    proc = _pasta_dos_processos(proc)
    for pid in os.listdir(proc) if nomes else ():
        if not pid.isdigit():
            continue
        with contextlib.suppress(OSError):
            argv0 = (proc / pid / "cmdline").read_bytes().split(b"\0", 1)[0]
            if (Path(argv0.decode("utf-8", "replace")).name.casefold() in nomes
                    and e_deste_lar(int(pid), proc)):
                return True
    return False


def heroic_aberto(proc: Path | None = None) -> bool:
    """O Heroic está rodando? Ele regrava a configuração ao sair: aberto, nada se escreve."""
    return programa_aberto(("heroic", "heroic-games-launcher"), proc)


@dataclass(frozen=True)
class ForaDoPino:
    """Um jogo, ou o lançador inteiro (``jogo`` vazio), que o Proton fixado não alcança."""

    lancador: str
    jogo: str
    porque: str


PORQUE_PELO_WINE = "roda pelo Wine, e não pelo Proton"
PORQUE_HEROIC_ABERTO = "o Heroic está aberto: o Proton fixado entra quando ele fechar"
PORQUE_SEM_O_PINO = "o Proton fixado ainda não chegou onde este lançador o enxerga"
PORQUE_AINDA_NAO = "ainda em outra versão: o Proton fixado entra na próxima volta"
PORQUE_ILEGIVEL = "a configuração do jogo não se lê"
PORQUE_SEM_FIXADOR = "a extensão não diz como fixar o Proton dos jogos"
PORQUE_SEM_A_EXTENSAO = "sem a extensão ligada, o Hefesto não fixa o Proton dos jogos dele"


@dataclass(frozen=True)
class FixadoNoLancador:
    """O que a fixação do Proton fez num lançador: quantas escolhas trocou e o que ficou de fora."""

    reescritas: int = 0
    fora: tuple[ForaDoPino, ...] = ()


def e_da_caixa_do_flatpak(pasta: Path) -> bool:
    """A pasta mora na caixa de um Flatpak (``~/.var/app/<app id>/…``)?"""
    partes = pasta.parts
    return any(partes[i:i + 2] == (".var", "app") for i in range(len(partes) - 1))


def nativos_do_heroic(pasta: Path) -> frozenset[str]:
    """As chaves dos jogos que o Heroic instalou na versão Linux: eles não rodam por Proton."""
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
    """O título de cada jogo da biblioteca desta casa, pela chave; sem biblioteca, vazio."""
    try:
        return {jogo.chave: jogo.nome for jogo in _heroic(pasta).jogos}
    except OSError:
        return {}


def casas_do_heroic(lar: Path | None = None) -> tuple[tuple[Path, ...], tuple[ForaDoPino, ...]]:
    """Toda pasta do Heroic que existe; a que não se lê vira um ``fora`` dito, nunca exceção."""
    try:
        return pastas_que_existem("Heroic", lar), ()
    except OSError:
        return (), (ForaDoPino("heroic", "", PORQUE_ILEGIVEL),)


def fixar_o_heroic(pasta: Path, pino_dir: Path | None, *, escrever: bool = True,
                   aberto: Callable[[], bool] | None = None) -> FixadoNoLancador:
    """Aponta para ``pino_dir`` o padrão e todo jogo pelo Proton de UMA casa do Heroic (30/10/2026).

    ``pino_dir`` é o Proton fixado onde ESTA casa o enxerga (a do Flatpak só vê a própria caixa);
    ``None`` = ele ainda não chegou ali, e a casa inteira fica de fora, dita. O padrão
    (``defaultSettings.wineVersion``) vai ao pino mesmo vindo do Wine: é dele que o jogo instalado
    depois nasce. O jogo que já roda pelo Wine fica (trocar apagaria o prefixo dele) e é dito; o
    jogo nativo do Linux não conta. Com o Heroic aberto nada se escreve (ele regrava ao sair).
    ``escrever=False`` só diz o que está fora. Nunca levanta.
    """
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
    """Os jogos de uma biblioteca lida cujo ``proton`` não é o ``pino``, com o mesmo porquê."""
    alvo = pino.casefold()
    return tuple(ForaDoPino(chave, j.nome, porque) for j in jogos
                 if j.proton and alvo not in j.proton.casefold())


def proton_em_uso(lar: Path | None = None, *, xdg_config: Path | None = None,
                  xdg_data: Path | None = None) -> ProtonEmUso:
    """Que versões de Proton os lançadores de fora da Steam usam, em toda instalação.

    O dono do saber de onde cada lançador guarda isso. O Heroic é de fábrica: olha toda pasta de
    configuração que EXISTE, instalado ou não (um lançador que sobrou no disco ainda aponta para o
    Proton). O lançador de extensão responde pelo próprio leitor (o ``proton`` de cada jogo); o que
    virou extensão e está no disco SEM a extensão ligada é dúvida, porque ninguém o lê
    (:func:`lancadores_que_viraram_extensao`). Nunca levanta; o que existe e não se lê entra em
    ``duvida``.
    """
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
    """O leitor deste lançador sobre UMA pasta — e nunca levanta por disco."""
    del onde
    try:
        return _LEITORES[lancador](pasta)
    except OSError as erro:
        return BibliotecaDoLancador(lancador, ILEGIVEL, pasta, [], [str(erro)])


def bibliotecas_por_casa(lancador: str, lar: Path | None = None, *,
                         xdg_config: Path | None = None, xdg_data: Path | None = None,
                         raiz_sistema: Path | None = None) -> list[BibliotecaDoLancador]:
    """A biblioteca de cada pasta que o censo lê (:func:`pastas_lidas`), cada uma"""
    if lancador not in _LEITORES:
        return []
    onde = _onde(lar, xdg_config, xdg_data, raiz_sistema)
    return [_ler(lancador, pasta, onde) for pasta in _pastas_lidas(lancador, onde)]


def _uma_vez_por_jogo(jogos: list[JogoDoLancador]) -> list[JogoDoLancador]:
    """Cada jogo do Heroic uma vez, pela loja e pela chave, o instalado na frente."""
    fora: dict[tuple[str, str], JogoDoLancador] = {}
    for jogo in jogos:
        ja = fora.get((jogo.loja, jogo.chave))
        if ja is None or (jogo.instalado and not ja.instalado):
            fora[(jogo.loja, jogo.chave)] = jogo
    return list(fora.values())


def biblioteca_de(lancador: str, lar: Path | None = None, *,
                  xdg_config: Path | None = None, xdg_data: Path | None = None,
                  raiz_sistema: Path | None = None) -> BibliotecaDoLancador:
    """O que este lançador tem na biblioteca — ou por que não se sabe."""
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
    """A biblioteca que UM CARTÃO da aba 07 representa.

    O cartão de fábrica é lido pelo leitor de fábrica, sempre; o ``leitor`` de
    uma modificação só responde pelo cartão que não tem um.
    """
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
    {"rotulo", "atalhos", "comandos", "janelas", "titulo_do_jogo", "leitor", "fixador",
     "configuracao", "configurador", "atalhos_dos_jogos"})  # (noqa-acento)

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
    """O comando que devolve a biblioteca de um lançador de modificação, em JSON.

    A saída é uma lista de objetos com ``chave``, ``nome``, ``caminho`` e
    ``titulo_do_jogo``, ou o objeto ``{"jogos": [...], "pastas": [...]}``, com as pastas
    que o leitor percorreu (:func:`pastas_da_ultima_leitura`). O comando é relativo à
    pasta da modificação (ou um nome do ``PATH``, como ``python3``), e roda ali.
    """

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
    """O comando que aponta os jogos de um lançador de extensão para o Proton fixado (30/10/2026).

    Roda na caixa do leitor, com as ``fontes`` (caminhos da ``HOME``) graváveis e o resto só de
    leitura. Recebe o pino em ``HEFESTO_PROTON_PINO`` (a pasta, quando está no disco),
    ``HEFESTO_PROTON_NOME`` e ``HEFESTO_PROTON_TARBALL`` (o arquivo conferido, quando há), e
    devolve ``{"fixados": N, "fora": [{"nome": …, "porque": …}]}``.
    """

    modificacao: str
    rotulo: str
    comando: tuple[str, ...]
    pasta: Path
    fontes: tuple[str, ...]
    prazo_s: float = PRAZO_DO_LEITOR_S
    sem_caixa: bool = False


@dataclass(frozen=True)
class ConfiguradorPorProcesso:
    """O comando que liga e desfaz o movimento e o toque no emulador (a porta diz o contrato)."""

    modificacao: str
    rotulo: str
    comando: tuple[str, ...]
    pasta: Path
    fontes: tuple[str, ...]
    prazo_s: float = PRAZO_DO_LEITOR_S
    sem_caixa: bool = False


ACOES_DO_CONFIGURADOR = ("estado", "ligar", "desfazer")
MOTIVO_MAXIMO_DO_CONFIGURADOR = 80


class Configurado(NamedTuple):
    """O ``aplicado`` do configurador depois da ação (``None`` sem resposta) e o ``motivo`` que ele
    deu para não aplicar, curto e imprimível, que o ⋮ mostra."""

    aplicado: bool | None
    motivo: str = ""


@dataclass(frozen=True)
class LancadorDaModificacao:
    """O bloco ``lancador`` de uma modificação, já conferido."""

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
PECAS_QUE_EXECUTAM = frozenset({"site-packages", "dist-packages"})
CASAS_DE_LANCADOR: tuple[tuple[str, ...], ...] = ((".config",), (".local", "share"),
                                                 (".var", "app"))


def _na_casa_de_um_lancador(partes: tuple[str, ...]) -> bool:
    """Numa pasta visível da ``HOME`` ou na pasta de um programa em ``.config``,
    ``.local/share`` ou ``.var/app`` (o nome da pasta do programa sem padrão)."""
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
    """``(variável, pasta padrão, resto)`` de uma fonte que começa por ``$XDG_CONFIG_HOME/`` ou
    ``$XDG_DATA_HOME/``; ``None`` nas outras."""
    for prefixo, variavel, padrao in XDG_DAS_FONTES:
        if fonte.startswith(prefixo):
            return variavel, padrao, fonte[len(prefixo):]
    return None


def _dentro_do_que_executa(partes: tuple[str, ...]) -> bool:
    """O caminho é um dos que rodam na sessão ou guardam chave, ou mora dentro de um."""
    if PECAS_QUE_EXECUTAM.intersection(partes):
        return True
    return any(partes[:len(proibida)] == proibida
               for proibida in (Path(c).parts for c in FONTES_QUE_EXECUTAM))


def _pasta_do_xdg(variavel: str, padrao: tuple[str, ...], lar: Path,
                  dada: Path | None = None) -> tuple[str, ...] | None:
    """A pasta do XDG relativa à ``HOME``: a padrão quando o ambiente não a muda; a do ambiente
    só quando cai sob a ``HOME`` e fora do que roda na sessão (senão ``None``)."""
    bruto = dada if dada is not None else _do_ambiente(variavel)
    if bruto is None:
        return padrao
    partes = _relativo_a_casa(bruto, lar)
    if partes is None or _dentro_do_que_executa(partes):
        return None
    return partes


def _no_padrao(partes: tuple[str, ...], lar: Path) -> tuple[str, ...]:
    """Um caminho sob a pasta do XDG que o ambiente mudou (``.cfg/dolphin-emu``), como se
    estivesse sob a padrão (``.config/dolphin-emu``): as regras do que executa e da pasta de um
    programa são escritas sobre a padrão."""
    for _, variavel, padrao in XDG_DAS_FONTES:
        base = _pasta_do_xdg(variavel, padrao, lar)
        if base is not None and base != padrao and partes[:len(base)] == base:
            return (*padrao, *partes[len(base):])
    return partes


def _fonte_na_home(fonte: str, lar: Path, *, config: Path | None = None,
                   dados: Path | None = None) -> str | None:
    """A fonte relativa à ``HOME``: a literal como está; a de ``$XDG_*_HOME/`` pela pasta do
    ambiente (ou a padrão), ``None`` quando essa pasta não cai sob a ``HOME``."""
    do_xdg = _fonte_do_xdg(fonte)
    if do_xdg is None:
        return fonte
    variavel, padrao, resto = do_xdg
    base = _pasta_do_xdg(variavel, padrao, lar, config if variavel == "XDG_CONFIG_HOME" else dados)
    return None if base is None else str(Path(*base, *Path(resto).parts))


def fonte_que_executa(fonte: str) -> bool:
    """A fonte fica fora da pasta de um lançador ou alcança um caminho que roda na sessão ou
    guarda chave (o padrão conta). ``$XDG_CONFIG_HOME/x`` e ``$XDG_DATA_HOME/x`` valem como
    ``.config/x`` e ``.local/share/x``."""
    do_xdg = _fonte_do_xdg(fonte)
    partes = (*do_xdg[1], *Path(do_xdg[2]).parts) if do_xdg else Path(fonte).parts
    if not partes or _alcanca_o_que_executa(partes):
        return True
    return not _na_casa_de_um_lancador(partes)


def _alcanca_o_que_executa(partes: tuple[str, ...]) -> bool:
    """O caminho alcança uma peça ou uma pasta que roda na sessão ou guarda chave, lido como
    está, sem tradução de XDG."""
    if PECAS_QUE_EXECUTAM.intersection(partes):
        return True
    return any(all(fnmatch.fnmatchcase(proibida, parte) for proibida, parte
                   in zip(Path(caminho).parts, partes, strict=False))
               for caminho in FONTES_QUE_EXECUTAM)


def _fontes_do_leitor(bruto: object, campo: str = "leitor") -> tuple[str, ...]:
    """As ``fontes`` do leitor (até :data:`FONTES_MAXIMAS_DO_LEITOR`) ou do fixador (até
    :data:`FONTES_MAXIMAS_DO_FIXADOR`): caminhos relativos à ``HOME``, sem ``..``, e nenhuma que
    executa (:data:`FONTES_QUE_EXECUTAM`); o teto não é o dos ``atalhos``."""
    if not isinstance(bruto, list) or not all(isinstance(x, str) for x in bruto):
        raise ValueError(f"«{campo}.fontes» precisa ser uma lista de textos")
    limpas = tuple(dict.fromkeys(x.strip() for x in bruto if x.strip()))
    maximo = (FONTES_MAXIMAS_DO_FIXADOR if campo in ("fixador", "configurador")
              else FONTES_MAXIMAS_DO_LEITOR)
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
                or any("*" in parte for parte in partes[:-1])):
            raise ValueError(f"«{campo}.fontes» tem {fonte!r}, que não é um caminho da HOME")
        if fonte_que_executa(fonte):
            raise ValueError(
                f"«{campo}.fontes» tem {fonte!r}, fora da pasta de um lançador ou no que roda "
                "na sessão")
    return limpas


def frase_do_fixador(lancador: object) -> str:
    """O que o fixador da extensão escreve na ``HOME``, para o «sim»; sem fixador, nada."""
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


def _conferir_a_configuracao(bloco: dict[str, object]) -> None:
    """O comando que a engrenagem do lançador abre: textos imprimíveis, o primeiro um nome nu (só o
    ``PATH`` o acha) ou ``./caminho`` da modificação, sem ``..``: o «sim» mostra o que roda."""
    if "configuracao" not in bloco:  # (noqa-acento)
        return
    comando = bloco["configuracao"]  # (noqa-acento)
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
    """O ``argv`` da configuração, ou ``None``: ``./caminho`` só dentro da pasta (o link para fora
    não vale), o nome nu só nas pastas absolutas do ``PATH``."""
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
    """O ``PATH`` da sessão só com as pastas absolutas."""
    pastas = os.environ.get("PATH", "/usr/bin:/bin").split(os.pathsep)
    return os.pathsep.join(p for p in pastas if os.path.isabs(p)) or "/usr/bin:/bin"


def lancador_da_modificacao(mod_id: str, bloco: object, pasta: Path
                            ) -> LancadorDaModificacao:
    """Confere o bloco ``lancador`` de uma modificação; recusa com ``ValueError``.

    A chave do cartão é o ``id`` da modificação (o manifesto já o conferiu na
    forma de chave). Uma modificação cujo ``id`` é o de um cartão de fábrica
    (``heroic``) ensina aquele cartão, como o lançador que a pessoa declara.
    """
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
        fixador=fixador, atalhos_dos_jogos=no_menu, configurador=configurador)


ESCONDIDAS_NA_CAIXA_DO_LEITOR: tuple[str, ...] = ("/run",)


def _execucao_escondida() -> tuple[str, ...]:
    """O que a caixa do leitor cobre: o ``/run`` inteiro e a execução da sessão fora dele."""
    pastas = [*ESCONDIDAS_NA_CAIXA_DO_LEITOR, os.environ.get("XDG_RUNTIME_DIR", "")]
    return tuple(dict.fromkeys(p for p in pastas if p and os.path.isdir(p)
                               and not os.path.islink(p)))


DISCOS_REMOVIVEIS_NA_CAIXA: tuple[str, ...] = ("/run/media",)


def _discos_removiveis_na_caixa() -> list[str]:
    """Onde o udisks2 monta o disco removível (``/run/media/<usuário>``), de volta só de leitura
    depois do ``tmpfs`` do ``/run``, quando existe: ali moram as pastas de jogos do disco."""
    argv: list[str] = []
    for pasta in DISCOS_REMOVIVEIS_NA_CAIXA:
        if os.path.isdir(pasta) and not os.path.islink(pasta):
            argv += ["--ro-bind", pasta, pasta]
    return argv


def _lar_de_quem_roda() -> Path:
    return Path(os.environ.get("HOME") or str(Path.home()))


def _o_programa(partes: tuple[str, ...]) -> str | None:
    """O nome da pasta do programa (``dolphin-emu``, ``net.lutris.Lutris``) num caminho da
    ``HOME`` que mora em ``.config``, ``.local/share`` ou ``.var/app``."""
    for casa in CASAS_DE_LANCADOR:
        if partes[:len(casa)] == casa and len(partes) > len(casa):
            return partes[len(casa)]
    return None


def _relativo_a_casa(caminho: Path, lar: Path) -> tuple[str, ...] | None:
    """As partes do caminho real relativo à ``HOME`` real; ``None`` fora da ``HOME`` ou na
    própria ``HOME``."""
    real, casa = Path(os.path.realpath(caminho)), Path(os.path.realpath(lar))
    if real == casa or not real.is_relative_to(casa):
        return None
    return real.relative_to(casa).parts


def _alvo_que_volta(alvo: Path, lar: Path) -> bool:
    """O alvo de uma fonte, pelo caminho real, ainda mora na pasta de um lançador."""
    partes = _relativo_a_casa(alvo, lar)
    return (alvo.exists() and not alvo.is_symlink() and partes is not None
            and not _alcanca_o_que_executa(partes)
            and not fonte_que_executa(str(Path(*_no_padrao(partes, lar)))))


def _pasta_que_volta(pasta: str, lar: Path, fontes: Sequence[str], *, escrever: bool) -> bool:
    """Uma pasta que a última leitura devolveu (saída não confiável) só volta à caixa quando,
    pelo caminho real, mora na ``HOME`` e é visível (só no fixador: o leitor já as tem) ou é da
    pasta do mesmo programa de uma fonte declarada. Fora da ``HOME`` a raiz já se vê, e o
    escondido de propósito (``/tmp``, ``/run``) não volta."""
    partes = _relativo_a_casa(Path(pasta), lar) if os.path.isdir(pasta) else None
    if partes is None or _alcanca_o_que_executa(partes):
        return False
    partes = _no_padrao(partes, lar)
    if fonte_que_executa(str(Path(*partes))):
        return False
    if not partes[0].startswith("."):
        return escrever
    programas = {_o_programa(_no_padrao(Path(achada).parts, lar)) for achada in
                 (_fonte_na_home(fonte, lar) for fonte in fontes) if achada}
    return _o_programa(partes) in programas - {None}


def _a_casa_na_caixa(lar: Path, fontes: Sequence[str], pastas: Sequence[str], *,
                     escrever: bool) -> list[str]:
    """A ``HOME`` vazia, e por cima só o que a extensão declarou.

    No leitor voltam, só de leitura, as pastas visíveis da ``HOME`` (sem ponto: onde moram as
    pastas de jogos que a configuração aponta). Nos dois, cada fonte (o que o padrão casa, e o
    ``-wal``, o ``-shm`` e o ``-journal`` do banco ao lado), gravável só no fixador, e as pastas
    da última leitura que :func:`_pasta_que_volta` aceita.
    """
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
    modo = "--bind" if escrever else "--ro-bind"
    for declarada_na_fonte in fontes:
        fonte = _fonte_na_home(declarada_na_fonte, lar)
        if fonte is None:
            continue
        for alvo in sorted(lar.glob(fonte)) if "*" in fonte else [lar / fonte]:
            irmaos = [alvo.with_name(alvo.name + fim) for fim in ("-wal", "-shm", "-journal")]
            for item in [alvo, *irmaos] if alvo.is_file() else [alvo]:
                if _alvo_que_volta(item, lar):
                    argv += [modo, str(item), str(item)]
    for declarada in pastas:
        if _pasta_que_volta(declarada, lar, fontes, escrever=escrever):
            argv += ["--ro-bind", declarada, declarada]
    return argv


def _o_executavel_fora_da_casa(comando: list[str], lar: Path, argv: list[str]) -> list[str]:
    """O executável que mora na ``HOME`` (o ``python3`` de um venv) roda pelo alvo real."""
    if not comando or not comando[0].startswith(f"{lar}/"):
        return comando
    real = os.path.realpath(comando[0])
    if real.startswith(f"{lar}/"):
        argv += ["--ro-bind", real, real]
    return [real, *comando[1:]]


def linha_do_leitor(leitor: LeitorPorProcesso, comando: list[str],
                    bwrap: str | None, lar: Path | None = None) -> list[str]:
    """A linha que abre o leitor: dentro da caixa quando o ``bwrap`` existe.

    Não é a caixa do processo (``mods/supervisor.comando_na_caixa``), que esconde a ``HOME``:
    o leitor lê a configuração do emulador e as pastas de jogos. Esta deixa a raiz visível e SÓ
    DE LEITURA, a ``HOME`` só com o que :func:`_a_casa_na_caixa` devolve, sem rede, sem o
    barramento do sistema, sem a execução da sessão e num espaço de PID próprio. Sem ``bwrap``,
    é o comando solto, só com a chave «Rodar sem caixa» (:data:`FALTA_O_BWRAP_NO_LEITOR`).
    """
    if not bwrap:
        return comando
    argv = [bwrap, "--ro-bind", "/", "/", "--unshare-all", "--die-with-parent",
            "--new-session", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    casa = lar or _lar_de_quem_roda()
    argv += _a_casa_na_caixa(casa, leitor.fontes, pastas_da_ultima_leitura(leitor.modificacao),
                             escrever=False)
    for pasta in _execucao_escondida():
        argv += ["--tmpfs", pasta]
    argv += _discos_removiveis_na_caixa()
    comando = _o_executavel_fora_da_casa(comando, casa, argv)
    argv += ["--ro-bind", str(leitor.pasta), str(leitor.pasta),
             "--chdir", str(leitor.pasta), "--", *comando]
    return argv


def _comando_do_leitor(leitor: LeitorPorProcesso | FixadorPorProcesso | ConfiguradorPorProcesso
                       ) -> list[str] | None:
    primeiro = leitor.pasta / leitor.comando[0]
    if primeiro.is_file():
        return [str(primeiro), *leitor.comando[1:]]
    if "/" not in leitor.comando[0]:
        achado = shutil.which(leitor.comando[0])
        if achado:
            return [achado, *leitor.comando[1:]]
    return None


def _ambiente_do_leitor(leitor: LeitorPorProcesso | FixadorPorProcesso | ConfiguradorPorProcesso
                        ) -> dict[str, str]:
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
    """Para o leitor e o que ele abriu: o grupo é dele (``start_new_session``).

    O ``SIGKILL`` não se recusa, e a espera que recolhe o processo volta logo.
    A espera tem teto só pelo leitor preso no disco (uma pasta de rede morta), e o
    teto é o prazo que a modificação declarou: quem chama nunca espera mais
    que duas vezes o que aceitou esperar.
    """
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(processo.pid, signal.SIGKILL)
    with contextlib.suppress(subprocess.TimeoutExpired):
        processo.wait(timeout=prazo_s)


def _ultima_linha_do_erro(cauda: bytes | bytearray) -> str:
    """A última linha do stderr do leitor, de uma linha só, sem caminho da ``HOME`` e sem
    caractere de controle; ``""`` quando ele não disse nada."""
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
    """``(saída, "")`` ou ``(None, motivo)``. Lê com teto e com prazo, nunca mais.

    Com ``aceita_o_corte``, a saída que passa do teto volta cortada no teto, com o motivo
    (:data:`FRASE_DO_CORTE_DE_BYTES`), para quem chama salvar o que veio inteiro; sem ele, é
    ``(None, motivo)``. A ``cauda`` recebe o fim do stderr (até :data:`ERRO_MAXIMO_DO_LEITOR`
    bytes) e entra no motivo de um código de saída diferente de zero.
    """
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
    """Os jogos que vieram INTEIROS no começo de uma saída cortada, e as pastas (``()`` se o
    corte as levou). A saída é a lista ou o objeto ``{"jogos": [...], ...}``; o último jogo, partido
    no meio, sai."""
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
    """O texto opcional de uma linha do leitor: curto e imprimível, ou ``""``."""
    if not isinstance(valor, str):
        return ""
    valor = valor.strip()
    return valor if len(valor) <= teto and valor.isprintable() else ""


TERMOS_MAXIMOS_DO_ABRIR = 64


def _abrir_do_leitor(bruto: object) -> tuple[str, ...]:
    """O ``abrir`` opcional de uma linha do leitor: de 1 a 64 termos de texto sem caractere de
    controle; torto ou ausente, ``()``."""
    if (not isinstance(bruto, list) or not 1 <= len(bruto) <= TERMOS_MAXIMOS_DO_ABRIR
            or not all(isinstance(t, str) and t and len(t) <= 4096 and t.isprintable()
                       for t in bruto)):
        return ()
    return tuple(bruto)


def _jogo_do_leitor(linha: object, molde: str,
                    forma_da_chave: re.Pattern[str] = _CHAVE_DO_JOGO) -> JogoDoLancador | None:
    """Uma linha da saída do leitor, conferida; ``None`` quando não serve.

    ``chave`` e ``nome`` são exigidos; ``caminho``, ``titulo_do_jogo``, ``janela``, ``proton`` e
    ``instalado`` (verdadeiro quando falta) são opcionais, e o opcional torto fica vazio sem
    derrubar a linha.
    """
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
    """A biblioteca que uma extensão de lançador entregou pela porta (``lancador.jogos``).

    Os jogos chegam ao serviço já conferidos (``mods/porta.jogos_do_lancador``) e voltam à
    interface pelo ``mods.jogos``; aqui passam pela mesma régua da linha do leitor, com a chave na
    forma da porta (:data:`_CHAVE_DA_PORTA`): a do leitor recusava o ``lutris:12`` que a porta
    aceita, e a fila ficava sem os jogos. Lista vazia é biblioteca lida e vazia; o que não é lista
    é «não pôde ser lida».
    """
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
    """O tempo de uma releitura inteira, dividido por todos os leitores."""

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
    """Cada ``ler_por_processo`` aqui dentro gasta do mesmo ``teto_s``, em vez de ter o seu."""
    teto = TetoConjunto(teto_s)
    marca = _TETO_DA_RELEITURA.set(teto)
    try:
        yield teto
    finally:
        _TETO_DA_RELEITURA.reset(marca)


def ler_por_processo(leitor: LeitorPorProcesso, *,
                     bwrap: str | bool | None = True) -> BibliotecaDoLancador:
    """A biblioteca que o leitor da modificação devolve — e nunca levanta.

    Prazo estourado, saída grande demais, código de saída diferente de zero ou JSON torto: a
    biblioteca fica «não pôde ser lida», com o motivo numa linha, e o resto do censo segue. Uma
    linha torta dentro de uma lista boa sai sozinha, e as outras ficam.

    :param bwrap: ``True`` procura o ``bwrap`` no ``PATH``; um caminho usa aquele; ``False`` ou
        ``None`` roda sem caixa. Procurado e ausente, o leitor não abre sem a chave «Rodar sem
        caixa» da extensão (``sem_caixa``).
    """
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
        processo = subprocess.Popen(
            linha_do_leitor(leitor, comando, caixa), cwd=str(leitor.pasta),
            env=_ambiente_do_leitor(leitor), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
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
    """O que o leitor disse em ``cortada``: o motivo curto, ``True`` (sem motivo) ou nada."""
    if bruto is True:
        return "o leitor parou antes de listar tudo"
    return _texto_curto(bruto, 120)


PORQUE_O_FIXADOR_FALHOU = "a extensão tentou fixar o Proton e não conseguiu"

FALTA_O_BWRAP_NO_LEITOR = "falta o bwrap: a extensão não abre sem a caixa"


def linha_do_fixador(fixador: FixadorPorProcesso | ConfiguradorPorProcesso, comando: list[str],
                     bwrap: str | None,
                     lar: Path, leituras: Sequence[Path] = ()) -> list[str]:
    """A caixa do leitor (:func:`linha_do_leitor`), com a ``HOME`` só das ``fontes``, graváveis."""
    if not bwrap:
        return comando
    argv = [bwrap, "--ro-bind", "/", "/", "--unshare-all", "--die-with-parent",
            "--new-session", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    argv += _a_casa_na_caixa(lar, fixador.fontes, pastas_da_ultima_leitura(fixador.modificacao),
                             escrever=True)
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


def _fora_do_fixador(chave: str, bruto: object) -> tuple[ForaDoPino, ...]:
    if not isinstance(bruto, list):
        return ()
    fora: list[ForaDoPino] = []
    for linha in bruto[:JOGOS_MAXIMOS_DO_LEITOR]:
        if not isinstance(linha, dict):
            continue
        nome = _texto_curto(linha.get("nome"), 200)
        porque = _texto_curto(linha.get("porque"), 200)
        if nome:
            fora.append(ForaDoPino(chave, nome, porque or PORQUE_O_FIXADOR_FALHOU))
    return tuple(fora)


def fixar_por_processo(fixador: FixadorPorProcesso, *, nome: str, pino_dir: Path | None,
                       tarball: Path | None, lar: Path,
                       bwrap: str | bool | None = True) -> FixadoNoLancador:
    """Roda o fixador da extensão e devolve o que ele fixou e o que ficou fora. Nunca levanta."""
    falhou = FixadoNoLancador(0, (ForaDoPino(fixador.modificacao, "", PORQUE_O_FIXADOR_FALHOU),))
    comando = _comando_do_leitor(fixador)
    if comando is None:
        return falhou
    ambiente = {**_ambiente_do_leitor(fixador),
                "HEFESTO_PROTON_NOME": nome,
                "HEFESTO_PROTON_PINO": str(pino_dir) if pino_dir is not None else "",
                "HEFESTO_PROTON_TARBALL": str(tarball) if tarball is not None else ""}
    leituras = [p for p in (pino_dir, tarball) if p is not None]
    caixa = shutil.which("bwrap") if bwrap is True else (bwrap or None)
    if bwrap is True and caixa is None and not fixador.sem_caixa:
        return FixadoNoLancador(
            0, (ForaDoPino(fixador.modificacao, "", FALTA_O_BWRAP_NO_LEITOR),))
    try:
        processo = subprocess.Popen(
            linha_do_fixador(fixador, comando, caixa, lar, leituras), cwd=str(fixador.pasta),
            env=ambiente, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, start_new_session=True)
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
    return FixadoNoLancador(fixados, _fora_do_fixador(fixador.modificacao, bruto.get("fora")))


def configurar_por_processo(configurador: ConfiguradorPorProcesso, acao: str, *, lar: Path,
                            porta_dsu: int, bwrap: str | bool | None = True) -> Configurado:
    """O que o configurador respondeu depois da ação (:class:`Configurado`). Nunca levanta."""
    if acao not in ACOES_DO_CONFIGURADOR:
        return Configurado(None)
    comando = _comando_do_leitor(configurador)
    caixa = shutil.which("bwrap") if bwrap is True else (bwrap or None)
    if comando is None or (bwrap is True and caixa is None and not configurador.sem_caixa):
        return Configurado(None)
    ambiente = {**_ambiente_do_leitor(configurador), "HEFESTO_CONFIGURADOR": acao,
                "HEFESTO_DSU_PORTA": str(porta_dsu)}
    try:
        processo = subprocess.Popen(
            linha_do_fixador(configurador, comando, caixa, lar), cwd=str(configurador.pasta),
            env=ambiente, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:
        _configurador_mudo(configurador, str(exc))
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
        _configurador_mudo(configurador, str(exc))
        return Configurado(None)
    if not isinstance(bruto, dict):
        return Configurado(None)
    aplicado = bruto.get("aplicado")
    return Configurado(aplicado if isinstance(aplicado, bool) else None,
                       _texto_curto(bruto.get("motivo"), MOTIVO_MAXIMO_DO_CONFIGURADOR))


def _configurador_mudo(configurador: ConfiguradorPorProcesso, motivo: str) -> None:
    from hefesto_dualsense4unix.utils.logging_config import get_logger

    get_logger(__name__).warning("configurador_sem_resposta", modificacao=configurador.modificacao,
                                 motivo=motivo)


def _pastas_do_leitor(bruto: object) -> tuple[str, ...]:
    """As pastas absolutas que o leitor declarou, até :data:`PASTAS_MAXIMAS_DO_LEITOR`.

    A torta sai.
    """
    if not isinstance(bruto, list):
        return ()
    fora: list[str] = []
    for pasta in bruto:
        if (isinstance(pasta, str) and pasta.startswith("/") and "\x00" not in pasta
                and len(pasta) <= _TAMANHO_MAXIMO_DA_PASTA and pasta not in fora):
            fora.append(pasta)
    return tuple(fora[:PASTAS_MAXIMAS_DO_LEITOR])


def pastas_da_ultima_leitura(modificacao: str) -> tuple[str, ...]:
    """As pastas que a última leitura da extensão percorreu; ``()`` antes da primeira."""
    return _PASTAS_DA_ULTIMA_LEITURA.get(modificacao, ())


def jogos_com_chave_de_janela(
    lar: Path | None = None,
) -> list[tuple[str, JogoDoLancador]]:
    """``[(lançador, jogo)]`` — só os jogos que dá para RECONHECER numa janela."""
    return leitura_das_chaves_de_janela(lar)[0]


def _lida_inteira(biblioteca: BibliotecaDoLancador) -> bool:
    """A biblioteca se leu sem tropeço: nem ilegível, nem com erro de leitura."""
    return biblioteca.estado != ILEGIVEL and not biblioteca.erros


@dataclass
class _LeituraNoAr:
    """Uma leitura das chaves de janela em curso, que quem chega no meio espera."""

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
    """Os jogos de :func:`jogos_com_chave_de_janela` e se TODA biblioteca se leu inteira.

    O ``False`` diz que algum jogo pode faltar por tropeço de leitura, e não por ter saído.
    Quem chega com uma leitura no ar espera a mesma, e lê de novo só se aquela tropeçou; dentro de
    :func:`uma_leitura_das_chaves_de_janela`, a primeira leitura vale para o bloco inteiro.
    """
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
    """No bloco, :func:`leitura_das_chaves_de_janela` lê uma vez por lar, neste fio."""
    if _UMA_LEITURA_SO.get() is not None:
        yield
        return
    marca = _UMA_LEITURA_SO.set({})
    try:
        yield
    finally:
        _UMA_LEITURA_SO.reset(marca)


def _ler_as_chaves_de_janela(
    lar: Path | None,
) -> tuple[list[tuple[str, JogoDoLancador]], bool]:
    """A leitura de todas as bibliotecas, sem selo."""
    achados: list[tuple[str, JogoDoLancador]] = []
    lida = True
    for nome in _LEITORES:
        biblioteca = biblioteca_de(nome, lar)
        lida = lida and _lida_inteira(biblioteca)
        for jogo in biblioteca.jogos:
            if jogo.instalado and jogo.classe_de_janela:
                achados.append((nome, jogo))
    listou = True
    try:
        extensoes = lancadores_das_extensoes()
    except Exception:
        extensoes = ()
        lida = listou = False
    for ext in extensoes:
        if ext.bloco.leitor is None:
            continue
        biblioteca = ler_por_processo(ext.bloco.leitor)
        lida = lida and _lida_inteira(biblioteca)
        if ext.bloco.atalhos_dos_jogos:
            _manter_os_atalhos(ext.bloco, biblioteca, lar)
        for jogo in biblioteca.jogos:
            if jogo.instalado and jogo.classe_de_janela:
                achados.append((ext.bloco.rotulo, jogo))
    if listou:
        _soltar_os_atalhos(extensoes, lar)
    return achados, lida


def _manter_os_atalhos(bloco: LancadorDaModificacao, biblioteca: BibliotecaDoLancador,
                       lar: Path | None) -> None:
    """Entrega a leitura que já se fez ao dono dos atalhos de menu; nunca levanta."""
    from hefesto_dualsense4unix.integrations import atalhos_dos_lancadores
    from hefesto_dualsense4unix.utils.logging_config import get_logger

    try:
        atalhos_dos_lancadores.manter(bloco, biblioteca, lar=lar)
    except Exception as exc:
        get_logger(__name__).warning(
            "atalhos_dos_jogos_nao_mantidos", mod=bloco.chave, err=str(exc))


def _soltar_os_atalhos(extensoes: Sequence[LancadorDaExtensao], lar: Path | None) -> None:
    """Leva os atalhos de menu das extensões que deixaram de pedir; nunca levanta."""
    from hefesto_dualsense4unix.integrations import atalhos_dos_lancadores
    from hefesto_dualsense4unix.utils.logging_config import get_logger

    try:
        atalhos_dos_lancadores.soltar_as_que_sairam(
            [e.bloco.chave for e in extensoes
             if e.bloco.atalhos_dos_jogos and e.bloco.leitor is not None], lar=lar)
    except Exception as exc:
        get_logger(__name__).warning("atalhos_dos_jogos_nao_soltos", err=str(exc))


def chaves_de_janela_fora_do_disco(lar: Path | None = None) -> frozenset[str]:
    """As chaves de janela, em minúsculas, dos jogos conhecidos e não instalados.

    Só os leitores de fábrica respondem: o lançador sem leitura não esconde nada.
    """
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
    """``(caminho, mtime_ns, tamanho)`` de um arquivo ou pasta — e nunca levanta."""
    try:
        st = os.stat(caminho)
    except OSError:
        return (str(caminho), -1, -1)
    return (str(caminho), st.st_mtime_ns, st.st_size)


def assinatura_das_bibliotecas(
    lar: Path | None = None, *,
    xdg_config: Path | None = None, xdg_data: Path | None = None,
) -> tuple[tuple[str, int, int], ...]:
    """Impressão BARATA das bibliotecas — **do que se LÊ**, não da pasta.

    As de fábrica pelas pastas e pelo :data:`_FONTES`; as das extensões ligadas pelas ``fontes``
    que o leitor de cada uma declara, relativas ao lar, e pelas pastas de jogos que a última
    leitura percorreu (:func:`pastas_da_ultima_leitura`): a pasta que a pessoa escolheu no
    emulador mora em qualquer disco, e o ``.ini`` que a aponta não muda quando um jogo entra ali
    (O-JOGO-NOVO-NA-PASTA-DO-EMULADOR-MUDA-A-ASSINATURA-01). O registro das extensões entra
    também: ligar ou desligar uma muda a lista de bibliotecas.
    """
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
            continue
        linhas.append((ext.bloco.chave, len(leitor.fontes), 0))
        for declarada_na_fonte in leitor.fontes:
            fonte = _fonte_na_home(declarada_na_fonte, onde.lar, config=onde.config,
                                   dados=onde.dados)
            if fonte is not None:
                linhas.extend(_impressoes_do_padrao(onde.lar, fonte))
        for declarada in pastas_da_ultima_leitura(leitor.modificacao):
            linhas.append(_impressao(Path(declarada)))
    return tuple(linhas)


def _impressoes_do_padrao(base: Path, padrao: str) -> list[tuple[str, int, int]]:
    """A impressão de um padrão de :data:`_FONTES` (ou da ``fonte`` de um leitor) sobre ``base``."""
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
    """A impressão de UMA pasta que o censo lê: a pasta e o que :data:`_FONTES` diz."""
    linhas = [_impressao(pasta)]
    for padrao in _FONTES.get(nome, ()):
        linhas.extend(_impressoes_do_padrao(pasta, padrao))
    return linhas


def sabe_ler(lancador: str) -> bool:
    """Existe leitor de biblioteca para este lançador?"""
    return lancador in _LEITORES


NOME_DO_MANIFESTO = "hefesto-mod.json"

PASTA_DE_FABRICA = Path(
    os.environ.get("HEFESTO_LANCADORES_DE_FABRICA")
    or Path(__file__).resolve().parent.parent / "mods" / "de_fabrica")

CAMPOS_SO_DE_FABRICA = frozenset({"ordem", "interior_lido", "programas", "reposicao"})

_FUNCOES_DE_LEITURA = {"heroic": _heroic}


@dataclass(frozen=True)
class ProgramaDeFabrica:
    """Um programa cuja biblioteca o censo lê: o Flatpak dele, a pasta, e qual leitor."""

    nome: str
    flatpak: str
    pasta: str
    leitor: str
    config_nos_dados: bool = False


@dataclass(frozen=True)
class ReposicaoDeFabrica:
    """Como o reinício fecha e reabre o lançador (``reposicao_dos_lancadores``)."""

    nome: str
    processos: tuple[str, ...]
    flatpak: str | None = None
    nativo: str | None = None


@dataclass(frozen=True)
class LancadorDeFabrica:
    """Um lançador que vem no pacote: o bloco de qualquer modificação e o que é só de fábrica."""

    bloco: LancadorDaModificacao
    ordem: int
    interior_lido: bool = False
    programas: tuple[ProgramaDeFabrica, ...] = ()
    reposicao: ReposicaoDeFabrica | None = None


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
    """Confere o bloco de um manifesto de fábrica; recusa com ``ValueError``."""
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
    return LancadorDeFabrica(
        bloco=comum, ordem=ordem, interior_lido=interior,
        programas=tuple(_programa_de_fabrica(x) for x in programas),
        reposicao=(_reposicao_de_fabrica(so_de_fabrica["reposicao"])
                   if "reposicao" in so_de_fabrica else None))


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
    """Os lançadores de fábrica de ``raiz`` (o pacote, por padrão), na ordem dos cartões.

    Pasta sem manifesto não conta, e raiz que não existe dá nenhum. Manifesto torto LEVANTA
    ``ValueError`` com o caminho: é defeito do pacote, não do disco da pessoa.
    """
    base = PASTA_DE_FABRICA if raiz is None else raiz
    try:
        pastas = sorted(p for p in base.iterdir() if p.is_dir())
    except OSError:
        return ()
    achados = [_ler_de_fabrica(p / NOME_DO_MANIFESTO) for p in pastas
               if (p / NOME_DO_MANIFESTO).is_file()]
    return tuple(sorted(achados, key=lambda f: (f.ordem, f.bloco.chave)))


DE_FABRICA: tuple[LancadorDeFabrica, ...] = lancadores_de_fabrica()

_PROGRAMAS = tuple(p for f in DE_FABRICA for p in f.programas)

_ONDE: dict[str, tuple[str, str]] = {p.nome: (p.flatpak, p.pasta) for p in _PROGRAMAS}

_CONFIG_CAI_NOS_DADOS = frozenset(p.nome for p in _PROGRAMAS if p.config_nos_dados)

_LEITORES = {p.nome: _FUNCOES_DE_LEITURA[p.leitor] for p in _PROGRAMAS}

_CARTAO_DO_PROGRAMA: dict[str, str] = {
    p.nome.casefold(): f.bloco.chave for f in DE_FABRICA for p in f.programas}

LANCADORES_COM_JOGOS: frozenset[str] = frozenset({_SERVICO_DA_STEAM, *_CARTAO_DO_PROGRAMA.values()})


def lancador_do_jogo(fonte: str, appid: str = "") -> str:
    """O cartão de quem entregou o jogo, ou ``""`` no atalho direto (que não é de lançador).

    O atalho ``.desktop`` com o número da Steam é da Steam; os outros vêm pelo programa de
    fábrica ou pela extensão ligada que o leu (a ``fonte`` é o rótulo, em minúsculas, como
    `jogos_locais.leitura_das_janelas` o grava).
    """
    if fonte == _SERVICO_DA_STEAM or (fonte == "desktop" and appid.isdigit()):
        return _SERVICO_DA_STEAM
    if fonte in _CARTAO_DO_PROGRAMA:
        return _CARTAO_DO_PROGRAMA[fonte]
    return _cartoes_das_extensoes().get(fonte, "")


def _cartoes_das_extensoes() -> dict[str, str]:
    """``{rótulo em minúsculas e id: id}`` das extensões de lançador ligadas. Nunca levanta."""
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
    """Os cartões que entregam jogos agora: os de fábrica e os das extensões ligadas."""
    return LANCADORES_COM_JOGOS | frozenset(_cartoes_das_extensoes().values())


_DO_CARTAO: dict[str, tuple[str, ...]] = {
    f.bloco.chave: tuple(p.nome for p in f.programas) for f in DE_FABRICA if not f.interior_lido}


@dataclass(frozen=True)
class LancadorDaExtensao:
    """Um lançador que uma extensão LIGADA traz."""

    bloco: LancadorDaModificacao
    pela_porta: bool = False


def lancadores_das_extensoes(lugares: Any = None) -> tuple[LancadorDaExtensao, ...]:
    """Os lançadores das extensões LIGADAS (o manifesto conferido de novo, com o tipo, o bloco e
    a permissão ``lancador`` aceita), na ordem do ``id``, dos ``Lugares`` dados ou do XDG. Um
    registro ilegível ou um bloco torto deixa só aquela de fora. Nunca levanta.
    """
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
                              if bloco.configurador else None))
        fora.append(LancadorDaExtensao(bloco, pela_porta="processo" in manifesto.tipos))
    return tuple(fora)


ARQUIVO_DOS_QUE_VIRARAM_EXTENSAO = (
    Path(__file__).resolve().parent.parent / "mods" / "viraram_extensao.json")


@dataclass(frozen=True)
class ViradoExtensao:
    """Um lançador que era de fábrica e virou extensão, achado no disco."""

    chave: str
    nome: str
    endereco: str
    proton: bool = False


def _os_que_viraram_extensao() -> list[dict[str, object]]:
    bruto = _json(ARQUIVO_DOS_QUE_VIRARAM_EXTENSAO)
    linhas = bruto.get("lancadores") if isinstance(bruto, dict) else None
    return [x for x in linhas if isinstance(x, dict)] if isinstance(linhas, list) else []


def viraram_extensao_pelo_proton() -> frozenset[str]:
    """As chaves dos lançadores que viraram extensão e rodam jogo pelo Proton (``proton: true``)."""
    return frozenset(str(x.get("id")) for x in _os_que_viraram_extensao()
                     if x.get("proton") is True and isinstance(x.get("id"), str))


def lancadores_que_viraram_extensao(lar: Path | None = None, *,
                                    xdg_config: Path | None = None,
                                    xdg_data: Path | None = None) -> tuple[ViradoExtensao, ...]:
    """Os lançadores que viraram extensão e têm pasta neste disco (quem já os usava).

    As casas são as de sempre: a caixa do Flatpak (``~/.var/app/<app id>``) e as pastas do XDG
    (``<config>/<pasta>``, ``<dados>/<pasta>``). Instalar a extensão é de quem chama decidir: a
    linha só diz que o lançador virou extensão e o endereço. Nunca levanta.
    """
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


PORQUE_BOTTLES_ABERTO = "o Bottles está aberto: o Proton fixado entra quando ele fechar"
PORQUE_UMU_AVULSO = "pede outro Proton no próprio atalho"


def _escrever_com_copia(arquivo: Path, texto: str) -> None:
    escrever_de_terceiro(arquivo, texto, familia="hefesto-proton")


BOTTLES_FLATPAK = "com.usebottles.bottles"
_CAMPO_DA_GARRAFA = r"^{}:[ \t]*(?P<valor>[^\r\n]*?)[ \t]*$"
_RUNNER_DA_GARRAFA = re.compile(_CAMPO_DA_GARRAFA.format("Runner"), re.MULTILINE)
_NOME_DA_GARRAFA = re.compile(_CAMPO_DA_GARRAFA.format("Name"), re.MULTILINE)


def casas_do_bottles(lar: Path | None = None) -> tuple[tuple[Path, ...], tuple[ForaDoPino, ...]]:
    """Toda pasta de dados do Bottles com garrafas, o Flatpak primeiro; a ilegível vira ``fora``."""
    onde = _onde(lar)
    candidatas = (onde.lar / ".var/app" / BOTTLES_FLATPAK / "data" / "bottles",
                  onde.dados / "bottles")
    try:
        return tuple(c for c in candidatas if (c / "bottles").is_dir()), ()
    except OSError:
        return (), (ForaDoPino("bottles", "", PORQUE_ILEGIVEL),)


def _e_o_bottles(argv: list[str]) -> bool:
    nomes = [Path(a).name.casefold() for a in argv if a]
    if not nomes:
        return False
    if nomes[0] == "bottles":
        return True
    if not nomes[0].startswith("python"):
        return False
    script = next((a for a in argv[1:] if a and not a.startswith("-")), "")
    return Path(script).name.casefold() == "bottles"


def bottles_aberto(proc: Path = Path("/proc")) -> bool:
    """O Bottles está rodando? Ele regrava a configuração das garrafas: aberto, nada se escreve.

    O Bottles é um script Python: o processo é ``bottles`` ou o interpretador com ele de script.
    """
    with contextlib.suppress(OSError):
        for pid in os.listdir(proc):
            if not pid.isdigit():
                continue
            with contextlib.suppress(OSError):
                bruto = (proc / pid / "cmdline").read_bytes().split(b"\0")
                if _e_o_bottles([a.decode("utf-8", "replace") for a in bruto]):
                    return True
    return False


def _escalar(valor: str) -> str:
    if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "'\"":
        return valor[1:-1]
    return valor


def _runner_pelo_proton(runners: Path, runner: str) -> bool:
    if not runner or runner.startswith("sys-"):
        return False
    pasta = runners / runner
    if (pasta / "proton").is_file():
        return True
    nome = runner.casefold()
    return not pasta.exists() and "proton" in nome and "wine" not in nome


@dataclass(frozen=True)
class _Garrafa:
    arquivo: Path
    nome: str
    texto: str
    runner: str
    onde: tuple[int, int]


def _garrafas(casa: Path) -> tuple[list[_Garrafa], list[ForaDoPino]]:
    """As garrafas desta casa, pelo ``bottle.yml``; a que não se lê vira ``fora``."""
    garrafas: list[_Garrafa] = []
    fora: list[ForaDoPino] = []
    for pasta in sorted((casa / "bottles").iterdir()):
        arquivo = pasta / "bottle.yml"
        try:
            if not arquivo.is_file():
                continue
            texto = arquivo.read_text(encoding="utf-8")
        except (OSError, ValueError):
            fora.append(ForaDoPino("bottles", pasta.name, PORQUE_ILEGIVEL))
            continue
        nome = _NOME_DA_GARRAFA.search(texto)
        rotulo = (_escalar(nome.group("valor")) if nome else "") or pasta.name
        runner = _RUNNER_DA_GARRAFA.search(texto)
        if runner is None:
            fora.append(ForaDoPino("bottles", rotulo, PORQUE_ILEGIVEL))
            continue
        garrafas.append(_Garrafa(arquivo, rotulo, texto, _escalar(runner.group("valor")),
                                 runner.span("valor")))
    return garrafas, fora


def ha_garrafa_pelo_proton(casa: Path) -> bool:
    """Alguma garrafa desta casa do Bottles roda por um runner Proton? Nunca levanta."""
    try:
        garrafas, _fora = _garrafas(casa)
    except OSError:
        return False
    return any(_runner_pelo_proton(casa / "runners", g.runner) for g in garrafas)


def fixar_o_bottles(casa: Path, pino_dir: Path | None, *, escrever: bool = True,
                    aberto: Callable[[], bool] | None = None) -> FixadoNoLancador:
    """Aponta para ``pino_dir`` o runner de toda garrafa pelo Proton de UMA casa do Bottles.

    ``pino_dir`` mora na ``runners/`` da casa (o ``Runner:`` do ``bottle.yml`` é o nome da pasta
    dali); ``None`` = ele ainda não chegou ali, e a casa fica de fora, dita, se alguma garrafa roda
    pelo Proton. A garrafa que roda por runner Wine fica (a troca estragaria o prefixo) e é
    dita. Com o Bottles aberto nada se escreve. ``escrever=False`` só diz o que está fora. Nunca
    levanta.
    """
    fora: list[ForaDoPino] = []
    if escrever and pino_dir is not None and (aberto or bottles_aberto)():
        escrever = False
        fora.append(ForaDoPino("bottles", "", PORQUE_BOTTLES_ABERTO))
    try:
        garrafas, ilegiveis = _garrafas(casa)
    except OSError:
        return FixadoNoLancador(0, (*fora, ForaDoPino("bottles", "", PORQUE_ILEGIVEL)))
    fora.extend(ilegiveis)
    total = 0
    sem_o_pino = False
    for garrafa in garrafas:
        if pino_dir is not None and garrafa.runner == pino_dir.name:
            continue
        if not _runner_pelo_proton(casa / "runners", garrafa.runner):
            fora.append(ForaDoPino("bottles", garrafa.nome, PORQUE_PELO_WINE))
        elif pino_dir is None:
            sem_o_pino = True
        elif not escrever:
            fora.append(ForaDoPino("bottles", garrafa.nome, PORQUE_AINDA_NAO))
        else:
            inicio, fim = garrafa.onde
            try:
                _escrever_com_copia(garrafa.arquivo, garrafa.texto[:inicio] + pino_dir.name
                                    + garrafa.texto[fim:])
            except OSError:
                fora.append(ForaDoPino("bottles", garrafa.nome, PORQUE_ILEGIVEL))
                continue
            total += 1
    if sem_o_pino:
        fora.insert(0, ForaDoPino("bottles", "", PORQUE_SEM_O_PINO))
    return FixadoNoLancador(total if escrever else 0, tuple(fora))


_CHAMA_O_UMU = re.compile(r"(?:^|[\s/\"'=])umu-run(?:$|[\s\"';])")


def atalhos_do_umu_avulso(lar: Path | None = None) -> tuple[str, ...]:
    """O nome de cada atalho ``.desktop`` que lança o jogo pelo ``umu-run`` direto. Nunca levanta.

    O umu avulso não tem configuração por jogo: o Proton vem do ``PROTONPATH`` de quem o chama a
    cada lançamento. As pastas são as do XDG, a do usuário primeiro; o mesmo atalho numa pasta
    seguinte não conta de novo. Com ``lar``, só a pasta de atalhos dele.
    """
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
