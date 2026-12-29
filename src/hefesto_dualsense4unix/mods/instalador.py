from __future__ import annotations

import contextlib
import copy
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, NamedTuple, TypeVar, get_args
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, ValidationError

from hefesto_dualsense4unix.mods import API_DAS_MODIFICACOES, meu_css
from hefesto_dualsense4unix.mods.leitura_da_caixa import (
    abrir_sem_seguir,
    ler_ou_vazio,
)
from hefesto_dualsense4unix.mods.manifesto import (
    NOME_DO_MANIFESTO,
    PREFIXO_DA_FONTE,
    PREFIXO_DA_PASTA_DO_PROCESSO,
    PREFIXO_DA_PORTA_DA_CASA,
    PREFIXO_DA_PORTA_PARA_A_CASA,
    PREFIXO_DO_APARELHO,
    PREFIXO_DO_APLICADOR,
    PREFIXO_DO_COMANDO,
    PREFIXO_DO_FIXADOR,
    PREFIXO_DOS_ATALHOS,
    Manifesto,
    ManifestoRecusadoError,
    aceitos_do_sim,
    alcances_do_sim,
    aparelhos_do_sim,
    ler_manifesto,
    o_que_a_permissao_deixa,
    pedidos_do_sim,
    permissoes_novas,
    versao_do_hefesto,
)
from hefesto_dualsense4unix.utils import xdg_paths
from hefesto_dualsense4unix.utils.escrita_inteira import dizer_se_grava_no_laco
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.maquina import _CHAVE_DE_LANCADOR
from hefesto_dualsense4unix.utils.processos import pid_vivo
from hefesto_dualsense4unix.utils.repo_files import NOME_NO_SHARE

logger = get_logger(__name__)

Origem = Literal["oficial", "comunidade", "local"]

LISTA_DE_QUEM_ASSINA = "assets/assinaturas/quem-assina"


PACOTE = Path(__file__).resolve().parents[1]

SHARE_DO_SISTEMA: tuple[Path, ...] = tuple(
    Path(raiz) / "share" / NOME_NO_SHARE for raiz in ("/usr", "/usr/local", "/app"))

_PASTAS_DO_PIP = frozenset({"site-packages", "dist-packages"})


def bases_do_pacote(pacote: Path = PACOTE) -> tuple[Path, ...]:
    casa = pacote.parent
    proprias = ([casa.parent] if casa.name == "src" else
                [pacote.parents[3] / "share" / NOME_NO_SHARE] if casa.name in _PASTAS_DO_PIP
                else [])
    return (*proprias, *SHARE_DO_SISTEMA)


def chaves_da_lista(relativo: str = LISTA_DE_QUEM_ASSINA,
                    pacote: Path = PACOTE) -> tuple[str, ...]:
    bases = bases_do_pacote(pacote)
    caminho = next((b / relativo for b in bases if (b / relativo).is_file()), None)
    texto = ""
    if caminho is not None:
        with contextlib.suppress(OSError):
            texto = caminho.read_text(encoding="utf-8")
    chaves = tuple(x.strip() for x in texto.splitlines()
                   if x.strip() and not x.lstrip().startswith("#"))
    if not chaves:
        logger.warning("instalador_sem_a_lista_de_quem_assina", lida=str(caminho or ""),
                       procurada_em=[str(b) for b in bases])
    return chaves


CHAVES_OFICIAIS: tuple[str, ...] = chaves_da_lista()

PRAZO_PARA_PARAR_S = 5.0
PRAZO_DA_VEZ_DO_CODIGO_S = 10.0

CADENCIA_DA_ESPERA_S = 0.05

SINAIS_DO_FIM: tuple[tuple[signal.Signals, float], ...] = (
    (signal.SIGTERM, 2.0),
    (signal.SIGKILL, 1.0),
)

_PRAZO_DO_GIT_S = 300.0

_PRAZO_DO_LS_REMOTE_S = 60.0

INTERVALO_DA_ATUALIZACAO_S = 6 * 3600.0
GESTO_DE_TROCAR_O_ENDERECO = "o comando `mod instalar --trocar-endereco`"

_ESTADOS_VIVOS = frozenset({"ligando", "rodando", "voltando", "sem_resposta"})

PRAZO_DO_PREPARO_S = 600.0

DIARIO_DO_PREPARO = "preparo.log"
DIARIO_DO_DESFAZER = "desfazer.log"
TETO_DO_DIARIO_DO_PREPARO_BYTES = 256 * 1024

DIARIO_DOS_GESTOS = "gestos-das-extensoes.log"
TETO_DO_DIARIO_DOS_GESTOS_BYTES = 64 * 1024

PASTA_DOS_DIARIOS = ".diarios"

MARCA_DA_MUDANCA_DA_PESSOA = ".veio-dos-dados"

_DA_SESSAO_NO_PREPARO = (
    "PATH", "LANG", "HOME", "USER", "LOGNAME",
    "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR",
    "http_proxy", "https_proxy", "no_proxy", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
)


class InstalacaoRecusadaError(Exception):
    def __init__(self, frase: str) -> None:
        super().__init__(frase)
        self.frase = frase


class SemRespostaDoGitError(InstalacaoRecusadaError):
    def __init__(self, frase: str, motivo: str) -> None:
        super().__init__(frase)
        self.motivo = motivo


class VersaoRecusadaError(InstalacaoRecusadaError):
    def __init__(self, frase: str, commit: str, versao: str = "", pedido: str = "") -> None:
        super().__init__(frase)
        self.commit = commit
        self.versao = versao
        self.pedido = pedido

    @property
    def motivo_da_linha(self) -> str:
        if self.pedido and self.versao:
            return f"A {self.versao} {self.pedido}."
        return self.frase


class AvisoParaVerError(InstalacaoRecusadaError):
    def __init__(self, nome: str, aviso: str) -> None:
        super().__init__(f"«{nome}» avisa: {aviso}")
        self.aviso = aviso


def tirar_da_caixa(alvo: Path) -> None:
    try:
        alvo.unlink(missing_ok=True)
    except IsADirectoryError:
        fora = tempfile.mkdtemp(prefix=".plantado-", dir=alvo.parent)
        try:
            os.rename(alvo, fora)
        finally:
            shutil.rmtree(fora, ignore_errors=True)


def gravar_na_caixa(destino: Path, dados: bytes, frase: str) -> None:
    dizer_se_grava_no_laco(destino.name)
    try:
        destino.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, nome = tempfile.mkstemp(prefix=".gravando-", dir=destino.parent)
        try:
            with os.fdopen(fd, "wb") as arquivo:
                arquivo.write(dados)
            try:
                os.replace(nome, destino)
            except IsADirectoryError:
                tirar_da_caixa(destino)
                os.replace(nome, destino)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(nome)
            raise
    except OSError as exc:
        raise InstalacaoRecusadaError(f"{frase}: {exc.strerror or exc}.") from exc


def aviso_por_ver(entrada: Entrada, manifesto: Manifesto) -> str:
    return manifesto.aviso if manifesto.aviso and manifesto.aviso != entrada.aviso_aceito else ""


def o_que_a_atualizacao_espera(entrada: Entrada, manifesto: Manifesto) -> list[str]:
    if entrada.ligada or not entrada.espera_o_sim:
        return []
    novas = permissoes_novas(aceitos_de(entrada), pedidos_do_sim(manifesto))
    return [x for x in (aviso_por_ver(entrada, manifesto),) if x] + [
        o_que_a_permissao_deixa(x, manifesto) for x in novas]


@dataclass(frozen=True)
class Lugares:
    codigo: Path
    dados: Path
    registro: Path
    estado: Path

    @classmethod
    def do_xdg(cls) -> Lugares:
        return cls(
            codigo=xdg_paths.mods_codigo_dir(),
            dados=xdg_paths.mods_dados_dir(),
            registro=xdg_paths.mods_registro_path(),
            estado=xdg_paths.mods_estado_path(),
        )

    @property
    def da_pessoa(self) -> Path:
        return self.registro.with_name(xdg_paths.mods_da_pessoa_dir().name)

    @property
    def diario_dos_gestos(self) -> Path:
        return self.dados.parent / DIARIO_DOS_GESTOS

    def pasta_do_diario(self, mod_id: str) -> Path:
        return self.dados / PASTA_DOS_DIARIOS / mod_id


class Aceite(BaseModel):
    model_config = ConfigDict(extra="ignore")

    origem: Origem | None = None
    endereco: str | None = None
    ref: str | None = None
    permissoes_aceitas: list[str] = []
    aparelhos_aceitos: list[str] | None = None
    alcances_aceitos: list[str] | None = None
    aviso_aceito: str = ""
    preparo_aceito: list[str] = []
    desfazer_aceito: list[str] = []


