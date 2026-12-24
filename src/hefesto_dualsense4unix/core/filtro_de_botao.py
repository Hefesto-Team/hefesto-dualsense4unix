from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from hefesto_dualsense4unix.core.ativacao_de_botao import (
    CAMPOS_DO_FILTRO,
    LIMIAR_DO_GATILHO,
    PARADA_S,
    campos_juntos,
    chave,
)
from hefesto_dualsense4unix.core.remapeamento_de_botao import (
    FORCA_CHEIA,
    GATILHOS,
    REMAPEAVEIS,
)

FILTRAVEIS: Final[tuple[str, ...]] = REMAPEAVEIS

PS_TRAVADO_DE_FABRICA_MS: Final = 600

FAIXA_DO_REPIQUE_MS: Final = (20, 1000)
FAIXA_DO_APERTO_MINIMO_MS: Final = (10, 500)
FAIXA_DO_PS_TRAVADO_MS: Final = (100, 3000)

CAMPOS: Final[tuple[str, ...]] = CAMPOS_DO_FILTRO

_ATRIBUTO_DA_MESA: Final = "_filtro_de_botao_da_mesa"
_ATRIBUTO_POR_PECA: Final = "_filtro_de_botao_por_peca"
_ATRIBUTO_DOS_ESTADOS: Final = "_filtro_de_botao_estados"

ESPACO_DA_JANELA: Final = "janela"


@dataclass(frozen=True)
class Filtro:
    repique_s: float = 0.0
    aperto_minimo_s: float = 0.0
    travar: frozenset[str] = frozenset()
    ps_travado_s: float = 0.0

    @property
    def liga(self) -> bool:
        return self.repique_s > 0 or self.aperto_minimo_s > 0 or bool(self.travar)

    @property
    def algum(self) -> bool:
        return self.liga or self.ps_travado_s > 0


def montar(secao: object, secao_da_peca: object = None) -> Filtro | None:
    campos = campos_juntos(secao, secao_da_peca)
    travar = [n for n in (campos.get("travar") or ()) if n in set(FILTRAVEIS)]
    filtro = Filtro(
        repique_s=_ms(campos.get("repique_ms"), FAIXA_DO_REPIQUE_MS),
        aperto_minimo_s=_ms(campos.get("aperto_minimo_ms"), FAIXA_DO_APERTO_MINIMO_MS),
        travar=frozenset(travar),
        ps_travado_s=_ms(campos.get("ps_travado_ms"), FAIXA_DO_PS_TRAVADO_MS),
    )
    return filtro if filtro.algum else None


def _ms(valor: object, faixa: tuple[int, int]) -> float:
    if isinstance(valor, bool) or not isinstance(valor, int | float) or valor <= 0:
        return 0.0
    return min(max(int(valor), faixa[0]), faixa[1]) / 1000.0


@dataclass
class _Fio:
    mao: bool = False
    desde: float = 0.0
    soltou_em: float | None = None
    ignorado: bool = False
    passa: bool = False


