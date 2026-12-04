"""O canal de captura de UM controle, com o nome DELE — não o do transporte."""

from __future__ import annotations

import logging
import subprocess
import threading
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.core.formas_do_endereco import mascarar as sem_o_endereco
from hefesto_dualsense4unix.integrations import audio_control, microfone_filtrado
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
    MIC_AMOSTRAS_POR_QUADRO,
    MIC_BYTES_POR_AMOSTRA,
    MIC_CANAIS,
    MIC_TAXA_HZ,
    PRIORIDADE_SESSAO_DA_PONTE,
    SourceVirtualPipeWire,
    campo_do_controle,
    marca_do_aparelho,
    rotulo_envelheceu,
)
from hefesto_dualsense4unix.integrations.filho_de_som import (
    derrubar_leitor_de_pipe,
    lancar_leitor,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import (
    PREFIXO_SOURCE_CANAL_DO_MIC,
    so_hex,
)
from hefesto_dualsense4unix.integrations.quem_ouve_o_microfone import (
    PREFIXO_PROPRIEDADE_HEFESTO,
)

logger = logging.getLogger(__name__)

PREFIXO_CANAL = PREFIXO_SOURCE_CANAL_DO_MIC


_HEX_DE_UM_ENDERECO = 12

_SEPARADORES = (":", "-", ".", " ")

PAPEL_DO_ALIMENTADOR = "canal-do-microfone"

_ALIMENTADOR = "parec"

NOME_DO_CLIENTE_ALIMENTADOR = "hefesto-canal-do-microfone"

PROPRIEDADES_DE_NAO_CAIR = ("node.dont-fallback=true", "node.dont-reconnect=true")

Eleitor = Callable[[str], str | None]

def pedaco_do_bombeador(*, taxa_hz: int, canais: int) -> int:
    """Quanto o bombeador lê por vez, na duração do quadro do RÁDIO."""
    taxa = max(1, int(taxa_hz))
    canais_n = max(1, int(canais))
    amostras = max(1, round(taxa * MIC_AMOSTRAS_POR_QUADRO / MIC_TAXA_HZ))
    return amostras * canais_n * MIC_BYTES_POR_AMOSTRA

_LATENCIA_DO_ALIMENTADOR_MS = 40

_ESPERA_PELO_FIM_S = 2.0

_JUNTA_DO_BOMBEADOR_S = 0.5

_TIMEOUT_PACTL_S = 5.0


def sufixo_do_controle(uniq: str) -> str:
    """A marca do aparelho deste `uniq` — "" se ele não for um endereço.

    OS-NOS-DE-SOM-SEM-O-ENDERECO-NO-NOME-01 (02/10/2026): o nome do canal
    levava os seis últimos dígitos do endereço; leva a marca do aparelho
    (`dualsense_bt_audio.marca_do_aparelho`), a mesma do cabo e do rádio. **Sem
    identidade não se batiza um canal**, e ele EXIGE UM ENDEREÇO INTEIRO, não
    "seis dígitos hex em algum lugar" (medido em 05/09/2026: ``so_hex`` sobre
    ``"sem-identidade"`` devolve ``"emdedade"``).
    """
    limpo = uniq.lower()
    for separador in _SEPARADORES:
        limpo = limpo.replace(separador, "")
    if len(limpo) < _HEX_DE_UM_ENDERECO or so_hex(limpo) != limpo:
        return ""
    return marca_do_aparelho(limpo)


def nome_do_canal(uniq: str) -> str:
    """`hefesto_mic_<marca>` para este controle — "" se ele não tem identidade."""
    sufixo = sufixo_do_controle(uniq)
    return f"{PREFIXO_CANAL}{sufixo}" if sufixo else ""


def propriedades_do_canal(uniq: str) -> dict[str, str]:
    """As propriedades do ALIMENTADOR — no ESPAÇO DE NOME, nunca combinadas."""
    props = {f"{PREFIXO_PROPRIEDADE_HEFESTO}papel": PAPEL_DO_ALIMENTADOR}
    props.update((c, v) for c, _, v in (item.partition("=") for item in campo_do_controle(uniq)))
    return props


def argv_do_alimentador(uniq: str, fonte: str, *, taxa_hz: int, canais: int) -> list[str]:
    """A linha de comando do leitor que enche o fifo — nunca uma string de shell."""
    argv = [
        _ALIMENTADOR,
        f"--device={fonte}",
        "--raw",
        "--format=s16le",
        f"--rate={taxa_hz}",
        f"--channels={canais}",
        f"--latency-msec={_LATENCIA_DO_ALIMENTADOR_MS}",
        f"--client-name={NOME_DO_CLIENTE_ALIMENTADOR}",
    ]
    props = sorted(propriedades_do_canal(uniq).items())
    argv += [f"--property={chave}={valor}" for chave, valor in props]
    argv += [f"--property={par}" for par in PROPRIEDADES_DE_NAO_CAIR]
    return argv


class _Alimentador:
    """O leitor do cabo e o bombeador — as duas metades de "o cabo entra no nó"."""

    def __init__(self, uniq: str, fonte: str, source: Any, *, lancar: Any = None) -> None:
        self.uniq = uniq
        self.fonte = fonte
        self.source = source
        self._lancar = lancar or _lancar_processo
        self._proc: Any = None
        self._pedaco = pedaco_do_bombeador(taxa_hz=MIC_TAXA_HZ, canais=MIC_CANAIS)
        self._bomba: threading.Thread | None = None
        self._parando = threading.Event()

    def _formato_do_no(self) -> tuple[int, int]:
        """A taxa e os canais com que o nó foi carregado — PERGUNTADOS a ele."""
        return (
            int(getattr(self.source, "taxa_hz", MIC_TAXA_HZ)),
            int(getattr(self.source, "canais", MIC_CANAIS)),
        )

    def iniciar(self) -> bool:
        taxa_hz, canais = self._formato_do_no()
        self._pedaco = pedaco_do_bombeador(taxa_hz=taxa_hz, canais=canais)
        argv = argv_do_alimentador(
            self.uniq,
            self.fonte,
            taxa_hz=taxa_hz,
            canais=canais,
        )
        try:
            self._proc = self._lancar(argv)
        except (OSError, ValueError):
            logger.warning("canal_do_mic_alimentador_nao_lancou", exc_info=True)
            return False
        if self._proc is None or self._proc.stdout is None:
            return False
        self._bomba = threading.Thread(
            target=self._bombear, name=sem_o_endereco(f"canal-do-mic-{self.uniq}"), daemon=True
        )
        self._bomba.start()
        return True

    def morreu(self) -> bool:
        """O leitor acabou sem `parar()`: a fonte sumiu e o `parec` saiu, e o nó ficou sem cabo."""
        bomba = self._bomba
        return bomba is not None and not bomba.is_alive() and not self._parando.is_set()

    def _bombear(self) -> None:
        fluxo = self._proc.stdout
        try:
            while not self._parando.is_set():
                pedaco = fluxo.read(self._pedaco)
                if not pedaco:
                    break
                self.source.escrever(pedaco)
        except (OSError, ValueError):
            logger.debug("canal_do_mic_bomba_terminou", exc_info=True)

    def parar(self) -> None:
        """Mata o alimentador PELO PROCESSO QUE NÓS LANÇAMOS, nunca por padrão."""
        self._parando.set()
        proc = self._proc
        bomba = self._bomba
        if proc is not None:
            como = derrubar_leitor_de_pipe(
                proc,
                leitor=bomba,
                junta_s=_JUNTA_DO_BOMBEADOR_S,
                espera_s=_ESPERA_PELO_FIM_S,
            )
            logger.debug(
                "canal_do_mic_alimentador_colhido",
                extra={"uniq": self.uniq, "rc": como.codigo, "por": como.por,
                       "ms": como.ms},
            )
        elif bomba is not None and bomba.is_alive():
            bomba.join(timeout=_ESPERA_PELO_FIM_S)
        self._proc = None
        self._bomba = None


def _lancar_processo(argv: list[str]) -> Any:
    """O `Popen` de verdade, pelo dono único. Isolado para a régua trocá-lo."""
    return lancar_leitor(argv)


def _rodar_pactl(argv: list[str]) -> bool:
    """Um `pactl` curto, com teto. Isolado para a régua trocá-lo por um dublê:"""
    from hefesto_dualsense4unix.integrations import retrato_do_som

    try:
        return (
            subprocess.run(
                argv, capture_output=True, timeout=_TIMEOUT_PACTL_S, check=False
            ).returncode
            == 0
        )
    finally:
        retrato_do_som.escreveu(argv)


def _escrever_o_mudo(nome: str, valor: str, rodar: Any) -> bool:
    """Um `set-source-mute` explícito. Nunca levanta: o gesto do usuário não vira traceback."""
    try:
        return bool((rodar or _rodar_pactl)(["pactl", "set-source-mute", nome, valor]))
    except Exception:
        logger.warning("canal_do_mic_nao_escreveu_o_mudo", exc_info=True)
        return False


def desmutar(nome: str, *, rodar: Any = None) -> bool:
    """Abre o nó: `set-source-mute <nó> 0`, escrito, nunca herdado."""
    return _escrever_o_mudo(nome, "0", rodar)


def calar(nome: str, *, rodar: Any = None) -> bool:
    """Cala o nó: `set-source-mute <nó> 1`. O desligado da tela chega aqui."""
    return _escrever_o_mudo(nome, "1", rodar)


def escrever_o_mudo_no_no(nome: str, mudo: bool, *, rodar: Any = None) -> bool:
    """O mudo de uma palavra no nó: `True` cala, `False` abre."""
    return (calar if mudo else desmutar)(nome, rodar=rodar)


_DE_PE: dict[str, SourceVirtualPipeWire] = {}

_ALIMENTANDO: dict[str, _Alimentador] = {}

_FONTE_PEDIDA: dict[str, str] = {}

_ELEITOR: dict[str, Eleitor] = {}

_MUDO_ESCRITO: dict[str, bool] = {}
_VOZ_ACERTADA: dict[str, bool] = {}
_TRAVAS_DO_CANAL: dict[str, threading.Lock] = {}
_TRANCA = threading.Lock()


def _passar_a_escolha_do_usuario(uniq: str, nome: str) -> None:
    """A fonte padrão gravada no nome velho deste canal passa ao nome novo. Nunca levanta."""
    from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
        passar_a_escolha_gravada_ao_nome_novo,
    )

    try:
        passar_a_escolha_gravada_ao_nome_novo(uniq, nome, prefixo=PREFIXO_CANAL)
    except Exception:
        logger.warning("canal_do_mic_escolha_nao_passou_ao_nome_novo", exc_info=True)


