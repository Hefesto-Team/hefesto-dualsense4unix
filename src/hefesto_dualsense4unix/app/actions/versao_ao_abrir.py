from __future__ import annotations

import atexit
import contextlib
import dataclasses
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.app.actions.atualizador import (
    CANAL_DEV,
    CANAL_PUBLICADO,
    ordem,
)

RAMO = "dev"
MARCA_DE_VOO = "hefesto-em-voo"
ANOTACAO_DO_INSTALL = "install-pendente"
ESCOLHAS_DO_INSTALL = "install-escolhas"
PULOS_DE_ROOT_DO_INSTALL = "install-pulou-root"
TETO_DO_GIT_S = 15.0
TETO_DO_INSTALL_S = 3600.0
FOLGA_DO_FIM_DO_INSTALL_S = 60.0
CURTO = 9
MODULO = "hefesto_dualsense4unix.app.actions.versao_ao_abrir"
PEDIDO_DO_INSTALL = "--install"
REGISTRO_DO_INSTALL = "install-ao-fechar.log"
TRAVA_DO_INSTALL = "install-ao-fechar.trava"
MARCA_DO_INSTALL = "install-em-curso"
PREFIXO_DO_MOTIVO = "motivo: "
JOGO_ABERTO = "jogo aberto"
TRABALHO_EM_VOO = "trabalho em voo"
INSTALL_EM_CURSO = "install em curso"
ESPERAS = (TRABALHO_EM_VOO, JOGO_ABERTO, INSTALL_EM_CURSO)
SEM_AUTORIZACAO = "sem autorização de administrador"
FORA_DO_AVANCO = "o ramo local tem o que o remoto não tem: fica como está"
SEM_ASSINATURA = "sem a assinatura do projeto"
LISTA_DE_QUEM_ASSINA = "assets/assinaturas/quem-assina"
RECUSA_DA_ASSINATURA = "versao-sem-assinatura"
INICIO_DA_ASSINATURA_SSH = "gpgsig -----BEGIN SSH SIGNATURE-----"
REPOSITORIO = re.compile(
    r"(?:^|[:/])hefesto-team/hefesto-dualsense4unix(?:\.git)?/?$", re.IGNORECASE)
PASTA_DO_SERVICO = "src/"
_PACOTE = f"{PASTA_DO_SERVICO}hefesto_dualsense4unix"
PEDEM_INSTALL = (
    "install.sh", "pyproject.toml", "constraints.txt",
    f"{_PACOTE}/broker/hidraw_broker.py",
    f"{_PACOTE}/integrations/anticheat_conhecido.json",
    f"{_PACOTE}/integrations/audio_ks_dualsense.py",
    f"{_PACOTE}/integrations/camadas_vulkan.py",
    f"{_PACOTE}/integrations/leitor_do_estado.py",
    f"{_PACOTE}/utils/arquivo_de_terceiro.py",
)
PASTAS_DO_INSTALL = ("assets/", "locale/", "packaging/", "scripts/")
ARQUIVO_DA_BAIXA = "versao-baixada.json"
ARQUIVO_DA_ANTERIOR = "versao-anterior.json"
REFS_DAS_PUBLICADAS = "refs/hefesto/publicadas"
TAG_PUBLICADA = re.compile(r"^v\d+(?:\.\d+)*$")
INICIO_DA_ASSINATURA_DA_TAG = "-----BEGIN SSH SIGNATURE-----"
OUTRA_ASSINATURA_DA_TAG = "-----BEGIN PGP SIGNATURE-----"
PECA_DO_HEFESTO = "hefesto"
(AVANCA, ATUAL, ESPERA, FORA_DO_RAMO, ARVORE_MUDADA, SEM_REMOTO, SEM_REDE, DIVERGIU,
 SEM_A_ASSINATURA, SEM_PUBLICADA) = (
    "avança", "atual", "espera", "fora-do-ramo", "árvore-mudada", "sem-remoto", "sem-rede",
    "divergiu", "sem-assinatura", "sem-publicada")
VEREDITO_DO_MOTIVO = {f"fora de {RAMO}": FORA_DO_RAMO, "árvore com mudança": ARVORE_MUDADA}
FRASES_DA_BAIXA = {
    FORA_DO_RAMO: f"O clone não está no ramo {RAMO}: volte para ele para a versão nova entrar",
    ARVORE_MUDADA: "O clone tem mudança sem commit: guarde ou desfaça para a versão nova entrar",
    SEM_REMOTO: "O clone não tem o remoto do projeto: acrescente-o para a versão nova chegar",
    SEM_A_ASSINATURA: f"A versão nova ficou de fora ({SEM_ASSINATURA}): confira o remoto do clone",
    DIVERGIU: f"O ramo {RAMO} do clone tem história que o do projeto não tem: fica como está",
}
PEDEM_COPIA = (f"{_PACOTE}/profiles/", f"{_PACOTE}/mods/")
PASTA_DAS_COPIAS = "copias-da-configuracao"
COPIAS_GUARDADAS = 3
PREPARO_DA_VOLTA = ".volta-da-configuracao"
TRAVAS_DA_CONFIGURACAO = (".lock", ".trava")


def _dizer(frase: str) -> None:
    with contextlib.suppress(ValueError, OSError):
        print(f"  versão: {frase}", flush=True)


