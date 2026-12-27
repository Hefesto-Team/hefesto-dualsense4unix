from __future__ import annotations

import contextlib
import time
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, NamedTuple

from hefesto_dualsense4unix.core import (
    acessivel,
    ativacao_de_botao,
    filtro_de_botao,
    pecas_do_edge,
)
from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)


def abrir_a_fonte_do_controle(daemon: Any, uniq: str) -> int | None:
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import make_broker_opener

    try:
        no = daemon.controller.hidraw_path(uniq)
        return make_broker_opener(daemon)(no) if isinstance(no, str) and no else None
    except Exception as exc:
        logger.debug("cursor_sem_a_fonte", err=str(exc))
        return None


def start_mouse_emulation(daemon: DaemonProtocol) -> bool:
    if daemon._mouse_device is not None:
        return True
    try:
        from hefesto_dualsense4unix.integrations.uinput_mouse import UinputMouseDevice

        device = UinputMouseDevice(
            mouse_speed=daemon.config.mouse_speed,
            scroll_speed=daemon.config.mouse_scroll_speed,
            poll_hz=daemon.config.poll_hz,
        )
        from hefesto_dualsense4unix.daemon.subsystems.poll import botoes_da_abertura

        device.da_abertura = lambda: botoes_da_abertura(daemon)
        device.abrir_a_fonte = lambda uniq: abrir_a_fonte_do_controle(daemon, uniq)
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
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import trava_da_entrada

    with trava_da_entrada(daemon):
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
    try:
        from hefesto_dualsense4unix.integrations.uinput_mouse import ajuste_ativo

        ajuste, epoca = ajuste_ativo(getattr(daemon, "store", None))
        device.definir_ajuste(ajuste, epoca)
    except Exception as exc:
        logger.warning("cursor_ajuste_falhou", err=str(exc))


def soltar_o_mouse(daemon: Any) -> None:
    tabela = getattr(daemon, "_tabela_no_jogo", None)
    for device in (getattr(daemon, "_mouse_device", None), getattr(tabela, "_mouse", None)):
        _soltar_o_travado(device)
        recolher = getattr(device, "recolher_a_entrega", None)
        if callable(recolher):
            recolher()


def soltar_o_cursor(daemon: Any) -> None:
    soltar_o_mouse(daemon)
    soltar_as_teclas_do_analogico(daemon)


def soltar_os_virtuais_do_desktop(daemon: Any) -> None:
    store = getattr(daemon, "store", None)
    ativacao_de_botao.esquecer(store, espaco=ESPACO_DO_COMPUTADOR)
    filtro_de_botao.esquecer(store, espaco=ESPACO_DO_COMPUTADOR)
    soltar_o_clique_escolhido(daemon)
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
    solta = getattr(device, "soltar_o_clique_travado", None)
    if solta is not None:
        with contextlib.suppress(OSError):
            solta()


def dispatch_mouse(daemon: DaemonProtocol, state: Any, buttons_pressed: frozenset[str]) -> None:
    device = daemon._mouse_device
    if device is None:
        return
    maos = getattr(daemon, "_maos_do_tique", None)
    if not isinstance(maos, tuple) or not maos:
        maos = maos_do_computador(daemon, state, buttons_pressed)
    _entregar_o_ajuste(daemon, device)
    try:
        _despachar_as_maos(device, maos, *somar(maos))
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


CURSORES_DO_TOQUE = ("_cursor_do_desktop", "_cursor_do_toque")


def o_cursor_do_toque(daemon: Any, atributo: str) -> Any:
    cursor = getattr(daemon, atributo, None)
    if cursor is not None:
        return cursor or None
    from hefesto_dualsense4unix.integrations.uinput_gamepad import a_conta_que_espera_o_login
    from hefesto_dualsense4unix.integrations.uinput_mouse import CursorDoToque

    novo: Any = CursorDoToque()
    try:
        nasceu = novo.start()
    except Exception as exc:
        logger.warning("cursor_do_desktop_falhou", err=str(exc))
        nasceu = False
    setattr(daemon, atributo, novo if nasceu else False)
    if not nasceu and a_conta_que_espera_o_login() is not None:
        esperam = getattr(daemon, "_cursores_esperam_o_login", None)
        if not isinstance(esperam, set):
            esperam = set()
            daemon._cursores_esperam_o_login = esperam
        esperam.add(atributo)
    return getattr(daemon, atributo) or None


def reerguer_os_cursores_do_toque(daemon: Any) -> list[str]:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import trava_da_entrada

    esperam = getattr(daemon, "_cursores_esperam_o_login", None) or set()
    subidos: list[str] = []
    with trava_da_entrada(daemon):
        for atributo in [a for a in CURSORES_DO_TOQUE if a in esperam]:
            esperam.discard(atributo)
            if getattr(daemon, atributo, None) is False:
                setattr(daemon, atributo, None)
            if o_cursor_do_toque(daemon, atributo) is not None:
                subidos.append(atributo.lstrip("_"))
    return subidos


