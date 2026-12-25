from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import time
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from typing import Any, Protocol, cast

from hefesto_dualsense4unix.daemon.caderno_do_tique import (
    a_resposta_chegou,
    avisar_quem_espera,
    no_caderno,
)
from hefesto_dualsense4unix.daemon.passos_do_laco import passos_do_daemon
from hefesto_dualsense4unix.daemon.subsystems.chegada import segurando_a_luz
from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import (
    CANAL_LUZ,
    controles_do_daemon,
    decidir,
    estado_do_controle,
    estilo_ativo,
    extensoes_vivas_do,
    ha_jogo,
    motor_do,
    quem_esta_na_mesa,
)
from hefesto_dualsense4unix.profiles.efeitos_de_luz import (
    BASES_COM_LUZINHAS,
    BASES_DE_DADO_VIVO,
    BASES_DO_RELOGIO_COMUM,
    RITMO_DA_BATERIA,
    TETO_DO_PISCAR_HZ,
    BrilhoDoAcende,
    Entrada,
    EstadoDaMao,
    Estrelas,
    Ondulacao,
    Quadro,
    amplitude_da_mare,
    bateria_acabando,
    cor_no_instante,
    estado_da_mao,
    frequencia_do_piscar_hz,
    luzinhas_no_instante,
    periodo_do_arco_iris_s,
    periodo_do_respirar_s,
)
from hefesto_dualsense4unix.profiles.schema import (
    EfeitoDaLuz,
    LedsConfig,
    Profile,
    controles_em_economia,
    da_extensao_viva,
    economia_da_mesa,
    economia_vale,
    ler_o_efeito_da_luz,
    secao_calada,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RGB = tuple[int, int, int]
LeitorDaMao = Callable[[str, str], Entrada]
EscritorDoQuadro = Callable[[str, RGB, tuple[bool, bool, bool, bool, bool] | None], object]


class FonteDoSom(Protocol):
    def abrir(self) -> None: ...

    def fechar(self) -> None: ...

    def nivel(self) -> tuple[float, float] | None:
        ...


QUADROS_POR_SEGUNDO_MAXIMO = 30
INTERVALO_MINIMO = 1.0 / QUADROS_POR_SEGUNDO_MAXIMO
INTERVALO_DO_LACO_S = INTERVALO_MINIMO
RELEITURA_DO_PLANO_S = 0.5
PORTA_DA_LUZ = "perfil da luz"
RELEITURA_DA_CARGA_S = 2.0
REACAO_ACENDE = "acende"
REACAO_BATERIA = "bateria"
BASES_QUE_RESPIRAM = frozenset({"respirar"})
VelocidadeDoRespirar = Callable[[int], float]


@dataclass(frozen=True)
class PlanoDoControle:
    efeito: EfeitoDaLuz
    brilho: float
    posicao: int = 0
    semente: int = 0
    amplitude: float = 1.0


def _semente_do_controle(uniq: str) -> int:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    return zlib.crc32((norm_mac(uniq) or uniq).encode())


def _leds_do_controle(perfil: Profile, uniq: str) -> tuple[LedsConfig | None, set[str]]:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    chave = norm_mac(uniq)
    dele = (perfil.controllers or {}).get(chave) if chave else None
    leds = getattr(dele, "leds", None)
    return leds, set(leds.model_fields_set) if leds is not None else set()


def _em_economia(
    uniq: str, mesa: bool, em_economia: frozenset[str]
) -> bool:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    return economia_vale(norm_mac(uniq) in em_economia, mesa)


def plano_do_perfil(
    perfil: Profile,
    uniqs: list[str],
    *,
    mesa_em_economia: bool | None = None,
    em_economia: frozenset[str] | None = None,
    vivas: frozenset[str] = frozenset(),
) -> dict[str, PlanoDoControle]:
    if secao_calada(perfil.leds.modo, vivas):
        return {}
    mesa = economia_da_mesa() if mesa_em_economia is None else bool(mesa_em_economia)
    ligados = controles_em_economia() if em_economia is None else em_economia
    fora: dict[str, PlanoDoControle] = {}
    for posicao, uniq in enumerate(uniqs):
        if _em_economia(uniq, mesa, ligados):
            continue
        leds, campos = _leds_do_controle(perfil, uniq)
        if leds is not None and da_extensao_viva(leds.modo, vivas):
            continue
        texto = leds.efeito if leds is not None and "efeito" in campos else perfil.leds.efeito
        efeito = ler_o_efeito_da_luz(texto)
        if efeito is None:
            continue
        brilho = (
            leds.lightbar_brightness
            if leds is not None and "lightbar_brightness" in campos
            else perfil.leds.lightbar_brightness
        )
        if float(brilho) <= 0.0:
            continue
        fora[uniq] = PlanoDoControle(
            efeito, float(brilho), posicao % 4, _semente_do_controle(uniq)
        )
    return _com_a_amplitude_da_mare(fora)


def _com_a_amplitude_da_mare(plano: dict[str, PlanoDoControle]) -> dict[str, PlanoDoControle]:
    mares = {u: p for u, p in plano.items() if p.efeito.base == "mare"}
    if len(mares) < 2:
        return plano
    bases = [(p.efeito.cores or ((255, 255, 255),))[0] for p in mares.values()]
    amplitude = amplitude_da_mare(bases)
    return {
        u: dataclasses.replace(p, amplitude=amplitude) if u in mares else p
        for u, p in plano.items()
    }


def cor_com_o_brilho(cor: RGB, brilho: float) -> RGB:
    from hefesto_dualsense4unix.core.led_control import LedSettings

    ajustada = LedSettings(lightbar=cor, brightness_level=float(brilho)).apply_brightness(
        float(brilho)
    ).lightbar
    r, g, b = ajustada
    return (int(r), int(g), int(b))


class LuzAnimada:
    def __init__(
        self,
        escrever: Callable[[str, RGB], object],
        soltar: Callable[[str], object],
        *,
        intervalo_minimo: float = INTERVALO_MINIMO,
        mao: LeitorDaMao | None = None,
        som: FonteDoSom | None = None,
        quadro: EscritorDoQuadro | None = None,
    ) -> None:
        self._escrever = escrever
        self._soltar = soltar
        self._mao = mao
        self._som = som
        self._escrever_quadro = quadro
        self._som_aberto = False
        self._estados_da_mao: dict[str, tuple[EfeitoDaLuz, EstadoDaMao]] = {}
        self._luzinhas_fora: set[str] = set()
        self._intervalo = max(intervalo_minimo, INTERVALO_MINIMO)
        self._ultimo_quadro: dict[str, object] = {}
        self._escrito_em: dict[str, float] = {}
        self._inicio: dict[str, float] = {}
        self._origem: float | None = None
        self._relogio_da_cena: dict[str, tuple[float, float]] = {}

    @property
    def tocando(self) -> frozenset[str]:
        return frozenset(self._inicio)

    def tique(
        self,
        agora: float,
        plano: Mapping[str, PlanoDoControle],
        calados: frozenset[str] = frozenset(),
        pausados: frozenset[str] = frozenset(),
        velocidade_do_respirar: VelocidadeDoRespirar | None = None,
        luzinhas_com_dono: frozenset[str] = frozenset(),
    ) -> int:
        for uniq in [u for u in self._inicio if u not in plano or u in calados]:
            self.parar(uniq)
        self._conferir_o_som(any(
            p.efeito.base == "ao-som" for u, p in plano.items()
            if u not in calados and u not in pausados))
        escritos = 0
        for uniq, dele in plano.items():
            if uniq in calados:
                continue
            if uniq in pausados:
                self._ultimo_quadro.pop(uniq, None)
                continue
            if agora - self._escrito_em.get(uniq, float("-inf")) < self._intervalo:
                continue
            inicio = self._inicio.setdefault(uniq, agora)
            if self._origem is None:
                self._origem = inicio
            if dele.efeito.base in BASES_DO_RELOGIO_COMUM:
                inicio = self._origem
            luzinhas = None
            if dele.efeito.base in BASES_DE_DADO_VIVO:
                desenhado = self._quadro_da_mao(uniq, dele, agora)
                cor, luzinhas = desenhado.cor, desenhado.luzinhas
            else:
                tempo = agora - inicio
                if dele.efeito.base in BASES_QUE_RESPIRAM:
                    velocidade = (1.0 if velocidade_do_respirar is None
                                  else velocidade_do_respirar(dele.efeito.ritmo))
                    tempo = self._tempo_da_cena(uniq, agora, inicio, velocidade)
                cor = cor_no_instante(
                    dele.efeito, tempo, dele.posicao, dele.semente, dele.amplitude
                )
                luzinhas = luzinhas_no_instante(dele.efeito, tempo)
            quadro = cor_com_o_brilho(cor, dele.brilho)
            com_luzinhas = (dele.efeito.base in BASES_COM_LUZINHAS
                            and uniq not in luzinhas_com_dono)
            chave: object = (quadro, luzinhas) if com_luzinhas else quadro
            self._escrito_em[uniq] = agora
            if self._ultimo_quadro.get(uniq) == chave:
                continue
            self._ultimo_quadro[uniq] = chave
            if uniq in luzinhas_com_dono:
                self._escrever(uniq, quadro)
            elif self._escrever_quadro is not None and (
                    com_luzinhas or uniq in self._luzinhas_fora):
                self._escrever_quadro(uniq, quadro, luzinhas if com_luzinhas else None)
                if com_luzinhas and luzinhas is not None:
                    self._luzinhas_fora.add(uniq)
                else:
                    self._luzinhas_fora.discard(uniq)
            else:
                self._escrever(uniq, quadro)
            escritos += 1
        return escritos

    def _tempo_da_cena(self, uniq: str, agora: float, inicio: float, velocidade: float) -> float:
        relogio = self._relogio_da_cena.get(uniq)
        if relogio is None:
            if velocidade >= 1.0:
                return agora - inicio
            relogio = (agora - inicio, agora)
        andado, antes = relogio
        andado += max(0.0, agora - antes) * min(1.0, max(0.0, velocidade))
        self._relogio_da_cena[uniq] = (andado, agora)
        return andado

    def _quadro_da_mao(self, uniq: str, dele: PlanoDoControle, agora: float) -> Quadro:
        efeito = dele.efeito
        guardado = self._estados_da_mao.get(uniq)
        if guardado is None or guardado[0] != efeito:
            novo = estado_da_mao(efeito, dele.semente)
            if novo is None:
                return Quadro(cor_no_instante(efeito, 0.0))
            guardado = self._estados_da_mao[uniq] = (efeito, novo)
        entrada = self._mao(uniq, efeito.base) if self._mao is not None else Entrada()
        if efeito.base == "ao-som" and self._som is not None:
            entrada = dataclasses.replace(entrada, som=self._som.nivel())
        estado = guardado[1]
        if isinstance(estado, Estrelas | Ondulacao):
            return estado.quadro(entrada, agora)
        return Quadro(estado.andar(entrada, agora))

    def _conferir_o_som(self, quer: bool) -> None:
        if self._som is None or quer == self._som_aberto:
            return
        self._som_aberto = quer
        with contextlib.suppress(*FALHAS_DA_LEITURA):
            self._som.abrir() if quer else self._som.fechar()

    def repintar(self) -> None:
        self._ultimo_quadro.clear()

    def parar(self, uniq: str) -> None:
        if self._inicio.pop(uniq, None) is None:
            return
        self._ultimo_quadro.pop(uniq, None)
        self._escrito_em.pop(uniq, None)
        self._estados_da_mao.pop(uniq, None)
        self._relogio_da_cena.pop(uniq, None)
        self._luzinhas_fora.discard(uniq)
        if not self._inicio:
            self._origem = None
        self._soltar(uniq)

    def parar_tudo(self) -> None:
        for uniq in list(self._inicio):
            self.parar(uniq)
        self._conferir_o_som(False)


def escritor_de_producao(
    daemon: Any,
) -> tuple[Callable[[str, RGB], object], Callable[[str], object]]:
    controller = getattr(daemon, "controller", None)

    def escrever(uniq: str, cor: RGB) -> object:
        pintar = getattr(controller, "pintar_a_barra_sem_lembrar", None)
        return pintar(uniq, cor) if callable(pintar) else False

    def soltar(uniq: str) -> object:
        repintar = getattr(controller, "reassert_resolved_outputs", None)
        return repintar() if callable(repintar) else None

    return escrever, soltar


def escritor_do_quadro(daemon: Any) -> EscritorDoQuadro:
    controller = getattr(daemon, "controller", None)

    def escrever(
        uniq: str, cor: RGB, luzinhas: tuple[bool, bool, bool, bool, bool] | None
    ) -> object:
        pintar = getattr(controller, "pintar_o_quadro_da_luz_sem_lembrar", None)
        return pintar(uniq, cor, luzinhas) if callable(pintar) else False

    return escrever


FALHAS_DA_LEITURA: tuple[type[Exception], ...] = (
    ArithmeticError, AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError)


def _o_hub(daemon: Any) -> Any:
    garantir = getattr(daemon, "_garantir_sensor_hub", None)
    return garantir() if callable(garantir) else None


def leitor_da_mao(daemon: Any) -> LeitorDaMao:
    from hefesto_dualsense4unix.integrations.temperatura_da_maquina import LeitorDoCalor

    calor = LeitorDoCalor()
    cargas: dict[str, tuple[int | None, str | None]] = {}
    lida_em = [float("-inf")]

    def carga(uniq: str) -> tuple[int | None, str | None] | None:
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        agora = time.monotonic()
        if agora - lida_em[0] >= RELEITURA_DA_CARGA_S:
            lida_em[0] = agora
            descrever = getattr(getattr(daemon, "controller", None), "describe_controllers", None)
            lidos = descrever() if callable(descrever) else []
            cargas.clear()
            for item in lidos:
                if isinstance(item, dict) and isinstance(item.get("uniq"), str):
                    pct, estado = item.get("battery_pct"), item.get("battery_state")
                    cargas[norm_mac(item["uniq"]) or item["uniq"]] = (
                        pct if isinstance(pct, int) else None,
                        estado if isinstance(estado, str) else None)
        return cargas.get(norm_mac(uniq) or uniq)

    def apertos(uniq: str) -> dict[str, int] | None:
        controller = getattr(daemon, "controller", None)
        leitor: Any = None
        if getattr(controller, "primary_uniq", None) == uniq:
            leitor = getattr(controller, "_evdev", None)
        else:
            jogadores = getattr(getattr(daemon, "_coop_manager", None), "_players", None)
            if isinstance(jogadores, dict) and uniq in jogadores:
                leitor = getattr(jogadores.get(uniq), "reader", None)
            else:
                hub = _o_hub(daemon)
                if hub is None:
                    return None
                hub.entradas(uniq)
                contagem = hub.apertos(uniq)
                return dict(contagem) if isinstance(contagem, dict) else None
        contagem = getattr(leitor.snapshot(), "apertos", None) if leitor is not None else None
        return dict(contagem) if isinstance(contagem, dict) else None

    def ler(uniq: str, base: str) -> Entrada:
        with contextlib.suppress(*FALHAS_DA_LEITURA):
            if base in ("reage-ao-botao", "ondulacao"):
                return Entrada(apertos=apertos(uniq))
            if base == "cor-da-bateria":
                return Entrada(carga=carga(uniq))
            if base == "cor-da-temperatura":
                return Entrada(calor=calor.calor())
            if base == "estrelas":
                return Entrada()
            hub = _o_hub(daemon)
            if hub is None:
                return Entrada()
            if base == "inclinacao":
                return Entrada(gravidade=hub.aceleracao_do_movimento(uniq))
            toque = hub.leitura(uniq).get("touchpad")
            if isinstance(toque, dict):
                dedo = None
                if toque.get("touching"):
                    dedo = (int(toque["x"]) / max(1, int(toque["width"])),
                            int(toque["y"]) / max(1, int(toque["height"])))
                return Entrada(dedo=dedo)
        return Entrada()

    return ler


def reacao_da_luz_do_estilo(estilo: str | None) -> str | None:
    if not estilo:
        return None
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_CHAVE

    receita = getattr(POR_CHAVE.get(estilo), "receita_invisivel", None)
    luz = getattr(receita, "luz", None)
    return luz if luz in (REACAO_ACENDE, REACAO_BATERIA) else None


def perfil_ativo(daemon: Any) -> Profile | None:
    from hefesto_dualsense4unix.profiles.loader import pastas_do_perfil_que_vale

    nome = _nome_do_perfil(daemon)
    return cast("Profile | None", no_caderno(
        daemon, PORTA_DA_LUZ, nome, partial(_ler_o_perfil_ativo, nome),
        periodo_s=RELEITURA_DO_PLANO_S, muda_com=pastas_do_perfil_que_vale()))


def _nome_do_perfil(daemon: Any) -> str | None:
    nome = getattr(getattr(daemon, "store", None), "active_profile", None)
    return nome if isinstance(nome, str) else None


def _ler_o_perfil_ativo(nome: object) -> Profile | None:
    try:
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            o_perfil_sem_perfil_ativo,
            o_que_vale,
        )

        if not isinstance(nome, str) or not nome:
            return o_perfil_sem_perfil_ativo()
        from hefesto_dualsense4unix.profiles.loader import perfil_em_disco

        perfil = perfil_em_disco(nome)
        return None if perfil is None else o_que_vale(perfil)
    except Exception:
        logger.debug("luz_animada_perfil_ilegivel", exc_info=True)
        return None


