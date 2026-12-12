from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final, Literal, get_args

CENTRO: Final = 128
FormaDaCurva = Literal["linear", "precisa", "estavel", "digital"]
Eixo = Literal["lx", "ly", "rx", "ry"]
Mao = Literal["esquerda", "direita"]
CURVAS: Final[tuple[str, ...]] = get_args(FormaDaCurva)
EIXOS: Final[tuple[str, ...]] = get_args(Eixo)
MAOS: Final[tuple[str, ...]] = get_args(Mao)

FAIXA_DA_ZONA_MORTA: Final = (0, 50)
FAIXA_DA_ZONA_EXTERNA: Final = (0, 30)
FAIXA_DA_SENSIBILIDADE: Final = (50, 150)
FAIXA_DO_GATILHO: Final = (0, 40)

CAMPOS: Final[tuple[str, ...]] = (
    "zona_morta", "zona_externa", "curva", "sensibilidade", "inverter", "trocar",
    "mao",
    "gatilho_inicio", "gatilho_fim", "trocar_com",
)
TETO_DO_GESTO: Final = 2

_ATRIBUTO_DA_MESA: Final = "_curva_do_analogico_da_mesa"
_ATRIBUTO_POR_PECA: Final = "_curva_do_analogico_por_peca"
_ATRIBUTO_DO_GESTO: Final = "_curva_do_analogico_gesto"


@dataclass(frozen=True, slots=True)
class Curva:
    zona_interna: float = 0.0
    zona_externa: float = 0.0
    forma: str = "linear"
    sensibilidade: float = 1.0
    inverter: frozenset[str] = frozenset()
    trocar: bool = False
    mao: str | None = None
    gatilho_inicio: float = 0.0
    gatilho_fim: float = 0.0
    trocar_com: tuple[str, ...] = ()

    @property
    def troca(self) -> bool:
        return self.trocar or self.mao == "direita"

    @property
    def molda(self) -> bool:
        return (
            self.zona_interna > 0 or self.zona_externa > 0
            or self.forma != "linear" or self.sensibilidade != 1.0
        )

    @property
    def algum(self) -> bool:
        return (
            self.molda or bool(self.inverter) or self.troca
            or self.gatilho_inicio > 0 or self.gatilho_fim > 0 or self.mao is not None
            or bool(self.trocar_com)
        )


def recusar(trocar: object, mao: object) -> str:
    if mao and trocar:
        return f"a mão {mao} é uma predefinição que já decide a troca dos analógicos"
    return ""


def escritos(secao: object) -> dict[str, Any]:
    if secao is None:
        return {}
    dito = getattr(secao, "model_fields_set", None)
    nomes = CAMPOS if dito is None else tuple(n for n in CAMPOS if n in dito)
    return {n: getattr(secao, n) for n in nomes if hasattr(secao, n)}


def campos_juntos(secao: object, secao_da_peca: object = None) -> dict[str, Any]:
    da_peca_ = escritos(secao_da_peca)
    campos = {**escritos(secao), **da_peca_}
    if recusar(campos.get("trocar"), campos.get("mao")):
        return da_peca_
    return campos


def _pct(valor: object, faixa: tuple[int, int], padrao: int = 0) -> float:
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        valor = padrao
    return min(max(int(valor), faixa[0]), faixa[1]) / 100.0


def montar(secao: object, secao_da_peca: object = None) -> Curva | None:
    campos = campos_juntos(secao, secao_da_peca)
    if not campos:
        return None
    forma = str(campos.get("curva") or "linear")
    mao = campos.get("mao")
    curva = Curva(
        zona_interna=_pct(campos.get("zona_morta"), FAIXA_DA_ZONA_MORTA),
        zona_externa=_pct(campos.get("zona_externa"), FAIXA_DA_ZONA_EXTERNA),
        forma=forma if forma in CURVAS else "linear",
        sensibilidade=_pct(campos.get("sensibilidade"), FAIXA_DA_SENSIBILIDADE, 100),
        inverter=frozenset(n for n in (campos.get("inverter") or ()) if n in EIXOS),
        trocar=campos.get("trocar") is True,
        mao=str(mao) if mao in MAOS else None,
        gatilho_inicio=_pct(campos.get("gatilho_inicio"), FAIXA_DO_GATILHO),
        gatilho_fim=_pct(campos.get("gatilho_fim"), FAIXA_DO_GATILHO),
        trocar_com=_gesto(campos.get("trocar_com")),
    )
    return curva if curva.algum else None


def _gesto(valor: object) -> tuple[str, ...]:
    from hefesto_dualsense4unix.core.remapeamento_de_botao import REMAPEAVEIS

    nomes = valor if isinstance(valor, list | tuple) else ()
    return tuple(dict.fromkeys(n for n in nomes if n in REMAPEAVEIS))[:TETO_DO_GESTO]


