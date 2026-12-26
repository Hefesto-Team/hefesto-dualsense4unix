from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import threading
import time
import weakref
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

Leitor = Callable[[list[str]], "str | None"]

FORMATO_JSON: Final[str] = "--format=json"

PRAZO_DA_PERGUNTA_S: Final[int] = 5

NULO_DO_PACTL: Final[str] = "(null)"

CHAVE_DO_GRAFO: Final[str] = "hefesto.grafo"

Grafo = Callable[[], "str | None"]

TIPOS_DE_NO: Final[tuple[str, ...]] = ("sinks", "sources")
TIPOS_DE_FLUXO: Final[tuple[str, ...]] = ("sink-inputs", "source-outputs")


def argv_da_lista(tipo: str) -> list[str]:
    return ["pactl", FORMATO_JSON, "list", tipo]


def argv_do_curto(tipo: str) -> list[str]:
    return ["pactl", "list", tipo, "short"]


def sem_o_formato(argv: Sequence[object]) -> tuple[list[str], bool]:
    resto: list[str] = []
    json_pedido = False
    pular = False
    for i, bruto in enumerate(argv):
        parte = str(bruto)
        if pular:
            pular = False
            continue
        if i == 0:
            resto.append(parte)
            continue
        if parte in ("--format=json", "-fjson"):
            json_pedido = True
            continue
        if parte in ("-f", "--format") and i + 1 < len(argv) and str(argv[i + 1]) == "json":
            json_pedido = True
            pular = True
            continue
        resto.append(parte)
    return resto, json_pedido


def _texto(valor: object) -> str:
    if valor is None:
        return ""
    texto = str(valor)
    return "" if texto == NULO_DO_PACTL else texto


def _sim_ou_nao(valor: object) -> bool | None:
    return valor if isinstance(valor, bool) else None


@dataclass(frozen=True)
class Canal:
    nome: str
    bruto: int
    porcento: str
    db: str

    @property
    def inteiro(self) -> int | None:
        corte = self.porcento.rstrip("%").strip()
        return int(corte) if corte.lstrip("-").isdigit() else None


@dataclass(frozen=True)
class NoDeSom:
    indice: int
    nome: str
    descricao: str = ""
    driver: str = ""
    formato: str = ""
    estado: str = ""
    mudo: bool | None = None
    canais: tuple[Canal, ...] = ()
    balanco: str = ""
    propriedades: Mapping[str, str] = field(default_factory=dict)
    descricao_nula: bool = False
    perdidos: frozenset[str] = frozenset()

    def perdeu(self, chave: str) -> bool:
        return chave in self.perdidos

    @property
    def volume(self) -> str:
        return ",   ".join(f"{c.nome}: {c.bruto} / {c.porcento} / {c.db}" for c in self.canais)

    @property
    def porcentos(self) -> list[int]:
        return [c.inteiro for c in self.canais if c.inteiro is not None]


@dataclass(frozen=True)
class Fluxo:
    indice: int
    alvo: str
    cliente: str = ""
    driver: str = ""
    formato: str = ""
    corked: bool | None = None
    mudo: bool | None = None
    canais: tuple[Canal, ...] = ()
    propriedades: Mapping[str, str] = field(default_factory=dict)
    perdidos: frozenset[str] = frozenset()

    def perdeu(self, chave: str) -> bool:
        return chave in self.perdidos

    def carrega(self, marca: str) -> bool:
        return bool(marca) and any(marca in v for v in self.propriedades.values())


def _inteiro(valor: object) -> int | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str) and valor.strip().lstrip("-").isdigit():
        return int(valor.strip())
    return None


def _propriedades(bruto: object) -> dict[str, str]:
    if not isinstance(bruto, Mapping):
        return {}
    return {str(k): _texto(v) for k, v in bruto.items()}


def _perdidos(bruto: object) -> frozenset[str]:
    if not isinstance(bruto, Mapping):
        return frozenset()
    return frozenset(str(k) for k, v in bruto.items() if v == NULO_DO_PACTL)


def _canais(bruto: object) -> tuple[Canal, ...]:
    if not isinstance(bruto, Mapping):
        return ()
    fora: list[Canal] = []
    for nome, dado in bruto.items():
        if not isinstance(dado, Mapping):
            continue
        valor = _inteiro(dado.get("value"))
        if valor is None:
            continue
        fora.append(Canal(str(nome), valor, _texto(dado.get("value_percent")),
                          _texto(dado.get("db"))))
    return tuple(fora)


