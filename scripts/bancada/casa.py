from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import socket
import subprocess
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, ClassVar

from bancada.contrato import HERDADOS, RAIZ, REGRAS_DO_SOM, Cenario, Leitura, Passo, a_cura
from bancada.dentro_da_vm.retrato import mudou, retrato
from hefesto_dualsense4unix.utils.estimulos import NOME_DOS_ESTIMULOS, geracoes_dos_estimulos
from hefesto_dualsense4unix.utils.leitura_do_diario import LinhaDoDiario, ler_a_linha

QUEM = "bancada"
NUMERO = 1500
INSTALADOR_DO_SOM = "scripts/fix_wireplumber_default_source.sh"
ONDE_ELE_DIZ = ("\n_wp_forma() {", "\nreadonly ROTEIRO_QUEM_VE_DST=")
DESTINOS_DO_SOM = """
for nome in "${!DROPIN_@}" "${!ROTEIRO_@}"; do
    [[ $nome != *_DST ]] || printf '%s\\n' "${!nome}"
done
"""
LISTA_DO_PRODUTO = "scripts/lib/o_lar_do_install.sh"
DIZER_A_LISTA = 'source "$1"; printf "%s\\n" "${ROOT_PELO_RECIBO[@]}"'
LAR = Path("/home/bancada")
CORRIDA = Path(f"/run/user/{NUMERO}")
UNIDADE = "hefesto-dualsense4unix.service"
SESSAO = "sessao-da-bancada.service"
SOQUETE = CORRIDA / "hefesto-dualsense4unix" / "hefesto-dualsense4unix.sock"
DO_LAR = (".config/hefesto-dualsense4unix", ".local/state/hefesto-dualsense4unix",
          ".local/share/hefesto-dualsense4unix", ".cache/hefesto-dualsense4unix",
          ".local/state/wireplumber", ".config/autostart")
PRAZO_DO_COMANDO_S = 60.0
PASSO_DA_ESPERA_S = 0.05
JANELA_DA_CPU_S = 1.0
NOME_DA_CASA = "Hefesto - "
MARCA_DA_CASA = "Hefesto"
BROKER = "hefesto-hidraw-broker.service"
DO_SOM = ("wireplumber.service", "pipewire-pulse.service", "pipewire.service")
PRAZO_DOS_NOS_S = 40.0
PAR = {"maquina.instala": ("./install.sh", "--native", "--yes"),
       "maquina.desinstala": ("./uninstall.sh", "--yes")}
SEM_COMO = {
    "maquina.suspende": "a máquina virtual não suspende: o virtio-pci devolve -95 e ela não volta",
    "maquina.radio_reinicia": "a máquina virtual não tem adaptador Bluetooth",
    "servico.evento": "o barramento de eventos do serviço não tem porta de fora",
}
RUIDO = (r"^/etc/(passwd|group|shadow|gshadow|subuid|subgid)-$", r"^/etc/ld\.so\.cache$",
         r"^/var/lib/(systemd|sudo|dpkg|apt|NetworkManager)/", r"^/var/tmp/",
         r"/__pycache__/", r"^/home/bancada/\.(cache|local/state)/(wireplumber|mesa)",
         r"^/home/bancada/\.cache/(fontconfig|gstreamer-1\.0|flatpak|pip)/",
         r"^/home/bancada/\.(local/share/(flatpak|containers)/|config/(pulse|cni)/)", r"/mimeinfo\.cache$",
         r"^/etc/\.pwd\.lock$", r"^(?!.*hefesto).*/$")
GUARDADO = (r"^/etc/bluetooth/main\.conf\.bak\.hefesto-",
            r"^/home/bancada/\.config/hefesto-dualsense4unix\.backup-")
REGISTRO = LAR / DO_LAR[1] / NOME_DOS_ESTIMULOS


def na_vm(cmdline: Path = Path("/proc/cmdline")) -> bool:
    return "virtme" in cmdline.read_text(encoding="utf-8") and socket.gethostname() == QUEM


