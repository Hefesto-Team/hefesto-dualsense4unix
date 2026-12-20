from __future__ import annotations

import asyncio
import pathlib
import re
import time
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:  # pragma: no cover
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)

INTERVALO_S = 2.0
TENTATIVAS_DO_EXECUTAVEL = 15
LOJA_STEAM = "steam"
CHAVES_DO_APPID = ("SteamAppId", "STEAM_COMPAT_APP_ID", "SteamGameId")

EMULADORES: dict[str, str] = {
    "retroarch": "retroarch",
    "dolphin-emu": "dolphin",
    "dolphin": "dolphin",
    "pcsx2": "pcsx2",
    "pcsx2-qt": "pcsx2",
    "rpcs3": "rpcs3",
    "azahar": "azahar",
    "citra": "citra",
    "citra-qt": "citra",
    "ryujinx": "ryujinx",
    "yuzu": "yuzu",
    "ppsspp": "ppsspp",
    "ppssppsdl": "ppsspp",
    "ppssppqt": "ppsspp",
    "duckstation": "duckstation",
    "duckstation-qt": "duckstation",
    "cemu": "cemu",
    "xemu": "xemu",
    "melonds": "melonds",
    "mgba": "mgba",
    "mgba-qt": "mgba",
    "flycast": "flycast",
}

INVOLUCROS = frozenset({
    "reaper", "steam-launch-wrapper", "pv-adverb", "pressure-vessel-wrap", "srt-bwrap",
    "bwrap", "bash", "sh", "dash", "env", "python", "python3", "wine", "wine64",
    "wine-preloader", "wine64-preloader", "wineserver", "proton", "umu-run", "mangohud",
    "gamemoderun", "gamescope", "steam", "steamwebhelper", "steam.exe", "explorer.exe",
    "services.exe", "winedevice.exe", "plugplay.exe", "svchost.exe", "rpcss.exe",
    "tabtip.exe", "conhost.exe", "start.exe", "rundll32.exe", "winedbg.exe",
    "steamerrorreporter.exe", "steamerrorreporter64.exe", "crashpad_handler.exe",
})

_BUILDID = re.compile(r'"buildid"\s+"(\d+)"', re.IGNORECASE)


def chave_do_appid(appid: int | None) -> str | None:
    return f"steam_app_{appid}" if isinstance(appid, int) and appid > 0 else None


def buildid_do_acf(texto: str) -> str | None:
    achado = _BUILDID.search(texto)
    return achado.group(1) if achado else None


def _texto(arquivo: pathlib.Path) -> str:
    try:
        return arquivo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def buildid_do_appid(appid: int, pastas: Iterable[pathlib.Path]) -> str | None:
    for pasta in pastas:
        buildid = buildid_do_acf(_texto(pasta / f"appmanifest_{appid}.acf"))
        if buildid:
            return buildid
    return None


def _nome(caminho: str) -> str:
    return caminho.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


def executavel_de(argvs: Iterable[Sequence[str]]) -> str | None:
    candidatos: list[str] = []
    for argv in argvs:
        if not argv or not argv[0]:
            continue
        caminho = argv[0].replace("\\", "/")
        nome = _nome(caminho)
        if not nome or nome.lower() in INVOLUCROS or "/windows/" in caminho.lower():
            continue
        candidatos.append(nome)
    candidatos.sort(key=lambda nome: not nome.lower().endswith(".exe"))
    return candidatos[0] if candidatos else None


def emulador_de(nomes: Iterable[str]) -> str | None:
    for nome in nomes:
        raiz = _nome(nome).lower()
        raiz = raiz[:-4] if raiz.endswith(".exe") else raiz
        raiz = raiz.split(".", 1)[0] if raiz.endswith(".appimage") else raiz
        if achado := _processo_declarado(raiz) or EMULADORES.get(raiz):
            return achado
    return None


def _ambiente(pid_dir: pathlib.Path) -> str:
    try:
        return "\0" + (pid_dir / "environ").read_bytes().decode("utf-8", "replace")
    except OSError:
        return ""


def _argv(pid_dir: pathlib.Path) -> list[str]:
    try:
        cru = (pid_dir / "cmdline").read_bytes().decode("utf-8", "replace")
    except OSError:
        return []
    return [parte for parte in cru.split("\0") if parte]


