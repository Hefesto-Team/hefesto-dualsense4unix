from __future__ import annotations

import asyncio
import contextlib
import functools
import sys
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.relogio_da_conexao import HAPTICA, RELOGIO
from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO
from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao
from hefesto_dualsense4unix.daemon.subsystems.base import numero_do_assento_na_mesa
from hefesto_dualsense4unix.daemon.subsystems.diario_do_corpo import (
    RECUSA_FORCA_ZERO,
    RECUSA_JOGO_NO_ENDPOINT,
    RECUSA_RADIO_CEDE,
    RECUSA_SEM_APARELHO,
    RECUSA_SEM_ENDPOINT,
    RECUSA_SEM_TOCADOR,
    TOCOU,
    DesfechoDoCorpo,
)
from hefesto_dualsense4unix.profiles import formas_de_haptica
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.context import DaemonContext
    from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig

logger = get_logger(__name__)


def _mesmo_controle(a: object, b: object) -> bool:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    if not a or not b:
        return False
    return (norm_mac(str(a)) or str(a).lower()) == (norm_mac(str(b)) or str(b).lower())


RECONCILIA_S = 60.0

CONFIRMA_A_SAIDA_S = 5.0

ESPERA_DA_VOLTA_S = 2.0

_O_QUE_A_VOLTA_OUVE: tuple[str, ...] = ("sinks", "sink-inputs", "server")

_O_QUE_ACORDA_A_VOLTA: tuple[str, ...] = ("sinks", "server")

RECUSA_DA_PONTE_S = 60.0
ESPERA_DO_NUMERO_S = 3.0
OLHAR_O_NUMERO_S = 0.25
RECUO_DA_PONTE_OCIOSA_S = 2.0
SILENCIO_ANTES_DO_NOME_S = 30.0

SO_EFEITOS_DE_FABRICA = True

RECUO_DO_OUVIDO_SEM_FONTE_S = 5.0

OLHAR_S = 5.0

PASSAGEM_DOS_BYTES_PARA_O_SOM_S = 0.3

PAR_DO_TESTE_DA_HAPTICA: tuple[int, int] = (127, 127)

ENERGIA_DO_TESTE = 1.0
DURACAO_DO_TOQUE_DO_TESTE_MS = 40
HZ_DO_GRAVE_DO_TESTE = 80
MS_DO_GRAVE_DO_TESTE = 50
MS_ENTRE_VOLTAS_DO_TESTE = 60
FRASE_SEM_EFEITO_NO_TESTE = (
    "O efeito háptico deste controle está em "
    f"«{formas_de_haptica.ROTULOS[formas_de_haptica.SEM_EFEITO]}»: "
    f"{formas_de_haptica.DICAS[formas_de_haptica.SEM_EFEITO].lower()}.")


@functools.lru_cache(maxsize=1)
def _amostras_do_teste(forma: str) -> Any:
    from array import array

    if forma == formas_de_haptica.SOM_NO_CORPO:
        return _grave_do_teste()
    volta = formas_de_haptica.amostras(forma, ENERGIA_DO_TESTE, DURACAO_DO_TOQUE_DO_TESTE_MS)
    volta.extend(array("f", bytes(4 * (formas_de_haptica.TAXA * MS_ENTRE_VOLTAS_DO_TESTE // 1000))))
    return volta


@functools.lru_cache(maxsize=1)
def _grave_do_teste() -> Any:
    import math
    from array import array
    teto = formas_de_haptica.teto_do_susto()
    n = formas_de_haptica.TAXA * MS_DO_GRAVE_DO_TESTE // 1000
    passo = 2.0 * math.pi * HZ_DO_GRAVE_DO_TESTE / formas_de_haptica.TAXA
    return array("f", [teto * math.sin(passo * i) for i in range(n)])

_UNIQ_HEX = 12

TRANSPORTE_CABO = "usb"


@dataclass(frozen=True)
class ControleNaLista:
    uniq: str
    caminho: str
    transporte: str


class GerenciadorDeNosDeSom:
    def __init__(
        self,
        *,
        fabrica: Any = None,
        fonte_por_controle: Any = None,
        ponte_do_radio_por_controle: Any = None,
        runner: Any = None,
        so_efeitos_por_controle: Any = None,
        em_uso_por_controle: Callable[[str], bool] | None = None,
    ) -> None:
        self._runner = runner
        self._em_uso_por_controle = em_uso_por_controle
        self._fabrica = fabrica
        self._fonte_por_controle = fonte_por_controle
        self._so_efeitos_por_controle = so_efeitos_por_controle
        self._ponte_do_radio_por_controle = ponte_do_radio_por_controle
        self._nos: dict[str, Any] = {}
        self._transportes: dict[str, str] = {}
        self._renascer: set[str] = set()
        self._sem_numero_ate: dict[str, float] = {}
        self._rotulo_dito: dict[str, tuple[str, str]] = {}
        self._acordar = threading.Event()
        self._trava = threading.RLock()

    @property
    def nos(self) -> dict[str, Any]:
        with self._trava:
            return dict(self._nos)

    def fechar(self) -> None:
        with self._trava:
            self._acordar.set()

    def abrir(self) -> None:
        with self._trava:
            self._acordar.clear()

    def pedir_o_no_novo(self, nome: str) -> str | None:
        with self._trava:
            uniq = next(
                (u for u, no in self._nos.items() if str(getattr(no, "nome", "") or "") == nome),
                None,
            )
            if uniq is not None:
                self._renascer.add(uniq)
        return uniq

    def _guardar(self, uniq: str, no: Any) -> bool:
        with self._trava:
            if not self._acordar.is_set():
                self._nos[uniq] = no
                return True
        with contextlib.suppress(Exception):
            no.parar()
        logger.info("som_no_tardio_derrubado", uniq=uniq)
        return False

    def _construir(
        self,
        uniq: str,
        transporte: str,
        mesa: tuple[str, ...],
        *,
        descricao: str | None = None,
    ) -> Any:
        if self._fabrica is not None:
            return self._fabrica(uniq)
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            SinkVirtualPipeWire,
            descricao_do_alto_falante,
        )

        return SinkVirtualPipeWire(
            uniq=uniq,
            descricao=(
                descricao_do_alto_falante(uniq) if descricao is None else descricao
            ),
            rota=self._rota_de_agora(uniq, transporte, mesa),
        )

    def _rota_de_agora(self, uniq: str, transporte: str, mesa: tuple[str, ...]) -> Any:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import rota_do_no

        return rota_do_no(
            uniq,
            transporte,
            mesa,
            fonte=self._fonte_do_no(uniq),
            ponte_do_radio=self._ponte_do_radio(uniq),
            so_efeitos=self._so_efeitos_do_no(uniq),
        )

    def _so_efeitos_do_no(self, uniq: str) -> bool:
        if self._so_efeitos_por_controle is None:
            return False
        try:
            return bool(self._so_efeitos_por_controle(uniq))
        except Exception:  # pragma: no cover
            logger.debug("som_so_efeitos_ilegivel", uniq=uniq, exc_info=True)
            return True


    def _reafinar(
        self,
        uniq: str,
        no: Any,
        transporte: str,
        mesa: tuple[str, ...],
        modulos: Any = None,
        *,
        fora_da_lista: bool = False,
    ) -> None:
        religar = getattr(no, "religar", None)
        if self._fabrica is not None or not callable(religar):
            return
        try:
            rota = (
                self._rota_do_ausente(uniq, transporte)
                if fora_da_lista
                else self._rota_de_agora(uniq, transporte, mesa)
            )
        except Exception:
            logger.debug("som_rota_de_agora_ilegivel", uniq=uniq, exc_info=True)
            return
        if not self._vale_religar(uniq, rota, fora_da_lista=fora_da_lista):
            return
        try:
            religar(rota, modulos)
        except Exception:
            logger.debug("som_religacao_falhou", uniq=uniq, exc_info=True)

    def _rota_do_ausente(self, uniq: str, transporte: str) -> Any:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import rota_do_no

        return rota_do_no(
            uniq,
            transporte,
            fonte=self._fonte_do_no(uniq),
            ponte_do_radio=lambda: False,
            runner=lambda _argv: "",
        )

    def _vale_religar(self, uniq: str, rota: Any, *, fora_da_lista: bool = False) -> bool:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        if rota is None:
            return False
        if not getattr(rota, "tem_rota", False):
            return fora_da_lista
        alvo = str(getattr(rota, "sink", "") or "")
        if alvo and alvo == nome_do_sink(uniq):
            logger.debug("som_rota_para_si_mesma", uniq=uniq, sink=alvo)
            return False
        return True


    def vai_republicar(self, uniq: str) -> bool:
        no = self._nos.get(uniq)
        if no is None:
            return False
        with self._trava:
            renascer = uniq in self._renascer
        return renascer or (
            bool(self._rotulo_novo(uniq, no)) and not self._o_aparelho_esta_em_uso(uniq)
        )

    def o_nome_espera(self, uniq: str) -> bool:
        return bool(self._rotulo_novo(uniq, self._nos.get(uniq)))

    def _rotulo_novo(self, uniq: str, no: Any) -> str:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            descricao_do_alto_falante,
        )
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            rotulo_envelheceu,
        )

        no_ar = getattr(no, "descricao", None)
        if not isinstance(no_ar, str) or not no_ar:
            return ""
        try:
            de_agora = descricao_do_alto_falante(uniq)
        except Exception:
            logger.debug("som_rotulo_de_agora_ilegivel", uniq=uniq, exc_info=True)
            return ""
        return de_agora if rotulo_envelheceu(no_ar, de_agora) else ""

    def _o_rotulo_envelheceu(self, uniq: str, no: Any) -> bool:
        de_agora = self._rotulo_novo(uniq, no)
        if not de_agora:
            self._rotulo_dito.pop(uniq, None)
            return False
        no_ar = str(no.descricao)
        if self._esta_tocando(no) or self._o_aparelho_esta_em_uso(uniq):
            if self._rotulo_dito.get(uniq) != (no_ar, de_agora):
                self._rotulo_dito[uniq] = (no_ar, de_agora)
                logger.info(
                    "som_rotulo_velho_espera_o_silencio",
                    uniq=uniq,
                    no_ar=no_ar,
                    de_agora=de_agora,
                )
            return False
        logger.info(
            "som_rotulo_envelheceu", uniq=uniq, no_ar=no_ar, de_agora=de_agora
        )
        return True

    def _espera_o_numero(self, uniq: str) -> bool:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import o_assento_ainda_vem

        if self._fabrica is not None or not o_assento_ainda_vem(uniq):
            self._sem_numero_ate.pop(uniq, None)
            return False
        agora = time.monotonic()
        return agora < self._sem_numero_ate.setdefault(uniq, agora + ESPERA_DO_NUMERO_S)

    def _o_aparelho_esta_em_uso(self, uniq: str) -> bool:
        if self._em_uso_por_controle is None:
            return False
        try:
            return bool(self._em_uso_por_controle(uniq))
        except Exception:
            logger.debug("som_uso_do_aparelho_ilegivel", uniq=uniq, exc_info=True)
            return True

    def _esta_tocando(self, no: Any) -> bool:
        estado = getattr(no, "estado", None)
        if not callable(estado):
            return False
        try:
            atual = estado()
        except Exception:  # pragma: no cover
            return True
        if atual is None:
            return True
        return str(atual).strip().upper() == "RUNNING"

    def _ponte_do_radio(self, uniq: str) -> Any:
        if self._ponte_do_radio_por_controle is None:
            return None
        try:
            return self._ponte_do_radio_por_controle(uniq)
        except Exception:  # pragma: no cover
            logger.debug("som_ponte_do_radio_ilegivel", uniq=uniq, exc_info=True)
            return None

    def _fonte_do_no(self, uniq: str) -> str:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import FONTE_PADRAO

        if self._fonte_por_controle is None:
            return FONTE_PADRAO
        try:
            return self._fonte_por_controle(uniq) or FONTE_PADRAO
        except Exception:  # pragma: no cover
            logger.debug("som_fonte_ilegivel", uniq=uniq, exc_info=True)
            return FONTE_PADRAO

    def reconciliar(self, controles: list[Any] | None = None) -> None:
        vistos: dict[str, str] = {}
        for item in controles or []:
            uniq = item if isinstance(item, str) else str(getattr(item, "uniq", ""))
            if not uniq or uniq in vistos:
                continue
            transporte = (
                "" if isinstance(item, str) else str(getattr(item, "transporte", ""))
            )
            vistos[uniq] = transporte
        alvos = list(vistos)
        mesa = tuple(alvos)
        if self._acordar.is_set():
            return
        self._sem_numero_ate = {u: t for u, t in self._sem_numero_ate.items() if u in vistos}
        modulos = self._conferir_com_o_servidor()
        for uniq, ausente in list(self._nos.items()):
            if uniq not in alvos and not self._acordar.is_set():
                self._reafinar(
                    uniq,
                    ausente,
                    self._transportes.get(uniq, TRANSPORTE_CABO),
                    mesa,
                    modulos,
                    fora_da_lista=True,
                )
        for uniq in alvos:
            if self._acordar.is_set():
                return
            transporte = vistos[uniq] or TRANSPORTE_CABO
            self._transportes[uniq] = transporte
            vivo = self._nos.get(uniq)
            with self._trava:
                renascer = uniq in self._renascer
                self._renascer.discard(uniq)
            if vivo is not None and (renascer or self._o_rotulo_envelheceu(uniq, vivo)):
                if renascer:
                    logger.info("som_no_renasce_pelo_ouvido", uniq=uniq)
                self._republicar(uniq, transporte, mesa)
            vivo = self._nos.get(uniq)
            if vivo is not None:
                self._reafinar(uniq, vivo, transporte, mesa, modulos)
                continue
            if self._espera_o_numero(uniq):
                continue
            no = self._erguer(uniq, transporte, mesa)
            if no is not None:
                self._guardar(uniq, no)

    def _erguer(
        self,
        uniq: str,
        transporte: str,
        mesa: tuple[str, ...],
        *,
        descricao: str | None = None,
    ) -> Any:
        if self._acordar.is_set():
            return None
        no = self._construir(uniq, transporte, mesa, descricao=descricao)
        rota = getattr(no, "rota", None)
        if rota is not None and not getattr(rota, "tem_rota", True):
            logger.info(
                "som_no_sem_rota",
                uniq=uniq,
                motivo=str(getattr(rota, "motivo", "")),
            )
            return None
        try:
            subiu = bool(no.iniciar())
        except Exception as exc:
            logger.debug("som_no_falhou", uniq=uniq, err=str(exc))
            return None
        if not subiu:
            logger.info("som_no_nao_subiu", uniq=uniq)
            return None
        return no

    def _republicar(self, uniq: str, transporte: str, mesa: tuple[str, ...]) -> bool:
        velho = self._nos.get(uniq)
        if velho is None:
            return False
        no_ar = getattr(velho, "descricao", None)
        try:
            novo = self._construir(uniq, transporte, mesa)
        except Exception:
            logger.debug("som_rotulo_novo_ilegivel", uniq=uniq, exc_info=True)
            return False
        rota = getattr(novo, "rota", None)
        if rota is not None and not getattr(rota, "tem_rota", True):
            logger.info(
                "som_rotulo_velho_espera_a_rota",
                uniq=uniq,
                motivo=str(getattr(rota, "motivo", "")),
            )
            return False
        self._derrubar(uniq)
        try:
            subiu = bool(novo.iniciar())
        except Exception as exc:
            logger.debug("som_no_falhou", uniq=uniq, err=str(exc))
            subiu = False
        if subiu:
            return self._guardar(uniq, novo)
        logger.warning("som_rotulo_velho_nao_renasceu", uniq=uniq, no_ar=str(no_ar or ""))
        de_volta = self._erguer(
            uniq, transporte, mesa, descricao=str(no_ar) if no_ar else None
        )
        if de_volta is not None:
            if self._guardar(uniq, de_volta):
                logger.info("som_no_voltou_com_o_rotulo_velho", uniq=uniq)
        else:
            logger.warning("som_no_sumiu_ao_republicar", uniq=uniq)
        return False

    def _pergunta_ao_servidor(self) -> Any:
        if self._runner is not None:
            return self._runner
        if self._fabrica is not None:
            return None
        from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl

        return rodar_pactl

    def _conferir_com_o_servidor(self) -> Any:
        runner = self._pergunta_ao_servidor()
        if runner is None:
            return None
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            modulos_do_servidor,
            varrer_nos_orfaos,
        )

        try:
            modulos = modulos_do_servidor(runner)
        except Exception:
            logger.debug("som_modulos_ilegiveis", exc_info=True)
            return None
        if modulos is None:
            return None
        for uniq, no in list(self._nos.items()):
            no_ar = getattr(no, "no_ar", None)
            if callable(no_ar) and no_ar(modulos) is False:
                logger.warning("som_no_sumiu_por_fora", uniq=uniq)
                self._derrubar(uniq)
        vivos = [str(getattr(no, "nome", "") or "") for no in self._nos.values()]
        caidos: list[str] = []
        with contextlib.suppress(Exception):
            caidos = varrer_nos_orfaos(vivos, runner, modulos=modulos)
        return [m for m in modulos if m[0] not in caidos]

    def _derrubar(self, uniq: str) -> None:
        with self._trava:
            no = self._nos.pop(uniq, None)
        if no is None:
            return
        with contextlib.suppress(Exception):
            no.parar()
        logger.info("som_no_derrubado", uniq=uniq)

    def prazo(self) -> float | None:
        declarados = [getattr(no, "prazo", None) for no in list(self._nos.values())]
        prazos = [float(v) for d in declarados if callable(d) and (v := d()) is not None]
        agora = time.monotonic()
        esperam = [t for t in self._sem_numero_ate.values() if t > agora]
        prazos += [min(t, agora + OLHAR_O_NUMERO_S) for t in esperam]
        return min(prazos) if prazos else None

    def dormir(self, segundos: float) -> bool:
        return self._acordar.wait(segundos)

    def parar(self) -> None:
        self.fechar()
        with self._trava:
            saem = list(self._nos)
        for uniq in saem:
            self._derrubar(uniq)
        self._transportes.clear()
        runner = self._pergunta_ao_servidor()
        if runner is not None:
            from hefesto_dualsense4unix.integrations.alto_falante_bt import varrer_nos_orfaos

            with contextlib.suppress(Exception):
                restou = varrer_nos_orfaos((), runner)
                if restou:
                    logger.warning("som_nos_ficaram_no_stop", quantos=len(restou))