def exigir_a_vm() -> None:
    if not na_vm():
        raise RuntimeError("a casa só mexe no sistema dentro da máquina virtual")


def rodar(*comando: str, checar: bool = True, prazo_s: float = PRAZO_DO_COMANDO_S) -> str:
    feito = subprocess.run(comando, capture_output=True, text=True, check=False, timeout=prazo_s,
                           stdin=subprocess.DEVNULL)
    if checar and feito.returncode != 0:
        raise RuntimeError(f"{' '.join(comando[:6])} saiu com {feito.returncode}: "
                           f"{(feito.stderr or feito.stdout).strip()[-300:]}")
    return feito.stdout


def da_pessoa(*comando: str, checar: bool = True, prazo_s: float = PRAZO_DO_COMANDO_S) -> str:
    return rodar("runuser", "-u", QUEM, "--", "env", f"HOME={LAR}", f"XDG_RUNTIME_DIR={CORRIDA}",
                 f"DBUS_SESSION_BUS_ADDRESS=unix:path={CORRIDA}/bus",
                 f"PATH={LAR}/.local/bin:/usr/bin:/bin", *comando, checar=checar, prazo_s=prazo_s)


def o_par(gesto: str, mais: Sequence[str], prazo_s: float) -> str:
    return rodar(
        "runuser", "-u", QUEM, "--", "env", "-i", f"HOME={LAR}", f"USER={QUEM}", f"LOGNAME={QUEM}",
        "LANG=C.UTF-8", "TERM=dumb", "XDG_SESSION_TYPE=wayland", f"XDG_RUNTIME_DIR={CORRIDA}",
        f"DBUS_SESSION_BUS_ADDRESS=unix:path={CORRIDA}/bus", "PIP_NO_INDEX=1",
        "PIP_FIND_LINKS=/tmp/pacotes/rodas", "PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
        "bash", *PAR[gesto], *mais, prazo_s=prazo_s)


class Disco:
    antes: ClassVar[dict[str, str]] = {}
    mudou: ClassVar[list[str]] = []
    guardou: ClassVar[list[str]] = []
    quando: ClassVar[float] = 0.0
    dito: ClassVar[list[str]] = []

    @classmethod
    def ver(cls, de_novo: bool = False) -> None:
        agora = retrato(Path("/proc/self/mounts").read_text(encoding="utf-8"))
        if de_novo:
            cls.antes = agora
        inteiro = mudou(cls.antes, agora, RUIDO)
        cls.mudou = mudou(cls.antes, agora, (*RUIDO, *GUARDADO))
        cls.guardou = [x for x in inteiro if x not in cls.mudou]
        cls.quando = time.monotonic()


def do_servico(*comando: str, checar: bool = True) -> str:
    return da_pessoa("systemctl", "--user", *comando, checar=checar)


def propriedades() -> dict[str, str]:
    cru = do_servico("show", UNIDADE, "-p", "ActiveState", "-p", "NRestarts", "-p", "MainPID")
    return dict(x.split("=", 1) for x in cru.splitlines() if "=" in x)


def esperar(pronto: Callable[[], bool], prazo_s: float, o_que: str) -> None:
    fim = time.monotonic() + prazo_s
    while not pronto():
        if time.monotonic() > fim:
            raise TimeoutError(f"{o_que} não veio em {prazo_s:g} s")
        time.sleep(PASSO_DA_ESPERA_S)


def nomes_dos_nos(origem: Path = Path("/proc/bus/input/devices")) -> list[str]:
    return re.findall(r'^N: Name="(.*)"$', origem.read_text(encoding="utf-8"), re.M)


def nos_virtuais() -> list[str]:
    return [n for n in nomes_dos_nos() if n.startswith(NOME_DA_CASA)]


def arrancar(raiz: Path, valores: Mapping[str, Any]) -> tuple[Path, bytes]:
    arquivo, de, para = a_cura(valores)
    alvo = (raiz / arquivo).resolve()
    if not alvo.is_relative_to(raiz.resolve()):
        raise ValueError(f"a cura aponta para fora da árvore: {arquivo}")
    inteiro = alvo.read_bytes()
    if inteiro.count(de.encode()) < 1:
        raise LookupError(f"o trecho da cura não existe mais em {arquivo}")
    por_no_lugar(raiz, alvo, inteiro.replace(de.encode(), para.encode(), 1))
    return alvo, inteiro


