#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
import time
from array import array
from collections.abc import Callable, Sequence
from pathlib import Path
from tempfile import mkdtemp
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from a_rodada_do_proton_candidato import Caso, MedidaDoOutroLado

RAIZ = Path(__file__).resolve().parents[2]
PLASTICO = RAIZ / "scripts" / "banco_de_prova" / "sonda_plastico.py"

NO_RUNNER = "no_runner"
BINARIO = "hefesto-dualsense4unix"
FERRAMENTAS = (BINARIO, "pactl", "parec")
CANAIS_DA_HAPTICA = 4
PRIMEIRO_CANAL_DO_ECO = 2
MARCA_DO_SINK = "hefesto"
FONTE_DO_TOM = "hefesto_rodada_tom"
TOM_HZ = 440
TRAVA_DA_PECA_S = 60.0
PASSO_DA_PECA_S = 0.5
SUDO = ("sudo", "-n")

Rodar = Callable[[Sequence[str]], int]
Perguntar = Callable[[Sequence[str]], str]


class Lancado(Protocol):
    def terminate(self) -> None: ...
    def wait(self, timeout: float | None = None) -> int | None: ...


Lancar = Callable[[Sequence[str], Path | None], Lancado]


def rodar_de_verdade(argv: Sequence[str]) -> int:
    try:
        return subprocess.run(list(argv), capture_output=True, timeout=10, check=False).returncode
    except (OSError, subprocess.TimeoutExpired):
        return 127


