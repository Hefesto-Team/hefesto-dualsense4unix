from __future__ import annotations

from typing import Any


from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.profiles.schema import MODO_AUTOMATICO, MatchAny, Profile

DIREITO, ESQUERDO = tv.LADO_DIREITO, tv.LADO_ESQUERDO


def _automatico(estilo: str) -> Profile:
    return Profile(name="Ritmo", match=MatchAny(), estilo=estilo,
                   triggers={"modo": MODO_AUTOMATICO})


def _armas(estilo: str) -> tv.ArmasDoGatilho:
    return tv.armas_do_gatilho_do_perfil(_automatico(estilo))


def _xbox(_uniq: str) -> tv.EstadoDoCanal:
    return tv.EstadoDoCanal(modo=tv.MODO_XBOX, ha_jogo=True)


class _Mesa:
    def __init__(
        self, estilos: dict[str, str] | None = None, apertado: Any = None,
        armas: tv.ArmasDoGatilho | None = None,
    ) -> None:
        self.blocos: list[tuple[str, str, bytes]] = []
        de_cada = {uniq: _armas(estilo) for uniq, estilo in (estilos or {}).items()}

        def arma_de(uniq: str, lado: str) -> bytes | None:
            dele = de_cada.get(uniq, armas or tv.SEM_ARMAS)
            return dele.de(uniq, lado)

        self.atuador = tv.AtuadorDoGatilho(
            lambda u, lado, bloco: self.blocos.append((u, lado, bytes(bloco))),
            lambda _u: True,
            apertado,
            arma_de=arma_de,
        )
        self.motor = tv.TatoVivo([self.atuador])

    def atirar(
        self, uniq: str, lado: str, instantes: list[float], receita: tv.Receita,
        estado_de: Any = _xbox,
    ) -> None:
        for t in instantes:
            self.motor.anotar(tv.Evento(t, uniq, tv.TIPO_DEDO, lado))
            self.motor.tique(t + 0.001, estado_de, receita)

    def de(self, uniq: str, lado: str | None = None) -> list[bytes]:
        disco = None if lado is None else {DIREITO: "right", ESQUERDO: "left"}[lado]
        return [b for u, d, b in self.blocos if u == uniq and (disco is None or d == disco)]


