from __future__ import annotations

from dataclasses import dataclass

RELATORIO_DO_CABO, RELATORIO_DO_RADIO = 0x02, 0x31
COMECO_DO_COMUM = {RELATORIO_DO_CABO: 1, RELATORIO_DO_RADIO: 3}
VIBRACAO_COMPATIVEL, SELECAO_DA_HAPTICA, VIBRACAO_NOVA = 0x01, 0x02, 0x04
ONDE_ESTA_O_FLAG2 = 38
PELOS_BYTES, PELO_SOM = "bytes", "som"
FUNDO_DE_ESCALA = 1.0


@dataclass(frozen=True)
class Sentido:
    instante: float
    modo: str
    motor_direito: float
    motor_esquerdo: float
    cortou: bool = False

    @property
    def vibra(self) -> bool:
        return self.motor_direito > 0.0 or self.motor_esquerdo > 0.0


def obedece_aos_bytes(flags0: int, flag2: int) -> bool:
    return bool(flags0 & SELECAO_DA_HAPTICA) and bool(flags0 & VIBRACAO_COMPATIVEL or flag2 & VIBRACAO_NOVA)


class Corpo:
    def __init__(self) -> None:
        self._modo = PELO_SOM
        self._bytes = (0, 0)
        self._som = (0.0, 0.0)
        self._agora = 0.0
        self.historia: list[Sentido] = []

    def escrito(self, instante: float, dados: bytes) -> Sentido | None:
        comeco = COMECO_DO_COMUM.get(dados[0]) if dados else None
        if comeco is None or len(dados) < comeco + 4:
            return None
        flags0, direito, esquerdo = dados[comeco], dados[comeco + 2], dados[comeco + 3]
        flag2 = dados[comeco + ONDE_ESTA_O_FLAG2] if len(dados) > comeco + ONDE_ESTA_O_FLAG2 else 0
        com_os_bits = obedece_aos_bytes(flags0, flag2)
        self._modo = PELOS_BYTES if com_os_bits else PELO_SOM
        self._bytes = (direito, esquerdo) if com_os_bits else (0, 0)
        return self._anotar(instante)

    def som_dos_motores(self, instante: float, pico_direito: float, pico_esquerdo: float) -> Sentido:
        self._som = (abs(pico_direito), abs(pico_esquerdo))
        return self._anotar(instante)

    def _anotar(self, instante: float) -> Sentido:
        self._agora = instante
        if self._modo == PELOS_BYTES:
            sentido = Sentido(instante, PELOS_BYTES, self._bytes[0] / 255.0, self._bytes[1] / 255.0)
        else:
            sentido = Sentido(
                instante, PELO_SOM,
                min(FUNDO_DE_ESCALA, self._som[0]), min(FUNDO_DE_ESCALA, self._som[1]),
                cortou=max(self._som) > FUNDO_DE_ESCALA,
            )
        self.historia.append(sentido)
        return sentido

    def vibrou_entre(self, de: float, ate: float) -> bool:
        antes = [s for s in self.historia if s.instante < de][-1:]
        return any(s.vibra for s in [*antes, *(s for s in self.historia if de <= s.instante <= ate)])


def sentir(escritos: list[tuple[float, bytes]]) -> Corpo:
    corpo = Corpo()
    for instante, dados in escritos:
        corpo.escrito(instante, dados)
    return corpo
