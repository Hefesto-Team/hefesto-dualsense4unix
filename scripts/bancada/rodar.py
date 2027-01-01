#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))

from bancada.contrato import (
    ANTES,
    CENARIOS,
    DEPOIS,
    ESTADOS,
    HERDADOS,
    MODULOS_DA_ARVORE,
    NA_MAQUINA,
    NIVEIS,
    RAIZ,
    RECIBOS,
    VOLTAS_DO_VERDE,
    Cenario,
    Espera,
    Estimulo,
    Leitura,
    Observador,
    Passo,
    Produto,
    Recibos,
    Veredito,
    a_promover,
    guardar_recibos,
    julgar,
    lados_de,
    ler_cenario,
    ler_recibos,
    quer_a_maquina_nua,
    quer_uma_maquina_por_volta,
    recibos_das_voltas,
    soma_do_cenario,
    somas_dos_cenarios,
)
from bancada.pecas import as_pecas

PASSOU, REPROVOU, NAO_MEDIDO = ESTADOS
ABERTO = "defeito_aberto"
MORDEU = "mordeu"
NAO_REPRODUZ = "nao_reproduz"
PIOR = (PASSOU, MORDEU, ABERTO, NAO_MEDIDO, NAO_REPRODUZ, REPROVOU)
DITO = {PASSOU: "passou", MORDEU: "mordeu", ABERTO: "defeito aberto", NAO_MEDIDO: "não medido",
        NAO_REPRODUZ: "não reproduz", REPROVOU: "reprovou"}
SAIDA = {PASSOU: 0, MORDEU: 0, ABERTO: 0, REPROVOU: 1, NAO_REPRODUZ: 1, NAO_MEDIDO: 3}
OUTRO_CONTRATO = "scripts.bancada.contrato"
PASSO_DA_LEITURA_S = 0.05
QUANTAS_LEITURAS = 8
FOLGA_POR_CENARIO_S = 45.0
FOLGA_DA_MAQUINA_S = 90.0
ROUBO_MAXIMO = 0.05
FATIA_DO_ROUBO_S = 1.0
TRANCO_MAXIMO = 2
FATIA_DO_TRANCO_S = 0.1
TENTATIVAS_NO_ENGASGO = 3
ENGASGOU = "a máquina virtual engasgou"
RELATORIOS = "relatorios.jsonl"
NOTEBOOK = "notebook.txt"
KERNEL = "versao-do-kernel.txt"
MODULOS_DO_KERNEL = Path("/sys/module")
DA_CASA = ("hid_nintendo", "hid_playstation", "usb_f_hid")
DE_FORA = " de fora da árvore"
SEM_MODULO = "nenhum módulo da casa"
SEM_COMMIT = "há mudança sem commit no que a máquina virtual recebe, e o recibo só vale para um commit"
ONDE = {"kernel": NA_MAQUINA, "pousado": "pousado", "simulado": "simulado"}


@dataclass
class Pecas:
    estimulos: list[Estimulo] = field(default_factory=list)
    observadores: list[Observador] = field(default_factory=list)
    faltam: dict[str, str] = field(default_factory=dict)


def juntar(modulos: Iterable[str] | None = None) -> Pecas:
    pecas = Pecas()
    for nome in as_pecas() if modulos is None else modulos:
        try:
            modulo = importlib.import_module(f"bancada.{nome}")
            if any(OUTRO_CONTRATO in (getattr(x, "__module__", ""), getattr(x, "__name__", ""))
                   for x in vars(modulo).values()):
                raise ImportError(f"o contrato é «bancada.contrato», e veio «{OUTRO_CONTRATO}»")
            estimulos = [f() for f in getattr(modulo, "ESTIMULOS", ())]
            observadores = [f() for f in getattr(modulo, "OBSERVADORES", ())]
        except Exception as erro:
            pecas.faltam[nome] = f"{type(erro).__name__}: {erro}"
            continue
        pecas.estimulos += estimulos
        pecas.observadores += observadores
    for o_que, donos in (("gesto", [x.gestos for x in pecas.estimulos]),
                         ("canal", [x.canais for x in pecas.observadores])):
        vistos: set[str] = set()
        for nomes in donos:
            if vistos & nomes:
                raise ValueError(f"{o_que} com dois donos: {sorted(vistos & nomes)}")
            vistos |= nomes
    return pecas


