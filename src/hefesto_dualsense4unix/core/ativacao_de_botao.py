from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

from hefesto_dualsense4unix.core.remapeamento_de_botao import (
    DO_EDGE,
    FORCA_CHEIA,
    GATILHOS,
    REMAPEAVEIS,
)

ATIVAVEIS: Final[tuple[str, ...]] = REMAPEAVEIS

NOME_DO_GATILHO: Final[Mapping[str, str]] = MappingProxyType(
    {botao: nome for nome, botao in GATILHOS.items()})

LIMIAR_DO_GATILHO: Final = 30
LIMIAR_DO_GATILHO_SOLTO: Final = LIMIAR_DO_GATILHO // 2

PULSO_S: Final = 0.06

PARADA_S: Final = 1.0

LONGO_S: Final = 0.5
DUPLO_S: Final = 0.3
REPETE_APOS_S: Final = 0.5
REPETE_POR_SEGUNDO: Final = 6
FAIXA_DO_LONGO_MS: Final = (150, 3000)
FAIXA_DO_DUPLO_MS: Final = (100, 1000)
FAIXA_DO_ATRASO_MS: Final = (100, 3000)
FAIXA_DA_TAXA: Final = (1, 20)

_ATRIBUTO_DA_MESA: Final = "_ativacao_de_botao_da_mesa"
_ATRIBUTO_POR_PECA: Final = "_ativacao_de_botao_por_peca"
_ATRIBUTO_DOS_ESTADOS: Final = "_ativacao_de_botao_estados"
_ATRIBUTO_DOS_RELOGIOS: Final = "_ativacao_de_botao_relogios"
_ATRIBUTO_DA_GRAVACAO: Final = "_ativacao_de_botao_gravacao"
_ATRIBUTO_DO_TESTE: Final = "_ativacao_de_botao_teste"
_ATRIBUTO_DOS_ATALHOS: Final = "_ativacao_de_botao_atalhos"
_ATRIBUTO_DOS_APERTOS_DO_ATALHO: Final = "_ativacao_de_botao_apertos_do_atalho"

APERTO_LONGO: Final = "Aperto longo"
APERTO_CURTO: Final = "Aperto curto"
BOTAO_DO_DETECTOR: Final = "ps"

SEGURA_S: Final = 0.04
INTERVALO_MINIMO_S: Final = 0.05
PAUSA_DA_VOLTA_S: Final = 0.1
MAXIMO_DE_PASSOS: Final = 32
MAXIMO_DA_GRAVACAO_S: Final = 30.0
MAXIMO_DO_INTERVALO_MS: Final = 5000

JEITOS: Final[tuple[str, ...]] = ("uma_vez", "repete", "alterna")
RITMOS: Final[Mapping[str, float]] = MappingProxyType(
    {"gravado": 1.0, "rapido": 0.5, "devagar": 2.0})

_VAZIO: Final[Mapping[str, str]] = MappingProxyType({})


@dataclass(frozen=True)
class Sequencia:
    passos: tuple[tuple[str, float], ...]
    jeito: str = "uma_vez"

    @property
    def fim(self) -> float:
        return (self.passos[-1][1] if self.passos else 0.0) + SEGURA_S

    @property
    def periodo(self) -> float:
        return self.fim + PAUSA_DA_VOLTA_S


@dataclass(frozen=True)
class Ativacao:
    alternar: frozenset[str] = frozenset()
    repetir: frozenset[str] = frozenset()
    longo: Mapping[str, str] = field(default_factory=lambda: _VAZIO)
    duplo: Mapping[str, str] = field(default_factory=lambda: _VAZIO)
    longo_s: float = LONGO_S
    duplo_s: float = DUPLO_S
    repete_apos_s: float = REPETE_APOS_S
    repete_por_segundo: int = REPETE_POR_SEGUNDO
    sequencia: Mapping[str, Sequencia] = field(default_factory=dict)

    @property
    def nomes(self) -> frozenset[str]:
        return (self.alternar | self.repetir | frozenset(self.longo) | frozenset(self.duplo)
                | frozenset(self.sequencia))

    @property
    def liga(self) -> bool:
        return bool(self.nomes)


CAMPOS: Final[tuple[str, ...]] = (
    "alternar", "repetir", "longo", "duplo", "longo_ms", "duplo_ms",
    "repete_apos_ms", "repete_por_segundo", "sequencia",
)


