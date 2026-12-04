"""Subsystem Mouse — emulação de mouse+teclado virtual via uinput."""
from __future__ import annotations

import contextlib
import time
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from hefesto_dualsense4unix.core import ativacao_de_botao, filtro_de_botao, acessivel
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)


def start_mouse_emulation(daemon: DaemonProtocol) -> bool:
    """Cria device virtual de mouse+teclado (FEAT-MOUSE-01). Idempotente."""
    if daemon._mouse_device is not None:
        return True
    try:
        from hefesto_dualsense4unix.integrations.uinput_mouse import UinputMouseDevice

        device = UinputMouseDevice(
            mouse_speed=daemon.config.mouse_speed,
            scroll_speed=daemon.config.mouse_scroll_speed,
            poll_hz=daemon.config.poll_hz,
        )
    except Exception as exc:
        logger.warning("mouse_emulation_import_failed", err=str(exc))
        return False
    if not device.start():
        logger.warning("mouse_emulation_start_failed")
        return False
    daemon._mouse_device = device
    daemon.config.mouse_emulation_enabled = True
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.utils.session import save_mouse_emulation

        save_mouse_emulation(
            True,
            speed=daemon.config.mouse_speed,
            scroll_speed=daemon.config.mouse_scroll_speed,
        )
    logger.info(
        "mouse_emulation_started",
        speed=daemon.config.mouse_speed,
        scroll_speed=daemon.config.mouse_scroll_speed,
    )
    return True


def stop_mouse_emulation(daemon: DaemonProtocol, *, persist: bool = True) -> None:
    """Para e descarta o dispositivo virtual. Idempotente."""
    if daemon._mouse_device is None:
        return
    with contextlib.suppress(Exception):
        daemon._mouse_device.stop()
    daemon._mouse_device = None
    daemon.config.mouse_emulation_enabled = False
    if persist:
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.utils.session import save_mouse_emulation

            save_mouse_emulation(False)
    logger.info("mouse_emulation_stopped", persist=persist)


def _entregar_o_ajuste(daemon: Any, device: Any) -> None:
    """Entrega ao device o ajuste do cursor que vale AGORA (e a época dele). Nunca levanta."""
    try:
        from hefesto_dualsense4unix.integrations.uinput_mouse import ajuste_ativo

        ajuste, epoca = ajuste_ativo(getattr(daemon, "store", None))
        device.definir_ajuste(ajuste, epoca)
    except Exception as exc:
        logger.warning("cursor_ajuste_falhou", err=str(exc))


def soltar_o_mouse(daemon: Any) -> None:
    """Solta o clique travado do mouse virtual, no desktop e na tabela. Nunca levanta."""
    tabela = getattr(daemon, "_tabela_no_jogo", None)
    for device in (getattr(daemon, "_mouse_device", None), getattr(tabela, "_mouse", None)):
        _soltar_o_travado(device)


def soltar_o_cursor(daemon: Any) -> None:
    """Solta o clique travado e as teclas do analógico, no desktop e na tabela, de quem perdeu
    o controle, suspendeu a emulação ou saiu do jogo. Nunca levanta."""
    soltar_o_mouse(daemon)
    soltar_as_teclas_do_analogico(daemon)


def soltar_os_virtuais_do_desktop(daemon: Any) -> None:
    """Solta toda tecla e todo clique que o mouse e o teclado do desktop seguram. Nunca levanta.

    Um dono só da borda em que o laço deixa de alimentá-los: a queda do controle, a pausa,
    o Modo Nativo, a emulação suspensa e o pad virtual que assume.
    """
    soltar_o_cursor(daemon)
    mouse = getattr(daemon, "_mouse_device", None)
    teclado = getattr(daemon, "_keyboard_device", None)
    soltas = []
    if mouse is not None:
        soltas.append(mouse.soltar_o_que_segura)
    if teclado is not None:
        soltas.append(lambda: teclado.dispatch(frozenset()))
    for soltar in soltas:
        try:
            soltar()
        except OSError as exc:
            logger.warning("desktop_soltar_falhou", err=str(exc))


def _soltar_o_travado(device: Any) -> None:
    """Solta o clique travado de um mouse virtual (ou de nenhum). Nunca levanta."""
    solta = getattr(device, "soltar_o_clique_travado", None)
    if solta is not None:
        with contextlib.suppress(OSError):
            solta()


def dispatch_mouse(daemon: DaemonProtocol, state: Any, buttons_pressed: frozenset[str]) -> None:
    """Traduz o estado do controle em eventos de mouse+teclado virtual.

    Chamado pelo poll loop a cada tick se _mouse_device não for None.
    Não relança exceções — falhas são logadas como warning.
    """
    device = daemon._mouse_device
    if device is None:
        return
    _entregar_o_ajuste(daemon, device)
    try:
        device.dispatch(
            lx=state.raw_lx,
            ly=state.raw_ly,
            rx=state.raw_rx,
            ry=state.raw_ry,
            l2=state.l2_raw,
            r2=state.r2_raw,
            buttons=buttons_pressed | _teclas_dos_outros_no_mouse(daemon, device),
        )
    except Exception as exc:
        logger.warning("mouse_dispatch_failed", err=str(exc))
    reader = getattr(daemon, "_touchpad_reader", None)
    consume = getattr(reader, "consume_motion", None)
    if consume is not None:
        try:
            dx, dy = consume()
            if dx or dy:
                device.emit_touchpad_move(dx, dy)
        except Exception as exc:
            logger.warning("touchpad_move_dispatch_failed", err=str(exc))
    mover_o_cursor_pelo_giro(daemon, buttons_pressed)


PECA_DO_DESKTOP = "desktop"


