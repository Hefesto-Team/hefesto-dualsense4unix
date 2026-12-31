#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import signal
import struct
import sys
import time
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import InitVar, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))

from bancada import contrato, olhos
from bancada import controle as ct
from bancada.contrato import Aparelho, Cenario, Espera, Passo

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.utils.logging_config import mascarar_a_linha
from hefesto_dualsense4unix.utils.xdg_paths import config_dir, ipc_socket_path

TOCOU, INTERROMPIDO, NAO_MEDIDO = "tocou", "interrompido", "nao_medido"
FEITO, INVALIDO, SEM_MEDIDA = 0, 2, 76
JOGADORES = range(1, 5)
TETO_S = 300.0
ESPERA_DO_SERVICO_S = 15.0
PASSO_DA_ESPERA_S = 0.1
UHID = Path("/dev/uhid")
FILA = "controllers.json"
SINAIS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGALRM)
TEMPO = "tempo.passa"
GESTOS = (ct.ControlesVirtuais().gestos - {"controle.pareia"}) | {TEMPO}
SO_O_RADIO = "o controle de teste entra só pelo rádio: o cabo virtual pede root e divide as portas com os pads do produto"
_DA_CONFERENCIA = object()


class RecusaError(RuntimeError):
    pass


class PedidoInvalidoError(ValueError):
    pass


class InterrompidoError(BaseException):
    pass


@dataclass(frozen=True)
class Licenca:
    enderecos: Mapping[int, str]
    selo: InitVar[object] = None

    def __post_init__(self, selo: object) -> None:
        if selo is not _DA_CONFERENCIA:
            raise RecusaError("a licença do controle de teste só sai da conferência do PC")


@dataclass(frozen=True)
class Pedido:
    cenario: Cenario
    lugares: tuple[int, ...]
    recusados: tuple[str, ...] = ()


