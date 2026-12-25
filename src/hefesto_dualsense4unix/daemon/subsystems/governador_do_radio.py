from __future__ import annotations

import math
import os
import re
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.core.atraso_da_entrada import ATRASOS
from hefesto_dualsense4unix.daemon.passos_do_laco import PassosDoLaco
from hefesto_dualsense4unix.integrations import diario_do_radio as diario
from hefesto_dualsense4unix.integrations.alto_falante_bt import A_FONTE_SECOU, TETO_DE_CEDER_S
from hefesto_dualsense4unix.integrations.ar_do_adaptador import (
    ADAPTADOR_DESLIGADO,
    ADAPTADOR_SUMIU,
    IOCTL_FALHOU,
    SEM_BLUETOOTH,
    TIPO_ACL,
)
from hefesto_dualsense4unix.integrations.radio_da_mesa import (
    ACAO_CEDER_A_TAXA,
    PONTES_POR_ADAPTADOR_MEDIDO,
    LeitorDoSinal,
    MedidaDoAdaptador,
    PausaPeloSinal,
    PonteNaFila,
    TetoMedido,
    n_max_do_adaptador,
    ordem_de_ceder,
    quantos_com_som,
)
from hefesto_dualsense4unix.utils.escrita_inteira import correr_fora_do_laco
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

PERIODO_S = 0.25

LIMIAR_DO_DEFICIT = 20

JANELAS_DO_LIMIAR = 2.0

FRACAO_DO_ENGASGO = 0.5

FILA_DO_ENGASGO_EM_LIMIARES = 2.0

FOLGA_PARA_VOLTAR = 10

ESPERA_DA_FILA_PARADA_S = 5.0

TETO_DA_ESPERA_DA_FILA_S = 60.0

ESCRITAS_QUE_PROVAM_QUE_A_FILA_ANDA = 64

INTERVALO_DAS_BORDAS_NO_DIARIO_S = 60.0

VALIDADE_DO_PEDIDO_S = 15.0

ESCRITAS_DA_SONDA = 4

PRAZO_PARA_SUBIR_S = 30.0

INTERVALO_DAS_AUTORIZACOES_S = 1.0

TIPO_SOM = "som"
TIPO_VIBRACAO = "vibracao"

MODO_NA_ORDEM_DE_CEDER = {TIPO_SOM: "som", TIPO_VIBRACAO: "haptica"}

QUEM = "governador"

ADAPTADOR_CHEIO = "adaptador cheio"
SEM_AR_PARA_A_PONTE = "sem ar para a ponte"
CEDEU_NA_FONTE = "cedeu na fonte"
VOLTOU_A_ESCREVER = "voltou a escrever"
FILA_PARADA = "fila parada"
FILA_ANDOU = "fila voltou a andar"
PAUSADA_PELO_SINAL = "pausada pelo sinal"
VOLTOU_DO_SINAL = "voltou do sinal"
PAUSADA_PELA_ENTRADA = "pausada pela entrada"
VOLTOU_DA_ENTRADA = "voltou da entrada"

ENTRADA_EM_DIA_SOLTA_A_PAUSA_S = 2.0

MOTIVO_DO_REINICIO = "o daemon reiniciou"

MOTIVO_CHEIO = "cheio"
MOTIVO_PARADO = "parado"
MOTIVO_SEM_MEDIDA = "sem medida"
MOTIVO_SEM_AR = "sem ar"

TETO_DO_NAO_SEI_S = 8 * PERIODO_S

POR_QUE_NAO_HA_VAGA = "não há vaga em outro adaptador"
POR_QUE_NAO_SEI_SE_HA_VAGA = "não sei se há vaga em outro adaptador"

PESO_DA_JANELA_NA_MEDIA = 0.25

_ADAPTADOR_FORA = frozenset({ADAPTADOR_DESLIGADO, ADAPTADOR_SUMIU, IOCTL_FALHOU, SEM_BLUETOOTH})

FRASE_DA_FILA_PARADA = "Este adaptador parou de enviar. O som volta sozinho."

_ENDERECO_DE_RADIO = re.compile(r"(?i)(?<![0-9a-f])[0-9a-f]{2}(?::[0-9a-f]{2}){5}(?![0-9a-f])")


def nome_da_porta(endereco: str, *, amostra: Mapping[str, Any] | None = None) -> str:
    try:
        from hefesto_dualsense4unix.integrations import bluez_dbus

        if not endereco or bluez_dbus.a_suite_esta_rodando():
            return ""
        alvo = endereco.lower()
        interface = ""
        for leitura in (amostra or {}).values():
            if str(getattr(leitura, "endereco", "") or "").lower() == alvo:
                hci = getattr(leitura, "hci", None)
                if isinstance(hci, int) and not isinstance(hci, bool):
                    interface = f"hci{hci}"
                break
        if not interface:
            pelo_kernel = bluez_dbus.enderecos_pelo_kernel() or {}
            interface = next(
                (h for h, e in sorted(pelo_kernel.items()) if str(e).lower() == alvo), ""
            )
        if not interface:
            return ""
        from hefesto_dualsense4unix.integrations.mesa_de_radio import adaptadores_bluetooth

        lugar = next((a for a in adaptadores_bluetooth() if a.interface == interface), None)
        if lugar is None or not lugar.caminho:
            return ""
        from hefesto_dualsense4unix.integrations import entrada_a_entrada

        return entrada_a_entrada.nome_da_porta(lugar.caminho) or ""
    except Exception:
        logger.debug("governador_nome_da_porta_ilegivel", exc_info=True)
        return ""


def _o_lugar(nome: str, *, com_em: bool = False, maiuscula: bool = False) -> str:
    from hefesto_dualsense4unix.utils.rotulo_da_entrada import (
        com_artigo,
        na_frase_do_rotulo,
    )

    return com_artigo(na_frase_do_rotulo(nome), em=com_em, maiuscula=maiuscula)


def _chave(uniq: str) -> str:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    return norm_mac(uniq) or str(uniq or "").lower()


def _nada_a_listar(_raiz: str) -> list[str]:
    return []


def _nenhum_diario() -> list[dict[str, Any]]:
    return []


def _tipo(tipo: str) -> str:
    return TIPO_VIBRACAO if tipo in ("haptica", "háptica", TIPO_VIBRACAO) else TIPO_SOM


class _HidrawIlegivelError(RuntimeError):
    ...


def _listar_o_hidraw(raiz: str) -> list[str]:
    try:
        return os.listdir(raiz)
    except OSError as erro:
        raise _HidrawIlegivelError(raiz) from erro


def _adaptador_pelo_hid_phys(uniq: str) -> str:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio, usb_pai
    from hefesto_dualsense4unix.integrations.radio_da_mesa import adaptador_por_uniq

    raiz = str(getattr(dualsense_bt_audio, "_SYSFS_HIDRAW", "") or usb_pai.RAIZ_HIDRAW)
    return adaptador_por_uniq([uniq], raiz=raiz, listar=_listar_o_hidraw).get(uniq, "")


