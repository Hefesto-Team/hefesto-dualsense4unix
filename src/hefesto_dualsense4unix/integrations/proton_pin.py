from __future__ import annotations

import argparse
import contextlib
import functools
import hashlib
import http.client
import json
import os
import re
import shlex
import shutil
import struct
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal, NamedTuple, TypeVar

try:
    from .steam_launch_options import (
        add_appid_to_steam_input_allowlist,
        atalhos_de_fora,
        discover_vdfs,
        parse_steam_input_allowlist,
        pastas_steamapps,
        raizes_de_jogos,
        remove_appid_from_steam_input_allowlist,
        rotulo_do_jogo,
        steam_game_running,
        steam_running,
    )
except ImportError:  # pragma: no cover
    from steam_launch_options import (  # type: ignore[no-redef]
        add_appid_to_steam_input_allowlist,
        atalhos_de_fora,
        discover_vdfs,
        parse_steam_input_allowlist,
        pastas_steamapps,
        raizes_de_jogos,
        remove_appid_from_steam_input_allowlist,
        rotulo_do_jogo,
        steam_game_running,
        steam_running,
    )

try:
    from . import steam_em_caixa as caixa_da_steam
except ImportError:  # pragma: no cover
    import steam_em_caixa as caixa_da_steam  # type: ignore[no-redef]

try:
    from ..utils.arquivo_de_terceiro import escrever as escrever_de_terceiro
    from ..utils.arquivo_de_terceiro import ler as ler_de_terceiro
    from ..utils.arquivo_de_terceiro import podar as podar_de_terceiro
except ImportError:  # pragma: no cover
    sys.path.insert(1, str(Path(__file__).resolve().parents[2]))
    from hefesto_dualsense4unix.utils.arquivo_de_terceiro import (
        escrever as escrever_de_terceiro,
    )
    from hefesto_dualsense4unix.utils.arquivo_de_terceiro import (
        ler as ler_de_terceiro,
    )
    from hefesto_dualsense4unix.utils.arquivo_de_terceiro import (
        podar as podar_de_terceiro,
    )

try:
    from ..utils.saida_do_diario import escreve_no_diario
except ImportError:  # pragma: no cover
    sys.path.insert(1, str(Path(__file__).resolve().parents[2]))
    from hefesto_dualsense4unix.utils.saida_do_diario import escreve_no_diario

try:
    from .logger_do_avulso import get_logger
except ImportError:  # pragma: no cover
    from logger_do_avulso import get_logger  # type: ignore[no-redef]

if TYPE_CHECKING:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import (
        FixadoNoLancador,
        FixadorPorProcesso,
        LancadorDaModificacao,
    )

logger = get_logger(__name__)

MANIFEST_BASENAME = ".hefesto-proton-pin.json"

MARCADA_PELO_AUTOR = "marcada pelo autor"

NAO_VOLTOU_DO_CACHE = "não voltou do cache"

LOCK_STATE_BASENAME = "proton-pin-lock.json"

_PRIORITY_GLOBAL = "75"
_PRIORITY_PER_APP = "250"

_REQUIRED_CONF_KEYS = ("name", "url", "sha256")

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

_NAME_LINE_RE = re.compile(
    r'^(?P<prefix>\s*"[Nn]ame"\s+")(?P<value>(?:\\.|[^"\\])*)(?P<suffix>"\s*)$'
)
_PAIR_RE = re.compile(
    r'^\s*"(?P<key>(?:\\.|[^"\\])*)"\s+"(?P<value>(?:\\.|[^"\\])*)"\s*$'
)
_KEY_ONLY_RE = re.compile(r'^\s*"(?P<key>(?:\\.|[^"\\])*)"\s*$')

_GE_NAME_RE = re.compile(r"^GE-Proton(?P<major>\d+)", re.IGNORECASE)
_VALVE_NAME_RE = re.compile(r"^proton_(?P<digits>\d+)$", re.IGNORECASE)

_TOOL_MANIFEST_RE = re.compile(
    r"proton|steam linux runtime|steamworks common|steam runtime",
    re.IGNORECASE,
)

_MARCAS_DE_STEAM = ("steam.sh", "config/config.vdf", "userdata", "steamapps")

RC_CHECKSUM = 1
RC_SEM_REDE_E_SEM_CACHE = 2
RC_ADIADO = 4
RC_EXTRACAO_FALHOU = 5
RC_CONF_ILEGIVEL = 6
RC_STEAM_NA_CAIXA = 7

FORA_DO_PINO_RELPATH = "hefesto-dualsense4unix/jogos_fora_do_pino.txt"

_FORA_DO_PINO_HEADER = """\
# hefesto-dualsense4unix — jogos que ficam FORA do Proton pinado
#
# AppIDs listados aqui não são travados no Proton validado: nem pelo install,
# nem pelo vigia da Steam, nem pelo botão da aba Sistema. O Proton que você
# escolher para eles na janela da Steam fica como está — e o jogo que já
# estava no Proton validado volta ao de antes quando a Steam fechar.
#
# Sem o Proton pinado, um upgrade de Proton pode trazer de volta o controle
# duplicado dentro do jogo. Uma linha por AppID; '#' comenta.
"""


def parse_pin_conf(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"linha sem '=' no proton-pin.conf: {line!r}")
        key, _, value = line.partition("=")
        out[key.strip()] = value.strip()
    for key in _REQUIRED_CONF_KEYS:
        if not out.get(key):
            raise ValueError(f"proton-pin.conf sem a chave obrigatória {key!r}")
    sha = out["sha256"].lower()
    if _SHA256_RE.match(sha) is None:
        raise ValueError(
            f"sha256 inválido no proton-pin.conf: {out['sha256']!r} (esperado 64 hex)"
        )
    out["sha256"] = sha
    return out


def default_pin_conf_path() -> Path | None:
    try:
        try:
            from ..utils.repo_files import encontrar_arquivo_do_repo
        except ImportError:  # pragma: no cover
            from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo
    except ImportError:
        for parent in Path(__file__).resolve().parents:
            candidate = parent / "assets" / "proton-pin.conf"
            if candidate.is_file():
                return candidate
        return None
    return encontrar_arquivo_do_repo("assets/proton-pin.conf")


def e_raiz_de_steam(raiz: Path) -> bool:
    try:
        if not raiz.is_dir():
            return False
        return any((raiz / marca).exists() for marca in _MARCAS_DE_STEAM)
    except OSError:
        return False


def default_steam_root(home: Path | None = None) -> Path:
    base = home or Path.home()
    primary = base / ".steam/steam"
    fallback = base / ".local/share/Steam"
    for candidata in (primary, fallback):
        if e_raiz_de_steam(candidata):
            return candidata
    for caixa in caixa_da_steam.caixas(base):
        if caixa.deixa and e_raiz_de_steam(caixa.raiz):
            return caixa.raiz
    for candidata in (primary, fallback):
        if candidata.is_dir():
            return candidata
    return primary


def steam_em_caixa(home: Path | None = None) -> str | None:
    for caixa in caixa_da_steam.caixas(home or Path.home()):
        if not caixa.deixa:
            return caixa.tipo
    return None


def raiz_envenenada(home: Path | None = None) -> Path | None:
    base = home or Path.home()
    alvo = base / ".steam/steam"
    try:
        if alvo.is_symlink() or not alvo.is_dir() or e_raiz_de_steam(alvo):
            return None
        if sorted(p.name for p in alvo.iterdir()) != ["compatibilitytools.d"]:
            return None
        compat = alvo / "compatibilitytools.d"
        for item in compat.iterdir():
            if item.name.startswith(".") and ".hefesto-extract-" in item.name:
                continue
            manifesto = item / MANIFEST_BASENAME
            try:
                dono = json.loads(manifesto.read_text(encoding="utf-8")).get(
                    "installed_by"
                )
            except (OSError, ValueError, AttributeError):
                return None
            if dono != "hefesto-dualsense4unix":
                return None
    except OSError:
        return None
    return alvo


class RaizDaSteamOuRecusa(NamedTuple):
    raiz: Path | None
    motivo: str | None


def steam_root_ou_recusa(home: Path | None = None) -> RaizDaSteamOuRecusa:
    base = home or Path.home()
    raiz = default_steam_root(base)
    if e_raiz_de_steam(raiz):
        return RaizDaSteamOuRecusa(raiz, None)

    if steam_em_caixa(base) is not None:
        return RaizDaSteamOuRecusa(None, caixa_da_steam.FRASE_DO_SNAP)
    return RaizDaSteamOuRecusa(None, "nenhuma Steam encontrada nesta máquina")


def default_compat_dir(home: Path | None = None) -> Path:
    return default_steam_root(home) / "compatibilitytools.d"


def default_cache_dir(home: Path | None = None) -> Path:
    base = home or Path.home()
    xdg = os.environ.get("XDG_CACHE_HOME", "").strip()
    cache_home = Path(xdg) if xdg and home is None else base / ".cache"
    return cache_home / "hefesto-dualsense4unix" / "proton"


def default_config_vdf(home: Path | None = None) -> Path:
    return default_steam_root(home) / "config" / "config.vdf"


def default_lock_state_path(home: Path | None = None) -> Path:
    base = home or Path.home()
    xdg = os.environ.get("XDG_STATE_HOME", "").strip()
    state_home = Path(xdg) if xdg and home is None else base / ".local/state"
    return state_home / "hefesto-dualsense4unix" / LOCK_STATE_BASENAME


def fora_do_pino_path(home: Path | None = None) -> Path:
    base = home or Path.home()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    config_home = Path(xdg) if xdg and home is None else base / ".config"
    return config_home / FORA_DO_PINO_RELPATH


def ler_jogos_fora_do_pino(path: Path | None = None) -> list[str]:
    destino = path if path is not None else fora_do_pino_path()
    try:
        return [
            a for a in parse_steam_input_allowlist(destino.read_text(encoding="utf-8"))
            if a.isdigit()
        ]
    except (OSError, ValueError):
        return []


@dataclass(frozen=True)
class EnsureResult:
    state: str
    detail: str = ""


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class DownloadIncompletoError(OSError):
    ...


def _tamanho_anunciado(resposta: http.client.HTTPResponse, parado: int) -> int | None:
    faixa = resposta.headers.get("Content-Range", "")
    total = faixa.rpartition("/")[2].strip()
    if resposta.status == 206 and total.isdigit():
        return int(total)
    comprimento = resposta.headers.get("Content-Length", "").strip()
    if not comprimento.isdigit():
        return None
    return int(comprimento) + (parado if resposta.status == 206 else 0)


