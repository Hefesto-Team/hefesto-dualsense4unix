from __future__ import annotations

import glob
import importlib
import json
import os
import socket
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bancada.contrato import Cenario, Leitura
from bancada.corpo import obedece_aos_bytes

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar
from hefesto_dualsense4unix.core.led_control import player_led_pattern
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

CRC = 4
DEGRAUS = {0x32: 142, 0x33: 206, 0x34: 270, 0x35: 334, 0x36: 398, 0x37: 462, 0x38: 526, 0x39: 547}
BLOCO_ESTADO, BLOCO_HAPTICA = 0x10, 0x12
BLOCO_PRESENTE, BLOCO_DUPLO, TIPO_DO_BLOCO = 0x80, 0x40, 0x3F
MARCA_DO_SDL = 0x02
MUDO = {0: "apagada", 1: "acesa", 2: "piscando", 3: "piscando-lento"}
JANELA_DO_DOBRO_S = 0.03
INTERVALO_DO_SERVICO_S = 0.25
ATRASO_DA_FILA_S = 2.0


class SaidaRecusadaError(ValueError):
    pass


@dataclass(frozen=True)
class Saida:
    transporte: str
    common: bytes = b""
    haptica: bytes = b""


def _crc_confere(dados: bytes) -> bool:
    return rep.bt_crc32(dados[:-CRC], seed=rep.BT_CRC_SEED) == int.from_bytes(dados[-CRC:], "little")


def _dos_blocos(dados: bytes) -> Saida:
    common, haptica, pos, fim = b"", b"", 2, len(dados) - CRC
    if dados[2] == rep.BT_TAG:
        common, pos = dados[3 : 3 + rep.COMMON_LEN], 3 + rep.COMMON_LEN
    while pos + 2 <= fim and dados[pos] & BLOCO_PRESENTE:
        tamanho = dados[pos + 1] * (2 if dados[pos] & BLOCO_DUPLO else 1)
        corpo = dados[pos + 2 : pos + 2 + tamanho]
        if pos + 2 + tamanho > fim:
            raise SaidaRecusadaError(f"o bloco 0x{dados[pos]:02x} passa do fim do relatório")
        if dados[pos] & TIPO_DO_BLOCO == BLOCO_ESTADO:
            common = corpo[: rep.COMMON_LEN]
        elif dados[pos] & TIPO_DO_BLOCO == BLOCO_HAPTICA:
            haptica += corpo
        pos += 2 + tamanho
    return Saida("radio", common, haptica)


def abrir_saida(dados: bytes) -> Saida:
    if not dados:
        raise SaidaRecusadaError("relatório vazio")
    qual = dados[0]
    if qual == rep.USB_REPORT_ID:
        if len(dados) < 1 + rep.COMMON_LEN:
            raise SaidaRecusadaError(f"0x02 com {len(dados)} bytes")
        return Saida("cabo", dados[1 : 1 + rep.COMMON_LEN])
    tamanho = rep.BT_REPORT_LEN if qual == rep.BT_REPORT_ID else DEGRAUS.get(qual)
    if tamanho is None:
        raise SaidaRecusadaError(f"0x{qual:02x} não é relatório de saída conhecido")
    if len(dados) != tamanho:
        raise SaidaRecusadaError(f"0x{qual:02x} com {len(dados)} bytes; o certo são {tamanho}")
    if not _crc_confere(dados):
        raise SaidaRecusadaError(f"0x{qual:02x} com o CRC errado: o controle joga fora")
    if qual != rep.BT_REPORT_ID:
        return _dos_blocos(dados)
    if dados[1] & 0x0F == MARCA_DO_SDL:
        return Saida("radio", dados[2 : 2 + rep.COMMON_LEN])
    if dados[2] != rep.BT_TAG:
        raise SaidaRecusadaError(f"0x31 sem a marca 0x10 do driver nem a 0x02 do SDL: veio {dados[1:3].hex()}")
    return Saida("radio", dados[3 : 3 + rep.COMMON_LEN])


def _jogador_da_luz(byte: int) -> int | str:
    luzes = tuple(bool(byte & (1 << i)) for i in range(5))
    if not any(luzes):
        return 0
    return next((n for n in range(1, 9) if player_led_pattern(n) == luzes), f"0x{byte & 0x1F:02x}")


