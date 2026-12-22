from __future__ import annotations

import contextlib
import csv
import importlib.util
import json
import re
import signal
import subprocess
import sys
from pathlib import Path
import os
import time
import asyncio
from collections.abc import Iterable
from typing import Any
import pytest
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
from hefesto_dualsense4unix.integrations import a_acl_do_login
from hefesto_dualsense4unix.testing import FakeController
import gzip
import pwd
from hefesto_dualsense4unix.core import system_check
from hefesto_dualsense4unix.utils import i18n
from types import SimpleNamespace
import re


RAIZ = Path(__file__).resolve().parents[2]


CSV = RAIZ / "docs" / "data" / "mapa-da-suite.csv"


TETO_DE_ARQUIVOS = 40


def _roteiro(nome):
    molde = importlib.util.spec_from_file_location(nome, RAIZ / "scripts" / f"{nome}.py")
    modulo = importlib.util.module_from_spec(molde)
    molde.loader.exec_module(modulo)
    return modulo


MAPA = _roteiro("mapa_da_suite")


def _linhas():
    with CSV.open(encoding="utf-8", newline="") as aberto:
        return list(csv.DictReader(aberto))


def _arquivos_de_teste():
    return [a.relative_to(RAIZ).as_posix() for a in MAPA.arquivos_de_teste(RAIZ)]


def _das_areas():
    return {MAPA.arquivo_da_area(area): area for area in MAPA.NOMES_DAS_AREAS}


def test_as_areas_nao_passam_do_teto():
    assert len(MAPA.NOMES_DAS_AREAS) <= TETO_DE_ARQUIVOS
    assert len(set(MAPA.NOMES_DAS_AREAS)) == len(MAPA.NOMES_DAS_AREAS)


def test_arquivo_de_teste_novo_so_nasce_como_arquivo_de_area():
    conhecidos = {linha["arquivo"] for linha in _linhas()} | set(_das_areas())
    fora = [a for a in _arquivos_de_teste() if a not in conhecidos]
    assert not fora


def _trocadas():
    return {ficha.stem for ficha in (RAIZ / "tests" / "mordidas").glob("*.json")}


def test_a_area_trocada_nao_guarda_arquivo_antigo():
    vivos = set(_arquivos_de_teste())
    trocadas = _trocadas()
    sobrando = [
        linha["arquivo"] for linha in _linhas()
        if linha["area"] in trocadas and linha["arquivo"] in vivos
        and linha["arquivo"] != MAPA.arquivo_da_area(linha["area"])
    ]
    assert not sobrando


def test_o_mapa_so_aponta_para_area_que_existe():
    estranhas = {linha["area"] for linha in _linhas()} - {*MAPA.NOMES_DAS_AREAS, MAPA.A_DECIDIR}
    assert not estranhas


def test_o_classificador_decide_pelo_nome_pelos_imports_e_pela_mao(tmp_path):
    pacote = tmp_path / "src" / "hefesto_dualsense4unix"
    for modulo in ("integrations/bluez_dbus.py", "core/rumble.py", "profiles/loader.py"):
        (pacote / modulo).parent.mkdir(parents=True, exist_ok=True)
        (pacote / modulo).write_text("X = 1\n", encoding="utf-8")
    testes = tmp_path / "tests" / "unit"
    testes.mkdir(parents=True)
    (tmp_path / "docs" / "data").mkdir(parents=True)
    do_radio = "from hefesto_dualsense4unix.integrations import bluez_dbus\n\n\ndef test_um():\n    assert bluez_dbus.X\n"
    (testes / "test_a_08_qualquer_coisa.py").write_text(do_radio, encoding="utf-8")
    (testes / "test_quem_importa_decide.py").write_text(do_radio, encoding="utf-8")
    (testes / "test_sem_pista.py").write_text("def test_um():\n    assert True\n", encoding="utf-8")
    (testes / "test_resolvido.py").write_text("def test_um():\n    assert True\n", encoding="utf-8")
    (tmp_path / MAPA.A_MAO).write_text(
        "arquivo,area,porque\ntests/unit/test_resolvido.py,perfis,lido\n", encoding="utf-8")
    linhas = {linha["arquivo"].rsplit("/", 1)[-1]: linha
              for linha in csv.DictReader(MAPA.gerar(tmp_path).splitlines())}
    assert linhas["test_a_08_qualquer_coisa.py"]["area"] == "aba08-conexoes"
    assert linhas["test_quem_importa_decide.py"]["area"] == "radio"
    assert linhas["test_sem_pista.py"]["area"] == MAPA.A_DECIDIR
    assert (linhas["test_resolvido.py"]["area"], linhas["test_resolvido.py"]["origem"]) == ("perfis", "mao")
    assert linhas["test_quem_importa_decide.py"]["testes"] == "1"


TROCA = RAIZ / "scripts" / "troca_de_area.py"


RODADOR_DE_MENTIRA = """import sys
from pathlib import Path
alvo = Path("src/alvo.py").read_text(encoding="utf-8")
ruins = [a for a in sys.argv[1:]
         if any(linha not in alvo for linha in Path(a).read_text(encoding="utf-8").split())]
for a in ruins:
    print(f"FAILED {a}::test_um - assert")
sys.exit(1 if ruins else 0)
"""


def _arvore_de_mentira(tmp_path, novo="cura_a", mordidas=None, nao_mordem=()):
    raiz = tmp_path / "arvore"
    for pasta in ("src", "tests/unit", "tests/mordidas", "docs/data", "ferramenta"):
        (raiz / pasta).mkdir(parents=True)
    (raiz / "src/alvo.py").write_text("cura_a\ncura_b\n", encoding="utf-8")
    (raiz / "tests/unit/test_velho_a.py").write_text("cura_a\n", encoding="utf-8")
    (raiz / "tests/unit/test_velho_b.py").write_text("cura_b\n", encoding="utf-8")
    (raiz / "tests/unit/test_radio.py").write_text(novo + "\n", encoding="utf-8")
    (raiz / "ferramenta/rodar.py").write_text(RODADOR_DE_MENTIRA, encoding="utf-8")
    (raiz / "docs/data/mapa-da-suite.csv").write_text(
        "arquivo,area\ntests/unit/test_velho_a.py,radio\ntests/unit/test_velho_b.py,radio\n"
        "tests/unit/test_radio.py,radio\n", encoding="utf-8")
    if mordidas is None:
        mordidas = [{"o_que": "a cura a", "arquivo": "src/alvo.py", "de": "cura_a", "para": "nada",
                     "antigos": ["tests/unit/test_velho_a.py"]}]
    (raiz / "tests/mordidas/radio.json").write_text(json.dumps(
        {"mordidas": mordidas, "nao_mordem": list(nao_mordem)}), encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(raiz)], check=True)
    return raiz


def _provar(raiz):
    return subprocess.run(
        [sys.executable, str(TROCA), "provar", "radio", "--raiz", str(raiz),
         "--rodador", f"{sys.executable} ferramenta/rodar.py"],
        capture_output=True, text=True, check=False)


def test_a_troca_recusa_o_antigo_que_ficou_sem_mordida(tmp_path):
    feito = _provar(_arvore_de_mentira(tmp_path))
    assert feito.returncode == 1
    assert "SEM MORDIDA tests/unit/test_velho_b.py" in feito.stdout
    assert "ok     #0" in feito.stdout


def test_a_troca_aprova_quando_o_novo_reprova_onde_cada_antigo_reprovava(tmp_path):
    mordidas = [
        {"o_que": "a cura a", "arquivo": "src/alvo.py", "de": "cura_a", "para": "nada",
         "antigos": ["tests/unit/test_velho_a.py"]},
        {"o_que": "a cura b", "arquivo": "src/alvo.py", "de": "cura_b", "para": "nada",
         "antigos": ["tests/unit/test_velho_b.py"]},
    ]
    raiz = _arvore_de_mentira(tmp_path, novo="cura_a\ncura_b", mordidas=mordidas)
    antes = (raiz / "src/alvo.py").read_bytes()
    feito = _provar(raiz)
    assert feito.returncode == 0
    assert (raiz / "src/alvo.py").read_bytes() == antes


def test_a_troca_recusa_o_arquivo_novo_que_passa_com_a_cura_arrancada(tmp_path):
    mordidas = [{"o_que": "a cura b", "arquivo": "src/alvo.py", "de": "cura_b", "para": "nada",
                 "antigos": ["tests/unit/test_velho_b.py"]}]
    feito = _provar(_arvore_de_mentira(tmp_path, novo="cura_a", mordidas=mordidas))
    assert feito.returncode == 1
    assert "o arquivo novo passou" in feito.stdout


def test_a_troca_recusa_a_mordida_que_o_antigo_nao_sentia(tmp_path):
    mordidas = [{"o_que": "a cura a", "arquivo": "src/alvo.py", "de": "cura_a", "para": "nada",
                 "antigos": ["tests/unit/test_velho_a.py", "tests/unit/test_velho_b.py"]}]
    feito = _provar(_arvore_de_mentira(tmp_path, mordidas=mordidas))
    assert feito.returncode == 1
    assert "antigo que não reprova tests/unit/test_velho_b.py" in feito.stdout


def test_a_troca_recusa_o_antigo_da_ficha_que_o_mapa_poe_noutra_area(tmp_path):
    mordidas = [
        {"o_que": "a cura a", "arquivo": "src/alvo.py", "de": "cura_a", "para": "nada",
         "antigos": ["tests/unit/test_velho_a.py", "tests/unit/test_velho_c.py"]},
        {"o_que": "a cura b", "arquivo": "src/alvo.py", "de": "cura_b", "para": "nada",
         "antigos": ["tests/unit/test_velho_b.py"]},
    ]
    raiz = _arvore_de_mentira(tmp_path, novo="cura_a\ncura_b", mordidas=mordidas)
    (raiz / "tests/unit/test_velho_c.py").write_text("cura_a\n", encoding="utf-8")
    mapa = raiz / "docs/data/mapa-da-suite.csv"
    mapa.write_text(mapa.read_text(encoding="utf-8") + "tests/unit/test_velho_c.py,perfis\n", encoding="utf-8")
    feito = _provar(raiz)
    assert feito.returncode == 1
    assert "FORA DA ÁREA tests/unit/test_velho_c.py" in feito.stdout


