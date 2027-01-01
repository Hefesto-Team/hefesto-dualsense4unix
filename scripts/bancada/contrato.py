from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from functools import cached_property
from itertools import chain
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
MODELO = ("scripts/bancada/corpo.py", "scripts/bancada/controle.py", "scripts/bancada/gravacoes/corpos.json")
FICHAS = "tests/mordidas"
CURA_ARRANCADA = "casa.arranca"
DA_MAQUINA_NUA = ("maquina.instala", "maquina.desinstala")
DE_UMA_VOLTA_SO = (*DA_MAQUINA_NUA, "pacote.instala")
MODULOS_DA_ARVORE = "modulos.txt"
HERDADOS = "herdados.txt"
TRAVAM = ("mudou", "guarda", "arranca")
SO_GENTE = frozenset({"humano", "pousado"})
DO_DIARIO = "unidade.diario"
FONTE = "src/"
SALTOS = 2
ENTRE_ASPAS = re.compile(r"""["']([^"'\s]+)["']""")
IMPORTA = re.compile(r"^[ \t]*(?:from[ \t]+([\w.]+)[ \t]+import[ \t]+(\([^)]*\)|.+)|import[ \t]+(.+))$", re.M)
PALAVRA = re.compile(r"[\w.]+")
DA_ABA = re.compile(r"/interface/(?:aba|pacotes/a)(\d\d)(?:_|\.py$)")
SEM_TELA = frozenset({
    "ar", "casa", "controle", "entrada", "externo", "fio", "fios", "gatilho", "haptica", "ipc", "jogo", "luz", "mesa",
    "microfone", "mira", "motores", "no_do_som", "pads", "partida", "perfil", "quadros", "radio", "receptor", "saida",
    "sente", "servico", "servidor_de_som", "som", "tempo", "unidade", "vibracao", "voz",
})
REGRAS_DO_SOM = "assets/wireplumber"
ASSENTA_S = 20.0
Chave = tuple[str, str]
Recibos = dict[Chave, dict[str, str]]
NA_MAQUINA = "máquina virtual"
COMMIT = re.compile(r"[0-9a-f]{7,40}")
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
    campos: Mapping[str, Any] = field(default_factory=dict)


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
    guarda: tuple[Mapping[str, str], ...] = ()


@dataclass(frozen=True)
class Leitura:
    canal: str
    em: int | None
    valor: Any
    instante: float
    campos: Mapping[str, Any] = field(default_factory=dict)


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
    if isinstance(item, Espera) and "campos" in cru:
        if item.canal not in COM_CAMPOS:
            raise ValueError(f"o canal «{item.canal}» não devolve «campos», no roteiro de {onde}")
        if not isinstance(item.campos, dict) or not item.campos:
            raise ValueError(f"«campos» diz ao menos um campo e o valor dele, no roteiro de {onde}")
    return item


COM_CAMPOS = frozenset({"servico.estimulo", "unidade.diario"})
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


def a_mordida(texto_da_ficha: str, ficha: str, o_que: str) -> tuple[str, str, str]:
    for m in json.loads(texto_da_ficha)["mordidas"]:
        if m["o_que"] == o_que:
            return m["arquivo"], m["de"], m["para"]
    raise LookupError(f"a ficha {ficha} não tem «{o_que}»")


def a_cura(valores: Mapping[str, Any]) -> tuple[str, str, str]:
    if "ficha" not in valores:
        return valores["arquivo"], valores["de"], valores["para"]
    texto = (RAIZ / FICHAS / f"{valores['ficha']}.json").read_text(encoding="utf-8")
    return a_mordida(texto, valores["ficha"], valores["o_que"])


