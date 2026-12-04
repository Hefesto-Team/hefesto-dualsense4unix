"""O pino do Proton e as opções por jogo, no guarda, só escrevem o que mudou.

O ``hefesto-steam-input-guard.service`` acorda a cada escrita da Steam e rodava o ``--manter`` do
pino e o ``--aplicar`` das opções dizendo tudo: o conselho a quem roda à mão sob a linha do
adiamento, o ``em_dia``/``em_cache`` da atualização, a contagem zero dos lançadores, o ``noop`` e o
``nada_a_fazer``. Quando a saída é o diário do systemd (o ``JOURNAL_STREAM`` casa com o ``stdout``
ou o ``stderr``), os dois dizem só o que fizeram, adiaram ou falharam; num terminal, o relatório
sai inteiro. A pergunta «a saída é o diário?» tem um dono só, ``utils/saida_do_diario.py``, que o
sentinela do wrapper também usa.

TUDO É DE MENTIRA: cada rodada é um processo próprio com ``HOME`` e XDG num lar em ``tmp_path``, a
Steam e o jogo dublês (a pergunta da Steam lê o ``/proc`` de verdade e veria a do computador), o
stdout um arquivo e o ``JOURNAL_STREAM`` o dele: a detecção roda com os descritores reais. Nada de
rede (``--offline``).

A MORDIDA: com o ``escreve_no_diario`` devolvendo sempre False, ou o conselho, o ``em_cache``, a
contagem zero, o ``noop`` ou o ``nada_a_fazer`` de volta ao modo do diário, a rodada do guarda passa
de uma linha e a régua reprova.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SRC = RAIZ / "src"
PINO = "GE-Proton11-7-x86_64"
_TAB = "\t"
APPID = "9949958"

PILOTO = """
import importlib, sys
nome, steam, jogo = sys.argv[1:4]
mod = importlib.import_module(f"hefesto_dualsense4unix.integrations.{nome}")
mod.steam_running = lambda: steam == "1"
mod.steam_game_running = lambda: jogo == "1"
if hasattr(mod, "_jogo_aberto"):
    mod._jogo_aberto = lambda: jogo == "1"
