from __future__ import annotations

import contextlib
import errno
import itertools
import json
import os
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.utils.escrita_inteira import (
    escrever_inteiro,
    esperar_a_fila,
    gravar_sem_parar_o_laco,
    no_fio_do_laco,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.nomes_gravados import MARCA_DA_ESCOLHA, MARCA_DA_ESCOLHA_ANTIGA
from hefesto_dualsense4unix.utils.xdg_paths import config_dir

logger = get_logger(__name__)

_SESSION_FILE = "session.json"
_PROFILE_KEY = "last_profile"
_ACTIVE_MARKER_FILE = "active_profile.txt"


@dataclass(frozen=True)
class _BandeirasLidas:
    textos: dict[str, str | None]
    entregar: Callable[[Callable[[], None]], Any]


_BANDEIRAS_LIDAS: ContextVar[_BandeirasLidas | None] = ContextVar("bandeiras_lidas", default=None)

_FALHAS_DO_PEDIDO: ContextVar[list[str] | None] = ContextVar("falhas_do_pedido", default=None)


@contextlib.contextmanager
def contando_as_falhas_de_gravacao() -> Iterator[list[str]]:
    falhas: list[str] = []
    marca = _FALHAS_DO_PEDIDO.set(falhas)
    try:
        yield falhas
    finally:
        _FALHAS_DO_PEDIDO.reset(marca)


def _anotar_a_falha(evento: str) -> None:
    falhas = _FALHAS_DO_PEDIDO.get()
    if falhas is not None:
        falhas.append(evento)


_TRAVA_DO_QUE_VAI = threading.Lock()
_TRAVAS_DA_GRAVACAO: dict[str, threading.Lock] = {}
_O_QUE_VAI_AO_DISCO: dict[str, tuple[int, str | None]] = {}
_GERACOES = itertools.count(1)


def _texto_no_disco(nome: str) -> str | None:
    return _texto_do_caminho(config_dir() / nome)


def _texto_do_caminho(caminho: Path) -> str | None:
    with _TRAVA_DO_QUE_VAI:
        prometido = _O_QUE_VAI_AO_DISCO.get(str(caminho))
    if prometido is not None:
        return prometido[1]
    return caminho.read_text(encoding="utf-8") if caminho.exists() else None


def _prometer(caminho: Path, texto: str | None) -> None:
    with _TRAVA_DO_QUE_VAI:
        _O_QUE_VAI_AO_DISCO[str(caminho)] = (next(_GERACOES), texto)


def _cumprir(caminho: Path, *, levantar: bool, no_disco_depois: bool | None = None) -> None:
    with _TRAVA_DO_QUE_VAI:
        trava = _TRAVAS_DA_GRAVACAO.setdefault(str(caminho), threading.Lock())
    with trava:
        with _TRAVA_DO_QUE_VAI:
            prometido = _O_QUE_VAI_AO_DISCO.get(str(caminho))
        if prometido is None:
            return
        try:
            if prometido[1] is None:
                caminho.unlink(missing_ok=True)
            else:
                escrever_inteiro(caminho, prometido[1], no_disco_depois=no_disco_depois)
        except Exception as exc:
            if levantar:
                raise
            logger.warning("bandeira_nao_gravada", bandeira=caminho.name, err=str(exc))
            _anotar_a_falha("bandeira_nao_gravada")
        finally:
            with _TRAVA_DO_QUE_VAI:
                if _O_QUE_VAI_AO_DISCO.get(str(caminho), prometido)[0] == prometido[0]:
                    _O_QUE_VAI_AO_DISCO.pop(str(caminho), None)


def _entregar_a_bandeira(caminho: Path, texto: str | None) -> None:
    _prometer(caminho, texto)
    _cumprir(caminho, levantar=False)


def _escrever_no_disco(nome: str, texto: str | None) -> None:
    _escrever_no_caminho(config_dir(ensure=True) / nome, texto)


def _escrever_no_caminho(caminho: Path, texto: str | None) -> None:
    if not no_fio_do_laco():
        _prometer(caminho, texto)
        _cumprir(caminho, levantar=True)
        return
    if not os.access(caminho.parent, os.W_OK):
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(caminho.parent))
    _prometer(caminho, texto)
    gravar_sem_parar_o_laco(
        f"sessao:{caminho}", partial(_cumprir, caminho, levantar=False, no_disco_depois=True))


def _ler_a_bandeira(nome: str) -> str | None:
    lidas = _BANDEIRAS_LIDAS.get()
    return _texto_no_disco(nome) if lidas is None else lidas.textos.get(nome)


def _escrever_a_bandeira(nome: str, texto: str | None) -> None:
    lidas = _BANDEIRAS_LIDAS.get()
    if lidas is None:
        _escrever_no_disco(nome, texto)
        return
    lidas.textos[nome] = texto
    lidas.entregar(partial(_entregar_a_bandeira, config_dir() / nome, texto))


