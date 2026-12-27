#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import wave
from collections.abc import Callable
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "src"), str(RAIZ / "scripts")]

from hefesto_dualsense4unix.integrations import microfone_filtrado as filtro

TAXA = 48000
ANTES_S = 4.0
DEPOIS_S = 1.0
CANAL = "hefesto_mic_aabbcc000001"
DENTRO = "HEFESTO_ENSAIO_DO_FILTRO_ISOLADO"
RUIDO_DB = -62.0
ATRASO_DO_ECO_S = 0.04
MEIO_TOM_CENTS = 50.0
PISO_DO_QUADRO_DB = -60.0

NOTAS: tuple[tuple[float, float], ...] = (
    (293.7, 0.6), (440.0, 1.2), (349.2, 0.6), (523.3, 2.0), (392.0, 0.5), (659.3, 1.0),
    (246.9, 1.5), (587.3, 0.7), (329.6, 2.0), (784.0, 0.8), (220.0, 1.0), (493.9, 1.6),
)
OUTRAS_NOTAS: tuple[tuple[float, float], ...] = (
    (311.1, 0.9), (233.1, 1.3), (415.3, 0.7), (277.2, 1.6), (370.0, 1.1), (554.4, 0.8),
    (207.7, 1.4), (466.2, 1.0), (622.3, 1.2), (261.6, 1.5), (740.0, 0.9), (311.1, 1.1),
)
PAUSA_S = 0.2

VARIANTES: dict[str, tuple[dict[str, str], bool]] = {
    "produto": ({}, True),
    "sem_supressor": ({"webrtc.noise_suppression": "false"}, True),
    "sem_referencia": ({}, False),
    "sem_os_dois": ({"webrtc.noise_suppression": "false"}, False),
}


def em_db(x: np.ndarray) -> float:
    return float(10 * np.log10(np.mean(np.square(x)) + 1e-12)) if len(x) else -120.0


def no_nivel(x: np.ndarray, db: float) -> np.ndarray:
    soa = x[np.abs(x) > np.abs(x).max() * 0.02]
    return x * 10 ** ((db - em_db(soa)) / 20)


def trechos(notas: tuple[tuple[float, float], ...]) -> list[tuple[float, float, float]]:
    saida, agora = [], 0.0
    for hz, dura in notas:
        saida.append((hz, agora, agora + dura))
        agora += dura + PAUSA_S
    return saida


def melodia(notas: tuple[tuple[float, float], ...], harmonicos: dict[int, float], *,
            vibrato: float, sopro: float, escala: float = 1.0) -> np.ndarray:
    sorte = np.random.default_rng(7)
    partes = trechos(notas)
    x = np.zeros(int((partes[-1][2] + PAUSA_S) * TAXA))
    for hz, de, ate in partes:
        n = int((ate - de) * TAXA)
        t = np.arange(n) / TAXA
        deriva = np.convolve(sorte.standard_normal(n + 4800), np.ones(4800) / 4800, "valid")[:n]
        curva = hz * escala * (1 + vibrato * np.sin(2 * np.pi * 5.2 * t) + 0.15 * deriva)
        fase = 2 * np.pi * np.cumsum(curva) / TAXA
        nota = sum(forca * np.sin(k * fase) for k, forca in harmonicos.items())
        nota = nota + sopro * sorte.standard_normal(n)
        borda = np.minimum(1, np.minimum(t / 0.05, (ate - de - t) / 0.08))
        x[int(de * TAXA):int(de * TAXA) + n] += nota * np.clip(borda, 0, 1)
    return x


def murmurio(escala: float = 1.0) -> np.ndarray:
    return melodia(NOTAS, {1: 1.0, 2: 0.35, 3: 0.12, 4: 0.05}, vibrato=0.006, sopro=0.01,
                   escala=escala)


def assobio() -> np.ndarray:
    return melodia(NOTAS, {1: 1.0, 2: 0.02}, vibrato=0.008, sopro=0.02, escala=3.0)


