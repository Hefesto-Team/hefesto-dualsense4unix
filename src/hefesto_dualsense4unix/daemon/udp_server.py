"""UDP server compatível com o protocolo UDP (V2 5.10, ADR-003, V3-1)."""
from __future__ import annotations

import asyncio
import contextlib
import json
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.core.controller import IController, OutputSpec
from hefesto_dualsense4unix.core.jogadores_na_mesa import JOGADORES_NA_MESA
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.core.trigger_effects import bloco_do_efeito, build_from_name
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 6969
MAX_DATAGRAM_BYTES = 4096

RATE_GLOBAL = 2000
RATE_PER_IP = 1000
SUPPORTED_VERSION = 1
MAX_INSTRUCOES_POR_DATAGRAMA = 32
INDICES_DE_JOGADOR = range(JOGADORES_NA_MESA)

UDP_TRIGGER_SIDES = {1: "left", 2: "right"}

UDP_INSTRUCTION_TYPES: dict[int, str] = {
    1: "TriggerUpdate",
    2: "RGBUpdate",
    3: "PlayerLED",
    4: "TriggerThreshold",
    5: "MicLED",
    7: "ResetToUserSettings",
}

UDP_TRIGGER_MODES: dict[int, str] = {
    0: "Off",
    13: "Resistance",
    14: "Bow",
    15: "Galloping",
    16: "SemiAutoGun",
    17: "AutoGun",
    18: "Machine",
    20: "Off",
    21: "Feedback",
    22: "Weapon",
    23: "Vibration",
    24: "SlopeFeedback",
    25: "MultiPositionFeedback",
    26: "MultiPositionVibration",
}

UDP_TRIGGER_MODE_CUSTOM_VALUE = 12

UDP_CANNED_TRIGGER_MODES: dict[int, str] = {
    1: "GameCube",
    2: "VerySoft",
    3: "Soft",
    4: "Hard",
    5: "VeryHard",
    6: "Hardest",
    7: "Rigid",
    8: "VibrateTrigger",
    9: "Choppy",
    10: "Medium",
    11: "VibrateTriggerPulse",
    19: "VibrateTrigger10Hz",
}

UDP_APROXIMACAO_DOS_PRONTOS: dict[int, tuple[str, tuple[int, ...]]] = {
    1: ("Weapon", (7, 8, 200)),
    2: ("Resistance", (0, 1)),
    3: ("Resistance", (0, 2)),
    4: ("Resistance", (0, 5)),
    5: ("Resistance", (0, 7)),
    6: ("Resistance", (0, 8)),
    7: ("Rigid", (0, 255)),
    8: ("Vibration", (0, 4, 40)),
    9: ("Vibration", (0, 3, 15)),
    10: ("Resistance", (0, 4)),
    11: ("Vibration", (0, 5, 6)),
    19: ("Vibration", (0, 4, 10)),
}

CONTADOR_DO_PRONTO_APROXIMADO = "udp.trigger.aproximado"

UDP_CUSTOM_VALUE_MODES: dict[int, int] = {
    0: 0x00,
    1: 0x01,
    2: 0x01 | 0x20,
    3: 0x01 | 0x04,
    4: 0x01 | 0x20 | 0x04,
    5: 0x02,
    6: 0x02 | 0x20,
    7: 0x02 | 0x04,
    8: 0x02 | 0x20 | 0x04,
}

UDP_MIC_LED_MODES: dict[int, bool] = {0: True, 1: True, 2: False}
UDP_MIC_LED_PULSE = 1


