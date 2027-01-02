from __future__ import annotations

import contextlib
import functools
import json
import os
import pathlib
import re
import shlex
import shutil
import socket
import stat
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

ENV_DO_JOGO = "STEAM_COMPAT_DATA_PATH"

_STEAM_LAUNCH_RE = re.compile(r"SteamLaunch AppId=\d")

_STEAM_LAUNCH_APPID_RE = re.compile(r"SteamLaunch AppId=\d+")

_TOKEN_DO_INSTALL_SCRIPT = "Install=1"

PHYS_DO_VPAD = "hefesto-vpad"
UNIQS_DO_VPAD: tuple[str, ...] = ("02:fe:", "hefesto-")
MARCA_NO_NOME = "(Hefesto"

__all__ = [
    "AGULHAS_DO_HEFESTO",
    "ARVORE_DA_STEAM",
    "ASSINATURAS_DE_JOGO",
    "ENV_DO_JOGO",
    "FUNCAO_DO_LEITOR",
    "NOME_DO_REAPER",
    "ORCAMENTO_DA_VARREDURA_S",
    "SERVIDORES_DE_TELA",
    "Segurador",
    "conta_como_jogo",
    "descendentes",
    "e_avaliador_do_install_script",
    "ha_jogo_aberto",
    "main",
    "nos_dos_pads_virtuais",
    "pids_de_jogo",
    "pids_dos_compositores",
    "por_que_conta",
    "raiz_dos_processos",
    "seguradores",
]


ARVORE_DA_STEAM: frozenset[str] = frozenset({"steam", "steamwebhelper"})

NOME_DO_REAPER = "reaper"

AGULHAS_DO_HEFESTO: tuple[str, ...] = (
    "hefesto_dualsense4unix",
    "hefesto-dualsense4unix",
    "hefesto-hidraw-broker",
)

ASSINATURAS_DE_JOGO: tuple[str, ...] = (
    "STEAM_COMPAT_DATA_PATH",
    "SteamGameId",
    "UMU_ID",
    "LUTRIS_GAME_UUID",
)

APARELHOS_DE_VIDEO: tuple[str, ...] = ("/dev/dri/", "/dev/nvidia", "/dev/kfd")

SERVIDORES_DE_TELA: frozenset[str] = frozenset({"Xwayland", "Xorg"})

FUNCAO_DO_LEITOR: dict[str, str] = {
    "heroic": "lançador",
    "lutris": "lançador",
    "itch": "lançador",
    "chrome": "navegador",
    "chromium": "navegador",
    "electron": "aplicativo Electron",
    "input-remapper": "remapeador de entrada",
    "antimicrox": "remapeador de entrada",
    "joystickwake": "remapeador de entrada",
    "aw-watcher": "monitor de atividade",
    "cosmic-osk": "teclado da tela",
    "onboard": "teclado da tela",
    "squeekboard": "teclado da tela",
    "maliit-server": "teclado da tela",
    "wvkbd": "teclado da tela",
}

ORCAMENTO_DA_VARREDURA_S: float = 0.5

RAIZ_PROC: str | None = None
RAIZ_SYS = "/sys"
RAIZ_DEV = "/dev"
RAIZ_RUNTIME: str | None = None


@dataclass(frozen=True)
class Segurador:
    pid: int
    nome: str
    no: str


def _bruto(caminho: str) -> bytes:
    try:
        with open(caminho, "rb") as arquivo:
            return arquivo.read()
    except OSError:
        return b""


def _texto(caminho: str) -> str:
    return _bruto(caminho).replace(b"\0", b" ").decode("utf-8", "replace").strip()


def _entradas(pasta: str) -> list[str]:
    try:
        return os.listdir(pasta)
    except OSError:
        return []


def _alvo_do_link(link: str) -> str:
    try:
        return os.readlink(link)
    except OSError:
        return ""


def _inode(caminho: str) -> int:
    try:
        return os.stat(caminho).st_ino
    except OSError:
        return 0


_MARCA_DO_JOGO = f"{ENV_DO_JOGO}=".encode()
_LIDOS_POR_PROGRAMA: dict[str, dict[int, tuple[str, tuple[str, ...], frozenset[str]]]] = {}


