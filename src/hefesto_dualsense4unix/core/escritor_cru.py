from __future__ import annotations

import contextlib
import os
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Protocol

from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
from hefesto_dualsense4unix.integrations.steam_launch_options import cmdline_de_pid
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

ORCAMENTO_DA_VARREDURA_DE_PIDS_S: float = 1.0
ORCAMENTO_DA_VARREDURA_S: float = 0.5
MAX_PIDS_DA_STEAM: int = 8


_AGULHA_DA_STEAM_NA_CMDLINE = "steamrt64/steam"

_COMM_EXATO_DA_STEAM = "steam"

VALIDADE_DO_VEREDITO_S: float = 5.0

_ultima_foto_de_pids: tuple[float, tuple[int, ...]] | None = None

CONTAGEM: dict[str, int] = {"varreduras": 0, "varreduras_da_steam": 0, "truncadas": 0}


class OlharDosNos(Protocol):
    def mexeram(self, alvos: dict[int, str]) -> bool: ...


def invalidar_pids_da_steam() -> None:
    global _ultima_foto_de_pids
    _ultima_foto_de_pids = None


def processo_vivo(pid: int) -> bool:
    try:
        return os.path.exists(f"/proc/{int(pid)}")
    except Exception:  # pragma: no cover
        return True


def _comm_de_pid(pid: str | int) -> str:
    try:
        with open(f"/proc/{pid}/comm", "rb") as fh:
            return fh.read().decode("utf-8", "replace").strip()
    except OSError:
        return ""


def pids_da_steam(*, agora: float | None = None, forcar: bool = False) -> list[int]:
    global _ultima_foto_de_pids
    agora = time.monotonic() if agora is None else float(agora)
    if not forcar:
        foto = _ultima_foto_de_pids
        if foto is not None and (agora - foto[0]) < VALIDADE_DO_VEREDITO_S:
            return list(foto[1])
    try:
        entradas = os.listdir("/proc")
    except OSError:
        return []
    deadline = time.monotonic() + ORCAMENTO_DA_VARREDURA_DE_PIDS_S
    pids: set[int] = set()
    for entrada in entradas:
        if not entrada.isdigit():
            continue
        if time.monotonic() > deadline:
            return sorted(pids)[:MAX_PIDS_DA_STEAM]
        if _comm_de_pid(entrada) == _COMM_EXATO_DA_STEAM:
            with contextlib.suppress(ValueError):
                pids.add(int(entrada))
            continue
        if _AGULHA_DA_STEAM_NA_CMDLINE in cmdline_de_pid(entrada):
            with contextlib.suppress(ValueError):
                pids.add(int(entrada))
    achados = sorted(pids)[:MAX_PIDS_DA_STEAM]
    _ultima_foto_de_pids = (agora, tuple(achados))
    return achados


def holders_de_hidraw(
    nos: Iterable[str] | None = None,
) -> dict[str, list[int]]:
    memoria = _MEMORIA_DA_STEAM
    if memoria is not None:
        bruto = memoria()
    else:
        agora = time.monotonic()
        bruto = _varrer_a_steam(pids_da_steam(agora=agora), agora)[0]
    if nos is None:
        return {no: list(pids) for no, pids in bruto.items()}
    interesse = {str(n) for n in nos}
    return {no: list(pids) for no, pids in bruto.items() if no in interesse}


def _varrer_a_steam(
    pids: Iterable[int], agora: float
) -> tuple[dict[str, list[int]], bool]:
    holders: dict[str, list[int]] = {}
    deadline = agora + ORCAMENTO_DA_VARREDURA_S
    CONTAGEM["varreduras_da_steam"] += 1
    for pid in pids:
        fd_dir = f"/proc/{pid}/fd"
        try:
            entries = os.listdir(fd_dir)
        except OSError:
            continue
        for fd in entries:
            if time.monotonic() > deadline:
                CONTAGEM["truncadas"] += 1
                return holders, False
            target = ""
            with contextlib.suppress(OSError):
                target = os.readlink(os.path.join(fd_dir, fd))
            if not target.startswith("/dev/hidraw"):
                continue
            pids_do_no = holders.setdefault(target, [])
            if pid not in pids_do_no:
                pids_do_no.append(pid)
    return holders, True