def motivo_do_nivel(cenario: Cenario) -> str:
    if cenario.nivel == "humano":
        return f"pede uma pessoa: {cenario.porque}"
    if cenario.nivel == "pousado" and os.environ.get("BANCADA_POUSADO") != "1":
        return "os controles pousados só com BANCADA_POUSADO=1, por quem coordena"
    if cenario.nivel == "kernel" and os.environ.get("BANCADA_NA_VM") != "1":
        return "o nível kernel só roda dentro da máquina virtual"
    return ""


def o_roubo() -> list[tuple[int, int]]:
    nucleos = [[int(n) for n in linha.split()[1:9]]
               for linha in Path("/proc/stat").read_text().splitlines()
               if linha.startswith("cpu") and linha[3].isdigit()]
    return [(contas[7], sum(contas)) for contas in nucleos]


def o_dito(saida: Path, arquivo: str) -> str:
    dito = saida / arquivo
    return " ".join(re.sub(r"[^\w .+-]", " ", dito.read_text(encoding="utf-8")).split()) if dito.is_file() else ""


def os_modulos_medidos(saida: Path) -> tuple[dict[str, str], str]:
    lista = saida / MODULOS_DA_ARVORE
    if not lista.is_file():
        return {}, "a máquina virtual não recebeu os módulos da árvore"
    ditos = dict(linha.split("\t", 1) for linha in lista.read_text(encoding="utf-8").splitlines() if "\t" in linha)
    medidos, motivos = {}, []
    for nome in DA_CASA:
        if not (MODULOS_DO_KERNEL / nome).is_dir():
            continue
        da_arvore, _, sem = ditos.get(nome, "").partition("\t")
        marca = MODULOS_DO_KERNEL / nome / "srcversion"
        medidos[nome] = marca.read_text(encoding="ascii").strip() if marca.is_file() else "sem srcversion"
        if not da_arvore or medidos[nome] != da_arvore:
            motivos.append(f"o {nome} carregado ({medidos[nome]}) não é o da árvore ({da_arvore or sem or 'a construção não o disse'})")
            medidos[nome] += DE_FORA
    return medidos, "; ".join(motivos)


def pior(estados: Iterable[str]) -> str:
    return max(estados, key=PIOR.index, default=NAO_MEDIDO)