def _guarda(cenario: Cenario, onde: str) -> None:
    for cura in cenario.guarda:
        if not isinstance(cura, dict) or cura.keys() != {"ficha", "o_que"}:
            raise ValueError(f"cada cura de «guarda» diz «ficha» e «o_que», e mais nada: {onde}")
        try:
            a_cura(cura)
        except (LookupError, OSError) as erro:
            raise ValueError(f"«guarda» cita uma mordida que não existe em {onde}: {erro}") from erro
    if cenario.reproduz or arranca_a_cura(cenario):
        raise ValueError(f"«guarda» arranca a cura sozinha e não anda com «reproduz» nem com «{CURA_ARRANCADA}»: {onde}")
    if quer_uma_maquina_por_volta(cenario):
        raise ValueError(f"«guarda» não anda com o install: os dois lados dividiriam a máquina que ele já mudou: {onde}")
    if not any(isinstance(i, Espera) and i.morde for i in cenario.roteiro):
        raise ValueError(f"«guarda» pede «morde» na espera em que o defeito aparece: {onde}")


def arranca_a_cura(cenario: Cenario) -> bool:
    return any(isinstance(i, Passo) and i.faz == CURA_ARRANCADA for i in cenario.roteiro)


def quer_a_maquina_nua(cenario: Cenario) -> bool:
    return any(isinstance(i, Passo) and i.faz in DA_MAQUINA_NUA for i in cenario.roteiro)


def quer_uma_maquina_por_volta(cenario: Cenario) -> bool:
    return any(isinstance(i, Passo) and i.faz in DE_UMA_VOLTA_SO for i in cenario.roteiro)


def sem_as_curas(cenario: Cenario, curas: Sequence[Mapping[str, Any]]) -> Cenario:
    antes: list[Passo | Espera] = [Passo(CURA_ARRANCADA, valores=cura) for cura in curas]
    sobe = any(isinstance(i, Passo) and i.faz == "servico.sobe" for i in cenario.roteiro)
    if not sobe:
        antes += [Passo("servico.reinicia"), Espera("unidade.vidas", minimo=2, ate_s=30.0)]
    if any(a_cura(cura)[0].startswith(f"{REGRAS_DO_SOM}/") for cura in curas):
        antes.append(Passo("som.reinicia"))
    if not sobe:
        antes.append(Passo("tempo.passa", por_s=ASSENTA_S))
    return replace(cenario, roteiro=(*antes, *cenario.roteiro))


def lados_de(cenario: Cenario) -> dict[str, Cenario]:
    if cenario.guarda:
        return {DEPOIS: cenario, ANTES: sem_as_curas(cenario, cenario.guarda)}
    return {ANTES if cenario.reproduz and arranca_a_cura(cenario) else DEPOIS: cenario}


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
    if not (cru.get("reproduz") or cru.get("guarda")) and any(isinstance(i, Espera) and i.morde for i in roteiro):
        raise ValueError(f"«morde» só vale no cenário que diz o defeito em «reproduz» ou a cura em «guarda»: {onde}")
    if cru["nivel"] == "humano" and not cru.get("porque"):
        raise ValueError(f"o cenário que pede uma pessoa diz por quê em «porque»: {onde}")
    mesa = tuple(Aparelho(**_conhecidas(a, Aparelho, f"{onde}, na mesa")) for a in cru["mesa"])
    cenario = Cenario(**{**cru, "prova": tuple(cru["prova"]), "mesa": mesa, "roteiro": roteiro,
                         "guarda": tuple(cru.get("guarda", ()))})
    if "guarda" in cru:
        _guarda(cenario, onde)
    return cenario


def soma_do_cenario(texto: str) -> str:
    return hashlib.sha256(json.dumps(json.loads(texto), sort_keys=True).encode()).hexdigest()[:10]


def somas_dos_cenarios(pasta: Path = CENARIOS) -> dict[str, str]:
    return {a.stem: soma_do_cenario(a.read_text(encoding="utf-8")) for a in pasta.glob("**/*.json")}


def git(*pede: str) -> str:
    feito = subprocess.run(["git", *pede], cwd=RAIZ, capture_output=True, text=True, check=False)
    return feito.stdout if feito.returncode == 0 else ""


def o_commit(ponto: str = "") -> str:
    mudado = not ponto and git("status", "--porcelain", "--", *DO_PRODUTO, FICHAS, ":(glob)*.sh").strip()
    return "" if mudado else git("rev-parse", "--short=10", ponto or "HEAD").strip()


