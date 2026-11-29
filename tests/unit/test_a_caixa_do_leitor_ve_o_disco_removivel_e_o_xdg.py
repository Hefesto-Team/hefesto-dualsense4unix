"""A caixa do leitor vê o disco removível e a configuração fora do padrão.

Duas pastas que o leitor enxergava fora da caixa e não dentro, com ``estado=lido`` e a biblioteca
menor: o ``/run/media/<usuário>``, onde o udisks2 monta o disco removível (o ``tmpfs`` do ``/run``
o escondia), e a configuração de quem muda o ``XDG_CONFIG_HOME`` (as ``fontes`` eram literais em
``.config``). A caixa do leitor e a do fixador devolvem o ``/run/media`` só de leitura depois do
``tmpfs``; a porta aceita ``$XDG_CONFIG_HOME/`` e ``$XDG_DATA_HOME/`` em ``fontes``, resolvidos pelo
Hefesto só quando a pasta cai sob a ``HOME`` e fora do que roda na sessão.

TUDO É DE MENTIRA: o ``/run`` e a ``HOME`` moram numa pasta curta fora do ``/tmp``; o ``bwrap`` é o
de verdade.

AS MORDIDAS: sem a devolução do ``/run/media`` o disco some de dentro; com a fonte literal o
``Dolphin.ini`` de ``.cfg`` some de dentro.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from tests.conftest import exigir_caixa_do_bwrap
from tests.unit.test_as_modificacoes_rodam_fora_do_daemon import curto

__all__ = ["curto"]

_EXISTE = """
import json, os, sys
print(json.dumps({c: os.path.exists(c) for c in sys.argv[1:]}))
"""
DOLPHIN = "dolphin-emu/Dolphin.ini"


def _de_dentro(argv: list[str]) -> dict[str, bool]:
    feito = subprocess.run(argv, capture_output=True, text=True, timeout=30, check=False)
    assert feito.returncode == 0, feito.stderr
    resposta: dict[str, bool] = json.loads(feito.stdout)
    return resposta


def _leitor(pasta: Path, *fontes: str) -> censo.LeitorPorProcesso:
    pasta.mkdir(exist_ok=True)
    return censo.LeitorPorProcesso("e", "E", (sys.executable,), pasta, fontes=tuple(fontes))


def _fixador(pasta: Path, *fontes: str) -> censo.FixadorPorProcesso:
    pasta.mkdir(exist_ok=True)
    return censo.FixadorPorProcesso("e", "E", (sys.executable,), pasta, tuple(fontes))


@pytest.fixture
def disco(curto: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Um ``/run`` com o ``/run/media`` do udisks2 e um socket do sistema ao lado."""
    run = curto / "run"
    jogos = run / "media" / "pessoa" / "Jogos"  # (noqa-acento)
    jogos.mkdir(parents=True)
    (jogos / "Jogo.iso").write_bytes(b"")
    (run / "sistema").mkdir()
    (run / "sistema" / "sock").touch()
    monkeypatch.setattr(censo, "_execucao_escondida", lambda: (str(run),))
    monkeypatch.setattr(censo, "DISCOS_REMOVIVEIS_NA_CAIXA", (str(run / "media"),))  # (noqa-acento)
    return run, jogos


def test_de_dentro_da_caixa_do_leitor_o_disco_removivel_existe_e_o_resto_do_run_some(
        curto: Path, disco: tuple[Path, Path]) -> None:
    exigir_caixa_do_bwrap()
    run, jogos = disco
    alvos = [str(jogos), str(jogos / "Jogo.iso"), str(run / "sistema" / "sock")]
    argv = censo.linha_do_leitor(_leitor(curto / "fonte"), [sys.executable, "-c", _EXISTE, *alvos],
                                 shutil.which("bwrap"))
    visto = _de_dentro(argv)
    assert visto[str(jogos)] and visto[str(jogos / "Jogo.iso")], visto
    assert visto[str(run / "sistema" / "sock")] is False, visto


