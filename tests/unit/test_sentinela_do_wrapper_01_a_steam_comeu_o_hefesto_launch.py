from __future__ import annotations

import json
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sw
from hefesto_dualsense4unix.integrations import steam_launch_options as slo

_TAB = "\t"

FICTICIO03 = "9967153"
LINHA_FICTICIO03 = "VKD3D_CONFIG=no_upload_hvv %command%"

LINHA_ESTENDIDA = (
    "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6,0x057e/0x2009 %command%"
)

LINHA_FORA_DO_ALCANCE = (
    'SDL_GAMECONTROLLER_IGNORE_DEVICES="0x054c/0x0ce6,0x057e/0x2009" %command%'
)


def _vdf(apps: dict[str, str | None]) -> str:
    blocos = []
    for appid, valor in apps.items():
        linha = (
            f'{_TAB * 6}"LaunchOptions"{_TAB * 2}"{slo._vdf_escape(valor)}"\n'
            if valor is not None
            else ""
        )
        blocos.append(
            f'{_TAB * 5}"{appid}"\n{_TAB * 5}{{\n'
            f"{linha}"
            f'{_TAB * 6}"playtime"{_TAB * 2}"42"\n'
            f"{_TAB * 5}}}\n"
        )
    return (
        '"UserLocalConfigStore"\n{\n'
        f'{_TAB}"Software"\n{_TAB}{{\n'
        f'{_TAB * 2}"Valve"\n{_TAB * 2}{{\n'
        f'{_TAB * 3}"Steam"\n{_TAB * 3}{{\n'
        f'{_TAB * 4}"apps"\n{_TAB * 4}{{\n'
        f"{''.join(blocos)}"
        f"{_TAB * 4}}}\n{_TAB * 3}}}\n{_TAB * 2}}}\n{_TAB}}}\n}}\n"
    )


def _escrever(tmp_path: Path, apps: dict[str, str | None]) -> Path:
    alvo = tmp_path / "localconfig.vdf"
    alvo.write_text(_vdf(apps), encoding="utf-8")
    return alvo


def _registro(tmp_path: Path, appids: list[str]) -> Path:
    alvo = tmp_path / "wrapper-visto.json"
    alvo.write_text(
        json.dumps({"schema": 1, "appids": {a: "1786000000" for a in appids}}),
        encoding="utf-8",
    )
    return alvo


@pytest.fixture
def steam_fechada(monkeypatch):
    for mod in (sw, slo):
        monkeypatch.setattr(mod, "steam_running", lambda: False)
        monkeypatch.setattr(mod, "steam_game_running", lambda: False)


@pytest.fixture(autouse=True)
def optout_isolado(monkeypatch, tmp_path):
    alvo = tmp_path / "jogos_sem_wrapper.txt"
    monkeypatch.setattr(slo, "sem_wrapper_path", lambda *a, **k: alvo)


@pytest.fixture(autouse=True)
def sem_nome_de_jogo(monkeypatch):
    monkeypatch.setattr(sw, "rotulo_do_jogo", lambda a, home=None: f"appid {a}")


def test_censo_separa_o_que_perdeu_do_que_nunca_teve(tmp_path: Path, steam_fechada):
    vdf = _escrever(
        tmp_path,
        {
            "111": slo.WRAPPER_LAUNCH,
            "222": f"{slo.WRAPPER_PREFIX} MANGOHUD=1 %command%",
            FICTICIO03: LINHA_FICTICIO03,
            "444": None,
        },
    )
    censo = sw.censo_do_wrapper(
        vdfs=[vdf], registro=_registro(tmp_path, ["111", "222", FICTICIO03])
    )

    assert sorted(censo.com_wrapper) == ["111", "222"]
    assert [j.appid for j in censo.regressoes] == [FICTICIO03]
    assert [j.appid for j in censo.novos] == ["444"]
    assert censo.regressoes[0].opcoes == LINHA_FICTICIO03


