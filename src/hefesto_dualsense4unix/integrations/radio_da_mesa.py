from __future__ import annotations

import os
import re
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.app.fala_do_mapa import Numero
from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
from hefesto_dualsense4unix.core.physical_report_reader import HZ_DO_CABO
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.integrations.ar_do_adaptador import (
    NIVEL_ENGASGA,
    NIVEL_LISO,
    NIVEL_MEDIO,
)
from hefesto_dualsense4unix.integrations.conexao_zumbi import adaptadores_na_mesa
from hefesto_dualsense4unix.integrations.haptica_bt import HZ_DA_PONTE
from hefesto_dualsense4unix.integrations.mesa_de_radio import (
    Adaptador,
    adaptadores_bluetooth,
)
from hefesto_dualsense4unix.integrations.usb_pai import RAIZ_HIDRAW
from hefesto_dualsense4unix.utils import texto_do_sysfs
from hefesto_dualsense4unix.utils.escrita_inteira import correr_fora_do_laco, no_fio_do_laco
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.texto_do_sysfs import ler_texto

_log = get_logger(__name__)
SLOTS_POR_SEGUNDO = 1600

SLOTS_POR_RELATORIO = 1


HZ_INPUT_SEM_MIC = 260.4

HZ_INPUT_COM_MIC = 170.5

HZ_AUDIO_COM_MIC = 106.2

NUMEROS_MEDIDOS_NO_MAPA: tuple[Numero, ...] = (
    Numero(constante="HZ_INPUT_SEM_MIC", valor=HZ_INPUT_SEM_MIC,
           chave="audio.microfone@dualsense", coluna="radio_ressalva"),
    Numero(constante="HZ_INPUT_COM_MIC", valor=HZ_INPUT_COM_MIC,
           chave="audio.microfone@dualsense", coluna="radio_ressalva"),
    Numero(constante="HZ_AUDIO_COM_MIC", valor=HZ_AUDIO_COM_MIC,
           chave="audio.microfone@dualsense", coluna="radio_ressalva"),
)

CORTE_FOLGADA = 0.60

CORTE_APERTADA = 0.85

PALAVRA_FOLGADA = "Folgada"
PALAVRA_APERTADA = "Apertada"
PALAVRA_CHEIA = "Cheia"

PALAVRAS_DE_CULPA = frozenset(
    {
        "culpa",
        "culpado",
        "defeito",
        "estragado",
        "falha",
        "falhando",
        "lento",
        "piora",
        "piorando",
        "problema",
        "ruim",
        "travando",
    }
)

SEM_ADAPTADOR = ""

_MAC_RE = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")

_MARCA_UNIQ = "HID_UNIQ="
_MARCA_PHYS = "HID_PHYS="

RAIZ_DO_HIDRAW = RAIZ_HIDRAW

_MAPA_DO_HIDRAW: tuple[str, tuple[int, ...], dict[str, str]] | None = None
_MAPA_TRAVA = threading.Lock()


def _esquecer_o_mapa() -> None:
    global _MAPA_DO_HIDRAW
    with _MAPA_TRAVA:
        _MAPA_DO_HIDRAW = None


_ode.ao_desarmar(_esquecer_o_mapa)


def _mapa_do_hidraw(
    raiz: str, listar: Callable[[str], list[str]]
) -> tuple[dict[str, str], bool]:
    mapa: dict[str, str] = {}
    completo = True
    for no in sorted(listar(raiz)):
        texto = ler_texto(os.path.join(raiz, no, "device", "uevent"))
        if not texto:
            completo = False
            continue
        hex_uniq = _hex(_valor_do_uevent(texto, _MARCA_UNIQ))
        if not hex_uniq or mapa.get(hex_uniq):
            continue
        phys = _valor_do_uevent(texto, _MARCA_PHYS).lower()
        mapa[hex_uniq] = phys if _MAC_RE.match(phys) else ""
    return mapa, completo


_MAPA_LIDO_FORA_DO_LACO = texto_do_sysfs.LidoForaDoLaco(
    lambda: _mapa_do_hidraw(RAIZ_DO_HIDRAW, os.listdir)[0], {}
)


@dataclass(frozen=True)
class Ocupacao:
    slots_input: float = 0.0
    slots_audio: float = 0.0
    slots_teto: int = SLOTS_POR_SEGUNDO
    controles: int = 0
    com_microfone: int = 0

    @property
    def slots_total(self) -> float:
        return self.slots_input + self.slots_audio

    @property
    def fracao_input(self) -> float:
        return self.slots_input / self.slots_teto if self.slots_teto else 0.0

    @property
    def fracao_audio(self) -> float:
        return self.slots_audio / self.slots_teto if self.slots_teto else 0.0

    @property
    def fracao_total(self) -> float:
        return self.fracao_input + self.fracao_audio

    @property
    def rotulo(self) -> str:
        return palavra_da_ocupacao(self.fracao_total)


def palavra_da_ocupacao(fracao: float) -> str:
    if fracao <= CORTE_FOLGADA:
        return PALAVRA_FOLGADA
    if fracao <= CORTE_APERTADA:
        return PALAVRA_APERTADA
    return PALAVRA_CHEIA


