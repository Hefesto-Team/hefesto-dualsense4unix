#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import signal
import struct
import sys
import threading
import time
import zlib
from collections import Counter
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import InitVar, dataclass, field, replace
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
MAIOR_TETO_S = 86400.0
ESPERA_DO_SERVICO_S = 15.0
PASSO_DA_ESPERA_S = 0.1
LARGADA_S = 5.0
UHID = Path("/dev/uhid")
FILA = "controllers.json"
SINAIS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGALRM)
TEMPO = "tempo.passa"
DA_FITA = "controle.gravacao"
FEITO_PELA_METADE = "não terminou"
ROTEIROS = Path(__file__).resolve().parent / "roteiros"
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
    juntos: Mapping[int, ct.Trecho] = field(default_factory=dict)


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


def o_estado() -> dict[str, Any]:
    try:
        return olhos.perguntar_ao_servico(str(ipc_socket_path()), entradas=False, saude=False)
    except (OSError, ValueError) as erro:
        raise RecusaError(f"o serviço do Hefesto não responde ({type(erro).__name__}); ligue o serviço antes") from erro


def os_ligados(estado: Mapping[str, Any]) -> dict[str | None, Any]:
    controles = [c for c in estado.get("controllers") or () if c.get("connected") is not False]
    return {norm_mac(c.get("uniq")) or f"sem endereço {n}": c.get("player") for n, c in enumerate(controles)}


def conferir(lugares: Collection[int]) -> Licenca:
    ligados = os_ligados(estado := o_estado())
    ja_ha = len(ligados) + ((estado.get("coop") or {}).get("externals") or 0)
    if ja_ha + len(lugares) > len(JOGADORES):
        raise RecusaError(f"já há {ja_ha} na mesa e o pedido traz {len(lugares)}: o limite é de "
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


def ler_os_trechos(dito: str, da_fita: Collection[str]) -> dict[int, str]:
    if not dito:
        if len(da_fita) != 1:
            raise PedidoInvalidoError(f"a fita traz {len(da_fita)} trechos; diga quais com --trechos 1:nome,2:nome")
        return {1: next(iter(da_fita))}
    pares = [parte.partition(":")[::2] for parte in dito.split(",")]
    if any(not lugar.isdecimal() or trecho not in da_fita for lugar, trecho in pares):
        raise PedidoInvalidoError(f"--trechos é lugar:trecho, e a fita traz {', '.join(da_fita)}; veio «{dito}»")
    if len({int(lugar) for lugar, _ in pares}) != len(pares):
        raise PedidoInvalidoError(f"--trechos repete o lugar: «{dito}»")
    return {int(lugar): trecho for lugar, trecho in pares}


def ler_a_fita(onde: Path, trechos: str) -> Pedido:
    fita = ct.ler_fita(onde)
    quais = ler_os_trechos(trechos, fita.trechos)
    pedido = montar_o_pedido([_um_aparelho({"lugar": n, "modelo": fita.modelo}) for n in quais], ())
    return replace(pedido, juntos={n: fita.trechos[trecho] for n, trecho in quais.items()})


def ler_o_roteiro(onde: Path) -> Pedido:
    cru = json.loads(onde.read_text(encoding="utf-8"))
    if not isinstance(cru, dict) or cru.keys() - {"mesa", "roteiro"}:
        raise PedidoInvalidoError("o roteiro é um objeto com «mesa» e «roteiro», e mais nada")
    return montar_o_pedido([_um_aparelho(a) for a in cru.get("mesa", ())],
                           [contrato._item(i, "o pedido") for i in cru["roteiro"]])


def ler_o_pedido(nome: str, trechos: str = "") -> Pedido:
    onde = next((a for a in (Path(nome), ROTEIROS / f"{Path(nome).stem}.json") if a.is_file()), None)
    if onde is None:
        raise PedidoInvalidoError(f"nem roteiro nem fita: {nome}")
    da_fita = onde.suffix == ".gz"
    if trechos and not da_fita:
        raise PedidoInvalidoError("--trechos só vale para a fita")
    try:
        return ler_a_fita(onde, trechos) if da_fita else ler_o_roteiro(onde)
    except PedidoInvalidoError:
        raise
    except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError, AttributeError) as erro:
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


def quem_entrou(mesa: MesaNoPc, licenca: Licenca, lugares: Collection[int]) -> list[dict[str, Any]]:
    limite = time.monotonic() + ESPERA_DO_SERVICO_S
    meus = {n: norm_mac(licenca.enderecos[n]) for n in sorted(lugares)}
    while True:
        ligados = os_ligados(estado := o_estado())
        numera = estado.get("native_mode") or (estado.get("gamepad_emulation") or {}).get("enabled")
        presentes = {n: e for n, e in meus.items() if mesa.controles[n].presente}
        faltam = [n for n, e in presentes.items() if e not in ligados]
        sem_numero = numera and any(ligados.get(e) is None for e in presentes.values())
        if not (faltam or sem_numero) or time.monotonic() > limite:
            break
        time.sleep(PASSO_DA_ESPERA_S)
    if faltam:
        raise RecusaError(f"o serviço não viu o controle do lugar {', '.join(map(str, faltam))} em "
                          f"{ESPERA_DO_SERVICO_S:g} s")
    return [{"lugar": n, "jogador": ligados.get(e), "modelo": mesa.controles[n].aparelho.modelo} for n, e in meus.items()]