class Ensaio:
    def __init__(self, cenario: Cenario, pecas: Pecas,
                 relogio: Callable[[], float] = time.monotonic,
                 dormir: Callable[[float], None] = time.sleep,
                 roubo: Callable[[], list[tuple[int, int]]] = o_roubo) -> None:
        self.cenario, self.pecas = cenario, pecas
        self.relogio, self.dormir, self.roubo = relogio, dormir, roubo
        self.amostras: list[tuple[float, list[tuple[int, int]]]] = []
        self.juizos: list[Veredito] = []
        self.passos: list[dict[str, Any]] = []
        self.vistos: set[tuple[str, int | None, str]] = set()
        self.quebrou = ""
        self.quebradas: dict[int, str] = {}

    def rodar(self) -> list[Veredito]:
        self.quebrou = motivo_do_nivel(self.cenario)
        montadas: list[Any] = []
        if not self.quebrou:
            self._montar(montadas)
        self.inicio = desde = self.relogio()
        self._anotar_o_roubo()
        try:
            for item in self.cenario.roteiro:
                if isinstance(item, Passo):
                    desde = self.relogio()
                    self._fazer(item)
                    self._anotar_o_roubo()
                else:
                    self.juizos.append(self._esperar(item, desde))
            self._controle_positivo()
        finally:
            for peca in reversed(montadas):
                try:
                    (peca.parar if hasattr(peca, "parar") else peca.desmontar)()
                except Exception as erro:
                    self.passos.append({"faz": f"desmontar {type(peca).__name__}",
                                        "erro": str(erro)})
        return self.juizos

    def _montar(self, montadas: list[Any]) -> None:
        do_roteiro = {passo.faz for passo in self.cenario.roteiro if isinstance(passo, Passo)}
        canais = {passo.canal for passo in self.cenario.roteiro if isinstance(passo, Espera)}
        observadores, estimulos = self.pecas.observadores, self.pecas.estimulos
        if self.cenario.nivel == "pousado":
            observadores = [x for x in observadores if canais & x.canais]
            estimulos = [x for x in estimulos if do_roteiro & x.gestos]
        pecas: list[Any] = [*observadores, *estimulos]
        for peca in pecas:
            montadas.append(peca)
            try:
                peca.comecar(self.cenario) if hasattr(peca, "comecar") else peca.montar(
                    self.cenario)
            except Exception as erro:
                motivo = f"{type(peca).__name__} não montou: {type(erro).__name__}: {erro}"
                self.quebradas[id(peca)] = motivo
                if self._e_do_chao(peca):
                    self.quebrou = self.quebrou or motivo

    def _e_do_chao(self, peca: Any) -> bool:
        gestos: frozenset[str] = getattr(peca, "gestos", frozenset())
        return "servico.sobe" in gestos or bool(
            self.cenario.mesa and any(g.startswith("controle.") for g in gestos))

    def _dono(self, pecas: Sequence[Any], atributo: str, nome: str) -> tuple[Any, str]:
        for peca in pecas:
            if nome in getattr(peca, atributo):
                return peca, self.quebradas.get(id(peca), "")
        faltam = ", ".join(self.pecas.faltam) or "nenhum módulo"
        return None, f"ninguém entende «{nome}» (não carregou: {faltam})"

    def _fazer(self, passo: Passo) -> None:
        feito: dict[str, Any] = {"faz": passo.faz, "em": passo.em}
        self.passos.append(feito)
        if self.quebrou:
            feito["erro"] = "não feito"
            return
        peca, motivo = self._dono(self.pecas.estimulos, "gestos", passo.faz)
        if not motivo:
            try:
                peca.fazer(passo)
                return
            except Exception as erro:
                motivo = f"{type(erro).__name__}: {erro}"
        feito["erro"] = motivo
        self.quebrou = f"o passo «{passo.faz}» não saiu: {motivo}"

    def _anotar_o_roubo(self) -> None:
        self.amostras.append((self.relogio(), self.roubo()))

    def vigiar_o_roubo(self, parou: threading.Event) -> None:
        while not parou.wait(PASSO_DA_LEITURA_S):
            self._anotar_o_roubo()

    def _o_roubo_desde(self, desde: float) -> tuple[float, int]:
        amostras = sorted((a for a in self.amostras if a[0] >= desde), key=lambda a: a[0])
        media, tranco, base = 0.0, 0, 0
        for n, (quando, contas) in enumerate(amostras[1:], 1):
            antes, eram = amostras[n - 1]
            if quando - antes <= FATIA_DO_TRANCO_S:
                tranco = max(tranco, *(c[0] - e[0] for c, e in zip(contas, eram, strict=True)))
            if quando - amostras[base][0] >= FATIA_DO_ROUBO_S:
                roubado, total = (sum(c[k] for c in contas) - sum(c[k] for c in amostras[base][1])
                                  for k in (0, 1))
                media, base = max(media, roubado / max(1, total)), n
        return media, tranco

    def _com_o_engasgo(self, peca: Any, veredito: Veredito, desde: float) -> Veredito:
        espera = veredito.espera
        if veredito.passou or espera.ausente or espera.canal not in getattr(
                peca, "no_compasso", ()):
            return veredito
        media, tranco = self._o_roubo_desde(desde)
        tomou = (f"o computador de fora tomou {media:.0%} do processador, e um núcleo "
                 f"por {tranco * 1000 // os.sysconf('SC_CLK_TCK')} ms seguidos")
        if media <= ROUBO_MAXIMO and tranco <= TRANCO_MAXIMO:
            return replace(veredito, porque=f"{veredito.porque}; {tomou}")
        return replace(veredito, estado=NAO_MEDIDO, porque=f"{ENGASGOU}: {tomou}")

    def _esperar(self, espera: Espera, desde: float) -> Veredito:
        if self.quebrou:
            return Veredito(espera, NAO_MEDIDO, porque=self.quebrou)
        peca, motivo = self._dono(self.pecas.observadores, "canais", espera.canal)
        if motivo:
            return Veredito(espera, NAO_MEDIDO, porque=motivo)
        comecou = self.relogio()
        visto: list[Leitura] = []
        chaves: set[str] = set()
        while True:
            try:
                for leitura in peca.ler(espera.canal, espera.em, desde):
                    if (chave := repr(leitura)) not in chaves:
                        chaves.add(chave)
                        visto.append(leitura)
                veredito = julgar(espera, visto)
            except Exception as erro:
                return Veredito(espera, NAO_MEDIDO, tuple(visto),
                                f"{type(erro).__name__}: {erro}")
            self.vistos.update((espera.canal, x.em, campo) for x in visto for campo in ("", *x.campos))
            self._anotar_o_roubo()
            levou = self.relogio() - comecou
            if levou >= espera.ate_s or veredito.passou != espera.ausente:
                return self._com_o_engasgo(peca, replace(veredito, levou_s=round(levou, 3)), desde)
            self.dormir(PASSO_DA_LEITURA_S)

    def _enxergou(self, espera: Espera) -> bool:
        achados = {campo for canal, lugar, campo in self.vistos if canal == espera.canal and espera.em in (None, lugar)}
        return achados >= {"", *espera.campos}

    def _controle_positivo(self) -> None:
        for n, juizo in enumerate(self.juizos):
            espera, canal, em = juizo.espera, juizo.espera.canal, juizo.espera.em
            if not espera.ausente or not juizo.passou or self._enxergou(espera):
                continue
            porque = "o canal nunca viu nada neste cenário" + (f" no lugar {em}" if em is not None else "")
            porque += f" com {', '.join(espera.campos)}" if espera.campos else ""
            peca, _ = self._dono(self.pecas.observadores, "canais", canal)
            try:
                lidas = peca.ler(canal, em, self.inicio)
                self.vistos.update((canal, em, campo) for x in lidas for campo in ("", *x.campos))
                if self._enxergou(espera):
                    continue
            except Exception as erro:
                porque = f"{type(erro).__name__}: {erro}"
            self.juizos[n] = replace(juizo, estado=NAO_MEDIDO, porque=porque)