def _a_palavra_do_usuario(uniq: str) -> bool | None:
    """O que o usuário disse sobre este microfone (`False` = calado).

    `None` = nada, ou ninguém atende.
    """
    from hefesto_dualsense4unix.integrations.eleicao_de_microfone import palavra_no_ar

    return palavra_no_ar(uniq)


def escrever_o_mudo(uniq: str, mudo: bool, *, rodar: Any = None, lancar: Any = None) -> bool:
    """O mudo da palavra de produto chega ao nó deste controle, e SÓ quando difere do
    último escrito.

    `True` = escreveu. Escrever a cada volta desfaria um mudo posto de fora
    (a tecla de mudo do sistema, o `pavucontrol`); a memória por canal é o que
    separa o ato do usuário do gesto de terceiros. O alimentador do cabo segue a
    palavra antes disso, mesmo quando o mudo já estava escrito
    (:func:`_alimentador_segue_a_palavra`).
    """
    _alimentador_segue_a_palavra(uniq, mudo, lancar=lancar)
    with _TRANCA:
        source = _DE_PE.get(uniq)
        if source is None or _MUDO_ESCRITO.get(uniq) is mudo:
            return False
        nome = source.nome
    if rodar is None:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import pactl_mudo

        if pactl_mudo():
            return False
    if not escrever_o_mudo_no_no(nome, mudo, rodar=rodar):
        return False
    with _TRANCA:
        if _DE_PE.get(uniq) is source:
            _MUDO_ESCRITO[uniq] = mudo
    return True