def _cursor_do_desktop(daemon: Any) -> Any:
    return o_cursor_do_toque(daemon, "_cursor_do_desktop")


def dispatch_touchpad_no_desktop(daemon: Any) -> None:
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


def botoes_com_os_gatilhos(botoes: frozenset[str], l2: int, r2: int) -> frozenset[str]:
    from hefesto_dualsense4unix.integrations.uinput_mouse import gatilho_apertado

    extra = {nome for nome, bruto in (("l2", l2), ("r2", r2)) if gatilho_apertado(bruto)}
    return frozenset(botoes) | extra if extra else frozenset(botoes)


ESPACO_DO_COMPUTADOR = "tabela"
ESPACO_DO_MOTOR = "acessivel"


class Mao(NamedTuple):
    uniq: str | None
    botoes: frozenset[str]
    l2: int
    r2: int
    eixos: tuple[int, int, int, int]

    @property
    def apertados(self) -> frozenset[str]:
        return botoes_com_os_gatilhos(self.botoes, self.l2, self.r2)


def _inteiro(fonte: Any, campo: str, padrao: int) -> int:
    valor = getattr(fonte, campo, None)
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return padrao
    return int(valor)


def ler_as_maos(
    daemon: Any, state: Any, botoes_do_p1: frozenset[str],
    gatilhos: tuple[int, int] | None = None,
) -> tuple[Mao, ...]:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import primary_identity

    centro = acoes.CENTRO_DO_ANALOGICO
    l2, r2 = gatilhos if gatilhos is not None else (
        _inteiro(state, "l2_raw", 0), _inteiro(state, "r2_raw", 0))
    eixos = tuple(_inteiro(state, c, centro) for c in ("raw_lx", "raw_ly", "raw_rx", "raw_ry"))
    primeira = Mao(primary_identity(daemon), frozenset(botoes_do_p1), int(l2), int(r2),
                   eixos)  # type: ignore[arg-type]
    return (primeira, *_maos_dos_outros(daemon))


def _maos_dos_outros(daemon: Any) -> list[Mao]:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import sem_o_eixo_do_gesto
    from hefesto_dualsense4unix.daemon.subsystems.poll import gatilhos_de_cada_controle

    gerente = getattr(daemon, "_hotkey_manager", None)
    navegacao = getattr(daemon, "_navegacao_interna", None)
    maos: list[Mao] = []
    try:
        outros = gatilhos_de_cada_controle(daemon)
        eixos = _eixos_dos_outros(daemon, outros) if outros else {}
        parado = (acoes.CENTRO_DO_ANALOGICO,) * 4
        controle = getattr(daemon, "controller", None)
        sem_pad = getattr(daemon, "_gamepad_device", None) is None
        for uniq, (botoes, l2, r2) in outros.items():
            botoes = botoes | pecas_do_edge.de(controle, uniq, colher=sem_pad)
            cru = botoes
            if gerente is not None:
                botoes = botoes - gerente.combo_buttons_active(cru, de=uniq, gatilhos=(l2, r2))
                l2, r2 = sem_o_eixo_do_gesto(daemon, uniq, cru, (l2, r2), l2, r2)
            if navegacao is not None:
                botoes = navegacao.calar_o_alt_tab(botoes, mouse_ligado=_mouse_ligado(daemon))
            maos.append(Mao(uniq, frozenset(botoes), l2, r2, eixos.get(uniq, parado)))
    except Exception as exc:
        logger.debug("maos_dos_outros_sem_leitura", err=str(exc))
    return _ao_big_picture(daemon, maos)


def com_o_modo(
    daemon: Any, maos: Iterable[Mao], espaco: str = ESPACO_DO_COMPUTADOR,
) -> tuple[Mao, ...]:
    store = getattr(daemon, "store", None)
    if not (ativacao_de_botao.alguma(store) or filtro_de_botao.alguma(store)):
        return tuple(maos)
    from hefesto_dualsense4unix.daemon.subsystems.poll import da_abertura_de

    tratadas = []
    for mao in maos:
        botoes, l2, r2 = _com_o_modo(store, mao.uniq, mao.botoes, mao.l2, mao.r2, espaco,
                                     da_abertura_de(daemon, mao.uniq))
        tratadas.append(mao._replace(botoes=botoes, l2=l2, r2=r2))
    return tuple(tratadas)


def maos_do_computador(
    daemon: Any, state: Any, botoes_do_p1: frozenset[str],
    gatilhos: tuple[int, int] | None = None,
) -> tuple[Mao, ...]:
    return com_o_modo(daemon, ler_as_maos(daemon, state, botoes_do_p1, gatilhos))