def _ficha_dos_hidraw() -> tuple[int, ...] | None:
    dono = _ode.dono_armado()
    if dono is None:
        return None
    raiz = dono.raiz_dos_nos
    return dono.ficha((raiz, _ode.NOMES), (raiz, _ode.CRIACOES), (raiz, _ode.PERMISSOES))


def _os_hidraw(raiz: str = _ode.RAIZ_DOS_NOS) -> list[str]:
    try:
        nomes = os.listdir(raiz)
    except OSError:
        return []
    return sorted(os.path.join(raiz, n) for n in nomes if n.startswith(_ode.PREFIXO_DOS_NOS))


def _por_inode(nos: Iterable[str], firma: Callable[[str], object | None]) -> dict[int, str]:
    alvos: dict[int, str] = {}
    for no in nos:
        f = firma(no)
        if isinstance(f, tuple) and f and isinstance(f[0], int):
            alvos[f[0]] = no
    return alvos


_Holders = tuple[dict[str, list[int]], bool]


class MemoriaDaSteam:
    def __init__(
        self,
        vigia: OlharDosNos,
        *,
        ficha: Callable[[], tuple[int, ...] | None] = _ficha_dos_hidraw,
        nos: Callable[[], list[str]] = _os_hidraw,
        pids: Callable[..., list[int]] = pids_da_steam,
        varrer: Callable[[Iterable[int], float], _Holders] = _varrer_a_steam,
        firma: Callable[[str], object | None] | None = None,
    ) -> None:
        self._vigia = vigia
        self._ficha, self._nos, self._pids, self._varrer = ficha, nos, pids, varrer
        self._firma = firma if firma is not None else firma_do_no
        self._trava = threading.Lock()
        self._ficha_vista: tuple[int, ...] | None = None
        self._lista: list[str] = []
        self._pids_vistos: tuple[int, ...] | None = None
        self._resposta: dict[str, list[int]] = {}
        self._pendente = True

    def __call__(self) -> dict[str, list[int]]:
        with self._trava:
            agora = time.monotonic()
            ficha = self._ficha()
            if ficha is None or ficha != self._ficha_vista:
                self._lista = self._nos()
                self._ficha_vista = ficha
                self._pendente = True
            if not self._lista:
                self._resposta = {}
                return {}
            mexeu = self._vigia.mexeram(_por_inode(self._lista, self._firma))
            pids = tuple(self._pids(agora=agora))
            if not pids:
                self._pids_vistos, self._resposta = pids, {}
                return {}
            if ficha is None or mexeu or self._pendente or pids != self._pids_vistos:
                self._resposta, inteira = self._varrer(pids, agora)
                self._pids_vistos = pids
                self._pendente = not inteira
            return {no: list(p) for no, p in self._resposta.items()}


_MEMORIA_DA_STEAM: MemoriaDaSteam | None = None


def ligar_a_memoria_da_steam(vigia: OlharDosNos) -> None:
    global _MEMORIA_DA_STEAM
    if _MEMORIA_DA_STEAM is None:
        _MEMORIA_DA_STEAM = MemoriaDaSteam(vigia)


ORCAMENTO_DA_VARREDURA_AMPLA_S: float = 0.5


def holders_de_hidraw_de_qualquer_um(
    nos: Iterable[str] | None = None,
) -> dict[str, list[int]]:
    interesse = {str(n) for n in nos} if nos is not None else None
    holders: dict[str, list[int]] = {}
    deadline = time.monotonic() + ORCAMENTO_DA_VARREDURA_AMPLA_S
    CONTAGEM["varreduras"] += 1
    try:
        pids = os.listdir("/proc")
    except OSError:
        return holders
    for entrada in pids:
        if not entrada.isdigit():
            continue
        fd_dir = f"/proc/{entrada}/fd"
        try:
            entries = os.listdir(fd_dir)
        except OSError:
            continue
        for fd in entries:
            if time.monotonic() > deadline:
                CONTAGEM["truncadas"] += 1
                return holders
            target = ""
            with contextlib.suppress(OSError):
                target = os.readlink(os.path.join(fd_dir, fd))
            if not target.startswith("/dev/hidraw"):
                continue
            if interesse is not None and target not in interesse:
                continue
            pids_do_no = holders.setdefault(target, [])
            pid = int(entrada)
            if pid not in pids_do_no:
                pids_do_no.append(pid)
    return holders


