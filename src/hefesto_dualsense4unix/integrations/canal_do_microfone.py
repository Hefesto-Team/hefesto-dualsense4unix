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
    SEM_MEMORIA,
    SourceVirtualPipeWire,
    campo_do_controle,
    marca_do_aparelho,
    rotulo_envelheceu,
)
from hefesto_dualsense4unix.integrations.filho_de_som import (
    PROPRIEDADES_DE_NAO_CAIR,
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

Eleitor = Callable[[str], str | None]

def pedaco_do_bombeador(*, taxa_hz: int, canais: int) -> int:
    taxa = max(1, int(taxa_hz))
    canais_n = max(1, int(canais))
    amostras = max(1, round(taxa * MIC_AMOSTRAS_POR_QUADRO / MIC_TAXA_HZ))
    return amostras * canais_n * MIC_BYTES_POR_AMOSTRA

_LATENCIA_DO_ALIMENTADOR_MS = 40

_ESPERA_PELO_FIM_S = 2.0

_JUNTA_DO_BOMBEADOR_S = 0.5

_TIMEOUT_PACTL_S = 5.0


def sufixo_do_controle(uniq: str) -> str:
    limpo = uniq.lower()
    for separador in _SEPARADORES:
        limpo = limpo.replace(separador, "")
    if len(limpo) < _HEX_DE_UM_ENDERECO or so_hex(limpo) != limpo:
        return ""
    return marca_do_aparelho(limpo)


def nome_do_canal(uniq: str) -> str:
    sufixo = sufixo_do_controle(uniq)
    return f"{PREFIXO_CANAL}{sufixo}" if sufixo else ""


def propriedades_do_canal(uniq: str) -> dict[str, str]:
    props = {f"{PREFIXO_PROPRIEDADE_HEFESTO}papel": PAPEL_DO_ALIMENTADOR}
    props.update((c, v) for c, _, v in (item.partition("=") for item in campo_do_controle(uniq)))
    return props


def argv_do_alimentador(uniq: str, fonte: str, *, taxa_hz: int, canais: int) -> list[str]:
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
    argv += [f"--property={par}" for par in (*PROPRIEDADES_DE_NAO_CAIR, *SEM_MEMORIA)]
    return argv


class _Alimentador:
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
    return lancar_leitor(argv)


def _rodar_pactl(argv: list[str]) -> bool:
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
    try:
        return bool((rodar or _rodar_pactl)(["pactl", "set-source-mute", nome, valor]))
    except Exception:
        logger.warning("canal_do_mic_nao_escreveu_o_mudo", exc_info=True)
        return False


def desmutar(nome: str, *, rodar: Any = None) -> bool:
    return _escrever_o_mudo(nome, "0", rodar)


def calar(nome: str, *, rodar: Any = None) -> bool:
    return _escrever_o_mudo(nome, "1", rodar)


def escrever_o_mudo_no_no(nome: str, mudo: bool, *, rodar: Any = None) -> bool:
    return (calar if mudo else desmutar)(nome, rodar=rodar)


_DE_PE: dict[str, SourceVirtualPipeWire] = {}

_ALIMENTANDO: dict[str, _Alimentador] = {}

_FONTE_PEDIDA: dict[str, str] = {}

_ELEITOR: dict[str, Eleitor] = {}

_SUMIDA_SEM_OUTRA: dict[str, str] = {}

_MUDO_ESCRITO: dict[str, bool] = {}
_VOZ_ACERTADA: dict[str, bool] = {}
_TRAVAS_DO_CANAL: dict[str, threading.Lock] = {}
_TRANCA = threading.Lock()


def _passar_a_escolha_do_usuario(uniq: str, nome: str) -> None:
    from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
        passar_a_escolha_gravada_ao_nome_novo,
    )

    try:
        passar_a_escolha_gravada_ao_nome_novo(uniq, nome, prefixo=PREFIXO_CANAL)
    except Exception:
        logger.warning("canal_do_mic_escolha_nao_passou_ao_nome_novo", exc_info=True)


