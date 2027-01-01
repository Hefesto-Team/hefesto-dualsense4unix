from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import hashlib
import hmac
import inspect
import json
import math
import os
import re
import secrets
import shutil
import socket
import struct
import tempfile
import time
from collections import deque
from collections.abc import Awaitable, Callable, Coroutine, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core import acessivel
from hefesto_dualsense4unix.core.events import DEFAULT_QUEUE_MAXSIZE, EventBus, EventTopic
from hefesto_dualsense4unix.core.roteador_de_movimento import PESO_DA_MIRA, TODOS_OS_CONTROLES
from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor
from hefesto_dualsense4unix.daemon.ipc_rumble_policy import ESCALA_DA_VIBRACAO
from hefesto_dualsense4unix.daemon.protocolo_do_ipc import (
    CODE_INVALID_PARAMS,
    CODE_INVALID_REQUEST,
    CODE_METHOD_NOT_FOUND,
    CODE_PARSE_ERROR,
    MAX_PAYLOAD_BYTES,
    PROTOCOL_VERSION,
)
from hefesto_dualsense4unix.daemon.subsystems.rumble import CAMPO_DA_EXTENSAO
from hefesto_dualsense4unix.integrations.leitor_do_estado import (
    TOPICO_DA_MEMORIA,
    ChavesDaMemoria,
    LeituraRecusadaError,
    anticheat_do_jogo,
    arquivo_das_chaves,
    caminho_do_soquete,
    entradas_da_receita,
)
from hefesto_dualsense4unix.integrations.tela_do_jogo import (
    HZ_DA_TELA,
    TOPICO_DA_TELA,
    Captura,
    FonteDaTela,
    Regiao,
    TelaDoJogo,
    TelaRecusadaError,
    fonte_do_sistema,
    regioes_da_receita,
)
from hefesto_dualsense4unix.mods import API_DAS_MODIFICACOES
from hefesto_dualsense4unix.mods.manifesto import (
    COR_HEXA,
    FUNCOES_POR_PEDIDO,
    NOME_DA_FUNCAO,
    PERMISSOES_DO_ESTADO,
    TOPICOS_DE_LEITURA,
    TOPICOS_DE_PUBLICACAO,
)
from hefesto_dualsense4unix.profiles.loader import gesto_de_agora
from hefesto_dualsense4unix.profiles.schema import extensao_do_modo
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.maquina import _CHAVE_DE_LANCADOR
from hefesto_dualsense4unix.utils.nome_do_controle import como_se_chama
from hefesto_dualsense4unix.utils.prazo import no_prazo

logger = get_logger(__name__)

CODE_SEM_PERMISSAO = -32010
CODE_O_JOGO_ESCREVE = -32011
CODE_QUEM_E_VOCE = -32012
CODE_NAO_ESCREVEU = -32013
CODE_TETO_CHEIO = -32014
CODE_SEM_PONTE = -32015

JANELA_DA_VIBRACAO_DO_JOGO_S = 2.0

PUBLICACOES_POR_SEGUNDO = 20
APARELHOS_POR_SEGUNDO = 4
TETO_DE_PEDIDOS_POR_SEGUNDO = 200
PORTAS_CALADAS_POR_EXTENSAO = 64
UNIQ_FORA_DA_MESA = "?"
CONEXOES_POR_FICHA = 4

PRAZO_PARA_FECHAR_S = 2.0
PRAZO_DA_CAPTURA_SAIR_S = 2.0

JOGOS_POR_LANCADOR = 5000

ESTADOS_DO_ACESSORIO = ("ligado", "procurando", "desligado", "falhou")
PERMISSOES_DO_CANAL_DE_ACESSORIO = frozenset({"aparelhos", "ler:acessorios.gesto"})
MODELO_DO_CONTROLE = "dualsense"
ESTADOS_DA_CONEXAO = (*ESTADOS_DO_ACESSORIO, "esperando")
TRANSPORTES_DA_CONEXAO = ("usb", "bluetooth", "rede", "local")
TEXTO_DA_ACAO = 120
ITENS_DO_ESTADO = 32
LETRAS_DO_VALOR = 200
ESCOLHAS_DA_CONEXAO = 8
LINHAS_DO_AGORA = 6
ROTULO_DA_LINHA = 20
VALOR_DA_LINHA = 40
SITUACOES = ("tocando", "calado", "esperando")
TRILHAS = ("jogo", "memoria", "universal")
ESTADOS_DA_TRILHA = ("agindo", "desligada", "em_espera")
FRASE_DA_SITUACAO = 120
FRASE_DA_LEITURA = 60
CONTROLES_DO_APARELHO = 6
TIPOS_DO_CONTROLE = ("chave", "paleta", "escolha", "deslizante")
PASSOS_DO_DESLIZANTE = 21
UNIDADE_DO_DESLIZANTE = 4
JOGADORES_DO_APARELHO = (1, 2, 3, 4)
ICONES_DO_CONTROLE = ("lampada",)
OPCOES_DO_CONTROLE = 16
CORES_DO_PONTO = 3
_COR_DO_PONTO = re.compile(r"#[0-9a-fA-F]{6}")
_TERMO_DO_ABRIR = re.compile(r"\w[\w.+,()-]{0,511}")
EVENTO_DO_PARAR = "extensao.parar"
EVENTO_DA_ACAO = "extensao.acao"
EVENTO_DO_LIVRE = "extensao.livre"
EVENTO_DO_GESTO = "extensao.gesto"
PERMISSAO_DO_GESTO = "gesto"
EVENTO_DA_OPCAO = "extensao.opcao"
LIVRE_POR_SEGUNDO = 20
EVENTO_DA_MENSAGEM = "extensao.mensagem"
TETO_DA_MENSAGEM = 64_000
MENSAGENS_POR_SEGUNDO = 30
PRAZO_DA_RESPOSTA_S = 1.0
TOPICO_DOS_BOTOES = "botoes"
TOPICO_DA_BATERIA = "bateria"
TOPICO_DAS_ENTRADAS = "entradas"
ENTRADAS_POR_SEGUNDO = 30
FAIXA_MORTA_DO_EIXO = 2
FAIXA_MORTA_DO_DEDO = 0.01
TOPICO_DO_MOVIMENTO = "movimento"
TOPICO_DO_ESTILO = "jogo.estilo"
MOVIMENTO_POR_SEGUNDO = 30
TOPICO_DA_LUZ = "luz"
LUZ_POR_SEGUNDO = 30
LEITURA_DA_LUZ_S = 0.1
ARTE_DO_CONTROLE = Path(__file__).resolve().parents[1] / "interface" / "ds_limpo.svg"
FAIXA_MORTA_DO_GIRO = 2.0
FAIXA_MORTA_DA_ACEL = 0.02
ARQUIVO_DO_PESO_DA_MIRA = "peso_da_mira_dos_jogos.json"
ESPERA_DO_LEITOR_S = 1.0
TETO_DA_ESPERA_DO_LEITOR_S = 30.0
PRAZO_DO_LEITOR_S = 30.0

Escritor = Callable[[str, dict[str, Any]], Awaitable[Any]]
OJogoEscreve = Callable[[str, str], bool]
UniqDoPosto = Callable[[], str | None]
Controles = Callable[[], list[dict[str, Any]]]
Pulsador = Callable[[str, dict[str, Any]], dict[str, Any]]
LigarAChave = Callable[[str], Awaitable[bool]]
Arbitro = Callable[[], Any]
AbrirOJogo = Callable[[str, Sequence[str], str], str]


def abrir_pelo_lancador(mod_id: str, argv: Sequence[str], chave: str = "") -> str:
    from hefesto_dualsense4unix.daemon.launch_env import ambiente_do_jogo_de_fora
    from hefesto_dualsense4unix.integrations import fora_do_servico
    from hefesto_dualsense4unix.integrations.atalhos_dos_lancadores import (
        linha_pelo_hefesto_launch,
    )
    from hefesto_dualsense4unix.utils import xdg_paths

    if fora_do_servico._a_suite_esta_rodando():
        raise OSError("a suíte está no ar e este é o computador de verdade")
    linha = linha_pelo_hefesto_launch(argv)
    pasta = xdg_paths.runtime_dir() / "abrir-do-lancador"
    pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    abertura = fora_do_servico.abrir(linha, env=ambiente_do_jogo_de_fora(mod_id, chave),
                                     aplicativo=f"hefesto-mod-{mod_id}", pasta_de_trabalho=pasta)
    return str(abertura.caminho)


_NUNCA_FORA_DA_CAIXA = frozenset({
    "sh", "bash", "dash", "zsh", "fish", "ksh", "mksh", "oksh", "csh", "tcsh", "ash", "yash",
    "elvish", "nu", "xonsh", "pwsh", "env", "busybox", "toybox", "xargs", "nohup", "setsid",
    "flatpak-spawn", "flatpak", "sudo", "doas", "pkexec", "su", "runuser", "systemd-run",
    "nice", "ionice", "chrt", "taskset", "stdbuf", "timeout", "time", "strace", "ltrace", "gdb",
    "script", "expect", "watch", "unshare", "nsenter", "bwrap", "firejail", "chroot", "awk",
    "gawk", "mawk", "nawk", "sed", "find", "xdg-open", "gio", "hefesto-launch", "java",
    "jshell", "deno", "bun", "R", "Rscript", "julia", "guile", "racket", "sbcl", "clisp",
    "ocaml", "runghc", "ghci", "erl", "escript", "elixir", "iex", "swipl", "gjs", "dotnet",
    "mono", "qjs", "sg", "newgrp", "setpriv", "capsh", "flock", "prlimit", "setarch", "linux32",
    "linux64", "i386", "x86_64", "aa-exec", "runcon", "ssh-agent", "dbus-run-session",
    "dbus-launch", "xvfb-run", "xwfb-run", "fakeroot", "fakechroot", "faketime", "numactl",
    "cpulimit", "chpst", "torsocks", "torify", "proxychains", "proxychains4", "tsocks",
    "valgrind", "perf", "catchsegv", "start-stop-daemon", "daemonize", "parallel", "make",
    "gmake", "tmux", "screen", "byobu", "dtach", "abduco", "at", "batch", "systemd-cat",
    "systemd-inhibit", "systemd-nspawn", "rlwrap", "unbuffer", "run-parts", "ssh", "sshpass",
    "xdotool", "gtk-launch", "dex", "kstart", "kstart5", "x-terminal-emulator", "xterm",
    "uxterm", "kitty", "foot", "alacritty", "wezterm", "konsole", "gnome-terminal",
    "xfce4-terminal", "tilix", "terminator", "cosmic-term", "urxvt", "st", "npx", "npm",
    "pnpx", "pnpm", "yarn", "bunx", "pipx", "uv", "uvx", "pip", "pip3", "gem", "cargo", "go",
    "nix", "nix-shell", "guix", "raku", "rakudo", "php-cgi", "groovy", "scala", "kotlin",
    "clojure", "octave", "gnuplot", "m4", "dc", "bc", "vi", "vim", "nvim", "ex", "emacs",
    "rc", "es", "sash", "posh", "lksh", "loksh",
})
_INTERPRETADOR = re.compile(
    r"(python|pypy|perl|ruby|irb|node|nodejs|luajit|lua|php|tclsh|wish)[\d.]*(-dbg)?"
    r"|ld(-linux)?[\w.-]*\.so[\d.]*")


def _nunca_fora_da_caixa(nome: str) -> bool:
    return nome in _NUNCA_FORA_DA_CAIXA or bool(_INTERPRETADOR.fullmatch(nome))


def termos_do_abrir(termos: Sequence[str], rom: str = "", pastas: Sequence[str] = ()) -> bool:
    return not any(motivo_do_termo(t, rom, pastas) for t in termos)


def pastas_que_a_caixa_escreve() -> tuple[Path, ...]:
    from hefesto_dualsense4unix.utils import xdg_paths

    return (xdg_paths.mods_codigo_dir(), xdg_paths.mods_dados_dir(), Path("/dev"), Path("/proc"))


def escritas_das_extensoes() -> list[str]:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    return censo.escritas_das_extensoes()


def caminho_da_sessao() -> str:
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ambiente_limpo

    return ambiente_limpo(os.environ).get("PATH") or os.defpath


def _de_um_lancador_conhecido(nome: str, real: Path, caminho: str) -> bool:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    return (nome in censo.comandos_dos_lancadores_de_fabrica()
            or real in censo.executaveis_dos_atalhos_de_jogo(caminho))


def comando_fora_da_caixa(nome: str, caminho: str, pastas: Sequence[Path],
                          escritas: Sequence[str]) -> str:
    if not nome or "/" in nome or nome.startswith((".", "-")):
        raise ValueError("o comando não é um nome nu")
    if _nunca_fora_da_caixa(nome):
        raise ValueError("shell, interpretador ou lançador genérico")
    absolutas = os.pathsep.join(p for p in caminho.split(os.pathsep) if os.path.isabs(p))
    achado = shutil.which(nome, path=absolutas)
    if achado is None:
        raise ValueError("o comando não está no PATH")
    real = Path(os.path.realpath(achado))
    if not real.is_file() or not os.access(real, os.X_OK):
        raise ValueError("o comando não é um executável")
    if _nunca_fora_da_caixa(real.name):
        raise ValueError("o link aponta para shell, interpretador ou lançador genérico")
    if not _de_um_lancador_conhecido(nome, real, absolutas):
        raise ValueError("o comando não é de um lançador nem de um emulador instalado")
    for pasta in pastas:
        raiz = Path(os.path.realpath(pasta))
        if real.is_relative_to(raiz) or Path(achado).is_relative_to(raiz):
            raise ValueError(f"o comando mora em {raiz}, que a caixa alcança")
    if any(_casa_uma_escrita(alvo, escritas) for alvo in (Path(achado), real)):
        raise ValueError("o comando mora numa pasta que uma extensão escreve")
    return str(real)


class RecusaError(Exception):
    def __init__(self, codigo: int, frase: str, dados: dict[str, Any] | None = None,
                 *, conta: bool = True) -> None:
        super().__init__(frase)
        self.codigo = codigo
        self.frase = frase
        self.dados = dados
        self.conta = conta


@dataclass
class _Credencial:
    mod_id: str
    pid: int
    permissoes: frozenset[str]
    comandos: frozenset[str] = frozenset()
    acoes_dos_aparelhos: frozenset[str] = frozenset()
    abrir_o_aparelho: Callable[[Any], int] | None = None


@dataclass(eq=False)
class _Assinatura:
    barramento: list[tuple[str, asyncio.Queue[Any]]] = field(default_factory=list)
    filas: list[asyncio.Queue[Any]] = field(default_factory=list)
    tarefas: list[asyncio.Task[None]] = field(default_factory=list)
    memoria: dict[str, Any] | None = None
    leitor: asyncio.Task[None] | None = None


class _FilaDosBotoes(asyncio.Queue[dict[str, Any]]):
    _queue: deque[dict[str, Any]]

    def __init__(self, teto: int = DEFAULT_QUEUE_MAXSIZE) -> None:
        super().__init__()
        self.teto = teto

    def por(self, carga: dict[str, Any]) -> None:
        if self.qsize() >= self.teto and self._juntou_a(carga):
            return
        self.put_nowait(carga)

    def _juntou_a(self, carga: dict[str, Any]) -> bool:
        primeira: dict[tuple[Any, Any], int] = {}
        segunda: dict[tuple[Any, Any], int] = {}
        for indice, borda in enumerate([*self._queue, carga]):
            chave = borda.get("uniq"), borda.get("botao")
            if chave not in primeira:
                primeira[chave] = indice
            elif chave not in segunda:
                segunda[chave] = indice
        if not segunda:
            return False
        chave = min(segunda, key=primeira.__getitem__)
        antiga, seguinte = primeira[chave], segunda[chave]
        era_a_carga = seguinte == len(self._queue)
        if not era_a_carga:
            del self._queue[seguinte]
        del self._queue[antiga]
        return era_a_carga


@dataclass(eq=False)
class _Conexao:
    sessao: _Credencial | None = None
    deu_o_estado: bool = False
    funcoes_do_acessorio: dict[str, float] = field(default_factory=dict)
    vibrando: set[str] = field(default_factory=set)
    assinaturas: list[tuple[str, asyncio.Queue[Any]]] = field(default_factory=list)
    tarefas: list[asyncio.Task[None]] = field(default_factory=list)
    trava: asyncio.Lock = field(default_factory=asyncio.Lock)
    filas_dos_botoes: list[_FilaDosBotoes] = field(default_factory=list)
    filas_das_entradas: list[asyncio.Queue[Any]] = field(default_factory=list)
    quer_os_dedos: bool = False
    escritor: asyncio.StreamWriter | None = None
    fd_da_resposta: int | None = None
    filas_do_movimento: list[asyncio.Queue[Any]] = field(default_factory=list)
    filas_da_luz: list[asyncio.Queue[Any]] = field(default_factory=list)
    assinados: dict[str, _Assinatura] = field(default_factory=dict)
    ve_a_tela: bool = False
    pedidos: deque[float] = field(default_factory=deque)
    avisou_em: float | None = None

    def no_barramento(self, feito: _Assinatura, topico: str, fila: asyncio.Queue[Any]) -> None:
        self.assinaturas.append((topico, fila))
        feito.barramento.append((topico, fila))

    def tarefa(self, feito: _Assinatura, corrotina: Coroutine[Any, Any, None],
               nome: str) -> asyncio.Task[None]:
        tarefa = asyncio.create_task(corrotina, name=nome)
        self.tarefas.append(tarefa)
        feito.tarefas.append(tarefa)
        return tarefa

    def desassinar(self, publico: str, bus: EventBus) -> None:
        feito = self.assinados.pop(publico)
        for tarefa in feito.tarefas:
            tarefa.cancel()
        self.tarefas = [t for t in self.tarefas if t not in feito.tarefas]
        for topico, fila in feito.barramento:
            bus.unsubscribe(topico, fila)
        self.assinaturas = [a for a in self.assinaturas if a not in feito.barramento]
        self.filas_dos_botoes = [f for f in self.filas_dos_botoes
                                 if all(f is not g for g in feito.filas)]
        self.filas_das_entradas = [f for f in self.filas_das_entradas
                                   if all(f is not g for g in feito.filas)]
        self.filas_do_movimento = [f for f in self.filas_do_movimento
                                   if all(f is not g for g in feito.filas)]
        self.filas_da_luz = [f for f in self.filas_da_luz if all(f is not g for g in feito.filas)]
        if publico == TOPICO_DAS_ENTRADAS:
            self.quer_os_dedos = False

    def acessorio_preso(self) -> bool:
        return any(v > 0 for v in self.funcoes_do_acessorio.values())


def credencial_do_par(sock: socket.socket | None) -> tuple[int, int, int] | None:
    if sock is None:
        return None
    cru = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    pid, uid, gid = struct.unpack("3i", cru)
    return pid, uid, gid


def entregar_com_o_fd(transporte: Any, linha: bytes, fd: int) -> None:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM,
                       fileno=os.dup(transporte.fileno())) as sock:
        sock.settimeout(PRAZO_PARA_FECHAR_S)
        if socket.send_fds(sock, [linha], [fd]) != len(linha):
            raise ConnectionError("a resposta com o fd saiu pela metade")


def _pai_de(pid: int) -> int | None:
    stat = Path(f"/proc/{pid}/stat")
    if not stat.is_file():
        return None
    return int(stat.read_text(encoding="ascii", errors="replace").rsplit(")", 1)[-1].split()[1])


def descende_de(pid: int, criado: int, *, limite: int = 64) -> bool:
    atual: int | None = pid
    for _ in range(limite):
        if atual is None or atual <= 1:
            return False
        if atual == criado:
            return True
        atual = _pai_de(atual)
    return False


def _jsonavel(valor: Any) -> Any:
    if dataclasses.is_dataclass(valor) and not isinstance(valor, type):
        return {f.name: _jsonavel(getattr(valor, f.name)) for f in dataclasses.fields(valor)}
    if isinstance(valor, dict):
        return {str(k): _jsonavel(v) for k, v in valor.items()}
    if isinstance(valor, (frozenset, set)):
        return sorted(_jsonavel(v) for v in valor)
    if isinstance(valor, (list, tuple)):
        return [_jsonavel(v) for v in valor]
    if isinstance(valor, (str, int, float, bool)) or valor is None:
        return valor
    return str(valor)


def _por_na_fila(fila: asyncio.Queue[Any], carga: Any) -> None:
    try:
        fila.put_nowait(carga)
    except asyncio.QueueFull:
        with contextlib.suppress(asyncio.QueueEmpty, asyncio.QueueFull):
            fila.get_nowait()
            fila.put_nowait(carga)


def _resposta(req_id: Any, resultado: Any) -> bytes:
    return json.dumps(
        {"jsonrpc": PROTOCOL_VERSION, "id": req_id, "result": resultado}, ensure_ascii=False
    ).encode("utf-8")


def _erro(req_id: Any, codigo: int, frase: str, dados: dict[str, Any] | None = None) -> bytes:
    erro: dict[str, Any] = {"code": codigo, "message": frase}
    if dados:
        erro["data"] = dados
    return json.dumps(
        {
            "jsonrpc": PROTOCOL_VERSION,
            "id": req_id,
            "error": erro,
        },
        ensure_ascii=False,
    ).encode("utf-8")


def _uniq_do_pedido(params: dict[str, Any], metodo: str) -> str:
    uniq = params.get("uniq")
    if not isinstance(uniq, str) or not uniq.strip():
        raise RecusaError(
            CODE_INVALID_PARAMS,
            f"{metodo} pede o uniq do controle: escrever em todos é proibido.",
        )
    return uniq.strip()


TETO_DO_EFEITO = 30


def _efeito_do_pedido(params: dict[str, Any]) -> str | None:
    bruto = params.get("efeito")
    if not isinstance(bruto, str):
        return None
    nome = bruto.strip()
    return nome if nome and len(nome) <= TETO_DO_EFEITO and nome.isprintable() else None


_TECLA_DO_GATILHO = {"esquerdo": "l2", "direito": "r2"}


def _valor_da_escrita(canal: str, params: dict[str, Any],
                      fortes: Mapping[str, float]) -> dict[str, Any] | None:
    if canal == "vibracao":
        return {lado: round(float(fortes.get(lado, 0.0)), 3) for lado in _LADOS}
    if canal == "gatilho":
        lado = str(params.get("lado"))
        return {_TECLA_DO_GATILHO[lado]: round(float(fortes.get(lado, 0.0)), 3)}
    if canal == "luz":
        return {"cor": "#" + "".join(f"{round(c):02X}" for c in params["rgb"]),
                "brilho": round(float(params.get("brilho", 1.0)), 3)}
    if canal == "leds":
        return {"mascara": int(params["mascara"])}
    if canal == "som" and _numero(params.get("volume", 1.0)):
        return {"volume": round(float(params.get("volume", 1.0)), 3)}
    return None


def _pedido_da_luz(params: dict[str, Any], uniq: str) -> dict[str, Any]:
    rgb = params.get("rgb")
    if not isinstance(rgb, list) or len(rgb) != 3:
        raise RecusaError(CODE_INVALID_PARAMS, "luz.set pede rgb com três números de 0 a 255.")
    pedido: dict[str, Any] = {"uniq": uniq, "rgb": rgb}
    if "brilho" in params:
        pedido["brightness"] = params["brilho"]
    return pedido


def _pedido_da_vibracao(params: dict[str, Any], uniq: str) -> dict[str, Any]:
    return {"uniq": uniq, "weak": params.get("fraco"), "strong": params.get("forte")}


def _pedido_do_gatilho(params: dict[str, Any], uniq: str) -> dict[str, Any]:
    lados = {"esquerdo": "left", "direito": "right"}
    lado = params.get("lado")
    if lado not in lados:
        raise RecusaError(CODE_INVALID_PARAMS, "gatilho.set pede lado esquerdo ou direito.")
    return {
        "uniq": uniq,
        "side": lados[str(lado)],
        "mode": params.get("modo"),
        "params": params.get("params", []),
    }


def _numero(valor: Any) -> bool:
    try:
        return (isinstance(valor, (int, float)) and not isinstance(valor, bool)
                and math.isfinite(valor))
    except OverflowError:
        return False


def _funcoes_do_acessorio(dados: Any) -> dict[str, float]:
    corpo = dados if isinstance(dados, dict) else {}
    pedidas = corpo.get("funcoes")
    if not isinstance(pedidas, dict) or not pedidas:
        raise RecusaError(
            CODE_INVALID_PARAMS, "eventos.publicar pede dados.funcoes com ao menos uma função."
        )
    saida: dict[str, float] = {}
    for nome, valor in pedidas.items():
        if not isinstance(nome, str) or not NOME_DA_FUNCAO.fullmatch(nome):
            raise RecusaError(CODE_INVALID_PARAMS, f"nome de função fora da regra: {nome}")
        if not _numero(valor) or not 0 <= valor <= 1:
            raise RecusaError(CODE_INVALID_PARAMS, f"{nome} pede um valor de 0 a 1.")
        saida[nome] = float(valor)
    return saida


