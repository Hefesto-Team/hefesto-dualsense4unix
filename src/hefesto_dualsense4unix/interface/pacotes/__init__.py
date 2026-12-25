#!/usr/bin/env python3
from __future__ import annotations

import functools
import html.parser
import pathlib
import re
import sys
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.utils.nome_do_controle import SEM_NOME

from . import fios
from .camada import ABAS_POR_CONTROLE, no_nativo, recusa_no_nativo

Pintura = Callable[["Contexto"], "dict[str, Any]"]
Gesto = Callable[["Contexto", "dict[str, Any]", Any], "dict[str, Any] | None"]

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))


@dataclass
class Contexto:
    state: dict[str, Any]
    mesa: list[dict[str, Any]] = field(default_factory=list)
    conectados: list[dict[str, Any]] = field(default_factory=list)
    estados: dict[str, Any] = field(default_factory=dict)
    externos: list[dict[str, Any]] = field(default_factory=list)
    escolhido: str = ""

    def por_uniq(self, uniq: str) -> dict[str, Any]:
        for e in self.conectados:
            if str(e.get("uniq") or "") == uniq:
                return e
        return {}


PACOTES: dict[str, Pintura] = {}


def registrar(pagina: str) -> Callable[[Pintura], Pintura]:
    def dentro(fn: Pintura) -> Pintura:
        if pagina in PACOTES:
            raise SystemExit(f"ERRO: {pagina} já tem pacote ({PACOTES[pagina].__module__}). "
                             f"Dois donos para a mesma página é o defeito que este "
                             f"despachante existe para impedir.")
        PACOTES[pagina] = fn
        return fn
    return dentro


GESTOS: dict[tuple[str, str], Gesto] = {}

GESTOS_QUE_MEXEM: dict[tuple[str, str], str] = {}

UM_POR_VEZ: set[tuple[str, str]] = set()

FILA_A_PARTE: dict[tuple[str, str], Callable[[dict[str, Any]], str]] = {}


AO_ABRIR: dict[str, Callable[[], None]] = {}


def ao_abrir(pagina: str) -> Callable[[Callable[[], None]], Callable[[], None]]:
    def dentro(fn: Callable[[], None]) -> Callable[[], None]:
        AO_ABRIR[pagina] = fn
        return fn
    return dentro


def a_aba_abriu(pagina: str) -> None:
    fn = AO_ABRIR.get(pagina)
    if fn is not None:
        fn()


def gesto(pagina: str | tuple[str, ...], nome: str, *,
          grava: str = "", um_por_vez: bool = False,
          a_parte: Callable[[dict[str, Any]], str] | None = None) -> Callable[[Gesto], Gesto]:
    paginas = (pagina,) if isinstance(pagina, str) else tuple(pagina)
    limpo = grava.strip()
    if grava and not limpo:
        raise SystemExit(
            f"ERRO: o gesto {nome!r} de {paginas[0]} declarou `grava=` em branco. "
            f"Declaração vazia é pior que nenhuma: some da lista derivada "
            f"sem ninguém notar. Diga a porta ou diga a frase.")

    def dentro(fn: Gesto) -> Gesto:
        for uma in paginas:
            if (uma, nome) in GESTOS:
                raise SystemExit(
                    f"ERRO: o gesto {nome!r} de {uma} já tem dono "
                    f"({GESTOS[(uma, nome)].__module__}). Dois donos para o mesmo botão é "
                    f"o defeito que este despachante existe para impedir.")
        guardados = [_guardado_na_pagina(uma, nome, fn) for uma in paginas]
        for uma, guardado in zip(paginas, guardados, strict=True):
            GESTOS[(uma, nome)] = guardado
            if limpo:
                GESTOS_QUE_MEXEM[(uma, nome)] = limpo
            if um_por_vez:
                UM_POR_VEZ.add((uma, nome))
            if a_parte is not None:
                FILA_A_PARTE[(uma, nome)] = a_parte
        return guardados[0]
    return dentro


def _guardado_na_pagina(pagina: str, nome: str, fn: Gesto) -> Gesto:
    @functools.wraps(fn)
    def guardado(ctx: Contexto, o: dict[str, Any], ipc: Any) -> Any:
        recusa = recusa_no_nativo(pagina, nome, getattr(ctx, "state", None))
        if recusa:
            raise RuntimeError(recusa)
        return fn(ctx, o, ipc)

    return guardado


Batimento = Callable[[], str]

Coracao = Callable[["Contexto", Any], "dict[str, Batimento] | None"]

CORACOES: list[Coracao] = []

LARGADAS: list[Callable[[Any], None]] = []


def coracao(fn: Coracao) -> Coracao:
    CORACOES.append(fn)
    return fn


