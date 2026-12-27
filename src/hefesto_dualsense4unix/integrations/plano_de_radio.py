from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.app.fala_do_mapa import formata_pt_br
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.integrations.conexao_zumbi import mac_limpo
from hefesto_dualsense4unix.integrations.radio_da_mesa import (
    HZ_AUDIO_COM_MIC,
    HZ_INPUT_COM_MIC,
    HZ_INPUT_SEM_MIC,
    PONTES_POR_ADAPTADOR_MEDIDO,
    SEM_ADAPTADOR,
    SINAL_QUE_ATRASA_DBM,
    SLOTS_POR_RELATORIO,
    ControleNoAr,
    Ocupacao,
    OrcamentoDoAdaptador,
    adaptador_por_uniq,
    adaptadores_que_a_formacao_pede,
    ar_da_porta,
    cabe_no_adaptador,
    hz_de_entrada_com_pontes,
    n_max_do_adaptador,
    orcamento_por_adaptador,
    palavra_das_pontes,
)
from hefesto_dualsense4unix.integrations.ruido_do_usb3 import RUIDO
from hefesto_dualsense4unix.integrations.usb_pai import RAIZ_HIDRAW

SEM_NUMERO = "Sem número ainda"

ADAPTADOR_SEM_NOME = "Adaptador sem nome"

ADAPTADOR_DESCONHECIDO = "Adaptador que não sei qual é"


@dataclass(frozen=True)
class PlanoDoAdaptador:
    endereco: str
    apelido: str = ""
    jogadores: tuple[int | None, ...] = ()
    com_mic_de_pe: frozenset[str] = field(default_factory=frozenset)
    com_mic_declarado: frozenset[str] = field(default_factory=frozenset)
    agora: Ocupacao = field(default_factory=Ocupacao)
    planejada: Ocupacao = field(default_factory=Ocupacao)
    orcamento: OrcamentoDoAdaptador | None = None
    com_ruido: bool = False

    @property
    def pontes(self) -> int:
        return len(self.orcamento.pontes) if self.orcamento is not None else 0

    @property
    def n_max(self) -> int:
        return self.orcamento.n_max if self.orcamento is not None else PONTES_POR_ADAPTADOR_MEDIDO

    @property
    def vaga_de_ponte(self) -> int:
        return self.n_max - self.pontes

    @property
    def no_ar(self) -> int:
        if self.orcamento is not None:
            return len(self.orcamento.controles)
        return self.agora.controles

    @property
    def rotulo_das_pontes(self) -> str:
        return palavra_das_pontes(self.pontes, self.n_max)

    @property
    def nome_na_tela(self) -> str:
        if self.apelido:
            return self.apelido
        if not self.endereco:
            return ADAPTADOR_DESCONHECIDO
        return ADAPTADOR_SEM_NOME

    @property
    def declarado_que_nao_subiu(self) -> frozenset[str]:
        return frozenset(self.com_mic_declarado - self.com_mic_de_pe)


@dataclass(frozen=True)
class Redistribuicao:
    origem: str
    destino: str
    origem_na_tela: str
    destino_na_tela: str
    o_que_eu_vi: str
    por_que_importa: str
    ganho_esperado: str
    controle: str
    modo: str
    pontes_na_origem_depois: int
    pontes_no_destino_depois: int
    n_max: int
    pelo_sinal: bool = False
    pelo_ruido: bool = False
    sinal_aqui: int | None = None
    sinal_la: int | None = None

    def publicar(self) -> dict[str, Any]:
        return {
            "origem": self.origem,
            "destino": self.destino,
            "controle": self.controle,
            "modo": self.modo,
            "pontes_na_origem_depois": self.pontes_na_origem_depois,
            "pontes_no_destino_depois": self.pontes_no_destino_depois,
            "n_max": self.n_max,
            "pelo_sinal": self.pelo_sinal,
            "pelo_ruido": self.pelo_ruido,
            "sinal_aqui": self.sinal_aqui,
            "sinal_la": self.sinal_la,
        }


POR_QUE_IMPORTA_O_NUMERO = (
    "os controles de um adaptador dividem o que ele manda por segundo: com menos "
    "controles no mesmo adaptador, cada um manda mais movimento."
)

DIFERENCA_QUE_EQUILIBRA = 2

MARGEM_DO_SINAL_QUE_COMPENSA_DBM = 8

