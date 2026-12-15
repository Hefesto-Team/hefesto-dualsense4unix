from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

try:
    from ..utils.arquivo_de_terceiro import escrever as escrever_de_terceiro
    from ..utils.arquivo_de_terceiro import ler as ler_de_terceiro
except ImportError:  # pragma: no cover
    sys.path.append(str(Path(__file__).resolve().parents[1] / "utils"))
    from arquivo_de_terceiro import (  # type: ignore[no-redef]
        escrever as escrever_de_terceiro,
    )
    from arquivo_de_terceiro import ler as ler_de_terceiro  # type: ignore[no-redef]

_LIGADA = 0

_DESLIGADA_DWORD = "00000001"

_SECAO_RE = re.compile(r"^\[(?P<chave>.*?)\](?:\s|$)")

_ENTRADA_DWORD_RE = re.compile(
    r'^(?P<prefixo>"(?P<nome>(?:\\.|[^"\\])*)"=dword:)(?P<valor>[0-9a-fA-F]+)(?P<sufixo>\s*)$'
)

CHAVES_DE_CAMADAS: tuple[str, ...] = (
    r"Software\Khronos\Vulkan\ImplicitLayers",
    r"Software\Wow6432Node\Khronos\Vulkan\ImplicitLayers",
)

NOME_DO_DRIVER_DO_WINE = "winevulkan.json"

CAMADAS_PRESERVADAS: tuple[tuple[str, str], ...] = (
    ("winevulkan", "driver Vulkan do Wine"),
    ("wineopenxr", "OpenXR do Wine"),
    ("steamoverlay", "sobreposição da Steam (Shift+Tab, captura, tela de controle)"),
    ("steam_overlay", "sobreposição da Steam"),
    ("fossilize", "pré-cache de shader da Steam"),
    ("mangohud", "MangoHud — medidor de quadro"),
    ("gamescope", "gamescope — compositor da Valve"),
    ("reshade", "ReShade — filtro de imagem"),
    ("dxvk", "DXVK (HUD, config, NVAPI)"),
    ("vkd3d", "VKD3D-Proton"),
    ("obs_vkcapture", "OBS — captura de tela do jogo"),
    ("obs-vkcapture", "OBS — captura de tela do jogo"),
    ("vkbasalt", "vkBasalt — filtro de imagem"),
    ("optimus", "NVIDIA Optimus"),
    ("nvidia", "camada da NVIDIA"),
    ("amd_switchable", "AMD switchable graphics"),
)

ESTADO_BASENAME = "camadas-vulkan.json"


def desescapar(valor: str) -> str:
    return valor.replace('\\\\', '\\').replace('\\"', '"')


def _escapar(valor: str) -> str:
    return valor.replace('\\', '\\\\').replace('"', '\\"')


def _e_o_driver(caminho_windows: str) -> bool:
    return _nome_do_arquivo(caminho_windows) == NOME_DO_DRIVER_DO_WINE


def _nome_do_arquivo(caminho_windows: str) -> str:
    bruto = caminho_windows.replace("/", "\\").rsplit("\\", 1)[-1]
    return bruto.strip().lower()


def dono_preservado(caminho_windows: str) -> str | None:
    nome = _nome_do_arquivo(caminho_windows)
    for pedaco, dono in CAMADAS_PRESERVADAS:
        if pedaco in nome:
            return dono
    return None


@dataclass(frozen=True)
class Camada:
    caminho_windows: str
    chave: str
    valor: str
    ligada: bool
    presente: bool
    arquivo: Path | None
    preservada_por: str | None

    @property
    def nome_curto(self) -> str:
        return self.caminho_windows.replace("/", "\\").rsplit("\\", 1)[-1]

    @property
    def e_o_driver(self) -> bool:
        return _e_o_driver(self.caminho_windows)

    @property
    def e_sobra(self) -> bool:
        return self.ligada and not self.e_o_driver and self.preservada_por is None


@dataclass(frozen=True)
class PrefixoDeJogo:
    appid: str
    raiz: Path
    registro: Path
    camadas: tuple[Camada, ...]
    nome: str | None = None

    @property
    def sobras(self) -> tuple[Camada, ...]:
        return tuple(c for c in self.camadas if c.e_sobra)

    @property
    def rotulo(self) -> str:
        return f"{self.nome} ({self.appid})" if self.nome else self.appid