def onde_o_instalador_poe(raiz: Path) -> dict[str, Path]:
    texto = (raiz / INSTALADOR_DO_SOM).read_text(encoding="utf-8")
    comeca = texto.index(ONDE_ELE_DIZ[0])
    acaba = texto.index("\n", texto.index(ONDE_ELE_DIZ[1], comeca) + 1)
    ambiente = {n: v for n, v in os.environ.items() if not n.startswith("XDG_")}
    feito = subprocess.run(["bash", "-euc", texto[comeca:acaba] + DESTINOS_DO_SOM],
                           env={**ambiente, "HOME": str(LAR), "ROOT_DIR": str(raiz)}, capture_output=True, text=True, check=True)
    return {Path(destino).name: Path(destino) for destino in feito.stdout.splitlines()}


def bordas(registro: Path) -> Iterator[dict[str, Any]]:
    for geracao in reversed(geracoes_dos_estimulos(registro)):
        if geracao.is_file():
            inteiras = geracao.read_text(encoding="utf-8").rpartition("\n")[0]
            yield from (x for x in map(json.loads, inteiras.splitlines()) if x["tipo"] == "borda")


def do_lugar(campos: Mapping[str, Any], em: int | None) -> bool:
    from bancada.controle import endereco_na_mesa

    if em is None:
        return True
    endereco = endereco_na_mesa(em).replace(":", "")
    return any(isinstance(x, str) and x.lower().replace(":", "") == endereco for x in campos.values())


def por_no_lugar(raiz: Path, alvo: Path, conteudo: bytes) -> None:
    regra = alvo.parent == (raiz / REGRAS_DO_SOM).resolve()
    no_lar = onde_o_instalador_poe(raiz).get(alvo.name) if regra else None
    alvo.write_bytes(conteudo)
    if no_lar and no_lar.is_file():
        no_lar.write_bytes(conteudo)


def o_herdado(raiz: Path) -> list[str]:
    lista = rodar("bash", "-euc", DIZER_A_LISTA, "bash", str(raiz / LISTA_DO_PRODUTO)).splitlines()
    return [x for x in lista if os.path.lexists(x) and not (os.path.isdir(x) and not os.listdir(x))]


def tirar_o_herdado(raiz: Path) -> int:
    herdado = o_herdado(raiz)
    if herdado:
        rodar("rm", "-rf", "--", *herdado, checar=False)
    if ficou := o_herdado(raiz):
        raise RuntimeError(f"a máquina nua ainda tem o produto do PC: {', '.join(ficou)}")
    return len(herdado)