def largada(fn: Callable[[Any], None]) -> Callable[[Any], None]:
    LARGADAS.append(fn)
    return fn


PODAS: list[Callable[[frozenset[str]], None]] = []

_NA_MESA_ANTES: list[frozenset[str]] = [frozenset()]


def poda(fn: Callable[[frozenset[str]], None]) -> Callable[[frozenset[str]], None]:
    PODAS.append(fn)
    return fn


def na_mesa_agora(ctx: Contexto) -> frozenset[str]:
    return frozenset(str(c.get("uniq") or "") for c in ctx.conectados
                     if c.get("uniq"))


def podar_o_que_saiu(ctx: Contexto) -> frozenset[str]:
    agora = na_mesa_agora(ctx)
    antes, _NA_MESA_ANTES[0] = _NA_MESA_ANTES[0], agora
    saiu = antes - agora
    if not saiu:
        return frozenset()
    for esquecer in PODAS:
        try:
            esquecer(agora)
        except Exception as erro:
            print(f"[poda] {esquecer.__name__}: {erro}", file=sys.stderr)
    return saiu


_TRAVA_DOS_BATIMENTOS = threading.Lock()

_BATIMENTO_NA_FILA: set[tuple[str, str]] = set()

_RECUSA_NO_DIARIO: set[tuple[str, str]] = set()


def _anotar_a_recusa(chave: tuple[str, str], uniq: str, recusa: str) -> None:
    with _TRAVA_DOS_BATIMENTOS:
        if not recusa:
            _RECUSA_NO_DIARIO.discard(chave)
            return
        if chave in _RECUSA_NO_DIARIO:
            return
        _RECUSA_NO_DIARIO.add(chave)
    print(f"[coração] {chave[0]} · {uniq}: o serviço recusou o batimento: {recusa}",
          file=sys.stderr)


def _entregar_o_batimento(nome: str, uniq: str, batida: Batimento) -> None:
    fila = fila_do_controle(uniq)
    chave = (nome, fila)
    with _TRAVA_DOS_BATIMENTOS:
        if chave in _BATIMENTO_NA_FILA:
            return
        _BATIMENTO_NA_FILA.add(chave)

    def bater() -> None:
        recusa = ""
        try:
            recusa = str(batida() or "")
        except Exception as erro:
            recusa = f"{type(erro).__name__}: {erro}"
        finally:
            with _TRAVA_DOS_BATIMENTOS:
                _BATIMENTO_NA_FILA.discard(chave)
        _anotar_a_recusa(chave, uniq, recusa)

    na_fila([fila], bater, nome=f"coração {nome}")


def bater_os_coracoes(ctx: Contexto, p: Any) -> None:
    podar_o_que_saiu(ctx)
    for bate in CORACOES:
        try:
            batidas = bate(ctx, p) or {}
        except Exception as erro:
            print(f"[coração] {bate.__name__}: {erro}", file=sys.stderr)
            continue
        for uniq, batida in batidas.items():
            _entregar_o_batimento(bate.__name__, uniq, batida)


def _largar_agora(p: Any) -> None:
    for larga in LARGADAS:
        try:
            larga(p)
        except Exception as erro:
            print(f"[largada] {larga.__name__}: {erro}", file=sys.stderr)


def largar_o_que_as_abas_seguram(p: Any, *, esperar_s: float = 0.0,
                                 mesa: Any = None) -> threading.Thread | None:
    with _TRAVA_DAS_FILAS:
        filas = tuple(f for f in _O_ULTIMO_DA_FILA if f.startswith(_PREFIXO_DO_CONTROLE))
        microfones = [ev for f, ev in _O_ULTIMO_DA_FILA.items()
                      if f.startswith(_PREFIXO_DO_MICROFONE)]
    ate = time.monotonic() + esperar_s
    fio = None
    if filas or mesa is not None:
        fio = na_fila(_na_fila_da_mesa(filas, mesa), lambda: _largar_agora(p), nome="largada")
    else:
        _largar_agora(p)
    if esperar_s > 0:
        if fio is not None:
            fio.join(esperar_s)
        for ev in microfones:
            ev.wait(max(0.0, ate - time.monotonic()))
    return fio


FILA_DE_QUEM_GRAVA = "grava"

_TRAVA_DAS_FILAS = threading.Lock()

_O_ULTIMO_DA_FILA: dict[str, threading.Event] = {}


_PREFIXO_DO_CONTROLE = "controle:"

_PREFIXO_DO_MICROFONE = "microfone:"


def fila_do_controle(uniq: str) -> str:
    return f"{_PREFIXO_DO_CONTROLE}{_so_hex(str(uniq or '').strip())}"


def fila_do_microfone(uniq: str) -> str:
    return f"{_PREFIXO_DO_MICROFONE}{_so_hex(str(uniq or '').strip())}"


