from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.integrations import bateria_do_computador

if TYPE_CHECKING:  # pragma: no cover
    from hefesto_dualsense4unix.integrations.ordens_da_mesa import Leitura, Ordem
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

ESTADO_CERTO = "certo"
ESTADO_ATENCAO = "atencao"
ESTADO_PROBLEMA = "problema"
ESTADO_NAO_SEI = "nao_sei"

ROTULO_ENERGIA_DO_RADIO = "Economia de energia desligada"
ROTULO_ENERGIA_DAS_PORTAS = "Energia das portas"
ROTULO_PAREAMENTOS = "Pareamentos salvos"
ROTULO_SUPORTE_AO_CONTROLE = "Suporte ao controle"
ROTULO_VIZINHANCA = "Vizinhança das portas"

ROTULO_DA_ORDEM = "Mudança recomendada"

ROTULO_DAS_ORDENS = "Mudanças recomendadas"

CHAVE_DAS_ORDENS = "ordens_da_mesa"


@dataclass(frozen=True)
class Item:
    chave: str
    rotulo: str
    estado: str
    porque: str
    cura: str | None = None
    ordem: Ordem | None = None

    def como_dicionario(self) -> dict[str, object]:
        forma: dict[str, object] = {
            "chave": self.chave,
            "rotulo": self.rotulo,
            "estado": self.estado,
            "porque": self.porque,
            "cura": self.cura,
        }
        if self.ordem is not None:
            forma["ordem"] = self.ordem.como_dicionario()
        return forma


def _texto_de(caminho: Path) -> str | None:
    try:
        return caminho.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def _no_usb(no: Path) -> bool:
    return any(
        (pai / "subsystem").resolve().name == "usb" for pai in no.resolve().parents
    )


def radio_fora_do_usb(bluetooth: Path = Path("/sys/class/bluetooth")) -> bool:
    try:
        radios = [no for no in bluetooth.iterdir() if no.name.startswith("hci")]
    except OSError:
        return False
    return bool(radios) and not any(_no_usb(no) for no in radios)


def energia_do_radio(
    *,
    parametro: Path = Path("/sys/module/btusb/parameters/enable_autosuspend"),
    conf: Path | None = None,
    raiz: Path = Path("/"),
    bluetooth: Path = Path("/sys/class/bluetooth"),
    fontes_de_energia: Path = bateria_do_computador.FONTES,
) -> Item:
    valor = _texto_de(parametro)
    if valor in ("N", "0"):
        return Item(
            chave="energia_do_radio",
            rotulo=ROTULO_ENERGIA_DO_RADIO,
            estado=ESTADO_CERTO,
            porque="O sistema não desliga o rádio dos controles.",
        )
    if radio_fora_do_usb(bluetooth):
        return Item(
            chave="energia_do_radio",
            rotulo=ROTULO_ENERGIA_DO_RADIO,
            estado=ESTADO_CERTO,
            porque="O adaptador Bluetooth não é USB: a economia do btusb não se aplica.",
        )
    if bateria_do_computador.tem_bateria(fontes_de_energia):
        return Item(
            chave="energia_do_radio",
            rotulo=ROTULO_ENERGIA_DO_RADIO,
            estado=ESTADO_CERTO,
            porque="Este computador tem bateria: o adaptador segue a economia do sistema.",
        )
    presente = (
        conf.is_file()
        if conf is not None
        else regra_que_o_kmod_le(REGRA_DO_BTUSB, raiz) is not None
    )
    if presente:
        if not valor:
            return Item(
                chave="energia_do_radio",
                rotulo=ROTULO_ENERGIA_DO_RADIO,
                estado=ESTADO_NAO_SEI,
                porque=(
                    "A regra está no lugar; nenhum adaptador BT ligado agora."
                ),
            )
        return Item(
            chave="energia_do_radio",
            rotulo=ROTULO_ENERGIA_DO_RADIO,
            estado=ESTADO_ATENCAO,
            porque=(
                "A regra está no lugar; vale no próximo encaixe do adaptador."
            ),
            cura=(
                "Desencaixe e encaixe o adaptador Bluetooth de novo, ou "
                "reinicie o computador."
            ),
        )
    cura = "Rode a instalação do Hefesto de novo: a regra entra por padrão."
    if not valor:
        return Item(
            chave="energia_do_radio",
            rotulo=ROTULO_ENERGIA_DO_RADIO,
            estado=ESTADO_NAO_SEI,
            porque=(
                "A regra não está no lugar; nenhum adaptador BT ligado agora."
            ),
            cura=cura,
        )
    return Item(
        chave="energia_do_radio",
        rotulo=ROTULO_ENERGIA_DO_RADIO,
        estado=ESTADO_ATENCAO,
        porque=(
            "O sistema pode desligar o adaptador, e o controle cai."
        ),
        cura=cura,
    )


