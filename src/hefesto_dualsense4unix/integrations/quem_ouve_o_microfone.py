"""Quem está com o microfone DESTE controle aberto — a PEÇA A da LUZ-DO-MIC-01.

A luz do botão de mudo deixou de ser espelho do mudo e passou a responder
*"alguém está me ouvindo agora?"* (decisão, 02/09/2026, em
a sprint `LUZ-DO-MIC-01`).
O estado ``aceso fixo`` da §1 é literalmente a resposta deste módulo: **algum
app está com o microfone deste controle aberto**.

A casa já sabia listar as FONTES de DualSense
(:func:`~hefesto_dualsense4unix.integrations.eleicao_de_microfone.fontes_de_captura_agora`)
e já sabia casar controle com dispositivo USB (``casamento_usb_agora``). O que
o produto nunca perguntou é **quem está lendo uma fonte** — medido em 03/09/2026,
``grep`` por ``source-outputs`` em ``src/`` devolvia zero. É o que nasce aqui.

O QUE ISTO NÃO FAZ, e cada linha é uma decisão:

* **Não mede nível.** "Está entrando som" é a PEÇA B
  (``integrations/nivel_do_microfone.py``). Aqui a pergunta é só "está aberto".
* **Não escreve no controle.** Quem decide e escreve é a PEÇA C
  (``daemon/subsystems/luz_do_mic.py``). Este módulo só LÊ.
* **Não abre stream de captura.** Ler a lista não prende a fonte; abrir um
  stream prenderia o nó em ``RUNNING`` e faria a própria régua mentir.

AS TRÊS ARMADILHAS QUE ESTE MÓDULO EXISTE PARA NÃO CAIR — as três medidas em
03/09/2026, nesta máquina, e nenhuma dá erro quando se cai:

1. **``target.object`` NÃO diz de que fonte o stream lê.** Ele só existe quando
   o cliente pediu um device explícito, e SOME quando o app grava da fonte
   padrão — que nesta máquina é justamente o microfone do DualSense. Um leitor
   escrito com ele fica verde no teste (onde alguém sempre passa um device) e
   CEGO para o app que mais importa. O único elo confiável é o campo
   ``Source: <índice>``, cruzado com a coluna 1 de ``pactl list sources short``
   (:func:`nomes_de_fonte_por_indice`).
2. **O ``pactl`` desta máquina responde em português** (``Saída da fonte #``,
   ``Fonte:``, ``Cork: não``). Um parser que ancore no rótulo do texto acha
   ZERO aqui e devolve lista vazia — e lista vazia se lê como "ninguém está
   ouvindo", que é uma resposta plausível e falsa. Desde 08/10/2026 o texto nem
   é lido: ``pactl --format=json`` traz o campo ``source`` e o ``corked`` com
   nome, e sem a porta do JSON a leitura é ``lida=False``.
3. **O medidor do próprio Hefesto não pode contar como ouvinte.** Se contar, a
   luz acende sozinha e a peça inteira mente — é o risco central que a §3 da
   sprint nomeia. Ver :func:`e_stream_do_hefesto`.

**A JUNTA COM A PEÇA B NÃO É UM NOME COMBINADO — É UM ESPAÇO DE NOME.** O
stream do medidor foi visto em DUAS formas no mesmo dia (``parec`` pulse, com
``application.process.id``; ``pw-cat`` nativo, sem PID nenhum), e a PEÇA B
nasceu na mesma leva que esta: o nome exato pelo qual a peça se anuncia não estava
fixado quando este arquivo foi escrito. Combinar uma string literal com esse nome
criaria DOIS donos do mesmo nome, que é como esta casa fabrica divergência
silenciosa — e o sintoma aqui seria a luz acesa para sempre.

Então aqui não se combina nome: reconhece-se o **espaço de nome**
(:data:`PREFIXO_PROPRIEDADE_HEFESTO`, :data:`MARCA_HEFESTO`) e o **modo de
pico**, que são propriedades da forma do stream e não de um acordo. Quem
declara continua sendo a PEÇA B (``nivel_do_microfone.propriedades_do_medidor``,
que este módulo NÃO importa, para não morrer se a peça faltar); quem reconhece é
esta. O teste ``test_quem_ouve_o_microfone.py`` faz o encontro das duas e é o
que reprova se as duas se afastarem.

**A JUNTA COM A PEÇA C É O TIPO DE RETORNO.** O laço da luz aceita o retorno
só quando ele é um ``dict`` (``daemon/subsystems/luz_do_mic.py``, ``_perguntar``:
``return valor if isinstance(valor, dict) else None``) — devolver outra coisa
não dá erro, dá a luz apagada para sempre. Por isso :func:`quem_ouve_agora` é
literalmente o ``{uniq: [nomes]}`` da §3, e a leitura rica mora em
:func:`ler_quem_ouve`, com outro nome, de propósito.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from hefesto_dualsense4unix.integrations import eleicao_de_microfone, porta_do_som
from hefesto_dualsense4unix.integrations.fontes_de_captura import (
    PREFIXO_SOURCE_CANAL_DO_MIC,
    PREFIXO_SOURCE_PONTE_BT,
    CasamentoUSB,
    escolher_fonte,
    fonte_crua_da_voz,
    fontes_dualsense,
    sem_os_nos_nossos,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


def _rodar(argv: list[str]) -> tuple[int, str]:
    """O executor da eleição, resolvido na hora da chamada, nunca na do import."""
    return eleicao_de_microfone._rodar(argv)


def casamento_usb_agora(uniqs: list[str]) -> CasamentoUSB | None:
    """O casamento USB da eleição, resolvido na hora da chamada, nunca na do import."""
    return eleicao_de_microfone.casamento_usb_agora(uniqs)

MARCA_HEFESTO = "hefesto"

PREFIXO_PROPRIEDADE_HEFESTO = "hefesto."

CHAVE_DO_MODO_DE_PICO = "resample.peaks"

_MAX_ANCESTRAIS = 6


@dataclass(frozen=True)
class StreamDeCaptura:
    """Um bloco de ``pactl list source-outputs`` — alguém lendo uma fonte."""

    indice: int
    fonte: int
    corked: bool
    props: dict[str, str] = field(default_factory=dict)

    @property
    def nome_do_cliente(self) -> str:
        """Como este stream se apresenta — o que a luz vai poder nomear."""
        for chave in ("application.name", "node.name", "media.name"):
            valor = self.props.get(chave, "").strip()
            if valor:
                return valor
        return ""

    @property
    def pid(self) -> int | None:
        """O PID do processo dono, quando ele existe."""
        bruto = self.props.get("application.process.id", "").strip()
        try:
            return int(bruto)
        except ValueError:
            return None


@dataclass(frozen=True)
class LeituraDeOuvintes:
    """A resposta inteira de um ciclo — e distingue três coisas."""

    por_uniq: dict[str, list[str]] = field(default_factory=dict)
    pausados_por_uniq: dict[str, list[str]] = field(default_factory=dict)
    sem_canal: tuple[str, ...] = ()
    lida: bool = True

    def alguem_ouve(self, uniq: str) -> bool | None:
        """``True``/``False`` por controle — e ``None`` quando não dá para saber."""
        if not self.lida or uniq not in self.por_uniq:
            return None
        return bool(self.por_uniq[uniq])


def nomes_de_fonte_por_indice(saida_pactl: str) -> dict[int, str]:
    """``{índice: nome}`` a partir de ``pactl list sources short``."""
    mapa: dict[int, str] = {}
    for linha in saida_pactl.splitlines():
        partes = linha.split("\t")
        if len(partes) < 2:
            continue
        try:
            indice = int(partes[0].strip())
        except ValueError:
            continue
        nome = partes[1].strip()
        if nome:
            mapa[indice] = nome
    return mapa


def streams_de_captura(saida_pactl: str) -> list[StreamDeCaptura]:
    """Os fluxos de ``pactl --format=json list source-outputs``, já em estrutura."""
    saidas: list[StreamDeCaptura] = []
    for fluxo in porta_do_som.fluxos_do_texto(saida_pactl):
        if not fluxo.alvo.isdigit():
            continue
        saidas.append(
            StreamDeCaptura(
                indice=fluxo.indice,
                fonte=int(fluxo.alvo),
                corked=bool(fluxo.corked),
                props=dict(fluxo.propriedades),
            )
        )
    return saidas


_NOMES_DE_NO_DESTA_CASA = (PREFIXO_SOURCE_CANAL_DO_MIC, PREFIXO_SOURCE_PONTE_BT)


def _sem_os_nossos_nomes_de_no(cmdline: str) -> str:
    """A linha de comando sem os prefixos de nó que esta casa publica."""
    for prefixo in _NOMES_DE_NO_DESTA_CASA:
        cmdline = cmdline.replace(prefixo.lower(), "")
    return cmdline


def _cmdline(pid: int, raiz_proc: Path) -> str:
    """A linha de comando do processo, em minúscula — ``""`` se não der."""
    try:
        bruto = (raiz_proc / str(pid) / "cmdline").read_bytes()
    except OSError:
        return ""
    return bruto.replace(b"\0", b" ").decode("utf-8", "replace").lower()


def _ppid(pid: int, raiz_proc: Path) -> int | None:
    """O pai do processo, lido do campo 4 de ``/proc/<pid>/stat``."""
    try:
        stat = (raiz_proc / str(pid) / "stat").read_text(encoding="utf-8")
    except OSError:
        return None
    _, _, resto = stat.rpartition(")")
    campos = resto.split()
    if len(campos) < 2:
        return None
    try:
        return int(campos[1])
    except ValueError:
        return None


def descende_do_hefesto(pid: int | None, raiz_proc: Path | str = "/proc") -> bool:
    """O processo (ou algum ancestral próximo) é do Hefesto?"""
    if pid is None:
        return False
    raiz = Path(raiz_proc)
    atual: int | None = pid
    for _ in range(_MAX_ANCESTRAIS):
        if atual is None or atual <= 1:
            return False
        if MARCA_HEFESTO in _sem_os_nossos_nomes_de_no(_cmdline(atual, raiz)):
            return True
        atual = _ppid(atual, raiz)
    return False


def e_stream_do_hefesto(stream: StreamDeCaptura, raiz_proc: Path | str = "/proc") -> bool:
    """Este stream é NOSSO? — o risco central da peça, em uma função."""
    props = stream.props
    for chave, valor in props.items():
        if chave.lower().startswith(PREFIXO_PROPRIEDADE_HEFESTO) and valor.strip():
            return True
    if MARCA_HEFESTO in props.get("application.id", "").lower():
        return True
    if MARCA_HEFESTO in stream.nome_do_cliente.lower():
        return True
    if MARCA_HEFESTO in props.get("node.name", "").lower():
        return True
    if props.get(CHAVE_DO_MODO_DE_PICO, "").strip().lower() == "true":
        return True
    return descende_do_hefesto(stream.pid, raiz_proc)


def ouvintes_por_fonte(
    saida_source_outputs: str,
    saida_sources_short: str,
    raiz_proc: Path | str = "/proc",
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """``({fonte: [ouvintes]}, {fonte: [pausados]})`` — os dois, por NOME de fonte."""
    nomes = nomes_de_fonte_por_indice(saida_sources_short)
    ouvindo: dict[str, list[str]] = {}
    pausados: dict[str, list[str]] = {}
    for stream in streams_de_captura(saida_source_outputs):
        nome_da_fonte = nomes.get(stream.fonte)
        if not nome_da_fonte:
            continue
        if e_stream_do_hefesto(stream, raiz_proc):
            continue
        alvo = pausados if stream.corked else ouvindo
        alvo.setdefault(nome_da_fonte, []).append(stream.nome_do_cliente)
    return ouvindo, pausados


def _os_nos_que_carregam_a_voz(
    no_do_controle: str,
    fontes: list[str],
    uniq: str,
    uniqs: list[str],
    usb: CasamentoUSB | None,
) -> list[str]:
    """Os nós por onde a voz deste controle passa: o que ele usa e o do kernel que o alimenta.

    No cabo o canal `hefesto_mic_*` é alimentado pela placa física, e um app
    escolhido pelo nome da placa a ouve sem passar pelo canal. A segunda
    pergunta é a do `bt_mic` ao erguer o canal (`escolher_fonte` sobre
    `sem_os_nos_nossos`): a lista INTEIRA, para o veto do USB e o um-para-um
    valerem. No rádio não há nó do kernel e a função devolve `None`; no «Nativo» e
    antes do canal subir os dois nós são o mesmo, e entra uma vez só. Com a voz filtrada
    de pé, o canal cru que a alimenta também carrega a voz, para quem o grava pelo nome.
    """
    nos = [no_do_controle]
    cru = fonte_crua_da_voz(no_do_controle)
    if cru not in nos:
        nos.append(cru)
    do_kernel = escolher_fonte(sem_os_nos_nossos(fontes), uniq, uniqs, usb)
    if do_kernel is not None and do_kernel not in nos:
        nos.append(do_kernel)
    return nos


def _ler_se_respondeu(argv: list[str]) -> str | None:
    """O executor desta peça na forma da porta do som: ``None`` quando o ``rc`` falhou."""
    rc, saida = _rodar(argv)
    return saida if rc == 0 else None


def quem_ouve_agora(
    uniqs: list[str], raiz_proc: Path | str = "/proc"
) -> dict[str, list[str]] | None:
    """``{uniq: [nomes dos clientes]}`` — o contrato da §3, e nada além dele."""
    leitura = ler_quem_ouve(uniqs, raiz_proc)
    return leitura.por_uniq if leitura.lida else None


def ler_quem_ouve(
    uniqs: list[str], raiz_proc: Path | str = "/proc"
) -> LeituraDeOuvintes:
    """A leitura de um ciclo, inteira: quem ouve, quem pausou, quem não tem canal.

    Três chamadas de ``pactl`` no pior caso — ``source-outputs``,
    ``sources short`` e a lista que o casamento USB pede —, ~6,8 ms de CPU,
    0,68% de um núcleo a 1 Hz (medido em 03/09/2026). O custo é **O(1) no
    número de controles**: uma chamada lista os streams de todas as fontes de
    uma vez, então quatro controles custam a mesma leitura que um.

    Sem fonte de DualSense nenhuma a terceira chamada nem acontece: não há o
    que casar, e todo controle vai para ``sem_canal``.

    Toda não-resposta é resposta. ``rc != 0`` no ``source-outputs`` devolve
    ``lida=False`` — "não sei" —, e não a lista vazia, que diria "ninguém está
    ouvindo" com a mesma cara.
    """
    if not uniqs:
        return LeituraDeOuvintes(lida=True)

    saida_so = porta_do_som.ler_a_lista("source-outputs", _ler_se_respondeu)
    if saida_so is None or porta_do_som.lista_do_json(saida_so) is None:
        logger.debug("pactl list source-outputs sem JSON: não sei quem ouve")
        return LeituraDeOuvintes(lida=False)

    rc_short, saida_short = _rodar(["pactl", "list", "sources", "short"])
    if rc_short != 0:
        logger.debug("pactl list sources short falhou (rc=%s): não sei quem ouve", rc_short)
        return LeituraDeOuvintes(lida=False)

    fontes = fontes_dualsense(saida_short)
    if not fontes:
        return LeituraDeOuvintes(sem_canal=tuple(uniqs), lida=True)

    ouvindo, pausados = ouvintes_por_fonte(saida_so, saida_short, raiz_proc)
    usb = casamento_usb_agora(uniqs)

    por_uniq: dict[str, list[str]] = {}
    pausados_por_uniq: dict[str, list[str]] = {}
    sem_canal: list[str] = []
    for uniq in uniqs:
        fonte = escolher_fonte(fontes, uniq, uniqs, usb)
        if fonte is None:
            sem_canal.append(uniq)
            continue
        nos = _os_nos_que_carregam_a_voz(fonte, fontes, uniq, uniqs, usb)
        por_uniq[uniq] = [nome for no in nos for nome in ouvindo.get(no, ())]
        pausados_por_uniq[uniq] = [nome for no in nos for nome in pausados.get(no, ())]
    return LeituraDeOuvintes(
        por_uniq=por_uniq,
        pausados_por_uniq=pausados_por_uniq,
        sem_canal=tuple(sem_canal),
        lida=True,
    )


__all__ = [
    "CHAVE_DO_MODO_DE_PICO",
    "MARCA_HEFESTO",
    "PREFIXO_PROPRIEDADE_HEFESTO",
    "LeituraDeOuvintes",
    "StreamDeCaptura",
    "descende_do_hefesto",
    "e_stream_do_hefesto",
    "ler_quem_ouve",
    "nomes_de_fonte_por_indice",
    "ouvintes_por_fonte",
    "quem_ouve_agora",
    "streams_de_captura",
]