CAMPOS_DO_FILTRO: Final[tuple[str, ...]] = (
    "repique_ms", "aperto_minimo_ms", "travar", "ps_travado_ms")


def recusar(
    alternar: Iterable[str], repetir: Iterable[str],
    longo: Mapping[str, str], duplo: Mapping[str, str],
    travar: Iterable[str] = (),
    sequencia: Mapping[str, Any] | None = None,
) -> str | None:
    conhecidos = set(ATIVAVEIS)
    travar = list(travar)
    sequencia = sequencia or {}
    passos_da = {b: [p for p, _ in passos_de(v)] for b, v in sequencia.items()}
    nomes = [*alternar, *repetir, *longo, *longo.values(), *duplo, *duplo.values(), *travar,
             *(b for b in sequencia if b not in DO_EDGE),
             *(p for lista in passos_da.values() for p in lista)]
    fora = sorted({n for n in nomes if n not in conhecidos})
    if fora:
        return f"botão que o modo não alcança: {', '.join(fora)}"
    a, r, t = set(alternar), set(repetir), set(travar)
    g = set(longo) | set(duplo)
    q = set(sequencia)
    junto = sorted((a & r) | (a & g) | (r & g) | (t & (a | r | g)) | (q & (a | r | g | t)))
    if junto:
        return ("um botão tem um modo só (alternar, repetir, gesto, travar ou sequência): "
                f"{', '.join(junto)}")
    sozinho = sorted(b for b, d in [*longo.items(), *duplo.items()] if b == d)
    if sozinho:
        return f"o gesto de {sozinho[0]} não pode disparar o próprio {sozinho[0]}"
    vazia = sorted(b for b, lista in passos_da.items() if not lista)
    if vazia:
        return f"a sequência de {vazia[0]} está vazia"
    longa = sorted(b for b, lista in passos_da.items() if len(lista) > MAXIMO_DE_PASSOS)
    if longa:
        return f"a sequência de {longa[0]} passa de {MAXIMO_DE_PASSOS} passos"
    return None


def campos_juntos(secao: object, secao_da_peca: object = None) -> dict[str, Any]:
    todos = (*CAMPOS, *CAMPOS_DO_FILTRO)
    da_peca_ = escritos(secao_da_peca, todos)
    campos = {**escritos(secao, todos), **da_peca_}
    if recusar(
        campos.get("alternar") or (), campos.get("repetir") or (),
        campos.get("longo") or {}, campos.get("duplo") or {}, campos.get("travar") or (),
        campos.get("sequencia") or {},
    ):
        return da_peca_
    return campos


def montar(secao: object, secao_da_peca: object = None) -> Ativacao | None:
    campos = campos_juntos(secao, secao_da_peca)
    if not campos:
        return None
    ativacao = Ativacao(
        alternar=frozenset(campos.get("alternar") or ()),
        repetir=frozenset(campos.get("repetir") or ()),
        longo=MappingProxyType(dict(campos.get("longo") or {})),
        duplo=MappingProxyType(dict(campos.get("duplo") or {})),
        longo_s=_ms(campos.get("longo_ms"), LONGO_S, FAIXA_DO_LONGO_MS),
        duplo_s=_ms(campos.get("duplo_ms"), DUPLO_S, FAIXA_DO_DUPLO_MS),
        repete_apos_s=_ms(campos.get("repete_apos_ms"), REPETE_APOS_S, FAIXA_DO_ATRASO_MS),
        repete_por_segundo=_taxa(campos.get("repete_por_segundo")),
        sequencia=MappingProxyType(
            {b: pronta_para_tocar(v) for b, v in (campos.get("sequencia") or {}).items()}),
    )
    return ativacao if ativacao.liga else None


def escritos(secao: object, campos: tuple[str, ...] = CAMPOS) -> dict[str, Any]:
    if secao is None:
        return {}
    dito = getattr(secao, "model_fields_set", None)
    nomes = campos if dito is None else tuple(n for n in campos if n in dito)
    return {n: getattr(secao, n) for n in nomes if hasattr(secao, n)}


def _ms(valor: object, padrao: float, faixa: tuple[int, int]) -> float:
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        return padrao
    return min(max(int(valor), faixa[0]), faixa[1]) / 1000.0


def _taxa(valor: object) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        return REPETE_POR_SEGUNDO
    return min(max(int(valor), FAIXA_DA_TAXA[0]), FAIXA_DA_TAXA[1])


