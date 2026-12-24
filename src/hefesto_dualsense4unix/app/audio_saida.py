from __future__ import annotations

import os
import shutil
import subprocess
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from hefesto_dualsense4unix.core.ds_output_report import (
    SAIDA_ESTEREO_NO_FONE,
    SAIDA_L_FONE_R_ALTO_FALANTE,
    SAIDA_SO_NO_ALTO_FALANTE,
)
from hefesto_dualsense4unix.integrations.alto_falante_bt import (
    historico_das_saidas,
    sufixo_do_sink_do_som,
)
from hefesto_dualsense4unix.integrations.alto_falante_bt import (
    sink_do_controle as _sink_do_controle,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

CHAVE_PREF_SOM: Final[str] = "som_de_confirmacao"

CHAVE_PREF_ROTA_ANTERIOR: Final[str] = "rota_de_som_anterior"

_TIMEOUT_LEITURA_S: Final[float] = 2.0

_TIMEOUT_TOCADOR_S: Final[float] = 5.0


_RAIZES_DE_SOM: Final[tuple[str, ...]] = (
    "/usr/share/sounds",
    "/usr/local/share/sounds",
    "/app/share/sounds",
)

_CANDIDATOS_DE_SOM: Final[tuple[str, ...]] = (
    "freedesktop/stereo/audio-volume-change.oga",
    "freedesktop/stereo/bell.oga",
    "freedesktop/stereo/dialog-information.oga",
    "alsa/Front_Center.wav",
)

_TAMANHO_MINIMO_DE_SOM: Final[int] = 256

_TOCADORES: Final[tuple[tuple[str, str], ...]] = (
    ("paplay", "--device={sink}"),
    ("pw-play", "--target={sink}"),
)


MOTIVO_TOCOU: Final[str] = "tocou"
MOTIVO_DESLIGADO: Final[str] = "desligado"
MOTIVO_OCUPADO: Final[str] = "ocupado"
MOTIVO_SEM_SINK: Final[str] = "sem_sink"
MOTIVO_SAIDA_MUDA: Final[str] = "saida_muda"
MOTIVO_SEM_ARQUIVO: Final[str] = "sem_arquivo"
MOTIVO_SEM_TOCADOR: Final[str] = "sem_tocador"
MOTIVO_FALHOU: Final[str] = "falhou"

RECADOS: Final[dict[str, str]] = {
    MOTIVO_TOCOU: "",
    MOTIVO_DESLIGADO: "",
    MOTIVO_OCUPADO: "",
    MOTIVO_SEM_SINK: (
        "Sem confirmação: o sistema não publica saída de áudio deste controle"
    ),
    MOTIVO_SAIDA_MUDA: (
        "Sem confirmação: a saída do controle está muda no sistema"
    ),
    MOTIVO_SEM_ARQUIVO: "Sem confirmação: nenhum som de sistema instalado",
    MOTIVO_SEM_TOCADOR: "Sem confirmação: falta paplay ou pw-play na máquina",
    MOTIVO_FALHOU: "Sem confirmação: o tocador de som falhou",
}


@dataclass(frozen=True)
class ResultadoDoSom:
    tocou: bool
    motivo: str
    recado: str = ""
    sink: str = ""

    @classmethod
    def de(cls, motivo: str, sink: str = "") -> ResultadoDoSom:
        return cls(
            tocou=(motivo == MOTIVO_TOCOU),
            motivo=motivo,
            recado=RECADOS.get(motivo, ""),
            sink=sink,
        )


def nomes_de_sinks(saida_pactl: str) -> list[str]:
    fora: list[str] = []
    for linha in saida_pactl.splitlines():
        partes = linha.split("\t")
        if len(partes) < 2:
            continue
        nome = partes[1].strip()
        if nome:
            fora.append(nome)
    return fora


def sink_padrao_da_saida(saida_pactl: str) -> str:
    for linha in saida_pactl.splitlines():
        nome = linha.strip()
        if nome and not nome.startswith("Failure"):
            return nome
    return ""


CANAL_ACORDADO: Final[str] = "acordado"
CANAL_DORMINDO: Final[str] = "dormindo"
CANAL_SEM_LEITURA: Final[str] = ""

_ESTADOS_DO_PACTL: Final[dict[str, str]] = {
    "RUNNING": CANAL_ACORDADO,
    "IDLE": CANAL_ACORDADO,
    "SUSPENDED": CANAL_DORMINDO,
}


def estados_crus_dos_sinks(saida_pactl: str) -> dict[str, str]:
    fora: dict[str, str] = {}
    for linha in saida_pactl.splitlines():
        partes = linha.split("\t")
        if len(partes) < 5:
            continue
        nome = partes[1].strip()
        if nome:
            fora[nome] = partes[-1].strip().upper()
    return fora


def estados_dos_sinks(saida_pactl: str) -> dict[str, str]:
    fora: dict[str, str] = {}
    for nome, cru in estados_crus_dos_sinks(saida_pactl).items():
        estado = _ESTADOS_DO_PACTL.get(cru, CANAL_SEM_LEITURA)
        if estado:
            fora[nome] = estado
    return fora


def estado_do_canal(saida_pactl: str, sink: str) -> str:
    if not sink:
        return CANAL_SEM_LEITURA
    return estados_dos_sinks(saida_pactl).get(sink, CANAL_SEM_LEITURA)


def acordar_sink(sink: str, *, runner: Callable[[list[str]], str] | None = None) -> bool:
    if not sink:
        return False
    rodar = runner if runner is not None else rodar_leitura
    rodar(["pactl", "set-sink-suspend", sink, "0"])
    return estado_do_canal(
        rodar(["pactl", "list", "sinks", "short"]), sink
    ) == CANAL_ACORDADO


def arquivo_de_confirmacao(
    *,
    raizes: tuple[str, ...] = _RAIZES_DE_SOM,
    candidatos: tuple[str, ...] = _CANDIDATOS_DE_SOM,
    tamanho: Callable[[str], int] | None = None,
) -> str:
    medir = tamanho if tamanho is not None else _tamanho_do_arquivo
    for relativo in candidatos:
        for raiz in raizes:
            caminho = os.path.join(raiz, relativo)
            if medir(caminho) >= _TAMANHO_MINIMO_DE_SOM:
                return caminho
    return ""


def _tamanho_do_arquivo(caminho: str) -> int:
    try:
        return os.path.getsize(caminho)
    except OSError:
        return 0


def argv_do_tocador(
    sink: str, arquivo: str, *, achar: Callable[[str], str | None] | None = None
) -> list[str]:
    if not sink or not arquivo:
        return []
    which = achar if achar is not None else shutil.which
    for binario, modelo in _TOCADORES:
        if which(binario):
            return [binario, modelo.format(sink=sink), arquivo]
    return []


def garantir_saida_audivel(
    sink: str, *, runner: Callable[[list[str]], str] | None = None
) -> bool:
    if not sink:
        return False
    from hefesto_dualsense4unix.app.mic_monitor import muted_de_saida

    rodar = runner if runner is not None else rodar_leitura
    antes = muted_de_saida(rodar(["pactl", "get-sink-mute", sink]))
    rodar(["pactl", "set-sink-mute", sink, "0"])
    return antes is True


_tocando = threading.Lock()


def tocar_confirmacao(
    sink: str,
    *,
    saida_muda: bool | None = None,
    ligado: bool | None = None,
    runner: Callable[[list[str]], str] | None = None,
    tocador: Callable[[list[str]], int] | None = None,
    achar: Callable[[str], str | None] | None = None,
) -> ResultadoDoSom:
    if ligado is None:
        ligado = som_ligado()
    if not ligado:
        return ResultadoDoSom.de(MOTIVO_DESLIGADO)
    if not _tocando.acquire(blocking=False):
        return ResultadoDoSom.de(MOTIVO_OCUPADO)
    try:
        if not sink:
            return ResultadoDoSom.de(MOTIVO_SEM_SINK)
        if saida_muda is True:
            return ResultadoDoSom.de(MOTIVO_SAIDA_MUDA, sink)
        ler = runner if runner is not None else rodar_leitura
        lista_viva = ler(["pactl", "list", "sinks", "short"])
        if sink not in nomes_de_sinks(lista_viva):
            return ResultadoDoSom.de(MOTIVO_SEM_SINK, sink)
        arquivo = arquivo_de_confirmacao()
        if not arquivo:
            return ResultadoDoSom.de(MOTIVO_SEM_ARQUIVO, sink)
        argv = argv_do_tocador(sink, arquivo, achar=achar)
        if not argv:
            return ResultadoDoSom.de(MOTIVO_SEM_TOCADOR, sink)
        if estados_dos_sinks(lista_viva).get(sink) == CANAL_DORMINDO:
            acordar_sink(sink, runner=ler)
        rodar = tocador if tocador is not None else _rodar_tocador
        if rodar(argv) != 0:
            return ResultadoDoSom.de(MOTIVO_FALHOU, sink)
        return ResultadoDoSom.de(MOTIVO_TOCOU, sink)
    finally:
        _tocando.release()


def som_ligado(carregar: Callable[[], dict[str, Any]] | None = None) -> bool:
    ler = carregar if carregar is not None else _carregar_prefs
    try:
        valor = ler().get(CHAVE_PREF_SOM, True)
    except Exception as exc:
        logger.debug("audio_saida_pref_som_ilegivel", err=str(exc))
        return True
    return bool(valor) if isinstance(valor, bool) else True


@dataclass(frozen=True)
class EstadoDaRota:
    sink_padrao: str = ""
    sink_do_controle: str = ""
    anterior: str = ""
    no_controle: bool = False
    canais: Mapping[str, str] = field(default_factory=dict)


POR_MEMORIA: Final[str] = "memoria"
POR_HISTORICO: Final[str] = "historico"


class RotaDeSaida:
    def __init__(
        self,
        *,
        runner: Callable[[list[str]], str] | None = None,
        ler_memoria: Callable[[], str] | None = None,
        gravar_memoria: Callable[[str], None] | None = None,
        ler_historico: Callable[[], list[str]] | None = None,
        ler_reserva: Callable[[], str] | None = None,
        gravar_reserva: Callable[[str], None] | None = None,
    ) -> None:
        self._runner = runner if runner is not None else rodar_leitura
        self._ler_historico = ler_historico or historico_das_saidas
        self._ler_reserva = ler_reserva or _ler_reserva
        self._gravar_reserva = gravar_reserva or _gravar_reserva
        self._ler_memoria = ler_memoria if ler_memoria is not None else _ler_anterior
        self._gravar_memoria = (
            gravar_memoria if gravar_memoria is not None else _gravar_anterior
        )

    def estado(self, sink_do_controle: str) -> EstadoDaRota:
        padrao = sink_padrao_da_saida(self._runner(["pactl", "get-default-sink"]))
        no_controle = bool(sink_do_controle) and padrao == sink_do_controle
        lista_viva = self._runner(["pactl", "list", "sinks", "short"])
        anterior = ""
        if no_controle:
            anterior = next(iter(self._usadas_antes(sink_do_controle, lista_viva)[0]), "")
        return EstadoDaRota(
            sink_padrao=padrao,
            sink_do_controle=sink_do_controle,
            anterior=anterior,
            no_controle=no_controle,
            canais=estados_dos_sinks(lista_viva),
        )

    def mandar_para_o_controle(self, sink_do_controle: str) -> bool:
        if not sink_do_controle:
            return False
        lista_viva = self._runner(["pactl", "list", "sinks", "short"])
        vivos = nomes_de_sinks(lista_viva)
        if sink_do_controle not in vivos:
            return False
        atual = sink_padrao_da_saida(self._runner(["pactl", "get-default-sink"]))
        guardar = bool(atual) and atual != sink_do_controle
        if guardar and e_saida_de_controle(atual, lista_viva) and self._ler_memoria():
            guardar = False
        if guardar:
            self._gravar_memoria(atual)
            self._gravar_reserva("")
        return self._levar_ao_no(sink_do_controle)

    def voltar_ao_anterior(self) -> bool:
        lista_viva = self._runner(["pactl", "list", "sinks", "short"])
        usadas, _medidas = self._usadas_antes(self._padrao(), lista_viva)
        if not any(map(self._trocar, usadas)):
            return False
        self._gravar_memoria("")
        self._gravar_reserva("")
        return True

    def devolver_a_saida_de_um_no(self, sink_do_no: str) -> str:
        if not sink_do_no or self._padrao() != sink_do_no:
            return ""
        lista_viva = self._runner(["pactl", "list", "sinks", "short"])
        usadas, medidas = self._usadas_antes(sink_do_no, lista_viva)
        for nome, por in [*usadas.items(), *medidas]:
            if self._trocar(nome):
                self._gravar_reserva("" if nome in usadas else nome)
                logger.info("som_saida_de_volta", destino=nome, por=por)
                return nome
        return ""

    def _usadas_antes(
        self, sink_do_no: str, lista_viva: str
    ) -> tuple[dict[str, str], list[tuple[str, str]]]:
        from hefesto_dualsense4unix.integrations.porta_do_som import argv_da_lista

        vivos = nomes_de_sinks(lista_viva)
        medidas = saidas_de_volta(
            lista_viva, self._runner(argv_da_lista("sinks")), sink_do_no
        )
        do_computador = {nome for nome, _por in medidas}
        fora = (sink_do_no, self._ler_reserva())
        historico = [
            nome
            for nome in self._ler_historico()
            if nome not in fora
            and (
                nome in do_computador
                or (nome in vivos and e_saida_de_controle(nome, lista_viva))
            )
        ]
        guardado = self._ler_memoria()
        lembrada = [guardado] if guardado in vivos and guardado != sink_do_no else []
        recente = lembrada if historico[:1] in ([], lembrada) else []
        usadas = dict.fromkeys(recente, POR_MEMORIA)
        for nome in historico:
            if nome in do_computador:
                usadas.setdefault(nome, POR_HISTORICO)
        for nome in lembrada:
            usadas.setdefault(nome, POR_MEMORIA)
        return usadas, medidas

    def repor_no_controle(self, sink_do_no: str, devolvida: str) -> bool:
        if not sink_do_no or not devolvida or self._padrao() != devolvida:
            return False
        if sink_do_no not in nomes_de_sinks(self._runner(["pactl", "list", "sinks", "short"])):
            return False
        return self._levar_ao_no(sink_do_no)

    def _levar_ao_no(self, sink: str) -> bool:
        garantir_saida_audivel(sink, runner=self._runner)
        return self._trocar(sink)

    def _padrao(self) -> str:
        return sink_padrao_da_saida(self._runner(["pactl", "get-default-sink"]))

    def _trocar(self, sink: str) -> bool:
        self._runner(["pactl", "set-default-sink", sink])
        return sink_padrao_da_saida(self._runner(["pactl", "get-default-sink"])) == sink


PORTA_DISPONIVEL: Final[str] = "available"
PORTA_INDISPONIVEL: Final[str] = "not available"


def _disponibilidade_da_porta(objeto: Mapping[str, Any]) -> str:
    ativa = objeto.get("active_port")
    for porta in objeto.get("ports") or ():
        if isinstance(porta, Mapping) and porta.get("name") == ativa:
            valor = porta.get("availability")
            return valor if isinstance(valor, str) else ""
    return ""


def _prioridade(objeto: Mapping[str, Any]) -> int:
    props = objeto.get("properties")
    bruto = props.get("priority.session") if isinstance(props, Mapping) else None
    try:
        return int(str(bruto))
    except ValueError:
        return 0


def saidas_de_volta(
    saida_curta: str, json_dos_sinks: str | None, fora: str
) -> list[tuple[str, str]]:
    candidatas = [
        nome
        for nome in nomes_de_sinks(saida_curta)
        if nome != fora
        and not nome.lower().startswith("hefesto")
        and not e_saida_de_controle(nome, saida_curta)
    ]
    from hefesto_dualsense4unix.integrations.porta_do_som import lista_do_json

    objetos = lista_do_json(json_dos_sinks)
    if objetos is None:
        return [(nome, "ordem_da_lista") for nome in candidatas]
    por_nome = {str(o.get("name") or ""): o for o in objetos}
    medidas: list[tuple[int, int, int, str]] = []
    for ordem, nome in enumerate(candidatas):
        objeto = por_nome.get(nome, {})
        porta = _disponibilidade_da_porta(objeto)
        if porta == PORTA_INDISPONIVEL:
            continue
        medidas.append(
            (0 if porta == PORTA_DISPONIVEL else 1, -_prioridade(objeto), ordem, nome)
        )
    return [
        (nome, "porta_disponivel" if ligada == 0 else "prioridade")
        for ligada, _p, _o, nome in sorted(medidas)
    ]


@dataclass(frozen=True)
class DesfechoDaRota:
    ok: bool
    motivo: str = ""
    sink: str = ""


MOTIVO_ROTA_SEM_SINK: Final[str] = (
    "não achei a saída de som deste controle agora, então não há para onde "
    "mandar o som do computador. Se ele acabou de chegar, espere alguns "
    "segundos e clique de novo; se o Hefesto estiver parado, ligue-o na aba "
    "Sistema."
)

MOTIVO_ROTA_NAO_PEGOU: Final[str] = (
    "pedi ao PipeWire para mandar o som do PC a este controle e a saída padrão "
    "não mudou — o sink pode ter saído da lista entre o pedido e a conferência."
)

MOTIVO_ROTA_SEM_VOLTA: Final[str] = (
    "não há saída anterior guardada para devolver o som — ou ele não foi o "
    "Hefesto que o trouxe para cá, ou aquela saída não está mais na máquina."
)

MOTIVO_A_SAIDA_NAO_E_DESTE: Final[str] = (
    "a saída do PC não está neste controle, então não há o que devolver daqui."
)


def sink_do_controle(
    uniq: str,
    uniqs_na_mesa: list[str] | tuple[str, ...] = (),
    *,
    runner: Callable[[list[str]], str] | None = None,
) -> str:
    ler = runner if runner is not None else rodar_leitura
    return _sink_do_controle(uniq, tuple(uniqs_na_mesa), runner=ler)


def mandar_o_som_do_pc(
    uniq: str,
    uniqs_na_mesa: list[str] | tuple[str, ...] = (),
    *,
    rota: RotaDeSaida | None = None,
    runner: Callable[[list[str]], str] | None = None,
) -> DesfechoDaRota:
    alvo = sink_do_controle(uniq, uniqs_na_mesa, runner=runner)
    if not alvo:
        return DesfechoDaRota(False, MOTIVO_ROTA_SEM_SINK)
    motor = rota if rota is not None else RotaDeSaida(runner=runner)
    if not motor.mandar_para_o_controle(alvo):
        return DesfechoDaRota(False, MOTIVO_ROTA_NAO_PEGOU, alvo)
    return DesfechoDaRota(True, "", alvo)


def devolver_o_som_do_pc(
    *,
    de: str = "",
    uniqs_na_mesa: list[str] | tuple[str, ...] = (),
    rota: RotaDeSaida | None = None,
    runner: Callable[[list[str]], str] | None = None,
) -> DesfechoDaRota:
    deste = ""
    if de:
        ler = runner if runner is not None else rodar_leitura
        deste = sink_do_controle(de, uniqs_na_mesa, runner=ler)
        padrao = sink_padrao_da_saida(ler(["pactl", "get-default-sink"]))
        if not deste or padrao != deste:
            return DesfechoDaRota(False, MOTIVO_A_SAIDA_NAO_E_DESTE)
    motor = rota if rota is not None else RotaDeSaida(runner=runner)
    if motor.voltar_ao_anterior():
        return DesfechoDaRota(True)
    devolvida = motor.devolver_a_saida_de_um_no(deste) if deste else ""
    if devolvida:
        return DesfechoDaRota(True, "", devolvida)
    return DesfechoDaRota(False, MOTIVO_ROTA_SEM_VOLTA)


BYTE_SONS_DO_JOGO: Final[int] = SAIDA_L_FONE_R_ALTO_FALANTE

BYTE_TODO_O_SOM_DO_PC: Final[int] = SAIDA_SO_NO_ALTO_FALANTE

BYTE_NADA_NO_CONTROLE: Final[int] = SAIDA_ESTEREO_NO_FONE

MOTIVO_ROTA_SO_NO_BYTE: Final[str] = (
    "o alto-falante deste controle está roteado para receber todo o som, mas "
    "a saída padrão do sistema não é ele — o som continua saindo onde estava."
)


def botao_da_rota_aceso(
    byte: Any, sink_do_controle: str, sink_padrao: str
) -> str:
    if isinstance(byte, bool) or not isinstance(byte, int):
        return ""
    if byte == BYTE_SONS_DO_JOGO:
        return "jogo"
    if byte == BYTE_NADA_NO_CONTROLE:
        return "nada"
    if byte != BYTE_TODO_O_SOM_DO_PC:
        return ""
    if sink_do_controle and sink_padrao == sink_do_controle:
        return "pc"
    return ""


def recado_da_rota(byte: Any, sink_do_controle: str, sink_padrao: str) -> str:
    if isinstance(byte, bool) or not isinstance(byte, int):
        return ""
    if byte != BYTE_TODO_O_SOM_DO_PC:
        return ""
    if sink_do_controle and sink_padrao == sink_do_controle:
        return ""
    return MOTIVO_ROTA_SO_NO_BYTE


@dataclass(frozen=True)
class RotaDasDuasCamadas:
    byte: int | None = None
    sink_do_controle: str = ""
    sink_padrao: str = ""

    @property
    def botao_aceso(self) -> str:
        return botao_da_rota_aceso(self.byte, self.sink_do_controle, self.sink_padrao)

    @property
    def no_controle(self) -> bool:
        return bool(self.sink_do_controle) and self.sink_padrao == self.sink_do_controle

    @property
    def concordam(self) -> bool:
        return not recado_da_rota(self.byte, self.sink_do_controle, self.sink_padrao)

    @property
    def recado(self) -> str:
        return recado_da_rota(self.byte, self.sink_do_controle, self.sink_padrao)


def ler_as_duas_camadas(
    uniq: str,
    byte: Any,
    uniqs_na_mesa: list[str] | tuple[str, ...] = (),
    *,
    runner: Callable[[list[str]], str] | None = None,
) -> RotaDasDuasCamadas:
    ler = runner if runner is not None else rodar_leitura
    padrao = sink_padrao_da_saida(ler(["pactl", "get-default-sink"]))
    do_controle = sink_do_controle(uniq, uniqs_na_mesa, runner=ler)
    lido = byte if isinstance(byte, int) and not isinstance(byte, bool) else None
    return RotaDasDuasCamadas(
        byte=lido, sink_do_controle=do_controle, sink_padrao=padrao
    )


def _ambiente_c() -> dict[str, str]:
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    return env


def rodar_leitura(argv: list[str]) -> str:
    from hefesto_dualsense4unix.integrations import retrato_do_som
    from hefesto_dualsense4unix.integrations.porta_do_som import rodar_o_comando_do_som

    resposta = retrato_do_som.responder(argv)
    if resposta is not None:
        return resposta if isinstance(resposta, str) else ""
    try:
        proc = rodar_o_comando_do_som(argv, prazo=_TIMEOUT_LEITURA_S)
    except Exception as exc:
        logger.debug("audio_saida_comando_falhou", argv=argv[0], err=str(exc))
        return ""
    return (proc.stdout or "") if proc is not None else ""


def _rodar_tocador(argv: list[str]) -> int:
    try:
        proc = subprocess.run(
            argv,
            timeout=_TIMEOUT_TOCADOR_S,
            check=False,
            capture_output=True,
            env=_ambiente_c(),
        )
    except Exception as exc:
        logger.debug("audio_saida_tocador_falhou", argv=argv[0], err=str(exc))
        return -1
    return int(proc.returncode)


def _carregar_prefs() -> dict[str, Any]:
    from hefesto_dualsense4unix.app.gui_prefs import load_gui_prefs

    return load_gui_prefs()


def _ler_anterior() -> str:
    valor = _carregar_prefs().get(CHAVE_PREF_ROTA_ANTERIOR, "")
    return valor if isinstance(valor, str) else ""


def _gravar_anterior(sink: str) -> None:
    from hefesto_dualsense4unix.app.gui_prefs import set_pref

    set_pref(CHAVE_PREF_ROTA_ANTERIOR, sink)


NOME_DA_RESERVA: Final[str] = "saida-de-reserva"


def _ler_reserva() -> str:
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    try:
        return (state_dir() / NOME_DA_RESERVA).read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return ""


def _gravar_reserva(sink: str) -> None:
    from hefesto_dualsense4unix.utils.escrita_inteira import escrever_inteiro
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    if sink == _ler_reserva():
        return
    try:
        escrever_inteiro(state_dir(ensure=True) / NOME_DA_RESERVA, sink)
    except OSError as exc:
        logger.warning("som_reserva_nao_gravou", err=str(exc))


NOME_REGRA_NUNCA_DORME: Final[str] = "54-hefesto-dualsense-alto-falante-nunca-dorme.conf"


def caminho_regra_nunca_dorme(home: str | None = None) -> str:
    from pathlib import Path

    from hefesto_dualsense4unix.utils.xdg_paths import wireplumber_dropin

    raiz = Path(home) / ".config" if home is not None else None
    return str(wireplumber_dropin(NOME_REGRA_NUNCA_DORME, raiz))


def regra_nunca_dorme_instalada(home: str | None = None) -> bool:
    return os.path.isfile(caminho_regra_nunca_dorme(home))


def e_saida_de_controle(sink: str, saida_pactl: str) -> bool:
    from hefesto_dualsense4unix.app.mic_monitor import sinks_dualsense

    if not sink:
        return False
    return bool(sufixo_do_sink_do_som(sink)) or sink in sinks_dualsense(saida_pactl)


__all__ = [
    "BYTE_SONS_DO_JOGO",
    "BYTE_TODO_O_SOM_DO_PC",
    "CANAL_ACORDADO",
    "CANAL_DORMINDO",
    "CANAL_SEM_LEITURA",
    "CHAVE_PREF_ROTA_ANTERIOR",
    "CHAVE_PREF_SOM",
    "MOTIVO_A_SAIDA_NAO_E_DESTE",
    "MOTIVO_DESLIGADO",
    "MOTIVO_FALHOU",
    "MOTIVO_OCUPADO",
    "MOTIVO_ROTA_NAO_PEGOU",
    "MOTIVO_ROTA_SEM_SINK",
    "MOTIVO_ROTA_SEM_VOLTA",
    "MOTIVO_ROTA_SO_NO_BYTE",
    "MOTIVO_SAIDA_MUDA",
    "MOTIVO_SEM_ARQUIVO",
    "MOTIVO_SEM_SINK",
    "MOTIVO_SEM_TOCADOR",
    "MOTIVO_TOCOU",
    "NOME_REGRA_NUNCA_DORME",
    "PORTA_DISPONIVEL",
    "PORTA_INDISPONIVEL",
    "RECADOS",
    "DesfechoDaRota",
    "EstadoDaRota",
    "ResultadoDoSom",
    "RotaDasDuasCamadas",
    "RotaDeSaida",
    "acordar_sink",
    "argv_do_tocador",
    "arquivo_de_confirmacao",
    "botao_da_rota_aceso",
    "caminho_regra_nunca_dorme",
    "devolver_o_som_do_pc",
    "e_saida_de_controle",
    "estado_do_canal",
    "estados_crus_dos_sinks",
    "estados_dos_sinks",
    "ler_as_duas_camadas",
    "mandar_o_som_do_pc",
    "nomes_de_sinks",
    "recado_da_rota",
    "regra_nunca_dorme_instalada",
    "rodar_leitura",
    "saidas_de_volta",
    "sink_do_controle",
    "sink_padrao_da_saida",
    "som_ligado",
    "tocar_confirmacao",
]
