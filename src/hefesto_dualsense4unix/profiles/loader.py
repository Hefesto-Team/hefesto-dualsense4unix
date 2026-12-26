from __future__ import annotations

import calendar
import contextlib
import copy
import errno
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextvars import Context, ContextVar, copy_context
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, NamedTuple, TypeVar

from filelock import FileLock
from pydantic import ValidationError

from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar as _mascarar
from hefesto_dualsense4unix.profiles.schema import (
    CHAVE_DO_COMANDO_NO_ARQUIVO,
    PRIORIDADE_MAXIMA,
    PRIORIDADE_MINIMA,
    VERSAO_DO_PERFIL,
    MatchCriteria,
    Profile,
    ProfileModeConfig,
    appid_do_perfil_da_comunidade,
    mira_antiga_na_forma_nova,
    ponte_da_comunidade,
    recusa_do_perfil_da_comunidade,
)
from hefesto_dualsense4unix.profiles.slug import slugify
from hefesto_dualsense4unix.profiles.steam_app import (
    e_janela_de_lancador,
    e_janela_do_cliente_steam,
    steam_appid_from_wm_class,
)
from hefesto_dualsense4unix.utils.escrita_inteira import (
    PedidoQueGrava,
    anotar_a_falha,
    escrever_inteiro,
    gesto_de_agora,
    gravar_sem_parar_o_laco,
    no_fio_do_laco,
    quem_pede,
)
from hefesto_dualsense4unix.utils.leitura_pela_assinatura import LeituraPelaAssinatura
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import bases_de_instalacao
from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

if TYPE_CHECKING:  # pragma: no cover
    from hefesto_dualsense4unix.integrations.jogos_locais import JogoLocal

logger = get_logger(__name__)

LOCK_SUFFIX = ".lock"

class PerfilDeVersaoMaisNovaError(ValueError):
    def __init__(self, nome: str, versao: int) -> None:
        self.nome = nome
        self.versao = versao
        super().__init__(
            f"“{nome}” é de uma versão mais nova do Hefesto (formato {versao}): "
            f"esta versão lê até o formato {VERSAO_DO_PERFIL}"
        )


_PROFILE_DECODE_ERRORS: tuple[type[BaseException], ...] = (
    json.JSONDecodeError,
    ValidationError,
    UnicodeDecodeError,
    PerfilDeVersaoMaisNovaError,
)

_FORBIDDEN_IDENTIFIER_TOKENS = ("/", "\\", "\x00")


def _reject_traversal(identifier: str) -> None:
    if not isinstance(identifier, str) or not identifier:
        raise ValueError("identifier de perfil vazio ou inválido")
    for token in _FORBIDDEN_IDENTIFIER_TOKENS:
        if token in identifier:
            raise ValueError(
                f"identifier de perfil contém caractere proibido: {token!r}"
            )
    if ".." in identifier:
        raise ValueError("identifier de perfil contém sequência '..'")


def _lock_path(path: Path) -> Path:
    return path.with_suffix(path.suffix + LOCK_SUFFIX)


def _trava_do_perfil(path: Path) -> FileLock:
    return FileLock(str(_lock_path(path)), is_singleton=True)


SEED_MARKER_NAME = ".seeded_presets"

NOME_DO_PADRAO = "Freestyle"
ARQUIVO_DO_PADRAO = "freestyle.json"
ARQUIVOS_DE_FABRICA: tuple[str, ...] = (ARQUIVO_DO_PADRAO,)
SLUG_DO_PADRAO = "freestyle"
ARQUIVO_DO_PERSONALIZADO = "personalizado.json"
SLUG_DO_PERSONALIZADO = "personalizado"
NOME_ANTIGO_DO_PADRAO = "meu_perfil"
ARQUIVO_ANTIGO_DO_PADRAO = "meu_perfil.json"
BACKUP_DO_PADRAO = "meu_perfil.json.antes-de-personalizado"

_RENAME_PADRAO_MARKER = ".perfil_padrao_renomeado"

SEED_SKIP_ENV_VAR = "HEFESTO_DUALSENSE4UNIX_SKIP_PRESET_SEED"

def _fontes_de_fabrica(subpasta: str) -> tuple[Path, ...]:
    return tuple(base / "assets" / subpasta for base in bases_de_instalacao())


_DEFAULT_SEED_SOURCE_DIRS: tuple[Path, ...] = _fontes_de_fabrica("profiles_default")

_ESTILO_DE_JOGO_SOURCE_DIRS: tuple[Path, ...] = _fontes_de_fabrica("estilos_de_jogo")

ARQUIVOS_DOS_ESTILOS_DE_JOGO: tuple[str, ...] = (
    "acao.json",
    "aventura.json",
    "corrida.json",
    "esportes.json",
    "fallback.json",
    "fps.json",
    "navegacao.json",
    "point_and_click.json",
)


@dataclass(frozen=True)
class MoldeDePerfil:
    chave: str
    nome: str
    button_actions: Mapping[str, str]
    velocidade: int = 8
    rolagem: int = 1
    so_com_o_estilo: str | None = None


MOLDES_DE_PERFIL: tuple[MoldeDePerfil, ...] = (
    MoldeDePerfil("point_and_click", "Point and click", {
        "cross": "BTN_LEFT", "circle": "BTN_RIGHT", "triangle": "KEY_ESC",
        "l3_direcao": "__CURSOR__", "r3_direcao": "__ROLAGEM__"}),
    MoldeDePerfil("visual_novel", "Visual novel", {
        "cross": "BTN_LEFT", "circle": "BTN_RIGHT", "square": "KEY_LEFTCTRL",
        "triangle": "KEY_ESC", "l3_direcao": "__CURSOR__", "r3_direcao": "__ROLAGEM__"}),
    MoldeDePerfil("mouse", "Mouse", {
        "cross": "BTN_LEFT", "circle": "BTN_RIGHT",
        "l3_direcao": "__CURSOR__", "r3_direcao": "__ROLAGEM__"}),
    MoldeDePerfil("mouse_e_teclado", "Mouse e teclado", {
        "cross": "BTN_LEFT", "circle": "KEY_ESC", "square": "KEY_SPACE",
        "triangle": "KEY_ENTER", "dpad_up": "KEY_UP", "dpad_down": "KEY_DOWN",
        "dpad_left": "KEY_LEFT", "dpad_right": "KEY_RIGHT", "l3_direcao": "__CURSOR__"}),
)

MOLDE_POR_CHAVE: dict[str, MoldeDePerfil] = {m.chave: m for m in MOLDES_DE_PERFIL}

MOLDES_TRAZIDOS: dict[str, MoldeDePerfil] = {}


def trazer_moldes(moldes: Iterable[MoldeDePerfil]) -> None:
    for velho in MOLDES_TRAZIDOS:
        MOLDE_POR_CHAVE.pop(velho, None)
    MOLDES_TRAZIDOS.clear()
    for m in moldes:
        if m.chave not in MOLDE_POR_CHAVE:
            MOLDES_TRAZIDOS[m.chave] = MOLDE_POR_CHAVE[m.chave] = m


def moldes_a_vista(pedidos: frozenset[str] | set[str] = frozenset(),
                   guardado: str | None = None) -> tuple[MoldeDePerfil, ...]:
    return tuple(m for m in (*MOLDES_DE_PERFIL, *MOLDES_TRAZIDOS.values())
                 if m.so_com_o_estilo is None or m.so_com_o_estilo in pedidos
                 or m.chave == guardado)


def perfil_do_molde(chave: str, nome: str, *, prioridade: int = 0) -> Profile:
    from hefesto_dualsense4unix.profiles.schema import MatchManual, ProfileMouseConfig

    molde = MOLDE_POR_CHAVE[chave]
    return Profile(
        name=nome,
        match=MatchManual(),
        priority=prioridade,
        button_actions=dict(molde.button_actions),
        mouse=ProfileMouseConfig(
            enabled=True, speed=molde.velocidade, scroll_speed=molde.rolagem),
    )

ESTILOS_DE_JOGO_DIR_NAME = "estilos-de-jogo"

_ESTILOS_MIGRATION_MARKER = ".generos_viraram_estilo_de_jogo"

_seed_attempted: bool = False

_sem_fonte_avisada: bool = False


def _seed_source_file(
    fname: str, source_dirs: Sequence[Path] | None = None
) -> Path | None:
    candidates = (
        (*_DEFAULT_SEED_SOURCE_DIRS, *_ESTILO_DE_JOGO_SOURCE_DIRS)
        if source_dirs is None
        else tuple(source_dirs)
    )
    for base in candidates:
        p = base / fname
        if p.is_file():
            return p
    return None


def seed_default_presets(
    dest_dir: Path | None = None,
    source_dirs: Sequence[Path] | None = None,
) -> list[str]:
    global _sem_fonte_avisada
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    candidates = _DEFAULT_SEED_SOURCE_DIRS if source_dirs is None else tuple(source_dirs)
    source = next((c for c in candidates if c.is_dir()), None)
    if source is None:
        if not _sem_fonte_avisada:
            _sem_fonte_avisada = True
            logger.warning(
                "perfis_de_fabrica_sem_fonte",
                bases=[str(c) for c in candidates],
                efeito="o Freestyle e os estilos de jogo de fábrica não foram semeados",
            )
        return []

    directory.mkdir(parents=True, exist_ok=True)
    marker = directory / SEED_MARKER_NAME
    copied: list[str] = []
    with FileLock(str(_lock_path(marker))):
        seeded: set[str] = set()
        if marker.exists():
            seeded = set(marker.read_text(encoding="utf-8").splitlines())
        new_entries: list[str] = []
        for fname in ARQUIVOS_DE_FABRICA:
            src = source / fname
            semeado = fname in seeded
            if (semeado and fname != ARQUIVO_DO_PADRAO) or not src.is_file():
                continue
            if fname == ARQUIVO_DO_PADRAO and _o_slot_do_usuario_tem_nome_antigo(directory):
                if not semeado:
                    new_entries.append(fname)
                continue
            dest = directory / fname
            if dest.exists():
                if not semeado:
                    new_entries.append(fname)
                continue
            escrever_inteiro(dest, src.read_bytes())
            if not semeado:
                new_entries.append(fname)
            copied.append(fname)
        if new_entries or not marker.exists():
            with marker.open("a", encoding="utf-8") as fh:
                for fname in new_entries:
                    fh.write(f"{fname}\n")
    if copied:
        logger.info("presets_seeded", copied=copied, source=str(source))
    return copied


def _repontar_a_sessao_para_o_padrao_novo() -> None:
    from hefesto_dualsense4unix.utils.session import (
        load_last_profile,
        read_active_marker,
        save_active_marker,
        save_last_profile,
    )

    with contextlib.suppress(Exception):
        if load_last_profile() == NOME_ANTIGO_DO_PADRAO:
            save_last_profile(NOME_DO_PADRAO)
    with contextlib.suppress(Exception):
        if read_active_marker() == NOME_ANTIGO_DO_PADRAO:
            save_active_marker(NOME_DO_PADRAO)


def migrate_default_profile_name(dest_dir: Path | None = None) -> str | None:
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _RENAME_PADRAO_MARKER
    if marker.exists():
        return None
    antigo = directory / ARQUIVO_ANTIGO_DO_PADRAO
    novo = directory / ARQUIVO_DO_PADRAO
    renomeado: str | None = None
    desfecho = "sem_perfil_antigo"
    with FileLock(str(_lock_path(marker))):
        if marker.exists():
            return None
        if (novo.exists() and antigo.is_file()
                and not _e_o_de_fabrica_intocado(novo)):
            desfecho = "padrao_ja_existe"
        elif antigo.is_file():
            dados: object = None
            try:
                dados = json.loads(antigo.read_text(encoding="utf-8"))
            except Exception as exc:
                desfecho = "ilegivel"
                logger.warning("perfil_padrao_rename_ilegivel", err=str(exc))
            if isinstance(dados, dict):
                if dados.get("name") == NOME_ANTIGO_DO_PADRAO:
                    dados["name"] = NOME_DO_PADRAO
                    _o_freestyle_vale_fora_do_jogo(dados)
                    escrever_inteiro(
                        novo, json.dumps(dados, ensure_ascii=False, indent=2) + "\n"
                    )
                    antigo.replace(directory / BACKUP_DO_PADRAO)
                    renomeado = NOME_DO_PADRAO
                    desfecho = "renomeado"
                else:
                    desfecho = "nome_mudado_pela_usuaria"
        with contextlib.suppress(Exception):
            escrever_inteiro(marker, "done\n")
    if renomeado:
        _repontar_a_sessao_para_o_padrao_novo()
    logger.info(
        "perfil_padrao_renomeado",
        desfecho=desfecho,
        de=NOME_ANTIGO_DO_PADRAO,
        para=NOME_DO_PADRAO if renomeado else None,
        backup=BACKUP_DO_PADRAO if renomeado else None,
    )
    return renomeado


_PERSONALIZADO_VIROU_FREESTYLE_MARKER = ".personalizado_virou_freestyle"


def _o_slot_do_usuario_tem_nome_antigo(directory: Path) -> bool:
    return any((directory / nome).exists()
               for nome in (ARQUIVO_ANTIGO_DO_PADRAO, ARQUIVO_DO_PERSONALIZADO))


def _fabrica_antiga(
    prioridade: int,
    barra: list[int],
    lampadas: list[bool],
    brilho: float,
    *,
    com_teclas: bool,
    gatilho: dict[str, object] | None = None,
) -> dict[str, object]:
    lado = gatilho if gatilho is not None else {"mode": "Off", "params": []}
    dados: dict[str, object] = {
        "name": NOME_DO_PADRAO,
        "version": 1,
        "match": {"type": "any"},
        "priority": prioridade,
        "triggers": {"left": dict(lado), "right": dict(lado)},
        "leds": {"lightbar": barra, "player_leds": lampadas,
                 "lightbar_brightness": brilho},
        "rumble": {"passthrough": True},
    }
    if com_teclas:
        dados["key_bindings"] = None
    return dados


_FABRICAS_ANTERIORES_DO_FREESTYLE: tuple[dict[str, object], ...] = (
    _fabrica_antiga(5, [97, 53, 131], [True, False, False, False, False], 1.0,
                    com_teclas=False),
    _fabrica_antiga(0, [40, 80, 180], [False, False, True, False, False], 0.4,
                    com_teclas=False),
    _fabrica_antiga(0, [40, 80, 180], [False, False, True, False, False], 0.4,
                    com_teclas=True),
    _fabrica_antiga(1, [40, 80, 180], [False, False, True, False, False], 0.4,
                    com_teclas=True),
    _fabrica_antiga(1, [40, 80, 180], [False, False, True, False, False], 1.0,
                    com_teclas=True),
    _fabrica_antiga(1, [40, 80, 180], [False, False, True, False, False], 1.0,
                    com_teclas=True,
                    gatilho={"mode": "Rigid", "params": [5, 200]}),
)