def _so_o_guardado() -> bool:
    atendimento = sys.modules.get("hefesto_dualsense4unix.daemon.ipc_handlers")
    marca = getattr(atendimento, "le_so_do_guardado", None)
    return marca is not None and marca.get() is True


def _uniq_de_perfil(uniq: str) -> str:
    return "".join(c for c in uniq.lower() if c in "0123456789abcdef")[:12]


def _carimbo_do_perfil(nome: str) -> Any:
    try:
        from hefesto_dualsense4unix.profiles.loader import _profile_path
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            selo_da_maquina,
        )

        return (Path(_profile_path(nome)).stat().st_mtime_ns, selo_da_maquina())
    except Exception:
        return None


def _fontes_por_controle(nome: str) -> dict[str, str]:
    try:
        from hefesto_dualsense4unix.profiles.loader import load_profile
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale

        perfil = o_que_vale(load_profile(nome))
    except Exception:
        logger.debug("som_perfil_ilegivel", perfil=nome, exc_info=True)
        return {}

    fontes: dict[str, str] = {}
    for chave, override in (getattr(perfil, "controllers", None) or {}).items():
        alto_falante = getattr(override, "speaker", None)
        fonte = getattr(alto_falante, "fonte", None)
        if fonte:
            fontes[_uniq_de_perfil(str(chave))] = str(fonte)
    return fontes


def controles_na_lista(raiz: str | None = None) -> list[ControleNaLista]:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as entrada
    from hefesto_dualsense4unix.integrations.pad_usb import e_hidraw_de_pad_nosso

    achados: list[ControleNaLista] = []
    raiz_da_classe = raiz or entrada._SYSFS_HIDRAW
    try:
        entradas = sorted(Path(raiz_da_classe).iterdir())
    except OSError:
        return achados
    for item in entradas:
        info = entrada._uevent(item)
        partes = info.get("HID_ID", "").split(":")
        if len(partes) != 3:
            continue
        try:
            bus, vendor, produto = (int(p, 16) for p in partes)
        except ValueError:
            continue
        if vendor != entrada._VENDOR_SONY or produto not in entrada._PRODUTOS_DUALSENSE:
            continue
        if e_hidraw_de_pad_nosso(item.name, raiz_class_hidraw=str(raiz_da_classe)):
            continue
        achados.append(
            ControleNaLista(
                uniq=info.get("HID_UNIQ", ""),
                caminho=f"/dev/{item.name}",
                transporte="rádio" if bus == entrada._BUS_BLUETOOTH else "cabo",
            )
        )
    return achados


def _de_pe(coisa: Any) -> bool:
    for nome in ("esta_de_pe", "caixa_de_pe", "viva", "vivo"):
        valor = getattr(coisa, nome, None)
        if valor is None:
            continue
        try:
            return bool(valor() if callable(valor) else valor)
        except Exception:
            return False
    return True


