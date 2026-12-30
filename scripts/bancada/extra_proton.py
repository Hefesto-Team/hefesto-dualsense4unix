from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from bancada.casa import UNIDADE, exigir_a_vm, rodar
from bancada.contrato import RAIZ, Cenario, Leitura, Passo
from bancada.jogo import de_quem
from bancada.som import (
    MESA,
    TAXA,
    TAXA_DA_HAPTICA_NO_RADIO,
    Captura,
    ambiente,
    em_real,
    nivel_em,
    pactl,
)

EMPRESTADO = Path("/tmp/emprestado")
LAR = Path("/home/bancada")
POR_CIMA = Path("/tmp/proton-da-bancada")
APPID = "3357650"
PISO_DO_TOM_DB = -50.0
PRAZO_DO_PROTON_S = 180.0
SOM_HZ, PASSO_DO_SOM_HZ = 700.0, 200.0
HAPTICA_HZ, PASSO_DA_HAPTICA_HZ = 100.0, 50.0
ABERTOS = re.compile(r"/dev/(snd/pcmC\d+D\d+p|hidraw\d+)$")
DO_PAD, NOTA = "alsa_output.usb-Sony", "HEFESTO"
CANAIS = frozenset({"proton.haptica", "proton.som", "proton.tom", "proton.motores", "proton.falante",
                    "proton.controles", "proton.sem_erro", "proton.mudas", "proton.fora_do_som"})
LIDO: dict[tuple[str, int | None], tuple[Any, float]] = {}


def tons(quantos: int, primeiro: float, passo: float) -> list[float]:
    return [primeiro + passo * n for n in range(quantos)]


def lugar_da_saida(nome: str) -> int | None:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import marca_do_aparelho

    return next((lugar for lugar, controle in MESA.controles().items()
                 if f"{NOTA}{marca_do_aparelho(controle.endereco)}-" in nome), None)


def o_mais_forte(x: Any, hzs: Sequence[float], taxa: int = TAXA) -> tuple[float, float]:
    niveis = [(max(nivel_em(x[:, c], hz, taxa) for c in range(x.shape[1])), hz) for hz in hzs]
    return max(niveis, default=(-120.0, 0.0))


def abertos_pelo_jogo(marca: str) -> dict[str, list[str]]:
    achados: dict[str, set[str]] = {}
    for pasta in Path("/proc").glob("[0-9]*"):
        with contextlib.suppress(OSError):
            if marca.encode() not in (pasta / "environ").read_bytes():
                continue
            nome = (pasta / "comm").read_text().strip()
            for fd in (pasta / "fd").iterdir():
                with contextlib.suppress(OSError):
                    if no := ABERTOS.search(os.readlink(fd)):
                        achados.setdefault(nome, set()).add(no[1])
    return {nome: sorted(x) for nome, x in achados.items()}


def placas_abertas() -> dict[str, str]:
    return {str(x.parent.relative_to("/proc/asound")): x.read_text().replace("\n", " ").strip()
            for x in Path("/proc/asound").glob("card*/pcm*p/sub0/status")}


def livrar_as_placas() -> None:
    for placa in json.loads(pactl("--format=json", "list", "cards") or "[]"):
        if DO_PAD.removeprefix("alsa_output.") in placa["name"]:
            pactl("set-card-profile", placa["name"], "off")
    limite = time.monotonic() + 10
    while time.monotonic() < limite:
        if all(x == "closed" for x in placas_abertas().values()):
            return
        time.sleep(0.2)
    raise RuntimeError(f"a placa do controle seguiu aberta: {placas_abertas()}")


def tirar_a_saida(lugar: int) -> None:
    for linha in pactl("list", "short", "modules").splitlines():
        numero, _nome, argumentos = [*linha.split("\t"), "", ""][:3]
        nome = next((x for x in argumentos.split() if x.startswith("sink_name=")), "")
        if DO_PAD in nome and lugar_da_saida(nome) == lugar:
            pactl("unload-module", numero)
            return
    raise RuntimeError(f"a saída do controle {lugar} não está no servidor de som")


