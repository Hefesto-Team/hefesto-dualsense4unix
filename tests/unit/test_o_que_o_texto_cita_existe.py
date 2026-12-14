from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _carregar(nome: str):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / "scripts" / f"{nome}.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    spec.loader.exec_module(modulo)
    return modulo


tela_citada = _carregar("check_a_tela_citada_existe")

BARRA = ('<a class="aba ativa" href="01-jogar.html">Jogar</a>'
         '<a class="aba" href="09-sistema.html">Sistema</a>')


def _arvore(tmp_path: Path, arquivos: dict[str, str]) -> Path:
    paginas = tmp_path / tela_citada.INTERFACE / "paginas"
    paginas.mkdir(parents=True)
    (paginas / "01-jogar.html").write_text(
        BARRA + '<button aria-label="Guardar tudo">Salvar perfil</button>', encoding="utf-8")
    for nome, texto in arquivos.items():
        destino = tmp_path / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    return tmp_path


def test_o_texto_que_cita_o_que_a_tela_tem_passa(tmp_path: Path) -> None:
    arquivos = {
        "docs/usage/abas.md": "Abra a aba Sistema e clique em **Salvar perfil** ou em **Guardar tudo**.\n",
        "src/pacote/servico.py": 'AVISO = "na aba Jogar, use «Salvar perfil»"\n',
    }
    assert tela_citada.achados(_arvore(tmp_path, arquivos), sorted(arquivos)) == []


def test_a_aba_e_o_botao_que_sairam_da_tela_sao_acusados(tmp_path: Path) -> None:
    arquivos = {
        "docs/usage/abas.md": "Clique em **Apagar tudo**.\n",
        "src/pacote/servico.py": 'AVISO = "veja a aba Configurações e o botão «Corrigir tudo»"\n',
    }
    assert tela_citada.achados(_arvore(tmp_path, arquivos), sorted(arquivos)) == [
        "docs/usage/abas.md:1: «Apagar tudo» não está na tela",
        "src/pacote/servico.py:1: aba «Configurações» não está na barra",
        "src/pacote/servico.py:1: «Corrigir tudo» não está na tela",
    ]