class Passo:
    def __init__(self, daemon: Any, luz: LuzAnimada) -> None:
        self.daemon = daemon
        self.luz = luz
        self._plano: dict[str, PlanoDoControle] = {}
        self._lido_em = float("-inf")
        self._repinturas: int | None = None
        self._perfil: Profile | None = None
        self._vivas: frozenset[str] = frozenset()
        self._nome_lido: str | None = None
        self._reacao: str | None = None
        self._cores: dict[str, RGB] = {}
        self._brilho_do_acende: dict[str, BrilhoDoAcende] = {}
        self._cargas: dict[str, tuple[object, object]] = {}
        self._carga_lida_em = float("-inf")
        self.em_repouso = False

    def _houve_repintura_de_fora(self) -> bool:
        contador = getattr(getattr(self.daemon, "controller", None), "repinturas_da_luz", None)
        if not isinstance(contador, int):
            return False
        subiu = self._repinturas is not None and contador != self._repinturas
        self._repinturas = contador
        return subiu

    def __call__(self, agora: float) -> int:
        controles = controles_do_daemon(self.daemon)
        if self._houve_repintura_de_fora():
            self.luz.repintar()
        nome = _nome_do_perfil(self.daemon)
        relida = agora - self._lido_em >= RELEITURA_DO_PLANO_S or nome != self._nome_lido
        if a_resposta_chegou(self.daemon, PORTA_DA_LUZ) or relida:
            self._lido_em = agora
            self._nome_lido = nome
            perfil = perfil_ativo(self.daemon)
            self._perfil = perfil
            self._vivas = extensoes_vivas_do(self.daemon)
            self._plano = (
                {} if perfil is None
                else plano_do_perfil(perfil, [c.uniq for c in controles], vivas=self._vivas)
            )
            self._reacao = reacao_da_luz_do_estilo(estilo_ativo(self.daemon))
            self._cores = self._cores_base(controles) if self._reacao else {}
        plano = {
            **self._planos_do_estilo(controles, agora),
            **self._planos_da_corrida(controles, agora),
            **{c.uniq: self._plano[c.uniq] for c in controles if c.uniq in self._plano},
        }
        self.em_repouso = not plano
        if not plano:
            self.luz.parar_tudo()
            return 0
        jogo = ha_jogo(self.daemon)
        calados = frozenset(
            c.uniq
            for c in controles
            if c.uniq in plano and not self._o_hefesto_pode_pintar(c, jogo)
        )
        return self.luz.tique(
            agora, plano, calados, self._quem_tem_outro_dono(),
            velocidade_do_respirar=self._velocidade_do_respirar(),
            luzinhas_com_dono=self._quem_mostra_as_luzinhas())

    def _velocidade_do_respirar(self) -> VelocidadeDoRespirar | None:
        motor = motor_do(self.daemon)
        if motor is None or not motor.ligado:
            return None
        estilo = estilo_ativo(self.daemon)
        return lambda ritmo: motor.cena.velocidade_da_luz(ritmo, estilo)

    def _cores_base(self, controles: list[Any]) -> dict[str, RGB]:
        resolver = getattr(getattr(self.daemon, "controller", None), "resolved_led_for", None)
        if not callable(resolver):
            return {}
        cores: dict[str, RGB] = {}
        for c in controles:
            cor = resolver(c.uniq)
            if isinstance(cor, tuple) and len(cor) == 3:
                cores[c.uniq] = (int(cor[0]), int(cor[1]), int(cor[2]))
        return cores

    def _cargas_de_agora(self, agora: float) -> dict[str, tuple[object, object]]:
        if agora - self._carga_lida_em < RELEITURA_DA_CARGA_S:
            return self._cargas
        self._carga_lida_em = agora
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        cargas: dict[str, tuple[object, object]] = {}
        descrever = getattr(getattr(self.daemon, "controller", None), "describe_controllers", None)
        try:
            lidos = descrever() if callable(descrever) else []
        except Exception:
            logger.debug("luz_carga_ilegivel", exc_info=True)
            lidos = []
        for item in lidos:
            if isinstance(item, dict) and isinstance(item.get("uniq"), str):
                cargas[norm_mac(item["uniq"]) or item["uniq"]] = (
                    item.get("battery_pct"), item.get("battery_state"))
        self._cargas = cargas
        return cargas

    def _planos_do_estilo(self, controles: list[Any], agora: float) -> dict[str, PlanoDoControle]:
        perfil, reacao = self._perfil, self._reacao
        if reacao not in (REACAO_ACENDE, REACAO_BATERIA) or perfil is None:
            self._brilho_do_acende.clear()
            return {}
        if secao_calada(perfil.leds.modo, self._vivas):
            return {}
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        mesa, ligados = economia_da_mesa(), controles_em_economia()
        cargas = self._cargas_de_agora(agora) if reacao == REACAO_BATERIA else {}
        fora: dict[str, PlanoDoControle] = {}
        for posicao, c in enumerate(controles):
            cor = self._cores.get(c.uniq)
            if cor is None or _em_economia(c.uniq, mesa, ligados):
                self._brilho_do_acende.pop(c.uniq, None)
                continue
            leds, campos = _leds_do_controle(perfil, c.uniq)
            if leds is not None and da_extensao_viva(leds.modo, self._vivas):
                continue
            brilho = (
                leds.lightbar_brightness
                if leds is not None and "lightbar_brightness" in campos
                else perfil.leds.lightbar_brightness
            )
            if float(brilho) <= 0.0:
                continue
            semente = _semente_do_controle(c.uniq)
            if reacao == REACAO_ACENDE:
                curso = max(int(c.l2), int(c.r2)) / 255.0
                dele = self._brilho_do_acende.get(c.uniq)
                if dele is None:
                    dele = self._brilho_do_acende[c.uniq] = BrilhoDoAcende(curso)
                fora[c.uniq] = PlanoDoControle(
                    EfeitoDaLuz("fixa", (cor,), 1), dele.andar(curso, agora), posicao % 4, semente)
                continue
            pct, estado = cargas.get(norm_mac(c.uniq) or c.uniq, (None, None))
            if bateria_acabando(pct, estado):
                fora[c.uniq] = PlanoDoControle(
                    EfeitoDaLuz("respirar", (cor,), RITMO_DA_BATERIA), 1.0, posicao % 4, semente)
        return fora

    def _planos_da_corrida(self, controles: list[Any], agora: float) -> dict[str, PlanoDoControle]:
        from hefesto_dualsense4unix.daemon.subsystems.telemetria_do_jogo import telemetria_do

        tel, perfil = telemetria_do(self.daemon), self._perfil
        cor = None if tel is None else tel.cor_da_rotacao(agora)
        if cor is None or perfil is None or secao_calada(perfil.leds.modo, self._vivas):
            return {}
        mesa, ligados = economia_da_mesa(), controles_em_economia()
        planos: dict[str, PlanoDoControle] = {}
        for posicao, c in enumerate(controles):
            if _em_economia(c.uniq, mesa, ligados):
                continue
            leds, campos = _leds_do_controle(perfil, c.uniq)
            if leds is not None and da_extensao_viva(leds.modo, self._vivas):
                continue
            brilho = (
                leds.lightbar_brightness
                if leds is not None and "lightbar_brightness" in campos
                else perfil.leds.lightbar_brightness
            )
            if float(brilho) <= 0.0:
                continue
            planos[c.uniq] = PlanoDoControle(
                EfeitoDaLuz("fixa", (cor,), 1), float(brilho), posicao % 4,
                _semente_do_controle(c.uniq))
        return planos

    def _quem_tem_outro_dono(self) -> frozenset[str]:
        return self._o_pulso_do_tiro_segura() | segurando_a_luz(self.daemon)

    def _quem_mostra_as_luzinhas(self) -> frozenset[str]:
        motor = motor_do(self.daemon)
        donos = (getattr(motor, "volta", None), getattr(motor, "de_fora", None))
        return frozenset().union(
            *(dono.segurando_as_luzinhas() for dono in donos if dono is not None))

    def _o_pulso_do_tiro_segura(self) -> frozenset[str]:
        motor = motor_do(self.daemon)
        return frozenset() if motor is None else motor.segurando(CANAL_LUZ)

    @staticmethod
    def _o_hefesto_pode_pintar(controle: Any, jogo: bool) -> bool:
        estado = estado_do_controle(controle, jogo)
        return decidir(CANAL_LUZ, dataclasses.replace(estado, ha_jogo=True))

    def assinatura_do_repouso(self) -> tuple[object, ...]:
        from hefesto_dualsense4unix.daemon.subsystems.telemetria_do_jogo import telemetria_do

        daemon = self.daemon
        controller = getattr(daemon, "controller", None)
        tel = telemetria_do(daemon)
        estilo = estilo_ativo(daemon)
        return (
            _nome_do_perfil(daemon),
            extensoes_vivas_do(daemon),
            quem_esta_na_mesa(daemon),
            estilo,
            getattr(controller, "repinturas_da_luz", None),
            tel is not None and tel.vivo(time.monotonic()) is not None,
            economia_da_mesa(),
            controles_em_economia(),
            self._quem_esta_acabando(controller) if (
                reacao_da_luz_do_estilo(estilo) == REACAO_BATERIA) else frozenset(),
        )

    @staticmethod
    def _quem_esta_acabando(controller: Any) -> frozenset[str]:
        descrever = getattr(controller, "describe_controllers", None)
        lidos = descrever() if callable(descrever) else []
        return frozenset(
            str(item.get("uniq")) for item in lidos
            if isinstance(item, dict)
            and bateria_acabando(item.get("battery_pct"), item.get("battery_state")))

    def reler_no_proximo_tique(self) -> None:
        self._lido_em = self._carga_lida_em = float("-inf")

    def tique_do_laco(self, agora: float) -> int:
        resultado = passos_do_daemon(self.daemon, "luz_animada").passo(
            "tique", lambda: self(agora))
        return resultado if isinstance(resultado, int) else 0