def lidas(caderno: Path) -> list[Any]:
    linhas = []
    with contextlib.suppress(OSError):
        for crua in caderno.read_bytes().split(b"\n")[:-1]:
            with contextlib.suppress(ValueError):
                linhas.append(json.loads(crua))
    return linhas


def as_do_controle(linhas: Sequence[Any]) -> int:
    return sum(x["prova"] == "saida" and x["controle"] > 0 for x in linhas)


def as_que_tocam_e_as_mudas(linhas: Sequence[Any]) -> tuple[int, int]:
    tocam = [x["erro"] == "00000000" and x["andou"] > 0 for x in linhas if x["prova"] == "toque" and x["id"]]
    return sum(tocam), len(tocam) - sum(tocam)


def com_escrita_de_mentira(nome: str) -> Path:
    alvo = POR_CIMA / nome / "junto"
    if alvo.is_mount():
        return alvo
    cima, obra = POR_CIMA / nome / "cima", POR_CIMA / nome / "obra"
    for pasta in (alvo, cima, obra):
        pasta.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-t", "overlay", "overlay", "-o",
                    f"lowerdir={EMPRESTADO / nome},upperdir={cima},workdir={obra}", str(alvo)], check=True)
    trancas = [alvo, *(p for p in (alvo / "dist.lock", *alvo.glob("*/files/.ref")) if p.exists())]
    subprocess.run(["chown", "bancada:bancada", *map(str, trancas)], check=True)
    return alvo


