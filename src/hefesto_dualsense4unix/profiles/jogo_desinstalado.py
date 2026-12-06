"""O perfil de jogo cujo jogo saiu do disco: quem o reconhece e quem o troca pelo padrão.

Leitura única para a aba Perfis (que esconde) e para o serviço (que troca o ativo). O catálogo é
memoizado pela assinatura da biblioteca, e o censo é relido só na mudança dessa assinatura. É
também o dono de «a biblioteca mudou»: com o dono do evento armado, cada assinatura se guarda
até uma das pastas lidas mudar, e quem quer saber na hora ouve :func:`ao_mexer_na_biblioteca`.
"""
from __future__ import annotations

import contextlib
import os
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

from hefesto_dualsense4unix.core import o_dono_do_evento as _ode

ESPERA_DEPOIS_DA_FALHA_S = 5.0

_NOMES_DOS_JOGOS: tuple[tuple[tuple[str, int], ...], dict[str, str]] | None = None
_FORA_DO_DISCO: tuple[object, frozenset[str]] | None = None


class FotoDoCatalogo(NamedTuple):
    """O catálogo de jogos desta máquina, perguntado UMA vez por tique."""

    nomes: dict[str, str]
    ofertas: list[Any]


def nomes_dos_jogos() -> dict[str, str]:
    """``{appid: nome}`` do disco, relido só quando a biblioteca muda."""
    global _NOMES_DOS_JOGOS
    from hefesto_dualsense4unix.integrations.jogos_locais import (
        catalogo_de_jogos,
        nomes_por_appid,
    )

    assinatura = _DA_STEAM()
    if _NOMES_DOS_JOGOS is not None and _NOMES_DOS_JOGOS[0] == assinatura:
        return _NOMES_DOS_JOGOS[1]
    nomes = nomes_por_appid(catalogo_de_jogos())
    _NOMES_DOS_JOGOS = (assinatura, nomes)
    return nomes


def ofertas_de_jogos(nomes: dict[str, str]) -> list[Any]:
    """Os jogos DESTA máquina, das duas origens; nunca levanta."""
    try:
        from hefesto_dualsense4unix.integrations.jogos_locais import (
            JogoLocal,
            jogos_de_janela,
            ofertas_do_campo_do_jogo,
        )

        return list(ofertas_do_campo_do_jogo(
            [JogoLocal(appid=appid, nome=nome, fonte="steam") for appid, nome in nomes.items()],
            jogos_de_janela()))
    except Exception:
        return []


def foto_do_catalogo() -> FotoDoCatalogo:
    """As duas perguntas ao catálogo, uma vez cada; nunca levanta."""
    try:
        nomes = nomes_dos_jogos()
    except Exception:
        nomes = {}
    return FotoDoCatalogo(nomes=nomes, ofertas=ofertas_de_jogos(nomes))


def chaves_fora_do_disco() -> frozenset[str]:
    """Os jogos que o censo sabe desinstalados, relidos só quando a biblioteca muda."""
    global _FORA_DO_DISCO
    try:
        from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

        assinatura = _DOS_LANCADORES()
        if _FORA_DO_DISCO is None or _FORA_DO_DISCO[0] != assinatura:
            _FORA_DO_DISCO = (assinatura, censo.chaves_de_janela_fora_do_disco())
        return _FORA_DO_DISCO[1]
    except Exception:
        return frozenset()


def appids_da_steam_lidos() -> frozenset[str] | None:
    """Os appids com manifesto em TODA biblioteca; ``None`` se alguma não se alcançou.

    A biblioteca de um disco desmontado, o `libraryfolders.vdf` ilegível e a pasta que não se
    lista dizem ``None``: sem a biblioteca inteira lida, nenhum jogo da Steam sai.
    """
    try:
        from hefesto_dualsense4unix.integrations.jogos_locais import appids_instalados_na_steam

        return appids_instalados_na_steam()
    except Exception:
        return None


def jogo_fora_do_disco(prof: Any, foto: FotoDoCatalogo, instalados: frozenset[str] | None,
                       fora: frozenset[str]) -> bool:
    """O perfil é de jogo que o censo sabe desinstalado; ``instalados`` ``None``: Steam não lida."""
    from hefesto_dualsense4unix.integrations.jogos_locais import jogo_da_janela
    from hefesto_dualsense4unix.profiles.simple_match import (
        detect_simple_preset,
        normalize_appid,
        simple_extra,
    )

    match = getattr(prof, "match", None)
    if match is None:
        return False
    preset = detect_simple_preset(match)
    chave = simple_extra(match)
    if preset == "steam_game":
        appid = normalize_appid(chave)
        if appid is None or instalados is None or appid in foto.nomes or appid in instalados:
            return False
        return not any(normalize_appid(str(getattr(j, "chave", "") or "")) == appid
                       for j in foto.ofertas)
    if preset in ("game", "janela") and chave:
        return chave.casefold() in fora and jogo_da_janela(chave, foto.ofertas) is None
    return False


