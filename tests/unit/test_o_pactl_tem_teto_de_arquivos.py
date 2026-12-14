from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
TETO = 20


def _arquivos_com_pactl() -> list[str]:
    return sorted(
        str(arquivo.relative_to(RAIZ))
        for arquivo in RAIZ.rglob("*.py")
        if '"pactl"' in arquivo.read_text(encoding="utf-8", errors="replace")
    )


def test_o_pactl_nao_ganha_arquivo_novo():
    achados = _arquivos_com_pactl()
    assert len(achados) <= TETO, f"{len(achados)} arquivos chamam pactl: {achados}"


def test_o_teto_acompanha_a_queda():
    achados = _arquivos_com_pactl()
    assert len(achados) == TETO, f"baixe o TETO para o número medido: {len(achados)}"