POR_QUE_IMPORTA_O_SINAL = (
    "o sinal do controle está fraco neste adaptador e o outro o ouve melhor: mais perto do "
    "rádio certo, o botão e o som chegam sem atraso."
)


POR_QUE_IMPORTA_O_RUIDO = (
    "o USB 3.0 emite ruído na faixa de 2,4 GHz, a dos controles: longe dele, o comando "
    "chega sem sumir."
)


POR_QUE_IMPORTA = (
    "cada ponte de som ou vibração ocupa o rádio sem parar, e acima do limite "
    "o adaptador não comporta todas."
)


def _numero(valor: float) -> str:
    return formata_pt_br(valor)


def _hex(valor: str) -> str:
    return norm_mac(valor) or ""


def _somar(
    base: Ocupacao, *, com_mic: bool = False, quantos: int = 1
) -> Ocupacao:
    if quantos <= 0:
        return base
    if com_mic:
        entrada = HZ_INPUT_COM_MIC * SLOTS_POR_RELATORIO * quantos
        audio = HZ_AUDIO_COM_MIC * SLOTS_POR_RELATORIO * quantos
    else:
        entrada = HZ_INPUT_SEM_MIC * SLOTS_POR_RELATORIO * quantos
        audio = 0.0
    return Ocupacao(
        slots_input=base.slots_input + entrada,
        slots_audio=base.slots_audio + audio,
        slots_teto=base.slots_teto,
        controles=base.controles + quantos,
        com_microfone=base.com_microfone + (quantos if com_mic else 0),
    )


def plano_por_adaptador(
    controles: Iterable[Mapping[str, Any]],
    *,
    com_ponte_de_mic: Iterable[str] = (),
    mic_declarado: Iterable[str] = (),
    apelidos: Mapping[str, str] | None = None,
    ar: Mapping[str, Any] | None = None,
    n_max: int | None = None,
    adaptadores: Iterable[str] = (),
    ruidosos: Iterable[str] | None = None,
    raiz: str = RAIZ_HIDRAW,
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
) -> dict[str, PlanoDoAdaptador]:
    conectados = [
        controle
        for controle in controles
        if controle.get("transport") == "bt" and controle.get("connected", True)
    ]
    conhecidos = {_mac_minusculo(e) for e in adaptadores} - {""}
    if not conectados and not conhecidos and not ar:
        return {}

    uniqs = [_hex(str(c.get("uniq") or "")) for c in conectados]
    publicados = {
        uniq: _mac_minusculo(str(c.get("adaptador") or ""))
        for c, uniq in zip(conectados, uniqs, strict=True)
        if uniq and _mac_minusculo(str(c.get("adaptador") or ""))
    }
    faltam = [u for u in uniqs if u and u not in publicados]
    enderecos = dict(publicados)
    if faltam:
        enderecos.update(adaptador_por_uniq(faltam, raiz=raiz, listar=listar, ler=ler))
    de_pe = {_hex(u) for u in com_ponte_de_mic if _hex(u)}
    declarados = {_hex(u) for u in mic_declarado if _hex(u)}
    nomes = {k.lower(): v for k, v in (apelidos or {}).items()}
    orcamentos = orcamento_por_adaptador(
        conectados, ar=ar, n_max=n_max, raiz=raiz, listar=listar, ler=ler
    )

    com_ruido = {
        _hex(e) for e in (RUIDO.adaptadores(esperar=False) if ruidosos is None else ruidosos)}

    juntos: dict[str, dict[str, Any]] = {}

    def _vazio() -> dict[str, Any]:
        return {
            "jogadores": [],
            "de_pe": set(),
            "declarados": set(),
            "agora": Ocupacao(),
            "planejada": Ocupacao(),
        }

    for endereco in sorted(conhecidos | {e for e in orcamentos if e}):
        juntos.setdefault(endereco, _vazio())
    for controle, uniq in zip(conectados, uniqs, strict=True):
        endereco = enderecos.get(uniq, SEM_ADAPTADOR) if uniq else SEM_ADAPTADOR
        alvo = juntos.setdefault(endereco, _vazio())
        alvo["jogadores"].append(_inteiro(controle.get("player_slot")))
        com_mic_agora = bool(uniq) and uniq in de_pe
        com_mic_plano = bool(uniq) and uniq in declarados
        if com_mic_agora:
            alvo["de_pe"].add(uniq)
        if com_mic_plano:
            alvo["declarados"].add(uniq)
        alvo["agora"] = _somar(alvo["agora"], com_mic=com_mic_agora)
        alvo["planejada"] = _somar(alvo["planejada"], com_mic=com_mic_plano)

    return {
        endereco: PlanoDoAdaptador(
            endereco=endereco,
            apelido=nomes.get(endereco, ""),
            jogadores=tuple(dados["jogadores"]),
            com_mic_de_pe=frozenset(dados["de_pe"]),
            com_mic_declarado=frozenset(dados["declarados"]),
            agora=dados["agora"],
            planejada=dados["planejada"],
            orcamento=orcamentos.get(endereco)
            or OrcamentoDoAdaptador(adaptador=endereco, n_max=n_max_do_adaptador(0, teto=n_max)),
            com_ruido=_hex(endereco) in com_ruido,
        )
        for endereco, dados in juntos.items()
    }


