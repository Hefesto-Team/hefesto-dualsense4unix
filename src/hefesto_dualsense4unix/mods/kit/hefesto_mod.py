from __future__ import annotations

import ast
import asyncio
import contextlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Coroutine, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VERSAO_DO_KIT = 5
API_DA_PORTA = 2
CODIGO_DO_PEDIDO_INVALIDO = -32003
CODIGO_DA_SECAO = -32013
GOLPES_POR_PADRAO = 16
DURACAO_MAXIMA_MS = 4000.0
PADROES_POR_EXTENSAO = 32
PRAZO_DO_PREPARO_S = 600.0
PRAZO_DO_PEDIDO_S = 10.0
LIMITE_DA_LINHA = 1 << 20
TETO_DE_BYTES = 1 << 20
TETO_DE_ENTRADAS = 20000
TETO_DE_SEGUNDOS = 5.0
TETO_DE_PULADAS = 50
COMANDO_DO_HEFESTO = "hefesto-dualsense4unix"
PRAZO_DO_COMANDO_S = 60.0
PRAZO_DA_SAIDA_S = 5.0
LIMITE_DO_DIARIO = 1 << 24
SECAO_DO_CANAL = {
    "gatilho": "gatilhos",
    "luz": "luz", "leds": "luz", "luz.pulso": "luz", "luz_do_mic": "luz",
    "vibracao": "vibracao", "haptica": "vibracao", "corpo": "vibracao",
    "alto_falante": "controles", "mira": "controles", "som": "controles",
}
CANAL_DO_METODO = {
    "gatilho.set": "gatilho", "luz.set": "luz", "luz.pulso": "luz.pulso", "leds.set": "leds",
    "luz_do_mic.set": "luz_do_mic", "vibracao.set": "vibracao", "haptica.tocar": "haptica",
    "som.tocar": "som", "corpo.ligar": "corpo", "alto_falante.ligar": "alto_falante",
    "mira.peso": "mira", "mira.ligada": "mira", "vibracao.escala": "mira",
}
MODO_AUTOMATICO = "automatico"
_PREFIXO_DA_EXTENSAO = "extensao:"
_NOME_DA_SECAO = {
    "controles": "Controles", "gatilhos": "Gatilhos", "luz": "Iluminação", "vibracao": "Vibração",
}
_PASSA_EM_TODA_SECAO: dict[str, Callable[[dict[str, Any]], bool]] = {
    "luz.pulso": lambda p: bool(p.get("parar")),
    "corpo.ligar": lambda p: not p.get("som_no_corpo") and p.get("gatilhos") is None,
    "alto_falante.ligar": lambda p: p.get("fonte") is None and p.get("volume") is None,
    "mira.ligada": lambda p: p.get("ligada") is True,
    "vibracao.escala": lambda p: p.get("escala") == 1,
}
MESAS_DE_ENSAIO: dict[str, tuple[tuple[int, str], ...]] = {
    "p1-cabo": ((1, "usb"),),
    "p1-radio": ((1, "bt"),),
    "quatro-mista": ((1, "usb"), (2, "bt"), (3, "usb"), (4, "bt")),
    "quatro-radio-primeiro": ((1, "bt"), (2, "bt"), (3, "usb"), (4, "usb")),
    "quatro-cabo": ((1, "usb"), (2, "usb"), (3, "usb"), (4, "usb")),
    "quatro-radio": ((1, "bt"), (2, "bt"), (3, "bt"), (4, "bt")),
    "p2-e-p4": ((2, "bt"), (4, "usb")),
}