def _encerrar(processo: subprocess.Popen[str]) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(processo.pid, signal.SIGKILL)
    processo.communicate()


def _git(raiz: Path, *args: str, com_teto: bool = True) -> str | None:
    from hefesto_dualsense4unix.mods.instalador import _ambiente_do_git

    processo = subprocess.Popen(
        ["git", "-c", "gc.auto=0", "-C", str(raiz), *args],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, env=_ambiente_do_git(), start_new_session=True,
    )
    try:
        saida, _ = processo.communicate(timeout=TETO_DO_GIT_S if com_teto else None)
    except subprocess.TimeoutExpired:
        _encerrar(processo)
        return None
    return saida.strip() if processo.returncode == 0 else None


def _jogo_aberto() -> bool:
    from hefesto_dualsense4unix.app.actions.troca_no_fim_do_jogo import _jogo_aberto as perguntar

    return perguntar()


def _arvores_vivas(raiz: Path) -> set[str] | None:
    saida = _git(raiz, "worktree", "list", "--porcelain")
    if saida is None:
        return None
    nomes: set[str] = set()
    caminho: Path | None = None
    for linha in [*saida.splitlines(), ""]:
        if linha.startswith("worktree "):
            caminho = Path(linha.removeprefix("worktree "))
        elif linha.startswith("branch ") and caminho is not None and caminho.is_dir():
            nomes.add(linha.removeprefix("branch refs/heads/").removeprefix("voo/"))
        elif not linha and caminho is not None:
            if caminho.is_dir():
                nomes.add(caminho.name)
            caminho = None
    return nomes


def _tirar_da_marca(marca: Path, mortas: set[str]) -> None:
    with contextlib.suppress(OSError, ValueError):
        linhas = marca.read_text(encoding="utf-8").splitlines()
        ficam = [linha for linha in linhas if linha.strip() not in mortas]
        if ficam == linhas:
            return
        temporaria = marca.with_name(f".{marca.name}.{os.getpid()}")
        temporaria.write_text("".join(f"{linha}\n" for linha in ficam), encoding="utf-8")
        temporaria.replace(marca)


def _ha_voo(raiz: Path, comum: Path) -> bool:
    marca = comum / MARCA_DE_VOO
    try:
        linhas = {linha.strip() for linha in marca.read_text(encoding="utf-8").splitlines()}
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True
    linhas.discard("")
    if not linhas:
        return False
    vivas = _arvores_vivas(raiz)
    if vivas is None:
        return True
    mortas = linhas - vivas
    if mortas:
        _tirar_da_marca(marca, mortas)
    return bool(linhas & vivas)


def por_que_nao(raiz: Path, jogo_aberto: Callable[[], bool] = _jogo_aberto) -> str:
    if not (raiz / ".git").exists():
        return "instalação sem clone"
    if _git(raiz, "symbolic-ref", "--short", "-q", "HEAD") != RAMO:
        return f"fora de {RAMO}"
    if _git(raiz, "--no-optional-locks", "status", "--porcelain", "--untracked-files=no") != "":
        return "árvore com mudança"
    comum = _git(raiz, "rev-parse", "--git-common-dir")
    if comum is None or _ha_voo(raiz, raiz / comum):
        return TRABALHO_EM_VOO
    if jogo_aberto():
        return JOGO_ABERTO
    return ""


def remoto_do_produto(raiz: Path) -> str | None:
    for linha in (_git(raiz, "remote", "-v") or "").splitlines():
        partes = linha.split()
        if len(partes) == 3 and partes[2] == "(fetch)" and REPOSITORIO.search(partes[1]):
            return partes[0]
    return None


def _e_avanco(raiz: Path, antes: str, alvo: str) -> bool:
    return _git(raiz, "merge-base", "--is-ancestor", antes, alvo) is not None


def _assinado_por_ssh(commit: str) -> bool:
    cabecalho = commit.split("\n\n", 1)[0].splitlines()
    return [linha for linha in cabecalho if linha.startswith("gpgsig")] == [
        INICIO_DA_ASSINATURA_SSH]


def _assinado_pela_lista(raiz: Path, commit: str, lista: str) -> bool:
    texto = _git(raiz, "cat-file", "commit", commit)
    if texto is None or not _assinado_por_ssh(texto):
        return False
    descritor, caminho = tempfile.mkstemp(prefix="hefesto-quem-assina-")
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
            arquivo.write(f"{lista}\n")
        return _git(
            raiz, "-c", "gpg.format=ssh", "-c", f"gpg.ssh.allowedSignersFile={caminho}",
            "-c", "gpg.minTrustLevel=fully", "verify-commit", commit) is not None
    finally:
        with contextlib.suppress(OSError):
            os.unlink(caminho)


def _a_lista(raiz: Path, commit: str) -> str | None:
    return _git(raiz, "show", f"{commit}:{LISTA_DE_QUEM_ASSINA}")


def _a_linhagem_aceita(raiz: Path, de: str, alvo: str, *, fixa: str | None = None) -> bool:
    lista = _a_lista(raiz, de)
    faixa = _git(raiz, "rev-list", "--first-parent", "--reverse", "--parents",
                 f"{de}..{alvo}") if lista else None
    if not faixa:
        return False
    for linha in faixa.splitlines():
        commit, pai = [*linha.split(), ""][:2]
        if pai != de or not lista or not _assinado_pela_lista(raiz, commit, lista):
            return False
        if fixa is not None and not _assinado_pela_lista(raiz, commit, fixa):
            return False
        de, lista = commit, _a_lista(raiz, commit)
    return True


