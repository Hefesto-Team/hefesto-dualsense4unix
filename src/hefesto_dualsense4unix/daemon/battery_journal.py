from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core import formas_do_endereco as _formas
from hefesto_dualsense4unix.core.numeros_da_sony import PREFIXO_DO_UNIQ_DO_PAD
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RAIZ_POWER_SUPPLY = Path("/sys/class/power_supply")

PREFIXO_NO_KERNEL = "ps-controller-battery-"

PREFIXO_DO_VPAD = PREFIXO_DO_UNIQ_DO_PAD

INTERVALO_SONDA_S = 30.0

INTERVALO_ANCORA_S = 1800.0

FAIXAS: tuple[int, ...] = (0, 5, 10, 15, 20, 30, 40, 50, 60, 70, 80, 90, 100)

JANELA_DEDUP_QUEDA_S = 60.0

SEM_ENDERECO = "desconhecido"


def faixa_de(pct: int | None) -> int | None:
    if pct is None:
        return None
    escolhida = FAIXAS[0]
    for limite in FAIXAS:
        if pct >= limite:
            escolhida = limite
        else:
            break
    return escolhida


def mascarar_endereco(valor: str | None) -> str:
    mascarado = _formas.mascarar_endereco(valor)
    return SEM_ENDERECO if mascarado is None else mascarado


def _endereco_com_dois_pontos(uniq: str) -> str | None:
    digitos = "".join(ch for ch in uniq.lower() if ch in "0123456789abcdef")
    if len(digitos) != 12:
        return None
    return ":".join(digitos[i : i + 2] for i in range(0, 12, 2))


def e_no_do_vpad(valor: str | None) -> bool:
    if not valor:
        return False
    digitos = "".join(ch for ch in valor.lower() if ch in "0123456789abcdef")
    if len(digitos) < 12:
        return False
    return digitos[-12:].startswith(PREFIXO_DO_VPAD)


def ler_no_do_kernel(
    uniq: str, *, raiz: Path = RAIZ_POWER_SUPPLY
) -> tuple[int | None, str | None]:
    if e_no_do_vpad(uniq):
        return (None, None)
    endereco = _endereco_com_dois_pontos(uniq)
    if endereco is None:
        return (None, None)
    for grafia in (endereco, endereco.upper()):
        no = raiz / f"{PREFIXO_NO_KERNEL}{grafia}"
        capacity = _ler_int(no / "capacity")
        status = _ler_texto(no / "status")
        if capacity is not None or status is not None:
            return (capacity, status)
    return (None, None)


def _ler_texto(caminho: Path) -> str | None:
    try:
        return caminho.read_text(encoding="utf-8", errors="ignore").strip() or None
    except (OSError, ValueError):
        return None


def _ler_int(caminho: Path) -> int | None:
    bruto = _ler_texto(caminho)
    if bruto is None:
        return None
    try:
        valor = int(bruto)
    except ValueError:
        return None
    return max(0, min(100, valor))


@dataclass
class _Leitura:
    pct_kernel: int | None
    pct_handle: int | None
    status: str | None
    faixa: int | None
    fonte: str
    vista_em: float
    logada_em: float
    estado_handle: str | None = None


