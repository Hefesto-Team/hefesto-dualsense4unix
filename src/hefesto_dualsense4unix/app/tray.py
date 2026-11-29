"""Tray icon do HefestoApp: close-to-tray + atalhos rápidos."""
# ruff: noqa: E402
from __future__ import annotations

import contextlib
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from hefesto_dualsense4unix.app.ambiente import ambiente_efetivo, aviso_da_bandeja_ausente
from hefesto_dualsense4unix.integrations.desktop_notifications import (
    notify,
    statusnotifierwatcher_available,
)
from hefesto_dualsense4unix.utils import identidade
from hefesto_dualsense4unix.utils.i18n import _
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

TRAY_APP_ID = identidade.atual().app_id

TRAY_ICON_NAME = f"{identidade.atual().icone}-symbolic"

TRAY_ICON_NAME_LEGADO = identidade.atual().icone

TRAY_ICON_FALLBACK = "input-gaming"
REDE_DA_BANDEJA_SEC = 60
ESPERA_DA_MUDANCA_MS = 300
ACTIVE_MARKER = "> "

_INDICATOR_DEFERRED_MS = 1500

CONFERENCIA_SEC = 3600
_PRIMEIRA_CONFERENCIA_SEC = 90

_WATCHER_PROBE_RETRIES = 30
_WATCHER_PROBE_RETRY_MS = 1000

_TRAY_WARNED_FLAG_NAME = "cosmic_tray_warned.flag"

_EVENTOS_QUE_MUDAM = frozenset({
    Gio.FileMonitorEvent.CHANGES_DONE_HINT,
    Gio.FileMonitorEvent.CREATED,
    Gio.FileMonitorEvent.DELETED,
    Gio.FileMonitorEvent.MOVED_IN,
    Gio.FileMonitorEvent.MOVED_OUT,
    Gio.FileMonitorEvent.RENAMED,
})


def _desktop_is_cosmic() -> bool:
    """True se XDG_CURRENT_DESKTOP/XDG_SESSION_DESKTOP indicam COSMIC."""
    desktops = (
        os.environ.get("XDG_CURRENT_DESKTOP", "")
        + ":"
        + os.environ.get("XDG_SESSION_DESKTOP", "")
    ).lower()
    return "cosmic" in desktops

def _bandeja_xembed_de_pe() -> bool | None:
    """A bandeja XEmbed do X11 mostra o ícone (o AppIndicator a usa sem o watcher)?

    ``False`` fora do X11, onde não há XEmbed; ``None`` quando o servidor X não responde.
    """
    tela = Gdk.Display.get_default()
    if tela is None or "X11" not in type(tela).__name__:
        return False
    try:
        from Xlib import X
        from Xlib import display as xdisplay

        conexao = xdisplay.Display(tela.get_name())
    except Exception as exc:
        logger.debug("bandeja_xembed_sem_resposta", err=str(exc))
        return None
    try:
        nome = f"_NET_SYSTEM_TRAY_S{conexao.get_default_screen()}"
        return bool(conexao.get_selection_owner(conexao.intern_atom(nome)) != X.NONE)
    except Exception as exc:
        logger.debug("bandeja_xembed_sem_resposta", err=str(exc))
        return None
    finally:
        conexao.close()


ShowFn = Callable[[], None]
def _painel_recolore_simbolico() -> bool:
    """O painel desta sessão sabe desenhar o ícone SIMBÓLICO em SVG?"""
    sessao = (
        os.environ.get("XDG_CURRENT_DESKTOP", "")
        + " "
        + os.environ.get("XDG_SESSION_DESKTOP", "")
    ).upper()
    if "COSMIC" in sessao:
        return True
    return "GNOME" not in sessao


QuitFn = Callable[[], None]
ListProfilesFn = Callable[[], list[dict[str, Any]]]
SwitchProfileFn = Callable[[str], bool]
StateFn = Callable[[], dict[str, Any] | None]