def somar(maos: Iterable[Mao]) -> tuple[frozenset[str], int, int]:
    lista = list(maos)
    conjunto: frozenset[str] = frozenset().union(*(m.apertados for m in lista))
    return conjunto, max((m.l2 for m in lista), default=0), max((m.r2 for m in lista), default=0)


def _despachar_as_maos(
    device: Any, maos: tuple[Mao, ...], conjunto: frozenset[str], l2: int, r2: int,
    rolam: frozenset[int] = frozenset(),
) -> None:
    lx, ly, rx, ry = maos[0].eixos
    device.dispatch(lx=lx, ly=ly, rx=rx, ry=ry, l2=l2, r2=r2, buttons=conjunto,
                    maos=[m.eixos for m in maos], rolam=rolam, now=_agora(),
                    donos=[m.uniq for m in maos])


def _agora() -> float:
    return time.monotonic()


def _com_o_modo(
    store: Any, uniq: str | None, botoes: frozenset[str], l2: int, r2: int,
    espaco: str = ESPACO_DO_COMPUTADOR, da_abertura: frozenset[str] = frozenset(),
) -> tuple[frozenset[str], int, int]:
    agora = _agora()
    botoes, l2, r2, _ = filtro_de_botao.traduzir(
        store, uniq, botoes, l2, r2, agora, espaco=espaco, da_abertura=da_abertura)
    botoes, l2, r2, _ = ativacao_de_botao.traduzir(
        store, uniq, botoes, l2, r2, agora, espaco=espaco, da_abertura=da_abertura)
    return botoes, l2, r2


def _ao_big_picture(daemon: Any, maos: list[Mao]) -> list[Mao]:
    from hefesto_dualsense4unix.daemon.subsystems.big_picture import levar_o_big_picture
    from hefesto_dualsense4unix.daemon.subsystems.poll import _snapshots_do_coop

    try:
        com_pad = frozenset(_snapshots_do_coop(daemon))
        calado = (acessivel.ACESSIVEL.vale() is not None
                  or getattr(daemon, "_o_laco_atende", True) is False)
        fontes: set[str] = set()
        levadas = []
        for mao in maos:
            if mao.uniq is None or mao.uniq in com_pad:
                levadas.append(mao)
                continue
            fontes.add(mao.uniq)
            if calado:
                levar_o_big_picture(daemon, mao.uniq, frozenset())
                levadas.append(mao)
            else:
                levadas.append(
                    mao._replace(botoes=levar_o_big_picture(daemon, mao.uniq, mao.botoes)[0]))
        antes = getattr(daemon, "_fontes_no_big_picture", None) or frozenset()
        for saiu in sorted(antes - fontes - com_pad):
            levar_o_big_picture(daemon, saiu, frozenset())
        daemon._fontes_no_big_picture = frozenset(fontes)
        daemon._outros_lidos_no_tique = True
        return levadas
    except Exception as exc:
        logger.debug("big_picture_dos_outros_falhou", err=str(exc))
        return maos


