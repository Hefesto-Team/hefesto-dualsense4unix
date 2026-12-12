from __future__ import annotations

from pathlib import Path

from hefesto_dualsense4unix.integrations import camadas_vulkan as cv


def test_a_volta_das_camadas_apaga_a_escolha_e_a_steam_volta_a_decidir(tmp_path: Path) -> None:
    cv.gravar_camadas_da_steam_fora(True, config_home=tmp_path)
    assert cv.camadas_da_steam_fora(tmp_path), "a escolha não ficou gravada"
    cv.gravar_camadas_da_steam_fora(False, config_home=tmp_path)
    assert not cv.camadas_da_steam_fora(tmp_path), (
        "a volta das camadas não desfez a escolha: o caminho de volta quebrou")
    assert not cv.caminho_da_escolha(tmp_path).exists()