def resolve_instruction_type(raw: object) -> str | None:
    """Nome canônico da instrução a partir de `type`. `None` = irreconhecível."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, str):
        return raw
    if isinstance(raw, int):
        return UDP_INSTRUCTION_TYPES.get(raw)
    return None


def resolve_numbered_trigger_mode(
    raw_mode: object, rest: list[Any]
) -> tuple[str, list[Any]]:
    """Traduz `(TriggerMode do protocolo UDP dos mods, params)` para `(preset do Hefesto, params)`.

    Os doze modos prontos do protocolo UDP dos mods (curvas fechadas, sem parâmetro) não têm tabela
    de bytes utilizável sob licença: cada um vira o preset mais próximo de
    `UDP_APROXIMACAO_DOS_PRONTOS`, e os parâmetros do mod, se vierem, saem.
    """
    ordinal = int(raw_mode)  # type: ignore[call-overload]
    if ordinal == UDP_TRIGGER_MODE_CUSTOM_VALUE:
        if not rest:
            raise ValueError(
                "TriggerUpdate CustomTriggerValue precisa do modo + forcas"
            )
        hid = UDP_CUSTOM_VALUE_MODES.get(int(rest[0]))
        if hid is None:
            raise ValueError(
                f"TriggerUpdate CustomTriggerValueMode {int(rest[0])} sem "
                "equivalente no Hefesto (variantes VibrateResistance/VibratePulse)"
            )
        forcas = [int(v) for v in rest[1:8]]
        forcas += [0] * (7 - len(forcas))
        return "Custom", [hid, *forcas]
    preset = UDP_TRIGGER_MODES.get(ordinal)
    if preset is not None:
        return preset, list(rest)
    aproximado = UDP_APROXIMACAO_DOS_PRONTOS.get(ordinal)
    if aproximado is not None:
        return aproximado[0], list(aproximado[1])
    raise ValueError(f"TriggerUpdate modo UDP desconhecido: {ordinal}")


def parse_side(raw: object) -> str | None:
    """Traduz o lado do gatilho nos dois dialetos aceitos. `None` = inválido."""
    if isinstance(raw, str):
        texto = raw.strip().lower()
        if texto in ("left", "right"):
            return texto
        if texto.isdigit():
            return UDP_TRIGGER_SIDES.get(int(texto))
        return None
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return UDP_TRIGGER_SIDES.get(raw)
    return None


def parse_side_and_value(
    params: list[Any], *, kind: str
) -> tuple[str, int, int | None]:
    """Extrai `(lado, valor, índice)` dos dois layouts que chegam na 6969."""
    if len(params) < 2:
        raise ValueError(f"{kind} precisa [side, value]")
    if len(params) >= 3:
        lado = parse_side(params[1])
        if lado is not None:
            return lado, int(params[2]), _como_indice(params[0])
    lado = parse_side(params[0])
    if lado is None:
        raise ValueError(f"{kind} side invalido: {params[0]!r}")
    return lado, int(params[1]), None


def _como_indice(raw: object) -> int | None:
    """`controllerIndex` como inteiro, ou `None` quando não for um."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
        return None
    try:
        return int(raw)
    except ValueError:
        return None


class _IndiceSemJogadorError(Exception):
    """O `controllerIndex` do mod pede um jogador que não está na mesa."""

    def __init__(self, indice: int | None) -> None:
        super().__init__(f"índice {indice} sem jogador na mesa")
        self.indice = indice


class RateLimiter:
    """Dois limites sobrepostos: global + per-IP (V3-1)."""

    def __init__(
        self,
        rate_global: int = RATE_GLOBAL,
        rate_per_ip: int = RATE_PER_IP,
    ) -> None:
        self.rate_global = rate_global
        self.rate_per_ip = rate_per_ip
        self.global_window: deque[float] = deque(maxlen=rate_global)
        self.per_ip: dict[str, deque[float]] = {}
        self._last_sweep: float = 0.0

    def _sweep(self, now: float) -> None:
        if now - self._last_sweep < 1.0:
            return
        cutoff = now - 1.0
        self.per_ip = {
            ip: wnd
            for ip, wnd in self.per_ip.items()
            if wnd and wnd[-1] >= cutoff
        }
        self._last_sweep = now

    def allow(self, ip: str, *, now: float | None = None) -> bool:
        t = now if now is not None else time.monotonic()
        cutoff = t - 1.0
        self._sweep(t)

        while self.global_window and self.global_window[0] < cutoff:
            self.global_window.popleft()
        if len(self.global_window) >= self.rate_global:
            return False

        ip_window = self.per_ip.setdefault(ip, deque(maxlen=self.rate_per_ip))
        while ip_window and ip_window[0] < cutoff:
            ip_window.popleft()
        if len(ip_window) >= self.rate_per_ip:
            return False

        self.global_window.append(t)
        ip_window.append(t)
        return True


class UdpProtocol(asyncio.DatagramProtocol):
    def __init__(self, handler: UdpHandler) -> None:
        self.handler = handler
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.handler.handle_datagram(data, addr)