def ler_as_bandeiras_do_modo() -> dict[str, str | None]:
    textos: dict[str, str | None] = {}
    for nome in (_MOUSE_EMULATION_FLAG_FILE, _GAMEPAD_EMULATION_FLAG_FILE,
                 _GAMEPAD_DISABLED_FLAG_FILE):
        try:
            textos[nome] = _texto_no_disco(nome)
        except Exception as exc:
            logger.debug("bandeira_nao_lida", bandeira=nome, err=str(exc))
            textos[nome] = None
    return textos


@contextlib.contextmanager
def com_as_bandeiras_lidas(
    textos: Mapping[str, str | None], entregar: Callable[[Callable[[], None]], Any]
) -> Iterator[None]:
    marca = _BANDEIRAS_LIDAS.set(_BandeirasLidas(dict(textos), entregar))
    try:
        yield
    finally:
        _BANDEIRAS_LIDAS.reset(marca)


class _Gravacao:
    gravou: bool = True


@contextlib.contextmanager
def _gravando(evento: str, **campos: Any) -> Iterator[_Gravacao]:
    gravacao = _Gravacao()
    try:
        yield gravacao
    except Exception as exc:
        gravacao.gravou = False
        logger.warning(evento, err=str(exc), **campos)
        _anotar_a_falha(evento)


def _session_path() -> Path:
    return config_dir(ensure=True) / _SESSION_FILE


def save_last_profile(name: str) -> bool:
    with _gravando("session_save_failed", last_profile=name) as gravacao:
        _escrever_no_caminho(_session_path(), json.dumps({_PROFILE_KEY: name}, ensure_ascii=False))
        logger.debug("session_saved", last_profile=name)
    return gravacao.gravou


def load_last_profile() -> str | None:
    try:
        raw = _texto_do_caminho(_session_path())
        if raw is None:
            return None
        data = json.loads(raw)
        name = data.get(_PROFILE_KEY)
        if isinstance(name, str) and name.strip():
            logger.debug("session_loaded", last_profile=name)
            return name.strip()
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    except Exception as exc:
        logger.debug("session_load_failed", err=str(exc))
    return None


def save_active_marker(name: str) -> bool:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir as _config_dir

    with _gravando("active_marker_write_failed", profile=name) as gravacao:
        _escrever_no_caminho(_config_dir(ensure=True) / _ACTIVE_MARKER_FILE, name + "\n")
        logger.debug("active_marker_saved", profile=name)
    return gravacao.gravou


def read_active_marker() -> str | None:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir as _config_dir

    try:
        content = (_texto_do_caminho(_config_dir() / _ACTIVE_MARKER_FILE) or "").strip()
        return content or None
    except Exception:
        return None


def _e_o_freestyle(nome: object) -> bool:
    from hefesto_dualsense4unix.profiles.loader import SLUG_DO_PADRAO
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    return isinstance(nome, str) and mesmo_slug(nome, SLUG_DO_PADRAO)


def _o_perfil_carrega(nome: str) -> bool:
    from hefesto_dualsense4unix.profiles.loader import arquivo_do_perfil

    try:
        return arquivo_do_perfil(nome) is not None
    except Exception:
        return False


def a_escolha_do_usuario(*, freestyle_ligado: bool | None = None) -> str | None:
    from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO

    try:
        ligado = load_freestyle_ligado() if freestyle_ligado is None else freestyle_ligado
        if ligado and _o_perfil_carrega(NOME_DO_PADRAO):
            return NOME_DO_PADRAO
        nome = load_last_profile()
        if nome and not _e_o_freestyle(nome) and _o_perfil_carrega(nome):
            return nome
    except Exception as exc:
        logger.debug("a_escolha_do_usuario_ilegivel", err=str(exc))
    return None


def resolve_boot_profile() -> str | None:
    return a_escolha_do_usuario()


def _apagar_o_espelho() -> None:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir as _config_dir

    with contextlib.suppress(Exception):
        _escrever_no_caminho(_config_dir() / _ACTIVE_MARKER_FILE, None)


def espelhar_a_escolha() -> None:
    nome = a_escolha_do_usuario()
    if nome:
        save_active_marker(nome)
    else:
        _apagar_o_espelho()


def gravar_a_escolha(nome: str) -> None:
    if not _e_o_freestyle(nome):
        save_last_profile(nome)
    esquecer_o_ultimo_jogo()
    espelhar_a_escolha()


_ULTIMO_JOGO_FILE = "ultimo_jogo.json"
_ULTIMO_JOGO_KEY = "perfil"


def _ultimo_jogo_path() -> Path:
    return config_dir(ensure=True) / _ULTIMO_JOGO_FILE


_PEDIDOS_DO_ULTIMO_JOGO = itertools.count()
_PRAZO_DA_FILA_S = 5.0