def test_de_dentro_da_caixa_do_fixador_o_disco_removivel_existe_e_o_resto_do_run_some(
        curto: Path, disco: tuple[Path, Path]) -> None:
    exigir_caixa_do_bwrap()
    run, jogos = disco
    alvos = [str(jogos), str(run / "sistema" / "sock")]
    (curto / "casa").mkdir()
    argv = censo.linha_do_fixador(_fixador(curto / "fonte", ".config/x/y"),
                                  [sys.executable, "-c", _EXISTE, *alvos],
                                  shutil.which("bwrap"), curto / "casa")
    visto = _de_dentro(argv)
    assert visto[str(jogos)] is True and visto[str(run / "sistema" / "sock")] is False, visto


def test_o_disco_volta_so_de_leitura_e_depois_do_tmpfs(
        curto: Path, disco: tuple[Path, Path]) -> None:
    run, _ = disco
    for linha in (
        censo.linha_do_leitor(_leitor(curto / "fonte"), ["true"], "bwrap"),
        censo.linha_do_fixador(_fixador(curto / "fonte", ".config/x/y"), ["true"], "bwrap",
                               curto / "casa"),
    ):
        tmpfs = linha.index(str(run))
        removivel = str(run / "media")  # (noqa-acento)
        volta = next(i for i, a in enumerate(linha) if a == removivel)
        assert linha[volta - 1] == "--ro-bind" and linha[volta + 1] == removivel
        assert linha[tmpfs - 1] == "--tmpfs" and tmpfs < volta