def abrir(
    uniq: str,
    descricao: str,
    *,
    fonte: str | None = None,
    fabrica: Any = None,
    lancar: Any = None,
    rodar: Any = None,
    filtrar: Any = None,
    eleger: Eleitor | None = None,
) -> SourceVirtualPipeWire | None:
    """Sobe o canal deste controle, ou devolve o que já estava de pé.

    A voz filtrada (:mod:`integrations.microfone_filtrado`) nasce junto, sobre
    este canal, no cabo e no rádio; ``filtrar`` troca o lançador do filtro.
    ``eleger`` é quem responde, agora, a fonte do kernel DESTE controle (o mesmo
    caminho que escolheu ``fonte``): quando a fonte pedida some do servidor, o
    alimentador se ergue pela eleição, nunca pelo nome guardado nem pelo padrão.
    """
    nome = nome_do_canal(uniq)
    if not nome:
        logger.debug("canal_do_mic_sem_identidade", extra={"uniq": uniq})
        return None
    with _trava_do_canal(uniq):
        with _TRANCA:
            ja = _DE_PE.get(uniq)
        if ja is not None:
            return ja
        construir = fabrica or SourceVirtualPipeWire
        try:
            source = construir(nome=nome, descricao=descricao)
            source.controle = uniq
            if not source.iniciar():
                return None
        except Exception:
            logger.warning("canal_do_mic_nao_subiu", exc_info=True)
            return None
        _passar_a_escolha_do_usuario(uniq, nome)
        lida = _fonte_eleita(uniq, fonte, eleger)
        escrito, alimentador = _ligar_o_canal(uniq, source, lida, lancar=lancar, rodar=rodar)
        with _TRANCA:
            _DE_PE[uniq] = source
            _FONTE_PEDIDA[uniq] = str(lida or fonte or "")
            if eleger is not None:
                _ELEITOR[uniq] = eleger
            _guardar_o_ligado(uniq, escrito, alimentador)
        _seguir_a_palavra_que_mudou(uniq, escrito, lancar=lancar, rodar=rodar)
    _filtrar(uniq, nome, descricao, filtrar)
    return source