def _entrar_na_fila(filas: Iterable[str]) -> Callable[[Callable[[], Any]], Any]:
    minhas = tuple(dict.fromkeys(f for f in filas if f))
    meu = threading.Event()
    with _TRAVA_DAS_FILAS:
        antes = [ev for f in minhas if (ev := _O_ULTIMO_DA_FILA.get(f)) is not None]
        for f in minhas:
            _O_ULTIMO_DA_FILA[f] = meu

    def na_vez(trabalho: Callable[[], Any]) -> Any:
        try:
            for ev in antes:
                ev.wait()
            return trabalho()
        finally:
            meu.set()
            with _TRAVA_DAS_FILAS:
                for f in minhas:
                    if _O_ULTIMO_DA_FILA.get(f) is meu:
                        del _O_ULTIMO_DA_FILA[f]

    return na_vez


def na_fila(filas: Iterable[str], trabalho: Callable[[], Any], *,
            nome: str = "") -> threading.Thread:
    return fios.soltar(nome or "na-fila", _entrar_na_fila(filas), trabalho)


def na_vez_de_quem_grava(trabalho: Callable[[], Any]) -> Any:
    return _entrar_na_fila((FILA_DE_QUEM_GRAVA,))(trabalho)


def filas_do_gesto(pagina: str, nome: str, o: dict[str, Any]) -> tuple[str, ...]:
    a_parte = FILA_A_PARTE.get((pagina, nome))
    propria = a_parte(o) if a_parte is not None else ""
    if propria:
        return (propria,)
    filas: list[str] = []
    uniq = str(o.get("uniq") or "").strip()
    if uniq:
        filas.append(fila_do_controle(uniq))
    if GESTOS_QUE_MEXEM.get((pagina, nome)) or GESTOS_QUE_MEXEM.get(("*", nome)):
        filas.append(FILA_DE_QUEM_GRAVA)
    return tuple(filas)


def despachar(pagina: str, nome: str, o: dict[str, Any],
              trabalho: Callable[[], Any]) -> threading.Thread:
    return na_fila(filas_do_gesto(pagina, nome, o), trabalho,
                   nome=f"gesto {pagina}:{nome}")


def perigosos() -> set[tuple[str, str]]:
    return set(GESTOS_QUE_MEXEM)


def gesto_da_pagina(pagina: str, nome: str) -> Gesto | None:
    proprio = GESTOS.get((pagina, nome))
    if proprio is not None:
        return _com_a_espera(pagina, proprio) if pagina in MESA_EM_ESPERA else proprio
    coringa = GESTOS.get(("*", nome))
    if coringa is None or pagina not in ABAS_POR_CONTROLE:
        return coringa

    @functools.wraps(coringa)
    def na_pagina(ctx: Contexto, o: dict[str, Any], ipc: Any) -> Any:
        frase = recusa_no_nativo(pagina, nome, getattr(ctx, "state", None))
        if frase:
            raise RuntimeError(frase)
        return coringa(ctx, o, ipc)

    return na_pagina


def pacote_da_pagina(pagina: str, ctx: Contexto) -> dict[str, Any] | None:
    fn = PACOTES.get(pagina)
    if fn is None:
        return None
    fora = fn(ctx)
    molde = molde_do_lugar(pagina, ctx, fora)
    if not molde:
        return fora
    colunas = dict(fora.get(POR_CONTROLE[0]) or {})
    colunas[LUGAR_SEM_DONO] = molde
    com_molde = {**fora, POR_CONTROLE[0]: colunas}
    pinta = _PINTA.get(_chave_do_molde(pagina, ctx))
    if pinta:
        com_molde[CAMPOS_DO_LUGAR] = sorted(pinta)
    return com_molde


POR_CONTROLE = ("colunas", "cartoes", "cards")

CAMPOS_DO_LUGAR = "campos-do-lugar"

NAO_SAO_VALOR = {"cobertura", "sem_dono", CAMPOS_DO_LUGAR}


LUGAR_SEM_DONO = "*"

LUGAR_VAZIO = "vazio"

MARCAS_DO_LUGAR = "marcas"

TODOS_OS_LUGARES = frozenset({"p1", "p2", "p3", "p4"})

_BLOCO_DE_UM_CAMPO = re.compile(
    r'\[data-controle="(?P<pref>[^"]+)"\]\s*\[data-campo="(?P<campo>[^"]+)"\]')


def _o_que_o_bloco_ja_escreveu(carga: dict[str, Any]) -> dict[str, set[str]]:
    fora: dict[str, set[str]] = {}
    for seletor in (carga.get("blocos") or {}):
        achado = _BLOCO_DE_UM_CAMPO.search(str(seletor))
        if achado:
            fora.setdefault(achado.group("pref"), set()).add(achado.group("campo"))
    return fora


