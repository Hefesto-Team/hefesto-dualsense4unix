from __future__ import annotations

import argparse
import io
import json
import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

AUTOSUSPEND_PARAM = "usbcore.autosuspend"
AUTOSUSPEND_TOKEN = "usbcore.autosuspend=-1"
QUIRKS_PARAM = "usbcore.quirks"
HEFESTO_QUIRK_IDS: tuple[str, ...] = ("054c:0ce6:gn",)
SYSFS_QUIRKS = "sys/module/usbcore/parameters/quirks"

OWNER_HEFESTO = "hefesto"
OWNER_TERCEIRO = "terceiro"
OWNER_COMPARTILHADO = "compartilhado"

OP_NONE = "none"
OP_ADD = "add"
OP_REPLACE = "replace"
OP_PULA = "skip"

NEVER_REINTRODUCE: tuple[str, ...] = (
    "054c:0ce6:k",
    "processor.max_cstate",
    "threadirqs",
)


@dataclass(frozen=True)
class CmdlineAction:
    param: str
    op: str
    token: str
    remove_tokens: tuple[str, ...] = ()
    owner: str = OWNER_HEFESTO
    reason: str = ""


def parse_cmdline(cmdline: str) -> list[str]:
    return cmdline.split()


def tokens_for_param(tokens: Sequence[str], param: str) -> list[str]:
    prefix = param + "="
    return [t for t in tokens if t == param or t.startswith(prefix)]


def _entry_key(entry: str) -> str:
    parts = entry.split(":")
    if len(parts) >= 2:
        return f"{parts[0]}:{parts[1]}".lower()
    return entry.lower()


def _quirks_entries(token: str) -> list[str]:
    if "=" not in token:
        return []
    value = token.split("=", 1)[1]
    return [e for e in value.split(",") if e]


def merge_quirks_token(
    existing_tokens: Sequence[str], desired_ids: Sequence[str] = HEFESTO_QUIRK_IDS
) -> tuple[str, bool]:
    result: list[str] = []
    keys: dict[str, int] = {}
    changed = len(existing_tokens) > 1
    for token in existing_tokens:
        for entry in _quirks_entries(token):
            key = _entry_key(entry)
            if key not in keys:
                keys[key] = len(result)
                result.append(entry)
    for want in desired_ids:
        key = _entry_key(want)
        if key in keys:
            index = keys[key]
            if result[index] != want:
                result[index] = want
                changed = True
        else:
            keys[key] = len(result)
            result.append(want)
            changed = True
    return f"{QUIRKS_PARAM}=" + ",".join(result), changed


def strip_quirks_token(
    existing_token: str,
    ids_to_remove: Sequence[str] = HEFESTO_QUIRK_IDS,
) -> tuple[str | None, bool]:
    ours = set(ids_to_remove)
    remaining = [e for e in _quirks_entries(existing_token) if e not in ours]
    changed = len(remaining) != len(_quirks_entries(existing_token))
    if not remaining:
        return None, changed
    return f"{QUIRKS_PARAM}=" + ",".join(remaining), changed


def _plan_autosuspend(tokens: Sequence[str], com_bateria: bool = False) -> CmdlineAction:
    present = tokens_for_param(tokens, AUTOSUSPEND_PARAM)
    if com_bateria and AUTOSUSPEND_TOKEN not in present:
        return CmdlineAction(
            param=AUTOSUSPEND_PARAM,
            op=OP_PULA,
            token=AUTOSUSPEND_TOKEN,
            owner="",
            reason=(
                "este computador tem bateria — USB sem economia custaria a carga"
            ),
        )
    if AUTOSUSPEND_TOKEN in present:
        return CmdlineAction(
            param=AUTOSUSPEND_PARAM,
            op=OP_NONE,
            token=AUTOSUSPEND_TOKEN,
            owner=OWNER_TERCEIRO,
            reason="já provido por terceiro — não tocar; uninstall não remove",
        )
    if present:
        return CmdlineAction(
            param=AUTOSUSPEND_PARAM,
            op=OP_REPLACE,
            token=AUTOSUSPEND_TOKEN,
            remove_tokens=tuple(present),
            owner=OWNER_HEFESTO,
            reason=f"valor divergente ({', '.join(present)}) → -1 (nunca suspender)",
        )
    return CmdlineAction(
        param=AUTOSUSPEND_PARAM,
        op=OP_ADD,
        token=AUTOSUSPEND_TOKEN,
        owner=OWNER_HEFESTO,
        reason="ausente — USB nunca dorme (PLAT-03)",
    )


