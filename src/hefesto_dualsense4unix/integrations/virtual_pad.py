from __future__ import annotations

import queue
import threading
import time
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable

logger = get_logger(__name__)

UHID_BIND_TIMEOUT_S = 0.5

CAMINHO_DUALSENSE = "dualsense"
CAMINHO_XBOX = "xbox"
CAMINHOS: tuple[str, ...] = (CAMINHO_DUALSENSE, CAMINHO_XBOX)

MASCARA_DO_CANAL_COMUM = "xbox"

MOTIVO_MODO_XBOX_ESCOLHIDO = "modo_xbox_escolhido"

MOTIVO_SEM_CANAL_PROPRIO = "sem_canal_proprio"

LINHA_DA_PRO_NO_UINPUT = (
    "o modo Nintendo Pro vai ao jogo pelo uinput: os botões, os analógicos e a vibração, "
    "sem o giroscópio e as luzes de jogador, porque o Proton só dá hidraw ao DualSense e ao "
    "DualShock 4"
)


def o_jogo_ve_a_pro(caminho: object, mascaras: object) -> bool:
    if isinstance(mascaras, str) or not isinstance(mascaras, (list, tuple, set, frozenset)):
        return False
    return any(
        isinstance(m, str) and mascara_no_jogo(caminho, m) == "nintendo" for m in mascaras
    )


def normalizar_caminho(valor: object) -> str | None:
    if isinstance(valor, str):
        limpo = valor.strip().lower()
        if limpo in CAMINHOS:
            return limpo
    return None


MODO_NINTENDO = "nintendo"
MODOS: tuple[str, ...] = (CAMINHO_DUALSENSE, CAMINHO_XBOX, MODO_NINTENDO)

_CAMINHO_DO_MODO: dict[str, str | None] = {
    CAMINHO_DUALSENSE: CAMINHO_DUALSENSE,
    CAMINHO_XBOX: CAMINHO_XBOX,
    MODO_NINTENDO: None,
}


def normalizar_modo(valor: object) -> str | None:
    if isinstance(valor, str):
        limpo = valor.strip().lower()
        if limpo in MODOS:
            return limpo
    return None


def par_do_modo(modo: str) -> tuple[str | None, str]:
    return _CAMINHO_DO_MODO[modo], modo


def modo_do_par(caminho: object, mascara: object) -> str:
    if not isinstance(mascara, str) or mascara not in MODOS:
        mascara = CAMINHO_DUALSENSE
    return mascara_no_jogo(caminho, mascara)


def par_da_secao_do_gamepad(caminho: object, mascara: object) -> tuple[str | None, str]:
    escolhido = normalizar_caminho(caminho)
    return par_do_modo(modo_do_par(escolhido, normalizar_modo(mascara) or escolhido))


def caminho_resolvido(caminho: object, mascara: object) -> str:
    escolhido = normalizar_caminho(caminho)
    if escolhido is not None:
        return escolhido
    return CAMINHO_DUALSENSE if mascara == "dualsense" else CAMINHO_XBOX


def quer_uhid(caminho: object, mascara: object) -> bool:
    return mascara == "dualsense" and caminho_resolvido(caminho, mascara) == CAMINHO_DUALSENSE


def mascara_no_jogo(caminho: object, mascara: str, *, sem_canal: bool = False) -> str:
    if normalizar_caminho(caminho) == CAMINHO_XBOX:
        return MASCARA_DO_CANAL_COMUM
    if sem_canal and quer_uhid(caminho, mascara):
        return MASCARA_DO_CANAL_COMUM
    return mascara


def motivo_da_troca(caminho: object, mascara: str, *, sem_canal: bool = False) -> str | None:
    if mascara_no_jogo(caminho, mascara) != mascara:
        return MOTIVO_MODO_XBOX_ESCOLHIDO
    if mascara_no_jogo(caminho, mascara, sem_canal=sem_canal) != mascara:
        return MOTIVO_SEM_CANAL_PROPRIO
    return None


def caminho_do_vpad(vpad: object) -> str | None:
    escolhido = normalizar_caminho(getattr(vpad, "caminho", None))
    if escolhido is not None:
        return escolhido
    if getattr(vpad, "backend", None) == "uhid":
        return CAMINHO_DUALSENSE
    return None


def motivo_da_degradacao(vpad: object) -> str | None:
    mascara = getattr(vpad, "flavor", None)
    if mascara != "dualsense" or getattr(vpad, "backend", None) != "uinput":
        return None
    if caminho_resolvido(caminho_do_vpad(vpad), mascara) == CAMINHO_XBOX:
        return None
    motivo = getattr(vpad, "fallback_motivo", None)
    return motivo if isinstance(motivo, str) and motivo else "sem_uhid"


