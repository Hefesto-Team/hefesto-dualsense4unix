from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from bancada.contrato import Cenario, Leitura, Passo
from bancada.casa import exigir_a_vm
from bancada.jogo import APPID
from bancada.som import CANAIS_DA_PLACA, MESA, TAXA, ambiente, em_real, fundo_de_escala, nivel_db, pactl, parte_ativa, seguir, sinal
from bancada.tela import IGNORA_NO_PERFIL, JANELA

AGORA_S = 0.3
ASSENTA_A_ESCUTA_S = 1.0
FOLGA_DO_SALTO, PISO_DO_SALTO = 1.5, 0.002
PISO_DO_DESVIO = 0.02
RAPIDO, LENTO = 2, 3
BARRAMENTOS = {RAPIDO: ("0000:00:0d.0", "20000", "0003", 1), LENTO: ("0000:00:14.0", "480", "0002", 4)}
METADES = {RAPIDO: "usb2-port1", LENTO: "usb3-port2"}
APARELHOS = {
    "controle": (LENTO, "2", "054c", "0ce6", "12", ("03", "00", "00")),
    "pendrive": (RAPIDO, "1", "0781", "5583", "5000", ("08", "06", "50")),
}


def trecho_do_fio(em: int, desde: float) -> np.ndarray:
    placa = MESA.placa(em)
    if placa is None:
        raise RuntimeError(f"o controle {em} não tem a placa de som do cabo")
    _inicio, x = placa.tocou(desde)
    return x


def trecho_dos_motores(em: int, desde: float) -> np.ndarray:
    return trecho_do_fio(em, desde)[:, 2:CANAIS_DA_PLACA]


def os_nos_da_haptica(lista: str) -> int:
    return sum("\thefesto_haptica_" in linha for linha in lista.splitlines())


class OuveOsMotores:
    canais = frozenset({"motores.nivel", "motores.fundo", "fio.nivel", "fio.fundo", "haptica.nos"})
    no_compasso = frozenset({"motores.nivel", "motores.fundo", "fio.nivel", "fio.fundo"})

    def comecar(self, cenario: Cenario) -> None:
        return None

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        agora = time.monotonic()
        if canal == "haptica.nos":
            return (Leitura(canal, em, os_nos_da_haptica(pactl("list", "sinks", "short")), agora),)
        if canal == "motores.fundo":
            valor: float = fundo_de_escala(trecho_dos_motores(em or 1, desde))
        elif canal == "fio.fundo":
            valor = fundo_de_escala(trecho_do_fio(em or 1, desde)[:, :2])
        elif canal == "fio.nivel":
            valor = nivel_db(parte_ativa(trecho_do_fio(em or 1, desde)[:, :2]))
        elif agora - desde < AGORA_S:
            return ()
        else:
            valor = nivel_db(trecho_dos_motores(em or 1, agora - AGORA_S))
        return (Leitura(canal, em, valor, agora),)

    def parar(self) -> None:
        return None


def saltos(x: np.ndarray, hz: float) -> int:
    x = em_real(x)
    x = x if x.ndim == 2 else x[:, None]
    teto = 2 * np.pi * hz / TAXA * float(np.abs(x).max(initial=0.0)) * FOLGA_DO_SALTO
    return int((np.abs(np.diff(x, axis=0)) > max(teto, PISO_DO_SALTO)).any(axis=1).sum())


def desvio(x: np.ndarray, tocado: np.ndarray) -> int:
    x, r = em_real(x), em_real(tocado)
    atraso, *_resto = seguir(r[:, 0], x[:, 0])
    ganho = np.abs(x).max(initial=0.0) / np.abs(r).max()
    antes = max(0, -round(atraso))
    x = np.pad(x, ((antes, len(r)), (0, 0)))[round(atraso) + antes:][:len(r)]
    return int((np.abs(x - ganho * r) > PISO_DO_DESVIO).any(axis=1).sum())


def saidas_do_dualsense(lista: str) -> list[str]:
    nomes = (linha.split("\t")[1] for linha in lista.splitlines() if "\t" in linha)
    return sorted(n for n in nomes if n.startswith("alsa_output.usb-Sony_Interactive_Entertainment_DualSense"))


