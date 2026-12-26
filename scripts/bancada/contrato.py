from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

RAIZ = Path(__file__).resolve().parents[2]
CENARIOS = RAIZ / "scripts" / "bancada" / "cenarios"
MAPA = RAIZ / "docs" / "data" / "mapa-da-bancada.csv"
RECIBOS = RAIZ / "docs" / "data" / "recibos-da-bancada.csv"
COLUNAS_DO_RECIBO = ("cenario", "soma", "commit", "estado", "data", "onde")
NA_MAQUINA = "máquina virtual"
MAQUINA_DITA = re.compile(rf"{NA_MAQUINA} no [^()]+ \(.+\)")

Transporte = Literal["cabo", "radio"]
Modelo = Literal["dualsense", "edge", "dualshock4", "externo"]
Nivel = Literal["simulado", "kernel", "pousado", "humano"]
NIVEIS: tuple[Nivel, ...] = ("simulado", "kernel", "pousado", "humano")
Estado = Literal["passou", "reprovou", "nao_medido"]
ESTADOS: tuple[Estado, ...] = ("passou", "reprovou", "nao_medido")
DURAM: Mapping[str, frozenset[str]] = {
    "controle": frozenset({"botao", "eixo", "gatilho", "giro", "toque"}),
    "maquina": frozenset({"instala", "desinstala"}),
    "servico": frozenset(), "sessao": frozenset(), "casa": frozenset(),
}


@dataclass(frozen=True)
class Aparelho:
    lugar: int
    transporte: Transporte = "cabo"
    modelo: Modelo = "dualsense"
    gravacao: str = ""


@dataclass(frozen=True)
class Passo:
    faz: str
    em: int | None = None
    valores: Mapping[str, Any] = field(default_factory=dict)
    por_s: float = 0.0


@dataclass(frozen=True)
class Espera:
    canal: str
    em: int | None = None
    igual: Any = None
    minimo: float | None = None
    maximo: float | None = None
    ausente: bool = False
    ate_s: float = 2.0
    morde: bool = False


@dataclass(frozen=True)
class Cenario:
    id: str
    prova: tuple[str, ...]
    nivel: Nivel
    mesa: tuple[Aparelho, ...]
    roteiro: tuple[Passo | Espera, ...]
    jogo: str = ""
    reproduz: str = ""
    porque: str = ""


@dataclass(frozen=True)
class Leitura:
    canal: str
    em: int | None
    valor: Any
    instante: float


@dataclass(frozen=True)
class Veredito:
    espera: Espera
    estado: Estado
    visto: tuple[Leitura, ...] = ()
    porque: str = ""
    levou_s: float = 0.0

    def __post_init__(self) -> None:
        if self.estado not in ESTADOS:
            raise ValueError(f"estado desconhecido: {self.estado!r}")
        if self.estado == "nao_medido" and not self.porque:
            raise ValueError("o que não se mediu diz por quê")

    @property
    def passou(self) -> bool:
        return self.estado == "passou"


@runtime_checkable
class Estimulo(Protocol):
    gestos: frozenset[str]

    def montar(self, cenario: Cenario) -> None: ...

    def fazer(self, passo: Passo) -> None: ...

    def desmontar(self) -> None: ...


@runtime_checkable
class Observador(Protocol):
    canais: frozenset[str]

    def comecar(self, cenario: Cenario) -> None: ...

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]: ...

    def parar(self) -> None: ...


def _conhecidas(cru: Mapping[str, Any], tipo: type, onde: str) -> dict[str, Any]:
    if sobra := sorted(cru.keys() - {f.name for f in fields(tipo)}):
        raise ValueError(f"chave desconhecida em {onde}: {', '.join(sobra)}")
    return dict(cru)


def _item(cru: Mapping[str, Any], onde: str) -> Passo | Espera:
    if ("faz" in cru) == ("canal" in cru):
        raise ValueError(f"o item do roteiro tem «faz» ou «canal», um só: {dict(cru)}")
    tipo = Passo if "faz" in cru else Espera
    item = tipo(**_conhecidas(cru, tipo, f"{onde}, no roteiro"))
    if isinstance(item, Passo) and item.por_s:
        peca, _, gesto = item.faz.partition(".")
        if gesto not in DURAM.get(peca, {gesto}):
            raise ValueError(f"o gesto «{item.faz}» não usa «por_s», no roteiro de {onde}")
    return item


CANAIS_DE_ESTADO = frozenset({
    "fio.fundo", "jogo.cursor.x", "mira.andou.x", "partida.entrada", "partida.pausa", "partida.quadros", "unidade.fios"})
DESCEM_ATE_O_TETO = frozenset({"motores.nivel"})
TETOS_A_TROCAR = frozenset({
    ("passo-11-tom-no-controle-acima-de-cem", "fio.fundo"), ("passo-11-tom-no-controle-de-mentira", "fio.fundo")})


def teto_sozinho(espera: Espera) -> bool:
    return espera.maximo is not None and espera.igual is None and espera.minimo is None and not espera.ausente