def _mac_minusculo(valor: str) -> str:
    texto = str(valor or "").strip().lower()
    if len(texto) == 12 and all(c in "0123456789abcdef" for c in texto):
        texto = ":".join(texto[i:i + 2] for i in range(0, 12, 2))
    return mac_limpo(texto) or ""


def ordem_dos_destinos(
    planos: Mapping[str, PlanoDoAdaptador],
    *,
    varrendo: Iterable[str] | None = None,
    exceto: str = "",
) -> list[PlanoDoAdaptador]:
    em_busca = {_hex(e) for e in (varrendo or ()) if _hex(e)}
    alvo_fora = _hex(exceto)
    candidatos = [
        p
        for endereco, p in planos.items()
        if endereco != SEM_ADAPTADOR and (not alvo_fora or _hex(endereco) != alvo_fora)
    ]
    return sorted(
        candidatos,
        key=lambda p: (_hex(p.endereco) in em_busca, p.vaga_de_ponte <= 0, p.com_ruido,
                       -p.vaga_de_ponte, p.no_ar, p.endereco),
    )


def _quem_move(origem: PlanoDoAdaptador) -> tuple[str, str] | None:
    if origem.orcamento is None:
        return None
    com_ponte = [c for c in origem.orcamento.controles if c.ponte and c.uniq]
    if not com_ponte:
        return None
    escolhido = com_ponte[-1]
    return escolhido.uniq, str(escolhido.ponte)


@dataclass(frozen=True)
class _MelhorLugar:
    origem: PlanoDoAdaptador
    controle: ControleNoAr
    destino: PlanoDoAdaptador
    sinal_aqui: int
    sinal_la: int


def _melhor_lugar_pelo_sinal(
    reais: Mapping[str, PlanoDoAdaptador],
    ouvidos: Mapping[str, Mapping[str, int]] | None,
    *,
    origens: Iterable[PlanoDoAdaptador] | None = None,
    so_com_ponte: bool = False,
) -> _MelhorLugar | None:
    if not ouvidos:
        return None
    por_endereco = {_hex(p.endereco): p for p in reais.values()}
    melhor: _MelhorLugar | None = None
    for origem in (origens if origens is not None else reais.values()):
        if origem.orcamento is None:
            continue
        for controle in origem.orcamento.controles:
            aqui = controle.sinal_dbm
            if aqui is None or aqui > SINAL_QUE_ATRASA_DBM or not controle.uniq:
                continue
            if so_com_ponte and not controle.ponte:
                continue
            for adaptador, la in (ouvidos.get(_hex(controle.uniq)) or {}).items():
                destino = por_endereco.get(_hex(adaptador))
                if destino is None or destino.endereco == origem.endereco:
                    continue
                if isinstance(la, bool) or not isinstance(la, int):
                    continue
                if la < aqui + MARGEM_DO_SINAL_QUE_COMPENSA_DBM:
                    continue
                if controle.ponte and destino.pontes + 1 > destino.n_max:
                    continue
                candidato = _MelhorLugar(origem, controle, destino, aqui, la)
                if melhor is None or (
                    destino.com_ruido, aqui, -la, origem.endereco, controle.uniq
                ) < (
                    melhor.destino.com_ruido, melhor.sinal_aqui, -melhor.sinal_la,
                    melhor.origem.endereco, melhor.controle.uniq,
                ):
                    melhor = candidato
    return melhor