def _cursor_do_desktop(daemon: Any) -> Any:
    """O nó do cursor que o touchpad move com o pad virtual de pé, criado na primeira vez.

    O mouse virtual do desktop não coexiste com o pad virtual, então o touchpad tem um nó só dele
    (`CursorDoToque`). Falha ao criar devolve `None` e vale até o pad cair. Nunca levanta.
    """
    cursor = getattr(daemon, "_cursor_do_desktop", None)
    if cursor is not None:
        return cursor or None
    try:
        from hefesto_dualsense4unix.integrations.uinput_mouse import CursorDoToque

        novo = CursorDoToque()
        daemon._cursor_do_desktop = novo if novo.start() else False
    except Exception as exc:
        logger.warning("cursor_do_desktop_falhou", err=str(exc))
        daemon._cursor_do_desktop = False
    return daemon._cursor_do_desktop or None


def dispatch_touchpad_no_desktop(daemon: Any) -> None:
    """Com o pad virtual de pé e fora do jogo, o touchpad do P1 move o cursor e clica.

    Só quando o leitor é o dono do cursor (`ponteiro_do_sistema` falso); com o sistema dono, o hub
    solta o nó do touchpad (`toque_do_computador`) e o sistema move e clica. Nunca levanta.
    """
    reader = getattr(daemon, "_touchpad_reader", None)
    if reader is None:
        return
    if getattr(reader, "ponteiro_do_sistema", False):
        soltar_o_touchpad_do_desktop(daemon)
        return
    cursor = _cursor_do_desktop(daemon)
    if cursor is None:
        discard_touchpad_motion(daemon)
        return
    try:
        from hefesto_dualsense4unix.integrations.uinput_mouse import (
            DEFAULT_MOUSE_SPEED,
            TOUCHPAD_SENSITIVITY,
        )

        dx, dy = reader.consume_motion()
        if dx or dy:
            config = getattr(daemon, "config", None)
            velocidade = getattr(config, "mouse_speed", DEFAULT_MOUSE_SPEED)
            fator = TOUCHPAD_SENSITIVITY * (velocidade / DEFAULT_MOUSE_SPEED)
            cursor.mover(dx * fator, dy * fator, peca=PECA_DO_DESKTOP)
        cursor.clicar(PECA_DO_DESKTOP, bool(reader.regions_pressed()))
        cursor.conferir()
    except Exception as exc:
        logger.warning("touchpad_no_desktop_falhou", err=str(exc))


def soltar_o_touchpad_do_desktop(daemon: Any, *, destruir: bool = False) -> None:
    """O touchpad volta ao pad virtual: o clique sai e o movimento acumulado se perde.

    `destruir` também derruba o nó. Nunca levanta.
    """
    cursor = getattr(daemon, "_cursor_do_desktop", None)
    if cursor:
        try:
            cursor.clicar(PECA_DO_DESKTOP, False)
            if destruir:
                cursor.stop()
        except Exception as exc:
            logger.warning("touchpad_no_desktop_soltar_falhou", err=str(exc))
    if destruir and cursor is not None:
        daemon._cursor_do_desktop = None
    discard_touchpad_motion(daemon)


def _teclas_dos_outros_no_mouse(daemon: Any, device: Any) -> frozenset[str]:
    """Dos controles que não são o P1, os botões que o mouse do desktop faz virar tecla.

    As setas do direcional e o Enter e o Esc do toque valem para todo controle. O clique, o
    cursor e os botões que o ajuste prende ao cursor seguem só do P1. Nunca levanta.
    """
    from hefesto_dualsense4unix.integrations.uinput_mouse import botoes_do_cursor

    teclas = frozenset(getattr(device, "_mapa_dpad", None) or ()) | frozenset(
        getattr(device, "_mapa_tap", None) or ())
    if not teclas:
        return frozenset()
    dos_outros = botoes_dos_outros_controles(daemon, mouse_ligado=_mouse_ligado(daemon))
    return (dos_outros & teclas) - botoes_do_cursor(getattr(daemon, "store", None))


def botoes_com_os_gatilhos(botoes: frozenset[str], l2: int, r2: int) -> frozenset[str]:
    """Os botões apertados, com `l2`/`r2` quando o gatilho passa do limiar.

    O único lugar onde o curso vira o nome da linha, pelo limiar de
    `uinput_mouse.gatilho_apertado`: o mouse e o teclado leem o gatilho pelo nome.
    """
    from hefesto_dualsense4unix.integrations.uinput_mouse import gatilho_apertado

    extra = {nome for nome, bruto in (("l2", l2), ("r2", r2)) if gatilho_apertado(bruto)}
    return frozenset(botoes) | extra if extra else frozenset(botoes)


ESPACO_DA_TABELA = "tabela"
ESPACO_DO_MOTOR = "acessivel"


def _agora() -> float:
    """O relógio do laço da tabela (um nome só para os testes trocarem)."""
    return time.monotonic()


def _com_o_modo(
    store: Any, uniq: str | None, botoes: frozenset[str], l2: int, r2: int,
    espaco: str = ESPACO_DA_TABELA,
) -> tuple[frozenset[str], int, int]:
    """O filtro e o modo (alternar, repetir, longo, duplo) deste controle, ANTES de a tabela somar.

    A tabela lê os botões como o controle os aperta (sem a troca de botões), então guarda
    o estado do mouse à parte do pad virtual: o filtro primeiro, como no pad, e o modo depois.
    """
    agora = _agora()
    botoes, l2, r2, _ = filtro_de_botao.traduzir(
        store, uniq, botoes, l2, r2, agora, espaco=espaco)
    botoes, l2, r2, _ = ativacao_de_botao.traduzir(
        store, uniq, botoes, l2, r2, agora, espaco=espaco)
    return botoes, l2, r2