sys.exit(mod.main(sys.argv[4:]))
"""


class Mesa:
    """Um lar de mentira com a Steam nativa, o pino instalado, um jogo já travado e o cache."""

    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz
        self.casa = raiz / "lar"
        self.steam = self.casa / ".steam" / "steam"
        self.cache = raiz / "cache"
        src = raiz / "t" / PINO
        src.mkdir(parents=True)
        (src / "proton").write_text("#!/usr/bin/env python3\n", encoding="utf-8")
        (src / "version").write_text(f"1 {PINO}\n", encoding="utf-8")
        tarball = raiz / f"{PINO}.tar.gz"
        with tarfile.open(tarball, "w:gz") as tar:
            tar.add(src, arcname=PINO)
        self.conf = raiz / "proton-pin.conf"
        self.conf.write_text(
            f"name={PINO}\nurl=https://exemplo.invalido/{PINO}.tar.gz\n"
            f"sha256={hashlib.sha256(tarball.read_bytes()).hexdigest()}\n",
            encoding="utf-8",
        )
        self.cache.mkdir()
        shutil.copy(tarball, self.cache / tarball.name)
        (self.steam / "config").mkdir(parents=True)
        (self.steam / "steamapps" / "compatdata" / APPID).mkdir(parents=True)
        (self.steam / "steam.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        (self.steam / "steamapps" / f"appmanifest_{APPID}.acf").write_text(
            f'"AppState"\n{{\n\t"appid"\t\t"{APPID}"\n\t"name"\t\t"Um Jogo"\n}}\n',
            encoding="utf-8",
        )
        pino = self.steam / "compatibilitytools.d" / PINO
        pino.mkdir(parents=True)
        (pino / "proton").write_text("#!/usr/bin/env python3\n", encoding="utf-8")
        (pino / "version").write_text(f"1 {PINO}\n", encoding="utf-8")
        (self.steam / "config" / "config.vdf").write_text(self._config_vdf(), encoding="utf-8")
        (self.casa / ".config" / "hefesto-dualsense4unix").mkdir(parents=True)

    @staticmethod
    def _config_vdf(do_jogo: str = PINO) -> str:
        def bloco(appid: str, nome: str = PINO) -> str:
            return (
                f'{_TAB * 5}"{appid}"\n{_TAB * 5}{{\n'
                f'{_TAB * 6}"name"{_TAB * 2}"{nome}"\n'
                f'{_TAB * 6}"config"{_TAB * 2}""\n'
                f'{_TAB * 6}"priority"{_TAB * 2}"250"\n{_TAB * 5}}}\n'
            )

        return (
            '"InstallConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n'
            f'\t\t\t{{\n{_TAB * 4}"CompatToolMapping"\n{_TAB * 4}{{\n'
            f'{bloco("0")}{bloco(APPID, do_jogo)}'
            f"{_TAB * 4}}}\n\t\t\t}}\n\t\t}}\n\t}}\n}}\n"
        )

    def destravar_o_jogo(self) -> None:
        (self.steam / "config" / "config.vdf").write_text(
            self._config_vdf("proton_9"), encoding="utf-8")

    def rodar(
        self, modulo: str, *args: str, diario: bool, steam: bool = False, jogo: bool = False,
    ) -> tuple[int, list[str]]:
        """Roda o passo num processo próprio; devolve o rc e as linhas do pino/das opções."""
        assert self.casa.resolve() != Path(os.path.expanduser("~")).resolve()
        saida = self.raiz / "saida.txt"
        with saida.open("w", encoding="utf-8") as arquivo:
            extra = {}
            if diario:
                marca = os.fstat(arquivo.fileno())
                extra["JOURNAL_STREAM"] = f"{marca.st_dev}:{marca.st_ino}"
            proc = subprocess.run(
                [sys.executable, "-W", "ignore", "-c", PILOTO, modulo,
                 "1" if steam else "0", "1" if jogo else "0", *args],
                env={
                    "HOME": str(self.casa),
                    "XDG_CONFIG_HOME": str(self.casa / ".config"),
                    "XDG_CACHE_HOME": str(self.casa / ".cache"),
                    "XDG_STATE_HOME": str(self.casa / ".local" / "state"),
                    "XDG_RUNTIME_DIR": str(self.raiz / "run"),
                    "PATH": "/usr/bin:/bin",
                    "LC_ALL": "C.UTF-8",
                    "PYTHONPATH": str(SRC),
                    **extra,
                },
                stdout=arquivo, stderr=subprocess.STDOUT, check=False, timeout=120,
            )
        linhas = [
            linha for linha in saida.read_text(encoding="utf-8").splitlines()
            if linha.startswith(("[proton-pin]", "[opcoes-por-jogo]"))
        ]
        return proc.returncode, linhas

    def manter(self, **kw: bool) -> tuple[int, list[str]]:
        return self.rodar(
            "proton_pin", "--manter", "--offline", "--conf", str(self.conf),
            "--cache-dir", str(self.cache), "--state", str(self.raiz / "estado.json"), **kw)

    def aplicar(self, **kw: bool) -> tuple[int, list[str]]:
        return self.rodar("opcoes_por_jogo", "--aplicar", **kw)


@pytest.fixture()
def mesa(tmp_path: Path) -> Mesa:
    return Mesa(tmp_path)


def test_o_manter_do_guarda_com_tudo_travado_nao_escreve_nada(mesa: Mesa) -> None:
    primeira = mesa.manter(diario=True)
    segunda = mesa.manter(diario=True)
    assert primeira == (0, []), primeira
    assert segunda == (0, []), segunda


def test_o_manter_do_guarda_com_a_steam_aberta_diz_so_o_adiamento(mesa: Mesa) -> None:
    rc, linhas = mesa.manter(diario=True, steam=True)
    assert rc == 3, linhas
    assert len(linhas) == 1, linhas
    assert "manter: recusado (steam_aberta)" in linhas[0], linhas
    assert "feche a Steam" not in "\n".join(linhas)


def test_o_manter_do_guarda_diz_o_que_travou(mesa: Mesa) -> None:
    """O jogo tirado do Proton escolhido na Steam ganha a linha com a saída.

    O-JOGO-QUE-NAO-ABRE-NO-GE-NOVO-TEM-SAIDA-01: a segunda linha é o jogo e o `--fora-do-pino`."""
    mesa.destravar_o_jogo()
    rc, linhas = mesa.manter(diario=True)
    assert rc == 0, linhas
    assert len(linhas) == 2 and "manter: locked" in linhas[0], linhas
    assert "estava no proton_9" in linhas[1] and "--fora-do-pino" in linhas[1], linhas
    assert mesa.manter(diario=True) == (0, [])


def test_o_manter_no_terminal_segue_dizendo_tudo(mesa: Mesa) -> None:
    rc, linhas = mesa.manter(diario=False)
    texto = "\n".join(linhas)
    assert rc == 0, texto
    assert "manter: atualizar: sem_candidata" in texto, texto
    assert "manter: noop (ja_travado)" in texto, texto
    rc, linhas = mesa.manter(diario=False, steam=True)
    texto = "\n".join(linhas)
    assert rc == 3 and "feche a Steam (e o jogo) e rode de novo" in texto, texto


def test_o_aplicar_do_guarda_com_a_tabela_vazia_nao_escreve_nada(mesa: Mesa) -> None:
    assert mesa.aplicar(diario=True) == (0, [])


def test_o_aplicar_do_guarda_com_a_steam_aberta_diz_so_o_adiamento(mesa: Mesa) -> None:
    tabela = mesa.casa / ".config" / "hefesto-dualsense4unix" / "opcoes_por_jogo.txt"
    tabela.write_text(f"{APPID}\t-novideo %command%\n", encoding="utf-8")
    rc, linhas = mesa.aplicar(diario=True, steam=True)
    assert rc == 3, linhas
    assert linhas == ["[opcoes-por-jogo] resultado=adiado_steam_aberta"], linhas


def test_o_aplicar_no_terminal_segue_dizendo_tudo(mesa: Mesa) -> None:
    rc, linhas = mesa.aplicar(diario=False)
    assert rc == 0 and linhas == ["[opcoes-por-jogo] resultado=nada_a_fazer"], linhas


def test_a_pergunta_do_diario_tem_um_dono_so() -> None:
    from hefesto_dualsense4unix.integrations import opcoes_por_jogo, proton_pin
    from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sentinela
    from hefesto_dualsense4unix.utils import saida_do_diario

    dono = saida_do_diario.escreve_no_diario
    for modulo in (proton_pin, opcoes_por_jogo, sentinela):
        assert vars(modulo)["escreve_no_diario"] is dono, modulo.__name__
    assert not hasattr(sentinela, "_escreve_no_diario")
    for modulo in (proton_pin, opcoes_por_jogo, sentinela):
        fonte = Path(str(modulo.__file__)).read_text(encoding="utf-8")
        assert "JOURNAL_STREAM" not in fonte.replace("``JOURNAL_STREAM``", ""), modulo.__name__


def test_a_pergunta_do_diario_casa_com_o_arquivo_de_saida(tmp_path: Path) -> None:
    codigo = "import sys; from hefesto_dualsense4unix.utils.saida_do_diario import " \
             "escreve_no_diario as e; sys.exit(0 if e() else 1)"
    saida = tmp_path / "s.txt"
    with saida.open("w", encoding="utf-8") as arquivo:
        marca = os.fstat(arquivo.fileno())
        casado = {"JOURNAL_STREAM": f"{marca.st_dev}:{marca.st_ino}"}
        base = {"PYTHONPATH": str(SRC), "PATH": "/usr/bin:/bin"}

        def rodar(extra: dict[str, str]) -> int:
            return subprocess.run([sys.executable, "-c", codigo], env={**base, **extra},
                                  stdout=arquivo, check=False, timeout=60).returncode

        assert rodar(casado) == 0
        assert rodar({}) == 1
        assert rodar({"JOURNAL_STREAM": "1:2"}) == 1


@pytest.mark.parametrize("estado", ["em_dia", "em_cache", "sem_candidata"])
def test_a_atualizacao_que_nao_mudou_nada_cala_no_diario_e_fala_no_terminal(
    estado: str, capsys: pytest.CaptureFixture[str]
) -> None:
    from hefesto_dualsense4unix.integrations import proton_pin as pp

    pp._dizer_a_atualizacao("manter", pp.Atualizacao(estado, "GE-Proton11-7"), quieto=True)
    assert capsys.readouterr().out == ""
    pp._dizer_a_atualizacao("manter", pp.Atualizacao(estado, "GE-Proton11-7"))
    assert f"manter: atualizar: {estado}" in capsys.readouterr().out


@pytest.mark.parametrize(
    "estado", ["baixada", "instalada", "falhou", "checksum", "reprovou", "espera_o_jogo",
               "espera_a_steam", "em_quarentena", "nao_consultado", "segurada"])
def test_a_atualizacao_que_fez_adiou_ou_falhou_fala_mesmo_no_diario(
    estado: str, capsys: pytest.CaptureFixture[str]
) -> None:
    from hefesto_dualsense4unix.integrations import proton_pin as pp

    pp._dizer_a_atualizacao("manter", pp.Atualizacao(estado, "GE-Proton11-7"), quieto=True)
    assert f"manter: atualizar: {estado}" in capsys.readouterr().out


def test_a_contagem_zero_dos_lancadores_cala_no_diario_e_a_que_apontou_fala(
    mesa: Mesa, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import argparse

    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
    from hefesto_dualsense4unix.integrations import proton_pin as pp

    monkeypatch.setenv("HOME", str(mesa.casa))
    monkeypatch.setattr(pp, "quem_usa_o_proton", lambda *_a, **_k: ("Steam", "itch"))
    monkeypatch.setattr(
        pp, "apontar_os_lancadores_para_o_pino", lambda **_k: censo.FixadoNoLancador(reescritas=0))
    args = argparse.Namespace(compat_dir=mesa.steam / "compatibilitytools.d",
                              cache_dir=mesa.cache, offline=True)
    conf = pp._load_conf(mesa.conf)
    pp._manter_os_lancadores(conf, args, "manter", quieto=True)
    assert capsys.readouterr().out == ""
    pp._manter_os_lancadores(conf, args, "manter")
    assert "itch: 0 escolha(s) apontada(s)" in capsys.readouterr().out
    monkeypatch.setattr(
        pp, "apontar_os_lancadores_para_o_pino", lambda **_k: censo.FixadoNoLancador(reescritas=2))
    pp._manter_os_lancadores(conf, args, "manter", quieto=True)
    assert "itch: 2 escolha(s) apontada(s)" in capsys.readouterr().out


def test_o_manter_do_diario_com_um_lancador_de_fora_segue_sem_uma_linha(
    mesa: Mesa, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
    from hefesto_dualsense4unix.integrations import proton_pin as pp

    for nome, valor in (("HOME", mesa.casa), ("XDG_CONFIG_HOME", mesa.casa / ".config"),
                        ("XDG_CACHE_HOME", mesa.casa / ".cache"),
                        ("XDG_STATE_HOME", mesa.casa / ".local" / "state")):
        monkeypatch.setenv(nome, str(valor))
    monkeypatch.setattr(pp, "steam_running", lambda: False)
    monkeypatch.setattr(pp, "steam_game_running", lambda: False)
    monkeypatch.setattr(pp, "_jogo_aberto", lambda: False)
    monkeypatch.setattr(pp, "quem_usa_o_proton", lambda *_a, **_k: ("Steam", "itch"))
    monkeypatch.setattr(
        pp, "apontar_os_lancadores_para_o_pino", lambda **_k: censo.FixadoNoLancador(reescritas=0))
    monkeypatch.setattr(pp, "escreve_no_diario", lambda: True)
    argv = ["--manter", "--offline", "--conf", str(mesa.conf), "--cache-dir", str(mesa.cache),
            "--state", str(mesa.raiz / "estado.json")]

    assert pp.main(argv) == 0
    assert capsys.readouterr().out == ""
    monkeypatch.setattr(pp, "escreve_no_diario", lambda: False)
    assert pp.main(argv) == 0
    assert "itch: 0 escolha(s) apontada(s)" in capsys.readouterr().out


def test_o_aplicar_do_guarda_diz_o_que_aplicou_e_depois_cala(mesa: Mesa) -> None:
    conta = "1000"
    (mesa.steam / "config" / "loginusers.vdf").write_text(
        f'"users"\n{{\n\t"{76561197960265728 + int(conta)}"\n\t{{\n'
        '\t\t"MostRecent"\t\t"1"\n\t\t"Timestamp"\t\t"1"\n\t}\n}\n', encoding="utf-8")
    localconfig = mesa.steam / "userdata" / conta / "config" / "localconfig.vdf"
    localconfig.parent.mkdir(parents=True)
    localconfig.write_text(
        '"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n'
        f'\t\t\t{{\n{_TAB * 4}"apps"\n{_TAB * 4}{{\n{_TAB * 5}"{APPID}"\n{_TAB * 5}{{\n'
        f'{_TAB * 6}"playtime"{_TAB * 2}"42"\n{_TAB * 5}}}\n{_TAB * 4}}}\n'
        "\t\t\t}\n\t\t}\n\t}\n}\n", encoding="utf-8")
    tabela = mesa.casa / ".config" / "hefesto-dualsense4unix" / "opcoes_por_jogo.txt"
    tabela.write_text(f"{APPID}\tPROTON_LOG=1 %command%\n", encoding="utf-8")

    rc, linhas = mesa.aplicar(diario=True)
    assert rc == 0, linhas
    assert f"[opcoes-por-jogo] {APPID}: aplicado" in linhas, linhas
    assert any(linha.startswith("[opcoes-por-jogo] resultado=") for linha in linhas), linhas
    assert "PROTON_LOG=1" in localconfig.read_text(encoding="utf-8")
    assert mesa.aplicar(diario=True) == (0, [])
    rc, linhas = mesa.aplicar(diario=False)
    assert (rc, linhas) == (0, ["[opcoes-por-jogo] resultado=nada_a_fazer"]), linhas