def _pico(haptica: bytes) -> int:
    return max((min(b, 256 - b) for b in haptica), default=0)


@dataclass
class OQueOControleSente:
    licenca: bool = False
    sente: dict[str, Any] = field(default_factory=dict)

    def receber(self, dados: bytes) -> dict[str, Any]:
        saida = abrir_saida(dados)
        visto = {"luz.jogador": 0, "luz.barra": "solta"} if saida.transporte == "radio" and saida.common and (
            saida.common[1] & rep.VALID_FLAG1_RELEASE_LEDS) else {}
        visto |= self._do_common(saida.common) if saida.common else {}
        if saida.haptica:
            visto["haptica"] = _pico(saida.haptica)
            visto["haptica.esquerda"] = _pico(saida.haptica[0::2])
            visto["haptica.direita"] = _pico(saida.haptica[1::2])
        self.sente.update(visto)
        return visto

    def _do_common(self, c: bytes) -> dict[str, Any]:
        visto: dict[str, Any] = {}
        f0, f1, f2 = c[0], c[1], c[rep.COMMON_VALID_FLAG2]
        fraca, forte = c[2], c[3]
        solta, self.licenca = self.licenca, obedece_aos_bytes(f0, f2)
        if self.licenca:
            visto |= {"vibracao": max(forte, fraca), "vibracao.forte": forte, "vibracao.fraca": fraca}
        else:
            if solta:
                visto |= {"vibracao": 0, "vibracao.forte": 0, "vibracao.fraca": 0}
            if forte or fraca:
                visto["vibracao.sem_licenca"] = max(forte, fraca)
        if f1 & rep.VALID_FLAG1_MOTOR_POWER:
            reducao = c[rep.COMMON_REDUCE_MOTOR_POWER]
            visto["vibracao.reducao"] = reducao & rep.REDUCAO_DA_VIBRACAO_MASK
            visto["gatilho.reducao"] = (reducao & rep.REDUCAO_DO_GATILHO_MASK) >> rep.REDUCAO_DO_GATILHO_SHIFT
        for lado, marca, onde in (("direito", rep.VALID_FLAG0_RIGHT_TRIGGER_FFB, 10),
                                  ("esquerdo", rep.VALID_FLAG0_LEFT_TRIGGER_FFB, 21)):
            if f0 & marca:
                visto |= self._do_gatilho(lado, c[onde : onde + 11])
        if f1 & rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE:
            visto["luz.mudo"] = MUDO.get(c[8], "apagada")
        if f1 & rep.VALID_FLAG1_LIGHTBAR_CONTROL_ENABLE:
            visto["luz.barra"] = "#" + c[44:47].hex()
        if f1 & rep.VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE:
            visto["luz.jogador"] = _jogador_da_luz(c[43])
        if f2 & rep.VALID_FLAG2_LED_BRIGHTNESS_CONTROL_ENABLE:
            visto["luz.brilho"] = c[42]
        return visto

    @staticmethod
    def _do_gatilho(lado: str, bloco: bytes) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon.subsystems.gatilho_do_jogo import decodificar_o_bloco

        efeito, forca, posicao = decodificar_o_bloco(bloco)
        return {"gatilho": f"{lado} {efeito}", f"gatilho.{lado}": efeito,
                f"gatilho.{lado}.forca": forca, f"gatilho.{lado}.posicao": posicao}


class Caderno:
    def __init__(self) -> None:
        self._linhas: deque[Leitura] = deque(maxlen=200_000)
        self._trava = threading.Lock()

    def anotar(self, canal: str, em: int | None, valor: Any, instante: float) -> None:
        with self._trava:
            self._linhas.append(Leitura(canal, em, valor, instante))

    def ler(self, canal: str, em: int | None, desde: float) -> list[Leitura]:
        with self._trava:
            return [x for x in self._linhas if x.canal == canal and x.instante >= desde
                    and (em is None or x.em == em)]

    def limpar(self) -> None:
        with self._trava:
            self._linhas.clear()


class _Olho:
    canais: frozenset[str] = frozenset()

    def __init__(self) -> None:
        self.caderno = Caderno()

    def comecar(self, cenario: Cenario) -> None:
        self.caderno.limpar()

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        return self.caderno.ler(canal, em, desde)

    def parar(self) -> None:
        return None


