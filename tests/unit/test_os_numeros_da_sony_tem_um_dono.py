"""A régua dos números da Sony e dos ajudantes copiados morde (13/10/2026).

Só a mordida mora aqui: árvore de mentira em `tmp_path`, com a catraca
`scripts/check_numeros_da_sony.py` e os dois leitores de cópia (`utils/texto_do_sysfs.py` e
`cli/cmd_native.py`) como modelo. As asserções sobre a árvore de verdade moram em
`test_os_numeros_da_sony_na_arvore.py`, que o portão `numeros-da-sony-na-arvore` roda quando
`src/` muda; o veredito da catraca na árvore é o do portão irmão `numeros-da-sony`.
"""
from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "hefesto_dualsense4unix"
SCRIPT = RAIZ / "scripts" / "check_numeros_da_sony.py"


def _carregar_catraca() -> Any:
    spec = importlib.util.spec_from_file_location("check_numeros_da_sony", SCRIPT)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


catraca = _carregar_catraca()


def _arvore(tmp_path: Path, **arquivos: str) -> Path:
    base = tmp_path / "src" / "hefesto_dualsense4unix"
    base.mkdir(parents=True)
    for nome, texto in arquivos.items():
        (base / f"{nome}.py").write_text(texto, encoding="utf-8")
    return tmp_path


def test_o_literal_fora_do_dono_sobe_a_contagem_e_reprova_acima_do_piso(tmp_path: Path) -> None:
    limpa = _arvore(tmp_path / "a", modulo="X = 1\n")
    assert catraca.main(["--raiz", str(limpa), "--piso", "0", "--piso-do-texto", "0"]) == 0

    suja = _arvore(tmp_path / "b", modulo="VID = 0x0CE6\nOUTRO = (0x054c, 0x0df2)\n")
    assert len(catraca.linhas_com_o_literal(suja)) == 2
    assert catraca.main(["--raiz", str(suja), "--piso", "1", "--piso-do-texto", "0"]) == 1
    assert catraca.main(["--raiz", str(suja), "--piso", "2", "--piso-do-texto", "0"]) == 0


@pytest.mark.parametrize(
    "literal", ["0x054c", "0x054C", "0x0ce6", "0x0CE6", "0x0df2", "0x0DF2"]
)
def test_cada_literal_conta_sozinho_nas_duas_caixas(tmp_path: Path, literal: str) -> None:
    raiz = _arvore(tmp_path, modulo=f"NUMERO = {literal}\n")

    assert catraca.linhas_com_o_literal(raiz) == [("src/hefesto_dualsense4unix/modulo.py", 1)]


def test_o_dono_nao_conta_contra_si_mesmo(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path)
    pasta = raiz / "src" / "hefesto_dualsense4unix" / "core"
    pasta.mkdir()
    (pasta / "numeros_da_sony.py").write_text("VENDOR_SONY = 0x054C\n", encoding="utf-8")

    assert catraca.linhas_com_o_literal(raiz) == []