def _o_ultimo_jogo_fora_do_laco(trabalho: Callable[[], None]) -> None:
    if no_fio_do_laco():
        gravar_sem_parar_o_laco(f"ultimo_jogo:{next(_PEDIDOS_DO_ULTIMO_JOGO)}", trabalho)
        return
    esperar_a_fila(_PRAZO_DA_FILA_S)
    trabalho()


def lembrar_o_ultimo_jogo(nome: str) -> None:
    if not isinstance(nome, str) or not nome.strip() or _e_o_freestyle(nome):
        return
    limpo = nome.strip()

    def gravar() -> None:
        try:
            conteudo = json.dumps({_ULTIMO_JOGO_KEY: limpo}, ensure_ascii=False)
            escrever_inteiro(_ultimo_jogo_path(), conteudo)
            logger.info("o_ultimo_jogo_lembrado", perfil=limpo)
        except Exception as exc:
            logger.warning("o_ultimo_jogo_nao_gravado", perfil=limpo, err=str(exc))

    _o_ultimo_jogo_fora_do_laco(gravar)


def _ultimo_jogo_cru() -> str | None:
    try:
        data = json.loads((config_dir() / _ULTIMO_JOGO_FILE).read_text(encoding="utf-8"))
        nome = data.get(_ULTIMO_JOGO_KEY) if isinstance(data, dict) else None
        if isinstance(nome, str) and nome.strip():
            return nome.strip()
    except (OSError, ValueError) as exc:
        logger.debug("ultimo_jogo_ilegivel", err=str(exc))
    return None


def o_ultimo_jogo() -> str | None:
    nome = _ultimo_jogo_cru()
    if nome and not _e_o_freestyle(nome) and _o_perfil_carrega(nome):
        return nome
    return None


def esquecer_o_ultimo_jogo(nome: str | None = None) -> None:
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    def apagar() -> None:
        atual = _ultimo_jogo_cru()
        if atual is None:
            return
        if nome is not None and atual != nome and not mesmo_slug(atual, nome):
            return
        try:
            (config_dir() / _ULTIMO_JOGO_FILE).unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("o_ultimo_jogo_nao_esquecido", perfil=atual, err=str(exc))
            return
        logger.info("o_ultimo_jogo_esquecido", perfil=atual)

    _o_ultimo_jogo_fora_do_laco(apagar)


def o_jogo_em_cena_no_disco() -> int | None:
    try:
        from hefesto_dualsense4unix.daemon.launch_env import (
            pid_is_alive,
            read_last_exit_marker,
            read_last_exit_pid,
            read_last_run_marker,
            read_last_run_pid,
            wrapper_game_running,
        )

        marcador = read_last_run_marker()
        if marcador is None:
            return None
        pid = read_last_run_pid()
        vivo = wrapper_game_running(
            marker=marcador,
            exit_marker=read_last_exit_marker(),
            pid_alive=pid_is_alive(pid),
            marker_pid=pid,
            exit_pid=read_last_exit_pid(),
        )
        return int(marcador[0]) if vivo else None
    except Exception as exc:
        logger.debug("o_jogo_em_cena_ilegivel", err=str(exc))
        return None


def _o_perfil_do_jogo(appid: int) -> str | None:
    from hefesto_dualsense4unix.profiles.manager import perfil_do_appid

    do_jogo = perfil_do_appid(appid)
    if do_jogo is None or _e_o_freestyle(do_jogo.name):
        return None
    return str(do_jogo.name)


def o_nome_que_o_boot_restaura(
    *, freestyle_ligado: bool, appid_em_cena: int | None,
    perfil_do_jogo: Callable[[int], str | None] = _o_perfil_do_jogo,
) -> str | None:
    from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO

    if freestyle_ligado:
        return NOME_DO_PADRAO
    if appid_em_cena is not None and (do_jogo := perfil_do_jogo(appid_em_cena)) is not None:
        return do_jogo
    if (ultimo := o_ultimo_jogo()) is not None:
        return ultimo
    nome = resolve_boot_profile()
    if _e_o_freestyle(nome):
        nome = a_escolha_do_usuario(freestyle_ligado=False)
    if not nome or _e_o_freestyle(nome):
        return None
    return nome


_PERFIL_DO_JOGO_LEMBRADO: list[tuple[Any, str | None]] = [(None, None)]


def _o_perfil_do_jogo_lembrado(appid: int) -> str | None:
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    try:
        pasta = profiles_dir()
        chave = (appid, str(pasta), pasta.stat().st_mtime_ns)
    except OSError:
        return _o_perfil_do_jogo(appid)
    lembrada, lembrado = _PERFIL_DO_JOGO_LEMBRADO[0]
    if lembrada == chave:
        return lembrado
    nome = _o_perfil_do_jogo(appid)
    _PERFIL_DO_JOGO_LEMBRADO[0] = (chave, nome)
    return nome