def adaptador_por_uniq(
    uniqs: Iterable[str],
    *,
    raiz: str = RAIZ_DO_HIDRAW,
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
    dono: Any = None,
) -> dict[str, str]:
    global _MAPA_DO_HIDRAW
    procurados = {_hex(u): u for u in uniqs if u and _hex(u)}
    saida: dict[str, str] = dict.fromkeys(procurados.values(), "")
    if not procurados:
        return saida
    dono_efetivo = dono if dono is not None else _ode.dono_armado()
    ficha = (
        dono_efetivo.ficha((dono_efetivo.raiz_dos_nos, _ode.NOMES))
        if dono_efetivo is not None
        and ler is None
        and (dono is not None or raiz == RAIZ_DO_HIDRAW)
        else None
    )
    if (
        dono is None and ler is None and raiz == RAIZ_DO_HIDRAW and listar is os.listdir
        and no_fio_do_laco()
    ):
        mapa = _MAPA_LIDO_FORA_DO_LACO.valor(ficha)
        for hex_procurado, como_veio in procurados.items():
            saida[como_veio] = mapa.get(hex_procurado, "")
        return saida
    if ficha is not None:
        with _MAPA_TRAVA:
            guardado = _MAPA_DO_HIDRAW
        if guardado is not None and guardado[0] == raiz and guardado[1] == ficha:
            mapa = guardado[2]
        else:
            try:
                mapa, completo = _mapa_do_hidraw(raiz, listar)
            except OSError:
                return saida
            if completo:
                with _MAPA_TRAVA:
                    _MAPA_DO_HIDRAW = (raiz, ficha, mapa)
        for hex_procurado, como_veio in procurados.items():
            saida[como_veio] = mapa.get(hex_procurado, "")
        return saida
    try:
        nos = sorted(listar(raiz))
    except OSError:
        return saida
    leitor = ler if ler is not None else ler_texto
    for no in nos:
        texto = leitor(os.path.join(raiz, no, "device", "uevent"))
        hex_uniq = _hex(_valor_do_uevent(texto, _MARCA_UNIQ))
        if not hex_uniq:
            continue
        original = procurados.get(hex_uniq)
        if original is None or saida[original]:
            continue
        phys = _valor_do_uevent(texto, _MARCA_PHYS).lower()
        saida[original] = phys if _MAC_RE.match(phys) else ""
    return saida


PONTES_POR_ADAPTADOR_MEDIDO = 4
CUSTO_DA_PONTE_FATIAS_S = 165.0
ENTRADA_SATURADA_FATIAS_S = 1419.0
HZ_MINIMO_DE_ENTRADA_COM_PONTE = 110.0

QUEDA_NO_MOTOR = "no_motor"
QUEDA_PASSOU_DO_PRAZO = "passou_do_prazo"

VALIDADE_DA_PORTA_S = 30.0
_PORTA_LIDA: dict[str, tuple[float, bool]] = {}

FATIAS_DA_PONTE = 3

FATIAS_POR_RELATORIO_DE_ENTRADA = 2

MODOS_DA_PONTE = frozenset({"som", "haptica"})


HZ_QUE_ENGASGA = 1000.0 / 8
HZ_DO_JOGO = HZ_DO_CABO
SEGURA_O_NIVEL_S = 3.0


def nivel_do_movimento(hz: object) -> str:
    if isinstance(hz, bool) or not isinstance(hz, int | float) or hz != hz:
        return ""
    if hz >= HZ_DO_JOGO:
        return NIVEL_LISO
    if hz >= HZ_QUE_ENGASGA:
        return NIVEL_MEDIO
    return NIVEL_ENGASGA


SINAL_QUE_ATRASA_DBM = -48
SINAL_QUE_PERDE_APERTO_DBM = -52

FRACAO_QUE_AINDA_E_NORMAL = 0.6
FRACAO_QUE_ENGASGA = 0.3
MEIA_VIDA_DA_REFERENCIA_S = 120.0

CAUSA_LONGE = "longe"
CAUSA_LONGE_PAUSADA = "longe_pausada"
CAUSA_INTERFERENCIA = "interferencia"
CAUSA_ADAPTADOR_CHEIO = "adaptador_cheio"
CAUSA_SEM_SINAL = "sem_sinal"

_ORDEM_DO_NIVEL = {"": 0, NIVEL_LISO: 1, NIVEL_MEDIO: 2, NIVEL_ENGASGA: 3}


@dataclass(frozen=True)
class Diagnostico:
    nivel: str
    causa: str = ""


def atualizar_a_referencia(
    anterior: tuple[int, float, float] | None, dividem: int, hz: object, agora: float
) -> tuple[int, float, float]:
    valor = float(hz) if isinstance(hz, int | float) and not isinstance(hz, bool) else 0.0
    if anterior is None or anterior[0] != dividem:
        return dividem, valor, agora
    _, pico, quando = anterior
    pico *= 0.5 ** (max(0.0, agora - quando) / MEIA_VIDA_DA_REFERENCIA_S)
    return dividem, max(pico, valor), agora