def _trava_do_canal(uniq: str) -> threading.Lock:
    """A trava de quem constrói ou refaz o canal DESTE controle: serializa o `abrir`, o
    renascimento e o `fechar`, e deixa a `_TRANCA` das tabelas livre enquanto o processo filho roda.
    """
    with _TRANCA:
        return _TRAVAS_DO_CANAL.setdefault(uniq, threading.Lock())


def _guardar_o_ligado(
    uniq: str, escrito: bool | None, alimentador: _Alimentador | None
) -> None:
    """O mudo escrito e o alimentador entram nas tabelas. Chamado com a trava."""
    if escrito is not None:
        _MUDO_ESCRITO[uniq] = escrito
    if alimentador is not None:
        _ALIMENTANDO[uniq] = alimentador


def _seguir_a_palavra_que_mudou(
    uniq: str, escrito: bool | None, *, lancar: Any, rodar: Any
) -> None:
    """A palavra que mudou enquanto o canal subia, fora das tabelas, chega ao nó já publicado."""
    if escrito is None:
        return
    agora = _a_palavra_do_usuario(uniq) is False
    if agora is not escrito:
        escrever_o_mudo(uniq, agora, lancar=lancar, rodar=rodar)


def _ligar_o_canal(
    uniq: str, source: Any, fonte: str | None, *, lancar: Any, rodar: Any
) -> tuple[bool | None, _Alimentador | None]:
    """O mudo escrito e o alimentador no ar, no canal que acabou de subir. Fora da trava.

    Devolve `(mudo escrito ou None, alimentador de pé ou None)` para quem publica nas tabelas.
    Com o microfone desligado por quem usa (a palavra `False`), o nó nasce calado e o alimentador
    não nasce: a captura do aparelho no cabo fica fechada até a palavra mudar
    (D-2011-O-MICROFONE-DESLIGADO-NAO-ABRE-A-CAPTURA-DO-CABO).
    """
    mudo = _a_palavra_do_usuario(uniq) is False
    escrito: bool | None = None
    if escrever_o_mudo_no_no(source.nome, mudo, rodar=rodar):
        escrito = mudo
    else:
        logger.warning("canal_do_mic_nao_escreveu_o_mudo_ao_nascer", extra={"source": source.nome})
    if not fonte:
        return escrito, None
    if mudo:
        logger.info("canal_do_mic_alimentador_espera_a_palavra", extra={"uniq": uniq})
        return escrito, None
    return escrito, _novo_alimentador(uniq, source, fonte, lancar=lancar)


def _novo_alimentador(uniq: str, source: Any, fonte: str, *, lancar: Any) -> _Alimentador | None:
    """O `parec` deste canal no ar, pela fonte pedida; `None` = não subiu."""
    alimentador = _Alimentador(uniq, fonte, source, lancar=lancar)
    return alimentador if alimentador.iniciar() else None


def _erguer_o_alimentador(uniq: str, source: Any, fonte: str, *, lancar: Any) -> bool:
    """O `parec` deste canal no ar e na tabela. Chamado com a trava."""
    alimentador = _novo_alimentador(uniq, source, fonte, lancar=lancar)
    if alimentador is None:
        return False
    _ALIMENTANDO[uniq] = alimentador
    return True


def _fontes_do_servidor() -> list[str] | None:
    """As fontes de captura de DualSense que o servidor lista agora; `None` = ele não respondeu."""
    from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl
    from hefesto_dualsense4unix.integrations.fontes_de_captura import fontes_dualsense

    saida = rodar_pactl(["pactl", "list", "sources", "short"])
    return None if saida is None else fontes_dualsense(saida)