class AltoFalanteSubsystem:
    name = "alto_falante"

    _donos_da_volta: frozenset[str] | None = None
    _no_radio: frozenset[str] = frozenset()
    _o_que_a_volta_viu: frozenset[str] | None = None
    _volta_pedida: bool = False
    _pela_rede: bool = False
    _marca_da_volta: int | None = None
    _assinatura: tuple[Any, ...] | None = None
    _comeco_da_volta: float = 0.0
    _fim_da_volta: float = 0.0
    _a_confirmar: frozenset[str] = frozenset()
    _esperam_o_gadget: frozenset[str] = frozenset()
    _olhado_em: float | None = None
    _desfazer_o_aviso: Callable[[], None] | None = None
    _desfazer_o_aviso_do_perfil: Callable[[], None] | None = None
    _desfazer_o_aviso_do_ganho: Callable[[], None] | None = None
    _desfazer_o_aviso_da_porta: Callable[[], None] | None = None
    _placas_vistas: frozenset[str] | None = None
    _aparelho_de: Mapping[str, str] = MappingProxyType({})
    _endpoint_da_ponte: Mapping[str, str] = MappingProxyType({})
    _leva_da_ponte: Mapping[str, bool] = MappingProxyType({})
    _cabo: Any = None
    _ouvidos_das_placas: Mapping[str, Any] = MappingProxyType({})
    _ouvidos_do_radio: Mapping[str, Any] = MappingProxyType({})
    _tocadores: Mapping[str, Any] = MappingProxyType({})
    _estalos: Mapping[str, Any] = MappingProxyType({})
    _vaga_da_ponte: Mapping[str, Any] = MappingProxyType({})
    _rumble_vivo: Mapping[str, tuple[Any, tuple[str | None, bool, bool, bool]]] = (
        MappingProxyType({})
    )
    _clientes_do_rumble: frozenset[str] = frozenset()
    _aparelhos_com_jogo: frozenset[str] = frozenset()
    _aparelhos_com_haptica_do_jogo: frozenset[str] = frozenset()
    _escuta_dos_motores: Any = None
    _sem_registro_no_jogo: frozenset[str] = frozenset()
    _teste_da_haptica: Mapping[str, float] = MappingProxyType({})
    _forma_em_laco: Mapping[str, str] = MappingProxyType({})
    _teste_no_par: frozenset[str] = frozenset()
    _pedido_da_tela: frozenset[str] = frozenset()
    _com_haptica_de_audio: frozenset[str] = frozenset()
    _na_passagem: Mapping[str, float] = MappingProxyType({})
    _trava_do_rumble = threading.Lock()

    governador: Any = None
    _esperando_vaga: frozenset[tuple[str, str]] = frozenset()
    _sem_ponte_porque: Mapping[str, str] = MappingProxyType({})
    _caiu_vazia: frozenset[str] = frozenset()
    _nos_vistos: Mapping[str, Any] = MappingProxyType({})
    _calada_desde: Mapping[str, float] = MappingProxyType({})
    _recusas_seguidas: Mapping[str, int] = MappingProxyType({})
    _a_postos: frozenset[str] = frozenset()
    _ganho_do_radio_dito: Mapping[str, int] = MappingProxyType({})

    def __init__(
        self,
        *,
        gerenciador: Any = None,
        fonte_de_controles: Any = None,
        daemon: Any = None,
        governador: Any = None,
        rota_de_saida: Any = None,
    ) -> None:
        self._daemon: Any = daemon
        self._rota_de_saida_injetada = rota_de_saida
        self._sem_rota_antes: frozenset[str] = frozenset()
        self._saida_devolvida: dict[str, tuple[str, bool]] = {}
        self._eleitos: dict[str, frozenset[tuple[int, str]]] = {}
        self._ja_seguiam: frozenset[tuple[int, str]] = frozenset()
        self._nos_que_tocam: set[str] = set()
        self._lados_por_fonte: dict[str, dict[str, tuple[int, int, float]]] = {}
        self._trava_dos_lados = threading.Lock()
        self._governador_injetado = governador
        self._gerenciador_injetado = gerenciador
        self._gerenciador: Any = None
        self._pontes: dict[str, Any] = {}
        self._endpoints: dict[str, Any] = {}
        self._modo_da_ponte: dict[str, str] = {}
        self._ponte_recusada: dict[str, float] = {}
        self._ouvido_sem_fonte: dict[str, tuple[str, float]] = {}
        self._sem_porta: dict[str, str] = {}
        self._fontes_em_cache: tuple[dict[str, str], Any] = ({}, None)
        self._fonte_viva: dict[str, str] = {}
        self._fonte_pedida: dict[str, str] = {}
        self._pc_inteiro_no_controle: frozenset[str] = frozenset()
        self._store: Any = None
        self._passos: Any = None
        self._fonte = fonte_de_controles or controles_na_lista
        self._thread: threading.Thread | None = None
        self._relogio: Any = time.monotonic
        self._trocados_pela_tela: dict[str, float] = {}
        self._rotulo_velho_desde: dict[str, float] = {}
        self._partida: float | None = None
        self._parar = threading.Event()
        self._porta = threading.Lock()
        self._backend: Any = None
        self._numerador_anterior: Any = Ellipsis
        self._dizedor_anterior: Any = None
        self._acordar = threading.Event()
        self._ouvinte: threading.Thread | None = None
        from hefesto_dualsense4unix.integrations.alto_falante_bt import OUVIDO

        OUVIDO.escutar(self._o_sinal_mudou)


    def is_enabled(self, config: DaemonConfig) -> bool:
        del config
        return True

    def alvos(self, controles: list[Any]) -> list[Any]:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        vistos: list[Any] = []
        conhecidos: set[str] = set()
        for controle in controles:
            uniq = str(getattr(controle, "uniq", "") or "")
            if not nome_do_sink(uniq) or uniq in conhecidos:
                continue
            conhecidos.add(uniq)
            vistos.append(controle)
        return vistos

    def _controles_da_mesa(self) -> list[dict[str, Any]]:
        descrever = getattr(self._backend, "describe_controllers", None)
        if not callable(descrever):
            return []
        try:
            itens = descrever()
        except Exception:  # pragma: no cover
            logger.debug("som_mesa_ilegivel", exc_info=True)
            return []
        if not isinstance(itens, list):
            return []
        return [item for item in itens if isinstance(item, dict)]

    def numero_do_assento(self, uniq: str) -> int | None:
        return numero_do_assento_na_mesa(
            [i for i in self._controles_da_mesa() if i.get("connected")],
            uniq,
            daemon=self._daemon,
        )

    def uniqs_com_no(self) -> frozenset[str]:
        gerenciador = self._gerenciador
        if gerenciador is None:
            return frozenset()
        try:
            return frozenset(gerenciador.nos)
        except Exception:
            logger.debug("som_nos_ilegiveis", exc_info=True)
            return frozenset()

    def pontes_de_pe(self) -> dict[str, str]:
        try:
            pontes = dict(self._pontes)
            modos = dict(self._modo_da_ponte)
        except RuntimeError:
            return {}
        saida: dict[str, str] = {}
        for uniq, ponte in pontes.items():
            modo = modos.get(uniq)
            if modo not in ("som", "haptica"):
                continue
            try:
                de_pe = bool(ponte.esta_de_pe())
            except Exception:
                continue
            if de_pe:
                saida[uniq] = modo
        return saida


    def por_que_sem_ponte(self, uniq: str) -> str | None:
        return next(
            (m for u, m in self._sem_ponte_porque.items() if _mesmo_controle(u, uniq)), None)

    def _fonte_do_controle(self, uniq: str) -> str:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import FONTE_PADRAO

        pedida = self._fonte_pedida.get(_uniq_de_perfil(uniq))
        if pedida:
            return pedida
        viva = self._fonte_viva.get(_uniq_de_perfil(uniq))
        if viva:
            return viva
        fontes = self._fontes_em_cache[0] if _so_o_guardado() else self._fontes_do_perfil()
        return fontes.get(_uniq_de_perfil(uniq)) or FONTE_PADRAO

    def escolher_a_fonte(self, uniq: str, fonte: str) -> bool:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            FONTE_MIX,
            FONTE_SFX,
        )

        if fonte not in (FONTE_MIX, FONTE_SFX):
            return False
        self._fonte_viva[_uniq_de_perfil(uniq)] = fonte
        logger.info("som_fonte_escolhida", uniq=uniq, fonte=fonte)
        self._acordar_a_volta("fonte_escolhida")
        return True

    def pedir_a_fonte(self, uniq: str, fonte: str | None) -> bool:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            FONTE_MIX,
            FONTE_SFX,
        )

        chave = _uniq_de_perfil(uniq)
        if not chave or (fonte is not None and fonte not in (FONTE_MIX, FONTE_SFX)):
            return False
        if fonte is None:
            self._fonte_pedida.pop(chave, None)
        else:
            self._fonte_pedida[chave] = fonte
        logger.info("som_fonte_pedida", uniq=uniq, fonte=fonte)
        self._acordar_a_volta("fonte_pedida")
        return True

    def fonte_escolhida(self, uniq: str) -> str:
        return self._fonte_do_controle(uniq)

    def so_efeitos(self, uniq: str) -> bool:
        return SO_EFEITOS_DE_FABRICA and _uniq_de_perfil(uniq) not in self._pc_inteiro_no_controle

    def _quem_pediu_o_pc_inteiro(self, alvos: list[Any]) -> frozenset[str]:
        from hefesto_dualsense4unix.integrations import retrato_do_som
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            FONTE_MIX,
            monitor_da_saida_padrao,
            nome_do_sink,
        )

        def _pelo_retrato(argv: list[str]) -> str | None:
            resposta = retrato_do_som.responder(argv)
            return resposta if isinstance(resposta, str) else None

        monitor = monitor_da_saida_padrao(runner=_pelo_retrato)
        if monitor is None:
            return self._pc_inteiro_no_controle
        pediram: set[str] = set()
        for controle in alvos:
            uniq = str(getattr(controle, "uniq", "") or "")
            if not uniq:
                continue
            nome = nome_do_sink(uniq)
            if self._fonte_do_controle(uniq) == FONTE_MIX or (
                nome and monitor == f"{nome}.monitor"
            ):
                pediram.add(_uniq_de_perfil(uniq))
        return frozenset(pediram)

    def _fontes_do_perfil(self) -> dict[str, str]:
        from hefesto_dualsense4unix.utils.session import load_last_profile

        try:
            nome = (
                getattr(getattr(self, "_store", None), "active_profile", None)
                or load_last_profile()
            )
        except Exception:  # pragma: no cover
            nome = None
        if not nome:
            self._fontes_em_cache = ({}, None)
            return {}

        carimbo = _carimbo_do_perfil(nome)
        cacheado, chave = self._fontes_em_cache
        if chave == (nome, carimbo):
            return cacheado

        fontes = _fontes_por_controle(nome)
        self._fontes_em_cache = (fontes, (nome, carimbo))
        logger.debug("som_fontes_relidas", perfil=nome, controles=len(fontes))
        return fontes


    def _ponte_do_radio_de(self, uniq: str) -> Any:
        ponte = self._pontes.get(uniq)
        if ponte is not None:
            return ponte.esta_de_pe
        quando = self._ponte_recusada.get(uniq)
        if quando is not None:
            if time.monotonic() - quando < RECUSA_DA_PONTE_S:
                return None
            self._ponte_recusada.pop(uniq, None)
        return (lambda: True) if self._ha_como_subir_a_ponte() else None

    @staticmethod
    def _ha_como_subir_a_ponte() -> bool:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            a_ponte_do_radio_pode_subir,
            ha_gravador_de_monitor,
        )

        pode, _porque = a_ponte_do_radio_pode_subir()
        return bool(pode and ha_gravador_de_monitor())

    def a_tela_trocou(self, chaves: Iterable[str]) -> None:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import marca_do_aparelho

        ate = self._relogio() + PRAZO_DA_TROCA_PELA_TELA_S
        for chave in chaves:
            marca = marca_do_aparelho(str(chave or ""))
            if marca:
                self._trocados_pela_tela[marca] = ate
        logger.info("haptica_troca_pela_tela", controles=sorted(self._trocados_pela_tela))
        self._acordar_a_volta("troca_pela_tela")

    def _a_tela_pediu(self, endpoint: Any) -> bool:
        agora = self._relogio()
        for marca in [m for m, ate in self._trocados_pela_tela.items() if ate < agora]:
            del self._trocados_pela_tela[marca]
        return str(getattr(endpoint, "marca", "") or "") in self._trocados_pela_tela

    def _renovar_o_rotulo_da_haptica(self, endpoint: Any) -> None:
        envelheceu = getattr(endpoint, "rotulo_envelheceu", None)
        renovar = getattr(endpoint, "renovar_o_rotulo", None)
        if not callable(envelheceu) or not callable(renovar):
            return
        marca = str(getattr(endpoint, "marca", "") or "")
        try:
            if not envelheceu():
                self._rotulo_velho_desde.pop(marca, None)
                return
            if self._a_tela_pediu(endpoint):
                self._rotulo_velho_desde.pop(marca, None)
                self._renascer_os_trocados()
                return
            if self._o_assento_ainda_assenta(marca):
                return
            if self._a_haptica_esta_em_uso(endpoint):
                logger.debug("haptica_rotulo_velho_espera_o_jogo_fechar")
                return
            self._rotulo_velho_desde.pop(marca, None)
            self._avisar_o_tocador(endpoint)
            renovar()
        except Exception:
            logger.debug("haptica_rotulo_nao_renovou", exc_info=True)
        self._esquecer_se_caiu(endpoint)

    def _o_assento_ainda_assenta(self, marca: str) -> bool:
        agora = self._relogio()
        desde = self._rotulo_velho_desde.setdefault(marca, agora)
        if agora - desde >= ASSENTO_ASSENTA_S:
            return False
        logger.debug("haptica_rotulo_velho_espera_o_assento_assentar", controle=marca)
        return True

    def _avisar_o_tocador(self, endpoint: Any) -> None:
        tocador = self._tocadores.get(str(getattr(endpoint, "marca", "") or ""))
        avisar = getattr(tocador, "o_no_vai_renascer", None)
        if callable(avisar):
            avisar()

    def _esquecer_se_caiu(self, endpoint: Any) -> None:
        if getattr(endpoint, "module_id", "") is None:
            self._endpoints.pop(str(getattr(endpoint, "marca", "") or ""), None)

    def _renascer_os_trocados(self) -> None:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import numero_do_rotulo

        trocados = [
            ep for ep in list(self._endpoints.values())
            if self._a_tela_pediu(ep) and ep.rotulo_envelheceu()
        ]
        velhos = {ep.marca: numero_do_rotulo(ep.rotulo) for ep in trocados}
        for ep in trocados:
            self._trocados_pela_tela.pop(ep.marca, None)
            self._avisar_o_tocador(ep)
            try:
                ep.renovar_o_rotulo(devolver=False)
            except Exception:
                logger.debug("haptica_rotulo_nao_renovou", controle=ep.marca, exc_info=True)
        por_numero = {
            numero_do_rotulo(ep.rotulo): ep for ep in self._endpoints.values()
            if ep.module_id is not None
        }
        for ep in trocados:
            calados = dict(getattr(ep, "fluxos_calados", {}) or {})
            ep.fluxos_calados = {}
            destino = por_numero.get(velhos[ep.marca]) or ep
            if destino.module_id is None:
                destino = ep
            destino.receber_os_fluxos(calados)
            if calados and destino is not ep:
                logger.info(
                    "haptica_fluxos_seguiram_o_numero",
                    de=ep.marca, para=destino.marca, numero=velhos[ep.marca])
        for ep in trocados:
            self._esquecer_se_caiu(ep)

    def _gerenciador_de_nos(self) -> GerenciadorDeNosDeSom:
        return GerenciadorDeNosDeSom(
            ponte_do_radio_por_controle=self._ponte_do_radio_de,
            fonte_por_controle=self._fonte_do_controle,
            so_efeitos_por_controle=self.so_efeitos,
            em_uso_por_controle=self._o_aparelho_esta_em_uso,
        )

    def _a_haptica_esta_em_uso(self, endpoint: Any) -> bool:
        return self._o_aparelho_esta_em_uso(
            str(getattr(endpoint, "uniq", "") or ""),
            str(getattr(endpoint, "nome", "") or ""),
        )

    def _o_aparelho_esta_em_uso(self, uniq: str, haptica: str = "") -> bool:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            nome_do_sink,
            sinks_que_tocam,
        )
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            marca_do_aparelho,
        )

        if not haptica and uniq:
            if self._a_ponte_acabou_de_calar(uniq):
                return True
            endpoint = self._endpoints.get(marca_do_aparelho(uniq))
            haptica = str(getattr(endpoint, "nome", "") or "")
        if haptica and haptica in {self._endpoint_da_ponte.get(u) for u in self._pontes}:
            return True
        nomes = {n for n in (haptica, nome_do_sink(uniq) if uniq else "") if n}
        if nomes and sinks_que_tocam(nomes, na_duvida=nomes):
            return True
        return self._ha_jogo_aberto()

    def _ha_jogo_aberto(self) -> bool:
        from hefesto_dualsense4unix.integrations.quem_o_jogo_le import ha_jogo_aberto

        return ha_jogo_aberto()

    def _aparelhos_da_mesa(self, controles: list[Any]) -> dict[str, str]:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            marca_do_aparelho,
        )

        postos: dict[str, str] = {}
        tomadas: set[str] = set()
        for uniq in sorted({str(getattr(c, "uniq", "") or "") for c in controles} - {""}):
            marca = marca_do_aparelho(uniq)
            if marca and marca not in tomadas:
                postos[uniq] = marca
                tomadas.add(marca)
        self._aparelho_de = MappingProxyType(dict(postos))
        return postos

    def _endpoint_de(self, uniq: str) -> Any:
        marca = self._aparelho_de.get(uniq)
        return None if marca is None else self._endpoints.get(marca)

    def _aparelhos_de_pe(self, aparelho_de: Mapping[str, str]) -> dict[str, str]:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import sink_esta_tocando
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import a_porta_e_dele

        de_pe = {marca: uniq for uniq, marca in aparelho_de.items()}
        for marca, endpoint in list(self._endpoints.items()):
            uniq, nome, ancora = (getattr(endpoint, k, None) for k in ("uniq", "nome", "ancora"))
            uniq, nome = str(uniq or ""), str(nome or "")
            if marca not in de_pe and (sink_esta_tocando(nome, na_duvida=True) or (
                ancora is not None and a_porta_e_dele(uniq, ancora) and self._ha_jogo_aberto())):
                de_pe[marca] = uniq
        return de_pe

    def _nos_na_ordem(self, de_pe_agora: Mapping[str, str]) -> list[str]:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import numero_do_assento
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import (
            na_ordem_dos_assentos,
        )

        return na_ordem_dos_assentos(
            de_pe_agora, lambda marca: numero_do_assento(de_pe_agora.get(marca, ""))
        )

    def _avisar_quem_o_jogo_nao_conhece(self, marca: str) -> None:
        if not self._donos_da_volta or marca in self._sem_registro_no_jogo:
            return
        self._sem_registro_no_jogo = self._sem_registro_no_jogo | {marca}
        logger.info("haptica_aparelho_sem_registro_no_jogo", controle=marca)

    def _o_cabo(self) -> Any:
        if self._cabo is None:
            from hefesto_dualsense4unix.integrations.haptica_do_cabo import HapticaDoCabo

            self._cabo = HapticaDoCabo()
        return self._cabo


    def levar_o_rumble(
        self,
        uniq: str,
        fraco: int,
        forte: int,
        *,
        reaplicar: Callable[[], object] | None = None,
        onda: str | None = None,
        vivo: bool = False,
    ) -> bool:
        return self._levar_ao_tocador(
            uniq, fraco, forte, reaplicar=reaplicar, onda=onda, vivo=vivo, do_jogo=True
        )

    def _levar_ao_tocador(
        self,
        uniq: str,
        fraco: int,
        forte: int,
        *,
        reaplicar: Callable[[], object] | None,
        onda: str | None,
        vivo: bool,
        do_jogo: bool,
    ) -> bool:
        if not self._tocadores and not (fraco or forte) and not vivo:
            if do_jogo:
                self._esquecer_o_rumble(uniq)
            return False
        chave = self._chave_do_rumble(uniq)
        quer = chave is not None and self._quer_o_rumble_pelo_audio(chave)
        marca = self._aparelho_de.get(chave) if chave is not None else None
        for outro, tocador in list(self._tocadores.items()):
            if any(tocador.nivel) and _mesmo_controle(tocador.dono, uniq) and (
                not quer or outro != marca
            ):
                tocador.calar()
        if not quer or chave is None or marca is None:
            if do_jogo:
                self._esquecer_o_rumble(uniq)
            return False
        if not (fraco or forte) and not self._tocadores:
            if do_jogo:
                self._anotar_o_rumble_vivo(chave, reaplicar, vivo=vivo)
            return False
        endpoint = self._endpoints.get(marca)
        tocador = self._tocador_do_aparelho(marca)
        if tocador is None:
            return False
        estilo, forma = self._o_vestido_do_rumble(chave)
        tocador.levar(
            fraco, forte, sink=str(getattr(endpoint, "nome", "") or ""), dono=chave,
            estilo=estilo, forma=forma, onda=onda,
        )
        if not do_jogo:
            return self._a_haptica_leva(chave)
        retrato = self._anotar_o_rumble_vivo(chave, reaplicar, vivo=vivo or bool(fraco or forte))
        return retrato[2]

    def _anotar_o_rumble_vivo(
        self, chave: str, reaplicar: Callable[[], object] | None, *, vivo: bool
    ) -> tuple[str | None, bool, bool, bool]:
        retrato = self._retrato_do_rumble(chave)
        with self._trava_do_rumble:
            vivos = {u: v for u, v in self._rumble_vivo.items() if u != chave}
            if vivo:
                vivos[chave] = (reaplicar, retrato)
            self._rumble_vivo = MappingProxyType(vivos)
        return retrato

    def levar_o_pedido_da_tela(self, uniq: str, fraco: int, forte: int) -> bool:
        chave = self._chave_do_rumble(uniq)
        if chave is None:
            return False
        if fraco or forte:
            if not self.a_vibracao_vai_pelo_audio_em(chave):
                return False
            with self._trava_do_rumble:
                self._pedido_da_tela = self._pedido_da_tela | {chave}
        else:
            if chave not in self._pedido_da_tela:
                return False
            with self._trava_do_rumble:
                self._pedido_da_tela = self._pedido_da_tela - {chave}
        return bool(self._levar_ao_tocador(
            chave, fraco, forte, reaplicar=None, onda=None, vivo=False, do_jogo=False
        ))

    def a_vibracao_vai_pelo_audio_em(self, uniq: str) -> bool:
        try:
            pelo_som = (*self._com_haptica_de_audio, *self._na_passagem)
            return any(_mesmo_controle(u, uniq) for u in pelo_som) or any(
                _mesmo_controle(u, uniq) and bool(getattr(p, "esta_de_pe", lambda: False)())
                for u, p in list(self._pontes.items())
            )
        except Exception:
            return False

    def tocar_o_toque(
        self, uniq: str, energia: float, lado: str, duracao_ms: int, forma: str = "toque"
    ) -> bool:
        chave = self._chave_do_rumble(uniq)
        if chave is None or not self._quer_a_haptica_fina(chave):
            return False
        if forma in formas_de_haptica.FORMAS_LONGAS and self._o_radio_cede(chave):
            logger.debug("tato_toque_longo_cede_ao_radio", uniq=chave, forma=forma)
            return False
        alvo = self._o_tocador_de(chave)
        if alvo is None:
            return False
        tocador, sink = alvo
        if forma == formas_de_haptica.TOQUE:
            tocador.tocar_o_toque(energia, lado, duracao_ms, sink=sink, dono=chave)
        else:
            tocador.tocar_o_toque(energia, lado, duracao_ms, sink=sink, dono=chave, forma=forma)
        return True

    def rota_do_padrao(self, uniq: str) -> str:
        if GANHO.pct(uniq) <= 0:
            return padroes_de_vibracao.ROTA_CALADA
        chave = self._chave_do_rumble(uniq)
        if (chave is None or self._o_que_falta_ao_audio(chave) is not None
                or self._o_tocador_recusou(chave)
                or not self._o_caminho_do_audio_esta_de_pe(chave)):
            return padroes_de_vibracao.ROTA_MOTOR
        return padroes_de_vibracao.ROTA_AUDIO

    def levar_os_lados(self, uniq: str, esquerdo: int, direito: int, *, fonte: str = "") -> bool:
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import VALIDADE_DOS_LADOS_S

        chave = self._chave_do_rumble(uniq)
        if chave is None or self._o_que_falta_ao_audio(chave) is not None:
            return False
        if self._o_tocador_recusou(chave):
            return False
        alvo = self._o_tocador_de(chave)
        if alvo is None:
            return False
        agora = time.monotonic()
        with self._trava_dos_lados:
            pares = {f: p for f, p in self._lados_por_fonte.get(chave, {}).items() if p[2] > agora}
            pares[fonte] = (esquerdo, direito, agora + VALIDADE_DOS_LADOS_S)
            self._lados_por_fonte[chave] = pares
            esquerdo = max(p[0] for p in pares.values())
            direito = max(p[1] for p in pares.values())
        tocador, sink = alvo
        tocador.levar_os_lados(esquerdo, direito, sink=sink, dono=chave)
        return True

    def o_que_recusa_o_corpo(self, uniq: str) -> DesfechoDoCorpo:
        chave = self._chave_do_rumble(uniq)
        if chave is None:
            return DesfechoDoCorpo(RECUSA_SEM_APARELHO)
        falta = self._o_que_falta_a_fina(chave)
        if falta is not None:
            return DesfechoDoCorpo(falta)
        if self._o_radio_cede(chave):
            return DesfechoDoCorpo(RECUSA_RADIO_CEDE)
        if self._o_tocador_recusou(chave):
            return DesfechoDoCorpo(RECUSA_SEM_TOCADOR)
        return TOCOU

    def _o_tocador_recusou(self, chave: str) -> bool:
        marca = self._aparelho_de.get(chave)
        tocador = self._tocadores.get(marca) if marca is not None else None
        return getattr(tocador, "recusado", False) is True

    def tocar_o_corpo(
        self, uniq: str, amostras: Any, lado: str = "centro", *, fonte: str = ""
    ) -> DesfechoDoCorpo:
        recusa = self.o_que_recusa_o_corpo(uniq)
        chave = self._chave_do_rumble(uniq)
        if not recusa or chave is None:
            return recusa
        alvo = self._o_tocador_de(chave)
        if alvo is None:
            return DesfechoDoCorpo(RECUSA_SEM_ENDPOINT)
        tocador, sink = alvo
        tocador.levar_o_corpo(amostras, lado, sink=sink, dono=chave, fonte=fonte)
        return TOCOU

    def refazer_o_no_do_destino(self, destino: str) -> bool:
        pedir = getattr(self._gerenciador, "pedir_o_no_novo", None)
        if not destino or not callable(pedir) or pedir(destino) is None:
            return False
        self._acordar_a_volta("ouvido")
        return True

    def _carimbar_a_haptica(self) -> None:
        cabo = self._cabo
        if cabo is None:
            return
        de_pe = cabo.aparelhos()
        for uniq, marca in self._aparelho_de.items():
            if marca in de_pe:
                RELOGIO.marcar(uniq, HAPTICA)

    def _o_tocador_de(self, chave: str) -> tuple[Any, str] | None:
        marca = self._aparelho_de.get(chave)
        if marca is None:
            return None
        tocador = self._tocador_do_aparelho(marca)
        if tocador is None:
            return None
        endpoint = self._endpoints.get(marca)
        return tocador, str(getattr(endpoint, "nome", "") or "")

    def tocar_o_estalo(self, uniq: str, recorte: Any) -> bool:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        chave = next((u for u in self.uniqs_com_no() if _mesmo_controle(u, uniq)), None)
        if chave is None or recorte is None:
            return False
        if self._o_radio_cede(chave):
            logger.debug("tato_estalo_cede_ao_radio", uniq=chave)
            return False
        sink = nome_do_sink(chave)
        if not sink:
            return False
        tocador = self._tocador_do_estalo(sink)
        if tocador is None or getattr(tocador, "recusado", False) is True:
            return False
        tocador.tocar(recorte)
        return True

    def _o_radio_cede(self, uniq: str) -> bool:
        if any(_mesmo_controle(u, uniq) for u, _tipo in self._esperando_vaga):
            return True
        for dono, vaga in list(self._vaga_da_ponte.items()):
            if _mesmo_controle(dono, uniq) and dono in self._pontes:
                return bool(getattr(vaga, "cedendo", False))
        return False

    def _tocador_do_estalo(self, sink: str) -> Any:
        tocador = self._estalos.get(sink)
        if tocador is not None:
            return tocador
        from hefesto_dualsense4unix.integrations.transiente_do_jogo import TocadorDoEstalo

        with self._trava_do_rumble, self._porta:
            if self._parar.is_set():
                return None
            tocador = self._estalos.get(sink)
            if tocador is None:
                tocador = TocadorDoEstalo(sink, ao_mudar=self._acordar_a_volta)
                self._estalos = MappingProxyType({**self._estalos, sink: tocador})
        return tocador

    def _conferir_os_estalos(self) -> None:
        if not self._estalos:
            return
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        de_pe = {nome_do_sink(u) for u in self.uniqs_com_no()}
        for sink, tocador in list(self._estalos.items()):
            if sink in de_pe:
                continue
            with self._trava_do_rumble:
                self._estalos = MappingProxyType(
                    {n: t for n, t in self._estalos.items() if n != sink}
                )
            tocador.parar()

    def testar_a_haptica(self, uniq: str, ligado: bool) -> dict[str, Any]:
        chave = self._chave_do_rumble(uniq)
        if chave is None:
            return {
                "status": "sem_controle",
                "motivo": "este controle não está na mesa, ou não tem háptica",
            }
        if not ligado:
            self._soltar_o_teste_da_haptica(chave)
            return {"status": "ok", "uniq": chave, "ligado": False, "leva": False}
        forma = self._a_forma_do_teste(chave)
        if forma is None:
            if chave in self._teste_da_haptica:
                self._soltar_o_teste_da_haptica(chave)
            return {
                "status": "sem_efeito",
                "uniq": chave,
                "ligado": False,
                "leva": False,
                "motivo": FRASE_SEM_EFEITO_NO_TESTE,
            }
        with self._trava_do_rumble:
            self._teste_da_haptica = MappingProxyType(
                {**self._teste_da_haptica, chave: time.monotonic()}
            )
        resposta: dict[str, Any] = {"status": "ok", "uniq": chave, "ligado": True, "forma": forma}
        if self._a_forma_ja_esta_em_laco(chave, forma):
            resposta["leva"] = self._a_haptica_leva(chave)
            return resposta
        if self._tocar_a_forma_do_teste(chave, forma):
            if chave in self._teste_no_par:
                with self._trava_do_rumble:
                    self._teste_no_par = self._teste_no_par - {chave}
                self._tirar_o_par_do_teste(chave, tinha_o_par=True)
            resposta["leva"] = self._a_haptica_leva(chave)
        else:
            if forma in formas_de_haptica.FORMAS_LONGAS and self._o_radio_cede(chave):
                resposta["motivo_da_forma"] = "o rádio está sem fatia livre para a forma longa"
            with self._trava_do_rumble:
                self._teste_no_par = self._teste_no_par | {chave}
            resposta["leva"] = bool(self._levar_ao_tocador(
                chave, *PAR_DO_TESTE_DA_HAPTICA, reaplicar=None, onda=None, vivo=False,
                do_jogo=False,
            ))
            resposta["par"] = list(PAR_DO_TESTE_DA_HAPTICA)
        self._acordar_a_volta()
        return resposta

    def _a_forma_do_teste(self, chave: str) -> str | None:
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
        from hefesto_dualsense4unix.daemon.subsystems import tato_vivo

        escolha = tato_vivo.escolhas_ativas(self._daemon).get(norm_mac(chave) or "")
        return formas_de_haptica.forma_que_vale(escolha, tato_vivo.estilo_ativo(self._daemon))

    def por_onde_vai_o_rumble(self, uniq: str) -> dict[str, Any]:
        try:
            chave = self._chave_do_rumble(uniq)
            marca = self._aparelho_de.get(chave) if chave is not None else None
            if chave is None or marca is None:
                return {"rota": "motores_do_hid", "porque": "sem_aparelho"}
            endpoint = self._endpoints.get(marca)
            if endpoint is None or getattr(endpoint, "module_id", None) is None or not getattr(
                endpoint, "nome", ""
            ):
                return {"rota": "motores_do_hid", "porque": "sem_endpoint"}
            if GANHO.pct(chave) <= 0:
                return {"rota": "motores_do_hid", "porque": "ganho_zero"}
            tocador = self._tocadores.get(marca)
            timbre = (
                tocador.timbre_de_agora()
                if tocador is not None and getattr(tocador, "dono", "") == chave
                and callable(getattr(tocador, "timbre_de_agora", None))
                else None
            )
            vivo, leva = chave in self._rumble_vivo, self._a_haptica_leva(chave)
            return {
                "rota": "haptica_fina",
                "porque": ("leva" if leva else "caminho_caido") if vivo else "sem_rumble_agora",
                "timbre": timbre,
            }
        except Exception as exc:
            logger.debug("haptica_fina_rota_ilegivel", err=str(exc))
            return {"rota": None, "porque": "ilegivel"}

    def _o_vestido_do_rumble(self, chave: str) -> tuple[str | None, str | None]:
        from hefesto_dualsense4unix.daemon.subsystems import tato_vivo

        try:
            return tato_vivo.estilo_ativo(self._daemon), self._a_forma_do_teste(chave)
        except Exception:
            logger.debug("haptica_fina_vestido_ilegivel", exc_info=True)
            return None, None

    def _a_forma_ja_esta_em_laco(self, chave: str, forma: str) -> bool:
        if self._forma_em_laco.get(chave) != forma:
            return False
        alvo = self._o_tocador_de(chave)
        return alvo is not None and bool(getattr(alvo[0], "tocando_em_laco", False))

    def _tocar_a_forma_do_teste(self, chave: str, forma: str) -> bool:
        if not self._quer_a_haptica_fina(chave):
            return False
        if forma in formas_de_haptica.FORMAS_LONGAS and self._o_radio_cede(chave):
            return False
        alvo = self._o_tocador_de(chave)
        if alvo is None:
            return False
        tocador, sink = alvo
        tocador.tocar_em_laco(_amostras_do_teste(forma), "centro", sink=sink, dono=chave,
                              forma=forma)
        with self._trava_do_rumble:
            self._forma_em_laco = MappingProxyType({**self._forma_em_laco, chave: forma})
        return True

    def _soltar_o_teste_da_haptica(self, chave: str) -> None:
        alvo = self._o_tocador_de(chave)
        if alvo is not None and self._forma_em_laco.get(chave):
            alvo[0].soltar_o_laco()
        with self._trava_do_rumble:
            self._forma_em_laco = MappingProxyType(
                {u: f for u, f in self._forma_em_laco.items() if u != chave}
            )
            self._teste_da_haptica = MappingProxyType(
                {u: t for u, t in self._teste_da_haptica.items() if u != chave}
            )
            tinha_o_par = chave in self._teste_no_par
            self._teste_no_par = self._teste_no_par - {chave}
        self._tirar_o_par_do_teste(chave, tinha_o_par=tinha_o_par)

    def _tirar_o_par_do_teste(self, chave: str, *, tinha_o_par: bool) -> None:
        jogo = self._rumble_vivo.get(chave)
        if jogo is None:
            self.levar_o_rumble(chave, 0, 0)
            return
        if not tinha_o_par:
            return
        reaplicar = jogo[0]
        if callable(reaplicar):
            try:
                reaplicar()
                return
            except Exception as exc:
                logger.debug("haptica_teste_devolver_o_rumble_falhou", err=str(exc))
        marca = self._aparelho_de.get(chave)
        tocador = self._tocadores.get(marca) if marca is not None else None
        if tocador is not None and any(tocador.nivel):
            tocador.calar()

    def _conferir_o_teste_da_haptica(self) -> None:
        if not self._teste_da_haptica:
            return
        from hefesto_dualsense4unix.daemon.subsystems.rumble import TETO_DO_RUMBLE_FIXADO_S

        agora = time.monotonic()
        for chave, quando in list(self._teste_da_haptica.items()):
            if agora - quando > TETO_DO_RUMBLE_FIXADO_S:
                logger.info("haptica_teste_solto_sem_rebate", controle=self._aparelho_de.get(chave))
                self._soltar_o_teste_da_haptica(chave)

    def _retrato_do_rumble(self, chave: str) -> tuple[str | None, bool, bool, bool]:
        return (
            self._aparelho_de.get(chave),
            self._quer_o_rumble_pelo_audio(chave),
            self._a_haptica_leva(chave),
            self.a_vibracao_vai_pelo_audio_em(chave),
        )

    def _esquecer_o_rumble(self, uniq: str) -> None:
        with self._trava_do_rumble:
            if any(_mesmo_controle(u, uniq) for u in self._rumble_vivo):
                self._rumble_vivo = MappingProxyType({
                    u: v for u, v in self._rumble_vivo.items() if not _mesmo_controle(u, uniq)
                })

    def _chave_do_rumble(self, uniq: str) -> str | None:
        if uniq in self._aparelho_de:
            return uniq
        for chave in list(self._aparelho_de):
            if _mesmo_controle(chave, uniq):
                return chave
        return None

    def _tocador_do_aparelho(self, marca: str) -> Any:
        tocador = self._tocadores.get(marca)
        if tocador is not None:
            return tocador
        from hefesto_dualsense4unix.integrations import endpoint_de_haptica

        with self._trava_do_rumble, self._porta:
            if self._parar.is_set():
                return None
            tocador = self._tocadores.get(marca)
            if tocador is None:
                tocador = endpoint_de_haptica.TocadorDoRumble(
                    marca,
                    ao_mudar=self._acordar_a_volta,
                    ganho_no_fluxo=functools.partial(self._ganho_no_fluxo_do_cabo, marca),
                )
                self._tocadores = MappingProxyType({**self._tocadores, marca: tocador})
        return tocador

    def _ganho_no_fluxo_do_cabo(self, marca: str) -> float | None:
        from hefesto_dualsense4unix.profiles.schema import HAPTICA_FATOR_MAX

        cabo = self._cabo
        if cabo is None:
            return None
        no_fluxo: float | None = cabo.ganho_no_fluxo(marca, HAPTICA_FATOR_MAX)
        return no_fluxo

    def _ate_onde_a_via_sobe(self, marca: str, pedido: float) -> float:
        tocador = self._tocadores.get(marca)
        return pedido if tocador is None else float(tocador.ate_onde_a_via_sobe(pedido))

    def _parar_o_tocador(self, marca: str) -> None:
        tocador = self._tocadores.get(marca)
        if tocador is None:
            return
        with self._trava_do_rumble:
            self._tocadores = MappingProxyType(
                {n: t for n, t in self._tocadores.items() if n != marca}
            )
        tocador.parar()

    def _quer_o_rumble_pelo_audio(self, chave: str) -> bool:
        return self._o_que_falta_ao_audio(chave) is None

    def _o_que_falta_ao_audio(self, chave: str) -> str | None:
        marca = self._aparelho_de.get(chave)
        if marca is None:
            return RECUSA_SEM_APARELHO
        endpoint = self._endpoints.get(marca)
        if (endpoint is None or getattr(endpoint, "module_id", None) is None
                or not getattr(endpoint, "nome", "")):
            return RECUSA_SEM_ENDPOINT
        return None if GANHO.pct(chave) > 0 else RECUSA_FORCA_ZERO

    def _o_que_falta_a_fina(self, chave: str) -> str | None:
        marca = self._aparelho_de.get(chave)
        if marca in self._aparelhos_com_jogo and (
                marca not in self._aparelhos_com_haptica_do_jogo
                or self.o_jogo_manda_a_haptica(chave)):
            return RECUSA_JOGO_NO_ENDPOINT
        return self._o_que_falta_ao_audio(chave)

    def _quer_a_haptica_fina(self, chave: str) -> bool:
        return self._o_que_falta_a_fina(chave) is None

    def _recebe_o_rumble(self, uniq: str) -> bool:
        if not self._tocadores:
            return False
        chave = self._chave_do_rumble(uniq)
        if chave is None or not self._quer_o_rumble_pelo_audio(chave):
            return False
        marca = self._aparelho_de.get(chave)
        tocador = self._tocadores.get(marca) if marca is not None else None
        return bool(tocador is not None and tocador.vivo and tocador.dono == chave)

    def _o_tocador_vibra(self, uniq: str) -> bool:
        chave = self._chave_do_rumble(uniq)
        tocador = self._tocadores.get(self._aparelho_de.get(chave or "", ""))
        return bool(
            tocador is not None and tocador.vivo and tocador.dono == chave and any(tocador.nivel)
        )

    def _a_haptica_leva(self, chave: str) -> bool:
        return (
            self._recebe_o_rumble(chave)
            and self._o_caminho_do_audio_esta_de_pe(chave)
            and any(_mesmo_controle(u, chave) for u in self._com_haptica_de_audio)
        )

    def _o_caminho_do_audio_esta_de_pe(self, chave: str) -> bool:
        marca = self._aparelho_de.get(chave)
        cabo = self._cabo
        if cabo is not None and marca is not None:
            rota = cabo.aparelhos().get(marca)
            if rota is not None and getattr(rota, "dono", "") == chave:
                return cabo.leva_os_motores(marca) is True
        ponte = self._pontes.get(chave)
        endpoint = self._endpoints.get(marca) if marca is not None else None
        if ponte is None or endpoint is None:
            return False
        if not self._a_ponte_leva_a_haptica(chave):
            return False
        if self._endpoint_da_ponte.get(chave) != getattr(endpoint, "nome", None):
            return False
        de_pe = getattr(ponte, "esta_de_pe", None)
        try:
            return bool(de_pe()) if callable(de_pe) else False
        except Exception:
            return False

    def _ver_quem_toca_nos_endpoints(self) -> None:
        if not self._tocadores and not self._endpoints:
            self._clientes_do_rumble = frozenset()
            self._aparelhos_com_jogo = self._aparelhos_com_haptica_do_jogo = frozenset()
            if self._escuta_dos_motores is not None:
                self._escuta_dos_motores.parar()
            return
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import (
            EscutaDosMotores,
            fluxos_nos_endpoints,
        )

        nomes = {
            marca: str(getattr(ep, "nome", "") or "")
            for marca, ep in list(self._endpoints.items())
        }
        indices: dict[str, set[int]] = {}
        try:
            lido = fluxos_nos_endpoints(
                [n for n in nomes.values() if n],
                ao_achar=lambda nome, indice: indices.setdefault(nome, set()).add(indice),
            )
        except Exception as exc:
            logger.debug("haptica_fina_fluxos_ilegiveis", err=str(exc))
            lido = None
        if lido is None:
            return
        nossos, com_outro, com_haptica = lido
        self._clientes_do_rumble = nossos
        self._aparelhos_com_jogo = frozenset(
            marca for marca, nome in nomes.items() if nome and nome in com_outro
        )
        self._aparelhos_com_haptica_do_jogo = frozenset(
            marca for marca, nome in nomes.items() if nome and nome in com_haptica
        )
        if indices and self._escuta_dos_motores is None:
            self._escuta_dos_motores = EscutaDosMotores(ao_pico=self._o_pico_do_jogo)
        if self._escuta_dos_motores is not None:
            self._escuta_dos_motores.casar({
                marca: frozenset(indices[nome]) for marca, nome in nomes.items() if nome in indices
            })

    def _o_pico_do_jogo(self, marca: str, pico: float) -> None:
        for chave, aparelho in self._aparelho_de.items():
            if aparelho == marca:
                GANHO.ver_o_pico(chave, pico)

    def o_jogo_manda_a_haptica(self, uniq: str) -> bool:
        chave = self._chave_do_rumble(uniq)
        marca = self._aparelho_de.get(chave) if chave is not None else None
        if marca is None or marca not in self._aparelhos_com_haptica_do_jogo:
            return False
        escuta = self._escuta_dos_motores
        return escuta is None or bool(escuta.tocou(marca))

    def _conferir_os_tocadores(self, aparelho_de: Mapping[str, str]) -> None:
        for marca, tocador in list(self._tocadores.items()):
            dono = tocador.dono
            if dono and any(tocador.nivel) and aparelho_de.get(dono) != marca:
                tocador.calar()

    def _conferir_o_rumble(self) -> None:
        from hefesto_dualsense4unix.daemon.battery_journal import mascarar_endereco

        for chave, (reaplicar, antes) in dict(self._rumble_vivo).items():
            agora = self._retrato_do_rumble(chave)
            if agora == antes or not callable(reaplicar):
                continue
            logger.info(
                "haptica_fina_do_rumble_mudou",
                uniq=mascarar_endereco(chave),
                controle=agora[0],
                leva=agora[2],
            )
            try:
                reaplicar()
            except Exception as exc:
                logger.debug("haptica_fina_reaplicar_falhou", err=str(exc))

    def _o_jogo_manda_nos_motores(self) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems import rumble

        return rumble.modo_nativo_manda_nos_motores(getattr(self, "_daemon", None))

    def _casar_o_cabo(
        self,
        controles: list[Any],
        motores: list[str] | None,
    ) -> None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            e_radio,
            sink_do_controle,
        )
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import MARCA_DO_NOME
        from hefesto_dualsense4unix.integrations.haptica_do_cabo import (
            RotaDoCabo,
            alvo_do_no,
        )

        na_mesa = [str(getattr(c, "uniq", "") or "") for c in controles]
        na_mesa = [u for u in na_mesa if u]
        no_cabo = [
            str(getattr(c, "uniq", "") or "")
            for c in controles
            if not e_radio(str(getattr(c, "transporte", "") or ""))
        ]
        cabo = self._cabo
        if not [u for u in no_cabo if u] and (cabo is None or not cabo.aparelhos()):
            self._casar_os_ouvidos_das_placas({})
            return
        rotas: dict[str, Any] = {}
        if motores is None:
            antes = cabo.aparelhos() if cabo is not None else {}
            for marca, rota in antes.items():
                dono = str(getattr(rota, "dono", "") or "")
                if dono in no_cabo and self._aparelho_de.get(dono) == marca:
                    rotas[marca] = rota
            logger.debug("haptica_do_cabo_servidor_mudo", ficam=sorted(rotas))
            self._casar_as_rotas(rotas)
            return
        placas = set(motores)
        ouvir: dict[str, str] = {}
        for uniq in no_cabo:
            placa = sink_do_controle(uniq, na_mesa) if uniq else ""
            if not placa or placa not in placas or MARCA_DO_NOME in placa:
                continue
            ouvir[uniq] = placa
            marca = self._aparelho_de.get(uniq)
            endpoint = self._endpoint_de(uniq)
            if marca is None or endpoint is None or getattr(endpoint, "module_id", None) is None:
                continue
            captura, destino = alvo_do_no(str(endpoint.nome)), alvo_do_no(placa)
            if not captura or not destino:
                continue
            rotas[marca] = RotaDoCabo(
                captura=captura, destino=destino, origem=str(endpoint.nome), dono=uniq
            )
        self._casar_as_rotas(rotas)
        self._casar_os_ouvidos_das_placas(self._so_com_quem_le(ouvir))

    def _casar_as_rotas(self, rotas: Mapping[str, Any]) -> None:
        self._o_cabo().casar(rotas, self._ganhos_das_rotas(rotas), self._ate_onde_a_via_sobe)

    def _dizer_o_ganho_do_radio(self, vivos: Mapping[str, str]) -> None:
        dito = dict(self._ganho_do_radio_dito)
        for uniq in vivos:
            pct = GANHO.pct_que_vale(uniq)
            if dito.get(uniq) != pct:
                dito[uniq] = pct
                logger.info("som_radio_ganho_da_haptica", uniq=uniq, pct=pct)
        self._ganho_do_radio_dito = MappingProxyType(
            {u: p for u, p in dito.items() if u in vivos}
        )

    @staticmethod
    def _ganhos_das_rotas(rotas: Mapping[str, Any]) -> dict[str, float]:
        return {
            marca: GANHO.fator(str(getattr(rota, "dono", "") or "") or None)
            for marca, rota in rotas.items()
        }

    def _casar_os_ouvidos_das_placas(self, ouvir: Mapping[str, str]) -> None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import OuvidoDaPlaca
        from hefesto_dualsense4unix.integrations.envelope_da_haptica import ouvido_da_placa

        vivos = dict(self._ouvidos_das_placas)
        for uniq, ouvido in list(vivos.items()):
            if ouvir.get(uniq) != getattr(ouvido, "placa", None) or not ouvido.vivo:
                vivos.pop(uniq)
                ouvido.descer()
        for uniq, placa in ouvir.items():
            if uniq in vivos:
                continue
            ouvido = ouvido_da_placa(OuvidoDaPlaca, placa, uniq, self._daemon)
            if ouvido.subir():
                vivos[uniq] = ouvido
            else:
                logger.debug("haptica_ouvido_da_placa_sem_fonte", motivo=ouvido.motivo)
        if not self._guardar_se_no_ar(
            functools.partial(setattr, self, "_ouvidos_das_placas", MappingProxyType(vivos))
        ):
            for ouvido in vivos.values():
                ouvido.descer()

    def _casar_os_ouvidos_do_radio(self, escutar: Mapping[str, tuple[str, int, str]]) -> None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import OuvidoDoNo

        vivos = dict(self._ouvidos_do_radio)
        for no, ouvido in list(vivos.items()):
            pedido = escutar.get(no)
            if pedido is None or pedido[0] != ouvido.uniq or not ouvido.vivo:
                vivos.pop(no)
                ouvido.descer()
        agora = time.monotonic()
        recuo = self._ouvido_sem_fonte
        for no in [n for n, (u, _q) in recuo.items() if escutar.get(n, ("",))[0] != u]:
            recuo.pop(no)
        for no, (uniq, canais, papel) in escutar.items():
            if no in vivos:
                continue
            falhou = recuo.get(no)
            if falhou is not None and agora - falhou[1] < RECUO_DO_OUVIDO_SEM_FONTE_S:
                continue
            ouvido = OuvidoDoNo(no=no, uniq=uniq, canais=canais, papel=papel)
            if ouvido.subir():
                recuo.pop(no, None)
                vivos[no] = ouvido
            else:
                recuo[no] = (uniq, agora)
                logger.debug("som_ouvido_do_radio_sem_fonte", no=no, motivo=ouvido.motivo)
        if not self._guardar_se_no_ar(
            functools.partial(setattr, self, "_ouvidos_do_radio", MappingProxyType(vivos))
        ):
            for ouvido in vivos.values():
                ouvido.descer()

    def _guardar_se_no_ar(self, guardar: Callable[[], object]) -> bool:
        with self._porta:
            if self._parar.is_set():
                return False
            guardar()
            return True

    def haptica_no_ar(self, uniq: str) -> bool:
        agora = time.monotonic()
        olhado, self._olhado_em = self._olhado_em, agora
        if olhado is None or agora - olhado >= OLHAR_S:
            self._acordar_a_volta("olhar")
        try:
            if GANHO.fator(uniq) <= 0:
                return False
            for dono, ouvido in dict(self._ouvidos_das_placas).items():
                if _mesmo_controle(dono, uniq):
                    return self._o_no_tem_sinal(str(ouvido.placa)) is True
            for dono in list(self._pontes):
                if not _mesmo_controle(dono, uniq):
                    continue
                lendo = self._endpoint_da_ponte.get(dono) or ""
                return self._a_ponte_leva_a_haptica(dono) and bool(lendo) and (
                    self._o_no_tem_sinal(lendo) is True
                )
        except Exception:
            logger.debug("haptica_no_ar_ilegivel", exc_info=True)
        return False

    def _dizer_sem_porta_propria(self, marca: str, uniq: str) -> None:
        from hefesto_dualsense4unix.integrations.pad_usb import porque_sem_porta

        motivo = porque_sem_porta(uniq)
        if self._sem_porta.get(marca) == motivo:
            return
        self._sem_porta[marca] = motivo
        logger.info("haptica_sem_porta_propria", uniq=uniq, motivo=motivo)

    def _donos_dos_fluxos(self) -> frozenset[str] | None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import donos_dos_fluxos

        nomes = [str(getattr(ep, "nome", "") or "") for ep in self._endpoints.values()]
        nomes = [n for n in nomes if n]
        if not nomes:
            return frozenset()
        try:
            donos = donos_dos_fluxos(nomes)
        except Exception as erro:
            logger.debug("haptica_donos_ilegiveis", err=str(erro))
            return None
        nossos = self._clientes_do_rumble
        if donos is not None and nossos:
            donos = frozenset(d for d in donos if d not in nossos)
        return donos

    def _casar_as_pontes(self, controles: list[Any]) -> None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            CANAIS_DA_HAPTICA,
            CANAIS_DO_ENCODER,
            PonteDeSomPorRadio,
            e_radio,
            fonte_do_monitor_do_no,
            garantir_a_placa_cheia,
            nome_do_sink,
            rodar_pactl,
            sink_esta_tocando,
            sinks_com_motores,
            taxa_da_fonte,
        )
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            o_microfone_esta_no_ar,
        )
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import (
            SEM_PORTA,
            EndpointDeHaptica,
            ancora_propria,
            e_sem_porta,
            endpoints_de_pe_ou_nada,
            escolher_a_ancora,
            varrer_endpoints_orfaos,
        )
        from hefesto_dualsense4unix.integrations.envelope_da_haptica import espiar_a_haptica

        nativo = self._o_jogo_manda_nos_motores()
        vivos: dict[str, str] = {}
        for c in controles:
            uniq = str(getattr(c, "uniq", "") or "")
            if uniq and e_radio(str(getattr(c, "transporte", "") or "")):
                vivos[uniq] = str(getattr(c, "caminho", "") or "")

        from hefesto_dualsense4unix.integrations.filho_de_som import (
            derrubar_leitor_de_pipe,
        )

        for uniq in [u for u in self._pontes if u not in vivos]:
            ponte = self._pontes.pop(uniq, None)
            if ponte is not None:
                ponte.descer()
                logger.info("som_ponte_derrubada", uniq=uniq)
        aparelho_de = self._aparelhos_da_mesa(controles)
        de_pe_agora = self._aparelhos_de_pe(aparelho_de)
        self._conferir_os_tocadores(aparelho_de)

        for marca in [m for m in self._rotulo_velho_desde if m not in self._endpoints]:
            self._rotulo_velho_desde.pop(marca, None)
        for marca in [m for m in self._endpoints if m not in de_pe_agora]:
            self._rotulo_velho_desde.pop(marca, None)
            self._o_cabo().soltar(marca)
            self._parar_o_tocador(marca)
            endpoint = self._endpoints.pop(marca, None)
            if endpoint is not None:
                endpoint.parar()
        de_pe: dict[str, list[tuple[str, str]]] | None = None
        with contextlib.suppress(Exception):
            de_pe = endpoints_de_pe_ou_nada()
        if de_pe is not None:
            for marca in [m for m, e in self._endpoints.items() if e.no_ar(de_pe) is False]:
                logger.warning("haptica_endpoint_sumiu_por_fora_na_volta", controle=marca)
                self._o_cabo().soltar(marca)
                self._parar_o_tocador(marca)
                self._endpoints.pop(marca, None)
            com_porta = [
                m for m, u in de_pe_agora.items()
                if m in self._endpoints or ancora_propria(u, nativo=nativo) is not None
            ]
            sem_porta = [
                m for m in de_pe_agora
                if e_sem_porta(getattr(self._endpoints.get(m), "ancora", None))
            ]
            with contextlib.suppress(Exception):
                caidos = set(varrer_endpoints_orfaos(
                    com_porta, de_pe=de_pe, sem_porta=sem_porta, na_mesa=de_pe_agora
                ))
                de_pe = {
                    nome: [(m, c) for m, c in instancias if m not in caidos]
                    for nome, instancias in de_pe.items()
                }

        na_ordem = self._nos_na_ordem(de_pe_agora)
        esperam: set[str] = set()
        for marca in [m for m in self._sem_porta if m not in de_pe_agora]:
            self._sem_porta.pop(marca, None)
        for marca in na_ordem:
            uniq = de_pe_agora[marca]
            atual = self._endpoints.get(marca)
            if atual is not None:
                interface, ate = self._a_ancora_ou_ate_quando(uniq)
                propria, espera = escolher_a_ancora(
                    uniq, interface, ate is not None, nativo=nativo
                )
                if espera:
                    esperam.add(uniq)
                sem_porta_atual = e_sem_porta(atual.ancora)
                if propria is None and espera and not sem_porta_atual:
                    logger.debug("haptica_endpoint_espera_o_gadget_voltar", controle=marca)
                    continue
                mesma = (
                    propria is None and not nativo
                    if sem_porta_atual
                    else propria is not None and propria.syspath == atual.ancora.syspath
                )
                if mesma:
                    if sem_porta_atual:
                        self._dizer_sem_porta_propria(marca, uniq)
                    self._renovar_o_rotulo_da_haptica(atual)
                    continue
                if not sem_porta_atual and (
                    sink_esta_tocando(atual.nome, na_duvida=True)
                    or sink_esta_tocando(nome_do_sink(uniq), na_duvida=True)
                ):
                    continue
                if not self._as_pontes_soltam(atual.nome) and not sem_porta_atual:
                    continue
                self._rotulo_velho_desde.pop(marca, None)
                self._o_cabo().soltar(marca)
                self._parar_o_tocador(marca)
                self._endpoints.pop(marca, None)
                atual.parar()
                if propria is None:
                    logger.info("haptica_endpoint_desce_sem_a_porta", controle=marca)
                else:
                    logger.info(
                        "haptica_endpoint_reancorado", controle=marca, ancora=propria.syspath
                    )
            if not uniq:
                continue
            interface, ate = self._a_ancora_ou_ate_quando(uniq)
            propria, espera = escolher_a_ancora(uniq, interface, ate is not None, nativo=nativo)
            if propria is None:
                if espera:
                    esperam.add(uniq)
                    logger.debug("haptica_endpoint_espera_o_gadget", controle=marca)
                    continue
                self._dizer_sem_porta_propria(marca, uniq)
                if nativo:
                    continue
                propria = SEM_PORTA
            else:
                self._sem_porta.pop(marca, None)
            endpoint = EndpointDeHaptica(uniq=uniq, ancora=propria)
            if endpoint.iniciar():
                self._endpoints[marca] = endpoint
                if atual is None and getattr(endpoint, "module_id", None) is not None:
                    self._avisar_quem_o_jogo_nao_conhece(marca)
        self._esperam_o_gadget = frozenset(esperam)
        if not self._donos_da_volta:
            self._sem_registro_no_jogo = frozenset()

        motores: list[str] | None = None
        with contextlib.suppress(Exception):
            respostas: list[bool] = []

            def _perguntar(argv: list[str]) -> str | None:
                saida = rodar_pactl(argv)
                respostas.append(saida is not None)
                return saida

            lidos = list(sinks_com_motores(_perguntar))
            motores = lidos if all(respostas) else None
            GANHO.ler_do_daemon(getattr(self, "_daemon", None))
            for sink_com_motor in lidos:
                if self._parar.is_set():
                    break
                garantir_a_placa_cheia(sink_com_motor)

        self._ver_quem_toca_nos_endpoints()
        self._donos_da_volta = self._donos_dos_fluxos()

        try:
            self._casar_o_cabo(controles, motores)
        except Exception:
            logger.warning("haptica_do_cabo_falhou", exc_info=True)
        self._carimbar_a_haptica()

        self._dizer_o_ganho_do_radio(vivos)
        governador = self.governador
        esperando: set[tuple[str, str]] = set()
        o_jogo_manda = self._o_jogo_manda_nos_motores()
        leva_de: dict[str, bool] = {}
        escutar: dict[str, tuple[str, int, str]] = {}
        tocam: set[str] = set()
        self._nos_que_tocam = tocam
        for uniq, caminho in vivos.items():
            morta = self._pontes.get(uniq)
            terminou = getattr(morta, "terminou_sozinha", None)
            if morta is not None and callable(terminou) and terminou() is True:
                self._pontes.pop(uniq, None)
                self._modo_da_ponte.pop(uniq, None)
                logger.info("som_ponte_terminou_sozinha", uniq=uniq, motivo=morta.motivo)
            endpoint = self._endpoint_de(uniq)
            endpoint_aberto = endpoint is not None and sink_esta_tocando(endpoint.nome)
            leva = bool(endpoint_aberto and GANHO.pct(uniq) > 0)
            leva_de[uniq] = leva
            self._leva_da_ponte = MappingProxyType({**self._leva_da_ponte, uniq: leva})
            som_toca = sink_esta_tocando(
                nome_do_sink(uniq), na_duvida=uniq in self._pontes
            )
            if som_toca:
                tocam.add(uniq)
            lendo = endpoint.nome if (endpoint_aberto and endpoint is not None) else ""
            frente_toca = self._a_frente_toca(lendo)
            if (
                lendo
                and caminho
                and not leva
                and not som_toca
                and not frente_toca
                and uniq not in self._pontes
            ):
                escutar[lendo] = (uniq, CANAIS_DA_HAPTICA, "ouvido-haptica")
            a_postos = not som_toca and not leva and not frente_toca
            self._anotar_o_silencio(uniq, a_postos)
            if a_postos:
                if self._a_ponte_calada_fica(uniq):
                    continue
                self._descer_ponte_ociosa(uniq)
                if not self._sobe_antes_do_som(uniq, len(vivos)):
                    self._dizer_por_que_sem_ponte(
                        uniq,
                        self._motivo_da_ponte_ociosa(uniq, endpoint, endpoint_aberto),
                    )
                    continue
            tipo = "som" if (som_toca or frente_toca or a_postos) else "haptica"
            espera_sinal = not a_postos and (o_jogo_manda or uniq in self._caiu_vazia)
            if espera_sinal and caminho and uniq not in self._pontes:
                abertos = {
                    **({nome_do_sink(uniq): (uniq, CANAIS_DO_ENCODER, "ouvido-som")}
                       if som_toca else {}),
                    **({lendo: (uniq, CANAIS_DA_HAPTICA, "ouvido-haptica")}
                       if lendo else {}),
                }
                escutar.update(abertos)
                if not frente_toca and not any(
                    self._o_no_tem_sinal(no) is True for no in abertos
                ):
                    self._dizer_por_que_sem_ponte(uniq, (
                        "no Nativo, a ponte espera sinal no som ou na vibração" if o_jogo_manda
                        else "o som e a vibração deste controle estão sem sinal"
                    ))
                    continue
            if uniq in self._pontes:
                lia = self._endpoint_da_ponte.get(uniq, "")
                if lia == lendo or self._trocar_a_haptica_da_ponte(uniq, lia, lendo):
                    self._modo_da_ponte[uniq] = tipo
                    continue
                anterior = self._pontes.pop(uniq)
                anterior.descer()
                if lia and lendo:
                    logger.info("som_ponte_troca_de_endpoint", uniq=uniq)
                elif lendo:
                    logger.info("som_ponte_ganha_a_haptica", uniq=uniq)
                else:
                    logger.info("som_ponte_solta_a_haptica", uniq=uniq)
            if not caminho:
                continue
            vaga: Any = None
            if governador is not None:
                from hefesto_dualsense4unix.daemon.subsystems.governador_do_radio import (
                    Recusa,
                )

                try:
                    vaga = governador.pedir_vaga(uniq, tipo)
                except Exception:
                    logger.warning(
                        "governador_pedido_de_vaga_falhou", uniq=uniq, modo=tipo, exc_info=True
                    )
                    vaga = None
                if isinstance(vaga, Recusa):
                    if not a_postos:
                        esperando.add((uniq, tipo))
                    self._dizer_por_que_sem_ponte(
                        uniq,
                        f"o governador do rádio recusou a vaga: {vaga.frase}"
                        if vaga.frase else None,
                    )
                    continue
            fonte, gravador, motivo = fonte_do_monitor_do_no(
                nome_do_sink(uniq), uniq=uniq, papel="som"
            )
            if fonte is None:
                if vaga is not None:
                    vaga.soltar("o som não teve fonte")
                if gravador is not None:
                    derrubar_leitor_de_pipe(gravador)
                self._a_ponte_recusou(uniq)
                logger.info("som_ponte_sem_fonte", uniq=uniq, motivo=motivo)
                self._dizer_por_que_sem_ponte(uniq, f"o som não teve fonte: {motivo}")
                continue
            fonte_h: Any = None
            gravador_h: Any = None
            if lendo:
                fonte_h, gravador_h, motivo_h = fonte_do_monitor_do_no(
                    lendo,
                    uniq=uniq,
                    papel="haptica",
                    canais=CANAIS_DA_HAPTICA,
                )
                if fonte_h is None:
                    if gravador_h is not None:
                        derrubar_leitor_de_pipe(gravador_h)
                    gravador_h = None
                    lendo = ""
                    logger.info("haptica_sem_fonte", uniq=uniq, motivo=motivo_h)
                    if not som_toca:
                        derrubar_leitor_de_pipe(gravador)
                        if vaga is not None:
                            vaga.soltar("a vibração não teve fonte")
                        self._descer_ponte_ociosa(uniq)
                        continue
                else:
                    fonte_h = espiar_a_haptica(
                        self._daemon, uniq, fonte_h, taxa=taxa_da_fonte("haptica"),
                        ganho=functools.partial(GANHO.fator, uniq),
                        vai=functools.partial(self._a_ponte_leva_a_haptica, uniq),
                    )
            ponte = PonteDeSomPorRadio(
                uniq=uniq,
                abrir_hidraw=functools.partial(self._abrir_hidraw, caminho),
                fonte_de_pcm=fonte,
                com_microfone=functools.partial(o_microfone_esta_no_ar, uniq),
                gravador=gravador,
                fonte_de_haptica=fonte_h,
                gravador_da_haptica=gravador_h,
                leva_a_haptica=functools.partial(self._a_ponte_leva_a_haptica, uniq),
                vaga=vaga,
                tipo=tipo,
                no_do_som=nome_do_sink(uniq),
                no_da_haptica=lendo,
                ganho_da_haptica=functools.partial(GANHO.fator, uniq),
                so_efeitos=functools.partial(self.so_efeitos, uniq),
                ao_sair_a_haptica=functools.partial(self._acordar_a_volta, "vibracao"),
                pede_vibracao=functools.partial(self._o_tocador_vibra, uniq),
            )
            if ponte.subir():
                if not self._guardar_se_no_ar(
                    functools.partial(self._pontes.__setitem__, uniq, ponte)
                ):
                    ponte.descer()
                    logger.info("som_ponte_tardia_derrubada", uniq=uniq)
                    continue
                self._modo_da_ponte[uniq] = tipo
                self._a_postos = self._a_postos | {uniq} if a_postos else self._a_postos - {uniq}
                self._vaga_da_ponte = MappingProxyType({**self._vaga_da_ponte, uniq: vaga})
                for no in [n for n, pedido in escutar.items() if pedido[0] == uniq]:
                    escutar.pop(no)
                self._endpoint_da_ponte = MappingProxyType({
                    **self._endpoint_da_ponte, uniq: lendo,
                })
                self._ponte_recusada.pop(uniq, None)
                self._recusas_seguidas = MappingProxyType(
                    {u: n for u, n in self._recusas_seguidas.items() if u != uniq}
                )
                self._caiu_vazia = self._caiu_vazia - {uniq}
                self._dizer_por_que_sem_ponte(uniq, None)
            else:
                ponte.descer()
                self._a_ponte_recusou(uniq)
                logger.info("som_ponte_nao_subiu", uniq=uniq, motivo=ponte.motivo)
                self._dizer_por_que_sem_ponte(uniq, f"a ponte não subiu: {ponte.motivo}")
        self._casar_os_ouvidos_do_radio(escutar)
        self._leva_da_ponte = MappingProxyType(leva_de)
        self._esperando_vaga = frozenset(esperando)
        self._caiu_vazia = frozenset(u for u in self._caiu_vazia if u in vivos)
        self._sem_ponte_porque = MappingProxyType(
            {u: m for u, m in self._sem_ponte_porque.items() if u in vivos}
        )
        self._vaga_da_ponte = MappingProxyType(
            {u: v for u, v in self._vaga_da_ponte.items() if u in self._pontes}
        )
        self._conferir_os_estalos()
        self._conferir_o_teste_da_haptica()
        self._dizer_a_haptica_aos_controles(controles)
        self._conferir_o_rumble()

    def _dizer_a_haptica_aos_controles(self, controles: list[Any]) -> None:
        definir = getattr(self._backend, "set_haptica_de_audio_for", None)
        from hefesto_dualsense4unix.integrations.alto_falante_bt import sinks_que_tocam

        caminhos: dict[str, tuple[str, str, str]] = {}
        for controle in controles:
            uniq = str(getattr(controle, "uniq", "") or "")
            chave = self._chave_do_rumble(uniq) if uniq else None
            marca = self._aparelho_de.get(chave) if chave is not None else None
            endpoint = self._endpoints.get(marca) if marca is not None else None
            nome = str(getattr(endpoint, "nome", "") or "")
            if chave is not None and marca is not None and nome:
                caminhos[uniq] = (chave, marca, nome)
        tocando: set[str] | None = set()
        if caminhos:
            try:
                tocando = sinks_que_tocam({n for _c, _m, n in caminhos.values()})
            except Exception:
                tocando = None
        if tocando is None:
            self._na_passagem = MappingProxyType({})
            return
        ativos = {
            uniq
            for uniq, (chave, marca, nome) in caminhos.items()
            if nome in tocando and self._a_haptica_chega_ao_controle(uniq, chave, marca, nome)
        }
        ativos -= self._os_que_ainda_passam(ativos)
        saem = self._com_haptica_de_audio - ativos
        entram = ativos - self._com_haptica_de_audio
        self._com_haptica_de_audio = frozenset(ativos)
        if saem and controles:
            self._conferir_o_rumble()
        for uniq in (*sorted(entram), *sorted(saem)):
            if not callable(definir):
                break
            try:
                definir(uniq, uniq in ativos)
            except Exception as exc:
                logger.debug("haptica_de_audio_nao_chegou_ao_controle", err=str(exc))

    def _os_que_ainda_passam(self, ativos: set[str]) -> set[str]:
        agora, desde = time.monotonic(), self._na_passagem
        self._na_passagem = MappingProxyType({
            u: max(desde.get(u, agora), self._o_som_da_vibracao_falhou_em(u))
            for u in ativos - self._com_haptica_de_audio
            if self._chave_do_rumble(u) in self._rumble_vivo
        })
        limite = agora - PASSAGEM_DOS_BYTES_PARA_O_SOM_S
        return {u for u, t in self._na_passagem.items() if t > limite}

    def _o_som_da_vibracao_falhou_em(self, uniq: str) -> float:
        tocador = self._tocadores.get(self._aparelho_de.get(self._chave_do_rumble(uniq) or "", ""))
        return float(getattr(tocador, "o_som_falhou_em", float("-inf")))

    def _a_haptica_chega_ao_controle(
        self, uniq: str, chave: str, marca: str, nome: str
    ) -> bool:
        cabo = self._cabo
        if cabo is not None:
            rota = cabo.aparelhos().get(marca)
            if rota is not None and getattr(rota, "dono", "") == chave:
                return cabo.leva_os_motores(marca) is True
        dono = uniq if uniq in self._pontes else chave
        ponte = self._pontes.get(dono)
        if ponte is None or not self._a_ponte_leva_a_haptica(dono):
            return False
        if self._endpoint_da_ponte.get(dono) != nome:
            return False
        de_pe = getattr(ponte, "esta_de_pe", None)
        saiu = getattr(ponte, "a_haptica_saiu", None)
        try:
            return callable(de_pe) and callable(saiu) and bool(de_pe()) and bool(saiu())
        except Exception:
            return False

    def _esquecer_a_espera(self, uniq: str) -> None:
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        alvo = norm_mac(uniq) or uniq.lower()
        self._esperando_vaga = frozenset(
            (u, m) for u, m in self._esperando_vaga if (norm_mac(u) or u.lower()) != alvo
        )
        self._acordar_a_volta()

    def _ouvir_o_ganho(self) -> None:
        if self._desfazer_o_aviso_do_ganho is None:
            self._desfazer_o_aviso_do_ganho = GANHO.avisar(
                functools.partial(self._acordar_a_volta, "ganho")
            )

    def _ouvir_as_portas(self) -> None:
        from hefesto_dualsense4unix.integrations.pad_usb import avisar_da_porta

        if self._desfazer_o_aviso_da_porta is None:
            self._desfazer_o_aviso_da_porta = avisar_da_porta(
                functools.partial(self._acordar_a_volta, "porta")
            )

    def _ouvir_os_assinantes_da_haptica(self) -> None:
        from hefesto_dualsense4unix.core.events import EventTopic

        registrar = getattr(getattr(self._daemon, "bus", None), "ao_mudar_os_assinantes", None)
        if callable(registrar) and self._desfazer_o_aviso is None:
            self._desfazer_o_aviso = registrar(
                EventTopic.JOGO_HAPTICA, functools.partial(self._acordar_a_volta, "assinante")
            )

    def _alguem_le_a_haptica(self) -> bool:
        from hefesto_dualsense4unix.core.events import EventTopic, tem_assinante

        olhado = self._olhado_em
        if olhado is not None and time.monotonic() - olhado < OLHAR_S:
            return True
        return tem_assinante(getattr(self._daemon, "bus", None), EventTopic.JOGO_HAPTICA)

    def _so_com_quem_le(self, ouvir: dict[str, str]) -> dict[str, str]:
        return dict(ouvir) if ouvir and self._alguem_le_a_haptica() else {}

    def _o_sinal_mudou(self, no: str = "") -> None:
        placas = {str(getattr(o, "placa", "") or "") for o in self._ouvidos_das_placas.values()}
        if no and no in placas:
            return
        self._acordar_a_volta("sinal")

    def _ouvir_a_troca_do_perfil(self) -> None:
        if self._daemon is None or self._desfazer_o_aviso_do_perfil is not None:
            return
        from hefesto_dualsense4unix.daemon.caderno_do_tique import avisar_quem_espera

        self._desfazer_o_aviso_do_perfil = avisar_quem_espera(
            self._daemon, "alto_falante.perfil", self.o_perfil_mudou,
            lambda: getattr(self._store, "active_profile", None))

    def o_perfil_mudou(self) -> None:
        self._acordar_a_volta("perfil")

    def retratar(self, alvos: Any = None) -> None:
        self._fontes_do_perfil()
        if alvos is None:
            alvos = self.alvos(list(self._fonte()))
        self._no_radio = frozenset(self.controles_no_radio(alvos))

    def _acordar_a_volta(self, _por_quem: str = "") -> None:
        self._volta_pedida = True
        acordar = getattr(self, "_acordar", None)
        if acordar is not None:
            acordar.set()

    def _o_no_tem_sinal(self, nome: str) -> bool | None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import OUVIDO

        try:
            return OUVIDO.tem_sinal(nome)
        except Exception:
            logger.debug("som_ouvido_ilegivel", no=nome, exc_info=True)
            return None

    def _a_frente_toca(self, endpoint: str) -> bool:
        if not endpoint:
            return False
        from hefesto_dualsense4unix.integrations.alto_falante_bt import no_da_frente

        return self._o_no_tem_sinal(no_da_frente(endpoint)) is True

    def _a_ponte_leva_a_haptica(self, uniq: str) -> bool:
        return self._leva_da_ponte.get(uniq) is True

    def _as_pontes_soltam(self, no: str) -> bool:
        leem = [u for u in self._pontes if self._endpoint_da_ponte.get(u) == no]
        return all(self._trocar_a_haptica_da_ponte(u, no, "") for u in leem)

    def _trocar_a_haptica_da_ponte(self, uniq: str, lia: str, lendo: str) -> bool:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            CANAIS_DA_HAPTICA,
            fonte_do_monitor_do_no,
            taxa_da_fonte,
        )
        from hefesto_dualsense4unix.integrations.envelope_da_haptica import espiar_a_haptica
        from hefesto_dualsense4unix.integrations.filho_de_som import (
            derrubar_leitor_de_pipe,
        )

        trocar = getattr(self._pontes.get(uniq), "trocar_a_haptica", None)
        if not callable(trocar):
            return False
        fonte: Any = None
        gravador: Any = None
        if lendo:
            fonte, gravador, motivo = fonte_do_monitor_do_no(
                lendo, uniq=uniq, papel="haptica", canais=CANAIS_DA_HAPTICA
            )
            if fonte is None:
                if gravador is not None:
                    derrubar_leitor_de_pipe(gravador)
                logger.info("haptica_sem_fonte", uniq=uniq, motivo=motivo)
                return True
            fonte = espiar_a_haptica(
                self._daemon, uniq, fonte, taxa=taxa_da_fonte("haptica"),
                ganho=functools.partial(GANHO.fator, uniq),
                vai=functools.partial(self._a_ponte_leva_a_haptica, uniq),
            )
        if not trocar(fonte=fonte, gravador=gravador, no=lendo):
            if gravador is not None:
                derrubar_leitor_de_pipe(gravador)
            return False
        self._endpoint_da_ponte = MappingProxyType({**self._endpoint_da_ponte, uniq: lendo})
        if lia and lendo:
            logger.info("som_ponte_troca_de_endpoint", uniq=uniq, de_pe=True)
        elif lendo:
            logger.info("som_ponte_ganha_a_haptica", uniq=uniq, de_pe=True)
        else:
            logger.info("som_ponte_solta_a_haptica", uniq=uniq, de_pe=True)
        return True

    def _a_ponte_calada_fica(self, uniq: str) -> bool:
        if uniq not in self._pontes or self._esperando_vaga:
            return False
        if self._modo_da_ponte.get(uniq) != "som":
            lia = self._endpoint_da_ponte.get(uniq, "")
            if not self._e_a_saida_escolhida(uniq) or (
                lia and not self._trocar_a_haptica_da_ponte(uniq, lia, "")
            ):
                return False
            self._modo_da_ponte[uniq] = "som"
        if self._e_a_saida_escolhida(uniq):
            return not self._o_no_vai_renascer(uniq)
        levou = getattr(self._pontes[uniq], "levou_algo", None)
        return callable(levou) and levou() is True

    def _e_a_saida_escolhida(self, uniq: str) -> bool:
        return _uniq_de_perfil(uniq) in self._pc_inteiro_no_controle

    def _o_no_vai_renascer(self, uniq: str) -> bool:
        if uniq in self._ponte_recusada:
            return False
        vai = getattr(self._gerenciador, "vai_republicar", None)
        return callable(vai) and vai(uniq) is True

    def _a_ponte_acabou_de_calar(self, uniq: str) -> bool:
        if uniq not in self._pontes or not self._e_a_saida_escolhida(uniq):
            return False
        agora = self._relogio()
        return bool(agora - self._calada_desde.get(uniq, agora) < SILENCIO_ANTES_DO_NOME_S)

    def _anotar_o_silencio(self, uniq: str, calada: bool) -> None:
        desde = {u: t for u, t in self._calada_desde.items() if u != uniq}
        if calada and uniq in self._pontes:
            desde[uniq] = self._calada_desde.get(uniq, self._relogio())
        self._calada_desde = MappingProxyType(desde)

    def _chamar_a_ponte_do_no_novo(self, gerenciador: Any, _alvos: Any) -> None:
        vistos, nos = self._nos_vistos, dict(getattr(gerenciador, "nos", {}) or {})
        self._nos_vistos = MappingProxyType(nos)
        if any(
            vistos.get(u) is not no and u in self._no_radio and self._e_a_saida_escolhida(u)
            for u, no in nos.items()
        ):
            self._acordar_a_volta("no_novo")

    def _a_ponte_recusou(self, uniq: str) -> None:
        self._ponte_recusada[uniq] = time.monotonic()
        self._recusas_seguidas = MappingProxyType(
            {**self._recusas_seguidas, uniq: self._recusas_seguidas.get(uniq, 0) + 1}
        )

    def _a_ociosa_tenta_em(self, uniq: str, recusada: float) -> float:
        dobras = min(max(self._recusas_seguidas.get(uniq, 1), 1) - 1, 5)
        return recusada + min(RECUSA_DA_PONTE_S, RECUO_DA_PONTE_OCIOSA_S * float(2**dobras))

    def _sobe_antes_do_som(self, uniq: str, no_radio: int) -> bool:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            fluxos_por_sink,
            nome_do_sink,
        )

        if not self._e_a_saida_escolhida(uniq) or self._esperando_vaga:
            return False
        recusada = self._ponte_recusada.get(uniq)
        if recusada is not None and time.monotonic() < self._a_ociosa_tenta_em(uniq, recusada):
            return False
        if self._o_no_vai_renascer(uniq) or not self._ha_como_subir_a_ponte():
            return False
        tetos = self.governador.tetos() if self.governador is not None else {}
        if tetos and no_radio > min(tetos.values()):
            return False
        no = nome_do_sink(uniq)
        return no in (fluxos_por_sink([no]) or {})

    @staticmethod
    def _motivo_da_ponte_ociosa(uniq: str, endpoint: Any, endpoint_aberto: bool) -> str:
        if endpoint is None:
            return "o controle ainda não tem endpoint de vibração"
        if not endpoint_aberto:
            return "nada tocando neste controle agora"
        if GANHO.pct(uniq) <= 0:
            return "a vibração deste controle está em 0"
        return "o som e a vibração deste controle estão sem sinal"

    def _dizer_por_que_sem_ponte(self, uniq: str, motivo: str | None) -> None:
        antes = self._sem_ponte_porque.get(uniq)
        if motivo == antes:
            return
        resto = {u: m for u, m in self._sem_ponte_porque.items() if u != uniq}
        self._sem_ponte_porque = MappingProxyType(
            resto if motivo is None else {**resto, uniq: motivo}
        )
        if motivo is not None:
            logger.info("som_radio_sem_ponte", uniq=uniq, motivo=motivo)

    def _descer_ponte_ociosa(self, uniq: str) -> None:
        ponte = self._pontes.pop(uniq, None)
        self._modo_da_ponte.pop(uniq, None)
        if ponte is not None:
            ponte.descer()
            levou = getattr(ponte, "levou_algo", None)
            if uniq not in self._a_postos and callable(levou) and levou() is False:
                self._caiu_vazia = self._caiu_vazia | {uniq}
            logger.info("som_ponte_ociosa_descida", uniq=uniq)

    def _abrir_hidraw(self, caminho: str) -> int | None:
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            abrir_hidraw,
        )

        try:
            return abrir_hidraw(caminho, escrita=True).fd
        except Exception:
            logger.debug("som_hidraw_nao_abriu", caminho=caminho, exc_info=True)
            return None

    async def start(self, ctx: DaemonContext) -> None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            registrar_dizedor_da_fonte,
        )

        self._backend = getattr(ctx, "controller", None)
        if self._thread is not None and self._thread.is_alive():
            return
        self._partida = self._relogio()
        self._instalar_o_numerador()
        self._store = getattr(ctx, "store", None)
        self._gerenciador = self._gerenciador_injetado or self._gerenciador_de_nos()
        abrir = getattr(self._gerenciador, "abrir", None)
        if callable(abrir):
            abrir()
        self._dizedor_anterior = registrar_dizedor_da_fonte(self._fonte_do_controle)
        self._ouvir_a_troca_do_perfil()
        if self.governador is None:
            try:
                if self._governador_injetado is not None:
                    self.governador = self._governador_injetado
                else:
                    from hefesto_dualsense4unix.daemon.subsystems.governador_do_radio import (
                        GovernadorDoRadio,
                    )

                    self.governador = GovernadorDoRadio.de_producao(
                        controles_no_radio=self.controles_no_radio)
                self.governador.ao_autorizar = self._esquecer_a_espera
                self.governador.iniciar()
            except Exception:
                logger.warning("governador_do_radio_nao_subiu", exc_info=True)
                self.governador = None
        self._parar.clear()
        self._acordar.clear()
        self._ouvir_o_ganho()
        self._ouvir_as_portas()
        self._ouvir_os_assinantes_da_haptica()
        self._ouvinte = threading.Thread(
            target=self._ouvir_o_retrato, name="hefesto-som-fluxos", daemon=True
        )
        self._ouvinte.start()
        self._thread = threading.Thread(
            target=self._loop, name="hefesto-som-sup", daemon=True
        )
        self._thread.start()
        self._vigia = threading.Thread(
            target=self._vigiar_em_laco, name="hefesto-som-vigia", daemon=True
        )
        self._vigia.start()
        logger.info("som_subsystem_iniciado")

    async def stop(self) -> None:
        with self._porta:
            self._parar.set()
        desfazer, self._desfazer_o_aviso = self._desfazer_o_aviso, None
        if desfazer is not None:
            desfazer()
        sem_o_perfil, self._desfazer_o_aviso_do_perfil = self._desfazer_o_aviso_do_perfil, None
        if sem_o_perfil is not None:
            sem_o_perfil()
        sem_o_ganho, self._desfazer_o_aviso_do_ganho = self._desfazer_o_aviso_do_ganho, None
        if sem_o_ganho is not None:
            sem_o_ganho()
        sem_a_porta, self._desfazer_o_aviso_da_porta = self._desfazer_o_aviso_da_porta, None
        if sem_a_porta is not None:
            sem_a_porta()
        fechar = getattr(self._gerenciador, "fechar", None)
        if callable(fechar):
            with contextlib.suppress(Exception):
                fechar()
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        self._acordar.set()
        RETRATO.acordar()
        thread, ouvinte, vigia = self._thread, self._ouvinte, self._vigia
        self._thread = self._ouvinte = self._vigia = None
        for fio in (thread, ouvinte, vigia):
            if fio is not None:
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(fio.join, ESPERA_DA_VOLTA_S)
        pontes = list(self._pontes.items())
        if pontes:
            await asyncio.gather(
                *(asyncio.to_thread(ponte.descer) for _uniq, ponte in pontes),
                return_exceptions=True,
            )
        for uniq, _ponte in pontes:
            self._pontes.pop(uniq, None)
        tocadores = [*self._tocadores.values(), *self._estalos.values()]
        self._tocadores = MappingProxyType({})
        self._estalos = MappingProxyType({})
        self._rumble_vivo = MappingProxyType({})
        if tocadores:
            await asyncio.gather(
                *(asyncio.to_thread(t.parar) for t in tocadores), return_exceptions=True
            )
        for som in (self._cabo, self._escuta_dos_motores):
            if som is not None:
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(som.parar)
        ouvidos = [*self._ouvidos_das_placas.values(), *self._ouvidos_do_radio.values()]
        self._ouvidos_das_placas = MappingProxyType({})
        self._ouvidos_do_radio = MappingProxyType({})
        if ouvidos:
            await asyncio.gather(
                *(asyncio.to_thread(o.descer) for o in ouvidos), return_exceptions=True
            )
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            devolver_as_placas,
            fim_do_orcamento_do_stop,
            no_orcamento_do_stop,
            registrar_dizedor_da_fonte,
        )

        fim = fim_do_orcamento_do_stop()
        try:
            await asyncio.to_thread(no_orcamento_do_stop, fim, devolver_as_placas)
        except Exception as exc:
            logger.warning("som_placas_nao_devolvidas", err=str(exc))
        governador, self.governador = self.governador, None
        if governador is not None:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(governador.parar)
        gerenciador = self._gerenciador
        if gerenciador is not None:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(no_orcamento_do_stop, fim, gerenciador.parar)

        self._gerenciador = None
        self._desinstalar_o_numerador()
        registrar_dizedor_da_fonte(self._dizedor_anterior)
        self._dizedor_anterior = None
        self._dizer_a_haptica_aos_controles([])
        self._backend = None
        logger.info("som_subsystem_parado")


    def _instalar_o_numerador(self) -> None:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            registrar_numerador_de_assento,
        )

        anterior = registrar_numerador_de_assento(self.numero_do_assento)
        if anterior is not None:
            registrar_numerador_de_assento(anterior)
            self._numerador_anterior = Ellipsis
            return
        self._numerador_anterior = anterior

    def _desinstalar_o_numerador(self) -> None:
        if self._numerador_anterior is Ellipsis:
            return
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            registrar_numerador_de_assento,
        )

        with contextlib.suppress(Exception):
            registrar_numerador_de_assento(self._numerador_anterior)
        self._numerador_anterior = Ellipsis


    def _loop(self) -> None:
        gerenciador = self._gerenciador
        if gerenciador is None:
            return
        while not self._parar.is_set():
            with self._passos_da_volta().isolado("som.retrato"):
                self._fontes_do_perfil()
            if (
                self._pela_rede
                and self._assinatura == self._assinatura_da_volta(gerenciador)
                and not self._ha_nome_a_trocar(gerenciador)
            ):
                self._contar("som.volta.puladas")
            else:
                from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

                self._marca_da_volta = RETRATO.marca(_O_QUE_ACORDA_A_VOLTA)
                self._comeco_da_volta = time.monotonic()
                self._esperam_o_gadget = frozenset()
                with self._passos_da_volta().isolado("som.volta"):
                    self._reconciliar(gerenciador)
                self._contar("som.volta.voltas")
                self._fim_da_volta = time.monotonic()
                self._assinatura = self._assinatura_da_volta(gerenciador)
            if self._esperar_a_mesa_do_som(gerenciador):
                return

    def _ha_nome_a_trocar(self, gerenciador: Any) -> bool:
        espera: Any = getattr(gerenciador, "o_nome_espera", None)
        nos = list(getattr(gerenciador, "nos", {}) or {}) if callable(espera) else []
        velhos = [getattr(e, "rotulo_envelheceu", None) for e in list(self._endpoints.values())]
        return any(espera(u) is True for u in nos) or any(
            callable(velho) and velho() is True for velho in velhos)

    def _contar(self, contador: str) -> None:
        bump = getattr(self._store, "bump", None)
        if callable(bump):
            bump(contador)

    def _assinatura_da_volta(self, gerenciador: Any) -> tuple[Any, ...] | None:
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        if not RETRATO.vivo:
            return None
        try:
            controles = tuple(
                sorted(
                    (str(getattr(c, "uniq", "") or ""), str(getattr(c, "transporte", "") or ""),
                     str(getattr(c, "caminho", "") or ""))
                    for c in self._fonte()
                )
            )
        except Exception:
            logger.debug("som_assinatura_ilegivel", exc_info=True)
            return None
        return (
            RETRATO.marca(_O_QUE_A_VOLTA_OUVE),
            controles,
            self._as_placas_de_agora(),
            self._o_que_segue_de_pe(gerenciador),
        )

    def _o_que_segue_de_pe(self, gerenciador: Any) -> frozenset[str]:
        grupos: dict[str, Mapping[str, Any]] = {
            "ponte": dict(self._pontes),
            "placa": self._ouvidos_das_placas,
            "radio": self._ouvidos_do_radio,
            "no": dict(getattr(gerenciador, "nos", {}) or {}),
        }
        return frozenset(
            f"{grupo}:{chave}"
            for grupo, coisas in grupos.items()
            for chave, coisa in list(coisas.items())
            if _de_pe(coisa)
        )

    def _a_ancora_ou_ate_quando(self, uniq: str) -> tuple[str | None, float | None]:
        from hefesto_dualsense4unix.integrations.pad_usb import a_ancora_ou_a_espera

        return a_ancora_ou_a_espera(uniq, agora=self._relogio(), partida=self._partida)

    def _proximo_prazo(self, gerenciador: Any) -> float | None:
        from hefesto_dualsense4unix.daemon.subsystems.rumble import TETO_DO_RUMBLE_FIXADO_S
        from hefesto_dualsense4unix.integrations import dualsense_bt_audio

        recusadas = dict(getattr(self, "_ponte_recusada", {}))
        prazos = [t + RECUSA_DA_PONTE_S for t in recusadas.values()]
        prazos += [
            self._a_ociosa_tenta_em(u, t)
            for u, t in recusadas.items()
            if self._e_a_saida_escolhida(u)
        ]
        o_nome_espera = getattr(gerenciador, "o_nome_espera", None)
        prazos += [
            t + SILENCIO_ANTES_DO_NOME_S
            for u, t in self._calada_desde.items()
            if callable(o_nome_espera) and self._e_a_saida_escolhida(u) and o_nome_espera(u) is True
        ]
        recuos = list(getattr(self, "_ouvido_sem_fonte", {}).values())
        prazos += [q + RECUO_DO_OUVIDO_SEM_FONTE_S for _u, q in recuos]
        prazos += [t + TETO_DO_RUMBLE_FIXADO_S for t in list(self._teste_da_haptica.values())]
        assentando = list(getattr(self, "_rotulo_velho_desde", {}).values())
        prazos += [t + ASSENTO_ASSENTA_S for t in assentando]
        if self._a_confirmar:
            prazos.append(self._fim_da_volta + CONFIRMA_A_SAIDA_S)
        olhado = self._olhado_em
        if self._ouvidos_das_placas and olhado is not None:
            prazos.append(olhado + OLHAR_S)
        try:
            falta = float(dualsense_bt_audio.PACTL.falta_s())
            declarar = getattr(gerenciador, "prazo", None)
            declarado = declarar() if callable(declarar) else None
        except Exception:
            logger.debug("som_prazo_ilegivel", exc_info=True)
            falta, declarado = 0.0, None
        if falta > 0:
            prazos.append(time.monotonic() + falta)
        if declarado is not None:
            prazos.append(float(declarado))
        futuros = [p for p in prazos if p > self._fim_da_volta]
        futuros += [
            p for u, t in self._na_passagem.items() if u not in self._com_haptica_de_audio
            and (p := t + PASSAGEM_DOS_BYTES_PARA_O_SOM_S) > self._comeco_da_volta
        ]
        for uniq in self._esperam_o_gadget:
            _interface, ate = self._a_ancora_ou_ate_quando(uniq)
            futuros.append(time.monotonic() if ate is None else ate)
        return min(futuros) if futuros else None

    def _ouvir_o_retrato(self) -> None:
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        marca = RETRATO.marca(_O_QUE_A_VOLTA_OUVE)
        while not self._parar.is_set():
            nova = RETRATO.esperar(marca, RECONCILIA_S, _O_QUE_A_VOLTA_OUVE)
            if nova != marca:
                marca = nova
                self._acordar.set()

    def _esperar_a_mesa_do_som(self, gerenciador: Any) -> bool:
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        self._pela_rede = False
        rede = time.monotonic() + RECONCILIA_S
        acordar = self._acordar
        while True:
            prazo = self._proximo_prazo(gerenciador)
            limite = rede if prazo is None else min(rede, prazo)
            falta = limite - time.monotonic()
            if falta <= 0:
                self._pela_rede = limite == rede
                return False
            avisado = acordar.wait(falta)
            if self._parar.is_set() or gerenciador.dormir(0.0):
                return True
            if not avisado:
                continue
            acordar.clear()
            if self._volta_pedida:
                self._volta_pedida = False
                return False
            marca = self._marca_da_volta
            if marca is not None and RETRATO.marca(_O_QUE_ACORDA_A_VOLTA) != marca:
                return False
            if self._a_mesa_do_som_mudou() or self._as_placas_mudaram():
                return False
            self._ver_quem_toca_nos_endpoints()

    def _o_que_a_mesa_do_som_diz(self) -> frozenset[str] | None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            nome_do_sink,
            sinks_que_tocam,
        )

        nomes = [str(getattr(ep, "nome", "") or "") for ep in self._endpoints.values()]
        nomes += [nome_do_sink(u) for u in self._no_radio]
        nomes = [n for n in nomes if n]
        if not nomes:
            return frozenset()
        try:
            tocando = sinks_que_tocam(nomes)
        except Exception as exc:
            logger.debug("som_mesa_ilegivel_no_retrato", err=str(exc))
            return None
        return None if tocando is None else frozenset(tocando)

    @staticmethod
    def _as_placas_de_agora() -> frozenset[str] | None:
        from hefesto_dualsense4unix.integrations import retrato_do_som
        from hefesto_dualsense4unix.integrations.fontes_de_captura import sinks_dualsense

        saida = retrato_do_som.responder(["pactl", "list", "sinks", "short"])
        return frozenset(sinks_dualsense(saida)) if isinstance(saida, str) else None

    def _as_placas_mudaram(self) -> bool:
        agora = self._as_placas_de_agora()
        if agora is None or agora == self._placas_vistas:
            return False
        logger.debug("som_volta_acordada_pela_placa", agora=len(agora))
        return True

    def _a_mesa_do_som_mudou(self) -> bool:
        agora = self._o_que_a_mesa_do_som_diz()
        if agora is None:
            return False
        if agora == self._o_que_a_volta_viu:
            return False
        logger.debug(
            "som_volta_acordada_pelo_fluxo",
            antes=len(self._o_que_a_volta_viu or ()),
            agora=len(agora),
        )
        return True

    def _passos_da_volta(self) -> Any:
        if self._passos is None:
            from hefesto_dualsense4unix.daemon.lifecycle import _PassosDoLaco
            from hefesto_dualsense4unix.daemon.state_store import StateStore

            self._passos = _PassosDoLaco(self._store if self._store is not None else StateStore())
        return self._passos

    def _marcar_os_do_radio(self, alvos: Any) -> None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import marcar_o_radio_junto
        from hefesto_dualsense4unix.integrations.audio_control import volume_guardado_do_controle

        self.retratar(alvos)
        marcar_o_radio_junto(any(volume_guardado_do_controle(u) != 0 for u in self._no_radio))

    def controles_no_radio(self, alvos: Any = None) -> list[str]:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import e_radio

        if alvos is None and _so_o_guardado():
            return sorted(self._no_radio)
        if alvos is None:
            alvos = self.alvos(list(self._fonte()))
        return [
            uniq
            for c in alvos
            if (uniq := str(getattr(c, "uniq", "") or ""))
            and e_radio(str(getattr(c, "transporte", "") or ""))
        ]

    def _anotar_o_que_a_volta_viu(self, _alvos: Any) -> None:
        self._o_que_a_volta_viu = self._o_que_a_mesa_do_som_diz()

    def _anotar_as_placas(self, _alvos: Any) -> None:
        self._placas_vistas = self._as_placas_de_agora()

    def _anotar_o_pc_inteiro(self, alvos: Any) -> None:
        self._pc_inteiro_no_controle = self._quem_pediu_o_pc_inteiro(alvos)

    def _rota_de_saida(self) -> Any:
        if self._rota_de_saida_injetada is not None:
            return self._rota_de_saida_injetada
        from hefesto_dualsense4unix.app.audio_saida import RotaDeSaida

        return RotaDeSaida()

    def _cuidar_da_saida_padrao(self, gerenciador: Any, alvos: list[Any]) -> None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        na_lista = {str(getattr(c, "uniq", "") or "") for c in alvos}
        sem_rota = {u for u in gerenciador.nos if u not in na_lista} | {
            u for u in self._no_radio
            if u in na_lista and u in self._nos_que_tocam
            and not any(_mesmo_controle(u, p) for p in self._pontes)
        }
        confirmados = sem_rota & self._sem_rota_antes
        self._a_confirmar = frozenset(sem_rota - self._sem_rota_antes)
        self._sem_rota_antes = frozenset(sem_rota)
        if not confirmados and not self._saida_devolvida:
            return
        rota = self._rota_de_saida()
        for uniq in sorted(confirmados - set(self._saida_devolvida)):
            devolvida = rota.devolver_a_saida_de_um_no(nome_do_sink(uniq))
            if devolvida:
                self._saida_devolvida[uniq] = (devolvida, uniq not in na_lista)
                logger.info("som_saida_devolvida", saida=devolvida)
        for uniq, (devolvida, saiu) in list(self._saida_devolvida.items()):
            if uniq not in na_lista:
                self._saida_devolvida[uniq] = (devolvida, True)
                continue
            com_ponte = any(_mesmo_controle(uniq, p) for p in self._pontes)
            if uniq in sem_rota or not (saiu or com_ponte):
                continue
            del self._saida_devolvida[uniq]
            if rota.repor_no_controle(nome_do_sink(uniq), devolvida):
                logger.info("som_saida_reposta_no_controle")

    _ler_o_grafo_injetado: Callable[[], str | None] | None = None
    _vigia: threading.Thread | None = None
    _sobras_vistas: frozenset[Any] = frozenset()
    _sobras_acusadas: frozenset[Any] = frozenset()
    ultimo_veredito: Any = None

    def _o_grafo(self) -> str | None:
        if self._ler_o_grafo_injetado is not None:
            return self._ler_o_grafo_injetado()
        from hefesto_dualsense4unix.integrations.retrato_do_som import ler_o_pw_dump

        return ler_o_pw_dump()

    def _o_no_do_hefesto_nao_fica_padrao(self, _alvos: Any) -> None:
        from hefesto_dualsense4unix.integrations import alto_falante_bt as som
        from hefesto_dualsense4unix.integrations import retrato_do_som
        from hefesto_dualsense4unix.integrations.fontes_de_captura import sinks_dualsense

        padrao = retrato_do_som.responder(["pactl", "get-default-sink"])
        if not isinstance(padrao, str):
            return
        self._prender_o_que_o_eleito_soltou(padrao.strip())
        if not som.so_vira_padrao_por_escolha(padrao.strip()):
            return
        veredito = som.julgar_o_grafo(self._o_grafo(), {})
        if veredito is None or not veredito.padrao_eleito_sozinho:
            if veredito is not None:
                self._eleitos.pop(veredito.escolhido, None)
            return
        self._eleitos.setdefault(veredito.padrao, self._ja_seguiam)
        curtos = retrato_do_som.responder(["pactl", "list", "sinks", "short"])
        curtos = curtos if isinstance(curtos, str) else ""
        destino = som.tirar_o_hefesto_do_padrao(
            veredito, som.historico_das_saidas(), sinks_dualsense(curtos)
        )
        if destino:
            self._contar("som.grafo.padrao_devolvido")
            self._prender_o_que_o_eleito_soltou(destino)

    def _prender_o_que_o_eleito_soltou(self, padrao: str) -> None:
        from hefesto_dualsense4unix.integrations import alto_falante_bt as som
        from hefesto_dualsense4unix.integrations import retrato_do_som

        if not self._eleitos.keys() - {padrao}:
            return
        curtos = str(retrato_do_som.responder(["pactl", "list", "sinks", "short"]))
        prontos = {no for no in self._eleitos if no != padrao and f"\t{no}\t" in curtos}
        veredito = som.julgar_o_grafo(self._o_grafo(), {}) if prontos else None
        if veredito is None or veredito.padrao in prontos:
            return
        for fluxo, no in veredito.soltos:
            if no in prontos and (fluxo, no) not in self._eleitos[no]:
                som._rodar(som.argv_de_prender_de_novo(fluxo))
                logger.info("som_do_controle_preso_de_novo", fluxo=fluxo, no=no)
        for no in prontos:
            del self._eleitos[no]

    def _modulos_pedidos(self) -> dict[str, str]:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import modulos_pedidos_do_no

        pedidos: dict[str, str] = {}
        for no in list(dict(getattr(self._gerenciador, "nos", {}) or {}).values()):
            pedidos.update(modulos_pedidos_do_no(no))
        return pedidos

    def vigiar_o_grafo(self) -> Any:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import julgar_o_grafo

        veredito = julgar_o_grafo(self._o_grafo(), self._modulos_pedidos())
        if veredito is None:
            return None
        self.ultimo_veredito = veredito
        if not (veredito.padrao_eleito_sozinho or self._eleitos):
            self._ja_seguiam = frozenset(veredito.soltos)
        agora = frozenset(veredito.sobras)
        confirmadas = agora & self._sobras_vistas
        self._sobras_vistas = agora
        for sobra in sorted(confirmadas - self._sobras_acusadas, key=lambda s: (s.ate, s.de)):
            logger.warning("som_ligacao_sem_dono", de=sobra.de, ate=sobra.ate)
            self._contar("som.grafo.sobras")
        for saiu in sorted(self._sobras_acusadas - agora, key=lambda s: (s.ate, s.de)):
            logger.info("som_ligacao_sem_dono_saiu", de=saiu.de, ate=saiu.ate)
        self._sobras_acusadas = (self._sobras_acusadas & agora) | confirmadas
        if veredito.padrao_eleito_sozinho:
            logger.info(
                "som_padrao_eleito_sem_escolha", no=veredito.padrao,
                escolhido=veredito.escolhido or None,
            )
        return veredito

    def _vigiar_em_laco(self) -> None:
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        marca: int | None = None
        lida = time.monotonic()
        while not self._parar.wait(VIGIA_DO_GRAFO_S):
            with self._passos_da_volta().isolado("som.retrato"):
                self._fontes_do_perfil()
            nova = RETRATO.marca(_O_QUE_O_VIGIA_OUVE) if RETRATO.vivo else None
            em_dia = time.monotonic() - lida < TETO_DO_VIGIA_S
            if nova is not None and nova == marca and not self._sobras_vistas and em_dia:
                continue
            marca, lida = nova, time.monotonic()
            with self._passos_da_volta().isolado("som.vigia"):
                self.vigiar_o_grafo()

    def _reconciliar(self, gerenciador: Any) -> None:
        passos = self._passos_da_volta()
        alvos = None
        with passos.isolado("som.alvos"):
            alvos = self.alvos(list(self._fonte()))
        if alvos is None:
            return
        for nome, passo in (
            ("no_radio", self._marcar_os_do_radio),
            ("mesa_do_som", self._anotar_o_que_a_volta_viu),
            ("placas", self._anotar_as_placas),
            ("pc_inteiro", self._anotar_o_pc_inteiro),
            ("pontes", self._casar_as_pontes),
            ("nos", gerenciador.reconciliar),
            ("no_novo", functools.partial(self._chamar_a_ponte_do_no_novo, gerenciador)),
            ("saida_padrao", functools.partial(self._cuidar_da_saida_padrao, gerenciador)),
            ("padrao_sem_o_hefesto", self._o_no_do_hefesto_nao_fica_padrao),
        ):
            with passos.isolado(f"som.{nome}"):
                passo(alvos)


VIGIA_DO_GRAFO_S = 10.0

ASSENTO_ASSENTA_S = 3.0

PRAZO_DA_TROCA_PELA_TELA_S = 10.0
"""O intervalo do vigia, fora do tique e da volta: lê quando o retrato mudou, há sobra, ou a cada
:data:`TETO_DO_VIGIA_S` (o ``pw-link`` só dá evento de cliente, que o retrato não vê; medido)."""

TETO_DO_VIGIA_S = 60.0

_O_QUE_O_VIGIA_OUVE: tuple[str, ...] = (
    "sinks", "sources", "sink-inputs", "source-outputs", "modules", "server",
)


__all__ = [
    "RECONCILIA_S",
    "AltoFalanteSubsystem",
    "ControleNaLista",
    "GerenciadorDeNosDeSom",
    "controles_na_lista",
]
