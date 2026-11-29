"""O atalho de menu de cada jogo de uma extensão de lançador (``lancador.atalhos_dos_jogos``).

Chamado onde o Hefesto já relê a biblioteca da extensão ligada
(:func:`censo_dos_lancadores.leitura_das_chaves_de_janela`) e no ``ligar``, ``desligar`` e
``remover`` de ``mods.instalador``. Cada jogo instalado com ``abrir`` ganha o
``hefesto-<id>-<chave>.desktop`` em ``$XDG_DATA_HOME/applications``. O registro ao lado do das
extensões guarda o sha256 do que o Hefesto escreveu: só o arquivo que ainda é esse se apaga ou se
reescreve; o editado fica e deixa de ser dele, o apagado não volta enquanto o jogo estiver na
lista, o de mesmo nome alheio nunca se toca, e leitura incompleta não apaga nada. A releitura
leva também os atalhos da extensão que deixou de pedir (:func:`soltar_as_que_sairam`).
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import jogos_locais

if TYPE_CHECKING:
    from hefesto_dualsense4unix.mods.instalador import Lugares

NOME_DO_REGISTRO = "atalhos-dos-lancadores.json"

ICONE_GENERICO = "applications-games"

DELE = "dele"
SOLTO = "solto"
APAGADO = "apagado"

_TETO_DO_ARQUIVO = 1 << 20

_SEM_ASPAS = re.compile(r"[A-Za-z0-9_.+,/:@=-]+")

_BRANCOS = re.compile(r"\s+")


def nome_do_arquivo(mod_id: str, chave: str) -> str:
    """O nome do atalho de um jogo: ``hefesto-<id da extensão>-<chave>.desktop``."""
    return f"hefesto-{mod_id}-{chave}.desktop"


def pasta_dos_atalhos(lar: Path | None = None) -> Path:
    """O ``applications`` do XDG de quem usa (com ``lar``, o do lar dado)."""
    return censo._onde(lar).dados / "applications"


def _caminho_do_registro(lugares: Lugares | None) -> Path:
    from hefesto_dualsense4unix.mods.instalador import Lugares as _Lugares

    return (lugares or _Lugares.do_xdg()).registro.with_name(NOME_DO_REGISTRO)


@contextlib.contextmanager
def _com_o_registro(caminho: Path) -> Iterator[dict[str, dict[str, dict[str, str]]]]:
    """O registro lido sob trava; o que o bloco muda se grava, inteiro e de uma vez, no fim."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    trava = os.open(str(caminho.with_name(caminho.name + ".trava")),
                    os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(trava, fcntl.LOCK_EX)
        dado = _ler_o_registro(caminho)
        antes = json.dumps(dado, sort_keys=True)
        yield dado
        if json.dumps(dado, sort_keys=True) != antes:
            corpo = json.dumps({"extensoes": dado}, sort_keys=True, indent=1)  # (noqa-acento)
            _gravar(caminho, corpo.encode("utf-8"), 0o600)
    finally:
        os.close(trava)


def _ler_o_registro(caminho: Path) -> dict[str, dict[str, dict[str, str]]]:
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    extensoes = bruto.get("extensoes") if isinstance(bruto, dict) else None  # (noqa-acento)
    if not isinstance(extensoes, dict):
        return {}
    saida: dict[str, dict[str, dict[str, str]]] = {}
    for mod_id, atalhos in extensoes.items():
        if not isinstance(mod_id, str) or not isinstance(atalhos, dict):
            continue
        saida[mod_id] = {
            nome: {"sha256": str(r.get("sha256", "")), "estado": str(r.get("estado", ""))}
            for nome, r in atalhos.items()
            if isinstance(nome, str) and isinstance(r, dict)
            and r.get("estado") in (DELE, SOLTO, APAGADO)}
    return saida


def _gravar(caminho: Path, conteudo: bytes, modo: int) -> None:
    """Grava de uma vez: o arquivo ao lado e o ``rename``."""
    descritor, temporario = tempfile.mkstemp(dir=str(caminho.parent), prefix=".hefesto-")
    try:
        with os.fdopen(descritor, "wb") as arquivo:
            arquivo.write(conteudo)
        os.chmod(temporario, modo)
        os.replace(temporario, caminho)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporario)
        raise


def _sha(alvo: Path) -> str | None:
    """O sha256 do atalho se for arquivo comum; ``None`` se sumiu, é link ou não se lê."""
    dados: bytes | None = None
    with contextlib.suppress(OSError):
        if not alvo.is_symlink() and alvo.is_file():
            dados = alvo.read_bytes()[:_TETO_DO_ARQUIVO + 1]
    return None if dados is None else hashlib.sha256(dados).hexdigest()


