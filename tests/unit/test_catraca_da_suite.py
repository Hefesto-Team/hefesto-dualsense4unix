from __future__ import annotations

import ast
import asyncio
import contextlib
import csv
import gzip
import importlib.util
import json
import os
import pwd
import re
import shutil
import signal
import subprocess
import sys
import sysconfig
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from hefesto_dualsense4unix.core import system_check
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.integrations import a_acl_do_login
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import i18n
from tests.conftest import EXIGE_GTK_REAL, MOTIVO_SEM_SERVIDOR_GRAFICO

RAIZ = Path(__file__).resolve().parents[2]
CSV = RAIZ / "docs" / "data" / "mapa-da-suite.csv"
TETO_DE_ARQUIVOS = 43


@pytest.fixture(autouse=True)
def _o_pytest_de_dentro_nao_herda_o_filtro(monkeypatch):
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)


def _roteiro(nome):
    molde = importlib.util.spec_from_file_location(nome, RAIZ / "scripts" / f"{nome}.py")
    modulo = importlib.util.module_from_spec(molde)
    sys.modules[nome] = modulo
    molde.loader.exec_module(modulo)
    return modulo


def _run(comando, **opcoes):
    return subprocess.run(comando, capture_output=True, text=True, **opcoes)


MAPA = _roteiro("mapa_da_suite")


def _linhas():
    with CSV.open(encoding="utf-8", newline="") as aberto:
        return list(csv.DictReader(aberto))


def _arquivos_de_teste():
    return [a.relative_to(RAIZ).as_posix() for a in MAPA.arquivos_de_teste(RAIZ)]


def _das_areas():
    return {MAPA.arquivo_da_area(area): area for area in MAPA.NOMES_DAS_AREAS}


@pytest.mark.regra_da_casa
def test_as_areas_nao_passam_do_teto():
    assert len(MAPA.NOMES_DAS_AREAS) <= TETO_DE_ARQUIVOS
    assert len(set(MAPA.NOMES_DAS_AREAS)) == len(MAPA.NOMES_DAS_AREAS)


@pytest.mark.regra_da_casa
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


UM = "def test_um():\n    pass\n"


def _escreve(raiz, arquivos):
    for nome, texto in arquivos.items():
        (raiz / nome).parent.mkdir(parents=True, exist_ok=True)
        (raiz / nome).write_text(texto, encoding="utf-8")
    return raiz


def test_o_classificador_decide_pelo_nome_pelos_imports_e_pela_mao(tmp_path):
    (tmp_path / "docs" / "data").mkdir(parents=True)
    do_radio = "from hefesto_dualsense4unix.integrations import bluez_dbus\n\n\ndef test_um():\n    assert bluez_dbus.X\n"
    _escreve(tmp_path, {
        **{f"src/hefesto_dualsense4unix/{m}": "X = 1\n" for m in ("integrations/bluez_dbus.py", "core/rumble.py",
                                                                  "profiles/loader.py")},
        **{f"tests/unit/test_{n}.py": do_radio for n in ("a_08_qualquer_coisa", "quem_importa_decide")},
        **{f"tests/unit/test_{n}.py": "def test_um():\n    assert True\n" for n in ("sem_pista", "resolvido")},
        MAPA.A_MAO: "arquivo,area,porque\ntests/unit/test_resolvido.py,perfis,lido\n",
    })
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


def _m(letra, *antigos):
    return {"o_que": f"a cura {letra}", "arquivo": "src/alvo.py", "de": f"cura_{letra}", "para": "nada",
            "antigos": [f"tests/unit/test_velho_{v}.py" for v in antigos or letra]}


def _arvore_de_mentira(tmp_path, novo="cura_a", mordidas=None, nao_mordem=()):
    raiz = _escreve(tmp_path / "arvore", {
        "src/alvo.py": "cura_a\ncura_b\n", "tests/unit/test_velho_a.py": "cura_a\n",
        "tests/unit/test_velho_b.py": "cura_b\n", "tests/unit/test_radio.py": novo + "\n",
        "ferramenta/rodar.py": RODADOR_DE_MENTIRA,
        "docs/data/mapa-da-suite.csv": "arquivo,area\ntests/unit/test_velho_a.py,radio\n"
                                       "tests/unit/test_velho_b.py,radio\ntests/unit/test_radio.py,radio\n",
        "tests/mordidas/radio.json": json.dumps({"mordidas": mordidas or [_m("a")], "nao_mordem": list(nao_mordem)}),
    })
    subprocess.run(["git", "init", "-q", str(raiz)], check=True)
    return raiz


def _provar(raiz, antes=""):
    return _run(["bash", "-c", f'unset VEZ_NA_ILHA VEZ_COM_AS_VAGAS; {antes} exec "$@"', "_", sys.executable, str(TROCA),
                 "provar", "radio", "--raiz", str(raiz), "--rodador", f"{sys.executable} ferramenta/rodar.py"])


def _inteira(tmp_path):
    return _arvore_de_mentira(tmp_path, "cura_a\ncura_b", [*map(_m, "ab")])


def _recusa(raiz, *ditos):
    feito = _provar(raiz)
    assert feito.returncode == 1 and all(d in feito.stdout for d in ditos)


def test_a_prova_da_mordida_pede_uma_vaga_so(tmp_path):
    raiz = _escreve(_inteira(tmp_path), {
        "docs/process/ferramentas-da-leva/vez-do-pytest.sh": 'echo FILA; "$@"',
        "ferramenta/rodar.py": "import os\nassert not os.getenv('TROCA_NA_VAGA')\n" + RODADOR_DE_MENTIRA})
    for vez in "", "VEZ_NA_ILHA=1", "VEZ_COM_AS_VAGAS=1", f"exec 9> {tmp_path}/vaga-1;":
        feito = _provar(raiz, vez)
        assert (feito.returncode, feito.stdout.count("FILA")) == (0, not vez), vez


def test_a_troca_recusa_o_antigo_que_ficou_sem_mordida(tmp_path):
    _recusa(_arvore_de_mentira(tmp_path), "SEM MORDIDA tests/unit/test_velho_b.py", "ok     #0")


def test_a_troca_aprova_quando_o_novo_reprova_onde_cada_antigo_reprovava(tmp_path):
    raiz = _inteira(tmp_path)
    alvo = raiz / "src/alvo.py"
    antes = alvo.read_bytes()
    assert _provar(raiz).returncode == 0
    assert alvo.read_bytes() == antes


def test_a_troca_recusa_o_arquivo_novo_que_passa_com_a_cura_arrancada(tmp_path):
    _recusa(_arvore_de_mentira(tmp_path, mordidas=[_m("b")]), "o arquivo novo passou")


def test_a_troca_recusa_a_mordida_que_o_antigo_nao_sentia(tmp_path):
    _recusa(_arvore_de_mentira(tmp_path, mordidas=[_m("a", "a", "b")]), "antigo que não reprova tests/unit/test_velho_b.py")


def test_a_troca_recusa_o_antigo_da_ficha_que_o_mapa_poe_noutra_area(tmp_path):
    raiz = _arvore_de_mentira(tmp_path, novo="cura_a\ncura_b", mordidas=[_m("a", "a", "c"), _m("b")])
    mapa = raiz / "docs/data/mapa-da-suite.csv"
    _escreve(raiz, {"tests/unit/test_velho_c.py": "cura_a\n",
                    "docs/data/mapa-da-suite.csv": mapa.read_text(encoding="utf-8") + "tests/unit/test_velho_c.py,perfis\n"})
    _recusa(raiz, "FORA DA ÁREA tests/unit/test_velho_c.py")


BALANCA = """import sys
from pathlib import Path
voltas = Path("voltas")
voltas.write_text((voltas.read_text() if voltas.exists() else "") + "x")
if len(voltas.read_text()) <= CAI:
    log = Path("lote.log").resolve()
    log.write_text("___ test_b[a b] ___\\n_ _ _ _\\nE   ValueError: tremeu\\n")
    print(f"FALHA {log}\\nFAILED tests/unit/test_radio.py::test_b[a b] - Val...")
    sys.exit(1)
"""


@pytest.mark.parametrize("cai, rc", [(1, 0), (2, 1)])
def test_a_base_vermelha_diz_o_teste_e_o_erro_e_ganha_uma_segunda_volta(tmp_path, cai, rc):
    raiz = _arvore_de_mentira(tmp_path, novo="cura_a\ncura_b", mordidas=[_m("a"), _m("b")])
    _escreve(raiz, {"ferramenta/rodar.py": BALANCA.replace("CAI", str(cai)) + RODADOR_DE_MENTIRA})
    feito, nome = _provar(raiz), "tests/unit/test_radio.py::test_b[a b]"
    assert (feito.returncode, feito.stdout.count(f"  {nome}: ValueError: tremeu")) == (rc, cai)
    assert (f"instável: {nome}" in feito.stdout.split("ok     #1")[-1]) is (cai == 1)


def test_a_guarda_do_gi_fixa_o_gtk_3_quando_o_gi_ja_chegou_sem_o_gtk():
    pytest.importorskip("gi")
    roteiro = (
        "import gi\n"
        "from gi.repository import GLib\n"
        "from tests.conftest import exigir_gi_real\n"
        "exigir_gi_real('a guarda')\n"
        "from gi.repository import Gtk\n"
        "print(Gtk.get_major_version())\n"
    )
    ambiente = {**os.environ, "PYTHONPATH": f"{RAIZ}{os.pathsep}{RAIZ / 'src'}"}
    feito = _run([sys.executable, "-c", roteiro], cwd=RAIZ, env=ambiente, timeout=60)
    assert feito.returncode == 0
    assert feito.stdout.split()[-1] == "3"


RODADOR_QUE_OLHA_A_COPIA = RODADOR_DE_MENTIRA.replace("if any(", """if Path("tests/mordidas/radio.json").exists()
         or a not in subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.split()
         or any(""").replace("import sys", "import subprocess, sys")


def test_a_copia_responde_ao_git_como_a_arvore_e_ainda_nao_tem_a_area_trocada(tmp_path):
    raiz = _escreve(_inteira(tmp_path), {"ferramenta/rodar.py": RODADOR_QUE_OLHA_A_COPIA})
    subprocess.run(["git", "-C", str(raiz), "add", "src", "tests"], check=True)
    assert _provar(raiz).returncode == 0
    assert (raiz / "tests/mordidas/radio.json").is_file()


