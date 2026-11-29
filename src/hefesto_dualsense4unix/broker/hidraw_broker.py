#!/usr/bin/python3
"""hefesto-hidraw-broker — broker root que esconde o hidraw do DualSense FÍSICO.

BROKER-01 (FUT-01/PLAT-02), reimplementado na Onda S com FD-INJECTION: daemon,
Steam e o jogo rodam com o MESMO uid, então o DAC não separa quem pode abrir o
hidraw do físico. Este serviço (o PRIMEIRO serviço systemd de SISTEMA do
projeto) roda como root isolado/hardened e, a pedido do daemon:

  - `hide`/`restore`: tira/devolve a ACL do uaccess do nó (`setfacl -b` +
    `chmod 0600`  `chmod 0660` + ACL `u:<uid>:rw`) — o jogo não consegue mais
    `open(2)`, em QUALQUER backend (SDL, winebus-hidraw, libScePad, HIDAPI).
    O fd JÁ ABERTO do daemon sobrevive: permissão só é checada no open(2).
  - `expose`/`unexpose` (O-NO-NASCE-FECHADO-01, 2026-09-20): a lease
    INVERTIDA. Com o `assets/73-hefesto-ps5-controller.rules` da cura, o nó do físico
    NASCE `0600 root` (`TAG-="uaccess"`) e o broker é quem o abre — enquanto
    alguém pedir. É para quem só sabe `open(path)` e não pode receber fd: o JOGO
    no Modo Nativo. O handle de controle do daemon lê pelo fd do `open`: a ACL era
    o `IN_ATTRIB` do jogo aberto (O-FISICO-NUNCA-SE-EXPOE-AO-JOGO-QUE-VESTE-O-COMUM-01).
  - `open` (NOVO, desenho 2026-07-20): valida o nó, abre O_RDWR|O_CLOEXEC como
    root e devolve o fd via SCM_RIGHTS na MESMA conexão — o motion reader do
    daemon NUNCA reabre por caminho, então o hide deixa de ter qualquer
    interação com o ciclo de vida do gyro (a classe de bugs broker/motion morre).
  - QUEM ELE ATENDE (O-BROKER-SERVE-QUEM-ESTA-NA-FRENTE-01): a sessão ativa do
    seat, perguntada ao logind (`loginctl`: `ActiveSession` e `User`) a cada
    pedido — a unit não grava uid. A conta que entra na frente leva o controle
    e a conexão da que ficou atrás cai. Root nunca é atendido; sem logind, ou
    com o seat sem ninguém, o pedido é recusado com o motivo.
  - os nós de ENTRADA (HIDE-SO-O-HIDRAW-02, 24/09/2026): o evdev e o joydev
    do MESMO aparelho seguem o hidraw — fechados com ele, e abertos só pelo
    pedido do Modo Nativo (`expose` com `"entradas": true`). O `open` serve
    também o `/dev/input/eventN` do físico, que é por onde o daemon lê o
    gamepad, o touchpad e os sensores de movimento.

Desenho vigente: o estudo «desenho-onda-s-broker-fd-injection» de 20/07/2026
(spec original da mecânica ACL: o estudo «estudo-broker-hide-hidraw» de 18/07/2026).

Regras de ouro (invariante "duplicado > zero controles"):
  - A conexão do daemon É a lease: EOF (daemon morreu) restaura TUDO que aquela
    conexão escondeu — sem heartbeat, o kernel garante o EOF.
  - `--restore-all-and-exit` (ExecStartPre/ExecStopPost) restaura qualquer
    físico deixado escondido por uma vida anterior do broker.
  - Um nó NUNCA é "esquecido" com o fs em 0600: só sai do rastreio DEPOIS do
    restore de fs verificado (lição 2 da auditoria que parkou a 1ª versão).
  - A lease é do APARELHO, e não do nome (29/09/2026): a lease guarda o pai HID
    do nó no pedido, e o nome cujo pai mudou ou sumiu sai do rastreio sem
    tocar no fs (`_podar_o_que_saiu`). O `0600` do aparelho que saiu não
    existe mais, e o aparelho que herdou o nome não é do usuário.
  - O validador SÓ aceita hidraw cujo pai HID imediato tem HID_ID de DualSense
    físico (054c:0ce6, ou o Edge 054c:0df2, em USB 0003 ou BT 0005). O NOSSO
    vpad também anuncia 0df2, e é REJEITADO pela topologia e pela identidade
    (D1/D2 abaixo) — é por ele que o jogo fala com o controle.
  - ARMADILHA BLUEZ-UHID-01: com BlueZ ≥5.73 os controles BT FÍSICOS moram em
    /devices/virtual/misc/uhid/ — topologia NÃO é veredito; a identidade vem
    do uevent do pai HID (HID_ID/HID_PHYS/HID_UNIQ), como no fix do daemon.

ESCOLHA DE IMPLEMENTAÇÃO DA ACL (documentada, exigência da spec §5.2): xattr
direto via `os.setxattr`/`os.removexattr` no `system.posix_acl_access` — é o
MESMO xattr que a rota ctypes→libacl escreveria (`acl_set_file` é um setxattr
deste blob) e que o `setfacl` produz. Verificado byte a byte ao vivo na máquina
de referência (blob de 44 bytes, header versão 2 LE + entradas `<HHI`). Ganhos
sobre as duas rotas do estudo: ZERO execve (o `SystemCallFilter=@system-service
~@privileged` da unit fica intacto — `setxattr` já está em `@file-system`) e
zero dependência de ABI da libacl.so. Formato estável do kernel
(`include/uapi/linux/posix_acl_xattr.h`).

TOCTOU/minor-reuse (lição 5): toda operação de fs é PINADA por inode — O_PATH
no nó + `fstat` cruzado com o rdev do sysfs; hide/restore agem via
`/proc/self/fd/N` (ProcSubset=pid mantém /proc/self acessível) e o cmd `open`
revalida o rdev NO PRÓPRIO fd depois do open(2).

Arquivo 100% stdlib e AUTOCONTIDO de propósito: o install copia só este arquivo
para /usr/local/lib/hefesto-dualsense4unix/hefesto-hidraw-broker e ele roda no
python3 do sistema, sem venv e sem importar o pacote.
"""
from __future__ import annotations

import argparse
import contextlib
import errno
import fcntl
import hashlib
import json
import os
import re
import selectors
import signal
import socket
import stat as stat_mod
import struct
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

DEFAULT_SOCKET_PATH = "/run/hefesto-hidraw-broker/broker.sock"
ALLOWED_UID_ENV = "HEFESTO_BROKER_ALLOWED_UID"
LOGINCTL_ENV = "HEFESTO_BROKER_LOGINCTL"
SEAT_PADRAO = "seat0"
VALIDADE_DA_SESSAO_S = 1.0
VALIDADE_NA_VARREDURA_S = 10.0
VALIDADE_NO_TIQUE_S = 5.0
PRAZO_DO_LOGINCTL_S = 1.0
ESPERA_DA_SESSAO_S = 0.25
VALIDADE_DA_RECUSA_S = 0.25
ESPERA_DA_PRIMEIRA_SESSAO_S = 1.5
MAX_CONEXOES_POR_UID = 16
PRAZO_DA_CONEXAO_MUDA_S = 10.0
PAUSA_DO_ACCEPT_S = 1.0
RENOVA_A_LINHA_DA_RECUSA_S = 60.0
SEM_RECURSO_NO_ACCEPT = frozenset({errno.EMFILE, errno.ENFILE, errno.ENOBUFS, errno.ENOMEM})
NO_NASCE_FECHADO_ENV = "HEFESTO_BROKER_NO_NASCE_FECHADO"
MAX_LINE_BYTES = 4096

PHYS_VENDOR = 0x054C
PHYS_PRODUCT = 0x0CE6
VPAD_PRODUCT = 0x0DF2
PHYS_PRODUCTS = frozenset({PHYS_PRODUCT, VPAD_PRODUCT})
BUS_USB = 0x0003
BUS_BT = 0x0005
ACCEPTED_BUSES = frozenset({BUS_USB, BUS_BT})
SYS_CLASS_BLUETOOTH = "/sys/class/bluetooth"
VPAD_PHYS_PREFIX = "hefesto-vpad"
VPAD_UNIQ_PREFIX = "02fe"
PAD_USB_SERIAL_PREFIX = "hefesto-pad-"
_USB_DEVICE_RE = re.compile(r"^\d+-[\d.]+$")
SYS_CLASS_HIDRAW = "/sys/class/hidraw"
_HIDRAW_BASE_RE = re.compile(r"^hidraw[0-9]+$")
DEV_ROOT = "/dev"
DEV_INPUT_ROOT = "/dev/input"
_ENTRADA_BASE_RE = re.compile(r"^(event|js)[0-9]+$")
_EVENT_BASE_RE = re.compile(r"^event[0-9]+$")
_SUFIXO_DO_MOVIMENTO = "Motion Sensors"
_EVIOCGID = 0x80084502
_INPUT_ID_FMT = "=HHHH"
SYS_CLASS_INPUT = "/sys/class/input"
PROC_ROOT = "/proc"
EVIOCREVOKE = 0x40044591
_MAQUINA = os.uname().machine
_SYS_PIDFD_GETFD = None if _MAQUINA.startswith("mips") else (548 if _MAQUINA == "alpha" else 438)
_SYS_KCMP = {
    "x86_64": 312, "i386": 349, "i686": 349, "aarch64": 272, "riscv64": 272,
    "loongarch64": 272, "armv7l": 378, "armv6l": 378, "ppc64le": 354, "ppc64": 354,
    "s390x": 343,
}.get(_MAQUINA)
_KCMP_FILE = 0
SERVIDOS_PATH = "/run/hefesto-hidraw-broker/servidos"
EXTERNOS_PATH = "/run/hefesto-hidraw-broker/externos"
ACIONADORES_PATH = "/var/lib/hefesto-dualsense4unix/acionadores/autorizados"
REINICIO_SEM_ABRIR_PATH = "/run/hefesto-hidraw-broker/reinicio-sem-abrir"
REINICIO_SEM_ABRIR_VALIDADE_S = 120.0

_HIDIOCGRAWINFO = 0x80084803
_HIDRAW_DEVINFO_FMT = "=Ihh"


def _hidraw_devinfo_identity_ok(vendor: int, product: int) -> bool:
    """True sse (vendor, product) do devinfo é um DualSense 054c:0ce6/0df2.

    A família que `validate_physical_node` aceita — nunca device alheio. O
    devinfo não separa o Edge físico do nosso vpad (os dois são 0003:054c:0df2
    pelo cabo); quem separa é a topologia, e já foi julgada no
    `validate_physical_node` antes do open. O pior caso de uma corrida aqui é
    servir o vpad, que já é `0660` da sessão — nenhum acesso novo.
    vendor/product vêm do kernel como __s16 assinado; a máscara 0xFFFF
    normaliza a representação.
    """
    return (vendor & 0xFFFF) == PHYS_VENDOR and (product & 0xFFFF) in PHYS_PRODUCTS


_HID_ID_VALUE_RE = re.compile(r"^([0-9A-Fa-f]{4}):([0-9A-Fa-f]{8}):([0-9A-Fa-f]{8})$")
_MAC_RE = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")


def _log(event: str, **fields: object) -> None:
    """Log estruturado simples no stdout (vai ao journal via systemd)."""
    parts = [event] + [f"{key}={value}" for key, value in fields.items()]
    print("[hidraw-broker] " + " ".join(parts), flush=True)


def _raiz(valor: str | None, constante: str) -> str:
    """A raiz pedida, ou a constante do módulo lida na CHAMADA, e não na definição.

    Todo parâmetro de raiz nasce ``None`` e passa por aqui no começo da função: um
    ``monkeypatch`` da constante desvia todo chamador que não passa a raiz, como o
    ``conftest`` faz para a suíte nunca alcançar o ``/sys`` e o ``/dev`` da máquina.
    """
    return globals()[constante] if valor is None else valor


def canonical_hidraw_base(node: object, *, dev_root: str | None = None) -> str | None:
    """Basename `hidrawN` se `node` é EXATAMENTE `<dev_root>/hidrawN`; senão None."""
    dev_root = _raiz(dev_root, "DEV_ROOT")
    if not isinstance(node, str) or not node:
        return None
    base = os.path.basename(node)
    if _HIDRAW_BASE_RE.match(base) is None:
        return None
    if node != f"{dev_root}/{base}":
        return None
    return base


def _parse_uevent_text(raw: str) -> dict[str, str]:
    """Pares chave=valor do texto de um uevent do sysfs."""
    pares: dict[str, str] = {}
    for linha in raw.splitlines():
        chave, sep, valor = linha.partition("=")
        if sep:
            pares[chave.strip()] = valor.strip()
    return pares


def _adapter_addresses(sys_class_bluetooth: str) -> set[str] | None:
    """MACs (minúsculos) dos adaptadores hci*; None = sysfs BT ilegível.

    Belt D4 do validador: SÓ pode rejeitar quando a leitura FUNCIONOU — sysfs
    instável (adaptador down, rfkill, hci sem `address` legível — visto ao
    vivo) devolve None/conjunto vazio e NÃO decide. Nunca pode matar um
    DualSense BT real por sysfs instável.
    """
    try:
        entries = os.listdir(sys_class_bluetooth)
    except OSError:
        return None
    addresses: set[str] = set()
    for entry in sorted(entries):
        try:
            with open(
                f"{sys_class_bluetooth}/{entry}/address", encoding="ascii", errors="replace"
            ) as fh:
                address = fh.read().strip().lower()
        except OSError:
            continue
        if _MAC_RE.match(address) is not None:
            addresses.add(address)
    return addresses


def _e_o_nosso_vpad(uevent: dict[str, str], hid_parent: str, bus: int) -> bool:
    """True quando o pai HID é um pad do daemon (D1/D2), qualquer que seja o PID.

    ESPELHO de ``integrations/pad_usb.e_pad_nosso`` (O-PAD-VIRTUAL-E-O-SOM-DELE-
    NASCEM-NO-MESMO-USB-01, 07/10/2026): este arquivo roda no ``python3`` do
    sistema, sem o pacote, e não pode importá-lo. A régua
    ``tests/unit/test_o_pad_nasce_no_mesmo_usb_do_som.py`` passa a mesma tabela
    pelas duas funções e reprova a primeira divergência. O pad é o uhid de
    sempre OU o gadget USB sob o ``vhci_hcd``, que tem ``usb_device`` pai como
    um controle no cabo e passaria por físico sem a última perna.
    """
    phys = uevent.get("HID_PHYS", "").strip().lower()
    uniq = uevent.get("HID_UNIQ", "").strip().lower()
    if phys.startswith(VPAD_PHYS_PREFIX):
        return True
    if uniq.replace(":", "").startswith(VPAD_UNIQ_PREFIX) or uniq.startswith(
        PAD_USB_SERIAL_PREFIX
    ):
        return True
    if "/misc/uhid/" in hid_parent and bus != BUS_BT:
        return True
    if "/vhci_hcd." in hid_parent:
        usb_device = _usb_device_do_caminho(hid_parent)
        if usb_device:
            try:
                with open(f"{usb_device}/serial", encoding="utf-8", errors="replace") as fh:
                    serial = fh.read().strip().lower()
            except OSError:
                return False
            return serial.startswith(PAD_USB_SERIAL_PREFIX)
    return False


def _usb_device_do_caminho(caminho: str) -> str:
    """O ``usb_device`` (``X-P``) mais fundo do caminho — espelho do ``pad_usb``."""
    partes = caminho.rstrip("/").split("/")
    for fim in range(len(partes), 0, -1):
        if _USB_DEVICE_RE.match(partes[fim - 1]):
            return "/".join(partes[:fim])
    return ""


def validate_physical_node(
    node: object,
    *,
    dev_root: str | None = None,
    sys_class_hidraw: str | None = None,
    sys_class_bluetooth: str | None = None,
    stat_fn: Callable[[str], Any] = os.stat,
    lstat_fn: Callable[[str], Any] = os.lstat,
) -> str | None:
    """Basename canônico `hidrawN` se `node` é DualSense FÍSICO 054c:0ce6/0df2; senão None.

    NUNCA abre o device. Barreiras, na ordem (1-3 e 5 herdadas do parkado; a 4
    é a decisão BLUEZ-UHID-01 do desenho de 2026-07-20):
      1. caminho canônico literal (`canonical_hidraw_base`);
      2. o nó não pode ser symlink e PRECISA ser char device;
      3. `(major, minor)` do nó casa o `/sys/class/hidraw/<base>/dev` (fecha
         "symlink/nó plantado apontando para outro device");
      4. identidade do pai HID imediato (uevent): `HID_ID` zero-preenchido
         BUS:VVVV:PPPP com bus∈{0003,0005}, vendor 054C, product 0CE6 ou 0DF2
         (o Edge; o NOSSO vpad também é 0DF2 e cai no D1/D2; 057E Nintendo
         cai no vendor) + regras da subárvore `/devices/virtual/misc/uhid/`:
           D1. USB real NUNCA é uhid — bus 0003 sob uhid = forjado;
           D2. identidade do NOSSO vpad (HID_PHYS `hefesto-vpad*` ou HID_UNIQ
               prefixo 02:fe) rejeita mesmo anunciando 0CE6;
           D3. BT real tem HID_UNIQ = MAC do controle e HID_PHYS = MAC do
               adaptador (bem-formados);
           D4. belt best-effort: HID_PHYS deve casar o address de algum hci*
               — SÓ rejeita se a leitura dos adaptadores funcionou e nenhum
               casou (sysfs BT ilegível/vazio não decide).
         `/devices/virtual/` FORA de `/misc/uhid/` (uinput puro) jamais é
         físico. Topologia NUNCA é veredito de aceitação — só a identidade.
      5. o caminho do cliente nunca é reconcatenado — só o basename validado.

    uevent ilegível ⇒ None (fail-closed): o broker é o INVERSO do daemon aqui
    — em `_is_virtual_hidraw` a dúvida vira "virtual" porque o risco maior lá
    é auto-adoção; aqui a dúvida vira "rejeita" porque o risco maior é agir
    sobre nó errado. As duas escolhas derivam do mesmo "na dúvida, o lado
    seguro". `stat_fn`/`lstat_fn` são injetáveis só para os testes herméticos
    (não dá para criar char device sem root); default = os.stat/os.lstat.
    """
    sys_class_bluetooth = _raiz(sys_class_bluetooth, "SYS_CLASS_BLUETOOTH")
    lido = _pai_do_hidraw(
        node, dev_root=dev_root, sys_class_hidraw=sys_class_hidraw,
        stat_fn=stat_fn, lstat_fn=lstat_fn,
    )
    if lido is None:
        return None
    base, hid_parent, uevent = lido
    if not _pai_hid_e_dualsense_fisico(
        hid_parent, uevent, sys_class_bluetooth=sys_class_bluetooth
    ):
        return None
    return base


def _pai_do_hidraw(
    node: object,
    *,
    dev_root: str | None,
    sys_class_hidraw: str | None,
    stat_fn: Callable[[str], Any],
    lstat_fn: Callable[[str], Any],
) -> tuple[str, str, dict[str, str]] | None:
    """As barreiras 1-3 do validador: ``(base, pai HID, uevent do pai)``, ou None."""
    dev_root = _raiz(dev_root, "DEV_ROOT")
    sys_class_hidraw = _raiz(sys_class_hidraw, "SYS_CLASS_HIDRAW")
    if not isinstance(node, str):
        return None
    base = canonical_hidraw_base(node, dev_root=dev_root)
    if base is None:
        return None
    sys_dir = f"{sys_class_hidraw}/{base}"
    try:
        if stat_mod.S_ISLNK(lstat_fn(node).st_mode):
            return None
        st = stat_fn(node)
        if not stat_mod.S_ISCHR(st.st_mode):
            return None
        with open(f"{sys_dir}/dev", encoding="ascii") as fh:
            dev_sysfs = fh.read().strip()
        if dev_sysfs != f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}":
            return None
        hid_parent = os.path.realpath(f"{sys_dir}/device")
        with open(f"{sys_dir}/device/uevent", encoding="ascii", errors="replace") as fh:
            uevent = _parse_uevent_text(fh.read())
    except OSError:
        return None
    return base, hid_parent, uevent


def validate_external_node(
    node: object,
    *,
    dev_root: str | None = None,
    sys_class_hidraw: str | None = None,
    sys_class_bluetooth: str | None = None,
    stat_fn: Callable[[str], Any] = os.stat,
    lstat_fn: Callable[[str], Any] = os.lstat,
) -> str | None:
    """Basename `hidrawN` se `node` é um controle de jogo FÍSICO que não é DualSense; senão None.

    O-BROKER-ESCONDE-O-HIDRAW-DO-CONTROLE-DE-FORA-01 (31/10/2026). As barreiras 1-3 são as do
    `validate_physical_node`; a quarta pergunta o que o aparelho É, nunca o nome nem a marca:
    barramento USB ou Bluetooth, o pai HID com um nó de entrada que tem tecla de controle de
    jogo (`_tem_entrada_de_controle`), e nada que o validador do DualSense aceite ou que traga as
    marcas do pad do Hefesto. O uhid só vale pelo rádio, com as regras D3/D4 do DualSense. NUNCA
    abre o device; na dúvida, recusa.
    """
    sys_class_bluetooth = _raiz(sys_class_bluetooth, "SYS_CLASS_BLUETOOTH")
    lido = _pai_do_hidraw(
        node, dev_root=dev_root, sys_class_hidraw=sys_class_hidraw,
        stat_fn=stat_fn, lstat_fn=lstat_fn,
    )
    if lido is None:
        return None
    base, hid_parent, uevent = lido
    if not _pai_hid_e_controle_de_fora(
        hid_parent, uevent, sys_class_bluetooth=sys_class_bluetooth
    ):
        return None
    return base


def _pai_hid_e_controle_de_fora(
    hid_parent: str, uevent: dict[str, str], *, sys_class_bluetooth: str
) -> bool:
    """A barreira 4 do `validate_external_node`: o pai HID é um controle de jogo de fora?"""
    match = _HID_ID_VALUE_RE.match(uevent.get("HID_ID", ""))
    if match is None:
        return False
    bus = int(match.group(1), 16)
    if bus not in ACCEPTED_BUSES:
        return False
    if _pai_hid_e_dualsense_fisico(hid_parent, uevent, sys_class_bluetooth=sys_class_bluetooth):
        return False
    if _e_o_nosso_vpad(uevent, hid_parent, bus):
        return False
    if not _o_virtual_e_um_radio_de_verdade(
        hid_parent, uevent, bus, sys_class_bluetooth=sys_class_bluetooth
    ):
        return False
    return _tem_entrada_de_controle(hid_parent)


def _tem_entrada_de_controle(hid_parent: str) -> bool:
    """Algum nó de entrada do pai HID tem tecla de controle de jogo (`_MASCARA_DE_CONTROLE`)?"""
    try:
        filhos = sorted(os.listdir(f"{hid_parent}/input"))
    except OSError:
        return False
    return any(
        _teclas_do_input(f"{hid_parent}/input/{pasta}") & _MASCARA_DE_CONTROLE
        for pasta in filhos
        if pasta.startswith("input")
    )


def _o_virtual_e_um_radio_de_verdade(
    hid_parent: str, uevent: dict[str, str], bus: int, *, sys_class_bluetooth: str
) -> bool:
    """Fora de `/devices/virtual/`, sim; dentro, só o uhid do rádio com as regras D3/D4."""
    if "/devices/virtual/" not in hid_parent:
        return True
    if "/misc/uhid/" not in hid_parent:
        return False
    if bus != BUS_BT:
        return False
    phys = uevent.get("HID_PHYS", "").strip().lower()
    uniq = uevent.get("HID_UNIQ", "").strip().lower()
    if phys.startswith(VPAD_PHYS_PREFIX):
        return False
    if uniq.replace(":", "").startswith(VPAD_UNIQ_PREFIX):
        return False
    if _MAC_RE.match(uniq) is None:
        return False
    if _MAC_RE.match(phys) is None:
        return False
    adapters = _adapter_addresses(sys_class_bluetooth)
    return not (adapters is not None and adapters and phys not in adapters)


def _pai_hid_e_dualsense_fisico(
    hid_parent: str, uevent: dict[str, str], *, sys_class_bluetooth: str
) -> bool:
    """A barreira 4 do validador: o pai HID é um DualSense FÍSICO?

    HIDE-SO-O-HIDRAW-02 (24/09/2026): extraída do `validate_physical_node`
    sem mudar uma vírgula do critério, porque o nó de ENTRADA
    (`validate_physical_input_node`) tem de responder a MESMA pergunta sobre o
    mesmo pai HID. Duas cópias do D1-D4 divergiriam na primeira correção — e
    a divergência seria o broker abrir por um caminho o vpad que recusa pelo
    outro.
    """
    match = _HID_ID_VALUE_RE.match(uevent.get("HID_ID", ""))
    if match is None:
        return False
    bus = int(match.group(1), 16)
    vendor = int(match.group(2), 16)
    product = int(match.group(3), 16)
    if bus not in ACCEPTED_BUSES or vendor != PHYS_VENDOR:
        return False
    if product not in PHYS_PRODUCTS:
        return False
    if "/vhci_hcd." in hid_parent and _e_o_nosso_vpad(uevent, hid_parent, bus):
        return False
    return _o_virtual_e_um_radio_de_verdade(
        hid_parent, uevent, bus, sys_class_bluetooth=sys_class_bluetooth
    )


