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
acentuado via busca adaptativa em três camadas.
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import sys
import tempfile
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from filelock import FileLock
from pydantic import ValidationError

from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.profiles.slug import slugify
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

logger = get_logger(__name__)

LOCK_SUFFIX = ".lock"

# PROFILE-LOADER-UX-01: exceções esperadas ao decodificar um perfil. Capturar
# essas (e só essas) preserva tracebacks de bugs reais (PermissionError,
# OSError não-ENOENT, KeyboardInterrupt) e ainda permite que perfis válidos
# sigam carregando enquanto um corrompido emite warning estruturado.
_PROFILE_DECODE_ERRORS: tuple[type[BaseException], ...] = (
    json.JSONDecodeError,
    ValidationError,
    UnicodeDecodeError,
)

# AUDIT-FINDING-PROFILE-PATH-TRAVERSAL-01: tokens proibidos em identifier.
# Path('/dir') / '/etc/passwd' devolve '/etc/passwd' (escape absoluto);
# '..' escapa relativo após resolve(). Null byte quebra syscalls de fs.
_FORBIDDEN_IDENTIFIER_TOKENS = ("/", "\\", "\x00")


def _reject_traversal(identifier: str) -> None:
    """Rejeita identifier que tente path traversal no diretório de perfis.

    Display names acentuados (ex.: "Ação Rápida") são permitidos — o pipeline
    do loader normaliza via `slugify()`. O que NÃO é permitido: separadores
    de path, componentes `..`, null bytes. Defesa em boundary antes de qualquer
    `directory / identifier`.
    """
    if not isinstance(identifier, str) or not identifier:
        raise ValueError("identifier de perfil vazio ou inválido")
    for token in _FORBIDDEN_IDENTIFIER_TOKENS:
        if token in identifier:
            raise ValueError(
                f"identifier de perfil contém caractere proibido: {token!r}"
            )
    # '..' em qualquer posição (ex.: '../x', 'x/..', '..', '..bar', 'foo..bar').
    # Display names legítimos nunca contêm '..'; separadores já foram rejeitados.
    if ".." in identifier:
        raise ValueError("identifier de perfil contém sequência '..'")


def _lock_path(path: Path) -> Path:
    return path.with_suffix(path.suffix + LOCK_SUFFIX)


# FIX-PACKAGING-SEED-PARITY-01: semeadura em RUNTIME dos presets default.
# O caminho nativo roda scripts/install_profiles.sh no install.sh, mas o .deb e
# o AppImage não têm gancho por-usuário (o postinst roda como root e não conhece
# o $HOME de quem vai usar) — sem isto, quem instala pelo .deb nunca recebe
# ficticio07_nativo/coop_local/point_and_click etc. A semântica é IDÊNTICA à do
# shell script (copy-if-absent + marker `.seeded_presets` que respeita deleção
# proposital da usuária); o formato do marker (um filename por linha) é contrato
# COMPARTILHADO entre os dois semeadores — mantê-los em sincronia.
SEED_MARKER_NAME = ".seeded_presets"

# Opt-out explícito da semeadura automática ("1" desliga). Usado pela suíte de
# testes (hermetismo: um teste que carrega perfis não pode receber os presets
# do repo no seu tmp) e disponível para quem quiser um config 100% manual.
SEED_SKIP_ENV_VAR = "HEFESTO_DUALSENSE4UNIX_SKIP_PRESET_SEED"

# Fontes candidatas, na ordem: assets/ do repo (dev / install editável via
# install.sh), o share RELATIVO ao interpretador (AppImage/venv — sys.prefix
# aponta para dentro do bundle montado, mesmo padrão dos glyphs) e o share do
# sistema (.deb — build_deb.sh copia assets/ inteiro para
# /usr/share/hefesto-dualsense4unix/assets/). A primeira que existir vence;
# nenhuma existente → no-op silencioso.
_DEFAULT_SEED_SOURCE_DIRS: tuple[Path, ...] = (
    Path(__file__).resolve().parents[3] / "assets" / "profiles_default",
    Path(sys.prefix) / "share" / "hefesto-dualsense4unix" / "assets"
    / "profiles_default",
    Path("/usr/share/hefesto-dualsense4unix/assets/profiles_default"),
)

# Flag once-per-process: a semeadura roda no máximo uma vez por processo
# (daemon, GUI, CLI…), na primeira carga de perfis.
_seed_attempted: bool = False


def _seed_source_file(
    fname: str, source_dirs: Sequence[Path] | None = None
) -> Path | None:
    """Resolve um asset de preset no primeiro diretório-fonte existente.

    Mesma cascata de `seed_default_presets` (repo editable → prefix → /usr).
    None se nenhum diretório existe ou o arquivo não está em nenhum deles.
    """
    candidates = _DEFAULT_SEED_SOURCE_DIRS if source_dirs is None else tuple(source_dirs)
    for base in candidates:
        p = base / fname
        if p.is_file():
            return p
    return None


