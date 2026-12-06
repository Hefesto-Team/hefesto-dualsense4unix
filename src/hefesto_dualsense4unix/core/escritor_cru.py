"""ESCRITOR-CRU-01: enxergar o escritor que a classe LED não vê.

- **Medido na madrugada de 16/08/2026, e a hipótese é DO USUÁRIO**, levantada
  enquanto se perseguia outra pista. Par de eliminação completo, nada mais
  tocado entre os dois lados:

  ===================  ==========================================
  COM a Steam aberta   a barra fica APAGADA depois de cada comando
  SEM a Steam          a barra volta ao verde sozinha
  ===================  ==========================================

O DEFEITO DE INSTRUMENTO, que é o que este módulo cura
======================================================
A casa tinha UM detector de escritor alheio — o ``verify=True`` do
:meth:`core.sysfs_leds.SysfsLedNode.set_rgb`, que re-lê ``multi_intensity`` e
compara com o que pedimos. Ele **não vê a Steam**, e a docstring daquele
arquivo já dizia por quê desde 12/08: *"escrita CRUA por hidraw que não passa
pela classe LED segue INVISÍVEL a esta re-leitura"*. A Steam escreve assim.

A medição fecha o círculo: ``lightbar_escritor_estrangeiro`` deu **ZERO em três
horas** com as barras apagadas na mesa. O detector estava ligado, funcionando, e
cego — que é pior do que não existir, porque o silêncio dele foi lido como
"ninguém está escrevendo".

POR QUE O CONTADOR É O ``fd``, E NÃO A COR
==========================================
Três caminhos foram considerados para responder *"quem escreveu preto?"* — a
pergunta que a canônica faz desde 12/08 (``dualsense-referencia-canonica.md``)
e que nunca teve ensaio:

1. **Reler a cor pelo próprio hidraw (feature report).** É o item 5.1 do estudo
   ``A-LIGHTBAR-TRAVADA``, e continua sendo a régua que falta — mas **nenhum
   dos dezessete feature reports lidos em 14-15/08 é conhecido por devolver
   estado de LED** (o ``0x22`` nunca foi lido por este projeto, o ``0xf6`` tem
   546 bytes e não é nomeado em documento nenhum). Além disso, ``GET_FEATURE``
   por Bluetooth exige retry contra o ``REPORT_REQ_TIMEOUT`` de 3 s do BlueZ.
   Isso é **ensaio no aparelho**, não detector de regime;
2. **Comparar o pedido com o que o aparelho reporta.** O report de INPUT do
   DualSense não carrega a cor da barra. Não há o que comparar;
3. **Ver quem SEGURA o nó** — ``/proc/<pid>/fd``. Foi o que a madrugada
   observou (*"a Steam segurava os OITO hidraw"*), custa ~6 ms para ~4600 fds
   (medido no estudo do broker), funciona sem root para processos do mesmo
   usuário, e **não toca o aparelho**.

Este módulo é o (3). Ele responde ``quem segura``, e é honesto sobre a
diferença: **segurar não é escrever.** Um ``fd`` aberto pela Steam é estado
NORMAL — a casa já dizia isso em ``app/actions/external_controllers.py``. Por
isso o veredito daqui **nunca** licencia repintura em regime: ele licencia
UMA reafirmação no fim da sequência (``GATILHO-DA-COR-01``) e, na aba Status,
a frase honesta de que a cor mostrada é a PEDIDA.

**NOTA DATADA — 23/09/2026, e a regra acima mudou por decisão de produto.** O Hefesto
manda sempre: se a Steam sequestra o controle, o Hefesto corrige no segundo
seguinte (STEAM-NO-FISICO-01). O SENTINELA continua licenciando uma reafirmação só; a
:class:`VigiaDoSequestro`, no fim deste módulo, licencia a reescrita da barra e
do número a cada segundo ENQUANTO um processo alheio segurar o nó — e só a barra
e o número, nunca vibração, gatilho ou áudio (o que zerou motor alheio no
RUMBLE-SEM-DONO-01 era um report que levava os motores).

O QUE ELE NÃO VÊ, dito antes que alguém descubra do jeito caro
==============================================================
- **A sonda padrão varre todo processo que segura o nó**, não só a Steam: a sentinela e a
  vigia usam :func:`escritores_crus_alheios`, que lê ``/proc/*/fd`` e tira o próprio serviço,
  o pai dele e quem roda um programa do produto. Segurar não é escrever: um jogo fora do Steam
  ou outro daemon de controle entra na lista do mesmo jeito, e a Steam é só o escritor que o
  ensaio mediu. :func:`pids_da_steam` serve a quem quer só a Steam, e a sonda padrão não o usa;
- **Não sabe QUANDO a Steam escreveu**, só que pode. Daí a rate-limit não vir
  daqui: quem decide a frequência é o gatilho;
- **Degrada em silêncio.** Sem ``/proc``, sem permissão, orçamento estourado —
  devolve o que juntou. Ausência de veredito é "não sondado", **nunca**
  "ninguém segura".
"""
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

