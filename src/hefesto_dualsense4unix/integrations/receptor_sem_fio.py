from __future__ import annotations

import asyncio
import contextlib
import os
import re
import statistics
import struct
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

ESPECIE = "Receptor 2.4G"

TECLADO_DE_ARRANQUE = "030101"
MOUSE_DE_ARRANQUE = "030102"
VELOCIDADE_MAXIMA_MBPS = 12.0
_NOME_DE_RECEPTOR = re.compile(r"2[.,]4\s*g|wireless|receiver", re.IGNORECASE)
_NOME_DE_QUEM_ESTA_NO_CABO = re.compile(r"\b(?:dual|tri|triple|multi)[\s-]?mode\b", re.IGNORECASE)

PRESA_APOS_S = 1.0
JANELA_S = 3600
BURACO_MINIMO_S = 0.008
BURACO_EM_INTERVALOS = 4.0
BURACO_MAXIMO_S = 0.1
CORRIDA_MINIMA = 16
INTERVALO_MAXIMO_DA_CORRIDA_S = 0.02
MESMO_REPORT_S = 0.0005
PASSO_DE_QUEM_VEM_ANDANDO = 2
ESPERA_DO_FIO_S = 2.0
TETO_DA_CONTAGEM = 5000

_EVENTO = struct.Struct("@llHHi")
EV_KEY = 0x01
EV_REL = 0x02
REL_X = 0x00
REL_Y = 0x01
FIM_DAS_TECLAS = 0x100

CHAVE = "usb:{vid}:{pid}"


def chave_do_aparelho(vid: str, pid: str) -> str:
    return CHAVE.format(vid=vid.lower(), pid=pid.lower())


def e_receptor(
    interfaces: Iterable[str], velocidade_mbps: float, textos: Iterable[str]
) -> bool:
    triplas = set(interfaces)
    if not {TECLADO_DE_ARRANQUE, MOUSE_DE_ARRANQUE} <= triplas:
        return False
    if not 0 < velocidade_mbps <= VELOCIDADE_MAXIMA_MBPS:
        return False
    nomes = [t or "" for t in textos]
    if any(_NOME_DE_QUEM_ESTA_NO_CABO.search(t) for t in nomes):
        return False
    return any(_NOME_DE_RECEPTOR.search(t) for t in nomes)


@dataclass(frozen=True)
class Saude:
    teclas_presas: int = 0
    buracos: int = 0
    janela_s: int = JANELA_S
    lendo: bool = False

    def publicar(self) -> dict[str, Any]:
        return {"teclas_presas": self.teclas_presas, "buracos": self.buracos,
                "janela_s": self.janela_s, "lendo": self.lendo}


@dataclass
class _Aperto:
    inicio: float
    contada: bool = False


class ContadorDaSaude:
    def __init__(self, sal: int | None = None) -> None:
        self._sal = int.from_bytes(os.urandom(8), "big") if sal is None else sal
        self._apertadas: dict[int, _Aperto] = {}
        self._presas: deque[float] = deque(maxlen=TETO_DA_CONTAGEM)
        self._buracos: deque[float] = deque(maxlen=TETO_DA_CONTAGEM)
        self._intervalos: deque[float] = deque(maxlen=CORRIDA_MINIMA * 2)
        self._ultimo_movimento: float | None = None
        self._passo = 0
        self._silencio_andando = False

    def tecla(self, valor: int, codigo: int, t: float) -> None:
        token = hash((self._sal, codigo))
        if valor == 1:
            self._apertadas[token] = _Aperto(inicio=t)
        elif valor == 2:
            aperto = self._apertadas.get(token)
            if aperto is not None and not aperto.contada \
                    and t >= aperto.inicio + PRESA_APOS_S:
                aperto.contada = True
                self._presas.append(t)
        elif valor == 0:
            self._apertadas.pop(token, None)

    def movimento(self, t: float, passo: int) -> None:
        antes = self._ultimo_movimento
        self._ultimo_movimento = t
        if antes is not None and t - antes < MESMO_REPORT_S:
            self._passo = max(self._passo, abs(passo))
            self._contar_o_silencio(t)
            return
        vinha_andando = self._passo >= PASSO_DE_QUEM_VEM_ANDANDO
        self._passo, self._silencio_andando = abs(passo), False
        if antes is None:
            return
        dt = t - antes
        if dt > BURACO_MAXIMO_S:
            self._intervalos.clear()
            return
        normal = statistics.median(self._intervalos) if len(self._intervalos) >= CORRIDA_MINIMA \
            else None
        if normal is not None and normal <= INTERVALO_MAXIMO_DA_CORRIDA_S \
                and dt >= max(BURACO_MINIMO_S, BURACO_EM_INTERVALOS * normal):
            self._silencio_andando = vinha_andando
            self._contar_o_silencio(t)
            return
        self._intervalos.append(dt)

    def _contar_o_silencio(self, t: float) -> None:
        if self._silencio_andando and self._passo >= PASSO_DE_QUEM_VEM_ANDANDO:
            self._silencio_andando = False
            self._buracos.append(t)

    def saude(self, agora: float, *, lendo: bool = True) -> Saude:
        for fila in (self._presas, self._buracos):
            while fila and fila[0] + JANELA_S < agora:
                fila.popleft()
        for token in [k for k, a in self._apertadas.items() if a.inicio + JANELA_S < agora]:
            del self._apertadas[token]
        return Saude(teclas_presas=len(self._presas), buracos=len(self._buracos), lendo=lendo)