def casa_a_janela(prof: Any, janela: str) -> bool:
    """O perfil casa a janela de outro app em cena: o jogo dele está aberto, e o censo erra."""
    try:
        return bool(janela) and bool(prof.matches({"wm_class": janela}))
    except Exception:
        return False


def fora_do_disco(todos: list[Any], foto: FotoDoCatalogo, janela: str = "") -> list[Any]:
    """Os perfis de jogo que o censo sabe desinstalado; sem a Steam lida inteira, nenhum."""
    instalados = appids_da_steam_lidos() if foto.nomes else None
    fora = chaves_fora_do_disco()
    return [p for p in todos
            if jogo_fora_do_disco(p, foto, instalados, fora) and not casa_a_janela(p, janela)]


def _sem_escrita(_nome: str, mascara: int) -> bool:
    """O filtro da pasta cuja assinatura é o mtime: só o nome que entra ou sai a muda."""
    return mascara != _ode.IN_CLOSE_WRITE


def _linhas_com_caminho(valor: object) -> Iterator[tuple[str, object]]:
    """As linhas ``(caminho absoluto, impressão, ...)`` de uma assinatura, em qualquer fundura."""
    if not isinstance(valor, tuple):
        return
    if len(valor) >= 2 and isinstance(valor[0], str) and valor[0].startswith("/"):
        yield valor[0], valor[1]
        return
    for item in valor:
        yield from _linhas_com_caminho(item)


def _olhar(dono: _ode.DonoDoEvento, caminho: str, impressao: object) -> str | None:
    """Põe ``caminho`` sob o olhar do dono, e devolve a pasta olhada; None = não se deixou olhar.

    A `steamapps` (impressão = os nomes dos manifestos) se olha com o filtro próprio; a pasta, por
    dentro, pelos nomes que entram e saem; o arquivo, e o que ainda não existe, pela pasta mais
    próxima que existe, com o nome do degrau seguinte por prefixo.
    """
    alvo = Path(caminho)
    if isinstance(impressao, frozenset):
        from hefesto_dualsense4unix.integrations.jogos_locais import filtro_dos_manifestos

        return caminho if dono.olhar_a_pasta(caminho, "", filtro_dos_manifestos(caminho)) else None
    if alvo.is_dir():
        return caminho if dono.olhar_a_pasta(caminho, "", _sem_escrita) else None
    degrau = alvo.name
    pai = alvo.parent
    while not pai.is_dir() and pai != pai.parent:
        degrau, pai = pai.name, pai.parent
    return str(pai) if dono.olhar_a_pasta(str(pai), degrau) else None


_AO_MEXER: list[Callable[[], None]] = []
_OUVIDAS: dict[int, set[str]] = {}
_OUVIDAS_TRAVA = threading.Lock()
_ode.ao_desarmar(_OUVIDAS.clear)


def ao_mexer_na_biblioteca(ouvinte: Callable[[], None]) -> Callable[[], None]:
    """Chama ``ouvinte`` quando uma pasta de onde uma assinatura daqui lê muda, de qualquer fio
    e sob a trava do dono do evento: não pode demorar. Devolve quem solta."""
    with _OUVIDAS_TRAVA:
        _AO_MEXER.append(ouvinte)

    def soltar() -> None:
        with _OUVIDAS_TRAVA, contextlib.suppress(ValueError):
            _AO_MEXER.remove(ouvinte)

    return soltar


def _mexeu() -> None:
    for ouvinte in list(_AO_MEXER):
        with contextlib.suppress(Exception):
            ouvinte()


def _ouvir(dono: _ode.DonoDoEvento, pastas: Iterable[str]) -> None:
    with _OUVIDAS_TRAVA:
        ouvidas = _OUVIDAS.setdefault(dono.epoca, set())
        novas = [p for p in pastas if p not in ouvidas]
        ouvidas.update(novas)
    for pasta in novas:
        dono.ouvir_a_pasta(pasta, _mexeu)


