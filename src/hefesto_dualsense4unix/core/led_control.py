from __future__ import annotations

import colorsys
from collections.abc import Iterable
from dataclasses import dataclass

RGB = tuple[int, int, int]


PISO_DO_BRILHO = 0.20


def fator_do_brilho(brilho: float) -> float:
    if brilho <= 0.0:
        return 0.0
    if brilho >= 1.0:
        return brilho
    return round(PISO_DO_BRILHO + (1.0 - PISO_DO_BRILHO) * brilho, 9)


def _escala_crua(rgb: RGB, fator: float) -> RGB:
    r, g, b = rgb
    return (
        max(0, min(255, int(r * fator))),
        max(0, min(255, int(g * fator))),
        max(0, min(255, int(b * fator))),
    )


@dataclass(frozen=True)
class LedSettings:
    lightbar: RGB
    brightness_level: float = 1.0
    player_leds: tuple[bool, bool, bool, bool, bool] = (False, False, False, False, False)
    mic_led: bool = False

    def __post_init__(self) -> None:
        if len(self.lightbar) != 3:
            raise ValueError(f"lightbar precisa 3 componentes, recebeu {len(self.lightbar)}")
        for idx, v in enumerate(self.lightbar):
            if not (0 <= v <= 255):
                raise ValueError(f"lightbar[{idx}] fora de byte: {v}")
        if not (0.0 <= self.brightness_level <= 1.0):
            raise ValueError(
                f"brightness_level fora de [0.0, 1.0]: {self.brightness_level}"
            )

    def apply_brightness(self, level: float) -> LedSettings:
        scaled = _escala_crua(self.lightbar, fator_do_brilho(level))
        return LedSettings(
            lightbar=scaled,
            brightness_level=self.brightness_level,
            player_leds=self.player_leds,
            mic_led=self.mic_led,
        )


def player_bitmask(leds: tuple[bool, bool, bool, bool, bool]) -> int:
    value = 0
    for idx, on in enumerate(leds):
        if on:
            value |= 1 << idx
    return value


_PLAYER_LED_PATTERNS: dict[int, tuple[bool, bool, bool, bool, bool]] = {
    1: (False, False, True, False, False),
    2: (False, True, False, True, False),
    3: (True, False, True, False, True),
    4: (True, True, False, True, True),
    5: (True, True, True, True, True),
    6: (True, False, False, False, True),
    7: (False, True, True, True, False),
    8: (True, True, True, False, False),
}

_PLAYER_LED_OVERFLOW = (True, False, True, True, False)


BRILHOS_DAS_LUZES: dict[str, int] = {"fraco": 2, "medio": 1, "forte": 0}

BRILHO_DAS_LUZES_PADRAO = "fraco"


def degrau_do_brilho_das_luzes(nome: str | None) -> int:
    if nome is None:
        nome = BRILHO_DAS_LUZES_PADRAO
    try:
        return BRILHOS_DAS_LUZES[nome]
    except KeyError as erro:
        raise ValueError(
            f"brilho das luzes de número desconhecido: {nome!r} "
            f"(as palavras são {', '.join(BRILHOS_DAS_LUZES)})"
        ) from erro


def player_led_pattern(index: int) -> tuple[bool, bool, bool, bool, bool]:
    return _PLAYER_LED_PATTERNS.get(index, _PLAYER_LED_OVERFLOW)


_PLAYER_SLOT_COLORS: dict[int, RGB] = {
    1: (0, 0, 255),
    2: (255, 0, 0),
    3: (0, 255, 0),
    4: (255, 0, 128),
    5: (255, 255, 0),
    6: (0, 255, 255),
    7: (255, 128, 0),
    8: (128, 0, 255),
}


def cor_automatica(numero: int | None, tom_do_plastico: RGB | None) -> RGB:
    if tom_do_plastico is not None:
        return tom_do_plastico
    return player_slot_color(numero if numero is not None else 0)


def player_slot_color(slot: int) -> RGB:
    return _PLAYER_SLOT_COLORS.get(slot, (255, 255, 255))


LUZ_DA_COR_FORTE = 0.65


def cor_forte(rgb: Iterable[int]) -> RGB:
    r, g, b = (max(0, min(255, int(c))) / 255 for c in tuple(rgb)[:3])
    matiz, _luz, saturacao = colorsys.rgb_to_hls(r, g, b)
    if saturacao <= 0.0:
        return (255, 255, 255)
    return tuple(round(c * 255) for c in colorsys.hls_to_rgb(  # type: ignore[return-value]
        matiz, LUZ_DA_COR_FORTE, 1.0))


def luz_forte_lida(controller: object, uniq: str) -> str:
    ler = getattr(controller, "resolved_led_for", None)
    try:
        cor = ler(uniq, camadas=False) if callable(ler) else None
    except Exception:
        cor = None
    if not cor or not any(cor):
        return ""
    r, g, b = cor_forte(cor)
    return f"#{r:02x}{g:02x}{b:02x}"


