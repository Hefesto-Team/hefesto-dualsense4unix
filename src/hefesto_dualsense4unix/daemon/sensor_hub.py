from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ClassVar

from hefesto_dualsense4unix.core.roteador_de_movimento import orientar
from hefesto_dualsense4unix.daemon.passos_do_laco import PassosDoLaco
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class AmostraDoDsu:
    giro: tuple[float, float, float] = (0.0, 0.0, 0.0)
    aceleracao: tuple[float, float, float] = (0.0, 0.0, 0.0)
    carimbo_us: int | None = None
    epoca: int = 0
    toques: tuple[Any, ...] = ()
    com_movimento: bool = False
    com_toque: bool = False


class SensorHub:
    _DEMANDA_TTL_S: ClassVar[float] = 5.0
    _MANUTENCAO_INTERVALO_S: ClassVar[float] = 1.0
    _TIPOS: ClassVar[tuple[str, ...]] = ("motion", "touchpad", "gamepad")

    def __init__(
        self,
        *,
        motion_factory: Callable[[str, Any], Any] | None = None,
        touch_factory: Callable[[str, Any], Any] | None = None,
        gamepad_factory: Callable[[str, Any], Any] | None = None,
        descobrir_motion: Callable[[], dict[str, Any]] | None = None,
        descobrir_touch: Callable[[], dict[str, Any]] | None = None,
        descobrir_gamepad: Callable[[], dict[str, Any]] | None = None,
        relogio: Callable[[], float] | None = None,
        auto_manutencao: bool = True,
        ha_jogo: Callable[[], bool] | None = None,
        toque_proprio_do_jogo: Callable[[str], bool] | None = None,
        familia_do_no: Callable[[Any], str | None] | None = None,
    ) -> None:
        self._relogio = relogio or time.monotonic
        self._passos = PassosDoLaco(laco="sensor_hub")
        self._ha_jogo = ha_jogo
        self._toque_proprio_do_jogo = toque_proprio_do_jogo
        self._universo_do_toque: set[str] | None = None
        self._auto_manutencao = auto_manutencao
        self._motion_factory = motion_factory or self._motion_reader_real
        self._touch_factory = touch_factory or self._touch_reader_real
        self._gamepad_factory = gamepad_factory or self._gamepad_reader_real
        self._descobrir_motion = descobrir_motion or self._descobrir_motion_real
        self._descobrir_touch = descobrir_touch or self._descobrir_touch_real
        self._descobrir_gamepad = descobrir_gamepad or self._descobrir_gamepad_real
        self._familia_do_no = familia_do_no or self._familia_do_no_real
        self._familias_lidas: dict[str, tuple[float, str | None]] = {}

        self._lock = threading.RLock()
        self._demanda: dict[str, float] = {}
        self._demanda_da_tela: dict[str, float] = {}
        self._demanda_entradas: dict[str, float] = {}
        self._demanda_do_toque: dict[str, float] = {}
        self._demanda_dos_dedos: dict[str, float] = {}
        self._dedo_segurado: dict[str, float] = {}
        self._motion: dict[str, Any] = {}
        self._touch: dict[str, Any] = {}
        self._gamepad: dict[str, Any] = {}
        self._sem_node: set[tuple[str, str]] = set()
        self._desligados_procurados: set[str] = set()
        self._watch: Any = None
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._demanda_do_movimento: dict[str, float] = {}

    def _familia_do_leitor(self, motion: Any) -> str | None:
        familia = getattr(motion, "familia", None)
        return familia() if callable(familia) else None

    def familia_do_movimento(self, uniq: str, *, idade_aceita: float = 0.0) -> str | None:
        agora = self._relogio()
        lembrada = self._familias_lidas.get(uniq)
        if lembrada is not None and agora - lembrada[0] <= idade_aceita:
            return lembrada[1]
        nodes = self._chamar_descobridor(self._descobrir_motion)
        node = self._no_do_endereco(nodes, uniq)
        familia = None if node is None else self._familia_do_no(node)
        self._familias_lidas[uniq] = (agora, familia)
        return familia

    def velocidade_do_movimento(self, uniq: str) -> tuple[float, float, float] | None:
        agora = self._relogio()
        with self._lock:
            self._demanda[uniq] = agora
            motion = self._motion.get(uniq)
        self._garantir_manutencao()
        self._ao_vivo(uniq)
        if motion is None:
            return None
        try:
            giro = motion.snapshot()
            cru = (float(giro.x), float(giro.y), float(giro.z))
            return orientar(self._familia_do_leitor(motion), cru) or cru
        except Exception:
            return None

    def angulo_do_movimento(
        self, uniq: str
    ) -> tuple[tuple[float, float, float], float] | None:
        agora = self._relogio()
        with self._lock:
            self._demanda[uniq] = agora
            motion = self._motion.get(uniq)
        self._garantir_manutencao()
        self._ao_vivo(uniq)
        if motion is None:
            return None
        try:
            (x, y, z), segundos = motion.consume_angulo()
            angulo = orientar(self._familia_do_leitor(motion), (float(x), float(y), float(z)))
            return None if angulo is None else (angulo, float(segundos))
        except Exception:
            return None

    def leitura(self, uniq: str) -> dict[str, Any]:
        agora = self._relogio()
        with self._lock:
            self._demanda_da_tela[uniq] = agora
            motion = self._motion.get(uniq)
            touch = self._touch.get(uniq)
        self._garantir_manutencao()

        out: dict[str, Any] = {}
        if motion is not None:
            with contextlib.suppress(Exception):
                self._tirar_a_foto(motion)
            with contextlib.suppress(Exception):
                gyro = motion.snapshot()
                out["gyro"] = {
                    "x": round(float(gyro.x), 2),
                    "y": round(float(gyro.y), 2),
                    "z": round(float(gyro.z), 2),
                }
            with contextlib.suppress(Exception):
                accel = motion.accel_snapshot()
                out["accel"] = {
                    "x": round(float(accel.x), 3),
                    "y": round(float(accel.y), 3),
                    "z": round(float(accel.z), 3),
                }
        if touch is not None:
            with contextlib.suppress(Exception):
                out["touchpad"] = self._o_toque(touch)
        return out

    def toque_visto(self, uniq: str) -> dict[str, Any] | None:
        with self._lock:
            touch = self._touch.get(uniq)
        if touch is None:
            return None
        try:
            return self._o_toque(touch)
        except Exception as exc:
            logger.debug("sensor_hub_toque_visto_falhou", identity=uniq, err=str(exc))
            return None

    def pedir_os_dedos(self, uniq: str) -> None:
        with self._lock:
            self._demanda_dos_dedos[uniq] = self._relogio()
        self._garantir_manutencao()

    @staticmethod
    def _o_toque(touch: Any) -> dict[str, Any]:
        estado = touch.touch_state()
        return {
            "touching": bool(estado.touching),
            "x": int(estado.x),
            "y": int(estado.y),
            "width": int(estado.largura),
            "height": int(estado.altura),
            "pontos": [
                {
                    "slot": int(ponto.slot),
                    "x": int(ponto.x),
                    "y": int(ponto.y),
                    "id": int(ponto.identidade),
                }
                for ponto in getattr(estado, "pontos", ())
            ],
        }

    def entradas(self, uniq: str) -> dict[str, Any] | None:
        agora = self._relogio()
        with self._lock:
            self._demanda_entradas[uniq] = agora
            reader = self._gamepad.get(uniq)
        self._garantir_manutencao()

        if reader is None:
            return None
        try:
            snap = reader.snapshot()
            return {
                "lx": int(snap.lx),
                "ly": int(snap.ly),
                "rx": int(snap.rx),
                "ry": int(snap.ry),
                "l2_raw": int(snap.l2_raw),
                "r2_raw": int(snap.r2_raw),
                "buttons": sorted(snap.buttons_pressed),
            }
        except Exception as exc:
            logger.debug("sensor_hub_entradas_falhou", identity=uniq, err=str(exc))
            return None

    def apertos(self, uniq: str) -> dict[str, int] | None:
        apertos = getattr(self._foto_do_gamepad(uniq), "apertos", None)
        return dict(apertos) if isinstance(apertos, dict) else None

    def bordas(self, uniq: str) -> tuple[Any, ...] | None:
        bordas = getattr(self._foto_do_gamepad(uniq), "bordas", None)
        return bordas if isinstance(bordas, tuple) else None

    def _foto_do_gamepad(self, uniq: str) -> Any:
        with self._lock:
            reader = self._gamepad.get(uniq)
        if reader is None:
            return None
        try:
            return reader.snapshot()
        except Exception as exc:
            logger.debug("sensor_hub_apertos_falhou", identity=uniq, err=str(exc))
            return None

    def hz_do_movimento(self, uniq: str) -> float | None:
        agora = self._relogio()
        with self._lock:
            self._demanda[uniq] = agora
            motion = self._motion.get(uniq)
        self._garantir_manutencao()
        self._ao_vivo(uniq)
        perguntar = getattr(motion, "hz_do_movimento", None)
        if not callable(perguntar):
            return None
        try:
            hz = perguntar()
        except Exception:
            return None
        if isinstance(hz, bool) or not isinstance(hz, (int, float)):
            return None
        return float(hz)

    def stop_all(self) -> None:
        self._parar.set()
        thread = self._thread
        self._thread = None
        if thread is not None:
            thread.join(timeout=2.0)
        with self._lock:
            readers = [
                reader for tipo in self._TIPOS for reader in self._mapa(tipo).values()
            ]
            self._motion.clear()
            self._touch.clear()
            self._gamepad.clear()
            self._demanda.clear()
            self._demanda_da_tela.clear()
            self._demanda_entradas.clear()
            self._demanda_do_toque.clear()
            self._demanda_dos_dedos.clear()
            self._dedo_segurado.clear()
        for reader in readers:
            with contextlib.suppress(Exception):
                reader.stop()
        with self._lock:
            self._demanda_do_movimento.clear()


    def _garantir_manutencao(self) -> None:
        if self._parar.is_set() or not self._auto_manutencao:
            return
        thread = self._thread
        if thread is not None and thread.is_alive():
            return
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(
                target=self._loop_manutencao,
                name="hefesto-sensor-hub",
                daemon=True,
            )
            self._thread.start()

    def _loop_manutencao(self) -> None:
        while not self._parar.is_set():
            self._passos.passo("reconciliacao", self.reconciliar)
            self._parar.wait(self._MANUTENCAO_INTERVALO_S)

    def perguntar_ao_daemon(
        self,
        *,
        ha_jogo: Callable[[], bool] | None,
        toque_proprio_do_jogo: Callable[[str], bool] | None,
    ) -> None:
        self._ha_jogo = ha_jogo
        self._toque_proprio_do_jogo = toque_proprio_do_jogo

    def vigiar(self) -> None:
        self._garantir_manutencao()

    def reconciliar(self) -> None:
        agora = self._relogio()
        self._empurrar_o_jogo()
        mudou = self._input_dir_mudou()
        desligados = self._sensores_desligados(mudou)
        do_toque = self._toque_sem_demanda(mudou)
        with self._lock:
            vivos_sensores = self._podar(self._demanda, agora)
            self._demanda = {
                u: t for u, t in self._demanda.items() if u in vivos_sensores
            }
            vivos_da_tela = self._podar(self._demanda_da_tela, agora)
            self._demanda_da_tela = {
                u: t for u, t in self._demanda_da_tela.items() if u in vivos_da_tela
            }
            vivos_entradas = self._podar(self._demanda_entradas, agora)
            self._demanda_entradas = {
                u: t for u, t in self._demanda_entradas.items() if u in vivos_entradas
            }
            vivos_dedos = self._podar(self._demanda_dos_dedos, agora)
            self._demanda_dos_dedos = {
                u: t for u, t in self._demanda_dos_dedos.items() if u in vivos_dedos
            }
            segurados = {
                u
                for u, t in self._dedo_segurado.items()
                if (agora - t) <= self._DEDO_SEGURADO_TTL_S
            }
            desejados: dict[str, set[str]] = {
                "motion": vivos_sensores | vivos_da_tela | desligados,
                "touchpad": (
                    vivos_sensores | vivos_da_tela | segurados | do_toque | vivos_dedos
                ),
                "gamepad": vivos_entradas,
            }
            vivos_do_movimento = self._podar(self._demanda_do_movimento, agora)
            self._demanda_do_movimento = {
                u: t for u, t in self._demanda_do_movimento.items() if u in vivos_do_movimento
            }
            desejados["motion"] |= vivos_do_movimento
            sobrando = [
                (uniq, tipo)
                for tipo in self._TIPOS
                for uniq in list(self._mapa(tipo))
                if uniq not in desejados[tipo]
            ]
            faltando = {
                (uniq, tipo)
                for tipo in self._TIPOS
                for uniq in desejados[tipo]
                if uniq not in self._mapa(tipo)
            }
            sem_node = set(self._sem_node)

        for uniq, tipo in sobrando:
            with self._lock:
                reader = self._mapa(tipo).pop(uniq, None)
            if reader is not None:
                with contextlib.suppress(Exception):
                    reader.stop()
                logger.debug("sensor_hub_reader_parado", identity=uniq, tipo=tipo)

        if mudou:
            sem_node = set()
            with self._lock:
                self._sem_node = set()
        novos = faltando - sem_node
        if novos:
            self._abrir_readers(novos)
        self._reconciliar_grabs(desligados)
        self._reconciliar_grabs_do_toque(agora)
        self._reconciliar_o_tique(
            (vivos_do_movimento | vivos_da_tela) - vivos_sensores - desligados
        )

    def _reconciliar_o_tique(self, so_do_tique: set[str]) -> None:
        with self._lock:
            ao_vivo = self._podar(self._demanda, self._relogio())
            no_tique = so_do_tique - ao_vivo
            for uniq, reader in self._motion.items():
                trocar = getattr(reader, "ler_no_tique", None)
                if callable(trocar) and uniq in no_tique:
                    with contextlib.suppress(Exception):
                        trocar(True)
            readers = {u: r for u, r in self._motion.items() if u not in no_tique}
        for reader in readers.values():
            trocar = getattr(reader, "ler_no_tique", None)
            if callable(trocar):
                with contextlib.suppress(Exception):
                    trocar(False)

    def _ao_vivo(self, uniq: str) -> None:
        with self._lock:
            reader = self._motion.get(uniq)
        trocar = getattr(reader, "ler_no_tique", None)
        if callable(trocar):
            with contextlib.suppress(Exception):
                trocar(False)


    def _sensores_desligados(self, mudou: bool = False) -> set[str]:
        from hefesto_dualsense4unix.core.virtual_motion import (
            REGISTRO,
            chave_de_sensor,
        )

        alvos = set(REGISTRO.desligados())
        if not alvos:
            return set()
        with self._lock:
            conhecidos = set(self._motion) | set(self._demanda) | set(self._demanda_da_tela)
        achados = {u for u in conhecidos if chave_de_sensor(u) in alvos}
        faltando = alvos - {chave_de_sensor(u) for u in achados}
        if mudou:
            self._desligados_procurados = set()
        if faltando and not faltando <= self._desligados_procurados:
            for uniq in self._chamar_descobridor(self._descobrir_motion):
                if chave_de_sensor(uniq) in faltando:
                    achados.add(uniq)
            if not mudou:
                self._desligados_procurados |= faltando
        return achados

    def _toque_sem_demanda(self, mudou: bool) -> set[str]:
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO

        jogo = REGISTRO.jogo_aberto()
        interesse = bool(REGISTRO.touchpad_desligados()) or (
            jogo and callable(self._toque_proprio_do_jogo)
        )
        if not interesse:
            self._universo_do_toque = None
            return set()
        if mudou or self._universo_do_toque is None:
            self._universo_do_toque = set(self._chamar_descobridor(self._descobrir_touch))
        return {
            uniq
            for uniq in self._universo_do_toque
            if self._toque_querido(uniq, 0.0, {}, {}, jogo)
        }

    def _reconciliar_grabs(self, desligados: set[str]) -> None:
        with self._lock:
            readers = dict(self._motion)
        for uniq, reader in readers.items():
            querido = uniq in desligados
            aplicar = getattr(reader, "set_grab", None)
            if not callable(aplicar):
                continue
            estado = getattr(reader, "grab_state", "off")
            if querido and estado == "held":
                continue
            if not querido and estado in ("off", "failed"):
                continue
            with contextlib.suppress(Exception):
                aplicar(querido)

    def grab_do_movimento(self, uniq: str) -> str:
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        alvo = chave_de_sensor(uniq)
        with self._lock:
            reader = next(
                (r for u, r in self._motion.items() if chave_de_sensor(u) == alvo),
                None,
            )
        if reader is None:
            return "sem_reader"
        estado = getattr(reader, "grab_state", None)
        return str(estado) if isinstance(estado, str) else "off"

    def _podar(self, registro: dict[str, float], agora: float) -> set[str]:
        return {
            uniq
            for uniq, visto in registro.items()
            if (agora - visto) <= self._DEMANDA_TTL_S
        }

    def _mapa(self, tipo: str) -> dict[str, Any]:
        if tipo == "motion":
            return self._motion
        if tipo == "touchpad":
            return self._touch
        return self._gamepad

    def _input_dir_mudou(self) -> bool:
        watch = self._watch
        if watch is None:
            from hefesto_dualsense4unix.core.evdev_reader import InputDirWatch

            watch = InputDirWatch()
            self._watch = watch
            watch.poll()
            return True
        resultado = watch.poll()
        return bool(resultado)

    def _abrir_readers(self, pendentes: set[tuple[str, str]]) -> None:
        descobridores = {
            "motion": self._descobrir_motion,
            "touchpad": self._descobrir_touch,
            "gamepad": self._descobrir_gamepad,
        }
        nodes = {
            tipo: self._chamar_descobridor(descobridores[tipo])
            for tipo in {t for _, t in pendentes}
        }
        fabricas = {
            "motion": self._motion_factory,
            "touchpad": self._touch_factory,
            "gamepad": self._gamepad_factory,
        }
        for uniq, tipo in sorted(pendentes):
            if not self._abrir_um(uniq, tipo, nodes[tipo], fabricas[tipo]):
                with self._lock:
                    self._sem_node.add((uniq, tipo))

    @staticmethod
    def _chamar_descobridor(fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        try:
            mapa = fn()
        except Exception as exc:
            logger.debug("sensor_hub_descoberta_falhou", err=str(exc))
            return {}
        return mapa if isinstance(mapa, dict) else {}

    def _abrir_um(
        self,
        uniq: str,
        tipo: str,
        nodes: dict[str, Any],
        factory: Callable[[str, Any], Any],
    ) -> bool:
        with self._lock:
            if uniq in self._mapa(tipo):
                return True
        node = self._no_do_endereco(nodes, uniq)
        if node is None:
            return False
        try:
            reader = factory(uniq, node)
            if not reader.start():
                with contextlib.suppress(Exception):
                    reader.stop()
                return False
        except Exception as exc:
            logger.debug(
                "sensor_hub_reader_falhou", identity=uniq, tipo=tipo, err=str(exc)
            )
            return False
        with self._lock:
            anterior = self._mapa(tipo).get(uniq)
            self._mapa(tipo)[uniq] = reader
        if anterior is not None:
            with contextlib.suppress(Exception):
                anterior.stop()
        logger.info("sensor_hub_reader_iniciado", identity=uniq, tipo=tipo)
        return True


    @staticmethod
    def _no_do_endereco(nodes: dict[str, Any], uniq: str) -> Any:
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        node = nodes.get(uniq)
        if node is not None:
            return node
        chave = chave_de_sensor(uniq)
        return next((no for dono, no in nodes.items() if chave_de_sensor(dono) == chave), None)

    @staticmethod
    def _motion_reader_real(uniq: str, node: Any) -> Any:
        from hefesto_dualsense4unix.core.evdev_reader import MotionSensorReader

        return MotionSensorReader(device_path=node, target_uniq=uniq)

    @staticmethod
    def _touch_reader_real(uniq: str, node: Any) -> Any:
        from hefesto_dualsense4unix.core.evdev_reader import TouchpadReader

        return TouchpadReader(
            device_path=node, target_uniq=uniq, acumular_movimento=False
        )

    @staticmethod
    def _gamepad_reader_real(uniq: str, node: Any) -> Any:
        from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

        return EvdevReader(device_path=node, target_uniq=uniq)

    @staticmethod
    def _descobrir_motion_real() -> dict[str, Any]:
        from hefesto_dualsense4unix.core.evdev_reader import discover_motion_evdevs

        return dict(discover_motion_evdevs())

    @staticmethod
    def _familia_do_no_real(node: Any) -> str | None:
        from hefesto_dualsense4unix.core.evdev_reader import familia_do_no_de_movimento

        return familia_do_no_de_movimento(node)

    @staticmethod
    def _descobrir_touch_real() -> dict[str, Any]:
        from hefesto_dualsense4unix.core.evdev_reader import (
            discover_dualsense_touchpad_evdevs,
        )

        return dict(discover_dualsense_touchpad_evdevs())

    @staticmethod
    def _descobrir_gamepad_real() -> dict[str, Any]:
        from hefesto_dualsense4unix.core.evdev_reader import discover_dualsense_evdevs

        return dict(discover_dualsense_evdevs())


    _TOQUE_ROTEADO_TTL_S: ClassVar[float] = 1.5
    _DEDO_SEGURADO_TTL_S: ClassVar[float] = 5.0

    def aceleracao_do_movimento(self, uniq: str) -> tuple[float, float, float] | None:
        agora = self._relogio()
        with self._lock:
            self._demanda[uniq] = agora
            motion = self._motion.get(uniq)
        self._garantir_manutencao()
        self._ao_vivo(uniq)
        if motion is None:
            return None
        try:
            acel = motion.accel_snapshot()
            cru = (float(acel.x), float(acel.y), float(acel.z))
            return orientar(self._familia_do_leitor(motion), cru) or cru
        except Exception:
            return None

    def amostra_do_dsu(self, uniq: str) -> AmostraDoDsu | None:
        agora = self._relogio()
        with self._lock:
            self._demanda[uniq] = agora
            motion = self._motion.get(uniq)
            touch = self._touch.get(uniq)
        self._garantir_manutencao()
        self._ao_vivo(uniq)
        if motion is None and touch is None:
            return None
        giro: tuple[float, float, float] = (0.0, 0.0, 0.0)
        aceleracao: tuple[float, float, float] = (0.0, 0.0, 0.0)
        carimbo_us: int | None = None
        epoca = 0
        toques: tuple[Any, ...] = ()
        com_movimento = com_toque = False
        if motion is not None:
            try:
                amostra = motion.amostra_do_movimento()
                g, a = amostra.giro, amostra.aceleracao
                giro = (float(g[0]), float(g[1]), float(g[2]))
                aceleracao = (float(a[0]), float(a[1]), float(a[2]))
                carimbo_us = amostra.carimbo_us
                epoca = int(amostra.epoca)
                com_movimento = True
            except Exception:
                com_movimento = False
        if touch is not None:
            try:
                toques = tuple(touch.touch_state().pontos)
                com_toque = True
            except Exception:
                toques = ()
        if not (com_movimento or com_toque):
            return None
        return AmostraDoDsu(
            giro=giro,
            aceleracao=aceleracao,
            carimbo_us=carimbo_us,
            epoca=epoca,
            toques=toques,
            com_movimento=com_movimento,
            com_toque=com_toque,
        )

    def segurar_o_dedo(self, uniq: str) -> None:
        with self._lock:
            self._dedo_segurado[uniq] = self._relogio()
        self._garantir_manutencao()

    def toque_da_peca(self, uniq: str) -> tuple[Any, bool] | None:
        agora = self._relogio()
        with self._lock:
            self._demanda[uniq] = agora
            self._demanda_do_toque[uniq] = agora
            touch = self._touch.get(uniq)
        self._garantir_manutencao()
        self._ao_vivo(uniq)
        if touch is None:
            return None
        try:
            estado = touch.touch_state()
        except Exception:
            return None
        clicado = False
        with contextlib.suppress(Exception):
            clicado = bool(touch.regions_pressed())
        return estado, clicado

    def _empurrar_o_jogo(self) -> bool:
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO

        jogo = False
        if callable(self._ha_jogo):
            try:
                jogo = bool(self._ha_jogo())
            except Exception as exc:
                logger.debug("sensor_hub_jogo_nao_respondeu", err=str(exc))
        REGISTRO.definir_jogo(jogo)
        return jogo

    def _toque_querido(
        self,
        uniq: str,
        agora: float,
        vistos: dict[str, float],
        segurados: dict[str, float],
        jogo: bool,
    ) -> bool:
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO

        roteado = uniq in vistos and agora - vistos[uniq] <= self._TOQUE_ROTEADO_TTL_S
        dsu = uniq in segurados and agora - segurados[uniq] <= self._DEDO_SEGURADO_TTL_S
        calado = REGISTRO.toque_calado(uniq)
        ao_jogo = False
        if jogo and REGISTRO.touchpad_ligado(uniq) and callable(self._toque_proprio_do_jogo):
            try:
                ao_jogo = bool(self._toque_proprio_do_jogo(uniq))
            except Exception as exc:
                logger.debug("sensor_hub_toque_proprio_falhou", identity=uniq, err=str(exc))
        return roteado or dsu or calado or ao_jogo

    def _reconciliar_grabs_do_toque(self, agora: float) -> None:
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO

        jogo = REGISTRO.jogo_aberto()
        with self._lock:
            leitores = dict(self._touch)
            vistos = dict(self._demanda_do_toque)
            segurados = dict(self._dedo_segurado)
            self._demanda_do_toque = {
                u: t for u, t in vistos.items() if agora - t <= self._TOQUE_ROTEADO_TTL_S
            }
            self._dedo_segurado = {
                u: t for u, t in segurados.items() if agora - t <= self._DEDO_SEGURADO_TTL_S
            }
        for uniq, leitor in leitores.items():
            querido = self._toque_querido(uniq, agora, vistos, segurados, jogo)
            aplicar = getattr(leitor, "set_grab", None)
            if not callable(aplicar):
                continue
            estado = getattr(leitor, "grab_state", "off")
            if querido and estado == "held":
                continue
            if not querido and estado in ("off", "failed"):
                continue
            with contextlib.suppress(Exception):
                aplicar(querido)

    def grab_do_toque(self, uniq: str) -> str:
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        alvo = chave_de_sensor(uniq)
        with self._lock:
            leitor = next((r for u, r in self._touch.items() if chave_de_sensor(u) == alvo), None)
        if leitor is None:
            return "sem_reader"
        estado = getattr(leitor, "grab_state", None)
        return str(estado) if isinstance(estado, str) else "off"

    def pedir_o_movimento(self, uniq: str) -> None:
        with self._lock:
            self._demanda_do_movimento[uniq] = self._relogio()
        self._garantir_manutencao()

    @staticmethod
    def _tirar_a_foto(motion: Any) -> None:
        foto = getattr(motion, "foto_do_kernel", None)
        if callable(foto):
            foto()

    def movimento_visto(
        self, uniq: str
    ) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
        with self._lock:
            motion = self._motion.get(uniq)
        if motion is None:
            return None
        try:
            self._tirar_a_foto(motion)
            g = motion.snapshot()
            a = motion.accel_snapshot()
            return (float(g.x), float(g.y), float(g.z)), (float(a.x), float(a.y), float(a.z))
        except Exception as exc:
            logger.debug("sensor_hub_movimento_visto_falhou", identity=uniq, err=str(exc))
            return None


__all__ = ["AmostraDoDsu", "SensorHub"]