REGRA_DO_BTUSB = "hefesto-btusb-no-autosuspend.conf"

DIRETORIOS_DO_KMOD = (
    "etc/modprobe.d",
    "run/modprobe.d",
    "usr/local/lib/modprobe.d",
    "usr/lib/modprobe.d",
    "lib/modprobe.d",
)


def regra_que_o_kmod_le(nome: str, raiz: Path = Path("/")) -> Path | None:
    for diretorio in DIRETORIOS_DO_KMOD:
        caminho = raiz / diretorio / nome
        if caminho.is_symlink() or caminho.exists():
            return caminho if caminho.is_file() else None
    return None


VENDORES_QUE_A_CASA_ACORDA = frozenset({"054c", "057e", "2dc8", "045e"})
CLASSE_DO_ADAPTADOR = "e0"


def a_casa_mantem_acordado(porta: Path, *, bateria: bool) -> bool:
    if _texto_de(porta / "idVendor") in VENDORES_QUE_A_CASA_ACORDA:
        return True
    return not bateria and _texto_de(porta / "bDeviceClass") == CLASSE_DO_ADAPTADOR


def energia_das_portas(
    *,
    raiz: Path = Path("/sys/bus/usb/devices"),
    fontes_de_energia: Path = bateria_do_computador.FONTES,
) -> Item:
    bateria = bateria_do_computador.tem_bateria(fontes_de_energia)
    lidas = 0
    total = 0
    dormindo = 0
    try:
        portas = sorted(raiz.iterdir())
    except OSError:
        portas = []
    for porta in portas:
        controle = _texto_de(porta / "power" / "control")
        if controle is None or not (porta / "idVendor").exists():
            continue
        lidas += 1
        if not a_casa_mantem_acordado(porta, bateria=bateria):
            continue
        total += 1
        if controle == "auto":
            dormindo += 1
    if lidas == 0:
        return Item(
            chave="energia_das_portas",
            rotulo=ROTULO_ENERGIA_DAS_PORTAS,
            estado=ESTADO_NAO_SEI,
            porque="Este sistema não deixa ler o estado das portas USB.",
        )
    if dormindo == 0:
        return Item(
            chave="energia_das_portas",
            rotulo=ROTULO_ENERGIA_DAS_PORTAS,
            estado=ESTADO_CERTO,
            porque=(
                f"As {total} portas USB ficam sempre ligadas."
                if total
                else "Nenhum controle ligado por cabo agora."
            ),
        )
    return Item(
        chave="energia_das_portas",
        rotulo=ROTULO_ENERGIA_DAS_PORTAS,
        estado=ESTADO_ATENCAO,
        porque=(
            f"{dormindo} de {total} portas USB podem dormir e derrubar aparelhos."
        ),
        cura="Rode a instalação do Hefesto de novo: a regra entra por padrão.",
    )


def suporte_ao_controle(
    *,
    modulos: Path = Path("/proc/modules"),
    diretorio_do_modulo: Path = Path("/sys/module/hid_playstation"),
    maquina: Any = None,
) -> Item:
    from hefesto_dualsense4unix.integrations import curas_da_casa

    texto = _texto_de(modulos)
    if texto is not None:
        for linha in texto.splitlines():
            if linha.startswith("hid_playstation "):
                driver = curas_da_casa.driver_do_dualsense(maquina)
                if driver.estado == curas_da_casa.CAIU:
                    return Item(
                        chave="suporte_ao_controle",
                        rotulo=ROTULO_SUPORTE_AO_CONTROLE,
                        estado=ESTADO_ATENCAO,
                        porque=f"{driver.frase}: o microfone pelo rádio fica desligado.",
                        cura=driver.dica,
                    )
                return Item(
                    chave="suporte_ao_controle",
                    rotulo=ROTULO_SUPORTE_AO_CONTROLE,
                    estado=ESTADO_CERTO,
                    porque="O sistema já sabe falar com o DualSense.",
                )
    if diretorio_do_modulo.is_dir():
        return Item(
            chave="suporte_ao_controle",
            rotulo=ROTULO_SUPORTE_AO_CONTROLE,
            estado=ESTADO_CERTO,
            porque="O suporte ao DualSense vem embutido no sistema.",
        )
    return Item(
        chave="suporte_ao_controle",
        rotulo=ROTULO_SUPORTE_AO_CONTROLE,
        estado=ESTADO_ATENCAO,
        porque=(
            "O sistema ainda não sabe falar com o DualSense."
        ),
        cura="Reinicie o computador; se continuar, o kernel pode ser antigo demais.",
    )