def o_estado(cenario: Cenario, juizos: Sequence[Veredito], lado: str) -> tuple[str, str]:
    if lado == DEPOIS and not cenario.reproduz:
        return pior(j.estado for j in juizos), cenario.porque
    defeito = cenario.reproduz or ", ".join(cura["o_que"] for cura in cenario.guarda)
    if any(j.estado == NAO_MEDIDO for j in juizos):
        return NAO_MEDIDO, f"o defeito {defeito} não se mediu"
    if lado == ANTES and all(j.passou for j in juizos):
        return NAO_REPRODUZ, "a cura saiu e o cenário passou em tudo"
    marcados = [j for j in juizos if j.espera.morde]
    if marcados and not all(j.passou or j.espera.morde for j in juizos):
        return REPROVOU, "reprovou fora da espera em que o defeito aparece"
    if any(j.passou for j in marcados) or all(j.passou for j in juizos):
        return REPROVOU, ("a cura saiu e só parte das esperas marcadas reprovou" if lado == ANTES else
                          f"{defeito} não aparece mais: tire a marca «reproduz»")
    onde = ", ".join(dict.fromkeys(j.espera.canal for j in juizos if not j.passou))
    return (MORDEU if lado == ANTES else ABERTO), f"{defeito}, em «{onde}»"