def _balanco(bruto: object) -> str:
    if isinstance(bruto, bool) or not isinstance(bruto, (int, float)):
        return ""
    return f"balance {bruto:.2f}"


_DECODIFICADOR = json.JSONDecoder()
_BRANCO_DO_JSON = re.compile(r"[ \t\n\r]*")


def ceder_a_trava_do_interpretador() -> None:
    time.sleep(0)


def _depois_do_branco(texto: str, i: int) -> int:
    achado = _BRANCO_DO_JSON.match(texto, i)
    return i if achado is None else achado.end()


def _lista_em_fatias(texto: str) -> list[dict[str, Any]] | None:
    i = _depois_do_branco(texto, 0)
    if texto[i : i + 1] != "[":
        json.loads(texto)
        return None
    fora: list[dict[str, Any]] = []
    i = _depois_do_branco(texto, i + 1)
    if texto[i : i + 1] == "]":
        i += 1
    else:
        while True:
            objeto, i = _DECODIFICADOR.raw_decode(texto, i)
            if isinstance(objeto, dict):
                fora.append(objeto)
            ceder_a_trava_do_interpretador()
            i = _depois_do_branco(texto, i)
            separador = texto[i : i + 1]
            i += 1
            if separador == "]":
                break
            if separador != ",":
                raise ValueError("a lista parou no meio")
            i = _depois_do_branco(texto, i)
    if _depois_do_branco(texto, i) != len(texto):
        raise ValueError("sobrou texto depois da lista")
    return fora


def lista_do_json(texto: str | None) -> list[dict[str, Any]] | None:
    if texto is None or not texto.strip():
        return None
    try:
        return _lista_em_fatias(texto)
    except ValueError:
        logger.debug("pactl_json_ilegivel", inicio=texto[:40])
        return None


def _no_do_json(o: Mapping[str, Any]) -> NoDeSom | None:
    indice = _inteiro(o.get("index"))
    if indice is None:
        return None
    props = _propriedades(o.get("properties"))
    descricao = _texto(o.get("description"))
    nula = not descricao
    if nula:
        descricao = _texto(props.get("device.description"))
    return NoDeSom(
        indice=indice,
        nome=_texto(o.get("name")),
        descricao=descricao,
        driver=_texto(o.get("driver")),
        formato=_texto(o.get("sample_specification")),
        estado=_texto(o.get("state")),
        mudo=_sim_ou_nao(o.get("mute")),
        canais=_canais(o.get("volume")),
        balanco=_balanco(o.get("balance")),
        propriedades=props,
        descricao_nula=nula,
        perdidos=_perdidos(o.get("properties")),
    )


@dataclass(frozen=True)
class NosDoGrafo:
    por_serial: Mapping[str, Mapping[str, str]]
    por_id: Mapping[str, Mapping[str, str]]
    por_nome: Mapping[str, Mapping[str, str]]


def nos_do_grafo(texto: str | None) -> NosDoGrafo | None:
    objetos = lista_do_json(texto)
    if objetos is None:
        return None
    por_serial: dict[str, dict[str, str]] = {}
    por_id: dict[str, dict[str, str]] = {}
    por_nome: dict[str, dict[str, str]] = {}
    for o in objetos:
        if o.get("type") != "PipeWire:Interface:Node":
            continue
        info = o.get("info")
        bruto = info.get("props") if isinstance(info, dict) else None
        if not isinstance(bruto, dict):
            continue
        props = {str(k): str(v) for k, v in bruto.items()
                 if isinstance(v, (str, int)) and not isinstance(v, bool)}
        if props.get("object.serial"):
            por_serial[props["object.serial"]] = props
        ident = _inteiro(o.get("id"))
        if ident is not None:
            por_id[str(ident)] = props
        nome = _texto(props.get("node.name"))
        if nome:
            por_nome[nome] = props
    return NosDoGrafo(por_serial, por_id, por_nome)


def ler_o_grafo() -> str | None:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    return retrato_do_som.ler_o_pw_dump()


def _perdeu_algo(o: Mapping[str, Any]) -> bool:
    if CHAVE_DO_GRAFO in o:
        return False
    props = o.get("properties")
    return (o.get("name") == NULO_DO_PACTL or o.get("description") == NULO_DO_PACTL
            or (isinstance(props, Mapping) and NULO_DO_PACTL in props.values()))