def _a_reescrita_se_aceita(raiz: Path, topo: str, alvo: str) -> bool:
    comum = _git(raiz, "merge-base", topo, alvo)
    agora = _a_lista(raiz, topo)
    return bool(comum and agora and _a_linhagem_aceita(raiz, comum, topo)
                and _a_linhagem_aceita(raiz, comum, alvo, fixa=agora))


def sem_a_assinatura_da_casa(raiz: Path, alvo: str) -> bool:
    de = _git(raiz, "rev-parse", "HEAD")
    return not (de and (de == alvo or _a_linhagem_aceita(raiz, de, alvo)))


def _recusa_da_assinatura() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    return state_dir(ensure=True) / RECUSA_DA_ASSINATURA


def _recusar_sem_assinatura(alvo: str) -> None:
    _dizer(f"fica como está ({SEM_ASSINATURA})")
    with contextlib.suppress(OSError):
        _recusa_da_assinatura().write_text(f"{alvo}\n", encoding="utf-8")


def _esquecer_a_recusa() -> None:
    with contextlib.suppress(OSError):
        _recusa_da_assinatura().unlink(missing_ok=True)


def _registrar_a_baixa(topo: str, veredito: str, **resto: Any) -> None:
    with contextlib.suppress(OSError):
        arquivo = _estado_da_baixa()
        temporaria = arquivo.with_name(f".{arquivo.name}.{os.getpid()}")
        temporaria.write_text(
            json.dumps({"topo": topo, "veredito": veredito, "em": time.time(), **resto}),
            encoding="utf-8")
        temporaria.replace(arquivo)


def _estado_da_baixa() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    return state_dir(ensure=True) / ARQUIVO_DA_BAIXA


def ler_a_baixa() -> dict[str, Any]:
    with contextlib.suppress(OSError, ValueError):
        dado = json.loads(_estado_da_baixa().read_text(encoding="utf-8"))
        if isinstance(dado, dict):
            return dado
    return {}


def frase_da_baixa(baixa: dict[str, Any]) -> str:
    veredito = baixa.get("veredito")
    if veredito == DIVERGIU and baixa.get("oferta"):
        origem = baixa.get("origem") or f"origin/{RAMO}"
        guardado = f"{RAMO}-antes-{time.strftime('%Y%m%d')}"
        return (f"O {RAMO} do projeto foi reescrito: guarde o seu num ramo datado "
                f"(git branch {guardado}) e refaça pelo publicado (git reset --hard {origem})")
    return FRASES_DA_BAIXA.get(str(veredito), "")


def versao_do_pyproject(texto: str) -> str:
    achado = re.search(r'^version\s*=\s*"([^"]+)"', texto, re.MULTILINE)
    return achado.group(1) if achado else ""


def a_versao_de(raiz: Path, commit: str, base: str) -> str:
    nova = versao_do_pyproject(_git(raiz, "show", f"{commit}:pyproject.toml") or "")
    return nova if nova and nova != base else f"{base}+{commit[:7]}"


def _a_segurada() -> str:
    from hefesto_dualsense4unix.app.actions.atualizador import ler_a_escolha

    return ler_a_escolha().seguradas.get(PECA_DO_HEFESTO, "")


def o_canal() -> str:
    from hefesto_dualsense4unix.app.actions.atualizador import ler_a_escolha

    return ler_a_escolha().canal


def _tags_publicadas(raiz: Path) -> list[str]:
    saida = _git(raiz, "for-each-ref", "--format=%(refname:strip=3)", REFS_DAS_PUBLICADAS) or ""
    return sorted((n for n in saida.splitlines() if TAG_PUBLICADA.match(n)),
                  key=ordem, reverse=True)


def _tag_assinada_pela_lista(raiz: Path, nome: str, commit: str, lista: str) -> bool:
    ref = f"{REFS_DAS_PUBLICADAS}/{nome}"
    texto = _git(raiz, "cat-file", "tag", ref)
    if texto is None:
        return False
    cabecalho, _, mensagem = texto.partition("\n\n")
    linhas = cabecalho.splitlines()
    if linhas[:3] != [f"object {commit}", "type commit", f"tag {nome}"]:
        return False
    if mensagem.count(INICIO_DA_ASSINATURA_DA_TAG) != 1 or OUTRA_ASSINATURA_DA_TAG in mensagem:
        return False
    descritor, caminho = tempfile.mkstemp(prefix="hefesto-quem-assina-")
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
            arquivo.write(f"{lista}\n")
        return _git(
            raiz, "-c", "gpg.format=ssh", "-c", f"gpg.ssh.allowedSignersFile={caminho}",
            "-c", "gpg.minTrustLevel=fully", "verify-tag", ref) is not None
    finally:
        with contextlib.suppress(OSError):
            os.unlink(caminho)


def _a_publicada_se_aceita(raiz: Path, nome: str, commit: str) -> bool:
    lista = _a_lista(raiz, commit)
    return bool(lista and not sem_a_assinatura_da_casa(raiz, commit)
                and _tag_assinada_pela_lista(raiz, nome, commit, lista))


