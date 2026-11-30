"""A Steam que mora numa caixa (Flatpak ou Snap): a casa da caixa e o que o Hefesto leva.

Dentro da caixa o ``$HOME`` do atalho é a casa da própria caixa
(``~/.var/app/com.valvesoftware.Steam`` no Flatpak, ``~/snap/steam/common`` no Snap), e o
serviço só aparece onde a caixa o deixa entrar. O Flatpak recebe por override só a porta da caixa
(``xdg-run/<produto>/caixa``, o ambiente do lançamento e nada mais); o Snap estrito só alcança o
serviço quando o perfil do AppArmor o cita, e sem isso o Hefesto não entra nos jogos do Snap nem
fixa o Proton: a frase :data:`FRASE_DO_SNAP` diz isso, sem prometer.

Módulo 100% stdlib: o ``steam_launch_options`` o executa solto (install e uninstall).
"""
from __future__ import annotations

import contextlib
import errno
import fnmatch
import functools
import os
import secrets
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@functools.cache
def _log() -> Any:
    """O logger do módulo, pedido ao adaptador dos avulsos só no primeiro evento."""
    try:
        from .logger_do_avulso import get_logger
    except ImportError:  # pragma: no cover
        from logger_do_avulso import get_logger  # type: ignore[no-redef]
    return get_logger(__name__)


FLATPAK_ID = "com.valvesoftware.Steam"

TIPO_FLATPAK = "Flatpak"
TIPO_SNAP = "Snap"

CASAS_RELATIVAS = (
    (TIPO_FLATPAK, f".var/app/{FLATPAK_ID}"),
    (TIPO_SNAP, "snap/steam/common"),
)

SOQUETE_DO_SERVICO = "xdg-run/hefesto-dualsense4unix/caixa"

SOQUETE_DE_ANTES = "xdg-run/hefesto-dualsense4unix"

PASTA_DOS_OVERRIDES = ".local/share/flatpak/overrides"

PERFIS_DO_SNAP = Path("/var/lib/snapd/apparmor/profiles")

ENV_DOS_PERFIS_DO_SNAP = "HEFESTO_PERFIS_DO_SNAP"

NOME_DO_PRODUTO = "hefesto-dualsense4unix"

BIN_RELATIVO = f".local/share/{NOME_DO_PRODUTO}/bin"

ESTADO_RELATIVO = f".local/state/{NOME_DO_PRODUTO}"

AMBIENTE_RELATIVO = f"{ESTADO_RELATIVO}/launch_env"

FRASE_DO_SNAP = (
    "A Steam do Snap não deixa o Hefesto entrar nos jogos nem fixar o Proton. "
    "Com a Steam do Flatpak ou do sistema, tudo funciona."
)

ROTULO_DO_SNAP = "Snap: jogos sem o Hefesto"

_OK = "[ OK ]"
_WARN = "[WARN]"


@dataclass(frozen=True)
class Caixa:
    """Uma Steam em caixa: ``lar`` é o do sistema; ``casa``, o que a caixa vê como ``$HOME``."""

    tipo: str
    lar: Path
    casa: Path
    deixa: bool

    @property
    def raiz(self) -> Path:
        return self.casa / ".steam/steam"

    @property
    def bin(self) -> Path:
        return self.casa / BIN_RELATIVO

    @property
    def ambiente(self) -> Path:
        return self.casa / AMBIENTE_RELATIVO

    @property
    def override(self) -> Path:
        return self.lar / PASTA_DOS_OVERRIDES / FLATPAK_ID


def perfis_do_snap() -> Path:
    """A pasta dos perfis do AppArmor do snapd; ``HEFESTO_PERFIS_DO_SNAP`` a troca (ensaio)."""
    ambiente = os.environ.get(ENV_DOS_PERFIS_DO_SNAP, "").strip()
    return Path(ambiente) if ambiente else PERFIS_DO_SNAP


