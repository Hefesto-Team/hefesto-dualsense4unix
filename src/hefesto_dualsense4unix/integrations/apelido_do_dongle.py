from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from hefesto_dualsense4unix.core.linhagem_nintendo import (
    OUIS_LINHAGEM_COM_DOIS_PONTOS,
    _e_da_linhagem_nintendo,
)
from hefesto_dualsense4unix.integrations import bluez_dbus, usb_pai
from hefesto_dualsense4unix.utils.texto_do_sysfs import ler_texto

PREFIXO_NINTENDO = "Nintendo"

TETO_DE_BYTES = 247

QUEM = "apelido-do-dongle"

OUIS_NINTENDO = OUIS_LINHAGEM_COM_DOIS_PONTOS


_MAC_RE = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")

_MARCA_NOME = "HID_NAME="
_MARCA_PHYS = "HID_PHYS="
_MARCA_UNIQ = "HID_UNIQ="


@dataclass(frozen=True)
class Dongle:
    endereco: str
    alias: str = ""
    nome_do_sistema: str = ""
    hospeda_nintendo: bool = False
    ligado: bool = False
    objeto: str = ""

    @property
    def nome(self) -> str:
        return limpar_o_nome(self.alias, hospeda_nintendo=self.hospeda_nintendo)

    @property
    def protegido(self) -> bool:
        return not self.hospeda_nintendo or self.alias.startswith(PREFIXO_NINTENDO)


@dataclass(frozen=True)
class Renomeacao:
    endereco: str
    nome: str = ""
    alias: str = ""
    costurado: bool = False
    truncado: bool = False
    aplicado: bool = False
    porque: str = ""


def costurar_o_nome(nome: str, *, hospeda_nintendo: bool) -> str:
    bruto = _alias_sem_tesoura(nome, hospeda_nintendo=hospeda_nintendo)
    intocavel = len(PREFIXO_NINTENDO) if hospeda_nintendo else 0
    return _caber(bruto, intocavel=intocavel)


def _alias_sem_tesoura(nome: str, *, hospeda_nintendo: bool) -> str:
    limpo = nome.strip()
    if not hospeda_nintendo:
        return limpo
    if limpo.startswith(PREFIXO_NINTENDO):
        return limpo
    if not limpo:
        return PREFIXO_NINTENDO
    return f"{PREFIXO_NINTENDO} {limpo}"


def limpar_o_nome(alias: str, *, hospeda_nintendo: bool) -> str:
    texto = alias.strip()
    if not hospeda_nintendo:
        return texto
    if texto.lower() == PREFIXO_NINTENDO.lower():
        return ""
    if not texto.lower().startswith(PREFIXO_NINTENDO.lower()):
        return texto
    resto = texto[len(PREFIXO_NINTENDO) :]
    if not resto[:1].isspace():
        return texto
    return resto.strip()


def _caber(texto: str, *, intocavel: int = 0) -> str:
    bruto = texto.encode("utf-8")
    if len(bruto) <= TETO_DE_BYTES:
        return texto
    cortado = bruto[:TETO_DE_BYTES].decode("utf-8", errors="ignore").rstrip()
    return cortado if cortado else texto[:intocavel]


def adaptadores_com_nintendo(
    *,
    raiz: str = usb_pai.RAIZ_HIDRAW,
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
) -> frozenset[str]:
    leitor = ler_texto if ler is None else ler
    try:
        nos = sorted(listar(raiz))
    except OSError:
        return frozenset()

    achados: set[str] = set()
    for no in nos:
        texto = leitor(os.path.join(raiz, no, "device", "uevent"))
        if not texto:
            continue
        phys = _valor_do_uevent(texto, _MARCA_PHYS).lower()
        if not _MAC_RE.match(phys):
            continue
        if not _e_da_linhagem_nintendo(
            nome=_valor_do_uevent(texto, _MARCA_NOME),
            uniq=_valor_do_uevent(texto, _MARCA_UNIQ),
        ):
            continue
        achados.add(phys)
    return frozenset(achados)