_POS = (0, 9)
_ATE_8 = (0, 8)
_BYTE = (0, 255)
_LIVRE = None
MODOS_DO_GATILHO: dict[str, tuple[tuple[tuple[int, int] | None, ...], ...]] = {
    "Off": ((),),
    "Rigid": ((_POS, _BYTE),),
    "SimpleRigid": ((_ATE_8,),),
    "Pulse": ((),),
    "PulseA": ((_POS, _POS, _BYTE),),
    "PulseB": ((_POS, _POS, _BYTE),),
    "Resistance": ((_POS, _ATE_8),),
    "Bow": (((0, 8), (1, 9), _ATE_8, _ATE_8),),
    "Galloping": (((0, 8), (1, 9), (0, 7), (0, 7), _BYTE),),
    "SemiAutoGun": (((2, 7), (3, 8), _ATE_8),),
    "AutoGun": ((_POS, _ATE_8, _BYTE),),
    "Machine": ((_LIVRE,) * 4, (_LIVRE,) * 6),
    "Feedback": ((_POS, _ATE_8),),
    "Weapon": ((_POS, _POS, _BYTE),),
    "Vibration": ((_POS, _ATE_8, _BYTE),),
    "SlopeFeedback": ((_POS, _POS, (1, 8), (1, 8)),),
    "MultiPositionFeedback": ((_ATE_8,) * 10,),
    "MultiPositionVibration": ((_BYTE,) + (_ATE_8,) * 10,),
    "Custom": ((_BYTE,) * 8,),
}
FIM_DEPOIS_DO_INICIO = frozenset(
    {"PulseA", "PulseB", "Bow", "Galloping", "SemiAutoGun", "Weapon", "SlopeFeedback"})
MODOS_DE_DEPURACAO_DO_GATILHO = frozenset({0xFC, 0xFD, 0xFE})
_POR_POSICAO = ("MultiPositionFeedback", "MultiPositionVibration")

__all__ = [
    "API_DA_PORTA",
    "CANAL_DO_METODO",
    "CODIGO_DA_SECAO",
    "CODIGO_DO_PEDIDO_INVALIDO",
    "DURACAO_MAXIMA_MS",
    "FIM_DEPOIS_DO_INICIO",
    "GOLPES_POR_PADRAO",
    "MESAS_DE_ENSAIO",
    "MODOS_DE_DEPURACAO_DO_GATILHO",
    "MODOS_DO_GATILHO",
    "PADROES_POR_EXTENSAO",
    "PRAZO_DO_PREPARO_S",
    "SECAO_DO_CANAL",
    "VERSAO_DO_KIT",
    "Ambiente",
    "ComandoDoHefestoError",
    "ImportacaoDeDentro",
    "Leitura",
    "Porta",
    "PortaDeEnsaio",
    "PortaDeMentira",
    "RecusaDaPorta",
    "SemPortaError",
    "abrir_a_porta",
    "ambiente_do_hefesto",
    "comando_do_hefesto",
    "controles_da_mesa",
    "desenhar_a_janela",
    "diario",
    "esperar_o_fim",
    "fim_pelo_sinal",
    "importacoes_de_dentro",
    "ler_as_opcoes",
    "ler_com_teto",
    "lista_do_qsettings",
    "recusa_do_gatilho",
    "recusa_do_padrao",
    "rodar",
    "varrer",
    "xdg",
]


def diario(frase: str) -> None:
    print(frase, file=sys.stderr, flush=True)


class RecusaDaPorta(RuntimeError):  # noqa: N818

    def __init__(self, mensagem: str, codigo: int | None = None, dados: Any = None) -> None:
        super().__init__(mensagem)
        self.codigo = codigo
        self.dados = dados


class SemPortaError(RuntimeError):
    ...


@dataclass(frozen=True)
class Ambiente:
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
    if ambiente.opcoes is None:
        return {}
    arquivo = ambiente.opcoes / "opcoes.json" if ambiente.opcoes.is_dir() else ambiente.opcoes
    try:
        lido = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return lido if isinstance(lido, dict) else {}


async def _com_prazo(espera: asyncio.Future[Any], prazo_s: float) -> Any:
    try:
        feitos, _ = await asyncio.wait({espera}, timeout=prazo_s)
    finally:
        espera.cancel()
    if not feitos:
        raise asyncio.TimeoutError
    return espera.result()


class Porta:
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
            resposta = await _com_prazo(espera, PRAZO_DO_PEDIDO_S)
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
    dado = ambiente or ambiente_do_hefesto()
    porta = await Porta.abrir(dado.socket)
    try:
        await porta.pedir("mod.ola", {"ficha": dado.ficha})
    except BaseException:
        porta.fechar()
        raise
    return porta


def fim_pelo_sinal() -> asyncio.Event:
    fim = asyncio.Event()
    laco = asyncio.get_running_loop()
    for sinal in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError, RuntimeError):
            laco.add_signal_handler(sinal, fim.set)
    return fim


