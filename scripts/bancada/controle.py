from __future__ import annotations

import errno
import fcntl
import gzip
import importlib
import json
import os
import select
import struct
import subprocess
import threading
import time
import zlib
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol

from bancada.contrato import Aparelho, Cenario, Passo

GRAVACOES = Path(__file__).resolve().parent / "gravacoes"
SONY = 0x054C
BARRAMENTO = {"cabo": 0x03, "radio": 0x05}
INTERVALO_S = 0.004
TOQUE_CURTO_S = 0.1
ESPERA_DO_KERNEL_S = 8.0
NOS_DE_ENTRADA = 3
ESPERA_DA_ENUMERACAO_S = 1.5
LIGACOES = 4
PORTAS = 8
PRIMEIRA_PORTA = 4
FAIXA_FORJADA = "aa:bb:cc:"
ADAPTADORES = ("aa:bb:cc:00:00:f0", "aa:bb:cc:00:00:f1")
SEMENTE_ENTRADA, SEMENTE_FEATURE = 0xA1, 0xA3
CARGA = {"descarregando": 0x0, "carregando": 0x1, "cheio": 0x2, "fora_de_faixa": 0xA, "erro": 0xF}
EIXOS = ("lx", "ly", "rx", "ry", "l2", "r2")
MODOS_DE_RESPOSTA = ("certa", "curta", "lenta", "ausente", "muda", "trocada")
BOTOES = {
    "square": (0, 0x10), "cross": (0, 0x20), "circle": (0, 0x40), "triangle": (0, 0x80),
    "l1": (1, 0x01), "r1": (1, 0x02), "l2_btn": (1, 0x04), "r2_btn": (1, 0x08),
    "create": (1, 0x10), "options": (1, 0x20), "l3": (1, 0x40), "r3": (1, 0x80),
    "ps": (2, 0x01), "touchpad": (2, 0x02), "mic_btn": (2, 0x04),
    "fn_esquerdo": (2, 0x10), "fn_direito": (2, 0x20),
    "traseira_esquerda": (2, 0x40), "traseira_direita": (2, 0x80),
}
DIRECIONAIS = ("dpad_up", "dpad_right", "dpad_down", "dpad_left")
CHAPEU = {(0, -1): 0, (1, -1): 1, (1, 0): 2, (1, 1): 3, (0, 1): 4, (-1, 1): 5, (-1, 0): 6, (-1, -1): 7}
SO_DO_EDGE = frozenset({"fn_esquerdo", "fn_direito", "traseira_esquerda", "traseira_direita"})


class ForaDaVmError(RuntimeError):
    pass


def exigir_a_vm(cmdline: Path = Path("/proc/cmdline")) -> None:
    if "virtme" not in cmdline.read_text(encoding="ascii", errors="replace"):
        raise ForaDaVmError("o controle virtual de verdade só nasce dentro da máquina virtual")


@dataclass(frozen=True)
class Escrito:
    em: int
    instante: float
    tipo: str
    dados: bytes


@dataclass(frozen=True)
class Resposta:
    dados: bytes
    origem: str
    crc: bool = False
    endereco: int | None = None

    def vestida(self, endereco: str) -> bytes:
        cru = bytearray(self.dados)
        if self.endereco is not None:
            cru[self.endereco:self.endereco + 6] = bytes.fromhex(endereco.replace(":", ""))[::-1]
        return assinar(cru, SEMENTE_FEATURE) if self.crc else bytes(cru)


@dataclass(frozen=True)
class Corpo:
    modelo: str
    transporte: str
    produto: int
    nome: str
    fabricante: str
    descritor: bytes
    origem: str
    respostas: Mapping[int, Resposta]


@dataclass
class Estado:
    eixos: dict[str, int] = field(
        default_factory=lambda: {"lx": 128, "ly": 128, "rx": 128, "ry": 128, "l2": 0, "r2": 0})
    botoes: set[str] = field(default_factory=set)
    dedos: list[tuple[int, int]] = field(default_factory=list)
    giro: tuple[int, int, int] = (0, 0, 0)
    aceleracao: tuple[int, int, int] = (0, 8192, 0)
    nivel: int = 8
    carga: str = "descarregando"
    fone: bool = False
    microfone: bool = False
    mudo: bool = False


@dataclass(frozen=True)
class Trecho:
    nome: str
    quadros: tuple[tuple[int, bytes], ...]


@dataclass(frozen=True)
class Fita:
    modelo: str
    transporte: str
    origem: str
    descritor: bytes
    respostas: Mapping[int, bytes]
    trechos: Mapping[str, Trecho]


def ler_fita(caminho: Path) -> Fita:
    cru = json.loads(gzip.decompress(caminho.read_bytes()))
    return Fita(cru["modelo"], cru["transporte"], cru["origem"], bytes.fromhex(cru["descritor"]),
                {int(i, 16): bytes.fromhex(d) for i, d in cru["respostas"].items()},
                {n: Trecho(n, tuple((q, bytes.fromhex(m)) for q, m in qs)) for n, qs in cru["trechos"].items()})


def assinar(cru: bytearray, semente: int) -> bytes:
    cru[-4:] = zlib.crc32(bytes([semente]) + bytes(cru[:-4])).to_bytes(4, "little")
    return bytes(cru)


def endereco_do_lugar(lugar: int) -> str:
    return f"{FAIXA_FORJADA}00:00:{lugar:02x}"