def relatar(cenario: Cenario, pecas: Pecas, lado: str = DEPOIS) -> dict[str, Any]:
    comecou = time.monotonic()
    ensaio = Ensaio(cenario, pecas)
    diarios: list[str] = []
    for olho in pecas.observadores:
        if (guardar := getattr(olho, "diario", None)) is not None:
            parar = olho.parar

            def com_o_diario(guardar: Any = guardar, parar: Any = parar) -> None:
                try:
                    diarios.append(guardar())
                finally:
                    parar()

            olho.parar = com_o_diario  # type: ignore[method-assign]
    parou = threading.Event()
    vigia = threading.Thread(target=ensaio.vigiar_o_roubo, args=(parou,), daemon=True)
    vigia.start()
    try:
        juizos = ensaio.rodar()
    finally:
        parou.set()
        vigia.join()
        for olho in pecas.observadores:
            vars(olho).pop("parar", None)
    estado, nota = o_estado(cenario, juizos, lado)
    medidos: dict[str, Any] = {}
    if cenario.nivel == "kernel" and not motivo_do_nivel(cenario):
        medidos["modulos"], outro = os_modulos_medidos(saida := Path(os.environ["BANCADA_SAIDA"]))
        medidos["notebook"], medidos["kernel"] = o_dito(saida, NOTEBOOK), o_dito(saida, KERNEL)
        medidos["herdados"] = o_dito(saida, HERDADOS)
        if outro and os.environ.get("BANCADA_NUA") != "1":
            estado, nota = NAO_MEDIDO, outro
    relato = {
        "cenario": cenario.id, "lado": lado, "nivel": cenario.nivel, "prova": list(cenario.prova),
        "estado": estado, "nota": nota, "levou_s": round(time.monotonic() - comecou, 2),
        "passos": ensaio.passos, "faltam": pecas.faltam,
        **medidos,
        "esperas": [{**asdict(j.espera), "estado": j.estado, "porque": j.porque,
                     "levou_s": j.levou_s,
                     "visto": [asdict(x) for x in j.visto[-QUANTAS_LEITURAS:]]} for j in juizos],
    }
    if not all(j.passou for j in juizos):
        relato["diario"] = "\n".join(diarios)
    return relato


def mascarado(relato: dict[str, Any]) -> str:
    from hefesto_dualsense4unix.utils.logging_config import mascarar_a_linha

    if relato.get("diario"):
        relato["diario"] = [mascarar_a_linha(x) for x in relato["diario"].splitlines()]
    return mascarar_a_linha(json.dumps(relato, ensure_ascii=False, default=str))


def a_condicao(espera: dict[str, Any]) -> str:
    partes = [f"{sinal} {espera[chave]!r}" for chave, sinal in
              (("igual", "="), ("minimo", ">="), ("maximo", "<=")) if espera[chave] is not None]
    partes += [f"{campo}={valor!r}" for campo, valor in espera.get("campos", {}).items()]
    lugar = f" (controle {espera['em']})" if espera["em"] is not None else ""
    return f"{'sem ' if espera['ausente'] else ''}{espera['canal']}{lugar} {' '.join(partes)}".strip()


def os_modulos_ditos(relato: Mapping[str, Any]) -> str:
    if (modulos := relato.get("modulos")) is None:
        return ""
    return ", ".join(f"{nome} {marca}" for nome, marca in sorted(modulos.items())) or SEM_MODULO


def dizer(relato: dict[str, Any]) -> None:
    for espera in relato["esperas"]:
        ultimo = espera["visto"][-1]["valor"] if espera["visto"] else "nada"
        if espera.get("campos") and espera["visto"]:
            ultimo = (ultimo, espera["visto"][-1]["campos"])
        porque = f": {espera['porque']}; por último, {ultimo!r}" if espera["porque"] else ""
        print(f"  {DITO[espera['estado']]:<10} {a_condicao(espera)} [{espera['levou_s']:g} s]{porque}")
    if modulos := os_modulos_ditos(relato):
        print(f"  módulos    {modulos}")
    if notebook := relato.get("notebook"):
        print(f"  notebook   {notebook}")
    if kernel := relato.get("kernel"):
        print(f"  kernel     {kernel}")
    if herdados := relato.get("herdados"):
        print(f"  herdados   {herdados} do produto do PC saíram antes do retrato de partida")
    nota = f" ({relato['nota']})" if relato["nota"] else ""
    if relato.get("tentativas", 1) > 1:
        nota += f" na {relato['tentativas']}ª tentativa"
    print(f"{DITO[relato['estado']].upper():<10} {relato['cenario']} ({relato['lado']}){nota} [{relato['levou_s']:g} s]",
          flush=True)