def _pedido_do_pulso(params: dict[str, Any]) -> dict[str, Any]:
    if params.get("parar") is True:
        return {"parar": True}
    pedido: dict[str, Any] = {}
    for nome in ("cor", "cor_quente"):
        if nome not in params and nome == "cor_quente":
            continue
        valor = params.get(nome)
        if not isinstance(valor, list) or len(valor) != 3 or not all(
            _numero(c) and 0 <= c <= 255 for c in valor
        ):
            raise RecusaError(
                CODE_INVALID_PARAMS, f"luz.pulso pede {nome} com três números de 0 a 255."
            )
        pedido[nome] = [round(c) for c in valor]
    fundo = params.get("fundo", 0.0)
    if not _numero(fundo) or not 0 <= fundo <= 1:
        raise RecusaError(CODE_INVALID_PARAMS, "luz.pulso pede o fundo de 0 a 1.")
    periodo = params.get("periodo_s", 2.0)
    if not _numero(periodo):
        raise RecusaError(CODE_INVALID_PARAMS, "luz.pulso pede o período em segundos.")
    pedido["fundo"], pedido["periodo_s"] = float(fundo), float(periodo)
    return pedido


def _anotar_a_vibracao(con: _Conexao, params: dict[str, Any]) -> None:
    uniq = str(params.get("uniq") or "").strip()
    forca: list[Any] = [params.get("fraco"), params.get("forte")]
    if any(_numero(v) and v > 0 for v in forca):
        con.vibrando.add(uniq)
    else:
        con.vibrando.discard(uniq)


def _texto(valor: Any, onde: str, maximo: int, *, vazio: bool = False) -> str:
    if not isinstance(valor, str) or len(valor) > maximo or (not vazio and not valor.strip()):
        raise RecusaError(CODE_INVALID_PARAMS, f"lancador.jogos pede {onde} em texto curto.")
    return valor


def jogos_do_lancador(params: dict[str, Any], comandos: frozenset[str]) -> list[dict[str, Any]]:
    jogos = params.get("jogos")
    if not isinstance(jogos, list) or len(jogos) > JOGOS_POR_LANCADOR:
        raise RecusaError(CODE_INVALID_PARAMS,
                          f"lancador.jogos pede a lista jogos, até {JOGOS_POR_LANCADOR}.")
    saida: list[dict[str, Any]] = []
    vistas: set[str] = set()
    for jogo in jogos:
        if not isinstance(jogo, dict):
            raise RecusaError(CODE_INVALID_PARAMS, "lancador.jogos pede cada jogo em objeto.")
        chave = _texto(jogo.get("chave"), "a chave", 120)
        if chave in vistas:
            raise RecusaError(CODE_INVALID_PARAMS, f"chave repetida em lancador.jogos: {chave}")
        vistas.add(chave)
        abrir = jogo.get("abrir")
        if not isinstance(abrir, list) or not 1 <= len(abrir) <= 64:
            raise RecusaError(CODE_INVALID_PARAMS, "lancador.jogos pede abrir com o comando.")
        argv = [_texto(a, "cada termo de abrir", 4096, vazio=True) for a in abrir]
        if argv[0] not in comandos:
            raise RecusaError(
                CODE_SEM_PERMISSAO, f"o comando {argv[0]!r} não está em lancador.comandos")
        saida.append({
            "chave": chave, "nome": _texto(jogo.get("nome"), "o nome", 120),
            "abrir": argv,
            "janela": _texto(jogo.get("janela", ""), "a janela", 200, vazio=True),
            **_titulo_do_jogo(jogo.get("titulo_do_jogo", "")),
        })
    return saida


_ESCRITAS: dict[str, tuple[str, str, Callable[[dict[str, Any], str], dict[str, Any]]]] = {
    "luz.set": ("luz", "led.set", _pedido_da_luz),
    "vibracao.set": ("vibracao", "rumble.set", _pedido_da_vibracao),
    "gatilho.set": ("gatilho", "trigger.set", _pedido_do_gatilho),
}

_NOME_DO_CANAL = {
    "luz": "a luz", "vibracao": "a vibração", "gatilho": "o gatilho", "haptica": "a háptica",
    "som": "o som", "leds": "as luzes de jogador", "luz_do_mic": "a luz do microfone",
}

_LADOS = ("esquerdo", "direito")

_NOME_DA_SECAO = {
    "controles": "Controles", "gatilhos": "Gatilhos", "luz": "Iluminação", "vibracao": "Vibração",
}


def _modos_ditos(secao: str) -> dict[str, Any]:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import modos_da_aba_ditos

    return {chave_de_sensor(c["uniq"]): c["secoes"].get(secao) for c in modos_da_aba_ditos()
            if isinstance(c.get("uniq"), str) and isinstance(c.get("secoes"), dict)}


def _frase_da_secao(secao: str, modos: Iterable[Any]) -> str:
    ditos = list(modos)
    de_outra = bool(ditos) and all(str(m).startswith("extensao:") for m in ditos)
    return (f"a seção {_NOME_DA_SECAO[secao]} deste controle "
            f"{'está no modo de outra extensão' if de_outra else 'não está no modo da extensão'}")


def _recusa_da_secao(canal: str, uniq: str) -> RecusaError:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import SECAO_DO_CANAL

    secao = SECAO_DO_CANAL[canal]
    modo = _modos_ditos(secao).get(chave_de_sensor(uniq))
    return RecusaError(
        CODE_NAO_ESCREVEU, _frase_da_secao(secao, [modo]),
        {"canal": canal, "secao": secao, "modo": modo, "motivo": "secao"}, conta=False)


def _recusa_sem_o_tato_vivo() -> RecusaError:
    return RecusaError(CODE_NAO_ESCREVEU, "o tato vivo não subiu", conta=False)


def _recusa_dos_controles(alvo: str) -> RecusaError:
    modos = _modos_ditos("controles")
    return RecusaError(
        CODE_NAO_ESCREVEU,
        _frase_da_secao("controles", modos.values() if alvo == TODOS_OS_CONTROLES
                        else [modos.get(chave_de_sensor(alvo))]),
        {"canal": "controles", "secao": "controles", "motivo": "secao"}, conta=False)


def _motivo_da_porta_calada(recusa: RecusaError) -> str | None:
    dados = recusa.dados if isinstance(recusa.dados, dict) else {}
    if dados.get("motivo") == "secao":
        return f"secao={dados.get('secao')}"
    modo = dados.get("modo")
    if recusa.codigo == CODE_O_JOGO_ESCREVE and isinstance(modo, str) and modo:
        return f"modo={modo}"
    return None


def _canal_da_porta_calada(dados: dict[str, Any], metodo: str) -> str:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import SECAO_DO_CANAL

    canal = dados.get("canal")
    if isinstance(canal, str) and (canal in SECAO_DO_CANAL or canal == "controles"):
        return canal
    return metodo


ACESO_DO_AO_VIVO_S = 2.0
CONTROLES_DO_AO_VIVO = 4

_DA_MEMORIA = {"memoria.varrer": "varrer", "memoria.refinar": "refinar"}


def _jogador_do_ao_vivo(jogador: Any) -> int | None:
    return jogador if isinstance(jogador, int) and not isinstance(jogador, bool) else None


def _pedido_da_memoria(params: dict[str, Any]) -> dict[str, Any]:
    memoria = params.get("memoria")
    if not isinstance(memoria, dict):
        raise RecusaError(CODE_INVALID_PARAMS, "jogo.memoria pede as entradas da receita")
    try:
        entradas_da_receita(memoria.get("entradas") or ())
    except LeituraRecusadaError as exc:
        raise RecusaError(CODE_INVALID_PARAMS, exc.frase) from exc
    faixa = memoria.get("faixa")
    if faixa is not None and not isinstance(faixa, dict):
        raise RecusaError(CODE_INVALID_PARAMS, "a faixa do buildid é {min, max}")
    return {"entradas": list(memoria["entradas"]), "faixa": faixa}


def _regioes_do_pedido(params: dict[str, Any]) -> tuple[Regiao, ...]:
    tela = params.get("tela")
    if tela is None:
        return ()
    if not isinstance(tela, dict) or not isinstance(tela.get("regioes", []), list):
        raise RecusaError(CODE_INVALID_PARAMS, "jogo.tela pede tela: {regioes: [...]}")
    try:
        return regioes_da_receita(tela.get("regioes", []))
    except TelaRecusadaError as exc:
        raise RecusaError(CODE_INVALID_PARAMS, exc.frase) from exc


async def _perguntar(reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
                     pedido: dict[str, Any]) -> dict[str, Any]:
    writer.write(json.dumps(pedido, ensure_ascii=False).encode("utf-8") + b"\n")
    await writer.drain()
    linha = await no_prazo(reader.readline(), timeout=PRAZO_DO_LEITOR_S)
    if not linha:
        raise asyncio.IncompleteReadError(b"", None)
    resposta = json.loads(linha.decode("utf-8"))
    if not isinstance(resposta, dict):
        raise ValueError("resposta do leitor fora da forma")
    return resposta


_DE_FORA = {
    "haptica.registrar": "haptica", "haptica.tocar": "haptica",
    "som.registrar": "som", "som.tocar": "som",
    "leds.set": "leds",
    "luz_do_mic.set": "luz_do_mic",
}


def _origem(sessao: Any) -> str:
    return f"extensao:{sessao.mod_id}"


def _ident(params: dict[str, Any], metodo: str) -> str:
    ident = params.get("id")
    if not isinstance(ident, str) or not re.fullmatch(r"[a-z0-9_-]{1,32}", ident):
        raise ValueError(f"{metodo} pede o id em minúsculas, de 1 a 32 letras")
    return ident


def _sem_recusa_solta(tarefa: asyncio.Task[Any]) -> None:
    if not tarefa.cancelled() and tarefa.exception() is not None:
        logger.warning("mods_porta_reescrita_falhou", err=str(tarefa.exception()))


def _prazo_do_pedido(params: dict[str, Any], metodo: str) -> float | None:
    ate_ms = params.get("ate_ms")
    if ate_ms is None:
        return None
    if not _numero(ate_ms) or ate_ms < 0:
        raise RecusaError(CODE_INVALID_PARAMS, f"{metodo} pede ate_ms em milissegundos.")
    return float(ate_ms) / 1000.0


def _vagas_do_pedido(canal: str, params: dict[str, Any]) -> dict[str, float]:
    from hefesto_dualsense4unix.core.trigger_effects import bloco_do_efeito, build_from_name
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import brilho_da_luz, forca_do_bloco

    if canal == "vibracao":
        fraco: Any = params.get("fraco")
        forte: Any = params.get("forte")
        if not all(_numero(v) and 0 <= v <= 255 for v in (fraco, forte)):
            raise RecusaError(CODE_INVALID_PARAMS, "vibracao.set pede fraco e forte de 0 a 255.")
        return {"esquerdo": float(forte) / 255.0, "direito": float(fraco) / 255.0}
    if canal == "gatilho":
        valores = params.get("params", [])
        try:
            efeito = build_from_name(str(params.get("modo")), list(valores or []))
        except (TypeError, ValueError) as exc:
            raise RecusaError(CODE_INVALID_PARAMS, f"gatilho.set: {exc}") from exc
        return {str(params.get("lado")): forca_do_bloco(bloco_do_efeito(efeito)) / 8.0}
    rgb = params.get("rgb")
    if not isinstance(rgb, list) or len(rgb) != 3 or not all(
            _numero(c) and 0 <= c <= 255 for c in rgb):
        raise RecusaError(CODE_INVALID_PARAMS, "luz.set pede rgb com três números de 0 a 255.")
    brilho = params.get("brilho", 1.0)
    if not _numero(brilho) or not 0 <= brilho <= 1:
        raise RecusaError(CODE_INVALID_PARAMS, "luz.set pede o brilho de 0 a 1.")
    return {"centro": brilho_da_luz(rgb, brilho)}


_FRASE_DO_MODO_QUE_CALA = {
    "nativo": "no Modo Nativo o jogo fala direto com o controle",
    "steam_input": "no Steam Input a Steam fala direto com o controle",
}


def _recusa_do_veredito(veredito: Any, canal: str, uniq: str) -> RecusaError:
    if veredito.motivo == "teto":
        return RecusaError(CODE_TETO_CHEIO, "o teto de efeitos deste controle está cheio",
                           {"canal": canal})
    if veredito.motivo == "sem_ponte":
        return RecusaError(CODE_SEM_PONTE, "o rádio deste controle está sem vaga para o som",
                           {"canal": canal})
    if veredito.motivo == "secao":
        return _recusa_da_secao(canal, uniq)
    if veredito.motivo == "sem_no":
        return RecusaError(CODE_NAO_ESCREVEU, "o controle está sem o alto-falante agora")
    if veredito.motivo == "modo":
        modo = str(getattr(veredito, "modo", None) or "nativo")
        return RecusaError(CODE_O_JOGO_ESCREVE, _FRASE_DO_MODO_QUE_CALA.get(
            modo, _FRASE_DO_MODO_QUE_CALA["nativo"]),
            {"vence": veredito.vence, "canal": canal, "modo": modo}, conta=False)
    if veredito.motivo == "haptica_do_jogo":
        return RecusaError(CODE_O_JOGO_ESCREVE, "o jogo toca a háptica própria neste controle",
                           {"vence": veredito.vence, "canal": canal, "motivo": veredito.motivo})
    return RecusaError(
        CODE_O_JOGO_ESCREVE,
        f"{_NOME_DO_CANAL[canal]} deste controle tem um pedido mais forte vivo",
        {"vence": veredito.vence, "canal": canal})


def _bits_da_mascara(params: dict[str, Any]) -> list[bool]:
    mascara = params.get("mascara")
    if not isinstance(mascara, int) or isinstance(mascara, bool) or not 0 <= mascara <= 0b11111:
        raise RecusaError(CODE_INVALID_PARAMS, "leds.set pede a mascara de 0 a 31.")
    return [bool(mascara >> bit & 1) for bit in range(5)]


def estado_vazio_dos_acessorios(mod_id: str) -> dict[str, Any]:
    return {
        "mod": mod_id, "ligado": False, "nivel": 0, "perfil": None, "aparelhos": [],
        "conexoes": [], "ajustes": {},
    }


def _recusa_do_estado(frase: str) -> RecusaError:
    return RecusaError(CODE_INVALID_PARAMS, f"acessorios.estado: {frase}")


def _curto(valor: Any, onde: str, maximo: int) -> str:
    if not isinstance(valor, str) or len(valor) > maximo or not valor.strip():
        raise _recusa_do_estado(f"{onde} é um texto de até {maximo} letras.")
    return valor.strip()


def _estado_do_item(bruto: dict[str, Any], onde: str,
                    aceitos: tuple[str, ...] = ESTADOS_DO_ACESSORIO) -> str:
    estado = bruto.get("estado", "ligado")
    if estado not in aceitos:
        raise _recusa_do_estado(f"o estado de {onde} é um de {', '.join(aceitos)}.")
    return str(estado)


def _aparelho(bruto: Any, ids_das_acoes: frozenset[str] = frozenset()) -> dict[str, Any]:
    if isinstance(bruto, str):
        bruto = {"nome": bruto}
    if not isinstance(bruto, dict):
        raise _recusa_do_estado("cada aparelho é um objeto {nome, tipo, estado, bateria, forca}.")
    bateria, forca = bruto.get("bateria"), bruto.get("forca")
    if bateria is not None and (isinstance(bateria, bool) or not isinstance(bateria, int)
                                or not 0 <= bateria <= 100):
        raise _recusa_do_estado("a bateria de um aparelho vai de 0 a 100, ou nula.")
    if forca is not None and (not _numero(forca) or not 0.0 <= float(forca) <= 1.0):
        raise _recusa_do_estado("a força de um aparelho vai de 0 a 1, ou nula.")
    tipo = bruto.get("tipo")
    saida: dict[str, Any] = {
        "nome": _curto(bruto.get("nome"), "o nome do aparelho", 60),
        "tipo": None if tipo is None else _curto(tipo, "o tipo do aparelho", 30),
        "estado": _estado_do_item(bruto, "um aparelho"),
        "bateria": bateria,
        "forca": None if forca is None else round(float(forca), 3),
    }
    if bruto.get("id") is not None:
        saida["id"] = _curto(bruto.get("id"), "o id do aparelho", 40)
    if "ligado" in bruto:
        if not isinstance(bruto["ligado"], bool):
            raise _recusa_do_estado("o ligado de um aparelho é verdadeiro ou falso.")
        saida["ligado"] = bruto["ligado"]
    if bruto.get("barra") is not None:
        if "id" not in saida or not _numero(bruto["barra"]):
            raise _recusa_do_estado("a barra de um aparelho é um número, no aparelho com id.")
        saida["barra"] = float(bruto["barra"])
    if bruto.get("jogador") is not None:
        if type(bruto["jogador"]) is not int or bruto["jogador"] not in JOGADORES_DO_APARELHO:
            raise _recusa_do_estado("o jogador de um aparelho vai de 1 a 4, ou nulo.")
        saida["jogador"] = bruto["jogador"]
    if bruto.get("controles") is not None:
        saida["controles"] = _controles_do_aparelho(bruto["controles"], "id" in saida,
                                                    ids_das_acoes)
    return saida