def luzes_do_numero_lidas(controller: object, uniq: str | None) -> list[bool] | None:
    ler = getattr(controller, "resolved_player_leds_for", None)
    try:
        bits = ler(uniq, incluir_coop=True) if callable(ler) and uniq else None
    except Exception:
        bits = None
    if not isinstance(bits, (tuple, list)) or len(bits) != 5:
        return None
    return [bool(b) for b in bits]


def luzes_lidas(controller: object, uniq: str | None) -> dict[str, object]:
    forte = luz_forte_lida(controller, uniq) if uniq else ""
    return {"luz_forte_do_jogador": forte or None,
            "luzes_do_numero": luzes_do_numero_lidas(controller, uniq)}


DA_PALETA = "paleta"
DO_BROADCAST = "todos"
DO_GLOBAL = "global"
DA_MAO = "mao"
LEGADO = "legado"

_APAGADA: RGB = (0, 0, 0)


@dataclass(frozen=True)
class PecaDaMesa:
    uniq: str
    pedida: RGB | None
    do_numero: RGB | None
    procedencia: object = LEGADO
    numero: int | None = None
    brilho: float | None = None
    do_plastico: RGB | None = None

    @property
    def automatica(self) -> RGB | None:
        return self.do_plastico if self.do_plastico is not None else self.do_numero


def _e_fossil(peca: PecaDaMesa, numeros: set[RGB]) -> bool:
    if isinstance(peca.procedencia, int):
        return False
    if peca.procedencia is not LEGADO or peca.pedida is None:
        return False
    proprias = (peca.do_plastico, peca.do_numero)
    if any(p is not None and _mesmo_tom(peca.pedida, p, vizinhanca=False)
           for p in proprias):
        return False
    return any(_mesmo_tom(peca.pedida, numero, vizinhanca=False) for numero in numeros)


def _acende_o_tom(acesa: RGB, tom: RGB) -> bool:
    baixo, alto = 0.0, 1.0
    for luz, canal in zip(acesa, tom, strict=True):
        if canal == 0:
            if luz != 0:
                return False
            continue
        baixo = max(baixo, luz / canal)
        alto = min(alto, (luz + 1) / canal)
    if baixo > alto:
        return False
    return _escala_crua(tom, (baixo + alto) / 2) == acesa


def _mesmo_tom(a: RGB, b: RGB, *, vizinhanca: bool = True) -> bool:
    if a == b:
        return True
    if a == _APAGADA or b == _APAGADA:
        return False
    tons_a, tons_b = _tons_da_paleta(a), _tons_da_paleta(b)
    if len(tons_a) > 1 or len(tons_b) > 1:
        return False
    if tons_a and tons_b:
        return tons_a == tons_b
    if _acende_o_tom(a, b) or _acende_o_tom(b, a):
        return True
    if not vizinhanca:
        return False
    return _vizinhos(a, b)


LIMIAR_DE_MATIZ = 15.0
LIMIAR_DE_SATURACAO = 0.25
SATURACAO_NEUTRA_DA_LUZ = 0.15


def _vizinhos(a: RGB, b: RGB) -> bool:
    ha, sa, _va = colorsys.rgb_to_hsv(*(c / 255 for c in a))
    hb, sb, _vb = colorsys.rgb_to_hsv(*(c / 255 for c in b))
    neutra_a = sa < SATURACAO_NEUTRA_DA_LUZ
    neutra_b = sb < SATURACAO_NEUTRA_DA_LUZ
    if neutra_a or neutra_b:
        return neutra_a and neutra_b
    distancia = abs(ha - hb) * 360.0
    distancia = min(distancia, 360.0 - distancia)
    return distancia < LIMIAR_DE_MATIZ and abs(sa - sb) < LIMIAR_DE_SATURACAO


def _tons_da_paleta(luz: RGB) -> tuple[RGB, ...]:
    return tuple(t for t in _PLAYER_SLOT_COLORS.values() if _acende_o_tom(luz, t))


def _ja_acesa(luz: RGB, acesas: Iterable[RGB], *, vizinhanca: bool = True) -> bool:
    return any(_mesmo_tom(luz, outra, vizinhanca=vizinhanca) for outra in acesas)


def _automaticas(mesa: list[PecaDaMesa]) -> set[RGB]:
    return {
        peca.automatica for peca in mesa
        if peca.automatica is not None and peca.automatica != _APAGADA
    }


def fosseis(mesa: list[PecaDaMesa]) -> frozenset[str]:
    numeros = _automaticas(mesa)
    return frozenset(peca.uniq for peca in mesa if _e_fossil(peca, numeros))


def _na_escala(tom: RGB, brilho: float | None) -> RGB:
    if brilho is None:
        return tom
    return LedSettings(lightbar=tom).apply_brightness(brilho).lightbar


def reescalar(
    acesa: RGB, de: float, para: float, extras: tuple[RGB, ...] = ()
) -> RGB:
    if de > 0.0:
        candidatos = dict.fromkeys((*_PLAYER_SLOT_COLORS.values(), *extras))
        tons = [t for t in candidatos if _na_escala(t, de) == acesa]
        if len(tons) == 1:
            return _na_escala(tons[0], para)
    fator = fator_do_brilho(para) / fator_do_brilho(de) if de > 0.0 else 0.0
    return _escala_crua(acesa, fator)


