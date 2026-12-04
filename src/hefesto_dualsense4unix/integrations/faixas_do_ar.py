"""faixas_do_ar.py — a régua de 79 canais, UMA FAIXA POR APARELHO (o modelo, sem HTML).

AS-FAIXAS-DIZEM-QUEM-BRIGA-COM-CADA-APARELHO-01 (04/10/2026), o desenho 1 que o usuário aprovou.
A régua de cima vale para todas as linhas: os mesmos 79 canais, do mesmo tamanho.

* **Pintado é o canal bom**, na cor do aparelho. O buraco é o canal perdido, e nele fica a
  MARCA de quem briga ali: se o aparelho B ocupa a faixa x do aparelho A, nas faixas dos
  DOIS aparece, naquele trecho, a cor do outro (A mostra a cor de B; B mostra a cor de A).
* **O dono do canal perdido sai por atribuição** (nada no HCI nem no vendor lê «quem
  ocupa»): a banda do Wi-Fi conectado em 2,4 GHz, a banda descoberta de um receptor 2.4G,
  e o resto é «ruído sem dono».
* **Ausência é resposta**: aparelho sem mapa lido diz «não se mede agora», e enlace de baixa
  energia (LE) diz «divide o rádio do adaptador dele» — o comando que lê o mapa LE exige
  ``CAP_NET_RAW`` (a tabela do ``hci_sec_filter`` acaba no OGF 5), e este produto não pede root.
* **O enlace LE mostra os 40 canais dele, «não medidos»** (O-ACESSORIO-SEM-TIPO-GANHA-CATEGORIA-
  E-SINAL-NA-CONEXOES-01, a opção 1, escolhida pelo usuário em 09/10/2026): o canal LE ``k`` mora
  em 2402 + 2k MHz, duas células da régua de 79, e os três de anúncio ficam marcados. Nenhum
  canal é pintado como bom ou perdido: o mapa do adaptador nunca passa por mapa do aparelho. O
  sinal medido do enlace vira o selo :data:`SINAL`, que diz o número e não julga (os limiares
  do DualSense não valem para outro aparelho).

Este módulo é puro: entra o que a cena sabe, sai a linha de cada aparelho com as 79 células.
Quem desenha é a aba 08 (``a08_conexoes.html_dos_canais``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial

from hefesto_dualsense4unix.integrations.ar_do_adaptador import (
    CANAIS_DO_BT,
    NIVEL_ENGASGA,
    NIVEL_LISO,
    nivel_dos_canais,
)

RUIDO = "ruido"
NOME_DO_RUIDO = "ruído"

BOM = "bom"
PERDIDO = "perdido"
OCUPADO = "ocupado"
LIVRE = "livre"
NAO_MEDIDO = "nao_medido"
ANUNCIO = "anuncio"

CANAIS_LE = 40
CANAIS_DE_ANUNCIO_LE = frozenset({0, 12, 39})
SINAL = "sinal"

PALAVRA_DO_NIVEL = {NIVEL_LISO: "boa", NIVEL_ENGASGA: "sofrendo"}
PALAVRA_DO_MEIO = "apertada"
NIVEL_DA_PALAVRA = {"boa": "boa", "apertada": "apertada", "sofrendo": "sofrendo"}

DIVIDE_O_RADIO = "Divide o rádio do adaptador dele"
NAO_SE_MEDE = "Não se mede agora"
FORA_DA_FAIXA = "Fora da faixa dos controles"
SEM_REDE = "Sem rede conectada"
NAO_DESCOBERTA = "A faixa dele ainda não foi descoberta"


@dataclass(frozen=True)
class Celula:
    """Um dos 79 canais de uma linha. ``dono`` é de quem é o canal PERDIDO (id do ocupante
    ou :data:`RUIDO`); ``marca`` é, num canal OCUPADO, o aparelho que perde ali."""

    canal: int
    estado: str
    dono: str = ""
    marca: str = ""


@dataclass(frozen=True)
class Selo:
    """A palavra do estado (``boa``, ``apertada``, ``sofrendo``, ``nao-atrapalha``…)."""

    nivel: str
    texto: str


@dataclass(frozen=True)
class Linha:
    """A linha de UM aparelho (ou de um rádio da casa) na régua."""

    id: str
    tipo: str
    nome: str
    sub: str = ""
    cor: str = ""
    adaptador: str = ""
    celulas: tuple[Celula, ...] = ()
    sem_faixa: str = ""
    bons: int | None = None
    selo: Selo | None = None
    quem: tuple[tuple[str, str], ...] = ()
    briga: tuple[str, ...] = ()
    qualidade_do_enlace: int | None = None
    rssi: int | None = None
    tira_de: int = 0
    nota: str = ""
    dica: str = ""


@dataclass(frozen=True)
class AparelhoNoAdaptador:
    """Um aparelho conectado a um adaptador, com o que se leu do enlace dele."""

    id: str
    tipo: str
    nome: str
    sub: str = ""
    cor: str = ""
    evitados: frozenset[int] | None = None
    le: bool = False
    qualidade_do_enlace: int | None = None
    rssi: int | None = None


@dataclass(frozen=True)
class Adaptador:
    """Um adaptador Bluetooth: quem está nele e o que ELE evita (``None`` = não se mede)."""

    id: str
    nome: str
    cor: str = ""
    sub: str = ""
    evitados: frozenset[int] | None = None
    aparelhos: tuple[AparelhoNoAdaptador, ...] = ()


@dataclass(frozen=True)
class Ocupante:
    """Quem ocupa uma banda: o Wi-Fi em 2,4 GHz, um receptor 2.4G já descoberto.

    ``banda`` é ``None`` quando não se sabe onde ele mora; ``sem_faixa`` diz por quê, e
    ``selo`` é o estado de saúde que outra leitura (as quedas do Wi-Fi, o receptor) já mediu;
    ``nota`` é a palavra curta que fica ao lado do selo («USB 3.0 + 2.4 GHz») e ``dica`` a
    explicação de uma frase que a tela dá ao passar o mouse no selo.
    """

    id: str
    tipo: str
    nome: str
    sub: str = ""
    banda: frozenset[int] | None = None
    sem_faixa: str = ""
    selo: Selo | None = None
    quem: tuple[tuple[str, str], ...] = ()
    nota: str = ""
    dica: str = ""


def banda_do_intervalo(ini: int, fim: int) -> frozenset[int]:
    """Os canais ``ini`` (dentro) a ``fim`` (fora), cortados na régua de 79."""
    return frozenset(range(max(0, int(ini)), min(CANAIS_DO_BT, int(fim))))


def canal_le_da_celula(celula: int) -> int:
    """O canal LE (por frequência) que cobre a célula ``celula`` da régua de 79."""
    return celula // 2


def _celulas_do_le() -> tuple[Celula, ...]:
    return tuple(
        Celula(c, ANUNCIO if canal_le_da_celula(c) in CANAIS_DE_ANUNCIO_LE else NAO_MEDIDO)
        for c in range(CANAIS_DO_BT))


def selo_do_sinal(rssi: int | None) -> Selo | None:
    """O sinal do enlace em número (``sinal -61 dBm``); ``None`` quando o rádio não disse."""
    if isinstance(rssi, bool) or not isinstance(rssi, int):
        return None
    return Selo(SINAL, f"sinal {rssi} dBm")


def _selo_do_adaptador(bons: int) -> Selo:
    palavra = PALAVRA_DO_NIVEL.get(nivel_dos_canais(bons), PALAVRA_DO_MEIO)
    return Selo(NIVEL_DA_PALAVRA[palavra], f"{palavra} {bons}/{CANAIS_DO_BT}")


def _dono_do_canal(canal: int, ocupantes: Sequence[Ocupante]) -> str:
    for o in ocupantes:
        if o.banda is not None and canal in o.banda:
            return o.id
    return RUIDO


def _nome_do_dono(dono: str, ocupantes: Sequence[Ocupante]) -> str:
    if e_ruido(dono):
        return nome_do_ruido(dono)
    return next((o.nome for o in ocupantes if o.id == dono), dono)


def _tipo_do_dono(dono: str, ocupantes: Sequence[Ocupante]) -> str:
    if dono == RUIDO:
        return RUIDO
    return next((o.tipo for o in ocupantes if o.id == dono), RUIDO)


def _linha_do_aparelho(
    adaptador: Adaptador,
    ap: AparelhoNoAdaptador,
    irmaos: Sequence[AparelhoNoAdaptador],
    ocupantes: Sequence[Ocupante],
) -> Linha:
    linha = partial(Linha, ap.id, ap.tipo, ap.nome, ap.sub, ap.cor, adaptador.id,
                    qualidade_do_enlace=ap.qualidade_do_enlace, rssi=ap.rssi)
    outros = tuple(i.id for i in irmaos if i.id != ap.id)
    if ap.le:
        selo = selo_do_sinal(ap.rssi)
        return linha(celulas=_celulas_do_le(), sem_faixa=DIVIDE_O_RADIO, selo=selo, briga=outros,
                     dica=DIVIDE_O_RADIO if selo is not None else "")
    perdidos = ap.evitados if ap.evitados is not None else adaptador.evitados
    if perdidos is None:
        return linha(sem_faixa=NAO_SE_MEDE, briga=outros)
    celulas = tuple(
        Celula(c, PERDIDO, dono=_dono_do_canal(c, ocupantes)) if c in perdidos
        else Celula(c, BOM)
        for c in range(CANAIS_DO_BT))
    donos = tuple(dict.fromkeys(c.dono for c in celulas if c.estado == PERDIDO))
    bons = CANAIS_DO_BT - len(perdidos)
    return linha(
        celulas=celulas, bons=bons, selo=_selo_do_adaptador(bons),
        quem=tuple((_tipo_do_dono(d, ocupantes), _nome_do_dono(d, ocupantes)) for d in donos),
        briga=tuple(dict.fromkeys((*donos, *outros))))


def _selo_de_quem_ocupa(tipo: str, vitimas: int) -> Selo:
    """O Wi-Fi conectado tira canais (a rede anuncia a banda); um receptor 2.4G só «briga
    com»: a banda dele saiu de uma comparação, e a causa nunca é dada como confirmada."""
    if not vitimas:
        return Selo("boa", "não atrapalha")
    if tipo == "wifi":
        return Selo("sofrendo", f"tira canais de {vitimas}")
    return Selo("apertada", f"briga com {vitimas}")


def _linha_do_ocupante(
    o: Ocupante, vitimas_por_canal: Mapping[int, tuple[str, ...]],
    todos: Mapping[str, Linha],
) -> Linha:
    linha = partial(Linha, o.id, o.tipo, o.nome, o.sub, nota=o.nota, dica=o.dica)
    if o.banda is None:
        return linha(sem_faixa=o.sem_faixa, selo=o.selo, quem=o.quem)
    if not o.banda:
        return linha(sem_faixa=o.sem_faixa or FORA_DA_FAIXA,
                     selo=o.selo or Selo("boa", "não atrapalha"), quem=o.quem)
    celulas = tuple(
        Celula(c, OCUPADO, marca=(vitimas_por_canal.get(c) or ("",))[0])
        if c in o.banda else Celula(c, LIVRE)
        for c in range(CANAIS_DO_BT))
    vitimas = tuple(dict.fromkeys(v for c in sorted(o.banda) for v in vitimas_por_canal.get(c, ())))
    donos_de_aparelho = tuple(v for v in vitimas if v in todos)
    selo = o.selo
    if selo is None:
        selo = _selo_de_quem_ocupa(o.tipo, len(donos_de_aparelho))
    return linha(celulas=celulas, selo=selo, quem=o.quem,
                 briga=donos_de_aparelho, tira_de=len(donos_de_aparelho))


@dataclass(frozen=True)
class Regua:
    """A régua inteira: os grupos por adaptador e os outros rádios da casa."""

    grupos: tuple[tuple[Adaptador, tuple[Linha, ...]], ...]
    outros: tuple[Linha, ...]

    def todas(self) -> tuple[Linha, ...]:
        return tuple(linha for _a, linhas in self.grupos for linha in linhas) + self.outros


RUIDO_DO_AMBIENTE = f"{RUIDO}:ambiente"
RUIDO_LOCAL = f"{RUIDO}:local"
PREFIXO_DO_WIFI_NO_RUIDO = f"{RUIDO}:wifi-"
NOME_DO_RUIDO_DO_AMBIENTE = "ruído do ambiente"
NOME_DO_RUIDO_LOCAL = "ruído só neste adaptador"
CANAIS_DO_WIFI_EM_2_4_GHZ = range(1, 14)
LARGURA_DO_WIFI_EM_CANAIS_DO_BT = 20
PARTE_DA_FAIXA_QUE_TEM_FORMA_DE_WIFI = 0.75


def e_ruido(dono: str) -> bool:
    """O canal perdido sem aparelho que o ocupe, de qualquer origem."""
    return dono == RUIDO or dono.startswith(f"{RUIDO}:")


def nome_do_ruido(dono: str) -> str:
    """O nome curto da origem do ruído, que o balão e a dica do canal dizem."""
    if dono.startswith(PREFIXO_DO_WIFI_NO_RUIDO):
        return f"parece Wi-Fi canal {dono.removeprefix(PREFIXO_DO_WIFI_NO_RUIDO)}"
    return {RUIDO_DO_AMBIENTE: NOME_DO_RUIDO_DO_AMBIENTE,
            RUIDO_LOCAL: NOME_DO_RUIDO_LOCAL}.get(dono, NOME_DO_RUIDO)


def faixa_do_canal_do_wifi(canal: int) -> frozenset[int]:
    """Os canais do Bluetooth que uma rede de 20 MHz no ``canal`` de 2,4 GHz cobre."""
    centro = 2407 + 5 * canal - 2402
    meia = LARGURA_DO_WIFI_EM_CANAIS_DO_BT // 2
    return banda_do_intervalo(centro - meia, centro + meia + 1)


def _redes_com_a_forma(sem_dono: frozenset[int]) -> dict[int, int]:
    """``{canal do BT: canal do Wi-Fi}`` dos blocos de ruído com a largura de uma rede de 20 MHz,
    do bloco mais cheio para o menos, sem dois blocos se cruzarem."""
    cheios = sorted(
        ((len(faixa_do_canal_do_wifi(n) & sem_dono) / len(faixa_do_canal_do_wifi(n)), n)
         for n in CANAIS_DO_WIFI_EM_2_4_GHZ), reverse=True)
    achados: dict[int, int] = {}
    for parte, n in cheios:
        faixa = faixa_do_canal_do_wifi(n)
        if parte < PARTE_DA_FAIXA_QUE_TEM_FORMA_DE_WIFI or faixa & achados.keys():
            continue
        achados.update(dict.fromkeys(faixa & sem_dono, n))
    return achados


def _origens_do_ruido(grupos: Sequence[tuple[Adaptador, tuple[Linha, ...]]]) -> dict[
        tuple[str, int], str]:
    """``{(adaptador, canal): dono}`` do ruído: o bloco com a forma de uma rede Wi-Fi, o canal
    que todo adaptador medido evita (o ambiente) e o que só um evita (perto dele).

    Com um adaptador medido só, não há com quem comparar: fica só a forma do Wi-Fi.
    """
    sem_dono: dict[str, frozenset[int]] = {}
    for ad, linhas in grupos:
        canais = {c.canal for ln in linhas for c in ln.celulas
                  if c.estado == PERDIDO and c.dono == RUIDO}
        if any(c.estado in (BOM, PERDIDO) for ln in linhas for c in ln.celulas):
            sem_dono[ad.id] = frozenset(canais)
    if not sem_dono:
        return {}
    de_todos = frozenset.intersection(*sem_dono.values())
    comparavel = len(sem_dono) > 1
    origens: dict[tuple[str, int], str] = {}
    for ad_id, canais in sem_dono.items():
        wifi = _redes_com_a_forma(de_todos if comparavel else canais)
        for c in canais:
            if c in wifi:
                origens[(ad_id, c)] = f"{PREFIXO_DO_WIFI_NO_RUIDO}{wifi[c]}"
            elif comparavel:
                origens[(ad_id, c)] = RUIDO_DO_AMBIENTE if c in de_todos else RUIDO_LOCAL
    return origens


def _com_a_origem_do_ruido(ad: Adaptador, linha: Linha,
                           origens: Mapping[tuple[str, int], str]) -> Linha:
    if not any((ad.id, c.canal) in origens for c in linha.celulas if c.dono == RUIDO):
        return linha
    antes = dict(zip(dict.fromkeys(c.dono for c in linha.celulas if c.estado == PERDIDO),
                     linha.quem, strict=False))
    celulas = tuple(
        replace(c, dono=origens.get((ad.id, c.canal), RUIDO))
        if c.estado == PERDIDO and c.dono == RUIDO else c for c in linha.celulas)
    donos = tuple(dict.fromkeys(c.dono for c in celulas if c.estado == PERDIDO))
    quem = tuple((RUIDO, nome_do_ruido(d)) if e_ruido(d) else antes[d] for d in donos)
    briga = tuple(dict.fromkeys((*donos, *(b for b in linha.briga if not e_ruido(b)))))
    return replace(linha, celulas=celulas, quem=quem, briga=briga)


def montar(adaptadores: Iterable[Adaptador], ocupantes: Iterable[Ocupante]) -> Regua:
    """As linhas de todos os aparelhos, com a briga cruzada nos dois sentidos e o ruído sem dono
    dito pela origem (:func:`_origens_do_ruido`)."""
    ocupantes = tuple(ocupantes)
    adaptadores = tuple(adaptadores)
    grupos = []
    por_id: dict[str, Linha] = {}
    for ad in adaptadores:
        grupos.append((ad, tuple(_linha_do_aparelho(ad, ap, ad.aparelhos, ocupantes)
                                 for ap in ad.aparelhos)))
    origens = _origens_do_ruido(grupos)
    grupos = [(ad, tuple(_com_a_origem_do_ruido(ad, ln, origens) for ln in linhas))
              for ad, linhas in grupos]
    for _ad, linhas in grupos:
        for linha in linhas:
            por_id[linha.id] = linha
    vitimas: dict[int, list[str]] = {}
    for linha in por_id.values():
        for c in linha.celulas:
            if c.estado == PERDIDO:
                vitimas.setdefault(c.canal, []).append(linha.id)
    vitimas_por_canal = {c: tuple(v) for c, v in vitimas.items()}
    outros = tuple(_linha_do_ocupante(o, vitimas_por_canal, por_id) for o in ocupantes)
    return Regua(grupos=tuple(grupos), outros=outros)


__all__ = [
    "ANUNCIO",
    "BOM",
    "CANAIS_DE_ANUNCIO_LE",
    "CANAIS_LE",
    "DIVIDE_O_RADIO",
    "FORA_DA_FAIXA",
    "LIVRE",
    "NAO_DESCOBERTA",
    "NAO_MEDIDO",
    "NAO_SE_MEDE",
    "NOME_DO_RUIDO",
    "NOME_DO_RUIDO_DO_AMBIENTE",
    "NOME_DO_RUIDO_LOCAL",
    "OCUPADO",
    "PERDIDO",
    "PREFIXO_DO_WIFI_NO_RUIDO",
    "RUIDO",
    "RUIDO_DO_AMBIENTE",
    "RUIDO_LOCAL",
    "SEM_REDE",
    "SINAL",
    "Adaptador",
    "AparelhoNoAdaptador",
    "Celula",
    "Linha",
    "Ocupante",
    "Regua",
    "Selo",
    "banda_do_intervalo",
    "canal_le_da_celula",
    "e_ruido",
    "faixa_do_canal_do_wifi",
    "montar",
    "nome_do_ruido",
    "selo_do_sinal",
]