class TabelaNoJogo:
    """A tabela de botões da aba Navegação agindo JUNTO com o jogo (a chave «Também no jogo»).

    Com o gamepad virtual despachando, o laço pula a emulação de desktop e o `_mouse_device`
    nem existe (ligá-lo derrubaria o gamepad virtual): esta classe abre um mouse e um teclado
    PRIVADOS, só com a chave ligada. Cada controle aperta as próprias linhas (a união de P1 a
    P4; o gatilho vira `l2`/`r2` por `uinput_mouse.gatilho_apertado`), com a borda por código:
    dois controles no mesmo clique soltam quando o último solta. O cursor e a rolagem andam só
    pelo P1, se a linha do analógico escolheu o token. A tabela vem do perfil EFETIVO; a chave
    não obedece à Função do teclado nem à supressão do perfil do jogo, e cala com «Suspender
    mouse e teclado» (`despachar_no_jogo`).
    """

    espaco = ESPACO_DA_TABELA

    def __init__(self, button_actions: Any, key_bindings: Any, *, ligada: bool) -> None:
        self.ligada = bool(ligada)
        self._ler_a_tabela(button_actions, key_bindings)
        self._mouse: Any = None
        self._teclado: Any = None
        self._desistiu = False
        self._store: Any = None

    def _ler_a_tabela(self, button_actions: Any, key_bindings: Any) -> None:
        self._do_mouse, self._do_teclado, _sem_dono = acoes.resolver(button_actions, key_bindings)
        self._calados = acoes.botoes_calados(button_actions, key_bindings)
        self._teclas_dos_analogicos = acoes.teclas_dos_analogicos(self._do_mouse)

    def _entregar_a_tabela(self, mouse: Any, teclado: Any) -> None:
        from hefesto_dualsense4unix.profiles.manager import resolve_key_bindings

        mouse.set_button_actions(self._do_mouse, self._calados | frozenset(self._do_teclado))
        ligacoes = resolve_key_bindings({b: list(t) for b, t in self._do_teclado.items()})
        for nome, tecla in self._teclas_dos_analogicos.items():
            ligacoes[nome] = (tecla,)
        teclado.set_bindings(ligacoes)

    def _abrir(self, daemon: Any) -> bool:
        if self._mouse is not None and self._teclado is not None:
            return True
        if self._desistiu:
            return False
        try:
            from hefesto_dualsense4unix.integrations.uinput_keyboard import (
                UinputKeyboardDevice,
            )
            from hefesto_dualsense4unix.integrations.uinput_mouse import UinputMouseDevice

            cfg = daemon.config
            mouse = UinputMouseDevice(
                mouse_speed=cfg.mouse_speed,
                scroll_speed=cfg.mouse_scroll_speed,
                poll_hz=cfg.poll_hz,
            )
            teclado = UinputKeyboardDevice()
            from hefesto_dualsense4unix.daemon.subsystems.keyboard import (
                atendente_do_teclado_na_tela,
            )

            teclado.virtual_token_callback = atendente_do_teclado_na_tela(daemon)
            if not mouse.start() or not teclado.start():
                with contextlib.suppress(Exception):
                    mouse.stop()
                with contextlib.suppress(Exception):
                    teclado.stop()
                self._desistiu = True
                logger.warning("tabela_no_jogo_sem_uinput")
                return False
            self._entregar_a_tabela(mouse, teclado)
        except Exception as exc:
            self._desistiu = True
            logger.warning("tabela_no_jogo_abrir_falhou", err=str(exc))
            return False
        self._mouse, self._teclado = mouse, teclado
        logger.info("tabela_no_jogo_aberta")
        return True

    def soltar(self) -> None:
        """Solta tudo o que a tabela mantém apertado. Idempotente; nunca levanta."""
        ativacao_de_botao.esquecer(self._store, espaco=self.espaco)
        filtro_de_botao.esquecer(self._store, espaco=self.espaco)
        if self._teclado is not None:
            with contextlib.suppress(Exception):
                self._teclado.dispatch(frozenset())
        if self._mouse is not None:
            with contextlib.suppress(Exception):
                self._mouse.dispatch(
                    lx=128, ly=128, rx=128, ry=128, l2=0, r2=0, buttons=frozenset())
            solta = getattr(self._mouse, "soltar_o_clique_travado", None)
            if solta is not None:
                with contextlib.suppress(OSError):
                    solta()

    def fechar(self) -> None:
        """Solta e destrói os dois devices. Idempotente."""
        self.soltar()
        for dispositivo in (self._mouse, self._teclado):
            if dispositivo is not None:
                with contextlib.suppress(Exception):
                    dispositivo.stop()
        self._mouse = None
        self._teclado = None

    def tick(self, daemon: Any, state: Any, botoes_do_p1: frozenset[str]) -> None:
        """Um tique COM o jogo: a união dos controles aperta as linhas da tabela."""
        if not self.ligada or not self._abrir(daemon):
            return
        self._despachar(daemon, state, *self._juntar(daemon, state, botoes_do_p1))

    def _de_cada_um(
        self, daemon: Any, uniq: str | None, botoes: frozenset[str], l2: int, r2: int,
    ) -> tuple[frozenset[str], int, int]:
        """O que um controle aperta, antes do filtro e do modo do botão. A tabela não mexe."""
        return botoes, l2, r2

    def _depois_do_modo(
        self, uniq: str | None, botoes: frozenset[str], l2: int, r2: int,
    ) -> tuple[frozenset[str], int, int]:
        return botoes, l2, r2

    def _juntar(
        self, daemon: Any, state: Any, botoes_do_p1: frozenset[str],
    ) -> tuple[frozenset[str], int, int, Any]:
        """Os botões de todos neste tique: ``(conjunto, l2, r2, outros)``, gatilhos do primeiro."""
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import primary_identity
        from hefesto_dualsense4unix.daemon.subsystems.poll import gatilhos_de_cada_controle

        l2 = int(getattr(state, "l2_raw", 0) or 0)
        r2 = int(getattr(state, "r2_raw", 0) or 0)
        store = self._store = getattr(daemon, "store", None)
        com_modo = ativacao_de_botao.alguma(store) or filtro_de_botao.alguma(store)
        primeiro = primary_identity(daemon)
        botoes_do_p1, l2, r2 = self._de_cada_um(daemon, primeiro, botoes_do_p1, l2, r2)
        if com_modo:
            botoes_do_p1, l2, r2 = _com_o_modo(
                store, primeiro, botoes_do_p1, l2, r2, self.espaco)
        botoes_do_p1, l2, r2 = self._depois_do_modo(primeiro, botoes_do_p1, l2, r2)
        conjunto = botoes_com_os_gatilhos(botoes_do_p1, l2, r2)
        outros = gatilhos_de_cada_controle(daemon)
        for uniq, (botoes, outro_l2, outro_r2) in outros.items():
            botoes, outro_l2, outro_r2 = self._de_cada_um(daemon, uniq, botoes, outro_l2, outro_r2)
            if com_modo:
                botoes, outro_l2, outro_r2 = _com_o_modo(
                    store, uniq, botoes, outro_l2, outro_r2, self.espaco)
            botoes, outro_l2, outro_r2 = self._depois_do_modo(uniq, botoes, outro_l2, outro_r2)
            conjunto |= botoes_com_os_gatilhos(botoes, outro_l2, outro_r2)
        return conjunto, l2, r2, outros

    def _despachar(
        self, daemon: Any, state: Any, conjunto: frozenset[str], l2: int, r2: int, outros: Any,
    ) -> None:
        """O caminho único de emissão: o conjunto vai ao mouse e ao teclado privados."""
        _entregar_o_ajuste(daemon, self._mouse)
        store = getattr(daemon, "store", None)
        try:
            self._mouse.dispatch(
                lx=state.raw_lx,
                ly=state.raw_ly,
                rx=state.raw_rx,
                ry=state.raw_ry,
                l2=l2,
                r2=r2,
                buttons=conjunto,
            )
            from hefesto_dualsense4unix.integrations.uinput_mouse import botoes_do_cursor

            do_teclado = conjunto - botoes_do_cursor(store)
            self._teclado.dispatch(do_teclado | self._teclas_apertadas(daemon, state, outros))
        except Exception as exc:
            logger.warning("tabela_no_jogo_dispatch_falhou", err=str(exc))

    def so_a_saida(self, daemon: Any, state: Any, botoes_do_p1: frozenset[str]) -> None:
        """Sob a supressão do usuário, o teclado da tabela recebe só a saída do modo jogo."""
        if not self.ligada or not self._abrir(daemon):
            return
        self._teclado.dispatch(so_a_saida_do_modo_jogo(
            botoes_para_o_teclado(daemon, botoes_do_p1), self._teclado.bindings))

    def _teclas_apertadas(
        self, daemon: Any, state: Any, outros: Any
    ) -> frozenset[str]:
        """As direções dos analógicos que viraram tecla, apertadas AGORA por QUALQUER controle."""
        if not self._teclas_dos_analogicos:
            return frozenset()
        return acoes.direcoes_apertadas(
            self._teclas_dos_analogicos, eixos_de_cada_controle(daemon, state, outros))


