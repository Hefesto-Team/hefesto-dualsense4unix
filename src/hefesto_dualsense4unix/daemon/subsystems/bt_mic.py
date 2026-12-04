"""Subsystem: o canal de captura de CADA DualSense por Bluetooth (BT-MIC-01).

Embrulha ``integrations/dualsense_bt_audio.py`` no contrato ``Subsystem`` do daemon. É fino de
propósito. Um canal por controle, que pode existir sem capturar; ganha ponte quem foi PROCURADO
(``PEDIDOS``) ou declarado (``bt_mic_uniqs``); a chave de cada controle na tela é a única mão.
Desligar desliga: o silêncio de quem usa vence. A razão de cada regra:
``docs/research/o-porque-dos-modulos.md``, seção «bt_mic».
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.relogio_da_conexao import MICROFONE, RELOGIO
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.subsystems.base import numero_do_assento_na_mesa
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.context import DaemonContext
    from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

logger = get_logger(__name__)

RECONCILIA_S = 5.0

ESPERA_DA_VOLTA_S = 2.0

PRAZO_DA_PARADA_S = 10.0

_UNIQ_HEX = 12


DRIVER_QUE_LE_O_DUALSENSE = "playstation"

RAIZ_DO_MODULO_DO_DRIVER = "/sys/module/hid_playstation"

PARAMETRO_DA_MARCA = "mic_frames_ignored"

SRCVERSION_DO_0003_SEM_A_MARCA: frozenset[str] = frozenset({"CFB81A3D4C7FAA41489CCBD"})

MOTIVO_SEM_A_GUARDA = "driver_sem_a_guarda_do_audio"

_TRANCA_DO_MUDO_DOS_CANAIS = threading.Lock()


def o_driver_le_este_no(caminho: str, raiz_hidraw: str | None = None) -> bool:
    """O nó `/dev/hidrawN` está ligado ao driver `playstation`?"""
    if raiz_hidraw is None:
        from hefesto_dualsense4unix.integrations import dualsense_bt_audio, usb_pai

        raiz_hidraw = str(getattr(dualsense_bt_audio, "_SYSFS_HIDRAW", usb_pai.RAIZ_HIDRAW))
    nome = os.path.basename(str(caminho or ""))
    if not nome:
        return False
    try:
        driver = os.readlink(os.path.join(raiz_hidraw, nome, "device", "driver"))
    except OSError:
        return False
    return os.path.basename(driver) == DRIVER_QUE_LE_O_DUALSENSE


def o_driver_guarda_o_audio(raiz_do_modulo: str | None = None) -> bool:
    """O `hid-playstation` carregado descarta os quadros de áudio do microfone?"""
    raiz = raiz_do_modulo if raiz_do_modulo is not None else RAIZ_DO_MODULO_DO_DRIVER
    try:
        with open(os.path.join(raiz, "parameters", PARAMETRO_DA_MARCA), encoding="ascii") as fh:
            if fh.read().strip() in ("Y", "1"):
                return True
    except (OSError, UnicodeDecodeError):
        pass
    try:
        with open(os.path.join(raiz, "srcversion"), encoding="ascii") as fh:
            return fh.read().strip() in SRCVERSION_DO_0003_SEM_A_MARCA
    except (OSError, UnicodeDecodeError):
        return False


def _ate_a_proxima_varredura() -> float:
    """O relógio da varredura, ou o fim do recuo do `pactl`, se ele vencer antes."""
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
        falta_do_recuo_do_pactl,
    )

    falta = falta_do_recuo_do_pactl()
    return min(RECONCILIA_S, falta) if falta > 0 else RECONCILIA_S


class RegistroDePedidosDeCanal:
    """Quem PEDIU o canal de captura do próprio controle — o critério automático."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._abertos: set[str] = set()
        self._no_ar: dict[str, bool] = {}
        self.novidade = threading.Event()

    def pedir(self, uniq: str) -> bool:
        """Registra o pedido. False = `uniq` ilegível, e sem chave não há dono."""
        chave = norm_mac(str(uniq)) or ""
        if len(chave) != _UNIQ_HEX:
            return False
        with self._lock:
            novo = chave not in self._abertos
            self._abertos.add(chave)
        if novo:
            logger.info("bt_mic_canal_pedido", uniq=chave)
            self.novidade.set()
        return True

    def dizer_no_ar(self, uniq: str, ligado: bool) -> bool:
        """A PALAVRA DE PRODUTO sobre este microfone. False = `uniq` ilegível."""
        chave = norm_mac(str(uniq)) or ""
        if len(chave) != _UNIQ_HEX:
            return False
        with self._lock:
            mudou = self._no_ar.get(chave) is not ligado
            self._no_ar[chave] = ligado
        if mudou:
            logger.info("bt_mic_palavra_do_usuario", uniq=chave, ligado=ligado)
            self.novidade.set()
        return True

    def esquecer_a_palavra(self, uniq: str) -> bool:
        """Quem usa deixa de ter dito qualquer coisa — a decisão volta ao ouvinte."""
        chave = norm_mac(str(uniq)) or ""
        with self._lock:
            saiu = self._no_ar.pop(chave, None) is not None
        if saiu:
            logger.info("bt_mic_palavra_do_usuario_esquecida", uniq=chave)
            self.novidade.set()
        return saiu

    def no_ar(self) -> dict[str, bool]:
        """O que o usuário disse, por `uniq`. Cópia: o chamador não escreve aqui."""
        with self._lock:
            return dict(self._no_ar)

    def soltar(self, uniq: str) -> bool:
        """Tira o pedido (o controle saiu da mesa, ou alguém desistiu)."""
        chave = norm_mac(str(uniq)) or ""
        with self._lock:
            saiu = chave in self._abertos
            self._abertos.discard(chave)
            self._no_ar.pop(chave, None)
        if saiu:
            self.novidade.set()
        return saiu

    def abertos(self) -> frozenset[str]:
        with self._lock:
            return frozenset(self._abertos)

    def esquecer_ausentes(self, presentes: frozenset[str]) -> frozenset[str]:
        """Esquece o pedido de quem não está mais na mesa. Devolve os esquecidos."""
        with self._lock:
            sumidos = frozenset(self._abertos - presentes)
            self._abertos -= sumidos
            for uniq in list(self._no_ar):
                if uniq not in presentes:
                    del self._no_ar[uniq]
        if sumidos:
            logger.info("bt_mic_pedidos_esquecidos", uniqs=sorted(sumidos))
        return sumidos

    def limpar(self) -> None:
        with self._lock:
            self._abertos.clear()
            self._no_ar.clear()
        self.novidade.set()


PEDIDOS = RegistroDePedidosDeCanal()


def uniqs_declarados(maquina: MaquinaConfig | None) -> frozenset[str]:
    """Os `uniq` que a declaração da mesa marcou com microfone LIGADO."""
    if maquina is None:
        return frozenset()
    controles = getattr(maquina, "controles", None)
    if not isinstance(controles, dict):
        return frozenset()
    ligados: set[str] = set()
    for chave, declarado in controles.items():
        if getattr(declarado, "microfone", None) is not True:
            continue
        normalizado = norm_mac(str(chave)) or ""
        if normalizado:
            ligados.add(normalizado)
    return frozenset(ligados)