def apagar_os_lugares_sem_dono(
        carga: dict[str, Any],
        com_dono: Iterable[str] | None = None,
        pagina: str | None = None) -> dict[str, Any]:
    colunas = carga.setdefault("colunas", {})
    chaves: set[str] = set()
    for campos in colunas.values():
        chaves |= set(campos)
    ocupados = sorted(set(com_dono or ()) & TODOS_OS_LUGARES)
    apagar = sorted(TODOS_OS_LUGARES - set(colunas))
    ja_escrito = _o_que_o_bloco_ja_escreveu(carga)
    vazio = carga.pop(LUGAR_VAZIO, None) or {}
    pinta = chaves | {str(k) for k in (carga.pop(CAMPOS_DO_LUGAR, None) or ())}
    diz = o_que_o_desenho_diz_do_lugar_vazio(pagina) if pagina else {}
    for pref in apagar:
        colunas[pref] = dict.fromkeys(chaves - ja_escrito.get(pref, set()),
                                      TRAVESSAO)
        if IDENTIDADE_DO_LUGAR in chaves:
            colunas[pref][IDENTIDADE_DO_LUGAR] = (
                f"P{pref[1:]} {PONTO_DO_ROTULO} {SEM_NINGUEM_AQUI}")
        colunas[pref].update({k: v for k, v in diz.get(pref, {}).items()
                              if k in pinta and k not in ja_escrito.get(pref, set())})
        colunas[pref].update({k: v for k, v in vazio.items()
                              if k not in ja_escrito.get(pref, set())})
    carga["vazios"] = apagar
    carga["ocupados"] = ocupados
    return carga


_CONTROLE_DE_MENTIRA: dict[str, Any] = {"uniq": "aa:bb:cc:00:00:00", "connected": True}

_LUGAR_DE_MENTIRA: dict[str, Any] = {
    "uniq": _CONTROLE_DE_MENTIRA["uniq"], "pref": "p1",
    "jogador": None, "nome": None, "via": None,
}

_MOLDE: dict[tuple[str, str], dict[str, str]] = {}

_PINTA: dict[tuple[str, str], frozenset[str]] = {}


def _chave_do_molde(pagina: str, ctx: Contexto) -> tuple[str, str]:
    from hefesto_dualsense4unix.interface.pacotes import perfil as _perfil_

    return (pagina, _perfil_.nome_do_ativo(ctx.state))

TRAVESSAO = "—"

SEM_CONTROLE_NA_MESA = "Nenhum controle"

IDENTIDADE_DO_LUGAR = "identidade"
PONTO_DO_ROTULO = "\u2022"
SEM_NINGUEM_AQUI = "Desconectado"


ALVOS_QUE_O_TRAVESSAO_NAO_ATENDE = {"largura", "altura", "html", "fundo"}

ALVOS_QUE_O_DESENHO_DIZ = frozenset({"html", "cor", "atributo"})

_LUGAR_NO_HTML = re.compile(r'data-controle="(p\d+)"')

_SEM_FECHO = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
})