def ler_os_dongles(
    *,
    executar: Callable[[Sequence[str]], str | None] | None = None,
    raiz_hidraw: str = usb_pai.RAIZ_HIDRAW,
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
) -> tuple[Dongle, ...]:
    leitor = _leitor(executar)
    caminhos = leitor.caminhos()
    if caminhos is None:
        return ()
    com_nintendo = adaptadores_com_nintendo(
        raiz=raiz_hidraw, listar=listar, ler=ler
    )
    achados: list[Dongle] = []
    for caminho in caminhos:
        if bluez_dbus.hci_do_adaptador(caminho) is None:
            continue
        endereco = leitor.endereco_do_adaptador(caminho)
        if not endereco:
            continue
        achados.append(
            Dongle(
                endereco=endereco.upper(),
                alias=_texto(leitor.propriedade(caminho, bluez_dbus.ADAPTADOR, "Alias")),
                nome_do_sistema=_texto(
                    leitor.propriedade(caminho, bluez_dbus.ADAPTADOR, "Name")
                ),
                hospeda_nintendo=endereco.lower() in com_nintendo,
                ligado=bluez_dbus.como_booleano(
                    leitor.propriedade(caminho, bluez_dbus.ADAPTADOR, "Powered")
                ) is True,
                objeto=caminho,
            )
        )
    return tuple(sorted(achados, key=lambda d: d.endereco))


def renomear_o_dongle(
    endereco: str,
    nome: str,
    *,
    dongles: Iterable[Dongle] | None = None,
    executar: Callable[[Sequence[str]], str | None] | None = None,
    raiz_hidraw: str = usb_pai.RAIZ_HIDRAW,
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
) -> Renomeacao:
    tabela = (
        tuple(dongles)
        if dongles is not None
        else ler_os_dongles(
            executar=executar, raiz_hidraw=raiz_hidraw, listar=listar, ler=ler
        )
    )
    alvo = next(
        (d for d in tabela if d.endereco.lower() == endereco.strip().lower()),
        None,
    )
    if alvo is None:
        return Renomeacao(
            endereco=endereco.upper(),
            nome=nome,
            porque="Este adaptador não está mais na mesa.",
        )

    bruto = _alias_sem_tesoura(nome, hospeda_nintendo=alvo.hospeda_nintendo)
    alias = costurar_o_nome(nome, hospeda_nintendo=alvo.hospeda_nintendo)
    costurado = bruto != nome.strip()
    truncado = alias != bruto
    if not alvo.objeto:
        return Renomeacao(
            endereco=alvo.endereco,
            nome=nome,
            alias=alias,
            costurado=costurado,
            truncado=truncado,
            porque="Não achei este adaptador no Bluetooth do sistema.",
        )
    escrita = _leitor(executar).escrever_alias(alvo.objeto, alias, quem=QUEM)
    if not escrita.feita:
        return Renomeacao(
            endereco=alvo.endereco,
            nome=nome,
            alias=alias,
            costurado=costurado,
            truncado=truncado,
            porque=(
                "O rádio estava ocupado com outro gesto; tente de novo."
                if escrita.erro == bluez_dbus.TRAVA_OCUPADA
                else "O Bluetooth do sistema recusou o nome novo."
            ),
        )
    return Renomeacao(
        endereco=alvo.endereco,
        nome=nome,
        alias=alias,
        costurado=costurado,
        truncado=truncado,
        aplicado=True,
    )


def costurar_a_mesa(
    *,
    executar: Callable[[Sequence[str]], str | None] | None = None,
    raiz_hidraw: str = usb_pai.RAIZ_HIDRAW,
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
) -> tuple[Renomeacao, ...]:
    tabela = ler_os_dongles(
        executar=executar, raiz_hidraw=raiz_hidraw, listar=listar, ler=ler
    )
    feitos: list[Renomeacao] = []
    for dongle in tabela:
        if dongle.protegido:
            continue
        feitos.append(
            renomear_o_dongle(
                dongle.endereco,
                dongle.nome,
                dongles=tabela,
                executar=executar,
            )
        )
    return tuple(feitos)


def _leitor(
    executar: Callable[[Sequence[str]], str | None] | None,
) -> bluez_dbus.LeitorDoBluez:
    return bluez_dbus.dono() if executar is None else bluez_dbus.pelo_executor(executar)


def _texto(valor: object) -> str:
    return valor if isinstance(valor, str) else ""


def _valor_do_uevent(texto: str, marca: str) -> str:
    for linha in texto.splitlines():
        if linha.startswith(marca):
            return linha[len(marca) :].strip()
    return ""


__all__ = [
    "OUIS_NINTENDO",
    "PREFIXO_NINTENDO",
    "TETO_DE_BYTES",
    "Dongle",
    "Renomeacao",
    "adaptadores_com_nintendo",
    "costurar_a_mesa",
    "costurar_o_nome",
    "ler_os_dongles",
    "limpar_o_nome",
    "renomear_o_dongle",
]