def _controles_do_aparelho(bruto: Any, tem_id: bool,
                           ids_das_acoes: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    if not tem_id:
        raise _recusa_do_estado("o aparelho com controles tem id.")
    if not isinstance(bruto, list) or len(bruto) > CONTROLES_DO_APARELHO:
        raise _recusa_do_estado(
            f"os controles de um aparelho são uma lista de até {CONTROLES_DO_APARELHO}.")
    controles = [_controle(c) for c in bruto]
    if len({c["id"] for c in controles}) != len(controles):
        raise _recusa_do_estado("controle repetido num aparelho.")
    for controle in controles:
        if controle["id"] in ids_das_acoes:
            raise _recusa_do_estado(
                f"o controle «{controle['id']}» tem o id de uma ação dos aparelhos.")
    return controles


def _controle(bruto: Any) -> dict[str, Any]:
    if not isinstance(bruto, dict):
        raise _recusa_do_estado(
            "cada controle é um objeto `{id, tipo, valor, opcoes, dica}`; o deslizante leva "
            "`minimo, maximo, passo, unidade` no lugar de `opcoes`.")
    tipo = bruto.get("tipo")
    if tipo not in TIPOS_DO_CONTROLE:
        raise _recusa_do_estado(f"o tipo de um controle é um de {', '.join(TIPOS_DO_CONTROLE)}.")
    saida: dict[str, Any] = {"id": _curto(bruto.get("id"), "o id do controle", 40), "tipo": tipo}
    valor = bruto.get("valor")
    if tipo == "chave":
        if not isinstance(valor, bool):
            raise _recusa_do_estado("o valor da chave é verdadeiro ou falso.")
    elif tipo == "deslizante":
        saida.update(_faixa_do_deslizante(bruto))
        if valor is not None:
            if not _numero(valor) or not saida["minimo"] <= valor <= saida["maximo"]:
                raise _recusa_do_estado(
                    "o valor do deslizante é um número dentro da faixa, ou nulo.")
            numero = float(passo_do_deslizante(saida, valor))
            valor = int(numero) if numero.is_integer() else numero
    else:
        saida["opcoes"] = _opcoes_do_controle(bruto.get("opcoes"), tipo)
        if valor is not None and valor not in {
            o["id"] for o in saida["opcoes"]}:
            raise _recusa_do_estado(f"o valor da {tipo} é o id de uma das opções, ou nulo.")
    saida["valor"] = valor
    if bruto.get("rotulo") is not None:
        saida["rotulo"] = _curto(bruto["rotulo"],
                                 "o rótulo de um controle", 30)
    if bruto.get("dica") is not None:
        saida["dica"] = _curto(bruto["dica"], "a dica de um controle", 120)
    if bruto.get("icone") is not None:
        if bruto["icone"] not in ICONES_DO_CONTROLE:
            raise _recusa_do_estado(
                f"o ícone de um controle é um de {', '.join(ICONES_DO_CONTROLE)}.")
        saida["icone"] = bruto["icone"]
    return saida


def _faixa_do_deslizante(bruto: dict[str, Any]) -> dict[str, Any]:
    minimo: Any = bruto.get("minimo")
    maximo: Any = bruto.get("maximo")
    passo: Any = bruto.get("passo")
    if not (_numero(minimo) and _numero(maximo) and _numero(passo)) or not (
            minimo < maximo and passo > 0):
        raise _recusa_do_estado("o deslizante leva mínimo menor que o máximo e passo positivo.")
    passos = (float(maximo) - float(minimo)) / float(passo)
    if not math.isfinite(passos) or abs(passos - round(passos)) > 1e-9 or (
            round(passos) + 1 > PASSOS_DO_DESLIZANTE):
        raise _recusa_do_estado(
            f"o passo do deslizante divide a faixa em até {PASSOS_DO_DESLIZANTE} valores.")
    unidade = bruto.get("unidade")
    faixa: dict[str, Any] = {"minimo": minimo, "maximo": maximo, "passo": passo,
                             "unidade": "" if unidade in (None, "") else _curto(
                                 unidade, "a unidade do deslizante", UNIDADE_DO_DESLIZANTE)}
    degraus = [_numero_do_passo(minimo + n * passo) for n in range(round(passos) + 1)]
    faixa["opcoes"] = [{"id": d, "rotulo": f"{d} {faixa['unidade']}".strip()} for d in degraus]
    return faixa


def _numero_do_passo(valor: float) -> str:
    return f"{round(valor, 6):g}"


def passo_do_deslizante(controle: dict[str, Any], valor: Any) -> str:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        numero = math.nan
    if not math.isfinite(numero):
        raise ValueError("o deslizante pede um número.")
    minimo, maximo, passo = controle["minimo"], controle["maximo"], controle["passo"]
    numero = min(maximo, max(minimo, numero))
    return _numero_do_passo(minimo + round((numero - minimo) / passo) * passo)


def _opcoes_do_controle(bruto: Any, tipo: str) -> list[dict[str, Any]]:
    if not isinstance(bruto, list) or not 1 <= len(bruto) <= OPCOES_DO_CONTROLE:
        raise _recusa_do_estado(f"a {tipo} de um aparelho leva de 1 a {OPCOES_DO_CONTROLE} opções.")
    saida = []
    for item in bruto:
        if not isinstance(item, dict):
            raise _recusa_do_estado(f"cada opção da {tipo} é um objeto com id.")
        certo: dict[str, Any] = {"id": _curto(item.get("id"), "o id de uma opção", 40)}
        if tipo == "paleta":
            certo["cor"] = _cor_do_ponto(item.get("cor"))
            if item.get("rotulo") is not None:
                certo["rotulo"] = _curto(item["rotulo"],
                                         "o rótulo de uma cor", 30)
        else:
            certo["rotulo"] = _curto(item.get("rotulo"),
                                     "o rótulo de uma opção", 30)
        saida.append(certo)
    if len({o["id"] for o in saida}) != len(saida):
        raise _recusa_do_estado(f"opção repetida na {tipo} de um aparelho.")
    return saida


def _cor_do_ponto(cor: Any) -> str | list[str]:
    cores = cor if isinstance(cor, list) else [cor]
    if not 1 <= len(cores) <= CORES_DO_PONTO or not all(
            isinstance(c, str) and _COR_DO_PONTO.fullmatch(c) for c in cores):
        raise _recusa_do_estado(
            f"a cor de uma paleta é #rrggbb, ou uma lista de até {CORES_DO_PONTO} cores.")
    return [c.lower() for c in cores] if isinstance(cor, list) else str(cor).lower()


def _escolhas_da_conexao(bruto: dict[str, Any]) -> dict[str, Any]:
    escolhas, escolha = bruto.get("escolhas"), bruto.get("escolha")
    if escolhas is None and escolha is None:
        return {}
    if not isinstance(escolhas, list) or not escolhas:
        raise _recusa_do_estado("as escolhas de uma conexão são uma lista de nomes.")
    nomes = list(dict.fromkeys(
        _curto(n, "a escolha de uma conexão", 40) for n in escolhas[:ESCOLHAS_DA_CONEXAO]))
    if not isinstance(escolha, str) or escolha.strip() not in nomes:
        raise _recusa_do_estado("a escolha de uma conexão é uma das escolhas publicadas.")
    return {"escolhas": nomes, "escolha": escolha.strip()}


def _conexao_do_estado(bruto: Any) -> dict[str, Any]:
    if not isinstance(bruto, dict):
        raise _recusa_do_estado("cada conexão é um objeto {id, tipo, transporte, estado, motivo}.")
    transporte, motivo = bruto.get("transporte"), bruto.get("motivo")
    if transporte not in TRANSPORTES_DA_CONEXAO:
        raise _recusa_do_estado(
            f"o transporte de uma conexão é um de {', '.join(TRANSPORTES_DA_CONEXAO)}.")
    return {
        "id": _curto(bruto.get("id"), "o id da conexão", 40),
        "tipo": _curto(bruto.get("tipo"), "o tipo da conexão", 30),
        "transporte": transporte,
        "estado": _estado_do_item(bruto, "uma conexão", ESTADOS_DA_CONEXAO),
        "motivo": None if motivo in (None, "") else _curto(motivo, "o motivo da conexão", 120),
        **_escolhas_da_conexao(bruto),
    }


def estado_dos_acessorios(mod_id: str, params: dict[str, Any], *,
                          acoes_dos_aparelhos: frozenset[str] = frozenset(),
                          de_acessorio: bool = True) -> dict[str, Any]:
    ligado = params.get("ligado", not de_acessorio)
    nivel = params.get("nivel", 0)
    perfil = params.get("perfil")
    aparelhos = params.get("aparelhos", [])
    conexoes = params.get("conexoes", [])
    opcoes = params.get("ajustes", {})
    if not isinstance(ligado, bool):
        raise RecusaError(CODE_INVALID_PARAMS, "acessorios.estado pede ligado verdadeiro ou falso.")
    if isinstance(nivel, bool) or not isinstance(nivel, int) or not 0 <= nivel <= 10:
        raise RecusaError(CODE_INVALID_PARAMS, "acessorios.estado pede o nível de 0 a 10.")
    if perfil is not None and not isinstance(perfil, str):
        raise RecusaError(CODE_INVALID_PARAMS, "acessorios.estado pede o perfil como texto.")
    if not isinstance(aparelhos, list) or not isinstance(conexoes, list) \
            or not isinstance(opcoes, dict):
        raise RecusaError(
            CODE_INVALID_PARAMS,
            "acessorios.estado pede aparelhos e conexões em lista e ajustes em objeto.",
        )
    as_conexoes = [_conexao_do_estado(c) for c in conexoes[:ITENS_DO_ESTADO]]
    return {
        "mod": mod_id,
        "ligado": ligado,
        "nivel": nivel,
        "perfil": perfil,
        "aparelhos": [_aparelho(a, acoes_dos_aparelhos) for a in aparelhos[:ITENS_DO_ESTADO]],
        "conexoes": as_conexoes,
        "ajustes": {k: v for k, v in opcoes.items() if k in AJUSTES_DO_ACESSORIO},
        **_linhas_e_presentes(params),
    }


def _linhas_e_presentes(params: dict[str, Any]) -> dict[str, Any]:
    saida: dict[str, Any] = {}
    if params.get("linhas") is not None:
        linhas = params["linhas"]
        if not isinstance(linhas, list) or not all(isinstance(x, dict) for x in linhas):
            raise _recusa_do_estado("as linhas do «Agora» são uma lista de {rotulo, valor}.")
        saida["linhas"] = [
            {"rotulo": _curto(x.get("rotulo"), "o rótulo de uma linha", ROTULO_DA_LINHA),
             "valor": _curto(x.get("valor"), "o valor de uma linha", VALOR_DA_LINHA)}
            for x in linhas[:LINHAS_DO_AGORA]]
    if params.get("presentes") is not None:
        presentes = params["presentes"]
        if not isinstance(presentes, list):
            raise _recusa_do_estado("os presentes são uma lista de nomes.")
        saida["presentes"] = list(dict.fromkeys(
            _curto(n, "um presente", 40) for n in presentes[:ITENS_DO_ESTADO]))
    if params.get("limiar") is not None:
        limiar = params["limiar"]
        if isinstance(limiar, bool) or not isinstance(limiar, int) or not 0 <= limiar <= 10:
            raise _recusa_do_estado("o limiar do clima é um número de 0 a 10.")
        saida["limiar"] = limiar
    if params.get("situacao") is not None:
        saida["situacao"] = _situacao_do_estado(params["situacao"])
    if params.get("leituras") is not None:
        leituras = params["leituras"]
        if not isinstance(leituras, list):
            raise _recusa_do_estado("as leituras são uma lista de {opcao, nivel, frase}.")
        saida["leituras"] = [_leitura_do_estado(x) for x in leituras[:ITENS_DO_ESTADO]]
    if params.get("maximos") is not None:
        saida["maximos"] = _maximos_do_estado(params["maximos"])
    if params.get("valores") is not None:
        saida["valores"] = _valores_do_estado(params["valores"])
    if params.get("acoes") is not None:
        saida["acoes"] = _acoes_do_estado(params["acoes"])
    if params.get("trilhas") is not None:
        saida["trilhas"] = _trilhas_do_estado(params["trilhas"])
    return saida


def _trilhas_do_estado(bruto: Any) -> dict[str, str]:
    if (not isinstance(bruto, dict) or sorted(bruto) != sorted(TRILHAS)
            or any(v not in ESTADOS_DA_TRILHA for v in bruto.values())):
        raise _recusa_do_estado(
            f"as trilhas são {{{', '.join(TRILHAS)}}}, cada uma {', '.join(ESTADOS_DA_TRILHA)}.")
    return {t: bruto[t] for t in TRILHAS}


def _acoes_do_estado(bruto: Any) -> dict[str, str]:
    if not isinstance(bruto, dict) or not all(isinstance(t, str) for t in bruto.values()):
        raise _recusa_do_estado("as ações do estado são um objeto {id da ação: texto}.")
    return {_curto(k, "o id de uma ação do estado", 40): t[:TEXTO_DA_ACAO]
            for k, t in list(bruto.items())[:ITENS_DO_ESTADO]}


def _situacao_do_estado(bruto: Any) -> dict[str, Any]:
    if not isinstance(bruto, dict) or bruto.get("estado") not in SITUACOES:
        raise _recusa_do_estado(
            f"a situação é um objeto {{estado, frase}}, com o estado um de {', '.join(SITUACOES)}.")
    frase = bruto.get("frase")
    return {"estado": bruto["estado"],
            "frase": None if frase in (None, "") else _curto(frase, "a frase da situação",
                                                              FRASE_DA_SITUACAO)}


def _leitura_do_estado(bruto: Any) -> dict[str, Any]:
    if not isinstance(bruto, dict):
        raise _recusa_do_estado("cada leitura é um objeto {opcao, nivel, frase}.")
    nivel, frase, cego = bruto.get("nivel"), bruto.get("frase"), bruto.get("cego", False)
    if nivel is not None and (isinstance(nivel, bool) or not isinstance(nivel, int)
                              or not 0 <= nivel <= 100):
        raise _recusa_do_estado("o nível de uma leitura vai de 0 a 100, ou nulo.")
    if not isinstance(cego, bool):
        raise _recusa_do_estado("o cego de uma leitura é verdadeiro ou falso.")
    opcao = _curto(bruto.get("opcao"), "a opção de uma leitura", 40)
    if not _CHAVE_DE_LANCADOR.match(opcao):
        raise _recusa_do_estado("a opção de uma leitura é o id de uma opção do manifesto.")
    return {"opcao": opcao,
            "nivel": nivel,
            "frase": None if frase in (None, "") else _curto(frase, "a frase de uma leitura",
                                                              FRASE_DA_LEITURA),
            "cego": cego}


AJUSTES_DO_ACESSORIO = frozenset({
    "limiar_fundo", "acelerador", "camada", "camada_s", "lado_unico", "gestos_no_nativo",
    "toque_de_confirmacao", "pulso_da_barra", "sem_pisca",
})


_Valores = tuple[int, int, int, int, int, int, tuple[tuple[float, float], ...]]
REPOUSO_DAS_ENTRADAS: _Valores = (128, 128, 128, 128, 0, 0, ())
_PONTAS = ((0, 128, 255),) * 4 + ((0, 255),) * 2


def _mudou(antes: _Valores | None, agora: _Valores) -> bool:
    if antes is None:
        return agora != REPOUSO_DAS_ENTRADAS
    for velho, novo, pontas in zip(antes[:6], agora[:6], _PONTAS, strict=True):
        if novo != velho and (abs(novo - velho) > FAIXA_MORTA_DO_EIXO or novo in pontas):
            return True
    dedos_antes, dedos_agora = antes[6], agora[6]
    return len(dedos_antes) != len(dedos_agora) or any(
        abs(a - b) > FAIXA_MORTA_DO_DEDO
        for velho, novo in zip(dedos_antes, dedos_agora, strict=True)
        for a, b in zip(velho, novo, strict=True)
    )


def _carga_das_entradas(uniq: str | None, jogador: Any, via: Any, valores: _Valores
                        ) -> dict[str, Any]:
    lx, ly, rx, ry, l2, r2, dedos = valores
    return {"uniq": uniq, "jogador": jogador, "transporte": via,
            "lx": lx, "ly": ly, "rx": rx, "ry": ry, "l2": l2, "r2": r2,
            "dedos": [{"x": x, "y": y} for x, y in dedos]}


_Movimento = tuple[tuple[float, float, float], tuple[float, float, float]]
REPOUSO_DO_MOVIMENTO: _Movimento = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))


def _o_movimento_mudou(antes: _Movimento | None, agora: _Movimento) -> bool:
    if antes is None:
        return agora != REPOUSO_DO_MOVIMENTO
    return any(
        abs(novo - velho) > faixa
        for (lado_antes, lado_agora), faixa in zip(
            zip(antes, agora, strict=True), (FAIXA_MORTA_DO_GIRO, FAIXA_MORTA_DA_ACEL),
            strict=True)
        for velho, novo in zip(lado_antes, lado_agora, strict=True)
    )


def _carga_do_movimento(uniq: str | None, jogador: Any, via: Any, valores: _Movimento
                        ) -> dict[str, Any]:
    (gx, gy, gz), (ax, ay, az) = valores
    return {"uniq": uniq, "jogador": jogador, "transporte": via,
            "giro": {"x": round(gx, 2), "y": round(gy, 2), "z": round(gz, 2)},
            "acel": {"x": round(ax, 3), "y": round(ay, 3), "z": round(az, 3)}}


def _estilo_do_catalogo(valor: Any) -> str | None:
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_CHAVE, chave_do_catalogo

    chave = chave_do_catalogo(valor)
    return chave if isinstance(chave, str) and chave in POR_CHAVE else None


def _esta_em_cena(dito: dict[str, Any]) -> bool:
    em_cena = dito.get("em_cena")
    if isinstance(em_cena, bool):
        return em_cena
    jogo = dito.get("jogo")
    return isinstance(jogo, str) and bool(jogo)


def _estilo_com_o_jogo(dito: dict[str, Any]) -> str | None:
    return _estilo_do_catalogo(dito.get("estilo")) if _esta_em_cena(dito) else None


def carga_do_estilo(carga: Any) -> dict[str, Any] | None:
    if not isinstance(carga, dict):
        return None
    jogo = carga.get("jogo")
    controles = carga.get("controles")
    return {
        "estilo": _estilo_com_o_jogo(carga),
        "jogo": jogo if isinstance(jogo, str) and jogo else None,
        "controles": [
            {"jogador": c.get("jogador"), "estilo": _estilo_com_o_jogo(c)}
            for c in (controles if isinstance(controles, list) else []) if isinstance(c, dict)
        ],
    }


async def _traduzir_o_estilo(entrada: asyncio.Queue[Any], saida: asyncio.Queue[Any]) -> None:
    antes: dict[str, Any] | None = None
    while True:
        agora = carga_do_estilo(await entrada.get())
        if agora is None or agora == antes:
            continue
        antes = agora
        _por_na_fila(saida, {**agora, "t": time.monotonic()})


@dataclass
class _Compasso:
    pendente: dict[str, Any] | None = None
    relogio: asyncio.TimerHandle | None = None

    def cancelar(self) -> None:
        if self.relogio is not None:
            self.relogio.cancel()
        self.pendente = self.relogio = None


PREFIXO_DO_APELIDO = "ctl-"
APELIDO_SEM_EXTENSAO = PREFIXO_DO_APELIDO + "sem-extensao"
UNIQS_SEM_CONTROLE = frozenset({"", "todos"})
VALIDADE_DOS_CONTROLES_S = 0.25
_UNIQ_NA_LINHA = re.compile(rb'("uniq"\s*:\s*")((?:[^"\\]|\\.)*)(")')
_DOIS_PONTOS = rb"(?P<e>[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5})"
_ESCAPE = rb"\\u[0-9a-fA-F]{4}|\\."
_BORDA_ANTES = rb"(?:(?<![0-9A-Za-z_-])|(?<=\\[bfnrt])|(?<=\\u[0-9a-fA-F]{4}))"
_BORDA_DEPOIS = rb"(?![0-9A-Za-z_-])"
_COLADO = rb"(?=[0-9a-fA-F]{12})" + _BORDA_ANTES + (
    rb"(?:(?P<h>(?=[0-9]*[a-fA-F])[0-9a-fA-F]{12})|(?P<n>[0-9]{12}))" + _BORDA_DEPOIS)
_ENDERECO = _DOIS_PONTOS + b"|" + _COLADO
_ENDERECO_INTEIRO = re.compile((_DOIS_PONTOS + b"|" + _COLADO).decode())
TAMANHO_DA_CHAVE_DOS_APELIDOS = 32


def _achadores(padrao: bytes) -> tuple[re.Pattern[bytes], re.Pattern[bytes]]:
    return re.compile(padrao), re.compile(padrao + b"|" + _ESCAPE)


_SO_O_ENDERECO = _achadores(_ENDERECO)


def sem_endereco(linha: bytes) -> bytes:
    marca = APELIDO_SEM_EXTENSAO.encode()
    return _SO_O_ENDERECO[b"\\" in linha].sub(
        lambda achado: marca if achado.lastgroup in ("e", "h") else achado.group(), linha)


def chave_dos_apelidos(caminho: Path) -> bytes:
    try:
        chave = caminho.read_bytes()
        if len(chave) == TAMANHO_DA_CHAVE_DOS_APELIDOS:
            return chave
    except OSError as exc:
        logger.info("mods_chave_dos_apelidos_nova", motivo=type(exc).__name__)
    chave = secrets.token_bytes(TAMANHO_DA_CHAVE_DOS_APELIDOS)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd, nome = tempfile.mkstemp(prefix=".chave-", dir=caminho.parent)
    try:
        with os.fdopen(fd, "wb") as arquivo:
            arquivo.write(chave)
        os.replace(nome, caminho)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(nome)
        raise
    return chave


class Apelidos:
    def __init__(self, chave: bytes | Callable[[], bytes],
                 controles: Callable[[], Sequence[str]] = tuple) -> None:
        self._chave = chave
        self._controles = controles
        self._de_volta: dict[tuple[str, str], str] = {}
        self._conhecidos: dict[str, str] = {}
        self._apelidados: dict[tuple[str, str], bytes] = {}
        self._formas: dict[bytes, str] = {}
        self._achadores = _SO_O_ENDERECO
        self._lido_em = float("-inf")

    def _a_chave(self) -> bytes:
        if callable(self._chave):
            self._chave = self._chave()
        return self._chave

    def de(self, mod_id: str, uniq: str) -> str:
        if uniq in UNIQS_SEM_CONTROLE or uniq.startswith(PREFIXO_DO_APELIDO):
            return uniq
        marca = hmac.new(self._a_chave(), f"{mod_id}\0{uniq}".encode(), hashlib.sha256)
        return PREFIXO_DO_APELIDO + marca.hexdigest()[:20]

    def _reler(self) -> None:
        self._lido_em = time.monotonic()
        try:
            agora = [u for u in self._controles() if isinstance(u, str)
                     and u not in UNIQS_SEM_CONTROLE and not u.startswith(PREFIXO_DO_APELIDO)]
        except Exception as exc:
            logger.debug("mods_apelido_sem_os_controles", err=str(exc))
            return
        novos = [u for u in agora if self._conhecidos.get(u.lower()) != u]
        if not novos:
            return
        self._conhecidos.update((u.lower(), u) for u in novos)
        self._formas = {
            json.dumps(u, ensure_ascii=False)[1:-1].encode(): u
            for u in self._conhecidos.values() if not _ENDERECO_INTEIRO.fullmatch(u)}
        soltos = b"|".join(re.escape(f) for f in sorted(self._formas, key=len, reverse=True))
        self._achadores = _achadores(
            _BORDA_ANTES + b"(?P<c>" + soltos + b")" + _BORDA_DEPOIS + b"|" + _ENDERECO
        ) if soltos else _SO_O_ENDERECO

    def uniq_de(self, mod_id: str, apelido: str) -> str:
        if not apelido.startswith(PREFIXO_DO_APELIDO):
            return apelido
        if (mod_id, apelido) not in self._de_volta:
            self._reler()
            for uniq in self._conhecidos.values():
                self._de_volta[(mod_id, self.de(mod_id, uniq))] = uniq
        return self._de_volta.get((mod_id, apelido), apelido)

    def _apelido(self, mod_id: str, texto: str) -> bytes:
        uniq = self._conhecidos.get(texto.lower())
        if uniq is None:
            return json.dumps(self.de(mod_id, texto), ensure_ascii=False)[1:-1].encode()
        if (mod_id, uniq) not in self._apelidados:
            self._apelidados[(mod_id, uniq)] = self.de(mod_id, uniq).encode()
        return self._apelidados[(mod_id, uniq)]

    def na_linha(self, mod_id: str, linha: bytes) -> bytes:
        if time.monotonic() - self._lido_em > VALIDADE_DOS_CONTROLES_S:
            self._reler()

        def da_chave(achado: re.Match[bytes]) -> bytes:
            cru = achado.group(2)
            try:
                uniq = json.loads(b'"' + cru + b'"') if b"\\" in cru else cru.decode()
            except ValueError:
                return achado.group(0)
            return achado.group(1) + self._apelido(mod_id, uniq) + achado.group(3)

        relido = False

        def do_resto(achado: re.Match[bytes]) -> bytes:
            nonlocal relido
            trecho, grupo = achado.group(), achado.lastgroup
            if grupo is None:
                return trecho
            if grupo == "c":
                return self._apelido(mod_id, self._formas[trecho])
            texto = trecho.decode() if grupo == "e" else trecho.decode().lower()
            if grupo == "n" and texto not in self._conhecidos:
                if not relido:
                    relido = True
                    self._reler()
                if texto not in self._conhecidos:
                    return trecho
            return self._apelido(mod_id, texto)

        if b'"uniq"' in linha:
            linha = _UNIQ_NA_LINHA.sub(da_chave, linha)
        return self._achadores[b"\\" in linha].sub(do_resto, linha)

    def no_pedido(self, mod_id: str, valor: Any) -> Any:
        if isinstance(valor, dict):
            return {k: (self.uniq_de(mod_id, v) if k == "uniq" and isinstance(v, str)
                        else self.no_pedido(mod_id, v)) for k, v in valor.items()}
        if isinstance(valor, list):
            return [self.no_pedido(mod_id, v) for v in valor]
        return valor


PISO_DAS_RECUSAS = 20
JANELA_DAS_RECUSAS_S = 60.0
GUARDA_DAS_RECUSAS = 1000
TETO_DA_FRASE_DA_RECUSA = 160


@dataclass(frozen=True)
class RecusasDaExtensao:
    total: int
    por_motivo: dict[int, int]
    ultima: str
    codigo: int
    em: float


def recusas_da_linha(bruto: Any, agora: float) -> RecusasDaExtensao | None:
    if not isinstance(bruto, dict):
        return None
    total, em = bruto.get("total"), bruto.get("em")
    frase, motivo = bruto.get("frase"), bruto.get("motivo")
    if (isinstance(total, bool) or not isinstance(total, int) or isinstance(em, bool)
            or not isinstance(em, int | float) or not isinstance(frase, str)
            or isinstance(motivo, bool) or not isinstance(motivo, int)):
        return None
    if total < PISO_DAS_RECUSAS or agora - em >= JANELA_DAS_RECUSAS_S:
        return None
    motivos = bruto.get("por_motivo")
    por_motivo = {int(c): n for c, n in motivos.items() if str(c).lstrip("-").isdigit()
                  and isinstance(n, int)} if isinstance(motivos, dict) else {}
    return RecusasDaExtensao(total, por_motivo, frase, motivo, float(em))