def test_a_guarda_do_gi_fixa_o_gtk_3_quando_o_gi_ja_chegou_sem_o_gtk():
    pytest.importorskip("gi")
    raiz = Path(__file__).resolve().parents[2]
    roteiro = (
        "import gi\n"
        "from gi.repository import GLib\n"
        "from tests.conftest import exigir_gi_real\n"
        "exigir_gi_real('a guarda')\n"
        "from gi.repository import Gtk\n"
        "print(Gtk.get_major_version())\n"
    )
    ambiente = {**os.environ, "PYTHONPATH": f"{raiz}{os.pathsep}{raiz / 'src'}"}
    feito = subprocess.run([sys.executable, "-c", roteiro], cwd=raiz, env=ambiente,
                           capture_output=True, text=True, timeout=60)
    assert feito.returncode == 0, feito.stderr[-800:]
    assert feito.stdout.split()[-1] == "3"


RODADOR_QUE_OLHA_A_COPIA = """import subprocess, sys
from pathlib import Path
rastreados = subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.split()
alvo = Path("src/alvo.py").read_text(encoding="utf-8")
ruins = [a for a in sys.argv[1:]
         if Path("tests/mordidas/radio.json").exists() or a not in rastreados
         or any(linha not in alvo for linha in Path(a).read_text(encoding="utf-8").split())]
for a in ruins:
    print(f"FAILED {a}::test_um - assert")
sys.exit(1 if ruins else 0)
"""


def test_a_copia_responde_ao_git_como_a_arvore_e_ainda_nao_tem_a_area_trocada(tmp_path):
    mordidas = [
        {"o_que": "a cura a", "arquivo": "src/alvo.py", "de": "cura_a", "para": "nada",
         "antigos": ["tests/unit/test_velho_a.py"]},
        {"o_que": "a cura b", "arquivo": "src/alvo.py", "de": "cura_b", "para": "nada",
         "antigos": ["tests/unit/test_velho_b.py"]},
    ]
    raiz = _arvore_de_mentira(tmp_path, novo="cura_a\ncura_b", mordidas=mordidas)
    (raiz / "ferramenta/rodar.py").write_text(RODADOR_QUE_OLHA_A_COPIA, encoding="utf-8")
    subprocess.run(["git", "-C", str(raiz), "add", "src", "tests"], check=True)
    feito = _provar(raiz)
    assert feito.returncode == 0
    assert (raiz / "tests/mordidas/radio.json").is_file()


def test_a_copia_leva_o_atalho_versionado_e_deixa_o_solto(tmp_path):
    raiz = _arvore_de_mentira(tmp_path)
    (raiz / "dados").mkdir()
    (raiz / "dados/fonte.ttf").write_text("fonte\n", encoding="utf-8")
    (raiz / "src/fontes").symlink_to("../dados")
    (raiz / "src/fora").symlink_to(tmp_path)
    subprocess.run(["git", "-C", str(raiz), "add", "dados", "src/fontes", "src/alvo.py"], check=True)
    copia = tmp_path / "copia"
    copia.mkdir()
    _roteiro("troca_de_area").copiar(raiz, copia)
    assert os.readlink(copia / "src/fontes") == "../dados"
    assert (copia / "src/fontes/fonte.ttf").read_text(encoding="utf-8") == "fonte\n"
    assert not (copia / "src/fora").exists() and not (copia / "src/fora").is_symlink()
    rastreados = subprocess.run(["git", "-C", str(copia), "ls-files", "-s", "src/fontes"],
                                capture_output=True, text=True, check=True).stdout
    assert rastreados.startswith("120000 ")


def test_o_antigo_dispensado_aparece_para_quem_coordena(tmp_path):
    raiz = _arvore_de_mentira(
        tmp_path, nao_mordem=[{"arquivo": "tests/unit/test_velho_b.py", "porque": "mede só texto"}])
    feito = _provar(raiz)
    assert feito.returncode == 0
    assert "NÃO MORDE (a conferir por quem coordena) tests/unit/test_velho_b.py" in feito.stdout


def test_o_nome_repetido_no_arquivo_novo_e_acusado():
    import importlib.util

    molde = importlib.util.spec_from_file_location("troca_de_area", TROCA)
    troca = importlib.util.module_from_spec(molde)
    molde.loader.exec_module(troca)
    texto = "def test_a():\n    pass\n\n\ndef test_a():\n    pass\n\n\nclass TestB:\n    def test_c(self):\n        pass\n\n    def test_c(self):\n        pass\n"
    assert troca.repetidos(texto) == ["TestB.test_c", "módulo.test_a"]


A_DECIDIR_NO_MAXIMO = 0


def test_nenhum_arquivo_fica_a_decidir():
    sem_area = [linha["arquivo"] for linha in _linhas() if linha["area"] == MAPA.A_DECIDIR]
    assert len(sem_area) <= A_DECIDIR_NO_MAXIMO


def test_todo_apoio_dos_testes_tem_chamador():
    assert _roteiro("troca_de_area").sobras(RAIZ) == []


def test_nenhum_arquivo_dos_testes_define_o_mesmo_nome_duas_vezes():
    repetidos = _roteiro("troca_de_area").repetidos
    dobrados = {a.relative_to(RAIZ).as_posix(): repetidos(a.read_text(encoding="utf-8"))
                for a in MAPA.arquivos_dos_testes(RAIZ) if a.suffix == ".py" and a.is_file()}
    assert not {a: r for a, r in dobrados.items() if r}


LINHAS_DO_MAPA = 523


APOIOS_NO_MAXIMO = 120


def _apoios():
    return [
        a.relative_to(RAIZ).as_posix() for a in MAPA.arquivos_dos_testes(RAIZ)
        if not a.name.startswith("test_") and a.name not in ("__init__.py", "conftest.py")
    ]


def test_o_mapa_nao_ganha_linha():
    assert len(_linhas()) <= LINHAS_DO_MAPA


def test_os_arquivos_de_teste_so_descem_ate_o_teto():
    vivos = set(_arquivos_de_teste())
    antigos = {linha["arquivo"] for linha in _linhas()} & vivos - set(_das_areas())
    assert len(vivos) <= len(antigos) + TETO_DE_ARQUIVOS
    if not antigos:
        assert len(vivos) <= TETO_DE_ARQUIVOS


def test_os_apoios_dos_testes_so_descem():
    assert len(_apoios()) <= APOIOS_NO_MAXIMO


def test_o_roteiro_do_mapa_recusa_arquivo_de_teste_novo(tmp_path):
    (tmp_path / "tests/unit").mkdir(parents=True)
    (tmp_path / "docs/data").mkdir(parents=True)
    (tmp_path / "tests/unit/test_velho.py").write_text("def test_um():\n    pass\n", encoding="utf-8")

    def rodar():
        return subprocess.run([sys.executable, str(RAIZ / "scripts/mapa_da_suite.py"), "--raiz", str(tmp_path)],
                              capture_output=True, text=True, check=False)

    assert rodar().returncode == 0
    mapa = tmp_path / "docs/data/mapa-da-suite.csv"
    antes = mapa.read_text(encoding="utf-8")
    (tmp_path / "tests/unit/test_novo.py").write_text("def test_um():\n    pass\n", encoding="utf-8")
    feito = rodar()
    assert feito.returncode == 1 and "tests/unit/test_novo.py" in feito.stderr
    assert mapa.read_text(encoding="utf-8") == antes
    (tmp_path / "tests/unit/test_novo.py").unlink()
    (tmp_path / "tests/unit/test_aba06_navegacao.py").write_text("def test_um():\n    pass\n", encoding="utf-8")
    assert rodar().returncode == 0


def test_o_mapa_conta_so_o_que_o_git_tem(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], capture_output=True, check=True)

    git("init", "-q")
    (tmp_path / "tests/unit").mkdir(parents=True)
    for nome in ("test_versionado.py", "test_sem_add.py", "test_ignorado.py", "apoio_ignorado.py"):
        (tmp_path / "tests/unit" / nome).write_text("def test_um():\n    pass\n", encoding="utf-8")
    (tmp_path / "tests/conftest.py").write_text("", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("tests/unit/*ignorado.py\ntests/conftest.py\n", encoding="utf-8")
    git("add", ".gitignore", "tests/unit/test_versionado.py")
    vistos = [a.relative_to(tmp_path).as_posix() for a in MAPA.arquivos_dos_testes(tmp_path)]
    assert vistos == ["tests/unit/test_sem_add.py", "tests/unit/test_versionado.py"]
    linhas = list(csv.DictReader(MAPA.io.StringIO(MAPA.gerar(tmp_path))))
    assert [linha["arquivo"] for linha in linhas] == vistos
    assert _roteiro("troca_de_area").sobras(tmp_path) == []
    apoio = tmp_path / "tests/unit/apoio_do_conftest.py"
    apoio.write_text("", encoding="utf-8")
    (tmp_path / "tests/conftest.py").write_text("import apoio_do_conftest\n", encoding="utf-8")
    assert _roteiro("troca_de_area").sobras(tmp_path) == ["tests/unit/apoio_do_conftest.py"]
    apoio.unlink()
    monkeypatch.setitem(globals(), "RAIZ", tmp_path)
    assert _arquivos_de_teste() == vistos and _apoios() == []
    (tmp_path / "sem-git").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "sem-git"))
    assert len(MAPA.arquivos_dos_testes(tmp_path)) == 5


SCRIPT = RAIZ / "scripts" / "rodar-a-suite.sh"


def _pasta(raiz: Path, nome: str, horas: float) -> Path:
    pasta = raiz / nome
    (pasta / "dentro").mkdir(parents=True)
    (pasta / "dentro" / "lote-000.log").write_text("FAILED x\n")
    quando = time.time() - horas * 3600
    os.utime(pasta, (quando, quando))
    return pasta


def _rodar(raiz: Path, usuario: str) -> None:
    ambiente = {**os.environ, "RAIZ_DO_TMP": str(raiz), "LISTAR_O_WEBKIT": "1", "USER": usuario}
    feito = subprocess.run(
        ["bash", str(SCRIPT), "tests/conftest.py"],
        cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=60,
    )
    assert feito.returncode == 0


def test_a_pasta_de_mais_de_um_dia_some_e_a_de_hoje_fica(tmp_path):
    tmp_path = tmp_path / "tmp"
    tmp_path.mkdir()
    velha = _pasta(tmp_path, "suite-velha1", 30)
    nova = _pasta(tmp_path, "suite-nova01", 2)
    outra = _pasta(tmp_path, "outra-coisa", 30)
    _rodar(tmp_path, os.environ.get("USER") or subprocess.run(
        ["id", "-un"], capture_output=True, text=True).stdout.strip())
    assert not velha.exists()
    assert nova.exists()
    assert outra.exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["outra-coisa", "suite-nova01"]


def test_a_pasta_velha_de_outro_usuario_fica(tmp_path):
    velha = _pasta(tmp_path, "suite-velha2", 30)
    _rodar(tmp_path, "root")
    assert velha.exists()