def _a_palavra_do_usuario(uniq: str) -> bool | None:
    from hefesto_dualsense4unix.integrations.eleicao_de_microfone import palavra_no_ar

    return palavra_no_ar(uniq)


def escrever_o_mudo(uniq: str, mudo: bool, *, rodar: Any = None, lancar: Any = None) -> bool:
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
    with _TRANCA:
        return _TRAVAS_DO_CANAL.setdefault(uniq, threading.Lock())


def _guardar_o_ligado(
    uniq: str, escrito: bool | None, alimentador: _Alimentador | None
) -> None:
    if escrito is not None:
        _MUDO_ESCRITO[uniq] = escrito
    if alimentador is not None:
        _ALIMENTANDO[uniq] = alimentador


def _seguir_a_palavra_que_mudou(
    uniq: str, escrito: bool | None, *, lancar: Any, rodar: Any
) -> None:
    if escrito is None:
        return
    agora = _a_palavra_do_usuario(uniq) is False
    if agora is not escrito:
        escrever_o_mudo(uniq, agora, lancar=lancar, rodar=rodar)


def _ligar_o_canal(
    uniq: str, source: Any, fonte: str | None, *, lancar: Any, rodar: Any
) -> tuple[bool | None, _Alimentador | None]:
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
    alimentador = _Alimentador(uniq, fonte, source, lancar=lancar)
    return alimentador if alimentador.iniciar() else None


def _erguer_o_alimentador(uniq: str, source: Any, fonte: str, *, lancar: Any) -> bool:
    alimentador = _novo_alimentador(uniq, source, fonte, lancar=lancar)
    if alimentador is None:
        return False
    _ALIMENTANDO[uniq] = alimentador
    return True


def _fontes_do_servidor() -> list[str] | None:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl
    from hefesto_dualsense4unix.integrations.fontes_de_captura import fontes_dualsense

    saida = rodar_pactl(["pactl", "list", "sources", "short"])
    return None if saida is None else fontes_dualsense(saida)


def _fonte_eleita(
    uniq: str, fonte: str | None, eleger: Eleitor | None, *, lista: list[str] | None = None
) -> str | None:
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
    if nova or _SUMIDA_SEM_OUTRA.get(uniq) != fonte:
        logger.warning(
            "canal_do_mic_fonte_sumiu_do_servidor",
            extra={"uniq": uniq, "pedida": fonte, "eleita": nova or ""},
        )
    if nova:
        _SUMIDA_SEM_OUTRA.pop(uniq, None)
    else:
        _SUMIDA_SEM_OUTRA[uniq] = fonte
    return nova or None


def _alimentador_segue_a_palavra(uniq: str, calado: bool, *, lancar: Any = None) -> None:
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
    with _TRANCA:
        ja = _DE_PE.get(uniq)
        fonte = _FONTE_PEDIDA.get(uniq) or None
        eleger = _ELEITOR.get(uniq)
    if ja is None:
        return None
    no_ar = str(getattr(ja, "descricao", "") or "")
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
    with _TRANCA:
        return _DE_PE.get(uniq)


def fechar(uniq: str) -> bool:
    with _trava_do_canal(uniq), _TRANCA:
        source = _DE_PE.pop(uniq, None)
        alimentador = _ALIMENTANDO.pop(uniq, None)
        _FONTE_PEDIDA.pop(uniq, None)
        _ELEITOR.pop(uniq, None)
        _SUMIDA_SEM_OUTRA.pop(uniq, None)
        _MUDO_ESCRITO.pop(uniq, None)
        _VOZ_ACERTADA.pop(uniq, None)
    microfone_filtrado.fechar(uniq, de_vez=True)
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
    with _TRANCA:
        return {uniq: source.nome for uniq, source in _DE_PE.items()}


def prioridade() -> int:
    return PRIORIDADE_SESSAO_DA_PONTE
