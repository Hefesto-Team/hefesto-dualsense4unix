"""Read/write de perfis em JSON com `filelock` para evitar races.

Padrão:
    profiles = load_all_profiles()               # lista Profile
    save_profile(profile)                        # grava <slug(name)>.json
    delete_profile("shooter")                    # remove arquivo
    profile = load_profile("shooter")            # lê um específico

Paths via `hefesto_dualsense4unix.utils.xdg_paths.profiles_dir()`. Escritas fazem write
atômico (tmpfile + rename) para evitar arquivos truncados em crash.

PROFILE-SLUG-SEPARATION-01: filename é derivado de `slugify(profile.name)`.
`load_profile` aceita tanto slug direto (literal ASCII) quanto display name
acentuado; o arquivo é o que `arquivo_do_perfil` acha, em quatro pernas.
"""
from __future__ import annotations

import asyncio
import calendar
import contextlib
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextvars import ContextVar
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
    e_janela_do_cliente_steam,
    steam_appid_from_wm_class,
)
from hefesto_dualsense4unix.utils.escrita_inteira import escrever_inteiro, gesto_de_agora
from hefesto_dualsense4unix.utils.leitura_pela_assinatura import LeituraPelaAssinatura
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import bases_de_instalacao
from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

if TYPE_CHECKING:  # pragma: no cover
    from hefesto_dualsense4unix.integrations.jogos_locais import JogoLocal

logger = get_logger(__name__)

LOCK_SUFFIX = ".lock"

class PerfilDeVersaoMaisNovaError(ValueError):
    """O arquivo do perfil é de uma versão do formato que esta versão do Hefesto não lê."""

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
    """Rejeita identifier que tente path traversal no diretório de perfis."""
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
    """O ``FileLock`` do arquivo do perfil entre processos; no mesmo fio, a trava reentra."""
    return FileLock(str(_lock_path(path)), is_singleton=True)


SEED_MARKER_NAME = ".seeded_presets"

NOME_DO_PADRAO = "Freestyle"
ARQUIVO_DO_PADRAO = "freestyle.json"
ARQUIVOS_DE_FABRICA: tuple[str, ...] = (ARQUIVO_DO_PADRAO,)
SLUG_DO_PADRAO = "freestyle"
NOME_DO_PERSONALIZADO = "Personalizado"
ARQUIVO_DO_PERSONALIZADO = "personalizado.json"
SLUG_DO_PERSONALIZADO = "personalizado"
NOME_ANTIGO_DO_PADRAO = "meu_perfil"
ARQUIVO_ANTIGO_DO_PADRAO = "meu_perfil.json"
BACKUP_DO_PADRAO = "meu_perfil.json.antes-de-personalizado"

_RENAME_PADRAO_MARKER = ".perfil_padrao_renomeado"

SEED_SKIP_ENV_VAR = "HEFESTO_DUALSENSE4UNIX_SKIP_PRESET_SEED"

def _fontes_de_fabrica(subpasta: str) -> tuple[Path, ...]:
    """Onde mora `assets/<subpasta>` nesta instalação: as bases de `repo_files`.

    A pergunta «o que esta instalação tem ao lado do código?» tem UM dono
    (`bases_de_instalacao`): o checkout, o `share/` do venv ou do pipx, o
    `/app/share` do Flatpak, o `share/` do usuário e o `/usr/share` dos pacotes.
    Uma lista própria aqui deixava de fora o que o dono já sabia.
    """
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
    """Um molde de fábrica da tela «Mapa do controle»: o ponto de partida de um perfil de botões.

    O molde NÃO é arquivo: não semeia nada em `~/.config`, não aparece na aba Perfis e não casa
    com janela. Escolhê-lo na tela e guardar cria um perfil de verdade (`perfil_do_molde`), seu,
    com o nome que o usuário der. Os nomes são os MESMOS da lista «Perfil jogo - navegação» da
    aba Navegação (a régua `test_a_aba_mapa_do_controle_do_todo` confere os dois lados).
    """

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
    """Os moldes que as extensões instaladas trazem com o estilo passam a valer; os que
    saíram deixam de valer. A chave que já é de um molde de fábrica não se troca."""
    for velho in MOLDES_TRAZIDOS:
        MOLDE_POR_CHAVE.pop(velho, None)
    MOLDES_TRAZIDOS.clear()
    for m in moldes:
        if m.chave not in MOLDE_POR_CHAVE:
            MOLDES_TRAZIDOS[m.chave] = MOLDE_POR_CHAVE[m.chave] = m


def moldes_a_vista(pedidos: frozenset[str] | set[str] = frozenset(),
                   guardado: str | None = None) -> tuple[MoldeDePerfil, ...]:
    """Os moldes que a tela oferece: o do estilo pedido só com o pedido, ou quando é o guardado."""
    return tuple(m for m in (*MOLDES_DE_PERFIL, *MOLDES_TRAZIDOS.values())
                 if m.so_com_o_estilo is None or m.so_com_o_estilo in pedidos
                 or m.chave == guardado)


def perfil_do_molde(chave: str, nome: str, *, prioridade: int = 0) -> Profile:
    """O perfil novo que o molde ``chave`` faz nascer, só-manual até o usuário dar um jogo a ele."""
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
    """Resolve um asset de preset no primeiro diretório-fonte existente."""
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
    """Copia os `ARQUIVOS_DE_FABRICA` ausentes para o diretório de perfis do usuário, por nome.

    O Freestyle renasce de fábrica sempre que o arquivo falta, sem olhar a marca: o botão «Modo
    Freestyle» pede o arquivo no disco. A marca segue valendo para os demais.
    """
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
            shutil.copyfile(src, dest)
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
    """Faz `session.json` e `active_profile.txt` seguirem o perfil renomeado."""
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
    """One-shot: o perfil padrão deixa de se chamar `meu_perfil`."""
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
    """O padrão de produto ainda mora sob `meu_perfil.json` ou `personalizado.json`?"""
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
    """Uma versão que a fábrica JÁ ENTREGOU para o lugar do padrão, com o nome de hoje."""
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
    """`freestyle.json` é UMA cópia de fábrica, sem nenhum ajuste do usuário?"""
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
    """A regra que só aponta a janela do PRÓPRIO Hefesto vira `any` — no lugar."""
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
    """O nome guardado aponta o Personalizado? Por slug, sem levantar."""
    if not isinstance(nome, str) or not nome.strip():
        return False
    try:
        return slugify(nome) == SLUG_DO_PERSONALIZADO
    except ValueError:
        return False


def _repontar_a_sessao_do_personalizado() -> None:
    """`session.json` e `active_profile.txt` passam a apontar o «Freestyle»."""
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
    """O miolo da troca, com os dois locks já tomados. Devolve `(desfecho, cópia)`."""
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
    """One-shot: o `personalizado.json` vira o `freestyle.json`, com a cópia."""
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
    """O solto de um molde que só um jogo aponta vira o arranjo do jogo e sai, com a cópia; uma vez
    por computador: a marca nasce ao fim da passada que não falhou, e com a marca nada se lê."""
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
    """O nome do «Freestyle» quando ele está no disco; `None` quando não."""
    _maybe_seed_presets()
    with contextlib.suppress(Exception):
        if (profiles_dir() / ARQUIVO_DO_PADRAO).is_file():
            return NOME_DO_PADRAO
    return None


_FREESTYLE_DE_FABRICA_NASCE_LIGADO_MARKER = ".freestyle_de_fabrica_nasce_ligado"