def test_o_lote_em_pasta_comprida_liga_o_socket_e_apaga_o_tmp(tmp_path):
    marca = tmp_path / "tmp-visto.txt"
    teste = tmp_path / "test_liga_o_socket.py"
    teste.write_text(
        "import os\nimport socket\nfrom pathlib import Path\n\n\n"
        "def test_liga(tmp_path):\n"
        f"    Path({str(marca)!r}).write_text(os.environ['TMPDIR'])\n"
        "    with socket.socket(socket.AF_UNIX) as s:\n"
        "        s.bind(str(tmp_path / 'hefesto-dualsense4unix.sock'))\n"
    )
    funda = tmp_path / ("corridas-" + "x" * 70) / "arquivos"
    funda.mkdir(parents=True)
    lote = funda / "4294967295-documentos-lote-3.txt"
    lote.write_text(f"{teste}\n")
    feito = subprocess.run(
        ["bash", str(SCRIPT), "--lote", str(lote)],
        cwd=RAIZ, env={**os.environ, "HEFESTO_PY": sys.executable},
        capture_output=True, text=True, timeout=120,
    )
    assert Path(f"{lote}.log").is_file()
    assert feito.returncode == 0
    visto = marca.read_text()
    assert len(visto) <= 20
    assert not Path(visto).exists()
    assert not (funda / "4294967295-documentos-t3.txt").exists()


O_TETO_CONTA_O_PROCESSAMENTO = "D-2112-O-TETO-DO-LOTE-CONTA-O-PROCESSAMENTO-E-O-RELOGIO-SO-PEGA-O-TRAVADO"
A_LISTA_DO_WEBKIT_SEGUE_SEM_ARQUIVO = "D-2112-A-CHAMADA-SEM-ARQUIVO-SO-LISTA-O-WEBKIT-E-A-SUITE-PEDE-O-TUDO"

DORME = "import time\n\n\ndef test_reprova():\n    assert False\n\n\ndef test_demora():\n    time.sleep(8)\n"
GASTA = "def test_reprova():\n    assert False\n\n\ndef test_gasta():\n    while True:\n        pass\n"


def _lote(tmp_path: Path, corpo: str, **tetos: str) -> subprocess.CompletedProcess:
    teste = tmp_path / "test_do_lote.py"
    teste.write_text(corpo)
    lote = tmp_path / "lote-1"
    lote.write_text(f"{teste}\n")
    ambiente = {**os.environ, "HEFESTO_PY": sys.executable}
    for chave in ("HEFESTO_TETO_DO_LOTE_S", "HEFESTO_RELOGIO_DO_LOTE_S"):
        ambiente.pop(chave, None)
    ambiente.update(tetos)
    return subprocess.run(
        ["bash", str(SCRIPT), "--lote", str(lote)],
        cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=120,
    )


def test_o_lote_que_gasta_processamento_e_cortado_e_o_corte_nomeia_o_teste(tmp_path):
    assert O_TETO_CONTA_O_PROCESSAMENTO
    feito = _lote(tmp_path, GASTA, HEFESTO_TETO_DO_LOTE_S="3")
    assert feito.returncode == 1
    assert "CORTADO pelo teto de 3 s de processamento" in feito.stdout
    assert "testes reprovados até o corte: 1" in feito.stdout
    assert re.search(r"parou em: \S*test_do_lote\.py::test_gasta ", feito.stdout)
    assert not (tmp_path / "t1").exists()
    assert sorted(p.name for p in tmp_path.glob("lote-1*")) == ["lote-1", "lote-1.log"]


def test_a_segunda_volta_acha_o_parametrizado_de_id_com_espaco_e_acento(tmp_path):
    marca = tmp_path / "ja-rodou"
    corpo = (
        "from pathlib import Path\n\nimport pytest\n\n\n"
        "@pytest.mark.parametrize('n', [1, 2], ids=['o caso com espaço', 'só acento'])\n"
        "def test_volta(n):\n"
        f"    marca = Path({str(marca)!r} + str(n))\n"
        "    if not marca.exists():\n"
        "        marca.write_text('')\n"
        "        raise AssertionError('primeira vez')\n"
    )
    feito = _lote(tmp_path, corpo)
    assert feito.returncode == 0, feito.stdout
    assert feito.stdout.count("INSTÁVEL, passou na segunda vez: ") == 1
    assert re.search(r"INSTÁVEL, passou na segunda vez: \S*test_do_lote\.py::test_volta$", feito.stdout, re.M)


def test_o_corte_leva_o_neto_que_gasta_junto_com_o_pytest(tmp_path):
    pid = tmp_path / "neto.pid"
    corpo = (
        "import subprocess, sys, time\n\n\ndef test_neto():\n"
        "    neto = subprocess.Popen([sys.executable, '-c', 'while True: pass'])\n"
        f"    open({str(pid)!r}, 'w').write(str(neto.pid))\n"
        "    time.sleep(120)\n"
    )
    feito = _lote(tmp_path, corpo, HEFESTO_TETO_DO_LOTE_S="3")
    neto = int(pid.read_text())
    try:
        assert "CORTADO pelo teto de 3 s de processamento" in feito.stdout
        assert re.search(r"parou em: \S*test_do_lote\.py::test_neto ", feito.stdout)
        fim = time.monotonic() + 5
        while _vivo(neto) and time.monotonic() < fim:
            time.sleep(0.2)
        assert not _vivo(neto)
    finally:
        with contextlib.suppress(OSError):
            os.kill(neto, signal.SIGKILL)


def _vivo(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def test_o_lote_que_dorme_alem_do_teto_nao_e_cortado_e_diz_o_nome(tmp_path):
    feito = _lote(tmp_path, DORME, HEFESTO_TETO_DO_LOTE_S="3", HEFESTO_RELOGIO_DO_LOTE_S="60")
    assert feito.returncode == 1
    assert "CORTADO" not in feito.stdout
    assert "test_reprova" in feito.stdout


def test_o_lote_parado_alem_do_relogio_e_cortado_como_travado(tmp_path):
    feito = _lote(tmp_path, DORME, HEFESTO_TETO_DO_LOTE_S="60", HEFESTO_RELOGIO_DO_LOTE_S="3")
    assert feito.returncode == 1
    assert "CORTADO pelo relógio de 3 s, parado com" in feito.stdout
    assert re.search(r"parou em: \S*test_do_lote\.py::test_demora ", feito.stdout)


def _com_jogo_de_mentira(
    tmp_path: Path, args: list[str], listar: bool, script: Path = SCRIPT
) -> subprocess.CompletedProcess:
    marca = f"jogo-de-mentira-{os.getpid()}-{tmp_path.name}"
    jogo = subprocess.Popen(["bash", "-c", f"exec -a {marca} sleep 60"])
    try:
        time.sleep(0.3)
        ambiente = {**os.environ, "RAIZ_DO_TMP": str(tmp_path), "JOGO_ABERTO": "", "JOGO_ABERTO_PADRAO": marca}
        ambiente.pop("LISTAR_O_WEBKIT", None)
        if listar:
            ambiente["LISTAR_O_WEBKIT"] = "1"
        return subprocess.run(
            ["bash", str(script), *args], cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=60,
        )
    finally:
        jogo.kill()
        jogo.wait()


def _arvore_da_suite(tmp_path: Path) -> Path:
    arvore = tmp_path / "arvore"
    (arvore / "scripts").mkdir(parents=True)
    (arvore / "tests").mkdir()
    (arvore / "tests" / "test_um.py").write_text("def test_um():\n    pass\n")
    for nome in (SCRIPT.name, JOGO_ABERTO.name):
        (arvore / "scripts" / nome).write_text((SCRIPT.parent / nome).read_text())
    return arvore / "scripts" / SCRIPT.name


def test_a_suite_inteira_espera_o_jogo_fechar(tmp_path):
    feito = _com_jogo_de_mentira(tmp_path, ["--tudo"], listar=False, script=_arvore_da_suite(tmp_path))
    assert feito.returncode == 3
    assert "jogo aberto" in feito.stderr
    assert list(tmp_path.glob("suite-*")) == []


def test_a_chamada_sem_arquivo_nao_vira_a_suite(tmp_path):
    assert A_LISTA_DO_WEBKIT_SEGUE_SEM_ARQUIVO
    ambiente = {**os.environ, "RAIZ_DO_TMP": str(tmp_path), "JOGO_ABERTO": "", "JOGO_ABERTO_PADRAO": f"nenhum-jogo-{os.getpid()}"}
    for chave in ("LISTAR_O_WEBKIT", "LISTAR_A_SUITE", "SUITE_INTEIRA"):
        ambiente.pop(chave, None)
    feito = subprocess.run(
        ["bash", str(_arvore_da_suite(tmp_path))], cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=60,
    )
    assert feito.returncode == 2
    assert "--tudo" in feito.stderr
    assert list(tmp_path.glob("suite-*")) == []


@pytest.mark.parametrize("pedido", [["--tudo"], []])
def test_o_pedido_explicito_monta_a_suite_inteira(tmp_path, pedido):
    ambiente = {**os.environ, "RAIZ_DO_TMP": str(tmp_path), "LISTAR_A_SUITE": "1", "JOGO_ABERTO": "", "JOGO_ABERTO_PADRAO": f"nenhum-{os.getpid()}"}
    ambiente.pop("LISTAR_O_WEBKIT", None)
    ambiente.pop("SUITE_INTEIRA", None)
    if not pedido:
        ambiente["SUITE_INTEIRA"] = "1"
    feito = subprocess.run(
        ["bash", str(SCRIPT), *pedido], cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=60,
    )
    assert feito.returncode == 0
    esperado = sorted(str(p.relative_to(RAIZ)) for p in (RAIZ / "tests").rglob("test_*.py"))
    assert feito.stdout.split() == esperado
    assert len(esperado) > 20


JOGO_ABERTO = RAIZ / "scripts" / "jogo-aberto.sh"


def _jogo_aberto(marca: str, forca: str = "") -> int:
    ambiente = {**os.environ, "JOGO_ABERTO": forca, "JOGO_ABERTO_PADRAO": marca}
    return subprocess.run(["bash", str(JOGO_ABERTO)], env=ambiente, timeout=30).returncode


def test_o_jogo_aberto_tem_uma_fonte_so(tmp_path):
    marca = f"jogo-de-mentira-{os.getpid()}-{tmp_path.name}"
    sem = (_jogo_aberto(marca), _jogo_aberto(marca, "1"), _jogo_aberto(marca, "sim"))
    jogo = subprocess.Popen(["bash", "-c", f"exec -a {marca} sleep 60"])
    try:
        time.sleep(0.3)
        com = (_jogo_aberto(marca), _jogo_aberto(marca, "0"), _jogo_aberto(marca, "não"))
    finally:
        jogo.kill()
        jogo.wait()
    assert sem == (1, 0, 0)
    assert com == (0, 1, 1)
    assert "SteamLaunch AppId=" not in SCRIPT.read_text()
    assert "jogo-aberto.sh" in SCRIPT.read_text()


def test_com_jogo_aberto_o_arquivo_pedido_e_a_lista_da_janela_seguem(tmp_path):
    assert _com_jogo_de_mentira(tmp_path, ["tests/conftest.py"], listar=True).returncode == 0
    assert _com_jogo_de_mentira(tmp_path, [], listar=True).returncode == 0


O_SERVICO_VIVO_VIRA_AVISO = "D-2112-O-CANARIO-DO-DISCO-AVISA-DA-ESCRITA-DO-SERVICO-VIVO-E-REPROVA-A-DO-TESTE"

ESCREVENTE = (
    "import pathlib, sys, time\n"
    "alvo = pathlib.Path(sys.argv[1])\n"
    "fim = time.time() + 60\n"
    "while time.time() < fim:\n"
    "    alvo.write_text(repr(time.time()))\n"
    "    time.sleep(0.2)\n"
)

ESCREVENTE_CURTO = ESCREVENTE.replace("time.time() + 60", "time.time() + 4")


def _programa(pasta: Path, nome: str, corpo: str) -> Path:
    pasta.mkdir(exist_ok=True)
    programa = pasta / nome
    programa.write_text(corpo)
    return programa


def _canario_com_escrevente(
    tmp_path: Path, nome: str | None, corpo: str, *, de_outro_lar: bool = False, escrevente: bool = True,
    argumentos: tuple[str, ...] = ("daemon", "start"), no_lar: str = ".config/hefesto-dualsense4unix/mods/imersao/em-cena",
    pai: str | None = None,
) -> subprocess.CompletedProcess:
    lar = tmp_path / "lar"
    alvo = lar / no_lar
    alvo.parent.mkdir(parents=True)
    alvo.write_text("antes")
    (lar / ".local" / "share" / "hefesto-dualsense4unix").mkdir(parents=True, exist_ok=True)
    calado = tmp_path / "bin"
    calado.mkdir()
    (calado / "journalctl").write_text("#!/bin/sh\nexit 0\n")
    (calado / "journalctl").chmod(0o755)
    pasta = tmp_path / "aninhada"
    pasta.mkdir()
    teste = pasta / "test_aninhado.py"
    teste.write_text(corpo.replace("LAR", repr(str(lar))))
    ambiente = {**os.environ, "HOME": str(lar), "PATH": f"{calado}:{os.environ['PATH']}"}
    for chave in ("HEFESTO_SEM_CANARIO_FS", "HEFESTO_SEM_GUARDA_DO_REAL", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                  "XDG_CACHE_HOME", "XDG_STATE_HOME", "PYTEST_ADDOPTS", "PYTEST_CURRENT_TEST"):
        ambiente.pop(chave, None)
    outro = tmp_path / "outro-lar"
    outro.mkdir()
    programa = _programa(tmp_path / "servico", nome or "escrevente.py", ESCREVENTE)
    comando = [sys.executable, str(programa), str(alvo), *argumentos]
    if pai is not None:
        comando = [sys.executable, str(_programa(tmp_path / "servico", pai, PAI_DO_ESCREVENTE)), *comando]
    lancado = subprocess.Popen(
        comando, env={**ambiente, "HOME": str(outro if de_outro_lar else lar)}, start_new_session=True,
    ) if escrevente else None
    try:
        time.sleep(0.5)
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "tests.conftest",
             "-c", os.devnull, "--rootdir", str(pasta), str(teste)],
            cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=240,
        )
    finally:
        if lancado is not None:
            os.killpg(lancado.pid, signal.SIGKILL)
            lancado.wait()


