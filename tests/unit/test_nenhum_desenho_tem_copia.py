import hashlib
import re
import subprocess
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def test_nenhum_svg_versionado_tem_copia():
    nomes = subprocess.run(
        ["git", "ls-files", "*.svg"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout.split()
    por_resumo = defaultdict(list)
    for nome in nomes:
        arquivo = RAIZ / nome
        if arquivo.is_file():
            por_resumo[hashlib.md5(arquivo.read_bytes()).hexdigest()].append(nome)
    copias = [grupo for grupo in por_resumo.values() if len(grupo) > 1]
    assert not copias, f"desenho repetido: {copias}"


def test_nenhum_svg_versionado_e_copia_com_outra_cor():
    nomes = subprocess.run(
        ["git", "ls-files", "*.svg"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout.split()
    por_desenho = defaultdict(list)
    for nome in nomes:
        arquivo = RAIZ / nome
        if arquivo.is_file():
            sem_cor = re.sub(r"#[0-9a-fA-F]{3,8}\b", "#cor", arquivo.read_text(encoding="utf-8"))
            por_desenho[hashlib.md5(sem_cor.encode()).hexdigest()].append(nome)
    copias = [grupo for grupo in por_desenho.values() if len(grupo) > 1]
    assert not copias, f"desenho repetido com outra cor: {copias}"