def _e_o_de_fabrica_intocado(path: Path) -> bool:
    try:
        dados = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if dados in _FABRICAS_ANTERIORES_DO_FREESTYLE:
        return True
    asset = _seed_source_file(ARQUIVO_DO_PADRAO)
    if asset is None:
        return False
    try:
        return bool(dados == json.loads(asset.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def _o_freestyle_vale_fora_do_jogo(dados: dict[str, object]) -> None:
    match = dados.get("match")
    if not isinstance(match, dict) or match.get("type") != "criteria":
        return
    if match.get("window_title_regex") or match.get("process_name"):
        return
    classes = match.get("window_class")
    if not isinstance(classes, list) or not classes:
        return
    from hefesto_dualsense4unix.profiles.autoswitch import OWN_GUI_WM_CLASSES

    if all(isinstance(c, str) and c.strip().casefold() in OWN_GUI_WM_CLASSES
           for c in classes):
        dados["match"] = {"type": "any"}


def _e_o_personalizado(nome: object) -> bool:
    if not isinstance(nome, str) or not nome.strip():
        return False
    try:
        return slugify(nome) == SLUG_DO_PERSONALIZADO
    except ValueError:
        return False


def _repontar_a_sessao_do_personalizado() -> None:
    from hefesto_dualsense4unix.utils.session import (
        load_last_profile,
        read_active_marker,
        save_active_marker,
        save_last_profile,
    )

    with contextlib.suppress(Exception):
        if _e_o_personalizado(load_last_profile()):
            save_last_profile(NOME_DO_PADRAO)
    with contextlib.suppress(Exception):
        if _e_o_personalizado(read_active_marker()):
            save_active_marker(NOME_DO_PADRAO)


def _trocar_o_personalizado(directory: Path) -> tuple[str, Path | None]:
    antigo = directory / ARQUIVO_DO_PERSONALIZADO
    novo = directory / ARQUIVO_DO_PADRAO
    bruto = _bytes_se_existe(antigo)
    if bruto is None:
        return "sem_personalizado", None
    try:
        dados = json.loads(bruto.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        logger.warning("personalizado_ilegivel", err=str(exc))
        return "ilegivel", None
    if not isinstance(dados, dict):
        return "ilegivel", None
    if not _e_o_personalizado(dados.get("name")):
        return "nome_mudado_pela_usuaria", None
    if novo.exists() and not _e_o_de_fabrica_intocado(novo):
        return "freestyle_ja_existe", None
    copia = _arquivar_versao(SLUG_DO_PERSONALIZADO, bruto, raiz=directory)
    if copia is None:
        return "sem_copia", None
    dados["name"] = NOME_DO_PADRAO
    _o_freestyle_vale_fora_do_jogo(dados)
    _atomic_write_json(novo, dados)
    antigo.unlink()
    return "renomeado", copia


def o_personalizado_vira_freestyle(dest_dir: Path | None = None) -> Path | None:
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _PERSONALIZADO_VIROU_FREESTYLE_MARKER
    if marker.exists():
        return None
    antigo = directory / ARQUIVO_DO_PERSONALIZADO
    copia: Path | None = None
    desfecho = "sem_personalizado"
    with FileLock(str(_lock_path(marker))):
        if marker.exists():
            return None
        if antigo.is_file():
            with FileLock(str(_lock_path(antigo))):
                desfecho, copia = _trocar_o_personalizado(directory)
            if copia is not None:
                _lock_path(antigo).unlink(missing_ok=True)
        if desfecho != "sem_copia":
            with contextlib.suppress(Exception):
                escrever_inteiro(marker, "done\n")
    if copia is not None:
        _repontar_a_sessao_do_personalizado()
    logger.info(
        "personalizado_virou_freestyle",
        desfecho=desfecho,
        copia=str(copia) if copia is not None else None,
    )
    return copia


def _o_solto_de_um_molde(perfil: Profile) -> bool:
    if perfil.estilo or perfil.match.type != "manual" or not perfil.button_actions:
        return False
    return any(re.fullmatch(re.escape(m.nome) + r"( \d+)?", perfil.name) for m in MOLDES_DE_PERFIL)


def _as_lembrancas_do_solto_vao_ao_jogo(solto: str, jogo: str) -> None:
    from hefesto_dualsense4unix.profiles.manager import levar_o_perfil_renomeado
    from hefesto_dualsense4unix.utils import maquina

    if maquina.comando_do_evento(jogo) and maquina.comando_do_evento(solto):
        maquina.gravar_os_comandos_dos_eventos({solto: None})
    levar_o_perfil_renomeado(solto, jogo)


_SOLTO_FOI_AO_JOGO_MARKER = ".point_and_click_solto_foi_ao_jogo"


def o_point_and_click_solto_vai_ao_jogo() -> list[str]:
    directory = profiles_dir(ensure=True)
    marker = directory / _SOLTO_FOI_AO_JOGO_MARKER
    if marker.exists():
        return []
    with _anota_o_semeio(directory), FileLock(str(_lock_path(marker))):
        if marker.exists():
            return []
        levados = _levar_os_soltos_aos_jogos()
        with contextlib.suppress(OSError):
            escrever_inteiro(marker, "done\n")
    return levados


def _levar_os_soltos_aos_jogos() -> list[str]:
    from hefesto_dualsense4unix.utils import maquina

    perfis = [p for p in _ler_todos_os_perfis(copiar=True) if p.name != NOME_DO_PADRAO]
    computador = ""
    with contextlib.suppress(OSError, ValueError):
        mouse = maquina.carregar_maquina().computador.global_.mouse
        computador = (mouse.point_and_click if mouse is not None else None) or ""
    levados: list[str] = []
    for solto in (p for p in perfis if _o_solto_de_um_molde(p)):
        alvo = f"perfil:{solto.name}"
        quem = [p for p in perfis if p.mouse is not None and p.mouse.point_and_click == alvo
                and p.name != solto.name]
        jogo = quem[0] if len(quem) == 1 else None
        if jogo is None or jogo.mouse is None or not jogo.estilo or computador == alvo:
            continue
        jogo = jogo.model_copy(update={
            "button_actions": {**(jogo.button_actions or {}), **(solto.button_actions or {})},
            "key_bindings": (solto.key_bindings if solto.key_bindings is not None
                             else jogo.key_bindings),
            "mouse": jogo.mouse.model_copy(update={"point_and_click": f"perfil:{jogo.name}"})})
        save_profile(jogo, origem="o_point_and_click_solto_vai_ao_jogo")
        delete_profile(solto.name)
        _as_lembrancas_do_solto_vao_ao_jogo(solto.name, jogo.name)
        levados.append(solto.name)
        logger.info("point_and_click_solto_foi_ao_jogo", solto=solto.name, jogo=jogo.name)
    return levados


def o_perfil_de_fora_do_jogo() -> str | None:
    _maybe_seed_presets()
    with contextlib.suppress(Exception):
        if (profiles_dir() / ARQUIVO_DO_PADRAO).is_file():
            return NOME_DO_PADRAO
    return None


_FREESTYLE_DE_FABRICA_NASCE_LIGADO_MARKER = ".freestyle_de_fabrica_nasce_ligado"


def _impressao_dos_dados(dados: object) -> str:
    canonico = json.dumps(dados, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def _impressao_do_asset(asset: Path) -> str | None:
    try:
        dados = json.loads(asset.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return _impressao_dos_dados(dados)


def _a_marca_ja_levou(marker: Path, impressao: str | None) -> bool:
    try:
        return marker.read_text(encoding="utf-8").strip() == impressao
    except OSError:
        return False


def _a_fabrica_que_a_marca_guarda(marker: Path) -> str | None:
    bruto = _bytes_se_existe(marker)
    guardada = bruto.decode("utf-8", "replace").strip() if bruto is not None else ""
    return guardada if re.fullmatch(r"[0-9a-f]{64}", guardada) else None


def _levar_a_fabrica_nova(
    alvo: Path, asset: Path, directory: Path, fabrica_anterior: str | None = None
) -> tuple[str, Path | None]:
    bruto = _bytes_se_existe(alvo)
    if bruto is None:
        return "sem_freestyle", None
    try:
        dados = json.loads(bruto.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "ilegivel", None
    da_marca = fabrica_anterior is not None and _impressao_dos_dados(dados) == fabrica_anterior
    if not da_marca and dados not in _FABRICAS_ANTERIORES_DO_FREESTYLE:
        return "nao_e_a_fabrica_antiga", None
    copia = _arquivar_versao(SLUG_DO_PADRAO, bruto, raiz=directory)
    if copia is None:
        return "sem_copia", None
    escrever_inteiro(alvo, asset.read_bytes())
    return "fabrica_nova", copia


def o_freestyle_de_fabrica_nasce_ligado(dest_dir: Path | None = None) -> Path | None:
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _FREESTYLE_DE_FABRICA_NASCE_LIGADO_MARKER
    asset = _seed_source_file(ARQUIVO_DO_PADRAO)
    if asset is None:
        return None
    impressao = _impressao_do_asset(asset)
    if _a_marca_ja_levou(marker, impressao):
        return None
    alvo = directory / ARQUIVO_DO_PADRAO
    copia: Path | None = None
    desfecho = "sem_freestyle"
    with FileLock(str(_lock_path(marker))):
        if _a_marca_ja_levou(marker, impressao):
            return None
        anterior = _a_fabrica_que_a_marca_guarda(marker)
        if alvo.is_file():
            with FileLock(str(_lock_path(alvo))):
                desfecho, copia = _levar_a_fabrica_nova(alvo, asset, directory, anterior)
        if desfecho != "sem_copia":
            with contextlib.suppress(Exception):
                escrever_inteiro(marker, f"{impressao}\n")
    logger.info(
        "freestyle_de_fabrica_nasce_ligado",
        desfecho=desfecho,
        copia=str(copia) if copia is not None else None,
    )
    return copia


_COOP_LOCAL_MATCH_MIGRATION_MARKER = ".coop_local_match_migrated"


def _relatar_migracao_aposentada(migracao: str, arquivo: str) -> None:
    logger.info(
        "migracao_aposentada_sem_asset",
        migracao=migracao,
        arquivo=arquivo,
        motivo="o preset de fábrica foi podado em 26/08/2026",
        efeito="o perfil local fica como está — nada é reescrito",
    )


def _slugs_ocupados(todos: Iterable[Any] | None) -> set[str]:
    perfis = load_all_profiles() if todos is None else todos
    return {slugify(x.name) for x in perfis} | {p.stem for p in profiles_dir().glob("*.json")}


def nome_ocupado(base: str, todos: Iterable[Any] | None = None) -> bool:
    return slugify(base) in _slugs_ocupados(todos)


def nome_livre(base: str, todos: Iterable[Any] | None = None) -> str:
    usados = _slugs_ocupados(todos)
    if slugify(base) not in usados:
        return base
    n = 2
    while slugify(f"{base} {n}") in usados:
        n += 1
    return f"{base} {n}"


_GEMEO_DE_ARQUIVO = re.compile(r"-\d+$")


def os_gemeos_ganham_nome_proprio(dest_dir: Path | None = None) -> list[str]:
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    novos: list[str] = []
    for path in sorted(directory.glob("*.json")):
        if not _GEMEO_DE_ARQUIVO.search(path.stem):
            continue
        try:
            dados = json.loads(path.read_text(encoding="utf-8"))
            perfil = perfil_do_cru(dados)
            slug = slugify(perfil.name)
        except (OSError, ValueError) as erro:
            logger.warning("gemeo_ilegivel", arquivo=path.name, err=str(erro))
            continue
        if slug == path.stem:
            continue
        todos = _ler_todos_os_perfis(copiar=False)
        if not (directory / f"{slug}.json").is_file() and sum(
                slugify(x.name) == slug for x in todos) < 2:
            continue
        nome = nome_livre(perfil.name, todos)
        novo = directory / f"{slugify(nome)}.json"
        try:
            with FileLock(str(_lock_path(novo))):
                escrever_inteiro(novo, json.dumps({**dados, "name": nome}, ensure_ascii=False,
                                                  indent=2) + "\n")
            trava = _lock_path(path)
            with FileLock(str(trava)):
                path.unlink(missing_ok=True)
            trava.unlink(missing_ok=True)
        except OSError as erro:
            logger.warning("gemeo_sem_nome_proprio", arquivo=path.name, err=str(erro))
            continue
        logger.info("gemeo_ganha_nome_proprio", era=perfil.name, nome=nome, arquivo=path.name)
        novos.append(nome)
    return novos


def migrate_coop_local_match(dest_dir: Path | None = None) -> list[str]:
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _COOP_LOCAL_MATCH_MIGRATION_MARKER
    if marker.exists():
        return []
    migrated: list[str] = []
    with FileLock(str(_lock_path(marker))):
        if marker.exists():
            return []
        path = directory / "coop_local.json"
        asset = _seed_source_file("coop_local.json")
        if path.is_file() and asset is None:
            _relatar_migracao_aposentada("coop_local_match", "coop_local.json")
        if path.is_file() and asset is not None:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                asset_data = json.loads(asset.read_text(encoding="utf-8"))
            except Exception:
                data = asset_data = None
            if data is not None and _coop_local_intocado(data):
                data["match"] = asset_data.get("match", data.get("match"))
                data["priority"] = asset_data.get("priority", data.get("priority"))
                with contextlib.suppress(Exception):
                    escrever_inteiro(
                        path, json.dumps(data, ensure_ascii=False, indent=2) + "\n"
                    )
                    migrated.append("coop_local.json")
        with contextlib.suppress(Exception):
            escrever_inteiro(marker, "done\n")
    if migrated:
        logger.info("coop_local_match_migrated", files=migrated)
    return migrated


def _coop_local_intocado(data: dict[str, object]) -> bool:
    match = data.get("match")
    if not isinstance(match, dict) or match.get("type") != "criteria":
        return False
    if (
        match.get("window_class")
        or match.get("window_title_regex")
        or match.get("process_name")
    ):
        return False
    mode = data.get("mode")
    return isinstance(mode, dict) and mode.get("kind") == "gamepad"


_MODO_JOGO_MIGRATION_MARKER = ".modo_jogo_nos_presets_migrated"

_PRESETS_DE_JOGO = ("fps", "aventura", "acao", "corrida", "esportes")

_COOP_LOCAL_APOSENTADO = "coop_local"


def migrate_modo_jogo_nos_presets(dest_dir: Path | None = None) -> list[str]:
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _MODO_JOGO_MIGRATION_MARKER
    if marker.exists():
        return []
    migrated: list[str] = []
    with FileLock(str(_lock_path(marker))):
        if marker.exists():
            return []
        for nome in (*_PRESETS_DE_JOGO, _COOP_LOCAL_APOSENTADO):
            arquivo = f"{nome}.json"
            path = directory / arquivo
            asset = _seed_source_file(arquivo)
            if path.is_file() and asset is None:
                _relatar_migracao_aposentada("modo_jogo_nos_presets", arquivo)
            if not path.is_file() or asset is None:
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                asset_data = json.loads(asset.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(data, dict) or not isinstance(asset_data, dict):
                continue
            mudou = False
            if nome in _PRESETS_DE_JOGO and data.get("mode") in (None, {}):
                modo_asset = asset_data.get("mode")
                if isinstance(modo_asset, dict):
                    data["mode"] = modo_asset
                    mudou = True
            if nome == _COOP_LOCAL_APOSENTADO and data.get("priority") == 45:
                data["priority"] = asset_data.get("priority", 75)
                mudou = True
            if mudou:
                with contextlib.suppress(Exception):
                    escrever_inteiro(
                        path, json.dumps(data, ensure_ascii=False, indent=2) + "\n"
                    )
                    migrated.append(arquivo)
        with contextlib.suppress(Exception):
            escrever_inteiro(marker, "done\n")
    if migrated:
        logger.info("modo_jogo_nos_presets_migrated", files=migrated)
    return migrated


@dataclass(frozen=True)
class ResultadoDosEstilos:
    movidos: tuple[str, ...] = ()
    do_usuario: tuple[str, ...] = ()
    sem_fabrica: tuple[str, ...] = ()
    ocupados: tuple[str, ...] = ()


def _e_o_estilo_de_fabrica(local: Path, fabrica: Path) -> bool:
    try:
        if local.read_bytes() == fabrica.read_bytes():
            return True
        return bool(
            json.loads(local.read_text(encoding="utf-8"))
            == json.loads(fabrica.read_text(encoding="utf-8"))
        )
    except Exception:
        return False


def migrar_generos_para_estilos_de_jogo(
    dest_dir: Path | None = None,
) -> ResultadoDosEstilos:
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _ESTILOS_MIGRATION_MARKER
    if marker.exists():
        return ResultadoDosEstilos()
    movidos: list[str] = []
    do_usuario: list[str] = []
    sem_fabrica: list[str] = []
    ocupados: list[str] = []
    with FileLock(str(_lock_path(marker))):
        if marker.exists():
            return ResultadoDosEstilos()
        destino = directory / ESTILOS_DE_JOGO_DIR_NAME
        for arquivo in ARQUIVOS_DOS_ESTILOS_DE_JOGO:
            local = directory / arquivo
            if not local.is_file():
                continue
            fabrica = _seed_source_file(arquivo)
            if fabrica is None:
                sem_fabrica.append(arquivo)
                _relatar_migracao_aposentada("generos_viram_estilo_de_jogo", arquivo)
                continue
            if not _e_o_estilo_de_fabrica(local, fabrica):
                do_usuario.append(arquivo)
                continue
            alvo = destino / arquivo
            if alvo.exists():
                ocupados.append(arquivo)
                continue
            try:
                destino.mkdir(parents=True, exist_ok=True)
                os.replace(local, alvo)
            except OSError as exc:
                logger.warning(
                    "genero_nao_virou_estilo",
                    arquivo=arquivo,
                    err=str(exc),
                    err_type=type(exc).__name__,
                )
                continue
            movidos.append(arquivo)
        with contextlib.suppress(Exception):
            escrever_inteiro(marker, "done\n")
    resultado = ResultadoDosEstilos(
        movidos=tuple(movidos),
        do_usuario=tuple(do_usuario),
        sem_fabrica=tuple(sem_fabrica),
        ocupados=tuple(ocupados),
    )
    with contextlib.suppress(Exception):
        logger.info(
            "generos_viraram_estilo_de_jogo",
            movidos=list(movidos),
            editados_pelo_usuario=list(do_usuario),
            sem_asset_de_fabrica=list(sem_fabrica),
            destino_ocupado=list(ocupados),
            destino=ESTILOS_DE_JOGO_DIR_NAME,
            efeito="saíram da lista de perfis; nenhum arquivo foi apagado",
        )
    return resultado


CHAVES_DO_PERFIL_DE_JOGO: tuple[str, ...] = ("name", "match", "priority")

CHAVES_DAS_DATAS: tuple[str, ...] = ("criado_em", "modificado_em")

ORIGENS_SEM_GESTO: frozenset[str] = frozenset({"lancador_agnostico", "migracao-do-computador"})

_JOGOS_ENXUTOS_MARKER = ".perfis_de_jogo_so_nome_e_id"


def _classes_de_jogo_do_match(dados: dict[str, object]) -> list[str] | None:
    match = dados.get("match")
    if not isinstance(match, dict) or match.get("type") != "criteria":
        return None
    if match.get("window_title_regex") or match.get("process_name"):
        return None
    classes = match.get("window_class")
    if not isinstance(classes, list) or len(classes) != 1:
        return None
    if steam_appid_from_wm_class(classes[0]) is None:
        return None
    return [str(classes[0])]


def _e_perfil_de_jogo_intocado(
    dados: dict[str, object], classes: list[str] | None = None
) -> bool:
    classes = classes or _classes_de_jogo_do_match(dados)
    if classes is None:
        return False
    nome = dados.get("name")
    if not isinstance(nome, str) or not nome:
        return False
    molde = _payload_do_perfil(
        Profile(
            name=nome,
            match=MatchCriteria(window_class=classes),
            priority=PRIORIDADE_DO_PERFIL_DE_JOGO,
        )
    )
    resto_do_disco = {
        k: v for k, v in dados.items()
        if k not in CHAVES_DO_PERFIL_DE_JOGO and k not in CHAVES_DAS_DATAS
    }
    resto_do_molde = {
        k: v for k, v in molde.items() if k not in CHAVES_DO_PERFIL_DE_JOGO
    }
    return resto_do_disco == resto_do_molde


def e_perfil_de_jogo_automatico(profile: Profile) -> bool:
    return _e_perfil_de_jogo_intocado(_payload_do_perfil(profile))


def enxugar_perfis_de_jogo(dest_dir: Path | None = None) -> list[str]:
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _JOGOS_ENXUTOS_MARKER
    if marker.exists():
        return []
    enxutos: list[str] = []
    with _anota_o_semeio(directory), FileLock(str(_lock_path(marker))):
        if marker.exists():
            return []
        for path in sorted(directory.glob("*.json")):
            dados = _dados_crus_do_perfil(path)
            if dados is None or not _e_perfil_de_jogo_intocado(dados):
                continue
            payload = {
                k: dados[k] for k in (*CHAVES_DO_PERFIL_DE_JOGO, *CHAVES_DAS_DATAS) if k in dados
            }
            try:
                _atomic_write_json(path, payload)
            except OSError as exc:
                logger.warning(
                    "perfil_de_jogo_nao_enxugou",
                    arquivo=path.name,
                    err=str(exc),
                    err_type=type(exc).__name__,
                )
                continue
            enxutos.append(path.name)
        with contextlib.suppress(Exception):
            escrever_inteiro(marker, "done\n")
    if enxutos:
        logger.info(
            "perfis_de_jogo_so_nome_e_id",
            arquivos=enxutos,
            efeito="o resto era cópia do default do esquema — nada mudou de valor",
        )
    return enxutos


_MUDO_FOI_PARA_O_CONTROLE_MARKER = ".mudo_do_microfone_foi_para_o_controle"


def _mudos_do_perfil(dados: dict[str, object], conhecidos: set[str]) -> dict[str, bool]:
    from hefesto_dualsense4unix.utils.maquina import chave_do_controle

    mudos: dict[str, bool] = {}
    controles = dados.get("controllers")
    if isinstance(controles, dict):
        for chave, cfg in controles.items():
            mic = cfg.get("mic") if isinstance(cfg, dict) else None
            valor = mic.get("muted") if isinstance(mic, dict) else None
            dono = chave_do_controle(chave)
            if isinstance(valor, bool) and dono is not None:
                mudos[dono] = valor
    mic_global = dados.get("mic")
    valor_global = mic_global.get("muted") if isinstance(mic_global, dict) else None
    if isinstance(valor_global, bool):
        for chave in sorted(conhecidos):
            mudos.setdefault(chave, valor_global)
    return mudos


def _e_copia_de_fabrica(path: Path, dados: dict[str, object]) -> bool:
    asset = _seed_source_file(path.name)
    if asset is None:
        return False
    try:
        return bool(dados == json.loads(asset.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def _sem_o_mudo_do_microfone(dados: dict[str, object]) -> dict[str, object]:
    novo: dict[str, object] = json.loads(json.dumps(dados))
    mic = novo.get("mic")
    if isinstance(mic, dict):
        mic.pop("muted", None)
    controles = novo.get("controllers")
    if isinstance(controles, dict):
        for chave in list(controles):
            cfg = controles[chave]
            if not isinstance(cfg, dict):
                continue
            dele = cfg.get("mic")
            if isinstance(dele, dict) and "muted" in dele:
                dele.pop("muted")
                if not dele:
                    cfg.pop("mic")
                if not cfg:
                    controles.pop(chave)
        if not controles:
            novo.pop("controllers")
    return novo


def o_mudo_do_microfone_vai_para_o_controle(
    dest_dir: Path | None = None, *, ativo: str | None = None
) -> dict[str, bool] | None:
    from hefesto_dualsense4unix.utils import maquina as _maquina

    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _MUDO_FOI_PARA_O_CONTROLE_MARKER
    if marker.exists():
        return None
    with _anota_o_semeio(directory), FileLock(str(_lock_path(marker))):
        if marker.exists():
            return None
        if ativo is None:
            from hefesto_dualsense4unix.utils.session import resolve_boot_profile

            ativo = resolve_boot_profile()
        declarado = _maquina.carregar_maquina()
        dados_do_ativo: dict[str, object] | None = None
        if ativo:
            caminho = arquivo_do_perfil(ativo, directory)
            dados_do_ativo = _dados_crus_do_perfil(caminho) if caminho else None
            if caminho and dados_do_ativo and _e_copia_de_fabrica(caminho, dados_do_ativo):
                dados_do_ativo = None
        conhecidos = set(declarado.controles or {})
        for path in sorted(directory.glob("*.json")):
            pecas = (_dados_crus_do_perfil(path) or {}).get("controllers")
            if isinstance(pecas, dict):
                conhecidos |= {
                    c for c in (_maquina.chave_do_controle(k) for k in pecas)
                    if c is not None
                }
        mudos = _mudos_do_perfil(dados_do_ativo or {}, conhecidos)
        levados: dict[str, bool] = {}
        for chave, mudo in sorted(mudos.items()):
            if _maquina.mudo_do_microfone(chave, declarado) is not None:
                continue
            if not _maquina.gravar_o_mudo_do_microfone(chave, mudo):
                logger.warning("mic_mudo_nao_foi_para_o_controle", uniq=chave)
                return None
            levados[chave] = mudo
        tirados: list[str] = []
        for path in sorted(directory.glob("*.json")):
            dados = _dados_crus_do_perfil(path)
            if dados is None or _e_copia_de_fabrica(path, dados):
                continue
            novo = _sem_o_mudo_do_microfone(dados)
            if novo == dados:
                continue
            try:
                Profile.model_validate(novo)
                bruto = path.read_bytes()
                _arquivar_versao(path.stem, bruto, raiz=directory)
                _atomic_write_json(path, novo)
            except (ValidationError, OSError, ValueError) as exc:
                logger.warning(
                    "mic_mudo_nao_saiu_do_perfil", arquivo=path.name, err=str(exc)[:200]
                )
                continue
            tirados.append(path.name)
        with contextlib.suppress(Exception):
            escrever_inteiro(marker, "done\n")
    logger.info(
        "mic_mudo_saiu_dos_perfis",
        perfil_ativo=ativo,
        levados_ao_controle=levados,
        perfis=tirados,
        nota="o mudo do microfone é do controle (O-MUDO-E-DO-CONTROLE-01); "
             "a versão de antes de cada perfil está no .historico",
    )
    return levados


_COMANDOS_FORAM_PARA_O_COMPUTADOR_MARKER = ".comandos_dos_eventos_foram_para_o_computador"


def _o_comando_que_vai(path: Path, dados: dict[str, object]) -> tuple[str, str] | None:
    from hefesto_dualsense4unix.utils.maquina import chave_do_comando

    nome, comando = dados.get("name"), dados.get(CHAVE_DO_COMANDO_NO_ARQUIVO)
    if not (isinstance(nome, str) and isinstance(comando, str) and comando.strip()):
        return None
    if chave_do_comando(nome) != path.stem:
        return None
    return nome, comando


def migrar_os_comandos_dos_eventos(dest_dir: Path | None = None) -> dict[str, str] | None:
    from hefesto_dualsense4unix.utils import maquina as _maquina

    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _COMANDOS_FORAM_PARA_O_COMPUTADOR_MARKER
    if marker.exists():
        return None
    with _anota_o_semeio(directory), FileLock(str(_lock_path(marker))):
        if marker.exists():
            return None
        declarado = _maquina.carregar_maquina()
        com_o_campo: list[tuple[Path, dict[str, object]]] = []
        for path in sorted(directory.glob("*.json")):
            dados = _dados_crus_do_perfil(path)
            if dados is not None and CHAVE_DO_COMANDO_NO_ARQUIVO in dados:
                com_o_campo.append((path, dados))
        levados = {
            nome: comando
            for nome, comando in filter(None, (_o_comando_que_vai(p, d) for p, d in com_o_campo))
            if not _maquina.comando_do_evento(nome, declarado)
        }
        if levados and not _maquina.gravar_os_comandos_dos_eventos(levados):
            logger.warning("comandos_dos_eventos_nao_foram_ao_computador", perfis=sorted(levados))
            return None
        regravados: list[str] = []
        for path, dados in com_o_campo:
            sem = {k: v for k, v in dados.items() if k != CHAVE_DO_COMANDO_NO_ARQUIVO}
            try:
                _arquivar_versao(path.stem, path.read_bytes(), raiz=directory)
                _atomic_write_json(path, sem)
            except (OSError, ValueError) as exc:
                logger.warning("comando_do_evento_nao_saiu_do_perfil", arquivo=path.name,
                               err=str(exc)[:200])
                continue
            regravados.append(path.name)
        try:
            escrever_inteiro(marker, "done\n")
        except OSError as exc:
            logger.warning("comandos_dos_eventos_marca_nao_gravou", err=str(exc)[:200])
    logger.info("comandos_dos_eventos_foram_ao_computador", levados=len(levados),
                perfis=sorted(levados), regravados=regravados)
    return levados


def o_carimbo_da_escolha_ganha_o_nome_novo(dest_dir: Path | None = None) -> list[str]:
    from hefesto_dualsense4unix.utils.nomes_gravados import (
        CARIMBO_DA_ESCOLHA,
        CARIMBO_DA_ESCOLHA_ANTIGO,
    )

    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    trocados: list[str] = []
    for path in sorted(directory.glob("*.json")):
        dados = _dados_crus_do_perfil(path) or {}
        ponte = dados.get("ponte")
        if not isinstance(ponte, dict) or ponte.get("confirmada_por") != CARIMBO_DA_ESCOLHA_ANTIGO:
            continue
        novo = {**dados, "ponte": {**ponte, "confirmada_por": CARIMBO_DA_ESCOLHA}}
        try:
            Profile.model_validate(novo)
            _regravar_anotado(path, novo)
        except (ValidationError, OSError, ValueError) as exc:
            logger.warning(
                "carimbo_da_escolha_nao_mudou_de_nome", arquivo=path.name, err=str(exc)[:200]
            )
            continue
        trocados.append(path.name)
    if trocados:
        logger.info("carimbo_da_escolha_mudou_de_nome", perfis=trocados)
    return trocados


def a_mira_antiga_vai_aos_dois_eixos(dest_dir: Path | None = None) -> list[str]:
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    regravados: list[str] = []
    for path in sorted(directory.glob("*.json")):
        with _anota_o_perfil(path), FileLock(str(_lock_path(path))):
            dados = _dados_crus_do_perfil(path)
            if dados is None:
                continue
            novo = {**dados, "movimento": mira_antiga_na_forma_nova(dados.get("movimento"))}
            if "movimento" not in dados:
                novo.pop("movimento")
            pecas = dados.get("controllers")
            if isinstance(pecas, dict):
                novo["controllers"] = {
                    chave: ({**peca, "movimento": mira_antiga_na_forma_nova(peca["movimento"])}
                            if isinstance(peca, dict) and "movimento" in peca else peca)
                    for chave, peca in pecas.items()
                }
            if novo == dados:
                continue
            try:
                Profile.model_validate(novo)
                _arquivar_versao(path.stem, path.read_bytes(), raiz=directory)
                _atomic_write_json(path, novo)
            except (ValidationError, OSError, ValueError) as exc:
                logger.warning("mira_antiga_nao_foi_aos_dois_eixos", arquivo=path.name,
                               err=str(exc)[:200])
                continue
        regravados.append(path.name)
    if regravados:
        logger.info("mira_antiga_foi_aos_dois_eixos", perfis=regravados)
    return regravados


def o_estilo_que_saiu_vira_sem_estilo(dest_dir: Path | None = None) -> list[str]:
    from hefesto_dualsense4unix.profiles.schema import perfil_sem_o_estilo_que_saiu

    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    migrados: list[str] = []
    for path in sorted(directory.glob("*.json")):
        with _anota_o_perfil(path), FileLock(str(_lock_path(path))):
            dados = _dados_crus_do_perfil(path)
            if dados is None or (novo := perfil_sem_o_estilo_que_saiu(dados)) is dados:
                continue
            try:
                Profile.model_validate(novo)
                _arquivar_versao(path.stem, path.read_bytes(), raiz=directory)
                _atomic_write_json(path, novo)
            except (ValidationError, OSError, ValueError) as exc:
                logger.warning("estilo_que_saiu_nao_migrou", arquivo=path.name, err=str(exc)[:200])
                continue
        migrados.append(path.name)
    if migrados:
        logger.info("estilo_que_saiu_virou_sem_estilo", perfis=migrados)
    return migrados


def todo_perfil_no_formato_da_aba_jogar(dest_dir: Path | None = None) -> list[str]:
    from hefesto_dualsense4unix.profiles.manager import perfil_no_formato_da_aba_jogar

    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    convertidos: list[str] = []
    for path in sorted(directory.glob("*.json")):
        with _anota_o_perfil(path), FileLock(str(_lock_path(path))):
            dados = _dados_crus_do_perfil(path)
            if dados is None:
                continue
            try:
                novo = perfil_no_formato_da_aba_jogar(dados)
                if novo is dados or novo == dados:
                    continue
                Profile.model_validate(novo)
                _arquivar_versao(path.stem, path.read_bytes(), raiz=directory)
                _atomic_write_json(path, novo)
            except (ValidationError, OSError, ValueError) as exc:
                logger.warning(
                    "perfil_nao_foi_ao_formato_da_aba_jogar",
                    arquivo=path.name, err=str(exc)[:200],
                )
                continue
        convertidos.append(path.name)
    if convertidos:
        logger.info("perfis_no_formato_da_aba_jogar", perfis=convertidos)
    return convertidos


def _o_freestyle_renasce_se_faltar() -> None:
    alvo = profiles_dir() / ARQUIVO_DO_PADRAO
    if not alvo.is_file():
        _prometer_o_freestyle(alvo)
        gravar_sem_parar_o_laco("freestyle-que-falta", _semear_o_freestyle)


_FREESTYLE_PROMETIDO: dict[str, dict[str, Any]] = {}


def _prometer_o_freestyle(alvo: Path) -> None:
    fabrica = _seed_source_file(ARQUIVO_DO_PADRAO, _DEFAULT_SEED_SOURCE_DIRS)
    if fabrica is None or _o_slot_do_usuario_tem_nome_antigo(alvo.parent):
        return
    with contextlib.suppress(OSError, ValueError):
        _FREESTYLE_PROMETIDO[str(alvo)] = json.loads(fabrica.read_text(encoding="utf-8"))


def _semear_o_freestyle() -> None:
    prometidos = dict(_FREESTYLE_PROMETIDO)
    try:
        seed_default_presets()
    except Exception as exc:
        logger.warning("freestyle_nao_renasceu", err=str(exc), err_type=type(exc).__name__)
    finally:
        for chave, cru in prometidos.items():
            if _FREESTYLE_PROMETIDO.get(chave) is cru:
                _FREESTYLE_PROMETIDO.pop(chave, None)


def _maybe_seed_presets() -> None:
    global _seed_attempted
    if os.environ.get(SEED_SKIP_ENV_VAR) == "1":
        return
    if _seed_attempted:
        _o_freestyle_renasce_se_faltar()
        return
    _seed_attempted = True
    try:
        migrar_os_comandos_dos_eventos()
        with contextlib.suppress(Exception):
            migrate_default_profile_name()
        with contextlib.suppress(Exception):
            o_personalizado_vira_freestyle()
        with contextlib.suppress(Exception):
            o_freestyle_de_fabrica_nasce_ligado()
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.utils.session import migrar_a_escolha_do_usuario

            migrar_a_escolha_do_usuario()
        seed_default_presets()
        os_gemeos_ganham_nome_proprio()
        with contextlib.suppress(Exception):
            migrate_coop_local_match()
        with contextlib.suppress(Exception):
            migrate_modo_jogo_nos_presets()
        with contextlib.suppress(Exception):
            migrar_generos_para_estilos_de_jogo()
        with contextlib.suppress(Exception):
            enxugar_perfis_de_jogo()
        with contextlib.suppress(Exception):
            o_mudo_do_microfone_vai_para_o_controle()
        o_carimbo_da_escolha_ganha_o_nome_novo()
        a_mira_antiga_vai_aos_dois_eixos()
        todo_perfil_no_formato_da_aba_jogar()
        o_estilo_que_saiu_vira_sem_estilo()
    except Exception as exc:
        logger.warning(
            "presets_seed_failed",
            err=str(exc),
            err_type=type(exc).__name__,
        )


MARCA_DE_SEMEADURA_DE_JOGOS = ".perfis_de_jogo_semeados"

PREFIXO_DA_CHAVE_DE_JANELA = "janela:"

PREFIXO_DO_JOGO_DE_LANCADOR = "jogo:"

PRIORIDADE_DO_PERFIL_DE_JOGO = 80

INTERVALO_MINIMO_DA_VARREDURA_S = 300.0

REDE_DA_SEMEADURA_S = 6 * 3600.0

SOSSEGO_DA_BIBLIOTECA_S = 10.0

DesfechoDaSemeadura = Literal[
    "criado",
    "ja_tinha_perfil",
    "ja_semeado",
    "reapontado",
    "nome_ocupado",
    "casa_com_a_loja",
    "sem_slug",
    "sem_endereco",
]

_DESFECHOS_QUE_MARCAM: frozenset[str] = frozenset({"criado", "ja_tinha_perfil", "reapontado"})


@dataclass(frozen=True)
class PerfilSemeado:
    appid: str
    jogo: str
    desfecho: DesfechoDaSemeadura
    arquivo: str = ""
    chave: str = ""
    chave_de_jogo: str = ""

    @property
    def identidade(self) -> str:
        return _identidade(self.appid, self.chave, self.chave_de_jogo)


@dataclass(frozen=True)
class ResultadoDaSemeadura:
    linhas: tuple[PerfilSemeado, ...] = ()
    criados: tuple[str, ...] = ()
    avisos_da_loja: tuple[tuple[str, str, tuple[str, ...]], ...] = ()

_ultima_varredura_de_jogos: float | None = None
_assinatura_da_biblioteca_vista: tuple[object, ...] | None = None
_mudanca_pendente: tuple[tuple[object, ...], float] | None = None


def _caminho_da_marca(directory: Path) -> Path:
    return directory / MARCA_DE_SEMEADURA_DE_JOGOS


def _identidade(appid: str, chave: str, jogo: str = "") -> str:
    if appid.strip():
        return appid.strip()
    da_steam = steam_appid_from_wm_class(chave)
    if da_steam is not None:
        return str(da_steam)
    if jogo.startswith(PREFIXO_DO_JOGO_DE_LANCADOR) and _chave_de_jogo_valida(jogo):
        return jogo
    if chave.strip():
        return f"{PREFIXO_DA_CHAVE_DE_JANELA}{chave.strip().casefold()}"
    return ""


def _chave_de_jogo_valida(chave: str) -> bool:
    from hefesto_dualsense4unix.mods.manifesto import CHAVE_DE_JOGO

    return CHAVE_DE_JOGO.match(chave) is not None


def _identidade_valida(identidade: str) -> bool:
    if identidade.isdigit():
        return True
    if identidade.startswith(PREFIXO_DO_JOGO_DE_LANCADOR):
        return _chave_de_jogo_valida(identidade)
    return (
        identidade.startswith(PREFIXO_DA_CHAVE_DE_JANELA)
        and len(identidade) > len(PREFIXO_DA_CHAVE_DE_JANELA)
    )


def _linhas_da_marca(marca: Path) -> list[tuple[str, str]]:
    return _linhas_da_marca_do_texto(_texto_da_marca(marca))


def _texto_da_marca(marca: Path) -> str:
    try:
        return marca.read_text(encoding="utf-8")
    except OSError:
        return ""


def _linhas_da_marca_do_texto(bruto: str) -> list[tuple[str, str]]:
    lidas: list[tuple[str, str]] = []
    for linha in bruto.splitlines():
        identidade, _, arquivo = linha.strip().partition("\t")
        if not _identidade_valida(identidade):
            continue
        if identidade.startswith(PREFIXO_DA_CHAVE_DE_JANELA):
            identidade = _identidade("", identidade[len(PREFIXO_DA_CHAVE_DE_JANELA) :])
        lidas.append((identidade, arquivo.strip()))
    return lidas


def classes_de_jogo_da_marca(dest_dir: Path | None = None) -> list[str]:
    directory = dest_dir if dest_dir is not None else profiles_dir()
    return [
        identidade[len(PREFIXO_DA_CHAVE_DE_JANELA) :]
        for identidade, _ in _linhas_da_marca(_caminho_da_marca(directory))
        if identidade.startswith(PREFIXO_DA_CHAVE_DE_JANELA)
    ]


def perfis_de_jogo_semeados(dest_dir: Path | None = None) -> dict[str, str]:
    directory = dest_dir if dest_dir is not None else profiles_dir()
    return {
        identidade: arquivo
        for identidade, arquivo in _linhas_da_marca(_caminho_da_marca(directory))
        if arquivo
    }


_ARQUIVOS_CRIADOS: tuple[tuple[str, object], frozenset[str]] | None = None


def perfil_criado_pela_semeadura(profile: Profile, dest_dir: Path | None = None) -> bool:
    global _ARQUIVOS_CRIADOS
    pasta = dest_dir if dest_dir is not None else profiles_dir()
    marca = _caminho_da_marca(pasta)
    try:
        ficha = _a_ficha_da_pasta_dos_perfis(str(pasta))
        carimbo = (str(marca), ficha if ficha is not None else marca.stat().st_mtime_ns)
        arquivo = f"{slugify(profile.name)}.json"
    except (OSError, ValueError):
        return False
    if _ARQUIVOS_CRIADOS is None or _ARQUIVOS_CRIADOS[0] != carimbo:
        _ARQUIVOS_CRIADOS = (carimbo, frozenset(
            arquivo for _, arquivo in _linhas_da_marca(marca) if arquivo))
    return arquivo in _ARQUIVOS_CRIADOS[1]


def _dados_crus_do_perfil(path: Path) -> dict[str, object] | None:
    try:
        dados = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return dados if isinstance(dados, dict) else None


def _classes_do_match(dados: dict[str, object]) -> list[str]:
    match = dados.get("match")
    if not isinstance(match, dict):
        return []
    classes = match.get("window_class")
    if not isinstance(classes, list):
        return []
    return [c for c in classes if isinstance(c, str)]


def _donos_dos_jogos(directory: Path, jogos: Sequence[JogoLocal] = ()) -> dict[str, str]:
    donos: dict[str, str] = {}
    contidos: dict[str, str] = {}
    por_regra: dict[tuple[frozenset[str], str], str] = {}
    for jogo in jogos:
        forma = forma_da_regra(jogo) if not jogo.appid.strip() else None
        identidade = _identidade(jogo.appid, jogo.chave, jogo.jogo)
        if forma is not None and identidade.startswith(PREFIXO_DO_JOGO_DE_LANCADOR):
            por_regra.setdefault(_forma_comparavel(*forma), identidade)
    for path in sorted(directory.glob("*.json")):
        dados = _dados_crus_do_perfil(path)
        if dados is None:
            continue
        forma_do_perfil = _forma_do_match(dados.get("match"))
        if forma_do_perfil is not None and forma_do_perfil in por_regra:
            donos.setdefault(por_regra[forma_do_perfil], path.name)
        elif forma_do_perfil is not None:
            for da_regra, do_jogo in por_regra.items():
                if _a_regra_cabe_no_perfil(da_regra, forma_do_perfil):
                    contidos.setdefault(do_jogo, path.name)
        if forma_do_perfil is not None and forma_do_perfil[1]:
            continue
        for classe in _classes_do_match(dados):
            identidade = _identidade("", classe)
            if identidade:
                donos.setdefault(identidade, path.name)
    for do_jogo, arquivo in contidos.items():
        donos.setdefault(do_jogo, arquivo)
    return donos


def perfis_que_casam_com_o_cliente_steam(
    dest_dir: Path | None = None,
) -> list[tuple[str, str, tuple[str, ...]]]:
    directory = dest_dir if dest_dir is not None else profiles_dir()
    achados: list[tuple[str, str, tuple[str, ...]]] = []
    try:
        arquivos = sorted(directory.glob("*.json"))
    except OSError:
        return []
    for path in arquivos:
        dados = _dados_crus_do_perfil(path)
        if dados is None:
            continue
        culpadas = tuple(
            c for c in _classes_do_match(dados) if e_janela_do_cliente_steam(c)
        )
        if not culpadas:
            continue
        nome = dados.get("name")
        achados.append((path.name, nome if isinstance(nome, str) else path.stem, culpadas))
    return achados


def classes_do_perfil_do_jogo(appid: str) -> list[str]:
    return [f"steam_app_{appid}"]


def classes_do_perfil_do_jogo_de_lancador(chave: str) -> list[str]:
    return [chave.strip()]


def titulo_que_casa(titulo: str) -> str:
    return rf"(?<!\w){re.escape(titulo.strip())}(?!\w)"


def forma_da_regra(jogo: JogoLocal) -> tuple[tuple[str, ...], str] | None:
    if jogo.appid.strip():
        return tuple(classes_do_perfil_do_jogo(jogo.appid.strip())), ""
    if jogo.chave.strip():
        return tuple(classes_do_perfil_do_jogo_de_lancador(jogo.chave)), ""
    if jogo.titulo.strip() and jogo.janelas:
        return tuple(jogo.janelas), titulo_que_casa(jogo.titulo)
    return None


def regra_do_jogo(jogo: JogoLocal) -> MatchCriteria | None:
    forma = forma_da_regra(jogo)
    if forma is None:
        return None
    janelas, titulo = forma
    return MatchCriteria(window_class=list(janelas), window_title_regex=titulo or None)


def _forma_comparavel(janelas: Iterable[object], titulo: object) -> tuple[frozenset[str], str]:
    return (frozenset(j.strip().casefold() for j in janelas if isinstance(j, str) and j.strip()),
            titulo if isinstance(titulo, str) else "")


def _forma_do_match(match: object) -> tuple[frozenset[str], str] | None:
    janelas: object
    titulo: object
    processos: object
    if isinstance(match, MatchCriteria):
        janelas, titulo = match.window_class, match.window_title_regex
        processos = match.process_name
    elif isinstance(match, dict) and match.get("type") == "criteria":
        janelas, titulo = match.get("window_class"), match.get("window_title_regex")
        processos = match.get("process_name")
    else:
        return None
    if processos or not isinstance(janelas, list):
        return None
    forma = _forma_comparavel(janelas, titulo)
    return forma if forma[0] else None


def _a_regra_cabe_no_perfil(
    do_jogo: tuple[frozenset[str], str], do_perfil: tuple[frozenset[str], str]
) -> bool:
    return bool(do_jogo[0]) and do_jogo[1] == do_perfil[1] and do_jogo[0] <= do_perfil[0]


def jogo_do_perfil(perfil: object, jogos: Iterable[JogoLocal]) -> str:
    alvo = _forma_do_match(getattr(perfil, "match", None))
    if alvo is None:
        return ""
    contido = ""
    for jogo in jogos:
        forma = forma_da_regra(jogo) if jogo.jogo else None
        if forma is None:
            continue
        do_jogo = _forma_comparavel(*forma)
        if do_jogo == alvo:
            return jogo.jogo
        if not contido and _a_regra_cabe_no_perfil(do_jogo, alvo):
            contido = jogo.jogo
    return contido


def _classes_do_perfil(jogo: JogoLocal) -> list[str]:
    if jogo.appid.strip():
        return classes_do_perfil_do_jogo(jogo.appid)
    return classes_do_perfil_do_jogo_de_lancador(jogo.chave)


def _perfil_do_jogo(jogo: JogoLocal) -> Profile:
    return Profile(
        name=jogo.nome,
        match=regra_do_jogo(jogo) or MatchCriteria(window_class=_classes_do_perfil(jogo)),
        priority=PRIORIDADE_DO_PERFIL_DE_JOGO,
        criado_em=_agora_local(),
    )


def _payload_do_perfil_de_jogo(profile: Profile) -> dict[str, object]:
    payload = _payload_do_perfil(profile)
    return {k: payload[k] for k in (*CHAVES_DO_PERFIL_DE_JOGO, *CHAVES_DAS_DATAS) if k in payload}


def _agora_local() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _datas_do_arquivo(bruto: bytes) -> tuple[str | None, str | None]:
    with contextlib.suppress(ValueError, UnicodeDecodeError):
        dados = json.loads(bruto.decode("utf-8"))
        if isinstance(dados, dict):
            criado, mudado = dados.get("criado_em"), dados.get("modificado_em")
            return (criado if isinstance(criado, str) else None,
                    mudado if isinstance(mudado, str) else None)
    return None, None


def _com_as_datas(
    profile: Profile, anterior: bytes | None, origem: str | None, *, enxuto: bool
) -> Profile:
    if anterior is None:
        return profile.model_copy(update={"criado_em": _agora_local(), "modificado_em": None})
    criado, mudado = _datas_do_arquivo(anterior)
    guardado = profile.model_copy(update={"criado_em": criado, "modificado_em": mudado})
    if not gesto_de_agora.get() or origem in ORIGENS_SEM_GESTO:
        return guardado
    payload = _payload_do_perfil_de_jogo(guardado) if enxuto else _payload_do_perfil(guardado)
    if _bytes_do_payload(payload) == anterior:
        return guardado
    return guardado.model_copy(update={"modificado_em": _agora_local()})


def _gravar_sem_pisar(alvo: Path, payload: object) -> bool:
    bruto = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    alvo.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_nome = tempfile.mkstemp(
        prefix=f".{alvo.name}.", suffix=".tmp", dir=str(alvo.parent)
    )
    tmp = Path(tmp_nome)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(bruto)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            os.link(tmp, alvo)
        except FileExistsError:
            return False
        except OSError:  # pragma: no cover
            try:
                fd_excl = os.open(alvo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                return False
            with os.fdopen(fd_excl, "wb") as fh:
                fh.write(bruto)
                fh.flush()
                os.fsync(fh.fileno())
        return True
    finally:
        tmp.unlink(missing_ok=True)


def lancadores_sem_perfil_por_jogo() -> frozenset[str]:
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina

    try:
        escolha = carregar_maquina().perfil_por_jogo
    except Exception as exc:
        logger.warning("perfil_por_jogo_ilegivel", err=str(exc))
        return frozenset()
    return frozenset(chave for chave, ligado in escolha.items() if not ligado)


def _so_os_de_lancador_com_perfil(jogos: Sequence[JogoLocal]) -> list[JogoLocal]:
    desligados = lancadores_sem_perfil_por_jogo()
    if not desligados:
        return list(jogos)
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import lancador_do_jogo

    return [j for j in jogos if lancador_do_jogo(j.fonte, j.appid) not in desligados]


def semear_perfis_dos_jogos(
    dest_dir: Path | None = None,
    home: Path | None = None,
    jogos: Sequence[JogoLocal] | None = None,
) -> ResultadoDaSemeadura:
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    directory.mkdir(parents=True, exist_ok=True)
    fontes = _FontesLidas()
    if jogos is None:
        jogos, fontes = _ler_as_fontes_dos_jogos(home)
        jogos = _so_os_de_lancador_com_perfil(jogos)

    marca = _caminho_da_marca(directory)
    linhas: list[PerfilSemeado] = []
    criados: list[str] = []
    with FileLock(str(_lock_path(marca))):
        antigas = _linhas_da_marca(marca)
        do_produto = {arquivo for _, arquivo in antigas if arquivo}
        _esquecer_os_jogos_que_sairam(marca, fontes)
        ja_processados = {identidade for identidade, _ in _linhas_da_marca(marca)}
        novas = _linhas_herdadas_da_janela(jogos, dict(antigas), ja_processados)
        ja_processados.update(identidade for identidade, _ in novas)
        donos = _donos_dos_jogos(directory, jogos)
        ocupados = {p.name for p in directory.glob("*.json")}
        semeaveis = [j for j in jogos if not j.programa]
        for jogo in sorted(semeaveis, key=lambda j: (j.nome.casefold(), j.appid, j.chave)):
            linha = _semear_um_jogo(jogo, directory, ja_processados, donos, ocupados, fontes)
            linhas.append(linha)
            if linha.desfecho == "criado":
                criados.append(linha.arquivo)
                ocupados.add(linha.arquivo)
                donos[linha.identidade] = linha.arquivo
            if linha.desfecho in _DESFECHOS_QUE_MARCAM:
                criado = linha.desfecho == "criado" or linha.arquivo in do_produto
                novas.append((linha.identidade, linha.arquivo if criado else ""))
        if novas or not marca.exists():
            with marca.open("a", encoding="utf-8") as fh:
                for identidade, arquivo in novas:
                    fh.write(f"{identidade}\t{arquivo}\n")

    _declarar_as_classes_de_jogo(directory, jogos)
    _o_ultimo_jogo_sem_perfil_se_esquece(directory)
    avisos = perfis_que_casam_com_o_cliente_steam(directory)
    _relatar_semeadura(linhas, criados, avisos)
    return ResultadoDaSemeadura(
        linhas=tuple(linhas), criados=tuple(criados), avisos_da_loja=tuple(avisos)
    )


def _linhas_herdadas_da_janela(
    jogos: Sequence[JogoLocal], antigas: Mapping[str, str], ja_processados: set[str]
) -> list[tuple[str, str]]:
    herdadas: dict[str, str] = {}
    for jogo in jogos:
        identidade = _identidade(jogo.appid, jogo.chave, jogo.jogo)
        legado = _identidade("", jogo.chave) if jogo.chave.strip() else ""
        if (identidade.startswith(PREFIXO_DO_JOGO_DE_LANCADOR) and legado in antigas
                and identidade not in ja_processados):
            herdadas.setdefault(identidade, antigas[legado])
    return list(herdadas.items())


@dataclass(frozen=True)
class _FontesLidas:
    presentes: frozenset[str] = frozenset()
    steam_lida: bool = False
    janelas_lidas: bool = False
    lancadores: frozenset[str] = frozenset()
    a_espera: frozenset[str] = frozenset()


def _ler_as_fontes_dos_jogos(home: Path | None) -> tuple[list[JogoLocal], _FontesLidas]:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import extensoes_sem_a_lista
    from hefesto_dualsense4unix.integrations.jogos_locais import (
        appids_instalados_na_steam,
        chave_de_busca,
        jogos_da_biblioteca_steam,
        leitura_das_janelas,
    )

    pastas = None if home is None else [Path(home) / ".local/share/applications"]
    da_steam = jogos_da_biblioteca_steam(home)
    janelas = leitura_das_janelas(home, pastas)
    manifestos = appids_instalados_na_steam(home)
    pela_steam = {j.appid for j in da_steam if chave_de_busca(j.nome) in janelas.lancadores}
    jogos = [*(j for j in da_steam if j.appid not in pela_steam), *janelas.jogos]
    presentes = {_identidade(j.appid, j.chave, j.jogo) for j in jogos if not j.programa}
    return jogos, _FontesLidas(
        frozenset(presentes | (set(manifestos or ()) - pela_steam)) - {""},
        manifestos is not None, janelas.lida,
        janelas.lancadores.union(*(classes_do_perfil_do_jogo(appid) for appid in pela_steam)),
        extensoes_sem_a_lista(),
    )


def _esquecer_os_jogos_que_sairam(marca: Path, fontes: _FontesLidas) -> None:
    from hefesto_dualsense4unix.mods.manifesto import loja_da_chave

    bruto = _texto_da_marca(marca)
    if not bruto:
        return
    ficam: list[str] = []
    esquecidas: list[str] = []
    for linha in bruto.splitlines():
        lidas = _linhas_da_marca_do_texto(linha)
        identidade = lidas[0][0] if lidas else ""
        da_janela = identidade.startswith((PREFIXO_DA_CHAVE_DE_JANELA, PREFIXO_DO_JOGO_DE_LANCADOR))
        lida = fontes.janelas_lidas and (da_janela or fontes.steam_lida)
        lida = lida and loja_da_chave(identidade) not in fontes.a_espera
        if identidade and lida and identidade not in fontes.presentes:
            if not _o_perfil_do_lancador_sai(marca.parent, identidade, lidas[0][1], fontes):
                ficam.append(linha)
                continue
            if identidade not in esquecidas:
                esquecidas.append(identidade)
            continue
        ficam.append(linha)
    if not esquecidas:
        return
    _gravar_a_marca(marca, ficam)
    for identidade in esquecidas:
        if identidade.startswith(PREFIXO_DO_JOGO_DE_LANCADOR):
            logger.info("perfil_de_jogo_esquecido_na_marca", jogo=identidade)
        elif identidade.startswith(PREFIXO_DA_CHAVE_DE_JANELA):
            logger.info(
                "perfil_de_jogo_esquecido_na_marca",
                classe=identidade[len(PREFIXO_DA_CHAVE_DE_JANELA) :],
            )
        else:
            logger.info("perfil_de_jogo_esquecido_na_marca", appid=identidade)


def _o_perfil_do_lancador_sai(
    directory: Path, identidade: str, arquivo: str, fontes: _FontesLidas
) -> bool:
    if identidade.startswith(PREFIXO_DO_JOGO_DE_LANCADOR):
        return True
    classe = identidade.removeprefix(PREFIXO_DA_CHAVE_DE_JANELA)
    if classe == identidade:
        classe = classes_do_perfil_do_jogo(identidade)[0]
    if not arquivo or Path(arquivo).name != arquivo:
        return True
    if classe not in fontes.lancadores and not e_janela_de_lancador(classe):
        return True
    alvo = directory / arquivo
    with _anota_o_perfil(alvo), FileLock(str(_lock_path(alvo))):
        bruto = _bytes_se_existe(alvo)
        dados = _dados_crus_do_perfil(alvo) if bruto is not None else None
        if bruto is None or dados is None or not _so_a_semeadura_escreveu(dados, classe):
            return True
        copia = _arquivar_versao(alvo.stem, bruto, raiz=directory)
        if copia is None:
            return False
        alvo.unlink()
    _lock_path(alvo).unlink(missing_ok=True)
    logger.info("perfil_de_lancador_saiu", arquivo=arquivo, classe=classe, copia=str(copia))
    return True


def _so_a_semeadura_escreveu(dados: dict[str, object], classe: str) -> bool:
    if dados.get("modificado_em") or dados.get("priority") != PRIORIDADE_DO_PERFIL_DE_JOGO:
        return False
    if _forma_do_match(dados.get("match")) != _forma_comparavel([classe], ""):
        return False
    return all(k in CHAVES_DO_PERFIL_DE_JOGO or k in CHAVES_DAS_DATAS for k in dados) or (
        _e_perfil_de_jogo_intocado(dados, [classe])
    )


def _o_ultimo_jogo_sem_perfil_se_esquece(directory: Path) -> None:
    from hefesto_dualsense4unix.utils.session import _ultimo_jogo_cru, esquecer_o_ultimo_jogo

    with contextlib.suppress(Exception):
        nome = _ultimo_jogo_cru()
        if nome and directory == profiles_dir() and arquivo_do_perfil(nome, directory) is None:
            esquecer_o_ultimo_jogo(nome)


def _gravar_a_marca(marca: Path, linhas: Sequence[str]) -> None:
    escrever_inteiro(marca, "".join(f"{linha}\n" for linha in linhas))


def _declarar_as_classes_de_jogo(
    directory: Path, jogos: Sequence[JogoLocal]
) -> None:
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.profiles.schema import registrar_classes_de_jogo

        da_biblioteca = [j.chave for j in jogos if not j.appid.strip() and j.chave]
        registrar_classes_de_jogo(
            [*da_biblioteca, *classes_de_jogo_da_marca(dest_dir=directory)]
        )


def _o_perfil_ganha_a_janela_nova(
    alvo: Path, slug: str, regra: MatchCriteria, fontes: _FontesLidas
) -> bool:
    if not fontes.janelas_lidas or regra.window_title_regex or any(
            e_janela_do_cliente_steam(c) for c in regra.window_class):
        return False
    with _anota_o_perfil(alvo), FileLock(str(_lock_path(alvo))):
        bruto = _bytes_se_existe(alvo)
        dados = _dados_crus_do_perfil(alvo) if bruto is not None else None
        if bruto is None or dados is None:
            return False
        forma, match = _forma_do_match(dados.get("match")), dados.get("match")
        if forma is None or forma[1] or not isinstance(match, dict):
            return False
        antigas = _classes_do_match(dados)
        if any(_identidade("", c) in fontes.presentes for c in antigas):
            return False
        try:
            if slugify(str(dados.get("name") or "")) != slug:
                return False
        except ValueError:
            return False
        if _arquivar_versao(alvo.stem, bruto, raiz=alvo.parent) is None:
            return False
        classes = [*antigas, *regra.window_class]
        try:
            _atomic_write_json(alvo, {**dados, "match": {**match, "window_class": classes}})
        except OSError as exc:
            logger.warning("perfil_de_jogo_nao_reapontou", arquivo=alvo.name, err=str(exc))
            return False
    logger.info("perfil_de_jogo_reapontado", arquivo=alvo.name, antes=antigas,
                janela=list(regra.window_class))
    return True


def _semear_um_jogo(
    jogo: JogoLocal,
    directory: Path,
    ja_processados: set[str],
    donos: dict[str, str],
    ocupados: set[str],
    fontes: _FontesLidas,
) -> PerfilSemeado:
    identidade = _identidade(jogo.appid, jogo.chave, jogo.jogo)
    linha = partial(PerfilSemeado, jogo.appid, jogo.nome, chave=jogo.chave, chave_de_jogo=jogo.jogo)
    regra = regra_do_jogo(jogo)
    if not identidade or regra is None:
        return linha("sem_endereco", "")
    if identidade in ja_processados:
        return linha("ja_semeado", donos.get(identidade, ""))
    dono = donos.get(identidade)
    if dono is not None:
        return linha("ja_tinha_perfil", dono)
    try:
        slug = slugify(jogo.nome)
    except ValueError:
        return linha("sem_slug", "")
    arquivo = f"{slug}.json"
    if arquivo in ocupados:
        mudou = _o_perfil_ganha_a_janela_nova(directory / arquivo, slug, regra, fontes)
        return linha("reapontado" if mudou else "nome_ocupado", arquivo)
    if any(e_janela_do_cliente_steam(c) for c in regra.window_class):
        return linha("casa_com_a_loja", arquivo)
    perfil = _perfil_do_jogo(jogo)
    if not _gravar_sem_pisar(directory / arquivo, _payload_do_perfil_de_jogo(perfil)):
        return linha("nome_ocupado", arquivo)
    return linha("criado", arquivo)


def _relatar_semeadura(
    linhas: Sequence[PerfilSemeado],
    criados: Sequence[str],
    avisos: Sequence[tuple[str, str, tuple[str, ...]]],
) -> None:
    contagem: dict[str, int] = {}
    for linha in linhas:
        contagem[linha.desfecho] = contagem.get(linha.desfecho, 0) + 1
    with contextlib.suppress(Exception):
        logger.info(
            "perfis_de_jogo_semeados",
            jogos=len(linhas),
            criados=list(criados),
            desfechos=contagem,
        )
        for linha in linhas:
            if linha.desfecho in {
                "nome_ocupado",
                "casa_com_a_loja",
                "sem_slug",
                "sem_endereco",
            }:
                logger.warning(
                    "perfil_de_jogo_recusado",
                    appid=linha.appid,
                    endereco=linha.identidade,
                    jogo=linha.jogo,
                    motivo=linha.desfecho,
                    arquivo=linha.arquivo or None,
                )
        for arquivo, nome, classes in avisos:
            logger.warning(
                "perfil_casa_com_a_loja",
                arquivo=arquivo,
                perfil=nome,
                classes=list(classes),
                efeito=(
                    "a janela invisível do steamwebhelper ativa este perfil no "
                    "meio da partida"
                ),
            )


_SEMEAR_EM_FUNDO = [False]

_SEMEADURA_NO_AR = threading.Lock()


def semear_os_jogos_em_fundo(ligado: bool = True) -> None:
    _SEMEAR_EM_FUNDO[0] = ligado


def _talvez_semear_jogos() -> None:
    global _ultima_varredura_de_jogos
    if os.environ.get(SEED_SKIP_ENV_VAR) == "1" or no_fio_do_laco():
        return
    if _ode.armado():
        _semear_pelo_evento()
        return
    agora = time.monotonic()
    if (
        _ultima_varredura_de_jogos is not None
        and agora - _ultima_varredura_de_jogos < INTERVALO_MINIMO_DA_VARREDURA_S
    ):
        return
    if not _SEMEAR_EM_FUNDO[0]:
        _ultima_varredura_de_jogos = agora
        _semear_os_jogos_se_a_biblioteca_mudou()
        return
    if not _SEMEADURA_NO_AR.acquire(blocking=False):
        return
    _ultima_varredura_de_jogos = agora

    def semear() -> None:
        try:
            _semear_os_jogos_se_a_biblioteca_mudou()
        finally:
            _SEMEADURA_NO_AR.release()

    threading.Thread(target=semear, name="hefesto-semeadura", daemon=True).start()


def _semear_pelo_evento() -> None:
    global _ultima_varredura_de_jogos, _mudanca_pendente
    from hefesto_dualsense4unix.profiles import jogo_desinstalado

    if not _SEMEADURA_NO_AR.acquire(blocking=False):
        return
    try:
        agora = time.monotonic()
        rede = (_ultima_varredura_de_jogos is None
                or agora - _ultima_varredura_de_jogos >= REDE_DA_SEMEADURA_S)
        if not rede:
            assinatura = jogo_desinstalado.assinatura_da_semeadura()
            if assinatura == _assinatura_da_biblioteca_vista:
                _mudanca_pendente = None
                return
            if _mudanca_pendente is None or _mudanca_pendente[0] != assinatura:
                _mudanca_pendente = (assinatura, agora)
                return
            if agora - _mudanca_pendente[1] < SOSSEGO_DA_BIBLIOTECA_S:
                return
        elif _ultima_varredura_de_jogos is not None:
            jogo_desinstalado.esquecer_as_assinaturas()
        _ultima_varredura_de_jogos = agora
        _mudanca_pendente = None
        _semear_os_jogos_se_a_biblioteca_mudou()
    finally:
        _SEMEADURA_NO_AR.release()


def prazo_da_semeadura() -> float | None:
    if _mudanca_pendente is None:
        return None
    return _mudanca_pendente[1] + SOSSEGO_DA_BIBLIOTECA_S


def _semear_os_jogos_se_a_biblioteca_mudou() -> None:
    global _assinatura_da_biblioteca_vista
    try:
        from hefesto_dualsense4unix.integrations.censo_dos_lancadores import (
            uma_leitura_das_chaves_de_janela,
        )
        from hefesto_dualsense4unix.profiles.jogo_desinstalado import assinatura_da_semeadura

        assinatura = assinatura_da_semeadura()
        if assinatura == _assinatura_da_biblioteca_vista:
            return
        with uma_leitura_das_chaves_de_janela():
            semear_perfis_dos_jogos()
            reapontar_perfis_com_chave_de_executavel()
        _assinatura_da_biblioteca_vista = assinatura
    except Exception as exc:
        logger.warning(
            "semeadura_de_jogos_falhou",
            err=str(exc),
            err_type=type(exc).__name__,
        )


DesfechoDaPonteDaComunidade = Literal[
    "criada", "aplicada", "recusada", "sem_ponte", "ja_tem_ponte", "ja_tem_perfil"
]


@dataclass(frozen=True)
class PonteDaComunidade:
    appid: str
    desfecho: DesfechoDaPonteDaComunidade
    arquivo: str = ""
    motivo: str = ""
    steam_input: bool = False


def _o_perfil_so_tem_o_que_a_semeadura_escreveu(dados: dict[str, object]) -> bool:
    if _classes_de_jogo_do_match(dados) is None:
        return False
    return all(k in CHAVES_DO_PERFIL_DE_JOGO or k in CHAVES_DAS_DATAS for k in dados) or (
        _e_perfil_de_jogo_intocado(dados)
    )


def _perfis_do_jogo(directory: Path, appid: str) -> list[str]:
    achados: list[str] = []
    for path in sorted(directory.glob("*.json")):
        dados = _dados_crus_do_perfil(path)
        if dados is not None and any(
            _identidade("", classe) == appid for classe in _classes_do_match(dados)
        ):
            achados.append(path.name)
    return achados


def _o_que_barra_no_perfil(
    arquivo: str, appid: str, dados: dict[str, object] | None
) -> PonteDaComunidade | None:
    if dados is None:
        return PonteDaComunidade(appid, "ja_tem_perfil", arquivo, "o arquivo não se lê")
    if dados.get("mode") is not None or dados.get("ponte") is not None:
        return PonteDaComunidade(appid, "ja_tem_ponte", arquivo)
    if not _o_perfil_so_tem_o_que_a_semeadura_escreveu(dados):
        return PonteDaComunidade(appid, "ja_tem_perfil", arquivo)
    return None


def o_que_barra_a_comunidade(appid: str, dest_dir: Path | None = None) -> PonteDaComunidade | None:
    directory = dest_dir if dest_dir is not None else profiles_dir()
    donos = _perfis_do_jogo(directory, appid) if directory.is_dir() else []
    if len(donos) > 1:
        return PonteDaComunidade(appid, "ja_tem_perfil", donos[0], "mais de um perfil casa")
    if not donos:
        return None
    return _o_que_barra_no_perfil(donos[0], appid, _dados_crus_do_perfil(directory / donos[0]))


def _a_ponte_entra_no_perfil_do_jogo(
    arquivo: str, appid: str, directory: Path, trazido: dict[str, object]
) -> PonteDaComunidade | None:
    path = directory / arquivo
    with _anota_o_perfil(path), FileLock(str(_lock_path(path))):
        dados = _dados_crus_do_perfil(path)
        barrado = _o_que_barra_no_perfil(arquivo, appid, dados)
        if barrado is not None or dados is None:
            return barrado
        novo = {**dados, **trazido}
        try:
            Profile.model_validate(novo)
            _arquivar_versao(path.stem, path.read_bytes(), raiz=directory)
            _atomic_write_json(path, novo)
        except (ValidationError, OSError, ValueError) as exc:
            logger.warning("ponte_da_comunidade_nao_entrou", arquivo=arquivo, err=str(exc)[:200])
            return PonteDaComunidade(appid, "ja_tem_perfil", arquivo, "a gravação não saiu")
    return None


def _nome_livre_na_pasta(base: str, directory: Path) -> str:
    usados = {p.stem for p in directory.glob("*.json")}
    candidato, n = base, 2
    try:
        while slugify(candidato) in usados:
            candidato = f"{base} {n}"
            n += 1
    except ValueError as exc:
        logger.warning("ponte_da_comunidade_nome_sem_slug", err=str(exc)[:120])
        return ""
    return candidato


SECOES_DA_COMUNIDADE: tuple[str, ...] = ("triggers", "remapeamento", "movimento")


def _o_que_a_comunidade_traz(dados: dict[str, Any]) -> dict[str, object]:
    perfil = Profile.model_validate(dados)
    payload = _payload_do_perfil(perfil)
    molde = _payload_do_perfil(Profile(name=perfil.name, match=perfil.match))
    trazido = {k: payload[k] for k in SECOES_DA_COMUNIDADE
               if k in payload and payload[k] != molde.get(k)}
    ponte = ponte_da_comunidade(dados)
    if ponte is not None:
        trazido["mode"] = ProfileModeConfig(
            kind=ponte.kind, gamepad_flavor=ponte.gamepad_flavor
        ).model_dump(mode="json")
    return trazido


def _nome_do_jogo_daqui(appid: str, de_fora: str, home: Path | None) -> str:
    from hefesto_dualsense4unix.integrations.steam_launch_options import nome_do_appid

    try:
        return nome_do_appid(appid, home) or de_fora
    except OSError:
        return de_fora


def aplicar_a_ponte_da_comunidade(
    dados: object, dest_dir: Path | None = None, *, home: Path | None = None
) -> PonteDaComunidade:
    frase = recusa_do_perfil_da_comunidade(dados)
    if frase is not None or not isinstance(dados, dict):
        return PonteDaComunidade(_appid_ou_vazio(dados), "recusada", motivo=frase or "")
    appid = appid_do_perfil_da_comunidade(dados) or ""
    trazido = _o_que_a_comunidade_traz(dados)
    if not trazido:
        return PonteDaComunidade(appid, "sem_ponte")
    ponte = ponte_da_comunidade(dados)
    steam_input = ponte is not None and ponte.steam_input
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    directory.mkdir(parents=True, exist_ok=True)
    with _anota_a_escrita(directory), FileLock(str(_lock_path(_caminho_da_marca(directory)))):
        donos = _perfis_do_jogo(directory, appid)
        if len(donos) > 1:
            return PonteDaComunidade(appid, "ja_tem_perfil", donos[0], "mais de um perfil casa")
        dono = donos[0] if donos else None
        if dono is not None:
            barrado = _a_ponte_entra_no_perfil_do_jogo(dono, appid, directory, trazido)
            if barrado is not None:
                return barrado
            logger.info("ponte_da_comunidade_aplicada", appid=appid, arquivo=dono)
            return PonteDaComunidade(appid, "aplicada", dono, steam_input=steam_input)
        nome = _nome_livre_na_pasta(
            _nome_do_jogo_daqui(appid, str(dados.get("name") or ""), home), directory)
        if not nome:
            return PonteDaComunidade(appid, "recusada", motivo="o nome do jogo não vira arquivo")
        perfil = Profile(
            name=nome,
            match=MatchCriteria(window_class=[f"steam_app_{appid}"]),
            priority=PRIORIDADE_DO_PERFIL_DE_JOGO,
            criado_em=_agora_local(),
        )
        payload = _payload_do_perfil(perfil)
        enxuto = {**{k: payload[k] for k in (*CHAVES_DO_PERFIL_DE_JOGO, *CHAVES_DAS_DATAS)
                     if k in payload}, **trazido}
        Profile.model_validate(enxuto)
        arquivo = f"{slugify(nome)}.json"
        if not _gravar_sem_pisar(directory / arquivo, enxuto):
            return PonteDaComunidade(appid, "ja_tem_perfil", arquivo, "o nome foi tomado")
    logger.info("ponte_da_comunidade_aplicada", appid=appid, arquivo=arquivo, criado=True)
    return PonteDaComunidade(appid, "criada", arquivo, steam_input=steam_input)


def _appid_ou_vazio(dados: object) -> str:
    return (appid_do_perfil_da_comunidade(dados) or "") if isinstance(dados, dict) else ""


def reapontar_perfis_com_chave_de_executavel(
    catalogo: Sequence[tuple[str, object]] | None = None,
) -> tuple[str, ...]:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import (
        jogos_com_chave_de_janela,
    )

    consertados: list[str] = []
    try:
        lista = (list(catalogo) if catalogo is not None
                 else list(jogos_com_chave_de_janela()))
    except Exception:  # pragma: no cover
        return ()
    por_exe: dict[str, str] = {}
    for _lancador, jogo in lista:
        exe = str(getattr(jogo, "executavel", "") or "")
        chave = str(getattr(jogo, "classe_de_janela", "") or "")
        if exe and chave:
            por_exe.setdefault(
                exe.replace("\\", "/").rsplit("/", 1)[-1].casefold(), chave)
    if not por_exe:
        return ()
    try:
        arquivos = sorted(profiles_dir(ensure=False).glob("*.json"))
    except Exception:  # pragma: no cover
        return ()
    perfis: list[Profile] = []
    for caminho in arquivos:
        try:
            with FileLock(str(_lock_path(caminho))):
                bruto = json.loads(caminho.read_text(encoding="utf-8"))
            perfis.append(Profile.model_validate(bruto))
        except _PROFILE_DECODE_ERRORS:
            continue
    for prof in perfis:
        classes = list(getattr(getattr(prof, "match", None), "window_class", None) or [])
        if len(classes) != 1:
            continue
        velha = str(classes[0] or "").strip()
        if not velha.casefold().endswith(".exe"):
            continue
        nova = por_exe.get(velha.casefold())
        if not nova or nova.casefold() == velha.casefold():
            continue
        try:
            novo = prof.model_copy(
                update={"match": prof.match.model_copy(
                    update={"window_class": [nova]})})
            save_profile(novo, origem="lancador_agnostico")
        except Exception as exc:  # pragma: no cover
            logger.warning(
                "reaponte_de_chave_falhou", profile=prof.name, err=str(exc))
            continue
        consertados.append(prof.name)
        logger.info(
            "perfil_reapontado_para_a_janela_de_verdade",
            profile=prof.name, de=velha, para=nova)
    return tuple(consertados)


def _profile_path(identifier: str | Profile) -> Path:
    if isinstance(identifier, Profile):
        return profiles_dir(ensure=True) / f"{slugify(identifier.name)}.json"
    _reject_traversal(identifier)
    return profiles_dir(ensure=True) / f"{identifier}.json"


_INVALIDOS_JA_AVISADOS: dict[str, tuple[int, int]] = {}
_INVALIDOS_TRAVA = threading.Lock()


def _avisa_perfil_invalido(path: Path, exc: BaseException) -> None:
    try:
        estado = path.stat()
        assinatura = (estado.st_mtime_ns, estado.st_size)
    except OSError:
        assinatura = (-1, -1)
    chave = str(path)
    with _INVALIDOS_TRAVA:
        if _INVALIDOS_JA_AVISADOS.get(chave) == assinatura:
            return
        _INVALIDOS_JA_AVISADOS[chave] = assinatura
    logger.warning(
        "profile_invalid",
        path=chave,
        err=str(exc),
        err_type=type(exc).__name__,
    )


_Assinatura = tuple[int, int, int]


class _BasesDoFio(threading.local):
    def __init__(self) -> None:
        self.por_arquivo: dict[str, tuple[_Assinatura, dict[str, Any]]] = {}


_BASES_LIDAS = _BasesDoFio()


def _assinatura(estado: os.stat_result) -> _Assinatura:
    return estado.st_ino, estado.st_mtime_ns, estado.st_size


def _guardar_a_base(path: Path, assinatura: _Assinatura, cru: dict[str, Any]) -> None:
    _BASES_LIDAS.por_arquivo[os.path.realpath(path)] = (assinatura, cru)


_SEM_ASSINATURA: _Assinatura = (0, 0, 0)


@dataclass
class _PerfilPrometido:
    perfil: Profile
    origem: str | None
    enxuto: bool
    cru: dict[str, Any]
    pedidos: tuple[PedidoQueGrava, ...]
    base: tuple[_Assinatura, dict[str, Any]] | None
    contexto: Context


_TRAVA_DO_PROMETIDO = threading.Lock()
_PERFIS_PROMETIDOS: dict[str, _PerfilPrometido] = {}


def _prometer_o_perfil(path: Path, profile: Profile, origem: str | None, enxuto: bool) -> None:
    if not os.access(path.parent, os.W_OK):
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(path.parent))
    payload = _payload_do_perfil_de_jogo(profile) if enxuto else _payload_do_perfil(profile)
    cru = json.loads(_bytes_do_payload(payload))
    lida = _BASES_LIDAS.por_arquivo.get(os.path.realpath(path))
    with _TRAVA_DO_PROMETIDO:
        antes = _PERFIS_PROMETIDOS.get(str(path))
        pedidos = (() if antes is None else antes.pedidos) + quem_pede()
        _PERFIS_PROMETIDOS[str(path)] = _PerfilPrometido(
            profile.model_copy(deep=True), origem, enxuto, cru, pedidos,
            lida if antes is None else antes.base, copy_context())
    _guardar_a_base(path, _SEM_ASSINATURA, cru)
    gravar_sem_parar_o_laco(f"perfil:{path}", partial(_cumprir_o_perfil, path))


def _por_a_base(real: str, base: tuple[_Assinatura, dict[str, Any]] | None) -> None:
    if base is None:
        _BASES_LIDAS.por_arquivo.pop(real, None)
    else:
        _BASES_LIDAS.por_arquivo[real] = base


def _cumprir_o_perfil(path: Path) -> None:
    if str(path) not in _PERFIS_PROMETIDOS:
        return
    with _trava_do_perfil(path):
        prometido = _PERFIS_PROMETIDOS.get(str(path))
        if prometido is None:
            return
        real = os.path.realpath(path)
        daqui = _BASES_LIDAS.por_arquivo.get(real)
        _por_a_base(real, prometido.base)
        gravou = False
        try:
            prometido.contexto.run(
                _gravar_o_perfil, path, prometido.perfil, prometido.origem, prometido.enxuto)
            gravou = True
        except Exception as exc:
            _LISTA_PELA_FICHA[0] = None
            logger.warning("perfil_nao_gravado", arquivo=path.name, err=str(exc))
            anotar_a_falha("perfil_nao_gravado", prometido.pedidos)
        finally:
            _por_a_base(real, daqui)
            with _TRAVA_DO_PROMETIDO:
                atual = _PERFIS_PROMETIDOS.get(str(path))
                if atual is prometido:
                    del _PERFIS_PROMETIDOS[str(path)]
                elif atual is not None and gravou:
                    atual.base = (_SEM_ASSINATURA, prometido.cru)


def _cru_prometido(path: Path) -> dict[str, Any] | None:
    prometido = _PERFIS_PROMETIDOS.get(str(path))
    if prometido is None and (de_fabrica := _FREESTYLE_PROMETIDO.get(str(path))) is not None:
        return copy.deepcopy(de_fabrica)
    return None if prometido is None else copy.deepcopy(prometido.cru)


def _existe_o_perfil(path: Path) -> bool:
    chave = str(path)
    return chave in _PERFIS_PROMETIDOS or chave in _FREESTYLE_PROMETIDO or path.exists()


def _arquivos_dos_perfis(pasta: Path) -> list[Path]:
    prometidos = {Path(c) for c in (*tuple(_PERFIS_PROMETIDOS), *tuple(_FREESTYLE_PROMETIDO))}
    return sorted({*pasta.glob("*.json"), *(p for p in prometidos if p.parent == pasta)})


def _ler_o_cru(path: Path) -> dict[str, Any]:
    prometido = _cru_prometido(path)
    if prometido is not None:
        _guardar_a_base(path, _SEM_ASSINATURA, prometido)
        return copy.deepcopy(prometido)
    with path.open("rb") as arquivo:
        assinatura = _assinatura(os.fstat(arquivo.fileno()))
        cru = json.loads(arquivo.read().decode("utf-8"))
    if isinstance(cru, dict):
        _guardar_a_base(path, assinatura, cru)
    return cru  # type: ignore[no-any-return]


_CAMPOS_JA_AVISADOS: set[tuple[str, tuple[str, ...]]] = set()
_PRIORIDADES_JA_AVISADAS: set[tuple[str, int]] = set()
_TETO_DAS_VOLTAS_DA_LEITURA = 16


_SEM_FILHO: Any = object()


def _filho_do_cru(pai: Any, passo: int | str) -> Any:
    if isinstance(pai, dict):
        return pai.get(passo, _SEM_FILHO)
    if isinstance(pai, list) and isinstance(passo, int) and 0 <= passo < len(pai):
        return pai[passo]
    return _SEM_FILHO


def _tira_o_campo(cru: dict[str, Any], caminho: tuple[int | str, ...]) -> str | None:
    atual: Any = cru
    trilha: list[str] = []
    for passo in caminho[:-1]:
        filho = _filho_do_cru(atual, passo)
        if filho is not _SEM_FILHO:
            atual = filho
            trilha.append(str(passo))
    ultimo = caminho[-1]
    if isinstance(atual, dict) and ultimo in atual:
        del atual[ultimo]
        return ".".join([*trilha, str(ultimo)])
    return None


def perfil_do_cru(cru: object) -> Profile:
    if not isinstance(cru, dict):
        return Profile.model_validate(cru)
    nome = str(cru.get("name") or "?")
    versao = cru.get("version")
    if isinstance(versao, int) and not isinstance(versao, bool) and versao > VERSAO_DO_PERFIL:
        raise PerfilDeVersaoMaisNovaError(nome, versao)
    trabalho = json.loads(json.dumps(cru))
    prioridade = trabalho.get("priority")
    if (isinstance(prioridade, int) and not isinstance(prioridade, bool)
            and not PRIORIDADE_MINIMA <= prioridade <= PRIORIDADE_MAXIMA):
        trabalho["priority"] = min(max(prioridade, PRIORIDADE_MINIMA), PRIORIDADE_MAXIMA)
        if (nome, prioridade) not in _PRIORIDADES_JA_AVISADAS:
            _PRIORIDADES_JA_AVISADAS.add((nome, prioridade))
            logger.warning(
                "profile_prioridade_grampeada", nome=nome, lida=prioridade,
                valendo=trabalho["priority"])
    tirados: list[str] = []
    for _ in range(_TETO_DAS_VOLTAS_DA_LEITURA):
        try:
            perfil = Profile.model_validate(trabalho)
        except ValidationError as exc:
            sobrando = [e for e in exc.errors() if e["type"] == "extra_forbidden"]
            achados = [t for t in (_tira_o_campo(trabalho, e["loc"]) for e in sobrando) if t]
            if not achados:
                raise
            tirados.extend(achados)
            continue
        if tirados:
            chave = (nome, tuple(sorted(tirados)))
            if chave not in _CAMPOS_JA_AVISADOS:
                _CAMPOS_JA_AVISADOS.add(chave)
                logger.warning("profile_campo_desconhecido", nome=nome, campos=sorted(tirados))
        return perfil
    return Profile.model_validate(trabalho)


class PerfilDeVersaoMaisNova(NamedTuple):
    nome: str
    arquivo: str
    versao: int


def perfis_de_versao_mais_nova() -> list[PerfilDeVersaoMaisNova]:
    achados: list[PerfilDeVersaoMaisNova] = []
    try:
        arquivos = sorted(profiles_dir(ensure=True).glob("*.json"))
    except OSError:
        return achados
    for path in arquivos:
        cru: Any = None
        try:
            cru = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cru = None
        versao = cru.get("version") if isinstance(cru, dict) else None
        if isinstance(versao, int) and not isinstance(versao, bool) and versao > VERSAO_DO_PERFIL:
            achados.append(PerfilDeVersaoMaisNova(
                str(cru.get("name") or path.stem), path.name, versao))
    return achados


class PerfilIlegivel(NamedTuple):
    arquivo: str
    motivo: str


def frase_do_perfil_ilegivel(exc: BaseException) -> str:
    if isinstance(exc, PerfilDeVersaoMaisNovaError):
        return str(exc)
    if isinstance(exc, json.JSONDecodeError):
        if not exc.doc.strip():
            return "o arquivo está vazio"
        return f"o JSON está cortado ou inválido (linha {exc.lineno}, coluna {exc.colno})"
    if isinstance(exc, UnicodeDecodeError):
        return "o arquivo não é texto UTF-8"
    if isinstance(exc, ValidationError):
        erros = exc.errors()
        if not erros:
            return "o perfil não valida contra o esquema"
        onde = ".".join(str(parte) for parte in erros[0]["loc"])
        motivo = str(erros[0]["msg"]).removeprefix("Value error, ")
        alvo = f"{onde}: " if onde else ""
        return f"o perfil não valida: {alvo}{motivo}"
    return str(exc) or type(exc).__name__


def perfis_ilegiveis() -> list[PerfilIlegivel]:
    achados: list[PerfilIlegivel] = []
    try:
        arquivos = sorted(profiles_dir(ensure=True).glob("*.json"))
    except OSError:
        return achados
    for path in arquivos:
        try:
            with _trava_da_leitura(path):
                cru = json.loads(path.read_text(encoding="utf-8"))
            perfil_do_cru(cru)
        except (ValueError, OSError) as exc:
            if not isinstance(exc, PerfilDeVersaoMaisNovaError):
                achados.append(PerfilIlegivel(path.name, frase_do_perfil_ilegivel(exc)))
    return achados


def _read_profile(path: Path) -> Profile:
    with _trava_da_leitura(path):
        raw = _ler_o_cru(path)
    return perfil_do_cru(raw)


def _refazer_a_mudanca(base: object, novo: object, disco: object) -> object:
    if not (isinstance(base, dict) and isinstance(novo, dict) and isinstance(disco, dict)):
        return novo
    saida = dict(disco)
    for chave in base.keys() | novo.keys():
        if chave not in novo:
            saida.pop(chave, None)
        elif chave not in base or chave not in disco:
            saida[chave] = novo[chave]
        elif base[chave] != novo[chave]:
            saida[chave] = _refazer_a_mudanca(base[chave], novo[chave], disco[chave])
    return saida


def _sobre_o_que_esta_no_disco(
    path: Path, profile: Profile, anterior: bytes | None, *, enxuto: bool
) -> Profile:
    lida = _BASES_LIDAS.por_arquivo.get(os.path.realpath(path))
    if lida is None or anterior is None:
        return profile
    assinatura, base = lida
    try:
        if _assinatura(os.stat(path)) == assinatura:
            return profile
        disco = perfil_do_cru(json.loads(anterior))
        de_antes = perfil_do_cru(base)
    except OSError:
        return profile
    except _PROFILE_DECODE_ERRORS:
        return profile
    payload = _payload_do_perfil_de_jogo if enxuto else _payload_do_perfil
    refeito = _refazer_a_mudanca(payload(de_antes), payload(profile), payload(disco))
    logger.info("profile_refeito_sobre_o_disco", nome=profile.name, path=str(path))
    return Profile.model_validate(refeito)


_Extra = TypeVar("_Extra")


def mudar_o_perfil(
    nome: str, mudar: Callable[[Profile], tuple[Profile | None, _Extra]]
) -> tuple[Profile, bool, _Extra]:
    _reject_traversal(nome)
    _maybe_seed_presets()
    _talvez_semear_jogos()
    alvo = _arquivo_para_carregar(nome)
    with contextlib.nullcontext() if no_fio_do_laco() else _trava_do_perfil(alvo):
        perfil = perfil_do_cru(_ler_o_cru(alvo))
        novo, extra = mudar(perfil)
        if novo is None:
            return perfil, False, extra
        save_profile(novo)
    return novo, True, extra


def _trava_da_leitura(path: Path) -> contextlib.AbstractContextManager[object]:
    return contextlib.nullcontext() if no_fio_do_laco() else FileLock(str(_lock_path(path)))


def arquivo_do_perfil(identifier: str, directory: Path | None = None) -> Path | None:
    _reject_traversal(identifier)
    pasta = profiles_dir() if directory is None else directory
    direct = pasta / f"{identifier}.json"
    if not direct.resolve().is_relative_to(pasta.resolve()):
        raise ValueError("identifier de perfil escapa do diretório de perfis")
    if _existe_o_perfil(direct):
        return direct

    try:
        slug = slugify(identifier)
    except ValueError:
        return None

    slugged = pasta / f"{slug}.json"
    if _existe_o_perfil(slugged):
        return slugged

    for path in _arquivos_dos_perfis(pasta):
        try:
            profile = _read_profile(path)
        except _PROFILE_DECODE_ERRORS as exc:
            _avisa_perfil_invalido(path, exc)
            continue
        try:
            if slugify(profile.name) == slug:
                return path
        except ValueError:
            continue

    estilo = pasta / ESTILOS_DE_JOGO_DIR_NAME / f"{slug}.json"
    if estilo.is_file():
        return estilo
    return None


def _arquivo_para_carregar(identifier: str) -> Path:
    alvo = arquivo_do_perfil(identifier, profiles_dir(ensure=True))
    if alvo is None:
        raise FileNotFoundError(f"perfil não encontrado: {identifier}")
    return alvo


def load_profile(identifier: str) -> Profile:
    _reject_traversal(identifier)
    _maybe_seed_presets()
    _talvez_semear_jogos()
    return _read_profile(_arquivo_para_carregar(identifier))


def pastas_do_perfil_que_vale() -> tuple[str, ...]:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir

    return (str(profiles_dir()), str(config_dir()))


def perfil_em_disco(identifier: str, *, copiar: bool = False) -> Profile | None:
    try:
        alvo = profiles_dir(ensure=True) / f"{slugify(identifier)}.json"
    except ValueError:
        return None
    if not _existe_o_perfil(alvo):
        return None
    try:
        if _ode.armado() or _LEITURA_LIGADA_PELO_PROCESSO:
            return _ler_pela_assinatura(alvo, copiar=copiar)
        return _read_profile(alvo)
    except _PROFILE_DECODE_ERRORS as exc:
        _avisa_perfil_invalido(alvo, exc)
        return None


def _ler_pela_assinatura(path: Path, *, copiar: bool) -> Profile:
    prometido = _cru_prometido(path)
    if prometido is not None:
        return perfil_do_cru(prometido)
    return _PERFIS_PELA_ASSINATURA.ler(
        path, trava=partial(_trava_da_leitura, path), copiar=copiar)


def _decodificar_o_perfil(path: Path) -> Profile:
    return perfil_do_cru(json.loads(path.read_text(encoding="utf-8")))


_PERFIS_PELA_ASSINATURA: LeituraPelaAssinatura[Profile] = LeituraPelaAssinatura(
    _decodificar_o_perfil, copiar=lambda perfil: perfil.model_copy(deep=True)
)
_ode.ao_desarmar(_PERFIS_PELA_ASSINATURA.esquecer)

_LEITURA_LIGADA_PELO_PROCESSO = False


def ligar_a_leitura_pela_assinatura() -> None:
    global _LEITURA_LIGADA_PELO_PROCESSO
    _LEITURA_LIGADA_PELO_PROCESSO = True


def desligar_a_leitura_pela_assinatura() -> None:
    global _LEITURA_LIGADA_PELO_PROCESSO
    _LEITURA_LIGADA_PELO_PROCESSO = False
    _PERFIS_PELA_ASSINATURA.esquecer()


def load_all_profiles() -> list[Profile]:
    _maybe_seed_presets()
    _talvez_semear_jogos()
    return _ler_todos_os_perfis(copiar=True)


_PERFIS_DESTE_CONTEXTO: ContextVar[list[Profile] | None] = ContextVar(
    "perfis_lidos", default=None)


@contextlib.contextmanager
def com_os_perfis_lidos(perfis: list[Profile] | None) -> Iterator[None]:
    marca = _PERFIS_DESTE_CONTEXTO.set(perfis)
    try:
        yield
    finally:
        _PERFIS_DESTE_CONTEXTO.reset(marca)


def perfis_para_consulta() -> list[Profile]:
    lidos = _PERFIS_DESTE_CONTEXTO.get()
    if lidos is not None:
        return lidos
    _maybe_seed_presets()
    _talvez_semear_jogos()
    pasta = str(profiles_dir(ensure=True))
    ha_promessa = _PERFIS_PROMETIDOS or _FREESTYLE_PROMETIDO
    ficha = None if ha_promessa else _a_ficha_da_pasta_dos_perfis(pasta)
    guardada = _LISTA_PELA_FICHA[0]
    if ficha is not None and guardada is not None and guardada[0] == (pasta, ficha):
        return list(guardada[1])
    perfis = _ler_todos_os_perfis(copiar=False)
    _LISTA_PELA_FICHA[0] = None if ficha is None else ((pasta, ficha), perfis)
    return list(perfis)


_LISTA_PELA_FICHA: list[tuple[tuple[str, tuple[int, ...]], list[Profile]] | None] = [None]
_ode.ao_desarmar(lambda: _LISTA_PELA_FICHA.__setitem__(0, None))


def _a_ficha_da_pasta_dos_perfis(pasta: str) -> tuple[int, ...] | None:
    dono = _ode.dono_armado()
    if dono is None or not dono.olhar_a_pasta(pasta):
        return None
    return dono.ficha((pasta, _ode.NOMES))


def _ler_todos_os_perfis(*, copiar: bool) -> list[Profile]:
    directory = profiles_dir(ensure=True)
    profiles: list[Profile] = []
    pela_assinatura = _ode.armado() or _LEITURA_LIGADA_PELO_PROCESSO
    vistos: list[str] = []
    for path in _arquivos_dos_perfis(directory):
        try:
            if pela_assinatura:
                vistos.append(str(path))
                profiles.append(_ler_pela_assinatura(path, copiar=copiar))
                continue
            with _trava_da_leitura(path):
                raw = _cru_prometido(path) or json.loads(path.read_text(encoding="utf-8"))
            profiles.append(perfil_do_cru(raw))
        except _PROFILE_DECODE_ERRORS as exc:
            _avisa_perfil_invalido(path, exc)
            continue
    if pela_assinatura:
        _PERFIS_PELA_ASSINATURA.manter_so(vistos)
    return profiles


def audit_profiles() -> list[tuple[str, str]]:
    _maybe_seed_presets()
    _talvez_semear_jogos()
    directory = profiles_dir(ensure=True)
    invalid: list[tuple[str, str]] = []
    for path in sorted(directory.glob("*.json")):
        try:
            with FileLock(str(_lock_path(path))):
                raw = json.loads(path.read_text(encoding="utf-8"))
            perfil_do_cru(raw)
        except _PROFILE_DECODE_ERRORS as exc:
            invalid.append((path.name, f"{type(exc).__name__}: {exc}"))
    return invalid


def _secoes_de_topo_omitidas_quando_none(payload: dict[str, object]) -> tuple[str, ...]:
    return tuple(nome for nome, valor in payload.items() if valor is None)


HISTORICO_DIR_NAME = ".historico"

HISTORICO_MAX_VERSOES = 10

HISTORICO_DIAS = 14

HISTORICO_SEMANA_DIAS = 7

HISTORICO_TETO_POR_PERFIL = 500

def historico_dir(slug: str, *, ensure: bool = False) -> Path:
    _reject_traversal(slug)
    destino = profiles_dir(ensure=ensure) / HISTORICO_DIR_NAME / slug
    if ensure:
        destino.mkdir(parents=True, exist_ok=True)
    return destino


def _carimbo_de_versao() -> str:
    return datetime.now().strftime("%Y%m%dT%H%M%S_%f")


def listar_historico(identifier: str) -> list[Path]:
    slug = _slug_para_historico(identifier)
    destino = historico_dir(slug)
    if not destino.is_dir():
        return []
    return sorted(destino.glob("*.json"))


def _slug_para_historico(identifier: str) -> str:
    _reject_traversal(identifier)
    raiz = profiles_dir() / HISTORICO_DIR_NAME
    if (raiz / identifier).is_dir():
        return identifier
    try:
        return slugify(identifier)
    except ValueError:
        return identifier


def _as_primeiras_de_cada_dia(versoes: list[Path], dias: int) -> set[Path]:
    primeiras: dict[str, Path] = {}
    for versao in versoes:
        dia = versao.name[:8]
        if dia.isdigit() and len(dia) == 8:
            primeiras.setdefault(dia, versao)
    return {primeiras[dia] for dia in sorted(primeiras)[-dias:]} if dias > 0 else set()


_CARIMBO_DO_NOME = re.compile(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})")


def _o_instante_da_versao(versao: Path) -> datetime | None:
    achado = _CARIMBO_DO_NOME.match(versao.name)
    if achado is None:
        return None
    ano, mes, dia, hora, minuto, segundo = (int(campo) for campo in achado.groups())
    if not (ano >= 1 and 1 <= mes <= 12 and hora < 24 and minuto < 60 and segundo < 60):
        return None
    if not 1 <= dia <= calendar.monthrange(ano, mes)[1]:
        return None
    return datetime(ano, mes, dia, hora, minuto, segundo)


def _as_da_semana(versoes: list[Path], dias: int) -> list[Path]:
    if dias <= 0:
        return []
    instantes = [(v, _o_instante_da_versao(v)) for v in versoes]
    datados = [i for _, i in instantes if i is not None]
    if not datados:
        return []
    limite = max(datados) - timedelta(days=dias)
    return [v for v, i in instantes if i is not None and i >= limite]


def _podar_historico(
    destino: Path,
    manter: int,
    *,
    dias: int = HISTORICO_DIAS,
    semana: int = HISTORICO_SEMANA_DIAS,
    teto: int = HISTORICO_TETO_POR_PERFIL,
) -> list[Path]:
    versoes = sorted(destino.glob("*.json"))
    ficam = set(versoes[-manter:]) if manter > 0 else set()
    ficam |= _as_primeiras_de_cada_dia(versoes, dias)
    da_semana = [v for v in _as_da_semana(versoes, semana) if v not in ficam]
    vagas = max(0, teto - len(ficam))
    ficam |= set(da_semana[-vagas:]) if vagas else set()
    apagadas: list[Path] = []
    for velha in versoes:
        if velha in ficam:
            continue
        with contextlib.suppress(OSError):
            velha.unlink()
            apagadas.append(velha)
    return apagadas


def _arquivar_versao(
    slug: str, bruto: bytes, *, raiz: Path | None = None
) -> Path | None:
    try:
        if raiz is None:
            destino = historico_dir(slug, ensure=True)
        else:
            _reject_traversal(slug)
            destino = raiz / HISTORICO_DIR_NAME / slug
            destino.mkdir(parents=True, exist_ok=True)
        alvo = destino / f"{_carimbo_de_versao()}.json"
        sufixo = 1
        while alvo.exists():
            alvo = destino / f"{_carimbo_de_versao()}-{sufixo}.json"
            sufixo += 1
        escrever_inteiro(alvo, bruto, no_disco_depois=True)
        _podar_historico(destino, HISTORICO_MAX_VERSOES)
        return alvo
    except OSError as exc:
        logger.warning(
            "profile_backup_failed",
            slug=slug,
            err=str(exc),
            err_type=type(exc).__name__,
        )
        return None


def _bytes_se_existe(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        logger.warning(
            "profile_read_before_save_failed",
            path=str(path),
            err=str(exc),
            err_type=type(exc).__name__,
        )
        return None


def _estado_gravado(bruto: bytes | None) -> tuple[str | None, int | None]:
    if bruto is None:
        return (None, None)
    try:
        dados = json.loads(bruto.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return ("ilegivel", None)
    if not isinstance(dados, dict):
        return ("ilegivel", None)
    match = dados.get("match")
    tipo = match.get("type") if isinstance(match, dict) else None
    prioridade = dados.get("priority")
    return (
        str(tipo) if isinstance(tipo, str) else "ilegivel",
        prioridade if isinstance(prioridade, int) else None,
    )


def _origem_do_processo() -> str:
    try:
        nome = Path(sys.argv[0]).name
    except (IndexError, ValueError):  # pragma: no cover
        nome = ""
    return nome or "desconhecida"


def _payload_do_perfil(profile: Profile) -> dict[str, object]:
    payload: dict[str, object] = profile.model_dump(mode="json")
    for secao in _secoes_de_topo_omitidas_quando_none(payload):
        payload.pop(secao, None)
    mouse = payload.get("mouse")
    if isinstance(mouse, dict) and mouse.get("point_and_click") is None:
        mouse.pop("point_and_click", None)
    if not payload.get("controllers"):
        payload.pop("controllers", None)
    else:
        payload["controllers"] = {
            uniq: cfg.model_dump(mode="json", exclude_unset=True)
            for uniq, cfg in (profile.controllers or {}).items()
        }
    return payload


_FOLHAS_NA_LINHA = 12

_CAMPOS_DE_TEXTO_LIVRE = frozenset({
    "name", "nome", "apelido", "label", "window_title_regex",
    "o_que_faz", "razao", "falta", "onde", "dono",
})

_VALOR_CURTO = re.compile(r"[A-Za-z0-9_.:+\-]{1,24}")


def _sha_curto(bruto: bytes | None) -> str | None:
    return hashlib.sha256(bruto).hexdigest()[:16] if bruto is not None else None


def _o_valor_na_linha(chave: str, valor: object) -> str | None:
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, (int, float)):
        return repr(valor)
    if (
        isinstance(valor, str)
        and chave not in _CAMPOS_DE_TEXTO_LIVRE
        and _VALOR_CURTO.fullmatch(valor)
    ):
        return valor
    return None


def _as_folhas_que_diferem(
    antes: object, depois: object, caminho: tuple[str, ...] = ()
) -> list[tuple[tuple[str, ...], object, object]]:
    ausente = _AUSENTE
    if isinstance(antes, dict) and isinstance(depois, dict):
        achadas: list[tuple[tuple[str, ...], object, object]] = []
        for chave in sorted(set(antes) | set(depois)):
            achadas += _as_folhas_que_diferem(
                antes.get(chave, ausente), depois.get(chave, ausente), (*caminho, str(chave))
            )
        return achadas
    if isinstance(depois, dict) and (antes is None or antes is ausente):
        return _as_folhas_que_diferem({}, depois, caminho) or [(caminho, antes, depois)]
    if isinstance(antes, dict) and (depois is None or depois is ausente):
        return _as_folhas_que_diferem(antes, {}, caminho) or [(caminho, antes, depois)]
    if isinstance(antes, list) and isinstance(depois, list) and len(antes) == len(depois):
        achadas = []
        for indice, (a, d) in enumerate(zip(antes, depois, strict=True)):
            achadas += _as_folhas_que_diferem(a, d, (*caminho, str(indice)))
        return achadas
    return [] if antes == depois else [(caminho, antes, depois)]


_AUSENTE = object()


def _o_que_mudou(anterior: bytes | None, novos: bytes) -> str:
    if anterior is None:
        return ""
    try:
        antes = json.loads(anterior.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return "ilegivel"
    depois = json.loads(novos.decode("utf-8"))
    folhas = _as_folhas_que_diferem(antes, depois)
    itens: list[str] = []
    for caminho, de, para in folhas[:_FOLHAS_NA_LINHA]:
        texto = _mascarar(".".join(caminho))
        valores = [
            None if v is _AUSENTE else _o_valor_na_linha(caminho[-1] if caminho else "", v)
            for v in (de, para)
        ]
        if all(v is None for v in valores) and (de is not _AUSENTE and para is not _AUSENTE):
            itens.append(texto)
            continue
        a_ = "ausente" if de is _AUSENTE else valores[0]
        d_ = "ausente" if para is _AUSENTE else valores[1]
        if a_ is None or d_ is None:
            itens.append(texto)
        else:
            itens.append(f"{texto}:{_mascarar(a_)}->{_mascarar(d_)}")
    if len(folhas) > _FOLHAS_NA_LINHA:
        itens.append(f"+{len(folhas) - _FOLHAS_NA_LINHA}")
    return ";".join(itens)


def _bytes_do_payload(payload: object) -> bytes:
    return (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def save_profile(
    profile: Profile, *, origem: str | None = None, enxuto: bool = False
) -> Path:
    path = _profile_path(profile)
    if no_fio_do_laco():
        _prometer_o_perfil(path, profile, origem, enxuto)
        return path
    _cumprir_o_perfil(path)
    _gravar_o_perfil(path, profile, origem, enxuto)
    return path


def _gravar_o_perfil(path: Path, profile: Profile, origem: str | None, enxuto: bool) -> None:
    with _trava_do_perfil(path):
        anterior = _bytes_se_existe(path)
        profile = _sobre_o_que_esta_no_disco(path, profile, anterior, enxuto=enxuto)
        profile = _com_as_datas(profile, anterior, origem, enxuto=enxuto)
        payload = (
            _payload_do_perfil_de_jogo(profile) if enxuto else _payload_do_perfil(profile)
        )
        novos = _bytes_do_payload(payload)
        igual = anterior is not None and anterior == novos
        backup = (
            _arquivar_versao(path.stem, anterior)
            if anterior is not None and not igual
            else None
        )
        _atomic_write_json(path, payload)
        _guardar_a_base(path, _assinatura(os.stat(path)), json.loads(novos))
    _registrar_gravacao(profile, path, anterior, backup, origem, novos, igual=igual)


def _registrar_gravacao(
    profile: Profile,
    path: Path,
    anterior: bytes | None,
    backup: Path | None,
    origem: str | None,
    novos: bytes,
    *,
    igual: bool,
) -> None:
    match_antes, priority_antes = _estado_gravado(anterior)
    with contextlib.suppress(Exception):
        logger.info(
            "profile_salvo",
            nome=profile.name,
            arquivo=path.name,
            criado=anterior is None,
            match_antes=match_antes,
            match_depois=profile.match.type,
            priority_antes=priority_antes,
            priority_depois=profile.priority,
            origem=origem or _origem_do_processo(),
            gesto=gesto_de_agora.get() or "",
            mudou=_o_que_mudou(anterior, novos),
            igual=igual,
            sha_antes=_sha_curto(anterior),
            sha_depois=_sha_curto(novos),
            pid=os.getpid(),
            backup=str(backup) if backup is not None else None,
        )


def restaurar_do_historico(
    identifier: str, carimbo: str | None = None
) -> tuple[Path, Path]:
    slug = _slug_para_historico(identifier)
    versoes = listar_historico(slug)
    if not versoes:
        raise FileNotFoundError(f"perfil sem histórico guardado: {identifier}")

    if carimbo is None:
        escolhida = versoes[-1]
    else:
        alvos = {carimbo, f"{carimbo}.json"}
        escolhida_ou_nada = next((v for v in versoes if v.name in alvos), None)
        if escolhida_ou_nada is None:
            raise FileNotFoundError(
                f"versão {carimbo!r} não existe no histórico de {identifier}"
            )
        escolhida = escolhida_ou_nada

    bruto = escolhida.read_bytes()
    try:
        Profile.model_validate(json.loads(bruto.decode("utf-8")))
    except _PROFILE_DECODE_ERRORS as exc:
        raise ValueError(
            f"versão {escolhida.name} não valida contra o schema: {exc}"
        ) from exc

    alvo = profiles_dir(ensure=True) / f"{slug}.json"
    _cumprir_o_perfil(alvo)
    with FileLock(str(_lock_path(alvo))):
        atual = _bytes_se_existe(alvo)
        if atual is not None:
            _arquivar_versao(slug, atual)
        escrever_inteiro(alvo, bruto)
    with contextlib.suppress(Exception):
        logger.info(
            "profile_restaurado",
            arquivo=alvo.name,
            versao=escolhida.name,
            origem=_origem_do_processo(),
            pid=os.getpid(),
        )
    return (alvo, escolhida)


class OFreestyleNaoSeApagaError(RuntimeError):
    ...


def delete_profile(identifier: str) -> Path:
    pasta = profiles_dir(ensure=True)
    candidate = arquivo_do_perfil(identifier, pasta)
    if candidate is None or candidate.parent != pasta:
        raise FileNotFoundError(f"perfil não encontrado: {identifier}")
    _cumprir_o_perfil(candidate)
    nome = candidate.stem
    with contextlib.suppress(*_PROFILE_DECODE_ERRORS, PerfilDeVersaoMaisNovaError, OSError):
        nome = _read_profile(candidate).name
    try:
        e_o_padrao = slugify(nome) == SLUG_DO_PADRAO
    except ValueError:
        e_o_padrao = False
    if candidate.name == ARQUIVO_DO_PADRAO or e_o_padrao:
        raise OFreestyleNaoSeApagaError(
            f"O {NOME_DO_PADRAO} não se apaga: é o perfil do botão Modo {NOME_DO_PADRAO}."
        )

    lock_file = _lock_path(candidate)
    with FileLock(str(lock_file)):
        conteudo = _bytes_se_existe(candidate)
        backup = (
            _arquivar_versao(candidate.stem, conteudo) if conteudo is not None else None
        )
        candidate.unlink()
    lock_file.unlink(missing_ok=True)
    with contextlib.suppress(Exception):
        logger.info(
            "profile_apagado",
            nome=nome,
            arquivo=candidate.name,
            origem=_origem_do_processo(),
            pid=os.getpid(),
            backup=str(backup) if backup is not None else None,
        )
    return candidate


def _atomic_write_json(target: Path, payload: object) -> None:
    escrever_inteiro(target, _bytes_do_payload(payload), no_disco_depois=True)


_EVENTO_DA_ESCRITA_DO_SERVICO = "escrita_do_servico"


def _retrato(caminho: Path) -> tuple[int, str]:
    tamanho = caminho.lstat().st_size
    if caminho.is_file() and not caminho.is_symlink():
        return tamanho, hashlib.sha256(caminho.read_bytes()).hexdigest()
    return tamanho, ""


def _foto_da_escrita(raizes: Sequence[Path]) -> dict[Path, tuple[int, str]]:
    foto: dict[Path, tuple[int, str]] = {}
    for raiz in raizes:
        for caminho in [raiz.parent, raiz, *(raiz.rglob("*") if raiz.is_dir() else ())]:
            with contextlib.suppress(OSError):
                foto[caminho] = _retrato(caminho)
    return foto


def _ausentes(raizes: Sequence[Path]) -> list[Path]:
    faltam: list[Path] = []
    for raiz in raizes:
        alvo = raiz
        while not alvo.exists() and alvo.parent != alvo:
            faltam.append(alvo)
            alvo = alvo.parent
    return faltam


@contextlib.contextmanager
def _anota_a_escrita(*raizes: Path) -> Iterator[None]:
    faltavam = _ausentes(raizes)
    antes = _foto_da_escrita(raizes)
    try:
        yield
    finally:
        depois = _foto_da_escrita(raizes)
        mudados = {c for c in antes.keys() | depois.keys() if antes.get(c) != depois.get(c)}
        mudados.update(c for c in faltavam if c.exists())
        for caminho in sorted(mudados):
            logger.info(_EVENTO_DA_ESCRITA_DO_SERVICO, caminho=str(caminho))


def _anota_o_semeio(directory: Path) -> contextlib.AbstractContextManager[None]:
    from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina

    return _anota_a_escrita(directory, caminho_da_maquina())


def _anota_o_perfil(path: Path) -> contextlib.AbstractContextManager[None]:
    historico = path.parent / HISTORICO_DIR_NAME / path.stem
    return _anota_a_escrita(path, _lock_path(path), historico)


def _regravar_anotado(path: Path, payload: object) -> None:
    with _anota_a_escrita(path):
        _atomic_write_json(path, payload)


__all__ = [
    "ARQUIVOS_DOS_ESTILOS_DE_JOGO",
    "CHAVES_DO_PERFIL_DE_JOGO",
    "ESTILOS_DE_JOGO_DIR_NAME",
    "HISTORICO_DIAS",
    "HISTORICO_DIR_NAME",
    "HISTORICO_MAX_VERSOES",
    "HISTORICO_SEMANA_DIAS",
    "HISTORICO_TETO_POR_PERFIL",
    "INTERVALO_MINIMO_DA_VARREDURA_S",
    "MARCA_DE_SEMEADURA_DE_JOGOS",
    "MOLDES_DE_PERFIL",
    "MOLDE_POR_CHAVE",
    "PREFIXO_DA_CHAVE_DE_JANELA",
    "PRIORIDADE_DO_PERFIL_DE_JOGO",
    "REDE_DA_SEMEADURA_S",
    "SEED_MARKER_NAME",
    "SEED_SKIP_ENV_VAR",
    "SOSSEGO_DA_BIBLIOTECA_S",
    "MoldeDePerfil",
    "OFreestyleNaoSeApagaError",
    "PerfilDeVersaoMaisNova",
    "PerfilDeVersaoMaisNovaError",
    "PerfilIlegivel",
    "PerfilSemeado",
    "PonteDaComunidade",
    "ResultadoDaSemeadura",
    "ResultadoDosEstilos",
    "a_mira_antiga_vai_aos_dois_eixos",
    "aplicar_a_ponte_da_comunidade",
    "arquivo_do_perfil",
    "classes_de_jogo_da_marca",
    "classes_do_perfil_do_jogo",
    "classes_do_perfil_do_jogo_de_lancador",
    "delete_profile",
    "e_perfil_de_jogo_automatico",
    "enxugar_perfis_de_jogo",
    "forma_da_regra",
    "frase_do_perfil_ilegivel",
    "gesto_de_agora",
    "historico_dir",
    "jogo_do_perfil",
    "listar_historico",
    "load_all_profiles",
    "load_profile",
    "migrar_generos_para_estilos_de_jogo",
    "migrar_os_comandos_dos_eventos",
    "migrate_coop_local_match",
    "migrate_default_profile_name",
    "nome_livre",
    "nome_ocupado",
    "o_carimbo_da_escolha_ganha_o_nome_novo",
    "o_estilo_que_saiu_vira_sem_estilo",
    "o_freestyle_de_fabrica_nasce_ligado",
    "o_mudo_do_microfone_vai_para_o_controle",
    "o_perfil_de_fora_do_jogo",
    "o_personalizado_vira_freestyle",
    "o_que_barra_a_comunidade",
    "os_gemeos_ganham_nome_proprio",
    "perfil_criado_pela_semeadura",
    "perfil_do_cru",
    "perfil_do_molde",
    "perfis_de_jogo_semeados",
    "perfis_de_versao_mais_nova",
    "perfis_ilegiveis",
    "perfis_para_consulta",
    "perfis_que_casam_com_o_cliente_steam",
    "prazo_da_semeadura",
    "reapontar_perfis_com_chave_de_executavel",
    "regra_do_jogo",
    "restaurar_do_historico",
    "save_profile",
    "seed_default_presets",
    "semear_perfis_dos_jogos",
    "titulo_que_casa",
    "todo_perfil_no_formato_da_aba_jogar",
]