def botoes_do_modelo(modelo: str) -> frozenset[str]:
    tem = frozenset(BOTOES) | frozenset(DIRECIONAIS)
    if modelo != "edge":
        tem -= SO_DO_EDGE
    return tem - {"mic_btn"} if modelo == "dualshock4" else tem


def ler_corpo(modelo: str, transporte: str) -> Corpo:
    cru = json.loads((GRAVACOES / "corpos.json").read_text(encoding="utf-8"))[f"{modelo}-{transporte}"]
    respostas = {
        int(chave, 16): Resposta(bytes.fromhex(r["dados"]), r["origem"], r.get("crc", False), r.get("endereco"))
        for chave, r in cru["respostas"].items()}
    return Corpo(modelo, transporte, cru["produto"], cru["nome"], cru["fabricante"],
                 bytes.fromhex(cru["descritor"]), cru["origem"], respostas)


def origens() -> list[tuple[str, str, str]]:
    linhas = []
    for chave in json.loads((GRAVACOES / "corpos.json").read_text(encoding="utf-8")):
        corpo = ler_corpo(*chave.split("-"))
        linhas.append((chave, "descritor", corpo.origem))
        linhas += [(chave, f"resposta 0x{i:02x}", r.origem) for i, r in corpo.respostas.items()]
    return linhas


def _bits(estado: Estado) -> bytes:
    tres = [0, 0, 0]
    for nome in estado.botoes - set(DIRECIONAIS):
        byte, bit = BOTOES[nome]
        tres[byte] |= bit
    for eixo, nome in (("l2", "l2_btn"), ("r2", "r2_btn")):
        if estado.eixos[eixo]:
            tres[1] |= BOTOES[nome][1]
    x = ("dpad_right" in estado.botoes) - ("dpad_left" in estado.botoes)
    y = ("dpad_down" in estado.botoes) - ("dpad_up" in estado.botoes)
    tres[0] |= CHAPEU.get((x, y), 8)
    return bytes(tres)


def _dedo(estado: Estado, qual: int) -> bytes:
    if qual >= len(estado.dedos):
        return bytes([0x80 | qual, 0, 0, 0])
    x, y = estado.dedos[qual]
    return bytes([qual, x & 0xFF, (x >> 8) | ((y & 0x0F) << 4), y >> 4])


