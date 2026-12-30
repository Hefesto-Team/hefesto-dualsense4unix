from __future__ import annotations

import asyncio
import contextlib
import os
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.relogio_da_conexao import MICROFONE, RELOGIO
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.subsystems.alto_falante import (
    ESPERA_DO_NUMERO_S,
    OLHAR_O_NUMERO_S,
)
from hefesto_dualsense4unix.daemon.subsystems.base import numero_do_assento_na_mesa
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.prazo import no_prazo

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
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
        falta_do_recuo_do_pactl,
    )

    falta = falta_do_recuo_do_pactl()
    return min(RECONCILIA_S, falta) if falta > 0 else RECONCILIA_S


class RegistroDePedidosDeCanal:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._abertos: set[str] = set()
        self._no_ar: dict[str, bool] = {}
        self.novidade = threading.Event()

    def pedir(self, uniq: str) -> bool:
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
        chave = norm_mac(str(uniq)) or ""
        with self._lock:
            saiu = self._no_ar.pop(chave, None) is not None
        if saiu:
            logger.info("bt_mic_palavra_do_usuario_esquecida", uniq=chave)
            self.novidade.set()
        return saiu

    def no_ar(self) -> dict[str, bool]:
        with self._lock:
            return dict(self._no_ar)

    def soltar(self, uniq: str) -> bool:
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
    buraco: str
    eleito: str | None
    motivo: str

    @property
    def aberto(self) -> bool:
        return self.buraco in (
            BURACO_MONITOR,
            BURACO_FANTASMA,
            BURACO_VAZIO,
            BURACO_CANAL_DE_CONTROLE,
        )


def a_heranca_do_no_morto(
    bruto: str | None, *, morreram: frozenset[str]
) -> HerancaDoNoMorto:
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
    from hefesto_dualsense4unix.integrations.fontes_de_captura import (
        MARCADORES_DUALSENSE,
        identidade_no_nome,
    )

    baixa = nome.lower()
    return bool(identidade_no_nome(nome)) or any(m in baixa for m in MARCADORES_DUALSENSE)


def fonte_padrao_crua(rodar: Any = None) -> str | None:
    if rodar is not None:
        try:
            resposta = rodar()
        except Exception:
            logger.debug("bt_mic_fonte_padrao_dublada_falhou", exc_info=True)
            return None
        return resposta if resposta is None or isinstance(resposta, str) else None
    from hefesto_dualsense4unix.integrations import retrato_do_som
    from hefesto_dualsense4unix.integrations.porta_do_som import rodar_o_comando_do_som

    do_retrato = retrato_do_som.responder(["pactl", "get-default-source"])
    if do_retrato is not None:
        return do_retrato.strip() if isinstance(do_retrato, str) else None
    try:
        proc = rodar_o_comando_do_som(["pactl", "get-default-source"], prazo=_TIMEOUT_DO_PACTL_S)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc is None or proc.returncode != 0:
        return None
    return (proc.stdout or "").strip()