def test_censo_nao_escreve_no_vdf_nem_com_a_steam_aberta(tmp_path: Path, monkeypatch):
    for mod in (sw, slo):
        monkeypatch.setattr(mod, "steam_running", lambda: True)
        monkeypatch.setattr(mod, "steam_game_running", lambda: True)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_bytes()

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro(tmp_path, [FICTICIO03]))

    assert vdf.read_bytes() == antes
    assert censo.steam_aberta is True
    assert censo.jogo_aberto is True
    assert [j.appid for j in censo.faltantes] == [FICTICIO03]


def test_vdf_pego_no_meio_da_regravacao_nao_vira_alarme(tmp_path: Path, steam_fechada):
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text('"UserLocalConfigStore"\n{\n}\n', encoding="utf-8")

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro(tmp_path, ["111"]))

    assert censo.faltantes == []
    assert len(censo.erros) == 1
    assert "regravação" in censo.erros[0]


def test_a_lista_estendida_a_mao_entra_no_reparo(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {"999": LINHA_ESTENDIDA})

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro(tmp_path, []))

    assert censo.intocaveis == []
    assert [j.appid for j in censo.reparaveis] == ["999"]
    frase = sw.frase_do_aviso(censo)
    assert "não vou tocar" not in frase
    assert "nunca recebeu" in frase


def test_o_que_a_subtracao_nao_alcanca_continua_intocavel(
    tmp_path: Path, steam_fechada
):
    vdf = _escrever(tmp_path, {"999": LINHA_FORA_DO_ALCANCE})

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro(tmp_path, []))

    assert [j.appid for j in censo.intocaveis] == ["999"]
    assert censo.reparaveis == []
    assert "não vou tocar" in sw.frase_do_aviso(censo)


def test_o_reparo_da_lista_estendida_preserva_o_device_do_usuario(
    tmp_path: Path, steam_fechada
):
    vdf = _escrever(tmp_path, {"999": LINHA_ESTENDIDA})

    status, _censo, _res = sw.reparar_ou_adiar(vdfs=[vdf],
                                               registro=_registro(tmp_path, []))

    assert status == sw.REPARO_FEITO, status
    depois = slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))["999"]
    assert depois.startswith(slo.WRAPPER_PREFIX + " ")
    assert "0x057e/0x2009" in depois, "o device que O USUÁRIO escondeu foi jogado fora"
    assert "0x054c/0x0ce6" not in depois


def test_o_aviso_nomeia_o_jogo_e_o_sintoma(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro(tmp_path, [FICTICIO03]))

    frase = sw.frase_do_aviso(censo)

    assert FICTICIO03 in frase
    assert "perdeu" in frase
    assert "Bluetooth" in frase
    assert "perfil aplicado" in frase


def test_com_a_steam_aberta_o_aviso_pede_para_fechar_e_explica(
    tmp_path: Path, monkeypatch
):
    monkeypatch.setattr(sw, "steam_running", lambda: True)
    monkeypatch.setattr(sw, "steam_game_running", lambda: False)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro(tmp_path, [FICTICIO03]))

    frase = sw.frase_do_aviso(censo)

    assert "Steam FECHADA" in frase
    assert "regrava o arquivo" in frase


def test_sem_faltante_nao_ha_frase(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {"111": slo.WRAPPER_LAUNCH})

    assert sw.frase_do_aviso(sw.censo_do_wrapper(vdfs=[vdf], registro=tmp_path / "r.json")) == ""


def test_o_reparo_repoe_o_wrapper_preservando_o_vkd3d(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03, "111": slo.WRAPPER_LAUNCH})
    registro = _registro(tmp_path, [FICTICIO03, "111"])

    status, _, _ = sw.reparar_ou_adiar(vdfs=[vdf], registro=registro)

    assert status == sw.REPARO_FEITO
    nova = slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))[FICTICIO03]
    assert slo.WRAPPER_PREFIX in nova
    assert "VKD3D_CONFIG=no_upload_hvv" in nova
    assert nova.endswith("%command%")
    assert (
        slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))["111"]
        == slo.WRAPPER_LAUNCH
    )