@dataclass(eq=False)
class Vaga:
    uniq: str
    adaptador: str
    tipo: str
    alem_do_limite: bool = False
    por_escolha_do_usuario: bool = False
    sem_medida: bool = False
    pedida_em: float = 0.0
    escritas: int = 0
    hz: float | None = None
    _cedendo_pela_fila: bool = False
    sonda: int = 0
    _sondadas: int = 0
    longe: bool = False
    atrasada: bool = False
    no_degrau: bool = False
    derrubar: bool = False
    subiu_em: float | None = None
    solta: bool = False
    _vistas: int = 0
    _calada: bool = False
    _dono: Any = field(default=None, repr=False)

    @property
    def pausada(self) -> bool:
        return self.longe or self.atrasada

    @property
    def cedendo(self) -> bool:
        return self.pausada or (self._cedendo_pela_fila and self.sonda <= 0)

    @cedendo.setter
    def cedendo(self, valor: bool) -> None:
        self._cedendo_pela_fila = bool(valor)
        if not valor:
            self.sonda = 0

    def contar_escrita(self) -> None:
        self.escritas += 1
        if self.sonda > 0:
            self.sonda -= 1
            self._sondadas += 1
            return
        provadas = self.escritas - self._sondadas
        if provadas == ESCRITAS_QUE_PROVAM_QUE_A_FILA_ANDA and self._dono is not None:
            try:
                self._dono._a_fila_andou(self.adaptador)
            except Exception:
                logger.debug("governador_fila_andou_falhou", exc_info=True)

    def subiu(self, tipo: str | None = None) -> None:
        if self._dono is not None:
            self._dono._subiu(self, tipo)

    def soltar(self, por_que: str = "a ponte desceu") -> None:
        if self._dono is not None:
            self._dono._soltar(self, por_que)

    def fila_parada(self, cedendo_s: float) -> None:
        if self._dono is not None:
            self._dono._fila_parada(self.adaptador, [self], cedendo_s, pelo="kernel")


@dataclass(frozen=True)
class Recusa:
    uniq: str
    adaptador: str
    tipo: str
    motivo: str
    vagas: tuple[str, ...] = ()
    n_max: int = PONTES_POR_ADAPTADOR_MEDIDO
    nomear: Callable[[str], str] | None = field(default=None, repr=False, compare=False)

    def nome_de(self, endereco: str) -> str:
        if self.nomear is None or not endereco:
            return ""
        try:
            nome = str(self.nomear(endereco) or "").strip()
        except Exception:
            return ""
        if not nome or _ENDERECO_DE_RADIO.search(nome):
            return ""
        return nome

    @property
    def frase(self) -> str:
        if self.motivo == MOTIVO_PARADO:
            return FRASE_DA_FILA_PARADA
        if self.n_max <= 0:
            return ""
        nome = self.nome_de(self.adaptador)
        sujeito = _o_lugar(nome, maiuscula=True) if nome else "Este adaptador"
        cheio = f"{sujeito} já tem {quantos_com_som(self.n_max)}."
        if self.motivo == MOTIVO_SEM_MEDIDA:
            return cheio
        onde = [_o_lugar(n, com_em=True) for n in dict.fromkeys(map(self.nome_de, self.vagas)) if n]
        if onde:
            juntos = onde[0] if len(onde) == 1 else f"{', '.join(onde[:-1])} e {onde[-1]}"
            return f"{cheio} Há vaga {juntos}."
        if self.vagas:
            return f"{cheio} Há vaga em outro adaptador."
        return cheio


@dataclass
class _Estado:
    fila: float = 0.0
    cedendo: bool = False
    cedendo_desde: float | None = None
    cedendo_medido_s: float = 0.0
    episodio_escrito: bool = False
    ultimo_ar: Any = None
    deficit_medido: bool = False
    por_ponte: float | None = None
    vez: int = 0
    inteiro: bool = False
    escreveram: int = 0
    janela_nova: bool = False
    sem_escrita: float | None = None
    sondadas: int = 0
    no_ar_da_sonda: float = 0.0
    a_sonda_saiu: bool = False

    def recolher_a_sonda(self) -> None:
        self.sem_escrita = None
        self.sondadas = 0
        self.no_ar_da_sonda = 0.0


@dataclass
class _JanelaMedida:
    com_escrita: list[Any]
    no_ar: float
    janela_s: float
    por_ponte_na_janela: float = 0.0
    escritas: int = 0


@dataclass
class _BordasNoDiario:
    escrita_em: float | None = None
    calados: int = 0


@dataclass
class _Pedido:
    uniq: str
    tipo: str
    adaptador: str
    vagas: tuple[str, ...]
    renovado_em: float


@dataclass
class _EsperaDaMedida:
    uniq: str
    adaptador: str
    renovada_em: float


@dataclass
class _EpisodioDaFila:
    espera_s: float
    desde: float
    tentativas: int = 0


