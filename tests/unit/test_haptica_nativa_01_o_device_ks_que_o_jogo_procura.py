"""O device de áudio KS do DualSense — HAPTICA-NATIVA-01.

O FICTICIO03 só abre a háptica quando `SetupDiGetClassDevsExW(KSCATEGORY_AUDIO)`
devolve um device com o MESMO `ContainerId` do endpoint de áudio do controle
(medido no trace de 17/09/2026). O GE-Proton exclui o DualSense desse device; o
`audio_ks_dualsense` o grava no `system.reg` a cada lançamento.

Morde em oito alturas:

1. **a conta** — o `ContainerId` do `winepulse`, byte a byte;
2. **o dono manda** — o Data4 que o próprio prefixo já registrou vence o palpite;
3. **o que o `setupapi` exige** — sem `ClassGUID` o device é descartado;
4. **idempotência** — a segunda rodada não escreve, nem depois de o Wine
   reordenar o arquivo; nenhum bloco alheio some;
5. **replug e zero controles** — o device velho sai, não acumula;
6. **N controles** — um device por controle no cabo;
7. **prefixo ocupado** — com o `wineserver` DAQUELE prefixo vivo, não escreve;
8. **D1, as duas opções do Proton** — elas nascem em TODA variante do
   `compose_env`, que é quem o daemon materializa (a seção do fim explica o
   buraco que essa altura fechou, e o que ele deixava passar verde).

Tudo em sysfs e registro sintéticos: a suíte nunca lê o controle dela, e os
seriais das instâncias do winebus estão na faixa sintética `aa:bb:cc`.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
from pathlib import Path

from hefesto_dualsense4unix.integrations import audio_ks_dualsense as ks

_CABECALHO = "WINE REGISTRY Version 2\n;; All keys relative to REGISTRY\\\\Machine\n\n#arch=win64\n"

#: Blocos ALHEIOS que o módulo nunca pode tocar: o wineusb, o winebus (serial
#: sintético) e uma chave qualquer.
_ALHEIOS = [
    "[System\\\\ControlSet001\\\\Enum\\\\USB\\\\VID_054C&PID_0CE6\\\\512&256&3&3] 1789693594\n"
    '"ClassGUID"="{36FC9E60-C465-11CF-8056-444553540000}"\n',
    "[System\\\\ControlSet001\\\\Enum\\\\USB\\\\VID_054C&PID_0CE6&MI_03"
    "\\\\256&AA:BB:CC:00:00:01&0&0&0] 1789694981\n"
    '"ContainerId"="{0ce6054c-0003-0019-0000-000000000000}"\n',
    "[Software\\\\Wine\\\\Qualquer] 1789600000\n" '"Valor"="1"\n',
]


def _registro(*extra: str) -> str:
    return _CABECALHO + "\n" + "\n".join(_ALHEIOS + list(extra))


def _prefixo(tmp_path: Path, texto: str) -> Path:
    compat = tmp_path / "compatdata" / "3357650"
    (compat / "pfx").mkdir(parents=True)
    (compat / "pfx" / "system.reg").write_text(texto, encoding="utf-8")
    return compat


def _blob_do_endpoint(guid_bytes: bytes) -> str:
    """O `ContainerId` como o mmdevapi guarda: VT_CLSID, dword, 16 bytes."""
    corpo = bytes.fromhex("4800efbe01000000") + guid_bytes
    return ",".join(f"{b:02x}" for b in corpo)


def _guid_bytes(d1: int, d2: int, d3: int, d4: bytes) -> bytes:
    return d1.to_bytes(4, "little") + d2.to_bytes(2, "little") + d3.to_bytes(2, "little") + d4


def _endpoint(d4: bytes, *, bus: int = 3, dev: int = 28) -> str:
    return (
        "[Software\\\\Microsoft\\\\Windows\\\\CurrentVersion\\\\MMDevices\\\\Audio\\\\Render"
        "\\\\{89E4A2D5-34D3-4897-B29D-AABBCC000001}\\\\Properties] 1789695489\n"
        '"{8c7ed206-3f8a-4827-b3ab-ae9e1faefc6c},2"=hex:'
        + _blob_do_endpoint(_guid_bytes(0x0CE6054C, bus, dev, d4))
        + "\n"
    )


def _nossos(texto: str) -> list[str]:
    return [ks._cabecalho(b) for b in ks._blocos(texto) if ks.e_bloco_nosso(b)]


def _ler(compat: Path) -> str:
    return (compat / "pfx" / "system.reg").read_text(encoding="utf-8")


PADRAO = ks.Controle(pid=0x0CE6, bus=3, dev=28, usec=None)


# ---------------------------------------------------------------- 1. a conta


def test_a_conta_do_winepulse_da_o_valor_que_vibrou() -> None:
    """17/09, 23:05: bus 3, dev 28, Data4 zero — o `ContainerId` que casou."""
    assert ks.container_id(PADRAO, bytes(8)) == "{0ce6054c-0003-001c-0000-000000000000}"


def test_o_data4_e_o_usec_em_little_endian() -> None:
    # O byte menos significativo sai primeiro. Os seis finais caem na faixa
    # sintética `aabbcc` de propósito: o fim do GUID tem forma de MAC.
    d4 = (0x030000CCBBAA0201).to_bytes(8, "little")
    assert ks.container_id(PADRAO, d4) == "{0ce6054c-0003-001c-0102-aabbcc000003}"


def test_o_edge_tem_o_pid_dele() -> None:
    edge = ks.Controle(pid=0x0DF2, bus=1, dev=2, usec=None)
    assert ks.container_id(edge, bytes(8)).startswith("{0df2054c-0001-0002-")


def test_o_sysfs_sintetico_da_os_controles_com_placa_de_som(tmp_path: Path) -> None:
    sysfs = tmp_path / "sys"
    udev = tmp_path / "udev"
    udev.mkdir()

    def usb(nome: str, vid: str, pid: str, bus: int, dev: int, *, som: bool, majmin: str) -> None:
        d = sysfs / "bus" / "usb" / "devices" / nome
        d.mkdir(parents=True)
        (d / "idVendor").write_text(vid + "\n")
        (d / "idProduct").write_text(pid + "\n")
        (d / "busnum").write_text(f"{bus}\n")
        (d / "devnum").write_text(f"{dev}\n")
        (d / "dev").write_text(majmin + "\n")
        if som:
            (d / f"{nome}:1.0" / "sound" / "card2").mkdir(parents=True)

    usb("3-2", "054c", "0ce6", 3, 28, som=True, majmin="189:283")
    usb("1-4", "054c", "0df2", 1, 7, som=True, majmin="189:6")
    usb("1-5", "054c", "0ce6", 1, 9, som=False, majmin="189:8")  # sem placa de som
    usb("1-6", "046d", "c52b", 1, 3, som=True, majmin="189:2")  # não é Sony
    (udev / "c189:283").write_text("I:1234567\nE:ID_VENDOR=Sony\n")

    achados = ks.controles_no_cabo(sysfs, udev)
    assert [(c.pid, c.bus, c.dev, c.usec) for c in achados] == [
        (0x0DF2, 1, 7, None),
        (0x0CE6, 3, 28, 1234567),
    ]


# --------------------------------------------------------- 2. o dono manda


def test_o_dono_manda_o_endpoint_diz_zero_e_so_zero_entra(tmp_path: Path) -> None:
    """Mesmo com o USEC do host à mão, o prefixo registrou zero: vale o zero."""
    compat = _prefixo(tmp_path, _registro(_endpoint(bytes(8))))
    com_usec = ks.Controle(pid=0x0CE6, bus=3, dev=28, usec=999)
    ks.aplicar(compat, controles=[com_usec], proc=tmp_path / "proc", carimbo=1)
    texto = _ler(compat)
    assert texto.count("HEFESTOKS&003&028&") and "HEFESTOKS&003&028&1" not in texto
    assert '"ContainerId"="{0ce6054c-0003-001c-0000-000000000000}"' in texto


def test_o_dono_pelo_hid_do_winebus_tambem_vale(tmp_path: Path) -> None:
    d4 = (777).to_bytes(8, "little")
    hid = (
        "[System\\\\ControlSet001\\\\Enum\\\\HID\\\\VID_054C&PID_0CE6&MI_03"
        "\\\\256&AA:BB:CC:00:00:02&0&0&0] 1\n"
        f'"ContainerId"="{ks.container_id(PADRAO, d4)}"\n'
    )
    compat = _prefixo(tmp_path, _registro(hid))
    ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc", carimbo=1)
    assert f'"ContainerId"="{ks.container_id(PADRAO, d4)}"' in "\n".join(
        b for b in ks._blocos(_ler(compat)) if ks.e_bloco_nosso(b)
    )


def test_sem_dono_entram_as_duas_variantes(tmp_path: Path) -> None:
    compat = _prefixo(tmp_path, _registro())
    com_usec = ks.Controle(pid=0x0CE6, bus=3, dev=28, usec=5)
    r = ks.aplicar(compat, controles=[com_usec], proc=tmp_path / "proc", carimbo=1)
    assert r.variantes == 2
    texto = _ler(compat)
    assert "{0ce6054c-0003-001c-0000-000000000000}" in texto
    assert ks.container_id(com_usec, (5).to_bytes(8, "little")) in texto


def test_o_dono_nao_e_a_propria_resposta(tmp_path: Path) -> None:
    """Os nossos blocos saem ANTES da pergunta — senão ela responde a si mesma."""
    compat = _prefixo(tmp_path, _registro())
    com_usec = ks.Controle(pid=0x0CE6, bus=3, dev=28, usec=5)
    ks.aplicar(compat, controles=[com_usec], proc=tmp_path / "proc", carimbo=1)
    r = ks.aplicar(compat, controles=[com_usec], proc=tmp_path / "proc", carimbo=2)
    assert r.variantes == 2


# ------------------------------------------- 3. o que o setupapi exige


def test_o_device_leva_classguid_e_a_interface_ligada(tmp_path: Path) -> None:
    """Sem `ClassGUID` o `setupapi` do Wine descarta o device (medido no trace)."""
    compat = _prefixo(tmp_path, _registro(_endpoint(bytes(8))))
    ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc", carimbo=1)
    blocos = [b for b in ks._blocos(_ler(compat)) if ks.e_bloco_nosso(b)]
    enum = next(b for b in blocos if "\\\\Enum\\\\USB\\\\" in b)
    assert '"ClassGUID"="{36FC9E60-C465-11CF-8056-444553540000}"' in enum
    assert "{4d36e96c" not in enum.lower()  # MEDIA: o GE apagaria
    assert '"HardwareID"=str(7):"USB\\\\VID_054C&PID_0CE6\\0"' in enum
    assert any(b.rstrip().endswith('"Linked"=dword:00000001') for b in blocos)
    assert any(ks.KS in b and '"DeviceInstance"=' in b for b in blocos)


# ------------------------------------------------------ 4. idempotência


def test_a_segunda_rodada_nao_escreve_e_nada_alheio_some(tmp_path: Path) -> None:
    compat = _prefixo(tmp_path, _registro(_endpoint(bytes(8))))
    antes = {ks._cabecalho(b) for b in ks._blocos(_ler(compat))}
    r1 = ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc", carimbo=1)
    r2 = ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc", carimbo=2)
    assert r1.escreveu and not r2.escreveu
    depois = {ks._cabecalho(b) for b in ks._blocos(_ler(compat))}
    assert antes <= depois


def test_o_wine_reordenar_o_arquivo_nao_forca_reescrita(tmp_path: Path) -> None:
    """O `wineserver` regrava em ordem alfabética e põe `#time=` em cada chave."""
    compat = _prefixo(tmp_path, _registro(_endpoint(bytes(8))))
    ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc", carimbo=1)
    blocos = ks._blocos(_ler(compat))
    cabeca, resto = blocos[0], blocos[1:]
    reordenado = [b.replace("\n", "\n#time=1dd46ed50b330b8\n", 1) for b in sorted(resto)]
    (compat / "pfx" / "system.reg").write_text(
        "\n".join([cabeca, *reordenado]), encoding="utf-8"
    )
    assert not ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc", carimbo=9).escreveu


def test_o_legado_da_prova_a_mao_sai(tmp_path: Path) -> None:
    legado = (
        "[System\\\\ControlSet001\\\\Enum\\\\USB\\\\VID_054C&PID_0CE6\\\\4298&85989E60] 1\n"
        '"Class"="USB"\n'
    )
    compat = _prefixo(tmp_path, _registro(legado))
    ks.aplicar(compat, controles=[], proc=tmp_path / "proc", carimbo=1)
    assert "4298&85989E60" not in _ler(compat)
    assert "512&256&3&3" in _ler(compat)  # o do wineusb fica


# -------------------------------------------- 5. replug e zero controles


def test_o_replug_substitui_e_nao_acumula(tmp_path: Path) -> None:
    compat = _prefixo(tmp_path, _registro())
    ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc", carimbo=1)
    replugado = ks.Controle(pid=0x0CE6, bus=3, dev=29, usec=None)
    ks.aplicar(compat, controles=[replugado], proc=tmp_path / "proc", carimbo=2)
    texto = _ler(compat)
    assert "&003&029&" in texto and "&003&028&" not in texto


def test_sem_controle_no_cabo_os_nossos_saem_e_os_alheios_ficam(tmp_path: Path) -> None:
    compat = _prefixo(tmp_path, _registro())
    ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc", carimbo=1)
    ks.aplicar(compat, controles=[], proc=tmp_path / "proc", carimbo=2)
    texto = _ler(compat)
    assert not _nossos(texto)
    for alheio in _ALHEIOS:
        assert alheio.split("\n", 1)[0].split("] ")[0] in texto


# ---------------------------------------------------------- 6. N controles


def test_um_device_por_controle(tmp_path: Path) -> None:
    compat = _prefixo(tmp_path, _registro(_endpoint(bytes(8)), _endpoint(bytes(8), bus=1, dev=7)))
    dois = [PADRAO, ks.Controle(pid=0x0CE6, bus=1, dev=7, usec=None)]
    r = ks.aplicar(compat, controles=dois, proc=tmp_path / "proc", carimbo=1)
    assert r.variantes == 2
    texto = _ler(compat)
    assert "HEFESTOKS&003&028&0" in texto and "HEFESTOKS&001&007&0" in texto


# ------------------------------------------------------ 7. prefixo ocupado


def _wineserver_de_mentira(proc: Path, pid: str, prefixo: str) -> None:
    d = proc / pid
    d.mkdir(parents=True)
    (d / "comm").write_text("wineserver\n")
    (d / "environ").write_bytes(b"HOME=/x\0WINEPREFIX=" + prefixo.encode() + b"\0")


def test_com_o_wineserver_daquele_prefixo_vivo_nao_escreve(tmp_path: Path) -> None:
    compat = _prefixo(tmp_path, _registro())
    antes = _ler(compat)
    _wineserver_de_mentira(tmp_path / "proc", "4242", str(compat / "pfx") + "/")
    r = ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc", carimbo=1)
    assert r.motivo == "ocupado" and not r.escreveu
    assert _ler(compat) == antes


def test_o_wineserver_de_outro_prefixo_nao_segura(tmp_path: Path) -> None:
    compat = _prefixo(tmp_path, _registro())
    _wineserver_de_mentira(tmp_path / "proc", "4243", "/outro/compatdata/1/pfx/")
    assert ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc", carimbo=1).escreveu


def test_sem_system_reg_nao_faz_nada(tmp_path: Path) -> None:
    compat = tmp_path / "compatdata" / "1"
    compat.mkdir(parents=True)
    assert ks.aplicar(compat, controles=[PADRAO], proc=tmp_path / "proc").motivo == "sem-registro"


# ------------------------------------------------------------------ a CLI


def test_a_cli_grava_e_o_remover_tira(tmp_path: Path) -> None:
    compat = _prefixo(tmp_path, _registro(_endpoint(bytes(8))))
    sysfs = tmp_path / "sys"
    d = sysfs / "bus" / "usb" / "devices" / "3-2"
    (d / "3-2:1.0" / "sound" / "card2").mkdir(parents=True)
    campos = {"idVendor": "054c", "idProduct": "0ce6", "busnum": "3", "devnum": "28"}
    for nome, valor in campos.items():
        (d / nome).write_text(valor + "\n")
    base = ["--prefixo", str(compat), "--sysfs", str(sysfs), "--udev-data", str(tmp_path / "udev")]
    assert ks.main(base) == 0
    assert _nossos(_ler(compat))
    assert ks.main([*base, "--remover"]) == 0
    assert not _nossos(_ler(compat))


# ------------------------------------------------ 8. a fiação no lançamento
#
# A cura escrita e nunca ligada é o defeito mais caro desta casa: o wrapper DE
# VERDADE, em `sh`, com um daemon de mentira que responde ao ping, um sysfs e um
# prefixo sintéticos.

RAIZ = Path(__file__).resolve().parents[2]
_WRAPPER = RAIZ / "assets" / "hefesto-launch.sh"
_MODULO = RAIZ / "src" / "hefesto_dualsense4unix" / "integrations" / "audio_ks_dualsense.py"


class _DaemonQueResponde:
    """Um socket que responde `result` ao `daemon.status` — o gate de vida."""

    def __init__(self, caminho: Path) -> None:
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(caminho))
        self._sock.listen(2)
        self._parar = threading.Event()
        self._fio = threading.Thread(target=self._servir, daemon=True)
        self._fio.start()

    def _servir(self) -> None:
        while not self._parar.is_set():
            try:
                self._sock.settimeout(0.2)
                conexao, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with conexao:
                try:
                    conexao.settimeout(1.0)
                    pedido = json.loads(conexao.recv(4096).decode("utf-8"))
                    resposta = {"jsonrpc": "2.0", "id": pedido.get("id"), "result": {}}
                    conexao.sendall(json.dumps(resposta).encode("utf-8") + b"\n")
                except (OSError, ValueError):
                    pass

    def parar(self) -> None:
        self._parar.set()
        self._sock.close()
        self._fio.join(timeout=2)


def _path_minimo(pasta: Path) -> str:
    pasta.mkdir()
    # O PATH mínimo do teste do acelerômetro, mais o `grep` da limpeza: o
    # passo novo não pode depender de `cat` nem de `sed` (medido: sem `sed` o
    # jogo perdia TODAS as variáveis). E o `timeout` do coreutils, que está em
    # toda máquina: sem ele o wrapper cai no ramo sem teto, e a régua do
    # `pactl` travado mediria o ramo errado.
    for ferramenta in ("sh", "python3", "env", "date", "mkdir", "mv", "grep", "timeout"):
        real = shutil.which(ferramenta)
        assert real is not None, f"ferramenta de teste ausente: {ferramenta}"
        (pasta / ferramenta).symlink_to(real)
    return str(pasta)


def _sysfs_com_dualsense(raiz: Path) -> Path:
    d = raiz / "bus" / "usb" / "devices" / "3-2"
    (d / "3-2:1.0" / "sound" / "card2").mkdir(parents=True)
    campos = {"idVendor": "054c", "idProduct": "0ce6", "busnum": "3", "devnum": "28"}
    for nome, valor in campos.items():
        (d / nome).write_text(valor + "\n")
    return raiz


def _pactl_de_mentira(caminho: Path, sinks: str) -> None:
    """Um `pactl` que responde às DUAS perguntas que o produto faz.

    O gancho pergunta `list short sinks` (uma linha por nó) e o curador
    pergunta `list sinks` (o bloco com o proplist). Um dublê que só responde a
    uma delas daria verde sobre metade do caminho.

    **Só `printf`, que é builtin**: o PATH deste teste é o mínimo do produto, e
    nele não há `cat` — um dublê que precisasse dele sairia com rc=1 e a régua
    leria "não há endpoint" onde havia.
    """
    nomes = [ln.split("Name: ")[1] for ln in sinks.splitlines() if "Name: " in ln]
    curto = [f"{i}\t{nome}\tPipeWire\tfloat32le 4ch 48000Hz\tIDLE" for i, nome in enumerate(nomes)]

    def imprime(linhas: list[str]) -> str:
        return "printf '%s\\n' " + " ".join(f"'{ln}'" for ln in linhas)

    caminho.write_text(
        "#!/bin/sh\n"
        'case "$*" in\n'
        f"    'list short sinks') {imprime(curto)} ;;\n"
        f"    'list sinks') {imprime(sinks.splitlines())} ;;\n"
        "    *) exit 1 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    caminho.chmod(0o755)


def _sysfs_com_ancora(raiz: Path) -> Path:
    """Um hub USB com a interface dele: a âncora de onde o ContainerId sai.

    O nó declara a INTERFACE (`3-4:1.0`) e o GUID sai do PAI dela — o udev
    devolve um ancestral, nunca o próprio device.
    """
    d = raiz / "devices" / "pci0000:00" / "usb3" / "3-4"
    (d / "3-4:1.0").mkdir(parents=True)
    (raiz / "bus" / "usb" / "devices").mkdir(parents=True)
    for nome, valor in {
        "idVendor": "2357", "idProduct": "0604", "busnum": "3", "devnum": "29",
    }.items():
        (d / nome).write_text(valor + "\n")
    return raiz


def _com_dualsense_no_radio(raiz: Path) -> Path:
    """Um HID Sony no barramento do Bluetooth (0x0005): o DualSense no rádio.

    É o que a guarda do lançamento pergunta desde 28/09/2026
    (`dualsense_no_radio`), no lugar do `pactl`: o nome do diretório que o
    kernel escreve em `bus/hid/devices`, `BBBB:VVVV:PPPP.NNNN`.
    """
    (raiz / "bus" / "hid" / "devices" / "0005:054C:0CE6.0007").mkdir(parents=True)
    return raiz


#: O nome tem de carregar as três agulhas dos patches do GE, e ele é longo
#: por isso: `Sony_Interactive_Entertainment`, `Wireless_Controller`,
#: `Speaker__sink` — mais o marcador da casa e o LUGAR (desde 28/09/2026 o nó é
#: um por lugar, A-HAPTICA-CHEGA-A-QUEM-ENTRA-DEPOIS-01; antes levava o rabo
#: do `uniq`).
_NOME_DO_NO_DO_RADIO = (
    "alsa_output.usb-Sony_Interactive_Entertainment_"
    "DualSense_Wireless_Controller_HEFESTOLUGAR1-00.HiFi__Speaker__sink"
)

_SINK_DO_RADIO = f"""Sink #7
\tState: IDLE
\tName: {_NOME_DO_NO_DO_RADIO}
\tProperties:
\t\tdevice.bus = "usb"
\t\tdevice.vendor.id = "054c"
\t\tdevice.product.id = "0ce6"
\t\tsysfs.path = "/devices/pci0000:00/usb3/3-4/3-4:1.0"
"""


def _lancar(
    tmp_path: Path,
    *,
    sysfs: Path,
    env_do_daemon: str,
    registro: str,
    sinks: str | None = None,
) -> tuple[str, str]:
    """Roda o wrapper; devolve (o valor da opção do MHWilds no jogo, o system.reg).

    `sinks` põe um `pactl` de mentira no PATH, e é assim que o caso do RÁDIO se
    mede: é do nó do lugar que o curador tira a âncora. Sem ele o `pactl` não
    existe e o curador responde "não há lugar" — o comportamento certo numa
    máquina sem servidor de som.
    """
    home = tmp_path / "home"
    binario = home / ".local" / "share" / "hefesto-dualsense4unix" / "bin"
    binario.mkdir(parents=True)
    curador = binario / "hefesto-audio-ks"
    curador.write_bytes(_MODULO.read_bytes())
    curador.chmod(0o755)
    estado = tmp_path / "estado"
    pasta = estado / "hefesto-dualsense4unix" / "launch_env"
    pasta.mkdir(parents=True)
    (pasta / "default.env").write_text(env_do_daemon, encoding="utf-8")
    compat = _prefixo(tmp_path, registro)
    caminho = _path_minimo(tmp_path / "bin")
    if sinks is not None:
        _pactl_de_mentira(Path(caminho) / "pactl", sinks)
    runtime = Path(tempfile.mkdtemp(prefix="hefks-"))  # AF_UNIX: caminho curto
    (runtime / "hefesto-dualsense4unix").mkdir()
    daemon = _DaemonQueResponde(runtime / "hefesto-dualsense4unix" / "hefesto-dualsense4unix.sock")
    try:
        feito = subprocess.run(
            ["sh", str(_WRAPPER), "sh", "-c",
             'printf "%s\\n" "${PROTON_ENABLE_MHWILDS_USB_AUDIO:-ausente}"'],
            env={
                "PATH": caminho,
                "HOME": str(home),
                "XDG_RUNTIME_DIR": str(runtime),
                "XDG_STATE_HOME": str(estado),
                "SteamAppId": "3357650",
                "STEAM_COMPAT_DATA_PATH": str(compat),
                "HEFESTO_SYSFS": str(sysfs),
            },
            capture_output=True,
            text=True,
            timeout=30.0,
            check=False,
        )
    finally:
        daemon.parar()
        shutil.rmtree(runtime, ignore_errors=True)
    assert feito.returncode == 0, feito.stderr
    return feito.stdout.strip(), _ler(compat)


_ENV_LIGADO = (
    "PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE=1\nPROTON_ENABLE_MHWILDS_USB_AUDIO=1\n"
)


def test_o_gancho_chama_o_curador_a_prova_de_falha_e_antes_do_exec() -> None:
    texto = _WRAPPER.read_text(encoding="utf-8")
    assert re.search(r"^curar_audio_ks \|\| true$", texto, re.MULTILINE)
    assert texto.index("curar_audio_ks || true") < texto.rindex('exec env "$@"')
    assert "hefesto-audio-ks" in texto


def test_com_dualsense_no_cabo_o_device_e_gravado_e_a_opcao_chega_ao_jogo(tmp_path: Path) -> None:
    valor, registro = _lancar(
        tmp_path,
        sysfs=_sysfs_com_dualsense(tmp_path / "sys"),
        env_do_daemon=_ENV_LIGADO,
        registro=_registro(_endpoint(bytes(8))),
    )
    assert valor == "1"
    assert '"ContainerId"="{0ce6054c-0003-001c-0000-000000000000}"' in registro
    assert "HEFESTOKS&003&028&0" in registro


def test_sem_dualsense_no_cabo_a_opcao_sai_zero_e_nada_e_gravado(tmp_path: Path) -> None:
    """O Black Desert: sem o controle, a opção só exporia KS falso de headset."""
    vazio = tmp_path / "sys"
    (vazio / "bus" / "usb" / "devices").mkdir(parents=True)
    valor, registro = _lancar(
        tmp_path, sysfs=vazio, env_do_daemon=_ENV_LIGADO, registro=_registro()
    )
    assert valor == "0", "omitir não desliga: o proton preenche do user_settings.py"
    assert "HEFESTOKS" not in registro


def test_sem_a_opcao_o_gancho_so_limpa_o_que_e_nosso(tmp_path: Path) -> None:
    nosso = "\n".join(ks.blocos_do_controle(PADRAO, [bytes(8)], 1))
    valor, registro = _lancar(
        tmp_path,
        sysfs=_sysfs_com_dualsense(tmp_path / "sys"),
        env_do_daemon="PROTON_ENABLE_MHWILDS_USB_AUDIO=0\n",
        registro=_registro(nosso),
    )
    assert valor == "0"
    assert "HEFESTOKS" not in registro
    assert "512&256&3&3" in registro


# -- o rádio (HAPTICA-POR-RADIO-01, P3c) --------------------------------------


def test_com_o_dualsense_no_radio_a_opcao_chega_ao_jogo(tmp_path: Path) -> None:
    """Sem DualSense no cabo, mas com um no rádio: o caminho tem de abrir.

    Sem a opção o `setupapi` não publica interface KSCATEGORY_AUDIO nenhuma
    (patch 0103, `devinst.c`) e o jogo desiste antes de olhar o registro. O
    bloco é o do LUGAR 1, com a âncora dele.

    **FATO QUE CAIU, 28/09/2026:** esta régua se chamava «com o endpoint do
    rádio vivo», e a guarda perguntava ao `pactl` se o nó estava de pé. Os nós
    passaram a ser os quatro lugares, de pé com qualquer DualSense e enquanto
    um jogo toca num deles; a guarda pergunta agora pelo CONTROLE
    (`dualsense_fisico_na_mesa`). O caso sem controle e com os lugares de pé
    está em `test_a_haptica_chega_a_quem_entra_depois.py`.
    """
    valor, registro = _lancar(
        tmp_path,
        sysfs=_com_dualsense_no_radio(_sysfs_com_ancora(tmp_path / "sys")),
        env_do_daemon=_ENV_LIGADO,
        registro=_registro(),
        sinks=_SINK_DO_RADIO,
    )
    assert valor == "1"
    # O ContainerId é o da ÂNCORA (2357/0604, bus 3, dev 29), não o da Sony.
    assert '"ContainerId"="{06042357-0003-001d-0000-000000000000}"' in registro
    assert "HEFESTOKS&003&029&0" in registro
    assert "VID_054C&PID_0CE6" in registro, "o HardwareID continua sendo o do controle"


def test_sem_no_do_radio_nem_cabo_nada_muda(tmp_path: Path) -> None:
    """Um `pactl` que responde, nenhum nó nosso e nenhum DualSense: a opção sai zero."""
    outro = 'Sink #3\n\tState: IDLE\n\tName: alsa_output.pci-0000_0a_00.1.hdmi-stereo\n'
    valor, registro = _lancar(
        tmp_path,
        sysfs=_sysfs_com_ancora(tmp_path / "sys"),
        env_do_daemon=_ENV_LIGADO,
        registro=_registro(),
        sinks=outro,
    )
    assert valor == "0"
    assert "HEFESTOKS" not in registro


# -- o servidor de som não segura o jogo (INSTALL-UNIVERSAL, 18/09) -----------
#
# A sonda `endpoint_de_mentira_vivo` rodava em TODO lançamento com o daemon vivo
# e sem DualSense no cabo. Nasceu sem teto de tempo e com o ambiente do runtime
# da Steam, ao contrário de todo vizinho do arquivo. Um `pipewire-pulse` travado
# — medido nesta casa por horas depois da queda de um controle BT — deixava o
# `pactl` preso e o wrapper nunca chegava ao `exec`: nenhum jogo abria.
#
# DESDE 28/09/2026 A SONDA NÃO EXISTE (A-HAPTICA-CHEGA-A-QUEM-ENTRA-DEPOIS-01):
# a guarda do Black Desert pergunta pelo controle no `sysfs`, em shell puro, e o
# único `pactl` do lançamento é o do CURADOR — que roda sem o loader da Steam,
# em `LC_ALL=C`, com teto de 5 s por pergunta, a primeira sem resposta calando
# as seguintes, e o `timeout 10` do gancho por cima. As duas réguas abaixo
# ficaram, e mudaram de alvo.

def _lancar_com_o_pactl(
    tmp_path: Path,
    *,
    corpo_do_pactl: str,
    env_extra: dict[str, str] | None = None,
    prazo_s: float = 30.0,
    eco: str = "${PROTON_ENABLE_MHWILDS_USB_AUDIO:-ausente}",
    sysfs: Path | None = None,
) -> tuple[str, str]:
    """Roda o wrapper com um `pactl` escrito à mão; devolve (o que o jogo viu, o registro).

    Separado de :func:`_lancar` por um motivo só: o `pactl` daqui pode TRAVAR, e
    quem estoura o prazo tem de levar junto o processo preso. O wrapper nasce
    numa sessão própria e, se o prazo estourar, o grupo inteiro morre — sem isso
    a régua reprovaria e deixaria um `pactl` pendurado na máquina.
    """
    home = tmp_path / "home"
    binario = home / ".local" / "share" / "hefesto-dualsense4unix" / "bin"
    binario.mkdir(parents=True)
    curador = binario / "hefesto-audio-ks"
    curador.write_bytes(_MODULO.read_bytes())
    curador.chmod(0o755)
    estado = tmp_path / "estado"
    pasta = estado / "hefesto-dualsense4unix" / "launch_env"
    pasta.mkdir(parents=True)
    (pasta / "default.env").write_text(_ENV_LIGADO, encoding="utf-8")
    compat = _prefixo(tmp_path, _registro())
    if sysfs is None:
        sysfs = tmp_path / "sys"
        (sysfs / "bus" / "usb" / "devices").mkdir(parents=True)
    caminho = _path_minimo(tmp_path / "bin")
    pactl = Path(caminho) / "pactl"
    pactl.write_text("#!/bin/sh\n" + corpo_do_pactl, encoding="utf-8")
    pactl.chmod(0o755)
    runtime = Path(tempfile.mkdtemp(prefix="hefks-"))  # AF_UNIX: caminho curto
    (runtime / "hefesto-dualsense4unix").mkdir()
    daemon = _DaemonQueResponde(runtime / "hefesto-dualsense4unix" / "hefesto-dualsense4unix.sock")
    env = {
        "PATH": caminho,
        "HOME": str(home),
        "XDG_RUNTIME_DIR": str(runtime),
        "XDG_STATE_HOME": str(estado),
        "SteamAppId": "3357650",
        "STEAM_COMPAT_DATA_PATH": str(compat),
        "HEFESTO_SYSFS": str(sysfs),
        **(env_extra or {}),
    }
    try:
        proc = subprocess.Popen(
            ["sh", str(_WRAPPER), "sh", "-c", f'printf "%s\\n" "{eco}"'],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        try:
            saida, erro = proc.communicate(timeout=prazo_s)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            raise AssertionError(
                f"o wrapper não chegou ao `exec` em {prazo_s:.0f} s: um `pactl` "
                "travado segurou o lançamento do jogo"
            ) from None
    finally:
        daemon.parar()
        shutil.rmtree(runtime, ignore_errors=True)
    assert proc.returncode == 0, erro
    return saida.strip(), _ler(compat)


def test_o_pactl_travado_nao_segura_o_jogo(tmp_path: Path) -> None:
    """Sem DualSense na mesa, o lançamento nem pergunta ao servidor de som.

    O `pactl` dublê bloqueia para sempre abrindo um fifo que ninguém escreve —
    sem gastar CPU e sem `sleep`, que o PATH mínimo não tem. O prazo de 8 s não
    é relógio cravado: o wrapper ainda gasta até ~1 s no gate de vida. O que a
    régua exige é que ele TERMINE, e com a opção do MHWilds escrita "0".

    MORDIDA (28/09/2026): faça `dualsense_fisico_na_mesa` perguntar ao `pactl`
    sem teto, como a sonda de antes perguntava — o wrapper fica preso até o
    prazo estourar. A mordida de antes (o `timeout 2` da sonda) caiu com a
    sonda.
    """
    trava = tmp_path / "trava"
    os.mkfifo(trava)
    valor, registro = _lancar_com_o_pactl(
        tmp_path,
        corpo_do_pactl=f"read -r _ < '{trava}'\nexit 1\n",
        prazo_s=8.0,
    )
    assert valor == "0"
    assert "HEFESTOKS" not in registro


def test_a_pergunta_do_curador_e_em_c_e_sem_o_loader_da_steam(tmp_path: Path) -> None:
    """O `pactl` do curador recebe `LC_ALL=C` e o loader limpo; o jogo não.

    O env que chega ao wrapper é o do runtime da Steam, com uma libpulse própria
    no LD_LIBRARY_PATH. O dublê só responde quando as três condições valem — e o
    jogo, no fim, tem de receber o LD_LIBRARY_PATH e o LD_PRELOAD intactos.

    **ALVO NOVO, 28/09/2026:** a régua conferia a sonda do gancho, que caiu (a
    guarda pergunta pelo controle no `sysfs`). O `pactl` que sobrou no
    lançamento é o do curador, que lê o nó do LUGAR para achar a âncora; é ele
    que tem de perguntar em C e sem o loader.

    MORDIDA: tire o `LC_ALL=C` do `_pactl` do curador, ou uma das duas limpezas
    do `curar_audio_ks` — o bloco do lugar não chega ao registro, com o
    DualSense no rádio e o nó de pé.
    """
    loader = tmp_path / "runtime-da-steam"
    loader.mkdir()
    preload = str(tmp_path / "nao-existe.so")  # o ld.so avisa e ignora
    linhas = " ".join(f"'{ln}'" for ln in _SINK_DO_RADIO.splitlines())
    corpo = (
        '[ -z "${LD_LIBRARY_PATH:-}" ] || exit 1\n'
        '[ -z "${LD_PRELOAD:-}" ] || exit 1\n'
        '[ "${LC_ALL:-}" = C ] || exit 1\n'
        'case "$*" in\n'
        f"    'list sinks') printf '%s\\n' {linhas} ;;\n"
        "    *) exit 1 ;;\n"
        "esac\n"
    )
    visto, registro = _lancar_com_o_pactl(
        tmp_path,
        corpo_do_pactl=corpo,
        env_extra={"LD_LIBRARY_PATH": str(loader), "LD_PRELOAD": preload},
        eco="${PROTON_ENABLE_MHWILDS_USB_AUDIO:-ausente}|${LD_LIBRARY_PATH:-}|${LD_PRELOAD:-}",
        sysfs=_com_dualsense_no_radio(_sysfs_com_ancora(tmp_path / "sys")),
    )
    assert visto == f"1|{loader}|{preload}"
    assert "HEFESTOKS&003&029&0" in registro, (
        "o curador não leu o nó do lugar: o pactl dele não perguntou em C e sem o loader"
    )


# ------------------------------------------ D1: as duas nascem em TODA variante
#
# O BURACO QUE ESTA SEÇÃO FECHA, medido em 20/09/2026: arrancadas as duas linhas
# de `compose_env` que ligam a háptica — as que fizeram o FICTICIO03 vibrar na mão
# dela —, 312 testes desta área e os 42 portões da camada rápida continuaram
# VERDES. Todo teste do arquivo acima entrega ao wrapper um `env_do_daemon`
# escrito à mão, então mede o WRAPPER; ninguém perguntava ao `compose_env`, que
# é quem decide o que o daemon materializa. A `SDL_ACCELEROMETER_AS_JOYSTICK`
# tem essa régua desde a SENSORES-NO-JOGO-02; estas duas nasceram sem.
#
# A MATRIZ NÃO É DIGITADA. Ela sai do produto cartesiano dos argumentos que
# `compose_env` distingue, e é essa a diferença que importa: uma tabela de
# variantes escrita à mão tem um segundo dono e envelhece calada — é assim que
# um `if` novo passa por baixo de uma régua que continua verde.

_LIGADAS_SEMPRE = (
    "PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE",
    "PROTON_ENABLE_MHWILDS_USB_AUDIO",
)


def _toda_variante_do_compose_env() -> list[dict[str, object]]:
    """Todo estado que `compose_env` sabe distinguir, montado do produto."""
    variantes: list[dict[str, object]] = []
    for native_mode in (True, False):
        for emulation_enabled in (True, False):
            for flavor in ("dualsense", "xbox", "nintendo"):
                for backends in ([], ["uhid"], ["uinput"], ["uhid", "uinput"]):
                    for fisicos in (0, 1, 2):
                        variantes.append(
                            {
                                "native_mode": native_mode,
                                "emulation_enabled": emulation_enabled,
                                "flavor": flavor,
                                "backends": list(backends),
                                "fisicos": fisicos,
                            }
                        )
    return variantes


def test_as_duas_opcoes_da_haptica_nascem_em_toda_variante() -> None:
    """D1: elas entram com «1» em todo estado, como o preload. Sem `if`."""
    from hefesto_dualsense4unix.daemon.launch_env import compose_env

    variantes = _toda_variante_do_compose_env()
    assert len(variantes) == 144, "a matriz encolheu — alguém mexeu no produto"
    for estado in variantes:
        env = compose_env(**estado)  # type: ignore[arg-type]
        for nome in _LIGADAS_SEMPRE:
            assert env.get(nome) == "1", (
                f"a variante {estado} saiu sem {nome}=1 — o jogo da Sony abre "
                "sem o endpoint de 4 canais e a vibração não chega à mão dela"
            )


def test_as_duas_opcoes_da_haptica_moram_na_allowlist() -> None:
    """Emitidas e não declaradas, o wrapper as descartaria sem dizer nada."""
    from hefesto_dualsense4unix.daemon.launch_env import ENV_ALLOWLIST

    for nome in _LIGADAS_SEMPRE:
        assert nome in ENV_ALLOWLIST, nome


# ------------------------------- o curador tem QUATRO donos, e eles têm de bater
#
# O SEGUNDO BURACO DE 20/09/2026, medido do mesmo jeito: trocado o nome do alvo
# em `install.sh` (`bin/hefesto-audio-ks` → `bin/hefesto-audio-ks-MORDIDA`), os
# 52 testes desta área e os 42 portões da camada rápida seguiram VERDES. O
# install passaria a materializar o curador com um nome que o wrapper não
# procura, e a háptica morreria calada: o `curar_audio_ks` cai em
# `sem-curador`, que é um rastro, não um erro, e o jogo abre normalmente — sem
# vibrar.
#
# O caminho do curador está escrito em QUATRO lugares, e nenhum perguntava aos
# outros:
#
#   `install.sh`                AUDIO_KS_TARGET — quem escreve o arquivo;
#   `uninstall.sh`              AUDIO_KS_TARGET — quem o apaga;
#   `assets/hefesto-launch.sh`  `curador=` — quem o executa no lançamento;
#   `scripts/doctor.sh`         a linha do `check_copias_do_wrapper` — quem avisa.
#
# É a mesma forma do defeito que fez nascer o `scripts/portoes.sh`: uma lista
# em dois lugares é duas listas, e elas divergem. Aqui a régua LÊ os quatro
# fontes e exige que digam a mesma coisa — nenhum caminho é digitado nela.
#
# E O EXTRATOR TAMBÉM É UMA RÉGUA: `curador=` aparece DUAS vezes no wrapper (a
# de cima é a do `hefesto-camadas`), então ele lê de dentro do corpo do
# `curar_audio_ks`. Um `re.search` solto teria medido o vizinho e dado verde
# sobre o arquivo errado.

_RAIZ_DO_PROJETO = Path(__file__).resolve().parents[2]


def _um_valor(caminho: str, agulha: str, texto: str | None = None) -> str:
    """O único valor entre aspas que `agulha` captura. Dois casamentos reprovam."""
    if texto is None:
        texto = (_RAIZ_DO_PROJETO / caminho).read_text(encoding="utf-8")
    achados = re.findall(agulha, texto, re.MULTILINE)
    assert len(achados) == 1, f"{caminho}: «{agulha}» casou {len(achados)} vezes"
    return achados[0]


def _corpo_da_funcao(caminho: str, nome: str) -> str:
    """O corpo de uma função de shell, do `{` da abertura ao `}` da coluna 0."""
    texto = (_RAIZ_DO_PROJETO / caminho).read_text(encoding="utf-8")
    assert f"\n{nome}() {{\n" in texto, f"{caminho}: sem a função {nome}"
    return texto.split(f"\n{nome}() {{\n", 1)[1].split("\n}\n", 1)[0]


def _mesma_forma(caminho: str) -> str:
    """`${HOME}` e `$HOME` são o mesmo endereço escrito de dois jeitos."""
    return caminho.replace("${HOME}", "$HOME")


_ALVO_DO_INSTALL = r'^readonly AUDIO_KS_TARGET="([^"]+)"'


def test_os_quatro_donos_do_curador_dizem_o_mesmo_caminho() -> None:
    """Trocar o nome em um só deixaria a háptica morrer sem uma linha vermelha."""
    caminhos = {
        "install.sh": _um_valor("install.sh", _ALVO_DO_INSTALL),
        "uninstall.sh": _um_valor("uninstall.sh", _ALVO_DO_INSTALL),
        "hefesto-launch.sh": _um_valor(
            "assets/hefesto-launch.sh",
            r'^\s*curador="([^"]+)"',
            _corpo_da_funcao("assets/hefesto-launch.sh", "curar_audio_ks"),
        ),
    }
    vistos = {dono: _mesma_forma(valor) for dono, valor in caminhos.items()}
    assert len(set(vistos.values())) == 1, (
        "os donos do curador do device KS divergiram — o install grava num "
        f"nome que o wrapper não procura: {vistos}"
    )


def test_o_doctor_vigia_o_curador_no_mesmo_lugar_e_pela_mesma_fonte() -> None:
    """A voz que avisa tem de olhar o arquivo que o install escreve."""
    alvo = _mesma_forma(_um_valor("install.sh", _ALVO_DO_INSTALL))
    pasta = _mesma_forma(_um_valor("scripts/doctor.sh", r'^\s*local bin="([^"]+)"'))
    nome, fonte = _um_valor(
        "scripts/doctor.sh",
        r'"([^"|]+)\|([^"|]+)\|[^"]*a vibração dos jogos da Sony',
    )
    assert f"{pasta}/{nome}" == alvo, (
        f"o doctor olha «{pasta}/{nome}» e o install escreve «{alvo}»"
    )
    do_install = _um_valor(
        "install.sh", r'^readonly AUDIO_KS_SRC="\$\{ROOT_DIR\}/([^"]+)"'
    )
    assert fonte == do_install, (
        f"o doctor compara contra «{fonte}» e o install copia de «{do_install}»"
    )
    assert (_RAIZ_DO_PROJETO / fonte).is_file(), fonte


# ------------------------- a conferência de 20/09/2026: o que ainda passava
#
# As três réguas acima mordem tudo o que existe HOJE — medido arrancando cada
# uma das duas opções, trocando o VALOR de «1» para «0», pondo uma delas sob um
# `if` de variante e renomeando o caminho do curador em cada um dos seus donos,
# um por vez. As duas abaixo fecham o que sobrou, e cada uma nasce de uma
# mordida que ficou VERDE.


def test_a_matriz_conhece_todo_argumento_do_compose_env() -> None:
    """A matriz só vale enquanto souber de TODO eixo que o produto distingue.

    A MORDIDA QUE REVELOU, 20/09/2026: acrescentado a `compose_env` um sexto
    argumento, com as duas opções puladas quando ele vem ligado, os 1.075
    testes que leem o wrapper e os 42 portões da camada rápida seguiram
    VERDES. A matriz nunca passa o eixo novo, então nunca visita o ramo que
    desliga a vibração — que é, palavra por palavra, o defeito que a régua de
    cima diz impedir. Os eixos ali SÃO digitados; a assinatura é o dono.
    Pergunta-se a ela.
    """
    import inspect

    from hefesto_dualsense4unix.daemon.launch_env import compose_env

    argumentos = set(inspect.signature(compose_env).parameters)
    eixos = set(_toda_variante_do_compose_env()[0])
    assert argumentos == eixos, (
        "a matriz da háptica e a assinatura de `compose_env` divergiram — só na "
        f"assinatura: {sorted(argumentos - eixos)}; só na matriz: "
        f"{sorted(eixos - argumentos)}. Um eixo que a matriz não visita é um "
        "ramo em que a vibração pode sair sem ninguém ver"
    )


def test_o_curador_entra_executavel_porque_o_wrapper_exige_isso() -> None:
    """O install grava o curador; o wrapper só o roda se ele puder ser executado.

    A MORDIDA QUE REVELOU, 20/09/2026: trocado `install -Dm755` por `-Dm644` no
    `install.sh`, os 1.075 testes que leem o wrapper e os 42 portões da camada
    rápida seguiram VERDES. Medido no wrapper DE VERDADE, com o curador em
    0644: o jogo abre (rc=0), o rastro diz `sem-curador` — que é rastro, não
    erro — e o `system.reg` do prefixo não recebe o device. A mesma morte
    calada do caminho renomeado, pela outra metade do mesmo contrato.

    O irmão `hefesto-camadas` já tinha a régua do bit (um teste que RODA o
    bloco do install e cobra `os.access(..., os.X_OK)`); a do device KS nasceu
    sem, e o dublê do lançamento dava o bit a si mesmo.

    O número não é digitado aqui: a EXIGÊNCIA é lida do wrapper, e o modo é
    lido do install.
    """
    corpo = _corpo_da_funcao("assets/hefesto-launch.sh", "curar_audio_ks")
    assert '-x "$curador"' in corpo, (
        "o wrapper deixou de exigir o bit de execução — esta régua mede a "
        "exigência dele, e ela sumiu"
    )
    for fonte, alvo in (
        ("AUDIO_KS_SRC", "AUDIO_KS_TARGET"),
        ("CAMADAS_SRC", "CAMADAS_TARGET"),
    ):
        modo = _um_valor(
            "install.sh",
            rf'^\s*install -Dm(\d+) "\$\{{{fonte}\}}" "\$\{{{alvo}\}}"',
        )
        assert int(modo, 8) & 0o100, (
            f"o install grava o curador de {alvo} com modo {modo} — sem o bit "
            "de execução o wrapper o pula em silêncio e o jogo abre sem vibrar"
        )