def pareamentos(
    *, executar: Callable[[Sequence[str]], str | None] | None = None
) -> Item:
    from hefesto_dualsense4unix.integrations import bluez_dbus
    from hefesto_dualsense4unix.integrations.central_do_radio import _o_bluez_diz_controle

    leitor = bluez_dbus.dono() if executar is None else bluez_dbus.pelo_executor(executar)
    aparelhos = leitor.aparelhos()
    if aparelhos is None:
        return Item(
            chave="pareamentos",
            rotulo=ROTULO_PAREAMENTOS,
            estado=ESTADO_NAO_SEI,
            porque="Não deu para perguntar ao Bluetooth do sistema.",
        )
    controles = [
        a for a in aparelhos if a.pareado is not False and _o_bluez_diz_controle((a,))
    ]
    if not controles:
        return Item(
            chave="pareamentos",
            rotulo=ROTULO_PAREAMENTOS,
            estado=ESTADO_CERTO,
            porque=(
                "Nenhum controle pareado por BT ainda."
            ),
        )
    pela_metade = 0
    sem_resposta = 0
    for aparelho in controles:
        if aparelho.pareado is None or aparelho.vinculado is None:
            sem_resposta += 1
            continue
        if aparelho.pareado and not aparelho.vinculado:
            pela_metade += 1
    if pela_metade:
        return Item(
            chave="pareamentos",
            rotulo=ROTULO_PAREAMENTOS,
            estado=ESTADO_PROBLEMA,
            porque=(
                f"{pela_metade} pareamento(s) pela metade: o controle cai."
            ),
            cura=(
                "No Bluetooth do sistema, remova esse controle e pareie de "
                "novo segurando o botão PS."
            ),
        )
    if sem_resposta == len(controles):
        return Item(
            chave="pareamentos",
            rotulo=ROTULO_PAREAMENTOS,
            estado=ESTADO_NAO_SEI,
            porque="O BT não diz se o pareamento está inteiro.",
        )
    return Item(
        chave="pareamentos",
        rotulo=ROTULO_PAREAMENTOS,
        estado=ESTADO_CERTO,
        porque=(
            f"Nenhum dos {len(controles)} pareamentos está "
            "pela metade."
        ),
    )


def _vizinhancas_do_sistema() -> Sequence[object]:
    from hefesto_dualsense4unix.integrations import mapa_das_portas, mesa_de_radio
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina

    tipos = mapa_das_portas.tipos_declarados(carregar_maquina())
    return mesa_de_radio.ler_a_mesa(tipos_declarados=tipos).apertadas


def vizinhanca_das_portas(
    *,
    leitura: Callable[[], Sequence[object]] | None = None,
    altura_da_antena: str | None = None,
    linha_de_visada: str | None = None,
) -> Item:
    ler = leitura if leitura is not None else _vizinhancas_do_sistema
    try:
        apertadas = list(ler())
    except Exception:
        return Item(
            chave="vizinhanca_das_portas",
            rotulo=ROTULO_VIZINHANCA,
            estado=ESTADO_NAO_SEI,
            porque="Não deu para ler onde cada aparelho está encaixado.",
        )
    if not apertadas:
        return Item(
            chave="vizinhanca_das_portas",
            rotulo=ROTULO_VIZINHANCA,
            estado=ESTADO_CERTO,
            porque="Nenhum aparelho colado a um adaptador BT.",
        )
    nada_declarado = altura_da_antena is None and linha_de_visada is None
    if nada_declarado:
        cura = (
            "Abra “Rádio e Adaptadores”, logo abaixo: declare a altura da antena e "
            "a linha de visada para o exame explicar o alcance em vez de só "
            "medi-lo, ou mude um dos dois aparelhos para uma porta mais "
            "longe."
        )
    else:
        cura = (
            "Mude um dos dois para uma porta mais longe."
        )
    return Item(
        chave="vizinhanca_das_portas",
        rotulo=ROTULO_VIZINHANCA,
        estado=ESTADO_ATENCAO,
        porque=(
            f"{len(apertadas)} par(es) de rádios em portas coladas."
        ),
        cura=cura,
    )


def leitura_do_sistema() -> Leitura:
    from hefesto_dualsense4unix.integrations import ordens_da_mesa
    from hefesto_dualsense4unix.integrations.censo_do_barramento import (
        ler_o_barramento,
    )
    from hefesto_dualsense4unix.integrations.entradas_do_gabinete import (
        listar_entradas,
    )

    return ordens_da_mesa.Leitura(
        censo=ler_o_barramento(),
        entradas=listar_entradas(),
        bateria=bateria_do_computador.tem_bateria(),
    )