def diagnosticar_o_movimento(
    hz: object,
    *,
    sinal_dbm: object = None,
    referencia_hz: float | None = None,
    via_radio: bool = True,
    adaptador_cheio: bool = False,
) -> Diagnostico:
    absoluto = nivel_do_movimento(hz)
    if not absoluto:
        return Diagnostico("")
    nivel = absoluto
    if referencia_hz is not None and referencia_hz > 0:
        razao = float(hz) / referencia_hz  # type: ignore[arg-type]
        relativo = (NIVEL_LISO if razao >= FRACAO_QUE_AINDA_E_NORMAL
                    else NIVEL_MEDIO if razao >= FRACAO_QUE_ENGASGA else NIVEL_ENGASGA)
        piso = NIVEL_ENGASGA if absoluto == NIVEL_ENGASGA else NIVEL_LISO
        nivel = max(piso, relativo, key=_ORDEM_DO_NIVEL.__getitem__)
    caindo = nivel != NIVEL_LISO
    if not via_radio:
        return Diagnostico(nivel)
    if caindo and adaptador_cheio and (
            isinstance(sinal_dbm, bool) or not isinstance(sinal_dbm, int | float)):
        return Diagnostico(nivel, CAUSA_ADAPTADOR_CHEIO)
    if isinstance(sinal_dbm, bool) or not isinstance(sinal_dbm, int | float):
        return Diagnostico(nivel if caindo else "", CAUSA_SEM_SINAL)
    if not caindo:
        return Diagnostico(nivel)
    if sinal_dbm <= SINAL_QUE_ATRASA_DBM:
        return Diagnostico(nivel, CAUSA_LONGE)
    return Diagnostico(nivel, CAUSA_ADAPTADOR_CHEIO if adaptador_cheio else CAUSA_INTERFERENCIA)


def sinais_dos_enlaces(
    ar: Mapping[str, Any], *, ler: Callable[[int, int], int | None] | None = None
) -> dict[str, int | None]:
    from hefesto_dualsense4unix.integrations import ar_do_adaptador as _ar

    leitor = ler if ler is not None else _ar.ler_rssi
    saida: dict[str, int | None] = {}
    for leitura in ar.values():
        conexoes = tuple(leitura.conexoes or ())
        for conexao in conexoes:
            if conexao.tipo == _ar.TIPO_ACL:
                saida[_hex(conexao.endereco)] = leitor(leitura.hci, conexao.handle)
        for conexao in conexoes:
            if conexao.tipo == _ar.TIPO_LE and _hex(conexao.endereco) not in saida:
                saida[_hex(conexao.endereco)] = leitor(leitura.hci, conexao.handle)
    return saida


PERIODO_DO_SINAL_S = 1.0


class LeitorDoSinal:
    def __init__(
        self,
        ler: Callable[[int, int], int | None] | None = None,
        *,
        relogio: Callable[[], float] = time.monotonic,
        periodo_s: float = PERIODO_DO_SINAL_S,
    ) -> None:
        self._ler = ler
        self._relogio = relogio
        self._periodo_s = periodo_s
        self._trava = threading.Lock()
        self._sinais: dict[str, int | None] = {}
        self._numero = 0
        self._lido_em = float("-inf")
        self._em_voo = False

    @property
    def em_voo(self) -> bool:
        with self._trava:
            return self._em_voo

    def talvez_ler(self, ar: Mapping[str, Any]) -> bool:
        from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

        agora = self._relogio()
        with self._trava:
            if self._em_voo or agora - self._lido_em < self._periodo_s:
                return False
            if self._ler is None and fake_mode_enabled():
                return False
            self._em_voo = True
            self._lido_em = agora
        leituras = dict(ar)

        def perguntar() -> None:
            try:
                sinais = sinais_dos_enlaces(leituras, ler=self._ler)
                with self._trava:
                    self._sinais = sinais
                    self._numero += 1
            except Exception:
                _log.debug("radio_sinal_nao_lido", exc_info=True)
            finally:
                with self._trava:
                    self._em_voo = False

        try:
            if not correr_fora_do_laco(perguntar):
                threading.Thread(target=perguntar, name="radio-sinal", daemon=True).start()
        except Exception:
            with self._trava:
                self._em_voo = False
            return False
        return True

    def leitura(self) -> tuple[int, dict[str, int | None]]:
        with self._trava:
            return self._numero, dict(self._sinais)

    def sinais(self) -> dict[str, int | None]:
        return self.leitura()[1]


FOLGA_DO_SINAL_DBM = 3
LEITURAS_PARA_O_SINAL_VOLTAR = 2

SEM_SINAL_SOLTA_A_PAUSA_S = 10.0


@dataclass
class PausaPeloSinal:
    pausada: bool = False
    _boas: int = 0
    _numero_visto: int = -1
    _visto_em: float | None = None

    def ver(self, sinal_dbm: object, agora: float, numero: int = 0) -> bool:
        if isinstance(sinal_dbm, bool) or not isinstance(sinal_dbm, int | float):
            sem_prova = self._visto_em is None or agora - self._visto_em > SEM_SINAL_SOLTA_A_PAUSA_S
            if self.pausada and sem_prova:
                self.pausada, self._boas = False, 0
            return self.pausada
        nova = numero != self._numero_visto
        self._numero_visto = numero
        if self._visto_em is None or nova:
            self._visto_em = agora
        if sinal_dbm <= SINAL_QUE_ATRASA_DBM:
            self.pausada, self._boas = True, 0
        elif sinal_dbm > SINAL_QUE_ATRASA_DBM + FOLGA_DO_SINAL_DBM:
            if self.pausada and nova:
                self._boas += 1
                if self._boas >= LEITURAS_PARA_O_SINAL_VOLTAR:
                    self.pausada, self._boas = False, 0
        elif nova:
            self._boas = 0
        return self.pausada


def palavra_das_pontes(pontes: int, n_max: int = PONTES_POR_ADAPTADOR_MEDIDO) -> str:
    if pontes < n_max:
        return PALAVRA_FOLGADA
    if pontes == n_max:
        return PALAVRA_APERTADA
    return PALAVRA_CHEIA


AR_DO_ADAPTADOR_PORTA_DIRETA = 1504.0
AR_DO_ADAPTADOR_ATRAS_DO_HUB = 1312.0

N_MAX_PELA_CAPACIDADE = False

