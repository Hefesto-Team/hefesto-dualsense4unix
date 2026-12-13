from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli.cmd_mod import app
from hefesto_dualsense4unix.integrations import atalhos_dos_lancadores as atalhos
from hefesto_dualsense4unix.mods import porta
from hefesto_dualsense4unix.utils import xdg_paths
from tests.unit.apoio_as_modificacoes_rodam_fora_do_daemon import curto  # noqa: F401
from tests.unit.test_o_hefesto_mantem_o_atalho_no_menu_de_cada_jogo_da_extensao_de_lancador import (
    _atalho,
    _campos,
    _extensao,
    _ligar,
    _reler,
    casa,
)

_ = casa


@pytest.fixture
def diario(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    linhas: list[dict[str, Any]] = []

    class _Diario:
        def info(self, evento: str, **campos: Any) -> None:
            linhas.append({"evento": evento, **campos})

        def __getattr__(self, _nome: str) -> Any:
            return lambda *_a, **_k: None

    monkeypatch.setattr(atalhos, "logger", _Diario())
    monkeypatch.setattr(atalhos, "_MOTIVOS_DITOS", {})
    return linhas


def _roms(casa: Path) -> Path:
    pasta = casa / "Jogos" / "3DS"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _rom(pasta: Path, nome: str) -> Path:
    rom = pasta / nome
    rom.write_bytes(b"\x00" * 16)
    return rom


def _leitura(casa: Path, jogos: list[dict[str, Any]], pastas: list[Path]) -> None:
    (casa / "jogos.json").write_text(
        json.dumps({"jogos": jogos, "pastas": [str(p) for p in pastas]}), encoding="utf-8")


def _jogo(chave: str, rom: Path | str, abrir: list[str] | None = None) -> dict[str, Any]:
    return {"chave": chave, "nome": chave.title(), "caminho": str(rom),
            "abrir": abrir if abrir is not None else ["emu", str(rom)], "janela": f"emu.{chave}"}


def _sem_atalho(diario: list[dict[str, Any]]) -> dict[str, str]:
    return {d["chave"]: d["motivo"] for d in diario if d["evento"] == "atalho_do_jogo_sem_atalho"}


def test_a_rom_achada_na_pasta_da_leitura_ganha_o_atalho(casa: Path) -> None:
    pasta = _roms(casa)
    rom = _rom(pasta, "Zelda (US).3ds")
    _extensao(casa)
    _ligar()
    _leitura(casa, [_jogo("zelda", rom)], [pasta])
    _reler()
    campos = _campos(_atalho(casa, "zelda"))
    assert campos["Exec"] == f'{casa.parent / "bin" / "emu"} "{rom}"'
    assert campos["StartupWMClass"] == "emu.zelda"


@pytest.mark.parametrize("caso", ["fora", "link_para_fora", "outro_caminho", "na_caixa"])
def test_o_caminho_que_nao_e_a_rom_achada_fica_sem_atalho_e_o_diario_diz(
        casa: Path, diario: list[dict[str, Any]], caso: str) -> None:
    pasta = _roms(casa)
    (casa / "Downloads").mkdir()
    fora = _rom(casa / "Downloads", "x.3ds")
    if caso == "fora":
        jogo = _jogo("a", fora)
        esperado = "fora das pastas"
    elif caso == "link_para_fora":
        link = pasta / "link.3ds"
        link.symlink_to(fora)
        jogo = _jogo("a", link)
        esperado = "fora das pastas"
    elif caso == "outro_caminho":
        jogo = _jogo("a", _rom(pasta, "certa.3ds"), ["emu", str(fora)])
        esperado = "não é a ROM que o leitor achou"
    else:
        dados = xdg_paths.mods_dados_dir() / "emu"
        dados.mkdir(parents=True, exist_ok=True)
        jogo = _jogo("a", _rom(dados, "na-caixa.3ds"))
        pasta = xdg_paths.mods_dados_dir()
        esperado = "pasta que a caixa escreve"
    _extensao(casa)
    _ligar()
    _leitura(casa, [jogo], [pasta])
    _reler()
    assert not _atalho(casa, "a").exists()
    assert esperado in _sem_atalho(diario)["a"]


def test_a_quebra_de_linha_recusa_na_regua_e_no_leitor(casa: Path,
                                                       diario: list[dict[str, Any]]) -> None:
    pasta = _roms(casa)
    torto = f"{pasta}/a\nb.3ds"
    assert porta.motivo_da_rom(torto, [str(pasta)]) is not None
    assert not porta.termos_do_abrir([torto], torto, [str(pasta)])
    _extensao(casa)
    _ligar()
    _leitura(casa, [_jogo("a", torto)], [pasta])
    _reler()
    assert not _atalho(casa, "a").exists()
    assert _sem_atalho(diario)["a"] == "o leitor não entrega o abrir do jogo"


def test_a_regua_recusa_o_arquivo_de_verdade_com_quebra_de_linha_a_pasta_e_o_relativo(
        casa: Path) -> None:
    pasta = _roms(casa)
    torto = _rom(pasta, "a\nb.3ds")
    assert "quebra de linha" in (porta.motivo_da_rom(str(torto), [str(pasta)]) or "")
    assert not porta.termos_do_abrir([str(torto)], str(torto), [str(pasta)])
    uma_pasta = pasta / "uma-pasta.3ds"
    uma_pasta.mkdir()
    assert "não leva a um arquivo" in (porta.motivo_da_rom(str(uma_pasta), [str(pasta)]) or "")
    _rom(pasta, "certa.3ds")
    assert porta.motivo_da_rom("Jogos/3DS/certa.3ds", [str(pasta)]) is not None
    assert porta.motivo_da_rom(str(pasta / "certa.3ds"), [str(pasta)]) is None


def test_o_lancador_abrir_segue_recusando_todo_caminho(casa: Path) -> None:
    rom = _rom(_roms(casa), "z.3ds")
    assert not porta.termos_do_abrir([str(rom)])
    assert porta.termos_do_abrir(["zelda_1.0"])
    assert porta.termos_do_abrir([str(rom)], str(rom), [str(rom.parent)])


def test_a_fonte_do_manifesto_vale_como_pasta_da_rom(casa: Path) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    leitor = censo.LeitorPorProcesso("emu", "Emu", ("python3", "leitor.py"), casa,
                                     fontes=(".config/emu/roms", ".local/share/emu/*.db"))
    bloco = censo.LancadorDaModificacao("emu", "Emu", comandos=("emu",), leitor=leitor)
    pastas = atalhos.pastas_da_rom(bloco)
    assert str(casa / ".config/emu/roms") in pastas
    assert str(casa / ".local/share/emu") in pastas


def test_o_validar_diz_quantos_jogos_nao_ganhariam_atalho_e_por_que(casa: Path) -> None:
    pasta = _roms(casa)
    fora = _rom(casa, "fora.3ds")
    _leitura(casa, [_jogo("boa", _rom(pasta, "boa.3ds")), _jogo("fora", fora)], [pasta])
    _extensao(casa)
    fonte = casa.parent / "fonte-emu"
    resultado = CliRunner().invoke(app, ["validar", str(fonte), "--ler-os-jogos"])
    assert resultado.exit_code == 0, resultado.output
    assert "1 de 2 jogos instalados da leitura não ganhariam o atalho" in resultado.output
    assert "Fora: a ROM está fora das pastas da leitura e das fontes." in resultado.output
    assert os.path.isdir(fonte)


def test_o_diario_diz_o_motivo_uma_vez_por_jogo_e_motivo(diario: list[dict[str, Any]]) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    bloco = censo.LancadorDaModificacao("emu", "Emu", comandos=("emu",))
    sem_abrir = censo.JogoDoLancador("a", "A", instalado=True)
    outro = censo.JogoDoLancador("a", "A", instalado=True, abrir=("outro",))
    for jogo in (sem_abrir, sem_abrir, outro, outro, sem_abrir):
        assert atalhos.texto_do_atalho(bloco, jogo) is None
    assert [d["motivo"] for d in diario if d["evento"] == "atalho_do_jogo_sem_atalho"] == [
        "o leitor não entrega o abrir do jogo", "o comando 'outro' não está em lancador.comandos"]


def _bloco_com(leitor_fontes: tuple[str, ...] = (), escritas: tuple[str, ...] = (),
               casa: Path | None = None) -> Any:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    pasta = casa or Path("/x")
    leitor = censo.LeitorPorProcesso("emu", "Emu", ("python3", "leitor.py"), pasta,
                                     fontes=leitor_fontes)
    fixador = (censo.FixadorPorProcesso("emu", "Emu", ("python3", "fixa.py"), pasta, escritas)
               if escritas else None)
    return censo.LancadorDaModificacao("emu", "Emu", comandos=("emu",), leitor=leitor,
                                       fixador=fixador, atalhos_dos_jogos=True)


def _ultima_leitura(monkeypatch: pytest.MonkeyPatch, pastas: list[str]) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    monkeypatch.setitem(censo._PASTAS_DA_ULTIMA_LEITURA, "emu", tuple(pastas))


def _rom_do_jogo(rom: Path | str) -> Any:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    return censo.JogoDoLancador("a", "A", instalado=True, caminho=Path(rom),
                                abrir=("emu", str(rom)))


@pytest.mark.parametrize("ampla", ["raiz", "casa", "acima_da_casa", "config"])
def test_a_pasta_ampla_demais_da_leitura_nao_e_cerca_da_rom(
        casa: Path, monkeypatch: pytest.MonkeyPatch, ampla: str) -> None:
    (casa / "Downloads").mkdir()
    rom = _rom(casa / "Downloads", "qualquer.3ds")
    if ampla == "config":
        (casa / ".config/qualquer").mkdir(parents=True)
        rom = _rom(casa / ".config/qualquer", "qualquer.3ds")
    pasta = {"raiz": "/", "casa": str(casa), "acima_da_casa": str(casa.parent),
             "config": str(casa / ".config")}[ampla]
    _ultima_leitura(monkeypatch, [pasta])
    comando, motivo = atalhos._o_exec_ou_o_motivo(_bloco_com(), _rom_do_jogo(rom), casa)
    assert comando is None
    assert "fora das pastas" in motivo


@pytest.mark.parametrize("pasta", ["/", "/usr", "/usr/share", "/etc", "/tmp", "/mnt",
                                   "/media/pessoa", "/run/media/pessoa", "/proc/self",
                                   "/sys/class", "/nao-existe/x"])
def test_a_cerca_recusa_a_raiz_o_sistema_e_o_que_esta_acima_dos_discos(
        casa: Path, pasta: str) -> None:
    assert porta.pasta_ampla_demais(pasta, casa)


def test_a_cerca_aceita_a_pasta_de_jogos_e_a_pasta_do_emulador(casa: Path) -> None:
    for boa in (casa / "Jogos", casa / "Jogos/3DS", casa / ".config/emu/roms",
                casa / ".local/share/emu", casa.parent / "outro-disco/Jogos"):
        boa.mkdir(parents=True, exist_ok=True)
        assert not porta.pasta_ampla_demais(str(boa), casa), boa
    for ruim in (casa / ".local/share/applications", casa / ".config/autostart",
                 casa / ".local", casa / ".config/emu/site-packages"):
        assert porta.pasta_ampla_demais(str(ruim), casa), ruim


@pytest.mark.parametrize("de_quem", ["desta", "de_outra_ligada", "fonte_do_leitor"])
def test_a_rom_na_pasta_que_um_processo_de_extensao_escreve_fica_sem_atalho(
        casa: Path, monkeypatch: pytest.MonkeyPatch, de_quem: str) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    pasta = casa / ".config/emu"
    pasta.mkdir(parents=True)
    rom = _rom(pasta, "feita-pelo-fixador.3ds")
    if de_quem == "desta":
        bloco = _bloco_com(escritas=(".config/emu",), casa=casa)
        _ultima_leitura(monkeypatch, [str(pasta)])
    elif de_quem == "de_outra_ligada":
        bloco = _bloco_com(casa=casa)
        outra = censo.LancadorDaModificacao(
            "outra", "Outra", comandos=("outra",),
            fixador=censo.FixadorPorProcesso("outra", "Outra", ("x",), casa, (".config/emu/*",)))
        monkeypatch.setattr(censo, "lancadores_das_extensoes",
                            lambda *_a, **_k: (censo.LancadorDaExtensao(outra),))
        _ultima_leitura(monkeypatch, [str(pasta)])
    else:
        bloco = _bloco_com(leitor_fontes=(".config/emu",), escritas=(".config/emu/*.3ds",),
                           casa=casa)
        _ultima_leitura(monkeypatch, [])
    comando, motivo = atalhos._o_exec_ou_o_motivo(bloco, _rom_do_jogo(rom), casa)
    assert comando is None
    assert "escreve" in motivo


def test_o_exec_leva_o_realpath_da_rom(casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pasta = _roms(casa)
    rom = _rom(pasta, "zelda.3ds")
    link = pasta / "atalho-da-zelda.3ds"
    link.symlink_to(rom)
    _ultima_leitura(monkeypatch, [str(pasta)])
    comando, motivo = atalhos._o_exec_ou_o_motivo(_bloco_com(), _rom_do_jogo(link), casa)
    assert motivo == ""
    assert comando is not None and comando.endswith(f" {os.path.realpath(rom)}")
    assert "atalho-da-zelda" not in comando


def test_o_caminho_que_passa_pela_pasta_da_caixa_fica_sem_atalho(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pasta = _roms(casa)
    rom = _rom(pasta, "zelda.3ds")
    dados = xdg_paths.mods_dados_dir() / "emu"
    dados.mkdir(parents=True, exist_ok=True)
    link = dados / "zelda.3ds"
    link.symlink_to(rom)
    _ultima_leitura(monkeypatch, [str(pasta)])
    assert porta.motivo_da_rom(str(link), [str(pasta)]) == (
        "a ROM está numa pasta que a caixa escreve")
    comando, motivo = atalhos._o_exec_ou_o_motivo(_bloco_com(), _rom_do_jogo(link), casa)
    assert comando is None and "caixa escreve" in motivo
    assert "«..»" in (porta.motivo_da_rom(f"{pasta}/../3DS/zelda.3ds", [str(pasta)]) or "")


def test_o_validar_so_le_os_jogos_com_o_pedido_e_sempre_na_caixa(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    chamadas: list[tuple[Any, Any]] = []
    real = censo.ler_por_processo

    def _espiao(leitor: Any, **k: Any) -> Any:
        chamadas.append((leitor, k.get("bwrap", "padrão")))
        return real(replace(leitor, sem_caixa=True), bwrap=False)

    monkeypatch.setattr(censo, "ler_por_processo", _espiao)
    _leitura(casa, [_jogo("boa", _rom(_roms(casa), "boa.3ds"))], [_roms(casa)])
    _extensao(casa)
    fonte = casa.parent / "fonte-emu"
    sem_pedido = CliRunner().invoke(app, ["validar", str(fonte)])
    assert sem_pedido.exit_code == 0, sem_pedido.output
    assert chamadas == []
    assert "--ler-os-jogos" in sem_pedido.output
    com_pedido = CliRunner().invoke(app, ["validar", str(fonte), "--ler-os-jogos"])
    assert com_pedido.exit_code == 0, com_pedido.output
    assert len(chamadas) == 1
    leitor, bwrap = chamadas[0]
    assert bwrap is True and leitor.sem_caixa is False
    assert "Os 1 jogos instalados da leitura ganham o atalho" in com_pedido.output


def test_o_validar_e_o_diario_limpam_o_texto_que_vem_da_extensao(
        casa: Path, diario: list[dict[str, Any]]) -> None:
    pasta = _roms(casa)
    fora = _rom(casa, "fora.3ds")
    torto = {**_jogo("fora", fora), "nome": "Jogo\x1b]0;dono\x07\x1b[31m‮X"}
    _leitura(casa, [torto], [pasta])
    _extensao(casa)
    fonte = casa.parent / "fonte-emu"
    resultado = CliRunner().invoke(app, ["validar", str(fonte), "--ler-os-jogos"])
    assert resultado.exit_code == 0, resultado.output
    assert "Jogo\ufffd]0;dono\ufffd\ufffd[31m\ufffdX: a ROM está fora" in resultado.output
    assert all(c.isprintable() or c == "\n" for c in resultado.output)
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    bloco = censo.LancadorDaModificacao("emu", "Emu", comandos=("emu",))
    jogo = censo.JogoDoLancador("a", "A", instalado=True, abrir=("outro\x1b[2J" + "x" * 4000,))
    assert atalhos.texto_do_atalho(bloco, jogo) is None
    motivo = _sem_atalho(diario)["a"]
    assert all(c.isprintable() for c in motivo)
    assert len(motivo) <= atalhos.TAMANHO_DO_MOTIVO


def test_os_motivos_ditos_se_limpam_a_cada_releitura(casa: Path,
                                                    diario: list[dict[str, Any]]) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    bloco = censo.LancadorDaModificacao("emu", "Emu", comandos=("emu",), atalhos_dos_jogos=True)

    def _leitura_com(prefixo: str) -> Any:
        jogos = [censo.JogoDoLancador(f"{prefixo}{i}", "A", instalado=True, abrir=("outro",))
                 for i in range(50)]
        return censo.BibliotecaDoLancador("Emu", censo.LIDO, None, jogos, [])

    for rodada in range(5):
        atalhos.manter(bloco, _leitura_com(f"r{rodada}-"), lar=casa)
    assert sum(len(x) for x in atalhos._MOTIVOS_DITOS.values()) == 50
    antes = len(diario)
    atalhos.manter(bloco, _leitura_com("r4-"), lar=casa)
    assert len(diario) == antes