def decide_o_resultado(caminho: str) -> bool:
    da_raiz = "/" not in caminho and caminho.endswith(".sh")
    return (da_raiz or caminho.startswith(DO_PRODUTO)) and not caminho.startswith(FORA_DO_PRODUTO)


def da_arvore_de_agora(caminho: str) -> str:
    return (RAIZ / caminho).read_text(encoding="utf-8")


def soma_do_modelo(ler: Callable[[str], str] = da_arvore_de_agora) -> str:
    return hashlib.sha256("\0".join(map(ler, MODELO)).encode()).hexdigest()[:10]


def onde_mora(cura: Mapping[str, Any]) -> str:
    try:
        return a_cura(cura)[0]
    except (LookupError, OSError):
        return f"{FICHAS}/{cura.get('ficha', '')}.json"


def no_mapa(arquivo: str) -> str:
    aba = DA_ABA.search(arquivo)
    return f"aba {aba[1]}" if aba else arquivo


def as_linhas_do_mapa() -> list[dict[str, str]]:
    if not MAPA.is_file():
        return []
    with MAPA.open(encoding="utf-8", newline="") as aberto:
        return [*csv.DictReader(aberto)]


def do_mapa() -> dict[str, set[str]]:
    achados: dict[str, set[str]] = {}
    for linha in as_linhas_do_mapa():
        for onde in linha["onde"].split():
            achados.setdefault(no_mapa(onde), set()).update(linha["cenarios"].split())
    return achados


def o_que_escreve(arquivo: str) -> set[str]:
    caminho = RAIZ / arquivo
    if not arquivo.startswith(FONTE) or not caminho.is_file():
        return set()
    return {*ENTRE_ASPAS.findall(caminho.read_text(encoding="utf-8", errors="replace"))}


def o_que_escrevia(arquivo: str, desde: str) -> set[str]:
    return {*ENTRE_ASPAS.findall(git("show", f"{desde}:{arquivo}"))} if desde and arquivo.startswith(FONTE) else set()


def camadas_de(cenario: Cenario, caminho: str, mudados: set[str], escritos: Mapping[str, set[str]],
               mapa: Mapping[str, set[str]]) -> dict[str, list[str]]:
    eventos = {i.igual for i in cenario.roteiro
               if isinstance(i, Espera) and i.canal == DO_DIARIO and isinstance(i.igual, str)}
    arrancadas = [i.valores for i in cenario.roteiro if isinstance(i, Passo) and i.faz == CURA_ARRANCADA]
    achados = {
        "mudou": {caminho} & mudados,
        "guarda": {onde_mora(c) for c in cenario.guarda} & mudados,
        "arranca": {onde_mora(c) for c in arrancadas} & mudados,
        "evento": {a for a, nomes in escritos.items() if nomes & eventos},
        "mapa": {a for a in mudados if cenario.id in mapa.get(no_mapa(a), ())},
    }
    return {camada: sorted(arquivos) for camada, arquivos in achados.items() if arquivos}


def quem_importa() -> dict[str, set[str]]:
    fonte = RAIZ / FONTE
    modulos = {".".join(p.relative_to(fonte).with_suffix("").parts).removesuffix(".__init__"): p for p in fonte.rglob("*.py")}
    chegam: dict[str, set[str]] = {}
    for caminho in modulos.values():
        pasta = caminho.relative_to(fonte).parent.parts
        ditos: set[str] = set()
        for de, nomes, soltos in IMPORTA.findall(caminho.read_text(encoding="utf-8", errors="replace")):
            acima = len(de) - len(de.lstrip("."))
            de = ".".join((*(pasta[:len(pasta) - acima + 1] if acima else ()), *filter(None, [de.lstrip(".")])))
            ditos |= {de, *(f"{de}.{n}" for n in PALAVRA.findall(nomes))} if de else {*PALAVRA.findall(soltos)}
        for alvo in {modulos[n] for n in ditos if n in modulos} - {caminho}:
            chegam.setdefault(alvo.relative_to(RAIZ).as_posix(), set()).add(
                caminho.relative_to(RAIZ).as_posix())
    return chegam