def _ordem_pelo_sinal(lugar: _MelhorLugar) -> Redistribuicao:
    origem, destino, controle = lugar.origem, lugar.destino, lugar.controle
    leva = 1 if controle.ponte else 0
    return Redistribuicao(
        origem=origem.endereco,
        destino=destino.endereco,
        origem_na_tela=origem.nome_na_tela,
        destino_na_tela=destino.nome_na_tela,
        o_que_eu_vi=(
            f'um controle com o sinal fraco no "{origem.nome_na_tela}" '
            f'({lugar.sinal_aqui} dBm), e o "{destino.nome_na_tela}" o ouve a '
            f"{lugar.sinal_la} dBm."
        ),
        por_que_importa=POR_QUE_IMPORTA_O_SINAL,
        ganho_esperado=(
            f'o sinal dele passaria de {lugar.sinal_aqui} dBm para cerca de {lugar.sinal_la} dBm '
            f'no "{destino.nome_na_tela}".'
        ),
        controle=controle.uniq,
        modo=str(controle.ponte or ""),
        pontes_na_origem_depois=origem.pontes - leva,
        pontes_no_destino_depois=destino.pontes + leva,
        n_max=origem.n_max,
        pelo_sinal=True,
        sinal_aqui=lugar.sinal_aqui,
        sinal_la=lugar.sinal_la,
    )


def _ordem_pelo_ruido(
    reais: Mapping[str, PlanoDoAdaptador],
    com_buraco: Iterable[str],
    *,
    varrendo: Iterable[str] | None = None,
) -> Redistribuicao | None:
    engasgam = {_hex(u) for u in com_buraco}
    if not engasgam:
        return None
    destinos = [d for d in ordem_dos_destinos(reais, varrendo=varrendo) if not d.com_ruido]
    for origem in sorted(reais.values(), key=lambda p: p.endereco):
        if not origem.com_ruido or origem.orcamento is None:
            continue
        for controle in origem.orcamento.controles:
            if not controle.uniq or _hex(controle.uniq) not in engasgam:
                continue
            leva = 1 if controle.ponte else 0
            destino = next((d for d in destinos if d.pontes + leva <= d.n_max), None)
            if destino is None:
                continue
            return Redistribuicao(
                origem=origem.endereco,
                destino=destino.endereco,
                origem_na_tela=origem.nome_na_tela,
                destino_na_tela=destino.nome_na_tela,
                o_que_eu_vi=(
                    f'a entrada de um controle some no "{origem.nome_na_tela}", com sinal forte '
                    "e um aparelho USB 3.0 no mesmo hub."
                ),
                por_que_importa=POR_QUE_IMPORTA_O_RUIDO,
                ganho_esperado=f'o "{destino.nome_na_tela}" não divide o hub com USB 3.0.',
                controle=controle.uniq,
                modo=str(controle.ponte or ""),
                pontes_na_origem_depois=origem.pontes - leva,
                pontes_no_destino_depois=destino.pontes + leva,
                n_max=origem.n_max,
                pelo_ruido=True,
            )
    return None


def ordem_de_redistribuicao(
    planos: Mapping[str, PlanoDoAdaptador],
    *,
    varrendo: Iterable[str] | None = None,
    ouvidos: Mapping[str, Mapping[str, int]] | None = None,
    com_buraco: Iterable[str] = (),
) -> Redistribuicao | None:
    reais = {
        endereco: plano
        for endereco, plano in planos.items()
        if endereco != SEM_ADAPTADOR
    }
    alem = sorted(
        (p for p in reais.values() if p.pontes > p.n_max),
        key=lambda p: (-(p.pontes - p.n_max), p.endereco),
    )
    if not alem:
        lugar = _melhor_lugar_pelo_sinal(reais, ouvidos)
        if lugar is not None:
            return _ordem_pelo_sinal(lugar)
        return (_ordem_pelo_ruido(reais, com_buraco, varrendo=varrendo)
                or _ordem_que_equilibra(reais, varrendo=varrendo))
    origem = alem[0]
    lugar = _melhor_lugar_pelo_sinal(reais, ouvidos, origens=[origem], so_com_ponte=True)
    if lugar is not None:
        return _ordem_pelo_sinal(lugar)
    quem = _quem_move(origem)
    if quem is None:
        return None
    controle, modo = quem
    for destino in ordem_dos_destinos(reais, varrendo=varrendo, exceto=origem.endereco):
        if destino.pontes + 1 > destino.n_max:
            continue
        na_origem = origem.pontes - 1
        no_destino = destino.pontes + 1
        return Redistribuicao(
            origem=origem.endereco,
            destino=destino.endereco,
            origem_na_tela=origem.nome_na_tela,
            destino_na_tela=destino.nome_na_tela,
            o_que_eu_vi=(
                f"{origem.pontes} pontes de som e vibração num adaptador que "
                f"comporta {origem.n_max}."
            ),
            por_que_importa=POR_QUE_IMPORTA,
            ganho_esperado=(
                f'o "{origem.nome_na_tela}" ficaria com {na_origem} de '
                f'{origem.n_max}, e o "{destino.nome_na_tela}" com {no_destino} '
                f"de {destino.n_max}."
            ),
            controle=controle,
            modo=modo,
            pontes_na_origem_depois=na_origem,
            pontes_no_destino_depois=no_destino,
            n_max=origem.n_max,
        )
    return None