def _itens_das_ordens(leitura: Callable[[], Leitura]) -> list[Item]:
    from hefesto_dualsense4unix.integrations import ordens_da_mesa

    try:
        catalogo = ordens_da_mesa.catalogo(leitura())
    except Exception:
        return [
            Item(
                chave=CHAVE_DAS_ORDENS,
                rotulo=ROTULO_DAS_ORDENS,
                estado=ESTADO_NAO_SEI,
                porque=(
                    "Não deu para conferir os encaixes agora."
                ),
            )
        ]
    return [
        Item(
            chave=ordem.chave,
            rotulo=ROTULO_DA_ORDEM,
            estado=ESTADO_ATENCAO,
            porque=ordem.o_que_eu_vi.texto,
            cura=ordem.acao or None,
            ordem=ordem,
        )
        for ordem in catalogo
    ]


def exame(
    *,
    parametro_do_radio: Path | None = None,
    conf_do_radio: Path | None = None,
    raiz_usb: Path | None = None,
    fontes_de_energia: Path | None = None,
    bluetooth: Path | None = None,
    modulos: Path | None = None,
    diretorio_do_modulo: Path | None = None,
    executar_busctl: Callable[[Sequence[str]], str | None] | None = None,
    leitura_da_vizinhanca: Callable[[], Sequence[object]] | None = None,
    altura_da_antena: str | None = None,
    linha_de_visada: str | None = None,
    leitura_das_ordens: Callable[[], Leitura] | None = None,
) -> list[Item]:
    argumentos_do_radio: dict[str, Path] = {}
    if parametro_do_radio is not None:
        argumentos_do_radio["parametro"] = parametro_do_radio
    if conf_do_radio is not None:
        argumentos_do_radio["conf"] = conf_do_radio
    if bluetooth is not None:
        argumentos_do_radio["bluetooth"] = bluetooth
    if fontes_de_energia is not None:
        argumentos_do_radio["fontes_de_energia"] = fontes_de_energia
    argumentos_das_portas: dict[str, Path] = {}
    if raiz_usb is not None:
        argumentos_das_portas["raiz"] = raiz_usb
    if fontes_de_energia is not None:
        argumentos_das_portas["fontes_de_energia"] = fontes_de_energia
    argumentos_do_suporte: dict[str, Path] = {}
    if modulos is not None:
        argumentos_do_suporte["modulos"] = modulos
    if diretorio_do_modulo is not None:
        argumentos_do_suporte["diretorio_do_modulo"] = diretorio_do_modulo

    itens = [
        energia_do_radio(**argumentos_do_radio),
        energia_das_portas(**argumentos_das_portas),
        pareamentos(executar=executar_busctl),
        suporte_ao_controle(**argumentos_do_suporte),
        vizinhanca_das_portas(
            leitura=leitura_da_vizinhanca,
            altura_da_antena=altura_da_antena,
            linha_de_visada=linha_de_visada,
        ),
    ]
    if leitura_das_ordens is not None:
        itens.extend(_itens_das_ordens(leitura_das_ordens))
    return itens


def veredito(itens: Sequence[Item]) -> str:
    estados = {item.estado for item in itens}
    for grave in (ESTADO_PROBLEMA, ESTADO_ATENCAO, ESTADO_NAO_SEI):
        if grave in estados:
            return grave
    return ESTADO_CERTO if estados else ESTADO_NAO_SEI


def censo(itens: Sequence[Item] | None = None) -> dict[str, object]:
    linhas = (
        list(exame(leitura_das_ordens=leitura_do_sistema))
        if itens is None
        else list(itens)
    )
    return {
        "itens": [item.como_dicionario() for item in linhas],
        "veredito": veredito(linhas),
    }


TAG_DO_STORM = "[USB-71]"

RAIZ_USB = Path("/sys/bus/usb/devices")

CLASSE_DE_HUB = "09"

VID_DA_SONY = "054c"

VIDS_DE_CONTROLE = frozenset({"054c", "057e", "045e", "2dc8", "0f0d", "20d6", "28de"})

TRIPLA_DO_ADAPTADOR = ("e0", "01", "01")

CLASSE_HID = "03"

DESFECHO_ENTRADA_LARGADA = "entrada_largada"
DESFECHO_SEM_HID = "sem_hid"

_ENTRADA_LARGADA = re.compile(r"unable to enumerate usb device", re.IGNORECASE)

_PROBE_DO_HID = re.compile(
    r"can.t add hid device|probe with driver usbhid failed", re.IGNORECASE
)

_MENSAGEM_DO_KERNEL = re.compile(r"^\s*(?P<driver>\S+)\s+(?P<alvo>\S+?):\s")

_PORTA_DE_HUB_RAIZ = re.compile(r"^usb(?P<bus>\d+)-port(?P<degrau>\d+)$")

_PORTA_DE_HUB = re.compile(r"^(?P<hub>\d+-\d+(?:\.\d+)*)-port(?P<degrau>\d+)$")

_INTERFACE_USB = re.compile(r"^(?P<no>\d+-\d+(?:\.\d+)*):\d+\.\d+$")

