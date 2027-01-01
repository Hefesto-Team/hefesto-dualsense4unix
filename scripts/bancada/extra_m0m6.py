from __future__ import annotations

import contextlib
import ctypes
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, ClassVar

if __name__ == "__main__":
    sys.path[:0] = [str(Path(__file__).resolve().parents[1])]

from bancada import casa, controle, jogo, pedidos, tela
from bancada.contrato import MODULOS_DA_ARVORE, RAIZ, Cenario, Leitura, Passo

NOME_DO_DISCO = "bancada-fria"
TAMANHO_DO_DISCO = 512 << 20
ESFRIADAS = {"produto": RAIZ / "src", "pacotes": Path("/tmp/pacotes")}
FASE = re.compile(r"\bpartida_fase\b.*\bnome=(\w+)")
PASSO_DA_MEDIDA_S = 0.5
PRAZO_DOS_PADS_S = 8.0
PADS_NA_MESA = range(2, 5)
ASSENTA_S = 1.0
CUTUCA_DEPOIS_S = 3.0
PERFIS = casa.LAR / casa.DO_LAR[0] / "profiles"

NINTENDO, PRO = 0x057E, 0x2009
NOME_DO_PRO = "Pro Controller"
DE_ENTRADA_DO_PRO, DE_SAIDA_DO_PRO = {0x21: 48, 0x30: 48}, {0x01: 48, 0x10: 48}
COMPASSO_DO_PRO_S = 0.011
NOS_DO_PRO = 2
MEIO, FOLGA = bytes.fromhex("000880"), bytes.fromhex("000770")
SPI = {0x603D: FOLGA + MEIO + FOLGA, 0x6046: MEIO + FOLGA + FOLGA,
       0x6020: struct.pack("<12h", 0, 0, 0, *[16384] * 3, 0, 0, 0, *[13371] * 3)}


class Caderno:
    visto: ClassVar[list[Leitura]] = []
    dito: ClassVar[list[str]] = []

    @classmethod
    def zerar(cls) -> None:
        cls.visto, cls.dito = [], []

    @classmethod
    def anotar(cls, canal: str, valor: Any, em: int | None = None, cru: str = "") -> None:
        cls.visto.append(Leitura(canal, em, valor, time.monotonic()))
        cls.dito.append(f"{canal} {valor!r} {cru[:4000]}".rstrip())


def descritor_do_pro() -> bytes:
    corpo = b"\x05\x01\x09\x05\xa1\x01\x06\x01\xff\x15\x00\x26\xff\x00\x75\x08"
    for tabela, item in ((DE_ENTRADA_DO_PRO, 0x81), (DE_SAIDA_DO_PRO, 0x91)):
        for numero, tamanho in tabela.items():
            corpo += bytes([0x85, numero, 0x09, numero, 0x95, tamanho, item, 0x02])
    return corpo + b"\xc0"


def par_de_doze(x: int, y: int) -> bytes:
    return bytes([x & 0xFF, (x >> 8) | ((y & 0x0F) << 4), y >> 4])