PGREP_TIMEOUT_S: float = ORCAMENTO_DA_VARREDURA_DE_PIDS_S

_AGULHA_DA_STEAM_NA_CMDLINE = "steamrt64/steam"

_COMM_EXATO_DA_STEAM = "steam"

VALIDADE_DO_VEREDITO_S: float = 5.0

_ultima_foto_de_pids: tuple[float, tuple[int, ...]] | None = None

CONTAGEM: dict[str, int] = {"varreduras": 0, "varreduras_da_steam": 0, "truncadas": 0}


class OlharDosNos(Protocol):
    """O ``VigiaDosNos`` (``integrations/quem_segura_o_pad``), injetado por quem monta: ``mexeram``
    diz se alguém abriu ou fechou um dos nós ``{inode: caminho}`` desde a última pergunta."""

    def mexeram(self, alvos: dict[int, str]) -> bool: ...


def invalidar_pids_da_steam() -> None:
    """Joga fora a foto de PIDs: a próxima chamada varre `/proc` de verdade."""
    global _ultima_foto_de_pids
    _ultima_foto_de_pids = None


def processo_vivo(pid: int) -> bool:
    """Ainda existe processo com este PID?"""
    try:
        return os.path.exists(f"/proc/{int(pid)}")
    except Exception:  # pragma: no cover
        return True


def _comm_de_pid(pid: str | int) -> str:
    """``comm`` de um pid — o nome de processo que o ``pgrep -x`` compara."""
    try:
        with open(f"/proc/{pid}/comm", "rb") as fh:
            return fh.read().decode("utf-8", "replace").strip()
    except OSError:
        return ""