class Porta:
    def __init__(
        self,
        caminho: Path,
        bus: EventBus,
        *,
        escritor: Escritor,
        o_jogo_escreve: OJogoEscreve,
        uniq_do_posto: UniqDoPosto,
        pulsador: Pulsador | None = None,
        controles: Controles | None = None,
        ligar_a_chave: LigarAChave | None = None,
        relogio: Callable[[], float] = time.monotonic,
        arbitro: Arbitro | None = None,
        fonte_da_tela: Callable[[], FonteDaTela] = fonte_do_sistema,
        abrir_o_jogo: AbrirOJogo = abrir_pelo_lancador,
        apelidos: Apelidos | None = None,
        parede: Callable[[], float] = time.time,
        servico_acessivel: Callable[[], Any] | None = None,
    ) -> None:
        self.caminho = caminho
        self.apelidos = apelidos
        self._servico_acessivel: Callable[[], Any] | None = (
            servico_acessivel if servico_acessivel is not None
            else escritor.acessivel if isinstance(escritor, EscritorDoServico) else None)
        self.ao_recusar: Callable[[str], None] | None = None
        self.ao_dizer_os_valores: Callable[[str, dict[str, Any]], None] | None = None
        self.ao_mexer_na_opcao: Callable[[str], None] | None = None
        self._parede = parede
        self._recusas: dict[str, deque[tuple[float, float, int, str]]] = {}
        self._abrir_o_jogo = abrir_o_jogo
        self._fonte_da_tela = fonte_da_tela
        self._regioes_da_tela: dict[str, Regiao] = {}
        self._pedidos_da_tela = 0
        self._captura_da_tela: asyncio.Task[None] | None = None
        self._vigia_do_peso: asyncio.Task[None] | None = None
        self._prazo_do_peso: asyncio.TimerHandle | None = None
        self._acordar_o_vigia: asyncio.Event | None = None
        self._escalas: set[tuple[str, str]] = set()
        self._anticheat_por_appid: dict[str, str] = {}
        self._arbitro: Arbitro | None = (
            arbitro if arbitro is not None
            else escritor.arbitro if isinstance(escritor, EscritorDoServico) else None)
        self._ligar_a_chave = ligar_a_chave
        self._controles = controles
        self.bus = bus
        self._pulsador = pulsador
        self._escritor = escritor
        self._o_jogo_escreve = o_jogo_escreve
        self._uniq_do_posto = uniq_do_posto
        self._fichas: dict[str, _Credencial] = {}
        self._apresentadas: dict[str, asyncio.Event] = {}
        self._server: asyncio.AbstractServer | None = None
        self._inode: int | None = None
        self._conexoes: set[_Conexao] = set()
        self._relogio = relogio
        self._publicacoes: dict[str, deque[float]] = {}
        self._aparelhos_pedidos: dict[str, deque[float]] = {}
        self._estados_dos_acessorios: dict[str, dict[str, Any]] = {}
        self._escritas: dict[str, dict[str, dict[str, float]]] = {}
        self._efeitos: dict[str, dict[str, dict[str, str]]] = {}
        self._valores: dict[str, dict[str, dict[str, dict[str, Any]]]] = {}
        self._jogos_dos_lancadores: dict[str, list[dict[str, Any]]] = {}
        self._botoes_antes: dict[str | None, frozenset[str]] | None = None
        self._entradas_enviadas: dict[str | None, tuple[_Valores | None, float, Any, Any]] = {}
        self._series: dict[str, int] = {}
        self._livres: dict[tuple[str, str], _Compasso] = {}
        self._opcoes_vivas: dict[tuple[str, str], _Compasso] = {}
        self._barras: dict[tuple[str, str], _Compasso] = {}
        self._movimento_enviado: dict[str | None, tuple[_Movimento | None, float, Any, Any]] = {}
        self._luz_de_agora: dict[str, tuple[Any, tuple[int, int, int]]] = {}
        self._luz_enviada: dict[str, tuple[tuple[int, int, int], float]] = {}
        self._luz_lida_em: float | None = None
        self._vivas_de_antes: frozenset[str] = frozenset()
        self._mensagens: dict[str, deque[float]] = {}
        self._esperas: dict[str, tuple[str, asyncio.Future[Any]]] = {}
        self._serie_da_mensagem = 0

    def registrar(self, ficha: str, mod_id: str, pid: int, permissoes: list[str],
                  *, comandos: tuple[str, ...] = (),
                  acoes_dos_aparelhos: tuple[str, ...] = (),
                  abrir_o_aparelho: Callable[[Any], int] | None = None) -> None:
        self._recusas.pop(mod_id, None)
        self._apresentadas[ficha] = asyncio.Event()
        self._fichas[ficha] = _Credencial(
            mod_id, pid, frozenset(permissoes), frozenset(comandos),
            frozenset(acoes_dos_aparelhos), abrir_o_aparelho)

    def esquecer(self, ficha: str) -> None:
        if (credencial := self._fichas.get(ficha)) is not None:
            self._abrir_a_porta_calada(credencial.mod_id, None, None)
        self._fichas.pop(ficha, None)
        self._apresentadas.pop(ficha, None)

    def apresentou(self, ficha: str) -> bool:
        evento = self._apresentadas.get(ficha)
        return evento is not None and evento.is_set()

    async def esperar_a_apresentacao(self, ficha: str, prazo_s: float | None) -> bool:
        evento = self._apresentadas.get(ficha)
        if evento is None:
            return False
        try:
            await no_prazo(evento.wait(), timeout=prazo_s)
        except (TimeoutError, asyncio.TimeoutError):
            return False
        return True

    def _contar_a_recusa(self, mod_id: str, recusa: RecusaError) -> None:
        if not recusa.conta:
            return
        fila = self._recusas.setdefault(mod_id, deque(maxlen=GUARDA_DAS_RECUSAS))
        fila.append((self._relogio(), self._parede(), recusa.codigo,
                     " ".join(recusa.frase.split())[:TETO_DA_FRASE_DA_RECUSA]))
        if self.ao_recusar is not None:
            try:
                self.ao_recusar(mod_id)
            except Exception:
                logger.warning("mods_porta_recusa_sem_aviso", mod=mod_id, exc_info=True)

    def recusas_de(self, mod_id: str) -> RecusasDaExtensao | None:
        fila = self._recusas.get(mod_id)
        if not fila:
            return None
        agora = self._relogio()
        while fila and agora - fila[0][0] >= JANELA_DAS_RECUSAS_S:
            fila.popleft()
        if not fila:
            return None
        por_motivo: dict[int, int] = {}
        for _t, _p, codigo, _frase in fila:
            por_motivo[codigo] = por_motivo.get(codigo, 0) + 1
        _t, em, codigo, frase = fila[-1]
        return RecusasDaExtensao(len(fila), por_motivo, frase, codigo, em)

    def vivas(self) -> frozenset[str]:
        return frozenset(con.sessao.mod_id for con in self._conexoes if con.sessao is not None)

    def _mudaram_as_vivas(self) -> None:
        if not isinstance(self._escritor, EscritorDoServico):
            return
        from hefesto_dualsense4unix.daemon.caderno_do_tique import acordar_quem_espera

        acordar_quem_espera(self._escritor._daemon)
        nome = self._escritor.perfil_que_nomeia(self.vivas() ^ self._vivas_de_antes)
        self._vivas_de_antes = self.vivas()
        if nome is None:
            return
        try:
            laco = asyncio.get_running_loop()
        except RuntimeError:
            logger.warning("mods_porta_modo_sem_laco", perfil=nome)
            return
        tarefa = laco.create_task(self._levar("profile.reaplicar", "profile.reaplicar",
                                              {"name": nome}))
        tarefa.add_done_callback(_sem_recusa_solta)

    def assinaturas_de(self, mod_id: str) -> list[asyncio.Queue[Any]]:
        return [
            fila
            for con in self._conexoes
            if con.sessao is not None and con.sessao.mod_id == mod_id
            for _topico, fila in con.assinaturas
        ]

    @property
    def aberta(self) -> bool:
        return self._server is not None

    async def iniciar(self) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(FileNotFoundError):
            self.caminho.unlink()
        antiga = os.umask(0o177)
        try:
            self._server = await asyncio.start_unix_server(
                self._atender, path=str(self.caminho), limit=MAX_PAYLOAD_BYTES + 1024
            )
        finally:
            os.umask(antiga)
        os.chmod(self.caminho, 0o600)
        self._inode = self.caminho.stat().st_ino
        _A_PORTA["viva"] = self
        logger.info("mods_porta_aberta", caminho=str(self.caminho))

    async def parar(self) -> None:
        if _A_PORTA["viva"] is self:
            _A_PORTA["viva"] = None
        server, self._server = self._server, None
        if server is not None:
            server.close()
        captura_da_tela = self._captura_da_tela
        if captura_da_tela is not None:
            captura_da_tela.cancel()
            await asyncio.wait({captura_da_tela}, timeout=PRAZO_DA_CAPTURA_SAIR_S)
        if self._vigia_do_peso is not None:
            self._vigia_do_peso.cancel()
        if self._prazo_do_peso is not None:
            self._prazo_do_peso.cancel()
        for con in list(self._conexoes):
            for tarefa in con.tarefas:
                tarefa.cancel()
        if server is not None:
            with contextlib.suppress(Exception):
                await no_prazo(server.wait_closed(), timeout=PRAZO_PARA_FECHAR_S)
        if self._inode is not None:
            with contextlib.suppress(FileNotFoundError):
                if self.caminho.stat().st_ino == self._inode:
                    self.caminho.unlink()
            self._inode = None

    async def _atender(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        con = _Conexao(escritor=writer)
        self._conexoes.add(con)
        try:
            par = credencial_do_par(writer.get_extra_info("socket"))
            from hefesto_dualsense4unix.daemon.ipc_handlers import Chamador, chamador_de_agora

            chamador_de_agora.set(Chamador(pid=par[0] if par and par[0] > 0 else None))
            while True:
                try:
                    cru = await reader.readline()
                except (asyncio.LimitOverrunError, ValueError):
                    await self._enviar(con, writer, _erro(
                        None, CODE_INVALID_REQUEST,
                        f"pedido maior que {MAX_PAYLOAD_BYTES} bytes"))
                    break
                if not cru:
                    break
                resposta = await self._despachar(con, writer, cru, par)
                if resposta is not None:
                    await self._enviar(con, writer, resposta)
                if con.sessao is None:
                    break
        except (ConnectionError, asyncio.IncompleteReadError) as exc:
            logger.debug("mods_porta_caiu", mod=con.sessao.mod_id if con.sessao else None,
                         err=type(exc).__name__)
        except Exception as exc:
            logger.warning("mods_porta_erro", err=str(exc), exc_info=True)
        finally:
            await self._limpar_a_conexao(con)
            with contextlib.suppress(Exception):
                writer.close()
                await writer.wait_closed()

    async def _limpar_a_conexao(self, con: _Conexao) -> None:
        sessao = con.sessao

        def soltar_a_vibracao() -> Any:
            if con.vibrando and sessao is not None:
                return self._soltar_a_vibracao(sessao, con.vibrando)
            return None

        def da_ultima() -> str | None:
            return None if sessao is None or sessao.mod_id in self.vivas() else sessao.mod_id

        def cancelar_as_tarefas() -> None:
            for tarefa in con.tarefas:
                tarefa.cancel()

        def soltar_as_assinaturas() -> None:
            for topico, fila in con.assinaturas:
                self.bus.unsubscribe(topico, fila)

        passos: list[tuple[str, Callable[[], Any]]] = [
            ("tarefas", cancelar_as_tarefas),
            ("assinaturas", soltar_as_assinaturas),
            ("acessorio", lambda: self._soltar_o_acessorio(sessao.mod_id, con.funcoes_do_acessorio)
             if con.acessorio_preso() and sessao is not None else None),
            ("porta", lambda: self._conexoes.discard(con)),
            ("estado", lambda: self._esvaziar_o_estado(con) if da_ultima() else None),
            ("fonte", lambda: self._esquecer_na_fonte(sessao) if da_ultima() else None),
            ("motores", soltar_a_vibracao),
            ("escritas", lambda: self._esquecer_as_escritas(m) if (m := da_ultima()) else None),
            ("ajustes", lambda: self._soltar_os_ajustes(m) if (m := da_ultima()) else None),
            ("caladas", lambda: self._abrir_a_porta_calada(m, None, None)
             if (m := da_ultima()) else None),
            ("vivas", lambda: self._mudaram_as_vivas() if sessao is not None else None),
        ]
        for nome, passo in passos:
            try:
                retorno = passo()
                if inspect.isawaitable(retorno):
                    await retorno
            except Exception:
                logger.warning("mods_porta_limpeza_falhou", passo=nome,
                               mod=sessao.mod_id if sessao else None, exc_info=True)

    def _esvaziar_o_estado(self, con: _Conexao) -> None:
        dado = con.sessao is not None and "serie" in self._estados_dos_acessorios.get(
            con.sessao.mod_id, {})
        if not (con.deu_o_estado or dado) or con.sessao is None:
            return
        vazio = estado_vazio_dos_acessorios(con.sessao.mod_id)
        self._estados_dos_acessorios[con.sessao.mod_id] = vazio
        self._dizer_os_valores(con.sessao.mod_id, {})
        if "ler:acessorios.gesto" in con.sessao.permissoes:
            self.bus.publish(EventTopic.ACESSORIOS_ESTADO, vazio)

    def _esquecer_na_fonte(self, sessao: _Credencial | None) -> None:
        fonte = self._fonte()
        if fonte is not None and sessao is not None:
            fonte.esquecer(_origem(sessao))

    async def _enviar(self, con: _Conexao, writer: asyncio.StreamWriter, linha: bytes) -> None:
        if self.apelidos is not None and con.sessao is not None:
            linha = self.apelidos.na_linha(con.sessao.mod_id, linha)
        else:
            linha = sem_endereco(linha)
        async with con.trava:
            fd, con.fd_da_resposta = con.fd_da_resposta, None
            if fd is None:
                writer.write(linha + b"\n")
                await writer.drain()
                return
            try:
                entregar_com_o_fd(writer.get_extra_info("socket"), linha + b"\n", fd)
            finally:
                os.close(fd)

    async def _despachar(
        self,
        con: _Conexao,
        writer: asyncio.StreamWriter,
        cru: bytes,
        par: tuple[int, int, int] | None,
    ) -> bytes | None:
        try:
            pedido = json.loads(cru.decode("utf-8").strip() or "null")
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return _erro(None, CODE_PARSE_ERROR, f"parse: {exc}")
        if not isinstance(pedido, dict):
            return _erro(None, CODE_PARSE_ERROR, "o pedido não é objeto")
        req_id = pedido.get("id")
        metodo = pedido.get("method")
        params = pedido.get("params") or {}
        if not isinstance(metodo, str) or not isinstance(params, dict):
            return _erro(req_id, CODE_INVALID_REQUEST, "method e params são obrigatórios")
        if con.sessao is not None and (demais := self._cobrar_o_pedido(con)) is not None:
            self._contar_a_recusa(con.sessao.mod_id, demais)
            return _erro(req_id, demais.codigo, demais.frase)
        if self.apelidos is not None and con.sessao is not None:
            params = self.apelidos.no_pedido(con.sessao.mod_id, params)
        try:
            if con.sessao is None and metodo == "aparelho.abrir":
                return _resposta(req_id, await self._abrir_o_aparelho(con, params, par))
            if con.sessao is None:
                if metodo != "mod.ola":
                    raise RecusaError(CODE_QUEM_E_VOCE, "a primeira palavra é mod.ola")
                credencial = self._apresentar(params, par)
                self._caber_mais_uma_conexao(credencial)
                con.sessao = credencial
                self._mudaram_as_vivas()
                return _resposta(req_id, {
                    "id": con.sessao.mod_id,
                    "api": API_DAS_MODIFICACOES,
                    "permissoes": sorted(con.sessao.permissoes),
                })
            atender = _ATENDIDOS.get(metodo)
            if atender is None:
                raise RecusaError(CODE_METHOD_NOT_FOUND, f"método desconhecido: {metodo}")
            feito = atender(self, con, con.sessao, writer, metodo, params)
            if inspect.isawaitable(feito):
                feito = await feito
            self._abrir_a_porta_calada(con.sessao.mod_id, metodo, params)
            return _resposta(req_id, feito)
        except RecusaError as recusa:
            if con.sessao is not None:
                self._anotar_a_recusa(con.sessao.mod_id, recusa)
                self._anotar_a_porta_calada(con.sessao.mod_id, recusa, metodo, params)
            return _erro(req_id, recusa.codigo, recusa.frase, recusa.dados)

    async def _escrever_pela_conexao(self, con: _Conexao, sessao: _Credencial, metodo: str,
                                     params: dict[str, Any]) -> Any:
        marca_do_gesto = gesto_de_agora.set(f"mod:{sessao.mod_id}:{metodo}")
        try:
            feito = await self._escrever(sessao, metodo, params)
        finally:
            gesto_de_agora.reset(marca_do_gesto)
        if metodo == "vibracao.set":
            _anotar_a_vibracao(con, params)
        return feito

    def _cobrar_o_pedido(self, con: _Conexao) -> RecusaError | None:
        agora = self._relogio()
        janela = con.pedidos
        while janela and agora - janela[0] >= 1.0:
            janela.popleft()
        if len(janela) < TETO_DE_PEDIDOS_POR_SEGUNDO:
            janela.append(agora)
            return None
        if con.avisou_em is None or agora - con.avisou_em >= JANELA_DAS_RECUSAS_S:
            con.avisou_em = agora
            logger.warning("mods_porta_pedidos_demais",
                           mod=con.sessao.mod_id if con.sessao else None,
                           teto=TETO_DE_PEDIDOS_POR_SEGUNDO)
        return RecusaError(
            CODE_TETO_CHEIO,
            f"pedidos demais: a porta aceita até {TETO_DE_PEDIDOS_POR_SEGUNDO} por segundo por "
            "conexão.")

    def _caber_mais_uma_conexao(self, credencial: _Credencial) -> None:
        vivas = sum(1 for c in self._conexoes if c.sessao is credencial)
        if vivas < CONEXOES_POR_FICHA:
            return
        recusa = RecusaError(
            CODE_TETO_CHEIO,
            f"a extensão já tem {CONEXOES_POR_FICHA} conexões abertas na porta.")
        self._contar_a_recusa(credencial.mod_id, recusa)
        raise recusa

    async def _abrir_o_aparelho(self, con: _Conexao, params: dict[str, Any],
                                par: tuple[int, int, int] | None) -> dict[str, Any]:
        credencial = self._apresentar(params, par)
        if credencial.abrir_o_aparelho is None:
            raise RecusaError(CODE_SEM_PERMISSAO,
                              "aparelho.abrir pede a permissão aparelhos e o aparelho declarado")
        agora = self._relogio()
        janela = self._aparelhos_pedidos.setdefault(credencial.mod_id, deque())
        while janela and agora - janela[0] >= 1.0:
            janela.popleft()
        if len(janela) >= APARELHOS_POR_SEGUNDO:
            raise RecusaError(CODE_TETO_CHEIO, f"aparelho.abrir aceita até {APARELHOS_POR_SEGUNDO} "
                                               "por segundo por extensão.")
        janela.append(agora)
        no = params.get("no")
        try:
            fd = await asyncio.to_thread(credencial.abrir_o_aparelho, no)
        except (OSError, ValueError) as exc:
            logger.info("mods_porta_aparelho_recusado", mod=credencial.mod_id, no=str(no)[:40],
                        err=str(exc))
            raise RecusaError(CODE_INVALID_PARAMS, str(exc)) from exc
        con.fd_da_resposta = fd
        logger.info("mods_porta_aparelho_entregue", mod=credencial.mod_id, no=no)
        return {"no": no}

    def _apresentar(
        self, params: dict[str, Any], par: tuple[int, int, int] | None
    ) -> _Credencial:
        ficha = params.get("ficha")
        credencial = self._fichas.get(ficha) if isinstance(ficha, str) else None
        if credencial is None:
            raise RecusaError(CODE_QUEM_E_VOCE, "ficha desconhecida")
        if par is None:
            raise RecusaError(CODE_QUEM_E_VOCE, "sem credencial do processo")
        pid, uid, _gid = par
        if uid != os.getuid() or not descende_de(pid, credencial.pid):
            logger.warning(
                "mods_porta_processo_estranho",
                mod=credencial.mod_id,
                pid=pid,
                criado=credencial.pid,
            )
            raise RecusaError(CODE_QUEM_E_VOCE, "este processo não é o que o Hefesto abriu")
        if isinstance(ficha, str) and (evento := self._apresentadas.get(ficha)) is not None:
            evento.set()
        return credencial

    def _assinar(
        self, con: _Conexao, writer: asyncio.StreamWriter, params: dict[str, Any]
    ) -> dict[str, Any]:
        assert con.sessao is not None
        topicos = params.get("topicos")
        if not isinstance(topicos, list) or not topicos:
            raise RecusaError(CODE_INVALID_PARAMS, "eventos.assinar pede a lista topicos")
        for publico in topicos:
            if publico not in TOPICOS_DE_LEITURA:
                raise RecusaError(CODE_INVALID_PARAMS, f"tópico desconhecido: {publico}")
            if f"ler:{publico}" not in con.sessao.permissoes:
                raise RecusaError(CODE_SEM_PERMISSAO, f"falta a permissão ler:{publico}")
        dedos = params.get("dedos", False)
        if not isinstance(dedos, bool) or (dedos and TOPICO_DAS_ENTRADAS not in topicos):
            raise RecusaError(CODE_INVALID_PARAMS, "dedos é true ou false, com o tópico entradas")
        con.quer_os_dedos = con.quer_os_dedos or dedos
        memoria = _pedido_da_memoria(params) if TOPICO_DA_MEMORIA in topicos else None
        regioes = _regioes_do_pedido(params) if TOPICO_DA_TELA in topicos else ()
        for publico in topicos:
            if publico in con.assinados:
                self._atualizar_a_assinatura(con, publico, memoria)
                continue
            feito = con.assinados.setdefault(publico, _Assinatura())
            if publico == TOPICO_DOS_BOTOES:
                if not self.le_os_botoes():
                    self._botoes_antes = None
                bordas = _FilaDosBotoes()
                con.filas_dos_botoes.append(bordas)
                feito.filas.append(bordas)
                con.tarefa(feito, self._encaminhar(con, writer, publico, publico, bordas),
                           f"mods-{con.sessao.mod_id}-{publico}")
                continue
            for topico in TOPICOS_DE_LEITURA[publico]:
                fila: asyncio.Queue[Any]
                if publico == TOPICO_DAS_ENTRADAS:
                    self._entradas_enviadas = {
                        uniq: (None, quando, jogador, via)
                        for uniq, (_valores, quando, jogador, via)
                        in self._entradas_enviadas.items()
                    } if self.le_as_entradas() else {}
                    fila = asyncio.Queue(maxsize=DEFAULT_QUEUE_MAXSIZE)
                    con.filas_das_entradas.append(fila)
                    feito.filas.append(fila)
                    saidas = self.bus.subscribe(EventTopic.CONTROLLER_DISCONNECTED)
                    con.no_barramento(feito, EventTopic.CONTROLLER_DISCONNECTED, saidas)
                    con.tarefa(feito, self._repousar_quem_sai(saidas),
                               f"mods-{con.sessao.mod_id}-entradas-quedas")
                elif publico == TOPICO_DO_MOVIMENTO:
                    fila = self._assinar_o_movimento(con, feito)
                elif publico == TOPICO_DA_LUZ:
                    fila = self._assinar_a_luz(con, feito)
                elif publico == TOPICO_DO_ESTILO:
                    fila = asyncio.Queue(maxsize=DEFAULT_QUEUE_MAXSIZE)
                    feito.filas.append(fila)
                    perfis = self.bus.subscribe(EventTopic.PERFIL_TROCOU)
                    con.no_barramento(feito, EventTopic.PERFIL_TROCOU, perfis)
                    con.tarefa(feito, _traduzir_o_estilo(perfis, fila),
                               f"mods-{con.sessao.mod_id}-estilo")
                elif publico == TOPICO_DA_MEMORIA and memoria is not None:
                    fila = asyncio.Queue(maxsize=DEFAULT_QUEUE_MAXSIZE)
                    feito.filas.append(fila)
                    feito.memoria = memoria
                    feito.leitor = con.tarefa(feito, self._ler_a_memoria(fila, memoria),
                                              f"mods-{con.sessao.mod_id}-memoria-leitor")
                else:
                    fila = self.bus.subscribe(topico)
                    con.no_barramento(feito, topico, fila)
                    if topico == EventTopic.MODO_ABA:
                        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import (
                            modos_da_aba_ditos,
                        )

                        for carga in modos_da_aba_ditos():
                            _por_na_fila(fila, carga)
                con.tarefa(feito, self._encaminhar(con, writer, publico, topico, fila),
                           f"mods-{con.sessao.mod_id}-{topico}")
        if TOPICO_DA_TELA in topicos:
            self._regioes_da_tela.update({r.nome: r for r in regioes})
            if con.ve_a_tela:
                self._ligar_a_captura()
        return {"assinados": list(topicos)}

    def _atualizar_a_assinatura(self, con: _Conexao, publico: str,
                                memoria: dict[str, Any] | None) -> None:
        feito = con.assinados[publico]
        if publico != TOPICO_DA_MEMORIA or memoria is None or memoria == feito.memoria:
            return
        assert con.sessao is not None
        velho = feito.leitor
        if velho is not None:
            velho.cancel()
            con.tarefas = [t for t in con.tarefas if t is not velho]
            feito.tarefas = [t for t in feito.tarefas if t is not velho]
        feito.memoria = memoria
        feito.leitor = con.tarefa(feito, self._ler_a_memoria(feito.filas[0], memoria),
                                  f"mods-{con.sessao.mod_id}-memoria-leitor")

    def _ver_a_tela(self, con: _Conexao, metodo: str, params: dict[str, Any]) -> dict[str, Any]:
        assert con.sessao is not None
        if f"ler:{TOPICO_DA_TELA}" not in con.sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, f"falta a permissão ler:{TOPICO_DA_TELA}")
        if metodo == "tela.parar":
            con.ve_a_tela = False
            return {"status": "ok"}
        self._regioes_da_tela.update({r.nome: r for r in _regioes_do_pedido(params)})
        con.ve_a_tela = True
        self._pedidos_da_tela += 1
        self._ligar_a_captura()
        return {"status": "ok"}

    def _quem_ve_a_tela(self) -> int:
        return sum(1 for con in self._conexoes
                   if con.ve_a_tela and TOPICO_DA_TELA in con.assinados)

    async def _pesar_a_mira(self, sessao: _Credencial,
                            params: dict[str, Any]) -> dict[str, Any]:
        if "escrever:mira" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, "falta a permissão escrever:mira")
        alvo = params.get("uniq")
        ganho, ate_ms = params.get("ganho"), params.get("ate_ms")
        if not isinstance(alvo, str) or not alvo:
            raise RecusaError(CODE_INVALID_PARAMS, "mira.peso pede o uniq, ou «todos»")
        if (isinstance(ganho, bool) or not isinstance(ganho, (int, float))
                or isinstance(ate_ms, bool) or not isinstance(ate_ms, int)):
            raise RecusaError(CODE_INVALID_PARAMS, "mira.peso pede ganho e ate_ms em números")
        if barra := await self._anticheat_que_barra(self._jogo_aberto()):
            raise RecusaError(
                CODE_NAO_ESCREVEU,
                f"este jogo usa {barra}: o peso da mira pede a chave do jogo ligada")
        ouvem = self._controles_que_ouvem(sessao)
        alvos = sorted(ouvem) if alvo == TODOS_OS_CONTROLES else [
            a for a in (chave_de_sensor(alvo),) if a in ouvem]
        if not alvos:
            raise _recusa_dos_controles(alvo)
        try:
            for um in alvos:
                PESO_DA_MIRA.pedir(sessao.mod_id, um, float(ganho), ate_ms)
        except ValueError as exc:
            raise RecusaError(CODE_INVALID_PARAMS, str(exc)) from exc
        self._vigiar_o_peso()
        self._anotar_a_escrita(sessao.mod_id, "mira", "" if alvo == TODOS_OS_CONTROLES else alvo)
        return {"status": "ok"}

    def _controles_que_ouvem(self, sessao: _Credencial) -> frozenset[str]:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import (
            SECAO_DO_CANAL,
            a_pilula_cala,
        )

        vivas = self.vivas()
        return frozenset(uniq for uniq, modo in _modos_ditos(SECAO_DO_CANAL["mira"]).items()
                         if not a_pilula_cala(_origem(sessao), modo, vivas))

    def _anticheat_do_jogo(self, jogo: str) -> str:
        from hefesto_dualsense4unix.integrations.prontuario_dos_jogos import jogos_instalados

        appid = jogo.removeprefix("steam_app_")
        if appid not in self._anticheat_por_appid:
            raiz = next((r for a, _nome, r in jogos_instalados() if a == appid), None)
            self._anticheat_por_appid[appid] = anticheat_do_jogo(raiz, appid)
        return self._anticheat_por_appid[appid]

    async def _anticheat_que_barra(self, jogo: str | None) -> str:
        if jogo is None:
            return ""
        anticheat = await asyncio.to_thread(self._anticheat_do_jogo, jogo)
        if not anticheat:
            return ""
        chaves = ChavesDaMemoria(arquivo_das_chaves().with_name(ARQUIVO_DO_PESO_DA_MIRA))
        liberada = await asyncio.to_thread(chaves.liberada, jogo, anticheat)
        return "" if liberada else anticheat

    async def _soltar_no_jogo_com_anticheat(self, jogo: str) -> None:
        try:
            barra = await self._anticheat_que_barra(jogo)
        except Exception as exc:
            logger.warning("mods_porta_anticheat_ilegivel", jogo=jogo, err=type(exc).__name__)
            barra = "anticheat ilegível"
        if not barra:
            return
        logger.info("mods_porta_giro_religado_pelo_anticheat", jogo=jogo, anticheat=barra)
        PESO_DA_MIRA.soltar()
        for dono in PESO_DA_MIRA.donos_do_giro():
            PESO_DA_MIRA.religar_de(dono)

    def _jogo_aberto(self) -> str | None:
        identidade = self.bus.ultimo(EventTopic.JOGO_IDENTIDADE)
        chave = identidade.get("chave") if isinstance(identidade, dict) else None
        return chave if isinstance(chave, str) and chave else None

    def _vigiar_o_peso(self) -> None:
        loop = asyncio.get_running_loop()
        if self._prazo_do_peso is not None:
            self._prazo_do_peso.cancel()
        ultimo = PESO_DA_MIRA.ultimo_prazo()
        self._prazo_do_peso = None if ultimo is None else loop.call_later(
            max(0.0, ultimo - PESO_DA_MIRA.relogio()), PESO_DA_MIRA.vencer)
        if self._vigia_do_peso is None or self._vigia_do_peso.done():
            self._vigia_do_peso = asyncio.get_running_loop().create_task(
                self._soltar_o_peso_quando_preciso(), name="mods-porta-peso-da-mira")

    async def _soltar_o_peso_quando_preciso(self) -> None:
        loop = asyncio.get_running_loop()
        vazio = asyncio.Event()
        self._acordar_o_vigia = vazio
        fechou = self.bus.subscribe(EventTopic.JOGO_FECHOU)
        modos = self.bus.subscribe(EventTopic.MODO_ABA)
        identidades = self.bus.subscribe(EventTopic.JOGO_IDENTIDADE)
        conferido: str | None = None

        def avisar() -> None:
            if not loop.is_closed():
                loop.call_soon_threadsafe(vazio.set)

        esquecer = PESO_DA_MIRA.ao_esvaziar(avisar)
        try:
            while True:
                vazio.clear()
                jogo = self._jogo_aberto()
                if jogo is not None and jogo != conferido:
                    conferido = jogo
                    await self._soltar_no_jogo_com_anticheat(jogo)
                if (not PESO_DA_MIRA.donos() and not PESO_DA_MIRA.donos_do_giro()
                        and not self._escalas):
                    break
                do_fim = asyncio.ensure_future(fechou.get())
                do_modo = asyncio.ensure_future(modos.get())
                do_jogo = asyncio.ensure_future(identidades.get())
                do_vazio = asyncio.ensure_future(vazio.wait())
                feitos, pendentes = await asyncio.wait(
                    {do_fim, do_modo, do_jogo, do_vazio}, return_when=asyncio.FIRST_COMPLETED)
                for pendente in pendentes:
                    pendente.cancel()
                if do_fim in feitos:
                    PESO_DA_MIRA.soltar()
                if do_modo in feitos:
                    self._soltar_fora_do_modo(do_modo.result())
        finally:
            esquecer()
            if self._acordar_o_vigia is vazio:
                self._acordar_o_vigia = None
            self.bus.unsubscribe(EventTopic.JOGO_FECHOU, fechou)
            self.bus.unsubscribe(EventTopic.MODO_ABA, modos)
            self.bus.unsubscribe(EventTopic.JOGO_IDENTIDADE, identidades)

    def _soltar_fora_do_modo(self, carga: Any) -> None:
        if not isinstance(carga, dict) or not isinstance(carga.get("secoes"), dict):
            return
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import a_pilula_cala

        modo, vivas = carga["secoes"].get("controles"), self.vivas()

        def perdeu(dono: str) -> bool:
            return a_pilula_cala(f"extensao:{dono}", modo, vivas)

        uniq = carga.get("uniq")
        for dono in PESO_DA_MIRA.donos():
            if perdeu(dono):
                PESO_DA_MIRA.soltar(dono, uniq if isinstance(uniq, str) else None)
        if not isinstance(uniq, str) or not uniq:
            return
        for dono in PESO_DA_MIRA.donos_do_giro():
            if perdeu(dono):
                PESO_DA_MIRA.ligar(dono, uniq)
        fonte = self._fonte()
        if fonte is not None:
            fonte.soltar_fora_da_secao(uniq)
        chave = chave_de_sensor(uniq)
        for dono, escalado in sorted(self._escalas):
            if chave_de_sensor(escalado) == chave and perdeu(dono):
                ESCALA_DA_VIBRACAO.pedir(dono, escalado, 1.0)
                self._escalas.discard((dono, escalado))

    def _ligar_a_captura(self) -> None:
        if self._captura_da_tela is None or self._captura_da_tela.done():
            self._captura_da_tela = asyncio.get_running_loop().create_task(
                self._capturar_a_tela(), name="mods-porta-tela")

    async def _capturar_a_tela(self) -> None:
        laco = asyncio.get_running_loop()
        fonte = self._fonte_da_tela()
        fechou = self.bus.subscribe(EventTopic.JOGO_FECHOU)
        vendo = [self._quem_ve_a_tela()]

        def publicar(carga: dict[str, Any]) -> None:
            laco.call_soon_threadsafe(self.bus.publish, TOPICO_DA_TELA, carga)

        captura = Captura(fonte, TelaDoJogo(tuple(self._regioes_da_tela.values())),
                          publicar=publicar,
                          assinantes=lambda: vendo[0],
                          nascidas=lambda: self._pedidos_da_tela)
        passo: asyncio.Future[None] | None = None
        recusas = 0
        try:
            while True:
                if not fechou.empty():
                    while not fechou.empty():
                        fechou.get_nowait()
                    for con in self._conexoes:
                        con.ve_a_tela = False
                vendo[0] = self._quem_ve_a_tela()
                captura.tela.regioes = tuple(self._regioes_da_tela.values())
                passo = laco.run_in_executor(None, captura.passo)
                await asyncio.shield(passo)
                if captura.recusas != recusas:
                    recusas = captura.recusas
                    for con in self._conexoes:
                        con.ve_a_tela = False
                if not captura.aberta and not any(con.ve_a_tela for con in self._conexoes):
                    return
                await asyncio.sleep(1.0 / HZ_DA_TELA)
        finally:
            self.bus.unsubscribe(EventTopic.JOGO_FECHOU, fechou)
            if passo is not None and not passo.done():
                captura.parar()
                await asyncio.wait({passo}, timeout=PRAZO_DA_CAPTURA_SAIR_S)
            if self.bus.subscriber_count(TOPICO_DA_TELA) <= 0:
                self._regioes_da_tela.clear()
            if captura.aberta:
                fonte.fechar()

    def _desassinar(self, con: _Conexao, params: dict[str, Any]) -> dict[str, Any]:
        topicos = params.get("topicos")
        if not isinstance(topicos, list) or not topicos:
            raise RecusaError(CODE_INVALID_PARAMS, "eventos.desassinar pede a lista topicos")
        for publico in topicos:
            if not isinstance(publico, str) or publico not in con.assinados:
                raise RecusaError(CODE_INVALID_PARAMS, f"tópico não assinado: {publico}")
        largados = list(dict.fromkeys(topicos))
        for publico in largados:
            con.desassinar(publico, self.bus)
        return {"desassinados": largados}

    async def _ligar_a_chave_de(self, sessao: _Credencial) -> dict[str, Any]:
        if self._ligar_a_chave is None or not await self._ligar_a_chave(sessao.mod_id):
            raise RecusaError(CODE_SEM_PERMISSAO, "a extensão não declara a chave")
        return {"ligada": True}

    def _lista_dos_controles(self, sessao: _Credencial) -> dict[str, Any]:
        if "ler:conexao" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO,
                              "falta a permissão ler:conexao")
        try:
            if self._controles is not None:
                brutos = self._controles()
            else:
                posto = self._uniq_do_posto()
                brutos = [{"uniq": posto, "jogador": None}] if posto else []
        except Exception as exc:
            logger.debug("mods_porta_lista_dos_controles_falhou", err=str(exc))
            brutos = []
        controles: list[dict[str, Any]] = []
        for bruto in brutos:
            uniq = bruto.get("uniq") if isinstance(bruto, dict) else None
            if not isinstance(uniq, str) or not uniq or any(c["uniq"] == uniq for c in controles):
                continue
            jogador = bruto.get("jogador")
            ok = isinstance(jogador, int) and not isinstance(jogador, bool) and jogador >= 1
            cor, via = bruto.get("cor"), bruto.get("transporte")
            cor = cor.strip()[:40] if isinstance(cor, str) else ""
            forte = bruto.get("luz_forte_do_jogador")
            forte = forte.lower() if isinstance(forte, str) and COR_HEXA.match(forte) else ""
            controles.append({"uniq": uniq, "jogador": jogador if ok else None,
                              **({"cor": cor, **numeros_do_plastico(cor)} if cor else {}),
                              **({"luz_forte_do_jogador": forte} if forte else {}),
                              "modelo": MODELO_DO_CONTROLE, "transporte": via_publica(via)})
        return {"controles": controles}

    def _publicar(self, con: _Conexao, params: dict[str, Any]) -> dict[str, Any]:
        assert con.sessao is not None
        topico = params.get("topico")
        if not isinstance(topico, str) or topico not in TOPICOS_DE_PUBLICACAO:
            raise RecusaError(CODE_INVALID_PARAMS, f"tópico que não se publica: {topico}")
        if f"publicar:{topico}" not in con.sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, f"falta a permissão publicar:{topico}")
        pedidas = _funcoes_do_acessorio(params.get("dados"))
        if len(set(con.funcoes_do_acessorio) | set(pedidas)) > FUNCOES_POR_PEDIDO:
            raise RecusaError(
                CODE_INVALID_PARAMS,
                f"eventos.publicar aceita até {FUNCOES_POR_PEDIDO} funções por extensão.",
            )
        mod_id = con.sessao.mod_id
        agora = self._relogio()
        janela = self._publicacoes.setdefault(mod_id, deque())
        while janela and agora - janela[0] >= 1.0:
            janela.popleft()
        if len(janela) >= PUBLICACOES_POR_SEGUNDO:
            raise RecusaError(
                CODE_INVALID_PARAMS,
                f"eventos.publicar aceita até {PUBLICACOES_POR_SEGUNDO} por segundo por extensão.",
            )
        janela.append(agora)
        evento = {"funcoes": pedidas, "origem": mod_id, "t": agora}
        self.bus.publish(TOPICOS_DE_PUBLICACAO[topico], evento)
        con.funcoes_do_acessorio.update(pedidas)
        return {"publicado": True}

    def _soltar_o_acessorio(self, mod_id: str, funcoes: dict[str, float]) -> None:
        self.bus.publish(EventTopic.JOGO_ACESSORIO, {
            "funcoes": dict.fromkeys(funcoes, 0.0),
            "origem": mod_id,
            "t": self._relogio(),
        })

    def _dizer_os_valores(self, mod_id: str, valores: dict[str, Any]) -> None:
        if self.ao_dizer_os_valores is not None:
            self.ao_dizer_os_valores(mod_id, valores)

    def _estado_dos_acessorios(self, con: _Conexao, params: dict[str, Any]) -> dict[str, Any]:
        assert con.sessao is not None
        if not con.sessao.permissoes & set(PERMISSOES_DO_ESTADO):
            raise RecusaError(
                CODE_SEM_PERMISSAO,
                "falta a permissão publicar:acessorios.estado ou ler:acessorios.gesto",
            )
        estado = estado_dos_acessorios(
            con.sessao.mod_id, params, acoes_dos_aparelhos=con.sessao.acoes_dos_aparelhos,
            de_acessorio=bool(con.sessao.permissoes & PERMISSOES_DO_CANAL_DE_ACESSORIO))
        con.deu_o_estado = True
        serie = self._series[con.sessao.mod_id] = self._series.get(con.sessao.mod_id, 0) + 1
        self._estados_dos_acessorios[con.sessao.mod_id] = {**estado, "serie": serie}
        self._dizer_os_valores(con.sessao.mod_id, estado.get("valores", {}))
        if estado.get("ligado") is not True:
            self._esquecer_as_escritas(con.sessao.mod_id)
        if "ler:acessorios.gesto" in con.sessao.permissoes:
            self.bus.publish(EventTopic.ACESSORIOS_ESTADO, estado)
        return {"recebido": True}

    def _jogos_do_lancador(self, sessao: _Credencial, params: dict[str, Any]) -> dict[str, Any]:
        if "lancador" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, "falta a permissão lancador")
        if not sessao.comandos:
            raise RecusaError(
                CODE_INVALID_PARAMS, "o manifesto não declara lancador.comandos")
        from hefesto_dualsense4unix.integrations.censo_dos_lancadores import (
            guardar_os_jogos_da_porta,
        )

        jogos = jogos_do_lancador(params, sessao.comandos)
        self._jogos_dos_lancadores[sessao.mod_id] = jogos
        guardar_os_jogos_da_porta(sessao.mod_id, jogos)
        return {"recebidos": len(jogos)}

    async def _abrir_do_lancador(self, sessao: _Credencial,
                                 params: dict[str, Any]) -> dict[str, Any]:
        if "pedir:lancador.abrir" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, "falta a permissão pedir:lancador.abrir")
        chave = params.get("chave")
        if not isinstance(chave, str) or not chave:
            raise RecusaError(CODE_INVALID_PARAMS, "lancador.abrir pede a chave do jogo")
        jogo = next((j for j in self._jogos_dos_lancadores.get(sessao.mod_id, [])
                     if j["chave"] == chave), None)
        if jogo is None:
            de_outra = any(j["chave"] == chave for mod, jogos in self._jogos_dos_lancadores.items()
                           if mod != sessao.mod_id for j in jogos)
            raise RecusaError(
                CODE_SEM_PERMISSAO if de_outra else CODE_INVALID_PARAMS,
                f"o jogo {chave} é de outra extensão" if de_outra
                else f"o jogo {chave} não está no lancador.jogos desta extensão")
        argv = list(jogo["abrir"])
        if argv[0] not in sessao.comandos:
            raise RecusaError(
                CODE_SEM_PERMISSAO, f"o comando {argv[0]!r} não está em lancador.comandos")
        if not termos_do_abrir(argv[1:]):
            raise RecusaError(
                CODE_SEM_PERMISSAO,
                "o jogo só abre com o comando e o id dele: sem opção, sem endereço e sem «=»")
        try:
            argv[0] = await asyncio.to_thread(
                lambda: comando_fora_da_caixa(argv[0], caminho_da_sessao(),
                                              pastas_que_a_caixa_escreve(),
                                              escritas_das_extensoes()))
        except ValueError as exc:
            logger.warning("mods_porta_comando_recusado", mod=sessao.mod_id, err=str(exc))
            raise RecusaError(CODE_NAO_ESCREVEU, "o jogo não abriu") from exc
        try:
            caminho = await asyncio.to_thread(self._abrir_o_jogo, sessao.mod_id, argv, chave)
        except Exception as exc:
            logger.warning("mods_porta_jogo_nao_abriu", mod=sessao.mod_id, err=str(exc))
            raise RecusaError(CODE_NAO_ESCREVEU, "o jogo não abriu") from exc
        logger.info("mods_porta_jogo_aberto", mod=sessao.mod_id, chave=chave, caminho=caminho)
        return {"aberto": True, "chave": chave}

    async def _ligar_a_mira(self, sessao: _Credencial,
                            params: dict[str, Any]) -> dict[str, Any]:
        if "escrever:mira" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, "falta a permissão escrever:mira")
        alvo, ligada = params.get("uniq"), params.get("ligada")
        if not isinstance(alvo, str) or not alvo.strip():
            raise RecusaError(CODE_INVALID_PARAMS, "mira.ligada pede o uniq, ou «todos»")
        if not isinstance(ligada, bool):
            raise RecusaError(CODE_INVALID_PARAMS, "mira.ligada pede ligada true ou false")
        alvo = alvo.strip()
        if ligada:
            PESO_DA_MIRA.ligar(sessao.mod_id, alvo)
            return {"status": "ok", "ligada": True}
        if barra := await self._anticheat_que_barra(self._jogo_aberto()):
            raise RecusaError(
                CODE_NAO_ESCREVEU,
                f"este jogo usa {barra}: desligar o giroscópio pede a chave do jogo ligada")
        ouvem = self._controles_que_ouvem(sessao)
        alvos = sorted(ouvem) if alvo == TODOS_OS_CONTROLES else [
            a for a in (chave_de_sensor(alvo),) if a in ouvem]
        if not alvos:
            raise _recusa_dos_controles(alvo)
        for um in alvos:
            PESO_DA_MIRA.desligar(sessao.mod_id, um)
        self._vigiar_o_peso()
        return {"status": "ok", "ligada": False}

    def _escalar_a_vibracao(self, sessao: _Credencial,
                            params: dict[str, Any]) -> dict[str, Any]:
        if "escrever:vibracao" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, "falta a permissão escrever:vibracao")
        uniq = _uniq_do_pedido(params, "vibracao.escala")
        escala: Any = params.get("escala")
        if not _numero(escala) or not 0 <= escala <= 1:
            raise RecusaError(CODE_INVALID_PARAMS, "vibracao.escala pede a escala de 0 a 1")
        chave = chave_de_sensor(uniq)
        if escala < 1 and chave not in self._controles_que_ouvem(sessao):
            raise _recusa_dos_controles(uniq)
        ESCALA_DA_VIBRACAO.pedir(sessao.mod_id, uniq, float(escala))
        self._escalas = {(d, u) for d, u in self._escalas
                         if d != sessao.mod_id or chave_de_sensor(u) != chave}
        if escala < 1:
            self._escalas.add((sessao.mod_id, uniq))
            self._vigiar_o_peso()
        return {"status": "ok", "escala": float(escala)}

    def _ligar_o_corpo(self, sessao: _Credencial, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import PedidoDoCorpo

        if "escrever:corpo" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, "falta a permissão escrever:corpo")
        uniq = _uniq_do_pedido(params, "corpo.ligar")
        ate_ms, corpo = params.get("ate_ms"), params.get("som_no_corpo", 0.0)
        gatilhos = params.get("gatilhos")
        if isinstance(ate_ms, bool) or not isinstance(ate_ms, int):
            raise RecusaError(CODE_INVALID_PARAMS, "corpo.ligar pede ate_ms em milissegundos")
        if not _numero(corpo):
            raise RecusaError(CODE_INVALID_PARAMS, "corpo.ligar pede o som_no_corpo de 0 a 1")
        if gatilhos is not None and not (
                isinstance(gatilhos, dict) and isinstance(gatilhos.get("tipo"), str)
                and _numero(gatilhos.get("forca"))):
            raise RecusaError(CODE_INVALID_PARAMS, "corpo.ligar pede gatilhos: {tipo, forca}")
        fonte = self._fonte()
        if fonte is None:
            raise RecusaError(CODE_NAO_ESCREVEU, "o tato vivo não subiu")
        modo = fonte.modo_de(uniq)
        if modo is None:
            raise RecusaError(CODE_NAO_ESCREVEU, "corpo.ligar: nenhum controle tem esse uniq")
        if fonte.cala_pelo_modo(_origem(sessao), "corpo", uniq):
            raise RecusaError(CODE_O_JOGO_ESCREVE, _FRASE_DO_MODO_QUE_CALA.get(
                str(modo), _FRASE_DO_MODO_QUE_CALA["nativo"]), {"canal": "corpo", "modo": modo},
                conta=False)
        pedido = PedidoDoCorpo(
            float(corpo),
            None if gatilhos is None else str(gatilhos["tipo"]),
            0.0 if gatilhos is None else float(gatilhos["forca"]))
        if (pedido.som_no_corpo > 0 or pedido.tipo is not None) and fonte.secao_cala(
                _origem(sessao), "corpo", uniq):
            raise _recusa_da_secao("corpo", uniq)
        try:
            fonte.corpo.pedir(_origem(sessao), uniq, pedido, ate_ms)
        except ValueError as exc:
            raise RecusaError(CODE_INVALID_PARAMS, f"corpo.ligar: {exc}") from exc
        resposta: dict[str, Any] = {"status": "ok"}
        if pedido.som_no_corpo > 0:
            self._anotar_a_escrita(sessao.mod_id, "haptica", uniq)
            motivo = fonte.desfecho_do_corpo(uniq)
            resposta.update({"corpo": "tocando"} if motivo is None else {
                "corpo": "cedeu", "motivo": motivo})
        if pedido.tipo is not None:
            self._anotar_a_escrita(sessao.mod_id, "vibracao", uniq)
        return resposta

    def _ligar_o_acessivel(self, sessao: _Credencial, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import (
            o_acessivel_e_da,
            o_modo_cala_o_canal,
        )

        if acessivel.PERMISSAO not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, f"falta a permissão {acessivel.PERMISSAO}")
        servico = self._servico_acessivel() if self._servico_acessivel is not None else None
        if servico is None:
            raise RecusaError(CODE_NAO_ESCREVEU, "o motor do Modo acessível não subiu")
        teto = servico.cps_maximo()
        try:
            pedido = acessivel.ler(params, cps_maximo=teto)
        except ValueError as exc:
            raise RecusaError(CODE_INVALID_PARAMS, f"acessivel.ligar: {exc}") from exc
        modo = servico.modo()
        cala = o_modo_cala_o_canal(
            modo, acessivel.CANAL, lambda: True, lambda: o_acessivel_e_da(_origem(sessao)))
        if pedido is None:
            acessivel.ACESSIVEL.soltar(sessao.mod_id, acessivel.SOLTOU_PELO_PEDIDO)
            return {"status": "ok", acessivel.CAMPO_MAO: acessivel.DESLIGADA, "cps_maximo": teto,
                    "atende": not cala, **({"modo": modo} if cala else {})}
        if cala:
            acessivel.ACESSIVEL.soltar(sessao.mod_id, acessivel.SOLTOU_PELO_MODO)
            raise RecusaError(CODE_O_JOGO_ESCREVE, _FRASE_DO_MODO_QUE_CALA.get(
                str(modo), _FRASE_DO_MODO_QUE_CALA["nativo"]),
                {"canal": acessivel.CANAL, "modo": modo}, conta=False)
        outro = acessivel.ACESSIVEL.dono()
        if outro not in (None, sessao.mod_id):
            raise RecusaError(
                CODE_O_JOGO_ESCREVE, "outra extensão já tem o Modo acessível valendo",
                {"canal": acessivel.CANAL, "vence": f"extensao:{outro}"})
        if not servico.abrir(pedido):
            raise RecusaError(CODE_NAO_ESCREVEU, "o mouse e o teclado virtuais não abriram")
        acessivel.ACESSIVEL.pedir(sessao.mod_id, pedido)
        return {"status": "ok", acessivel.CAMPO_MAO: pedido.mao, "cps_maximo": teto,
                **(servico.publicar() or {})}

    def _ligar_o_alto_falante(self, sessao: _Credencial, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import (
            FONTES_DO_ALTO_FALANTE,
            PedidoDoAltoFalante,
        )

        if "escrever:alto_falante" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, "falta a permissão escrever:alto_falante")
        uniq = _uniq_do_pedido(params, "alto_falante.ligar")
        ate_ms, pedida, volume = params.get("ate_ms"), params.get("fonte"), params.get("volume")
        if isinstance(ate_ms, bool) or not isinstance(ate_ms, int):
            raise RecusaError(
                CODE_INVALID_PARAMS, "alto_falante.ligar pede ate_ms em milissegundos")
        if pedida is not None and pedida not in FONTES_DO_ALTO_FALANTE:
            raise RecusaError(CODE_INVALID_PARAMS, "alto_falante.ligar pede a fonte jogo ou tudo")
        if volume is not None and not (_numero(volume) and 0 <= volume <= 1):
            raise RecusaError(CODE_INVALID_PARAMS, "alto_falante.ligar pede o volume de 0 a 1")
        fonte = self._fonte()
        if fonte is None:
            raise RecusaError(CODE_NAO_ESCREVEU, "o tato vivo não subiu")
        modo = fonte.modo_de(uniq)
        if modo is None:
            raise RecusaError(
                CODE_NAO_ESCREVEU, "alto_falante.ligar: nenhum controle tem esse uniq")
        if fonte.cala_pelo_modo(_origem(sessao), "alto_falante", uniq):
            raise RecusaError(CODE_O_JOGO_ESCREVE, _FRASE_DO_MODO_QUE_CALA.get(
                str(modo), _FRASE_DO_MODO_QUE_CALA["nativo"]), {"canal": "som", "modo": modo},
                conta=False)
        pedido = PedidoDoAltoFalante(pedida, None if volume is None else float(volume))
        if (pedida is not None or volume is not None) and fonte.secao_cala(
                _origem(sessao), "alto_falante", uniq):
            raise _recusa_da_secao("alto_falante", uniq)
        try:
            fonte.alto_falante.pedir(_origem(sessao), uniq, pedido, ate_ms)
        except ValueError as exc:
            raise RecusaError(CODE_INVALID_PARAMS, f"alto_falante.ligar: {exc}") from exc
        resposta: dict[str, Any] = {"status": "ok"}
        if pedida is not None or volume is not None:
            motivo = fonte.desfecho_do_alto_falante(uniq)
            if motivo is None:
                self._anotar_a_escrita(sessao.mod_id, "som", uniq)
            resposta.update({"alto_falante": "valendo"} if motivo is None else {
                "alto_falante": "cedeu", "motivo": motivo})
        return resposta

    def _soltar_os_ajustes(self, mod_id: str) -> None:
        acessivel.ACESSIVEL.soltar(mod_id)
        PESO_DA_MIRA.soltar(mod_id)
        PESO_DA_MIRA.religar_de(mod_id)
        ESCALA_DA_VIBRACAO.soltar(mod_id)
        self._escalas = {(d, u) for d, u in self._escalas if d != mod_id}
        if self._acordar_o_vigia is not None:
            self._acordar_o_vigia.set()

    async def _soltar_a_vibracao(self, sessao: _Credencial, uniqs: set[str]) -> None:
        fonte = self._fonte()
        for uniq in sorted(uniqs):
            if fonte is None and self._o_jogo_escreve(uniq, "vibracao"):
                continue
            agora = fonte.relogio() if fonte is not None else 0.0
            if fonte is not None and any(
                    fonte.rival(uniq, "vibracao", lado, "", agora)[1] > 0 for lado in _LADOS):
                continue
            try:
                await self._escritor("rumble.set", {"uniq": uniq, "weak": 0, "strong": 0,
                                                    CAMPO_DA_EXTENSAO: _origem(sessao)})
            except Exception as exc:
                logger.warning("mods_porta_vibracao_nao_soltou", mod=sessao.mod_id,
                               err=type(exc).__name__)

    def jogos_de(self, mod_id: str) -> list[dict[str, Any]]:
        viva = any(
            con.sessao is not None and con.sessao.mod_id == mod_id for con in self._conexoes
        )
        return [dict(j) for j in self._jogos_dos_lancadores.get(mod_id, [])] if viva else []

    def jogo_da_janela(self, classe: str | None) -> str | None:
        from hefesto_dualsense4unix.mods.manifesto import chave_do_jogo

        alvo = (classe or "").strip().casefold()
        if not alvo:
            return None
        vivas = {s.mod_id for con in list(self._conexoes) if (s := con.sessao) is not None}
        for mod_id, jogos in list(self._jogos_dos_lancadores.items()):
            for jogo in jogos if mod_id in vivas else ():
                if str(jogo.get("janela", "")).strip().casefold() == alvo:
                    return chave_do_jogo(mod_id, str(jogo.get("chave", ""))) or None
        return None

    def agora_de(self, mod_id: str) -> dict[str, Any]:
        estado = self.ultimo_estado_de(mod_id)
        saida = estado_vazio_dos_acessorios(mod_id) if estado is None else dict(estado)
        self._janela_ate, jogo = self._relogio() + PRAZO_DA_JANELA_S, self._jogo_aberto()
        if estado is not None:
            saida["ao_vivo"] = self.ao_vivo_de(mod_id)
        return {**saida, "jogo": jogo} if jogo else saida

    def _anotar_a_escrita(self, mod_id: str, canal: str, uniq: str,
                          efeito: str | None = None,
                          valor: Mapping[str, Any] | None = None) -> None:
        porcontrole = self._escritas.setdefault(mod_id, {})
        if uniq not in porcontrole and uniq and sum(
                1 for u in porcontrole if u) >= CONTROLES_DO_AO_VIVO:
            velho = min((u for u in porcontrole if u),
                        key=lambda u: max(porcontrole[u].values(), default=0.0))
            del porcontrole[velho]
            self._efeitos.get(mod_id, {}).pop(velho, None)
            self._valores.get(mod_id, {}).pop(velho, None)
        agora, antes = self._relogio(), porcontrole.get(uniq, {}).get(canal)
        porcontrole.setdefault(uniq, {})[canal] = agora
        nomes = self._efeitos.setdefault(mod_id, {}).setdefault(uniq, {})
        if efeito is None:
            nomes.pop(canal, None)
        else:
            nomes[canal] = efeito
        valores = self._valores.setdefault(mod_id, {}).setdefault(uniq, {})
        if valor is None:
            valores.pop(canal, None)
        else:
            recente = antes is not None and agora - antes <= ACESO_DO_AO_VIVO_S
            valores[canal] = {**(valores.get(canal, {}) if recente else {}), **valor}

    def _esquecer_as_escritas(self, mod_id: str) -> None:
        self._escritas.pop(mod_id, None)
        self._efeitos.pop(mod_id, None)
        self._valores.pop(mod_id, None)

    def _controles_do_ao_vivo(self) -> list[dict[str, Any]]:
        if self._controles is None:
            return []
        try:
            brutos = self._controles()
        except Exception:
            logger.debug("mods_porta_ao_vivo_sem_controles", exc_info=True)
            return []
        return [c for c in brutos if isinstance(c, dict) and isinstance(c.get("uniq"), str)]

    def _ao_vivo_sem_a_calada(self, mod_id: str) -> dict[str, Any]:
        agora = self._relogio()
        porcontrole = self._escritas.get(mod_id) or {}
        controles = self._controles_do_ao_vivo()
        posicao_de = {c["uniq"]: n for n, c in enumerate(controles)}
        escritas: list[dict[str, Any]] = []
        for uniq, canais in porcontrole.items():
            for canal, t in canais.items():
                if agora - t > ACESO_DO_AO_VIVO_S:
                    continue
                efeito = self._efeitos.get(mod_id, {}).get(uniq, {}).get(canal)
                valor = self._valores.get(mod_id, {}).get(uniq, {}).get(canal)
                escritas.append({"canal": canal, "controle": posicao_de.get(uniq),
                                 "ha_ms": max(0, round((agora - t) * 1000)),
                                 **({"todos": True} if not uniq else {}),
                                 **({"efeito": efeito} if efeito else {}),
                                 **({"valor": dict(valor)} if valor else {})})
        escritas.sort(key=lambda e: (e["ha_ms"], e["canal"]))
        return {"controles": [{"jogador": _jogador_do_ao_vivo(c.get("jogador")),
                               "cor": str(c.get("cor") or ""),
                               "nome": como_se_chama(c["uniq"], c.get("cor") or c.get("modelo")),
                               **self._os_apertados_de(c)}
                              for c in controles], "escritas": escritas}

    def ultimo_estado_de(self, mod_id: str) -> dict[str, Any] | None:
        viva = any(
            con.sessao is not None and con.sessao.mod_id == mod_id for con in self._conexoes
        )
        return self._estados_dos_acessorios.get(mod_id) if viva else None

    def parar_tudo(self, mod_id: str) -> bool:
        conexoes_do_mod = [con for con in self._conexoes
                 if con.sessao is not None and con.sessao.mod_id == mod_id]
        if not conexoes_do_mod:
            return False
        self._soltar_os_ajustes(mod_id)
        for con in conexoes_do_mod:
            assert con.sessao is not None
            if "ler:acessorios.gesto" not in con.sessao.permissoes and con.escritor is not None:
                self._avisar(con, con.escritor, EVENTO_DO_PARAR, {"mod": mod_id})
        self.bus.publish(EventTopic.ACESSORIOS_GESTO, {
            "uniq": None, "jogador": None, "gesto": "para", "valor": 0, "mod": mod_id,
        })
        return True

    def _avisar(self, con: _Conexao, writer: asyncio.StreamWriter, nome: str,
                dados: dict[str, Any]) -> None:
        linha = json.dumps({
            "jsonrpc": PROTOCOL_VERSION, "method": "evento",
            "params": {"topico": nome, "nome": nome, "uniq": None, "dados": dados},
        }, ensure_ascii=False).encode()
        tarefa = asyncio.get_running_loop().create_task(self._enviar(con, writer, linha))
        con.tarefas.append(tarefa)
        tarefa.add_done_callback(lambda t: con.tarefas.remove(t) if t in con.tarefas else None)

    def _conexoes_de(self, mod_id: str) -> list[_Conexao]:
        return [con for con in self._conexoes
                if con.sessao is not None and con.sessao.mod_id == mod_id
                and con.escritor is not None]

    def _avisar_a(self, mod_id: str, nome: str, dados: dict[str, Any]) -> bool:
        conexoes_do_mod = self._conexoes_de(mod_id)
        for con in conexoes_do_mod:
            assert con.escritor is not None
            self._avisar(con, con.escritor, nome, dados)
        return bool(conexoes_do_mod)

    def acao(self, mod_id: str, acao: str, *, alvo: str | None = None,
             valor: bool | str | None = None) -> bool:
        dados: dict[str, Any] = {"mod": mod_id, "acao": acao, "alvo": alvo}
        if valor is not None:
            dados["valor"] = valor
        return self._avisar_a(mod_id, EVENTO_DA_ACAO, dados)

    def gesto(self, mod_id: str, *, jogador: int | None, transporte: str | None) -> bool:
        conexoes = [con for con in self._conexoes_de(mod_id)
                    if con.sessao is not None and PERMISSAO_DO_GESTO in con.sessao.permissoes]
        numero = _jogador_do_ao_vivo(jogador)
        dados: dict[str, Any] = {"mod": mod_id,
                                 "jogador": numero if numero is not None and numero >= 1 else None,
                                 "transporte": via_publica(transporte)}
        for con in conexoes:
            assert con.escritor is not None
            self._avisar(con, con.escritor, EVENTO_DO_GESTO, dados)
        return bool(conexoes)

    def barra(self, mod_id: str, barra_id: str, alvo: str, valor: float, *,
              soltou: bool) -> bool:
        if not self._conexoes_de(mod_id):
            return False
        numero: int | float = int(valor) if float(valor).is_integer() else float(valor)
        dados: dict[str, Any] = {"mod": mod_id, "acao": barra_id, "alvo": alvo,
                                 "valor": numero, "soltou": soltou}
        chave = (mod_id, f"{barra_id}:{alvo}")
        if soltou:
            compasso = self._barras.pop(chave, None)
            if compasso is not None:
                compasso.cancelar()
            return self._avisar_a(mod_id, EVENTO_DA_ACAO, dados)
        compasso = self._barras.setdefault(chave, _Compasso())
        compasso.pendente = dados
        if compasso.relogio is None:
            compasso.relogio = asyncio.get_running_loop().call_later(
                1.0 / LIVRE_POR_SEGUNDO, self._fim_do_compasso, chave, self._barras,
                EVENTO_DA_ACAO)
        return True

    async def acao_com_resposta(self, mod_id: str, acao: str, *, alvo: str | None = None,
                                valor: bool | str | None = None) -> dict[str, Any]:
        if not self._conexoes_de(mod_id):
            return {"enviada": False, "respondeu": False, "resposta": None}
        dados: dict[str, Any] = {"mod": mod_id, "acao": acao, "alvo": alvo}
        if valor is not None:
            dados["valor"] = valor
        respondeu, resposta = await self._esperar_a_resposta(mod_id, EVENTO_DA_ACAO, dados, "a")
        return {"enviada": True, "respondeu": respondeu, "resposta": resposta}

    async def _esperar_a_resposta(self, mod_id: str, evento: str, dados: dict[str, Any],
                                  prefixo: str) -> tuple[bool, Any]:
        self._serie_da_mensagem += 1
        ident = f"{prefixo}{self._serie_da_mensagem}"
        espera: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._esperas[ident] = (mod_id, espera)
        try:
            self._avisar_a(mod_id, evento, {**dados, "id": ident})
            try:
                return True, await no_prazo(espera, PRAZO_DA_RESPOSTA_S)
            except asyncio.TimeoutError:
                return False, None
        finally:
            self._esperas.pop(ident, None)

    def livre(self, mod_id: str, opcao_id: str, valor: float, *, soltou: bool,
              modo: str | None = None) -> bool:
        if not self._conexoes_de(mod_id):
            return False
        dados: dict[str, Any] = {"mod": mod_id, "id": opcao_id,
                                 "valor": round(min(1.0, max(0.0, valor)), 3), "soltou": soltou}
        if modo is not None:
            dados["modo"] = modo
        chave = (mod_id, opcao_id)
        compasso = self._livres.setdefault(chave, _Compasso())
        if soltou:
            compasso.cancelar()
            self._livres.pop(chave, None)
            return self._avisar_a(mod_id, EVENTO_DO_LIVRE, dados)
        compasso.pendente = dados
        if compasso.relogio is None:
            compasso.relogio = asyncio.get_running_loop().call_later(
                1.0 / LIVRE_POR_SEGUNDO, self._fim_do_compasso, chave)
        return True

    def _fim_do_compasso(self, chave: tuple[str, str],
                         compassos: dict[tuple[str, str], _Compasso] | None = None,
                         evento: str = EVENTO_DO_LIVRE) -> None:
        compasso = (self._livres if compassos is None else compassos).get(chave)
        if compasso is None:
            return
        dados, compasso.pendente, compasso.relogio = compasso.pendente, None, None
        if dados is not None:
            self._avisar_a(chave[0], evento, dados)

    def opcao_viva(self, mod_id: str, opcao_id: str, valor: float) -> bool:
        if not self._conexoes_de(mod_id):
            return False
        if self.ao_mexer_na_opcao is not None:
            self.ao_mexer_na_opcao(mod_id)
        chave = (mod_id, opcao_id)
        compasso = self._opcoes_vivas.setdefault(chave, _Compasso())
        compasso.pendente = {"mod": mod_id, "id": opcao_id, "valor": valor}
        if compasso.relogio is None:
            compasso.relogio = asyncio.get_running_loop().call_later(
                1.0 / LIVRE_POR_SEGUNDO, self._fim_do_compasso, chave, self._opcoes_vivas,
                EVENTO_DA_OPCAO)
        return True

    async def mensagem(self, mod_id: str, dados: Any) -> dict[str, Any]:
        if _tamanho_da_mensagem(dados) > TETO_DA_MENSAGEM:
            raise RecusaError(CODE_INVALID_PARAMS, "a mensagem da página passa de 64 KB")
        if not self._conexoes_de(mod_id):
            return {"enviada": False, "respondeu": False, "resposta": None}
        agora = self._relogio()
        janela = self._mensagens.setdefault(mod_id, deque())
        while janela and agora - janela[0] >= 1.0:
            janela.popleft()
        if len(janela) >= MENSAGENS_POR_SEGUNDO:
            raise RecusaError(
                CODE_INVALID_PARAMS,
                f"a página manda até {MENSAGENS_POR_SEGUNDO} mensagens por segundo")
        janela.append(agora)
        respondeu, resposta = await self._esperar_a_resposta(
            mod_id, EVENTO_DA_MENSAGEM, {"mod": mod_id, "dados": dados}, "m")
        return {"enviada": True, "respondeu": respondeu, "resposta": resposta}

    def _responder(self, mod_id: str, params: dict[str, Any]) -> dict[str, Any]:
        para = params.get("para")
        achada = self._esperas.get(para) if isinstance(para, str) else None
        if achada is None or achada[0] != mod_id or achada[1].done():
            raise RecusaError(CODE_INVALID_PARAMS,
                              "extensao.resposta pede o id de uma mensagem desta extensão")
        dados = params.get("dados")
        if _tamanho_da_mensagem(dados) > TETO_DA_MENSAGEM:
            raise RecusaError(CODE_INVALID_PARAMS, "a resposta à página passa de 64 KB")
        achada[1].set_result(dados)
        return {"entregue": True}

    def le_os_botoes(self) -> bool:
        return any(con.filas_dos_botoes for con in self._conexoes)

    def botoes_do_tique(
        self,
        apertados: dict[str | None, frozenset[str]],
        jogador_de: Callable[[str | None], int | None],
    ) -> None:
        filas = [f for con in self._conexoes for f in con.filas_dos_botoes]
        antes, self._botoes_antes = self._botoes_antes, dict(apertados) if filas else None
        if not filas or antes is None:
            return
        for uniq in dict.fromkeys([*antes, *apertados]):
            agora, de_antes = apertados.get(uniq, frozenset()), antes.get(uniq, frozenset())
            descidos, subidos = sorted(agora - de_antes), sorted(de_antes - agora)
            if not descidos and not subidos:
                continue
            jogador = jogador_de(uniq)
            for apertado, botoes in ((True, descidos), (False, subidos)):
                for botao in botoes:
                    carga = {"button": botao, "botao": botao, "pressed": apertado,
                             "uniq": uniq, "jogador": jogador}
                    for fila in filas:
                        fila.por(carga)

    def le_as_entradas(self) -> bool:
        return any(con.filas_das_entradas for con in self._conexoes)

    def pede_os_dedos(self) -> bool:
        return any(con.quer_os_dedos and con.filas_das_entradas for con in self._conexoes)

    def entradas_do_tique(self, leituras: dict[str | None, dict[str, Any]]) -> None:
        filas = [f for con in self._conexoes for f in con.filas_das_entradas]
        if not filas:
            self._entradas_enviadas = {}
            return
        agora = self._relogio()
        intervalo = 1.0 / ENTRADAS_POR_SEGUNDO
        for uniq in dict.fromkeys([*self._entradas_enviadas, *leituras]):
            leitura = leituras.get(uniq)
            antes = self._entradas_enviadas.get(uniq)
            if leitura is None:
                self._repouso_de(uniq)
                continue
            valores: _Valores = leitura["valores"]
            base = antes[0] if antes is not None else REPOUSO_DAS_ENTRADAS
            if not _mudou(base, valores):
                continue
            if antes is not None and agora - antes[1] < intervalo:
                continue
            jogador, via = leitura.get("jogador"), leitura.get("transporte")
            self._entradas_enviadas[uniq] = (valores, agora, jogador, via)
            carga = _carga_das_entradas(uniq, jogador, via, valores)
            for fila in filas:
                _por_na_fila(fila, carga)

    def _repouso_de(self, uniq: str | None) -> None:
        antes = self._entradas_enviadas.pop(uniq, None)
        if antes is None or antes[0] == REPOUSO_DAS_ENTRADAS:
            return
        carga = _carga_das_entradas(uniq, antes[2], antes[3], REPOUSO_DAS_ENTRADAS)
        for fila in (f for con in self._conexoes for f in con.filas_das_entradas):
            _por_na_fila(fila, carga)

    async def _repousar_quem_sai(self, saidas: asyncio.Queue[Any]) -> None:
        while True:
            carga = await saidas.get()
            uniq = carga.get("uniq") if isinstance(carga, dict) else None
            self._repouso_de(uniq if isinstance(uniq, str) and uniq else None)

    def le_a_luz(self) -> bool:
        return any(con.filas_da_luz for con in self._conexoes)

    def hora_de_ler_a_luz(self) -> bool:
        if not self.le_a_luz():
            return False
        agora = self._relogio()
        if self._luz_lida_em is not None and agora - self._luz_lida_em < LEITURA_DA_LUZ_S:
            return False
        self._luz_lida_em = agora
        return True

    def _assinar_a_luz(self, con: _Conexao, feito: _Assinatura) -> asyncio.Queue[Any]:
        if not self.le_a_luz():
            self._luz_de_agora, self._luz_enviada, self._luz_lida_em = {}, {}, None
        fila: asyncio.Queue[Any] = asyncio.Queue(maxsize=DEFAULT_QUEUE_MAXSIZE)
        con.filas_da_luz.append(fila)
        feito.filas.append(fila)
        for uniq, (jogador, rgb) in self._luz_de_agora.items():
            _por_na_fila(fila, {"uniq": uniq, "jogador": jogador, "rgb": list(rgb)})
        return fila

    def luz_do_tique(self, leituras: dict[str, tuple[Any, tuple[int, int, int] | None]]) -> None:
        filas = [f for con in self._conexoes for f in con.filas_da_luz]
        conhecidas: dict[str, tuple[Any, tuple[int, int, int]]] = {}
        for uniq, (jogador, cor) in leituras.items():
            if cor is not None:
                conhecidas[uniq] = (jogador, cor)
        self._luz_de_agora = dict(conhecidas)
        self._luz_enviada = {u: e for u, e in self._luz_enviada.items() if u in conhecidas}
        agora = self._relogio()
        for uniq, (jogador, rgb) in conhecidas.items():
            antes = self._luz_enviada.get(uniq)
            if antes is not None and (antes[0] == rgb or agora - antes[1] < 1.0 / LUZ_POR_SEGUNDO):
                continue
            self._luz_enviada[uniq] = (rgb, agora)
            for fila in filas:
                _por_na_fila(fila, {"uniq": uniq, "jogador": jogador, "rgb": list(rgb)})

    def le_o_movimento(self) -> bool:
        return any(con.filas_do_movimento for con in self._conexoes)

    def _assinar_o_movimento(self, con: _Conexao, feito: _Assinatura) -> asyncio.Queue[Any]:
        assert con.sessao is not None
        self._movimento_enviado = {
            uniq: (None, quando, jogador, via)
            for uniq, (_valores, quando, jogador, via) in self._movimento_enviado.items()
        } if self.le_o_movimento() else {}
        fila: asyncio.Queue[Any] = asyncio.Queue(maxsize=DEFAULT_QUEUE_MAXSIZE)
        con.filas_do_movimento.append(fila)
        feito.filas.append(fila)
        saidas = self.bus.subscribe(EventTopic.CONTROLLER_DISCONNECTED)
        con.no_barramento(feito, EventTopic.CONTROLLER_DISCONNECTED, saidas)
        con.tarefa(feito, self._repousar_o_movimento_de_quem_sai(saidas),
                   f"mods-{con.sessao.mod_id}-movimento-quedas")
        return fila

    def movimento_do_tique(self, leituras: dict[str | None, dict[str, Any]]) -> None:
        filas = [f for con in self._conexoes for f in con.filas_do_movimento]
        if not filas:
            self._movimento_enviado = {}
            return
        agora = self._relogio()
        intervalo = 1.0 / MOVIMENTO_POR_SEGUNDO
        for uniq in dict.fromkeys([*self._movimento_enviado, *leituras]):
            leitura = leituras.get(uniq)
            antes = self._movimento_enviado.get(uniq)
            if leitura is None:
                self._repouso_do_movimento(uniq)
                continue
            valores: _Movimento = leitura["valores"]
            base = antes[0] if antes is not None else None
            if not _o_movimento_mudou(base, valores):
                continue
            if antes is not None and agora - antes[1] < intervalo:
                continue
            jogador, via = leitura.get("jogador"), leitura.get("transporte")
            self._movimento_enviado[uniq] = (valores, agora, jogador, via)
            carga = _carga_do_movimento(uniq, jogador, via, valores)
            for fila in filas:
                _por_na_fila(fila, carga)

    def _repouso_do_movimento(self, uniq: str | None) -> None:
        antes = self._movimento_enviado.pop(uniq, None)
        if antes is None or antes[0] == REPOUSO_DO_MOVIMENTO:
            return
        carga = _carga_do_movimento(uniq, antes[2], antes[3], REPOUSO_DO_MOVIMENTO)
        for fila in (f for con in self._conexoes for f in con.filas_do_movimento):
            _por_na_fila(fila, carga)

    async def _repousar_o_movimento_de_quem_sai(self, saidas: asyncio.Queue[Any]) -> None:
        while True:
            carga = await saidas.get()
            uniq = carga.get("uniq") if isinstance(carga, dict) else None
            self._repouso_do_movimento(uniq if isinstance(uniq, str) and uniq else None)

    def _pulsar_de_fato(self, uniq: str, pedido: dict[str, Any]) -> dict[str, Any]:
        if self._pulsador is None:
            raise RuntimeError("o motor da luz não subiu")
        return self._pulsador(uniq, pedido)

    def _pulsar(self, sessao: _Credencial, params: dict[str, Any]) -> dict[str, Any]:
        if "pedir:luz.pulso" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, "falta a permissão pedir:luz.pulso")
        uniq = _uniq_do_pedido(params, "luz.pulso")
        pedido = _pedido_do_pulso(params)
        if not pedido.get("parar") and self._o_jogo_escreve(uniq, "luz"):
            raise RecusaError(
                CODE_O_JOGO_ESCREVE, "o jogo está escrevendo a luz deste controle"
            )
        fonte = self._fonte()
        if not pedido.get("parar"):
            if fonte is None:
                raise _recusa_sem_o_tato_vivo()
            if fonte.secao_cala(_origem(sessao), "luz.pulso", uniq):
                raise _recusa_da_secao("luz.pulso", uniq)
        if self._pulsador is None:
            raise RecusaError(CODE_NAO_ESCREVEU, "não escreveu: o motor da luz não subiu")
        try:
            resposta = self._pulsador(uniq, pedido)
            if fonte is not None:
                fonte.pulsos.pop(uniq, None)
                if not pedido.get("parar") and resposta.get("aplicado"):
                    fonte.pulsos[uniq] = (
                        _origem(sessao), lambda: self._pulsar_de_fato(uniq, {"parar": True}))
            return resposta
        except Exception as exc:
            logger.warning("mods_porta_pulso_falhou", err=str(exc))
            raise RecusaError(CODE_NAO_ESCREVEU, f"não escreveu: {type(exc).__name__}") from exc

    async def _encaminhar(
        self,
        con: _Conexao,
        writer: asyncio.StreamWriter,
        publico: str,
        topico: str,
        fila: asyncio.Queue[Any],
    ) -> None:
        while True:
            carga = await fila.get()
            if (
                topico in TOPICOS_DE_PUBLICACAO.values()
                and isinstance(carga, dict)
                and con.sessao is not None
                and carga.get("origem") == con.sessao.mod_id
            ):
                continue
            if (
                topico == EventTopic.ACESSORIOS_GESTO
                and isinstance(carga, dict)
                and con.sessao is not None
                and carga.get("mod") not in (None, con.sessao.mod_id)
            ):
                continue
            uniq = carga.get("uniq") if isinstance(carga, dict) else None
            if (not isinstance(uniq, str) or not uniq) and publico != TOPICO_DA_BATERIA:
                uniq = self._uniq_do_posto()
            nome = topico
            if publico == TOPICO_DOS_BOTOES:
                nome = EventTopic.BUTTON_DOWN if carga["pressed"] else EventTopic.BUTTON_UP
            evento = {
                "jsonrpc": PROTOCOL_VERSION,
                "method": "evento",
                "params": {
                    "topico": publico,
                    "nome": nome,
                    "uniq": uniq,
                    "dados": _jsonavel(carga),
                },
            }
            await self._enviar(con, writer, json.dumps(evento, ensure_ascii=False).encode())

    def _fonte(self) -> Any:
        return self._arbitro() if self._arbitro is not None else None

    async def _ler_a_memoria(self, fila: asyncio.Queue[Any], pedido: dict[str, Any]) -> None:
        passo = 1.0 / max(float(e.get("hz", 30)) for e in pedido["entradas"])
        identidades = self.bus.subscribe(EventTopic.JOGO_IDENTIDADE)
        with contextlib.suppress(asyncio.QueueEmpty):
            identidades.get_nowait()
        recuo = ESPERA_DO_LEITOR_S
        try:
            while True:
                if self._jogo_aberto() is None:
                    await identidades.get()
                    continue
                if await self._ler_do_leitor(fila, pedido, passo):
                    recuo = ESPERA_DO_LEITOR_S
                with contextlib.suppress(asyncio.TimeoutError):
                    await no_prazo(identidades.get(), recuo)
                recuo = min(recuo * 2, TETO_DA_ESPERA_DO_LEITOR_S)
        finally:
            self.bus.unsubscribe(EventTopic.JOGO_IDENTIDADE, identidades)

    @staticmethod
    async def _ler_do_leitor(fila: asyncio.Queue[Any], pedido: dict[str, Any],
                             passo: float) -> bool:
        chegou = False
        try:
            reader, writer = await asyncio.open_unix_connection(str(caminho_do_soquete()))
        except OSError:
            return False
        try:
            while True:
                resposta = await _perguntar(reader, writer, {"verbo": "ler", **pedido})
                valores = resposta.get("valores")
                if isinstance(valores, dict) and len(valores) > 1:
                    _por_na_fila(fila, valores)
                    chegou = True
                elif "recusa" in resposta:
                    return chegou
                await asyncio.sleep(passo)
        except (OSError, ValueError, asyncio.IncompleteReadError, asyncio.TimeoutError):
            return chegou
        finally:
            writer.close()

    async def _varrer(self, sessao: _Credencial, metodo: str,
                      params: dict[str, Any]) -> dict[str, Any]:
        if f"ler:{TOPICO_DA_MEMORIA}" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, f"falta a permissão ler:{TOPICO_DA_MEMORIA}")
        pedido: dict[str, Any] = {
            k: params[k] for k in ("tipo", "valor", "token", "comparacao", "modulo")
            if k in params}
        try:
            reader, writer = await asyncio.open_unix_connection(str(caminho_do_soquete()))
        except OSError as exc:
            raise RecusaError(CODE_NAO_ESCREVEU, "nenhum jogo aberto com a chave Memória") from exc
        try:
            resposta = await _perguntar(reader, writer, {"verbo": _DA_MEMORIA[metodo], **pedido})
        except (OSError, ValueError, asyncio.IncompleteReadError, asyncio.TimeoutError) as exc:
            raise RecusaError(CODE_NAO_ESCREVEU, "o leitor do jogo não respondeu") from exc
        finally:
            writer.close()
        if "recusa" in resposta:
            raise RecusaError(CODE_NAO_ESCREVEU, str(resposta["recusa"]))
        return resposta

    async def _escrever(
        self, sessao: _Credencial, metodo: str, params: dict[str, Any]
    ) -> Any:
        canal, metodo_do_servico, traduzir = _ESCRITAS[metodo]
        if f"escrever:{canal}" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, f"falta a permissão escrever:{canal}")
        uniq = _uniq_do_pedido(params, metodo)
        pedido = traduzir(params, uniq)
        if canal == "vibracao":
            pedido = {**pedido, CAMPO_DA_EXTENSAO: _origem(sessao)}
        fonte = self._fonte()
        if fonte is None:
            raise _recusa_sem_o_tato_vivo()
        vagas = _vagas_do_pedido(canal, params)
        soltar_a_camada = self._soltar_a_camada_da_extensao(canal, uniq, params)
        if soltar_a_camada is not None:
            from hefesto_dualsense4unix.daemon.ipc_handlers import CAMADA_DA_EXTENSAO

            pedido = {**pedido, "camada": CAMADA_DA_EXTENSAO}
        veredito = fonte.pedir(
            _origem(sessao), canal, uniq, vagas, fonte.relogio(),
            ate_s=_prazo_do_pedido(params, metodo),
            reescrever=lambda: self._reescrever(metodo, metodo_do_servico, pedido),
            ao_vencer=None if soltar_a_camada is None else (
                lambda: self._reescrever(metodo, metodo_do_servico, soltar_a_camada)),
        )
        if not veredito.vale:
            raise _recusa_do_veredito(veredito, canal, uniq)
        if veredito.coberto:
            return {"status": "coberto", "vence": veredito.vence}
        if veredito.motivo == "solto" and any(f > 0 for f in veredito.fortes.values()):
            return {"status": "solto"}
        if veredito.motivo == "solto" and soltar_a_camada is not None:
            return await self._levar(metodo, metodo_do_servico, soltar_a_camada)
        if canal == "vibracao":
            pedido = {**pedido, "weak": round(veredito.fortes["direito"] * 255),
                      "strong": round(veredito.fortes["esquerdo"] * 255)}
        resposta = await self._levar(metodo, metodo_do_servico, pedido)
        self._anotar_a_escrita(sessao.mod_id, canal, uniq, _efeito_do_pedido(params),
                               _valor_da_escrita(canal, params, {
                                   **vagas, **veredito.fortes} if canal == "vibracao" else vagas))
        if soltar_a_camada is not None and isinstance(resposta, dict):
            return {**resposta, "devolve": True}
        return resposta

    async def _levar(self, metodo: str, metodo_do_servico: str, pedido: dict[str, Any]) -> Any:
        try:
            return await self._escritor(metodo_do_servico, pedido)
        except ValueError as exc:
            raise RecusaError(CODE_INVALID_PARAMS, str(exc)) from exc
        except Exception as exc:
            logger.warning("mods_porta_escrita_falhou", metodo=metodo, err=str(exc))
            raise RecusaError(CODE_NAO_ESCREVEU, f"não escreveu: {type(exc).__name__}") from exc

    @staticmethod
    def _soltar_a_camada_da_extensao(
        canal: str, uniq: str, params: dict[str, Any],
    ) -> dict[str, Any] | None:
        from hefesto_dualsense4unix.daemon.ipc_handlers import CAMADA_DA_EXTENSAO

        if canal == "luz":
            return {"uniq": uniq, "camada": CAMADA_DA_EXTENSAO, "soltar": True}
        if canal == "gatilho":
            return {"uniq": uniq, "camada": CAMADA_DA_EXTENSAO, "soltar": True,
                    "side": _pedido_do_gatilho(params, uniq)["side"]}
        return None

    def _reescrever(self, metodo: str, metodo_do_servico: str, pedido: dict[str, Any]) -> None:
        try:
            laco = asyncio.get_running_loop()
        except RuntimeError:
            logger.warning("mods_porta_reescrita_sem_laco", metodo=metodo)
            return
        tarefa = laco.create_task(self._levar(metodo, metodo_do_servico, pedido))
        tarefa.add_done_callback(_sem_recusa_solta)

    async def _de_fora(self, sessao: _Credencial, metodo: str, params: dict[str, Any]) -> Any:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import padrao_de

        canal = _DE_FORA[metodo]
        if f"escrever:{canal}" not in sessao.permissoes:
            raise RecusaError(CODE_SEM_PERMISSAO, f"falta a permissão escrever:{canal}")
        fonte = self._fonte()
        if fonte is None:
            raise RecusaError(CODE_NAO_ESCREVEU, "o tato vivo não subiu")
        origem = _origem(sessao)
        try:
            if metodo == "haptica.registrar":
                fonte.registrar(origem, _ident(params, metodo), padrao_de(params))
                return {"status": "ok"}
            if metodo == "som.registrar":
                fonte.registrar_som(origem, _ident(params, metodo), padrao_de(params))
                return {"status": "ok"}
            uniq = _uniq_do_pedido(params, metodo)
            agora = fonte.relogio()
            if metodo == "haptica.tocar":
                veredito = self._tocar_a_haptica(fonte, origem, uniq, params, agora)
            elif metodo == "som.tocar":
                veredito = self._tocar_o_som(fonte, origem, uniq, params, agora)
            else:
                acender = (self._acender_a_luz_do_mic if metodo == "luz_do_mic.set"
                           else self._acender_os_leds)
                resposta_das_luzes = await acender(fonte, origem, uniq, params, agora)
                if resposta_das_luzes.get("status") == "ok":
                    self._anotar_a_escrita(sessao.mod_id, canal, uniq, _efeito_do_pedido(params),
                                           _valor_da_escrita(canal, params, {}))
                return resposta_das_luzes
        except ValueError as exc:
            raise RecusaError(CODE_INVALID_PARAMS, f"{metodo}: {exc}") from exc
        if not veredito.vale:
            raise _recusa_do_veredito(veredito, canal, uniq)
        if not veredito.coberto:
            self._anotar_a_escrita(sessao.mod_id, canal, uniq, _efeito_do_pedido(params),
                                   _valor_da_escrita(canal, params, {}))
        resposta: dict[str, Any] = {"status": "coberto" if veredito.coberto else "ok"}
        if metodo == "haptica.tocar":
            toque = fonte.toques.get((uniq, params.get("lado")))
            resposta["pelo_motor"] = bool(toque is not None and toque.pelo_motor)
        return resposta

    @staticmethod
    def _tocar_a_haptica(
        fonte: Any, origem: str, uniq: str, params: dict[str, Any], agora: float,
    ) -> Any:
        lado = params.get("lado")
        if lado not in _LADOS:
            raise ValueError("pede o lado esquerdo ou direito")
        forca: Any = params.get("forca")
        bpm: Any = params.get("bpm")
        if not _numero(forca) or not 0 <= forca <= 1:
            raise ValueError("pede a força de 0 a 1")
        if bpm is not None and (not _numero(bpm) or not 20 <= bpm <= 240):
            raise ValueError("pede o bpm de 20 a 240")
        return fonte.tocar(origem, uniq, str(lado), _ident(params, "haptica.tocar"), float(forca),
                           None if bpm is None else float(bpm), agora,
                           _prazo_do_pedido(params, "haptica.tocar"))

    @staticmethod
    def _tocar_o_som(
        fonte: Any, origem: str, uniq: str, params: dict[str, Any], agora: float,
    ) -> Any:
        som, volume, t = params.get("som"), params.get("volume", 1.0), params.get("t")
        if not isinstance(som, str) or not som:
            raise ValueError("pede o som pelo id, ou recorte")
        if not _numero(volume) or not 0 <= volume <= 1:
            raise ValueError("pede o volume de 0 a 1")
        if t is not None and not _numero(t):
            raise ValueError("pede o t do jogo.som")
        dura_s: Any = params.get("dura_s")
        if dura_s is not None and (not _numero(dura_s) or not 0.05 <= dura_s <= 5):
            raise ValueError("pede o dura_s de 0,05 a 5")
        return fonte.som(origem, uniq, som, float(volume), agora,
                         None if t is None else float(t),
                         dura_s=None if dura_s is None else float(dura_s))

    async def _acender_os_leds(
        self, fonte: Any, origem: str, uniq: str, params: dict[str, Any], agora: float,
    ) -> Any:
        bits = _bits_da_mascara(params)
        anteriores = self._luzes_do_numero(uniq)
        veredito = fonte.pedir(
            origem, "leds", uniq, {"centro": sum(bits) / 5.0}, agora,
            ate_s=_prazo_do_pedido(params, "leds.set"),
            ao_vencer=lambda: self._reescrever(
                "leds.set", "led.player_set", {"uniq": uniq, "bits": anteriores}),
        )
        if not veredito.vale:
            raise _recusa_do_veredito(veredito, "leds", uniq)
        if veredito.coberto:
            return {"status": "coberto", "vence": veredito.vence}
        await self._levar("leds.set", "led.player_set", {"uniq": uniq, "bits": bits})
        return {"status": "ok"}

    async def _acender_a_luz_do_mic(
        self, fonte: Any, origem: str, uniq: str, params: dict[str, Any], agora: float,
    ) -> Any:
        aceso = params.get("aceso")
        if aceso is not None and not isinstance(aceso, bool):
            raise RecusaError(CODE_INVALID_PARAMS,
                              "luz_do_mic.set pede aceso true, false ou null.")
        devolver = {"uniq": uniq, "aceso": None, "de_fora": True}
        veredito = fonte.pedir(
            origem, "luz_do_mic", uniq, {"centro": 0.0 if aceso is None else 1.0}, agora,
            ate_s=_prazo_do_pedido(params, "luz_do_mic.set"),
            ao_vencer=lambda: self._reescrever("luz_do_mic.set", "mic.led.set", devolver),
        )
        if not veredito.vale:
            raise _recusa_do_veredito(veredito, "luz_do_mic", uniq)
        if veredito.coberto:
            return {"status": "coberto", "vence": veredito.vence}
        resposta = await self._levar("luz_do_mic.set", "mic.led.set",
                                     {**devolver, "aceso": aceso})
        if isinstance(resposta, dict) and resposta.get("status") == "microfone_aberto":
            raise RecusaError(
                CODE_O_JOGO_ESCREVE,
                "o microfone deste controle está aberto: a luz dele não se apaga",
                {"vence": "microfone", "canal": "luz_do_mic"})
        return {"status": "ok"}

    def _luzes_do_numero(self, uniq: str) -> list[bool]:
        escritor = self._escritor
        lidas = escritor.luzes_do_numero(uniq) if isinstance(escritor, EscritorDoServico) else None
        if isinstance(lidas, (list, tuple)) and len(lidas) == 5:
            return [bool(b) for b in lidas]
        return [False] * 5

    _janela_ate: float = float("-inf")
    _apertados: dict[str | None, frozenset[str]] | None = None

    _caladas: dict[str, str] | None = None
    _portas_caladas: dict[tuple[str, str, str], tuple[str, str]] | None = None

    def _controles_do_diario(self) -> dict[str, str]:
        try:
            if self._controles is not None:
                brutos = list(self._controles())
            else:
                posto = self._uniq_do_posto()
                brutos = [{"uniq": posto}] if posto else []
        except Exception:
            return {}
        return {chave_de_sensor(c["uniq"]): str(c.get("cor") or "") for c in brutos
                if isinstance(c, dict) and isinstance(c.get("uniq"), str)
                and chave_de_sensor(c["uniq"])}

    def _uniq_da_porta_calada(self, params: dict[str, Any], mesa: dict[str, str]) -> str:
        bruto = params.get("uniq")
        if not isinstance(bruto, str) or not bruto.strip():
            return ""
        chave = chave_de_sensor(bruto)
        return chave if chave in mesa else UNIQ_FORA_DA_MESA

    def _dizer_a_porta_calada(self, chave: tuple[str, str, str], motivo: str, estado: str,
                              mesa: dict[str, str]) -> None:
        mod_id, uniq, canal = chave
        logger.info("mods_porta_calada", mod=mod_id, cor=mesa.get(uniq) or "?",
                    canal=canal, motivo=motivo, estado=estado)

    def _anotar_a_porta_calada(self, mod_id: str, recusa: RecusaError, metodo: str,
                               params: dict[str, Any]) -> None:
        motivo = _motivo_da_porta_calada(recusa)
        if motivo is None or metodo not in _ATENDIDOS:
            return
        dados = recusa.dados if isinstance(recusa.dados, dict) else {}
        canal = _canal_da_porta_calada(dados, metodo)
        if self._portas_caladas is None:
            self._portas_caladas = {}
        caladas = self._portas_caladas
        bruto = params.get("uniq")
        chave = (mod_id, chave_de_sensor(bruto) if isinstance(bruto, str) else "", canal)
        mesa: dict[str, str] | None = None
        if chave not in caladas:
            mesa = self._controles_do_diario()
            chave = (mod_id, self._uniq_da_porta_calada(params, mesa), canal)
        antes = caladas.get(chave)
        if antes is not None and antes[0] == motivo:
            return
        if antes is None and sum(1 for c in caladas if c[0] == mod_id) >= (
                PORTAS_CALADAS_POR_EXTENSAO):
            return
        caladas[chave] = (motivo, metodo)
        self._dizer_a_porta_calada(chave, motivo, "começou" if antes is None else "mudou",
                                   self._controles_do_diario() if mesa is None else mesa)

    def _abrir_a_porta_calada(self, mod_id: str, metodo: str | None,
                              params: dict[str, Any] | None) -> None:
        caladas = self._portas_caladas
        if not caladas:
            return
        bruto = (params or {}).get("uniq")
        uniq = chave_de_sensor(bruto) if isinstance(bruto, str) else ""
        abertas = [chave for chave, (_m, de) in caladas.items() if chave[0] == mod_id
                   and (metodo is None or (de == metodo and chave[1] == uniq))]
        if not abertas:
            return
        mesa = self._controles_do_diario()
        for chave in abertas:
            self._dizer_a_porta_calada(chave, caladas.pop(chave)[0], "acabou", mesa)

    def ao_vivo_de(self, mod_id: str) -> dict[str, Any]:
        return {**self._ao_vivo_sem_a_calada(mod_id),
                **self._calada_de(mod_id, self._controles_do_ao_vivo())}

    def _anotar_a_recusa(self, mod_id: str, recusa: RecusaError) -> None:
        self._contar_a_recusa(mod_id, recusa)
        modo = recusa.dados.get("modo") if isinstance(recusa.dados, dict) else None
        if recusa.codigo == CODE_O_JOGO_ESCREVE and isinstance(modo, str) and modo:
            self._caladas = {**(self._caladas or {}), mod_id: modo}

    def _calada_de(self, mod_id: str, controles: list[dict[str, Any]]) -> dict[str, str]:
        if mod_id not in (self._caladas or {}):
            return {}
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import o_modo_cala_a_extensao

        fonte = self._fonte()
        modos = [fonte.modo_de(c["uniq"]) if fonte is not None and c.get("uniq") else None
                 for c in controles]
        if modos and all(o_modo_cala_a_extensao(m) for m in modos):
            return {"calada": str(modos[0])}
        self._caladas = {k: v for k, v in (self._caladas or {}).items() if k != mod_id}
        return {}

    def a_janela_le_os_botoes(self) -> bool:
        return self._relogio() < self._janela_ate

    def juntar_os_apertados(self, apertados: Mapping[str | None, frozenset[str]]) -> None:
        if not self.a_janela_le_os_botoes():
            self._apertados = None
            return
        juntos = dict(self._apertados or {})
        for uniq, botoes in apertados.items():
            juntos[uniq] = juntos.get(uniq, frozenset()) | botoes
        self._apertados = juntos

    def _os_apertados_de(self, controle: dict[str, Any]) -> dict[str, list[str]]:
        juntos = self._apertados or {}
        uniq = controle.get("uniq")
        if uniq in juntos:
            self._apertados = {u: b for u, b in juntos.items() if u != uniq}
        return _os_apertados(juntos.get(uniq))