def o_nome_que_vale_sem_o_servico() -> str | None:
    from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO

    manda = load_freestyle_ligado() and _o_perfil_carrega(NOME_DO_PADRAO)
    return o_nome_que_o_boot_restaura(
        freestyle_ligado=manda, appid_em_cena=o_jogo_em_cena_no_disco(),
        perfil_do_jogo=_o_perfil_do_jogo_lembrado)


_relogio = time.monotonic

_REINICIO_ATE: list[float] = [0.0]

_REINICIO_SUBIU: list[bool] = [False]


def marcar_o_reinicio(prazo_s: float) -> None:
    _REINICIO_ATE[0] = _relogio() + max(0.0, float(prazo_s))
    _REINICIO_SUBIU[0] = False


def marcar_que_o_servico_subiu(prazo_s: float) -> None:
    _REINICIO_ATE[0] = _relogio() + max(0.0, float(prazo_s))
    _REINICIO_SUBIU[0] = True


def encerrar_o_reinicio() -> None:
    _REINICIO_ATE[0] = 0.0
    _REINICIO_SUBIU[0] = False


def reinicio_em_curso() -> bool:
    return _relogio() < _REINICIO_ATE[0]


def reinicio_subiu() -> bool:
    return reinicio_em_curso() and _REINICIO_SUBIU[0]


def esquecer_a_escolha(nome: str | None = None) -> None:
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    atual = load_last_profile()
    if atual is None:
        return
    if nome is not None and not mesmo_slug(atual, nome) and atual != nome:
        return
    try:
        _escrever_no_caminho(_session_path(), "{}")
        logger.info("a_escolha_do_usuario_esquecida", nome=atual)
    except Exception as exc:
        logger.debug("session_save_failed", err=str(exc))
    espelhar_a_escolha()


_MARCA_DA_ESCOLHA = MARCA_DA_ESCOLHA
_COPIA_DA_SESSAO = "session-antes-da-escolha.json"


def _so_o_freestyle_na_pasta() -> bool:
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    try:
        return all(_e_o_freestyle(arq.stem) for arq in profiles_dir().glob("*.json"))
    except OSError:
        return False


def _a_marca_antiga_ganha_o_nome_novo(base: Path, marca: Path) -> None:
    antiga = base / MARCA_DA_ESCOLHA_ANTIGA
    with contextlib.suppress(OSError):
        if antiga.exists() and not marca.exists():
            os.replace(antiga, marca)
        antiga.unlink(missing_ok=True)
        (base / f"{MARCA_DA_ESCOLHA_ANTIGA}.lock").unlink(missing_ok=True)


def migrar_a_escolha_do_usuario() -> str | None:
    import shutil

    from filelock import FileLock

    try:
        base = config_dir(ensure=True)
        marca = base / _MARCA_DA_ESCOLHA
        _a_marca_antiga_ganha_o_nome_novo(base, marca)
        if marca.exists():
            return None
        with FileLock(str(base / f"{_MARCA_DA_ESCOLHA}.lock")):
            if marca.exists():
                return None
            with contextlib.suppress(OSError):
                _o_cadeado_antigo_vira_freestyle(base)
            sessao = base / _SESSION_FILE
            flag = base / _FREESTYLE_LIGADO_FLAG_FILE
            if not sessao.exists() and not flag.exists() and _so_o_freestyle_na_pasta():
                save_freestyle_ligado(True)
                desfecho = "maquina_nova_nasce_acesa"
            elif not flag.exists() and _e_o_freestyle(load_last_profile()):
                shutil.copy2(sessao, base / _COPIA_DA_SESSAO)
                esquecer_a_escolha()
                desfecho = "freestyle_desligado_vira_sem_escolha"
            else:
                desfecho = "nada_a_mudar"
            espelhar_a_escolha()
            escrever_inteiro(marca, "done\n")
    except Exception as exc:
        logger.warning("a_escolha_do_usuario_nao_migrou", err=str(exc))
        return None
    logger.info("a_escolha_do_usuario_migrada", desfecho=desfecho)
    return desfecho


_PAUSED_FLAG_FILE = "paused.flag"


def save_paused_state(paused: bool) -> bool:
    with _gravando("paused_state_save_failed", paused=paused) as gravacao:
        _escrever_no_disco(_PAUSED_FLAG_FILE, "1\n" if paused else None)
        logger.debug("paused_state_saved", paused=paused)
    return gravacao.gravou


def load_paused_state() -> bool:
    try:
        return _texto_no_disco(_PAUSED_FLAG_FILE) is not None
    except Exception:
        return False


_FREESTYLE_LIGADO_FLAG_FILE = "freestyle_ligado.flag"
_FLAG_DO_CADEADO_ANTIGO = "autoswitch_locked.flag"


