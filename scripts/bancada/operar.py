#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))

from bancada import ar, extra_ar, gravador, rodar
from bancada import controle as ct
from bancada.contrato import RAIZ, Cenario, Passo, ler_cenario, soma_do_modelo
from hefesto_dualsense4unix.utils.logging_config import mascarar_a_linha

SAIDA = {rodar.PASSOU: 0, rodar.REPROVOU: 1, rodar.NAO_MEDIDO: 76}
INVALIDO = 2
FIOS = {"simulado": "", "uhid": "radio", "cabo": "cabo", "ar": "radio"}
CHAVES = {"mesa", "roteiro"}
ESCRITOS_NA_SAIDA = 200
NO_NASCE_S = 10.0
RESULTADO = "operar.json"
NIVEL_DO_DIARIO = "INFO"


class RoteiroInvalidoError(ValueError):
    pass


def ler_o_roteiro(cru: Any, fio: str) -> Cenario:
    if not isinstance(cru, dict) or cru.keys() - CHAVES or "roteiro" not in cru:
        raise RoteiroInvalidoError("o roteiro é um objeto com «mesa» e «roteiro», e mais nada")
    try:
        mesa = [{**a, **({"transporte": FIOS[fio]} if fio in ("uhid", "cabo") else {})} for a in cru.get("mesa", [])]
        roteiro = [dict(i) for i in cru["roteiro"]]
        do_ar = any(str(i.get("faz") or i.get("canal")).startswith("ar.") for i in roteiro)
        if fio == "ar":
            pelo_ar = [a for a in mesa if a.get("transporte") == "radio"]
            mesa = [a for a in mesa if a not in pelo_ar]
            if not any(i.get("faz") == "ar.sobe" for i in roteiro):
                roteiro.insert(0, {"faz": "ar.sobe"})
            depois = 1 + next(n for n, i in enumerate(roteiro) if i.get("faz") == "ar.sobe")
            pedidos = {i.get("em") for i in roteiro if i.get("faz") == "ar.pareia"}
            roteiro[depois:depois] = [{"faz": "ar.pareia", "em": a["lugar"], "valores": {
                "adaptador": (a["lugar"] - 1) // 2, "modelo": a.get("modelo", "dualsense")}}
                for a in pelo_ar if a["lugar"] not in pedidos]
        elif do_ar:
            raise ValueError("os gestos e os canais «ar.» só valem com --fio ar")
        with tempfile.TemporaryDirectory(prefix="operar-") as pasta:
            caminho = Path(pasta) / "roteiro.json"
            caminho.write_text(json.dumps({
                "id": "operar", "prova": ["operar"], "nivel": "simulado" if fio == "simulado" else "kernel",
                "mesa": mesa, "roteiro": roteiro}), encoding="utf-8")
            return ler_cenario(caminho)
    except (ValueError, TypeError, KeyError, AttributeError) as erro:
        raise RoteiroInvalidoError(f"{type(erro).__name__}: {erro}") from erro


def sem_dono(cenario: Cenario, pecas: rodar.Pecas) -> list[str]:
    gestos = {g for e in pecas.estimulos for g in e.gestos}
    canais = {c for o in pecas.observadores for c in o.canais}
    return [i.faz if isinstance(i, Passo) else i.canal for i in cenario.roteiro
            if (i.faz not in gestos if isinstance(i, Passo) else i.canal not in canais)]


def os_nos(hidraw: str | None, raiz: Path = Path("/sys/class/hidraw")) -> dict[str, Any]:
    if hidraw is None:
        return {"hidraw": "", "evdev": []}
    eventos = (raiz / Path(hidraw).name / "device" / "input").glob("input*/event*")
    return {"hidraw": hidraw, "evdev": sorted(f"/dev/input/{e.name}" for e in eventos)}


class Leitor:
    def __init__(self, lugar: int, no: str, origem: str, fio: ct.Fio | None = None) -> None:
        self.lugar, self.origem, self.fio = lugar, origem, fio
        self.quadros: list[tuple[int, str]] = []
        self._aparelho = gravador.AparelhoDeVerdade(no)
        self.respostas = self._aparelho.respostas()
        self._pare = threading.Event()
        self._fio = threading.Thread(target=self._ler, name=f"leitor-{lugar}", daemon=True)
        self._fio.start()

    def _ler(self) -> None:
        for instante, miolo in self._aparelho.miolos():
            limpo = gravador.sem_marca_da_peca(self._aparelho.modelo, miolo)
            self.quadros.append((int(instante * 1e6), limpo.hex()))
            if self._pare.is_set():
                return

    def parar(self) -> dict[str, Any]:
        self._pare.set()
        self._fio.join(timeout=6.0)
        os.close(self._aparelho.fd)
        return {"lugar": self.lugar, "origem": self.origem, "produto": soma_do_modelo(), "modelo": self._aparelho.modelo,
                "transporte": self._aparelho.transporte, "descritor": self._aparelho.descritor.hex(),
                "respostas": {f"{n:02x}": d.hex() for n, d in self.respostas.items()},
                "trechos": {"roteiro": self.quadros}}


def a_fita(leitores: Sequence[Leitor]) -> dict[str, Any]:
    primeira, *voltas = [leitor.parar() for leitor in leitores]
    primeira["trechos"] |= {f"volta {n}": v["trechos"]["roteiro"] for n, v in enumerate(voltas, 1)}
    return primeira


class Retrato:
    gestos: frozenset[str] = frozenset()

    def __init__(self, fio: str) -> None:
        self.fio, self.inicio = fio, time.monotonic()
        self.leitores: dict[int, list[Leitor]] = {}
        self.fitas: list[dict[str, Any]] = []
        self.controles: list[dict[str, Any]] = []
        self.escritos: list[dict[str, Any]] = []
        self.diarios: list[Callable[[], str]] = []
        self.diario = ""

    def montar(self, cenario: Cenario) -> None:
        mesa = ct.na_mesa()
        if self.fio != "simulado" and mesa is not None:
            for lugar in mesa.controles:
                ar.esperar(partial(mesa.no_do, lugar), NO_NASCE_S, f"o nó do controle {lugar}")
        self.acompanhar()

    def fazer(self, passo: Passo) -> None:
        raise NotImplementedError(passo.faz)

    def acompanhar(self) -> None:
        if self.fio == "simulado" or (mesa := ct.na_mesa()) is None:
            return
        for lugar, controle in mesa.controles.items():
            lendo = self.leitores.get(lugar, [])
            novo = controle.presente and not (lendo and lendo[-1].fio is controle.fio)
            if novo and (no := mesa.no_do(lugar)):
                self.leitores[lugar] = [
                    *lendo, Leitor(lugar, no, f"controle virtual pelo fio {self.fio}", controle.fio)]

    def desmontar(self) -> None:
        self.fitas = [a_fita(leitores) for _, leitores in sorted(self.leitores.items())]
        self.diario = "\n".join(dizer() for dizer in self.diarios)
        if (mesa := ct.na_mesa()) is None:
            return
        for lugar, controle in sorted(mesa.controles.items()):
            transporte = controle.aparelho.transporte
            corpo = controle.corpo()
            no_ar = extra_ar.O_AR.no_ar.get(lugar)
            origem = ar.origem_do_corpo(corpo) if no_ar else ar.origem_das_pecas(corpo)
            fio = self.fio if self.fio == "simulado" or no_ar else "uhid" if transporte == "radio" else "cabo"
            nos = os_nos(None if fio == "simulado" else mesa.no_do(lugar))
            self.controles.append({"lugar": lugar, "fio": fio, "modelo": corpo.modelo, "nos": nos, "corpo": origem,
                                   "quadros": {**controle.saiu, "descartados": no_ar.descartados if no_ar else 0}})
        do_radio = {n for n, c in mesa.controles.items() if c.aparelho.transporte == "radio"}
        self.escritos = [{"em": e.em, "aos_s": self.aos_s(e.instante), "tipo": e.tipo, "hex": e.dados.hex(),
                          "crc": ar.conferir_o_crc(e.tipo, e.dados) if e.em in do_radio else "não tem"}
                         for e in mesa.escritos(self.inicio) if e.dados]

    def aos_s(self, instante: float) -> float:
        return round(instante - self.inicio, 4)


def nao_medido(porque: str) -> dict[str, Any]:
    return {"veredito": rodar.NAO_MEDIDO, "porque": porque, "controles": [], "leituras": [], "escritos": [],
            "fitas": []}


def com_retrato(retrato: Retrato, estimulo: Any) -> None:
    fazer = estimulo.fazer

    def fazer_e_acompanhar(passo: Passo) -> None:
        retrato.acompanhar()
        fazer(passo)
        retrato.acompanhar()

    estimulo.fazer = fazer_e_acompanhar


def dizer_por_que(relato: Mapping[str, Any]) -> str:
    fora = [f"{rodar.a_condicao(e)}: {e['porque']}" for e in relato["esperas"] if e["estado"] != rodar.PASSOU]
    fora += [f"{p['faz']}: {p['erro']}" for p in relato["passos"] if p.get("erro")]
    return "; ".join(dict.fromkeys(fora))


def operar(cenario: Cenario, fio: str, saida: Path) -> dict[str, Any]:
    pecas = rodar.juntar()
    retrato = Retrato(fio)
    for estimulo in pecas.estimulos:
        com_retrato(retrato, estimulo)
    pecas.estimulos.append(retrato)
    retrato.diarios = [d for o in pecas.observadores if (d := getattr(o, "diario", None))]
    relato = rodar.relatar(cenario, pecas)
    (saida / "servico.txt").write_text(mascarar_a_linha(retrato.diario), encoding="utf-8")
    return {
        "veredito": relato["estado"], "porque": dizer_por_que(relato), "controles": retrato.controles,
        "leituras": [{"canal": x["canal"], "em": x["em"], "valor": x["valor"], "aos_s": retrato.aos_s(x["instante"])}
                     for e in relato["esperas"] for x in e["visto"]],
        "escritos": retrato.escritos, "fitas": retrato.fitas, "passos": relato["passos"], "esperas": relato["esperas"]}


def na_vm(cru: Any, cenario: Cenario, fio: str, saida: Path) -> dict[str, Any]:
    ambiente = {**os.environ, "BANCADA_TRAZER": str(saida)}
    ambiente.setdefault("BANCADA_TETO_S", str(rodar.o_teto_s([cenario], 1)))
    aqui = Path("scripts/bancada")
    with (saida / "vm.txt").open("wb") as diario:
        rc = subprocess.run(
            ["bash", str(RAIZ / aqui / "vm.sh"), str(RAIZ), "--", "env",
             f"BANCADA_AR_NIVEL={os.environ.get('BANCADA_AR_NIVEL', NIVEL_DO_DIARIO)}", "bash",
             str(aqui / "dentro_da_vm" / "casa.sh"), "python3", str(aqui / "operar.py"), "--dentro", json.dumps(cru),
             "--fio", fio], env=ambiente, stdout=diario, stderr=diario, stdin=subprocess.DEVNULL, check=False).returncode
    if not (saida / RESULTADO).is_file():
        return nao_medido(f"a máquina virtual saiu com {rc}, sem o resultado; veja o vm.txt")
    trazido: dict[str, Any] = json.loads((saida / RESULTADO).read_text(encoding="utf-8"))
    return trazido


ARQUIVOS = {"btmon": "btmon.btsnoop", "kernel": "kernel.txt", "servico": "servico.txt", "inteiro": RESULTADO}


def arquivos(saida: Path) -> dict[str, str]:
    return {n: str(saida / a) if (saida / a).is_file() else "" for n, a in ARQUIVOS.items()}


def escrever(resultado: dict[str, Any], destino: Path) -> dict[str, Any]:
    limpo: dict[str, Any] = json.loads(mascarar_a_linha(json.dumps(resultado, ensure_ascii=False, default=str)))
    destino.write_text(json.dumps(limpo, ensure_ascii=False) + "\n", encoding="utf-8")
    return limpo


def pedir(pedido: argparse.Namespace, saida: Path) -> tuple[int, dict[str, Any]]:
    dentro = pedido.dentro is not None
    try:
        cru = json.loads(pedido.dentro if dentro else pedido.roteiro.read_text(encoding="utf-8"))
        cenario = ler_o_roteiro(cru, pedido.fio)
        pecas = rodar.juntar()
        if orfaos := sem_dono(cenario, pecas):
            if not pecas.faltam:
                raise RoteiroInvalidoError(f"ninguém entende {', '.join(orfaos)}")
            return SAIDA[rodar.NAO_MEDIDO], nao_medido(f"módulo que não carregou: {pecas.faltam}")
    except (OSError, ValueError) as erro:
        return INVALIDO, {**nao_medido(f"roteiro inválido: {erro}"), "veredito": "roteiro_invalido"}
    if pedido.fio == "ar" and (falta := ar.o_que_falta()):
        resultado = nao_medido(falta)
    elif dentro or pedido.fio == "simulado":
        resultado = operar(cenario, pedido.fio, saida)
    else:
        resultado = na_vm(cru, cenario, pedido.fio, saida)
    return SAIDA[resultado["veredito"]], resultado


def so_o_json(rodar_o_pedido: Callable[[Path], tuple[int, dict[str, Any]]], saida: Path) -> int:
    saida.mkdir(parents=True, exist_ok=True)
    for velho in ARQUIVOS.values():
        (saida / velho).unlink(missing_ok=True)
    sys.stdout.flush()
    de_verdade = os.dup(1)
    diario = os.open(saida / "operar.log", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.dup2(diario, 1)
    try:
        try:
            rc, resultado = rodar_o_pedido(saida)
        except Exception as erro:
            traceback.print_exc()
            rc, resultado = SAIDA[rodar.NAO_MEDIDO], nao_medido(f"o comando quebrou: {type(erro).__name__}: {erro}")
        limpo = escrever(resultado, saida / RESULTADO)
        sys.stdout.flush()
    finally:
        os.dup2(de_verdade, 1)
        os.close(diario)
        os.close(de_verdade)
    del limpo["fitas"]
    limpo |= {"arquivos": arquivos(saida), "escritos_ao_todo": len(limpo["escritos"]),
              "escritos": limpo["escritos"][:ESCRITOS_NA_SAIDA]}
    print(json.dumps(limpo, ensure_ascii=False), flush=True)
    return rc


def main(argumentos: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="opera os controles virtuais e responde em JSON")
    de_onde = ap.add_mutually_exclusive_group(required=True)
    de_onde.add_argument("--roteiro", type=Path)
    de_onde.add_argument("--dentro", help=argparse.SUPPRESS)
    ap.add_argument("--fio", choices=sorted(FIOS), default="simulado")
    ap.add_argument("--saida", type=Path)
    pedido = ap.parse_args(argumentos)
    saida = pedido.saida or Path(os.environ.get("BANCADA_SAIDA") or tempfile.mkdtemp(prefix="operar-"))
    return so_o_json(lambda pasta: pedir(pedido, pasta), saida.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