class BtMicSubsystem:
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
        self._sem_numero_ate: dict[str, float] = {}
        self._de_pe_antes: frozenset[str] = frozenset()
        self._motivo = ""
        self._laco: asyncio.AbstractEventLoop | None = None
        self._herancas_em_voo: set[asyncio.Task[None]] = set()

    _mudo_pedido = False
    _fio_do_mudo: threading.Thread | None = None

    @property
    def motivo(self) -> str:
        return self._motivo


    def is_enabled(self, config: DaemonConfig) -> bool:
        del config
        return True

    def alvos(self, nos: list[Any]) -> list[Any]:
        nos = self._os_que_o_driver_deixa(nos)
        negados = uniqs_negados(self._config)
        return [
            no
            for no in nos
            if (chave := norm_mac(str(getattr(no, "uniq", ""))) or "")
            and chave not in negados
        ]

    def _os_que_o_driver_deixa(self, nos: list[Any]) -> list[Any]:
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
        return self._registro.pedir(uniq)

    def no_ar(self, uniq: str, ligado: bool) -> bool:
        if ligado:
            self._registro.pedir(uniq)
        ok = self._registro.dizer_no_ar(uniq, ligado)
        if ok:
            self._aplicar_a_palavra_do_usuario()
        return ok

    def esquecer_a_palavra(self, uniq: str) -> bool:
        saiu = self._registro.esquecer_a_palavra(uniq)
        if saiu:
            self._aplicar_a_palavra_do_usuario()
        return saiu

    def palavra_no_ar(self, uniq: str) -> bool | None:
        chave = norm_mac(str(uniq)) or ""
        return self._registro.no_ar().get(chave)

    def _dizer_o_mudo_aos_canais(self) -> None:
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


    def _escrever_o_mudo_nos_canais(self) -> None:
        from hefesto_dualsense4unix.integrations import canal_do_microfone

        palavras = self._registro.no_ar()
        for uniq in list(canal_do_microfone.de_pe()):
            chave = norm_mac(str(uniq)) or ""
            with contextlib.suppress(Exception):
                canal_do_microfone.escrever_o_mudo(uniq, palavras.get(chave) is False)

    def _aplicar_a_palavra_do_usuario(self) -> None:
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
        return [item for item in self._controles_da_mesa() if item.get("connected")]

    def uniqs_na_mesa(self) -> frozenset[str]:
        vivos: set[str] = set()
        for item in self._conectados_da_mesa():
            chave = norm_mac(str(item.get("uniq") or "")) or ""
            if len(chave) == _UNIQ_HEX:
                vivos.add(chave)
        return frozenset(vivos)

    def numero_do_assento(self, uniq: str) -> int | None:
        return numero_do_assento_na_mesa(
            self._conectados_da_mesa(), uniq, daemon=self._daemon
        )

    async def start(self, ctx: DaemonContext) -> None:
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
        self._parar.set()
        self._registro.novidade.set()
        gerenciador = self._gerenciador
        thread = self._thread
        self._thread = None
        canais = list(self._canais_do_cabo)
        try:
            await no_prazo(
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
        if self._passos is None:
            from hefesto_dualsense4unix.daemon.lifecycle import _PassosDoLaco
            from hefesto_dualsense4unix.daemon.state_store import StateStore

            self._passos = _PassosDoLaco(self._store if self._store is not None else StateStore())
        return self._passos

    def _reerguer_os_canais(self) -> None:
        from hefesto_dualsense4unix.integrations import canal_do_microfone

        for uniq in canal_do_microfone.reerguer_o_que_sumiu():
            RELOGIO.marcar(uniq, MICROFONE)
            logger.info("bt_mic_canal_reerguido", uniq=uniq)
        for uniq in canal_do_microfone.acertar_o_padrao_da_voz():
            logger.info("bt_mic_padrao_acompanha_a_voz", uniq=uniq)

    def _espera_o_numero(self, uniq: str) -> bool:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import o_assento_ainda_vem

        chave = norm_mac(uniq) or ""
        if not o_assento_ainda_vem(uniq):
            self._sem_numero_ate.pop(chave, None)
            return False
        agora = time.monotonic()
        return agora < self._sem_numero_ate.setdefault(chave, agora + ESPERA_DO_NUMERO_S)

    def _ate_a_proxima_volta(self) -> float:
        agora = time.monotonic()
        esperam = any(t > agora for t in self._sem_numero_ate.values())
        return min(OLHAR_O_NUMERO_S if esperam else RECONCILIA_S, _ate_a_proxima_varredura())

    def _reconciliar_as_pontes(self, gerenciador: Any, nos: Any) -> None:
        de_pe = getattr(gerenciador, "pontes", None) or ()
        gerenciador.reconciliar([
            no for no in self.alvos(nos)
            if no.caminho in de_pe or not self._espera_o_numero(str(no.uniq))
        ])
        for uniq in getattr(gerenciador, "pontes", None) or ():
            RELOGIO.marcar(uniq, MICROFONE)

    def _volta(self, gerenciador: Any) -> None:
        from hefesto_dualsense4unix.integrations import microfone_filtrado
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
            ("conversas", microfone_filtrado.cuidar_das_conversas, False),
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
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            fontes_de_captura_agora,
            ha_quem_espere_o_canal,
        )
        from hefesto_dualsense4unix.integrations.fontes_de_captura import sem_os_nos_nossos
        from hefesto_dualsense4unix.integrations.microfone_filtrado import cuidar_das_conversas
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        tipos = ("sources",)
        todos = (*tipos, "source-outputs")
        marca, marca_de_todos = RETRATO.marca(tipos), RETRATO.marca(todos)
        vistas: frozenset[str] | None = None
        while not self._parar.is_set():
            nova_de_todos = RETRATO.esperar(marca_de_todos, RECONCILIA_S, todos)
            if nova_de_todos == marca_de_todos:
                continue
            marca_de_todos = nova_de_todos
            with self._passos_da_volta().isolado("bt_mic.conversas"):
                cuidar_das_conversas()
            nova = RETRATO.marca(tipos)
            if nova == marca:
                continue
            marca = nova
            agora = frozenset(sem_os_nos_nossos(fontes_de_captura_agora()))
            if agora != vistas or ha_quem_espere_o_canal():
                vistas = agora
                self._registro.novidade.set()

    def acordar_a_volta(self, _por_quem: str = "") -> None:
        self._registro.novidade.set()

    def _dormir(self, gerenciador: Any) -> bool:
        if self._registro.novidade.wait(self._ate_a_proxima_volta()):
            self._registro.novidade.clear()
        return self._parar.is_set() or gerenciador.dormir(0.0)

    def _esquecer_quem_saiu_da_mesa(self, nos: list[Any]) -> None:
        do_radio = frozenset(
            (norm_mac(str(getattr(no, "uniq", ""))) or "") for no in nos
        ) - {""}
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            esquecer_a_espera_de_quem_saiu,
        )

        presentes = do_radio | self.uniqs_na_mesa()
        self._sem_numero_ate = {u: t for u, t in self._sem_numero_ate.items() if u in presentes}
        self._registro.esquecer_ausentes(presentes)
        esquecer_a_espera_de_quem_saiu(presentes)


    def _reconciliar_o_cabo(self, nos: list[Any]) -> None:
        do_radio = frozenset(
            (norm_mac(str(getattr(no, "uniq", ""))) or "") for no in nos
        ) - {""}
        querem = (
            (self._registro.abertos() | self.uniqs_na_mesa()) - do_radio
        ) - uniqs_negados(self._config)
        for uniq in list(self._canais_do_cabo):
            if uniq not in querem:
                self._fechar_o_canal_do_cabo(uniq)
        faltam = sorted(
            u for u in querem if u not in self._canais_do_cabo and not self._espera_o_numero(u))
        if faltam:
            self._abrir_os_canais_do_cabo(faltam)

    def _abrir_os_canais_do_cabo(self, uniqs: list[str]) -> None:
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
        self._canais_do_cabo.pop(uniq, None)
        try:
            from hefesto_dualsense4unix.integrations import canal_do_microfone

            canal_do_microfone.fechar(uniq)
        except Exception:  # pragma: no cover
            logger.warning("bt_mic_canal_do_cabo_nao_fechou", uniq=uniq, exc_info=True)
            return
        logger.info("bt_mic_canal_do_cabo_fora", uniq=uniq)

    def _soltar_os_que_o_usuario_desmarcou(self) -> None:
        agora = uniqs_pedidos(self._config)
        negados = uniqs_negados(self._config)
        for uniq in negados - self._negados_antes:
            self._registro.soltar(uniq)
        self._declarados_antes = agora
        self._negados_antes = negados


    def _varrer_os_orfaos(self, nos: list[Any]) -> list[str]:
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


    @staticmethod
    def _alguem_ouve_o_canal(uniq: str) -> bool:
        from hefesto_dualsense4unix.integrations import canal_do_microfone
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import ESTADO_COM_OUVINTE
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        ler = getattr(canal_do_microfone.canal_de_pe(uniq), "estado", None)
        if not callable(ler):
            return False
        return RETRATO.chegou_alguem_em() is not None or (
            str(ler() or ESTADO_COM_OUVINTE).upper() == ESTADO_COM_OUVINTE)

    def _renomear_os_canais_velhos(self) -> list[str]:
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
                dela = str(getattr(ponte, "uniq_do_canal_proprio", "") or "")
                try:
                    mexeu = not self._alguem_ouve_o_canal(dela) and bool(renomear())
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
            if self._alguem_ouve_o_canal(uniq):
                continue
            try:
                antes = canal_do_microfone.canal_de_pe(uniq)
                no_ar = getattr(antes, "descricao", "")
                no_ar = str(no_ar or "")
                depois = canal_do_microfone.renomear(uniq, descricao_do_microfone(uniq))
            except Exception:  # pragma: no cover
                logger.debug("bt_mic_canal_do_cabo_nao_renomeou", uniq=uniq, exc_info=True)
                continue
            if depois is None:
                logger.warning("bt_mic_canal_sumiu_ao_renomear", uniq=uniq)
                self._canais_do_cabo.pop(uniq, None)
                continue
            agora = getattr(depois, "descricao", "")
            if str(agora or "") != no_ar:
                renomeados.append(uniq)
        return [u for u in renomeados if u]

    def _nomes_de_pe(self) -> frozenset[str]:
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
        tarefa = asyncio.get_running_loop().create_task(
            self._herdar_no_laco(heranca, morreram, eleitor),
            name="bt_mic_heranca_do_no_morto",
        )
        self._herancas_em_voo.add(tarefa)
        tarefa.add_done_callback(self._herancas_em_voo.discard)

    async def _herdar_no_laco(
        self, heranca: HerancaDoNoMorto, morreram: frozenset[str], eleitor: Any
    ) -> None:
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