def uniqs_recusados(maquina: MaquinaConfig | None) -> frozenset[str]:
    """Os `uniq` que o usuário DESLIGOU — a única coisa que tira um microfone do ar.

    **A INVERSÃO — 18/09/2026, ordem de produto:** todo controle
    nasce com tudo ligado, microfone, giroscópio e afins. Até aqui o microfone era
    opt-in: um DualSense novo na mesa nascia sem canal, e a aba respondia *"o
    sistema não vê um microfone neste controle"* — uma recusa que a pessoa não
    tinha como resolver, porque o botão que a resolveria estava atrás de uma
    declaração que ninguém sabia existir. MEDIDO no ensaio no mesmo dia:
    dos quatro DualSense ligados, DOIS tinham microfone; os outros dois nunca
    haviam sido declarados.

    **O QUE ISSO CUSTOU, e fica escrito porque era uma decisão fundamentada:**
    o cabeçalho deste módulo dizia *"um microfone que sobe sozinho com o
    daemon é inaceitável"*, e o `_start_alto_falante` do `lifecycle` explica o
    contraste — *"um alto-falante não escuta, e a privacidade não entra nesta
    conta"*. A ordem de produto substitui esse default, e a contrapartida é o que
    NÃO existia antes: um jeito de dizer NÃO. Até hoje só havia "não pedi",
    que não é a mesma coisa que "não quero" — e era por isso que o `False` não
    chegava ao disco.

    `None` (ausente) = **nasce ligado**. `False` = o usuário desligou, e a ponte fica
    no chão. `True` = ligado, como sempre foi — quem já declarou não perde nada.
    """
    if maquina is None:
        return frozenset()
    controles = getattr(maquina, "controles", None)
    if not isinstance(controles, dict):
        return frozenset()
    desligados: set[str] = set()
    for chave, declarado in controles.items():
        if getattr(declarado, "microfone", None) is not False:
            continue
        normalizado = norm_mac(str(chave)) or ""
        if normalizado:
            desligados.add(normalizado)
    return frozenset(desligados)


def uniqs_negados(config: DaemonConfig | Any) -> frozenset[str]:
    """O conjunto RECUSADO agora, lido da fonte chamável do `DaemonConfig`."""
    fonte = getattr(config, "bt_mic_recusados", None)
    if not callable(fonte):
        return frozenset()
    try:
        negados = fonte()
    except Exception:
        logger.debug("bt_mic_fonte_de_recusa_falhou", exc_info=True)
        return frozenset()
    if not isinstance(negados, (set, frozenset, list, tuple)):
        return frozenset()
    return frozenset(norm_mac(str(u)) or "" for u in negados) - {""}


def uniqs_pedidos(config: DaemonConfig | Any) -> frozenset[str]:
    """O conjunto pedido AGORA, lido da fonte chamável do `DaemonConfig`."""
    fonte = getattr(config, "bt_mic_uniqs", None)
    if not callable(fonte):
        return frozenset()
    try:
        pedidos = fonte()
    except Exception:
        logger.debug("bt_mic_fonte_falhou", exc_info=True)
        return frozenset()
    if not isinstance(pedidos, (set, frozenset, list, tuple)):
        return frozenset()
    return frozenset(norm_mac(str(u)) or "" for u in pedidos) - {""}


_NADA_DO_PIPEWIRE = ("auto_null", "@")

_SUFIXO_DE_MONITOR = ".monitor"

_TIMEOUT_DO_PACTL_S = 3.0

BURACO_NENHUM = "nenhum"
BURACO_MONITOR = "monitor"
BURACO_FANTASMA = "fantasma"
BURACO_VAZIO = "vazio"
BURACO_NAO_SEI = "nao_sei"
BURACO_CANAL_DE_CONTROLE = "canal_de_controle"


@dataclass(frozen=True)
class HerancaDoNoMorto:
    """O veredicto sobre a fonte padrão DEPOIS de um nó nosso morrer."""

    buraco: str
    eleito: str | None
    motivo: str

    @property
    def aberto(self) -> bool:
        """A porta abre? `nao_sei` NUNCA conta como buraco."""
        return self.buraco in (
            BURACO_MONITOR,
            BURACO_FANTASMA,
            BURACO_VAZIO,
            BURACO_CANAL_DE_CONTROLE,
        )


def a_heranca_do_no_morto(
    bruto: str | None, *, morreram: frozenset[str]
) -> HerancaDoNoMorto:
    """Classifica a fonte padrão de agora. Função PURA — não lê nada."""
    if bruto is None:
        return HerancaDoNoMorto(
            BURACO_NAO_SEI, None, "não deu para ler a fonte padrão — não mexo às cegas"
        )
    nome = bruto.strip()
    if not nome:
        return HerancaDoNoMorto(
            BURACO_VAZIO, None, "a máquina ficou sem fonte padrão depois de o nó morrer"
        )
    baixa = nome.lower()
    if baixa.startswith(_NADA_DO_PIPEWIRE):
        return HerancaDoNoMorto(
            BURACO_VAZIO, nome, f"{nome} não é microfone nenhum — é o nó de escassez"
        )
    if baixa.endswith(_SUFIXO_DE_MONITOR):
        return HerancaDoNoMorto(
            BURACO_MONITOR,
            nome,
            f"{nome} é um MONITOR: quem gravar pela fonte padrão capta o som "
            "que SAI, e o medidor mostra sinal",
        )
    if nome in morreram:
        return HerancaDoNoMorto(
            BURACO_FANTASMA, nome, f"{nome} morreu e a escolha gravada ainda o pede"
        )
    if _e_canal_de_controle(nome):
        return HerancaDoNoMorto(
            BURACO_CANAL_DE_CONTROLE,
            nome,
            f"{nome} é o canal de um controle — o padrão só fica nele se o "
            "dono estiver no ar",
        )
    return HerancaDoNoMorto(BURACO_NENHUM, nome, "")


def _e_canal_de_controle(nome: str) -> bool:
    """O nó é a fonte de captura de um DualSense — o nosso canal ou a do kernel?

    Pelos donos de `integrations/fontes_de_captura`: a identidade no nome (o
    `hefesto_mic_<marca>`) ou os marcadores do DualSense (a fonte do kernel no
    cabo). É a mesma leitura de `hotkey._a_escolha_gravada_e_de_outro_controle`.
    """
    from hefesto_dualsense4unix.integrations.fontes_de_captura import (
        MARCADORES_DUALSENSE,
        identidade_no_nome,
    )

    baixa = nome.lower()
    return bool(identidade_no_nome(nome)) or any(m in baixa for m in MARCADORES_DUALSENSE)


