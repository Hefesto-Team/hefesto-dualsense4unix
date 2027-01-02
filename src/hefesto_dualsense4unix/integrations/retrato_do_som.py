from __future__ import annotations

import asyncio
import contextlib
import itertools
import os
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Final

from hefesto_dualsense4unix.integrations.porta_do_som import (
    FORMATO_JSON,
    Fluxo,
    NoDeSom,
    argv_da_lista,
    argv_do_curto,
    completar_o_json,
    fluxos_do_texto,
    nos_do_texto,
    rodar_o_comando_do_som,
    sem_o_formato,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.prazo import no_prazo

logger = get_logger(__name__)

TIPOS: Final[tuple[str, ...]] = (
    "sinks", "sources", "sink-inputs", "source-outputs", "modules", "server",
)

TIPO_DO_EVENTO: Final[Mapping[str, str]] = {
    "sink": "sinks",
    "source": "sources",
    "sink-input": "sink-inputs",
    "source-output": "source-outputs",
    "module": "modules",
    "server": "server",
}

_TIPOS_EM_JSON: Final[tuple[str, ...]] = ("sinks", "sources", "sink-inputs", "source-outputs")

_LEITURA_DO_TIPO: Final[Mapping[str, tuple[str, ...]]] = {
    **{t: tuple(argv_da_lista(t)) for t in _TIPOS_EM_JSON},
    "modules": ("pactl", "list", "modules", "short"),
    "server": ("pactl", "info"),
}

_SONDA_DO_JSON: Final[tuple[str, ...]] = ("pactl", FORMATO_JSON, "info")

_LEITURA_CURTA_DO_TIPO: Final[Mapping[str, tuple[str, ...]]] = {
    t: tuple(argv_do_curto(t)) for t in _TIPOS_EM_JSON
}

LEITURAS: Final[frozenset[str]] = frozenset({
    "list", "info", "stat",
    "get-default-sink", "get-default-source",
    "get-sink-volume", "get-source-volume",
    "get-sink-mute", "get-source-mute",
})

TETO_DA_LEITURA_S: Final[float] = 4.0

INTERVALO_DA_DUVIDA_S: Final[float] = 1.0

ESPERA_DO_AVISO_S: Final[float] = 2.0


class _NaoSei:
    _instancia: _NaoSei | None = None

    def __new__(cls) -> _NaoSei:
        if cls._instancia is None:
            cls._instancia = super().__new__(cls)
        return cls._instancia

    def __repr__(self) -> str:
        return "NAO_SEI"

    def __bool__(self) -> bool:
        return False


NAO_SEI: Final[_NaoSei] = _NaoSei()


def curto_dos_nos(nos: Iterable[NoDeSom]) -> str:
    return "".join(
        f"{n.indice}\t{n.nome}\t{n.driver}\t{n.formato}\t{n.estado}\n" for n in nos)


def curto_dos_fluxos(fluxos: Iterable[Fluxo]) -> str:
    return "".join(
        f"{f.indice}\t{f.alvo}\t{'-' if f.cliente in ('', 'n/a') else f.cliente}"
        f"\t{f.driver}\t{f.formato}\n"
        for f in fluxos)


def campos_do_servidor(texto: str) -> dict[str, str]:
    fora: dict[str, str] = {}
    for linha in texto.splitlines():
        chave, sep, valor = linha.partition(":")
        if sep:
            fora[chave.strip()] = valor.strip()
    return fora


def _servidor_sem_o_cliente(texto: str) -> str:
    return "\n".join(
        linha for linha in texto.splitlines() if not linha.startswith("Client Index:"))


@dataclass(frozen=True)
class Pergunta:
    tipo: str
    forma: str
    alvo: str = ""


_TIPOS_DE_LISTA: Final[frozenset[str]] = frozenset(
    {"sinks", "sources", "sink-inputs", "source-outputs", "modules"})


def verbo_do_pactl(argv: Sequence[object]) -> str | None:
    if not argv:
        return None
    if os.path.basename(str(argv[0])) != "pactl":
        return None
    limpo, _ = sem_o_formato(argv)
    if len(limpo) < 2:
        return ""
    return limpo[1]


def entender(argv: Sequence[object]) -> Pergunta | None:
    verbo = verbo_do_pactl(argv)
    if not verbo:
        return None
    limpo, em_json = sem_o_formato(argv)
    resto = limpo[2:]
    if verbo == "list":
        palavras = [p for p in resto if p != "short"]
        curta = len(palavras) < len(resto)
        if len(palavras) != 1 or palavras[0] not in _TIPOS_DE_LISTA:
            return None
        tipo = palavras[0]
        if tipo == "modules":
            return Pergunta("modules", "curta") if curta and not em_json else None
        if em_json:
            return None if curta else Pergunta(tipo, "json")
        return Pergunta(tipo, "curta") if curta else None
    if verbo == "info" and not resto:
        return Pergunta("server", "info")
    if verbo in ("get-default-sink", "get-default-source") and not resto:
        return Pergunta("server", "padrão", verbo.rsplit("-", 1)[-1])
    for de, tipo in (("sink", "sinks"), ("source", "sources")):
        if len(resto) == 1 and verbo == f"get-{de}-volume":
            return Pergunta(tipo, "volume", resto[0])
        if len(resto) == 1 and verbo == f"get-{de}-mute":
            return Pergunta(tipo, "mudo", resto[0])
    return None


def e_leitura(argv: Sequence[object]) -> bool:
    return verbo_do_pactl(argv) in LEITURAS


def tipos_da_escrita(argv: Sequence[object]) -> frozenset[str]:
    verbo = verbo_do_pactl(argv)
    if verbo is None or verbo in LEITURAS or verbo == "subscribe":
        return frozenset()
    if verbo in ("set-default-sink", "set-default-source"):
        return frozenset({"server"})
    for prefixo, tipos in (
        ("set-sink-input-", {"sink-inputs"}),
        ("set-source-output-", {"source-outputs"}),
        ("move-sink-input", {"sink-inputs"}),
        ("move-source-output", {"source-outputs"}),
        ("kill-sink-input", {"sink-inputs"}),
        ("kill-source-output", {"source-outputs"}),
        ("set-sink-", {"sinks", "sources"}),
        ("suspend-sink", {"sinks", "sources"}),
        ("set-source-", {"sources"}),
        ("suspend-source", {"sources"}),
    ):
        if verbo.startswith(prefixo):
            return frozenset(tipos)
    return frozenset(TIPOS)


def _ambiente() -> dict[str, str]:
    return {**os.environ, "LC_ALL": "C", "LANG": "C"}


def ler_do_servidor(argv: Sequence[str]) -> str | None:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import PACTL

    if shutil.which("pactl") is None or PACTL.mudo():
        return None
    try:
        proc = rodar_o_comando_do_som(argv, prazo=TETO_DA_LEITURA_S)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc is None or proc.returncode != 0:
        return None
    PACTL.respondeu()
    return proc.stdout or ""


def ler_o_pw_dump() -> str | None:
    from hefesto_dualsense4unix.integrations.bluez_dbus import a_suite_esta_rodando

    if a_suite_esta_rodando() or shutil.which("pw-dump") is None:
        return None
    try:
        proc = subprocess.run(
            ["pw-dump"], capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=TETO_DA_LEITURA_S, check=False, env=_ambiente(),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("retrato_do_som_pw_dump_falhou", err=str(exc), err_type=type(exc).__name__)
        return None
    return proc.stdout if proc.returncode == 0 else None


@dataclass(frozen=True)
class Chegada:
    quando: float
    fonte: str | None = ""
    quem: str = ""


def _servidor_sob_suspeita() -> bool:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import PACTL

    return PACTL.espera_s > 0


_SO_O_JA_SABIDO = threading.local()


@contextlib.contextmanager
def sem_perguntar() -> Iterator[None]:
    antes = getattr(_SO_O_JA_SABIDO, "vale", False)
    _SO_O_JA_SABIDO.vale = True
    try:
        yield
    finally:
        _SO_O_JA_SABIDO.vale = antes


class RetratoDoSom:
    def __init__(self, ler: Callable[[Sequence[str]], str | None] | None = None) -> None:
        self._ler_injetado = ler
        self._trava = threading.RLock()
        self._mudou = threading.Condition(self._trava)
        self._vez = {t: threading.RLock() for t in TIPOS}
        self._vez_da_analise = {t: threading.Lock() for t in TIPOS}
        self._contador = itertools.count(1)
        self._dono = False
        self._conectado = False
        self._laco: asyncio.AbstractEventLoop | None = None
        self._textos: dict[str, str] = {}
        self._seq: dict[str, int] = {}
        self._pendente_desde: dict[str, int] = {}
        self._escrito_em: dict[str, float] = {}
        self._duvida: dict[str, float] = {}
        self._analisado: dict[str, tuple[int, object]] = {}
        self._geracao = 0
        self._geracao_do_tipo: dict[str, int] = dict.fromkeys(TIPOS, 0)
        self._esperas: set[tuple[asyncio.AbstractEventLoop, asyncio.Event]] = set()
        self._sem_json = False
        self._aviso_novo: dict[str, float] = {}
        self._aviso_lido: dict[str, float] = {}
        self._chegadas: dict[str, Chegada] = {}


    def _ler(self, argv: Sequence[str]) -> str | None:
        ler = self._ler_injetado or ler_do_servidor
        try:
            return ler(list(argv))
        except Exception as exc:
            logger.debug("retrato_do_som_leitura_falhou", err=str(exc))
            return None

    def _ler_o_grafo(self) -> str | None:
        return self._ler(["pw-dump"]) if self._ler_injetado is not None else ler_o_pw_dump()

    def _ler_o_tipo(self, tipo: str) -> str | None:
        if tipo not in _TIPOS_EM_JSON:
            return self._ler(_LEITURA_DO_TIPO[tipo])
        if not self._sem_json:
            texto = self._ler(_LEITURA_DO_TIPO[tipo])
            if texto is not None and texto.lstrip().startswith("["):
                return completar_o_json(texto, self._ler_o_grafo)
            sonda = self._ler(_SONDA_DO_JSON)
            if sonda is not None and sonda.lstrip().startswith("{"):
                return None
        curto = self._ler(_LEITURA_CURTA_DO_TIPO[tipo])
        if curto is not None and not self._sem_json:
            logger.info("retrato_do_som_sem_a_porta_do_json", tipo=tipo)
            self._sem_json = True
        return curto

    def _reler_um(self, tipo: str) -> bool:
        with self._trava:
            seq = next(self._contador)
            if tipo in self._aviso_novo:
                self._aviso_lido[tipo] = self._aviso_novo.pop(tipo)
        texto = self._ler_o_tipo(tipo)
        with self._trava:
            if texto is None:
                if self._seq.get(tipo, 0) < seq:
                    self._duvida[tipo] = time.monotonic()
                    if self._pendente_desde.get(tipo, 0) < seq:
                        self._pendente_desde.pop(tipo, None)
                return False
            if self._seq.get(tipo, 0) > seq:
                return False
            antes = self._textos.get(tipo)
            if tipo == "server":
                mudou = antes is None or (
                    _servidor_sem_o_cliente(antes) != _servidor_sem_o_cliente(texto))
            else:
                mudou = antes != texto
            self._textos[tipo] = texto
            self._seq[tipo] = seq
            self._duvida.pop(tipo, None)
            if self._pendente_desde.get(tipo, 0) < seq:
                self._pendente_desde.pop(tipo, None)
            if mudou:
                self._analisado.pop(tipo, None)
            return mudou

    def _reler_na_vez(self, tipo: str) -> bool:
        with self._vez[tipo]:
            return self._reler_um(tipo)

    def reler(self, tipos: Iterable[str]) -> frozenset[str]:
        tipos = tuple(dict.fromkeys(tipos))
        inicio = time.monotonic()
        mudaram = frozenset(t for t in tipos if t in _LEITURA_DO_TIPO
                            and self._reler_na_vez(t))
        if mudaram:
            self._avisar(mudaram)
        if "source-outputs" in tipos:
            self._ja_se_sabe_quem_chegou(inicio)
        return mudaram

    def _ja_se_sabe_quem_chegou(self, inicio: float) -> None:
        with self._trava:
            if "source-outputs" not in self._duvida:
                self._chegadas = {
                    qual: c for qual, c in self._chegadas.items() if c.quando > inicio}

    def carregar(self) -> bool:
        self.reler(TIPOS)
        return self.completo()

    def completo(self) -> bool:
        return not self.faltando()

    def faltando(self) -> frozenset[str]:
        with self._trava:
            return frozenset(t for t in TIPOS if t not in self._textos or t in self._duvida)

    def algum_em_dia(self) -> bool:
        with self._trava:
            return any(t in self._textos and t not in self._duvida for t in TIPOS)


    def assumir(self, laco: asyncio.AbstractEventLoop | None = None) -> None:
        with self._trava:
            self._dono = True
            self._conectado = True
            self._laco = laco
        self._avisar()

    def perdeu_o_servidor(self) -> None:
        with self._trava:
            if not self._conectado:
                return
            self._conectado = False
        self._avisar()

    def soltar(self) -> None:
        with self._trava:
            self._dono = False
            self._conectado = False
            self._laco = None
            self._textos.clear()
            self._seq.clear()
            self._pendente_desde.clear()
            self._duvida.clear()
            self._analisado.clear()
            self._aviso_novo.clear()
            self._aviso_lido.clear()
            self._chegadas.clear()
            self._sem_json = False
        self._avisar()

    @property
    def dono(self) -> bool:
        with self._trava:
            if self._dono and self._laco is not None and self._laco.is_closed():
                self._dono = False
                self._conectado = False
                self._laco = None
            return self._dono

    @property
    def vivo(self) -> bool:
        with self._trava:
            return self.dono and self._conectado

    @property
    def geracao(self) -> int:
        with self._trava:
            return self._geracao

    def marca(self, tipos: Iterable[str] | None = None) -> int:
        with self._trava:
            if tipos is None:
                return self._geracao
            return sum(self._geracao_do_tipo.get(t, 0) for t in tipos)


    def chegou_aviso(self, tipo: str, *, novo: bool = False, qual: str = "") -> bool:
        agora = time.monotonic()
        with self._trava:
            self._aviso_novo.setdefault(tipo, agora)
            if tipo != "source-outputs":
                return False
            if novo:
                self._chegadas.setdefault(qual, Chegada(agora))
            return any(not c.fonte for c in self._chegadas.values())

    def ver_de_quem_gravam(self) -> None:
        curta = self._sem_json
        leituras = _LEITURA_CURTA_DO_TIPO if curta else _LEITURA_DO_TIPO
        texto = self._ler(leituras["source-outputs"])
        nomes = {str(no.indice): no.nome for no in self.ja_sabidos("sources")}
        with self._trava:
            if texto is None:
                self._chegadas = {qual: replace(c, fonte=c.fonte or None)
                                  for qual, c in self._chegadas.items()}
            for f in fluxos_do_texto(texto or ""):
                chegada, fonte = self._chegadas.get(str(f.indice)), nomes.get(f.alvo)
                if chegada is not None and fonte and not f.corked:
                    self._chegadas[str(f.indice)] = Chegada(
                        chegada.quando, fonte, f.propriedades.get("node.name", ""))
            self._mudou.notify_all()

    def chegou_alguem_em(
        self, fontes: Collection[str], menos: Collection[str] = ()
    ) -> float | None:
        with self._trava:
            return min((c.quando for c in self._chegadas.values()
                        if c.fonte is None or (c.fonte and c.fonte in fontes
                                               and not (c.quem and c.quem in menos))),
                       default=None)

    def avisado_em(self, tipo: str) -> float:
        with self._trava:
            return self._aviso_lido.get(tipo, 0.0)

    def _avisar(self, tipos: Iterable[str] = TIPOS) -> None:
        with self._trava:
            self._geracao += 1
            for tipo in tipos:
                if tipo in self._geracao_do_tipo:
                    self._geracao_do_tipo[tipo] += 1
            self._mudou.notify_all()
            esperas = list(self._esperas)
        for laco, evento in esperas:
            with contextlib.suppress(RuntimeError):
                laco.call_soon_threadsafe(evento.set)

    def acordar(self) -> None:
        with self._trava:
            self._mudou.notify_all()

    def esperar(
        self,
        desde: int,
        prazo: float,
        tipos: Iterable[str] | None = None,
        ainda: Callable[[], bool] | None = None,
    ) -> int:
        assunto = None if tipos is None else tuple(tipos)
        with self._mudou:
            if self.marca(assunto) == desde and (ainda is None or ainda()):
                self._mudou.wait(timeout=max(0.0, prazo))
            return self.marca(assunto)

    async def esperar_async(
        self, desde: int, prazo: float, tipos: Iterable[str] | None = None
    ) -> int:
        assunto = None if tipos is None else tuple(tipos)
        laco = asyncio.get_running_loop()
        limite = laco.time() + max(0.0, prazo)
        while True:
            evento = asyncio.Event()
            chave = (laco, evento)
            with self._trava:
                agora = self.marca(assunto)
                if agora != desde:
                    return agora
                self._esperas.add(chave)
            falta = limite - laco.time()
            try:
                if falta <= 0:
                    return agora
                with contextlib.suppress(TimeoutError, asyncio.TimeoutError):
                    await no_prazo(evento.wait(), timeout=falta)
            finally:
                with self._trava:
                    self._esperas.discard(chave)
            if laco.time() >= limite:
                return self.marca(assunto)


    def _precisa_reler(self, tipo: str) -> tuple[bool, float | None]:
        with self._trava:
            falhou = self._duvida.get(tipo)
            precisa = (tipo in self._pendente_desde or tipo not in self._textos
                       or falhou is not None)
        return precisa or _servidor_sob_suspeita(), falhou

    def _o_aviso_se_perdeu(self, tipo: str) -> bool:
        with self._trava:
            return tipo in self._pendente_desde and (
                time.monotonic() - self._escrito_em.get(tipo, 0.0) >= ESPERA_DO_AVISO_S)

    def _texto_em_dia(self, tipo: str) -> str | None:
        if not self.vivo:
            return None
        if getattr(_SO_O_JA_SABIDO, "vale", False) and not self._o_aviso_se_perdeu(tipo):
            guardado = self._texto_guardado(tipo)
            if guardado is not None:
                return guardado
        if self._precisa_reler(tipo)[0]:
            with self._vez[tipo]:
                precisa, falhou = self._precisa_reler(tipo)
                if falhou is not None and time.monotonic() - falhou < INTERVALO_DA_DUVIDA_S:
                    return None
                inicio = time.monotonic()
                if precisa and self._reler_um(tipo):
                    self._avisar({tipo})
                if precisa and tipo == "source-outputs":
                    self._ja_se_sabe_quem_chegou(inicio)
        return self._texto_guardado(tipo)

    def _texto_guardado(self, tipo: str) -> str | None:
        with self._trava:
            return None if tipo in self._duvida else self._textos.get(tipo)

    def ja_sabidos(self, tipo: str) -> tuple[Any, ...]:
        texto = self._texto_guardado(tipo)
        valor = None if texto is None else self._analisar(tipo, texto)
        return valor if isinstance(valor, tuple) else ()

    def _ja_analisado(self, tipo: str) -> tuple[int, tuple[int, object] | None]:
        with self._trava:
            seq = self._seq.get(tipo, 0)
            guardado = self._analisado.get(tipo)
            return seq, guardado if guardado is not None and guardado[0] == seq else None

    def _analisar(self, tipo: str, texto: str) -> object:
        seq, guardado = self._ja_analisado(tipo)
        if guardado is not None:
            return guardado[1]
        with self._vez_da_analise[tipo]:
            guardado = self._ja_analisado(tipo)[1]
            if guardado is not None:
                return guardado[1]
            return self._analisar_e_guardar(tipo, texto, seq)

    def _analisar_e_guardar(self, tipo: str, texto: str, seq: int) -> object:
        if tipo in ("sinks", "sources"):
            valor: object = nos_do_texto(texto)
        elif tipo in ("sink-inputs", "source-outputs"):
            valor = fluxos_do_texto(texto)
        elif tipo == "server":
            valor = campos_do_servidor(texto)
        else:
            valor = texto
        with self._trava:
            if self._textos.get(tipo) == texto:
                self._analisado[tipo] = (seq, valor)
        return valor

    def _nos(self, tipo: str) -> tuple[NoDeSom, ...] | None:
        texto = self._texto_em_dia(tipo)
        if texto is None:
            return None
        valor = self._analisar(tipo, texto)
        return valor if isinstance(valor, tuple) else None

    def _servidor(self) -> dict[str, str] | None:
        texto = self._texto_em_dia("server")
        if texto is None:
            return None
        valor = self._analisar("server", texto)
        return dict(valor) if isinstance(valor, dict) else None

    def responder(self, argv: Sequence[object]) -> str | _NaoSei | None:
        if verbo_do_pactl(argv) is None or not self.dono:
            return None
        if not e_leitura(argv):
            return None
        if not self.vivo:
            return NAO_SEI
        pergunta = entender(argv)
        if pergunta is None:
            texto = self._ler([str(a) for a in argv])
            return texto if texto is not None else NAO_SEI
        resposta = self._responder(pergunta)
        return NAO_SEI if resposta is None else resposta

    def _responder(self, p: Pergunta) -> str | None:
        if p.forma == "info":
            return self._texto_em_dia("server")
        if p.forma == "padrão":
            campos = self._servidor()
            if campos is None:
                return None
            chave = "Default Sink" if p.alvo == "sink" else "Default Source"
            valor = campos.get(chave)
            return None if valor is None else f"{valor}\n"
        if p.forma in ("longa", "curta") and p.tipo == "modules":
            return self._texto_em_dia("modules")
        if p.forma == "json":
            texto = self._texto_em_dia(p.tipo)
            return texto if texto is not None and texto.lstrip().startswith("[") else None
        if p.tipo in ("sink-inputs", "source-outputs"):
            texto = self._texto_em_dia(p.tipo)
            if texto is None:
                return None
            fluxos = self._analisar(p.tipo, texto)
            return curto_dos_fluxos(fluxos) if isinstance(fluxos, tuple) else None
        nos = self._nos(p.tipo)
        if nos is None:
            return None
        if p.forma == "curta":
            return curto_dos_nos(nos)
        no = self._no_por_alvo(p.tipo, nos, p.alvo)
        if no is None:
            return None
        if p.forma == "mudo":
            return None if no.mudo is None else f"Mute: {'yes' if no.mudo else 'no'}\n"
        if not no.volume:
            return None
        return f"Volume: {no.volume}\n" + (f"        {no.balanco}\n" if no.balanco else "")

    def _no_por_alvo(
        self, tipo: str, nos: tuple[NoDeSom, ...], alvo: str
    ) -> NoDeSom | None:
        nome = alvo
        if alvo in ("@DEFAULT_SINK@", "@DEFAULT_SOURCE@", "@DEFAULT_MONITOR@"):
            campos = self._servidor()
            if campos is None:
                return None
            if alvo == "@DEFAULT_SOURCE@":
                nome = campos.get("Default Source", "")
            else:
                nome = campos.get("Default Sink", "")
                if nome and alvo == "@DEFAULT_MONITOR@":
                    nome = f"{nome}.monitor"
        if not nome:
            return None
        for no in nos:
            if no.nome == nome or (nome.isdigit() and no.indice == int(nome)):
                return no
        return None

    def escreveu(self, argv: Sequence[object]) -> None:
        tipos = tipos_da_escrita(argv)
        if not tipos or not self.dono:
            return
        with self._trava:
            seq = next(self._contador)
            for tipo in tipos:
                if tipo not in self._pendente_desde:
                    self._escrito_em[tipo] = time.monotonic()
                self._pendente_desde[tipo] = seq


    def nos(self, tipo: str) -> tuple[NoDeSom, ...] | None:
        if tipo not in ("sinks", "sources"):
            raise ValueError(tipo)
        return self._nos(tipo)

    def fluxos(self, tipo: str) -> tuple[Fluxo, ...] | None:
        if tipo not in ("sink-inputs", "source-outputs"):
            raise ValueError(tipo)
        texto = self._texto_em_dia(tipo)
        if texto is None:
            return None
        valor = self._analisar(tipo, texto)
        return valor if isinstance(valor, tuple) else None

    def padrao(self, de: str) -> str | None:
        campos = self._servidor()
        if campos is None:
            return None
        return campos.get("Default Sink" if de == "sink" else "Default Source")

    def descricoes(self) -> dict[str, str]:
        fora: dict[str, str] = {}
        for tipo in ("sinks", "sources"):
            for no in self._nos(tipo) or ():
                if no.nome and no.descricao:
                    fora[no.nome] = no.descricao
        return fora


RETRATO: Final[RetratoDoSom] = RetratoDoSom()


def responder(argv: Sequence[object]) -> str | _NaoSei | None:
    return RETRATO.responder(argv)


def escreveu(argv: Sequence[object]) -> None:
    RETRATO.escreveu(argv)


__all__ = [
    "INTERVALO_DA_DUVIDA_S",
    "LEITURAS",
    "NAO_SEI",
    "RETRATO",
    "TETO_DA_LEITURA_S",
    "TIPOS",
    "TIPO_DO_EVENTO",
    "Fluxo",
    "NoDeSom",
    "Pergunta",
    "RetratoDoSom",
    "campos_do_servidor",
    "curto_dos_fluxos",
    "curto_dos_nos",
    "e_leitura",
    "entender",
    "escreveu",
    "fluxos_do_texto",
    "ler_do_servidor",
    "ler_o_pw_dump",
    "nos_do_texto",
    "responder",
    "sem_perguntar",
    "tipos_da_escrita",
    "verbo_do_pactl",
]