def test_piso_folgado_tambem_reprova_porque_a_catraca_so_desce(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _arvore(tmp_path, modulo="VID = 0x0CE6\n")

    assert catraca.main(["--raiz", str(raiz), "--piso", "5", "--piso-do-texto", "0"]) == 1
    assert "Baixe PISO para 1" in capsys.readouterr().out


def test_a_forma_em_texto_conta_na_segunda_catraca_e_a_docstring_e_o_comentario_nao(
    tmp_path: Path,
) -> None:
    raiz = _arvore(
        tmp_path,
        modulo=(
            '"""O 054c:0ce6 da docstring não conta."""\n'
            "# 057e no comentário também não\n"
            'VID = "054c"\n'
            'QUIRK = "054c:0ce6:gn"\n'
            'PREFIXO = "02fe"\n'
            'PHYS = "hefesto-vpad"\n'
            "XBOX = (0x045E, 0x028E)\n"
            "ANO = 2009\n"
        ),
    )

    achados = catraca.linhas_com_a_forma_em_texto(raiz)
    assert [numero for _, numero in achados] == [3, 4, 5, 6, 7]
    assert catraca.main(["--raiz", str(raiz), "--piso", "0", "--piso-do-texto", "4"]) == 1
    assert catraca.main(["--raiz", str(raiz), "--piso", "0", "--piso-do-texto", "5"]) == 0


def test_o_prefixo_do_pad_conta_com_dois_pontos_e_a_frente_de_um_endereco(tmp_path: Path) -> None:
    raiz = _arvore(
        tmp_path,
        modulo=(
            'MAC = "02:fe"\nCHAVE = "02fe0000000"\n'
            'FAIXA = ("aabbcc", "02fe00")\nOUTRO = "a02fe"\n'
        ),
    )

    assert [numero for _, numero in catraca.linhas_com_a_forma_em_texto(raiz)] == [1, 2, 3]


def test_o_inteiro_da_sony_fica_com_a_primeira_catraca_so(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path, modulo="VID = 0x054C\nPID = 0x2009\n")

    assert len(catraca.linhas_com_o_literal(raiz)) == 1
    arquivo = "src/hefesto_dualsense4unix/modulo.py"
    assert catraca.linhas_com_a_forma_em_texto(raiz) == [(arquivo, 2)]


def test_piso_folgado_do_texto_reprova_e_pede_para_baixar(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _arvore(tmp_path, modulo='VID = "054c"\n')

    assert catraca.main(["--raiz", str(raiz), "--piso", "0", "--piso-do-texto", "3"]) == 1
    assert "Baixe PISO_DO_TEXTO para 1" in capsys.readouterr().out


def test_sem_src_a_catraca_diz_nao_medido(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert catraca.main(["--raiz", str(tmp_path)]) == 1
    assert capsys.readouterr().out.startswith("NÃO MEDIDO")


def _corpo_do_leitor_unico() -> str:
    arvore = ast.parse((SRC / "utils" / "texto_do_sysfs.py").read_text(encoding="utf-8"))
    funcao = next(
        n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name == "ler_texto"
    )
    return ast.dump(ast.Module(body=funcao.body[1:], type_ignores=[]))


def _copias_do_leitor(raiz: Path) -> list[str]:
    """Toda função de `src` (fora do dono) cujo corpo é, inteiro, o do leitor único."""
    alvo = _corpo_do_leitor_unico()
    achadas: list[str] = []
    for arquivo in sorted(raiz.rglob("*.py")):
        if arquivo.name == "texto_do_sysfs.py":
            continue
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if not isinstance(no, ast.FunctionDef) or not no.body:
                continue
            corpo = no.body[1:] if ast.get_docstring(no) is not None else no.body
            if ast.dump(ast.Module(body=corpo, type_ignores=[])) == alvo:
                achadas.append(f"{arquivo.relative_to(raiz).as_posix()}::{no.name}")
    return achadas


def test_a_regua_de_copia_acha_a_copia_que_voltou(tmp_path: Path) -> None:
    pasta = tmp_path / "integrations"
    pasta.mkdir()
    (pasta / "volta.py").write_text(
        'def _ler_texto(caminho: str) -> str:\n'
        '    """Lê um arquivo."""\n'
        '    try:\n'
        '        with open(caminho, encoding="utf-8", errors="replace") as arquivo:\n'
        '            return arquivo.read()\n'
        '    except OSError:\n'
        '        return ""\n',
        encoding="utf-8",
    )

    assert _copias_do_leitor(tmp_path) == ["integrations/volta.py::_ler_texto"]


COPIAS_DA_CHAMADA = {
    "cli/cmd_native.py::_call_sync": "é de outra sprint: migra quando o `cmd_native` mudar",
    "cli/cmd_lightbar_reset.py::cmd_lightbar_reset": "é de outra sprint: migra com o módulo",
    "cli/cmd_lightbar_reset.py::cmd_player_leds": "é de outra sprint: migra com o módulo",
}


def _sai_com_o_servico_parado(no: ast.AST) -> bool:
    return any(
        isinstance(x, ast.Raise)
        and isinstance(x.exc, ast.Call)
        and any(
            kw.arg == "code" and isinstance(kw.value, ast.Constant) and kw.value.value == 3
            for kw in x.exc.keywords
        )
        for x in ast.walk(no)
    )


def _chama_o_ipc_direto(no: ast.AST) -> bool:
    return any(
        isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "_run_call"
        for x in ast.walk(no)
    )


def _copias_da_chamada(pasta: Path) -> set[str]:
    """As funções de `cli/`, fora dos donos, que chamam o IPC e saem com o rc do serviço parado."""
    achados: set[str] = set()
    for arquivo in sorted(pasta.glob("*.py")):
        if arquivo.name in ("chamada_ao_daemon.py", "chamada_ao_servico.py"):
            continue
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if isinstance(no, ast.FunctionDef) and _chama_o_ipc_direto(no) \
                    and _sai_com_o_servico_parado(no):
                achados.add(f"cli/{arquivo.name}::{no.name}")
    return achados


def test_a_regua_da_chamada_acha_a_copia_que_voltou(tmp_path: Path) -> None:
    corpo = (SRC / "cli" / "cmd_native.py").read_text(encoding="utf-8")
    (tmp_path / "cmd_novo.py").write_text(corpo, encoding="utf-8")

    assert "cli/cmd_novo.py::_call_sync" in _copias_da_chamada(tmp_path)


def _entradas_do_portao() -> dict[str, tuple[str, set[str]]]:
    """``{id: (runner, entrada)}`` de cada portão, lido da tabela crua do `portoes.sh --listar`."""
    saida = subprocess.run(
        ["bash", str(RAIZ / "scripts" / "portoes.sh"), "--listar"],
        capture_output=True, text=True, check=True, cwd=RAIZ,
    ).stdout
    tabela: dict[str, tuple[str, set[str]]] = {}
    for linha in saida.splitlines():
        campos = linha.split("|")
        if campos[0] == "PORTAO" and len(campos) >= 6:
            tabela[campos[2]] = (campos[3], set(campos[5].split()))
    return tabela


def test_a_mordida_so_relê_pelo_que_lê_e_a_asserção_da_árvore_tem_portão_de_src() -> None:
    """Nenhuma asserção sai da mordida sem portão que a carregue: a mordida não lê `src/**`, e o
    portão `numeros-da-sony-na-arvore` (pytest, entrada `src/**`) roda o que lê a árvore."""
    tabela = _entradas_do_portao()
    _, mordida = tabela["numeros-da-sony-morde"]
    assert "src/**" not in mordida and "scripts/**" not in mordida, mordida
    assert "scripts/check_numeros_da_sony.py" in mordida
    runner, na_arvore = tabela["numeros-da-sony-na-arvore"]
    assert runner == "pytest" and "src/**" in na_arvore, (runner, na_arvore)
    assert "numeros-da-sony" in tabela, "o veredito da catraca na árvore é do portão irmão"
