from __future__ import annotations

import contextlib
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from hefesto_dualsense4unix.integrations import bluez_dbus
from hefesto_dualsense4unix.integrations.conexao_zumbi import (
    PONTE_INSTALADA,
    PedidoAPonte,
    PontePrivilegiada,
    mac_limpo,
    pedido_a_ponte,
)
from hefesto_dualsense4unix.integrations.gesto_de_reconexao import mascarar
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

QUEM = "pareamento"

SEGUNDOS_DA_JANELA = 30

SEGUNDOS_MAX = 120

ESPERA_DO_PAREAR_S = 60.0
ESPERA_DO_OBJETO_S = 5.0
PASSO_DA_ESPERA_DO_OBJETO_S = 0.25


CLASSE_MAIOR_PERIFERICO = 0x05

CLASSES_MENORES_DE_CONTROLE = (0x01, 0x02)

ESTADO_ACHOU = "achou"
ESTADO_NINGUEM = "ninguem"
ESTADO_SEM_PORTA = "sem_porta"
ESTADO_NAO_DEU = "nao_deu"

ESTADO_PAREOU = "pareou"
ESTADO_JA_PAREADO = "ja_pareado"
ESTADO_JANELA_FECHADA = "janela_fechada"

FRASE_NINGUEM = (
    "Nenhum controle apareceu na busca. Segure PS + Create no controle até a "
    "barra piscar e procure de novo."
)
FRASE_SEM_PORTA = "O Hefesto ainda não pode parear por aqui nesta máquina: {motivos}."
FRASE_NAO_DEU = (
    "Não consegui abrir a busca no Bluetooth, então não sei se havia algum "
    "controle esperando. Nada foi mudado."
)
FRASE_PAREOU = "Controle pareado neste adaptador. Ele já pode conectar sozinho."
FRASE_JA_PAREADO = "Este controle já estava pareado neste adaptador."
FRASE_JANELA_FECHADA = (
    "A busca já tinha terminado quando o pareamento foi pedido. Procure de novo "
    "e escolha o controle enquanto a busca estiver aberta."
)
FRASE_NAO_PAREOU = (
    "Não consegui parear este controle. Ele ainda está em PS + Create, com a "
    "barra piscando?"
)
ESTADO_ESQUECEU = "esqueceu"
FRASE_ESQUECEU = "O pareamento deste controle saiu deste adaptador."
FRASE_NAO_ESQUECEU = "O Bluetooth não esqueceu este controle agora. Tente de novo."

PRAZO_DA_TRAVA_DO_ESQUECER_S = 5.0


def e_controle(classe: int | None) -> bool:
    if classe is None:
        return False
    if (classe >> 8) & 0x1F != CLASSE_MAIOR_PERIFERICO:
        return False
    return ((classe >> 2) & 0x0F) in CLASSES_MENORES_DE_CONTROLE


@dataclass(frozen=True)
class Candidato:
    endereco: str
    nome: str = ""
    ja_pareado: bool = False
    classe: int | None = None

    @property
    def mascara(self) -> str:
        return mascarar(self.endereco)

    @property
    def e_controle(self) -> bool:
        return e_controle(self.classe)


@dataclass(frozen=True)
class Resultado:
    estado: str
    porque: str
    candidatos: tuple[Candidato, ...] = ()

    @property
    def deu(self) -> bool:
        return self.estado not in (ESTADO_NAO_DEU, ESTADO_SEM_PORTA)

    @property
    def controles(self) -> tuple[Candidato, ...]:
        return tuple(c for c in self.candidatos if c.e_controle)


def ler_candidato(linha: str) -> Candidato | None:
    partes = linha.rstrip("\n").split("\t")
    if not partes:
        return None
    endereco = mac_limpo(partes[0].strip())
    if endereco is None:
        return None
    nome = partes[1].strip() if len(partes) > 1 else ""
    ja_pareado = len(partes) > 2 and partes[2].strip() == "pareado"
    classe: int | None = None
    if len(partes) > 3:
        bruto = partes[3].strip()
        if bruto.isdigit():
            classe = int(bruto)
    return Candidato(endereco=endereco, nome=nome, ja_pareado=ja_pareado, classe=classe)