def escritores_crus_alheios(
    nos: Iterable[str] | None = None,
    *,
    meu_pid: int | None = None,
) -> dict[str, list[int]]:
    eu = os.getpid() if meu_pid is None else int(meu_pid)
    try:
        pai = os.getppid()
    except OSError:  # pragma: no cover
        pai = -1
    bruto = holders_de_hidraw_de_qualquer_um(nos)
    vistos: dict[int, bool] = {eu: True, pai: True}

    def do_produto(pid: int) -> bool:
        if pid not in vistos:
            vistos[pid] = processo_do_produto(pid, servico=eu)
        return vistos[pid]

    return {
        no: alheios
        for no, pids in bruto.items()
        if (alheios := [p for p in pids if not do_produto(p)])
    }


_FUNDO_DA_ASCENDENCIA = 16

_PACOTE = "hefesto_dualsense4unix"


def _ler_do_proc(pid: int, nome: str) -> bytes:
    try:
        with open(f"/proc/{int(pid)}/{nome}", "rb") as fh:
            return fh.read()
    except (OSError, ValueError):
        return b""


def _pai_de(pid: int) -> int | None:
    bruto = _ler_do_proc(pid, "stat").decode("utf-8", "replace")
    campos = bruto[bruto.rfind(")") + 1:].split()
    return int(campos[1]) if len(campos) > 1 and campos[1].isdigit() else None


def _descende_do_servico(pid: int, servico: int) -> bool:
    atual: int | None = pid
    for _ in range(_FUNDO_DA_ASCENDENCIA):
        atual = _pai_de(atual) if atual is not None else None
        if atual is None or atual <= 1:
            return False
        if atual == servico:
            return True
    return False


_MARCA_DA_EXTENSAO = b"HEFESTO_MOD_ID="


def _e_extensao(pid: int) -> bool:
    return any(v.startswith(_MARCA_DA_EXTENSAO) for v in _ler_do_proc(pid, "environ").split(b"\0"))


def _argv_de(pid: int) -> list[str]:
    return [a.decode("utf-8", "replace") for a in _ler_do_proc(pid, "cmdline").split(b"\0") if a]


def _o_programa(argv: list[str]) -> tuple[str, str] | None:
    i = 1
    while i < len(argv):
        arg = argv[i]
        if arg == "-m":
            return ("-m", argv[i + 1]) if i + 1 < len(argv) else None
        if arg.startswith("-m") and len(arg) > 2:
            return ("-m", arg[2:])
        if arg in ("-c", "-"):
            return None
        if arg in ("-X", "-W"):
            i += 2
            continue
        if not arg.startswith("-"):
            return ("arquivo", arg)
        i += 1
    return None


def raizes_do_produto(servico: int | None = None) -> tuple[str, ...]:
    from pathlib import Path

    from hefesto_dualsense4unix.utils.xdg_paths import data_dir

    pacote = Path(__file__).resolve().parent.parent
    raizes = {str(pacote), str(pacote.parent.parent / "scripts")}
    raizes.add(str(data_dir().resolve() / "scripts"))
    if servico is not None:
        argv = _argv_de(servico)
        programa = _o_programa(argv) if argv else None
        if programa is not None and programa[0] == "arquivo":
            raizes.add(os.path.realpath(programa[1]))
    return tuple(sorted(raizes))


def _dentro(caminho: str, raizes: Iterable[str]) -> bool:
    for raiz in raizes:
        with contextlib.suppress(ValueError):
            if os.path.commonpath([caminho, raiz]) == raiz:
                return True
    return False


def _e_python(pid: int) -> bool:
    try:
        exe = os.readlink(f"/proc/{int(pid)}/exe")
    except (OSError, ValueError):
        return False
    nome = os.path.basename(exe.removesuffix(" (deleted)"))
    return nome == "python" or (nome.startswith("python") and nome[6:].replace(".", "").isdigit())


def _modulo_do_produto(nome: str) -> bool:
    partes = nome.split(".")
    if partes[0] != _PACOTE or not all(p.isidentifier() for p in partes):
        return False
    from pathlib import Path

    base = Path(__file__).resolve().parent.parent.joinpath(*partes[1:])
    return base.with_suffix(".py").is_file() if len(partes) > 1 and not base.is_dir() else (
        (base / "__init__.py").is_file() or (base / "__main__.py").is_file())