def _campo(obj: object, nome: str, padrao: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(nome, padrao)
    return getattr(obj, nome, padrao)


def passos_de(sequencia: object) -> list[tuple[str, int]]:
    return [(str(_campo(p, "botao", "")), int(_campo(p, "ms", 0) or 0))
            for p in (_campo(sequencia, "passos", None) or ())]


def pronta_para_tocar(sequencia: object) -> Sequencia:
    fator = RITMOS.get(str(_campo(sequencia, "ritmo", "gravado")), 1.0)
    jeito = str(_campo(sequencia, "jeito", "uma_vez"))
    quando, agora = [], 0.0
    lista = passos_de(sequencia)
    for i, (botao, ms) in enumerate(lista):
        quando.append((botao, agora))
        if i + 1 < len(lista):
            gap = min(max(ms, 0), MAXIMO_DO_INTERVALO_MS) / 1000.0 * fator
            agora += 0.0 if ms <= 0 else max(gap, INTERVALO_MINIMO_S)
    return Sequencia(tuple(quando), jeito if jeito in JEITOS else "uma_vez")


def sequencia_em_texto(sequencia: object) -> str:
    passos = ",".join(f"{b}:{ms}" for b, ms in passos_de(sequencia))
    jeito, ritmo = _campo(sequencia, "jeito", "uma_vez"), _campo(sequencia, "ritmo", "gravado")
    return f"{passos}|{jeito}|{ritmo}"


def sequencia_do_texto(texto: str) -> dict[str, Any]:
    passos_, _, resto = texto.partition("|")
    jeito, _, ritmo = resto.partition("|")
    passos = []
    for item in filter(None, passos_.split(",")):
        botao, _, ms = item.partition(":")
        passos.append({"botao": botao, "ms": int(ms or 0)})
    return {"passos": passos, "jeito": jeito or "uma_vez", "ritmo": ritmo or "gravado"}


@dataclass
class _Botao:
    baixo: bool = False
    da_abertura: bool = False
    desde: float = 0.0
    ligado: bool = False
    segurado: bool = False
    longo: bool = False
    segundo: bool = False
    espera_ate: float | None = None
    pulso_ate: float = float("-inf")
    pulso_nome: str = ""
    volta_desde: float | None = None
    proximo: int = 0
    segurando: list[list[Any]] = field(default_factory=list)


@dataclass
class _Relogio:
    desde: float = 0.0
    quem: dict[str, tuple[float, float, int]] = field(default_factory=dict)

    def segurar(
        self, uniq: str, apos: float, por_segundo: int, agora: float,
    ) -> tuple[float, float, int]:
        self._esquecer_os_parados(agora)
        if not self.quem:
            self.desde = agora
        self.quem[uniq] = (agora, apos, por_segundo)
        primeiro = next(iter(self.quem.values()))
        return self.desde, primeiro[1], max(r for _, _, r in self.quem.values())

    def soltar(self, uniq: str, agora: float) -> None:
        self.quem.pop(uniq, None)
        self._esquecer_os_parados(agora)

    def _esquecer_os_parados(self, agora: float) -> None:
        for uniq in [u for u, (visto, _, _) in self.quem.items() if agora - visto > PARADA_S]:
            del self.quem[uniq]


class AtivacaoDoControle:
    __slots__ = ("anterior", "botoes")

    def __init__(self) -> None:
        self.botoes: dict[str, _Botao] = {}
        self.anterior: float | None = None

    def vazio(self) -> bool:
        return not any(
            b.ligado or b.baixo or b.espera_ate is not None or b.volta_desde is not None
            for b in self.botoes.values())

    def passo(
        self,
        ativacao: Ativacao,
        botoes: frozenset[str],
        l2: int,
        r2: int,
        agora: float,
        soltos: frozenset[str] = frozenset(),
        relogios: dict[str, _Relogio] | None = None,
        uniq: str = "",
        da_abertura: frozenset[str] = frozenset(),
    ) -> tuple[frozenset[str], int, int, frozenset[str]]:
        if self.anterior is not None and agora - self.anterior > PARADA_S:
            self.botoes.clear()
        self.anterior = agora
        nomes = ativacao.nomes
        for velho in [n for n in self.botoes if n not in nomes]:
            del self.botoes[velho]
        if not nomes:
            return botoes, l2, r2, soltos
        forca = {"l2": l2, "r2": r2}
        saida = set(botoes)
        resto = set(soltos)
        quer: dict[str, int] = {}
        for nome in sorted(nomes):
            btn = GATILHOS.get(nome, nome)
            fisico = btn in botoes or nome in botoes or (
                nome in forca and forca[nome] >= LIMIAR_DO_GATILHO)
            toque = btn in soltos or nome in soltos
            saida.discard(btn)
            saida.discard(nome)
            resto.discard(btn)
            resto.discard(nome)
            relogio = None if relogios is None else relogios.setdefault(nome, _Relogio())
            segurado = fisico and btn in da_abertura
            apertados = self._um(ativacao, nome, fisico, toque, agora, relogio, uniq, segurado)
            for aperto in apertados:
                propria = forca.get(aperto, 0) if aperto == nome else 0
                quer[aperto] = propria if propria >= LIMIAR_DO_GATILHO else FORCA_CHEIA
        for nome in nomes & forca.keys():
            forca[nome] = 0
        for nome, valor in quer.items():
            saida.add(GATILHOS.get(nome, nome))
            if nome in forca:
                forca[nome] = max(forca[nome], valor)
        return frozenset(saida), forca["l2"], forca["r2"], frozenset(resto)

    def _um(
        self, ativacao: Ativacao, nome: str, fisico: bool, toque: bool, agora: float,
        relogio: _Relogio | None = None, uniq: str = "", segurado: bool = False,
    ) -> set[str]:
        st = self.botoes.setdefault(nome, _Botao())
        if segurado and not st.baixo:
            st.baixo = st.da_abertura = True
            st.desde = agora
        da_abertura = st.da_abertura
        st.da_abertura = da_abertura and fisico
        curto = toque and not fisico and not st.baixo
        subiu = (fisico and not st.baixo) or curto
        desceu = (not fisico and st.baixo) or curto
        if subiu:
            st.desde = agora
        st.baixo = fisico
        if nome in ativacao.sequencia:
            return self._sequencia(ativacao.sequencia[nome], st, subiu, agora)
        if nome in ativacao.alternar:
            return self._alternar(st, nome, subiu)
        if nome in ativacao.repetir:
            return self._repetir(ativacao, st, nome, subiu and desceu, agora, relogio, uniq)
        if da_abertura:
            return {nome} if fisico else set()
        return self._gesto(ativacao, st, nome, subiu, desceu, agora)

    @staticmethod
    def _sequencia(seq: Sequencia, st: _Botao, subiu: bool, agora: float) -> set[str]:
        if subiu:
            if seq.jeito == "alterna":
                st.ligado = not st.ligado
            if st.volta_desde is None and (seq.jeito != "alterna" or st.ligado):
                st.volta_desde, st.proximo, st.segurando = agora, 0, []
        if st.volta_desde is None:
            return set()
        tocando, st.volta_desde, st.proximo = tocar_a_volta(
            seq, st.volta_desde, st.proximo, st.segurando, agora,
            (seq.jeito == "repete" and st.baixo) or (seq.jeito == "alterna" and st.ligado))
        return tocando

    @staticmethod
    def _alternar(st: _Botao, nome: str, subiu: bool) -> set[str]:
        if subiu:
            st.ligado = not st.ligado
        return {nome} if st.ligado else set()

    @staticmethod
    def _repetir(
        ativacao: Ativacao, st: _Botao, nome: str, toque: bool, agora: float,
        relogio: _Relogio | None = None, uniq: str = "",
    ) -> set[str]:
        if toque:
            st.pulso_ate, st.pulso_nome = agora + PULSO_S, nome
        if st.baixo:
            desde, apos, por_segundo = st.desde, ativacao.repete_apos_s, ativacao.repete_por_segundo
            if relogio is not None:
                desde, apos, por_segundo = relogio.segurar(uniq, apos, por_segundo, agora)
            parado = agora - desde
            if parado < apos:
                return {nome}
            periodo = 1.0 / por_segundo
            fase = (parado - apos) % periodo
            return {nome} if fase >= periodo / 2 else set()
        if relogio is not None:
            relogio.soltar(uniq, agora)
        return {st.pulso_nome} if agora < st.pulso_ate else set()

    @staticmethod
    def _gesto(
        ativacao: Ativacao, st: _Botao, nome: str, subiu: bool, desceu: bool, agora: float
    ) -> set[str]:
        longo = ativacao.longo.get(nome)
        duplo = ativacao.duplo.get(nome)
        saida: set[str] = set()
        if st.espera_ate is not None and agora > st.espera_ate:
            st.espera_ate = None
            st.pulso_ate, st.pulso_nome = agora + PULSO_S, nome
        if subiu:
            st.segurado = st.longo = False
            st.segundo = st.espera_ate is not None and duplo is not None
            st.espera_ate = None
        if st.baixo:
            parado = agora - st.desde
            if st.segundo and duplo:
                saida.add(duplo)
            elif longo is not None and parado >= ativacao.longo_s:
                st.longo = True
                saida.add(longo)
            elif longo is None and parado >= ativacao.duplo_s:
                st.segurado = True
                saida.add(nome)
        if desceu:
            if st.segundo and duplo:
                if subiu:
                    st.pulso_ate, st.pulso_nome = agora + PULSO_S, duplo
            elif st.longo or st.segurado:
                pass
            elif duplo is not None:
                st.espera_ate = agora + ativacao.duplo_s
            else:
                st.pulso_ate, st.pulso_nome = agora + PULSO_S, nome
            st.segundo = st.longo = st.segurado = False
        if agora < st.pulso_ate and st.pulso_nome:
            saida.add(st.pulso_nome)
        return saida


def tocar_a_volta(
    seq: Sequencia, desde: float, proximo: int, segurando: list[list[Any]], agora: float,
    de_novo: bool,
) -> tuple[set[str], float | None, int]:
    passou = agora - desde
    while proximo < len(seq.passos) and passou >= seq.passos[proximo][1]:
        botao, quando = seq.passos[proximo]
        segurando.append([botao, quando + SEGURA_S, False])
        proximo += 1
    apertados: set[str] = set()
    for item in list(segurando):
        if not item[2] or passou < item[1]:
            apertados.add(item[0])
        item[2] = True
        if passou >= item[1]:
            segurando.remove(item)
    if proximo >= len(seq.passos) and not segurando and passou >= seq.periodo:
        if not de_novo:
            return apertados, None, 0
        desde = agora if agora - (desde + seq.periodo) > seq.periodo else desde + seq.periodo
        return apertados, desde, 0
    return apertados, desde, proximo


class Gravacao:
    __slots__ = ("acabou", "alvo", "anterior", "desde", "toques")

    def __init__(self, alvo: str, agora: float) -> None:
        self.alvo = alvo
        self.desde = agora
        self.anterior: frozenset[str] = frozenset()
        self.toques: list[tuple[str, float]] = []
        self.acabou = False

    def serve(self, uniq: object) -> bool:
        return not self.alvo or self.alvo == chave(uniq)

    def observar(
        self, uniq: object, botoes: frozenset[str], l2: int, r2: int, agora: float,
        soltos: frozenset[str] = frozenset(),
    ) -> None:
        if agora - self.desde > MAXIMO_DA_GRAVACAO_S:
            self.acabou = True
            return
        fisicos = {NOME_DO_GATILHO.get(n, n) for n in botoes}
        if l2 >= LIMIAR_DO_GATILHO:
            fisicos.add("l2")
        if r2 >= LIMIAR_DO_GATILHO:
            fisicos.add("r2")
        fisicos &= set(ATIVAVEIS)
        curtos = {NOME_DO_GATILHO.get(n, n) for n in soltos} & set(ATIVAVEIS)
        for botao in sorted((fisicos - self.anterior) | curtos, key=ATIVAVEIS.index):
            if not self.toques and not self.alvo:
                self.alvo = chave(uniq)
            self.toques.append((botao, agora))
        self.anterior = frozenset(fisicos)
        if len(self.toques) >= MAXIMO_DE_PASSOS:
            self.acabou = True

    def passos(self) -> list[dict[str, Any]]:
        saida = []
        for i, (botao, t) in enumerate(self.toques):
            ms = 0
            if i + 1 < len(self.toques):
                ms = min(round((self.toques[i + 1][1] - t) * 100) * 10, MAXIMO_DO_INTERVALO_MS)
            saida.append({"botao": botao, "ms": ms})
        return saida


def gravar_iniciar(dono: object, uniq: object, agora: float) -> None:
    if dono is not None:
        setattr(dono, _ATRIBUTO_DA_GRAVACAO, Gravacao(chave(uniq), agora))


def gravar_parar(dono: object) -> list[dict[str, Any]]:
    g = getattr(dono, _ATRIBUTO_DA_GRAVACAO, None)
    if dono is not None:
        setattr(dono, _ATRIBUTO_DA_GRAVACAO, None)
    return g.passos() if isinstance(g, Gravacao) else []


def gravar_estado(dono: object) -> tuple[bool, list[dict[str, Any]]]:
    g = getattr(dono, _ATRIBUTO_DA_GRAVACAO, None)
    if not isinstance(g, Gravacao):
        return False, []
    return not g.acabou, g.passos()


class Teste:
    __slots__ = ("alvo", "desde", "proximo", "segurando", "seq")

    def __init__(self, alvo: str, seq: Sequencia, agora: float) -> None:
        self.alvo, self.seq, self.desde = alvo, seq, agora
        self.proximo = 0
        self.segurando: list[list[Any]] = []


def tocar_agora(dono: object, uniq: object, sequencia: object, agora: float) -> None:
    if dono is None:
        return
    seq = pronta_para_tocar(sequencia)
    setattr(dono, _ATRIBUTO_DO_TESTE, Teste(chave(uniq), Sequencia(seq.passos, "uma_vez"), agora))


def _gravando(dono: object) -> Gravacao | None:
    g = getattr(dono, _ATRIBUTO_DA_GRAVACAO, None)
    return g if isinstance(g, Gravacao) and not g.acabou else None


def _testando(dono: object) -> Teste | None:
    t = getattr(dono, _ATRIBUTO_DO_TESTE, None)
    return t if isinstance(t, Teste) else None


def definir_ativo(
    dono: object,
    mesa: Ativacao | None,
    por_peca: Mapping[str, Ativacao | None] | None = None,
) -> None:
    if dono is None:
        return
    setattr(dono, _ATRIBUTO_DA_MESA, mesa)
    limpo = {chave(k): v for k, v in (por_peca or {}).items() if chave(k)}
    setattr(dono, _ATRIBUTO_POR_PECA, MappingProxyType(limpo))
    esquecer(dono)


def chave(uniq: object) -> str:
    return "".join(c for c in str(uniq or "").lower() if c in "0123456789abcdef")


def da_peca(dono: object, uniq: object) -> Ativacao | None:
    mapa = getattr(dono, _ATRIBUTO_POR_PECA, None)
    if isinstance(mapa, Mapping) and uniq:
        k = chave(uniq)
        if k in mapa:
            valor = mapa[k]
            return valor if isinstance(valor, Ativacao) and valor.liga else None
    mesa = getattr(dono, _ATRIBUTO_DA_MESA, None)
    return mesa if isinstance(mesa, Ativacao) and mesa.liga else None


def alguma(dono: object) -> bool:
    from hefesto_dualsense4unix.core import curva_do_analogico

    if _gravando(dono) is not None or _testando(dono) is not None:
        return True
    if curva_do_analogico.com_gesto(dono):
        return True
    mesa = getattr(dono, _ATRIBUTO_DA_MESA, None)
    if isinstance(mesa, Ativacao) and mesa.liga:
        return True
    if _atalhos_do_pad(dono):
        return True
    mapa = getattr(dono, _ATRIBUTO_POR_PECA, None)
    return isinstance(mapa, Mapping) and any(
        isinstance(v, Ativacao) and v.liga for v in mapa.values())


def _estados(dono: object) -> dict[tuple[str, str], AtivacaoDoControle]:
    valor = getattr(dono, _ATRIBUTO_DOS_ESTADOS, None)
    if not isinstance(valor, dict):
        valor = {}
        setattr(dono, _ATRIBUTO_DOS_ESTADOS, valor)
    return valor


def _relogios(dono: object) -> dict[str, dict[str, _Relogio]]:
    valor = getattr(dono, _ATRIBUTO_DOS_RELOGIOS, None)
    if not isinstance(valor, dict):
        valor = {}
        setattr(dono, _ATRIBUTO_DOS_RELOGIOS, valor)
    return valor


def definir_os_atalhos(dono: object, atalhos: Mapping[tuple[str, str], str]) -> None:
    if dono is None:
        return
    setattr(dono, _ATRIBUTO_DOS_ATALHOS, MappingProxyType(dict(atalhos)))


def atalhos_de(dono: object) -> Mapping[tuple[str, str], str]:
    valor = getattr(dono, _ATRIBUTO_DOS_ATALHOS, None)
    return valor if isinstance(valor, Mapping) else _SEM_ATALHO


_SEM_ATALHO: Final[Mapping[tuple[str, str], str]] = MappingProxyType({})


def _atalhos_do_pad(dono: object) -> dict[str, str]:
    return {b: g for (b, g) in atalhos_de(dono) if b != BOTAO_DO_DETECTOR}


def longo_s_de(dono: object, uniq: object) -> float:
    ativacao = da_peca(dono, uniq)
    return ativacao.longo_s if ativacao is not None else LONGO_S


@dataclass
class _AtalhoDoBotao:
    baixo: bool = False
    desde: float = 0.0
    visto_solto: bool = False
    vale: bool = False
    disparou: bool = False
    pulso_ate: float = float("-inf")


@dataclass
class _ApertoDoAtalho:

    botoes: dict[str, _AtalhoDoBotao] = field(default_factory=dict)
    outros: frozenset[str] = frozenset()
    anterior: float | None = None


def _apertos_do_atalho(dono: object) -> dict[tuple[str, str], _ApertoDoAtalho]:
    valor = getattr(dono, _ATRIBUTO_DOS_APERTOS_DO_ATALHO, None)
    if not isinstance(valor, dict):
        valor = {}
        setattr(dono, _ATRIBUTO_DOS_APERTOS_DO_ATALHO, valor)
    return valor


def _pelos_atalhos(
    dono: object, uniq: object, botoes: frozenset[str], l2: int, r2: int,
    soltos: frozenset[str], agora: float, espaco: str, da_abertura: frozenset[str],
) -> tuple[frozenset[str], int, int, frozenset[str]]:
    atalhos = _atalhos_do_pad(dono)
    if not atalhos:
        return botoes, l2, r2, soltos
    aperto = _apertos_do_atalho(dono).setdefault((espaco, chave(uniq)), _ApertoDoAtalho())
    if aperto.anterior is not None and agora - aperto.anterior > PARADA_S:
        aperto.botoes.clear()
    aperto.anterior = agora
    prazo = longo_s_de(dono, uniq)
    forca = {"l2": l2, "r2": r2}
    antes, aperto.outros = aperto.outros, botoes
    de_atalho = {n for b, _ in atalhos_de(dono) for n in (b, GATILHOS.get(b, b))}
    saida, resto = set(botoes), set(soltos)
    for nome, gesto in atalhos.items():
        btn = GATILHOS.get(nome, nome)
        fisico = btn in botoes or nome in botoes or (
            nome in forca and forca[nome] >= LIMIAR_DO_GATILHO)
        toque = btn in soltos or nome in soltos
        st = aperto.botoes.get(nome)
        if st is None or (fisico and not st.baixo and btn in da_abertura):
            st = aperto.botoes[nome] = _AtalhoDoBotao(visto_solto=not fisico)
        curto = toque and not fisico and not st.baixo
        subiu = (fisico and not st.baixo) or curto
        desceu = (not fisico and st.baixo) or curto
        entrou_outro = bool(botoes - antes - {btn, nome})
        if subiu:
            st.desde, st.disparou = agora, False
            st.vale = st.visto_solto and not entrou_outro and not antes & de_atalho - {btn, nome}
        elif st.baixo and fisico and entrou_outro and not st.disparou:
            st.vale = False
        st.baixo = fisico
        if st.vale and fisico and gesto == APERTO_LONGO and agora - st.desde >= prazo:
            st.disparou = True
        if st.vale:
            saida.discard(btn)
            saida.discard(nome)
            resto.discard(btn)
            resto.discard(nome)
            if nome in forca:
                forca[nome] = 0
            if desceu and gesto == APERTO_LONGO and not st.disparou:
                st.pulso_ate = agora + PULSO_S
        if agora < st.pulso_ate:
            saida.add(btn)
            if nome in forca:
                forca[nome] = FORCA_CHEIA
        if not fisico:
            st.visto_solto = True
            if desceu:
                st.vale = False
    return frozenset(saida), forca["l2"], forca["r2"], frozenset(resto)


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
    if not espaco:
        gravacao = _gravando(dono)
        if gravacao is not None and gravacao.serve(uniq):
            gravacao.observar(uniq, botoes, l2, r2, agora, soltos)
            return frozenset(), 0, 0, frozenset()
    botoes, l2, r2, soltos = _pelos_atalhos(
        dono, uniq, botoes, l2, r2, soltos, agora, espaco, da_abertura)
    ativacao = da_peca(dono, uniq)
    if ativacao is not None:
        estados = _estados(dono)
        estado = estados.setdefault((espaco, chave(uniq)), AtivacaoDoControle())
        relogios = _relogios(dono).setdefault(espaco, {}) if espaco else None
        botoes, l2, r2, soltos = estado.passo(
            ativacao, botoes, l2, r2, agora, soltos, relogios, chave(uniq), da_abertura)
    teste = _testando(dono) if not espaco else None
    if teste is not None and (not teste.alvo or teste.alvo == chave(uniq)):
        apertados, desde, teste.proximo = tocar_a_volta(
            teste.seq, teste.desde, teste.proximo, teste.segurando, agora, False)
        if desde is None:
            setattr(dono, _ATRIBUTO_DO_TESTE, None)
        else:
            teste.desde = desde
        if apertados:
            botoes = botoes | {GATILHOS.get(n, n) for n in apertados}
            l2 = FORCA_CHEIA if "l2" in apertados else l2
            r2 = FORCA_CHEIA if "r2" in apertados else r2
            botoes = frozenset(botoes)
    if not espaco:
        from hefesto_dualsense4unix.core import curva_do_analogico

        gatilhos = {n for n, v in (("l2", l2), ("r2", r2)) if v >= LIMIAR_DO_GATILHO}
        curva_do_analogico.andar_o_gesto(dono, uniq, frozenset(botoes) | gatilhos, agora)
    return botoes, l2, r2, soltos


def esquecer(dono: object, uniq: object = None, espaco: str | None = None) -> None:
    if dono is None:
        return
    if uniq is None and espaco is None:
        setattr(dono, _ATRIBUTO_DO_TESTE, None)
        setattr(dono, _ATRIBUTO_DA_GRAVACAO, None)
    if not espaco:
        from hefesto_dualsense4unix.core import curva_do_analogico

        curva_do_analogico.esquecer_o_gesto(dono, uniq)
    alvo = None if uniq is None else chave(uniq)
    relogios = getattr(dono, _ATRIBUTO_DOS_RELOGIOS, None)
    if isinstance(relogios, dict):
        for lugar in [n for n in relogios if espaco in (None, n)]:
            if alvo is None:
                del relogios[lugar]
            else:
                for relogio in relogios[lugar].values():
                    relogio.quem.pop(alvo, None)
    apertos = getattr(dono, _ATRIBUTO_DOS_APERTOS_DO_ATALHO, None)
    if isinstance(apertos, dict):
        for par in [p for p in apertos
                    if (alvo is None or p[1] == alvo) and espaco in (None, p[0])]:
            del apertos[par]
    estados = getattr(dono, _ATRIBUTO_DOS_ESTADOS, None)
    if not isinstance(estados, dict):
        return
    for par in list(estados):
        if (alvo is None or par[1] == alvo) and espaco in (None, par[0]):
            estados.pop(par, None)


def preso(dono: object, uniq: object) -> bool:
    alvo = chave(uniq)
    return any(
        not estado.vazio() for (_, k), estado in _estados(dono).items() if k == alvo)


__all__ = [
    "APERTO_CURTO",
    "APERTO_LONGO",
    "ATIVAVEIS",
    "CAMPOS",
    "CAMPOS_DO_FILTRO",
    "DUPLO_S",
    "JEITOS",
    "LIMIAR_DO_GATILHO",
    "LONGO_S",
    "PULSO_S",
    "REPETE_APOS_S",
    "REPETE_POR_SEGUNDO",
    "RITMOS",
    "Ativacao",
    "AtivacaoDoControle",
    "Gravacao",
    "Sequencia",
    "Teste",
    "alguma",
    "atalhos_de",
    "campos_juntos",
    "chave",
    "da_peca",
    "definir_ativo",
    "definir_os_atalhos",
    "escritos",
    "esquecer",
    "gravar_estado",
    "gravar_iniciar",
    "gravar_parar",
    "longo_s_de",
    "montar",
    "passos_de",
    "preso",
    "pronta_para_tocar",
    "recusar",
    "sequencia_do_texto",
    "sequencia_em_texto",
    "tocar_a_volta",
    "tocar_agora",
    "traduzir",
]
