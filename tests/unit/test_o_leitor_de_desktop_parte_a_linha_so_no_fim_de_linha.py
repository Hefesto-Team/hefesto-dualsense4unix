"""O leitor de ``.desktop`` parte a linha só no fim de linha.

Sprint O-LEITOR-DE-DESKTOP-PARTE-A-LINHA-SO-NO-FIM-DE-LINHA-01.

A especificação do ``.desktop`` só conhece o LF como fim de linha. ``str.splitlines`` parte também
em VT, FF, FS, GS, RS, NEL, U+2028 e U+2029: o título de um jogo com um deles abria uma linha nova
no atalho, e as leituras de ``jogos_locais`` discordavam do ``configparser``.
"""
from __future__ import annotations

import configparser
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import jogos_locais as jl

SEPARADORES = ["\u2028", "\u2029", "\x85", "\x0c", "\x0b", "\x1c", "\x1d", "\x1e"]
ids = [f"U+{ord(s):04X}" for s in SEPARADORES]


def _desktop(nome: str, *resto: str) -> str:
    return "\n".join(["[Desktop Entry]", f"Name={nome}", *resto]) + "\n"


@pytest.mark.parametrize("sep", SEPARADORES, ids=ids)
def test_a_categoria_escondida_no_nome_nao_faz_do_jogo_um_lancador(sep: str) -> None:
    texto = _desktop(f"Jogo{sep}Categories=Game;Emulator;", "Categories=Game;")
    assert jl.e_lancador_de_jogos(texto) is False
    assert jl._categorias(texto) == frozenset({"Game"})
    assert jl._nome_do_desktop(texto) == f"Jogo{sep}Categories=Game;Emulator;"


@pytest.mark.parametrize("sep", SEPARADORES, ids=ids)
def test_a_categoria_de_verdade_depois_do_nome_com_separador_vale(sep: str) -> None:
    texto = _desktop(f"Emu{sep}Categories=Game;", "Categories=Game;Emulator;")
    assert jl.e_lancador_de_jogos(texto) is True


@pytest.mark.parametrize("sep", SEPARADORES, ids=ids)
def test_o_nodisplay_escondido_no_nome_nao_esconde_o_atalho(sep: str) -> None:
    texto = _desktop(f"Emu{sep}NoDisplay=true", "Categories=Game;Emulator;")
    assert jl._campo_do_desktop(texto, "NoDisplay") == ""
    assert jl.e_lancador_de_jogos(texto) is True


@pytest.mark.parametrize("sep", SEPARADORES, ids=ids)
def test_o_appid_escondido_no_nome_nao_vira_appid(sep: str, tmp_path: Path) -> None:
    (tmp_path / "um.desktop").write_text(
        _desktop(f"Jogo{sep}X-SteamAppId=123", "Exec=/usr/bin/jogo"), encoding="utf-8")
    assert jl.jogos_dos_atalhos_desktop([tmp_path]) == []


@pytest.mark.parametrize("sep", SEPARADORES, ids=ids)
def test_o_appid_de_verdade_depois_do_nome_com_separador_vale(sep: str, tmp_path: Path) -> None:
    (tmp_path / "um.desktop").write_text(
        _desktop(f"Jogo{sep}X-SteamAppId=999", "Exec=/usr/bin/jogo", "X-SteamAppId=123"),
        encoding="utf-8")
    achados = jl.jogos_dos_atalhos_desktop([tmp_path])
    assert [(j.appid, j.nome) for j in achados] == [("123", f"Jogo{sep}X-SteamAppId=999")]


@pytest.mark.parametrize("sep", SEPARADORES, ids=ids)
def test_o_atalho_com_nodisplay_so_no_nome_segue_listado(sep: str, tmp_path: Path) -> None:
    (tmp_path / "um.desktop").write_text(
        _desktop(f"Jogo{sep}NoDisplay=true", "Exec=steam steam://rungameid/55"), encoding="utf-8")
    assert [j.appid for j in jl.jogos_dos_atalhos_desktop([tmp_path])] == ["55"]


def test_o_nodisplay_de_verdade_continua_escondendo_o_atalho(tmp_path: Path) -> None:
    (tmp_path / "um.desktop").write_text(
        _desktop("Jogo", "Exec=steam steam://rungameid/55", "NoDisplay=true"), encoding="utf-8")
    assert jl.jogos_dos_atalhos_desktop([tmp_path]) == []


def test_o_fim_de_linha_do_windows_nao_deixa_resto_no_valor() -> None:
    texto = "[Desktop Entry]\r\nName=Jogo\r\nCategories=Game;Emulator;\r\nNoDisplay=false\r\n"
    assert jl._nome_do_desktop(texto) == "Jogo"
    assert jl._campo_do_desktop(texto, "Categories") == "Game;Emulator;"
    assert jl.e_lancador_de_jogos(texto) is True


@pytest.mark.parametrize("sep", SEPARADORES, ids=ids)
def test_as_leituras_concordam_com_o_configparser_sobre_o_mesmo_atalho(sep: str) -> None:
    texto = _desktop(f"Jogo{sep}Categories=Game;Emulator;", "Categories=Game;")
    cfg = configparser.ConfigParser(strict=False, interpolation=None)
    cfg.read_string(texto)
    brutas = cfg["Desktop Entry"]["Categories"].split(";")
    do_configparser = {c.strip() for c in brutas if c.strip()}
    assert jl._categorias(texto) == do_configparser


def test_o_partidor_so_corta_no_lf_e_tira_o_cr_do_fim() -> None:
    assert jl._linhas_do_desktop("a\r\nb\u2028c\x85d\r\n") == ["a", "b\u2028c\x85d", ""]


def test_o_acf_da_steam_segue_como_esta() -> None:
    assert jl._campos_do_acf('"AppState"\n{\n\t"appid"\t\t"7"\n\t"name"\t\t"A\u2028B"\n}\n')[
        "appid"] == "7"


@pytest.mark.parametrize("nome", ["Jogo steam://rungameid/123",
                                  "Jogo\u2028Exec=steam steam://rungameid/123"])
def test_o_rungameid_no_nome_nao_vira_appid(nome: str, tmp_path: Path) -> None:
    """Sprint O-RUNGAMEID-SE-LE-SO-NO-EXEC-DO-ATALHO-01. Mordida: devolva a busca no arquivo
    inteiro."""
    (tmp_path / "um.desktop").write_text(_desktop(nome, "Exec=/usr/bin/jogo"), encoding="utf-8")
    assert jl.jogos_dos_atalhos_desktop([tmp_path]) == []


@pytest.mark.parametrize("campo", ["Exec=steam steam://rungameid/77",
                                   "Exec=xdg-open steam://rungameid/77",
                                   "URL=steam://rungameid/77"])
def test_o_rungameid_do_exec_ou_do_url_vale(campo: str, tmp_path: Path) -> None:
    (tmp_path / "um.desktop").write_text(_desktop("Jogo steam://rungameid/1", campo),
                                         encoding="utf-8")
    assert [j.appid for j in jl.jogos_dos_atalhos_desktop([tmp_path])] == ["77"]