class Casa:
    gestos = frozenset({"servico.sobe", "servico.para", "servico.reinicia", "servico.morre",
                        "sessao.entra", "sessao.sai", "casa.arranca", "maquina.conta",
                        *PAR, *SEM_COMO})

    def __init__(self) -> None:
        self._arrancadas: list[tuple[Path, bytes]] = []
        self._montada = False

    def montar(self, cenario: Cenario) -> None:
        if cenario.nivel != "kernel":
            return
        exigir_a_vm()
        gestos = {i.faz for i in cenario.roteiro if isinstance(i, Passo)}
        nua = os.environ.get("BANCADA_NUA") == "1"
        if nua != bool(gestos & PAR.keys()):
            raise RuntimeError("o install pede a máquina sem o produto, e só ele")
        self._montada = not nua
        if nua:
            tirados = tirar_o_herdado(RAIZ)
            (Path(os.environ["BANCADA_SAIDA"]) / HERDADOS).write_text(str(tirados), encoding="utf-8")
            self._sessao("start")
            Disco.ver(de_novo=True)
            return
        self._zerar()
        rodar("loginctl", "enable-linger", QUEM)
        self._sessao("start")
        esperar(lambda: do_servico("is-active", "default.target", checar=False).strip() == "active",
                20.0, "o gerente da sessão")
        do_servico("start", *DO_SOM)
        if "servico.sobe" not in gestos:
            do_servico("start", UNIDADE)

    def fazer(self, passo: Passo) -> None:
        exigir_a_vm()
        if passo.faz in SEM_COMO:
            raise NotImplementedError(SEM_COMO[passo.faz])
        if passo.faz in PAR:
            Disco.dito += o_par(passo.faz, passo.valores.get("mais", ()),
                                 passo.por_s or 600.0).splitlines()
            Disco.ver()
        elif passo.faz == "maquina.conta":
            na_frente = bool(passo.valores["na_frente"])
            rodar("chvt", "1" if na_frente else "2")
            esperar(lambda: self._na_frente() == ("active" if na_frente else ""), 10.0, "a conta")
        elif passo.faz == "casa.arranca":
            self._arrancadas.append(arrancar(RAIZ, passo.valores))
        elif passo.faz.startswith("sessao."):
            self._sessao("start" if passo.faz == "sessao.entra" else "stop")
        elif passo.faz == "servico.morre":
            do_servico("kill", "--kill-whom=main", "--signal=KILL", UNIDADE)
        else:
            verbo = {"servico.sobe": "start", "servico.para": "stop",
                     "servico.reinicia": "restart"}[passo.faz]
            do_servico(verbo, "--no-block", UNIDADE)

    def desmontar(self) -> None:
        if self._montada:
            self._zerar()
            self._montada = False

    def _sessao(self, verbo: str) -> None:
        rodar("systemctl", verbo, SESSAO)
        if verbo == "start":
            rodar("chvt", "1")
        quer = "active" if verbo == "start" else ""
        esperar(lambda: self._na_frente() == quer, 10.0, f"a sessão ({verbo})")

    def _na_frente(self) -> str:
        ativa = rodar("loginctl", "show-seat", "seat0", "-p", "ActiveSession", "--value").strip()
        return "active" if ativa else ""

    def _zerar(self) -> None:
        do_servico("stop", UNIDADE, checar=False)
        do_servico("reset-failed", UNIDADE, *DO_SOM, checar=False)
        do_servico("stop", *DO_SOM, checar=False)
        rodar("systemctl", "stop", BROKER, checar=False)
        esperar(lambda: not any(MARCA_DA_CASA in n for n in nomes_dos_nos()), PRAZO_DOS_NOS_S,
                "a saída dos nós virtuais do cenário anterior")
        for alvo, inteiro in reversed(self._arrancadas):
            por_no_lugar(RAIZ, alvo, inteiro)
        self._arrancadas.clear()
        for pasta in DO_LAR:
            shutil.rmtree(LAR / pasta, ignore_errors=True)


