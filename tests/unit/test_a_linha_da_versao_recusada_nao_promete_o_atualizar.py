"""A linha da versão recusada não promete o «Atualizar».

Sprint A-LINHA-DA-VERSAO-RECUSADA-NAO-PROMETE-O-ATUALIZAR-01, decisão
D-0512-A-VERSAO-QUE-ESPERA-O-HEFESTO-O-DIZ-NA-DESCRICAO: enquanto o Hefesto for o que recusou, o
rótulo fica com a versão de agora, a descrição diz o que a versão nova pede (a versão é o sujeito)
e o «Atualizar» do ⋮ fica apagado, com a mesma frase na dica. Repositórios ``git init`` locais por
``file://``, num lar de mentira.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.interface import onde
from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07
from hefesto_dualsense4unix.mods import manifesto as mod_manifesto
from hefesto_dualsense4unix.mods.instalador import (
    Entrada,
    InstalacaoRecusadaError,
    Lugares,
    atualizar,
    ler_registro,
)
from tests.unit import test_a_extensao_instalada_pelo_git_se_atualiza_sozinha as _vizinho

curto, lar, remoto = _vizinho.curto, _vizinho.lar, _vizinho.remoto

_MOTIVO = "A 0.2.0 pede o Hefesto 99.0 ou mais novo."
_PROMESSA = "espera o «Atualizar»"
_ATUALIZAR_ATIVO = 'data-v="exemplo:atualizar"'


def _linha_com_o_menu(entrada: Entrada, monkeypatch: pytest.MonkeyPatch) -> exp.Extensao:
    monkeypatch.setattr(a07._MEXIDA, "menu", entrada.id)
    monkeypatch.setattr(a07._MEXIDA, "menu_na_conf", False)
    monkeypatch.setattr(a07._MEXIDA, "permissoes", "")  # (noqa-acento)
    return a07._extensao_de(a07._Instalada(entrada=entrada, manifesto=None))


def test_a_versao_que_pede_um_hefesto_novo_diz_o_pedido_e_apaga_o_atualizar(
    lar: Lugares, remoto: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-0512-A-VERSAO-QUE-ESPERA-O-HEFESTO-O-DIZ-NA-DESCRICAO: o gesto inteiro, do git à linha."""
    _vizinho._instalar_ligada(lar, remoto)
    _vizinho._publicar(remoto, "0.2.0", hefesto="99.0")
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        atualizar("exemplo", lugares=lar, sozinha=True)
    assert recusa.value.frase == "«Exemplo» pede o Hefesto 99.0 ou mais novo."
    entrada = ler_registro(lar.registro)["exemplo"]
    assert entrada.motivo_da_espera == _MOTIVO

    linha = _linha_com_o_menu(entrada, monkeypatch)
    assert linha.versao == "0.1.0", f"o rótulo promete o clique que recusa: {linha.versao!r}"
    assert linha.dica == _MOTIVO
    assert linha.sem_atualizar == _MOTIVO
    assert _ATUALIZAR_ATIVO not in linha.menu, "o «Atualizar» que recusa de novo segue clicável"
    assert f'aria-disabled="true" data-dica="{_MOTIVO}">Atualizar<' in linha.menu
    html = exp.extensao_html(linha)
    assert _PROMESSA not in html and _MOTIVO in html


def test_com_outro_hefesto_o_atualizar_volta_a_tentar(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    """O Hefesto que mudou tenta de novo a versão recusada: o clique volta a valer."""
    entrada = Entrada(id="exemplo", nome="Exemplo", versao="0.1.0", origem="comunidade",
                      endereco="file:///nada", versao_esperando="0.2.0",
                      motivo_da_espera=_MOTIVO, hefesto_da_recusa="0.0.1-velho")
    linha = _linha_com_o_menu(entrada, monkeypatch)
    assert linha.versao == f"0.1.0 · a 0.2.0 {_PROMESSA}"
    assert _ATUALIZAR_ATIVO in linha.menu and not linha.sem_atualizar
    entrada.hefesto_da_recusa = mod_manifesto.versao_do_hefesto()
    assert _linha_com_o_menu(entrada, monkeypatch).versao == "0.1.0"


@pytest.mark.parametrize("motivo", [
    "A versão 0.2.0 pede rede:internet.", "A versão 0.2.0 traz um preparo novo."])
def test_a_espera_do_sim_e_a_versao_que_caiu_seguem_com_o_rotulo(
    motivo: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem recusa do Hefesto, a versão espera mesmo o «Atualizar»: o rótulo e o clique ficam."""
    entrada = Entrada(id="exemplo", nome="Exemplo", versao="0.1.0", origem="comunidade",
                      endereco="file:///nada", versao_esperando="0.2.0",
                      motivo_da_espera=motivo)
    linha = _linha_com_o_menu(entrada, monkeypatch)
    assert linha.versao == f"0.1.0 · a 0.2.0 {_PROMESSA}"
    assert linha.dica.startswith(motivo) and _ATUALIZAR_ATIVO in linha.menu


def test_a_porta_nova_tambem_diz_a_versao_como_sujeito(
    lar: Lugares, remoto: Path
) -> None:
    """A recusa pela porta é o mesmo pedido: a linha diz a versão, não a extensão."""
    _vizinho._instalar_ligada(lar, remoto)
    _vizinho._publicar(remoto, "0.2.0", api=">=99")
    with pytest.raises(InstalacaoRecusadaError):
        atualizar("exemplo", lugares=lar, sozinha=True)
    motivo = ler_registro(lar.registro)["exemplo"].motivo_da_espera
    assert motivo.startswith("A 0.2.0 pede a porta >=99"), motivo


def test_o_desenho_da_07_mostra_a_linha_e_o_atualizar_apagado() -> None:
    """O mockup e o produto saem do mesmo ``menu_html``: o desenho traz o estado."""
    pagina = onde.pagina("07-lancadores.html").read_text(encoding="utf-8")
    contador = pagina[pagina.index('data-modificacao="contador"'):]
    contador = contador[:contador.index("</div>\n          </div>")]
    assert _PROMESSA not in pagina
    assert 'data-dica="A 0.2.0 pede o Hefesto 1.0 ou mais novo.">Atualizar<' in contador
    assert 'data-v="contador:atualizar"' not in contador