def _plan_quirks(tokens: Sequence[str]) -> CmdlineAction:
    present = tokens_for_param(tokens, QUIRKS_PARAM)
    merged, changed = merge_quirks_token(present)
    if not present:
        return CmdlineAction(
            param=QUIRKS_PARAM,
            op=OP_ADD,
            token=merged,
            owner=OWNER_HEFESTO,
            reason="ausente — o gn do DualSense segura o -71 do cabo",
        )
    if not changed:
        return CmdlineAction(
            param=QUIRKS_PARAM,
            op=OP_NONE,
            token=present[0],
            owner=OWNER_TERCEIRO,
            reason="token único já contém os IDs do hefesto — não tocar",
        )
    return CmdlineAction(
        param=QUIRKS_PARAM,
        op=OP_REPLACE,
        token=merged,
        remove_tokens=tuple(present),
        owner=OWNER_COMPARTILHADO,
        reason=(
            "o kernel respeita SÓ UM token usbcore.quirks= — fundido com o(s) "
            f"existente(s) ({', '.join(present)}); uninstall remove só os IDs do hefesto"
        ),
    )


def plan_tokens(tokens: Sequence[str], com_bateria: bool = False) -> list[CmdlineAction]:
    return [_plan_autosuspend(tokens, com_bateria), _plan_quirks(tokens)]


def plan_cmdline(cmdline: str, com_bateria: bool = False) -> list[CmdlineAction]:
    return plan_tokens(parse_cmdline(cmdline), com_bateria)


def apply_plan(tokens: Sequence[str], actions: Iterable[CmdlineAction]) -> list[str]:
    result = list(tokens)
    for action in actions:
        if action.op in (OP_NONE, OP_PULA):
            continue
        result = [t for t in result if t not in action.remove_tokens]
        result.append(action.token)
    return result


def plano_de_devolucao(
    tokens: Sequence[str],
    dono_autosuspend: str,
    dono_quirks: str,
    anterior_autosuspend: Sequence[str] = (),
) -> list[tuple[str, str]]:
    passos: list[tuple[str, str]] = []
    if dono_autosuspend == OWNER_HEFESTO and AUTOSUSPEND_TOKEN in tokens:
        passos.append(("del", AUTOSUSPEND_TOKEN))
        ficam = [t for t in tokens if t != AUTOSUSPEND_TOKEN]
        for token in dict.fromkeys(anterior_autosuspend):
            if token in ficam or token == AUTOSUSPEND_TOKEN:
                continue
            if token.startswith(AUTOSUSPEND_PARAM + "="):
                passos.append(("add", token))
    if dono_quirks in (OWNER_HEFESTO, OWNER_COMPARTILHADO):
        for token in tokens_for_param(tokens, QUIRKS_PARAM):
            resto, mudou = strip_quirks_token(token)
            if not mudou:
                continue
            passos.append(("del", token))
            if resto is not None:
                passos.append(("add", resto))
    return passos


def forbidden_reintroductions(actions: Iterable[CmdlineAction]) -> list[str]:
    violations: list[str] = []
    for action in actions:
        if action.op in (OP_NONE, OP_PULA):
            continue
        for banned in NEVER_REINTRODUCE:
            if banned in action.token:
                violations.append(f"{action.token} contém {banned}")
    return violations


BACKEND_KERNELSTUB = "kernelstub"
BACKEND_GRUB = "grub"
BACKEND_SYSTEMD_BOOT = "systemd-boot"
BACKEND_NENHUM = "none"
_PASTAS_DO_ESP = ("efi", "boot", "boot/efi")
_ENTRADA_DO_SYSTEMD_BOOT = "<ESP>/loader/entries/<entrada>.conf"
_LINHA_DO_GRUB = "GRUB_CMDLINE_LINUX_DEFAULT="
_ATRIBUICAO_DO_GRUB = re.compile(r"(\s*(?:export\s+)?)GRUB_CMDLINE_LINUX_DEFAULT=(.*)")
_ESCAPAR_NAS_ASPAS = re.compile(r'([\\"$`])')
_METACARACTERES = ";&|<>()"


class GrubNaoEntendidoError(ValueError):
    ...

Which = Callable[[str], "str | None"]
Rodar = Callable[[list[str]], int]