Abrir = Callable[[PedidoAPonte], "subprocess.Popen[str]"]

Correr = Callable[[PedidoAPonte], "tuple[int, str]"]


def _segundos_validos(segundos: int) -> int:
    return max(1, min(SEGUNDOS_MAX, int(segundos)))


def _abrir_de_verdade(pedido: PedidoAPonte) -> subprocess.Popen[str]:
    processo = subprocess.Popen(
        list(pedido.argv),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    if processo.stdin is not None:
        with contextlib.suppress(OSError):
            processo.stdin.write(pedido.entrada)
            processo.stdin.flush()
    return processo


def _dono_que_pareia(dono: bluez_dbus.LeitorDoBluez | None) -> bluez_dbus.LeitorDoBluez | None:
    leitor = dono if dono is not None else bluez_dbus.dono()
    return leitor if leitor.atende_o_proprio_pareamento else None


def _limpo(nome: str) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in nome).split())


def _correr_de_verdade(pedido: PedidoAPonte) -> tuple[int, str]:
    try:
        feito = subprocess.run(
            list(pedido.argv),
            input=pedido.entrada,
            capture_output=True,
            text=True,
            timeout=ESPERA_DO_PAREAR_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as erro:
        return 1, f"a ponte não respondeu: {erro}"
    return feito.returncode, (feito.stderr or "").strip()


class JanelaDeBusca:
    def __init__(
        self,
        adaptador: str,
        segundos: int = SEGUNDOS_DA_JANELA,
        *,
        caminho: str = PONTE_INSTALADA,
        abrir: Abrir | None = None,
        correr: Correr | None = None,
        dono: bluez_dbus.LeitorDoBluez | None = None,
    ) -> None:
        self.adaptador = mac_limpo(adaptador) or ""
        self.segundos = _segundos_validos(segundos)
        self.caminho = caminho
        self._abrir = abrir or _abrir_de_verdade
        self._correr = correr or _correr_de_verdade
        self._processo: subprocess.Popen[str] | None = None
        self._fio: threading.Thread | None = None
        self._tranca = threading.Lock()
        self._achados: list[Candidato] = []
        self._vistos: set[str] = set()
        self._dono = _dono_que_pareia(dono) if abrir is None and correr is None else None
        self._no_do_adaptador = ""
        self._fim: float | None = None
        self._fechada = False
        self._tranca_de_fechar = threading.Lock()
        self._relogio: threading.Timer | None = None

    @property
    def pelo_dono(self) -> bool:
        return self._dono is not None


    def abrir_a_janela(self) -> str:
        if not self.adaptador:
            return "o endereço do adaptador não tem forma de endereço"
        if self._dono is not None:
            return self._abrir_pelo_dono(self._dono)
        if self._processo is not None:
            return ""
        from hefesto_dualsense4unix.integrations.diario_do_radio import TravaOcupadaError

        try:
            pedido = pedido_a_ponte(
                "descobrir", self.adaptador, segundos=self.segundos, caminho=self.caminho
            )
            with bluez_dbus.na_trava(QUEM):
                self._processo = self._abrir(pedido)
        except TravaOcupadaError as ocupada:
            return f"o rádio estava ocupado: {ocupada}"
        except (OSError, ValueError) as erro:
            return f"não consegui abrir a busca: {erro}"
        self._fio = threading.Thread(
            target=self._ler, name="hefesto-busca-de-controle", daemon=True
        )
        self._fio.start()
        logger.info(
            "pareamento_janela_aberta",
            adaptador=mascarar(self.adaptador),
            segundos=self.segundos,
        )
        return ""

    def _abrir_pelo_dono(self, dono: bluez_dbus.LeitorDoBluez) -> str:
        if self._no_do_adaptador:
            return ""
        no = dono.caminho_do_adaptador(self.adaptador)
        if no is None:
            return "o adaptador não está na mesa (plugado e ligado?)"
        escrita = dono.comecar_busca(no, quem=QUEM)
        if not escrita.feita:
            return f"o BlueZ não abriu a busca: {escrita.erro or escrita.mensagem}"
        self._no_do_adaptador = no
        self._fim = time.monotonic() + self.segundos
        self._relogio = threading.Timer(self.segundos, self.fechar)
        self._relogio.daemon = True
        self._relogio.name = "hefesto-busca-de-controle"
        self._relogio.start()
        logger.info(
            "pareamento_janela_aberta",
            adaptador=mascarar(self.adaptador),
            segundos=self.segundos,
            pelo_dono=True,
        )
        return ""

    def _colher(self) -> None:
        dono = self._dono
        if dono is None or not self._no_do_adaptador:
            return
        for aparelho in dono.aparelhos(adaptador=self._no_do_adaptador) or ():
            with self._tranca:
                if aparelho.endereco in self._vistos:
                    continue
                self._vistos.add(aparelho.endereco)
                self._achados.append(
                    Candidato(
                        endereco=aparelho.endereco,
                        nome=_limpo(aparelho.nome),
                        ja_pareado=bool(aparelho.pareado),
                        classe=aparelho.classe,
                    )
                )

    def _ler(self) -> None:
        processo = self._processo
        if processo is None or processo.stdout is None:
            return
        try:
            for linha in processo.stdout:
                candidato = ler_candidato(linha)
                if candidato is None:
                    continue
                with self._tranca:
                    if candidato.endereco in self._vistos:
                        continue
                    self._vistos.add(candidato.endereco)
                    self._achados.append(candidato)
                logger.info(
                    "pareamento_candidato",
                    endereco=candidato.mascara,
                    controle=candidato.e_controle,
                )
        except Exception:
            return

    @property
    def aberta(self) -> bool:
        if self._dono is not None:
            return (
                self._fim is not None and not self._fechada and time.monotonic() < self._fim
            )
        processo = self._processo
        return processo is not None and processo.poll() is None

    def candidatos(self) -> tuple[Candidato, ...]:
        self._colher()
        with self._tranca:
            return tuple(self._achados)

    def esperar(self, teto: float | None = None) -> None:
        if self._dono is not None:
            if self._fim is not None:
                resta = self._fim - time.monotonic()
                time.sleep(max(0.0, resta if teto is None else min(resta, teto)))
            self.fechar()
            return
        processo = self._processo
        if processo is None:
            return
        limite = self.segundos + 15 if teto is None else teto
        try:
            processo.wait(timeout=limite)
        except (subprocess.TimeoutExpired, OSError):
            self.fechar()
        if self._fio is not None:
            self._fio.join(timeout=2.0)

    def fechar(self) -> None:
        dono = self._dono
        if dono is not None:
            if self._relogio is not None and self._relogio is not threading.current_thread():
                self._relogio.cancel()
            with self._tranca_de_fechar:
                if not self._no_do_adaptador or self._fechada:
                    return
                self._colher()
                self._fechada = True
                dono.parar_busca(self._no_do_adaptador, quem=QUEM)
            return
        processo = self._processo
        if processo is None:
            return
        if processo.stdin is not None:
            with contextlib.suppress(OSError, ValueError):
                processo.stdin.close()
        processo.wait()
        for cano in (processo.stdout, processo.stderr):
            if cano is not None:
                with contextlib.suppress(OSError, ValueError):
                    cano.close()

    def __enter__(self) -> JanelaDeBusca:
        self.abrir_a_janela()
        return self

    def __exit__(self, *_: object) -> None:
        self.fechar()


    def parear(self, endereco: str) -> Resultado:
        alvo = mac_limpo(endereco)
        if alvo is None:
            return Resultado(ESTADO_NAO_DEU, FRASE_NAO_PAREOU)
        mascara = mascarar(alvo)
        if not self.aberta:
            logger.info("pareamento_fora_da_janela", endereco=mascara)
            return Resultado(ESTADO_JANELA_FECHADA, FRASE_JANELA_FECHADA)
        for achado in self.candidatos():
            if achado.endereco == alvo and achado.ja_pareado and self._ainda_pareado(alvo):
                logger.info("pareamento_ja_estava", endereco=mascara)
                return Resultado(ESTADO_JA_PAREADO, FRASE_JA_PAREADO)
        if self._dono is not None:
            return self._parear_pelo_dono(self._dono, alvo, mascara)
        from hefesto_dualsense4unix.integrations.diario_do_radio import TravaOcupadaError

        try:
            with bluez_dbus.na_trava(QUEM):
                codigo, erro = self._correr(
                    pedido_a_ponte("parear", self.adaptador, alvo, caminho=self.caminho)
                )
        except TravaOcupadaError as ocupada:
            codigo, erro = 1, str(ocupada)
        if codigo == 0:
            logger.info(
                "pareamento_deu", endereco=mascara, adaptador=mascarar(self.adaptador)
            )
            return Resultado(ESTADO_PAREOU, FRASE_PAREOU)
        logger.warning("pareamento_nao_deu", endereco=mascara, motivo=erro[:200])
        return Resultado(ESTADO_NAO_DEU, FRASE_NAO_PAREOU)

    def _ainda_pareado(self, alvo: str) -> bool:
        dono = self._dono
        if dono is None:
            return True
        no = dono.caminho_do_aparelho(alvo, adaptador=self.adaptador)
        if no is None:
            return False
        return bluez_dbus.como_booleano(dono.propriedade(no, bluez_dbus.APARELHO, "Paired")) is True

    def _esperar_o_objeto(self, dono: bluez_dbus.LeitorDoBluez, alvo: str) -> str | None:
        prazo = time.monotonic() + ESPERA_DO_OBJETO_S
        while True:
            no = dono.caminho_do_aparelho(alvo, adaptador=self.adaptador)
            if no is not None or not self.aberta or time.monotonic() >= prazo:
                return no
            time.sleep(PASSO_DA_ESPERA_DO_OBJETO_S)

    def _parear_pelo_dono(
        self, dono: bluez_dbus.LeitorDoBluez, alvo: str, mascara: str
    ) -> Resultado:
        no = self._esperar_o_objeto(dono, alvo)
        if no is None:
            logger.warning("pareamento_sem_objeto", endereco=mascara)
            return Resultado(ESTADO_NAO_DEU, FRASE_NAO_PAREOU)
        escrita = dono.parear(no, quem=QUEM)
        if escrita.feita:
            logger.info(
                "pareamento_deu",
                endereco=mascara,
                adaptador=mascarar(self.adaptador),
                pelo_dono=True,
            )
            return Resultado(ESTADO_PAREOU, FRASE_PAREOU)
        logger.warning("pareamento_nao_deu", endereco=mascara, motivo=escrita.erro)
        return Resultado(ESTADO_NAO_DEU, FRASE_NAO_PAREOU)


def _esquecer_pela_ponte(adaptador: str, aparelho: str) -> tuple[bool, str]:
    from hefesto_dualsense4unix.integrations.central_do_radio import esquecer_pela_ponte

    return esquecer_pela_ponte(adaptador, aparelho)


def esquecer_o_pareamento(
    adaptador: str,
    aparelho: str,
    *,
    dono: bluez_dbus.LeitorDoBluez | None = None,
    esquecer_na_ponte: Callable[[str, str], tuple[bool, str]] | None = None,
    quem: str = QUEM,
    prazo_s: float = PRAZO_DA_TRAVA_DO_ESQUECER_S,
) -> Resultado:
    from hefesto_dualsense4unix.integrations.diario_do_radio import TravaOcupadaError

    alvo_adaptador = mac_limpo(adaptador)
    alvo = mac_limpo(aparelho)
    if alvo_adaptador is None or alvo is None:
        return Resultado(ESTADO_NAO_DEU, FRASE_NAO_ESQUECEU)
    leitor = dono if dono is not None else bluez_dbus.dono()
    ponte = esquecer_na_ponte if esquecer_na_ponte is not None else _esquecer_pela_ponte
    mascara = mascarar(alvo)
    try:
        with bluez_dbus.na_trava(quem, prazo_s=prazo_s):
            no = leitor.caminho_do_aparelho(alvo, adaptador=alvo_adaptador)
            tirou = False
            if no is not None:
                tirou = bool(leitor.remover_aparelho(no, quem=quem).feita)
            enterrou, motivo = ponte(alvo_adaptador, alvo)
    except TravaOcupadaError:
        logger.info("esquecer_trava_ocupada", aparelho=mascara)
        return Resultado(ESTADO_NAO_DEU, FRASE_NAO_ESQUECEU)
    if not enterrou:
        logger.warning("esquecer_sem_lapide", aparelho=mascara,
                       adaptador=mascarar(alvo_adaptador), motivo=str(motivo)[:200])
    if tirou or enterrou:
        logger.info("esquecer_deu", aparelho=mascara, adaptador=mascarar(alvo_adaptador),
                    objeto=no is not None, lapide=enterrou)
        return Resultado(ESTADO_ESQUECEU, FRASE_ESQUECEU)
    return Resultado(ESTADO_NAO_DEU, FRASE_NAO_ESQUECEU)


def impedimentos(
    caminho: str = PONTE_INSTALADA, segundos: int = SEGUNDOS_DA_JANELA
) -> list[str]:
    return PontePrivilegiada(caminho=caminho).impedimentos_do_pedido(
        pedido_a_ponte("descobrir", segundos=_segundos_validos(segundos), caminho=caminho),
        pedido_a_ponte("parear", caminho=caminho),
    )


def procurar(
    adaptador: str,
    segundos: int = SEGUNDOS_DA_JANELA,
    *,
    caminho: str = PONTE_INSTALADA,
    abrir: Abrir | None = None,
    correr: Correr | None = None,
    conferir_a_porta: bool = True,
    dono: bluez_dbus.LeitorDoBluez | None = None,
) -> Resultado:
    janela = JanelaDeBusca(
        adaptador, segundos, caminho=caminho, abrir=abrir, correr=correr, dono=dono
    )
    if conferir_a_porta and not janela.pelo_dono:
        motivos = impedimentos(caminho, janela.segundos)
        if motivos:
            logger.info("pareamento_sem_porta", motivos=len(motivos))
            return Resultado(
                ESTADO_SEM_PORTA, FRASE_SEM_PORTA.format(motivos="; ".join(motivos))
            )
    motivo = janela.abrir_a_janela()
    if motivo:
        logger.warning("pareamento_busca_nao_abriu", motivo=motivo)
        return Resultado(ESTADO_NAO_DEU, FRASE_NAO_DEU)
    try:
        janela.esperar()
    finally:
        janela.fechar()
    achados = janela.candidatos()
    if not achados:
        return Resultado(ESTADO_NINGUEM, FRASE_NINGUEM)
    return Resultado(ESTADO_ACHOU, "", achados)


__all__ = [
    "CLASSES_MENORES_DE_CONTROLE",
    "CLASSE_MAIOR_PERIFERICO",
    "ESPERA_DO_PAREAR_S",
    "ESTADO_ACHOU",
    "ESTADO_ESQUECEU",
    "ESTADO_JANELA_FECHADA",
    "ESTADO_JA_PAREADO",
    "ESTADO_NAO_DEU",
    "ESTADO_NINGUEM",
    "ESTADO_PAREOU",
    "ESTADO_SEM_PORTA",
    "FRASE_ESQUECEU",
    "FRASE_JANELA_FECHADA",
    "FRASE_JA_PAREADO",
    "FRASE_NAO_DEU",
    "FRASE_NAO_ESQUECEU",
    "FRASE_NAO_PAREOU",
    "FRASE_NINGUEM",
    "FRASE_PAREOU",
    "FRASE_SEM_PORTA",
    "PRAZO_DA_TRAVA_DO_ESQUECER_S",
    "QUEM",
    "SEGUNDOS_DA_JANELA",
    "SEGUNDOS_MAX",
    "Candidato",
    "JanelaDeBusca",
    "Resultado",
    "e_controle",
    "esquecer_o_pareamento",
    "impedimentos",
    "ler_candidato",
    "procurar",
]
