from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe
from hefesto_dualsense4unix.integrations import proton_pin
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
from hefesto_dualsense4unix.utils.leitura_pela_assinatura import LeituraPelaAssinatura

if TYPE_CHECKING:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import BibliotecaDoLancador

FORMATO = 1

LISTAS: tuple[str, ...] = ("pino", "atalho")

_STEAM_APP = re.compile(r"^steam_app_(\d+)$")

PREFIXO_DO_EMULADOR = "emulador:"


def caminho(config_home: Path | None = None) -> Path:
    return cpe.caminho_da_lista(config_home)


def appid_da_chave(chave: str) -> str | None:
    m = _STEAM_APP.match(chave.strip())
    return m.group(1) if m else None


@dataclass(frozen=True)
class Entrada:
    chave: str
    lancador: str
    nome: str
    quando: str
    nota: str = ""
    escritas: tuple[str, ...] = field(default_factory=tuple)
    janelas: tuple[str, ...] = field(default_factory=tuple)
    heroic: tuple[cpe.CopiaDoJogo, ...] = field(default_factory=tuple)
    lutris: tuple[cpe.YmlDoJogo, ...] = field(default_factory=tuple)


_TIRAR: dict[str, Callable[[str], str]] = {
    "pino": proton_pin.devolver_ao_pino,
    "atalho": slo.desmarcar_jogo_sem_wrapper,
}


class _ArquivoTortoError(Exception):
    ...


def _ler_cru(destino: Path) -> list[Entrada]:
    try:
        texto = destino.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    try:
        dado = json.loads(texto)
        jogos = dado["jogos"]
        return [
            Entrada(
                chave=str(j["chave"]),
                lancador=str(j.get("lancador", "")),
                nome=str(j.get("nome", "")),
                quando=str(j.get("quando", "")),
                nota=str(j.get("nota", "")),
                escritas=tuple(x for x in j.get("escritas", ()) if x in LISTAS),
                janelas=tuple(str(x) for x in j.get("janelas", ()) if str(x).strip()),
                heroic=tuple(c for c in (cpe.CopiaDoJogo.de_dado(x)
                                         for x in j.get("heroic", ())) if c),
                lutris=tuple(y for y in (cpe.YmlDoJogo.de_dado(x)
                                         for x in j.get("lutris", ())) if y),
            )
            for j in jogos
        ]
    except (ValueError, KeyError, TypeError) as exc:
        raise _ArquivoTortoError(str(exc)) from exc


def _como_dado(e: Entrada) -> dict[str, object]:
    dado: dict[str, object] = asdict(e)
    dado.pop("heroic", None)
    dado.pop("lutris", None)
    if e.heroic:
        dado["heroic"] = [c.como_dado() for c in e.heroic]
    if e.lutris:
        dado["lutris"] = [y.como_dado() for y in e.lutris]
    return dado


