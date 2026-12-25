from __future__ import annotations

import asyncio
import contextlib
import importlib
import json
import re
import shutil
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, ClassVar

from bancada.contrato import Cenario, Leitura, Passo

RELE = "bancada"
RESPONDEU, RECUSOU, NAO_ACHOU, PENDURADO = "respondeu", "recusou", "não achou", "não respondeu"
PRAZO_DO_PEDIDO_S = 20.0
PRAZO_DO_RELE_S = 30.0
PRAZO_DA_LINHA_S = 180.0
COM_BLOCO = ("pedir:lancador.abrir", "ler:jogo.memoria")
MODO_DA_TELA = {"mouse_teclado": "navegacao"}
SEM_COMO = {
    "aparelho.abrir": "o aparelho.abrir devolve um descritor à extensão, que não atravessa o relé",
    "steam": "o modo Steam Input pede um jogo da Steam, e a máquina virtual não a tem",
}

MOD = '''import json, os, socket, sys, time
D = os.environ["HEFESTO_MOD_DADOS"]
def grava(numero, corpo):
    pronto = os.path.join(D, f"resposta-{numero}.json")
    with open(pronto + ".parte", "w") as f:
        json.dump(corpo, f)
    os.replace(pronto + ".parte", pronto)
s = socket.socket(socket.AF_UNIX)
s.connect(os.environ["HEFESTO_MOD_SOCKET"])
linhas = s.makefile("rb")
def pede(numero, pedido, params):
    s.sendall(json.dumps({"jsonrpc": "2.0", "id": numero, "method": pedido, "params": params}).encode() + b"\\n")
    while True:
        linha = linhas.readline()
        if not linha:
            sys.exit(3)
        corpo = json.loads(linha)
        if corpo.get("id") == numero and "method" not in corpo:
            return corpo
grava(0, pede(0, "mod.ola", {"ficha": os.environ["HEFESTO_MOD_FICHA"]}))
while True:
    for nome in sorted(n for n in os.listdir(D) if n.startswith("pedido-") and n.endswith(".json")):
        with open(os.path.join(D, nome)) as f:
            pedido = json.load(f)
        os.unlink(os.path.join(D, nome))
        grava(pedido["numero"], pede(pedido["numero"], pedido["metodo"], pedido["params"]))
    time.sleep(0.02)
'''


class Respostas:
    visto: ClassVar[list[Leitura]] = []
    dito: ClassVar[list[str]] = []

    @classmethod
    def zerar(cls) -> None:
        cls.visto, cls.dito = [], []

    @classmethod
    def anotar(cls, canal: str, em: int | None, valor: Any, cru: str) -> None:
        cls.visto.append(Leitura(canal, em, valor, time.monotonic()))
        cls.dito.append(f"{canal} {valor!r} {cru[:2000]}")


def no_caminho(corpo: Any, caminho: str) -> Any:
    for parte in caminho.split("."):
        try:
            corpo = corpo[int(parte)] if isinstance(corpo, list) else corpo[parte]
        except (KeyError, IndexError, ValueError, TypeError):
            return NAO_ACHOU
    return corpo


def da_resposta(corpo: Mapping[str, Any], caminho: str) -> Any:
    if (erro := corpo.get("error")) is not None:
        return f"{RECUSOU} {erro.get('code')}"
    if "result" not in corpo:
        return PENDURADO
    return no_caminho(corpo["result"], caminho) if caminho else RESPONDEU


def do_texto(saiu: int, texto: str, acha: str) -> Any:
    if not acha:
        return f"saiu {saiu}"
    if (achado := re.search(acha, texto, re.M)) is None:
        return NAO_ACHOU
    return achado.group(1) if achado.re.groups else achado.group()


def _casa() -> Any:
    return importlib.import_module("bancada.casa")


async def _chamar(metodo: str, params: dict[str, Any]) -> dict[str, Any]:
    from hefesto_dualsense4unix.cli.ipc_client import IpcClient, IpcError

    try:
        async with IpcClient.connect(_casa().SOQUETE) as cliente:
            return {"result": await cliente.call(metodo, params, timeout=PRAZO_DO_PEDIDO_S)}
    except IpcError as erro:
        if isinstance(erro.__cause__, (TimeoutError, asyncio.TimeoutError)):
            return {}
        return {"error": {"code": erro.code, "message": erro.message}}


def pedir_ao_servico(metodo: str, params: Mapping[str, Any]) -> dict[str, Any]:
    return asyncio.run(_chamar(metodo, dict(params)))


def plano_do_modo(modo: str) -> list[tuple[str, dict[str, Any]]]:
    chave = MODO_DA_TELA.get(modo, modo)
    if chave in SEM_COMO:
        raise NotImplementedError(SEM_COMO[chave])
    from hefesto_dualsense4unix.interface.pacotes.a01_jogar import _plano_do_chip

    return _plano_do_chip(chave)


def manifesto(permissoes: Sequence[str]) -> dict[str, Any]:
    return {"id": RELE, "nome": "Bancada", "versao": "0.1.0", "api": ">=1,<3", "licenca": "MIT",
            "tipos": ["processo"], "processo": {"executar": ["python3", "mod.py"]},
            "permissoes": list(permissoes),
            "modos_de_aba": [{"id": RELE, "rotulo": "Bancada", "dica": "A extensão da bancada governa a seção.",
                              "abas": ["02", "03", "04", "05", "10"]}]}


def permissoes_do_produto() -> list[str]:
    from hefesto_dualsense4unix.mods.manifesto import _O_QUE_DEIXA

    return [p for p in _O_QUE_DEIXA if p.startswith(("ler:", "escrever:", "publicar:", "pedir:"))
            and p not in COM_BLOCO]