class GovernadorDoRadio:
    def __init__(
        self,
        *,
        medidor: Any = None,
        n_max: int = PONTES_POR_ADAPTADOR_MEDIDO,
        adaptador_de: Callable[[str], str] | None = None,
        registrar: Callable[..., Any] | None = None,
        relogio: Callable[[], float] = time.monotonic,
        periodo_s: float = PERIODO_S,
        nomear: Callable[[str], str] | None = None,
        ler_o_diario: Callable[[], Iterable[dict[str, Any]]] | None = None,
        controles_no_radio: Callable[[], Iterable[str]] | None = None,
        ultimo_atraso: Callable[[str], float | None] = ATRASOS.ultimo,
    ) -> None:
        self._medidor = medidor
        self._ultimo_atraso = ultimo_atraso
        self._atrasados: set[str] = set()
        self._controles_no_radio = controles_no_radio
        self._no_radio: frozenset[str] | None = None
        self.n_max = int(n_max)
        self._adaptador_de = adaptador_de or _adaptador_pelo_hid_phys
        self._registrar = registrar or diario.registrar
        self._relogio = relogio
        self._periodo_s = periodo_s
        self._nomear: Callable[[str], str] = nomear or (
            lambda endereco: nome_da_porta(endereco, amostra=self.ultima_amostra())
        )
        if ler_o_diario is not None:
            self._ler_o_diario: Callable[[], Iterable[dict[str, Any]]] = ler_o_diario
        elif registrar is None:
            self._ler_o_diario = diario.ler
        else:
            self._ler_o_diario = _nenhum_diario
        self._fantasmas_fechadas = False
        self._passos = PassosDoLaco(laco="governador_do_radio")
        self._trava = threading.RLock()
        self._trava_do_par = threading.RLock()
        self._vagas: list[Vaga] = []
        self._estados: dict[str, _Estado] = {}
        self._tetos: dict[str, TetoMedido] = {}
        self._corrigidos_marcados: dict[str, int | None] = {}
        self._pedidos: dict[str, _Pedido] = {}
        self._sem_ar: dict[str, _EsperaDaMedida] = {}
        self._autorizados: dict[tuple[str, str], str] = {}
        self._autorizacoes_vistas_em = -math.inf
        self._parado_ate: dict[str, float] = {}
        self._episodios: dict[str, _EpisodioDaFila] = {}
        self._bordas_no_diario: dict[str, _BordasNoDiario] = {}
        self._amostra: dict[str, Any] | None = None
        self._lista_lida = True
        self.leitor_do_sinal = LeitorDoSinal()
        self._pausas: dict[str, PausaPeloSinal] = {}
        self._nao_sei_desde: float | None = None
        self._esperando_medida: dict[str, _EsperaDaMedida] = {}
        self._esperando_a_fila: dict[str, _EsperaDaMedida] = {}
        self._thread: threading.Thread | None = None
        self._medindo_fora = False
        self._parar = threading.Event()
        self._ligado = False
        self._amostrada_em = -math.inf
        self.ao_autorizar: Callable[[str], None] | None = None


    @classmethod
    def de_producao(
        cls, controles_no_radio: Callable[[], Iterable[str]] | None = None
    ) -> GovernadorDoRadio:
        from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

        medidor = None
        if not fake_mode_enabled():
            from hefesto_dualsense4unix.integrations.ar_do_adaptador import MedidorDeAr

            medidor = MedidorDeAr(janela_s=PERIODO_S)
        return cls(medidor=medidor, controles_no_radio=controles_no_radio)

    def ultima_amostra(self) -> dict[str, Any] | None:
        if self._pede_a_medida() and not self._medindo_fora:
            self._medindo_fora = True
            if not correr_fora_do_laco(self._medir_fora):
                self._medir_fora()
        with self._trava:
            return None if self._amostra is None else dict(self._amostra)

    def iniciar(self) -> None:
        if self._medidor is None:
            return
        self._parar.clear()
        self._ligado = True
        if self._garantir_o_fio():
            logger.info("governador_do_radio_iniciado", n_max=self.n_max)

    def parar(self, esperar_s: float = 1.0) -> None:
        self._parar.set()
        with self._trava:
            self._ligado = False
            thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=esperar_s)

    def em_repouso(self) -> bool:
        with self._trava:
            return self._ligado and not self._fio_vivo()

    def _fio_vivo(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _garantir_o_fio(self) -> bool:
        with self._trava:
            if not self._ligado or self._parar.is_set() or self._fio_vivo():
                return False
            self._thread = threading.Thread(
                target=self._laco, name="hefesto-governador", daemon=True
            )
            self._thread.start()
            return True

    def _tem_trabalho(self) -> bool:
        return bool(
            self._vagas or self._pedidos or self._esperando_medida or self._autorizados
            or self._sem_ar or self._esperando_a_fila
            or self._estados or self._pausas
        )

    def _repousar_se_ocioso(self) -> bool:
        with self._trava:
            if self._tem_trabalho():
                return False
            if self._thread is threading.current_thread():
                self._thread = None
        logger.debug("governador_em_repouso")
        return True

    def _pede_a_medida(self) -> bool:
        with self._trava:
            return (
                self._medidor is not None
                and self._ligado
                and not self._fio_vivo()
                and self._relogio() - self._amostrada_em >= self._periodo_s
            )

    def _medir_fora(self) -> None:
        try:
            self._medir_se_em_repouso()
        finally:
            self._medindo_fora = False

    def _medir_se_em_repouso(self) -> None:
        if not self._pede_a_medida():
            return
        try:
            crua = dict(self._medidor.amostrar())
        except Exception:
            logger.debug("governador_medidor_falhou", exc_info=True)
            return
        no_radio = self._ler_quem_e_controle()
        with self._trava:
            self._guardar_a_amostra(crua, no_radio)

    def _laco(self) -> None:
        self._passos.passo("fantasmas", self.fechar_as_pontes_fantasmas)
        if self._repousar_se_ocioso():
            return
        while not self._parar.wait(self._periodo_s):
            self._passos.passo("tique", self.tique)
            if self._repousar_se_ocioso():
                return


    def fechar_as_pontes_fantasmas(self) -> int:
        with self._trava:
            if self._fantasmas_fechadas:
                return 0
            self._fantasmas_fechadas = True
        try:
            de_pe = diario.pontes_de_pe(list(self._ler_o_diario()), math.inf)
        except Exception:
            logger.debug("governador_diario_ilegivel_no_arranque", exc_info=True)
            return 0
        fechadas = 0
        with self._trava_do_par:
            with self._trava:
                nossas = {(v.uniq, v.tipo) for v in self._vagas if v.subiu_em is not None}
            for adaptador, pontes in sorted(de_pe.items()):
                for controle, tipo in sorted(pontes):
                    if (controle, tipo) in nossas:
                        continue
                    self._escrever(
                        diario.PONTE_DESCEU,
                        MOTIVO_DO_REINICIO,
                        adaptador=adaptador or None,
                        controle=controle,
                        tipo=tipo,
                    )
                    fechadas += 1
        if fechadas:
            logger.info("governador_fechou_pontes_fantasmas", pontes=fechadas)
        return fechadas


    def _adaptadores_com_vaga(self, exceto: str) -> tuple[str, ...]:
        conhecidos: set[str] = {v.adaptador for v in self._vagas if v.adaptador}
        for endereco, ar in (self._amostra or {}).items():
            if endereco and str(getattr(ar, "motivo", "") or "") not in _ADAPTADOR_FORA:
                conhecidos.add(endereco)
        agora = self._relogio()
        livres = [
            endereco
            for endereco in sorted(conhecidos)
            if endereco != exceto
            and self._parado_ate.get(endereco, 0.0) <= agora
            and sum(1 for v in self._vagas if v.adaptador == endereco) < self._n_max_de(endereco)
        ]
        return self._na_ordem_da_d8(livres, exceto)

    def _n_max_de(self, adaptador: str) -> int:
        return n_max_do_adaptador(
            len(self._controles_do_adaptador(adaptador)), endereco=adaptador, teto=self.n_max,
            medida=self._medida_de(adaptador))

    def _acl_do_adaptador(self, adaptador: str) -> list[str]:
        ar = (self._amostra or {}).get(adaptador)
        enlaces = getattr(ar, "conexoes", None) or ()
        chaves = (
            _chave(str(getattr(e, "endereco", "") or ""))
            for e in enlaces
            if getattr(e, "tipo", None) == TIPO_ACL
        )
        return [c for c in chaves if c]

    def _controles_do_adaptador(self, adaptador: str) -> list[str]:
        acl = self._acl_do_adaptador(adaptador)
        if self._no_radio is None:
            return acl
        return [c for c in acl if c in self._no_radio]

    def _medida_de(self, adaptador: str) -> MedidaDoAdaptador | None:
        teto = self._tetos.get(adaptador)
        return None if teto is None else teto.medida(self._relogio())

    def _medir_o_teto(
        self, amostra: Mapping[str, Any], por_adaptador: Mapping[str, list[Vaga]], agora: float
    ) -> None:
        for endereco in [e for e in self._tetos if e not in amostra]:
            del self._tetos[endereco]
            self._corrigidos_marcados.pop(endereco, None)
        for endereco, ar in amostra.items():
            formacao = self._acl_do_adaptador(endereco)
            controles = len(self._controles_do_adaptador(endereco))
            vagas = por_adaptador.get(endereco, [])
            estado = self._estados.get(endereco)
            if vagas and (estado is None or not estado.janela_nova):
                continue
            de_pe = sum(1 for v in vagas if not (v.pausada or v._cedendo_pela_fila))
            escreveram = estado.escreveram if (vagas and estado is not None) else 0
            teto = self._tetos.setdefault(endereco, TetoMedido())
            teto.ver(formacao=formacao, controles=controles, pontes_de_pe=de_pe,
                     pontes_escrevendo=escreveram,
                     entrada_por_s=getattr(ar, "entrada_por_s", None), agora=agora)
            corrigido = teto.medida(agora).teto_corrigido
            if corrigido != self._corrigidos_marcados.get(endereco):
                self._corrigidos_marcados[endereco] = corrigido
                self._marcar_o_limite(endereco)

    def _marcar_o_limite(self, adaptador: str) -> None:
        limite = self._n_max_de(adaptador)
        no_adaptador = [v for v in self._vagas if v.adaptador == adaptador]
        for indice, vaga in enumerate(no_adaptador):
            alem = indice >= limite
            if vaga.alem_do_limite != alem:
                vaga.alem_do_limite = alem
                logger.info("governador_teto_medido", adaptador=adaptador, uniq=vaga.uniq,
                            alem_do_limite=alem, n_max=limite)

    def tetos(self) -> dict[str, int]:
        with self._trava:
            conhecidos = set(self._amostra or {}) | {v.adaptador for v in self._vagas}
            return {e: self._n_max_de(e) for e in sorted(conhecidos) if e}

    def _nao_sei_se_ha_vaga(self, exceto: str) -> bool:
        if self._medidor is None:
            return False
        if self._amostra is None or not self._lista_lida:
            return True
        return any(
            endereco != exceto and str(getattr(ar, "motivo", "") or "") == IOCTL_FALHOU
            for endereco, ar in self._amostra.items()
        )

    def _na_ordem_da_d8(self, livres: list[str], exceto: str) -> tuple[str, ...]:
        from hefesto_dualsense4unix.integrations import plano_de_radio

        controles: dict[str, dict[str, Any]] = {}
        for endereco in self._amostra or {}:
            for chave in self._controles_do_adaptador(endereco):
                controles.setdefault(chave, {"uniq": chave, "adaptador": endereco})
        for vaga in self._vagas:
            if vaga.adaptador:
                chave = _chave(vaga.uniq)
                controles[chave] = {
                    "uniq": chave,
                    "adaptador": vaga.adaptador,
                    "ponte_do_radio": "haptica" if vaga.tipo == TIPO_VIBRACAO else "som",
                }
        planos = plano_de_radio.plano_por_adaptador(
            [{"transport": "bt", "connected": True, **c} for c in controles.values()],
            adaptadores=[*livres, exceto],
            n_max=self.n_max,
            listar=_nada_a_listar,
        )
        ordem = [
            str(p.endereco)
            for p in plano_de_radio.ordem_dos_destinos(planos, exceto=exceto)
            if p.endereco in livres
        ]
        return (*ordem, *(e for e in livres if e not in ordem))

    def pedir_vaga(self, uniq: str, tipo: str) -> Vaga | Recusa:
        self._medir_se_em_repouso()
        try:
            return self._decidir_a_vaga(uniq, tipo)
        finally:
            self._garantir_o_fio()

    def _decidir_a_vaga(self, uniq: str, tipo: str) -> Vaga | Recusa:
        adaptador = ""
        try:
            adaptador = str(self._adaptador_de(uniq) or "").lower()
        except Exception:
            logger.debug("governador_adaptador_ilegivel", uniq=uniq, exc_info=True)
        tipo = _tipo(tipo)
        chave = _chave(uniq)
        agora = self._relogio()
        with self._trava:
            self._recolher(agora)
            if not adaptador:
                return self._conceder(uniq, "", tipo, alem=False, agora=agora)
            for par in [p for p in self._autorizados if p[0] == chave and p[1] != adaptador]:
                self._autorizados.pop(par, None)
            if self._parado_ate.get(adaptador, 0.0) > agora:
                self._esperando_a_fila[chave] = _EsperaDaMedida(uniq, adaptador, agora)
                return Recusa(uniq, adaptador, tipo, MOTIVO_PARADO)
            self._esperando_a_fila.pop(chave, None)
            ocupadas = [
                v for v in self._vagas if v.adaptador == adaptador and _chave(v.uniq) != chave
            ]
            limite = self._n_max_de(adaptador)
            if len(ocupadas) < limite:
                self._pedidos.pop(chave, None)
                self._esperando_medida.pop(chave, None)
                return self._conceder(uniq, adaptador, tipo, alem=False, agora=agora)
            vagas = self._adaptadores_com_vaga(exceto=adaptador)
            autorizado = (chave, adaptador) in self._autorizados
            sem_medida = False
            if not autorizado and not vagas and self._nao_sei_se_ha_vaga(adaptador):
                if self._nao_sei_desde is None:
                    self._nao_sei_desde = agora
                if agora - self._nao_sei_desde < TETO_DO_NAO_SEI_S:
                    self._pedidos.pop(chave, None)
                    self._esperando_medida[chave] = _EsperaDaMedida(uniq, adaptador, agora)
                    logger.debug("governador_espera_a_medida", adaptador=adaptador, uniq=uniq)
                    return Recusa(
                        uniq, adaptador, tipo, MOTIVO_SEM_MEDIDA, n_max=limite,
                        nomear=self._nomear,
                    )
                sem_medida = True
            if autorizado or not vagas:
                self._pedidos.pop(chave, None)
                self._esperando_medida.pop(chave, None)
                vaga = self._conceder(uniq, adaptador, tipo, alem=True, agora=agora)
                vaga.por_escolha_do_usuario = autorizado
                vaga.sem_medida = sem_medida
                return vaga
            self._esperando_medida.pop(chave, None)
            sem_ar = limite <= 0
            recusa = Recusa(
                uniq, adaptador, tipo, MOTIVO_SEM_AR if sem_ar else MOTIVO_CHEIO, vagas,
                n_max=limite, nomear=self._nomear,
            )
            if sem_ar:
                self._pedidos.pop(chave, None)
                antes = self._sem_ar.get(chave)
                self._sem_ar[chave] = _EsperaDaMedida(uniq, adaptador, agora)
                pergunta_nova = antes is None or antes.adaptador != adaptador
            else:
                self._sem_ar.pop(chave, None)
                anterior = self._pedidos.get(chave)
                self._pedidos[chave] = _Pedido(uniq, tipo, adaptador, vagas, agora)
                pergunta_nova = anterior is None or anterior.adaptador != adaptador
            ocupadas_n = len(ocupadas)
        if pergunta_nova:
            self._escrever(
                SEM_AR_PARA_A_PONTE if sem_ar else ADAPTADOR_CHEIO,
                f"a ponte número {ocupadas_n + 1} pediu vaga num adaptador "
                f"que comporta {limite}",
                antes={"pontes": ocupadas_n},
                depois={"vagas": list(vagas)},
                adaptador=adaptador,
                controle=uniq,
                tipo=tipo,
                frase=recusa.frase,
            )
            logger.info(
                "governador_sem_ar_para_a_ponte" if sem_ar else "governador_adaptador_cheio",
                adaptador=adaptador,
                uniq=uniq,
                vagas=list(vagas),
            )
        return recusa

    def _conceder(
        self, uniq: str, adaptador: str, tipo: str, *, alem: bool, agora: float
    ) -> Vaga:
        self._sem_ar.pop(_chave(uniq), None)
        vaga = Vaga(
            uniq=uniq,
            adaptador=adaptador,
            tipo=tipo,
            alem_do_limite=alem,
            pedida_em=agora,
            _dono=self,
        )
        pausa = self._pausas.get(_chave(uniq))
        if pausa is not None and pausa.pausada:
            vaga.longe = True
        vaga.atrasada = self._a_entrada_atrasa(uniq, agora)
        estado = self._estados.get(adaptador)
        if estado is not None and estado.cedendo and not vaga.pausada:
            vaga.cedendo = True
        self._vagas.append(vaga)
        return vaga

    def ligar_aqui(self, uniq: str) -> bool:
        chave = _chave(uniq)
        with self._trava:
            pedido = self._pedidos.pop(chave, None)
        adaptador = pedido.adaptador if pedido is not None else ""
        if not adaptador:
            try:
                adaptador = str(self._adaptador_de(uniq) or "").lower()
            except Exception:
                adaptador = ""
        if not adaptador:
            return False
        with self._trava:
            self._autorizados[(chave, adaptador)] = uniq
        self._garantir_o_fio()
        logger.info("governador_ligar_aqui", uniq=uniq, adaptador=adaptador)
        self._avisar(uniq)
        return True

    def _avisar(self, uniq: str) -> None:
        avisar = self.ao_autorizar
        if avisar is None:
            return
        try:
            avisar(uniq)
        except Exception:
            logger.debug("governador_aviso_falhou", uniq=uniq, exc_info=True)

    def conferir_as_autorizacoes(self) -> int:
        with self._trava:
            autorizados = dict(self._autorizados)
        if not autorizados:
            return 0
        sairam: list[tuple[tuple[str, str], str]] = []
        for par, uniq in autorizados.items():
            try:
                onde = str(self._adaptador_de(uniq) or "").lower()
            except Exception:
                logger.debug("governador_autorizacao_ilegivel", uniq=uniq, exc_info=True)
                continue
            if onde != par[1]:
                sairam.append((par, onde))
        with self._trava:
            for par, _onde in sairam:
                self._autorizados.pop(par, None)
        for par, onde in sairam:
            logger.info(
                "governador_ligar_aqui_caiu",
                uniq=autorizados[par],
                adaptador=par[1],
                agora_em=onde or None,
            )
        return len(sairam)


    def _subiu(self, vaga: Vaga, tipo: str | None) -> None:
        with self._trava_do_par:
            with self._trava:
                if vaga.solta or vaga.subiu_em is not None:
                    return
                if tipo:
                    vaga.tipo = _tipo(tipo)
                vaga.subiu_em = self._relogio()
                episodio = self._episodios.get(vaga.adaptador) if vaga.adaptador else None
                if episodio is not None:
                    vaga._calada = True
                    episodio.tentativas += 1
                    logger.debug(
                        "governador_tentativa", adaptador=vaga.adaptador, n=episodio.tentativas
                    )
                    return
                no_adaptador = self._pontes_no_adaptador(vaga.adaptador)
            self._escrever_a_subida(vaga, no_adaptador)

    def _pontes_no_adaptador(self, adaptador: str) -> int:
        return sum(1 for v in self._vagas if v.adaptador == adaptador and v.adaptador)

    def _escrever_a_subida(self, vaga: Vaga, no_adaptador: int) -> None:
        campos: dict[str, Any] = {}
        if vaga.alem_do_limite:
            campos["alem_do_limite"] = True
            campos["frase"] = (
                f"{no_adaptador} pontes num adaptador (limite {self._n_max_de(vaga.adaptador)})."
            )
        if not vaga.alem_do_limite:
            por_que = "há som para mandar"
        elif vaga.por_escolha_do_usuario:
            por_que = "o usuário ligou além do limite"
        elif vaga.sem_medida:
            por_que = POR_QUE_NAO_SEI_SE_HA_VAGA
        else:
            por_que = POR_QUE_NAO_HA_VAGA
        self._escrever(
            diario.PONTE_SUBIU,
            por_que,
            depois={"pontes": no_adaptador},
            adaptador=vaga.adaptador or None,
            controle=vaga.uniq,
            tipo=vaga.tipo,
            **campos,
        )

    def _soltar(self, vaga: Vaga, por_que: str) -> None:
        with self._trava_do_par:
            with self._trava:
                if vaga.solta:
                    return
                vaga.solta = True
                if vaga in self._vagas:
                    self._vagas.remove(vaga)
                subiu = vaga.subiu_em is not None
                calada = vaga._calada
                self._recalcular_o_limite(vaga.adaptador)
            if subiu and not calada:
                self._escrever(
                    diario.PONTE_DESCEU,
                    por_que,
                    adaptador=vaga.adaptador or None,
                    controle=vaga.uniq,
                    tipo=vaga.tipo,
                )
        durou = subiu and self._relogio() - (vaga.subiu_em or 0.0) >= ESPERA_DA_FILA_PARADA_S
        if vaga.derrubar or (durou and por_que == A_FONTE_SECOU):
            self._avisar(vaga.uniq)

    def _recalcular_o_limite(self, adaptador: str) -> None:
        if not adaptador:
            return
        no_adaptador = [v for v in self._vagas if v.adaptador == adaptador]
        for vaga in no_adaptador[: self._n_max_de(adaptador)]:
            if vaga.alem_do_limite:
                vaga.alem_do_limite = False
                logger.info("governador_voltou_a_caber", adaptador=adaptador, uniq=vaga.uniq)

    def _recolher(self, agora: float) -> None:
        esquecidas = [
            v
            for v in self._vagas
            if v.subiu_em is None and agora - v.pedida_em > PRAZO_PARA_SUBIR_S
        ]
        for vaga in esquecidas:
            vaga.solta = True
            self._vagas.remove(vaga)
            logger.debug("governador_vaga_esquecida", uniq=vaga.uniq)
        for adaptador in {v.adaptador for v in esquecidas}:
            self._recalcular_o_limite(adaptador)
        for chave in [
            c for c, p in self._pedidos.items() if agora - p.renovado_em > VALIDADE_DO_PEDIDO_S
        ]:
            self._pedidos.pop(chave, None)
        for chave in [
            c
            for c, e in self._esperando_medida.items()
            if agora - e.renovada_em > VALIDADE_DO_PEDIDO_S
        ]:
            self._esperando_medida.pop(chave, None)
        for chave in [
            c for c, e in self._sem_ar.items() if agora - e.renovada_em > VALIDADE_DO_PEDIDO_S
        ]:
            self._sem_ar.pop(chave, None)

    def _quem_a_medida_acorda(self, agora: float) -> list[str]:
        teto_passou = (
            self._nao_sei_desde is not None
            and agora - self._nao_sei_desde >= TETO_DO_NAO_SEI_S
        )
        prontas = [
            chave
            for chave, espera in self._esperando_medida.items()
            if teto_passou or not self._nao_sei_se_ha_vaga(espera.adaptador)
        ]
        com_ar = [c for c, e in self._sem_ar.items() if self._n_max_de(e.adaptador) > 0]
        venceu = [
            c for c, e in self._esperando_a_fila.items()
            if self._parado_ate.get(e.adaptador, 0.0) <= agora
        ]
        return [self._esperando_medida.pop(chave).uniq for chave in prontas] + [
            self._sem_ar.pop(chave).uniq for chave in com_ar
        ] + [self._esperando_a_fila.pop(chave).uniq for chave in venceu]

    def tique(self) -> None:
        crua: dict[str, Any] | None = None
        if self._medidor is not None:
            try:
                crua = dict(self._medidor.amostrar())
            except Exception:
                logger.debug("governador_medidor_falhou", exc_info=True)
        no_radio = self._ler_quem_e_controle() if crua is not None else None
        agora = self._relogio()
        bordas: list[tuple[str, dict[str, Any]]] = []
        paradas: list[tuple[str, list[Vaga], float]] = []
        andaram: list[str] = []
        with self._trava:
            amostra = None if crua is None else self._guardar_a_amostra(crua, no_radio)
            self._recolher(agora)
            acordar = self._quem_a_medida_acorda(agora)
            self._o_sinal_protege_o_botao(agora, bordas)
            self._a_entrada_protege_o_botao(agora, bordas)
            por_adaptador: dict[str, list[Vaga]] = {}
            for vaga in self._vagas:
                if vaga.adaptador and vaga.subiu_em is not None:
                    por_adaptador.setdefault(vaga.adaptador, []).append(vaga)
            for endereco in [e for e in self._estados if e not in por_adaptador]:
                self._estados.pop(endereco, None)
            for endereco, vagas in por_adaptador.items():
                estado = self._estados.setdefault(endereco, _Estado())
                ar = (amostra or {}).get(endereco)
                if self._medir(estado, vagas, ar, endereco, agora, bordas) and (
                    endereco in self._episodios
                ):
                    andaram.append(endereco)
                if estado.cedendo and estado.cedendo_medido_s > TETO_DE_CEDER_S:
                    paradas.append((endereco, list(vagas), estado.cedendo_medido_s))
            if amostra is not None:
                self._medir_o_teto(amostra, por_adaptador, agora)
            cedendo = {e for e, s in self._estados.items() if s.cedendo}
            for vaga in self._vagas:
                if vaga.adaptador not in cedendo:
                    if vaga._cedendo_pela_fila:
                        vaga.cedendo = False
                    vaga.no_degrau = False
        for o_que, dados in bordas:
            self._escrever(o_que, **dados)
        for uniq in acordar:
            self._avisar(uniq)
        for endereco in andaram:
            self._a_fila_andou(endereco)
        for endereco, vagas, cedendo_s in paradas:
            self._fila_parada(endereco, vagas, cedendo_s, pelo="governador")
        if agora - self._autorizacoes_vistas_em >= INTERVALO_DAS_AUTORIZACOES_S:
            self._autorizacoes_vistas_em = agora
            self.conferir_as_autorizacoes()

    def _ler_quem_e_controle(self) -> frozenset[str] | None:
        ler = self._controles_no_radio
        if ler is None:
            return None
        try:
            return frozenset(c for c in (_chave(str(u or "")) for u in ler()) if c)
        except Exception:
            logger.debug("governador_controles_no_radio_ilegiveis", exc_info=True)
            return self._no_radio

    def _guardar_a_amostra(
        self, crua: dict[str, Any], no_radio: frozenset[str] | None
    ) -> dict[str, Any]:
        self._no_radio = no_radio
        lista_lida = not any(
            str(getattr(a, "motivo", "") or "") == SEM_BLUETOOTH for a in crua.values()
        )
        amostra = {e: a for e, a in crua.items() if e}
        self._amostra = amostra
        self._amostrada_em = self._relogio()
        self._lista_lida = lista_lida
        if lista_lida and not any(
            str(getattr(a, "motivo", "") or "") == IOCTL_FALHOU for a in amostra.values()
        ):
            self._nao_sei_desde = None
        return amostra

    def _o_sinal_protege_o_botao(
        self, agora: float, bordas: list[tuple[str, dict[str, Any]]]
    ) -> None:
        no_ar = [v for v in self._vagas if v.subiu_em is not None]
        por_controle: dict[str, list[Vaga]] = {}
        for vaga in no_ar:
            por_controle.setdefault(_chave(vaga.uniq), []).append(vaga)
        for chave in [c for c in self._pausas if c not in por_controle]:
            del self._pausas[chave]
        if not por_controle:
            return
        if self._amostra is not None:
            self.leitor_do_sinal.talvez_ler(self._amostra)
        numero, sinais = self.leitor_do_sinal.leitura()
        for chave, vagas in por_controle.items():
            pausa = self._pausas.setdefault(chave, PausaPeloSinal())
            antes = pausa.pausada
            depois = pausa.ver(sinais.get(chave), agora, numero)
            for vaga in vagas:
                vaga.longe = depois
                if depois:
                    vaga.cedendo = False
            if depois == antes:
                continue
            sinal = sinais.get(chave)
            bordas.append((
                PAUSADA_PELO_SINAL if depois else VOLTOU_DO_SINAL,
                {
                    "por_que": (
                        "o sinal do enlace está abaixo do que atrasa o botão"
                        if depois else "o sinal do enlace voltou"
                    ),
                    "depois": {"sinal_dbm": sinal},
                    "adaptador": vagas[0].adaptador or None,
                    "controle": vagas[0].uniq,
                    "tipos": sorted({v.tipo for v in vagas}),
                },
            ))

    def _a_entrada_atrasa(self, uniq: str, agora: float) -> bool:
        ultimo = self._ultimo_atraso(uniq)
        return ultimo is not None and agora - ultimo < ENTRADA_EM_DIA_SOLTA_A_PAUSA_S

    def _a_entrada_protege_o_botao(
        self, agora: float, bordas: list[tuple[str, dict[str, Any]]]
    ) -> None:
        por_controle: dict[str, list[Vaga]] = {}
        for vaga in self._vagas:
            if vaga.subiu_em is not None:
                por_controle.setdefault(_chave(vaga.uniq), []).append(vaga)
        self._atrasados &= set(por_controle)
        for chave, vagas in por_controle.items():
            atrasa = self._a_entrada_atrasa(vagas[0].uniq, agora)
            for vaga in vagas:
                vaga.atrasada = atrasa
                if atrasa:
                    vaga.cedendo = False
            if atrasa == (chave in self._atrasados):
                continue
            (self._atrasados.add if atrasa else self._atrasados.discard)(chave)
            bordas.append((
                PAUSADA_PELA_ENTRADA if atrasa else VOLTOU_DA_ENTRADA,
                {
                    "por_que": (
                        "os botões do controle chegam atrasados"
                        if atrasa else "os botões do controle chegam em dia"
                    ),
                    "adaptador": vagas[0].adaptador or None,
                    "controle": vagas[0].uniq,
                    "tipos": sorted({v.tipo for v in vagas}),
                },
            ))

    def _medir(
        self,
        estado: _Estado,
        vagas: list[Vaga],
        ar: Any,
        endereco: str,
        agora: float,
        bordas: list[tuple[str, dict[str, Any]]],
    ) -> bool:
        estado.janela_nova = False
        if ar is None or ar is estado.ultimo_ar:
            if ar is None:
                for vaga in vagas:
                    vaga._vistas = vaga.escritas
                    vaga.hz = None
                estado.deficit_medido = False
            return False
        estado.ultimo_ar = ar
        escritas = 0
        com_escrita: list[Vaga] = []
        janela = float(getattr(ar, "janela_s", 0.0) or 0.0)
        for vaga in vagas:
            desta = vaga.escritas - vaga._vistas
            vaga._vistas = vaga.escritas
            escritas += desta
            if desta > 0:
                com_escrita.append(vaga)
            if janela > 0:
                taxa = desta / janela
                vaga.hz = (
                    taxa if vaga.hz is None
                    else vaga.hz + PESO_DA_JANELA_NA_MEDIA * (taxa - vaga.hz)
                )
        da_sonda = estado.cedendo and estado.inteiro
        estado.escreveram, estado.janela_nova = 0 if da_sonda else len(com_escrita), True
        saida = getattr(ar, "saida_por_s", None)
        if saida is None or janela <= 0:
            estado.deficit_medido = False
            return False
        estado.deficit_medido = True
        estado.fila = max(0.0, estado.fila + escritas - float(saida) * janela)
        media = escritas / len(com_escrita) if com_escrita else 0.0
        if com_escrita and not da_sonda:
            estado.por_ponte = (
                media
                if estado.por_ponte is None
                else estado.por_ponte + PESO_DA_JANELA_NA_MEDIA * (media - estado.por_ponte)
            )
        janela_medida = _JanelaMedida(
            com_escrita=com_escrita,
            no_ar=float(saida) * janela,
            janela_s=janela,
            por_ponte_na_janela=media,
            escritas=escritas,
        )
        self._as_bordas(estado, vagas, janela_medida, endereco, agora, bordas)
        return (
            escritas >= LIMIAR_DO_DEFICIT
            and estado.fila <= FOLGA_PARA_VOLTAR
            and not estado.cedendo
        )

    @staticmethod
    def _limiar(estado: _Estado, janela: _JanelaMedida) -> float:
        por_ponte = estado.por_ponte or 0.0
        if janela.no_ar < FRACAO_DO_ENGASGO * por_ponte or por_ponte <= 0:
            return float(LIMIAR_DO_DEFICIT)
        return max(float(LIMIAR_DO_DEFICIT), JANELAS_DO_LIMIAR * por_ponte)

    def _a_vez(self, estado: _Estado, vagas: list[Vaga], janela: _JanelaMedida) -> None:
        com_escrita = janela.com_escrita
        na_vez = [
            v for v in vagas
            if not v.pausada and (v._cedendo_pela_fila or any(v is e for e in com_escrita))
        ]
        por_ponte = max(estado.por_ponte or 0.0, janela.por_ponte_na_janela)
        cabem = int(janela.no_ar / por_ponte) if por_ponte > 0 else 0
        if (
            cabem <= 0
            and por_ponte > 0
            and not estado.inteiro
            and janela.no_ar >= FRACAO_DO_ENGASGO * por_ponte
            and estado.fila
            <= FILA_DO_ENGASGO_EM_LIMIARES * JANELAS_DO_LIMIAR * por_ponte
        ):
            cabem = 1
        if cabem <= 0 or not na_vez:
            estado.inteiro = True
            for vaga in vagas:
                vaga.cedendo = not vaga.pausada
                vaga.no_degrau = False
            return
        estado.inteiro = False
        ceder = min(len(na_vez), max(0, len(na_vez) - cabem))
        inicio = estado.vez % len(na_vez)
        cedem = [na_vez[(inicio + i) % len(na_vez)] for i in range(ceder)]
        estado.vez = inicio + ceder
        no_degrau = self._o_degrau_antes_do_corte(cedem, len(vagas))
        for vaga in vagas:
            vaga.no_degrau = any(vaga is d for d in no_degrau)
            vaga.cedendo = any(vaga is c for c in cedem) and not vaga.no_degrau

    @staticmethod
    def _o_degrau_antes_do_corte(cedem: list[Vaga], controles: int) -> list[Vaga]:
        if not cedem:
            return []
        fila = [
            PonteNaFila(uniq=v.uniq, modo=MODO_NA_ORDEM_DE_CEDER.get(v.tipo, v.tipo), vaga=i)
            for i, v in enumerate(cedem)
        ]
        primeiro: dict[str, str] = {}
        for passo in ordem_de_ceder(fila, controles=controles, piso_hz=math.inf):
            primeiro.setdefault(passo.uniq, passo.acao)
        return [v for v in cedem if primeiro.get(v.uniq) == ACAO_CEDER_A_TAXA]

    @staticmethod
    def _sondar(estado: _Estado, vagas: list[Vaga], janela: _JanelaMedida) -> None:
        if estado.sem_escrita is None:
            estado.sem_escrita = janela.no_ar
            for vaga in vagas:
                vaga.sonda = ESCRITAS_DA_SONDA
            return
        if not janela.escritas and not estado.sondadas:
            estado.sem_escrita = janela.no_ar
            return
        estado.sondadas += janela.escritas
        estado.no_ar_da_sonda += max(0.0, janela.no_ar - estado.sem_escrita)
        if estado.sondadas < ESCRITAS_DA_SONDA:
            return
        for vaga in vagas:
            vaga.sonda = 0
        if estado.no_ar_da_sonda >= estado.sondadas:
            estado.fila = 0.0
            estado.a_sonda_saiu = True
        else:
            estado.cedendo_medido_s += 2 * janela.janela_s
        estado.recolher_a_sonda()

    def _as_bordas(
        self,
        estado: _Estado,
        vagas: list[Vaga],
        janela: _JanelaMedida,
        endereco: str,
        agora: float,
        bordas: list[tuple[str, dict[str, Any]]],
    ) -> None:
        if estado.cedendo and estado.fila > FOLGA_PARA_VOLTAR:
            por_ponte = estado.por_ponte or 0.0
            if estado.inteiro:
                self._sondar(estado, vagas, janela)
            elif por_ponte > 0 and janela.no_ar >= por_ponte:
                estado.cedendo_medido_s = 0.0
        if estado.cedendo and estado.fila > FOLGA_PARA_VOLTAR:
            self._a_vez(estado, vagas, janela)
        if not estado.cedendo and estado.fila > self._limiar(estado, janela):
            self._a_vez(estado, vagas, janela)
            if not any(vaga._cedendo_pela_fila or vaga.no_degrau for vaga in vagas):
                return
            estado.cedendo = True
            estado.cedendo_desde = agora
            estado.cedendo_medido_s = 0.0
            estado.recolher_a_sonda()
            diario_das_bordas = self._bordas_no_diario.setdefault(endereco, _BordasNoDiario())
            estado.episodio_escrito = endereco not in self._episodios and (
                diario_das_bordas.escrita_em is None
                or agora - diario_das_bordas.escrita_em >= INTERVALO_DAS_BORDAS_NO_DIARIO_S
            )
            if not estado.episodio_escrito:
                diario_das_bordas.calados += 1
                logger.debug("governador_cedeu", adaptador=endereco, fila=round(estado.fila))
                return
            calados, diario_das_bordas.calados = diario_das_bordas.calados, 0
            diario_das_bordas.escrita_em = agora
            logger.info(
                "governador_cedeu", adaptador=endereco, fila=round(estado.fila), calados=calados
            )
            bordas.append(
                (
                    CEDEU_NA_FONTE,
                    {
                        "por_que": "o adaptador não escoou o que as pontes escreveram",
                        "antes": {"fila": round(estado.fila), "episodios_calados": calados},
                        "adaptador": endereco,
                        "controles": sorted(v.uniq for v in vagas),
                    },
                )
            )
        elif estado.cedendo and estado.fila <= FOLGA_PARA_VOLTAR:
            estado.cedendo = False
            estado.inteiro = False
            segundos = agora - (estado.cedendo_desde or agora)
            por_que = "o adaptador escoou a fila"
            if estado.a_sonda_saiu:
                por_que = "o adaptador pôs no ar as escritas de prova: a fila já estava vazia"
            estado.a_sonda_saiu = False
            estado.recolher_a_sonda()
            estado.cedendo_desde = None
            estado.cedendo_medido_s = 0.0
            for vaga in vagas:
                vaga.cedendo = False
                vaga.no_degrau = False
            if not estado.episodio_escrito:
                logger.debug("governador_voltou", adaptador=endereco, segundos=round(segundos, 2))
                return
            estado.episodio_escrito = False
            logger.info(
                "governador_voltou",
                adaptador=endereco,
                segundos=round(segundos, 2),
                por_que=por_que,
            )
            bordas.append(
                (
                    VOLTOU_A_ESCREVER,
                    {
                        "por_que": por_que,
                        "depois": {"cedeu_s": round(segundos, 3)},
                        "adaptador": endereco,
                    },
                )
            )

    def _fila_parada(
        self, adaptador: str, vagas: Iterable[Vaga], cedendo_s: float, *, pelo: str
    ) -> None:
        vagas = list(vagas)
        agora = self._relogio()
        escrever = not adaptador
        espera_s, tentativas = ESPERA_DA_FILA_PARADA_S, 0
        with self._trava:
            ja_parado = self._parado_ate.get(adaptador, 0.0) > agora
            if adaptador and not ja_parado:
                episodio = self._episodios.get(adaptador)
                if episodio is None:
                    episodio = _EpisodioDaFila(espera_s=ESPERA_DA_FILA_PARADA_S, desde=agora)
                    self._episodios[adaptador] = episodio
                    escrever = True
                else:
                    anterior = episodio.espera_s
                    episodio.espera_s = min(anterior * 2, TETO_DA_ESPERA_DA_FILA_S)
                    escrever = episodio.espera_s != anterior
                self._parado_ate[adaptador] = agora + episodio.espera_s
                espera_s, tentativas = episodio.espera_s, episodio.tentativas
            estado = self._estados.get(adaptador)
            if estado is not None:
                estado.cedendo = False
                estado.inteiro = False
                estado.cedendo_desde = None
                estado.cedendo_medido_s = 0.0
                estado.fila = 0.0
                estado.recolher_a_sonda()
            for vaga in vagas:
                vaga.derrubar = True
                vaga.cedendo = False
                vaga.no_degrau = False
        logger.warning(
            "governador_fila_parada",
            adaptador=adaptador,
            pelo=pelo,
            cedendo_s=round(cedendo_s, 3),
            espera_s=espera_s,
        )
        if not escrever:
            return
        onde = adaptador or "deste controle"
        if pelo == "kernel":
            por_que, familia = f"o bluetoothd não drena o adaptador {onde}", "2B"
        else:
            por_que = f"o adaptador {onde} não pôs no ar o que as pontes escreveram"
            familia = "2"
        depois: dict[str, Any] = {"cedeu_s": round(cedendo_s, 3), "pelo": pelo}
        if adaptador:
            depois["espera_s"] = espera_s
            depois["tentativas"] = tentativas
        self._escrever(
            FILA_PARADA,
            por_que,
            depois=depois,
            adaptador=adaptador or None,
            controles=sorted(v.uniq for v in vagas),
            familia=familia,
            frase=FRASE_DA_FILA_PARADA,
        )

    def _a_fila_andou(self, adaptador: str) -> None:
        if not adaptador:
            return
        agora = self._relogio()
        with self._trava_do_par:
            with self._trava:
                episodio = self._episodios.pop(adaptador, None)
                if episodio is None:
                    return
                caladas = [
                    v
                    for v in self._vagas
                    if v.adaptador == adaptador and v._calada and v.subiu_em is not None
                ]
                for vaga in caladas:
                    vaga._calada = False
                no_adaptador = self._pontes_no_adaptador(adaptador)
            parada_s = round(agora - episodio.desde, 3)
            logger.info(
                "governador_fila_andou",
                adaptador=adaptador,
                tentativas=episodio.tentativas,
                parada_s=parada_s,
            )
            self._escrever(
                FILA_ANDOU,
                "o adaptador voltou a pôr no ar o que as pontes escrevem",
                antes={"espera_s": episodio.espera_s},
                depois={"tentativas": episodio.tentativas, "parada_s": parada_s},
                adaptador=adaptador,
            )
            for vaga in caladas:
                self._escrever_a_subida(vaga, no_adaptador)


    def publicar(self) -> dict[str, Any]:
        agora = self._relogio()
        with self._trava:
            self._recolher(agora)
            enderecos = (
                {v.adaptador for v in self._vagas if v.adaptador}
                | {p.adaptador for p in self._pedidos.values()}
                | {e.adaptador for e in self._sem_ar.values()}
                | {e for e, ate in self._parado_ate.items() if ate > agora}
            )
            saida: dict[str, Any] = {}
            for endereco in sorted(enderecos):
                estado = self._estados.get(endereco)
                medida = self._medida_de(endereco)
                saida[endereco] = {
                    "n_max": self._n_max_de(endereco),
                    "medida": None if medida is None else medida.publicar(),
                    "pontes": [
                        {
                            "uniq": v.uniq,
                            "tipo": v.tipo,
                            "alem_do_limite": v.alem_do_limite,
                            "pausada_pelo_sinal": v.longe,
                            "cedendo": v.pausada or v._cedendo_pela_fila,
                            "hz": None if v.hz is None else round(v.hz, 1),
                        }
                        for v in self._vagas
                        if v.adaptador == endereco and v.subiu_em is not None
                    ],
                    "cedendo": bool(estado and estado.cedendo),
                    "fila": (
                        round(estado.fila)
                        if estado is not None and estado.deficit_medido
                        else None
                    ),
                    "parado": self._parado_ate.get(endereco, 0.0) > agora,
                    "pedidos": [
                        {"uniq": p.uniq, "tipo": p.tipo, "vagas": list(p.vagas)}
                        for p in self._pedidos.values()
                        if p.adaptador == endereco
                    ],
                    "sem_ar": [e.uniq for e in self._sem_ar.values() if e.adaptador == endereco],
                }
            return saida

    def _escrever(self, o_que: str, por_que: str = "", **campos: Any) -> None:
        try:
            self._registrar(QUEM, o_que, por_que, **campos)
        except Exception:
            logger.debug("governador_diario_falhou", o_que=o_que, exc_info=True)


__all__ = [
    "ADAPTADOR_CHEIO",
    "CEDEU_NA_FONTE",
    "ESCRITAS_QUE_PROVAM_QUE_A_FILA_ANDA",
    "ESPERA_DA_FILA_PARADA_S",
    "FILA_ANDOU",
    "FILA_DO_ENGASGO_EM_LIMIARES",
    "FILA_PARADA",
    "FOLGA_PARA_VOLTAR",
    "FRACAO_DO_ENGASGO",
    "FRASE_DA_FILA_PARADA",
    "INTERVALO_DAS_AUTORIZACOES_S",
    "INTERVALO_DAS_BORDAS_NO_DIARIO_S",
    "JANELAS_DO_LIMIAR",
    "LIMIAR_DO_DEFICIT",
    "MOTIVO_CHEIO",
    "MOTIVO_DO_REINICIO",
    "MOTIVO_PARADO",
    "MOTIVO_SEM_AR",
    "MOTIVO_SEM_MEDIDA",
    "PAUSADA_PELA_ENTRADA",
    "PAUSADA_PELO_SINAL",
    "PERIODO_S",
    "POR_QUE_NAO_HA_VAGA",
    "POR_QUE_NAO_SEI_SE_HA_VAGA",
    "PRAZO_PARA_SUBIR_S",
    "QUEM",
    "SEM_AR_PARA_A_PONTE",
    "TETO_DA_ESPERA_DA_FILA_S",
    "TETO_DO_NAO_SEI_S",
    "TIPO_SOM",
    "TIPO_VIBRACAO",
    "VALIDADE_DO_PEDIDO_S",
    "VOLTOU_A_ESCREVER",
    "VOLTOU_DA_ENTRADA",
    "VOLTOU_DO_SINAL",
    "GovernadorDoRadio",
    "Recusa",
    "Vaga",
    "nome_da_porta",
]