def _da_mesa_virtual(desde: float) -> Sequence[Any]:
    mesa = importlib.import_module("bancada.controle").na_mesa()
    if mesa is None:
        raise RuntimeError("não há controle virtual na mesa")
    return list(mesa.escritos(desde))


class OlhoDosEscritos(_Olho):
    def __init__(self, escritos: Callable[[float], Sequence[Any]] | None = None) -> None:
        super().__init__()
        self._escritos = escritos or _da_mesa_virtual
        self._desde = 0.0
        self._vistos: set[tuple[int, float]] = set()
        self._puxa = threading.Lock()

    def comecar(self, cenario: Cenario) -> None:
        super().comecar(cenario)
        self._desde = time.monotonic()
        self._vistos.clear()

    def _novos(self) -> list[Any]:
        novos = []
        for escrito in self._escritos(self._desde):
            qual = (escrito.em, escrito.instante)
            if qual not in self._vistos and escrito.tipo in ("saida", "saiu"):
                self._vistos.add(qual)
                novos.append(escrito)
        self._desde = max([self._desde, *(quando - ATRASO_DA_FILA_S for _, quando in self._vistos)])
        self._vistos = {x for x in self._vistos if x[1] >= self._desde}
        return novos


class OlhoDoControle(OlhoDosEscritos):
    canais = frozenset({
        "luz.barra", "luz.jogador", "luz.brilho", "luz.mudo", "vibracao", "vibracao.parada", "vibracao.forte",
        "vibracao.fraca", "vibracao.reducao", "vibracao.sem_licenca", "haptica", "haptica.esquerda",
        "haptica.direita", "gatilho", "gatilho.reducao", "saida.recusada",
        *(f"gatilho.{lado}{fim}" for lado in ("esquerdo", "direito") for fim in ("", ".forca", ".posicao"))})

    def __init__(self, escritos: Callable[[float], Sequence[Any]] | None = None) -> None:
        super().__init__(escritos)
        self.controles: dict[int, OQueOControleSente] = {}

    def comecar(self, cenario: Cenario) -> None:
        super().comecar(cenario)
        self.controles.clear()

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        with self._puxa:
            for escrito in self._novos():
                if escrito.tipo == "saiu":
                    self.saiu(escrito.em)
                else:
                    self.recebeu(escrito.em, escrito.dados, escrito.instante)
        return super().ler(canal, em, desde) if canal != "vibracao.parada" else self._parada(em)

    def _parada(self, em: int | None) -> list[Leitura]:
        zeros: dict[int | None, float | None] = {}
        for x in self.caderno.ler("vibracao", em, 0.0):
            if x.valor:
                zeros[x.em] = None
            elif x.em in zeros and zeros[x.em] is None:
                zeros[x.em] = x.instante
        agora = time.monotonic()
        return [Leitura("vibracao.parada", quem, round(agora - zero, 2), agora)
                for quem, zero in zeros.items() if zero is not None]

    def recebeu(self, em: int, dados: bytes, instante: float | None = None) -> None:
        agora = time.monotonic() if instante is None else instante
        try:
            visto = self.controles.setdefault(em, OQueOControleSente()).receber(dados)
        except SaidaRecusadaError as erro:
            visto = {"saida.recusada": str(erro)}
        for canal, valor in visto.items():
            self.caderno.anotar(canal, em, valor, agora)

    def saiu(self, em: int) -> None:
        self.controles.pop(em, None)


