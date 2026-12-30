from __future__ import annotations

import contextlib
import os
import re
import shutil
import time
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from hefesto_dualsense4unix.integrations import shaders_da_steam as sds
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
from hefesto_dualsense4unix.integrations.logger_do_avulso import get_logger
from hefesto_dualsense4unix.integrations.quem_o_jogo_le import e_avaliador_do_install_script

logger = get_logger(__name__)

TETO = sds.LIMITE_DO_INDICE - 256 * 2**20
PERTO_DO_TETO = 3 * 2**30
FOLGA_DO_INDICE_S = 3600
PRAZO_DAS_SOBRAS_S = 7 * 86400

NO_TETO = "teto"
INDICE_PARADO = "indice"
PROTON_TROCADO = "proton"

PREFIXO = "hefesto-sobra"
_DAS_OPCOES = "-opcoes"
_SOBRA_RE = re.compile(rf"{PREFIXO}-(?P<motivo>[a-z]+)-(?P<quando>\d+)(?:{_DAS_OPCOES})?")
_POSTO_RE = re.compile(
    r"(?:^|\s)__GL_SHADER_DISK_CACHE_(?P<chave>PATH|SIZE)=(?P<valor>\"[^\"]*\"|'[^']*'|\S+)")


@dataclass(frozen=True)
class CacheDaPlaca:
    appid: str
    base: Path
    folha: Path
    lugar: Path
    tamanho: int
    indice_parado: bool
    so_dele: bool

    @property
    def doenca(self) -> str:
        if self.tamanho >= TETO:
            return NO_TETO
        return INDICE_PARADO if self.indice_parado else ""


@dataclass(frozen=True)
class Sobra:
    appid: str
    pasta: Path
    motivo: str
    quando: int

    @property
    def vencida(self) -> bool:
        return not 0 <= time.time() - self.quando <= PRAZO_DAS_SOBRAS_S


def postos_por_fora(home: Path | None = None) -> dict[str, dict[str, str]]:
    postos: dict[str, dict[str, str]] = {}
    for vdf in slo.discover_vdfs(home):
        try:
            texto = vdf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "__GL_SHADER_DISK_CACHE_" not in texto:
            continue
        for appid, linha in slo.read_launch_options_by_appid(texto).items():
            do_ambiente, comando, _resto = linha.partition("%command%")
            for posto in _POSTO_RE.finditer(do_ambiente if comando else ""):
                postos.setdefault(appid, {})[posto["chave"]] = posto["valor"].strip("\"'")
    return postos


def _pasta_posta(valor: str, lar: Path) -> Path | None:
    for forma in ("${HOME}", "$HOME", "~"):
        if valor.startswith(forma):
            valor = f"{lar}{valor[len(forma):]}"
            break
    return Path(valor) if valor.startswith("/") else None


def _tamanho_e_indice(folha: Path) -> tuple[int, bool]:
    tamanho, parado = 0, False
    for dados in folha.glob("*.bin"):
        if "_merged_" in dados.name:
            continue
        with contextlib.suppress(OSError):
            lido = dados.stat()
            tamanho = max(tamanho, lido.st_size)
            indice = dados.with_suffix(".toc").stat()
            parado = parado or lido.st_mtime - indice.st_mtime > FOLGA_DO_INDICE_S
    return tamanho, parado


def _lugar_do_jogo(appid: str, steamapps: Sequence[Path]) -> Path:
    da_vez = next((p for p in steamapps if (p / f"appmanifest_{appid}.acf").is_file()),
                  steamapps[0])
    return da_vez / "shadercache" / appid