PAI_DO_ESCREVENTE = "import subprocess, sys\nsubprocess.run(sys.argv[1:])\n"

ESPERA = "import time\n\n\ndef test_espera():\n    time.sleep(1.5)\n"

ESCREVE_COM_O_LAR_REAL = (
    "import os, subprocess, sys\n\n\ndef test_escreve():\n"
    "    alvo = os.path.join(LAR, '.local', 'share', 'hefesto-dualsense4unix', 'do-teste')\n"
    "    subprocess.run([sys.executable, '-c', 'import pathlib, sys; pathlib.Path(sys.argv[1]).write_text(\"x\")', alvo],\n"
    "                   env={**os.environ, 'HOME': LAR}, check=True)\n"
)


def test_o_servico_vivo_que_escreve_o_lar_real_vira_aviso_e_nao_reprova(tmp_path):
    assert O_SERVICO_VIVO_VIRA_AVISO
    feito = _canario_com_escrevente(tmp_path, "hefesto-dualsense4unix", ESPERA)
    assert "CANARIO-FS-01 (aviso, não é portão): o lar real mudou" in feito.stdout, feito.stdout[-3000:]
    assert "em-cena" in feito.stdout
    assert "a suíte ESCREVEU" not in feito.stdout
    assert feito.returncode == 0, feito.stdout[-3000:]


def test_a_escrita_que_nenhum_servico_explica_segue_reprovando(tmp_path):
    feito = _canario_com_escrevente(tmp_path, None, ESPERA)
    assert "CANARIO-FS-01: a suíte ESCREVEU" in feito.stdout, feito.stdout[-3000:]
    assert feito.returncode == 1


def test_o_filho_do_teste_com_o_lar_real_reprova_mesmo_com_o_servico_vivo(tmp_path):
    feito = _canario_com_escrevente(tmp_path, "hefesto-dualsense4unix", ESCREVE_COM_O_LAR_REAL)
    assert "CANARIO-FS-01: a suíte ESCREVEU" in feito.stdout, feito.stdout[-3000:]
    assert "do-teste" in feito.stdout.split("a suíte ESCREVEU", 1)[1]
    assert feito.returncode == 1


def test_o_nome_do_servico_so_como_argumento_nao_explica_a_escrita(tmp_path):
    feito = _canario_com_escrevente(tmp_path, None, ESPERA, argumentos=("-u", "hefesto-dualsense4unix"))
    assert "CANARIO-FS-01: a suíte ESCREVEU" in feito.stdout, feito.stdout[-3000:]
    assert feito.returncode == 1


def test_o_servico_de_outro_lar_nao_explica_a_escrita(tmp_path):
    feito = _canario_com_escrevente(tmp_path, "hefesto-dualsense4unix", ESPERA, de_outro_lar=True)
    assert "CANARIO-FS-01: a suíte ESCREVEU" in feito.stdout, feito.stdout[-3000:]
    assert feito.returncode == 1


SOLTA_UM_SERVICO = (
    "import os, sys, time\n\n\ndef test_solta():\n"
    "    alvo = os.path.join(LAR, '.config', 'hefesto-dualsense4unix', 'mods', 'imersao', 'em-cena')\n"
    "    os.posix_spawn(sys.executable, [sys.executable, PROGRAMA, alvo, 'daemon', 'start'],\n"
    "                   {**os.environ, 'HOME': LAR})\n"
    "    time.sleep(1)\n"
)


DA_INTERFACE = ".local/share/hefesto-dualsense4unix/resourcemonitorthrottler/ResourceMonitorPersistence.db-wal"

FILHOS_COM_O_LAR_REAL_ATE_O_FIM = (
    "import subprocess, time\n\n\ndef test_filhos():\n"
    "    fim = time.time() + 1.5\n"
    "    while time.time() < fim:\n"
    "        subprocess.run(['/bin/true'], env={'PATH': '/usr/bin:/bin'}, check=True)\n"
    "        time.sleep(0.05)\n"
)


@pytest.mark.parametrize("nome, pai", [
    ("WebKitNetworkProcess", "hefesto-dualsense4unix-gui"),
    ("WebKitWebProcess", "abrir_interface.py"),
    ("WebKitNetworkProcess", "hefesto-dualsense4unix"),
])
def test_o_que_a_interface_viva_grava_vira_aviso_mesmo_na_janela_do_filho_com_o_lar_real(tmp_path, nome, pai):
    feito = _canario_com_escrevente(tmp_path, nome, FILHOS_COM_O_LAR_REAL_ATE_O_FIM, no_lar=DA_INTERFACE, pai=pai)
    assert "CANARIO-FS-01 (aviso, não é portão): o lar real mudou" in feito.stdout, feito.stdout[-3000:]
    assert "resourcemonitorthrottler" in feito.stdout
    assert "a suíte ESCREVEU" not in feito.stdout
    assert feito.returncode == 0, feito.stdout[-3000:]


@pytest.mark.parametrize("no_lar, nome, pai", [
    (".local/share/hefesto-dualsense4unix/do-teste", "WebKitNetworkProcess", "hefesto-dualsense4unix-gui"),
    (DA_INTERFACE, "WebKitNetworkProcess", "outro-programa"),
    (DA_INTERFACE, "outro-programa", None),
    (DA_INTERFACE, "hefesto-dualsense4unix", None),
])
def test_a_escrita_fora_do_que_a_interface_viva_grava_reprova_na_janela_do_filho(tmp_path, no_lar, nome, pai):
    feito = _canario_com_escrevente(tmp_path, nome, FILHOS_COM_O_LAR_REAL_ATE_O_FIM, no_lar=no_lar, pai=pai)
    assert "CANARIO-FS-01: a suíte ESCREVEU" in feito.stdout, feito.stdout[-3000:]
    assert Path(no_lar).name in feito.stdout.split("a suíte ESCREVEU", 1)[1]
    assert feito.returncode == 1


def test_o_servico_que_o_proprio_teste_lancou_nao_explica_a_escrita(tmp_path):
    programa = _programa(tmp_path / "curto", "hefesto-dualsense4unix", ESCREVENTE_CURTO)
    corpo = SOLTA_UM_SERVICO.replace("PROGRAMA", repr(str(programa)))
    feito = _canario_com_escrevente(tmp_path, None, corpo, escrevente=False)
    assert "CANARIO-FS-01: a suíte ESCREVEU" in feito.stdout, feito.stdout[-3000:]
    assert "em-cena" in feito.stdout.split("a suíte ESCREVEU", 1)[1]
    assert feito.returncode == 1
    time.sleep(4)


NOS_DE_VERDADE = ("/dev/uinput", "/dev/uhid")


TETO_S = 0.5