def _chaves_de_jogo() -> tuple[str, ...]:
    return tuple(dict.fromkeys((*ASSINATURAS_DE_JOGO, *_declaradas())))


def _chaves_no_bruto(bruto: bytes, chaves: Iterable[str]) -> frozenset[str]:
    cercado = b"\0" + bruto
    return frozenset(c for c in chaves if b"\0" + c.encode() + b"=" in cercado)


def _assinados(raiz: str, nomes: Iterable[str]) -> dict[int, frozenset[str]]:
    chaves = _chaves_de_jogo()
    antes = _LIDOS_POR_PROGRAMA.get(raiz, {})
    agora: dict[int, tuple[str, tuple[str, ...], frozenset[str]]] = {}
    for nome in nomes:
        if not nome.isdigit():
            continue
        pid = int(nome)
        programa = _alvo_do_link(f"{raiz}/{nome}/exe")
        lido = antes.get(pid)
        if lido is None or lido[0] != programa or lido[1] != chaves:
            lido = (programa, chaves, _chaves_no_bruto(_bruto(f"{raiz}/{nome}/environ"), chaves))
        agora[pid] = lido
    _LIDOS_POR_PROGRAMA.clear()
    _LIDOS_POR_PROGRAMA[raiz] = agora
    return {pid: achadas for pid, (_, _, achadas) in agora.items() if achadas}


def pids_de_jogo(raiz_proc: pathlib.Path | str | None = None) -> set[int]:
    raiz = raiz_dos_processos() if raiz_proc is None else os.fspath(raiz_proc)
    return {pid for pid, achadas in _assinados(raiz, _entradas(raiz)).items()
            if ENV_DO_JOGO in achadas}


def e_avaliador_do_install_script(cmd: str) -> bool:
    achado = _STEAM_LAUNCH_APPID_RE.search(cmd)
    if achado is None:
        return False
    argumentos_do_reaper = cmd[achado.end():].split(" -- ", 1)[0]
    return _TOKEN_DO_INSTALL_SCRIPT in argumentos_do_reaper.split()


def _o_reaper_do_jogo(cmdline: str) -> bool:
    return bool(_STEAM_LAUNCH_RE.search(cmdline)) and not e_avaliador_do_install_script(cmdline)


def _ambiente(raiz_proc: str, pid: int) -> dict[str, bytes]:
    itens = _bruto(os.path.join(raiz_proc, str(pid), "environ")).split(b"\0")
    pares = (item.partition(b"=") for item in itens)
    return {chave.decode("utf-8", "replace"): valor for chave, _, valor in pares}


def _assinaturas_em(ambiente: dict[str, bytes]) -> list[str]:
    return [c for c in (*ASSINATURAS_DE_JOGO, *_declaradas()) if c in ambiente]


def _assinatura_de_jogo(raiz_proc: str, pid: int) -> str | None:
    chaves = _chaves_de_jogo()
    achadas = _chaves_no_bruto(_bruto(os.path.join(raiz_proc, str(pid), "environ")), chaves)
    return next((c for c in chaves if c in achadas), None)


def _usa_o_video(raiz_proc: str, pid: int) -> bool:
    pasta = os.path.join(raiz_proc, str(pid), "fd")
    try:
        descritores = os.listdir(pasta)
    except OSError:
        return os.path.isdir(os.path.dirname(pasta))
    return any(
        _alvo_do_link(os.path.join(pasta, d)).startswith(APARELHOS_DE_VIDEO) for d in descritores
    )


VALIDADE_DO_PREFIXO_S: float = 1.0
_PREFIXOS_DE_FERRAMENTA: dict[tuple[str, bytes], tuple[float, bool]] = {}


def _ferramenta_no_proton(raiz_proc: str, pid: int) -> bool:
    ambiente = _ambiente(raiz_proc, pid)
    if _assinaturas_em(ambiente) != [ENV_DO_JOGO]:
        return False
    chave = (raiz_proc, _MARCA_DO_JOGO + ambiente[ENV_DO_JOGO])
    agora = time.monotonic()
    guardado = _PREFIXOS_DE_FERRAMENTA.get(chave)
    if guardado is None or agora - guardado[0] > VALIDADE_DO_PREFIXO_S:
        _PREFIXOS_DE_FERRAMENTA.clear()
        guardado = (agora, _prefixo_so_de_ferramenta(*chave))
        _PREFIXOS_DE_FERRAMENTA[chave] = guardado
    return guardado[1]