def cores_sem_colisao(mesa: list[PecaDaMesa]) -> dict[str, RGB]:
    numeros = _automaticas(mesa)
    tomadas: dict[RGB, str] = {}
    saida: dict[str, RGB] = {}
    do_global: list[PecaDaMesa] = []

    paleta = tuple(_PLAYER_SLOT_COLORS.values())
    ficam: list[tuple[str, RGB]] = [
        (peca.uniq, peca.pedida) for peca in mesa
        if peca.pedida is not None and peca.pedida != _APAGADA
        and not _e_fossil(peca, numeros)
    ]

    def _tomado(acesa: RGB, tons: tuple[RGB, ...], uniq: str) -> bool:
        acesas = [*tomadas, *(luz for dono, luz in ficam if dono != uniq)]
        if _ja_acesa(acesa, acesas):
            return True
        return any(
            _acende_o_tom(luz, tom)
            for luz in acesas
            for tom in tons
        )

    escolhas_que_ficam: list[tuple[str, RGB]] = [
        (peca.uniq, peca.pedida) for peca in mesa
        if peca.pedida is not None and peca.pedida != _APAGADA
        and peca.procedencia is not DA_PALETA and peca.procedencia is not DO_GLOBAL
        and not _e_fossil(peca, numeros)
    ]

    def _repetida(peca: PecaDaMesa) -> bool:
        assert peca.pedida is not None
        if peca.procedencia is not DA_PALETA:
            return _ja_acesa(peca.pedida, tomadas, vizinhanca=False)
        if _ja_acesa(peca.pedida, tomadas):
            return True
        return _ja_acesa(
            peca.pedida,
            (luz for dono, luz in escolhas_que_ficam if dono != peca.uniq),
            vizinhanca=peca.do_plastico is not None,
        )

    def _primeiro_tom_livre(peca: PecaDaMesa) -> RGB | None:
        candidatas: list[tuple[RGB, tuple[RGB, ...]]] = []
        if peca.do_plastico is not None:
            candidatas.append((peca.do_plastico, ()))
        if peca.do_numero is not None:
            tons = tuple(t for t in paleta if _acende_o_tom(peca.do_numero, t))
            candidatas.append((peca.do_numero, tons))
        candidatas.extend((_na_escala(t, peca.brilho), (t,)) for t in paleta)
        for acesa, tons in candidatas:
            if acesa == _APAGADA:
                continue
            if not _tomado(acesa, tons, peca.uniq):
                return acesa
        return None

    def _acomodar(peca: PecaDaMesa, pedida: RGB) -> None:
        nova = _primeiro_tom_livre(peca)
        if nova is None:
            tomadas.setdefault(pedida, peca.uniq)
            return
        saida[peca.uniq] = nova
        tomadas[nova] = peca.uniq

    for peca in mesa:
        if peca.pedida is None:
            continue
        saida[peca.uniq] = peca.pedida
        if peca.pedida == _APAGADA:
            continue
        if peca.procedencia is DO_GLOBAL:
            do_global.append(peca)
            continue
        if peca.procedencia is DO_BROADCAST:
            tomadas.setdefault(peca.pedida, peca.uniq)
            continue
        if _e_fossil(peca, numeros) or _repetida(peca):
            _acomodar(peca, peca.pedida)
            continue
        tomadas.setdefault(peca.pedida, peca.uniq)

    for peca in do_global:
        pedida = peca.pedida
        if pedida is None or not _ja_acesa(pedida, tomadas):
            continue
        _acomodar(peca, pedida)
    return saida


def off() -> LedSettings:
    return LedSettings(lightbar=(0, 0, 0))


PRETO: RGB = (0, 0, 0)


def cor_escolhida(rgb: RGB | None) -> RGB | None:
    if rgb is None:
        return None
    return None if tuple(rgb) == PRETO else rgb


def hex_to_rgb(hex_str: str) -> RGB:
    s = hex_str.strip().lstrip("#")
    if len(s) != 6:
        raise ValueError(f"hex_to_rgb espera formato RRGGBB, recebeu: {hex_str!r}")
    try:
        r = int(s[0:2], 16)
        g = int(s[2:4], 16)
        b = int(s[4:6], 16)
    except ValueError as exc:
        raise ValueError(f"hex_to_rgb: componente não numérico em {hex_str!r}") from exc
    return (r, g, b)


__all__ = [
    "BRILHOS_DAS_LUZES",
    "BRILHO_DAS_LUZES_PADRAO",
    "DA_MAO",
    "DA_PALETA",
    "DO_BROADCAST",
    "DO_GLOBAL",
    "LEGADO",
    "PISO_DO_BRILHO",
    "PRETO",
    "RGB",
    "LedSettings",
    "PecaDaMesa",
    "cor_automatica",
    "cor_escolhida",
    "cor_forte",
    "cores_sem_colisao",
    "degrau_do_brilho_das_luzes",
    "fator_do_brilho",
    "fosseis",
    "hex_to_rgb",
    "luz_forte_lida",
    "off",
    "player_bitmask",
    "player_led_pattern",
    "player_slot_color",
    "reescalar",
]