def _fonte_eleita(
    uniq: str, fonte: str | None, eleger: Eleitor | None, *, lista: list[str] | None = None
) -> str | None:
    """A fonte que o alimentador deste controle lê agora; `None` = nenhuma do controle.

    A pedida, enquanto o servidor a lista (ou não responde). Sumida, porque a placa trocou de
    perfil e o nome mudou, a fonte se pergunta de novo ao ``eleger``, pelo que identifica o
    aparelho; sem resposta, nenhuma: o canal fica sem cabo e nunca lê o microfone do computador.
    Sem ``eleger`` (o rádio, ou quem não sabe eleger), a pedida vale como veio. Fora das travas.
    """
    if not fonte or eleger is None:
        return fonte or None
    if lista is None:
        lista = _fontes_do_servidor()
    if lista is None or fonte in lista:
        return fonte
    try:
        nova = eleger(uniq)
    except Exception:
        logger.warning("canal_do_mic_eleicao_da_fonte_falhou", exc_info=True)
        nova = None
    logger.warning(
        "canal_do_mic_fonte_sumiu_do_servidor",
        extra={"uniq": uniq, "pedida": fonte, "eleita": nova or ""},
    )
    return nova or None


def _alimentador_segue_a_palavra(uniq: str, calado: bool, *, lancar: Any = None) -> None:
    """O alimentador do cabo acompanha a palavra: calado, o `parec` sai; aberto, sobe na hora.

    Só o canal de pé com fonte pedida (o cabo) tem alimentador; o do rádio é enchido pela ponte e
    não muda aqui. Aberto, sobe na fonte que o controle tem agora (:func:`_fonte_eleita`). Nunca
    levanta: o gesto de quem usa não vira traceback.
    """
    sair: _Alimentador | None = None
    with _TRANCA:
        source = _DE_PE.get(uniq)
        fonte = _FONTE_PEDIDA.get(uniq) or ""
        eleger = _ELEITOR.get(uniq)
        if source is None or not fonte:
            return
        if calado:
            sair = _ALIMENTANDO.pop(uniq, None)
        elif uniq in _ALIMENTANDO:
            return
    if not calado:
        _erguer_pela_palavra(uniq, source, _fonte_eleita(uniq, fonte, eleger), lancar=lancar)
        return
    if sair is None:
        return
    try:
        sair.parar()
    except Exception:
        logger.warning("canal_do_mic_alimentador_nao_parou", exc_info=True)
        return
    logger.info("canal_do_mic_alimentador_calado_pela_palavra", extra={"uniq": uniq})


def _erguer_pela_palavra(uniq: str, source: Any, fonte: str | None, *, lancar: Any) -> None:
    """O `parec` que a palavra aberta pede, na fonte eleita, se o canal ainda é o mesmo."""
    if not fonte:
        return
    with _TRANCA:
        if _DE_PE.get(uniq) is not source or uniq in _ALIMENTANDO:
            return
        _FONTE_PEDIDA[uniq] = fonte
        try:
            subiu = _erguer_o_alimentador(uniq, source, fonte, lancar=lancar)
        except Exception:
            logger.warning("canal_do_mic_alimentador_nao_subiu", exc_info=True)
            return
    if subiu:
        logger.info("canal_do_mic_alimentador_pela_palavra", extra={"uniq": uniq})


def seguir_a_fonte_do_controle(
    *, lancar: Any = None, lista: list[str] | None = None
) -> list[str]:
    """O alimentador do cabo segue a fonte DO CONTROLE: devolve os controles cujo `parec` voltou.

    A placa do DualSense que troca de perfil depois do canal subir (o install que reinicia o
    WirePlumber, uma atualização, a troca nas configurações de som) troca o nome da fonte, e o
    `parec`, que não cai em outra fonte (:data:`PROPRIEDADES_DE_NAO_CAIR`), sai. O canal com
    ``eleger`` cujo alimentador morreu sem `parar()`, ou cuja fonte pedida o servidor já não
    lista, pergunta a fonte de novo e sobe o alimentador na eleita; sem fonte do controle, fica sem
    cabo até a próxima volta. Com a palavra desligado, só a fonte guardada se acerta.
    """
    with _TRANCA:
        vigiados = [
            (u, _DE_PE[u], f, _ELEITOR[u], _ALIMENTANDO.get(u))
            for u, f in _FONTE_PEDIDA.items()
            if f and u in _DE_PE and u in _ELEITOR
        ]
    if not vigiados:
        return []
    if lista is None:
        lista = _fontes_do_servidor()
    voltaram: list[str] = []
    for uniq, source, fonte, eleger, alimentador in vigiados:
        morreu = alimentador is not None and alimentador.morreu()
        sumiu = lista is not None and fonte not in lista
        if not (morreu or sumiu):
            continue
        if _trocar_a_fonte(uniq, source, fonte, eleger, alimentador, lista, lancar=lancar):
            voltaram.append(uniq)
    return voltaram