def pids_da_steam(*, agora: float | None = None, forcar: bool = False) -> list[int]:
    """PIDs do processo Steam por varredura de ``/proc`` — sem forkar nada.

    A pergunta é quem pode segurar o hidraw, e não a do ``steam_running``; o
    contrato é **idêntico** ao do par de ``pgrep`` que estava aqui até
    06/09/2026: ``steamrt64/steam`` na cmdline (o runtime pelo PATH; nunca
    ``steam`` solto — o falso-positivo histórico do earlyoom) e ``comm``
    exatamente ``steam`` (instalações fora do runtime). Best-effort: qualquer
    falha devolve o que juntou.

    A LEITURA DA CMDLINE É A DA PERF-PROC-SCAN-01
    =============================================
    DAEMON-ACORDADO-01/E2 (06/09/2026). A PERF-PROC-SCAN-01 já tinha trocado um
    ``pgrep -f`` por varredura nativa em ``integrations/steam_launch_options``
    (12/08/2026), medindo este mesmo defeito e escrevendo esta mesma conta —
    **e esta função era a cópia que ficou de fora daquela troca.** Por isso a função
    não ganha varredura própria: importa :func:`cmdline_de_pid` de lá. Duas
    varreduras de ``/proc`` no mesmo daemon seriam duas verdades sobre o mesmo
    ``/proc``, que é a família de defeito que a casa acabou de pagar.

    O QUE O FORK CUSTAVA, medido em 25/08/2026 na máquina do usuário
    ==========================================================
    Janela do Hefesto ABERTA e um DualSense no cabo: o par de ``pgrep`` daqui
    saía a cada 3,3 s (o ritmo do ``controller.list``), e **um** ``pgrep``
    custa 2.533 ``read()`` e 724 KB de ``rchar`` nesta máquina — 61 % das
    leituras e 84 % dos bytes do daemon não eram do controle. O ``pgrep`` lê
    CINCO arquivos por processo (``status``, ``stat``, ``cmdline``, ``cgroup``,
    ``ctty``) e paga ``fork`` + ``execve``, com o ``PATH`` errando cinco vezes
    antes de achar o binário.

    A varredura lê **no máximo DOIS** arquivos por pid (``comm``, e ``cmdline``
    só quando o ``comm`` não resolveu), sem ``fork`` e sem ``execve``. O
    ``comm`` vem primeiro porque é o que pode dispensar o segundo ``open``.

    **O NÚMERO É MEDIDO, e ele NÃO é "custo zero".** Nesta máquina, 430
    processos vivos, as duas formas rodadas cinco vezes cada e contadas pelo
    delta de ``syscr`` de ``/proc/self/io`` — a régua do "buraco" que a
    DAEMON-ACORDADO-01 inventou porque ``ptrace_scope=1`` proíbe ``strace``, e
    que serve aqui porque ``/proc/<pid>/io`` **soma o que o filho colhido
    gastou**, que é justamente o custo do ``pgrep``:

      ==================  ================  ==============
      forma               ``read()``/chamada  tempo/chamada
      ==================  ================  ==============
      varredura nativa            1.465          3,8 ms
      par de ``pgrep``            3.859         20,8 ms
      ==================  ================  ==============

    **2,6x menos ``read()`` e 5,5x menos tempo de parede**, mais os dois
    ``fork``/``execve`` que deixam de existir. Uma versão anterior desta
    docstring anunciava "~5x menos", por analogia com a PERF-PROC-SCAN-01 e
    sem medir: nos ``read()`` são 2,6x, e o 5x só aparece no relógio. Quem
    quiser o custo em zero depende do cache abaixo, não desta varredura.

    **A equivalência também é medida**, e com uma agulha que ACHA processos —
    uma régua que só sabe devolver lista vazia (a Steam fechada) não mede nada.
    Três agulhas, cada uma comparada contra o ``pgrep`` de verdade: a da Steam,
    ``/usr/lib/systemd``/``systemd`` (7 pids) e ``zsh``/``zsh`` (6 pids). Os
    três conjuntos saíram IGUAIS, inclusive sobre a isca — o processo que casa
    porque a agulha está na cmdline DELE, que o ``_STEAM_LAUNCH_RE`` já
    documenta como risco residual e que as duas formas enxergam igual.

    O CACHE, e o que ele paga
    =========================
    **O resultado vale ``VALIDADE_DO_VEREDITO_S`` (BG-03, 25/08/2026).**
    ``agora`` é injetável pelo mesmo motivo do ``GatilhoDeFimDeSequencia``:
    exercitar cinco segundos de validade em microssegundos de teste.
    ``forcar`` ignora a foto.

    **O preço, dito antes que alguém descubra do jeito caro:** a lista de PIDs
    pode estar até ``VALIDADE_DO_VEREDITO_S`` atrasada. A Steam que ABRIU há
    três segundos ainda não aparece, e quem lê isso responde "não vi ninguém
    segurando". É o mesmo atraso que o veredito do sentinela já tinha; a
    varredura de ``/proc/<pid>/fd`` continua fresca a cada chamada — só a lista
    de pids é que envelhece.

    **A VARREDURA QUE NÃO TERMINOU NÃO CARIMBA A FOTO**, e isto é uma correção
    de comportamento, não um efeito colateral: o ``pgrep`` que estourava o
    ``timeout`` carimbava mesmo assim, transformando uma leitura que não
    aconteceu em cinco segundos de "a Steam não está aberta". É a mentira que
    a casa proíbe (ausência ≠ negativo) e que o ``_steam_launch_cmdline`` já
    recusava na camada 4. O preço da correção: numa máquina onde varrer
    ``/proc`` passe de ``ORCAMENTO_DA_VARREDURA_DE_PIDS_S``, cada chamada paga
    o orçamento inteiro. O teto é 1,0 s contra os 4,2 ms que a varredura de
    ``/proc`` mediu — ~200x de folga —, então chegar lá já é patológico.
    """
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
    """Mapa ``/dev/hidrawN`` -> PIDs do Steam que seguram o nó.

    Sonda OPCIONAL e degradável, restrita aos PIDs do Steam (nunca
    ``/proc/*/fd`` de todos os processos) — funciona sem sudo para processos
    do mesmo usuário. Estourou o orçamento/permissão, devolve o que tem; quem
    consome trata ausência como "não sondado", NUNCA como "ninguém segura".

    ``nos`` filtra o resultado aos nós que interessam (os DualSense da mesa);
    ``None`` devolve todos os hidraw que a Steam segura — é a forma que o
    inventário de externos (8BIT-01) usa.

    O relógio é lido **uma vez** e serve às duas contas — o orçamento da
    varredura e a validade da foto de PIDs. É o que faz o caminho da janela
    inteiro (``controller.list`` → aqui → :func:`pids_da_steam`) obedecer a um
    relógio só, inclusive o falso dos testes.
    """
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
    """``(holders, inteira)``: todo ``/dev/hidraw*`` que estes PIDs seguram, no orçamento."""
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
    """A geração dos ``/dev/hidraw*`` no dono do evento; None sem ele (sem memória)."""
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
    """Quem da Steam segura cada hidraw, varrido só depois do evento.

    Varre quando o conjunto de ``/dev/hidraw*`` muda (o dono do evento), alguém abre ou fecha um
    deles (o ``vigia``), os PIDs da Steam mudam ou a varredura anterior estourou o orçamento;
    fora disso, a resposta guardada. Sem hidraw nenhum ou sem Steam, nada se varre
    (QUEM-SEGURA-O-HIDRAW-SE-SABE-PELO-INOTIFY-01).
    """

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
    """Liga, uma vez por processo, a memória de :func:`holders_de_hidraw` sobre este ``vigia``."""
    global _MEMORIA_DA_STEAM
    if _MEMORIA_DA_STEAM is None:
        _MEMORIA_DA_STEAM = MemoriaDaSteam(vigia)


