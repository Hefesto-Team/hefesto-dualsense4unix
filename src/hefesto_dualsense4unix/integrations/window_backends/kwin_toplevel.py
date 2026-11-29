"""Backend da janela ativa do KDE (KWin) pelo D-Bus.

O KWin não tem chamada D-Bus que devolva a janela em foco; tem o ``org.kde.kwin.Scripting``.
Carrega-se um script de KWin (o mesmo no Plasma 5 e no 6) que chama de volta, por ``callDBus``, o
nome único da conexão do Hefesto com classe, título e PID. Cada leitura é uma volta
(``loadScript``, ``run``, a chamada de volta, ``unloadScript``), sem nunca ativar o KWin
(``sem_ativar``); sem resposta, recua com teto. A conexão é a costura :class:`PonteDoKWin`: a de
verdade é :class:`PonteJeepney`, e o ensaio põe uma de mentira.
"""
from __future__ import annotations

import contextlib
import os
import time
from pathlib import Path
from typing import Any, Protocol

from hefesto_dualsense4unix.integrations.barramento_do_sistema import sem_ativar
from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo
from hefesto_dualsense4unix.utils import xdg_paths
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

NOME_DO_SCRIPT = "hefesto-janela-ativa"

ARQUIVO_DO_SCRIPT = "kwin-janela-ativa.js"

CAMINHO_DA_CHAMADA = "/hefesto"
INTERFACE_DA_CHAMADA = "org.hefesto.Janela"
METODO_DA_CHAMADA = "Resultado"

PRAZO_DA_RESPOSTA_S = 1.0

RECUO_INICIAL_S = 1.0
RECUO_TETO_S = 30.0

_SCRIPT = """\
(function () {
    var w = (workspace.activeWindow !== undefined)
        ? workspace.activeWindow : workspace.activeClient;
    var classe = w ? String(w.resourceClass) : "";
    var titulo = w ? String(w.caption) : "";
    var pid = w ? Math.round(Number(w.pid)) : 0;
    callDBus("%(destino)s", "%(caminho)s", "%(interface)s", "%(membro)s", classe, titulo, pid);
})();
"""


def script_da_janela_ativa(destino: str) -> str:
    """O script de KWin que devolve a janela ativa ao nome único ``destino`` do Hefesto."""
    return _SCRIPT % {
        "destino": destino,
        "caminho": CAMINHO_DA_CHAMADA,
        "interface": INTERFACE_DA_CHAMADA,
        "membro": METODO_DA_CHAMADA,
    }


class PonteDoKWin(Protocol):
    """A conversa com o KWin: devolve ``(classe, título, pid)`` ou levanta ``OSError``."""

    def janela_ativa(self, prazo_s: float) -> tuple[str, str, int]: ...

    def fechar(self) -> None: ...


def _o_desktop_e_kde(ambiente: dict[str, str] | None = None) -> bool:
    env = os.environ if ambiente is None else ambiente
    return "kde" in env.get("XDG_CURRENT_DESKTOP", "").lower()


def gravar_o_script(pasta: Path, texto: str) -> Path:
    """Grava o script do KWin em ``pasta`` e devolve o caminho; ``OSError`` se a pasta não é segura.

    A pasta abre por ``O_NOFOLLOW`` e tem de ser do próprio usuário, sem acesso de grupo nem de
    outros; o arquivo velho sai e o novo nasce ``0600`` por ``O_CREAT|O_EXCL|O_NOFOLLOW``. Quem
    plantar um link ou a pasta não injeta JavaScript no compositor pelo ``loadScript``.
    """
    fd_da_pasta = os.open(pasta, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd_da_pasta)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise OSError(f"a pasta do script do KWin não é privada: {pasta}")
        with contextlib.suppress(FileNotFoundError):
            os.unlink(ARQUIVO_DO_SCRIPT, dir_fd=fd_da_pasta)
        fd = os.open(ARQUIVO_DO_SCRIPT,
                     os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o600, dir_fd=fd_da_pasta)
        with os.fdopen(fd, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)
    finally:
        os.close(fd_da_pasta)
    return pasta / ARQUIVO_DO_SCRIPT


