from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.mods import instalador, porta
from hefesto_dualsense4unix.mods.instalador import Lugares, instalar
from hefesto_dualsense4unix.mods.manifesto import ler_manifesto, pedidos_do_sim
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import MatchCriteria, Profile
from hefesto_dualsense4unix.testing import FakeController
from tests.unit.apoio_as_modificacoes_rodam_fora_do_daemon import curto  # noqa: F401

LEITOR = """\
import os, pathlib
print((pathlib.Path(os.environ["HOME"]) / "jogos.json").read_text())
"""
PCSX2 = "pcsx2-qt"
ROMS = [
    {"chave": "SLUS-20946", "nome": "Okami", "titulo_do_jogo": "Okami", "janela": PCSX2},
    {"chave": "SLUS-21050", "nome": "Shadow of the Colossus",
     "titulo_do_jogo": "Shadow of the Colossus", "janela": PCSX2},
    {"chave": "SCUS-97328", "nome": "Gran Turismo 4", "titulo_do_jogo": "Gran Turismo 4",
     "janela": PCSX2},
    {"chave": "SEM-TITULO", "nome": "Demo sem título", "janela": PCSX2},
]
NAVEGADOR = {"wm_class": "firefox", "wm_name": "PPSA21567 — busca", "exe_basename": "firefox"}


def _casa(curto: Path, monkeypatch: pytest.MonkeyPatch, mod_id: str,
          bloco: dict[str, Any], jogos: list[dict[str, Any]]) -> Path:
    lar = curto / "casa"
    lar.mkdir()
    for nome, valor in (("HOME", lar), ("XDG_CONFIG_HOME", lar / ".config"),
                        ("XDG_DATA_HOME", lar / ".local/share"),
                        ("XDG_STATE_HOME", lar / ".local/state"),
                        ("XDG_CACHE_HOME", lar / ".cache"), ("XDG_RUNTIME_DIR", curto / "run")):
        monkeypatch.setenv(nome, str(valor))
    (curto / "run").mkdir(mode=0o700)
    (lar / ".local/share/applications").mkdir(parents=True)
    bin_ = curto / "bin"
    bin_.mkdir()
    for comando in bloco["comandos"]:
        (bin_ / comando).write_text("#!/bin/sh\nexit 0\n")
        (bin_ / comando).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    real = censo.ler_por_processo
    monkeypatch.setattr(censo, "ler_por_processo",
                        lambda leitor, **k: real(leitor, **{**k, "bwrap": False}))
    (lar / "jogos.json").write_text(json.dumps(jogos), encoding="utf-8")
    fonte = curto / f"fonte-{mod_id}"
    fonte.mkdir()
    (fonte / "leitor.py").write_text(LEITOR, encoding="utf-8")
    (fonte / "hefesto-mod.json").write_text(json.dumps({
        "id": mod_id, "nome": bloco["rotulo"], "versao": "0.1.0", "api": ">=1,<3",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],  # (noqa-acento)
        "lancador": {**bloco, "leitor": {"executar": ["python3", "leitor.py"]}}}),
        encoding="utf-8")
    instalar(str(fonte), lugares=None)
    lg = Lugares.do_xdg()
    instalador.ligar(mod_id, permissoes_vistas=pedidos_do_sim(ler_manifesto(lg.codigo / mod_id)),
                     lugares=lg)
    return lar