def seed_default_presets(
    dest_dir: Path | None = None,
    source_dirs: Sequence[Path] | None = None,
) -> list[str]:
    """Copia presets default AUSENTES para o diretório de perfis do usuário.

    Réplica fiel de scripts/install_profiles.sh (INSTALL-PROFILES-COPY-IF-
    ABSENT-01 + INSTALL-PROFILES-RESPECT-DELETION-01):

    - NUNCA sobrescreve um perfil existente (preserva edições da usuária).
    - O marker `.seeded_presets` registra cada preset já semeado: um preset
      que a usuária DELETOU de propósito não é ressuscitado.
    - Preset já presente na 1ª execução (instalação antiga/editado) é
      registrado no marker SEM cópia — deleções posteriores são respeitadas.

    Usa o primeiro diretório existente de `source_dirs`; nenhum existente →
    no-op (retorna lista vazia). Paths injetáveis para testes herméticos.
    Retorna os filenames efetivamente copiados.
    """
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    candidates = _DEFAULT_SEED_SOURCE_DIRS if source_dirs is None else tuple(source_dirs)
    source = next((c for c in candidates if c.is_dir()), None)
    if source is None:
        return []

    directory.mkdir(parents=True, exist_ok=True)
    marker = directory / SEED_MARKER_NAME
    copied: list[str] = []
    # FileLock serializa daemon + GUI semeando ao mesmo tempo no primeiro boot.
    with FileLock(str(_lock_path(marker))):
        seeded: set[str] = set()
        if marker.exists():
            seeded = set(marker.read_text(encoding="utf-8").splitlines())
        new_entries: list[str] = []
        for src in sorted(source.glob("*.json")):
            fname = src.name
            # Já semeado antes → respeita a decisão da usuária (inclusive deletar).
            if fname in seeded:
                continue
            dest = directory / fname
            if dest.exists():
                # Presente na 1ª execução: registra sem copiar.
                new_entries.append(fname)
                continue
            shutil.copyfile(src, dest)
            new_entries.append(fname)
            copied.append(fname)
        # Espelha o `touch` do shell script: o marker passa a existir mesmo
        # quando nada foi copiado (registra que a semeadura já rodou aqui).
        if new_entries or not marker.exists():
            with marker.open("a", encoding="utf-8") as fh:
                for fname in new_entries:
                    fh.write(f"{fname}\n")
    if copied:
        logger.info("presets_seeded", copied=copied, source=str(source))
    return copied


#: SPRINT-GAME-RUMBLE-01: presets de jogo cuja máscara migrou dualsense->xbox
#: (a DualSense faz o jogo ignorar o vpad e matar a vibração). Marker próprio para
#: a migração rodar UMA vez em quem já tinha o preset semeado com o valor antigo.
_FLAVOR_MIGRATION_MARKER = ".flavor_xbox_migrated"
_FLAVOR_MIGRATION_PRESETS = ("ficticio07_nativo.json", "coop_local.json")


