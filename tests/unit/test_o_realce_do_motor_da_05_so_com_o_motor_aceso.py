"""O realce laranja do motor da 05 só aparece com o motor aceso e nunca pinta o corpo do controle.
"""
from __future__ import annotations

import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

MOCKUP = RAIZ / "mockup"


def test_o_realce_do_motor_so_aparece_com_o_motor_aceso_e_nunca_pinta_o_corpo() -> None:
    desenho = (MOCKUP / "05-vibracao.html").read_text(encoding="utf-8")
    seletores: list[str] = []
    achou = desenho.find("stroke:var(--orange)")
    while achou >= 0:
        seletores.append(desenho[desenho.rfind("}", 0, achou) + 1:desenho.rfind("{", 0, achou)])
        achou = desenho.find("stroke:var(--orange)", achou + 1)
    seletores = [s for s in seletores if "feat-rumble" in s]
    assert seletores, "o realce laranja do motor saiu da 05"
    for seletor in seletores:
        for parte in seletor.split(","):
            assert re.search(r'\[id\$="-feat-rumble-(esquerdo|direito)"\]\s+\.peca\s*$', parte), (
                f"o laranja do motor pinta {parte.strip()!r}: a borda do corpo é a do plástico")
    assert re.search(r"\.vib \.ds-svg \.oculta\{opacity:0 !important\}", desenho), (
        "o grupo apagado deixou de sumir: o realce apareceria sem o motor aceso")
    assert re.search(r"\.oculta\.acesa\{opacity:\.95 !important", desenho)
    svg = (RAIZ / "src/hefesto_dualsense4unix/interface/ds_limpo.svg").read_text(encoding="utf-8")
    for lado in ("esquerdo", "direito"):
        assert re.search(rf'id="feat-rumble-{lado}" class="oculta"', svg), (
            f"o motor {lado} nasce aceso no desenho do controle")
