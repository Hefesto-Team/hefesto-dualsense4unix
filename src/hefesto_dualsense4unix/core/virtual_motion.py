from __future__ import annotations

import functools
import threading
from collections.abc import Mapping
from typing import NamedTuple

FAIXA_GIROSCOPIO = slice(0, 6)

FAIXA_ACELEROMETRO = slice(6, 12)

CONTATOS_DO_TOQUE = (17, 21)
TOQUE_INATIVO = 0x80

TAMANHO_DA_JANELA = 25

DESLIGADO_FORA_DO_JOGO = "cursor"


DESTINO_JOGO = "jogo"
DESTINO_ROTA = "rota"
DESTINO_MUDO = "mudo"


class EstadoDosSensores(NamedTuple):
    giroscopio: bool = True
    acelerometro: bool = True

    @property
    def tudo_ligado(self) -> bool:
        return self.giroscopio and self.acelerometro


def janela_com_sensores(
    janela: bytes, *, giroscopio: bool = True, acelerometro: bool = True,
    toque: bool = True,
) -> bytes:
    if giroscopio and acelerometro and toque:
        return janela
    if len(janela) != TAMANHO_DA_JANELA:
        return janela
    fora = bytearray(janela)
    if not giroscopio:
        fora[FAIXA_GIROSCOPIO] = bytes(6)
    if not acelerometro:
        fora[FAIXA_ACELEROMETRO] = bytes(6)
    if not toque:
        for contato in CONTATOS_DO_TOQUE:
            fora[contato] |= TOQUE_INATIVO
    return bytes(fora)


def sensores_vivos_na_janela(janela: bytes) -> EstadoDosSensores:
    if len(janela) != TAMANHO_DA_JANELA:
        return EstadoDosSensores(True, True)
    return EstadoDosSensores(
        giroscopio=any(janela[FAIXA_GIROSCOPIO]),
        acelerometro=any(janela[FAIXA_ACELEROMETRO]),
    )