def caches(home: Path | None = None, appids: Collection[str] | None = None) -> list[CacheDaPlaca]:
    if not sds.PLACA_NVIDIA.exists():
        return []
    lar = home or Path.home()
    steamapps = slo.pastas_steamapps(home)
    postas = {appid: pasta for appid, posto in postos_por_fora(home).items()
              if (pasta := _pasta_posta(posto.get("PATH", ""), lar)) is not None}
    bases = [(base.parent.name, base, base.parent) for pasta in steamapps
             for base in pasta.glob("shadercache/*/nvidiav1")]
    bases += [(a, base, _lugar_do_jogo(a, steamapps)) for a, base in postas.items()]
    de_todos = {(Path(os.environ.get("XDG_CACHE_HOME") or lar / ".cache") / "nvidia").resolve(),
                (lar / ".cache/nvidia").resolve(), (lar / ".nv").resolve()}
    donos: dict[Path, set[str]] = {}
    for appid, base, _lugar in bases:
        donos.setdefault(base.resolve(), set()).add(appid)
    achados: dict[Path, CacheDaPlaca] = {}
    for appid, base, lugar in bases:
        if appids is not None and appid not in appids:
            continue
        real = base.resolve()
        so_dele = donos[real] == {appid} and real not in de_todos
        for folha in base.glob("GLCache/*/*"):
            if folha.is_dir():
                achados.setdefault(folha.resolve(), CacheDaPlaca(
                    appid, base, folha, lugar, *_tamanho_e_indice(folha), so_dele))
    return list(achados.values())


def _em_uso(appid: str, folhas: Iterable[Path]) -> bool:
    arquivos = {(lido.st_dev, lido.st_ino)
                for folha in folhas for lido in map(Path.stat, folha.iterdir())}
    for processo in slo._pasta_dos_processos(None).iterdir():
        if not processo.name.isdigit():
            continue
        with contextlib.suppress(OSError):
            argv = (processo / "cmdline").read_bytes().decode(errors="replace").split("\0")
            if (argv[1:2] == ["SteamLaunch"] and f"AppId={appid}" in argv
                    and not e_avaliador_do_install_script(" ".join(argv))):
                return True
        with contextlib.suppress(OSError):
            for aberto in (processo / "fd").iterdir():
                with contextlib.suppress(OSError):
                    if os.readlink(aberto).endswith((".bin", ".toc")):
                        lido = aberto.stat()
                        if (lido.st_dev, lido.st_ino) in arquivos:
                            return True
    return False


def _tirar_da_frente(doentes: Sequence[CacheDaPlaca], motivo: str) -> list[CacheDaPlaca]:
    sairam: list[CacheDaPlaca] = []
    try:
        if not doentes or _em_uso(doentes[0].appid, [c.folha for c in doentes]):
            return []
    except OSError as exc:
        logger.warning("cache_da_placa_fica", appid=doentes[0].appid, err=str(exc))
        return []
    nome = f"{PREFIXO}-{motivo or doentes[0].doenca}-{int(time.time())}"
    for cache in doentes:
        da_steam = cache.base.parent == cache.lugar
        destino = (cache.lugar if da_steam else cache.base) / nome
        atalho = cache.lugar / f"{nome}{_DAS_OPCOES}"
        alvo = destino / cache.folha.relative_to(cache.base / "GLCache")
        try:
            alvo.parent.mkdir(parents=True, exist_ok=True)
            if not da_steam and not atalho.is_symlink():
                cache.lugar.mkdir(parents=True, exist_ok=True)
                atalho.symlink_to(destino)
            cache.folha.rename(alvo)
        except OSError as exc:
            with contextlib.suppress(OSError):
                alvo.parent.rmdir()
                destino.rmdir()
                atalho.unlink(missing_ok=True)
            logger.warning("cache_da_placa_fica", appid=cache.appid, err=str(exc))
            continue
        logger.info("cache_da_placa_recomecou", appid=cache.appid, guardado_em=str(alvo),
                    motivo=motivo or cache.doenca, tamanho=cache.tamanho)
        sairam.append(cache)
    return sairam


def sobras(home: Path | None = None) -> list[Sobra]:
    achadas = [(pasta, _SOBRA_RE.fullmatch(pasta.name)) for steamapps in slo.pastas_steamapps(home)
               for pasta in sorted(steamapps.glob(f"shadercache/*/{PREFIXO}-*"))]
    return [Sobra(pasta.parent.name, pasta, nome["motivo"], int(nome["quando"]))
            for pasta, nome in achadas if nome is not None]


def _ja_recomecou(appid: str, home: Path | None) -> bool:
    return any(s.appid == appid and s.motivo != PROTON_TROCADO and not s.vencida
               for s in sobras(home))