class MotorDeAcessivel(TabelaNoJogo):
    """A :class:`TabelaNoJogo` com a tabela do pedido, de P1 a P4: o estado é de cada controle,
    a batida é uma só e a rolagem é de todos."""

    espaco = ESPACO_DO_MOTOR

    def __init__(self, pedido: acessivel.Pedido) -> None:
        super().__init__(pedido.tabela(), {}, ligada=True)
        self.pedido = pedido
        self._de_cada: dict[str | None, acessivel.DeUmControle] = {}
        self._cursos: dict[str | None, int] = {}
        self._batida = acessivel.Clique()
        self._do_primeiro: tuple[int, int] | None = None
        self._rolando = False
        self._ritmo = self._toque = self._agora = 0.0

    def _entregar_as_velocidades(self) -> None:
        self._mouse.set_speed(mouse_speed=self.pedido.velocidade,
                              scroll_speed=self.pedido.velocidade_da_rolagem)

    def abrir(self, daemon: Any) -> bool:
        """Abre o par privado uma vez, com as velocidades do pedido; ``False`` sem ``uinput``."""
        if not self._abrir(daemon):
            return False
        self._entregar_as_velocidades()
        return True

    def trocar(self, pedido: acessivel.Pedido) -> None:
        """O mapa, a mão, o gesto ou o ativar que mudam soltam antes; o ritmo não."""
        if not pedido.o_mesmo_mapa(self.pedido):
            self.soltar()
            self._ler_a_tabela(pedido.tabela(), {})
            if self._mouse is not None and self._teclado is not None:
                self._entregar_a_tabela(self._mouse, self._teclado)
        self.pedido = pedido
        if self._mouse is not None:
            self._entregar_as_velocidades()

    def soltar(self) -> None:
        self._de_cada.clear()
        self._batida = acessivel.Clique()
        self._rolando = False
        if self._mouse is not None:
            with contextlib.suppress(Exception):
                self._mouse.definir_os_eixos((self.pedido.analogico,), ())
        super().soltar()

    def tick(
        self, daemon: Any, state: Any, botoes_do_p1: frozenset[str],
        gatilhos: tuple[int, int] | None = None,
    ) -> None:
        """Um tique; ``gatilhos``: os do primeiro sem o eixo do gesto do PS (sem eles, os crus)."""
        if not self.abrir(daemon):
            return
        self._agora, self._do_primeiro = _agora(), gatilhos
        self._ritmo = self._toque = 0.0
        self._cursos.clear()
        conjunto, l2, r2, outros = self._juntar(daemon, state, botoes_do_p1)
        for saiu in set(self._de_cada) - set(self._cursos):
            del self._de_cada[saiu]
        auto = self.pedido.auto_clique
        if auto is not None and self._batida.tique(self._ritmo, self._agora, self._toque):
            conjunto |= {auto.botao}
        if any(d.alternou for d in self._de_cada.values()):
            self._rolando = not self._rolando
        rola = self._rolando or any(d.no_acorde for d in self._de_cada.values())
        analogico = (self.pedido.analogico,)
        self._mouse.definir_os_eixos(*(((), analogico) if rola else (analogico, ())))
        acessivel.ACESSIVEL.anotar(rola, tuple(d.retrato(u) for u, d in self._de_cada.items()))
        self._despachar(daemon, state, conjunto, l2, r2, outros)

    def _de_cada_um(
        self, daemon: Any, uniq: str | None, botoes: frozenset[str], l2: int, r2: int,
    ) -> tuple[frozenset[str], int, int]:
        """O botão do auto-clique sai antes do modo, com o curso guardado."""
        if self._do_primeiro is not None:
            (l2, r2), self._do_primeiro = self._do_primeiro, None
        auto = self.pedido.auto_clique
        if auto is None:
            self._cursos[uniq] = 0
            return botoes, l2, r2
        if auto.botao == "r2":
            self._cursos[uniq], r2 = r2, 0
        elif auto.botao == "l2":
            self._cursos[uniq], l2 = l2, 0
        else:
            self._cursos[uniq] = acessivel.CURSO_CHEIO if auto.botao in botoes else 0
        return botoes - {auto.botao}, l2, r2

    def _depois_do_modo(
        self, uniq: str | None, botoes: frozenset[str], l2: int, r2: int,
    ) -> tuple[frozenset[str], int, int]:
        """O passo deste controle; o que sobra entra na soma."""
        apertados = botoes_com_os_gatilhos(botoes, l2, r2)
        agem, ritmo, toque = self._de_cada.setdefault(uniq, acessivel.DeUmControle()).tique(
            self.pedido, apertados, self._cursos.get(uniq, 0), self._agora)
        self._ritmo, self._toque = max(self._ritmo, ritmo), max(self._toque, toque)
        return agem, l2 if "l2" in agem else 0, r2 if "r2" in agem else 0