ModoFn = Callable[[bool], bool]
ReconectarFn = Callable[[], bool]
ServicoFn = Callable[[str], bool]


@dataclass
class AppTray:
    """Controla o tray; ao clicar abre janela, 'Sair' encerra o processo."""

    on_show_window: ShowFn
    on_quit: QuitFn
    on_list_profiles: ListProfilesFn
    on_switch_profile: SwitchProfileFn
    on_state: StateFn | None = None
    on_set_modo: ModoFn | None = None
    on_reconectar: ReconectarFn | None = None
    on_servico: ServicoFn | None = None
    on_sem_hospedeiro: Callable[[], None] | None = None

    _indicator: Any = None
    _indicator_ns: Any = None
    _menu: Gtk.Menu | None = None
    _profiles_submenu: Gtk.Menu | None = None
    _profiles_item: Gtk.MenuItem | None = None
    _status_item: Gtk.MenuItem | None = None
    _profile_menu_items: list[Gtk.MenuItem] = field(default_factory=list)
    _refresh_inflight: bool = False
    _modo_ligado_item: Any = None
    _modo_desligado_item: Any = None
    _servico_item: Any = None
    _servico_de_pe: bool = False
    _pintando_o_modo: bool = False
    _perfis_no_menu: tuple[tuple[str, bool], ...] | None = None
    _perfis_esperando_tela: list[dict[str, Any]] | None = None
    _tela: Any = None
    _escuta_da_tela: int = 0
    _vigias: list[Any] = field(default_factory=list)
    _conferencia_agendada: bool = False
    _refazer_ao_fim: bool = False

    def is_available(self) -> bool:
        ok, _ = probe_gi_availability()
        return ok

    def start(self) -> bool:
        ok, msg = probe_gi_availability()
        if not ok:
            logger.warning("apptray_unavailable", msg=msg)
            return False

        if _desktop_is_cosmic():
            logger.info(
                "apptray_deferred_for_cosmic",
                delay_ms=_INDICATOR_DEFERRED_MS,
                hint=(
                    "cosmic-applet-status-area registra o watcher D-Bus "
                    "alguns ms apos o login; criar o Indicator imediato "
                    "perde a primeira fase."
                ),
            )
            GLib.timeout_add(
                _INDICATOR_DEFERRED_MS,
                lambda: (self._start_deferred(), False)[1],
            )
            return True

        return self._start_deferred()

    def _start_deferred(self) -> bool:
        """Cria o indicator de fato. Roda imediatamente em GNOME/KDE/etc"""
        import gi as _gi

        indicator_cls, category = self._resolve_indicator(_gi)

        icon = self._preferred_icon()
        self._indicator = indicator_cls.new(TRAY_APP_ID, icon, category)
        self._ensinar_o_caminho_do_icone(icon)
        ns = indicator_cls._hefesto_ns
        self._indicator_ns = ns
        self._indicator.set_status(ns.IndicatorStatus.ACTIVE)
        self._indicator.set_title(identidade.atual().nome_longo)

        self._menu = Gtk.Menu()

        self._status_item = Gtk.MenuItem(label=_("Hefesto - DualSense4Unix"))
        self._status_item.set_sensitive(False)
        self._menu.append(self._status_item)

        self._menu.append(Gtk.SeparatorMenuItem())

        self._profiles_item = Gtk.MenuItem(label=_("Perfis"))
        self._profiles_submenu = Gtk.Menu()
        self._profiles_item.set_submenu(self._profiles_submenu)
        self._menu.append(self._profiles_item)

        self._menu.append(Gtk.SeparatorMenuItem())

        show = Gtk.MenuItem(label=_("Abrir programa"))
        show.connect("activate", lambda _w: self.on_show_window())
        self._menu.append(show)

        self._montar_os_atos_do_jogo()
        self._montar_os_atos_do_servico()

        self._menu.append(Gtk.SeparatorMenuItem())

        quit_item = Gtk.MenuItem(label=_("Sair"))
        quit_item.connect("activate", lambda _w: self._ao_sair())
        self._menu.append(quit_item)

        self._ouvir_as_telas()
        self._render_profiles([])

        self._menu.show_all()
        self._indicator.set_menu(self._menu)

        self._menu.connect("show", self._ao_abrir_o_menu)
        self._armar_a_atualizacao()
        GLib.timeout_add_seconds(CONFERENCIA_SEC, self._tick_da_conferencia)
        GLib.timeout_add_seconds(_PRIMEIRA_CONFERENCIA_SEC, self._primeira_conferencia)

        logger.info("apptray_started", icon=icon)

        GLib.timeout_add(
            _WATCHER_PROBE_RETRY_MS,
            lambda: self._probe_watcher_with_retries(0),
        )

        return True

    def _probe_watcher_with_retries(self, attempt: int) -> bool:
        """Probe StatusNotifierWatcher com retries, em toda sessão.

        As tentativas cobrem o login: o painel pode registrar o watcher segundos depois da bandeja
        do autostart (5,5 s medidos em 25/11/2026 numa sessão COSMIC), e o veredito só sai depois
        de `_WATCHER_PROBE_RETRIES` sondas, uma a cada `_WATCHER_PROBE_RETRY_MS`.

        Só avisa se TODAS falharem com a certeza de que o ícone não aparece, e então diz a quem
        chamou (`on_sem_hospedeiro`). Não sabe quem não conseguiu perguntar ao D-Bus, e quem tem a
        bandeja XEmbed do X11 mostra o ícone sem o watcher: nos dois, o ícone fica e nada se avisa.
        """
        ha_watcher = statusnotifierwatcher_available()
        if ha_watcher:
            logger.debug("statusnotifierwatcher_disponivel_apos_retry", attempt=attempt)
            return False
        if attempt + 1 < _WATCHER_PROBE_RETRIES:
            GLib.timeout_add(
                _WATCHER_PROBE_RETRY_MS,
                lambda: self._probe_watcher_with_retries(attempt + 1),
            )
            return False
        if ha_watcher is None:
            logger.info("bandeja_sem_resposta_do_dbus")
            return False
        xembed = _bandeja_xembed_de_pe()
        if xembed is not False:
            logger.info("bandeja_sem_watcher_com_xembed", xembed=xembed)
            return False
        self._maybe_notify_tray_missing()
        if self.on_sem_hospedeiro is not None:
            self.on_sem_hospedeiro()
        return False

    @staticmethod
    def _maybe_notify_tray_missing() -> None:
        """Emite notify de tray indisponível só se ainda não avisou (flag persistente).

        A frase é a do ambiente da sessão (`app/ambiente.py`): o que ligar muda do COSMIC ao GNOME.
        """
        from hefesto_dualsense4unix.utils.xdg_paths import runtime_dir

        try:
            flag_path = runtime_dir(ensure=True) / _TRAY_WARNED_FLAG_NAME
        except Exception as exc:
            logger.debug("tray_warned_flag_path_falhou", err=str(exc))
            flag_path = None

        reset = os.environ.get(
            "HEFESTO_DUALSENSE4UNIX_RESET_TRAY_WARNING", ""
        ).strip() in ("1", "true", "yes")
        if reset and flag_path is not None:
            with contextlib.suppress(OSError):
                flag_path.unlink()

        if flag_path is not None and flag_path.exists():
            logger.debug("tray_warning_ja_avisado_em_sessao_anterior")
            return

        ambiente = ambiente_efetivo()
        logger.warning("statusnotifierwatcher_ausente", ambiente=ambiente)
        notify(
            summary=identidade.atual().nome_longo,
            body=aviso_da_bandeja_ausente(ambiente),
            icon="input-gaming",
            timeout_ms=10000,
            once_key=f"{ambiente}_tray_missing",
        )
        if flag_path is not None:
            with contextlib.suppress(OSError):
                flag_path.write_text(
                    "Hefesto - DualSense4Unix tray warning shown.\n", encoding="utf-8"
                )

    def stop(self) -> None:
        if self._indicator is not None:
            try:
                ns = getattr(self, "_indicator_ns", None)
                if ns is not None:
                    self._indicator.set_status(ns.IndicatorStatus.PASSIVE)
            except Exception:
                pass
            self._indicator = None
        if self._tela is not None and self._escuta_da_tela:
            self._tela.disconnect(self._escuta_da_tela)
        self._tela = None
        self._escuta_da_tela = 0
        for vigia in self._vigias:
            with contextlib.suppress(Exception):
                vigia.cancel()
        self._vigias = []

    def _armar_a_atualizacao(self) -> None:
        """A bandeja pergunta quando algo pode ter mudado; o relógio é só a rede de segurança."""
        GLib.timeout_add_seconds(REDE_DA_BANDEJA_SEC, self._tick_refresh)
        self._vigiar_o_que_muda()
        self._tick_refresh()

    @staticmethod
    def _o_que_vigiar() -> list[tuple[Path, Callable[[str], bool]]]:
        """As três pastas que mudam o que o menu mostra, cada uma com o nome que importa."""
        from hefesto_dualsense4unix.utils import xdg_paths

        socket = xdg_paths.ipc_socket_name()
        return [
            (xdg_paths.profiles_dir(), lambda nome: nome.endswith(".json")),
            (
                xdg_paths.config_dir(),
                lambda nome: nome.endswith(".flag")
                or nome in ("session.json", "active_profile.txt"),
            ),
            (xdg_paths.runtime_dir(), lambda nome: nome == socket),
        ]

    def _vigiar_o_que_muda(self) -> None:
        for pasta, importa in self._o_que_vigiar():
            try:
                vigia = Gio.File.new_for_path(str(pasta)).monitor_directory(
                    Gio.FileMonitorFlags.WATCH_MOVES, None)
            except (GLib.Error, OSError) as erro:
                logger.debug("apptray_pasta_sem_vigia", pasta=str(pasta), erro=str(erro))
                continue
            vigia.connect("changed", self._ao_mudar_a_pasta, importa)
            self._vigias.append(vigia)

    def _ao_mudar_a_pasta(
        self, _vigia: Any, arquivo: Any, outro: Any, evento: Any, importa: Callable[[str], bool],
    ) -> None:
        if evento not in _EVENTOS_QUE_MUDAM:
            return
        nomes = [a.get_basename() for a in (arquivo, outro) if a is not None]
        if any(importa(nome) for nome in nomes if nome):
            self._pedir_a_conferencia()

    def _pedir_a_conferencia(self) -> None:
        """Junta a rajada de mudanças numa pergunta só, um instante depois da última."""
        if self._conferencia_agendada:
            return
        self._conferencia_agendada = True
        GLib.timeout_add(ESPERA_DA_MUDANCA_MS, self._conferir_agora)

    def _conferir_agora(self) -> bool:
        self._conferencia_agendada = False
        self._tick_refresh()
        return False

    def _ao_abrir_o_menu(self, *_args: Any) -> None:
        self._tick_refresh()

    def _ouvir_as_telas(self) -> None:
        """Uma tela que volta aplica a troca de perfis que chegou enquanto não havia nenhuma."""
        tela = Gdk.Display.get_default()
        if tela is None or tela is self._tela:
            return
        self._tela = tela
        self._escuta_da_tela = tela.connect("monitor-added", self._ao_chegar_uma_tela)

    def _ao_chegar_uma_tela(self, _tela: Any, _monitor: Any) -> None:
        pendentes = self._perfis_esperando_tela
        if pendentes is not None:
            self._render_profiles(pendentes)

    @staticmethod
    def _ha_tela_para_perguntar() -> bool:
        """Cada widget novo pergunta ao GTK a escala da tela 0; sem tela, vira aviso."""
        tela = Gdk.Display.get_default()
        return tela is None or tela.get_n_monitors() > 0

    def _montar_os_atos_do_jogo(self) -> None:
        """«Ligado/Desligado» e «Reconectar controles» — os da aba Jogar."""
        if self._menu is None:
            return
        if self.on_set_modo is None and self.on_reconectar is None:
            return

        self._menu.append(Gtk.SeparatorMenuItem())

        if self.on_set_modo is not None:
            self._modo_ligado_item = Gtk.RadioMenuItem(label=_("Ligado"))
            self._modo_ligado_item.set_use_underline(False)
            self._modo_desligado_item = Gtk.RadioMenuItem(
                label=_("Desligado"), group=self._modo_ligado_item)
            self._modo_desligado_item.set_use_underline(False)
            for item, ligado in ((self._modo_ligado_item, True),
                                 (self._modo_desligado_item, False)):
                item.connect("activate", self._ao_escolher_o_modo, ligado)
                self._menu.append(item)

        if self.on_reconectar is not None:
            item = Gtk.MenuItem(label=_("Reconectar controles"))
            item.set_use_underline(False)
            item.connect("activate", lambda _w: self._chamar_sem_cair(
                self.on_reconectar))
            self._menu.append(item)

    def _montar_os_atos_do_servico(self) -> None:
        """«Reiniciar o serviço» e o par «Parar»/«Ativar» — os da aba Sistema."""
        if self._menu is None or self.on_servico is None:
            return

        self._menu.append(Gtk.SeparatorMenuItem())

        reiniciar = Gtk.MenuItem(label=_("Reiniciar o serviço"))
        reiniciar.set_use_underline(False)
        reiniciar.connect("activate", lambda _w: self._chamar_sem_cair(
            lambda: self._mexer_no_servico("restart")))
        self._menu.append(reiniciar)

        self._servico_item = Gtk.MenuItem(label=_("Parar o serviço"))
        self._servico_item.set_use_underline(False)
        self._servico_item.connect("activate", self._ao_mexer_no_servico)
        self._menu.append(self._servico_item)

    def _ao_escolher_o_modo(self, item: Any, ligado: bool) -> None:
        """Só age no rádio que ACABOU de ser marcado, e nunca no eco da pintura."""
        if self._pintando_o_modo or not item.get_active():
            return
        definir = self.on_set_modo
        if definir is not None:
            self._chamar_sem_cair(lambda: self._fora_do_fio(
                lambda: definir(ligado), "apptray_modo_nao_pegou", ligado=ligado))

    def _ao_sair(self) -> None:
        """«Sair» PARA o serviço e só então fecha o ícone.

        DESLIGAR-O-HEFESTO-DEVOLVE-O-CONTROLE-AO-LINUX-01 (08/10/2026): o item
        só chamava o ``on_quit`` (``Gtk.main_quit``), então o ícone sumia e o
        daemon seguia de pé segurando o controle: quem clica em «Sair» acredita
        que o Hefesto acabou. O ato é o MESMO do «Parar o serviço» (e da aba
        Sistema): ``on_servico("stop")``, fora do fio da janela. Se a parada
        falha, o ícone FICA e o aviso vai ao registro e à tela — sumir com o ícone de um
        serviço que segue rodando é o defeito que este ato cura. Sem
        ``on_servico`` (um tray sem serviço para parar) só sai.
        """
        if self.on_servico is None:
            self.on_quit()
            return
        from hefesto_dualsense4unix.app.ipc_bridge import run_in_thread
        from hefesto_dualsense4unix.utils.marca_do_parar import lembrar_o_parar

        lembrar_o_parar(False)
        servico = self.on_servico

        def _parou(deu_certo: Any) -> bool:
            if deu_certo:
                self.on_quit()
            else:
                logger.warning("apptray_sair_nao_parou")
            return False

        def _nao_parou(erro: Exception) -> bool:
            logger.warning("apptray_sair_nao_parou", erro=str(erro))
            return False

        run_in_thread(
            AppTray._com_aviso(
                lambda: servico("stop"),
                _("Não consegui parar o serviço: o ícone fica na bandeja."),
            ),
            _parou,
            _nao_parou,
        )

    def _ao_mexer_no_servico(self, _item: Any) -> None:
        """Para quando está de pé; liga quando está parado."""
        if self.on_servico is None:
            return
        self._chamar_sem_cair(
            lambda: self._mexer_no_servico("stop" if self._servico_de_pe else "start"))

    def _mexer_no_servico(self, verbo: str) -> None:
        """`restart`, `start` e `stop` fora do fio da janela, como o «Sair» (`_ao_sair`).

        A unit é `Type=notify`: o `start` e o `restart` só voltam com o IPC de pé (até o
        `TimeoutStartSec` da unit), e chamar na thread do GTK congelaria a bandeja nesse tempo.
        """
        servico = self.on_servico
        if servico is None:
            return
        from hefesto_dualsense4unix.utils.marca_do_parar import lembrar_o_parar

        lembrar_o_parar(verbo == "stop")
        self._fora_do_fio(lambda: servico(verbo), "apptray_servico_nao_pegou", verbo=verbo)

    @staticmethod
    def _com_aviso(ato: Any, aviso: str) -> Any:
        """O `ato` que, ao dar `False` ou levantar, diz `aviso` a quem usa (na thread worker)."""

        def _avisar() -> None:
            notify(
                summary=identidade.atual().nome_longo,
                body=aviso,
                icon="dialog-warning",
                timeout_ms=6000,
            )

        def _com_o_aviso() -> Any:
            try:
                deu_certo = ato()
            except Exception:
                _avisar()
                raise
            if not deu_certo:
                _avisar()
            return deu_certo

        return _com_o_aviso

    def _ao_escolher_o_perfil(self, nome: str) -> None:
        """O clique num perfil: a troca vai à thread worker, e a que não pegou avisa."""
        trocar = self.on_switch_profile
        aviso = _("Não consegui trocar para o perfil «{nome}».").format(nome=nome)
        self._chamar_sem_cair(lambda: self._fora_do_fio(
            AppTray._com_aviso(lambda: trocar(nome), aviso),
            "apptray_troca_nao_pegou", nome=nome))

    @staticmethod
    def _fora_do_fio(ato: Any, evento: str, **campos: Any) -> None:
        """Roda ``ato`` na thread worker; o que não pegou vira ``evento`` no diário."""
        from hefesto_dualsense4unix.app.ipc_bridge import run_in_thread

        def _terminou(deu_certo: Any) -> bool:
            if not deu_certo:
                logger.warning(evento, **campos)
            return False

        def _nao_pegou(erro: Exception) -> bool:
            logger.warning(evento, erro=str(erro), **campos)
            return False

        run_in_thread(ato, _terminou, _nao_pegou)

    @staticmethod
    def _chamar_sem_cair(acao: Any) -> None:
        """O tray NUNCA cai por causa de um clique — nem por IPC, nem por bug."""
        try:
            acao()
        except Exception as erro:
            logger.warning("apptray_acao_falhou", erro=str(erro))

    def _pintar_o_estado_dos_atos(self, state: dict[str, Any] | None) -> None:
        """Põe os rótulos e as posições no estado de AGORA, a cada tique."""
        de_pe = isinstance(state, dict)
        self._servico_de_pe = de_pe
        if self._servico_item is not None:
            rotulo = _("Parar o serviço") if de_pe else _("Ativar o serviço")
            if self._servico_item.get_label() != rotulo:
                self._servico_item.set_label(rotulo)

        if self._modo_ligado_item is None:
            return
        ligado = self._modo_de_agora(state)
        if ligado is None:
            return
        alvo = self._modo_ligado_item if ligado else self._modo_desligado_item
        if alvo is not None and not alvo.get_active():
            self._pintando_o_modo = True
            try:
                alvo.set_active(True)
            finally:
                self._pintando_o_modo = False

    @staticmethod
    def _modo_de_agora(state: dict[str, Any] | None) -> bool | None:
        """`True` Ligado · `False` Desligado · `None` não se sabe."""
        if not isinstance(state, dict):
            return None
        try:
            from hefesto_dualsense4unix.app.actions.jogar import painel
        except Exception:  # pragma: no cover
            return None
        try:
            return painel.hefesto_ligado(state)
        except Exception:
            return None

    def _primeira_conferencia(self) -> bool:
        self._tick_da_conferencia()
        return False

    def _tick_da_conferencia(self) -> bool:
        """A conferência sem a janela, num fio próprio: o prazo é do atualizador."""
        def _conferir() -> None:
            try:
                from hefesto_dualsense4unix.app.actions.atualizador import conferir_sem_a_janela

                conferir_sem_a_janela()
            except Exception as erro:
                logger.warning("apptray_conferencia_nao_pegou", erro=str(erro))

        threading.Thread(target=_conferir, name="bandeja-conferencia", daemon=True).start()
        return True

    def _tick_refresh(self) -> bool:
        """Dispara a coleta de perfis + estado em thread worker (não bloqueia GTK)."""
        if self._refresh_inflight:
            self._refazer_ao_fim = True
            return True
        self._refresh_inflight = True
        from hefesto_dualsense4unix.app.ipc_bridge import run_in_thread

        run_in_thread(
            self._collect_refresh_data,
            self._on_refresh_done,
            self._on_refresh_failed,
        )
        return True

    def _collect_refresh_data(
        self,
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        """Coleta perfis e estado no worker (bloqueante, FORA da thread GTK)."""
        profiles = self.on_list_profiles()
        state: dict[str, Any] | None = None
        if self.on_state is not None:
            try:
                state = self.on_state()
            except Exception:
                state = None
        return profiles, state

    def _on_refresh_done(self, data: Any) -> bool:
        """Callback de sucesso (thread GTK via GLib.idle_add): renderiza tudo."""
        self._refresh_inflight = False
        profiles, state = data
        self._render_profiles(profiles)
        self._pintar_o_estado_dos_atos(state)
        self._refazer_se_pediram()
        return False

    def _on_refresh_failed(self, _exc: Exception) -> bool:
        """Callback de falha (thread GTK): só libera o guard; mantém UI estável."""
        self._refresh_inflight = False
        self._refazer_se_pediram()
        return False

    def _refazer_se_pediram(self) -> None:
        if self._refazer_ao_fim:
            self._refazer_ao_fim = False
            self._tick_refresh()

    @staticmethod
    def _o_que_o_submenu_mostra(
        profiles: list[dict[str, Any]],
    ) -> tuple[tuple[str, bool], ...]:
        return tuple(
            (str(entry.get("name", "")), bool(entry.get("active")))
            for entry in profiles
            if entry.get("name")
        )

    def _render_profiles(self, profiles: list[dict[str, Any]]) -> None:
        """Refaz o submenu só quando a lista ou o perfil ativo mudou, e só com tela."""
        if self._profiles_submenu is None:
            return
        desejado = self._o_que_o_submenu_mostra(profiles)
        if desejado == self._perfis_no_menu:
            self._perfis_esperando_tela = None
            return
        if not self._ha_tela_para_perguntar():
            self._perfis_esperando_tela = profiles
            return
        self._perfis_esperando_tela = None

        for item in self._profile_menu_items:
            self._profiles_submenu.remove(item)
        self._profile_menu_items = []

        if not desejado:
            item = Gtk.MenuItem.new_with_label(_("(nenhum perfil)"))
            item.set_use_underline(False)
            item.set_sensitive(False)
            self._profiles_submenu.append(item)
            self._profile_menu_items.append(item)
        else:
            for name, ativo in desejado:
                label = f"{ACTIVE_MARKER}{name}" if ativo else name
                item = Gtk.MenuItem.new_with_label(label)
                item.set_use_underline(False)
                item.connect(
                    "activate", lambda _w, n=name: self._ao_escolher_o_perfil(n)
                )
                self._profiles_submenu.append(item)
                self._profile_menu_items.append(item)

        self._profiles_submenu.show_all()
        self._perfis_no_menu = desejado

    def _ensinar_o_caminho_do_icone(self, icone: str) -> None:
        """Diz ao PAINEL onde o arquivo do ícone mora, em vez de só o nome."""
        definir_caminho = getattr(self._indicator, "set_icon_theme_path", None)
        if definir_caminho is None:
            return
        bases = (
            Path.home() / ".local/share/icons/hicolor",
            Path("/usr/share/icons/hicolor"),
            Path("/usr/local/share/icons/hicolor"),
        )
        for base in bases:
            for sufixo in ("symbolic/apps", "scalable/apps", "256x256/apps"):
                pasta = base / sufixo
                for ext in (".svg", ".png"):
                    if (pasta / f"{icone}{ext}").is_file():
                        definir_caminho(str(pasta))
                        logger.info("tray_icon_theme_path", pasta=str(pasta), icone=icone)
                        return
        logger.info("tray_icon_sem_arquivo_no_disco", icone=icone)

    @staticmethod
    def _preferred_icon() -> str:
        """Nome do ícone a pedir ao painel, em ordem de preferência."""
        theme = Gtk.IconTheme.get_default()
        if theme is None:
            return TRAY_ICON_FALLBACK
        ordem = (
            (TRAY_ICON_NAME, TRAY_ICON_NAME_LEGADO)
            if _painel_recolore_simbolico()
            else (TRAY_ICON_NAME_LEGADO, TRAY_ICON_NAME)
        )
        for nome in ordem:
            if theme.has_icon(nome):
                return nome
        return TRAY_ICON_FALLBACK

    @staticmethod
    def _resolve_indicator(gi_mod: Any) -> tuple[Any, Any]:
        for version_name in ("AyatanaAppIndicator3", "AppIndicator3"):
            try:
                gi_mod.require_version(version_name, "0.1")
                mod = __import__("gi.repository", fromlist=[version_name])
                ns = getattr(mod, version_name)
                indicator_cls = ns.Indicator
                category = ns.IndicatorCategory.APPLICATION_STATUS
                indicator_cls._hefesto_ns = ns
                return indicator_cls, category
            except Exception:
                continue
        raise RuntimeError("AppIndicator indisponivel")


def probe_gi_availability() -> tuple[bool, str]:
    """Verifica se GTK3 + AppIndicator estão importáveis."""
    try:
        import gi
    except ImportError:
        return False, (
            "PyGObject não instalado. Rode: ./scripts/dev_bootstrap.sh --with-tray"
        )
    try:
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: F401
    except Exception as exc:
        return False, f"Gtk 3.0 indisponivel: {exc}"

    for version_name in ("AyatanaAppIndicator3", "AppIndicator3"):
        try:
            gi.require_version(version_name, "0.1")
            from gi import repository  # noqa: F401

            return True, f"ok via {version_name}"
        except Exception:
            continue
    return False, (
        "AppIndicator/Ayatana indisponivel. Rode: sudo apt install "
        "gir1.2-ayatanaappindicator3-0.1  # Ubuntu/Pop/Debian"
    )


__all__ = ["AppTray", "probe_gi_availability"]