def _trocar_a_fonte(
    uniq: str,
    source: Any,
    fonte: str,
    eleger: Eleitor,
    alimentador: _Alimentador | None,
    lista: list[str] | None,
    *,
    lancar: Any,
) -> bool:
    """O alimentador morto sai, a fonte se elege e o `parec` sobe na nova; `True` = subiu."""
    with _trava_do_canal(uniq):
        with _TRANCA:
            if _DE_PE.get(uniq) is not source:
                return False
            if alimentador is not None and _ALIMENTANDO.get(uniq) is alimentador:
                _ALIMENTANDO.pop(uniq)
        if alimentador is not None:
            try:
                alimentador.parar()
            except Exception:
                logger.warning("canal_do_mic_alimentador_nao_parou", exc_info=True)
        nova = _fonte_eleita(uniq, fonte, eleger, lista=lista)
        if not nova:
            return False
        aberto = alimentador is not None or _a_palavra_do_usuario(uniq) is not False
        with _TRANCA:
            if _DE_PE.get(uniq) is not source:
                return False
            _FONTE_PEDIDA[uniq] = nova
            if not aberto or uniq in _ALIMENTANDO:
                return False
            subiu = _erguer_o_alimentador(uniq, source, nova, lancar=lancar)
    if subiu:
        logger.info("canal_do_mic_alimentador_seguiu_a_fonte", extra={"uniq": uniq, "fonte": nova})
    return subiu


def reerguer_o_que_sumiu(
    *, lancar: Any = None, rodar: Any = None, filtrar: Any = None
) -> list[str]:
    """Os canais de pé que o SERVIDOR já não tem voltam, pelo dono: módulo, mudo, alimentador e voz.

    O servidor de som reiniciado leva o módulo, o ``parec`` e o filtro, e a tabela segue dizendo
    «de pé». A pergunta é ao servidor; ele mudo é «não sei» e nada se refaz. A voz que sumiu
    sozinha, com o canal de pé, volta só a voz. O alimentador do cabo que perdeu a fonte
    volta pela fonte do controle (:func:`seguir_a_fonte_do_controle`). Devolve os controles
    reerguidos.
    """
    seguir_a_fonte_do_controle(lancar=lancar)
    with _TRANCA:
        de_pe_agora = dict(_DE_PE)
    reerguidos: list[str] = []
    for uniq, source in de_pe_agora.items():
        if source.no_ar() is False:
            if _reerguer(uniq, source, lancar=lancar, rodar=rodar):
                reerguidos.append(uniq)
            else:
                continue
        elif microfone_filtrado.voz_no_ar(uniq, source.fonte_no_ar) is not False:
            continue
        microfone_filtrado.fechar(uniq)
        _filtrar(uniq, source.nome, source.descricao, filtrar)
    return reerguidos


def acertar_o_padrao_da_voz(*, fontes: list[str] | None = None, passar: Any = None) -> list[str]:
    """A fonte padrão acompanha o filtro de cada canal de pé: devolve os controles que passaram.

    Quando a voz filtrada sobe (e já está na lista do servidor) com o padrão, ativo ou gravado, no
    cru DESTE controle, o padrão passa à voz; quando o filtro cai com o padrão na voz, volta ao cru.
    Só a subida e a queda contam: o cru que a pessoa escolhe depois, com o filtro de pé, fica. O
    padrão de outra fonte nunca se toca. ``fontes`` e ``passar`` entram só nas provas.
    """
    with _TRANCA:
        de_pe_agora = {u: s.nome for u, s in _DE_PE.items()}
        acertadas = dict(_VOZ_ACERTADA)
    if not de_pe_agora:
        return []
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone

    mover = passar or eleicao_de_microfone.passar_o_padrao_de_um_no_ao_outro
    lista = fontes
    lida = fontes is not None
    passaram: list[str] = []
    for uniq, cru in de_pe_agora.items():
        voz = microfone_filtrado.nome_da_voz(cru)
        com_voz = bool(microfone_filtrado.voz_de(uniq))
        if not voz or acertadas.get(uniq) is com_voz:
            continue
        if com_voz:
            if not lida:
                lista = eleicao_de_microfone.fontes_de_captura_agora()
                lida = True
            if voz not in (lista or []):
                continue
            origem, destino = cru, voz
        else:
            origem, destino = voz, cru
        try:
            if mover(uniq, origem, destino):
                passaram.append(uniq)
        except Exception:
            logger.warning("canal_do_mic_padrao_da_voz_nao_passou", exc_info=True,
                           extra={"origem": origem, "destino": destino})
        with _TRANCA:
            if uniq in _DE_PE:
                _VOZ_ACERTADA[uniq] = com_voz
    return passaram