def _quem_move_para_equilibrar(origem: PlanoDoAdaptador) -> tuple[str, str] | None:
    if origem.orcamento is None:
        return None
    com_uniq = [c for c in origem.orcamento.controles if c.uniq]
    sem_ponte = [c for c in com_uniq if not c.ponte]
    candidatos = sem_ponte or com_uniq
    if not candidatos:
        return None
    escolhido = candidatos[-1]
    return escolhido.uniq, str(escolhido.ponte or "")


def _ordem_que_equilibra(
    reais: Mapping[str, PlanoDoAdaptador],
    *,
    varrendo: Iterable[str] | None = None,
) -> Redistribuicao | None:
    if len(reais) < 2:
        return None
    origem = min(reais.values(), key=lambda p: (-p.no_ar, p.endereco))
    quem = _quem_move_para_equilibrar(origem)
    if quem is None:
        return None
    controle, modo = quem
    for destino in ordem_dos_destinos(reais, varrendo=varrendo, exceto=origem.endereco):
        if destino.com_ruido and not origem.com_ruido:
            continue
        if origem.no_ar - destino.no_ar < DIFERENCA_QUE_EQUILIBRA:
            continue
        if modo and destino.pontes + 1 > destino.n_max:
            continue
        leva = 1 if modo else 0
        return Redistribuicao(
            origem=origem.endereco,
            destino=destino.endereco,
            origem_na_tela=origem.nome_na_tela,
            destino_na_tela=destino.nome_na_tela,
            o_que_eu_vi=(
                f"{origem.no_ar} controles num adaptador, e {destino.no_ar} "
                f'no "{destino.nome_na_tela}".'
            ),
            por_que_importa=POR_QUE_IMPORTA_O_NUMERO,
            ganho_esperado=(
                f'o "{origem.nome_na_tela}" ficaria com {origem.no_ar - 1} controles, '
                f'e o "{destino.nome_na_tela}" com {destino.no_ar + 1}.'
            ),
            controle=controle,
            modo=modo,
            pontes_na_origem_depois=origem.pontes - leva,
            pontes_no_destino_depois=destino.pontes + leva,
            n_max=origem.n_max,
        )
    return None


@dataclass(frozen=True)
class Assento:
    uniq: str
    origem: str
    destino: str

    @property
    def fica(self) -> bool:
        return self.origem == self.destino


@dataclass(frozen=True)
class Reparticao:
    pedidos: int | None
    faltam: int
    assentos: tuple[Assento, ...] = ()
    trocar_de_porta: tuple[str, ...] = ()
    hz_previsto: Mapping[str, float] = field(default_factory=dict)

    @property
    def sem_lugar(self) -> tuple[str, ...]:
        return tuple(a.uniq for a in self.assentos if not a.destino)

    @property
    def mudam(self) -> tuple[Assento, ...]:
        return tuple(a for a in self.assentos if a.destino and not a.fica)

    @property
    def cabe(self) -> bool:
        return not self.faltam and not self.mudam and not self.trocar_de_porta


@dataclass
class _Lotacao:
    ar: float
    teto: int
    controles: int = 0
    pontes: int = 0

    def senta_mais_um(self) -> bool:
        return cabe_no_adaptador(self.ar, controles=self.controles + 1, pontes=self.pontes + 1,
                                 teto=self.teto)

    def sentar(self) -> None:
        self.controles += 1
        self.pontes += 1


