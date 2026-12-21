from __future__ import annotations

import contextlib
import ctypes
import ctypes.util
import errno
import json
import logging
import math
import os
import re
import secrets
import selectors
import signal
import socket
import struct
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger("hefesto_dualsense4unix.integrations.leitor_do_estado")

HZ_MAXIMO = 30
ENTRADAS_POR_RECEITA = 64
ELOS_DA_CADEIA = 8
TIPOS: dict[str, str] = {
    "i8": "<b", "u8": "<B", "i16": "<h", "u16": "<H", "i32": "<i", "u32": "<I",
    "i64": "<q", "u64": "<Q", "f32": "<f", "f64": "<d",
}
COMPARACOES = ("igual", "subiu", "desceu", "nao_mudou")
TETO_DA_VARREDURA = 256 * 1024 * 1024
BLOCO_DA_VARREDURA = 1024 * 1024
CANDIDATOS_GUARDADOS = 1_000_000
NOME_DA_ENTRADA = re.compile(r"^[a-z][a-z0-9_]{0,31}\Z")
NOME_DO_MODULO = re.compile(r"^[\w.-]{1,120}\Z")
TOPICO_DA_MEMORIA = "jogo.memoria"
ANTICHEAT = Path(__file__).with_name("anticheat_conhecido.json")
SOQUETE_DO_LEITOR = "leitor-do-estado.sock"
ARQUIVO_DAS_CHAVES = "memoria_dos_jogos.json"
VARIAVEL_DO_JOGO = "HEFESTO_JOGO"
TETO_DO_PEDIDO = 256 * 1024
FORMATO_DA_PONTE = b"HP1"
TAMANHO_DO_REGISTRO = 1024
PONTE_CALADA_S = 1.5
PASTA_DA_PONTE_NO_PREFIXO = ("pfx", "drive_c", "users", "steamuser", "AppData", "Local", "Temp")
ARQUIVO_DA_PONTE = "hefesto-ponte-{appid}.txt"


class LeituraRecusadaError(Exception):
    def __init__(self, frase: str) -> None:
        super().__init__(frase)
        self.frase = frase


class AvisoDoAnticheatError(LeituraRecusadaError):
    ...


@dataclass(frozen=True)
class Entrada:
    nome: str
    modulo: str
    cadeia: tuple[int, ...]
    tipo: str
    hz: float
    ponte: str = ""


def entradas_da_receita(lista: Sequence[Mapping[str, Any]]) -> tuple[Entrada, ...]:
    if not isinstance(lista, Sequence) or not lista or len(lista) > ENTRADAS_POR_RECEITA:
        raise LeituraRecusadaError(
            f"A receita declara de 1 a {ENTRADAS_POR_RECEITA} valores para ler.")
    entradas = []
    for linha in lista:
        if isinstance(linha, Mapping) and "ponte" in linha:
            entradas.append(_entrada_da_ponte(linha))
            continue
        try:
            nome = str(linha["nome"])
            modulo = str(linha.get("modulo") or "")
            cadeia = tuple(int(x) for x in linha["cadeia_de_ponteiros"])
            tipo = str(linha["tipo"])
            hz = float(linha.get("hz", HZ_MAXIMO))
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise LeituraRecusadaError("Uma linha da receita não tem a forma declarada.") from exc
        if not NOME_DA_ENTRADA.match(nome):
            raise LeituraRecusadaError(f"O nome «{nome}» não serve para um valor da receita.")
        if tipo not in TIPOS:
            raise LeituraRecusadaError(f"O tipo «{tipo}» não é um dos que o leitor conhece.")
        if not 1 <= len(cadeia) <= ELOS_DA_CADEIA or any(x < 0 for x in cadeia):
            raise LeituraRecusadaError(f"A cadeia de «{nome}» precisa de 1 a 8 deslocamentos.")
        if not 0 < hz <= HZ_MAXIMO:
            raise LeituraRecusadaError(f"«{nome}» pede mais de {HZ_MAXIMO} leituras por segundo.")
        entradas.append(Entrada(nome, modulo, cadeia, tipo, hz))
    if len({e.nome for e in entradas}) != len(entradas):
        raise LeituraRecusadaError("A receita repete um nome.")
    return tuple(entradas)