class TabelaNoJogo:
    espaco = ESPACO_DO_COMPUTADOR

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
            from hefesto_dualsense4unix.daemon.subsystems.poll import botoes_da_abertura

            teclado.virtual_token_callback = atendente_do_teclado_na_tela(daemon)
            mouse.da_abertura = teclado.da_abertura = lambda: botoes_da_abertura(daemon)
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
        self.soltar()
        for dispositivo in (self._mouse, self._teclado):
            if dispositivo is not None:
                with contextlib.suppress(Exception):
                    dispositivo.stop()
        self._mouse = None
        self._teclado = None

    def tick(
        self, daemon: Any, state: Any, botoes_do_p1: frozenset[str],
        gatilhos: tuple[int, int] | None = None,
    ) -> None:
        if not self.ligada or not self._abrir(daemon):
            return
        self._despachar(daemon, *self._juntar(daemon, state, botoes_do_p1, gatilhos))

    def _de_cada_um(
        self, daemon: Any, uniq: str | None, botoes: frozenset[str], l2: int, r2: int,
    ) -> tuple[frozenset[str], int, int]:
        return botoes, l2, r2

    def _depois_do_modo(
        self, uniq: str | None, botoes: frozenset[str], l2: int, r2: int,
    ) -> tuple[frozenset[str], int, int]:
        return botoes, l2, r2

    def _juntar(
        self, daemon: Any, state: Any, botoes_do_p1: frozenset[str],
        gatilhos: tuple[int, int] | None = None,
    ) -> tuple[frozenset[str], int, int, tuple[Mao, ...]]:
        from hefesto_dualsense4unix.daemon.subsystems.poll import da_abertura_de

        store = self._store = getattr(daemon, "store", None)
        com_modo = ativacao_de_botao.alguma(store) or filtro_de_botao.alguma(store)
        maos = []
        for mao in ler_as_maos(daemon, state, botoes_do_p1, gatilhos):
            botoes, l2, r2 = self._de_cada_um(daemon, mao.uniq, mao.botoes, mao.l2, mao.r2)
            if com_modo:
                botoes, l2, r2 = _com_o_modo(store, mao.uniq, botoes, l2, r2, self.espaco,
                                             da_abertura_de(daemon, mao.uniq))
            botoes, l2, r2 = self._depois_do_modo(mao.uniq, botoes, l2, r2)
            maos.append(mao._replace(botoes=botoes, l2=l2, r2=r2))
        return (*somar(maos), tuple(maos))

    def _despachar(
        self, daemon: Any, conjunto: frozenset[str], l2: int, r2: int, maos: tuple[Mao, ...],
        rolam: frozenset[int] = frozenset(),
    ) -> None:
        _entregar_o_ajuste(daemon, self._mouse)
        try:
            _despachar_as_maos(self._mouse, maos, conjunto, l2, r2, rolam)
            from hefesto_dualsense4unix.integrations.uinput_mouse import botoes_do_cursor

            store = getattr(daemon, "store", None)
            do_teclado = conjunto - botoes_do_cursor(store)
            self._teclado.dispatch(do_teclado | self._teclas_apertadas(maos))
        except Exception as exc:
            logger.warning("tabela_no_jogo_dispatch_falhou", err=str(exc))

    def so_a_saida(self, daemon: Any, state: Any, botoes_do_p1: frozenset[str]) -> None:
        if not self.ligada or not self._abrir(daemon):
            return
        self._teclado.dispatch(so_a_saida_do_modo_jogo(
            botoes_para_o_teclado(daemon, botoes_do_p1), self._teclado.bindings))

    def _teclas_apertadas(self, maos: tuple[Mao, ...]) -> frozenset[str]:
        if not self._teclas_dos_analogicos:
            return frozenset()
        return acoes.direcoes_apertadas(self._teclas_dos_analogicos, [m.eixos for m in maos])


class MotorAcessivel(TabelaNoJogo):
    espaco = ESPACO_DO_MOTOR

    def __init__(self, pedido: acessivel.Pedido) -> None:
        super().__init__(pedido.tabela(), {}, ligada=True)
        self.pedido = pedido
        self._de_cada: dict[str | None, acessivel.DeUmControle] = {}
        self._cursos: dict[str | None, int] = {}
        self._pecas: dict[str | None, frozenset[str]] = {}
        self._da_abertura: dict[str | None, frozenset[str]] = {}
        self._batida = acessivel.Clique()
        self._rolando = False
        self._ritmo = self._toque = self._agora = 0.0

    def abrir(self, daemon: Any) -> bool:
        if not self._abrir(daemon):
            return False
        cfg = daemon.config
        cursor, rolagem = self.pedido.velocidades(cfg.mouse_speed, cfg.mouse_scroll_speed)
        self._mouse.set_speed(mouse_speed=cursor, scroll_speed=rolagem)
        return True

    def trocar(self, pedido: acessivel.Pedido) -> None:
        if not pedido.o_mesmo_mapa(self.pedido):
            self.soltar()
            self._ler_a_tabela(pedido.tabela(), {})
            if self._mouse is not None and self._teclado is not None:
                self._entregar_a_tabela(self._mouse, self._teclado)
        self.pedido = pedido

    def soltar(self) -> None:
        self._de_cada.clear()
        self._batida = acessivel.Clique()
        self._rolando = False
        super().soltar()

    def tick(
        self, daemon: Any, state: Any, botoes_do_p1: frozenset[str],
        gatilhos: tuple[int, int] | None = None,
    ) -> None:
        if not self.abrir(daemon):
            return
        self._agora = _agora()
        self._ritmo = self._toque = 0.0
        self._cursos.clear()
        conjunto, l2, r2, maos = self._juntar(daemon, state, botoes_do_p1, gatilhos)
        for saiu in set(self._de_cada) - set(self._cursos):
            del self._de_cada[saiu]
        auto = self.pedido.auto_clique
        if auto is not None and self._batida.tique(self._ritmo, self._agora, self._toque):
            conjunto |= {auto.botao}
        if any(d.alternou for d in self._de_cada.values()):
            self._rolando = not self._rolando
        rola = self._rolando != any(d.no_acorde for d in self._de_cada.values())
        rolam = frozenset(
            i for i, m in enumerate(maos) if self._rolando != self._de_cada[m.uniq].no_acorde)
        acessivel.ACESSIVEL.anotar(rola, tuple(d.retrato(u) for u, d in self._de_cada.items()))
        self._despachar(daemon, conjunto, l2, r2, maos, rolam)

    def _de_cada_um(
        self, daemon: Any, uniq: str | None, botoes: frozenset[str], l2: int, r2: int,
    ) -> tuple[frozenset[str], int, int]:
        from hefesto_dualsense4unix.daemon.subsystems.poll import da_abertura_de

        self._da_abertura[uniq] = da_abertura_de(daemon, uniq)
        auto = self.pedido.auto_clique
        do_auto = frozenset() if auto is None else frozenset({auto.botao})
        pecas = frozenset(self.pedido.gesto.acorde) - do_auto
        self._pecas[uniq] = botoes_com_os_gatilhos(botoes, l2, r2) & pecas
        fora = do_auto | pecas
        self._cursos[uniq] = 0
        if auto is not None:
            curso = {"l2": l2, "r2": r2}.get(auto.botao)
            self._cursos[uniq] = (
                curso if curso is not None
                else acessivel.CURSO_CHEIO if auto.botao in botoes else 0)
        return botoes - fora, 0 if "l2" in fora else l2, 0 if "r2" in fora else r2

    def _depois_do_modo(
        self, uniq: str | None, botoes: frozenset[str], l2: int, r2: int,
    ) -> tuple[frozenset[str], int, int]:
        apertados = botoes_com_os_gatilhos(botoes, l2, r2) | self._pecas.get(uniq, frozenset())
        agem, ritmo, toque = self._de_cada.setdefault(uniq, acessivel.DeUmControle()).tique(
            self.pedido, apertados, self._cursos.get(uniq, 0), self._agora,
            self._da_abertura.get(uniq, frozenset()))
        self._ritmo, self._toque = max(self._ritmo, ritmo), max(self._toque, toque)
        return agem, l2 if "l2" in agem else 0, r2 if "r2" in agem else 0