@dataclass
class FiltroDoControle:
    fios: dict[str, _Fio] = field(default_factory=dict)
    travados: set[str] = field(default_factory=set)
    parceiros: set[str] = field(default_factory=set)
    anterior: float | None = None

    def vazio(self) -> bool:
        return not self.travados and not any(f.mao or f.passa for f in self.fios.values())

    def passo(
        self,
        filtro: Filtro,
        botoes: frozenset[str],
        l2: int,
        r2: int,
        agora: float,
        soltos: frozenset[str] = frozenset(),
        da_abertura: frozenset[str] = frozenset(),
    ) -> tuple[frozenset[str], int, int, frozenset[str]]:
        intervalo = 0.0
        if self.anterior is not None:
            if agora - self.anterior > PARADA_S:
                self.fios.clear()
                self.travados.clear()
                self.parceiros.clear()
            else:
                intervalo = agora - self.anterior
        self.anterior = agora
        forca = {"l2": l2, "r2": r2}
        passam: dict[str, bool] = {}
        maos: set[str] = set()
        subiram: list[str] = []
        toques: set[str] = set()
        for nome in FILTRAVEIS:
            btn = GATILHOS.get(nome, nome)
            mao = btn in botoes or nome in botoes or (
                nome in forca and forca[nome] >= LIMIAR_DO_GATILHO)
            toque = (btn in soltos or nome in soltos) and not mao
            fio = self.fios.setdefault(nome, _Fio())
            antes = fio.passa
            passam[nome] = self._um(filtro, fio, mao, toque, agora, intervalo)
            if mao:
                maos.add(nome)
            if toque and passam[nome]:
                toques.add(nome)
            elif passam[nome] and not antes and btn not in da_abertura:
                subiram.append(nome)
        sai = self._travar(filtro, passam, subiram, toques)
        return self._saida(botoes, l2, r2, soltos, sai, passam, maos, toques)

    @staticmethod
    def _um(
        filtro: Filtro, fio: _Fio, mao: bool, toque: bool, agora: float, intervalo: float
    ) -> bool:
        if toque:
            ruim = (
                filtro.aperto_minimo_s > 0 and intervalo < filtro.aperto_minimo_s) or (
                filtro.repique_s > 0 and fio.soltou_em is not None
                and agora - fio.soltou_em < filtro.repique_s)
            fio.soltou_em = agora
            return not ruim
        if mao and not fio.mao:
            fio.desde = agora
            fio.ignorado = (
                filtro.repique_s > 0 and fio.soltou_em is not None
                and agora - fio.soltou_em < filtro.repique_s)
        elif not mao and fio.mao:
            fio.soltou_em = agora
        fio.mao = mao
        fio.passa = mao and not fio.ignorado and agora - fio.desde >= filtro.aperto_minimo_s
        return fio.passa

    def _travar(
        self, filtro: Filtro, passam: dict[str, bool], subiram: list[str], toques: set[str]
    ) -> set[str]:
        if not filtro.travar and not self.travados:
            return set()
        for nome in [*subiram, *sorted(toques)]:
            if nome in filtro.travar:
                self.travados.symmetric_difference_update({nome})
        for nome in [*subiram, *sorted(toques)]:
            if nome not in filtro.travar and self.travados:
                self.parceiros.add(nome)
        sai = set(self.travados)
        segurados = {p for p in self.parceiros if passam.get(p) and p not in toques}
        if self.parceiros and not segurados:
            self.travados.clear()
            self.parceiros.clear()
            return sai if toques else set()
        return sai

    @staticmethod
    def _saida(
        botoes: frozenset[str],
        l2: int,
        r2: int,
        soltos: frozenset[str],
        travados: set[str],
        passam: dict[str, bool],
        maos: set[str],
        toques: set[str],
    ) -> tuple[frozenset[str], int, int, frozenset[str]]:
        forca = {"l2": l2, "r2": r2}
        nossos = {*FILTRAVEIS, *GATILHOS.values()}
        saida = {b for b in botoes if b not in nossos}
        resto = {b for b in soltos if b not in nossos}
        for nome in FILTRAVEIS:
            btn = GATILHOS.get(nome, nome)
            if nome in toques:
                resto.add(btn)
            if nome in travados or (passam[nome] and nome not in toques):
                saida.add(btn)
            if nome in forca:
                if nome in maos and not passam[nome]:
                    forca[nome] = 0
                elif nome in travados and forca[nome] < LIMIAR_DO_GATILHO:
                    forca[nome] = FORCA_CHEIA
        return frozenset(saida), forca["l2"], forca["r2"], frozenset(resto)


def definir_ativo(
    dono: object,
    mesa: Filtro | None,
    por_peca: Mapping[str, Filtro | None] | None = None,
) -> None:
    if dono is None:
        return
    setattr(dono, _ATRIBUTO_DA_MESA, mesa)
    limpo = {chave(k): v for k, v in (por_peca or {}).items() if chave(k)}
    setattr(dono, _ATRIBUTO_POR_PECA, MappingProxyType(limpo))
    esquecer(dono)


