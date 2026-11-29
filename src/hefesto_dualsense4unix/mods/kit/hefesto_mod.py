"""O kit de quem faz extensão: a porta das modificações num arquivo só, só com a biblioteca padrão.

Copie este arquivo, sem mudá-lo, para a pasta da extensão: ``import hefesto_mod as kit``. A
``VERSAO_DO_KIT`` é a do Hefesto que o entregou. Entrega o cliente da porta (``Porta``,
``RecusaDaPorta``), o ambiente ``HEFESTO_MOD_*``, o ``diario``, a espera pelo sinal de parar, os
leitores com teto (``ler_com_teto``, ``varrer``, ``lista_do_qsettings``) e a ``PortaDeMentira``.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import shutil
import signal
import sys
import tempfile
import time
from collections.abc import Callable, Coroutine, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VERSAO_DO_KIT = 1
API_DA_PORTA = 2
PRAZO_DO_PEDIDO_S = 10.0
LIMITE_DA_LINHA = 1 << 20
TETO_DE_BYTES = 1 << 20
TETO_DE_ENTRADAS = 20000
TETO_DE_SEGUNDOS = 5.0
TETO_DE_PULADAS = 50

__all__ = [
    "API_DA_PORTA",
    "VERSAO_DO_KIT",
    "Ambiente",
    "Leitura",
    "Porta",
    "PortaDeMentira",
    "RecusaDaPorta",
    "SemPortaError",
    "abrir_a_porta",
    "ambiente_do_hefesto",
    "diario",
    "esperar_o_fim",
    "fim_pelo_sinal",
    "ler_as_opcoes",
    "ler_com_teto",
    "lista_do_qsettings",
    "rodar",
    "varrer",
    "xdg",
]


def diario(frase: str) -> None:
    """Uma linha no diário da extensão: o Hefesto guarda a saída de erro (``mod diario <id>``)."""
    print(frase, file=sys.stderr, flush=True)


class RecusaDaPorta(RuntimeError):  # noqa: N818
    """O ``error`` que a porta devolveu: a mensagem, o ``code`` e o ``data`` dele."""

    def __init__(self, mensagem: str, codigo: int | None = None, dados: Any = None) -> None:
        super().__init__(mensagem)
        self.codigo = codigo
        self.dados = dados


class SemPortaError(RuntimeError):
    """O processo foi aberto fora do Hefesto: faltam o socket e a ficha no ambiente."""


@dataclass(frozen=True)
class Ambiente:
    """O que o Hefesto passa ao processo da extensão, e mais nada da sessão."""

    socket: str
    ficha: str
    id: str = ""
    dados: Path | None = None
    opcoes: Path | None = None
    api: int = API_DA_PORTA
    jogos: tuple[str, ...] = ()


def _caminho(valor: str | None) -> Path | None:
    return Path(valor) if valor else None


def ambiente_do_hefesto(ambiente: dict[str, str] | None = None) -> Ambiente:
    """Lê as variáveis ``HEFESTO_MOD_*``; sem o socket e a ficha, levanta :class:`SemPortaError`."""
    env = os.environ if ambiente is None else ambiente
    socket, ficha = env.get("HEFESTO_MOD_SOCKET", ""), env.get("HEFESTO_MOD_FICHA", "")
    if not socket or not ficha:
        raise SemPortaError(
            "sem HEFESTO_MOD_SOCKET e HEFESTO_MOD_FICHA: quem abre esta extensão é o Hefesto")
    try:
        api = int(env.get("HEFESTO_MOD_API", "") or API_DA_PORTA)
    except ValueError:
        api = API_DA_PORTA
    jogos = tuple(p for p in env.get("HEFESTO_MOD_JOGOS", "").split(":") if p)
    return Ambiente(socket, ficha, env.get("HEFESTO_MOD_ID", ""), _caminho(
        env.get("HEFESTO_MOD_DADOS")), _caminho(env.get("HEFESTO_MOD_OPCOES")), api, jogos)


def ler_as_opcoes(ambiente: Ambiente) -> dict[str, Any]:
    """O ``opcoes.json`` com as escolhas de quem usa; ``{}`` quando não há ou não se lê."""
    if ambiente.opcoes is None:
        return {}
    arquivo = ambiente.opcoes / "opcoes.json" if ambiente.opcoes.is_dir() else ambiente.opcoes
    try:
        lido = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return lido if isinstance(lido, dict) else {}


class Porta:
    """O cliente da porta das modificações: JSON-RPC 2.0, um objeto por linha.

    ``perdas`` conta, por motivo, a linha que a porta mandou e não se entendeu e a conexão que caiu;
    a primeira de cada motivo vai ao diário.
    """

    def __init__(self, leitor: asyncio.StreamReader, escritor: asyncio.StreamWriter) -> None:
        self._leitor = leitor
        self._escritor = escritor
        self._proximo = 0
        self._esperando: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self.perdas: dict[str, int] = {}
        self.eventos: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.fechada = False
        self._lendo = asyncio.create_task(self._ler())

    @classmethod
    async def abrir(cls, caminho: str) -> Porta:
        leitor, escritor = await asyncio.open_unix_connection(caminho, limit=LIMITE_DA_LINHA)
        return cls(leitor, escritor)

    async def _ler(self) -> None:
        try:
            while True:
                try:
                    linha = await self._leitor.readline()
                except ValueError:
                    self._perder("linha maior que o limite, descartada")
                    continue
                if not linha:
                    break
                try:
                    mensagem = json.loads(linha)
                except ValueError:
                    self._perder("linha que não é JSON, descartada")
                    continue
                if not isinstance(mensagem, dict):
                    self._perder("mensagem que não é um objeto, descartada")
                    continue
                ident = mensagem.get("id")
                espera = self._esperando.pop(ident, None) if isinstance(ident, int) else None
                if espera is not None and not espera.done():
                    espera.set_result(mensagem)
                elif "method" in mensagem:
                    await self.eventos.put(mensagem)
        except ConnectionError as erro:
            self._perder(f"a conexão caiu ({type(erro).__name__})")
        finally:
            self.fechada = True
            for espera in self._esperando.values():
                if not espera.done():
                    espera.set_exception(ConnectionError("a porta fechou"))
            self.eventos.put_nowait({"method": "porta.fechou"})

    def _perder(self, motivo: str) -> None:
        vezes = self.perdas.get(motivo, 0) + 1
        self.perdas[motivo] = vezes
        if vezes == 1:
            diario(f"a porta: {motivo}")

    async def pedir(self, metodo: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """O ``result`` do pedido; o ``error`` da porta vira :class:`RecusaDaPorta`."""
        if self.fechada:
            raise ConnectionError("a porta fechou")
        self._proximo += 1
        ident = self._proximo
        espera: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._esperando[ident] = espera
        linha = {"jsonrpc": "2.0", "id": ident, "method": metodo, "params": params or {}}
        try:
            self._escritor.write(json.dumps(linha).encode() + b"\n")
            await self._escritor.drain()
            resposta = await asyncio.wait_for(espera, PRAZO_DO_PEDIDO_S)
        finally:
            self._esperando.pop(ident, None)
        if "error" in resposta:
            erro = resposta["error"] if isinstance(resposta["error"], dict) else {}
            codigo = erro.get("code")
            raise RecusaDaPorta(str(erro.get("message", "recusado")),
                                codigo if isinstance(codigo, int) else None, erro.get("data"))
        resultado = resposta.get("result")
        return resultado if isinstance(resultado, dict) else {}

    def fechar(self) -> None:
        self._lendo.cancel()
        self._escritor.close()


async def abrir_a_porta(ambiente: Ambiente | None = None) -> Porta:
    """Abre a porta e diz ``mod.ola`` com a ficha: a primeira palavra que a porta aceita."""
    dado = ambiente or ambiente_do_hefesto()
    porta = await Porta.abrir(dado.socket)
    try:
        await porta.pedir("mod.ola", {"ficha": dado.ficha})
    except BaseException:
        porta.fechar()
        raise
    return porta


def fim_pelo_sinal() -> asyncio.Event:
    """O evento que o ``SIGTERM`` e o ``SIGINT`` acendem; chame no começo, antes de esperar."""
    fim = asyncio.Event()
    laco = asyncio.get_running_loop()
    for sinal in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError, RuntimeError):
            laco.add_signal_handler(sinal, fim.set)
    return fim


async def esperar_o_fim(porta: Porta, fim: asyncio.Event | None = None) -> None:
    """Fica até o Hefesto pedir (``fim`` aceso pelo sinal) ou a porta fechar, e fecha a porta."""
    parar = fim if fim is not None else fim_pelo_sinal()

    async def porta_fechou() -> None:
        while (await porta.eventos.get()).get("method") != "porta.fechou":
            pass
        parar.set()

    vigia = asyncio.create_task(porta_fechou())
    try:
        await parar.wait()
    finally:
        vigia.cancel()
        porta.fechar()


def xdg(variavel: str, padrao: Path) -> Path:
    """A pasta do ``XDG_*`` quando é caminho absoluto; senão a pasta de padrão."""
    valor = os.environ.get(variavel, "").strip()
    return Path(valor) if os.path.isabs(valor) else padrao


@dataclass
class Leitura:
    """O que um leitor de arquivo alheio conta: o teto que cortou, as pastas que percorreu e as que
    não abriram (``puladas``, com o motivo)."""

    cortes: list[str] = field(default_factory=list)
    pastas: list[str] = field(default_factory=list)
    puladas: list[str] = field(default_factory=list)

    def cortar(self, frase: str) -> None:
        if frase not in self.cortes:
            self.cortes.append(frase)

    def pular(self, caminho: str | Path, erro: OSError) -> None:
        """Anota a pasta ou o arquivo que não abriu, com o motivo; o primeiro vai ao diário.

        O caminho que não existe não conta: não havia o que ler.
        """
        if isinstance(erro, FileNotFoundError):
            return
        if not self.puladas:
            diario(f"a varredura pulou {caminho}: {erro.strerror or type(erro).__name__}")
        if len(self.puladas) < TETO_DE_PULADAS:
            self.puladas.append(f"{caminho}: {erro.strerror or type(erro).__name__}")

    @property
    def aviso(self) -> str:
        return "; ".join(self.cortes)


def ler_com_teto(
    caminho: Path, leitura: Leitura | None = None, teto: int = TETO_DE_BYTES,
) -> str:
    """O texto do arquivo, lido em bytes até ``teto``: o resto não entra e ``leitura`` diz o corte.

    Arquivo que não abre devolve ``""``. O teto é em bytes, nunca em linhas.
    """
    try:
        with open(caminho, "rb") as arquivo:
            bruto = arquivo.read(teto + 1)
    except OSError:
        return ""
    if len(bruto) > teto:
        bruto = bruto[:teto]
        if leitura is not None:
            leitura.cortar(f"{Path(caminho).name} passou de {teto} bytes e foi lido só até ali")
    return bruto.decode("utf-8", errors="replace")


def varrer(
    raizes: list[Path],
    *,
    leitura: Leitura | None = None,
    fundo: int = 3,
    teto_de_entradas: int = TETO_DE_ENTRADAS,
    teto_de_segundos: float = TETO_DE_SEGUNDOS,
    relogio: Callable[[], float] = time.monotonic,
) -> Iterator[Path]:
    """Os arquivos sob ``raizes``, por ``os.scandir``, até ``fundo`` níveis.

    Para no teto de entradas ou no de tempo e diz o corte em ``leitura``; pasta que não abre é
    pulada sem derrubar a varredura e fica em ``leitura.puladas``. Não segue link para pasta.
    """
    registro = leitura if leitura is not None else Leitura()
    inicio = relogio()
    vistas = 0
    pilha = [(Path(r), 0) for r in reversed(raizes)]
    while pilha:
        pasta, nivel = pilha.pop()
        try:
            entradas = list(os.scandir(pasta))
        except OSError as erro:
            registro.pular(pasta, erro)
            continue
        registro.pastas.append(str(pasta))
        subpastas: list[tuple[Path, int]] = []
        for entrada in entradas:
            vistas += 1
            if vistas > teto_de_entradas:
                registro.cortar(f"a varredura parou em {teto_de_entradas} entradas")
                return
            if relogio() - inicio > teto_de_segundos:
                registro.cortar(f"a varredura parou em {teto_de_segundos:g} s")
                return
            try:
                if entrada.is_dir(follow_symlinks=False):
                    if nivel < fundo:
                        subpastas.append((Path(entrada.path), nivel + 1))
                elif entrada.is_file():
                    yield Path(entrada.path)
            except OSError as erro:
                registro.pular(entrada.path, erro)
                continue
        pilha.extend(reversed(subpastas))


def lista_do_qsettings(valor: str) -> list[str]:
    """A lista do QSettings: itens separados por vírgula, com aspas no item que tem vírgula."""
    itens: list[str] = []
    atual: list[str] = []
    dentro = False
    for letra in valor:
        if letra == '"':
            dentro = not dentro
        elif letra == "," and not dentro:
            itens.append("".join(atual).strip())
            atual = []
        else:
            atual.append(letra)
    itens.append("".join(atual).strip())
    return [i for i in itens if i]


def _controle_de_mentira(posicao: int, transporte: str) -> dict[str, Any]:
    return {"uniq": f"ctl-{posicao:020x}", "jogador": posicao, "transporte": transporte}


class PortaDeMentira:
    """Uma porta das modificações de mentira, num socket de verdade, para provar a extensão.

    Responde ``mod.ola`` com a ficha certa e ``controles.lista`` com ``controles`` (por padrão os
    quatro, os dois primeiros no cabo e os dois seguintes no rádio); anota todo pedido em
    ``pedidos`` como ``(método, params)``. ``respostas`` troca o ``result`` de um método (valor ou
    função de ``params``, que pode levantar :class:`RecusaDaPorta` para recusar só aquele pedido) e
    ``recusas`` o faz devolver ``error`` com ``(código, mensagem)`` em todo pedido.
    ``enviar`` empurra um evento para a extensão; ``descartadas`` guarda a linha que a extensão
    mandou e a porta não entendeu, e ``quedas`` a conexão que caiu no meio. Use com ``async with``.
    """

    FICHA = "ficha-de-mentira"

    def __init__(self, controles: list[dict[str, Any]] | None = None) -> None:
        self.controles = controles if controles is not None else [
            _controle_de_mentira(i + 1, "usb" if i < 2 else "bt") for i in range(4)]
        self.pedidos: list[tuple[str, dict[str, Any]]] = []
        self.respostas: dict[str, Any] = {}
        self.recusas: dict[str, tuple[int, str]] = {}
        self.permissoes: list[str] = []
        self.descartadas: list[str] = []
        self.quedas: list[str] = []
        self.dados: Path | None = None
        self._pasta = ""
        self._servidor: asyncio.AbstractServer | None = None
        self._escritores: list[asyncio.StreamWriter] = []

    @property
    def caminho(self) -> str:
        return os.path.join(self._pasta, "mods.sock")

    def ambiente(self, mod_id: str = "mentira") -> dict[str, str]:
        """As variáveis ``HEFESTO_MOD_*`` que o Hefesto passaria ao processo."""
        env = {"HEFESTO_MOD_SOCKET": self.caminho, "HEFESTO_MOD_FICHA": self.FICHA,
               "HEFESTO_MOD_ID": mod_id, "HEFESTO_MOD_API": str(API_DA_PORTA)}
        if self.dados is not None:
            env["HEFESTO_MOD_DADOS"] = str(self.dados)
        return env

    async def __aenter__(self) -> PortaDeMentira:
        self._pasta = tempfile.mkdtemp(prefix="hm-")
        self._servidor = await asyncio.start_unix_server(
            self._atender, path=self.caminho, limit=LIMITE_DA_LINHA)
        return self

    async def __aexit__(self, *_: object) -> None:
        for escritor in self._escritores:
            escritor.close()
        if self._servidor is not None:
            self._servidor.close()
            await self._servidor.wait_closed()
        shutil.rmtree(self._pasta, ignore_errors=True)

    def pedidos_de(self, metodo: str) -> list[dict[str, Any]]:
        """Os ``params`` de cada pedido de um método, na ordem em que chegaram."""
        return [params for nome, params in self.pedidos if nome == metodo]

    async def enviar(self, metodo: str, params: dict[str, Any]) -> None:
        """Empurra um evento (``method`` sem ``id``) para a extensão conectada."""
        linha = json.dumps({"jsonrpc": "2.0", "method": metodo, "params": params}).encode() + b"\n"
        for escritor in self._escritores:
            escritor.write(linha)
            await escritor.drain()

    def _resultado(self, metodo: str, params: dict[str, Any]) -> Any:
        if metodo in self.respostas:
            valor = self.respostas[metodo]
            return valor(params) if callable(valor) else valor
        if metodo == "mod.ola":
            return {"id": "mentira", "api": API_DA_PORTA,
                    "permissoes": self.permissoes}  # (noqa-acento)
        if metodo == "controles.lista":
            return {"controles": self.controles}
        return {}

    async def _atender(self, leitor: asyncio.StreamReader, escritor: asyncio.StreamWriter) -> None:
        self._escritores.append(escritor)
        primeira = True
        try:
            while linha := await leitor.readline():
                try:
                    pedido = json.loads(linha)
                except ValueError:
                    self.descartadas.append(linha.decode("utf-8", errors="replace").strip())
                    continue
                if not isinstance(pedido, dict):
                    self.descartadas.append(linha.decode("utf-8", errors="replace").strip())
                    continue
                metodo = str(pedido.get("method", ""))
                bruto = pedido.get("params")
                params: dict[str, Any] = bruto if isinstance(bruto, dict) else {}
                if primeira and (metodo != "mod.ola" or params.get("ficha") != self.FICHA):
                    return
                primeira = False
                self.pedidos.append((metodo, params))
                resposta: dict[str, Any] = {"jsonrpc": "2.0", "id": pedido.get("id")}
                try:
                    if metodo in self.recusas:
                        raise RecusaDaPorta(self.recusas[metodo][1], self.recusas[metodo][0])
                    resposta["result"] = self._resultado(metodo, params)
                except RecusaDaPorta as recusa:
                    resposta["error"] = {"code": recusa.codigo, "message": str(recusa)}
                escritor.write(json.dumps(resposta).encode() + b"\n")
                await escritor.drain()
        except (ConnectionError, asyncio.IncompleteReadError) as erro:
            self.quedas.append(type(erro).__name__)
        finally:
            with contextlib.suppress(OSError, RuntimeError):
                escritor.close()


def rodar(principal: Callable[[Ambiente], Coroutine[Any, Any, Any]]) -> int:
    """Roda ``principal(ambiente)``; fora do Hefesto, diz por quê no diário e sai com 2."""
    try:
        ambiente = ambiente_do_hefesto()
    except SemPortaError as erro:
        diario(str(erro))
        return 2
    try:
        asyncio.run(principal(ambiente))
    except (ConnectionError, RecusaDaPorta) as erro:
        diario(f"a porta recusou: {erro}")
        return 1
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["versao"]:  # (noqa-acento)
        print(VERSAO_DO_KIT)
        raise SystemExit(0)
    diario("uso: python3 hefesto_mod.py versao")  # (noqa-acento)
    raise SystemExit(2)
