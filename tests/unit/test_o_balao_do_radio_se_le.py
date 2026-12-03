"""O rótulo da pista do rádio vizinho se lê: fundo da faixa e uma palavra ao lado do ícone."""

from __future__ import annotations

import pathlib
import re


from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

RAIZ = pathlib.Path(__file__).resolve().parents[2]
PAGINAS = (
    RAIZ / "mockup/08-conexoes.html",
    RAIZ / "src/hefesto_dualsense4unix/interface/paginas/08-conexoes.html",
)


def _palavras(vizinhos: list[dict[str, str]]) -> list[str]:
    cena = {"lugares": [{"id": "L1", "nome": "Sala"}], "aparelhos": [], "vizinhos": vizinhos}
    html = a08.html_dos_canais(cena)
    botoes = re.findall(r'<button class="rotulo vizinho".*?</button>', html)
    return [re.search(r'aria-label="([^"]*)"', b).group(1) for b in botoes]


def test_todo_rotulo_diz_uma_palavra() -> None:
    vizinhos = [
        {"id": "v1", "tipo": "", "nome": "", "sugestao": "mouse", "sugestao_tipo": "mouse"},
        {"id": "v2", "tipo": "", "nome": "", "sugestao": "", "sugestao_tipo": ""},
        {"id": "v3", "tipo": "teclado", "nome": "Teclado da sala", "sugestao": ""},
    ]
    assert _palavras(vizinhos) == ["Mouse?", "Não identificado", "Teclado da sala"], (
        "o rádio sem nome vira linha (D-0212-O-RADIO-SEM-NOME-VIRA-LINHA-E-GANHA-O-DESCOBRIR)")


def test_o_rotulo_que_e_botao_nao_herda_o_fundo_do_sistema() -> None:
    for pagina in PAGINAS:
        css = pagina.read_text(encoding="utf-8")
        assert re.search(r"\.radio button\.rotulo\{background:transparent", css), pagina