DEGRAU_DO_MEIO_LIGADO = False
HZ_DA_PONTE_NO_DEGRAU = HZ_DA_PONTE / 2
MODOS_COM_DEGRAU = frozenset({"haptica"})

PRAZO_DO_DEGRAU_PEDIDO_S = 600.0
_DEGRAUS_PEDIDOS: dict[str, tuple[bool, float]] = {}

ACAO_CEDER_A_TAXA = "taxa"
ACAO_CEDER_A_PONTE = "ponte"


def custo_da_ponte(hz: float = HZ_DA_PONTE, fatias: float = FATIAS_DA_PONTE) -> float:
    return (fatias - 1) * hz


def parte_de_cada_ponte(
    controles: int,
    pontes: int,
    *,
    entrada: float | None = None,
    custo: float | None = None,
    piso_hz: float | None = None,
) -> float:
    if pontes <= 0:
        return 1.0
    total = ENTRADA_SATURADA_FATIAS_S if entrada is None else entrada
    preco = CUSTO_DA_PONTE_FATIAS_S if custo is None else custo
    piso = HZ_MINIMO_DE_ENTRADA_COM_PONTE if piso_hz is None else piso_hz
    sobra = total - FATIAS_POR_RELATORIO_DE_ENTRADA * piso * max(0, int(controles))
    if preco <= 0:
        return 1.0
    return max(0.0, min(1.0, sobra / (preco * pontes)))


def hz_de_entrada_com_pontes(
    controles: int,
    pontes: int,
    *,
    entrada: float | None = None,
    custo: float | None = None,
    piso_hz: float | None = None,
) -> float:
    total = ENTRADA_SATURADA_FATIAS_S if entrada is None else entrada
    preco = CUSTO_DA_PONTE_FATIAS_S if custo is None else custo
    parte = parte_de_cada_ponte(
        controles, pontes, entrada=entrada, custo=custo, piso_hz=piso_hz)
    livre = max(0.0, total - preco * max(0, pontes) * parte)
    return livre / FATIAS_POR_RELATORIO_DE_ENTRADA / max(1, int(controles))


def teto_de_pontes(
    controles: int,
    *,
    teto: int | None = None,
    entrada: float | None = None,
    custo: float | None = None,
    piso_hz: float | None = None,
) -> int:
    maximo = PONTES_POR_ADAPTADOR_MEDIDO if teto is None else int(teto)
    menor_parte = HZ_DA_PONTE_NO_DEGRAU / HZ_DA_PONTE
    for pontes in range(max(0, maximo), 0, -1):
        if parte_de_cada_ponte(controles, pontes, entrada=entrada, custo=custo,
                               piso_hz=piso_hz) >= menor_parte:
            return pontes
    return 0