def modo_do_servico(daemon: Any) -> str:
    from hefesto_dualsense4unix.daemon.lifecycle import modo_do_controle
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import motor_do

    tato = motor_do(daemon)
    return modo_do_controle(
        daemon, getattr(daemon, "_gamepad_device", None),
        steam_input=tato.steam_input if tato is not None else frozenset())


def _o_modo_cala(daemon: Any, dono: str | None) -> bool:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import (
        PREFIXO_DA_EXTENSAO,
        o_acessivel_e_da,
        o_modo_cala_o_canal,
    )

    return o_modo_cala_o_canal(
        modo_do_servico(daemon), acessivel.CANAL, lambda: True,
        lambda: dono is not None and o_acessivel_e_da(f"{PREFIXO_DA_EXTENSAO}{dono}"))


class ServicoAcessivel:
    def __init__(self, daemon: Any) -> None:
        self._daemon = daemon

    def cps_maximo(self) -> int:
        return acessivel.cps_maximo(int(self._daemon.config.poll_hz))

    def velocidade(self) -> int:
        return int(self._daemon.config.mouse_speed)

    def rolagem(self) -> int:
        return int(self._daemon.config.mouse_scroll_speed)

    def publicar(self, uniq: str | None = None) -> dict[str, Any] | None:
        return acessivel.ACESSIVEL.publicar(self.velocidade(), self.rolagem(), uniq)

    def modo(self) -> str:
        return modo_do_servico(self._daemon)

    def abrir(self, pedido: acessivel.Pedido) -> bool:
        daemon = self._daemon
        if getattr(daemon, "_acessivel_suspenso", False):
            return True
        anterior: Any = getattr(daemon, "_motor_acessivel", None)
        novo = anterior is None
        motor: MotorAcessivel = MotorAcessivel(pedido) if novo else anterior
        if not novo:
            motor.trocar(pedido)
        if not motor.abrir(daemon):
            daemon._motor_acessivel = None
            return False
        daemon._motor_acessivel = motor
        if novo:
            logger.info("acessivel_ligou", mao=pedido.mao)
        return True


def atender_ao_acessivel(daemon: Any, pronto: bool) -> None:
    mesa = acessivel.ACESSIVEL
    mesa.atender(pronto and not getattr(daemon, "_acessivel_suspenso", False))
    daemon._o_laco_atende = bool(pronto)
    if (dono := mesa.dono()) is not None and _o_modo_cala(daemon, dono):
        mesa.soltar(motivo=acessivel.SOLTOU_PELO_MODO)


def _mover_o_motor(
    daemon: Any, state: Any, botoes: frozenset[str], gatilhos: tuple[int, int] | None,
) -> bool:
    pedido = acessivel.ACESSIVEL.vale()
    motor = getattr(daemon, "_motor_acessivel", None)
    if pedido is None:
        if motor is not None:
            motor.fechar()
            daemon._motor_acessivel = None
            logger.info("acessivel_soltou", motivo=acessivel.ACESSIVEL.motivo())
        return False
    if state is None:
        if motor is not None:
            motor.soltar()
        return False
    if motor is None or motor.pedido is not pedido:
        if not ServicoAcessivel(daemon).abrir(pedido):
            return True
        motor = daemon._motor_acessivel
    motor.tick(daemon, state, botoes, gatilhos)
    return True