_Atender = Callable[
    ["Porta", _Conexao, _Credencial, asyncio.StreamWriter, str, dict[str, Any]], Any]

_ATENDIDOS: dict[str, _Atender] = {
    "eventos.assinar": lambda p, con, s, w, m, a: p._assinar(con, w, a),
    "eventos.desassinar": lambda p, con, s, w, m, a: p._desassinar(con, a),
    "eventos.publicar": lambda p, con, s, w, m, a: p._publicar(con, a),
    "tela.ver": lambda p, con, s, w, m, a: p._ver_a_tela(con, m, a),
    "tela.parar": lambda p, con, s, w, m, a: p._ver_a_tela(con, m, a),
    "acessorios.estado": lambda p, con, s, w, m, a: p._estado_dos_acessorios(con, a),
    "luz.pulso": lambda p, con, s, w, m, a: p._pulsar(s, a),
    "lancador.jogos": lambda p, con, s, w, m, a: p._jogos_do_lancador(s, a),
    "lancador.abrir": lambda p, con, s, w, m, a: p._abrir_do_lancador(s, a),
    "chave.ligar": lambda p, con, s, w, m, a: p._ligar_a_chave_de(s),
    "controles.lista": lambda p, con, s, w, m, a: asyncio.to_thread(p._lista_dos_controles, s),
    "arte.controle": lambda p, con, s, w, m, a: asyncio.to_thread(arte_do_controle, s, a),
    "mira.peso": lambda p, con, s, w, m, a: p._pesar_a_mira(s, a),
    "mira.ligada": lambda p, con, s, w, m, a: p._ligar_a_mira(s, a),
    "vibracao.escala": lambda p, con, s, w, m, a: p._escalar_a_vibracao(s, a),
    "corpo.ligar": lambda p, con, s, w, m, a: p._ligar_o_corpo(s, a),
    "acessivel.ligar": lambda p, con, s, w, m, a: p._ligar_o_acessivel(s, a),
    "alto_falante.ligar": lambda p, con, s, w, m, a: p._ligar_o_alto_falante(s, a),
    "extensao.resposta": lambda p, con, s, w, m, a: p._responder(s.mod_id, a),
    **dict.fromkeys(_DA_MEMORIA, lambda p, con, s, w, m, a: p._varrer(s, m, a)),
    **dict.fromkeys(_DE_FORA, lambda p, con, s, w, m, a: p._de_fora(s, m, a)),
    **dict.fromkeys(
        _ESCRITAS, lambda p, con, s, w, m, a: p._escrever_pela_conexao(con, s, m, a)),
}