class PonteJeepney:
    """A ponte de verdade: uma conexão da sessão pelo ``jeepney`` (Python puro)."""

    def __init__(self, onde_escrever: Path | None = None) -> None:
        self._conexao: Any = None
        self._onde = onde_escrever
        self._script: Path | None = None

    def _abrir(self) -> Any:
        if self._conexao is not None:
            return self._conexao
        from jeepney.io.blocking import open_dbus_connection

        conexao = open_dbus_connection(bus="SESSION")
        pasta = self._onde if self._onde is not None else xdg_paths.runtime_dir(ensure=True)
        try:
            self._script = gravar_o_script(pasta, script_da_janela_ativa(str(conexao.unique_name)))
        except BaseException:
            conexao.close()
            raise
        self._conexao = conexao
        return self._conexao

    def fechar(self) -> None:
        conexao, self._conexao = self._conexao, None
        if conexao is not None:
            try:
                conexao.close()
            except Exception:
                logger.debug("kwin_conexao_fechar_falhou", exc_info=True)

    def janela_ativa(self, prazo_s: float) -> tuple[str, str, int]:
        """``(classe, título, pid)`` por uma volta do script, ou ``OSError``.

        A chamada de volta pode chegar antes do retorno do ``run``: o filtro a guarda desde antes.
        """
        from jeepney import DBusAddress, MatchRule, MessageType, new_method_call

        try:
            conexao = self._abrir()
            scripting = DBusAddress(
                "/Scripting", bus_name="org.kde.KWin", interface="org.kde.kwin.Scripting")
            conexao.send_and_get_reply(
                sem_ativar(new_method_call(scripting, "unloadScript", "s", (NOME_DO_SCRIPT,))),
                timeout=prazo_s)
            resposta = conexao.send_and_get_reply(
                sem_ativar(new_method_call(
                    scripting, "loadScript", "ss", (str(self._script), NOME_DO_SCRIPT))),
                timeout=prazo_s)
            if resposta.header.message_type == MessageType.error:
                raise OSError("o KWin não está de pé para carregar o script da janela ativa")
            numero = int(resposta.body[0])
            if numero < 0:
                raise OSError("o KWin não carregou o script da janela ativa")
            corrida = DBusAddress(
                f"/Scripting/Script{numero}", bus_name="org.kde.KWin",
                interface="org.kde.kwin.Script")
            volta = MatchRule(type="method_call", interface=INTERFACE_DA_CHAMADA,
                              member=METODO_DA_CHAMADA)
            with conexao.filter(volta) as chegadas:
                conexao.send_and_get_reply(
                    sem_ativar(new_method_call(corrida, "run")), timeout=prazo_s)
                try:
                    mensagem = conexao.recv_until_filtered(chegadas, timeout=prazo_s)
                except TimeoutError as erro:
                    raise OSError("o KWin não respondeu qual janela está ativa") from erro
            return _janela_do_corpo(mensagem.body)
        except OSError:
            self.fechar()
            raise
        except Exception as erro:
            self.fechar()
            raise OSError(f"{type(erro).__name__}: {erro}") from erro
        finally:
            self._descarregar(prazo_s)

    def _descarregar(self, prazo_s: float) -> None:
        conexao = self._conexao
        if conexao is None:
            return
        try:
            from jeepney import DBusAddress, new_method_call

            scripting = DBusAddress(
                "/Scripting", bus_name="org.kde.KWin", interface="org.kde.kwin.Scripting")
            conexao.send_and_get_reply(
                sem_ativar(new_method_call(scripting, "unloadScript", "s", (NOME_DO_SCRIPT,))),
                timeout=prazo_s)
        except Exception:
            logger.debug("kwin_descarregar_falhou", exc_info=True)


def _janela_do_corpo(corpo: tuple[Any, ...]) -> tuple[str, str, int]:
    if len(corpo) < 3:
        raise OSError("a resposta do KWin veio curta")
    classe, titulo, pid = corpo[0], corpo[1], corpo[2]
    try:
        numero = int(pid)
    except (TypeError, ValueError):
        numero = 0
    return str(classe or ""), str(titulo or ""), numero


class KWinBackend:
    """Backend do KDE: a janela ativa do KWin, quando a sessão é KDE e o KWin responde."""

    backend_name: str = "kwin"

    def __init__(
        self,
        ponte: PonteDoKWin | None = None,
        ambiente: dict[str, str] | None = None,
        relogio: Any = time.monotonic,
    ) -> None:
        self._available = _o_desktop_e_kde(ambiente)
        self._ponte = ponte
        self._relogio = relogio
        self._falhas_seguidas = 0
        self._so_depois_de = 0.0
        self.last_failure_reason: str | None = None

    @property
    def available(self) -> bool:
        """True se a sessão é KDE e o backend ainda pode produzir leituras."""
        return self._available

    def _a_ponte(self) -> PonteDoKWin:
        if self._ponte is None:
            self._ponte = PonteJeepney()
        return self._ponte

    def get_active_window_info(self) -> WindowInfo | None:
        if not self._available:
            return None
        if self._relogio() < self._so_depois_de:
            return None
        try:
            classe, titulo, pid = self._a_ponte().janela_ativa(PRAZO_DA_RESPOSTA_S)
        except ImportError:
            self._available = False
            logger.warning("kwin_sem_jeepney")
            return None
        except OSError as erro:
            logger.debug("kwin_sem_resposta", err=str(erro))
            self._recuar()
            return None
        self._falhas_seguidas = 0
        self._so_depois_de = 0.0
        if not classe and not titulo:
            return None
        return WindowInfo(
            wm_class=classe or "unknown", pid=pid, app_id=classe, title=titulo, exe_basename="")

    def _recuar(self) -> None:
        self._falhas_seguidas += 1
        espera = min(RECUO_TETO_S, RECUO_INICIAL_S * 2 ** (self._falhas_seguidas - 1))
        self._so_depois_de = self._relogio() + espera


__all__ = [
    "KWinBackend",
    "PonteDoKWin",
    "PonteJeepney",
    "gravar_o_script",
    "script_da_janela_ativa",
]
