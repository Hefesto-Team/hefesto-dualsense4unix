"""O ``mod de-fabrica --de-novo <id>`` traz a extensão de fábrica que quem usa removeu.

Sprint O-MOD-DE-FABRICA-TRAZ-DE-NOVO-QUANDO-SE-PEDE-01. Decisão
D-2911-O-MOD-DE-FABRICA-TRAZ-DE-NOVO-QUANDO-SE-PEDE.

Medido em 06/11/2026: o ``cli.md`` dizia que o ``mod de-fabrica`` traz de novo as extensões, mas a
removida recusava sempre (``FRASE_DA_REMOVIDA``), no boot e no comando de mão. A recusa é certa no
boot, para não desfazer um remover; o gesto de mão é a vontade de quem usa. A cura: o ``trazer``
ganha ``de_novo`` (os ids que se pede trazer), a CLI ganha ``--de-novo`` e a frase da removida diz
o comando. O caminho do boot (``mod de-fabrica`` sem argumento, o do ``install.sh``) não muda.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- a recusa da removida arrancada (traz sem pedido) reprova ``test_o_boot_nao_traz_a_removida``;
- a recusa mantida mesmo com ``de_novo`` reprova ``test_o_de_novo_traz_a_removida``;
- o ``de_novo`` não repassado pela CLI reprova ``test_a_linha_de_comando_traz_a_removida``;
- a conferência do id fora da lista arrancada reprova ``test_o_id_fora_da_lista_recusa_sem_tocar``;
- o ``de_novo`` que vale para toda a lista (e não só para os ids pedidos) reprova
  ``test_o_de_novo_so_traz_o_que_se_pediu``;
- o gesto não anotado reprova ``test_o_de_novo_fica_no_diario_dos_gestos``;
- o id sem limpar reprova ``test_o_id_fora_da_lista_nao_leva_caractere_de_controle``.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli import cmd_mod
from hefesto_dualsense4unix.mods import de_fabrica_por_endereco as fabrica
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, Lugares, ler_registro
from tests.unit import test_a_extensao_de_fabrica_por_endereco_chega_pelo_install as base
from tests.unit.test_a_extensao_de_fabrica_por_endereco_chega_pelo_install import (
    ANTIGA,
    NOVA,
    _lista,
    _repo,
)

lg = base.lg


def _duas_removidas(lg: Lugares, tmp_path: Path) -> Path:
    lista = _lista(tmp_path, {"id": NOVA, "endereco": _repo(tmp_path, NOVA)},
                   {"id": ANTIGA, "endereco": _repo(tmp_path, ANTIGA)})
    fabrica.trazer(lugares=lg, arquivo=lista)
    instalador.remover(NOVA, lugares=lg)
    instalador.remover(ANTIGA, lugares=lg)
    return lista


def test_o_boot_nao_traz_a_removida(lg: Lugares, tmp_path: Path) -> None:
    """D-2911-O-MOD-DE-FABRICA-TRAZ-DE-NOVO-QUANDO-SE-PEDE: o caminho do boot não muda."""
    lista = _duas_removidas(lg, tmp_path)
    feitos = fabrica.trazer(lugares=lg, arquivo=lista)
    assert {f.id: f.o_que for f in feitos} == {NOVA: "removida", ANTIGA: "removida"}
    assert not ler_registro(lg.registro)


def test_a_frase_da_removida_diz_o_gesto(lg: Lugares, tmp_path: Path) -> None:
    feitos = fabrica.trazer(lugares=lg, arquivo=_duas_removidas(lg, tmp_path))
    frase = next(f.frase for f in feitos if f.id == NOVA)
    assert frase == fabrica.frase_da_removida(NOVA)
    assert frase.startswith(fabrica.FRASE_DA_REMOVIDA)
    assert f"mod de-fabrica --de-novo {NOVA}" in frase


def test_o_de_novo_traz_a_removida(lg: Lugares, tmp_path: Path) -> None:
    lista = _duas_removidas(lg, tmp_path)
    feitos = fabrica.trazer(lugares=lg, arquivo=lista, de_novo=[NOVA])
    assert {f.id: f.o_que for f in feitos}[NOVA] == "ligada"
    entrada = ler_registro(lg.registro)[NOVA]
    assert entrada.ligada and entrada.origem != "local"


def test_o_de_novo_so_traz_o_que_se_pediu(lg: Lugares, tmp_path: Path) -> None:
    lista = _duas_removidas(lg, tmp_path)
    feitos = fabrica.trazer(lugares=lg, arquivo=lista, de_novo=[NOVA])
    assert {f.id: f.o_que for f in feitos} == {NOVA: "ligada", ANTIGA: "removida"}
    assert set(ler_registro(lg.registro)) == {NOVA}


def test_depois_do_de_novo_o_boot_a_deixa_como_esta(
        lg: Lugares, tmp_path: Path) -> None:
    lista = _duas_removidas(lg, tmp_path)
    fabrica.trazer(lugares=lg, arquivo=lista, de_novo=[NOVA])
    instalador.desligar(NOVA, lugares=lg)
    feitos = fabrica.trazer(lugares=lg, arquivo=lista)
    assert {f.id: f.o_que for f in feitos}[NOVA] == "ja_estava"
    assert not ler_registro(lg.registro)[NOVA].ligada


def test_o_de_novo_do_que_ja_esta_nao_religa(lg: Lugares, tmp_path: Path) -> None:
    lista = _lista(tmp_path, {"id": NOVA, "endereco": _repo(tmp_path, NOVA)})
    fabrica.trazer(lugares=lg, arquivo=lista)
    instalador.desligar(NOVA, lugares=lg)
    feitos = fabrica.trazer(lugares=lg, arquivo=lista, de_novo=[NOVA])
    assert [f.o_que for f in feitos] == ["ja_estava"]
    assert not ler_registro(lg.registro)[NOVA].ligada


def test_o_de_novo_fica_no_diario_dos_gestos(lg: Lugares, tmp_path: Path) -> None:
    lista = _duas_removidas(lg, tmp_path)
    def _de_fabrica() -> int:
        return sum("fábrica" in x.texto for x in instalador.ler_o_diario_da_extensao(
            NOVA, lugares=lg))

    antes = _de_fabrica()
    fabrica.trazer(lugares=lg, arquivo=lista, de_novo=[NOVA])
    assert _de_fabrica() == antes + 1


def test_o_id_fora_da_lista_recusa_sem_tocar(lg: Lugares, tmp_path: Path) -> None:
    lista = _duas_removidas(lg, tmp_path)
    with pytest.raises(InstalacaoRecusadaError) as erro:
        fabrica.trazer(lugares=lg, arquivo=lista, de_novo=[NOVA, "nao-esta-na-lista"])
    assert "nao-esta-na-lista" in erro.value.frase and "lista de fábrica" in erro.value.frase
    assert not ler_registro(lg.registro)


def test_o_id_fora_da_lista_nao_leva_caractere_de_controle(
        lg: Lugares, tmp_path: Path) -> None:
    lista = _duas_removidas(lg, tmp_path)
    with pytest.raises(InstalacaoRecusadaError) as erro:
        fabrica.trazer(lugares=lg, arquivo=lista, de_novo=["x\x1b[2Jy"])
    assert "\x1b" not in erro.value.frase


def test_a_linha_de_comando_traz_a_removida(
        lg: Lugares, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lista = _duas_removidas(lg, tmp_path)
    monkeypatch.setattr(fabrica.trazer, "__kwdefaults__",
                        {**(fabrica.trazer.__kwdefaults__ or {}), "arquivo": lista})
    sem = CliRunner().invoke(cmd_mod.app, ["de-fabrica"])
    assert sem.exit_code == 0 and f"--de-novo {NOVA}" in sem.output
    assert not ler_registro(lg.registro)
    com = CliRunner().invoke(cmd_mod.app, ["de-fabrica", "--de-novo", NOVA])
    assert com.exit_code == 0, com.output
    assert f"{NOVA}: ligada" in com.output
    assert set(ler_registro(lg.registro)) == {NOVA}


def test_a_linha_de_comando_com_id_fora_da_lista_sai_com_erro(
        lg: Lugares, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lista = _duas_removidas(lg, tmp_path)
    monkeypatch.setattr(fabrica.trazer, "__kwdefaults__",
                        {**(fabrica.trazer.__kwdefaults__ or {}), "arquivo": lista})
    saiu = CliRunner().invoke(cmd_mod.app, ["de-fabrica", "--de-novo", "nao-esta-na-lista"])
    assert saiu.exit_code == 1 and "nao-esta-na-lista" in saiu.output
    assert not ler_registro(lg.registro)
