"""REPOR-O-LANCADOR-01 — o «Reiniciar o serviço» fecha e reabre o lançador."""

from __future__ import annotations

import subprocess
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import reposicao_dos_lancadores as rl

JOGO_ABERTO_DE_VERDADE = rl.jogo_aberto


class _Saida:
    def __init__(self, texto: str = "", rc: int = 0) -> None:
        self.stdout = texto
        self.returncode = rc


@pytest.fixture(autouse=True)
def _sem_jogo(monkeypatch: pytest.MonkeyPatch) -> None:
    """Por padrão não há jogo aberto — quem mede o contrário diz."""
    monkeypatch.setattr(rl, "jogo_aberto", lambda: False)


def test_ninguem_pergunta_por_pgrep_dash_f(monkeypatch: pytest.MonkeyPatch) -> None:
    """O DEFEITO VIVO DE 21/09/2026, preso por régua."""
    vistos: list[list[str]] = []

    def _espiao(args: list[str], **_k: Any) -> _Saida:
        vistos.append(args)
        return _Saida(rc=1)

    monkeypatch.setattr(rl, "_rodar", _espiao)
    monkeypatch.setattr(rl.shutil, "which", lambda _n: "/usr/bin/flatpak")

    for lancador in rl.LANCADORES:
        rl.pids_de(lancador)

    for args in vistos:
        assert not (args[:1] == ["pgrep"] and "-f" in args), (
            f"{args!r} pergunta por LINHA DE COMANDO — a pergunta casa quem pergunta")