class _AMaquinaSemOGrupo:

    def __init__(self, monkeypatch: pytest.MonkeyPatch, estado: str | None = "active") -> None:
        self.ao_logind: list[int] = []
        self.ao_dev: list[str] = []
        self.esperas: list[tuple[bool, float]] = []
        self.canos: list[int] = []
        self._estado = estado
        acesso = os.access
        existe = os.path.exists

        def _o_acesso(caminho: Any, modo: int, *args: Any, **kwargs: Any) -> bool:
            texto = os.fsdecode(caminho)
            if texto in NOS_DE_VERDADE:
                self.ao_dev.append(texto)
                return False
            return acesso(caminho, modo, *args, **kwargs)

        def _o_existe(caminho: Any) -> bool:
            if isinstance(caminho, (str, bytes, os.PathLike)):
                texto = os.fsdecode(caminho)
                if texto in NOS_DE_VERDADE:
                    self.ao_dev.append(texto)
                    return True
            return existe(caminho)

        esperar = a_acl_do_login.esperar_a_acl_do_login

        def _a_espera_medida(nos: Iterable[str], prazo_s: float) -> bool:
            comeco = time.monotonic()
            chegou = esperar(nos, prazo_s)
            self.esperas.append((chegou, time.monotonic() - comeco))
            return chegou

        monkeypatch.setattr(os, "access", _o_acesso)
        monkeypatch.setattr(os.path, "exists", _o_existe)
        monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", self._o_logind)
        monkeypatch.setattr(a_acl_do_login, "_abrir_o_olhar", self._o_olhar_que_nao_acorda)
        monkeypatch.setattr(a_acl_do_login, "PRAZO_DA_ACL_DO_LOGIN_S", 1.0)
        monkeypatch.setattr(a_acl_do_login, "esperar_a_acl_do_login", _a_espera_medida)

    def _o_logind(self, uid: int) -> str | None:
        self.ao_logind.append(uid)
        return self._estado

    def _o_olhar_que_nao_acorda(self, _nos: Iterable[str]) -> int:
        leitura, escrita = os.pipe()
        self.canos.append(escrita)
        return leitura

    def fechar(self) -> None:
        for escrita in self.canos:
            os.close(escrita)


async def _um_run_curto(maquina: _AMaquinaSemOGrupo) -> None:
    daemon = Daemon(
        controller=FakeController(transport="usb", states=[]),
        config=DaemonConfig(
            ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
            mouse_emulation_enabled=False, keyboard_emulation_enabled=False,
        ),
    )
    tarefa = asyncio.create_task(daemon.run())
    prazo = time.monotonic() + 10.0
    while not maquina.esperas and not tarefa.done() and time.monotonic() < prazo:
        await asyncio.sleep(0.01)
    daemon.stop()
    await asyncio.wait_for(tarefa, 15.0)


@pytest.fixture
def maquina(monkeypatch: pytest.MonkeyPatch) -> Any:
    aqui = _AMaquinaSemOGrupo(monkeypatch)
    yield aqui
    aqui.fechar()


def test_o_run_da_suite_nao_espera_a_acl_na_maquina_sem_o_grupo(maquina: Any) -> None:
    asyncio.run(_um_run_curto(maquina))
    assert maquina.esperas
    for chegou, esperou in maquina.esperas:
        assert esperou < TETO_S
        assert chegou


def test_o_run_da_suite_nao_pergunta_ao_logind(maquina: Any) -> None:
    asyncio.run(_um_run_curto(maquina))
    assert maquina.esperas
    assert maquina.ao_logind == []


def test_a_espera_da_suite_nao_olha_o_dev(maquina: Any) -> None:
    comeco = time.monotonic()
    chegou = a_acl_do_login.esperar_a_acl_do_login(
        a_acl_do_login.NOS_DO_LOGIN, a_acl_do_login.PRAZO_DA_ACL_DO_LOGIN_S
    )
    assert time.monotonic() - comeco < TETO_S
    assert chegou is True
    assert maquina.ao_dev == []
    assert a_acl_do_login.NOS_DO_LOGIN == NOS_DE_VERDADE


def _write_capture(path: Path, transport: str, samples: list[dict]) -> None:
    header = {
        "type": "header",
        "version": 1,
        "transport": transport,
        "sample_hz": 30,
        "duration_target_sec": len(samples) / 30,
        "recorded_at": "2026-04-20T22:00:00+00:00",
    }
    lines = [json.dumps(header)] + [json.dumps(s) for s in samples]
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    with gzip.open(path, "wb") as f:
        f.write(payload)


def test_from_capture_carrega_sequencia(tmp_path: Path):
    path = tmp_path / "c.bin"
    _write_capture(
        path,
        "usb",
        [
            {"ts": 0.0, "l2": 10, "r2": 20, "lx": 100, "ly": 100,
             "rx": 128, "ry": 128, "battery": 80, "connected": True, "buttons": []},
            {"ts": 0.1, "l2": 50, "r2": 100, "lx": 120, "ly": 120,
             "rx": 128, "ry": 128, "battery": 80, "connected": True, "buttons": ["cross"]},
            {"ts": 0.2, "l2": 200, "r2": 255, "lx": 128, "ly": 128,
             "rx": 128, "ry": 128, "battery": 80, "connected": True,
             "buttons": ["cross", "circle"]},
        ],
    )

    fc = FakeController.from_capture(path)
    fc.connect()
    assert fc.get_transport() == "usb"

    s1 = fc.read_state()
    assert s1.l2_raw == 10
    assert s1.r2_raw == 20
    assert s1.raw_lx == 100

    s2 = fc.read_state()
    assert s2.l2_raw == 50
    assert s2.r2_raw == 100

    s3 = fc.read_state()
    assert s3.l2_raw == 200
    assert s3.r2_raw == 255

    s4 = fc.read_state()
    assert s4 == s3


def test_from_capture_bt(tmp_path: Path):
    path = tmp_path / "bt.bin"
    _write_capture(path, "bt", [
        {"ts": 0.0, "l2": 0, "r2": 0, "lx": 128, "ly": 128,
         "rx": 128, "ry": 128, "battery": 45, "connected": True, "buttons": []},
    ])
    fc = FakeController.from_capture(path)
    fc.connect()
    assert fc.get_transport() == "bt"
    s = fc.read_state()
    assert s.transport == "bt"
    assert s.battery_pct == 45


def test_from_capture_arquivo_vazio_rejeita(tmp_path: Path):
    path = tmp_path / "empty.bin"
    with gzip.open(path, "wb") as f:
        f.write(b"")
    with pytest.raises(ValueError, match="capture vazio"):
        FakeController.from_capture(path)


def test_from_capture_sem_header_rejeita(tmp_path: Path):
    path = tmp_path / "noheader.bin"
    with gzip.open(path, "wb") as f:
        f.write(b'{"ts": 0.0, "l2": 0}\n')
    with pytest.raises(ValueError, match="não é header"):
        FakeController.from_capture(path)


def test_from_capture_versao_desconhecida(tmp_path: Path):
    path = tmp_path / "v2.bin"
    header = {"type": "header", "version": 99, "transport": "usb"}
    with gzip.open(path, "wb") as f:
        f.write(json.dumps(header).encode() + b"\n")
    with pytest.raises(ValueError, match="version"):
        FakeController.from_capture(path)


def test_from_capture_transport_invalido(tmp_path: Path):
    path = tmp_path / "weird.bin"
    header = {"type": "header", "version": 1, "transport": "ir"}
    with gzip.open(path, "wb") as f:
        f.write(json.dumps(header).encode() + b"\n")
    with pytest.raises(ValueError, match="transport"):
        FakeController.from_capture(path)


def test_from_capture_real_do_repo_se_existir():
    real_path = Path("tests/fixtures/hid_capture_usb.bin")
    if not real_path.exists():
        pytest.skip(f"{real_path} não existe (ok — capture real e opt-in)")
    fc = FakeController.from_capture(real_path)
    fc.connect()
    for _ in range(5):
        state = fc.read_state()
        assert state.connected in (True, False)
        assert 0 <= state.battery_pct <= 100


def test_home_isolado_nao_e_o_home_do_dono_do_processo() -> None:
    home_real_do_processo = pwd.getpwuid(os.getuid()).pw_dir
    assert os.environ.get("HOME") != home_real_do_processo


def test_home_isolado_vive_dentro_do_tmp_da_sessao(tmp_path: Path) -> None:
    assert Path.home() == tmp_path / ".xdg" / "home"
    assert Path.home().is_dir()


def test_system_check_nunca_alcanca_o_wireplumber_real(tmp_path: Path) -> None:
    alvo = Path.home() / ".local/state/wireplumber/default-nodes"
    assert str(alvo).startswith(str(tmp_path))
    assert system_check._wireplumber_hijacks_mic() is False


def test_i18n_fallback_de_home_fica_dentro_do_isolamento(tmp_path: Path) -> None:
    candidatos = i18n._candidate_locale_dirs()
    fallback_de_home = candidatos[1]
    assert fallback_de_home == Path.home() / ".local" / "share" / "locale"
    assert str(fallback_de_home).startswith(str(tmp_path))


CHAVE = "HEFESTO_DUALSENSE4UNIX_FAKE"


class _LeitorDeMentira:
    criados = 0

    def __init__(self) -> None:
        type(self).criados += 1

    def is_available(self) -> bool:
        return True

    def start(self) -> bool:
        return True


@pytest.fixture
def leitor(monkeypatch: pytest.MonkeyPatch) -> type[_LeitorDeMentira]:
    from hefesto_dualsense4unix.core import evdev_reader

    _LeitorDeMentira.criados = 0
    monkeypatch.setattr(evdev_reader, "TouchpadReader", _LeitorDeMentira)
    return _LeitorDeMentira