def _o_mesmo_no(o: Mapping[str, Any], nos: NosDoGrafo) -> Mapping[str, str] | None:
    props = _propriedades(o.get("properties"))
    serial, ident = props.get("object.serial", ""), props.get("object.id", "")
    nome = props.get("node.name", "") or _texto(o.get("name"))
    if serial or ident:
        achado = nos.por_serial.get(serial) if serial else nos.por_id.get(ident)
    else:
        indice = _inteiro(o.get("index"))
        achado = None if indice is None else nos.por_serial.get(str(indice))
        if achado is None and "name" in o:
            achado = nos.por_nome.get(nome)
    if achado is None:
        return None
    do_grafo = _texto(achado.get("node.name"))
    if nome and do_grafo and nome != do_grafo:
        return None
    return achado


def _completo(o: Mapping[str, Any], achado: Mapping[str, str] | None) -> dict[str, Any]:
    novo = {**o, CHAVE_DO_GRAFO: "lido"}
    if achado is None:
        return novo
    bruto = o.get("properties")
    if isinstance(bruto, Mapping):
        novo["properties"] = {
            k: (achado.get(str(k)) or v) if v == NULO_DO_PACTL else v
            for k, v in bruto.items()}
    if _propriedades(bruto).get("device.class") == "monitor":
        return novo
    for campo, chave in (("name", "node.name"), ("description", "node.description")):
        if o.get(campo) == NULO_DO_PACTL and achado.get(chave):
            novo[campo] = achado[chave]
    return novo


_TETO_DA_MEMORIA_DO_GRAFO: Final[int] = 512

Identidade = tuple[str, str]
Memoria = dict[Identidade, "Mapping[str, str] | None"]

_MEMORIAS_DO_GRAFO: weakref.WeakKeyDictionary[object, Memoria] = weakref.WeakKeyDictionary()
_TRAVA_DA_MEMORIA = threading.Lock()


def _especie(o: Mapping[str, Any]) -> str:
    if "client" in o:
        return "source-output" if "source" in o else "sink-input"
    if "monitor_of_sink" in o:
        return "source"
    if "monitor_source" in o:
        return "sink"
    return "no"


def _identidade(o: Mapping[str, Any]) -> Identidade | None:
    props = _propriedades(o.get("properties"))
    serial = props.get("object.serial", "")
    if not serial and not props.get("object.id"):
        indice = _inteiro(o.get("index"))
        serial = "" if indice is None else str(indice)
    if not serial or serial == NULO_DO_PACTL:
        return None
    return (_especie(o), serial)


def _memoria_de(leitor: Grafo) -> Memoria | None:
    dono: object = getattr(leitor, "__self__", leitor)
    if dono is ler_o_grafo:
        from hefesto_dualsense4unix.integrations import retrato_do_som

        dono = retrato_do_som.ler_o_pw_dump
    if type(dono).__weakrefoffset__ == 0:
        return None
    with _TRAVA_DA_MEMORIA:
        return _MEMORIAS_DO_GRAFO.setdefault(dono, {})


def _esquecer_os_que_sairam(memoria: Memoria, objetos: Iterable[Mapping[str, Any]]) -> None:
    vistos: dict[str, set[Identidade]] = {}
    for o in objetos:
        identidade = _identidade(o)
        presentes = vistos.setdefault(_especie(o), set())
        if identidade is not None:
            presentes.add(identidade)
    with _TRAVA_DA_MEMORIA:
        for chave in [c for c in memoria if c[0] in vistos and c not in vistos[c[0]]]:
            del memoria[chave]


def _lembrar(memoria: Memoria, identidade: Identidade, achado: Mapping[str, str] | None) -> None:
    with _TRAVA_DA_MEMORIA:
        memoria.pop(identidade, None)
        memoria[identidade] = achado
        while len(memoria) > _TETO_DA_MEMORIA_DO_GRAFO:
            del memoria[next(iter(memoria))]


def _sabido(memoria: Memoria | None, o: Mapping[str, Any]) -> Identidade | None:
    if memoria is None:
        return None
    identidade = _identidade(o)
    return identidade if identidade is not None and identidade in memoria else None