def nao_medido(cenario: Cenario, porque: str, lado: str) -> dict[str, Any]:
    return {"cenario": cenario.id, "lado": lado, "nivel": cenario.nivel, "prova": list(cenario.prova),
            "estado": NAO_MEDIDO, "nota": porque, "levou_s": 0.0, "passos": [], "faltam": {},
            "esperas": []}


def escolher(nomes: Sequence[str], todos: bool, nivel: str | None, pasta: Path) -> list[Path]:
    if not (nomes or todos or nivel):
        raise SystemExit("rodar.py: diga o cenário, --todos ou --nivel")
    achados = [Path(n) if Path(n).is_file() else pasta / f"{Path(n).stem}.json" for n in nomes]
    if todos or nivel:
        achados += sorted(pasta.glob("*.json"))
    if sumidos := [str(a) for a in achados if not a.is_file()]:
        raise SystemExit(f"rodar.py: cenário que não existe: {', '.join(sumidos)}")
    unicos = list(dict.fromkeys(a.resolve() for a in achados))
    de_quem: dict[str, Path] = {}
    if repetido := next((c.id for a in unicos if de_quem.setdefault((c := ler_cenario(a)).id, a) != a), ""):
        raise SystemExit(f"rodar.py: dois arquivos com o mesmo id: {repetido}")
    return [a for a in unicos if nivel is None or ler_cenario(a).nivel == nivel]


def o_teto_s(cenarios: Iterable[Cenario], vezes: int) -> int:
    soma = sum(FOLGA_POR_CENARIO_S + sum(i.por_s if isinstance(i, Passo) else i.ate_s
                                         for i in variante.roteiro) for c in cenarios for variante in lados_de(c).values())
    return math.ceil(FOLGA_DA_MAQUINA_S + vezes * TENTATIVAS_NO_ENGASGO * soma)


def engasgou(relato: dict[str, Any]) -> bool:
    return relato["estado"] == NAO_MEDIDO and any(
        e["porque"].startswith(ENGASGOU) for e in relato.get("esperas", ()))


def sem_engasgo(cenario: Cenario, lado: str) -> dict[str, Any]:
    for tentativa in range(1, TENTATIVAS_NO_ENGASGO + 1):
        relato = {**relatar(cenario, juntar(), lado), "tentativas": tentativa}
        if not engasgou(relato):
            break
    return relato


def rodar_aqui(caminhos: Sequence[Path], vezes: int, relatorio: Path) -> list[dict[str, Any]]:
    relatos = []
    with relatorio.open("a", encoding="utf-8") as saida:
        for caminho in caminhos:
            for lado, cenario in (par for par in lados_de(ler_cenario(caminho)).items() for _ in range(vezes)):
                cru = mascarado(sem_engasgo(cenario, lado))
                saida.write(cru + "\n")
                saida.flush()
                os.fsync(saida.fileno())
                relatos.append(json.loads(cru))
                dizer(relatos[-1])
    return relatos


def rodar_na_vm(caminhos: Sequence[Path], vezes: int, pasta: Path) -> list[dict[str, Any]]:
    sozinhos = [c for c in caminhos if quer_uma_maquina_por_volta(ler_cenario(c))]
    comuns = [c for c in caminhos if c not in sozinhos]
    relatos = numa_maquina(comuns, vezes, pasta / "comuns", {}) if comuns else []
    for ordem, caminho in enumerate(c for c in sozinhos for _ in range(vezes)):
        nua = {"BANCADA_NUA": "1"} if quer_a_maquina_nua(ler_cenario(caminho)) else {}
        relatos += numa_maquina([caminho], 1, pasta / f"sozinho-{ordem}", nua)
    return relatos