def importado_por(arquivo: str, chegam: Mapping[str, set[str]], mapa: Mapping[str, set[str]]) -> list[dict[str, Any]]:
    vistos, borda, achados = {arquivo}, {arquivo}, []
    for salto in range(1, SALTOS + 1):
        borda = {q for a in borda for q in chegam.get(a, ())} - vistos
        vistos |= borda
        achados += [{"onde": a, "saltos": salto, "cenarios": sorted(mapa[no_mapa(a)])}
                    for a in sorted(borda) if mapa.get(no_mapa(a))]
    return achados


def alcance(arquivos: Iterable[str], desde: str = "") -> dict[str, Any]:
    mudados, mapa = {*arquivos}, do_mapa()
    escritos = {a: nomes for a in mudados if (nomes := o_que_escreve(a) | o_que_escrevia(a, desde))}
    chamados = []
    for arquivo in sorted((RAIZ / FORA_DO_PRODUTO[0]).glob("*.json")):
        cenario = ler_cenario(arquivo)
        if camadas := camadas_de(cenario, arquivo.relative_to(RAIZ).as_posix(), mudados, escritos, mapa):
            chamados.append({"cenario": cenario.id, "nivel": cenario.nivel, "trava": any(c in TRAVAM for c in camadas),
                             "lados": [*lados_de(cenario)], "camadas": camadas, "reproduz": cenario.reproduz,
                             "soma": soma_do_cenario(arquivo.read_text(encoding="utf-8"))})
    com_camada = {a for c in chamados for da_camada in c["camadas"].values() for a in da_camada}
    fora_do_mapa = [a for a in sorted(mudados) if a.startswith(FONTE) and a.endswith(".py") and not mapa.get(no_mapa(a))]
    chegam = quem_importa() if fora_do_mapa else {}
    return {
        "mudados": sorted(mudados),
        "cenarios": [c for c in chamados if c["nivel"] not in SO_GENTE],
        "so_gente": [c for c in chamados if c["nivel"] in SO_GENTE],
        "sem_cenario": [a for a in sorted(mudados - com_camada) if decide_o_resultado(a)],
        "importado_por": {a: quem for a in fora_do_mapa if (quem := importado_por(a, chegam, mapa))},
    }


def abre_a_tela(cenario: Cenario) -> bool:
    ditos = (i.faz if isinstance(i, Passo) else i.canal for i in cenario.roteiro)
    return any(dito.partition(".")[0] not in SEM_TELA for dito in ditos)


def quem_vence(mudados: Iterable[str], desde: str) -> tuple[dict[str, set[str]], list[str]]:
    dito, mapa = alcance(mudados, desde), do_mapa()
    alcancados = {c["cenario"]: {*chain(*c["camadas"].values())} for c in (*dito["cenarios"], *dito["so_gente"])}
    da_bancada = "".join(a.read_text(encoding="utf-8") for a in (RAIZ / "scripts/bancada").glob("*.py"))
    paginas = {a for a in dito["mudados"]
               if DA_ABA.search(a) and mapa.get(no_mapa(a)) and Path(a).stem not in da_bancada}
    for cenario in map(ler_cenario, (RAIZ / FORA_DO_PRODUTO[0]).glob("*.json") if paginas else ()):
        if abre_a_tela(cenario):
            alcancados.setdefault(cenario.id, set()).update(paginas)
    return alcancados, sorted({*dito["mudados"]} - paginas)


def _ditos(arquivos: Iterable[str]) -> str:
    primeiro, *outros = sorted(arquivos)
    return primeiro + (f" e mais {len(outros)}" if outros else "")