class OlhoDoJogo(_Olho):
    canais = frozenset({
        "jogo.le", "jogo.morreu", "jogo.recusa", "jogo.botao", "jogo.solto", "jogo.preso", "jogo.jogador",
        "jogo.dobro", "jogo.eixo", "jogo.giro", "jogo.cursor", "jogo.cursor.x", "jogo.cursor.y", "jogo.tecla",
        "jogo.tecla.solta", "jogo.atraso", "jogo.controle", "jogo.toque", "jogo.bateria", "jogo.ordem",
        *(f"jogo.eixo.{e}" for e in ("lx", "ly", "rx", "ry", "l2", "r2"))})

    def __init__(self) -> None:
        super().__init__()
        self._presos: dict[int | None, set[tuple[str, str]]] = {}
        self._ultimo: dict[str, tuple[str, float]] = {}
        self._fora: dict[tuple[str, str], bool] = {}
        self._ordem: list[int | None] = []

    def comecar(self, cenario: Cenario) -> None:
        super().comecar(cenario)
        self._presos.clear()
        self._ultimo.clear()
        self._fora.clear()
        self._ordem = []

    def do_jogo(self, linha: Mapping[str, Any]) -> None:
        tipo, em, quando = linha["tipo"], linha.get("jogador"), float(linha["t"])
        nome, valor, no = str(linha.get("nome", "")), linha.get("valor"), str(linha.get("no", ""))
        anotar = self.caderno.anotar
        if tipo in ("botao", "solto"):
            self._botao(tipo, em, nome, no, quando)
        elif tipo == "eixo":
            anotar(f"jogo.eixo.{nome}", em, valor, quando)
            fora = abs(float(valor or 0.0)) > 0.25
            if fora and not self._fora.get((no, nome)):
                anotar("jogo.eixo", em, nome, quando)
            self._fora[(no, nome)] = fora
        elif tipo == "cursor":
            anotar(f"jogo.cursor.{nome}", em, valor, quando)
            anotar("jogo.cursor", em, abs(float(valor or 0.0)), quando)
        elif tipo == "tecla":
            anotar("jogo.tecla" if valor else "jogo.tecla.solta", em, nome, quando)
        elif tipo == "ordem":
            self._ordem = list(valor or ())
        else:
            if tipo == "morreu":
                self._ordem = []
            anotar(f"jogo.{tipo}", em, valor, quando)

    def _botao(self, tipo: str, em: int | None, nome: str, no: str, quando: float) -> None:
        anotar = self.caderno.anotar
        presos = self._presos.setdefault(em, set())
        if tipo == "botao":
            presos.add((no, nome))
            anotar("jogo.botao", em, nome, quando)
            anotar("jogo.jogador", None, em, quando)
            outro, antes = self._ultimo.get(nome, ("", 0.0))
            if outro and outro != no and quando - antes <= JANELA_DO_DOBRO_S:
                anotar("jogo.dobro", em, nome, quando)
            self._ultimo[nome] = (no, quando)
        else:
            presos.discard((no, nome))
            anotar("jogo.solto", em, nome, quando)
        anotar("jogo.preso", em, len(presos), quando)

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if canal == "jogo.ordem":
            agora = time.monotonic()
            return [Leitura(canal, posto, numero, agora) for posto, numero in enumerate(self._ordem, 1) if em in (None, posto)]
        if canal != "jogo.atraso":
            return super().ler(canal, em, desde)
        vistos = [x for c in ("jogo.botao", "jogo.eixo", "jogo.tecla", "jogo.cursor")
                  for x in self.caderno.ler(c, em, desde)]
        if not vistos:
            return []
        primeiro = min(vistos, key=lambda x: x.instante)
        atraso = round((primeiro.instante - desde) * 1000.0, 2)
        return [Leitura("jogo.atraso", primeiro.em, atraso, primeiro.instante)]


def na_maquina_virtual() -> bool:
    try:
        return "virtme" in Path("/proc/cmdline").read_text(encoding="ascii", errors="replace")
    except OSError:
        return False


def perguntar_ao_servico(soquete: str, metodo: str = "daemon.state_full", prazo_s: float = 2.0,
                         **params: Any) -> dict[str, Any]:
    pedido = json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params})
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(prazo_s)
        s.connect(soquete)
        s.sendall(pedido.encode() + b"\n")
        with s.makefile("rb") as resposta:
            cru = json.loads(resposta.readline() or b"{}")
    if not isinstance(cru.get("result"), dict):
        raise ValueError(mascarar(f"o serviço recusou {metodo}: {cru.get('error')}"))
    return dict(cru["result"])


def _modo(estado: Mapping[str, Any]) -> str:
    if estado.get("native_mode"):
        return modos.NO_SERVICO_NATIVO
    pad = estado.get("gamepad_emulation") or {}
    if not pad.get("enabled"):
        return modos.NO_SERVICO_NAVEGACAO
    from hefesto_dualsense4unix.integrations.virtual_pad import modo_do_par

    return modo_do_par(pad.get("caminho"), pad.get("flavor"))