METODOS_DA_PORTA: frozenset[str] = frozenset({"mod.ola", "aparelho.abrir", *_ATENDIDOS})


def _maximos_do_estado(bruto: Any) -> dict[str, float]:
    if not isinstance(bruto, dict) or not all(
            isinstance(k, str) and _CHAVE_DE_LANCADOR.match(k) and _numero(v)
            for k, v in bruto.items()):
        raise _recusa_do_estado("os máximos são um objeto {id da opção: número}.")
    return dict(list(bruto.items())[:ITENS_DO_ESTADO])


def _valores_do_estado(bruto: Any) -> dict[str, bool | float | str]:
    if not isinstance(bruto, dict):
        raise _recusa_do_estado("os valores são um objeto {id da opção: valor}.")
    return {k: v for k, v in list(bruto.items())[:ITENS_DO_ESTADO]
            if isinstance(k, str) and _CHAVE_DE_LANCADOR.match(k)
            and (isinstance(v, bool) or _numero(v)
                 or (isinstance(v, str) and len(v) <= LETRAS_DO_VALOR))}


class EscritorDoServico:
    def __init__(self, daemon: Any) -> None:
        self._daemon = daemon

    async def __call__(self, metodo: str, pedido: dict[str, Any]) -> Any:
        servidor = getattr(self._daemon, "_ipc_server", None)
        tabela = getattr(servidor, "_handlers", None)
        handler = tabela.get(metodo) if isinstance(tabela, dict) else None
        if handler is None:
            raise RuntimeError("o serviço está sem o IPC principal")
        return await handler(pedido)

    def arbitro(self) -> Any:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import motor_do

        motor = motor_do(self._daemon)
        return None if motor is None else motor.de_fora

    def acessivel(self) -> Any:
        from hefesto_dualsense4unix.daemon.subsystems.mouse import ServicoAcessivel

        return ServicoAcessivel(self._daemon)

    def luzes_do_numero(self, uniq: str) -> Any:
        ler = getattr(getattr(self._daemon, "controller", None), "resolved_player_leds_for", None)
        return ler(uniq) if callable(ler) else None

    def perfil_que_nomeia(self, extensoes: frozenset[str]) -> str | None:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import modos_do_perfil_ativo

        nome, secoes = modos_do_perfil_ativo(self._daemon)
        donas = {extensao_do_modo(modo) for modo in secoes.values()}
        return nome if nome and donas & extensoes else None


