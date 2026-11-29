"""A biblioteca grande, ou com uma pasta ruim, chega lida e diz onde cortou.

Sprint A-BIBLIOTECA-GRANDE-OU-COM-PASTA-RUIM-CHEGA-LIDA-01 (lado do Hefesto).

Medido em 29/11/2026, em ``censo_dos_lancadores.ler_por_processo`` com um leitor de mentira: a
saída que passava de 1 MiB (4168 jogos do RetroArch com ``.zip#`` dão 1 087 844 B) saía «não pôde
ser lida», sem um jogo, e a dúvida travava a limpeza do Proton; a lista de mais de 5000 jogos
fazia o mesmo; e o stderr ia para ``DEVNULL``, de modo que «o leitor saiu com o código 1» não
dizia por quê.

A cura, na origem (``_saida_do_leitor``, ``_jogos_do_prefixo``, ``ler_por_processo``): a saída
acima do teto volta cortada no teto e os jogos que vieram inteiros ficam, com o aviso «a lista veio
cortada» no erro (a biblioteca segue ``LIDO``, e a dúvida de que falta jogo continua valendo para
a limpeza do Proton); o leitor diz que cortou pelo ``cortada`` do objeto; a última linha do stderr,
sem caminho da ``HOME``, entra no motivo do código diferente de zero.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``_saida_do_leitor`` que volta ao corte duro (``None`` acima do teto) reprova os casos da saída
  grande e do objeto cortado;
- o ``_jogos_do_prefixo`` que devolve lista vazia reprova a saída grande;
- o ``stderr=DEVNULL`` de volta reprova o caso do stderr;
- o ``_ultima_linha_do_erro`` sem a máscara da ``HOME`` reprova o caso do caminho.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo


def _leitor(pasta: Path, corpo: str, prazo: float = 5.0) -> censo.LeitorPorProcesso:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "ler.py").write_text(corpo, encoding="utf-8")
    return censo.LeitorPorProcesso("emu", "Emu", (sys.executable, "-I", "ler.py"), pasta, prazo)


GRANDE = (
    "import json, sys\n"
    "jogos = [{'chave': f'j{i}', 'nome': f'Jogo {i}',\n"
    "          'caminho': '/roms/' + 'x' * 380 + f'{i}.iso'} for i in range(4000)]\n"
    "sys.stdout.write(json.dumps(jogos))\n"
)


def test_a_saida_acima_do_teto_chega_cortada_e_nao_ilegivel(tmp_path: Path) -> None:
    lida = censo.ler_por_processo(_leitor(tmp_path, GRANDE), bwrap=False)
    assert lida.estado == censo.LIDO, lida.erros
    assert 1000 < len(lida.jogos) < 4000
    assert lida.erros[0].startswith("a lista veio cortada")
    assert not lida.resumo.startswith("A biblioteca está aqui e não pôde ser lida")
    assert censo._lida_inteira(lida) is False, "o corte tem de seguir como dúvida da limpeza"
    assert all(j.nome == f"Jogo {j.chave[1:]}" and j.caminho is not None and
               j.caminho.name.endswith(".iso") for j in lida.jogos), "jogo partido no corte"


def test_o_objeto_grande_corta_os_jogos_e_perde_as_pastas(tmp_path: Path) -> None:
    corpo = GRANDE.replace("sys.stdout.write(json.dumps(jogos))",
                           "sys.stdout.write(json.dumps({'jogos': jogos, 'pastas': ['/roms']}))")
    lida = censo.ler_por_processo(_leitor(tmp_path, corpo), bwrap=False)
    assert lida.estado == censo.LIDO and len(lida.jogos) > 1000
    assert lida.erros[0].startswith("a lista veio cortada")


def test_a_saida_so_de_espacos_continua_ilegivel(tmp_path: Path) -> None:
    corpo = "import sys\nsys.stdout.write('[' + ' ' * (2 << 20) + ']')\n"
    lida = censo.ler_por_processo(_leitor(tmp_path, corpo), bwrap=False)
    assert lida.estado == censo.ILEGIVEL and "cabe" in lida.erros[0]


def test_o_leitor_que_diz_que_cortou_chega_lido_com_o_aviso(tmp_path: Path) -> None:
    corpo = ("import json\nprint(json.dumps({'jogos': [{'chave': 'a', 'nome': 'A'}],"
             " 'cortada': 'o leitor parou em 200000 arquivos'}))\n")
    lida = censo.ler_por_processo(_leitor(tmp_path, corpo), bwrap=False)
    assert lida.estado == censo.LIDO and [j.chave for j in lida.jogos] == ["a"]
    assert lida.erros == ["a lista veio cortada: o leitor parou em 200000 arquivos"]
    assert censo._lida_inteira(lida) is False


def test_o_cortada_sem_motivo_diz_a_frase_curta(tmp_path: Path) -> None:
    corpo = ("import json\nprint(json.dumps({'jogos': [{'chave': 'a', 'nome': 'A'}],"
             " 'cortada': True}))\n")
    lida = censo.ler_por_processo(_leitor(tmp_path, corpo), bwrap=False)
    assert lida.erros == ["a lista veio cortada: o leitor parou antes de listar tudo"]


def test_o_cortada_torto_nao_vira_aviso(tmp_path: Path) -> None:
    corpo = ("import json\nprint(json.dumps({'jogos': [{'chave': 'a', 'nome': 'A'}],"
             " 'cortada': 7}))\n")
    lida = censo.ler_por_processo(_leitor(tmp_path, corpo), bwrap=False)
    assert lida.estado == censo.LIDO and lida.erros == []


def test_a_lista_de_mais_de_5000_jogos_chega_cortada_nos_5000(tmp_path: Path) -> None:
    corpo = ("import json, sys\n"
             "sys.stdout.write(json.dumps([{'chave': f'j{i}', 'nome': f'J{i}'}\n"
             "                             for i in range(5300)]))\n")
    lida = censo.ler_por_processo(_leitor(tmp_path, corpo), bwrap=False)
    assert lida.estado == censo.LIDO and len(lida.jogos) == censo.JOGOS_MAXIMOS_DO_LEITOR
    assert lida.erros[0] == "a lista veio cortada: o leitor passou de 5000 jogos"


def test_o_codigo_diferente_de_zero_traz_a_ultima_linha_do_stderr_sem_a_home(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lar = tmp_path / "lar"
    lar.mkdir()
    monkeypatch.setenv("HOME", str(lar))
    corpo = ("import sys\nsys.stderr.write('Traceback (most recent call last):\\n')\n"
             "sys.stderr.write(\"PermissionError: [Errno 13] Permission denied: "
             f"'{lar}/roms'\\n\")\nsys.exit(1)\n")
    lida = censo.ler_por_processo(_leitor(tmp_path / "ext", corpo), bwrap=False)
    assert lida.estado == censo.ILEGIVEL
    assert lida.erros[0].startswith("o leitor saiu com o código 1 · PermissionError:")
    assert str(lar) not in lida.erros[0] and "'~'" in lida.erros[0]


def test_o_stderr_enorme_nao_trava_nem_entra_inteiro(tmp_path: Path) -> None:
    corpo = ("import sys\nsys.stderr.write('x' * (3 << 20) + '\\nfim do erro\\n')\nsys.exit(2)\n")
    lida = censo.ler_por_processo(_leitor(tmp_path, corpo, prazo=8.0), bwrap=False)
    assert lida.erros[0] == "o leitor saiu com o código 2 · fim do erro"


def test_o_stderr_de_um_leitor_que_deu_certo_nao_vira_erro(tmp_path: Path) -> None:
    corpo = ("import sys\nsys.stderr.write('aviso ' * 50000)\n"
             "print('[{\"chave\": \"a\", \"nome\": \"A\"}]')\n")
    lida = censo.ler_por_processo(_leitor(tmp_path, corpo), bwrap=False)
    assert lida.estado == censo.LIDO and lida.erros == []


def test_sem_stderr_o_codigo_segue_como_antes(tmp_path: Path) -> None:
    lida = censo.ler_por_processo(_leitor(tmp_path, "import sys\nsys.exit(3)\n"), bwrap=False)
    assert lida.erros == ["o leitor saiu com o código 3"]


def test_a_mascara_tira_todo_caminho_da_home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", "/home/pessoa")
    linha = censo._ultima_linha_do_erro(
        b"x\nErro em /home/pessoa/Jogos/Dolphin e em \"/home/pessoa/.config/a b\" fim\n")
    assert "/home/pessoa" not in linha and linha.startswith("Erro em ~ e em")


def test_o_prefixo_de_um_objeto_cortado_devolve_so_os_jogos_inteiros() -> None:
    dados = json.dumps({"jogos": [{"chave": "a", "nome": "A"}, {"chave": "b", "nome": "B"},
                                  {"chave": "c", "nome": "C"}], "pastas": ["/x"]}).encode()
    cortado = dados[:dados.index(b'"C"') + 1]
    jogos, _ = censo._jogos_do_prefixo(cortado)
    assert [j["chave"] for j in jogos] == ["a", "b"]
    assert censo._jogos_do_prefixo(b"") == ([], ())
    assert censo._jogos_do_prefixo(b'{"nada": 1}') == ([], ())
