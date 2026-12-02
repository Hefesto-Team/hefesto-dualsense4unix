"""dicas_da_conexao.py — as dicas da aba Conexões: cartões de poucas palavras, com UM gesto.

AS-DICAS-SAO-CARTOES-COM-UM-GESTO-01 (04/10/2026), o desenho 4 que o usuário aprovou. O usuário
pediu «a ideia é educar o user: pouco texto, muito mais intuitivo e orgânico». O quadro de
frases (CERTO/AJUSTAR) e o quadro «Sugestão de Conexão» viram uma fileira de cartões:

* **três a cinco palavras** no título («Meio sufocado», «Wi-Fi colado nos rádios»);
* **o pictograma do que muda** (`P2 · Meio → Direita`) quando há destino;
* **um botão de ação** por cartão, e só um;
* **o porquê numa frase só**, atrás do ⓘ;
* os **quatro que mais pesam** aparecem, numa fileira de cartões da mesma altura; o próximo entra
  quando se ignora ou resolve um (sem «mais N», desenho aprovado de 05/10/2026). O que está certo
  não ganha linha: sem dica nenhuma, a aba diz só «Tudo certo».

Este módulo é puro: entram fatos já lidos (as ordens do exame, a proposta da central, as quedas do
Wi-Fi), sai o :class:`Painel`. Quem desenha é ``interface.conexoes.html_das_dicas``; quem lê os
fatos é o pacote da aba 08. Nenhuma frase de medição nasce aqui: o porquê vem da ordem ou da
conferência que o dono já escreveu, cortado na primeira frase.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from hefesto_dualsense4unix.integrations import ordens_da_mesa as ordens

PALAVRAS_NO_TITULO = 5
CARTOES_VISIVEIS = 4
PALAVRAS_NO_GESTO = 2
LIMITE_DA_FRASE = 160

GRAVE = "grave"
AJUSTE = "ajuste"
NOTA = "nota"
PESO_DO_NIVEL = {GRAVE: 3, AJUSTE: 2, NOTA: 1}
PALAVRA_DO_NIVEL = {GRAVE: "Urgente", AJUSTE: "Ajuste", NOTA: "Nota"}

ICONE_RADIO = "radio"
ICONE_WIFI = "wifi"
ICONE_TECLADO = "teclado"
ICONE_ENTRADA = "hub"
ICONE_AJUDA = "ajuda"
ICONE_PULSO = "pulso"

MOVER = "mover"
MAPA = "mapa"
PAREAR = "parear"
IGNORAR = "ignorar"
VOLTAR_A_MOSTRAR = "voltar-a-mostrar"

PAGINA_DO_MAPA = "mapa-das-portas.html"
ANCORA_DA_ENTRADA = "#entrada-"
GESTO_DE_MOVER = "aceitar-sugestao"
GESTO_DE_IGNORAR = "ignorar"
GESTO_DE_PAREAR_O_PEDIDO = "parear-o-pedido"

ROTULO_VER_NO_MAPA = "Ver no mapa"
ROTULO_IGNORAR = "Ignorar"
ROTULO_MOVER = "Mover"
ROTULO_VOLTAR_A_MOSTRAR = "Mostrar"
ROTULO_PAREAR = "Parear"

SEM_CAUSA_DA_QUEDA = "A placa saiu do barramento e voltou; o diário do kernel não diz a causa."

DA_ORDEM: dict[str, tuple[str, str, str]] = {
    ordens.R1_RADIO_LARGO_NO_MESMO_HUB: (
        ICONE_WIFI, "Wi-Fi colado nos rádios", ROTULO_VER_NO_MAPA),
    ordens.R2_DOIS_RADIOS_COLADOS: (
        ICONE_RADIO, "Dois rádios colados", ROTULO_VER_NO_MAPA),
    ordens.R3_DONGLE_ATRAS_DE_HUB: (
        ICONE_RADIO, "Bluetooth atrás de hub", ROTULO_VER_NO_MAPA),
    ordens.R4_TECLADO_SO_NO_HUB: (
        ICONE_TECLADO, "Teclado só no hub", ROTULO_VER_NO_MAPA),
    ordens.R5_DONGLE_DORME: (
        ICONE_RADIO, "Bluetooth pode dormir", ROTULO_VER_NO_MAPA),
    ordens.R6_ENTRADA_RECLAMOU_DE_CORRENTE: (
        ICONE_ENTRADA, "Entrada com pouca energia", ROTULO_VER_NO_MAPA),
}

DA_CONFERENCIA: dict[str, tuple[str, str, str]] = {
    "energia_do_radio": (ICONE_RADIO, "Rádio pode desligar", "Energia do rádio"),
    "energia_das_portas": (ICONE_ENTRADA, "Entrada com pouca energia", "Energia das entradas"),
    "suporte_ao_controle": (ICONE_AJUDA, "Suporte ao controle ausente", "Suporte ao controle"),
    "pareamentos": (ICONE_RADIO, "Pareamento incompleto", "Pareamentos salvos"),
    "vizinhanca_das_portas": (
        ICONE_WIFI, "Wi-Fi colado no Bluetooth", "Rádios longe um do outro"),
}
TITULO_SEM_VERBETE = "Não deu para olhar"

_FIM_DA_FRASE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ«\"])")
_TAGS = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class Acao:
    """O único botão do cartão. ``href`` é navegação; ``gesto`` é o que o piloto leva ao Python."""

    tipo: str
    rotulo: str
    gesto: str = ""
    href: str = ""
    dados: tuple[tuple[str, str], ...] = ()
    titulo: str = ""


@dataclass(frozen=True)
class Dica:
    """Um cartão. ``titulo`` tem de três a cinco palavras; ``porque`` é UMA frase."""

    chave: str
    icone: str
    titulo: str
    nivel: str
    acao: Acao
    porque: str = ""
    cura: str = ""
    de: str = ""
    para: str = ""
    detalhe: str = ""
    ignorar: Acao | None = None
    calada: bool = False
    primeiro: bool = False
    assunto: str = ""

    @property
    def peso(self) -> int:
        return PESO_DO_NIVEL[self.nivel]


@dataclass(frozen=True)
class Painel:
    """O que a aba mostra: os cartões que pesam, o resto em «mais N», e o que está certo."""

    visiveis: tuple[Dica, ...] = ()
    demais: tuple[Dica, ...] = ()
    certos: tuple[str, ...] = field(default_factory=tuple)

    @property
    def vazio(self) -> bool:
        return not self.visiveis and not self.demais


def mapa_na_entrada(entrada: str = "") -> str:
    """O endereço do mapa das conexões, direto na entrada `entrada` quando o número se sabe."""
    numero = str(entrada or "").strip()
    return f"{PAGINA_DO_MAPA}{ANCORA_DA_ENTRADA}{numero}" if numero.isalnum() else PAGINA_DO_MAPA


def limitar_o_titulo(titulo: str) -> str:
    """Corta no limite de palavras, sem reticências (passar do limite é erro de quem escreveu)."""
    return " ".join(titulo.split()[:PALAVRAS_NO_TITULO])


def uma_frase(texto: str, limite: int = LIMITE_DA_FRASE) -> str:
    """A primeira frase do texto, sem marcação e no limite — o que cabe atrás do ⓘ."""
    limpo = " ".join(_TAGS.sub(" ", str(texto or "")).split())
    primeira = _FIM_DA_FRASE.split(limpo, maxsplit=1)[0].strip()
    if len(primeira) <= limite:
        return primeira
    corte = primeira[:limite].rsplit(" ", 1)[0].rstrip(",;:")
    return corte + "…"


def _nivel_do_estado(estado: str) -> str:
    por_estado = {"problema": GRAVE, "atencao": AJUSTE}  # (noqa-acento)
    return por_estado.get(estado, NOTA)


def dica_da_ordem(
    ordem: object,
    estado: str,
    *,
    slot: int,
    calada: bool = False,
    de: str = "",
    para: str = "",
    cura: str = "",
    dica_de_ignorar: str = "",
    dica_de_voltar: str = "",
    entrada: str = "",
) -> Dica:
    """O cartão de uma ordem do catálogo, com o destino quando a ordem o tem; o «Ver no mapa»
    chega na entrada de número `entrada`.

    ``slot`` é a linha do exame onde a ordem mora: o ``ignorar`` a chama por ele.
    """
    chave = str(getattr(ordem, "chave", ""))
    destino = str(getattr(ordem, "destino", "") or "")
    icone, titulo, rotulo = DA_ORDEM.get(chave, (
        ICONE_AJUDA, str(getattr(ordem, "acao", "") or ""),  # (noqa-acento)
        ROTULO_VER_NO_MAPA))
    por_que = getattr(getattr(ordem, "por_que_importa", None), "texto", "")
    return Dica(
        chave=chave, icone=icone, titulo=limitar_o_titulo(titulo),
        nivel=_nivel_do_estado(estado),
        acao=_acao_de_ignorar_de_volta(slot, dica_de_voltar) if calada
        else Acao(MAPA, rotulo, href=mapa_na_entrada(entrada)),
        porque=uma_frase(por_que), cura=cura,
        de=de if destino else "", para=para if destino else "",
        ignorar=Acao(IGNORAR, ROTULO_IGNORAR, GESTO_DE_IGNORAR, dados=(("v", str(slot)),),
                     titulo=dica_de_ignorar),
        calada=calada,
    )


def _acao_de_ignorar_de_volta(slot: int, titulo: str = "") -> Acao:
    return Acao(VOLTAR_A_MOSTRAR, ROTULO_VOLTAR_A_MOSTRAR, GESTO_DE_IGNORAR,
                dados=(("v", str(slot)),), titulo=titulo)


ASSUNTO_DA_CONFERENCIA: dict[str, str] = {
    "energia_do_radio": "Energia do rádio",
    "energia_das_portas": "Energia das entradas",
    "suporte_ao_controle": "Suporte ao controle",
    "pareamentos": "Pareamentos salvos",
    "vizinhanca_das_portas": "Vizinhança das portas",
}


def dica_da_conferencia(
    chave: str, rotulo: str, estado: str, porque: str, cura: str = ""
) -> Dica:
    """O cartão de uma conferência: o ícone diz o assunto; o título do alarme, só no alarme."""
    nivel = _nivel_do_estado(estado)
    icone, titulo, _certo = DA_CONFERENCIA.get(
        chave, (ICONE_AJUDA, limitar_o_titulo(rotulo) or TITULO_SEM_VERBETE, ""))
    assunto = ""
    if nivel == NOTA:
        titulo = TITULO_SEM_VERBETE
        assunto = ASSUNTO_DA_CONFERENCIA.get(chave) or " ".join(str(rotulo or "").split())
    return Dica(
        chave=chave, icone=icone, titulo=limitar_o_titulo(titulo), nivel=nivel,
        acao=Acao(MAPA, ROTULO_VER_NO_MAPA, href=PAGINA_DO_MAPA), porque=uma_frase(porque),
        cura=cura, assunto=assunto)


def o_que_esta_certo(chave: str, rotulo: str) -> str:
    """A palavra curta de uma conferência que deu certo, para a linha «✓ …» do fim."""
    return DA_CONFERENCIA.get(chave, ("", "", limitar_o_titulo(rotulo)))[2]


@dataclass(frozen=True)
class Movimento:
    """A proposta da central: um controle que funciona melhor noutro adaptador."""

    controle: str
    jogador: int | None
    nome_do_controle: str
    de_id: str
    de_nome: str
    para_id: str
    para_nome: str
    controles_no_de: int
    bons: int | None = None
    sufocado: bool = False
    pelo_sinal: bool = False
    sinal_aqui: int | None = None
    sinal_la: int | None = None


def dica_do_movimento(m: Movimento) -> Dica:
    """«Meio sufocado», «Esquerda dividido em 4» ou «Cosmic Red com sinal fraco», com o de→para."""
    quem = m.nome_do_controle or "O controle"
    if m.pelo_sinal:
        titulo, nivel = f"{quem} com sinal fraco", AJUSTE
        porque = (f"O sinal dele está em {m.sinal_aqui} dBm aqui; em {m.para_nome}, "
                  f"chegaria a {m.sinal_la} dBm."
                  if m.sinal_aqui is not None and m.sinal_la is not None
                  else "O sinal dele está fraco aqui e outro adaptador o ouve melhor.")
    elif m.sufocado:
        titulo, nivel = f"{m.de_nome} sufocado", GRAVE
        porque = (f"Ele usa só {m.bons} dos 79 canais: está colado no Wi-Fi e nos receptores."
                  if m.bons is not None else "Ele tem poucos canais livres para os controles.")
    else:
        titulo, nivel = f"{m.de_nome} dividido em {m.controles_no_de}", AJUSTE
        porque = (f"{m.controles_no_de} controles dividem o mesmo adaptador: "
                  "um por adaptador fica mais estável.")
    return Dica(
        chave=f"mover:{m.controle}", icone=ICONE_RADIO, titulo=limitar_o_titulo(titulo),
        nivel=nivel,
        acao=Acao(MOVER, ROTULO_MOVER, GESTO_DE_MOVER,
                  dados=(("alvo", m.controle), ("destino", m.para_id))),
        porque=uma_frase(porque), de=f"{quem} · {m.de_nome}", para=m.para_nome)


def dica_do_wifi(em_palavras: str, usb3_no_2_4: bool, causa_conhecida: str, nivel: str,
                 entrada: str = "") -> Dica:
    """O Wi-Fi que cai: «caiu N vezes em M min» e, quando é o USB 3.0 colado no 2,4, a causa."""
    return Dica(
        chave="wifi-caindo", icone=ICONE_WIFI,
        titulo="Wi-Fi caindo" if nivel == AJUSTE else "Wi-Fi apertado", nivel=nivel,
        acao=Acao(MAPA, ROTULO_VER_NO_MAPA, href=mapa_na_entrada(entrada)),
        porque=uma_frase(causa_conhecida if usb3_no_2_4 else SEM_CAUSA_DA_QUEDA),
        detalhe=em_palavras)


TITULO_DO_RECEPTOR = {"teclado": "Teclado errando", "mouse": "Mouse engasgando"}
TITULO_DO_RECEPTOR_SEM_TIPO = "Receptor sofrendo"
PORQUE_DO_RECEPTOR = {
    "teclado": "Teclas ficaram apertadas sozinhas: possível interferência no receptor 2.4G.",
    "mouse": "O mouse falhou no meio do movimento: possível interferência no receptor 2.4G.",
}
PORQUE_DO_RECEPTOR_SEM_TIPO = "O receptor 2.4G falhou: possível interferência."


def dica_do_receptor(tipo: str, texto: str, quando: str, entrada: str = "") -> Dica:
    """O receptor 2.4G que sofre («3 teclas presas em 1 h»): o mesmo botão do teclado no hub."""
    return Dica(
        chave=f"receptor-sofrendo:{tipo}", icone=ICONE_TECLADO,
        titulo=limitar_o_titulo(TITULO_DO_RECEPTOR.get(tipo, TITULO_DO_RECEPTOR_SEM_TIPO)),
        nivel=AJUSTE,
        acao=Acao(MAPA, ROTULO_VER_NO_MAPA, href=mapa_na_entrada(entrada)),
        porque=uma_frase(PORQUE_DO_RECEPTOR.get(tipo, PORQUE_DO_RECEPTOR_SEM_TIPO)),
        detalhe=f"{texto} {quando}".strip())


TITULO_DO_PEDIDO = "{nome} quer conectar"
PERTO_DE = "Perto {de}"
DICA_DO_PAREAR_O_PEDIDO = "Esquece o par velho e pareia de novo neste adaptador"


def dica_do_pedido(aparelho: str, nome: str, perto: str, destino: str) -> Dica:
    """O controle conhecido que pede para parear (O-CONTROLE-QUE-PEDE-PARA-PAREAR-…-01).

    O desenho aprovado de 05/10/2026: o ponto verde que pulsa no lugar do ícone, «Roxo quer
    conectar», «Perto da Entrada 4» e UM botão, «Parear», sem ⓘ: o título já diz o que ele quer, e
    o porquê seria texto a mais. ``perto`` já vem com a preposição («da Entrada 4», «do Meio»).
    """
    return Dica(
        chave=f"pedido:{aparelho}", icone=ICONE_PULSO,
        titulo=limitar_o_titulo(TITULO_DO_PEDIDO.format(nome=nome)), nivel=AJUSTE,
        acao=Acao(PAREAR, ROTULO_PAREAR, GESTO_DE_PAREAR_O_PEDIDO,
                  dados=(("alvo", aparelho), ("destino", destino)),
                  titulo=DICA_DO_PAREAR_O_PEDIDO),
        detalhe=PERTO_DE.format(de=perto) if perto else "",
        primeiro=True)


TITULO_DO_CABO_EM_ESPERA = "Cabo aguardando o controle"
PORQUE_DO_CABO_SEM_MOTIVO = "O cabo está ligado, e o controle ainda não passou para ele."
PORQUE_DO_CABO: dict[str, str] = {
    "modo_nativo": "O Modo Nativo mantém este controle no Bluetooth.",
    "sem_a_regra": "Atualize o Hefesto para o cabo assumir no lugar do Bluetooth.",
    "sem_gemeo": "O controle deste cabo ainda não apareceu no Bluetooth.",
    "ja_derrubado": "O Bluetooth deste controle saiu há pouco, e o cabo tenta de novo.",
    "sem_endereco": "O sistema não leu este controle, e plugar o cabo de novo resolve.",
    "o_radio_nao_soltou": "O Bluetooth não soltou este controle, e plugar o cabo de novo resolve.",
}


def dica_do_cabo_em_espera(instancia: str, motivo: str) -> Dica:
    """O cabo plugado que ainda não virou controle, e o porquê numa frase."""
    return Dica(
        chave=f"cabo-em-espera:{instancia}", icone=ICONE_ENTRADA,
        titulo=limitar_o_titulo(TITULO_DO_CABO_EM_ESPERA), nivel=AJUSTE,
        acao=Acao(MAPA, ROTULO_VER_NO_MAPA, href=PAGINA_DO_MAPA),
        porque=uma_frase(PORQUE_DO_CABO.get(motivo, PORQUE_DO_CABO_SEM_MOTIVO)))


def montar(dicas: Iterable[Dica], certos: Sequence[str] = ()) -> Painel:
    """Os que mais pesam primeiro (o nível, depois a ordem em que chegaram); as caladas no fim."""
    todas = list(dicas)
    ordenadas = sorted(
        range(len(todas)),
        key=lambda i: (todas[i].calada, not todas[i].primeiro, -todas[i].peso, i))
    pela_ordem = [todas[i] for i in ordenadas]
    return Painel(
        visiveis=tuple(pela_ordem[:CARTOES_VISIVEIS]), demais=tuple(pela_ordem[CARTOES_VISIVEIS:]),
        certos=tuple(dict.fromkeys(c for c in certos if c)))


__all__ = [
    "AJUSTE",
    "ANCORA_DA_ENTRADA",
    "ASSUNTO_DA_CONFERENCIA",
    "CARTOES_VISIVEIS",
    "DA_CONFERENCIA",
    "DA_ORDEM",
    "GRAVE",
    "MAPA",
    "MOVER",
    "NOTA",
    "PALAVRAS_NO_TITULO",
    "Acao",  # (noqa-acento)
    "Dica",
    "Movimento",
    "Painel",
    "dica_da_conferencia",
    "dica_da_ordem",
    "dica_do_cabo_em_espera",
    "dica_do_movimento",
    "dica_do_pedido",
    "dica_do_receptor",
    "dica_do_wifi",
    "limitar_o_titulo",
    "mapa_na_entrada",
    "montar",
    "o_que_esta_certo",
    "uma_frase",
]