_NO_USB = re.compile(r"^\d+-\d+(?:\.\d+)*$")

_LUGAR_NA_LINHA = re.compile(r"\s·\slugar\s(?P<lugar>pci-\S+)\s*$")


def porta_do_evento(mensagem: str) -> str:
    achado = _MENSAGEM_DO_KERNEL.match(mensagem)
    if achado is None:
        return ""
    alvo = achado.group("alvo")
    de_raiz = _PORTA_DE_HUB_RAIZ.match(alvo)
    if de_raiz is not None:
        return f"{de_raiz.group('bus')}-{de_raiz.group('degrau')}"
    de_hub = _PORTA_DE_HUB.match(alvo)
    if de_hub is not None:
        return f"{de_hub.group('hub')}.{de_hub.group('degrau')}"
    interface = _INTERFACE_USB.match(alvo)
    if interface is not None:
        return interface.group("no")
    if _NO_USB.match(alvo) is not None:
        return alvo
    return ""


def cadeia_da_porta(porta: str) -> tuple[str, ...]:
    if _NO_USB.match(porta) is None:
        return ()
    bus, _, resto = porta.partition("-")
    degraus = resto.split(".")
    caminho: list[str] = [f"{bus}-{degraus[0]}"]
    for degrau in degraus[1:]:
        caminho.append(f"{caminho[-1]}.{degrau}")
    return tuple(caminho)


@dataclass(frozen=True)
class Aparelho:
    porta: str
    presente: bool = False
    vid: str = ""
    pid: str = ""
    nome: str = ""
    e_hub: bool = False
    e_adaptador: bool = False
    hid_sem_driver: bool = False
    nome_da_entrada: str = ""

    @property
    def onde(self) -> str:
        if self.nome_da_entrada and self.nome_da_entrada != self.porta:
            if self.porta in self.nome_da_entrada.split():
                return self.nome_da_entrada
            return f"{self.nome_da_entrada} ({self.porta})"
        return self.porta

    @property
    def e_controle(self) -> bool:
        return self.presente and self.vid.lower() in VIDS_DE_CONTROLE

    @property
    def papel(self) -> str:
        if self.e_controle:
            return "um controle, pelo USB"
        if self.presente and self.e_adaptador:
            return "um adaptador BT: quando ele cai, caem todos os controles dele"
        return ""

    @property
    def identidade(self) -> str:
        if not self.presente:
            return "nada encaixado — e o /sys não guarda quem já esteve aqui"
        nome = self.nome or "aparelho que não publica nome"
        if self.vid and self.pid:
            return f"{nome} ({self.vid}:{self.pid})"
        return nome

    def como_dicionario(self) -> dict[str, object]:
        return {
            "porta": self.porta,
            "presente": self.presente,
            "vid": self.vid,
            "pid": self.pid,
            "nome": self.nome,
            "e_hub": self.e_hub,
            "e_adaptador": self.e_adaptador,
            "hid_sem_driver": self.hid_sem_driver,
            "nome_da_entrada": self.nome_da_entrada,
            "onde": self.onde,
            "papel": self.papel,
            "identidade": self.identidade,
        }


def _interfaces_da_porta(porta: str, raiz_usb: Path) -> list[Path]:
    try:
        return sorted(raiz_usb.glob(f"{porta}:*"))
    except OSError:
        return []


def _tripla(no: Path, prefixo: str) -> tuple[str, str, str]:
    classe, subclasse, protocolo = (
        (_texto_de(no / f"{prefixo}{campo}") or "").lower()
        for campo in ("Class", "SubClass", "Protocol")
    )
    return classe, subclasse, protocolo


def _e_adaptador(no: Path, interfaces: Sequence[Path]) -> bool:
    if _tripla(no, "bDevice") == TRIPLA_DO_ADAPTADOR:
        return True
    zero = [i for i in interfaces if i.name.endswith(".0")]
    return bool(zero) and _tripla(zero[0], "bInterface") == TRIPLA_DO_ADAPTADOR


def _hid_sem_driver(interfaces: Sequence[Path]) -> bool:
    for interface in interfaces:
        if (_texto_de(interface / "bInterfaceClass") or "").lower() != CLASSE_HID:
            continue
        if (_texto_de(interface / "authorized") or "1") == "0":
            continue
        try:
            if not (interface / "driver").exists():
                return True
        except OSError:
            continue
    return False