def _entrada_da_ponte(linha: Mapping[str, Any]) -> Entrada:
    try:
        nome = str(linha["nome"])
        ponte = str(linha["ponte"])
        hz = float(linha.get("hz", HZ_MAXIMO))
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise LeituraRecusadaError("Uma linha da receita não tem a forma declarada.") from exc
    if not NOME_DA_ENTRADA.match(nome):
        raise LeituraRecusadaError(f"O nome «{nome}» não serve para um valor da receita.")
    if not NOME_DA_ENTRADA.match(ponte):
        raise LeituraRecusadaError(f"A ponte «{ponte}» não serve para um valor da receita.")
    if "cadeia_de_ponteiros" in linha or linha.get("modulo"):
        raise LeituraRecusadaError(f"«{nome}» lê a ponte ou a memória, não as duas.")
    if not 0 < hz <= HZ_MAXIMO:
        raise LeituraRecusadaError(f"«{nome}» pede mais de {HZ_MAXIMO} leituras por segundo.")
    return Entrada(nome, "", (), "f64", hz, ponte)


def caminho_da_caixa(ambiente: Mapping[str, str]) -> Path | None:
    prefixo = str(ambiente.get("STEAM_COMPAT_DATA_PATH") or "")
    appid = str(ambiente.get("SteamAppId") or "")
    if not prefixo or not appid.isdigit() or appid == "0":
        return None
    return Path(prefixo).joinpath(*PASTA_DA_PONTE_NO_PREFIXO,
                                  ARQUIVO_DA_PONTE.format(appid=appid))


def ler_registro_da_ponte(bruto: bytes) -> tuple[int, dict[str, float]] | None:
    linha = bruto.split(b"\n", 1)[0].rstrip(b" \r\x00")
    partes = linha.split(b"|")
    if len(partes) != 5 or partes[0] != FORMATO_DA_PONTE or partes[1] != partes[4]:
        return None
    try:
        numero = int(partes[1])
        int(partes[2])
        corpo = partes[3].decode("ascii")
    except (ValueError, UnicodeDecodeError):
        return None
    valores: dict[str, float] = {}
    for par in filter(None, corpo.split(";")):
        nome, igual, texto = par.partition("=")
        if not igual or not NOME_DA_ENTRADA.match(nome) or nome in valores:
            return None
        try:
            valor = float(texto)
        except ValueError:
            return None
        if not math.isfinite(valor) or len(valores) >= ENTRADAS_POR_RECEITA:
            return None
        valores[nome] = valor
    return numero, valores


