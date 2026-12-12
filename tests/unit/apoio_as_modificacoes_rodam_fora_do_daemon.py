from __future__ import annotations

import asyncio
import json
import os
import shutil
import socket
import subprocess
import tempfile
import textwrap
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import (
    Lugares,
    instalar,
    ler_registro,
    ligar,
    manifesto_instalado,
)
from hefesto_dualsense4unix.mods.supervisor import Supervisor

UNIQ = "aa:bb:cc:00:00:01"


_FORA_DO_TMP = "/var/tmp" if os.access("/var/tmp", os.W_OK) else None


@pytest.fixture
def curto() -> Iterator[Path]:
    pasta = Path(tempfile.mkdtemp(prefix="hm", dir=_FORA_DO_TMP))
    try:
        yield pasta
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


@pytest.fixture
def lar(curto: Path, monkeypatch: pytest.MonkeyPatch) -> Lugares:
    casa = curto / "casa"
    execucao = curto / "run"
    for pasta in (casa, execucao):
        pasta.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa / ".config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(casa / ".local/share"))
    monkeypatch.setenv("XDG_STATE_HOME", str(casa / ".local/state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(casa / ".cache"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(execucao))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    lugares = Lugares.do_xdg()
    for caminho in (lugares.codigo, lugares.dados, lugares.registro, lugares.estado):
        assert str(caminho).startswith(str(curto)), caminho
    return lugares


def _manifesto(mod_id: str = "exemplo", **mais: Any) -> dict[str, Any]:
    corpo: dict[str, Any] = {
        "id": mod_id,
        "nome": "Exemplo",
        "versao": "0.1.0",
        "api": ">=1,<3",
        "licenca": "MIT",
        "tipos": ["processo"],
        "processo": {"executar": ["python3", "mod.py"]},
        "permissoes": ["ler:estado", "escrever:luz"],
    }
    corpo.update(mais)
    return corpo


_O_FILHO = textwrap.dedent('''
    import json, os, signal, socket, sys, time
    modo = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "modo")).read().strip()
    dados = os.environ.get("HEFESTO_MOD_DADOS", ".")
    def relatar(**k):
        with open(os.path.join(dados, "relato.json"), "w") as f:
            json.dump(k, f)
    if modo == "cai":
        print("falhei agora", flush=True)
        sys.exit(3)
    if modo == "teimoso":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        relatar(pid=os.getpid())
        while True:
            time.sleep(1)
    if modo == "neto":
        import subprocess
        subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", sys.argv[1]])
    if modo == "limpa":
        def limpar(*_):
            open(os.path.join(dados, "limpeza-feita"), "w").write("sim")
            sys.exit(0)
        signal.signal(signal.SIGTERM, limpar)
    s = socket.socket(socket.AF_UNIX)
    s.connect(os.environ["HEFESTO_MOD_SOCKET"])
    s.sendall((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "mod.ola",
                           "params": {"ficha": os.environ["HEFESTO_MOD_FICHA"]}}) + "\\n").encode())
    ola = json.loads(s.makefile().readline())
    caixa = {}
    if modo == "caixa":
        casa = os.environ["HOME"]
        # Na HOME vazia só aparece o caminho até o código e os dados da modificação.
        caixa["casa"] = sorted(os.listdir(casa))
        caixa["segredo_visivel"] = os.path.exists(os.path.join(casa, "segredo.txt"))
        caixa["config_visivel"] = os.path.exists(os.path.join(casa, ".config"))
        try:
            open("escrito-no-codigo", "w").write("x")
            caixa["codigo_gravavel"] = True
        except OSError:
            caixa["codigo_gravavel"] = False
        open(os.path.join(dados, "escrito-nos-dados"), "w").write("x")
        caixa["redes"] = sorted(n for _i, n in socket.if_nameindex())
        caixa["principal_visivel"] = os.path.exists(sys.argv[1])
    relatar(ola=ola, caixa=caixa, pid=os.getpid())
    while True:
        time.sleep(1)
''')


def _ligar_vendo(mod_id: str, lar: Lugares) -> None:
    ligar(mod_id, permissoes_vistas=manifesto_instalado(mod_id, lugares=lar).permissoes,
          lugares=lar)


def _pasta_do_mod(base: Path, modo: str = "fica", **mais: Any) -> Path:
    pasta = base / f"fonte-{mais.get('mod_id', 'exemplo')}"
    pasta.mkdir(parents=True, exist_ok=True)
    corpo = _manifesto(**mais)
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    (pasta / "mod.py").write_text(_O_FILHO, encoding="utf-8")
    (pasta / "modo").write_text(modo, encoding="utf-8")
    return pasta


TRAVA_S = 60.0


async def _ate(condicao: Any, prazo: float = TRAVA_S, passo: float = 0.02) -> None:
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if condicao():
            return
        await asyncio.sleep(passo)
    raise AssertionError("a trava passou sem o encontro")


def _supervisor(
    lar: Lugares, bus: EventBus | None = None, *, escritas: list[Any] | None = None, **mais: Any
) -> Supervisor:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        if escritas is not None:
            escritas.append((metodo, pedido))
        return {"status": "ok"}

    mais.setdefault("prazo_da_apresentacao_s", None)
    supervisor = Supervisor(
        bus or EventBus(),
        escritor=escritor,
        o_jogo_escreve=lambda uniq, canal: False,
        uniq_do_posto=lambda: UNIQ,
        lugares=lar,
        **mais,
    )
    if supervisor.bwrap is None:
        chave_sem_caixa_no_lar(lar)
    return supervisor


def chave_sem_caixa_no_lar(lar: Lugares) -> None:
    for mod_id in ler_registro(lar.registro):
        instalador.rodar_sem_caixa(mod_id, True, lugares=lar)


class _Cliente:
    def __init__(self, caminho: Path) -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(str(caminho))
        self.sock.setblocking(True)
        self.arquivo = self.sock.makefile("rb")
        self.proximo = 0

    def pedir(self, metodo: str, params: dict[str, Any]) -> dict[str, Any]:
        self.proximo += 1
        linha = {"jsonrpc": "2.0", "id": self.proximo, "method": metodo, "params": params}
        self.sock.sendall(json.dumps(linha).encode() + b"\n")
        while True:
            resposta: dict[str, Any] = json.loads(self.arquivo.readline())
            if resposta.get("id") == self.proximo:
                return resposta

    def fechar(self) -> None:
        self.arquivo.close()
        self.sock.close()


def _instalar_e_ligar(lar: Lugares, curto: Path, modo: str, **mais: Any) -> None:
    pasta = _pasta_do_mod(curto / "fontes", modo, **mais)
    instalar(str(pasta), lugares=lar)
    _ligar_vendo(mais.get("mod_id", "exemplo"), lar)


def _relato(lar: Lugares, mod_id: str = "exemplo") -> dict[str, Any] | None:
    try:
        dado: dict[str, Any] = json.loads(
            (lar.dados / mod_id / "relato.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dado


def _git(pasta: Path, *args: str) -> str:
    feito = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false",
         "-c", "user.name=Time", "-c", "user.email=time@exemplo.invalid", *args],
        cwd=pasta, capture_output=True, text=True, check=True,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull},
    )
    return feito.stdout.strip()


def _chave(pasta: Path, nome: str) -> tuple[Path, str]:
    privada = pasta / nome
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", nome, "-f",
                    str(privada)], check=True, capture_output=True)
    publica = (pasta / f"{nome}.pub").read_text(encoding="utf-8").split()
    return privada, f"time@hefesto {publica[0]} {publica[1]}"