def canonical_input_base(node: object, *, dev_input_root: str | None = None) -> str | None:
    """Basename `eventN` se `node` é EXATAMENTE `<dev_input_root>/eventN`; senão None."""
    dev_input_root = _raiz(dev_input_root, "DEV_INPUT_ROOT")
    if not isinstance(node, str) or not node:
        return None
    base = os.path.basename(node)
    if _EVENT_BASE_RE.match(base) is None:
        return None
    if node != f"{dev_input_root}/{base}":
        return None
    return base


def validate_physical_input_node(
    node: object,
    *,
    dev_input_root: str | None = None,
    sys_class_input: str | None = None,
    sys_class_bluetooth: str | None = None,
    stat_fn: Callable[[str], Any] = os.stat,
    lstat_fn: Callable[[str], Any] = os.lstat,
) -> str | None:
    """Basename `eventN` se `node` é um nó de ENTRADA de DualSense FÍSICO; senão None.

    HIDE-SO-O-HIDRAW-02 (24/09/2026). O daemon lê o gamepad, o touchpad e os
    sensores de movimento pelo evdev, e com esses nós nascendo `0600 root` o
    único jeito de ele continuar lendo é o broker servir o fd, como já serve
    o do hidraw. Mesmas barreiras do `validate_physical_node`, na mesma ordem:

      1. caminho canônico literal (`canonical_input_base`);
      2. nem symlink, e char device;
      3. `(major, minor)` do nó casa `/sys/class/input/<base>/dev`;
      4. o pai HID do nó (`<base>/device` é o `inputNN`, e o `device` dele é
         o device HID) passa pelo MESMO `_pai_hid_e_dualsense_fisico` — o
         vpad é recusado aqui pelas mesmas marcas D1/D2 que o recusam no
         hidraw.

    NUNCA abre o device; na dúvida, recusa (fail-closed, como o do hidraw).
    """
    dev_input_root = _raiz(dev_input_root, "DEV_INPUT_ROOT")
    sys_class_input = _raiz(sys_class_input, "SYS_CLASS_INPUT")
    sys_class_bluetooth = _raiz(sys_class_bluetooth, "SYS_CLASS_BLUETOOTH")
    if not isinstance(node, str):
        return None
    base = canonical_input_base(node, dev_input_root=dev_input_root)
    if base is None:
        return None
    sys_dir = f"{sys_class_input}/{base}"
    try:
        if stat_mod.S_ISLNK(lstat_fn(node).st_mode):
            return None
        st = stat_fn(node)
        if not stat_mod.S_ISCHR(st.st_mode):
            return None
        with open(f"{sys_dir}/dev", encoding="ascii") as fh:
            dev_sysfs = fh.read().strip()
        if dev_sysfs != f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}":
            return None
        hid_parent = os.path.realpath(f"{sys_dir}/device/device")
        with open(f"{hid_parent}/uevent", encoding="ascii", errors="replace") as fh:
            uevent = _parse_uevent_text(fh.read())
    except OSError:
        return None
    if not _pai_hid_e_dualsense_fisico(
        hid_parent, uevent, sys_class_bluetooth=sys_class_bluetooth
    ):
        return None
    return base


_MASCARA_DE_CONTROLE = sum(1 << b for b in (*range(0x120, 0x140), *range(0x2C0, 0x2E8)))
_CHAVE_DO_ACIONADOR_RE = re.compile(r"^[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{8}$")
_RAIZ_DO_UINPUT = "/devices/virtual/input/"