class DiarioDaBateria:
    def __init__(
        self,
        *,
        raiz: Path = RAIZ_POWER_SUPPLY,
        intervalo_sonda: float = INTERVALO_SONDA_S,
        intervalo_ancora: float = INTERVALO_ANCORA_S,
        store: Any = None,
    ) -> None:
        self._raiz = raiz
        self._intervalo_sonda = intervalo_sonda
        self._intervalo_ancora = intervalo_ancora
        self._store = store
        self._ultimas: dict[str, _Leitura] = {}
        self._proxima_sonda: float = 0.0
        self._ultima_queda_em: float | None = None


    def observar(
        self, controles: Iterable[Mapping[str, Any]], agora: float
    ) -> int:
        if agora < self._proxima_sonda:
            return 0
        self._proxima_sonda = agora + self._intervalo_sonda

        linhas = 0
        vistos: set[str] = set()
        for info in controles:
            if not isinstance(info, Mapping) or not info.get("connected"):
                continue
            uniq = info.get("uniq")
            if not isinstance(uniq, str) or not uniq:
                continue
            if e_no_do_vpad(uniq):
                continue
            vistos.add(uniq)
            linhas += self._observar_um(
                uniq, info.get("battery_pct"), info.get("battery_state"), agora
            )

        for uniq in sorted(set(self._ultimas) - vistos):
            linhas += self._escrever_queda(uniq, self._ultimas.pop(uniq), "sumiu_do_backend", agora)
        return linhas

    def registrar_queda(self, motivo: str, agora: float) -> int:
        if not self._ultimas:
            if (
                self._ultima_queda_em is not None
                and agora - self._ultima_queda_em < JANELA_DEDUP_QUEDA_S
            ):
                return 0
            self._ultima_queda_em = agora
            logger.info(
                "bateria_na_queda",
                controle=SEM_ENDERECO,
                pct_kernel=None,
                pct_handle=None,
                status=None,
                estado_handle=None,
                faixa=None,
                idade_s=None,
                motivo=motivo,
            )
            self._bump("battery.journal.drop")
            return 1
        linhas = 0
        for uniq in sorted(self._ultimas):
            linhas += self._escrever_queda(uniq, self._ultimas[uniq], motivo, agora)
        self._ultimas.clear()
        self._ultima_queda_em = agora
        return linhas


    def _observar_um(
        self,
        uniq: str,
        bruto_handle: object,
        estado_handle: object,
        agora: float,
    ) -> int:
        pct_handle = _como_pct(bruto_handle)
        estado = estado_handle if isinstance(estado_handle, str) and estado_handle else None
        pct_kernel, status = ler_no_do_kernel(uniq, raiz=self._raiz)
        if pct_kernel is None and pct_handle is None:
            return 0
        fonte = "kernel" if pct_kernel is not None else "handle"
        pct = pct_kernel if pct_kernel is not None else pct_handle
        faixa = faixa_de(pct)

        anterior = self._ultimas.get(uniq)
        motivo, borda = _motivo_da_linha(anterior, faixa, status, agora, self._intervalo_ancora)
        leitura = _Leitura(
            pct_kernel=pct_kernel,
            pct_handle=pct_handle,
            status=status,
            faixa=faixa,
            fonte=fonte,
            vista_em=agora,
            logada_em=anterior.logada_em if anterior is not None else agora,
            estado_handle=estado,
        )
        if motivo is None:
            self._ultimas[uniq] = leitura
            return 0
        leitura.logada_em = agora
        self._ultimas[uniq] = leitura
        logger.info(
            "bateria_amostra",
            controle=mascarar_endereco(uniq),
            pct_kernel=pct_kernel,
            pct_handle=pct_handle,
            status=status,
            estado_handle=estado,
            faixa=faixa,
            fonte=fonte,
            motivo=motivo,
            borda=borda,
        )
        self._bump("battery.journal.sample")
        return 1

    def _escrever_queda(
        self, uniq: str, leitura: _Leitura, motivo: str, agora: float
    ) -> int:
        pct_kernel, status = ler_no_do_kernel(uniq, raiz=self._raiz)
        if pct_kernel is not None:
            idade = 0.0
            pct_handle = leitura.pct_handle
            faixa = faixa_de(pct_kernel)
            fonte = "kernel"
        else:
            idade = round(max(0.0, agora - leitura.vista_em), 1)
            pct_kernel = leitura.pct_kernel
            pct_handle = leitura.pct_handle
            status = leitura.status
            faixa = leitura.faixa
            fonte = leitura.fonte
        logger.info(
            "bateria_na_queda",
            controle=mascarar_endereco(uniq),
            pct_kernel=pct_kernel,
            pct_handle=pct_handle,
            status=status,
            estado_handle=leitura.estado_handle,
            faixa=faixa,
            fonte=fonte,
            idade_s=idade,
            motivo=motivo,
        )
        self._bump("battery.journal.drop")
        return 1

    def _bump(self, contador: str) -> None:
        bump = getattr(self._store, "bump", None)
        if callable(bump):
            try:
                bump(contador)
            except Exception:
                logger.debug("bateria_contador_falhou", contador=contador)


def _como_pct(bruto: object) -> int | None:
    if isinstance(bruto, bool) or not isinstance(bruto, int):
        return None
    return max(0, min(100, bruto))


def _motivo_da_linha(
    anterior: _Leitura | None,
    faixa: int | None,
    status: str | None,
    agora: float,
    intervalo_ancora: float,
) -> tuple[str | None, str | None]:
    if anterior is None:
        return ("abertura", None)
    if status != anterior.status:
        return ("status", _borda_de_carga(status))
    if faixa != anterior.faixa:
        if faixa is None or anterior.faixa is None:
            return ("faixa", None)
        return ("faixa", "queda" if faixa < anterior.faixa else "subida")
    if agora - anterior.logada_em >= intervalo_ancora:
        return ("ancora", None)
    return (None, None)


def _borda_de_carga(status: str | None) -> str | None:
    if status is None:
        return None
    normal = status.strip().lower()
    if normal == "charging":
        return "subida"
    if normal == "discharging":
        return "queda"
    return None


def diario_da_bateria(daemon: Any) -> DiarioDaBateria:
    diario = getattr(daemon, "_diario_bateria", None)
    if diario is None:
        diario = DiarioDaBateria(store=getattr(daemon, "store", None))
        daemon._diario_bateria = diario
    return diario


def registrar_queda_da_bateria(daemon: Any, motivo: str, agora: float) -> None:
    try:
        diario_da_bateria(daemon).registrar_queda(motivo, agora)
    except Exception as exc:  # pragma: no cover
        logger.debug("bateria_na_queda_falhou", err=str(exc))


__all__ = [
    "FAIXAS",
    "INTERVALO_ANCORA_S",
    "INTERVALO_SONDA_S",
    "JANELA_DEDUP_QUEDA_S",
    "PREFIXO_DO_VPAD",
    "PREFIXO_NO_KERNEL",
    "RAIZ_POWER_SUPPLY",
    "SEM_ENDERECO",
    "DiarioDaBateria",
    "diario_da_bateria",
    "e_no_do_vpad",
    "faixa_de",
    "ler_no_do_kernel",
    "mascarar_endereco",
    "registrar_queda_da_bateria",
]