def aparelho_da_porta(porta: str, *, raiz_usb: Path = RAIZ_USB) -> Aparelho:
    no = raiz_usb / porta
    try:
        presente = no.is_dir()
    except OSError:
        presente = False
    if not presente:
        return Aparelho(porta=porta)
    vid = _texto_de(no / "idVendor") or ""
    interfaces = _interfaces_da_porta(porta, raiz_usb)
    return Aparelho(
        porta=porta,
        presente=True,
        vid=vid,
        pid=(_texto_de(no / "idProduct") or ""),
        nome=(_texto_de(no / "product") or ""),
        e_hub=(_texto_de(no / "bDeviceClass") or "") == CLASSE_DE_HUB,
        e_adaptador=_e_adaptador(no, interfaces),
        hid_sem_driver=(
            vid.lower() == VID_DA_SONY and _hid_sem_driver(interfaces)
        ),
    )


@dataclass(frozen=True)
class PortaDoStorm:
    porta: str
    quantos: int
    ultimo: str
    aparelho: Aparelho
    hubs: tuple[Aparelho, ...] = ()
    desfecho: str = ""
    instantes: tuple[str, ...] = ()

    @property
    def parada(self) -> str:
        if self.aparelho.hid_sem_driver:
            return "o controle está ali sem o HID, e o jogo não o vê"
        if self.desfecho == DESFECHO_ENTRADA_LARGADA and not self.aparelho.presente:
            return "o kernel desistiu da entrada no -71, que segue vazia"
        return ""

    @property
    def porque(self) -> str:
        quando = f"{self.ultimo[8:10]}/{self.ultimo[5:7]}" if self.ultimo else "?"
        eventos = "1 evento" if self.quantos == 1 else f"{self.quantos} eventos"
        if self.hubs:
            caminho = ", depois ".join(
                f"{hub.onde}: {hub.identidade}" for hub in self.hubs
            )
            quantos_hubs = "1 hub" if len(self.hubs) == 1 else f"{len(self.hubs)} hubs"
            onde = f"atrás de {quantos_hubs} — {caminho}"
        else:
            onde = "direto numa entrada do próprio computador, sem hub no caminho"
        papel = f" — {self.aparelho.papel}" if self.aparelho.papel else ""
        return (
            f"{self.aparelho.onde} — {eventos}, o último em {quando}; ali "
            f"AGORA: {self.aparelho.identidade}{papel}; {onde}"
        )

    def como_dicionario(self) -> dict[str, object]:
        return {
            "porta": self.porta,
            "entrada": self.aparelho.onde,
            "quantos": self.quantos,
            "ultimo": self.ultimo,
            "desfecho": self.desfecho,
            "parada": self.parada,
            "aparelho": self.aparelho.como_dicionario(),
            "hubs": [hub.como_dicionario() for hub in self.hubs],
            "porque": self.porque,
        }


@dataclass(frozen=True)
class HubEmComum:
    hub: Aparelho
    portas: tuple[str, ...]
    entradas: tuple[str, ...] = ()

    @property
    def porque(self) -> str:
        abaixo = self.entradas or self.portas
        return (
            f"o hub em {self.hub.onde} está no caminho de "
            f"{len(self.portas)} entradas que deram -71 "
            f"({', '.join(abaixo)}) — é o fator comum que a topologia "
            f"aponta; ali AGORA: {self.hub.identidade}"
        )

    def como_dicionario(self) -> dict[str, object]:
        return {
            "hub": self.hub.como_dicionario(),
            "portas": list(self.portas),
            "entradas": list(self.entradas),
            "porque": self.porque,
        }


@dataclass(frozen=True)
class LaudoDoStorm:
    dias: int = 7
    portas: tuple[PortaDoStorm, ...] = ()
    hubs_em_comum: tuple[HubEmComum, ...] = ()
    sem_endereco: int = 0
    porque_nao: str = ""

    @property
    def total(self) -> int:
        return sum(p.quantos for p in self.portas) + self.sem_endereco

    def como_dicionario(self) -> dict[str, object]:
        return {
            "dias": self.dias,
            "total": self.total,
            "sem_endereco": self.sem_endereco,
            "porque_nao": self.porque_nao,
            "portas": [p.como_dicionario() for p in self.portas],
            "hubs_em_comum": [h.como_dicionario() for h in self.hubs_em_comum],
        }


def _sem_nome(_porta: str) -> str | None:
    return None


def _nomeador(
    raiz_usb: Path, *, maquina: MaquinaConfig | None = None
) -> Callable[[str], str | None]:
    try:
        from hefesto_dualsense4unix.integrations.entrada_a_entrada import nome_da_porta
        from hefesto_dualsense4unix.integrations.mesa_de_radio import (
            controladores_dos_barramentos,
        )
        from hefesto_dualsense4unix.utils.maquina import (
            MaquinaConfig as _Maquina,
        )
        from hefesto_dualsense4unix.utils.maquina import carregar_maquina
    except Exception:
        return _sem_nome
    try:
        barramentos = controladores_dos_barramentos(raiz_usb=str(raiz_usb))
        if maquina is None:
            maquina = carregar_maquina() if raiz_usb == RAIZ_USB else _Maquina()
    except Exception:
        return _sem_nome

    def nomear(porta: str) -> str | None:
        try:
            return nome_da_porta(porta, maquina=maquina, controladores=barramentos)
        except Exception:
            return None

    return nomear