def _a_tag_da_casa(raiz: Path, nome: str, commit: str) -> bool:
    lista = _a_lista(raiz, commit)
    return bool(lista and _tag_assinada_pela_lista(raiz, nome, commit, lista))


def _baixar_a_publicada(raiz: Path, remoto: str, topo: str, segurada: str) -> str | None:
    origem = f"{remoto} (versões publicadas)"
    espelho = f"+refs/tags/v*:{REFS_DAS_PUBLICADAS}/v*"
    if _git(raiz, "fetch", "--quiet", "--no-tags", "--prune", remoto, espelho) is None:
        _dizer("fica como está (o remoto não respondeu)")
        _registrar_a_baixa(topo, SEM_REDE, origem=origem, canal=CANAL_PUBLICADO,
                           motivo="o remoto não respondeu")
        return None
    nomes = _tags_publicadas(raiz)
    if not nomes:
        _dizer("fica como está (o remoto não tem versão publicada)")
        _registrar_a_baixa(topo, SEM_PUBLICADA, origem=origem, canal=CANAL_PUBLICADO,
                           motivo="o remoto não tem versão publicada")
        return None
    instalada = versao_do_pyproject(_git(raiz, "show", f"{topo}:pyproject.toml") or "")
    recusada = divergiu = ""
    for nome in nomes:
        commit = _git(raiz, "rev-parse", "--verify", f"{REFS_DAS_PUBLICADAS}/{nome}^{{commit}}")
        if commit is None:
            continue
        if commit == topo or _e_avanco(raiz, commit, topo):
            if not _a_tag_da_casa(raiz, nome, commit):
                continue
            if recusada:
                break
            _esquecer_a_recusa()
            _dizer("já é a mais recente")
            _registrar_a_baixa(topo, ATUAL, commit=commit, origem=origem, canal=CANAL_PUBLICADO,
                               tag=nome)
            return None
        if not _e_avanco(raiz, topo, commit):
            if not divergiu and _a_tag_da_casa(raiz, nome, commit):
                divergiu = commit
            continue
        if segurada and segurada in (nome.removeprefix("v"), a_versao_de(raiz, commit, instalada)):
            _dizer(f"{nome} está segurada: fica como está")
            _registrar_a_baixa(topo, ATUAL, commit=commit, origem=origem, canal=CANAL_PUBLICADO,
                               tag=nome, segurada=True)
            return None
        if not _a_publicada_se_aceita(raiz, nome, commit):
            recusada = recusada or commit
            continue
        _dizer(f"{nome} ({commit[:CURTO]}) baixada: entra quando a janela fechar")
        _registrar_a_baixa(topo, AVANCA, commit=commit, origem=f"{remoto}/{nome}",
                           canal=CANAL_PUBLICADO, tag=nome)
        return commit
    if recusada:
        _recusar_sem_assinatura(recusada)
        _registrar_a_baixa(topo, SEM_A_ASSINATURA, commit=recusada, origem=origem,
                           canal=CANAL_PUBLICADO)
        return None
    if not divergiu:
        _esquecer_a_recusa()
        _dizer("já é a mais recente")
        _registrar_a_baixa(topo, ATUAL, origem=origem, canal=CANAL_PUBLICADO)
        return None
    _dizer(FORA_DO_AVANCO)
    _registrar_a_baixa(topo, DIVERGIU, commit=divergiu, origem=origem, canal=CANAL_PUBLICADO,
                       oferta=False)
    return None


def baixar(raiz: Path, *, jogo_aberto: Callable[[], bool] = _jogo_aberto,
           canal: str = CANAL_DEV, segurada: str | None = None) -> str | None:
    topo = _git(raiz, "rev-parse", "HEAD") or ""
    motivo = por_que_nao(raiz, jogo_aberto)
    if motivo:
        _dizer(f"fica como está ({motivo})")
        _registrar_a_baixa(topo, VEREDITO_DO_MOTIVO.get(motivo, ESPERA), motivo=motivo)
        return None
    remoto = remoto_do_produto(raiz)
    if remoto is None:
        _dizer("fica como está (sem o remoto do produto)")
        _registrar_a_baixa(topo, SEM_REMOTO)
        return None
    if canal != CANAL_DEV:
        return _baixar_a_publicada(
            raiz, remoto, topo, _a_segurada() if segurada is None else segurada)
    origem = f"{remoto}/{RAMO}"
    if _git(raiz, "fetch", "--quiet", "--no-tags", remoto, RAMO) is None:
        _dizer("fica como está (o remoto não respondeu)")
        _registrar_a_baixa(topo, SEM_REDE, origem=origem, motivo="o remoto não respondeu")
        return None
    alvo = _git(raiz, "rev-parse", "--verify", "FETCH_HEAD^{commit}")
    if alvo is not None and alvo == topo:
        _esquecer_a_recusa()
        _dizer("já é a mais recente")
        _registrar_a_baixa(topo, ATUAL, commit=alvo, origem=origem)
        return None
    if alvo is None or not topo or not _e_avanco(raiz, topo, alvo):
        _dizer(FORA_DO_AVANCO)
        if alvo is not None and _e_avanco(raiz, alvo, topo):
            _registrar_a_baixa(topo, ATUAL, commit=alvo, origem=origem)
            return None
        oferta = bool(alvo and topo and _a_reescrita_se_aceita(raiz, topo, alvo))
        _registrar_a_baixa(topo, DIVERGIU, commit=alvo or "", origem=origem, oferta=oferta)
        return None
    if sem_a_assinatura_da_casa(raiz, alvo):
        _recusar_sem_assinatura(alvo)
        _registrar_a_baixa(topo, SEM_A_ASSINATURA, commit=alvo, origem=origem)
        return None
    _dizer(f"{alvo[:CURTO]} baixada: entra quando a janela fechar")
    _registrar_a_baixa(topo, AVANCA, commit=alvo, origem=origem)
    return alvo


