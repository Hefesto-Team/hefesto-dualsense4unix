"""A extensão de lançador que fixa o Proton fixa ao ligar.

Sprint A-EXTENSAO-DE-LANCADOR-QUE-FIXA-O-PROTON-FIXA-AO-LIGAR-01.

O ponto único é ``proton_pin.fixar_a_extensao_que_ligou``, chamado depois do ``ligar`` bem-sucedido
pela linha de comando e pelo gesto da aba Lançadores. A casa, o registro, o instalador e a extensão
são de mentira; o fixador roda de verdade, sem a caixa (a mordida é do laço, não do bwrap).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli import cmd_mod
from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import proton_pin as pp
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, instalar
from tests.unit.test_as_modificacoes_rodam_fora_do_daemon import curto  # noqa: F401

FIXADOR = """\
import json, os, pathlib
registro = pathlib.Path(os.environ["HOME"]) / "fixou.jsonl"
with registro.open("a") as f:
    f.write(json.dumps({"nome": os.environ["HEFESTO_PROTON_NOME"],
                        "pino": os.environ["HEFESTO_PROTON_PINO"],
                        "mod": os.environ["HEFESTO_MOD_ID"]}) + "\\n")
print(json.dumps({"fixados": 1, "fora": []}))
"""


@pytest.fixture
def casa(curto: Path, monkeypatch: pytest.MonkeyPatch) -> Path:  # noqa: F811
    lar = curto / "casa"
    lar.mkdir()
    for nome, valor in (("HOME", lar), ("XDG_CONFIG_HOME", lar / ".config"),
                        ("XDG_DATA_HOME", lar / ".local/share"),
                        ("XDG_STATE_HOME", lar / ".local/state"),
                        ("XDG_CACHE_HOME", lar / ".cache"), ("XDG_RUNTIME_DIR", curto / "run")):
        monkeypatch.setenv(nome, str(valor))
    (curto / "run").mkdir(mode=0o700)
    real = censo.fixar_por_processo

    def _sem_caixa(fixador: Any, **k: Any) -> Any:
        return real(fixador, **{**k, "bwrap": False})

    monkeypatch.setattr(censo, "fixar_por_processo", _sem_caixa)
    monkeypatch.setattr(f"{pp.__name__}.steam_running", lambda: True)
    return lar


def _extensao(base: Path, mod_id: str, *, com_fixador: bool) -> Path:
    fonte = base / f"fonte-{mod_id}"
    fonte.mkdir()
    (fonte / "fixa.py").write_text(FIXADOR, encoding="utf-8")
    bloco: dict[str, Any] = {"rotulo": mod_id, "comandos": [mod_id]}
    if com_fixador:
        bloco["fixador"] = {"executar": ["python3", "fixa.py"], "fontes": [".config/emu/emu.ini"]}
    else:
        bloco["leitor"] = {"executar": ["python3", "fixa.py"]}
    (fonte / "hefesto-mod.json").write_text(json.dumps({
        "id": mod_id, "nome": mod_id.title(), "versao": "0.1.0", "api": ">=1,<3",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],  # (noqa-acento)
        "lancador": bloco}), encoding="utf-8")
    instalar(str(fonte), lugares=None)
    return fonte


def _fixou(casa: Path) -> list[dict[str, str]]:
    arquivo = casa / "fixou.jsonl"
    if not arquivo.is_file():
        return []
    return [json.loads(x) for x in arquivo.read_text(encoding="utf-8").splitlines()]


def _o_pino_que_vale() -> str:
    return pp.pino_que_vale(pp._load_conf(None), pp.default_compat_dir())


def _ligar_pela_aba(mod_id: str) -> str | None:
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    primeiro = a07._ligar_ou_desligar_a_modificacao(mod_id)
    return primeiro if primeiro is not None else a07._ligar_ou_desligar_a_modificacao(mod_id)


def _ligar_pela_linha(mod_id: str) -> Any:
    return CliRunner().invoke(cmd_mod.app, ["ligar", mod_id, "--sim"])


@pytest.mark.parametrize("chamador", ["linha-de-comando", "aba"])
def test_ligar_a_extensao_com_fixador_roda_o_fixador_uma_vez_com_o_pino(
        casa: Path, chamador: str) -> None:
    """Mordida: tire a chamada de um dos chamadores e o fixador não roda."""
    _extensao(casa, "emu", com_fixador=True)
    assert _fixou(casa) == []

    if chamador == "aba":
        _ligar_pela_aba("emu")
    else:
        saida = _ligar_pela_linha("emu")
        assert saida.exit_code == 0, saida.output

    assert _o_pino_que_vale()
    assert _fixou(casa) == [{"nome": _o_pino_que_vale(), "pino": "", "mod": "emu"}]
    assert instalador.ler_registro(instalador.Lugares.do_xdg().registro)["emu"].ligada


@pytest.mark.parametrize("chamador", ["linha-de-comando", "aba"])
def test_o_pino_instalado_na_steam_chega_ao_fixador_como_pasta(casa: Path, chamador: str) -> None:
    """Com o Proton fixado na ``compatibilitytools.d``, o fixador recebe a pasta dele."""
    compat = pp.default_compat_dir()
    nome = _o_pino_que_vale()
    (compat / nome).mkdir(parents=True)
    (compat / nome / "proton").write_text("#!/bin/sh\n", encoding="utf-8")
    (compat / nome / "version").write_text("1 x\n", encoding="utf-8")
    nome = _o_pino_que_vale()
    _extensao(casa, "emu", com_fixador=True)
    if chamador == "aba":
        _ligar_pela_aba("emu")
    else:
        assert _ligar_pela_linha("emu").exit_code == 0
    assert _fixou(casa) == [{"nome": nome, "pino": str(compat / nome), "mod": "emu"}]


@pytest.mark.parametrize("chamador", ["linha-de-comando", "aba"])
def test_a_extensao_sem_fixador_nao_o_roda(casa: Path, chamador: str) -> None:
    _extensao(casa, "emu", com_fixador=False)
    if chamador == "aba":
        _ligar_pela_aba("emu")
    else:
        assert _ligar_pela_linha("emu").exit_code == 0
    assert instalador.ler_registro(instalador.Lugares.do_xdg().registro)["emu"].ligada
    assert _fixou(casa) == []


def test_so_a_extensao_que_ligou_e_fixada(casa: Path) -> None:
    """O ``so`` filtra o laço: outra extensão já ligada com fixador não roda de novo."""
    _extensao(casa, "emu", com_fixador=True)
    _extensao(casa, "outra", com_fixador=True)
    assert _ligar_pela_linha("outra").exit_code == 0
    (casa / "fixou.jsonl").unlink()
    assert _ligar_pela_linha("emu").exit_code == 0
    assert [x["mod"] for x in _fixou(casa)] == ["emu"]


def test_o_ligar_recusado_nao_roda_o_fixador(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _extensao(casa, "emu", com_fixador=True)

    def _recusa(*_a: object, **_k: object) -> None:
        raise InstalacaoRecusadaError("recusado de mentira")

    monkeypatch.setattr(instalador, "ligar", _recusa)
    assert _ligar_pela_linha("emu").exit_code != 0
    with pytest.raises(RuntimeError):
        _ligar_pela_aba("emu")
    assert _fixou(casa) == []


def test_o_primeiro_clique_da_aba_que_so_arma_nao_roda_o_fixador(casa: Path) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    _extensao(casa, "emu", com_fixador=True)
    manifesto = instalador.Lugares.do_xdg().codigo / "emu" / "hefesto-mod.json"
    bruto = json.loads(manifesto.read_text(encoding="utf-8"))
    manifesto.write_text(json.dumps({**bruto, "aviso": "Leia antes."}), encoding="utf-8")
    assert a07._ligar_ou_desligar_a_modificacao("emu") is None
    assert _fixou(casa) == []


def test_a_falha_do_fixador_nao_desfaz_o_ligar(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _extensao(casa, "emu", com_fixador=True)
    codigo = instalador.Lugares.do_xdg().codigo / "emu" / "fixa.py"
    codigo.write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
    assert _ligar_pela_linha("emu").exit_code == 0
    assert instalador.ler_registro(instalador.Lugares.do_xdg().registro)["emu"].ligada


def test_a_steam_aberta_nao_bloqueia_o_fixador_da_extensao(casa: Path) -> None:
    """A Steam aberta (``steam_running`` verdadeiro na casa) não segura o fixador da extensão."""
    assert pp.steam_running()  # type: ignore[attr-defined]
    _extensao(casa, "emu", com_fixador=True)
    assert _ligar_pela_linha("emu").exit_code == 0
    assert len(_fixou(casa)) == 1


def test_o_so_nao_mexe_no_heroic_nem_no_bottles(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _nao(*_a: object, **_k: object) -> None:
        raise AssertionError("o «ligar» não tem de ler o Heroic nem o Bottles")

    monkeypatch.setattr(censo, "casas_do_heroic", _nao)
    monkeypatch.setattr(censo, "casas_do_bottles", _nao)
    _extensao(casa, "emu", com_fixador=True)
    assert _ligar_pela_linha("emu").exit_code == 0
    assert len(_fixou(casa)) == 1