def da_peca(dono: object, uniq: object) -> Filtro | None:
    mapa = getattr(dono, _ATRIBUTO_POR_PECA, None)
    if isinstance(mapa, Mapping) and uniq:
        k = chave(uniq)
        if k in mapa:
            valor = mapa[k]
            return valor if isinstance(valor, Filtro) and valor.algum else None
    mesa = getattr(dono, _ATRIBUTO_DA_MESA, None)
    return mesa if isinstance(mesa, Filtro) and mesa.algum else None


def alguma(dono: object) -> bool:
    mesa = getattr(dono, _ATRIBUTO_DA_MESA, None)
    if isinstance(mesa, Filtro) and mesa.liga:
        return True
    mapa = getattr(dono, _ATRIBUTO_POR_PECA, None)
    return isinstance(mapa, Mapping) and any(
        isinstance(v, Filtro) and v.liga for v in mapa.values())


def ps_travado_ms(dono: object, uniq: object) -> int:
    filtro = da_peca(dono, uniq)
    return round(filtro.ps_travado_s * 1000) if filtro is not None else 0


def _estados(dono: object) -> dict[tuple[str, str], FiltroDoControle]:
    valor = getattr(dono, _ATRIBUTO_DOS_ESTADOS, None)
    if not isinstance(valor, dict):
        valor = {}
        setattr(dono, _ATRIBUTO_DOS_ESTADOS, valor)
    return valor


def traduzir(
    dono: object,
    uniq: object,
    botoes: frozenset[str],
    l2: int,
    r2: int,
    agora: float,
    soltos: frozenset[str] = frozenset(),
    espaco: str = "",
    da_abertura: frozenset[str] = frozenset(),
) -> tuple[frozenset[str], int, int, frozenset[str]]:
    filtro = da_peca(dono, uniq)
    if filtro is None or not filtro.liga:
        return botoes, l2, r2, soltos
    estados = _estados(dono)
    estado = estados.setdefault((espaco, chave(uniq)), FiltroDoControle())
    return estado.passo(filtro, botoes, l2, r2, agora, soltos, da_abertura)


def apertos_das_bordas(
    dono: object, uniq: object, bordas: Iterable[tuple[str, bool, float]], agora: float
) -> dict[str, int] | None:
    filtro = da_peca(dono, uniq)
    if filtro is None or not (filtro.repique_s > 0 or filtro.aperto_minimo_s > 0):
        return None
    estado = _estados(dono).setdefault((ESPACO_DA_JANELA, chave(uniq)), FiltroDoControle())
    contam: dict[str, int] = {}

    def andar(nome: str, mao: bool, quando: float) -> None:
        fio = estado.fios.setdefault(nome, _Fio())
        antes = fio.passa
        if FiltroDoControle._um(filtro, fio, mao, False, quando, 0.0) and not antes:
            contam[nome] = contam.get(nome, 0) + 1

    for nome, apertou, quando in bordas:
        if not apertou and estado.fios.get(nome, _Fio()).mao:
            andar(nome, True, quando)
        andar(nome, apertou, quando)
    for nome, fio in list(estado.fios.items()):
        if fio.mao:
            andar(nome, True, max(agora, fio.desde))
    return contam


def esquecer(dono: object, uniq: object = None, espaco: str | None = None) -> None:
    if dono is None:
        return
    estados = getattr(dono, _ATRIBUTO_DOS_ESTADOS, None)
    if not isinstance(estados, dict):
        return
    alvo = None if uniq is None else chave(uniq)
    for par in list(estados):
        if (alvo is None or par[1] == alvo) and espaco in (None, par[0]):
            estados.pop(par, None)


def preso(dono: object, uniq: object) -> bool:
    alvo = chave(uniq)
    return any(not e.vazio() for (_, k), e in _estados(dono).items() if k == alvo)


__all__ = [
    "CAMPOS",
    "ESPACO_DA_JANELA",
    "FILTRAVEIS",
    "PS_TRAVADO_DE_FABRICA_MS",
    "Filtro",
    "FiltroDoControle",
    "alguma",
    "da_peca",
    "definir_ativo",
    "esquecer",
    "montar",
    "preso",
    "ps_travado_ms",
    "traduzir",
]
