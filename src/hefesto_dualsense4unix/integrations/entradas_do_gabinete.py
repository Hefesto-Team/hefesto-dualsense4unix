from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.utils.texto_do_sysfs import ler_texto

RAIZ_USB_PADRAO = "/sys/bus/usb/devices"

ESTADO_VAZIO = "not attached"


VELOCIDADE_SUPERSPEED_MBPS = 5000.0

_NO_DE_ENTRADA = re.compile(r"^(usb[0-9]+|[0-9]+-[0-9]+(?:\.[0-9]+)*)-port([0-9]+)$")

_NOME_DE_APARELHO = re.compile(r"^[0-9]+-[0-9]+(?:\.[0-9]+)*$")

_HUB_RAIZ = re.compile(r"^usb([0-9]+)$")

_CONECTOR = re.compile(r"^port[0-9]+$")

_PAPEL_VIGENTE = re.compile(r"\[([a-z]+)\]")

PAPEL_QUE_RECEBE = "sink"


@dataclass(frozen=True)
class NoDeEntrada:
    no: str
    caminho_sysfs: str
    hub: str
    numero: int
    estado: str = ""
    tipo_de_encaixe: str = ""
    painel: str = ""
    posicao_horizontal: str = ""
    posicao_vertical: str = ""
    par: str = ""
    conector: str = ""
    aparelho: str = ""
    velocidade_mbps: float = 0.0
    excesso_de_corrente: int | None = None
    carregando: bool = False

    @property
    def vazio(self) -> bool:
        return self.estado == ESTADO_VAZIO


@dataclass(frozen=True)
class Furo:
    nos: tuple[str, ...] = ()
    entradas: tuple[NoDeEntrada, ...] = field(default_factory=tuple)
    aparelho: str = ""
    painel: str = ""
    tipo_de_encaixe: str = ""

    @property
    def vazio(self) -> bool:
        return bool(self.entradas) and all(e.vazio for e in self.entradas)

    @property
    def rapido(self) -> bool | None:
        if any(e.velocidade_mbps >= VELOCIDADE_SUPERSPEED_MBPS for e in self.entradas):
            return True
        if all(e.velocidade_mbps <= 0 for e in self.entradas):
            return None
        return False

    @property
    def usb_c(self) -> bool:
        return any(e.conector for e in self.entradas)

    @property
    def carregando(self) -> bool:
        return any(e.carregando for e in self.entradas)


def listar_entradas(
    *,
    raiz_usb: str = RAIZ_USB_PADRAO,
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
    real: Callable[[str], str] = os.path.realpath,
) -> tuple[NoDeEntrada, ...]:
    leitor = ler_texto if ler is None else ler
    try:
        nomes = sorted(listar(raiz_usb))
    except OSError:
        return ()

    velocidades = _velocidade_por_hub(nomes, raiz_usb, leitor=leitor, real=real)
    achados: dict[str, NoDeEntrada] = {}
    for interface in (nome for nome in nomes if ":" in nome):
        caminho_da_interface = real(os.path.join(raiz_usb, interface))
        try:
            filhos = listar(caminho_da_interface)
        except OSError:
            continue
        for filho in filhos:
            casado = _NO_DE_ENTRADA.match(filho)
            if casado is None or filho in achados:
                continue
            achados[filho] = _ler_um_no(
                filho,
                os.path.join(caminho_da_interface, filho),
                hub=casado.group(1),
                numero=int(casado.group(2)),
                velocidades=velocidades,
                leitor=leitor,
                real=real,
            )
    return tuple(sorted(achados.values(), key=lambda no: _ordem_do_no(no.no)))


def furos(entradas: Sequence[NoDeEntrada]) -> tuple[Furo, ...]:
    ordenadas = sorted(entradas, key=lambda no: _ordem_do_no(no.no))
    dono = {entrada.no: entrada.no for entrada in ordenadas}

    def raiz(no: str) -> str:
        while dono[no] != no:
            dono[no] = dono[dono[no]]
            no = dono[no]
        return no

    def juntar(um: str, outro: str) -> None:
        de_um, de_outro = raiz(um), raiz(outro)
        if de_um != de_outro:
            dono[de_outro] = de_um

    primeira_do_conector: dict[str, str] = {}
    for entrada in ordenadas:
        if entrada.par in dono:
            juntar(entrada.no, entrada.par)
        if entrada.conector:
            juntar(primeira_do_conector.setdefault(entrada.conector, entrada.no), entrada.no)
    grupos: dict[str, dict[str, NoDeEntrada]] = {}
    for entrada in ordenadas:
        grupos.setdefault(raiz(entrada.no), {}).setdefault(entrada.no, entrada)
    return tuple(_montar_furo(tuple(grupo.values())) for grupo in grupos.values())


def vazias(entradas: Sequence[NoDeEntrada]) -> tuple[Furo, ...]:
    return tuple(furo for furo in furos(entradas) if furo.vazio)


def com_a_usb_c(
    portas: Iterable[Any], entradas: Sequence[NoDeEntrada]
) -> list[Any]:
    buracos = furos(entradas)
    saida: list[Any] = []
    for porta in portas:
        if not isinstance(porta, Mapping):
            saida.append(porta)
            continue
        nos = set(porta.get("nos") or ())
        furo = next((f for f in buracos if nos & set(f.nos)), None)
        saida.append({**porta, "usb_c": bool(furo and furo.usb_c),
                      "carregando": bool(furo and furo.carregando)})
    return saida