async def luz_animada_loop(daemon: Any, luz: LuzAnimada) -> None:
    passo = Passo(daemon, luz)
    laco = asyncio.get_running_loop()
    desperto = asyncio.Event()

    def acordar() -> None:
        with contextlib.suppress(RuntimeError):
            laco.call_soon_threadsafe(desperto.set)

    tirar_o_aviso = avisar_quem_espera(daemon, PORTA_DA_LUZ, acordar, passo.assinatura_do_repouso)
    try:
        while not daemon._is_stopping():
            if passo.em_repouso:
                await desperto.wait()
                passo.reler_no_proximo_tique()
            else:
                await asyncio.sleep(INTERVALO_DO_LACO_S)
            desperto.clear()
            passo.tique_do_laco(time.monotonic())
    finally:
        tirar_o_aviso()
        try:
            luz.parar_tudo()
        except Exception:
            logger.debug("luz_animada_parar_falhou", exc_info=True)


def start_luz_animada(daemon: Any) -> None:
    escrever, soltar = escritor_de_producao(daemon)
    from hefesto_dualsense4unix.integrations.energia_do_som import EnergiaDoSom

    luz = LuzAnimada(
        escrever, soltar, mao=leitor_da_mao(daemon), som=EnergiaDoSom(),
        quadro=escritor_do_quadro(daemon))
    daemon._luz_animada = luz
    task = asyncio.create_task(luz_animada_loop(daemon, luz), name="luz_animada_loop")
    daemon._tasks.append(task)
    logger.info("luz_animada_iniciada")


__all__ = [
    "BASES_QUE_RESPIRAM",
    "INTERVALO_MINIMO",
    "TETO_DO_PISCAR_HZ",
    "EscritorDoQuadro",
    "FonteDoSom",
    "LeitorDaMao",
    "LuzAnimada",
    "Passo",
    "PlanoDoControle",
    "cor_com_o_brilho",
    "cor_no_instante",
    "escritor_do_quadro",
    "frequencia_do_piscar_hz",
    "leitor_da_mao",
    "periodo_do_arco_iris_s",
    "periodo_do_respirar_s",
    "plano_do_perfil",
    "reacao_da_luz_do_estilo",
    "start_luz_animada",
]