def _o_snap_deixa(perfis: Path | None = None) -> bool:
    """O perfil do Snap da Steam cita o serviço? Sem perfil legível, não deixa."""
    pasta = perfis if perfis is not None else perfis_do_snap()
    try:
        arquivos = sorted(pasta.glob("snap.steam.*"))
    except OSError:
        return False
    for arquivo in arquivos:
        try:
            if NOME_DO_PRODUTO in arquivo.read_text(encoding="utf-8", errors="replace"):
                return True
        except OSError as erro:
            _log().debug("perfil_do_snap_ilegivel", arquivo=str(arquivo), err=str(erro))
    return False


def _caixa(tipo: str, lar: Path, casa: Path, perfis: Path | None) -> Caixa:
    deixa = True if tipo == TIPO_FLATPAK else _o_snap_deixa(perfis)
    return Caixa(tipo, lar, casa, deixa)


def caixas(home: Path | None = None, perfis: Path | None = None) -> tuple[Caixa, ...]:
    """As Steams em caixa que existem neste ``home``, a do Flatpak primeiro."""
    lar = home or Path.home()
    achadas: list[Caixa] = []
    for tipo, relativo in CASAS_RELATIVAS:
        casa = lar / relativo
        if (casa / ".steam/steam").is_dir():
            achadas.append(_caixa(tipo, lar, casa, perfis))
    return tuple(achadas)


def caixa_do_vdf(vdf: Path, perfis: Path | None = None) -> Caixa | None:
    """A caixa a que este ``localconfig.vdf`` pertence, pelo caminho; ``None`` fora de caixa."""
    texto = str(vdf)
    for tipo, relativo in CASAS_RELATIVAS:
        marca = "/" + relativo + "/"
        achado = texto.find(marca)
        if achado >= 0:
            lar = Path(texto[:achado] or "/")
            return _caixa(tipo, lar, lar / relativo, perfis)
    return None


def mora_na_caixa(caminho: Path) -> bool:
    """True quando ``caminho``, como está ou resolvido, mora na casa de uma Steam em caixa.

    O que mora ali é escrito pela Steam e pelos jogos da caixa: o host não lê dali o que executa.
    """
    for texto in (str(caminho), os.path.realpath(caminho)):
        com_barra = texto.rstrip("/") + "/"
        if any("/" + relativo + "/" in com_barra for _tipo, relativo in CASAS_RELATIVAS):
            return True
    return False


def a_caixa_recusa(vdf: Path) -> bool:
    """True quando o vdf é de uma caixa que não deixa o Hefesto entrar (o Snap sem o perfil)."""
    caixa = caixa_do_vdf(vdf)
    return caixa is not None and not caixa.deixa


def frase_de_quem_recusa(home: Path | None = None) -> str:
    """A frase da caixa que não deixa, ou ``""`` quando nenhuma Steam em caixa recusa."""
    return FRASE_DO_SNAP if any(not c.deixa for c in caixas(home)) else ""


