from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol
    from hefesto_dualsense4unix.daemon.state_store import StateStore

logger = get_logger(__name__)


class IpcDaCalibragemMixin:
    store: StateStore
    daemon: DaemonProtocol

    if TYPE_CHECKING:
        def _garantir_sensor_hub(self) -> Any: ...

        async def _handle_mira_set(self, params: dict[str, Any]) -> dict[str, Any]: ...

        def _o_que_falta_ao_movimento(
            self, uniq: str, *, idade_aceita: float = 0.0
        ) -> str | None: ...

    _ZERO_PARADO = "parado"
    _ZERO_MEDINDO = "medindo"
    _ZERO_PRONTO = "pronto"
    _ZERO_MEXEU = "mexeu"
    _INTERVALO_DO_ZERO_S = 0.02

    def _estados_do_zero(self) -> dict[str, str]:
        estados = getattr(self, "_estados_do_zero_por_chave", None)
        if not isinstance(estados, dict):
            estados = {}
            self._estados_do_zero_por_chave = estados
        return estados

    async def _handle_motion_calibrate(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        uniq = params.get("uniq")
        if not isinstance(uniq, str) or not chave_de_sensor(uniq):
            raise ValueError("motion.calibrate exige 'uniq': o zero é de um controle")
        uniq = uniq.strip()
        chave = chave_de_sensor(uniq)
        estados = self._estados_do_zero()
        resposta = {
            "status": self._ZERO_MEDINDO, "uniq": uniq, "segundos": float(rot.SEGUNDOS_DO_ZERO),
        }
        if estados.get(chave) == self._ZERO_MEDINDO:
            return resposta
        estados[chave] = self._ZERO_MEDINDO
        tarefa = asyncio.get_running_loop().create_task(self._medir_o_zero(uniq, chave))
        em_voo = getattr(self, "_medidas_do_zero_em_voo", None)
        if not isinstance(em_voo, set):
            em_voo = set()
            self._medidas_do_zero_em_voo = em_voo
        em_voo.add(tarefa)
        tarefa.add_done_callback(em_voo.discard)
        return resposta

    async def _medir_o_zero(self, uniq: str, chave: str) -> None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.utils.session import gravar_os_zeros

        estados = self._estados_do_zero()
        try:
            hub = self._garantir_sensor_hub()
            laco = asyncio.get_running_loop()
            fim = laco.time() + float(rot.SEGUNDOS_DO_ZERO)
            amostras: list[tuple[Any, Any]] = []
            while laco.time() < fim:
                giro = hub.velocidade_do_movimento(uniq)
                acel = hub.aceleracao_do_movimento(uniq)
                if giro is not None and acel is not None:
                    amostras.append((giro, acel))
                await asyncio.sleep(self._INTERVALO_DO_ZERO_S)
            zero = rot.medir_o_zero(amostras)
            if zero is None:
                lidas = len(amostras) >= rot.MINIMO_DE_AMOSTRAS_DO_ZERO
                estados[chave] = self._ZERO_MEXEU if lidas else self._ZERO_PARADO
                logger.info("zero_nao_guardado", uniq=uniq, amostras=len(amostras),
                            quieto=round(rot.fracao_quieta(amostras), 2))
                return
            anterior = rot.zero_de(self.store, uniq)
            rot.definir_o_zero(self.store, uniq, zero)
            gravou = await asyncio.to_thread(gravar_os_zeros, rot.zeros_para_gravar(self.store))
            if not gravou:
                rot.definir_o_zero(self.store, uniq, anterior)
                estados[chave] = self._ZERO_PARADO
                logger.warning("zero_nao_gravado", uniq=uniq)
                return
            estados[chave] = self._ZERO_PRONTO
            logger.info("zero_guardado", uniq=uniq, vies=[round(v, 3) for v in zero.giro])
        except asyncio.CancelledError:
            estados[chave] = self._ZERO_PARADO
            raise
        except Exception as exc:
            estados[chave] = self._ZERO_PARADO
            logger.warning("zero_falhou", uniq=uniq, err=str(exc))

    def _merge_zero(self, entries: list[dict[str, Any]]) -> None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        estados = self._estados_do_zero()
        for entry in entries:
            uniq = entry.get("uniq")
            if not isinstance(uniq, str) or not chave_de_sensor(uniq):
                entry["zero"] = None
                continue
            guardado = rot.zero_de(self.store, uniq) is not None
            estado = estados.get(chave_de_sensor(uniq))
            if estado is None:
                estado = self._ZERO_PRONTO if guardado else self._ZERO_PARADO
            entry["zero"] = {"estado": estado, "guardado": guardado}

    _SINAL_MEDINDO = "medindo"
    _SINAL_NAO_MEDIDO = "nao_medido"

    def _estados_do_sinal(self) -> dict[str, dict[str, str]]:
        estados = getattr(self, "_estados_do_sinal_por_chave", None)
        if not isinstance(estados, dict):
            estados = {}
            self._estados_do_sinal_por_chave = estados
        return estados

    def _esquecer_o_sinal(self, uniq: str) -> None:
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        estados = self._estados_do_sinal()
        chave = chave_de_sensor(uniq)
        if estados.get(chave, {}).get("estado") != self._SINAL_MEDINDO:
            estados.pop(chave, None)

    async def _handle_motion_sinal(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        uniq = params.get("uniq")
        if not isinstance(uniq, str) or not chave_de_sensor(uniq):
            raise ValueError("motion.sinal exige 'uniq': o sinal é de um controle")
        uniq = uniq.strip()
        chave = chave_de_sensor(uniq)
        estados = self._estados_do_sinal()
        resposta = {
            "status": self._SINAL_MEDINDO, "uniq": uniq, "segundos": float(rot.SEGUNDOS_DO_SINAL),
        }
        if estados.get(chave, {}).get("estado") == self._SINAL_MEDINDO:
            return resposta
        estados[chave] = {"estado": self._SINAL_MEDINDO}
        tarefa = asyncio.get_running_loop().create_task(self._medir_o_sinal(uniq, chave))
        em_voo = getattr(self, "_medidas_do_sinal_em_voo", None)
        if not isinstance(em_voo, set):
            em_voo = set()
            self._medidas_do_sinal_em_voo = em_voo
        em_voo.add(tarefa)
        tarefa.add_done_callback(em_voo.discard)
        return resposta

    async def _medir_o_sinal(self, uniq: str, chave: str) -> None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot

        estados = self._estados_do_sinal()
        try:
            hub = self._garantir_sensor_hub()
            laco = asyncio.get_running_loop()
            fim = laco.time() + float(rot.SEGUNDOS_DO_SINAL)
            amostras: list[tuple[Any, Any]] = []
            while laco.time() < fim:
                giro = rot.descontar_o_vies(self.store, uniq, hub.velocidade_do_movimento(uniq))
                if giro is not None:
                    amostras.append((giro, hub.aceleracao_do_movimento(uniq)))
                await asyncio.sleep(self._INTERVALO_DO_ZERO_S)
            arranjo = rot.parametros_da_peca(self.store, uniq)
            estados[chave] = rot.conferir_o_sinal(amostras, arranjo, self._INTERVALO_DO_ZERO_S)
            logger.info("sinal_conferido", uniq=uniq, **estados[chave])
        except asyncio.CancelledError:
            estados[chave] = {"estado": rot.SINAL_PARADO}
            raise
        except Exception as exc:
            estados[chave] = {"estado": rot.SINAL_PARADO}
            logger.warning("sinal_falhou", uniq=uniq, err=str(exc))

    async def _handle_motion_rampa(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO, chave_de_sensor

        uniq = params.get("uniq")
        pedido = params.get("pedido")
        if not isinstance(uniq, str) or not chave_de_sensor(uniq):
            raise ValueError("motion.rampa exige 'uniq': a rampa é de um controle")
        if pedido not in ("comecar", "andou", "parar"):
            raise ValueError("motion.rampa: 'pedido' é uma de comecar, andou, parar")
        uniq = uniq.strip()
        agora = time.monotonic()
        if pedido == "parar":
            rot.parar_a_rampa(self.store, uniq, agora)
            return {"status": "parada", "uniq": uniq}
        if pedido == "andou":
            valor = rot.parar_a_rampa(self.store, uniq, agora)
            if valor is None:
                return {"status": "parada", "uniq": uniq}
            piso = round(valor, 2)
            corpo = await self._handle_mira_set({"uniq": uniq, "piso": piso})
            return {"status": corpo.get("status"), "uniq": uniq, "piso": piso}
        if self.daemon is not None and getattr(self.daemon, "is_native_mode", bool)():
            return {"status": "nativo", "uniq": uniq}
        if not REGISTRO.jogo_aberto():
            return {"status": "sem_jogo", "uniq": uniq}
        vale = rot.da_peca(self.store, uniq, rot.ativo(self.store))
        if (vale is None or not rot.virtual_aceso(vale)
                or self._o_que_falta_ao_movimento(uniq) is not None):
            return {"status": "sem_mira", "uniq": uniq}
        rot.comecar_a_rampa(self.store, uniq, agora)
        return {"status": "subindo", "uniq": uniq, "segundos": float(rot.TEMPO_DA_RAMPA_S)}

    def _merge_passos_da_calibrar(self, entries: list[dict[str, Any]]) -> None:
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        estados = self._estados_do_sinal()
        agora = time.monotonic()
        for entry in entries:
            uniq = entry.get("uniq")
            if not isinstance(uniq, str) or not chave_de_sensor(uniq):
                entry["sinal"] = entry["rampa"] = None
                continue
            entry["sinal"] = estados.get(
                chave_de_sensor(uniq), {"estado": self._SINAL_NAO_MEDIDO})
            valor = rot.rampa_agora(self.store, uniq, agora)
            entry["rampa"] = {"subindo": valor is not None, "valor": valor}


__all__ = ["IpcDaCalibragemMixin"]
