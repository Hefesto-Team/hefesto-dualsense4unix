from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.integrations.audio_ks_dualsense import (
    FAMILIA_DO_LACO_DO_CABO,
    MARCA_DO_LACO_DO_CABO,
)
from hefesto_dualsense4unix.integrations.laco_de_audio import Lacos
from hefesto_dualsense4unix.integrations.porta_do_som import lista_do_json
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

CANAIS = 4
MAPA = "[ FL FR RL RR ]"

VOLUME_ABERTO = "1.0000"

CANAIS_DOS_MOTORES = ("rear-left", "rear-right")

VOLUME_NORMAL = 65536

FOLGA_DO_VOLUME = 64

PASSAGEM_DO_PORTAO_S = 0.5

_LACOS = Lacos(FAMILIA_DO_LACO_DO_CABO)


def volume_dos_motores(ganho: float) -> str:
    return f"{max(float(ganho), 0.0):.4f}"


def bruto_do_fator(fator: float) -> int:
    return 0 if fator <= 0 else round(float(fator) ** (1 / 3) * VOLUME_NORMAL)


def os_motores_estao_em(lidos: tuple[int, ...] | None, motores: str) -> bool:
    if not lidos:
        return False
    alvo = bruto_do_fator(float(motores))
    return all(abs(v - alvo) <= FOLGA_DO_VOLUME for v in lidos)


@dataclass(frozen=True)
class FluxoDoLaco:
    indice: str
    motores: tuple[int, ...] | None = None


def _motores_do_volume(volume: object) -> tuple[int, ...] | None:
    if not isinstance(volume, Mapping):
        return None
    lidos: list[int] = []
    for canal in CANAIS_DOS_MOTORES:
        dado = volume.get(canal)
        valor = dado.get("value") if isinstance(dado, Mapping) else None
        if not isinstance(valor, int) or isinstance(valor, bool):
            return None
        lidos.append(valor)
    return tuple(lidos)


def ler_o_fluxo_do_laco(
    no_do_laco: str, correr: Callable[[list[str]], str | None] | None = None
) -> FluxoDoLaco | None:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl

    ler = correr if correr is not None else rodar_pactl
    objetos = lista_do_json(ler(["pactl", "--format=json", "list", "sink-inputs"]))
    for o in objetos or ():
        indice = o.get("index")
        props = o.get("properties")
        if not isinstance(indice, int) or isinstance(indice, bool):
            continue
        if not isinstance(props, Mapping) or not any(no_do_laco in str(v) for v in props.values()):
            continue
        return FluxoDoLaco(str(indice), _motores_do_volume(o.get("volume")))
    return None


def no_de_captura(marca: str) -> str:
    return f"input.{MARCA_DO_LACO_DO_CABO}{chave_do_aparelho(marca)}"


def chave_do_aparelho(marca: str) -> str:
    return str(marca).lower()


@dataclass(frozen=True)
class RotaDoCabo:
    captura: str
    destino: str
    origem: str = ""
    dono: str = ""


def alvo_do_no(nome: str) -> str:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import (
        o_servidor_e_o_pipewire,
        serial_do_no,
    )

    if not nome or not o_servidor_e_o_pipewire():
        return ""
    serial = serial_do_no(nome)
    return "" if serial is None else str(serial)