class OlhoDaCasa:
    canais = frozenset({"servico.estimulo", "unidade.estado", "unidade.reinicios", "unidade.vidas", "unidade.diario",
                        "unidade.nivel", "unidade.controles", "unidade.fios", "unidade.cpu",
                        "no.virtual", "no.virtuais", "maquina.arquivos", "maquina.sobra",
                        "maquina.guardado"})

    def __init__(self) -> None:
        self._cursor = ""
        self._linhas: list[tuple[float, str]] = []
        self._lidas: list[tuple[float, LinhaDoDiario]] = []
        self._vidas: set[str] = set()
        self._gasto: tuple[str, float, float] | None = None

    def comecar(self, cenario: Cenario) -> None:
        if cenario.nivel != "kernel":
            return
        exigir_a_vm()
        ultima = rodar("journalctl", "-n", "1", "-o", "json", "--output-fields=MESSAGE",
                       "--no-pager").strip()
        self._cursor = json.loads(ultima)["__CURSOR"] if ultima else ""

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        exigir_a_vm()
        if canal in ("unidade.diario", "unidade.nivel"):
            self._andar()
            return [Leitura(canal, em, x.evento if canal == "unidade.diario" else x.nivel, quando, x.campos)
                    for quando, x in self._lidas if quando >= desde and do_lugar(x.campos, em)]
        if canal == "servico.estimulo":
            return [Leitura(canal, x["em"], x["estimulo"], x["mono"], {**x["valores"], "origem": x["origem"]})
                    for x in bordas(REGISTRO) if x["mono"] >= desde and em in (None, x["em"])]
        if canal == "maquina.arquivos":
            return [Leitura(canal, em, len(Disco.mudou), Disco.quando)]
        if canal in ("maquina.sobra", "maquina.guardado"):
            linhas = Disco.mudou if canal == "maquina.sobra" else Disco.guardou
            return [Leitura(canal, em, x, Disco.quando) for x in linhas]
        agora = time.monotonic()
        return [Leitura(canal, em, valor, agora) for valor in self._agora(canal)]

    def parar(self) -> None:
        self._linhas.clear()
        self._lidas.clear()

    def diario(self) -> str:
        self._andar()
        return "\n".join([*Disco.dito, *(f"mudou {x}" for x in Disco.mudou),
                          *(f"guardou {x}" for x in Disco.guardou),
                          *(f"{quando:.3f} {texto}" for quando, texto in self._linhas)])

    def _agora(self, canal: str) -> list[Any]:
        if canal == "no.virtual":
            return list(nos_virtuais())
        if canal == "no.virtuais":
            return [len(nos_virtuais())]
        if canal == "unidade.controles":
            return self._controles()
        tem = propriedades()
        if (pid := tem["MainPID"]) != "0":
            self._vidas.add(pid)
        if canal == "unidade.vidas":
            return [len(self._vidas)]
        if canal == "unidade.reinicios":
            return [int(tem["NRestarts"])]
        if canal == "unidade.estado":
            return [tem["ActiveState"]]
        if pid == "0":
            return []
        return self._fios(pid) if canal == "unidade.fios" else self._cpu(pid)

    def _fios(self, pid: str) -> list[int]:
        try:
            return [len(os.listdir(f"/proc/{pid}/task"))]
        except FileNotFoundError:
            return []

    def _cpu(self, pid: str) -> list[float]:
        try:
            campos = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()
        except FileNotFoundError:
            return []
        agora = time.monotonic()
        gasto = (int(campos[11]) + int(campos[12])) / os.sysconf("SC_CLK_TCK")
        if self._gasto is None or self._gasto[0] != pid:
            self._gasto = (pid, agora, gasto)
            return []
        _, antes, gastava = self._gasto
        if agora - antes < JANELA_DA_CPU_S:
            return []
        self._gasto = (pid, agora, gasto)
        return [round(100 * (gasto - gastava) / (agora - antes), 2)]

    def _controles(self) -> list[int]:
        from hefesto_dualsense4unix.cli.ipc_client import IpcClient, IpcError

        async def perguntar() -> Any:
            async with IpcClient.connect(SOQUETE) as cliente:
                return await cliente.call(
                    "daemon.state_full", {"entradas": False, "saude": False}, timeout=2.0)

        try:
            estado = asyncio.run(perguntar())
        except (IpcError, OSError):
            return []
        return [sum(1 for c in estado.get("controllers") or [] if c.get("connected"))]

    def _andar(self) -> None:
        depois = ["--after-cursor", self._cursor] if self._cursor else []
        cru = rodar("journalctl", f"_SYSTEMD_USER_UNIT={UNIDADE}", "-o", "json", "--no-pager",
                    *depois)
        for linha in cru.splitlines():
            item = json.loads(linha)
            self._cursor = item["__CURSOR"]
            texto = item.get("MESSAGE") or ""
            if isinstance(texto, list):
                texto = bytes(texto).decode("utf-8", "replace")
            quando = int(item["__MONOTONIC_TIMESTAMP"]) / 1e6
            self._linhas.append((quando, str(texto)))
            if (lida := ler_a_linha(str(texto))) and lida.nivel:
                self._lidas.append((quando, lida))


ESTIMULOS = (Casa,)
OBSERVADORES = (OlhoDaCasa,)