class TomNoNo:
    gestos = frozenset({"no_do_som.toca"})
    canais = frozenset({"no_do_som.nivel", "no_do_som.fundo", "no_do_som.salto", "no_do_som.desvio"})
    no_compasso = canais

    def __init__(self) -> None:
        self._ouvido = self._tocado = np.zeros((0, 2))
        self._hz, self._quando = 0.0, 0.0

    def montar(self, cenario: Cenario) -> None:
        self.desmontar()

    def desmontar(self) -> None:
        self._ouvido, self._quando = np.zeros((0, 2)), 0.0

    def fazer(self, passo: Passo) -> None:
        nos = saidas_do_dualsense(pactl("list", "sinks", "short"))
        if len(nos) < (passo.em or 1):
            raise RuntimeError(f"o controle {passo.em or 1} não tem saída de som no cabo")
        no, v = nos[(passo.em or 1) - 1], {"sinal": "tom", "s": 4.0, "db": -6.0, **passo.valores}
        if v["sinal"] == "tom":
            v.setdefault("hz", 1000.0)
        self._hz = float(v.get("hz", 0.0))
        x = sinal(v.pop("sinal"), **v)
        cru = (x * 32767).astype("<i2").tobytes()
        jeito = ("--format=s16le", f"--rate={TAXA}", "--channels=2", "--raw")
        with subprocess.Popen(["parec", f"--device={no}.monitor", "--latency-msec=20", *jeito], stdout=subprocess.PIPE,
                              env=ambiente()) as escuta:
            partes: list[bytes] = []
            fio = threading.Thread(target=lambda: partes.extend(iter(lambda: escuta.stdout.read(4096), b"")), daemon=True)
            fio.start()
            time.sleep(ASSENTA_A_ESCUTA_S)
            subprocess.run(["pacat", "--playback", f"--device={no}", *jeito], input=cru, check=True,
                           timeout=len(x) / TAXA + 20, env=ambiente())
            time.sleep(ASSENTA_A_ESCUTA_S)
            escuta.terminate()
            fio.join(10)
        tudo = b"".join(partes)
        self._ouvido = parte_ativa(np.frombuffer(tudo[:len(tudo) // 4 * 4], "<i2").reshape(-1, 2))
        self._tocado, self._quando = x, time.monotonic()

    def comecar(self, cenario: Cenario) -> None:
        return None

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if not self._quando or (canal == "no_do_som.salto" and not self._hz):
            return ()
        x = self._ouvido
        valor: float = (nivel_db(x) if canal == "no_do_som.nivel" else
                        fundo_de_escala(x) if canal == "no_do_som.fundo" else
                        desvio(x, self._tocado) if canal == "no_do_som.desvio" else saltos(x, self._hz))
        return (Leitura(canal, em, valor, self._quando),)

    def parar(self) -> None:
        return None


class Conector:
    def __init__(self, raiz: Path) -> None:
        self.raiz, self.lista = raiz, raiz / "bus" / "usb" / "devices"
        self._pastas: dict[int, Path] = {}
        self._ligado = ""

    def _escrever(self, pasta: Path, valores: Mapping[str, str]) -> None:
        pasta.mkdir(parents=True, exist_ok=True)
        for nome, valor in valores.items():
            (pasta / nome).write_text(valor + "\n", encoding="utf-8")

    def _aparelho(self, pasta: Path, nome: str, interface: str, valores: Mapping[str, str], classe: Sequence[str]) -> None:
        self._escrever(pasta, valores)
        self._escrever(pasta / interface, dict(zip(
            ("bInterfaceClass", "bInterfaceSubClass", "bInterfaceProtocol"), classe, strict=True)))
        for link, alvo in ((nome, pasta), (interface, pasta / interface)):
            (self.lista / link).symlink_to(alvo)

    def montar(self) -> None:
        self.lista.mkdir(parents=True, exist_ok=True)
        conector = self.raiz / "devices" / "platform" / "USBC000:00" / "typec" / "port0"
        conector.mkdir(parents=True)
        for bus, (pci, velocidade, produto, quantas) in BARRAMENTOS.items():
            pasta = self._pastas[bus] = self.raiz / "devices" / "pci0000:00" / pci / f"usb{bus}"
            self._aparelho(pasta, f"usb{bus}", f"{bus}-0:1.0", {
                "idVendor": "1d6b", "idProduct": produto, "busnum": str(bus), "devpath": "0",
                "bDeviceClass": "09", "speed": velocidade}, ("09", "00", "00"))
            for n in range(1, quantas + 1):
                porta = pasta / f"{bus}-0:1.0" / f"usb{bus}-port{n}"
                self._escrever(porta, {"state": "not attached", "connect_type": "hotplug"})
                if porta.name == METADES[bus]:
                    (porta / "connector").symlink_to(conector)

    def ligar(self, qual: str) -> None:
        self.tirar()
        bus, onde, vendedor, produto, velocidade, classe = APARELHOS[qual]
        nome = f"{bus}-{onde}"
        pasta = self._pastas[bus] / nome
        self._aparelho(pasta, nome, f"{nome}:1.0", {
            "idVendor": vendedor, "idProduct": produto, "busnum": str(bus), "devpath": onde,
            "bDeviceClass": "00", "speed": velocidade}, classe)
        porta = self._pastas[bus] / f"{bus}-0:1.0" / METADES[bus]
        (porta / "state").write_text("configured\n", encoding="utf-8")
        (porta / "device").symlink_to(pasta)
        self._ligado = qual

    def tirar(self) -> None:
        if not self._ligado:
            return
        bus, onde, *_ = APARELHOS[self._ligado]
        porta = self._pastas[bus] / f"{bus}-0:1.0" / METADES[bus]
        (porta / "device").unlink()
        (porta / "state").write_text("not attached\n", encoding="utf-8")
        for link in (f"{bus}-{onde}", f"{bus}-{onde}:1.0"):
            (self.lista / link).unlink()
        shutil.rmtree(self._pastas[bus] / f"{bus}-{onde}")
        self._ligado = ""


def o_lar_da_janela() -> Path:
    JANELA.pedir({"ler": "tela.pecas"})
    lares = list((Path(JANELA._pasta) / "tela").glob("lar-*"))
    if len(lares) != 1:
        raise RuntimeError("a entrada USB-C de mentira só se monta no lar de mentira da janela")
    return lares[0]


def os_perfis() -> dict[str, str]:
    linhas = sorted(str(valor) for _lugar, valor in JANELA.pedir({"ler": "perfil.arquivo"}))
    por_perfil: dict[str, list[str]] = {}
    for linha in linhas:
        if IGNORA_NO_PERFIL.search(linha.partition("=")[0]):
            continue
        por_perfil.setdefault(linha.split(".json", 1)[0], []).append(linha)
    return {nome: hashlib.sha256("\n".join(dele).encode()).hexdigest() for nome, dele in por_perfil.items()}


def argv_do_lancamento() -> list[str]:
    return [sys.executable, "-I", "-c", "import time; time.sleep(3600)", "SteamLaunch", f"AppId={APPID}", "--"]


class Gestos:
    gestos = frozenset({"entrada_usb_c.liga", "entrada_usb_c.solta", "perfil.guarda", "lancamento.abre", "lancamento.fecha"})

    def __init__(self) -> None:
        self._conector: Conector | None = None
        self._guardado: dict[str, str] | None = None
        self._lancamento: subprocess.Popen[bytes] | None = None

    def montar(self, cenario: Cenario) -> None:
        JANELA.preparar(cenario)

    def fazer(self, passo: Passo) -> None:
        if passo.faz == "perfil.guarda":
            self._guardado = os_perfis()
            if not self._guardado:
                raise RuntimeError("não há perfil em disco para guardar")
            return
        if passo.faz.startswith("lancamento."):
            self._fechar_o_lancamento()
            if passo.faz == "lancamento.abre":
                exigir_a_vm()
                self._lancamento = subprocess.Popen(argv_do_lancamento(), stdout=subprocess.DEVNULL)
            return
        if self._conector is None:
            self._conector = Conector(o_lar_da_janela() / "sys")
            self._conector.montar()
        if passo.faz == "entrada_usb_c.liga":
            self._conector.ligar(str(passo.valores["aparelho"]))
        else:
            self._conector.tirar()
        time.sleep(passo.por_s)

    def _fechar_o_lancamento(self) -> None:
        filho, self._lancamento = self._lancamento, None
        if filho is not None:
            filho.kill()
            filho.wait(timeout=10)

    def desmontar(self) -> None:
        self._fechar_o_lancamento()
        self._conector = self._guardado = None
        JANELA.fechar()

    def mudaram(self) -> list[str]:
        if self._guardado is None:
            raise RuntimeError("nenhum perfil guardado antes")
        agora = os_perfis()
        return sorted(n for n in {*agora, *self._guardado} if agora.get(n) != self._guardado.get(n))


GESTOS = Gestos()
TOM = TomNoNo()


class OlhaOsPerfis:
    canais = frozenset({"perfil.mudou"})

    def comecar(self, cenario: Cenario) -> None:
        return None

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        return (Leitura(canal, em, len(GESTOS.mudaram()), time.monotonic()),)

    def parar(self) -> None:
        return None


ESTIMULOS = (lambda: GESTOS, lambda: TOM)
OBSERVADORES = (OuveOsMotores, OlhaOsPerfis, lambda: TOM)