def instrumento(notas: tuple[tuple[float, float], ...]) -> np.ndarray:
    return melodia(notas, {1: 1.0, 2: 0.6, 3: 0.4, 4: 0.3, 5: 0.2, 8: 0.1}, vibrato=0.0, sopro=0.0)


def orquestra() -> np.ndarray:
    camadas = [instrumento(tuple((hz * razao, dura) for hz, dura in OUTRAS_NOTAS))
               for razao in (0.5, 1.0, 1.26, 1.5, 2.0)]
    x = sum(camada * forca for camada, forca in zip(camadas, (1, 1, 0.7, 0.7, 0.5), strict=True))
    batida = np.random.default_rng(5).standard_normal(4800) * np.exp(-np.arange(4800) / 700)
    for i in range(0, len(x) - 4800, TAXA // 2):
        x[i:i + 4800] += batida
    return x


def musicas() -> dict[str, np.ndarray]:
    atraso = int(0.15 * TAXA)
    desafinada = instrumento(tuple((hz * 2 ** (30 / 1200), dura) for hz, dura in NOTAS))
    return {"a mesma": instrumento(NOTAS),
            "a mesma, 150 ms depois e 30 cents acima": np.r_[np.zeros(atraso), desafinada[:-atraso]],
            "outra": instrumento(OUTRAS_NOTAS), "orquestra": orquestra()}


def ler_wav(onde: Path) -> np.ndarray:
    with wave.open(str(onde)) as arquivo:
        taxa, canais = arquivo.getframerate(), arquivo.getnchannels()
        cru = np.frombuffer(arquivo.readframes(arquivo.getnframes()), "<i2").astype(float) / 32768
    x = cru.reshape(-1, canais).mean(1)
    if taxa == TAXA:
        return x
    n = round(len(x) * TAXA / taxa)
    return np.interp(np.arange(n) * taxa / TAXA, np.arange(len(x)), x)


def escrever_wav(onde: Path, x: np.ndarray) -> None:
    with wave.open(str(onde), "wb") as arquivo:
        arquivo.setnchannels(x.shape[1])
        arquivo.setsampwidth(2)
        arquivo.setframerate(TAXA)
        arquivo.writeframes(np.clip(np.rint(x * 32767), -32768, 32767).astype("<i2").tobytes())


def altura(quadro: np.ndarray, de: float, ate: float) -> tuple[float, float]:
    n = len(quadro)
    meio = n // 2
    junto = np.fft.irfft(np.fft.rfft(quadro, 2 * n) * np.conj(np.fft.rfft(quadro[:meio], 2 * n)))
    soma = np.r_[0.0, np.cumsum(quadro ** 2)]
    atrasos = np.arange(meio)
    dif = soma[meio] + soma[atrasos + meio] - soma[atrasos] - 2 * junto[:meio]
    media = np.ones(meio)
    media[1:] = dif[1:] * atrasos[1:] / (np.cumsum(dif[1:]) + 1e-20)
    a, b = max(2, int(TAXA / ate)), min(meio - 2, int(TAXA / de))
    abaixo = np.nonzero(media[a:b] < 0.15)[0]
    i = a + int(abaixo[0] if len(abaixo) else np.argmin(media[a:b]))
    while i + 1 < b and media[i + 1] < media[i]:
        i += 1
    y0, y1, y2 = media[i - 1:i + 2]
    curva = y0 - 2 * y1 + y2
    return TAXA / (i + (0.5 * (y0 - y2) / curva if curva else 0.0)), float(media[i])


def nota_ouvida(x: np.ndarray, hz: float) -> float:
    quadro, passo = 2400, 960
    certos = total = 0
    for i in range(0, len(x) - quadro + 1, passo):
        total += 1
        pedaco = x[i:i + quadro]
        if em_db(pedaco) < PISO_DO_QUADRO_DB:
            continue
        lida, incerteza = altura(pedaco, 80.0, 3000.0)
        certos += incerteza < 0.3 and abs(1200 * np.log2(lida / hz)) < MEIO_TOM_CENTS
    return certos / total if total else 0.0


def atraso_de(cru: np.ndarray, x: np.ndarray) -> int:
    n = 1 << (len(cru) + len(x)).bit_length()
    cruz = np.fft.irfft(np.fft.rfft(x, n) * np.conj(np.fft.rfft(cru, n)), n)
    return int(np.argmax(np.abs(cruz[:TAXA // 5])))


def medir(cru: np.ndarray, x: np.ndarray, comeco: int,
          partes: list[tuple[float, float, float]], escala: float) -> dict[str, Any]:
    quedas, finais, ouvidas = [], [], []
    for hz, de, ate in partes:
        a, b = (comeco + int(s * TAXA) for s in (de, ate))
        fim = b - int(0.1 * TAXA)
        quarto = max(a, fim - int(0.25 * TAXA))
        quedas.append(em_db(x[a:b]) - em_db(cru[a:b]))
        finais.append(em_db(x[quarto:fim]) - em_db(cru[quarto:fim]))
        if escala:
            ouvidas.append(nota_ouvida(x[a:b], hz * escala))
    a, b = comeco + int(partes[0][1] * TAXA), comeco + int(partes[-1][2] * TAXA)
    lido: dict[str, Any] = {
        "sobra_db": round(em_db(x[a:b]) - em_db(cru[a:b]), 1),
        "pior_trecho_db": round(min(quedas), 1),
        "fim_do_trecho_db": round(float(np.median(finais)), 1),
        "nivel_dbfs": round(em_db(x[a:b]), 1),
    }
    if escala:
        lido["tempo_com_a_nota_certa"] = round(float(np.mean(ouvidas)), 2)
        lido["notas_reconhecidas"] = f"{sum(o >= 0.5 for o in ouvidas)}/{len(ouvidas)}"
    return lido


def conf_do_servidor(gravadores: int) -> str:
    def no(nome: str, classe: str, canais: list[str], prioridade: int) -> str:
        return (
            "{ factory = adapter args = { factory.name = support.null-audio-sink "
            f"node.name = {nome} media.class = {classe} audio.rate = {TAXA} "
            f"audio.channels = {len(canais)} audio.position = [ {' '.join(canais)} ] "
            f"priority.session = {prioridade} monitor.channel-volumes = false "
            "object.linger = true } }")

    aux = [f"AUX{i}" for i in range(8)]
    return "\n".join([
        f"context.properties = {{ core.daemon = true core.name = pipewire-0 "
        f"default.clock.rate = {TAXA} default.clock.quantum = 480 default.clock.min-quantum = 480 "
        "default.clock.max-quantum = 480 }",
        "context.spa-libs = { audio.convert.* = audioconvert/libspa-audioconvert "
        "support.* = support/libspa-support }",
        "context.modules = [",
        *(f"{{ name = libpipewire-module-{m} }}" for m in (
            "protocol-native", "metadata", "spa-node-factory", "client-node", "adapter",
            "link-factory", "session-manager", "access")),
        "]",
        "context.objects = [",
        no("tv", "Audio/Sink", ["FL", "FR"], 3000),
        no("mudo", "Audio/Sink", ["FL", "FR"], 10),
        no("mesa", "Audio/Sink", aux[:3], 5),
        no("fita", "Audio/Sink", aux[:gravadores], 4),
        no(CANAL, "Audio/Source/Virtual", ["MONO"], 100),
        "]",
        "",
    ])


def conf_da_variante(nome: str) -> str:
    ajustes, com_referencia = VARIANTES[nome]
    guardados = filtro.AJUSTES_DO_FILTRO
    filtro.AJUSTES_DO_FILTRO = tuple((c, ajustes.get(c, v)) for c, v in guardados)
    try:
        texto = filtro.conf_do_filtro(CANAL, nome)
    finally:
        filtro.AJUSTES_DO_FILTRO = guardados
    marca = CANAL.removeprefix("hefesto_mic_")
    for velho in (filtro.nome_da_voz(CANAL), filtro.entrada_do_filtro(CANAL),
                  f"hefesto-voz-referencia-{marca}"):
        texto = texto.replace(f'"{velho}"', f'"{velho}-{nome}"')
    if not com_referencia:
        alvo = f'node.name = "hefesto-voz-referencia-{marca}-{nome}"'
        assert alvo in texto
        texto = texto.replace(alvo, f"{alvo} target.object = mudo")
    return texto


def esperar(pronto: Callable[[], Any], queixa: str, prazo: float = 15.0) -> None:
    fim = time.monotonic() + prazo
    while not pronto():
        if time.monotonic() > fim:
            raise SystemExit(f"não medido: {queixa}")
        time.sleep(0.1)


def sair(*argv: str) -> str:
    return subprocess.run(argv, capture_output=True, text=True, timeout=15, check=False).stdout


class Servidor:
    def __init__(self, pasta: Path) -> None:
        self.pasta = pasta
        self.filhos: list[subprocess.Popen[bytes]] = []
        self.canais = ["cru", *VARIANTES]

    def _lancar(self, nome: str, *argv: str) -> subprocess.Popen[bytes]:
        with (self.pasta / f"{nome}.log").open("wb") as registro:
            filho = subprocess.Popen(argv, stdout=registro, stderr=registro)
        self.filhos.append(filho)
        return filho

    def _ligar(self, saida: str, entrada: str) -> None:
        feito = subprocess.run(["pw-link", saida, entrada], capture_output=True, text=True,
                               timeout=15, check=False)
        if feito.returncode:
            raise SystemExit(f"não medido: {saida} -> {entrada}: {feito.stderr.strip()}")

    def subir(self) -> None:
        conf = self.pasta / "servidor.conf"
        conf.write_text(conf_do_servidor(len(self.canais)))
        self._lancar("pipewire", "pipewire", "-c", str(conf))
        esperar(lambda: "fita" in sair("pw-cli", "ls", "Node"), "o servidor não subiu")
        self._lancar("wireplumber", "wireplumber", "-p", "policy")
        esperar(lambda: "mesa:monitor_AUX2" in sair("pw-link", "-o"), "as portas não nasceram")
        for nome in VARIANTES:
            texto = self.pasta / f"{nome}.conf"
            texto.write_text(conf_da_variante(nome))
            self._lancar(nome, "pipewire", "-c", str(texto))
        for nome in VARIANTES:
            esperar(lambda n=nome: self.saida_de(n) in sair("pw-link", "-o"),
                    f"a voz {nome} não nasceu")
        self._ligar("mesa:monitor_AUX0", f"{CANAL}:input_MONO")
        self._ligar("mesa:monitor_AUX1", "tv:playback_FL")
        self._ligar("mesa:monitor_AUX2", "tv:playback_FR")
        for i, nome in enumerate(self.canais):
            self._ligar(self.saida_de(nome), f"fita:playback_AUX{i}")
        time.sleep(3)
        (self.pasta / "ligacoes.txt").write_text(sair("pw-link", "-l"))

    def saida_de(self, nome: str) -> str:
        if nome == "cru":
            return f"{CANAL}:capture_MONO"
        return f"{filtro.nome_da_voz(CANAL)}-{nome}:capture_MONO"

    def passar(self, x: np.ndarray, nome: str) -> np.ndarray:
        toca, grava = self.pasta / f"{nome}-entra.wav", self.pasta / f"{nome}-sai.wav"
        escrever_wav(toca, x)
        n = len(self.canais)
        gravador = self._lancar(
            f"{nome}-grava", "pw-cat", "-r", "--target", "fita", "-P",
            "{ stream.capture.sink = true }", "--rate", str(TAXA), "--channels", str(n),
            "--channel-map", ",".join(f"AUX{i}" for i in range(n)), "--format", "s16", str(grava))
        time.sleep(1)
        subprocess.run(["pw-cat", "-p", "--target", "mesa", "--channel-map", "AUX0,AUX1,AUX2",
                        str(toca)], timeout=len(x) / TAXA + 30, check=True, capture_output=True)
        time.sleep(0.5)
        gravador.send_signal(2)
        gravador.wait(timeout=10)
        self.filhos.remove(gravador)
        with wave.open(str(grava)) as arquivo:
            cru = np.frombuffer(arquivo.readframes(arquivo.getnframes()), "<i2")
        return cru.reshape(-1, n).astype(float) / 32768

    def descer(self) -> None:
        for filho in reversed(self.filhos):
            filho.terminate()
        for filho in self.filhos:
            filho.wait(timeout=10)


def montar(sinal: np.ndarray, musica: np.ndarray | None, eco_db: float | None,
           ruido_db: float) -> np.ndarray:
    antes = int(ANTES_S * TAXA)
    n = antes + len(sinal) + int(DEPOIS_S * TAXA)
    mic = np.random.default_rng(11).standard_normal(n) * 10 ** (ruido_db / 20)
    mic[antes:antes + len(sinal)] += sinal
    tv = np.zeros(n)
    if musica is not None:
        tv[:] = np.resize(np.r_[musica[-antes:], musica, musica], n)
        if eco_db is not None:
            atraso = int(ATRASO_DO_ECO_S * TAXA)
            sala = np.zeros(atraso + 4800)
            sala[atraso] = 1.0
            sorte = np.random.default_rng(3)
            sala[atraso + 1:] = 0.02 * sorte.standard_normal(4799) * np.exp(-np.arange(4799) / 900)
            volta = np.fft.irfft(np.fft.rfft(tv, 2 * n) * np.fft.rfft(sala, 2 * n))[:n]
            mic += volta * 10 ** (eco_db / 20)
    return np.stack([mic, tv, tv], 1)


def casos(fala: np.ndarray) -> list[tuple[str, np.ndarray, str, float | None, float, float]]:
    mudo = np.zeros(len(murmurio()))
    sinais = {"fala": (no_nivel(fala, -30), 0.0), "murmurio": (no_nivel(murmurio(), -34), 1.0),
              "assobio": (no_nivel(assobio(), -30), 3.0)}
    lista = []
    for nome, (x, escala) in sinais.items():
        lista.append((nome, x, "sem música", None, RUIDO_DB, escala))
        for qual in musicas():
            lista.append((nome, x, qual, None, RUIDO_DB, escala))
            lista.append((nome, x, qual, -20.0, RUIDO_DB, escala))
    lista += [
        ("murmurio baixo", no_nivel(murmurio(), -46), "sem música", None, RUIDO_DB, 1.0),
        ("murmurio alto", no_nivel(murmurio(), -22), "sem música", None, RUIDO_DB, 1.0),
        ("murmurio grave", no_nivel(murmurio(0.5), -34), "sem música", None, RUIDO_DB, 0.5),
        ("murmurio com ventilador", no_nivel(murmurio(), -34), "sem música", None, -45.0, 1.0),
        ("so o eco", mudo, "outra", -20.0, RUIDO_DB, 0.0),
        ("so o eco", mudo, "orquestra", -20.0, RUIDO_DB, 0.0),
        ("so o ventilador", mudo, "sem música", None, -45.0, 0.0),
    ]
    return lista


def ensaiar(saida: Path, fala: np.ndarray, so: str, guardar: bool) -> int:
    pasta = Path(mkdtemp(prefix="filtro-"))
    servidor = Servidor(pasta)
    linhas: list[dict[str, Any]] = []
    try:
        servidor.subir()
        shutil.copy(pasta / "ligacoes.txt", saida / "ligacoes.txt")
        for i, (nome, x, qual, eco, ruido, escala) in enumerate(casos(fala)):
            if so and so != nome:
                continue
            musica = musicas().get(qual)
            tocada = None if musica is None else no_nivel(musica, -20)
            montado = montar(x, tocada, eco, ruido)
            gravado = servidor.passar(montado, f"caso{i}")
            entrada = montado[:, 0]
            comeco = int(ANTES_S * TAXA)
            if np.abs(gravado[:, 0]).max() == 0:
                raise SystemExit(f"não medido: o cru não chegou em {nome}")
            n = 1 << (len(entrada) + len(gravado)).bit_length()
            cruz = np.fft.irfft(np.fft.rfft(gravado[:, 0], n) * np.conj(np.fft.rfft(entrada, n)), n)
            onde = int(np.argmax(cruz[:len(gravado)]))
            partes = trechos(NOTAS) if escala or not np.any(x) else [
                (0.0, s, s + 1.0) for s in range(int(len(x) / TAXA))]
            cru = gravado[:, 0]
            for c, canal in enumerate(servidor.canais):
                atraso = atraso_de(cru, gravado[:, c])
                lido = medir(cru, np.r_[gravado[atraso:, c], np.zeros(atraso)], onde + comeco,
                             partes, escala)
                linhas.append({"sinal": nome, "musica": qual, "eco_db": eco, "canal": canal,
                               "atraso_ms": round(atraso / 48, 1), **lido})
                print(json.dumps(linhas[-1], ensure_ascii=False), flush=True)
                if canal == "cru" and eco is None and lido.get("tempo_com_a_nota_certa", 1) < 0.9:
                    raise SystemExit(f"não medido: a régua não lê a nota nem no cru, em {nome}")
            if guardar:
                np.save(saida / f"caso{i}.npy", gravado.astype(np.float32))
    finally:
        servidor.descer()
        for registro in pasta.glob("*.log"):
            shutil.copy(registro, saida)
        shutil.rmtree(pasta, ignore_errors=True)
    versao = sair("pipewire", "--version").splitlines()[-1]
    carga = Path("/proc/loadavg").read_text().strip()
    (saida / "medidas.json").write_text(json.dumps(
        {"pipewire": versao, "carga": carga, "linhas": linhas}, ensure_ascii=False, indent=1))
    return 0


def isolar(saida: Path) -> int:
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        print("não medido: falta o bwrap, e sem ele nada roda", file=sys.stderr)
        return 75
    lar = "/tmp/lar"
    ambiente = {"HOME": lar, "XDG_RUNTIME_DIR": "/tmp/fios", "XDG_CONFIG_HOME": f"{lar}/config",
                "XDG_STATE_HOME": f"{lar}/estado", "XDG_CACHE_HOME": f"{lar}/cache",
                "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONPATH": os.environ.get("PYTHONPATH", ""), DENTRO: "1"}
    argv = [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/run",
            "--tmpfs", "/tmp", "--dir", "/tmp/fios", "--dir", lar, "--ro-bind", str(RAIZ),
            str(RAIZ), "--bind", str(saida), str(saida), "--unshare-pid", "--unshare-net",
            "--die-with-parent", "--clearenv"]
    for chave, valor in ambiente.items():
        argv += ["--setenv", chave, valor]
    return subprocess.run([*argv, sys.executable, *sys.argv], check=False).returncode


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Quanto da fala, do murmúrio e do assobio sobra depois da voz limpa, num "
                    "PipeWire só do ensaio, sem placa de som e sem o servidor de quem usa.")
    parser.add_argument("--saida", type=Path, required=True)
    parser.add_argument("--fala", type=Path, required=True, help="um WAV de alguém falando")
    parser.add_argument("--so", default="", help="só este sinal")
    parser.add_argument("--guardar", action="store_true", help="guarda o que cada canal gravou")
    args = parser.parse_args()
    saida = args.saida.resolve()
    saida.mkdir(parents=True, exist_ok=True)
    if os.environ.get(DENTRO) != "1":
        return isolar(saida)
    if Path("/dev/snd").exists():
        print("não medido: há placa de som à vista", file=sys.stderr)
        return 75
    return ensaiar(saida, ler_wav(args.fala), args.so, args.guardar)


if __name__ == "__main__":
    raise SystemExit(main())
