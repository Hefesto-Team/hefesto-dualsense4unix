"""O pulo da suíte tem censo e a sonda do WebKit não esconde falha.

O-PULO-DA-SUITE-TEM-CENSO-E-A-SONDA-NAO-ESCONDE-FALHA-01. O `rodar-a-suite.sh` passa `-rs` e grava o
`pulados.txt`; o `scripts/check_pulos_esperados.py` confere cada pulo contra
`docs/data/pulos-esperados.csv` (o teste, a razão e a falta que a justifica); o
`a_sonda_do_webkit_subiu` do `conftest.py` só pula quando a máquina não tem tela e reprova em
qualquer outro rc do filho.

Prova da D-2911-O-PULO-DA-SUITE-TEM-CENSO-E-A-SONDA-NAO-ESCONDE-FALHA.

A MORDIDA: com o `raise` no começo da sonda de um dos dez arquivos, sob `xvfb-run -a`, o pulo era
«o WebKit não subiu na tela de mentira» e o teste saía `skipped`; com o ajudante sai `failed`.
Tire do `conferir_a_arvore` o casamento com o censo e o teste da razão nova passa a aprovar.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from tests import conftest as c

RAIZ = Path(__file__).resolve().parents[2]
SUITE = RAIZ / "scripts" / "rodar-a-suite.sh"
PORTOES = RAIZ / "scripts" / "portoes.sh"
CENSO = RAIZ / "docs" / "data" / "pulos-esperados.csv"

_DEZ = (
    "test_a_barra_do_livre_acompanha_a_extensao_que_cai",
    "test_a_experimental_maximizada_nao_quebra",
    "test_a_linha_sem_aparelho_fica_a_direita_do_parear",
    "test_o_aparelho_da_extensao_diz_os_controles_dele",
    "test_o_cartao_da_extensao_nao_abre_painel",
    "test_o_css_do_mod_sobrevive_e_a_recusa_fala_uma_vez",
    "test_o_tema_aceita_o_css_de_quem_usa",
    "test_o_tema_liga_sem_reabrir_a_janela",
    "test_os_cartoes_dos_lancadores_nao_esticam",
    "test_os_lancadores_nao_saem_da_tela_com_as_extensoes",
)


def _censo() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "check_pulos_esperados", RAIZ / "scripts" / "check_pulos_esperados.py"
    )
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _filho(rc: int, stderr: str = "boom") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], rc, stdout="", stderr=stderr)


def _desfecho(filho: subprocess.CompletedProcess[str]) -> tuple[str, str]:
    try:
        c.a_sonda_do_webkit_subiu(filho)
    except pytest.skip.Exception as erro:
        return "pulou", str(erro)
    except pytest.fail.Exception as erro:
        return "reprovou", str(erro)
    return "voltou", ""


def _ambiente(
    monkeypatch: pytest.MonkeyPatch, *, tela: bool, gi: bool, xvfb: bool, exige: bool
) -> None:
    for nome in ("DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(nome, raising=False)
    if tela:
        monkeypatch.setenv("DISPLAY", ":99")
    monkeypatch.setattr(c, "GI_REAL_DISPONIVEL", gi)
    monkeypatch.setattr(c, "EXIGE_GTK_REAL", exige)
    monkeypatch.setattr(shutil, "which", lambda nome: "/usr/bin/Xvfb" if xvfb else None)


def test_o_filho_que_sobe_nao_pula_nem_reprova(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prova da D-2911-O-PULO-DA-SUITE-TEM-CENSO-E-A-SONDA-NAO-ESCONDE-FALHA."""
    _ambiente(monkeypatch, tela=False, gi=False, xvfb=False, exige=True)
    assert _desfecho(_filho(0)) == ("voltou", "")


def test_a_sonda_que_cai_numa_maquina_com_tela_reprova_com_o_stderr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ambiente(monkeypatch, tela=True, gi=True, xvfb=True, exige=False)
    desfecho, texto = _desfecho(_filho(1, "Traceback\nImportError: x"))
    assert desfecho == "reprovou" and "rc=1" in texto and "ImportError: x" in texto, texto


@pytest.mark.parametrize(
    ("tela", "gi", "xvfb", "razao"),
    [
        (False, True, True, c.MOTIVO_SEM_SERVIDOR_GRAFICO),
        (True, True, False, c.MOTIVO_SEM_XVFB),
        (True, False, True, c._MOTIVO_SEM_GI),
    ],
    ids=["sem-servidor-grafico", "sem-xvfb", "sem-gi"],
)
def test_so_a_falta_de_tela_ou_de_gtk_pula_e_pula_com_a_razao_do_censo(
    monkeypatch: pytest.MonkeyPatch, tela: bool, gi: bool, xvfb: bool, razao: str
) -> None:
    _ambiente(monkeypatch, tela=tela, gi=gi, xvfb=xvfb, exige=False)
    assert _desfecho(_filho(1)) == ("pulou", razao)
    linhas, erros = _censo().ler_o_censo()
    assert erros == [] and any(linha.casa("tests/unit/x.py", razao) for linha in linhas)