async def esperar_o_fim(porta: Porta, fim: asyncio.Event | None = None) -> None:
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
    valor = os.environ.get(variavel, "").strip()
    return Path(valor) if os.path.isabs(valor) else padrao


@dataclass
class Leitura:
    cortes: list[str] = field(default_factory=list)
    pastas: list[str] = field(default_factory=list)
    puladas: list[str] = field(default_factory=list)

    def cortar(self, frase: str) -> None:
        if frase not in self.cortes:
            self.cortes.append(frase)

    def pular(self, caminho: str | Path, erro: OSError) -> None:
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


def _numero(valor: Any) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def recusa_do_padrao(params: dict[str, Any]) -> str | None:
    ident = params.get("id")
    if not isinstance(ident, str) or not re.fullmatch(r"[a-z0-9_-]{1,32}", ident):
        return "pede o id em minúsculas, de 1 a 32 letras"
    golpes = params.get("golpes")
    if not isinstance(golpes, list) or not 1 <= len(golpes) <= GOLPES_POR_PADRAO:
        return f"o padrão pede de 1 a {GOLPES_POR_PADRAO} golpes"
    for golpe in golpes:
        if not isinstance(golpe, list) or len(golpe) != 4 or not all(map(_numero, golpe)):
            return "cada golpe é [inicio_ms, dura_ms, frequencia_hz, amplitude]"
        inicio, dura, hz, amplitude = (float(v) for v in golpe)
        if (inicio < 0 or not 0 < dura <= DURACAO_MAXIMA_MS or not 1 <= hz <= 1000
                or not 0 <= amplitude <= 1 or inicio + dura > DURACAO_MAXIMA_MS):
            return "golpe fora da faixa"
    return None


def _por_posicao(aninhados: list[Any]) -> list[Any] | None:
    if not all(isinstance(sub, list) for sub in aninhados):
        return None
    tamanhos = {10: None, 5: 2, 2: 5}
    if len(aninhados) not in tamanhos:
        return None
    cada = tamanhos[len(aninhados)]
    if cada is None:
        return [sub[0] for sub in aninhados] if all(aninhados) else None
    if any(len(sub) != cada for sub in aninhados):
        return None
    return [v for sub in aninhados for v in sub]


def recusa_do_gatilho(params: dict[str, Any]) -> str | None:
    if params.get("lado") not in ("esquerdo", "direito"):
        return "gatilho.set pede lado esquerdo ou direito."
    modo = params.get("modo")
    if modo not in MODOS_DO_GATILHO:
        return f"gatilho.set: preset desconhecido: {modo}"
    valores = params.get("params", []) or []
    if not isinstance(valores, list):
        return "gatilho.set: params é uma lista"
    if valores and isinstance(valores[0], list):
        if modo not in _POR_POSICAO:
            return "gatilho.set: params aninhado só nos dois modos por posição"
        achatados = _por_posicao(valores)
        if achatados is None:
            return "gatilho.set: params aninhado com 10, 5 ou 2 sublistas"
        valores = ([1] if modo == "MultiPositionVibration" else []) + achatados
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in valores):
        return "gatilho.set: os params são inteiros"
    formas = [f for f in MODOS_DO_GATILHO[modo] if len(f) == len(valores)]
    if not formas:
        return f"gatilho.set: {modo} não leva {len(valores)} params"
    if any(faixa is not None and not faixa[0] <= v <= faixa[1]
           for faixa, v in zip(formas[0], valores, strict=True)):
        return f"gatilho.set: {modo} com um param fora da faixa"
    if modo in FIM_DEPOIS_DO_INICIO and valores[1] <= valores[0]:
        return f"gatilho.set: no {modo} o fim vem depois do início"
    if modo == "MultiPositionVibration" and valores[0] == 0 and any(valores[1:]):
        return "gatilho.set: MultiPositionVibration com frequência 0 e força maior que zero"
    if modo == "Custom" and valores[0] in MODOS_DE_DEPURACAO_DO_GATILHO:
        return "gatilho.set: o modo de depuração do firmware corrompe o gatilho"
    return None


def _controle_de_mentira(posicao: int, transporte: str) -> dict[str, Any]:
    return {"uniq": f"ctl-{posicao:020x}", "jogador": posicao, "transporte": transporte}