def save_freestyle_ligado(ligado: bool) -> bool:
    with _gravando("freestyle_ligado_nao_salvou", ligado=ligado) as gravacao:
        _escrever_no_disco(_FREESTYLE_LIGADO_FLAG_FILE, "1\n" if ligado else None)
        logger.debug("freestyle_ligado_salvo", ligado=ligado)
    return gravacao.gravou


def _o_cadeado_antigo_vira_freestyle(base: Path) -> None:
    antigo = base / _FLAG_DO_CADEADO_ANTIGO
    if not antigo.exists():
        return
    novo = base / _FREESTYLE_LIGADO_FLAG_FILE
    if _texto_do_caminho(novo) is None:
        _escrever_no_caminho(novo, "1\n")
    antigo.unlink(missing_ok=True)
    logger.info("cadeado_antigo_virou_freestyle_ligado")


def load_freestyle_ligado() -> bool:
    try:
        base = config_dir()
        with contextlib.suppress(OSError):
            _o_cadeado_antigo_vira_freestyle(base)
        return _texto_do_caminho(base / _FREESTYLE_LIGADO_FLAG_FILE) is not None
    except Exception:
        return False


_NATIVE_MODE_FLAG_FILE = "native_mode.flag"


def save_native_mode(active: bool, *, emu_stash: dict[str, Any] | None = None) -> bool:
    with _gravando("native_mode_save_failed", active=active) as gravacao:
        _escrever_a_bandeira(
            _NATIVE_MODE_FLAG_FILE, json.dumps(emu_stash or {}) if active else None)
        logger.debug("native_mode_saved", active=active)
    return gravacao.gravou


def load_native_mode() -> tuple[bool, dict[str, Any]]:
    try:
        texto = _texto_no_disco(_NATIVE_MODE_FLAG_FILE)
        if texto is None:
            return False, {}
        raw = texto.strip()
        try:
            stash = json.loads(raw) if raw else {}
            if not isinstance(stash, dict):
                stash = {}
        except (json.JSONDecodeError, ValueError):
            stash = {}
        return True, stash
    except Exception:
        return False, {}


_MOUSE_EMULATION_FLAG_FILE = "mouse_emulation.flag"


def _read_mouse_flag() -> dict[str, Any] | None:
    try:
        texto = _ler_a_bandeira(_MOUSE_EMULATION_FLAG_FILE)
    except Exception:
        return None
    if texto is None:
        return None
    content = texto.strip()
    if not content:
        return {}
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[str, Any] = {}
    raw_enabled = data.get("enabled")
    if isinstance(raw_enabled, bool):
        out["enabled"] = raw_enabled
    for key in ("speed", "scroll_speed"):
        raw = data.get(key)
        if isinstance(raw, int) and not isinstance(raw, bool):
            out[key] = raw
    return out


def save_mouse_emulation(
    enabled: bool,
    speed: int | None = None,
    scroll_speed: int | None = None,
) -> bool:
    with _gravando("mouse_emulation_state_save_failed", enabled=enabled) as gravacao:
        anterior = _read_mouse_flag() or {}
        payload: dict[str, Any] = {"enabled": bool(enabled)}
        for key, valor in (("speed", speed), ("scroll_speed", scroll_speed)):
            if valor is not None:
                payload[key] = int(valor)
            elif key in anterior:
                payload[key] = anterior[key]
        _escrever_a_bandeira(_MOUSE_EMULATION_FLAG_FILE, json.dumps(payload) + "\n")
        logger.debug(
            "mouse_emulation_state_saved",
            enabled=enabled,
            speed=payload.get("speed"),
            scroll_speed=payload.get("scroll_speed"),
        )
    return gravacao.gravou


def load_mouse_preference() -> tuple[bool | None, int | None, int | None]:
    data = _read_mouse_flag()
    if data is None:
        return None, None, None
    return bool(data.get("enabled", True)), data.get("speed"), data.get("scroll_speed")


def load_mouse_emulation() -> tuple[bool, int | None, int | None]:
    enabled, speed, scroll_speed = load_mouse_preference()
    return bool(enabled), speed, scroll_speed


_KEYBOARD_EMULATION_FLAG_FILE = "keyboard_emulation.flag"


def save_keyboard_emulation(enabled: bool) -> bool:
    with _gravando("keyboard_emulation_state_save_failed", enabled=enabled) as gravacao:
        _escrever_no_disco(
            _KEYBOARD_EMULATION_FLAG_FILE, json.dumps({"enabled": bool(enabled)}) + "\n")
        logger.debug("keyboard_emulation_state_saved", enabled=enabled)
    return gravacao.gravou


def load_keyboard_preference() -> bool | None:
    try:
        texto = _texto_no_disco(_KEYBOARD_EMULATION_FLAG_FILE)
        if texto is None:
            return None
        content = texto.strip()
    except Exception:
        return None
    if not content:
        return True
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return True
    if not isinstance(data, dict):
        return True
    raw = data.get("enabled")
    if isinstance(raw, bool):
        return raw
    return True