def fazer(mesa: MesaNoPc, passo: Passo) -> None:
    if passo.faz == TEMPO:
        time.sleep(passo.por_s)
    else:
        mesa.fazer(passo)


def anotar(passos: list[dict[str, Any]], faz: str, em: int | None, inicio: float) -> dict[str, Any]:
    linha = {"faz": faz, "em": em, "aos_s": round(time.monotonic() - inicio, 3), "erro": FEITO_PELA_METADE}
    passos.append(linha)
    return linha


def o_porque(erro: Exception) -> str:
    return str(erro) if isinstance(erro, RecusaError) else f"{type(erro).__name__}: {erro}"


def tocar_juntos(mesa: MesaNoPc, juntos: Mapping[int, ct.Trecho], passos: list[dict[str, Any]], inicio: float) -> None:
    largada = threading.Barrier(len(juntos))

    def tocar_um(controle: ct.ControleVirtual, trecho: ct.Trecho) -> None:
        largada.wait(LARGADA_S)
        linha = anotar(passos, DA_FITA, controle.aparelho.lugar, inicio)
        try:
            controle.tocar(trecho, controle.aparelho.modelo)
            linha["erro"] = FEITO_PELA_METADE if controle._pare.is_set() else ""
        except Exception as erro:
            linha["erro"] = o_porque(erro)

    fios = [threading.Thread(target=tocar_um, args=(mesa.controles[n], trecho), name=f"no-pc-{n}", daemon=True)
            for n, trecho in juntos.items()]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join()
    erros = [p["erro"] for p in passos if p["erro"]]
    if erros or len(passos) < len(juntos):
        raise RecusaError(f"a fita não tocou inteira: {'; '.join(erros) or 'faltou a largada'}")


def vazia() -> dict[str, Any]:
    return {"veredito": NAO_MEDIDO, "porque": "", "inicio": "", "controles": [], "passos": [], "escritos": [],
            "fila_antes": [], "fila_depois": []}


def tocar(pedido: Pedido, licenca: Licenca, teto_s: float) -> dict[str, Any]:
    mesa, resposta, antes = MesaNoPc(licenca), vazia(), a_fila()
    passos: list[dict[str, Any]] = resposta["passos"]
    with ate(teto_s) as surdo:
        try:
            mesa.montar(pedido.cenario)
            resposta["controles"] = quem_entrou(mesa, licenca, mesa.controles)
            inicio, resposta["inicio"] = time.monotonic(), datetime.now().astimezone().isoformat(timespec="milliseconds")
            if pedido.juntos:
                tocar_juntos(mesa, pedido.juntos, passos, inicio)
            for passo in pedido.cenario.roteiro:
                assert isinstance(passo, Passo)
                linha = anotar(passos, passo.faz, passo.em, inicio)
                try:
                    fazer(mesa, passo)
                except Exception as erro:
                    linha["erro"] = o_porque(erro)
                    raise
                linha["erro"] = ""
            if chegaram := mesa.controles.keys() - {c["lugar"] for c in resposta["controles"]}:
                resposta["controles"] += quem_entrou(mesa, licenca, chegaram)
            resposta["veredito"] = TOCOU
        except InterrompidoError as erro:
            resposta |= {"veredito": INTERROMPIDO, "porque": str(erro)}
        except Exception as erro:
            resposta["porque"] = o_porque(erro)
        finally:
            surdo()
            try:
                mesa.desmontar()
            except Exception as erro:
                resposta |= {"veredito": NAO_MEDIDO, "porque": f"o controle não saiu limpo: {erro}"}
    conta = Counter((e.em, e.tipo) for e in mesa.escritos() if e.dados)
    resposta["escritos"] = [{"em": em, "tipo": tipo, "quantos": n} for (em, tipo), n in sorted(conta.items())]
    resposta["fila_antes"], resposta["fila_depois"] = sem_endereco(antes, a_fila())
    return resposta


def responder(nome: str, trechos: str = "", teto_s: float = TETO_S) -> tuple[int, dict[str, Any]]:
    if not 0 < teto_s <= MAIOR_TETO_S:
        raise PedidoInvalidoError(f"o teto de tempo é maior que zero e vai até {MAIOR_TETO_S:g} s")
    pedido = ler_o_pedido(nome, trechos)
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
        description="liga controles de teste no PC de verdade, toca o roteiro ou a fita, tira os controles e responde em JSON")
    ap.add_argument("nome", metavar="ROTEIRO|FITA")
    ap.add_argument("--trechos", default="", metavar="1:UM,2:DOIS", help="o trecho da fita que cada lugar toca")
    ap.add_argument("--teto-s", type=float, default=TETO_S, metavar="N", help="o tempo máximo com os controles ligados")
    pedido = ap.parse_args(argumentos)
    try:
        rc, resposta = responder(pedido.nome, pedido.trechos, pedido.teto_s)
    except PedidoInvalidoError as erro:
        rc, resposta = INVALIDO, {"erro": str(erro)}
    print(json.dumps(resposta, ensure_ascii=False, indent=1))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