def _reerguer(
    uniq: str, source: SourceVirtualPipeWire, *, lancar: Any, rodar: Any
) -> bool:
    logger.warning("canal_do_mic_sumiu_do_servidor", extra={"uniq": uniq, "source": source.nome})
    with _TRANCA:
        alimentador = _ALIMENTANDO.pop(uniq, None)
        _MUDO_ESCRITO.pop(uniq, None)
        _VOZ_ACERTADA.pop(uniq, None)
    microfone_filtrado.fechar(uniq)
    if alimentador is not None:
        try:
            alimentador.parar()
        except Exception:
            logger.warning("canal_do_mic_alimentador_nao_parou", exc_info=True)
    with _trava_do_canal(uniq):
        with _TRANCA:
            if _DE_PE.get(uniq) is not source:
                return False
            fonte = _FONTE_PEDIDA.get(uniq) or None
            eleger = _ELEITOR.get(uniq)
        if not source.renascer():
            logger.warning("canal_do_mic_nao_renasceu_no_servidor", extra={"uniq": uniq})
            return False
        lida = _fonte_eleita(uniq, fonte, eleger)
        escrito, novo = _ligar_o_canal(uniq, source, lida, lancar=lancar, rodar=rodar)
        with _TRANCA:
            if lida:
                _FONTE_PEDIDA[uniq] = lida
            _guardar_o_ligado(uniq, escrito, novo)
        _seguir_a_palavra_que_mudou(uniq, escrito, lancar=lancar, rodar=rodar)
    return True


def _filtrar(uniq: str, nome: str, descricao: str, lancar: Any) -> None:
    """A voz filtrada sobre o canal que acabou de subir. Nunca levanta.

    Sem voz (o filtro não subiu), o canal cru é o nó do controle e é ele que o dono do volume
    espera aparecer.
    """
    try:
        voz = microfone_filtrado.abrir(uniq, nome, descricao, lancar=lancar)
    except Exception:
        logger.warning("canal_do_mic_filtro_nao_subiu", exc_info=True)
        voz = ""
    if not voz:
        audio_control.avisar_no_de_pe(uniq, nome)