@dataclass(frozen=True)
class Lugares:
    kernelstub: Path
    grub: Path
    kernel_cmdline: Path
    raiz: Path
    sysfs: Path = Path("/") / SYSFS_QUIRKS

    @classmethod
    def da_raiz(cls, raiz: str | Path = "/") -> Lugares:
        r = Path(raiz)
        return cls(
            kernelstub=r / "etc/kernelstub/configuration",
            grub=r / "etc/default/grub",
            kernel_cmdline=r / "etc/kernel/cmdline",
            raiz=r,
            sysfs=r / SYSFS_QUIRKS,
        )


@dataclass(frozen=True)
class Carregador:
    backend: str
    tokens: tuple[str, ...] = ()
    arquivo: str = ""


@dataclass(frozen=True)
class Escrita:
    tokens: tuple[str, ...]
    comandos: tuple[tuple[str, ...], ...] = ()
    falhas: tuple[str, ...] = ()
    avisos: tuple[str, ...] = field(default_factory=tuple)


def _tokens_do_kernelstub(conf: Path) -> list[str]:
    data = json.loads(conf.read_text(encoding="utf-8"))
    user = data.get("user") if isinstance(data, dict) else None
    opcoes = (user or {}).get("kernel_options") if isinstance(user or {}, dict) else None
    return [str(t) for t in (opcoes or [])]


@dataclass(frozen=True)
class _LinhaDoGrub:
    prefixo: str
    valor: str
    resto: str


def _linha_do_grub(linha: str) -> _LinhaDoGrub | None:
    achado = _ATRIBUICAO_DO_GRUB.fullmatch(linha.rstrip("\r\n"))
    if achado is None:
        return None
    prefixo, cru = achado.groups()
    valor, fim = "", 0
    if cru and not cru[0].isspace():
        fonte = io.StringIO(cru)
        leitor = shlex.shlex(fonte, posix=True)
        leitor.whitespace_split = True
        leitor.commenters = ""
        try:
            valor = leitor.get_token() or ""
        except ValueError as erro:
            frase = f"aspas sem par na linha do grub: {linha.strip()}"
            raise GrubNaoEntendidoError(frase) from erro
        fim = fonte.tell()
        if cru[fim - 1].isspace():
            fim -= 1
    resto = cru[fim:]
    palavra = shlex.shlex(cru[:fim], posix=True, punctuation_chars=_METACARACTERES)
    palavra.whitespace_split = True
    palavra.commenters = ""
    expande = "$" in cru[:fim] or "`" in cru[:fim] or len(list(palavra)) > 1
    if expande or (resto.strip() and not resto.lstrip().startswith("#")):
        frase = f"forma que eu não sei reescrever na linha do grub: {linha.strip()}"
        raise GrubNaoEntendidoError(frase)
    return _LinhaDoGrub(prefixo, valor, resto)


def _valor_do_grub(texto: str) -> str:
    valor = ""
    for linha in texto.splitlines():
        lida = _linha_do_grub(linha)
        if lida is not None:
            valor = lida.valor
    return valor


def _ler_texto(caminho: Path) -> str | None:
    return caminho.read_text(encoding="utf-8") if caminho.is_file() else None


_BACKENDS = (BACKEND_KERNELSTUB, BACKEND_GRUB, BACKEND_SYSTEMD_BOOT)


def _carregador(backend: str, lugares: Lugares, which: Which) -> Carregador | None:
    if backend == BACKEND_KERNELSTUB:
        if not (which("kernelstub") and lugares.kernelstub.is_file()):
            return None
        tokens = _tokens_do_kernelstub(lugares.kernelstub)
        return Carregador(backend, tuple(tokens), str(lugares.kernelstub))
    arquivo = lugares.grub if backend == BACKEND_GRUB else lugares.kernel_cmdline
    texto = _ler_texto(arquivo)
    if texto is None:
        return None
    if backend == BACKEND_GRUB:
        texto = _valor_do_grub(texto)
    return Carregador(backend, tuple(texto.split()), str(arquivo))


def carregadores_presentes(
    lugares: Lugares | None = None, which: Which = shutil.which
) -> list[Carregador]:
    lugares = lugares or Lugares.da_raiz()
    lidos = (_carregador(backend, lugares, which) for backend in _BACKENDS)
    return [c for c in lidos if c is not None]


def ler_o_carregador(lugares: Lugares | None = None, which: Which = shutil.which) -> Carregador:
    achados = carregadores_presentes(lugares, which)
    return achados[0] if achados else Carregador(BACKEND_NENHUM)