def o_que_a_faixa_pede(caminhos: Iterable[str]) -> str:
    nomes = list(caminhos)
    if any(n in PEDEM_INSTALL or n.startswith(PASTAS_DO_INSTALL) for n in nomes):
        return "install"
    return "serviço" if any(n.startswith(PASTA_DO_SERVICO) for n in nomes) else ""


def guardar_a_configuracao(antes: str) -> Path | None:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir, state_dir

    origem = config_dir()
    if not origem.is_dir():
        return None
    pasta = state_dir(ensure=True) / PASTA_DAS_COPIAS
    pasta.mkdir(mode=0o700, exist_ok=True)
    carimbo = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    destino = pasta / f"{carimbo}-{antes[:CURTO]}"
    try:
        shutil.copytree(origem, destino, symlinks=True,
                        ignore=shutil.ignore_patterns(PREPARO_DA_VOLTA))
    except OSError:
        shutil.rmtree(destino, ignore_errors=True)
        raise
    poupada = _a_copia_de(str(ler_a_anterior().get("antes") or ""))
    for velha in sorted(p for p in pasta.iterdir() if p.is_dir())[:-COPIAS_GUARDADAS]:
        if velha != poupada:
            shutil.rmtree(velha, ignore_errors=True)
    return destino


def _a_copia_de(commit: str) -> Path | None:
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    if not commit:
        return None
    return max((state_dir() / PASTA_DAS_COPIAS).glob(f"*-{commit[:CURTO]}"), default=None)


def _as_extensoes_que_mudaram_ficam(config: Path, antes: Path) -> None:
    from hefesto_dualsense4unix.mods.instalador import _gravar_firme, _linhas_de, _separar
    from hefesto_dualsense4unix.utils.xdg_paths import mods_da_pessoa_dir, mods_registro_path

    registro, da_pessoa = mods_registro_path().name, mods_da_pessoa_dir().name

    def _por_id(pasta: Path) -> dict[str, dict[str, Any]]:
        return {linha["id"]: linha for linha in _linhas_de(pasta / registro)
                if _separar([linha])[0]}

    try:
        agora = _por_id(config)
    except (OSError, ValueError):
        return
    velhas: dict[str, dict[str, Any]] = {}
    estranhas: list[Any] = []
    with contextlib.suppress(OSError, ValueError):
        velhas, estranhas = _por_id(antes), _separar(_linhas_de(antes / registro))[1]
    mudaram = {i for i in agora.keys() | velhas.keys() if i not in agora or i not in velhas
               or agora[i].get("instalada_em") != velhas[i].get("instalada_em")}
    if not mudaram:
        return
    for mod_id in mudaram:
        shutil.rmtree(antes / da_pessoa / mod_id, ignore_errors=True)
        if (config / da_pessoa / mod_id).is_dir():
            shutil.copytree(config / da_pessoa / mod_id, antes / da_pessoa / mod_id, symlinks=True)
    linhas = [linha if i in mudaram else velhas[i] for i, linha in agora.items()]
    _gravar_firme(antes / registro, json.dumps(
        {"forma": 1, "mods": [*linhas, *estranhas]}, ensure_ascii=False, indent=2).encode("utf-8"))


def _preparar_a_volta(copia: Path) -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir

    preparo = config_dir(ensure=True) / PREPARO_DA_VOLTA
    shutil.rmtree(preparo, ignore_errors=True)
    try:
        (preparo / "agora").mkdir(parents=True)
        shutil.copytree(copia, preparo / "antes", symlinks=True)
        _as_extensoes_que_mudaram_ficam(preparo.parent, preparo / "antes")
    except OSError:
        shutil.rmtree(preparo, ignore_errors=True)
        raise
    return preparo


def _repor_a_configuracao(preparo: Path) -> None:
    from hefesto_dualsense4unix.app.actions.atualizador import ARQUIVO_DA_ESCOLHA

    config, antes, agora = preparo.parent, preparo / "antes", preparo / "agora"
    nomes = {p.name for pasta in (config, antes) for p in pasta.iterdir()}
    feitas: list[tuple[Path, Path]] = []
    try:
        for nome in sorted(nomes - {PREPARO_DA_VOLTA, ARQUIVO_DA_ESCOLHA}):
            if nome.endswith(TRAVAS_DA_CONFIGURACAO):
                continue
            for de, para in ((config / nome, agora / nome), (antes / nome, config / nome)):
                if os.path.lexists(de):
                    de.rename(para)
                    feitas.append((de, para))
    except OSError:
        for de, para in reversed(feitas):
            with contextlib.suppress(OSError):
                para.rename(de)
        raise
    finally:
        shutil.rmtree(preparo, ignore_errors=True)


def _nota_do_install() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    return state_dir(ensure=True) / ANOTACAO_DO_INSTALL