def carimbar(modelo: str, miolo: bytes | bytearray, seq: int, tempo_us: int) -> bytes:
    novo = bytearray(miolo)
    if modelo == "dualshock4":
        novo[6] = (novo[6] & 0x03) | ((seq & 0x3F) << 2)
        novo[9:11] = struct.pack("<H", (tempo_us * 3 // 16) & 0xFFFF)
        novo[33] = novo[42] = novo[51] = seq & 0xFF
    else:
        novo[6] = seq & 0xFF
        novo[11:15] = struct.pack("<I", seq & 0xFFFFFFFF)
        novo[27:31] = struct.pack("<I", (tempo_us * 3) & 0xFFFFFFFF)
    return bytes(novo)


def montar_miolo(modelo: str, estado: Estado, seq: int, tempo_us: int) -> bytes:
    miolo = bytearray(63)
    botoes = _bits(estado)
    sensores = struct.pack("<6h", *estado.giro, *estado.aceleracao)
    e = estado.eixos
    if modelo == "dualshock4":
        miolo[0:9] = bytes([e["lx"], e["ly"], e["rx"], e["ry"], *botoes, e["l2"], e["r2"]])
        miolo[12:24] = sensores
        miolo[29] = (estado.nivel & 0x0F) | (0x10 if estado.carga != "descarregando" else 0)
        miolo[29] |= (0x20 if estado.fone else 0) | (0x40 if estado.microfone else 0)
        miolo[32] = 1
        for i in range(3):
            miolo[34 + 9 * i:42 + 9 * i] = _dedo(estado, 0) + _dedo(estado, 1)
        return carimbar(modelo, miolo, seq, tempo_us)
    miolo[0:6] = bytes(e[nome] for nome in EIXOS)
    miolo[7:10] = botoes
    miolo[15:27] = sensores
    miolo[32:40] = _dedo(estado, 0) + _dedo(estado, 1)
    miolo[52] = (estado.nivel & 0x0F) | (CARGA[estado.carga] << 4)
    miolo[53] = estado.fone | (estado.microfone << 1) | (estado.mudo << 2)
    return carimbar(modelo, miolo, seq, tempo_us)


def ler_miolo(modelo: str, miolo: bytes) -> Estado:
    ds4 = modelo == "dualshock4"
    onde = (4, 12, 33 + 1, 29) if ds4 else (7, 15, 32, 52)
    tres, sensores, toque, status = onde
    nomes = ("lx", "ly", "rx", "ry") if ds4 else EIXOS
    eixos = dict(zip(nomes, miolo, strict=False))
    if ds4:
        eixos |= {"l2": miolo[7], "r2": miolo[8]}
    botoes = {n for n, (byte, bit) in BOTOES.items()
              if n in botoes_do_modelo(modelo) and miolo[tres + byte] & bit}
    for (x, y), valor in CHAPEU.items():
        if miolo[tres] & 0x0F == valor:
            botoes |= {n for n, liga in zip(DIRECIONAIS, (y < 0, x > 0, y > 0, x < 0), strict=True) if liga}
    dedos = [(miolo[i + 1] | ((miolo[i + 2] & 0x0F) << 8), (miolo[i + 2] >> 4) | (miolo[i + 3] << 4))
             for i in (toque, toque + 4) if not miolo[i] & 0x80]
    seis = struct.unpack_from("<6h", miolo, sensores)
    s0, s1 = miolo[status], miolo[status + 1]
    if ds4:
        carga, fone, mic, mudo = "carregando" if s0 & 0x10 else "descarregando", s0 & 0x20, s0 & 0x40, 0
    else:
        carga = next((n for n, v in CARGA.items() if v == s0 >> 4), "erro")
        fone, mic, mudo = s1 & 1, s1 & 2, s1 & 4
    return Estado(eixos, botoes, dedos, seis[:3], seis[3:], s0 & 0x0F, carga, bool(fone), bool(mic), bool(mudo))


def envelopar(modelo: str, transporte: str, miolo: bytes, seq: int) -> bytes:
    if transporte == "cabo":
        return b"\x01" + miolo
    cabeca = b"\x11\xc0\x00" if modelo == "dualshock4" else bytes([0x31, ((seq & 0x0F) << 4) | 0x01])
    cru = bytearray(cabeca + miolo).ljust(78, b"\0")
    if modelo == "dualshock4":
        cru[63:72] = cru[54:63]
    return assinar(cru, SEMENTE_ENTRADA)


Responder = Callable[[int], tuple[bytes | None, float] | None]
Ouvinte = Callable[[str, bytes], None]


class Fio(Protocol):
    def ligar(self, corpo: Corpo, endereco: str, porta: int, responder: Responder, ouvir: Ouvinte) -> None: ...

    def mandar(self, quadro: bytes) -> bool: ...

    def desligar(self) -> None: ...


class FioSimulado:
    def __init__(self) -> None:
        self.quadros: deque[tuple[float, bytes]] = deque(maxlen=20000)
        self.porta: int | None = None
        self.corpo: Corpo | None = None
        self.responder: Responder = lambda _id: None
        self.escrever: Ouvinte = lambda _tipo, _dados: None

    def ligar(self, corpo: Corpo, endereco: str, porta: int, responder: Responder, ouvir: Ouvinte) -> None:
        self.corpo, self.porta, self.responder, self.escrever = corpo, porta, responder, ouvir

    def mandar(self, quadro: bytes) -> bool:
        if self.porta is None:
            return False
        self.quadros.append((time.monotonic(), quadro))
        return True

    def desligar(self) -> None:
        self.porta = None


class _FioDoKernel:
    def __init__(self) -> None:
        self._fd = -1
        self._pare = threading.Event()
        self._leitor: threading.Thread | None = None

    def _escutar(self, fd: int) -> None:
        self._fd = fd
        self._pare.clear()
        self._leitor = threading.Thread(target=self._volta, name="bancada-fio", daemon=True)
        self._leitor.start()

    def _volta(self) -> None:
        olho = select.poll()
        olho.register(self._fd, select.POLLIN | select.POLLPRI)
        while not self._pare.is_set():
            for _fd, eventos in olho.poll(50):
                if not eventos & (select.POLLIN | select.POLLPRI):
                    self._pare.wait(0.02)
                    continue
                try:
                    self._atender(eventos)
                except BlockingIOError:
                    continue
                except OSError as exc:
                    if exc.errno not in (errno.ESHUTDOWN, errno.EIO, errno.ENODEV, errno.ENOMEM):
                        raise
                    self._pare.wait(0.02)

    def _atender(self, eventos: int) -> None:
        raise NotImplementedError

    def mandar(self, quadro: bytes) -> bool:
        raise NotImplementedError

    def _calar(self) -> None:
        self._pare.set()
        if self._leitor is not None:
            self._leitor.join(timeout=5.0)
        self._leitor = None

    def _largar(self) -> None:
        if self._fd >= 0:
            os.close(self._fd)
        self._fd = -1


class FioUhid(_FioDoKernel):
    DESTRUIR, SAIDA, PEDIDO, RESPOSTA, CRIAR, ENTRADA, GRAVA, GRAVADO = 1, 6, 9, 10, 11, 12, 13, 14
    TAMANHO = 4376

    def ligar(self, corpo: Corpo, endereco: str, porta: int, responder: Responder, ouvir: Ouvinte) -> None:
        exigir_a_vm()
        self._responder, self._ouvir = responder, ouvir
        subprocess.run(["modprobe", "-a", "uhid", "hid_playstation"], check=True)
        fd = os.open("/dev/uhid", os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        cru = struct.pack(
            "<I128s64s64sHHIIII", self.CRIAR, corpo.nome.encode(), ADAPTADORES[porta % 2].encode(),
            endereco.encode(), len(corpo.descritor), BARRAMENTO[corpo.transporte], SONY, corpo.produto, 0x0100, 0)
        os.write(fd, cru + corpo.descritor)
        self._escutar(fd)

    def _atender(self, eventos: int) -> None:
        cru = os.read(self._fd, self.TAMANHO)
        tipo = int.from_bytes(cru[:4], "little")
        if tipo == self.SAIDA:
            self._ouvir("saida", cru[4:4 + int.from_bytes(cru[4100:4102], "little")])
        elif tipo == self.PEDIDO:
            pedido, numero = struct.unpack_from("<IB", cru, 4)
            resposta = self._responder(numero)
            if resposta is None:
                return
            dados, atraso = resposta
            self._pare.wait(atraso)
            erro = errno.EPIPE if dados is None else 0
            corpo = dados or b""
            os.write(self._fd, struct.pack("<IIHH", self.RESPOSTA, pedido, erro, len(corpo)) + corpo)
        elif tipo == self.GRAVA:
            pedido, _numero, qual, tamanho = struct.unpack_from("<IBBH", cru, 4)
            self._ouvir("feature" if qual == 0 else "saida", cru[12:12 + tamanho])
            os.write(self._fd, struct.pack("<IIH", self.GRAVADO, pedido, 0))

    def mandar(self, quadro: bytes) -> bool:
        try:
            os.write(self._fd, struct.pack("<IH", self.ENTRADA, len(quadro)) + quadro)
        except OSError:
            return False
        return True

    def desligar(self) -> None:
        if self._fd >= 0:
            os.write(self._fd, struct.pack("<I", self.DESTRUIR))
        self._calar()
        self._largar()


class FioGadget(_FioDoKernel):
    PEDIDO = struct.Struct("<BBH64s4x")
    CONFIGFS = Path("/sys/kernel/config")
    VAGAS = 12
    MONTAGEM = threading.Lock()

    def __init__(self) -> None:
        super().__init__()
        self.nome = ""
        self.religou = 0
        self._porta: int | None = None

    @classmethod
    def preparar(cls) -> Any:
        from hefesto_dualsense4unix.broker.hidraw_broker import PadUsbOps

        exigir_a_vm()
        for modulo in (["libcomposite"], ["usb_f_hid"], ["usbip_vudc", f"num={cls.VAGAS}"], ["vhci_hcd"],
                       ["hid_playstation"]):
            subprocess.run(["modprobe", *modulo], check=True)
        if not (cls.CONFIGFS / "usb_gadget").is_dir():
            subprocess.run(["mount", "-t", "configfs", "none", str(cls.CONFIGFS)], check=True)
        return PadUsbOps()

    def ligar(self, corpo: Corpo, endereco: str, porta: int, responder: Responder, ouvir: Ouvinte) -> None:
        self._ops = self.preparar()
        self._responder, self._ouvir = responder, ouvir
        self.nome = f"bancada-{endereco.replace(':', '')}"
        with self.MONTAGEM:
            udc = self._ops.udcs_livres()[0]
            g = self.CONFIGFS / "usb_gadget" / self.nome
            funcao, config = g / "functions" / "hid.usb0", g / "configs" / "c.1"
            for pasta in (g, g / "strings" / "0x409", config, funcao):
                pasta.mkdir()
            for onde, valor in (
                (g / "idVendor", f"0x{SONY:04x}"), (g / "idProduct", f"0x{corpo.produto:04x}"),
                (g / "bcdDevice", "0x0100"), (g / "bcdUSB", "0x0200"),
                (g / "strings" / "0x409" / "manufacturer", corpo.fabricante),
                (g / "strings" / "0x409" / "product", corpo.nome), (config / "MaxPower", "500"),
                (funcao / "protocol", "0"), (funcao / "subclass", "0"), (funcao / "report_length", "64"),
                (funcao / "interval", "6"),
            ):
                onde.write_text(valor, encoding="ascii")
            (funcao / "report_desc").write_bytes(corpo.descritor)
            (config / "hid.usb0").symlink_to(funcao)
            (g / "UDC").write_text(udc, encoding="ascii")
        maior, menor = (int(n) for n in (funcao / "dev").read_text(encoding="ascii").split(":"))
        no = next(p for p in Path("/dev").glob("hidg*") if p.stat().st_rdev == os.makedev(maior, menor))
        self._escutar(os.open(no, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC))
        for _ in range(LIGACOES):
            self._porta = self._ops.ligar(udc, porta)
            if self._porta != porta:
                raise OSError(errno.EBUSY, f"a porta {porta} do vhci está ocupada; saiu a {self._porta}")
            limite = time.monotonic() + ESPERA_DA_ENUMERACAO_S
            while time.monotonic() < limite:
                if self._no_usb(porta):
                    return
                time.sleep(0.02)
            self.religou += 1
            self._soltar_a_porta(porta)
        raise TimeoutError(f"o vhci não enumerou a porta {porta} em {LIGACOES} ligações")

    def _no_usb(self, porta: int) -> bool:
        return any((Path(self._ops.raizes.plataforma) / "vhci_hcd.0").glob(f"usb*/*-{porta + 1}"))

    def _atender(self, eventos: int) -> None:
        from hefesto_dualsense4unix.integrations.pad_usb import GADGET_HID_WRITE_GET_REPORT, ler_o_id_do_get_report

        if eventos & select.POLLPRI:
            numero = ler_o_id_do_get_report(self._fd)
            resposta = self._responder(numero)
            if resposta is None:
                self._pare.wait(0.05)
            else:
                dados, atraso = resposta
                self._pare.wait(atraso)
                corpo = dados or b""
                fcntl.ioctl(self._fd, GADGET_HID_WRITE_GET_REPORT, self.PEDIDO.pack(numero, 1, len(corpo), corpo))
        if eventos & select.POLLIN:
            dados = os.read(self._fd, 512)
            if dados:
                self._ouvir("saida", dados)

    def mandar(self, quadro: bytes) -> bool:
        try:
            if not select.select([], [self._fd], [], INTERVALO_S)[1]:
                return False
            return os.write(self._fd, quadro) == len(quadro)
        except OSError:
            return False

    def _soltar_a_porta(self, porta: int) -> None:
        vhci = Path(self._ops.raizes.plataforma) / "vhci_hcd.0"
        self._ops._soltar_do_host(self._ops._aparelhos_da_porta(porta) or [])
        try:
            (vhci / "detach").write_text(str(porta), encoding="ascii")
        except OSError as exc:
            if exc.errno != errno.EINVAL:
                raise
        limite = time.monotonic() + ESPERA_DO_KERNEL_S
        while self._no_usb(porta) or self._ops.porta_livre(porta) != porta:
            if time.monotonic() > limite:
                raise TimeoutError(f"o vhci não soltou a porta {porta}")
            time.sleep(0.02)

    def desligar(self) -> None:
        self._calar()
        self._largar()
        if self._porta is not None:
            self._soltar_a_porta(self._porta)
        if self.nome:
            self._ops.desmontar(self.nome, None)
        self._porta, self.nome = None, ""


@dataclass
class Falhas:
    buraco_ate: float = 0.0
    silencio: bool = False
    perde: int = 0
    de_cada: int = 1
    atraso_s: float = 0.0
    crc_ruins: int = 0
    respostas: dict[int, dict[str, Any]] = field(default_factory=dict)


class ControleVirtual:
    def __init__(self, aparelho: Aparelho, novo_fio: Callable[[str], Fio],
                 ao_escrever: Callable[[Escrito], None]) -> None:
        self.aparelho = aparelho
        self.endereco = endereco_do_lugar(aparelho.lugar)
        self.estado = Estado()
        self.falhas = Falhas()
        self.fio: Fio | None = None
        self.porta = PRIMEIRA_PORTA + aparelho.lugar - 1
        self.saiu = {"mandados": 0, "perdidos": 0, "recusados": 0}
        self._novo_fio = novo_fio
        self._ao_escrever = ao_escrever
        self._trava = threading.RLock()
        self._pare = threading.Event()
        self._emissor: threading.Thread | None = None
        self._seq = 0
        self._fila: deque[tuple[float, bytes]] = deque()
        self._tocando = False

    @property
    def presente(self) -> bool:
        return self.fio is not None

    def corpo(self) -> Corpo:
        corpo = ler_corpo(self.aparelho.modelo, self.aparelho.transporte)
        if not self.aparelho.gravacao:
            return corpo
        fita = ler_fita(GRAVACOES / self.aparelho.gravacao)
        if (fita.modelo, fita.transporte) != (corpo.modelo, corpo.transporte):
            return corpo
        respostas = {i: replace(r, dados=fita.respostas[i], origem=fita.origem) if i in fita.respostas else r
                     for i, r in corpo.respostas.items()}
        return replace(corpo, descritor=fita.descritor, origem=fita.origem, respostas=respostas)

    def ligar(self, porta: int | None = None, transporte: str = "") -> None:
        if self.presente:
            raise RuntimeError(f"o controle {self.aparelho.lugar} já está ligado")
        if transporte:
            self.aparelho = replace(self.aparelho, transporte=transporte)
        self.porta = self.porta if porta is None else porta
        if self.estado.carga in ("carregando", "descarregando"):
            self.estado.carga = "carregando" if self.aparelho.transporte == "cabo" else "descarregando"
        corpo = self.corpo()
        fio = self._novo_fio(self.aparelho.transporte)

        def responder(numero: int) -> tuple[bytes | None, float] | None:
            return self._responder(corpo, numero)

        def ouvir(tipo: str, dados: bytes) -> None:
            self._ao_escrever(Escrito(self.aparelho.lugar, time.monotonic(), tipo, dados))

        try:
            fio.ligar(corpo, self.endereco, self.porta, responder, ouvir)
        except BaseException:
            fio.desligar()
            raise
        self.fio = fio
        self._pare.clear()
        self._emissor = threading.Thread(target=self._emitir, name=f"bancada-{self.aparelho.lugar}", daemon=True)
        self._emissor.start()

    def desligar(self) -> None:
        self._pare.set()
        if self._emissor is not None:
            self._emissor.join(timeout=5.0)
        fio, self.fio = self.fio, None
        if fio is not None:
            fio.desligar()
        self._fila.clear()

    def _responder(self, corpo: Corpo, numero: int) -> tuple[bytes | None, float] | None:
        resposta = corpo.respostas.get(numero)
        dados = None if resposta is None else resposta.vestida(self.endereco)
        falha = self.falhas.respostas.get(numero, {"modo": "certa"})
        modo = falha["modo"]
        if modo == "muda":
            return None
        if modo == "ausente":
            return None, 0.0
        if modo == "curta" and dados is not None:
            dados = dados[:int(falha.get("bytes", 8))]
        if modo == "trocada" and dados is not None:
            dados = b"\x80" + dados[1:]
        return dados, float(falha.get("ms", 1000)) / 1000 if modo == "lenta" else 0.0

    def _emitir(self) -> None:
        proximo = time.monotonic()
        while not self._pare.wait(max(0.0, proximo - time.monotonic())):
            proximo = max(proximo + INTERVALO_S, time.monotonic() - INTERVALO_S)
            with self._trava:
                if not self._tocando:
                    self._seq += 1
                    self._sair(montar_miolo(self.aparelho.modelo, self.estado, self._seq,
                                            time.monotonic_ns() // 1000))
                self._escoar()

    def _escoar(self) -> None:
        while self._fila and self._fila[0][0] <= time.monotonic():
            self._mandar(self._fila.popleft()[1])

    def _mandar(self, quadro: bytes) -> None:
        self.saiu["mandados" if self.fio is not None and self.fio.mandar(quadro) else "recusados"] += 1

    def _sair(self, miolo: bytes) -> None:
        f, agora = self.falhas, time.monotonic()
        if f.silencio or agora < f.buraco_ate or self._seq % f.de_cada < f.perde:
            self.saiu["perdidos"] += 1
            return
        quadro = envelopar(self.aparelho.modelo, self.aparelho.transporte, miolo, self._seq)
        if f.crc_ruins > 0:
            f.crc_ruins -= 1
            quadro = quadro[:-1] + bytes([quadro[-1] ^ 0xFF])
        if f.atraso_s or self._fila:
            self._fila.append((agora + f.atraso_s, quadro))
        else:
            self._mandar(quadro)

    def tocar(self, trecho: Trecho, modelo: str) -> None:
        if (modelo == "dualshock4") != (self.aparelho.modelo == "dualshock4"):
            raise ValueError(f"a gravação é de {modelo} e o controle é {self.aparelho.modelo}")
        with self._trava:
            self._tocando = True
        inicio = time.monotonic()
        try:
            for quando_us, miolo in trecho.quadros:
                if self._pare.wait(max(0.0, inicio + quando_us / 1e6 - time.monotonic())):
                    return
                with self._trava:
                    self._seq += 1
                    self._sair(carimbar(modelo, miolo, self._seq, time.monotonic_ns() // 1000))
        finally:
            with self._trava:
                self._tocando = False


def fio_do_kernel(transporte: str) -> Fio:
    if transporte == "radio":
        return FioUhid()
    fio: Fio = importlib.import_module("bancada.som").FioDaPlaca()
    return fio


def portas_ocupadas(estado: Path = Path("/sys/devices/platform/vhci_hcd.0/status")) -> set[int]:
    try:
        linhas = [li.split() for li in estado.read_text(encoding="utf-8").splitlines()[1:]]
    except OSError:
        return set()
    return {int(c[1]) for c in linhas if c[0] == "hs" and c[2] != "004"}


def outra_porta(minha: int, usadas: set[int]) -> int:
    livres = set(range(PORTAS)) - usadas - portas_ocupadas() - {minha}
    if not livres:
        raise RuntimeError("nenhuma outra porta do vhci está livre")
    return max(livres, key=lambda p: (p % 2 != minha % 2, p))


def hidraw_do_endereco(endereco: str, raiz: Path = Path("/sys/class/hidraw")) -> str | None:
    for no in sorted(raiz.glob("hidraw*")):
        try:
            uevent = (no / "device" / "uevent").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if f"hid_uniq={endereco}" in uevent.lower().splitlines():
            return f"/dev/{no.name}"
    return None


def nos_de_entrada(hidraw: str, raiz: Path = Path("/sys/class/hidraw")) -> int:
    return len(list((raiz / Path(hidraw).name / "device" / "input").glob("input*/event*")))


class ControlesVirtuais:
    def __init__(self, novo_fio: Callable[[str], Fio] | None = None) -> None:
        self.controles: dict[int, ControleVirtual] = {}
        self._novo_fio = novo_fio
        self._fio: Callable[[str], Fio] = novo_fio or fio_do_kernel
        self._escritos: deque[Escrito] = deque(maxlen=200_000)
        self._no_kernel = False
        self._gestos: dict[str, Callable[[ControleVirtual, Passo], None]] = {
            "controle.botao": self._botao, "controle.eixo": self._eixo, "controle.gatilho": self._gatilho,
            "controle.toque": self._toque, "controle.giro": self._giro, "controle.aceleracao": self._aceleracao,
            "controle.bateria": self._bateria, "controle.fone": self._fone, "controle.mudo": self._mudo,
            "controle.solta": self._solta, "controle.gravacao": self._gravacao,
            "controle.sai": self._sai, "controle.volta": self._volta, "controle.buraco": self._buraco,
            "controle.silencio": self._silencio, "controle.perda": self._perda, "controle.atraso": self._atraso,
            "controle.crc_ruim": self._crc_ruim, "controle.resposta": self._resposta,
        }
        self.gestos = frozenset({*self._gestos, "controle.juntos", "controle.chega", "controle.pareia"})

    def montar(self, cenario: Cenario) -> None:
        if cenario.nivel not in ("simulado", "kernel"):
            raise ValueError(f"o controle virtual não serve ao nível {cenario.nivel}")
        self._no_kernel = cenario.nivel == "kernel" and self._novo_fio is None
        self._fio = self._novo_fio or (fio_do_kernel if self._no_kernel else lambda _t: FioSimulado())
        self._escritos.clear()
        _VIVOS.append(self)
        for aparelho in cenario.mesa:
            self._chega(aparelho)

    def _chega(self, aparelho: Aparelho) -> None:
        if aparelho.lugar in self.controles or not 1 <= aparelho.lugar <= 4:
            raise ValueError(f"a mesa tem até quatro lugares diferentes, veio o {aparelho.lugar}")
        if aparelho.gravacao:
            fita = ler_fita(GRAVACOES / aparelho.gravacao)
            if (fita.modelo, fita.transporte) != (aparelho.modelo, aparelho.transporte):
                raise ValueError(f"a gravação é de {fita.modelo} no {fita.transporte}, e o controle do lugar "
                                 f"{aparelho.lugar} é {aparelho.modelo} no {aparelho.transporte}")
        controle = self.controles[aparelho.lugar] = ControleVirtual(aparelho, self._fio, self._escritos.append)
        self._ligar(controle)

    def desmontar(self) -> None:
        try:
            for controle in self.controles.values():
                if controle.presente:
                    self._desligar(controle)
        finally:
            self.controles.clear()
            if self in _VIVOS:
                _VIVOS.remove(self)

    def escritos(self, desde: float = 0.0) -> Sequence[Escrito]:
        return tuple(e for e in tuple(self._escritos) if e.instante >= desde)

    def no_do(self, lugar: int) -> str | None:
        return hidraw_do_endereco(self.controles[lugar].endereco)

    def fazer(self, passo: Passo) -> None:
        if passo.faz not in self.gestos:
            raise ValueError(f"gesto desconhecido: {passo.faz}")
        if passo.faz == "controle.pareia":
            raise NotImplementedError("o rádio virtual já nasce pareado; quem pareia pelo BlueZ é o ar.pareia")
        if passo.faz == "controle.juntos":
            self._juntos(passo)
            return
        if passo.faz == "controle.chega":
            if passo.em is None:
                raise ValueError("controle.chega pede o lugar em «em»")
            self._chega(Aparelho(passo.em, **passo.valores))
            return
        for controle in self._quem(passo.em):
            self._gestos[passo.faz](controle, passo)

    def _quem(self, em: int | None) -> list[ControleVirtual]:
        return list(self.controles.values()) if em is None else [self.controles[em]]

    def _ligar(self, controle: ControleVirtual, porta: int | None = None, transporte: str = "") -> None:
        controle.ligar(porta, transporte)
        if self._no_kernel and not controle.falhas.respostas:
            self._esperar(controle, True)

    def _desligar(self, controle: ControleVirtual) -> None:
        controle.desligar()
        self._escritos.append(Escrito(controle.aparelho.lugar, time.monotonic(), "saiu", b""))
        if self._no_kernel:
            self._esperar(controle, False)

    def _esperar(self, controle: ControleVirtual, presente: bool) -> None:
        def chegou() -> bool:
            no = hidraw_do_endereco(controle.endereco)
            return nos_de_entrada(no) >= NOS_DE_ENTRADA if no and presente else (no is not None) == presente

        limite = time.monotonic() + ESPERA_DO_KERNEL_S
        while not chegou():
            if time.monotonic() > limite:
                raise TimeoutError(f"o kernel não {'criou' if presente else 'soltou'} o controle "
                                   f"{controle.aparelho.lugar} em {ESPERA_DO_KERNEL_S:.0f} s")
            time.sleep(0.02)

    def _segurar(self, controle: ControleVirtual, passo: Passo, muda: Callable[[Estado], None],
                 volta: Callable[[Estado], None], padrao_s: float = 0.0) -> None:
        with controle._trava:
            muda(controle.estado)
        por_s = passo.por_s or (0.0 if passo.valores.get("segura") else padrao_s)
        if por_s:
            time.sleep(por_s)
            with controle._trava:
                volta(controle.estado)

    def _botao(self, controle: ControleVirtual, passo: Passo) -> None:
        pedido = passo.valores["botao"]
        nomes = {pedido} if isinstance(pedido, str) else set(pedido)
        fora = nomes - botoes_do_modelo(controle.aparelho.modelo)
        if fora:
            raise ValueError(f"o {controle.aparelho.modelo} não tem {sorted(fora)}")
        fundo = {b[:2]: 255 for b in nomes & {"l2_btn", "r2_btn"}}

        def aperta(e: Estado) -> None:
            e.botoes |= nomes
            e.eixos.update(fundo)

        def solta(e: Estado) -> None:
            e.botoes -= nomes
            e.eixos.update(dict.fromkeys(fundo, 0))

        self._segurar(controle, passo, aperta, solta, TOQUE_CURTO_S)

    def _eixo(self, controle: ControleVirtual, passo: Passo, nomes: Sequence[str] = EIXOS[:4]) -> None:
        novos = {n: int(v) for n, v in passo.valores.items() if n != "segura"}
        if not novos or set(novos) - set(nomes) or any(not 0 <= v <= 255 for v in novos.values()):
            raise ValueError(f"{passo.faz} aceita {nomes} de 0 a 255, veio {dict(passo.valores)}")
        repouso = {n: Estado().eixos[n] for n in novos}
        self._segurar(controle, passo, lambda e: e.eixos.update(novos), lambda e: e.eixos.update(repouso))

    def _gatilho(self, controle: ControleVirtual, passo: Passo) -> None:
        self._eixo(controle, passo, EIXOS[4:])

    def _toque(self, controle: ControleVirtual, passo: Passo) -> None:
        dedos = [(int(x), int(y)) for x, y in passo.valores["dedos"]]
        altura = 942 if controle.aparelho.modelo == "dualshock4" else 1080
        if len(dedos) > 2 or any(not (0 <= x < 1920 and 0 <= y < altura) for x, y in dedos):
            raise ValueError(f"o toque tem até dois dedos dentro de 1920x{altura}: {dedos}")
        self._segurar(controle, passo, lambda e: setattr(e, "dedos", dedos), lambda e: setattr(e, "dedos", []))

    def _tres(self, controle: ControleVirtual, passo: Passo, campo: str) -> None:
        repouso = getattr(Estado(), campo)
        novo = tuple(int(passo.valores.get(n, r)) for n, r in zip("xyz", repouso, strict=True))
        struct.pack("<3h", *novo)
        self._segurar(controle, passo, lambda e: setattr(e, campo, novo), lambda e: setattr(e, campo, repouso))

    def _giro(self, controle: ControleVirtual, passo: Passo) -> None:
        self._tres(controle, passo, "giro")

    def _aceleracao(self, controle: ControleVirtual, passo: Passo) -> None:
        self._tres(controle, passo, "aceleracao")

    def _bateria(self, controle: ControleVirtual, passo: Passo) -> None:
        nivel, carga = int(passo.valores["nivel"]), str(passo.valores.get("carga", "descarregando"))
        if not 0 <= nivel <= 11 or carga not in CARGA:
            raise ValueError(f"a bateria vai de 0 a 11 e a carga é uma de {sorted(CARGA)}")
        with controle._trava:
            controle.estado.nivel, controle.estado.carga = nivel, carga

    def _fone(self, controle: ControleVirtual, passo: Passo) -> None:
        with controle._trava:
            controle.estado.fone = bool(passo.valores.get("fone", True))
            controle.estado.microfone = bool(passo.valores.get("microfone", False))

    def _mudo(self, controle: ControleVirtual, passo: Passo) -> None:
        with controle._trava:
            controle.estado.mudo = bool(passo.valores.get("mudo", True))

    def _solta(self, controle: ControleVirtual, passo: Passo) -> None:
        with controle._trava:
            atual, novo = controle.estado, Estado()
            controle.estado = replace(novo, nivel=atual.nivel, carga=atual.carga, fone=atual.fone,
                                      microfone=atual.microfone, mudo=atual.mudo)

    def _gravacao(self, controle: ControleVirtual, passo: Passo) -> None:
        fita = ler_fita(GRAVACOES / str(passo.valores.get("arquivo") or controle.aparelho.gravacao))
        controle.tocar(fita.trechos[str(passo.valores["trecho"])], fita.modelo)

    def _sai(self, controle: ControleVirtual, passo: Passo) -> None:
        self._desligar(controle)

    def portas_do_cabo(self) -> set[int]:
        return {c.porta for c in self.controles.values() if c.aparelho.transporte == "cabo"}

    def _volta(self, controle: ControleVirtual, passo: Passo) -> None:
        qual = passo.valores.get("porta", "mesma")
        if qual not in ("mesma", "outra"):
            raise ValueError(f"a porta é «mesma» ou «outra», veio {qual!r}")
        porta, vinha = controle.porta, controle.aparelho.transporte
        vai = str(passo.valores.get("transporte", ""))
        if (vai or vinha) == "cabo" and (qual == "outra" or (vinha == "radio" and porta in portas_ocupadas())):
            porta = outra_porta(controle.porta, self.portas_do_cabo())
        self._ligar(controle, porta, vai)

    def _juntos(self, passo: Passo) -> None:
        quais = [self.controles[int(n)] for n in passo.valores.get("quais", self.controles)]
        largada = threading.Barrier(len(quais))
        erros: list[BaseException] = []

        def chegar(controle: ControleVirtual) -> None:
            try:
                largada.wait(timeout=5.0)
                self._volta(controle, Passo("controle.volta"))
            except BaseException as exc:
                erros.append(exc)

        fios = [threading.Thread(target=chegar, args=(c,), daemon=True) for c in quais]
        for fio in fios:
            fio.start()
        for fio in fios:
            fio.join()
        if erros:
            raise erros[0]

    def _buraco(self, controle: ControleVirtual, passo: Passo) -> None:
        controle.falhas.buraco_ate = time.monotonic() + float(passo.valores["ms"]) / 1000

    def _silencio(self, controle: ControleVirtual, passo: Passo) -> None:
        controle.falhas.silencio = bool(passo.valores.get("liga", True))

    def _perda(self, controle: ControleVirtual, passo: Passo) -> None:
        perde, de_cada = int(passo.valores["perde"]), int(passo.valores["de_cada"])
        if not 0 <= perde <= de_cada or de_cada < 1:
            raise ValueError(f"perde {perde} de cada {de_cada} não existe")
        with controle._trava:
            controle.falhas.perde, controle.falhas.de_cada = perde, de_cada

    def _atraso(self, controle: ControleVirtual, passo: Passo) -> None:
        controle.falhas.atraso_s = float(passo.valores["ms"]) / 1000

    def _crc_ruim(self, controle: ControleVirtual, passo: Passo) -> None:
        if controle.aparelho.transporte != "radio":
            raise ValueError("o relatório do cabo não tem CRC")
        controle.falhas.crc_ruins = int(passo.valores.get("quantos", 1))

    def _resposta(self, controle: ControleVirtual, passo: Passo) -> None:
        modo = passo.valores["modo"]
        if modo not in MODOS_DE_RESPOSTA:
            raise ValueError(f"a resposta é uma de {MODOS_DE_RESPOSTA}, veio {modo!r}")
        numero = int(str(passo.valores["id"]), 16)
        if modo == "certa":
            controle.falhas.respostas.pop(numero, None)
        else:
            controle.falhas.respostas[numero] = dict(passo.valores)


_VIVOS: list[ControlesVirtuais] = []


def na_mesa() -> ControlesVirtuais | None:
    return _VIVOS[-1] if _VIVOS else None


def endereco_na_mesa(lugar: int) -> str:
    controle = mesa.controles.get(lugar) if (mesa := na_mesa()) else None
    return controle.endereco if controle else endereco_do_lugar(lugar)


def escritos(desde: float = 0.0) -> Sequence[Escrito]:
    mesa = na_mesa()
    return mesa.escritos(desde) if mesa else ()


ESTIMULOS = (ControlesVirtuais,)
