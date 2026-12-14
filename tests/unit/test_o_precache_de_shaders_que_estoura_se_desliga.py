from __future__ import annotations

from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import shaders_da_steam as sds

VDF = (
    '"InstallConfigStore"\n{\n\t"ShaderCacheManager"\n\t{\n\t\t"DisableShaderCache"\t\t"1"\n\t}\n'
    '\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
    '\t\t\t\t"ShaderCacheManager"\n\t\t\t\t{\n%s'
    '\t\t\t\t\t"App"\n\t\t\t\t\t{\n\t\t\t\t\t\t"DisableShaderCache"\t\t"1"\n\t\t\t\t\t}\n'
    "\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n"
)
LINHA = '\t\t\t\t\t"DisableShaderCache"\t\t"%s"\n'


@pytest.fixture
def lar(tmp_path, monkeypatch):
    raiz = tmp_path / ".steam" / "steam"
    (raiz / "config").mkdir(parents=True)
    vdf = raiz / "config" / "config.vdf"
    vdf.write_text(VDF % "", encoding="utf-8")
    juntado = raiz / "steamapps" / "shadercache/10/nvidiav1/GLCache/a/b"
    juntado.mkdir(parents=True)
    _tamanho(juntado / "steamapp_merged_shader_cache.bin", 2**32)
    placa = tmp_path / "nvidia"
    placa.touch()
    monkeypatch.setattr(sds, "PLACA_NVIDIA", placa)
    monkeypatch.setattr(sds, "_steam_gate", lambda: None)
    return tmp_path, vdf, juntado / "steamapp_merged_shader_cache.bin"


def _tamanho(arquivo: Path, tamanho: int) -> None:
    with arquivo.open("wb") as aberto:
        aberto.truncate(tamanho)


@pytest.mark.parametrize("antes", ["", LINHA % "0"])
def test_o_arquivo_que_estoura_desliga_e_o_uninstall_devolve(lar, antes):
    home, vdf, _juntado = lar
    vdf.write_text(VDF % antes, encoding="utf-8")
    assert sds.aplicar(home) == sds.DESLIGADO
    assert vdf.read_text(encoding="utf-8") == VDF % (LINHA % "1")
    assert sds.aplicar(home) == sds.NADA
    assert sds.devolver(home) == sds.DEVOLVIDO
    assert vdf.read_text(encoding="utf-8") == VDF % antes
    assert sds.devolver(home) == sds.NADA


@pytest.mark.parametrize("falta", ["placa", "tamanho"])
def test_sem_o_defeito_nada_se_escreve(lar, falta):
    home, vdf, juntado = lar
    if falta == "placa":
        sds.PLACA_NVIDIA.unlink()
    else:
        _tamanho(juntado, 2**32 - 1)
    assert sds.aplicar(home) == sds.NADA
    assert vdf.read_text(encoding="utf-8") == VDF % ""
    assert not sds.estado_path(home).exists()


@pytest.mark.parametrize("religado", ["", LINHA % "0"])
def test_quem_religa_na_steam_nao_e_contrariado(lar, religado):
    home, vdf, _juntado = lar
    assert sds.aplicar(home) == sds.DESLIGADO
    vdf.write_text(VDF % religado, encoding="utf-8")
    assert sds.aplicar(home) == sds.ESCOLHA_DA_PESSOA
    assert sds.devolver(home) == sds.DEVOLVIDO
    assert vdf.read_text(encoding="utf-8") == VDF % religado


def test_quem_ja_tinha_desligado_continua_desligado_depois_do_uninstall(lar):
    home, vdf, _juntado = lar
    vdf.write_text(VDF % (LINHA % "1"), encoding="utf-8")
    assert sds.aplicar(home) == sds.NADA
    assert sds.devolver(home) == sds.NADA
    assert vdf.read_text(encoding="utf-8") == VDF % (LINHA % "1")


def test_com_a_steam_aberta_espera(lar, monkeypatch):
    home, vdf, _juntado = lar
    monkeypatch.setattr(sds, "_steam_gate", lambda: "steam_aberta")
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    assert sds.main(["--aplicar"]) == sds.RC_ADIADO
    assert vdf.read_text(encoding="utf-8") == VDF % ""
    assert not sds.estado_path(home).exists()


def test_a_escrita_que_falha_tenta_de_novo_na_proxima(lar, monkeypatch):
    home, _vdf, _juntado = lar

    def cheio(*_args, **_kw):
        raise OSError("disco cheio")

    with monkeypatch.context() as m:
        m.setattr(sds, "escrever_de_terceiro", cheio)
        with pytest.raises(OSError, match="disco cheio"):
            sds.aplicar(home)
    assert sds.aplicar(home) == sds.DESLIGADO


def test_a_instalacao_nao_desliga_o_precache_sozinha():
    raiz = Path(__file__).resolve().parents[2]
    unit = (raiz / "assets/hefesto-steam-input-guard.service").read_text(encoding="utf-8")
    instalador = (raiz / "install.sh").read_text(encoding="utf-8")
    assert "__SHADERS_DA_STEAM__" not in unit
    assert "__SHADERS_DA_STEAM__" not in instalador