def _linhas_da_nota() -> list[str] | None:
    with contextlib.suppress(OSError, ValueError):
        return _nota_do_install().read_text(encoding="utf-8").splitlines()
    return None


def _faixas_da_nota() -> list[str]:
    return [linha for linha in _linhas_da_nota() or [] if not linha.startswith(PREFIXO_DO_MOTIVO)]


def _gravar_a_nota(*linhas: str) -> None:
    with contextlib.suppress(OSError):
        _nota_do_install().write_text("".join(f"{linha}\n" for linha in linhas), encoding="utf-8")


def _anotar_o_install(antes: str, alvo: str) -> None:
    _gravar_a_nota(*_faixas_da_nota(), f"{antes[:CURTO]}..{alvo[:CURTO]}")


def _motivo_da_nota(linhas: Iterable[str]) -> str:
    return next((
        linha.removeprefix(PREFIXO_DO_MOTIVO) for linha in linhas
        if linha.startswith(PREFIXO_DO_MOTIVO)), "")


def pendencia_do_install() -> tuple[str, str] | None:
    from hefesto_dualsense4unix.utils.repo_files import como_atualizar_esta_instalacao

    motivo = _motivo_da_nota(_linhas_da_nota() or [])
    if not motivo:
        with contextlib.suppress(OSError):
            if _recusa_da_assinatura().exists():
                return ("[WARN]", f"A versão nova ficou de fora ({SEM_ASSINATURA}).")
        return None
    return ("[WARN]",
            f"A versão nova não terminou de entrar ({motivo}): "
            f"{como_atualizar_esta_instalacao()}.")