def onde_por_a_mao(lugares: Lugares | None = None) -> str:
    lugares = lugares or Lugares.da_raiz()
    for pasta in _PASTAS_DO_ESP:
        try:
            entradas = sorted((lugares.raiz / pasta / "loader/entries").glob("*.conf"))
        except OSError:
            entradas = []
        if entradas:
            nomes = ", ".join("/" + str(e.relative_to(lugares.raiz)) for e in entradas)
            return f"na linha options de {nomes} (systemd-boot)"
    return (f"no arquivo do seu carregador; no systemd-boot, na linha options de "
            f"{_ENTRADA_DO_SYSTEMD_BOOT} (o ESP sai de bootctl --print-esp-path)")


def trocar_tokens(tokens: Sequence[str], tira: Sequence[str], poe: Sequence[str]) -> list[str]:
    saem = set(tira)
    fora: list[str] = []
    lugar: int | None = None
    for token in tokens:
        if token in saem:
            if lugar is None:
                lugar = len(fora)
            continue
        fora.append(token)
    novos = [t for t in dict.fromkeys(poe) if t not in fora]
    if lugar is None:
        return fora + novos
    return fora[:lugar] + novos + fora[lugar:]


def _grub_com_tokens(texto: str, tokens: Sequence[str]) -> str:
    valor = '"' + _ESCAPAR_NAS_ASPAS.sub(r"\\\1", " ".join(tokens)) + '"'
    linhas = texto.splitlines(keepends=True)
    for i in reversed(range(len(linhas))):
        lida = _linha_do_grub(linhas[i])
        if lida is not None:
            quebra = linhas[i][len(linhas[i].rstrip("\r\n")):]
            linhas[i] = f"{lida.prefixo}{_LINHA_DO_GRUB}{valor}{lida.resto}{quebra}"
            return "".join(linhas)
    if linhas and not linhas[-1].endswith("\n"):
        linhas[-1] += "\n"
    return "".join(linhas) + _LINHA_DO_GRUB + valor + "\n"


def _gravar(caminho: Path, texto: str) -> None:
    provisorio = caminho.with_name(caminho.name + ".hefesto-novo")
    provisorio.write_text(texto, encoding="utf-8")
    shutil.copymode(caminho, provisorio)
    provisorio.replace(caminho)


def _comandos_do_grub(
    tira: Sequence[str], poe: Sequence[str], lugares: Lugares, which: Which
) -> list[list[str]]:
    grubby = which("grubby")
    if grubby and (lugares.raiz / "boot/loader/entries").is_dir():
        comando = [grubby, "--update-kernel=ALL"]
        if tira:
            comando.append("--remove-args=" + " ".join(tira))
        if poe:
            comando.append("--args=" + " ".join(poe))
        return [comando]
    update = which("update-grub")
    if update:
        return [[update]]
    gerador = which("grub2-mkconfig") or which("grub-mkconfig")
    for cfg in (lugares.raiz / "boot/grub2/grub.cfg", lugares.raiz / "boot/grub/grub.cfg"):
        if gerador and cfg.is_file():
            return [[gerador, "-o", str(cfg)]]
    return []


def _comandos_do_systemd_boot(lugares: Lugares, which: Which) -> list[list[str]]:
    instalar = which("kernel-install")
    modulos = lugares.raiz / "usr/lib/modules"
    if not instalar or not modulos.is_dir():
        return []
    return [
        [instalar, "add", pasta.name, str(pasta / "vmlinuz")]
        for pasta in sorted(modulos.iterdir())
        if (pasta / "vmlinuz").is_file()
    ]


def _rodar(comando: list[str]) -> int:
    try:
        return subprocess.run(comando, check=False, stdout=subprocess.DEVNULL).returncode
    except OSError:
        return 127