class TocaPeloProton:
    gestos = frozenset({"proton.toca", "proton.abre", "proton.mede", "proton.fecha", "proton.livra", "proton.tira"})

    def __init__(self) -> None:
        self._vez, self._cenario = 0, ""
        self._filho: subprocess.Popen[bytes] | None = None
        self._ouvidos: dict[str, Captura] = {}
        self._nascidas: dict[str, str] = {}
        self._saida, self._caderno, self._comeco, self._medidas = Path(), Path(), 0.0, 0

    def montar(self, cenario: Cenario) -> None:
        LIDO.clear()
        self._vez, self._cenario = 0, cenario.id

    def desmontar(self) -> None:
        self._largar()

    def _largar(self) -> None:
        for captura in self._ouvidos.values():
            captura.parar()
        self._ouvidos, self._nascidas = {}, {}
        if self._filho is not None and self._filho.poll() is None:
            self._filho.kill()
        self._filho = None

    def fazer(self, passo: Passo) -> None:
        exigir_a_vm()
        v = dict(passo.valores)
        if passo.faz == "proton.mede":
            self._medir(float(v.get("por_s", 2.0)))
            return
        if passo.faz == "proton.fecha":
            self._fechar()
            return
        if passo.faz == "proton.livra":
            livrar_as_placas()
            return
        if passo.faz == "proton.tira":
            tirar_a_saida(passo.em or 1)
            return
        segundos = float(v.pop("s", 6.0))
        self._abrir(v, segundos)
        if passo.faz == "proton.toca":
            self._medir(segundos / 2)
            self._fechar()

    def _ouvir(self) -> None:
        for linha in pactl("list", "sinks", "short").splitlines():
            indice, nome = linha.split("\t")[:2]
            if nome.startswith(DO_PAD) and NOTA in nome and self._nascidas.get(nome) != indice:
                if nome in self._ouvidos:
                    self._ouvidos.pop(nome).parar()
                self._nascidas[nome] = indice
                self._ouvidos[nome] = Captura(f"{nome}.monitor", 4)

    def _abrir(self, v: dict[str, Any], segundos: float) -> None:
        self._largar()
        qual = str(v.pop("qual", "ge"))
        toque = EMPRESTADO / "toque/toque.exe"
        for peca in (EMPRESTADO / qual / "proton", EMPRESTADO / "runtime/_v2-entry-point", toque):
            if not peca.is_file():
                raise RuntimeError(f"a bancada não recebeu {peca}")
        proton = com_escrita_de_mentira(qual) / "proton"
        runtime = com_escrita_de_mentira("runtime") / "_v2-entry-point"
        self._vez, self._medidas = self._vez + 1, 0
        self._saida = Path(os.environ.get("BANCADA_SAIDA", "/tmp")) / f"{self._cenario}-{self._vez}-{qual}"
        self._saida.mkdir(parents=True, exist_ok=True)
        prefixo = LAR / f"prefixo-{qual}"
        subprocess.run(["install", "-d", "-o", "bancada", "-g", "bancada", str(prefixo),
                        str(LAR / "steam"), "/tmp/pv-da-bancada"], check=True)
        appid = str(v.pop("appid", APPID))
        ambiente_do_jogo = {
            **ambiente(), "HOME": str(LAR), "USER": "bancada", "LOGNAME": "bancada",
            "STEAM_COMPAT_DATA_PATH": str(prefixo), "STEAM_COMPAT_CLIENT_INSTALL_PATH": str(LAR / "steam"),
            "STEAM_COMPAT_MOUNTS": f"{POR_CIMA}:{EMPRESTADO}",
            "PRESSURE_VESSEL_VARIABLE_DIR": "/tmp/pv-da-bancada",
            "SteamAppId": appid, "SteamGameId": appid, "STEAM_COMPAT_APP_ID": appid,
            "WINEDEBUG": "+pulse,+mmdevapi", "HEFESTO_TOQUE": str(self._vez),
            **{c: str(w) for c, w in v.pop("ambiente", {}).items()}}
        for nome in ("PYTHONPATH", "PYTHONDONTWRITEBYTECODE", "PULSE_RUNTIME_PATH"):
            ambiente_do_jogo.pop(nome, None)
        self._caderno = LAR / f"toque-{self._vez}.txt"
        lancador = [str(RAIZ / "assets/hefesto-launch.sh")] if v.pop("lancador", True) else ["env"]
        comando = [*lancador, str(runtime), "--verb=waitforexitandrun", "--", str(proton), "waitforexitandrun",
                   str(toque), str(segundos), f"Z:{self._caderno}", *(["todos"] if v.pop("todos", False) else [])]
        sem_a_steam = [x if x != "waitforexitandrun" else "runinprefix" for x in comando]
        espera = time.monotonic() + 20
        while not self._ouvidos:
            if time.monotonic() > espera:
                raise RuntimeError("a saída do controle virtual não nasceu em 20 s")
            time.sleep(0.5)
            self._ouvir()
        with (self._saida / "erros.txt").open("wb") as erros:
            for tentativa in (comando, sem_a_steam):
                self._caderno.unlink(missing_ok=True)
                self._filho = subprocess.Popen(tentativa, cwd=LAR, env=ambiente_do_jogo, stdout=erros, stderr=erros,
                                               stdin=subprocess.DEVNULL, **de_quem("evdev"))
                limite = time.monotonic() + PRAZO_DO_PROTON_S
                while self._filho.poll() is None and time.monotonic() < limite:
                    if any(x["prova"] == "tocando" for x in lidas(self._caderno)):
                        self._comeco = time.monotonic()
                        return
                    time.sleep(0.05)
                if self._filho.poll() is None:
                    self._filho.kill()
        raise RuntimeError(f"a sonda não tocou em {PRAZO_DO_PROTON_S:.0f} s: veja {self._saida.name}/erros.txt")

    def _medir(self, segundos: float) -> None:
        self._ouvir()
        desde = time.monotonic()
        time.sleep(segundos)
        vistos = {"abertos": abertos_pelo_jogo(f"HEFESTO_TOQUE={self._vez}"),
                  "fluxos": json.loads(pactl("--format=json", "list", "sink-inputs") or "[]"),
                  "placas": placas_abertas(),
                  "saidas": json.loads(pactl("--format=json", "list", "sinks") or "[]")}
        linhas = lidas(self._caderno)
        abertas = [x for x in linhas if x["prova"] == "abriu" and x["do_hid"]]
        som = tons(len(abertas), SOM_HZ, PASSO_DO_SOM_HZ)
        haptica = tons(len(abertas), HAPTICA_HZ, PASSO_DA_HAPTICA_HZ)
        lido: dict[tuple[str, int | None], Any] = {
            ("proton.controles", None): as_do_controle(linhas),
            ("proton.fora_do_som", None): sum(
                no.startswith("snd/") for nos in vistos["abertos"].values() for no in nos)}
        caiu: dict[str, dict[float, float]] = {}
        for nome, captura in self._ouvidos.items():
            x = em_real(captura.fita.trecho(desde)[1])
            lugar = lugar_da_saida(nome)
            nivel, hz = o_mais_forte(x[:, 2:], haptica)
            lido["proton.haptica", lugar], lido["proton.tom", lugar] = nivel, hz if nivel > PISO_DO_TOM_DB else 0.0
            lido["proton.som", lugar] = o_mais_forte(x[:, :2], som)[0]
            caiu[f"saida {lugar}"] = {hz: o_mais_forte(x[:, 2:], [hz])[0] for hz in haptica}
        for lugar in MESA.controles():
            with contextlib.suppress(Exception):
                _inicio, falante, motores = MESA.saida(lugar, desde)
                taxa = TAXA if MESA.placa(lugar) else TAXA_DA_HAPTICA_NO_RADIO
                lido["proton.falante", lugar] = o_mais_forte(falante, som)[0]
                lido["proton.motores", lugar] = o_mais_forte(motores, haptica, taxa)[0]
                caiu[f"motores {lugar}"] = {hz: o_mais_forte(motores, [hz], taxa)[0] for hz in haptica}
        agora = time.monotonic()
        LIDO.update({chave: (valor, agora) for chave, valor in lido.items()})
        self._medidas += 1
        (self._saida / f"medido-{self._medidas}.json").write_text(json.dumps(
            {f"{canal} {em or ''}".strip(): valor for (canal, em), valor in lido.items()} | {
                "caiu": caiu, **vistos}, ensure_ascii=False, indent=1), encoding="utf-8")

    def _fechar(self) -> None:
        if self._filho is None:
            return
        limite = time.monotonic() + PRAZO_DO_PROTON_S
        while self._filho.poll() is None and time.monotonic() < limite:
            if any(x["prova"] == "fim" for x in lidas(self._caderno)):
                break
            time.sleep(0.05)
        with contextlib.suppress(subprocess.TimeoutExpired):
            self._filho.wait(20)
        self._largar()
        linhas = lidas(self._caderno)
        (self._saida / "linhas.json").write_text(
            json.dumps(linhas, ensure_ascii=False, indent=1), encoding="utf-8")
        (self._saida / "servico.txt").write_text(rodar(
            "journalctl", f"_SYSTEMD_USER_UNIT={UNIDADE}", "-o", "short-monotonic", "--no-pager"),
            encoding="utf-8")
        tocam, mudas = as_que_tocam_e_as_mudas(linhas)
        LIDO["proton.sem_erro", None] = (tocam, time.monotonic())
        if any(x["prova"] == "fim" for x in linhas):
            LIDO["proton.mudas", None] = (mudas, time.monotonic())


class OuveOProton:
    canais = CANAIS
    no_compasso: frozenset[str] = frozenset()

    def comecar(self, cenario: Cenario) -> None:
        LIDO.clear()

    def parar(self) -> None:
        return None

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if (canal, em) not in LIDO:
            return ()
        valor, quando = LIDO[canal, em]
        return (Leitura(canal, em, valor, quando),)


ESTIMULOS = (TocaPeloProton,)
OBSERVADORES = (OuveOProton,)