class ProDeMentira:
    def __init__(self, lugar: int) -> None:
        self.endereco = controle.endereco_do_lugar(lugar)
        self.eixos = {"lx": 0x800, "ly": 0x800, "rx": 0x800, "ry": 0x800}
        self.calado = False
        self._pare = threading.Event()
        self._trava = threading.Lock()
        self._vez = 0
        self._fd = -1
        self._fios: list[threading.Thread] = []

    def cabeca(self, numero: int) -> bytes:
        self._vez = (self._vez + 1) & 0xFF
        e = self.eixos
        return (bytes([numero, self._vez, 0x80, 0, 0, 0]) + par_de_doze(e["lx"], e["ly"])
                + par_de_doze(e["rx"], e["ry"]) + b"\0")

    def estado(self) -> bytes:
        return self.cabeca(0x30) + struct.pack("<6h", 0, 0, 4096, 0, 0, 0) * 3

    def resposta(self, saida: bytes) -> bytes | None:
        if len(saida) < 11 or saida[0] != 0x01:
            return None
        qual, dados = saida[10], saida[11:]
        volta = b""
        if qual == 0x02:
            volta = b"\x04\x33\x03\x02" + bytes.fromhex(self.endereco.replace(":", "")) + b"\x01\x01"
        elif qual == 0x10:
            onde, quanto = struct.unpack_from("<IB", dados)
            volta = dados[:5] + SPI.get(onde, b"\xff" * quanto)[:quanto]
        return (self.cabeca(0x21) + bytes([0x90 if volta else 0x80, qual]) + volta).ljust(49, b"\0")

    def ligar(self) -> None:
        controle.exigir_a_vm()
        subprocess.run(["modprobe", "-a", "uhid", "hid_nintendo"], check=True)
        descritor = descritor_do_pro()
        self._fd = os.open("/dev/uhid", os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        os.write(self._fd, struct.pack(
            "<I128s64s64sHHIIII", controle.FioUhid.CRIAR, NOME_DO_PRO.encode(),
            controle.ADAPTADORES[0].encode(), self.endereco.encode(), len(descritor),
            controle.BARRAMENTO["radio"], NINTENDO, PRO, 0x0100, 0) + descritor)
        self._fios = [threading.Thread(target=alvo, name="bancada-pro", daemon=True)
                      for alvo in (self._ouvir, self._emitir)]
        for fio in self._fios:
            fio.start()
        casa.esperar(lambda: self.nos() >= NOS_DO_PRO, 20.0, "o Pro de mentira no kernel")

    def nos(self) -> int:
        no = controle.hidraw_do_endereco(self.endereco)
        return controle.nos_de_entrada(no) if no else 0

    def desligar(self) -> None:
        self._pare.set()
        for fio in self._fios:
            fio.join(timeout=2.0)
        if self._fd >= 0:
            os.write(self._fd, struct.pack("<I", controle.FioUhid.DESTRUIR))
            os.close(self._fd)
            self._fd = -1

    def _entrar(self, quadro: bytes) -> None:
        with self._trava:
            os.write(self._fd, struct.pack("<IH", controle.FioUhid.ENTRADA, len(quadro)) + quadro)

    def _emitir(self) -> None:
        while not self._pare.wait(COMPASSO_DO_PRO_S):
            if not self.calado:
                self._entrar(self.estado())

    def _ouvir(self) -> None:
        while not self._pare.wait(0.001):
            try:
                cru = os.read(self._fd, controle.FioUhid.TAMANHO)
            except BlockingIOError:
                continue
            tipo = int.from_bytes(cru[:4], "little")
            if tipo == controle.FioUhid.SAIDA:
                volta = self.resposta(cru[4:4 + int.from_bytes(cru[4100:4102], "little")])
                if volta is not None and not self.calado:
                    self._entrar(volta)
            elif tipo == controle.FioUhid.PEDIDO:
                pedido = struct.unpack_from("<I", cru, 4)[0]
                with self._trava:
                    os.write(self._fd, struct.pack("<IIHH", controle.FioUhid.RESPOSTA, pedido, 5, 0))


class DiscoFrio:
    def __init__(self) -> None:
        self._voltas: dict[str, tuple[str, Path]] = {}
        self._montados: list[Path] = []

    def esfriar(self, atrasos: Mapping[str, int]) -> None:
        casa.exigir_a_vm()
        for qual, ms in atrasos.items():
            self._uma(qual, ESFRIADAS[qual], ms)
        Path("/proc/sys/vm/drop_caches").write_text("3", encoding="ascii")

    def _uma(self, qual: str, pasta: Path, ms: int) -> None:
        nome = f"{NOME_DO_DISCO}-{qual}"
        imagem = Path("/tmp") / f"{nome}.img"
        with imagem.open("wb") as aberta:
            aberta.truncate(TAMANHO_DO_DISCO)
        casa.rodar("mkfs.ext4", "-q", "-O", "^has_journal", "-d", str(pasta), str(imagem))
        volta = casa.rodar("losetup", "--find", "--show", str(imagem)).strip()
        self._voltas[nome] = (volta, imagem)
        casa.rodar("modprobe", "dm-delay")
        casa.rodar("dmsetup", "create", nome, "--table",
                   f"0 {TAMANHO_DO_DISCO // 512} delay {volta} 0 {ms}")
        casa.rodar("mount", "-o", "ro", f"/dev/mapper/{nome}", str(pasta))
        self._montados.append(pasta)

    def esquentar(self) -> None:
        for em in reversed(self._montados):
            casa.rodar("umount", "-l", str(em), checar=False)
        self._montados.clear()
        for nome, (volta, imagem) in self._voltas.items():
            casa.rodar("dmsetup", "remove", "--deferred", nome, checar=False)
            casa.rodar("losetup", "-d", volta, checar=False)
            imagem.unlink(missing_ok=True)
        self._voltas.clear()


def fase_da_linha(texto: str) -> str:
    achou = FASE.search(texto)
    return achou.group(1) if achou else ""


def nasceu_em() -> float:
    return int(casa.do_servico("show", casa.UNIDADE, "-p", "ExecMainStartTimestampMonotonic",
                               "--value")) / 1e6


def gastos(pid: str, raiz: Path = Path("/proc")) -> dict[str, float]:
    quanto: dict[str, float] = {}
    for fio in (raiz / pid / "task").iterdir():
        try:
            nome, resto = (fio / "stat").read_text(encoding="utf-8").split("(", 1)[1].rsplit(")", 1)
        except OSError:
            continue
        campos = resto.split()
        quanto[f"{nome} {fio.name}"] = (int(campos[11]) + int(campos[12])) / os.sysconf("SC_CLK_TCK")
    return quanto


def acordadas(pid: str, raiz: Path = Path("/proc")) -> dict[str, int]:
    quantas: dict[str, int] = {}
    for fio in (raiz / pid / "task").iterdir():
        with contextlib.suppress(OSError):
            quantas[fio.name] = int(ACORDOU.findall((fio / "status").read_text(encoding="utf-8"))[0])
    return quantas


def medir_a_unidade(por_s: float) -> None:
    pid = casa.propriedades()["MainPID"]
    inicio, antes, dormindo, pico, passou = time.monotonic(), gastos(pid), acordadas(pid), 0, 0.0
    while passou < por_s:
        pico = max(pico, len(os.listdir(f"/proc/{pid}/task")))
        time.sleep(PASSO_DA_MEDIDA_S)
        passou = time.monotonic() - inicio
    por_fio = {nome: 100 * (quanto - antes.get(nome, 0.0)) / passou for nome, quanto in gastos(pid).items()}
    vezes = {fio: (n - dormindo.get(fio, 0)) / passou for fio, n in acordadas(pid).items()}
    nomes = {chave.rsplit(" ", 1)[1]: chave for chave in antes}
    Caderno.anotar("unidade.laco_acorda_por_s", round(vezes[pid], 1), cru=", ".join(
        f"{nomes.get(fio, fio)} {n:.1f}" for fio, n in sorted(vezes.items(), key=lambda par: -par[1])[:12]))
    maiores = sorted(por_fio.items(), key=lambda par: -par[1])[:6]
    Caderno.anotar("unidade.cpu_media", round(sum(por_fio.values()), 3),
                   cru=f"em {passou:.0f} s: " + ", ".join(f"{n} {q:.2f}" for n, q in maiores))
    Caderno.anotar("unidade.fios_pico", pico)


def perfil_ativo(pasta: Path, nome: str) -> Path:
    for arquivo in sorted(pasta.glob("*.json")):
        if json.loads(arquivo.read_text(encoding="utf-8")).get("name") == nome:
            return arquivo
    raise LookupError(f"o perfil ativo «{nome}» não tem arquivo")


def mudar_o_perfil(valores: Mapping[str, Any]) -> None:
    estado = pedidos.pedir_ao_servico("daemon.state_full", {})
    nome = str(estado["result"]["active_profile"])
    arquivo = perfil_ativo(PERFIS, nome)
    cru = json.loads(arquivo.read_text(encoding="utf-8"))
    cru[str(valores["campo"])] = valores["valor"]
    arquivo.write_text(json.dumps(cru, ensure_ascii=False, indent=2), encoding="utf-8")
    corpo = pedidos.pedir_ao_servico("profile.switch", {"name": nome})
    Caderno.anotar("perfil.aceito", "result" in corpo, cru=json.dumps(corpo, ensure_ascii=False))


def os_nos() -> str:
    return Path("/proc/bus/input/devices").read_text(encoding="utf-8")


def pads_por_nascimento(texto: str, nome: Callable[[str], str] = jogo.nome_do_no) -> list[tuple[int, int, int | None]]:
    achados = []
    for bloco in texto.split("\n\n"):
        nasceu = re.search(r"^S: Sysfs=.*/input(\d+)$", bloco, re.M)
        evento = re.search(r"^H: Handlers=(?=.*\bjs\d).*\bevent(\d+)", bloco, re.M)
        dito = re.search(r'^N: Name="(.*)"$', bloco, re.M)
        if not (nasceu and evento and dito) or dito[1].endswith(("Motion Sensors", "Touchpad")):
            continue
        chamado = dito[1] if "Hefesto" in dito[1] else nome(f"event{evento[1]}")
        if not jogo.por_ultimo(chamado):
            achados.append((int(nasceu[1]), int(evento[1]), jogo.numero_do_nome(chamado)))
    return sorted(achados)


def pads_na_ordem(texto: str) -> bool:
    pads = pads_por_nascimento(texto)
    eventos, numeros = [evento for _, evento, _ in pads], [numero for *_, numero in pads if numero is not None]
    return eventos == sorted(eventos) and numeros == sorted(set(numeros))


def cutucar(pasta: Path) -> None:
    sinal = pasta / "bancada-reler"
    sinal.touch()
    sinal.unlink()


def ir_e_voltar(vezes: int, pede: Callable[[Passo], None], le: Callable[[], str]) -> tuple[int, int]:
    trocadas = medidas = 0
    esperar_ate(PRAZO_DOS_PADS_S, lambda: len(pads_por_nascimento(le())) in PADS_NA_MESA)
    time.sleep(ASSENTA_S)
    quantos = len(pads_por_nascimento(le()))
    for _ in range(vezes):
        pede(Passo("servico.modo", None, {"modo": "xbox"}))
        esperar_ate(PRAZO_DOS_PADS_S, lambda: len(pads_por_nascimento(le())) == quantos)
        time.sleep(ASSENTA_S)
        texto = le()
        if quantos in PADS_NA_MESA and len(pads_por_nascimento(texto)) == quantos:
            medidas += 1
            trocadas += not pads_na_ordem(texto)
        pede(Passo("servico.modo", None, {"modo": "dualsense"}))
        time.sleep(ASSENTA_S)
    return trocadas, medidas


LANCADOR = casa.LAR / ".local/bin/hefesto-dualsense4unix-gui"
TELA_DE_MENTIRA = ":77"
JANELA_S = 40.0
MEXEU_NO_LUGAR, TROCOU_DE_UMA_VEZ = 0x002 | 0x100 | 0x200, 0x080
CORPO_DO_INOTIFY = struct.Struct("iIII")
ENTRADAS = Path("/boot/loader/entries")
ACORDOU = re.compile(r"^voluntary_ctxt_switches:\s+(\d+)", re.M)
CHEGADA_S, SAIDA_S = 15.0, 15.0
KERNEL_DE_MENTIRA = "0.0.0-bancada"
PLUGIN = Path("/etc/kernel/install.d/90-loaderentry.install")
ESCREVE_A_ENTRADA = """#!/bin/sh
[ "$1" = add ] && [ "$KERNEL_INSTALL_LAYOUT" = bls ] || exit 0
E="$KERNEL_INSTALL_BOOT_ROOT/loader/entries"
mkdir -p "$E"
printf 'title bancada\\nversion %s\\noptions %s\\n' "$2" "$(cat /etc/kernel/cmdline)" > "$E/$KERNEL_INSTALL_ENTRY_TOKEN-$2.conf"
"""
OBRA = Path("/tmp/pacote-m0m6")
DE_LADO = Path("/tmp/de-lado-m0m6")
DO_PACOTE = "hefesto-dualsense4unix"
DO_BROKER = ("hefesto-hidraw-broker.socket", "hefesto-hidraw-broker.service")
NO_CAMINHO = (Path("/etc/udev/rules.d"), Path("/usr/local/lib/hefesto-dualsense4unix"),
              *(Path("/etc/systemd/system") / x for x in DO_BROKER),
              casa.LAR / ".config/systemd/user", casa.LAR / ".local/bin/hefesto-dualsense4unix")
CITADO = re.compile(r'(?:TEST==|RUN\+=)"(/usr/[^\s"]+)')
SCRIPT_DO_RADIO = "bt_active_mode.sh"


def esperar_ate(prazo_s: float, chegou: Callable[[], bool]) -> bool:
    fim = time.monotonic() + prazo_s
    while not (veio := chegou()) and time.monotonic() < fim:
        time.sleep(0.1)
    return veio


def chegar_e_sair(vezes: int, nasce: Callable[[], ProDeMentira], pads: Callable[[], int]) -> int:
    viraram, de_antes = 0, pads()
    for vez in range(vezes):
        pro = nasce()
        pro.ligar()
        try:
            viraram += esperar_ate(CHEGADA_S, lambda: pads() > de_antes)
        finally:
            pro.desligar()
        if not esperar_ate(SAIDA_S, lambda: pads() == de_antes):
            raise RuntimeError(f"na chegada {vez + 1}, o pad do controle de fora não saiu com ele")
        time.sleep(ASSENTA_S)
    return viraram


def opcoes_das_entradas(pasta: Path = ENTRADAS) -> list[list[str]]:
    return [linha.split()[1:] for conf in sorted(pasta.glob("*.conf"))
            for linha in conf.read_text(encoding="utf-8").splitlines() if linha.startswith("options ")]


def com_os_parametros(entradas: Sequence[Sequence[str]]) -> int:
    return sum("quiet" in e and "usbcore.autosuspend=-1" in e and any(t.startswith("usbcore.quirks=") for t in e)
               for e in entradas)


def preparar_o_boot() -> None:
    for do_outro in (Path("/etc/default/grub"), Path("/etc/kernelstub")):
        if do_outro.exists():
            shutil.move(do_outro, do_outro.with_name(f"{do_outro.name}.de-lado"))
    modulo = Path("/usr/lib/modules") / KERNEL_DE_MENTIRA
    for arquivo, texto in ((Path("/etc/kernel/cmdline"), "quiet\n"), (Path("/etc/kernel/entry-token"), "bancada\n"),
                           (Path("/etc/kernel/install.conf"), "layout=bls\nBOOT_ROOT=/boot\n"),
                           (modulo / "vmlinuz", "bancada"), (PLUGIN, ESCREVE_A_ENTRADA)):
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")
    PLUGIN.chmod(0o755)
    Caderno.dito.append(casa.rodar("kernel-install", "add", KERNEL_DE_MENTIRA, str(modulo / "vmlinuz")))


def sem_script(regras: Mapping[str, str], existe: Callable[[str], bool]) -> list[str]:
    return sorted({f"{nome}: {alvo}" for nome, texto in regras.items() for alvo in CITADO.findall(texto)
                   if not existe(alvo)})


def conferir_o_modulo(do_dpkg: str) -> None:
    lista = (Path(os.environ["BANCADA_SAIDA"]) / MODULOS_DA_ARVORE).read_text(encoding="utf-8").splitlines()
    da_arvore = next((x.split("\t")[1] for x in lista if x.startswith("usb_f_hid\t")), "")
    instalado = casa.rodar("modinfo", "-F", "srcversion", "usb_f_hid", checar=False).strip()
    if not da_arvore or instalado != da_arvore:
        raise RuntimeError(f"o pacote deixou o usb_f_hid {instalado or 'sem módulo'}, e o da árvore é "
                           f"{da_arvore or 'desconhecido'}: {do_dpkg[-600:]}")


class PacoteDebian:
    def __init__(self) -> None:
        self._posto = False

    def instalar(self) -> None:
        shutil.copytree(RAIZ, OBRA, symlinks=True)
        ambiente = {"PIP_NO_INDEX": "1", "PIP_FIND_LINKS": "/tmp/pacotes/rodas", "HOME": "/root", "LANG": "C.UTF-8",
                    "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"}
        for comando in (("git", "init", "-q"), ("git", "add", "-A", "-f", "assets"), ("bash", "scripts/build_deb.sh")):
            feito = subprocess.run(comando, cwd=OBRA, env=ambiente, capture_output=True, text=True, check=False)
            if feito.returncode:
                raise RuntimeError(f"{comando[:2]} saiu com {feito.returncode}: {(feito.stderr + feito.stdout)[-600:]}")
        self._posto = True
        casa.rodar("systemctl", "stop", *DO_BROKER)
        for alvo in NO_CAMINHO:
            if alvo.exists():
                guardado = DE_LADO / str(alvo).lstrip("/")
                guardado.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(alvo, guardado)
        Path("/etc/udev/rules.d").mkdir(exist_ok=True)
        casa.rodar("systemctl", "daemon-reload")
        dito = casa.rodar("sh", "-c", 'exec dpkg -i --force-depends "$@" 2>&1', "dpkg",
                          *map(str, (OBRA / "dist").glob("*.deb")), prazo_s=300)
        Caderno.dito.append(dito)
        conferir_o_modulo(dito)
        casa.do_servico("daemon-reload")

    def tirar(self) -> None:
        if not self._posto:
            return
        casa.do_servico("stop", casa.UNIDADE, checar=False)
        casa.rodar("dpkg", "-P", "--force-depends", DO_PACOTE, checar=False, prazo_s=300)
        for alvo in NO_CAMINHO:
            guardado = DE_LADO / str(alvo).lstrip("/")
            if guardado.exists():
                if alvo.is_dir():
                    shutil.rmtree(alvo)
                shutil.move(guardado, alvo)
        casa.rodar("systemctl", "daemon-reload")
        casa.rodar("systemctl", "start", DO_BROKER[0])
        casa.do_servico("daemon-reload")
        casa.rodar("udevadm", "control", "--reload-rules")
        shutil.rmtree(OBRA, ignore_errors=True)
        self._posto = False


def regras_do_pacote() -> dict[str, str]:
    donos = casa.rodar("dpkg", "-L", DO_PACOTE, checar=False).splitlines()
    return {Path(x).name: Path(x).read_text(encoding="utf-8") for x in donos
            if x.startswith("/usr/lib/udev/rules.d/") and x.endswith(".rules")}


def controles_com_a_regra() -> int:
    achou = 0
    for no in Path("/sys/bus/hid/devices").glob("0005:*"):
        dito = casa.rodar("udevadm", "test", "--action=add", str(no), checar=False)
        achou += any(SCRIPT_DO_RADIO in x and "run" in x.lower() for x in dito.splitlines())
    return achou


def do_pacote_no_ar() -> int:
    pid = casa.propriedades().get("MainPID", "0")
    return int(pid != "0" and "/opt/hefesto-dualsense4unix/" in
               Path(f"/proc/{pid}/cmdline").read_text(encoding="utf-8", errors="replace"))


def eventos(cru: bytes) -> list[tuple[int, str]]:
    achados, onde = [], 0
    while onde < len(cru):
        _fio, mascara, _par, tamanho = CORPO_DO_INOTIFY.unpack_from(cru, onde)
        onde += CORPO_DO_INOTIFY.size
        achados.append((mascara, cru[onde:onde + tamanho].rstrip(b"\0").decode()))
        onde += tamanho
    return achados


def janelas_a_vista() -> int:
    achadas = subprocess.run(["xdotool", "search", "--onlyvisible", "--class", "hefesto"], check=False, capture_output=True,
                             env={**os.environ, "DISPLAY": TELA_DE_MENTIRA})
    return len(achadas.stdout.split())


class ProgramaEmLaco:
    def __init__(self) -> None:
        self._tela: subprocess.Popen[bytes] | None = None
        self._olho = -1
        self._fim = threading.Event()
        self._fios: list[threading.Thread] = []
        self.por_cima = self.trocas = self.abertas = self.recusadas = self.na_tela = 0
        self.vistos: set[int] = set()

    def comecar(self, vezes: int, espera_s: float) -> None:
        self._tela = subprocess.Popen(["Xvfb", TELA_DE_MENTIRA, "-screen", "0", "1280x800x24", "-extension", "GLX"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        libc = ctypes.CDLL(None, use_errno=True)
        self._olho = libc.inotify_init1(os.O_NONBLOCK)
        libc.inotify_add_watch(self._olho, os.fsencode(LANCADOR.parent), MEXEU_NO_LUGAR | TROCOU_DE_UMA_VEZ)
        self._fios = [threading.Thread(target=self._vigiar, daemon=True),
                      threading.Thread(target=self._abrir, args=(vezes, espera_s), daemon=True)]
        for fio in self._fios:
            fio.start()

    def parar(self) -> None:
        self._fim.set()
        for fio in self._fios:
            fio.join(5)
        if self._tela is not None:
            self._tela.kill()
            self._tela.wait()
            os.close(self._olho)
            self._tela = None

    def _vigiar(self) -> None:
        while not self._fim.wait(0.02):
            with contextlib.suppress(BlockingIOError):
                self.somar(eventos(os.read(self._olho, 65536)))
            for pasta in Path("/proc").glob("[0-9]*"):
                try:
                    if b"scripts/abrir_interface.py" in (pasta / "cmdline").read_bytes():
                        self.vistos.add(int(pasta.name))
                except OSError:
                    continue

    def somar(self, lidos: Sequence[tuple[int, str]]) -> None:
        for mascara, nome in lidos:
            if nome == LANCADOR.name:
                self.trocas += bool(mascara & TROCOU_DE_UMA_VEZ)
                self.por_cima += bool(mascara & MEXEU_NO_LUGAR)

    def _abrir(self, vezes: int, espera_s: float) -> None:
        ambiente = {"HOME": str(casa.LAR), "USER": casa.QUEM, "XDG_RUNTIME_DIR": str(casa.CORRIDA), "LANG": "C.UTF-8",
                    "DISPLAY": TELA_DE_MENTIRA, "GDK_BACKEND": "x11", "PATH": "/usr/bin:/bin",
                    "DBUS_SESSION_BUS_ADDRESS": f"unix:path={casa.CORRIDA}/bus"}
        for _ in range(vezes):
            if self._fim.wait(espera_s):
                return
            try:
                subprocess.run([str(LANCADOR)], user=casa.QUEM, group=casa.QUEM, env=ambiente, check=False,
                               cwd=casa.LAR, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.abertas += 1
                self.na_tela += esperar_ate(JANELA_S, lambda: self._fim.is_set() or janelas_a_vista() > 0) and not self._fim.is_set()
            except OSError as erro:
                self.recusadas += 1
                Caderno.dito.append(f"o lançador não abriu: {erro}")


class ExtrasDoKernel:
    def __init__(self) -> None:
        self._disco = DiscoFrio()
        self._pros: dict[int, ProDeMentira] = {}
        self._pacote = PacoteDebian()
        self._programa = ProgramaEmLaco()
        self._faz: dict[str, Callable[[Passo], None]] = {
            "disco.esfria": lambda p: self._disco.esfriar(p.valores),
            "unidade.mede": lambda p: medir_a_unidade(p.por_s),
            "perfil.muda": lambda p: mudar_o_perfil(p.valores),
            "externo.chega": self._chega, "externo.eixo": self._eixo,
            "externo.silencio": self._silencio, "externo.vaivem": self._chegadas, "pads.vaivem": self._vaivem,
            "boot.prepara": lambda p: preparar_o_boot(),
            "pacote.instala": lambda p: self._pacote.instalar(),
            "programa.abre": self._abre, "programa.para": self._fecha,
        }
        self.gestos = frozenset(self._faz)

    def montar(self, cenario: Cenario) -> None:
        Caderno.zerar()

    def fazer(self, passo: Passo) -> None:
        casa.exigir_a_vm()
        self._faz[passo.faz](passo)

    def desmontar(self) -> None:
        for pro in self._pros.values():
            pro.desligar()
        self._pros.clear()
        self._disco.esquentar()
        self._programa.parar()
        self._pacote.tirar()

    def _abre(self, passo: Passo) -> None:
        self._programa = ProgramaEmLaco()
        self._programa.comecar(int(passo.valores.get("vezes", 5)), float(passo.valores.get("espera_s", 5)))

    def _fecha(self, passo: Passo) -> None:
        self._programa.parar()
        for nome in ("abertas", "na_tela", "recusadas", "trocas", "por_cima"):
            Caderno.anotar(f"programa.{nome}", getattr(self._programa, nome))
        Caderno.anotar("programa.nascidos", len(self._programa.vistos))

    def _vaivem(self, passo: Passo) -> None:
        trocadas, medidas = ir_e_voltar(int(passo.valores.get("vezes", 8)), pedidos.Pedidos().fazer,
                                        os_nos)
        Caderno.anotar("pads.trocados", trocadas)
        Caderno.anotar("pads.medidos", medidas)

    def _chega(self, passo: Passo) -> None:
        lugar = int(passo.em or 1)
        pro = self._pros[lugar] = ProDeMentira(lugar)
        pro.ligar()
        if passo.valores.get("cutuca"):
            time.sleep(CUTUCA_DEPOIS_S)
            cutucar(Path("/dev/input"))

    def _chegadas(self, passo: Passo) -> None:
        vezes = int(passo.valores.get("vezes", 4))
        viraram = chegar_e_sair(vezes, lambda: ProDeMentira(int(passo.em or 2)), lambda: len(pads_por_nascimento(os_nos())))
        Caderno.anotar("externo.chegadas", vezes)
        Caderno.anotar("externo.viraram", viraram)

    def _eixo(self, passo: Passo) -> None:
        self._pros[int(passo.em or 1)].eixos.update({n: int(v) for n, v in passo.valores.items()})

    def _silencio(self, passo: Passo) -> None:
        self._pros[int(passo.em or 1)].calado = bool(passo.valores.get("liga", True))


PADS_DE_AGORA = frozenset({"pads.na_ordem", "pads.nos", "pads.quantos"})
DO_PROGRAMA = frozenset(f"programa.{x}" for x in ("abertas", "na_tela", "recusadas", "trocas", "por_cima", "nascidos"))
DA_JANELA = frozenset(f"janela.{x}" for x in (
    "andou_px", "andou_na_foto", "mudou_fora", "foco", "exemplos_vivo", "exemplos_calado", "amostras", "com_dado", "na_espera",
    "criar_perfis", "quais", "mudou_onde", "parou_px", "esquerda_px", "direita_px", "pontas_solto", *(f"{p}_{q}" for p in ("em", "briga", "dito", "pintadas", "livre") for q in ("5", "2_4")),
    *(f"{p}_{q}" for p in ("texto", "mapa", "vao") for q in ("px", "foto", "solto"))))
DE_AGORA: dict[str, Callable[[], int]] = {
    "boot.entradas": lambda: len(opcoes_das_entradas()),
    "boot.entradas_certas": lambda: com_os_parametros(opcoes_das_entradas()),
    "regras.do_pacote": lambda: len(regras_do_pacote()),
    "regras.sem_script": lambda: len(sem_script(regras_do_pacote(), lambda x: Path(x).exists())),
    "regras.no_radio": controles_com_a_regra,
    "pacote.no_ar": do_pacote_no_ar,
}


class OlhosDoGrupo:
    canais = frozenset({"partida.fase", "partida.levou_s", "unidade.laco_acorda_por_s", "unidade.cpu_media", "unidade.fios_pico",
                        "perfil.aceito", "pads.trocados", "pads.medidos", "externo.chegadas", "externo.viraram", *PADS_DE_AGORA,
                        *DO_PROGRAMA, *DE_AGORA, *DA_JANELA})

    def __init__(self) -> None:
        self._casa: casa.OlhoDaCasa | None = None

    def comecar(self, cenario: Cenario) -> None:
        if cenario.nivel == "kernel":
            self._casa = casa.OlhoDaCasa()
            self._casa.comecar(cenario)

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if canal in DE_AGORA:
            return [Leitura(canal, em, DE_AGORA[canal](), time.monotonic())]
        if canal in PADS_DE_AGORA:
            texto = os_nos()
            nos = pads_por_nascimento(texto)
            valor = {"pads.na_ordem": pads_na_ordem(texto), "pads.quantos": len(nos),
                     "pads.nos": " ".join(f"P{jogador or '?'}=input{n}=event{e}" for n, e, jogador in nos)}[canal]
            return [Leitura(canal, em, valor, time.monotonic())]
        if not canal.startswith("partida."):
            return [x for x in Caderno.visto
                    if x.canal == canal and em in (None, x.em) and x.instante >= desde]
        if self._casa is None:
            raise RuntimeError("as fases da partida só se leem na máquina virtual")
        self._casa.ler("unidade.diario", None, desde)
        linhas = [(quando, texto) for quando, texto in self._casa._linhas if quando >= desde]
        if canal == "partida.fase":
            return [Leitura(canal, em, fase, quando) for quando, texto in linhas
                    if (fase := fase_da_linha(texto))]
        return [Leitura(canal, em, round(quando - nasceu_em(), 1), quando) for quando, texto in linhas
                if "servico_pronto_avisado" in texto]

    def parar(self) -> None:
        self._casa = None

    def diario(self) -> str:
        return "\n".join(Caderno.dito)


GERENTE = "org.freedesktop.NetworkManager"
CAMINHO_DO_GERENTE = "/org/freedesktop/NetworkManager"
XML_DO_GERENTE = f"""<node><interface name='{GERENTE}'><method name='GetDevices'>
<arg type='ao' direction='out'/></method></interface></node>"""
XML_DAS_PROPRIEDADES = """<node><interface name='org.freedesktop.DBus.Properties'><method name='Get'>
<arg type='s' direction='in'/><arg type='s' direction='in'/><arg type='v' direction='out'/></method></interface></node>"""
EM_5_GHZ, EM_2_4_GHZ = 5180, 2437
PRAZO_DA_BANDA_S = 80
ABAS_DO_PASSO = 10
AMOSTRA_MS = 50
CAIXAS_DO_LETREIRO = """(function(){
  const l = Array.from(document.querySelectorAll('.letreiro')).filter(x => x.getClientRects().length)[0];
  if(!l) return null;
  const caixa = r => ({x: r.left, y: r.top, w: r.width, h: r.height});
  const t = l.querySelector('.lt-trilho'), f = l.getBoundingClientRect(), ponta = Math.max(48, f.width * .15);
  const dentro = r => r.left > f.left + ponta && r.right < f.right - ponta;
  const cartoes = Array.from(t.querySelectorAll('.cartao-dica')).map(c => c.getBoundingClientRect());
  const vaos = cartoes.slice(1).map(c => ({left: c.left, right: c.left + 53, width: 53, top: c.top, height: c.height}));
  const mapa = Array.from(t.querySelectorAll('*')).filter(e => !e.children.length && /Ver no mapa/i.test(e.textContent)).map(e => e.getBoundingClientRect());
  const texto = Array.from(t.querySelectorAll('.cartao-dica')).map(c => {
    const e = Array.from(c.querySelectorAll('*')).filter(x => !x.children.length && x.textContent.trim().length > 12 && !/Ver no mapa/i.test(x.textContent))[0];
    return (e || c).getBoundingClientRect(); });
  const um = rs => { const r = rs.filter(x => x.width > 2 && dentro(x))[0]; return r ? caixa(r) : null; };
  const botoes = Array.from(t.querySelectorAll('button,a')).map(b => b.getBoundingClientRect());
  const livre = lado => Array.from({length: Math.floor(ponta / 4) - 2}, (_, i) => lado > 0 ? f.left + 4 + 4 * i : f.right - 4 - 4 * i)
    .map(x => ({x: x, y: f.top + f.height / 2, falta: Math.min(...botoes.map(r => x > r.left - 4 && x < r.right + 4 ? -1 :
      (d => d < 0 ? 9999 : d)(lado > 0 ? r.left - x : x - r.right)))})).sort((a, b) => b.falta - a.falta)[0];
  return {faixa: caixa(f), trilho: t.getBoundingClientRect().left, esquerda: livre(1), direita: livre(-1), texto: um(texto), mapa: um(mapa), vao: um(vaos)};
})()"""
APARECE = """e => {
    if(!e.getClientRects().length || getComputedStyle(e).visibility === 'hidden') return false;
    for(let d = e; d; d = d.parentElement) if(getComputedStyle(d).opacity === '0') return false;
    return true; }"""
CAMPOS_ESCONDIDOS = """(function(){
  const aparece = %s, vistos = new Set(), todos = new Set();
  for(const e of document.querySelectorAll('[data-campo],[data-papel],[data-hef]')){
    const chave = e.dataset.campo || e.dataset.papel || e.dataset.hef || '';
    todos.add(chave);
    if(aparece(e)) vistos.add(chave); }
  return Array.from(todos).filter(c => !vistos.has(c));
})()""" % APARECE
EXEMPLO_A_VISTA = """(function(){
  const h = document.documentElement, aparece = %s;
  const espera = h.classList.contains('hef-esperando');
  const so = q => Array.from(document.querySelectorAll(q)).filter(e => e.textContent.trim() && aparece(e)).length;
  return {espera: espera, calado: h.classList.contains('hef-sem-resposta'),
    desenho: (espera ? so('div.miolo, .fita, .conectado, .perfil-ativo') : 0) +
      (h.classList.contains('hef-dados-na-tela') ? 0 : so('tbody[data-hef="perfis.lista"] tr')) +
      so('.tela-nova:has(> .tn-cx[id]:not([data-hef-real])) *')};
})()""" % APARECE


DADO_VIVO = re.compile(r"\w+\.(?:\S+ )*hz\b")
O_WIFI_NA_TELA = """(function(){
  const l = document.querySelector('.ar-linha[data-tipo="wifi"]');
  return l ? {briga: l.dataset.briga, dito: (l.querySelector('.onda-detalhe') || l).textContent.replace(/\\s+/g, ' ').trim(),
    pintadas: l.querySelectorAll('.ar-faixa i.b').length} : {};
})()"""
QUEM_MORA = """(function(){ return %s.map(c => { const e = document.elementFromPoint(c.x + c.w / 2, c.y + c.h / 2);
  return e ? e.tagName + '.' + e.className + ' «' + e.textContent.trim().slice(0, 60) + '»' : 'nada'; }); })()"""


def servir_o_wifi(arquivo: Path) -> int:
    from gi.repository import Gio, GLib

    ponte = Gio.bus_get_sync(Gio.BusType.SYSTEM)

    def atender(_c: Any, _quem: str, _caminho: str, _face: str, metodo: str, dados: Any, volta: Any) -> None:
        if metodo == "GetDevices":
            return volta.return_value(GLib.Variant("(ao)", ([f"{CAMINHO_DO_GERENTE}/Devices/1"],)))
        valor = {"DeviceType": ("u", 2), "Interface": ("s", "wlan-de-mentira"), "Bandwidth": ("u", 20),
                 "ActiveAccessPoint": ("o", f"{CAMINHO_DO_GERENTE}/AccessPoint/1"),
                 "Frequency": ("u", int(arquivo.read_text(encoding="utf-8")))}[dados.unpack()[1]]
        return volta.return_value(GLib.Variant("(v)", (GLib.Variant(*valor),)))

    for caminho, xml in ((CAMINHO_DO_GERENTE, XML_DO_GERENTE), (f"{CAMINHO_DO_GERENTE}/Devices/1", XML_DAS_PROPRIEDADES),
                         (f"{CAMINHO_DO_GERENTE}/AccessPoint/1", XML_DAS_PROPRIEDADES)):
        ponte.register_object(caminho, Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], atender, None, None)
    ponte.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
                    GLib.Variant("(su)", (GERENTE, 4)), None, Gio.DBusCallFlags.NONE, 5000, None)
    GLib.MainLoop().run()
    return 0


def quem_serve(soquete: Path) -> int:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as fio:
        fio.connect(str(soquete))
        return int(struct.unpack("3i", fio.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0])


def os_a_vista(exemplos: Sequence[str], escondidos: Sequence[str]) -> list[str]:
    return [x for x in exemplos if re.sub(r" \[html\]$", "", x.split(" = ")[0]).split("·")[-1] not in escondidos]


def fora_da_faixa(onde: Sequence[Mapping[str, float]], faixa: Mapping[str, float], folga: float = 8.0) -> int:
    return sum(not (c["y"] >= faixa["y"] - folga and c["y"] + c["h"] <= faixa["y"] + faixa["h"] + folga) for c in onde)


def deslocou(antes: Any, depois: Any, faixa: Mapping[str, float]) -> int:
    import numpy as np

    y, x = int(faixa["y"]) + 6, int(faixa["x"]) + 12
    corte = (slice(y, int(faixa["y"] + faixa["h"]) - 6), slice(x, int(faixa["x"] + faixa["w"]) - 12))
    a, b = (abs(f[corte].astype(int) - np.median(f[corte], axis=1, keepdims=True)).max(axis=2) for f in (antes, depois))
    largo = a.shape[1]
    ate = largo // 2
    erro = {s: abs(a[:, max(0, s):largo + min(0, s)] - b[:, max(0, -s):largo - max(0, s)]).mean() for s in range(-ate, ate + 1)}
    return abs(min(erro, key=lambda s: (erro[s], abs(s))))


FOTOS_ATE_ANDAR = 8


class MedidasDaJanela:
    def __init__(self, robo: tela.Robo, pasta: Path) -> None:
        self.robo, self.casa, self.pasta = robo, robo.casa, pasta

    def foto(self, nome: str) -> Path:
        return Path(self.casa.fotografar(nome, []))

    def _andou_na_foto(self, antes: Path, depois: Path, letreiro: Mapping[str, Any]) -> int:
        zoom = float(self.casa.piloto.view.get_zoom_level())
        return deslocou(tela._pixels(antes), tela._pixels(depois), {k: v * zoom for k, v in letreiro["faixa"].items()})

    def _ate_andar(self, antes: Path, nome: str, letreiro: Mapping[str, Any], minimo: int) -> Iterator[Any]:
        for vez in range(FOTOS_ATE_ANDAR):
            if vez:
                yield ("espera", 1000)
            foto = self.foto(nome)
            if (andou := self._andou_na_foto(antes, foto, letreiro)) >= minimo:
                break
        return foto, andou

    def _o_letreiro(self, com_texto: bool = True) -> Iterator[Any]:
        yield from self.casa.abrir("08-conexoes.html")
        self.casa._rato(2, 2)
        for _ in range(60):
            lido = yield ("js", CAIXAS_DO_LETREIRO)
            if lido and (lido["texto"] or not com_texto):
                return lido
            yield ("espera", 500)
        raise RuntimeError("a Conexões não mostrou letreiro nenhum em 30 s")

    def letreiro(self) -> Iterator[Any]:
        yield from self._o_letreiro(com_texto=False)
        yield ("espera", 3000)
        lido, antes = (yield ("js", CAIXAS_DO_LETREIRO)), self.foto("antes")
        yield ("espera", 2000)
        foto, andou = yield from self._ate_andar(antes, "depois", lido, 20)
        onde = tela.comparar_fotos(antes, foto)["onde"]
        depois = yield ("js", CAIXAS_DO_LETREIRO)
        zoom = float(self.casa.piloto.view.get_zoom_level())
        faixa = {k: v * zoom for k, v in lido["faixa"].items()}
        quem = yield ("js", QUEM_MORA % json.dumps([{k: c[k] / zoom for k in "xywh"} for c in onde]))
        fora = [q for c, q in zip(onde, quem, strict=True) if fora_da_faixa([c], faixa) and not DADO_VIVO.match(q)]
        andou_px = round(abs(depois["trilho"] - lido["trilho"]))
        for _ in range(180):
            yield ("espera", 500)
            antes_de, depois = depois["trilho"], (yield ("js", CAIXAS_DO_LETREIRO))
            if depois["trilho"] == antes_de:
                break
        yield ("espera", 3000)
        fim = yield ("js", CAIXAS_DO_LETREIRO)
        return {"mudou_onde": quem, "andou_px": andou_px, "parou_px": round(abs(fim["trilho"] - depois["trilho"]), 1),
                "andou_na_foto": andou, "mudou_fora": len(fora),
                "foco": int(self.casa.piloto.view.get_toplevel().is_active())}

    def ponteiro(self) -> Iterator[Any]:
        fora: dict[str, Any] = {}
        zoom = float(self.casa.piloto.view.get_zoom_level())
        for ponto in ("texto", "mapa", "vao"):
            yield from self._o_letreiro()
            alvo = None
            for _ in range(240):
                alvo = (yield ("js", CAIXAS_DO_LETREIRO))[ponto]
                if alvo:
                    break
                yield ("espera", 250)
            if not alvo:
                fora[f"{ponto}_px"] = "o ponto não passou pela faixa em 60 s"
                continue
            self.casa._rato((alvo["x"] + alvo["w"] / 2) * zoom, (alvo["y"] + alvo["h"] / 2) * zoom)
            yield ("espera", 1000)
            antes, foto = (yield ("js", CAIXAS_DO_LETREIRO)), self.foto(f"{ponto}-antes")
            yield ("espera", 10000)
            depois, fim = (yield ("js", CAIXAS_DO_LETREIRO)), self.foto(f"{ponto}-depois")
            fora[f"{ponto}_px"] = round(abs(depois["trilho"] - antes["trilho"]), 1)
            fora[f"{ponto}_foto"] = self._andou_na_foto(foto, fim, antes)
            self.casa._rato(2, 2)
            yield ("espera", 1500)
            fora[f"{ponto}_solto"] = round(abs((yield ("js", CAIXAS_DO_LETREIRO))["trilho"] - depois["trilho"]), 1)
        fora["pontas_solto"] = 0
        for lado, sentido in (("direita", 1), ("esquerda", -1)):
            antes = yield ("js", CAIXAS_DO_LETREIRO)
            self.casa._rato(antes[lado]["x"] * zoom, antes[lado]["y"] * zoom)
            yield ("espera", 300)
            fora[f"{lado}_px"] = round(sentido * ((yield ("js", CAIXAS_DO_LETREIRO))["trilho"] - antes["trilho"]), 1)
            self.casa._rato(2, 2)
            yield ("espera", 300)
            solto = yield ("js", CAIXAS_DO_LETREIRO)
            yield ("espera", 1500)
            fora["pontas_solto"] += round(abs((yield ("js", CAIXAS_DO_LETREIRO))["trilho"] - solto["trilho"]), 1)
        return fora

    def _amostrar(self, pagina: str, por_ms: int, conta: dict[str, Any]) -> Iterator[Any]:
        for _ in range(por_ms // AMOSTRA_MS):
            yield ("espera", AMOSTRA_MS)
            visto = yield ("js", EXEMPLO_A_VISTA)
            exemplos = [f"{visto['desenho']} peças do desenho"] if visto["desenho"] else []
            if not visto["espera"] and self.casa.piloto.pagina == pagina and self.casa.piloto.pronto:
                vivos = yield ("js", f"JSON.parse({self.casa.vivo.LER_CAMPOS.strip()})")
                if da_tela := self.casa._os_exemplos(pagina, vivos):
                    exemplos += os_a_vista(da_tela, (yield ("js", CAMPOS_ESCONDIDOS)))
            conta["amostras"] += 1
            conta["exemplos"] += bool(exemplos)
            conta["com_dado"] += not visto["espera"]
            conta["na_espera"] += bool(visto["espera"])
            conta["quais"] += [f"{pagina}: {x}" for x in exemplos][:3]

    def _dez_trocas(self, conta: dict[str, Any], por_ms: int, segura_ms: int = 0) -> Iterator[Any]:
        paginas = tela.as_paginas()
        for vez in range(ABAS_DO_PASSO):
            pagina = paginas[vez % len(paginas)]
            self.casa.piloto.pronto = False
            self.casa.piloto._instalada_nesta_carga = False
            if segura_ms:
                self.casa.piloto._antes_de_instalar = lambda: None
            self.casa.piloto.view.load_uri(self.casa.onde.pagina(pagina, publicado=True).as_uri())
            if segura_ms:
                while self.casa.piloto.pagina != pagina:
                    yield ("espera", AMOSTRA_MS)
                yield from self._amostrar(pagina, segura_ms, conta)
                del self.casa.piloto._antes_de_instalar
                self.casa.piloto._antes_de_instalar()
            yield from self._amostrar(pagina, por_ms, conta)

    def abas(self) -> Iterator[Any]:
        vazia = {"amostras": 0, "exemplos": 0, "com_dado": 0, "na_espera": 0}
        vivo: dict[str, Any] = {**vazia, "quais": []}
        calado: dict[str, Any] = {**vazia, "quais": []}
        yield from self.casa.abrir("01-jogar.html")
        yield from self._dez_trocas(vivo, 1500)
        yield from self.casa.abrir("07-lancadores.html")
        clicou = yield ("js", """(function(){const b = document.querySelector('[data-gesto="criar-perfil-para-um-jogo"]');
            if(!b) return 0; b.click(); return 1;})()""")
        yield from self._amostrar("07-lancadores.html", 2000, vivo)
        aberta = yield ("js", "document.querySelector('#escolher-jogo') ? document.querySelector('#escolher-jogo').getClientRects().length : -1")
        servico = quem_serve(Path(os.environ["XDG_RUNTIME_DIR"]) / "hefesto-dualsense4unix" / "hefesto-dualsense4unix.sock")
        os.kill(servico, signal.SIGSTOP)
        try:
            yield from self._dez_trocas(calado, 350, 250)
        finally:
            os.kill(servico, signal.SIGCONT)
        return {"exemplos_vivo": vivo["exemplos"], "exemplos_calado": calado["exemplos"], "amostras": vivo["amostras"] + calado["amostras"],
                "com_dado": vivo["com_dado"], "na_espera": calado["na_espera"], "criar_perfis": int(bool(clicou) and aberta > 0),
                "quais": (vivo["quais"] + calado["quais"])[:12]}

    def wifi(self) -> Iterator[Any]:
        arquivo, fora = self.pasta / "mhz", {}
        yield from self.casa.abrir("08-conexoes.html")
        for nome, mhz, quer in (("5", EM_5_GHZ, "5 GHz · canal 36"), ("2_4", EM_2_4_GHZ, "2,4 GHz · canal 6")):
            arquivo.write_text(str(mhz), encoding="utf-8")
            for _ in range(PRAZO_DA_BANDA_S):
                yield ("espera", 1000)
                yield ("js", tela.MAOS)
                ditos = [t["texto"] for t in (yield ("js", tela.chamar("textos")))]
                if any(quer in t for t in ditos):
                    break
            fora[f"em_{nome}"] = next((t for t in ditos if "GHz · canal" in t), "a tela não disse banda nenhuma")
            tela_do_wifi = yield ("js", O_WIFI_NA_TELA)
            fora |= {f"{o_que}_{nome}": valor for o_que, valor in tela_do_wifi.items()}
            fora[f"livre_{nome}"] = int("não disputa o ar do controle" in str(tela_do_wifi.get("dito")))
        return fora


MEDIDAS = ("letreiro", "ponteiro", "abas", "wifi")


def a_janela(cenario: Cenario, medida: str, pasta: Path) -> tuple[list[str], dict[str, str]]:
    (pasta / "mhz").write_text(str(EM_5_GHZ), encoding="utf-8")
    ambiente = {**os.environ, "BANCADA_MEDIDA": medida, "BANCADA_MEDIDA_PASTA": str(pasta), "HEFESTO_PY": sys.executable,
                "PYTHONPATH": f"{RAIZ / 'src'}:{RAIZ / 'scripts'}:{os.environ.get('PYTHONPATH', '')}"}
    if casa.na_vm():
        ambiente |= {"GDK_BACKEND": "x11", "LIBGL_ALWAYS_SOFTWARE": "1", "__EGL_VENDOR_LIBRARY_FILENAMES": tela.EGL_DO_MESA}
    aqui = str(Path(__file__).resolve())
    if cenario.nivel == "simulado":
        return (["bash", str(tela.RODAR), "--w", str(RAIZ), "--s", str(pasta), "--estado", tela.a_mesa_em_fichas(cenario.mesa),
                 "--prova", aqui, pasta.name[-6:]], ambiente)
    casa.exigir_a_vm()
    for alvo in (pasta, pasta / "mhz"):
        os.chown(alvo, casa.NUMERO, casa.NUMERO)
    leva = [f"{k}={v}" for k, v in ambiente.items() if k.startswith(("BANCADA_", "PYTHON", "LANG", "GDK_", "LIBGL_", "__EGL_"))]
    return (["runuser", "-u", casa.QUEM, "--", "env", f"HOME={casa.LAR}", f"XDG_RUNTIME_DIR={casa.CORRIDA}",
             f"DBUS_SESSION_BUS_ADDRESS=unix:path={casa.CORRIDA}/bus", *leva, "xvfb-run", "-a", "-s",
             "-screen 0 1920x1080x24 -extension GLX", sys.executable, aqui, f"{pasta}/foto", f"{pasta}/leitura.json"], ambiente)


def medir_a_janela(medida: str, comando: tuple[list[str], dict[str, str]], pasta: Path) -> dict[str, Any]:
    if medida not in MEDIDAS:
        raise LookupError(f"a janela não tem a medida «{medida}»")
    wifi = None
    if medida == "wifi" and casa.na_vm():
        wifi = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "wifi", str(pasta / "mhz")], env=comando[1])
    try:
        feito = subprocess.run(comando[0], env=comando[1], capture_output=True, text=True, check=False, timeout=420)
    finally:
        if wifi is not None:
            wifi.terminate()
            wifi.wait(10)
    if guardar := os.environ.get("BANCADA_SAIDA"):
        shutil.copytree(pasta, Path(guardar) / f"janela-{medida}", dirs_exist_ok=True, ignore=shutil.ignore_patterns("lar-*", "semente-*"))
    lida = next(iter([*pasta.glob("leitura.json"), *pasta.glob("tela/leitura-*.json")]), None)
    if lida is None:
        ditos = "".join(p.read_text(encoding="utf-8", errors="replace") for p in pasta.glob("tela/prova-*.out"))
        raise RuntimeError(f"a janela não mediu: {(ditos + feito.stdout + feito.stderr)[-900:]}")
    return dict(json.loads(lida.read_text(encoding="utf-8")))


def main(argv: Sequence[str]) -> int:
    if argv[0] == "wifi":
        return servir_o_wifi(Path(argv[1]))
    medida, pasta = os.environ["BANCADA_MEDIDA"], Path(os.environ["BANCADA_MEDIDA_PASTA"])
    wifi = None
    if medida == "wifi" and "LAR_DE_MENTIRA" in os.environ:
        wifi = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "wifi", str(pasta / "mhz")])
    try:
        from hefesto_dualsense4unix.interface import gerar

        gerar.garantir(em_dia=True)
        robo = tela.Robo(argv[0], Path(argv[1]))
        lido = robo.correr(getattr(MedidasDaJanela(robo, pasta), medida)())
        Path(argv[1]).write_text(json.dumps(lido, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(lido, ensure_ascii=False))
    finally:
        if wifi is not None:
            wifi.terminate()
    return 0


class JanelaDoGrupo:
    gestos = frozenset({"janela.mede"})

    def montar(self, cenario: Cenario) -> None:
        self._cenario = cenario
        Caderno.zerar()

    def fazer(self, passo: Passo) -> None:
        medida = str(passo.valores["medida"])
        with tempfile.TemporaryDirectory(prefix="bk-m0m6-", dir="/tmp") as pasta:
            lido = medir_a_janela(medida, a_janela(self._cenario, medida, Path(pasta)), Path(pasta))
        for nome, valor in lido.items():
            Caderno.anotar(f"janela.{nome}", valor)

    def desmontar(self) -> None:
        pass


ESTIMULOS = (ExtrasDoKernel, JanelaDoGrupo)
OBSERVADORES = (OlhosDoGrupo,)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