def caminho_no_prefixo(prefixo: Path, caminho_windows: str) -> Path | None:
    bruto = caminho_windows.replace("/", "\\")
    if len(bruto) < 2 or bruto[1] != ":":
        return None
    letra = bruto[0].lower()
    resto = bruto[2:].lstrip("\\")
    partes = [p for p in resto.split("\\") if p]
    if letra == "c":
        return prefixo.joinpath("pfx", "drive_c", *partes)
    if letra == "z":
        return Path("/").joinpath(*partes)
    return None


def ler_camadas(registro: Path, *, prefixo: Path | None = None) -> tuple[Camada, ...]:
    try:
        texto = registro.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ()
    base = prefixo if prefixo is not None else registro.parent.parent
    achadas: list[Camada] = []
    chave_atual: str | None = None
    for linha in texto.splitlines():
        if linha.startswith("["):
            secao = _SECAO_RE.match(linha)
            crua = desescapar(secao.group("chave")) if secao is not None else ""
            chave_atual = crua if crua in CHAVES_DE_CAMADAS else None
            continue
        if chave_atual is None or not linha.startswith('"'):
            continue
        entrada = _ENTRADA_DWORD_RE.match(linha)
        if entrada is None:
            continue
        caminho = desescapar(entrada.group("nome"))
        arquivo = caminho_no_prefixo(base, caminho)
        try:
            presente = arquivo is not None and arquivo.exists()
        except OSError:  # pragma: no cover
            presente = False
        achadas.append(
            Camada(
                caminho_windows=caminho,
                chave=chave_atual,
                valor=entrada.group("valor"),
                ligada=int(entrada.group("valor"), 16) == _LIGADA,
                presente=presente,
                arquivo=arquivo,
                preservada_por=dono_preservado(caminho),
            )
        )
    return tuple(achadas)


def prefixo_de_jogo(
    raiz: Path, *, appid: str | None = None, nome: str | None = None
) -> PrefixoDeJogo:
    registro = raiz / "pfx" / "system.reg"
    return PrefixoDeJogo(
        appid=appid if appid is not None else raiz.name,
        raiz=raiz,
        registro=registro,
        camadas=ler_camadas(registro, prefixo=raiz),
        nome=nome,
    )


def _pastas_steamapps_do_irmao() -> Callable[[Path | None], list[Path]] | None:
    try:
        from .steam_launch_options import pastas_steamapps
    except ImportError:  # pragma: no cover
        try:
            from steam_launch_options import pastas_steamapps  # type: ignore[no-redef]
        except ImportError:
            return None
    return pastas_steamapps


def sabe_enumerar() -> bool:
    return _pastas_steamapps_do_irmao() is not None


def pastas_compatdata(home: Path | None = None) -> list[Path]:
    if not sabe_enumerar():
        return []
    pastas_steamapps = _pastas_steamapps_do_irmao()
    assert pastas_steamapps is not None
    saida: list[Path] = []
    for steamapps in pastas_steamapps(home):
        candidata = steamapps / "compatdata"
        if candidata.is_dir():
            saida.append(candidata)
    return saida


_CONFIG_DO_HEROIC = (
    ".var/app/com.heroicgameslauncher.hgl/config/heroic",
    ".config/heroic",
)

_RAIZES_DE_JOGO = (
    "Games",
    ".local/share/lutris",
    ".var/app/net.lutris.Lutris/data/lutris",
)

_MAXIMO_DE_FILHOS_POR_RAIZ = 400

_DO_XDG = ((".config/", "XDG_CONFIG_HOME"), (".local/share/", "XDG_DATA_HOME"))


def _no_lar(relativo: str, home: Path | None) -> Path:
    lar = Path.home() if home is None else home
    for comeco, variavel in _DO_XDG:
        valor = os.environ.get(variavel, "").strip() if home is None else ""
        if relativo.startswith(comeco) and os.path.isabs(valor):
            return Path(valor) / relativo[len(comeco):]
    return lar / relativo