class Produto:
    def __init__(self, ponto: str = "") -> None:
        self._ponto = ponto
        self._desde: dict[str, tuple[Produto | None, dict[str, set[str]], list[str]]] = {}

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
        arrancadas = [i["valores"] for i in cru["roteiro"] if i.get("faz") == CURA_ARRANCADA and "ficha" in i["valores"]]
        return [a_mordida(self._texto(f"{FICHAS}/{c['ficha']}.json"), **c) for c in (*arrancadas, *cru.get("guarda", ()))]

    def __call__(self, cenario: str, lado: str) -> str:
        if lado == APARELHO:
            return soma_do_modelo(self._texto) if self.commit else ""
        partes = [f"{dito}\t{caminho}" for caminho, dito in sorted(self._arquivos.items()) if decide_o_resultado(caminho)]
        if not partes:
            return ""
        if lado == ANTES:
            try:
                partes.append(json.dumps(self._mordidas(cenario)))
            except (LookupError, ValueError):
                return ""
        return hashlib.sha256("\n".join(partes).encode()).hexdigest()[:10]

    def _mudou_desde(self, commit: str) -> tuple[Produto | None, dict[str, set[str]], list[str]]:
        if commit not in self._desde:
            inteiro = git("rev-parse", "--verify", f"{commit}^{{commit}}").strip() if COMMIT.fullmatch(commit) else ""
            if inteiro and git("merge-base", inteiro, self.commit).strip() == inteiro:
                mudados = git("diff", "--name-only", "--no-renames", "-z", inteiro, self.commit).split("\0")
                self._desde[commit] = Produto(inteiro), *quem_vence(filter(decide_o_resultado, mudados), inteiro)
            else:
                self._desde[commit] = None, {}, []
        return self._desde[commit]

    def e_o_de_hoje(self, recibo: Mapping[str, str]) -> bool:
        return bool(recibo["produto"]) and recibo["produto"] == self(recibo["cenario"], recibo["lado"])

    def porque_vence(self, recibo: Mapping[str, str], soma: str) -> str:
        nome, lado, outro = recibo["cenario"], recibo["lado"], "é de outro produto"
        if recibo["soma"] != soma:
            return "é de outro roteiro"
        if self.e_o_de_hoje(recibo):
            return ""
        if lado == APARELHO or not self(nome, lado):
            return outro
        velho, alcancados, sem_dono = self._mudou_desde(recibo["commit"])
        if not velho:
            return f"{outro}: o commit «{recibo['commit']}» não está na história desta árvore"
        desde = f"{outro}: desde {recibo['commit']}"
        if not velho.e_o_de_hoje(recibo):
            return f"{outro}, e não o do commit {recibo['commit']} que ele diz"
        if lado == ANTES and velho._mordidas(nome) != self._mordidas(nome):
            return f"{desde} mudou a mordida que arranca a cura"
        if achados := alcancados.get(nome):
            return f"{desde} mudou {_ditos(achados)}, que o cenário alcança"
        if sem_dono:
            return f"{desde} mudou {_ditos(sem_dono)}, que pode alcançar qualquer cenário"
        return "" if alcancados else f"{desde} não se leu o que mudou"

    def idade(self, recibo: Mapping[str, str]) -> int:
        return 0 if self.e_o_de_hoje(recibo) else int(git("rev-list", "--count", f"{recibo['commit']}..{self.commit}") or 0)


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


def _entra_no_lugar(volta: Mapping[str, str], de_la: Mapping[str, str] | None, produto: Produto) -> bool:
    soma = volta["soma"]
    return produto.e_o_de_hoje(volta) or (
        not produto.porque_vence(volta, soma) and (not de_la or bool(produto.porque_vence(de_la, soma))))


def a_promover(das_voltas: Mapping[Chave, dict[str, str]], da_arvore: Mapping[Chave, dict[str, str]],
               somas: Mapping[str, str], produto: Produto) -> Recibos:
    return {chave: volta for chave, volta in das_voltas.items()
            if volta["soma"] == somas.get(chave[0]) and volta != da_arvore.get(chave)
            and volta["data"] >= da_arvore.get(chave, volta)["data"] and not volta["commit"].endswith("-mudado")
            and diz_a_maquina(volta)
            and e_verde(volta)
            and _entra_no_lugar(volta, da_arvore.get(chave), produto)}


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
        if not espera.campos.items() <= leitura.campos.items():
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