def _prefixo_so_de_ferramenta(raiz_proc: str, marca: bytes) -> bool:
    for vizinho in _pids_da_raiz(raiz_proc):
        bruto = _bruto(os.path.join(raiz_proc, str(vizinho), "environ"))
        if marca not in bruto.split(b"\0"):
            continue
        if (
            _assinaturas_em(_ambiente(raiz_proc, vizinho)) != [ENV_DO_JOGO]
            or _usa_o_video(raiz_proc, vizinho)
            or _descende_do_reaper_do_jogo(raiz_proc, vizinho)
        ):
            return False
    return True


def _pai(raiz_proc: str, pid: int) -> int:
    campos = _texto(os.path.join(raiz_proc, str(pid), "stat")).rpartition(")")[2].split()
    return int(campos[1]) if len(campos) > 1 and campos[1].isdigit() else 0


def _reaper_da_steam_acima(raiz_proc: str, pid: int) -> str | None:
    vistos = {pid}
    atual = _pai(raiz_proc, pid)
    while atual > 1 and atual not in vistos:
        vistos.add(atual)
        pasta = os.path.join(raiz_proc, str(atual))
        if _texto(os.path.join(pasta, "comm")) == NOME_DO_REAPER:
            cmdline = _texto(os.path.join(pasta, "cmdline"))
            if _STEAM_LAUNCH_RE.search(cmdline):
                return cmdline
        atual = _pai(raiz_proc, atual)
    return None


def _descende_do_reaper_do_jogo(raiz_proc: str, pid: int) -> bool:
    acima = _reaper_da_steam_acima(raiz_proc, pid)
    return acima is not None and _o_reaper_do_jogo(acima)


def _descende_do_avaliador_do_install_script(raiz_proc: str, pid: int) -> bool:
    acima = _reaper_da_steam_acima(raiz_proc, pid)
    return acima is not None and e_avaliador_do_install_script(acima)


def _e_do_wine(nome: str) -> bool:
    return nome.startswith("wine") or nome.lower().endswith(".exe")


_DONOS_DOS_SOQUETES: dict[str, tuple[int, int]] = {}


def _modo_e_inode(caminho: str) -> tuple[int, int]:
    try:
        estado = os.stat(caminho)
    except OSError:
        return 0, 0
    return estado.st_mode, estado.st_ino


def _dono_do_soquete(caminho: str) -> int:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as cliente:
            cliente.setblocking(False)
            cliente.connect(caminho)
            credenciais = cliente.getsockopt(
                socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")
            )
    except OSError:
        return 0
    return int(struct.unpack("3i", credenciais)[0])


def pids_dos_compositores(raiz_runtime: str | None = None) -> set[int]:
    raiz = raiz_runtime or RAIZ_RUNTIME or os.environ.get("XDG_RUNTIME_DIR") or ""
    nomes = {nome for nome in _entradas(raiz) if nome.startswith("wayland-")}
    nomes.add(os.environ.get("WAYLAND_DISPLAY", ""))
    pids: set[int] = set()
    for nome in nomes - {""}:
        caminho = os.path.join(raiz, nome)
        modo, ino = _modo_e_inode(caminho)
        if not stat.S_ISSOCK(modo):
            continue
        guardado = _DONOS_DOS_SOQUETES.get(caminho)
        if guardado is None or guardado[0] != ino:
            guardado = (ino, _dono_do_soquete(caminho))
            _DONOS_DOS_SOQUETES[caminho] = guardado
        if guardado[1]:
            pids.add(guardado[1])
    return pids


def _funcao(nome: str, cmdline: str) -> str | None:
    argumentos = cmdline.split()
    candidatos = {nome, *(os.path.basename(a) for a in argumentos[:2])}
    for chave, funcao in FUNCAO_DO_LEITOR.items():
        if any(c == chave or c.startswith(chave + "-") for c in candidatos):
            return funcao
    if candidatos & _janelas_de_fabrica():
        return "lançador"
    return "lançador" if {c.casefold() for c in candidatos} & _programas_declarados() else None


def _pastas_do_menu() -> list[str]:
    lar = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    do_sistema = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [os.path.join(p, "applications") for p in (lar, *do_sistema.split(":")) if p]


