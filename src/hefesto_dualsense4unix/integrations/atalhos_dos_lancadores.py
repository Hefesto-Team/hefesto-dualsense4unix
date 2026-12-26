from __future__ import annotations

import contextlib
import fcntl
import glob
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.mods.instalador import Lugares

logger = get_logger(__name__)

NOME_DO_REGISTRO = "atalhos-dos-lancadores.json"

ICONE_GENERICO = "applications-games"

DELE = "dele"
SOLTO = "solto"
APAGADO = "apagado"

_TETO_DO_ARQUIVO = 1 << 20

_SEM_ASPAS = re.compile(r"[A-Za-z0-9_.+,/:@=-]+")

_BRANCOS = re.compile(r"\s+")

TAMANHO_DO_MOTIVO = 160

_MOTIVOS_DITOS: dict[str, set[tuple[str, str]]] = {}


def nome_do_arquivo(mod_id: str, chave: str) -> str:
    return f"hefesto-{mod_id}-{chave}.desktop"


def pasta_dos_atalhos(lar: Path | None = None) -> Path:
    return censo._onde(lar).dados / "applications"


def _caminho_do_registro(lugares: Lugares | None) -> Path:
    from hefesto_dualsense4unix.mods.instalador import Lugares as _Lugares

    return (lugares or _Lugares.do_xdg()).registro.with_name(NOME_DO_REGISTRO)