class CaixaPostal:
    def __init__(self, caminho: Path, *, relogio: Callable[[], float] = time.monotonic) -> None:
        self.caminho = caminho
        self._relogio = relogio
        self._desde = -math.inf
        self._valores: dict[str, float] = {}
        antes = ler_registro_da_ponte(self._bruto())
        self._numero: int | None = antes[0] if antes is not None else None

    def _bruto(self) -> bytes:
        try:
            descritor = os.open(self.caminho, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return b""
        try:
            return os.read(descritor, TAMANHO_DO_REGISTRO)
        except OSError:
            return b""
        finally:
            os.close(descritor)

    def ler(self) -> dict[str, float]:
        agora = self._relogio()
        registro = ler_registro_da_ponte(self._bruto())
        if registro is not None and registro[0] != self._numero:
            self._numero, self._valores = registro
            self._desde = agora
        if agora - self._desde >= PONTE_CALADA_S:
            return {}
        return dict(self._valores)


class _IoVec(ctypes.Structure):
    _fields_ = [("iov_base", ctypes.c_void_p), ("iov_len", ctypes.c_size_t)]


_LIBC: Any = None


def _libc() -> Any:
    global _LIBC
    if _LIBC is None:
        _LIBC = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
        _LIBC.process_vm_readv.restype = ctypes.c_ssize_t
        _LIBC.process_vm_readv.argtypes = [
            ctypes.c_int, ctypes.POINTER(_IoVec), ctypes.c_ulong,
            ctypes.POINTER(_IoVec), ctypes.c_ulong, ctypes.c_ulong]
    return _LIBC


def ler_bytes(pid: int, endereco: int, tamanho: int) -> bytes:
    destino = ctypes.create_string_buffer(tamanho)
    local = _IoVec(ctypes.cast(destino, ctypes.c_void_p), tamanho)
    remoto = _IoVec(ctypes.c_void_p(endereco), tamanho)
    lidos = _libc().process_vm_readv(pid, ctypes.byref(local), 1, ctypes.byref(remoto), 1, 0)
    if lidos == tamanho:
        return destino.raw
    erro = ctypes.get_errno()
    if erro == errno.EPERM:
        raise LeituraRecusadaError("O jogo não nasceu do leitor: o sistema recusa a leitura.")
    if erro == errno.ESRCH:
        raise LeituraRecusadaError("O jogo fechou.")
    raise LeituraRecusadaError("O endereço declarado está fora da memória do jogo.")


def base_do_modulo(pid: int, modulo: str) -> int:
    if not modulo:
        return 0
    try:
        linhas = Path(f"/proc/{pid}/maps").read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise LeituraRecusadaError("O jogo fechou.") from exc
    for linha in linhas.splitlines():
        partes = linha.split(maxsplit=5)
        if len(partes) == 6 and Path(partes[5]).name == modulo and int(partes[2], 16) == 0:
            return int(partes[0].split("-")[0], 16)
    raise LeituraRecusadaError(f"O módulo «{modulo}» não está carregado no jogo.")


def faixa_do_modulo(pid: int, modulo: str) -> tuple[int, int]:
    base = base_do_modulo(pid, modulo)
    cabeca = ler_bytes(pid, base, 0x400)
    deslocamento_pe = struct.unpack_from("<I", cabeca, 0x3C)[0] if cabeca[:2] == b"MZ" else -1
    if not 0 <= deslocamento_pe <= len(cabeca) - 0x54 or (
            cabeca[deslocamento_pe:deslocamento_pe + 4] != b"PE\0\0"):
        raise LeituraRecusadaError(f"O módulo «{modulo}» não tem o cabeçalho de um executável.")
    tamanho = struct.unpack_from("<I", cabeca, deslocamento_pe + 0x50)[0]
    return base, base + tamanho


def resolver(pid: int, entrada: Entrada) -> int:
    endereco = base_do_modulo(pid, entrada.modulo) + entrada.cadeia[0]
    for deslocamento in entrada.cadeia[1:]:
        endereco = struct.unpack("<Q", ler_bytes(pid, endereco, 8))[0] + deslocamento
    return endereco


def ler_valor(pid: int, entrada: Entrada) -> int | float:
    formato = TIPOS[entrada.tipo]
    bruto = ler_bytes(pid, resolver(pid, entrada), struct.calcsize(formato))
    valor: int | float = struct.unpack(formato, bruto)[0]
    return valor


def conferir_buildid(atual: str | int | None, faixa: Mapping[str, Any] | None) -> None:
    if not faixa:
        return
    try:
        menor, maior = (None if faixa.get(k) is None else int(faixa[k]) for k in ("min", "max"))
    except (TypeError, ValueError, OverflowError) as exc:
        raise LeituraRecusadaError(
            "A faixa de versões da receita não tem a forma declarada.") from exc
    try:
        numero = int(str(atual))
    except ValueError as exc:
        raise LeituraRecusadaError("A versão do jogo não se leu; a receita não vale.") from exc
    if (menor is not None and numero < menor) or (maior is not None and numero > maior):
        raise LeituraRecusadaError(
            f"A versão do jogo ({numero}) está fora da faixa da receita; nada se lê.")


def anticheat_do_jogo(pasta: Path | None, appid: str | None = None,
                      lista: Path = ANTICHEAT) -> str:
    dados = json.loads(lista.read_text(encoding="utf-8"))
    por_appid: Mapping[str, str] = dados.get("por_appid") or {}
    if appid and str(appid) in por_appid:
        return str(por_appid[str(appid)])
    if pasta is None or not pasta.is_dir():
        return ""
    marcadores: Mapping[str, Sequence[str]] = dados.get("marcadores") or {}
    nomes = {p.name.lower() for p in _arquivos_rasos(pasta)}
    for anticheat, achados in marcadores.items():
        if any(m.lower() in nomes for m in achados):
            return str(anticheat)
    return ""


def _arquivos_rasos(pasta: Path, fundo: int = 3) -> Iterable[Path]:
    raiz = len(pasta.parts)
    vistos = 0
    for atual, pastas, arquivos in os.walk(pasta):
        for nome in (*pastas, *arquivos):
            vistos += 1
            if vistos > 20_000:
                return
            yield Path(atual) / nome
        if len(Path(atual).parts) - raiz >= fundo:
            pastas.clear()


class ChavesDaMemoria:
    def __init__(self, arquivo: Path) -> None:
        self.arquivo = arquivo

    def _ler(self) -> dict[str, dict[str, Any]]:
        try:
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {str(k): dict(v) for k, v in dados.items() if isinstance(v, dict)}

    def ligada(self, jogo: str) -> bool:
        return bool(self._ler().get(jogo, {}).get("ligada"))

    def liberada(self, jogo: str, anticheat: str) -> bool:
        registro = self._ler().get(jogo, {})
        return bool(registro.get("ligada")) and (
            not anticheat or registro.get("anticheat") == anticheat)

    def carregadores(self) -> dict[str, str]:
        return {jogo: str(r["carregador"]) for jogo, r in self._ler().items()
                if r.get("ligada") and isinstance(r.get("carregador"), str) and r["carregador"]}

    def gravar(self, jogo: str, ligada: bool, *, anticheat: str = "",
               aviso_visto: bool = False, carregador: str = "") -> None:
        if ligada and anticheat and not aviso_visto:
            raise AvisoDoAnticheatError(
                f"Este jogo usa {anticheat}: ler a memória dele pode pôr a conta em risco.")
        dados = self._ler()
        dados[jogo] = {"ligada": bool(ligada), "anticheat": anticheat}
        if ligada and carregador:
            dados[jogo]["carregador"] = carregador
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        provisorio = self.arquivo.with_suffix(".tmp")
        provisorio.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
        os.replace(provisorio, self.arquivo)


class Leitor:
    def __init__(self, pid: int, entradas: Sequence[Entrada], *, chave_ligada: bool,
                 buildid: str | int | None = None,
                 faixa: Mapping[str, Any] | None = None,
                 relogio: Callable[[], float] = time.monotonic,
                 caixa: CaixaPostal | None = None) -> None:
        if not chave_ligada:
            raise LeituraRecusadaError("A chave da memória deste jogo está desligada.")
        conferir_buildid(buildid, faixa)
        self.pid = pid
        self.entradas = tuple(entradas)
        self.caixa = caixa
        self._relogio = relogio
        self._ultima: dict[str, float] = {}

    def ler(self) -> dict[str, Any]:
        agora = self._relogio()
        valores: dict[str, Any] = {}
        da_ponte: dict[str, float] | None = None
        for entrada in self.entradas:
            if agora - self._ultima.get(entrada.nome, -1e9) < 1.0 / entrada.hz:
                continue
            self._ultima[entrada.nome] = agora
            if entrada.ponte:
                if da_ponte is None:
                    da_ponte = self.caixa.ler() if self.caixa is not None else {}
                valores[entrada.nome] = da_ponte.get(entrada.ponte)
                continue
            try:
                valores[entrada.nome] = ler_valor(self.pid, entrada)
            except LeituraRecusadaError as exc:
                if exc.frase == "O jogo fechou.":
                    raise
                valores[entrada.nome] = None
        valores["t"] = agora
        return valores


def valor_do_tipo(tipo: str, valor: Any) -> int | float | None:
    if valor is None:
        return None
    if not isinstance(valor, int | float) or isinstance(valor, bool):
        raise LeituraRecusadaError(f"O valor do pedido não é um número do tipo «{tipo}».")
    try:
        struct.pack(TIPOS[tipo], valor)
    except (struct.error, OverflowError) as exc:
        raise LeituraRecusadaError(f"O valor {valor} não cabe no tipo «{tipo}».") from exc
    return valor


def _regioes_gravaveis(pid: int) -> list[tuple[int, int]]:
    regioes = []
    try:
        linhas = Path(f"/proc/{pid}/maps").read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise LeituraRecusadaError("O jogo fechou.") from exc
    for linha in linhas.splitlines():
        partes = linha.split()
        if len(partes) < 5 or not partes[1].startswith("rw"):
            continue
        if len(partes) == 6 and partes[5].startswith("[v"):
            continue
        inicio, fim = (int(x, 16) for x in partes[0].split("-"))
        regioes.append((inicio, fim))
    return regioes


class Varredura:
    def __init__(self, pid: int, tipo: str, *, chave_ligada: bool,
                 valor: int | float | None = None, modulo: str = "") -> None:
        if not chave_ligada:
            raise LeituraRecusadaError("A chave da memória deste jogo está desligada.")
        if tipo not in TIPOS:
            raise LeituraRecusadaError(f"O tipo «{tipo}» não é um dos que o leitor conhece.")
        if modulo and not NOME_DO_MODULO.match(modulo):
            raise LeituraRecusadaError(f"O módulo «{modulo}» não tem a forma de um arquivo.")
        valor = valor_do_tipo(tipo, valor)
        self.pid = pid
        self.modulo = modulo
        self.tipo = tipo
        self.token = secrets.token_hex(8)
        self._formato = TIPOS[tipo]
        self._passo = struct.calcsize(self._formato)
        self._candidatos: dict[int, int | float] = {}
        self._comecar(valor)

    def _guardar(self, endereco: int, bloco: bytes, valor: int | float | None) -> None:
        if valor is not None:
            agulha = struct.pack(self._formato, valor)
            achado = bloco.find(agulha)
            while achado >= 0:
                if achado % self._passo == 0:
                    if len(self._candidatos) >= CANDIDATOS_GUARDADOS:
                        raise LeituraRecusadaError(
                            "Candidatos de mais para guardar: comece por um valor menos comum.")
                    self._candidatos[endereco + achado] = valor
                achado = bloco.find(agulha, achado + 1)
            return
        util = len(bloco) - len(bloco) % self._passo
        if len(self._candidatos) + util // self._passo > CANDIDATOS_GUARDADOS:
            raise LeituraRecusadaError(
                "Candidatos de mais para guardar: comece por um valor conhecido.")
        for i, (lido,) in enumerate(struct.iter_unpack(self._formato, bloco[:util])):
            self._candidatos[endereco + i * self._passo] = lido

    def _regioes(self) -> list[tuple[int, int]]:
        regioes = _regioes_gravaveis(self.pid)
        if not self.modulo:
            return regioes
        de, ate = faixa_do_modulo(self.pid, self.modulo)
        return [(max(inicio, de), min(fim, ate)) for inicio, fim in regioes
                if inicio < ate and fim > de]

    def _comecar(self, valor: int | float | None) -> None:
        lidos = 0
        for inicio, fim in self._regioes():
            endereco = inicio
            while endereco < fim and lidos < TETO_DA_VARREDURA:
                tamanho = min(BLOCO_DA_VARREDURA, fim - endereco)
                try:
                    bloco = ler_bytes(self.pid, endereco, tamanho)
                except LeituraRecusadaError as exc:
                    if exc.frase != "O endereço declarado está fora da memória do jogo.":
                        raise
                    break
                lidos += tamanho
                self._guardar(endereco, bloco, valor)
                endereco += tamanho

    @property
    def contagem(self) -> int:
        return len(self._candidatos)

    def refinar(self, comparacao: str, valor: int | float | None = None) -> int:
        if comparacao not in COMPARACOES:
            raise LeituraRecusadaError(f"A comparação «{comparacao}» não existe.")
        valor = valor_do_tipo(self.tipo, valor)
        if comparacao == "igual" and valor is None:
            raise LeituraRecusadaError("A comparação «igual» pede o valor.")
        ficam: dict[int, int | float] = {}
        for endereco, antes in self._candidatos.items():
            try:
                agora = struct.unpack(self._formato,
                                      ler_bytes(self.pid, endereco, self._passo))[0]
            except LeituraRecusadaError as exc:
                if exc.frase == "O jogo fechou.":
                    raise
                continue
            if ((comparacao == "igual" and agora == valor)
                    or (comparacao == "subiu" and agora > antes)
                    or (comparacao == "desceu" and agora < antes)
                    or (comparacao == "nao_mudou" and agora == antes)):
                ficam[endereco] = agora
        self._candidatos = ficam
        return self.contagem

    def resumo(self) -> dict[str, Any]:
        return {"token": self.token, "contagem": self.contagem}

    def endereco(self) -> int:
        if self.contagem != 1:
            raise LeituraRecusadaError(
                f"Sobram {self.contagem} candidatos; o endereço sai quando sobra um.")
        return next(iter(self._candidatos))


def caminho_do_soquete(ambiente: Mapping[str, str] | None = None) -> Path:
    env = os.environ if ambiente is None else ambiente
    base = env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(base) / "hefesto-dualsense4unix" / SOQUETE_DO_LEITOR


def arquivo_das_chaves(ambiente: Mapping[str, str] | None = None) -> Path:
    env = os.environ if ambiente is None else ambiente
    base = env.get("XDG_CONFIG_HOME") or str(Path(env.get("HOME") or Path.home()) / ".config")
    return Path(base) / "hefesto-dualsense4unix" / ARQUIVO_DAS_CHAVES


def jogo_do_ambiente(ambiente: Mapping[str, str]) -> str:
    appid = str(ambiente.get("SteamAppId") or "")
    if appid.isdigit() and appid != "0":
        return f"steam_app_{appid}"
    jogo = str(ambiente.get(VARIAVEL_DO_JOGO) or "")
    return jogo if jogo.startswith("jogo:") else ""


def buildid_do_ambiente(ambiente: Mapping[str, str]) -> str | None:
    appid = str(ambiente.get("SteamAppId") or "")
    pasta = ambiente.get("STEAM_COMPAT_INSTALL_PATH") or ""
    if not appid.isdigit() or not pasta:
        return None
    manifesto = Path(pasta).parent.parent / f"appmanifest_{appid}.acf"
    try:
        achado = re.search(r'"buildid"\s+"(\d+)"', manifesto.read_text(encoding="utf-8",
                                                                     errors="replace"))
    except OSError:
        return None
    return achado.group(1) if achado else None


def descendentes(raiz: int) -> list[int]:
    pais: dict[int, int] = {}
    for entrada in Path("/proc").iterdir():
        if not entrada.name.isdigit():
            continue
        try:
            estado = (entrada / "stat").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        campos = estado[estado.rfind(")") + 2:].split()
        if len(campos) > 1 and campos[1].isdigit():
            pais[int(entrada.name)] = int(campos[1])
    achados = []
    for pid in sorted(pais):
        atual, passos = pid, 0
        while atual in pais and atual != raiz and passos < 64:
            atual, passos = pais[atual], passos + 1
        if atual == raiz and pid != raiz:
            achados.append(pid)
    return achados


def _memoria_residente(pid: int) -> int:
    try:
        for linha in Path(f"/proc/{pid}/status").read_text(encoding="utf-8").splitlines():
            if linha.startswith("VmRSS:"):
                return int(linha.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return 0


def processo_do_jogo(raiz: int, modulo: str = "") -> int:
    candidatos = descendentes(raiz) or [raiz]
    if modulo:
        for pid in reversed(candidatos):
            with contextlib.suppress(LeituraRecusadaError):
                base_do_modulo(pid, modulo)
                return pid
    return max(candidatos, key=_memoria_residente)


class ServicoDoLeitor:
    VARREDURAS = 4

    def __init__(self, pid: int, jogo: str, chaves: ChavesDaMemoria, *,
                 buildid: str | None = None, pasta: Path | None = None,
                 caixa: CaixaPostal | None = None) -> None:
        self.pid = pid
        self.jogo = jogo
        self.chaves = chaves
        self.buildid = buildid
        self.pasta = pasta
        self.caixa = caixa
        self._leitores: dict[str, Leitor] = {}
        self._varreduras: dict[str, Varredura] = {}

    def _ligada(self) -> bool:
        return bool(self.jogo) and self.chaves.ligada(self.jogo)

    def atender(self, pedido: Mapping[str, Any]) -> dict[str, Any]:
        try:
            return self._atender(pedido)
        except LeituraRecusadaError as exc:
            return {"recusa": exc.frase}
        except Exception:
            logger.warning("pedido «%s» recusado pelo leitor", pedido.get("verbo"),
                           exc_info=True)
            return {"recusa": "O pedido não tem a forma declarada."}

    def _atender(self, pedido: Mapping[str, Any]) -> dict[str, Any]:
        verbo = pedido.get("verbo")
        if not self._ligada():
            self._leitores.clear()
            self._varreduras.clear()
            raise LeituraRecusadaError("A chave da memória deste jogo está desligada.")
        if verbo == "ler":
            entradas = entradas_da_receita(pedido.get("entradas") or ())
            faixa = pedido.get("faixa") if isinstance(pedido.get("faixa"), Mapping) else None
            marca = json.dumps([pedido.get("entradas"), faixa], sort_keys=True, default=str)
            leitor = self._leitores.get(marca)
            if leitor is None:
                modulo = next((e.modulo for e in entradas if e.modulo), "")
                alvo = processo_do_jogo(self.pid, modulo)
                leitor = Leitor(alvo, entradas, chave_ligada=True, buildid=self.buildid,
                                faixa=faixa, caixa=self.caixa)
                self._leitores = {marca: leitor}
            try:
                return {"valores": leitor.ler()}
            except LeituraRecusadaError:
                self._leitores.clear()
                raise
        if verbo == "varrer":
            modulo = str(pedido.get("modulo") or "")
            varredura = Varredura(processo_do_jogo(self.pid, modulo), str(pedido.get("tipo")),
                                  chave_ligada=True, valor=pedido.get("valor"), modulo=modulo)
            while len(self._varreduras) >= self.VARREDURAS:
                self._varreduras.pop(next(iter(self._varreduras)))
            self._varreduras[varredura.token] = varredura
            return varredura.resumo()
        if verbo == "refinar":
            varredura_achada = self._varreduras.get(str(pedido.get("token")))
            if varredura_achada is None:
                raise LeituraRecusadaError("Essa varredura não existe mais.")
            varredura_achada.refinar(str(pedido.get("comparacao")), pedido.get("valor"))
            resumo = varredura_achada.resumo()
            if varredura_achada.contagem == 1:
                resumo["endereco"] = varredura_achada.endereco()
            return resumo
        raise LeituraRecusadaError(f"O pedido «{verbo}» não existe.")


def _abrir_o_soquete(caminho: Path) -> socket.socket:
    caminho.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with contextlib.suppress(FileNotFoundError):
        caminho.unlink()
    servidor = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    antiga = os.umask(0o177)
    try:
        servidor.bind(str(caminho))
    finally:
        os.umask(antiga)
    servidor.listen(4)
    servidor.setblocking(False)
    return servidor


def _responder(cliente: socket.socket, buffers: dict[socket.socket, bytes],
               servico: ServicoDoLeitor) -> bool:
    try:
        pedaco = cliente.recv(65536)
    except (BlockingIOError, InterruptedError):
        return True
    except OSError:
        return False
    if not pedaco:
        return False
    buffers[cliente] = buffers.get(cliente, b"") + pedaco
    if len(buffers[cliente]) > TETO_DO_PEDIDO:
        return False
    while b"\n" in buffers[cliente]:
        linha, buffers[cliente] = buffers[cliente].split(b"\n", 1)
        try:
            pedido = json.loads(linha.decode("utf-8") or "null")
        except (UnicodeDecodeError, ValueError):
            pedido = None
        resposta = (servico.atender(pedido) if isinstance(pedido, dict)
                    else {"recusa": "O pedido não tem a forma declarada."})
        try:
            cliente.setblocking(True)
            cliente.sendall(json.dumps(resposta, ensure_ascii=False).encode("utf-8") + b"\n")
            cliente.setblocking(False)
        except OSError:
            return False
    return True


ESPERA_SEM_PIDFD_S = 0.25
_FIM_DO_FILHO = object()


def _ouvir_o_fim(espera: selectors.BaseSelector, filho: int) -> int | None:
    try:
        pidfd = os.pidfd_open(filho)
    except (AttributeError, OSError) as erro:
        logger.debug("sem pidfd para o jogo (%s): a espera pergunta a cada 0,25 s", erro)
        return None
    espera.register(pidfd, selectors.EVENT_READ, _FIM_DO_FILHO)
    return pidfd


def _atender_enquanto_vive(filho: int, servico: ServicoDoLeitor, caminho: Path) -> int:
    servidor = _abrir_o_soquete(caminho)
    clientes: dict[socket.socket, bytes] = {}
    espera = selectors.DefaultSelector()
    espera.register(servidor, selectors.EVENT_READ, servidor)
    pidfd = _ouvir_o_fim(espera, filho)
    prazo = None if pidfd is not None else ESPERA_SEM_PIDFD_S
    try:
        while True:
            pid, status = os.waitpid(filho, os.WNOHANG)
            if pid == filho:
                return os.waitstatus_to_exitcode(status)
            for chave, _ in espera.select(prazo):
                pronto: socket.socket = chave.data
                if chave.data is _FIM_DO_FILHO:
                    continue
                if pronto is servidor:
                    with contextlib.suppress(BlockingIOError, InterruptedError):
                        cliente, _ = servidor.accept()
                        cliente.setblocking(False)
                        clientes[cliente] = b""
                        espera.register(cliente, selectors.EVENT_READ, cliente)
                elif not _responder(pronto, clientes, servico):
                    clientes.pop(pronto, None)
                    espera.unregister(pronto)
                    pronto.close()
    finally:
        espera.close()
        if pidfd is not None:
            os.close(pidfd)
        for cliente in clientes:
            cliente.close()
        servidor.close()
        with contextlib.suppress(OSError):
            if caminho.is_socket():
                caminho.unlink()


def _ser_pai(argv: Sequence[str], ambiente: Mapping[str, str] | None = None) -> int:
    env = os.environ if ambiente is None else ambiente
    jogo = jogo_do_ambiente(env)
    os.environ.pop(VARIAVEL_DO_JOGO, None)
    chaves = ChavesDaMemoria(arquivo_das_chaves(env))
    pasta = env.get("STEAM_COMPAT_INSTALL_PATH")
    sem_pasta = jogo.startswith("jogo:")
    try:
        liberada = bool(jogo) and not sem_pasta and chaves.liberada(jogo, anticheat_do_jogo(
            Path(pasta) if pasta else None, jogo.removeprefix("steam_app_")))
    except (OSError, ValueError):
        liberada = False
    if not liberada:
        if sem_pasta and chaves.ligada(jogo):
            logger.warning("leitor_sem_pasta_do_jogo: %s (anticheat «não sei»)", jogo)
        os.execvp(argv[0], list(argv))
    caminho_da_ponte = caminho_da_caixa(env)
    caixa = CaixaPostal(caminho_da_ponte) if caminho_da_ponte else None
    filho = os.fork()
    if filho == 0:
        try:
            os.execvp(argv[0], list(argv))
        finally:
            os._exit(127)
    for sinal in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sinal, lambda numero, _quadro: os.kill(filho, numero))
    servico = ServicoDoLeitor(filho, jogo, chaves, buildid=buildid_do_ambiente(env),
                              pasta=Path(pasta) if pasta else None, caixa=caixa)
    try:
        return _atender_enquanto_vive(filho, servico, caminho_do_soquete(env))
    except OSError:
        _, status = os.waitpid(filho, 0)
        return os.waitstatus_to_exitcode(status)


def main(args: Sequence[str] | None = None) -> int:
    resto = list(sys.argv[1:] if args is None else args)
    if resto[:2] != ["--pai", "--"] or len(resto) < 3:
        print("uso: leitor_do_estado --pai -- <comando do jogo>", file=sys.stderr)
        return 2
    return _ser_pai(resto[2:])


__all__ = [
    "ARQUIVO_DA_PONTE",
    "CANDIDATOS_GUARDADOS",
    "COMPARACOES",
    "HZ_MAXIMO",
    "SOQUETE_DO_LEITOR",
    "TIPOS",
    "TOPICO_DA_MEMORIA",
    "VARIAVEL_DO_JOGO",
    "AvisoDoAnticheatError",
    "CaixaPostal",
    "ChavesDaMemoria",
    "Entrada",
    "Leitor",
    "LeituraRecusadaError",
    "ServicoDoLeitor",
    "Varredura",
    "anticheat_do_jogo",
    "arquivo_das_chaves",
    "base_do_modulo",
    "buildid_do_ambiente",
    "caminho_da_caixa",
    "caminho_do_soquete",
    "conferir_buildid",
    "descendentes",
    "entradas_da_receita",
    "faixa_do_modulo",
    "jogo_do_ambiente",
    "ler_bytes",
    "ler_registro_da_ponte",
    "ler_valor",
    "processo_do_jogo",
    "resolver",
    "valor_do_tipo",
]

if __name__ == "__main__":
    raise SystemExit(main())