def _barramentos_da_raiz(raiz_usb: Path) -> dict[int, str]:
    try:
        from hefesto_dualsense4unix.integrations.mesa_de_radio import (
            controladores_dos_barramentos,
        )

        return dict(controladores_dos_barramentos(raiz_usb=str(raiz_usb)))
    except Exception:
        return {}


def _porta_de_hoje(
    porta: str, lugar: str, barramentos: dict[int, str], raiz_usb: Path
) -> str:
    if not lugar or not barramentos:
        return porta
    try:
        from hefesto_dualsense4unix.utils.lugar import (
            caminhos_do_lugar,
            lugar_do_caminho,
        )
    except Exception:
        return porta
    if lugar_do_caminho(porta, barramentos) == lugar:
        return porta
    candidatos = caminhos_do_lugar(lugar, barramentos)
    if not candidatos:
        return porta
    presentes = []
    for candidato in candidatos:
        try:
            if (raiz_usb / candidato).is_dir():
                presentes.append(candidato)
        except OSError:
            continue
    return (presentes or list(candidatos))[0]


def _desfecho(mensagem: str) -> str:
    if _ENTRADA_LARGADA.search(mensagem):
        return DESFECHO_ENTRADA_LARGADA
    if _PROBE_DO_HID.search(mensagem):
        return DESFECHO_SEM_HID
    return ""


def storm_por_porta(
    *,
    linhas: Sequence[str] | None = None,
    log: Path | None = None,
    dias: int = 7,
    hoje: datetime.date | None = None,
    raiz_usb: Path = RAIZ_USB,
    nomear: Callable[[str], str | None] | None = None,
) -> LaudoDoStorm:
    if linhas is None:
        if log is None:
            return LaudoDoStorm(dias=dias, porque_nao="nenhum log do kernel-watch informado")
        try:
            linhas = linhas_do_kernel_watch(log)
        except OSError:
            return LaudoDoStorm(
                dias=dias,
                porque_nao=f"não deu para ler {log}",
            )
    corte = ((hoje or datetime.date.today()) - datetime.timedelta(days=dias)).isoformat()

    quantos: dict[str, int] = {}
    ultimo: dict[str, str] = {}
    instantes: dict[str, list[str]] = {}
    carimbo: dict[str, str] = {}
    desfecho: dict[str, str] = {}
    sem_endereco = 0
    barramentos: dict[int, str] | None = None
    for linha in linhas:
        if TAG_DO_STORM not in linha:
            continue
        data = linha[:10]
        if len(data) < 10 or data < corte:
            continue
        _, _, mensagem = linha.partition(TAG_DO_STORM)
        lugar = ""
        casou = _LUGAR_NA_LINHA.search(mensagem)
        if casou is not None:
            lugar = casou.group("lugar")
            mensagem = mensagem[: casou.start()]
        porta = porta_do_evento(mensagem.strip())
        if not porta:
            sem_endereco += 1
            continue
        if lugar:
            if barramentos is None:
                barramentos = _barramentos_da_raiz(raiz_usb)
            porta = _porta_de_hoje(porta, lugar, barramentos, raiz_usb)
        quantos[porta] = quantos.get(porta, 0) + 1
        if data > ultimo.get(porta, ""):
            ultimo[porta] = data
        instante = linha[:19]
        instantes.setdefault(porta, []).append(linha.partition(" ")[0])
        if instante >= carimbo.get(porta, ""):
            carimbo[porta] = instante
            desfecho[porta] = _desfecho(mensagem)

    if nomear is None:
        nomear = _nomeador(raiz_usb) if quantos else _sem_nome
    conhecidos: dict[str, Aparelho] = {}

    def _aparelho(porta: str) -> Aparelho:
        if porta not in conhecidos:
            conhecidos[porta] = replace(
                aparelho_da_porta(porta, raiz_usb=raiz_usb),
                nome_da_entrada=nomear(porta) or "",
            )
        return conhecidos[porta]

    portas: list[PortaDoStorm] = []
    for porta in quantos:
        caminho = cadeia_da_porta(porta)
        portas.append(
            PortaDoStorm(
                porta=porta,
                quantos=quantos[porta],
                ultimo=ultimo[porta],
                aparelho=_aparelho(porta),
                hubs=tuple(_aparelho(degrau) for degrau in caminho[:-1]),
                desfecho=desfecho.get(porta, ""),
                instantes=tuple(sorted(instantes[porta])),
            )
        )
    portas.sort(key=lambda p: (-p.quantos, p.porta))

    sob_o_hub: dict[str, list[str]] = {}
    for p in portas:
        for degrau in cadeia_da_porta(p.porta)[:-1]:
            sob_o_hub.setdefault(degrau, []).append(p.porta)
    hubs_em_comum = tuple(
        HubEmComum(
            hub=_aparelho(degrau),
            portas=tuple(sorted(abaixo)),
            entradas=tuple(_aparelho(porta).onde for porta in sorted(abaixo)),
        )
        for degrau, abaixo in sorted(sob_o_hub.items())
        if len(abaixo) >= 2
    )
    return LaudoDoStorm(
        dias=dias,
        portas=tuple(portas),
        hubs_em_comum=hubs_em_comum,
        sem_endereco=sem_endereco,
    )