@pytest.fixture
def pcsx2(curto: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return _casa(curto, monkeypatch, "pcsx2", {"rotulo": "PCSX2", "comandos": [PCSX2]}, ROMS)


def _semear() -> tuple[loader.ResultadoDaSemeadura, Path]:
    pasta = loader.profiles_dir(ensure=True)
    return loader.semear_perfis_dos_jogos(pasta, jogos=jogos_locais.jogos_com_janela()), pasta


def _perfis(pasta: Path) -> dict[str, dict[str, Any]]:
    return {p.name: json.loads(p.read_text()) for p in sorted(pasta.glob("*.json"))}


def _manager() -> ProfileManager:
    controle = FakeController()
    controle.connect()
    return ProfileManager(controller=controle, store=StateStore())


def _janela(titulo: str, classe: str = PCSX2) -> dict[str, Any]:
    return {"wm_class": classe, "wm_name": f"{titulo} | PCSX2 2.2", "exe_basename": classe}


def test_tres_roms_da_mesma_janela_ganham_tres_perfis(pcsx2: Path) -> None:
    resultado, pasta = _semear()
    criados = _perfis(pasta)
    assert sorted(resultado.criados) == [
        "gran_turismo_4.json", "okami.json", "shadow_of_the_colossus.json"], resultado.linhas
    for arquivo, titulo in (("okami.json", "Okami"), ("gran_turismo_4.json", "Gran Turismo 4")):
        regra = criados[arquivo]["match"]
        assert regra["window_class"] == [PCSX2], regra
        assert regra["window_title_regex"] == loader.titulo_que_casa(titulo)
        assert criados[arquivo]["name"] == titulo
    marca = loader.perfis_de_jogo_semeados(pasta)
    assert marca["jogo:pcsx2:SLUS-20946"] == "okami.json"
    assert not any(k.startswith("janela:") for k in marca), "a classe não é a identidade"
    assert loader.semear_perfis_dos_jogos(pasta, jogos=jogos_locais.jogos_com_janela()).criados \
        == (), "a segunda varredura não semeia de novo"


def test_a_janela_com_o_titulo_escolhe_o_perfil_do_jogo_e_o_resto_cai_no_todos(
        pcsx2: Path) -> None:
    _semear()
    loader.save_profile(Profile(name="PCSX2 — todos os jogos",
                                match=MatchCriteria(window_class=[PCSX2]), priority=10))
    escolher = _manager().select_for_window
    assert escolher(_janela("Okami")).name == "Okami"  # type: ignore[union-attr]
    assert escolher(_janela("Gran Turismo 4")).name == "Gran Turismo 4"  # type: ignore[union-attr]
    assert escolher(_janela("Demo sem título")).name == (  # type: ignore[union-attr]
        "PCSX2 — todos os jogos")


def test_o_criado_sozinho_vence_a_prioridade_e_o_titulo_mais_longo_vence(
        curto: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _casa(curto, monkeypatch, "zelda", {"rotulo": "Emu", "comandos": ["emu-zelda"]}, [
        {"chave": "Z1", "nome": "Zelda", "titulo_do_jogo": "Zelda"},
        {"chave": "Z2", "nome": "Zelda II", "titulo_do_jogo": "Zelda II"}])
    _semear()
    loader.save_profile(Profile(name="Meu Zelda II", priority=95, match=MatchCriteria(
        window_class=["emu-zelda"], window_title_regex=loader.titulo_que_casa("Zelda II"))))
    escolher = _manager().select_for_window
    janela = _janela("Zelda II", "emu-zelda")
    assert escolher(janela).name == "Zelda II"  # type: ignore[union-attr]
    assert escolher(_janela("Zelda", "emu-zelda")).name == "Zelda"  # type: ignore[union-attr]


def test_o_kyty_ganha_o_perfil_com_a_classe_e_o_navegador_nao_casa(
        curto: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _casa(curto, monkeypatch, "kytyps5", {
        "rotulo": "KytyPS5", "comandos": ["kyty_emulator"], "janelas": ["kyty_emulator"],
        "titulo_do_jogo": r"\bPPSA\d{5}\b"},
        [{"chave": "PPSA21567", "nome": "Astro Bot", "titulo_do_jogo": "PPSA21567"}])
    resultado, pasta = _semear()
    assert resultado.criados == ("astro_bot.json",)
    regra = MatchCriteria.model_validate(_perfis(pasta)["astro_bot.json"]["match"])
    assert "kyty_emulator" in regra.window_class
    assert regra.matches(_janela("PPSA21567", "kyty_emulator"))
    assert not regra.matches(NAVEGADOR)


def _a07_com_a_porta(monkeypatch: pytest.MonkeyPatch, jogos: list[dict[str, Any]]) -> Any:
    from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    item = desenho.SemCenso("dolphin", "Dolphin", ("org.DolphinEmu.dolphin-emu",),
                            ("dolphin-emu",), janelas=("dolphin-emu",), pela_porta=True)
    entregues = porta.jogos_do_lancador({"jogos": jogos}, frozenset({"dolphin-emu"}))
    monkeypatch.setattr(a07, "_declarados", lambda: (item,))
    monkeypatch.setattr(a07, "_jogos_pela_porta", lambda _d: {"dolphin": entregues})
    monkeypatch.setattr(a07.lista_de_exclusao, "ler", lambda: ())
    return a07


JOGO_DO_DOLPHIN = {"chave": "GALE01", "nome": "Melee", "abrir": ["dolphin-emu", "-e", "x.iso"],
                   "titulo_do_jogo": "Super Smash Bros. Melee"}


def test_a_07_lista_o_jogo_e_a_linha_todos_os_jogos_com_as_janelas(
        monkeypatch: pytest.MonkeyPatch) -> None:
    a07 = _a07_com_a_porta(monkeypatch, [JOGO_DO_DOLPHIN])
    jogos, janelas, emulador = a07._jogos_para_escolher("dolphin", "Dolphin", None)
    assert emulador
    assert [(j.chave, j.nome) for j in jogos] == [
        ("emulador:dolphin", "Dolphin — todos os jogos"), ("GALE01", "Melee")]
    todos = next(j for j in jogos if j.chave == "emulador:dolphin")
    assert todos.marcado, "sem o jogo da escada, nasce marcado o «todos os jogos»"
    assert set(janelas["emulador:dolphin"]) == {
        "org.DolphinEmu.dolphin-emu", "dolphin-emu"}
    assert janelas["GALE01"] == janelas["emulador:dolphin"]


def test_o_criar_da_07_grava_a_classe_junto_do_titulo(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a10_perfis

    a07 = _a07_com_a_porta(monkeypatch, [JOGO_DO_DOLPHIN])
    jogos, a07._ESCOLHA.janelas, _ = a07._jogos_para_escolher("dolphin", "Dolphin", None)
    regras: list[MatchCriteria] = []
    monkeypatch.setattr(a10_perfis, "_nascer",
                        lambda _c, _p, regra, nome: regras.append(regra) or nome)
    a07._criar_o_perfil_de(None, None, next(j for j in jogos if j.chave == "GALE01"))
    (regra,) = regras
    assert regra.matches(_janela("Super Smash Bros. Melee", "dolphin-emu"))
    assert not regra.matches({**NAVEGADOR, "wm_name": "Super Smash Bros. Melee — wiki"})
    assert regra == loader.regra_do_jogo(jogos_locais.JogoLocal(
        appid="", nome="Melee", fonte="dolphin", titulo="Super Smash Bros. Melee",
        janelas=a07._ESCOLHA.janelas["GALE01"]))


def test_o_perfil_do_jogo_do_emulador_nao_faz_o_todos_parecer_criado(
        monkeypatch: pytest.MonkeyPatch) -> None:
    a07 = _a07_com_a_porta(monkeypatch, [JOGO_DO_DOLPHIN])
    jogos, janelas, _ = a07._jogos_para_escolher("dolphin", "Dolphin", None)
    a07._ESCOLHA.jogos, a07._ESCOLHA.janelas = tuple(jogos), janelas
    do_jogo = Profile(name="Melee", match=MatchCriteria(
        window_class=list(janelas["GALE01"]), window_title_regex=a07._ESCOLHA.titulos["GALE01"]))
    monkeypatch.setattr(loader, "load_all_profiles", lambda: [do_jogo])
    linhas: list[Any] = []
    monkeypatch.setattr(a07.exp, "escolha_miolo_html", lambda _nome, ls: linhas.extend(ls) or "")
    a07._montar_a_escolha_nova("Dolphin")
    assert {(linha.chave, linha.tem) for linha in linhas} == {
        ("emulador:dolphin", False), ("GALE01", True)}

def test_a_porta_aceita_o_titulo_pela_regua_do_leitor() -> None:
    jogos = porta.jogos_do_lancador({"jogos": [
        JOGO_DO_DOLPHIN, {**JOGO_DO_DOLPHIN, "chave": "x", "titulo_do_jogo": "a\nb"},
        {**JOGO_DO_DOLPHIN, "chave": "y", "titulo_do_jogo": "z" * 65}]},
        frozenset({"dolphin-emu"}))
    assert [j.get("titulo_do_jogo", "") for j in jogos] == ["Super Smash Bros. Melee", "", ""]


class _Diario:

    def __init__(self) -> None:
        self.vistos: list[tuple[str, dict[str, Any]]] = []

    def _anotar(self, evento: str, *soltos: object, **campos: Any) -> None:
        if soltos:
            raise TypeError("not all arguments converted during string formatting")
        self.vistos.append((evento, campos))

    info = warning = debug = _anotar


def test_o_relato_da_semeadura_e_as_recusas_chegam_ao_diario(
        pcsx2: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pasta = loader.profiles_dir(ensure=True)
    (pasta / "okami.json").write_text(json.dumps({
        "name": "Okami", "match": {"type": "criteria", "window_class": ["firefox"]}}))
    diario = _Diario()
    monkeypatch.setattr(loader, "logger", diario)
    loader.semear_perfis_dos_jogos(pasta, jogos=jogos_locais.jogos_com_janela())
    eventos = [evento for evento, _ in diario.vistos]
    assert "perfis_de_jogo_semeados" in eventos, eventos
    recusas = [c for e, c in diario.vistos if e == "perfil_de_jogo_recusado"]
    assert [(c["jogo"], c["motivo"]) for c in recusas] == [("Okami", "nome_ocupado")]


def test_o_perfil_apagado_nao_volta_quando_a_identidade_muda(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    jogo = jogos_locais.JogoLocal(appid="", nome="Meu Jogo", fonte="emu", lancador="Emu",
                                  chave="meujogo-bin", jogo="jogo:emu:meu-jogo")
    lidas = loader._FontesLidas(frozenset({jogo.jogo}), steam_lida=True, janelas_lidas=True)
    monkeypatch.setattr(loader, "_ler_as_fontes_dos_jogos", lambda _lar: ([jogo], lidas))
    monkeypatch.setattr(loader, "lancadores_sem_perfil_por_jogo", frozenset)
    marca = tmp_path / loader.MARCA_DE_SEMEADURA_DE_JOGOS
    marca.write_text("janela:meujogo-bin\tmeu_jogo.json\n", encoding="utf-8")
    for _volta in range(2):
        assert loader.semear_perfis_dos_jogos(tmp_path).criados == ()
    assert not (tmp_path / "meu_jogo.json").exists()
    assert loader.perfis_de_jogo_semeados(tmp_path) == {"jogo:emu:meu-jogo": "meu_jogo.json"}
