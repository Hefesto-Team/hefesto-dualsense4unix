from __future__ import annotations

import re

from hefesto_dualsense4unix.interface import onde

PAGINA = (onde.PUBLICADO / "08-conexoes.html").read_text(encoding="utf-8")
ANIMACOES_QUE_FICAM_NA_TELA = ("rd-pisca", "ar-respira", "pulso-pede", "mp-pulso")


def test_a_animacao_que_fica_na_tela_anda_em_degraus():
    for nome in ANIMACOES_QUE_FICAM_NA_TELA:
        usos = re.findall(rf"animation:\s*{nome} ([^;}}]*)", PAGINA)
        assert usos, f"{nome} saiu da página: tire da lista"
        for uso in usos:
            assert re.search(r"\bsteps\((?:[1-9]|1\d)\)", uso), (
                f"{nome} em «{uso}» redesenha a janela inteira a cada quadro")


def test_o_ponto_da_gaveta_fechada_nao_pisca_escondido():
    assert re.search(
        r"#rd-painel:not\(\.aberto\) \.pulso\{animation:none\}", PAGINA)


def test_a_gaveta_conectar_nao_cobre_os_adaptadores_nem_os_escurece():
    largura = int(re.search(
        r'\.painel\[data-tipo="conectar"\][^{]*\{[^}]*width:\s*(\d+)px', PAGINA).group(1))
    folga = int(re.search(
        r'#rd-secao:has\(#rd-painel\[data-tipo="conectar"\]\.aberto\) > \.quadro-corpo'
        r"\{[^}]*padding-right:\s*(\d+)px", PAGINA).group(1))
    assert folga > largura
    assert "rd-veu-painel" not in PAGINA
