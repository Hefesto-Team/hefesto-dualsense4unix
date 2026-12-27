from __future__ import annotations

import asyncio
import functools
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.integrations.gestos_dos_acessorios import (
    GestosDosAcessorios,
    Opcoes,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.numero_do_ambiente import numero_do_ambiente

logger = get_logger(__name__)

DEFAULT_BUFFER_MS = 150
DEFAULT_COMBO_NEXT = ("ps", "dpad_up")
DEFAULT_COMBO_PREV = ("ps", "dpad_down")
PS_BUTTON = "ps"
DEFAULT_PS_TOQUE_CURTO_TETO_MS = 700
DEFAULT_PS_SAIDA_MS = 2000
PS_DESLIGA_PELO_RADIO_MS = 5000
PARADA_DO_LACO_S = 0.05
ENV_PS_TOQUE_CURTO_TETO_MS = "HEFESTO_DUALSENSE4UNIX_PS_TOQUE_CURTO_TETO_MS"


def _teto_do_toque_curto_do_ambiente() -> int:
    return numero_do_ambiente(ENV_PS_TOQUE_CURTO_TETO_MS, DEFAULT_PS_TOQUE_CURTO_TETO_MS, piso=0)


DEFAULT_COMBO_GAMEMODE = ("ps", "options")
DEFAULT_COMBO_PONTE = ("ps", "r3")
DEFAULT_COMBO_MASCARA = ("ps", "l3")


_QUEM_FAZ_O_GESTO: ContextVar[str | None] = ContextVar(
    "hefesto_quem_faz_o_gesto", default=None
)


def quem_faz_o_gesto() -> str | None:
    return _QUEM_FAZ_O_GESTO.get()


def _de(uniq: str | None) -> dict[str, str]:
    return {"de": uniq} if uniq else {}


def _o_gesto_acabou(
    nome: str, de: str | None, tarefas: set[asyncio.Task[Any]], tarefa: asyncio.Task[Any]
) -> None:
    tarefas.discard(tarefa)
    if tarefa.cancelled():
        return
    erro = tarefa.exception()
    if erro is not None:
        logger.warning(
            "hotkey_callback_failed", combo=nome, err=str(erro),
            exc_info=(type(erro), erro, erro.__traceback__), **_de(de),
        )


def lancar_a_corrotina_do_gesto(
    nome: str, corrotina: Any, tarefas: set[asyncio.Task[Any]], *, de: str | None = None
) -> asyncio.Task[Any] | None:
    try:
        tarefa = asyncio.get_running_loop().create_task(corrotina)
    except RuntimeError:
        corrotina.close()
        logger.warning("hotkey_callback_sem_laco", combo=nome, **_de(de))
        return None
    tarefas.add(tarefa)
    tarefa.add_done_callback(functools.partial(_o_gesto_acabou, nome, de, tarefas))
    return tarefa


@dataclass
class _Aperto:
    first_seen_at: dict[frozenset[str], float] = field(default_factory=dict)
    last_fired: frozenset[str] | None = None
    ps_pressed_at: float | None = None
    ps_combo_fired: bool = False
    ps_outro_botao: bool = False
    vistos: frozenset[str] = frozenset()
    latch: set[str] = field(default_factory=set)
    ps_virtual_ate: float | None = None
    ps_virtual_usou: bool = False
    ps_solo_ate: float | None = None
    ps_solto_visto: bool = False
    ps_saida_armada: bool = False
    leitor: object = None
    borda: int = 0
    volta: int = -1
    visto_em: float = 0.0
    borda_em: float = 0.0


@dataclass
class HotkeyConfig:
    buffer_ms: int = DEFAULT_BUFFER_MS
    next_profile: tuple[str, ...] = DEFAULT_COMBO_NEXT
    prev_profile: tuple[str, ...] = DEFAULT_COMBO_PREV
    passthrough_in_emulation: bool = False
    ps_toque_curto_teto_ms: int = field(
        default_factory=_teto_do_toque_curto_do_ambiente
    )
    gamemode_toggle: tuple[str, ...] = DEFAULT_COMBO_GAMEMODE
    next_bridge: tuple[str, ...] = DEFAULT_COMBO_PONTE
    next_mask: tuple[str, ...] = DEFAULT_COMBO_MASCARA
    ps_saida_ms: int = DEFAULT_PS_SAIDA_MS


@dataclass
class HotkeyManager:
    on_next: Any | None = None
    on_prev: Any | None = None
    on_ps_solo: Any | None = None
    on_modo_jogo: Any | None = None
    on_next_bridge: Any | None = None
    on_next_mask: Any | None = None
    on_saida: Any | None = None
    config: HotkeyConfig = field(default_factory=HotkeyConfig)
    ps_travado_de: Callable[[str | None], int] | None = None
    gestos_valem: Callable[[str | None], Opcoes | None] | None = None
    on_gesto: Callable[[str | None, str, float], None] | None = None
    combos_da_maquina: Callable[[], Mapping[str, tuple[str, ...]]] | None = None
    on_gesto_da_maquina: Callable[[str], Any] | None = None
    relogio: Callable[[], float] = time.monotonic
    relogio_da_borda: Callable[[], float] = time.time

    volta: int = 0
    _apertos: dict[str | None, _Aperto] = field(default_factory=dict)
    _trava_dos_apertos: threading.Lock = field(
        default_factory=threading.Lock, init=False, repr=False, compare=False)
    _gestos: GestosDosAcessorios | None = field(default=None, init=False, repr=False)
    _tarefas: set[asyncio.Task[Any]] = field(
        default_factory=set, init=False, repr=False, compare=False)
    _combos_feitos: tuple[Any, dict[str, frozenset[str]]] | None = field(
        default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.gestos_valem is not None and self.on_gesto is not None:
            self._gestos = GestosDosAcessorios(
                valem=self.gestos_valem, emitir=self.on_gesto, relogio=self.relogio
            )

    def gestos_valem_agora(self) -> bool:
        return self._gestos is not None and self._gestos.valem()

    def _combos_configurados(self) -> dict[str, frozenset[str]]:
        bruto: dict[str, tuple[str, ...]] = {
            "next": self.config.next_profile,
            "prev": self.config.prev_profile,
            "gamemode": self.config.gamemode_toggle,
            "ponte": self.config.next_bridge,
            "mascara": self.config.next_mask,
        }
        ativos = self._ativos_da_maquina()
        chave = (tuple(bruto.items()), ativos)
        feitos = self._combos_feitos
        if feitos is not None and feitos[0] == chave:
            return dict(feitos[1])
        if ativos is not None:
            bruto = self._com_a_tabela_da_maquina(bruto, ativos)
        fora = {
            nome: frozenset(b.lower() for b in tupla)
            for nome, tupla in bruto.items()
            if tupla
        }
        self._combos_feitos = (chave, fora)
        return dict(fora)

    def _ativos_da_maquina(self) -> dict[str, tuple[str, ...]] | None:
        if self.combos_da_maquina is None:
            return None
        try:
            return dict(self.combos_da_maquina() or {})
        except Exception as exc:
            logger.warning("hotkey_tabela_da_maquina_ilegivel", err=str(exc))
            return None

    def _com_a_tabela_da_maquina(
        self, bruto: dict[str, tuple[str, ...]], ativos: dict[str, tuple[str, ...]]
    ) -> dict[str, tuple[str, ...]]:
        from hefesto_dualsense4unix.core.acoes_do_gesto import GESTOS

        do_gerente = {g.nome_no_gerente: c for c, g in GESTOS.items()}
        fora = {nome: tupla for nome, tupla in bruto.items()
                if do_gerente.get(nome) is None or do_gerente[nome] in ativos}
        for chave, botoes in ativos.items():
            if chave not in GESTOS:
                fora[chave] = tuple(botoes)
        return fora

    def observe(
        self,
        pressed: Iterable[str],
        *,
        now: float | None = None,
        de: str | None = None,
        gatilhos: tuple[int, int] | None = None,
        lido: bool = True,
        da_abertura: frozenset[str] = frozenset(),
        leitor: object = None,
    ) -> str | None:
        t = now if now is not None else self.relogio()
        aperto = self._aperto_de(de)
        agora = frozenset(str(b).lower() for b in pressed)
        da_parada: str | None = None
        marca = _QUEM_FAZ_O_GESTO.set(de)
        try:
            for botoes, quando in self._o_que_a_volta_nao_viu(aperto, leitor, agora, lido):
                aperto.vistos |= da_abertura
                da_parada = self._observe_o_aperto(aperto, botoes, t=quando, de=de) or da_parada
                t = max(t, quando)
            aperto.vistos |= da_abertura
            return self._observe_o_aperto(
                aperto, agora, t=t, de=de, gatilhos=gatilhos, lido=lido) or da_parada
        finally:
            _QUEM_FAZ_O_GESTO.reset(marca)

    def _o_que_a_volta_nao_viu(
        self, aperto: _Aperto, leitor: object, agora: frozenset[str], lido: bool
    ) -> list[tuple[frozenset[str], float]]:
        foto = getattr(leitor, "snapshot", None)
        bordas = getattr(foto(), "bordas", None) if callable(foto) else None
        if not isinstance(bordas, tuple):
            return []
        t = self.relogio()
        seguida = lido and aperto.leitor is leitor and aperto.volta == self.volta - 1
        antes, aperto.visto_em = aperto.visto_em, t
        aperto.leitor, aperto.volta = leitor, self.volta
        novas = [b for b in bordas if b[0] > aperto.borda]
        if not seguida:
            aperto.borda, aperto.borda_em = bordas[-1][0] if bordas else 0, t
            return []
        if not novas:
            return []
        mexidos = {nome for _numero, nome, _apertou, _quando in novas}
        da_parede = t - self.relogio_da_borda()
        botoes = aperto.vistos
        passos: list[tuple[frozenset[str], float]] = []
        ate = 0
        for i, (_numero, nome, apertou, quando) in enumerate(novas, 1):
            instante = min(t, max(aperto.borda_em, quando + da_parede))
            passos.append((botoes, instante))
            botoes = botoes | {nome} if apertou else botoes - {nome}
            passos.append((botoes, instante))
            if botoes & mexidos == agora & mexidos:
                ate = i
        if not ate and agora & mexidos == aperto.vistos & mexidos:
            return []
        ate = ate or len(novas)
        aperto.borda = novas[ate - 1][0]
        em_dia = t - min(antes, passos[0][1]) <= PARADA_DO_LACO_S
        aperto.borda_em = t if em_dia else passos[2 * ate - 1][1]
        return [] if em_dia else passos[:2 * ate]

    def _aperto_de(self, de: str | None) -> _Aperto:
        with self._trava_dos_apertos:
            aperto = self._apertos.get(de)
            if aperto is None:
                aperto = self._apertos[de] = _Aperto()
            return aperto

    def soltar_quem_saiu(self, ficam: Iterable[str | None]) -> None:
        manter = set(ficam)
        with self._trava_dos_apertos:
            for chave in [c for c in self._apertos if c not in manter]:
                del self._apertos[chave]
            for chave in [c for c in self._atalho_de if c not in manter]:
                del self._atalho_de[chave]
        if self._gestos is not None:
            self._gestos.soltar_quem_saiu(manter)

    def _observe_o_aperto(
        self,
        aperto: _Aperto,
        pressed: Iterable[str],
        *,
        t: float,
        de: str | None,
        gatilhos: tuple[int, int] | None = None,
        lido: bool = True,
    ) -> str | None:
        buttons = frozenset(str(b).lower() for b in pressed)
        ps_now = PS_BUTTON in buttons
        reais = buttons
        if not lido:
            aperto.ps_solto_visto = aperto.ps_saida_armada = False

        espera_vencida: str | None = None
        if aperto.ps_solo_ate is not None and t >= aperto.ps_solo_ate:
            aperto.ps_solo_ate = None
            logger.info("ps_solo_released", camada=True, **_de(de))
            self._fire_ps_solo()
            espera_vencida = "ps_solo"

        combos = self._combos_configurados()
        virtual, da_janela = self._o_ps_travado(aperto, buttons, combos, t=t, de=de)
        if virtual:
            buttons = buttons | {PS_BUTTON}
        self._os_gestos_dos_acessorios(aperto, reais, gatilhos, t=t, de=de, virtual=virtual)

        stale = [key for key in aperto.first_seen_at if not key.issubset(buttons)]
        for key in stale:
            del aperto.first_seen_at[key]
        if aperto.last_fired is not None and not aperto.last_fired.issubset(buttons):
            aperto.last_fired = None

        combo_fired: str | None = None
        for name, combo in combos.items():
            if not combo.issubset(buttons):
                continue
            aperto.first_seen_at.setdefault(combo, t)
            held_for = (t - aperto.first_seen_at[combo]) * 1000
            if held_for < (0 if virtual or self._o_ps_ja_estava(aperto, combo, t) else
                           self.config.buffer_ms):
                continue
            if aperto.last_fired is not None:
                continue
            self._fire(name, combo, de=de)
            aperto.last_fired = combo
            combo_fired = name
            break

        if combo_fired is not None and PS_BUTTON in combos[combo_fired]:
            aperto.ps_combo_fired = True
            if virtual:
                aperto.ps_virtual_usou = True
                aperto.ps_virtual_ate = t

        if ps_now and reais - aperto.vistos - {PS_BUTTON}:
            aperto.ps_outro_botao = True
        atalho = self._os_atalhos(aperto, reais, t=t, de=de, lido=lido)
        aperto.vistos = reais

        ps_event = self._observe_ps_solo(
            aperto, ps_now=ps_now, buttons=buttons, t=t, combo_fired=combo_fired, de=de
        )
        if lido and not ps_now:
            aperto.ps_solto_visto = True

        return combo_fired or ps_event or atalho or da_janela or espera_vencida

    def _o_ps_ja_estava(self, aperto: _Aperto, combo: frozenset[str], t: float) -> bool:
        return (
            PS_BUTTON in combo
            and aperto.ps_pressed_at is not None
            and (t - aperto.ps_pressed_at) * 1000 >= self.config.buffer_ms
        )

    def _os_gestos_dos_acessorios(
        self,
        aperto: _Aperto,
        reais: frozenset[str],
        gatilhos: tuple[int, int] | None,
        *,
        t: float,
        de: str | None,
        virtual: bool,
    ) -> None:
        gestos = self._gestos
        if gestos is None:
            return
        if gestos.avaliar(reais, gatilhos, now=t, de=de, ps_virtual=virtual) is None:
            aperto.ps_solo_ate = None
            return
        usou, virou = gestos.consumir(de)
        if virou:
            aperto.ps_solo_ate = None
        if usou:
            aperto.ps_combo_fired = True
            if virtual:
                aperto.ps_virtual_usou = True
                aperto.ps_virtual_ate = t

    def _pedir_o_ps_solo(self, aperto: _Aperto, *, t: float, de: str | None, **campos: Any) -> str:
        espera = self._gestos.ps_espera_s(de) if self._gestos is not None else 0.0
        if espera > 0:
            aperto.ps_solo_ate = t + espera
            logger.info("ps_solo_espera_a_camada", espera_ms=round(espera * 1000), **_de(de))
            return ""
        logger.info("ps_solo_released", **campos, **_de(de))
        self._fire_ps_solo()
        return "ps_solo"

    def _ps_travado_s(self, de: str | None) -> float:
        pergunta = self.ps_travado_de
        if pergunta is None:
            return 0.0
        try:
            return max(0, int(pergunta(de))) / 1000
        except Exception as exc:
            logger.debug("ps_travado_sem_resposta", err=str(exc))
            return 0.0

    def _o_ps_travado(
        self,
        aperto: _Aperto,
        buttons: frozenset[str],
        combos: dict[str, frozenset[str]],
        *,
        t: float,
        de: str | None,
    ) -> tuple[bool, str | None]:
        ate = aperto.ps_virtual_ate
        if ate is None:
            return False, None
        parceiros = {b for c in combos.values() if PS_BUTTON in c for b in c} - {PS_BUTTON}
        if self._gestos is not None:
            parceiros |= self._gestos.parceiros(de)
        segura = bool(parceiros & buttons)
        vencida = t >= ate and not segura
        if PS_BUTTON in buttons or vencida or self._ps_travado_s(de) <= 0:
            usou = aperto.ps_virtual_usou
            aperto.ps_virtual_ate = None
            aperto.ps_virtual_usou = False
            if usou:
                return False, None
            evento = self._pedir_o_ps_solo(aperto, t=t, de=de, travado=True)
            return False, evento or None
        return True, None

    def _observe_ps_solo(
        self,
        aperto: _Aperto,
        *,
        ps_now: bool,
        buttons: frozenset[str],
        t: float,
        combo_fired: str | None,
        de: str | None = None,
    ) -> str | None:
        if ps_now:
            if aperto.ps_pressed_at is None:
                aperto.ps_pressed_at = t
                aperto.ps_saida_armada = aperto.ps_solto_visto
            return None

        if aperto.ps_pressed_at is None:
            aperto.ps_combo_fired = False
            aperto.ps_outro_botao = False
            return None

        pressed_at = aperto.ps_pressed_at
        fired_during = aperto.ps_combo_fired
        outro_botao = aperto.ps_outro_botao
        armada = aperto.ps_saida_armada
        do_atalho = self._tirar_o_atalho_do_ps(de)
        aperto.ps_pressed_at = None
        aperto.ps_combo_fired = False
        aperto.ps_outro_botao = False
        aperto.ps_saida_armada = False

        if fired_during:
            logger.debug(
                "ps_solo_suppressed_by_combo",
                held_ms=round((t - pressed_at) * 1000, 1),
            )
            return None

        if outro_botao:
            logger.debug(
                "ps_solo_suppressed_by_outro_botao",
                held_ms=round((t - pressed_at) * 1000, 1),
            )
            return None

        held_ms = (t - pressed_at) * 1000
        saida = self._a_saida(armada, held_ms, de=de)
        if saida or do_atalho is not None:
            self._desfazer_o_atalho(
                do_atalho, de=de, held_ms=None if saida else held_ms)
            return "ps_saida" if saida else None
        teto_ms = self.config.ps_toque_curto_teto_ms
        if teto_ms > 0 and held_ms > teto_ms:
            logger.info(
                "ps_solo_ignorado_hold_longo",
                held_ms=round(held_ms, 1),
                teto_ms=teto_ms,
                **_de(de),
            )
            return None

        espera = self._ps_travado_s(de)
        if espera > 0:
            aperto.ps_virtual_ate = t + espera
            aperto.ps_virtual_usou = False
            logger.info(
                "ps_travado_aberto", espera_ms=round(espera * 1000),
                held_ms=round(held_ms, 1), **_de(de))
            return None

        return self._pedir_o_ps_solo(aperto, t=t, de=de, held_ms=round(held_ms, 1)) or None

    def _a_saida(self, armada: bool, held_ms: float, *, de: str | None) -> bool:
        prazo_ms = self.config.ps_saida_ms
        if prazo_ms <= 0 or not armada or not prazo_ms <= held_ms < PS_DESLIGA_PELO_RADIO_MS:
            return False
        logger.info("ps_saida", held_ms=round(held_ms, 1), **_de(de))
        cb = self.on_saida
        if cb is None:
            return True
        try:
            result = cb()
            if asyncio.iscoroutine(result):
                lancar_a_corrotina_do_gesto("ps_saida", result, self._tarefas, de=de)
        except Exception as exc:
            logger.warning("hotkey_callback_failed", combo="ps_saida", err=str(exc), **_de(de))
        return True

    def combo_buttons_active(
        self,
        pressed: Iterable[str],
        *,
        de: str | None = None,
        gatilhos: tuple[int, int] | None = None,
        now: float | None = None,
    ) -> frozenset[str]:
        buttons = frozenset(str(b).lower() for b in pressed)
        aperto = self._aperto_de(de)
        latch = aperto.latch
        if PS_BUTTON in buttons or aperto.ps_virtual_ate is not None:
            for combo in self._combos_configurados().values():
                if PS_BUTTON not in combo:
                    continue
                latch |= {b for b in combo if b in buttons}
        latch &= buttons
        gestos = self._gestos
        if gestos is None:
            return frozenset(latch)
        gestos.avaliar(
            buttons, gatilhos, now=now, de=de, ps_virtual=aperto.ps_virtual_ate is not None
        )
        return frozenset(latch) | gestos.botoes_calados(de)

    def eixos_do_gesto(
        self,
        pressed: Iterable[str],
        gatilhos: tuple[int, int],
        *,
        de: str | None = None,
        now: float | None = None,
    ) -> frozenset[str]:
        gestos = self._gestos
        if gestos is None:
            return frozenset()
        aperto = self._aperto_de(de)
        gestos.avaliar(
            frozenset(str(b).lower() for b in pressed),
            gatilhos,
            now=now,
            de=de,
            ps_virtual=aperto.ps_virtual_ate is not None,
        )
        return gestos.eixos_calados(de)

    def _callback_do_combo(self, name: str) -> tuple[bool, Any | None]:
        despacho: dict[str, Any | None] = {
            "next": self.on_next,
            "prev": self.on_prev,
            "gamemode": self.on_modo_jogo,
            "ponte": self.on_next_bridge,
            "mascara": self.on_next_mask,
        }
        if name in despacho:
            return True, despacho[name]
        fazer = self.on_gesto_da_maquina
        if fazer is not None and name in self._combos_configurados():
            return True, lambda: fazer(name)
        return False, None

    def _fire(self, name: str, combo: frozenset[str], *, de: str | None = None) -> None:
        logger.info("hotkey_fired", combo=name, buttons=sorted(combo), **_de(de))
        conhecido, cb = self._callback_do_combo(name)
        if not conhecido:
            logger.warning("hotkey_combo_sem_despacho", combo=name)
            return
        if cb is None:
            return
        try:
            result = cb()
            if asyncio.iscoroutine(result):
                lancar_a_corrotina_do_gesto(name, result, self._tarefas, de=de)
        except Exception as exc:
            logger.warning("hotkey_callback_failed", combo=name, err=str(exc))

    def _fire_ps_solo(self) -> None:
        cb = self.on_ps_solo
        if cb is None:
            return
        try:
            result = cb()
            if asyncio.iscoroutine(result):
                lancar_a_corrotina_do_gesto("ps_solo", result, self._tarefas)
        except Exception as exc:
            logger.warning("hotkey_ps_solo_callback_failed", err=str(exc))

    atalhos_das_extensoes: Callable[[], Mapping[tuple[str, str], str]] | None = None
    on_atalho_da_extensao: Callable[..., Any] | None = None
    prazo_do_longo_s: Callable[[str | None], float] | None = None
    _atalho_de: dict[str | None, _DoAtalho] = field(
        default_factory=dict, init=False, repr=False, compare=False)

    def _do_atalho(self, de: str | None) -> _DoAtalho:
        with self._trava_dos_apertos:
            estado = self._atalho_de.get(de)
            if estado is None:
                estado = self._atalho_de[de] = _DoAtalho()
            return estado

    def _atalhos(self) -> dict[str, tuple[str, str]]:
        pergunta = self.atalhos_das_extensoes
        if pergunta is None:
            return {}
        try:
            atalhos = pergunta() or {}
        except Exception as exc:
            logger.debug("atalhos_das_extensoes_ilegiveis", err=str(exc))
            return {}
        saida: dict[str, tuple[str, str]] = {}
        for (botao, gesto), mod in atalhos.items():
            lido = _COMO_O_CONTROLE_LE.get(str(botao).lower(), str(botao).lower())
            if gesto not in (APERTO_LONGO, APERTO_CURTO) or (
                    lido == PS_BUTTON and gesto != APERTO_LONGO):
                continue
            saida.setdefault(lido, (gesto, str(mod)))
        return saida

    def prazo_do_atalho_s(self, botao: str, de: str | None) -> float:
        longo = DEFAULT_LONGO_S
        if self.prazo_do_longo_s is not None:
            try:
                longo = float(self.prazo_do_longo_s(de))
            except Exception as exc:
                logger.debug("prazo_do_longo_sem_resposta", err=str(exc))
        if botao != PS_BUTTON:
            return longo
        prazo = max(longo, self.config.ps_toque_curto_teto_ms / 1000)
        saida_ms = self.config.ps_saida_ms
        if saida_ms > 0:
            prazo = min(prazo, (saida_ms - FOLGA_DO_ATALHO_ANTES_DA_SAIDA_MS) / 1000)
        return prazo

    def _os_atalhos(
        self, aperto: _Aperto, reais: frozenset[str], *, t: float, de: str | None, lido: bool
    ) -> str | None:
        atalhos = self._atalhos()
        estado = self._do_atalho(de)
        if not lido:
            estado.soltos_vistos.clear()
            if estado.atual is not None:
                estado.atual.vale = False
        if not atalhos:
            estado.atual = None
            return None
        disparou = self._o_atalho_deste_tique(aperto, estado, atalhos, reais, t=t, de=de)
        if lido:
            estado.soltos_vistos |= {b for b in atalhos if b not in reais}
        return disparou

    def _o_atalho_deste_tique(
        self, aperto: _Aperto, estado: _DoAtalho, atalhos: dict[str, tuple[str, str]],
        reais: frozenset[str], *, t: float, de: str | None,
    ) -> str | None:
        novos = reais - aperto.vistos
        a = estado.atual
        if a is None:
            subiram = [b for b in atalhos if b in novos]
            if not subiram:
                return None
            botao = subiram[0]
            gesto, mod = atalhos[botao]
            a = estado.atual = _OAtalho(
                botao, gesto, mod, t,
                vale=len(subiram) == 1 and botao in estado.soltos_vistos and not novos - {botao})
            if botao == PS_BUTTON:
                estado.ps_disparado_por = None
        if a.botao in reais:
            acorde = a.botao == PS_BUTTON and (aperto.ps_combo_fired or aperto.ps_outro_botao)
            if not a.disparado and (acorde or novos - {a.botao}):
                a.vale = False
            if (a.vale and not a.disparado and a.gesto == APERTO_LONGO
                    and t - a.desde >= self.prazo_do_atalho_s(a.botao, de)):
                return self._disparar_o_atalho(estado, a, t=t, de=de)
            return None
        estado.atual = None
        if (a.vale and not a.disparado and a.gesto == APERTO_CURTO
                and t - a.desde < self.prazo_do_atalho_s(a.botao, de)):
            return self._disparar_o_atalho(estado, a, t=t, de=de)
        return None

    def _disparar_o_atalho(
        self, estado: _DoAtalho, a: _OAtalho, *, t: float, de: str | None
    ) -> str:
        a.disparado = True
        if a.botao == PS_BUTTON:
            estado.ps_disparado_por = a.mod
        logger.info("atalho_da_extensao", mod=a.mod, botao=a.botao, gesto=a.gesto,
                    held_ms=round((t - a.desde) * 1000, 1), **_de(de))
        self._chamar_o_atalho(a.mod, de=de)
        return "atalho_da_extensao"

    def _tirar_o_atalho_do_ps(self, de: str | None) -> str | None:
        estado = self._do_atalho(de)
        mod, estado.ps_disparado_por = estado.ps_disparado_por, None
        return mod

    def _desfazer_o_atalho(
        self, mod: str | None, *, de: str | None, held_ms: float | None = None
    ) -> None:
        saida_ms = self.config.ps_saida_ms
        if mod is None or (held_ms is not None and not 0 < saida_ms <= held_ms):
            return
        logger.info("atalho_da_extensao_desligado_pela_saida", mod=mod, **_de(de))
        self._chamar_o_atalho(mod, de=de, so_desligar=True)

    def _chamar_o_atalho(self, mod: str, *, de: str | None, so_desligar: bool = False) -> None:
        cb = self.on_atalho_da_extensao
        if cb is None:
            return
        try:
            result = cb(de, mod, so_desligar=so_desligar)
            if asyncio.iscoroutine(result):
                lancar_a_corrotina_do_gesto("atalho_da_extensao", result, self._tarefas, de=de)
        except Exception as exc:
            logger.warning("hotkey_callback_failed", combo="atalho_da_extensao", err=str(exc),
                           **_de(de))


APERTO_LONGO = "Aperto longo"
APERTO_CURTO = "Aperto curto"
DEFAULT_LONGO_S = 0.5
FOLGA_DO_ATALHO_ANTES_DA_SAIDA_MS = 500
_COMO_O_CONTROLE_LE = {"l2": "l2_btn", "r2": "r2_btn"}


@dataclass
class _OAtalho:

    botao: str
    gesto: str
    mod: str
    desde: float
    vale: bool
    disparado: bool = False


@dataclass
class _DoAtalho:

    soltos_vistos: set[str] = field(default_factory=set)
    atual: _OAtalho | None = None
    ps_disparado_por: str | None = None


__all__ = [
    "APERTO_CURTO",
    "APERTO_LONGO",
    "DEFAULT_BUFFER_MS",
    "DEFAULT_COMBO_GAMEMODE",
    "DEFAULT_COMBO_MASCARA",
    "DEFAULT_COMBO_NEXT",
    "DEFAULT_COMBO_PONTE",
    "DEFAULT_COMBO_PREV",
    "DEFAULT_PS_SAIDA_MS",
    "FOLGA_DO_ATALHO_ANTES_DA_SAIDA_MS",
    "PS_BUTTON",
    "PS_DESLIGA_PELO_RADIO_MS",
    "HotkeyConfig",
    "HotkeyManager",
    "lancar_a_corrotina_do_gesto",
    "quem_faz_o_gesto",
]