def controles_da_mesa(mesa: str) -> list[dict[str, Any]]:
    return [_controle_de_mentira(jogador, via) for jogador, via in MESAS_DE_ENSAIO[mesa]]


def _a_pasta_declara_a_pilula() -> bool:
    try:
        lido = json.loads(Path(__file__).with_name("hefesto-mod.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(lido, dict) and bool(lido.get("modos_de_aba"))


class PortaDeMentira:
    FICHA = "ficha-de-mentira"
    DELA = f"{_PREFIXO_DA_EXTENSAO}mentira"

    def __init__(self, controles: list[dict[str, Any]] | str | None = None, *,
                 com_pilula: bool | None = None) -> None:
        if controles is None:
            controles = [_controle_de_mentira(i + 1, "usb" if i < 2 else "bt") for i in range(4)]
        self.controles = controles_da_mesa(controles) if isinstance(controles, str) else controles
        self.com_pilula = _a_pasta_declara_a_pilula() if com_pilula is None else com_pilula
        self.secoes: dict[str, dict[str, str]] = {
            str(c.get("uniq")): dict.fromkeys(_NOME_DA_SECAO, MODO_AUTOMATICO)
            for c in self.controles}
        self.pedidos: list[tuple[str, dict[str, Any]]] = []
        self.respostas: dict[str, Any] = {}
        self.recusas: dict[str, tuple[int, str]] = {}
        self.permissoes: list[str] = []
        self.descartadas: list[str] = []
        self.quedas: list[str] = []
        self.dados: Path | None = None
        self.padroes: dict[str, set[str]] = {"haptica.registrar": set(), "som.registrar": set()}
        self._pasta = ""
        self._servidor: asyncio.AbstractServer | None = None
        self._escritores: list[asyncio.StreamWriter] = []

    @property
    def caminho(self) -> str:
        return os.path.join(self._pasta, "mods.sock")

    def ambiente(self, mod_id: str = "mentira") -> dict[str, str]:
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
        return [params for nome, params in self.pedidos if nome == metodo]

    def entregar(self, uniq: str, secao: str, modo: str = DELA) -> None:
        if secao not in _NOME_DA_SECAO:
            raise ValueError(f"seção desconhecida: {secao}")
        self.secoes.setdefault(uniq, dict.fromkeys(_NOME_DA_SECAO, MODO_AUTOMATICO))[secao] = modo

    async def enviar(self, metodo: str, params: dict[str, Any]) -> None:
        linha = json.dumps({"jsonrpc": "2.0", "method": metodo, "params": params}).encode() + b"\n"
        for escritor in self._escritores:
            escritor.write(linha)
            await escritor.drain()

    def _recusa_do_contrato(self, metodo: str, params: dict[str, Any]) -> str | None:
        if metodo == "gatilho.set":
            return recusa_do_gatilho(params)
        if metodo not in self.padroes:
            return None
        frase = recusa_do_padrao(params)
        if frase is not None:
            return f"{metodo}: {frase}"
        vistos = self.padroes[metodo]
        if params["id"] not in vistos and len(vistos) >= PADROES_POR_EXTENSAO:
            return f"{metodo}: no máximo {PADROES_POR_EXTENSAO} padrões por extensão"
        vistos.add(params["id"])
        return None

    def _a_pilula_cala(self, modo: str | None) -> bool:
        if modo == self.DELA:
            return False
        return self.com_pilula or (modo or "").startswith(_PREFIXO_DA_EXTENSAO)

    def _recusa_da_secao(self, metodo: str, params: dict[str, Any]) -> RecusaDaPorta | None:
        canal = CANAL_DO_METODO.get(metodo)
        passa = _PASSA_EM_TODA_SECAO.get(metodo)
        if canal is None or (passa is not None and passa(params)):
            return None
        secao, uniq = SECAO_DO_CANAL[canal], str(params.get("uniq"))
        de_todos = canal == "mira" and uniq == "todos"
        modos = [s[secao] for s in self.secoes.values()] if de_todos else [
            self.secoes.get(uniq, {}).get(secao)]
        if not all(self._a_pilula_cala(modo) for modo in modos):
            return None
        de_outra = bool(modos) and all(
            (modo or "").startswith(_PREFIXO_DA_EXTENSAO) for modo in modos)
        dados = {"canal": "controles", "secao": secao, "motivo": "secao"} if canal == "mira" else {
            "canal": canal, "secao": secao, "modo": modos[0], "motivo": "secao"}
        return RecusaDaPorta(
            f"a seção {_NOME_DA_SECAO[secao]} deste controle está no modo de outra extensão"
            if de_outra else
            f"a seção {_NOME_DA_SECAO[secao]} deste controle não está no modo da extensão",
            CODIGO_DA_SECAO, dados)

    def _resultado(self, metodo: str, params: dict[str, Any]) -> Any:
        if metodo in self.respostas:
            valor = self.respostas[metodo]
            return valor(params) if callable(valor) else valor
        if metodo == "mod.ola":
            return {"id": "mentira", "api": API_DA_PORTA,
                    "permissoes": self.permissoes}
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
                    frase = self._recusa_do_contrato(metodo, params)
                    if frase is not None:
                        raise RecusaDaPorta(frase, CODIGO_DO_PEDIDO_INVALIDO)
                    if (da_secao := self._recusa_da_secao(metodo, params)) is not None:
                        raise da_secao
                    resposta["result"] = self._resultado(metodo, params)
                except RecusaDaPorta as recusa:
                    resposta["error"] = {"code": recusa.codigo, "message": str(recusa),
                                         **({"data": recusa.dados} if recusa.dados else {})}
                escritor.write(json.dumps(resposta).encode() + b"\n")
                await escritor.drain()
        except (ConnectionError, asyncio.IncompleteReadError) as erro:
            self.quedas.append(type(erro).__name__)
        finally:
            with contextlib.suppress(OSError, RuntimeError):
                escritor.close()


class ComandoDoHefestoError(RuntimeError):
    ...


def comando_do_hefesto() -> list[str]:
    dito = shlex.split(os.environ.get("HEFESTO_COMANDO", ""))
    if dito:
        return dito
    achado = shutil.which(COMANDO_DO_HEFESTO)
    if achado is None:
        raise ComandoDoHefestoError(
            f"sem o comando {COMANDO_DO_HEFESTO}: instale o Hefesto ou diga em HEFESTO_COMANDO "
            "como abri-lo")
    return [achado]


def desenhar_a_janela(pasta: str | Path, aba: str | None = None) -> str:
    with tempfile.TemporaryDirectory(prefix="hm-") as onde:
        saida = Path(onde) / "janela.html"
        argv = [*comando_do_hefesto(), "mod", "desenhar", str(pasta), "--saida", str(saida)]
        feito = subprocess.run(argv + (["--aba", aba] if aba else []), capture_output=True,
                               text=True, timeout=PRAZO_DO_COMANDO_S)
        if feito.returncode:
            raise ComandoDoHefestoError((feito.stdout + feito.stderr).strip())
        return saida.read_bytes().decode("utf-8")


class PortaDeEnsaio:
    FICHA = "ficha-de-ensaio"

    def __init__(self, mesa: str = "quatro-mista", *, pasta: str | Path | None = None,
                 permissoes: list[str] | None = None, modos: list[str] | None = None,
                 eventos: str | Path | None = None) -> None:
        self.mesa = mesa
        self.pasta = Path(__file__).resolve().parent if pasta is None else Path(pasta)
        self.permissoes = permissoes
        self.modos = modos
        self.dados: Path | None = None
        self.linhas: list[dict[str, Any]] = []
        self.controles: list[dict[str, Any]] = []
        self.id = ""
        self._roteiro = Path(eventos).read_text(encoding="utf-8") if eventos is not None else ""
        self._ditos = 0
        self._pasta = ""
        self._processo: asyncio.subprocess.Process | None = None
        self._lendo: asyncio.Task[None] | None = None

    @property
    def caminho(self) -> str:
        return os.path.join(self._pasta, "mods.sock")

    @property
    def _eventos(self) -> Path:
        return Path(self._pasta) / "eventos.jsonl"

    @property
    def _erros(self) -> Path:
        return Path(self._pasta) / "erros.log"

    def ambiente(self) -> dict[str, str]:
        env = {"HEFESTO_MOD_SOCKET": self.caminho, "HEFESTO_MOD_FICHA": self.FICHA,
               "HEFESTO_MOD_ID": self.id, "HEFESTO_MOD_API": str(API_DA_PORTA)}
        if self.dados is not None:
            env["HEFESTO_MOD_DADOS"] = str(self.dados)
        return env

    async def __aenter__(self) -> PortaDeEnsaio:
        self._pasta = tempfile.mkdtemp(prefix="hm-")
        try:
            await self._subir()
        except BaseException:
            await self._descer()
            raise
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._descer()

    async def _subir(self) -> None:
        roteiro = [linha for linha in self._roteiro.splitlines() if linha.strip()]
        self._ditos = len(roteiro)
        vizinho = self._eventos.with_suffix(".novo")
        with open(vizinho, "w", encoding="utf-8") as arquivo:
            arquivo.writelines(f"{linha}\n" for linha in roteiro)
        os.replace(vizinho, self._eventos)
        argv = [*comando_do_hefesto(), "mod", "ensaio", str(self.pasta), "--socket", self.caminho,
                "--mesa", self.mesa, "--eventos", str(self._eventos), "--pid", str(os.getpid())]
        for permissao in self.permissoes or []:
            argv += ["--permissao", permissao]
        if self.modos:
            argv += ["--modos", ",".join(self.modos)]
        with open(self._erros, "wb") as erros:
            self._processo = await asyncio.create_subprocess_exec(
                *argv, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=erros, limit=LIMITE_DO_DIARIO)
        self._lendo = asyncio.create_task(self._ler_o_diario(self._processo))
        pronta = await self.esperar(lambda linha: linha.get("diario") == "pronta",
                                    PRAZO_DO_COMANDO_S)
        self.controles, self.id = pronta["controles"], pronta["id"]

    async def _ler_o_diario(self, processo: asyncio.subprocess.Process) -> None:
        assert processo.stdout is not None
        while linha := await processo.stdout.readline():
            try:
                dito = json.loads(linha)
            except ValueError:
                dito = None
            self.linhas.append(dito if isinstance(dito, dict) else {
                "diario": "texto", "texto": linha.decode("utf-8", errors="replace").strip()})

    async def _descer(self) -> None:
        processo, self._processo = self._processo, None
        if processo is not None:
            with contextlib.suppress(ProcessLookupError):
                processo.terminate()
            try:
                await _com_prazo(asyncio.ensure_future(processo.wait()), PRAZO_DA_SAIDA_S)
            except (TimeoutError, asyncio.TimeoutError):
                with contextlib.suppress(ProcessLookupError):
                    processo.kill()
                await processo.wait()
        if self._lendo is not None:
            self._lendo.cancel()
        shutil.rmtree(self._pasta, ignore_errors=True)

    async def esperar(self, quando: Callable[[dict[str, Any]], bool],
                      prazo_s: float = PRAZO_DO_PEDIDO_S) -> dict[str, Any]:
        limite = time.monotonic() + prazo_s
        vistas = 0
        while True:
            fim = self._lendo is None or self._lendo.done()
            while vistas < len(self.linhas):
                vistas += 1
                if quando(self.linhas[vistas - 1]):
                    return self.linhas[vistas - 1]
            if fim:
                ditas = [str(li["texto"]) for li in self.linhas if li.get("diario") == "texto"]
                erros = self._erros.read_text(encoding="utf-8", errors="replace").splitlines()
                raise ComandoDoHefestoError("o ensaio saiu: " + " ".join([*ditas, *erros[-3:]]))
            if time.monotonic() > limite:
                espera = next((f" (ninguém assinou {li['topico']})" for li in
                               reversed(self.linhas) if li.get("diario") == "espera"), "")
                raise TimeoutError(f"o ensaio não disse o esperado em {prazo_s:g} s{espera}")
            await asyncio.sleep(0.005)

    def pedidos_de(self, metodo: str) -> list[dict[str, Any]]:
        return [li["params"] for li in self.linhas if li.get("pedido") == metodo]

    def recusas_de(self, metodo: str) -> list[dict[str, Any]]:
        return [li for li in self.linhas if li.get("pedido") == metodo and not li["aceito"]]

    async def evento(self, **campos: Any) -> None:
        self._ditos += 1
        numero = self._ditos
        with open(self._eventos, "a", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(campos) + "\n")
        dito = await self.esperar(lambda li: li.get("evento") == numero)
        if dito["recusa"]:
            raise ValueError(dito["recusa"])

    async def apertar(self, uniq: str, botao: str, apertado: bool = True) -> None:
        await self.evento(uniq=uniq, botao=botao, apertado=apertado)

    async def mover(self, uniq: str, giro: list[float], acel: list[float]) -> None:
        await self.evento(uniq=uniq, giro=giro, acel=acel)

    async def entregar(self, uniq: str, secao: str, modo: str | None = None) -> None:
        await self.evento(uniq=uniq, secao=secao, modo=modo or f"extensao:{self.id}")


PACOTE_DO_HEFESTO = "hefesto_dualsense4unix"
A_PORTA_DO_KIT = "hefesto_dualsense4unix.mods.kit"
_FORA_DA_FRONTEIRA = frozenset({"__pycache__", "venv", "node_modules", "build", "dist"})
_IMPORTA_PELO_NOME = frozenset({"import_module", "__import__", "importorskip"})


@dataclass(frozen=True)
class ImportacaoDeDentro:
    arquivo: str
    linha: int
    modulo: str

    def __str__(self) -> str:
        return f"{self.arquivo}:{self.linha} {self.modulo}"


def _de_dentro(modulo: str) -> bool:
    if modulo != PACOTE_DO_HEFESTO and not modulo.startswith(f"{PACOTE_DO_HEFESTO}."):
        return False
    return modulo != A_PORTA_DO_KIT and not modulo.startswith(f"{A_PORTA_DO_KIT}.")


def _modulos_do_no(no: ast.AST) -> list[str]:
    if isinstance(no, ast.Import):
        return [apelido.name for apelido in no.names]
    if isinstance(no, ast.ImportFrom):
        if no.level or not no.module:
            return []
        if A_PORTA_DO_KIT.startswith(f"{no.module}."):
            return [f"{no.module}.{apelido.name}" for apelido in no.names]
        return [no.module]
    if isinstance(no, ast.Call) and no.args:
        nome = no.func.attr if isinstance(no.func, ast.Attribute) else getattr(no.func, "id", "")
        primeiro = no.args[0]
        if nome in _IMPORTA_PELO_NOME and isinstance(primeiro, ast.Constant) \
                and isinstance(primeiro.value, str):
            return [primeiro.value]
    return []


def importacoes_de_dentro(pasta: str | Path) -> list[ImportacaoDeDentro]:
    raiz = Path(pasta)
    achadas: list[ImportacaoDeDentro] = []
    for onde, pastas, arquivos in os.walk(raiz):
        pastas[:] = sorted(
            p for p in pastas if not p.startswith(".") and p not in _FORA_DA_FRONTEIRA
            and not os.path.exists(os.path.join(onde, p, "pyvenv.cfg")))
        for nome in sorted(arquivos):
            if not nome.endswith(".py"):
                continue
            caminho = Path(onde) / nome
            try:
                arvore = ast.parse(caminho.read_bytes(), filename=str(caminho))
            except (OSError, SyntaxError, ValueError):
                continue
            relativo = caminho.relative_to(raiz).as_posix()
            for no in ast.walk(arvore):
                linha = getattr(no, "lineno", 0)
                achadas.extend(ImportacaoDeDentro(relativo, linha, modulo)
                               for modulo in _modulos_do_no(no) if _de_dentro(modulo))
    return sorted(achadas, key=lambda a: (a.arquivo, a.linha, a.modulo))


def rodar(principal: Callable[[Ambiente], Coroutine[Any, Any, Any]]) -> int:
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
    if sys.argv[1:] == ["versao"]:
        print(VERSAO_DO_KIT)
        raise SystemExit(0)
    if sys.argv[1:2] == ["fronteira"] and len(sys.argv) <= 3:
        achadas = importacoes_de_dentro(sys.argv[2] if len(sys.argv) == 3 else ".")
        for achada in achadas:
            print(f"importa o Hefesto por dentro: {achada}")
        raise SystemExit(1 if achadas else 0)
    diario("uso: `python3 hefesto_mod.py versao` ou `python3 hefesto_mod.py fronteira [pasta]`")
    raise SystemExit(2)
