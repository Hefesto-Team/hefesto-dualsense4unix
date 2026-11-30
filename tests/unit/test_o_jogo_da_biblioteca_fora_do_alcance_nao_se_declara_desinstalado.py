"""O-JOGO-DA-BIBLIOTECA-FORA-DO-ALCANCE-NAO-SE-DECLARA-DESINSTALADO-01 (30/11/2026).

O perfil de um jogo da Steam só sai («desinstalado») com a biblioteca inteira lida e o appid
fora da biblioteca. A `steamapps` de disco desmontado é leitura incompleta: nenhum perfil sai, e o
serviço não apaga a escolha nem o último jogo. Prova da D-0211-A-MARCA-ESQUECE-SO-COM-A-FONTE-LIDA.

AS MORDIDAS: devolva a perna Steam do `jogo_fora_do_disco` ao `appid in foto.nomes` (sem o
`instalados is None`), e os testes do disco desmontado reprovam; tire o `appid in instalados`,
e o do manifesto ilegível reprova.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.profiles import jogo_desinstalado
from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher
from hefesto_dualsense4unix.profiles.schema import MatchCriteria, Profile

APPID_DO_DISCO = "9100003"


@pytest.fixture(autouse=True)
def _lar(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    for var, rel in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_STATE_HOME", ".local/state")):
        monkeypatch.setenv(var, str(tmp_path / rel))
    for nome in ("_NOMES_DOS_JOGOS", "_FORA_DO_DISCO"):
        monkeypatch.setattr(jogo_desinstalado, nome, None)
    monkeypatch.setattr(jogos_locais, "_NOMES_DAS_JANELAS", None, raising=False)


def _principal() -> Path:
    from hefesto_dualsense4unix.integrations.proton_pin import default_steam_root

    pasta = default_steam_root() / "steamapps"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _manifesto(steamapps: Path, appid: str, nome: str) -> None:
    steamapps.mkdir(parents=True, exist_ok=True)
    (steamapps / f"appmanifest_{appid}.acf").write_text(
        f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{nome}"\n}}\n', encoding="utf-8")


def _com_o_segundo_disco(disco: Path) -> None:
    """A biblioteca principal com um jogo, e o `libraryfolders.vdf` listando o segundo disco."""
    principal = _principal()
    _manifesto(principal, "9100001", "Jogo do Sistema")
    (principal / "libraryfolders.vdf").write_text(
        f'"libraryfolders"\n{{\n\t"1"\n\t{{\n\t\t"path"\t\t"{disco}"\n\t}}\n}}\n',
        encoding="utf-8")


def _perfil(appid: str = APPID_DO_DISCO) -> Profile:
    return Profile(name="Jogo do disco", priority=70,
                   match=MatchCriteria(window_class=[f"steam_app_{appid}"]))


def test_a_biblioteca_de_disco_desmontado_nao_declara_o_perfil_desinstalado(
        tmp_path: Path) -> None:
    """Prova da D-0211-A-MARCA-ESQUECE-SO-COM-A-FONTE-LIDA: fora do alcance, ninguém sai."""
    _com_o_segundo_disco(tmp_path / "disco2")
    foto = jogo_desinstalado.foto_do_catalogo()
    assert foto.nomes, "a biblioteca do sistema tem de estar lida para o teste valer"

    assert jogo_desinstalado.fora_do_disco([_perfil()], foto) == []


def test_com_o_disco_montado_e_sem_o_manifesto_o_perfil_sai(tmp_path: Path) -> None:
    disco = tmp_path / "disco2"
    _com_o_segundo_disco(disco)
    (disco / "steamapps").mkdir(parents=True)
    perfil = _perfil()

    foto = jogo_desinstalado.foto_do_catalogo()
    assert jogo_desinstalado.fora_do_disco([perfil], foto) == [perfil]


def test_com_o_disco_montado_e_o_manifesto_la_o_perfil_fica(tmp_path: Path) -> None:
    disco = tmp_path / "disco2"
    _com_o_segundo_disco(disco)
    _manifesto(disco / "steamapps", APPID_DO_DISCO, "Jogo do Disco")

    foto = jogo_desinstalado.foto_do_catalogo()
    assert jogo_desinstalado.fora_do_disco([_perfil()], foto) == []


def test_o_manifesto_que_nao_se_le_ainda_conta_como_instalado(tmp_path: Path) -> None:
    """O manifesto ilegível some do catálogo, mas o nome do arquivo o mantém instalado."""
    disco = tmp_path / "disco2"
    _com_o_segundo_disco(disco)
    (disco / "steamapps").mkdir(parents=True)
    (disco / "steamapps" / f"appmanifest_{APPID_DO_DISCO}.acf").write_bytes(b"")

    foto = jogo_desinstalado.foto_do_catalogo()
    assert APPID_DO_DISCO not in foto.nomes
    assert jogo_desinstalado.fora_do_disco([_perfil()], foto) == []


def test_a_leitura_da_steam_diz_none_com_biblioteca_fora_do_disco(
        tmp_path: Path) -> None:
    _com_o_segundo_disco(tmp_path / "nao-existe" / "fundo")
    assert jogo_desinstalado.appids_da_steam_lidos() is None


def _servico(ativo: str) -> AutoSwitcher:
    store = StateStore()
    store.set_active_profile(ativo)
    return AutoSwitcher(manager=object(), window_reader=lambda: {"wm_class": ""},  # type: ignore[arg-type]
                        store=store)


def test_o_servico_com_a_biblioteca_fora_do_alcance_nao_troca_nem_esquece(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """O disco monta segundos depois do restore: o perfil, a escolha e o último jogo ficam."""
    from hefesto_dualsense4unix.utils import session

    chamadas: list[str] = []
    monkeypatch.setattr(session, "esquecer_a_escolha", lambda nome: chamadas.append(nome))
    monkeypatch.setattr(session, "esquecer_o_ultimo_jogo", lambda nome: chamadas.append(nome))
    disco = tmp_path / "disco2"
    _com_o_segundo_disco(disco)
    perfil = _perfil()
    sw = _servico(perfil.name)

    assert sw._o_desinstalado_que_sai([perfil], "") is None
    assert chamadas == []


def test_o_disco_que_monta_sem_o_jogo_faz_o_servico_decidir_na_assinatura_nova(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A assinatura muda quando a pasta volta, e o veredito se refaz sem gesto de ninguém."""
    from hefesto_dualsense4unix.utils import session

    chamadas: list[str] = []
    monkeypatch.setattr(session, "esquecer_a_escolha", lambda nome: chamadas.append(nome))
    monkeypatch.setattr(session, "esquecer_o_ultimo_jogo", lambda nome: chamadas.append(nome))
    disco = tmp_path / "disco2"
    _com_o_segundo_disco(disco)
    perfil = _perfil()
    sw = _servico(perfil.name)
    assert sw._o_desinstalado_que_sai([perfil], "") is None

    (disco / "steamapps").mkdir(parents=True)
    sai = sw._o_desinstalado_que_sai([perfil], "")
    assert sai is not None and sai.perfil == perfil.name
    assert sorted(chamadas) == [perfil.name, perfil.name]