def processo_do_produto(pid: int, *, servico: int | None = None) -> bool:
    if servico is not None and _descende_do_servico(pid, servico) and _e_extensao(pid):
        return True
    if not _e_python(pid):
        return False
    argv = _argv_de(pid)
    programa = _o_programa(argv) if argv else None
    if programa is None:
        return False
    tipo, alvo = programa
    if tipo == "-m":
        return _modulo_do_produto(alvo)
    if not os.path.isabs(alvo):
        try:
            alvo = os.path.join(os.readlink(f"/proc/{int(pid)}/cwd"), alvo)
        except (OSError, ValueError):
            return False
    return _dentro(os.path.realpath(alvo), raizes_do_produto(servico))


@dataclass(frozen=True)
class Veredito:
    sondado_em: float | None = None
    por_no: Mapping[str, tuple[int, ...]] = field(default_factory=dict)

    @property
    def sondado(self) -> bool:
        return self.sondado_em is not None

    def segurado(self, no: str | None) -> bool:
        return bool(no) and bool(self.por_no.get(str(no)))

    def pids(self, no: str | None) -> tuple[int, ...]:
        return tuple(self.por_no.get(str(no), ())) if no else ()

    @property
    def nos_segurados(self) -> tuple[str, ...]:
        return tuple(sorted(n for n, pids in self.por_no.items() if pids))

    @property
    def algum(self) -> bool:
        return bool(self.nos_segurados)


    def pids_vivos(
        self, no: str | None, *, vivo: Callable[[int], bool] | None = None
    ) -> tuple[int, ...]:
        olhar = processo_vivo if vivo is None else vivo
        return tuple(p for p in self.pids(no) if olhar(p))

    def segurado_de_fato(
        self, no: str | None, *, vivo: Callable[[int], bool] | None = None
    ) -> bool:
        return bool(self.pids_vivos(no, vivo=vivo))

    def nos_segurados_de_fato(
        self, *, vivo: Callable[[int], bool] | None = None
    ) -> tuple[str, ...]:
        return tuple(
            sorted(n for n in self.por_no if self.segurado_de_fato(n, vivo=vivo))
        )


Sonda = Callable[[Iterable[str] | None], Mapping[str, list[int]]]


class SentinelaDeEscritorCru:
    def __init__(
        self,
        *,
        sonda: Sonda | None = None,
        validade_s: float = VALIDADE_DO_VEREDITO_S,
        vigia: OlharDosNos | None = None,
        firma: Callable[[str], object | None] | None = None,
    ) -> None:
        self._sonda: Sonda = (
            sonda if sonda is not None else escritores_crus_alheios
        )
        self._validade_s = float(validade_s)
        self._veredito = Veredito()
        self._ja_sondou = False
        self._vigia = vigia
        self._firma: Callable[[str], object | None] = firma if firma is not None else firma_do_no
        self._pendente = True
        self._mesa_sondada: frozenset[str] = frozenset()

    @property
    def veredito(self) -> Veredito:
        return self._veredito

    def fresco(self, agora: float) -> bool:
        em = self._veredito.sondado_em
        return em is not None and (float(agora) - em) < self._validade_s

    def sondar(
        self, nos: Iterable[str], agora: float, *, forcar: bool = False
    ) -> tuple[Veredito, tuple[str, ...]]:
        alvos = [str(n) for n in nos if n]
        if not alvos:
            return self._veredito, ()
        if self._vigia is not None:
            mexeu = self._vigia.mexeram(_por_inode(alvos, self._firma))
            self._pendente = self._pendente or mexeu or frozenset(alvos) != self._mesa_sondada
            if not self._pendente:
                return self._veredito, ()
        if not forcar and self.fresco(agora):
            return self._veredito, ()
        if forcar:
            invalidar_pids_da_steam()
        truncadas = CONTAGEM["truncadas"]
        try:
            bruto = self._sonda(alvos)
        except Exception as exc:
            logger.debug("escritor_cru_sonda_falhou", err=str(exc))
            return self._veredito, ()
        self._pendente = CONTAGEM["truncadas"] != truncadas
        self._mesa_sondada = frozenset(alvos)
        por_no = {
            str(no): tuple(int(p) for p in pids)
            for no, pids in dict(bruto).items()
            if pids
        }
        antes = set(self._veredito.nos_segurados)
        primeira = not self._ja_sondou
        novo = Veredito(sondado_em=float(agora), por_no=por_no)
        self._veredito = novo
        self._ja_sondou = True
        if primeira:
            return novo, ()
        return novo, tuple(n for n in novo.nos_segurados if n not in antes)