class RegistroDeSensores:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._estado: dict[str, EstadoDosSensores] = {}
        self._roteado_sem_chip = False
        self._roteado: dict[str, bool] = {}
        self._toque_roteado_sem_chip = False
        self._toque_roteado: dict[str, bool] = {}
        self._touchpad_desligado: set[str] = set()
        self._jogo_aberto = False
        self.desligado_fora_do_jogo = DESLIGADO_FORA_DO_JOGO

    def definir(
        self,
        uniq: str,
        *,
        giroscopio: bool | None = None,
        acelerometro: bool | None = None,
    ) -> EstadoDosSensores:
        chave = chave_de_sensor(uniq)
        with self._lock:
            atual = self._estado.get(chave, EstadoDosSensores())
            novo = EstadoDosSensores(
                giroscopio=atual.giroscopio if giroscopio is None else bool(giroscopio),
                acelerometro=(
                    atual.acelerometro if acelerometro is None else bool(acelerometro)
                ),
            )
            if novo.tudo_ligado:
                self._estado.pop(chave, None)
            else:
                self._estado[chave] = novo
            return novo

    def estado(self, uniq: str | None) -> EstadoDosSensores:
        if not uniq:
            return EstadoDosSensores()
        with self._lock:
            return self._estado.get(chave_de_sensor(uniq), EstadoDosSensores())

    def o_que_vai_ao_jogo(self, uniq: str | None) -> tuple[bool, bool, bool]:
        estado = self.estado(uniq)
        return (
            estado.giroscopio and not self.roteado(uniq),
            estado.acelerometro,
            self.destino_do_toque(uniq) == DESTINO_JOGO,
        )

    def filtrar(self, uniq: str | None, janela: bytes) -> bytes:
        giro, acelerometro, toque = self.o_que_vai_ao_jogo(uniq)
        return janela_com_sensores(
            janela, giroscopio=giro, acelerometro=acelerometro, toque=toque)

    def definir_roteados(
        self,
        *,
        sem_chip: bool,
        por_peca: Mapping[str, bool],
        toque_sem_chip: bool = False,
        toque_por_peca: Mapping[str, bool] | None = None,
    ) -> None:
        limpo = {chave_de_sensor(k): bool(v) for k, v in por_peca.items() if chave_de_sensor(k)}
        toques = {
            chave_de_sensor(k): bool(v)
            for k, v in (toque_por_peca or {}).items()
            if chave_de_sensor(k)
        }
        with self._lock:
            self._roteado_sem_chip = bool(sem_chip)
            self._roteado = limpo
            self._toque_roteado_sem_chip = bool(toque_sem_chip)
            self._toque_roteado = toques

    def definir_touchpad(self, uniq: str, *, ligado: bool) -> bool:
        chave = chave_de_sensor(uniq)
        if not chave:
            return True
        with self._lock:
            if ligado:
                self._touchpad_desligado.discard(chave)
            else:
                self._touchpad_desligado.add(chave)
            return ligado

    def trocar_os_sensores(
        self, por_peca: Mapping[str, tuple[bool, bool, bool]]
    ) -> frozenset[str]:
        estados: dict[str, EstadoDosSensores] = {}
        sem_toque: set[str] = set()
        for uniq, (giro, accel, toque) in por_peca.items():
            chave = chave_de_sensor(uniq)
            if not chave:
                continue
            estado = EstadoDosSensores(giroscopio=bool(giro), acelerometro=bool(accel))
            if not estado.tudo_ligado:
                estados[chave] = estado
            if not toque:
                sem_toque.add(chave)
        with self._lock:
            fora_do_padrao = frozenset(self._estado) | frozenset(self._touchpad_desligado)
            self._estado.clear()
            self._estado.update(estados)
            self._touchpad_desligado = sem_toque
            return fora_do_padrao

    def touchpad_ligado(self, uniq: str | None) -> bool:
        if not uniq:
            return True
        with self._lock:
            return chave_de_sensor(uniq) not in self._touchpad_desligado

    def touchpad_desligados(self) -> frozenset[str]:
        with self._lock:
            return frozenset(self._touchpad_desligado)

    def definir_jogo(self, aberto: bool) -> None:
        with self._lock:
            self._jogo_aberto = bool(aberto)

    def jogo_aberto(self) -> bool:
        with self._lock:
            return self._jogo_aberto

    def toque_calado(self, uniq: str | None) -> bool:
        if not uniq or not self._touchpad_desligado:
            return False
        with self._lock:
            if chave_de_sensor(uniq) not in self._touchpad_desligado:
                return False
            return self._jogo_aberto or self.desligado_fora_do_jogo == "mudo"

    def toque_roteado(self, uniq: str | None) -> bool:
        if not uniq:
            return False
        with self._lock:
            return self._toque_roteado.get(chave_de_sensor(uniq), self._toque_roteado_sem_chip)

    def destino_do_toque(self, uniq: str | None) -> str:
        if self.toque_calado(uniq):
            return DESTINO_MUDO
        if self.toque_roteado(uniq):
            return DESTINO_ROTA
        return DESTINO_JOGO

    def roteado(self, uniq: str | None) -> bool:
        if not uniq:
            return False
        with self._lock:
            return self._roteado.get(chave_de_sensor(uniq), self._roteado_sem_chip)

    def desligados(self) -> dict[str, EstadoDosSensores]:
        with self._lock:
            return dict(self._estado)

    def limpar(self) -> None:
        with self._lock:
            self._estado.clear()
            self._roteado_sem_chip = False
            self._roteado = {}
            self._toque_roteado_sem_chip = False
            self._toque_roteado = {}
            self._touchpad_desligado = set()
            self._jogo_aberto = False
            self.desligado_fora_do_jogo = DESLIGADO_FORA_DO_JOGO


@functools.lru_cache(maxsize=256)
def chave_de_sensor(uniq: str) -> str:
    return "".join(ch for ch in str(uniq).lower() if ch in "0123456789abcdef")


REGISTRO = RegistroDeSensores()


__all__ = [
    "CONTATOS_DO_TOQUE",
    "DESLIGADO_FORA_DO_JOGO",
    "DESTINO_JOGO",
    "DESTINO_MUDO",
    "DESTINO_ROTA",
    "FAIXA_ACELEROMETRO",
    "FAIXA_GIROSCOPIO",
    "REGISTRO",
    "TAMANHO_DA_JANELA",
    "TOQUE_INATIVO",
    "EstadoDosSensores",
    "RegistroDeSensores",
    "chave_de_sensor",
    "janela_com_sensores",
    "sensores_vivos_na_janela",
]