def numa_maquina(caminhos: Sequence[Path], vezes: int, pasta: Path,
                 mais: dict[str, str]) -> list[dict[str, Any]]:
    cenarios = [ler_cenario(c) for c in caminhos]
    fora = [c for c in caminhos if not c.is_relative_to(RAIZ)]
    if fora:
        raise SystemExit(f"rodar.py: o cenário do kernel mora na árvore: {fora[0]}")
    ambiente = {**os.environ, "BANCADA_TRAZER": str(pasta)}
    ambiente.setdefault("BANCADA_TETO_S", str(o_teto_s(cenarios, vezes)))
    aqui = RAIZ / "scripts" / "bancada"
    feito = subprocess.run(
        ["bash", str(aqui / "vm.sh"), str(RAIZ), "--",
         "env", *(f"{c}={v}" for c, v in mais.items()), "bash",
         "scripts/bancada/dentro_da_vm/casa.sh", "python3", "scripts/bancada/rodar.py", "--dentro",
         "--vezes", str(vezes), *(str(c.relative_to(RAIZ)) for c in caminhos)],
        env=ambiente, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
    trazido = pasta / RELATORIOS
    linhas = trazido.read_text(encoding="utf-8").splitlines() if trazido.is_file() else []
    relatos = [json.loads(x) for x in linhas]
    for relato in relatos:
        dizer(relato)
    for cenario, lado in ((c, lado) for c in cenarios for lado in lados_de(c)):
        faltam = vezes - sum(1 for r in relatos if (r["cenario"], r["lado"]) == (cenario.id, lado))
        for _ in range(faltam):
            relatos.append(json.loads(mascarado(nao_medido(
                cenario, f"a máquina virtual saiu com {feito.returncode} e {len(linhas)} relatos, sem o "
                         f"deste cenário: {feito.stdout[-300:]}", lado))))
            dizer(relatos[-1])
    return relatos


def fechar(relatos: Sequence[dict[str, Any]]) -> dict[str, Any]:
    voltas: dict[tuple[str, str], list[str]] = {}
    medidos: dict[tuple[str, str], set[str]] = {}
    for relato in relatos:
        chave = (relato["cenario"], relato.get("lado", DEPOIS))
        voltas.setdefault(chave, []).append(relato["estado"])
        if not engasgou(relato):
            medidos.setdefault(chave, set()).add(relato["estado"])
    instaveis = sorted(c for c, vistos in medidos.items() if len(vistos) > 1)
    corridas = [{"cenario": c[0], "lado": c[1], "estado": REPROVOU if c in instaveis else pior(e), "voltas": len(e)}
                for c, e in voltas.items()]
    return {"estado": pior(c["estado"] for c in corridas), "corridas": corridas, "instaveis": instaveis,
            "relatos": list(relatos)}


def rodou(relato: dict[str, Any]) -> bool:
    return not engasgou(relato) and (relato["estado"] != NAO_MEDIDO or any(e["visto"] for e in relato["esperas"]))


def o_lugar(relato: Mapping[str, Any]) -> str:
    no = f" no {notebook}" if (notebook := relato.get("notebook")) else ""
    ditos = os_modulos_ditos(relato)
    return ONDE[relato["nivel"]] + no + (f" ({ditos})" if ditos else "")


def recibos_de(relatos: Sequence[dict[str, Any]], somas: Mapping[str, str], produto: Produto,
               dia: str) -> list[dict[str, Any]]:
    valem = [r for r in relatos if rodou(r) and r["cenario"] in somas]
    onde = {(r["cenario"], r.get("lado", DEPOIS)): (o_lugar(r), r.get("kernel", "")) for r in valem}
    return [{**c, "estado": DITO[c["estado"]], "soma": somas[c["cenario"]], "produto": produto(c["cenario"], c["lado"]),
             "data": dia, "onde": lugar, "kernel": kernel, "commit": produto.commit}
            for c in fechar(valem)["corridas"] for lugar, kernel in [onde[c["cenario"], c["lado"]]]]


def promover(voltas: Recibos, arquivo: Path) -> None:
    novos = a_promover(voltas, ler_recibos(arquivo), somas_dos_cenarios(CENARIOS), Produto())
    guardar_recibos(novos.values(), arquivo)
    print(f"recibos levados à árvore: {', '.join(' '.join(chave) for chave in sorted(novos)) or 'nenhum'}")


def converter(saidas: Iterable[Path], ponto: str, arquivo: Path) -> int:
    produto = Produto(ponto)
    for saida in saidas:
        relatos = json.loads(saida.read_text(encoding="utf-8"))["relatos"]
        textos = {nome: produto.cenario(nome) for nome in {r["cenario"] for r in relatos}}
        somas = {nome: soma_do_cenario(texto) for nome, texto in textos.items() if texto}
        novos = guardar_recibos(recibos_de(relatos, somas, produto,
                                           date.fromtimestamp(saida.stat().st_mtime).isoformat()), arquivo)
        print(f"{saida.name}: {', '.join(r['estado'] for r in novos.values()) or 'sem recibo'}")
    return 0


def main(argumentos: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="roda os cenários da bancada")
    ap.add_argument("cenarios", nargs="*")
    ap.add_argument("--todos", action="store_true")
    ap.add_argument("--nivel", choices=NIVEIS)
    ap.add_argument("--vezes", type=int, default=1)
    ap.add_argument("--saida", type=Path)
    ap.add_argument("--dentro", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--recibos-de", metavar="COMMIT",
                    help="converte em recibos das voltas as saídas do --saida, dadas no lugar dos cenários")
    ap.add_argument("--gravar-recibo", action="store_true",
                    help="leva à árvore o recibo verde da volta; sem cenário, os das voltas já feitas")
    pedido = ap.parse_args(argumentos)
    if pedido.recibos_de:
        return converter(map(Path, pedido.cenarios), pedido.recibos_de, recibos_das_voltas())
    if pedido.gravar_recibo and not (pedido.cenarios or pedido.todos or pedido.nivel):
        promover(ler_recibos(recibos_das_voltas()), RECIBOS)
        return 0
    if pedido.vezes < 1:
        ap.error("--vezes começa em 1")
    if pedido.gravar_recibo and pedido.vezes < VOLTAS_DO_VERDE:
        ap.error(f"--gravar-recibo pede --vezes {VOLTAS_DO_VERDE} ou mais: com menos, o instável não aparece")
    caminhos = escolher(pedido.cenarios, pedido.todos, pedido.nivel, CENARIOS)
    if not caminhos:
        raise SystemExit("rodar.py: nenhum cenário neste nível")
    if pedido.dentro:
        relatos = rodar_aqui(caminhos, pedido.vezes, Path(os.environ["BANCADA_SAIDA"]) / RELATORIOS)
        return SAIDA[fechar(relatos)["estado"]]
    produto = Produto()
    if not produto.commit and pedido.gravar_recibo:
        raise SystemExit(f"rodar.py: {SEM_COMMIT}")
    somas = {c.stem: soma_do_cenario(c.read_text(encoding="utf-8")) for c in caminhos if c.is_relative_to(CENARIOS)}
    with tempfile.TemporaryDirectory(prefix="bancada-") as temporaria:
        pasta = Path(temporaria)
        do_kernel = [c for c in caminhos if ler_cenario(c).nivel == "kernel"]
        daqui = [c for c in caminhos if c not in do_kernel]
        relatos = rodar_aqui(daqui, pedido.vezes, pasta / "daqui.jsonl") if daqui else []
        if do_kernel:
            relatos += rodar_na_vm(do_kernel, pedido.vezes, pasta)
    inteiro = fechar(relatos)
    novos = guardar_recibos(recibos_de(relatos, somas, produto, date.today().isoformat()) if produto.commit else [],
                            recibos_das_voltas())
    if pedido.gravar_recibo:
        promover(novos, RECIBOS)
    if not produto.commit:
        print(f"sem recibo: {SEM_COMMIT}")
    if pedido.saida:
        pedido.saida.write_text(json.dumps(inteiro, ensure_ascii=False, indent=1) + "\n",
                                encoding="utf-8")
    for nome, lado in inteiro["instaveis"]:
        print(f"INSTÁVEL   {nome} ({lado}): o veredito mudou entre as {pedido.vezes} vezes")
    contas = [f"{sum(1 for c in inteiro['corridas'] if c['estado'] == x)} {DITO[x]}" for x in PIOR]
    print(f"---- {len(caminhos)} cenários: {', '.join(contas)}")
    return SAIDA[inteiro["estado"]]


if __name__ == "__main__":
    raise SystemExit(main())