def modo_do_servico(daemon: Any) -> str:
    """O modo que vale agora, um só (D-2710-O-MODO-E-UM-SO-PARA-TODOS-OS-CONTROLES)."""
    from hefesto_dualsense4unix.daemon.lifecycle import modo_do_controle
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import estilo_ativo, motor_do

    tato = motor_do(daemon)
    return modo_do_controle(
        daemon, getattr(daemon, "_gamepad_device", None), estilo=estilo_ativo(daemon),
        steam_input=tato.steam_input if tato is not None else frozenset())


def _o_modo_cala(daemon: Any) -> bool:
    from hefesto_dualsense4unix.daemon.lifecycle import o_hefesto_fala_no_modo

    return not o_hefesto_fala_no_modo(modo_do_servico(daemon))


class ServicoDeAcessivel:
    """O que a porta das extensões pergunta ao serviço antes de guardar o pedido de uma mão."""

    def __init__(self, daemon: Any) -> None:
        self._daemon = daemon

    def cps_maximo(self) -> int:
        return acessivel.cps_maximo(int(self._daemon.config.poll_hz))

    def velocidade(self) -> int:
        return int(self._daemon.config.mouse_speed)

    def rolagem(self) -> int:
        return int(self._daemon.config.mouse_scroll_speed)

    def modo(self) -> str:
        return modo_do_servico(self._daemon)

    def abrir(self, pedido: acessivel.Pedido) -> bool:
        """Abre o par com o mapa de ``pedido`` (o motor que já existe troca); ``False`` sem par."""
        daemon = self._daemon
        anterior: Any = getattr(daemon, "_motor_de_acessivel", None)
        novo = anterior is None
        motor: MotorDeAcessivel = MotorDeAcessivel(pedido) if novo else anterior
        if not novo:
            motor.trocar(pedido)
        if not motor.abrir(daemon):
            daemon._motor_de_acessivel = None
            return False
        daemon._motor_de_acessivel = motor
        if novo:
            logger.info("acessivel_ligou", mao=pedido.mao)
        return True


def atender_a_acessivel(daemon: Any, pronto: bool) -> None:
    """No começo do tique: o laço diz se atende ao pedido de uma mão (não na pausa nem na
    carência), e o Modo Nativo ou o Steam Input derrubam o pedido que valia."""
    mesa = acessivel.ACESSIVEL
    mesa.atender(pronto)
    if mesa.dono() is not None and _o_modo_cala(daemon):
        mesa.soltar(motivo=acessivel.SOLTOU_PELO_MODO)


def _mover_o_motor(
    daemon: Any, state: Any, botoes: frozenset[str], gatilhos: tuple[int, int] | None,
) -> bool:
    """O motor no tique, ``True`` com pedido valendo; sem pedido fecha o par, sem leitura solta."""
    pedido = acessivel.ACESSIVEL.vale()
    motor = getattr(daemon, "_motor_de_acessivel", None)
    if pedido is None:
        if motor is not None:
            motor.fechar()
            daemon._motor_de_acessivel = None
            logger.info("acessivel_soltou", motivo=acessivel.ACESSIVEL.motivo())
        return False
    if state is None:
        if motor is not None:
            motor.soltar()
        return False
    if motor is None or motor.pedido is not pedido:
        if not ServicoDeAcessivel(daemon).abrir(pedido):
            return True
        motor = daemon._motor_de_acessivel
    motor.tick(daemon, state, botoes, gatilhos)
    return True