_FLAGS_DA_PASTA = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _pasta_sob(ancora: Path, relativo: str | Path, *, criar: bool) -> int:
    """O descritor de ``ancora/relativo``, sem cruzar link em nenhum passo abaixo da âncora.

    A âncora é do host e se abre como está. Cada componente abaixo da âncora nasce ``0700`` (com
    ``criar``) e se abre por ``O_NOFOLLOW``: o link que a caixa plantar levanta ``OSError`` em vez
    de levar a escrita ou a remoção para fora da caixa. Quem chama fecha o descritor.
    """
    if criar:
        ancora.mkdir(parents=True, exist_ok=True)
    fd = os.open(ancora, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for parte in Path(relativo).parts:
            if parte in (".", "..") or "/" in parte:
                raise OSError(errno.EINVAL, "componente fora da casa", parte)
            if criar:
                with contextlib.suppress(FileExistsError):
                    os.mkdir(parte, 0o700, dir_fd=fd)
            filho = os.open(parte, _FLAGS_DA_PASTA, dir_fd=fd)
            os.close(fd)
            fd = filho
    except BaseException:
        os.close(fd)
        raise
    return fd


def _ler_sob(ancora: Path, relativo: Path) -> bytes | None:
    """O conteúdo do arquivo comum ``ancora/relativo`` sem seguir link; ``None`` se não há."""
    try:
        pasta = _pasta_sob(ancora, relativo.parent, criar=False)
        try:
            fd = os.open(relativo.name,
                         os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=pasta)
        finally:
            os.close(pasta)
        with os.fdopen(fd, "rb") as arquivo:
            if not stat.S_ISREG(os.fstat(arquivo.fileno()).st_mode):
                return None
            return arquivo.read()
    except OSError as erro:
        _log().debug("caixa_sem_copia_legivel", relativo=str(relativo), err=str(erro))
        return None


def _atomico(ancora: Path, relativo: Path, conteudo: bytes, modo: int | None = None) -> None:
    """Grava ``ancora/relativo`` por troca atômica, sem seguir link nas pastas nem no arquivo.

    O temporário tem nome aleatório e nasce por ``O_CREAT|O_EXCL|O_NOFOLLOW``; o modo vai pelo
    descritor (``0600`` sem ``modo``) e a troca é relativa à pasta aberta.
    """
    pasta = _pasta_sob(ancora, relativo.parent, criar=True)
    try:
        temporario = f".{relativo.name}.{secrets.token_hex(8)}.tmp-hefesto"
        fd = os.open(temporario,
                     os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o600, dir_fd=pasta)
        try:
            with os.fdopen(fd, "wb") as arquivo:
                arquivo.write(conteudo)
                arquivo.flush()
                os.fchmod(arquivo.fileno(), 0o600 if modo is None else modo)
            os.replace(temporario, relativo.name, src_dir_fd=pasta, dst_dir_fd=pasta)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporario, dir_fd=pasta)
            raise
    finally:
        os.close(pasta)


def levar_o_wrapper(caixa: Caixa) -> list[Path]:
    """Copia o ``bin`` do Hefesto do lar para a casa da caixa; devolve o que escreveu."""
    origem = caixa.lar / BIN_RELATIVO
    escritos: list[Path] = []
    if origem.is_dir():
        for arquivo in sorted(origem.iterdir()):
            if not arquivo.is_file() or arquivo.is_symlink():
                continue
            relativo = Path(BIN_RELATIVO) / arquivo.name
            conteudo = arquivo.read_bytes()
            if _ler_sob(caixa.casa, relativo) == conteudo:
                continue
            _atomico(caixa.casa, relativo, conteudo, arquivo.stat().st_mode & 0o777)
            escritos.append(caixa.casa / relativo)
    os.close(_pasta_sob(caixa.casa, AMBIENTE_RELATIVO, criar=True))
    return escritos


def _linhas_do_override(caixa: Caixa) -> list[str]:
    try:
        return caixa.override.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def _indice_da_secao(linhas: list[str], secao: str) -> int:
    for i, linha in enumerate(linhas):
        if linha.strip() == f"[{secao}]":
            return i
    return -1


def _fim_da_secao(linhas: list[str], inicio: int) -> int:
    for i in range(inicio + 1, len(linhas)):
        if linhas[i].strip().startswith("["):
            return i
    return len(linhas)


def _itens(valor: str) -> list[str]:
    return [x for x in valor.split(";") if x]


def _gravar_o_override(caixa: Caixa, conteudo: bytes) -> None:
    _atomico(caixa.override.parent, Path(caixa.override.name), conteudo)


def _itens_do_contexto(linhas: list[str]) -> list[str]:
    inicio = _indice_da_secao(linhas, "Context")
    if inicio < 0:
        return []
    itens: list[str] = []
    for linha in linhas[inicio + 1:_fim_da_secao(linhas, inicio)]:
        chave, _, valor = linha.partition("=")
        if chave.strip() == "filesystems":
            itens.extend(_itens(valor.strip()))
    return itens


def o_soquete_esta_no_override(caixa: Caixa) -> bool:
    """O override do Flatpak dá a porta da caixa, sem a pasta inteira que se dava antes?"""
    itens = _itens_do_contexto(_linhas_do_override(caixa))
    return SOQUETE_DO_SERVICO in itens and SOQUETE_DE_ANTES not in itens