_A_PORTA: dict[str, Porta | None] = {"viva": None}


def extensoes_vivas() -> frozenset[str]:
    porta = _A_PORTA["viva"]
    return porta.vivas() if porta is not None else frozenset()


def escritor_do_servico(daemon: Any) -> Escritor:
    return EscritorDoServico(daemon)


def pulsar_no_servico(daemon: Any) -> Pulsador:
    def pulsar(uniq: str, pedido: dict[str, Any]) -> dict[str, Any]:
        import time

        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import motor_do

        motor = motor_do(daemon)
        volta = None if motor is None else motor.volta
        if volta is None:
            raise RuntimeError("o motor da luz não subiu")
        resposta: dict[str, Any] = volta.pulsar(uniq, pedido, time.monotonic())
        return resposta

    return pulsar


def _chave(uniq: object) -> str | None:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    return norm_mac(str(uniq)) if uniq else None


def o_jogo_escreve_no_servico(daemon: Any) -> OJogoEscreve:
    def o_jogo_escreve(uniq: str, canal: str) -> bool:
        chave = _chave(uniq)
        controle = getattr(daemon, "controller", None)
        if canal == "vibracao":
            from hefesto_dualsense4unix.daemon.subsystems.rumble import (
                modo_nativo_manda_nos_motores,
            )

            if modo_nativo_manda_nos_motores(daemon):
                return True
            return any(
                _vibrou_ha_pouco(vpad)
                for dono, vpad in _vpads_por_controle(daemon, controle)
                if _chave(dono) == chave
            )
        pintado = getattr(controle, "_game_output_by_uniq", None)
        saida = pintado.get(chave) if isinstance(pintado, dict) else None
        if canal == "luz":
            return getattr(saida, "led", None) is not None
        gatilhos = getattr(controle, "_game_triggers_by_uniq", None)
        do_jogo = gatilhos.get(chave) if isinstance(gatilhos, dict) else None
        return bool(do_jogo) or any(
            getattr(saida, campo, None) is not None
            for campo in ("trigger_left", "trigger_right")
        )

    return o_jogo_escreve


