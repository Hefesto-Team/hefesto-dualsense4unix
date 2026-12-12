from __future__ import annotations

import subprocess
import sys

import pytest

from hefesto_dualsense4unix.app.actions.input_actions import frase_do_teclado_na_tela
from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from tests.unit.apoio_a_06_o_perfil_lembra_do_mouse_e_do_teclado import (
    PonteDeMentira,
    _ctx,
    _semear,
)


class _PonteComMaquina(PonteDeMentira):
    def machine_declare(self, maquina: dict) -> tuple[bool, str | None]:
        self.chamadas.append(("machine.declare", maquina))
        return True, None


ROTULOS = [acoes.rotulo(t) for t in ("__TOGGLE_OSK__", "__OPEN_OSK__", "__CLOSE_OSK__")]
SEM_TECLADO = {"enabled": True, "osk_disponivel": False}


def test_so_quem_nao_tem_recebe_a_frase() -> None:
    assert frase_do_teclado_na_tela(None) == "", (
        "a janela passou a afirmar sobre uma máquina que ninguém olhou")
    assert frase_do_teclado_na_tela(True) == "", "mandou instalar o que já está instalado"
    frase = frase_do_teclado_na_tela(False)
    assert "não há teclado na tela instalado" in frase
    assert "escrever texto com o controle exige mapear as letras uma a uma" in frase, (
        "a frase avisa da falta e não diz a CONSEQUÊNCIA certa: sem ele, escrever texto exige "
        "mapear as letras uma a uma")
    assert "não há como escrever" not in frase, (
        "a frase velha afirma demais: dá para mapear as letras uma a uma")
    assert frase.index("wvkbd-mobintl") < frase.index("onboard"), (
        "o onboard digita por XTEST e não alcança cliente Wayland nativo: recomendá-lo "
        "primeiro faz o teclado ABRIR e não DIGITAR, que é pior que não abrir")


def test_o_modulo_das_acoes_puras_nao_carrega_o_gtk() -> None:
    codigo = (
        "import sys; sys.modules['gi'] = None; "
        "import hefesto_dualsense4unix.app.actions.input_actions as m; "
        "assert m.humanize_button('l1') == 'L1'")
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, f"o módulo ainda carrega o GTK: {r.stderr[-300:]}"


@pytest.fixture
def linha_e_pacotes():
    import pacotes

    pacotes._carregar_tudo()
    fn = pacotes.gesto_da_pagina("06-navegacao.html", "linha-de-botao")
    assert fn is not None
    return fn, pacotes


@pytest.mark.parametrize("rotulo", ROTULOS)
@pytest.mark.parametrize("botao", ["cross", "l1", "ps"])
def test_escolher_o_teclado_sem_ele_instalado_guarda_e_responde(
        linha_e_pacotes, botao: str, rotulo: str) -> None:
    fn, pacotes = linha_e_pacotes
    _semear("regua")
    ctx = _ctx(pacotes, keyboard_emulation=SEM_TECLADO)
    with pytest.raises(RuntimeError) as caiu:
        fn(ctx, {"linha": botao, "valor": rotulo}, _PonteComMaquina())
    assert str(caiu.value).startswith("guardei, e não há teclado na tela instalado"), caiu.value


@pytest.mark.parametrize("bloco", [
    {"enabled": True, "osk_disponivel": True},
    {"enabled": True},
    {"enabled": True, "osk_disponivel": None},
], ids=["instalado", "daemon-nao-disse", "daemon-sem-resposta"])
def test_instalado_ou_sem_resposta_a_escolha_nao_responde(linha_e_pacotes, bloco: dict) -> None:
    fn, pacotes = linha_e_pacotes
    _semear("regua")
    ctx = _ctx(pacotes, keyboard_emulation=bloco)
    fn(ctx, {"linha": "cross", "valor": ROTULOS[0]}, PonteDeMentira())


def test_outra_acao_sem_o_teclado_na_maquina_nao_responde(linha_e_pacotes) -> None:
    fn, pacotes = linha_e_pacotes
    _semear("regua")
    ctx = _ctx(pacotes, keyboard_emulation=SEM_TECLADO)
    fn(ctx, {"linha": "cross", "valor": acoes.rotulo(acoes.padrao()["cross"])}, PonteDeMentira())