def _abrir_so_para_ler(caminho: str) -> int:
    return os.open(caminho, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)


def eventos_do_fluxo(dados: bytes) -> list[tuple[int, int, int, float]]:
    saida = []
    for desde in range(0, len(dados) - _EVENTO.size + 1, _EVENTO.size):
        seg, useg, tipo, codigo, valor = _EVENTO.unpack_from(dados, desde)
        saida.append((tipo, codigo, valor, seg + useg / 1_000_000))
    return saida


class MonitorDosReceptores:
    def __init__(
        self,
        varrer: Callable[[], Mapping[str, Sequence[str]]],
        *,
        abrir: Callable[[str], int] = _abrir_so_para_ler,
        ler: Callable[[int], bytes] = lambda fd: os.read(fd, _EVENTO.size * 64),
        fechar: Callable[[int], None] = os.close,
        relogio: Callable[[], float] = time.time,
        varredura_s: float = 10.0,
        dono: Any = None,
    ) -> None:
        self._varrer = varrer
        self._abrir, self._ler, self._fechar = abrir, ler, fechar
        self._relogio = relogio
        self._varredura_s = varredura_s
        self._dono_dado = dono
        self._contadores: dict[str, ContadorDaSaude] = {}
        self._abertos: dict[int, tuple[str, str]] = {}
        self._lidos_em = float("-inf")
        self._ficha: tuple[int, ...] | None = None
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self._fio: threading.Thread | None = None
        self._despertador: tuple[int, int] | None = None
        self._surdo: Callable[[], None] | None = None
        self._ouvido: Any = None

    def _dono(self) -> Any:
        if self._dono_dado is not None:
            return self._dono_dado
        from hefesto_dualsense4unix.core import o_dono_do_evento as _ode

        return _ode.dono_armado()

    def _a_ficha(self) -> tuple[int, ...] | None:
        from hefesto_dualsense4unix.core import o_dono_do_evento as _ode

        dono, raiz = self._dono(), _ode.RAIZ_DAS_ENTRADAS
        if dono is not self._ouvido:
            self._ouvir(dono)
        return None if dono is None else dono.ficha((raiz, _ode.NOMES), (raiz, _ode.PERMISSOES))

    def _ouvir(self, dono: Any) -> None:
        if self._surdo is not None:
            self._surdo()
        self._ouvido, self._surdo = dono, None if dono is None else dono.ouvir(self.acordar)

    def passo(self, prazo_s: float | None = None) -> None:
        from hefesto_dualsense4unix.utils.espera import prontos_para_ler

        agora, ficha = time.monotonic(), self._a_ficha()
        if ficha is None:
            venceu = agora >= self._lidos_em + self._varredura_s
            if prazo_s is None:
                prazo_s = max(0.0, self._lidos_em + self._varredura_s - agora)
        else:
            venceu = ficha != self._ficha or self._lidos_em == float("-inf")
        if venceu:
            self._lidos_em, self._ficha = agora, ficha
            self._reabrir()
        alvos = list(self._abertos)
        if self._despertador is not None:
            alvos.append(self._despertador[0])
        if not alvos:
            self._parar.wait(self._varredura_s if prazo_s is None else prazo_s)
            return
        try:
            prontos = prontos_para_ler(alvos, prazo_s)
        except (OSError, ValueError):
            self._lidos_em = float("-inf")
            return
        for fd in prontos:
            if self._despertador is not None and fd == self._despertador[0]:
                with contextlib.suppress(OSError):
                    os.read(fd, 4096)
            else:
                self._drenar(fd)

    def acordar(self) -> None:
        with self._trava, contextlib.suppress(OSError):
            if self._despertador is not None:
                os.write(self._despertador[1], b"\0")

    @property
    def vivo(self) -> bool:
        return self._fio is not None and self._fio.is_alive()

    def _reabrir(self) -> None:
        try:
            alvo = {c: tuple(caminhos) for c, caminhos in self._varrer().items()}
        except Exception:  # pragma: no cover
            logger.debug("receptor_varredura_falhou", exc_info=True)
            return
        queremos = {(c, p) for c, ps in alvo.items() for p in ps}
        for fd, quem in list(self._abertos.items()):
            if quem not in queremos:
                self._soltar(fd)
        ja = set(self._abertos.values())
        for chave, caminho in sorted(queremos - ja):
            with self._trava:
                self._contadores.setdefault(chave, ContadorDaSaude())
            try:
                fd = self._abrir(caminho)
            except OSError as erro:
                logger.debug("receptor_nao_abriu", erro=type(erro).__name__)
                continue
            self._abertos[fd] = (chave, caminho)
        with self._trava:
            for chave in [c for c in self._contadores if c not in alvo]:
                del self._contadores[chave]

    def _soltar(self, fd: int) -> None:
        self._abertos.pop(fd, None)
        with contextlib.suppress(OSError):
            self._fechar(fd)

    def _drenar(self, fd: int) -> None:
        chave = self._abertos.get(fd, ("", ""))[0]
        try:
            dados = self._ler(fd)
        except OSError as erro:
            if not isinstance(erro, BlockingIOError):
                self._soltar(fd)
            return
        if not dados:
            self._soltar(fd)
            return
        with self._trava:
            contador = self._contadores.get(chave)
            if contador is None:
                return
            for tipo, codigo, valor, t in eventos_do_fluxo(dados):
                if tipo == EV_KEY and codigo < FIM_DAS_TECLAS:
                    contador.tecla(valor, codigo, t)
                elif tipo == EV_REL and codigo in (REL_X, REL_Y):
                    contador.movimento(t, valor)

    def publicar(self) -> dict[str, dict[str, Any]]:
        agora = self._relogio()
        abertos = {chave for chave, _p in self._abertos.values()}
        with self._trava:
            return {c: k.saude(agora, lendo=c in abertos).publicar()
                    for c, k in self._contadores.items()}

    def iniciar(self) -> None:
        from hefesto_dualsense4unix.core import o_dono_do_evento as _ode

        if self.vivo:
            return
        self._parar.clear()
        self._lidos_em, self._ficha = float("-inf"), None
        r, w = os.pipe()
        os.set_blocking(r, False)
        os.set_blocking(w, False)
        self._despertador = (r, w)
        _ode.ao_desarmar(self.acordar)
        self._fio = threading.Thread(target=self._laco, name="receptores-2-4g", daemon=True)
        self._fio.start()

    def _laco(self) -> None:
        while not self._parar.is_set():
            try:
                self.passo()
            except Exception:  # pragma: no cover
                logger.debug("receptor_passo_falhou", exc_info=True)
                self._parar.wait(1.0)

    def parar(self) -> None:
        self._parar.set()
        self.acordar()
        if self._fio is not None:
            self._fio.join(timeout=ESPERA_DO_FIO_S)
        self._ouvir(None)
        for fd in list(self._abertos):
            self._soltar(fd)
        with self._trava:
            despertador, self._despertador = self._despertador, None
        for fd in despertador or ():
            with contextlib.suppress(OSError):
                os.close(fd)