class PeloEvento:
    """Um valor caro do disco, guardado enquanto o dono do evento diz que as pastas não mudaram.

    As pastas saem das linhas com caminho do próprio valor, ou de ``caminhos`` (o valor que não as
    diz). Sem dono armado (a janela, a linha de comando) ou com uma pasta que não se deixa olhar,
    calcula a cada pergunta, como antes. A ficha se tira antes do cálculo: a mudança no meio dele
    aparece na pergunta seguinte.
    """

    def __init__(self, calcular: Callable[[], Any],
                 caminhos: Callable[[], Iterable[str]] | None = None) -> None:
        self._calcular = calcular
        self._caminhos = caminhos
        self._trava = threading.Lock()
        self._epoca = -1
        self._pastas: tuple[str, ...] | None = None
        self._ficha: tuple[int, ...] | None = None
        self._valor: Any = None
        _ode.ao_desarmar(self.esquecer)

    def esquecer(self) -> None:
        """A próxima pergunta calcula do disco."""
        with self._trava:
            self._pastas = None
            self._ficha = None

    def _a_ficha(self, dono: _ode.DonoDoEvento, pastas: tuple[str, ...]) -> tuple[int, ...] | None:
        return dono.ficha(*((p, _ode.NOMES) for p in pastas))

    def __call__(self) -> Any:
        dono = _ode.dono_armado()
        if dono is None:
            return self._calcular()
        with self._trava:
            antes = None
            if self._epoca == dono.epoca and self._pastas is not None:
                antes = self._a_ficha(dono, self._pastas)
                if antes is not None and antes == self._ficha:
                    return self._valor
            valor = self._calcular()
            linhas = ([(c, None) for c in self._caminhos()] if self._caminhos is not None
                      else list(_linhas_com_caminho(valor)))
            olhadas = [_olhar(dono, c, impressao) for c, impressao in linhas]
            if not linhas or None in olhadas:
                self._pastas = None
                return valor
            pastas = tuple(sorted({p for p in olhadas if p is not None}))
            if pastas != self._pastas or antes is None:
                antes = self._a_ficha(dono, pastas)
            _ouvir(dono, pastas)
            self._epoca, self._pastas, self._ficha, self._valor = dono.epoca, pastas, antes, valor
            return valor


def _assinatura_da_steam() -> object:
    from hefesto_dualsense4unix.integrations import jogos_locais

    return jogos_locais.assinatura_da_biblioteca()


def _assinatura_dos_lancadores() -> object:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores

    return censo_dos_lancadores.assinatura_das_bibliotecas()


def _assinatura_dos_atalhos() -> object:
    from hefesto_dualsense4unix.integrations import jogos_locais

    return jogos_locais.assinatura_dos_atalhos()


def _lancadores_sem_perfil() -> object:
    from hefesto_dualsense4unix.profiles import loader

    return loader.lancadores_sem_perfil_por_jogo()


def _caminho_da_maquina() -> list[str]:
    from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina

    return [os.path.normpath(str(caminho_da_maquina()))]


_DA_STEAM = PeloEvento(_assinatura_da_steam)
_DOS_LANCADORES = PeloEvento(_assinatura_dos_lancadores)
_DOS_ATALHOS = PeloEvento(_assinatura_dos_atalhos)
_DA_MAQUINA = PeloEvento(_lancadores_sem_perfil, _caminho_da_maquina)


def esquecer_as_assinaturas() -> None:
    """A rede de último recurso: a próxima pergunta de cada assinatura vai ao disco."""
    for memoria in (_DA_STEAM, _DOS_LANCADORES, _DOS_ATALHOS, _DA_MAQUINA):
        memoria.esquecer()


def assinatura_das_bibliotecas() -> tuple[object, ...]:
    """A impressão barata das bibliotecas: muda quando um jogo entra ou sai.

    Com o dono do evento armado, a guardada volta sem tocar o disco enquanto nenhuma das pastas
    lidas mudou.
    """
    return (_DA_STEAM(), _DOS_LANCADORES())


def assinatura_da_semeadura() -> tuple[object, ...]:
    """O que decide semear os perfis de jogo: as bibliotecas, os atalhos `.desktop` e os
    lançadores com «Cada jogo ganha o seu perfil» desligado, cada um guardado pelo evento."""
    return (*assinatura_das_bibliotecas(), _DOS_ATALHOS(), _DA_MAQUINA())


class VigiaDoPadrao:
    """O serviço troca o perfil ativo de jogo desinstalado pelo padrão, uma vez, sem laço.

    ``decidir`` só olha o disco quando a assinatura das bibliotecas, o perfil ativo ou a janela em
    cena mudam; com o dono do evento armado, a pergunta repetida custa a ficha das pastas e a
    comparação da chave. Uma troca recusada volta a sair
    `ESPERA_DEPOIS_DA_FALHA_S` segundos depois.
    """

    def __init__(self) -> None:
        self._chave: tuple[object, ...] | None = None
        self._falhou_em: float | None = None

    def decidir(self, ativo: str, perfis: list[Any], janela: str = "") -> bool:
        """O perfil ativo é de jogo fora do disco e não há janela dele em cena."""
        if not ativo:
            self._chave = None
            return False
        if (self._falhou_em is not None
                and time.monotonic() - self._falhou_em < ESPERA_DEPOIS_DA_FALHA_S):
            return False
        try:
            chave = (assinatura_das_bibliotecas(), ativo, janela)
        except Exception:
            return False
        if chave == self._chave:
            return False
        self._chave = chave
        self._falhou_em = None
        alvo = [p for p in perfis if str(getattr(p, "name", "") or "") == ativo]
        if not alvo:
            return False
        return bool(fora_do_disco(alvo, foto_do_catalogo(), janela))

    def falhou(self) -> None:
        """A troca não assumiu: a chave se esquece e a próxima tentativa sai depois da espera."""
        self._chave = None
        self._falhou_em = time.monotonic()
