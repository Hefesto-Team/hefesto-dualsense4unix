"""SENTINELA-WRAPPER-01: a Steam guarda UMA linha por jogo, e comeu a nossa."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sw
from hefesto_dualsense4unix.integrations import steam_launch_options as slo

_TAB = "\t"

FICTICIO03 = "3357650"
LINHA_FICTICIO03 = "VKD3D_CONFIG=no_upload_hvv %command%"

LINHA_ESTENDIDA = (
    "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6,0x057e/0x2009 %command%"
)

LINHA_FORA_DO_ALCANCE = (
    'SDL_GAMECONTROLLER_IGNORE_DEVICES="0x054c/0x0ce6,0x057e/0x2009" %command%'
)


def _vdf(apps: dict[str, str | None]) -> str:
    """localconfig.vdf mínimo. Valor `None` = app SEM a linha LaunchOptions."""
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
    """Registro de 'já foi visto com o wrapper' — a memória que separa"""
    alvo = tmp_path / "wrapper-visto.json"
    alvo.write_text(
        json.dumps({"schema": 1, "appids": {a: "1786000000" for a in appids}}),
        encoding="utf-8",
    )
    return alvo


@pytest.fixture
def steam_fechada(monkeypatch):
    """Sem Steam e sem jogo — o único estado em que a escrita é permitida.

    Precisa valer nos DOIS módulos: a sentinela consulta as suas próprias
    referências importadas, e o `apply_wrapper_to_all_games` consulta as do
    `steam_launch_options`. Patchar só um lado deixaria o outro perguntando à
    máquina de verdade.
    """
    for mod in (sw, slo):
        monkeypatch.setattr(mod, "steam_running", lambda: False)
        monkeypatch.setattr(mod, "steam_game_running", lambda: False)


@pytest.fixture(autouse=True)
def optout_isolado(monkeypatch, tmp_path):
    """Nenhum teste enxerga o `jogos_sem_wrapper.txt` da máquina real — e o
    caminho default aponta para o `tmp_path`, que é onde os testes da recusa
    escrevem."""
    alvo = tmp_path / "jogos_sem_wrapper.txt"
    monkeypatch.setattr(slo, "sem_wrapper_path", lambda *a, **k: alvo)


@pytest.fixture(autouse=True)
def sem_nome_de_jogo(monkeypatch):
    """Sem `appmanifest` de mentira, o rótulo é o appid cru — e é honesto."""
    monkeypatch.setattr(sw, "rotulo_do_jogo", lambda a, home=None: f"appid {a}")


def test_censo_separa_o_que_perdeu_do_que_nunca_teve(tmp_path: Path, steam_fechada):
    """Os quatro casos do defeito, no mesmo vdf."""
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
    """A detecção é a camada que vale COM a Steam viva — é quando se joga."""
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
    """Um vdf sem bloco `apps` legível é ERRO, nunca 'nenhum jogo tem wrapper'."""
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text('"UserLocalConfigStore"\n{\n}\n', encoding="utf-8")

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro(tmp_path, ["111"]))

    assert censo.faltantes == []
    assert len(censo.erros) == 1
    assert "regravação" in censo.erros[0]


def test_a_lista_estendida_a_mao_entra_no_reparo(tmp_path: Path, steam_fechada):
    """ERA `test_linha_com_ignore_estendido_e_intocavel`, e o nome dele era a"""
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
    """A frase de reparo manual NÃO morreu — deixou de ser o caso comum."""
    vdf = _escrever(tmp_path, {"999": LINHA_FORA_DO_ALCANCE})

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro(tmp_path, []))

    assert [j.appid for j in censo.intocaveis] == ["999"]
    assert censo.reparaveis == []
    assert "não vou tocar" in sw.frase_do_aviso(censo)


def test_o_reparo_da_lista_estendida_preserva_o_device_do_usuario(
    tmp_path: Path, steam_fechada
):
    """A prova NO ARQUIVO, que é onde a subtração é a diferença entre curar e"""
    vdf = _escrever(tmp_path, {"999": LINHA_ESTENDIDA})

    status, _censo, _res = sw.reparar_ou_adiar(vdfs=[vdf],
                                               registro=_registro(tmp_path, []))

    assert status == sw.REPARO_FEITO, status
    depois = slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))["999"]
    assert depois.startswith(slo.WRAPPER_PREFIX + " ")
    assert "0x057e/0x2009" in depois, "o device que O USUÁRIO escondeu foi jogado fora"
    assert "0x054c/0x0ce6" not in depois


def test_o_aviso_nomeia_o_jogo_e_o_sintoma(tmp_path: Path, steam_fechada):
    """'1 jogo com problema' não ajuda ninguém a agir. O nome, sim."""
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
    """Adiar calado é o defeito que a HONESTIDADE-STEAM-01 já curou uma vez."""
    monkeypatch.setattr(sw, "steam_running", lambda: True)
    monkeypatch.setattr(sw, "steam_game_running", lambda: False)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro(tmp_path, [FICTICIO03]))

    frase = sw.frase_do_aviso(censo)

    assert "Steam FECHADA" in frase
    assert "regrava o arquivo" in frase


def test_sem_faltante_nao_ha_frase(tmp_path: Path, steam_fechada):
    """Aviso que aparece à toa é aviso que se aprende a ignorar."""
    vdf = _escrever(tmp_path, {"111": slo.WRAPPER_LAUNCH})

    assert sw.frase_do_aviso(sw.censo_do_wrapper(vdfs=[vdf], registro=tmp_path / "r.json")) == ""


def test_o_reparo_repoe_o_wrapper_preservando_o_vkd3d(tmp_path: Path, steam_fechada):
    """A asserção mais cara deste arquivo."""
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
    """Rodar duas vezes não pode duplicar o wrapper — nem no `sh -c`, nem no"""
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
    """O `localconfig.vdf` guarda a biblioteca inteira do usuário."""
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_text(encoding="utf-8")

    sw.reparar_ou_adiar(vdfs=[vdf], registro=_registro(tmp_path, [FICTICIO03]))

    backups = list(tmp_path.glob("localconfig.vdf.bak.hefesto-launch-*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == antes


def test_com_jogo_aberto_adia_antes_de_olhar_a_steam(tmp_path: Path, monkeypatch):
    """A ordem dos portões não é negociável: fechar a Steam com um jogo aberto"""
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
    """A Steam regrava o vdf ao sair: editar por baixo é edição perdida."""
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
    """Não há marcador de pendência: o censo é uma leitura de arquivo, então o"""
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
    """'Não quero o wrapper neste jogo' tem de ser respeitado — e o produto
    não pode brigar com a dona da máquina.

    Intenção nunca é INFERIDA da ausência (a Steam apaga sozinha, e é o caso
    comum): quem fala é o `jogos_sem_wrapper.txt`.
    """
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
    """O passo sem flag do install roda `--apply` em TODOS os jogos."""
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
    """É assim que a regressão de amanhã fica detectável: sem a passada de"""
    registro = tmp_path / "wrapper-visto.json"
    vdf = _escrever(tmp_path, {"111": slo.WRAPPER_LAUNCH})

    sw.censo_do_wrapper(vdfs=[vdf], registro=registro)

    assert "111" in sw.ler_registro(registro)
    _escrever(tmp_path, {"111": "VKD3D_CONFIG=no_upload_hvv %command%"})
    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=registro)
    assert [j.motivo for j in censo.faltantes] == [sw.MOTIVO_REGRESSAO]


def test_registro_corrompido_nao_inventa_regressao(tmp_path: Path, steam_fechada):
    """Sem memória, toda ausência é 'novo'. O produto ainda repara; só não"""
    registro = tmp_path / "wrapper-visto.json"
    registro.write_text("{ não é json", encoding="utf-8")
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=registro)

    assert [j.motivo for j in censo.faltantes] == [sw.MOTIVO_NOVO]


def test_roda_avulso_com_o_python3_do_sistema(tmp_path: Path):
    """O install e o doctor rodam este módulo como SCRIPT, sem o `.venv`."""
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


def test_read_apps_enxerga_o_app_sem_a_linha(tmp_path: Path):
    """A `read_launch_options_by_appid` só devolve quem TEM a linha — logo não"""
    texto = _vdf({"111": slo.WRAPPER_LAUNCH, "222": None})

    assert slo.read_apps_by_appid(texto) == {"111": slo.WRAPPER_LAUNCH, "222": None}
    assert slo.read_launch_options_by_appid(texto) == {"111": slo.WRAPPER_LAUNCH}