def parar_fora_do_laco(monitor: Any) -> Any:
    try:
        laco = asyncio.get_running_loop()
    except RuntimeError:
        monitor.parar()
        return None
    parada = laco.create_task(asyncio.to_thread(monitor.parar))
    parada.add_done_callback(_a_parada_acabou)
    return parada


def _a_parada_acabou(parada: Any) -> None:
    if not parada.cancelled() and parada.exception() is not None:
        logger.warning("receptores_parada_falhou", err=str(parada.exception()))


PRESAS_QUE_SOFREM = 3
BURACOS_QUE_SOFREM = 20


def selo_da_saude(saude: Mapping[str, Any] | None, tipo: str) -> tuple[str, str, str] | None:
    if not isinstance(saude, Mapping) or not saude.get("lendo"):
        return None
    janela = int(saude.get("janela_s") or JANELA_S)
    quando = "em 1 h" if janela == JANELA_S else f"em {round(janela / 60)} min"
    if tipo == "mouse":
        n = int(saude.get("buracos") or 0)
        if n == 0:
            return ("boa", "sem falhas", "")
        nivel = "sofrendo" if n >= BURACOS_QUE_SOFREM else "apertada"
        return (nivel, f"engasgou {n}×" if n > 1 else "engasgou 1×", quando)  # noqa: RUF001
    n = int(saude.get("teclas_presas") or 0)
    if n == 0:
        return ("boa", "sem falhas", "")
    nivel = "sofrendo" if n >= PRESAS_QUE_SOFREM else "apertada"
    return (nivel, f"{n} {'tecla presa' if n == 1 else 'teclas presas'}", quando)