def _pendurar_o_caminho(pad: object, caminho: str) -> None:
    try:
        pad.caminho = caminho  # type: ignore[attr-defined]
    except (AttributeError, TypeError):
        logger.debug("vpad_sem_lugar_para_o_caminho", caminho=caminho)


def _vestir_o_aparelho(
    pad: object, aparelho: str, *, mascara: str, player: int, motivo: str | None = None
) -> None:
    vestir = getattr(pad, "vestir", None)
    if not callable(vestir):
        logger.debug("vpad_sem_como_vestir", aparelho=aparelho, player=player)
        return
    vestir(aparelho)
    try:
        pad.troca_motivo = motivo  # type: ignore[attr-defined]
    except (AttributeError, TypeError):
        logger.debug("vpad_sem_lugar_para_o_motivo", motivo=motivo, player=player)
    logger.info("vpad_vestido_pelo_modo", mascara=mascara, no_jogo=aparelho,
                player=player, motivo=motivo)


def _o_pad_nasceu(pad: object, caminho: str, identity: str | None) -> None:
    _pendurar_o_caminho(pad, caminho)
    if identity:
        from hefesto_dualsense4unix.integrations.uhid_gamepad import o_pad_do_aparelho_nasceu

        lugar = getattr(pad, "player", None)
        o_pad_do_aparelho_nasceu(identity, lugar if isinstance(lugar, int) else None)


@runtime_checkable
class VirtualPad(Protocol):
    @property
    def flavor(self) -> str:
        ...

    @property
    def backend(self) -> str:
        ...

    @property
    def ff_supported(self) -> bool:
        ...

    @property
    def ff_play_count(self) -> int:
        ...

    @property
    def ff_nao_nulo_count(self) -> int:
        ...

    @property
    def ff_maior_pedido(self) -> tuple[int, int]:
        ...

    @property
    def ff_descartado_count(self) -> int:
        ...

    @property
    def ff_last_sent(self) -> tuple[int, int]:
        ...

    def start(self) -> bool: ...

    def stop(self) -> None: ...

    def is_active(self) -> bool: ...

    def forward_analog(
        self, *, lx: int, ly: int, rx: int, ry: int, l2: int, r2: int
    ) -> None: ...

    def forward_buttons(self, pressed: frozenset[str]) -> None: ...

    def pump_ff(self) -> None: ...

    @property
    def eixos_no_jogo(self) -> tuple[int, int, int, int] | None:
        ...


def make_virtual_pad(
    flavor: str | None,
    *,
    identity: str | None = None,
    rumble_sink: Callable[[int, int], None] | None = None,
    trigger_sink: Callable[[str, bytes], None] | None = None,
    lightbar_sink: Callable[[int, int, int], None] | None = None,
    player_led_sink: Callable[[tuple[bool, bool, bool, bool, bool]], None]
    | None = None,
    session_end_sink: Callable[[], None] | None = None,
    player: int = 1,
    allow_uhid: bool = True,
    calibration_0x05: bytes | None = None,
    caminho: str | None = None,
    mic_led_sink: Callable[[int | None], bool | None] | None = None,
    mic_mute_sink: Callable[[bool], bool | None] | None = None,
    roupa: int | None = None,
) -> VirtualPad | None:
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import mascara_efetiva
    from hefesto_dualsense4unix.integrations.uhid_gamepad import soltar_os_herdados_do_jogador
    from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad

    key = mascara_efetiva(identity, flavor)
    resolvido = caminho_resolvido(caminho, key)
    motivo: str | None = None
    if not quer_uhid(caminho, key):
        pass
    elif allow_uhid:
        uhid, motivo = _try_uhid(
            key,
            rumble_sink=rumble_sink,
            trigger_sink=trigger_sink,
            lightbar_sink=lightbar_sink,
            player_led_sink=player_led_sink,
            session_end_sink=session_end_sink,
            player=player,
            identity=identity,
            calibration_0x05=calibration_0x05,
            mic_led_sink=mic_led_sink,
            mic_mute_sink=mic_mute_sink,
            roupa=roupa,
        )
        if uhid is not None:
            _o_pad_nasceu(uhid, resolvido, identity)
            return uhid
    else:
        motivo = "uhid_vetado_pelo_chamador"
        logger.info("vpad_uhid_vetado_pelo_chamador_usando_uinput", player=player)
    soltar_os_herdados_do_jogador(player)
    pad = UinputGamepad.for_flavor(key, rumble_sink=rumble_sink)
    sem_canal = motivo is not None
    aparelho = mascara_no_jogo(caminho, key, sem_canal=sem_canal)
    if aparelho != key:
        _vestir_o_aparelho(
            pad, aparelho, mascara=key, player=player,
            motivo=motivo_da_troca(caminho, key, sem_canal=sem_canal),
        )
    if motivo is not None:
        pad.fallback_motivo = motivo
    pad.identidade = identity
    if not pad.start():
        return None
    _o_pad_nasceu(pad, resolvido, identity)
    return pad