def test_o_reparo_e_idempotente(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    registro = _registro(tmp_path, [FICTICIO03])

    sw.reparar_ou_adiar(vdfs=[vdf], registro=registro)
    depois_de_um = vdf.read_text(encoding="utf-8")
    status, _, _ = sw.reparar_ou_adiar(vdfs=[vdf], registro=registro)

    assert status == sw.REPARO_NADA
    assert vdf.read_text(encoding="utf-8") == depois_de_um
    assert depois_de_um.count("hefesto-launch") == 2
    assert depois_de_um.count("VKD3D_CONFIG") == 1


def test_ha_backup_antes_de_escrever(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_text(encoding="utf-8")

    sw.reparar_ou_adiar(vdfs=[vdf], registro=_registro(tmp_path, [FICTICIO03]))

    backups = list(tmp_path.glob("localconfig.vdf.bak.hefesto-launch-*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == antes


def test_com_jogo_aberto_adia_antes_de_olhar_a_steam(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sw, "steam_running", lambda: True)
    monkeypatch.setattr(sw, "steam_game_running", lambda: True)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_bytes()

    status, censo, resultado = sw.reparar_ou_adiar(
        vdfs=[vdf], registro=_registro(tmp_path, [FICTICIO03])
    )

    assert status == sw.REPARO_ADIADO_JOGO
    assert resultado is None
    assert vdf.read_bytes() == antes
    assert "mata o jogo" in sw.frase_do_aviso(censo)


def test_com_a_steam_aberta_adia_sem_tocar_no_vdf(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sw, "steam_running", lambda: True)
    monkeypatch.setattr(sw, "steam_game_running", lambda: False)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_bytes()

    status, _, resultado = sw.reparar_ou_adiar(
        vdfs=[vdf], registro=_registro(tmp_path, [FICTICIO03])
    )

    assert status == sw.REPARO_ADIADO_STEAM
    assert resultado is None
    assert vdf.read_bytes() == antes


def test_adiado_hoje_reparado_quando_o_usuario_fechar(tmp_path: Path, monkeypatch):
    aberta = {"steam": True}
    for mod in (sw, slo):
        monkeypatch.setattr(mod, "steam_running", lambda: aberta["steam"])
        monkeypatch.setattr(mod, "steam_game_running", lambda: False)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    registro = _registro(tmp_path, [FICTICIO03])

    assert sw.reparar_ou_adiar(vdfs=[vdf], registro=registro)[0] == sw.REPARO_ADIADO_STEAM
    aberta["steam"] = False
    assert sw.reparar_ou_adiar(vdfs=[vdf], registro=registro)[0] == sw.REPARO_FEITO
    assert "VKD3D_CONFIG=no_upload_hvv" in vdf.read_text(encoding="utf-8")


def test_jogo_recusado_pelo_usuario_nao_avisa_nem_repara(tmp_path: Path, steam_fechada):
    lista = tmp_path / "jogos_sem_wrapper.txt"
    assert slo.marcar_jogo_sem_wrapper(FICTICIO03, path=lista) == "adicionado"
    assert slo.ler_jogos_sem_wrapper(lista) == [FICTICIO03]
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_bytes()

    censo = sw.censo_do_wrapper(
        vdfs=[vdf],
        registro=_registro(tmp_path, [FICTICIO03]),
        recusados=slo.ler_jogos_sem_wrapper(lista),
    )
    status, _, _ = sw.reparar_ou_adiar(vdfs=[vdf], registro=tmp_path / "r2.json")

    assert censo.faltantes == []
    assert censo.recusados == [FICTICIO03]
    assert sw.frase_do_aviso(censo) == ""
    assert status in (sw.REPARO_NADA, sw.REPARO_FEITO)
    assert vdf.read_bytes() == antes
    assert slo.desmarcar_jogo_sem_wrapper(FICTICIO03, path=lista) == "removido"
    assert slo.ler_jogos_sem_wrapper(lista) == []


def test_a_recusa_do_usuario_sobrevive_ao_install(tmp_path: Path, steam_fechada, capsys):
    lista = tmp_path / "jogos_sem_wrapper.txt"
    slo.marcar_jogo_sem_wrapper(FICTICIO03, path=lista)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03, "111": None})

    rc = slo.main(["--apply", "--vdf", str(vdf)])

    assert rc == 0
    opcoes = slo.read_apps_by_appid(vdf.read_text(encoding="utf-8"))
    assert opcoes[FICTICIO03] == LINHA_FICTICIO03
    assert slo.WRAPPER_PREFIX in (opcoes["111"] or "")
    assert "fora do wrapper por escolha" in capsys.readouterr().out


def test_o_censo_anota_quem_tem_o_wrapper_hoje(tmp_path: Path, steam_fechada):
    registro = tmp_path / "wrapper-visto.json"
    vdf = _escrever(tmp_path, {"111": slo.WRAPPER_LAUNCH})

    sw.censo_do_wrapper(vdfs=[vdf], registro=registro)

    assert "111" in sw.ler_registro(registro)
    _escrever(tmp_path, {"111": "VKD3D_CONFIG=no_upload_hvv %command%"})
    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=registro)
    assert [j.motivo for j in censo.faltantes] == [sw.MOTIVO_REGRESSAO]


def test_registro_corrompido_nao_inventa_regressao(tmp_path: Path, steam_fechada):
    registro = tmp_path / "wrapper-visto.json"
    registro.write_text("{ não é json", encoding="utf-8")
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=registro)

    assert [j.motivo for j in censo.faltantes] == [sw.MOTIVO_NOVO]