def _forma(forma: str, t: float) -> float:
    if forma == "precisa":
        return t * t
    if forma == "estavel":
        return t * t * (3.0 - 2.0 * t)
    if forma == "digital":
        return 1.0 if t >= 0.5 else 0.0
    return t


def _para_fracao(valor: int) -> float:
    return (valor - CENTRO) / (127.0 if valor >= CENTRO else 128.0)


def _para_byte(fracao: float) -> int:
    byte = CENTRO + round(fracao * (127.0 if fracao >= 0 else 128.0))
    return min(max(byte, 0), 255)


def moldar(curva: Curva, x: int, y: int) -> tuple[int, int]:
    if not curva.molda:
        return x, y
    fx, fy = _para_fracao(x), _para_fracao(y)
    modulo = math.hypot(fx, fy)
    if modulo <= curva.zona_interna or modulo == 0.0:
        return CENTRO, CENTRO
    util = 1.0 - curva.zona_interna - curva.zona_externa
    t = min(max((modulo - curva.zona_interna) / util, 0.0), 1.0) if util > 0 else 1.0
    saida = min(_forma(curva.forma, t) * curva.sensibilidade, 1.0)
    return _para_byte(fx / modulo * saida), _para_byte(fy / modulo * saida)


def _invertido(valor: int) -> int:
    return min(2 * CENTRO - valor, 255)


def gatilho(curva: Curva, valor: int) -> int:
    if curva.gatilho_inicio <= 0 and curva.gatilho_fim <= 0:
        return valor
    inicio = curva.gatilho_inicio * 255.0
    fim = 255.0 - curva.gatilho_fim * 255.0
    if valor <= inicio:
        return 0
    if valor >= fim:
        return 255
    return min(max(round((valor - inicio) * 255.0 / (fim - inicio)), 0), 255)


def inverter_e_trocar(
    curva: Curva, lx: int, ly: int, rx: int, ry: int, segurado: bool = False,
) -> tuple[int, int, int, int]:
    if curva.inverter:
        lx = _invertido(lx) if "lx" in curva.inverter else lx
        ly = _invertido(ly) if "ly" in curva.inverter else ly
        rx = _invertido(rx) if "rx" in curva.inverter else rx
        ry = _invertido(ry) if "ry" in curva.inverter else ry
    if curva.troca != segurado:
        return rx, ry, lx, ly
    return lx, ly, rx, ry


def chave(uniq: object) -> str:
    return "".join(c for c in str(uniq or "").lower() if c in "0123456789abcdef")


def definir_ativo(
    dono: object,
    mesa: Curva | None,
    por_peca: Mapping[str, Curva | None] | None = None,
) -> None:
    if dono is None:
        return
    setattr(dono, _ATRIBUTO_DA_MESA, mesa)
    limpo = {chave(k): v for k, v in (por_peca or {}).items() if chave(k)}
    setattr(dono, _ATRIBUTO_POR_PECA, MappingProxyType(limpo))
    esquecer_o_gesto(dono)


def com_gesto(dono: object) -> bool:
    mesa = getattr(dono, _ATRIBUTO_DA_MESA, None)
    if isinstance(mesa, Curva) and mesa.trocar_com:
        return True
    mapa = getattr(dono, _ATRIBUTO_POR_PECA, None)
    return isinstance(mapa, Mapping) and any(
        isinstance(v, Curva) and v.trocar_com for v in mapa.values())


def andar_o_gesto(dono: object, uniq: object, apertados: frozenset[str], agora: float) -> None:
    from hefesto_dualsense4unix.core import troca_do_analogico as troca

    curva = da_peca(dono, uniq)
    if dono is None or curva is None or not curva.trocar_com:
        return
    gestos = getattr(dono, _ATRIBUTO_DO_GESTO, None)
    if not isinstance(gestos, dict):
        gestos = {}
        setattr(dono, _ATRIBUTO_DO_GESTO, gestos)
    k = chave(uniq)
    passo = gestos.setdefault(k, [troca.Troca(), False])
    gesto = troca.Gesto(acorde=curva.trocar_com, consome=False)
    passo[1] = passo[0].passo(gesto, apertados, agora).trocado


def segurado(dono: object, uniq: object) -> bool:
    gestos = getattr(dono, _ATRIBUTO_DO_GESTO, None)
    if not isinstance(gestos, dict):
        return False
    passo = gestos.get(chave(uniq))
    return bool(passo and passo[1])


def esquecer_o_gesto(dono: object, uniq: object = None) -> None:
    gestos = getattr(dono, _ATRIBUTO_DO_GESTO, None)
    if not isinstance(gestos, dict):
        return
    if uniq is None:
        gestos.clear()
    else:
        gestos.pop(chave(uniq), None)