def _trocar_os_itens(linhas: list[str], tirar: set[str], por: str | None) -> list[str]:
    inicio = _indice_da_secao(linhas, "Context")
    if inicio < 0:
        if por is None:
            return linhas
        linhas = linhas + (["[Context]"] if not linhas else ["", "[Context]"])
        inicio = len(linhas) - 1
    fim = _fim_da_secao(linhas, inicio)
    for i in range(inicio + 1, fim):
        chave, _, valor = linhas[i].partition("=")
        if chave.strip() != "filesystems":
            continue
        itens = [x for x in _itens(valor.strip()) if x not in tirar]
        if por is not None and por not in itens:
            itens.append(por)
        if itens:
            linhas[i] = "filesystems=" + ";".join(itens) + ";"
        else:
            del linhas[i]
        break
    else:
        if por is not None:
            linhas.insert(fim, f"filesystems={por};")
    secao = _indice_da_secao(linhas, "Context")
    if secao >= 0 and not any(
        x.strip() for x in linhas[secao + 1:_fim_da_secao(linhas, secao)]
    ):
        del linhas[secao]
    return linhas


def dar_o_soquete(caixa: Caixa) -> bool:
    """Põe ``filesystems=xdg-run/hefesto-dualsense4unix/caixa`` no override do Flatpak.

    Tira a pasta inteira que versões antigas davam (:data:`SOQUETE_DE_ANTES`) e deixa o resto
    intacto. Só o Flatpak: o Snap não tem override. Devolve True quando escreveu.
    """
    if caixa.tipo != TIPO_FLATPAK or o_soquete_esta_no_override(caixa):
        return False
    linhas = _trocar_os_itens(_linhas_do_override(caixa), {SOQUETE_DE_ANTES}, SOQUETE_DO_SERVICO)
    _gravar_o_override(caixa, ("\n".join(linhas).strip("\n") + "\n").encode("utf-8"))
    return True


def tirar_o_soquete(caixa: Caixa) -> bool:
    """Desfaz :func:`dar_o_soquete` (e o item de antes): o arquivo some se ficar vazio."""
    if caixa.tipo != TIPO_FLATPAK:
        return False
    linhas = _linhas_do_override(caixa)
    nossos = {SOQUETE_DO_SERVICO, SOQUETE_DE_ANTES}
    if not nossos & set(_itens_do_contexto(linhas)):
        return False
    linhas = _trocar_os_itens(linhas, nossos, None)
    if not any(x.strip() for x in linhas):
        caixa.override.unlink(missing_ok=True)
        return True
    _gravar_o_override(caixa, ("\n".join(linhas).strip("\n") + "\n").encode("utf-8"))
    return True


def preparar(caixa: Caixa) -> list[str]:
    """Deixa a caixa pronta: o wrapper na casa da caixa e, no Flatpak, o soquete."""
    feitos: list[str] = []
    for escrito in levar_o_wrapper(caixa):
        feitos.append(str(escrito))
    if dar_o_soquete(caixa):
        feitos.append(str(caixa.override))
    return feitos


def _apagar_a_arvore(pai: int, nome: str) -> None:
    """Apaga a pasta ``nome`` de ``pai`` caminhando por descritor: link se apaga, nunca se segue."""
    fd = os.open(nome, _FLAGS_DA_PASTA, dir_fd=pai)
    try:
        for filho in os.listdir(fd):
            if stat.S_ISDIR(os.stat(filho, dir_fd=fd, follow_symlinks=False).st_mode):
                _apagar_a_arvore(fd, filho)
            else:
                os.unlink(filho, dir_fd=fd)
    finally:
        os.close(fd)
    os.rmdir(nome, dir_fd=pai)


