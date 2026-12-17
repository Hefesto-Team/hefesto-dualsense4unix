import hashlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MODULOS = RAIZ / "assets" / "dkms"
NOME = "preparar-o-fonte.py"


def _somas() -> dict[str, str]:
    return {copia.parent.name: hashlib.sha256(copia.read_bytes()).hexdigest()
            for copia in sorted(MODULOS.glob(f"*/{NOME}"))}


def test_as_copias_sao_identicas() -> None:
    somas = _somas()
    assert len(somas) >= 2
    diferentes = {modulo: soma for modulo, soma in somas.items()
                  if soma != next(iter(somas.values()))}
    assert diferentes == {}, f"cópias que divergiram da de {next(iter(somas))}: {sorted(diferentes)}"


def test_todo_modulo_que_chama_tem_a_copia() -> None:
    chamam = sorted(conf.parent.name for conf in MODULOS.glob("*/dkms.conf")
                    if NOME in conf.read_text(encoding="utf-8", errors="replace"))
    assert chamam and chamam == sorted(set(chamam) & set(_somas()))