def lugares_da_mesa() -> dict[str | None, int]:
    mesa = importlib.import_module("bancada.controle").na_mesa()
    return {norm_mac(c.endereco): lugar for lugar, c in tuple(mesa.controles.items())} if mesa else {}


def do_estado(estado: Mapping[str, Any], lugares: Mapping[str | None, int]) -> list[tuple[str, int | None, Any]]:
    ligados = [c for c in estado.get("controllers") or () if c.get("connected")]
    visto: list[tuple[str, int | None, Any]] = [
        ("ipc.estado", None, "vivo"), ("ipc.controles", None, len(ligados)),
        ("ipc.perfil", None, estado.get("active_profile")), ("ipc.modo", None, _modo(estado))]
    for c in ligados:
        lugar = lugares.get(norm_mac(c.get("uniq")))
        if lugar is None:
            visto.append(("ipc.sem_lugar", None, f"{mascarar(str(c.get('uniq')))} é o jogador {c.get('player')}"))
            continue
        visto.append(("ipc.jogador", lugar, c.get("player")))
        visto.append(("ipc.transporte", lugar, {"usb": "cabo", "bt": "radio"}.get(c.get("transport"))))
        if c.get("battery_pct") is not None:
            visto.append(("ipc.bateria", lugar, c["battery_pct"]))
    for pad in (estado.get("rumble_ff") or {}).get("per_vpad") or ():
        visto.append(("ipc.movimento", pad.get("player"), bool(pad.get("motion_streaming"))))
    return visto


class OlhoDoIpc(_Olho):
    canais = frozenset(f"ipc.{o}" for o in ("estado", "controles", "perfil", "modo", "jogador", "transporte", "bateria", "movimento", "sem_lugar"))

    def __init__(self, soquete: str = "") -> None:
        super().__init__()
        self._soquete = soquete
        self._pare = threading.Event()
        self._fio: threading.Thread | None = None

    def comecar(self, cenario: Cenario) -> None:
        super().comecar(cenario)
        if not (self._soquete or na_maquina_virtual()):
            raise RuntimeError("o estado do serviço só se lê dentro da máquina virtual")
        self._pare.clear()
        self._fio = threading.Thread(target=self._perguntar, name="olho-ipc", daemon=True)
        self._fio.start()

    def parar(self) -> None:
        self._pare.set()
        if self._fio is not None:
            self._fio.join(timeout=5)
            self._fio = None

    def diario(self) -> str:
        ditos = dict.fromkeys(x.valor for x in self.caderno.ler("ipc.sem_lugar", None, 0.0))
        return "\n".join(f"controle que a mesa não conhece: {x}" for x in ditos)

    def _onde(self) -> str:
        achados = glob.glob("/run/user/*/hefesto-dualsense4unix/hefesto-dualsense4unix.sock")
        return self._soquete or os.environ.get("BANCADA_SOQUETE", "") or (achados or [""])[0]

    def _perguntar(self) -> None:
        while not self._pare.is_set():
            try:
                visto = do_estado(perguntar_ao_servico(
                    self._onde(), entradas=False, saude=False), lugares_da_mesa())
            except (OSError, ValueError):
                visto = [("ipc.estado", None, "calado")]
            agora = time.monotonic()
            for canal, em, valor in visto:
                self.caderno.anotar(canal, em, valor, agora)
            self._pare.wait(INTERVALO_DO_SERVICO_S)


_CONTROLE, _JOGO, _IPC = OlhoDoControle(), OlhoDoJogo(), OlhoDoIpc()
recebeu, saiu, do_jogo = _CONTROLE.recebeu, _CONTROLE.saiu, _JOGO.do_jogo


def _controle() -> OlhoDoControle:
    return _CONTROLE


def _jogo() -> OlhoDoJogo:
    return _JOGO


def _ipc() -> OlhoDoIpc:
    return _IPC


def _corpo() -> Any:
    return importlib.import_module("bancada.sente").OlhoDoCorpo()


OBSERVADORES: tuple[Callable[[], Any], ...] = (_controle, _jogo, _ipc, _corpo)