def argvs_do_appid(appid: int, raiz_proc: pathlib.Path | str = "/proc") -> list[list[str]]:
    raiz = pathlib.Path(raiz_proc)
    marcas = tuple(f"\0{chave}={appid}\0" for chave in CHAVES_DO_APPID)
    try:
        entradas = sorted(
            (e for e in raiz.iterdir() if e.name.isdigit()), key=lambda e: int(e.name))
    except OSError:
        return []
    achados: list[list[str]] = []
    for entrada in entradas:
        ambiente = _ambiente(entrada) + "\0"
        if any(marca in ambiente for marca in marcas):
            argv = _argv(entrada)
            if argv:
                achados.append(argv)
    return achados


def identidade(
    appid: int | None,
    *, raiz_proc: pathlib.Path | str = "/proc",
    pastas: Iterable[pathlib.Path] | None = None,
    jogo: str | None = None, executavel: str | None = None,
) -> dict[str, Any]:
    chave = chave_do_appid(appid)
    if chave is None or appid is None:
        return _identidade_sem_appid(jogo, executavel)
    if pastas is None:
        from hefesto_dualsense4unix.integrations.steam_launch_options import pastas_steamapps

        pastas = pastas_steamapps()
    argvs = argvs_do_appid(appid, raiz_proc)
    return {
        "chave": chave,
        "executavel": executavel_de(argvs),
        "buildid": buildid_do_appid(appid, pastas),
        "loja": LOJA_STEAM,
        "emulador": emulador_de(argv[0] for argv in argvs),
        **_campos_da_escada(appid),
    }


def _campos_da_escada(appid: int) -> dict[str, Any]:
    from hefesto_dualsense4unix.integrations.escada_de_rotas import campos_da_identidade

    try:
        return campos_da_identidade(appid)
    except Exception as exc:
        logger.debug("rota_do_proton_ilegivel", appid=appid, err=str(exc))
        return {}


def rota_chegou(appid: int, rota: Any, raiz_proc: pathlib.Path | str | None = None) -> bool:
    from hefesto_dualsense4unix.integrations.steam_launch_options import _raiz_dos_processos

    raiz = pathlib.Path(raiz_proc or _raiz_dos_processos())
    marcas = tuple(f"\0{chave}={appid}\0" for chave in CHAVES_DO_APPID)
    pedidas = tuple(f"\0{nome}={valor}\0" for nome, valor in rota.variaveis)
    try:
        entradas = [e for e in raiz.iterdir() if e.name.isdigit()]
    except OSError:
        return False
    for entrada in entradas:
        ambiente = _ambiente(entrada) + "\0"
        if any(m in ambiente for m in marcas) and all(p in ambiente for p in pedidas):
            return True
    return False


class Identificador:
    def __init__(self, publicar: Any, calcular: Any = identidade) -> None:
        self._publicar = publicar
        self._calcular = calcular
        self._publicada: dict[str, Any] | None = None
        self._appid: int | str | None = None
        self._tentativas = 0

    def precisa(self, appid: int | str | None) -> bool:
        if self._publicada is None or appid != self._appid:
            return True
        return (
            appid is not None and self._publicada.get("executavel") is None
            and self._tentativas < TENTATIVAS_DO_EXECUTAVEL)

    def receber(self, appid: int | str | None, carga: dict[str, Any]) -> bool:
        self._tentativas = 0 if appid != self._appid else self._tentativas + 1
        self._appid = appid
        if carga == self._publicada:
            return False
        self._publicada = carga
        self._publicar(carga)
        return True


def _processo_declarado(raiz: str) -> str | None:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import o_que_se_declarou

    return dict(o_que_se_declarou().processos).get(raiz)


def _identidade_sem_appid(jogo: str | None, executavel: str | None) -> dict[str, Any]:
    from hefesto_dualsense4unix.mods.manifesto import loja_da_chave

    loja = loja_da_chave(jogo)
    if jogo is None or loja is None:
        return {"chave": None, "executavel": None, "buildid": None, "loja": None, "emulador": None}
    nome = _nome(executavel) if executavel else None
    return {"chave": jogo, "executavel": nome or None, "buildid": None, "loja": loja,
            "emulador": emulador_de([nome]) if nome else None}