class HapticaDoCabo:
    def __init__(
        self,
        lacos: Any = None,
        *,
        indice_do_fluxo: Callable[[str], str | None] | None = None,
        pactl: Callable[[list[str]], str | None] | None = None,
        conferir: Callable[[str], str | None] | None = None,
        ler_o_fluxo: Callable[[str], FluxoDoLaco | None] | None = None,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._lacos: Any = lacos if lacos is not None else _LACOS
        self._indice_do_fluxo = indice_do_fluxo
        self._ler_o_fluxo_injetado = ler_o_fluxo
        self._pactl = pactl
        self._conferir_alvo = conferir
        self._rotas: dict[str, RotaDoCabo] = {}
        self._motores: dict[str, str] = {}
        self._conferidos: set[str] = set()
        self._recusadas: dict[str, RotaDoCabo] = {}
        self._falhas: dict[str, tuple[str, str]] = {}
        self._ganho_dito: set[str] = set()
        self._relogio = relogio
        self._abertos_em: dict[str, float] = {}

    def aparelhos(self) -> dict[str, RotaDoCabo]:
        return dict(self._rotas)

    def leva_os_motores(self, marca: str) -> bool:
        try:
            return float(self._motores.get(marca, "0")) > 0
        except ValueError:
            return False

    def falta_ao_som_chegar(self, marca: str) -> float | None:
        aberto = self._abertos_em.get(marca)
        if aberto is None or not self.leva_os_motores(marca):
            return None
        return max(0.0, aberto + PASSAGEM_DO_PORTAO_S - self._relogio())

    def ganho_no_fluxo(self, marca: str, sem_confirmar: float) -> float | None:
        if marca not in self._rotas:
            return None
        motores = self._motores.get(marca)
        return float(sem_confirmar) if motores is None else float(motores)

    def _sem_passar_do_caminho(
        self, marca: str, pedido: float, ate_onde_sobe: Callable[[str, float], float] | None
    ) -> float:
        antes = float(self._motores.get(marca, "0"))
        if ate_onde_sobe is None or pedido <= antes:
            return pedido
        return min(pedido, max(antes, ate_onde_sobe(marca, pedido)))

    def casar(
        self,
        rotas: Mapping[str, RotaDoCabo],
        ganhos: Mapping[str, float] | None = None,
        ate_onde_sobe: Callable[[str, float], float] | None = None,
    ) -> None:
        ganho_de = dict(ganhos or {})
        for marca in [n for n in self._rotas if n not in rotas]:
            self.soltar(marca)
        for marca, rota in rotas.items():
            chave = chave_do_aparelho(marca)
            if self._recusadas.get(marca) == rota:
                continue
            self._recusadas.pop(marca, None)
            ja_estava = self._rotas.get(marca) == rota and self._lacos.esta_ligado(chave)
            if ja_estava and marca not in self._conferidos and not self._conferir(marca, rota):
                continue
            if not ja_estava:
                self.soltar(marca)
                if not self._lacos.ligar(
                    chave, captura=rota.captura, destino=rota.destino, canais=CANAIS, mapa=MAPA
                ):
                    logger.info("haptica_do_cabo_laco_nao_subiu", controle=marca)
                    continue
                self._rotas[marca] = rota
                logger.info("haptica_do_cabo_laco_de_pe", controle=marca)
            motores = volume_dos_motores(
                self._sem_passar_do_caminho(marca, ganho_de.get(marca, 1.0), ate_onde_sobe)
            )
            if self._motores.get(marca) == motores and self._seguem_no_fluxo(marca, motores):
                continue
            self._motores.pop(marca, None)
            if self._aplicar_o_volume(marca, motores, dono=rota.dono, recem_ligado=not ja_estava):
                self._motores[marca] = motores
                if self.leva_os_motores(marca):
                    self._abertos_em.setdefault(marca, self._relogio())
                    continue
            self._abertos_em.pop(marca, None)

    def _no_do_laco(self, marca: str) -> str:
        return MARCA_DO_LACO_DO_CABO + chave_do_aparelho(marca)

    def _ler_o_fluxo(self, marca: str) -> FluxoDoLaco | None:
        no_do_laco = self._no_do_laco(marca)
        if self._ler_o_fluxo_injetado is not None:
            return self._ler_o_fluxo_injetado(no_do_laco)
        if self._indice_do_fluxo is not None:
            indice = self._indice_do_fluxo(no_do_laco)
            return None if indice is None else FluxoDoLaco(indice)
        return ler_o_fluxo_do_laco(no_do_laco, self._pactl)

    def _seguem_no_fluxo(self, marca: str, motores: str) -> bool:
        try:
            fluxo = self._ler_o_fluxo(marca)
        except Exception as exc:
            logger.debug("haptica_do_cabo_leitura_falhou", controle=marca, err=str(exc))
            return True
        if fluxo is None or fluxo.motores is None or os_motores_estao_em(fluxo.motores, motores):
            return True
        logger.info("haptica_do_cabo_motores_mudaram_no_fluxo", controle=marca, motores=motores)
        return False

    def _conferir(self, marca: str, rota: RotaDoCabo) -> bool:
        if not rota.origem:
            return True
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            conferir_o_alvo_do_gravador,
        )

        olhar = self._conferir_alvo or conferir_o_alvo_do_gravador
        try:
            ligado = olhar(no_de_captura(marca))
        except Exception as exc:
            logger.debug("haptica_do_cabo_conferencia_falhou", controle=marca, err=str(exc))
            ligado = None
        if ligado is None:
            logger.debug("haptica_do_cabo_nao_conferido", controle=marca)
            return True
        if ligado == rota.origem:
            self._conferidos.add(marca)
            return True
        logger.warning("haptica_do_cabo_ligado_a_outro_no", controle=marca)
        self.soltar(marca)
        self._recusadas[marca] = rota
        return False

    def _aplicar_o_volume(
        self, marca: str, motores: str, *, dono: str = "", recem_ligado: bool = False
    ) -> bool:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl

        correr = self._pactl or rodar_pactl
        try:
            fluxo = self._ler_o_fluxo(marca)
            if fluxo is None:
                return self._dizer_a_falha(
                    marca, dono, "sem_fluxo_do_laco", motores, recem_ligado=recem_ligado)
            if not os_motores_estao_em(fluxo.motores, motores):
                resposta = correr([
                    "pactl", "set-sink-input-volume", fluxo.indice,
                    VOLUME_ABERTO, VOLUME_ABERTO, motores, motores,
                ])
                if resposta is None:
                    return self._dizer_a_falha(
                        marca, dono, "pactl_recusou", motores, recem_ligado=recem_ligado)
                lido = self._ler_o_fluxo(marca)
                if lido is not None and lido.motores is not None and not os_motores_estao_em(
                    lido.motores, motores
                ):
                    return self._dizer_a_falha(marca, dono, "fluxo_nao_confirmou", motores)
        except Exception as exc:
            return self._dizer_a_falha(marca, dono, f"erro: {exc}", motores)
        self._falhas.pop(marca, None)
        dizer = logger.debug if marca in self._ganho_dito else logger.info
        self._ganho_dito.add(marca)
        dizer("haptica_do_cabo_portao", controle=marca, uniq=dono, motores=motores)
        return True

    def _dizer_a_falha(
        self, marca: str, dono: str, motivo: str, motores: str, *, recem_ligado: bool = False
    ) -> bool:
        if recem_ligado:
            logger.debug("haptica_do_cabo_espera_o_fluxo", controle=marca, motivo=motivo)
            return False
        if self._falhas.get(marca) != (motivo, motores):
            self._falhas[marca] = (motivo, motores)
            logger.info(
                "haptica_do_cabo_portao_falhou",
                controle=marca,
                uniq=dono,
                motivo=motivo,
                motores=motores,
            )
        return False

    def soltar(self, marca: str) -> None:
        self._lacos.desligar(chave_do_aparelho(marca))
        self._falhas.pop(marca, None)
        if self._rotas.pop(marca, None) is not None:
            logger.info("haptica_do_cabo_laco_solto", controle=marca)
        self._motores.pop(marca, None)
        self._abertos_em.pop(marca, None)
        self._conferidos.discard(marca)
        self._ganho_dito.discard(marca)

    def parar(self) -> None:
        for marca in list(self._rotas):
            self.soltar(marca)


__all__ = [
    "CANAIS",
    "CANAIS_DOS_MOTORES",
    "MAPA",
    "VOLUME_ABERTO",
    "FluxoDoLaco",
    "HapticaDoCabo",
    "RotaDoCabo",
    "alvo_do_no",
    "bruto_do_fator",
    "chave_do_aparelho",
    "ler_o_fluxo_do_laco",
    "no_de_captura",
    "os_motores_estao_em",
    "volume_dos_motores",
]
