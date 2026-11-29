"""O-ESTADO-DO-CONTROLE-APARECE-NO-PAINEL-DO-JOGO-01 (29/11/2026).

Com a opção ligada o gerador escreve a linha com perfil, modo e a cor e a bateria de cada
controle; desligada (o padrão), nada é escrito e nada muda na configuração do MangoHud.

MORDIDAS: tirar a guarda de `ligado` em `escrever_o_painel` reprova o desligado; a linha sem a cor
do plástico reprova a linha de cada controle.
"""
from __future__ import annotations

from pathlib import Path

from hefesto_dualsense4unix.integrations import painel_do_jogo as painel
from hefesto_dualsense4unix.integrations.painel_do_jogo import ControleNoPainel

CONTROLES = [
    ControleNoPainel(numero=2, cor="Azul meia-noite", bateria=55),
    ControleNoPainel(numero=1, cor="Branco", bateria=80),
]


def test_a_linha_traz_perfil_modo_e_a_cor_e_a_bateria_de_cada_controle() -> None:
    linha = painel.linha_do_painel("Ficticio03", "Xbox", CONTROLES)
    assert linha == (
        "Perfil Ficticio03 | Modo Xbox | Controle 1 (Branco): 80% | "
        "Controle 2 (Azul meia-noite): 55%"
    )


def test_controle_sem_cor_nem_bateria_so_traz_o_numero() -> None:
    linha = painel.linha_do_painel(None, None, [ControleNoPainel(numero=3)])
    assert linha == "Controle 3"


def test_a_bateria_fica_entre_zero_e_cem() -> None:
    linha = painel.linha_do_painel(None, None, [ControleNoPainel(numero=1, bateria=140)])
    assert linha.endswith(": 100%")


def test_ligada_a_opcao_o_arquivo_leva_a_linha(tmp_path: Path) -> None:
    linha = painel.linha_do_painel("Ficticio03", "Xbox", CONTROLES)
    destino = painel.escrever_o_painel(True, linha, tmp_path)
    assert destino == tmp_path / painel.PAINEL_RELPATH
    assert destino.read_text(encoding="utf-8") == linha + "\n"


def test_a_linha_nova_troca_a_antiga_sem_sobra(tmp_path: Path) -> None:
    painel.escrever_o_painel(True, "Modo Xbox", tmp_path)
    painel.escrever_o_painel(True, "Modo Sony DualSense", tmp_path)
    arquivos = sorted(p.name for p in (tmp_path / "hefesto-dualsense4unix").iterdir())
    assert arquivos == ["painel-do-jogo.txt"]
    assert painel.painel_path(tmp_path).read_text(encoding="utf-8") == "Modo Sony DualSense\n"


def test_desligada_a_opcao_nada_e_escrito_e_nada_muda(tmp_path: Path) -> None:
    mango = tmp_path / "MangoHud" / "MangoHud.conf"
    mango.parent.mkdir(parents=True)
    mango.write_text("fps\n", encoding="utf-8")
    antes = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert painel.escrever_o_painel(False, "Modo Xbox", tmp_path) is None
    depois = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert antes == depois
    assert not painel.painel_path(tmp_path).exists()