def _eixos_dos_outros(daemon: Any, outros: Any) -> dict[str, tuple[int, int, int, int]]:
    from hefesto_dualsense4unix.daemon.subsystems import poll

    centro = acoes.CENTRO_DO_ANALOGICO
    eixos: dict[str, tuple[int, int, int, int]] = {}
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
                eixos[uniq] = tuple(  # type: ignore[assignment]
                    int(leitura.get(c, centro)) for c in ("lx", "ly", "rx", "ry"))
    except Exception as exc:
        logger.debug("analogicos_dos_outros_sem_leitura", err=str(exc))
    return eixos


class TeclasDoAnalogicoNoDesktop:
    def __init__(self, button_actions: Any, key_bindings: Any) -> None:
        do_mouse, _teclado, _sem_dono = acoes.resolver(button_actions, key_bindings)
        self._teclas = acoes.teclas_dos_analogicos(do_mouse)
        self._teclado: Any = None
        self._desistiu = False

    @property
    def ativa(self) -> bool:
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

    def tick(self, daemon: Any, state: Any, maos: tuple[Mao, ...] | None = None) -> None:
        if not self._teclas or not self._abrir():
            return
        try:
            lidas = maos or ler_as_maos(daemon, state, frozenset())
            self._teclado.dispatch(acoes.direcoes_apertadas(
                self._teclas, [m.eixos for m in lidas]))
        except Exception as exc:
            logger.warning("teclas_do_analogico_dispatch_falhou", err=str(exc))

    def soltar(self) -> None:
        if self._teclado is not None:
            try:
                self._teclado.dispatch(frozenset())
            except Exception as exc:
                logger.debug("teclas_do_analogico_soltar_falhou", err=str(exc))

    def fechar(self) -> None:
        self.soltar()
        if self._teclado is not None:
            try:
                self._teclado.stop()
            except Exception as exc:
                logger.debug("teclas_do_analogico_fechar_falhou", err=str(exc))
        self._teclado = None


def teclas_do_analogico_no_desktop(
    daemon: Any, state: Any, maos: tuple[Mao, ...] | None = None,
) -> None:
    atendente = getattr(daemon, "_teclas_do_analogico", None)
    if atendente is None:
        return
    if getattr(daemon, "_keyboard_device", None) is None or getattr(
            daemon, "_teclado_so_no_jogo", False):
        atendente.soltar()
        return
    atendente.tick(daemon, state, maos)


def soltar_as_teclas_do_analogico(daemon: Any) -> None:
    atendente = getattr(daemon, "_teclas_do_analogico", None)
    if atendente is not None:
        atendente.soltar()


def fechar_as_teclas_do_analogico(daemon: Any) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import trava_da_entrada

    with trava_da_entrada(daemon):
        for nome in ("_teclas_do_analogico", "_clique_escolhido"):
            atendente = getattr(daemon, nome, None)
            if atendente is not None:
                atendente.fechar()
            setattr(daemon, nome, None)


CLIQUES = frozenset(
    token for token, (grupo, _) in acoes.ACOES.items()
    if grupo == acoes.GRUPO_MOUSE and token.startswith("BTN_"))


class CliqueEscolhido:
    def __init__(self, button_actions: Any) -> None:
        escolhas = button_actions if isinstance(button_actions, dict) else {}
        self._escolhidas = {b: t for b, t in escolhas.items() if t in CLIQUES}
        self._mouse: Any = None
        self._desistiu = False

    @property
    def ativa(self) -> bool:
        return bool(self._escolhidas)

    def _abrir(self, daemon: Any) -> bool:
        if self._mouse is not None:
            return True
        if self._desistiu:
            return False
        try:
            from hefesto_dualsense4unix.integrations.uinput_mouse import UinputMouseDevice

            cfg = getattr(daemon, "config", None)
            mouse = UinputMouseDevice(poll_hz=getattr(cfg, "poll_hz", 60))
            if not mouse.start():
                self._desistiu = True
                logger.warning("clique_escolhido_sem_uinput")
                return False
            calados = frozenset(acoes.BOTOES) - frozenset(self._escolhidas)
            mouse.set_button_actions(dict(self._escolhidas), calados)
        except Exception as exc:
            self._desistiu = True
            logger.warning("clique_escolhido_abrir_falhou", err=str(exc))
            return False
        self._mouse = mouse
        return True

    def tick(self, daemon: Any, maos: tuple[Mao, ...]) -> None:
        if not self._escolhidas or not self._abrir(daemon):
            return
        try:
            _despachar_as_maos(self._mouse, maos, *somar(maos))
        except Exception as exc:
            logger.warning("clique_escolhido_dispatch_falhou", err=str(exc))

    def soltar(self) -> None:
        if self._mouse is not None:
            try:
                self._mouse.soltar_o_que_segura()
            except Exception as exc:
                logger.debug("clique_escolhido_soltar_falhou", err=str(exc))

    def fechar(self) -> None:
        self.soltar()
        if self._mouse is not None:
            try:
                self._mouse.stop()
            except Exception as exc:
                logger.debug("clique_escolhido_fechar_falhou", err=str(exc))
        self._mouse = None