def eixos_de_cada_controle(
    daemon: Any, state: Any, outros: Any
) -> list[tuple[int, int, int, int]]:
    """Os analógicos `(lx, ly, rx, ry)` de cada controle lido neste tique.

    O primeiro é o do P1 (`state`); os demais, pela regra de `poll.gatilhos_de_cada_controle` (o
    co-op ou o leitor passivo do `SensorHub`; quem o co-op numera sem o vpad de pé fica de fora,
    senão a tecla ficaria presa). `outros`: as chaves daquela função. Nunca levanta.
    """
    from hefesto_dualsense4unix.daemon.subsystems import poll

    centro = acoes.CENTRO_DO_ANALOGICO
    maos = [(
        int(getattr(state, "raw_lx", centro)), int(getattr(state, "raw_ly", centro)),
        int(getattr(state, "raw_rx", centro)), int(getattr(state, "raw_ry", centro)),
    )]
    if not outros:
        return maos
    try:
        vivos = poll._snapshots_do_coop(daemon)
        sem_leitor = [u for u in outros if u not in vivos]
        sentados = poll._sentados_no_coop(daemon) if sem_leitor else frozenset()
        passivos = [u for u in sem_leitor if u not in sentados]
        entradas: Any = poll._entradas_do_hub(daemon) if passivos else None
        for uniq in outros:
            if uniq in vivos:
                snap = vivos[uniq]
                leitura: Any = {c: getattr(snap, c, centro) for c in ("lx", "ly", "rx", "ry")}
            elif uniq in passivos and callable(entradas):
                leitura = entradas(uniq)
            else:
                continue
            if isinstance(leitura, dict):
                maos.append(tuple(  # type: ignore[arg-type]
                    int(leitura.get(c, centro)) for c in ("lx", "ly", "rx", "ry")))
    except Exception as exc:
        logger.debug("analogicos_dos_outros_sem_leitura", err=str(exc))
    return maos


class TeclasDoAnalogicoNoDesktop:
    """O analógico em «Teclas WASD» ou «Setas» agindo no DESKTOP, sem o jogo aberto.

    Com o jogo aberto age a :class:`TabelaNoJogo`; fora dele, esta, pela mesma tradução
    (`acoes_de_botao.direcoes_apertadas`), num teclado PRIVADO e com a tecla de todos os controles.
    Nasce do perfil EFETIVO (`trocar_a_tabela_no_jogo`); trocar de perfil ou fechar solta tudo.
    """

    def __init__(self, button_actions: Any, key_bindings: Any) -> None:
        do_mouse, _teclado, _sem_dono = acoes.resolver(button_actions, key_bindings)
        self._teclas = acoes.teclas_dos_analogicos(do_mouse)
        self._teclado: Any = None
        self._desistiu = False

    @property
    def ativa(self) -> bool:
        """Algum analógico escolheu teclas neste perfil?"""
        return bool(self._teclas)

    def _abrir(self) -> bool:
        if self._teclado is not None:
            return True
        if self._desistiu:
            return False
        try:
            from hefesto_dualsense4unix.integrations.uinput_keyboard import (
                UinputKeyboardDevice,
            )

            teclado = UinputKeyboardDevice()
            if not teclado.start():
                self._desistiu = True
                logger.warning("teclas_do_analogico_sem_uinput")
                return False
            teclado.set_bindings({nome: (tecla,) for nome, tecla in self._teclas.items()})
        except Exception as exc:
            self._desistiu = True
            logger.warning("teclas_do_analogico_abrir_falhou", err=str(exc))
            return False
        self._teclado = teclado
        return True

    def tick(self, daemon: Any, state: Any) -> None:
        """Um tique do desktop: aperta e solta as teclas pela deflexão de todos os controles."""
        if not self._teclas or not self._abrir():
            return
        from hefesto_dualsense4unix.daemon.subsystems.poll import gatilhos_de_cada_controle

        try:
            outros = gatilhos_de_cada_controle(daemon)
            self._teclado.dispatch(acoes.direcoes_apertadas(
                self._teclas, eixos_de_cada_controle(daemon, state, outros)))
        except Exception as exc:
            logger.warning("teclas_do_analogico_dispatch_falhou", err=str(exc))

    def soltar(self) -> None:
        """Solta as teclas que o analógico segura. Idempotente; nunca levanta."""
        if self._teclado is not None:
            try:
                self._teclado.dispatch(frozenset())
            except Exception as exc:
                logger.debug("teclas_do_analogico_soltar_falhou", err=str(exc))

    def fechar(self) -> None:
        """Solta e destrói o teclado. Idempotente."""
        self.soltar()
        if self._teclado is not None:
            try:
                self._teclado.stop()
            except Exception as exc:
                logger.debug("teclas_do_analogico_fechar_falhou", err=str(exc))
        self._teclado = None


def teclas_do_analogico_no_desktop(daemon: Any, state: Any) -> None:
    """O laço do desktop: as teclas do analógico, se o perfil efetivo as escolheu.

    As teclas do analógico são do teclado: a «Função do teclado» «Desativado» (sem
    `_keyboard_device`) e «Só dentro do jogo» calam também estas no desktop.
    """
    atendente = getattr(daemon, "_teclas_do_analogico", None)
    if atendente is None:
        return
    if getattr(daemon, "_keyboard_device", None) is None or getattr(
            daemon, "_teclado_so_no_jogo", False):
        atendente.soltar()
        return
    atendente.tick(daemon, state)


def soltar_as_teclas_do_analogico(daemon: Any) -> None:
    """Solta as teclas do analógico no desktop (o laço não as despacha neste tique)."""
    atendente = getattr(daemon, "_teclas_do_analogico", None)
    if atendente is not None:
        atendente.soltar()