ORCAMENTO_DA_VARREDURA_AMPLA_S: float = 0.5


def holders_de_hidraw_de_qualquer_um(
    nos: Iterable[str] | None = None,
) -> dict[str, list[int]]:
    """Mapa ``/dev/hidrawN`` -> PIDs de QUALQUER processo que segure o nó."""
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
    """Os nós de :func:`holders_de_hidraw_de_qualquer_um` TIRANDO os processos do produto.

    Do produto (:func:`processo_do_produto`): o serviço, o pai dele, as extensões que ele abriu e
    quem roda um programa do produto. Nó que só o produto segura não vira chave.
    """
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
    """O arquivo ``/proc/<pid>/<nome>``, ou vazio quando não se lê."""
    try:
        with open(f"/proc/{int(pid)}/{nome}", "rb") as fh:
            return fh.read()
    except (OSError, ValueError):
        return b""


def _pai_de(pid: int) -> int | None:
    """O ``ppid`` de ``/proc/<pid>/stat`` (o campo depois do estado, após o ``comm``)."""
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
    """O ambiente tem o ``HEFESTO_MOD_ID`` que o supervisor dá a toda extensão; a Steam e o jogo
    que o serviço abre pelo ``fora_do_servico`` não o têm."""
    return any(v.startswith(_MARCA_DA_EXTENSAO) for v in _ler_do_proc(pid, "environ").split(b"\0"))


def _argv_de(pid: int) -> list[str]:
    return [a.decode("utf-8", "replace") for a in _ler_do_proc(pid, "cmdline").split(b"\0") if a]


def _o_programa(argv: list[str]) -> tuple[str, str] | None:
    """``("-m", nome)`` ou ``("arquivo", caminho)`` que o Python de ``argv`` roda."""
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
    """As pastas cujo programa é do produto: o pacote, os ``scripts`` ao lado dele e na pasta
    de dados, e o programa que o próprio serviço roda."""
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
    """O ``-m nome`` é um módulo que existe neste pacote (sem importar nada)."""
    partes = nome.split(".")
    if partes[0] != _PACOTE or not all(p.isidentifier() for p in partes):
        return False
    from pathlib import Path

    base = Path(__file__).resolve().parent.parent.joinpath(*partes[1:])
    return base.with_suffix(".py").is_file() if len(partes) > 1 and not base.is_dir() else (
        (base / "__init__.py").is_file() or (base / "__main__.py").is_file())