def _gravar(destino: Path, entradas: list[Entrada]) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    corpo = json.dumps(
        {"formato": FORMATO, "jogos": [_como_dado(e) for e in entradas]},
        ensure_ascii=False, indent=2,
    ) + "\n"
    fd, provisorio = tempfile.mkstemp(dir=destino.parent, prefix=".lista_de_exclusao.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as saida:
            saida.write(corpo)
        os.replace(provisorio, destino)
    except BaseException:
        Path(provisorio).unlink(missing_ok=True)
        raise


_LISTA_PELA_ASSINATURA: LeituraPelaAssinatura[list[Entrada]] = LeituraPelaAssinatura(
    _ler_cru, copiar=list
)
_ode.ao_desarmar(_LISTA_PELA_ASSINATURA.esquecer)


def _ler_para_o_tique(config_home: Path | None = None) -> list[Entrada]:
    if not _ode.armado():
        return ler(config_home)
    try:
        return _LISTA_PELA_ASSINATURA.ler(caminho(config_home))
    except (_ArquivoTortoError, OSError):
        return []


def ler(config_home: Path | None = None) -> list[Entrada]:
    try:
        return _ler_cru(caminho(config_home))
    except (_ArquivoTortoError, OSError):
        return []


def e_caixa(chave: str) -> bool:
    return chave.strip().startswith(PREFIXO_DO_EMULADOR)


def o_que_a_carona_pula(config_home: Path | None = None) -> cpe.NaExclusao:
    entradas = ler(config_home)
    return cpe.NaExclusao(
        caixas=frozenset(j.casefold() for e in entradas if e_caixa(e.chave)
                         for j in e.janelas),
        copias=tuple(c for e in entradas for c in e.heroic),
        ymls=tuple(y for e in entradas for y in e.lutris))


def anotar_os_ymls(ymls: Iterable[cpe.YmlDoJogo], config_home: Path | None = None) -> str:
    novos = {y.arquivo: y for y in ymls}
    if not novos:
        return "nada"
    destino = caminho(config_home)
    with cpe.trava_da_lista(destino) as na_mao:
        return _anotar_na_trava(destino, novos) if na_mao else "ocupada"


def _anotar_na_trava(destino: Path, novos: dict[str, cpe.YmlDoJogo]) -> str:
    try:
        atuais = _ler_cru(destino)
    except (_ArquivoTortoError, OSError):
        return "erro"
    mudou = False
    saida: list[Entrada] = []
    for e in atuais:
        if any(y.arquivo in novos for y in e.lutris):
            e = replace(e, lutris=tuple(novos.get(y.arquivo, y) for y in e.lutris))
            mudou = True
        saida.append(e)
    if not mudou:
        return "nada"
    try:
        _gravar(destino, saida)
    except OSError:
        return "erro"
    return "feito"


_MORADORES_DO_HEROIC = "installed_games"

_DIVIDIDOS_DITOS: set[tuple[str, int, bool]] = set()


def _resolvido(caminho: str | Path) -> Path | None:
    try:
        return Path(caminho).expanduser().resolve()
    except (OSError, RuntimeError):  # pragma: no cover
        return None


def _o_censo_do_heroic(casa: Path) -> BibliotecaDoLancador | None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    try:
        return censo._heroic(casa)
    except Exception:
        return None


def _responde_pelo_instalado(biblioteca: BibliotecaDoLancador | None) -> bool:
    return biblioteca is not None and bool(biblioteca.jogos) and not biblioteca.erros


def _moradores(prefixo: Path, casa: Path) -> set[str]:
    return _moradores_e_o_censo(prefixo, casa)[0]


def _moradores_e_o_censo(prefixo: Path, casa: Path) -> tuple[set[str], bool]:
    biblioteca = _o_censo_do_heroic(casa)
    leu = _responde_pelo_instalado(biblioteca)
    desinstalados = ({j.chave for j in biblioteca.jogos if not j.instalado}
                     if leu and biblioteca is not None else set())
    fora: set[str] = set()
    try:
        anotados = json.loads((prefixo / _MORADORES_DO_HEROIC).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        anotados = []
    fora.update(str(a) for a in (anotados if isinstance(anotados, list) else ())
                if isinstance(a, str) and a)
    try:
        global_ = json.loads((casa / "config.json").read_text(encoding="utf-8"))
        padrao = global_.get("defaultSettings", {}).get("winePrefix")
    except (OSError, ValueError, AttributeError):
        padrao = None
    e_o_global = isinstance(padrao, str) and padrao.strip() != "" and (
        _resolvido(padrao.strip()) == prefixo)
    com_copia: set[str] = set()
    pasta = casa / "GamesConfig"
    for arquivo in sorted(pasta.glob("*.json")) if pasta.is_dir() else ():
        try:
            dado = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        jogo = dado.get(arquivo.stem) if isinstance(dado, dict) else None
        if not isinstance(jogo, dict):
            continue
        com_copia.add(arquivo.stem)
        proprio = jogo.get("winePrefix")
        if isinstance(proprio, str) and proprio.strip():
            if _resolvido(proprio.strip()) == prefixo:
                fora.add(arquivo.stem)
        elif e_o_global:
            fora.add(arquivo.stem)
    if e_o_global and biblioteca is not None:
        fora.update(j.chave for j in biblioteca.jogos
                    if j.instalado and j.chave not in com_copia)
    return fora - desinstalados, leu


def prefixos_excluidos(config_home: Path | None = None) -> frozenset[Path]:
    excluidos: dict[Path, set[str]] = {}
    candidatos: dict[Path, Path] = {}
    for e in ler(config_home):
        for c in e.heroic:
            casa = Path(c.arquivo).parent.parent
            excluidos.setdefault(casa, set()).add(c.app)
            if c.prefixo.strip():
                real = _resolvido(c.prefixo.strip())
                if real is not None:
                    candidatos.setdefault(real, casa)
    fora: set[Path] = set()
    for prefixo, casa in candidatos.items():
        moradores, leu = _moradores_e_o_censo(prefixo, casa)
        if moradores <= excluidos.get(casa, set()):
            fora.add(prefixo)
            continue
        dito = (str(prefixo), len(moradores), leu)
        if dito not in _DIVIDIDOS_DITOS:
            _DIVIDIDOS_DITOS.add(dito)
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.utils.logging_config import get_logger

                campos: dict[str, object] = {"moradores": len(moradores),
                                             "prefixo": prefixo.name}
                if not leu:
                    campos["sem_censo"] = 1
                get_logger(__name__).info("exclusao_prefixo_dividido", **campos)
    return frozenset(fora)


def appids(config_home: Path | None = None) -> list[str]:
    return [a for a in (appid_da_chave(e.chave) for e in ler(config_home)) if a]


def contem(chave: str, config_home: Path | None = None) -> bool:
    alvo = chave.strip()
    if not alvo:
        return False
    dobrado = alvo.casefold()
    return any(
        e.chave == alvo or any(j.casefold() == dobrado for j in e.janelas)
        for e in _ler_para_o_tique(config_home)
    )


def tirar(chave: str, *, config_home: Path | None = None, lar: Path | None = None) -> str:
    alvo = chave.strip()
    destino = caminho(config_home)
    with cpe.trava_da_lista(destino) as na_mao:
        return _tirar_na_trava(alvo, destino, lar) if na_mao else "ocupada"


def _tirar_na_trava(alvo: str, destino: Path, lar: Path | None) -> str:
    try:
        atuais = _ler_cru(destino)
    except _ArquivoTortoError:
        return "ilegivel"
    except OSError:
        return "erro"
    achada = next((e for e in atuais if e.chave == alvo), None)
    if achada is None:
        return "nao_estava"
    appid = appid_da_chave(alvo)
    if appid is not None:
        for lista in achada.escritas:
            if _TIRAR[lista](appid) not in ("removido", "nao_estava"):
                return "erro"
    if cpe.devolver_ao_jogo_do_heroic(achada.heroic) == "erro":
        return "erro"
    if cpe.devolver_ao_jogo_do_lutris(achada.lutris) == "erro":
        return "erro"
    try:
        _gravar(destino, [e for e in atuais if e.chave != alvo])
    except OSError:
        return "erro"
    if e_caixa(alvo):
        cpe.curar_todas_as_estradas(lar=lar)
    return "removido"


__all__ = [
    "LISTAS",
    "PREFIXO_DO_EMULADOR",
    "Entrada",
    "appid_da_chave",
    "appids",
    "caminho",
    "contem",
    "e_caixa",
    "ler",
    "o_que_a_carona_pula",
    "prefixos_excluidos",
    "tirar",
]