def renomear(
    uniq: str,
    descricao: str,
    *,
    fabrica: Any = None,
    lancar: Any = None,
    rodar: Any = None,
) -> SourceVirtualPipeWire | None:
    """O canal deste controle RENASCE com o rótulo de agora.

    Devolve o canal que está DE PÉ agora — `None` = não há canal de pé.

    **O GÊMEO DO ALTO-FALANTE, e ele mentia PIOR** — medido no ensaio em
    20/09/2026, com os quatro DualSense de pé e o daemon respondendo
    ``2, 4, 3, 1``::

        hefesto_mic_0000ab → «Microfone do Controle»    (sem número nenhum)
        hefesto_mic_0000f0 → «Microfone do Controle 2»  (o Player é 4)
        hefesto_mic_0000d8 → «Microfone do Controle 1»  (o Player é 3)
        hefesto_mic_000003 → «Microfone do Controle 3»  (o Player é 1)

    Três dos quatro errados, contra dois de quatro do lado da saída. A causa é
    a mesma e está escrita uma vez só, em
    :func:`~integrations.dualsense_bt_audio.rotulo_envelheceu`: o rótulo é a
    fotografia do assento de quando o nó nasceu, e **não há renomear no lugar**
    — o ``device.description`` de um ``module-pipe-source`` é fixado no
    ``load-module``. Renomear é republicar.

    **QUEM CHAMA É O DONO DO CANAL, e nunca um terceiro.** A tabela ``_DE_PE``
    é a única memória de quem abriu o quê; um canal republicado por quem não o
    abriu deixaria o dono anunciando de pé um objeto morto — é a mesma razão
    pela qual :meth:`PonteMicBluetooth._fechar_a_source` só fecha o que a ponte
    abriu. Por isso isto **devolve a source que ficou de pé**: quem guardava a
    velha troca a referência na mesma linha.

    **O ALIMENTADOR VOLTA PELA MESMA FONTE, ENQUANTO O SERVIDOR A LISTA.** A fonte é lida de
    :data:`_FONTE_PEDIDA`, e não de ``escolher_fonte`` sobre a lista inteira, que no ar responde o
    PRÓPRIO canal (a regra 0) e poria o ``parec`` a ler o nó que ele enche; nem de
    :data:`_ALIMENTANDO`: o canal do cabo cujo ``parec`` não subiu renasceria MUDO. A fonte que o
    servidor já não lista se elege de novo pelo ``eleger`` do dono (:func:`_fonte_eleita`).

    **O QUE O RETORNO QUER DIZER, e é UMA regra só:** é o canal que está DE PÉ
    agora para este ``uniq``. ``None`` quer dizer **não há canal de pé** — e
    nunca *"não fiz nada"*. Quem chama guarda a referência devolvida, sempre:
    o mesmo objeto quando o rótulo já estava certo, o objeto novo quando ele
    renasceu, o da VOLTA quando o renascimento não subiu, e ``None`` quando
    nem a volta subiu.

    A regra anterior — ``None`` = *"nada feito"* — foi medida pelo conferente
    em 20/09/2026 e é um defeito silencioso: a regra obriga o dono a ficar com a
    referência que tinha, e a referência que ele tinha estava PARADA (o
    ``fechar`` abaixo já aconteceu). A ponte seguiria escrevendo PCM num nó
    morto — *"o microfone mudo com tudo aparentemente de pé"*.

    **E HÁ VOLTA.** Renomear é fechar e abrir, e entre os dois há uma janela em
    que o canal não existe. Se o ``abrir`` com o rótulo de agora não subir, o
    canal é reerguido com o rótulo que estava NO AR — desfazer, e não repetir
    o ato que acabou de falhar. Um rótulo velho é melhor que microfone nenhum.
    """
    with _TRANCA:
        ja = _DE_PE.get(uniq)
        fonte = _FONTE_PEDIDA.get(uniq) or None
        eleger = _ELEITOR.get(uniq)
    if ja is None:
        return None
    no_ar = str(getattr(ja, "descricao", "") or "")  # (noqa-acento)
    if not rotulo_envelheceu(no_ar, descricao):
        return ja
    logger.info(
        "canal_do_mic_rotulo_envelheceu",
        extra={"uniq": uniq, "de_agora": descricao},
    )
    fechar(uniq)
    novo = abrir(
        uniq, descricao, fonte=fonte, fabrica=fabrica, lancar=lancar, rodar=rodar,
        eleger=eleger,
    )
    if novo is not None:
        return novo
    logger.warning(
        "canal_do_mic_nao_renasceu", extra={"uniq": uniq, "no_ar": no_ar}
    )
    de_volta = abrir(
        uniq, no_ar, fonte=fonte, fabrica=fabrica, lancar=lancar, rodar=rodar,
        eleger=eleger,
    )
    if de_volta is None:
        logger.warning("canal_do_mic_sumiu_ao_renomear", extra={"uniq": uniq})
    return de_volta


def canal_de_pe(uniq: str) -> SourceVirtualPipeWire | None:
    """O canal DESTE controle que está de pé — `None` quando não há."""
    with _TRANCA:
        return _DE_PE.get(uniq)


def fechar(uniq: str) -> bool:
    """Derruba o canal deste controle. False = não havia nada de pé."""
    with _trava_do_canal(uniq), _TRANCA:
        source = _DE_PE.pop(uniq, None)
        alimentador = _ALIMENTANDO.pop(uniq, None)
        _FONTE_PEDIDA.pop(uniq, None)
        _ELEITOR.pop(uniq, None)
        _MUDO_ESCRITO.pop(uniq, None)
        _VOZ_ACERTADA.pop(uniq, None)
    microfone_filtrado.fechar(uniq)
    if alimentador is not None:
        try:
            alimentador.parar()
        except Exception:
            logger.warning("canal_do_mic_alimentador_nao_parou", exc_info=True)
    if source is None:
        return False
    try:
        source.parar()
    except Exception:
        logger.warning("canal_do_mic_nao_parou", exc_info=True)
    return True


def de_pe() -> dict[str, str]:
    """`{uniq: nome do nó}` do que está publicado agora. Cópia, não a tabela."""
    with _TRANCA:
        return {uniq: source.nome for uniq, source in _DE_PE.items()}


def prioridade() -> int:
    """A `priority.session` do canal — a MESMA faixa do cabo, lida do dono."""
    return PRIORIDADE_SESSAO_DA_PONTE