def da_peca(dono: object, uniq: object) -> Curva | None:
    mapa = getattr(dono, _ATRIBUTO_POR_PECA, None)
    if isinstance(mapa, Mapping) and uniq:
        k = chave(uniq)
        if k in mapa:
            valor = mapa[k]
            return valor if isinstance(valor, Curva) and valor.algum else None
    mesa = getattr(dono, _ATRIBUTO_DA_MESA, None)
    return mesa if isinstance(mesa, Curva) and mesa.algum else None


def alguma(dono: object) -> bool:
    mesa = getattr(dono, _ATRIBUTO_DA_MESA, None)
    if isinstance(mesa, Curva) and mesa.algum:
        return True
    mapa = getattr(dono, _ATRIBUTO_POR_PECA, None)
    return isinstance(mapa, Mapping) and any(
        isinstance(v, Curva) and v.algum for v in mapa.values())


def moldar_o_fisico(
    dono: object, uniq: object, lx: int, ly: int, rx: int, ry: int
) -> tuple[int, int, int, int]:
    curva = da_peca(dono, uniq)
    if curva is None:
        return lx, ly, rx, ry
    return (*moldar(curva, lx, ly), *moldar(curva, rx, ry))


def entregar(
    dono: object, uniq: object, lx: int, ly: int, rx: int, ry: int, l2: int, r2: int
) -> tuple[int, int, int, int, int, int]:
    curva = da_peca(dono, uniq)
    if curva is None:
        return lx, ly, rx, ry, l2, r2
    lx, ly, rx, ry = inverter_e_trocar(
        curva, lx, ly, rx, ry, bool(curva.trocar_com) and segurado(dono, uniq))
    return lx, ly, rx, ry, gatilho(curva, l2), gatilho(curva, r2)


def lado_do_giro(dono: object, uniq: object, destino: str) -> str:
    from hefesto_dualsense4unix.core.roteador_de_movimento import (
        DESTINO_ANALOGICO_DIREITO,
        DESTINO_ANALOGICO_ESQUERDO,
    )

    if destino not in (DESTINO_ANALOGICO_DIREITO, DESTINO_ANALOGICO_ESQUERDO):
        return destino
    curva = da_peca(dono, uniq)
    if curva is None or curva.mao is None:
        return destino
    invertido = curva.troca != (bool(curva.trocar_com) and segurado(dono, uniq))
    return DESTINO_ANALOGICO_ESQUERDO if invertido else DESTINO_ANALOGICO_DIREITO


LIMIAR_DO_DESVIO: Final = 3.0
MARGEM_DA_ZONA_MORTA: Final = 2
PERCENTIL_DO_REPOUSO: Final = 0.95
GATILHO_NO_FIM: Final = 255
BOTOES_DO_TESTE: Final[tuple[str, ...]] = (
    "cross", "circle", "triangle", "square", "l1", "r1", "l2_btn", "r2_btn", "create",
    "options", "ps", "l3", "r3", "dpad_up", "dpad_down", "dpad_left", "dpad_right",
)


def desvio_do_repouso(amostras: Iterable[tuple[int, int]]) -> float | None:
    raios = sorted(
        math.hypot(_para_fracao(x), _para_fracao(y)) * 100.0 for x, y in amostras
    )
    if not raios:
        return None
    return raios[min(int(len(raios) * PERCENTIL_DO_REPOUSO), len(raios) - 1)]


def proposta_de_zona_morta(desvio: float | None) -> int | None:
    if desvio is None or desvio < LIMIAR_DO_DESVIO:
        return None
    return min(math.ceil(desvio) + MARGEM_DA_ZONA_MORTA, FAIXA_DA_ZONA_MORTA[1])


def curso_do_gatilho(amostras: Iterable[int]) -> int:
    return max((min(max(int(v), 0), GATILHO_NO_FIM) for v in amostras), default=0)


def botoes_vistos(apertos: Iterable[Iterable[str]]) -> tuple[int, int]:
    vistos: set[str] = set()
    for aperto in apertos:
        vistos.update(b for b in aperto if b in BOTOES_DO_TESTE)
    return len(vistos), len(BOTOES_DO_TESTE)


__all__ = [
    "BOTOES_DO_TESTE",
    "CAMPOS",
    "CURVAS",
    "EIXOS",
    "GATILHO_NO_FIM",
    "LIMIAR_DO_DESVIO",
    "MAOS",
    "MARGEM_DA_ZONA_MORTA",
    "Curva",
    "Eixo",
    "FormaDaCurva",
    "alguma",
    "andar_o_gesto",
    "botoes_vistos",
    "campos_juntos",
    "com_gesto",
    "curso_do_gatilho",
    "da_peca",
    "definir_ativo",
    "desvio_do_repouso",
    "entregar",
    "esquecer_o_gesto",
    "gatilho",
    "inverter_e_trocar",
    "lado_do_giro",
    "moldar",
    "moldar_o_fisico",
    "montar",
    "proposta_de_zona_morta",
    "recusar",
]