class Entrada(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    nome: str
    versao: str
    origem: Origem
    endereco: str
    ref: str | None = None
    commit: str = ""
    permissoes_aceitas: list[str] = []
    aparelhos_aceitos: list[str] | None = None
    alcances_aceitos: list[str] | None = None
    ligada: bool = False
    instalada_em: str = ""
    ligada_em: str = ""
    atualiza_sozinha: bool = True
    intervalo_da_atualizacao_s: float = INTERVALO_DA_ATUALIZACAO_S
    versao_esperando: str = ""
    commit_esperando: str = ""
    motivo_da_espera: str = ""
    hefesto_da_recusa: str = ""
    aviso_aceito: str = ""
    preparo_aceito: list[str] = []
    desfazer_aceito: list[str] = []
    preparada_em: str = ""
    motivo_do_preparo: str = ""
    preparo_das_opcoes: str = ""
    preparo_das_fontes: str = ""
    em_troca: str = ""
    sem_caixa: bool = False
    ja_teve_processo: bool = False
    espera_o_sim: bool = False
    versao_anterior: str = ""
    commit_anterior: str = ""
    aceite_anterior: Aceite | None = None
    em_prova: bool = False


@dataclass(frozen=True)
class Resultado:
    entrada: Entrada
    manifesto: Manifesto
    permissoes_novas: list[str]
    trocou: bool = True
    substituidas: list[str] = field(default_factory=list)


def _conferir_id(mod_id: str) -> str:
    if not _CHAVE_DE_LANCADOR.match(mod_id or ""):
        raise InstalacaoRecusadaError(f"«{mod_id}» não é um id de modificação.")
    return mod_id


def aceitos_de(entrada: Entrada) -> list[str]:
    return aceitos_do_sim(entrada.permissoes_aceitas, entrada.aparelhos_aceitos,
                          entrada.alcances_aceitos)


def migrar_os_aparelhos(lg: Lugares, registro: dict[str, Entrada]) -> list[str]:
    migradas: list[str] = []
    for mod_id, entrada in registro.items():
        if entrada.aparelhos_aceitos is not None:
            continue
        aceitos: list[str] = []
        if "aparelhos" in entrada.permissoes_aceitas:
            with contextlib.suppress(ManifestoRecusadoError):
                aceitos = aparelhos_do_sim(ler_manifesto(lg.codigo / mod_id, exigir_api=False))
        entrada.aparelhos_aceitos = aceitos
        migradas.append(mod_id)
    return migradas


def migrar_os_alcances(lg: Lugares, registro: dict[str, Entrada]) -> list[str]:
    migradas: list[str] = []
    for mod_id, entrada in registro.items():
        if entrada.alcances_aceitos is not None:
            continue
        aceitos: list[str] = []
        with contextlib.suppress(ManifestoRecusadoError):
            aceitos = alcances_do_sim(ler_manifesto(lg.codigo / mod_id, exigir_api=False))
        entrada.alcances_aceitos = aceitos
        migradas.append(mod_id)
    return migradas


def pasta_da_pessoa(mod_id: str, lugares: Lugares) -> Path:
    migrar_o_que_e_da_pessoa(lugares)
    return lugares.da_pessoa / mod_id


def migrar_o_que_e_da_pessoa(lg: Lugares) -> list[str]:
    marca = lg.da_pessoa / MARCA_DA_MUDANCA_DA_PESSOA
    if os.path.lexists(marca):
        return []
    try:
        registro = ler_registro(lg.registro)
    except InstalacaoRecusadaError:
        return []
    mudaram = [mod_id for mod_id, entrada in registro.items()
               if _mudar_o_que_e_da_pessoa(lg, mod_id, entrada)]
    try:
        lg.da_pessoa.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(marca, "ab", opener=abrir_sem_seguir):
            pass
    except OSError as exc:
        logger.warning("mods_mudanca_da_pessoa_sem_marca", err=str(exc))
    return mudaram


def _escreveu_nos_dados(lg: Lugares, mod_id: str, manifesto: Manifesto,
                        entrada: Entrada) -> bool:
    if manifesto.processo is not None or manifesto.preparar is not None \
            or entrada.preparo_aceito or entrada.ja_teve_processo:
        return True
    guarda = _guarda_do_codigo(lg.codigo / mod_id)
    if not os.path.lexists(guarda):
        return False
    try:
        anterior = ler_manifesto(guarda, exigir_api=False)
    except ManifestoRecusadoError:
        return True
    return anterior.processo is not None or anterior.preparar is not None


def _mudar_o_que_e_da_pessoa(lg: Lugares, mod_id: str, entrada: Entrada) -> bool:
    from hefesto_dualsense4unix.mods import importados, opcoes

    origem, destino = lg.dados / mod_id, lg.da_pessoa / mod_id
    if os.path.lexists(destino) or origem.is_symlink() or not origem.is_dir():
        return False
    try:
        manifesto = ler_manifesto(lg.codigo / mod_id, exigir_api=False)
    except ManifestoRecusadoError:
        return False
    da_caixa = _escreveu_nos_dados(lg, mod_id, manifesto, entrada)
    arquivos: dict[str, bytes] = {}
    try:
        guardados = json.loads(ler_ou_vazio(origem / opcoes.NOME_DO_ARQUIVO,
                                            opcoes.TETO_DO_ARQUIVO).decode("utf-8") or "{}")
    except (ValueError, RecursionError):
        guardados = {}
    if isinstance(guardados, dict) and guardados:
        if da_caixa:
            for opcao in manifesto.opcoes:
                if opcao.tipo in ("css", "importar"):
                    guardados.pop(opcao.id, None)
        dados = opcoes._texto_que_se_le(guardados)
        if dados is not None:
            arquivos[opcoes.NOME_DO_ARQUIVO] = dados
    if not da_caixa:
        nomes = [(meu_css.NOME_DO_ARQUIVO, meu_css.TAMANHO_MAXIMO)] + [
            (f"{o.id}{importados.SUFIXO}", importados.TAMANHO_POR_FORMATO.get(
                str(o.formato), importados.TAMANHO_DA_LOGO))
            for o in manifesto.opcoes if o.tipo == "importar"]
        for nome, teto in nomes:
            if corpo := ler_ou_vazio(origem / nome, teto):
                arquivos[nome] = corpo
    try:
        destino.mkdir(mode=0o700, parents=True, exist_ok=True)
        for nome, corpo in arquivos.items():
            gravar_na_caixa(destino / nome, corpo, "O que é da pessoa não mudou de pasta")
    except (OSError, InstalacaoRecusadaError) as exc:
        logger.warning("mods_mudanca_da_pessoa_falhou", mod=mod_id, err=str(exc))
        shutil.rmtree(destino, ignore_errors=True)
        return False
    return True


SUFIXO_DA_TRAVA = ".trava"
SUFIXO_DA_COPIA = ".antes"
DeQueAVez = Literal["codigo", "opcoes"]

_T = TypeVar("_T")
_NA_TRAVA = threading.local()


def _copia_do_registro(caminho: Path) -> Path:
    return caminho.with_name(caminho.name + SUFIXO_DA_COPIA)


def _linhas_de(caminho: Path) -> list[Any]:
    bruto = json.loads(caminho.read_text(encoding="utf-8"))
    linhas = bruto.get("mods", []) if isinstance(bruto, dict) else []
    return linhas if isinstance(linhas, list) else []


def _ler_as_linhas(caminho: Path) -> tuple[list[Any], bool]:
    try:
        return _linhas_de(caminho), False
    except FileNotFoundError:
        return [], False
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        copia = _copia_do_registro(caminho)
        try:
            linhas = _linhas_de(copia)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            raise InstalacaoRecusadaError(f"O registro {caminho} não pôde ser lido.") from exc
        logger.warning("mods_registro_lido_da_copia", registro=str(caminho), copia=str(copia))
        return linhas, True


def _separar(linhas: Sequence[Any]) -> tuple[dict[str, Entrada], list[Any]]:
    registro: dict[str, Entrada] = {}
    estranhas: list[Any] = []
    for linha in linhas:
        try:
            entrada = Entrada.model_validate(linha)
        except ValidationError:
            estranhas.append(linha)
            continue
        if _CHAVE_DE_LANCADOR.match(entrada.id):
            registro[entrada.id] = entrada
        else:
            estranhas.append(linha)
    return registro, estranhas


def ler_registro(caminho: Path) -> dict[str, Entrada]:
    return _separar(_ler_as_linhas(caminho)[0])[0]


@contextlib.contextmanager
def _a_trava_do_registro(caminho: Path) -> Iterator[None]:
    if getattr(_NA_TRAVA, "dentro", False):
        raise RuntimeError("A mudança do registro não pode abrir outra mudança do registro.")
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(caminho.with_name(caminho.name + SUFIXO_DA_TRAVA),
                 os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        _NA_TRAVA.dentro = True
        try:
            yield
        finally:
            _NA_TRAVA.dentro = False
    finally:
        os.close(fd)


def lugar_da_vez(mod_id: str, lugares: Lugares, de: DeQueAVez) -> Path:
    return lugares.registro.with_name(f"{lugares.registro.name}.{mod_id}.{de}{SUFIXO_DA_TRAVA}")


def _pegou_a_vez(fd: int) -> bool:
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _segue_no_lugar(fd: int, lugar: Path) -> bool:
    try:
        return os.path.samestat(os.fstat(fd), lugar.lstat())
    except FileNotFoundError:
        return False


def _tomar_a_vez(lugar: Path, ate: float) -> int | None:
    while True:
        fd = os.open(lugar, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            while not (pegou := _pegou_a_vez(fd)) and time.monotonic() < ate:
                time.sleep(0.02)
            if pegou and _segue_no_lugar(fd, lugar):
                solto, fd = fd, -1
                return solto
        finally:
            if fd >= 0:
                os.close(fd)
        if not pegou or time.monotonic() >= ate:
            return None


@contextlib.contextmanager
def a_vez_da_extensao(mod_id: str, lugares: Lugares, de: DeQueAVez, *, prazo: float,
                      recusa: str) -> Iterator[None]:
    lugar = lugar_da_vez(mod_id, lugares, de)
    try:
        lugar.parent.mkdir(parents=True, exist_ok=True)
        fd = _tomar_a_vez(lugar, time.monotonic() + prazo)
    except OSError as exc:
        raise InstalacaoRecusadaError(f"{recusa}: {exc.strerror or exc}.") from exc
    if fd is None:
        logger.warning("mods_sem_a_vez", mod=mod_id, de=de)
        raise InstalacaoRecusadaError(f"{recusa}.")
    try:
        yield
    finally:
        os.close(fd)


def _a_vez_do_codigo(mod_id: str, lugares: Lugares,
                     recusa: str) -> contextlib.AbstractContextManager[None]:
    return a_vez_da_extensao(
        mod_id, lugares, "codigo", prazo=PRAZO_DA_VEZ_DO_CODIGO_S, recusa=recusa)


def _sincronizar_a_pasta(pasta: Path) -> None:
    with contextlib.suppress(OSError):
        fd = os.open(pasta, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _gravar_firme(destino: Path, dados: bytes) -> None:
    fd, nome = tempfile.mkstemp(prefix=".mods-", suffix=".json", dir=destino.parent)
    try:
        with os.fdopen(fd, "wb") as arquivo:
            arquivo.write(dados)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.chmod(nome, 0o600)
        os.replace(nome, destino)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(nome)
        raise
    _sincronizar_a_pasta(destino.parent)


def _guardar_a_copia(caminho: Path) -> None:
    try:
        atual = caminho.read_bytes()
        json.loads(atual.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        logger.debug("mods_registro_ilegivel_nao_vira_copia", err=str(exc))
        return
    try:
        _gravar_firme(_copia_do_registro(caminho), atual)
    except OSError as exc:
        logger.warning("mods_registro_sem_copia", err=str(exc))


def _escrever_o_registro(caminho: Path, registro: dict[str, Entrada],
                         estranhas: Sequence[Any]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    corpo = {
        "forma": 1,
        "mods": [*(registro[k].model_dump() for k in sorted(registro)), *estranhas],
    }
    dados = (json.dumps(corpo, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _guardar_a_copia(caminho)
    _gravar_firme(caminho, dados)


def mudar_o_registro(lugares: Lugares, mudanca: Callable[[dict[str, Entrada]], _T]) -> _T:
    caminho = lugares.registro
    with _a_trava_do_registro(caminho):
        linhas, da_copia = _ler_as_linhas(caminho)
        registro, estranhas = _separar(linhas)
        antes = {k: v.model_dump() for k, v in registro.items()}
        resultado = mudanca(registro)
        if da_copia or {k: v.model_dump() for k, v in registro.items()} != antes:
            _escrever_o_registro(caminho, registro, estranhas)
    return resultado


def as_extensoes_que_mudaram_ficam(config: Path, antes: Path) -> None:
    registro, da_pessoa = xdg_paths.mods_registro_path().name, xdg_paths.mods_da_pessoa_dir().name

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


def gravar_registro(caminho: Path, registro: dict[str, Entrada]) -> None:
    with _a_trava_do_registro(caminho):
        try:
            estranhas = _separar(_ler_as_linhas(caminho)[0])[1]
        except InstalacaoRecusadaError:
            estranhas = []
        _escrever_o_registro(caminho, registro, estranhas)


def anotar_o_gesto(lg: Lugares, verbo: str, ids: Sequence[str], *,
                   tocados: Sequence[Path] | None = None, por: str = "") -> None:
    if tocados is None:
        caminhos = []
        for mod_id in ids:
            guarda = _guarda_do_codigo(lg.codigo / mod_id)
            caminhos += [str(p) for p in (
                lg.codigo / mod_id, *([guarda] if verbo == "atualizar" or guarda.exists() else []),
                lg.dados / mod_id, lg.da_pessoa / mod_id, lg.pasta_do_diario(mod_id))]
        caminhos.append(str(lg.registro))
    else:
        caminhos = [str(p) for p in tocados]
    if str(lg.registro) in caminhos:
        caminhos += [str(_copia_do_registro(lg.registro)),
                     str(lg.registro.with_name(lg.registro.name + SUFIXO_DA_TRAVA))]
    diario = lg.diario_dos_gestos
    with contextlib.suppress(OSError):
        onde = f" {PREFIXO_DO_ONDE}{por}" if por in ONDE_DO_GESTO else ""
        linha = (f"{time.strftime('%Y-%m-%d %H:%M:%S')} [gesto] mod {verbo} {' '.join(ids)}"
                 f"{onde} → {json.dumps(caminhos, ensure_ascii=False)}\n")
        diario.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(FileNotFoundError):
            if diario.stat().st_size > TETO_DO_DIARIO_DOS_GESTOS_BYTES:
                os.replace(diario, diario.with_name(f"{diario.name}.1"))
        with diario.open("a", encoding="utf-8") as arquivo:
            arquivo.write(linha)


LINHAS_DO_DIARIO_DA_EXTENSAO = 40
BYTES_LIDOS_DE_CADA_DIARIO = 32 * 1024
_A_HORA_DO_REGISTRO = re.compile(r"^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):\d{2} ?")
FRASE_DO_GESTO: dict[str, str] = {
    "instalar": "Instalada",
    "atualizar": "Atualizada",
    "voltar": "Voltou à versão de antes",
    "ligar": "Ligada",
    "desligar": "Desligada",
    "remover": "Removida",
    "sem-caixa": "Passou a rodar sem a caixa",
    "com-caixa": "Passou a rodar na caixa",
    "de-fabrica": "Trazida de fábrica",
    "desfazer-nao-aceito": "O comando de desfazer não rodou: não foi aceito",
}
PREFIXO_DO_ONDE = "por="
ONDE_DO_GESTO: dict[str, str] = {
    "tela": "na chave da aba Experimental",
    "comando": "pela linha de comando",
}


class LinhaDoDiario(NamedTuple):
    hora: str
    texto: str


def _linhas_do_fim(caminho: Path) -> list[str]:
    try:
        with open(caminho, "rb", opener=abrir_sem_seguir) as arquivo:
            tamanho = arquivo.seek(0, os.SEEK_END)
            arquivo.seek(max(0, tamanho - BYTES_LIDOS_DE_CADA_DIARIO))
            bruto = arquivo.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    linhas = bruto.splitlines()
    return linhas[1:] if tamanho > BYTES_LIDOS_DE_CADA_DIARIO and linhas else linhas


def _com_a_hora(linhas: Sequence[str]) -> list[tuple[str, str]]:
    saida: list[tuple[str, str]] = []
    hora = ""
    for linha in linhas:
        achou = _A_HORA_DO_REGISTRO.match(linha)
        if achou:
            hora = "".join(achou.groups())
        texto = (linha[achou.end():] if achou else linha).strip()
        if texto and hora:
            saida.append((hora, texto))
    return saida


def _o_verbo_do_gesto(texto: str, mod_id: str) -> str:
    partes = texto.partition("→")[0].split()
    if len(partes) < 4 or partes[:2] != ["[gesto]", "mod"] or mod_id not in partes[3:]:
        return ""
    return partes[2]


def _a_frase_do_gesto(texto: str, mod_id: str) -> str:
    verbo = _o_verbo_do_gesto(texto, mod_id)
    if not verbo:
        return ""
    frase = FRASE_DO_GESTO.get(verbo, f"Gesto «{verbo}»")
    onde = next((ONDE_DO_GESTO.get(p.removeprefix(PREFIXO_DO_ONDE), "")
                 for p in texto.partition("→")[0].split()[3:] if p.startswith(PREFIXO_DO_ONDE)), "")
    return f"{frase} {onde}" if onde else frase


def quando_foi_o_gesto(mod_id: str, verbo: str, *, lugares: Lugares | None = None) -> str:
    lg = lugares or Lugares.do_xdg()
    _conferir_id(mod_id)
    achada = ""
    for hora, texto in _com_a_hora(_linhas_do_fim(lg.diario_dos_gestos)):
        if _o_verbo_do_gesto(texto, mod_id) == verbo:
            achada = hora
    return f"{achada[6:8]}/{achada[4:6]} {achada[8:10]}:{achada[10:12]}" if achada else ""


def ler_o_diario_da_extensao(
    mod_id: str, *, lugares: Lugares | None = None, linhas: int = LINHAS_DO_DIARIO_DA_EXTENSAO,
) -> list[LinhaDoDiario]:
    from hefesto_dualsense4unix.mods.supervisor import DIARIO_DA_MODIFICACAO

    lg = lugares or Lugares.do_xdg()
    _conferir_id(mod_id)
    do_processo = _com_a_hora(_linhas_do_fim(lg.pasta_do_diario(mod_id) / DIARIO_DA_MODIFICACAO))
    dos_gestos: list[tuple[str, str]] = []
    for hora, texto in _com_a_hora(_linhas_do_fim(lg.diario_dos_gestos)):
        frase = _a_frase_do_gesto(texto, mod_id)
        if frase:
            dos_gestos.append((hora, frase))
    todas = sorted([*do_processo, *dos_gestos], key=lambda par: par[0])
    return [LinhaDoDiario(f"{h[6:8]}/{h[4:6]} {h[8:10]}:{h[10:12]}", t)
            for h, t in reversed(todas[-linhas:])]


def ler_estado(caminho: Path) -> dict[str, dict[str, Any]]:
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    mods = bruto.get("mods") if isinstance(bruto, dict) else None
    return {str(k): v for k, v in mods.items() if isinstance(v, dict)} if isinstance(
        mods, dict) else {}


def _ambiente_do_git(extra: dict[str, str] | None = None) -> dict[str, str]:
    ambiente = dict(os.environ)
    ambiente["GIT_TERMINAL_PROMPT"] = "0"
    ambiente.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    ambiente["LC_ALL"] = "C"
    if extra:
        ambiente.update(extra)
    return ambiente


def _git(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=_ambiente_do_git(extra),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=_PRAZO_DO_GIT_S,
        check=False,
    )


FRASE_SEM_REDE = (
    "Não deu para chegar ao endereço da extensão. "
    "Confira a internet e se o endereço está escrito certo.")
FRASE_SEM_CONEXAO_SEGURA = (
    "O endereço da extensão não tem conexão segura válida. "
    "Confira o endereço ou tente em outra rede.")
FRASE_SEM_EXTENSAO = (
    "Não há extensão nesse endereço. "
    "Confira se ele está escrito certo e se o repositório é público.")
FRASE_PEDE_LOGIN = (
    "Esse endereço pede login. "
    "Confira se ele está escrito certo e se o repositório é público.")
FRASE_SEM_VERSAO = (
    "A versão «{ref}» não existe nesse endereço. Confira o nome da versão.")
FRASE_SEM_CAUSA = (
    "Não deu para baixar a extensão. Confira o endereço e a internet e tente de novo.")
FRASE_DO_PRAZO = (
    "O download da extensão passou de {minutos} minutos. "
    "Confira a internet e tente de novo.")

FRASE_SEM_CIFRA = (
    "O endereço precisa ser https ou ssh: em http o código pode ser trocado no caminho.")

_ESQUEMAS_COM_CIFRA = frozenset({"https", "ssh", "git+ssh", "ssh+git", "file"})

_TRANSPORTE_DO_GIT = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*::")


def conferir_a_cifra(endereco: str) -> None:
    esquema, separador, _ = endereco.partition("://")
    if _TRANSPORTE_DO_GIT.match(endereco) or (
            separador and esquema.lower() not in _ESQUEMAS_COM_CIFRA):
        raise InstalacaoRecusadaError(FRASE_SEM_CIFRA)


_CAUSAS_DO_GIT: tuple[tuple[tuple[str, ...], str], ...] = (
    (("remote branch",), FRASE_SEM_VERSAO),
    (("permission denied", "authentication failed", "could not read username",
      "could not read password", "terminal prompts disabled", "access denied",
      "returned error: 401", "returned error: 403"), FRASE_PEDE_LOGIN),
    (("repository not found", "not found", "does not exist",
      "does not appear to be a git repository", "not a git repository",
      "returned error: 404"), FRASE_SEM_EXTENSAO),
    (("certificate", "ssl_connect", "gnutls", "tls connection"), FRASE_SEM_CONEXAO_SEGURA),
    (("could not resolve", "failed to connect", "couldn't connect", "connection refused",
      "timed out", "network is unreachable", "no route to host", "name or service not known",
      "temporary failure in name resolution", "connection reset", "connection closed",
      "early eof", "the remote end hung up"), FRASE_SEM_REDE),
)


def frase_da_recusa_do_git(erro: str, ref: str | None = None) -> str:
    texto = re.sub(r"'[^'\n]*'", "", erro).lower()
    for marcas, frase in _CAUSAS_DO_GIT:
        if any(marca in texto for marca in marcas):
            return frase.format(ref=ref or "")
    return FRASE_SEM_CAUSA


def _clonar(endereco: str, ref: str | None, destino: Path) -> str:
    args = ["clone", "--depth", "1", "--quiet"]
    if ref:
        args += ["--branch", ref]
    try:
        feito = _git([*args, "--", endereco, str(destino)])
    except subprocess.TimeoutExpired as exc:
        raise InstalacaoRecusadaError(
            FRASE_DO_PRAZO.format(minutos=round(_PRAZO_DO_GIT_S / 60))) from exc
    if feito.returncode != 0:
        raise InstalacaoRecusadaError(frase_da_recusa_do_git(feito.stderr, ref))
    commit = _git(["rev-parse", "HEAD"], cwd=destino).stdout.strip()
    if not commit:
        raise InstalacaoRecusadaError("O git baixou a modificação sem commit.")
    return commit


class RespostaDoRemoto(NamedTuple):
    commit: str | None
    respondeu: bool = True
    motivo: str = ""


def _motivo_do_git(erro: str) -> str:
    linhas = [" ".join(re.sub(r"'[^'\n]*'", "", linha).split()) for linha in erro.splitlines()]
    return " / ".join(linha for linha in linhas if linha)[:200] or "o git saiu sem dizer o porquê"


def perguntar_ao_remoto(endereco: str, ref: str | None) -> RespostaDoRemoto:
    conferir_a_cifra(endereco)
    padroes = (
        [f"refs/tags/{ref}", f"refs/tags/{ref}^{{}}", f"refs/heads/{ref}"] if ref else ["HEAD"]
    )
    try:
        feito = subprocess.run(
            ["git", "ls-remote", "--", endereco, *padroes],
            env=_ambiente_do_git(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=_PRAZO_DO_LS_REMOTE_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise InstalacaoRecusadaError(f"O git não respondeu: {exc}") from exc
    if feito.returncode != 0:
        return RespostaDoRemoto(None, False, _motivo_do_git(feito.stderr))
    achados: dict[str, str] = {}
    for linha in feito.stdout.splitlines():
        partes = linha.split()
        if len(partes) == 2:
            achados[partes[1]] = partes[0]
    if not ref:
        commit = achados.get("HEAD")
        return RespostaDoRemoto(commit, True, "" if commit else "o endereço não tem HEAD")
    for nome in (f"refs/tags/{ref}^{{}}", f"refs/tags/{ref}", f"refs/heads/{ref}"):
        if nome in achados:
            return RespostaDoRemoto(achados[nome])
    return RespostaDoRemoto(None, True, f"a referência «{ref}» não existe")


def origem_da_tag(pasta: Path, ref: str | None, chaves: Sequence[str]) -> Origem:
    if not ref or not chaves:
        return "comunidade"
    tipo = _git(["cat-file", "-t", f"refs/tags/{ref}"], cwd=pasta)
    if tipo.returncode != 0 or tipo.stdout.strip() != "tag":
        return "comunidade"
    if not _assinado(pasta, chaves, "verify-tag", ref):
        return "comunidade"
    da_tag = _git(["rev-parse", f"refs/tags/{ref}^{{commit}}"], cwd=pasta).stdout.strip()
    cabeca = _git(["rev-parse", "HEAD"], cwd=pasta).stdout.strip()
    return "oficial" if da_tag and da_tag == cabeca else "comunidade"


def _assinado(pasta: Path, chaves: Sequence[str], verbo: str, alvo: str) -> bool:
    if not chaves or not alvo:
        return False
    with tempfile.TemporaryDirectory(prefix="hefesto-chaves-") as tmp:
        lista = Path(tmp) / "allowed_signers"
        lista.write_text("\n".join(chaves) + "\n", encoding="utf-8")
        gnupg = Path(tmp) / "gnupg"
        gnupg.mkdir(mode=0o700)
        conferida = _git(
            ["-c", f"gpg.ssh.allowedSignersFile={lista}", "-c", "gpg.minTrustLevel=fully",
             verbo, alvo],
            cwd=pasta,
            extra={"GNUPGHOME": str(gnupg)},
        )
    return conferida.returncode == 0


def _de_fabrica(entrada: Entrada) -> bool:
    from hefesto_dualsense4unix.mods import de_fabrica_por_endereco as fabrica

    try:
        lista = fabrica.ler(fabrica.ARQUIVO)
    except InstalacaoRecusadaError:
        return False
    return entrada.origem != "local" and any(
        item.id == entrada.id and fabrica._o_mesmo(item.endereco, entrada.endereco)
        for item in lista)


def _commit_da_pasta(pasta: Path) -> str:
    if not (pasta / ".git").exists():
        return ""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        feito = _git(["rev-parse", "HEAD"], cwd=pasta)
        if feito.returncode == 0:
            return feito.stdout.strip()
    return ""


def _quem_a_substituiu(lg: Lugares, registro: dict[str, Entrada], mod_id: str) -> list[Entrada]:
    achadas: list[Entrada] = []
    for outra_id, outra in registro.items():
        if outra_id == mod_id:
            continue
        with contextlib.suppress(ManifestoRecusadoError, OSError):
            if mod_id in ler_manifesto(lg.codigo / outra_id, exigir_api=False).substitui:
                achadas.append(outra)
    return achadas


def _o_mesmo_endereco(entrada: Entrada, tipo: Origem, endereco: str) -> bool:
    from hefesto_dualsense4unix.mods import de_fabrica_por_endereco as fabrica

    if (entrada.origem == "local") != (tipo == "local"):
        return False
    if tipo == "local":
        return entrada.endereco == endereco
    return fabrica._o_mesmo(entrada.endereco, endereco)


def nome_na_frase(mod_id: str, nome: str, nome_da_outra: str) -> str:
    return mod_id if not nome or nome == nome_da_outra else nome


def _dados_da_que_sai(lg: Lugares, ids: Sequence[str]) -> list[str]:
    nomes: list[str] = []
    for mod_id in ids:
        with contextlib.suppress(ManifestoRecusadoError, OSError):
            for nome in ler_manifesto(lg.codigo / mod_id, exigir_api=False).leva_dados:
                if nome not in nomes:
                    nomes.append(nome)
    return nomes


def _conferir_o_lancador(manifesto: Manifesto, pasta: Path) -> None:
    tem_tipo, tem_bloco = "lancador" in manifesto.tipos, manifesto.lancador is not None
    if tem_tipo and not tem_bloco:
        raise InstalacaoRecusadaError(
            "O hefesto-mod.json tem o tipo «lancador» sem o bloco «lancador».")
    if tem_bloco and not tem_tipo:
        raise InstalacaoRecusadaError(
            "O hefesto-mod.json tem o bloco «lancador» sem o tipo «lancador».")
    if not tem_bloco:
        return
    if "lancador" not in manifesto.permissoes:
        raise InstalacaoRecusadaError(
            "O hefesto-mod.json tem o bloco «lancador» sem a permissão «lancador».")
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import o_lancador_da_pasta

    try:
        o_lancador_da_pasta(manifesto.id, manifesto.lancador, pasta)
    except ValueError as exc:
        raise InstalacaoRecusadaError(f"No hefesto-mod.json, {exc}.") from exc


def _o_kit_da_pasta(pasta: Path) -> int | None:
    arquivo = pasta / "hefesto_mod.py"
    if not arquivo.is_file():
        return None
    texto = arquivo.read_text(encoding="utf-8", errors="replace")
    achou = re.search(r"^VERSAO_DO_KIT = (\d+)$", texto, re.MULTILINE)
    return int(achou.group(1)) if achou else 0


PASTAS_DE_PROVA = frozenset({"testes", "tests", "test", "mockup", "ferramentas"})


def _e_de_prova(arquivo: str) -> bool:
    partes = arquivo.split("/")
    nome = partes[-1]
    return bool(PASTAS_DE_PROVA.intersection(partes[:-1])) or nome == "conftest.py" or (
        nome.startswith("test_") or nome.endswith("_test.py"))


def as_importacoes_de_dentro(pasta: Path) -> tuple[list[str], list[str]]:
    from hefesto_dualsense4unix.mods.kit.hefesto_mod import importacoes_de_dentro

    defeitos: list[str] = []
    avisos: list[str] = []
    for achada in importacoes_de_dentro(pasta):
        if _e_de_prova(achada.arquivo):
            avisos.append(f"{achada.arquivo}:{achada.linha} importa {achada.modulo} por dentro; "
                          "o teste e a ferramenta alcançam o Hefesto pela porta.")
        else:
            defeitos.append(f"{achada.arquivo}:{achada.linha} importa {achada.modulo}: o código "
                            "da extensão alcança o Hefesto só pela porta.")
    return defeitos, avisos


def os_defeitos_da_pasta(pasta: Path) -> tuple[Manifesto, list[str], list[str]]:
    from hefesto_dualsense4unix.mods.kit import ARQUIVO_DO_KIT

    manifesto = ler_manifesto(pasta)
    defeitos, avisos = as_importacoes_de_dentro(pasta)
    try:
        _conferir_o_lancador(manifesto, pasta)
    except InstalacaoRecusadaError as recusa:
        defeitos.append(recusa.frase)
    if manifesto.processo is not None:
        for argumento in manifesto.processo.executar[1:]:
            if not argumento.startswith("-") and not (pasta / argumento).is_file():
                defeitos.append(f"o processo abre {argumento}, que não está na pasta.")
                break
    do_pacote = _o_kit_da_pasta(ARQUIVO_DO_KIT.parent)
    try:
        da_pasta = _o_kit_da_pasta(pasta)
    except OSError as erro:
        defeitos.append(
            f"o hefesto_mod.py da pasta não se lê: {erro.strerror or type(erro).__name__}.")
        da_pasta = None
    if da_pasta is not None and do_pacote is not None and da_pasta < do_pacote:
        defeitos.append(
            f"o hefesto_mod.py da pasta é o kit {da_pasta} e este Hefesto traz o {do_pacote}: "
            "copie o arquivo de novo.")
    elif da_pasta is not None and da_pasta == do_pacote and (
            (pasta / "hefesto_mod.py").read_bytes() != ARQUIVO_DO_KIT.read_bytes()):
        defeitos.append(
            f"o hefesto_mod.py da pasta diz ser o kit {da_pasta} e não é a cópia do deste Hefesto: "
            "copie o arquivo de novo.")
    return manifesto, defeitos, avisos


@contextlib.contextmanager
def na_casa(casa: Path, *, na_caixa: bool = True) -> Iterator[None]:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    real = casa.resolve()
    if not real.is_dir():
        raise InstalacaoRecusadaError(f"A casa {casa} não é uma pasta.")
    escondida = next((e for e in censo._execucao_escondida()
                      if real.is_relative_to(Path(e).resolve())), None)
    if na_caixa and escondida is not None and not any(
            real.is_relative_to(disco) for disco in censo.DISCOS_REMOVIVEIS_NA_CAIXA):
        raise InstalacaoRecusadaError(
            f"A caixa do leitor não enxerga {casa}, porque esconde {escondida}: "
            "ponha a casa noutra pasta.")
    trocas = {"HOME": str(real), "XDG_CONFIG_HOME": None, "XDG_DATA_HOME": None}
    antes = {nome: os.environ.get(nome) for nome in trocas}
    try:
        _por_no_ambiente(trocas)
        yield
    finally:
        _por_no_ambiente(antes)


def _por_no_ambiente(valores: Mapping[str, str | None]) -> None:
    for nome, valor in valores.items():
        if valor is None:
            os.environ.pop(nome, None)
        else:
            os.environ[nome] = valor


def _ambiente_do_preparo(lg: Lugares, mod_id: str) -> dict[str, str]:
    from hefesto_dualsense4unix.mods import opcoes

    ambiente = {k: os.environ[k] for k in _DA_SESSAO_NO_PREPARO if k in os.environ}
    ambiente.setdefault("PATH", "/usr/bin:/bin")
    ambiente.setdefault("LANG", "C.UTF-8")
    ambiente.update({
        "HEFESTO_MOD_ID": mod_id,
        "HEFESTO_MOD_DADOS": str(lg.dados / mod_id),
        "HEFESTO_MOD_OPCOES": str(opcoes.caminho_do_que_vale(mod_id, lg)),
        "HEFESTO_MOD_API": str(API_DAS_MODIFICACOES),
    })
    return ambiente


def _aparar_o_diario_do_preparo(diario: Path) -> None:
    with contextlib.suppress(OSError), open(diario, "r+b", opener=abrir_sem_seguir) as arquivo:
        if arquivo.seek(0, os.SEEK_END) > TETO_DO_DIARIO_DO_PREPARO_BYTES:
            arquivo.seek(-TETO_DO_DIARIO_DO_PREPARO_BYTES, os.SEEK_END)
            fim = arquivo.read()
            arquivo.seek(0)
            arquivo.write(fim)
            arquivo.truncate()


def _parar_o_preparo(processo: subprocess.Popen[bytes]) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(processo.pid, signal.SIGKILL)
    processo.wait()


def _esperar_o_fim(processo: subprocess.Popen[bytes], parar: threading.Event | None) -> int:
    ate = time.monotonic() + PRAZO_DO_PREPARO_S
    while True:
        resta = max(0.0, ate - time.monotonic())
        try:
            return processo.wait(timeout=resta if parar is None else min(resta, 0.2))
        except subprocess.TimeoutExpired:
            if parar is None or parar.is_set() or time.monotonic() >= ate:
                raise


def _rodar_fora_da_caixa(
    lg: Lugares, manifesto: Manifesto, declarado: list[str], *, o_que: str, arquivo_do_diario: str,
    herda_o_diario_velho: bool, parar: threading.Event | None = None,
) -> str:
    from hefesto_dualsense4unix.mods.supervisor import (
        _mudar_o_diario_velho,
        _resolver_o_comando,
        pasta_de_dados_fechada,
        ultima_linha_do_diario,
    )

    nome = manifesto.nome
    if os.geteuid() == 0:
        return f"{o_que} de «{nome}» não roda como root."
    codigo = lg.codigo / manifesto.id
    comando = _resolver_o_comando(codigo, declarado)
    if comando is None:
        return f"{o_que} de «{nome}» não achou o comando {declarado[0]}."
    dados = lg.dados / manifesto.id
    diario = lg.pasta_do_diario(manifesto.id) / arquivo_do_diario
    try:
        pasta_de_dados_fechada(dados)
        diario.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if herda_o_diario_velho:
            with contextlib.suppress(OSError):
                _mudar_o_diario_velho(dados / arquivo_do_diario, diario)
        with open(diario, "wb", opener=abrir_sem_seguir) as saida:
            processo = subprocess.Popen(
                comando,
                cwd=codigo,
                env=_ambiente_do_preparo(lg, manifesto.id),
                stdin=subprocess.DEVNULL,
                stdout=saida,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            saiu: int | None = None
            try:
                saiu = _esperar_o_fim(processo, parar)
            except subprocess.TimeoutExpired:
                _parar_o_preparo(processo)
            except BaseException:
                _parar_o_preparo(processo)
                raise
    except OSError as exc:
        return f"{o_que} de «{nome}» não abriu: {exc.strerror or exc}."
    finally:
        _aparar_o_diario_do_preparo(diario)
    if saiu is None:
        return f"{o_que} de «{nome}» passou de {PRAZO_DO_PREPARO_S:.0f} s e foi parado."
    if saiu != 0:
        ultima = ultima_linha_do_diario(diario)
        return f"{o_que} de «{nome}» falhou (código {saiu})" + (f": {ultima}" if ultima else ".")
    return ""


def _preparar(lg: Lugares, manifesto: Manifesto, parar: threading.Event | None = None) -> str:
    from hefesto_dualsense4unix.mods import opcoes

    assert manifesto.preparar
    try:
        with opcoes.a_vez_de_gravar(manifesto.id, manifesto.nome, lg):
            opcoes.deixar_a_copia(manifesto.id, lg, manifesto=manifesto)
    except (OSError, InstalacaoRecusadaError) as exc:
        logger.warning("mods_preparo_sem_opcoes", mod=manifesto.id, err=str(exc))
    return _rodar_fora_da_caixa(
        lg, manifesto, manifesto.preparar, o_que="O preparo", arquivo_do_diario=DIARIO_DO_PREPARO,
        herda_o_diario_velho=True, parar=parar)


def _desfazer(lg: Lugares, manifesto: Manifesto) -> str:
    assert manifesto.desfazer
    return _rodar_fora_da_caixa(
        lg, manifesto, manifesto.desfazer, o_que="O desfazer", arquivo_do_diario=DIARIO_DO_DESFAZER,
        herda_o_diario_velho=False)


def _marca_das_opcoes(lg: Lugares, manifesto: Manifesto) -> str:
    from hefesto_dualsense4unix.mods import opcoes

    if manifesto.preparar_de_novo is None or not manifesto.preparar_de_novo.opcoes:
        return ""
    valores = opcoes.ler(manifesto, lg)
    return _marca_de([[i, valores[i]] for i in sorted(manifesto.preparar_de_novo.opcoes)])


def _marca_das_fontes(manifesto: Manifesto) -> str:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import assinatura_das_fontes

    if manifesto.preparar_de_novo is None or not manifesto.preparar_de_novo.fontes:
        return ""
    return _marca_de(assinatura_das_fontes(
        manifesto.fontes_do_leitor(),
        manifesto.processo.fontes if manifesto.processo is not None else ()))


def _marca_de(visto: Any) -> str:
    return hashlib.sha256(json.dumps(visto).encode("utf-8")).hexdigest()


class PedidoDoPreparo(NamedTuple):
    por: Literal["opcoes", "fontes"]
    marca: str
    entrada: Entrada
    manifesto: Manifesto


def acompanha_o_preparo(entrada: Entrada) -> bool:
    return bool(entrada.preparo_das_opcoes or entrada.preparo_das_fontes)


def pede_o_preparo(mod_id: str, lugares: Lugares) -> PedidoDoPreparo | None:
    entrada = ler_registro(lugares.registro).get(mod_id)
    if entrada is None or not entrada.ligada or troca_viva(entrada):
        return None
    try:
        manifesto = ler_manifesto(lugares.codigo / mod_id)
    except ManifestoRecusadoError:
        return None
    if (manifesto.preparar_de_novo is None or manifesto.preparar != entrada.preparo_aceito
            or (manifesto.desfazer or []) != entrada.desfazer_aceito
            or entrada.preparada_em != entrada.instalada_em
            or permissoes_novas(aceitos_de(entrada), pedidos_do_sim(manifesto))
            or aviso_por_ver(entrada, manifesto)):
        return None
    if (marca := _marca_das_opcoes(lugares, manifesto)) != entrada.preparo_das_opcoes:
        return PedidoDoPreparo("opcoes", marca, entrada, manifesto)
    if (marca := _marca_das_fontes(manifesto)) != entrada.preparo_das_fontes:
        return PedidoDoPreparo("fontes", marca, entrada, manifesto)
    return None


PREPARO_POR_REFAZER = "por refazer"
_CAMPOS_DO_PREPARO = (
    "preparada_em", "motivo_do_preparo", "preparo_das_opcoes", "preparo_das_fontes",
)


def refazer_o_preparo(mod_id: str, *, lugares: Lugares, parar: threading.Event) -> str | None:
    with _a_vez_do_codigo(mod_id, lugares, f"O preparo de «{mod_id}» não rodou de novo"):
        return _refazer_o_preparo(mod_id, lugares, parar)


def _refazer_o_preparo(mod_id: str, lugares: Lugares, parar: threading.Event) -> str | None:
    pedido = pede_o_preparo(mod_id, lugares)
    if pedido is None:
        return None
    feita = pedido.entrada

    def _por_refazer(registro: dict[str, Entrada]) -> None:
        if (atual := registro.get(mod_id)) is not None:
            atual.preparo_das_opcoes = PREPARO_POR_REFAZER

    mudar_o_registro(lugares, _por_refazer)
    _rodar_o_preparo(lugares, pedido.manifesto, feita, parar)
    if parar.is_set():
        return None

    def _leva(registro: dict[str, Entrada]) -> None:
        atual = registro.get(mod_id)
        if atual is None or (atual.commit, atual.instalada_em) != (
                feita.commit, feita.instalada_em):
            return
        for campo in _CAMPOS_DO_PREPARO:
            setattr(atual, campo, copy.deepcopy(getattr(feita, campo)))
        atual.ligada = atual.ligada and feita.ligada

    mudar_o_registro(lugares, _leva)
    return feita.motivo_do_preparo


def as_opcoes_esperam_o_preparo(manifesto: Manifesto, lugares: Lugares) -> bool:
    entrada = ler_registro(lugares.registro).get(manifesto.id)
    return entrada is not None and entrada.preparo_das_opcoes != _marca_das_opcoes(
        lugares, manifesto)


def dar_as_opcoes_por_preparadas(manifesto: Manifesto, lugares: Lugares) -> None:
    marca = _marca_das_opcoes(lugares, manifesto)

    def _anota(registro: dict[str, Entrada]) -> None:
        if (atual := registro.get(manifesto.id)) is not None:
            atual.preparo_das_opcoes = marca

    mudar_o_registro(lugares, _anota)


def _rodar_o_preparo_aceito(lg: Lugares, manifesto: Manifesto, entrada: Entrada) -> None:
    entrada.preparo_aceito = list(manifesto.preparar or [])
    entrada.desfazer_aceito = list(manifesto.desfazer or [])
    _rodar_o_preparo(lg, manifesto, entrada)


def _rodar_o_preparo(lg: Lugares, manifesto: Manifesto, entrada: Entrada,
                     parar: threading.Event | None = None) -> None:
    entrada.preparo_das_opcoes = _marca_das_opcoes(lg, manifesto)
    entrada.motivo_do_preparo = _preparar(lg, manifesto, parar)
    entrada.preparo_das_fontes = _marca_das_fontes(manifesto)
    entrada.preparada_em = "" if entrada.motivo_do_preparo else entrada.instalada_em
    if entrada.motivo_do_preparo:
        entrada.ligada = False


def frase_do_preparo(manifesto: Manifesto) -> str:
    if not manifesto.preparar:
        return ""
    comandos = f"`{' '.join(manifesto.preparar)}`"
    if manifesto.desfazer:
        comandos += f" e, ao ser removida, `{' '.join(manifesto.desfazer)}`"
    return (f"Roda {comandos} fora da caixa, com acesso à sua pasta pessoal."
            f"{_quando_de_novo(manifesto)}")


def _quando_de_novo(manifesto: Manifesto) -> str:
    de_novo = manifesto.preparar_de_novo
    if de_novo is None:
        return ""
    quando = [f"«{o.rotulo}»" for o in manifesto.opcoes if o.id in de_novo.opcoes]
    quando += ["os arquivos do jogo"] if de_novo.fontes else []
    return f" Roda de novo quando muda: {', '.join(quando)}."


def _preparo_novo(lg: Lugares, anterior: Entrada, manifesto: Manifesto) -> bool:
    if not manifesto.preparar:
        return False
    if manifesto.desfazer and manifesto.desfazer != anterior.desfazer_aceito:
        return True
    ja_pedidos = [anterior.preparo_aceito]
    with contextlib.suppress(ManifestoRecusadoError):
        ja_pedidos.append(ler_manifesto(lg.codigo / anterior.id, exigir_api=False).preparar or [])
    return manifesto.preparar not in ja_pedidos


def _arquivos_que_o_git_conhece(pasta: Path) -> list[str] | None:
    if not (pasta / ".git").exists():
        return None
    falha = f"Não li a lista de arquivos do git em «{pasta.name}»."
    try:
        feito = _git(["ls-files", "-z", "--cached"], cwd=pasta)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise InstalacaoRecusadaError(falha) from exc
    if feito.returncode != 0:
        raise InstalacaoRecusadaError(falha)
    return [caminho for caminho in feito.stdout.split("\0") if caminho]


def _copiar_os_arquivos(origem: Path, destino: Path, caminhos: Sequence[str]) -> None:
    destino.mkdir(parents=True)
    raiz_da_origem, raiz_do_destino = origem.resolve(), destino.resolve()
    for caminho in caminhos:
        fonte = origem / caminho
        alvo = destino / caminho
        if (Path(caminho).is_absolute() or ".." in Path(caminho).parts
                or not fonte.parent.resolve().is_relative_to(raiz_da_origem)
                or not alvo.parent.resolve().is_relative_to(raiz_do_destino)):
            raise InstalacaoRecusadaError(
                f"Não copiei a pasta «{origem.name}»: «{caminho}» passa por um atalho "
                "para fora da pasta.")
        if fonte.is_symlink():
            alvo.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(os.readlink(fonte), alvo)
        elif fonte.is_file():
            alvo.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(fonte, alvo)
            except OSError as exc:
                raise InstalacaoRecusadaError(
                    f"Não copiei a pasta «{origem.name}»: o arquivo «{fonte.name}» "
                    "não se lê.") from exc


def _copiar_a_pasta(origem: Path, destino: Path) -> None:
    try:
        versionados = _arquivos_que_o_git_conhece(origem)
        if versionados is not None:
            if NOME_DO_MANIFESTO not in versionados:
                raise InstalacaoRecusadaError(
                    f"O {NOME_DO_MANIFESTO} de «{origem.name}» não está no git: "
                    "só se instala o que o git conhece.")
            _copiar_os_arquivos(origem, destino, versionados)
            return
        shutil.copytree(origem, destino, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    except shutil.Error as exc:
        falhas = exc.args[0] if exc.args and isinstance(exc.args[0], list) else []
        arquivo = Path(str(falhas[0][0])).name if falhas else origem.name
        raise InstalacaoRecusadaError(
            f"Não copiei a pasta «{origem.name}»: o arquivo «{arquivo}» não se lê.") from exc
    except OSError as exc:
        raise InstalacaoRecusadaError(
            f"Não copiei a pasta «{origem.name}»: {exc.strerror or 'erro de leitura'}.") from exc


def instalar(
    origem: str,
    *,
    ref: str | None = None,
    lugares: Lugares | None = None,
    chaves: Sequence[str] = CHAVES_OFICIAIS,
    sozinha: bool = False,
    aviso_visto: str | None = None,
    trocar_o_endereco: bool = False,
) -> Resultado:
    lg = lugares or Lugares.do_xdg()
    pasta_local = Path(origem).expanduser()
    lg.codigo.mkdir(parents=True, exist_ok=True)
    temporaria = Path(tempfile.mkdtemp(prefix=".baixando-", dir=lg.codigo))
    troca: tuple[str, str] | None = None
    trocou = False
    vez = contextlib.ExitStack()
    try:
        baixada = temporaria / "mod"
        tipo: Origem
        if pasta_local.is_dir():
            if ref:
                raise InstalacaoRecusadaError("O --ref só vale para endereço git.")
            try:
                ler_manifesto(pasta_local)
            except ManifestoRecusadoError as exc:
                raise InstalacaoRecusadaError(exc.frase) from exc
            _copiar_a_pasta(pasta_local, baixada)
            commit = _commit_da_pasta(pasta_local)
            tipo = "local"
            assinado = False
            endereco = str(pasta_local.resolve())
        else:
            conferir_a_cifra(origem)
            commit = _clonar(origem, ref, baixada)
            tipo = origem_da_tag(baixada, ref, chaves)
            assinado = _assinado(baixada, chaves, "verify-commit", commit)
            endereco = origem
            shutil.rmtree(baixada / ".git", ignore_errors=True)
        try:
            manifesto = ler_manifesto(baixada)
        except ManifestoRecusadoError as exc:
            raise VersaoRecusadaError(exc.frase, commit, exc.versao, exc.pedido) from exc
        try:
            _conferir_o_lancador(manifesto, baixada)
        except InstalacaoRecusadaError as exc:
            raise VersaoRecusadaError(exc.frase, commit, manifesto.versao) from exc
        registro = ler_registro(lg.registro)
        substitutas = _quem_a_substituiu(lg, registro, manifesto.id)
        for substituta in substitutas:
            if not _o_mesmo_endereco(substituta, tipo, endereco):
                antiga = nome_na_frase(manifesto.id, manifesto.nome, substituta.nome)
                nova = nome_na_frase(substituta.id, substituta.nome, manifesto.nome)
                raise InstalacaoRecusadaError(
                    f"«{antiga}» está substituída por «{nova}», que já está instalada.")
        volta = [s.id for s in substitutas]
        anterior = registro.get(manifesto.id)
        if anterior is not None and anterior.endereco != endereco and not trocar_o_endereco:
            raise InstalacaoRecusadaError(
                f"Já existe «{manifesto.id}» instalada de {anterior.endereco}. Para trocar o "
                f"endereço e guardar as opções, instale de novo com {GESTO_DE_TROCAR_O_ENDERECO}; "
                "ou remova antes.")
        if anterior is not None:
            migrar_os_aparelhos(lg, {anterior.id: anterior})
            migrar_os_alcances(lg, {anterior.id: anterior})
        aceitas = anterior.permissoes_aceitas if anterior is not None else []
        aparelhos_aceitos = anterior.aparelhos_aceitos if anterior is not None else []
        alcances_aceitos = anterior.alcances_aceitos if anterior is not None else []
        novas = permissoes_novas(aceitos_do_sim(aceitas, aparelhos_aceitos, alcances_aceitos),
                                 pedidos_do_sim(manifesto))
        aviso_aceito = anterior.aviso_aceito if anterior is not None else ""
        if aviso_visto is not None and manifesto.aviso:
            if aviso_visto != manifesto.aviso and manifesto.aviso != aviso_aceito:
                raise AvisoParaVerError(manifesto.nome, manifesto.aviso)
            aviso_aceito = manifesto.aviso
        a_substituir = [i for i in manifesto.substitui if i in registro]
        a_substituir += [i for i in volta if i not in a_substituir]
        for mod_id in a_substituir:
            if mod_id not in volta and not mesma_origem(tipo, endereco, registro[mod_id]):
                antiga = registro[mod_id].nome
                raise InstalacaoRecusadaError(
                    f"«{manifesto.nome}» diz que substitui «{antiga}», que veio de outro lugar; "
                    f"remova «{antiga}» antes, se quiser.")
        anotar_o_gesto(lg, "instalar" if anterior is None else "atualizar",
                       [manifesto.id, *a_substituir])
        if anterior is not None and tipo != "local" and not assinado and _de_fabrica(anterior):
            motivo = f"A versão {manifesto.versao} não traz a assinatura do Hefesto."
            esperando = _marcar_a_espera(lg, manifesto, commit, motivo)
            if not sozinha:
                raise InstalacaoRecusadaError(motivo)
            return Resultado(esperando, manifesto, novas, trocou=False)
        if sozinha and anterior is not None:
            motivo = _o_que_segura_a_atualizacao(lg, anterior, tipo, manifesto, a_substituir)
            if motivo:
                return Resultado(
                    _marcar_a_espera(lg, manifesto, commit, motivo), manifesto, novas, trocou=False
                )
        if sozinha and anterior is None and a_substituir:
            motivo = _quem_toma_o_lugar(registro, manifesto, a_substituir)
            for mod_id in a_substituir:
                esperando = _marcar_a_espera(lg, manifesto, commit, motivo, mod_id)
            return Resultado(esperando, manifesto, novas, trocou=False)
        seguia_ligada = anterior is not None and anterior.ligada
        antigas_ligadas = _parar_as_substituidas(lg, a_substituir)
        if seguia_ligada:
            troca = (manifesto.id, _marcar_a_troca(lg, manifesto.id))
            if not esperar_parar(manifesto.id, lugares=lg):
                _religar_a_que_seguia(lg, manifesto.id)
                for mod_id in antigas_ligadas:
                    _religar_a_que_seguia(lg, mod_id)
                raise InstalacaoRecusadaError(
                    f"A versão anterior de «{manifesto.id}» não parou; "
                    "não troquei o código."
                )
        try:
            vez.enter_context(_a_vez_do_codigo(
                manifesto.id, lg, f"O código de «{manifesto.nome}» não foi trocado"))
            levados = _levar_os_dados(lg, manifesto, a_substituir, volta)
        except InstalacaoRecusadaError:
            for mod_id in antigas_ligadas:
                _religar_a_que_seguia(lg, mod_id)
            raise
        _trocar_o_codigo(baixada, lg.codigo / manifesto.id)
        trocou = True
        pronta = not novas and manifesto.aviso in ("", aviso_aceito)
        prepara_agora = (bool(manifesto.preparar) and pronta and anterior is not None
                         and anterior.ligada and not sozinha)
        entrada = Entrada(
            id=manifesto.id,
            nome=manifesto.nome,
            versao=manifesto.versao,
            origem=tipo,
            endereco=endereco,
            ref=ref,
            commit=commit,
            permissoes_aceitas=list(aceitas),
            aparelhos_aceitos=list(aparelhos_aceitos or []),
            alcances_aceitos=list(alcances_aceitos or []),
            ligada=(seguia_ligada or bool(antigas_ligadas)) and pronta
            and (prepara_agora or not manifesto.preparar),
            aviso_aceito=aviso_aceito,
            instalada_em=datetime.now(timezone.utc).isoformat(timespec="microseconds"),
            espera_o_sim=not pronta and (seguia_ligada or bool(antigas_ligadas) or (
                anterior is not None and anterior.espera_o_sim)),
        )
        if anterior is not None:
            entrada.atualiza_sozinha = anterior.atualiza_sozinha
            entrada.intervalo_da_atualizacao_s = anterior.intervalo_da_atualizacao_s
            entrada.preparo_aceito = list(anterior.preparo_aceito)
            entrada.desfazer_aceito = list(anterior.desfazer_aceito)
            entrada.sem_caixa = anterior.sem_caixa
            entrada.ligada_em = anterior.ligada_em
            entrada.versao_anterior = anterior.versao
            entrada.commit_anterior = anterior.commit
            entrada.aceite_anterior = Aceite.model_validate(anterior.model_dump())
            entrada.em_prova = True
        entrada.ja_teve_processo = bool(anterior is not None and anterior.ja_teve_processo) \
            or _escreveu_nos_dados(lg, manifesto.id, manifesto, entrada)
        if prepara_agora:
            _rodar_o_preparo_aceito(lg, manifesto, entrada)
        if a_substituir:
            from hefesto_dualsense4unix.mods import opcoes

            try:
                opcoes.herdar(manifesto, a_substituir, lg, ligadas=antigas_ligadas)
                _levar_o_meu_css(lg, manifesto, a_substituir)
            except BaseException:
                for item in levados:
                    tirar_da_caixa(item)
                raise
        mudar_o_registro(lg, lambda registro: registro.__setitem__(manifesto.id, entrada))
        troca = None
        _mandar_embora(lg, manifesto, a_substituir)
        if entrada.motivo_do_preparo:
            raise InstalacaoRecusadaError(
                f"«{manifesto.nome}» foi instalada e ficou desligada. {entrada.motivo_do_preparo}")
        return Resultado(entrada, manifesto, novas, substituidas=a_substituir)
    finally:
        if troca is not None:
            _desfazer_a_troca(lg, *troca, desligar=trocou)
        vez.close()
        shutil.rmtree(temporaria, ignore_errors=True)


_ENDERECO_SCP = re.compile(r"^(?:[^@/:]+@)?([^/:]+):(.*)$")


def _lugar_da_origem(tipo: Origem, endereco: str) -> tuple[str, str, str] | None:
    if tipo == "local":
        return ("local", "", str(Path(endereco).parent))
    if "://" in endereco:
        partes = urlsplit(endereco)
        host, caminho = (partes.hostname or "").lower(), partes.path
    elif achado := _ENDERECO_SCP.match(endereco):
        host, caminho = achado.group(1).lower(), achado.group(2)
    else:
        return None
    pedacos = [p for p in caminho.split("/") if p]
    if len(pedacos) < 2:
        return None
    dono = "/".join(pedacos[:-1]) if not host else pedacos[0].lower()
    return ("git", host, dono)


def mesma_origem(tipo: Origem, endereco: str, antiga: Entrada) -> bool:
    if tipo == "oficial" and antiga.origem == "oficial":
        return True
    lugar = _lugar_da_origem(tipo, endereco)
    return lugar is not None and lugar == _lugar_da_origem(antiga.origem, antiga.endereco)


def _parar_as_substituidas(lg: Lugares, ids: Sequence[str]) -> list[str]:
    ligadas: list[str] = []
    for mod_id in ids:
        antiga = ler_registro(lg.registro)[mod_id]
        if antiga.ligada:
            ligadas.append(mod_id)
            desligar(mod_id, lugares=lg)
        if not esperar_parar(mod_id, lugares=lg):
            for religar in ligadas:
                _religar_a_que_seguia(lg, religar)
            raise InstalacaoRecusadaError(
                f"«{antiga.nome}», que esta extensão substitui, não parou; não troquei nada."
            )
    return ligadas


TETO_DE_UM_ARQUIVO_LEVADO = 128 * 1024 * 1024
TETO_DE_ENTRADAS_LEVADAS = 4096


def _levar_os_dados(lg: Lugares, manifesto: Manifesto, ids: Sequence[str],
                    na_volta: Sequence[str] = ()) -> list[Path]:
    levados: list[Path] = []
    nomes = [*manifesto.leva_dados,
             *(n for n in _dados_da_que_sai(lg, na_volta) if n not in manifesto.leva_dados)]
    try:
        for nome in nomes:
            destino = lg.dados / manifesto.id / nome
            if os.path.lexists(destino):
                continue
            for mod_id in ids:
                pasta = lg.dados / mod_id
                origem = pasta / nome
                if pasta.is_symlink() or origem.is_symlink() or not origem.exists():
                    continue
                _copiar_sem_seguir(origem, destino)
                levados.append(destino)
                break
    except (OSError, InstalacaoRecusadaError) as exc:
        for item in levados:
            tirar_da_caixa(item)
        motivo = exc.strerror if isinstance(exc, OSError) and exc.strerror else str(exc)
        raise InstalacaoRecusadaError(
            f"Os dados que «{manifesto.nome}» herda não passaram: {motivo}. "
            "Não troquei nada."
        ) from exc
    return levados


def _copiar_sem_seguir(origem: Path, destino: Path) -> None:
    destino.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    provisorio = Path(tempfile.mkdtemp(prefix=".levando-", dir=destino.parent))
    try:
        alvo = provisorio / destino.name
        _copiar_a_arvore(origem, alvo, [0])
        os.rename(alvo, destino)
    finally:
        shutil.rmtree(provisorio, ignore_errors=True)


def _copiar_a_arvore(origem: Path, alvo: Path, contas: list[int]) -> None:
    contas[0] += 1
    if contas[0] > TETO_DE_ENTRADAS_LEVADAS:
        raise InstalacaoRecusadaError("a pasta tem entradas demais")
    if origem.is_symlink():
        return
    if origem.is_dir():
        alvo.mkdir(mode=0o700)
        for filho in sorted(origem.iterdir()):
            _copiar_a_arvore(filho, alvo / filho.name, contas)
        return
    if not origem.is_file():
        return
    with open(origem, "rb", opener=abrir_sem_seguir) as lido:
        visto = os.fstat(lido.fileno())
        if visto.st_size > TETO_DE_UM_ARQUIVO_LEVADO:
            raise InstalacaoRecusadaError(f"«{origem.name}» é grande demais")
        modo = 0o700 if visto.st_mode & stat.S_IXUSR else 0o600
        with open(alvo, "xb", opener=abrir_sem_seguir) as novo:
            shutil.copyfileobj(lido, novo)
        os.chmod(alvo, modo)


def _levar_o_meu_css(lg: Lugares, manifesto: Manifesto, ids: Sequence[str]) -> None:
    destino = meu_css.caminho(manifesto.id, lg)
    if manifesto.opcao_do_css is None or destino.exists():
        return
    for mod_id in ids:
        dados = ler_ou_vazio(meu_css.caminho(mod_id, lg), meu_css.TAMANHO_MAXIMO)
        if dados:
            destino.parent.mkdir(parents=True, exist_ok=True)
            with contextlib.suppress(FileExistsError), open(
                    destino, "xb", opener=abrir_sem_seguir) as novo:
                novo.write(dados)
            return


def _mandar_embora(lg: Lugares, manifesto: Manifesto, ids: Sequence[str]) -> None:
    for mod_id in ids:
        restos = remover(mod_id, lugares=lg)
        if restos:
            raise InstalacaoRecusadaError(
                f"«{manifesto.nome}» foi instalada, mas «{mod_id}» não saiu por completo: "
                + "; ".join(restos)
            )


def _o_que_segura_a_atualizacao(
    lg: Lugares, anterior: Entrada, tipo: Origem, manifesto: Manifesto,
    a_substituir: Sequence[str] = (),
) -> str:
    ja_pedidas = aceitos_de(anterior)
    with contextlib.suppress(ManifestoRecusadoError):
        ja_pedidas += pedidos_do_sim(ler_manifesto(lg.codigo / anterior.id, exigir_api=False))
    novas = permissoes_novas(ja_pedidas, pedidos_do_sim(manifesto))
    if novas:
        return f"A versão {manifesto.versao} {'; '.join(_o_que_entrou(novas))}."
    if aviso_por_ver(anterior, manifesto):
        return f"A versão {manifesto.versao} traz outro aviso."
    if _preparo_novo(lg, anterior, manifesto):
        return f"A versão {manifesto.versao} traz um preparo novo.{_quando_de_novo(manifesto)}"
    if anterior.origem == "oficial" and tipo != "oficial":
        return f"A tag da versão {manifesto.versao} não confere com a chave oficial."
    if manifesto.preparar:
        return (f"A versão {manifesto.versao} roda o preparo de novo, fora da caixa."
                f"{_quando_de_novo(manifesto)}")
    if a_substituir:
        return _quem_toma_o_lugar(ler_registro(lg.registro), manifesto, a_substituir)
    return ""


def _quem_toma_o_lugar(registro: dict[str, Entrada], manifesto: Manifesto,
                       a_substituir: Sequence[str]) -> str:
    nomes = ", ".join(
        f"«{nome_na_frase(i, registro[i].nome if i in registro else '', manifesto.nome)}»"
        for i in a_substituir)
    return f"A versão {manifesto.versao} toma o lugar de {nomes}."


_O_QUE_ENTROU = (
    (PREFIXO_DO_COMANDO, "abre fora da caixa: {}"),
    (PREFIXO_DA_PORTA_DA_CASA, "alcança deste computador a porta {}"),
    (PREFIXO_DA_PORTA_PARA_A_CASA, "abre aos programas deste computador a porta {}"),
    (PREFIXO_DO_FIXADOR, "fixa o Proton dos jogos com: {}"),
    (PREFIXO_DO_APLICADOR, "escreve no arquivo de configuração de cada jogo com: {}"),
    (PREFIXO_DA_FONTE, "alcança na pasta pessoal: {}"),
    (PREFIXO_DA_PASTA_DO_PROCESSO, "lê e escreve na pasta pessoal: {}"),
    (PREFIXO_DOS_ATALHOS, "põe no menu de aplicativos o atalho de cada jogo instalado"),
)


def _o_que_entrou(novas: Sequence[str]) -> list[str]:
    trechos: list[str] = []
    restam = list(novas)
    for prefixo, molde in _O_QUE_ENTROU:
        deste = [n.removeprefix(prefixo) for n in restam if n.startswith(prefixo)]
        restam = [n for n in restam if not n.startswith(prefixo)]
        if deste:
            trechos.append(molde.format(", ".join(deste)))
    return ([f"pede {', '.join(restam)}"] if restam else []) + trechos


def _marcar_a_espera(lg: Lugares, manifesto: Manifesto, commit: str, motivo: str,
                     mod_id: str = "") -> Entrada:
    def _marca(registro: dict[str, Entrada]) -> Entrada:
        entrada = registro[mod_id or manifesto.id]
        entrada.versao_esperando = manifesto.versao
        entrada.commit_esperando = commit
        entrada.motivo_da_espera = motivo
        entrada.hefesto_da_recusa = ""
        return entrada

    return mudar_o_registro(lg, _marca)


def _marcar_a_recusa(lg: Lugares, mod_id: str, recusa: VersaoRecusadaError) -> None:
    def _marca(registro: dict[str, Entrada]) -> None:
        entrada = registro.get(mod_id)
        if entrada is None or entrada.origem == "local" or not recusa.commit:
            return
        entrada.versao_esperando = recusa.versao
        entrada.commit_esperando = recusa.commit
        entrada.motivo_da_espera = recusa.motivo_da_linha
        entrada.hefesto_da_recusa = versao_do_hefesto()

    mudar_o_registro(lg, _marca)


def _anotar_o_motivo(lg: Lugares, mod_id: str, motivo: str) -> None:
    def _anota(registro: dict[str, Entrada]) -> None:
        entrada = registro.get(mod_id)
        if entrada is not None:
            entrada.motivo_da_espera = motivo

    mudar_o_registro(lg, _anota)


def _religar_a_que_seguia(lg: Lugares, mod_id: str) -> None:
    def _religa(registro: dict[str, Entrada]) -> None:
        entrada = registro.get(mod_id)
        if entrada is not None and (not entrada.ligada or entrada.em_troca):
            entrada.ligada = True
            entrada.em_troca = ""

    mudar_o_registro(lg, _religa)


def _inicio_do_processo(pid: int) -> str:
    try:
        corpo = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="replace")
    except OSError:
        return ""
    campos = corpo.rpartition(")")[2].split()
    return campos[19] if len(campos) > 19 else ""


def troca_viva(entrada: Entrada) -> bool:
    pid, _, inicio = entrada.em_troca.partition(":")
    if not pid.isdigit() or int(pid) <= 1 or not _pid_vivo(int(pid)):
        return False
    return _inicio_do_processo(int(pid)) == inicio


def _marcar_a_troca(lg: Lugares, mod_id: str) -> str:
    marca = f"{os.getpid()}:{_inicio_do_processo(os.getpid())}"
    def _marca(registro: dict[str, Entrada]) -> None:
        registro[mod_id].em_troca = marca

    mudar_o_registro(lg, _marca)
    return marca


def _desfazer_a_troca(lg: Lugares, mod_id: str, marca: str, *, desligar: bool) -> None:
    def _desfaz(registro: dict[str, Entrada]) -> None:
        entrada = registro.get(mod_id)
        if entrada is None or entrada.em_troca != marca:
            return
        entrada.em_troca = ""
        entrada.ligada = entrada.ligada and not desligar

    with contextlib.suppress(InstalacaoRecusadaError, OSError):
        mudar_o_registro(lg, _desfaz)


def _guarda_do_codigo(final: Path) -> Path:
    return final.with_name(f".{final.name}.anterior")


def _apagar_a_pasta(pasta: Path) -> None:
    if pasta.is_symlink():
        with contextlib.suppress(OSError):
            pasta.unlink()
        return
    shutil.rmtree(pasta, ignore_errors=True)


def _trocar_o_codigo(nova: Path, final: Path) -> None:
    guarda = _guarda_do_codigo(final)
    if final.exists() or final.is_symlink():
        _apagar_a_pasta(guarda)
        final.rename(guarda)
    nova.rename(final)


def dar_por_provada(lg: Lugares, mod_id: str, commit: str) -> None:
    def _prova(registro: dict[str, Entrada]) -> None:
        entrada = registro.get(mod_id)
        if entrada is not None and entrada.em_prova and entrada.commit == commit:
            entrada.em_prova = False

    mudar_o_registro(lg, _prova)


def _o_aceite_cabe_na_de_antes(entrada: Entrada, manifesto: Manifesto) -> None:
    pedidos = pedidos_do_sim(manifesto)
    entrada.permissoes_aceitas = [p for p in entrada.permissoes_aceitas if p in pedidos]
    if entrada.aparelhos_aceitos is not None:
        entrada.aparelhos_aceitos = [
            a for a in entrada.aparelhos_aceitos if PREFIXO_DO_APARELHO + a in pedidos]
    if entrada.alcances_aceitos is not None:
        entrada.alcances_aceitos = [a for a in entrada.alcances_aceitos if a in pedidos]
    cobertos = aceitos_do_sim(
        entrada.permissoes_aceitas, entrada.aparelhos_aceitos, entrada.alcances_aceitos)
    if permissoes_novas(cobertos, pedidos):
        entrada.ligada = False


def _devolver_a_guardada(lg: Lugares, entrada: Entrada, motivo: str) -> None:
    final = lg.codigo / entrada.id
    guarda = _guarda_do_codigo(final)
    caida = final.with_name(f".{final.name}.caiu-{os.getpid()}-{time.monotonic_ns()}")
    final.rename(caida)
    try:
        guarda.rename(final)
    except OSError:
        caida.rename(final)
        raise
    _apagar_a_pasta(caida)
    entrada.versao_esperando = entrada.versao
    entrada.commit_esperando = entrada.commit
    entrada.motivo_da_espera = motivo
    entrada.hefesto_da_recusa = ""
    entrada.versao, entrada.commit = entrada.versao_anterior, entrada.commit_anterior
    entrada.versao_anterior = entrada.commit_anterior = ""
    guardado, entrada.aceite_anterior = entrada.aceite_anterior, None
    if guardado is not None:
        for campo, valor in guardado.model_dump().items():
            if valor is not None or campo not in ("origem", "endereco"):
                setattr(entrada, campo, valor)
    entrada.em_prova = False
    entrada.instalada_em = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    with contextlib.suppress(ManifestoRecusadoError):
        manifesto = ler_manifesto(final, exigir_api=False)
        entrada.nome = manifesto.nome
        if guardado is None:
            _o_aceite_cabe_na_de_antes(entrada, manifesto)
        _religar_a_que_esperava_o_sim(entrada, manifesto)


def _religar_a_que_esperava_o_sim(entrada: Entrada, manifesto: Manifesto) -> None:
    if entrada.ligada or not entrada.espera_o_sim:
        return
    if permissoes_novas(aceitos_de(entrada), pedidos_do_sim(manifesto)) or aviso_por_ver(
            entrada, manifesto):
        return
    if manifesto.preparar and manifesto.preparar != entrada.preparo_aceito:
        return
    entrada.ligada = True
    entrada.espera_o_sim = False


def _anotar_a_volta(lg: Lugares, mod_id: str, *, por: str = "") -> None:
    final = lg.codigo / mod_id
    anotar_o_gesto(lg, "voltar", [mod_id], tocados=[final, _guarda_do_codigo(final), lg.registro],
                   por=por)


def voltar_para_a_anterior(lg: Lugares, mod_id: str, commit: str) -> Entrada | None:
    def _volta(registro: dict[str, Entrada]) -> Entrada | None:
        entrada = registro.get(mod_id)
        guarda = _guarda_do_codigo(lg.codigo / mod_id)
        if (entrada is None or entrada.commit != commit or not entrada.em_prova
                or entrada.em_troca or not entrada.versao_anterior or not guarda.is_dir()):
            return None
        _anotar_a_volta(lg, mod_id)
        _devolver_a_guardada(lg, entrada, (
            f"A versão {entrada.versao} caiu ao abrir; voltou para a {entrada.versao_anterior}."))
        return entrada

    with _a_vez_do_codigo(mod_id, lg, f"A versão de antes de «{mod_id}» não voltou"):
        return mudar_o_registro(lg, _volta)


def voltar(mod_id: str, *, lugares: Lugares | None = None, por: str = "") -> Entrada:
    lg = lugares or Lugares.do_xdg()
    _conferir_id(mod_id)

    def _tem_para_onde(entrada: Entrada | None, marca: str = "") -> Entrada:
        if entrada is None:
            raise InstalacaoRecusadaError(f"«{mod_id}» não está instalada.")
        if entrada.em_troca != marca and troca_viva(entrada):
            raise InstalacaoRecusadaError(f"«{entrada.nome}» está em troca; tente de novo.")
        if not entrada.versao_anterior or not _guarda_do_codigo(lg.codigo / mod_id).is_dir():
            raise InstalacaoRecusadaError(
                f"«{entrada.nome}» não tem versão de antes para voltar.")
        return entrada

    entrada = _tem_para_onde(ler_registro(lg.registro).get(mod_id))
    _anotar_a_volta(lg, mod_id, por=por)
    marca = _marcar_a_troca(lg, mod_id) if entrada.ligada else ""
    try:
        if marca and not esperar_parar(mod_id, lugares=lg):
            raise InstalacaoRecusadaError(
                f"A versão de «{entrada.nome}» não parou; não voltei.")

        def _volta(registro: dict[str, Entrada]) -> Entrada:
            atual = _tem_para_onde(registro.get(mod_id), marca)
            _devolver_a_guardada(lg, atual, (
                f"Voltou da versão {atual.versao} para a {atual.versao_anterior}."))
            if marca and atual.em_troca == marca:
                atual.em_troca = ""
            return atual

        with _a_vez_do_codigo(mod_id, lg, f"A versão de antes de «{entrada.nome}» não voltou"):
            return mudar_o_registro(lg, _volta)
    finally:
        if marca:
            _desfazer_a_troca(lg, mod_id, marca, desligar=False)


def atualizar(
    mod_id: str,
    *,
    ref: str | None = None,
    lugares: Lugares | None = None,
    chaves: Sequence[str] = CHAVES_OFICIAIS,
    sozinha: bool = False,
) -> Resultado:
    lg = lugares or Lugares.do_xdg()
    entrada = ler_registro(lg.registro).get(_conferir_id(mod_id))
    if entrada is None:
        raise InstalacaoRecusadaError(f"«{mod_id}» não está instalada.")
    if sozinha and entrada.origem == "local":
        raise InstalacaoRecusadaError(
            f"«{entrada.nome}» veio de uma pasta e não se atualiza sozinha."
        )
    try:
        return instalar(
            entrada.endereco,
            ref=None if entrada.origem == "local" else (ref or entrada.ref),
            lugares=lg,
            chaves=chaves,
            sozinha=sozinha,
        )
    except VersaoRecusadaError as exc:
        _marcar_a_recusa(lg, entrada.id, exc)
        raise


def commit_novo(entrada: Entrada, *, lugares: Lugares | None = None) -> str | None:
    if entrada.origem == "local":
        return None
    try:
        conferir_a_cifra(entrada.endereco)
    except InstalacaoRecusadaError as exc:
        _anotar_o_motivo(lugares or Lugares.do_xdg(), entrada.id, exc.frase)
        return None
    resposta = perguntar_ao_remoto(entrada.endereco, entrada.ref)
    if not resposta.commit:
        if not resposta.respondeu:
            raise SemRespostaDoGitError(
                f"O git não respondeu sobre «{entrada.nome}».", resposta.motivo)
        raise InstalacaoRecusadaError(f"«{entrada.nome}»: {resposta.motivo}.")
    if resposta.commit == entrada.commit or (
            resposta.commit == entrada.commit_esperando
            and entrada.hefesto_da_recusa in ("", versao_do_hefesto())):
        return None
    return resposta.commit


def manifesto_instalado(mod_id: str, *, lugares: Lugares | None = None) -> Manifesto:
    lg = lugares or Lugares.do_xdg()
    try:
        return ler_manifesto(lg.codigo / _conferir_id(mod_id), exigir_api=False)
    except ManifestoRecusadoError as exc:
        raise InstalacaoRecusadaError(exc.frase) from exc


def ligar(
    mod_id: str,
    *,
    permissoes_vistas: Sequence[str],
    aviso_visto: str = "",
    lugares: Lugares | None = None,
    por: str = "",
) -> Entrada:
    lg = lugares or Lugares.do_xdg()
    with _a_vez_do_codigo(_conferir_id(mod_id), lg, f"«{mod_id}» não foi ligada"):
        entrada = _ligar(mod_id, permissoes_vistas, aviso_visto, lg, por)
    _atalhos_de_menu("manter_da_extensao", mod_id, lg)
    return entrada


def _ligar(mod_id: str, permissoes_vistas: Sequence[str], aviso_visto: str, lg: Lugares,
           por: str) -> Entrada:
    entrada = ler_registro(lg.registro).get(mod_id)
    if entrada is None:
        raise InstalacaoRecusadaError(f"«{mod_id}» não está instalada.")
    try:
        manifesto = ler_manifesto(lg.codigo / mod_id)
    except ManifestoRecusadoError as exc:
        raise InstalacaoRecusadaError(exc.frase) from exc
    if set(permissoes_vistas) != set(pedidos_do_sim(manifesto)):
        raise InstalacaoRecusadaError(
            f"«{manifesto.nome}» pede outras permissões do que as que você viu; "
            "veja de novo antes de ligar."
        )
    if aviso_por_ver(entrada, manifesto) and aviso_visto != manifesto.aviso:
        raise AvisoParaVerError(manifesto.nome, manifesto.aviso)
    _conferir_o_tema(manifesto, lg.codigo / mod_id)
    anotar_o_gesto(lg, "ligar", [mod_id], por=por)
    entrada.permissoes_aceitas = list(manifesto.permissoes)
    entrada.aparelhos_aceitos = aparelhos_do_sim(manifesto)
    entrada.alcances_aceitos = alcances_do_sim(manifesto)
    entrada.aviso_aceito = manifesto.aviso
    if manifesto.preparar and entrada.preparada_em != entrada.instalada_em:
        _rodar_o_preparo_aceito(lg, manifesto, entrada)
        if entrada.motivo_do_preparo:
            _gravar_o_ligar(lg, entrada)
            raise InstalacaoRecusadaError(entrada.motivo_do_preparo)
    entrada.ligada = True
    entrada.espera_o_sim = False
    entrada.ligada_em = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    _gravar_o_ligar(lg, entrada)
    return entrada


def _atalhos_de_menu(gesto: str, mod_id: str, lg: Lugares) -> None:
    try:
        from hefesto_dualsense4unix.integrations import atalhos_dos_lancadores

        getattr(atalhos_dos_lancadores, gesto)(mod_id, lugares=lg)
    except Exception as exc:
        logger.warning("mods_atalhos_de_menu_nao_mantidos", mod=mod_id, gesto=gesto, err=str(exc))


_CAMPOS_DO_LIGAR = (
    "permissoes_aceitas", "aparelhos_aceitos", "alcances_aceitos", "aviso_aceito",
    "preparo_aceito", "desfazer_aceito", *_CAMPOS_DO_PREPARO, "ligada", "espera_o_sim", "ligada_em",
)


def _gravar_o_ligar(lg: Lugares, feita: Entrada) -> None:
    def _leva(registro: dict[str, Entrada]) -> None:
        atual = registro.get(feita.id)
        if atual is None:
            raise InstalacaoRecusadaError(f"«{feita.id}» não está instalada.")
        if (atual.commit, atual.instalada_em) != (feita.commit, feita.instalada_em):
            raise InstalacaoRecusadaError(
                f"«{feita.nome}» mudou enquanto ligava; veja de novo antes de ligar.")
        for campo in _CAMPOS_DO_LIGAR:
            setattr(atual, campo, copy.deepcopy(getattr(feita, campo)))

    mudar_o_registro(lg, _leva)


def _conferir_o_tema(manifesto: Manifesto, pasta: Path) -> None:
    if "tema" not in manifesto.tipos or not manifesto.tema:
        return
    from hefesto_dualsense4unix.mods import tema

    try:
        tema.conferir_o_bloco(manifesto.tema, pasta)
    except tema.TemaRecusadoError as exc:
        raise InstalacaoRecusadaError(
            f"O tema de «{manifesto.nome}» não liga. {exc.frase}") from exc


def desligar(mod_id: str, *, lugares: Lugares | None = None, por: str = "") -> Entrada:
    lg = lugares or Lugares.do_xdg()
    _conferir_id(mod_id)

    def _desliga(registro: dict[str, Entrada]) -> Entrada:
        entrada = registro.get(mod_id)
        if entrada is None:
            raise InstalacaoRecusadaError(f"«{mod_id}» não está instalada.")
        if entrada.ligada:
            anotar_o_gesto(lg, "desligar", [mod_id], por=por)
            entrada.ligada = False
        return entrada

    desligada = mudar_o_registro(lg, _desliga)
    _atalhos_de_menu("tirar_da_extensao", mod_id, lg)
    return desligada


def rodar_sem_caixa(mod_id: str, sim: bool, *, lugares: Lugares | None = None) -> Entrada:
    lg = lugares or Lugares.do_xdg()
    _conferir_id(mod_id)

    def _muda(registro: dict[str, Entrada]) -> Entrada:
        entrada = registro.get(mod_id)
        if entrada is None:
            raise InstalacaoRecusadaError(f"«{mod_id}» não está instalada.")
        if entrada.sem_caixa != sim:
            anotar_o_gesto(lg, "sem-caixa" if sim else "com-caixa", [mod_id],
                           tocados=[lg.registro])
            entrada.sem_caixa = sim
        return entrada

    return mudar_o_registro(lg, _muda)


def _pid_vivo(pid: int) -> bool:
    return pid_vivo(pid)


def _e_da_modificacao(pid: int, mod_id: str) -> bool:
    try:
        ambiente = Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return False
    return f"HEFESTO_MOD_ID={mod_id}".encode() in ambiente.split(b"\0")


def esperar_parar(
    mod_id: str, *, lugares: Lugares | None = None, prazo: float = PRAZO_PARA_PARAR_S
) -> bool:
    lg = lugares or Lugares.do_xdg()
    limite = time.monotonic() + prazo
    pid: int | None = None
    while True:
        linha = ler_estado(lg.estado).get(mod_id, {})
        valor = linha.get("pid")
        pid = valor if isinstance(valor, int) and valor > 1 else None
        if pid is None or not _pid_vivo(pid) or linha.get("estado") not in _ESTADOS_VIVOS:
            return True
        if time.monotonic() >= limite:
            break
        time.sleep(CADENCIA_DA_ESPERA_S)
    if not _e_da_modificacao(pid, mod_id):
        return not _pid_vivo(pid)
    for sinal, espera in SINAIS_DO_FIM:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, sinal)
        fim = time.monotonic() + espera
        while time.monotonic() < fim:
            if not _pid_vivo(pid):
                return True
            time.sleep(CADENCIA_DA_ESPERA_S)
    return not _pid_vivo(pid)


def _apagar_o_codigo(lg: Lugares, mod_id: str) -> None:
    shutil.rmtree(lg.codigo / mod_id, ignore_errors=True)
    _apagar_a_pasta(_guarda_do_codigo(lg.codigo / mod_id))


def _apagar_a_pasta_ou_o_link(pasta: Path) -> None:
    if pasta.is_symlink() or (os.path.lexists(pasta) and not pasta.is_dir()):
        with contextlib.suppress(OSError):
            pasta.unlink()
        return
    shutil.rmtree(pasta, ignore_errors=True)


def _apagar_os_dados(lg: Lugares, mod_id: str) -> None:
    pasta = pasta_da_pessoa(mod_id, lg)
    shutil.rmtree(lg.pasta_do_diario(mod_id), ignore_errors=True)
    _apagar_a_pasta_ou_o_link(lg.dados / mod_id)
    if pasta.is_symlink() or not pasta.is_dir():
        _apagar_a_pasta_ou_o_link(pasta)
        return
    for item in pasta.iterdir():
        if item.name == meu_css.NOME_DO_ARQUIVO:
            continue
        if item.is_dir() and not item.is_symlink():
            shutil.rmtree(item, ignore_errors=True)
        else:
            with contextlib.suppress(OSError):
                item.unlink()
    if not any(pasta.iterdir()):
        with contextlib.suppress(OSError):
            pasta.rmdir()


def o_css_que_fica(mod_id: str, *, lugares: Lugares | None = None) -> Path | None:
    alvo = meu_css.caminho(mod_id, lugares or Lugares.do_xdg())
    return alvo if alvo.exists() or alvo.is_symlink() else None


def _tirar_do_registro(lg: Lugares, mod_id: str) -> None:
    mudar_o_registro(lg, lambda registro: registro.pop(mod_id, None))


def _so_o_css_da_pessoa(pasta: Path) -> bool:
    if pasta.is_symlink() or not pasta.is_dir():
        return False
    return [item.name for item in pasta.iterdir()] == [meu_css.NOME_DO_ARQUIVO]


def conferir_remocao(mod_id: str, *, lugares: Lugares | None = None) -> list[str]:
    lg = lugares or Lugares.do_xdg()
    restos: list[str] = []
    da_pessoa = lg.da_pessoa / mod_id
    for pasta in (lg.codigo / mod_id, _guarda_do_codigo(lg.codigo / mod_id), lg.dados / mod_id,
                  da_pessoa, lg.pasta_do_diario(mod_id)):
        if pasta.exists() or pasta.is_symlink():
            if pasta == da_pessoa and _so_o_css_da_pessoa(pasta):
                continue
            restos.append(str(pasta))
    if mod_id in ler_registro(lg.registro):
        restos.append(f"{lg.registro} (a linha «{mod_id}»)")
    return restos


def _o_desfazer_da_remocao(
    lg: Lugares, mod_id: str, avisar: Callable[[str], None] | None = None
) -> str:
    entrada = ler_registro(lg.registro).get(mod_id)
    if entrada is None or not entrada.preparo_aceito:
        return ""
    try:
        manifesto = ler_manifesto(lg.codigo / mod_id, exigir_api=False)
    except (ManifestoRecusadoError, OSError):
        return ""
    if not manifesto.desfazer:
        return ""
    if manifesto.desfazer != entrada.desfazer_aceito:
        frase = f"O comando de desfazer de «{manifesto.nome}» não rodou: não foi aceito."
        logger.warning("mods_desfazer_nao_aceito", mod=mod_id)
        anotar_o_gesto(lg, "desfazer-nao-aceito", [mod_id], tocados=[])
        if avisar is not None:
            avisar(frase)
        return ""
    return _desfazer(lg, manifesto)


def remover(
    mod_id: str, *, lugares: Lugares | None = None, prazo: float = PRAZO_PARA_PARAR_S,
    avisar: Callable[[str], None] | None = None,
) -> list[str]:
    lg = lugares or Lugares.do_xdg()
    _conferir_id(mod_id)
    if not conferir_remocao(mod_id, lugares=lg):
        raise InstalacaoRecusadaError(f"«{mod_id}» não está instalada.")
    anotar_o_gesto(lg, "remover", [mod_id])
    if mod_id in ler_registro(lg.registro):
        desligar(mod_id, lugares=lg)
    if not esperar_parar(mod_id, lugares=lg, prazo=prazo):
        return [f"o processo de «{mod_id}» não parou"]
    with _a_vez_do_codigo(mod_id, lg, f"«{mod_id}» ficou instalada e desligada"):
        motivo = _o_desfazer_da_remocao(lg, mod_id, avisar)
        if motivo:
            return [f"{motivo} A extensão ficou instalada e desligada"]
        _atalhos_de_menu("tirar_da_extensao", mod_id, lg)
        _apagar_o_codigo(lg, mod_id)
        _apagar_os_dados(lg, mod_id)
        _tirar_do_registro(lg, mod_id)
        for de in get_args(DeQueAVez):
            lugar_da_vez(mod_id, lg, de).unlink(missing_ok=True)
    return conferir_remocao(mod_id, lugares=lg)


__all__ = [
    "CHAVES_OFICIAIS",
    "DIARIO_DOS_GESTOS",
    "DIARIO_DO_DESFAZER",
    "DIARIO_DO_PREPARO",
    "INTERVALO_DA_ATUALIZACAO_S",
    "LISTA_DE_QUEM_ASSINA",
    "ONDE_DO_GESTO",
    "PACOTE",
    "PRAZO_DO_PREPARO_S",
    "PRAZO_PARA_PARAR_S",
    "SHARE_DO_SISTEMA",
    "AvisoParaVerError",
    "Entrada",
    "InstalacaoRecusadaError",
    "LinhaDoDiario",
    "Lugares",
    "RespostaDoRemoto",
    "Resultado",
    "SemRespostaDoGitError",
    "VersaoRecusadaError",
    "a_vez_da_extensao",
    "aceitos_de",
    "acompanha_o_preparo",
    "anotar_o_gesto",
    "atualizar",
    "aviso_por_ver",
    "bases_do_pacote",
    "chaves_da_lista",
    "commit_novo",
    "conferir_a_cifra",
    "conferir_remocao",
    "dar_as_opcoes_por_preparadas",
    "dar_por_provada",
    "desligar",
    "esperar_parar",
    "frase_do_preparo",
    "gravar_na_caixa",
    "gravar_registro",
    "instalar",
    "ler_estado",
    "ler_o_diario_da_extensao",
    "ler_registro",
    "ligar",
    "lugar_da_vez",
    "manifesto_instalado",
    "mesma_origem",
    "migrar_os_alcances",
    "migrar_os_aparelhos",
    "mudar_o_registro",
    "nome_na_frase",
    "o_css_que_fica",
    "origem_da_tag",
    "pede_o_preparo",
    "perguntar_ao_remoto",
    "quando_foi_o_gesto",
    "refazer_o_preparo",
    "remover",
    "rodar_sem_caixa",
    "tirar_da_caixa",
    "troca_viva",
    "voltar",
    "voltar_para_a_anterior",
]