@pytest.mark.parametrize("valor,sobe", [("0", True), ("", True), ("1", False)])
def test_o_leitor_do_touchpad_sobe_so_com_a_chave_em_um(
    valor: str, sobe: bool, monkeypatch: pytest.MonkeyPatch, leitor: type[_LeitorDeMentira],
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.keyboard import _start_touchpad_reader

    monkeypatch.setenv(CHAVE, valor)
    daemon = SimpleNamespace(_touchpad_reader=None)

    _start_touchpad_reader(daemon)  # type: ignore[arg-type]

    assert (daemon._touchpad_reader is not None) is sobe
    assert leitor.criados == (1 if sobe else 0)


@pytest.mark.parametrize("valor,abre", [("0", True), ("1", False)])
def test_o_hub_de_sensores_vigia_so_com_a_chave_em_um(
    valor: str, abre: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.ipc import _o_hub_vigia_desde_o_arranque

    monkeypatch.setenv(CHAVE, valor)
    vigiou: list[str] = []
    hub = SimpleNamespace(vigiar=lambda: vigiou.append("vigiou"))
    servidor = SimpleNamespace(_garantir_sensor_hub=lambda: hub)

    _o_hub_vigia_desde_o_arranque(servidor)

    assert bool(vigiou) is abre


@pytest.mark.parametrize("valor,sobe", [("0", True), ("1", False)])
def test_a_central_do_radio_sobe_so_com_a_chave_em_um(
    valor: str, sobe: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.integrations import central_do_radio

    ligou: list[str] = []

    class _Central:
        def __init__(self, **_k: Any) -> None:
            pass

        def ligar(self) -> None:
            ligou.append("ligou")

        def comecar_a_faxina(self) -> None:
            ligou.append("faxina")

    monkeypatch.setattr(central_do_radio, "CentralDoRadio", _Central)
    monkeypatch.setenv(CHAVE, valor)
    daemon = SimpleNamespace(_central_do_radio=None, _movimento_para_a_central=lambda _u: None)

    asyncio.run(Daemon._start_central_do_radio(daemon))  # type: ignore[arg-type]

    assert bool(ligou) is sobe
    assert (daemon._central_do_radio is not None) is sobe


SIMULADO_NAO_TOCA = "D-1912-O-MODO-SIMULADO-NAO-TOCA-O-QUE-E-DE-VERDADE"


@pytest.mark.parametrize("valor,abre", [("0", True), ("1", False)])
def test_o_teclado_virtual_abre_o_no_so_fora_do_modo_simulado(
    valor: str, abre: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import types

    from hefesto_dualsense4unix.integrations import uinput_keyboard
    from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice
    from hefesto_dualsense4unix.utils import xdg_paths

    criados: list[str] = []

    class _No:
        def __init__(self, _caps: Any, name: str = "") -> None:
            criados.append(name)

        def destroy(self) -> None:
            pass

    modulo = types.ModuleType("uinput")
    modulo.Device = _No  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "uinput", modulo)
    monkeypatch.setattr(uinput_keyboard, "fake_mode_enabled", xdg_paths.fake_mode_enabled)
    monkeypatch.setenv(CHAVE, valor)
    teclado = UinputKeyboardDevice()

    assert teclado.start() is True, f"{PAD_DE_PAPEL}: o teclado do simulado nasce de papel"
    assert bool(criados) is abre, f"{SIMULADO_NAO_TOCA}: {criados}"
    teclado.stop()


@pytest.mark.parametrize("valor,liga", [("0", True), ("1", False)])
def test_o_cliente_do_broker_so_liga_no_do_sistema_fora_do_modo_simulado(
    valor: str, liga: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as hbc

    ligados: list[str] = []

    class _Soquete:
        def __init__(self, *_a: Any) -> None:
            pass

        def settimeout(self, _s: float) -> None:
            pass

        def connect(self, caminho: str) -> None:
            ligados.append(caminho)
            raise ConnectionRefusedError(caminho)

        def close(self) -> None:
            pass

    monkeypatch.setattr(hbc.socket, "socket", _Soquete)
    monkeypatch.delenv(hbc.SOCKET_PATH_ENV, raising=False)
    monkeypatch.setenv(CHAVE, valor)
    apontado = "/caminho/de/mentira/broker.sock"

    assert hbc.HidrawBrokerClient().ping() is False
    assert hbc.HidrawBrokerClient(apontado).ping() is False

    esperado = [hbc.DEFAULT_SOCKET_PATH, apontado] if liga else [apontado]
    assert ligados == esperado, SIMULADO_NAO_TOCA


@pytest.mark.parametrize("valor,escreve", [("0", True), ("1", False)])
def test_o_bluez_de_verdade_so_recebe_escrita_fora_do_modo_simulado(
    valor: str, escreve: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations import bluez_dbus

    pedidos: list[str] = []

    def _executar(argumentos: Any) -> str:
        pedidos.append(argumentos[0])
        return "b true" if argumentos[0] == "get-property" else ""

    monkeypatch.setenv(bluez_dbus.RADIO_DE_VERDADE_NA_SUITE, "1")
    monkeypatch.setenv(CHAVE, valor)
    leitor = bluez_dbus.PeloBusctl(_executar)
    leitor.toca_o_sistema = True
    aparelho = "/org/bluez/hci0/dev_02_FE_00_00_00_01"

    leitor.propriedade(aparelho, bluez_dbus.APARELHO, "Trusted")
    escritas = [leitor.confiar(aparelho), leitor.desconectar(aparelho),
                leitor.chamar(aparelho, bluez_dbus.APARELHO, "Pair")]

    assert pedidos[0] == "get-property", "a leitura do BlueZ segue no modo simulado"
    assert (pedidos[1:] != []) is escreve, f"{SIMULADO_NAO_TOCA}: {pedidos}"
    assert all(e.nem_tentou for e in escritas) is not escreve


PAD_DE_PAPEL = "D-1912-O-SERVICO-SIMULADO-EMULA-COM-PAD-DE-PAPEL"
NASCEDOUROS_DE_HOJE = {
    "integrations/uhid_gamepad.py:_criar_o_device", "integrations/uhid_gamepad.py:_pedir_ao_broker",
    "integrations/uinput_gamepad.py:_create_device", "integrations/uinput_keyboard.py:start",
    "integrations/uinput_mouse.py:_o_no",
}


def _nasce_no(chamada: Any, fabricas: set[str]) -> bool:
    import ast

    funcao = chamada.func
    if isinstance(funcao, ast.Name):
        return funcao.id in fabricas
    if not isinstance(funcao, ast.Attribute):
        return False
    if funcao.attr == "montar_pad_usb":
        return True
    dono = funcao.value.id if isinstance(funcao.value, ast.Name) else ""
    if (dono, funcao.attr) in {("uinput", "Device"), ("evdev", "UInput")}:
        return True
    if (dono, funcao.attr) != ("os", "open") or not chamada.args:
        return False
    alvo = chamada.args[0]
    if isinstance(alvo, ast.Name):
        return "UHID" in alvo.id or "UINPUT" in alvo.id
    return isinstance(alvo, ast.Constant) and str(alvo.value).startswith(("/dev/uinput", "/dev/uhid"))


def _nascedouros() -> dict[str, bool]:
    import ast

    achados: dict[str, bool] = {}
    pacote = RAIZ / "src" / "hefesto_dualsense4unix"
    for arquivo in sorted(pacote.rglob("*.py")):
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if not isinstance(no, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            fabricas = {"UInput"} | {
                alvo.id for atrib in ast.walk(no) if isinstance(atrib, ast.Assign)
                if any(isinstance(n, ast.Name) and n.id == "UInput" for n in ast.walk(atrib.value))
                for alvo in atrib.targets if isinstance(alvo, ast.Name)}
            chamadas = [c for c in ast.walk(no) if isinstance(c, ast.Call)]
            if not any(_nasce_no(c, fabricas) for c in chamadas):
                continue
            guarda = any(
                (c.func.id if isinstance(c.func, ast.Name) else getattr(c.func, "attr", ""))
                == "fake_mode_enabled" for c in chamadas)
            achados[f"{arquivo.relative_to(pacote).as_posix()}:{no.name}"] = guarda
    return achados


def test_todo_criador_de_no_de_aparelho_passa_pela_guarda_do_modo_simulado() -> None:
    achados = _nascedouros()
    assert set(achados) >= NASCEDOUROS_DE_HOJE, f"a régua deixou de ver: {NASCEDOUROS_DE_HOJE - set(achados)}"
    sem_guarda = sorted(nome for nome, guarda in achados.items() if not guarda)
    assert sem_guarda == [], f"{PAD_DE_PAPEL}: nasce nó sem consultar o modo simulado em {sem_guarda}"


@pytest.mark.parametrize("valor,e_fake", [("0", False), ("1", True)])
def test_o_controle_e_o_fake_so_com_a_chave_em_um(
    valor: str, e_fake: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.core import backend_pydualsense
    from hefesto_dualsense4unix.daemon.main import build_controller
    from hefesto_dualsense4unix.testing import FakeController

    class _Real:
        pass

    monkeypatch.setattr(backend_pydualsense, "PyDualSenseController", _Real)
    monkeypatch.setenv(CHAVE, valor)

    assert isinstance(build_controller(), FakeController) is e_fake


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


arquivo_citado = _carregar("check_o_arquivo_citado_existe")


EXISTENTES = frozenset({
    "docs/guia.md", "src/pacote/servico.py", "tests/unit/test_o_servico_sobe.py", "docs/usage/figura.png",
})


def test_a_citacao_de_arquivo_e_de_teste_que_existem_passa() -> None:
    textos = {"docs/guia.md": (
        "O serviço mora em `src/pacote/servico.py:12` e em `src/pacote/`; a figura é [esta](usage/figura.png) "
        "e o [site](https://exemplo.org/x.md).\n"
        "A prova é `tests/unit/test_o_servico_sobe.py` (test_o_servico_sobe_sozinho) e `scripts/*.sh` não conta.\n"
        "A prova antiga é [`test_que_saiu_do_repositorio.py`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/"
        "blob/c0d5ee7b0f/tests/unit/test_que_saiu_do_repositorio.py).\n"
    )}
    assert arquivo_citado.achados(textos, EXISTENTES, "def test_o_servico_sobe_sozinho():\n    pass\n") == []


def test_o_arquivo_o_elo_e_o_teste_que_sairam_sao_acusados() -> None:
    textos = {"docs/guia.md": "Veja `scripts/sumiu.py`, [isto](usage/sumiu.png) e test_o_que_ninguem_escreveu.\n"}
    assert arquivo_citado.achados(textos, EXISTENTES, "") == [
        "docs/guia.md:1: scripts/sumiu.py não existe no repositório",
        "docs/guia.md:1: docs/usage/sumiu.png não existe no repositório",
        "docs/guia.md:1: o teste test_o_que_ninguem_escreveu não existe em tests/",
    ]


def test_o_pacote_novo_fora_do_mapa_e_acusado() -> None:
    existentes = frozenset({
        "src/hefesto_dualsense4unix/core/luz.py",
        "src/hefesto_dualsense4unix/novidade/coisa.py",
        "src/hefesto_dualsense4unix/__init__.py",
        "src/hefesto_dualsense4unix/locale/pt_BR/LC_MESSAGES/hefesto-dualsense4unix.mo",
    })
    mapa = "| falar com o controle | `core/` |\n"
    assert arquivo_citado.fora_do_mapa(mapa, existentes) == [
        ".github/CONTRIBUTING.md: o pacote novidade/ não está no mapa",
    ]
    assert arquivo_citado.fora_do_mapa(mapa + "| a novidade | `novidade/` |\n", existentes) == []


CABECALHO_DO_MAPA = "chave,controle,rotulo,ponte_alcanca,cabo_aciona,radio_aciona,prova\n"
PROVAS = {
    "tests/unit/test_o_servico_sobe.py": "luz.lightbar e toque.touchpad.\naudio.jack.volume\n",
    "docs/guia.md": "luz.lightbar\n",
    "tests/mordidas/luz.json": "luz.lightbar\n",
}


def _paridade(linhas: str, teto: int) -> list[str]:
    existentes = EXISTENTES | {"tests/mordidas/luz.json"}
    return arquivo_citado.paridade_sem_prova(CABECALHO_DO_MAPA + linhas, existentes, PROVAS.__getitem__, teto)


def test_a_afirmacao_de_transporte_sem_prova_e_acusada_em_todo_controle() -> None:
    certo = (
        "luz.lightbar,dualsense,Barra de luz,,sim,sim,tests/unit/test_o_servico_sobe.py\n"
        "toque.touchpad,dualsense,Touchpad,,sim,não,tests/unit/test_o_servico_sobe.py\n"
        "toque.touchpad,pro,Touchpad,,sim,não,a-provar\n"
        "vibracao.rumble,sn30,Vibração,,não,não,\n"
    )
    assert _paridade(certo, 1) == []
    errado = (
        "luz.lightbar,dualsense,Barra de luz,,sim,parcial,\n"
        "toque.touchpad,pro,Touchpad,,não,sim,tests/unit/test_que_sumiu.py\n"
        "vibracao.rumble,sn30,Vibração,,sim,sim,tests/unit/test_o_servico_sobe.py\n"
        "luz.player,sn30,Luz do jogador,,sim,sim,docs/guia.md\n"
        "luz.lightbar,pro,Barra de luz,,sim,sim,tests/mordidas/luz.json\n"
        "audio.jack,pro,Fone,,sim,sim,tests/unit/test_o_servico_sobe.py\n"
        "luz,dualsense,Luz,,sim,sim,tests/unit/test_o_servico_sobe.py\n"
        "audio.jack,dualsense,Fone,,sim,sim,a-provar\n"
        "audio.mic,sn30,Microfone,,não,sim,a-provar\n"
        "audio.volta,dualsense,Leitura de volta,,não,parcial,a-provar\n"
    )
    mapa = "docs/data/mapa-controles.csv"
    assert _paridade(errado, 1) == [
        f"{mapa}: `luz.lightbar` (`dualsense`) afirma `sim` sem prova",
        f"{mapa}: a prova `tests/unit/test_que_sumiu.py` não existe",
        f"{mapa}: a prova `tests/unit/test_o_servico_sobe.py` não fala de `vibracao.rumble`",
        f"{mapa}: a prova `docs/guia.md` não é um teste de tests/",
        f"{mapa}: a prova `tests/mordidas/luz.json` não é um teste de tests/",
        f"{mapa}: a prova `tests/unit/test_o_servico_sobe.py` não fala de `audio.jack`",
        f"{mapa}: a prova `tests/unit/test_o_servico_sobe.py` não fala de `luz`",
        f"{mapa}: `audio.volta` (`dualsense`) é `a-provar` sem afirmar `sim`",
        f"{mapa}: 3 células `a-provar`, acima do teto 1",
    ], "D-2112-A-PROVA-MORA-EM-TESTS"
    assert _paridade(certo, 2) == [
        f"{mapa}: 1 células `a-provar`; baixe o TETO_A_PROVAR de 2 para 1",
    ], "D-2112-O-TETO-DO-A-PROVAR-SO-DESCE"


def test_o_mapa_verdadeiro_tem_prova_e_os_leitores_nao_veem_a_coluna_nova(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations import canal_sem_imu
    from hefesto_dualsense4unix.interface import mesa_viva

    caminho = RAIZ / "docs" / "data" / "mapa-controles.csv"
    texto = caminho.read_text(encoding="utf-8")
    existentes = frozenset(subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True,
                                          check=True).stdout.splitlines())
    assert arquivo_citado.paridade_sem_prova(texto, existentes) == []
    linhas = list(csv.reader(texto.splitlines()))
    assert linhas[0] == CABECALHO_DO_MAPA.strip().split(",")
    sem_prova = tmp_path / "mapa-controles.csv"
    with sem_prova.open("w", encoding="utf-8", newline="") as arq:
        csv.writer(arq, lineterminator="\n").writerows(linha[:-1] for linha in linhas)
    com_coluna = (mesa_viva._carregar_mapa(), canal_sem_imu.linhas_do_mapa())
    monkeypatch.setattr(mesa_viva, "ler_arquivo_do_repo", lambda _nome: sem_prova.read_text(encoding="utf-8"))
    monkeypatch.setattr(canal_sem_imu, "MAPA", sem_prova)
    assert com_coluna == (mesa_viva._carregar_mapa(), canal_sem_imu.linhas_do_mapa())
    assert com_coluna[1] == canal_sem_imu.DEZ_LINHAS_CONGELADAS


CITACAO = re.compile(r"\btests/(?:unit|core)/test_\w+\.py\b")


DESENHO = re.compile(r"^src/hefesto_dualsense4unix/interface/aba\d\d\.py$")


def _versionados():
    saida = subprocess.run(["git", "-C", str(RAIZ), "ls-files", "-z"], check=True, capture_output=True).stdout
    return [nome for nome in saida.decode().split("\0") if nome]


def _citacoes_mortas(raiz, arquivos):
    mortas = []
    for nome in arquivos:
        if nome.startswith("tests/") or nome.endswith(".md") or DESENHO.match(nome) or not (raiz / nome).is_file():
            continue
        try:
            texto = (raiz / nome).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        mortas += [f"{nome}: {citado}" for citado in sorted(set(CITACAO.findall(texto)))
                   if not (raiz / citado).is_file()]
    return mortas


def test_ninguem_cita_arquivo_de_teste_que_nao_existe():
    assert _citacoes_mortas(RAIZ, _versionados()) == []


def test_a_citacao_de_teste_que_saiu_e_acusada(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "tests" / "unit").mkdir(parents=True)
    (tmp_path / "tests" / "unit" / "test_vivo.py").write_text("", encoding="utf-8")
    (tmp_path / "docs" / "nota.txt").write_text(
        "ver tests/unit/test_vivo.py e tests/unit/test_que_saiu.py\n", encoding="utf-8")
    assert _citacoes_mortas(tmp_path, ["docs/nota.txt"]) == ["docs/nota.txt: tests/unit/test_que_saiu.py"]


COMANDO_CITADO = re.compile(r"`hefesto ([a-z-]+)(?: ([a-z-]+))?(?: [^`]*)?`")


def _comandos_ausentes(descricoes, app):
    raiz = {c.name or c.callback.__name__ for c in app.registered_commands}
    grupos = {g.name: {c.name or c.callback.__name__ for c in g.typer_instance.registered_commands}
              for g in app.registered_groups}
    return [f"{chave}: hefesto {' '.join(filter(None, citado))}"
            for chave, descricao in descricoes
            for citado in COMANDO_CITADO.findall(descricao)
            if not (citado[0] in raiz and not citado[1]) and citado[1] not in grupos.get(citado[0], ())]


def test_o_comando_citado_na_memoria_dos_controles_existe():
    from hefesto_dualsense4unix.cli.app import app
    from hefesto_dualsense4unix.utils.memoria_dos_controles import CLASSIFICACAO

    descricoes = [(chave, descricao) for chave, (_, descricao) in CLASSIFICACAO.items()]
    assert _comandos_ausentes(descricoes, app) == []
    assert _comandos_ausentes([("x.flag", "ligado por `hefesto plugin ligar`"),
                               ("y.flag", "e por `hefesto plugin ligar --tudo`")], app) == [
        "x.flag: hefesto plugin ligar", "y.flag: hefesto plugin ligar"]


@pytest.mark.skipif(not (RAIZ / ".venv").is_dir(), reason="o run.sh pede a .venv do instalador")
def test_o_smoke_roda_num_lar_proprio(tmp_path: Path) -> None:
    casa = tmp_path / "casa"
    casa.mkdir()
    ambiente = {k: v for k, v in os.environ.items()
                if not k.startswith("XDG_") and k != "HEFESTO_DUALSENSE4UNIX_SKIP_PRESET_SEED"}
    ambiente.update(
        HOME=str(casa),
        XDG_CONFIG_HOME=str(casa / "config"),
        XDG_STATE_HOME=str(casa / "state"),
        XDG_DATA_HOME=str(casa / "data"),
        HEFESTO_DUALSENSE4UNIX_SMOKE_DURATION="0.5",
    )
    saida = subprocess.run(["bash", "run.sh", "--smoke"], cwd=RAIZ, env=ambiente,
                           capture_output=True, text=True, timeout=120)
    assert saida.returncode == 0
    assert re.search(r"poll\.tick = [1-9]", saida.stdout), "o ensaio terminou sem um tique: não provou nada"
    assert list(casa.iterdir()) == []


def _ambiente_de_casa_nova(casa: Path, **extra: str) -> dict[str, str]:
    ambiente = {k: v for k, v in os.environ.items()
                if not k.startswith("XDG_") and k not in ("HEFESTO_DUALSENSE4UNIX_SKIP_PRESET_SEED",
                                                          "HEFESTO_NA_TELA", CHAVE,
                                                          "HEFESTO_DUALSENSE4UNIX_IPC_SOCKET_NAME")}
    ambiente.update(HOME=str(casa), XDG_CONFIG_HOME=str(casa / "config"),
                    XDG_STATE_HOME=str(casa / "state"), XDG_DATA_HOME=str(casa / "data"), **extra)
    return ambiente


def _conferir_o_fim_do_dev(saida: subprocess.CompletedProcess[str], casa: Path) -> None:
    assert saida.returncode == 0, saida.stdout + saida.stderr
    servico = re.search(r"\[dev\] serviço simulado: PID (\d+), lar (\S+)", saida.stdout)
    janela = re.search(r"\[dev\] janela: PID (\d+)", saida.stdout)
    assert servico and janela, saida.stdout
    assert not Path(f"/proc/{servico.group(1)}").exists(), "o serviço simulado sobreviveu ao fim"
    assert not Path(f"/proc/{janela.group(1)}").exists(), "a janela sobreviveu ao fim"
    assert not Path(servico.group(2)).exists(), "o lar provisório ficou"
    assert list(casa.iterdir()) == []


@pytest.mark.skipif(not (RAIZ / ".venv").is_dir(), reason="o run.sh pede a .venv do instalador")
def test_o_modo_de_desenvolvimento_sobe_e_limpa_sem_tocar_a_casa(tmp_path: Path) -> None:
    casa = tmp_path / "casa"
    casa.mkdir()
    foto = tmp_path / "janela.png"
    saida = subprocess.run(
        ["bash", "run.sh", "--dev", "--oculta", "--segundos", "4", "--foto", str(foto)],
        cwd=RAIZ, env=_ambiente_de_casa_nova(casa, HEFESTO_DUALSENSE4UNIX_DEV_DURATION="20"),
        capture_output=True, text=True, timeout=180)
    _conferir_o_fim_do_dev(saida, casa)
    assert foto.stat().st_size > 0


_SERVICO_DE_MENTIRA = """#!{python}
import json, os, socket, sys, time
chaves = ("HOME", "HEFESTO_DUALSENSE4UNIX_FAKE", "HEFESTO_DUALSENSE4UNIX_FAKE_TRANSPORT")
with open(os.environ["RELATO_DO_SERVICO"], "w") as relato:
    json.dump({{"args": sys.argv[1:], **{{c: os.environ.get(c) for c in chaves}}}}, relato)
pasta = os.path.join(os.environ["XDG_RUNTIME_DIR"], "produto")
os.makedirs(pasta)
soquete = socket.socket(socket.AF_UNIX)
soquete.bind(os.path.join(pasta, os.environ["HEFESTO_DUALSENSE4UNIX_IPC_SOCKET_NAME"]))
time.sleep(600)
"""

_JANELA_DE_MENTIRA = """import json, os, sys, time
soquete = os.path.join(os.environ["XDG_RUNTIME_DIR"], "produto",
                       os.environ["HEFESTO_DUALSENSE4UNIX_IPC_SOCKET_NAME"])
chaves = ("HOME", "HEFESTO_DUALSENSE4UNIX_FAKE", "HEFESTO_DUALSENSE4UNIX_FAKE_TRANSPORT")
with open(os.environ["RELATO_DA_JANELA"], "w") as relato:
    json.dump({{"args": sys.argv[1:], "servico_de_pe": os.path.exists(soquete),
               **{{c: os.environ.get(c) for c in chaves}}}}, relato)
time.sleep(600)
"""


def _arvore_com_dubles(raiz: Path) -> None:
    python = Path("/usr/bin/python3") if Path("/usr/bin/python3").exists() else Path(sys.executable)
    versao = subprocess.run([str(python), "-c", "import sys;print('%d.%d.%d'%sys.version_info[:3])"],
                            capture_output=True, text=True, check=True).stdout.strip()
    (raiz / "scripts" / "lib").mkdir(parents=True)
    for arquivo in ("run.sh", "scripts/lib/saude_da_venv.sh"):
        (raiz / arquivo).write_text((RAIZ / arquivo).read_text(encoding="utf-8"), encoding="utf-8")
    (raiz / "scripts" / "abrir_interface.py").write_text(_JANELA_DE_MENTIRA.format(), encoding="utf-8")
    binarios = raiz / ".venv" / "bin"
    binarios.mkdir(parents=True)
    (raiz / ".venv" / "pyvenv.cfg").write_text(f"home = {python.parent}\nversion = {versao}\n",
                                                encoding="utf-8")
    (binarios / "python").symlink_to(python)
    (binarios / "activate").write_text(f'export PATH="{binarios}:$PATH"\n', encoding="utf-8")
    servico = binarios / "hefesto-dualsense4unix"
    servico.write_text(_SERVICO_DE_MENTIRA.format(python=python), encoding="utf-8")
    servico.chmod(0o755)


@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_o_modo_de_desenvolvimento_encerra_pelo_pid_o_que_subiu(tmp_path: Path, transporte: str) -> None:
    raiz, casa, relato = tmp_path / "arvore", tmp_path / "casa", tmp_path / "relato.json"
    do_servico = tmp_path / "servico.json"
    raiz.mkdir()
    casa.mkdir()
    _arvore_com_dubles(raiz)
    saida = subprocess.run(
        ["bash", "run.sh", "--dev", f"--{transporte}", "--oculta", "--segundos", "4"], cwd=raiz,
        env=_ambiente_de_casa_nova(casa, HEFESTO_DUALSENSE4UNIX_DEV_DURATION="2",
                                   RELATO_DA_JANELA=str(relato), RELATO_DO_SERVICO=str(do_servico)),
        capture_output=True, text=True, timeout=60)
    _conferir_o_fim_do_dev(saida, casa)
    visto = json.loads(relato.read_text(encoding="utf-8"))
    lar = re.search(r"lar (\S+)", saida.stdout)
    assert lar and visto["HOME"] == lar.group(1)
    simulado = {"HOME": lar.group(1), "HEFESTO_DUALSENSE4UNIX_FAKE": "1",
                "HEFESTO_DUALSENSE4UNIX_FAKE_TRANSPORT": transporte}
    assert visto == {"args": ["--oculta", "--segundos", "4"], "servico_de_pe": True, **simulado}
    assert json.loads(do_servico.read_text(encoding="utf-8")) == {
        "args": ["daemon", "start", "--foreground"], **simulado}, SIMULADO_NAO_TOCA


@pytest.mark.parametrize(("simulado", "esperado"), [
    ("1", ["piloto"]),
    ("", ["bandeja", "serviço", "baixar", "conferir", "piloto"]),
])
def test_a_janela_do_modo_simulado_nao_sobe_bandeja_servico_nem_atualizacao(
        monkeypatch: pytest.MonkeyPatch, simulado: str, esperado: list[str]) -> None:
    from hefesto_dualsense4unix.app import arranque
    from hefesto_dualsense4unix.app.actions import atos_da_bandeja, atualizador, versao_ao_abrir
    from hefesto_dualsense4unix.interface import abrir as ai

    chamados: list[str] = []
    monkeypatch.setenv("HEFESTO_NA_TELA", "1")
    monkeypatch.setenv(CHAVE, simulado)
    monkeypatch.setattr(sys, "argv", list(sys.argv))
    monkeypatch.setattr(arranque, "sanear_loaders_do_gdk_pixbuf", lambda: False)
    monkeypatch.setattr(ai, "diario_da_janela", lambda: None)
    monkeypatch.setattr(ai, "achar_o_piloto", lambda: "piloto_de_mentira")
    monkeypatch.setattr(ai, "tomar_a_vez", lambda _a: "")
    monkeypatch.setattr(ai, "vestir_a_identidade", lambda _c: [])
    monkeypatch.setattr(ai.runpy, "run_module", lambda *_a, **_k: chamados.append("piloto"))
    monkeypatch.setattr(ai, "trazer_o_servico", lambda: chamados.append("serviço"))
    monkeypatch.setattr(atos_da_bandeja, "garantir_a_bandeja", lambda *_a, **_k: chamados.append("bandeja"))
    monkeypatch.setattr(atualizador, "conferir_ao_abrir", lambda *_a, **_k: chamados.append("conferir"))
    monkeypatch.setattr(versao_ao_abrir, "baixar_ao_abrir", lambda *_a, **_k: chamados.append("baixar"))
    assert ai.abrir([]) == 0
    assert chamados == esperado


def test_a_preparacao_do_ambiente_nao_pede_senha(tmp_path: Path) -> None:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "dev_bootstrap.sh").write_text(
        (RAIZ / "scripts" / "dev_bootstrap.sh").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "scripts" / "lib").mkdir()
    (tmp_path / "scripts" / "lib" / "saude_da_venv.sh").write_text(
        (RAIZ / "scripts" / "lib" / "saude_da_venv.sh").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / ".venv" / "bin").mkdir(parents=True)
    (tmp_path / ".venv" / "bin" / "activate").write_text("", encoding="utf-8")
    saida = subprocess.run(
        ["bash", "-c", 'sudo() { echo CHAMOU-SUDO; }; python3() { :; }; pip() { :; }; '
                       'export -f sudo python3 pip; . scripts/dev_bootstrap.sh --with-tray'],
        cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert "CHAMOU-SUDO" not in saida.stdout + saida.stderr
    assert "Bootstrap concluído." in saida.stdout, saida.stdout + saida.stderr
    assert "HEFESTO_NA_TELA=1 ./run.sh --dev" in saida.stdout


@pytest.mark.parametrize(("distro", "comando", "pacote"), [
    ('ID=pop\nID_LIKE="ubuntu debian"', "sudo apt install", "libhidapi-dev"),
    ("ID=endeavouros\nID_LIKE=arch", "sudo pacman -S --needed", "xorg-server-xvfb"),
    ("ID=fedora", "sudo dnf install", "hidapi-devel"),
    ('ID=opensuse-tumbleweed\nID_LIKE="opensuse suse"', None, "libhidapi-dev"),
])
def test_a_preparacao_diz_o_que_falta_no_idioma_de_cada_distribuicao(
        tmp_path: Path, distro: str, comando: str | None, pacote: str) -> None:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "dev_bootstrap.sh").write_text(
        (RAIZ / "scripts" / "dev_bootstrap.sh").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "scripts" / "lib").mkdir()
    (tmp_path / "scripts" / "lib" / "saude_da_venv.sh").write_text(
        (RAIZ / "scripts" / "lib" / "saude_da_venv.sh").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / ".venv" / "bin").mkdir(parents=True)
    (tmp_path / ".venv" / "bin" / "activate").write_text("", encoding="utf-8")
    (tmp_path / "os-release").write_text(distro + "\n", encoding="utf-8")
    (tmp_path / "vazio").mkdir()
    saida = subprocess.run(
        ["/bin/bash", "-c", 'sudo() { echo CHAMOU-SUDO; }; python3() { [ "$1" != -c ]; }; pip() { :; }; '
                            'export -f sudo python3 pip; . scripts/dev_bootstrap.sh --with-tray'],
        cwd=tmp_path, capture_output=True, text=True, timeout=60,
        env={"PATH": str(tmp_path / "vazio"), "HEFESTO_DUALSENSE4UNIX_OS_RELEASE": str(tmp_path / "os-release")})
    linha = next((li for li in saida.stdout.splitlines() if "faltam bibliotecas" in li), "")
    assert "CHAMOU-SUDO" not in saida.stdout + saida.stderr
    assert "Bootstrap concluído." in saida.stdout, saida.stdout + saida.stderr
    assert pacote in linha, saida.stdout
    if comando is None:
        assert "sudo" not in linha, linha
    else:
        assert f"{comando} " in linha, linha