def completar_o_json(texto: str | None, grafo: Grafo | None = None) -> str | None:
    if texto is None or f'"{NULO_DO_PACTL}"' not in texto:
        return texto
    objetos = lista_do_json(texto)
    if objetos is None or not any(_perdeu_algo(o) for o in objetos):
        return texto
    leitor = grafo or ler_o_grafo
    memoria = _memoria_de(leitor)
    if memoria is not None:
        _esquecer_os_que_sairam(memoria, objetos)
    nos = None
    if any(_perdeu_algo(o) and _sabido(memoria, o) is None for o in objetos):
        nos = nos_do_grafo(leitor())
    saida: list[Mapping[str, Any]] = []
    mudou = False
    for o in objetos:
        if not _perdeu_algo(o):
            saida.append(o)
            continue
        sabido = _sabido(memoria, o)
        if sabido is not None and memoria is not None:
            saida.append(_completo(o, memoria[sabido]))
            mudou = True
        elif nos is not None:
            achado = _o_mesmo_no(o, nos)
            identidade = _identidade(o)
            if memoria is not None and identidade is not None:
                _lembrar(memoria, identidade, achado)
            saida.append(_completo(o, achado))
            mudou = True
        else:
            saida.append(o)
    if not mudou:
        return texto
    return json.dumps(saida, ensure_ascii=False)


def _fluxo_do_json(o: Mapping[str, Any]) -> Fluxo | None:
    indice = _inteiro(o.get("index"))
    if indice is None:
        return None
    alvo = o.get("sink") if "sink" in o else o.get("source")
    return Fluxo(
        indice=indice,
        alvo="" if alvo is None else str(alvo),
        cliente=_texto(o.get("client")),
        driver=_texto(o.get("driver")),
        formato=_texto(o.get("sample_specification")),
        corked=_sim_ou_nao(o.get("corked")),
        mudo=_sim_ou_nao(o.get("mute")),
        canais=_canais(o.get("volume")),
        propriedades=_propriedades(o.get("properties")),
        perdidos=_perdidos(o.get("properties")),
    )


def _colunas(texto: str) -> Iterable[list[str]]:
    for linha in texto.splitlines():
        colunas = linha.split("\t")
        if len(colunas) >= 2 and colunas[0].strip().isdigit():
            yield colunas


def muted_de_saida(saida: str) -> bool | None:
    texto = saida.strip().lower()
    if texto.endswith("yes"):
        return True
    if texto.endswith("no"):
        return False
    return None


def nos_do_texto(texto: str) -> tuple[NoDeSom, ...]:
    if texto.lstrip().startswith("["):
        lista = lista_do_json(texto) or []
        return tuple(n for n in (_no_do_json(o) for o in lista) if n is not None)
    return tuple(
        NoDeSom(
            indice=int(c[0]), nome=c[1].strip(),
            driver=c[2].strip() if len(c) > 2 else "",
            formato=c[3].strip() if len(c) > 3 else "",
            estado=c[4].strip() if len(c) > 4 else "")
        for c in _colunas(texto))


def fluxos_do_texto(texto: str) -> tuple[Fluxo, ...]:
    if texto.lstrip().startswith("["):
        lista = lista_do_json(texto) or []
        return tuple(f for f in (_fluxo_do_json(o) for o in lista) if f is not None)
    return tuple(
        Fluxo(
            indice=int(c[0]), alvo=c[1].strip(),
            cliente="" if len(c) < 3 or c[2].strip() in ("-", "n/a") else c[2].strip(),
            driver=c[3].strip() if len(c) > 3 else "",
            formato=c[4].strip() if len(c) > 4 else "")
        for c in _colunas(texto))


def ler_a_lista(tipo: str, ler: Leitor, grafo: Grafo | None = None) -> str | None:
    if tipo not in (*TIPOS_DE_NO, *TIPOS_DE_FLUXO):
        raise ValueError(tipo)
    return completar_o_json(ler(argv_da_lista(tipo)), grafo)


def ler_nos(tipo: str, ler: Leitor, grafo: Grafo | None = None) -> tuple[NoDeSom, ...] | None:
    if tipo not in TIPOS_DE_NO:
        raise ValueError(tipo)
    lista = lista_do_json(ler_a_lista(tipo, ler, grafo))
    if lista is None:
        return None
    return tuple(n for n in (_no_do_json(o) for o in lista) if n is not None)


def ler_fluxos(tipo: str, ler: Leitor, grafo: Grafo | None = None) -> tuple[Fluxo, ...] | None:
    if tipo not in TIPOS_DE_FLUXO:
        raise ValueError(tipo)
    lista = lista_do_json(ler_a_lista(tipo, ler, grafo))
    if lista is None:
        return None
    return tuple(f for f in (_fluxo_do_json(o) for o in lista) if f is not None)


def sysfs_por_no(tipo: str, ler: Leitor) -> dict[str, str] | None:
    nos = ler_nos(tipo, ler)
    if nos is None:
        return None
    return {n.nome: n.propriedades.get("sysfs.path", "") for n in nos if n.nome}