UHID_BIND_TIMEOUT_DO_BOOT_S = 10.0
JANELA_DO_BOOT_S = 300.0
_paciencia_do_boot = {"gasta": False}


def segundos_desde_o_boot() -> float | None:
    relogio = getattr(time, "CLOCK_BOOTTIME", None)
    return None if relogio is None else time.clock_gettime(relogio)


def prazo_do_bind() -> tuple[float, bool]:
    if _paciencia_do_boot["gasta"]:
        return UHID_BIND_TIMEOUT_S, False
    subiu_ha = segundos_desde_o_boot()
    if subiu_ha is None or subiu_ha >= JANELA_DO_BOOT_S:
        return UHID_BIND_TIMEOUT_S, False
    return UHID_BIND_TIMEOUT_DO_BOOT_S, True


def _try_uhid(
    flavor: str,
    *,
    rumble_sink: Callable[[int, int], None] | None,
    trigger_sink: Callable[[str, bytes], None] | None = None,
    lightbar_sink: Callable[[int, int, int], None] | None = None,
    player_led_sink: Callable[[tuple[bool, bool, bool, bool, bool]], None]
    | None = None,
    session_end_sink: Callable[[], None] | None = None,
    player: int,
    identity: str | None = None,
    calibration_0x05: bytes | None = None,
    mic_led_sink: Callable[[int | None], bool | None] | None = None,
    mic_mute_sink: Callable[[bool], bool | None] | None = None,
    roupa: int | None = None,
) -> tuple[VirtualPad | None, str | None]:
    from hefesto_dualsense4unix.integrations.uhid_blueprint import canonical_blueprint
    from hefesto_dualsense4unix.integrations.uhid_gamepad import (
        UHID_NODE,
        UhidDualSense,
        uhid_available,
    )

    if flavor != "dualsense":
        return None, None
    if not uhid_available():
        logger.info("vpad_uhid_indisponivel_usando_uinput", node=UHID_NODE, player=player)
        return None, "uhid_indisponivel"
    pad = UhidDualSense.for_flavor(
        flavor,
        rumble_sink=rumble_sink,
        trigger_sink=trigger_sink,
        lightbar_sink=lightbar_sink,
        player_led_sink=player_led_sink,
        session_end_sink=session_end_sink,
        player=player,
        blueprint=canonical_blueprint(),
        calibration_0x05=calibration_0x05,
        mic_led_sink=mic_led_sink,
        mic_mute_sink=mic_mute_sink,
        roupa=roupa,
    )
    if pad is None:  # pragma: no cover
        return None, "uhid_indisponivel"
    pad.identity = identity
    if not pad.start():
        logger.warning("vpad_uhid_start_falhou_usando_uinput", player=player)
        return None, "uhid_start_falhou"
    prazo, do_boot = prazo_do_bind()
    inicio = time.monotonic()
    if not pad.wait_for_bind(prazo):
        if do_boot:
            _paciencia_do_boot["gasta"] = True
        logger.warning(
            "vpad_uhid_bind_falhou_usando_uinput",
            player=player, prazo_s=prazo, do_boot=do_boot,
        )
        pad.stop()
        return None, "uhid_bind_falhou"
    logger.info(
        "vpad_uhid_ativo", player=player, name=pad.name, mac=pad.mac,
        bind_ms=round((time.monotonic() - inicio) * 1000.0, 1), do_boot=do_boot,
    )
    return pad, None


class PedidoDePad:
    def __init__(self, fio: FioDeNascimento) -> None:
        self._fio = fio
        self._feito = threading.Event()
        self._trava = threading.Lock()
        self._descartado = False
        self.pad: VirtualPad | None = None
        self.ms: float | None = None

    @property
    def pronto(self) -> bool:
        return self._feito.is_set()

    @property
    def descartado(self) -> bool:
        return self._descartado

    def esperar(self, prazo_s: float | None = None) -> bool:
        return self._feito.wait(prazo_s)

    def _entregar(self, pad: VirtualPad | None, ms: float) -> None:
        with self._trava:
            self.ms = ms
            sobra = pad if self._descartado else None
            if sobra is None:
                self.pad = pad
            self._feito.set()
        if sobra is not None:
            self._fio.parar_o_pad(sobra)

    def descartar(self) -> None:
        with self._trava:
            if self._descartado:
                return
            self._descartado = True
            sobra, self.pad = self.pad, None
        if sobra is not None:
            self._fio.parar_o_pad(sobra)


