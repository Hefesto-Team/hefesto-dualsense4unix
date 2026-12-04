"""Hotkey Manager consumindo eventos de botão do próprio event bus.

Escuta `EventTopic.BUTTON_DOWN` (entregue pelo poll loop no futuro — em
W1.2 o loop só publica state.update; em W8.1 consolidamos detecção de
botão via diff de estados consecutivos, mantendo compat com o bus).

Política (V2-4 + V3-2 + FEAT-HOTKEY-STEAM-01):
  - Os combos next/prev (PS + D-pad) estão LIGADOS desde o
    FEAT-HOTKEY-PROFILE-CYCLE-01 — trocam o perfil ativo via
    `ProfileManager.activate` (ver daemon/subsystems/hotkey.py). NÃO há
    leitura de `daemon.toml`; config efetiva vem de env vars + IPC
    daemon.reload.
  - Modo jogo: PS + Options suspende a emulação.
  - Buffer de 150ms (V3-2): pressionar PS solo atrasa repasse ao uinput
    pra aguardar possível segundo botão; se passou o buffer, libera.
  - Em modo emulação (uinput gamepad virtual ativo), os outros membros do
    combo sagrado não chegam ao gamepad virtual daquele controle enquanto o
    PS está apertado: `combo_buttons_active(..., de=<MAC>)`, chamado pelo
    `dispatch_gamepad` (P1) e pelo `forward_all` do co-op (P2 a P4).
  - PS solo (FEAT-HOTKEY-STEAM-01): se PS é pressionado e solto sem
    combo em `buffer_ms`, dispara `on_ps_solo` (default: abrir/focar
    Steam). Detecção: após o release do PS sem combo ter disparado.
  - TETO do toque curto (PS-TOQUE-CURTO-01): o release só é toque se o
    hold couber em `ps_toque_curto_teto_ms` (700 ms). Acima disso é o
    gesto de RELIGAR o controle, não um toque — nada dispara, e o
    journal diz `ps_solo_ignorado_hold_longo`.
  - PS + R3 (FEAT-HOTKEY-PONTE-CYCLE-01): o próximo MODO da barra da aba
    Jogar, os seis na ordem da barra. Ver
    `daemon/subsystems/hotkey.py:build_next_bridge_callback` para o que o
    gesto pode e o que NÃO pode prometer.

Vocabulário completo dos gestos:
    PS sozinho          abre/foca a Steam (toque de até 700 ms)
    PS + cima / baixo   perfil seguinte / anterior
    PS + L3             livre: nada de fábrica, a aba Navegação lhe dá um ato
    PS + R3             o modo à direita na barra da aba Jogar, para todos os controles
    PS + Options        modo jogo
    PS segurado 10 s   desliga aquele controle (backend)
R1, L1, R2, L2 e `dpad_left`/`dpad_right` comandam os acessórios (`gestos_dos_acessorios.py`).

Todos valem em QUALQUER um dos quatro controles (`D-2709-O-PS-R3-EM-QUALQUER-
CONTROLE`, O-MODO-XBOX-NAO-E-QUEDA-02, item 5): cada controle tem o aperto dele
(`observe(..., de=<MAC>)`), e o ato pergunta de quem é o gesto por
`quem_faz_o_gesto`.

Sem hardware físico nesta sprint: manager consome payload genérico
`{"buttons": set[str]}` oriundo do event bus, facilitando testes.
"""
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
ENV_PS_TOQUE_CURTO_TETO_MS = "HEFESTO_DUALSENSE4UNIX_PS_TOQUE_CURTO_TETO_MS"


def _teto_do_toque_curto_do_ambiente() -> int:
    """Resolve o teto do toque curto: env var se legível, senão o default."""
    return numero_do_ambiente(ENV_PS_TOQUE_CURTO_TETO_MS, DEFAULT_PS_TOQUE_CURTO_TETO_MS, piso=0)


DEFAULT_COMBO_GAMEMODE = ("ps", "options")
DEFAULT_COMBO_PONTE = ("ps", "r3")
DEFAULT_COMBO_MASCARA = ("ps", "l3")