@contextlib.contextmanager
def _com_o_registro(caminho: Path) -> Iterator[dict[str, dict[str, dict[str, str]]]]:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    trava = os.open(str(caminho.with_name(caminho.name + ".trava")),
                    os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(trava, fcntl.LOCK_EX)
        dado = _ler_o_registro(caminho)
        antes = json.dumps(dado, sort_keys=True)
        yield dado
        if json.dumps(dado, sort_keys=True) != antes:
            corpo = json.dumps({"extensoes": dado}, sort_keys=True, indent=1)
            _gravar(caminho, corpo.encode("utf-8"), 0o600)
    finally:
        os.close(trava)


def _ler_o_registro(caminho: Path) -> dict[str, dict[str, dict[str, str]]]:
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    extensoes = bruto.get("extensoes") if isinstance(bruto, dict) else None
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
    dados: bytes | None = None
    with contextlib.suppress(OSError):
        if not alvo.is_symlink() and alvo.is_file():
            dados = alvo.read_bytes()[:_TETO_DO_ARQUIVO + 1]
    return None if dados is None else hashlib.sha256(dados).hexdigest()


def texto_de_uma_linha(texto: str, teto: int = 0) -> str:
    limpo = _BRANCOS.sub(" ", "".join(c if c.isprintable() else " " for c in texto)).strip()
    return limpo if not teto or len(limpo) <= teto else limpo[:teto - 1] + "…"


def _limpo(texto: str) -> str:
    return texto_de_uma_linha(texto).replace("\\", "\\\\")


def _termo_do_exec(termo: str) -> str:
    termo = termo.replace("%", "%%")
    if _SEM_ASPAS.fullmatch(termo):
        return termo
    cercado = (termo.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`")
               .replace("$", "\\$"))
    return '"' + cercado.replace("\\", "\\\\") + '"'


def _icone(bloco: censo.LancadorDaModificacao) -> str:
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


def pastas_da_rom(bloco: censo.LancadorDaModificacao, lar: Path | None = None) -> list[str]:
    pastas = list(censo.pastas_da_ultima_leitura(bloco.chave))
    casa = censo._onde(lar).lar
    for fonte in bloco.leitor.fontes if bloco.leitor is not None else ():
        relativa = censo._fonte_na_home(fonte, casa)
        partes: list[str] = []
        for parte in Path(relativa).parts if relativa else ():
            if any(c in parte for c in "*?["):
                break
            partes.append(parte)
        if partes:
            pastas.append(str(casa.joinpath(*partes)))
    return pastas


def _o_exec_ou_o_motivo(bloco: censo.LancadorDaModificacao, jogo: censo.JogoDoLancador,
                        lar: Path | None = None) -> tuple[str | None, str]:
    from hefesto_dualsense4unix.mods import porta

    argv = list(jogo.abrir)
    if not argv:
        return None, "o leitor não entrega o abrir do jogo"
    if argv[0] not in bloco.comandos:
        return None, f"o comando {argv[0]!r} não está em lancador.comandos"
    rom = str(jogo.caminho) if jogo.caminho is not None else ""
    dos_processos = censo.pastas_que_os_processos_escrevem(lar=censo._onde(lar).lar)
    termos: list[str] = []
    for termo in argv[1:]:
        if rom and termo == rom:
            termo, motivo = porta.rom_conferida(
                rom, pastas_da_rom(bloco, lar),
                [*(glob.escape(str(p)) for p in dos_processos),
                 *escritas_das_extensoes(bloco, lar)],
                censo._onde(lar).lar)
        else:
            motivo = porta.motivo_do_termo(termo) or ""
        if motivo:
            return None, motivo
        termos.append(termo)
    resolvido = ""
    with contextlib.suppress(ValueError, OSError):
        resolvido = porta.comando_fora_da_caixa(
            argv[0], porta.caminho_da_sessao(),
            (*porta.pastas_que_a_caixa_escreve(), *dos_processos))
    if not resolvido:
        return None, f"o comando {argv[0]!r} não é um lançador conhecido fora da caixa"
    linha = [resolvido, *termos]
    return " ".join(_termo_do_exec(t) for t in linha_do_atalho(
        bloco.chave, jogo.chave, linha, censo._onde(lar).lar)), ""


def linha_pelo_hefesto_launch(argv: Sequence[str], casa: Path | None = None) -> list[str]:
    from hefesto_dualsense4unix.integrations.steam_launch_options import WRAPPER_HOME_RELPATH

    hefesto_launch = (casa or Path.home()) / WRAPPER_HOME_RELPATH
    return [str(hefesto_launch), *argv] if os.access(hefesto_launch, os.X_OK) else list(argv)


def linha_do_atalho(mod_id: str, chave: str, argv: Sequence[str],
                    casa: Path | None = None) -> list[str]:
    from hefesto_dualsense4unix.daemon.launch_env import VARIAVEL_DO_JOGO, jogo_de_fora

    linha = linha_pelo_hefesto_launch(argv, casa)
    jogo = jogo_de_fora(mod_id, chave) if len(linha) > len(argv) and chave else None
    return ["env", f"{VARIAVEL_DO_JOGO}={jogo}", *linha] if jogo else linha


def escritas_das_extensoes(bloco: censo.LancadorDaModificacao,
                           lar: Path | None = None) -> list[str]:
    casa = censo._onde(lar).lar
    blocos = [bloco, *(ext.bloco for ext in censo.lancadores_das_extensoes())]
    escritas: list[str] = []
    for um in blocos:
        for processo in (um.fixador, um.configurador, um.aplicador):
            for fonte in processo.fontes if processo is not None else ():
                relativa = censo._fonte_na_home(fonte, casa)
                if relativa:
                    escritas.append(str(casa / relativa))
    return list(dict.fromkeys(escritas))


def _o_exec(bloco: censo.LancadorDaModificacao, jogo: censo.JogoDoLancador,
            lar: Path | None = None, ditos_agora: set[tuple[str, str]] | None = None) -> str | None:
    comando, motivo = _o_exec_ou_o_motivo(bloco, jogo, lar)
    if comando is not None:
        return comando
    dito = (jogo.chave, texto_de_uma_linha(motivo, TAMANHO_DO_MOTIVO))
    ditos = _MOTIVOS_DITOS.setdefault(bloco.chave, set())
    if dito not in ditos:
        if len(ditos) >= censo.JOGOS_MAXIMOS_DO_LEITOR:
            ditos.clear()
        ditos.add(dito)
        logger.info("atalho_do_jogo_sem_atalho", mod=bloco.chave, chave=dito[0], motivo=dito[1])
    if ditos_agora is not None:
        ditos_agora.add(dito)
    return None


def os_sem_atalho(bloco: censo.LancadorDaModificacao, biblioteca: censo.BibliotecaDoLancador,
                  lar: Path | None = None) -> list[tuple[str, str]]:
    fora: list[tuple[str, str]] = []
    for jogo in biblioteca.jogos:
        if not jogo.instalado:
            continue
        comando, motivo = _o_exec_ou_o_motivo(bloco, jogo, lar)
        if comando is None:
            fora.append((jogo.nome, motivo))
        elif not _limpo(jogo.nome):
            fora.append((jogo.nome, "o nome do jogo fica vazio numa linha"))
    return fora


def texto_do_atalho(bloco: censo.LancadorDaModificacao, jogo: censo.JogoDoLancador,
                    icone: str | None = None, lar: Path | None = None,
                    ditos_agora: set[tuple[str, str]] | None = None) -> str | None:
    comando = _o_exec(bloco, jogo, lar, ditos_agora)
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
    if not bloco.atalhos_dos_jogos or biblioteca.estado != censo.LIDO:
        return
    pasta = pasta_dos_atalhos(lar)
    icone = _icone(bloco)
    na_lista: dict[str, str | None] = {}
    ditos_agora: set[tuple[str, str]] = set()
    for jogo in biblioteca.jogos:
        if jogo.instalado:
            na_lista[nome_do_arquivo(bloco.chave, jogo.chave)] = texto_do_atalho(
                bloco, jogo, icone, lar, ditos_agora)
    _MOTIVOS_DITOS[bloco.chave] = ditos_agora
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
    caminho = _caminho_do_registro(lugares)
    if not caminho.is_file():
        return
    pasta = pasta_dos_atalhos(lar)
    with _com_o_registro(caminho) as registro:
        meus = registro.pop(mod_id, {})
        for arquivo in list(meus):
            _tira_um(pasta / arquivo, arquivo, meus)


def _o_registro_das_extensoes_se_le(lg: Lugares) -> bool:
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, ler_registro

    try:
        ler_registro(lg.registro)
    except (InstalacaoRecusadaError, OSError):
        return False
    return True


def soltar_as_que_sairam(com_o_campo: Iterable[str], *, lugares: Lugares | None = None,
                         lar: Path | None = None) -> None:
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
    for ext in censo.lancadores_das_extensoes(lugares):
        bloco = ext.bloco
        if bloco.chave == mod_id and bloco.atalhos_dos_jogos and bloco.leitor is not None:
            manter(bloco, censo.ler_por_processo(bloco.leitor, bwrap=bwrap),
                   lugares=lugares, lar=lar)
