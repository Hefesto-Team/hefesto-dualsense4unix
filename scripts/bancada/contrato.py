from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, fields
from functools import cached_property
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

RAIZ = Path(__file__).resolve().parents[2]
CENARIOS = RAIZ / "scripts" / "bancada" / "cenarios"
MAPA = RAIZ / "docs" / "data" / "mapa-da-bancada.csv"
RECIBOS = RAIZ / "docs" / "data" / "recibos-da-bancada.csv"
COLUNAS_DO_RECIBO = ("cenario", "soma", "lado", "produto", "estado", "voltas", "data", "onde", "commit", "kernel", "firmware")
SO_DE_ALGUNS = frozenset({"kernel", "firmware"})
DEPOIS, ANTES, APARELHO = LADOS = ("depois", "antes", "aparelho")
VERDE = {DEPOIS: "passou", ANTES: "mordeu", APARELHO: "passou"}
VOLTAS_DO_VERDE = 3
DO_PRODUTO = ("src/", "assets/", "scripts/")
FORA_DO_PRODUTO = ("scripts/bancada/cenarios/", "scripts/bancada/roteiros/", "scripts/bancada/mapa.py")
FICHAS = "tests/mordidas"
CURA_ARRANCADA = "casa.arranca"
Chave = tuple[str, str]
Recibos = dict[Chave, dict[str, str]]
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


def a_mordida(texto_da_ficha: str, ficha: str, o_que: str) -> tuple[str, str, str]:
    for m in json.loads(texto_da_ficha)["mordidas"]:
        if m["o_que"] == o_que:
            return m["arquivo"], m["de"], m["para"]
    raise LookupError(f"a ficha {ficha} não tem «{o_que}»")


def git(*pede: str) -> str:
    feito = subprocess.run(["git", *pede], cwd=RAIZ, capture_output=True, text=True, check=False)
    return feito.stdout if feito.returncode == 0 else ""


def o_commit(ponto: str = "") -> str:
    mudado = not ponto and git("status", "--porcelain", "--", *DO_PRODUTO, FICHAS, ":(glob)*.sh").strip()
    return "" if mudado else git("rev-parse", "--short=10", ponto or "HEAD").strip()


def decide_o_resultado(caminho: str) -> bool:
    da_raiz = "/" not in caminho and caminho.endswith(".sh")
    return (da_raiz or caminho.startswith(DO_PRODUTO)) and not caminho.startswith(FORA_DO_PRODUTO)


class Produto:
    def __init__(self, ponto: str = "") -> None:
        self._ponto = ponto

    @cached_property
    def commit(self) -> str:
        return o_commit(self._ponto)

    @cached_property
    def _arquivos(self) -> dict[str, str]:
        linhas = git("ls-tree", "-r", "-z", self.commit).split("\0") if self.commit else []
        return {caminho: dito for dito, _, caminho in (linha.partition("\t") for linha in linhas if linha)}

    def _texto(self, caminho: str) -> str:
        return git("show", f"{self.commit}:{caminho}")

    def cenario(self, nome: str) -> str:
        return next((self._texto(c) for c in self._arquivos
                     if c.startswith(FORA_DO_PRODUTO[0]) and c.endswith(f"/{nome}.json")), "")

    def _mordidas(self, cenario: str) -> list[tuple[str, str, str]]:
        cru = json.loads(self.cenario(cenario))
        citadas = [i["valores"] for i in cru["roteiro"] if i.get("faz") == CURA_ARRANCADA and "ficha" in i["valores"]]
        return [a_mordida(self._texto(f"{FICHAS}/{c['ficha']}.json"), **c) for c in citadas]

    def __call__(self, cenario: str, lado: str) -> str:
        partes = [f"{dito}\t{caminho}" for caminho, dito in sorted(self._arquivos.items()) if decide_o_resultado(caminho)]
        if not partes:
            return ""
        if lado == ANTES:
            try:
                partes.append(json.dumps(self._mordidas(cenario)))
            except (LookupError, ValueError):
                return ""
        return hashlib.sha256("\n".join(partes).encode()).hexdigest()[:10]


def ler_recibos(arquivo: Path) -> Recibos:
    if not arquivo.is_file():
        return {}
    with arquivo.open(encoding="utf-8", newline="") as aberto:
        linhas = [{**dict.fromkeys(COLUNAS_DO_RECIBO, ""), "lado": DEPOIS, **linha} for linha in csv.DictReader(aberto)]
    return {(linha["cenario"], linha["lado"]): linha for linha in linhas}


def recibos_das_voltas() -> Path:
    estado = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(estado) / "hefesto-bancada" / "recibos.csv"


def e_verde(recibo: Mapping[str, str]) -> bool:
    return recibo["estado"] == VERDE.get(recibo["lado"]) and int(recibo["voltas"] or 0) >= VOLTAS_DO_VERDE


def a_promover(das_voltas: Mapping[Chave, dict[str, str]], da_arvore: Mapping[Chave, dict[str, str]],
               somas: Mapping[str, str], produto: Callable[[str, str], str]) -> Recibos:
    return {chave: volta for chave, volta in das_voltas.items()
            if volta["soma"] == somas.get(chave[0]) and volta != da_arvore.get(chave)
            and volta["data"] >= da_arvore.get(chave, volta)["data"] and not volta["commit"].endswith("-mudado")
            and diz_a_maquina(volta)
            and e_verde(volta)
            and volta["produto"] and volta["produto"] == produto(*chave)}


def diz_a_maquina(recibo: Mapping[str, str]) -> bool:
    return not recibo["onde"].startswith(NA_MAQUINA) or bool(MAQUINA_DITA.fullmatch(recibo["onde"]))


def sem_modulo_dito(recibos: Mapping[Chave, Mapping[str, str]]) -> list[Chave]:
    return sorted(chave for chave, recibo in recibos.items() if not diz_a_maquina(recibo))


def gravar_recibos(recibos: Mapping[Chave, Mapping[str, str]], arquivo: Path) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with arquivo.open("w", encoding="utf-8", newline="") as aberto:
        escritor = csv.DictWriter(aberto, COLUNAS_DO_RECIBO, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(recibos[chave] for chave in sorted(recibos))


def guardar_recibos(novos: Iterable[Mapping[str, Any]], arquivo: Path) -> Recibos:
    montados: Recibos = {}
    for novo in novos:
        if novo["lado"] not in LADOS:
            raise ValueError(f"lado desconhecido no recibo de {novo['cenario']}: {novo['lado']}")
        montados[novo["cenario"], novo["lado"]] = {
            c: str(novo.get(c, "") if c in SO_DE_ALGUNS else novo[c]) for c in COLUNAS_DO_RECIBO}
    recibos = ler_recibos(arquivo)
    recibos |= {chave: novo for chave, novo in montados.items() if novo["data"] >= recibos.get(chave, novo)["data"]}
    if montados:
        gravar_recibos(recibos, arquivo)
    return montados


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