def _impressao_dos_dados(dados: object) -> str:
    """A impressão de um JSON já lido: o canônico, com as chaves em ordem."""
    canonico = json.dumps(dados, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def _impressao_do_asset(asset: Path) -> str | None:
    """A impressão do asset lido como JSON — um empacotador que reformate não a muda."""
    try:
        dados = json.loads(asset.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return _impressao_dos_dados(dados)


def _a_marca_ja_levou(marker: Path, impressao: str | None) -> bool:
    """A marca diz que ESTE asset já foi levado? Marca de antes (`done`) diz que não."""
    try:
        return marker.read_text(encoding="utf-8").strip() == impressao
    except OSError:
        return False


def _a_fabrica_que_a_marca_guarda(marker: Path) -> str | None:
    """A impressão da fábrica entregue antes nesta máquina; `None` sem marca ou com `done`."""
    bruto = _bytes_se_existe(marker)
    guardada = bruto.decode("utf-8", "replace").strip() if bruto is not None else ""
    return guardada if re.fullmatch(r"[0-9a-f]{64}", guardada) else None


def _levar_a_fabrica_nova(
    alvo: Path, asset: Path, directory: Path, fabrica_anterior: str | None = None
) -> tuple[str, Path | None]:
    """O miolo, com os dois locks tomados. Devolve `(desfecho, cópia)`.

    É de fábrica o `freestyle.json` com a impressão da fábrica que a marca guardou (a entregue
    antes aqui) ou igual a uma da tupla, que só serve às marcas de antes da impressão.
    """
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
    """One-shot: a cópia de fábrica ANTIGA do Freestyle vira a de hoje."""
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
    """Diz no journal que uma migração one-shot perdeu o asset que a alimenta."""
    logger.info(
        "migracao_aposentada_sem_asset",
        migracao=migracao,
        arquivo=arquivo,
        motivo="o preset de fábrica foi podado em 26/08/2026",
        efeito="o perfil local fica como está — nada é reescrito",
    )


def _slugs_ocupados(todos: Iterable[Any] | None) -> set[str]:
    """Os slugs que a pasta ocupa: o de cada perfil lido e o de cada arquivo, lido ou não."""
    perfis = load_all_profiles() if todos is None else todos
    return {slugify(x.name) for x in perfis} | {p.stem for p in profiles_dir().glob("*.json")}


def nome_ocupado(base: str, todos: Iterable[Any] | None = None) -> bool:
    """O nome ``base`` já é de um perfil ou de um arquivo da pasta (o ilegível também)?"""
    return slugify(base) in _slugs_ocupados(todos)


def nome_livre(base: str, todos: Iterable[Any] | None = None) -> str:
    """`base`, ou `base 2`, `base 3`…: o primeiro nome que nenhum perfil nem arquivo ocupa.

    O dono único da pergunta «este nome está livre?»: a aba Perfis (duplicar, novo), o
    «Importar» do rodapé e a linha de comando (`profile create|apply|save`, por
    :func:`nome_ocupado`) chamam esta. Ocupa o nome o slug de um perfil lido e o de um arquivo
    da pasta, lido ou não, para o novo nunca cair sobre o que ficou ilegível. `todos` é a leitura
    já feita pelo chamador; sem `todos`, lê o disco.
    """
    usados = _slugs_ocupados(todos)
    if slugify(base) not in usados:
        return base
    n = 2
    while slugify(f"{base} {n}") in usados:
        n += 1
    return f"{base} {n}"


_GEMEO_DE_ARQUIVO = re.compile(r"-\d+$")


def os_gemeos_ganham_nome_proprio(dest_dir: Path | None = None) -> list[str]:
    """Um perfil gravado como `<slug>-N.json` com o `name` de outro ganha nome próprio.

    O «Importar» antigo gravava o repetido assim, e o resto do produto acha o perfil pelo slug
    do `name`: a lista tinha dois «Corrida» e o editor, o «Remover» e o `profile.switch` iam a
    arquivos diferentes. O gêmeo passa a `<nome livre>.json` com o nome dentro e o resto do arquivo
    como estava, o antigo sai, e a passada seguinte não acha mais nada. Devolve os nomes novos.
    """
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
    """One-shot: dá um `match` alcançável ao coop_local que veio VAZIO de fábrica."""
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
    """True quando o coop_local ainda está no estado de fábrica inalcançável."""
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

_PRESETS_DE_JOGO = ("fps", "aventura", "acao", "corrida", "esportes")  # (noqa-acento)

_COOP_LOCAL_APOSENTADO = "coop_local"


def migrate_modo_jogo_nos_presets(dest_dir: Path | None = None) -> list[str]:
    """One-shot: leva `mode` e prioridade novos aos presets JÁ instalados (MODO-01)."""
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
    """O que a migração dos gêneros fez com CADA arquivo — e por quê."""

    movidos: tuple[str, ...] = ()
    do_usuario: tuple[str, ...] = ()
    sem_fabrica: tuple[str, ...] = ()
    ocupados: tuple[str, ...] = ()


def _e_o_estilo_de_fabrica(local: Path, fabrica: Path) -> bool:
    """True quando o arquivo local ainda é o de fábrica — o usuário não o editou."""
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
    """One-shot: os oito gêneros já semeados saem da LISTA, sem sair do disco."""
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
    """As `window_class` quando o `match` é EXATAMENTE um jogo da Steam.

    None em todo o resto — `type` que não é `criteria`, mais de uma classe,
    classe que não é `steam_app_<n>`, ou qualquer outro campo de critério
    preenchido. Um perfil com `process_name` junto é regra que o usuário escreveu, e
    enxugar o que o usuário escreveu é o oposto do pedido.
    """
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


def _e_perfil_de_jogo_intocado(dados: dict[str, object]) -> bool:
    """True quando o perfil de jogo ainda é o molde que a semeadura gerou."""
    classes = _classes_de_jogo_do_match(dados)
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
    """True para o perfil de jogo que a semeadura fez e ninguém mexeu; a prioridade não conta."""
    return _e_perfil_de_jogo_intocado(_payload_do_perfil(profile))


def enxugar_perfis_de_jogo(dest_dir: Path | None = None) -> list[str]:
    """One-shot: o perfil de jogo intocado fica só com nome, id e prioridade."""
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
    """``{chave do controle: mudo}`` que um perfil cru guarda — a peça vence o global."""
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
    """O perfil cru é o asset do mesmo nome, sem nenhum ajuste do usuário?"""
    asset = _seed_source_file(path.name)
    if asset is None:
        return False
    try:
        return bool(dados == json.loads(asset.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def _sem_o_mudo_do_microfone(dados: dict[str, object]) -> dict[str, object]:
    """O perfil cru sem o `muted` do microfone — e só sem ele."""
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
    """Leva o mudo dos perfis ao dono (`maquina.json`), uma vez. Ver o bloco acima."""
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
    """``(nome, comando)`` do perfil que leva o «Meu comando» ao computador, ou ``None``.

    Só vai o do arquivo que o produto lê para aquele nome (o slug do nome): o `nome-2.json` de um
    importado não leva o comando dele.
    """
    from hefesto_dualsense4unix.utils.maquina import chave_do_comando

    nome, comando = dados.get("name"), dados.get(CHAVE_DO_COMANDO_NO_ARQUIVO)
    if not (isinstance(nome, str) and isinstance(comando, str) and comando.strip()):
        return None
    if chave_do_comando(nome) != path.stem:
        return None
    return nome, comando


def migrar_os_comandos_dos_eventos(dest_dir: Path | None = None) -> dict[str, str] | None:
    """Leva ao `maquina.json` o «Meu comando» que os perfis ainda guardam, uma vez.

    O comando que o computador já guarda vence. Todo perfil sai sem o campo, com a versão de
    antes no `.historico`, e o diário diz quantos foram. Devolve ``{nome: comando}`` levado, ou
    ``None`` quando já foi feito ou a gravação no computador falhou (o processo seguinte tenta).
    """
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
    """Regrava o carimbo da ponte que um perfil guardou com o nome de antes de 30/10/2026.

    Só o perfil que ainda tem o nome antigo se toca; o seguinte já não o acha, e a migração
    não precisa de marca.
    """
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
    """Regrava, uma vez, a mira de antes de 06/11 com H = V = o número único na escala nova.

    D-0512-A-MIRA-PARTE-O-GESTO-EM-DUAS-BARRAS: a seção do perfil e a de cada peça passam pela
    mesma tabela da leitura (`schema.mira_antiga_na_forma_nova`), e o que a pessoa sentia não
    muda. A versão de antes vai ao ``.historico``. Sem marca: o perfil já regravado não tem o
    campo antigo, e o que chegar de fora se regrava na partida seguinte.
    """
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


def todo_perfil_no_formato_da_aba_jogar(dest_dir: Path | None = None) -> list[str]:
    """Regrava no formato da aba Jogar o modo de todo perfil que ainda mora num formato antigo.

    A regra é a de ``manager.perfil_no_formato_da_aba_jogar``; só o ``mode`` e a máscara por
    controle mudam, o ``modificado_em`` fica, a versão de antes vai ao ``.historico`` e a
    gravação é atômica, sob a trava do perfil. Sem marca: o perfil já convertido não muda, e o
    que chegar de fora se converte na partida seguinte.
    """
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
    """Semeia de novo quando o `freestyle.json` falta depois da primeira semeadura do processo."""
    try:
        if not (profiles_dir() / ARQUIVO_DO_PADRAO).is_file():
            seed_default_presets()
    except Exception as exc:
        logger.warning("freestyle_nao_renasceu", err=str(exc), err_type=type(exc).__name__)


def _maybe_seed_presets() -> None:
    """Dispara a semeadura uma vez por processo, antes da primeira carga.

    Depois da primeira, o Freestyle que faltar renasce de fábrica na próxima leitura, com o
    serviço em pé: o botão «Modo Freestyle» pede o arquivo no disco.
    """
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
    except Exception as exc:
        logger.warning(
            "presets_seed_failed",
            err=str(exc),
            err_type=type(exc).__name__,
        )


MARCA_DE_SEMEADURA_DE_JOGOS = ".perfis_de_jogo_semeados"

PREFIXO_DA_CHAVE_DE_JANELA = "janela:"

PRIORIDADE_DO_PERFIL_DE_JOGO = 80

INTERVALO_MINIMO_DA_VARREDURA_S = 300.0

REDE_DA_SEMEADURA_S = 6 * 3600.0

SOSSEGO_DA_BIBLIOTECA_S = 10.0

DesfechoDaSemeadura = Literal[
    "criado",
    "ja_tinha_perfil",
    "ja_semeado",
    "nome_ocupado",
    "casa_com_a_loja",
    "sem_slug",
    "sem_endereco",
]

_DESFECHOS_QUE_MARCAM: frozenset[str] = frozenset({"criado", "ja_tinha_perfil"})


@dataclass(frozen=True)
class PerfilSemeado:
    """O que aconteceu com UM jogo na varredura — e por quê."""

    appid: str
    jogo: str
    desfecho: DesfechoDaSemeadura
    arquivo: str = ""
    chave: str = ""

    @property
    def identidade(self) -> str:
        """A linha da marca deste jogo — `appid`, ou ``janela:<classe>``."""
        return _identidade(self.appid, self.chave)


@dataclass(frozen=True)
class ResultadoDaSemeadura:
    """O relatório inteiro de uma varredura."""

    linhas: tuple[PerfilSemeado, ...] = ()
    criados: tuple[str, ...] = ()
    avisos_da_loja: tuple[tuple[str, str, tuple[str, ...]], ...] = ()

    def por_desfecho(self, desfecho: str) -> tuple[PerfilSemeado, ...]:
        """As linhas de um desfecho — o que os testes e a tela perguntam."""
        return tuple(linha for linha in self.linhas if linha.desfecho == desfecho)


_ultima_varredura_de_jogos: float | None = None
_assinatura_da_biblioteca_vista: tuple[object, ...] | None = None
_mudanca_pendente: tuple[tuple[object, ...], float] | None = None


def _caminho_da_marca(directory: Path) -> Path:
    return directory / MARCA_DE_SEMEADURA_DE_JOGOS


def _identidade(appid: str, chave: str) -> str:
    """A identidade de UM jogo na marca — e as duas formas não se confundem.

    O dono ÚNICO da forma: a janela ``steam_app_<N>`` é o jogo do appid
    ``<N>`` (a mesma identidade que o perfil dele grava), e nenhum chamador
    converte por conta própria.
    """
    if appid.strip():
        return appid.strip()
    da_steam = steam_appid_from_wm_class(chave)
    if da_steam is not None:
        return str(da_steam)
    if chave.strip():
        return f"{PREFIXO_DA_CHAVE_DE_JANELA}{chave.strip().casefold()}"
    return ""


def _identidade_valida(identidade: str) -> bool:
    """A linha da marca é uma das duas formas conhecidas?"""
    if identidade.isdigit():
        return True
    return (
        identidade.startswith(PREFIXO_DA_CHAVE_DE_JANELA)
        and len(identidade) > len(PREFIXO_DA_CHAVE_DE_JANELA)
    )


def _linhas_da_marca(marca: Path) -> list[tuple[str, str]]:
    """``[(identidade, arquivo)]`` da marca. Ausente/ilegível = vazio."""
    return _linhas_da_marca_do_texto(_texto_da_marca(marca))


def _texto_da_marca(marca: Path) -> str:
    """O texto da marca; ausente ou ilegível é a marca vazia."""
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
    """As `wm_class` de jogo que a marca já conhece — sem a Steam."""
    directory = dest_dir if dest_dir is not None else profiles_dir()
    return [
        identidade[len(PREFIXO_DA_CHAVE_DE_JANELA) :]
        for identidade, _ in _linhas_da_marca(_caminho_da_marca(directory))
        if identidade.startswith(PREFIXO_DA_CHAVE_DE_JANELA)
    ]


def perfis_de_jogo_semeados(dest_dir: Path | None = None) -> dict[str, str]:
    """``{identidade: arquivo}`` do que o PRODUTO criou — nunca do que é do usuário."""
    directory = dest_dir if dest_dir is not None else profiles_dir()
    return {
        identidade: arquivo
        for identidade, arquivo in _linhas_da_marca(_caminho_da_marca(directory))
        if arquivo
    }


def _dados_crus_do_perfil(path: Path) -> dict[str, object] | None:
    """O JSON do perfil sem validar pelo schema. None se não der para ler."""
    try:
        dados = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return dados if isinstance(dados, dict) else None


def _classes_do_match(dados: dict[str, object]) -> list[str]:
    """As `window_class` declaradas no `match` cru. Formato torto = lista vazia."""
    match = dados.get("match")
    if not isinstance(match, dict):
        return []
    classes = match.get("window_class")
    if not isinstance(classes, list):
        return []
    return [c for c in classes if isinstance(c, str)]


def _donos_dos_jogos(directory: Path) -> dict[str, str]:
    """``{identidade: arquivo}`` de TODO jogo que já tem perfil no diretório."""
    donos: dict[str, str] = {}
    for path in sorted(directory.glob("*.json")):
        dados = _dados_crus_do_perfil(path)
        if dados is None:
            continue
        for classe in _classes_do_match(dados):
            identidade = _identidade("", classe)
            if identidade:
                donos.setdefault(identidade, path.name)
    return donos


def perfis_que_casam_com_o_cliente_steam(
    dest_dir: Path | None = None,
) -> list[tuple[str, str, tuple[str, ...]]]:
    """``[(arquivo, nome, classes)]`` dos perfis que casam com a LOJA."""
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
    """As `window_class` do perfil semeado. UMA, e é o endereço do jogo."""
    return [f"steam_app_{appid}"]


def classes_do_perfil_do_jogo_de_lancador(chave: str) -> list[str]:
    """As `window_class` do perfil semeado para um jogo de LANÇADOR.

    UMA, e é a `wm_class` que a janela do jogo anuncia — ``gotg.exe``, o
    basename do `install.executable` do Heroic. É a MESMA forma que o botão
    «Detectar» grava (a sexta forma do `simple_match`, ``"janela"``) e a mesma
    que `MatchCriteria(window_class=[…])` compara sem caixa.

    **A CAIXA VAI COMO VEIO DO DISCO, sem `.casefold()`**, e é a mesma decisão
    do `simple_match.from_simple_choice`: quem compara sem caixa é o matcher do
    esquema, não quem escreve a regra. Minúsculas só na IDENTIDADE da marca
    (`_identidade`), que é chave de dicionário e não regra.
    """
    return [chave.strip()]


def _classes_do_perfil(jogo: JogoLocal) -> list[str]:
    """O `match` que serve a ESTE jogo — a Steam por appid, o resto por janela."""
    if jogo.appid.strip():
        return classes_do_perfil_do_jogo(jogo.appid)
    return classes_do_perfil_do_jogo_de_lancador(jogo.chave)


def _perfil_do_jogo(jogo: JogoLocal) -> Profile:
    """O perfil que nasce para um jogo — e SÓ o que o pedido manda."""
    return Profile(
        name=jogo.nome,
        match=MatchCriteria(window_class=_classes_do_perfil(jogo)),
        priority=PRIORIDADE_DO_PERFIL_DE_JOGO,
        criado_em=_agora_local(),
    )


def _payload_do_perfil_de_jogo(profile: Profile) -> dict[str, object]:
    """O que vai para o disco quando um perfil de JOGO nasce: nome, id, prioridade, datas."""
    payload = _payload_do_perfil(profile)
    return {k: payload[k] for k in (*CHAVES_DO_PERFIL_DE_JOGO, *CHAVES_DAS_DATAS) if k in payload}


def _agora_local() -> str:
    """A hora local em ISO 8601, ao segundo, com o fuso."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _datas_do_arquivo(bruto: bytes) -> tuple[str | None, str | None]:
    """`(criado_em, modificado_em)` que o arquivo já tem; ilegível ou ausente é None."""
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
    """O perfil com as duas datas no que o salvar vai gravar.

    Arquivo novo nasce com `criado_em`. Arquivo que já existia guarda as datas dele; a
    `modificado_em` só vira agora no gesto do usuário e quando o conteúdo de fato muda.
    """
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
    """Grava o JSON SÓ se `alvo` ainda não existe. ``True`` = gravou."""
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
    """Os cartões da aba 07 com «Cada jogo ganha o seu perfil» desligado no ``maquina.json``."""
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina

    try:
        escolha = carregar_maquina().perfil_por_jogo
    except Exception as exc:
        logger.warning("perfil_por_jogo_ilegivel", err=str(exc))
        return frozenset()
    return frozenset(chave for chave, ligado in escolha.items() if not ligado)


def _so_os_de_lancador_com_perfil(jogos: Sequence[JogoLocal]) -> list[JogoLocal]:
    """Tira os jogos do lançador desligado; eles não entram na marca, e religar os semeia."""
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
    """Cria um perfil para cada jogo INSTALADO que ainda não tem — venha de onde vier."""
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
        _esquecer_os_jogos_que_sairam(marca, fontes)
        ja_processados = {identidade for identidade, _ in _linhas_da_marca(marca)}
        donos = _donos_dos_jogos(directory)
        ocupados = {p.name for p in directory.glob("*.json")}
        novas: list[tuple[str, str]] = []
        for jogo in sorted(jogos, key=lambda j: (j.nome.casefold(), j.appid, j.chave)):
            linha = _semear_um_jogo(jogo, directory, ja_processados, donos, ocupados)
            linhas.append(linha)
            if linha.desfecho == "criado":
                criados.append(linha.arquivo)
                ocupados.add(linha.arquivo)
                donos[linha.identidade] = linha.arquivo
            if linha.desfecho in _DESFECHOS_QUE_MARCAM:
                novas.append(
                    (
                        linha.identidade,
                        linha.arquivo if linha.desfecho == "criado" else "",
                    )
                )
        if novas or not marca.exists():
            with marca.open("a", encoding="utf-8") as fh:
                for identidade, arquivo in novas:
                    fh.write(f"{identidade}\t{arquivo}\n")

    _declarar_as_classes_de_jogo(directory, jogos)
    avisos = perfis_que_casam_com_o_cliente_steam(directory)
    _relatar_semeadura(linhas, criados, avisos)
    return ResultadoDaSemeadura(
        linhas=tuple(linhas), criados=tuple(criados), avisos_da_loja=tuple(avisos)
    )


@dataclass(frozen=True)
class _FontesLidas:
    """O que a varredura leu inteiro: só a fonte lida esquece a linha do jogo que saiu da fonte.

    ``presentes`` são as identidades achadas em qualquer fonte, antes de tirar o lançador
    desligado. A ``janela:<classe>`` se esquece só com ``janelas_lidas``; a linha numérica, só
    com as duas lidas, porque o jogo de lançador que anuncia ``steam_app_<N>`` também é ``<N>``.
    """

    presentes: frozenset[str] = frozenset()
    steam_lida: bool = False
    janelas_lidas: bool = False


def _ler_as_fontes_dos_jogos(home: Path | None) -> tuple[list[JogoLocal], _FontesLidas]:
    """Os jogos instalados de toda fonte, e o que cada fonte deixou saber de si."""
    from hefesto_dualsense4unix.integrations.jogos_locais import (
        appids_instalados_na_steam,
        jogos_da_biblioteca_steam,
        leitura_das_janelas,
    )

    pastas = None if home is None else [Path(home) / ".local/share/applications"]
    da_steam = jogos_da_biblioteca_steam(home)
    janelas = leitura_das_janelas(home, pastas)
    manifestos = appids_instalados_na_steam(home)
    jogos = [*da_steam, *janelas.jogos]
    presentes = {_identidade(j.appid, j.chave) for j in jogos} | set(manifestos or ())
    return jogos, _FontesLidas(
        frozenset(presentes) - {""}, manifestos is not None, janelas.lida
    )


def _esquecer_os_jogos_que_sairam(marca: Path, fontes: _FontesLidas) -> None:
    """Tira da marca a linha do jogo que saiu de uma fonte lida inteira; chamar sob a trava."""
    bruto = _texto_da_marca(marca)
    if not bruto:
        return
    ficam: list[str] = []
    esquecidas: list[str] = []
    for linha in bruto.splitlines():
        lidas = _linhas_da_marca_do_texto(linha)
        identidade = lidas[0][0] if lidas else ""
        da_janela = identidade.startswith(PREFIXO_DA_CHAVE_DE_JANELA)
        lida = fontes.janelas_lidas and (da_janela or fontes.steam_lida)
        if identidade and lida and identidade not in fontes.presentes:
            if identidade not in esquecidas:
                esquecidas.append(identidade)
            continue
        ficam.append(linha)
    if not esquecidas:
        return
    _gravar_a_marca(marca, ficam)
    for identidade in esquecidas:
        if identidade.startswith(PREFIXO_DA_CHAVE_DE_JANELA):
            logger.info(
                "perfil_de_jogo_esquecido_na_marca",
                classe=identidade[len(PREFIXO_DA_CHAVE_DE_JANELA) :],
            )
        else:
            logger.info("perfil_de_jogo_esquecido_na_marca", appid=identidade)


def _gravar_a_marca(marca: Path, linhas: Sequence[str]) -> None:
    """Regrava a marca inteira de uma vez: quem lê vê a velha ou a nova, nunca a metade."""
    escrever_inteiro(marca, "".join(f"{linha}\n" for linha in linhas))


def _declarar_as_classes_de_jogo(
    directory: Path, jogos: Sequence[JogoLocal]
) -> None:
    """Diz ao esquema QUAIS `wm_class` de fora da Steam são de jogo."""
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.profiles.schema import registrar_classes_de_jogo

        da_biblioteca = [j.chave for j in jogos if not j.appid.strip() and j.chave]
        registrar_classes_de_jogo(
            [*da_biblioteca, *classes_de_jogo_da_marca(dest_dir=directory)]
        )


def _semear_um_jogo(
    jogo: JogoLocal,
    directory: Path,
    ja_processados: set[str],
    donos: dict[str, str],
    ocupados: set[str],
) -> PerfilSemeado:
    """A decisão de UM jogo. Ver `semear_perfis_dos_jogos` para as recusas."""
    identidade = _identidade(jogo.appid, jogo.chave)
    if not identidade:
        return PerfilSemeado(jogo.appid, jogo.nome, "sem_endereco", "", jogo.chave)
    if identidade in ja_processados:
        return PerfilSemeado(
            jogo.appid, jogo.nome, "ja_semeado", donos.get(identidade, ""), jogo.chave
        )
    dono = donos.get(identidade)
    if dono is not None:
        return PerfilSemeado(jogo.appid, jogo.nome, "ja_tinha_perfil", dono, jogo.chave)
    try:
        slug = slugify(jogo.nome)
    except ValueError:
        return PerfilSemeado(jogo.appid, jogo.nome, "sem_slug", "", jogo.chave)
    arquivo = f"{slug}.json"
    if arquivo in ocupados:
        return PerfilSemeado(jogo.appid, jogo.nome, "nome_ocupado", arquivo, jogo.chave)
    if any(e_janela_do_cliente_steam(c) for c in _classes_do_perfil(jogo)):
        return PerfilSemeado(
            jogo.appid, jogo.nome, "casa_com_a_loja", arquivo, jogo.chave
        )
    perfil = _perfil_do_jogo(jogo)
    if not _gravar_sem_pisar(directory / arquivo, _payload_do_perfil_de_jogo(perfil)):
        return PerfilSemeado(jogo.appid, jogo.nome, "nome_ocupado", arquivo, jogo.chave)
    return PerfilSemeado(jogo.appid, jogo.nome, "criado", arquivo, jogo.chave)


def _relatar_semeadura(
    linhas: Sequence[PerfilSemeado],
    criados: Sequence[str],
    avisos: Sequence[tuple[str, str, tuple[str, ...]]],
) -> None:
    """Diz o que a varredura fez — inclusive quando não fez nada de novo."""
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
    """Na janela, a semeadura dos jogos corre num fio próprio e a leitura não a espera."""
    _SEMEAR_EM_FUNDO[0] = ligado


def _talvez_semear_jogos() -> None:
    """O gatilho automático: barato quando nada mudou, best-effort sempre.

    No laço do serviço não semeia: quem anda a semeadura ali é o passo fora do laço da troca
    automática (`AutoSwitcher._ler_fora_do_laco`). Vale para toda leitura de perfil feita no laço,
    a varredura e a carga do perfil que a troca ativa. Com o dono do evento, pelo evento.
    """
    global _ultima_varredura_de_jogos
    if os.environ.get(SEED_SKIP_ENV_VAR) == "1" or _no_laco_do_servico():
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
    """Semeia na subida, no jogo que entra ou sai (depois do sossego) e na rede de 6 h."""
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
    """O instante (``time.monotonic``) em que a semeadura pendente vence; None = nenhuma."""
    if _mudanca_pendente is None:
        return None
    return _mudanca_pendente[1] + SOSSEGO_DA_BIBLIOTECA_S


def _semear_os_jogos_se_a_biblioteca_mudou() -> None:
    """A biblioteca mudou: semeia e reaponta com uma leitura do censo só; best-effort sempre."""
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
    """O desfecho da ponte de UM jogo; `steam_input` é para quem chama pôr na lista de exceções."""

    appid: str
    desfecho: DesfechoDaPonteDaComunidade
    arquivo: str = ""
    motivo: str = ""
    steam_input: bool = False


def _o_perfil_so_tem_o_que_a_semeadura_escreveu(dados: dict[str, object]) -> bool:
    """O `match` é UM jogo da Steam, e o resto é só nome, prioridade e datas, ou o molde inteiro."""
    if _classes_de_jogo_do_match(dados) is None:
        return False
    return all(k in CHAVES_DO_PERFIL_DE_JOGO or k in CHAVES_DAS_DATAS for k in dados) or (
        _e_perfil_de_jogo_intocado(dados)
    )


def _perfis_do_jogo(directory: Path, appid: str) -> list[str]:
    """Os arquivos da pasta cujo `match` cita a janela do jogo, em ordem."""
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
    """O desfecho que barra a comunidade no perfil do jogo; `None` quando o perfil a aceita."""
    if dados is None:
        return PonteDaComunidade(appid, "ja_tem_perfil", arquivo, "o arquivo não se lê")
    if dados.get("mode") is not None or dados.get("ponte") is not None:
        return PonteDaComunidade(appid, "ja_tem_ponte", arquivo)
    if not _o_perfil_so_tem_o_que_a_semeadura_escreveu(dados):
        return PonteDaComunidade(appid, "ja_tem_perfil", arquivo)
    return None


def o_que_barra_a_comunidade(appid: str, dest_dir: Path | None = None) -> PonteDaComunidade | None:
    """O desfecho que barra o perfil de fora neste jogo, só lendo o disco; `None` se ele cabe."""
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
    """Põe o que a comunidade traz no perfil de fábrica do jogo; devolve o que barra, ou `None`."""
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
    """`base`, `base 2`… que nenhum arquivo da pasta ocupa; vazio quando o nome não vira arquivo."""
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
    """O `mode` da ponte e as seções de jogo (gatilho, troca de botões, mira) fora do molde."""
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
    """O nome que a biblioteca daqui dá ao appid; o de fora só para o jogo fora da biblioteca."""
    from hefesto_dualsense4unix.integrations.steam_launch_options import nome_do_appid

    try:
        return nome_do_appid(appid, home) or de_fora
    except OSError:
        return de_fora


def aplicar_a_ponte_da_comunidade(
    dados: object, dest_dir: Path | None = None, *, home: Path | None = None
) -> PonteDaComunidade:
    """Leva ao jogo o perfil da comunidade SÓ quando o jogo não tem escolha aqui.

    D-3011-A-PONTE-DA-COMUNIDADE-SO-ENTRA-EM-JOGO-SEM-PERFIL-OU-COM-O-PERFIL-DE-FABRICA. Entram o
    `mode` da ponte e as :data:`SECOES_DA_COMUNIDADE`; o carimbo `ponte` não se grava.
    """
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
    """Conserta os perfis que nasceram com o basename do `.exe` como janela.

    **A QUEIXA, 21/09/2026:** *"GUARDIÃES DA GALAXIA ABERTO E AO INVÉS DE
    IDENTIFICAR ID DO JOGO AUTOMATICAMENTE COMO É NA STEAM NÃO OCORRRE ISSO E
    POR CONSEQUENCIA O HEFESTO NÃO É IDENTIFICADO E NÃO FUNCIONA LÁ."*

    O perfil do usuário tinha ``window_class: ["jogo.exe"]`` — a derivação que a
    LANCADOR-AGNOSTICO-01 derrubou. A janela do jogo anuncia
    ``steam_app_9900010``, e a regra nunca casava: nenhum perfil ativava e
    nenhuma feature chegava ao jogo.

    Curar a origem faz o PRÓXIMO perfil nascer certo. Este consertos os que já
    estão no disco — sem o qual a cura chegaria só para quem instalasse o
    produto do zero.

    **AS TRÊS GUARDAS, e todas são de não-atropelar:**

    1. **Só uma entrada, e termina em `.exe`.** Um `.exe` vai por
       Proton/wine em qualquer lançador, e nesse caminho quem nomeia a janela é
       o Proton — a única forma que a derivação produzia. Regra com duas
       entradas, ou com uma que não seja `.exe`, é escolha de alguém.
    2. **O censo tem de RECONHECER o executável**, pelo basename, num jogo que
       hoje tem chave. Sem isso não há para onde reapontar, e chutar seria
       repetir o defeito que esta função conserta.
    3. **A chave nova tem de ser diferente.** Regravar um perfil idêntico troca
       a data do arquivo por nada — a mesma guarda do `_lembrar_do_som`.

    **LÊ OS ARQUIVOS, E NÃO `load_all_profiles()` — e a razão é reentrância.**
    Quem chama esta função é `_talvez_semear_jogos`, que é chamado DE DENTRO de
    `load_all_profiles`. Voltar por lá reentra no semeador de presets
    (`_maybe_seed_presets`) no meio de uma varredura — medido em 21/09: um
    `personalizado.json` nascia no disco durante o conserto, fora de hora e sem
    ninguém ter pedido. A leitura direta faz exatamente o que esta função
    precisa e não acorda mais nada.

    Devolve os nomes dos perfis consertados. NUNCA LEVANTA: quem chama é o laço
    do daemon.
    """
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
    """Resolve filename a partir de slug direto ou de Profile."""
    if isinstance(identifier, Profile):
        return profiles_dir(ensure=True) / f"{slugify(identifier.name)}.json"
    _reject_traversal(identifier)
    return profiles_dir(ensure=True) / f"{identifier}.json"


_INVALIDOS_JA_AVISADOS: dict[str, tuple[int, int]] = {}
_INVALIDOS_TRAVA = threading.Lock()


def _avisa_perfil_invalido(path: Path, exc: BaseException) -> None:
    """O `profile_invalid` no diário: uma vez por arquivo, e de novo quando ele muda."""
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
    """A base de cada perfil por fio: a leitura de outro fio não esconde a gravação de fora."""

    def __init__(self) -> None:
        self.por_arquivo: dict[str, tuple[_Assinatura, dict[str, Any]]] = {}


_BASES_LIDAS = _BasesDoFio()


def _assinatura(estado: os.stat_result) -> _Assinatura:
    return estado.st_ino, estado.st_mtime_ns, estado.st_size


def _guardar_a_base(path: Path, assinatura: _Assinatura, cru: dict[str, Any]) -> None:
    """O que este fio leu ou gravou por último em ``path``, com a assinatura do arquivo."""
    _BASES_LIDAS.por_arquivo[os.path.realpath(path)] = (assinatura, cru)


def _ler_o_cru(path: Path) -> dict[str, Any]:
    """O JSON do perfil, sem trava, e a base dele guardada com a assinatura do mesmo arquivo."""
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
    """O filho de ``pai`` no ``passo``, ou ``_SEM_FILHO`` (o passo é só a etiqueta da união)."""
    if isinstance(pai, dict):
        return pai.get(passo, _SEM_FILHO)
    if isinstance(pai, list) and isinstance(passo, int) and 0 <= passo < len(pai):
        return pai[passo]
    return _SEM_FILHO


def _tira_o_campo(cru: dict[str, Any], caminho: tuple[int | str, ...]) -> str | None:
    """Tira de ``cru`` o campo que o erro aponta; devolve o caminho, ou None se não achou.

    O ``loc`` do pydantic traz também a etiqueta da união (``match.criteria.campo``): o passo
    que não existe no dado é só etiqueta e se pula.
    """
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
    """O perfil lido do disco: a gravação é estrita e a leitura é tolerante.

    O campo que esta versão não conhece sai com aviso e o resto vale; a ``priority`` fora de
    0-200 se grampeia com aviso; a ``version`` maior que a conhecida levanta
    ``PerfilDeVersaoMaisNovaError`` (o arquivo fica fora da seleção, e o disco não muda). O que
    sobra de erro depois disso sobe como ``ValidationError``. Nada aqui grava o arquivo.
    """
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
    """Um perfil que esta versão não lê: o nome, o arquivo e o formato em que foi gravado."""

    nome: str
    arquivo: str
    versao: int


def perfis_de_versao_mais_nova() -> list[PerfilDeVersaoMaisNova]:
    """Os perfis da pasta gravados por uma versão mais nova: fora da seleção, mas à vista."""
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
    """Um arquivo da pasta de perfis que não abre como perfil: o arquivo e o motivo em uma frase."""

    arquivo: str
    motivo: str


def frase_do_perfil_ilegivel(exc: BaseException) -> str:
    """O motivo de um perfil não abrir, em uma frase: o mesmo na lista, no doctor e nos comandos."""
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
    """Os arquivos da pasta que não abrem como perfil, com o motivo (sem os de versão mais nova)."""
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
    """O ``disco`` com o que mudou de ``base`` para ``novo``, campo a campo, em profundidade."""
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
    """O perfil inteiro de quem leu antes de outro processo gravar, refeito sobre o disco.

    A base é o que este fio leu ou gravou por último em ``path``; se a assinatura (inode,
    mtime e tamanho) do arquivo mudou desde então, só o que mudou da base para ``profile`` vai
    por cima do que está no disco. Sob a trava do perfil.
    """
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
    """O dono do ciclo ler-mudar-gravar do perfil: relê do disco, aplica e grava sob a trava.

    A trava é a do arquivo, entre processos: o serviço e a janela não perdem o que o outro
    gravou. `mudar` devolve `(None, extra)` quando não há o que gravar. Lê e grava o disco: o
    laço do serviço a chama por `asyncio.to_thread`. Devolve o perfil que vale, se gravou e o
    `extra`.
    """
    _reject_traversal(nome)
    _maybe_seed_presets()
    _talvez_semear_jogos()
    alvo = _arquivo_para_carregar(nome)
    with _trava_do_perfil(alvo):
        perfil = perfil_do_cru(_ler_o_cru(alvo))
        novo, extra = mudar(perfil)
        if novo is None:
            return perfil, False, extra
        save_profile(novo)
    return novo, True, extra


def _trava_da_leitura(path: Path) -> contextlib.AbstractContextManager[object]:
    """A trava de quem LÊ o perfil: no laço asyncio, nenhuma.

    A gravação é atômica (``escrever_inteiro``), então a leitura sem trava vê o arquivo
    inteiro, o velho ou o novo. O laço que espera o ``FileLock`` de outro processo para
    a entrada, a saída, a luz e o IPC de todos os controles.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return FileLock(str(_lock_path(path)))
    return contextlib.nullcontext()


def arquivo_do_perfil(identifier: str, directory: Path | None = None) -> Path | None:
    """O ARQUIVO que `load_profile(identifier)` lê, ou ``None`` quando não há."""
    _reject_traversal(identifier)
    pasta = profiles_dir() if directory is None else directory
    direct = pasta / f"{identifier}.json"
    if not direct.resolve().is_relative_to(pasta.resolve()):
        raise ValueError("identifier de perfil escapa do diretório de perfis")
    if direct.exists():
        return direct

    try:
        slug = slugify(identifier)
    except ValueError:
        return None

    slugged = pasta / f"{slug}.json"
    if slugged.exists():
        return slugged

    for path in sorted(pasta.glob("*.json")):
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
    """Carrega perfil por slug direto ou por display name."""
    _reject_traversal(identifier)
    _maybe_seed_presets()
    _talvez_semear_jogos()
    return _read_profile(_arquivo_para_carregar(identifier))


def pastas_do_perfil_que_vale() -> tuple[str, ...]:
    """As pastas de onde o perfil que vale se lê: os perfis e a configuração (o computador)."""
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir

    return (str(profiles_dir()), str(config_dir()))


def perfil_em_disco(identifier: str, *, copiar: bool = False) -> Profile | None:
    """O perfil NO ARQUIVO agora, sem semear nem varrer; a instância guardada (só se lê)."""
    try:
        alvo = profiles_dir(ensure=True) / f"{slugify(identifier)}.json"
    except ValueError:
        return None
    if not alvo.exists():
        return None
    try:
        if _ode.armado() or _LEITURA_LIGADA_PELO_PROCESSO:
            return _PERFIS_PELA_ASSINATURA.ler(
                alvo, trava=partial(_trava_da_leitura, alvo), copiar=copiar)
        return _read_profile(alvo)
    except _PROFILE_DECODE_ERRORS as exc:
        _avisa_perfil_invalido(alvo, exc)
        return None


def _decodificar_o_perfil(path: Path) -> Profile:
    """O perfil do arquivo, lido e validado (a exceção de decodificação sobe)."""
    return perfil_do_cru(json.loads(path.read_text(encoding="utf-8")))


_PERFIS_PELA_ASSINATURA: LeituraPelaAssinatura[Profile] = LeituraPelaAssinatura(
    _decodificar_o_perfil, copiar=lambda perfil: perfil.model_copy(deep=True)
)
_ode.ao_desarmar(_PERFIS_PELA_ASSINATURA.esquecer)

_LEITURA_LIGADA_PELO_PROCESSO = False


def ligar_a_leitura_pela_assinatura() -> None:
    """Liga a leitura dos perfis pela assinatura neste processo (a janela, ao subir)."""
    global _LEITURA_LIGADA_PELO_PROCESSO
    _LEITURA_LIGADA_PELO_PROCESSO = True


def desligar_a_leitura_pela_assinatura() -> None:
    """Desliga a leitura pela assinatura e esquece o guardado (a janela, ao sair)."""
    global _LEITURA_LIGADA_PELO_PROCESSO
    _LEITURA_LIGADA_PELO_PROCESSO = False
    _PERFIS_PELA_ASSINATURA.esquecer()


def load_all_profiles() -> list[Profile]:
    """Lê todos os perfis JSON do diretório, pulando os inválidos com warning."""
    _maybe_seed_presets()
    _talvez_semear_jogos()
    return _ler_todos_os_perfis(copiar=True)


_PERFIS_DESTE_CONTEXTO: ContextVar[list[Profile] | None] = ContextVar(
    "perfis_lidos", default=None)


@contextlib.contextmanager
def com_os_perfis_lidos(perfis: list[Profile] | None) -> Iterator[None]:
    """Neste contexto, `perfis_para_consulta` responde `perfis` e não vai ao disco."""
    marca = _PERFIS_DESTE_CONTEXTO.set(perfis)
    try:
        yield
    finally:
        _PERFIS_DESTE_CONTEXTO.reset(marca)


def perfis_para_consulta() -> list[Profile]:
    """Os perfis para quem só os CONSULTA (a escolha pela janela), sem cópia profunda.

    Pela assinatura, cada perfil devolvido é o próprio guardado da leitura: quem o recebe não o
    edita, e copia o que for usar (a escolha copia só o perfil escolhido). Fora da leitura pela
    assinatura, cada chamada lê do disco, como o :func:`load_all_profiles`.
    """
    lidos = _PERFIS_DESTE_CONTEXTO.get()
    if lidos is not None:
        return lidos
    _maybe_seed_presets()
    _talvez_semear_jogos()
    pasta = str(profiles_dir(ensure=True))
    ficha = _a_ficha_da_pasta_dos_perfis(pasta)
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


def _no_laco_do_servico() -> bool:
    """Esta leitura corre no laço asyncio do serviço (o do pad virtual de P1 a P4)?"""
    if not _ode.armado():
        return False
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _ler_todos_os_perfis(*, copiar: bool) -> list[Profile]:
    """O miolo das duas leituras, depois das semeaduras que cada porta dispara."""
    directory = profiles_dir(ensure=True)
    profiles: list[Profile] = []
    pela_assinatura = _ode.armado() or _LEITURA_LIGADA_PELO_PROCESSO
    vistos: list[str] = []
    for path in sorted(directory.glob("*.json")):
        try:
            if pela_assinatura:
                vistos.append(str(path))
                profiles.append(_PERFIS_PELA_ASSINATURA.ler(
                    path, trava=partial(_trava_da_leitura, path), copiar=copiar))
                continue
            with _trava_da_leitura(path):
                raw = json.loads(path.read_text(encoding="utf-8"))
            profiles.append(perfil_do_cru(raw))
        except _PROFILE_DECODE_ERRORS as exc:
            _avisa_perfil_invalido(path, exc)
            continue
    if pela_assinatura:
        _PERFIS_PELA_ASSINATURA.manter_so(vistos)
    return profiles


def audit_profiles() -> list[tuple[str, str]]:
    """Valida todos os perfis sem carregá-los para uso, coletando os inválidos."""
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


_SECOES_OPCIONAIS_OMITIDAS_QUANDO_NONE: tuple[str, ...] = (
    "speaker",
    "mouse",
    "mic",
    "mode",
    "key_bindings",
    "teclado_emulado",
    "teclado_so_no_jogo",
    "teclado_sempre",
    "tabela_no_jogo",
    "button_actions",
)


_SECOES_DE_TOPO_QUE_NASCEM_DENSAS: tuple[str, ...] = (
    "name",
    "version",
    "match",
    "priority",
    "triggers",
    "leds",
    "rumble",
    "suppress_desktop_emulation",
)


def _secoes_de_topo_omitidas_quando_none(payload: dict[str, object]) -> tuple[str, ...]:
    """As chaves de topo que saem do arquivo — DERIVADAS, não listadas."""
    return tuple(nome for nome, valor in payload.items() if valor is None)


HISTORICO_DIR_NAME = ".historico"

HISTORICO_MAX_VERSOES = 10

HISTORICO_DIAS = 14

HISTORICO_SEMANA_DIAS = 7

HISTORICO_TETO_POR_PERFIL = 500

def historico_dir(slug: str, *, ensure: bool = False) -> Path:
    """Diretório do histórico de UM perfil: ``profiles/.historico/<slug>/``."""
    _reject_traversal(slug)
    destino = profiles_dir(ensure=ensure) / HISTORICO_DIR_NAME / slug
    if ensure:
        destino.mkdir(parents=True, exist_ok=True)
    return destino


def _carimbo_de_versao() -> str:
    """Carimbo ordenável lexicograficamente: ``20260805T031500_123456``."""
    return datetime.now().strftime("%Y%m%dT%H%M%S_%f")


def listar_historico(identifier: str) -> list[Path]:
    """Versões guardadas de um perfil, da MAIS ANTIGA para a mais recente."""
    slug = _slug_para_historico(identifier)
    destino = historico_dir(slug)
    if not destino.is_dir():
        return []
    return sorted(destino.glob("*.json"))


def _slug_para_historico(identifier: str) -> str:
    """Resolve o identifier para o slug que nomeia o arquivo do perfil."""
    _reject_traversal(identifier)
    raiz = profiles_dir() / HISTORICO_DIR_NAME
    if (raiz / identifier).is_dir():
        return identifier
    try:
        return slugify(identifier)
    except ValueError:
        return identifier


def _as_primeiras_de_cada_dia(versoes: list[Path], dias: int) -> set[Path]:
    """A primeira versão de cada um dos `dias` mais novos que têm gravação."""
    primeiras: dict[str, Path] = {}
    for versao in versoes:
        dia = versao.name[:8]
        if dia.isdigit() and len(dia) == 8:
            primeiras.setdefault(dia, versao)
    return {primeiras[dia] for dia in sorted(primeiras)[-dias:]} if dias > 0 else set()


_CARIMBO_DO_NOME = re.compile(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})")


def _o_instante_da_versao(versao: Path) -> datetime | None:
    """O instante que o carimbo do nome conta, ou None se o nome não é um carimbo.

    O carimbo se confere na porta, campo a campo, antes de virar data: um nome
    fora da forma de :func:`_carimbo_de_versao` não chega ao construtor.
    """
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
    """Toda versão dos últimos `dias` dias, contados da MAIS NOVA do histórico.

    O relógio é o da própria pasta: a poda roda logo depois de arquivar, então
    a mais nova é o «agora» — e a régua não depende da hora da máquina.
    """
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
    """Apaga as versões fora de: as `manter` mais novas, a primeira de cada dia, a semana.

    A semana inteira entra até o `teto` por perfil (as mais velhas do perfil saem
    primeiro); as `manter` mais novas e as primeiras do dia nunca saem.
    """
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
    """Guarda os BYTES da versão atual do perfil no histórico."""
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
    """Conteúdo bruto do alvo, ou None quando o perfil ainda não existe."""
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
    """(discriminador do `match`, `priority`) do que está NO DISCO agora."""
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
    """Quem é o processo que está gravando — ``hefesto-gui``, ``pytest``..."""
    try:
        nome = Path(sys.argv[0]).name
    except (IndexError, ValueError):  # pragma: no cover
        nome = ""
    return nome or "desconhecida"


def _payload_do_perfil(profile: Profile) -> dict[str, object]:
    """O DICIONÁRIO que vai para o disco — as regras de omissão num lugar só."""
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
    """16 hex do sha256 (nunca 12: é a forma de endereço que os portões leem)."""
    return hashlib.sha256(bruto).hexdigest()[:16] if bruto is not None else None


def _o_valor_na_linha(chave: str, valor: object) -> str | None:
    """O valor que entra na linha, ou None quando só o CAMINHO deve entrar.

    Número, booleano e cadeia curta de uma palavra entram; nome e texto livre
    (e lista, e seção inteira) entram só como caminho.
    """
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
    """Cada folha (caminho, antes, depois) em que os dois JSON divergem."""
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
    """As folhas que diferem entre o que ESTÁ no disco e o que vai para ele.

    `caminho.pontilhado:antes->depois` para número, booleano e cadeia curta; nome
    e texto livre só pelo caminho. A chave de controle e todo valor passam pela
    máscara da casa. Teto de `_FOLHAS_NA_LINHA`, e `+N` para o resto. Vazio
    quando nada mudou, quando o perfil nasce e quando o disco não era legível
    (esse caso diz `ilegivel`).
    """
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
    """Os bytes que `_atomic_write_json` grava — o mesmo texto, sem escrever."""
    return (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def save_profile(
    profile: Profile, *, origem: str | None = None, enxuto: bool = False
) -> Path:
    """Grava perfil em `<slugify(profile.name)>.json` de forma atômica.

    Não arquiva a versão de antes quando é BYTE A BYTE a que vai para o disco.
    ``enxuto=True`` grava só nome, alvo e prioridade (a forma do perfil de jogo
    semeado): o que o perfil não diz, herda do padrão do computador.
    O perfil lido antes de outro processo gravar o arquivo não apaga o que o outro
    gravou: a mudança se refaz sobre o disco (:func:`_sobre_o_que_esta_no_disco`).
    """
    path = _profile_path(profile)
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
    return path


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
    """Emite o `profile_salvo` — a linha de journal que NÃO existia."""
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
    """Devolve ao perfil uma versão guardada. Retorna ``(alvo, versão usada)``.

    PERFIL-SEM-RASTRO-01. Sem `carimbo`, restaura a MAIS RECENTE — que é a
    versão de antes da última gravação, e portanto a resposta certa para
    "desfaça o que a janela acabou de fazer com meu perfil".

    Escreve os BYTES ORIGINAIS, não uma reserialização: a restauração tem de
    ser idêntica ao que foi guardado, inclusive na formatação, senão comparar
    antes e depois deixa de provar coisa alguma. A validação acontece mesmo
    assim (`Profile.model_validate`) para recusar devolver lixo ao disco.

    A versão ATUAL é arquivada antes de ser substituída — restaurar por engano
    também tem volta.
    """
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
    """O perfil que o produto pede no disco (o Freestyle) não se remove."""


def delete_profile(identifier: str) -> Path:
    """Remove o arquivo que ``arquivo_do_perfil`` resolveu e devolve o caminho que saiu.

    Aceita slug ou display name, e NÃO exige que o arquivo valide: o perfil ilegível se apaga
    pelo mesmo comando, com a cópia no histórico. O arquivo apagado é o pedido, nunca o do
    ``name`` que o conteúdo diz (dois arquivos de mesmo nome interno não se confundem). Só se
    apaga arquivo da própria pasta dos perfis: o estilo de jogo guardado em ``estilos-de-jogo/``
    não é perfil da lista e responde `FileNotFoundError`.
    O Freestyle se recusa com `OFreestyleNaoSeApagaError` (a linha de comando e a janela chamam
    esta mesma função): o botão «Modo Freestyle» pede o arquivo no disco.
    """
    pasta = profiles_dir(ensure=True)
    candidate = arquivo_do_perfil(identifier, pasta)
    if candidate is None or candidate.parent != pasta:
        raise FileNotFoundError(f"perfil não encontrado: {identifier}")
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
    "frase_do_perfil_ilegivel",
    "gesto_de_agora",
    "historico_dir",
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
    "o_freestyle_de_fabrica_nasce_ligado",
    "o_mudo_do_microfone_vai_para_o_controle",
    "o_perfil_de_fora_do_jogo",
    "o_personalizado_vira_freestyle",
    "o_que_barra_a_comunidade",
    "os_gemeos_ganham_nome_proprio",
    "perfil_do_cru",
    "perfil_do_molde",
    "perfis_de_jogo_semeados",
    "perfis_de_versao_mais_nova",
    "perfis_ilegiveis",
    "perfis_para_consulta",
    "perfis_que_casam_com_o_cliente_steam",
    "prazo_da_semeadura",
    "reapontar_perfis_com_chave_de_executavel",
    "restaurar_do_historico",
    "save_profile",
    "seed_default_presets",
    "semear_perfis_dos_jogos",
    "todo_perfil_no_formato_da_aba_jogar",]