@dataclass
class UdpHandler:
    controller: IController
    store: StateStore
    rate_limiter: RateLimiter = field(default_factory=RateLimiter)
    jogadores: Callable[[], Mapping[str, int]] | None = None
    warn_limit_once_per_sec: float = 1.0
    _last_warn_at: float = 0.0
    _gatilhos_pintados: dict[tuple[str, str], bytes] = field(default_factory=dict)
    _indices_avisados: set[tuple[str, int | None]] = field(default_factory=set)

    def handle_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        ip = addr[0]
        now = time.monotonic()
        if not self.rate_limiter.allow(ip, now=now):
            self.store.bump("udp.rate_limited")
            if now - self._last_warn_at >= self.warn_limit_once_per_sec:
                logger.warning("udp_rate_limited", ip=ip)
                self._last_warn_at = now
            return
        self.store.bump("udp.accepted")

        if len(data) > MAX_DATAGRAM_BYTES:
            self.store.bump("udp.oversize")
            logger.warning("udp_oversize", size=len(data), ip=ip)
            return

        try:
            payload = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.store.bump("udp.parse_error")
            logger.warning("udp_parse_error", err=str(exc), ip=ip)
            return

        if not isinstance(payload, dict):
            self.store.bump("udp.parse_error")
            return

        if "version" not in payload:
            self.store.bump("udp.envelope_numerado")
        version = payload.get("version", SUPPORTED_VERSION)
        if version != SUPPORTED_VERSION:
            self.store.bump("udp.unsupported_version")
            logger.warning("udp_unsupported_version", version=version, ip=ip)
            return

        instructions = payload.get("instructions", [])
        if not isinstance(instructions, list):
            self.store.bump("udp.invalid_instructions")
            return

        if len(instructions) > MAX_INSTRUCOES_POR_DATAGRAMA:
            self.store.bump("udp.instrucoes_demais")
            logger.warning(
                "udp_instrucoes_demais",
                recebidas=len(instructions),
                aplicadas=MAX_INSTRUCOES_POR_DATAGRAMA,
                ip=ip,
            )
        for instr in instructions[:MAX_INSTRUCOES_POR_DATAGRAMA]:
            self._dispatch_instruction(instr, ip=ip)

    def _dispatch_instruction(self, instr: dict[str, Any], *, ip: str) -> None:
        if not isinstance(instr, dict):
            self.store.bump("udp.invalid_instruction")
            return
        raw_kind = instr.get("type")
        params = instr.get("parameters", [])
        if not isinstance(params, list):
            self.store.bump("udp.invalid_instruction")
            return
        kind = resolve_instruction_type(raw_kind)
        if kind is None:
            if isinstance(raw_kind, int):
                self.store.bump("udp.unknown_instruction")
                logger.warning("udp_unknown_instruction", kind=raw_kind, ip=ip)
            else:
                self.store.bump("udp.invalid_instruction")
            return

        try:
            if kind == "TriggerUpdate":
                self._do_trigger_update(params)
            elif kind == "RGBUpdate":
                self._do_rgb_update(params)
            elif kind == "PlayerLED":
                self._do_player_led(params)
            elif kind == "MicLED":
                self._do_mic_led(params)
            elif kind == "TriggerThreshold":
                self._do_trigger_threshold(params)
            elif kind == "ResetToUserSettings":
                self._do_reset(params)
            else:
                self.store.bump("udp.unknown_instruction")
                logger.warning("udp_unknown_instruction", kind=kind, ip=ip)
                return
            self.store.bump(f"udp.applied.{kind}")
        except _IndiceSemJogadorError as exc:
            self.store.bump("udp.indice_sem_jogador")
            indice = exc.indice if exc.indice in INDICES_DE_JOGADOR else None
            if (kind, indice) not in self._indices_avisados:
                self._indices_avisados.add((kind, indice))
                logger.warning("udp_indice_sem_jogador", kind=kind, index=indice, ip=ip)
        except Exception as exc:
            self.store.bump(f"udp.error.{kind}")
            logger.warning("udp_instruction_error", kind=kind, err=str(exc), ip=ip)

    def _do_trigger_update(self, params: list[Any]) -> None:
        """Aceita o dialeto do Hefesto e o layout canônico do protocolo UDP dos mods."""
        if len(params) < 2:
            raise ValueError("TriggerUpdate precisa [side, mode, ...]")
        if isinstance(params[1], str):
            side_raw, mode_raw, *rest = params
            side = parse_side(side_raw)
            if side is None:
                raise ValueError(f"TriggerUpdate side invalido: {side_raw!r}")
            mode_name: str = mode_raw
            destinos = self._destinos()
            aproximado = False
        else:
            if len(params) < 3:
                raise ValueError("TriggerUpdate (protocolo UDP dos mods) precisa [idx, side, mode, ...]")
            destinos = self._destinos(_como_indice(params[0]))
            side = parse_side(params[1])
            if side is None:
                raise ValueError(f"TriggerUpdate side invalido: {params[1]!r}")
            mode_name, rest = resolve_numbered_trigger_mode(params[2], params[3:])
            aproximado = _como_indice(params[2]) in UDP_APROXIMACAO_DOS_PRONTOS
        rest_ints = [int(v) for v in rest]
        bloco = bloco_do_efeito(build_from_name(mode_name, rest_ints))
        self._pintar_como_jogo(side, bloco, destinos)
        if aproximado:
            self.store.bump(CONTADOR_DO_PRONTO_APROXIMADO)

    def _pintar_como_jogo(self, side: str, bloco: bytes, destinos: list[str]) -> None:
        """Grava o bloco na camada do JOGO de cada destino, nunca no desejo da pessoa.

        Quem manda pelo protocolo UDP dos mods é o mod do jogo: o perfil de cada controle fica
        intacto embaixo, o gesto da pessoa vence até o mod repintar, e o
        `ResetToUserSettings` solta só o que foi pintado aqui.
        """
        escrever = getattr(self.controller, "set_game_trigger_for", None)
        if not callable(escrever) or not destinos:
            raise ValueError("TriggerUpdate sem controle de destino")
        for uniq in destinos:
            if escrever(uniq, side, bloco):
                self._gatilhos_pintados[(uniq, side)] = bloco

    def _destinos(self, indice: int | None = None) -> list[str]:
        """Os MACs que uma instrução do protocolo UDP dos mods alcança.

        Sem índice (o dialeto do Hefesto), o destino do seletor de saída. Com
        índice (o layout canônico do protocolo UDP dos mods), só o jogador que o mod pediu.
        """
        if indice is not None:
            uniq = self._uniq_do_indice(indice)
            if uniq is not None:
                return [uniq]
        destinos_de = getattr(self.controller, "uniqs_do_destino", None)
        return list(destinos_de()) if callable(destinos_de) else []

    def _numeros(self) -> dict[str, int] | None:
        """`{MAC: número do jogador}` da mesa de agora, ou `None` sem endereço por MAC."""
        if self.jogadores is not None:
            return {norm_mac(mac) or mac: int(n) for mac, n in self.jogadores().items()}
        descrever = getattr(self.controller, "describe_controllers", None)
        if not callable(descrever):
            return None
        return {
            str(item["uniq"]): int(item["index"]) + 1
            for item in descrever()
            if item.get("connected") and item.get("uniq") and item.get("index") is not None
        }

    def _uniq_do_indice(self, indice: int | None) -> str | None:
        """O MAC do jogador `indice + 1` (índice 0 é o jogador 1, até o 3, o jogador 4).

        `None` quando a mesa não tem endereço por MAC e tem um controle só: o
        backend sem MAC, ou o DualSense cujo MAC não resolveu (por cabo sem
        serial), que o co-op deixa fora da fila. O índice 0 é ele, pela rota sem
        endereço. Índice sem jogador na mesa levanta `_IndiceSemJogadorError`.
        """
        if indice is None:
            raise ValueError("controllerIndex não é um inteiro")
        numeros = self._numeros()
        if not numeros:
            if indice == 0 and (numeros is None or self._controle_na_mesa()):
                return None
            raise _IndiceSemJogadorError(indice)
        for uniq, numero in numeros.items():
            if numero == indice + 1:
                return uniq
        raise _IndiceSemJogadorError(indice)

    def _controle_na_mesa(self) -> bool:
        conectado = getattr(self.controller, "is_connected", None)
        return bool(conectado()) if callable(conectado) else False

    def _escrever_saida(
        self,
        indice: int | None,
        spec: OutputSpec,
        *,
        kind: str,
        sem_endereco: Callable[[], None],
    ) -> None:
        """Escreve `spec` SÓ no controle do jogador `indice`, por `apply_output_for`.

        Com o backend que tem `apply_output_for_em_futuro`, a luz vai à fila do controle e o
        datagrama volta sem esperar a escrita: a palavra que chega depois conta o erro em
        ``udp.error.<kind>``. O-PEDIDO-DE-LUZ-DO-UDP-E-DA-EXTENSAO-NAO-ESCREVE-NO-FIO-DO-LACO-01.
        """
        uniq = self._uniq_do_indice(indice)
        if uniq is None:
            sem_endereco()
            return
        em_futuro = getattr(self.controller, "apply_output_for_em_futuro", None)
        if not callable(em_futuro):
            resultado = self.controller.apply_output_for(uniq, spec)
            if resultado in ("falhou", "sem_alvo"):
                raise ValueError(f"{kind} não chegou ao controle do índice {indice}: {resultado}")
            return
        futuro = em_futuro(uniq, spec)
        if futuro.done():
            resultado = futuro.result()
            if resultado in ("falhou", "sem_alvo"):
                raise ValueError(f"{kind} não chegou ao controle do índice {indice}: {resultado}")
            return

        def _quando_sair(feito: Any) -> None:
            try:
                palavra = feito.result()
            except Exception as exc:
                palavra = f"falhou ({exc})"
            if palavra in ("falhou", "sem_alvo") or str(palavra).startswith("falhou"):
                self.store.bump(f"udp.error.{kind}")
                logger.warning(
                    "udp_instruction_error",
                    kind=kind,
                    err=f"{kind} não chegou ao controle do índice {indice}: {palavra}",
                )

        futuro.add_done_callback(_quando_sair)

    def _do_rgb_update(self, params: list[Any]) -> None:
        if len(params) < 4:
            raise ValueError("RGBUpdate precisa [idx, r, g, b]")
        idx, r, g, b = params[:4]
        cor = (
            max(0, min(255, int(r))),
            max(0, min(255, int(g))),
            max(0, min(255, int(b))),
        )
        self._escrever_saida(
            _como_indice(idx),
            OutputSpec(led=cor),
            kind="RGBUpdate",
            sem_endereco=lambda: self.controller.set_led(cor),
        )

    def _do_player_led(self, params: list[Any]) -> None:
        """Aceita `[idx, bitmask]` (Hefesto) e `[idx, b1..b5]` (protocolo UDP dos mods canônico)."""
        if len(params) >= 6:
            acesos = [bool(v) for v in params[1:6]]
            mask = sum(1 << i for i, aceso in enumerate(acesos) if aceso)
        elif len(params) >= 2:
            mask = int(params[1])
            if not 0 <= mask <= 0b11111:
                raise ValueError("PlayerLED bitmask fora de 0-31")
        else:
            raise ValueError("PlayerLED precisa [idx, bitmask] ou [idx, b1..b5]")
        bits: tuple[bool, bool, bool, bool, bool] = (
            bool(mask & 0b00001),
            bool(mask & 0b00010),
            bool(mask & 0b00100),
            bool(mask & 0b01000),
            bool(mask & 0b10000),
        )
        self._escrever_saida(
            _como_indice(params[0]),
            OutputSpec(player_leds=bits),
            kind="PlayerLED",
            sem_endereco=lambda: self.controller.set_player_leds(bits),
        )
        self.store.bump("udp.player_led")

    def _do_mic_led(self, params: list[Any]) -> None:
        """Aceita `[state]` (Hefesto) e `[idx, MicLEDMode]` (protocolo UDP dos mods canônico)."""
        if not params:
            raise ValueError("MicLED precisa [state]")
        indice: int | None = None
        if len(params) >= 2:
            indice = _como_indice(params[0])
            modo = int(params[1])
            if modo not in UDP_MIC_LED_MODES:
                raise ValueError(f"MicLED modo UDP desconhecido: {modo}")
            state = UDP_MIC_LED_MODES[modo]
            if modo == UDP_MIC_LED_PULSE:
                self.store.bump("udp.mic_led.pulse_degradado")
                logger.warning("udp_mic_led_pulse_degradado")
        else:
            state = bool(params[0])
        if len(params) >= 2:
            self._escrever_saida(
                indice,
                OutputSpec(mic_led=state),
                kind="MicLED",
                sem_endereco=lambda: self.controller.set_mic_led(state),
            )
        else:
            self.controller.set_mic_led(state)
        self.store.bump(f"udp.mic_led.{int(state)}")

    def _do_trigger_threshold(self, params: list[Any]) -> None:
        """Deadzone do gatilho analógico — o que a instrução significa no protocolo UDP dos mods.

        `TriggerThreshold` NÃO é um efeito háptico: no protocolo UDP dos mods é um corte no
        valor ANALÓGICO que o gatilho entrega ao gamepad EMULADO
        (`L2_Analog >= threshold ? L2_Analog : 0`, sem reescala). Não existe
        campo de limiar no report de saída do DualSense — o hardware não tem
        onde honrá-la —, então o único ponto fiel é a fronteira
        controle-físico → pad virtual, exatamente onde o protocolo UDP dos mods a aplica.

        O limiar é guardado por MAC, em cada destino, e o pad de cada jogador
        (o do P1 e os do co-op) corta o seu, por `gamepad.cortar_pelo_limiar`.

        Consequência que o autor do mod precisa saber: com a emulação de
        gamepad DESLIGADA (Modo Nativo, jogo lendo o controle direto) não há
        pad virtual e o limiar fica guardado sem efeito. O log `info` abaixo é
        o que torna isso auditável em vez de silencioso.
        """
        side, bruto, indice = parse_side_and_value(params, kind="TriggerThreshold")
        value = max(0, min(255, bruto))
        destinos = self._destinos(indice)
        if not destinos:
            raise ValueError("TriggerThreshold sem controle de destino")
        for uniq in destinos:
            self.store.set_udp_trigger_threshold(uniq, side, value)
        self.store.bump(f"udp.trigger_threshold.{side}")
        logger.info("udp_trigger_threshold", side=side, value=value, controles=len(destinos))

    def _do_reset(self, params: list[Any] | None = None) -> None:
        """`ResetToUserSettings` do protocolo UDP dos mods: solta o gatilho que o protocolo UDP dos mods pintou, e o perfil volta.

        Com índice (`[idx]`, o layout do protocolo UDP dos mods), só o jogador pedido; sem
        parâmetro, todos. Só a camada que o protocolo UDP dos mods pintou, em cada MAC: a luz e a
        sessão do pad virtual do jogo não são tocadas. O limiar dos gatilhos
        do(s) controle(s) também sai.
        """
        soltar = getattr(self.controller, "soltar_o_gatilho_do_jogo_for", None)
        if params:
            uniq = self._uniq_do_indice(_como_indice(params[0]))
            alvo = None if uniq is None else {uniq}
        else:
            alvo = None
        pintados = [
            item for item in self._gatilhos_pintados.items()
            if alvo is None or item[0][0] in alvo
        ]
        for chave, _bloco in pintados:
            del self._gatilhos_pintados[chave]
        if callable(soltar):
            for (uniq, side), bloco in pintados:
                soltar(uniq, side, bloco)
        if alvo is None:
            self.store.clear_udp_trigger_thresholds()
        else:
            for uniq in alvo:
                for side in ("left", "right"):
                    self.store.set_udp_trigger_threshold(uniq, side, 0)
        self.store.bump("udp.reset_parcial")
        logger.info(
            "udp_reset_to_user_settings_parcial",
            restaurado="gatilhos, deadzone",
            nao_restaurado="cor, player-LED, mic",
            gatilhos_soltos=len(pintados),
        )