_QUEM_FAZ_O_GESTO: ContextVar[str | None] = ContextVar(
    "hefesto_quem_faz_o_gesto", default=None
)


def quem_faz_o_gesto() -> str | None:
    """O MAC do controle que fez o gesto em curso, ou None fora de um gesto."""
    return _QUEM_FAZ_O_GESTO.get()


def _de(uniq: str | None) -> dict[str, str]:
    """O campo `de` do diário: o controle do gesto, quando se sabe qual."""
    return {"de": uniq} if uniq else {}


def _o_gesto_acabou(
    nome: str, de: str | None, tarefas: set[asyncio.Task[Any]], tarefa: asyncio.Task[Any]
) -> None:
    """O fim da corrotina de um gesto: sai do conjunto e a falha vai ao diário com a pilha."""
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
    """Põe a corrotina do gesto no laço de agora, com dono: `tarefas` guarda a referência forte.

    A falha sai como `hotkey_callback_failed` com o `combo`, o `de` e a pilha. Sem laço rodando,
    a corrotina é fechada e o diário diz `hotkey_callback_sem_laco`.
    """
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
    """O aperto de UM controle: os combos em formação e o ciclo do PS dele."""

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
    """Detecta combos a partir do snapshot atual de botões pressionados."""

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

    _apertos: dict[str | None, _Aperto] = field(default_factory=dict)
    _trava_dos_apertos: threading.Lock = field(
        default_factory=threading.Lock, init=False, repr=False, compare=False)
    _gestos: GestosDosAcessorios | None = field(default=None, init=False, repr=False)
    _tarefas: set[asyncio.Task[Any]] = field(
        default_factory=set, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.gestos_valem is not None and self.on_gesto is not None:
            self._gestos = GestosDosAcessorios(
                valem=self.gestos_valem, emitir=self.on_gesto, relogio=self.relogio
            )

    def gestos_valem_agora(self) -> bool:
        """Há modificação de acessórios com aparelho: os gestos do PS valem (barato, por tique)."""
        return self._gestos is not None and self._gestos.valem()

    def _combos_configurados(self) -> dict[str, frozenset[str]]:
        """Mapa nome→botões dos combos LIGADOS. Tupla vazia = combo desligado.

        FONTE ÚNICA dos combos: `observe` e `combo_buttons_active` leem daqui.
        Antes cada um repetia a lista de tuplas na mão, e um combo novo entrava
        num e faltava nos outros — o gesto disparava e ainda deixava vazar o
        membro (dpad→seta, options→Meta) para o desktop, que é exatamente o
        defeito que o FEAT-HOTKEY-COMBO-NO-LEAK-01/02 curou para os combos que
        existiam na época.

        O filtro por tupla não-vazia vale para TODOS: `frozenset()` vazio é
        subconjunto de qualquer coisa e dispararia a cada tick (antes só o
        `gamemode` tinha essa guarda, e `next_profile=()` — o estado
        disabled_until_wired de outrora — disparava sem parar).
        """
        bruto: dict[str, tuple[str, ...]] = {
            "next": self.config.next_profile,
            "prev": self.config.prev_profile,
            "gamemode": self.config.gamemode_toggle,
            "ponte": self.config.next_bridge,
            "mascara": self.config.next_mask,
        }
        if self.combos_da_maquina is not None:
            bruto = self._com_a_tabela_da_maquina(bruto)
        return {
            nome: frozenset(b.lower() for b in tupla)
            for nome, tupla in bruto.items()
            if tupla
        }

    def _com_a_tabela_da_maquina(
        self, bruto: dict[str, tuple[str, ...]]
    ) -> dict[str, tuple[str, ...]]:
        """Tira os de fábrica que o usuário removeu e acrescenta os novos, pela mesma tabela.

        Um combo removido sai daqui, e por isso nem dispara nem cala o botão no jogo: o
        `combo_buttons_active` lê a mesma lista. Tabela ilegível deixa os de fábrica valendo.
        """
        from hefesto_dualsense4unix.core.acoes_do_gesto import GESTOS

        try:
            ativos = dict(self.combos_da_maquina() or {}) if self.combos_da_maquina else {}
        except Exception as exc:
            logger.warning("hotkey_tabela_da_maquina_ilegivel", err=str(exc))
            return bruto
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
    ) -> str | None:
        """Processa snapshot de botões. Retorna nome do evento disparado.

        ``gatilhos`` = ``(L2, R2)`` de 0 a 255 do mesmo controle: sem eles os gestos dos acessórios
        só leem o botão digital dos gatilhos. ``lido`` diz que a mão veio de uma leitura de
        verdade: só a mão lida mostra o PS solto que arma a saída de emergência.
        """
        t = now if now is not None else self.relogio()
        aperto = self._aperto_de(de)
        marca = _QUEM_FAZ_O_GESTO.set(de)
        try:
            return self._observe_o_aperto(
                aperto, pressed, t=t, de=de, gatilhos=gatilhos, lido=lido)
        finally:
            _QUEM_FAZ_O_GESTO.reset(marca)

    def _aperto_de(self, de: str | None) -> _Aperto:
        with self._trava_dos_apertos:
            aperto = self._apertos.get(de)
            if aperto is None:
                aperto = self._apertos[de] = _Aperto()
            return aperto

    def soltar_quem_saiu(self, ficam: Iterable[str | None]) -> None:
        """Esquece o aperto de quem não foi lido neste tique; o fio da entrada também o cria."""
        manter = set(ficam)
        with self._trava_dos_apertos:
            for chave in [c for c in self._apertos if c not in manter]:
                del self._apertos[chave]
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
        """O corpo do :meth:`observe`, sobre o aperto de um controle."""
        buttons = frozenset(str(b).lower() for b in pressed)
        ps_now = PS_BUTTON in buttons
        reais = buttons
        if not lido:
            aperto.ps_solto_visto = False
        elif not ps_now:
            aperto.ps_solto_visto = True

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
        aperto.vistos = reais

        ps_event = self._observe_ps_solo(
            aperto, ps_now=ps_now, buttons=buttons, t=t, combo_fired=combo_fired, de=de
        )

        return combo_fired or ps_event or da_janela or espera_vencida

    def _o_ps_ja_estava(self, aperto: _Aperto, combo: frozenset[str], t: float) -> bool:
        """O PS do combo estava segurado há `buffer_ms` ou mais: o segundo botão dispara na borda.

        O amortecedor existe para dois botões que chegam juntos; com o PS segurado antes, o toque
        curto no outro botão do atalho já é o gesto.
        """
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
        """Roda a máquina dos gestos neste tique e acerta o PS: com gesto, ele não abre a Steam."""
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
        """O PS sozinho: abre a Steam já ou, com a camada, espera 0,4 s pelo segundo toque."""
        espera = self._gestos.ps_espera_s(de) if self._gestos is not None else 0.0
        if espera > 0:
            aperto.ps_solo_ate = t + espera
            logger.info("ps_solo_espera_a_camada", espera_ms=round(espera * 1000), **_de(de))
            return ""
        logger.info("ps_solo_released", **campos, **_de(de))
        self._fire_ps_solo()
        return "ps_solo"

    def _ps_travado_s(self, de: str | None) -> float:
        """A espera do PS travado deste controle, em segundos; zero = desligado. Nunca levanta."""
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
        """A janela do PS travado deste tique: ``(o PS vale como apertado, evento da janela)``.

        Aberta pelo toque curto do PS (ver :meth:`_observe_ps_solo`). Dura a espera escolhida e
        se estende enquanto um parceiro do gesto estiver segurado. Fecha sem gesto: o toque do PS
        era um PS sozinho, e ele dispara agora (ou o PS apertado de verdade tomou o lugar dele).
        """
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
        """Detecta o pattern press-then-release do PS sem combo, e a saída do PS segurado."""
        if ps_now:
            if aperto.ps_pressed_at is None:
                aperto.ps_pressed_at = t
            return self._a_saida(aperto, t=t, de=de)

        if aperto.ps_pressed_at is None:
            aperto.ps_combo_fired = False
            aperto.ps_outro_botao = False
            return None

        pressed_at = aperto.ps_pressed_at
        fired_during = aperto.ps_combo_fired
        outro_botao = aperto.ps_outro_botao
        aperto.ps_pressed_at = None
        aperto.ps_combo_fired = False
        aperto.ps_outro_botao = False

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

    def _a_saida(self, aperto: _Aperto, *, t: float, de: str | None) -> str | None:
        """A saída de emergência de uma mão: o PS de verdade, sozinho, segurado por ``ps_saida_ms``.

        Dispara uma vez, no tique em que o prazo vence, sem esperar a soltura, e marca o aperto
        como usado: a soltura não abre a Steam nem a janela do PS travado. Não arma no PS que já
        chegou apertado (``ps_solto_visto``), nem com acorde, acessório ou outro botão no aperto.
        """
        prazo_ms = self.config.ps_saida_ms
        pressed_at = aperto.ps_pressed_at
        if (
            prazo_ms <= 0
            or pressed_at is None
            or not aperto.ps_solto_visto
            or aperto.ps_combo_fired
            or aperto.ps_outro_botao
            or (t - pressed_at) * 1000 < prazo_ms
        ):
            return None
        aperto.ps_combo_fired = True
        logger.info("ps_saida", held_ms=round((t - pressed_at) * 1000, 1), **_de(de))
        cb = self.on_saida
        if cb is None:
            return "ps_saida"
        try:
            result = cb()
            if asyncio.iscoroutine(result):
                lancar_a_corrotina_do_gesto("ps_saida", result, self._tarefas, de=de)
        except Exception as exc:
            logger.warning("hotkey_callback_failed", combo="ps_saida", err=str(exc), **_de(de))
        return "ps_saida"

    def combo_buttons_active(
        self,
        pressed: Iterable[str],
        *,
        de: str | None = None,
        gatilhos: tuple[int, int] | None = None,
        now: float | None = None,
    ) -> frozenset[str]:
        """Os membros do combo PS+X que o controle `de` segura: não vão à emulação.

        O latch é do aperto DAQUELE controle (D-2809-OS-ATALHOS-TEM-UM-APERTO-POR-
        CONTROLE): o PS + R3 do P2 não cala o R3 do P1. Entra quem aperta junto
        com o PS e sai quando o próprio botão solta, mesmo que o PS solte antes.
        """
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
        """Os eixos de gatilho (``l2``, ``r2``) que o gesto de ``de`` cala ao jogo, por controle."""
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
        """Resolve o callback de um combo. Devolve (conhecido, callback).

        DESPACHO POR DICIONÁRIO, e não cadeia de ifs. A cadeia anterior
        terminava num `else: cb = self.on_prev` — ou seja, QUALQUER combo que
        não fosse "gamemode" nem "next" caía no perfil ANTERIOR. Um combo novo
        (o da ponte, por exemplo) trocaria o perfil do usuário para trás no meio da
        partida, silenciosamente. Aqui, nome desconhecido é `(False, None)`:
        não dispara nada e deixa rastro no journal.

        `gamemode` é o PS + Options (FEAT-EMULATION-GAMEMODE-COMBO-01): alterna a supressão.
        """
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


__all__ = [
    "DEFAULT_BUFFER_MS",
    "DEFAULT_COMBO_GAMEMODE",
    "DEFAULT_COMBO_MASCARA",
    "DEFAULT_COMBO_NEXT",
    "DEFAULT_COMBO_PONTE",
    "DEFAULT_COMBO_PREV",
    "DEFAULT_PS_SAIDA_MS",
    "PS_BUTTON",
    "PS_DESLIGA_PELO_RADIO_MS",
    "HotkeyConfig",
    "HotkeyManager",
    "lancar_a_corrotina_do_gesto",
    "quem_faz_o_gesto",
]