_NAVEGACAO_INTERNA_FLAG_FILE = "navegacao_interna.flag"
TIPOS_DE_NAVEGACAO = ("interna", "computador")


def save_navegacao_interna(
    ligada: bool, tipo: str, *, interna: bool = True, uso_geral: bool = True
) -> bool:
    with _gravando("navegacao_interna_nao_salvou", ligada=ligada) as gravacao:
        tipo_valido = tipo if tipo in TIPOS_DE_NAVEGACAO else TIPOS_DE_NAVEGACAO[0]
        _escrever_no_disco(_NAVEGACAO_INTERNA_FLAG_FILE, json.dumps({
            "ligada": bool(ligada), "tipo": tipo_valido,
            "interna": bool(interna), "uso_geral": bool(uso_geral)}) + "\n")
        logger.debug("navegacao_interna_salva", ligada=ligada, tipo=tipo_valido)
    return gravacao.gravou


def load_navegacao_interna() -> tuple[bool, str]:
    try:
        texto = _texto_no_disco(_NAVEGACAO_INTERNA_FLAG_FILE)
        if texto is None:
            return True, TIPOS_DE_NAVEGACAO[0]
        data = json.loads(texto.strip() or "{}")
    except Exception:
        return True, TIPOS_DE_NAVEGACAO[0]
    if not isinstance(data, dict):
        return True, TIPOS_DE_NAVEGACAO[0]
    tipo = data.get("tipo")
    return (
        data.get("ligada") is not False,
        tipo if tipo in TIPOS_DE_NAVEGACAO else TIPOS_DE_NAVEGACAO[0],
    )


def load_permitidas() -> tuple[bool, bool, bool]:
    try:
        texto = _texto_no_disco(_NAVEGACAO_INTERNA_FLAG_FILE)
        data = json.loads(texto.strip() or "{}") if texto is not None else None
    except Exception:
        data = None
    if isinstance(data, dict) and isinstance(data.get("interna"), bool) and isinstance(
            data.get("uso_geral"), bool):
        return data["interna"], data["uso_geral"], True
    if load_big_picture():
        return False, True, False
    if not isinstance(data, dict) or data.get("tipo") not in TIPOS_DE_NAVEGACAO:
        return True, True, data is None
    return data["tipo"] == TIPOS_DE_NAVEGACAO[0], True, False


_BIG_PICTURE_FLAG_FILE = "big_picture.flag"
NA_STEAM_BIG_PICTURE = "big-picture"
NA_STEAM_PADRAO = "padrao"
NA_STEAM_ACEITOS = (NA_STEAM_BIG_PICTURE, NA_STEAM_PADRAO)


def save_big_picture(ligado: bool, na_steam: str = NA_STEAM_BIG_PICTURE) -> bool:
    with _gravando("big_picture_nao_salvou", ligado=ligado) as gravacao:
        _escrever_no_disco(_BIG_PICTURE_FLAG_FILE, json.dumps(
            {"ligado": bool(ligado), "na_steam": na_steam}) + "\n")
        logger.debug("big_picture_salvo", ligado=ligado)
    return gravacao.gravou


def load_big_picture() -> bool:
    try:
        texto = _texto_no_disco(_BIG_PICTURE_FLAG_FILE)
        if texto is None:
            return False
        data = json.loads(texto.strip() or "{}")
    except Exception:
        return False
    return isinstance(data, dict) and data.get("ligado") is True


def load_na_steam() -> str:
    try:
        texto = _texto_no_disco(_BIG_PICTURE_FLAG_FILE)
        if texto is None:
            return NA_STEAM_BIG_PICTURE
        data = json.loads(texto.strip() or "{}")
    except Exception:
        return NA_STEAM_BIG_PICTURE
    guardado = data.get("na_steam") if isinstance(data, dict) else None
    return guardado if guardado in NA_STEAM_ACEITOS else NA_STEAM_BIG_PICTURE


_PLUGINS_FLAG_FILE = "plugins.flag"


def plugins_de_antes() -> int:
    pasta = config_dir() / "plugins"
    try:
        return sum(1 for _arquivo in pasta.glob("*.py"))
    except OSError:
        return 0


def load_plugins_enabled() -> bool:
    try:
        flag = config_dir() / _PLUGINS_FLAG_FILE
        if not flag.exists():
            return False
        data = json.loads(flag.read_text(encoding="utf-8") or "{}")
    except Exception:
        return False
    return isinstance(data, dict) and data.get("enabled") is True


_METRICS_FLAG_FILE = "metrics.flag"


def save_metrics_enabled(enabled: bool) -> bool:
    with _gravando("metrics_flag_save_failed", enabled=enabled) as gravacao:
        flag = config_dir(ensure=True) / _METRICS_FLAG_FILE
        escrever_inteiro(flag, json.dumps({"enabled": bool(enabled)}) + "\n")
    return gravacao.gravou