def placa_de_cada_fonte(ler: Leitor) -> dict[str, str] | None:
    nos = ler_nos("sources", ler)
    if nos is None:
        return None
    return {n.nome: n.propriedades["alsa.card"]
            for n in nos if n.nome and n.propriedades.get("alsa.card")}


def volumes_do_no(tipo: str, nome: str, ler: Leitor) -> list[int] | None:
    nos = ler_nos(tipo, ler)
    if nos is None:
        return None
    for no in nos:
        if nome and no.nome == nome:
            return no.porcentos or None
    return None


TETO_DO_NASCIMENTO: Final[int] = 100
_VERBO_DO_VOLUME: Final[dict[str, str]] = {
    "sinks": "set-sink-volume", "sources": "set-source-volume"}


def baixar_o_que_nasceu_acima_de_cem(tipo: str, nome: str, ler: Leitor) -> bool:
    try:
        volumes = volumes_do_no(tipo, nome, ler)
        if not volumes or max(volumes) <= TETO_DO_NASCIMENTO:
            return False
        logger.info("som_no_nasceu_acima_de_cem", tipo=tipo, no=nome, volumes=volumes)
        ler(["pactl", _VERBO_DO_VOLUME[tipo], nome,
             *[f"{min(v, TETO_DO_NASCIMENTO)}%" for v in volumes]])
    except Exception:
        logger.debug("som_no_nascido_nao_conferido", tipo=tipo, no=nome, exc_info=True)
        return False
    return True


AMBIENTE_DO_DIRETORIO: Final[str] = "PIPEWIRE_MODULE_DIR"

_BIBLIOTECA_DO_PIPEWIRE: Final[re.Pattern[str]] = re.compile(
    r"^\s*libpipewire-(\d+(?:\.\d+)*)\.so\S*\s.*=>\s*(/\S+)$", re.M)

_TRAVA_DOS_DIRETORIOS = threading.Lock()
_DIRETORIOS_ACHADOS: list[str] | None = None


def _pergunta(argv: list[str]) -> str | None:
    exe = shutil.which(argv[0])
    if exe is None and argv[0] == "ldconfig" and Path("/sbin/ldconfig").exists():
        exe = "/sbin/ldconfig"
    if exe is None:
        return None
    try:
        proc = subprocess.run(
            [exe, *argv[1:]], capture_output=True, text=True, check=False,
            timeout=PRAZO_DA_PERGUNTA_S, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError) as erro:
        logger.debug("pergunta_do_sistema_falhou", comando=argv[0], erro=type(erro).__name__)
        return None
    return proc.stdout if proc.returncode == 0 else None


_TRAVA_DO_AR = threading.Lock()
_NO_AR: list[int] = [0]

_PALAVRAS_SEM_NO: Final[frozenset[str]] = frozenset(
    {*TIPOS_DE_NO, *TIPOS_DE_FLUXO, "modules", "clients", "cards", "samples"})


def comandos_no_ar() -> int:
    with _TRAVA_DO_AR:
        return _NO_AR[0]


def _somar_no_ar(passo: int) -> int:
    with _TRAVA_DO_AR:
        _NO_AR[0] += passo
        return _NO_AR[0]


def _e_o_pactl(argv: Sequence[object]) -> bool:
    return bool(argv) and os.path.basename(str(argv[0])) == "pactl"


def comando_do_som(argv: Sequence[object]) -> str:
    limpo, _ = sem_o_formato(argv)
    palavras = [p for p in limpo[1:] if not p.startswith("-")]
    if not palavras:
        return ""
    seguinte = [p for p in palavras[1:3] if p in _PALAVRAS_SEM_NO or p.startswith("module-")]
    return " ".join(palavras[:1] + seguinte[:1])


def _anotar_o_estouro(argv: Sequence[str], prazo: float, comeco: float, no_ar: int) -> None:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio

    dualsense_bt_audio.PACTL.estourou(
        comando=comando_do_som(argv), prazo_s=prazo,
        esperou_s=time.monotonic() - comeco, no_ar=no_ar,
        fio=threading.current_thread().name)


def rodar_o_comando_do_som(
    argv: Sequence[str], *, prazo: float
) -> subprocess.CompletedProcess[str] | None:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    if shutil.which(argv[0]) is None:
        return None
    comeco = time.monotonic()
    _somar_no_ar(1)
    try:
        return subprocess.run(
            list(argv), capture_output=True, text=True, check=False, timeout=prazo,
            env={**os.environ, "LC_ALL": "C", "LANG": "C"},
        )
    except subprocess.TimeoutExpired:
        if _e_o_pactl(argv):
            _anotar_o_estouro(argv, prazo, comeco, comandos_no_ar())
        raise
    finally:
        _somar_no_ar(-1)
        retrato_do_som.escreveu(argv)