def _limpo(texto: str) -> str:
    """O texto de uma linha só: o que não se imprime (inclusive U+2028, U+2029 e U+0085) vira
    espaço, e a barra invertida segue a escapada do ``.desktop``."""
    sem_controle = "".join(c if c.isprintable() else " " for c in texto)
    return _BRANCOS.sub(" ", sem_controle).strip().replace("\\", "\\\\")


def _termo_do_exec(termo: str) -> str:
    """Um termo do ``Exec``: nu quando só tem caractere seguro, senão entre aspas, com o escape
    das aspas, do crase, do cifrão e da barra e o ``%`` dobrado."""
    termo = termo.replace("%", "%%")
    if _SEM_ASPAS.fullmatch(termo):
        return termo
    cercado = (termo.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`")
               .replace("$", "\\$"))
    return '"' + cercado.replace("\\", "\\\\") + '"'


def _icone(bloco: censo.LancadorDaModificacao) -> str:
    """O ``Icon`` do atalho do próprio lançador (``lancador.atalhos`` do manifesto, pelo
    ``.desktop`` dele), ou o genérico."""
    for nome in bloco.atalhos:
        arquivo = nome if nome.endswith(".desktop") else nome + ".desktop"
        for pasta in jogos_locais.pastas_de_atalhos():
            texto = ""
            with contextlib.suppress(OSError):
                texto = (pasta / arquivo).read_text(encoding="utf-8", errors="replace")
            for linha in texto.split("\n"):
                chave, _, valor = linha.strip().partition("=")
                valor = valor.strip()
                if chave == "Icon" and valor and valor.isprintable():
                    return valor
    return ICONE_GENERICO


def _o_exec(bloco: censo.LancadorDaModificacao, jogo: censo.JogoDoLancador) -> str | None:
    """O ``Exec`` do jogo: o ``abrir`` com o primeiro termo no caminho absoluto, pela mesma régua
    do ``lancador.abrir`` da porta; ``None`` quando o comando não serve."""
    from hefesto_dualsense4unix.mods import porta

    argv = list(jogo.abrir)
    if not argv or argv[0] not in bloco.comandos or not porta.termos_do_abrir(argv[1:]):
        return None
    resolvido = ""
    with contextlib.suppress(ValueError, OSError):
        resolvido = porta.comando_fora_da_caixa(
            argv[0], porta.caminho_da_sessao(), porta.pastas_que_a_caixa_escreve())
    if not resolvido:
        return None
    return " ".join(_termo_do_exec(t) for t in [resolvido, *argv[1:]])


def texto_do_atalho(bloco: censo.LancadorDaModificacao, jogo: censo.JogoDoLancador,
                    icone: str | None = None) -> str | None:
    """O ``.desktop`` do jogo, ou ``None`` quando o jogo não se abre pelo atalho."""
    comando = _o_exec(bloco, jogo)
    nome = _limpo(jogo.nome)
    if comando is None or not nome:
        return None
    linhas = ["[Desktop Entry]", "Type=Application", "Version=1.0", f"Name={nome}",
              f"Exec={comando}", f"Icon={icone if icone is not None else _icone(bloco)}",
              "Terminal=false", "Categories=Game;",
              f"{jogos_locais.CAMPO_DO_ATALHO_DO_HEFESTO}={bloco.chave}"]
    if jogo.janela:
        linhas.append(f"StartupWMClass={jogo.janela}")
    return "\n".join(linhas) + "\n"


def _escrever_novo(alvo: Path, texto: str) -> bool:
    """Cria o atalho que não existe, sem seguir link; ``False`` se algo já ocupa o nome."""
    alvo.parent.mkdir(parents=True, exist_ok=True)
    try:
        descritor = os.open(str(alvo), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    except OSError:
        return False
    with os.fdopen(descritor, "wb") as arquivo:
        arquivo.write(texto.encode("utf-8"))
    return True


def _hash(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def manter(bloco: censo.LancadorDaModificacao, biblioteca: censo.BibliotecaDoLancador, *,
           lugares: Lugares | None = None, lar: Path | None = None) -> None:
    """Põe, atualiza e tira os atalhos de ``bloco`` para ficarem como a ``biblioteca`` diz.

    Extensão sem ``atalhos_dos_jogos`` não escreve nada. Leitura com ``estado`` diferente de
    ``LIDO`` não mexe em nada; leitura com linhas que não serviam põe e atualiza, mas não tira.
    """
    if not bloco.atalhos_dos_jogos or biblioteca.estado != censo.LIDO:
        return
    pasta = pasta_dos_atalhos(lar)
    icone = _icone(bloco)
    na_lista: dict[str, str | None] = {}
    for jogo in biblioteca.jogos:
        if jogo.instalado:
            na_lista[nome_do_arquivo(bloco.chave, jogo.chave)] = texto_do_atalho(
                bloco, jogo, icone)
    with _com_o_registro(_caminho_do_registro(lugares)) as registro:
        meus = registro.setdefault(bloco.chave, {})
        for arquivo, texto in na_lista.items():
            _mantem_um(pasta / arquivo, arquivo, texto, meus)
        if not biblioteca.erros:
            for arquivo in [a for a in meus if a not in na_lista]:
                _tira_um(pasta / arquivo, arquivo, meus)
        if not meus:
            registro.pop(bloco.chave, None)


def _mantem_um(alvo: Path, arquivo: str, texto: str | None,
               meus: dict[str, dict[str, str]]) -> None:
    registro = meus.get(arquivo)
    if registro is None:
        if texto is not None and _escrever_novo(alvo, texto):
            meus[arquivo] = {"sha256": _hash(texto), "estado": DELE}
        return
    if registro["estado"] != DELE:
        return
    if not os.path.lexists(alvo):
        registro["estado"] = APAGADO
        return
    if _sha(alvo) != registro["sha256"]:
        registro["estado"] = SOLTO
        return
    if texto is not None and _hash(texto) != registro["sha256"]:
        _gravar(alvo, texto.encode("utf-8"), 0o644)
        registro["sha256"] = _hash(texto)


def _tira_um(alvo: Path, arquivo: str, meus: dict[str, dict[str, str]]) -> None:
    registro = meus.pop(arquivo, None)
    if registro is None or registro["estado"] != DELE:
        return
    if _sha(alvo) == registro["sha256"]:
        with contextlib.suppress(OSError):
            alvo.unlink()


def tirar_da_extensao(mod_id: str, *, lugares: Lugares | None = None,
                      lar: Path | None = None) -> None:
    """Leva os atalhos que o Hefesto pôs para ``mod_id`` (o ``desligar`` e o ``remover``): os
    editados ficam, e o que a pessoa apagou ou nunca foi dele não se toca."""
    caminho = _caminho_do_registro(lugares)
    if not caminho.is_file():
        return
    pasta = pasta_dos_atalhos(lar)
    with _com_o_registro(caminho) as registro:
        meus = registro.pop(mod_id, {})
        for arquivo in list(meus):
            _tira_um(pasta / arquivo, arquivo, meus)


def _o_registro_das_extensoes_se_le(lg: Lugares) -> bool:
    """O registro das extensões (ou a cópia dele) se lê: só então se sabe quem saiu."""
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, ler_registro

    try:
        ler_registro(lg.registro)
    except (InstalacaoRecusadaError, OSError):
        return False
    return True


def soltar_as_que_sairam(com_o_campo: Iterable[str], *, lugares: Lugares | None = None,
                         lar: Path | None = None) -> None:
    """Leva os atalhos de toda extensão fora de ``com_o_campo`` (as ligadas que pedem os atalhos):
    a desligada por qualquer caminho (a atualização que espera o «sim», o preparo que falhou), a
    que saiu do registro e a que perdeu o ``atalhos_dos_jogos``. Com o registro das extensões
    ilegível, nada sai. Os editados ficam, como no :func:`tirar_da_extensao`."""
    from hefesto_dualsense4unix.mods.instalador import Lugares as _Lugares

    lg = lugares or _Lugares.do_xdg()
    caminho = _caminho_do_registro(lg)
    if not caminho.is_file() or not _o_registro_das_extensoes_se_le(lg):
        return
    ficam = set(com_o_campo)
    pasta = pasta_dos_atalhos(lar)
    with _com_o_registro(caminho) as registro:
        for mod_id in [m for m in registro if m not in ficam]:
            meus = registro.pop(mod_id)
            for arquivo in list(meus):
                _tira_um(pasta / arquivo, arquivo, meus)


def manter_da_extensao(mod_id: str, *, lugares: Lugares | None = None,
                       lar: Path | None = None, bwrap: str | bool | None = True) -> None:
    """Lê a biblioteca da extensão ligada ``mod_id`` e a entrega a :func:`manter` (o ``ligar``).

    Sem o campo ``atalhos_dos_jogos`` nem a leitura se faz.
    """
    for ext in censo.lancadores_das_extensoes(lugares):
        bloco = ext.bloco
        if bloco.chave == mod_id and bloco.atalhos_dos_jogos and bloco.leitor is not None:
            manter(bloco, censo.ler_por_processo(bloco.leitor, bwrap=bwrap),
                   lugares=lugares, lar=lar)