def load_metrics_enabled() -> bool:
    try:
        flag = config_dir() / _METRICS_FLAG_FILE
        if not flag.exists():
            return False
        data = json.loads(flag.read_text(encoding="utf-8") or "{}")
    except Exception:
        return False
    return isinstance(data, dict) and data.get("enabled") is True


_GAMEPAD_EMULATION_FLAG_FILE = "gamepad_emulation.flag"

_GAMEPAD_DISABLED_FLAG_FILE = "gamepad_disabled.flag"


def save_gamepad_emulation(enabled: bool, flavor: str | None = None) -> bool:
    with _gravando("gamepad_emulation_state_save_failed", enabled=enabled) as gravacao:
        if enabled:
            _escrever_a_bandeira(
                _GAMEPAD_EMULATION_FLAG_FILE, f"{(flavor or 'dualsense').strip()}\n")
            _escrever_a_bandeira(_GAMEPAD_DISABLED_FLAG_FILE, None)
        else:
            _escrever_a_bandeira(_GAMEPAD_EMULATION_FLAG_FILE, None)
            _escrever_a_bandeira(_GAMEPAD_DISABLED_FLAG_FILE, "1\n")
        logger.debug("gamepad_emulation_state_saved", enabled=enabled, flavor=flavor)
    return gravacao.gravou


def load_gamepad_preference() -> tuple[bool | None, str | None]:
    try:
        texto = _ler_a_bandeira(_GAMEPAD_EMULATION_FLAG_FILE)
        if texto is not None:
            return True, (texto.strip() or None)
        if _ler_a_bandeira(_GAMEPAD_DISABLED_FLAG_FILE) is not None:
            return False, None
        return None, None
    except Exception:
        return None, None


_GAMEPAD_CAMINHO_FLAG_FILE = "gamepad_caminho.flag"

ORIGEM_DO_GESTO_FORA_DO_JOGO = "gesto_fora_do_jogo"
ORIGEM_DA_MIGRACAO_UNICA = "migracao_unica"