def perguntar_de_verdade(argv: Sequence[str]) -> str:
    try:
        feito = subprocess.run(
            list(argv), capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return feito.stdout if feito.returncode == 0 else ""


def lancar_de_verdade(argv: Sequence[str], saida: Path | None = None) -> Lancado:
    if saida is None:
        return subprocess.Popen(
            list(argv), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
    with saida.open("wb") as arquivo:
        return subprocess.Popen(
            list(argv), stdout=arquivo, stderr=subprocess.STDOUT, start_new_session=True)


def ler_a_medida(caminho: Path | None) -> dict[str, str]:
    if caminho is None or not caminho.is_file():
        return {}
    medida: dict[str, str] = {}
    for linha in caminho.read_text(encoding="utf-8", errors="replace").splitlines():
        chave, igual, valor = linha.partition("=")
        if igual:
            medida[chave.strip()] = valor.strip()
    return medida


def mac_do_vpad(numero: int) -> str:
    return f"aa:bb:cc:00:00:{numero:02x}"


def eco_nos_canais_3_4(bruto: bytes, canais: int = CANAIS_DA_HAPTICA) -> float:
    amostras = array("h")
    amostras.frombytes(bruto[: len(bruto) // 2 * 2])
    if sys.byteorder == "big":
        amostras.byteswap()
    energia = [0] * canais
    for indice, valor in enumerate(amostras):
        energia[indice % canais] += valor * valor
    total = sum(energia)
    if total == 0:
        return 0.0
    return sum(energia[PRIMEIRO_CANAL_DO_ECO:PRIMEIRO_CANAL_DO_ECO + 2]) / total


def sink_da_haptica(listagem: str) -> str | None:
    for linha in listagem.splitlines():
        campos = linha.split("\t")
        if len(campos) >= 4 and MARCA_DO_SINK in campos[1].lower() and (
            f"{CANAIS_DA_HAPTICA}ch" in campos[3]
        ):
            return campos[1]
    return None


def o_plastico_nao_subiu(veredito: dict[str, str], transporte: str) -> str | None:
    if transporte == "radio":
        if veredito.get("registrou") == "sim":
            return None
        return veredito.get("motivo") or f"registrou={veredito.get('registrou', '')}"
    if veredito.get("abriu_hidg") != "sim":
        return veredito.get("motivo") or "o gadget não abriu"
    recusados = [k for k, v in veredito.items() if k.startswith("feature_0x") and v != "entregue"]
    if recusados or not any(k.startswith("feature_0x") for k in veredito):
        return "feature reports não entregues: " + (", ".join(recusados) or "nenhum")
    return None


def o_report_0x02(linhas: str) -> str:
    achados = [x.strip() for x in linhas.splitlines() if x.strip().startswith("02")]
    return achados[-1] if achados else ""


class EnsaioDaVm:
    def __init__(
        self,
        medida: Path | None = None,
        rodar: Rodar = rodar_de_verdade,
        lancar: Lancar = lancar_de_verdade,
        perguntar: Perguntar = perguntar_de_verdade,
        pasta: Path | None = None,
        dormir: Callable[[float], None] = time.sleep,
        trava_s: float = TRAVA_DA_PECA_S,
    ) -> None:
        self.medida = ler_a_medida(medida)
        self.rodar = rodar
        self.lancar = lancar
        self.perguntar = perguntar
        self.dormir = dormir
        self.trava_s = trava_s
        self.som = rodar(("pactl", "info")) == 0
        self._pasta_dada = pasta
        self._pasta: Path | None = None
        self._lancados: list[Lancado] = []
        self._gravacao: Lancado | None = None
        self._modulo_do_tom = ""

    def sustenta(self, caso: Caso) -> str | None:
        if not self.medida:
            return "sem a sonda.txt do banco de prova: o runner não foi medido"
        chave = "casa_radio" if caso.transporte == "radio" else "casa_cabo"
        if self.medida.get(chave) != NO_RUNNER:
            medido = self.medida.get(chave, "")
            return f"o {caso.transporte} não se monta neste runner ({chave}={medido})"
        if not self.som:
            return "sem servidor de som para o endpoint de háptica e a fonte do microfone"
        for ferramenta in FERRAMENTAS:
            if self.rodar(("which", ferramenta)) != 0:
                return f"sem {ferramenta} neste runner para vestir as três provas"
        return None

    def _esperar(self, pronto: Callable[[], bool], peca: str) -> None:
        for _ in range(max(1, int(self.trava_s / PASSO_DA_PECA_S))):
            if pronto():
                return
            self.dormir(PASSO_DA_PECA_S)
        if not pronto():
            raise RuntimeError(f"a peça «{peca}» não subiu neste runner")

    def _plastico(self, caso: Caso, pasta: Path, numero: int) -> None:
        saida = pasta / f"plastico-{numero}.txt"
        mac = mac_do_vpad(numero)
        if caso.transporte == "radio":
            argv = [
                *SUDO, sys.executable, str(PLASTICO), "radio", "--saida", str(saida),
                "--mac", mac, "--segundos", str(self.trava_s), "--fica",
                "--gravar-output", str(pasta / "output.hex"),
            ]
        else:
            argv = [
                *SUDO, sys.executable, str(PLASTICO), "cabo-features", "--saida", str(saida),
                "--mac", mac, "--hidg", f"/dev/hidg{numero - 1}", "--fica",
                "--gravar-output", str(pasta / "output.hex"),
            ]
        self._lancados.append(self.lancar(argv, pasta / f"plastico-{numero}.log"))
        peca = f"plástico {numero} ({caso.transporte})"
        self._esperar(saida.is_file, peca)
        faltou = o_plastico_nao_subiu(ler_a_medida(saida), caso.transporte)
        if faltou is not None:
            raise RuntimeError(f"a peça «{peca}» não subiu neste runner: {faltou}")

    def montar(self, caso: Caso) -> dict[str, str]:
        motivo = self.sustenta(caso)
        if motivo is not None:
            raise RuntimeError(motivo)
        try:
            return self._vestir(caso)
        except BaseException:
            self.desmontar()
            raise

    def _vestir(self, caso: Caso) -> dict[str, str]:
        pasta = self._pasta_dada or Path(mkdtemp(prefix="hefesto-ensaio-da-vm-"))
        self._pasta = pasta
        pasta.mkdir(parents=True, exist_ok=True)
        for numero in range(1, caso.vpads + 1):
            self._plastico(caso, pasta, numero)
        self._lancados.append(
            self.lancar((BINARIO, "daemon", "start", "--foreground"), pasta / "daemon.log"))
        self._esperar(
            lambda: self.rodar((BINARIO, "gamepad", "status")) == 0, "o produto instalado")
        if self.rodar((BINARIO, "gamepad", "on", "--flavor", caso.mascara)) != 0:
            raise RuntimeError(f"a peça «vpad na máscara {caso.mascara}» não subiu neste runner")
        sink = ""

        def achar_o_sink() -> bool:
            nonlocal sink
            sink = sink_da_haptica(self.perguntar(("pactl", "list", "short", "sinks"))) or ""
            return bool(sink)

        self._esperar(achar_o_sink, f"endpoint de háptica de {CANAIS_DA_HAPTICA} canais")
        self._gravacao = self.lancar(
            ("parec", "-d", f"{sink}.monitor", f"--channels={CANAIS_DA_HAPTICA}",
             "--format=s16le", "--raw"),
            pasta / "eco.raw")
        self._modulo_do_tom = self.perguntar((
            "pactl", "load-module", "module-sine-source",
            f"source_name={FONTE_DO_TOM}", f"frequency={TOM_HZ}")).strip()
        if not self._modulo_do_tom.isdigit():
            raise RuntimeError("a peça «fonte do microfone com o tom» não subiu neste runner")
        if self.rodar(("pactl", "set-default-source", FONTE_DO_TOM)) != 0:
            raise RuntimeError("a peça «fonte do microfone como padrão» não subiu neste runner")
        return {"PULSE_SOURCE": FONTE_DO_TOM}

    def medir(self) -> MedidaDoOutroLado:
        from a_rodada_do_proton_candidato import MedidaDoOutroLado

        pasta = self._pasta
        if self._gravacao is not None:
            self._gravacao.terminate()
            self._gravacao.wait(5.0)
            self._gravacao = None
        eco, bytes_no_plastico = 0.0, ""
        if pasta is not None:
            bruto = pasta / "eco.raw"
            if bruto.is_file():
                eco = eco_nos_canais_3_4(bruto.read_bytes())
            gravados = pasta / "output.hex"
            if gravados.is_file():
                bytes_no_plastico = o_report_0x02(gravados.read_text(encoding="utf-8"))
        return MedidaDoOutroLado(eco, bytes_no_plastico, bool(self._modulo_do_tom))

    def desmontar(self) -> None:
        if self._gravacao is not None:
            self._gravacao.terminate()
            self._gravacao = None
        if self._modulo_do_tom.isdigit():
            self.rodar(("pactl", "unload-module", self._modulo_do_tom))
        self._modulo_do_tom = ""
        self.rodar((BINARIO, "gamepad", "off"))
        for lancado in reversed(self._lancados):
            lancado.terminate()
        self._lancados.clear()
