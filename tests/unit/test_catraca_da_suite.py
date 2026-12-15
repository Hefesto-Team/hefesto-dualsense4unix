import csv
import importlib.util
from pathlib import Path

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
    return sorted(a.relative_to(RAIZ).as_posix() for a in (RAIZ / "tests").rglob("test_*.py"))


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