def escrever(
    carregador: Carregador,
    tira: Sequence[str],
    poe: Sequence[str],
    lugares: Lugares | None = None,
    which: Which = shutil.which,
    rodar: Rodar = _rodar,
) -> Escrita:
    lugares = lugares or Lugares.da_raiz()
    novos = trocar_tokens(carregador.tokens, tira, poe)
    if novos == list(carregador.tokens):
        return Escrita(tuple(novos))
    avisos: list[str] = []
    if carregador.backend == BACKEND_KERNELSTUB:
        ks = which("kernelstub") or "kernelstub"
        ficam = [t for t in carregador.tokens if t not in set(tira)]
        comandos = [[ks, "--delete-options", t] for t in tira if t in carregador.tokens]
        comandos += [[ks, "--add-options", t] for t in dict.fromkeys(poe) if t not in ficam]
    elif carregador.backend == BACKEND_GRUB:
        texto = lugares.grub.read_text(encoding="utf-8")
        _gravar(lugares.grub, _grub_com_tokens(texto, novos))
        comandos = _comandos_do_grub(tira, poe, lugares, which)
        if not comandos:
            avisos.append(f"{lugares.grub} gravado; sem update-grub, grub2-mkconfig nem "
                          "grubby nesta máquina: regenere o grub.cfg à mão")
    elif carregador.backend == BACKEND_SYSTEMD_BOOT:
        _gravar(lugares.kernel_cmdline, " ".join(novos) + "\n")
        comandos = _comandos_do_systemd_boot(lugares, which)
        if not comandos:
            avisos.append(f"{lugares.kernel_cmdline} gravado; sem kernel-install nesta máquina: "
                          "leve-o às entradas do systemd-boot à mão")
    else:
        raise ValueError(f"carregador de boot desconhecido: {carregador.backend!r}")
    falhas = tuple(" ".join(c) for c in comandos if rodar(c) != 0)
    return Escrita(tuple(novos), tuple(tuple(c) for c in comandos), falhas, tuple(avisos))


def plano_do_quirk(tokens: Sequence[str], remover: bool = False) -> tuple[list[str], list[str]]:
    if not remover:
        acao = _plan_quirks(tokens)
        if acao.op in (OP_NONE, OP_PULA):
            return [], []
        return list(acao.remove_tokens), [acao.token]
    tira: list[str] = []
    poe: list[str] = []
    for token in tokens_for_param(tokens, QUIRKS_PARAM):
        resto, mudou = strip_quirks_token(token)
        if mudou:
            tira.append(token)
            if resto is not None:
                poe.append(resto)
    return tira, poe


def sysfs_com_o_hefesto(texto: str) -> str | None:
    entradas = [e for e in texto.strip().split(",") if e]
    junto, mudou = merge_quirks_token([f"{QUIRKS_PARAM}=" + ",".join(entradas)])
    return junto.split("=", 1)[1] if mudou else None


def sysfs_sem_o_hefesto(texto: str) -> str | None:
    entradas = [e for e in texto.strip().split(",") if e]
    ficam = [e for e in entradas if e not in HEFESTO_QUIRK_IDS]
    return None if ficam == entradas else ",".join(ficam)


def _lugares_do_argv(args: argparse.Namespace) -> Lugares:
    base = Lugares.da_raiz(args.raiz)
    return Lugares(
        kernelstub=Path(args.kernelstub_conf) if args.kernelstub_conf else base.kernelstub,
        grub=Path(args.grub_conf) if args.grub_conf else base.grub,
        kernel_cmdline=Path(args.kernel_cmdline) if args.kernel_cmdline else base.kernel_cmdline,
        raiz=base.raiz,
        sysfs=Path(args.sysfs) if args.sysfs else base.sysfs,
    )


def _relatar(escrita: Escrita, carregador: Carregador) -> int:
    for aviso in escrita.avisos:
        print("aviso\t" + aviso)
    for falha in escrita.falhas:
        print("falhou\t" + falha)
    if escrita.comandos or escrita.avisos:
        print(f"escreveu\t{carregador.backend}\t{carregador.arquivo}")
    return 1 if escrita.falhas else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kernel_cmdline.py")
    parser.add_argument(
        "comando",
        choices=("ler", "escrever", "quirk-token", "quirk-ver", "quirk-sysfs", "quirk-remover"))
    parser.add_argument("--raiz", default="/")
    parser.add_argument("--kernelstub-conf", default="")
    parser.add_argument("--grub-conf", default="")
    parser.add_argument("--kernel-cmdline", default="")
    parser.add_argument("--sysfs", default="")
    parser.add_argument("--proc-cmdline", default="")
    parser.add_argument("--backend", default="")
    parser.add_argument("--tira", action="append", default=[])
    parser.add_argument("--poe", action="append", default=[])
    parser.add_argument("--ensaio", action="store_true")
    args = parser.parse_args(argv)
    if args.comando == "quirk-token":
        print(_token_do_hefesto())
        return 0
    lugares = _lugares_do_argv(args)
    proc = Path(args.proc_cmdline) if args.proc_cmdline else lugares.raiz / "proc/cmdline"
    if args.comando == "quirk-remover":
        return _tirar_o_quirk(lugares, proc, de_vez=not args.ensaio)
    if args.comando in ("quirk-ver", "quirk-sysfs"):
        return _ver_o_quirk(lugares, proc, por_no_sysfs=args.comando == "quirk-sysfs")
    try:
        carregador = ler_o_carregador(lugares)
    except GrubNaoEntendidoError as erro:
        print(f"falhou\t{erro}")
        return 2
    if args.comando == "ler":
        print(f"backend={carregador.backend}\narquivo={carregador.arquivo}")
        print("tokens=" + " ".join(carregador.tokens))
        print("manual=" + onde_por_a_mao(lugares))
        return 0
    presentes = carregadores_presentes(lugares)
    alvo = next((c for c in presentes if c.backend == args.backend), None)
    if alvo is None:
        print(f"falhou\tsem {args.backend} legível nesta máquina (o que manda: "
              f"{carregador.backend})")
        return 2
    return _relatar(escrever(alvo, args.tira, args.poe, lugares), alvo)


