"""O nome do botão, a frase do gatilho e a palavra do transporte têm UM dono (01/12/2026).

Dono do botão: a coluna `nome` de `docs/data/pecas-do-dualsense.csv`. Dono da frase e do rótulo
do modo: `trigger_specs.PRESETS`. Dono da palavra do transporte: `core/controller`. O portão
`scripts/check_textos_de_um_dono.py` reprova a cópia; aqui, a mordida numa árvore de mentira e a
prova de que cada superfície lê o dono.
"""
from __future__ import annotations

import csv
import importlib.util
import io
import sys
from pathlib import Path
from typing import Any


RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "check_textos_de_um_dono.py"


def _carregar() -> Any:
    spec = importlib.util.spec_from_file_location("check_textos_de_um_dono", SCRIPT)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


portao = _carregar()

CABECALHO = "conceito,dono,padrao_de_copia\n"
PACOTE = "src/hefesto_dualsense4unix"
PECAS = (
    "id,nome,tipo\n"
    "cross,Cruz,botao\n"
    "circle,Círculo,botao\n"
    "dpad_up,D-pad cima,botao\n"
    "stick_l,Analógico esquerdo,eixo\n"
)
SPECS = (
    "class T:\n"
    "    def __init__(self, **k): ...\n"
    "PRESETS = (T(description='Peso firme a partir do ponto escolhido, sem estalo.'),)\n"
)
def _registro() -> str:
    saida = io.StringIO()
    escritor = csv.writer(saida, lineterminator="\n")
    escritor.writerow(["conceito", "dono", "padrao_de_copia"])
    escritor.writerow(
        ["texto.botao", "docs/data/pecas-do-dualsense.csv", r"[\"'](X \(Cruz\))[\"']"])
    escritor.writerow(
        ["texto.transporte", f"{PACOTE}/core/controller.py",
         r"[\"']bt[\"']\s*:\s*[\"']radio[\"']"])
    return saida.getvalue()


def _arvore(tmp_path: Path, **modulos: str) -> Path:
    pacote = tmp_path / PACOTE
    (pacote / "app" / "actions").mkdir(parents=True)
    (pacote / "core").mkdir(parents=True)
    (pacote / "app" / "actions" / "trigger_specs.py").write_text(SPECS, encoding="utf-8")
    (pacote / "core" / "controller.py").write_text("X = 1\n", encoding="utf-8")
    for nome, texto in modulos.items():
        (pacote / f"{nome}.py").write_text(texto, encoding="utf-8")
    (tmp_path / "docs" / "data").mkdir(parents=True)
    (tmp_path / "docs" / "data" / "donos.csv").write_text(_registro(), encoding="utf-8")
    (tmp_path / "docs" / "data" / "pecas-do-dualsense.csv").write_text(PECAS, encoding="utf-8")
    return tmp_path


def test_a_arvore_limpa_passa(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path, tela='ROTULO = "Cruz"\nOUTRO = ("Círculo",)\n')
    assert portao.main(["--raiz", str(raiz)]) == 0


def test_a_tabela_com_dois_nomes_de_botao_reprova(tmp_path: Path, capsys: Any) -> None:
    raiz = _arvore(tmp_path, tela='NOMES = {"cross": "Cruz", "circle": "Círculo"}\n')
    assert portao.main(["--raiz", str(raiz)]) == 1
    assert "tela.py:1" in capsys.readouterr().out


def test_a_tabela_aninhada_conta_como_uma_so(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path, tela='CHIPS = (("a", "Cruz", ("a",)), ("b", "D-pad cima", ("b",)))\n')
    assert portao.main(["--raiz", str(raiz)]) == 1


def test_a_frase_do_gatilho_fora_do_spec_reprova(tmp_path: Path, capsys: Any) -> None:
    raiz = _arvore(tmp_path, tela='DICA = "Peso firme a partir do ponto escolhido, sem estalo."\n')
    assert portao.main(["--raiz", str(raiz)]) == 1
    assert "trigger_specs.PRESETS" in capsys.readouterr().out


def test_a_forma_de_copia_declarada_reprova(tmp_path: Path, capsys: Any) -> None:
    raiz = _arvore(tmp_path, tela='ROTULO = "X (Cruz)"\n', fio='PALAVRA = {"bt": "radio"}\n')
    assert portao.main(["--raiz", str(raiz)]) == 1
    saida = capsys.readouterr().out
    assert "texto.botao" in saida and "texto.transporte" in saida


def test_sem_registro_ou_sem_linha_texto_nao_e_verde(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path / "a")
    (raiz / "docs" / "data" / "donos.csv").unlink()
    assert portao.main(["--raiz", str(raiz)]) == 1
    outra = _arvore(tmp_path / "b")
    (outra / "docs" / "data" / "donos.csv").write_text(
        CABECALHO + "gatilho.limiar,x.py,x\n", encoding="utf-8")
    assert portao.main(["--raiz", str(outra)]) == 1


def test_a_arvore_de_verdade_passa_e_guarda_os_tres_conceitos() -> None:
    with (RAIZ / "docs/data/donos.csv").open(encoding="utf-8", newline="") as arq:
        conceitos = {linha["conceito"] for linha in csv.DictReader(arq)}
    assert {"texto.nome_do_botao", "texto.frase_do_modo_de_gatilho",
            "texto.palavra_do_transporte"} <= conceitos
    assert portao.main([]) == 0