def test_sob_exige_gtk_real_ate_a_falta_de_tela_reprova(monkeypatch: pytest.MonkeyPatch) -> None:
    _ambiente(monkeypatch, tela=False, gi=True, xvfb=True, exige=True)
    desfecho, texto = _desfecho(_filho(1))
    assert desfecho == "reprovou" and "HEFESTO_EXIGE_GTK_REAL=1" in texto, texto


def test_os_dez_arquivos_passam_pelo_ajudante_e_nenhum_pula_pelo_rc() -> None:
    for nome in _DEZ:
        fonte = (RAIZ / "tests" / "unit" / f"{nome}.py").read_text(encoding="utf-8")
        assert "a_sonda_do_webkit_subiu(filho)" in fonte, nome
        assert "o WebKit não subiu na tela de mentira" not in fonte, nome
        assert "if filho.returncode != 0" not in fonte, nome


def test_a_arvore_inteira_esta_no_censo() -> None:
    saida = subprocess.run(
        [sys.executable, str(RAIZ / "scripts" / "check_pulos_esperados.py")],
        capture_output=True,
        text=True,
        cwd=RAIZ,
    )
    assert saida.returncode == 0, saida.stdout + saida.stderr


def _arvore(tmp_path: Path, teste: str, censo: str) -> Path:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text(teste, encoding="utf-8")
    (tmp_path / "docs" / "data").mkdir(parents=True)
    (tmp_path / "docs" / "data" / "pulos-esperados.csv").write_text(censo, encoding="utf-8")
    return tmp_path


def _rodar(raiz: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(RAIZ / "scripts" / "check_pulos_esperados.py"),
            "--raiz",
            str(raiz),
            *args,
        ],
        capture_output=True,
        text=True,
    )


_CABECALHO = "teste,razão,ambiente\n"
_PULA = "import pytest\n\n\ndef test_a():\n    pytest.skip('algo novo e sem dono')\n"


def test_o_pulo_novo_sem_linha_no_censo_reprova_e_com_a_linha_passa(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path, _PULA, _CABECALHO + "tests/**,sem o aparelho,sem-aparelho\n")
    sem = _rodar(raiz)
    assert sem.returncode == 1 and "algo novo e sem dono" in sem.stdout, sem.stdout
    (tmp_path / "b").mkdir()
    raiz = _arvore(tmp_path / "b", _PULA, _CABECALHO + "tests/**,algo novo,sem-ferramenta\n")
    com = _rodar(raiz)
    assert com.returncode == 0, com.stdout


def test_o_censo_proibe_o_pulo_que_esconde_o_rc_do_filho(tmp_path: Path) -> None:
    teste = (
        "import pytest\n\n\ndef test_a():\n"
        "    pytest.skip(f'o WebKit não subiu na tela de mentira: {1}')\n"
    )
    raiz = _arvore(tmp_path, teste, CENSO.read_text(encoding="utf-8"))
    saida = _rodar(raiz)
    assert saida.returncode == 1 and "proibido" in saida.stdout, saida.stdout


@pytest.mark.parametrize(
    "razao",
    ["'sem explicação'", "f'{1} caiu'", "f'a sonda de locale não subiu: {1}'"],
    ids=["sem-qualquer-coisa", "so-interpolacao", "sonda-que-cai"],
)
def test_o_censo_de_verdade_nao_tem_linha_que_aceita_qualquer_pulo(
    tmp_path: Path, razao: str
) -> None:
    teste = f"import pytest\n\n\ndef test_a():\n    pytest.skip({razao})\n"
    raiz = _arvore(tmp_path, teste, CENSO.read_text(encoding="utf-8"))
    saida = _rodar(raiz)
    assert saida.returncode == 1 and "fora do censo" in saida.stdout, saida.stdout


def test_a_sonda_de_locale_da_barra_passa_pelo_ajudante() -> None:
    fonte = (RAIZ / "tests" / "unit" / "test_a_barra_diz_o_estado_da_janela.py").read_text(
        encoding="utf-8"
    )
    assert "a_sonda_do_webkit_subiu(filho)" in fonte
    assert "if filho.returncode != 0" not in fonte


def test_linha_do_censo_sem_arquivo_ou_com_ambiente_desconhecido_reprova(tmp_path: Path) -> None:
    raiz = _arvore(
        tmp_path,
        _PULA,
        _CABECALHO + "tests/**,algo novo,sem-ferramenta\ntests/nao_existe/**,x,sem-ferramenta\n"
        "tests/**,y,inventado\n",
    )
    saida = _rodar(raiz)
    assert saida.returncode == 1
    assert (
        "nenhum arquivo casa" in saida.stdout and "ambiente «inventado» não existe" in saida.stdout
    )