def test_roda_avulso_com_o_python3_do_sistema(tmp_path: Path):
    import subprocess
    import sys

    modulo = (
        Path(sw.__file__).resolve().parent / "sentinela_do_wrapper.py"
    )
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03, "111": slo.WRAPPER_LAUNCH})
    ambiente = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path),
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
    }

    proc = subprocess.run(
        [sys.executable, "-S", "-E", str(modulo), "--relatorio", "--vdf", str(vdf)],
        capture_output=True,
        text=True,
        env=ambiente,
        cwd=str(tmp_path),
        timeout=60,
    )

    assert proc.returncode == 0, proc.stderr
    assert "ModuleNotFoundError" not in proc.stderr
    assert FICTICIO03 in proc.stdout


_RAIZ = Path(sw.__file__).resolve().parents[3]


def _avulsos_do_instalador() -> list[str]:
    import re

    achados: set[str] = set()
    for nome in ("install.sh", "uninstall.sh"):
        texto = (_RAIZ / nome).read_text(encoding="utf-8")
        achados.update(re.findall(r"\$\{ROOT_DIR\}/(src/[\w/]+\.py)", texto))
    return sorted(achados)


def test_o_instalador_ainda_roda_os_avulsos_da_regua() -> None:
    avulsos = _avulsos_do_instalador()
    assert {
        "src/hefesto_dualsense4unix/integrations/proton_pin.py",
        "src/hefesto_dualsense4unix/integrations/sentinela_do_wrapper.py",
        "src/hefesto_dualsense4unix/integrations/camadas_vulkan.py",
    } <= set(avulsos), avulsos


@pytest.mark.parametrize("avulso", _avulsos_do_instalador())
def test_todo_avulso_do_instalador_carrega_so_com_a_biblioteca_padrao(
    avulso: str, tmp_path: Path
) -> None:
    import subprocess
    import sys

    ambiente = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path),
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_RUNTIME_DIR": str(tmp_path / "run"),
    }
    proc = subprocess.run(
        [sys.executable, "-S", "-E", str(_RAIZ / avulso), "--help"],
        capture_output=True,
        text=True,
        env=ambiente,
        cwd=str(tmp_path),
        timeout=60,
    )

    assert "Traceback" not in proc.stderr, proc.stderr
    assert proc.returncode in (0, 2), proc.stderr


def test_read_apps_enxerga_o_app_sem_a_linha(tmp_path: Path):
    texto = _vdf({"111": slo.WRAPPER_LAUNCH, "222": None})

    assert slo.read_apps_by_appid(texto) == {"111": slo.WRAPPER_LAUNCH, "222": None}
    assert slo.read_launch_options_by_appid(texto) == {"111": slo.WRAPPER_LAUNCH}