def save_gamepad_caminho(caminho: str | None, *, origem: str | None = None) -> bool:
    with _gravando("gamepad_caminho_save_failed", origem=origem) as gravacao:
        texto = None
        if caminho and caminho.strip():
            from datetime import datetime

            dado = {
                "caminho": caminho.strip(),
                "origem": origem,
                "quando": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
            texto = json.dumps(dado, ensure_ascii=False) + "\n"
        _escrever_no_disco(_GAMEPAD_CAMINHO_FLAG_FILE, texto)
        logger.debug("gamepad_caminho_salvo", caminho=caminho, origem=origem)
    return gravacao.gravou


def load_gamepad_caminho_com_origem() -> tuple[str | None, str | None]:
    try:
        texto = (_texto_no_disco(_GAMEPAD_CAMINHO_FLAG_FILE) or "").strip()
    except Exception:
        return None, None
    if not texto:
        return None, None
    if texto.startswith("{"):
        try:
            dado = json.loads(texto)
        except ValueError:
            return None, None
        if not isinstance(dado, dict):
            return None, None
        caminho = dado.get("caminho")
        origem = dado.get("origem")
        return (
            caminho if isinstance(caminho, str) and caminho else None,
            origem if isinstance(origem, str) and origem else None,
        )
    return texto, None


def load_gamepad_emulation() -> tuple[bool, str | None]:
    enabled, flavor = load_gamepad_preference()
    return bool(enabled), flavor


_COOP_DISABLED_FLAG_FILE = "coop_disabled.flag"
_COOP_ENABLED_FLAG_FILE_LEGACY = "coop_enabled.flag"


def save_coop_enabled(enabled: bool) -> bool:
    with _gravando("coop_enabled_state_save_failed", pedido=bool(enabled)) as gravacao:
        _escrever_no_disco(_COOP_ENABLED_FLAG_FILE_LEGACY, None)
        _escrever_no_disco(_COOP_DISABLED_FLAG_FILE, None)
        logger.debug("coop_enabled_state_saved", enabled=True, pedido=bool(enabled))
    return gravacao.gravou


_COOP_OPTOUT_MIGRATION_MARKER = ".coop_optout_migrated"


MARCA_DO_CAMINHO_DEVOLVIDO = ".caminho_xbox_do_vazamento_devolvido"
MARCA_DA_MASCARA_DEVOLVIDA = ".mascara_xbox_do_vazamento_devolvida"


def migracao_ainda_nao_feita(marca: str) -> bool:
    try:
        if _texto_no_disco(marca) is not None:
            return False
        _escrever_no_disco(marca, "1\n")
        return True
    except Exception as exc:
        logger.debug("migracao_marca_falhou", marca=marca, err=str(exc))
        return False


def migrate_coop_optout() -> bool:
    try:
        if _texto_no_disco(_COOP_OPTOUT_MIGRATION_MARKER) is not None:
            return False
        migrou = _texto_no_disco(_COOP_DISABLED_FLAG_FILE) is not None
        _escrever_no_disco(_COOP_DISABLED_FLAG_FILE, None)
        _escrever_no_disco(_COOP_OPTOUT_MIGRATION_MARKER, "1\n")
        if migrou:
            logger.info("coop_optout_migrado", motivo="o checkbox saiu da UI (LEIGO-01)")
        return migrou
    except Exception as exc:
        logger.debug("coop_optout_migracao_falhou", err=str(exc))
        return False


_ZEROS_DOS_SENSORES_FILE = "zeros-dos-sensores.json"


def ler_os_zeros() -> dict[str, Any]:
    try:
        dados = json.loads((config_dir() / _ZEROS_DOS_SENSORES_FILE).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError, UnicodeDecodeError):
        return {}
    except Exception as exc:
        logger.debug("zeros_load_failed", err=str(exc))
        return {}
    return dados if isinstance(dados, dict) else {}


def gravar_os_zeros(dados: dict[str, Any]) -> bool:
    try:
        path = config_dir(ensure=True) / _ZEROS_DOS_SENSORES_FILE
        texto = json.dumps(dados, ensure_ascii=False, indent=1, sort_keys=True)
        escrever_inteiro(path, texto)
        return True
    except Exception as exc:
        logger.warning("zeros_save_failed", err=str(exc))
        return False


ARRANJO_NAVEGACAO = "navegacao"
ARRANJO_POINT_AND_CLICK = "point_and_click"
ARRANJOS_DO_DESKTOP = (ARRANJO_NAVEGACAO, ARRANJO_POINT_AND_CLICK)
_ARRANJO_DO_DESKTOP_FILE = "arranjo_do_desktop.json"
_PREF_ANTIGA_DA_NAVEGACAO = "jogar_navegacao_no_desligado"


def save_arranjo_do_desktop(arranjo: str) -> bool:
    if arranjo not in ARRANJOS_DO_DESKTOP:
        return False
    with _gravando("arranjo_do_desktop_nao_salvou", arranjo=arranjo) as gravacao:
        _escrever_no_disco(_ARRANJO_DO_DESKTOP_FILE, json.dumps({"arranjo": arranjo}) + "\n")
    return gravacao.gravou


def load_arranjo_do_desktop() -> str:
    try:
        texto = _texto_no_disco(_ARRANJO_DO_DESKTOP_FILE)
        if texto is not None:
            data = json.loads(texto.strip() or "{}")
            if isinstance(data, dict) and data.get("arranjo") in ARRANJOS_DO_DESKTOP:
                return str(data["arranjo"])
        from hefesto_dualsense4unix.app.gui_prefs import load_gui_prefs

        if load_gui_prefs().get(_PREF_ANTIGA_DA_NAVEGACAO) is True:
            return ARRANJO_NAVEGACAO
    except Exception as exc:
        logger.debug("arranjo_do_desktop_nao_leu", err=str(exc))
    return ARRANJO_POINT_AND_CLICK


__all__ = [
    "ARRANJOS_DO_DESKTOP",
    "ARRANJO_NAVEGACAO",
    "ARRANJO_POINT_AND_CLICK",
    "a_escolha_do_usuario",
    "contando_as_falhas_de_gravacao",
    "encerrar_o_reinicio",
    "espelhar_a_escolha",
    "esquecer_a_escolha",
    "gravar_a_escolha",
    "gravar_os_zeros",
    "ler_os_zeros",
    "load_arranjo_do_desktop",
    "load_freestyle_ligado",
    "load_gamepad_caminho_com_origem",
    "load_gamepad_emulation",
    "load_gamepad_preference",
    "load_keyboard_preference",
    "load_last_profile",
    "load_metrics_enabled",
    "load_mouse_emulation",
    "load_mouse_preference",
    "load_paused_state",
    "load_plugins_enabled",
    "marcar_o_reinicio",
    "marcar_que_o_servico_subiu",
    "migrar_a_escolha_do_usuario",
    "o_jogo_em_cena_no_disco",
    "o_nome_que_o_boot_restaura",
    "o_nome_que_vale_sem_o_servico",
    "plugins_de_antes",
    "read_active_marker",
    "reinicio_em_curso",
    "reinicio_subiu",
    "resolve_boot_profile",
    "save_active_marker",
    "save_arranjo_do_desktop",
    "save_coop_enabled",
    "save_freestyle_ligado",
    "save_gamepad_caminho",
    "save_gamepad_emulation",
    "save_keyboard_emulation",
    "save_last_profile",
    "save_metrics_enabled",
    "save_mouse_emulation",
    "save_paused_state",
]