def _da_porta(daemon: Any, classe: str) -> str | None:
    from hefesto_dualsense4unix.daemon.launch_env import e_jogo_de_fora

    porta = getattr(getattr(daemon, "_mods_supervisor", None), "porta", None)
    jogo = porta.jogo_da_janela(classe) if porta is not None else None
    return jogo if e_jogo_de_fora(jogo) else None


def _classe_em_foco(daemon: Any) -> str:
    classe = getattr(getattr(daemon, "store", None), "window_detect_current_class", None)
    return classe.strip() if isinstance(classe, str) else ""


def jogo_da_classe(daemon: Any, classe: str | None = None) -> str | None:
    classe = _classe_em_foco(daemon) if classe is None else classe.strip()
    if not classe:
        return None
    from hefesto_dualsense4unix.daemon.launch_env import e_jogo_de_fora
    from hefesto_dualsense4unix.integrations.jogos_locais import jogo_da_janela

    local = jogo_da_janela(classe, _jogos_do_caderno())
    if local is not None and e_jogo_de_fora(local.jogo):
        return local.jogo
    return _da_porta(daemon, classe)


def e_janela_de_jogo(daemon: Any, classe: str | None = None) -> bool:
    classe = _classe_em_foco(daemon) if classe is None else classe.strip()
    if not classe:
        return False
    from hefesto_dualsense4unix.integrations.jogos_locais import jogo_da_janela

    return (jogo_da_janela(classe, _jogos_do_caderno()) is not None
            or _da_porta(daemon, classe) is not None)


def nome_do_jogo(daemon: Any, appid: int | None, regra: str | None) -> str | None:
    if (chave := chave_do_appid(appid)) is not None:
        return chave
    from hefesto_dualsense4unix.daemon.lifecycle import ha_jogo_em_cena

    return regra or (jogo_da_classe(daemon) if ha_jogo_em_cena(daemon) else None)


def _appid(daemon: Any) -> int | None:
    valor = getattr(daemon, "appid_em_cena", None)
    return valor if isinstance(valor, int) and not isinstance(valor, bool) and valor > 0 else None


def _jogos_do_caderno() -> list[Any]:
    from hefesto_dualsense4unix.integrations.jogos_locais import jogos_de_janela_prontos

    return jogos_de_janela_prontos()


def _perfil_do_disco(nome: str) -> Any:
    from hefesto_dualsense4unix.daemon.subsystems.autoswitch import _perfil_que_so_se_le

    return _perfil_que_so_se_le(nome)


class JogoDaRegra:

    def __init__(self, carimbo: Any = None, jogos: Any = _jogos_do_caderno,
                 perfil: Any = _perfil_do_disco) -> None:
        self._carimbo = carimbo
        self._jogos = jogos
        self._perfil = perfil
        self._visto: tuple[Any, ...] | None = None
        self._chave: str | None = None

    def __call__(self, nome: str | None) -> str | None:
        if not isinstance(nome, str) or not nome:
            return None
        try:
            from hefesto_dualsense4unix.profiles.loader import jogo_do_perfil

            jogos = self._jogos()
            carimbo = self._carimbo(nome) if callable(self._carimbo) else None
            visto = (nome, carimbo, id(jogos), len(jogos))
            if visto != self._visto or carimbo is None:
                perfil = self._perfil(nome) if jogos else None
                self._chave = (jogo_do_perfil(perfil, jogos) or None) if perfil else None
                self._visto = visto
            return self._chave
        except Exception as exc:
            logger.debug("jogo_da_regra_ilegivel", err=str(exc))
            return None


def _perfil_ativo(daemon: Any) -> str | None:
    nome = getattr(getattr(daemon, "store", None), "active_profile", None)
    return nome if isinstance(nome, str) and nome else None


def _executavel_em_foco(daemon: Any) -> str | None:
    ler = getattr(getattr(daemon, "store", None), "window_detect_current_exe", None)
    valor = ler() if callable(ler) else ler
    return valor if isinstance(valor, str) and valor else None


