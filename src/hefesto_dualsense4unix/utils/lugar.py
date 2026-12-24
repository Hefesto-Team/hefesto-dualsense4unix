from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence

FORMA_DO_LUGAR = re.compile(
    r"^pci-(?P<pci>[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-9a-f])"
    r"(?:-usb-0:(?P<devpath>[0-9]+(?:\.[0-9]+)*))?$"
)

FORMA_DO_CAMINHO = re.compile(r"^[0-9]+-[0-9]+(\.[0-9]+)*$")

FORMA_DO_NO = re.compile(r"^(?P<hub>usb[0-9]+|[0-9]+-[0-9]+(?:\.[0-9]+)*)-port(?P<n>[0-9]+)$")

_HUB_RAIZ = re.compile(r"^usb([0-9]+)$")

_BARRAMENTO_DO_NO = re.compile(r"^(usb)?([0-9]+)")

_ULTIMO_BARRAMENTO_DO_KERNEL = 64

FORMA_DO_PCI = re.compile(
    r"^(?P<dominio>[0-9a-f]{4}):(?P<barramento>[0-9a-f]{2}):(?P<posicao>[0-9a-f]{2}\.[0-9a-f])$"
)


def lugar_de(controlador_pci: str, devpath: str) -> str:
    if not controlador_pci:
        return ""
    if not devpath:
        return f"pci-{controlador_pci}"
    return f"pci-{controlador_pci}-usb-0:{devpath}"


def partes_do_lugar(lugar: str) -> tuple[str, str] | None:
    casado = FORMA_DO_LUGAR.match(lugar or "")
    if casado is None:
        return None
    return casado.group("pci"), casado.group("devpath") or ""


def lugar_do_caminho(caminho: str, controladores: Mapping[int, str]) -> str:
    if not caminho or not FORMA_DO_CAMINHO.match(caminho):
        return ""
    busnum, _, devpath = caminho.partition("-")
    controlador = controladores.get(int(busnum), "")
    return lugar_de(controlador, devpath) if controlador else ""


def caminhos_do_lugar(lugar: str, controladores: Mapping[int, str]) -> tuple[str, ...]:
    partes = partes_do_lugar(lugar)
    if partes is None or not partes[1]:
        return ()
    controlador, devpath = partes
    return tuple(
        f"{busnum}-{devpath}"
        for busnum, dono in sorted(controladores.items())
        if dono == controlador
    )


def caminho_do_no(no: str) -> str:
    casado = FORMA_DO_NO.match(no or "")
    if casado is None:
        return ""
    hub, numero = casado.group("hub"), casado.group("n")
    raiz = _HUB_RAIZ.match(hub)
    if raiz is not None:
        return f"{raiz.group(1)}-{numero}"
    return f"{hub}.{numero}"


def lugar_do_no(no: str, controladores: Mapping[int, str]) -> str:
    return lugar_do_caminho(caminho_do_no(no), controladores)


def no_do_caminho(caminho: str) -> str:
    if not caminho or not FORMA_DO_CAMINHO.match(caminho):
        return ""
    hub, _, numero = caminho.rpartition(".")
    if hub:
        return f"{hub}-port{numero}"
    busnum, _, porta = caminho.partition("-")
    return f"usb{busnum}-port{porta}"


def no_no_barramento(no: str, trocas: Mapping[int, int]) -> str:
    def trocar(casado: re.Match[str]) -> str:
        numero = int(casado.group(2))
        return f"{casado.group(1) or ''}{trocas.get(numero, numero)}"

    return _BARRAMENTO_DO_NO.sub(trocar, no, count=1)


def barramentos_que_trocaram(
    antes: Mapping[int, str], hoje: Mapping[int, str]
) -> dict[int, int]:
    trocas: dict[int, int] = {}
    for dono in sorted(set(antes.values())):
        trocas.update(zip(
            sorted(bus for bus, pci in antes.items() if pci == dono),
            sorted(bus for bus, pci in hoje.items() if pci == dono),
            strict=False,
        ))
    ausentes = sorted(set(antes) - set(trocas))
    ultimo = max([_ULTIMO_BARRAMENTO_DO_KERNEL, *antes])
    for bus in ausentes:
        if bus <= _ULTIMO_BARRAMENTO_DO_KERNEL:
            ultimo += 1
        trocas[bus] = ultimo if bus <= _ULTIMO_BARRAMENTO_DO_KERNEL else bus
    return trocas


def caminho_do_lado_20(nos: Sequence[str]) -> str:
    caminhos = sorted(
        (caminho_do_no(no) for no in nos if caminho_do_no(no)),
        key=lambda caminho: int(caminho.partition("-")[0]),
    )
    return caminhos[0] if caminhos else ""


def lugar_reapontado(lugar: str, novos: Mapping[str, str]) -> str:
    partes = partes_do_lugar(lugar)
    if partes is None or partes[0] not in novos:
        return lugar
    return lugar_de(novos[partes[0]], partes[1])


def _funcao(endereco: str) -> str:
    return endereco.rpartition(".")[2]


def _forma(endereco: str) -> tuple[str, str] | None:
    casado = FORMA_DO_PCI.match(endereco)
    return None if casado is None else (casado.group("dominio"), casado.group("posicao"))


def _iguais(tabela: Mapping[str, str], familia: str, funcao: str) -> list[str]:
    return sorted(e for e, f in tabela.items() if f == familia and _funcao(e) == funcao)


def reconhecer_os_controladores(
    gravados: Iterable[str],
    vivos: Mapping[str, str],
    identidades: Mapping[str, str] | None = None,
) -> dict[str, str] | None:
    conhecidos = {e: f for e, f in (identidades or {}).items() if f}
    familias_vivas = {e: f for e, f in vivos.items() if f}
    sem_identidade = sorted({g for g in gravados if g not in conhecidos})
    novos: dict[str, str] = {}
    for gravado in sorted(set(gravados)):
        if gravado in conhecidos:
            familia, funcao = conhecidos[gravado], _funcao(gravado)
            antes = _iguais(conhecidos, familia, funcao)
            agora = _iguais(familias_vivas, familia, funcao)
            mesmo_vivo = familias_vivas.get(gravado) == conhecidos[gravado]
        else:
            forma = _forma(gravado)
            if forma is None:
                return None
            antes = [g for g in sem_identidade if _forma(g) == forma]
            agora = sorted(e for e in vivos if _forma(e) == forma)
            mesmo_vivo = gravado in vivos
        if len(antes) == len(agora):
            novos[gravado] = agora[antes.index(gravado)]
        elif mesmo_vivo:
            novos[gravado] = gravado
        else:
            return None
    if len(set(novos.values())) != len(novos):
        return None
    return novos


__all__ = [
    "FORMA_DO_CAMINHO",
    "FORMA_DO_LUGAR",
    "FORMA_DO_NO",
    "FORMA_DO_PCI",
    "barramentos_que_trocaram",
    "caminho_do_lado_20",
    "caminho_do_no",
    "caminhos_do_lugar",
    "lugar_de",
    "lugar_do_caminho",
    "lugar_do_no",
    "lugar_reapontado",
    "no_do_caminho",
    "no_no_barramento",
    "partes_do_lugar",
    "reconhecer_os_controladores",
]