def fonte_padrao_crua(rodar: Any = None) -> str | None:
    """`pactl get-default-source` CRU — o nome, `""` ou `None`."""
    if rodar is not None:
        try:
            resposta = rodar()
        except Exception:
            logger.debug("bt_mic_fonte_padrao_dublada_falhou", exc_info=True)
            return None
        return resposta if resposta is None or isinstance(resposta, str) else None
    from hefesto_dualsense4unix.integrations import retrato_do_som

    do_retrato = retrato_do_som.responder(["pactl", "get-default-source"])
    if do_retrato is not None:
        return do_retrato.strip() if isinstance(do_retrato, str) else None
    exe = shutil.which("pactl")
    if exe is None:
        return None
    try:
        proc = subprocess.run(
            [exe, "get-default-source"],
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_DO_PACTL_S,
            env={**os.environ, "LC_ALL": "C"},
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return (proc.stdout or "").strip()


class BtMicSubsystem:
    """Mantém o canal de captura de cada DualSense cujo canal alguém procura."""

    name = "bt_mic"

    def __init__(
        self,
        *,
        gerenciador: Any = None,
        registro: RegistroDePedidosDeCanal | None = None,
        daemon: Any = None,
        varredor: Any = None,
    ) -> None:
        self._varredor_injetado = varredor
        self._varredor: Any = varredor
        self._daemon: Any = daemon
        self._gerenciador_injetado = gerenciador
        self._gerenciador: Any = None
        self._amostras_de_voz: dict[str, tuple[float, int, float | None]] = {}
        self._relogio_da_voz: Any = None
        self._thread: threading.Thread | None = None
        self._parar = threading.Event()
        self._config: Any = None
        self._registro = registro if registro is not None else PEDIDOS
        self._declarados_antes: frozenset[str] = frozenset()
        self._negados_antes: frozenset[str] = frozenset()
        self._pedidor_anterior: Any = None
        self._dizedor_anterior: tuple[Any, Any, Any] | None = None
        self._numerador_anterior: Any = None
        self._store: Any = None
        self._passos: Any = None
        self._ouvinte_anterior: Any = None
        self._backend: Any = None
        self._canais_do_cabo: dict[str, str] = {}
        self._de_pe_antes: frozenset[str] = frozenset()
        self._motivo = ""
        self._laco: asyncio.AbstractEventLoop | None = None
        self._herancas_em_voo: set[asyncio.Task[None]] = set()

    _mudo_pedido = False
    _fio_do_mudo: threading.Thread | None = None

    @property
    def motivo(self) -> str:
        """O que do SISTEMA segura a ponte do rádio agora, ou `""`.

        É a resposta que o `state_full` publica como `bt_mic.motivo`: a recusa
        do usuário (o «Desligado» do card) não entra aqui, porque quem usa sabe o que
        pediu; entra o que o usuário não tem como ver da tela.
        """
        return self._motivo


    def is_enabled(self, config: DaemonConfig) -> bool:
        """Sempre. O supervisor tem de estar de pé para atender o primeiro toque."""
        del config
        return True

    def alvos(self, nos: list[Any]) -> list[Any]:
        """Os nós de BT que ganham ponte: TODOS, menos os que o usuário desligou.

        **A INVERSÃO DE 18/09/2026** (ver :func:`uniqs_recusados` para a ordem
        de produto e o que a inversão substitui). Antes a lista era a UNIÃO de quem pediu
        com quem foi declarado, e um controle fora das duas ficava sem
        microfone para sempre. Agora a régua é a recusa: um DualSense TEM
        microfone, e isso é fato do aparelho, não escolha de configuração.

        **O PEDIDO E A DECLARAÇÃO SAÍRAM DA CONTA, e a razão é aritmética.** A
        primeira escrita desta função de 18/09 mantinha a união
        (`uniqs_pedidos | _registro.abertos()`) num segundo laço "para alcançar
        quem não está entre os `nos`" — e o laço iterava sobre os PRÓPRIOS
        `nos`, então todo nó legível e não-recusado já havia entrado no
        primeiro. Era código morto com um comentário que prometia o contrário,
        e isso é pior que o código morto sozinho: a próxima pessoa confiaria na
        promessa. `alvos()` só pode entregar o que está na lista que recebe.

        Quem trata do pedido continua sendo o `_soltar_os_que_o_usuario_desmarcou`
        (a borda de subida da recusa solta o pedido) e o
        `_esquecer_quem_saiu_da_mesa`.

        Um nó sem `HID_UNIQ` legível continua NUNCA entrando: sem endereço não
        há como saber de quem é o microfone, nem como o usuário o desligaria depois.

        **E O DRIVER TEM A PRIMEIRA PALAVRA (28/09/2026).** Um nó que o
        `playstation` lê sem a guarda do áudio não entra, com ou sem a
        recusa: ver `o_driver_guarda_o_audio` e `motivo`.
        """
        nos = self._os_que_o_driver_deixa(nos)
        negados = uniqs_negados(self._config)
        return [
            no
            for no in nos
            if (chave := norm_mac(str(getattr(no, "uniq", ""))) or "")
            and chave not in negados
        ]

    def _os_que_o_driver_deixa(self, nos: list[Any]) -> list[Any]:
        """Tira os nós cujo driver leria o áudio do microfone como gamepad."""
        lidos = [no for no in nos if o_driver_le_este_no(str(getattr(no, "caminho", "")))]
        if not lidos or o_driver_guarda_o_audio():
            if self._motivo:
                logger.info("bt_mic_driver_com_a_guarda")
            self._motivo = ""
            return list(nos)
        if self._motivo != MOTIVO_SEM_A_GUARDA:
            logger.warning(
                "bt_mic_driver_sem_a_guarda_do_audio",
                nos=[str(getattr(no, "caminho", "")) for no in lidos],
            )
        self._motivo = MOTIVO_SEM_A_GUARDA
        return [no for no in nos if no not in lidos]

    def pedir_canal(self, uniq: str) -> bool:
        """Alguém quer o canal de captura DESTE controle. Porta pública."""
        return self._registro.pedir(uniq)

    def no_ar(self, uniq: str, ligado: bool) -> bool:
        """A palavra de produto sobre este microfone. Porta pública, irmã de `pedir_canal`."""
        if ligado:
            self._registro.pedir(uniq)
        ok = self._registro.dizer_no_ar(uniq, ligado)
        if ok:
            self._aplicar_a_palavra_do_usuario()
        return ok

    def esquecer_a_palavra(self, uniq: str) -> bool:
        """Quem usa deixa de ter dito qualquer coisa sobre este microfone.

        Quem chama é o microfone que saiu do ar DE FATO, pelo mesmo gancho: o
        canal dele sumiu ou o controle saiu da mesa
        (`hotkey._conferir_quem_saiu_do_ar`), e a luz dele apaga no mesmo gesto.
        Sem isto o LED diria *"saí do ar"* com o `0x32` ainda ligado — a mentira
        de segunda geração pelo lado de dentro.

        **PERDER O PADRÃO NÃO CHAMA MAIS — 13/09/2026 (OS-QUATRO-NO-AR-01).**
        Até aqui quem chamava era a perda da eleição, e ligar o microfone de um
        segundo controle tirava o primeiro do ar: medido em 10/09/2026 com dois
        DualSense no rádio, `bt_mic_palavra_do_usuario_esquecida` e depois
        `bt_mic_pedido ligar=False` no hidraw do primeiro. Os quatro ficam no ar
        juntos; só a fonte padrão do sistema é de um.

        **E a SEXTA PORTA também entra por aqui** (08/09/2026): o ato que a
        eleição RECUSA devolve o registro ao que ele era, e quando ele não era
        nada isso é esquecer. Ver `hotkey._metade_do_canal`.
        """
        saiu = self._registro.esquecer_a_palavra(uniq)
        if saiu:
            self._aplicar_a_palavra_do_usuario()
        return saiu

    def palavra_no_ar(self, uniq: str) -> bool | None:
        """O que o usuário disse sobre ESTE microfone. `None` = nada foi dito."""
        chave = norm_mac(str(uniq)) or ""
        return self._registro.no_ar().get(chave)

    def _dizer_o_mudo_aos_canais(self) -> None:
        """O mudo da palavra de produto chega ao nó de CADA canal de pé, no cabo e no rádio.

        Porta única por onde a palavra chega aos canais. Quem a diz de dentro do laço do asyncio
        só pede, e um fio próprio escreve (cada escrita é um `pactl`); fora do laço escreve na
        hora. O fio lê a palavra no instante em que escreve, então vale a última de cada canal.
        """
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            self._escrever_o_mudo_nos_canais()
            return
        with _TRANCA_DO_MUDO_DOS_CANAIS:
            self._mudo_pedido = True
            if self._fio_do_mudo is not None:
                return
            fio = threading.Thread(
                target=self._esvaziar_o_mudo, name="hefesto-mudo-dos-canais", daemon=True
            )
            self._fio_do_mudo = fio
        fio.start()

    def _esvaziar_o_mudo(self) -> None:
        while True:
            with _TRANCA_DO_MUDO_DOS_CANAIS:
                if not self._mudo_pedido:
                    self._fio_do_mudo = None
                    return
                self._mudo_pedido = False
            try:
                self._escrever_o_mudo_nos_canais()
            except Exception:
                logger.warning("bt_mic_mudo_dos_canais_falhou", exc_info=True)

    def esperar_o_mudo_dos_canais(self, teto_s: float) -> bool:
        """O fio do mudo esvaziou dentro de ``teto_s``?"""
        with _TRANCA_DO_MUDO_DOS_CANAIS:
            fio = self._fio_do_mudo
        if fio is None:
            return True
        fio.join(teto_s)
        return not fio.is_alive()

    def _escrever_o_mudo_nos_canais(self) -> None:
        """`False` cala o `hefesto_mic_*`; `True` e `None` o abrem.

        O canal só escreve quando o mudo difere do último escrito (`escrever_o_mudo`): a volta do
        laço não desfaz um mudo posto de fora.
        """
        from hefesto_dualsense4unix.integrations import canal_do_microfone

        palavras = self._registro.no_ar()
        for uniq in list(canal_do_microfone.de_pe()):
            chave = norm_mac(str(uniq)) or ""
            with contextlib.suppress(Exception):
                canal_do_microfone.escrever_o_mudo(uniq, palavras.get(chave) is False)

    def _aplicar_a_palavra_do_usuario(self) -> None:
        """Entrega a cada canal o mudo e a cada ponte viva o que o usuário disse."""
        with contextlib.suppress(Exception):
            self._dizer_o_mudo_aos_canais()
        gerenciador = self._gerenciador
        if gerenciador is None:
            return
        try:
            pontes = gerenciador.pontes
        except Exception:
            logger.debug("bt_mic_pontes_ilegiveis", exc_info=True)
            return
        if not isinstance(pontes, dict):
            return
        palavras = self._registro.no_ar()
        for ponte in pontes.values():
            dizer = getattr(ponte, "dizer_o_pedido_do_usuario", None)
            if not callable(dizer):
                continue
            uniq = norm_mac(str(getattr(getattr(ponte, "no", None), "uniq", ""))) or ""
            with contextlib.suppress(Exception):
                dizer(palavras.get(uniq))

    def microfone_no_ar(self, uniq: str) -> bool:
        """O microfone deste controle está PEDIDO agora — 10/09/2026."""
        alvo = norm_mac(str(uniq or "")) or ""
        if not alvo:
            return False
        gerenciador = self._gerenciador
        if gerenciador is None:
            return False
        try:
            pontes = gerenciador.pontes
        except Exception:
            logger.debug("bt_mic_pontes_ilegiveis", exc_info=True)
            return False
        if not isinstance(pontes, dict):
            return False
        for ponte in pontes.values():
            no = getattr(ponte, "no", None)
            if (norm_mac(str(getattr(no, "uniq", ""))) or "") != alvo:
                continue
            return bool(getattr(ponte, "mic_no_ar", False))
        return False

    JANELA_DA_VOZ_S = 1.0
    JANELA_MAXIMA_DA_VOZ_S = 5.0

    def hz_de_voz(self, uniq: str) -> float | None:
        """Quadros de VOZ por segundo que o rádio traz deste controle AGORA."""
        chave = norm_mac(str(uniq)) or ""
        ponte = None
        gerenciador = self._gerenciador
        if chave and gerenciador is not None:
            with contextlib.suppress(Exception):
                for candidata in gerenciador.pontes.values():
                    dono = getattr(getattr(candidata, "no", None), "uniq", "")
                    if norm_mac(str(dono)) == chave:
                        ponte = candidata
                        break
        if ponte is None:
            self._amostras_de_voz.pop(chave, None)
            return None
        try:
            stats = ponte.estatistica()
            quadros = int(stats.quadros_audio) + int(stats.quadros_invalidos)
        except Exception:
            return None
        relogio = self._relogio_da_voz
        if relogio is None:
            import time

            relogio = time.monotonic
        agora = float(relogio())
        antes = self._amostras_de_voz.get(chave)
        if (
            antes is None
            or quadros < antes[1]
            or agora - antes[0] > self.JANELA_MAXIMA_DA_VOZ_S
        ):
            self._amostras_de_voz[chave] = (agora, quadros, None)
            return None
        if agora - antes[0] < self.JANELA_DA_VOZ_S:
            return antes[2]
        hz = round((quadros - antes[1]) / (agora - antes[0]), 1)
        self._amostras_de_voz[chave] = (agora, quadros, hz)
        return hz

    def uniqs_com_ponte(self) -> frozenset[str]:
        """Os `uniq` cuja ponte está DE PÉ agora — o que o rádio carrega."""
        gerenciador = self._gerenciador
        if gerenciador is None:
            return frozenset()
        try:
            pontes = gerenciador.pontes
        except Exception:
            logger.debug("bt_mic_pontes_ilegiveis", exc_info=True)
            return frozenset()
        if not isinstance(pontes, dict):
            return frozenset()
        vivos: set[str] = set()
        for ponte in pontes.values():
            uniq = norm_mac(str(getattr(getattr(ponte, "no", None), "uniq", ""))) or ""
            if uniq:
                vivos.add(uniq)
        return frozenset(vivos)


    def _controles_da_mesa(self) -> list[dict[str, Any]]:
        """`describe_controllers()` do backend, ou `[]` quando ele não sabe."""
        descrever = getattr(self._backend, "describe_controllers", None)
        if not callable(descrever):
            return []
        try:
            itens = descrever()
        except Exception:  # pragma: no cover
            logger.debug("bt_mic_mesa_ilegivel", exc_info=True)
            return []
        if not isinstance(itens, list):
            return []
        return [item for item in itens if isinstance(item, dict)]

    def _conectados_da_mesa(self) -> list[dict[str, Any]]:
        """Os itens CONECTADOS de `describe_controllers()`, na ordem da tela."""
        return [item for item in self._controles_da_mesa() if item.get("connected")]

    def uniqs_na_mesa(self) -> frozenset[str]:
        """Todo controle CONECTADO agora — o do rádio e o do CABO."""
        vivos: set[str] = set()
        for item in self._conectados_da_mesa():
            chave = norm_mac(str(item.get("uniq") or "")) or ""
            if len(chave) == _UNIQ_HEX:
                vivos.add(chave)
        return frozenset(vivos)

    def numero_do_assento(self, uniq: str) -> int | None:
        """O «Controle N» deste controle — o MESMO que a tela imprime no cartão.

        **NÃO CONTA NADA AQUI, e é isso que mudou em 12/09/2026**
        (TRES-CONTAS-PARA-UM-NUMERO-01). Quem responde é
        `subsystems/base.numero_do_assento_na_mesa`, que pergunta o
        `player_slot` ao dono dele — o `identity_registry` — e só então aplica a
        regra da casa. A conta própria que vivia aqui era a TERCEIRA de três
        para o mesmo rótulo, e era a que mentia na lista de som do sistema: «Microfone
        do Controle 2» no aparelho que o cartão chamava de P1, medido às 22h de
        09/09 com os quatro na mesa.

        A mesa continua sendo a dos CONECTADOS (`_conectados_da_mesa`), e a
        INVARIANTE continua: `numero_do_assento(u) is not None` se e somente se
        `u in uniqs_na_mesa()`. Um controle desligado não ganha nome nem quando
        o registro guarda um lugar na fila para ele.

        **CONTINUA NÃO SENDO `resolve_player_numbers`:** aquele é o número que o
        JOGO vê, e com o co-op desligado ele responde `1` para todos — quatro
        «Microfone do Controle 1» na lista do sistema.

        Sem daemon, sem registro fiado, ou controle que ainda não estreou na
        fila, a regra da casa cai no `index + 1` — o mesmo número que o cartão
        mostra nessa mesma situação. `None` é *"não sei"*, e o rótulo nasce sem
        número.
        """
        return numero_do_assento_na_mesa(
            self._conectados_da_mesa(), uniq, daemon=self._daemon
        )

    async def start(self, ctx: DaemonContext) -> None:
        """Sobe a thread de reconciliação. Idempotente."""
        self._config = getattr(ctx, "config", None)
        self._backend = getattr(ctx, "controller", None)
        self._laco = asyncio.get_running_loop()
        self._store = getattr(ctx, "store", None)
        if self._thread is not None and self._thread.is_alive():
            return
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            GerenciadorMicBluetooth,
        )

        self._gerenciador = self._gerenciador_injetado or GerenciadorMicBluetooth()
        if self._varredor_injetado is None and self._gerenciador_injetado is None:
            self._varredor = VarredorDeCanaisOrfaos()
        self._declarados_antes = uniqs_pedidos(self._config)
        self._negados_antes = uniqs_negados(self._config)
        self._instalar_o_gancho_da_procura()
        self._parar.clear()
        self._registro.novidade.clear()
        self._thread = threading.Thread(
            target=self._loop, name="hefesto-btmic-sup", daemon=True
        )
        self._thread.start()
        threading.Thread(
            target=self._ouvir_as_fontes, name="hefesto-btmic-fontes", daemon=True
        ).start()
        logger.info(
            "bt_mic_subsystem_iniciado",
            declarados=len(self._declarados_antes),
            pedidos=len(self._registro.abertos()),
        )

    def _instalar_o_gancho_da_procura(self) -> None:
        """Faz a eleição do microfone alcançar o registro de procura."""
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            registrar_dizedor_do_no_ar,
            registrar_pedidor_de_canal,
        )

        self._pedidor_anterior = registrar_pedidor_de_canal(self.pedir_canal)
        self._dizedor_anterior = registrar_dizedor_do_no_ar(
            self.no_ar, self.esquecer_a_palavra, self.palavra_no_ar
        )
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            registrar_numerador_de_assento,
        )

        self._numerador_anterior = registrar_numerador_de_assento(
            self.numero_do_assento
        )
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            registrar_ouvinte_do_microfone,
        )

        self._ouvinte_anterior = registrar_ouvinte_do_microfone(self.microfone_no_ar)

    async def stop(self) -> None:
        """Derruba as pontes num fio, com prazo (DESLIGA o mic em cada controle). Idempotente."""
        self._parar.set()
        self._registro.novidade.set()
        gerenciador = self._gerenciador
        thread = self._thread
        self._thread = None
        canais = list(self._canais_do_cabo)
        try:
            await asyncio.wait_for(
                asyncio.to_thread(self._derrubar, gerenciador, thread, canais),
                PRAZO_DA_PARADA_S,
            )
        except (TimeoutError, asyncio.TimeoutError):
            logger.warning("bt_mic_parada_passou_do_prazo", prazo_s=PRAZO_DA_PARADA_S)
        self._gerenciador = None
        self._backend = None
        self._laco = None
        self._varredor = self._varredor_injetado
        with contextlib.suppress(Exception):
            self._desinstalar_o_gancho_da_procura()
        self._registro.limpar()
        self._declarados_antes = frozenset()
        self._negados_antes = frozenset()
        logger.info("bt_mic_subsystem_parado")

    def _derrubar(
        self, gerenciador: Any, thread: threading.Thread | None, canais: list[str]
    ) -> None:
        if gerenciador is not None:
            with contextlib.suppress(Exception):
                gerenciador.parar()
        if thread is not None:
            with contextlib.suppress(Exception):
                thread.join(ESPERA_DA_VOLTA_S)
        for uniq in canais:
            self._fechar_o_canal_do_cabo(uniq)

    def _desinstalar_o_gancho_da_procura(self) -> None:
        """Devolve o pedidor anterior — o subsystem parado não atende ninguém."""
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            registrar_numerador_de_assento,
            registrar_ouvinte_do_microfone,
        )
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            registrar_dizedor_do_no_ar,
            registrar_pedidor_de_canal,
        )

        registrar_pedidor_de_canal(self._pedidor_anterior)
        self._pedidor_anterior = None
        dizedor, esquecedor, leitor = self._dizedor_anterior or (None, None, None)
        registrar_dizedor_do_no_ar(dizedor, esquecedor, leitor)
        self._dizedor_anterior = None
        registrar_numerador_de_assento(self._numerador_anterior)
        self._numerador_anterior = None
        registrar_ouvinte_do_microfone(self._ouvinte_anterior)
        self._ouvinte_anterior = None


    def _passos_da_volta(self) -> Any:
        """O isolador de passo do laço do daemon, sobre o store dele: um dono só."""
        if self._passos is None:
            from hefesto_dualsense4unix.daemon.lifecycle import _PassosDoLaco
            from hefesto_dualsense4unix.daemon.state_store import StateStore

            self._passos = _PassosDoLaco(self._store if self._store is not None else StateStore())
        return self._passos

    def _reerguer_os_canais(self) -> None:
        """O canal de pé que o servidor perdeu volta, com o alimentador e a voz juntos."""
        from hefesto_dualsense4unix.integrations import canal_do_microfone

        for uniq in canal_do_microfone.reerguer_o_que_sumiu():
            RELOGIO.marcar(uniq, MICROFONE)
            logger.info("bt_mic_canal_reerguido", uniq=uniq)
        for uniq in canal_do_microfone.acertar_o_padrao_da_voz():
            logger.info("bt_mic_padrao_acompanha_a_voz", uniq=uniq)

    def _reconciliar_as_pontes(self, gerenciador: Any, nos: Any) -> None:
        gerenciador.reconciliar(self.alvos(nos))
        for uniq in getattr(gerenciador, "pontes", None) or ():
            RELOGIO.marcar(uniq, MICROFONE)

    def _volta(self, gerenciador: Any) -> None:
        """Uma volta, cada passo com o seu isolamento: o que falha não cala os seguintes.

        Sem a lista dos nós, os passos que a recebem ficam de fora: a lista vazia faria esquecer
        e fechar todo controle.
        """
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            nos_dualsense_bluetooth,
        )

        passos = self._passos_da_volta()
        nos = None
        with passos.isolado("bt_mic.nos"):
            nos = nos_dualsense_bluetooth()
        da_volta: tuple[tuple[str, Callable[..., object], bool], ...] = (
            ("esquecer", self._esquecer_quem_saiu_da_mesa, True),
            ("desmarcados", self._soltar_os_que_o_usuario_desmarcou, False),
            ("canais", self._reerguer_os_canais, False),
            ("cabo", self._reconciliar_o_cabo, True),
            ("pontes", partial(self._reconciliar_as_pontes, gerenciador), True),
            ("espera", self._refazer_quem_esperava_o_canal, False),
            ("palavra", self._aplicar_a_palavra_do_usuario, False),
            ("orfaos", self._varrer_os_orfaos, True),
            ("canais_velhos", self._renomear_os_canais_velhos, False),
            ("fonte_padrao", self._devolver_a_fonte_padrao, False),
        )
        for nome, passo, recebe_os_nos in da_volta:
            if recebe_os_nos and nos is None:
                continue
            with passos.isolado(f"bt_mic.{nome}"):
                passo(nos) if recebe_os_nos else passo()

    def _loop(self) -> None:
        gerenciador = self._gerenciador
        if gerenciador is None:
            return
        while not self._parar.is_set():
            self._volta(gerenciador)
            if self._dormir(gerenciador):
                return

    def _ouvir_as_fontes(self) -> None:
        """O ouvinte: a fonte de um controle nasceu ou sumiu no servidor, e a volta acorda.

        Os nós nossos não contam: o canal que a própria volta ergue não a acorda de novo, a não
        ser que uma eleição o espere.
        """
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            fontes_de_captura_agora,
            ha_quem_espere_o_canal,
        )
        from hefesto_dualsense4unix.integrations.fontes_de_captura import sem_os_nos_nossos
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        tipos = ("sources",)
        marca = RETRATO.marca(tipos)
        vistas: frozenset[str] | None = None
        while not self._parar.is_set():
            nova = RETRATO.esperar(marca, RECONCILIA_S, tipos)
            if nova == marca:
                continue
            marca = nova
            agora = frozenset(sem_os_nos_nossos(fontes_de_captura_agora()))
            if agora != vistas or ha_quem_espere_o_canal():
                vistas = agora
                self._registro.novidade.set()

    def acordar_a_volta(self, _por_quem: str = "") -> None:
        """Pede a volta AGORA, sem esperar o relógio. Nunca levanta."""
        self._registro.novidade.set()

    def _dormir(self, gerenciador: Any) -> bool:
        """Dorme até a próxima varredura — ou até alguém PEDIR um canal."""
        if self._registro.novidade.wait(_ate_a_proxima_varredura()):
            self._registro.novidade.clear()
        return self._parar.is_set() or gerenciador.dormir(0.0)

    def _esquecer_quem_saiu_da_mesa(self, nos: list[Any]) -> None:
        """Um pedido vale enquanto o controle está NA MESA, e não mais."""
        do_radio = frozenset(
            (norm_mac(str(getattr(no, "uniq", ""))) or "") for no in nos
        ) - {""}
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            esquecer_a_espera_de_quem_saiu,
        )

        presentes = do_radio | self.uniqs_na_mesa()
        self._registro.esquecer_ausentes(presentes)
        esquecer_a_espera_de_quem_saiu(presentes)


    def _reconciliar_o_cabo(self, nos: list[Any]) -> None:
        """O canal com nome de controle para TODO controle que está no FIO.

        A decisão de 02/10/2026 (OS-NOS-DE-SOM-SEM-O-ENDERECO-NO-NOME-01):
        um microfone por controle, sempre, nos dois transportes. O rádio já
        erguia a ponte de todo controle (``alvos``); o cabo só erguia o canal
        de quem o pedia pelo botão. Agora todo DualSense conectado pelo fio
        ganha o «Microfone do Controle N»; o pedido continua valendo para quem
        ainda não está na mesa, e a recusa do usuário continua tirando o canal.
        """
        do_radio = frozenset(
            (norm_mac(str(getattr(no, "uniq", ""))) or "") for no in nos
        ) - {""}
        querem = (
            (self._registro.abertos() | self.uniqs_na_mesa()) - do_radio
        ) - uniqs_negados(self._config)
        for uniq in list(self._canais_do_cabo):
            if uniq not in querem:
                self._fechar_o_canal_do_cabo(uniq)
        faltam = sorted(u for u in querem if u not in self._canais_do_cabo)
        if faltam:
            self._abrir_os_canais_do_cabo(faltam)

    def _abrir_os_canais_do_cabo(self, uniqs: list[str]) -> None:
        """Ergue o canal de cada `uniq` da lista, alimentado pelo nó ALSA dele.

        Com o stop posto, nenhum canal nasce; o que termina de nascer depois
        dele fecha no mesmo passo, porque o stop já fechou a lista daquele
        instante e não volta a olhar.
        """
        if self._parar.is_set():
            return
        from hefesto_dualsense4unix.integrations import canal_do_microfone
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            descricao_do_microfone,
            pactl_mudo,
        )
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            casamento_usb_agora,
            fontes_de_captura_agora,
        )

        if pactl_mudo():
            logger.debug("bt_mic_canal_do_cabo_espera_o_pactl", uniqs=uniqs)
            return
        from hefesto_dualsense4unix.integrations.fontes_de_captura import (
            escolher_fonte,
            sem_os_nos_nossos,
        )

        do_cabo = sem_os_nos_nossos(fontes_de_captura_agora())
        if not do_cabo:
            return
        na_mesa = sorted(self.uniqs_na_mesa() | set(uniqs))
        usb = casamento_usb_agora(na_mesa)
        ja_no_ar = set(canal_do_microfone.de_pe().values())
        for uniq in uniqs:
            if self._parar.is_set():
                return
            if canal_do_microfone.nome_do_canal(uniq) in ja_no_ar:
                logger.debug("bt_mic_canal_do_cabo_ja_tem_dono", uniq=uniq)
                continue
            fonte = escolher_fonte(do_cabo, uniq, na_mesa, usb)
            if not fonte:
                continue
            canal = canal_do_microfone.abrir(
                uniq, descricao_do_microfone(uniq), fonte=fonte,
                eleger=self._eleger_a_fonte_do_cabo,
            )
            if canal is None:
                logger.warning("bt_mic_canal_do_cabo_nao_subiu", uniq=uniq)
                continue
            self._canais_do_cabo[uniq] = canal.nome
            if self._parar.is_set():
                self._fechar_o_canal_do_cabo(uniq)
                return
            logger.info("bt_mic_canal_do_cabo_no_ar", uniq=uniq, source=canal.nome)
            RELOGIO.marcar(uniq, MICROFONE)

    def _eleger_a_fonte_do_cabo(self, uniq: str) -> str | None:
        """A fonte do kernel deste controle AGORA, pela eleição que abriu o canal do cabo.

        O canal a pergunta de novo quando a fonte pedida some (a placa trocou de perfil e de
        nome): a lista sem os nós nossos, a mesa de agora e o casamento USB. ``None`` = nenhuma
        fonte é deste controle, e o canal fica sem cabo em vez de ler outra.
        """
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            casamento_usb_agora,
            fontes_de_captura_agora,
        )
        from hefesto_dualsense4unix.integrations.fontes_de_captura import (
            escolher_fonte,
            sem_os_nos_nossos,
        )

        do_cabo = sem_os_nos_nossos(fontes_de_captura_agora())
        if not do_cabo:
            return None
        na_mesa = sorted(self.uniqs_na_mesa() | {uniq})
        return escolher_fonte(do_cabo, uniq, na_mesa, casamento_usb_agora(na_mesa))

    def _refazer_quem_esperava_o_canal(self) -> None:
        """O canal chegou: a eleição que esperava por ele se refaz, pelo nascimento de sempre."""
        laco = self._laco
        if laco is None or self._daemon is None:
            return
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            consumir_quem_achou_o_canal,
        )

        acharam = consumir_quem_achou_o_canal()
        if not acharam:
            return
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
            agendar_o_nascimento_do_microfone,
        )

        for uniq in acharam:
            logger.info("bt_mic_a_eleicao_se_refaz", uniq=uniq)
            with contextlib.suppress(RuntimeError):
                laco.call_soon_threadsafe(
                    partial(agendar_o_nascimento_do_microfone, self._daemon, uniq=uniq)
                )

    def _fechar_o_canal_do_cabo(self, uniq: str) -> None:
        """Derruba o canal deste `uniq` PELO DONO dele, e esquece a posse."""
        self._canais_do_cabo.pop(uniq, None)
        try:
            from hefesto_dualsense4unix.integrations import canal_do_microfone

            canal_do_microfone.fechar(uniq)
        except Exception:  # pragma: no cover
            logger.warning("bt_mic_canal_do_cabo_nao_fechou", uniq=uniq, exc_info=True)
            return
        logger.info("bt_mic_canal_do_cabo_fora", uniq=uniq)

    def _soltar_os_que_o_usuario_desmarcou(self) -> None:
        """O interruptor do card vence o botão do controle, e por isso a BORDA."""
        agora = uniqs_pedidos(self._config)
        negados = uniqs_negados(self._config)
        for uniq in negados - self._negados_antes:
            self._registro.soltar(uniq)
        self._declarados_antes = agora
        self._negados_antes = negados


    def _varrer_os_orfaos(self, nos: list[Any]) -> list[str]:
        """Entrega ao varredor quem QUER canal agora e o que está de pé aqui."""
        varredor = self._varredor
        if varredor is None:
            return []
        do_radio = frozenset((norm_mac(str(getattr(no, "uniq", ""))) or "") for no in nos)
        querem = (
            uniqs_pedidos(self._config)
            | self._registro.abertos()
            | (do_radio - {""})
        ) - uniqs_negados(self._config)
        return list(varredor.varrer(querem=querem, de_pe=self._nomes_de_pe()))


    def _renomear_os_canais_velhos(self) -> list[str]:
        """Os «Microfone do Controle N» passam a dizer o assento de AGORA."""
        from hefesto_dualsense4unix.integrations import canal_do_microfone
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            descricao_do_microfone,
        )

        renomeados: list[str] = []
        das_pontes: set[str] = set()
        gerenciador = self._gerenciador
        try:
            pontes = gerenciador.pontes if gerenciador is not None else None
        except Exception:  # pragma: no cover
            logger.debug("bt_mic_pontes_ilegiveis", exc_info=True)
            pontes = None
        if isinstance(pontes, dict):
            for ponte in pontes.values():
                renomear = getattr(ponte, "renomear_a_source", None)
                if not callable(renomear):
                    continue
                try:
                    mexeu = bool(renomear())
                except Exception:  # pragma: no cover
                    logger.debug("bt_mic_ponte_nao_renomeou", exc_info=True)
                    continue
                proprio = (
                    norm_mac(str(getattr(ponte, "uniq_do_canal_proprio", "") or "")) or ""
                )
                if proprio:
                    das_pontes.add(proprio)
                if mexeu and proprio:
                    renomeados.append(proprio)
        for uniq in sorted(set(canal_do_microfone.de_pe()) - das_pontes):
            try:
                antes = canal_do_microfone.canal_de_pe(uniq)
                no_ar = getattr(antes, "descricao", "")  # (noqa-acento)
                no_ar = str(no_ar or "")
                depois = canal_do_microfone.renomear(uniq, descricao_do_microfone(uniq))
            except Exception:  # pragma: no cover
                logger.debug("bt_mic_canal_do_cabo_nao_renomeou", uniq=uniq, exc_info=True)
                continue
            if depois is None:
                logger.warning("bt_mic_canal_sumiu_ao_renomear", uniq=uniq)
                self._canais_do_cabo.pop(uniq, None)
                continue
            agora = getattr(depois, "descricao", "")  # (noqa-acento)
            if str(agora or "") != no_ar:
                renomeados.append(uniq)
        return [u for u in renomeados if u]

    def _nomes_de_pe(self) -> frozenset[str]:
        """Os nós que ESTE processo segura agora — nunca são órfãos."""
        from hefesto_dualsense4unix.integrations import canal_do_microfone

        nomes = set(canal_do_microfone.de_pe().values()) | set(self._canais_do_cabo.values())
        gerenciador = self._gerenciador
        try:
            pontes = gerenciador.pontes if gerenciador is not None else None
        except Exception:
            logger.debug("bt_mic_pontes_ilegiveis", exc_info=True)
            pontes = None
        if isinstance(pontes, dict):
            for ponte in pontes.values():
                nome = getattr(ponte, "nome_source", None)
                if isinstance(nome, str) and nome:
                    nomes.add(nome)
        return frozenset(nomes)


    def _eleitor_da_sessao(self) -> Any:
        """O `EleitorDeMicrofone` DESTA sessão do daemon — ou `None`."""
        daemon = self._daemon
        if daemon is None:
            return None
        try:
            from hefesto_dualsense4unix.daemon.subsystems.hotkey import _eleitor

            return _eleitor(daemon)
        except Exception:
            logger.debug("bt_mic_eleitor_da_sessao_ilegivel", exc_info=True)
            return None

    def _devolver_a_fonte_padrao(
        self, *, ler: Any = None, eleitor: Any = None
    ) -> HerancaDoNoMorto | None:
        """Fecha o buraco que o nó MORTO deixa na fonte padrão do sistema.

        O gatilho é a MORTE, e não o relógio: compara os nomes que este
        processo segurava no fim da volta anterior com os de agora. Sem óbito
        não há pergunta, e o `pactl` não é chamado — um laço que interrogasse o
        servidor a cada cinco segundos pagaria o preço de um defeito que só
        existe no instante em que o nó cai.

        **A ESCOLHA NÃO É DAQUI.** Quem escolhe é o eleitor da sessão
        (`EleitorDeMicrofone.passar_o_padrao`), a mesma pergunta do botão do
        microfone: quem está no ar, depois a captura da máquina que não é
        controle nenhum (`outra_captura_elegivel`, que nunca devolve um
        `.monitor`), e sem as duas o padrão fica. Este método não digita nome de
        alvo nenhum — é o que impede um caminho nosso de terminar num monitor.

        **A PERGUNTA VAI AO LAÇO** (A-VOLTA-DO-MICROFONE-NAO-ELEGE-CONTROLE-01,
        29/09/2026). Este método roda no fio do `bt_mic`, e a ordem de quem está
        no ar é do `MicrofonesNoAr`, que só o laço do daemon toca e não tem
        lock. O fio classifica a herança (pura) e entrega o resto pela ponte
        fio→laço da casa (`call_soon_threadsafe`); até 29/09 ele chamava a
        volta à máquina direto e pulava quem estava no ar. E a porta abre
        também com o `canal_de_controle` (o herdeiro calado que o WirePlumber
        escolhe): antes a recusa só abria com monitor, fantasma ou vazio, e o canal
        de um calado herdava o padrão sem a pergunta ser feita.

        **E QUANDO NÃO HÁ PARA ONDE VOLTAR, a recusa vai para o diário.** Foi o
        caso medido: o único microfone do usuário é o do DualSense, e
        com o controle fora da mesa e ninguém mais no ar não sobra captura com
        porta usável que não seja controle. Aí nada é escrito, e o que fica no
        journal é o NOME do nó que herdou a eleição — porque uma denúncia sem o
        nome obriga a próxima pessoa a remedir o que já foi medido.

        Devolve o veredicto (`None` quando não houve óbito), para a régua.
        """
        de_pe = self._nomes_de_pe()
        antes = self._de_pe_antes
        self._de_pe_antes = de_pe
        morreram = antes - de_pe
        if not morreram:
            return None
        heranca = a_heranca_do_no_morto(fonte_padrao_crua(ler), morreram=morreram)
        if not heranca.aberto:
            logger.debug(
                "bt_mic_heranca_sem_buraco",
                buraco=heranca.buraco,
                eleito=heranca.eleito,
                morreram=sorted(morreram),
            )
            return heranca
        laco = self._laco
        if laco is None or laco.is_closed():
            logger.warning(
                "bt_mic_heranca_sem_laco",
                buraco=heranca.buraco,
                eleito=heranca.eleito,
                morreram=sorted(morreram),
                motivo=heranca.motivo,
            )
            return heranca
        try:
            laco.call_soon_threadsafe(self._agendar_a_heranca, heranca, morreram, eleitor)
        except RuntimeError as exc:
            logger.warning("bt_mic_heranca_nao_agendada", err=str(exc))
        return heranca

    def _agendar_a_heranca(
        self, heranca: HerancaDoNoMorto, morreram: frozenset[str], eleitor: Any
    ) -> None:
        """No LAÇO: põe a herança numa tarefa própria, guardada até terminar."""
        tarefa = asyncio.get_running_loop().create_task(
            self._herdar_no_laco(heranca, morreram, eleitor),
            name="bt_mic_heranca_do_no_morto",
        )
        self._herancas_em_voo.add(tarefa)
        tarefa.add_done_callback(self._herancas_em_voo.discard)

    async def _herdar_no_laco(
        self, heranca: HerancaDoNoMorto, morreram: frozenset[str], eleitor: Any
    ) -> None:
        """No LAÇO: pergunta ao dono para onde vai o padrão, e anota o desfecho."""
        daemon = self._daemon
        dono = eleitor if eleitor is not None else self._eleitor_da_sessao()
        if daemon is None or dono is None:
            logger.warning(
                "bt_mic_heranca_sem_eleitor",
                buraco=heranca.buraco,
                eleito=heranca.eleito,
                morreram=sorted(morreram),
                motivo=heranca.motivo,
            )
            return
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
            passar_o_padrao_do_no_morto,
        )

        resultado: Any = None
        try:
            resultado = await passar_o_padrao_do_no_morto(
                daemon,
                dono,
                heranca.eleito,
                herdeiro_e_de_controle=heranca.buraco == BURACO_CANAL_DE_CONTROLE,
            )
        except Exception:
            logger.warning("bt_mic_heranca_devolucao_falhou", exc_info=True)
            resultado = False
        if resultado is None:
            logger.debug(
                "bt_mic_heranca_sem_buraco",
                buraco=heranca.buraco,
                eleito=heranca.eleito,
                morreram=sorted(morreram),
            )
            return
        logger.warning(
            "bt_mic_heranca_do_no_morto",
            buraco=heranca.buraco,
            eleito=heranca.eleito,
            morreram=sorted(morreram),
            motivo=heranca.motivo,
            curado=bool(getattr(resultado, "ok", False)),
            alvo=getattr(resultado, "alvo", None),
            recusa=getattr(resultado, "motivo", ""),
        )