async def abrir_a_escuta_do_som() -> asyncio.subprocess.Process | None:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio

    if shutil.which("pactl") is None or dualsense_bt_audio.PACTL.mudo():
        return None
    return await asyncio.create_subprocess_exec(
        "pactl", "subscribe", stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C", "LANG": "C"})


def diretorios_de_modulos(
    perguntar: Callable[[list[str]], str | None] | None = None,
    ambiente: Mapping[str, str] | None = None,
) -> list[str]:
    global _DIRETORIOS_ACHADOS
    do_produto = perguntar is None and ambiente is None
    if do_produto:
        with _TRAVA_DOS_DIRETORIOS:
            if _DIRETORIOS_ACHADOS is not None:
                return list(_DIRETORIOS_ACHADOS)
    pergunta = perguntar or _pergunta
    env = os.environ if ambiente is None else ambiente
    achados: list[str] = []

    def _anota(pasta: str) -> None:
        pasta = pasta.strip()
        if pasta and pasta not in achados:
            achados.append(pasta)

    for pasta in (env.get(AMBIENTE_DO_DIRETORIO, "")).split(os.pathsep):
        _anota(pasta)
    _anota(pergunta(["pkg-config", "--variable=moduledir", "libpipewire-0.3"]) or "")
    if not achados:
        for versao, caminho in _BIBLIOTECA_DO_PIPEWIRE.findall(
                pergunta(["ldconfig", "-p"]) or ""):
            _anota(str(Path(caminho).parent / f"pipewire-{versao}"))
    if do_produto:
        with _TRAVA_DOS_DIRETORIOS:
            _DIRETORIOS_ACHADOS = list(achados)
    return achados


_RAW_POR_BINARIO: dict[tuple[str, int, int], bool] = {}
_TRAVA_DO_RAW = threading.Lock()


def _a_ajuda_cita_o_raw(caminho: Path) -> bool:
    try:
        feito = subprocess.run(
            [str(caminho), "--help"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=PRAZO_DA_PERGUNTA_S,
            check=False,
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError):
        return True
    return "--raw" in f"{feito.stdout}\n{feito.stderr}"


def aceita_raw_no_pipewire(
    binario: str, achar: Callable[[str], str | None] = shutil.which
) -> bool:
    caminho = achar(binario)
    if not caminho:
        return True
    try:
        real = Path(caminho).resolve()
        estado = real.stat()
    except OSError:
        return True
    chave = (str(real), estado.st_mtime_ns, estado.st_size)
    with _TRAVA_DO_RAW:
        guardado = _RAW_POR_BINARIO.get(chave)
    if guardado is not None:
        return guardado
    aceita = _a_ajuda_cita_o_raw(real)
    with _TRAVA_DO_RAW:
        _RAW_POR_BINARIO[chave] = aceita
    return aceita


def tem_modulo(arquivo: str, diretorios: Iterable[str] | None = None) -> bool:
    return any(Path(d).joinpath(arquivo).exists()
               for d in (diretorios if diretorios is not None else diretorios_de_modulos()))


__all__ = [
    "AMBIENTE_DO_DIRETORIO",
    "CHAVE_DO_GRAFO",
    "FORMATO_JSON",
    "NULO_DO_PACTL",
    "TETO_DO_NASCIMENTO",
    "Canal",
    "Fluxo",
    "Grafo",
    "NoDeSom",
    "NosDoGrafo",
    "abrir_a_escuta_do_som",
    "aceita_raw_no_pipewire",
    "argv_da_lista",
    "argv_do_curto",
    "baixar_o_que_nasceu_acima_de_cem",
    "comando_do_som",
    "comandos_no_ar",
    "completar_o_json",
    "diretorios_de_modulos",
    "fluxos_do_texto",
    "ler_a_lista",
    "ler_fluxos",
    "ler_nos",
    "ler_o_grafo",
    "lista_do_json",
    "muted_de_saida",
    "nos_do_grafo",
    "nos_do_texto",
    "placa_de_cada_fonte",
    "rodar_o_comando_do_som",
    "sem_o_formato",
    "sysfs_por_no",
    "tem_modulo",
    "volumes_do_no",
]
