from __future__ import annotations

import contextlib
import json
import re
import threading
from functools import cache
from html.parser import HTMLParser

FRASES_BANIDAS: tuple[str, ...] = (
    "derrubam o controle",
    "resultado é ZERO",
    "gatilhos ficam duros",
    "foram renumerados",
    "jogo manda",
    "fala direto com o controle",
    "quem manda nele",
)


PALAVRAS_BANIDAS: tuple[str, ...] = (
    "env",
    "vdf",
    "uinput",
    "hidraw",
    "MAC",
    "uniq",
    "wrapper_used",
    "dedup",
    "mesa",
    "janela do aplicativo",
    "linha de comando",
    "reconciliad",
    "compactada",
)

INGLES_NA_TELA: tuple[str, ...] = (
    "controller", "controllers", "player", "players", "trigger", "triggers", "vibration",
    "rumble", "haptics", "lightbar", "lights", "touchpad", "gyroscope", "gyro", "stick",
    "sticks", "d-pad", "button", "buttons", "cross", "circle", "square", "triangle", "create",
    "options", "microphone", "mic", "mute", "speaker", "profile", "profiles", "launcher",
    "launchers", "extension", "extensions", "keyboard", "mouse", "tray", "service", "daemon",
    "pair", "adapter", "cable", "wireless", "battery", "shortcut", "shortcuts", "default",
    "restore", "settings", "apply", "save", "calibrate", "update", "effect", "effects",
    "intensity", "strength", "bow", "weapon", "rigid", "galloping", "machine", "feedback",
    "resistance", "custom", "on", "off", "enabled", "disabled", "cancel", "close", "back",
    "next", "loading", "connected", "disconnected", "connect", "disconnect", "yes", "error",
    "warning", "add", "edit", "color", "brightness", "left", "right", "charging", "dark",
    "theme", "click", "layout", "check-up", "script", "scripts", "notebook", "kernel",
    "firmware", "hub", "hubs", "webcam", "dongle", "dongles",
)

INGLES_QUE_PASSA: dict[str, tuple[str, ...]] = {
    "modelo de controle": ("Pro Controller", "Steam Controller"),
    "botão ou peça do controle": ("Create", "Options", "lightbar", "touchpad", "d-pad"),
    "estilo de jogo": ("Point and click",),
    "D-01J-PLAYER-ESMAECIDO": ("Player",),
    "D-REDACAO-DAS-DUAS-PERGUNTAS-DE-RADIO": ("dongle", "dongles"),
    "uso comum medido em 24/12/2026, que só sai da tela com escolha": (
        "layout", "sticks", "check-up", "script", "scripts", "notebook", "kernel", "firmware", "hub",
        "hubs", "mouse", "webcam", "daemon", "mic", "rumble antigo",
    ),
}

_COLADO = r"0-9A-Za-zÀ-ÖØ-öø-ÿ_\-"