def _corrida(tmp_path: Path, linha: str) -> Path:
    arquivo = tmp_path / "pulados.txt"
    arquivo.write_text(linha + "\n", encoding="utf-8")
    return arquivo


def test_a_corrida_com_pulo_fora_do_censo_reprova(tmp_path: Path) -> None:
    saida = _rodar(
        RAIZ, "--corrida", str(_corrida(tmp_path, "SKIPPED [1] tests/unit/x.py:3: teste instável"))
    )
    assert saida.returncode == 1 and "fora do censo" in saida.stdout, saida.stdout


def test_a_corrida_que_pulou_por_falta_que_a_maquina_nao_tem_reprova(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    censo = _censo()
    linhas, _ = censo.ler_o_censo()
    pulo = f"SKIPPED [2] tests/unit/x.py:3: {c.MOTIVO_SEM_SERVIDOR_GRAFICO}"
    arquivo = _corrida(tmp_path, pulo)
    texto = arquivo.read_text(encoding="utf-8")
    monkeypatch.setenv("DISPLAY", ":99")
    faltas, total = censo.conferir_a_corrida(texto, linhas)
    assert total == 2 and len(faltas) == 1 and "sem-tela" in faltas[0], faltas
    monkeypatch.delenv("DISPLAY")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert censo.conferir_a_corrida(texto, linhas) == ([], 2)


def test_sem_ser_root_o_pulo_por_root_reprova(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    censo = _censo()
    linhas, _ = censo.ler_o_censo()
    texto = "SKIPPED [1] tests/unit/x.py:3: como root o chmod não fecha nada\n"
    monkeypatch.setattr(censo.os, "geteuid", lambda: 1000)
    assert len(censo.conferir_a_corrida(texto, linhas)[0]) == 1
    monkeypatch.setattr(censo.os, "geteuid", lambda: 0)
    assert censo.conferir_a_corrida(texto, linhas)[0] == []


def test_o_insumo_fora_do_repositorio_pula_com_a_razao(tmp_path: Path) -> None:
    ausente = tmp_path / "gancho" / "texto-enxuto.py"
    motivo = c.motivo_do_pulo(str(ausente), raiz=RAIZ)
    assert motivo is not None and "vive fora do repositório" in motivo
    ausente.parent.mkdir()
    ausente.write_text("x", encoding="utf-8")
    assert c.motivo_do_pulo(str(ausente), raiz=RAIZ) is None


def test_o_teste_do_gancho_exige_o_insumo_pela_marca() -> None:
    fonte = (RAIZ / "tests" / "unit" / "test_o_texto_enxuto_se_corrige_no_ato.py").read_text(
        encoding="utf-8"
    )
    assert "insumo_fora_do_git(str(GANCHO_DA_ESCRITA))" in fonte
    assert "insumo_fora_do_git(str(FRAGMENTO))" in fonte
    assert "o gancho vive fora do git" not in fonte


def test_a_suite_grava_o_pulados_e_reprova_o_pulo_fora_do_censo(tmp_path: Path) -> None:
    teste = tmp_path / "test_pulo_a.py"
    teste.write_text(
        "import pytest\n\n\ndef test_pula():\n    pytest.skip('teste instável sem explicação')\n",
        encoding="utf-8",
    )
    lista = tmp_path / "lista.txt"
    lista.write_text(f"{teste}\n", encoding="utf-8")
    saida = tmp_path / "saida"
    ambiente = dict(os.environ, SAIDA=str(saida), HEFESTO_PY=sys.executable, TMPDIR=str(tmp_path))
    ambiente.pop("PYTEST_ADDOPTS", None)
    r = subprocess.run(
        ["bash", str(SUITE), "--lote", str(lista)],
        capture_output=True,
        text=True,
        cwd=RAIZ,
        env=ambiente,
        timeout=300,
    )
    assert r.returncode == 1, r.stdout + r.stderr
    assert "SKIPPED [1]" in (saida / "pulados.txt").read_text(encoding="utf-8")
    assert "pulo fora do censo" in r.stdout and "teste instável sem explicação" in r.stdout


def test_o_portao_roda_o_censo_e_o_pytest_dos_portoes_pede_o_motivo() -> None:
    fonte = PORTOES.read_text(encoding="utf-8")
    assert "rapido|pulos-esperados|py|scripts/check_pulos_esperados.py" in fonte
    assert "-m pytest -q -rs -p no:cacheprovider" in fonte
    assert 'check_pulos_esperados.py" --corrida' in fonte
    assert re.search(r"-q -r[a-zA-Z]*s[a-zA-Z]* -p no:cacheprovider",
                     SUITE.read_text(encoding="utf-8"))