def test_o_flatpak_e_lido_por_instancia_e_nao_por_texto(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """`flatpak ps` lista instâncias; a coluna tem de casar o id INTEIRO."""
    saida = ("com.heroicgameslauncher.hgl\t4242\n"
             "net.lutris.Lutris\t99\n"
             "io.github.outro.Coisa\t7\n")
    monkeypatch.setattr(rl, "_rodar", lambda *_a, **_k: _Saida(saida))
    monkeypatch.setattr(rl.shutil, "which", lambda _n: "/usr/bin/flatpak")

    assert rl._pids_de_flatpak("com.heroicgameslauncher.hgl") == [4242]
    assert rl._pids_de_flatpak("net.lutris.Lutris") == [99]
    assert rl._pids_de_flatpak("com.heroicgameslauncher") == []


def test_o_proprio_processo_nunca_entra_na_lista(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """O cinto de segurança antes do `os.kill`."""
    import os

    monkeypatch.setattr(rl, "_rodar", lambda *_a, **_k: _Saida(f"{os.getpid()}\n"))
    monkeypatch.setattr(rl.shutil, "which", lambda _n: None)

    assert rl.pids_de(rl.LANCADORES[0]) == []


def test_a_leitura_prende_o_idioma(monkeypatch: pytest.MonkeyPatch) -> None:
    """`LC_ALL=C` em toda leitura — o `flatpak` desta máquina fala português."""
    ambientes: list[dict[str, str]] = []

    def _espiao(*_a: Any, **kwargs: Any) -> _Saida:
        ambientes.append(kwargs.get("env") or {})
        return _Saida(rc=1)

    monkeypatch.setattr(subprocess, "run", _espiao)
    rl._rodar(["pgrep", "-x", "lutris"])

    assert ambientes and ambientes[0].get("LC_ALL") == "C"


def test_com_jogo_aberto_nada_e_fechado(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fechar o lançador fecharia o jogo junto."""
    monkeypatch.setattr(rl, "jogo_aberto", lambda: True)
    monkeypatch.setattr(rl, "abertos", lambda: list(rl.LANCADORES))
    monkeypatch.setattr(rl, "fechar", lambda _x: pytest.fail(
        "fechou o lançador com jogo aberto — o jogo morreria junto"))

    recibo = rl.repor()

    assert recibo.barrado_por_jogo is True
    assert recibo.repostos == ()


def test_a_pergunta_do_jogo_invalida_a_foto_antes(
        monkeypatch: pytest.MonkeyPatch, request: Any) -> None:
    """Decidir um ato destrutivo sobre uma foto de 5 s atrás é decidir errado."""
    request.getfixturevalue("monkeypatch").undo()
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    passos: list[str] = []
    monkeypatch.setattr(slo, "invalidar_varredura_de_proc",
                        lambda: passos.append("invalidou"))
    monkeypatch.setattr(slo, "steam_game_running",
                        lambda: passos.append("perguntou") or False)

    rl.jogo_aberto()

    assert passos == ["invalidou", "perguntou"]


def test_fecha_todos_antes_de_reabrir_qualquer_um(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Fechar-e-reabrir um a um faria o segundo subir disputando o físico."""
    ordem: list[str] = []
    dois = [rl.LANCADORES[0], rl.LANCADORES[1]]
    monkeypatch.setattr(rl, "abertos", lambda: dois)
    monkeypatch.setattr(rl, "fechar",
                        lambda x: ordem.append(f"fechou:{x.chave}") or True)
    monkeypatch.setattr(rl, "abrir",
                        lambda x: ordem.append(f"abriu:{x.chave}") or True)

    rl.repor()

    assert ordem == ["fechou:steam", "fechou:heroic",
                     "abriu:steam", "abriu:heroic"]


def test_quem_nao_fecha_nao_e_reaberto(monkeypatch: pytest.MonkeyPatch) -> None:
    """Abrir um lançador que continua aberto criaria a segunda instância."""
    monkeypatch.setattr(rl, "abertos", lambda: list(rl.LANCADORES))
    monkeypatch.setattr(rl, "fechar", lambda x: x.chave != "heroic")
    abertos_de_novo: list[str] = []
    monkeypatch.setattr(rl, "abrir",
                        lambda x: abertos_de_novo.append(x.chave) or True)

    recibo = rl.repor()

    assert "heroic" not in abertos_de_novo
    assert recibo.nao_fecharam == ("Heroic",)


def test_sem_lancador_aberto_nao_se_faz_nada(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rl, "abertos", list)
    monkeypatch.setattr(rl, "fechar", lambda _x: pytest.fail("não havia o que fechar"))

    recibo = rl.repor()

    assert recibo == rl.Recibo()
    assert "Nenhum lançador estava aberto" in rl.frase_do_recibo(recibo)


def test_a_steam_fecha_pelo_dono_do_usuario(monkeypatch: pytest.MonkeyPatch) -> None:
    """`stop_steam` salva a nuvem e fecha o runtime; TERM seria outro dono."""
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    chamou: list[str] = []
    monkeypatch.setattr(slo, "stop_steam", lambda: chamou.append("stop") or True)
    monkeypatch.setattr(rl.os, "kill", lambda *_a: pytest.fail(
        "mandou sinal na Steam em vez de chamar o dono"))

    assert rl.fechar(rl.LANCADORES[0]) is True
    assert chamou == ["stop"]


def test_a_steam_abre_pelo_dono_do_usuario(monkeypatch: pytest.MonkeyPatch) -> None:
    """`open_or_focus_steam` ainda FOCA a janela quando a janela já está de pé."""
    from hefesto_dualsense4unix.integrations import steam_launcher

    chamou: list[str] = []
    monkeypatch.setattr(steam_launcher, "open_or_focus_steam",
                        lambda *_a, **_k: chamou.append("abriu") or True)

    assert rl.abrir(rl.LANCADORES[0]) is True
    assert chamou == ["abriu"]


def test_o_lancador_abre_com_ambiente_limpo(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Herdar o interpretador de quem chamou contamina TODO jogo dali em diante."""
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import (
        VARIAVEIS_DO_INTERPRETADOR,
    )

    for nome in VARIAVEIS_DO_INTERPRETADOR:
        monkeypatch.setenv(nome, "/uma/coisa")
    vistos: list[dict[str, str]] = []

    class _Popen:
        def __init__(self, _cmd: list[str], **kwargs: Any) -> None:
            vistos.append(kwargs.get("env") or {})

    monkeypatch.setattr(rl.subprocess, "Popen", _Popen)
    monkeypatch.setattr(rl.shutil, "which", lambda _n: "/usr/bin/flatpak")

    assert rl.abrir(rl.LANCADORES[1]) is True
    assert vistos, "o lançador não foi aberto"
    for nome in VARIAVEIS_DO_INTERPRETADOR:
        assert nome not in vistos[0], (
            f"{nome} atravessou para o lançador — e daí para todo jogo dele")


def test_o_reiniciar_da_aba_repoe_depois_do_restart(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """A ORDEM É A ENTREGA: o lançador nasce com o daemon já de pé."""
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema

    passos: list[str] = []
    monkeypatch.setattr(a09_sistema, "_trava", lambda *_a: "")
    monkeypatch.setattr(a09_sistema, "_systemctl",
                        lambda v, *_m: passos.append(f"systemctl:{v}"))
    monkeypatch.setattr(rl, "repor", lambda: passos.append("repôs") or rl.Recibo())

    a09_sistema.reiniciar(None, {}, None)

    assert passos == ["systemctl:restart", "repôs"]


def test_a_reposicao_que_falha_nao_derruba_o_reiniciar(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """O `restart` já deu `rc=0` — levantar aqui mentiria sobre ele."""
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema

    monkeypatch.setattr(a09_sistema, "_trava", lambda *_a: "")
    monkeypatch.setattr(a09_sistema, "_systemctl", lambda _v, *_m: None)

    def _explode() -> rl.Recibo:
        raise RuntimeError("o flatpak sumiu")

    monkeypatch.setattr(rl, "repor", _explode)

    a09_sistema.reiniciar(None, {}, None)


def test_a_trava_continua_vindo_antes_de_tudo(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Com o serviço desligado não há o que reiniciar — nem o que repor."""
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema

    monkeypatch.setattr(a09_sistema, "_trava",
                        lambda *_a: "O serviço está desligado.")
    monkeypatch.setattr(a09_sistema, "_systemctl",
                        lambda _v, *_m: pytest.fail("reiniciou com a trava de pé"))
    monkeypatch.setattr(rl, "repor",
                        lambda: pytest.fail("repôs com a trava de pé"))

    with pytest.raises(RuntimeError):
        a09_sistema.reiniciar(None, {}, None)


def test_o_reiniciar_do_tray_repoe_tambem(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Mesmo botão, mesmo ato — venha da aba ou da bandeja."""
    from hefesto_dualsense4unix.cli import cmd_tray

    class _Janela:
        def _invoke_systemctl(self, *_a: Any, **_k: Any) -> Any:
            return _Saida(rc=0)

    import hefesto_dualsense4unix.app.actions.daemon_actions as da

    monkeypatch.setattr(da, "invoke_systemctl", _Janela()._invoke_systemctl)
    repos: list[str] = []
    monkeypatch.setattr(rl, "repor", lambda: repos.append("repôs") or rl.Recibo())

    assert cmd_tray._servico("restart") is True
    assert repos == ["repôs"]


def test_parar_o_servico_nao_mexe_no_lancador(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """A decisão de produto é sobre o REINICIAR. Parar é outro ato."""
    from hefesto_dualsense4unix.cli import cmd_tray

    class _Janela:
        def _invoke_systemctl(self, *_a: Any, **_k: Any) -> Any:
            return _Saida(rc=0)

    import hefesto_dualsense4unix.app.actions.daemon_actions as da

    monkeypatch.setattr(da, "invoke_systemctl", _Janela()._invoke_systemctl)
    monkeypatch.setattr(rl, "repor", lambda: pytest.fail(
        "o «Parar o serviço» mexeu no lançador"))

    assert cmd_tray._servico("stop") is True


def test_a_frase_diz_o_que_aconteceu() -> None:
    frase = rl.frase_do_recibo(rl.Recibo(
        estavam_abertos=("Steam", "Heroic"),
        repostos=("Steam",),
        nao_fecharam=("Heroic",)))
    assert "Steam" in frase
    assert "Heroic" in frase
    assert "Não consegui fechar" in frase


def _arvore_do_heroic(raiz: Any, filhos: list[tuple[str, str, str]]) -> None:
    """O Heroic de flatpak (a caixa `bwrap` no pid 100) e os filhos dele num `/proc` de mentira."""
    for pid, pai, comm, cmdline, ambiente in [
        (100, 1, "bwrap", "bwrap --args 40 heroic", ""),
        (101, 100, "heroic", "/app/heroic/heroic", ""),
        *((102 + n, 101, c, linha, amb) for n, (c, linha, amb) in enumerate(filhos)),
    ]:
        pasta = raiz / str(pid)
        pasta.mkdir(parents=True)
        (pasta / "comm").write_text(comm + "\n")
        (pasta / "cmdline").write_bytes(cmdline.replace(" ", "\0").encode() + b"\0")
        (pasta / "stat").write_text(f"{pid} ({comm}) S {pai} {pid}\n")
        (pasta / "environ").write_bytes(ambiente.encode() + b"\0")


_AJUDANTES = [
    ("heroic", "/app/heroic/heroic --type=renderer", ""),
    ("chrome_crashpad", "/app/heroic/chrome_crashpad_handler --monitor-self", ""),
    ("zypak-sandbox", "/app/bin/zypak-sandbox", ""),
]


@pytest.mark.parametrize("jogo", [True, False])
def test_o_heroic_com_jogo_debaixo_nao_e_fechado(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any, jogo: bool
) -> None:
    """D-1911-O-JOGO-ABERTO-SE-VE-EM-QUALQUER-LANCADOR: o pid do flatpak é a caixa do jogo."""
    filhos = [*_AJUDANTES, *([("Jogo.x86_64", "/jogos/Jogo.x86_64", "")] if jogo else [])]
    _arvore_do_heroic(tmp_path / "proc", filhos)
    monkeypatch.setattr(rl, "RAIZ_PROC", str(tmp_path / "proc"))
    from hefesto_dualsense4unix.integrations import quem_o_jogo_le as qjl

    monkeypatch.setattr(qjl, "RAIZ_RUNTIME", str(tmp_path))
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    heroic = next(x for x in rl.LANCADORES if x.chave == "heroic")
    monkeypatch.setattr(rl, "jogo_aberto", lambda: False)
    monkeypatch.setattr(rl, "abertos", lambda: [heroic])
    monkeypatch.setattr(rl, "pids_de", lambda x: [100] if x is heroic else [])
    fechados: list[str] = []
    monkeypatch.setattr(rl, "fechar", lambda x: fechados.append(x.chave) or True)
    monkeypatch.setattr(rl, "abrir", lambda _x: True)

    recibo = rl.repor()

    assert recibo.barrado_por_jogo is jogo
    assert fechados == ([] if jogo else ["heroic"])


def test_o_jogo_do_heroic_sem_a_steam_e_jogo_aberto(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    """A pergunta antes de fechar não é só a da Steam: o jogo do umu também é jogo."""
    from hefesto_dualsense4unix.integrations import quem_o_jogo_le as qjl
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    _arvore_do_heroic(tmp_path / "proc", [("Jogo.exe", "/jogos/Jogo.exe", "UMU_ID=umu-0")])
    monkeypatch.setattr(qjl, "RAIZ_PROC", str(tmp_path / "proc"))
    monkeypatch.setattr(qjl, "RAIZ_SYS", str(tmp_path / "sys"))
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)

    assert JOGO_ABERTO_DE_VERDADE() is True