def com_a_calibracao_lida(kwargs: dict[str, Any]) -> dict[str, Any]:
    calibracao = kwargs.get("calibration_0x05")
    if not callable(calibracao):
        return kwargs
    return {**kwargs, "calibration_0x05": calibracao()}


class FioDeNascimento:
    def __init__(self) -> None:
        self._fila: queue.Queue[tuple[str, Any, Any]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._trava = threading.Lock()
        self._fechado = False

    def pedir(self, flavor: str | None, **kwargs: Any) -> PedidoDePad:
        pedido = PedidoDePad(self)
        self._por("nascer", pedido, (flavor, kwargs))
        return pedido

    def parar_o_pad(self, pad: object) -> None:
        self._por("parar", pad, None)

    def parar(self) -> None:
        with self._trava:
            self._fechado = True
            thread, self._thread = self._thread, None
        if thread is not None:
            self._fila.put(("fim", None, None))

    def _por(self, tipo: str, alvo: Any, kwargs: Any) -> None:
        with self._trava:
            fechado = self._fechado
            if not fechado:
                self._fila.put((tipo, alvo, kwargs))
                if self._thread is None:
                    self._thread = threading.Thread(
                        target=self._rodar, name="hefesto-nascimento-do-pad", daemon=True
                    )
                    self._thread.start()
        if not fechado:
            return
        if tipo == "parar":
            self._parar_agora(alvo)
        else:
            alvo._entregar(None, 0.0)

    @staticmethod
    def _parar_agora(pad: Any) -> None:
        try:
            pad.stop()
        except Exception as exc:
            logger.warning("vpad_descartado_nao_parou", err=str(exc))

    def _rodar(self) -> None:
        while True:
            tipo, alvo, argumentos = self._fila.get()
            if tipo == "fim":
                return
            if tipo == "parar":
                self._parar_agora(alvo)
                continue
            if alvo.descartado:
                alvo._entregar(None, 0.0)
                continue
            inicio = time.monotonic()
            pad: VirtualPad | None = None
            flavor, kwargs = argumentos
            try:
                pad = make_virtual_pad(flavor, **com_a_calibracao_lida(kwargs))
            except Exception as exc:
                logger.warning("vpad_nascimento_falhou", err=str(exc))
            alvo._entregar(pad, (time.monotonic() - inicio) * 1000.0)


def o_fio_de_nascimento(daemon: object) -> FioDeNascimento | None:
    fio = getattr(daemon, "_fio_de_nascimento", None)
    return fio if isinstance(fio, FioDeNascimento) else None


def o_aparelho_mudou(vpad: object, caminho: object, mascara: str) -> bool:
    vestido = getattr(vpad, "mascara_no_jogo", None)
    if not isinstance(vestido, str) or not vestido:
        return False
    sem_canal = motivo_da_degradacao(vpad) is not None
    return vestido != mascara_no_jogo(caminho, mascara, sem_canal=sem_canal)


def a_roupa_mudou(vpad: object, roupa: object) -> bool:
    from hefesto_dualsense4unix.core.numeros_da_sony import roupa_normalizada

    if getattr(vpad, "backend", None) != "uhid":
        return False
    vestida = getattr(vpad, "product", None)
    if not isinstance(vestida, int) or isinstance(vestida, bool):
        return False
    return vestida != roupa_normalizada(roupa)


__all__ = [
    "CAMINHOS",
    "CAMINHO_DUALSENSE",
    "CAMINHO_XBOX",
    "JANELA_DO_BOOT_S",
    "LINHA_DA_PRO_NO_UINPUT",
    "MASCARA_DO_CANAL_COMUM",
    "MODOS",
    "MODO_NINTENDO",
    "MOTIVO_MODO_XBOX_ESCOLHIDO",
    "MOTIVO_SEM_CANAL_PROPRIO",
    "UHID_BIND_TIMEOUT_DO_BOOT_S",
    "UHID_BIND_TIMEOUT_S",
    "FioDeNascimento",
    "PedidoDePad",
    "VirtualPad",
    "a_roupa_mudou",
    "caminho_do_vpad",
    "caminho_resolvido",
    "make_virtual_pad",
    "mascara_no_jogo",
    "modo_do_par",
    "motivo_da_degradacao",
    "motivo_da_troca",
    "normalizar_caminho",
    "normalizar_modo",
    "o_aparelho_mudou",
    "o_fio_de_nascimento",
    "o_jogo_ve_a_pro",
    "par_do_modo",
    "prazo_do_bind",
    "quer_uhid",
    "segundos_desde_o_boot",
]