class _Mudos(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._base = 0
        self._aberto: int | None = None
        self.trechos: list[tuple[int, int]] = []

    def goahead(self, end: bool) -> None:
        antes, base = len(self.rawdata), self._base
        super().goahead(end)
        self._base = base + antes - len(self.rawdata)

    def parse_comment(self, i: int, report: bool = True) -> int:
        j = super().parse_comment(i, report)
        if j >= 0:
            self.trechos.append((self._base + i, self._base + j))
        return j

    def parse_starttag(self, i: int) -> int:
        j = super().parse_starttag(i)
        if j >= 0 and self.cdata_elem in ("script", "style") and self._aberto is None:
            self._aberto = self._base + i
        return j

    def parse_endtag(self, i: int) -> int:
        estava_dentro = self.cdata_elem is not None
        j = super().parse_endtag(i)
        if estava_dentro and self.cdata_elem is None and self._aberto is not None and j >= 0:
            self.trechos.append((self._aberto, self._base + j))
            self._aberto = None
        return j


def trechos_mudos(pagina: str) -> list[tuple[int, int]]:
    leitor = _Mudos()
    leitor.feed(pagina)
    leitor.close()
    if leitor._aberto is not None:
        leitor.trechos.append((leitor._aberto, len(pagina)))
    return sorted(leitor.trechos)


class _Roteiros(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.achados: list[tuple[dict[str, str | None], str]] = []
        self._atual: tuple[dict[str, str | None], list[str]] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            self._atual = (dict(attrs), [])

    def handle_data(self, data: str) -> None:
        if self._atual is not None:
            self._atual[1].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._atual is not None:
            self.achados.append((self._atual[0], "".join(self._atual[1])))
            self._atual = None


def roteiros_de(pagina: str) -> list[tuple[dict[str, str | None], str]]:
    leitor = _Roteiros()
    leitor.feed(pagina)
    leitor.close()
    if leitor._atual is not None:
        leitor.achados.append((leitor._atual[0], "".join(leitor._atual[1])))
    return leitor.achados


def sem_o_mudo(pagina: str) -> str:
    letras = list(pagina)
    for inicio, fim in trechos_mudos(pagina):
        _apagar(letras, inicio, fim)
    return "".join(letras)

_CODIGO = re.compile(r"<code\b[^>]*>.*?</code>", re.S | re.I)

_ATRIBUTO_LIDO = re.compile(
    r"\b(?:title|placeholder|label|alt|data-(?:hef-)?dica(?:-aceso|-apagado)?|data-titulo"
    r"|data-(?:on|off|sim|outro|sistema|extensao|hef-em-voo))\s*=\s*(\"[^\"]*\"|'[^']*')", re.I
)

_TAG = re.compile(r"<(?:\"[^\"]*\"|'[^']*'|[^>\"'])*>", re.S)


def _apagar(alvo: list[str], inicio: int, fim: int) -> None:
    for i in range(inicio, fim):
        if alvo[i] != "\n":
            alvo[i] = " "


_SEM_FECHO = frozenset(
    (
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    )
)

_ABERTURA = re.compile(
    r"<([A-Za-z][A-Za-z0-9:-]*)((?:\"[^\"]*\"|'[^']*'|[^>\"'])*)>", re.S
)


def _valor(atributos: str, nome: str) -> str:
    achado = re.search(
        rf"\b{re.escape(nome)}\s*=\s*(\"([^\"]*)\"|'([^']*)'|([^\s>]+))",
        atributos,
        re.I | re.S,
    )
    if achado is None:
        return ""
    return next(g for g in achado.groups()[1:] if g is not None)


def _casa(nome: str, atributos: str, seletor: str) -> bool:
    if seletor.startswith("."):
        return seletor[1:] in _valor(atributos, "class").split()
    if seletor.startswith("#"):
        return _valor(atributos, "id") == seletor[1:]
    return nome.lower() == seletor.lower()


def _fim_do_elemento(pagina: str, nome: str, apos: int) -> int:
    par = re.compile(
        rf"<(/?){re.escape(nome)}\b((?:\"[^\"]*\"|'[^']*'|[^>\"'])*)>", re.I | re.S
    )
    fundo = 1
    for achada in par.finditer(pagina, apos):
        if achada.group(1):
            fundo -= 1
            if fundo == 0:
                return achada.end()
        elif not achada.group(2).rstrip().endswith("/"):
            fundo += 1
    raise ValueError(
        f"<{nome}> aberto em {apos} e nunca fechado — a régua não sabe onde o "
        "elemento escondido termina, e chutar aqui apagaria o resto da página. "
        "Conserte o HTML: o produto renderiza esta mesma marcação."
    )


def _apagar_o_escondido(
    letras: list[str], pagina: str, escondidos: tuple[str, ...]
) -> None:
    if not escondidos:
        return
    for abertura in _ABERTURA.finditer(pagina):
        nome, atributos = abertura.group(1), abertura.group(2)
        if not any(_casa(nome, atributos, s) for s in escondidos):
            continue
        if nome.lower() in _SEM_FECHO or atributos.rstrip().endswith("/"):
            fim = abertura.end()
        else:
            fim = _fim_do_elemento(pagina, nome, abertura.end())
        _apagar(letras, abertura.start(), fim)


def _ler(pagina: str, escondidos: tuple[str, ...] = ()) -> str:
    letras = list(sem_o_mudo(pagina))
    limpo = "".join(letras)
    _apagar_o_escondido(letras, limpo, escondidos)
    limpo = "".join(letras)
    for codigo in _CODIGO.finditer(limpo):
        _apagar(letras, codigo.start(), codigo.end())
    limpo = "".join(letras)
    for tag in _TAG.finditer(limpo):
        lidos = [m.span(1) for m in _ATRIBUTO_LIDO.finditer(tag.group(0))]
        _apagar(letras, tag.start(), tag.end())
        for a, b in lidos:
            for i in range(tag.start() + a + 1, tag.start() + b - 1):
                letras[i] = limpo[i]
    return "".join(letras)


def texto_visivel(pagina: str) -> str:
    return _ler(pagina)


def texto_visivel_no_produto(pagina: str) -> str:
    from hefesto_dualsense4unix.interface.folha_da_casa import seletores_escondidos

    return _ler(pagina, seletores_escondidos())


def _com_borda(miolo: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?<![{_COLADO}])(?<![{_COLADO}]\.)(?:{miolo})(?![{_COLADO}])(?!\.[{_COLADO}])",
        re.IGNORECASE,
    )


@cache
def _borda(palavra: str) -> re.Pattern[str]:
    return _com_borda(re.escape(palavra))


_PASSA = re.compile("«[^»]*»|" + _com_borda("|".join(
    re.escape(n) for nomes in INGLES_QUE_PASSA.values() for n in nomes
)).pattern, re.IGNORECASE)
_CHAVE_DA_CARGA = re.compile(r'"[\w.:/+-]*"')
_SOLTA = re.compile(r"[a-z-]+")
_SOLTAS = frozenset(INGLES_NA_TELA)


def _da_carga(texto: str) -> str:
    with contextlib.suppress(ValueError):
        lido = json.loads(texto)
        if isinstance(lido, str):
            return lido
    return texto


def _ingles_no_lido(lido: str) -> str | None:
    soltas = _SOLTAS.intersection(_SOLTA.findall(lido.lower()))
    if not soltas:
        return None
    limpo = _PASSA.sub(" ", " ".join(lido.split()))
    return next((a.group(0) for p in sorted(soltas) if (a := _borda(p).search(limpo))), None)


def ingles_em(texto: str) -> str | None:
    if _CHAVE_DA_CARGA.fullmatch(texto.strip()):
        return None
    lido = _da_carga(texto)
    if "<" not in lido:
        return _ingles_no_lido(lido)
    por_alto = _TAG.sub(" ", lido) + " ".join(_ATRIBUTO_LIDO.findall(lido))
    return _ingles_no_lido(por_alto) and _ingles_no_lido(_ler(lido))


def frase_banida_em(texto: str) -> str | None:
    for frase in FRASES_BANIDAS:
        if frase in texto:
            return frase
    return None


_ATRIBUTO_DE_ENDERECO = re.compile(r'(?<![\w-])(?:name|id|for|class)=\\?"$')


def _valor_de_atributo_de_endereco(texto: str, inicio: int, fim: int) -> bool:
    return (bool(_ATRIBUTO_DE_ENDERECO.search(texto[max(0, inicio - 10):inicio]))
            and texto[fim:fim + 2] in ('"', '\\"', '" ', '">', '"/'))


def palavra_banida_em(texto: str) -> str | None:
    for palavra in PALAVRAS_BANIDAS:
        if texto.strip().lower() == palavra.lower():
            continue
        for achada in _borda(palavra).finditer(texto):
            antes = texto[achada.start() - 1:achada.start()]
            depois = texto[achada.end():achada.end() + 2]
            if antes == '"' and depois == '":':
                continue
            if _valor_de_atributo_de_endereco(texto, achada.start(), achada.end()):
                continue
            return palavra
    return None


def primeiro_trecho_banido(texto: str) -> str | None:
    return frase_banida_em(texto) or palavra_banida_em(texto) or ingles_em(texto)


def sem_o_trecho(texto: str, trecho: str) -> str:
    if trecho in FRASES_BANIDAS:
        return texto.replace(trecho, " ")
    lido = _da_carga(texto)
    if lido is texto:
        return _borda(trecho).sub(" ", texto)
    return json.dumps(_borda(trecho).sub(" ", lido), ensure_ascii=False)


CITACOES_QUE_O_FUNIL_LEMBRA = 16

_CITADOS: dict[str, None] = {}
_TRAVA_DOS_CITADOS = threading.Lock()


def citar(texto: str) -> str:
    if texto:
        with _TRAVA_DOS_CITADOS:
            _CITADOS.pop(texto, None)
            _CITADOS[texto] = None
            while len(_CITADOS) > CITACOES_QUE_O_FUNIL_LEMBRA:
                _CITADOS.pop(next(iter(_CITADOS)))
    return texto


def citados() -> tuple[str, ...]:
    with _TRAVA_DOS_CITADOS:
        return tuple(_CITADOS)


def sem_o_citado(texto: str) -> str:
    for citado in citados():
        if citado in texto:
            texto = texto.replace(citado, "\n")
    return texto
