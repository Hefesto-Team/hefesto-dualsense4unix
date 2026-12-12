#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import sys


RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from hefesto_dualsense4unix.interface import regua_do_mockup as regua


def test_o_selo_casa_com_o_proprio_elemento_e_nao_com_o_vizinho():
    cravados = regua._campos_cravados(
        '<div data-controle="p1">'
        '<b data-campo="degrau" data-hef-alvo="classe" data-hef-quando="a">A</b>'
        '<b data-campo="degrau" data-hef-alvo="classe" data-hef-quando="b">B</b>'
        '</div><span data-campo="solto">x</span>')
    vivos = [("degrau", "p1", "classe", "", True),
             ("degrau", "p1", "classe", "", False),
             ("solto", "", "texto", "x", False)]
    assert regua._selos_alinhados(cravados, vivos) == [True, False, False], (
        "o selo do primeiro degrau não pode vazar para o segundo — casar selo "
        "com o vizinho é pior que não ter selo nenhum")

    invertido = [vivos[1], vivos[0], vivos[2]]
    assert regua._selos_alinhados(cravados, invertido) == [False, True, False], (
        "a ordem de ocorrência dentro do endereço É o casamento; ignorá-la "
        "daria o mesmo resultado nas duas leituras")


def test_o_campo_que_sumiu_da_tela_nao_ganha_selo():
    cravados = regua._campos_cravados(
        '<span data-campo="a">1</span><span data-campo="b">2</span>')
    assert regua._selos_alinhados(cravados, [("a", "", "texto", "1", True)]) == [
        True, False]


def test_o_selo_decide_o_indecidivel_e_so_ele():
    cravados = regua._campos_cravados('<span data-campo="bateria">95%</span>')
    declarado = {("", "bateria"): "95%"}
    (com,) = regua._classificar(cravados, ["95%"], declarado, [True])
    (sem,) = regua._classificar(cravados, ["95%"], declarado, [False])
    assert (com.classe, sem.classe) == (regua.PRODUTO, regua.INDECIDIVEL)