def entrada_de(
    caminho: str,
    entradas: Sequence[NoDeEntrada],
    *,
    raiz_usb: str = RAIZ_USB_PADRAO,
    real: Callable[[str], str] = os.path.realpath,
) -> Furo | None:
    alvo = _alvo_do_link(
        os.path.join(raiz_usb, caminho), "port", _NO_DE_ENTRADA, real=real
    )
    if not alvo:
        alvo = next((e.no for e in entradas if e.aparelho == caminho), "")
    if not alvo:
        return None
    return next((furo for furo in furos(entradas) if alvo in furo.nos), None)


def _ler_um_no(
    nome: str,
    caminho: str,
    *,
    hub: str,
    numero: int,
    velocidades: dict[str, float],
    leitor: Callable[[str], str],
    real: Callable[[str], str],
) -> NoDeEntrada:
    conector = _alvo_do_link(caminho, "connector", _CONECTOR, real=real)
    return NoDeEntrada(
        no=nome,
        caminho_sysfs=caminho,
        hub=hub,
        numero=numero,
        estado=_campo(caminho, "state", leitor),
        tipo_de_encaixe=_campo(caminho, "connect_type", leitor),
        painel=_painel(_campo(caminho, "physical_location/panel", leitor)),
        posicao_horizontal=_campo(
            caminho, "physical_location/horizontal_position", leitor
        ),
        posicao_vertical=_campo(
            caminho, "physical_location/vertical_position", leitor
        ),
        par=_alvo_do_link(caminho, "peer", _NO_DE_ENTRADA, real=real),
        conector=conector,
        aparelho=_alvo_do_link(caminho, "device", _NOME_DE_APARELHO, real=real),
        velocidade_mbps=velocidades.get(hub, 0.0),
        excesso_de_corrente=_talvez_inteiro(
            _campo(caminho, "over_current_count", leitor)
        ),
        carregando=bool(conector) and _carrega(
            os.path.join(caminho, "connector"), conector, leitor
        ),
    )


def _carrega(porta: str, nome: str, ler: Callable[[str], str]) -> bool:
    papel = _campo(porta, "power_role", ler)
    casado = _PAPEL_VIGENTE.search(papel)
    vigente = casado.group(1) if casado else papel
    return vigente == PAPEL_QUE_RECEBE and bool(
        _campo(porta, f"{nome}-partner/uevent", ler)
    )


def _velocidade_por_hub(
    nomes: Sequence[str],
    raiz_usb: str,
    *,
    leitor: Callable[[str], str],
    real: Callable[[str], str],
) -> dict[str, float]:
    saida: dict[str, float] = {}
    for nome in nomes:
        if ":" in nome:
            continue
        bruto = _campo(real(os.path.join(raiz_usb, nome)), "speed", leitor)
        try:
            saida[nome] = float(bruto)
        except ValueError:
            continue
    return saida


def _montar_furo(grupo: Sequence[NoDeEntrada]) -> Furo:
    entradas = tuple(sorted(grupo, key=lambda no: _ordem_do_no(no.no)))
    return Furo(
        nos=tuple(entrada.no for entrada in entradas),
        entradas=entradas,
        aparelho=next((e.aparelho for e in entradas if e.aparelho), ""),
        painel=_concordam(entrada.painel for entrada in entradas),
        tipo_de_encaixe=_concordam(
            entrada.tipo_de_encaixe for entrada in entradas
        ),
    )


def _concordam(valores: Iterable[str]) -> str:
    distintos = {valor for valor in valores if valor}
    return distintos.pop() if len(distintos) == 1 else ""


def _alvo_do_link(
    no: str, atributo: str, forma: re.Pattern[str], *, real: Callable[[str], str]
) -> str:
    alvo = os.path.basename(real(os.path.join(no, atributo)))
    return alvo if forma.match(alvo) else ""


def _painel(valor: str) -> str:
    return "" if valor == "unknown" else valor


def _ordem_do_no(nome: str) -> tuple[int, tuple[int, ...], int]:
    casado = _NO_DE_ENTRADA.match(nome)
    if casado is None:
        return (2, (), 0)
    hub, numero = casado.group(1), int(casado.group(2))
    raiz = _HUB_RAIZ.match(hub)
    if raiz is not None:
        return (0, (int(raiz.group(1)),), numero)
    barramento, _, caminho = hub.partition("-")
    return (
        1,
        (int(barramento), *(int(parte) for parte in caminho.split("."))),
        numero,
    )


def _campo(no: str, atributo: str, ler: Callable[[str], str]) -> str:
    return ler(os.path.join(no, atributo)).strip()


def _talvez_inteiro(valor: str) -> int | None:
    try:
        return int(valor)
    except ValueError:
        return None


__all__ = [
    "ESTADO_VAZIO",
    "PAPEL_QUE_RECEBE",
    "RAIZ_USB_PADRAO",
    "VELOCIDADE_SUPERSPEED_MBPS",
    "Furo",
    "NoDeEntrada",
    "com_a_usb_c",
    "entrada_de",
    "furos",
    "listar_entradas",
    "vazias",
]