PASSO_DA_VIGIA_S: float = 0.5

INTERVALO_DA_REAFIRMACAO_S: float = 0.9

INTERVALO_DA_SONDA_COM_SEQUESTRO_S: float = 2.0

INTERVALO_DA_SONDA_SEM_INOTIFY_S: float = 5.0


def no_alcancavel(no: str) -> bool:
    try:
        return os.access(no, os.R_OK | os.W_OK)
    except Exception:  # pragma: no cover
        return True


def firma_do_no(no: str) -> tuple[int, int] | None:
    try:
        st = os.stat(no)
    except OSError:
        return None
    return (int(st.st_ino), int(st.st_ctime_ns))


@dataclass(frozen=True)
class PassoDaVigia:
    sondou: bool = False
    novos: tuple[str, ...] = ()
    soltos: tuple[str, ...] = ()
    a_reafirmar: tuple[str, ...] = ()
    pids: Mapping[str, tuple[int, ...]] = field(default_factory=dict)


class VigiaDoSequestro:
    def __init__(
        self,
        *,
        sonda: Sonda | None = None,
        alcancavel: Callable[[str], bool] | None = None,
        vivo: Callable[[int], bool] | None = None,
        firma: Callable[[str], object | None] | None = None,
        vigia: OlharDosNos | None = None,
        intervalo_da_sonda_s: float = INTERVALO_DA_SONDA_SEM_INOTIFY_S,
        intervalo_com_sequestro_s: float = INTERVALO_DA_SONDA_COM_SEQUESTRO_S,
        intervalo_da_reafirmacao_s: float = INTERVALO_DA_REAFIRMACAO_S,
    ) -> None:
        self._sonda: Sonda = sonda if sonda is not None else escritores_crus_alheios
        self._alcancavel = alcancavel if alcancavel is not None else no_alcancavel
        self._vivo = vivo if vivo is not None else processo_vivo
        self._firma: Callable[[str], object | None] = (
            firma if firma is not None else firma_do_no
        )
        self._firma_sondada: dict[str, object] = {}
        self._intervalo_da_sonda_s = float(intervalo_da_sonda_s)
        self._intervalo_com_sequestro_s = float(intervalo_com_sequestro_s)
        self._intervalo_da_reafirmacao_s = float(intervalo_da_reafirmacao_s)
        self._por_no: dict[str, tuple[int, ...]] = {}
        self._sondado_em: float | None = None
        self._reafirmado_em: dict[str, float] = {}
        self._reescritas: dict[str, int] = {}
        self._anunciados: dict[str, tuple[int, ...]] = {}
        self._vigilante = False
        self._vigia = vigia
        self._pendente = False

    @property
    def vigilante(self) -> bool:
        return self._vigilante

    @property
    def sequestrados(self) -> Mapping[str, tuple[int, ...]]:
        return dict(self._por_no)

    def reescritas(self, no: str) -> int:
        return self._reescritas.get(str(no), 0)

    def quer_sondar(self, nos: Iterable[str], agora: float) -> bool:
        alvos = {str(n) for n in nos if n}
        self._esquecer_fora(alvos)
        self._soltar_os_mortos()
        self._vigilante = bool(self._por_no)
        if self._vigia is not None:
            mexeu = self._vigia.mexeram(_por_inode(alvos, self._firma))
            self._pendente = self._pendente or mexeu
        if self._firmas_mudaram(alvos):
            return True
        if self._vigia is not None and self._pendente and alvos:
            return True
        abertos_sem_dono = self._vigia is None and any(
            n not in self._por_no and self._alcancavel(n) for n in alvos
        )
        if not (abertos_sem_dono or self._por_no):
            return False
        if self._sondado_em is None:
            return True
        intervalo = (
            self._intervalo_da_sonda_s
            if abertos_sem_dono
            else self._intervalo_com_sequestro_s
        )
        return (float(agora) - self._sondado_em) >= intervalo

    def passo(
        self, nos: Iterable[str], agora: float, *, sondar: bool
    ) -> PassoDaVigia:
        agora = float(agora)
        alvos = sorted({str(n) for n in nos if n})
        sondou = False
        if sondar and alvos:
            firmas = {n: self._firma(n) for n in alvos}
            try:
                bruto = self._sonda(alvos)
            except Exception as exc:
                logger.debug("vigia_do_sequestro_sonda_falhou", err=str(exc))
            else:
                sondou = True
                self._pendente = False
                self._sondado_em = agora
                self._firma_sondada = {
                    n: f for n, f in firmas.items() if f is not None
                }
                self._por_no = {
                    str(no): tuple(p for p in (int(x) for x in pids) if self._vivo(p))
                    for no, pids in dict(bruto).items()
                    if str(no) in alvos and pids
                }
                self._por_no = {no: pids for no, pids in self._por_no.items() if pids}
        antes = self._anunciados
        novos = tuple(n for n in sorted(self._por_no) if n not in antes)
        soltos = tuple(n for n in sorted(antes) if n not in self._por_no)
        pids = {n: self._por_no[n] for n in novos}
        pids.update({n: antes[n] for n in soltos})
        self._anunciados = dict(self._por_no)
        for no in soltos:
            self._reafirmado_em.pop(no, None)
        presentes = set(alvos)
        a_reafirmar = tuple(
            sorted(
                {
                    n
                    for n in self._por_no
                    if n in novos
                    or (agora - self._reafirmado_em.get(n, float("-inf")))
                    >= self._intervalo_da_reafirmacao_s
                }
                | {n for n in soltos if n in presentes}
            )
        )
        self._vigilante = self._vigilante or bool(self._por_no)
        return PassoDaVigia(
            sondou=sondou,
            novos=novos,
            soltos=soltos,
            a_reafirmar=a_reafirmar,
            pids=pids,
        )

    def reafirmado(self, nos: Iterable[str], agora: float) -> None:
        for no in (str(n) for n in nos):
            if no not in self._por_no:
                continue
            self._reafirmado_em[no] = float(agora)
            self._reescritas[no] = self._reescritas.get(no, 0) + 1

    def encerrar(self, no: str) -> int:
        return self._reescritas.pop(str(no), 0)

    def _soltar_os_mortos(self) -> None:
        vivos = {
            no: tuple(p for p in pids if self._vivo(p)) for no, pids in self._por_no.items()
        }
        for no, pids in vivos.items():
            if pids != self._por_no[no]:
                self._firma_sondada.pop(no, None)
        self._por_no = {no: pids for no, pids in vivos.items() if pids}

    def _firmas_mudaram(self, alvos: set[str]) -> bool:
        for no in alvos:
            firma = self._firma(no)
            if firma is not None and firma != self._firma_sondada.get(no):
                return True
        return False

    def _esquecer_fora(self, alvos: set[str]) -> None:
        for no in [n for n in self._por_no if n not in alvos]:
            del self._por_no[no]
        for no in [n for n in self._reafirmado_em if n not in alvos]:
            del self._reafirmado_em[no]
        for no in [n for n in self._firma_sondada if n not in alvos]:
            del self._firma_sondada[no]


__all__ = [
    "CONTAGEM",
    "INTERVALO_DA_REAFIRMACAO_S",
    "INTERVALO_DA_SONDA_COM_SEQUESTRO_S",
    "INTERVALO_DA_SONDA_SEM_INOTIFY_S",
    "MAX_PIDS_DA_STEAM",
    "ORCAMENTO_DA_VARREDURA_AMPLA_S",
    "ORCAMENTO_DA_VARREDURA_DE_PIDS_S",
    "ORCAMENTO_DA_VARREDURA_S",
    "PASSO_DA_VIGIA_S",
    "VALIDADE_DO_VEREDITO_S",
    "MemoriaDaSteam",
    "OlharDosNos",
    "PassoDaVigia",
    "SentinelaDeEscritorCru",
    "Sonda",
    "Veredito",
    "VigiaDoSequestro",
    "escritores_crus_alheios",
    "firma_do_no",
    "holders_de_hidraw",
    "holders_de_hidraw_de_qualquer_um",
    "invalidar_pids_da_steam",
    "ligar_a_memoria_da_steam",
    "no_alcancavel",
    "pids_da_steam",
    "processo_vivo",
]