def recolher(caixa: Caixa) -> list[str]:
    """O inverso de :func:`preparar` (uninstall): o que o Hefesto pôs na caixa sai; o resto fica.

    A remoção caminha por descritor a partir da casa e recusa (``OSError``, depois de tirar o
    soquete) quando um componente entre a casa e o alvo é link: um ``.local/share`` apontado para
    o host nunca apaga dado do host.
    """
    tirados: list[str] = []
    recusas: list[str] = []
    for relativo in (f".local/share/{NOME_DO_PRODUTO}", ESTADO_RELATIVO):
        caminho = Path(relativo)
        try:
            pai = _pasta_sob(caixa.casa, caminho.parent, criar=False)
        except OSError as erro:
            if erro.errno != errno.ENOENT:
                recusas.append(f"{caixa.casa / caminho.parent}: {erro.strerror or erro}")
            continue
        try:
            if stat.S_ISDIR(os.stat(caminho.name, dir_fd=pai, follow_symlinks=False).st_mode):
                _apagar_a_arvore(pai, caminho.name)
                tirados.append(str(caixa.casa / caminho))
        except OSError as erro:
            if erro.errno != errno.ENOENT:
                recusas.append(f"{caixa.casa / caminho}: {erro.strerror or erro}")
        finally:
            os.close(pai)
    if tirar_o_soquete(caixa):
        tirados.append(str(caixa.override))
    if recusas:
        raise OSError(errno.ELOOP, "a casa da caixa recusou o desfazer: " + "; ".join(recusas))
    return tirados


def espelhar_o_ambiente(
    origem: Path, nomes: set[str], home: Path | None = None
) -> list[Path]:
    """Leva ``default.env`` e ``steam_app_*.env`` à casa de cada caixa que deixa; poda os velhos.

    É o que o wrapper lê quando o soquete não responde. Só espelha o ``launch_env`` do próprio
    lar (um estado de outra pasta, como o de um ensaio, não vai para a casa de ninguém). Devolve
    os destinos escritos.
    """
    escritos: list[Path] = []
    lar = home or Path.home()
    if origem.resolve() != (lar / AMBIENTE_RELATIVO).resolve():
        return escritos
    for caixa in caixas(lar):
        if not caixa.deixa:
            continue
        pasta = _pasta_sob(caixa.casa, AMBIENTE_RELATIVO, criar=True)
        try:
            for nome in sorted(nomes):
                if "/" in nome or nome in ("", ".", ".."):
                    continue
                try:
                    conteudo = (origem / nome).read_bytes()
                except OSError as erro:
                    _log().debug("caixa_ambiente_sem_origem", nome=nome, err=str(erro))
                    continue
                relativo = Path(AMBIENTE_RELATIVO) / nome
                if _ler_sob(caixa.casa, relativo) == conteudo:
                    continue
                _atomico(caixa.casa, relativo, conteudo)
                escritos.append(caixa.casa / relativo)
            for velho in os.listdir(pasta):
                if fnmatch.fnmatchcase(velho, "steam_app_*.env") and velho not in nomes:
                    with contextlib.suppress(FileNotFoundError):
                        os.unlink(velho, dir_fd=pasta)
        finally:
            os.close(pasta)
    return escritos


def linhas_do_doctor(home: Path | None = None) -> list[tuple[str, str]]:
    """``(tag, mensagem)`` por Steam em caixa: o que alcança e o que falta."""
    linhas: list[tuple[str, str]] = []
    for caixa in caixas(home):
        if not caixa.deixa:
            linhas.append((_WARN, f"Steam do {caixa.tipo}: {FRASE_DO_SNAP}"))
            continue
        faltam = []
        if not (caixa.bin / "hefesto-launch").is_file():
            faltam.append("o atalho na casa da caixa")
        if caixa.tipo == TIPO_FLATPAK and not o_soquete_esta_no_override(caixa):
            faltam.append("o soquete do serviço no override do Flatpak")
        if faltam:
            linhas.append((
                _WARN,
                f"Steam do {caixa.tipo}: falta {' e '.join(faltam)}; o install repõe",
            ))
        else:
            linhas.append((_OK, f"Steam do {caixa.tipo}: o Hefesto alcança os jogos"))
    return linhas


def main(argv: list[str] | None = None) -> int:
    """``--frase``: imprime a frase da caixa que não deixa, ou nada (o install a repete)."""
    import sys

    argumentos = sys.argv[1:] if argv is None else argv
    if argumentos == ["--frase"]:
        frase = frase_de_quem_recusa()
        if frase:
            print(frase)
        return 0
    print("uso: steam_em_caixa.py --frase", file=sys.stderr)
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