def _solta_o_teto(cenario: str, item: Passo | Espera) -> bool:
    return (isinstance(item, Espera) and teto_sozinho(item) and item.canal in CANAIS_DE_ESTADO and item.ate_s > 0
            and (cenario, item.canal) not in TETOS_A_TROCAR)


def ler_cenario(caminho: Path) -> Cenario:
    onde = caminho.name
    cru = _conhecidas(json.loads(caminho.read_text(encoding="utf-8")), Cenario, onde)
    if cru["nivel"] not in NIVEIS:
        raise ValueError(f"nível desconhecido em {onde}: {cru['nivel']}")
    roteiro = tuple(_item(i, onde) for i in cru["roteiro"])
    if not any(isinstance(i, Espera) for i in roteiro):
        raise ValueError(f"cenário sem nenhuma espera não prova nada: {onde}")
    if solto := next((i.canal for i in roteiro if isinstance(i, Espera) and _solta_o_teto(cru["id"], i)), ""):
        raise ValueError(f"«{solto}» muda enquanto se lê, e o teto sozinho para na primeira leitura; use «ausente» com "
                         f"o piso logo acima do teto: {onde}")
    if not cru.get("reproduz") and any(isinstance(i, Espera) and i.morde for i in roteiro):
        raise ValueError(f"«morde» só vale no cenário que diz o defeito em «reproduz»: {onde}")
    if cru["nivel"] == "humano" and not cru.get("porque"):
        raise ValueError(f"o cenário que pede uma pessoa diz por quê em «porque»: {onde}")
    mesa = tuple(Aparelho(**_conhecidas(a, Aparelho, f"{onde}, na mesa")) for a in cru["mesa"])
    return Cenario(**{**cru, "prova": tuple(cru["prova"]), "mesa": mesa, "roteiro": roteiro})


def soma_do_cenario(texto: str) -> str:
    return hashlib.sha256(json.dumps(json.loads(texto), sort_keys=True).encode()).hexdigest()[:10]


def somas_dos_cenarios(pasta: Path = CENARIOS) -> dict[str, str]:
    return {a.stem: soma_do_cenario(a.read_text(encoding="utf-8")) for a in pasta.glob("**/*.json")}


def ler_recibos(arquivo: Path) -> dict[str, dict[str, str]]:
    if not arquivo.is_file():
        return {}
    with arquivo.open(encoding="utf-8", newline="") as aberto:
        return {linha["cenario"]: linha for linha in csv.DictReader(aberto)}


def recibos_das_voltas() -> Path:
    estado = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(estado) / "hefesto-bancada" / "recibos.csv"


def a_promover(das_voltas: Mapping[str, dict[str, str]], da_arvore: Mapping[str, dict[str, str]],
               somas: Mapping[str, str]) -> dict[str, dict[str, str]]:
    return {nome: volta for nome, volta in das_voltas.items()
            if volta["soma"] == somas.get(nome) and volta != da_arvore.get(nome)
            and volta["data"] >= da_arvore.get(nome, volta)["data"] and not volta["commit"].endswith("-mudado")
            and diz_a_maquina(volta)}


def diz_a_maquina(recibo: Mapping[str, str]) -> bool:
    return not recibo["onde"].startswith(NA_MAQUINA) or bool(MAQUINA_DITA.fullmatch(recibo["onde"]))


def sem_modulo_dito(recibos: Mapping[str, Mapping[str, str]]) -> list[str]:
    return sorted(nome for nome, recibo in recibos.items() if not diz_a_maquina(recibo))


def gravar_recibos(recibos: Mapping[str, Mapping[str, str]], arquivo: Path) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with arquivo.open("w", encoding="utf-8", newline="") as aberto:
        escritor = csv.DictWriter(aberto, COLUNAS_DO_RECIBO, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(recibos[nome] for nome in sorted(recibos))


def julgar(espera: Espera, visto: Sequence[Leitura]) -> Veredito:
    estranhos: list[str] = []

    def serve(leitura: Leitura) -> bool:
        v = leitura.valor
        if espera.igual is not None and v != espera.igual:
            return False
        try:
            return ((espera.minimo is None or bool(v >= espera.minimo))
                    and (espera.maximo is None or bool(v <= espera.maximo)))
        except TypeError:
            estranhos.append(type(v).__name__)
            return False

    servem = [serve(x) for x in visto]
    toda = teto_sozinho(espera) and espera.canal not in DESCEM_ATE_O_TETO
    casou = bool(servem) and all(servem) if toda else any(servem)
    if estranhos and (espera.ausente or not casou):
        return Veredito(espera, "reprovou", tuple(visto),
                        f"o canal «{espera.canal}» trouxe {estranhos[-1]}, que não se compara")
    if casou != espera.ausente:
        return Veredito(espera, "passou", tuple(visto))
    porque = ("apareceu o que não podia" if espera.ausente else
              "nada chegou no canal" if not visto else "chegou outro valor")
    return Veredito(espera, "reprovou", tuple(visto), porque)