PASSO_TIRE = "tire"
PASSO_MEDINDO_SEM = "medindo-sem"
PASSO_PONHA = "ponha"
PASSO_MEDINDO_COM = "medindo-com"
PASSO_ACHOU = "achou"
PASSO_NADA = "nada"
ESPERA_DA_MEDIDA_S = 25.0
CANAIS_MINIMOS_DA_BANDA = 3
ESPERA_DO_GESTO_S = 300.0
ESPERA_LONGA_S = 20.0
CANAIS_DA_REGUA = 79

CANAIS_QUE_PROVAM_O_SALTO = 6
ESPERA_ATE_O_MAPA_MUDAR_S = 120.0
ESPERA_ATE_O_MAPA_SOLTAR_S = 60.0
CAUSA_SEM_MAPA = "sem-mapa"
CAUSA_SALTA = "salta"
CAUSA_SEM_MUDANCA = "sem-mudanca"
CAUSA_NAO_VOLTOU = "nao-voltou"
CAUSA_NAO_SAIU = "nao-saiu"
CAUSA_DO_PRAZO = {PASSO_PONHA: CAUSA_NAO_VOLTOU, PASSO_TIRE: CAUSA_NAO_SAIU}


def banda_por_eliminacao(
    sem: Mapping[str, Iterable[int] | None],
    com: Mapping[str, Iterable[int] | None],
    *,
    minimos: int | None = None,
) -> tuple[int, int] | None:
    novos = _canais_novos(sem, com)
    if novos is None:
        return None
    piso = CANAIS_MINIMOS_DA_BANDA if minimos is None else minimos
    melhor: tuple[int, int] | None = None
    atual: list[int] = []
    for canal in [*novos, CANAIS_DA_REGUA + 1]:
        if atual and canal != atual[-1] + 1:
            if len(atual) >= piso and (melhor is None or len(atual) > melhor[1] - melhor[0]):
                melhor = (atual[0], atual[-1] + 1)
            atual = []
        atual.append(canal)
    return melhor


def _canais_novos(
    sem: Mapping[str, Iterable[int] | None], com: Mapping[str, Iterable[int] | None]
) -> tuple[int, ...] | None:
    novos: set[int] = set()
    mediu = False
    for adaptador, evitados_com in com.items():
        antes = sem.get(adaptador)
        if antes is None or evitados_com is None:
            continue
        mediu = True
        novos |= set(evitados_com) - set(antes)
    if not mediu:
        return None
    return tuple(sorted(c for c in novos if 0 <= c < CANAIS_DA_REGUA))


@dataclass(frozen=True)
class Resposta:
    banda: tuple[int, int] | None
    causa: str
    canais: tuple[int, ...]


def classificar(
    sem: Mapping[str, Iterable[int] | None],
    com: Mapping[str, Iterable[int] | None],
    *,
    minimos: int | None = None,
    salto: int | None = None,
) -> Resposta:
    novos = _canais_novos(sem, com)
    if novos is None:
        return Resposta(None, CAUSA_SEM_MAPA, ())
    banda = banda_por_eliminacao(sem, com, minimos=minimos)
    if banda is not None:
        return Resposta(banda, "", novos)
    piso = CANAIS_QUE_PROVAM_O_SALTO if salto is None else salto
    return Resposta(None, CAUSA_SALTA if len(novos) >= piso else CAUSA_SEM_MUDANCA, novos)