class Rele:
    def __init__(self, dados: Path | None = None) -> None:
        self._dados = dados
        self.feitos = 0
        self.ligado = False

    @property
    def dados(self) -> Path:
        casa = _casa()
        return self._dados or Path(casa.LAR / casa.DO_LAR[1] / "mods" / RELE)

    def ligar(self) -> None:
        casa = _casa()
        pasta = casa.CORRIDA / "rele-da-bancada"
        self.ligado, self.feitos = True, 0
        shutil.rmtree(pasta, ignore_errors=True)
        pasta.mkdir()
        (pasta / "mod.py").write_text(MOD, encoding="utf-8")
        (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto(permissoes_do_produto())), encoding="utf-8")
        casa.rodar("chown", "-R", f"{casa.QUEM}:", str(pasta))
        casa.da_pessoa("hefesto-dualsense4unix", "mod", "instalar", str(pasta), "--sim")
        casa.da_pessoa("hefesto-dualsense4unix", "mod", "ligar", RELE, "--sim")
        casa.esperar(self._ola().is_file, PRAZO_DO_RELE_S, "a palavra de abertura da extensão da bancada")

    def desligar(self) -> None:
        if self.ligado:
            self.ligado = False
            _casa().da_pessoa("hefesto-dualsense4unix", "mod", "remover", RELE, checar=False)

    def _ola(self) -> Path:
        return self.dados / "resposta-0.json"

    def pedir(self, metodo: str, params: Mapping[str, Any]) -> dict[str, Any]:
        if metodo in SEM_COMO:
            raise NotImplementedError(SEM_COMO[metodo])
        if not self.ligado:
            self.ligar()
        if metodo == "mod.ola":
            return dict(json.loads(self._ola().read_text(encoding="utf-8")))
        self.feitos += 1
        pedido = self.dados / f"pedido-{self.feitos}.json"
        parte = pedido.with_suffix(".parte")
        parte.write_text(json.dumps({"numero": self.feitos, "metodo": metodo, "params": dict(params)}), encoding="utf-8")
        parte.chmod(0o644)
        parte.rename(pedido)
        resposta = self.dados / f"resposta-{self.feitos}.json"
        with contextlib.suppress(TimeoutError):
            _casa().esperar(resposta.is_file, PRAZO_DO_PEDIDO_S, "a resposta da porta")
            return dict(json.loads(resposta.read_text(encoding="utf-8")))
        return {}


def com_o_lugar(params: Mapping[str, Any], em: int | None) -> dict[str, Any]:
    if em is None:
        return dict(params)
    from bancada.controle import endereco_do_lugar

    return {"uniq": endereco_do_lugar(em), **params}


def linha_de_comando(valores: Mapping[str, Any]) -> list[str]:
    corte = ("timeout", "--preserve-status", str(valores["corta_s"])) if "corta_s" in valores else ()
    return [*corte, "hefesto-dualsense4unix", *str(valores["comando"]).split("."), *map(str, valores.get("mais", ()))]


class Pedidos:
    def __init__(self) -> None:
        self.rele = Rele()
        self._faz: dict[str, Callable[[Passo], None]] = {
            "ipc.pede": self._ipc, "porta.pede": self._porta, "cli.roda": self._cli, "servico.modo": self._modo}
        self.gestos = frozenset(self._faz)

    def montar(self, cenario: Cenario) -> None:
        if any(isinstance(i, Passo) and i.faz in self.gestos for i in cenario.roteiro):
            _casa().exigir_a_vm()

    def fazer(self, passo: Passo) -> None:
        self._faz[passo.faz](passo)

    def desmontar(self) -> None:
        self.rele.desligar()

    def _responder(self, canal: str, passo: Passo, pede: Callable[..., dict[str, Any]]) -> None:
        metodo = str(passo.valores["metodo"])
        corpo = pede(metodo, com_o_lugar(passo.valores.get("params", {}), passo.em))
        Respostas.anotar(canal, passo.em, da_resposta(corpo, str(passo.valores.get("le", ""))),
                         f"{metodo} {json.dumps(corpo, ensure_ascii=False)}")

    def _ipc(self, passo: Passo) -> None:
        self._responder("ipc.resposta", passo, pedir_ao_servico)

    def _porta(self, passo: Passo) -> None:
        self._responder("porta.resposta", passo, self.rele.pedir)

    def _cli(self, passo: Passo) -> None:
        linha = linha_de_comando(passo.valores)
        texto = _casa().da_pessoa("sh", "-c", '"$@" 2>&1; echo "saiu $?"', "sh", *linha,
                                prazo_s=passo.por_s or PRAZO_DA_LINHA_S)
        dito, _, saiu = texto.rstrip().rpartition("saiu ")
        Respostas.anotar("cli.saida", passo.em, do_texto(int(saiu), dito, str(passo.valores.get("acha", ""))),
                         f"{' '.join(linha)}: {dito}")

    def _modo(self, passo: Passo) -> None:
        modo = str(passo.valores["modo"])
        for metodo, params in plano_do_modo(modo):
            corpo = pedir_ao_servico(metodo, params)
            if "result" not in corpo:
                raise RuntimeError(f"o modo {modo} parou em {metodo}: {corpo.get('error') or PENDURADO}")


class OlhosDosPedidos:
    canais = frozenset({"ipc.resposta", "porta.resposta", "cli.saida"})

    def comecar(self, cenario: Cenario) -> None:
        Respostas.zerar()

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        return [x for x in Respostas.visto if x.canal == canal and em in (None, x.em) and x.instante >= desde]

    def parar(self) -> None:
        return None

    def diario(self) -> str:
        return "\n".join(Respostas.dito)


ESTIMULOS = (Pedidos,)
OBSERVADORES = (OlhosDosPedidos,)