def test_sem_o_media_nada_volta(curto: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(censo, "DISCOS_REMOVIVEIS_NA_CAIXA", (str(curto / "nao-existe"),))
    assert censo._discos_removiveis_na_caixa() == []
    elo = curto / "elo"
    elo.symlink_to(curto)
    monkeypatch.setattr(censo, "DISCOS_REMOVIVEIS_NA_CAIXA", (str(elo),))
    assert censo._discos_removiveis_na_caixa() == []


@pytest.fixture
def casa_com_xdg(curto: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = curto / "casa"
    ini = casa / ".cfg" / DOLPHIN
    ini.parent.mkdir(parents=True)
    ini.write_text("[General]\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa / ".cfg"))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    return casa


def test_o_xdg_fora_do_padrao_chega_dentro_da_caixa(curto: Path, casa_com_xdg: Path) -> None:
    exigir_caixa_do_bwrap()
    ini = casa_com_xdg / ".cfg" / DOLPHIN
    argv = [sys.executable, "-c", _EXISTE, str(ini), str(casa_com_xdg / ".cfg" / "outro")]
    (casa_com_xdg / ".cfg" / "outro").write_text("x", encoding="utf-8")
    com = _de_dentro(censo.linha_do_leitor(
        _leitor(curto / "fonte", f"$XDG_CONFIG_HOME/{DOLPHIN}"), argv, shutil.which("bwrap"),
        casa_com_xdg))
    assert com[str(ini)] is True and com[str(casa_com_xdg / ".cfg" / "outro")] is False, com
    literal = _de_dentro(censo.linha_do_leitor(
        _leitor(curto / "fonte", f".config/{DOLPHIN}"), argv, shutil.which("bwrap"),
        casa_com_xdg))
    assert literal[str(ini)] is False, literal


def test_sem_o_xdg_mudado_a_fonte_cai_na_pasta_padrao(
        curto: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    casa = curto / "casa"
    (casa / ".config" / "dolphin-emu").mkdir(parents=True)
    (casa / ".config" / DOLPHIN).write_text("x", encoding="utf-8")
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    linha = censo._a_casa_na_caixa(casa, (f"$XDG_CONFIG_HOME/{DOLPHIN}",), (), escrever=False)
    real = str(casa / ".config" / DOLPHIN)
    assert ["--ro-bind", real, real] == linha[linha.index(real) - 1:linha.index(real) + 2]


@pytest.mark.parametrize("variavel", ["fora", "ssh", "a-propria-casa"])
def test_o_xdg_que_nao_serve_nao_vira_pasta_da_caixa(
        curto: Path, monkeypatch: pytest.MonkeyPatch, variavel: str) -> None:
    casa = curto / "casa"
    (casa / ".ssh").mkdir(parents=True)
    (casa / ".ssh" / DOLPHIN.split("/")[0]).mkdir()
    (casa / ".ssh" / DOLPHIN).write_text("chave", encoding="utf-8")
    fora = curto / "fora"
    (fora / "dolphin-emu").mkdir(parents=True)
    (fora / DOLPHIN).write_text("x", encoding="utf-8")
    base = {"fora": fora, "ssh": casa / ".ssh", "a-propria-casa": casa}[variavel]
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(base))
    linha = censo._a_casa_na_caixa(casa, (f"$XDG_CONFIG_HOME/{DOLPHIN}",), (), escrever=False)
    assert str(casa / ".ssh" / DOLPHIN) not in linha and str(fora / DOLPHIN) not in linha, linha


def test_a_pasta_lida_sob_o_xdg_mudado_volta_como_a_do_programa(
        casa_com_xdg: Path) -> None:
    pasta = casa_com_xdg / ".cfg" / "dolphin-emu" / "GC"
    pasta.mkdir()
    assert censo._pasta_que_volta(str(pasta), casa_com_xdg,
                                  (f"$XDG_CONFIG_HOME/{DOLPHIN}",), escrever=False)
    outra = casa_com_xdg / ".cfg" / "outro-programa"
    outra.mkdir()
    assert not censo._pasta_que_volta(str(outra), casa_com_xdg,
                                      (f"$XDG_CONFIG_HOME/{DOLPHIN}",), escrever=False)


@pytest.mark.parametrize("fonte", [
    "$XDG_CONFIG_HOME/dolphin-emu/Dolphin.ini", "$XDG_DATA_HOME/lutris/pga.db",
    "$XDG_CONFIG_HOME/retroarch/playlists/*.lpl"])
def test_a_porta_aceita_o_prefixo_do_xdg(fonte: str) -> None:
    assert censo._fontes_do_leitor([fonte]) == (fonte,)
    assert censo.fonte_que_executa(fonte) is False


@pytest.mark.parametrize("fonte", [
    "$XDG_CONFIG_HOME/systemd/user/x.service", "$XDG_CONFIG_HOME/autostart/x.desktop",
    "$XDG_DATA_HOME/applications/x.desktop", "$XDG_CONFIG_HOME/../.ssh/id_ed25519",
    "$XDG_CONFIG_HOME/", "$HOME/.config/x", "$XDG_STATE_HOME/x/y", "$XDG_CONFIG_HOME",
    "$XDG_CONFIG_HOME/hefesto-dualsense4unix/perfil.json"])
def test_a_porta_recusa_o_xdg_que_executa_ou_que_nao_vale(fonte: str) -> None:
    with pytest.raises(ValueError):
        censo._fontes_do_leitor([fonte])


def test_a_assinatura_conta_a_fonte_do_xdg_mudado(
        curto: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    casa = curto / "casa"
    ini = casa / ".cfg" / DOLPHIN
    ini.parent.mkdir(parents=True)
    ini.write_text("a", encoding="utf-8")
    leitor = _leitor(curto / "fonte", f"$XDG_CONFIG_HOME/{DOLPHIN}")
    bloco = censo.LancadorDaModificacao(chave="e", rotulo="E", leitor=leitor)
    monkeypatch.setattr(censo, "lancadores_das_extensoes",
                        lambda lugares=None: (censo.LancadorDaExtensao(bloco),))
    antes = censo.assinatura_das_bibliotecas(casa, xdg_config=casa / ".cfg")
    ini.write_text("outro texto", encoding="utf-8")
    os.utime(ini, ns=(1, ini.stat().st_mtime_ns + 1_000_000_000))
    assert censo.assinatura_das_bibliotecas(casa, xdg_config=casa / ".cfg") != antes


def test_o_xdg_mudado_nao_traduz_para_fora_da_recusa_o_caminho_real(
        curto: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A recusa do que roda na sessão lê o caminho real, não só o traduzido: com o
    ``XDG_CONFIG_HOME`` em ``.local/share``, a pasta real ``.local/share/applications`` não volta
    à caixa, mesmo quando o traduzido (``.config/applications``) passaria."""
    casa = curto / "casa"
    real = casa / ".local" / "share" / "applications"
    real.mkdir(parents=True)
    (real / "x.desktop").write_text("[Desktop Entry]\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa / ".local" / "share"))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(censo, "_na_casa_de_um_lancador", lambda partes: True)
    assert not censo._alvo_que_volta(real / "x.desktop", casa)
    assert not censo._pasta_que_volta(str(real), casa, ("$XDG_CONFIG_HOME/applications/x",),
                                      escrever=True)
