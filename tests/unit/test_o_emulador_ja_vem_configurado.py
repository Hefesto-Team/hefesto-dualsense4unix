"""O emulador se configura pelo ⋮ da extensão: «Ligar movimento e toque» e o desfazer.

Sprint O-EMULADOR-JA-VEM-CONFIGURADO-01, decisão
D-0512-O-EMULADOR-SE-CONFIGURA-PELO-MENU-DA-EXTENSAO: o ``lancador.configurador`` da extensão
roda na caixa com as ``fontes`` graváveis; o ⋮ ganha o item logo depois do «Atualizar», que vira
«Desfazer movimento e toque» depois de ligado e fica apagado, com «Feche o <emulador> antes», com o
emulador aberto. Configurador de mentira, num lar de mentira.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods.manifesto import Manifesto, alcances_do_sim
from tests.conftest import exigir_caixa_do_bwrap
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import _a07, ctx  # noqa: F401
from tests.unit.test_as_modificacoes_rodam_fora_do_daemon import curto

__all__ = ["curto"]

_FALSO = """
import json, os, pathlib, sys
pasta = pathlib.Path(os.environ["HOME"]) / ".config" / "emu"
marca = pasta / "hefesto-antes"
pedido = os.environ["HEFESTO_CONFIGURADOR"]
if (pasta / "emu.ini").is_symlink():
    motivo = "Seus ajustes do Emu são um atalho; ligue à mão no Emu"
    json.dump({"aplicado": False, "motivo": motivo}, sys.stdout)
    sys.exit(0)
if pedido == "ligar" and pasta.is_dir():
    marca.mkdir(exist_ok=True)
    (pasta / "emu.ini").write_text("porta=" + os.environ["HEFESTO_DSU_PORTA"])
elif pedido == "desfazer" and marca.is_dir():
    marca.rmdir()