def _a_trava_do_install() -> int | None:
    from hefesto_dualsense4unix.utils.xdg_paths import runtime_dir

    with contextlib.suppress(OSError):
        fd = os.open(runtime_dir(ensure=True) / TRAVA_DO_INSTALL, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise
        return fd
    return None


def _install_de_fora() -> bool:
    from hefesto_dualsense4unix.utils.xdg_paths import runtime_dir

    with contextlib.suppress(OSError, ValueError):
        pid = int((runtime_dir() / MARCA_DO_INSTALL).read_text(encoding="utf-8"))
        return "install.sh" in Path(f"/proc/{pid}/cmdline").read_text(errors="replace")
    return False


def _install_em_curso() -> bool:
    if _install_de_fora():
        return True
    trava = _a_trava_do_install()
    if trava is None:
        return True
    os.close(trava)
    return False


def _encerrar_o_install(processo: subprocess.Popen[str]) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(processo.pid, signal.SIGTERM)
    with contextlib.suppress(subprocess.TimeoutExpired):
        processo.wait(timeout=FOLGA_DO_FIM_DO_INSTALL_S)
    _encerrar(processo)


def _pulos_de_root() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    return state_dir() / PULOS_DE_ROOT_DO_INSTALL


def _o_install_pulou_o_root() -> bool:
    with contextlib.suppress(OSError, ValueError):
        return bool(_pulos_de_root().read_text(encoding="utf-8").strip())
    return False


def _escolhas_do_install() -> list[str]:
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    with contextlib.suppress(OSError, ValueError):
        return (state_dir() / ESCOLHAS_DO_INSTALL).read_text(encoding="utf-8").split()
    return []


def _rodar_o_install(raiz: Path) -> str:
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ambiente_limpo
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    try:
        with (state_dir(ensure=True) / REGISTRO_DO_INSTALL).open("w", encoding="utf-8") as registro:
            processo = subprocess.Popen(
                [str(raiz / "install.sh"), *dict.fromkeys(("--yes", *_escolhas_do_install()))],
                stdin=subprocess.DEVNULL, stdout=registro, stderr=subprocess.STDOUT, text=True,
                cwd=raiz, env=ambiente_limpo(os.environ), start_new_session=True,
            )
            try:
                saiu = processo.wait(timeout=TETO_DO_INSTALL_S)
            except subprocess.TimeoutExpired:
                _encerrar_o_install(processo)
                return f"o install passou de {TETO_DO_INSTALL_S / 60:.0f} minutos"
    except OSError as erro:
        return f"o install não abriu: {erro.strerror or erro}"
    return "" if saiu == 0 else f"o install saiu com o código {saiu}"


def _instalar(raiz: Path, rodar: Callable[[Path], str]) -> None:
    faixas = _faixas_da_nota()
    with contextlib.suppress(OSError):
        _pulos_de_root().unlink(missing_ok=True)
    motivo = rodar(raiz)
    if not motivo and _o_install_pulou_o_root():
        motivo = SEM_AUTORIZACAO
    if not motivo:
        _dizer("o install terminou")
        return
    _dizer(f"o install ficou pendente ({motivo})")
    _gravar_a_nota(*faixas, f"{PREFIXO_DO_MOTIVO}{motivo}")


def _janela_aberta() -> bool:
    from hefesto_dualsense4unix.app.actions.recarga_do_install import janelas_abertas

    return bool(janelas_abertas())


def _por_que_nao_instalar(raiz: Path, jogo_aberto: Callable[[], bool]) -> str:
    from hefesto_dualsense4unix.utils.marca_do_parar import marca_do_parar

    motivo = por_que_nao(raiz, jogo_aberto)
    if motivo:
        return motivo
    if _install_de_fora():
        return INSTALL_EM_CURSO
    if marca_do_parar().exists():
        return "serviço parado de propósito"
    return "janela aberta" if _janela_aberta() else ""


def esperar_e_instalar(
    raiz: Path,
    *,
    jogo_aberto: Callable[[], bool] = _jogo_aberto,
    rodar: Callable[[Path], str] = _rodar_o_install,
    relogio: Callable[[], float] = time.monotonic,
    dormir: Callable[[float], None] = time.sleep,
    prazo_s: float | None = None,
) -> int:
    from hefesto_dualsense4unix.app.actions.troca_no_fim_do_jogo import (
        PASSO_DA_VIGIA_S,
        PRAZO_DA_VIGIA_S,
        EsperaSemJogo,
    )

    trava = _a_trava_do_install()
    if trava is None:
        return 0
    try:
        espera = EsperaSemJogo()
        inicio = relogio()
        while relogio() - inicio < (PRAZO_DA_VIGIA_S if prazo_s is None else prazo_s):
            if not _linhas_da_nota():
                return 0
            if espera.fechou_de_vez(jogo_aberto(), relogio()):
                motivo = _por_que_nao_instalar(raiz, jogo_aberto)
                if not motivo:
                    _instalar(raiz, rodar)
                    return 0
                if motivo != JOGO_ABERTO:
                    _dizer(f"o install fica para depois ({motivo})")
                    return 0
                espera.zerar()
            dormir(PASSO_DA_VIGIA_S)
        return 0
    finally:
        os.close(trava)


def _disparar_a_troca(itens: Sequence[str]) -> None:
    from hefesto_dualsense4unix.app.actions.troca_no_fim_do_jogo import disparar

    disparar(itens)


def _a_suite_esta_rodando() -> bool:
    from hefesto_dualsense4unix.integrations.fora_do_servico import _a_suite_esta_rodando as rodando

    return rodando()


def soltar_o_install(raiz: Path, *, abrir: Callable[..., Any] | None = None) -> None:
    from hefesto_dualsense4unix.integrations import fora_do_servico
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ambiente_limpo

    if abrir is None and _a_suite_esta_rodando():
        return
    contexto = fora_do_servico.contexto_atual()
    (abrir or fora_do_servico.abrir)(
        [sys.executable, "-m", MODULO, PEDIDO_DO_INSTALL, str(raiz)],
        env=ambiente_limpo(os.environ),
        aplicativo="install-ao-fechar",
        contexto=dataclasses.replace(
            contexto, herdaria=contexto.herdaria or "a janela está fechando"),
    )


def retomar_o_install(raiz: Path, *, instalar: Callable[[Path], Any] = soltar_o_install) -> bool:
    linhas = _linhas_da_nota()
    if not linhas or _motivo_da_nota(linhas) or por_que_nao(raiz, lambda: False):
        return False
    instalar(raiz)
    return True


def aplicar(
    raiz: Path,
    alvo: str,
    *,
    jogo_aberto: Callable[[], bool] = _jogo_aberto,
    disparar: Callable[[Sequence[str]], Any] = _disparar_a_troca,
    instalar: Callable[[Path], Any] = soltar_o_install,
) -> bool:
    from hefesto_dualsense4unix.utils.marca_do_parar import marca_do_parar

    motivo = por_que_nao(raiz, jogo_aberto) or (INSTALL_EM_CURSO if _install_em_curso() else "")
    if motivo:
        _dizer(f"a baixada fica para depois ({motivo})")
        return False
    antes = _git(raiz, "rev-parse", "HEAD")
    if antes is None or not _e_avanco(raiz, antes, alvo):
        _dizer(FORA_DO_AVANCO)
        return False
    if sem_a_assinatura_da_casa(raiz, alvo):
        _recusar_sem_assinatura(alvo)
        return False
    caminhos = _git(raiz, "diff", "--name-only", "--no-renames", antes, alvo)
    if caminhos is not None and any(n.startswith(PEDEM_COPIA) for n in caminhos.splitlines()):
        try:
            copia = guardar_a_configuracao(antes)
        except OSError as erro:
            _dizer(f"a baixada fica para depois (a cópia da configuração não coube: {erro})")
            return False
        if copia is not None:
            _guardada_no_registro(copia)
    avanco = None
    if caminhos is not None:
        avanco = _git(
            raiz, "merge", "--quiet", "--ff-only", "--no-overwrite-ignore", alvo, com_teto=False)
    if caminhos is None or avanco is None:
        _dizer("o avanço não coube: fica como está")
        return False
    _esquecer_a_recusa()
    _guardar_a_anterior(raiz, antes, alvo)
    pede = o_que_a_faixa_pede(caminhos.splitlines())
    if pede == "install":
        _anotar_o_install(antes, alvo)
        instalar(raiz)
        _dizer(f"{alvo[:CURTO]} entrou: o install roda fora da janela")
    elif pede == "serviço" and not marca_do_parar().exists():
        disparar(("daemon",))
        _dizer(f"{alvo[:CURTO]} entrou: o serviço reinicia")
    else:
        _dizer(f"{alvo[:CURTO]} entrou")
    return True


def _arquivo_da_anterior() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    return state_dir(ensure=True) / ARQUIVO_DA_ANTERIOR


def _guardar_a_anterior(raiz: Path, antes: str, alvo: str) -> None:
    if antes == alvo:
        return
    de = versao_do_pyproject(_git(raiz, "show", f"{antes}:pyproject.toml") or "")
    with contextlib.suppress(OSError):
        arquivo = _arquivo_da_anterior()
        temporaria = arquivo.with_name(f".{arquivo.name}.{os.getpid()}")
        temporaria.write_text(json.dumps({
            "antes": antes, "alvo": alvo, "de": de or antes[:CURTO],
            "para": a_versao_de(raiz, alvo, de), "em": time.time()}), encoding="utf-8")
        temporaria.replace(arquivo)


def ler_a_anterior() -> dict[str, Any]:
    with contextlib.suppress(OSError, ValueError):
        dado = json.loads(_arquivo_da_anterior().read_text(encoding="utf-8"))
        if isinstance(dado, dict):
            return dado
    return {}


def _esquecer_a_anterior() -> None:
    with contextlib.suppress(OSError):
        _arquivo_da_anterior().unlink(missing_ok=True)


def a_anterior_que_volta(raiz: Path) -> dict[str, Any] | None:
    registro = ler_a_anterior()
    antes, alvo = str(registro.get("antes") or ""), str(registro.get("alvo") or "")
    if not antes or not alvo or _git(raiz, "rev-parse", "HEAD") != alvo:
        return None
    return registro if _e_avanco(raiz, antes, alvo) else None


def voltar_a(
    raiz: Path,
    *,
    jogo_aberto: Callable[[], bool] = _jogo_aberto,
    disparar: Callable[[Sequence[str]], Any] = _disparar_a_troca,
    instalar: Callable[[Path], Any] = soltar_o_install,
) -> str:
    from hefesto_dualsense4unix.utils.marca_do_parar import marca_do_parar

    motivo = por_que_nao(raiz, jogo_aberto) or (INSTALL_EM_CURSO if _install_em_curso() else "")
    if motivo:
        raise ValueError(motivo)
    registro = a_anterior_que_volta(raiz)
    if registro is None:
        raise ValueError("sem versão anterior")
    antes, alvo = str(registro["antes"]), str(registro["alvo"])
    caminhos = _git(raiz, "diff", "--name-only", "--no-renames", antes, alvo)
    if caminhos is None:
        raise ValueError("o git não respondeu")
    preparo = None
    if any(n.startswith(PEDEM_COPIA) for n in caminhos.splitlines()):
        try:
            copia = guardar_a_configuracao(alvo)
            de_antes = _a_copia_de(antes)
            if de_antes is None:
                _a_configuracao_fica("a cópia de antes da atualização não existe")
            else:
                preparo = _preparar_a_volta(de_antes)
        except OSError as erro:
            raise ValueError(f"a cópia da configuração não coube: {erro}") from erro
        if copia is not None:
            _guardada_no_registro(copia)
    if _git(raiz, "reset", "--quiet", "--keep", antes, com_teto=False) is None:
        if preparo is not None:
            shutil.rmtree(preparo, ignore_errors=True)
        raise ValueError("a volta não coube: fica como está")
    if preparo is not None:
        try:
            _repor_a_configuracao(preparo)
        except OSError as erro:
            _a_configuracao_fica(str(erro))
    _esquecer_a_anterior()
    pede = o_que_a_faixa_pede(caminhos.splitlines())
    if pede == "install":
        _anotar_o_install(alvo, antes)
        instalar(raiz)
    elif pede == "serviço" and not marca_do_parar().exists():
        disparar(("daemon",))
    _dizer(f"voltou a {antes[:CURTO]}")
    return pede


def _atualizacao_automatica() -> bool:
    from hefesto_dualsense4unix.app.actions.atualizador import ler_a_escolha

    return ler_a_escolha().sozinho


def _guardada_no_registro(copia: Path) -> None:
    from hefesto_dualsense4unix.app.actions.atualizador import _anotar

    _anotar(f"configuração guardada em {copia}")
    _dizer(f"a configuração ficou guardada em {copia}")


def _a_configuracao_fica(motivo: str) -> None:
    from hefesto_dualsense4unix.app.actions.atualizador import _anotar

    _anotar(f"a configuração fica como está ({motivo})")
    _dizer(f"a configuração fica como está ({motivo})")


def baixar_ao_abrir(raiz: Path) -> threading.Thread | None:
    if not (raiz / ".git").exists() or _a_suite_esta_rodando():
        return None
    baixada: list[str] = []

    def _baixar() -> None:
        try:
            alvo = baixar(raiz, canal=o_canal())
        except Exception as erro:
            _dizer(f"fica como está ({erro})")
            return
        if alvo:
            baixada.append(alvo)

    def _aplicar() -> None:
        try:
            if baixada and not _atualizacao_automatica():
                _dizer(f"{baixada[0][:CURTO]} baixada: espera o «Atualizar tudo» em Atualizações")
                retomar_o_install(raiz)
            elif not (baixada and aplicar(raiz, baixada[0])):
                retomar_o_install(raiz)
        except Exception as erro:
            _dizer(f"o fecho parou no meio ({erro})")

    atexit.register(_aplicar)
    fio = threading.Thread(target=_baixar, name="versao-ao-abrir", daemon=True)
    fio.start()
    return fio


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 2 and args[0] == PEDIDO_DO_INSTALL:
        return esperar_e_instalar(Path(args[1]))
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