def n_max_pela_capacidade(
    controles: int,
    *,
    ar: float | None = None,
    custo: float | None = None,
    piso_hz: float = HZ_QUE_ENGASGA,
    teto: int | None = None,
) -> int:
    preco = custo_da_ponte() if custo is None else custo
    c_eff = AR_DO_ADAPTADOR_PORTA_DIRETA if ar is None else ar
    maximo = PONTES_POR_ADAPTADOR_MEDIDO if teto is None else int(teto)
    sobra = c_eff - FATIAS_POR_RELATORIO_DE_ENTRADA * piso_hz * max(0, int(controles))
    if preco <= 0:
        return max(0, maximo)
    return max(0, min(maximo, int(sobra // preco)))


def quantos_com_som(n: int) -> str:
    return f"{n} {'controle' if n == 1 else 'controles'} com som ou vibração"


def n_max_do_adaptador(
    controles: int,
    *,
    ligado: bool | None = None,
    endereco: str = "",
    medida: MedidaDoAdaptador | None = None,
    **conta: Any,
) -> int:
    teto = conta.get("teto")
    livre = medida.entrada_livre if medida is not None else None
    custo = medida.custo_por_ponte if medida is not None else None
    if not (N_MAX_PELA_CAPACIDADE if ligado is None else ligado):
        if livre is not None and custo is not None and custo > 0:
            previsto = teto_de_pontes(controles, teto=teto, entrada=livre, custo=custo)
        else:
            previsto = teto_de_pontes(controles, teto=teto)
    else:
        if livre is not None and custo is not None and custo > 0:
            conta.setdefault("ar", livre)
            conta.setdefault("custo", custo)
        if endereco and "ar" not in conta:
            conta["ar"] = ar_da_porta(_porta_guardada(endereco))
        previsto = n_max_pela_capacidade(controles, **conta)
    corrigido = medida.teto_corrigido if medida is not None else None
    if corrigido is not None:
        previsto = min(previsto, corrigido)
    maximo = PONTES_POR_ADAPTADOR_MEDIDO
    if teto is not None:
        maximo = min(int(teto), maximo)
    return max(0, min(previsto, maximo))


JANELAS_ABAIXO_DO_PISO_PARA_CORRIGIR = 4
VALIDADE_DA_CORRECAO_DO_TETO_S = 120.0
PESO_DA_JANELA_NA_MEDIA_DO_TETO = 0.25


def entrada_em_fatias(relatorios_por_s: float) -> float:
    return FATIAS_POR_RELATORIO_DE_ENTRADA * relatorios_por_s


def deslocamento(soma_sem_ponte: float, soma_com_pontes: float) -> float:
    return entrada_em_fatias(soma_sem_ponte - soma_com_pontes)


def custo_por_ponte(soma_sem_ponte: float, soma_com_pontes: float, pontes: int) -> float | None:
    if pontes <= 0:
        return None
    return deslocamento(soma_sem_ponte, soma_com_pontes) / pontes


@dataclass(frozen=True)
class MedidaDoAdaptador:

    controles: int = 0
    pontes: int = 0
    hz_por_controle: float | None = None
    entrada_livre: float | None = None
    custo_por_ponte: float | None = None
    teto_corrigido: int | None = None

    def publicar(self) -> dict[str, Any]:
        return {
            "pontes_escrevendo": self.pontes,
            "hz_por_controle": _arredondado(self.hz_por_controle),
            "entrada_livre": _arredondado(self.entrada_livre),
            "custo_por_ponte": _arredondado(self.custo_por_ponte),
            "teto_corrigido": self.teto_corrigido,
        }


def _arredondado(valor: float | None) -> float | None:
    return None if valor is None else round(valor, 1)


def _media_movel(anterior: float | None, valor: float) -> float:
    if anterior is None:
        return valor
    return anterior + PESO_DA_JANELA_NA_MEDIA_DO_TETO * (valor - anterior)


class TetoMedido:

    def __init__(
        self,
        *,
        janelas: int = JANELAS_ABAIXO_DO_PISO_PARA_CORRIGIR,
        validade_s: float = VALIDADE_DA_CORRECAO_DO_TETO_S,
        piso_hz: float = HZ_MINIMO_DE_ENTRADA_COM_PONTE,
    ) -> None:
        self._janelas = max(1, int(janelas))
        self._validade_s = float(validade_s)
        self._piso_hz = float(piso_hz)
        self._formacao: tuple[frozenset[str], int] | None = None
        self._livre: float | None = None
        self._hz_livre: float | None = None
        self._sem_ponte_abaixo = 0
        self._custo: float | None = None
        self._pontes_do_custo = 0
        self._hz: float | None = None
        self._pontes = 0
        self._corrigido: int | None = None
        self._corrigido_em = 0.0
        self._seguidas = 0
        self._pontes_das_seguidas = -1
        self._de_volta = 0

    def ver(
        self,
        *,
        formacao: Iterable[str],
        controles: int,
        pontes_de_pe: int,
        pontes_escrevendo: int,
        entrada_por_s: float | None,
        agora: float,
    ) -> bool:
        antes = self._corrigido
        controles = max(0, int(controles))
        nova = (frozenset(formacao), controles)
        if nova != self._formacao:
            self._esquecer()
            self._formacao = nova
        self._vencer(agora)
        if entrada_por_s is None or controles <= 0 or pontes_de_pe != pontes_escrevendo:
            return self._corrigido != antes
        fatias = entrada_em_fatias(float(entrada_por_s))
        hz = float(entrada_por_s) / controles
        self._hz, self._pontes = hz, pontes_escrevendo
        if pontes_escrevendo <= 0:
            self._livre = _media_movel(self._livre, fatias)
            self._hz_livre = _media_movel(self._hz_livre, hz)
            self._seguidas, self._de_volta, self._pontes_das_seguidas = 0, 0, 0
            self._desmentir(hz)
            return self._corrigido != antes
        self._sem_ponte_abaixo = 0
        if self._hz_livre is not None and hz > self._hz_livre:
            self._hz_livre = hz
        if self._livre is not None:
            custo = (self._livre - fatias) / pontes_escrevendo
            self._custo = (
                custo if self._pontes_do_custo != pontes_escrevendo
                else _media_movel(self._custo, custo))
            self._pontes_do_custo = pontes_escrevendo
        self._corrigir(hz, pontes_escrevendo, agora)
        return self._corrigido != antes

    def _corrigir(self, hz: float, pontes: int, agora: float) -> None:
        if pontes != self._pontes_das_seguidas:
            self._seguidas, self._de_volta = 0, 0
            self._pontes_das_seguidas = pontes
        if hz < self._piso_hz:
            if self._hz_livre is not None and self._hz_livre < self._piso_hz:
                self._seguidas, self._de_volta = 0, 0
                return
            self._seguidas += 1
            self._de_volta = 0
            if self._seguidas < self._janelas:
                return
            if self._corrigido is None or pontes - 1 <= self._corrigido:
                self._corrigido, self._corrigido_em = pontes - 1, agora
            return
        self._seguidas = 0
        if self._corrigido is not None and pontes > self._corrigido:
            self._de_volta += 1
            if self._de_volta >= self._janelas:
                self._corrigido, self._de_volta = None, 0

    def _desmentir(self, hz: float) -> None:
        if self._corrigido is None or hz >= self._piso_hz:
            self._sem_ponte_abaixo = 0
            return
        self._sem_ponte_abaixo += 1
        if self._sem_ponte_abaixo < self._janelas:
            return
        self._corrigido, self._sem_ponte_abaixo = None, 0
        self._hz_livre = hz

    def _vencer(self, agora: float) -> None:
        if self._corrigido is not None and agora - self._corrigido_em > self._validade_s:
            self._corrigido = None
            self._seguidas, self._de_volta = 0, 0

    def _esquecer(self) -> None:
        self._livre = self._hz_livre = self._custo = self._hz = None
        self._pontes = self._pontes_do_custo = self._sem_ponte_abaixo = 0
        self._corrigido = None
        self._seguidas, self._de_volta, self._pontes_das_seguidas = 0, 0, -1

    def medida(self, agora: float | None = None) -> MedidaDoAdaptador:
        if agora is not None:
            self._vencer(agora)
        return MedidaDoAdaptador(
            controles=self._formacao[1] if self._formacao is not None else 0,
            pontes=self._pontes,
            hz_por_controle=self._hz,
            entrada_livre=self._livre,
            custo_por_ponte=self._custo,
            teto_corrigido=self._corrigido,
        )


def ar_da_porta(atras_de_hub: bool) -> float:
    return AR_DO_ADAPTADOR_ATRAS_DO_HUB if atras_de_hub else AR_DO_ADAPTADOR_PORTA_DIRETA


def atras_de_hub_no_sysfs(
    endereco: str,
    *,
    na_mesa: Callable[[], Mapping[str, str]] = adaptadores_na_mesa,
    adaptadores: Callable[[], Sequence[Adaptador]] = adaptadores_bluetooth,
) -> bool:
    alvo = norm_mac(endereco)
    interfaces = {nome for nome, mac in na_mesa().items() if norm_mac(mac) == alvo}
    return any(a.atras_de_hub for a in adaptadores() if a.interface in interfaces)


def _porta_guardada(endereco: str) -> bool:
    agora = time.monotonic()
    lida = _PORTA_LIDA.get(endereco)
    if lida is not None and agora - lida[0] < VALIDADE_DA_PORTA_S:
        return lida[1]
    atras = atras_de_hub_no_sysfs(endereco)
    _PORTA_LIDA[endereco] = (agora, atras)
    return atras


def hz_por_controle_na_conta(
    ar: float, controles: int, *, cheias: int, no_degrau: int = 0,
    custo: float | None = None, custo_no_degrau: float | None = None,
) -> float:
    preco = custo_da_ponte() if custo is None else custo
    meio = custo_da_ponte(HZ_DA_PONTE_NO_DEGRAU) if custo_no_degrau is None else custo_no_degrau
    livre = max(0.0, ar - preco * cheias - meio * no_degrau)
    return livre / FATIAS_POR_RELATORIO_DE_ENTRADA / max(1, int(controles))


def cabe_no_adaptador(
    ar: float,
    *,
    controles: int,
    pontes: int,
    teto: int | None = None,
    piso_hz: float | None = None,
    custo: float | None = None,
) -> bool:
    if controles <= 0:
        return True
    return pontes <= teto_de_pontes(controles, teto=teto, entrada=ar, custo=custo, piso_hz=piso_hz)


def adaptadores_que_a_formacao_pede(
    pontes: int,
    *,
    sem_ponte: int = 0,
    ar: float | None = None,
    teto: int | None = None,
    piso_hz: float | None = None,
    custo: float | None = None,
) -> int | None:
    c_eff = AR_DO_ADAPTADOR_PORTA_DIRETA if ar is None else ar
    todos = max(0, pontes) + max(0, sem_ponte)
    if todos == 0:
        return 0
    for quantos in range(1, todos + 1):
        no_cheio = (todos + quantos - 1) // quantos
        pontes_no_cheio = (max(0, pontes) + quantos - 1) // quantos
        if cabe_no_adaptador(c_eff, controles=no_cheio, pontes=pontes_no_cheio, teto=teto,
                             piso_hz=piso_hz, custo=custo):
            return quantos
    return None


@dataclass(frozen=True)
class PonteNaFila:
    uniq: str
    modo: str
    vaga: int
    parado_ha_s: float | None = None
    no_degrau: bool = False


@dataclass(frozen=True)
class Degrau:
    uniq: str
    acao: str
    hz_depois: float


def _vez_de_ceder(ponte: PonteNaFila) -> tuple[float, int]:
    parado = -1.0 if ponte.parado_ha_s is None else float(ponte.parado_ha_s)
    return (-parado, -ponte.vaga)


def pedir_o_degrau(
    uniq: str, ligado: bool | None, *, relogio: Callable[[], float] = time.monotonic
) -> bool:
    chave = _hex(uniq)
    if not chave:
        return False
    if ligado is None:
        _DEGRAUS_PEDIDOS.pop(chave, None)
    else:
        _DEGRAUS_PEDIDOS[chave] = (ligado, relogio() + PRAZO_DO_DEGRAU_PEDIDO_S)
    return True


def degrau_pedido(
    uniq: str, *, relogio: Callable[[], float] = time.monotonic
) -> bool | None:
    if not _DEGRAUS_PEDIDOS:
        return None
    pedido = _DEGRAUS_PEDIDOS.get(_hex(uniq))
    return pedido[0] if pedido is not None and relogio() < pedido[1] else None


def _o_degrau_vale(uniq: str) -> bool:
    pedido = degrau_pedido(uniq)
    return DEGRAU_DO_MEIO_LIGADO if pedido is None else pedido


def ordem_de_ceder(
    pontes: Iterable[PonteNaFila],
    *,
    controles: int,
    ar: float | None = None,
    piso_hz: float = HZ_QUE_ENGASGA,
    degrau: bool | None = None,
    custo: float | None = None,
    custo_no_degrau: float | None = None,
) -> list[Degrau]:
    c_eff = AR_DO_ADAPTADOR_PORTA_DIRETA if ar is None else ar
    fila = sorted(pontes, key=_vez_de_ceder)
    cheias = {p.uniq for p in fila if not p.no_degrau}
    meias = {p.uniq for p in fila if p.no_degrau}

    def hz() -> float:
        return hz_por_controle_na_conta(
            c_eff, controles, cheias=len(cheias), no_degrau=len(meias),
            custo=custo, custo_no_degrau=custo_no_degrau)

    passos: list[Degrau] = []
    if hz() >= piso_hz:
        return passos
    for p in fila:
        if (
            p.uniq in cheias
            and p.modo in MODOS_COM_DEGRAU
            and (_o_degrau_vale(p.uniq) if degrau is None else degrau)
        ):
            cheias.discard(p.uniq)
            meias.add(p.uniq)
            passos.append(Degrau(p.uniq, ACAO_CEDER_A_TAXA, hz()))
            if hz() >= piso_hz:
                return passos
    for p in fila:
        if p.uniq in cheias or p.uniq in meias:
            cheias.discard(p.uniq)
            meias.discard(p.uniq)
            passos.append(Degrau(p.uniq, ACAO_CEDER_A_PONTE, hz()))
            if hz() >= piso_hz:
                return passos
    return passos


@dataclass(frozen=True)
class ControleNoAr:
    uniq: str
    hz_movimento: float | None = None
    hz_voz: float | None = None
    ponte: str | None = None
    sinal_dbm: int | None = None


@dataclass(frozen=True)
class OrcamentoDoAdaptador:
    adaptador: str
    controles: tuple[ControleNoAr, ...] = ()
    n_max: int = PONTES_POR_ADAPTADOR_MEDIDO
    entrada_por_s: float | None = None
    saida_por_s: float | None = None
    canais_evitados: tuple[int, ...] | None = None
    motivo_do_ar: str = ""
    enlaces: Mapping[str, Mapping[str, Any]] | None = None

    @property
    def pontes(self) -> tuple[tuple[str, str], ...]:
        return tuple(
            (c.uniq, c.ponte) for c in self.controles if c.ponte in MODOS_DA_PONTE
        )

    @property
    def rotulo(self) -> str:
        return palavra_das_pontes(len(self.pontes), self.n_max)

    def publicar(self) -> dict[str, Any]:
        return {
            "controles": [
                {
                    "uniq": c.uniq,
                    "hz_movimento": c.hz_movimento,
                    "hz_voz": c.hz_voz,
                    "ponte": c.ponte,
                }
                for c in self.controles
            ],
            "pontes": [{"uniq": u, "modo": m} for u, m in self.pontes],
            "n_max": self.n_max,
            "rotulo": self.rotulo,
            "entrada_por_s": self.entrada_por_s,
            "saida_por_s": self.saida_por_s,
            "canais_evitados": (
                list(self.canais_evitados) if self.canais_evitados is not None else None
            ),
            "motivo_do_ar": self.motivo_do_ar,
            "enlaces": {k: dict(v) for k, v in (self.enlaces or {}).items()},
        }


def _sinal_ou_none(valor: Any) -> int | None:
    if isinstance(valor, bool) or not isinstance(valor, int | float) or valor != valor:
        return None
    return int(valor)


def _numero_ou_none(valor: Any) -> float | None:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    return float(valor)


def orcamento_por_adaptador(
    controles: Iterable[Mapping[str, Any]],
    *,
    ar: Mapping[str, Any] | None = None,
    canais_evitados: Mapping[str, tuple[int, ...] | None] | None = None,
    enlaces: Mapping[str, Mapping[str, Any]] | None = None,
    sinais: Mapping[str, int | None] | None = None,
    n_max: int | None = None,
    n_max_medido: Mapping[str, int] | None = None,
    raiz: str = RAIZ_DO_HIDRAW,
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
) -> dict[str, OrcamentoDoAdaptador]:
    no_radio = [
        c for c in controles
        if c.get("transport") == "bt" and c.get("connected", True)
    ]
    sem_endereco = [
        _hex(str(c.get("uniq") or ""))
        for c in no_radio
        if not _MAC_RE.match(str(c.get("adaptador") or "").lower())
    ]
    resolvidos = adaptador_por_uniq(
        [u for u in sem_endereco if u], raiz=raiz, listar=listar, ler=ler
    )
    por_adaptador: dict[str, list[ControleNoAr]] = {}
    for c in no_radio:
        uniq = _hex(str(c.get("uniq") or ""))
        publicado = str(c.get("adaptador") or "").lower()
        endereco = publicado if _MAC_RE.match(publicado) else resolvidos.get(uniq, "")
        ponte = c.get("ponte_do_radio")
        por_adaptador.setdefault(endereco if uniq else SEM_ADAPTADOR, []).append(
            ControleNoAr(
                uniq=uniq,
                hz_movimento=_numero_ou_none(c.get("hz_movimento")),
                hz_voz=_numero_ou_none(c.get("hz_voz")),
                ponte=ponte if ponte in MODOS_DA_PONTE else None,
                sinal_dbm=_sinal_ou_none(c.get("sinal_dbm")),
            )
        )
    medidos = dict(ar or {})
    do_governador = dict(n_max_medido or {})
    evitados = dict(canais_evitados or {})
    lidos = dict(enlaces or {})
    sinais_lidos = dict(sinais or {})
    enderecos = (set(por_adaptador) | {e for e in medidos if e} | {e for e in evitados if e}
                 | {e for e in lidos if e})
    saida: dict[str, OrcamentoDoAdaptador] = {}
    for endereco in sorted(enderecos):
        leitura = medidos.get(endereco)
        saida[endereco] = OrcamentoDoAdaptador(
            adaptador=endereco,
            controles=tuple(por_adaptador.get(endereco, ())),
            n_max=(
                do_governador[endereco] if endereco in do_governador
                else n_max_do_adaptador(
                    len(por_adaptador.get(endereco, ())), endereco=endereco, teto=n_max)),
            entrada_por_s=_numero_ou_none(getattr(leitura, "entrada_por_s", None)),
            saida_por_s=_numero_ou_none(getattr(leitura, "saida_por_s", None)),
            canais_evitados=evitados.get(endereco),
            enlaces=_enlaces_publicaveis(lidos.get(endereco), sinais_lidos),
            motivo_do_ar=(
                str(getattr(leitura, "motivo", "") or "")
                if leitura is not None
                else ("" if endereco == SEM_ADAPTADOR else "o medidor não leu este adaptador")
            ),
        )
    return saida


def _enlaces_publicaveis(
    lidos: Mapping[str, Any] | None, sinais: Mapping[str, int | None]
) -> dict[str, dict[str, Any]]:
    saida: dict[str, dict[str, Any]] = {}
    for aparelho, lido in (lidos or {}).items():
        evitados = getattr(lido, "canais_evitados", None)
        ligacao = getattr(lido, "qualidade_do_enlace", None)
        rssi = sinais.get(_hex(aparelho))
        saida[_hex(aparelho)] = {
            "le": bool(getattr(lido, "le", False)),
            "canais_evitados": list(evitados) if evitados is not None else None,
            "qualidade_do_enlace": ligacao if isinstance(ligacao, int) else None,
            "rssi": rssi if isinstance(rssi, int) and not isinstance(rssi, bool) else None,
        }
    return saida


def _valor_do_uevent(texto: str, marca: str) -> str:
    for linha in texto.splitlines():
        if linha.startswith(marca):
            return linha[len(marca) :].strip()
    return ""


def _hex(valor: str) -> str:
    return norm_mac(valor) or ""


__all__ = [
    "ACAO_CEDER_A_PONTE",
    "ACAO_CEDER_A_TAXA",
    "AR_DO_ADAPTADOR_ATRAS_DO_HUB",
    "AR_DO_ADAPTADOR_PORTA_DIRETA",
    "CAUSA_ADAPTADOR_CHEIO",
    "CAUSA_INTERFERENCIA",
    "CAUSA_LONGE",
    "CAUSA_LONGE_PAUSADA",
    "CAUSA_SEM_SINAL",
    "CORTE_APERTADA",
    "CORTE_FOLGADA",
    "CUSTO_DA_PONTE_FATIAS_S",
    "DEGRAU_DO_MEIO_LIGADO",
    "ENTRADA_SATURADA_FATIAS_S",
    "FATIAS_DA_PONTE",
    "FATIAS_POR_RELATORIO_DE_ENTRADA",
    "FOLGA_DO_SINAL_DBM",
    "FRACAO_QUE_AINDA_E_NORMAL",
    "FRACAO_QUE_ENGASGA",
    "HZ_AUDIO_COM_MIC",
    "HZ_DA_PONTE",
    "HZ_DA_PONTE_NO_DEGRAU",
    "HZ_DO_JOGO",
    "HZ_INPUT_COM_MIC",
    "HZ_INPUT_SEM_MIC",
    "HZ_MINIMO_DE_ENTRADA_COM_PONTE",
    "HZ_QUE_ENGASGA",
    "JANELAS_ABAIXO_DO_PISO_PARA_CORRIGIR",
    "LEITURAS_PARA_O_SINAL_VOLTAR",
    "MODOS_COM_DEGRAU",
    "MODOS_DA_PONTE",
    "NIVEL_ENGASGA",
    "NIVEL_LISO",
    "NIVEL_MEDIO",
    "N_MAX_PELA_CAPACIDADE",
    "PALAVRAS_DE_CULPA",
    "PALAVRA_APERTADA",
    "PALAVRA_CHEIA",
    "PALAVRA_FOLGADA",
    "PERIODO_DO_SINAL_S",
    "PESO_DA_JANELA_NA_MEDIA_DO_TETO",
    "PONTES_POR_ADAPTADOR_MEDIDO",
    "PRAZO_DO_DEGRAU_PEDIDO_S",
    "QUEDA_NO_MOTOR",
    "QUEDA_PASSOU_DO_PRAZO",
    "SEGURA_O_NIVEL_S",
    "SEM_ADAPTADOR",
    "SEM_SINAL_SOLTA_A_PAUSA_S",
    "SINAL_QUE_ATRASA_DBM",
    "SINAL_QUE_PERDE_APERTO_DBM",
    "SLOTS_POR_RELATORIO",
    "SLOTS_POR_SEGUNDO",
    "VALIDADE_DA_CORRECAO_DO_TETO_S",
    "ControleNoAr",
    "Degrau",
    "Diagnostico",
    "LeitorDoSinal",
    "MedidaDoAdaptador",
    "Ocupacao",
    "OrcamentoDoAdaptador",
    "PausaPeloSinal",
    "PonteNaFila",
    "TetoMedido",
    "adaptador_por_uniq",
    "adaptadores_que_a_formacao_pede",
    "ar_da_porta",
    "atras_de_hub_no_sysfs",
    "atualizar_a_referencia",
    "cabe_no_adaptador",
    "custo_da_ponte",
    "custo_por_ponte",
    "degrau_pedido",
    "deslocamento",
    "diagnosticar_o_movimento",
    "entrada_em_fatias",
    "hz_de_entrada_com_pontes",
    "hz_por_controle_na_conta",
    "n_max_do_adaptador",
    "n_max_pela_capacidade",
    "nivel_do_movimento",
    "orcamento_por_adaptador",
    "ordem_de_ceder",
    "palavra_da_ocupacao",
    "palavra_das_pontes",
    "parte_de_cada_ponte",
    "pedir_o_degrau",
    "quantos_com_som",
    "sinais_dos_enlaces",
    "teto_de_pontes",
]
