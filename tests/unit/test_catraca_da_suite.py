import csv
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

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
    assert not fora, f"arquivo de teste sem área: teste novo entra no arquivo da área dele: {fora}"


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
    assert not sobrando, f"a área já foi trocada e estes antigos ficaram: {sobrando}"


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
    assert feito.returncode == 1, feito.stdout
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
    assert feito.returncode == 0, feito.stdout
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


def test_o_antigo_dispensado_aparece_para_quem_coordena(tmp_path):
    raiz = _arvore_de_mentira(
        tmp_path, nao_mordem=[{"arquivo": "tests/unit/test_velho_b.py", "porque": "mede só texto"}])
    feito = _provar(raiz)
    assert feito.returncode == 0, feito.stdout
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
    assert len(sem_area) <= A_DECIDIR_NO_MAXIMO, f"sem área: {sem_area}"


def test_todo_apoio_dos_testes_tem_chamador():
    assert _roteiro("troca_de_area").sobras(RAIZ) == []


def test_nenhum_arquivo_dos_testes_define_o_mesmo_nome_duas_vezes():
    repetidos = _roteiro("troca_de_area").repetidos
    dobrados = {a.relative_to(RAIZ).as_posix(): repetidos(a.read_text(encoding="utf-8"))
                for a in MAPA.arquivos_dos_testes(RAIZ) if a.suffix == ".py" and a.is_file()}
    assert not {a: r for a, r in dobrados.items() if r}, "o segundo nome esconde o primeiro de quem o importa"


LINHAS_DO_MAPA = 523
APOIOS_NO_MAXIMO = 120


def _apoios():
    return [
        a.relative_to(RAIZ).as_posix() for a in MAPA.arquivos_dos_testes(RAIZ)
        if not a.name.startswith("test_") and a.name not in ("__init__.py", "conftest.py")
    ]


def test_o_mapa_nao_ganha_linha():
    assert len(_linhas()) <= LINHAS_DO_MAPA, "arquivo de teste novo não nasce: o teste entra no arquivo da área"


def test_os_arquivos_de_teste_so_descem_ate_o_teto():
    vivos = set(_arquivos_de_teste())
    antigos = {linha["arquivo"] for linha in _linhas()} & vivos - set(_das_areas())
    assert len(vivos) <= len(antigos) + TETO_DE_ARQUIVOS
    if not antigos:
        assert len(vivos) <= TETO_DE_ARQUIVOS


def test_os_apoios_dos_testes_so_descem():
    assert len(_apoios()) <= APOIOS_NO_MAXIMO, "apoio novo entra no arquivo da área ou num apoio que já existe"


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