def test_a_copia_leva_o_atalho_versionado_e_deixa_o_solto(tmp_path):
    raiz = _escreve(_arvore_de_mentira(tmp_path), {"dados/fonte.ttf": "fonte\n"})
    (raiz / "src/fontes").symlink_to("../dados")
    (raiz / "src/fora").symlink_to(tmp_path)
    subprocess.run(["git", "-C", str(raiz), "add", "dados", "src/fontes", "src/alvo.py"], check=True)
    copia = tmp_path / "copia"
    copia.mkdir()
    _roteiro("troca_de_area").copiar(raiz, copia)
    assert os.readlink(copia / "src/fontes") == "../dados"
    assert (copia / "src/fontes/fonte.ttf").read_text(encoding="utf-8") == "fonte\n"
    assert not (copia / "src/fora").exists() and not (copia / "src/fora").is_symlink()
    rastreados = _run(["git", "-C", str(copia), "ls-files", "-s", "src/fontes"], check=True).stdout
    assert rastreados.startswith("120000 ")


def test_o_antigo_dispensado_aparece_para_quem_coordena(tmp_path):
    raiz = _arvore_de_mentira(
        tmp_path, nao_mordem=[{"arquivo": "tests/unit/test_velho_b.py", "porque": "mede só texto"}])
    feito = _provar(raiz)
    assert feito.returncode == 0
    assert "NÃO MORDE (a conferir por quem coordena) tests/unit/test_velho_b.py" in feito.stdout


def test_o_nome_repetido_no_arquivo_novo_e_acusado():
    texto = "def test_a():\n    pass\n\n\ndef test_a():\n    pass\n\n\nclass TestB:\n    def test_c(self):\n        pass\n\n    def test_c(self):\n        pass\n"
    assert _roteiro("troca_de_area").repetidos(texto) == ["TestB.test_c", "módulo.test_a"]



def test_a_saida_cortada_no_meio_do_acento_ainda_diz_o_vermelho(tmp_path):
    fala = tmp_path / "fala.py"
    fala.write_text("import sys\nsys.stdout.buffer.write(b'FAILED test_x.py::test_y\\n\\xc3')\n", encoding="utf-8")
    codigo, dito = _roteiro("troca_de_area").correr(tmp_path, [], f"{sys.executable} {fala}", sys.executable)
    assert codigo == 0 and "test_x.py::test_y" in dito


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


@pytest.mark.regra_da_casa
def test_os_arquivos_de_teste_so_descem_ate_o_teto():
    vivos = set(_arquivos_de_teste())
    antigos = {linha["arquivo"] for linha in _linhas()} & vivos - set(_das_areas())
    assert len(vivos) <= len(antigos) + TETO_DE_ARQUIVOS
    if not antigos:
        assert len(vivos) <= TETO_DE_ARQUIVOS


def test_os_apoios_dos_testes_so_descem():
    assert len(_apoios()) <= APOIOS_NO_MAXIMO


def test_o_roteiro_do_mapa_recusa_arquivo_de_teste_novo(tmp_path):
    _escreve(tmp_path, {"tests/unit/test_velho.py": UM})
    (tmp_path / "docs/data").mkdir(parents=True)

    def rodar():
        return _run([sys.executable, str(RAIZ / "scripts/mapa_da_suite.py"), "--raiz", str(tmp_path)])
    assert rodar().returncode == 0
    mapa = tmp_path / "docs/data/mapa-da-suite.csv"
    antes = mapa.read_text(encoding="utf-8")
    _escreve(tmp_path, {"tests/unit/test_novo.py": UM})
    feito = rodar()
    assert feito.returncode == 1 and "tests/unit/test_novo.py" in feito.stderr
    assert mapa.read_text(encoding="utf-8") == antes
    (tmp_path / "tests/unit/test_novo.py").unlink()
    _escreve(tmp_path, {"tests/unit/test_aba06_navegacao.py": UM})
    assert rodar().returncode == 0


def test_o_mapa_conta_so_o_que_o_git_tem(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], capture_output=True, check=True)
    git("init", "-q")
    _escreve(tmp_path, {**{f"tests/unit/{n}.py": UM for n in ("test_versionado", "test_sem_add", "test_ignorado",
                                                              "apoio_ignorado")},
                        "tests/conftest.py": "", ".gitignore": "tests/unit/*ignorado.py\ntests/conftest.py\n"})
    git("add", ".gitignore", "tests/unit/test_versionado.py")
    vistos = [a.relative_to(tmp_path).as_posix() for a in MAPA.arquivos_dos_testes(tmp_path)]
    assert vistos == ["tests/unit/test_sem_add.py", "tests/unit/test_versionado.py"]
    linhas = list(csv.DictReader(MAPA.io.StringIO(MAPA.gerar(tmp_path))))
    assert [linha["arquivo"] for linha in linhas] == vistos
    assert _roteiro("troca_de_area").sobras(tmp_path) == []
    _escreve(tmp_path, {"tests/unit/apoio_do_conftest.py": "", "tests/conftest.py": "import apoio_do_conftest\n"})
    assert _roteiro("troca_de_area").sobras(tmp_path) == ["tests/unit/apoio_do_conftest.py"]
    (tmp_path / "tests/unit/apoio_do_conftest.py").unlink()
    monkeypatch.setitem(globals(), "RAIZ", tmp_path)
    assert _arquivos_de_teste() == vistos and _apoios() == []
    (tmp_path / "sem-git").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "sem-git"))
    assert len(MAPA.arquivos_dos_testes(tmp_path)) == 5


SCRIPT = RAIZ / "scripts" / "rodar-a-suite.sh"


def _pasta(raiz, nome, horas):
    pasta = raiz / nome
    (pasta / "dentro").mkdir(parents=True)
    (pasta / "dentro" / "lote-000.log").write_text("FAILED x\n")
    quando = time.time() - horas * 3600
    os.utime(pasta, (quando, quando))
    return pasta


def _rodar(raiz, dono):
    env = {**os.environ, "RAIZ_DO_TMP": str(raiz), "LISTAR_O_WEBKIT": "1", "USER": dono, "VEZ_DA_SUITE": "/bin/false"}
    assert _run(["bash", str(SCRIPT), "tests/conftest.py"], cwd=RAIZ, env=env, timeout=60).returncode == 0


def test_a_pasta_de_mais_de_um_dia_some_e_a_de_hoje_fica(tmp_path):
    tmp_path = tmp_path / "tmp"
    tmp_path.mkdir()
    for nome, horas in (("suite-velha", 30), ("suite-nova", 2), ("outra-coisa", 30)):
        _pasta(tmp_path, nome, horas)
    _rodar(tmp_path, os.environ.get("USER") or _run(["id", "-un"]).stdout.strip())
    assert sorted(p.name for p in tmp_path.iterdir()) == ["outra-coisa", "suite-nova"]


def test_a_pasta_velha_de_outro_usuario_fica(tmp_path):
    velha = _pasta(tmp_path, "suite-velha", 30)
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
    feito = _run(["bash", str(SCRIPT), "--lote", str(lote)], cwd=RAIZ, env={**os.environ, "HEFESTO_PY": sys.executable},
                 timeout=120)
    assert Path(f"{lote}.log").is_file()
    assert feito.returncode == 0
    visto = marca.read_text()
    assert len(visto) <= 20
    assert not Path(visto).exists()
    assert not (funda / "4294967295-documentos-t3.txt").exists()


O_TETO_CONTA_O_PROCESSAMENTO = "D-2112-O-TETO-DO-LOTE-CONTA-O-PROCESSAMENTO-E-O-RELOGIO-SO-PEGA-O-TRAVADO"
A_LISTA_DO_WEBKIT_SEGUE_SEM_ARQUIVO = "D-2112-A-CHAMADA-SEM-ARQUIVO-SO-LISTA-O-WEBKIT-E-A-SUITE-PEDE-O-TUDO"

DORME = "import time\n\n\ndef test_reprova():\n    assert False\n\n\ndef test_demora():\n    time.sleep(20)\n"
GASTA = "def test_reprova():\n    assert False\n\n\ndef test_gasta():\n    while True:\n        pass\n"


def _lote(tmp_path, corpo, **tetos):
    teste = tmp_path / "test_do_lote.py"
    teste.write_text(corpo)
    lote = tmp_path / "lote-1"
    lote.write_text(f"{teste}\n")
    ambiente = {k: v for k, v in os.environ.items() if k != "HEFESTO_TETO_DO_LOTE_S"}
    return _run(["bash", str(SCRIPT), "--lote", str(lote)], cwd=RAIZ, timeout=240, env={
        **ambiente, "HEFESTO_PY": sys.executable, "HEFESTO_RELOGIO_DO_LOTE_S": "99", **tetos})


def test_o_lote_que_gasta_processamento_e_cortado_e_o_corte_nomeia_o_teste(tmp_path):
    assert O_TETO_CONTA_O_PROCESSAMENTO
    feito = _lote(tmp_path, GASTA, HEFESTO_TETO_DO_LOTE_S="4")
    assert feito.returncode == 1
    assert "CORTADO pelo teto de 4 s de processamento" in feito.stdout
    assert "testes reprovados até o corte: 1" in feito.stdout
    assert re.search(r"parou em: \S*test_do_lote\.py::test_gasta ", feito.stdout)
    assert not (tmp_path / "t1").exists()
    assert sorted(p.name for p in tmp_path.glob("lote-1*")) == ["lote-1", "lote-1.log"]


TROCA_O_LOCALE = (
    "import locale\n\n\ndef test_troca():\n    locale.setlocale(locale.LC_ALL, 'C')\n\n\n"
    "def test_da_lição():\n    assert False\n"
)


def test_o_lote_que_herda_o_locale_c_ainda_nomeia_o_teste_de_nome_acentuado(tmp_path):
    feito = _lote(tmp_path, TROCA_O_LOCALE)
    assert feito.returncode == 1
    assert "test_do_lote.py::test_da_lição" in feito.stdout + (tmp_path / "lote-1.log").read_text(encoding="utf-8")
    assert "UnicodeEncodeError" not in (tmp_path / "lote-1.log").read_text(encoding="utf-8")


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
    assert feito.returncode == 0
    assert feito.stdout.count("INSTÁVEL, passou na segunda vez: ") == 1
    assert re.search(r"INSTÁVEL, passou na segunda vez: \S*test_do_lote\.py::test_volta$", feito.stdout, re.M)


@pytest.mark.parametrize(("ultimo", "rc"), [("False", 1), ("True", 0)])
def test_o_instavel_nao_esconde_o_resto_do_lote_que_para_no_primeiro_vermelho(tmp_path, ultimo, rc):
    marca = tmp_path / "ja-rodou"
    corpo = (
        "from pathlib import Path\n\n\ndef test_instavel():\n"
        f"    marca = Path({str(marca)!r})\n"
        "    antes = marca.exists()\n    marca.touch()\n    assert antes\n\n\n"
        f"def test_do_fim():\n    assert {ultimo}\n"
    )
    feito = _lote(tmp_path, corpo, PYTEST_ADDOPTS="-x")
    assert feito.returncode == rc, feito.stdout + feito.stderr
    assert re.search(r"INSTÁVEL, passou na segunda vez: \S*::test_instavel$", feito.stdout, re.M)
    assert ("FAILED" in feito.stdout and "::test_do_fim" in feito.stdout) == bool(rc)
    assert f"{2 - rc} passed" in (tmp_path / "lote-1.log").read_text()