def _ler_o_sysfs(lugares: Lugares) -> str:
    try:
        return lugares.sysfs.read_text(encoding="ascii", errors="replace").strip()
    except OSError:
        return ""


def _gravar_o_sysfs(lugares: Lugares, atual: str, novo: str | None, de_vez: bool) -> int:
    if novo is None:
        return 0
    print(f"sysfs\t{lugares.sysfs}\t{atual or '-'}\t{novo or '-'}")
    if not de_vez:
        return 0
    try:
        lugares.sysfs.write_text(novo + "\n", encoding="ascii")
    except OSError as erro:
        print(f"falhou\t{lugares.sysfs}: {erro}")
        return 1
    return 0


def _token_do_hefesto() -> str:
    return f"{QUIRKS_PARAM}=" + ",".join(HEFESTO_QUIRK_IDS)


def _ver_o_quirk(lugares: Lugares, proc: Path, por_no_sysfs: bool) -> int:
    rc = 0
    token = _token_do_hefesto()
    try:
        carregador = ler_o_carregador(lugares)
    except (OSError, ValueError) as erro:
        print(f"falhou\tnão consegui ler o carregador de boot ({erro})")
        carregador, rc = None, 2
    falta_neste_boot = bool(plano_do_quirk((_ler_texto(proc) or "").split())[1])
    if carregador is not None and carregador.backend == BACKEND_NENHUM:
        if falta_neste_boot:
            print(f"nenhum\tponha à mão {onde_por_a_mao(lugares)}: {token}")
    elif carregador is not None:
        tira, poe = plano_do_quirk(carregador.tokens)
        if poe:
            print(f"falta\t{carregador.backend}\t{' '.join(tira) or '-'}\t{' '.join(poe)}")
    if falta_neste_boot:
        print(f"neste-boot\t{proc}")
    atual = _ler_o_sysfs(lugares)
    return rc | _gravar_o_sysfs(lugares, atual, sysfs_com_o_hefesto(atual), por_no_sysfs)


def _tirar_o_quirk(lugares: Lugares, proc: Path, de_vez: bool = True) -> int:
    rc = 0
    presentes: list[Carregador] = []
    for backend in _BACKENDS:
        try:
            presente = _carregador(backend, lugares, shutil.which)
        except (OSError, ValueError) as erro:
            print(f"falhou\t{backend}: não consegui ler ({erro})")
            rc |= 2
            continue
        if presente is None:
            continue
        presentes.append(presente)
        tira, poe = plano_do_quirk(presente.tokens, remover=True)
        if not tira:
            continue
        print(f"troca\t{presente.backend}\t{' '.join(tira)}\t{' '.join(poe) or '-'}")
        if de_vez:
            rc |= _relatar(escrever(presente, tira, poe, lugares), presente)
    neste_boot = plano_do_quirk((_ler_texto(proc) or "").split(), remover=True)[0]
    if neste_boot:
        print(f"neste-boot\t{proc}\t{' '.join(neste_boot)}")
        if not presentes and not rc:
            print(f"nenhum\ttire à mão {onde_por_a_mao(lugares)}: "
                  + ",".join(HEFESTO_QUIRK_IDS))
    atual = _ler_o_sysfs(lugares)
    return rc | _gravar_o_sysfs(lugares, atual, sysfs_sem_o_hefesto(atual), de_vez)


if __name__ == "__main__":
    sys.exit(main())