@dataclass
class Descoberta:
    chave: str = ""
    passo: str = ""
    desde: float = 0.0
    sem: dict[str, tuple[int, ...] | None] = field(default_factory=dict)
    com: dict[str, tuple[int, ...] | None] = field(default_factory=dict)
    banda: tuple[int, int] | None = None
    guardada: bool = False
    causa: str = ""
    canais: tuple[int, ...] = ()
    longa: bool = False
    pendurada: str = ""
    _com_desde: float = 0.0

    @property
    def ativa(self) -> bool:
        return bool(self.chave) and self.passo not in ("", PASSO_ACHOU, PASSO_NADA)

    def _contar(self, passo: str, agora: float | None, motivo: str) -> None:
        logger.info("descoberta_passo", chave=self.chave, de=self.passo, passo=passo,
                    desde=None if agora is None else round(agora - self.desde, 1),
                    causa=self.causa, motivo=motivo)

    def _trocar(self, passo: str, agora: float, motivo: str) -> None:
        self._contar(passo, agora, motivo)
        self.passo, self.desde, self.longa = passo, agora, False

    def sem_leitura(self, leitura: str, em_voo_s: float | None) -> bool:
        if em_voo_s is None or not self.ativa:
            self.pendurada = ""
            return False
        if self.pendurada != leitura:
            self.pendurada = leitura
            logger.warning("descoberta_leitura_pendurada", chave=self.chave, passo=self.passo,
                           leitura=leitura, em_voo_s=round(em_voo_s, 1))
        return True

    def iniciar(self, chave: str, agora: float) -> None:
        self.chave, self.passo, self.desde = chave, "", agora
        self.sem, self.com, self.banda, self.guardada = {}, {}, None, False
        self.causa, self.canais = "", ()
        self._trocar(PASSO_TIRE, agora, "gesto")

    def andar(
        self,
        agora: float,
        evitados: Callable[[], Mapping[str, Iterable[int] | None]],
        presente: bool | None = None,
    ) -> None:
        if not self.ativa:
            return
        if self.passo in (PASSO_TIRE, PASSO_PONHA):
            esperado = self.passo == PASSO_PONHA
            if presente is not None and presente == esperado:
                self._trocar(PASSO_MEDINDO_COM if esperado else PASSO_MEDINDO_SEM, agora,
                             "presença")
                self._com_desde = agora
                if esperado:
                    self.com = {}
                else:
                    self.sem = {}
            elif agora >= self.desde + ESPERA_DO_GESTO_S:
                self.causa, self.banda = CAUSA_DO_PRAZO[self.passo], None
                self._trocar(PASSO_NADA, agora,
                             "prazo" if presente is not None else "prazo sem leitura")
            elif not self.longa and agora >= self.desde + ESPERA_LONGA_S:
                self._contar(self.passo, agora, "espera longa")
                self.longa = True
            return
        if self.passo == PASSO_MEDINDO_SEM and presente is True:
            self._trocar(PASSO_TIRE, agora, "presença")
            return
        if self.passo == PASSO_MEDINDO_COM and presente is False:
            self._trocar(PASSO_PONHA, agora, "presença")
            return
        if agora < self.desde + ESPERA_DA_MEDIDA_S:
            return
        lido = {a: (None if v is None else tuple(sorted(v))) for a, v in evitados().items()}
        if self.passo == PASSO_MEDINDO_SEM:
            for adaptador, canais in lido.items():
                antes = self.sem.get(adaptador, canais)
                self.sem[adaptador] = (None if antes is None or canais is None else tuple(sorted(
                    set(antes) & set(canais))))
            if agora >= self.desde + ESPERA_ATE_O_MAPA_SOLTAR_S:
                self._trocar(PASSO_PONHA, agora, "medida")
            return
        for adaptador, canais in lido.items():
            antes = self.com.get(adaptador)
            self.com[adaptador] = (canais if antes is None else tuple(sorted(
                set(antes) | set(canais or ()))))
        resposta = classificar(self.sem, self.com)
        if (resposta.causa == CAUSA_SEM_MUDANCA
                and agora < self._com_desde + ESPERA_ATE_O_MAPA_MUDAR_S):
            return
        self.banda, self.causa, self.canais = resposta.banda, resposta.causa, resposta.canais
        self._trocar(PASSO_ACHOU if self.banda else PASSO_NADA, agora, "medida")
        logger.info("faixa_do_receptor_medida", chave=self.chave, banda=self.banda,
                    causa=self.causa or "achou", canais_novos=len(self.canais),
                    sem=[None if v is None else len(v) for v in self.sem.values()],
                    com=[None if v is None else len(v) for v in self.com.values()])

    def cancelar(self, agora: float | None = None) -> None:
        if self.chave:
            self.causa = ""
            self._contar("", agora, "gesto")
        self.chave, self.passo, self.banda, self.longa, self.pendurada = "", "", None, False, ""