def linhas_do_kernel_watch(log: Path) -> list[str]:
    try:
        base = log.resolve()
    except OSError:
        base = log
    linhas: list[str] = []
    lidos = 0
    ultimo: OSError | None = None
    for caminho in (base.with_name(base.name + ".1"), base):
        try:
            texto = caminho.read_text(encoding="utf-8", errors="replace")
        except OSError as erro:
            ultimo = erro
            continue
        lidos += 1
        linhas.extend(texto.replace("\x00", "").splitlines())
    if not lidos and ultimo is not None:
        raise ultimo
    return linhas


def log_do_kernel_watch(lar: Path | None = None) -> Path | None:
    raiz = (lar or Path.home()) / ".local/state/hefesto-dualsense4unix"
    for nome in ("kernel.log", "storm.log"):
        caminho = raiz / nome
        try:
            if caminho.is_file() or caminho.with_name(nome + ".1").is_file():
                return caminho
        except OSError:
            continue
    return None


_MARCA = {
    ESTADO_CERTO: "[ OK ]",
    ESTADO_ATENCAO: "[WARN]",
    ESTADO_PROBLEMA: "[FAIL]",
    ESTADO_NAO_SEI: "[INFO]",
}


ROTULOS_DA_ORDEM = ("O que eu vi aqui", "Por que importa", "Ganho esperado")


def _imprimir_relatorio(itens: Sequence[Item]) -> int:
    for item in itens:
        print(f"{_MARCA.get(item.estado, '[INFO]')} {item.rotulo}: {item.porque}")
        if item.cura:
            print(f"        o que fazer: {item.cura}")
        if item.ordem is not None:
            for rotulo, linha in zip(
                ROTULOS_DA_ORDEM, item.ordem.linhas, strict=True
            ):
                fonte = f" ({linha.fonte})" if linha.fonte else ""
                print(f"        {rotulo}: {linha.texto} [{linha.selo}]{fonte}")
    final = veredito(itens)
    print(f"{_MARCA.get(final, '[INFO]')} exame da mesa: {final}")
    return 1 if final == ESTADO_PROBLEMA else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="exame_da_mesa",
        description=(
            "Confere, sem root e sem escrever nada, o que atrapalha um "
            "controle na mesa: energia do rádio, energia das portas, "
            "pareamento pela metade, suporte ao DualSense e a vizinhança das "
            "portas — e manda as mudanças que valem a pena, com de onde sai "
            "cada afirmação. Sem argumentos, --relatorio."
        ),
    )
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument(
        "--relatorio", action="store_true", help="relatório legível (default)"
    )
    grupo.add_argument("--censo", action="store_true", help="o exame em JSON")
    grupo.add_argument(
        "--storm-usb",
        action="store_true",
        help="o -71 dos últimos dias com a porta, o aparelho e o hub, em JSON",
    )
    parser.add_argument(
        "--log", help="o kernel.log a ler (default: o do kernel-watch desta conta)"
    )
    parser.add_argument(
        "--dias", type=int, default=7, help="a janela do --storm-usb, em dias (7)"
    )
    parser.add_argument(
        "--raiz-usb",
        default=str(RAIZ_USB),
        help=(
            "onde o /sys lista os nós USB. Trocá-lo permite endereçar o -71 "
            "contra um retrato de /sys de OUTRA máquina — é por aqui que a "
            "régua injeta uma máquina falsa e o suporte lê a topologia de quem pediu "
            "ajuda, sem ter a máquina na mão"
        ),
    )
    args = parser.parse_args(argv)

    if args.storm_usb:
        caminho = Path(args.log) if args.log else log_do_kernel_watch()
        laudo = storm_por_porta(
            log=caminho, dias=args.dias, raiz_usb=Path(args.raiz_usb)
        )
        print(json.dumps(laudo.como_dicionario(), ensure_ascii=False))
        return 0
    if args.censo:
        print(json.dumps(censo(), ensure_ascii=False))
        return 0
    return _imprimir_relatorio(exame(leitura_das_ordens=leitura_do_sistema))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