def fechar_as_teclas_do_analogico(daemon: Any) -> None:
    """Fecha o teclado das teclas do analógico no desktop (a troca de perfil, a parada)."""
    atendente = getattr(daemon, "_teclas_do_analogico", None)
    if atendente is not None:
        atendente.fechar()
    daemon._teclas_do_analogico = None


def trocar_a_tabela_no_jogo(daemon: Any, profile: Any) -> None:
    """Trava, do perfil EFETIVO, o que a tabela faz com o jogo aberto.

    A cada ativação e `reaplicar`, antes de qualquer saída por lock manual: fecha a tabela
    anterior (solta o que a anterior segurava) e abre outra só com a chave ligada.
    """
    anterior = getattr(daemon, "_tabela_no_jogo", None)
    if anterior is not None:
        anterior.fechar()
    fechar_as_teclas_do_analogico(daemon)
    do_desktop = TeclasDoAnalogicoNoDesktop(
        getattr(profile, "button_actions", None), getattr(profile, "key_bindings", None))
    daemon._teclas_do_analogico = do_desktop if do_desktop.ativa else None
    ligada = bool(getattr(profile, "tabela_no_jogo", None))
    daemon._tabela_no_jogo = TabelaNoJogo(
        getattr(profile, "button_actions", None),
        getattr(profile, "key_bindings", None),
        ligada=ligada,
    ) if ligada else None
    daemon._teclado_so_no_jogo = bool(getattr(profile, "teclado_so_no_jogo", None))
    daemon._teclado_sempre = bool(getattr(profile, "teclado_sempre", None))


def _suspenso_pelo_usuario(daemon: Any) -> bool:
    """A emulação está suspensa por gesto do usuário (e não pelo perfil do jogo)?"""
    return bool(getattr(daemon, "_emulation_suppressed", False)) and not bool(
        getattr(daemon, "_suppress_from_profile", False))


def so_a_saida_do_modo_jogo(
    botoes: frozenset[str], bindings: Any
) -> frozenset[str]:
    """Dos `botoes`, só os que a ligação de `bindings` faz «Sair do modo jogo».

    O dono de «o que passa sob a supressão que o usuário ligou», para o teclado do desktop e para
    `despachar_no_jogo`; toda outra tecla segue calada.
    """
    saida = (acoes.TOKEN_SAIR_DO_JOGO,)
    ligacoes = bindings if isinstance(bindings, dict) else {}
    return frozenset(
        botao for botao in botoes if tuple(ligacoes.get(botao, ())) == saida)


def botoes_dos_outros_controles(daemon: Any, *, mouse_ligado: bool = True) -> frozenset[str]:
    """Os botões que os controles que NÃO são o P1 apertam agora, como o teclado os lê.

    Cada um passa pelo que o P1 passa no laço (o gesto do PS, o eixo do gesto dos acessórios e
    a navegação interna), e o gatilho vira `l2`/`r2` pelo mesmo limiar. Nunca levanta.
    """
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import sem_o_eixo_do_gesto
    from hefesto_dualsense4unix.daemon.subsystems.poll import gatilhos_de_cada_controle

    uniao: frozenset[str] = frozenset()
    gerente = getattr(daemon, "_hotkey_manager", None)
    navegacao = getattr(daemon, "_navegacao_interna", None)
    try:
        outros = gatilhos_de_cada_controle(daemon)
        for uniq, (botoes, l2, r2) in outros.items():
            cru = botoes
            if gerente is not None:
                botoes = botoes - gerente.combo_buttons_active(
                    cru, de=uniq, gatilhos=(l2, r2))
                l2, r2 = sem_o_eixo_do_gesto(daemon, uniq, cru, (l2, r2), l2, r2)
            if navegacao is not None:
                botoes = navegacao.calar_o_alt_tab(botoes, mouse_ligado=mouse_ligado)
            uniao |= botoes_com_os_gatilhos(botoes, l2, r2)
    except Exception as exc:
        logger.debug("botoes_dos_outros_controles_sem_leitura", err=str(exc))
    return uniao


def entregar_so_a_saida_ao_teclado(
    daemon: Any, teclado: Any, botoes: frozenset[str]
) -> None:
    """O teclado recebe, dos `botoes` (e das regiões do toque), só o de «Sair do modo jogo»."""
    from hefesto_dualsense4unix.daemon.subsystems.keyboard import _combine_with_touchpad

    teclado.dispatch(so_a_saida_do_modo_jogo(
        _combine_with_touchpad(daemon, botoes), getattr(teclado, "bindings", None)))


def _mouse_ligado(daemon: Any) -> bool:
    return bool(getattr(getattr(daemon, "config", None), "mouse_emulation_enabled", True))


def botoes_para_o_teclado(daemon: Any, botoes_do_p1: frozenset[str]) -> frozenset[str]:
    """Os botões do P1 somados aos dos demais controles: o que o teclado do desktop lê."""
    return frozenset(botoes_do_p1) | botoes_dos_outros_controles(
        daemon, mouse_ligado=_mouse_ligado(daemon))