json.dump({"aplicado": marca.is_dir()}, sys.stdout)
"""


def _bloco(pasta: Path, **mais: Any) -> dict[str, Any]:
    return {"rotulo": "Emu", "comandos": ["emu-que-nao-roda"],
            "configurador": {"executar": ["python3", "-I", "configurador.py"], "prazo_s": 5,
                             "fontes": ["$XDG_CONFIG_HOME/emu"], **mais}}


@pytest.fixture
def emu(curto: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, censo.LancadorDaModificacao]:
    casa = curto / "casa"
    (casa / ".config" / "emu").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    pasta = curto / "mod"
    pasta.mkdir()
    (pasta / "configurador.py").write_text(_FALSO, encoding="utf-8")
    return casa, censo.lancador_da_modificacao("emu", _bloco(pasta), pasta)


def test_o_bloco_aceita_o_configurador_e_o_sim_diz_o_que_ele_escreve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    bloco = censo.lancador_da_modificacao("emu", _bloco(tmp_path), tmp_path)
    assert bloco.configurador is not None
    assert bloco.configurador.fontes == ("$XDG_CONFIG_HOME/emu",)
    with pytest.raises(ValueError, match=r"configurador\.fontes"):
        censo.lancador_da_modificacao("emu", _bloco(tmp_path, fontes=[]), tmp_path)
    with pytest.raises(ValueError, match=r"configurador\.fontes"):
        censo.lancador_da_modificacao("emu", _bloco(tmp_path, fontes=[".config/autostart"]),
                                      tmp_path)
    manifesto = Manifesto.model_validate({
        "id": "emu", "nome": "Emu", "versao": "1.0", "api": ">=2,<3",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],  # (noqa-acento)
        "lancador": _bloco(tmp_path)})
    assert "fonte:.config/emu" in alcances_do_sim(manifesto)


@pytest.mark.parametrize("caixa", [True, False])
def test_ligar_e_desfazer_pela_caixa(emu: tuple[Path, Any], caixa: bool) -> None:
    """Mordida: sem as ``fontes`` graváveis na caixa, o ``ligar`` não fica no disco."""
    if caixa:
        exigir_caixa_do_bwrap()
    casa, bloco = emu
    rodar = {"bwrap": shutil.which("bwrap") if caixa else False, "lar": casa, "porta_dsu": 26800}
    assert censo.configurar_por_processo(bloco.configurador, "estado", **rodar).aplicado is False
    assert censo.configurar_por_processo(bloco.configurador, "ligar", **rodar).aplicado is True
    assert (casa / ".config" / "emu" / "emu.ini").read_text(encoding="utf-8") == "porta=26800"
    assert censo.configurar_por_processo(bloco.configurador, "estado", **rodar).aplicado is True
    assert censo.configurar_por_processo(bloco.configurador, "desfazer",
                                         **rodar).aplicado is False
    assert censo.configurar_por_processo(bloco.configurador, "inventada", **rodar) == (None, "")


def test_o_menu_traz_o_item_logo_depois_do_atualizar() -> None:
    sem = exp.menu_html("emu")
    assert exp.ROTULO_DO_MOVIMENTO not in sem
    com = exp.menu_html("emu", movimento=(exp.ROTULO_DO_MOVIMENTO, ""))
    assert com.index(">Atualizar<") < com.index('data-v="emu:movimento"') < com.index(
        ">Ver permissões<")
    dica = "Feche o Emu antes"
    aberto = exp.menu_html("emu", movimento=(exp.ROTULO_DO_DESFAZER_MOVIMENTO, dica))
    assert 'data-v="emu:movimento"' not in aberto
    assert ('aria-disabled="true" data-dica="Feche o Emu antes">Desfazer movimento e toque<'
            in aberto)


def _processo(proc: Path, pid: int, argv0: str, lar: Path) -> None:
    pasta = proc / str(pid)
    pasta.mkdir(parents=True)
    uid = os.getuid()
    (pasta / "cmdline").write_bytes(argv0.encode() + b"\0--batch\0")
    (pasta / "status").write_text(f"Name:\tx\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n")
    (pasta / "environ").write_bytes(f"HOME={lar}\0".encode())


def test_o_programa_aberto_se_le_pelo_argv0_deste_lar(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    _processo(proc, 10, "/app/bin/dolphin-emu", Path.home())
    _processo(proc, 11, "/usr/bin/azahar", tmp_path / "outro-lar")
    assert censo.programa_aberto(["dolphin-emu"], proc)
    assert not censo.programa_aberto(["azahar"], proc), "o processo de outro lar contou"
    assert not censo.programa_aberto(["mgba"], proc)
    assert not censo.programa_aberto([], proc)


@pytest.fixture
def a07(emu: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch) -> Any:
    bloco = emu[1]
    modulo = _a07()
    modulo._MEXIDA.limpar()
    monkeypatch.setattr(modulo, "_o_configurador",
                        lambda mod_id: bloco if mod_id == "emu" else None)
    verdadeiro = censo.configurar_por_processo
    monkeypatch.setattr(censo, "configurar_por_processo",
                        lambda c, acao, **k: verdadeiro(c, acao, **{**k, "bwrap": False}))
    yield modulo
    modulo._MEXIDA.limpar()


def test_o_item_liga_e_desfaz_pela_extensao(a07: Any, emu: tuple[Path, Any]) -> None:
    """D-0512-O-EMULADOR-SE-CONFIGURA-PELO-MENU-DA-EXTENSAO. Mordida: sem o ``movimento`` no
    ``_mexer_na_modificacao``, o clique recusa a ação."""
    casa, _ = emu
    assert a07._o_item_do_movimento("emu") == (exp.ROTULO_DO_MOVIMENTO, "")
    recado = a07._mexer_na_modificacao("emu", exp.ACAO_DO_MOVIMENTO)
    assert recado == "Movimento e toque ligados no Emu."
    assert (casa / ".config" / "emu" / "hefesto-antes").is_dir()
    assert a07._MEXIDA.movimento["emu"] == (exp.ROTULO_DO_DESFAZER_MOVIMENTO, "")
    assert a07._mexer_na_modificacao("emu", exp.ACAO_DO_MOVIMENTO) == (
        "Movimento e toque desfeitos no Emu.")
    assert not (casa / ".config" / "emu" / "hefesto-antes").exists()
    assert a07._o_item_do_movimento("outra") == ("", "")


def test_com_o_emulador_aberto_o_item_apaga_e_o_clique_recusa(
    a07: Any, emu: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    casa = emu[0]
    monkeypatch.setattr(censo, "programa_aberto",
                        lambda comandos: comandos == ("emu-que-nao-roda",))
    assert a07._o_item_do_movimento("emu") == (exp.ROTULO_DO_MOVIMENTO, "Feche o Emu antes")
    with pytest.raises(RuntimeError, match="Feche o Emu antes"):
        a07._mexer_na_modificacao("emu", exp.ACAO_DO_MOVIMENTO)
    assert not (casa / ".config" / "emu" / "hefesto-antes").exists()


_ATALHO = "Seus ajustes do Emu são um atalho; ligue à mão no Emu"


def test_o_motivo_do_configurador_chega_ao_menu_e_ao_clique(
    a07: Any, emu: tuple[Path, Any], tmp_path: Path
) -> None:
    """O configurador que não pode aplicar (o arquivo é link) diz o motivo: o item fica apagado
    com ele na dica, o clique recusa com ele, e o link fica. Mordida: sem o ``motivo`` no
    ``_o_item_do_movimento``, o item segue clicável e mudo."""
    casa = emu[0]
    alvo = tmp_path / "dotfiles.ini"
    alvo.write_text("meu", encoding="utf-8")
    (casa / ".config" / "emu" / "emu.ini").symlink_to(alvo)
    assert a07._o_item_do_movimento("emu") == (exp.ROTULO_DO_MOVIMENTO, _ATALHO)
    menu = exp.menu_html("emu", movimento=a07._o_item_do_movimento("emu"))
    assert f'aria-disabled="true" data-dica="{_ATALHO}">{exp.ROTULO_DO_MOVIMENTO}<' in menu
    with pytest.raises(RuntimeError, match=f"^{_ATALHO}. Nada foi alterado.$"):
        a07._mexer_na_modificacao("emu", exp.ACAO_DO_MOVIMENTO)
    assert os.readlink(casa / ".config" / "emu" / "emu.ini") == str(alvo)
    assert not (casa / ".config" / "emu" / "hefesto-antes").exists()


@pytest.mark.parametrize("motivo", ["x" * 81, "duas\nlinhas", 7])
def test_o_motivo_torto_nao_chega(emu: tuple[Path, Any], motivo: Any) -> None:
    """O motivo vem da extensão: só o texto curto (até 80) e imprimível chega à tela."""
    casa, bloco = emu
    (bloco.configurador.pasta / "configurador.py").write_text(
        "import json, sys\n"
        f"json.dump({{'aplicado': False, 'motivo': {motivo!r}}}, sys.stdout)\n", encoding="utf-8")
    resposta = censo.configurar_por_processo(bloco.configurador, "estado", lar=casa,
                                             porta_dsu=26760, bwrap=False)
    assert resposta == (False, "")


def test_o_desenho_da_07_mostra_o_item_no_menu_do_emulador() -> None:
    from hefesto_dualsense4unix.interface import onde

    pagina = onde.pagina("07-lancadores.html").read_text(encoding="utf-8")
    menu = pagina[pagina.index('data-menu="kytyps5"'):]
    menu = menu[:menu.index("</div>")]
    assert f'data-v="kytyps5:movimento">{exp.ROTULO_DO_MOVIMENTO}<' in menu
    assert len(exp.ROTULO_DO_DESFAZER_MOVIMENTO) <= 30