def _sentar_todos(
    reais: Mapping[str, PlanoDoAdaptador],
    fixos: Mapping[str, int],
    fila: Sequence[tuple[ControleNoAr, str]],
    ares: Mapping[str, float],
    destinos: Sequence[str],
) -> tuple[list[Assento], dict[str, _Lotacao]]:
    lotacoes = {
        endereco: _Lotacao(ares[endereco], plano.n_max, controles=fixos.get(endereco, 0))
        for endereco, plano in reais.items()
    }
    assentos: list[Assento] = []
    sobra: list[tuple[ControleNoAr, str]] = []
    for controle, origem in fila:
        if lotacoes[origem].senta_mais_um():
            lotacoes[origem].sentar()
            assentos.append(Assento(controle.uniq, origem, origem))
        else:
            sobra.append((controle, origem))
    for controle, origem in sobra:
        livres = [e for e in destinos if e != origem and lotacoes[e].senta_mais_um()]
        destino = min(
            livres, key=lambda e: (reais[e].com_ruido, lotacoes[e].pontes)) if livres else ""
        if destino:
            lotacoes[destino].sentar()
        assentos.append(Assento(controle.uniq, origem, destino))
    return assentos, lotacoes


def _quantos_cabem_num_novo() -> int:
    return next(
        (n for n in range(PONTES_POR_ADAPTADOR_MEDIDO, 0, -1)
         if cabe_no_adaptador(ar_da_porta(False), controles=n, pontes=n)),
        1,
    )


def repartir_a_formacao(
    planos: Mapping[str, PlanoDoAdaptador],
    *,
    pedem_ponte: Iterable[str] | None = None,
    atras_de_hub: Iterable[str] = (),
    varrendo: Iterable[str] | None = None,
) -> Reparticao:
    reais = {e: p for e, p in planos.items() if e != SEM_ADAPTADOR}
    querem = None if pedem_ponte is None else set(pedem_ponte)
    fixos: dict[str, int] = {}
    fila: list[tuple[ControleNoAr, str]] = []
    for endereco, plano in reais.items():
        for controle in plano.orcamento.controles if plano.orcamento is not None else ():
            if not controle.uniq:
                continue
            if querem is None or controle.uniq in querem:
                fila.append((controle, endereco))
            else:
                fixos[endereco] = fixos.get(endereco, 0) + 1
    fila.sort(key=lambda par: not par[0].ponte)
    hub = set(atras_de_hub)
    destinos = [str(p.endereco) for p in ordem_dos_destinos(reais, varrendo=varrendo)]
    ares = {e: ar_da_porta(e in hub) for e in reais}
    assentos, lotacoes = _sentar_todos(reais, fixos, fila, ares, destinos)
    sem_lugar = sum(1 for a in assentos if not a.destino)
    mudam = sum(1 for a in assentos if a.destino and a.destino != a.origem)
    em_porta_direta, _ = _sentar_todos(
        reais, fixos, fila, {e: ar_da_porta(False) for e in reais}, destinos)
    melhor = sum(1 for a in em_porta_direta if a.destino != a.origem)
    return Reparticao(
        pedidos=adaptadores_que_a_formacao_pede(len(fila), sem_ponte=sum(fixos.values())),
        faltam=-(-sem_lugar // _quantos_cabem_num_novo()),
        assentos=tuple(assentos),
        trocar_de_porta=tuple(
            sorted(e for e in reais if e in hub)) if melhor < sem_lugar + mudam else (),
        hz_previsto={
            e: hz_de_entrada_com_pontes(lot.controles, lot.pontes, entrada=lot.ar)
            for e, lot in lotacoes.items() if lot.controles
        },
    )


def microfone_nasce_ligado() -> bool:
    return True


def _lista_em_portugues(itens: Sequence[str]) -> str:
    if len(itens) <= 1:
        return "".join(itens)
    return f"{', '.join(itens[:-1])} e {itens[-1]}"


def _inteiro(valor: Any) -> int | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor
    return None


__all__ = [
    "ADAPTADOR_DESCONHECIDO",
    "ADAPTADOR_SEM_NOME",
    "DIFERENCA_QUE_EQUILIBRA",
    "MARGEM_DO_SINAL_QUE_COMPENSA_DBM",
    "POR_QUE_IMPORTA",
    "POR_QUE_IMPORTA_O_NUMERO",
    "POR_QUE_IMPORTA_O_SINAL",
    "SEM_NUMERO",
    "Assento",
    "PlanoDoAdaptador",
    "Redistribuicao",
    "Reparticao",
    "microfone_nasce_ligado",
    "ordem_de_redistribuicao",
    "ordem_dos_destinos",
    "plano_por_adaptador",
    "repartir_a_formacao",
]