def _vpads_por_controle(daemon: Any, controle: Any) -> list[tuple[str | None, Any]]:
    pares: list[tuple[str | None, Any]] = [
        (_primario(controle), getattr(daemon, "_gamepad_device", None))
    ]
    jogadores = getattr(getattr(daemon, "_coop_manager", None), "_players", None)
    if isinstance(jogadores, dict):
        for identidade, jogador in list(jogadores.items()):
            pares.append((identidade, getattr(jogador, "vpad", None)))
    return pares


def _vibrou_ha_pouco(vpad: Any) -> bool:
    ha = getattr(vpad, "rumble_no_fisico_ha_s", None)
    return isinstance(ha, (int, float)) and ha < JANELA_DA_VIBRACAO_DO_JOGO_S


def controles_no_servico(daemon: Any) -> Controles:
    def controles() -> list[dict[str, Any]]:
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de

        def um(uniq: str, via: Any) -> dict[str, Any]:
            cor = cor_do_plastico_no_servico(daemon, uniq)
            jogador = _jogador_de(daemon, uniq)
            forte = luz_forte_no_servico(daemon, uniq, jogador)
            modelo = modelo_no_servico(daemon, uniq)
            return {"uniq": uniq, "jogador": jogador,
                    **({"cor": cor} if cor else {}),
                    **({"modelo": modelo} if modelo else {}),
                    **({"luz_forte_do_jogador": forte} if forte else {}),
                    "transporte": via_publica(via)}

        descrever = getattr(getattr(daemon, "controller", None), "describe_controllers", None)
        if not callable(descrever):
            posto = _primario(getattr(daemon, "controller", None))
            return [um(posto, _vias_sem_levantar(daemon).get(posto))] if posto else []
        vias = _vias_sem_levantar(daemon)
        return [um(item["uniq"], item.get("transport") or vias.get(item["uniq"]))
                for item in descrever()
                if isinstance(item, dict) and isinstance(item.get("uniq"), str)
                and item["uniq"] and item.get("connected")]

    return controles


def luz_forte_no_servico(daemon: Any, uniq: str, jogador: Any) -> str:
    from hefesto_dualsense4unix.core.led_control import (
        cor_forte,
        luz_forte_lida,
        player_slot_color,
    )
    from hefesto_dualsense4unix.utils.color_contrast import rgb_para_hex

    lida = luz_forte_lida(getattr(daemon, "controller", None), uniq)
    if lida or not isinstance(jogador, int) or isinstance(jogador, bool) or jogador < 1:
        return lida
    return rgb_para_hex(cor_forte(player_slot_color(jogador)))


def arte_do_controle(sessao: _Credencial, params: dict[str, Any]) -> dict[str, Any]:
    from hefesto_dualsense4unix.core.nomes_dos_botoes import DO_EIXO, PECA_DO_BOTAO, pecas

    if "ler:conexao" not in sessao.permissoes:
        raise RecusaError(CODE_SEM_PERMISSAO, "falta a permissão ler:conexao")
    modelo = params.get("modelo", MODELO_DO_CONTROLE)
    if modelo != MODELO_DO_CONTROLE:
        raise RecusaError(CODE_INVALID_PARAMS, f"arte.controle não conhece o modelo {modelo}")
    try:
        svg = ARTE_DO_CONTROLE.read_text(encoding="utf-8")
    except OSError as exc:
        raise RecusaError(CODE_NAO_ESCREVEU, "a instalação não trouxe a arte do controle") from exc
    linhas = pecas()
    do_desenho = {**PECA_DO_BOTAO, "mic_btn": "mic"}
    return {"modelo": modelo, "svg": svg,
            "pecas": {botao: linhas[peca]["no_svg"] for botao, peca in do_desenho.items()
                      if botao not in DO_EIXO and peca in linhas},
            "barra": linhas.get("lightbar", {}).get("no_svg")}


def numeros_do_plastico(nome: str) -> dict[str, Any]:
    from hefesto_dualsense4unix.integrations import cor_do_plastico as cp

    cor = cp.cor_do_nome(nome) or cp.cor_do_codigo_por_id(nome)
    luz = cp.tom_da_luz(cor)
    tom = cp.tom_para_a_borda(cor.tom) if cor is not None and cor.tom else ""
    return {**({"luz": list(luz)} if luz is not None else {}), **({"tom": tom} if tom else {})}


def modelo_no_servico(daemon: Any, uniq: str) -> str:
    ler = getattr(getattr(daemon, "identity_registry", None), "modelo_de_fabrica", None)
    return str(ler(uniq) or "") if callable(ler) else ""


def cor_do_plastico_no_servico(daemon: Any, uniq: str) -> str:
    declaracao = getattr(getattr(getattr(daemon, "_maquina", None), "controles", None),
                         "get", lambda _u: None)(uniq)
    declarado = getattr(declaracao, "cor", None)
    if isinstance(declarado, str) and declarado.strip():
        return declarado.strip()
    registro = getattr(daemon, "identity_registry", None)
    ler = getattr(registro, "identidade_de_fabrica", None)
    achado = ler(uniq) if callable(ler) else None
    nome = getattr(getattr(achado, "cor", None), "nome", None)
    return nome if isinstance(nome, str) else ""


def uniq_do_posto_no_servico(daemon: Any) -> UniqDoPosto:
    def uniq_do_posto() -> str | None:
        return _primario(getattr(daemon, "controller", None))

    return uniq_do_posto


def botoes_de_todo_controle_no_servico(
    daemon: Any, botoes_do_posto: frozenset[str], botoes_do_leitor: frozenset[str]
) -> None:
    porta = getattr(getattr(daemon, "_mods_supervisor", None), "porta", None)
    if not isinstance(porta, Porta) or not (porta.le_os_botoes() or porta.a_janela_le_os_botoes()):
        return
    try:
        from hefesto_dualsense4unix.core.remapeamento_de_botao import pelo_id
        from hefesto_dualsense4unix.daemon.subsystems.poll import botoes_de_cada_controle
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de

        lidos = dict(botoes_de_cada_controle(daemon, botoes_do_leitor))
        lidos[_primario(getattr(daemon, "controller", None))] = botoes_do_posto
        apertados = {uniq: pelo_id(botoes) for uniq, botoes in lidos.items()}
        porta.juntar_os_apertados(apertados)
        porta.botoes_do_tique(apertados, lambda uniq: _jogador_de(daemon, uniq))
    except Exception as exc:
        logger.debug("mods_porta_botoes_do_tique_falhou", err=type(exc).__name__)


def topicos_de_todo_controle_no_servico(
    daemon: Any, estado_do_posto: Any, botoes_do_posto: frozenset[str],
    botoes_do_leitor: frozenset[str],
) -> None:
    botoes_de_todo_controle_no_servico(daemon, botoes_do_posto, botoes_do_leitor)
    entradas_de_todo_controle_no_servico(daemon, estado_do_posto)
    luz_de_todo_controle_no_servico(daemon)


def entradas_de_todo_controle_no_servico(daemon: Any, estado_do_posto: Any) -> None:
    porta = getattr(getattr(daemon, "_mods_supervisor", None), "porta", None)
    if not isinstance(porta, Porta) or not porta.le_as_entradas():
        return
    try:
        from hefesto_dualsense4unix.daemon.subsystems.poll import entradas_de_cada_controle
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de

        eixos: dict[str | None, tuple[int, ...]] = {
            uniq: tuple(e[1:]) for uniq, e in entradas_de_cada_controle(daemon).items()
        }
        posto = _primario(getattr(daemon, "controller", None))
        if estado_do_posto is not None:
            eixos[posto] = tuple(_eixo(getattr(estado_do_posto, campo, None), padrao)
                                 for campo, padrao in _EIXOS_DO_POSTO)
        vias = _transportes_por_controle(daemon)
        if estado_do_posto is not None and posto not in vias:
            vias[posto] = getattr(estado_do_posto, "transport", None)
        hub = _o_hub(daemon)
        if hub is not None and porta.pede_os_dedos():
            for uniq in eixos:
                if uniq:
                    hub.pedir_os_dedos(uniq)
        porta.entradas_do_tique({
            uniq: {
                "jogador": _jogador_de(daemon, uniq),
                "transporte": vias.get(uniq),
                "valores": (*valores, _dedos(hub, uniq)),
            }
            for uniq, valores in eixos.items()
        })
    except Exception as exc:
        logger.debug("mods_porta_entradas_do_tique_falhou", err=type(exc).__name__)


_EIXOS_DO_POSTO = (("raw_lx", 128), ("raw_ly", 128), ("raw_rx", 128), ("raw_ry", 128),
                   ("l2_raw", 0), ("r2_raw", 0))


def _eixo(valor: Any, padrao: int) -> int:
    if not isinstance(valor, int) or isinstance(valor, bool):
        return padrao
    return min(255, max(0, valor))


VIAS_PUBLICAS = {"usb": "usb", "bt": "bt"}


def via_publica(via: Any) -> str | None:
    return VIAS_PUBLICAS.get(str(via))


def _vias_sem_levantar(daemon: Any) -> dict[str | None, Any]:
    try:
        return _transportes_por_controle(daemon)
    except Exception:
        return {}


def _transportes_por_controle(daemon: Any) -> dict[str | None, Any]:
    from hefesto_dualsense4unix.daemon.connection import (
        alvos_conectados_de,
        transportes_dos_alvos_de,
    )

    alvos = alvos_conectados_de(daemon) or {}
    vias = transportes_dos_alvos_de(daemon) or {}
    return {uniq: vias[chave] for chave, uniq in alvos.items() if uniq and chave in vias}


def _o_hub(daemon: Any) -> Any:
    garantir = getattr(daemon, "_garantir_sensor_hub", None)
    if not callable(garantir):
        return None
    hub = garantir()
    return hub if callable(getattr(hub, "toque_visto", None)) else None


def _dedos(hub: Any, uniq: str | None) -> tuple[tuple[float, float], ...]:
    if hub is None or not uniq:
        return ()
    try:
        toque = hub.toque_visto(uniq)
    except Exception as exc:
        logger.debug("mods_porta_sem_o_toque", err=type(exc).__name__)
        return ()
    if not isinstance(toque, dict):
        return ()
    largura = max(1, int(toque.get("width") or 1) - 1)
    altura = max(1, int(toque.get("height") or 1) - 1)
    pontos = toque.get("pontos")
    if not isinstance(pontos, list):
        pontos = [toque] if toque.get("touching") else []
    return tuple(
        (round(min(1.0, max(0.0, int(p["x"]) / largura)), 3),
         round(min(1.0, max(0.0, int(p["y"]) / altura)), 3))
        for p in pontos if isinstance(p, dict)
    )


def luz_de_todo_controle_no_servico(daemon: Any) -> None:
    porta = getattr(getattr(daemon, "_mods_supervisor", None), "porta", None)
    if not isinstance(porta, Porta) or not porta.hora_de_ler_a_luz():
        return
    try:
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de

        uniqs = [u for u in dict.fromkeys(
            [_primario(getattr(daemon, "controller", None)), *_vias_sem_levantar(daemon)])
            if isinstance(u, str) and u]
        acesas = getattr(getattr(daemon, "_ipc_server", None), "luz_acesa_de", None)
        luzes = acesas(uniqs) if callable(acesas) else {}
        porta.luz_do_tique({u: (_jogador_de(daemon, u), luzes.get(u)) for u in uniqs})
    except Exception as exc:
        logger.debug("mods_porta_luz_do_tique_falhou", err=type(exc).__name__)


def movimento_de_todo_controle_no_servico(daemon: Any, estado_do_posto: Any) -> None:
    porta = getattr(getattr(daemon, "_mods_supervisor", None), "porta", None)
    if not isinstance(porta, Porta) or not porta.le_o_movimento():
        return
    try:
        from hefesto_dualsense4unix.daemon.subsystems.poll import _na_mesa
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de

        controle = getattr(daemon, "controller", None)
        posto = _primario(controle)
        hub = _o_hub_do_movimento(daemon)
        vias = _transportes_por_controle(daemon)
        if estado_do_posto is not None and posto and posto not in vias:
            vias[posto] = getattr(estado_do_posto, "transport", None)
        leituras: dict[str | None, dict[str, Any]] = {}
        for uniq in dict.fromkeys([posto, *_na_mesa(controle)]):
            if not uniq or hub is None:
                continue
            hub.pedir_o_movimento(uniq)
            visto = hub.movimento_visto(uniq)
            if visto is not None:
                leituras[uniq] = {"jogador": _jogador_de(daemon, uniq),
                                  "transporte": vias.get(uniq), "valores": visto}
        porta.movimento_do_tique(leituras)
    except Exception as exc:
        logger.debug("mods_porta_movimento_do_tique_falhou", err=type(exc).__name__)


def _o_hub_do_movimento(daemon: Any) -> Any:
    garantir = getattr(daemon, "_garantir_sensor_hub", None)
    if not callable(garantir):
        return None
    hub = garantir()
    sabe = callable(getattr(hub, "pedir_o_movimento", None)) and callable(
        getattr(hub, "movimento_visto", None))
    return hub if sabe else None


def _primario(controle: Any) -> str | None:
    valor = getattr(controle, "primary_uniq", None)
    if callable(valor):
        valor = valor()
    return valor if isinstance(valor, str) and valor else None


def _tamanho_da_mensagem(dados: Any) -> int:
    try:
        return len(json.dumps(dados))
    except (TypeError, ValueError):
        return TETO_DA_MENSAGEM + 1


def _dentro(caminho: Path, pasta: Path) -> bool:
    return caminho == pasta or caminho.is_relative_to(pasta)


def pasta_ampla_demais(pasta: str, lar: Path) -> bool:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    if not pasta.isprintable() or not os.path.isabs(pasta):
        return True
    real, casa = Path(os.path.realpath(pasta)), Path(os.path.realpath(lar))
    if _dentro(casa, real):
        return True
    if real.is_relative_to(casa):
        partes = censo._no_padrao(real.relative_to(casa).parts, casa)
        return censo._alcanca_o_que_executa(partes) or (
            partes[0].startswith(".") and censo.fonte_que_executa(str(Path(*partes))))
    discos = {Path("/media"), *map(Path, censo.DISCOS_REMOVIVEIS_NA_CAIXA)}
    fechadas = [*pastas_que_a_caixa_escreve(), *map(Path, censo._execucao_escondida())]
    try:
        de_outro = real.stat().st_uid != os.getuid()
    except OSError:
        return True
    return (de_outro or len(real.parts) <= 2 or os.path.ismount(real) or real in discos
            or real.parent in discos or (not any(real.is_relative_to(d) for d in discos) and any(
                _dentro(real, Path(os.path.realpath(p))) for p in fechadas)))


def _casa_o_molde(partes: tuple[str, ...], molde: tuple[str, ...]) -> bool:
    import fnmatch

    if not molde or len(molde) > len(partes):
        return False
    ultimo = len(molde) - 1
    return all(fnmatch.fnmatchcase(p, m) for p, m in zip(partes[:ultimo], molde[:ultimo],
                                                         strict=True)) and any(
        fnmatch.fnmatchcase(partes[ultimo], molde[ultimo] + fim)
        for fim in ("", "-wal", "-shm", "-journal"))


def _onde_a_extensao_escreve(caminho: str, escritas: Sequence[str] = ()) -> str | None:
    alvo = Path(caminho)
    for pasta in pastas_que_a_caixa_escreve():
        if any(_dentro(alvo, Path(p)) for p in {str(pasta), os.path.realpath(pasta)}):
            return "a ROM está numa pasta que a caixa escreve"
    if _casa_uma_escrita(alvo, escritas):
        return "a ROM está numa pasta que uma extensão escreve"
    return None


def _casa_uma_escrita(alvo: Path, escritas: Sequence[str]) -> bool:
    for escrita in escritas:
        moldes = {Path(escrita).parts}
        base = Path(escrita).parent
        while any(c in str(base) for c in "*?["):
            base = base.parent
        real = Path(os.path.realpath(base))
        moldes.add((*real.parts, *Path(escrita).parts[len(base.parts):]))
        if any(_casa_o_molde(alvo.parts, molde) for molde in moldes):
            return True
    return False


def rom_conferida(rom: str, pastas: Sequence[str], escritas: Sequence[str] = (),
                  lar: Path | None = None) -> tuple[str, str]:
    if not rom.isprintable() or not os.path.isabs(rom):
        return "", "o caminho da ROM tem quebra de linha ou não é absoluto"
    if ".." in Path(rom).parts:
        return "", "o caminho da ROM tem «..»"
    escreve = _onde_a_extensao_escreve(rom, escritas)
    if escreve is not None:
        return "", escreve
    real = os.path.realpath(rom)
    if not Path(real).is_file():
        return "", "o caminho da ROM não leva a um arquivo"
    escreve = _onde_a_extensao_escreve(real, escritas)
    if escreve is not None:
        return "", escreve
    casa = lar if lar is not None else Path.home()
    cerca = [Path(os.path.realpath(p)) for p in pastas
             if not pasta_ampla_demais(p, casa) and _onde_a_extensao_escreve(p, escritas) is None]
    if not any(Path(real).is_relative_to(p) for p in cerca):
        return "", "a ROM está fora das pastas da leitura e das fontes"
    return real, ""


def motivo_da_rom(rom: str, pastas: Sequence[str], escritas: Sequence[str] = (),
                  lar: Path | None = None) -> str | None:
    return rom_conferida(rom, pastas, escritas, lar)[1] or None


def motivo_do_termo(termo: str, rom: str = "", pastas: Sequence[str] = (),
                    escritas: Sequence[str] = (), lar: Path | None = None) -> str | None:
    if rom and termo == rom:
        return motivo_da_rom(rom, pastas, escritas, lar)
    if "/" in termo:
        return f"o termo {termo!r} tem «/» e não é a ROM que o leitor achou para o jogo"
    if not _TERMO_DO_ABRIR.fullmatch(termo) or _nunca_fora_da_caixa(termo):
        return f"o termo {termo!r} não é o id de um jogo"
    return None


__all__ = [
    "AJUSTES_DO_ACESSORIO",
    "APARELHOS_POR_SEGUNDO",
    "APELIDO_SEM_EXTENSAO",
    "ARTE_DO_CONTROLE",
    "CODE_NAO_ESCREVEU",
    "CODE_O_JOGO_ESCREVE",
    "CODE_QUEM_E_VOCE",
    "CODE_SEM_PERMISSAO",
    "CODE_TETO_CHEIO",
    "CONEXOES_POR_FICHA",
    "ENTRADAS_POR_SEGUNDO",
    "EVENTO_DA_ACAO",
    "EVENTO_DA_MENSAGEM",
    "EVENTO_DA_OPCAO",
    "EVENTO_DO_GESTO",
    "EVENTO_DO_LIVRE",
    "EVENTO_DO_PARAR",
    "GUARDA_DAS_RECUSAS",
    "JANELA_DAS_RECUSAS_S",
    "JANELA_DA_VIBRACAO_DO_JOGO_S",
    "LEITURA_DA_LUZ_S",
    "LINHAS_DO_AGORA",
    "LIVRE_POR_SEGUNDO",
    "LUZ_POR_SEGUNDO",
    "MENSAGENS_POR_SEGUNDO",
    "MODELO_DO_CONTROLE",
    "MOVIMENTO_POR_SEGUNDO",
    "PERMISSOES_DO_CANAL_DE_ACESSORIO",
    "PISO_DAS_RECUSAS",
    "PRAZO_DA_RESPOSTA_S",
    "PREFIXO_DO_APELIDO",
    "PUBLICACOES_POR_SEGUNDO",
    "TETO_DA_MENSAGEM",
    "TETO_DE_PEDIDOS_POR_SEGUNDO",
    "TOPICO_DA_LUZ",
    "TOPICO_DO_ESTILO",
    "Apelidos",
    "Controles",
    "Porta",
    "RecusaError",
    "RecusasDaExtensao",
    "abrir_pelo_lancador",
    "arte_do_controle",
    "botoes_de_todo_controle_no_servico",
    "caminho_da_sessao",
    "carga_do_estilo",
    "chave_dos_apelidos",
    "comando_fora_da_caixa",
    "controles_no_servico",
    "cor_do_plastico_no_servico",
    "credencial_do_par",
    "descende_de",
    "entradas_de_todo_controle_no_servico",
    "entregar_com_o_fd",
    "escritor_do_servico",
    "estado_dos_acessorios",
    "estado_vazio_dos_acessorios",
    "luz_de_todo_controle_no_servico",
    "luz_forte_no_servico",
    "motivo_da_rom",
    "motivo_do_termo",
    "movimento_de_todo_controle_no_servico",
    "numeros_do_plastico",
    "o_jogo_escreve_no_servico",
    "pasta_ampla_demais",
    "pastas_que_a_caixa_escreve",
    "pulsar_no_servico",
    "recusas_da_linha",
    "rom_conferida",
    "sem_endereco",
    "termos_do_abrir",
    "topicos_de_todo_controle_no_servico",
    "uniq_do_posto_no_servico",
]


PRAZO_DA_JANELA_S = 2.0


def _os_apertados(botoes: frozenset[str] | None) -> dict[str, list[str]]:
    from hefesto_dualsense4unix.core.acoes_de_botao import BOTOES, EIXO_DIREITO, EIXO_ESQUERDO

    lista = [b for b in BOTOES if b in (botoes or frozenset())
             and b not in (EIXO_ESQUERDO, EIXO_DIREITO)]
    return {"apertados": lista} if lista else {}


def _titulo_do_jogo(valor: Any) -> dict[str, str]:
    titulo = valor.strip() if isinstance(valor, str) else ""
    serve = titulo and len(titulo) <= 64 and titulo.isprintable()
    return {"titulo_do_jogo": titulo} if serve else {}