FRASE_DO_PASSO = {
    PASSO_TIRE: "Tire o receptor da porta",
    PASSO_MEDINDO_SEM: "Medindo sem ele…",
    PASSO_PONHA: "Ponha o receptor de volta",
    PASSO_MEDINDO_COM: "Use o teclado e o mouse: medindo com ele…",
    PASSO_NADA: "Não achei a faixa dele",
}
FALA_DA_ESPERA_LONGA = ("Nada chegou ainda", "Encaixe até o fim. Qualquer entrada USB serve.")
FALA_DO_PRAZO = {
    CAUSA_NAO_VOLTOU: ("Não chegou nada", "Confira o encaixe ou use outra entrada."),
    CAUSA_NAO_SAIU: ("Ele não saiu da USB", "Puxe o receptor até o fim."),
}
FALA_DO_PASSO = {
    PASSO_TIRE: ("Tire o receptor da entrada USB",
                 "O Hefesto percebe sozinho quando ele sair."),
    PASSO_MEDINDO_SEM: ("Medindo sem ele", "Deixe o receptor fora por alguns segundos."),
    PASSO_PONHA: ("Ponha o receptor de volta", "Na mesma entrada USB."),
    PASSO_MEDINDO_COM: ("Medindo com ele", "Digite ou mexa o mouse enquanto mede."),
    PASSO_ACHOU: ("Faixa encontrada", ""),
    PASSO_NADA: ("Faixa não encontrada", ""),
}
TRILHA_DOS_PASSOS = (
    (PASSO_TIRE, "Tire o receptor"),
    (PASSO_MEDINDO_SEM, "Mede sem ele"),
    (PASSO_PONHA, "Ponha de volta"),
    (PASSO_MEDINDO_COM, "Mede com ele"),
)
BOTAO_DE_COMECAR = "Descobrir"
FRASE_DA_CAUSA = {
    CAUSA_SEM_MAPA: "Precisa de um aparelho no Bluetooth para medir",
    CAUSA_SALTA: "Salta de canal: passa pela faixa toda",
    CAUSA_SEM_MUDANCA: "O mapa de canais não mudou com ele",
    **{causa: diz for causa, (diz, _sub) in FALA_DO_PRAZO.items()},
}


def frase_do_fim(descoberta: Descoberta) -> str:
    if descoberta.passo != PASSO_NADA:
        return ""
    return FRASE_DA_CAUSA.get(descoberta.causa, FRASE_DO_PASSO[PASSO_NADA])


__all__ = [
    "BOTAO_DE_COMECAR",
    "BURACOS_QUE_SOFREM",
    "CANAIS_QUE_PROVAM_O_SALTO",
    "CAUSA_DO_PRAZO",
    "CAUSA_NAO_SAIU",
    "CAUSA_NAO_VOLTOU",
    "CAUSA_SALTA",
    "CAUSA_SEM_MAPA",
    "CAUSA_SEM_MUDANCA",
    "ESPECIE",
    "ESPERA_ATE_O_MAPA_MUDAR_S",
    "ESPERA_ATE_O_MAPA_SOLTAR_S",
    "ESPERA_DO_GESTO_S",
    "ESPERA_LONGA_S",
    "FALA_DA_ESPERA_LONGA",
    "FALA_DO_PASSO",
    "FALA_DO_PRAZO",
    "FRASE_DA_CAUSA",
    "FRASE_DO_PASSO",
    "JANELA_S",
    "PASSO_ACHOU",
    "PASSO_MEDINDO_COM",
    "PASSO_MEDINDO_SEM",
    "PASSO_NADA",
    "PASSO_PONHA",
    "PASSO_TIRE",
    "PRESAS_QUE_SOFREM",
    "TRILHA_DOS_PASSOS",
    "ContadorDaSaude",
    "Descoberta",
    "MonitorDosReceptores",
    "Resposta",
    "Saude",
    "banda_por_eliminacao",
    "chave_do_aparelho",
    "classificar",
    "e_receptor",
    "eventos_do_fluxo",
    "frase_do_fim",
    "parar_fora_do_laco",
    "selo_da_saude",
]