def processo_do_produto(pid: int, *, servico: int | None = None) -> bool:
    """O processo ``pid`` é do produto, provado pelo ``/proc`` e nunca pelo nome.

    Do produto: uma extensão que o serviço abriu (descende dele e tem o ambiente da extensão;
    a Steam ou o jogo que o serviço abre sem unidade própria descende dele e segue de fora), ou
    um Python cujo programa mora numa :func:`raizes_do_produto` (a janela, as ferramentas) ou é
    um módulo do pacote que este processo acha no próprio pacote (a bandeja, o ``-m``).
    """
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
    """O que a última sonda viu. Imutável de propósito: é uma FOTO, não estado."""

    sondado_em: float | None = None
    por_no: Mapping[str, tuple[int, ...]] = field(default_factory=dict)

    @property
    def sondado(self) -> bool:
        """True se ALGUMA sonda já rodou (o veredito significa alguma coisa)."""
        return self.sondado_em is not None

    def segurado(self, no: str | None) -> bool:
        """True se ESTE nó hidraw tem um escritor cru em potencial."""
        return bool(no) and bool(self.por_no.get(str(no)))

    def pids(self, no: str | None) -> tuple[int, ...]:
        """PIDs que seguram este nó (vazio = nenhum, ou não sondado)."""
        return tuple(self.por_no.get(str(no), ())) if no else ()

    @property
    def nos_segurados(self) -> tuple[str, ...]:
        """Os nós com escritor cru em potencial, ordenados."""
        return tuple(sorted(n for n, pids in self.por_no.items() if pids))

    @property
    def algum(self) -> bool:
        """True se ao menos um nó da mesa está segurado."""
        return bool(self.nos_segurados)


    def pids_vivos(
        self, no: str | None, *, vivo: Callable[[int], bool] | None = None
    ) -> tuple[int, ...]:
        """Dos PIDs que a foto guarda para este nó, os que AINDA EXISTEM."""
        olhar = processo_vivo if vivo is None else vivo
        return tuple(p for p in self.pids(no) if olhar(p))

    def segurado_de_fato(
        self, no: str | None, *, vivo: Callable[[int], bool] | None = None
    ) -> bool:
        """True se alguém **que ainda existe** segura este nó.

        ESCRITOR-CRU-03 (19/09/2026) — a diferença entre LEMBRAR e MEDIR.

        `segurado` acima responde sobre a FOTO, e a foto é tirada no tique de
        30 s do `reconnect_loop`. Entre dois tiques a foto é a única coisa que a
        aba Status tem — e conta o passado no presente. Medido em 19/09: a
        Steam levou SIGTERM, `pgrep` devolveu zero, e sete segundos depois o
        `daemon.state_full` ainda publicava ``lightbar_disputada: True``. O
        aviso na tela do usuário nomeia um processo que não existe mais.

        E há um caminho em que a foto **nunca** é corrigida: o
        `vigiar_escritor_cru` é no-op TOTAL em Modo Nativo (nem sonda) e
        desiste quando nenhum nó está mapeado. Nesses estados ninguém zera o
        que a última foto disse — vale para sempre.

        A cura não é sondar mais: um `pgrep` por segundo é justamente o preço
        que o `_lightbar_disputada` se recusa a pagar. É conferir o que a foto
        já guarda — **os PIDs**. Um `os.path.exists('/proc/<pid>')` por PID
        lembrado custa um `stat`, e a foto tem um punhado deles.

        **Só pode ir de True para False, nunca o contrário**: um nó que a sonda
        viu livre continua livre, e nenhum aviso novo nasce daqui.

        Ressalva honesta, porque a régua não pode prometer o que não entrega:
        um PID reciclado por outro processo lê-se como vivo, e um processo vivo
        que já fechou o `fd` também. Nos dois casos a resposta é a de hoje — o
        erro fica do lado seguro, que é o de não mudar nada — e o tique de 30 s
        corrige. O que some é a mentira barata: o processo MORTO.
        """
        return bool(self.pids_vivos(no, vivo=vivo))

    def nos_segurados_de_fato(
        self, *, vivo: Callable[[int], bool] | None = None
    ) -> tuple[str, ...]:
        """Os nós segurados por quem ainda existe — o `nos_segurados` medido."""
        return tuple(
            sorted(n for n in self.por_no if self.segurado_de_fato(n, vivo=vivo))
        )


Sonda = Callable[[Iterable[str] | None], Mapping[str, list[int]]]