class _OlhoNaPagina(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.alvos: dict[str, set[str]] = {}
        self.mudos: set[str] = set()
        self._pilha: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = {k: (v or "") for k, v in attrs}
        chave = (d.get("data-campo") or d.get("data-papel")
                 or d.get("data-hef") or "")
        alvo = d.get("data-hef-alvo") or "texto"
        if chave:
            self.alvos.setdefault(chave, set()).add(alvo)
        quadro: dict[str, Any] = {"tag": tag, "chave": chave, "alvo": alvo,
                                  "texto": [], "filhos": []}
        if self._pilha:
            self._pilha[-1]["filhos"].append(quadro)
        self._pilha.append(quadro)
        if tag in _SEM_FECHO:
            self._fechar(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _SEM_FECHO:
            self._fechar(tag)

    def handle_endtag(self, tag: str) -> None:
        self._fechar(tag)

    def handle_data(self, data: str) -> None:
        for quadro in self._pilha:
            quadro["texto"].append(data)

    def _fechar(self, tag: str) -> None:
        for i in range(len(self._pilha) - 1, -1, -1):
            if self._pilha[i]["tag"] == tag:
                break
        else:
            return
        while len(self._pilha) > i:
            quadro = self._pilha.pop()
            if (quadro["chave"] and quadro["alvo"] == "texto"
                    and any(not "".join(f["texto"]).strip()
                            for f in quadro["filhos"])):
                self.mudos.add(quadro["chave"])

_LUGARES: dict[str, frozenset[str]] = {}


def lugares_da_pagina(pagina: str) -> frozenset[str]:
    lembrado = _LUGARES.get(pagina)
    if lembrado is not None:
        return lembrado
    from hefesto_dualsense4unix.interface import onde

    try:
        doc = onde.pagina(pagina, publicado=True).read_text(encoding="utf-8")
    except OSError:
        return frozenset()
    fora = frozenset(_LUGAR_NO_HTML.findall(doc))
    _LUGARES[pagina] = fora
    return fora

_ALVOS: dict[str, _OlhoNaPagina] = {}


def _olhar_a_pagina(pagina: str) -> _OlhoNaPagina | None:
    lembrado = _ALVOS.get(pagina)
    if lembrado is not None:
        return lembrado
    from hefesto_dualsense4unix.interface import onde

    try:
        doc = onde.pagina(pagina, publicado=True).read_text(encoding="utf-8")
    except OSError:
        return None
    olho = _OlhoNaPagina()
    olho.feed(doc)
    olho.close()
    _ALVOS[pagina] = olho
    return olho


def alvos_da_pagina(pagina: str) -> dict[str, set[str]]:
    olho = _olhar_a_pagina(pagina)
    return olho.alvos if olho is not None else {}


def enderecos_que_o_texto_apaga(pagina: str) -> frozenset[str]:
    olho = _olhar_a_pagina(pagina)
    return frozenset(olho.mudos) if olho is not None else frozenset()


_E_LUGAR = re.compile(r"p\d+")


def _o_numero_trocado(valor: str, de: int, para: int) -> str:
    return re.sub(rf"(?<![0-9A-Za-z#_.-])([Pp]?){de}(?![0-9A-Za-z_%-])",
                  lambda m: f"{m.group(1)}{para}", valor)


class _OLugarNoDesenho(html.parser.HTMLParser):
    def __init__(self, doc: str) -> None:
        super().__init__(convert_charrefs=True)
        self._doc = doc
        self._linhas = [0, *(m.end() for m in re.finditer("\n", doc))]
        self.campos: dict[str, dict[str, list[tuple[tuple[str, str], str]]]] = {}
        self.vazios: list[str] = []
        self._pilha: list[dict[str, Any]] = []

    def _onde(self) -> int:
        linha, coluna = self.getpos()
        return self._linhas[linha - 1] + coluna

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = {k: (v or "") for k, v in attrs}
        lugar = d.get("data-controle", "")
        lugar = lugar if _E_LUGAR.fullmatch(lugar) else ""
        vazio = d.get("data-conectado") == "nao"
        if lugar and vazio and lugar not in self.vazios:
            self.vazios.append(lugar)
        dentro = next((q["lugar"] for q in reversed(self._pilha) if q["lugar"]), "")
        chave = d.get("data-campo") or d.get("data-papel") or d.get("data-hef") or ""
        quadro: dict[str, Any] = {
            "tag": tag, "lugar": lugar, "campo": None,
            "miolo": self._onde() + len(self.get_starttag_text() or "")}
        if chave and dentro and not lugar:
            alvo = d.get("data-hef-alvo") or "texto"
            nome = (d.get("data-hef-atributo") or "").strip().lower()
            if alvo != "atributo":
                nome = ""
            quadro["campo"] = (dentro, chave, (alvo, nome), d.get(nome, "") if nome else "")
        self._pilha.append(quadro)
        if tag in _SEM_FECHO:
            self._fechar(tag, quadro["miolo"])

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _SEM_FECHO:
            self._fechar(tag, self._pilha[-1]["miolo"])

    def handle_endtag(self, tag: str) -> None:
        self._fechar(tag, self._onde())

    def _fechar(self, tag: str, fim: int) -> None:
        for i in range(len(self._pilha) - 1, -1, -1):
            if self._pilha[i]["tag"] == tag:
                break
        else:
            return
        while len(self._pilha) > i:
            quadro = self._pilha.pop()
            if quadro["campo"] is None:
                continue
            lugar, chave, assinatura, valor = quadro["campo"]
            if assinatura[0] == "html":
                valor = self._doc[quadro["miolo"]:fim]
            self.campos.setdefault(lugar, {}).setdefault(chave, []).append(
                (assinatura, valor))


def _a_palavra_do_desenho(alvo: str, por_lugar: dict[int, list[str]]) -> Callable[[int], str]:
    if alvo == "cor":
        return lambda _n: ""
    valores: dict[int, str] = {}
    for n, vs in por_lugar.items():
        if not vs:
            continue
        if len(set(vs)) != 1:
            return lambda _n: ""
        valores[n] = vs[0]
    if len(set(valores.values())) == 1 and (
            len(valores) > 1
            or all(_o_numero_trocado(v, n, n + 1) == v for n, v in valores.items())):
        (unica,) = set(valores.values())
        return lambda _n: unica
    if len(valores) > 1:
        ref = min(valores)
        molde = valores[ref]
        if all(_o_numero_trocado(molde, ref, n) == v for n, v in valores.items()):
            return lambda n: _o_numero_trocado(molde, ref, n)
    return lambda _n: ""


_DESENHO_DO_VAZIO: dict[str, dict[str, dict[str, str]]] = {}


def o_que_o_desenho_diz_do_lugar_vazio(pagina: str) -> dict[str, dict[str, str]]:
    lembrado = _DESENHO_DO_VAZIO.get(pagina)
    if lembrado is None:
        lembrado = _ler_o_lugar_vazio_do_desenho(pagina)
        _DESENHO_DO_VAZIO[pagina] = lembrado
    return {pref: dict(campos) for pref, campos in lembrado.items()}


def _ler_o_lugar_vazio_do_desenho(pagina: str) -> dict[str, dict[str, str]]:
    from hefesto_dualsense4unix.interface import onde

    try:
        doc = onde.pagina(pagina, publicado=True).read_text(encoding="utf-8")
    except OSError:
        return {}
    olho = _OLugarNoDesenho(doc)
    olho.feed(doc)
    olho.close()
    if not olho.vazios:
        return {}
    assinaturas: dict[str, set[tuple[str, str]]] = {}
    for campos in olho.campos.values():
        for chave, ocorrencias in campos.items():
            assinaturas.setdefault(chave, set()).update(a for a, _ in ocorrencias)
    fora: dict[str, dict[str, str]] = {pref: {} for pref in sorted(TODOS_OS_LUGARES)}
    for chave, sinais in sorted(assinaturas.items()):
        if len(sinais) != 1:
            continue
        ((alvo, _nome),) = sinais
        if alvo not in ALVOS_QUE_O_DESENHO_DIZ:
            continue
        palavra = _a_palavra_do_desenho(alvo, {
            int(pref[1:]): [v for _, v in olho.campos.get(pref, {}).get(chave, [])]
            for pref in olho.vazios})
        for pref in fora:
            fora[pref][chave] = palavra(int(pref[1:]))
    return fora


def chaves_por_controle(pacote: dict[str, Any]) -> set[str]:
    fora: set[str] = set()
    for nome in POR_CONTROLE:
        for campos in (pacote.get(nome) or {}).values():
            if not isinstance(campos, dict):
                continue
            fora |= {str(k) for k, v in campos.items()
                     if not isinstance(v, (dict, list))}
    return fora


def molde_do_lugar(
    pagina: str, ctx: Contexto, pacote: dict[str, Any] | None = None
) -> dict[str, str]:
    if ctx.conectados:
        return {}
    pacote = pacote if pacote is not None else {}
    if chaves_por_controle(pacote):
        return {}
    fn = PACOTES.get(pagina)
    if fn is None:
        return {}
    if not lugares_da_pagina(pagina):
        return {}
    chave = _chave_do_molde(pagina, ctx)
    lembrado = _MOLDE.get(chave)
    if lembrado is not None and chave in _PINTA:
        return dict(lembrado)
    alvos = alvos_da_pagina(pagina)
    if not alvos:
        return {}
    fantasma = Contexto(
        state=ctx.state, mesa=[dict(_LUGAR_DE_MENTIRA)],
        conectados=[dict(_CONTROLE_DE_MENTIRA)], estados=dict(ctx.estados))
    try:
        seria = fn(fantasma)
    except Exception:
        seria = {}
    apaga = enderecos_que_o_texto_apaga(pagina)
    molde = dict.fromkeys(
        sorted(k for k in chaves_por_controle(seria)
               if not (alvos.get(k, set()) & ALVOS_QUE_O_TRAVESSAO_NAO_ATENDE)
               and k not in apaga),
        TRAVESSAO)
    _MOLDE[chave] = molde
    _PINTA[chave] = frozenset(chaves_por_controle(seria))
    return dict(molde)


def topo(ctx: Contexto) -> dict[str, Any]:
    from hefesto_dualsense4unix.interface import mesa_viva

    from . import a06_navegacao as _a06

    _, conta_b = mesa_viva.texto_da_contagem(ctx.mesa)
    from hefesto_dualsense4unix.interface.pacotes import perfil as _perfil

    ativo = _perfil.nome_do_ativo(ctx.state)
    do_rodape = ativo or _o_perfil_do_rodape()
    em_uso = ativo if servico_do_menu(ctx.state) != "parado" else ""
    return {
        "nativo": "sim" if no_nativo(ctx.state) else "nao",
        "servico": servico_do_menu(ctx.state),
        "navegacao-travada": _a_navegacao_travada(ctx.state),
        "navegacao-trava-dica": _a06.dica_da_trava_agora(),
        "conta-b": conta_b or _o_que_o_topo_diz_da_mesa_vazia(ctx.state),
        "perfil": em_uso or "—",
        "rodape.aplicar": _dica_do_aplicar(ctx.state),
        "rodape.salvar": _dica_do_salvar(do_rodape),
        "rodape.exportar": _dica_do_exportar(do_rodape),
    }


def _a_navegacao_travada(state: dict[str, Any] | None) -> str:
    bloco = (state or {}).get("navegacao")
    travada = isinstance(bloco, dict) and bloco.get("interna_ligada") is False
    return "true" if travada else "false"


def _o_que_o_topo_diz_da_mesa_vazia(state: dict[str, Any] | None) -> str:
    return SEM_CONTROLE_NA_MESA if state else ""


def servico_do_menu(state: dict[str, Any] | None) -> str:
    if not state:
        return "parado"
    return "pausado" if state.get("paused") else "de-pe"


DICA_DO_SALVAR_SEM_PERFIL = "Grava no computador."


_QUANDO_VOLTA = {
    "jogo": "o que você salvar aqui volta sozinho toda vez que este jogo abrir.",
    "manual": "vale quando você escolher este perfil.",
}

DICA_DO_APLICAR = (
    "Vale agora: envia a configuração aos controles na hora. Não grava — ao "
    "trocar de perfil ou reiniciar, volta ao que está salvo.")
CAUDA_DO_FREESTYLE = "Vale em todo jogo enquanto o Modo Freestyle estiver ligado."


def _dica_do_aplicar(state: dict[str, Any] | None) -> str:
    if (state or {}).get("freestyle_ligado") is True:
        return f"{DICA_DO_APLICAR} {CAUDA_DO_FREESTYLE}"
    return DICA_DO_APLICAR


def _tipo_do_perfil(nome: str) -> str:
    from hefesto_dualsense4unix.interface.pacotes import perfil as _perfil
    from hefesto_dualsense4unix.profiles.manager import e_o_freestyle

    if e_o_freestyle(nome):
        return "freestyle"
    try:
        cru = _perfil.ativo(nome) if nome else {}
        casamento = cru.get("match") if cru else None
    except Exception:
        return ""
    if not isinstance(casamento, dict):
        return ""
    tipo = casamento.get("type", "criteria")
    if tipo == "criteria":
        regra = ("window_class", "window_title_regex", "process_name")
        return "jogo" if any(casamento.get(k) for k in regra) else "manual"
    if tipo == "any":
        return "manual"
    return tipo if tipo in _QUANDO_VOLTA else ""


def _dica_do_salvar(ativo: str) -> str:
    if not ativo:
        return DICA_DO_SALVAR_SEM_PERFIL
    onde = f"no perfil {ativo}"
    quando = _QUANDO_VOLTA.get(_tipo_do_perfil(ativo), "")
    if not quando:
        return f"Grava {onde}. É onde a mudança vai cair."
    return f"Grava {onde}. É onde a mudança vai cair: {quando}"


def _o_perfil_do_rodape() -> str:
    from hefesto_dualsense4unix.interface.pacotes.rodape import perfil_do_rodape

    return perfil_do_rodape({})


def _dica_do_exportar(ativo: str) -> str:
    qual = f"o perfil {ativo}" if ativo else "o perfil ativo"
    return (f"Escreve {qual} num arquivo .json, para guardar ou levar para "
            "outra máquina.")


def jogador_de(c: dict[str, Any]) -> int | None:
    for chave in ("player_slot", "player"):
        valor = c.get(chave)
        if valor is None:
            continue
        try:
            n = int(valor)
        except (TypeError, ValueError):
            continue
        if n > 0:
            return n
    return None


NOME_SEM_LEITURA = "Não sei"

VIA_DO_TRANSPORTE = {"usb": "USB", "bt": "BT"}


def identidade_de(
    c: dict[str, Any], mesa: list[dict[str, Any]] | None = None
) -> str:
    declarado = c.get("nome_declarado")
    if isinstance(declarado, str) and declarado.strip():
        return declarado.strip()

    modelo = c.get("modelo")
    if isinstance(modelo, str) and modelo.strip():
        return modelo.strip()

    uniq = str(c.get("uniq") or "")
    for item in mesa or []:
        if str(item.get("uniq") or "") != uniq:
            continue
        nome = item.get("nome")
        if isinstance(nome, str) and nome.strip() and nome.strip() != NOME_SEM_LEITURA:
            return nome.strip()
        break

    from hefesto_dualsense4unix.app.actions.home_actions import (
        palavra_do_transporte,
    )

    if not str(c.get("transport") or "").strip():
        return "—"
    return palavra_do_transporte(c.get("transport")) or "—"


def modelo_de(c: dict[str, Any], mesa: list[dict[str, Any]] | None = None) -> str:
    modelo = identidade_de(c, mesa)
    so_a_via = identidade_de({"transport": c.get("transport")})
    return SEM_NOME if modelo in (TRAVESSAO, so_a_via) else modelo


def jogador_e_nome(c: dict[str, Any], nome: str) -> str:
    numero = jogador_de(c)
    return f"P{numero} · {nome}" if numero else nome


def normalizar(pacote: dict[str, Any], para_pref: dict[str, str] | None = None) -> dict[str, Any]:
    para_pref = para_pref or {}
    colunas: dict[str, dict[str, Any]] = {}
    for nome in POR_CONTROLE:
        for chave, valores in (pacote.get(nome) or {}).items():
            if not isinstance(valores, dict):
                continue
            pref = para_pref.get(chave) or para_pref.get(_so_hex(chave)) or chave
            colunas.setdefault(pref, {}).update(valores)

    mesa = dict(pacote.get("mesa") or {})
    for chave, valor in pacote.items():
        if chave in NAO_SAO_VALOR or chave in POR_CONTROLE or chave == "mesa":
            continue
        if isinstance(valor, list):
            if all(not isinstance(x, (dict, list)) for x in valor):
                mesa.setdefault(chave, valor)
            continue
        if isinstance(valor, dict):
            continue
        mesa.setdefault(chave, valor)
    fora: dict[str, Any] = {"mesa": mesa, "colunas": colunas}
    blocos = pacote.get("blocos")
    if isinstance(blocos, dict) and blocos:
        fora["blocos"] = blocos
    vazio = pacote.get(LUGAR_VAZIO)
    if isinstance(vazio, dict) and vazio:
        fora[LUGAR_VAZIO] = {str(k): v for k, v in vazio.items()
                             if not isinstance(v, (dict, list))}
    marcas = pacote.get(MARCAS_DO_LUGAR)
    if isinstance(marcas, dict):
        fora[MARCAS_DO_LUGAR] = {
            str(classe): sorted({para_pref.get(str(u)) or para_pref.get(_so_hex(str(u)))
                                 or str(u) for u in (lugares or [])})
            for classe, lugares in marcas.items()}
    campos = pacote.get(CAMPOS_DO_LUGAR)
    if isinstance(campos, (list, tuple, set, frozenset)) and campos:
        fora[CAMPOS_DO_LUGAR] = sorted(str(k) for k in campos)
    return fora


def _so_hex(chave: str) -> str:
    return chave.replace(":", "").lower()


MESA_EM_ESPERA: dict[str, Callable[[], bool]] = {}
FRASE_DA_ESPERA = "Termine os Primeiros passos"


def _com_a_espera(pagina: str, fn: Gesto) -> Gesto:
    @functools.wraps(fn)
    def esperando(ctx: Contexto, o: dict[str, Any], ipc: Any) -> Any:
        espera = MESA_EM_ESPERA.get(pagina)
        if espera is not None and espera():
            raise RuntimeError(FRASE_DA_ESPERA)
        return fn(ctx, o, ipc)

    return esperando


def contexto_da_aba(pagina: str, ctx: Contexto) -> Contexto:
    espera = MESA_EM_ESPERA.get(pagina)
    if espera is None or not espera():
        return ctx
    return Contexto(state={**ctx.state, "controllers": []}, estados=dict(ctx.estados))


from . import (  # noqa: E402
    a01_jogar,  # noqa: F401
    a02_controles,  # noqa: F401
    a03_gatilhos,  # noqa: F401
    a04_iluminacao,  # noqa: F401
    a05_vibracao,  # noqa: F401
    a06_navegacao,  # noqa: F401
    a07_lancadores,  # noqa: F401
    a08_conexoes,  # noqa: F401
    a09_sistema,  # noqa: F401
    a10_perfis,  # noqa: F401
    a11_calibrar_sensores,  # noqa: F401
    a12_mapa_das_portas,  # noqa: F401
    a13_mapa_do_controle,  # noqa: F401
    atualizacoes,  # noqa: F401
    camada,  # noqa: F401
    primeiros_passos,  # noqa: F401
    rodape,  # noqa: F401
)


def _carregar_tudo() -> None:
    import importlib
    aqui = pathlib.Path(__file__).resolve().parent
    for f in sorted(aqui.glob("a[0-9][0-9]_*.py")):
        importlib.import_module(f"{__name__}.{f.stem}")
    importlib.import_module(f"{__name__}.rodape")
    importlib.import_module(f"{__name__}.atualizacoes")
    importlib.import_module(f"{__name__}.camada")
    importlib.import_module(f"{__name__}.primeiros_passos")


_carregar_tudo()


def _na_fila_da_mesa(filas: tuple[str, ...], mesa: Any) -> tuple[str, ...]:
    return (*filas, *(fila_do_controle(str(c.get("uniq") or "")) for c in mesa or ()
                      if isinstance(c, dict) and c.get("uniq")))