def clique_escolhido_no_desktop(daemon: Any, maos: tuple[Mao, ...] | None) -> None:
    atendente = getattr(daemon, "_clique_escolhido", None)
    if atendente is None:
        return
    navegacao = getattr(daemon, "_navegacao_interna", None)
    agindo = navegacao is not None and bool(navegacao.age())
    if maos is None or agindo or getattr(daemon, "_mouse_device", None) is not None:
        atendente.soltar()
        return
    atendente.tick(daemon, maos)


def soltar_o_clique_escolhido(daemon: Any) -> None:
    atendente = getattr(daemon, "_clique_escolhido", None)
    if atendente is not None:
        atendente.soltar()


def trocar_a_tabela_no_jogo(daemon: Any, profile: Any) -> None:
    anterior = getattr(daemon, "_tabela_no_jogo", None)
    if anterior is not None:
        anterior.fechar()
    fechar_as_teclas_do_analogico(daemon)
    do_desktop = TeclasDoAnalogicoNoDesktop(
        getattr(profile, "button_actions", None), getattr(profile, "key_bindings", None))
    daemon._teclas_do_analogico = do_desktop if do_desktop.ativa else None
    clique = CliqueEscolhido(getattr(profile, "button_actions", None))
    daemon._clique_escolhido = clique if clique.ativa else None
    ligada = bool(getattr(profile, "tabela_no_jogo", None))
    daemon._tabela_no_jogo = TabelaNoJogo(
        getattr(profile, "button_actions", None),
        getattr(profile, "key_bindings", None),
        ligada=ligada,
    ) if ligada else None
    daemon._teclado_so_no_jogo = bool(getattr(profile, "teclado_so_no_jogo", None))
    daemon._teclado_sempre = bool(getattr(profile, "teclado_sempre", None))


def _suspenso_pelo_usuario(daemon: Any) -> bool:
    return bool(getattr(daemon, "_emulation_suppressed", False)) and not bool(
        getattr(daemon, "_suppress_from_profile", False))


def so_a_saida_do_modo_jogo(
    botoes: frozenset[str], bindings: Any
) -> frozenset[str]:
    saida = (acoes.TOKEN_SAIR_DO_JOGO,)
    ligacoes = bindings if isinstance(bindings, dict) else {}
    return frozenset(
        botao for botao in botoes if tuple(ligacoes.get(botao, ())) == saida)


def botoes_dos_outros_controles(daemon: Any) -> frozenset[str]:
    return somar(_maos_dos_outros(daemon))[0]