def _programa_do_exec(comando: str) -> str:
    try:
        partes = shlex.split(comando)
    except ValueError:
        return ""
    if partes and os.path.basename(partes[0]) == "env":
        partes = [p for p in partes[1:] if "=" not in p and not p.startswith("-")]
    return partes[0] if partes else ""


def _no_disco(programa: str) -> str:
    achado = programa if os.path.isabs(programa) else shutil.which(programa)
    return os.path.realpath(achado) if achado else ""


ESQUEMA_DE_LINK = "x-scheme-handler/"


@functools.lru_cache(maxsize=1)
def _programas_que_abrem_links(
    menu: tuple[tuple[str, int], ...]
) -> frozenset[tuple[str, str]]:
    programas: set[tuple[str, str]] = set()
    for pasta, _ in menu:
        for entrada in _entradas(pasta):
            if not entrada.endswith(".desktop"):
                continue
            texto = _bruto(os.path.join(pasta, entrada)).decode("utf-8", "replace")
            campos = dict(re.findall(
                r"^(MimeType|Exec|StartupWMClass)=(.*)$", texto.partition("\n[")[0], re.M))
            if ESQUEMA_DE_LINK in campos.get("MimeType", ""):
                classe = campos.get("StartupWMClass", "").strip() or entrada[:-len(".desktop")]
                programas.add((_programa_do_exec(campos.get("Exec", "")), classe))
    return frozenset(programas)


def _e_jogo_do_caderno(classe: str) -> bool:
    if not __package__:
        return False
    try:
        from hefesto_dualsense4unix.integrations.jogos_locais import (
            jogo_da_janela,
            jogos_de_janela_prontos,
        )

        return jogo_da_janela(classe, jogos_de_janela_prontos()) is not None
    except Exception:
        return False


def _abre_links(raiz_proc: str, pid: int) -> bool:
    pasta = os.path.join(raiz_proc, str(pid))
    executavel = _alvo_do_link(os.path.join(pasta, "exe")).removesuffix(" (deleted)")
    argumentos = _bruto(os.path.join(pasta, "cmdline")).decode("utf-8", "replace").split("\0")[:2]
    dele = {os.path.realpath(a) for a in (executavel, *argumentos) if os.path.isabs(a)}
    ambiente = dict(
        par.split("=", 1)
        for par in _bruto(os.path.join(pasta, "environ")).decode("utf-8", "replace").split("\0")
        if par.startswith(("APPIMAGE=", "APPDIR="))
    )
    if ambiente.get("APPDIR") and executavel.startswith(ambiente["APPDIR"].rstrip("/") + "/"):
        dele.add(os.path.realpath(ambiente.get("APPIMAGE", "/")))
    menu = []
    for do_menu in _pastas_do_menu():
        with contextlib.suppress(OSError):
            menu.append((do_menu, os.stat(do_menu).st_mtime_ns))
    dele -= {"", _no_disco("flatpak")}
    abrem = [classe for programa, classe in _programas_que_abrem_links(tuple(menu))
             if programa and _no_disco(programa) in dele]
    return bool(abrem) and not any(_e_jogo_do_caderno(classe) for classe in abrem)


@functools.lru_cache(maxsize=1)
def _janelas_de_fabrica() -> frozenset[str]:
    de_fabrica = pathlib.Path(__file__).resolve().parent.parent / "mods" / "de_fabrica"
    nomes: set[str] = set()
    for manifesto in de_fabrica.glob("*/hefesto-mod.json"):
        with contextlib.suppress(OSError, ValueError, KeyError):
            bloco = json.loads(manifesto.read_text(encoding="utf-8"))["lancador"]
            nomes.update(bloco.get("janelas_do_programa", ()))
    return frozenset(nomes)


def _unidade(raiz_proc: str, pid: int) -> str | None:
    linhas = _texto(os.path.join(raiz_proc, str(pid), "cgroup")).splitlines()
    linha = next((x for x in linhas if x.startswith("0::")), linhas[0] if linhas else "")
    partes = [p for p in linha.partition("::")[2].split("/") if p.endswith((".service", ".scope"))]
    return partes[-1] if partes else None