def _controles(daemon: Any) -> list[Any]:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import controles_do_daemon

    try:
        return list(controles_do_daemon(daemon))
    except Exception as exc:
        logger.debug("rota_do_proton_sem_controles", err=str(exc))
        return []


def _transportes(daemon: Any) -> list[str]:
    from hefesto_dualsense4unix.daemon.connection import transportes_dos_alvos_de

    try:
        return list((transportes_dos_alvos_de(daemon) or {}).values())
    except Exception as exc:
        logger.debug("rota_do_proton_sem_transporte", err=str(exc))
        return []


def _gatilho_aceso(daemon: Any) -> bool:
    from hefesto_dualsense4unix.daemon.subsystems.gatilho_do_jogo import _vista_do

    vista = _vista_do(daemon, criar=False)
    if vista is None:
        return False
    with vista.trava:
        return any(linha.ligada for linha in vista.linhas.values())


def _haptica_viva(daemon: Any, controles: list[Any]) -> bool:
    manda = getattr(getattr(daemon, "_alto_falante_subsystem", None),
                    "o_jogo_manda_a_haptica", None)
    if not callable(manda):
        return False
    try:
        return any(bool(manda(c.uniq)) for c in controles)
    except Exception as exc:
        logger.debug("rota_do_proton_sem_haptica", err=str(exc))
        return False


def leitura_da_mesa(daemon: Any, appid: int | None, agora: float | None = None) -> Any:
    from hefesto_dualsense4unix.integrations.escada_de_rotas import (
        Leitura,
        Mesa,
        chave_do_transporte,
    )

    contar = getattr(getattr(daemon, "bus", None), "contagem_por_topico", None)
    contagem = contar() if callable(contar) else {}
    controles = _controles(daemon)
    modos = frozenset(str(c.modo) for c in controles if getattr(c, "modo", None))
    return Leitura(
        appid=appid,
        mesa=Mesa(chave_do_transporte(_transportes(daemon)), modos),
        agora=time.monotonic() if agora is None else agora,
        apertos=int(contagem.get(EventTopic.BUTTON_DOWN, 0)),
        vibracoes=int(contagem.get(EventTopic.JOGO_VIBRACAO, 0)),
        gatilho_aceso=appid is not None and _gatilho_aceso(daemon),
        haptica_viva=appid is not None and _haptica_viva(daemon, controles),
    )


async def identidade_do_jogo_loop(daemon: DaemonProtocol) -> None:
    bus = getattr(daemon, "bus", None)
    if bus is None:
        return
    from hefesto_dualsense4unix.daemon.subsystems.autoswitch import _carimbo_do_perfil
    from hefesto_dualsense4unix.integrations.escada_de_rotas import EscadaDeRotas

    quem = Identificador(lambda carga: bus.publish(EventTopic.JOGO_IDENTIDADE, carga))
    da_regra = JogoDaRegra(_carimbo_do_perfil)
    escada = EscadaDeRotas(rota_chegou=rota_chegou)
    while not daemon._is_stopping():
        appid = _appid(daemon)
        regra = None if appid is not None else await asyncio.to_thread(
            da_regra, _perfil_ativo(daemon))
        jogo = None if appid is not None else nome_do_jogo(daemon, None, regra)
        alvo = appid if appid is not None else jogo
        mudou = await _subir_a_escada(escada, daemon, appid)
        if mudou or quem.precisa(alvo):
            quem.receber(alvo, await asyncio.to_thread(
                identidade, appid, jogo=jogo, executavel=_executavel_em_foco(daemon)))
        await asyncio.sleep(INTERVALO_S)


async def _subir_a_escada(escada: Any, daemon: Any, appid: int | None) -> bool:
    try:
        return bool(await asyncio.to_thread(escada.tique, leitura_da_mesa(daemon, appid)))
    except Exception as exc:
        logger.debug("rota_do_proton_tique_falhou", err=str(exc))
        return False


def start_identidade_do_jogo(daemon: DaemonProtocol) -> None:
    task = asyncio.create_task(identidade_do_jogo_loop(daemon), name="identidade_do_jogo_loop")
    daemon._tasks.append(task)
    logger.info("identidade_do_jogo_iniciada")
