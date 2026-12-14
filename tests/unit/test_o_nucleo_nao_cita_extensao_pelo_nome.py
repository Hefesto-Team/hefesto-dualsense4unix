import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
TETO = {"imersao": 13, "lutris": 8, "retroarch": 4, "dolphin": 3, "mgba": 3, "kytyps5": 1}


def _arquivos_que_citam(nome: str) -> int:
    padrao = re.compile(rf"\b{nome}\b", re.IGNORECASE)
    conta = 0
    for arquivo in RAIZ.rglob("*.py"):
        if "mods" in arquivo.relative_to(RAIZ).parts:
            continue
        if padrao.search(arquivo.read_text(encoding="utf-8", errors="replace")):
            conta += 1
    return conta


def _medido() -> dict[str, int]:
    return {n: _arquivos_que_citam(n) for n in TETO}


def test_o_numero_de_citacoes_so_cai():
    medido = _medido()
    passou = {n: medido[n] for n in TETO if medido[n] > TETO[n]}
    assert not passou, f"o núcleo passou a citar mais: {passou}"


def test_o_teto_acompanha_a_queda():
    medido = _medido()
    folga = {n: (TETO[n], medido[n]) for n in TETO if medido[n] < TETO[n]}
    assert not folga, f"baixe o TETO para o número medido: {folga}"