@dataclass
class UdpServer:
    controller: IController
    store: StateStore
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    rate_limiter: RateLimiter | None = None
    jogadores: Callable[[], Mapping[str, int]] | None = None
    _transport: asyncio.DatagramTransport | None = None

    async def start(self) -> None:
        rate = self.rate_limiter or RateLimiter()
        handler = UdpHandler(
            controller=self.controller,
            store=self.store,
            rate_limiter=rate,
            jogadores=self.jogadores,
        )
        loop = asyncio.get_running_loop()
        self._transport, _ = await loop.create_datagram_endpoint(
            lambda: UdpProtocol(handler),
            local_addr=(self.host, self.port),
        )
        logger.info("udp_server_listening", host=self.host, port=self.port)

    async def stop(self) -> None:
        if self._transport is not None:
            with contextlib.suppress(Exception):
                self._transport.close()
            self._transport = None


__all__ = [
    "CONTADOR_DO_PRONTO_APROXIMADO",
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "UDP_APROXIMACAO_DOS_PRONTOS",
    "UDP_CANNED_TRIGGER_MODES",
    "UDP_CUSTOM_VALUE_MODES",
    "UDP_INSTRUCTION_TYPES",
    "UDP_MIC_LED_MODES",
    "UDP_TRIGGER_MODES",
    "UDP_TRIGGER_SIDES",
    "MAX_DATAGRAM_BYTES",
    "MAX_INSTRUCOES_POR_DATAGRAMA",
    "RATE_GLOBAL",
    "RATE_PER_IP",
    "SUPPORTED_VERSION",
    "RateLimiter",
    "UdpHandler",
    "UdpServer",
    "parse_side",
    "parse_side_and_value",
    "resolve_numbered_trigger_mode",
    "resolve_instruction_type",
]