class VarredorDeCanaisOrfaos:
    """Derruba o `module-pipe-source` desta casa que ficou no servidor sem dono."""

    def __init__(
        self,
        *,
        listar: Any = None,
        alguem_escreve: Any = None,
        descarregar: Any = None,
        mudo: Any = None,
    ) -> None:
        self._listar = listar
        self._alguem_escreve = alguem_escreve
        self._descarregar = descarregar
        self._mudo = mudo
        self._suspeitos: dict[str, str] = {}

    def varrer(self, *, querem: frozenset[str], de_pe: frozenset[str]) -> list[str]:
        """Uma varredura. Devolve os NOMES dos módulos derrubados agora."""
        from hefesto_dualsense4unix.integrations import dualsense_bt_audio as bt
        from hefesto_dualsense4unix.integrations.fontes_de_captura import (
            identidade_e_do_controle,
            identidade_no_nome,
        )

        mudo = self._mudo or bt.pactl_mudo
        if mudo():
            return []
        listar = self._listar or bt.modulos_de_captura_da_casa
        modulos = listar()
        if modulos is None:
            return []
        alguem_escreve = self._alguem_escreve or bt.alguem_escreve_no_fifo
        sem_dono: dict[str, str] = {}
        for modulo in modulos:
            nome = str(getattr(modulo, "nome", ""))
            module_id = str(getattr(modulo, "module_id", ""))
            if not nome or not module_id or nome in de_pe:
                continue
            identidade = identidade_no_nome(nome)
            if any(
                identidade_e_do_controle(identidade, uniq, forma_velha=False)
                for uniq in querem
            ):
                continue
            if alguem_escreve(str(getattr(modulo, "fifo", ""))) is not False:
                continue
            sem_dono[module_id] = nome
        descarregar = self._descarregar or bt.descarregar_modulo
        derrubados: list[str] = []
        for module_id, nome in sorted(sem_dono.items()):
            if self._suspeitos.get(module_id) != nome:
                logger.info("bt_mic_canal_orfao_suspeito", source=nome, module_id=module_id)
                continue
            if descarregar(module_id):
                logger.warning("bt_mic_canal_orfao_removido", source=nome, module_id=module_id)
                derrubados.append(module_id)
        self._suspeitos = {k: v for k, v in sem_dono.items() if k not in derrubados}
        return [sem_dono[k] for k in derrubados]


__all__ = [
    "BURACO_FANTASMA",
    "BURACO_MONITOR",
    "BURACO_NAO_SEI",
    "BURACO_NENHUM",
    "BURACO_VAZIO",
    "PEDIDOS",
    "RECONCILIA_S",
    "BtMicSubsystem",
    "HerancaDoNoMorto",
    "RegistroDePedidosDeCanal",
    "VarredorDeCanaisOrfaos",
    "a_heranca_do_no_morto",
    "fonte_padrao_crua",
    "uniqs_declarados",
    "uniqs_negados",
    "uniqs_pedidos",
    "uniqs_recusados",
]