def por_que_conta(
    nome: str,
    cmdline: str,
    *,
    pid: int,
    meu_pid: int,
    raiz_proc: str | None = None,
    compositores: Callable[[], set[int]] = pids_dos_compositores,
) -> tuple[bool, str]:
    raiz = raiz_dos_processos() if raiz_proc is None else raiz_proc
    if pid == meu_pid or any(agulha in cmdline for agulha in AGULHAS_DO_HEFESTO):
        return False, "o Hefesto"
    if nome in ARVORE_DA_STEAM:
        return False, "a Steam"
    if nome == NOME_DO_REAPER:
        if _o_reaper_do_jogo(cmdline):
            return True, "o reaper do jogo"
        return False, "o reaper fora de jogo"
    if _descende_do_avaliador_do_install_script(raiz, pid):
        return False, "o avaliador do script de instalação da Steam"
    assinatura = _assinatura_de_jogo(raiz, pid)
    if assinatura is not None:
        if _ferramenta_no_proton(raiz, pid):
            return False, "ferramenta no Proton, sem vídeo"
        return True, f"{assinatura} no ambiente"
    if _descende_do_reaper_do_jogo(raiz, pid):
        return True, "descende do reaper do jogo"
    if _e_do_wine(nome):
        return True, "o Wine"
    if nome in SERVIDORES_DE_TELA or pid in compositores():
        return False, "o compositor da sessão"
    funcao = _funcao(nome, cmdline)
    if funcao is not None:
        return False, funcao
    if "--type=" in cmdline:
        return False, "processo auxiliar do Chromium ou do Electron"
    unidade = _unidade(raiz, pid)
    if unidade is not None and unidade.endswith(".service") and not unidade.startswith("app-"):
        return False, f"serviço de fundo ({unidade})"
    if _abre_links(raiz, pid):
        return False, "lançador, loja ou navegador"
    return True, "aplicativo aberto que lê o controle"


def conta_como_jogo(
    nome: str, cmdline: str, *, pid: int, meu_pid: int, raiz_proc: str | None = None
) -> bool:
    return por_que_conta(nome, cmdline, pid=pid, meu_pid=meu_pid, raiz_proc=raiz_proc)[0]


def _so_o_caminho(raiz_proc: str, pid: str, descritor: str) -> bool:
    ficha = _texto(os.path.join(raiz_proc, pid, "fdinfo", descritor))
    flags = re.search(r"^flags:\s*([0-7]+)", ficha, re.MULTILINE)
    return flags is not None and bool(int(flags[1], 8) & os.O_PATH)


TETO_DO_FIND_S: float = 2.0


