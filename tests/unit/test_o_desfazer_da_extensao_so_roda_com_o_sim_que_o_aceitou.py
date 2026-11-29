"""O desfazer da extensão só roda com o «sim» que o aceitou.

Sprint O-DESFAZER-DA-EXTENSAO-SO-RODA-COM-O-SIM-QUE-O-ACEITOU-01. Medido em 29/11/2026: o
``remover`` rodava o ``desfazer`` do manifesto fora da caixa só porque o ``preparo_aceito`` não
estava vazio, o «sim» do ligar não o mostrava e a versão nova que trocava só o ``desfazer``
atualizava sem pedir o «sim» de novo. A cura: a frase do «sim» diz os dois comandos, a entrada
guarda o ``desfazer_aceito`` no mesmo «sim» e o ``remover`` só roda o desfazer igual ao aceito.
Tudo num lar de mentira, com extensão de mentira e um comando de mentira que grava se rodou.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``manifesto.desfazer != entrada.desfazer_aceito`` tirado do ``_o_desfazer_da_remocao``
  reprova ``test_o_desfazer_diferente_do_aceito_nao_roda_e_o_remover_diz_a_frase`` e
  ``test_registro_antigo_sem_o_campo_nao_roda``;
- o ``desfazer`` tirado do ``_preparo_novo`` reprova
  ``test_a_versao_que_troca_so_o_desfazer_pede_o_sim_de_novo``;
- o ``desfazer`` tirado do ``frase_do_preparo`` reprova ``test_a_frase_do_sim_cita_o_desfazer``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from hefesto_dualsense4unix.cli import cmd_mod
from hefesto_dualsense4unix.mods.instalador import (
    Lugares,
    atualizar,
    frase_do_preparo,
    gravar_registro,
    instalar,
    ler_o_diario_da_extensao,
    ler_registro,
    manifesto_instalado,
    remover,
)
from tests.unit.test_a_extensao_instalada_roda_o_preparo import (
    _fonte as _fonte_do_preparo,
)
from tests.unit.test_a_extensao_instalada_roda_o_preparo import (  # noqa: F401
    _ligar,
    lar,
)

_FRASE = "O comando de desfazer de «Exemplo» não rodou: não foi aceito."


def _casa() -> Path:
    import os

    return Path(os.environ["HOME"])


def _marca() -> Path:
    return _casa() / "desfazer-rodou"


def _fonte(base: Path, versao: str = "0.1.0", script: str = "desfaz.sh") -> Path:
    pasta = _fonte_do_preparo(base, versao=versao, desfazer=["sh", script])
    (pasta / script).write_text(f'#!/bin/sh\necho "{script}" >> "$HOME/desfazer-rodou"\n',
                                encoding="utf-8")
    return pasta


def _entrada(lar: Lugares) -> Any:  # noqa: F811
    return ler_registro(lar.registro)["exemplo"]


def test_a_frase_do_sim_cita_o_desfazer(lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    instalar(str(_fonte(tmp_path)), lugares=lar)
    manifesto = manifesto_instalado("exemplo", lugares=lar)
    assert frase_do_preparo(manifesto) == (
        "Roda `sh prepara.sh` e, ao ser removida, `sh desfaz.sh` fora da caixa, "
        "com acesso à sua pasta pessoal.")
    sem = manifesto.model_copy(update={"desfazer": None})
    assert frase_do_preparo(sem) == (
        "Roda `sh prepara.sh` fora da caixa, com acesso à sua pasta pessoal.")


def test_a_linha_de_comando_mostra_o_desfazer_antes_do_sim(
        lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    instalar(str(_fonte(tmp_path)), lugares=lar)
    saida = CliRunner().invoke(cmd_mod.app, ["ligar", "exemplo"], input="n\n").output
    assert "ao ser removida, `sh desfaz.sh`" in saida, saida


def test_o_sim_grava_o_desfazer_aceito(lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    instalar(str(_fonte(tmp_path)), lugares=lar)
    assert _entrada(lar).desfazer_aceito == []
    _ligar(lar)
    assert _entrada(lar).desfazer_aceito == ["sh", "desfaz.sh"]


def test_a_versao_que_troca_so_o_desfazer_pede_o_sim_de_novo(
        lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    fonte = _fonte(tmp_path)
    instalar(str(fonte), lugares=lar)
    _ligar(lar)

    _fonte(tmp_path, versao="0.2.0", script="outro.sh")
    assert not instalar(str(fonte), lugares=lar, sozinha=True).trocou
    entrada = _entrada(lar)
    assert entrada.versao == "0.1.0" and entrada.versao_esperando == "0.2.0"
    assert entrada.motivo_da_espera == "A versão 0.2.0 traz um preparo novo."
    assert entrada.desfazer_aceito == ["sh", "desfaz.sh"]

    atualizar("exemplo", lugares=lar)
    assert _entrada(lar).desfazer_aceito == ["sh", "outro.sh"]


def test_o_desfazer_aceito_roda_na_remocao(lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    instalar(str(_fonte(tmp_path)), lugares=lar)
    _ligar(lar)
    dito: list[str] = []
    assert remover("exemplo", lugares=lar, avisar=dito.append) == []
    assert _marca().read_text(encoding="utf-8") == "desfaz.sh\n"
    assert dito == []


def test_o_desfazer_diferente_do_aceito_nao_roda_e_o_remover_diz_a_frase(
        lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    instalar(str(_fonte(tmp_path)), lugares=lar)
    _ligar(lar)
    registro = ler_registro(lar.registro)
    registro["exemplo"].desfazer_aceito = ["sh", "outro.sh"]
    gravar_registro(lar.registro, registro)

    dito: list[str] = []
    assert remover("exemplo", lugares=lar, avisar=dito.append) == []
    assert not _marca().exists(), "rodou fora da caixa um desfazer que ninguém aceitou"
    assert dito == [_FRASE]
    assert not (lar.codigo / "exemplo").exists() and "exemplo" not in ler_registro(lar.registro)
    assert any(_FRASE.rstrip(".").replace(" de «Exemplo»", "") in linha.texto
               for linha in ler_o_diario_da_extensao("exemplo", lugares=lar))


def test_registro_antigo_sem_o_campo_nao_roda(lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    instalar(str(_fonte(tmp_path)), lugares=lar)
    _ligar(lar)
    bruto = json.loads(lar.registro.read_text(encoding="utf-8"))
    for linha in bruto["mods"]:
        linha.pop("desfazer_aceito")
        linha["aceite_anterior"] = None
    lar.registro.write_text(json.dumps(bruto), encoding="utf-8")
    assert "desfazer_aceito" not in lar.registro.read_text(encoding="utf-8")
    assert _entrada(lar).desfazer_aceito == []

    dito: list[str] = []
    assert remover("exemplo", lugares=lar, avisar=dito.append) == []
    assert not _marca().exists()
    assert dito == [_FRASE]