class SentinelaDeEscritorCru:
    """Guarda o último veredito e diz **quando um nó GANHOU** um escritor cru.

    Com o ``vigia`` (o ``inotify`` dos nós), só varre depois do evento: alguém abriu ou fechou um
    nó, a mesa mudou ou a varredura anterior estourou o orçamento; sem evento, a foto guardada
    vale sem prazo, mesmo com ``forcar`` (QUEM-SEGURA-O-HIDRAW-SE-SABE-PELO-INOTIFY-01).
    """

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
        """A última foto, sem tocar em ``/proc``. É o que a aba Status lê."""
        return self._veredito

    def fresco(self, agora: float) -> bool:
        """True se o veredito ainda vale (uma sonda nova seria desperdício)."""
        em = self._veredito.sondado_em
        return em is not None and (float(agora) - em) < self._validade_s

    def sondar(
        self, nos: Iterable[str], agora: float, *, forcar: bool = False
    ) -> tuple[Veredito, tuple[str, ...]]:
        """Sonda (respeitando a validade) e devolve ``(veredito, nós NOVOS)``."""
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
    """Um processo DESTE usuário consegue abrir este nó agora?"""
    try:
        return os.access(no, os.R_OK | os.W_OK)
    except Exception:  # pragma: no cover
        return True


def firma_do_no(no: str) -> tuple[int, int] | None:
    """A FIRMA do nó: ``(st_ino, st_ctime_ns)``, ou ``None`` se ele não existe."""
    try:
        st = os.stat(no)
    except OSError:
        return None
    return (int(st.st_ino), int(st.st_ctime_ns))


@dataclass(frozen=True)
class PassoDaVigia:
    """O que um passo da vigia viu — uma FOTO, como o `Veredito`."""

    sondou: bool = False
    novos: tuple[str, ...] = ()
    soltos: tuple[str, ...] = ()
    a_reafirmar: tuple[str, ...] = ()
    pids: Mapping[str, tuple[int, ...]] = field(default_factory=dict)


class VigiaDoSequestro:
    """Diz, a cada fatia, QUAIS nós do físico reescrever — e só isso.

    Com o ``vigia`` (o ``inotify`` dos nós) varre só depois do evento (alguém abriu ou fechou um
    nó, a firma mudou) e, com sequestro aberto, no relógio de ``intervalo_com_sequestro_s`` (o nó
    que o usuário não abre não se olha, e o fim do sequestro nele só a varredura vê). Sem ele (sem
    ``inotify``), o nó aberto sem dono varre a cada ``INTERVALO_DA_SONDA_SEM_INOTIFY_S``, a rede de
    último recurso (QUEM-SEGURA-O-HIDRAW-SE-SABE-PELO-INOTIFY-01).
    """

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
        """True quando a próxima fatia tem de ser curta (há o que vigiar)."""
        return self._vigilante

    @property
    def sequestrados(self) -> Mapping[str, tuple[int, ...]]:
        """Os nós sequestrados na última foto, com os PIDs. Só leitura."""
        return dict(self._por_no)

    def reescritas(self, no: str) -> int:
        """Quantas vezes a barra deste nó foi reescrita neste sequestro."""
        return self._reescritas.get(str(no), 0)

    def quer_sondar(self, nos: Iterable[str], agora: float) -> bool:
        """Este passo precisa varrer `/proc`? Barato: `access` e `stat`."""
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
        """Um passo da vigia: (talvez) varre, e diz o que reescrever AGORA."""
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
        """Marca que a barra e o número destes nós acabaram de ser reescritos."""
        for no in (str(n) for n in nos):
            if no not in self._por_no:
                continue
            self._reafirmado_em[no] = float(agora)
            self._reescritas[no] = self._reescritas.get(no, 0) + 1

    def encerrar(self, no: str) -> int:
        """Zera a conta de um sequestro que acabou; devolve quantas reescritas."""
        return self._reescritas.pop(str(no), 0)

    def _soltar_os_mortos(self) -> None:
        """O PID que morreu solta o nó sem esperar a próxima varredura."""
        vivos = {
            no: tuple(p for p in pids if self._vivo(p)) for no, pids in self._por_no.items()
        }
        for no, pids in vivos.items():
            if pids != self._por_no[no]:
                self._firma_sondada.pop(no, None)
        self._por_no = {no: pids for no, pids in vivos.items() if pids}

    def _firmas_mudaram(self, alvos: set[str]) -> bool:
        """Algum nó existente mudou de firma desde a última varredura? Um `stat` cada."""
        for no in alvos:
            firma = self._firma(no)
            if firma is not None and firma != self._firma_sondada.get(no):
                return True
        return False

    def _esquecer_fora(self, alvos: set[str]) -> None:
        """Nó que saiu da mesa (desconexão, replug com outro número) sai da foto."""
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
    "PGREP_TIMEOUT_S",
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