def _descritores_dos_nos(
    raiz_proc: str, pids: list[int], nomes: set[str]
) -> dict[int, list[str]] | None:
    programa = shutil.which("find")
    if programa is None or not pids:
        return None
    pastas = [os.path.join(raiz_proc, str(pid), "fd") for pid in pids]
    aponta = [termo for nome in sorted(nomes) for termo in ("-lname", f"*/{nome}", "-o")]
    try:
        saida = subprocess.run(
            [programa, *pastas, "-maxdepth", "1", "(", *aponta, "-name", "fd", ")", "-print"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={"LC_ALL": "C"}, timeout=TETO_DO_FIND_S, check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    achados: dict[int, list[str]] = {}
    for linha in os.fsdecode(saida).splitlines():
        pasta, _, descritor = linha.rpartition("/")
        if descritor == "fd":
            achados.setdefault(int(os.path.basename(pasta)), [])
        else:
            achados.setdefault(int(os.path.basename(os.path.dirname(pasta))), []).append(descritor)
    return achados or None


def _varrer(
    alvos: dict[int, str],
    raiz_proc: str,
    todos_os_nos: bool,
    a_partir_de: int = 0,
    parou: list[int] | None = None,
) -> tuple[list[Segurador], bool]:
    nomes_dos_nos = {os.path.basename(caminho) for caminho in alvos.values()}
    achados: list[Segurador] = []
    pids = sorted(int(e) for e in _entradas(raiz_proc) if e.isdigit())
    pids = [pid for pid in pids if pid >= a_partir_de]
    por_pid = _descritores_dos_nos(raiz_proc, pids, nomes_dos_nos)
    prazo = time.monotonic() + ORCAMENTO_DA_VARREDURA_S
    for pid in pids if por_pid is None else sorted(por_pid):
        entrada = str(pid)
        pasta = os.path.join(raiz_proc, entrada, "fd")
        vistos: set[str] = set()
        for descritor in _entradas(pasta) if por_pid is None else por_pid[pid]:
            if time.monotonic() > prazo:
                if parou is not None:
                    parou.append(pid)
                return achados, False
            link = os.path.join(pasta, descritor)
            if os.path.basename(_alvo_do_link(link)) not in nomes_dos_nos:
                continue
            ino = _inode(link)
            no = alvos.get(ino)
            if no is None or no in vistos or _so_o_caminho(raiz_proc, entrada, descritor):
                continue
            vistos.add(no)
            nome = _texto(os.path.join(raiz_proc, entrada, "comm"))
            achados.append(Segurador(pid=int(entrada), nome=nome, no=no))
            if not todos_os_nos:
                break
    return achados, True


def seguradores(
    alvos: dict[int, str], *, raiz_proc: str | None = None, todos_os_nos: bool = False
) -> list[Segurador]:
    if not alvos:
        return []
    return _varrer(alvos, raiz_dos_processos() if raiz_proc is None else raiz_proc, todos_os_nos)[0]


def _e_do_hefesto(phys: str, uniq: str, nome: str) -> bool:
    uniq = uniq.casefold()
    return (
        phys.casefold().startswith(PHYS_DO_VPAD)
        or uniq.startswith(UNIQS_DO_VPAD)
        or MARCA_NO_NOME in nome
    )


def nos_dos_pads_virtuais(
    raiz_sys: str | None = None, raiz_dev: str | None = None
) -> dict[int, str]:
    sys_ = RAIZ_SYS if raiz_sys is None else raiz_sys
    dev = RAIZ_DEV if raiz_dev is None else raiz_dev
    nos: list[str] = []
    classe = os.path.join(sys_, "class", "hidraw")
    for no in _entradas(classe):
        campos = dict(
            linha.partition("=")[::2]
            for linha in _texto(os.path.join(classe, no, "device", "uevent")).splitlines()
        )
        if _e_do_hefesto(campos.get("HID_PHYS", ""), campos.get("HID_UNIQ", ""),
                         campos.get("HID_NAME", "")):
            nos.append(os.path.join(dev, no))
    classe = os.path.join(sys_, "class", "input")
    for no in _entradas(classe):
        if not no.startswith(("event", "js")):
            continue
        aparelho = os.path.join(classe, no, "device")
        if _e_do_hefesto(*(_texto(os.path.join(aparelho, f)) for f in ("phys", "uniq", "name"))):
            nos.append(os.path.join(dev, "input", no))
    return {ino: no for no in nos if (ino := _inode(no))}


def raiz_dos_processos() -> str:
    return RAIZ_PROC or os.environ.get("HEFESTO_RAIZ_PROC") or "/proc"


class NaoSeiError(Exception):
    ...


def _pids_da_raiz(raiz: str) -> list[int]:
    try:
        nomes = os.listdir(raiz)
    except OSError as erro:
        raise NaoSeiError(f"{raiz} não se lê") from erro
    return [int(nome) for nome in nomes if nome.isdigit()]


class _MemoriaDosPads:
    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._vigia: object = None
        self._chave: tuple[str, frozenset[tuple[int, str]]] | None = None
        self._achados: list[Segurador] = []
        self._a_partir_de = 0
        self._inteira = False

    def _mexeram(self, alvos: dict[int, str]) -> bool:
        if self._vigia is None:
            try:
                from hefesto_dualsense4unix.integrations.quem_segura_o_pad import VigiaDosNos
            except ImportError:
                self._vigia = False
            else:
                self._vigia = VigiaDosNos()
        mexeram = getattr(self._vigia, "mexeram", None)
        return True if mexeram is None else bool(mexeram(alvos))

    def varrer(self, alvos: dict[int, str], raiz_proc: str) -> tuple[list[Segurador], bool]:
        with self._trava:
            chave = (raiz_proc, frozenset(alvos.items()))
            mexeram = self._mexeram(alvos)
            saiu = any(
                not os.path.isdir(os.path.join(raiz_proc, str(s.pid))) for s in self._achados
            )
            if chave != self._chave or mexeram or saiu:
                self._chave = chave
                self._achados = []
                self._a_partir_de = 0
                self._inteira = False
            if self._inteira:
                return list(self._achados), True
            parou: list[int] = []
            pedaco, inteira = _varrer(alvos, raiz_proc, False, self._a_partir_de, parou)
            if not inteira and parou[0] <= self._a_partir_de:
                self._achados = []
                self._a_partir_de = 0
                return list(pedaco), False
            self._achados += [s for s in pedaco if s not in self._achados]
            self._a_partir_de = 0 if inteira else parou[0]
            self._inteira = inteira
            return list(self._achados), inteira


_MEMORIA = _MemoriaDosPads()


def ha_jogo_aberto(
    raiz_proc: str | None = None,
    raiz_sys: str | None = None,
    raiz_dev: str | None = None,
    *,
    meu_pid: int | None = None,
    levanta_na_duvida: bool = False,
) -> bool:
    memoria = raiz_proc is None and raiz_sys is None and raiz_dev is None
    raiz = raiz_dos_processos() if raiz_proc is None else raiz_proc
    eu = os.getpid() if meu_pid is None else meu_pid
    try:
        pids = _pids_da_raiz(raiz)
    except NaoSeiError:
        if levanta_na_duvida:
            raise
        return True
    assinados = set(_assinados(raiz, map(str, pids)))
    if _algum_conta(assinados, raiz, eu):
        return True
    alvos = nos_dos_pads_virtuais(raiz_sys, raiz_dev)
    if not alvos:
        return False
    achados, inteira = _MEMORIA.varrer(alvos, raiz) if memoria else _varrer(alvos, raiz, False)
    if not inteira:
        if levanta_na_duvida:
            raise NaoSeiError("a varredura dos pads virtuais estourou o orçamento")
        return True
    return _algum_conta({s.pid for s in achados} - assinados, raiz, eu)


def _algum_conta(pids: Iterable[int], raiz: str, eu: int) -> bool:
    return any(
        conta_como_jogo(
            _texto(os.path.join(raiz, str(pid), "comm")),
            _texto(os.path.join(raiz, str(pid), "cmdline")),
            pid=pid, meu_pid=eu, raiz_proc=raiz,
        )
        for pid in pids
    )


def descendentes(pids: Iterable[int], raiz_proc: str | None = None) -> list[int]:
    raiz = raiz_dos_processos() if raiz_proc is None else raiz_proc
    filhos: dict[int, list[int]] = {}
    for entrada in _entradas(raiz):
        if entrada.isdigit():
            filhos.setdefault(_pai(raiz, int(entrada)), []).append(int(entrada))
    fila, achados = list(pids), []
    vistos = set(fila)
    while fila:
        for filho in filhos.get(fila.pop(), []):
            if filho not in vistos:
                vistos.add(filho)
                achados.append(filho)
                fila.append(filho)
    return achados


COM_JOGO = 0
SEM_JOGO = 10
USO = 2
NAO_SEI = 3


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    raizes = dict(zip(args[1::2], args[2::2], strict=False))
    if not args or args[0] != "--ha-jogo" or set(raizes) - {"--proc", "--sys", "--dev"}:
        print("uso: quem_o_jogo_le.py --ha-jogo [--proc RAIZ] [--sys RAIZ] [--dev RAIZ]",
              file=sys.stderr)
        return USO
    try:
        jogo = ha_jogo_aberto(raizes.get("--proc"), raizes.get("--sys"), raizes.get("--dev"),
                              levanta_na_duvida=True)
    except Exception as erro:
        print(f"quem_o_jogo_le.py: não sei se há jogo ({type(erro).__name__})", file=sys.stderr)
        return NAO_SEI
    return COM_JOGO if jogo else SEM_JOGO


def _declaradas() -> tuple[str, ...]:
    if not __package__:
        return ()
    try:
        from hefesto_dualsense4unix.integrations.censo_dos_lancadores import o_que_se_declarou

        return o_que_se_declarou().assinaturas
    except Exception:
        return ()


def _programas_declarados() -> frozenset[str]:
    if not __package__:
        return frozenset()
    try:
        from hefesto_dualsense4unix.profiles.steam_app import janelas_de_lancador

        return janelas_de_lancador()
    except Exception:
        return frozenset()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