class FioNoPc(ct.FioUhid):
    def __init__(self, licenca: Licenca) -> None:
        super().__init__()
        self._licenca = licenca

    def ligar(self, corpo: ct.Corpo, endereco: str, porta: int, responder: ct.Responder, ouvir: ct.Ouvinte) -> None:
        if not isinstance(self._licenca, Licenca) or endereco not in self._licenca.enderecos.values():
            raise RecusaError("o controle de teste só nasce com a licença da conferência do PC")
        if corpo.transporte != "radio":
            raise RecusaError(SO_O_RADIO)
        self._responder, self._ouvir = responder, ouvir
        fd = os.open(UHID, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            os.write(fd, struct.pack(
                "<I128s64s64sHHIIII", self.CRIAR, corpo.nome.encode(), ct.ADAPTADORES[porta % 2].encode(),
                endereco.encode(), len(corpo.descritor), ct.BARRAMENTO[corpo.transporte], ct.SONY, corpo.produto,
                0x0100, 0) + corpo.descritor)
        except OSError:
            os.close(fd)
            raise
        self._escutar(fd)


class MesaNoPc(ct.ControlesVirtuais):
    def __init__(self, licenca: Licenca) -> None:
        super().__init__(lambda _transporte: FioNoPc(licenca))
        self._licenca = licenca

    def _ligar(self, controle: ct.ControleVirtual, porta: int | None = None, transporte: str = "") -> None:
        controle.endereco = self._licenca.enderecos[controle.aparelho.lugar]
        self._no_kernel = True
        super()._ligar(controle, porta, transporte)


def os_ligados() -> dict[str | None, Any]:
    try:
        estado = olhos.perguntar_ao_servico(str(ipc_socket_path()), entradas=False, saude=False)
    except (OSError, ValueError) as erro:
        raise RecusaError(f"o serviço do Hefesto não responde ({type(erro).__name__}); ligue o serviço antes") from erro
    controles = [c for c in estado.get("controllers") or () if c.get("connected") is not False]
    return {norm_mac(c.get("uniq")) or f"sem endereço {n}": c.get("player") for n, c in enumerate(controles)}


def conferir(lugares: Collection[int]) -> Licenca:
    ligados = os_ligados()
    if len(ligados) + len(lugares) > len(JOGADORES):
        raise RecusaError(f"já há {len(ligados)} na mesa e o pedido traz {len(lugares)}: o limite é de "
                          f"{len(JOGADORES)} jogadores")
    if not UHID.exists():
        raise RecusaError(f"o {UHID} não existe: falta o módulo uhid do kernel")
    if not os.access(UHID, os.R_OK | os.W_OK):
        raise RecusaError(f"o {UHID} não aceita escrita desta conta: falta a regra 71-uhid.rules, que o install põe")
    livres = [e for e in map(ct.endereco_do_lugar, JOGADORES)
              if norm_mac(e) not in ligados and ct.hidraw_do_endereco(e) is None]
    dados = {n: ct.endereco_do_lugar(n) for n in lugares if ct.endereco_do_lugar(n) in livres}
    sobram = [e for e in livres if e not in dados.values()]
    faltam = [n for n in lugares if n not in dados]
    if len(sobram) < len(faltam):
        raise RecusaError("nenhum endereço de teste está livre: outro controle de teste ainda está ligado")
    return Licenca({**dados, **dict(zip(faltam, sobram, strict=False))}, _DA_CONFERENCIA)


def _o_recusado(item: Passo | Espera, lugares: Collection[int]) -> str:
    if isinstance(item, Espera):
        return item.canal
    if item.faz not in GESTOS:
        return item.faz
    if item.valores.get("transporte", "radio") != "radio":
        return f"{item.faz} ({SO_O_RADIO})"
    return "" if item.em is None or item.em in lugares else f"{item.faz} no lugar {item.em}, que ninguém ocupa"


def _um_aparelho(cru: Mapping[str, Any]) -> Aparelho:
    return Aparelho(**contrato._conhecidas({"transporte": "radio", **cru}, Aparelho, "mesa"))


def montar_o_pedido(mesa: Sequence[Aparelho], roteiro: Sequence[Passo | Espera]) -> Pedido:
    chegam = [_um_aparelho({**i.valores, "lugar": i.em}) for i in roteiro
              if isinstance(i, Passo) and i.faz == "controle.chega"]
    quais = [a.lugar for a in (*mesa, *chegam)]
    if not quais or len(quais) != len(set(quais)) or set(quais) - set(JOGADORES):
        raise PedidoInvalidoError(f"o pedido cria de um a quatro controles, em lugares diferentes de 1 a 4: {quais}")
    recusados = [f"lugar {a.lugar} ({SO_O_RADIO})" for a in mesa if a.transporte != "radio"]
    for modelo in sorted({a.modelo for a in (*mesa, *chegam)}):
        try:
            ct.ler_corpo(modelo, "radio")
        except KeyError:
            recusados.append(f"o modelo {modelo}, que o rádio não veste")
    recusados += [dito for i in roteiro if (dito := _o_recusado(i, quais))]
    roteiro = [Passo(i.faz, i.em, {"transporte": "radio", **i.valores}) if isinstance(i, Passo) and i.faz == "controle.chega"
               else i for i in roteiro]
    return Pedido(Cenario("no-pc", (), "kernel", tuple(mesa), tuple(roteiro)), tuple(quais),
                  tuple(dict.fromkeys(recusados)))


def ler_o_pedido(nome: str) -> Pedido:
    try:
        cru = json.loads(Path(nome).read_text(encoding="utf-8"))
        if not isinstance(cru, dict) or cru.keys() - {"mesa", "roteiro"}:
            raise PedidoInvalidoError("o roteiro é um objeto com «mesa» e «roteiro», e mais nada")
        return montar_o_pedido([_um_aparelho(a) for a in cru.get("mesa", ())],
                               [contrato._item(i, "o pedido") for i in cru["roteiro"]])
    except PedidoInvalidoError:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as erro:
        raise PedidoInvalidoError(f"o pedido não se lê: {type(erro).__name__}: {erro}") from erro


def a_fila() -> list[str]:
    try:
        ordem = json.loads((config_dir() / FILA).read_text(encoding="utf-8"))["order"]
        return [norm_mac(x["addr"]) or "" for x in sorted(ordem, key=lambda x: x["rank"])]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def sem_endereco(antes: Sequence[str], depois: Sequence[str]) -> tuple[list[str], list[str]]:
    nomes = {norm_mac(ct.endereco_do_lugar(n)): f"teste {n}" for n in JOGADORES}
    for endereco in (*antes, *depois):
        nomes.setdefault(endereco, f"controle {len(nomes) - len(JOGADORES) + 1}")
    return [nomes[e] for e in antes], [nomes[e] for e in depois]


@contextmanager
def ate(teto_s: float) -> Iterator[Callable[[], None]]:
    def surdo() -> None:
        for sinal in SINAIS:
            signal.signal(sinal, signal.SIG_IGN)

    def parar(numero: int, _quadro: object) -> None:
        surdo()
        raise InterrompidoError(f"o teto de {teto_s:g} s venceu" if numero == signal.SIGALRM
                                else f"chegou o {signal.Signals(numero).name}")

    antes = {sinal: signal.signal(sinal, parar) for sinal in SINAIS}
    relogio = signal.setitimer(signal.ITIMER_REAL, teto_s)
    try:
        yield surdo
    finally:
        signal.setitimer(signal.ITIMER_REAL, *relogio)
        for sinal, era in antes.items():
            signal.signal(sinal, era)


def quem_entrou(mesa: MesaNoPc, licenca: Licenca, espera_s: float = ESPERA_DO_SERVICO_S) -> list[dict[str, Any]]:
    limite = time.monotonic() + espera_s
    meus = {n: norm_mac(licenca.enderecos[n]) for n in sorted(mesa.controles)}
    while True:
        ligados = os_ligados()
        faltam = [n for n, e in meus.items() if e not in ligados]
        if not faltam or time.monotonic() > limite:
            break
        time.sleep(PASSO_DA_ESPERA_S)
    if faltam and espera_s:
        raise RecusaError(f"o serviço não viu o controle do lugar {', '.join(map(str, faltam))} em {espera_s:g} s")
    return [{"lugar": n, "jogador": ligados.get(e), "modelo": mesa.controles[n].aparelho.modelo} for n, e in meus.items()]


def fazer(mesa: MesaNoPc, passo: Passo) -> None:
    if passo.faz == TEMPO:
        time.sleep(passo.por_s)
    else:
        mesa.fazer(passo)


def vazia() -> dict[str, Any]:
    return {"veredito": NAO_MEDIDO, "porque": "", "inicio": "", "controles": [], "passos": [],
            "fila_antes": [], "fila_depois": []}


def tocar(pedido: Pedido, licenca: Licenca, teto_s: float) -> dict[str, Any]:
    mesa, resposta, antes = MesaNoPc(licenca), vazia(), a_fila()
    passos: list[dict[str, Any]] = resposta["passos"]
    with ate(teto_s) as surdo:
        try:
            mesa.montar(pedido.cenario)
            resposta["controles"] = quem_entrou(mesa, licenca)
            inicio, resposta["inicio"] = time.monotonic(), datetime.now().astimezone().isoformat(timespec="milliseconds")
            for passo in pedido.cenario.roteiro:
                assert isinstance(passo, Passo)
                passos.append({"faz": passo.faz, "em": passo.em, "aos_s": round(time.monotonic() - inicio, 3),
                               "erro": "não terminou"})
                fazer(mesa, passo)
                passos[-1]["erro"] = ""
            resposta["veredito"] = TOCOU
        except InterrompidoError as erro:
            resposta |= {"veredito": INTERROMPIDO, "porque": str(erro)}
        except Exception as erro:
            resposta["porque"] = f"{type(erro).__name__}: {erro}"
            if passos:
                passos[-1]["erro"] = resposta["porque"]
        finally:
            surdo()
            try:
                mesa.desmontar()
            except Exception as erro:
                resposta |= {"veredito": NAO_MEDIDO, "porque": f"o controle não saiu limpo: {erro}"}
    resposta["fila_antes"], resposta["fila_depois"] = sem_endereco(antes, a_fila())
    return resposta


def responder(nome: str, teto_s: float = TETO_S) -> tuple[int, dict[str, Any]]:
    if not teto_s > 0:
        raise PedidoInvalidoError("o teto de tempo é maior que zero")
    pedido = ler_o_pedido(nome)
    try:
        licenca = conferir(pedido.lugares)
        if pedido.recusados:
            raise PedidoInvalidoError(f"o PC de verdade não aceita: {', '.join(pedido.recusados)}")
        resposta = tocar(pedido, licenca, teto_s)
    except RecusaError as erro:
        resposta = {**vazia(), "porque": str(erro)}
    limpa: dict[str, Any] = json.loads(mascarar_a_linha(json.dumps(resposta, ensure_ascii=False)))
    return FEITO if limpa["veredito"] == TOCOU else SEM_MEDIDA, limpa


def main(argumentos: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="liga controles de teste no PC de verdade, toca o roteiro, tira os controles e responde em JSON")
    ap.add_argument("roteiro", metavar="ROTEIRO")
    ap.add_argument("--teto-s", type=float, default=TETO_S, metavar="N", help="o tempo máximo com os controles ligados")
    pedido = ap.parse_args(argumentos)
    try:
        rc, resposta = responder(pedido.roteiro, pedido.teto_s)
    except PedidoInvalidoError as erro:
        rc, resposta = INVALIDO, {"erro": str(erro)}
    print(json.dumps(resposta, ensure_ascii=False, indent=1))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