def prefixos_dos_lancadores(home: Path | None = None) -> list[Path]:
    achados: list[Path] = []
    vistos: set[Path] = set()

    def _guardar(caminho: object) -> None:
        if not isinstance(caminho, str) or not caminho.strip():
            return
        alvo = Path(caminho.strip())
        try:
            if not (alvo / "pfx" / "system.reg").is_file():
                return
            real = alvo.resolve()
        except OSError:
            return
        if real in vistos:
            return
        vistos.add(real)
        achados.append(alvo)

    for relativo in _CONFIG_DO_HEROIC:
        pasta = _no_lar(relativo, home)
        if not pasta.is_dir():
            continue
        for arquivo in sorted((pasta / "GamesConfig").glob("*.json")):
            try:
                dado = json.loads(arquivo.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for valor in (dado or {}).values():
                if isinstance(valor, dict):
                    _guardar(valor.get("winePrefix"))
        try:
            conf = json.loads((pasta / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        padroes = (conf or {}).get("defaultSettings")
        raiz = (padroes or {}).get("defaultWinePrefix") if isinstance(
            padroes, dict) else None
        if isinstance(raiz, str) and raiz.strip():
            try:
                filhos = sorted(Path(raiz.strip()).iterdir())
            except OSError:
                continue
            for filho in filhos:
                _guardar(str(filho))

    for relativo in _RAIZES_DE_JOGO:
        raiz = _no_lar(relativo, home)
        try:
            filhos = sorted(raiz.iterdir())[:_MAXIMO_DE_FILHOS_POR_RAIZ]
        except OSError:
            continue
        for filho in filhos:
            _guardar(str(filho))
    return achados


def raizes_de_prefixo(home: Path | None = None) -> list[Path]:
    saida: list[Path] = []
    for compatdata in pastas_compatdata(home):
        try:
            entradas = sorted(compatdata.iterdir())
        except OSError:
            continue
        for raiz in entradas:
            if raiz.is_dir() and (raiz / "pfx").is_dir():
                saida.append(raiz)
    saida.extend(prefixos_dos_lancadores(home))
    return saida


def _nome_do_appid(appid: str, home: Path | None = None) -> str | None:
    try:
        from .steam_launch_options import nome_do_appid
    except ImportError:  # pragma: no cover
        try:
            from steam_launch_options import nome_do_appid  # type: ignore[no-redef]
        except ImportError:
            return None
    try:
        return nome_do_appid(appid, home)
    except Exception:  # pragma: no cover
        return None


def censo(home: Path | None = None, *, com_nomes: bool = True) -> list[PrefixoDeJogo]:
    saida: list[PrefixoDeJogo] = []
    for raiz in raizes_de_prefixo(home):
        achado = prefixo_de_jogo(raiz)
        if not achado.camadas:
            continue
        if com_nomes:
            achado = PrefixoDeJogo(
                appid=achado.appid,
                raiz=achado.raiz,
                registro=achado.registro,
                camadas=achado.camadas,
                nome=(_nome_do_appid(achado.appid, home)
                      if achado.appid.isdigit() else raiz.name),
            )
        saida.append(achado)
    saida.sort(key=lambda p: (not p.appid.isdigit(), p.appid.zfill(12)))
    return saida


AMBIENTE_SEM_AS_CAMADAS_DA_STEAM: tuple[str, ...] = (
    "DISABLE_VK_LAYER_VALVE_steam_overlay_1=1",
)

ESCOLHA_RELPATH = "hefesto-dualsense4unix/camadas_da_steam_fora.env"

CARREGADOR_DA_KHRONOS = "vulkan-1.dll"

_FUNDO_DA_BUSCA = 4
_TETO_DA_BUSCA = 20_000


def caminho_da_escolha(config_home: Path | None = None) -> Path:
    if config_home is None:
        xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
        config_home = Path(xdg) if xdg else Path.home() / ".config"
    return config_home / ESCOLHA_RELPATH


def camadas_da_steam_fora(config_home: Path | None = None) -> bool:
    try:
        bruto = caminho_da_escolha(config_home).read_bytes()
    except OSError:
        return False
    presentes = set(bruto.decode("utf-8", errors="replace").split("\n"))
    return all(linha in presentes for linha in AMBIENTE_SEM_AS_CAMADAS_DA_STEAM)


def gravar_camadas_da_steam_fora(fora: bool, config_home: Path | None = None) -> None:
    alvo = caminho_da_escolha(config_home)
    if not fora:
        alvo.unlink(missing_ok=True)
        return
    alvo.parent.mkdir(parents=True, exist_ok=True)
    tmp = alvo.with_name(f"{alvo.name}.tmp")
    tmp.write_text(
        "# As correções automáticas da aba Sistema: o lançador entrega esta linha ao\n"
        "# jogo. Sem este arquivo, a Steam decide.\n"
        + "".join(f"{linha}\n" for linha in AMBIENTE_SEM_AS_CAMADAS_DA_STEAM),
        encoding="utf-8",
    )
    os.replace(tmp, alvo)


def tirar_as_linhas_velhas_da_escolha(config_home: Path | None = None) -> bool:
    try:
        bruto = caminho_da_escolha(config_home).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    velhas = [linha for linha in bruto.splitlines()
              if linha.startswith("DISABLE_VK_LAYER_")
              and linha not in AMBIENTE_SEM_AS_CAMADAS_DA_STEAM]
    if not velhas or not camadas_da_steam_fora(config_home):
        return False
    gravar_camadas_da_steam_fora(True, config_home)
    return True


def a_steam_instalou_as_camadas(home: Path | None = None) -> bool:
    lar = Path.home() if home is None else home
    pastas = [lar / ".local" / "share"]
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    if xdg and home is None:
        pastas.insert(0, Path(xdg))
    for pasta in pastas:
        try:
            if any((pasta / "vulkan" / "implicit_layer.d").glob("steam*.json")):
                return True
        except OSError:
            continue
    return False


def traz_o_carregador_da_khronos(pasta_do_jogo: Path) -> bool:
    alvo = CARREGADOR_DA_KHRONOS.lower()
    fila: list[tuple[Path, int]] = [(pasta_do_jogo, 0)]
    vistas = 0
    while fila:
        pasta, fundo = fila.pop(0)
        try:
            entradas = list(os.scandir(pasta))
        except OSError:
            continue
        for entrada in entradas:
            vistas += 1
            if vistas > _TETO_DA_BUSCA:
                return False
            try:
                if entrada.is_file() and entrada.name.lower() == alvo:
                    return True
                if fundo + 1 < _FUNDO_DA_BUSCA and entrada.is_dir(follow_symlinks=False):
                    fila.append((Path(entrada.path), fundo + 1))
            except OSError:
                continue
    return False


def frase_do_estado(fora: bool) -> str:
    if fora:
        return "Sobreposição Vulkan: sem a da Steam"
    return "Sobreposição Vulkan: a Steam decide"


def frase_do_ato(fora: bool) -> str:
    if fora:
        return ("Pronto: a sobreposição e o gravador de shaders da Steam ficam fora "
                "dos jogos, a partir do próximo que abrir.")
    return ("Pronto: a Steam volta a decidir a sobreposição e o gravador de "
            "shaders, a partir do próximo jogo que abrir.")


def caminho_do_estado(home: Path | None = None) -> Path:
    base = home or Path.home()
    xdg = os.environ.get("XDG_STATE_HOME", "").strip()
    state_home = Path(xdg) if xdg and home is None else base / ".local/state"
    return state_home / "hefesto-dualsense4unix" / ESTADO_BASENAME


def ler_estado(home: Path | None = None) -> dict[str, dict[str, dict[str, str]]]:
    try:
        dados = json.loads(caminho_do_estado(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    prefixos = dados.get("prefixos") if isinstance(dados, dict) else None
    if not isinstance(prefixos, dict):
        return {}
    limpo: dict[str, dict[str, dict[str, str]]] = {}
    for appid, camadas in prefixos.items():
        if not isinstance(camadas, dict):
            continue
        limpo[str(appid)] = {
            str(k): v for k, v in camadas.items() if isinstance(v, dict)
        }
    return limpo


def gravar_estado(
    prefixos: dict[str, dict[str, dict[str, str]]], home: Path | None = None
) -> None:
    alvo = caminho_do_estado(home)
    try:
        alvo.parent.mkdir(parents=True, exist_ok=True)
        tmp = alvo.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps({"formato": 1, "prefixos": prefixos}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, alvo)
    except OSError:
        return


_FEITO_CADUCO = "religada-por-fora"

_FEITO_PELA_EXCLUSAO = "religada-pela-exclusao"


def _e_escolha_do_usuario(registro_do_usuario: dict[str, str]) -> bool:
    if registro_do_usuario.get("escolha") != "manter":
        return False
    return registro_do_usuario.get("feito") != _FEITO_CADUCO


def _agora() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def chave_de_estado(chave: str, caminho_windows: str) -> str:
    return f"{chave}|{caminho_windows}"


@dataclass(frozen=True)
class Resultado:
    appid: str
    desligadas: tuple[str, ...] = ()
    religadas: tuple[str, ...] = ()
    respeitadas: tuple[str, ...] = ()
    erro: str = ""

    @property
    def mexeu(self) -> bool:
        return bool(self.desligadas or self.religadas)


def _reescrever(registro: Path, alvos: dict[tuple[str, str], str]) -> None:
    texto = ler_de_terceiro(registro, errors="surrogateescape").texto
    if texto is None:
        raise OSError(f"{registro.name} não se lê")
    saida: list[str] = []
    chave_atual: str | None = None
    quebra = "\r\n" if "\r\n" in texto else "\n"
    for linha in texto.split(quebra):
        if linha.startswith("["):
            secao = _SECAO_RE.match(linha)
            crua = desescapar(secao.group("chave")) if secao is not None else ""
            chave_atual = crua if crua in CHAVES_DE_CAMADAS else None
            saida.append(linha)
            continue
        if chave_atual is None or not linha.startswith('"'):
            saida.append(linha)
            continue
        entrada = _ENTRADA_DWORD_RE.match(linha)
        if entrada is None:
            saida.append(linha)
            continue
        caminho = desescapar(entrada.group("nome"))
        novo = alvos.get((chave_atual, caminho))
        if novo is None:
            saida.append(linha)
            continue
        saida.append(f"{entrada.group('prefixo')}{novo}{entrada.group('sufixo')}")
    escrever_de_terceiro(
        registro, quebra.join(saida), familia="hefesto-camadas", errors="surrogateescape")


def aplicar_no_prefixo(
    prefixo: PrefixoDeJogo,
    *,
    religar: bool = False,
    forcar: bool = False,
    home: Path | None = None,
    pela_exclusao: bool = False,
) -> Resultado:
    estado = ler_estado(home)
    memoria = dict(estado.get(prefixo.appid, {}))
    alvos: dict[tuple[str, str], str] = {}
    desligadas: list[str] = []
    religadas: list[str] = []
    respeitadas: list[str] = []

    if religar:
        for camada in prefixo.camadas:
            marca = chave_de_estado(camada.chave, camada.caminho_windows)
            registro_do_usuario = memoria.get(marca, {})
            if camada.ligada or registro_do_usuario.get("feito") != "desligada":
                continue
            alvos[(camada.chave, camada.caminho_windows)] = registro_do_usuario.get(
                "valor_antes", "00000000"
            )
            religadas.append(camada.nome_curto)
            memoria[marca] = (
                {"feito": _FEITO_PELA_EXCLUSAO, "quando": _agora()}
                if pela_exclusao
                else {"feito": "religada", "escolha": "manter", "quando": _agora()}
            )
    else:
        for camada in prefixo.camadas:
            if not camada.e_sobra:
                continue
            marca = chave_de_estado(camada.chave, camada.caminho_windows)
            registro_do_usuario = memoria.get(marca, {})
            if not forcar and _e_escolha_do_usuario(registro_do_usuario):
                respeitadas.append(camada.nome_curto)
                continue
            alvos[(camada.chave, camada.caminho_windows)] = _DESLIGADA_DWORD
            desligadas.append(camada.nome_curto)
            memoria[marca] = {
                "feito": "desligada",
                "valor_antes": camada.valor,
                "quando": _agora(),
            }

    if not alvos:
        if respeitadas:
            estado[prefixo.appid] = memoria
            gravar_estado(estado, home)
        return Resultado(appid=prefixo.appid, respeitadas=tuple(respeitadas))

    for _chave, caminho in alvos:
        if _e_o_driver(caminho):
            return Resultado(
                appid=prefixo.appid,
                erro=f"recusei mexer no driver do Wine ({caminho})",
            )

    try:
        _reescrever(prefixo.registro, alvos)
    except OSError as exc:
        return Resultado(appid=prefixo.appid, erro=str(exc))

    estado[prefixo.appid] = memoria
    gravar_estado(estado, home)
    return Resultado(
        appid=prefixo.appid,
        desligadas=tuple(desligadas),
        religadas=tuple(religadas),
        respeitadas=tuple(respeitadas),
    )


def curar_todos(
    home: Path | None = None,
    *,
    religar: bool = False,
    forcar: bool = True,
    excluir: Collection[str] = (),
) -> list[Resultado]:
    fora = {str(a).strip() for a in excluir}
    da_steam: set[Path] = set()
    for pasta in pastas_compatdata(home):
        with contextlib.suppress(OSError):
            da_steam.add(pasta.resolve())

    def pulado(p: PrefixoDeJogo) -> bool:
        try:
            pai, raiz = p.raiz.parent.resolve(), p.raiz.resolve()
        except OSError:  # pragma: no cover
            return False
        return p.appid in fora if pai in da_steam else str(raiz) in fora

    return [
        aplicar_no_prefixo(p, religar=religar, forcar=forcar, home=home)
        for p in censo(home)
        if p.camadas and not pulado(p)
    ]


def curar_um_prefixo(
    raiz: Path,
    *,
    appid: str | None = None,
    home: Path | None = None,
    forcar: bool = False,
) -> Resultado:
    prefixo = prefixo_de_jogo(raiz, appid=appid)
    if not prefixo.sobras:
        return Resultado(appid=prefixo.appid)
    return aplicar_no_prefixo(prefixo, forcar=forcar, home=home)


def _linha_de_relatorio(prefixo: PrefixoDeJogo) -> list[str]:
    linhas = [f"{prefixo.rotulo}:"]
    for camada in prefixo.camadas:
        if camada.e_o_driver:
            estado = "driver do Wine — fora da mira"
        elif camada.preservada_por is not None:
            estado = f"preservada ({camada.preservada_por})"
        elif not camada.ligada:
            estado = "desligada"
        elif not camada.presente:
            estado = "registrada, mas o arquivo não está no disco — inerte"
        else:
            estado = "LIGADA — candidata"
        linhas.append(f"    {camada.nome_curto}: {estado}")
    return linhas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Camadas Vulkan implícitas nos prefixos Wine dos jogos."
    )
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--relatorio", action="store_true", help="censo read-only")
    grupo.add_argument("--curar", action="store_true", help="desliga as sobras")
    grupo.add_argument("--devolver", action="store_true", help="religa o que desligamos")
    grupo.add_argument(
        "--prefixo",
        metavar="CAMINHO",
        help="cura UM compatdata/<appid> do jogo que traz o vulkan-1.dll "
        "(usado pelo gancho de lançamento, com --jogo)",
    )
    parser.add_argument(
        "--appid", default=None, help="appid, quando o caminho não o revelar"
    )
    parser.add_argument(
        "--jogo",
        metavar="PASTA",
        default="",
        help="a pasta do jogo (STEAM_COMPAT_INSTALL_PATH); sem o vulkan-1.dll "
        "da Khronos na pasta, o --prefixo não mexe no registro",
    )
    args = parser.parse_args(argv)

    if args.prefixo:
        if not args.jogo or not traz_o_carregador_da_khronos(Path(args.jogo)):
            return 0
        resultado = curar_um_prefixo(
            Path(args.prefixo), appid=args.appid or None, forcar=True)
        if resultado.erro:
            print(f"erro: {resultado.erro}", file=sys.stderr)
            return 1
        if resultado.desligadas:
            print("desligadas: " + ", ".join(resultado.desligadas))
        return 0

    if not sabe_enumerar():
        print(
            "esta cópia não consegue listar os jogos (falta o módulo irmão "
            "steam_launch_options); só o modo --prefixo funciona aqui",
            file=sys.stderr,
        )
        return 2

    if args.relatorio:
        achados = censo()
        if not achados:
            print("nenhum prefixo com camada Vulkan implícita registrada")
            return 0
        for prefixo in achados:
            for linha in _linha_de_relatorio(prefixo):
                print(linha)
        return 0

    resultados = curar_todos(religar=bool(args.devolver))
    mexidos = [r for r in resultados if r.mexeu or r.erro]
    if not mexidos:
        print("nada a mudar")
        return 0
    for resultado in mexidos:
        if resultado.erro:
            print(f"{resultado.appid}: erro: {resultado.erro}", file=sys.stderr)
            continue
        acao = "religadas" if args.devolver else "desligadas"
        nomes = resultado.religadas if args.devolver else resultado.desligadas
        print(f"{resultado.appid}: {acao}: " + ", ".join(nomes))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