def test_o_corte_leva_o_neto_que_gasta_junto_com_o_pytest(tmp_path):
    pid = tmp_path / "neto.pid"
    corpo = (
        "import subprocess, sys, time\n\n\ndef test_neto():\n"
        "    neto = subprocess.Popen([sys.executable, '-c', 'while True: pass'])\n"
        f"    open({str(pid)!r}, 'w').write(str(neto.pid))\n"
        "    time.sleep(120)\n"
    )
    feito = _lote(tmp_path, corpo, HEFESTO_TETO_DO_LOTE_S="4")
    neto = int(pid.read_text())
    try:
        assert "CORTADO pelo teto de 4 s de processamento" in feito.stdout
        assert re.search(r"parou em: \S*test_do_lote\.py::test_neto ", feito.stdout)
        fim = time.monotonic() + 5
        while _vivo(neto) and time.monotonic() < fim:
            time.sleep(0.2)
        assert not _vivo(neto)
    finally:
        with contextlib.suppress(OSError):
            os.kill(neto, signal.SIGKILL)


def _vivo(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def test_o_lote_que_dorme_alem_do_teto_nao_e_cortado_e_diz_o_nome(tmp_path):
    feito = _lote(tmp_path, DORME, HEFESTO_TETO_DO_LOTE_S="9")
    assert feito.returncode == 1
    assert "CORTADO" not in feito.stdout
    assert "test_reprova" in feito.stdout


def test_o_lote_parado_alem_do_relogio_e_cortado_como_travado(tmp_path):
    feito = _lote(tmp_path, DORME, HEFESTO_TETO_DO_LOTE_S="60", HEFESTO_RELOGIO_DO_LOTE_S="15")
    assert feito.returncode == 1
    assert "CORTADO pelo relógio de 15 s, parado com" in feito.stdout
    assert re.search(r"parou em: \S*test_do_lote\.py::test_demora ", feito.stdout)


def _da_suite(tmp_path, marca, **extra):
    ambiente = {**os.environ, "RAIZ_DO_TMP": str(tmp_path), "JOGO_ABERTO": "", "JOGO_ABERTO_PADRAO": marca}
    for chave in ("LISTAR_O_WEBKIT", "LISTAR_A_SUITE", "LISTAR_OS_LOTES", "SUITE_INTEIRA"):
        ambiente.pop(chave, None)
    return {**ambiente, **extra}


@contextlib.contextmanager
def _jogo(tmp_path):
    marca = f"jogo-de-mentira-{os.getpid()}-{tmp_path.name}"
    jogo = subprocess.Popen(["bash", "-c", f"exec -a {marca} sleep 60"])
    try:
        time.sleep(0.3)
        yield marca
    finally:
        jogo.kill()
        jogo.wait()


def _com_jogo_de_mentira(tmp_path, args, listar, script=SCRIPT):
    with _jogo(tmp_path) as marca:
        ambiente = _da_suite(tmp_path, marca, **({"LISTAR_O_WEBKIT": "1"} if listar else {}))
        return _run(["bash", str(script), *args], cwd=RAIZ, env=ambiente, timeout=60)


def _arvore_da_suite(tmp_path):
    return _escreve(tmp_path / "arvore", {"tests/test_um.py": UM, **{
        f"scripts/{nome}": (SCRIPT.parent / nome).read_text() for nome in (SCRIPT.name, JOGO_ABERTO.name)}},
    ) / "scripts" / SCRIPT.name


def test_a_suite_inteira_espera_o_jogo_fechar(tmp_path):
    feito = _com_jogo_de_mentira(tmp_path, ["--tudo"], listar=False, script=_arvore_da_suite(tmp_path))
    assert feito.returncode == 3
    assert "jogo aberto" in feito.stderr
    assert list(tmp_path.glob("suite-*")) == []


def test_a_chamada_sem_arquivo_nao_vira_a_suite(tmp_path):
    assert A_LISTA_DO_WEBKIT_SEGUE_SEM_ARQUIVO
    feito = _run(["bash", str(_arvore_da_suite(tmp_path))], cwd=RAIZ, env=_da_suite(tmp_path, f"nenhum-jogo-{os.getpid()}"), timeout=60)
    assert feito.returncode == 2
    assert "--tudo" in feito.stderr
    assert list(tmp_path.glob("suite-*")) == []


def _sem_o_locale(ambiente, lingua):
    return {**{k: v for k, v in ambiente.items() if not k.startswith("LC_")}, "LANG": lingua}


def _ordena_fora_do_c(lingua):
    return _run(["sort"], input="a.py\na_b.py\n", env=_sem_o_locale(os.environ, lingua)).stdout.startswith("a_b")


@pytest.mark.parametrize("pedido", [["--tudo"], []])
def test_o_pedido_explicito_monta_a_suite_inteira(tmp_path, pedido):
    lingua = next(filter(_ordena_fora_do_c, _run(["locale", "-a"]).stdout.split()), None)
    ambiente = _sem_o_locale(_da_suite(tmp_path, f"nenhum-{os.getpid()}", LISTAR_A_SUITE="1",
                                       **({} if pedido else {"SUITE_INTEIRA": "1"})), lingua or "C")
    feito = _run(["bash", str(SCRIPT), *pedido], cwd=RAIZ, env=ambiente, timeout=60)
    assert feito.returncode == 0
    esperado = sorted(str(p.relative_to(RAIZ)) for p in (RAIZ / "tests").rglob("test_*.py"))
    assert feito.stdout.split() == esperado
    assert len(esperado) > 20
    if not lingua:
        pytest.skip("o sistema só tem o locale C")


def _partilha(script, *args, **ambiente):
    ambiente = {**os.environ, "FAIXAS": "4", "LISTAR_OS_LOTES": "1", **ambiente}
    feito = _run(["bash", str(script), *(args or ["--tudo"])], cwd=RAIZ, env=ambiente, timeout=60)
    assert feito.returncode == 0, feito.stderr
    return [(int(peso), nos.split()) for _, peso, nos in (linha.split("\t") for linha in feito.stdout.splitlines())]


def _arvore_com_pesos(tmp_path, pesos, **corpos):
    script = _arvore_da_suite(tmp_path)
    _escreve(tmp_path / "arvore", {f"tests/{nome}.py": corpo for nome, corpo in corpos.items()})
    (tmp_path / "arvore/docs/data").mkdir(parents=True)
    tabela = tmp_path / "arvore/docs/data/pesos-da-suite.csv"
    tabela.write_text("arquivo,segundos\n" + "".join(f"tests/{nome}.py,{peso}\n" for nome, peso in pesos.items()))
    return script, tabela


def test_os_arquivos_sem_janela_se_partem_por_peso(tmp_path):
    pesos = {f"test_s{i:02}": 5 + i % 7 * 5 for i in range(28)} | {"test_j0": 100, "test_j1": 40}
    script, _ = _arvore_com_pesos(tmp_path, pesos, **{n: "WebKit = 1\n" if "_j" in n else UM for n in pesos})
    lotes = _partilha(script)
    assert sorted(no for _, nos in lotes for no in nos) == sorted(f"tests/{n}.py" for n in [*pesos, "test_um"])
    somas = [sum(pesos.get(Path(no).stem, 100) for no in nos) for _, nos in lotes]
    assert max(somas) == 100, "um lote passou do teto de peso"
    assert [peso for peso, _ in lotes] == somas == sorted(somas, reverse=True)
    assert [100, ["tests/test_um.py"]] in map(list, lotes), "o arquivo sem peso não entrou pelo mais pesado"
    sem_janela = [soma for soma, (_, nos) in zip(somas, lotes, strict=True) if "_j" not in nos[0]]
    assert len(sem_janela) == 7 and max(sem_janela) - min(sem_janela) < 35
    assert all(len(nos) == 1 for _, nos in lotes if "_j" in "".join(nos))
    dois = ["tests/test_s00.py::test_um", "tests/test_s00.py::test_x", "tests/test_s01.py"]
    assert _partilha(script, *dois) == [(15, ["tests/test_s01.py", *dois[:2]])]


def test_nenhum_lote_previsto_passa_da_metade_do_teto():
    lotes = _partilha(SCRIPT)
    assert sorted(no for _, nos in lotes for no in nos) == _arquivos_de_teste()
    teto = int(re.search(r"HEFESTO_TETO_DO_LOTE_S:-(\d+)", SCRIPT.read_text())[1])
    assert max(peso for peso, _ in lotes) <= teto / 2


def test_a_corrida_verde_regrava_o_peso_do_que_rodou(tmp_path):
    script, tabela = _arvore_com_pesos(tmp_path, {"test_dois": 7, "test_saiu": 50, "test_um": 9}, test_dois=UM + UM.replace("um", "x"))
    assert [len(nos) for _, nos in _partilha(script, FAIXAS="0")] == [2], "a faixa zero perdeu arquivo"
    for nome, fora in (("dbus-run-session", 1), ("xvfb-run", 3)):
        _programa(tmp_path / "bin", nome, f'#!/bin/bash\nshift {fora}\nexec "$@"\n').chmod(0o755)
    ambiente = _da_suite(tmp_path, "nenhum", GRAVAR_OS_PESOS="1", HEFESTO_PY=sys.executable,
                         PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    antes = tabela.read_text()
    for pedido, filtro in (("tests/test_um.py::test_um", ""), ("tests/test_dois.py", "-k test_um")):
        feito = _run(["bash", str(script), pedido], cwd=RAIZ, env={**ambiente, "PYTEST_ADDOPTS": filtro}, timeout=120)
        assert "1 arquivos, 1 testes verdes" in feito.stdout, feito.stdout
        assert tabela.read_text() == antes, "a corrida de parte do arquivo mudou o peso dele"
    feito = _run(["bash", str(script), "tests/test_um.py"], cwd=RAIZ, env=ambiente, timeout=120)
    assert re.fullmatch(r"1 arquivos, 1 testes verdes, \d+ s; processamento: \S+ \S+\n", feito.stdout), feito.stdout
    assert tabela.read_text() == "arquivo,segundos\ntests/test_dois.py,7\ntests/test_um.py,1\n"


def _pula(razao):
    return f"import pytest\n\n\ndef test_pula():\n    pytest.skip({razao!r})\n"


def _com_lote_de_verdade(tmp_path, **corpos):
    script, _ = _arvore_com_pesos(tmp_path, {}, **corpos)
    for nome, fora in (("dbus-run-session", 1), ("xvfb-run", 3)):
        _programa(tmp_path / "bin", nome, f'#!/bin/bash\nshift {fora}\nexec "$@"\n').chmod(0o755)
    ambiente = _da_suite(tmp_path, "nenhum", HEFESTO_PY=sys.executable, PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    for chave in ("PULADOS_EM", "PULADOS_DA_ILHA", "RAIZ_DA_ILHA", "O_PAI_SOMA"):
        ambiente.pop(chave, None)
    return script, ambiente


@pytest.mark.parametrize("razao, codigo", [("sem o aparelho", 75), ("não se aplica: outro caso", 0)])
def test_o_teste_que_pulou_pela_maquina_nao_conta_como_rodado(tmp_path, razao, codigo):
    script, ambiente = _com_lote_de_verdade(tmp_path, test_pulo=_pula(razao), test_passa=UM)
    lote = tmp_path / "lote.txt"
    lote.write_text("tests/test_pulo.py\ntests/test_passa.py\n")
    for pedido in (["--lote", str(lote)], ["tests/test_pulo.py", "tests/test_passa.py"]):
        feito = _run(["bash", str(script), *pedido], cwd=RAIZ, env=ambiente, timeout=120)
        assert feito.returncode == codigo, feito.stdout + feito.stderr
        nomeados = [x for x in feito.stdout.splitlines() if x.startswith("NÃO MEDIDO ")]
        assert nomeados == ([f"NÃO MEDIDO tests/test_pulo.py::test_pula ({razao})"] if codigo else []), feito.stdout
    assert ("1 testes verdes, 1 não medidos, " in feito.stdout) == bool(codigo), feito.stdout


@pytest.mark.parametrize("fim, rc, dito", [
    ("assert antes", 0, r"^INSTÁVEL, passou na segunda vez: tests/test_nulo\.py::test_nulo\n2 arquivos, 1 testes verdes"),
    ("assert False", 1, r"^FAILED tests/test_nulo\.py::test_nulo"),
    ("os.write(1, b'Fatal Python error: x\\n'); os._exit(3)", 1, r"^Fatal Python error: x$"),
])
def test_o_byte_nulo_na_saida_nao_esconde_quem_caiu(tmp_path, fim, rc, dito):
    script, ambiente = _com_lote_de_verdade(tmp_path, test_um=UM, test_nulo=(
        "import os\n\n\ndef test_nulo():\n    os.write(1, b'\\0\\n')\n    antes = os.path.exists('volta')\n"
        f"    open('volta', 'a').close()\n    {fim}\n"))
    feito = _run(["bash", str(script), "tests/test_nulo.py", "tests/test_um.py"], cwd=RAIZ,
                 env={**ambiente, "PYTEST_ADDOPTS": "-s"}, timeout=120)
    assert bool(feito.returncode) == bool(rc), feito.stdout + feito.stderr
    assert re.search(dito, feito.stdout, re.M), feito.stdout


SEM_PROCESSO = "NÃO MEDIDO: o lote morreu por falta de processo na máquina"
O_TETO_BATIDO_CONTA = "D-2912-O-LOTE-MORTO-POR-SINAL-COM-O-TETO-DE-TAREFAS-BATIDO-SAI-NAO-MEDIDO"
PYTEST_DE_MENTIRA = """#!/bin/bash
case "$*" in *test_sadio*) echo '.  [100%]'; echo '1 passed in 0.01s'; exit 0 ;; esac
[ -z "${BATE:-}" ] || echo "max $BATE" > "$HEFESTO_BATIDAS_NO_TETO"
printf '%s\\n' '..F.  [ 50%]' "$FALA"
exit "$SAI"
"""


def _sem_processo(tmp_path, fala, sai, *pedido, **mais):
    script, ambiente = _com_lote_de_verdade(tmp_path, test_doente=UM, test_sadio="WebKit = 1\n")
    lote, batidas = tmp_path / "lote.txt", tmp_path / "pids.events"
    lote.write_text("tests/test_doente.py\n")
    batidas.write_text("max 7\n")
    python = _programa(tmp_path / "bin", "python-de-mentira", PYTEST_DE_MENTIRA)
    python.chmod(0o755)
    if "DBUS" in mais:
        shutil.copy2(tmp_path / "bin" / mais["DBUS"], tmp_path / "bin/dbus-run-session")
    ambiente |= {"HEFESTO_PY": str(python), "HEFESTO_BATIDAS_NO_TETO": str(batidas), "FALA": fala, "SAI": str(sai), **mais}
    comando = " ".join(["exec bash", str(script), *(pedido or ("--lote", str(lote)))])
    return _run(["bash", "-c", comando], cwd=RAIZ, env=ambiente, timeout=120)


@pytest.mark.parametrize("fala, sai, bate, dito", [
    ("INTERNALERROR> RuntimeError: unable to start watchdog thread", 3, "", "unable to start watchdog thread"),
    ("Exception in thread Thread-1 (f):\nRuntimeError: can't start new thread", 132, "", "can't start new thread"),
    ("setsid: fork: Resource temporarily unavailable", 1, "", "fork: Resource temporarily unavailable"),
    ("x.sh: fork: retry: Recurso temporariamente indisponível", 3, "", "fork: retry"),
    ("", 133, "9", "morto por sinal, código 133, com o teto de tarefas do usuário batido durante o lote"),
], ids=["vigia", "fio", "setsid", "bash", "sinal"])
def test_o_lote_que_morre_por_falta_de_processo_sai_nao_medido(tmp_path, fala, sai, bate, dito):
    assert O_TETO_BATIDO_CONTA
    feito = _sem_processo(tmp_path, fala, sai, BATE=bate)
    assert feito.returncode == 75, feito.stdout + feito.stderr
    assert feito.stdout.startswith(f"{SEM_PROCESSO} ({dito}"), feito.stdout
    assert feito.stdout.endswith("); 1 teste(s) reprovado(s) até ali\n"), feito.stdout
    assert {p.suffix for p in tmp_path.glob("lote.txt.*")} <= {".log", ".outra-vez"}


@pytest.mark.parametrize("fala, sai, bate", [
    ("unable to start watchdog thread\nFAILED tests/x.py::test_y - assert", 1, "9"),
    ("can't start new thread\nERROR tests/x.py::test_y", 3, ""),
    ("Fatal Python error: Segmentation fault", 139, ""),
    ("INTERNALERROR> KeyError", 3, "9"),
], ids=["reprovado", "erro", "sinal", "interno"])
def test_o_teste_reprovado_e_a_queda_sem_a_marca_seguem_vermelhos(tmp_path, fala, sai, bate):
    feito = _sem_processo(tmp_path, fala, sai, BATE=bate)
    assert feito.returncode == 1 and f"(código {sai})" in feito.stdout, feito.stdout + feito.stderr
    assert SEM_PROCESSO not in feito.stdout and fala.splitlines()[-1] in feito.stdout, feito.stdout


@pytest.mark.parametrize("fala, codigo", [("can't start new thread", 75), ("FAILED tests/x.py::test_y", 123)], ids=["falta", "reprovado"])
def test_a_suite_por_cima_soma_o_lote_que_morreu_por_falta_de_processo(tmp_path, fala, codigo):
    feito = _sem_processo(tmp_path, fala, 3, "tests/test_doente.py", "tests/test_sadio.py")
    assert feito.returncode == codigo, feito.stdout + feito.stderr
    assert feito.stdout.count(f"{SEM_PROCESSO} (can't start new thread); 1 teste(s)") == (codigo == 75), feito.stdout
    assert re.findall("^  sem medida: (.*)$", feito.stdout, re.M) == ["tests/test_doente.py"] * (codigo == 75), feito.stdout
    assert "\n2 arquivos, 1 testes verdes, " in feito.stdout, feito.stdout


@pytest.mark.parametrize("fala, codigo", [("", 75), ("FAILED tests/x.py::test_y", 2)], ids=["falta", "reprovado"])
def test_a_tela_dos_lotes_que_nao_abre_processo_sai_nao_medida(tmp_path, fala, codigo):
    abre = _programa(tmp_path / "bin", "abre", "#!/bin/bash\necho '/usr/bin/xvfb-run: 24: Cannot fork' >&2\n"
                     "while read -r lote; do [ -z \"$FALA\" ] || echo \"$FALA\" > \"$lote.log\"; done\nexit 2\n")
    abre.chmod(0o755)
    feito = _sem_processo(tmp_path, fala, 3, "tests/test_doente.py", DBUS="abre")
    assert feito.returncode == codigo, feito.stdout + feito.stderr
    dito = f"{SEM_PROCESSO} (o fork de quem abre a tela dos lotes)\n  sem medida: tests/test_doente.py\n"
    assert (dito in feito.stdout) == (codigo == 75), feito.stdout


def test_o_rodador_que_nao_abre_processo_sai_nao_medido(tmp_path):
    feito = _run(["bash", "-c", f"ulimit -u 1; exec bash {SCRIPT} --lote {tmp_path / 'lote-1'}"], timeout=120)
    assert feito.returncode == 75, feito.stdout + feito.stderr
    assert feito.stdout == f"{SEM_PROCESSO} (o fork do rodador); 0 teste(s) reprovado(s) até ali\n"


def test_a_passada_em_que_nenhum_teste_rodou_nao_sai_verde(tmp_path):
    script, ambiente = _com_lote_de_verdade(tmp_path, test_vazio="A = 1\n")
    feito = _run(["bash", str(script), "tests/test_vazio.py"], cwd=RAIZ, env=ambiente, timeout=120)
    assert feito.returncode == 75 and "NÃO MEDIDO: nenhum teste rodou" in feito.stdout, feito.stdout


@pytest.mark.parametrize("raiz_da_ilha, entregue", [("arvore", True), ("outra", False)])
def test_o_pulo_que_e_da_ilha_vai_a_quem_abre_a_outra_e_o_de_mentira_nao(tmp_path, raiz_da_ilha, entregue):
    script, ambiente = _com_lote_de_verdade(tmp_path, test_pulo=_pula("sem novos privilégios, a caixa não abre"))
    lote, leva = tmp_path / "lote.txt", tmp_path / "leva.tsv"
    lote.write_text("tests/test_pulo.py\n")
    ambiente |= {"PULADOS_DA_ILHA": str(leva), "RAIZ_DA_ILHA": str(tmp_path / raiz_da_ilha)}
    feito = _run(["bash", str(script), "--lote", str(lote)], cwd=RAIZ, env=ambiente, timeout=120)
    assert (feito.returncode, leva.exists()) == ((0, True) if entregue else (75, False)), feito.stdout
    if entregue:
        python, no, razao = leva.read_text().rstrip("\n").split("\t")
        assert (python, no, razao[:21]) == (sys.executable, "tests/test_pulo.py::test_pula", "sem novos privilégios")


def test_quem_le_o_codigo_da_corrida_diz_nao_medido_sem_verde_nem_vermelho(tmp_path, monkeypatch, capsys):
    fala = tmp_path / "fala.sh"
    fala.write_text("[ -z \"$PULADOS_EM\" ] || exit 0; echo 'NÃO MEDIDO tests/test_x.py::test_y (sem o aparelho)'; exit 75\n")
    monkeypatch.setenv("PULADOS_EM", str(tmp_path))
    troca = _roteiro("troca_de_area")
    assert troca.base_verde(tmp_path, [], f"bash {fala}", sys.executable) == (True, [])
    assert "troca: NÃO MEDIDO tests/test_x.py::test_y (sem o aparelho)" in capsys.readouterr().out
    fala.write_text("echo 'NÃO MEDIDO: nada'; exit 75\n")
    assert troca.correr(tmp_path, [], f"bash {fala}", sys.executable)[0] == 75
    conferir, recibos = _roteiro("conferir"), []
    monkeypatch.setattr(conferir, "_pasta_dos_recibos", lambda: tmp_path / "recibos")
    monkeypatch.setattr(conferir, "dar_recibo", recibos.append)
    linha = {"id": "testes", "regra": "", "comando": "testes:tudo"}
    for rc, vale in (75, "nao-medido"), (0, "nao-medido"), (1, "trava"):
        monkeypatch.setattr(conferir, "rodar", lambda *_, rc=rc: (rc, "NÃO MEDIDO y"))
        item = conferir.os_testes(linha, conferir.Volta("pr", ""), {})
        assert (item.estado, item.detalhe) == (vale, ["NÃO MEDIDO y"])
    assert recibos == [[]]


def test_o_filtro_de_quem_chama_nao_desce_ao_pytest_de_dentro():
    ambiente = {**os.environ, "PYTEST_ADDOPTS": "-k test_a_corrida_verde_regrava_o_peso_do_que_rodou"}
    feito = _run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", __file__], cwd=RAIZ, env=ambiente, timeout=300)
    assert re.search(r"^1 passed", feito.stdout, re.M), feito.stdout


JOGO_ABERTO = RAIZ / "scripts" / "jogo-aberto.sh"


def _jogo_aberto(marca, forca="", processos="/nao-existe"):
    ambiente = {**os.environ, "JOGO_ABERTO": forca, "JOGO_ABERTO_PADRAO": marca, "HEFESTO_RAIZ_PROC": str(processos)}
    return subprocess.run(["bash", str(JOGO_ABERTO)], env=ambiente, timeout=30).returncode


def test_o_jogo_aberto_tem_uma_fonte_so(tmp_path):
    marca = f"jogo-de-mentira-{os.getpid()}-{tmp_path.name}"
    sem = (_jogo_aberto(marca), _jogo_aberto(marca, "1"), _jogo_aberto(marca, "sim"))
    with _jogo(tmp_path):
        com = (_jogo_aberto(marca), _jogo_aberto(marca, "0"), _jogo_aberto(marca, "não"))
    assert (sem, com) == ((1, 0, 0), (0, 1, 1))
    assert "SteamLaunch AppId=" not in SCRIPT.read_text()
    assert "jogo-aberto.sh" in SCRIPT.read_text()


def test_o_jogo_de_fora_da_steam_que_o_servico_reconhece_conta_como_aberto(tmp_path):
    processos = tmp_path / "proc"
    _escreve(processos, {"77/comm": "sh\n", "77/cmdline": "sh\0", "77/environ": "HOME=/x\0", "77/stat": "77 (sh) S 1 0\n"})
    marca = f"jogo-de-mentira-{os.getpid()}-{tmp_path.name}"
    assert _jogo_aberto(marca, processos=processos) == 1
    _escreve(processos, {"88/comm": "jogo\n", "88/cmdline": "/x/jogo\0", "88/environ": "UMU_ID=umu-9912345\0STEAM_COMPAT_DATA_PATH=/x\0",
                         "88/stat": "88 (jogo) S 1 0\n"})
    assert _jogo_aberto(marca, processos=processos) == 0


def test_quem_so_procura_o_jogo_nao_e_jogo(tmp_path):
    marca = f"jogo-de-mentira-{os.getpid()}-{tmp_path.name}"
    vizinhos = [subprocess.Popen(c) for c in (
        ["bash", "-c", 'exec -a pgrep "$0" -c "import time; time.sleep(60)" "$1"', sys.executable, marca],
        ["sh", "-c", f"sleep 60; : {marca}"])]
    try:
        time.sleep(0.3)
        assert _jogo_aberto(marca) == 1
    finally:
        for vizinho in vizinhos:
            vizinho.kill()
            vizinho.wait()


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


def _programa(pasta, nome, corpo):
    pasta.mkdir(exist_ok=True)
    programa = pasta / nome
    programa.write_text(corpo)
    return programa


def _canario_com_escrevente(
    tmp_path, nome, corpo, *, de_outro_lar=False, escrevente=True,
    argumentos=("daemon", "start"), no_lar=".config/hefesto-dualsense4unix/mods/imersao/em-cena",
    pai=None,
):
    lar, calado, pasta, outro = (tmp_path / n for n in ("lar", "bin", "aninhada", "outro-lar"))
    alvo, teste = lar / no_lar, pasta / "test_aninhado.py"
    _escreve(tmp_path, {f"lar/{no_lar}": "antes", "bin/journalctl": "#!/bin/sh\nexit 0\n",
                        "aninhada/test_aninhado.py": corpo.replace("LAR", repr(str(lar)))})
    (calado / "journalctl").chmod(0o755)
    (lar / ".local" / "share" / "hefesto-dualsense4unix").mkdir(parents=True, exist_ok=True)
    ambiente = {**os.environ, "HOME": str(lar), "PATH": f"{calado}:{os.environ['PATH']}"}
    for chave in ("HEFESTO_SEM_CANARIO_FS", "HEFESTO_SEM_GUARDA_DO_REAL", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                  "XDG_CACHE_HOME", "XDG_STATE_HOME", "PYTEST_ADDOPTS", "PYTEST_CURRENT_TEST"):
        ambiente.pop(chave, None)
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
        return _run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "tests.conftest",
             "-c", os.devnull, "--rootdir", str(pasta), str(teste)],
            cwd=RAIZ, env=ambiente, timeout=240,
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


def _escreveu(feito, nome=""):
    assert "CANARIO-FS-01: a suíte ESCREVEU" in feito.stdout
    assert nome in feito.stdout.split("a suíte ESCREVEU", 1)[1]
    assert feito.returncode == 1


def _avisou(feito, nome):
    assert "CANARIO-FS-01 (aviso, não é portão): o lar real mudou" in feito.stdout
    assert nome in feito.stdout
    assert "a suíte ESCREVEU" not in feito.stdout
    assert feito.returncode == 0


def test_o_servico_vivo_que_escreve_o_lar_real_vira_aviso_e_nao_reprova(tmp_path):
    assert O_SERVICO_VIVO_VIRA_AVISO
    _avisou(_canario_com_escrevente(tmp_path, "hefesto-dualsense4unix", ESPERA), "em-cena")


def test_a_escrita_que_nenhum_servico_explica_segue_reprovando(tmp_path):
    _escreveu(_canario_com_escrevente(tmp_path, None, ESPERA))


def test_o_filho_do_teste_com_o_lar_real_reprova_mesmo_com_o_servico_vivo(tmp_path):
    _escreveu(_canario_com_escrevente(tmp_path, "hefesto-dualsense4unix", ESCREVE_COM_O_LAR_REAL), "do-teste")


def test_o_nome_do_servico_so_como_argumento_nao_explica_a_escrita(tmp_path):
    _escreveu(_canario_com_escrevente(tmp_path, None, ESPERA, argumentos=("-u", "hefesto-dualsense4unix")))


def test_o_servico_de_outro_lar_nao_explica_a_escrita(tmp_path):
    _escreveu(_canario_com_escrevente(tmp_path, "hefesto-dualsense4unix", ESPERA, de_outro_lar=True))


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
    "        subprocess.run(['/bin/true'], env={'HOME': LAR}, check=True)\n"
    "        time.sleep(0.05)\n"
)


@pytest.mark.parametrize("nome, pai", [
    ("WebKitNetworkProcess", "hefesto-dualsense4unix-gui"),
    ("WebKitWebProcess", "abrir_interface.py"),
    ("WebKitNetworkProcess", "hefesto-dualsense4unix"),
])
def test_o_que_a_interface_viva_grava_vira_aviso_mesmo_na_janela_do_filho_com_o_lar_real(tmp_path, nome, pai):
    feito = _canario_com_escrevente(tmp_path, nome, FILHOS_COM_O_LAR_REAL_ATE_O_FIM, no_lar=DA_INTERFACE, pai=pai)
    _avisou(feito, "resourcemonitorthrottler")


@pytest.mark.parametrize("no_lar, nome, pai", [
    (".local/share/hefesto-dualsense4unix/do-teste", "WebKitNetworkProcess", "hefesto-dualsense4unix-gui"),
    (DA_INTERFACE, "WebKitNetworkProcess", "outro-programa"),
    (DA_INTERFACE, "outro-programa", None),
    (DA_INTERFACE, "hefesto-dualsense4unix", None),
])
def test_a_escrita_fora_do_que_a_interface_viva_grava_reprova_na_janela_do_filho(tmp_path, no_lar, nome, pai):
    feito = _canario_com_escrevente(tmp_path, nome, FILHOS_COM_O_LAR_REAL_ATE_O_FIM, no_lar=no_lar, pai=pai)
    _escreveu(feito, Path(no_lar).name)


def test_o_servico_que_o_proprio_teste_lancou_nao_explica_a_escrita(tmp_path):
    programa = _programa(tmp_path / "curto", "hefesto-dualsense4unix", ESCREVENTE_CURTO)
    corpo = SOLTA_UM_SERVICO.replace("PROGRAMA", repr(str(programa)))
    _escreveu(_canario_com_escrevente(tmp_path, None, corpo, escrevente=False), "em-cena")
    time.sleep(4)


NOS_DE_VERDADE = ("/dev/uinput", "/dev/uhid")


TETO_S = 0.5


class _AMaquinaSemOGrupo:

    def __init__(self, monkeypatch):
        self.ao_logind, self.ao_dev, self.esperas, self.canos = [], [], [], []
        acesso, existe, esperar = os.access, os.path.exists, a_acl_do_login.esperar_a_acl_do_login

        def _o_acesso(caminho, modo, *args, **kwargs):
            texto = os.fsdecode(caminho)
            if texto in NOS_DE_VERDADE:
                self.ao_dev.append(texto)
                return False
            return acesso(caminho, modo, *args, **kwargs)

        def _o_existe(caminho):
            if isinstance(caminho, (str, bytes, os.PathLike)) and os.fsdecode(caminho) in NOS_DE_VERDADE:
                self.ao_dev.append(os.fsdecode(caminho))
                return True
            return existe(caminho)

        def _a_espera_medida(nos, prazo_s):
            comeco = time.monotonic()
            chegou = esperar(nos, prazo_s)
            self.esperas.append((chegou, time.monotonic() - comeco))
            return chegou

        def _o_olhar_que_nao_acorda(_nos):
            leitura, escrita = os.pipe()
            self.canos.append(escrita)
            return leitura
        for dono, nome, valor in (
            (os, "access", _o_acesso), (os.path, "exists", _o_existe),
            (a_acl_do_login, "_estado_da_conta", lambda uid: self.ao_logind.append(uid) or "active"),
            (a_acl_do_login, "_abrir_o_olhar", _o_olhar_que_nao_acorda),
            (a_acl_do_login, "PRAZO_DA_ACL_DO_LOGIN_S", 1.0), (a_acl_do_login, "esperar_a_acl_do_login", _a_espera_medida),
        ):
            monkeypatch.setattr(dono, nome, valor)


async def _um_run_curto(maquina):
    daemon = Daemon(
        controller=FakeController(transport="usb", states=[]),
        config=DaemonConfig(
            ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
            mouse_emulation_enabled=False, keyboard_emulation_enabled=False,
        ),
    )
    tarefa = asyncio.create_task(daemon.run())
    prazo = time.monotonic() + 60.0
    while not maquina.esperas and not tarefa.done() and time.monotonic() < prazo:
        await asyncio.sleep(0.01)
    daemon.stop()
    await asyncio.wait_for(tarefa, 15.0)


@pytest.fixture
def maquina(monkeypatch):
    aqui = _AMaquinaSemOGrupo(monkeypatch)
    yield aqui
    for escrita in aqui.canos:
        os.close(escrita)


def test_o_run_da_suite_nao_espera_a_acl_na_maquina_sem_o_grupo(maquina):
    asyncio.run(_um_run_curto(maquina))
    assert maquina.esperas
    for chegou, esperou in maquina.esperas:
        assert esperou < TETO_S
        assert chegou
    assert maquina.ao_logind == []


def test_a_espera_da_suite_nao_olha_o_dev(maquina):
    comeco = time.monotonic()
    chegou = a_acl_do_login.esperar_a_acl_do_login(
        a_acl_do_login.NOS_DO_LOGIN, a_acl_do_login.PRAZO_DA_ACL_DO_LOGIN_S
    )
    assert time.monotonic() - comeco < TETO_S
    assert chegou is True
    assert maquina.ao_dev == []
    assert a_acl_do_login.NOS_DO_LOGIN == NOS_DE_VERDADE


def _captura(tmp_path, *linhas):
    path = tmp_path / "c.bin"
    with gzip.open(path, "wb") as f:
        f.write("".join(json.dumps(linha) + "\n" for linha in linhas).encode())
    return path


def _cabecalho(transport, n=1):
    return {"type": "header", "version": 1, "transport": transport, "sample_hz": 30,
            "duration_target_sec": n / 30, "recorded_at": "2026-04-20T22:00:00+00:00"}


def _amostra(ts, l2=0, r2=0, lx=128, battery=80, *buttons):
    return {"ts": ts, "l2": l2, "r2": r2, "lx": lx, "ly": lx, "rx": 128, "ry": 128, "battery": battery,
            "connected": True, "buttons": list(buttons)}


def test_from_capture_carrega_sequencia(tmp_path):
    fc = FakeController.from_capture(_captura(
        tmp_path, _cabecalho("usb", 3), _amostra(0.0, 10, 20, 100), _amostra(0.1, 50, 100, 120, 80, "cross"),
        _amostra(0.2, 200, 255, 128, 80, "cross", "circle")))
    fc.connect()
    assert fc.get_transport() == "usb"
    s1, s2, s3, s4 = (fc.read_state() for _ in range(4))
    assert (s1.l2_raw, s1.r2_raw, s1.raw_lx) == (10, 20, 100)
    assert [(s.l2_raw, s.r2_raw) for s in (s2, s3)] == [(50, 100), (200, 255)]
    assert s4 == s3


def test_from_capture_bt(tmp_path):
    fc = FakeController.from_capture(_captura(tmp_path, _cabecalho("bt"), _amostra(0.0, battery=45)))
    fc.connect()
    assert fc.get_transport() == "bt"
    s = fc.read_state()
    assert (s.transport, s.battery_pct) == ("bt", 45)


def _rejeita(path, motivo):
    with pytest.raises(ValueError, match=motivo):
        FakeController.from_capture(path)


def test_from_capture_arquivo_vazio_rejeita(tmp_path):
    _rejeita(_captura(tmp_path), "capture vazio")


def test_from_capture_sem_header_rejeita(tmp_path):
    _rejeita(_captura(tmp_path, {"ts": 0.0, "l2": 0}), "não é header")


def test_from_capture_versao_desconhecida(tmp_path):
    _rejeita(_captura(tmp_path, {"type": "header", "version": 99, "transport": "usb"}), "version")


def test_from_capture_transport_invalido(tmp_path):
    _rejeita(_captura(tmp_path, {"type": "header", "version": 1, "transport": "ir"}), "transport")


def test_from_capture_real_do_repo_se_existir():
    real_path = Path("tests/fixtures/hid_capture_usb.bin")
    if not real_path.exists():
        pytest.skip(f"não se aplica: {real_path} é captura opcional")
    fc = FakeController.from_capture(real_path)
    fc.connect()
    for _ in range(5):
        state = fc.read_state()
        assert state.connected in (True, False)
        assert 0 <= state.battery_pct <= 100


def test_home_isolado_nao_e_o_home_do_dono_do_processo():
    assert os.environ.get("HOME") != pwd.getpwuid(os.getuid()).pw_dir


def test_home_isolado_vive_dentro_do_tmp_da_sessao(tmp_path):
    assert Path.home() == tmp_path / ".xdg" / "home"
    assert Path.home().is_dir()


def test_system_check_nunca_alcanca_o_wireplumber_real(tmp_path):
    alvo = Path.home() / ".local/state/wireplumber/default-nodes"
    assert str(alvo).startswith(str(tmp_path))
    assert system_check._wireplumber_hijacks_mic() is False


def test_i18n_fallback_de_home_fica_dentro_do_isolamento(tmp_path):
    candidatos = i18n._candidate_locale_dirs()
    fallback_de_home = candidatos[1]
    assert fallback_de_home == Path.home() / ".local" / "share" / "locale"
    assert str(fallback_de_home).startswith(str(tmp_path))


CHAVE = "HEFESTO_DUALSENSE4UNIX_FAKE"


@pytest.mark.parametrize("valor,sobe", [("0", True), ("", True), ("1", False)])
def test_o_leitor_do_touchpad_sobe_so_com_a_chave_em_um(valor, sobe, monkeypatch):
    from hefesto_dualsense4unix.core import evdev_reader
    from hefesto_dualsense4unix.daemon.subsystems.keyboard import _start_touchpad_reader
    criados = []
    monkeypatch.setattr(evdev_reader, "TouchpadReader", lambda: criados.append(
        SimpleNamespace(is_available=lambda: True, start=lambda: True)) or criados[-1])
    monkeypatch.setenv(CHAVE, valor)
    daemon = SimpleNamespace(_touchpad_reader=None)
    _start_touchpad_reader(daemon)
    assert (daemon._touchpad_reader is not None) is sobe
    assert len(criados) == (1 if sobe else 0)


@pytest.mark.parametrize("valor,abre", [("0", True), ("1", False)])
def test_o_hub_de_sensores_vigia_so_com_a_chave_em_um(valor, abre, monkeypatch):
    from hefesto_dualsense4unix.daemon.subsystems.ipc import _o_hub_vigia_desde_o_arranque
    monkeypatch.setenv(CHAVE, valor)
    vigiou: list[str] = []
    hub = SimpleNamespace(vigiar=lambda: vigiou.append("vigiou"))
    servidor = SimpleNamespace(_garantir_sensor_hub=lambda: hub)
    _o_hub_vigia_desde_o_arranque(servidor)
    assert bool(vigiou) is abre


@pytest.mark.parametrize("valor,sobe", [("0", True), ("1", False)])
def test_a_central_do_radio_sobe_so_com_a_chave_em_um(valor, sobe, monkeypatch):
    from hefesto_dualsense4unix.integrations import central_do_radio
    ligou = []
    monkeypatch.setattr(central_do_radio, "CentralDoRadio", lambda **_k: SimpleNamespace(
        ligar=lambda: ligou.append("ligou"), comecar_a_faxina=lambda: ligou.append("faxina")))
    monkeypatch.setenv(CHAVE, valor)
    daemon = SimpleNamespace(_central_do_radio=None, _movimento_para_a_central=lambda _u: None)
    asyncio.run(Daemon._start_central_do_radio(daemon))
    assert bool(ligou) is sobe
    assert (daemon._central_do_radio is not None) is sobe


SIMULADO_NAO_TOCA = "D-1912-O-MODO-SIMULADO-NAO-TOCA-O-QUE-E-DE-VERDADE"


@pytest.mark.parametrize("valor,abre", [("0", True), ("1", False)])
def test_o_teclado_virtual_abre_o_no_so_fora_do_modo_simulado(valor, abre, monkeypatch):
    from hefesto_dualsense4unix.integrations import uinput_keyboard
    from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice
    from hefesto_dualsense4unix.utils import xdg_paths
    criados = []
    monkeypatch.setitem(sys.modules, "uinput", SimpleNamespace(
        Device=lambda _caps, name="": criados.append(name) or SimpleNamespace(destroy=lambda: None)))
    monkeypatch.setattr(uinput_keyboard, "fake_mode_enabled", xdg_paths.fake_mode_enabled)
    monkeypatch.setenv(CHAVE, valor)
    teclado = UinputKeyboardDevice()
    assert teclado.start() is True, f"{PAD_DE_PAPEL}: o teclado do simulado nasce de papel"
    assert bool(criados) is abre, f"{SIMULADO_NAO_TOCA}: {criados}"
    teclado.stop()


@pytest.mark.parametrize("valor,liga", [("0", True), ("1", False)])
def test_o_cliente_do_broker_so_liga_no_do_sistema_fora_do_modo_simulado(valor, liga, monkeypatch):
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as hbc
    ligados = []

    def conectar(caminho):
        ligados.append(caminho)
        raise ConnectionRefusedError(caminho)
    monkeypatch.setattr(hbc.socket, "socket", lambda *_a: SimpleNamespace(
        settimeout=lambda _s: None, connect=conectar, close=lambda: None))
    monkeypatch.delenv(hbc.SOCKET_PATH_ENV, raising=False)
    monkeypatch.setenv(CHAVE, valor)
    apontado = "/caminho/de/mentira/broker.sock"
    assert hbc.HidrawBrokerClient().ping() is False
    assert hbc.HidrawBrokerClient(apontado).ping() is False
    esperado = [hbc.DEFAULT_SOCKET_PATH, apontado] if liga else [apontado]
    assert ligados == esperado, SIMULADO_NAO_TOCA


@pytest.mark.parametrize("valor,escreve", [("0", True), ("1", False)])
def test_o_bluez_de_verdade_so_recebe_escrita_fora_do_modo_simulado(valor, escreve, monkeypatch):
    from hefesto_dualsense4unix.integrations import bluez_dbus
    pedidos: list[str] = []

    def _executar(argumentos):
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
    assert pedidos[0] == "get-property"
    assert (pedidos[1:] != []) is escreve, f"{SIMULADO_NAO_TOCA}: {pedidos}"
    assert all(e.nem_tentou for e in escritas) is not escreve


PAD_DE_PAPEL = "D-1912-O-SERVICO-SIMULADO-EMULA-COM-PAD-DE-PAPEL"
NASCEDOUROS_DE_HOJE = {
    "integrations/uhid_gamepad.py:_criar_o_device", "integrations/uhid_gamepad.py:_pedir_ao_broker",
    "integrations/uinput_gamepad.py:_create_device", "integrations/uinput_keyboard.py:start",
    "integrations/uinput_mouse.py:_o_no",
}


def _nasce_no(chamada, fabricas):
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


def _nascedouros():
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


def test_todo_criador_de_no_de_aparelho_passa_pela_guarda_do_modo_simulado():
    achados = _nascedouros()
    assert set(achados) >= NASCEDOUROS_DE_HOJE, f"a régua deixou de ver: {NASCEDOUROS_DE_HOJE - set(achados)}"
    sem_guarda = sorted(nome for nome, guarda in achados.items() if not guarda)
    assert sem_guarda == [], f"{PAD_DE_PAPEL}: nasce nó sem consultar o modo simulado em {sem_guarda}"


@pytest.mark.parametrize("valor,e_fake", [("0", False), ("1", True)])
def test_o_controle_e_o_fake_so_com_a_chave_em_um(valor, e_fake, monkeypatch):
    from hefesto_dualsense4unix.core import backend_pydualsense
    from hefesto_dualsense4unix.daemon.main import build_controller

    class _Real:
        pass
    monkeypatch.setattr(backend_pydualsense, "PyDualSenseController", _Real)
    monkeypatch.setenv(CHAVE, valor)
    assert isinstance(build_controller(), FakeController) is e_fake


tela_citada = _roteiro("check_a_tela_citada_existe")


BARRA = ('<a class="aba ativa" href="01-jogar.html">Jogar</a>'
         '<a class="aba" href="09-sistema.html">Sistema</a>')


def _arvore(tmp_path, arquivos):
    paginas = tmp_path / tela_citada.INTERFACE / "paginas"
    paginas.mkdir(parents=True)
    (paginas / "01-jogar.html").write_text(
        BARRA + '<button aria-label="Guardar tudo">Salvar perfil</button>', encoding="utf-8")
    return _escreve(tmp_path, arquivos)


def test_o_texto_que_cita_o_que_a_tela_tem_passa(tmp_path):
    arquivos = {
        "docs/usage/abas.md": "Abra a aba Sistema e clique em **Salvar perfil** ou em **Guardar tudo**.\n",
        "src/pacote/servico.py": 'AVISO = "na aba Jogar, use «Salvar perfil»"\n',
    }
    assert tela_citada.achados(_arvore(tmp_path, arquivos), sorted(arquivos)) == []


def test_a_aba_e_o_botao_que_sairam_da_tela_sao_acusados(tmp_path):
    arquivos = {
        "docs/usage/abas.md": "Clique em **Apagar tudo**.\n",
        "src/pacote/servico.py": 'AVISO = "veja a aba Configurações e o botão «Corrigir tudo»"\n',
    }
    assert tela_citada.achados(_arvore(tmp_path, arquivos), sorted(arquivos)) == [
        "docs/usage/abas.md:1: «Apagar tudo» não está na tela",
        "src/pacote/servico.py:1: aba «Configurações» não está na barra",
        "src/pacote/servico.py:1: «Corrigir tudo» não está na tela",
    ]


GUIA = tela_citada.GUIA_DOS_EMULADORES
ROTULO = f"{tela_citada.INTERFACE}/desenho_da_experimental.py"


def test_o_guia_dos_emuladores_cita_o_gesto_da_tela():
    assert tela_citada.gestos_sem_guia(RAIZ) == []


@pytest.mark.parametrize("na_tela,no_guia,ruins", [
    ("Ligar giro", "**Ligar giro**", []),
    ("Ligar giro", "à mão", ["{}: falta citar «Ligar giro», que a tela tem"]),
    ("Ligar tudo", "**Ligar giro**", ["{}:1: «Ligar giro» não está na tela",
                                      "{}: falta citar «Ligar tudo», que a tela tem"]),
    ("", "à mão", [ROTULO + ": falta o rótulo ROTULO_DO_MOVIMENTO, que {} tem de citar"]),
])
def test_o_guia_que_cala_o_gesto_da_tela_e_acusado(tmp_path, na_tela, no_guia, ruins):
    guias = (tela_citada.GUIA_DAS_ABAS, GUIA)
    raiz = _arvore(tmp_path, dict.fromkeys(guias, no_guia) | {ROTULO: f'ROTULO_DO_MOVIMENTO = "{na_tela}"'})
    for guia in guias:
        achou = tela_citada.achados(raiz, [guia]) + tela_citada.gestos_sem_guia(raiz)
        assert [a for a in achou if guia in a] == [r.format(guia) for r in ruins]


arquivo_citado = _roteiro("check_o_arquivo_citado_existe")


EXISTENTES = frozenset({
    "docs/guia.md", "src/pacote/servico.py", "tests/unit/test_o_servico_sobe.py", "docs/usage/figura.png",
})


def test_a_citacao_de_arquivo_e_de_teste_que_existem_passa():
    textos = {"docs/guia.md": (
        "O serviço mora em `src/pacote/servico.py:12` e em `src/pacote/`; a figura é [esta](usage/figura.png) "
        "e o [site](https://exemplo.org/x.md).\n"
        "A prova é `tests/unit/test_o_servico_sobe.py` (test_o_servico_sobe_sozinho) e `scripts/*.sh` não conta.\n"
        "A prova antiga é [`test_que_saiu_do_repositorio.py`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/"
        "blob/c0d5ee7b0f/tests/unit/test_que_saiu_do_repositorio.py).\n"
    )}
    assert arquivo_citado.achados(textos, EXISTENTES, "def test_o_servico_sobe_sozinho():\n    pass\n") == []


def test_o_arquivo_o_elo_e_o_teste_que_sairam_sao_acusados():
    textos = {"docs/guia.md": "Veja `scripts/sumiu.py`, [isto](usage/sumiu.png) e test_o_que_ninguem_escreveu.\n"}
    assert arquivo_citado.achados(textos, EXISTENTES, "") == [
        "docs/guia.md:1: scripts/sumiu.py não existe no repositório",
        "docs/guia.md:1: docs/usage/sumiu.png não existe no repositório",
        "docs/guia.md:1: o teste test_o_que_ninguem_escreveu não existe em tests/",
    ]


def test_o_pacote_novo_fora_do_mapa_e_acusado():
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


def _paridade(linhas, teto):
    existentes = EXISTENTES | {"tests/mordidas/luz.json"}
    return arquivo_citado.paridade_sem_prova(CABECALHO_DO_MAPA + linhas, existentes, PROVAS.__getitem__, teto)


def test_a_afirmacao_de_transporte_sem_prova_e_acusada_em_todo_controle():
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
    sobe = "a prova `tests/unit/test_o_servico_sobe.py` não fala de"
    assert _paridade(errado, 1) == [f"docs/data/mapa-controles.csv: {x}" for x in (
        "`luz.lightbar` (`dualsense`) afirma `sim` sem prova", "a prova `tests/unit/test_que_sumiu.py` não existe",
        f"{sobe} `vibracao.rumble`", "a prova `docs/guia.md` não é um teste de tests/",
        "a prova `tests/mordidas/luz.json` não é um teste de tests/", f"{sobe} `audio.jack`", f"{sobe} `luz`",
        "`audio.volta` (`dualsense`) é `a-provar` sem afirmar `sim`", "3 células `a-provar`, acima do teto 1",
    )], "D-2112-A-PROVA-MORA-EM-TESTS"
    assert _paridade(certo, 2) == [
        "docs/data/mapa-controles.csv: 1 células `a-provar`; baixe o TETO_A_PROVAR de 2 para 1",
    ], "D-2112-O-TETO-DO-A-PROVAR-SO-DESCE"


def test_o_mapa_verdadeiro_tem_prova_e_os_leitores_nao_veem_a_coluna_nova(tmp_path, monkeypatch):
    from hefesto_dualsense4unix.integrations import canal_sem_imu
    from hefesto_dualsense4unix.interface import mesa_viva
    caminho = RAIZ / "docs" / "data" / "mapa-controles.csv"
    texto = caminho.read_text(encoding="utf-8")
    existentes = frozenset(_run(["git", "ls-files"], cwd=RAIZ, check=True).stdout.splitlines())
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
    _escreve(tmp_path, {"tests/unit/test_vivo.py": "",
                        "docs/nota.txt": "ver tests/unit/test_vivo.py e tests/unit/test_que_saiu.py\n"})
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


def _versao_do_python_do_sistema():
    sistema = _run(["bash", "-c", ". scripts/lib/saude_da_venv.sh && python_do_sistema"],
                   cwd=RAIZ).stdout.strip()
    if not sistema:
        return ""
    return _run([sistema, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"]).stdout.strip()


def _raiz_com_a_venv(pasta):
    if (RAIZ / ".venv").is_dir():
        return RAIZ
    if not Path(sys.prefix, "pyvenv.cfg").is_file():
        pytest.skip("o run.sh pede uma .venv, e este Python é o do sistema")
    daqui = f"{sys.version_info[0]}.{sys.version_info[1]}"
    do_sistema = _versao_do_python_do_sistema()
    if do_sistema and do_sistema != daqui:
        pytest.skip(f"o run.sh recusa a .venv de outro Python: este é o {daqui}, o do sistema é o {do_sistema}")
    pasta.mkdir()
    for nome in os.listdir(RAIZ):
        if nome not in (".git", "run.sh"):
            (pasta / nome).symlink_to(RAIZ / nome)
    shutil.copy(RAIZ / "run.sh", pasta)
    caixa = pasta / ".venv" / "bin"
    caixa.mkdir(parents=True)
    for nome in ("python", "python3"):
        (caixa / nome).symlink_to(Path(sys.prefix, "bin", nome))
    shutil.copy(Path(sys.prefix, "pyvenv.cfg"), caixa.parent)
    pacotes = Path(sysconfig.get_path("purelib"))
    meus = caixa.parent / pacotes.relative_to(sys.prefix)
    meus.mkdir(parents=True)
    (meus / "da_arvore.pth").write_text(
        f"import site, sys; site.addsitedir({str(pacotes)!r}); sys.path.insert(0, {str(RAIZ / 'src')!r})\n")
    (caixa / "activate").write_text(f'export VIRTUAL_ENV="{caixa.parent}" PATH="{caixa}:$PATH"\n')
    _programa(caixa, "hefesto-dualsense4unix", f"#!{caixa / 'python'}\nimport sys\n\n"
              "from hefesto_dualsense4unix.cli.app import main\n\nsys.exit(main())\n").chmod(0o755)
    return pasta


def test_o_smoke_roda_num_lar_proprio(tmp_path):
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
    saida = _run(["bash", "run.sh", "--smoke"], cwd=_raiz_com_a_venv(tmp_path / "arvore"), env=ambiente, timeout=120)
    assert saida.returncode == 0
    assert re.search(r"poll\.tick = [1-9]", saida.stdout)
    assert list(casa.iterdir()) == []


def _ambiente_de_casa_nova(casa, **extra):
    ambiente = {k: v for k, v in os.environ.items()
                if not k.startswith("XDG_") and k not in ("HEFESTO_DUALSENSE4UNIX_SKIP_PRESET_SEED",
                                                          "HEFESTO_NA_TELA", CHAVE,
                                                          "HEFESTO_DUALSENSE4UNIX_IPC_SOCKET_NAME")}
    ambiente.update(HOME=str(casa), XDG_CONFIG_HOME=str(casa / "config"),
                    XDG_STATE_HOME=str(casa / "state"), XDG_DATA_HOME=str(casa / "data"), **extra)
    return ambiente


def _conferir_o_fim_do_dev(saida, casa):
    assert saida.returncode == 0
    servico = re.search(r"\[dev\] serviço simulado: PID (\d+), lar (\S+)", saida.stdout)
    janela = re.search(r"\[dev\] janela: PID (\d+)", saida.stdout)
    assert servico and janela
    assert not Path(f"/proc/{servico.group(1)}").exists()
    assert not Path(f"/proc/{janela.group(1)}").exists()
    assert not Path(servico.group(2)).exists()
    assert list(casa.iterdir()) == []


def _exigir_a_janela(arvore):
    tem_o_gtk = _run([str(arvore / ".venv" / "bin" / "python"), "-c",
                      "import gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk"]).returncode == 0
    if (tem_o_gtk and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))) or EXIGE_GTK_REAL:
        return arvore
    pytest.skip(MOTIVO_SEM_SERVIDOR_GRAFICO if tem_o_gtk else "a janela pede o GTK do sistema, e o Python da .venv não o enxerga")


@pytest.mark.parametrize(("gtk", "tela", "abre"), [(0, ":9", True), (1, ":9", False), (0, "", False), (1, "", False)])
def test_sem_tela_ou_sem_o_gtk_o_modo_de_desenvolvimento_pula_em_vez_de_cair(tmp_path, monkeypatch, gtk, tela, abre):
    monkeypatch.setitem(globals(), "EXIGE_GTK_REAL", False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("DISPLAY", tela)
    _escreve(tmp_path, {".venv/bin/python": f"#!/bin/sh\nexit {gtk}\n"})
    (tmp_path / ".venv" / "bin" / "python").chmod(0o755)
    with contextlib.nullcontext() if abre else pytest.raises(pytest.skip.Exception):
        assert _exigir_a_janela(tmp_path) == tmp_path


def test_o_modo_de_desenvolvimento_sobe_e_limpa_sem_tocar_a_casa(tmp_path):
    casa = tmp_path / "casa"
    casa.mkdir()
    foto = tmp_path / "janela.png"
    saida = _run(
        ["bash", "run.sh", "--dev", "--oculta", "--segundos", "4", "--foto", str(foto)],
        cwd=_exigir_a_janela(_raiz_com_a_venv(tmp_path / "arvore")),
        env=_ambiente_de_casa_nova(casa, HEFESTO_DUALSENSE4UNIX_DEV_DURATION="20"),
        timeout=180)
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


def _arvore_com_dubles(raiz):
    python = Path("/usr/bin/python3") if Path("/usr/bin/python3").exists() else Path(sys.executable)
    versao = _run([str(python), "-c", "import sys;print('%d.%d.%d'%sys.version_info[:3])"], check=True).stdout.strip()
    binarios = raiz / ".venv" / "bin"
    _escreve(raiz, {**{a: (RAIZ / a).read_text(encoding="utf-8") for a in ("run.sh", "scripts/lib/saude_da_venv.sh")},
                    "scripts/abrir_interface.py": _JANELA_DE_MENTIRA.format(),
                    ".venv/pyvenv.cfg": f"home = {python.parent}\nversion = {versao}\n",
                    ".venv/bin/activate": f'export PATH="{binarios}:$PATH"\n',
                    ".venv/bin/hefesto-dualsense4unix": _SERVICO_DE_MENTIRA.format(python=python)})
    (binarios / "python").symlink_to(python)
    (binarios / "hefesto-dualsense4unix").chmod(0o755)


@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_o_modo_de_desenvolvimento_encerra_pelo_pid_o_que_subiu(tmp_path, transporte):
    raiz, casa, relato = tmp_path / "arvore", tmp_path / "casa", tmp_path / "relato.json"
    do_servico = tmp_path / "servico.json"
    casa.mkdir()
    _arvore_com_dubles(raiz)
    saida = _run(
        ["bash", "run.sh", "--dev", f"--{transporte}", "--oculta", "--segundos", "4"], cwd=raiz,
        env=_ambiente_de_casa_nova(casa, HEFESTO_DUALSENSE4UNIX_DEV_DURATION="2",
                                   RELATO_DA_JANELA=str(relato), RELATO_DO_SERVICO=str(do_servico)),
        timeout=60)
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
        monkeypatch, simulado, esperado):
    from hefesto_dualsense4unix.app import arranque
    from hefesto_dualsense4unix.app.actions import atos_da_bandeja, atualizador, versao_ao_abrir
    from hefesto_dualsense4unix.interface import abrir as ai
    chamados: list[str] = []
    monkeypatch.setenv("HEFESTO_NA_TELA", "1")
    monkeypatch.setenv(CHAVE, simulado)
    def anota(nome):
        return lambda *_a, **_k: chamados.append(nome)
    for dono, nome, valor in (
        (sys, "argv", list(sys.argv)), (arranque, "sanear_loaders_do_gdk_pixbuf", lambda: False),
        (ai, "diario_da_janela", lambda: None), (ai, "achar_o_piloto", lambda: "piloto_de_mentira"),
        (ai, "tomar_a_vez", lambda _a: ""), (ai, "vestir_a_identidade", lambda _c: []),
        (ai.runpy, "run_module", anota("piloto")), (ai, "trazer_o_servico", anota("serviço")),
        (atos_da_bandeja, "garantir_a_bandeja", anota("bandeja")),
        (atualizador, "conferir_ao_abrir", anota("conferir")), (versao_ao_abrir, "baixar_ao_abrir", anota("baixar")),
    ):
        monkeypatch.setattr(dono, nome, valor)
    assert ai.abrir([]) == 0
    assert chamados == esperado


def _preparacao(tmp_path, bash, python3, **ambiente):
    for nome in ("scripts/dev_bootstrap.sh", "scripts/lib/saude_da_venv.sh", ".venv/bin/activate"):
        alvo = tmp_path / nome
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_bytes(b"" if nome.startswith(".venv") else (RAIZ / nome).read_bytes())
    saida = _run(
        [bash, "-c", f"sudo() {{ echo CHAMOU-SUDO; }}; python3() {{ {python3}; }}; pip() {{ :; }}; "
                     "export -f sudo python3 pip; . scripts/dev_bootstrap.sh --with-tray"],
        cwd=tmp_path, timeout=60, **ambiente)
    assert "CHAMOU-SUDO" not in saida.stdout + saida.stderr
    assert "Bootstrap concluído." in saida.stdout
    return saida.stdout


def test_a_preparacao_do_ambiente_nao_pede_senha(tmp_path):
    assert "HEFESTO_NA_TELA=1 ./run.sh --dev" in _preparacao(tmp_path, "bash", ":")


@pytest.mark.parametrize(("distro", "comando", "pacote"), [
    ('ID=pop\nID_LIKE="ubuntu debian"', "sudo apt install", "libhidapi-dev"),
    ("ID=endeavouros\nID_LIKE=arch", "sudo pacman -S --needed", "xorg-server-xvfb"),
    ("ID=fedora", "sudo dnf install", "hidapi-devel"),
    ('ID=opensuse-tumbleweed\nID_LIKE="opensuse suse"', None, "libhidapi-dev"),
])
def test_a_preparacao_diz_o_que_falta_no_idioma_de_cada_distribuicao(
        tmp_path, distro, comando, pacote):
    (tmp_path / "os-release").write_text(distro + "\n", encoding="utf-8")
    (tmp_path / "vazio").mkdir()
    saida = _preparacao(tmp_path, "/bin/bash", '[ "$1" != -c ]', env={
        "PATH": str(tmp_path / "vazio"), "HEFESTO_DUALSENSE4UNIX_OS_RELEASE": str(tmp_path / "os-release")})
    linha = next((li for li in saida.splitlines() if "faltam bibliotecas" in li), "")
    assert pacote in linha
    if comando is None:
        assert "sudo" not in linha
    else:
        assert f"{comando} " in linha


def test_a_arvore_com_a_venv_nao_se_monta_com_o_python_de_outra_versao(tmp_path, monkeypatch):
    modulo = sys.modules[__name__]
    raiz = tmp_path / "raiz"
    raiz.mkdir()
    prefixo = tmp_path / "prefixo"
    prefixo.mkdir()
    (prefixo / "pyvenv.cfg").write_text("version = 9.9\n", encoding="utf-8")
    monkeypatch.setattr(modulo, "RAIZ", raiz)
    monkeypatch.setattr(sys, "prefix", str(prefixo))
    monkeypatch.setattr(modulo, "_versao_do_python_do_sistema", lambda: "9.9")
    with pytest.raises(pytest.skip.Exception, match="de outro Python"):
        _raiz_com_a_venv(tmp_path / "arvore")
    assert not (tmp_path / "arvore").exists()