def _ler_o_sys(caminho: str) -> str:
    try:
        with open(caminho, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _hex4_do_sys(valor: str) -> str:
    texto = valor.strip().lower().removeprefix("0x")
    try:
        return f"{int(texto, 16) & 0xFFFF:04x}" if texto else "0000"
    except ValueError:
        return "0000"


def chave_do_acionador_no_sys(sys_dir: str) -> str:
    """A identidade do nó ``sys_dir`` (``/sys/class/input/eventN``), como o daemon a declara.

    A conta é a de ``utils.maquina.chave_do_acionador`` (o vendor, o product e oito hex do
    resumo do nome e do caminho físico); o broker não importa o pacote, e a régua confere que as
    duas dão o mesmo."""
    dentro = f"{sys_dir}/device"
    nome = _ler_o_sys(f"{dentro}/name")
    fisico = _ler_o_sys(f"{dentro}/phys")
    resumo = hashlib.sha1(f"{nome}\0{fisico}".encode(), usedforsecurity=False).hexdigest()[:8]
    return (f"{_hex4_do_sys(_ler_o_sys(f'{dentro}/id/vendor'))}:"
            f"{_hex4_do_sys(_ler_o_sys(f'{dentro}/id/product'))}:{resumo}")


def _teclas_no_sys(sys_dir: str) -> int:
    return _teclas_do_input(f"{sys_dir}/device")


def _teclas_do_input(input_dir: str) -> int:
    palavras = _ler_o_sys(f"{input_dir}/capabilities/key").split()
    try:
        return int("".join(f"{int(p, 16):016x}" for p in palavras), 16) if palavras else 0
    except ValueError:
        return 0


EVIOCGRAB = 0x40044590
_EVIOCGKEY = 0x80604518
_EVENTO_DE_ENTRADA = struct.Struct("llHHi")
_EV_SYN, _EV_KEY, _SYN_REPORT, _SYN_DROPPED = 0, 1, 0, 3
_TECLA_MAXIMA = 0x2FF
ACIONADOR_APRENDE_S = 120.0
MAXIMO_DE_TECLAS_DO_ACIONADOR = 64
MAXIMO_DE_RETRANSMISSORES = 16
RELER_A_LISTA_A_CADA_S = 1.0
_TECLAS_DA_LISTA_RE = re.compile(r"^[0-9]{1,3}(,[0-9]{1,3})*$")
_APRENDE_DA_LISTA_RE = re.compile(r"^aprende=([0-9]{1,12})$")


@dataclass(frozen=True)
class AutorizacaoDoAcionador:
    """O que a lista do root deixa chegar de um aparelho: as teclas declaradas e o bilhete.

    ``aprende_ate`` é a hora (época) até a qual o aparelho entrega a PRÓXIMA tecla, seja qual
    for: o bilhete que a senha de administrador abre, e que a primeira tecla consome."""

    teclas: frozenset[int] = frozenset()
    aprende_ate: float | None = None

    def aprende(self, agora: float) -> bool:
        return self.aprende_ate is not None and agora < self.aprende_ate

    def serve(self, agora: float) -> bool:
        return bool(self.teclas) or self.aprende(agora)


def _linha_da_lista(chave: str, auth: AutorizacaoDoAcionador, agora: float) -> str:
    partes = [chave]
    if auth.teclas:
        partes.append(",".join(str(t) for t in sorted(auth.teclas)))
    if auth.aprende(agora) and auth.aprende_ate is not None:
        partes.append(f"aprende={int(auth.aprende_ate)}")
    return " ".join(partes)


def _entrada_da_lista(linha: str) -> tuple[str, AutorizacaoDoAcionador] | None:
    partes = linha.split()
    if not partes or _CHAVE_DO_ACIONADOR_RE.match(partes[0]) is None:
        return None
    teclas: set[int] = set()
    aprende: float | None = None
    for parte in partes[1:]:
        if _TECLAS_DA_LISTA_RE.match(parte):
            teclas |= {int(t) for t in parte.split(",") if int(t) <= _TECLA_MAXIMA}
        elif (achou := _APRENDE_DA_LISTA_RE.match(parte)) is not None:
            aprende = float(achou.group(1))
    if len(teclas) > MAXIMO_DE_TECLAS_DO_ACIONADOR:
        teclas = set(sorted(teclas)[:MAXIMO_DE_TECLAS_DO_ACIONADOR])
    return partes[0], AutorizacaoDoAcionador(frozenset(teclas), aprende)


def ler_a_lista_dos_acionadores(
    caminho: str | None = None,
) -> dict[str, AutorizacaoDoAcionador]:
    """A lista do root, por chave: as teclas declaradas e o bilhete de aprender de cada uma.

    Arquivo comum, sem symlink, do root (ou de quem roda o broker, na régua), sem escrita do grupo
    nem dos outros, uma linha ``vvvv:pppp:hhhhhhhh [teclas] [aprende=<época>]`` por aparelho. Na
    dúvida, vazia."""
    caminho = ACIONADORES_PATH if caminho is None else caminho
    try:
        fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except OSError:
        return {}
    try:
        st = os.fstat(fd)
        if (
            not stat_mod.S_ISREG(st.st_mode)
            or st.st_uid not in (0, os.geteuid())
            or st.st_mode & 0o022
            or st.st_size > 64 * 1024
        ):
            return {}
        texto = os.read(fd, 64 * 1024).decode("ascii", errors="replace")
    except OSError:
        return {}
    finally:
        os.close(fd)
    achadas = (_entrada_da_lista(linha) for linha in texto.splitlines())
    return {chave: auth for entrada in achadas if entrada is not None for chave, auth in [entrada]}



def _gravar_a_lista(
    caminho: str, mapa: dict[str, AutorizacaoDoAcionador], agora: float
) -> bool:
    provisorio = f"{caminho}.novo"
    linhas = "".join(f"{_linha_da_lista(c, mapa[c], agora)}\n" for c in sorted(mapa))
    try:
        fd = os.open(provisorio, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
                     | os.O_CLOEXEC, 0o644)
        try:
            os.fchmod(fd, 0o644)
            os.write(fd, linhas.encode("ascii"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(provisorio, caminho)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(provisorio)
        return False
    return True


def retirar_o_acionador_autorizado(chave: str, caminho: str | None = None) -> bool:
    """Tira ``chave`` da lista do root (só estreita); True = a chave não está mais lá."""
    caminho = ACIONADORES_PATH if caminho is None else caminho
    if _CHAVE_DO_ACIONADOR_RE.match(chave) is None:
        return False
    antes = ler_a_lista_dos_acionadores(caminho)
    if chave not in antes:
        return True
    return _gravar_a_lista(caminho, {c: a for c, a in antes.items() if c != chave}, time.time())


def aprender_a_tecla(
    chave: str, tecla: int, caminho: str | None = None, agora: float | None = None
) -> bool:
    """Põe ``tecla`` nas teclas da ``chave`` e gasta o bilhete; só com o bilhete de pé.

    O bilhete é o que a senha de administrador abriu (``acionador-raiz autorizar``): vale uma
    tecla e :data:`ACIONADOR_APRENDE_S`. Sem ele, a lista não cresce."""
    caminho = ACIONADORES_PATH if caminho is None else caminho
    agora = time.time() if agora is None else agora
    lista = ler_a_lista_dos_acionadores(caminho)
    auth = lista.get(chave)
    if auth is None or not auth.aprende(agora) or not 0 <= tecla <= _TECLA_MAXIMA:
        return False
    if tecla not in auth.teclas and len(auth.teclas) >= MAXIMO_DE_TECLAS_DO_ACIONADOR:
        return False
    lista[chave] = AutorizacaoDoAcionador(auth.teclas | {tecla}, None)
    return _gravar_a_lista(caminho, lista, agora)


class RetransmissorDoAcionador:
    """Lê o nó do acionador e entrega ao cliente só os eventos das teclas declaradas.

    O fd do ``eventN`` fica no broker, que também segura o ``EVIOCGRAB`` quando o cliente pede
    (``G``/``U`` no socket); o cliente recebe um ``socketpair`` ``SOCK_SEQPACKET`` com quadros
    ``input_event`` das teclas da lista, fechados pelo ``SYN_REPORT``. O ``SYN_DROPPED`` o broker
    resolve sozinho (relê as teclas do kernel e manda a diferença). A lista é relida a cada
    :data:`RELER_A_LISTA_A_CADA_S`: tirar a chave da lista encerra o fluxo.
    """

    def __init__(
        self,
        *,
        no_fd: int,
        sock: socket.socket,
        chave: str,
        caminho_da_lista: str,
        ops: Any,
        log: Callable[..., None],
        node: str = "",
        pode_aprender: bool = False,
        relogio: Callable[[], float] = time.time,
        dono: int | None = None,
    ) -> None:
        self.no_fd = no_fd
        self.pode_aprender = pode_aprender
        self.dono = dono
        self.sock = sock
        self.chave = chave
        self.node = node
        self._lista = caminho_da_lista
        self._ops = ops
        self._log = log
        self._relogio = relogio
        self._auth: AutorizacaoDoAcionador | None = None
        self._lida_em = float("-inf")
        self._estado: set[int] = set()
        self._buraco = False
        self._reter = False
        os.set_blocking(no_fd, False)
        sock.setblocking(False)

    def fds(self) -> tuple[int, int]:
        return self.no_fd, self.sock.fileno()

    def fechar(self) -> None:
        with contextlib.suppress(OSError):
            os.close(self.no_fd)
        with contextlib.suppress(OSError):
            self.sock.close()

    def andar(self) -> bool:
        """Atende o cliente e o nó que estiverem prontos; False = acabou (fechar)."""
        try:
            return self._do_cliente() and self._do_no()
        except OSError:
            return False

    def _autorizacao(self) -> AutorizacaoDoAcionador | None:
        agora = self._relogio()
        if self._auth is None or agora - self._lida_em >= RELER_A_LISTA_A_CADA_S:
            self._lida_em = agora
            self._auth = ler_a_lista_dos_acionadores(self._lista).get(self.chave)
        return self._auth

    def _do_cliente(self) -> bool:
        while True:
            try:
                dado = self.sock.recv(64)
            except (BlockingIOError, InterruptedError):
                return True
            if not dado:
                return False
            for byte in dado:
                if byte in (ord("G"), ord("U")):
                    prender = getattr(self._ops, "prender_acionador", None)
                    if not callable(prender):
                        continue
                    try:
                        prender(self.no_fd, byte == ord("G"))
                    except OSError as exc:
                        self._log("acionador_grab_falhou", node=self.node, errno=exc.errno)

    def _do_no(self) -> bool:
        try:
            dado = os.read(self.no_fd, _EVENTO_DE_ENTRADA.size * 64)
        except (BlockingIOError, InterruptedError):
            return True
        if not dado:
            return False
        auth = self._autorizacao()
        if auth is None:
            self._log("acionador_fluxo_encerrado", node=self.node, motivo="fora_da_lista")
            return False
        util = len(dado) - len(dado) % _EVENTO_DE_ENTRADA.size
        saida: list[tuple[int, int, int, int, int]] = []
        estado = set(self._estado)
        mudou = False
        for sec, usec, tipo, codigo, valor in _EVENTO_DE_ENTRADA.iter_unpack(dado[:util]):
            if tipo == _EV_SYN and codigo == _SYN_DROPPED:
                self._buraco = True
                continue
            if self._buraco or self._reter:
                if tipo == _EV_SYN and codigo == _SYN_REPORT:
                    self._buraco = self._reter = False
                    diferenca, estado = self._ressincronizar(auth, estado)
                    saida.extend(diferenca)
                continue
            if tipo == _EV_KEY and valor in (0, 1, 2):
                auth = self._aprender_se_pode(auth, codigo, valor)
                if codigo not in auth.teclas:
                    continue
                if valor == 0:
                    estado.discard(codigo)
                else:
                    estado.add(codigo)
                saida.append((sec, usec, tipo, codigo, valor))
                mudou = True
            elif tipo == _EV_SYN and codigo == _SYN_REPORT and mudou:
                saida.append((sec, usec, tipo, codigo, valor))
                mudou = False
        if self._emitir(saida):
            self._estado = estado
        return True

    def _aprender_se_pode(
        self, auth: AutorizacaoDoAcionador, codigo: int, valor: int
    ) -> AutorizacaoDoAcionador:
        agora = self._relogio()
        if (not self.pode_aprender or valor != 1 or codigo in auth.teclas
                or not auth.aprende(agora)):
            return auth
        if not aprender_a_tecla(self.chave, codigo, self._lista, agora):
            return auth
        self._log("acionador_tecla_aprendida", node=self.node)
        self._auth = AutorizacaoDoAcionador(auth.teclas | {codigo}, None)
        return self._auth

    def _ressincronizar(
        self, auth: AutorizacaoDoAcionador, estado: set[int]
    ) -> tuple[list[tuple[int, int, int, int, int]], set[int]]:
        ler = getattr(self._ops, "teclas_apertadas", None)
        try:
            agora_no_kernel = set(ler(self.no_fd)) if callable(ler) else set()
        except OSError:
            agora_no_kernel = set()
        alvo = {c for c in agora_no_kernel if c in auth.teclas}
        agora = time.time()
        sec, usec = int(agora), int((agora % 1) * 1_000_000)
        sai = [(sec, usec, _EV_KEY, c, 0) for c in sorted(estado - alvo)]
        sai += [(sec, usec, _EV_KEY, c, 1) for c in sorted(alvo - estado)]
        quadros = [*sai, (sec, usec, _EV_SYN, _SYN_REPORT, 0)] if sai else []
        return quadros, alvo

    def _emitir(self, quadros: list[tuple[int, int, int, int, int]]) -> bool:
        for inicio in range(0, len(quadros), 64):
            lote = b"".join(_EVENTO_DE_ENTRADA.pack(*q) for q in quadros[inicio:inicio + 64])
            try:
                self.sock.send(lote)
            except (BlockingIOError, InterruptedError):
                self._reter = True
                return False
        return True


def motivo_de_recusar_o_acionador(
    node: object,
    chave: object,
    *,
    dev_input_root: str | None = None,
    sys_class_input: str | None = None,
    stat_fn: Callable[[str], Any] = os.stat,
    lstat_fn: Callable[[str], Any] = os.lstat,
) -> str | None:
    """O erro do pedido de abrir ``node`` como o acionador ``chave``; None = é ele, e serve.

    1. caminho canônico literal e chave na forma ``vvvv:pppp:hhhhhhhh``;
    2. nem symlink, e char device com o ``(major, minor)`` do ``/sys/class/input/<base>/dev``;
    3. a identidade do nó no ``/sys`` é a chave pedida (o número do ``event`` não é a identidade);
    4. tem tecla e não é controle de jogo, nem da Sony, nem do uinput.

    NUNCA abre o device; na dúvida, recusa."""
    dev_input_root = _raiz(dev_input_root, "DEV_INPUT_ROOT")
    sys_class_input = _raiz(sys_class_input, "SYS_CLASS_INPUT")
    base = canonical_input_base(node, dev_input_root=dev_input_root)
    if base is None or not isinstance(node, str):
        return "reject_bad_path"
    if not isinstance(chave, str) or _CHAVE_DO_ACIONADOR_RE.match(chave) is None:
        return "reject_bad_path"
    sys_dir = f"{sys_class_input}/{base}"
    try:
        if stat_mod.S_ISLNK(lstat_fn(node).st_mode):
            return "reject_bad_path"
        st = stat_fn(node)
        with open(f"{sys_dir}/dev", encoding="ascii") as fh:
            dev_sysfs = fh.read().strip()
    except OSError:
        return "reject_stale_node"
    if not stat_mod.S_ISCHR(st.st_mode) or dev_sysfs != (
        f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"
    ):
        return "reject_stale_node"
    if chave_do_acionador_no_sys(sys_dir) != chave:
        return "reject_nao_e_o_aparelho_declarado"
    teclas = _teclas_no_sys(sys_dir)
    if (
        not teclas
        or teclas & _MASCARA_DE_CONTROLE
        or chave.startswith(f"{PHYS_VENDOR:04x}:")
        or _RAIZ_DO_UINPUT in os.path.realpath(sys_dir)
    ):
        return "reject_controle_de_jogo"
    return None


_ACL_XATTR = "system.posix_acl_access"
_SEM_ACL = frozenset({errno.ENODATA, errno.EOPNOTSUPP})
_ACL_VERSION = 2
_ACL_TAG_USER_OBJ = 0x01
_ACL_TAG_USER = 0x02
_ACL_TAG_GROUP_OBJ = 0x04
_ACL_TAG_MASK = 0x10
_ACL_TAG_OTHER = 0x20
_ACL_PERM_RW = 0x06
_ACL_ID_UNDEFINED = 0xFFFFFFFF


def encode_access_acl(uid: int) -> bytes:
    """ACL binária equivalente a `chmod 0660` + `setfacl -m u:<uid>:rw`."""
    entries = (
        (_ACL_TAG_USER_OBJ, _ACL_PERM_RW, _ACL_ID_UNDEFINED),
        (_ACL_TAG_USER, _ACL_PERM_RW, uid),
        (_ACL_TAG_GROUP_OBJ, _ACL_PERM_RW, _ACL_ID_UNDEFINED),
        (_ACL_TAG_MASK, _ACL_PERM_RW, _ACL_ID_UNDEFINED),
        (_ACL_TAG_OTHER, 0x00, _ACL_ID_UNDEFINED),
    )
    return struct.pack("<I", _ACL_VERSION) + b"".join(
        struct.pack("<HHI", tag, perm, eid) for tag, perm, eid in entries
    )


def decode_acl_user_uids(blob: bytes) -> set[int]:
    """uids com entrada USER de leitura+escrita na ACL binária (verificação)."""
    uids: set[int] = set()
    if len(blob) < 4 or struct.unpack("<I", blob[:4])[0] != _ACL_VERSION:
        return uids
    offset = 4
    while offset + 8 <= len(blob):
        tag, perm, eid = struct.unpack("<HHI", blob[offset : offset + 8])
        if tag == _ACL_TAG_USER and perm & _ACL_PERM_RW == _ACL_PERM_RW:
            uids.add(eid)
        offset += 8
    return uids


SYS_BUS_HID_DRIVERS = "/sys/bus/hid/drivers"
JANELA_DO_RELIGAR_REVOGADO_S = 60.0
"""Um aparelho religado depois da revogação só se religa de novo passado este prazo."""

_ID_DO_APARELHO_HID_RE = re.compile(
    r"^[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}$"
)
_NOME_DE_DRIVER_HID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class StaleNodeError(Exception):
    """O nome `hidrawN` foi reciclado para OUTRO device entre validar e agir."""


def _mesmo_no(a: os.stat_result, b: os.stat_result) -> bool:
    """Os dois ``stat`` são o mesmo nó: o mesmo device de caractere, ou o mesmo inode."""
    if stat_mod.S_ISCHR(a.st_mode) and stat_mod.S_ISCHR(b.st_mode):
        return a.st_rdev == b.st_rdev
    return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)


def _syscall(numero: int | None, *argumentos: int) -> int:
    """Uma syscall sem embrulho no Python; ``numero`` ``None`` é a arquitetura sem essa syscall."""
    if numero is None:
        raise OSError(errno.ENOSYS, os.strerror(errno.ENOSYS))
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    resposta = int(libc.syscall(ctypes.c_long(numero), *(ctypes.c_long(a) for a in argumentos)))
    if resposta < 0:
        codigo = ctypes.get_errno()
        raise OSError(codigo, os.strerror(codigo))
    return resposta


@dataclass(frozen=True)
class _Processo:
    """O que o broker lê de um processo no ``/proc``: o início, o dono e o nome."""

    inicio: int
    uid: int
    comm: str


class FsAclOps:
    """Operações REAIS de fs (hide/restore/verify/open) — injetável nos testes."""

    def __init__(
        self,
        *,
        sys_class_hidraw: str | None = None,
        dev_input_root: str | None = None,
        sys_class_input: str | None = None,
        sys_class_bluetooth: str | None = None,
        sys_bus_hid_drivers: str | None = None,
        proc_root: str | None = None,
    ) -> None:
        self._sys_class_hidraw = _raiz(sys_class_hidraw, "SYS_CLASS_HIDRAW")
        self._dev_input_root = _raiz(dev_input_root, "DEV_INPUT_ROOT")
        self._sys_class_input = _raiz(sys_class_input, "SYS_CLASS_INPUT")
        self._sys_class_bluetooth = _raiz(sys_class_bluetooth, "SYS_CLASS_BLUETOOTH")
        self._sys_bus_hid_drivers = _raiz(sys_bus_hid_drivers, "SYS_BUS_HID_DRIVERS")
        self._proc_root = _raiz(proc_root, "PROC_ROOT")

    def _sysfs_rdev(self, base: str) -> tuple[int, int] | None:
        """(major, minor) de /sys/class/hidraw/<base>/dev; None = ilegível."""
        try:
            with open(f"{self._sys_class_hidraw}/{base}/dev", encoding="ascii") as fh:
                raw = fh.read().strip()
            major_s, sep, minor_s = raw.partition(":")
            if not sep:
                return None
            return (int(major_s), int(minor_s))
        except (OSError, ValueError):
            return None

    def _sysfs_hid_identity_ok(self, base: str) -> bool:
        """True sse o pai HID de `base` é DualSense 054c:0ce6/0df2 FÍSICO, OU o
        uevent é ILEGÍVEL. Cinto do S-4 contra minor-reuse no hide/restore (o fd
        O_PATH do _pin não faz HIDIOCGRAWINFO): re-lê o HID_ID do uevent;
        identidade legível e != DualSense ⇒ False (gone, nunca chmod/ACL num
        device alheio). Ilegível ⇒ True: esconder/apagar o uevent exige root, e
        um atacante não-root (a ameaça do minor-reuse) nunca chega a esse estado.

        STEAM-NO-FISICO-01: desde que o Edge físico (0df2) entrou, o PID não
        separa mais o físico do NOSSO vpad — os dois são 0003:054C:0DF2 pelo
        cabo. O cinto então pergunta também o que só o vpad tem
        (`_e_o_nosso_vpad`): um nome reciclado para um vpad NUNCA recebe chmod,
        porque fechar o vpad é tirar o controle do jogo.
        """
        try:
            with open(
                f"{self._sys_class_hidraw}/{base}/device/uevent", encoding="ascii"
            ) as fh:
                uevent = _parse_uevent_text(fh.read())
        except OSError:
            return True
        match = _HID_ID_VALUE_RE.match(uevent.get("HID_ID", ""))
        if match is None:
            return False
        if int(match.group(2), 16) != PHYS_VENDOR:
            return False
        if int(match.group(3), 16) not in PHYS_PRODUCTS:
            return False
        pai = os.path.realpath(f"{self._sys_class_hidraw}/{base}/device")
        return not _e_o_nosso_vpad(uevent, pai, int(match.group(1), 16))

    def pai_hid_do_no(self, base: str) -> str | None:
        """O aparelho que o nome `base` é AGORA: o pai HID dele. Só leitura."""
        classe = f"{self._sys_class_hidraw}/{base}"
        try:
            os.lstat(classe)
        except FileNotFoundError:
            return ""
        except OSError:
            return None
        try:
            os.readlink(f"{classe}/device")
        except OSError:
            return None
        return os.path.realpath(f"{classe}/device")

    def _pin(self, node: str, base: str) -> int | None:
        """O_PATH no nó + fstat cruzado com o sysfs. None = sumiu/reciclado (gone)."""
        try:
            fd = os.open(node, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError:
            return None
        st = os.fstat(fd)
        if not self._e_char_device(st.st_mode) or self._sysfs_rdev(base) != (
            os.major(st.st_rdev),
            os.minor(st.st_rdev),
        ):
            os.close(fd)
            return None
        if not self._sysfs_hid_identity_ok(base):
            os.close(fd)
            return None
        return fd

    def hide(self, node: str, base: str) -> None:
        """`setfacl -b` + `chmod 0600` → só root abre. Fd já aberto sobrevive."""
        fd = self._pin(node, base)
        if fd is None:
            raise FileNotFoundError(node)
        try:
            ref = f"/proc/self/fd/{fd}"
            if self._ja_esta_no_alvo(fd, None):
                return
            with contextlib.suppress(OSError):
                os.removexattr(ref, _ACL_XATTR)
            os.chmod(ref, 0o600)
        finally:
            os.close(fd)

    def restore(self, node: str, base: str, uid: int) -> None:
        """`chmod 0660` + ACL `u:<uid>:rw` — reverte exatamente o hide."""
        fd = self._pin(node, base)
        if fd is None:
            raise FileNotFoundError(node)
        try:
            ref = f"/proc/self/fd/{fd}"
            if self._ja_esta_no_alvo(fd, uid):
                return
            os.chmod(ref, 0o660)
            os.setxattr(ref, _ACL_XATTR, encode_access_acl(uid))
        finally:
            os.close(fd)

    def _pin_externo(self, node: str, base: str, pai: str) -> int | None:
        """O_PATH no nó do controle de fora; None = sumiu ou o nome é de outro aparelho."""
        try:
            fd = os.open(node, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError as exc:
            _log("externo_nao_pinou", node=node, err=str(exc))
            return None
        st = os.fstat(fd)
        if not self._e_char_device(st.st_mode) or self._sysfs_rdev(base) != (
            os.major(st.st_rdev),
            os.minor(st.st_rdev),
        ) or self.pai_hid_do_no(base) != pai:
            os.close(fd)
            return None
        return fd

    def esconder_externo(self, node: str, base: str, pai: str) -> tuple[int, bytes | None]:
        """Guarda o modo e a ACL do nó, e o fecha (`0600` sem ACL). Devolve o que guardou."""
        fd = self._pin_externo(node, base, pai)
        if fd is None:
            raise FileNotFoundError(node)
        try:
            ref = f"/proc/self/fd/{fd}"
            modo = stat_mod.S_IMODE(os.fstat(fd).st_mode)
            try:
                acl: bytes | None = os.getxattr(ref, _ACL_XATTR)
            except OSError as exc:
                if exc.errno not in _SEM_ACL:
                    raise
                acl = None
            if acl is not None:
                os.removexattr(ref, _ACL_XATTR)
            os.chmod(ref, 0o600)
            return modo, acl
        finally:
            os.close(fd)

    def devolver_externo(
        self, node: str, base: str, pai: str, modo: int, acl: bytes | None
    ) -> None:
        """Devolve ao nó o modo e a ACL de antes do esconderijo, e só ao MESMO aparelho."""
        fd = self._pin_externo(node, base, pai)
        if fd is None:
            raise FileNotFoundError(node)
        try:
            ref = f"/proc/self/fd/{fd}"
            os.chmod(ref, modo)
            if acl is not None:
                os.setxattr(ref, _ACL_XATTR, acl)
            else:
                with contextlib.suppress(OSError):
                    os.removexattr(ref, _ACL_XATTR)
        finally:
            os.close(fd)

    @staticmethod
    def _ja_esta_no_alvo(fd: int, uid: int | None) -> bool:
        """O nó pinado já está como a escrita o deixaria? Na dúvida, «não»."""
        try:
            modo = stat_mod.S_IMODE(os.fstat(fd).st_mode)
        except OSError:
            return False
        ref = f"/proc/self/fd/{fd}"
        if uid is None:
            if modo != 0o600:
                return False
            try:
                os.getxattr(ref, _ACL_XATTR)
            except OSError as exc:
                return exc.errno in _SEM_ACL
            return False
        if modo != 0o660:
            return False
        try:
            return os.getxattr(ref, _ACL_XATTR) == encode_access_acl(uid)
        except OSError:
            return False

    def aparelho_e_driver_hid(self, base: str) -> tuple[str, str] | None:
        """``(id do aparelho HID, driver)`` do pai de ``/sys/class/hidraw/<base>``.

        ``None`` = sem driver preso, ou nome fora da forma do kernel (nada vira
        caminho sem passar aqui). O link que some no meio levanta ``OSError``.
        """
        sys_dir = f"{self._sys_class_hidraw}/{base}"
        if not os.path.islink(f"{sys_dir}/device/driver"):
            return None
        aparelho = os.path.basename(os.path.realpath(f"{sys_dir}/device"))
        driver = os.path.basename(os.readlink(f"{sys_dir}/device/driver"))
        if _ID_DO_APARELHO_HID_RE.match(aparelho) is None:
            return None
        if _NOME_DE_DRIVER_HID_RE.match(driver) is None:
            return None
        return aparelho, driver

    def soltar_driver_hid(self, aparelho: str, driver: str) -> None:
        """Escreve o id em ``<driver>/unbind``: o kernel apaga o ``hidraw`` do aparelho."""
        _escrever_attr(f"{self._sys_bus_hid_drivers}/{driver}/unbind", aparelho)

    def prender_driver_hid(self, aparelho: str, driver: str) -> None:
        """Escreve o id em ``<driver>/bind``: o kernel recria o ``hidraw`` do aparelho."""
        _escrever_attr(f"{self._sys_bus_hid_drivers}/{driver}/bind", aparelho)

    def is_exposed_to(self, node: str, uid: int | None) -> bool:
        """True se o nó está no estado canônico exposto (0660 + ACL do uid).

        ``uid=None`` = exposto a ALGUÉM (a varredura de quando não se sabe quem).
        """
        try:
            st = os.stat(node)
            if stat_mod.S_IMODE(st.st_mode) != 0o660:
                return False
            blob = os.getxattr(node, _ACL_XATTR)
        except OSError:
            return False
        uids = decode_acl_user_uids(blob)
        return bool(uids) if uid is None else uid in uids

    def open_node(self, node: str, base: str) -> int:
        """open(2) O_RDWR|O_CLOEXEC|O_NOFOLLOW + revalidação pós-open NO fd."""
        fd = os.open(node, os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW)
        try:
            st = os.fstat(fd)
        except OSError:
            os.close(fd)
            raise
        if not stat_mod.S_ISCHR(st.st_mode) or self._sysfs_rdev(base) != (
            os.major(st.st_rdev),
            os.minor(st.st_rdev),
        ):
            os.close(fd)
            raise StaleNodeError(node)
        try:
            buf = bytearray(struct.calcsize(_HIDRAW_DEVINFO_FMT))
            fcntl.ioctl(fd, _HIDIOCGRAWINFO, buf, True)
            _bus, vendor, product = struct.unpack(_HIDRAW_DEVINFO_FMT, bytes(buf))
        except OSError:
            os.close(fd)
            raise StaleNodeError(node) from None
        if not _hidraw_devinfo_identity_ok(vendor, product):
            os.close(fd)
            raise StaleNodeError(node)
        if not self._sysfs_hid_identity_ok(base):
            os.close(fd)
            raise StaleNodeError(node)
        return fd


    def entradas_do_no(self, base: str) -> list[tuple[str, str]]:
        """`(nó em /dev/input, diretório dele no sysfs)` de cada nó de entrada do aparelho."""
        try:
            hid = os.path.realpath(f"{self._sys_class_hidraw}/{base}/device")
            with open(f"{hid}/uevent", encoding="ascii", errors="replace") as fh:
                uevent = _parse_uevent_text(fh.read())
            inputs = sorted(os.listdir(f"{hid}/input"))
        except OSError:
            return []
        if not _pai_hid_e_dualsense_fisico(
            hid, uevent, sys_class_bluetooth=self._sys_class_bluetooth
        ):
            return []
        saida: list[tuple[str, str]] = []
        for pasta in inputs:
            if not pasta.startswith("input"):
                continue
            input_dir = f"{hid}/input/{pasta}"
            try:
                with open(f"{input_dir}/name", encoding="utf-8", errors="replace") as fh:
                    nome = fh.read().strip()
                filhos = sorted(os.listdir(input_dir))
            except OSError:
                continue
            for filho in filhos:
                if _ENTRADA_BASE_RE.match(filho) is None:
                    continue
                if filho.startswith("js") and nome.endswith(_SUFIXO_DO_MOVIMENTO):
                    continue
                saida.append((f"{self._dev_input_root}/{filho}", f"{input_dir}/{filho}"))
        return saida

    _e_char_device = staticmethod(stat_mod.S_ISCHR)

    def _pin_entrada(self, node: str, sys_dir: str) -> int | None:
        """O_PATH no nó de entrada + fstat cruzado com o `dev` do sysfs DELE."""
        try:
            fd = os.open(node, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError:
            return None
        try:
            st = os.fstat(fd)
            with open(f"{sys_dir}/dev", encoding="ascii") as fh:
                dev_sysfs = fh.read().strip()
        except OSError:
            os.close(fd)
            return None
        if not self._e_char_device(st.st_mode) or dev_sysfs != (
            f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"
        ):
            os.close(fd)
            return None
        return fd

    @staticmethod
    def _entrada_aberta_a_alguem(st: os.stat_result) -> bool:
        """O nó abre para alguém além do root?"""
        return stat_mod.S_IMODE(st.st_mode) & 0o077 != 0

    def fechar_entradas(self, base: str) -> tuple[list[str], list[str]]:
        """`setfacl -b` + `chmod 0600` em cada nó de entrada: `(mudados, falhos)`."""
        mudados: list[str] = []
        falhos: list[str] = []
        for node, sys_dir in self.entradas_do_no(base):
            fd = self._pin_entrada(node, sys_dir)
            if fd is None:
                continue
            try:
                aberto = self._entrada_aberta_a_alguem(os.fstat(fd))
                if self._ja_esta_no_alvo(fd, None):
                    continue
                ref = f"/proc/self/fd/{fd}"
                with contextlib.suppress(OSError):
                    os.removexattr(ref, _ACL_XATTR)
                os.chmod(ref, 0o600)
                if aberto:
                    mudados.append(node)
            except OSError:
                falhos.append(node)
            finally:
                os.close(fd)
        return mudados, falhos

    def abrir_entradas(self, base: str, uid: int) -> tuple[list[str], list[str]]:
        """`chmod 0660` + ACL `u:<uid>:rw` em cada nó de entrada: `(mudados, falhos)`."""
        mudados: list[str] = []
        falhos: list[str] = []
        for node, sys_dir in self.entradas_do_no(base):
            fd = self._pin_entrada(node, sys_dir)
            if fd is None:
                continue
            try:
                ja_aberto = self._exposta_ao_uid(fd, uid)
                if self._ja_esta_no_alvo(fd, uid):
                    continue
                ref = f"/proc/self/fd/{fd}"
                os.chmod(ref, 0o660)
                os.setxattr(ref, _ACL_XATTR, encode_access_acl(uid))
                if not ja_aberto:
                    mudados.append(node)
            except OSError:
                falhos.append(node)
            finally:
                os.close(fd)
        return mudados, falhos

    @staticmethod
    def _exposta_ao_uid(fd: int, uid: int) -> bool:
        """O nó pinado está no estado canônico exposto (0660 + ACL do uid)?"""
        try:
            if stat_mod.S_IMODE(os.fstat(fd).st_mode) != 0o660:
                return False
            blob = os.getxattr(f"/proc/self/fd/{fd}", _ACL_XATTR)
        except OSError:
            return False
        return uid in decode_acl_user_uids(blob)

    def entradas_abertas(self, base: str) -> list[str]:
        """Os nós de entrada do aparelho que abrem para alguém além do root."""
        abertas: list[str] = []
        for node, _sys_dir in self.entradas_do_no(base):
            try:
                if self._entrada_aberta_a_alguem(os.stat(node)):
                    abertas.append(node)
            except OSError:
                continue
        return abertas

    def entradas_fechadas_para(self, base: str, uid: int) -> list[str]:
        """Os nós de entrada do aparelho que NÃO estão expostos ao `uid`."""
        fechadas: list[str] = []
        for node, _sys_dir in self.entradas_do_no(base):
            if not self.is_exposed_to(node, uid):
                fechadas.append(node)
        return fechadas

    def open_entrada(self, node: str, base: str) -> int:
        """open(2) de um nó de ENTRADA + revalidação pós-open NO fd.

        O espelho do `open_node` para o evdev: o rdev do fd tem de casar o
        sysfs do `base`, o EVIOCGID do PRÓPRIO fd tem de ser DualSense
        054c:0ce6/0df2 por USB ou BT, e o pai HID não pode ter as marcas do
        nosso vpad (o EVIOCGID não separa o Edge físico do vpad, os dois são
        0003:054c:0df2 pelo cabo). Qualquer falha fecha o fd e levanta
        `StaleNodeError`; nenhum caminho vaza fd.
        """
        fd = os.open(node, os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW)
        try:
            st = os.fstat(fd)
            with open(f"{self._sys_class_input}/{base}/dev", encoding="ascii") as fh:
                dev_sysfs = fh.read().strip()
        except OSError:
            os.close(fd)
            raise StaleNodeError(node) from None
        if not self._e_char_device(st.st_mode) or dev_sysfs != (
            f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"
        ):
            os.close(fd)
            raise StaleNodeError(node)
        try:
            bus, vendor, product, _versao = self._ler_input_id(fd)
        except OSError:
            os.close(fd)
            raise StaleNodeError(node) from None
        if bus not in ACCEPTED_BUSES or vendor != PHYS_VENDOR or product not in PHYS_PRODUCTS:
            os.close(fd)
            raise StaleNodeError(node)
        try:
            pai = os.path.realpath(f"{self._sys_class_input}/{base}/device/device")
            with open(f"{pai}/uevent", encoding="ascii", errors="replace") as fh:
                uevent = _parse_uevent_text(fh.read())
        except OSError:
            os.close(fd)
            raise StaleNodeError(node) from None
        if _e_o_nosso_vpad(uevent, pai, bus):
            os.close(fd)
            raise StaleNodeError(node)
        return fd

    def open_acionador(self, node: str, base: str, chave: str) -> int:
        """open(2) só de leitura do nó do acionador declarado + revalidação pós-open NO fd.

        O rdev do fd tem de casar o sysfs do `base`, e a identidade do `base` no sysfs tem de
        ser a `chave` de novo (o nó que trocou de aparelho entre a validação e o open sai
        como `StaleNodeError`). Só leitura: a ponte lê as teclas e prende o nó, nada escreve."""
        fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
        sys_dir = f"{self._sys_class_input}/{base}"
        try:
            st = os.fstat(fd)
            with open(f"{sys_dir}/dev", encoding="ascii") as fh:
                dev_sysfs = fh.read().strip()
        except OSError:
            os.close(fd)
            raise StaleNodeError(node) from None
        if (
            not self._e_char_device(st.st_mode)
            or dev_sysfs != f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"
            or chave_do_acionador_no_sys(sys_dir) != chave
        ):
            os.close(fd)
            raise StaleNodeError(node)
        return fd

    @staticmethod
    def prender_acionador(fd: int, prender: bool) -> None:
        """``EVIOCGRAB`` no nó do acionador: o teclado sai da sessão enquanto o broker o segura."""
        fcntl.ioctl(fd, EVIOCGRAB, 1 if prender else 0)

    @staticmethod
    def teclas_apertadas(fd: int) -> set[int]:
        """``EVIOCGKEY``: as teclas que o kernel diz apertadas agora no nó."""
        buf = bytearray(96)
        fcntl.ioctl(fd, _EVIOCGKEY, buf, True)
        return {i * 8 + b for i, byte in enumerate(buf) for b in range(8) if byte >> b & 1}

    @staticmethod
    def _ler_input_id(fd: int) -> tuple[int, int, int, int]:
        """EVIOCGID do PRÓPRIO fd: `(bustype, vendor, product, version)`."""
        buf = bytearray(struct.calcsize(_INPUT_ID_FMT))
        fcntl.ioctl(fd, _EVIOCGID, buf, True)
        bus, vendor, product, versao = struct.unpack(_INPUT_ID_FMT, bytes(buf))
        return int(bus), int(vendor), int(product), int(versao)

    def processo(self, pid: int) -> _Processo | None:
        """O início (campo 22 do ``stat``), o uid real e o ``comm`` de ``pid``; ``None`` = sumiu."""
        pasta = f"{self._proc_root}/{pid}"
        with contextlib.suppress(FileNotFoundError, ProcessLookupError):
            with open(f"{pasta}/stat", encoding="ascii", errors="replace") as fh:
                campos = fh.read().rsplit(")", 1)[-1].split()
            with open(f"{pasta}/status", encoding="ascii", errors="replace") as fh:
                uid = next((int(linha.split()[1]) for linha in fh if linha.startswith("Uid:")),
                           None)
            with open(f"{pasta}/comm", encoding="utf-8", errors="replace") as fh:
                comm = fh.read().strip()
            if uid is None or len(campos) < 20 or not campos[19].isdigit():
                return None
            return _Processo(inicio=int(campos[19]), uid=uid, comm=comm)
        return None

    def inicio_do_processo(self, pid: int) -> int | None:
        """O início de ``pid`` no relógio do boot: o par ``(pid, início)`` não se recicla."""
        proc = self.processo(pid)
        return None if proc is None else proc.inicio

    def _fechados(self, nos: list[tuple[str, str]]) -> dict[str, tuple[str, os.stat_result]]:
        """Dos ``(nó, sysfs)``, os que estão FECHADOS agora (``0600`` sem ACL), pelo nome."""
        fechados: dict[str, tuple[str, os.stat_result]] = {}
        for node, sys_dir in nos:
            fd = self._pin_entrada(node, sys_dir)
            if fd is None:
                continue
            try:
                if self._ja_esta_no_alvo(fd, None):
                    fechados[os.path.basename(node)] = (node, os.fstat(fd))
            finally:
                os.close(fd)
        return fechados

    def _seguradores(
        self, alvos: dict[str, tuple[str, os.stat_result]]
    ) -> list[tuple[int, int, str, os.stat_result]]:
        """``(pid, fd, nó, stat do nó)`` de cada descritor aberto num dos ``alvos``.

        O processo ou o descritor que some no meio da varredura não conta; o ``/proc`` que
        não se lê levanta, e quem chama o diz no diário. Sem o ``CAP_SYS_PTRACE``, o
        ``ProtectProc=invisible`` da unit esconde os processos da sessão, e a varredura volta
        vazia: é a unit que garante a capacidade.
        """
        pids = sorted(int(n) for n in os.listdir(self._proc_root) if n.isdigit())
        achados: list[tuple[int, int, str, os.stat_result]] = []
        for pid in pids:
            pasta = f"{self._proc_root}/{pid}/fd"
            with contextlib.suppress(FileNotFoundError, ProcessLookupError):
                for nome in sorted(os.listdir(pasta), key=lambda n: (len(n), n)):
                    if not nome.isdigit():
                        continue
                    with contextlib.suppress(FileNotFoundError):
                        alvo = alvos.get(os.path.basename(os.readlink(f"{pasta}/{nome}")))
                        if alvo is not None and _mesmo_no(os.stat(f"{pasta}/{nome}"), alvo[1]):
                            achados.append((pid, int(nome), alvo[0], alvo[1]))
        return achados

    @staticmethod
    def _tomar_o_fd(pid: int, fd: int) -> int:
        """Uma cópia, no broker, do descritor ``fd`` de ``pid`` (``pidfd_getfd``)."""
        pidfd = os.pidfd_open(pid)
        try:
            return _syscall(_SYS_PIDFD_GETFD, pidfd, fd, 0)
        finally:
            os.close(pidfd)

    @staticmethod
    def _revogar_o_fd(fd: int) -> None:
        """``EVIOCREVOKE``: a descrição perde o nó, em todo processo que a segura."""
        fcntl.ioctl(fd, EVIOCREVOKE, 0)

    @staticmethod
    def _mesma_descricao(pid_a: int, fd_a: int, pid_b: int, fd_b: int) -> bool:
        """Os dois descritores são a MESMA descrição (``kcmp``)? Sem resposta, ``OSError``."""
        return _syscall(_SYS_KCMP, pid_a, pid_b, _KCMP_FILE, fd_a, fd_b) == 0

    def _divide_a_descricao(self, pid: int, fd: int, donos: list[tuple[int, int]]) -> bool | None:
        """O ``fd`` de ``pid`` é a descrição de um dono? ``None`` = sem resposta do ``kcmp``."""
        sem_resposta = False
        for dono, fd_do_dono in donos:
            try:
                if self._mesma_descricao(pid, fd, dono, fd_do_dono):
                    return True
            except OSError:
                sem_resposta = True
        return None if sem_resposta else False

    def _revogar_um(self, pid: int, fd: int, node: str, alvo: os.stat_result) -> str | None:
        """Tira o nó do descritor de fora; ``None`` = já revogado ou já é outro arquivo."""
        if _EVENT_BASE_RE.match(os.path.basename(node)) is None:
            return "sem_revoke"
        try:
            tomado = self._tomar_o_fd(pid, fd)
        except OSError as exc:
            return f"falhou_{errno.errorcode.get(exc.errno or 0, exc.errno)}"
        try:
            if not _mesmo_no(os.fstat(tomado), alvo):
                return None
            self._revogar_o_fd(tomado)
        except OSError as exc:
            if exc.errno == errno.ENODEV:
                return None
            return f"falhou_{errno.errorcode.get(exc.errno or 0, exc.errno)}"
        finally:
            os.close(tomado)
        return "revogado"

    def _revogar_nos(
        self, nos: list[tuple[str, str]], poupado: Callable[[int, int], bool]
    ) -> list[tuple[str, int, str, str]]:
        """Os descritores de fora nos ``nos`` FECHADOS: ``(nó, pid, comm, desfecho)``.

        Fica quem tem o nó por direito: o broker, o root (o ``logind`` que cede o nó ao
        compositor), o cliente do broker (``poupado``) e quem divide a descrição com um
        deles. O resto perde o ``eventN``; o ``jsN`` e o hidraw não têm revoke e voltam
        com o desfecho ``sem_revoke``. Sem resposta do ``kcmp`` contra um dono do mesmo nó,
        o descritor fica, porque revogá-lo podia tirar o nó do daemon, e volta com o
        desfecho ``sem_kcmp``.
        """
        alvos = self._fechados(nos)
        if not alvos:
            return []
        seguradores = self._seguradores(alvos)
        processos = {pid: self.processo(pid) for pid in {s[0] for s in seguradores}}
        eu = os.getpid()

        def de_direito(pid: int) -> bool:
            proc = processos.get(pid)
            return proc is not None and (pid == eu or proc.uid == 0 or poupado(pid, proc.inicio))

        donos = [(pid, fd, node) for pid, fd, node, _st in seguradores if de_direito(pid)]
        saida: list[tuple[str, int, str, str]] = []
        for pid, fd, node, alvo in seguradores:
            proc = processos.get(pid)
            if proc is None or de_direito(pid):
                continue
            divide = self._divide_a_descricao(pid, fd, [(p, f) for p, f, n in donos if n == node])
            if divide:
                continue
            desfecho = "sem_kcmp" if divide is None else self._revogar_um(pid, fd, node, alvo)
            if desfecho is not None:
                saida.append((node, pid, proc.comm, desfecho))
        return saida

    def revogar_quem_escapou(
        self, canon: str, base: str, poupado: Callable[[int, int], bool]
    ) -> list[tuple[str, int, str, str]]:
        """O hidraw ``canon`` e os nós de entrada do físico ``base``: quem os segura de fora."""
        nos = [(canon, f"{self._sys_class_hidraw}/{base}"), *self.entradas_do_no(base)]
        return self._revogar_nos(nos, poupado)

    def revogar_quem_escapou_da_entrada(
        self, canon: str, base: str, poupado: Callable[[int, int], bool]
    ) -> list[tuple[str, int, str, str]]:
        """O nó de entrada ``canon`` (``base`` = ``eventN``): quem o segura de fora."""
        return self._revogar_nos([(canon, f"{self._sys_class_input}/{base}")], poupado)

    def ha_dono_de_direito(
        self, canon: str, base: str, poupado: Callable[[int, int], bool]
    ) -> bool:
        """Alguém do Hefesto (o broker, um cliente vivo ou quem recebeu um nó) segura o aparelho?

        Vale para o hidraw ``canon`` e os nós de entrada do físico ``base``. O root não conta:
        o ``logind`` que cede o nó ao compositor sobrevive à queda do nó, como na primeira
        entrega. Quem religar o driver de um aparelho com dono de direito derrubaria o daemon.
        """
        nos = [(canon, f"{self._sys_class_hidraw}/{base}"), *self.entradas_do_no(base)]
        alvos = self._fechados(nos)
        if not alvos:
            return False
        eu = os.getpid()
        for pid, _fd, _node, _st in self._seguradores(alvos):
            proc = self.processo(pid)
            if proc is None:
                continue
            if pid == eu or (proc.uid != 0 and poupado(pid, proc.inicio)):
                return True
        return False


def reinicio_sem_abrir_pedido(
    path: str = REINICIO_SEM_ABRIR_PATH,
    *,
    agora: Callable[[], float] = time.time,
    dono_esperado: int = 0,
) -> bool:
    """O broker está sendo REINICIADO de propósito, e não pode abrir o físico?"""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if not stat_mod.S_ISREG(st.st_mode):
        return False
    if st.st_uid != dono_esperado:
        return False
    if stat_mod.S_IMODE(st.st_mode) & 0o022:
        return False
    idade = agora() - st.st_mtime
    return -5.0 <= idade <= REINICIO_SEM_ABRIR_VALIDADE_S


CONFIGFS_GADGETS = "/sys/kernel/config/usb_gadget"
SYS_PLATFORM = "/sys/devices/platform"
SYS_CLASS_UDC = "/sys/class/udc"
PAD_USB_MAX = 8
PAD_USB_NOME = "hefesto-pad-"
PAD_USB_FUNCAO = "hid.usb0"
PAD_USB_CONFIG = "c.1"
PAD_USB_DESCRITORES_SHA256 = frozenset(
    {"4f48767516627510521512af13c20a064877465122b7bcc7cac1f3b608d37994"}
)
PAD_USB_VESTIDOS: dict[tuple[int, int], str] = {
    (PHYS_VENDOR, VPAD_PRODUCT): "DualSense Edge Wireless Controller",
    (PHYS_VENDOR, PHYS_PRODUCT): "DualSense Wireless Controller",
}
_SERIAL_DO_PAD_RE = re.compile(r"^hefesto-pad-(?:[0-9]{2}-)?[0-9a-f]{12}$")


def porta_do_serial(serial: str) -> int | None:
    """A porta de alta velocidade do ``vhci_hcd.0`` que o número do serial pede.

    ``hefesto-pad-NN-<12 hex>`` pede a porta ``NN - 1`` (o P1 na 0, que o kernel
    mostra como ``5-1``); o serial sem número, ou além das portas, não pede.
    """
    prefixo = "hefesto-pad-"
    cabeca = serial[len(prefixo):].split("-", 1)[0] if serial.startswith(prefixo) else ""
    if len(cabeca) != 2 or not cabeca.isdigit() or not 1 <= int(cabeca) <= PAD_USB_MAX:
        return None
    return int(cabeca) - 1
_VUDC_RE = re.compile(r"^usbip-vudc\.[0-9]+$")
_VHCI_LIVRE = 4
_VELOCIDADES = {"low-speed": 1, "full-speed": 2, "high-speed": 3, "super-speed": 5}
_VELOCIDADE_PADRAO = 3


class PadUsbSemContratoError(OSError):
    """O kernel não cumpre um contrato do pad em USB; ``contrato`` diz qual."""

    def __init__(self, contrato: str, detalhe: str = "") -> None:
        super().__init__(errno.ENODEV, f"{contrato}: {detalhe}".rstrip(": "))
        self.contrato = contrato


@dataclass
class RaizesDoPad:
    """Onde o pad em USB mexe — injetável para a régua (nunca o /sys real).

    O padrão se lê do módulo na hora de nascer, e não na definição da classe:
    é assim que o ``conftest`` desvia todo ``BrokerState()`` da suíte do
    configfs da máquina sem passar raízes uma a uma.
    """

    configfs: str = field(default_factory=lambda: CONFIGFS_GADGETS)
    plataforma: str = field(default_factory=lambda: SYS_PLATFORM)
    classe_udc: str = field(default_factory=lambda: SYS_CLASS_UDC)
    dev: str = field(default_factory=lambda: DEV_ROOT)


def _escrever_attr(caminho: str, valor: str | bytes) -> None:
    """Escreve num atributo que o kernel JÁ publicou (sem ``O_CREAT``: o que
    falta é contrato que falta, e não arquivo a criar)."""
    dados = valor if isinstance(valor, bytes) else valor.encode("ascii")
    fd = os.open(caminho, os.O_WRONLY | os.O_CLOEXEC | os.O_TRUNC)
    try:
        os.write(fd, dados)
    finally:
        os.close(fd)


def _conceder_ao_uid(fd: int, uid: int) -> None:
    """``chmod 0660`` + ACL ``u:<uid>:rw`` no inode pinado (o ``restore``)."""
    ref = f"/proc/self/fd/{fd}"
    os.chmod(ref, 0o660)
    os.setxattr(ref, _ACL_XATTR, encode_access_acl(uid))


def _ler_attr(caminho: str) -> str:
    try:
        with open(caminho, encoding="ascii", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


class PadUsbOps:
    """As operações de raiz do pad em USB: configfs, vudc, vhci e /dev/hidgN.

    ``remover`` é o ``rmdir`` (a régua injeta um que recusa, como o configfs,
    diretório com grupo dentro); ``povoar`` faz, na régua, o que o configfs
    faz sozinho ao nascer um grupo (publicar os atributos dele); ``abrir``,
    ``rdev_de`` e ``conceder`` servem ao ``/dev/hidgN``, que não se cria sem root.

    O broker NÃO abre o ``/dev/hidgN`` para ler e escrever: o grupo ``hidg``
    só aparece no ``/proc/devices`` quando nasce a primeira instância da
    função (medido em 07/10/2026: com o ``usb_f_hid`` carregado e nenhum
    gadget, não há linha ``hidg``), e o ``DeviceAllow=char-hidg`` da unit,
    resolvido no start, não acharia o grupo. O broker pina o nó por
    ``O_PATH`` (que o cgroup de device não barra), concede ``rw`` ao uid da
    sessão no MESMO inode (``chmod 0660`` + ACL, como o ``restore``) e
    entrega o fd ``O_PATH``; o daemon reabre por ``/proc/self/fd/N``, sem
    janela de troca de nó.
    """

    def __init__(
        self,
        raizes: RaizesDoPad | None = None,
        *,
        remover: Callable[[str], None] = os.rmdir,
        abrir: Callable[[str], int] | None = None,
        rdev_de: Callable[[int], int] | None = None,
        conceder: Callable[[int, int], None] | None = None,
        par_de_sockets: Callable[[], tuple[socket.socket, socket.socket]] | None = None,
        povoar: Callable[[str], None] | None = None,
    ) -> None:
        self.raizes = raizes if raizes is not None else RaizesDoPad()
        self._remover = remover
        self._povoar = povoar or (lambda _grupo: None)
        self._abrir = abrir or (
            lambda p: os.open(p, os.O_PATH | os.O_CLOEXEC | os.O_NOFOLLOW)
        )
        self._rdev_de = rdev_de or (lambda fd: os.fstat(fd).st_rdev)
        self._conceder = conceder or _conceder_ao_uid
        self._par = par_de_sockets or (
            lambda: socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        )

    def gadgets_nossos(self) -> list[str]:
        try:
            nomes = os.listdir(self.raizes.configfs)
        except OSError:
            return []
        return sorted(n for n in nomes if n.startswith(PAD_USB_NOME))

    def vudcs(self) -> list[str]:
        """Todo ``usbip-vudc.N`` que o kernel publica, livre ou preso."""
        try:
            return sorted(n for n in os.listdir(self.raizes.classe_udc) if _VUDC_RE.match(n))
        except OSError:
            return []

    def udcs_livres(self) -> list[str]:
        udcs = self.vudcs()
        try:
            gadgets = os.listdir(self.raizes.configfs)
        except OSError:
            gadgets = []
        presos = {_ler_attr(f"{self.raizes.configfs}/{g}/UDC") for g in gadgets}
        return [u for u in udcs if u not in presos]

    def porta_livre(self, preferida: int | None = None) -> int:
        """A porta ``preferida`` do ``vhci_hcd.0``, se livre; senão a primeira livre.

        A preferida é a do número do jogador no serial (:func:`porta_do_serial`):
        o pad do P1 na 5-1, o do P2 na 5-2. Quem ordena os pads pela porta vê a
        mesma ordem de quem os ordena pelo serial (O-PAR-DO-PAD, 12/10/2026).
        """
        status = f"{self.raizes.plataforma}/vhci_hcd.0/status"
        try:
            with open(status, encoding="ascii", errors="replace") as fh:
                linhas = fh.read().splitlines()
        except OSError as exc:
            raise PadUsbSemContratoError("vhci_hcd", "sem o status do vhci_hcd.0") from exc
        livres: list[int] = []
        for linha in linhas[1:]:
            campos = linha.split()
            if len(campos) < 3 or campos[0] != "hs":
                continue
            if not (campos[1].isdigit() and campos[2].isdigit()):
                continue
            if int(campos[2]) == _VHCI_LIVRE:
                livres.append(int(campos[1]))
        if not livres:
            raise OSError(errno.EBUSY, "nenhuma porta livre no vhci_hcd.0")
        return preferida if preferida in livres else livres[0]

    def montar(
        self, nome: str, serial: str, descritor: bytes, udc: str, par: tuple[int, int]
    ) -> None:
        """O gadget com UMA função ``hid``, sem OUT, preso ao ``udc``, vestindo ``par``.

        ``par`` já foi conferido contra :data:`PAD_USB_VESTIDOS` (um par fora
        da lista levanta ``KeyError`` antes de nascer qualquer grupo).
        """
        vendor, product = par
        produto_usb = PAD_USB_VESTIDOS[par]
        if not os.path.isdir(self.raizes.configfs):
            raise PadUsbSemContratoError("libcomposite", "sem o configfs de usb_gadget")
        g = f"{self.raizes.configfs}/{nome}"
        os.mkdir(g)
        self._povoar(g)
        try:
            _escrever_attr(f"{g}/idVendor", f"0x{vendor:04x}")
            _escrever_attr(f"{g}/idProduct", f"0x{product:04x}")
            _escrever_attr(f"{g}/bcdDevice", "0x0100")
            _escrever_attr(f"{g}/bcdUSB", "0x0200")
            self._grupo(f"{g}/strings/0x409")
            _escrever_attr(f"{g}/strings/0x409/manufacturer", "Sony Interactive Entertainment")
            _escrever_attr(f"{g}/strings/0x409/product", produto_usb)
            _escrever_attr(f"{g}/strings/0x409/serialnumber", serial)
            self._grupo(f"{g}/configs/{PAD_USB_CONFIG}")
            _escrever_attr(f"{g}/configs/{PAD_USB_CONFIG}/MaxPower", "500")
            funcao = f"{g}/functions/{PAD_USB_FUNCAO}"
            try:
                self._grupo(funcao)
            except OSError as exc:
                raise PadUsbSemContratoError("usb_f_hid", str(exc)) from exc
            _escrever_attr(f"{funcao}/protocol", "0")
            _escrever_attr(f"{funcao}/subclass", "0")
            _escrever_attr(f"{funcao}/report_length", "64")
            try:
                _escrever_attr(f"{funcao}/no_out_endpoint", "1")
            except OSError as exc:
                raise PadUsbSemContratoError("usb_f_hid", "sem o no_out_endpoint") from exc
            _escrever_attr(f"{funcao}/report_desc", descritor)
            os.symlink(funcao, f"{g}/configs/{PAD_USB_CONFIG}/{PAD_USB_FUNCAO}")
            _escrever_attr(f"{g}/UDC", udc)
        except BaseException:
            with contextlib.suppress(OSError):
                self.desmontar(nome, None)
            raise

    def _grupo(self, caminho: str) -> None:
        """Um grupo do configfs (o ``mkdir`` que faz o kernel publicar atributos)."""
        os.mkdir(caminho)
        self._povoar(caminho)

    def ligar(self, udc: str, preferida: int | None = None) -> int:
        """Liga o ``udc`` ao ``vhci_hcd`` por um par de sockets; devolve a porta."""
        vudc = f"{self.raizes.plataforma}/{udc}/usbip_sockfd"
        attach = f"{self.raizes.plataforma}/vhci_hcd.0/attach"
        if not os.path.exists(attach):
            raise PadUsbSemContratoError("vhci_hcd", "sem o attach do vhci_hcd.0")
        if not os.path.exists(vudc):
            raise PadUsbSemContratoError("usbip_vudc", f"sem o usbip_sockfd de {udc}")
        porta = self.porta_livre(preferida)
        velocidade = _VELOCIDADES.get(
            _ler_attr(f"{self.raizes.classe_udc}/{udc}/maximum_speed"), _VELOCIDADE_PADRAO
        )
        servidor, cliente = self._par()
        try:
            _escrever_attr(vudc, str(servidor.fileno()))
            _escrever_attr(attach, f"{porta} {cliente.fileno()} 0 {velocidade}")
        finally:
            servidor.close()
            cliente.close()
        return porta

    def ceder_hidg(self, nome: str, uid: int) -> int:
        """O fd ``O_PATH`` do ``/dev/hidgN`` DESTE gadget, já concedido ao ``uid``.

        O nó se casa pelo ``dev`` da função no configfs, conferido no fd
        pinado (``fstat``), nunca pelo nome: o ``hidgN`` de outro gadget não
        passa.
        """
        alvo = _ler_attr(f"{self.raizes.configfs}/{nome}/functions/{PAD_USB_FUNCAO}/dev")
        if ":" not in alvo:
            raise OSError(errno.ENOENT, f"o gadget {nome} não publicou o dev da função")
        maior, menor = (int(x) for x in alvo.split(":", 1))
        try:
            nos = sorted(n for n in os.listdir(self.raizes.dev) if n.startswith("hidg"))
        except OSError:
            nos = []
        for no in nos:
            try:
                fd = self._abrir(f"{self.raizes.dev}/{no}")
            except OSError as exc:
                _log("pad_usb_hidg_ilegivel", no=no, errno=exc.errno)
                continue
            try:
                if self._rdev_de(fd) == os.makedev(maior, menor):
                    self._conceder(fd, uid)
                    return fd
            except OSError:
                os.close(fd)
                raise
            os.close(fd)
        raise OSError(errno.ENOENT, f"nenhum {self.raizes.dev}/hidg* tem o dev {alvo}")

    def desmontar(self, nome: str, porta: int | None) -> None:
        """Desliga do ``vhci``, solta o ``udc`` e desfaz o configfs, nesta ordem."""
        if porta is not None:
            with contextlib.suppress(OSError):
                _escrever_attr(f"{self.raizes.plataforma}/vhci_hcd.0/detach", str(porta))
        g = f"{self.raizes.configfs}/{nome}"
        if not os.path.isdir(g):
            return
        with contextlib.suppress(OSError):
            if _ler_attr(f"{g}/UDC"):
                _escrever_attr(f"{g}/UDC", "\n")
        elo = f"{g}/configs/{PAD_USB_CONFIG}/{PAD_USB_FUNCAO}"
        if os.path.islink(elo):
            os.unlink(elo)
        for grupo in (
            f"{g}/configs/{PAD_USB_CONFIG}/strings/0x409",
            f"{g}/configs/{PAD_USB_CONFIG}",
            f"{g}/functions/{PAD_USB_FUNCAO}",
            f"{g}/strings/0x409",
        ):
            if os.path.isdir(grupo):
                self._remover(grupo)
        self._remover(g)

    def desmontar_todos(self) -> list[str]:
        """O cinto do início e do fim do broker: nenhum pad sobrevive a ele."""
        feitos: list[str] = []
        for nome in self.gadgets_nossos():
            try:
                self.desmontar(nome, None)
            except OSError as exc:
                _log("pad_usb_desmontar_falhou", gadget=nome, errno=exc.errno)
                continue
            feitos.append(nome)
        return feitos


_RESTORE_BACKOFF_S = (0.0, 0.05, 0.2)


@dataclass
class _HiddenNode:
    """Um nó escondido: uid gravado NO HIDE (fail-safe restaura por ele)."""

    uid: int
    refcount: int = 1
    pai: str | None = None


_HEX_PAR_RE = re.compile(r"(?:[0-9a-f]{2})*")


@dataclass
class _ExternoEscondido:
    """O hidraw de um controle de fora escondido: o aparelho e o estado de antes."""

    pai: str
    modo: int
    acl: bytes | None = None

    def como_dado(self) -> dict[str, object]:
        return {"pai": self.pai, "modo": self.modo,
                "acl": None if self.acl is None else self.acl.hex()}

    @classmethod
    def de_dado(cls, dado: object) -> _ExternoEscondido | None:
        if not isinstance(dado, dict):
            return None
        pai, modo, acl = dado.get("pai"), dado.get("modo"), dado.get("acl")
        if not isinstance(pai, str) or not pai or not isinstance(modo, int):
            return None
        if acl is not None and (not isinstance(acl, str) or _HEX_PAR_RE.fullmatch(acl) is None):
            return None
        return cls(pai, modo & 0o7777, None if acl is None else bytes.fromhex(acl))


def ler_os_externos(path: str | None) -> dict[str, _ExternoEscondido]:
    """Os controles de fora que um broker escondeu e ainda não devolveu (``path``)."""
    if path is None:
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            bruto = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(bruto, dict):
        return {}
    lidos: dict[str, _ExternoEscondido] = {}
    for canon, dado in bruto.items():
        entrada = _ExternoEscondido.de_dado(dado)
        if isinstance(canon, str) and entrada is not None:
            lidos[canon] = entrada
    return lidos


def gravar_os_externos(path: str | None, externos: dict[str, _ExternoEscondido]) -> None:
    """Grava (ou apaga, quando vazio) a lista dos controles de fora escondidos."""
    if path is None:
        return
    if not externos:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
        return
    provisorio = f"{path}.novo"
    with open(provisorio, "w", encoding="utf-8") as fh:
        json.dump({c: e.como_dado() for c, e in sorted(externos.items())}, fh)
    os.replace(provisorio, path)


def devolver_os_externos(
    externos: dict[str, _ExternoEscondido],
    *,
    ops: Any,
    dev_root: str | None = None,
    log: Callable[..., None] = _log,
) -> list[str]:
    """Devolve cada controle de fora ao estado de antes; tira da lista o devolvido e o que saiu."""
    dev_root = _raiz(dev_root, "DEV_ROOT")
    devolvidos: list[str] = []
    for canon in sorted(externos):
        entrada = externos[canon]
        base = canonical_hidraw_base(canon, dev_root=dev_root)
        if base is None:
            del externos[canon]
            continue
        try:
            ops.devolver_externo(canon, base, entrada.pai, entrada.modo, entrada.acl)
        except FileNotFoundError:
            log("externo_saiu", node=canon)
            del externos[canon]
            continue
        except OSError as exc:
            log("externo_nao_devolvido", node=canon, err=str(exc))
            continue
        del externos[canon]
        devolvidos.append(canon)
    if devolvidos:
        log("externos_devolvidos", nodes=",".join(devolvidos))
    return devolvidos


@dataclass
class _ExpostoNode:
    """Um nó mantido ABERTO a pedido: a lease INVERTIDA do `cmd expose`."""

    uid: int
    refcount: int = 1
    pai: str | None = None


@dataclass
class _PadNaGraca:
    """O gadget da conexão que caiu, à espera de o serviço voltar e pedir o mesmo serial."""

    gadget: str
    porta: Any
    uid: int | None
    roupa: tuple[Any, ...]
    prazo: float


GRACA_DO_PAD_USB_S = 30.0
GRACA_DA_ENTREGA_S = 30.0
GRACA_DA_ENTREGA_ENV = "HEFESTO_BROKER_GRACA_DA_ENTREGA_S"
PEDIDOS_QUE_RETOMAM = frozenset({"hide", "expose", "pad_usb_montar"})

MARCA_DA_ENTREGA_PATH = "/run/hefesto-hidraw-broker/entregue"


def _loginctl() -> str | None:
    """O ``loginctl`` do sistema (o PATH de um serviço é curto: tenta os fixos)."""
    forcado = os.environ.get(LOGINCTL_ENV)
    if forcado is not None:
        return forcado if os.access(forcado, os.X_OK) else None
    for caminho in ("/usr/bin/loginctl", "/bin/loginctl"):
        if os.access(caminho, os.X_OK):
            return caminho
    return None


def _pergunta_ao_logind(loginctl: str, *args: str) -> str | None:
    import subprocess

    try:
        r = subprocess.run(
            [loginctl, *args],
            capture_output=True,
            text=True,
            timeout=PRAZO_DO_LOGINCTL_S,
            check=False,
            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        _log("loginctl_falhou", erro=type(exc).__name__)
        return None
    if r.returncode != 0:
        _log("loginctl_recusou", rc=r.returncode)
        return None
    return r.stdout.strip()


def uid_da_sessao_ativa(seat: str = SEAT_PADRAO) -> int | None:
    """O uid de quem está na frente do seat, perguntado ao logind (``loginctl``).

    A ``ActiveSession`` do seat e o ``User`` dessa sessão, as duas propriedades que o
    ``org.freedesktop.login1`` publica. ``None`` = ninguém na frente, logind
    ausente ou resposta que não é um uid. Root não é «quem está na frente»: o
    broker nunca atende uid 0 (lição 6 da auditoria).
    """
    loginctl = _loginctl()
    if loginctl is None:
        return None
    sessao = _pergunta_ao_logind(
        loginctl, "show-seat", seat, "--property=ActiveSession", "--value"
    )
    if not sessao or not re.fullmatch(r"[A-Za-z0-9_.-]+", sessao):
        return None
    dono = _pergunta_ao_logind(loginctl, "show-session", sessao, "--property=User", "--value")
    if not dono or not dono.isdigit():
        return None
    uid = int(dono)
    return uid if uid > 0 else None


class _PerguntaAoLogind:
    """Uma pergunta ``quem está na frente`` em andamento, fora do laço do broker."""

    def __init__(self, quem: Callable[[], int | None], log: Callable[..., None]) -> None:
        self.uid: int | None = None
        self._pronta = threading.Event()
        threading.Thread(target=self._rodar, args=(quem, log), daemon=True).start()

    def _rodar(self, quem: Callable[[], int | None], log: Callable[..., None]) -> None:
        try:
            self.uid = quem()
        except Exception as exc:
            log("logind_falhou", erro=type(exc).__name__)
        finally:
            self._pronta.set()

    def espera(self, segundos: float) -> bool:
        """``True`` quando a resposta já está em ``uid``."""
        return self._pronta.wait(segundos)


class BrokerState:
    """Protocolo + contabilidade de lease. Puro (fs injetável) e testável."""

    def __init__(
        self,
        *,
        allowed_uid: int | None = None,
        ops: Any | None = None,
        validator: Callable[[str], str | None] | None = None,
        dev_root: str | None = None,
        sys_class_hidraw: str | None = None,
        sys_class_bluetooth: str | None = None,
        log: Callable[..., None] = _log,
        sleep_fn: Callable[[float], None] = time.sleep,
        no_nasce_fechado: bool = False,
        dev_input_root: str | None = None,
        sys_class_input: str | None = None,
        sys_bus_hid_drivers: str | None = None,
        validator_entrada: Callable[[str], str | None] | None = None,
        validator_acionador: Callable[[str, str], str | None] | None = None,
        reinicio_sem_abrir: Callable[[], bool] = reinicio_sem_abrir_pedido,
        pad_ops: PadUsbOps | None = None,
        marca_da_entrega: str | None = None,
        quem_esta_na_frente: Callable[[], int | None] | None = None,
        relogio: Callable[[], float] = time.monotonic,
        servidos_path: str | None = None,
        binario: str | None = None,
        marca_do_reinicio: str = REINICIO_SEM_ABRIR_PATH,
        validator_externo: Callable[[str], str | None] | None = None,
        externos_path: str | None = None,
        acionadores_path: str | None = None,
    ) -> None:
        dev_root = _raiz(dev_root, "DEV_ROOT")
        sys_class_hidraw = _raiz(sys_class_hidraw, "SYS_CLASS_HIDRAW")
        sys_class_bluetooth = _raiz(sys_class_bluetooth, "SYS_CLASS_BLUETOOTH")
        dev_input_root = _raiz(dev_input_root, "DEV_INPUT_ROOT")
        sys_class_input = _raiz(sys_class_input, "SYS_CLASS_INPUT")
        sys_bus_hid_drivers = _raiz(sys_bus_hid_drivers, "SYS_BUS_HID_DRIVERS")
        self.allowed_uid = allowed_uid
        if allowed_uid is None and quem_esta_na_frente is None:
            raise ValueError("sem uid fixo, o broker precisa de quem diga quem está na frente")
        self._quem_esta_na_frente = quem_esta_na_frente
        self._relogio_da_sessao = relogio
        self._sessao_lida_em: float | None = None
        self._sessao_lida: int | None = None
        self._pergunta: _PerguntaAoLogind | None = None
        self._ultimo_uid: int | None = None
        self._marca_da_entrega = marca_da_entrega
        self.no_nasce_fechado = bool(no_nasce_fechado)
        self._ops = (
            ops
            if ops is not None
            else FsAclOps(
                sys_class_hidraw=sys_class_hidraw,
                dev_input_root=dev_input_root,
                sys_class_input=sys_class_input,
                sys_class_bluetooth=sys_class_bluetooth,
                sys_bus_hid_drivers=sys_bus_hid_drivers,
            )
        )
        self._validator = validator
        self._validator_entrada = validator_entrada
        self._validator_acionador = validator_acionador
        self._acionadores_path = acionadores_path
        self._dev_root = dev_root
        self._dev_input_root = dev_input_root
        self._sys_class_hidraw = sys_class_hidraw
        self._sys_class_input = sys_class_input
        self._sys_class_bluetooth = sys_class_bluetooth
        self._log = log
        self._sleep = sleep_fn
        self._reinicio_sem_abrir = reinicio_sem_abrir
        self.hidden: dict[str, _HiddenNode] = {}
        self.by_conn: dict[int, set[str]] = {}
        self.expostos: dict[str, _ExpostoNode] = {}
        self.expostos_by_conn: dict[int, set[str]] = {}
        self.entradas_by_conn: dict[int, set[str]] = {}
        self.podados_by_conn: dict[int, set[str]] = {}
        self._pad_ops = pad_ops if pad_ops is not None else PadUsbOps()
        self.pads_by_conn: dict[int, dict[str, int]] = {}
        self._serial_do_gadget: dict[str, str] = {}
        self._roupa_do_gadget: dict[str, tuple[Any, ...]] = {}
        self._pads_na_graca: dict[str, _PadNaGraca] = {}
        self.entregue = False
        self.herdados: set[str] = set()
        self._binario = binario
        self._sha_do_binario = self._sha_do_binario_em_disco()
        self._marca_do_reinicio = marca_do_reinicio
        self.trocar = False
        self._servidos_path = servidos_path
        self._pid_da_conn: dict[int, int] = {}
        self._pediram: set[int] = set()
        self._servidos: dict[int, int] = self._ler_os_servidos()
        self._segurados: dict[str, set[tuple[str, int, str]]] = {}
        self._retransmissores: dict[int, RetransmissorDoAcionador] = {}
        self._retransmissores_novos: list[int] = []
        self._proximo_retransmissor = 1
        self._religados_em: dict[str, float] = {}
        self._validator_externo = validator_externo
        self._externos_path = externos_path
        self.externos: dict[str, _ExternoEscondido] = ler_os_externos(externos_path)
        self.externos_by_conn: dict[int, set[str]] = {}


    def uid_autorizado(self, validade: float = VALIDADE_DA_SESSAO_S) -> int | None:
        """Quem o broker atende AGORA: o uid fixo, ou o da sessão ativa do seat.

        ``None`` = ninguém (logind ausente, seat vazio ou só root): o pedido é
        recusado. Root nunca é atendido, nem como uid fixo. ``validade`` é por
        quanto tempo a resposta guardada do logind ainda serve.
        """
        if self._quem_esta_na_frente is None:
            return self.allowed_uid if self.allowed_uid else None
        agora = self._relogio_da_sessao()
        if self._sessao_lida_em is None or agora - self._sessao_lida_em >= validade:
            self._renovar_a_sessao(agora, self._quem_esta_na_frente)
        uid = self._sessao_lida
        if uid:
            self._ultimo_uid = uid
            return uid
        return None

    def _renovar_a_sessao(self, agora: float, quem: Callable[[], int | None]) -> None:
        """Pergunta ao logind SEM prender o laço: o prazo da espera é menor que o do cliente.

        A pergunta corre numa thread. Se a resposta não vem na espera, a anterior segue
        valendo até a nova voltar (a próxima chamada a recolhe); sem resposta nenhuma ainda,
        o pedido é recusado, e o cliente recua em vez de reabrir a conexão.
        """
        if self._pergunta is None:
            self._pergunta = _PerguntaAoLogind(quem, self._log)
        primeira = self._sessao_lida_em is None
        espera = ESPERA_DA_PRIMEIRA_SESSAO_S if primeira else ESPERA_DA_SESSAO_S
        if self._pergunta.espera(espera):
            self._sessao_lida = self._pergunta.uid
            self._sessao_lida_em = agora
            self._pergunta = None

    def reperguntar_antes_de_recusar(self) -> int | None:
        """O uid autorizado, com a resposta que justificaria uma recusa posta à prova.

        A resposta guardada vale `VALIDADE_DA_SESSAO_S`, e uma sessão que assenta
        dentro do prazo fazia o broker recusar quem já estava na frente, até o fim da
        validade. Antes de recusar, a resposta com mais de `VALIDADE_DA_RECUSA_S`
        é perguntada de novo ao logind; a recém-lida (ou a primeira, ainda em
        voo) não é, e uma rajada de recusas não vira rajada de `loginctl`.
        """
        if self._quem_esta_na_frente is None:
            return self.uid_autorizado()
        if self._sessao_lida_em is None:
            return self._sessao_lida or None
        return self.uid_autorizado(VALIDADE_DA_RECUSA_S)

    def esquecer_a_sessao_lida(self) -> None:
        """Descarta a resposta guardada do logind (o próximo pedido pergunta de novo)."""
        self._sessao_lida_em = None

    def uid_para_agir(self) -> int | None:
        """O uid das operações de arquivo: o autorizado, ou o último que houve."""
        uid = self.uid_autorizado()
        return uid if uid is not None else self._ultimo_uid

    def _validate(self, node: str) -> str | None:
        if self._validator is not None:
            return self._validator(node)
        return validate_physical_node(
            node,
            dev_root=self._dev_root,
            sys_class_hidraw=self._sys_class_hidraw,
            sys_class_bluetooth=self._sys_class_bluetooth,
        )

    def _validate_externo(self, node: str) -> str | None:
        if self._validator_externo is not None:
            return self._validator_externo(node)
        return validate_external_node(
            node,
            dev_root=self._dev_root,
            sys_class_hidraw=self._sys_class_hidraw,
            sys_class_bluetooth=self._sys_class_bluetooth,
        )

    def _gravar_os_externos(self) -> None:
        try:
            gravar_os_externos(self._externos_path, self.externos)
        except OSError as erro:
            self._log("externos_nao_gravados", erro=str(erro))

    def _externo_holders(self, canon: str) -> int:
        return sum(1 for held in self.externos_by_conn.values() if canon in held)

    def _cmd_hide_externo(
        self, conn_id: int, node: object
    ) -> dict[str, object] | None:
        """O hide do controle de fora; None = o nó não é um, e o pedido segue o do DualSense."""
        if not isinstance(node, str):
            return None
        if canonical_hidraw_base(node, dev_root=self._dev_root) is None:
            return None
        base = self._validate_externo(node)
        if base is None:
            return None
        canon = f"{self._dev_root}/{base}"
        pai = self._pai_hid(base)
        if not pai:
            return {"ok": False, "cmd": "hide", "node": canon, "error": "hide_node_gone"}
        entrada = self.externos.get(canon)
        if entrada is not None and entrada.pai != pai:
            self._esquecer_o_externo(canon)
            entrada = None
        try:
            modo, acl = self._ops.esconder_externo(canon, base, pai)
        except FileNotFoundError:
            self._log("hide_node_gone", node=canon)
            return {"ok": False, "cmd": "hide", "node": canon, "error": "hide_node_gone"}
        except OSError as exc:
            self._log("hide_failed", node=canon, err=str(exc))
            return {"ok": False, "cmd": "hide", "node": canon, "error": "hide_failed"}
        if entrada is None:
            self.externos[canon] = _ExternoEscondido(pai, modo, acl)
            self._gravar_os_externos()
            self._log("externo_escondido", node=canon, conn=conn_id)
        self.externos_by_conn.setdefault(conn_id, set()).add(canon)
        return {"ok": True, "cmd": "hide", "node": canon, "state": "hidden"}

    def _cmd_restore_externo(self, conn_id: int, node: object) -> dict[str, object] | None:
        """O restore do controle de fora escondido; None = o nó não está entre eles."""
        base = canonical_hidraw_base(node, dev_root=self._dev_root)
        if base is None:
            return None
        canon = f"{self._dev_root}/{base}"
        if canon not in self.externos:
            return None
        if canon in self.hidden and self._pai_hid(base) != self.externos[canon].pai:
            self._esquecer_o_externo(canon)
            self._gravar_os_externos()
            return None
        self.externos_by_conn.get(conn_id, set()).discard(canon)
        if self._externo_holders(canon) > 0:
            return {"ok": True, "cmd": "restore", "node": canon, "state": "hidden"}
        return self._devolver_o_externo(canon)

    def _esquecer_o_externo(self, canon: str) -> None:
        """Tira da lista o controle de fora cujo nome já é de outro aparelho, sem tocar no nó."""
        self.externos.pop(canon, None)
        for held in self.externos_by_conn.values():
            held.discard(canon)

    def _devolver_o_externo(self, canon: str) -> dict[str, object]:
        so_ele = {canon: self.externos[canon]}
        devolvidos = devolver_os_externos(
            so_ele, ops=self._ops, dev_root=self._dev_root, log=self._log
        )
        if canon in so_ele:
            return {"ok": False, "cmd": "restore", "node": canon, "error": "restore_failed"}
        del self.externos[canon]
        self._gravar_os_externos()
        estado = "exposed" if devolvidos else "gone"
        return {"ok": True, "cmd": "restore", "node": canon, "state": estado}

    def _soltar_os_externos_da(self, conn_id: int) -> list[str]:
        """O fim da conexão devolve o controle de fora que só essa conexão escondia."""
        devolvidos: list[str] = []
        for canon in sorted(self.externos_by_conn.pop(conn_id, set())):
            if (
                canon in self.externos
                and self._externo_holders(canon) == 0
                and self._devolver_o_externo(canon).get("ok")
            ):
                devolvidos.append(canon)
        return devolvidos

    def devolver_os_externos_sem_dono(self) -> list[str]:
        """O controle de fora que nenhuma conexão viva segura volta ao estado de antes."""
        sem_dono = {c: e for c, e in self.externos.items() if self._externo_holders(c) == 0}
        if not sem_dono:
            return []
        restantes = dict(sem_dono)
        devolvidos = devolver_os_externos(
            restantes, ops=self._ops, dev_root=self._dev_root, log=self._log
        )
        for canon in sem_dono:
            if canon not in restantes:
                del self.externos[canon]
        self._gravar_os_externos()
        return devolvidos

    def _validate_entrada(self, node: str) -> str | None:
        if self._validator_entrada is not None:
            return self._validator_entrada(node)
        return validate_physical_input_node(
            node,
            dev_input_root=self._dev_input_root,
            sys_class_input=self._sys_class_input,
            sys_class_bluetooth=self._sys_class_bluetooth,
        )


    def _entradas_holders(self, canon: str) -> int:
        """Nº de conexões VIVAS que pediram os nós de ENTRADA de `canon` abertos."""
        return sum(1 for held in self.entradas_by_conn.values() if canon in held)

    def _entradas_devem_abrir(self, canon: str) -> bool:
        """O estado dos nós de entrada, derivado SÓ da contabilidade."""
        if self._entradas_holders(canon) > 0:
            return True
        if self._lease_holders(canon) > 0:
            return False
        return not self.no_nasce_fechado

    def _aplicar_entradas(self, canon: str) -> None:
        """Leva os nós de entrada de `canon` ao estado que a lease manda."""
        base = canonical_hidraw_base(canon, dev_root=self._dev_root)
        if base is None:
            return
        abrir = self._entradas_devem_abrir(canon)
        op = getattr(self._ops, "abrir_entradas" if abrir else "fechar_entradas", None)
        if not callable(op):
            return
        uid = self.uid_para_agir()
        if abrir and uid is None:
            self._log("entradas_sem_dono", node=canon)
            return
        try:
            mudados, falhos = op(base, uid) if abrir else op(base)
        except OSError as exc:
            self._log("entradas_falharam", node=canon, abrir=abrir, err=str(exc))
            return
        if falhos:
            self._log("entradas_parcial", node=canon, abrir=abrir, falhos=",".join(falhos))
        if mudados:
            evento = "entradas_abertas" if abrir else "entradas_fechadas"
            self._log(evento, node=canon, nos=",".join(mudados))
        if not abrir:
            self._revogar_o_que_escapou(canon)

    def ja_pediu(self, conn_id: int) -> bool:
        """A conexão já mandou alguma linha? A que só chegou e calou não é cliente."""
        return conn_id in self._pediram

    def lembrar_o_cliente(self, conn_id: int, pid: int) -> None:
        """O pid da conexão (``SO_PEERCRED``): o cliente vivo segura o físico por direito."""
        self._pid_da_conn[conn_id] = pid

    def _poupado(self, pid: int, inicio: int) -> bool:
        """O processo é do Hefesto: um cliente vivo, ou quem recebeu um nó do broker."""
        return pid in self._pid_da_conn.values() or self._servidos.get(pid) == inicio

    def _ler_os_servidos(self) -> dict[int, int]:
        """Os ``pid início`` que o broker de antes do reinício serviu (``servidos_path``)."""
        if self._servidos_path is None:
            return {}
        try:
            with open(self._servidos_path, encoding="ascii") as fh:
                pares = [linha.split() for linha in fh]
            return {int(p[0]): int(p[1]) for p in pares if len(p) == 2}
        except (OSError, ValueError):
            return {}

    def _anotar_o_servido(self, conn_id: int) -> None:
        """O processo da conexão recebeu um nó: segue poupado depois de um reinício do broker."""
        pid = self._pid_da_conn.get(conn_id)
        inicio_de = getattr(self._ops, "inicio_do_processo", None)
        if pid is None or not callable(inicio_de):
            return
        inicio = inicio_de(pid)
        if inicio is None or self._servidos.get(pid) == inicio:
            return
        vivos = {p: i for p, i in self._servidos.items() if inicio_de(p) == i}
        vivos[pid] = inicio
        self._servidos = vivos
        if self._servidos_path is None:
            return
        provisorio = f"{self._servidos_path}.novo"
        try:
            with open(provisorio, "w", encoding="ascii") as fh:
                fh.writelines(f"{p} {i}\n" for p, i in sorted(vivos.items()))
            os.replace(provisorio, self._servidos_path)
        except OSError as erro:
            self._log("servidos_nao_gravados", erro=str(erro))

    def _revogar_o_que_escapou(
        self, canon: str, *, entrada: str | None = None, religar: bool = False
    ) -> None:
        """Quem segura de fora o físico fechado perde o nó, e o diário diz quem era.

        ``canon`` é o hidraw (com os nós de entrada dele), ou o nó de ENTRADA
        ``entrada``, cujo ``base`` é o ``eventN``. A mesma linha não se repete enquanto
        o mesmo processo segue segurando o mesmo nó.

        Com ``religar`` (só o retomar do esconderijo, sem lease nem cliente no aparelho), o
        descritor revogado que o dono ainda mantém recebe ``ENODEV`` a cada tique até o nó
        sumir de vez; o driver HID desse aparelho, e só dele, se religa para o nó sumir.
        """
        if entrada is not None:
            base = canonical_input_base(entrada, dev_input_root=self._dev_input_root)
            op = getattr(self._ops, "revogar_quem_escapou_da_entrada", None)
            chave = entrada
        else:
            base = canonical_hidraw_base(canon, dev_root=self._dev_root)
            op = getattr(self._ops, "revogar_quem_escapou", None)
            chave = canon
        if base is None or not callable(op):
            return
        try:
            achados = op(chave, base, self._poupado)
        except OSError as exc:
            self._log("revogar_falhou", node=chave, err=str(exc))
            return
        vistos: set[tuple[str, int, str]] = set()
        for node, pid, comm, desfecho in achados:
            vistos.add((node, pid, desfecho))
            if (node, pid, desfecho) in self._segurados.get(chave, set()):
                continue
            if desfecho == "revogado":
                self._log("no_do_fisico_revogado", node=node, pid=pid, comm=comm)
            else:
                self._log("no_do_fisico_segurado", node=node, pid=pid, comm=comm,
                          motivo=desfecho)
        if vistos:
            self._segurados[chave] = vistos
        else:
            self._segurados.pop(chave, None)
        if religar and entrada is None and self._so_revogou(achados):
            self._religar_o_revogado(chave, base)

    @staticmethod
    def _so_revogou(achados: list[tuple[str, int, str, str]]) -> bool:
        """Houve revogação agora, e nada ficou preso (``sem_revoke``, ``sem_kcmp``, falha)?"""
        desfechos = {desfecho for _node, _pid, _comm, desfecho in achados}
        return "revogado" in desfechos and desfechos == {"revogado"}

    def _lease_no_aparelho(self, canon: str) -> bool:
        """Algum cliente tem lease (esconder, expor ou entrada) neste físico?"""
        if canon in self.hidden or canon in self.expostos:
            return True
        return any(
            canon in held
            for mapa in (self.by_conn, self.expostos_by_conn, self.entradas_by_conn)
            for held in mapa.values()
        )

    def _religar_o_revogado(self, canon: str, base: str) -> list[str]:
        """Solta e prende o driver HID do físico cujo nó foi revogado; os outros seguem de pé.

        Só sem lease, sem dono de direito (cliente vivo, servido ou o próprio broker) e sem
        outro segurador que o revoke não alcança (o jogo no ``jsN`` ou no hidraw): o físico
        some e volta por um instante, e quem o usa não pode estar nele. Uma vez por
        :data:`JANELA_DO_RELIGAR_REVOGADO_S` por aparelho. Falha é log.
        """
        soltar = getattr(self._ops, "soltar_driver_hid", None)
        prender = getattr(self._ops, "prender_driver_hid", None)
        achar = getattr(self._ops, "aparelho_e_driver_hid", None)
        de_direito = getattr(self._ops, "ha_dono_de_direito", None)
        if not (callable(soltar) and callable(prender) and callable(achar)):
            return []
        if self._lease_no_aparelho(canon):
            self._log("religar_adiado", node=canon, motivo="lease")
            return []
        if callable(de_direito) and de_direito(canon, base, self._poupado):
            self._log("religar_adiado", node=canon, motivo="cliente")
            return []
        try:
            achado = achar(base)
        except OSError as erro:
            self._log("religar_falhou", node=canon, passo="achar", erro=str(erro))
            return []
        if achado is None:
            return []
        aparelho, driver = achado
        agora = self._relogio_da_sessao()
        ultimo = self._religados_em.get(aparelho)
        if ultimo is not None and agora - ultimo < JANELA_DO_RELIGAR_REVOGADO_S:
            self._log("religar_adiado", node=canon, motivo="janela")
            return []
        if not self._soltar_e_prender(canon, aparelho, driver, soltar, prender):
            return []
        self._religados_em[aparelho] = agora
        self._segurados.pop(canon, None)
        self._log("driver_hid_religado_apos_revogar", nodes=canon)
        return [canon]

    def _soltar_e_prender(
        self,
        node: str,
        aparelho: str,
        driver: str,
        soltar: Callable[[str, str], None],
        prender: Callable[[str, str], None],
    ) -> bool:
        """``unbind`` e, em até duas tentativas, ``bind`` de UM aparelho; a falha vai ao diário."""
        try:
            soltar(aparelho, driver)
        except OSError as erro:
            self._log("religar_falhou", node=node, passo="unbind", erro=str(erro))
            return False
        ultimo: OSError | None = None
        for _tentativa in range(2):
            try:
                prender(aparelho, driver)
            except OSError as erro:
                ultimo = erro
                continue
            return True
        self._log("religar_falhou", node=node, passo="bind", erro=str(ultimo))
        return False

    def _entradas_seguem(self, resposta: dict[str, object]) -> dict[str, object]:
        """Depois de um comando sobre UM nó, os nós de entrada dele seguem."""
        erro = resposta.get("error")
        if isinstance(erro, str) and erro.startswith("reject_"):
            return resposta
        if resposta.get("state") == "gone":
            return resposta
        node = resposta.get("node")
        if isinstance(node, str):
            self._aplicar_entradas(node)
        return resposta


    def _pai_hid(self, base: str) -> str | None:
        """A pergunta do `FsAclOps`; ops sem essa pergunta (dublê antigo) não sabe."""
        pergunta = getattr(self._ops, "pai_hid_do_no", None)
        if not callable(pergunta):
            return None
        try:
            resposta = pergunta(base)
        except OSError:
            return None
        return resposta if isinstance(resposta, str) else None

    @staticmethod
    def _lembrar_o_aparelho(entry: _HiddenNode | _ExpostoNode, pai: str | None) -> None:
        """A lease guarda o aparelho do pedido, quando ainda não sabe qual é."""
        if entry.pai is None and pai:
            entry.pai = pai

    def _nomes_que_o_pedido_solta(
        self, conn_id: int, cmd: object, request: dict[str, Any]
    ) -> frozenset[str]:
        """Os nomes que ESTE pedido solta da lease da própria conexão."""
        if cmd == "restore_all":
            return frozenset(self.by_conn.get(conn_id, set()))
        if cmd not in ("restore", "unexpose"):
            return frozenset()
        base = canonical_hidraw_base(request.get("node"), dev_root=self._dev_root)
        if base is None:
            return frozenset()
        canon = f"{self._dev_root}/{base}"
        mapa_da_vez = self.by_conn if cmd == "restore" else self.expostos_by_conn
        return frozenset({canon}) if canon in mapa_da_vez.get(conn_id, set()) else frozenset()

    def _podar_o_que_saiu(self, *, exceto: frozenset[str] = frozenset()) -> None:
        """Tira da contabilidade a lease cujo aparelho saiu. Não escreve no fs."""
        if not callable(getattr(self._ops, "pai_hid_do_no", None)):
            return
        for canon in sorted((set(self.hidden) | set(self.expostos)) - exceto):
            escondido = self.hidden.get(canon)
            exposto = self.expostos.get(canon)
            guardados = [e.pai for e in (escondido, exposto) if e is not None and e.pai]
            if not guardados:
                continue
            base = canonical_hidraw_base(canon, dev_root=self._dev_root)
            if base is None:
                continue
            agora = self._pai_hid(base)
            if agora is None:
                continue
            de = ""
            if escondido is not None and escondido.pai and escondido.pai != agora:
                de = escondido.pai
                del self.hidden[canon]
                for conn, held in self.by_conn.items():
                    if canon in held:
                        held.discard(canon)
                        self.podados_by_conn.setdefault(conn, set()).add(canon)
            if exposto is not None and exposto.pai and exposto.pai != agora:
                de = de or exposto.pai
                del self.expostos[canon]
                for held in self.expostos_by_conn.values():
                    held.discard(canon)
                for held in self.entradas_by_conn.values():
                    held.discard(canon)
            if de:
                self._log(
                    "lease_do_aparelho_que_saiu",
                    node=canon,
                    de=os.path.basename(de),
                    agora=os.path.basename(agora) or "-",
                )


    def handle_line(
        self, conn_id: int, peer_uid: int, line: bytes
    ) -> tuple[dict[str, object], int | None]:
        """Uma requisição JSON-por-linha → (resposta, fd|None). NUNCA levanta."""
        self._pediram.add(conn_id)
        if len(line) > MAX_LINE_BYTES:
            return ({"ok": False, "error": "reject_oversize"}, None)
        try:
            request = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return ({"ok": False, "error": "reject_malformed"}, None)
        if not isinstance(request, dict):
            return ({"ok": False, "error": "reject_malformed"}, None)
        cmd = request.get("cmd")
        self._podar_o_que_saiu(exceto=self._nomes_que_o_pedido_solta(conn_id, cmd, request))
        if self.entregue and cmd in PEDIDOS_QUE_RETOMAM:
            self.retomar_o_esconderijo()
        if cmd == "ping":
            return ({"ok": True, "cmd": "ping", "peer_uid": peer_uid}, None)
        if cmd == "status":
            return (
                {
                    "ok": True,
                    "cmd": "status",
                    "hidden": sorted(self.hidden),
                    "expostos": sorted(self.expostos),
                    "entradas_expostas": sorted(
                        {no for held in self.entradas_by_conn.values() for no in held}
                    ),
                    "no_nasce_fechado": self.no_nasce_fechado,
                    "entregue": self.entregue,
                    "externos": sorted(self.externos),
                },
                None,
            )
        if cmd == "expose":
            entradas = request.get("entradas") is True
            return (
                self._entradas_seguem(
                    self._cmd_expose(conn_id, peer_uid, request.get("node"), entradas=entradas)
                ),
                None,
            )
        if cmd == "unexpose":
            return (self._entradas_seguem(self._cmd_unexpose(conn_id, request.get("node"))), None)
        if cmd == "hide":
            externo = self._cmd_hide_externo(conn_id, request.get("node"))
            if externo is not None:
                return (externo, None)
            return (
                self._entradas_seguem(self._cmd_hide(conn_id, peer_uid, request.get("node"))),
                None,
            )
        if cmd == "restore":
            externo = self._cmd_restore_externo(conn_id, request.get("node"))
            if externo is not None:
                return (externo, None)
            return (self._entradas_seguem(self._cmd_restore(conn_id, request.get("node"))), None)
        if cmd == "restore_all":
            return (self._cmd_restore_all(conn_id), None)
        if cmd == "open":
            if "acionador" in request:
                return self._cmd_open_acionador(
                    conn_id, request.get("node"), request.get("acionador"),
                    aprender=request.get("aprender") is True, dono=peer_uid)
            return self._cmd_open(conn_id, request.get("node"))
        if cmd == "acionador_retirar":
            chave = request.get("acionador")
            ok = isinstance(chave, str) and retirar_o_acionador_autorizado(
                chave, self._acionadores_path)
            self._log("acionador_retirado" if ok else "acionador_retirar_falhou")
            return ({"ok": ok, "cmd": "acionador_retirar"} if ok else
                    {"ok": False, "cmd": "acionador_retirar", "error": "reject_bad_path"}, None)
        if cmd == "pad_usb_montar":
            return self._cmd_pad_usb_montar(conn_id, request)
        if cmd == "pad_usb_desmontar":
            return (self._cmd_pad_usb_desmontar(conn_id, request.get("gadget")), None)
        if cmd == "trocar_se_mudou":
            return (self._cmd_trocar_se_mudou(), None)
        return (
            {
                "ok": False,
                "cmd": cmd if isinstance(cmd, str) else None,
                "error": "reject_unknown_cmd",
            },
            None,
        )

    def _cmd_expose(
        self, conn_id: int, peer_uid: int, node: object, *, entradas: bool = False
    ) -> dict[str, object]:
        """«Mantenha este nó ABERTO enquanto eu viver» — o abrir sob pedido."""
        raw = node if isinstance(node, str) else None
        if canonical_hidraw_base(raw, dev_root=self._dev_root) is None:
            return {"ok": False, "cmd": "expose", "node": raw, "error": "reject_bad_path"}
        assert raw is not None
        base = self._validate(raw)
        if base is None:
            return {
                "ok": False,
                "cmd": "expose",
                "node": raw,
                "error": "reject_not_physical_dualsense",
            }
        canon = f"{self._dev_root}/{base}"
        self.herdados.discard(canon)
        pai = self._pai_hid(base)
        resposta = self._fs_restore(canon, base, peer_uid)
        resposta["cmd"] = "expose"
        if not resposta.get("ok"):
            return resposta
        if resposta.get("state") == "gone":
            return resposta
        held = self.expostos_by_conn.setdefault(conn_id, set())
        entry = self.expostos.get(canon)
        if entry is None:
            self.expostos[canon] = _ExpostoNode(uid=peer_uid)
            self._log("node_exposto", node=canon, conn=conn_id, uid=peer_uid)
        elif canon not in held:
            if self._exposicao_holders(canon) > 0:
                entry.refcount += 1
            else:
                entry.refcount = 1
                entry.uid = peer_uid
                self._log("exposto_orfao_adotado", node=canon, conn=conn_id, uid=peer_uid)
        self._lembrar_o_aparelho(self.expostos[canon], pai)
        held.add(canon)
        if entradas:
            self.entradas_by_conn.setdefault(conn_id, set()).add(canon)
        return resposta

    def _cmd_unexpose(self, conn_id: int, node: object) -> dict[str, object]:
        """Solta a lease de exposição e devolve o nó ao REPOUSO."""
        raw = node if isinstance(node, str) else None
        base = canonical_hidraw_base(raw, dev_root=self._dev_root)
        if base is None:
            return {"ok": False, "cmd": "unexpose", "node": raw, "error": "reject_bad_path"}
        canon = f"{self._dev_root}/{base}"
        held = self.expostos_by_conn.get(conn_id, set())
        entry = self.expostos.get(canon)
        self.entradas_by_conn.get(conn_id, set()).discard(canon)
        if canon in held:
            held.discard(canon)
            if entry is not None and entry.refcount > 1:
                entry.refcount -= 1
                return {"ok": True, "cmd": "unexpose", "node": canon, "state": "exposed"}
            self.expostos.pop(canon, None)
        elif entry is not None and self._exposicao_holders(canon) > 0:
            return {"ok": True, "cmd": "unexpose", "node": canon, "state": "exposed"}
        else:
            self.expostos.pop(canon, None)
        return self._repouso(canon, base, cmd="unexpose")

    def _exposicao_holders(self, canon: str) -> int:
        """Nº de conexões VIVAS cuja lease de EXPOSIÇÃO segura `canon`."""
        return sum(1 for held in self.expostos_by_conn.values() if canon in held)

    def _repouso(self, canon: str, base: str, *, cmd: str) -> dict[str, object]:
        """Devolve o nó ao estado de REPOUSO e responde o que ficou."""
        if self._exposicao_holders(canon) > 0:
            return {"ok": True, "cmd": cmd, "node": canon, "state": "exposed"}
        if self._lease_holders(canon) > 0:
            return self._fs_fechar(canon, base, cmd=cmd)
        uid = self.uid_para_agir()
        if not self.no_nasce_fechado and uid is not None:
            resposta = self._fs_restore(canon, base, uid)
            resposta["cmd"] = cmd
            return resposta
        return self._fs_fechar(canon, base, cmd=cmd)

    def _fs_fechar(self, canon: str, base: str, *, cmd: str) -> dict[str, object]:
        """`hide` de fs sem mexer em lease: põe o nó de volta em `0600 root`."""
        try:
            self._ops.hide(canon, base)
        except FileNotFoundError:
            self._log("fechar_node_gone", node=canon)
            return {"ok": True, "cmd": cmd, "node": canon, "state": "gone"}
        except OSError as exc:
            self._log("fechar_failed", node=canon, err=str(exc))
            return {"ok": False, "cmd": cmd, "node": canon, "error": "fechar_failed"}
        self._log("node_em_repouso_fechado", node=canon)
        return {"ok": True, "cmd": cmd, "node": canon, "state": "fechado"}

    def _cmd_hide(self, conn_id: int, peer_uid: int, node: object) -> dict[str, object]:
        raw = node if isinstance(node, str) else None
        if canonical_hidraw_base(raw, dev_root=self._dev_root) is None:
            return {"ok": False, "cmd": "hide", "node": raw, "error": "reject_bad_path"}
        assert raw is not None
        base = self._validate(raw)
        if base is None:
            return {
                "ok": False,
                "cmd": "hide",
                "node": raw,
                "error": "reject_not_physical_dualsense",
            }
        canon = f"{self._dev_root}/{base}"
        self.herdados.discard(canon)
        pai = self._pai_hid(base)
        self.podados_by_conn.get(conn_id, set()).discard(canon)
        held = self.by_conn.setdefault(conn_id, set())
        entry = self.hidden.get(canon)
        if self._exposicao_holders(canon) > 0:
            if entry is None:
                self.hidden[canon] = _HiddenNode(uid=peer_uid, refcount=1)
            elif canon not in held and self._lease_holders(canon) > 0:
                entry.refcount += 1
            self._lembrar_o_aparelho(self.hidden[canon], pai)
            held.add(canon)
            self._log("hide_adiado_por_exposicao", node=canon, conn=conn_id)
            return {"ok": True, "cmd": "hide", "node": canon, "state": "exposed"}
        try:
            self._ops.hide(canon, base)
        except FileNotFoundError:
            self._log("hide_node_gone", node=canon)
            return {"ok": False, "cmd": "hide", "node": canon, "error": "hide_node_gone"}
        except OSError as exc:
            self._log("hide_failed", node=canon, err=str(exc))
            return {"ok": False, "cmd": "hide", "node": canon, "error": "hide_failed"}
        if entry is None:
            self.hidden[canon] = _HiddenNode(uid=peer_uid)
            self._log("node_hidden", node=canon, conn=conn_id, uid=peer_uid)
        elif canon not in held:
            if self._lease_holders(canon) > 0:
                entry.refcount += 1
            else:
                entry.refcount = 1
                entry.uid = peer_uid
                self._log("orphan_adopted", node=canon, conn=conn_id, uid=peer_uid)
        self._lembrar_o_aparelho(self.hidden[canon], pai)
        held.add(canon)
        return {"ok": True, "cmd": "hide", "node": canon, "state": "hidden"}

    def _cmd_restore(self, conn_id: int, node: object) -> dict[str, object]:
        raw = node if isinstance(node, str) else None
        base = canonical_hidraw_base(raw, dev_root=self._dev_root)
        if base is None:
            return {"ok": False, "cmd": "restore", "node": raw, "error": "reject_bad_path"}
        canon = f"{self._dev_root}/{base}"
        self.herdados.discard(canon)
        podado = canon in self.podados_by_conn.get(conn_id, set())
        self.podados_by_conn.get(conn_id, set()).discard(canon)
        held = self.by_conn.get(conn_id, set())
        entry = self.hidden.get(canon)
        if canon in held:
            if entry is not None and entry.refcount > 1:
                entry.refcount -= 1
                held.discard(canon)
                return {"ok": True, "cmd": "restore", "node": canon, "state": "hidden"}
            held.discard(canon)
            response = self._repouso(canon, base, cmd="restore")
            if response.get("ok"):
                self.hidden.pop(canon, None)
            else:
                held.add(canon)
            return response
        if entry is not None:
            if self._lease_holders(canon) > 0:
                return {"ok": True, "cmd": "restore", "node": canon, "state": "hidden"}
            response = self._repouso(canon, base, cmd="restore")
            if response.get("ok"):
                self.hidden.pop(canon, None)
                self._log("orphan_restored", node=canon, conn=conn_id)
            return response
        if self._validate(canon) is None:
            if podado:
                self._log("restore_node_gone", node=canon, conn=conn_id)
                return {"ok": True, "cmd": "restore", "node": canon, "state": "gone"}
            return {
                "ok": False,
                "cmd": "restore",
                "node": canon,
                "error": "reject_not_physical_dualsense",
            }
        return self._repouso(canon, base, cmd="restore")

    def _cmd_restore_all(self, conn_id: int) -> dict[str, object]:
        restored: list[str] = []
        failed: list[str] = []
        nomes = self.by_conn.get(conn_id, set()) | self.podados_by_conn.get(conn_id, set())
        for canon in sorted(nomes):
            response = self._entradas_seguem(self._cmd_restore(conn_id, canon))
            if response.get("ok") and response.get("state") in ("exposed", "fechado", "gone"):
                restored.append(canon)
            elif not response.get("ok"):
                failed.append(canon)
        for canon in sorted(self.externos_by_conn.get(conn_id, set())):
            response = self._cmd_restore_externo(conn_id, canon) or {}
            if response.get("ok") and response.get("state") in ("exposed", "gone"):
                restored.append(canon)
            elif not response.get("ok"):
                failed.append(canon)
        if failed:
            self._log("restore_all_parcial", conn=conn_id, failed=",".join(failed))
        return {"ok": True, "cmd": "restore_all", "restored": restored, "failed": failed}

    def _cmd_open(self, conn_id: int, node: object) -> tuple[dict[str, object], int | None]:
        """Valida, abre O_RDWR|O_CLOEXEC|O_NOFOLLOW e devolve (resposta, fd|None)."""
        raw = node if isinstance(node, str) else None
        if canonical_input_base(raw, dev_input_root=self._dev_input_root) is not None:
            assert raw is not None
            return self._cmd_open_entrada(conn_id, raw)
        base_canon = canonical_hidraw_base(raw, dev_root=self._dev_root)
        if base_canon is None:
            return ({"ok": False, "cmd": "open", "node": raw, "error": "reject_bad_path"}, None)
        assert raw is not None
        base = self._validate(raw)
        if base is None:
            return (
                {"ok": False, "cmd": "open", "node": raw, "error": "reject_not_physical_dualsense"},
                None,
            )
        canon = f"{self._dev_root}/{base}"
        try:
            fd = self._ops.open_node(canon, base)
        except StaleNodeError:
            self._log("open_stale_node", node=canon)
            return ({"ok": False, "cmd": "open", "node": canon, "error": "reject_stale_node"}, None)
        except OSError as exc:
            self._log("open_failed", node=canon, errno=exc.errno)
            return (
                {"ok": False, "cmd": "open", "node": canon, "error": "open_failed",
                 "errno": exc.errno},
                None,
            )
        state = self._estado_do_no(canon)
        self._anotar_o_servido(conn_id)
        self._log("node_fd_servido", node=canon, conn=conn_id, state=state)
        return ({"ok": True, "cmd": "open", "node": canon, "state": state}, fd)

    def _sha_do_binario_em_disco(self) -> str | None:
        if self._binario is None:
            return None
        try:
            with open(self._binario, "rb") as arquivo:
                return hashlib.sha256(arquivo.read()).hexdigest()
        except OSError as erro:
            self._log("binario_ilegivel", binario=self._binario, erro=str(erro))
            return None

    def _cmd_trocar_se_mudou(self) -> dict[str, object]:
        """A troca que o install adiou pelo jogo aberto: sai se o binário do disco é outro.

        O broker que sai deixa a marca do reinício sem abrir, e o ``.socket`` sobe o
        binário novo na próxima conexão; o mesmo binário não troca nada.
        """
        resposta: dict[str, object] = {"ok": True, "cmd": "trocar_se_mudou", "troca": False}
        if self._binario is None or self._sha_do_binario is None:
            return resposta
        agora = self._sha_do_binario_em_disco()
        if agora is None or agora == self._sha_do_binario:
            return resposta
        try:
            os.makedirs(os.path.dirname(self._marca_do_reinicio), exist_ok=True)
            with open(self._marca_do_reinicio, "w", encoding="ascii"):
                pass
            os.chmod(self._marca_do_reinicio, 0o644)
        except OSError as erro:
            self._log("troca_sem_marca", erro=str(erro))
            return {"ok": False, "cmd": "trocar_se_mudou", "error": "troca_sem_marca"}
        self.trocar = True
        self._log("troca_no_fim_do_jogo", binario=self._binario)
        return {**resposta, "troca": True}

    def _estado_do_no(self, canon: str) -> str:
        """O que o nó É agora: escondido por lease, aberto, ou fechado no repouso."""
        if canon in self.hidden:
            return "hidden"
        if canon in self.herdados:
            return "fechado"
        if canon in self.expostos or self.entregue or not self.no_nasce_fechado:
            return "exposed"
        return "fechado"

    def _cmd_pad_usb_montar(
        self, conn_id: int, request: dict[str, Any]
    ) -> tuple[dict[str, object], int | None]:
        """Monta o pad em USB, liga ao ``vhci`` e cede o ``/dev/hidgN`` (``O_PATH``).

        A lease é a conexão, como a do ``hide``: o EOF desmonta. No máximo
        :data:`PAD_USB_MAX` pads, um por serial (o MAC da 0x09 tem de ser
        único: o ``hid_playstation`` recusa o repetido com ``-17``).
        """
        cmd = "pad_usb_montar"
        serial = request.get("serial")
        if not isinstance(serial, str) or _SERIAL_DO_PAD_RE.match(serial) is None:
            return ({"ok": False, "cmd": cmd, "error": "reject_bad_serial"}, None)
        hexa = request.get("descritor")
        try:
            descritor = bytes.fromhex(hexa) if isinstance(hexa, str) else b""
        except ValueError:
            descritor = b""
        if hashlib.sha256(descritor).hexdigest() not in PAD_USB_DESCRITORES_SHA256:
            return ({"ok": False, "cmd": cmd, "error": "reject_bad_descriptor"}, None)
        vendor = request.get("vendor")
        product = request.get("product")
        if not isinstance(vendor, int) or isinstance(vendor, bool) \
                or not isinstance(product, int) or isinstance(product, bool) \
                or (vendor, product) not in PAD_USB_VESTIDOS:
            return ({"ok": False, "cmd": cmd, "error": "reject_bad_product"}, None)
        roupa = (vendor, product, hashlib.sha256(descritor).hexdigest())
        herdado = self._herdar_da_graca(conn_id, serial, roupa)
        if herdado is not None:
            return herdado
        if serial in self._serial_do_gadget.values():
            return ({"ok": False, "cmd": cmd, "error": "reject_serial_repetido"}, None)
        existentes = set(self._pad_ops.gadgets_nossos()) | set(self._serial_do_gadget)
        livres = [f"{PAD_USB_NOME}{i}" for i in range(PAD_USB_MAX)]
        livres = [n for n in livres if n not in existentes]
        if not livres:
            return ({"ok": False, "cmd": cmd, "error": "reject_alem_das_portas"}, None)
        nome = livres[0]
        udcs = self._pad_ops.udcs_livres()
        if not udcs:
            if self._pad_ops.vudcs():
                self._log("pad_usb_sem_udc_livre", gadget=nome)
                return ({"ok": False, "cmd": cmd, "error": "pad_usb_sem_udc_livre"}, None)
            return (
                {"ok": False, "cmd": cmd, "error": "pad_usb_sem_contrato",
                 "contrato": "usbip_vudc"},
                None,
            )
        uid_do_pad = self.uid_autorizado()
        if uid_do_pad is None:
            self._log("pad_usb_sem_dono", gadget=nome)
            return ({"ok": False, "cmd": cmd, "error": "sem_sessao_ativa"}, None)
        porta: int | None = None
        try:
            self._pad_ops.montar(nome, serial, descritor, udcs[0], (vendor, product))
            porta = self._pad_ops.ligar(udcs[0], porta_do_serial(serial))
            fd = self._pad_ops.ceder_hidg(nome, uid_do_pad)
        except OSError as exc:
            with contextlib.suppress(OSError):
                self._pad_ops.desmontar(nome, porta)
            contrato = getattr(exc, "contrato", None)
            self._log("pad_usb_montar_falhou", gadget=nome, errno=exc.errno,
                      contrato=contrato or "-")
            if contrato:
                return (
                    {"ok": False, "cmd": cmd, "error": "pad_usb_sem_contrato",
                     "contrato": contrato},
                    None,
                )
            return ({"ok": False, "cmd": cmd, "error": "pad_usb_falhou", "errno": exc.errno},
                    None)
        self.pads_by_conn.setdefault(conn_id, {})[nome] = porta
        self._serial_do_gadget[nome] = serial
        self._roupa_do_gadget[nome] = (*roupa, uid_do_pad)
        self._log("pad_usb_montado", gadget=nome, udc=udcs[0], porta=porta, conn=conn_id)
        return ({"ok": True, "cmd": cmd, "gadget": nome, "porta": porta, "udc": udcs[0]}, fd)

    def _cmd_pad_usb_desmontar(self, conn_id: int, gadget: object) -> dict[str, object]:
        cmd = "pad_usb_desmontar"
        pads = self.pads_by_conn.get(conn_id, {})
        if not isinstance(gadget, str) or gadget not in pads:
            return {"ok": False, "cmd": cmd, "error": "reject_not_held"}
        porta = pads.pop(gadget)
        self._serial_do_gadget.pop(gadget, None)
        self._roupa_do_gadget.pop(gadget, None)
        try:
            self._pad_ops.desmontar(gadget, porta)
        except OSError as exc:
            self._log("pad_usb_desmontar_falhou", gadget=gadget, errno=exc.errno)
            return {"ok": False, "cmd": cmd, "gadget": gadget, "error": "pad_usb_falhou",
                    "errno": exc.errno}
        self._log("pad_usb_desmontado", gadget=gadget, conn=conn_id)
        return {"ok": True, "cmd": cmd, "gadget": gadget}

    def _desmontar_os_pads_da(self, conn_id: int) -> None:
        for gadget, porta in sorted(self.pads_by_conn.pop(conn_id, {}).items()):
            self._desmontar_agora(gadget, porta, conn_id)

    def _desmontar_agora(self, gadget: str, porta: Any, conn_id: int | None) -> None:
        self._serial_do_gadget.pop(gadget, None)
        self._roupa_do_gadget.pop(gadget, None)
        try:
            self._pad_ops.desmontar(gadget, porta)
        except OSError as exc:
            self._log("pad_usb_desmontar_falhou", gadget=gadget, errno=exc.errno)
            return
        self._log("pad_usb_desmontado_no_eof", gadget=gadget, conn=conn_id)

    def _pads_da_conexao_entram_na_graca(self, conn_id: int) -> None:
        """O EOF não desmonta na hora: o gadget espera ``GRACA_DO_PAD_USB_S`` o serviço que
        volta (a queda, o reinício) pedir o mesmo serial com a mesma roupa e o mesmo uid. A
        graça é a da entrega do físico, o dobro do pior reinício medido (15 s).

        O jogo segue com o mesmo aparelho USB. Vencida a graça, desce como antes
        (:meth:`vencer_a_graca_dos_pads`). OS-PADS-VIRTUAIS-SOBREVIVEM-A-QUEDA-DO-SERVICO-01.
        """
        prazo = self._relogio_da_sessao() + GRACA_DO_PAD_USB_S
        for gadget, porta in sorted(self.pads_by_conn.pop(conn_id, {}).items()):
            serial = self._serial_do_gadget.get(gadget)
            roupa = self._roupa_do_gadget.get(gadget)
            if serial is None or roupa is None:
                self._desmontar_agora(gadget, porta, conn_id)
                continue
            self._pads_na_graca[serial] = _PadNaGraca(
                gadget=gadget, porta=porta, uid=roupa[-1], roupa=roupa[:-1], prazo=prazo
            )
            self._log("pad_usb_na_graca", gadget=gadget, conn=conn_id,
                      segundos=GRACA_DO_PAD_USB_S)

    def _herdar_da_graca(
        self, conn_id: int, serial: str, roupa: tuple[Any, ...]
    ) -> tuple[dict[str, object], int | None] | None:
        """O pedido do mesmo serial dentro da graça herda o gadget de pé; outra roupa ou outro
        uid o desce antes de montar de novo. None = montar como sempre."""
        na_graca = self._pads_na_graca.pop(serial, None)
        if na_graca is None:
            return None
        uid = self.uid_autorizado()
        if na_graca.roupa != roupa or uid is None or uid != na_graca.uid:
            self._desmontar_agora(na_graca.gadget, na_graca.porta, None)
            return None
        try:
            fd = self._pad_ops.ceder_hidg(na_graca.gadget, uid)
        except OSError as exc:
            self._log("pad_usb_heranca_falhou", gadget=na_graca.gadget, errno=exc.errno)
            self._desmontar_agora(na_graca.gadget, na_graca.porta, None)
            return None
        self.pads_by_conn.setdefault(conn_id, {})[na_graca.gadget] = na_graca.porta
        self._log("pad_usb_herdado_na_graca", gadget=na_graca.gadget, conn=conn_id)
        return (
            {"ok": True, "cmd": "pad_usb_montar", "gadget": na_graca.gadget,
             "porta": na_graca.porta, "herdado": True},
            fd,
        )

    def vencer_a_graca_dos_pads(self, *, todos: bool = False) -> list[str]:
        """Desce o gadget cuja graça venceu (``todos``: o broker que para desce todos)."""
        agora = self._relogio_da_sessao()
        vencidos = [
            serial for serial, pad in self._pads_na_graca.items()
            if todos or agora >= pad.prazo
        ]
        descidos: list[str] = []
        for serial in vencidos:
            pad = self._pads_na_graca.pop(serial)
            self._desmontar_agora(pad.gadget, pad.porta, None)
            descidos.append(pad.gadget)
        return descidos

    def _cmd_open_acionador(
        self, conn_id: int, node: object, chave: object, *, aprender: bool = False,
        dono: int | None = None,
    ) -> tuple[dict[str, object], int | None]:
        """O `open` do nó de um acionador declarado: o broker lê, e o cliente só recebe as teclas.

        Nenhum fd de evdev sai por ``SCM_RIGHTS``: o fd que viaja é a ponta de um ``socketpair``
        que o :class:`RetransmissorDoAcionador` alimenta só com as teclas da lista do root.
        ``aprender`` pede o bilhete (a próxima tecla, qualquer uma), que só a senha abre."""
        raw = node if isinstance(node, str) else None
        validar = self._validator_acionador or (
            lambda n, c: motivo_de_recusar_o_acionador(
                n, c, dev_input_root=self._dev_input_root,
                sys_class_input=self._sys_class_input))
        motivo = validar(raw, chave) if raw is not None and isinstance(chave, str) else (
            "reject_bad_path")
        auth: AutorizacaoDoAcionador | None = None
        if motivo is None and isinstance(chave, str):
            auth = ler_a_lista_dos_acionadores(self._acionadores_path).get(chave)
            servido = auth is not None and (
                auth.aprende(time.time()) if aprender else bool(auth.teclas))
            if not servido:
                motivo = "reject_nao_autorizado"
        if motivo is None and len(self._retransmissores) >= MAXIMO_DE_RETRANSMISSORES:
            motivo = "reject_demais_acionadores"
        if motivo is not None:
            self._log("acionador_recusado", node=raw, motivo=motivo)
            return ({"ok": False, "cmd": "open", "node": raw, "error": motivo}, None)
        assert raw is not None and isinstance(chave, str) and auth is not None
        base = os.path.basename(raw)
        abrir = getattr(self._ops, "open_acionador", None)
        if not callable(abrir):
            return ({"ok": False, "cmd": "open", "node": raw, "error": "reject_sem_entrada"},
                    None)
        try:
            no_fd = abrir(raw, base, chave)
        except StaleNodeError:
            self._log("open_stale_node", node=raw)
            return ({"ok": False, "cmd": "open", "node": raw, "error": "reject_stale_node"}, None)
        except OSError as exc:
            self._log("open_failed", node=raw, errno=exc.errno)
            return (
                {"ok": False, "cmd": "open", "node": raw, "error": "open_failed",
                 "errno": exc.errno},
                None,
            )
        try:
            nosso, do_cliente = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        except OSError as exc:
            os.close(no_fd)
            self._log("open_failed", node=raw, errno=exc.errno)
            return (
                {"ok": False, "cmd": "open", "node": raw, "error": "open_failed",
                 "errno": exc.errno},
                None,
            )
        rid = self._proximo_retransmissor
        self._proximo_retransmissor += 1
        self._retransmissores[rid] = RetransmissorDoAcionador(
            no_fd=no_fd, sock=nosso, chave=chave, caminho_da_lista=(
                ACIONADORES_PATH if self._acionadores_path is None else self._acionadores_path),
            ops=self._ops, log=self._log, node=raw, pode_aprender=aprender, dono=dono)
        self._retransmissores_novos.append(rid)
        self._log("acionador_fluxo_servido", node=raw, conn=conn_id, aprende=aprender,
                  teclas=len(auth.teclas))
        return (
            {"ok": True, "cmd": "open", "node": raw, "state": "acionador",
             "teclas": sorted(auth.teclas), "aprende": aprender},
            do_cliente.detach(),
        )

    def retransmissores_novos(self) -> list[tuple[int, RetransmissorDoAcionador]]:
        """Os fluxos abertos desde a última pergunta: quem chama os põe no seletor."""
        novos = [(rid, self._retransmissores[rid]) for rid in self._retransmissores_novos
                 if rid in self._retransmissores]
        self._retransmissores_novos = []
        return novos

    def retransmissor(self, rid: int) -> RetransmissorDoAcionador | None:
        return self._retransmissores.get(rid)

    def soltar_retransmissor(self, rid: int) -> None:
        """Fecha o nó e o socket do fluxo ``rid``: o ``EVIOCGRAB`` cai com o fd."""
        relay = self._retransmissores.pop(rid, None)
        if relay is not None:
            relay.fechar()

    def soltar_os_retransmissores(self) -> None:
        for rid in list(self._retransmissores):
            self.soltar_retransmissor(rid)

    def _cmd_open_entrada(
        self, conn_id: int, raw: str
    ) -> tuple[dict[str, object], int | None]:
        """O `open` de um nó de ENTRADA (`/dev/input/eventN`) — HIDE-SO-O-HIDRAW-02."""
        base = self._validate_entrada(raw)
        if base is None:
            return (
                {"ok": False, "cmd": "open", "node": raw, "error": "reject_not_physical_dualsense"},
                None,
            )
        canon = f"{self._dev_input_root}/{base}"
        abrir = getattr(self._ops, "open_entrada", None)
        if not callable(abrir):
            return (
                {"ok": False, "cmd": "open", "node": canon, "error": "reject_sem_entrada"},
                None,
            )
        try:
            fd = abrir(canon, base)
        except StaleNodeError:
            self._log("open_stale_node", node=canon)
            return ({"ok": False, "cmd": "open", "node": canon, "error": "reject_stale_node"}, None)
        except OSError as exc:
            self._log("open_failed", node=canon, errno=exc.errno)
            return (
                {"ok": False, "cmd": "open", "node": canon, "error": "open_failed",
                 "errno": exc.errno},
                None,
            )
        self._anotar_o_servido(conn_id)
        self._log("entrada_fd_servida", node=canon, conn=conn_id)
        self._revogar_o_que_escapou(canon, entrada=canon)
        return ({"ok": True, "cmd": "open", "node": canon, "state": "entrada"}, fd)

    def _lease_holders(self, canon: str) -> int:
        """Nº de conexões VIVAS cuja lease segura `canon`."""
        return sum(1 for held in self.by_conn.values() if canon in held)

    def _fs_restore(self, canon: str, base: str, uid: int) -> dict[str, object]:
        """Restore de fs com retry + verificação (lição 2). NUNCA levanta."""
        for tentativa in (1, 2, 3):
            try:
                self._ops.restore(canon, base, uid)
            except FileNotFoundError:
                self._log("restore_node_gone", node=canon)
                return {"ok": True, "cmd": "restore", "node": canon, "state": "gone"}
            except OSError as exc:
                if tentativa == 3:
                    self._log("restore_failed", node=canon, err=str(exc))
                    return {"ok": False, "cmd": "restore", "node": canon,
                            "error": "restore_failed"}
                self._sleep(_RESTORE_BACKOFF_S[tentativa])
                continue
            if self._ops.is_exposed_to(canon, uid):
                self._log("node_restored", node=canon, uid=uid)
                return {"ok": True, "cmd": "restore", "node": canon, "state": "exposed"}
            self._log("restore_verify_failed", node=canon, uid=uid, tentativa=tentativa)
        return {"ok": False, "cmd": "restore", "node": canon, "error": "restore_verify_failed"}


    def on_conn_closed(self, conn_id: int) -> list[str]:
        """EOF da lease: devolve ao REPOUSO tudo que AQUELA conexão mexeu.

        Lição 3: falha num nó não derruba o loop — o falho fica rastreado em
        `hidden` (sem lease) e os belts cobrem (restore_all do shutdown,
        ExecStopPost, baseline do próximo start).

        O-NO-NASCE-FECHADO-01: são DUAS leases agora, e as duas morrem aqui —
        o que a conexão escondeu e o que o usuário mandou manter ABERTO. O destino
        de cada nó é o `_repouso`, não mais o restore incondicional: no mundo
        em que o nó nasce fechado, abrir tudo no EOF seria entregar o físico à
        Steam exatamente no instante em que o daemon morreu.

        O-BROKER-ESQUECE-O-CONTROLE-QUE-SAIU-01: a poda roda ANTES de tudo.
        Sem a poda, o `_repouso` e o `_aplicar_entradas` pediriam ao fs por um
        nome que já é de outro aparelho: o pad, que o `_pin` recusa, ou um
        físico que ninguém pediu para esconder.
        """
        self._pediram.discard(conn_id)
        self._podar_o_que_saiu()
        self._pads_da_conexao_entram_na_graca(conn_id)
        restored: list[str] = self._soltar_os_externos_da(conn_id)
        failed: list[str] = []
        entradas_da_conn = self.entradas_by_conn.pop(conn_id, set())
        tocados = set(entradas_da_conn) | set(self.by_conn.get(conn_id, set()))
        tocados |= set(self.expostos_by_conn.get(conn_id, set()))
        expostos_da_conn = sorted(self.expostos_by_conn.pop(conn_id, set()))
        for canon in expostos_da_conn:
            entry_exp = self.expostos.get(canon)
            if entry_exp is None:
                continue
            if entry_exp.refcount > 1:
                entry_exp.refcount -= 1
                continue
            del self.expostos[canon]
        ja_no_repouso: set[str] = set()
        for canon in sorted(self.by_conn.get(conn_id, set())):
            entry = self.hidden.get(canon)
            if entry is None:
                continue
            if entry.refcount > 1:
                entry.refcount -= 1
                continue
            base_do_no = canon.rsplit("/", 1)[-1]
            self.by_conn.get(conn_id, set()).discard(canon)
            ja_no_repouso.add(canon)
            response = self._repouso(canon, base_do_no, cmd="restore")
            if response.get("ok"):
                del self.hidden[canon]
                restored.append(canon)
            else:
                failed.append(canon)
        for canon in expostos_da_conn:
            if canon in self.expostos or canon in ja_no_repouso:
                continue
            adiado = canon in self.hidden and self._lease_holders(canon) > 0
            resposta = self._repouso(canon, canon.rsplit("/", 1)[-1], cmd="unexpose")
            if resposta.get("ok"):
                restored.append(canon)
                if adiado and resposta.get("state") == "fechado":
                    self._log("hide_adiado_cumprido", node=canon, conn=conn_id)
            else:
                failed.append(canon)
        self.by_conn.pop(conn_id, None)
        self.podados_by_conn.pop(conn_id, None)
        for canon in sorted(tocados):
            self._aplicar_entradas(canon)
        if restored:
            self._log("lease_closed_restored", conn=conn_id, nodes=",".join(restored))
        if failed:
            self._log("lease_restore_parcial", conn=conn_id, failed=",".join(failed))
        self._pid_da_conn.pop(conn_id, None)
        return restored

    def _alguem_segura_um_no(self) -> bool:
        """Alguma conexão viva tem lease de esconder, de expor ou de entrada?"""
        return any(
            held
            for mapa in (self.by_conn, self.expostos_by_conn, self.entradas_by_conn)
            for held in mapa.values()
        )

    def entregar_ao_linux(self) -> list[str]:
        """Sem Hefesto, o físico volta a ser do sistema: o que a sessão teria sem ele.

        DESLIGAR-O-HEFESTO-DEVOLVE-O-CONTROLE-AO-LINUX-01 (08/10/2026). Com a
        regra 73 o nó nasce ``0600 root`` e o ``_repouso`` o devolve a esse
        estado quando o último cliente sai: o fechado é o repouso de QUEM TEM
        Hefesto de pé. Parar o serviço (a aba Sistema, o tray, o ``systemctl``)
        deixava o controle fechado para todo programa da sessão, o contrário do
        que quem para o Hefesto espera.

        Quem chama é o laço do :class:`Broker`, depois de :data:`GRACA_DA_ENTREGA_S`
        sem NENHUMA conexão. Varre ``/sys/class/hidraw`` e abre (ACL do uid da
        sessão, ``0660``) todo DualSense físico e os nós de entrada dele — não só
        os que alguma lease já tocou, e por isso vale para cabo e rádio, de P1 a
        P4 e o Edge. O que o validador não aceita (o pad do Hefesto, os
        externos) nem é tocado: os externos o Hefesto prende pelo ``EVIOCGRAB``,
        que o kernel solta com o fim do processo. Idempotente: roda de novo a
        cada volta do laço enquanto :attr:`entregue`, e é isso que entrega o
        controle que conecta DEPOIS (o nó nasce fechado, e o próximo passo o abre).

        Sem a cura instalada (``no_nasce_fechado`` falso) o nó já nasce aberto e
        não há o que entregar.
        """
        if not self.no_nasce_fechado:
            return self._devolver_os_herdados()
        if self._alguem_segura_um_no():
            return []
        uid = self.uid_autorizado(
            validade=VALIDADE_NA_VARREDURA_S if self.entregue else VALIDADE_DA_SESSAO_S
        )
        if uid is None:
            return []
        antes = set(self.hidden) | set(self.expostos)
        entregues = restore_all_physical(
            uid=uid,
            ops=self._ops,
            dev_root=self._dev_root,
            sys_class_hidraw=self._sys_class_hidraw,
            sys_class_bluetooth=self._sys_class_bluetooth,
            validator=self._validate,
            log=self._log,
        )
        self.hidden.clear()
        self.expostos.clear()
        if not self.entregue:
            self.entregue = True
            if self._marca_da_entrega is not None:
                try:
                    with open(self._marca_da_entrega, "w", encoding="ascii") as marca:
                        marca.write(f"{time.time():.0f}\n")
                except OSError as erro:
                    self._log("marca_da_entrega_falhou", erro=str(erro))
            self._log(
                "fisico_entregue_ao_sistema",
                nodes=",".join(sorted(set(entregues) | antes)) or "-",
            )
            self._religar_o_driver_dos_fisicos()
        elif entregues:
            self._log("fisico_novo_entregue_ao_sistema", nodes=",".join(entregues))
        return entregues

    def herdar_os_escondidos(self) -> list[str]:
        """Guarda os físicos que o broker anterior deixou fechados no reinício pedido.

        No mundo histórico o nó nasce aberto e o broker que sobe abriria tudo; no
        reinício do install com o Hefesto vivo isso expõe o físico ao jogo até o
        daemon pedir o ``hide`` de novo. O que está fechado fica fechado, e o
        :meth:`_devolver_os_herdados` abre depois da graça, se ninguém o pedir.
        """
        uid = self.uid_para_agir()
        try:
            entries = sorted(os.listdir(self._sys_class_hidraw))
        except OSError:
            return []
        for base in entries:
            canon = f"{self._dev_root}/{base}"
            if self._validate(canon) is None:
                continue
            if uid is None or not self._ops.is_exposed_to(canon, uid):
                self.herdados.add(canon)
        self._log("escondidos_herdados", nodes=",".join(sorted(self.herdados)) or "-")
        return sorted(self.herdados)

    def _devolver_os_herdados(self) -> list[str]:
        """Sem cliente na graça, o herdado volta ao repouso do mundo histórico: aberto."""
        uid = self.uid_para_agir()
        if not self.herdados or uid is None or self._alguem_segura_um_no():
            return []
        abrir = getattr(self._ops, "abrir_entradas", None)
        devolvidos: list[str] = []
        for canon in sorted(self.herdados):
            base = canon.rsplit("/", 1)[-1]
            resposta = self._fs_restore(canon, base, uid)
            if callable(abrir) and resposta.get("state") != "gone":
                with contextlib.suppress(OSError):
                    abrir(base, uid)
            if resposta.get("ok"):
                devolvidos.append(canon)
        self.herdados.clear()
        self._log("escondidos_herdados_devolvidos", nodes=",".join(devolvidos) or "-")
        return devolvidos

    def _religar_o_driver_dos_fisicos(self) -> list[str]:
        """Solta e prende o driver HID de cada DualSense físico, na primeira entrega.

        A Steam aberta enumerou o físico com o nó fechado e não o reabre nem com
        a ACL nova nem com evento do udev; o nó que NASCE de novo volta à lista
        do broker, e quem o recria é o ``unbind``/``bind`` (rodadas A8 a A11 de
        23/10/2026). Só na transição da entrega, nunca na varredura. Falha é
        log, e a entrega segue: o nó com a ACL vale mais que o nó fechado.
        """
        soltar = getattr(self._ops, "soltar_driver_hid", None)
        prender = getattr(self._ops, "prender_driver_hid", None)
        achar = getattr(self._ops, "aparelho_e_driver_hid", None)
        if not (callable(soltar) and callable(prender) and callable(achar)):
            return []
        try:
            nomes = sorted(os.listdir(self._sys_class_hidraw))
        except OSError:
            return []
        religados: list[str] = []
        vistos: set[str] = set()
        for base in nomes:
            node = f"{self._dev_root}/{base}"
            if self._validate(node) is None:
                continue
            try:
                achado = achar(base)
            except OSError as erro:
                self._log("religar_falhou", node=node, passo="achar", erro=str(erro))
                continue
            if achado is None or achado[0] in vistos:
                continue
            aparelho, driver = achado
            vistos.add(aparelho)
            if self._soltar_e_prender(node, aparelho, driver, soltar, prender):
                religados.append(node)
        if religados:
            self._log("driver_hid_religado", nodes=",".join(religados))
        return religados

    def retomar_o_esconderijo(self) -> list[str]:
        """O Hefesto voltou: fecha de novo (``0600 root``) o que a entrega abriu.

        Corre ANTES do pedido que o anunciou (``hide``/``expose``/``pad_usb_montar``),
        que então age sobre um físico já no repouso, como num boot. Tirar a ACL não
        fecha o descritor que alguém abriu enquanto estava entregue: o
        :meth:`_revogar_o_que_escapou` tira o ``eventN`` de quem o segura e diz no
        diário quem segura o ``jsN`` e o hidraw, que não têm revoke.
        """
        fechados = fechar_todo_fisico(
            uid=self.uid_para_agir(),
            ops=self._ops,
            dev_root=self._dev_root,
            sys_class_hidraw=self._sys_class_hidraw,
            sys_class_bluetooth=self._sys_class_bluetooth,
            validator=self._validate,
            log=self._log,
        )
        self.entregue = False
        if self._marca_da_entrega is not None:
            with contextlib.suppress(OSError):
                os.unlink(self._marca_da_entrega)
        self._log("entrega_desfeita", nodes=",".join(fechados) or "-")
        for canon in fechados:
            self._revogar_o_que_escapou(canon, religar=True)
        return fechados

    def restore_everything(self) -> list[str]:
        """Belt do shutdown do broker: restaura TODO nó ainda escondido."""
        restored: list[str] = []
        if self._reinicio_sem_abrir():
            self._log(
                "reinicio_sem_abrir",
                escondidos=",".join(sorted(self.hidden)) or "-",
                expostos=",".join(sorted(self.expostos)) or "-",
            )
        else:
            abrir = getattr(self._ops, "abrir_entradas", None)
            for canon, entry in sorted(self.hidden.items()):
                base = canon.rsplit("/", 1)[-1]
                response = self._fs_restore(canon, base, entry.uid)
                if response.get("ok"):
                    del self.hidden[canon]
                    restored.append(canon)
                if callable(abrir) and response.get("state") != "gone":
                    with contextlib.suppress(OSError):
                        abrir(base, entry.uid)
            if callable(abrir):
                for canon in sorted(self.expostos):
                    uid_agora = self.uid_para_agir()
                    if uid_agora is None:
                        continue
                    with contextlib.suppress(OSError):
                        abrir(canon.rsplit("/", 1)[-1], uid_agora)
            self.externos_by_conn.clear()
            restored.extend(self.devolver_os_externos_sem_dono())
        self.externos_by_conn.clear()
        self.by_conn.clear()
        self.podados_by_conn.clear()
        self.expostos.clear()
        self.expostos_by_conn.clear()
        self.entradas_by_conn.clear()
        for conn_id in sorted(self.pads_by_conn):
            self._desmontar_os_pads_da(conn_id)
        self.vencer_a_graca_dos_pads(todos=True)
        with contextlib.suppress(OSError):
            self._pad_ops.desmontar_todos()
        return restored


def physical_nodes_exposure(
    uid: int,
    *,
    dev_root: str | None = None,
    sys_class_hidraw: str | None = None,
    sys_class_bluetooth: str | None = None,
    ops: Any | None = None,
    validator: Callable[[str], str | None] | None = None,
) -> dict[str, bool]:
    """{nó hidraw do DualSense FÍSICO: está exposto ao `uid`?} — só leitura.

    R-06 item 3 (auditoria 23/07): a exceção de Steam Input por appid tinha
    duas noções sendo confundidas numa só frase — "configurada" (o appid está
    no `steam_input_apps.txt`) e "EFETIVA" (o hidraw do físico é de fato
    legível pelo uid da usuária agora). A allowlist ficou inerte por meses
    justamente porque ninguém media a segunda; um status honesto precisa das  # (noqa-acento)
    duas. Quem consulta é o `doctor.sh`; a interface deixou de consultar em 13/09/2026.

    Espelho read-only de `restore_all_physical` (mesma varredura, mesmo
    validador, mesmo critério de exposição), sem root, sem mutar nada e sem
    falar com o broker — quem chama roda como a usuária, e é a permissão DO USUÁRIO
    que decide. Nunca levanta: sysfs ilegível devolve `{}`.
    """
    dev_root = _raiz(dev_root, "DEV_ROOT")
    sys_class_hidraw = _raiz(sys_class_hidraw, "SYS_CLASS_HIDRAW")
    sys_class_bluetooth = _raiz(sys_class_bluetooth, "SYS_CLASS_BLUETOOTH")
    fs_ops = ops if ops is not None else FsAclOps(sys_class_hidraw=sys_class_hidraw)
    out: dict[str, bool] = {}
    try:
        entries = sorted(os.listdir(sys_class_hidraw))
    except OSError:
        return out
    for base in entries:
        node = f"{dev_root}/{base}"
        valid = (
            validator(node)
            if validator is not None
            else validate_physical_node(
                node,
                dev_root=dev_root,
                sys_class_hidraw=sys_class_hidraw,
                sys_class_bluetooth=sys_class_bluetooth,
            )
        )
        if valid is None:
            continue
        out[node] = bool(fs_ops.is_exposed_to(node, uid))
    return out


def restore_all_physical(
    *,
    uid: int,
    ops: Any | None = None,
    dev_root: str | None = None,
    sys_class_hidraw: str | None = None,
    sys_class_bluetooth: str | None = None,
    validator: Callable[[str], str | None] | None = None,
    log: Callable[..., None] = _log,
) -> list[str]:
    """Varre /sys/class/hidraw e restaura físicos não-expostos (baseline limpo)."""
    dev_root = _raiz(dev_root, "DEV_ROOT")
    sys_class_hidraw = _raiz(sys_class_hidraw, "SYS_CLASS_HIDRAW")
    sys_class_bluetooth = _raiz(sys_class_bluetooth, "SYS_CLASS_BLUETOOTH")
    fs_ops = (
        ops
        if ops is not None
        else FsAclOps(sys_class_hidraw=sys_class_hidraw, sys_class_bluetooth=sys_class_bluetooth)
    )
    restored: list[str] = []
    try:
        entries = sorted(os.listdir(sys_class_hidraw))
    except OSError:
        return restored
    fechadas_fn = getattr(fs_ops, "entradas_fechadas_para", None)
    abrir_fn = getattr(fs_ops, "abrir_entradas", None)
    for base in entries:
        node = f"{dev_root}/{base}"
        valid = (
            validator(node)
            if validator is not None
            else validate_physical_node(
                node,
                dev_root=dev_root,
                sys_class_hidraw=sys_class_hidraw,
                sys_class_bluetooth=sys_class_bluetooth,
            )
        )
        if valid is None:
            continue
        if callable(fechadas_fn) and callable(abrir_fn) and fechadas_fn(base, uid):
            try:
                mudados, falhos = abrir_fn(base, uid)
            except OSError as exc:
                log("baseline_entradas_restore_failed", node=node, err=str(exc))
            else:
                if mudados:
                    log("baseline_entradas_restored", node=node, nos=",".join(mudados))
                if falhos:
                    log("baseline_entradas_restore_failed", node=node, nos=",".join(falhos))
        if fs_ops.is_exposed_to(node, uid):
            continue
        try:
            fs_ops.restore(node, base, uid)
        except OSError as exc:
            log("baseline_restore_failed", node=node, err=str(exc))
            continue
        restored.append(node)
        log("baseline_restored", node=node, uid=uid)
    return restored


def fechar_todo_fisico(
    *,
    uid: int | None,
    ops: Any | None = None,
    dev_root: str | None = None,
    sys_class_hidraw: str | None = None,
    sys_class_bluetooth: str | None = None,
    validator: Callable[[str], str | None] | None = None,
    log: Callable[..., None] = _log,
) -> list[str]:
    """Varre /sys/class/hidraw e FECHA (`0600 root`) todo físico ainda exposto.

    ``uid=None``: sem uid conhecido (o seat sem ninguém), fecha o que estiver
    aberto a QUALQUER usuário.
    """
    dev_root = _raiz(dev_root, "DEV_ROOT")
    sys_class_hidraw = _raiz(sys_class_hidraw, "SYS_CLASS_HIDRAW")
    sys_class_bluetooth = _raiz(sys_class_bluetooth, "SYS_CLASS_BLUETOOTH")
    fs_ops = (
        ops
        if ops is not None
        else FsAclOps(sys_class_hidraw=sys_class_hidraw, sys_class_bluetooth=sys_class_bluetooth)
    )
    fechados: list[str] = []
    try:
        entries = sorted(os.listdir(sys_class_hidraw))
    except OSError:
        return fechados
    abertas_fn = getattr(fs_ops, "entradas_abertas", None)
    fechar_fn = getattr(fs_ops, "fechar_entradas", None)
    for base in entries:
        node = f"{dev_root}/{base}"
        valid = (
            validator(node)
            if validator is not None
            else validate_physical_node(
                node,
                dev_root=dev_root,
                sys_class_hidraw=sys_class_hidraw,
                sys_class_bluetooth=sys_class_bluetooth,
            )
        )
        if valid is None:
            continue
        if callable(abertas_fn) and callable(fechar_fn) and abertas_fn(base):
            try:
                mudados, falhos = fechar_fn(base)
            except OSError as exc:
                log("baseline_entradas_fechar_failed", node=node, err=str(exc))
            else:
                if mudados:
                    log("baseline_entradas_fechadas", node=node, nos=",".join(mudados))
                if falhos:
                    log("baseline_entradas_fechar_failed", node=node, nos=",".join(falhos))
        if not fs_ops.is_exposed_to(node, uid):
            continue
        try:
            fs_ops.hide(node, base)
        except OSError as exc:
            log("baseline_fechar_failed", node=node, err=str(exc))
            continue
        fechados.append(node)
        log("baseline_fechado", node=node)
    return fechados


def peer_credentials(sock: socket.socket) -> tuple[int, int, int]:
    """(pid, uid, gid) do peer via SO_PEERCRED — kernel-autoritativo."""
    data = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    pid, uid, gid = struct.unpack("3i", data)
    return int(pid), int(uid), int(gid)


class Broker:
    """Loop de eventos do broker: accept, autoriza (SO_PEERCRED), serve linhas."""

    def __init__(
        self,
        state: BrokerState,
        listen_sock: socket.socket | None = None,
        *,
        peercred_fn: Callable[[socket.socket], tuple[int, int, int]] = peer_credentials,
        log: Callable[..., None] = _log,
        graca_da_entrega_s: float = GRACA_DA_ENTREGA_S,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._state = state
        self._peercred_fn = peercred_fn
        self._log = log
        self._graca_da_entrega_s = graca_da_entrega_s
        self._relogio = relogio
        self._sem_cliente_desde: float | None = None
        self._ultima_entrega: float = 0.0
        self._sel = selectors.DefaultSelector()
        self._listen = listen_sock
        self._next_conn_id = 1
        self._buffers: dict[int, bytearray] = {}
        self._peer_uids: dict[int, int] = {}
        self._chegada: dict[int, float] = {}
        self._recusas_ditas: dict[tuple[int, str], float] = {}
        self._escuta_pausada_ate: float | None = None
        self.stopping = False
        if listen_sock is not None:
            listen_sock.setblocking(False)
            self._sel.register(listen_sock, selectors.EVENT_READ, ("accept", 0))

    def register_client(self, sock: socket.socket) -> int | None:
        """Autoriza e registra uma conexão; None = recusada (com a resposta dita, e fechada)."""
        try:
            pid, uid, _gid = self._peercred_fn(sock)
        except OSError:
            sock.close()
            return None
        autorizado = self._state.uid_autorizado()
        if autorizado is None or uid != autorizado:
            autorizado = self._state.reperguntar_antes_de_recusar()
        if autorizado is None:
            self._recusar(sock, uid, pid, "sem_sessao_ativa")
            return None
        if uid != autorizado:
            self._recusar(sock, uid, pid, "nao_e_quem_esta_na_frente")
            return None
        if sum(1 for dono in self._peer_uids.values() if dono == uid) >= MAX_CONEXOES_POR_UID:
            self._recusar(sock, uid, pid, "conexoes_demais")
            return None
        self._soltar_quem_ficou_atras(autorizado)
        conn_id = self._next_conn_id
        self._next_conn_id += 1
        sock.setblocking(False)
        self._sel.register(sock, selectors.EVENT_READ, ("conn", conn_id))
        self._buffers[conn_id] = bytearray()
        self._peer_uids[conn_id] = uid
        self._chegada[conn_id] = self._relogio()
        for chave in [c for c in self._recusas_ditas if c[0] == uid]:
            del self._recusas_ditas[chave]
        lembrar = getattr(self._state, "lembrar_o_cliente", None)
        if callable(lembrar):
            lembrar(conn_id, pid)
        self._log("peer_accepted", conn=conn_id, peer_uid=uid, peer_pid=pid)
        return conn_id

    def _recusar(self, sock: socket.socket, uid: int, pid: int, motivo: str) -> None:
        """Diz o motivo a quem bateu, fecha, e conta no diário uma vez por episódio."""
        self._send(sock, {"ok": False, "error": f"reject_{motivo}"})
        sock.close()
        agora = self._relogio()
        dita_em = self._recusas_ditas.get((uid, motivo))
        if dita_em is not None and agora - dita_em < RENOVA_A_LINHA_DA_RECUSA_S:
            return
        if len(self._recusas_ditas) >= 64:
            self._recusas_ditas.clear()
        self._recusas_ditas[(uid, motivo)] = agora
        self._log("peer_rejected", peer_uid=uid, peer_pid=pid, motivo=motivo)

    def step(self, timeout: float | None = None) -> None:
        """Uma iteração do selector (testável sem thread)."""
        self._retomar_a_escuta()
        for key, _events in self._sel.select(timeout):
            kind, conn_id = key.data
            if kind == "relay":
                self._andar_o_retransmissor(conn_id)
                continue
            sock = key.fileobj
            assert isinstance(sock, socket.socket)
            if kind == "accept":
                try:
                    client, _addr = sock.accept()
                except OSError as exc:
                    if exc.errno in SEM_RECURSO_NO_ACCEPT:
                        self._pausar_a_escuta(sock, exc)
                    continue
                self.register_client(client)
            else:
                self._service(sock, conn_id)
        self._state.vencer_a_graca_dos_pads()

    def _registrar_os_retransmissores(self) -> None:
        novos = getattr(self._state, "retransmissores_novos", None)
        if not callable(novos):
            return
        for rid, relay in novos():
            for fd in relay.fds():
                self._sel.register(fd, selectors.EVENT_READ, ("relay", rid))

    def _andar_o_retransmissor(self, rid: int) -> None:
        relay = self._state.retransmissor(rid)
        if relay is None or relay.andar():
            return
        self._fechar_o_fluxo(rid, relay)

    def _fechar_o_fluxo(
        self, rid: int, relay: RetransmissorDoAcionador, motivo: str | None = None
    ) -> None:
        for fd in relay.fds():
            with contextlib.suppress(KeyError, ValueError):
                self._sel.unregister(fd)
        self._state.soltar_retransmissor(rid)
        if motivo is None:
            self._log("acionador_fluxo_fechado", conn=rid)
        else:
            self._log("acionador_fluxo_fechado", conn=rid, motivo=motivo)

    def _soltar_os_fluxos_de_quem_ficou_atras(self, ficou_atras: Callable[[int], bool]) -> None:
        """Os fluxos do acionador da conta que ficou atrás caem (vivem além da conexão curta)."""
        for chave in list(self._sel.get_map().values()):
            tipo, rid = chave.data
            if tipo != "relay":
                continue
            relay = self._state.retransmissor(rid)
            if relay is None or relay.dono is None or not ficou_atras(relay.dono):
                continue
            self._fechar_o_fluxo(rid, relay, motivo="ficou_atras_na_troca_de_usuario")

    def _pausar_a_escuta(self, sock: socket.socket, exc: OSError) -> None:
        """Sem descritor para aceitar, a escuta sai do seletor (legível, faria o laço girar)."""
        with contextlib.suppress(KeyError, ValueError):
            self._sel.unregister(sock)
        self._escuta_pausada_ate = self._relogio() + PAUSA_DO_ACCEPT_S
        self._log("accept_sem_descritor", erro=errno.errorcode.get(exc.errno or 0, exc.errno))

    def _retomar_a_escuta(self) -> None:
        if self._escuta_pausada_ate is None or self._relogio() < self._escuta_pausada_ate:
            return
        self._escuta_pausada_ate = None
        if self._listen is not None:
            self._sel.register(self._listen, selectors.EVENT_READ, ("accept", 0))

    def _pediu(self, conn_id: int) -> bool:
        ja_pediu = getattr(self._state, "ja_pediu", None)
        return bool(ja_pediu(conn_id)) if callable(ja_pediu) else True

    def _ha_cliente(self) -> bool:
        """Alguma conexão já pediu algo? A que só chegou e calou não conta."""
        return any(self._pediu(conn) for conn in self._peer_uids)

    def _fechar_as_mudas(self, agora: float) -> None:
        """A conexão que não pediu nada no prazo cai: sem lease nem pedido, não é cliente."""
        vencidas = [
            conn for conn, chegou in self._chegada.items()
            if agora - chegou >= PRAZO_DA_CONEXAO_MUDA_S and not self._pediu(conn)
        ]
        if not vencidas:
            return
        for chave in list(self._sel.get_map().values()):
            tipo, conn_id = chave.data
            if tipo != "conn" or conn_id not in vencidas:
                continue
            self._log("peer_solto", conn=conn_id, peer_uid=self._peer_uids.get(conn_id),
                      motivo="sem_pedido_no_prazo")
            sock = chave.fileobj
            assert isinstance(sock, socket.socket)
            self._close_conn(sock, conn_id)

    def tique_da_entrega(self) -> None:
        """Entrega o físico ao sistema quando o Hefesto sumiu; vigia o que chega depois.

        Sem nenhuma conexão por :attr:`_graca_da_entrega_s`, o Hefesto está
        parado de verdade (um reinício volta antes disso) e o físico, que a
        regra 73 faz nascer fechado, passa a ser do sistema. Entregue, a
        varredura repete uma vez por segundo, para o controle que conecta
        depois, mas só sem cliente: o Hefesto que voltou e ainda não pediu
        nada não pode ver o controle que liga agora aberto para a Steam.
        """
        state = self._state
        agora = self._relogio()
        self._fechar_as_mudas(agora)
        self._soltar_na_troca()
        if self._graca_da_entrega_s <= 0:
            return
        if self._ha_cliente():
            self._sem_cliente_desde = None
        if state.entregue:
            if not self._ha_cliente() and agora - self._ultima_entrega >= 1.0:
                self._ultima_entrega = agora
                state.devolver_os_externos_sem_dono()
                state.entregar_ao_linux()
            return
        if self._sem_cliente_desde is None:
            return
        if agora - self._sem_cliente_desde >= self._graca_da_entrega_s:
            self._ultima_entrega = agora
            state.devolver_os_externos_sem_dono()
            state.entregar_ao_linux()

    def run(self) -> None:
        try:
            while not (self.stopping or self._state.trocar):
                self.step(timeout=1.0)
                self.tique_da_entrega()
        finally:
            soltar = getattr(self._state, "soltar_os_retransmissores", None)
            if callable(soltar):
                soltar()
            restored = self._state.restore_everything()
            if restored:
                self._log("shutdown_restored", nodes=",".join(restored))
            self._sel.close()


    def _service(self, sock: socket.socket, conn_id: int) -> None:
        try:
            data = sock.recv(4096)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            data = b""
        if not data:
            self._close_conn(sock, conn_id)
            return
        buffer = self._buffers[conn_id]
        buffer.extend(data)
        if len(buffer) > MAX_LINE_BYTES and b"\n" not in buffer:
            self._send(sock, {"ok": False, "error": "reject_oversize"})
            self._close_conn(sock, conn_id)
            return
        while True:
            newline = buffer.find(b"\n")
            if newline < 0:
                return
            line = bytes(buffer[:newline])
            del buffer[: newline + 1]
            if not line.strip():
                continue
            if self._ficou_atras(self._peer_uids[conn_id]):
                self._send(sock, {"ok": False, "error": "reject_nao_e_quem_esta_na_frente"})
                self._soltar(sock, conn_id)
                return
            self._sem_cliente_desde = None
            response, fd = self._state.handle_line(conn_id, self._peer_uids[conn_id], line)
            sent = (
                self._send_with_fd(sock, response, fd)
                if fd is not None
                else self._send(sock, response)
            )
            self._registrar_os_retransmissores()
            if not sent:
                self._close_conn(sock, conn_id)
                return

    def _send(self, sock: socket.socket, payload: dict[str, object]) -> bool:
        try:
            sock.sendall(json.dumps(payload).encode("utf-8") + b"\n")
            return True
        except OSError:
            return False

    def _send_with_fd(self, sock: socket.socket, payload: dict[str, object], fd: int) -> bool:
        """Resposta ok do cmd `open`: o fd viaja NA MESMA mensagem da linha."""
        line = json.dumps(payload).encode("utf-8") + b"\n"
        try:
            sock.sendmsg([line], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", fd))])
            return True
        except OSError:
            return False
        finally:
            os.close(fd)

    def _ficou_atras(self, uid: int, validade: float = VALIDADE_DA_SESSAO_S) -> bool:
        """O logind põe outra conta na frente? Sem resposta (seat vazio, logind mudo), ninguém."""
        if self._state.allowed_uid is not None:
            return False
        autorizado = self._state.uid_autorizado(validade)
        return autorizado is not None and autorizado != uid

    def _soltar(self, sock: socket.socket, conn_id: int) -> None:
        self._log("peer_solto", conn=conn_id, peer_uid=self._peer_uids.get(conn_id),
                  motivo="ficou_atras_na_troca_de_usuario")
        self._close_conn(sock, conn_id)

    def _soltar_na_troca(self) -> None:
        """No tique, a conexão calada da conta que ficou atrás cai: o pedido não a alcançaria."""
        self._soltar_os_fluxos_de_quem_ficou_atras(
            lambda uid: self._ficou_atras(uid, VALIDADE_NO_TIQUE_S))
        if not self._peer_uids:
            return
        for chave in list(self._sel.get_map().values()):
            tipo, conn_id = chave.data
            if tipo != "conn" or not self._ficou_atras(
                    self._peer_uids.get(conn_id, 0), VALIDADE_NO_TIQUE_S):
                continue
            sock = chave.fileobj
            assert isinstance(sock, socket.socket)
            self._soltar(sock, conn_id)

    def _soltar_quem_ficou_atras(self, autorizado: int) -> None:
        """A conta que entrou na frente leva o controle: a conexão da que ficou atrás cai.

        Só vale com a sessão perguntada ao logind; com um uid fixo (o belt, a
        env) só esse uid conecta e não há ninguém atrás.
        """
        if self._state.allowed_uid is not None:
            return
        self._soltar_os_fluxos_de_quem_ficou_atras(lambda uid: uid != autorizado)
        for chave in list(self._sel.get_map().values()):
            tipo, conn_id = chave.data
            if tipo != "conn" or self._peer_uids.get(conn_id, autorizado) == autorizado:
                continue
            sock = chave.fileobj
            assert isinstance(sock, socket.socket)
            self._soltar(sock, conn_id)

    def _close_conn(self, sock: socket.socket, conn_id: int) -> None:
        with contextlib.suppress(KeyError, ValueError):
            self._sel.unregister(sock)
        sock.close()
        pediu = self._pediu(conn_id)
        self._buffers.pop(conn_id, None)
        self._peer_uids.pop(conn_id, None)
        self._chegada.pop(conn_id, None)
        self._state.on_conn_closed(conn_id)
        if not self._ha_cliente() and (pediu or self._sem_cliente_desde is None):
            self._sem_cliente_desde = self._relogio()
        self._log("peer_closed", conn=conn_id)


def _sd_listen_socket() -> socket.socket | None:
    """fd 3 do systemd (LISTEN_FDS), ou None se não somos socket-activated."""
    if os.environ.get("LISTEN_PID") != str(os.getpid()):
        return None
    try:
        nfds = int(os.environ.get("LISTEN_FDS", "0"))
    except ValueError:
        return None
    if nfds < 1:
        return None
    return socket.socket(fileno=3)


def _sd_notify(message: str) -> None:
    """sd_notify mínimo (READY=1) — best-effort, sem libsystemd."""
    target = os.environ.get("NOTIFY_SOCKET")
    if not target:
        return
    if target.startswith("@"):
        target = "\0" + target[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(message.encode("utf-8"), target)
    except OSError:
        pass


def _manual_listen_socket(path: str) -> socket.socket:
    """Bind manual (debug/execução fora do systemd). Modo 0660."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(path)
    os.chmod(path, 0o660)
    sock.listen(8)
    return sock


DEFAULT_UNIT_PATH = "/etc/systemd/system/hefesto-hidraw-broker.service"


def _parse_allowed_uid_from_unit(unit_path: str) -> int | None:
    """Extrai o uid da linha `Environment=HEFESTO_BROKER_ALLOWED_UID=N` da unit."""
    try:
        with open(unit_path, encoding="utf-8", errors="replace") as fh:
            texto = fh.read()
    except OSError:
        return None
    match = re.search(
        rf"^Environment={ALLOWED_UID_ENV}=(\d+)\s*$", texto, flags=re.MULTILINE
    )
    if match is None:
        return None
    return int(match.group(1))


def _graca_da_entrega_do_ambiente() -> float:
    """A graça da entrega: a env, se for um número; senão a medida."""
    bruto = os.environ.get(GRACA_DA_ENTREGA_ENV, "").strip()
    if not bruto:
        return GRACA_DA_ENTREGA_S
    try:
        return float(bruto)
    except ValueError:
        _log("graca_da_entrega_invalida", valor=bruto)
        return GRACA_DA_ENTREGA_S


def entrega_herdada(path: str | None = None) -> bool:
    """A marca da entrega está lá (arquivo de verdade, nunca um link)."""
    try:
        return stat_mod.S_ISREG(os.lstat(path or MARCA_DA_ENTREGA_PATH).st_mode)
    except OSError:
        return False


def o_reinicio_herda(*, no_nasce_fechado: bool) -> bool:
    """O broker que sobe pelo reinício pedido no modo histórico herda os nós fechados."""
    return not no_nasce_fechado and reinicio_sem_abrir_pedido()


def herdar_no_reinicio(state: BrokerState, broker: Broker, *, herdar: bool) -> list[str]:
    """Guarda os herdados e conta a graça da devolução a partir de agora."""
    if not herdar:
        return []
    herdados = state.herdar_os_escondidos()
    if herdados:
        broker._sem_cliente_desde = broker._relogio()
    return herdados


def _o_repouso_do_inicio(
    allowed_uid: int | None, *, no_nasce_fechado: bool, herdar: bool = False
) -> bool:
    """O físico no começo do broker; ``True`` = a entrega foi herdada e ficou.

    Com a cura do nó fechado, o broker fecha tudo ao nascer, salvo quando a
    marca diz que o Hefesto estava parado e o físico entregue
    (O-CONTROLE-VOLTA-AO-LINUX-QUANDO-O-HEFESTO-NAO-SOBE-01): fechar ali
    devolveria o controle a ninguém.
    """
    if not no_nasce_fechado:
        if herdar:
            _log("reinicio_sem_abrir", belt="inicio")
            return False
        uid = allowed_uid if allowed_uid is not None else uid_da_sessao_ativa()
        if uid is None:
            _log("repouso_sem_sessao_ativa")
            return False
        restore_all_physical(uid=uid)
        return False
    if entrega_herdada():
        _log("entrega_herdada", marca=MARCA_DA_ENTREGA_PATH)
        return True
    fechar_todo_fisico(uid=allowed_uid)
    return False


def main(argv: list[str] | None = None) -> int:
    ligar_a_pilha_da_queda_nativa()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--restore-all-and-exit",
        action="store_true",
        help="restaura todo DualSense físico não-exposto e sai (baseline/stop)",
    )
    parser.add_argument(
        "--fechar-tudo-e-sair",
        action="store_true",
        help=(
            "baseline do ExecStartPre com a cura O-NO-NASCE-FECHADO-01: fecha "
            "(0600 root) todo DualSense físico ainda exposto e sai. SEM a cura "
            f"instalada ({NO_NASCE_FECHADO_ENV} != 1) cai no comportamento "
            "histórico de --restore-all-and-exit, para que a MESMA unit sirva "
            "às duas máquinas sem branch no systemd"
        ),
    )
    parser.add_argument(
        "--allowed-uid",
        type=int,
        default=None,
        help=(
            "uid da sessão para os modos --restore-all-and-exit e "
            f"--fechar-tudo-e-sair quando a env {ALLOWED_UID_ENV} não está presente "
            "(belt de uninstall/purge); sem ele, quem está na frente do seat"
        ),
    )
    parser.add_argument(
        "--unit-path",
        default=DEFAULT_UNIT_PATH,
        help="unit instalada de onde parsear um uid gravado no belt (units antigas)",
    )
    parser.add_argument(
        "--socket-path",
        default=DEFAULT_SOCKET_PATH,
        help="socket de escuta quando NÃO socket-activated (debug)",
    )
    args = parser.parse_args(argv)

    uid_raw = os.environ.get(ALLOWED_UID_ENV)
    allowed_uid: int | None = None
    if uid_raw is not None and uid_raw.isdigit():
        allowed_uid = int(uid_raw)
    no_nasce_fechado = os.environ.get(NO_NASCE_FECHADO_ENV, "").strip() == "1"

    if args.restore_all_and_exit or args.fechar_tudo_e_sair:
        if allowed_uid is None:
            allowed_uid = args.allowed_uid
        if allowed_uid is None:
            allowed_uid = _parse_allowed_uid_from_unit(args.unit_path)
            if allowed_uid is not None:
                _log("allowed_uid_from_unit", unit=args.unit_path, uid=allowed_uid)
        if allowed_uid is None:
            allowed_uid = uid_da_sessao_ativa()
            if allowed_uid is not None:
                _log("allowed_uid_da_sessao_ativa", uid=allowed_uid)
        if allowed_uid == 0:
            _log("allowed_uid_root_recusado", env=ALLOWED_UID_ENV)
            return 1
        with contextlib.suppress(OSError):
            desmontados = PadUsbOps().desmontar_todos()
            if desmontados:
                _log("pad_usb_orfaos_desmontados", gadgets=",".join(desmontados))
        if args.fechar_tudo_e_sair and no_nasce_fechado:
            if entrega_herdada():
                _log("entrega_herdada", belt="fechar-tudo-e-sair")
                return 0
            fechados = fechar_todo_fisico(uid=allowed_uid)
            _log("fechar_tudo_done", count=len(fechados))
            return 0
        if args.restore_all_and_exit and reinicio_sem_abrir_pedido():
            _log("reinicio_sem_abrir", belt="restore-all-and-exit")
            return 0
        if args.restore_all_and_exit:
            externos = ler_os_externos(EXTERNOS_PATH)
            devolver_os_externos(externos, ops=FsAclOps())
            with contextlib.suppress(OSError):
                gravar_os_externos(EXTERNOS_PATH, externos)
        if allowed_uid is None:
            _log("restore_sem_sessao_ativa")
            return 0
        restored = restore_all_physical(uid=allowed_uid)
        _log("restore_all_done", count=len(restored))
        return 0

    if allowed_uid == 0:
        _log("allowed_uid_root_recusado", env=ALLOWED_UID_ENV)
        return 1

    herdar = o_reinicio_herda(no_nasce_fechado=no_nasce_fechado)
    herdada = _o_repouso_do_inicio(allowed_uid, no_nasce_fechado=no_nasce_fechado, herdar=herdar)

    listen = _sd_listen_socket()
    if listen is None:
        listen = _manual_listen_socket(args.socket_path)
        _log("listening_manual", path=args.socket_path)

    state = BrokerState(
        allowed_uid=allowed_uid,
        quem_esta_na_frente=uid_da_sessao_ativa if allowed_uid is None else None,
        no_nasce_fechado=no_nasce_fechado,
        marca_da_entrega=MARCA_DA_ENTREGA_PATH,
        servidos_path=SERVIDOS_PATH,
        binario=os.path.abspath(__file__),
        externos_path=EXTERNOS_PATH,
    )
    state.entregue = herdada
    broker = Broker(state, listen, graca_da_entrega_s=_graca_da_entrega_do_ambiente())
    herdar_no_reinicio(state, broker, herdar=herdar)

    def _stop(_signum: int, _frame: object) -> None:
        broker.stopping = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    _sd_notify("READY=1")
    _log(
        "ready",
        allowed_uid=allowed_uid if allowed_uid is not None else "quem-esta-na-frente",
        no_nasce_fechado=no_nasce_fechado,
        graca_da_entrega_s=broker._graca_da_entrega_s,
    )
    broker.run()
    return 0


def ligar_a_pilha_da_queda_nativa() -> None:
    """A queda nativa escreve ``Fatal Python error`` e a pilha no stderr, que vai ao diário."""
    import faulthandler

    if not faulthandler.is_enabled():
        faulthandler.enable(file=2, all_threads=True)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