def entregar_so_a_saida_ao_teclado(
    daemon: Any, teclado: Any, botoes: frozenset[str]
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.keyboard import _combine_with_touchpad

    teclado.dispatch(so_a_saida_do_modo_jogo(
        _combine_with_touchpad(daemon, botoes), getattr(teclado, "bindings", None)))


def _mouse_ligado(daemon: Any) -> bool:
    return bool(getattr(getattr(daemon, "config", None), "mouse_emulation_enabled", True))


def botoes_para_o_teclado(
    daemon: Any, botoes_do_p1: frozenset[str], maos: tuple[Mao, ...] | None = None,
) -> frozenset[str]:
    if maos is not None:
        return somar(maos)[0]
    return frozenset(botoes_do_p1) | botoes_dos_outros_controles(daemon)


class RetratoDaNavegacao(NamedTuple):
    ativa: bool
    acessivel: bool


def o_dedo_no_toque(daemon: Any) -> bool:
    leitor = getattr(daemon, "_touchpad_reader", None)
    return leitor is not None and bool(leitor.touch_state().touching or leitor.regions_pressed())


def _nada_anda(daemon: Any, maos: tuple[Mao, ...] | None) -> bool:
    from hefesto_dualsense4unix.integrations.uinput_mouse import MOVE_DEADZONE

    return (
        maos is not None and getattr(daemon._mouse_device, "_ajuste", None) is None
        and not o_dedo_no_toque(daemon)
        and not any(m.botoes or m.l2 or m.r2 for m in maos)
        and all(abs(eixo - acoes.CENTRO_DO_ANALOGICO) < MOVE_DEADZONE
                for m in maos for eixo in m.eixos))


def entregar_a_navegacao(
    daemon: Any, state: Any, emu_buttons: frozenset[str], gatilhos: tuple[int, int],
    retrato: RetratoDaNavegacao, passos: Any, *, cursor: bool = True,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.big_picture import levar_o_big_picture

    with passos.isolado("big_picture"):
        if retrato.acessivel:
            levar_o_big_picture(daemon, None, frozenset())
        else:
            emu_buttons = levar_o_big_picture(daemon, None, emu_buttons)[0]
    maos = None
    if retrato.ativa:
        with passos.isolado("maos_do_tique"):
            maos = maos_do_computador(daemon, state, emu_buttons, gatilhos)
    daemon._maos_do_tique = maos
    daemon._navegacao_parada = _nada_anda(daemon, maos)
    try:
        if cursor:
            with passos.isolado("clique_escolhido"):
                clique_escolhido_no_desktop(daemon, maos)
        if daemon._mouse_device is not None and retrato.ativa:
            if cursor:
                with passos.isolado("mouse"):
                    daemon._dispatch_mouse_emulation(state, emu_buttons)
        else:
            if retrato.ativa:
                soltar_o_mouse(daemon)
            else:
                soltar_o_cursor(daemon)
            if daemon._touchpad_reader is not None:
                discard_touchpad_motion(daemon)
        if retrato.ativa:
            teclas_do_analogico_no_desktop(daemon, state, maos)
        if daemon._keyboard_device is not None:
            with passos.isolado("teclado"):
                no_teclado = botoes_para_o_teclado(daemon, emu_buttons, maos)
                if retrato.acessivel:
                    daemon._prime_keyboard_emulation(no_teclado)
                elif not retrato.ativa:
                    daemon._dispatch_so_a_saida_do_modo_jogo(no_teclado)
                elif daemon._teclado_so_no_jogo:
                    daemon._prime_keyboard_emulation(no_teclado)
                else:
                    daemon._dispatch_keyboard_emulation(no_teclado)
    finally:
        daemon._maos_do_tique = None


def despachar_no_jogo(
    daemon: Any,
    state: Any,
    emu_buttons: frozenset[str],
    *,
    no_jogo: bool,
    gatilhos: tuple[int, int] | None = None,
) -> None:
    try:
        _despachar_no_jogo(daemon, state, emu_buttons, no_jogo=no_jogo, gatilhos=gatilhos)
    finally:
        from hefesto_dualsense4unix.daemon.subsystems.big_picture import da_big_picture

        lidos = bool(getattr(daemon, "_outros_lidos_no_tique", False))
        daemon._outros_lidos_no_tique = False
        bp = None if lidos else da_big_picture(daemon)
        if bp is not None and bp.entrega_a_tecla():
            _maos_dos_outros(daemon)
            daemon._outros_lidos_no_tique = False


def _despachar_no_jogo(
    daemon: Any,
    state: Any,
    emu_buttons: frozenset[str],
    *,
    no_jogo: bool,
    gatilhos: tuple[int, int] | None = None,
) -> None:
    com_o_acessivel = _mover_o_motor(daemon, state, emu_buttons, gatilhos)
    if no_jogo:
        _soltar_o_travado(getattr(daemon, "_mouse_device", None))
        soltar_as_teclas_do_analogico(daemon)
    suspenso = no_jogo and not com_o_acessivel and _suspenso_pelo_usuario(daemon)
    if suspenso or com_o_acessivel:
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
        tabela.tick(daemon, state, emu_buttons, gatilhos)
    elif so_dentro and teclado is not None:
        daemon._dispatch_keyboard_emulation(botoes_para_o_teclado(daemon, emu_buttons))


def _so_a_saida_sob_a_supressao(
    daemon: Any, state: Any, emu_buttons: frozenset[str], tabela: Any, so_dentro: bool,
    teclado: Any,
) -> None:
    try:
        if tabela is not None:
            tabela.so_a_saida(daemon, state, emu_buttons)
        elif so_dentro and teclado is not None:
            entregar_so_a_saida_ao_teclado(
                daemon, teclado, botoes_para_o_teclado(daemon, emu_buttons))
    except Exception as exc:
        logger.warning("saida_do_modo_jogo_sob_a_supressao_falhou", err=str(exc))


def mover_o_cursor_pelo_giro(daemon: DaemonProtocol, botoes_do_primario: frozenset[str]) -> None:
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
    reader = getattr(daemon, "_touchpad_reader", None)
    consume = getattr(reader, "consume_motion", None)
    if consume is not None:
        with contextlib.suppress(Exception):
            consume()


__all__ = [
    "MotorAcessivel",
    "ServicoAcessivel",
    "atender_ao_acessivel",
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