def baixar_a_release(url: str, dest: Path) -> None:
    parado = dest.stat().st_size if dest.is_file() else 0
    pedido = urllib.request.Request(url, headers={"User-Agent": "hefesto-dualsense4unix"})
    if parado:
        pedido.add_header("Range", f"bytes={parado}-")
    anunciado: int | None = None
    try:
        with urllib.request.urlopen(pedido, timeout=60) as resposta:
            retomou = parado > 0 and resposta.status == 206
            anunciado = _tamanho_anunciado(resposta, parado if retomou else 0)
            with dest.open("ab" if retomou else "wb") as saida:
                while True:
                    try:
                        bloco = resposta.read(1024 * 1024)
                    except http.client.IncompleteRead as exc:
                        saida.write(exc.partial)
                        raise
                    if not bloco:
                        break
                    saida.write(bloco)
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and parado:
            return
        raise OSError(f"download falhou (HTTP {exc.code}) baixando {url}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise OSError(f"download falhou ({exc}) baixando {url}") from exc
    except http.client.HTTPException as exc:
        recebido = dest.stat().st_size if dest.is_file() else 0
        raise DownloadIncompletoError(
            f"download incompleto ({recebido} bytes recebidos) baixando {url}"
        ) from exc
    recebido = dest.stat().st_size
    if anunciado is not None and recebido < anunciado:
        raise DownloadIncompletoError(
            f"download incompleto ({recebido} de {anunciado} bytes) baixando {url}"
        )


def pinned_proton_installed(name: str, compat_dir: Path) -> bool:
    root = compat_dir / name
    return (root / "proton").is_file() and (root / "version").is_file()


def pino_instalado_nesta_maquina(home: Path | None = None) -> bool:
    return pinned_proton_installed(_load_conf(None)["name"], default_compat_dir(home))


def _read_manifest_sha256(name: str, compat_dir: Path) -> str | None:
    manifest = compat_dir / name / MANIFEST_BASENAME
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    sha = data.get("sha256")
    return sha if isinstance(sha, str) else None


def _escapa_da_raiz(caminho: str) -> bool:
    if caminho.startswith("/"):
        return True
    normal = os.path.normpath(caminho)
    return normal == ".." or normal.startswith("../")


def _conferir_nomes_do_tar(tar: tarfile.TarFile) -> None:
    for membro in tar.getmembers():
        nome = membro.name
        if nome.startswith("/") or ".." in Path(nome).parts:
            raise tarfile.TarError(f"membro fora do destino no tarball: {nome!r}")
        if membro.isdev():
            raise tarfile.TarError(f"nó de dispositivo no tarball: {nome!r}")
        if membro.issym():
            alvo = os.path.join(os.path.dirname(nome), membro.linkname)
        elif membro.islnk():
            alvo = membro.linkname
        else:
            continue
        if _escapa_da_raiz(alvo):
            raise tarfile.TarError(
                f"link que aponta para fora do destino no tarball: "
                f"{nome!r} -> {membro.linkname!r}"
            )


_TRAVA_DO_COMPAT = threading.local()
_EXTRACAO_RE = re.compile(r"^\..+\.hefesto-extract-(?P<pid>\d+)$")


@contextlib.contextmanager
def trava_do_compat(compat_dir: Path) -> Iterator[None]:
    if getattr(_TRAVA_DO_COMPAT, "fd", None) is not None:
        yield
        return
    import fcntl

    try:
        fd = os.open(compat_dir.parent / ".hefesto-compatibilitytools.trava",
                     os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    except OSError:
        yield
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        _TRAVA_DO_COMPAT.fd = fd
        yield
    finally:
        _TRAVA_DO_COMPAT.fd = None
        os.close(fd)


def _extracao_viva(pasta: Path) -> bool:
    achado = _EXTRACAO_RE.match(pasta.name)
    if achado is None:
        return False
    try:
        os.kill(int(achado.group("pid")), 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _extract_verified_tarball(
    tarball: Path, name: str, compat_dir: Path
) -> None:
    with trava_do_compat(compat_dir):
        _extrair_sob_a_trava(tarball, name, compat_dir)


def _extrair_sob_a_trava(tarball: Path, name: str, compat_dir: Path) -> None:
    if not compat_dir.parent.is_dir():
        raise FileNotFoundError(
            f"a raiz da Steam ({compat_dir.parent}) não existe — não crio a "
            "casa da Steam; o pino espera a Steam nativa existir"
        )
    compat_dir.mkdir(exist_ok=True)
    tmp_root = compat_dir / f".{name}.hefesto-extract-{os.getpid()}"
    if tmp_root.exists():
        shutil.rmtree(tmp_root)
    try:
        _filtro: Literal["data", "tar"] = (
            "data" if sys.version_info >= (3, 11) else "tar"
        )
        with tarfile.open(tarball, mode="r:gz") as tar:
            if hasattr(tarfile, "data_filter"):
                tar.extractall(path=tmp_root, filter=_filtro)
            else:
                _conferir_nomes_do_tar(tar)
                tar.extractall(path=tmp_root)
        extracted = tmp_root / name
        if not (extracted / "proton").is_file():
            raise OSError(
                f"tarball verificado mas sem {name}/proton dentro — release inesperado"
            )
        manifest = {
            "name": name,
            "sha256": sha256_of_file(tarball),
            "installed_at": int(time.time()),
            "installed_by": "hefesto-dualsense4unix",
        }
        (extracted / MANIFEST_BASENAME).write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        final = compat_dir / name
        if final.exists():
            shutil.rmtree(final)
        extracted.rename(final)
    finally:
        if tmp_root.exists():
            shutil.rmtree(tmp_root, ignore_errors=True)


def ensure_pinned_proton(
    conf: dict[str, str],
    *,
    compat_dir: Path,
    cache_dir: Path,
    downloader: Callable[[str, Path], None] | None = None,
    verifier: Callable[[Path], str] = sha256_of_file,
) -> EnsureResult:
    name = conf["name"]
    expected = conf["sha256"].lower()

    manifest_sha = _read_manifest_sha256(name, compat_dir)
    if manifest_sha == expected and pinned_proton_installed(name, compat_dir):
        return EnsureResult("already", "manifesto confere com o proton-pin.conf")
    if manifest_sha is None and pinned_proton_installed(name, compat_dir):
        return EnsureResult(
            "already", "instalação pré-existente sem manifesto (mantida)"
        )

    tarball, obtido = _tarball_conferido_no_cache(
        conf, cache_dir=cache_dir, downloader=downloader, verifier=verifier
    )
    if tarball is None:
        return obtido
    if not compat_dir.parent.is_dir():
        return EnsureResult(
            "adiado",
            f"a raiz da Steam ({compat_dir.parent}) não existe; o tarball "
            f"conferido ficou em {tarball}",
        )
    try:
        _extract_verified_tarball(tarball, name, compat_dir)
    except (OSError, tarfile.TarError) as exc:
        return EnsureResult("extracao_falhou", f"{exc} (disco cheio?)")
    if obtido.state == "em_cache":
        return EnsureResult("installed_from_cache", str(tarball))
    return EnsureResult("downloaded", conf["url"])


def _tarball_conferido_no_cache(
    conf: dict[str, str],
    *,
    cache_dir: Path,
    downloader: Callable[[str, Path], None] | None,
    verifier: Callable[[Path], str],
) -> tuple[Path | None, EnsureResult]:
    name = conf["name"]
    expected = conf["sha256"].lower()
    cache_dir.mkdir(parents=True, exist_ok=True)
    tarball = cache_dir / f"{name}.tar.gz"
    mismatch_detail = ""
    if tarball.is_file():
        got = verifier(tarball).lower()
        if got == expected:
            return tarball, EnsureResult("em_cache", str(tarball))
        mismatch_detail = f"cache {tarball}: sha256 {got} != {expected}"

    if downloader is None:
        if mismatch_detail:
            return None, EnsureResult("checksum_mismatch", mismatch_detail)
        return None, EnsureResult(
            "unavailable", "sem cache local e sem downloader (offline?)"
        )

    partial = cache_dir / f"{name}.tar.gz.hefesto-download"
    try:
        downloader(conf["url"], partial)
    except OSError as exc:
        if isinstance(exc, DownloadIncompletoError):
            return None, EnsureResult(
                "unavailable", f"a rede caiu no meio, o download continua da próxima vez: {exc}"
            )
        return None, EnsureResult("unavailable", f"download falhou: {exc}")
    got = verifier(partial).lower()
    if got != expected:
        partial.unlink(missing_ok=True)
        return None, EnsureResult(
            "checksum_mismatch",
            f"download de {conf['url']}: sha256 {got} != {expected}",
        )
    partial.replace(tarball)
    return tarball, EnsureResult("baixado", conf["url"])


def adiantar_para_o_cache(
    conf: dict[str, str],
    *,
    cache_dir: Path,
    downloader: Callable[[str, Path], None] | None = None,
    verifier: Callable[[Path], str] = sha256_of_file,
) -> EnsureResult:
    tarball, obtido = _tarball_conferido_no_cache(
        conf, cache_dir=cache_dir, downloader=downloader, verifier=verifier
    )
    if tarball is None:
        return obtido
    return EnsureResult("em_cache", str(tarball))


@dataclass(frozen=True)
class _CtmEntry:
    appid: str
    key_idx: int
    open_idx: int
    close_idx: int
    name_idx: int | None
    name_value: str


@dataclass(frozen=True)
class _CtmLayout:
    steam_open_idx: int | None
    steam_close_idx: int | None
    ctm_open_idx: int | None
    ctm_close_idx: int | None
    entries: dict[str, _CtmEntry]


def _vdf_unescape(value: str) -> str:
    return value.replace('\\"', '"').replace("\\\\", "\\")


def _vdf_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _parse_ctm_layout(lines: list[str]) -> _CtmLayout:
    stack: list[str] = []
    pending: str | None = None
    pending_idx = -1
    steam_open = steam_close = None
    ctm_open = ctm_close = None
    ctm_depth = -1
    steam_depth = -1
    entries: dict[str, _CtmEntry] = {}
    entry: tuple[str, int, int, int | None, str] | None = None

    for idx, raw in enumerate(lines):
        line = raw.strip()
        if not line:
            continue
        if line == "{":
            stack.append(pending if pending is not None else "")
            lowered = [s.lower() for s in stack]
            if steam_open is None and lowered[-3:] == ["software", "valve", "steam"]:
                steam_open, steam_depth = idx, len(stack)
            elif (
                ctm_open is None
                and len(stack) == (steam_depth + 1 if steam_depth > 0 else -1)
                and lowered[-1] == "compattoolmapping"
            ):
                ctm_open, ctm_depth = idx, len(stack)
            elif (
                ctm_open is not None
                and ctm_close is None
                and len(stack) == ctm_depth + 1
                and entry is None
                and pending is not None
            ):
                entry = (pending, pending_idx, idx, None, "")
            pending = None
            continue
        if line == "}":
            if entry is not None and len(stack) == ctm_depth + 1:
                appid, key_idx, open_idx, name_idx, name_value = entry
                entries[appid] = _CtmEntry(
                    appid, key_idx, open_idx, idx, name_idx, name_value
                )
                entry = None
            if ctm_open is not None and ctm_close is None and len(stack) == ctm_depth:
                ctm_close = idx
            if steam_open is not None and steam_close is None and len(stack) == steam_depth:
                steam_close = idx
            if stack:
                stack.pop()
            pending = None
            continue
        pair = _PAIR_RE.match(line)
        if pair is not None:
            pending = None
            if (
                entry is not None
                and len(stack) == ctm_depth + 1
                and _vdf_unescape(pair.group("key")).lower() == "name"
                and entry[3] is None
            ):
                entry = (
                    entry[0],
                    entry[1],
                    entry[2],
                    idx,
                    _vdf_unescape(pair.group("value")),
                )
            continue
        key_only = _KEY_ONLY_RE.match(line)
        if key_only is not None:
            pending = _vdf_unescape(key_only.group("key"))
            pending_idx = idx

    return _CtmLayout(steam_open, steam_close, ctm_open, ctm_close, entries)


def extract_compat_tool_mapping(config_vdf_text: str) -> dict[str, str]:
    lines = config_vdf_text.splitlines(keepends=True)
    layout = _parse_ctm_layout(lines)
    return {
        appid: entry.name_value
        for appid, entry in layout.entries.items()
        if entry.name_idx is not None
    }


def _indent_of(line: str) -> str:
    body = line.rstrip("\r\n")
    return body[: len(body) - len(body.lstrip())]


def _eol_of(line: str) -> str:
    body = line.rstrip("\r\n")
    return line[len(body):] or "\n"


def _entry_block(appid: str, tool_name: str, indent: str, eol: str) -> str:
    priority = _PRIORITY_GLOBAL if appid == "0" else _PRIORITY_PER_APP
    inner = indent + "\t"
    return (
        f'{indent}"{_vdf_escape(appid)}"{eol}'
        f"{indent}{{{eol}"
        f'{inner}"name"\t\t"{_vdf_escape(tool_name)}"{eol}'
        f'{inner}"config"\t\t""{eol}'
        f'{inner}"priority"\t\t"{priority}"{eol}'
        f"{indent}}}{eol}"
    )


def e_da_familia_proton(tool_name: str) -> bool:
    return "proton" in tool_name.lower()


def build_compat_tool_mapping(
    config_vdf_text: str,
    *,
    tool_name: str,
    appids: Sequence[str],
    atropelar_escolha_do_usuario: bool = False,
    pinos_nossos: Sequence[str] = (),
    sem_entrada_nova: Collection[str] = (),
    excluir: Collection[str] = (),
) -> tuple[str, dict[str, dict[str, str]]]:
    lines = config_vdf_text.splitlines(keepends=True)
    layout = _parse_ctm_layout(lines)
    if layout.steam_open_idx is None or layout.steam_close_idx is None:
        raise ValueError("config.vdf sem bloco Software/Valve/Steam")

    excluidos = {str(a) for a in excluir}
    nativos = {str(a) for a in sem_entrada_nova}
    targets = ["0", *[a for a in appids if a != "0" and a not in excluidos]]
    if atropelar_escolha_do_usuario:
        ja_no_mapa = sorted(
            (
                a
                for a, e in layout.entries.items()
                if a != "0"
                and a not in targets
                and a not in excluidos
                and e.name_idx is not None
                and (e_da_familia_proton(e.name_value) or e.name_value in pinos_nossos)
            ),
            key=lambda s: (int(s) if s.isdigit() else 0, s),
        )
        targets.extend(ja_no_mapa)
    changes: dict[str, dict[str, str]] = {}
    replacements: dict[int, str] = {}
    new_entries: list[str] = []

    if layout.ctm_open_idx is not None and layout.ctm_close_idx is not None:
        entry_indent = _indent_of(lines[layout.ctm_open_idx]) + "\t"
        eol = _eol_of(lines[layout.ctm_open_idx])
        for appid in targets:
            entry = layout.entries.get(appid)
            if entry is None:
                if appid in nativos:
                    continue
                new_entries.append(_entry_block(appid, tool_name, entry_indent, eol))
                changes[appid] = {"action": "added", "previous_name": ""}
                continue
            if entry.name_idx is None:
                continue
            if entry.name_value == tool_name:
                continue
            nossa = entry.name_value in pinos_nossos
            troca_pedida = atropelar_escolha_do_usuario and e_da_familia_proton(
                entry.name_value
            )
            if appid != "0" and not troca_pedida and not nossa:
                changes[appid] = {
                    "action": "preservado",
                    "previous_name": entry.name_value,
                }
                continue
            body = lines[entry.name_idx].rstrip("\r\n")
            line_eol = lines[entry.name_idx][len(body):]
            m = _NAME_LINE_RE.match(body)
            if m is None:
                continue
            replacements[entry.name_idx] = (
                m.group("prefix")
                + _vdf_escape(tool_name)
                + m.group("suffix")
                + line_eol
            )
            changes[appid] = {
                "action": "migrado" if nossa and appid != "0" else "replaced",
                "previous_name": entry.name_value,
            }
        if not replacements and not new_entries:
            return config_vdf_text, {}
        out: list[str] = []
        for idx, raw in enumerate(lines):
            if idx == layout.ctm_close_idx and new_entries:
                out.extend(new_entries)
            out.append(replacements.get(idx, raw))
        return "".join(out), changes

    block_indent = _indent_of(lines[layout.steam_open_idx]) + "\t"
    eol = _eol_of(lines[layout.steam_open_idx])
    entry_indent = block_indent + "\t"
    parts = [f'{block_indent}"CompatToolMapping"{eol}', f"{block_indent}{{{eol}"]
    for appid in targets:
        if appid in nativos and appid != "0":
            continue
        parts.append(_entry_block(appid, tool_name, entry_indent, eol))
        changes[appid] = {"action": "added", "previous_name": ""}
    parts.append(f"{block_indent}}}{eol}")
    changes["0"]["ctm_created"] = "1"
    out = []
    for idx, raw in enumerate(lines):
        if idx == layout.steam_close_idx:
            out.extend(parts)
        out.append(raw)
    return "".join(out), changes


def remove_compat_tool_mapping(
    config_vdf_text: str,
    *,
    tool_name: str,
    changes: dict[str, dict[str, str]],
) -> tuple[str, int]:
    lines = config_vdf_text.splitlines(keepends=True)
    layout = _parse_ctm_layout(lines)
    drop: set[int] = set()
    replacements: dict[int, str] = {}
    reverted = 0
    for appid, change in changes.items():
        entry = layout.entries.get(appid)
        if entry is None or entry.name_idx is None:
            continue
        if entry.name_value != tool_name:
            continue
        if change.get("action") == "added":
            drop.update(range(entry.key_idx, entry.close_idx + 1))
            reverted += 1
        elif change.get("action") == "replaced" and change.get("previous_name"):
            body = lines[entry.name_idx].rstrip("\r\n")
            line_eol = lines[entry.name_idx][len(body):]
            m = _NAME_LINE_RE.match(body)
            if m is None:
                continue
            replacements[entry.name_idx] = (
                m.group("prefix")
                + _vdf_escape(change["previous_name"])
                + m.group("suffix")
                + line_eol
            )
            reverted += 1
    ctm_created = changes.get("0", {}).get("ctm_created") == "1"
    if (
        ctm_created
        and layout.ctm_open_idx is not None
        and layout.ctm_close_idx is not None
        and layout.entries
        and all(e.key_idx in drop for e in layout.entries.values())
    ):
        drop.add(layout.ctm_open_idx)
        drop.add(layout.ctm_close_idx)
        j = layout.ctm_open_idx - 1
        while j >= 0 and not lines[j].strip():
            j -= 1
        if j >= 0:
            drop.add(j)
    if not drop and not replacements:
        return config_vdf_text, 0
    out = [
        replacements.get(idx, raw)
        for idx, raw in enumerate(lines)
        if idx not in drop
    ]
    return "".join(out), reverted


def _ler_o_vdf(vdf: Path) -> str:
    leitura = ler_de_terceiro(vdf)
    if leitura.texto is None:
        raise OSError(leitura.motivo or f"{vdf.name} não existe")
    return leitura.texto


def _write_vdf_with_backup(vdf: Path, new_text: str) -> str:
    backup = escrever_de_terceiro(vdf, new_text, familia="hefesto-proton")
    return str(backup) if backup is not None else ""


def _steam_gate() -> str | None:
    if steam_game_running():
        return "jogo_da_steam_aberto"
    if steam_running():
        return "steam_aberta"
    return None


def _recomecar_o_cache_da_placa(
    vdf: Path, antes: str, depois: str, home: Path | None
) -> list[str]:
    try:
        from hefesto_dualsense4unix.integrations import cache_da_placa

        if vdf.resolve() not in {(raiz / "config" / "config.vdf").resolve()
                                 for raiz in raizes_de_jogos(home)}:
            return []
        de, para = extract_compat_tool_mapping(antes), extract_compat_tool_mapping(depois)
        trocaram = {
            cache.appid for cache in cache_da_placa.caches(home)
            if (de.get(cache.appid) or de.get("0")) != (para.get(cache.appid) or para.get("0"))
        }
        sem_entrada = [a for a in trocaram if a not in de and a not in para]
        if sem_entrada:
            trocaram -= jogos_sem_entrada_nova(sem_entrada, home=home)
        return cache_da_placa.trocou_o_proton(trocaram, home) if trocaram else []
    except Exception as exc:
        logger.warning("proton_pin_cache_da_placa_fica", err=str(exc))
        return []


def _dizer_os_que_recomecam(prefixo: str, result: dict[str, object]) -> None:
    recomecam = result.get("cache_da_placa")
    for appid in recomecam if isinstance(recomecam, list) else []:
        print(f"[proton-pin] {prefixo}: {rotulo_do_jogo(appid)} mudou de Proton, e o cache de "
              "shaders da placa recomeça: a próxima abertura compila os shaders uma vez")


def lock_games_to_pinned_proton(
    *,
    tool_name: str,
    appids: Sequence[str],
    config_vdf: Path | None = None,
    state_path: Path | None = None,
    home: Path | None = None,
    dry_run: bool = False,
    migrar_de: Sequence[str] = (),
    todos: bool = False,
    excluir: Collection[str] = (),
    sem_entrada_de: Callable[[Sequence[str]], Collection[str]] | None = None,
    compat_dir: Path | None = None,
) -> dict[str, object]:
    vdf = config_vdf if config_vdf is not None else default_config_vdf(home)
    state = state_path if state_path is not None else default_lock_state_path(home)
    result: dict[str, object] = {
        "status": "erro",
        "reason": "",
        "vdf": str(vdf),
        "changes": {},
        "backup": "",
    }
    if not vdf.is_file():
        result["reason"] = "config_vdf_ausente"
        return result
    if (
        compat_dir is not None
        and not dry_run
        and not pinned_proton_installed(tool_name, compat_dir)
    ):
        result["status"] = "recusado"
        result["reason"] = "pino_ausente"
        result["pino"] = str(compat_dir / tool_name)
        return result
    if not dry_run:
        refusal = _steam_gate()
        if refusal is not None:
            result["status"] = "recusado"
            result["reason"] = refusal
            return result
    try:
        with _uma_trava_por_vez(state, ativa=not dry_run):
            return _lock_dentro_da_trava(
                vdf=vdf,
                state=state,
                result=result,
                tool_name=tool_name,
                appids=appids,
                dry_run=dry_run,
                migrar_de=migrar_de,
                todos=todos,
                excluir=excluir,
                sem_entrada_de=sem_entrada_de,
                home=home,
            )
    except _TravaOcupadaError:
        result["status"] = "recusado"
        result["reason"] = "outra_trava_em_curso"
        return result
    finally:
        escolhas = result.get("escolhas_da_pessoa")
        if isinstance(escolhas, dict) and not dry_run:
            for appid in escolhas:
                add_appid_to_steam_input_allowlist(appid, path=fora_do_pino_path(home),
                                                   cabecalho=_FORA_DO_PINO_HEADER)


_PACIENCIA_DA_TRAVA_S = 30.0


class _TravaOcupadaError(Exception):
    ...


@contextlib.contextmanager
def _uma_trava_por_vez(state: Path, *, ativa: bool) -> Iterator[None]:
    if not ativa:
        yield
        return
    try:
        import fcntl
    except ImportError:  # pragma: no cover
        yield
        return
    alvo = state.with_name(state.name + ".trava")
    try:
        alvo.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(alvo, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        yield
        return
    try:
        prazo = time.monotonic() + _PACIENCIA_DA_TRAVA_S
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= prazo:
                    raise _TravaOcupadaError(str(alvo)) from None
                time.sleep(0.05)
        yield
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _lock_dentro_da_trava(
    *,
    vdf: Path,
    state: Path,
    result: dict[str, object],
    tool_name: str,
    appids: Sequence[str],
    dry_run: bool,
    migrar_de: Sequence[str],
    todos: bool,
    excluir: Collection[str],
    sem_entrada_de: Callable[[Sequence[str]], Collection[str]] | None,
    home: Path | None,
) -> dict[str, object]:
    pinos_nossos = tuple(
        dict.fromkeys([*_pinos_ja_usados(state), *migrar_de, tool_name])
    )
    try:
        original = _ler_o_vdf(vdf)
        escolhas = (_escolhas_depois_do_pino(original, state, tool_name, excluir)
                    if todos else {})
        if escolhas:
            result["escolhas_da_pessoa"] = escolhas
            excluir = {*excluir, *escolhas}
            if not dry_run:
                _anotar_saidas(state, escolhas)
        sem_entrada_nova: Collection[str] = ()
        if sem_entrada_de is not None:
            ja_no_mapa = extract_compat_tool_mapping(original)
            faltam = [a for a in appids if a != "0" and a not in ja_no_mapa]
            if faltam:
                sem_entrada_nova = sem_entrada_de(faltam)
        new_text, changes = build_compat_tool_mapping(
            original,
            tool_name=tool_name,
            appids=appids,
            pinos_nossos=pinos_nossos,
            atropelar_escolha_do_usuario=todos,
            sem_entrada_nova=sem_entrada_nova,
            excluir=excluir,
        )
    except (OSError, ValueError) as exc:
        result["reason"] = str(exc)
        return result
    result["changes"] = changes
    if not changes:
        result["status"] = "noop"
        result["reason"] = "ja_travado"
        return result
    if dry_run:
        result["status"] = "locked"
        result["reason"] = "dry_run"
        return result
    try:
        _merge_lock_state(
            state, tool_name=tool_name, changes=changes, pinos_nossos=pinos_nossos
        )
        result["backup"] = _write_vdf_with_backup(vdf, new_text)
    except OSError as exc:
        result["reason"] = str(exc)
        return result
    result["status"] = "locked"
    result["cache_da_placa"] = _recomecar_o_cache_da_placa(vdf, original, new_text, home)
    return result


ESCREVERAM = ("added", "replaced", "migrado")


def _ler_estado(state_path: Path) -> dict[str, object]:
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _escolhas_depois_do_pino(config_vdf_text: str, state_path: Path, tool_name: str,
                             excluir: Collection[str]) -> dict[str, str]:
    data = _ler_estado(state_path)
    changes = data.get("changes")
    gravado = data.get("tool_name")
    if not isinstance(changes, dict) or not isinstance(gravado, str) or not gravado:
        return {}
    mapa = extract_compat_tool_mapping(config_vdf_text)
    escolhas: dict[str, str] = {}
    for appid, marca in changes.items():
        nome = mapa.get(appid, "")
        if (appid == "0" or appid in excluir or not isinstance(marca, dict)
                or marca.get("action") not in ESCREVERAM or nome in ("", gravado, tool_name)
                or not e_da_familia_proton(nome)):
            continue
        escolhas[appid] = gravado
    return escolhas


def _anotar_saidas(state_path: Path, escolhas: dict[str, str]) -> None:
    data = _ler_estado(state_path)
    saidas = data.get("saidas")
    juntas = {**(saidas if isinstance(saidas, dict) else {}), **escolhas}
    _gravar_estado(state_path, {**data, "saidas": juntas})


def _gravar_estado(state_path: Path, data: dict[str, object]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_name(state_path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(state_path)


def devolver_os_que_o_pino_alcancou(pino: str, *, state_path: Path | None = None,
                                    home: Path | None = None) -> list[str]:
    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    state = state_path if state_path is not None else default_lock_state_path(home)
    with _uma_trava_por_vez(state, ativa=True):
        data = _ler_estado(state)
        saidas = data.get("saidas")
        if not isinstance(saidas, dict) or not saidas:
            return []
        voltam = [a for a, saiu in saidas.items()
                  if qp.ordem_da_versao(pino) > qp.ordem_da_versao(str(saiu))]
        for appid in voltam:
            remove_appid_from_steam_input_allowlist(appid, path=fora_do_pino_path(home))
        if voltam:
            changes = data.get("changes")
            _gravar_estado(state, {**data, "saidas": {
                a: s for a, s in saidas.items() if a not in voltam}, "changes": {
                a: m for a, m in (changes if isinstance(changes, dict) else {}).items()
                if a not in voltam}})
    return voltam


def _pinos_ja_usados(state_path: Path) -> tuple[str, ...]:
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    pinos = data.get("pinos_do_hefesto")
    conhecidos = [p for p in pinos if isinstance(p, str)] if isinstance(pinos, list) else []
    atual = data.get("tool_name")
    if isinstance(atual, str) and atual and atual not in conhecidos:
        conhecidos.append(atual)
    return tuple(dict.fromkeys(conhecidos))


def _fundir_marcas(
    agora: dict[str, dict[str, str]],
    antes: dict[str, dict[str, str]],
) -> dict[str, dict[str, str]]:
    escreveram = ESCREVERAM
    fundidas: dict[str, dict[str, str]] = {}
    for appid in {*agora, *antes}:
        desta = agora.get(appid)
        daquela = antes.get(appid)
        if desta is None:
            fundidas[appid] = dict(daquela or {})
            continue
        marca = dict(desta)
        if daquela and daquela.get("previous_name"):
            marca["previous_name"] = daquela["previous_name"]
        if desta.get("action") in escreveram:
            marca["veio_de"] = desta.get("previous_name", "")
        elif daquela and "veio_de" in daquela:
            marca["veio_de"] = daquela["veio_de"]
        fundidas[appid] = marca
    return fundidas


def _merge_lock_state(
    state_path: Path,
    *,
    tool_name: str,
    changes: dict[str, dict[str, str]],
    pinos_nossos: Sequence[str] = (),
) -> None:
    existing: dict[str, dict[str, str]] = {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        if isinstance(data.get("changes"), dict):
            existing = data["changes"]
    except (OSError, ValueError):
        pass
    merged = _fundir_marcas(changes, existing)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    antes = _ler_estado(state_path)
    payload = {
        **({"saidas": antes["saidas"]} if isinstance(antes.get("saidas"), dict) else {}),
        "tool_name": tool_name,
        "pinos_do_hefesto": list(
            dict.fromkeys([*_pinos_ja_usados(state_path), *pinos_nossos, tool_name])
        ),
        "changes": merged,
        "updated_at": int(time.time()),
    }
    tmp = state_path.with_name(state_path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(state_path)


def lock_proton_for_all_games(
    *,
    conf: dict[str, str] | None = None,
    home: Path | None = None,
    config_vdf: Path | None = None,
    state_path: Path | None = None,
    dry_run: bool = False,
    migrar_de: Sequence[str] = (),
    todos: bool = False,
    compat_dir: Path | None = None,
    pino: str = "",
) -> dict[str, object]:
    if conf is None:
        conf = _load_conf(None)
    compat = compat_dir if compat_dir is not None else default_compat_dir(home)
    tool_name = pino or pino_que_vale(conf, compat)
    appids = list_installed_appids(home)
    result = lock_games_to_pinned_proton(
        tool_name=tool_name,
        appids=appids,
        config_vdf=config_vdf,
        state_path=state_path,
        home=home,
        dry_run=dry_run,
        migrar_de=migrar_de,
        todos=todos,
        excluir=ler_jogos_fora_do_pino(fora_do_pino_path(home)),
        sem_entrada_de=lambda faltam: jogos_sem_entrada_nova(faltam, home=home),
        compat_dir=compat,
    )
    changes = result.get("changes")
    if isinstance(changes, dict):
        locked = sum(
            1 for c in changes.values()
            if isinstance(c, dict) and c.get("action") not in ("preservado", "migrado")
        )
        migrados = sum(
            1 for c in changes.values()
            if isinstance(c, dict) and c.get("action") == "migrado"
        )
        preservados = sum(
            1 for c in changes.values()
            if isinstance(c, dict) and c.get("action") == "preservado"
        )
    else:
        locked = 0
        migrados = 0
        preservados = 0
    status = result.get("status")
    return {
        "locked": locked,
        "migrated": migrados,
        "skipped": preservados,
        "errors": 1 if status == "erro" else 0,
        "status": status,
        "reason": result.get("reason"),
        "tool": tool_name,
        "detail": result,
    }


def unlock_games_from_pinned_proton(
    *,
    config_vdf: Path | None = None,
    state_path: Path | None = None,
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, object]:
    vdf = config_vdf if config_vdf is not None else default_config_vdf(home)
    state = state_path if state_path is not None else default_lock_state_path(home)
    result: dict[str, object] = {
        "status": "erro",
        "reason": "",
        "vdf": str(vdf),
        "reverted": 0,
        "backup": "",
    }
    try:
        data = json.loads(state.read_text(encoding="utf-8"))
    except OSError:
        result["status"] = "noop"
        result["reason"] = "sem_estado"
        return result
    except ValueError:
        result["reason"] = "estado_corrompido"
        return result
    tool_name = data.get("tool_name", "")
    changes = data.get("changes", {})
    if not tool_name or not isinstance(changes, dict) or not changes:
        result["status"] = "noop"
        result["reason"] = "estado_vazio"
        return result
    if not vdf.is_file():
        result["reason"] = "config_vdf_ausente"
        return result
    if not dry_run:
        refusal = _steam_gate()
        if refusal is not None:
            result["status"] = "recusado"
            result["reason"] = refusal
            return result
    try:
        with _uma_trava_por_vez(state, ativa=not dry_run):
            try:
                original = _ler_o_vdf(vdf)
                new_text, reverted = remove_compat_tool_mapping(
                    original, tool_name=tool_name, changes=changes
                )
            except OSError as exc:
                result["reason"] = str(exc)
                return result
            result["reverted"] = reverted
            if dry_run:
                result["status"] = "unlocked"
                result["reason"] = "dry_run"
                return result
            try:
                if reverted:
                    result["backup"] = _write_vdf_with_backup(vdf, new_text)
                    result["cache_da_placa"] = _recomecar_o_cache_da_placa(
                        vdf, original, new_text, home)
                state.unlink(missing_ok=True)
            except OSError as exc:
                result["reason"] = str(exc)
                return result
    except _TravaOcupadaError:
        result["status"] = "recusado"
        result["reason"] = "outra_trava_em_curso"
        return result
    if not dry_run:
        with contextlib.suppress(OSError):
            state.with_name(state.name + ".trava").unlink(missing_ok=True)
    result["status"] = "unlocked"
    return result


def destravar_um_jogo(
    appid: int | str,
    *,
    config_vdf: Path | None = None,
    state_path: Path | None = None,
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, object]:
    alvo = str(appid).strip()
    vdf = config_vdf if config_vdf is not None else default_config_vdf(home)
    state = state_path if state_path is not None else default_lock_state_path(home)
    result: dict[str, object] = {
        "status": "erro", "reason": "", "vdf": str(vdf), "reverted": 0, "backup": "",
    }
    try:
        data = json.loads(state.read_text(encoding="utf-8"))
    except OSError:
        result["status"] = "noop"
        result["reason"] = "sem_estado"
        return result
    except ValueError:
        result["reason"] = "estado_corrompido"
        return result
    tool_name = data.get("tool_name", "")
    changes = data.get("changes", {})
    if not tool_name or not isinstance(changes, dict) or alvo not in changes:
        result["status"] = "noop"
        result["reason"] = "nao_era_nosso"
        return result
    if not vdf.is_file():
        result["reason"] = "config_vdf_ausente"
        return result
    if not dry_run:
        refusal = _steam_gate()
        if refusal is not None:
            result["status"] = "recusado"
            result["reason"] = refusal
            return result
    try:
        with _uma_trava_por_vez(state, ativa=not dry_run):
            try:
                original = _ler_o_vdf(vdf)
                new_text, reverted = remove_compat_tool_mapping(
                    original, tool_name=tool_name, changes={alvo: changes[alvo]}
                )
            except OSError as exc:
                result["reason"] = str(exc)
                return result
            result["reverted"] = reverted
            if dry_run:
                result["status"] = "destravado"
                result["reason"] = "dry_run"
                return result
            try:
                if reverted:
                    result["backup"] = _write_vdf_with_backup(vdf, new_text)
                    result["cache_da_placa"] = _recomecar_o_cache_da_placa(
                        vdf, original, new_text, home)
                restante = {k: v for k, v in changes.items() if k != alvo}
                tmp = state.with_name(state.name + ".tmp")
                tmp.write_text(
                    json.dumps({**data, "changes": restante,
                                "updated_at": int(time.time())}, indent=2) + "\n",
                    encoding="utf-8",
                )
                tmp.replace(state)
            except OSError as exc:
                result["reason"] = str(exc)
                return result
    except _TravaOcupadaError:
        result["status"] = "recusado"
        result["reason"] = "outra_trava_em_curso"
        return result
    result["status"] = "destravado"
    return result


def destravar_os_de_fora(
    *,
    config_vdf: Path | None = None,
    state_path: Path | None = None,
    home: Path | None = None,
    fora: Sequence[str] | None = None,
) -> list[str]:
    nomes = list(fora) if fora is not None else ler_jogos_fora_do_pino(
        fora_do_pino_path(home)
    )
    destravados: list[str] = []
    for appid in nomes:
        resultado = destravar_um_jogo(
            appid, config_vdf=config_vdf, state_path=state_path, home=home
        )
        _dizer_os_que_recomecam("manter", resultado)
        if resultado.get("status") == "destravado":
            destravados.append(str(appid).strip())
    return destravados


def proton_major(tool_name: str) -> int | None:
    m = _GE_NAME_RE.match(tool_name)
    if m is not None:
        return int(m.group("major"))
    m = _VALVE_NAME_RE.match(tool_name)
    if m is None:
        return None
    digits = m.group("digits")
    if len(digits) == 1:
        return int(digits)
    if len(digits) == 2 and digits[0] in "12":
        return int(digits)
    return int(digits[0])


def list_installed_appids(home: Path | None = None) -> list[str]:
    out: set[str] = set()
    for library in _pastas_de_biblioteca(home):
        for manifest in sorted(library.glob("appmanifest_*.acf")):
            appid = manifest.stem.removeprefix("appmanifest_")
            if not appid.isdigit():
                continue
            try:
                text = manifest.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            name = ""
            for raw in text.splitlines():
                pair = _PAIR_RE.match(raw.strip())
                if pair is not None and _vdf_unescape(pair.group("key")).lower() == "name":
                    name = _vdf_unescape(pair.group("value"))
                    break
            if _TOOL_MANIFEST_RE.search(name):
                continue
            out.add(appid)
    out |= _atalhos_do_windows(home)
    return sorted(out, key=int)


def _atalhos_do_windows(home: Path | None = None) -> set[str]:
    return {a.appid for a in atalhos_de_fora(home) if a.e_do_windows}


def _pastas_de_biblioteca(home: Path | None = None) -> list[Path]:
    return pastas_steamapps(home)


_APPINFO_MAGICS = {0x07564428: 28, 0x07564429: 29}

_APPINFO_CABECALHO_DA_ENTRADA = 60


def _ler_cstring(buf: bytes, pos: int) -> tuple[str, int]:
    fim = buf.index(b"\0", pos)
    return buf[pos:fim].decode("utf-8", "replace"), fim + 1


def _ler_vdf_binario(
    buf: bytes, pos: int, chaves: list[str] | None, profundidade: int = 0
) -> tuple[dict[str, object], int]:
    if profundidade > 64:
        raise ValueError("appinfo.vdf aninhado demais")
    out: dict[str, object] = {}
    while True:
        tipo = buf[pos]
        pos += 1
        if tipo in (0x08, 0x0B):
            return out, pos
        if chaves is None:
            chave, pos = _ler_cstring(buf, pos)
        else:
            (indice,) = struct.unpack_from("<I", buf, pos)
            pos += 4
            chave = chaves[indice]
        valor: object
        if tipo == 0x00:
            valor, pos = _ler_vdf_binario(buf, pos, chaves, profundidade + 1)
        elif tipo == 0x01:
            valor, pos = _ler_cstring(buf, pos)
        elif tipo == 0x02:
            (valor,) = struct.unpack_from("<i", buf, pos)
            pos += 4
        elif tipo in (0x03, 0x04, 0x06):
            valor, pos = None, pos + 4
        elif tipo in (0x07, 0x0A):
            valor, pos = None, pos + 8
        elif tipo == 0x05:
            fim = pos
            while True:
                if fim + 2 > len(buf):
                    raise ValueError("string larga sem fim no appinfo.vdf")
                if buf[fim:fim + 2] == b"\0\0":
                    break
                fim += 2
            valor = buf[pos:fim].decode("utf-16-le", "replace")
            pos = fim + 2
        else:
            raise ValueError(f"tipo {tipo:#x} desconhecido no appinfo.vdf")
        out[chave] = valor


def _chave(mapa: object, nome: str) -> object:
    if not isinstance(mapa, dict):
        return None
    for k, v in mapa.items():
        if isinstance(k, str) and k.lower() == nome:
            return v
    return None


def _vdfs_do_appinfo(appinfo: Path, procurados: Collection[str]) -> Iterator[tuple[str, object]]:
    faltam = {str(a) for a in procurados}
    try:
        with appinfo.open("rb") as fh:
            cabeca = fh.read(8)
            if len(cabeca) < 8:
                raise ValueError("o cache de apps é curto demais")
            magia, _universo = struct.unpack("<II", cabeca)
            versao = _APPINFO_MAGICS.get(magia)
            if versao is None:
                raise ValueError(f"o cache de apps tem a magia desconhecida {magia:#x}")
            chaves: list[str] | None = None
            if versao >= 29:
                (tabela,) = struct.unpack("<q", fh.read(8))
                inicio_das_entradas = fh.tell()
                fh.seek(tabela)
                bruto = fh.read()
                (quantas,) = struct.unpack_from("<I", bruto, 0)
                chaves = [
                    s.decode("utf-8", "replace")
                    for s in bruto[4:].split(b"\0")[:quantas]
                ]
                fh.seek(inicio_das_entradas)
            while faltam:
                par = fh.read(8)
                if len(par) < 4:
                    break
                (appid,) = struct.unpack_from("<I", par, 0)
                if appid == 0 or len(par) < 8:
                    break
                (tamanho,) = struct.unpack_from("<I", par, 4)
                if str(appid) not in faltam:
                    fh.seek(tamanho, os.SEEK_CUR)
                    continue
                entrada = fh.read(tamanho)
                if len(entrada) < tamanho:
                    raise ValueError(f"a entrada do app {appid} acaba antes do tamanho")
                vdf, _ = _ler_vdf_binario(entrada, _APPINFO_CABECALHO_DA_ENTRADA, chaves)
                faltam.discard(str(appid))
                yield str(appid), vdf
    except (OSError, IndexError, struct.error) as erro:
        raise ValueError(f"o cache de apps não se lê: {erro}") from erro


def oslist_do_appinfo(
    appinfo: Path, appids: Collection[str]
) -> dict[str, str] | None:
    return _lido_do_appinfo(appinfo, appids, _oslist_do_app)


def _oslist_do_app(vdf: object) -> str:
    oslist = _chave(_chave(_chave(vdf, "appinfo"), "common"), "oslist")
    return oslist if isinstance(oslist, str) else ""


_Lido = TypeVar("_Lido")


def _lido_do_appinfo(
    appinfo: Path, appids: Collection[str], ler: Callable[[object], _Lido]
) -> dict[str, _Lido] | None:
    if not appids:
        return {}
    try:
        return {appid: ler(vdf) for appid, vdf in _vdfs_do_appinfo(appinfo, appids)}
    except ValueError:
        return None


_MASCARA_DO_STEAM_INPUT = "steamconfigurator3rdpartynative"


def mascara_do_desenvolvedor(vdf_do_app: object) -> int:
    raiz = _chave(vdf_do_app, "appinfo") or vdf_do_app
    valor = _chave(_chave(raiz, "config"), _MASCARA_DO_STEAM_INPUT)
    if isinstance(valor, bool):
        return 0
    if isinstance(valor, int):
        return max(valor, 0)
    if isinstance(valor, str) and valor.strip().isdigit():
        return int(valor.strip())
    return 0


def cache_de_apps_da_raiz(raiz: Path) -> Path:
    return raiz / "appcache" / "appinfo.vdf"


def steam_input_do_desenvolvedor(
    appinfo: Path, appids: Collection[str]
) -> set[str]:
    procurados = {str(a) for a in appids if str(a).isdigit()}
    if not procurados or not appinfo.exists():
        return set()
    return {
        appid
        for appid, vdf in _vdfs_do_appinfo(appinfo, procurados)
        if mascara_do_desenvolvedor(vdf)
    }


def _declara_linux(oslist: str) -> bool:
    return "linux" in {p.strip().lower() for p in oslist.split(",")}


_EXECUTAVEL_DO_WINDOWS = (".exe", ".bat", ".cmd")


def executaveis_no_linux_do_appinfo(
    appinfo: Path, appids: Collection[str]
) -> dict[str, tuple[str, ...]] | None:
    return _lido_do_appinfo(appinfo, appids, _executaveis_no_linux)


def _executaveis_no_linux(vdf: object) -> tuple[str, ...]:
    lancamentos = _chave(_chave(_chave(vdf, "appinfo"), "config"), "launch")
    if not isinstance(lancamentos, dict):
        return ()
    executaveis: list[str] = []
    for entrada in lancamentos.values():
        executavel = _chave(entrada, "executable")
        if not isinstance(executavel, str) or not executavel:
            continue
        oslist = _chave(_chave(entrada, "config"), "oslist")
        if isinstance(oslist, str) and oslist.strip() and not _declara_linux(oslist):
            continue
        executaveis.append(executavel)
    return tuple(executaveis)


def _oferece_o_windows_no_linux(executaveis: Sequence[str]) -> bool:
    return any(
        e.replace("\\", "/").rsplit("/", 1)[-1].lower().endswith(_EXECUTAVEL_DO_WINDOWS)
        for e in executaveis
    )


def _os_que_declaram_linux(appids: Sequence[str], oslist: dict[str, str] | None) -> list[str]:
    return [a for a in appids if oslist is not None and _declara_linux(oslist.get(a) or "")]


def jogos_que_o_global_nao_alcanca(
    appids: Sequence[str], *, home: Path | None = None
) -> set[str]:
    appinfo = default_steam_root(home) / "appcache" / "appinfo.vdf"
    de_fora = _atalhos_do_windows(home)
    return set(_os_que_declaram_linux(appids, oslist_do_appinfo(appinfo, appids))) | {
        a for a in appids if a in de_fora
    }


def jogos_sem_entrada_nova(
    appids: Sequence[str], *, home: Path | None = None
) -> set[str]:
    raiz = default_steam_root(home)
    appinfo = raiz / "appcache" / "appinfo.vdf"
    oslist = oslist_do_appinfo(appinfo, appids)
    linux = _os_que_declaram_linux(appids, oslist)
    lancamentos = executaveis_no_linux_do_appinfo(appinfo, linux) if linux else {}
    compatdatas = [lib / "compatdata" for lib in _pastas_de_biblioteca(home)]
    nativos: set[str] = set()
    de_fora = _atalhos_do_windows(home)
    for appid in appids:
        if appid in de_fora:
            continue
        declarado = oslist.get(appid) if oslist is not None else None
        if declarado is not None:
            if _declara_linux(declarado) and not _oferece_o_windows_no_linux(
                (lancamentos or {}).get(appid, ())
            ):
                nativos.add(appid)
            continue
        if not any((c / appid).is_dir() for c in compatdatas):
            nativos.add(appid)
    return nativos


_NOME_INTERNO_RE = re.compile(r'"(?P<nome>(?:\\.|[^"\\])+)"[^\n{]*\n\s*\{')


@dataclass(frozen=True)
class VersaoQueSobra:
    pasta: Path
    nomes: tuple[str, ...]
    tamanho: int


def nomes_internos(pasta: Path) -> tuple[str, ...]:
    try:
        texto = (pasta / "compatibilitytool.vdf").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return (pasta.name,)
    inicio = texto.find('"compat_tools"')
    if inicio < 0:
        return (pasta.name,)
    corpo = texto[inicio + len('"compat_tools"'):]
    abre = corpo.find("{")
    if abre < 0:
        return (pasta.name,)
    nomes: list[str] = []
    nivel = 0
    i = abre
    while i < len(corpo):
        ch = corpo[i]
        if ch == "{":
            nivel += 1
        elif ch == "}":
            nivel -= 1
            if nivel == 0:
                break
        elif ch == '"' and nivel == 1:
            achado = _NOME_INTERNO_RE.match(corpo, i)
            if achado is not None:
                nomes.append(_vdf_unescape(achado.group("nome")))
                i = achado.end() - 1
                continue
            fim = corpo.find('"', i + 1)
            i = fim if fim > 0 else len(corpo)
        elif ch == "/" and corpo.startswith("//", i):
            fim = corpo.find("\n", i)
            i = fim if fim > 0 else len(corpo)
            continue
        i += 1
    return tuple(nomes) or (pasta.name,)


def pino_que_vale(conf: dict[str, str], compat_dir: Path | None = None) -> str:
    return pino_que_vale_ou_motivo(conf, compat_dir)[0]


def pino_que_vale_ou_motivo(
    conf: dict[str, str], compat_dir: Path | None = None
) -> tuple[str, str]:
    nome = conf["name"]
    compat = compat_dir if compat_dir is not None else default_compat_dir()
    if caixa_da_steam.mora_na_caixa(compat):
        return nome, ""
    try:
        from hefesto_dualsense4unix.integrations import qualificar_proton as qp

        melhor, ordem_do_melhor = nome, qp.ordem_da_versao(nome)
        if ordem_do_melhor == (-1, -1):
            return nome, ""
        fixada = compat / nome if pinned_proton_installed(nome, compat) else None
        recibo = qp.recibo_do_repositorio()
        for pasta in sorted(compat.iterdir()):
            if pasta.is_symlink() or not pasta.is_dir():
                continue
            if not pinned_proton_installed(pasta.name, compat):
                continue
            ordem = qp.ordem_da_versao(pasta.name)
            if ordem <= ordem_do_melhor or qp.reprovada_pela_rodada(pasta.name, recibo):
                continue
            if not qp.ficha(pasta, fixada).passou:
                continue
            melhor, ordem_do_melhor = pasta.name, ordem
        return melhor, ""
    except Exception as erro:
        return nome, f"{type(erro).__name__}: {erro}"


def conf_que_vale(conf: dict[str, str], compat_dir: Path | None = None) -> dict[str, str]:
    return conf_que_vale_ou_motivo(conf, compat_dir)[0]


def conf_que_vale_ou_motivo(
    conf: dict[str, str], compat_dir: Path | None = None
) -> tuple[dict[str, str], str]:
    compat = compat_dir if compat_dir is not None else default_compat_dir()
    vale, motivo = pino_que_vale_ou_motivo(conf, compat)
    if vale == conf["name"]:
        return conf, motivo
    return {**conf, "name": vale, "sha256": _read_manifest_sha256(vale, compat) or "",
            "instalada": "1"}, motivo


PROTON_MINIMO = (11, 7)


def _onde_ja_esta(proprio: Path, nome: str, compat: Path | None) -> Path | None:
    if compat is not None and pinned_proton_installed(nome, compat):
        return compat / nome
    return proprio / nome if pinned_proton_installed(nome, proprio) else None


def _o_pino_que_a_casa_ve(proprio: Path, pino: str, *, conf: dict[str, str], compat: Path,
                          cache: Path, extrair: bool, ve_a_steam: bool) -> Path | None:
    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    da_casa = pino_que_vale(conf, proprio)
    candidatos = sorted(dict.fromkeys((pino, da_casa)), key=qp.ordem_da_versao, reverse=True)
    do_host = None if caixa_da_steam.mora_na_caixa(compat) else compat
    vista = do_host if ve_a_steam else None
    for nome in dict.fromkeys((*candidatos, conf["name"])):
        achado = _onde_ja_esta(proprio, nome, vista)
        if achado is not None:
            return achado
        sha = (_read_manifest_sha256(nome, do_host)
               if do_host is not None and nome != conf["name"] else None)
        if extrair and sha and (cache / f"{nome}.tar.gz").is_file():
            proprio.mkdir(parents=True, exist_ok=True)
            ensure_pinned_proton({"name": nome, "url": "", "sha256": sha}, compat_dir=proprio,
                                 cache_dir=cache, downloader=None)
            if pinned_proton_installed(nome, proprio):
                return proprio / nome
    if not extrair or not (cache / f"{conf['name']}.tar.gz").is_file():
        return None
    proprio.mkdir(parents=True, exist_ok=True)
    ensure_pinned_proton(conf, compat_dir=proprio, cache_dir=cache, downloader=None)
    return proprio / conf["name"] if pinned_proton_installed(conf["name"], proprio) else None


def onde_o_heroic_ve_o_pino(pasta: Path, pino: str, *, conf: dict[str, str], compat: Path,
                            cache: Path, extrair: bool = True) -> Path | None:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import e_da_caixa_do_flatpak

    return _o_pino_que_a_casa_ve(pasta / "tools" / "proton", pino, conf=conf, compat=compat,
                                 cache=cache, extrair=extrair,
                                 ve_a_steam=not e_da_caixa_do_flatpak(pasta))


def quem_usa_o_proton(home: Path | None = None) -> tuple[str, ...]:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    quem: list[str] = []
    try:
        if steam_root_ou_recusa(home).raiz is not None:
            quem.append("Steam")
        if censo.pastas_que_existem("Heroic", home):
            quem.append("Heroic")
    except OSError as erro:
        print(f"[proton-pin] não consegui ler {erro.filename or 'a pasta'}: {erro.strerror}",
              file=sys.stderr)
    quem += [bloco.rotulo for bloco, _ in censo.que_fixam_o_proton(home)]
    if censo.atalhos_do_umu_avulso(home):
        quem.append("umu")
    quem += [e.bloco.rotulo for e in censo.lancadores_das_extensoes()
             if e.bloco.fixador is not None]
    quem += [v.nome for v in censo.lancadores_que_viraram_extensao(home) if v.proton]
    return tuple(dict.fromkeys(quem))


def _tarball_do_conf(conf: dict[str, str], cache: Path) -> Path | None:
    tarball = cache / f"{conf['name']}.tar.gz"
    return tarball if tarball.is_file() else None


def _fixar_a_extensao(
    fixador: FixadorPorProcesso, pino: str, conf: dict[str, str], compat: Path, cache: Path,
    lar: Path, bwrap: str | bool | None, *, modo: str = "fixar",
    proton_em: dict[Path, Path | None] | None = None,
) -> FixadoNoLancador:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    return censo.fixar_por_processo(
        fixador, nome=pino,
        pino_dir=(compat / pino if pinned_proton_installed(pino, compat)
                  and not caixa_da_steam.mora_na_caixa(compat) else None),
        tarball=_tarball_do_conf(conf, cache), lar=lar, bwrap=bwrap, modo=modo,
        proton_em=proton_em)


def _fixar_o_de_fabrica(
    bloco: LancadorDaModificacao, pastas: tuple[Path, ...], pino: str, conf: dict[str, str],
    compat: Path, cache: Path, lar: Path, escrever: bool,
) -> FixadoNoLancador:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    assert bloco.fixador is not None
    rodar = functools.partial(_fixar_a_extensao, bloco.fixador, pino, conf, compat, cache, lar,
                              bwrap=None)
    pedem = (rodar(modo="medir", proton_em=dict.fromkeys(pastas)).proton_em if escrever
             else frozenset())
    na_casa: dict[Path, Path | None] = {}
    for pasta in pastas:
        na_casa[pasta] = None
        with contextlib.suppress(OSError):
            na_casa[pasta] = _o_pino_que_a_casa_ve(
                pasta, pino, conf=conf, compat=compat, cache=cache, extrair=str(pasta) in pedem,
                ve_a_steam=False)
    modo = "medir" if not escrever else (
        "aberto" if censo.programa_aberto(bloco.comandos) else "fixar")
    return rodar(modo=modo, proton_em=na_casa)


def fixar_a_extensao_que_ligou(mod_id: str, *, lugares: object = None) -> FixadoNoLancador:
    return apontar_os_lancadores_para_o_pino(so=mod_id, lugares=lugares)


def apontar_os_lancadores_para_o_pino(
    home: Path | None = None,
    *,
    conf: dict[str, str] | None = None,
    compat_dir: Path | None = None,
    cache_dir: Path | None = None,
    escrever: bool = True,
    bwrap: str | bool | None = True,
    so: str | None = None,
    lugares: object = None,
) -> FixadoNoLancador:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    try:
        conf = conf if conf is not None else _load_conf(None)
        compat = compat_dir if compat_dir is not None else default_compat_dir(home)
        cache = cache_dir if cache_dir is not None else default_cache_dir(home)
        pino = pino_que_vale(conf, compat)
        lar = home if home is not None else Path.home()
    except Exception:
        return censo.FixadoNoLancador()
    total = 0
    fora: list[censo.ForaDoPino] = []
    if so is not None:
        extensoes = censo.lancadores_das_extensoes() if lugares is None else (
            censo.lancadores_das_extensoes(lugares))
        for ext in extensoes:
            bloco = ext.bloco
            if bloco.chave != so or bloco.fixador is None or not escrever:
                continue
            feito = _fixar_a_extensao(bloco.fixador, pino, conf, compat, cache, lar, bwrap)
            total += feito.reescritas
            fora.extend(feito.fora)
        return censo.FixadoNoLancador(total, tuple(fora))
    pastas, ilegiveis = censo.casas_do_heroic(home)
    fora.extend(ilegiveis)
    for pasta in pastas:
        try:
            pino_dir = onde_o_heroic_ve_o_pino(pasta, pino, conf=conf, compat=compat,
                                               cache=cache, extrair=escrever)
        except OSError:
            pino_dir = None
        feito = censo.fixar_o_heroic(pasta, pino_dir, escrever=escrever)
        total += feito.reescritas
        fora.extend(feito.fora)
    for bloco, pastas_do_proton in censo.que_fixam_o_proton(home):
        feito = _fixar_o_de_fabrica(bloco, pastas_do_proton, pino, conf, compat, cache, lar,
                                    escrever)
        total += feito.reescritas
        fora.extend(feito.fora)
    fora.extend(censo.ForaDoPino("umu", nome, censo.PORQUE_UMU_AVULSO)
                for nome in censo.atalhos_do_umu_avulso(home))
    cuidadas: set[str] = set()
    pelo_proton = censo.viraram_extensao_pelo_proton()
    for ext in censo.lancadores_das_extensoes():
        bloco = ext.bloco
        if bloco.fixador is not None and escrever:
            cuidadas.add(bloco.chave)
            feito = _fixar_a_extensao(bloco.fixador, pino, conf, compat, cache, lar, bwrap)
            total += feito.reescritas
            fora.extend(feito.fora)
            continue
        porque = censo.PORQUE_AINDA_NAO if bloco.fixador else censo.PORQUE_SEM_FIXADOR
        if bloco.leitor is not None:
            cuidadas.add(bloco.chave)
            lida = censo.ler_por_processo(bloco.leitor)
            fora.extend(censo.fora_do_pino_nos_jogos(bloco.chave, lida.jogos, pino,
                                                     porque=porque))
        elif bloco.chave in pelo_proton and bloco.fixador is None:
            cuidadas.add(bloco.chave)
            fora.append(censo.ForaDoPino(bloco.chave, "", porque))
    for antigo in censo.lancadores_que_viraram_extensao(home):
        if antigo.proton and antigo.chave not in cuidadas:
            fora.append(censo.ForaDoPino(antigo.chave, "", censo.PORQUE_SEM_A_EXTENSAO))
    return censo.FixadoNoLancador(total, tuple(fora))


def _tamanho_da_pasta(pasta: Path) -> int:
    total = 0
    for raiz, _dirs, arquivos in os.walk(pasta, followlinks=False):
        for nome in arquivos:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(raiz, nome)).st_size
    return total


def versoes_que_sobram(
    home: Path | None = None,
    *,
    pino: str | None = None,
) -> list[VersaoQueSobra]:
    raiz, _recusa = steam_root_ou_recusa(home)
    if raiz is None:
        return []
    try:
        nome_do_pino = pino if pino is not None else pino_que_vale(
            _load_conf(None), raiz / "compatibilitytools.d")
        mapa = extract_compat_tool_mapping(
            (raiz / "config" / "config.vdf").read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError, KeyError):
        return []
    usadas = {nome_do_pino, *mapa.values()}
    try:
        from hefesto_dualsense4unix.integrations.censo_dos_lancadores import proton_em_uso

        dos_outros = proton_em_uso(home)
    except Exception:
        return []
    if dos_outros.duvida:
        return []
    usadas_dos_outros = {n.casefold() for n in dos_outros.versoes}
    compat = raiz / "compatibilitytools.d"
    if not pinned_proton_installed(nome_do_pino, compat):
        return []
    try:
        pastas = sorted(p for p in compat.iterdir() if p.is_dir() and not p.is_symlink())
    except OSError:
        return []
    sobras: list[VersaoQueSobra] = []
    for pasta in pastas:
        if _extracao_viva(pasta) or not (pasta / MANIFEST_BASENAME).is_file():
            continue
        nomes = nomes_internos(pasta)
        if not all(e_da_familia_proton(n) for n in nomes):
            continue
        if usadas.intersection(nomes) or pasta.name in usadas:
            continue
        if usadas_dos_outros.intersection(n.casefold() for n in (*nomes, pasta.name)):
            continue
        sobras.append(VersaoQueSobra(pasta, nomes, _tamanho_da_pasta(pasta)))
    return sobras


def _em_uso(pasta: Path) -> bool:
    alvo = str(pasta.resolve())
    prefixo = alvo + os.sep
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        with contextlib.suppress(OSError):
            exe = os.readlink(f"/proc/{pid}/exe")
            if exe == alvo or exe.startswith(prefixo):
                return True
        with contextlib.suppress(OSError):
            linha = Path(f"/proc/{pid}/cmdline").read_bytes()
            if prefixo.encode() in linha:
                return True
    return False


def _apagar_de_vez(pasta: Path) -> str | None:
    try:
        shutil.rmtree(pasta)
    except OSError as exc:
        return exc.strerror or str(exc) or type(exc).__name__
    return None


_PORQUE_A_STEAM_BARRA = {
    "steam_aberta": "a Steam está aberta",
    "jogo_da_steam_aberto": "há um jogo da Steam aberto",
}


def desinstalar_as_que_sobram(
    sobras: Sequence[VersaoQueSobra],
    *,
    apagar: Callable[[Path], str | None] = _apagar_de_vez,
    em_uso: Callable[[Path], bool] = _em_uso,
    steam_barra: Callable[[], str | None] = _steam_gate,
) -> tuple[list[VersaoQueSobra], dict[str, str]]:
    saiu: list[VersaoQueSobra] = []
    recusadas: dict[str, str] = {}
    barra = steam_barra()
    if barra:
        porque = _PORQUE_A_STEAM_BARRA.get(barra, barra)
        return saiu, {s.pasta.name: porque for s in sobras}
    for sobra in sobras:
        if not _e_pasta_de_proton(sobra.pasta) or not sobra.pasta.is_dir():
            recusadas[sobra.pasta.name] = "não está mais em compatibilitytools.d"
            continue
        motivo: str | None
        try:
            if em_uso(sobra.pasta):
                recusadas[sobra.pasta.name] = "em uso agora"
                continue
            motivo = apagar(sobra.pasta)
        except Exception as exc:
            motivo = str(exc) or type(exc).__name__
        if motivo is None:
            saiu.append(sobra)
        else:
            recusadas[sobra.pasta.name] = motivo
    return saiu, recusadas


def _e_pasta_de_proton(pasta: Path) -> bool:
    pai = pasta.parent
    return pai.name == "compatibilitytools.d" or (
        pai.name == "proton" and pai.parent.name == "tools")


def sobras_das_casas_do_heroic(home: Path | None = None, *,
                               compat_dir: Path | None = None) -> list[VersaoQueSobra]:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    try:
        compat = compat_dir if compat_dir is not None else default_compat_dir(home)
        pino = pino_que_vale(_load_conf(None), compat)
        uso = censo.proton_em_uso(home)
        if uso.duvida:
            return []
        usadas = {n.casefold() for n in uso.versoes} | {pino.casefold()}
        sobras: list[VersaoQueSobra] = []
        for casa in censo.casas_do_heroic(home)[0]:
            tools = casa / "tools" / "proton"
            if not tools.is_dir():
                continue
            if not (pinned_proton_installed(pino, tools)
                    or pinned_proton_installed(pino, compat)):
                continue
            for pasta in sorted(p for p in tools.iterdir() if p.is_dir() and not p.is_symlink()):
                if not (pasta / MANIFEST_BASENAME).is_file():
                    continue
                nomes = nomes_internos(pasta)
                if not all(e_da_familia_proton(n) for n in nomes):
                    continue
                if usadas.intersection(n.casefold() for n in (*nomes, pasta.name)):
                    continue
                sobras.append(VersaoQueSobra(pasta, nomes, _tamanho_da_pasta(pasta)))
        return sobras
    except Exception:
        return []


GE_ULTIMA_API = "https://api.github.com/repos/GloriousEggroll/proton-ge-custom/releases/latest"
GE_RELEASES_API = "https://api.github.com/repos/GloriousEggroll/proton-ge-custom/releases?per_page=10"
MARCAS_DE_NAO_USE = ("do not use", "don't use", "bugged", "broken")
ULTIMA_DO_GE_BASENAME = "ultima-do-ge.json"
INTERVALO_DA_CONSULTA_S = 6 * 3600
PRAZO_DA_CONSULTA_S = 30
TRAVA_DA_CONSULTA = ".ultima-do-ge.trava"


PodeSubir = Callable[[str, float], bool]


@dataclass(frozen=True)
class Atualizacao:
    estado: str
    versao: str = ""
    detalhe: str = ""


def _ler_da_rede(url: str) -> bytes:
    pedido = urllib.request.Request(url, headers={
        "User-Agent": "hefesto-dualsense4unix", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(pedido, timeout=PRAZO_DA_CONSULTA_S) as resposta:
        return bytes(resposta.read(1024 * 1024))


def a_ultima_do_ge(release: dict[str, object]) -> tuple[str, str, str] | None:
    ativos = release.get("assets")
    if not isinstance(ativos, list):
        return None
    urls = {str(a.get("name", "")): str(a.get("browser_download_url", ""))
            for a in ativos if isinstance(a, dict)}
    for nome, url in sorted(urls.items()):
        if not (nome.startswith("GE-Proton") and nome.endswith("-x86_64.tar.gz")):
            continue
        base = nome[: -len(".tar.gz")]
        soma = urls.get(f"{base}.sha512sum")
        if soma and url:
            return base, url, soma
    return None


def marcada_pelo_autor(release: dict[str, object]) -> bool:
    titulo = str(release.get("name") or "").lower()
    return bool(release.get("prerelease")) or any(m in titulo for m in MARCAS_DE_NAO_USE)


def marcadas_no_registro(registro: dict[str, object]) -> frozenset[str]:
    lista = registro.get("marcadas_pelo_autor")
    return frozenset(str(n) for n in lista) if isinstance(lista, list) else frozenset()


def _a_mais_nova_sem_marca(ler: Callable[[str], bytes], marcadas: list[str],
                           corte: float | None = None) -> dict[str, object] | None:
    lista = json.loads(ler(GE_RELEASES_API).decode("utf-8"))
    for release in lista if isinstance(lista, list) else []:
        if not isinstance(release, dict):
            continue
        dela = a_ultima_do_ge(release)
        if dela is None:
            continue
        if marcada_pelo_autor(release):
            marcadas.append(dela[0])
        elif _passou_do_corte(release, corte):
            return release
    return None


def _anotar_as_marcadas(cache: Path, marcadas: Sequence[str]) -> None:
    registro = _ler_registro(cache)
    juntas = list(dict.fromkeys([*marcadas_no_registro(registro), *marcadas]))
    if set(juntas) != marcadas_no_registro(registro):
        _gravar_registro(cache, {**registro, "marcadas_pelo_autor": sorted(juntas)[-20:]})


def _publicada_em(release: dict[str, object]) -> float:
    from hefesto_dualsense4unix.app.actions.atualizador import data_do_github

    return data_do_github(str(release.get("published_at") or ""))


def _passou_do_corte(release: dict[str, object], corte: float | None) -> bool:
    from hefesto_dualsense4unix.app.actions.atualizador import passou_a_quarentena

    return passou_a_quarentena(_publicada_em(release), corte)


def _ler_registro(cache: Path) -> dict[str, object]:
    try:
        dado = json.loads((cache / ULTIMA_DO_GE_BASENAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dado if isinstance(dado, dict) else {}


def _enderecos(registro: dict[str, object]) -> dict[str, str]:
    guardados = registro.get("url_de")
    return {str(k): str(v) for k, v in guardados.items()} if isinstance(guardados, dict) else {}


def _gravar_registro(cache: Path, registro: dict[str, object]) -> None:
    antes = _ler_registro(cache)
    for chave in ("segurada", "anterior", "anterior_sha256", "anterior_em", "anterior_url",
                  "marcadas_pelo_autor"):
        if antes.get(chave) and chave not in registro:
            registro = {**registro, chave: antes[chave]}
    enderecos = {**_enderecos(antes), **_enderecos(registro)}
    if registro.get("name") and registro.get("url"):
        enderecos[str(registro["name"])] = str(registro["url"])
    registro = {**registro, "url_de": dict(list(enderecos.items())[-3:])}
    cache.mkdir(parents=True, exist_ok=True)
    tmp = cache / f".{ULTIMA_DO_GE_BASENAME}.tmp"
    tmp.write_text(json.dumps(registro, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(cache / ULTIMA_DO_GE_BASENAME)


def _sha512_do_arquivo(path: Path) -> str:
    digest = hashlib.sha512()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def baixar_a_ultima_do_ge(
    cache: Path,
    *,
    ler: Callable[[str], bytes] = _ler_da_rede,
    baixar: Callable[[str, Path], None] = baixar_a_release,
    agora: Callable[[], float] = time.time,
    forcar: bool = False,
    corte: float | None = None,
    pode: PodeSubir | None = None,
    recuar: bool = False,
) -> Atualizacao:
    import fcntl

    try:
        cache.mkdir(parents=True, exist_ok=True)
        fd = os.open(cache / TRAVA_DA_CONSULTA, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as exc:
        return Atualizacao("falhou", "", f"a trava do cache não abre: {exc}")
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return Atualizacao("em_andamento", "", "outro processo está baixando")
        return _baixar_com_a_trava(cache, ler=ler, baixar=baixar, agora=agora, forcar=forcar,
                                   corte=corte, pode=pode, recuar=recuar)
    finally:
        os.close(fd)


def _baixar_com_a_trava(cache: Path, *, ler: Callable[[str], bytes],
                        baixar: Callable[[str, Path], None], agora: Callable[[], float],
                        forcar: bool, corte: float | None = None,
                        pode: PodeSubir | None = None, recuar: bool = False) -> Atualizacao:
    registro = _ler_registro(cache)
    try:
        consultada = float(str(registro.get("consultada_em", 0) or 0))
    except ValueError:
        consultada = 0.0
    nome_antigo = str(registro.get("name", ""))
    if (not forcar and agora() - consultada < INTERVALO_DA_CONSULTA_S
            and (registro.get("espera") or (nome_antigo
                 and (cache / f"{nome_antigo}.tar.gz").is_file()))):
        return Atualizacao("em_cache", nome_antigo, "consultada há pouco")
    marcadas: list[str] = []
    try:
        release = json.loads(ler(GE_ULTIMA_API).decode("utf-8"))
        recuo = corte if recuar else None
        if isinstance(release, dict) and (marcada_pelo_autor(release)
                                          or not _passou_do_corte(release, recuo)):
            marcadas.extend(a[0] for a in [a_ultima_do_ge(release)]
                            if a and marcada_pelo_autor(release))
            release = _a_mais_nova_sem_marca(ler, marcadas, recuo)
        achada = a_ultima_do_ge(release) if isinstance(release, dict) else None
    except Exception as exc:
        return Atualizacao("nao_consultado", nome_antigo, str(exc) or type(exc).__name__)
    finally:
        _anotar_as_marcadas(cache, marcadas)
    if achada is None and marcadas:
        return Atualizacao("marcada", nome_antigo, f"{marcadas[0]} marcada pelo autor")
    if achada is None or not isinstance(release, dict):
        return Atualizacao("nao_consultado", nome_antigo, "a release não traz o tarball x86_64")
    nome, url, url_da_soma = achada
    registro = _ler_registro(cache)
    reprovada = reprovada_no_registro(registro) if nome == nome_antigo else ""
    if reprovada:
        _gravar_registro(cache, {**registro, "consultada_em": agora()})
        return Atualizacao("reprovou", nome, reprovada)
    if nome != nome_antigo and not _passou_do_corte(release, corte):
        return Atualizacao("em_quarentena", nome_antigo, f"{nome} ainda na quarentena")
    publicada_em = _publicada_em(release)
    if pode is not None and not pode(nome, publicada_em):
        _gravar_registro(cache, {**registro, "consultada_em": agora(), "espera": nome,
                                 **({"publicada_em": publicada_em} if nome == nome_antigo else {})})
        return Atualizacao("espera_o_gesto", nome)
    tarball = cache / f"{nome}.tar.gz"
    sha256_guardado = str(registro.get("sha256", ""))
    if nome == nome_antigo and tarball.is_file() and sha256_guardado:
        try:
            igual = sha256_of_file(tarball) == sha256_guardado
        except OSError as exc:
            return Atualizacao("falhou", nome, f"o tarball do cache não se lê: {exc}")
        if igual:
            _gravar_registro(cache, {**registro, "publicada_em": publicada_em,
                                     "consultada_em": agora()})
            return Atualizacao("em_cache", nome)
    try:
        esperado = ler(url_da_soma).decode("utf-8").split()[0].lower()
    except Exception as exc:
        return Atualizacao("nao_consultado", nome, f"o sha512 não veio: {exc}")
    parcial = cache / f"{nome}.tar.gz.hefesto-download"
    try:
        if tarball.is_file() and _sha512_do_arquivo(tarball) == esperado:
            _gravar_registro(cache, {"name": nome, "url": url, "publicada_em": publicada_em,
                                     "sha256": sha256_of_file(tarball), "consultada_em": agora()})
            return Atualizacao("em_cache", nome)
        baixar(url, parcial)
        if _sha512_do_arquivo(parcial) != esperado:
            parcial.unlink(missing_ok=True)
            return Atualizacao("checksum", nome, f"o sha512 de {url} não é o publicado")
        sha256 = sha256_of_file(parcial)
        parcial.replace(tarball)
        _gravar_registro(cache, {"name": nome, "url": url, "sha256": sha256,
                                 "publicada_em": publicada_em, "consultada_em": agora()})
    except OSError as exc:
        return Atualizacao("falhou", nome, str(exc))
    return Atualizacao("baixada", nome)


def instalar_a_ultima_do_cache(
    conf: dict[str, str],
    *,
    compat_dir: Path,
    cache_dir: Path,
    steam_barra: Callable[[], str | None] | None = None,
    pode: PodeSubir | None = None,
) -> Atualizacao:
    registro = _ler_registro(cache_dir)
    nome, sha = str(registro.get("name", "")), str(registro.get("sha256", ""))
    if not nome or not sha or not (cache_dir / f"{nome}.tar.gz").is_file():
        return Atualizacao("sem_candidata")
    if nome == str(registro.get("segurada", "")):
        return Atualizacao("segurada", nome)
    if nome in marcadas_no_registro(registro):
        return Atualizacao("marcada", nome, MARCADA_PELO_AUTOR)
    reprovada = reprovada_no_registro(registro)
    if reprovada:
        return Atualizacao("reprovou", nome, reprovada)
    with trava_do_compat(compat_dir):
        return _instalar_sob_a_trava(conf, registro, nome, sha, compat_dir=compat_dir,
                                     cache_dir=cache_dir, steam_barra=steam_barra, pode=pode)


def reprovada_no_registro(registro: dict[str, object]) -> str:
    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    visto = registro.get("reprovada")
    if not isinstance(visto, dict) or visto.get("name") != registro.get("name") \
            or visto.get("sha256") != registro.get("sha256") \
            or visto.get("contrato") != qp.contrato_da_ficha():
        return ""
    return str(visto.get("porque") or "a ficha não passou")


def _instalar_sob_a_trava(conf: dict[str, str], registro: dict[str, object], nome: str, sha: str,
                          *, compat_dir: Path, cache_dir: Path,
                          steam_barra: Callable[[], str | None] | None,
                          pode: PodeSubir | None) -> Atualizacao:
    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    extraida = conferida = False
    try:
        vale = pino_que_vale(conf, compat_dir)
        if qp.ordem_da_versao(nome) <= qp.ordem_da_versao(vale):
            return Atualizacao("em_dia", vale)
        vetada = qp.reprovada_pela_rodada(nome, qp.recibo_do_repositorio())
        if vetada:
            return Atualizacao("reprovou", nome, f"a rodada reprovou: {vetada}")
        if pinned_proton_installed(nome, compat_dir):
            return Atualizacao("reprovou", nome, "instalada e fora da ficha")
        if pode is not None and not pode(nome, _publicada_no_registro(registro)):
            return Atualizacao("espera_o_gesto", nome)
        barra = (steam_barra or _steam_gate)()
        if barra:
            return Atualizacao("espera_a_steam", nome, _PORQUE_A_STEAM_BARRA.get(barra, barra))
        if not compat_dir.parent.is_dir():
            return Atualizacao("sem_steam", nome)
        resultado = ensure_pinned_proton({"name": nome, "url": str(registro.get("url", "")),
                                          "sha256": sha}, compat_dir=compat_dir,
                                         cache_dir=cache_dir, downloader=None)
        if not pinned_proton_installed(nome, compat_dir):
            return Atualizacao("falhou", nome, resultado.detail)
        extraida = True
        if pino_que_vale(conf, compat_dir) == nome:
            conferida = True
            tar_velha = cache_dir / f"{vale}.tar.gz"
            sha_velha = _read_manifest_sha256(vale, compat_dir) or (
                sha256_of_file(tar_velha) if tar_velha.is_file() else "")
            antes = _ler_registro(cache_dir)
            _gravar_registro(cache_dir, {**antes, "anterior": vale,
                                         "anterior_sha256": sha_velha, "anterior_em": time.time(),
                                         "anterior_url": _url_da(vale, conf, antes)})
            return Atualizacao("instalada", nome)
        fixada = compat_dir / vale if pinned_proton_installed(vale, compat_dir) else None
        porque = "; ".join(qp.ficha(compat_dir / nome, fixada).faltas) or "a ficha não passou"
        shutil.rmtree(compat_dir / nome, ignore_errors=True)
        _gravar_registro(cache_dir, {**_ler_registro(cache_dir), "reprovada": {
            "name": nome, "sha256": sha, "contrato": qp.contrato_da_ficha(), "porque": porque}})
        return Atualizacao("reprovou", nome, porque)
    except Exception as exc:
        if extraida and not conferida:
            shutil.rmtree(compat_dir / nome, ignore_errors=True)
        return Atualizacao("falhou", nome, str(exc) or type(exc).__name__)


def segurar(cache: Path, nome: str) -> None:
    _gravar_registro(cache, {**_ler_registro(cache), "segurada": nome})


def voltar_a_anterior(compat: Path, cache: Path) -> str:
    registro = _ler_registro(cache)
    velha = str(registro.get("anterior", ""))
    if not velha:
        return "sem versão anterior"
    return _voltar_para(velha, str(registro.get("anterior_sha256", "")),
                        str(registro.get("anterior_url", "")), compat=compat, cache=cache)


def _voltar_para(velha: str, sha: str, url: str, *, compat: Path, cache: Path,
                 conf: dict[str, str] | None = None) -> str:
    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    barra = _steam_gate()
    if barra:
        return _PORQUE_A_STEAM_BARRA.get(barra, barra)
    with trava_do_compat(compat):
        conf = conf if conf is not None else _load_conf(None)
        nova = pino_que_vale(conf, compat)
        if nova == velha:
            return "a anterior já é a de agora"
        if _em_uso(compat / nova):
            return f"{nova} está em uso agora"
        extraida = False
        if not pinned_proton_installed(velha, compat):
            if not sha:
                return f"{velha} não está no cache"
            ensure_pinned_proton({"name": velha, "url": url, "sha256": sha}, compat_dir=compat,
                                 cache_dir=cache, downloader=baixar_a_release if url else None)
            if not pinned_proton_installed(velha, compat):
                logger.warning("proton_nao_voltou_do_cache", versao=velha, pela_rede=bool(url))
                return f"{velha} {NAO_VOLTOU_DO_CACHE}"
            extraida = True
        falta = qp.reprovada_pela_rodada(velha, qp.recibo_do_repositorio()) or "; ".join(
            qp.ficha(compat / velha).faltas)
        if falta:
            if extraida:
                shutil.rmtree(compat / velha, ignore_errors=True)
            registro = _ler_registro(cache)
            if registro.get("name") == velha and registro.get("sha256") == sha:
                _gravar_registro(cache, {**registro, "reprovada": {
                    "name": velha, "sha256": sha, "contrato": qp.contrato_da_ficha(),
                    "porque": falta}})
            return f"{velha} não passa na ficha: {falta}"
        travado = lock_proton_for_all_games(conf=conf, todos=True, pino=velha)
        if travado.get("status") in ("erro", "recusado"):
            motivo = str(travado.get("reason") or travado.get("status"))
            return _PORQUE_A_STEAM_BARRA.get(motivo, motivo)
        segurar(cache, nova)
        _gravar_registro(cache, {**_ler_registro(cache), "anterior": ""})
        shutil.rmtree(compat / nova, ignore_errors=True)
        apontar_os_lancadores_para_o_pino(conf=conf)
    return ""


def _publicada_no_registro(registro: dict[str, object]) -> float:
    try:
        return float(str(registro.get("publicada_em") or 0))
    except ValueError:
        return 0.0


def _quem_pode_subir(conf: dict[str, str], compat: Path, cache: Path) -> PodeSubir:
    from hefesto_dualsense4unix.app.actions.atualizador import (
        corte_da_quarentena,
        passou_a_quarentena,
        pode_subir_sozinho,
    )
    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    def pode(nome: str, publicada_em: float) -> bool:
        registro = _ler_registro(cache)
        vale = pino_que_vale(conf, compat)
        if qp.ordem_da_versao(nome) <= qp.ordem_da_versao(vale) or registro.get("primeira") == nome:
            return True
        agora = time.time()
        if not passou_a_quarentena(publicada_em, corte_da_quarentena(agora, peca="proton")):
            return False
        outra = {**registro, "name": ""} if registro.get("name") == nome else registro
        return (_preso_na_marcada(outra, vale)
                or pode_subir_sozinho("proton", agora, publicada_em=publicada_em))

    return pode


def _preso_na_marcada(registro: dict[str, object], vale: str,
                      pode: PodeSubir | None = None) -> bool:
    return (vale in marcadas_no_registro(registro)
            and _para_onde_sair(registro, vale, pode) is None)


def _para_onde_sair(registro: dict[str, object], vale: str, pode: PodeSubir | None = None,
                    ) -> tuple[str, str, str] | None:
    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    fora = {vale, str(registro.get("segurada", "")), *marcadas_no_registro(registro)}
    candidatas = [
        (str(registro.get("name", "")), str(registro.get("sha256", "")),
         str(registro.get("url", "")), bool(reprovada_no_registro(registro))),
        (str(registro.get("anterior", "")), str(registro.get("anterior_sha256", "")),
         str(registro.get("anterior_url", "")), False),
    ]
    boas = [(nome, sha, url) for nome, sha, url, reprovada in candidatas
            if nome and sha and nome not in fora and not reprovada
            and (pode is None or pode(nome, _publicada_no_registro(registro)))]
    return max(boas, key=lambda c: qp.ordem_da_versao(c[0]), default=None)


def sair_da_marcada(conf: dict[str, str], *, compat_dir: Path, cache_dir: Path,
                    pode: PodeSubir | None = None) -> Atualizacao:
    registro = _ler_registro(cache_dir)
    vale = pino_que_vale(conf, compat_dir)
    if vale not in marcadas_no_registro(registro):
        return Atualizacao("em_dia", vale)
    alvo = _para_onde_sair(registro, vale, pode)
    if alvo is None:
        return Atualizacao("marcada", vale, "marcada pelo autor e sem versão sem marca no cache")
    velha = alvo[0]
    motivo = _voltar_para(*alvo, compat=compat_dir, cache=cache_dir, conf=conf)
    if motivo:
        return Atualizacao("marcada", vale,
                           f"{MARCADA_PELO_AUTOR}; a volta a {velha} espera: {motivo}")
    return Atualizacao("voltou", velha, f"{vale} marcada pelo autor")


def _url_da(nome: str, conf: dict[str, str], registro: dict[str, object]) -> str:
    if conf.get("name") == nome:
        return str(conf.get("url", ""))
    return _enderecos(registro).get(nome, "")


def _anterior_volta_pela_rede(registro: dict[str, object]) -> bool:
    return bool(registro.get("anterior_url") and registro.get("anterior_sha256"))


def tarballs_que_sobram(home: Path | None = None) -> list[Path]:
    cache = default_cache_dir(home)
    compat = default_compat_dir(home)
    try:
        vale = pino_que_vale(_load_conf(None), compat)
    except (OSError, ValueError, KeyError):
        return []
    if not pinned_proton_installed(vale, compat):
        return []
    registro = _ler_registro(cache)
    ficam = {vale}
    if not reprovada_no_registro(registro):
        ficam.add(str(registro.get("name", "")))
    if not _anterior_volta_pela_rede(registro):
        ficam.add(str(registro.get("anterior", "")))
    try:
        tarballs = sorted(cache.glob("*.tar.gz"))
    except OSError:
        return []
    return [t for t in tarballs if t.is_file() and not t.is_symlink()
            and e_da_familia_proton(t.name.removesuffix(".tar.gz"))
            and t.name.removesuffix(".tar.gz") not in ficam]


def apagar_as_sobras(home: Path | None = None) -> tuple[list[VersaoQueSobra], dict[str, str]]:
    with trava_do_compat(default_compat_dir(home)):
        sobras = [*versoes_que_sobram(home), *sobras_das_casas_do_heroic(home)]
        feito = desinstalar_as_que_sobram(sobras, steam_barra=_steam_gate)
    for tarball in tarballs_que_sobram(home):
        with contextlib.suppress(OSError):
            tarball.unlink()
    return feito


def proton_pin_report(
    conf: dict[str, str],
    *,
    compat_dir: Path,
    config_vdf_text: str,
    installed_appids: Sequence[str] | None = None,
) -> dict[str, object]:
    name = conf["name"]
    present = pinned_proton_installed(name, compat_dir)
    manifesto = _read_manifest_sha256(name, compat_dir)
    manifest_ok = manifesto == conf["sha256"].lower() or (
        bool(conf.get("instalada")) and manifesto is None)
    mapping = extract_compat_tool_mapping(config_vdf_text)
    global_tool = mapping.get("0", "")
    appids = [str(a) for a in installed_appids] if installed_appids is not None else [
        a for a in mapping if a != "0"
    ]
    off_pin: list[str] = []
    leaky: list[tuple[str, str]] = []
    for appid in appids:
        effective = mapping.get(appid) or global_tool
        if effective != name:
            off_pin.append(appid)
        major = proton_major(effective) if effective else None
        if major is not None and major <= 9:
            leaky.append((appid, effective))
    return {
        "pinned_name": name,
        "pinned_present": present,
        "pinned_manifest_ok": manifest_ok,
        "global_tool": global_tool,
        "global_is_pinned": global_tool == name,
        "mapping": mapping,
        "games_off_pin": off_pin,
        "games_leaky_proton": leaky,
    }


def _load_conf(path: Path | None) -> dict[str, str]:
    conf_path = path if path is not None else default_pin_conf_path()
    if conf_path is None or not conf_path.is_file():
        raise FileNotFoundError(
            "proton-pin.conf não encontrado — passe --conf explicitamente"
        )
    return parse_pin_conf(conf_path.read_text(encoding="utf-8"))


def _conf_ou_rc(args: argparse.Namespace) -> dict[str, str] | int:
    try:
        return _load_conf(args.conf)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[proton-pin] ERRO: proton-pin.conf ilegível — {exc}")
        return RC_CONF_ILEGIVEL


def _rc_do_ensure(result: EnsureResult) -> int:
    if result.state == "checksum_mismatch":
        print(
            "[proton-pin] ERRO: o sha256 do tarball NÃO bate com o "
            "proton-pin.conf — nada foi extraído (nunca instalo binário não "
            "verificado). Apague o cache corrompido e rode de novo."
        )
        return RC_CHECKSUM
    if result.state == "unavailable":
        print(
            "[proton-pin] AVISO: sem cache local e sem rede — o Proton fixado "
            "não foi baixado; o vigia da Steam baixa quando houver rede e um "
            "lançador que o use."
        )
        return RC_SEM_REDE_E_SEM_CACHE
    if result.state == "adiado":
        return RC_ADIADO
    if result.state == "extracao_falhou":
        print(
            "[proton-pin] ERRO: o tarball BATEU com o sha256, e a extração "
            "falhou — veja o espaço livre em disco. O cache está bom; rode de "
            "novo depois de liberar espaço."
        )
        return RC_EXTRACAO_FALHOU
    return 0


def _avisar_da_raiz_envenenada() -> None:
    sobra = raiz_envenenada()
    if sobra is not None:
        print(
            f"[proton-pin] AVISO: {sobra} é sobra de um instalador antigo do "
            "Hefesto (só tem o Proton pinado dentro), e com essa sobra no caminho a "
            f"Steam adota {sobra.parent} como casa. Com a Steam FECHADA: "
            f'mv "{sobra}" "{sobra}.sobra-do-hefesto"'
        )


def _cmd_ensure(args: argparse.Namespace) -> int:
    conf = _conf_ou_rc(args)
    if isinstance(conf, int):
        return conf
    cache = args.cache_dir if args.cache_dir else default_cache_dir()
    downloader = None if args.offline else baixar_a_release
    if args.compat_dir:
        compat = args.compat_dir
    else:
        raiz, motivo = steam_root_ou_recusa()
        if raiz is None:
            _avisar_da_raiz_envenenada()
            result = adiantar_para_o_cache(
                conf, cache_dir=cache, downloader=downloader
            )
            print(f"[proton-pin] {conf['name']}: {result.state}"
                  + (f" ({result.detail})" if result.detail else ""))
            if result.state != "em_cache":
                return _rc_do_ensure(result)
            if steam_em_caixa() is not None:
                print(
                    f"[proton-pin] {conf['name']} guardado no cache. A Steam desta máquina "
                    f"fica de fora ({motivo}); o vigia da Steam o fixa no Heroic e nos "
                    "outros lançadores a cada volta."
                )
                return RC_STEAM_NA_CAIXA
            print(
                f"[proton-pin] {conf['name']} guardado no cache. A Steam fica de fora "
                f"({motivo}): nada foi criado na pasta da Steam. Quando a Steam nativa "
                "existir, o vigia da Steam extrai e trava sem rede, e a cada volta fixa "
                "o Heroic e os outros lançadores."
            )
            return RC_ADIADO
        compat = raiz / "compatibilitytools.d"
    vale = pino_que_vale(conf, compat)
    if vale != conf["name"]:
        print(f"[proton-pin] {conf['name']}: não baixo — {vale} já está em {compat}, "
              "é mais recente e passa na ficha: é ele o Proton fixado")
        return 0
    result = ensure_pinned_proton(
        conf, compat_dir=compat, cache_dir=cache, downloader=downloader
    )
    print(f"[proton-pin] {conf['name']}: {result.state}"
          + (f" ({result.detail})" if result.detail else ""))
    return _rc_do_ensure(result)


def _baixar_se_falta(conf: dict[str, str], cache: Path, offline: bool, prefixo: str
                     ) -> EnsureResult | None:
    if _tarball_do_conf(conf, cache) is not None or offline or steam_game_running():
        return None
    print(f"[proton-pin] {prefixo}: baixando {conf['name']} para o cache ({cache}), uma vez só")
    return adiantar_para_o_cache(conf, cache_dir=cache, downloader=baixar_a_release)


def _manter_os_lancadores(conf: dict[str, str], args: argparse.Namespace, prefixo: str, *,
                          quieto: bool = False) -> int:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    quem = [q for q in quem_usa_o_proton() if q != "Steam"]
    if not quem:
        return 0
    compat = args.compat_dir if args.compat_dir else default_compat_dir()
    cache = args.cache_dir if args.cache_dir else default_cache_dir()
    medida = apontar_os_lancadores_para_o_pino(conf=conf, compat_dir=compat, cache_dir=cache,
                                               escrever=False)
    if (not pinned_proton_installed(pino_que_vale(conf, compat), compat)
            or any(f.porque == censo.PORQUE_SEM_O_PINO for f in medida.fora)):
        baixado = _baixar_se_falta(conf, cache, args.offline, prefixo)
        if baixado is not None and baixado.state != "em_cache":
            print(f"[proton-pin] {prefixo}: {conf['name']}: {baixado.state}"
                  + (f" ({baixado.detail})" if baixado.detail else ""))
    feito = apontar_os_lancadores_para_o_pino(conf=conf, compat_dir=compat, cache_dir=cache)
    if feito.reescritas or not quieto:
        print(f"[proton-pin] {prefixo}: {', '.join(quem)}: {feito.reescritas} escolha(s) "
              "apontada(s) para o Proton fixado")
    for fora in feito.fora:
        jogo = f" «{fora.jogo}»" if fora.jogo else ""
        print(f"[proton-pin] {prefixo}: fora do Proton fixado — {fora.lancador}{jogo}: "
              f"{fora.porque}")
    return 0


def _cmd_lancadores(args: argparse.Namespace) -> int:
    conf = _conf_ou_rc(args)
    if isinstance(conf, int):
        return conf
    return _manter_os_lancadores(conf, args, "lançadores")


ATUALIZACAO_SEM_NOVIDADE: frozenset[str] = frozenset({"em_dia", "em_cache", "sem_candidata"})


def _dizer_a_atualizacao(prefixo: str, feita: Atualizacao, *, quieto: bool = False) -> None:
    if quieto and feita.estado in ATUALIZACAO_SEM_NOVIDADE:
        return
    print(f"[proton-pin] {prefixo}: atualizar: {feita.estado}"
          + (f" {feita.versao}" if feita.versao else "")
          + (f" ({feita.detalhe})" if feita.detalhe else ""))


def _atualizar_o_proton(conf: dict[str, str], args: argparse.Namespace, prefixo: str, *,
                        forcar: bool, quieto: bool = False) -> None:
    cache = args.cache_dir if args.cache_dir else default_cache_dir()
    compat = args.compat_dir if args.compat_dir else default_compat_dir()
    if not forcar and _jogo_aberto():
        _dizer_a_atualizacao(prefixo, Atualizacao("espera_o_jogo"), quieto=quieto)
        return
    from hefesto_dualsense4unix.app.actions import atualizador as at

    pode = _quem_pode_subir(conf, compat, cache)
    sem_nenhum = not any(compat.glob("GE-Proton*/proton"))
    primeira = forcar and sem_nenhum
    feita = Atualizacao("sem_candidata")
    if not args.offline:
        recuar = primeira or _preso_na_marcada(
            _ler_registro(cache), pino_que_vale(conf, compat), pode)
        feita = baixar_a_ultima_do_ge(
            cache, forcar=forcar, pode=None if primeira else pode, recuar=recuar,
            corte=at.corte_da_quarentena(time.time(), peca="" if primeira else "proton")
            if recuar else None)
        _dizer_a_atualizacao(prefixo, feita, quieto=quieto)
        if primeira and feita.estado in ("baixada", "em_cache"):
            _gravar_registro(cache, {**_ler_registro(cache), "primeira": feita.versao})
    posta = instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache,
                                       pode=None if sem_nenhum else pode)
    if posta.estado == "instalada" and at.ler_a_escolha().sozinho:
        at.mudar_a_escolha(subiu_em={"proton": time.time()})
    if posta != feita or posta.estado != "espera_o_gesto":
        _dizer_a_atualizacao(prefixo, posta, quieto=quieto)
    _dizer_a_atualizacao(prefixo, sair_da_marcada(conf, compat_dir=compat, cache_dir=cache,
                                                  pode=pode), quieto=quieto)


def _jogo_aberto() -> bool:
    from hefesto_dualsense4unix.app.actions.troca_no_fim_do_jogo import _jogo_aberto as aberto

    return aberto()


def _apagar_e_dizer(prefixo: str) -> None:
    saiu, recusadas = apagar_as_sobras()
    for sobra in saiu:
        print(f"[proton-pin] {prefixo}: saiu {sobra.pasta} ({sobra.tamanho // 2**20} MB)")
    for nome, porque in recusadas.items():
        print(f"[proton-pin] {prefixo}: {nome} fica por agora: {porque}")
    _tirar_as_sobras_do_cache_da_placa(prefixo)


def _tirar_as_sobras_do_cache_da_placa(prefixo: str, *, todas: bool = False) -> None:
    from hefesto_dualsense4unix.integrations import cache_da_placa

    for pasta in cache_da_placa.tirar_as_sobras(todas=todas):
        print(f"[proton-pin] {prefixo}: saiu {pasta}, o cache de shaders de antes")


def _cmd_atualizar(args: argparse.Namespace) -> int:
    conf = _conf_ou_rc(args)
    if isinstance(conf, int):
        return conf
    _atualizar_o_proton(conf, args, "atualizar", forcar=True)
    _apagar_e_dizer("atualizar")
    return 0


def _cmd_apagar_as_sobras(args: argparse.Namespace) -> int:
    _apagar_e_dizer("sobras")
    return 0


def _cmd_podar_as_copias(args: argparse.Namespace) -> int:
    vdfs = [*discover_vdfs(), args.config_vdf if args.config_vdf else default_config_vdf()]
    apagadas = sum(podar_de_terceiro(vdf) for vdf in vdfs)
    print(f"[proton-pin] cópias: {apagadas} cópia(s) velha(s) dos vdf saíram; ficam a primeira "
          "e as cinco mais novas de cada família")
    return 0


MARCA_DA_STEAM_VIVA = "HEFESTO_STEAM_VIVA"


def _cmd_manter(args: argparse.Namespace) -> int:
    conf = _conf_ou_rc(args)
    if isinstance(conf, int):
        return conf
    quieto = escreve_no_diario()
    _atualizar_o_proton(conf, args, "manter", forcar=False, quieto=quieto)
    if os.environ.get(MARCA_DA_STEAM_VIVA) == "1":
        print("[proton-pin] manter: a Steam está viva — a parte da Steam espera a saída da Steam")
        rc = 3
    else:
        rc = _manter_a_steam(conf, args, quieto=quieto)
    _manter_os_lancadores(conf, args, "manter", quieto=quieto)
    if rc == 0:
        _apagar_e_dizer("manter")
    else:
        _tirar_as_sobras_do_cache_da_placa("manter")
    return rc


def _manter_a_steam(conf: dict[str, str], args: argparse.Namespace, *,
                    quieto: bool = False) -> int:
    raiz, motivo = steam_root_ou_recusa()
    if raiz is None:
        _avisar_da_raiz_envenenada()
        print(f"[proton-pin] manter: a Steam fica de fora — {motivo}")
        return 0
    compat = args.compat_dir if args.compat_dir else raiz / "compatibilitytools.d"
    name = pino_que_vale(conf, compat)
    if not pinned_proton_installed(name, compat):
        cache = args.cache_dir if args.cache_dir else default_cache_dir()
        baixado = _baixar_se_falta(conf, cache, args.offline, "manter")
        if not (cache / f"{name}.tar.gz").is_file():
            print(f"[proton-pin] manter: {name} ainda não está em {compat}, e o "
                  f"tarball não está no cache ({cache})")
            return _rc_do_ensure(baixado or EnsureResult(
                "unavailable", "sem cache local e sem downloader (offline?)"))
        recusa = _steam_gate()
        if recusa is not None:
            print(
                f"[proton-pin] manter: {name} ainda não está em {compat}, e a "
                f"extração espera a Steam fechar ({recusa})"
            )
            return 3
        result = ensure_pinned_proton(
            conf, compat_dir=compat, cache_dir=cache, downloader=None
        )
        print(f"[proton-pin] manter: {name}: {result.state}"
              + (f" ({result.detail})" if result.detail else ""))
        if not pinned_proton_installed(name, compat):
            return _rc_do_ensure(result)
    vdf = args.config_vdf if args.config_vdf else raiz / "config" / "config.vdf"
    if not vdf.is_file():
        print(f"[proton-pin] manter: {vdf} ainda não existe — nada a travar")
        return 0
    ilegivel = ler_de_terceiro(vdf).motivo
    if ilegivel:
        print(f"[proton-pin] manter: {ilegivel} — nada a travar nele, o Hefesto não o toca")
        return 0
    for appid in devolver_os_que_o_pino_alcancou(name, state_path=args.state):
        print(f"[proton-pin] manter: {appid} volta ao pino, {name} é mais novo que o da saída")
    appids = list_installed_appids()
    rc = _travar_e_contar(
        lock_games_to_pinned_proton(
            tool_name=name,
            appids=appids,
            config_vdf=vdf,
            state_path=args.state,
            todos=True,
            excluir=ler_jogos_fora_do_pino(),
            sem_entrada_de=jogos_sem_entrada_nova,
            compat_dir=compat,
        ),
        mirados=len(appids),
        prefixo="manter",
        quieto=quieto,
        pino=name,
    )
    for appid in destravar_os_de_fora(config_vdf=vdf, state_path=args.state):
        print(f"[proton-pin] manter: {appid} saiu do pino (jogos_fora_do_pino.txt)")
    return rc


def _cmd_lock(args: argparse.Namespace) -> int:
    conf = _load_conf(args.conf)
    explicitos = [a.strip() for a in args.appids.split(",") if a.strip()]
    appids = explicitos or list_installed_appids()
    migrar_de = [t.strip() for t in args.migrar_de.split(",") if t.strip()]
    compat = args.compat_dir if args.compat_dir else default_compat_dir()
    pino = pino_que_vale(conf, compat)
    result = lock_games_to_pinned_proton(
        tool_name=pino,
        appids=appids,
        config_vdf=args.config_vdf,
        state_path=args.state,
        dry_run=args.dry_run,
        migrar_de=migrar_de,
        todos=args.todos,
        excluir=ler_jogos_fora_do_pino(),
        sem_entrada_de=None if explicitos else jogos_sem_entrada_nova,
        compat_dir=compat,
    )
    return _travar_e_contar(result, mirados=len(appids), prefixo="lock", pino=pino)


def _dizer_os_reapontados(
    result: dict[str, object], mudancas: dict[str, object], *, prefixo: str, pino: str
) -> None:
    if result["status"] != "locked" or result["reason"] == "dry_run":
        return
    for appid, mudanca in mudancas.items():
        if appid == "0" or not isinstance(mudanca, dict) or mudanca.get("action") != "replaced":
            continue
        saida = shlex.join(
            [sys.executable, str(Path(__file__).resolve()), "--fora-do-pino", str(appid)])
        print(
            f"[proton-pin] {prefixo}: {appid} estava no {mudanca.get('previous_name')}, "
            f"escolhido na Steam, e passou para o {pino}; para ele ficar "
            f"no Proton que você escolher: {saida}"
        )


def _travar_e_contar(
    result: dict[str, object], *, mirados: int | None, prefixo: str, pino: str,
    quieto: bool = False,
) -> int:
    mudancas = result.get("changes")
    mudancas = mudancas if isinstance(mudancas, dict) else {}
    baldes: dict[str, int] = {}
    for c in mudancas.values():
        if isinstance(c, dict):
            acao = str(c.get("action", "?"))
            baldes[acao] = baldes.get(acao, 0) + 1
    resumo = ", ".join(f"{n} {a}" for a, n in sorted(baldes.items())) or "nada a mudar"
    alvo = (
        f" (de {mirados} jogos mirados + o default global)"
        if mirados is not None
        else ""
    )
    if not (quieto and result["status"] == "noop"):
        print(
            f"[proton-pin] {prefixo}: {result['status']}"
            + (f" ({result['reason']})" if result["reason"] else "")
            + f" — {resumo}{alvo}"
            + f" em {result['vdf']}"
        )
    _dizer_os_reapontados(result, mudancas, prefixo=prefixo, pino=pino)
    _dizer_os_que_recomecam(prefixo, result)
    if result["reason"] == "pino_ausente":
        print(
            f"[proton-pin] o Proton pinado não está instalado ({result.get('pino')}) "
            "— nada foi travado: apontar os jogos para uma ferramenta que não "
            "existe impediria cada um de abrir. Instale-o antes (--ensure, ou "
            "o install); o vigia da Steam trava sozinho quando ele estiver lá."
        )
        return RC_ADIADO
    if result["status"] == "recusado":
        if quieto:
            return 3
        if result["reason"] == "outra_trava_em_curso":
            print(
                "[proton-pin] outro processo do Hefesto está editando o "
                "config.vdf agora (o vigia da Steam, o install ou o botão) — "
                "nada foi travado; rode de novo em seguida."
            )
        else:
            print(
                "[proton-pin] feche a Steam (e o jogo) e rode de novo — editar o "
                "config.vdf com a Steam viva perderia a edição."
            )
        return 3
    if result["reason"] == "config_vdf_ausente":
        print(
            "[proton-pin] a Steam ainda não tem config.vdf (nunca entrou numa "
            "conta) — a trava espera; o vigia da Steam trava quando a Steam sair."
        )
        return RC_ADIADO
    return 0 if result["status"] in ("locked", "noop") else 1


def nomear_fora_do_pino(appid: int | str, *, nota: str = "") -> str:
    return add_appid_to_steam_input_allowlist(
        appid,
        path=fora_do_pino_path(),
        nota=nota,
        cabecalho=_FORA_DO_PINO_HEADER,
    )


def devolver_ao_pino(appid: int | str) -> str:
    return remove_appid_from_steam_input_allowlist(appid, path=fora_do_pino_path())


def _cmd_fora_do_pino(args: argparse.Namespace) -> int:
    appid = str(args.fora_do_pino).strip()
    status = nomear_fora_do_pino(
        appid,
        nota=f"{time.strftime('%d/%m/%Y')} — fora do Proton pinado a pedido (--fora-do-pino)",
    )
    print(f"[proton-pin] fora do pino: {appid}: {status} ({fora_do_pino_path()})")
    if status in ("appid_invalido", "erro"):
        return 1
    print(
        "[proton-pin] se ele já estava no Proton validado, volta ao de antes "
        "quando a Steam fechar; o Proton que você escolher na janela da Steam "
        "fica como está."
    )
    return 0


def _cmd_de_volta_ao_pino(args: argparse.Namespace) -> int:
    appid = str(args.de_volta_ao_pino).strip()
    status = devolver_ao_pino(appid)
    print(f"[proton-pin] de volta ao pino: {appid}: {status} ({fora_do_pino_path()})")
    return 1 if status in ("appid_invalido", "erro") else 0


def _cmd_unlock(args: argparse.Namespace) -> int:
    result = unlock_games_from_pinned_proton(
        config_vdf=args.config_vdf,
        state_path=args.state,
        dry_run=args.dry_run,
    )
    print(
        f"[proton-pin] unlock: {result['status']}"
        + (f" ({result['reason']})" if result["reason"] else "")
        + f" — {result['reverted']} entradas revertidas"
    )
    _dizer_os_que_recomecam("unlock", result)
    if result["status"] != "recusado" and not args.dry_run:
        _tirar_as_sobras_do_cache_da_placa("unlock", todas=True)
    if result["status"] == "recusado":
        if result["reason"] == "outra_trava_em_curso":
            print(
                "[proton-pin] outro processo do Hefesto está editando o "
                "config.vdf agora — nada foi revertido; rode de novo em seguida."
            )
        return 3
    return 0 if result["status"] in ("unlocked", "noop") else 1


def _cmd_report(args: argparse.Namespace) -> int:
    compat = args.compat_dir if args.compat_dir else default_compat_dir()
    conf, nao_conferido = conf_que_vale_ou_motivo(_load_conf(args.conf), compat)
    vdf = args.config_vdf if args.config_vdf else default_config_vdf()
    text = ler_de_terceiro(vdf, errors="replace").texto or ""
    report = proton_pin_report(
        conf,
        compat_dir=compat,
        config_vdf_text=text,
        installed_appids=list_installed_appids() or None,
    )
    report["pino_nao_conferido"] = nao_conferido
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="proton_pin",
        description=(
            "Proton pinado (PLAT-01): instala a versão validada do "
            "proton-pin.conf e trava/destrava os jogos nessa versão."
        ),
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--ensure",
        action="store_true",
        help="instala a versão pinada (cache offline-first; sha256 obrigatório)",
    )
    group.add_argument(
        "--lock",
        action="store_true",
        help="trava default global + jogos na versão pinada (exige Steam fechada)",
    )
    group.add_argument(
        "--unlock",
        action="store_true",
        help="reverte SÓ o que o lock registrou (uninstall; exige Steam fechada)",
    )
    group.add_argument(
        "--report",
        action="store_true",
        help="imprime o relatório JSON do doctor (read-only)",
    )
    group.add_argument(
        "--manter",
        action="store_true",
        help="o que o vigia da Steam roda: repõe o pino do cache (baixa uma vez se "
             "um lançador o pede e o cache não o tem), trava todo jogo (--lock --todos) "
             "e fixa os outros lançadores (--lancadores); adia com a Steam aberta",
    )
    group.add_argument(
        "--atualizar",
        action="store_true",
        help="consulta a GE-Proton mais nova publicada; com a «Atualização automática» ligada, ou "
             "sem GE-Proton nenhuma, baixa conferindo o sha512 e, com a Steam fechada, a fixa se "
             "passar na ficha",
    )
    group.add_argument(
        "--apagar-as-sobras",
        action="store_true",
        help="apaga as versões do Proton deixadas para trás na Steam e no Heroic (Steam fechada)",
    )
    group.add_argument(
        "--podar-as-copias",
        action="store_true",
        help="apaga as cópias velhas que o Hefesto deixou ao lado dos vdf da Steam "
             "(ficam a primeira e as cinco mais novas de cada família)",
    )
    group.add_argument(
        "--lancadores",
        action="store_true",
        help="fixa no Proton fixado todo jogo dos lançadores que não são a Steam "
             "(o Heroic e as extensões de lançador) e diz o que ficou de fora",
    )
    group.add_argument(
        "--fora-do-pino", default=None, metavar="APPID",
        help="nomeia um jogo como fora do Proton pinado (jogos_fora_do_pino.txt, "
             "com a data); o lock e o vigia deixam de tocá-lo",
    )
    group.add_argument(
        "--de-volta-ao-pino", default=None, metavar="APPID",
        help="desfaz o --fora-do-pino",
    )
    parser.add_argument("--conf", type=Path, default=None, metavar="ARQUIVO",
                        help="proton-pin.conf (default: assets/ do repo)")
    parser.add_argument("--compat-dir", type=Path, default=None,
                        help="compatibilitytools.d (default: Steam nativa)")
    parser.add_argument("--cache-dir", type=Path, default=None,
                        help="cache do tarball (default: ~/.cache/hefesto-dualsense4unix/proton)")
    parser.add_argument("--config-vdf", type=Path, default=None,
                        help="config.vdf explícito (default: Steam nativa)")
    parser.add_argument("--state", type=Path, default=None,
                        help="arquivo de estado do lock (default: ~/.local/state/…)")
    parser.add_argument("--appids", default="", metavar="A,B,C",
                        help="appids explícitos p/ --lock (default: jogos instalados)")
    parser.add_argument("--migrar-de", default="", metavar="TOOL,TOOL",
                        help="p/ --lock: Protons que ESTE produto pinou antes e "
                             "que devem migrar para o pino de hoje (o histórico "
                             "do registro já entra sozinho; isto é a semente da "
                             "primeira subida)")
    parser.add_argument(
        "--todos", action="store_true",
        help="--lock alcança TODO jogo que roda por Proton, inclusive os que "
             "apontam para outro Proton (ordem de 17/09/2026). Sem isto, "
             "entrada de jogo que aponta para fora do pino é preservada. "
             "Ferramenta que não é Proton (rodar nativo) fica sempre.")
    parser.add_argument("--offline", action="store_true",
                        help="--ensure sem rede (só cache; ausente = pendente)")
    parser.add_argument("--dry-run", action="store_true",
                        help="não escreve nada (lock/unlock)")
    args = parser.parse_args(argv)
    try:
        if args.ensure:
            return _cmd_ensure(args)
        if args.lock:
            return _cmd_lock(args)
        if args.unlock:
            return _cmd_unlock(args)
        if args.manter:
            return _cmd_manter(args)
        if args.atualizar:
            return _cmd_atualizar(args)
        if args.apagar_as_sobras:
            return _cmd_apagar_as_sobras(args)
        if args.podar_as_copias:
            return _cmd_podar_as_copias(args)
        if args.lancadores:
            return _cmd_lancadores(args)
        if args.fora_do_pino is not None:
            return _cmd_fora_do_pino(args)
        if args.de_volta_ao_pino is not None:
            return _cmd_de_volta_ao_pino(args)
        return _cmd_report(args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[proton-pin] ERRO: {exc}")
        return 1
    except OSError as exc:
        print(f"[proton-pin] ERRO de disco: {exc}")
        return RC_EXTRACAO_FALHOU


if __name__ == "__main__":  # pragma: no cover
    sys.path.insert(1, str(Path(__file__).resolve().parents[2]))
    sys.exit(main())