def migrate_game_presets_to_xbox(dest_dir: Path | None = None) -> list[str]:
    """One-shot: troca `gamepad_flavor` dualsense->xbox nos presets de JOGO.

    H1 da auditoria: `seed_default_presets` NUNCA sobrescreve, então quem já tinha
    `ficticio07_nativo`/`coop_local` semeados com `dualsense` continuaria com a
    vibração morta mesmo após o bump. Esta migração corrige o valor UMA vez.

    Conservadora: só reescreve quando o preset ainda está EXATAMENTE em
    `"gamepad_flavor": "dualsense"` dentro de um `mode.kind=="gamepad"` — se a
    usuária mudou o modo/flavor na mão, não toca. Idempotente via marker próprio.
    Best-effort: falha loga e segue. Retorna os arquivos migrados.
    """
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _FLAVOR_MIGRATION_MARKER
    if marker.exists():
        return []
    migrated: list[str] = []
    with FileLock(str(_lock_path(marker))):
        if marker.exists():
            return []
        for fname in _FLAVOR_MIGRATION_PRESETS:
            path = directory / fname
            if not path.is_file():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            mode = data.get("mode")
            if (
                isinstance(mode, dict)
                and mode.get("kind") == "gamepad"
                and mode.get("gamepad_flavor") == "dualsense"
            ):
                mode["gamepad_flavor"] = "xbox"
                with contextlib.suppress(Exception):
                    path.write_text(
                        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    migrated.append(fname)
        with contextlib.suppress(Exception):
            marker.write_text("xbox\n", encoding="utf-8")
    if migrated:
        logger.info("game_presets_flavor_migrated", files=migrated)
    return migrated


#: R-12 (auditoria 23/07): marker da migração do `match` inalcançável do
#: coop_local. O preset de fábrica de 14/07 saiu com `MatchCriteria` de campos
#: TODOS vazios — `matches()` devolve False sem condição alguma (schema.py:52),
#: então o autoswitch NUNCA o escolhe. O asset novo tem o regex de jogos de
#: co-op; `seed_default_presets` não sobrescreve (está no `.seeded_presets`),
#: então o arquivo LOCAL de quem já tinha o preset velho fica preso — por isso
#: esta migração one-shot.
_COOP_LOCAL_MATCH_MIGRATION_MARKER = ".coop_local_match_migrated"


def migrate_coop_local_match(dest_dir: Path | None = None) -> list[str]:
    """One-shot: dá um `match` alcançável ao coop_local que veio VAZIO de fábrica.

    R-12 (auditoria 23/07). Só reescreve quando o preset ainda está EXATAMENTE
    no estado inalcançável de fábrica — `MatchCriteria` com os três campos
    vazios/ausentes E `mode.kind == "gamepad"` com `coop: true` (isto é:
    intocado pela usuária). Qualquer edição dela = não toca. Copia `match` e
    `priority` do ASSET (a fonte da verdade), sem mexer em cor/gatilho/mode.

    Idempotente via marker próprio. Best-effort: falha loga e segue. Retorna
    os arquivos migrados.
    """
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
                    path.write_text(
                        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    migrated.append("coop_local.json")
        with contextlib.suppress(Exception):
            marker.write_text("done\n", encoding="utf-8")
    if migrated:
        logger.info("coop_local_match_migrated", files=migrated)
    return migrated


def _coop_local_intocado(data: dict[str, object]) -> bool:
    """True quando o coop_local ainda está no estado de fábrica inalcançável.

    Match `criteria` com os três campos vazios/ausentes E `mode.kind=="gamepad"`
    com `coop: true`. Qualquer desvio = a usuária mexeu, e a migração recua.
    """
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
    return (
        isinstance(mode, dict)
        and mode.get("kind") == "gamepad"
        and bool(mode.get("coop", False))
    )


#: LEIGO-01: marker da migração do default de `mode.coop` (False -> True).
_COOP_DEFAULT_MIGRATION_MARKER = ".coop_default_on_migrated"


def migrate_profiles_coop_default(dest_dir: Path | None = None) -> list[str]:
    """One-shot: apaga o `"coop": false` herdado do default antigo dos perfis.

    LEIGO-01: até aqui `ProfileModeConfig.coop` nascia False, então **todo**
    perfil salvo pela GUI gravava `"coop": false` — e ativá-lo desligava o co-op
    da usuária sem ela ter pedido nada. Trocar o default no esquema não basta:
    os `false` já GRAVADOS continuam no disco e continuariam vencendo. Com o
    checkbox fora da tela, não sobraria caminho para religar.

    Apaga a chave em vez de gravar `true`: o perfil passa a **herdar** o padrão,
    então um default futuro volta a valer sem uma segunda migração.

    Conservadora: só toca em seções `mode.kind == "gamepad"` com `coop` ainda
    exatamente em `false` — é a única combinação que desliga o co-op ao ativar
    (os outros kinds nem leem o campo). Idempotente via marker próprio.
    Best-effort: falha loga e segue. Retorna os arquivos migrados.
    """
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _COOP_DEFAULT_MIGRATION_MARKER
    if marker.exists():
        return []
    migrated: list[str] = []
    with FileLock(str(_lock_path(marker))):
        if marker.exists():
            return []
        for path in sorted(directory.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            mode = data.get("mode")
            if (
                isinstance(mode, dict)
                and mode.get("kind") == "gamepad"
                and mode.get("coop") is False
            ):
                del mode["coop"]
                with contextlib.suppress(Exception):
                    path.write_text(
                        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    migrated.append(path.name)
        with contextlib.suppress(Exception):
            marker.write_text("coop-default-on\n", encoding="utf-8")
    if migrated:
        logger.info("profiles_coop_default_migrated", files=migrated)
    return migrated


#: MODO-01: marker da migração que leva a seção `mode` aos presets de jogo já
#: semeados, junto com a prioridade nova do co-op.
_MODO_JOGO_MIGRATION_MARKER = ".modo_jogo_nos_presets_migrated"

#: MODO-01: os presets de gênero que ganharam `mode: gamepad`. `coop_local` fica
#: de fora porque já nasce com modo — dele só muda a prioridade.
_PRESETS_DE_JOGO = ("fps", "aventura", "acao", "corrida", "esportes")  # (noqa-acento)


def migrate_modo_jogo_nos_presets(dest_dir: Path | None = None) -> list[str]:
    """One-shot: leva `mode` e prioridade novos aos presets JÁ instalados (MODO-01).

    Sem isto a sprint MODO-01 conserta só quem instalar do zero. A semeadura
    (`seed_default_presets`) não sobrescreve arquivo existente — de propósito,
    é o que impede o projeto de apagar a configuração da usuária —, então na
    máquina de quem já usa o Hefesto os presets de gênero continuariam com
    ``mode: null`` e o `coop_local` com a prioridade que perde para o perfil de
    navegação. Medido na máquina de desenvolvimento em 25/07: 11 dos 13 perfis
    sem `mode`, e `coop_local` em 45 contra `navegacao` em 50 — abrir um jogo de
    co-op pela Steam entregava o perfil de navegação.

    A regra de recuo é a mesma das migrações irmãs, e é o que torna isto seguro:
    só escreve onde o campo ainda está no estado de fábrica. Preset com `mode`
    já definido (por ela ou por migração anterior) não é tocado; prioridade
    diferente da de fábrica antiga significa que ela mexeu, e aí também recua.

    Idempotente por marker próprio. Best-effort: falha loga e segue.
    """
    directory = dest_dir if dest_dir is not None else profiles_dir(ensure=True)
    marker = directory / _MODO_JOGO_MIGRATION_MARKER
    if marker.exists():
        return []
    migrated: list[str] = []
    with FileLock(str(_lock_path(marker))):
        if marker.exists():
            return []
        for nome in (*_PRESETS_DE_JOGO, "coop_local"):
            arquivo = f"{nome}.json"
            path = directory / arquivo
            asset = _seed_source_file(arquivo)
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
            # `mode` só entra onde ainda não há NENHUM — nunca por cima do dela.
            if nome in _PRESETS_DE_JOGO and data.get("mode") in (None, {}):
                modo_asset = asset_data.get("mode")
                if isinstance(modo_asset, dict):
                    data["mode"] = modo_asset
                    mudou = True
            # A prioridade sobe só se ainda for a de fábrica ANTIGA: qualquer
            # outro número é escolha dela e vence a migração.
            if nome == "coop_local" and data.get("priority") == 45:
                data["priority"] = asset_data.get("priority", 75)
                mudou = True
            if mudou:
                with contextlib.suppress(Exception):
                    path.write_text(
                        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    migrated.append(arquivo)
        with contextlib.suppress(Exception):
            marker.write_text("done\n", encoding="utf-8")
    if migrated:
        logger.info("modo_jogo_nos_presets_migrated", files=migrated)
    return migrated


def _maybe_seed_presets() -> None:
    """Dispara a semeadura uma vez por processo, antes da primeira carga.

    Best-effort por contrato: uma falha aqui (disco cheio, permissão, marker
    corrompido) NUNCA pode impedir a carga dos perfis existentes — loga warning
    e segue. O flag é marcado ANTES da tentativa para não re-tentar em loop a
    cada `load_*` num ambiente permanentemente quebrado.
    """
    global _seed_attempted
    if _seed_attempted or os.environ.get(SEED_SKIP_ENV_VAR) == "1":
        return
    _seed_attempted = True
    try:
        seed_default_presets()
        # H1: corrige a máscara dos presets de jogo já semeados (one-shot).
        with contextlib.suppress(Exception):
            migrate_game_presets_to_xbox()
        # LEIGO-01: apaga o `coop: false` que o default antigo gravou (one-shot).
        with contextlib.suppress(Exception):
            migrate_profiles_coop_default()
        # R-12: dá um match alcançável ao coop_local que veio vazio de fábrica
        # (o preset de 14/07 era inalcançável pelo autoswitch). One-shot.
        with contextlib.suppress(Exception):
            migrate_coop_local_match()
        # MODO-01: leva `mode: gamepad` aos presets de gênero já instalados e
        # tira o co-op de trás do perfil de navegação. Sem isto a sprint
        # conserta só quem instalar do zero. One-shot.
        with contextlib.suppress(Exception):
            migrate_modo_jogo_nos_presets()
    except Exception as exc:  # boundary best-effort (ver docstring)
        logger.warning(
            "presets_seed_failed",
            err=str(exc),
            err_type=type(exc).__name__,
        )


def _profile_path(identifier: str | Profile) -> Path:
    """Resolve filename a partir de slug direto ou de Profile.

    - Se `identifier` é `Profile`, deriva slug de `profile.name`.
    - Se `identifier` é `str`, assume que já é slug (ou filename ASCII).
    """
    if isinstance(identifier, Profile):
        return profiles_dir(ensure=True) / f"{slugify(identifier.name)}.json"
    _reject_traversal(identifier)
    return profiles_dir(ensure=True) / f"{identifier}.json"


def _read_profile(path: Path) -> Profile:
    with FileLock(str(_lock_path(path))):
        raw = json.loads(path.read_text(encoding="utf-8"))
    return Profile.model_validate(raw)


def load_profile(identifier: str) -> Profile:
    """Carrega perfil por slug direto ou por display name.

    Ordem de busca:
    1. `<identifier>.json` direto (assume que `identifier` já é slug/filename).
    2. `<slugify(identifier)>.json` (se `identifier` era display name acentuado).
    3. Varredura fallback: itera o diretório buscando `profile.name` cujo
       slug bata com `slugify(identifier)`. Cobre arquivos cujo filename
       não acompanhou o slug atual (ex.: `meu-perfil.json` com name "Meu Perfil").
    """
    _reject_traversal(identifier)
    _maybe_seed_presets()
    directory = profiles_dir(ensure=True)
    direct = directory / f"{identifier}.json"
    # Defesa em profundidade: mesmo após rejeição de tokens, confirmar que o
    # path resolvido não escapa do diretório de perfis (ex.: symlink hostil).
    directory_resolved = directory.resolve()
    if not direct.resolve().is_relative_to(directory_resolved):
        raise ValueError("identifier de perfil escapa do diretório de perfis")
    if direct.exists():
        return _read_profile(direct)

    try:
        slug = slugify(identifier)
    except ValueError:
        raise FileNotFoundError(f"perfil não encontrado: {identifier}") from None

    slugged = directory / f"{slug}.json"
    if slugged.exists():
        return _read_profile(slugged)

    # `sorted` torna a varredura determinística (importante para testes e logs
    # reproduzíveis quando múltiplos perfis existem).
    for path in sorted(directory.glob("*.json")):
        try:
            profile = _read_profile(path)
        except _PROFILE_DECODE_ERRORS as exc:
            logger.warning(
                "profile_invalid",
                path=str(path),
                err=str(exc),
                err_type=type(exc).__name__,
            )
            continue
        try:
            if slugify(profile.name) == slug:
                return profile
        except ValueError:
            continue

    raise FileNotFoundError(f"perfil não encontrado: {identifier}")


def load_all_profiles() -> list[Profile]:
    """Lê todos os perfis JSON do diretório, pulando os inválidos com warning.

    PROFILE-LOADER-UX-01: um perfil corrompido não deve impedir o carregamento
    dos demais. Emite `WARN profile_invalid path=... err=...` para cada arquivo
    que falhar a decodificação ou validação Pydantic.
    """
    _maybe_seed_presets()
    directory = profiles_dir(ensure=True)
    profiles: list[Profile] = []
    for path in sorted(directory.glob("*.json")):
        try:
            with FileLock(str(_lock_path(path))):
                raw = json.loads(path.read_text(encoding="utf-8"))
            profiles.append(Profile.model_validate(raw))
        except _PROFILE_DECODE_ERRORS as exc:
            logger.warning(
                "profile_invalid",
                path=str(path),
                err=str(exc),
                err_type=type(exc).__name__,
            )
            continue
    return profiles


def audit_profiles() -> list[tuple[str, str]]:
    """Valida todos os perfis sem carregá-los para uso, coletando os inválidos.

    FEAT-CONFIG-AUDIT-BOOT-01: usado no boot para AVISAR sobre perfis corrompidos
    em vez de só pulá-los no fallback. Retorna [(nome, erro)] dos perfis que
    falham decode/validação. Nunca levanta.
    """
    # Semeia ANTES de auditar: no primeiro boot pós-.deb, os presets precisam
    # existir quando o daemon montar o relatório de perfis.
    _maybe_seed_presets()
    directory = profiles_dir(ensure=True)
    invalid: list[tuple[str, str]] = []
    for path in sorted(directory.glob("*.json")):
        try:
            with FileLock(str(_lock_path(path))):
                raw = json.loads(path.read_text(encoding="utf-8"))
            Profile.model_validate(raw)
        except _PROFILE_DECODE_ERRORS as exc:
            invalid.append((path.name, f"{type(exc).__name__}: {exc}"))
    return invalid


#: SOM-02/E4: seções OPCIONAIS do perfil que não são gravadas quando valem
#: ``None`` — "sem opinião" é a AUSÊNCIA da chave no arquivo, nunca um `null`.
#: Requisito de compatibilidade para trás (ver `save_profile`), não estética:
#: um binário anterior a qualquer uma delas tem ``extra="forbid"`` no `Profile`
#: e rejeitaria TODOS os perfis no downgrade, não só os que usam a seção.
#: ``controllers`` tem tratamento próprio logo abaixo (mapa vazio também sai).
_SECOES_OPCIONAIS_OMITIDAS_QUANDO_NONE: tuple[str, ...] = (
    "speaker",
    "mouse",
    "mic",
    "mode",
    "key_bindings",
)


# ---------------------------------------------------------------------------
# PERFIL-SEM-RASTRO-01 (05/08/2026) — histórico versionado de cada gravação
# ---------------------------------------------------------------------------
# O PORQUÊ, medido: os perfis dela foram corrompidos por dentro da janela —
# perderam o `match` (virou ``{"type": "any"}``) e as prioridades escalaram até
# 191. Quando ela perguntou "como sabemos se algum teste ou algo a mais
# corrompeu algo?", NÃO havia resposta possível: `save_profile` fazia
# `os.replace` por cima do arquivo, e a versão anterior deixava de existir no
# mesmo instante. Sem cópia anterior não há nem conserto (voltar ao que estava)
# nem perícia (comparar o antes com o depois).
#
# O custo é desprezível — perfil tem ~1 KB, o arquivamento é uma leitura e uma
# escrita dentro do MESMO FileLock que a gravação já segurava.
HISTORICO_DIR_NAME = ".historico"

#: Quantas versões de CADA perfil ficam guardadas. Dez cobre uma sessão inteira
#: de ajuste fino na janela (que grava a cada confirmação) sem virar depósito.
HISTORICO_MAX_VERSOES = 10


def historico_dir(slug: str, *, ensure: bool = False) -> Path:
    """Diretório do histórico de UM perfil: ``profiles/.historico/<slug>/``.

    Fica DENTRO do diretório de perfis de propósito: quem faz backup do
    ``~/.config`` leva o histórico junto. O nome começa com ponto e é um
    subdiretório, então nenhuma varredura de perfis o enxerga — todas usam
    ``glob("*.json")`` (não recursivo) ou ``find -maxdepth 1``.
    """
    _reject_traversal(slug)
    destino = profiles_dir(ensure=ensure) / HISTORICO_DIR_NAME / slug
    if ensure:
        destino.mkdir(parents=True, exist_ok=True)
    return destino


def _carimbo_de_versao() -> str:
    """Carimbo ordenável lexicograficamente: ``20260805T031500_123456``."""
    return datetime.now().strftime("%Y%m%dT%H%M%S_%f")


def listar_historico(identifier: str) -> list[Path]:
    """Versões guardadas de um perfil, da MAIS ANTIGA para a mais recente.

    Aceita slug direto ou display name acentuado (mesma tolerância do
    `load_profile`). Diretório ausente = lista vazia, nunca exceção.
    """
    slug = _slug_para_historico(identifier)
    destino = historico_dir(slug)
    if not destino.is_dir():
        return []
    return sorted(destino.glob("*.json"))


def _slug_para_historico(identifier: str) -> str:
    """Resolve o identifier para o slug que nomeia o arquivo do perfil.

    Prefere o slug LITERAL quando já existe histórico com esse nome (o
    histórico é indexado pelo arquivo, não pelo display name); só então cai em
    `slugify`, que é o que traduz "Ação Rápida" para ``acao_rapida``.
    """
    _reject_traversal(identifier)
    raiz = profiles_dir() / HISTORICO_DIR_NAME
    if (raiz / identifier).is_dir():
        return identifier
    try:
        return slugify(identifier)
    except ValueError:
        return identifier


def _podar_historico(destino: Path, manter: int) -> list[Path]:
    """Apaga as versões mais antigas além de `manter`. Devolve as apagadas."""
    versoes = sorted(destino.glob("*.json"))
    apagadas: list[Path] = []
    for velha in versoes[: max(0, len(versoes) - manter)]:
        with contextlib.suppress(OSError):
            velha.unlink()
            apagadas.append(velha)
    return apagadas


def _arquivar_versao(slug: str, bruto: bytes) -> Path | None:
    """Guarda os BYTES da versão atual do perfil no histórico.

    Best-effort por contrato, e a razão é a hierarquia de danos: uma falha ao
    arquivar (disco cheio, permissão) não pode impedir a usuária de SALVAR o
    perfil dela. Loga warning e devolve None — o `profile_salvo` do journal
    registra `backup=None`, então a ausência fica visível em vez de silenciosa.
    """
    try:
        destino = historico_dir(slug, ensure=True)
        alvo = destino / f"{_carimbo_de_versao()}.json"
        # Dois saves no MESMO microssegundo são inverossímeis, mas o desempate
        # é barato e evita perder uma versão por colisão de nome.
        sufixo = 1
        while alvo.exists():
            alvo = destino / f"{_carimbo_de_versao()}-{sufixo}.json"
            sufixo += 1
        alvo.write_bytes(bruto)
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
    """(discriminador do `match`, `priority`) do que está NO DISCO agora.

    Devolve ``(None, None)`` quando não havia arquivo, e
    ``("ilegivel", None)`` quando havia mas não decodifica — um perfil
    corrompido é justamente o caso em que saber o "antes" mais importa.
    """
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
    """Quem é o processo que está gravando — ``hefesto-gui``, ``pytest``...

    PERFIL-SEM-RASTRO-01: a pergunta dela era "algum TESTE corrompeu algo?".
    Sem esta linha o journal registraria a mudança sem dizer quem a fez, e a
    resposta continuaria sendo um encolher de ombros.
    """
    try:
        nome = Path(sys.argv[0]).name
    except (IndexError, ValueError):  # pragma: no cover — argv sempre tem [0]
        nome = ""
    return nome or "desconhecida"


def save_profile(profile: Profile, *, origem: str | None = None) -> Path:
    """Grava perfil em `<slugify(profile.name)>.json` de forma atômica.

    PERFIL-02 (sprint perfis-por-controle): o campo aditivo ``controllers``
    é OMITIDO do JSON quando None/vazio — requisito de COMPATIBILIDADE, não
    estética. `model_dump` sem exclude emitiria ``"controllers": null`` em
    TODO save, e binário antigo (``extra="forbid"``) rejeitaria TODO perfil
    no downgrade; com a omissão, só perfis que USAM o mapa ficam
    incompatíveis, e perfis antigos seguem round-trip load→save sem ganhar
    a chave.

    SOM-02/E4 (29/07): a seção ``speaker`` entra na MESMA omissão, e pelo
    mesmo motivo medido. O ``model_dump`` emite todo campo declarado — um
    perfil recém-criado já sai com ``"mouse": null, "mic": null,
    "mode": null`` —, então acrescentar a seção faria TODO save gravar
    ``"speaker": null`` e um binário anterior à sprint (``extra="forbid"``)
    rejeitaria TODOS os perfis num downgrade, inclusive os que nunca ouviram
    falar de alto-falante. Com a omissão, ``load → save`` de um perfil sem a
    seção não acrescenta a chave ao arquivo.

    E as OUTRAS seções opcionais entram junto — ``mouse``, ``mic``, ``mode`` e
    ``key_bindings``. Elas tinham exatamente o mesmo defeito, só que já em
    produção há semanas. Curar só a seção do dia e deixar as vizinhas doentes
    seria escolher a estética em vez do requisito (o downgrade voltar a
    funcionar). MEDIDO antes de entrar, com a suíte de unidade inteira: a
    omissão ampliada não produz UM vermelho novo. O load é semanticamente
    idêntico, porque chave ausente e chave ``null`` produzem o mesmo ``None``
    no esquema; ``key_bindings`` ausente segue valendo "herda os defaults", e
    o que muda comportamento lá é ``{}`` (teclado silencioso) — que não é
    ``None`` e continua sendo gravado.

    Fix do review (2026-07-16, MED): as ENTRADAS do mapa são serializadas
    com ``exclude_unset`` — um override PARCIAL escrito à mão (só
    ``lightbar``, só ``left``...) continua parcial no disco. O dump denso
    marcava os defaults do schema como explícitos no próximo load e a
    ativação pisava o global do controle (player-LEDs apagados, brilho 1.0)
    — a resolução-por-objeto refutada pelo sprint doc, reintroduzida pela
    serialização. Overrides criados pela GUI são densos por semeadura (o que
    ela vê é o que salva) e saem com os mesmos campos de antes; a única
    diferença cosmética é a seção nunca-escrita (ex.: ``"triggers": null``)
    deixar de aparecer — o load é semanticamente idêntico.
    """
    path = _profile_path(profile)
    payload = profile.model_dump(mode="json")
    # SOM-02/E4: seção ausente é seção AUSENTE no arquivo (ver docstring).
    # `is None` e não falsy: `key_bindings: {}` é a ordem "teclado silencioso"
    # e tem de sobreviver ao save.
    for secao in _SECOES_OPCIONAIS_OMITIDAS_QUANDO_NONE:
        if payload.get(secao) is None:
            payload.pop(secao, None)
    if not payload.get("controllers"):
        payload.pop("controllers", None)
    else:
        payload["controllers"] = {
            uniq: cfg.model_dump(mode="json", exclude_unset=True)
            for uniq, cfg in (profile.controllers or {}).items()
        }
    with FileLock(str(_lock_path(path))):
        # PERFIL-SEM-RASTRO-01: a versão que está no disco AGORA é lida antes de
        # ser pisada — os mesmos bytes servem para o backup e para o `antes` do
        # journal, então a perícia não custa uma segunda leitura.
        anterior = _bytes_se_existe(path)
        backup = _arquivar_versao(path.stem, anterior) if anterior is not None else None
        _atomic_write_json(path, payload)
    _registrar_gravacao(profile, path, anterior, backup, origem)
    return path


def _registrar_gravacao(
    profile: Profile,
    path: Path,
    anterior: bytes | None,
    backup: Path | None,
    origem: str | None,
) -> None:
    """Emite o `profile_salvo` — a linha de journal que NÃO existia.

    PERFIL-SEM-RASTRO-01: foi esta lacuna que impediu decidir se o ``191`` na
    prioridade veio da catraca que sobe sozinha ou do slider da janela. Gravar
    perfil era, até aqui, o único caminho do projeto que mudava o disco da
    usuária sem deixar UMA linha dizendo o quê. As duas transições que mais
    machucaram entram nomeadas: o discriminador do `match`
    (``criteria`` -> ``any`` é a perda da regra) e a prioridade.

    Nunca levanta: registrar não pode derrubar uma gravação que já aconteceu.
    """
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
        _atomic_write_bytes(alvo, bruto)
    with contextlib.suppress(Exception):
        logger.info(
            "profile_restaurado",
            arquivo=alvo.name,
            versao=escolhida.name,
            origem=_origem_do_processo(),
            pid=os.getpid(),
        )
    return (alvo, escolhida)


def delete_profile(identifier: str) -> None:
    """Remove o arquivo do perfil. Aceita slug ou display name.

    Resolve o path via `load_profile` para garantir que o filename correto
    seja alvo do unlink — importante para perfis cujo filename não casa
    com o slug do `name` atual.
    """
    try:
        profile = load_profile(identifier)
    except FileNotFoundError:
        raise FileNotFoundError(f"perfil não encontrado: {identifier}") from None

    directory = profiles_dir(ensure=True)
    slug = slugify(profile.name)
    candidate = directory / f"{slug}.json"
    if not candidate.exists():
        direct = directory / f"{identifier}.json"
        if direct.exists():
            candidate = direct
        else:
            for path in directory.glob("*.json"):
                try:
                    other = _read_profile(path)
                except _PROFILE_DECODE_ERRORS as exc:
                    logger.warning(
                        "profile_invalid",
                        path=str(path),
                        err=str(exc),
                        err_type=type(exc).__name__,
                    )
                    continue
                if other.name == profile.name:
                    candidate = path
                    break

    with FileLock(str(_lock_path(candidate))):
        # PERFIL-SEM-RASTRO-01: apagar é a gravação mais destrutiva de todas —
        # guarda a última versão antes de sumir com ela, e registra quem apagou.
        conteudo = _bytes_se_existe(candidate)
        backup = (
            _arquivar_versao(candidate.stem, conteudo) if conteudo is not None else None
        )
        candidate.unlink()
    with contextlib.suppress(Exception):
        logger.info(
            "profile_apagado",
            nome=profile.name,
            arquivo=candidate.name,
            origem=_origem_do_processo(),
            pid=os.getpid(),
            backup=str(backup) if backup is not None else None,
        )


def _atomic_write_json(target: Path, payload: object) -> None:
    texto = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    _atomic_write_bytes(target, texto.encode("utf-8"))


def _atomic_write_bytes(target: Path, bruto: bytes) -> None:
    """Escrita atômica de bytes crus (tmpfile + fsync + rename).

    PERFIL-SEM-RASTRO-01: a restauração precisa devolver os bytes EXATOS que
    foram guardados — reserializar mudaria a formatação e uma comparação byte a
    byte deixaria de provar que a versão voltou inteira. O JSON passou a
    escrever por aqui também: é o mesmo tmpfile+fsync+rename de antes, num
    lugar só.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=str(target.parent),
    )
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(bruto)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, target)
    except Exception:
        if Path(tmp_name).exists():
            Path(tmp_name).unlink(missing_ok=True)
        raise


__all__ = [
    "HISTORICO_DIR_NAME",
    "HISTORICO_MAX_VERSOES",
    "SEED_MARKER_NAME",
    "SEED_SKIP_ENV_VAR",
    "delete_profile",
    "historico_dir",
    "listar_historico",
    "load_all_profiles",
    "load_profile",
    "migrate_coop_local_match",
    "migrate_game_presets_to_xbox",
    "migrate_profiles_coop_default",
    "restaurar_do_historico",
    "save_profile",
    "seed_default_presets",
]
