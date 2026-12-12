from __future__ import annotations

from typing import Any


from hefesto_dualsense4unix.daemon.ganho_da_haptica import GanhoDaHaptica
from hefesto_dualsense4unix.integrations.haptica_do_cabo import HapticaDoCabo, RotaDoCabo
from hefesto_dualsense4unix.profiles.schema import (
    ControllerOverrides,
    ControllerRumbleOverride,
)
from tests.unit import pactl_json_de_mentira as pj
from tests.unit import apoio_no_modo_xbox_a_haptica_fina as xbox
from tests.unit.apoio_cada_motor_tem_o_seu_multiplicador import (
    BRANCO,
    PRETO,
)

MARCA = {BRANCO: "APARELHOBRANCO", PRETO: "APARELHOPRETO"}


class _Lacos:
    def __init__(self) -> None:
        self.ligados: set[str] = set()

    def ligar(self, chave: str, **_k: Any) -> bool:
        self.ligados.add(chave)
        return True

    def esta_ligado(self, chave: str) -> bool:
        return chave in self.ligados

    def desligar(self, chave: str) -> None:
        self.ligados.discard(chave)


class _CaboDeMentira:
    def __init__(self) -> None:
        self.escritas: list[list[str]] = []
        self.cabo = HapticaDoCabo(
            _Lacos(), indice_do_fluxo=lambda no: no, pactl=self._pactl
        )

    def _pactl(self, argv: list[str]) -> str | None:
        if not pj.o_pactl_aceita_os_volumes(argv[3:]):
            return None
        self.escritas.append(list(argv))
        return ""

    def volta(self, dono: GanhoDaHaptica, uniqs: list[str]) -> None:
        from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod

        rotas = {
            MARCA[u]: RotaDoCabo(captura=f"c{u}", destino=f"d{u}", dono=u) for u in uniqs
        }
        original, mod.GANHO = mod.GANHO, dono
        try:
            ganhos = mod.AltoFalanteSubsystem._ganhos_das_rotas(rotas)
        finally:
            mod.GANHO = original
        self.cabo.casar(rotas, ganhos)

    def motores(self, uniq: str) -> list[float]:
        do_laco = [e for e in self.escritas if MARCA[uniq].lower() in e[2]]
        assert do_laco, f"o laço de {uniq} não recebeu volume nenhum"
        return [round(float(v.rstrip("%")) / (100.0 if v.endswith("%") else 1.0), 3)
                for v in do_laco[-1][5:7]]


def _dono(**pcts: int) -> GanhoDaHaptica:
    dono = GanhoDaHaptica()
    nomes = {"branco": BRANCO, "preto": PRETO}
    dono.ler_do_perfil({
        nomes[k]: ControllerOverrides(rumble=ControllerRumbleOverride(haptica=v))
        for k, v in pcts.items()
    })
    return dono


mesa = xbox.mesa