def despachar_no_jogo(
    daemon: Any,
    state: Any,
    emu_buttons: frozenset[str],
    *,
    no_jogo: bool,
    gatilhos: tuple[int, int] | None = None,
) -> None:
    """O que o laço faz com o gamepad virtual despachando, e a saída dele.

    A tabela ligada age e o teclado do desktop não despacha junto; sem tabela, «Só dentro do
    jogo» e «Sempre» o despacham. Sair do jogo solta tudo. A supressão que o USUÁRIO ligou (a do
    perfil não) cala os dois e deixa passar só :func:`so_a_saida_do_modo_jogo`, de todo controle.
    Com o pedido de uma mão valendo só o motor age (``gatilhos``: os do primeiro sem o gesto do PS).
    """
    com_acessivel = _mover_o_motor(daemon, state, emu_buttons, gatilhos)
    if no_jogo:
        _soltar_o_travado(getattr(daemon, "_mouse_device", None))
        soltar_as_teclas_do_analogico(daemon)
    suspenso = no_jogo and not com_acessivel and _suspenso_pelo_usuario(daemon)
    if suspenso or com_acessivel:
        no_jogo = False
    tabela = getattr(daemon, "_tabela_no_jogo", None)
    so_dentro = bool(getattr(daemon, "_teclado_so_no_jogo", False)) or bool(
        getattr(daemon, "_teclado_sempre", False))
    estava = bool(getattr(daemon, "_estava_no_jogo", False))
    daemon._estava_no_jogo = no_jogo
    teclado = getattr(daemon, "_keyboard_device", None)
    if not no_jogo:
        if estava:
            if tabela is not None:
                tabela.soltar()
            if so_dentro and teclado is not None:
                with contextlib.suppress(Exception):
                    teclado.dispatch(frozenset())
        if suspenso:
            _so_a_saida_sob_a_supressao(daemon, state, emu_buttons, tabela, so_dentro, teclado)
        return
    if tabela is not None:
        tabela.tick(daemon, state, emu_buttons)
    elif so_dentro and teclado is not None:
        daemon._dispatch_keyboard_emulation(botoes_para_o_teclado(daemon, emu_buttons))


def _so_a_saida_sob_a_supressao(
    daemon: Any, state: Any, emu_buttons: frozenset[str], tabela: Any, so_dentro: bool,
    teclado: Any,
) -> None:
    """Com o jogo aberto e a supressão do usuário, só a saída do modo jogo chega ao teclado."""
    try:
        if tabela is not None:
            tabela.so_a_saida(daemon, state, emu_buttons)
        elif so_dentro and teclado is not None:
            entregar_so_a_saida_ao_teclado(
                daemon, teclado, botoes_para_o_teclado(daemon, emu_buttons))
    except Exception as exc:
        logger.warning("saida_do_modo_jogo_sob_a_supressao_falhou", err=str(exc))


def mover_o_cursor_pelo_giro(daemon: DaemonProtocol, botoes_do_primario: frozenset[str]) -> None:
    """Na Navegação, o giro de quem está com a Mira acesa move o cursor."""
    try:
        from hefesto_dualsense4unix.core import roteador_de_movimento as roteador

        store = getattr(daemon, "store", None)
        arranjo = roteador.ativo(store)
        if arranjo is None:
            return
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            aplicar_o_movimento,
            primary_identity,
        )

        primario = primary_identity(daemon)
        centro = roteador.CENTRO_DO_EIXO
        for uniq in _pecas_da_navegacao(daemon, store, arranjo, primario):
            botoes = (
                botoes_do_primario
                if uniq == primario
                else _botoes_da_peca(daemon, store, arranjo, uniq)
            )
            aplicar_o_movimento(
                daemon,
                arranjo,
                uniq=uniq,
                lx=centro,
                ly=centro,
                rx=centro,
                ry=centro,
                botoes=botoes,
                na_navegacao=True,
            )
    except Exception as exc:
        logger.warning("mira_na_navegacao_falhou", err=str(exc))


def _pecas_da_navegacao(
    daemon: DaemonProtocol, store: Any, arranjo: Any, primario: str | None
) -> list[str]:
    """As peças que PODEM mirar agora: o primário primeiro, uma vez cada."""
    from hefesto_dualsense4unix.core import roteador_de_movimento as roteador
    from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

    registro = getattr(daemon, "identity_registry", None)
    perguntar = getattr(registro, "snapshot_connected", None)
    conectados: set[str] | None = None
    if callable(perguntar):
        conectados = {chave_de_sensor(str(u)) for u in perguntar()}

    candidatas = list(roteador.pecas_que_miram(store))
    if arranjo.ligado and conectados is not None:
        candidatas.extend(sorted(conectados))
    vistas = {chave_de_sensor(primario)} if primario else set()
    pecas = [primario] if primario else []
    for chave in candidatas:
        if not chave or chave in vistas:
            continue
        if conectados is not None and chave not in conectados:
            continue
        vistas.add(chave)
        pecas.append(chave)
    return pecas


def _botoes_da_peca(daemon: DaemonProtocol, store: Any, arranjo: Any, uniq: str) -> frozenset[str]:
    """Os botões apertados AGORA num controle que não é o primário."""
    from hefesto_dualsense4unix.core import roteador_de_movimento as roteador

    peca = roteador.da_peca(store, uniq, arranjo)
    if peca is None or peca.gatilho is None:
        return frozenset()
    garantir = getattr(daemon, "_garantir_sensor_hub", None)
    if garantir is None:
        return frozenset()
    entradas = getattr(garantir(), "entradas", None)
    leitura = entradas(uniq) if callable(entradas) else None
    botoes = leitura.get("buttons") if isinstance(leitura, dict) else None
    return frozenset(str(b) for b in botoes) if isinstance(botoes, list) else frozenset()


def discard_touchpad_motion(daemon: DaemonProtocol) -> None:
    """Drena-e-descarta o movimento acumulado do touchpad (B4)."""
    reader = getattr(daemon, "_touchpad_reader", None)
    consume = getattr(reader, "consume_motion", None)
    if consume is not None:
        with contextlib.suppress(Exception):
            consume()


__all__ = [
    "MotorDeAcessivel",
    "ServicoDeAcessivel",
    "atender_a_acessivel",
    "discard_touchpad_motion",
    "dispatch_mouse",
    "dispatch_touchpad_no_desktop",
    "fechar_as_teclas_do_analogico",
    "soltar_as_teclas_do_analogico",
    "soltar_o_cursor",
    "soltar_o_mouse",
    "soltar_o_touchpad_do_desktop",
    "start_mouse_emulation",
    "stop_mouse_emulation",
]
