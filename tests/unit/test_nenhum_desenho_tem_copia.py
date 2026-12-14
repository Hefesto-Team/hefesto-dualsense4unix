import hashlib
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