def antes_de_abrir(appid: str, home: Path | None = None) -> list[CacheDaPlaca]:
    doentes = [c for c in caches(home, {appid}) if c.doenca and c.so_dele]
    if not doentes:
        return []
    if _ja_recomecou(appid, home):
        logger.info("cache_da_placa_ja_recomecou", appid=appid)
        return []
    return _tirar_da_frente(doentes, "")


def trocou_o_proton(appids: Collection[str], home: Path | None = None) -> list[str]:
    dos_jogos: dict[str, list[CacheDaPlaca]] = {}
    for cache in caches(home, appids):
        if cache.so_dele:
            dos_jogos.setdefault(cache.appid, []).append(cache)
    return [a for a, dele in dos_jogos.items() if _tirar_da_frente(dele, PROTON_TROCADO)]


def tirar_as_sobras(home: Path | None = None, *, todas: bool = False) -> list[Path]:
    sairam = []
    for sobra in sobras(home):
        if not (todas or sobra.vencida):
            continue
        pasta = sobra.pasta
        if pasta.is_symlink():
            pasta = Path(os.readlink(sobra.pasta))
            if f"{pasta.name}{_DAS_OPCOES}" != sobra.pasta.name:
                continue
        shutil.rmtree(pasta, ignore_errors=True)
        if pasta.exists():
            continue
        with contextlib.suppress(OSError):
            sobra.pasta.unlink(missing_ok=True)
        sairam.append(sobra.pasta)
    return sairam


def _em_gib(octetos: int) -> str:
    return f"{octetos / 2**30:.1f} GiB".replace(".", ",")


def _linha_do_cache(cache: CacheDaPlaca, home: Path | None) -> tuple[str, str] | None:
    quem = f"{slo.rotulo_do_jogo(cache.appid, home)}: o cache de shaders da placa tem " \
           f"{_em_gib(cache.tamanho)}"
    if not cache.doenca:
        return ("[INFO]", f"{quem}, perto do teto de {_em_gib(TETO)}; passando dele, recomeça "
                          "antes de o jogo abrir") if cache.tamanho >= PERTO_DO_TETO else None
    if cache.doenca == NO_TETO:
        quem += (f", e com {sds.LIMITE_DO_INDICE // 2**30} GiB a placa para de registrar o que "
                 "compila")
    else:
        quem += " e parou de registrar o que compila"
    if not cache.so_dele:
        depois = f"outro programa usa a mesma pasta, e o Hefesto não a toca: {cache.base}"
    elif _ja_recomecou(cache.appid, home):
        depois = "ele já recomeçou há menos de 7 dias, e fica até o prazo passar"
    else:
        depois = "ele recomeça na próxima abertura do jogo pelo Hefesto"
    return "[WARN]", f"{quem}; {depois}"


def linhas_do_doctor(home: Path | None = None) -> list[tuple[str, str]]:
    if not sds.PLACA_NVIDIA.exists():
        return []
    linhas = [linha for cache in caches(home)
              if (linha := _linha_do_cache(cache, home)) is not None]
    for appid, posto in sorted(postos_por_fora(home).items()):
        for chave, valor in sorted(posto.items()):
            linhas.append((
                "[WARN]", f"{slo.rotulo_do_jogo(appid, home)}: as opções de lançamento mudam o "
                f"cache de shaders da placa, fora do Hefesto; para voltar, tire delas "
                f"__GL_SHADER_DISK_CACHE_{chave}={valor}: steam steam://gameproperties/{appid}"))
    return linhas


def linha_do_precache(vdf: Path, estado: str, motivo: str, estourados: int) -> tuple[str, str]:
    if estado == sds.DESLIGADO_POR_FORA:
        return ("[WARN]", f"desligado fora do Hefesto em {vdf}: a Steam recompila os shaders a "
                          "cada abertura do jogo; religa-se nas configurações da Steam, em "
                          "Pré-cache de shaders: steam steam://settings/downloads")
    if estado == sds.DESLIGADO_PELO_HEFESTO:
        return ("[INFO]", f"desligado pelo Hefesto em {vdf}: volta quando a Steam fechar")
    if estado == sds.ILEGIVEL:
        return ("[WARN]", f"não consegui ler {vdf}: {motivo}")
    acima = f"; {estourados} índice(s) juntado(s) da NVIDIA acima de 4 GiB" if estourados else ""
    return ("[ OK ]", f"ligado em {vdf}{acima}")
