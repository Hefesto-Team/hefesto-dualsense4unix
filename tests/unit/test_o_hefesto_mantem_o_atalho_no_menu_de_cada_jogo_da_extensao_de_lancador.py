from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import atalhos_dos_lancadores as atalhos
from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import instalar
from hefesto_dualsense4unix.mods.manifesto import (
    ALCANCE_DOS_ATALHOS,
    alcances_do_sim,
    ler_manifesto,
    o_que_a_permissao_deixa,
    pedidos_do_sim,
)
from tests.unit.apoio_as_modificacoes_rodam_fora_do_daemon import curto  # noqa: F401

LEITOR = """\
import json, os, pathlib, sys
lar = pathlib.Path(os.environ["HOME"])
if (lar / "quebra").exists():
    sys.exit(3)
print((lar / "jogos.json").read_text())
"""


@pytest.fixture
def casa(curto: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = curto / "casa"
    lar.mkdir()
    for nome, valor in (("HOME", lar), ("XDG_CONFIG_HOME", lar / ".config"),
                        ("XDG_DATA_HOME", lar / ".local/share"),
                        ("XDG_STATE_HOME", lar / ".local/state"),
                        ("XDG_CACHE_HOME", lar / ".cache"), ("XDG_RUNTIME_DIR", curto / "run")):
        monkeypatch.setenv(nome, str(valor))
    (curto / "run").mkdir(mode=0o700)
    bin_ = curto / "bin"
    bin_.mkdir()
    comando = bin_ / "emu"
    comando.write_text("#!/bin/sh\nexit 0\n")
    comando.chmod(0o755)
    outro = bin_ / "emu2"
    outro.write_text("#!/bin/sh\nexit 0\n")
    outro.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    menu = lar / ".local/share/applications"
    menu.mkdir(parents=True)
    (menu / "emu.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Emu\nExec={comando} %U\nIcon=emu-icone\n"
        "Categories=Game;\nNoDisplay=true\n", encoding="utf-8")
    (menu / "emu2.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Emu 2\nExec={outro} %U\nCategories=Game;\n",
        encoding="utf-8")
    real = censo.ler_por_processo

    def _sem_caixa(leitor: Any, **k: Any) -> Any:
        return real(leitor, **{**k, "bwrap": False})

    monkeypatch.setattr(censo, "ler_por_processo", _sem_caixa)
    (lar / "jogos.json").write_text("[]", encoding="utf-8")
    return lar


def _jogo(chave: str, nome: str = "", **resto: Any) -> dict[str, Any]:
    return {"chave": chave, "nome": nome or chave.title(), "abrir": ["emu", chave],
            "janela": f"emu.{chave}", **resto}


def _biblioteca(casa: Path, *jogos: dict[str, Any]) -> None:
    (casa / "jogos.json").write_text(json.dumps(list(jogos)), encoding="utf-8")


def _extensao(casa: Path, *, com_o_campo: bool = True) -> None:
    fonte = casa.parent / "fonte-emu"
    fonte.mkdir()
    (fonte / "leitor.py").write_text(LEITOR, encoding="utf-8")
    bloco: dict[str, Any] = {"rotulo": "Emu", "atalhos": ["emu"], "comandos": ["emu"],
                             "leitor": {"executar": ["python3", "leitor.py"]}}
    if com_o_campo:
        bloco["atalhos_dos_jogos"] = True
    (fonte / "hefesto-mod.json").write_text(json.dumps({
        "id": "emu", "nome": "Emu", "versao": "0.1.0", "api": ">=1,<3",
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],
        "lancador": bloco}), encoding="utf-8")
    instalar(str(fonte), lugares=None)


def _ligar() -> None:
    lg = instalador.Lugares.do_xdg()
    manifesto = ler_manifesto(lg.codigo / "emu")
    instalador.ligar("emu", permissoes_vistas=pedidos_do_sim(manifesto), lugares=lg)


def _reler() -> None:
    censo.leitura_das_chaves_de_janela()


def _atalho(casa: Path, chave: str) -> Path:
    return casa / ".local/share/applications" / atalhos.nome_do_arquivo("emu", chave)


def _campos(arquivo: Path) -> dict[str, str]:
    campos: dict[str, str] = {}
    for linha in arquivo.read_text(encoding="utf-8").split("\n"):
        chave, igual, valor = linha.partition("=")
        if igual:
            campos.setdefault(chave, valor)
    return campos


def _os_dele(casa: Path) -> list[str]:
    pasta = casa / ".local/share/applications"
    return sorted(p.name for p in pasta.glob("hefesto-emu-*.desktop"))


def test_o_jogo_que_entra_ganha_o_atalho_na_releitura_sem_ligar(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    assert _os_dele(casa) == []
    _biblioteca(casa, _jogo("zelda", "Zelda"))

    _reler()

    campos = _campos(_atalho(casa, "zelda"))
    assert campos["Name"] == "Zelda"
    assert campos["Exec"] == f"{casa.parent / 'bin' / 'emu'} zelda"
    assert campos["Categories"] == "Game;"
    assert campos["StartupWMClass"] == "emu.zelda"
    assert campos["Icon"] == "emu-icone"
    assert campos["Type"] == "Application"


def test_o_jogo_que_ja_esta_na_lista_ganha_o_atalho_no_ligar(casa: Path) -> None:
    _extensao(casa)
    _biblioteca(casa, _jogo("zelda"))
    _ligar()
    assert _os_dele(casa) == [atalhos.nome_do_arquivo("emu", "zelda")]


def test_o_jogo_que_sai_da_lista_ou_se_desinstala_perde_o_atalho(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("a"), _jogo("b"), _jogo("c"))
    _reler()
    assert len(_os_dele(casa)) == 3
    _biblioteca(casa, _jogo("a"), _jogo("c", instalado=False))
    _reler()
    assert _os_dele(casa) == [atalhos.nome_do_arquivo("emu", "a")]


def test_o_nome_novo_do_jogo_reescreve_o_atalho_que_e_dele(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("a", "Antigo"))
    _reler()
    _biblioteca(casa, _jogo("a", "Novo"))
    _reler()
    assert _campos(_atalho(casa, "a"))["Name"] == "Novo"


def test_o_atalho_editado_fica_e_deixa_de_ser_dele(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("a", "Antigo"))
    _reler()
    alvo = _atalho(casa, "a")
    editado = alvo.read_text(encoding="utf-8") + "# meu\n"
    alvo.write_text(editado, encoding="utf-8")

    _biblioteca(casa, _jogo("a", "Novo nome"))
    _reler()
    assert alvo.read_text(encoding="utf-8") == editado

    _biblioteca(casa)
    _reler()
    assert alvo.read_text(encoding="utf-8") == editado


def test_o_atalho_apagado_nao_volta_enquanto_o_jogo_esta_na_lista(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("a"))
    _reler()
    _atalho(casa, "a").unlink()
    _reler()
    _reler()
    assert _os_dele(casa) == []
    _biblioteca(casa)
    _reler()
    _biblioteca(casa, _jogo("a"))
    _reler()
    assert _os_dele(casa) == [atalhos.nome_do_arquivo("emu", "a")]


def test_o_arquivo_alheio_de_mesmo_nome_nunca_e_tocado(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    alvo = _atalho(casa, "a")
    alvo.write_text("[Desktop Entry]\nName=Meu\n", encoding="utf-8")
    _biblioteca(casa, _jogo("a"))
    _reler()
    assert alvo.read_text(encoding="utf-8") == "[Desktop Entry]\nName=Meu\n"
    _biblioteca(casa)
    _reler()
    assert alvo.read_text(encoding="utf-8") == "[Desktop Entry]\nName=Meu\n"


def test_o_link_de_mesmo_nome_nao_e_seguido(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    alheio = casa / "alheio.txt"
    alheio.write_text("meu", encoding="utf-8")
    _atalho(casa, "a").symlink_to(alheio)
    _biblioteca(casa, _jogo("a"))
    _reler()
    assert alheio.read_text(encoding="utf-8") == "meu"
    assert _atalho(casa, "a").is_symlink()


def test_a_leitura_torta_nao_apaga_nada(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("a"), _jogo("b"))
    _reler()
    (casa / "quebra").write_text("", encoding="utf-8")
    _reler()
    assert len(_os_dele(casa)) == 2


def test_a_linha_que_nao_serviu_nao_tira_o_atalho_do_jogo_que_faltou(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("a"), _jogo("b"))
    _reler()
    _biblioteca(casa, _jogo("a"), {"chave": "b ruim", "nome": "B"})
    _reler()
    assert len(_os_dele(casa)) == 2


def test_desligar_e_remover_levam_so_os_atalhos_que_sao_dele(casa: Path) -> None:
    _extensao(casa)
    _biblioteca(casa, _jogo("a"), _jogo("b"))
    _ligar()
    assert len(_os_dele(casa)) == 2
    editado = _atalho(casa, "b")
    editado.write_text("[Desktop Entry]\nName=Editado\n", encoding="utf-8")

    instalador.desligar("emu")
    assert _os_dele(casa) == [editado.name]

    _ligar()
    editado.unlink()
    assert _os_dele(casa) == [atalhos.nome_do_arquivo("emu", "a")]
    instalador.remover("emu")
    assert _os_dele(casa) == []


def test_o_remover_leva_os_atalhos_da_extensao_ja_desligada(casa: Path) -> None:
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar()
    lg = instalador.Lugares.do_xdg()

    def _desliga(registro: dict[str, Any]) -> None:
        registro["emu"].ligada = False

    instalador.mudar_o_registro(lg, _desliga)
    assert len(_os_dele(casa)) == 1
    instalador.remover("emu")
    assert _os_dele(casa) == []


def test_a_extensao_sem_o_campo_nao_escreve_nada(casa: Path) -> None:
    _extensao(casa, com_o_campo=False)
    _biblioteca(casa, _jogo("a"))
    _ligar()
    _reler()
    assert _os_dele(casa) == []
    assert not instalador.Lugares.do_xdg().registro.with_name(atalhos.NOME_DO_REGISTRO).exists()


def test_o_jogo_cujo_comando_nao_e_da_extensao_nao_ganha_atalho(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("a", abrir=["outro", "a"]), _jogo("b", abrir=["emu", "b", "--x"]),
                _jogo("c", abrir=["emu", "a b"]), _jogo("d"),
                _jogo("e", abrir=["emu2", "e"]))
    _reler()
    assert _os_dele(casa) == [atalhos.nome_do_arquivo("emu", "d")]


def test_o_nome_com_separador_de_linha_escondido_fica_numa_linha_so(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("a", "Jogo\u2028Categories=Game;Emulator;\nExec=/bin/sh\x01\x1b[0m"))
    _reler()
    texto = _atalho(casa, "a").read_text(encoding="utf-8")
    linhas = texto.split("\n")
    assert [x for x in linhas if x.startswith("Categories=")] == ["Categories=Game;"]
    assert [x for x in linhas if x.startswith("Exec=")] == [
        f"Exec={casa.parent / 'bin' / 'emu'} a"]
    assert _campos(_atalho(casa, "a"))["Name"].startswith("Jogo Categories=Game;Emulator;")
    assert all(c.isprintable() or c == "\n" for c in texto)


@pytest.mark.parametrize("estado", [censo.NUNCA_ABERTO, censo.ILEGIVEL, censo.SEM_BIBLIOTECA])
def test_a_biblioteca_que_nao_foi_lida_nao_mexe_em_nada_nem_sem_erro_dito(
        casa: Path, estado: str) -> None:
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar()
    bloco = censo.lancadores_das_extensoes()[0].bloco
    atalhos.manter(bloco, censo.BibliotecaDoLancador("Emu", estado, None, [], []))
    assert len(_os_dele(casa)) == 1


def test_o_remover_leva_os_atalhos_de_quem_ja_saiu_do_registro(casa: Path) -> None:
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar()
    lg = instalador.Lugares.do_xdg()
    instalador._tirar_do_registro(lg, "emu")
    assert len(_os_dele(casa)) == 1
    instalador.remover("emu")
    assert _os_dele(casa) == []


def _desfazer_o_exec(valor: str) -> list[str]:
    texto = valor.replace("\\\\", "\0")
    termos: list[str] = []
    atual, dentro, tem = "", False, False
    i = 0
    while i < len(texto):
        c = texto[i]
        if dentro and c == "\0":
            i += 1
            atual += texto[i] if i < len(texto) else ""
        elif c == '"':
            dentro, tem = not dentro, True
        elif c == " " and not dentro:
            if tem:
                termos.append(atual)
            atual, tem = "", False
        else:
            atual, tem = atual + c, True
        i += 1
    if tem:
        termos.append(atual)
    return [t.replace("\0", "\\").replace("%%", "%") for t in termos]


@pytest.mark.parametrize("termo", ["/usr/bin/emu", "/opt/o jogo/emu", "/opt/(x)/emu", 'a"b',
                                   "a$b", "a`b", "50%", "a\\b"])
def test_o_exec_cerca_e_escapa_cada_termo(termo: str) -> None:
    linha = " ".join([atalhos._termo_do_exec(termo), atalhos._termo_do_exec("id")])
    assert _desfazer_o_exec(linha) == [termo, "id"]


def test_o_campo_so_vale_booleano_com_leitor_e_comandos() -> None:
    base: dict[str, Any] = {"rotulo": "Emu", "comandos": ["emu"],
                            "leitor": {"executar": ["python3", "leitor.py"]}}
    pasta = Path("/x")
    assert censo.lancador_da_modificacao(
        "emu", {**base, "atalhos_dos_jogos": True}, pasta).atalhos_dos_jogos
    assert not censo.lancador_da_modificacao("emu", base, pasta).atalhos_dos_jogos
    for ruim in ("sim", 1, None, [True]):
        with pytest.raises(ValueError, match="atalhos_dos_jogos"):
            censo.lancador_da_modificacao("emu", {**base, "atalhos_dos_jogos": ruim}, pasta)
    sem_leitor = {k: v for k, v in base.items() if k != "leitor"}
    with pytest.raises(ValueError, match="atalhos_dos_jogos"):
        censo.lancador_da_modificacao("emu", {**sem_leitor, "atalhos_dos_jogos": True}, pasta)
    sem_comandos = {"rotulo": "Emu", "atalhos": ["emu"], "leitor": base["leitor"]}
    with pytest.raises(ValueError, match="atalhos_dos_jogos"):
        censo.lancador_da_modificacao("emu", {**sem_comandos, "atalhos_dos_jogos": True}, pasta)


def test_o_campo_entra_no_sim_como_linha_de_alcance(casa: Path) -> None:
    _extensao(casa)
    lg = instalador.Lugares.do_xdg()
    com = ler_manifesto(lg.codigo / "emu")
    assert ALCANCE_DOS_ATALHOS in alcances_do_sim(com)
    assert ALCANCE_DOS_ATALHOS in pedidos_do_sim(com)
    assert "menu de aplicativos" in o_que_a_permissao_deixa(ALCANCE_DOS_ATALHOS)
    bruto = json.loads((lg.codigo / "emu/hefesto-mod.json").read_text(encoding="utf-8"))
    del bruto["lancador"]["atalhos_dos_jogos"]
    (lg.codigo / "emu/hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    assert ALCANCE_DOS_ATALHOS not in alcances_do_sim(ler_manifesto(lg.codigo / "emu"))


def test_a_linha_do_leitor_traz_o_abrir_opcional() -> None:
    bom = censo._jogo_do_leitor(_jogo("a"), "")
    assert bom is not None and bom.abrir == ("emu", "a")
    for ruim in ("emu a", [], [1], ["emu", ""], ["emu\n"], ["x"] * 65):
        jogo = censo._jogo_do_leitor({"chave": "a", "nome": "A", "abrir": ruim}, "")
        assert jogo is not None and jogo.abrir == ()
    assert censo._jogo_do_leitor({"chave": "a", "nome": "A"}, "").abrir == ()  # type: ignore[union-attr]


def test_o_atalho_que_o_hefesto_pos_nao_vira_jogo_de_fora_dos_lancadores(casa: Path) -> None:
    from hefesto_dualsense4unix.integrations import jogos_locais

    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("a"), _jogo("sem", janela=""))
    _reler()
    assert len(_os_dele(casa)) == 2
    menu = casa / ".local/share/applications"
    chaves = {j.chave for j in jogos_locais._leitura_dos_atalhos([menu]).jogos}
    assert not any(c.startswith("hefesto-emu-") for c in chaves)
    assert "emu.a" not in chaves


def test_o_atalho_que_o_hefesto_pos_nao_atesta_o_proprio_comando(casa: Path) -> None:
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar()
    assert len(_os_dele(casa)) == 1
    menu = casa / ".local/share/applications"
    (menu / "emu.desktop").unlink()
    (menu / "emu2.desktop").unlink()
    real = Path(os.path.realpath(casa.parent / "bin" / "emu"))
    assert real not in censo.executaveis_dos_atalhos_de_jogo(os.environ["PATH"])


def test_a_extensao_desligada_por_fora_do_desligar_perde_os_atalhos_na_releitura(
        casa: Path) -> None:
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar()
    assert len(_os_dele(casa)) == 1

    def _desliga(registro: dict[str, Any]) -> Any:
        registro["emu"].ligada = False
        return registro["emu"]

    instalador.mudar_o_registro(instalador.Lugares.do_xdg(), _desliga)
    _reler()
    assert _os_dele(casa) == []


def test_o_manifesto_que_perde_o_campo_leva_os_atalhos_na_releitura(casa: Path) -> None:
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar()
    assert len(_os_dele(casa)) == 1
    lg = instalador.Lugares.do_xdg()
    bruto = json.loads((lg.codigo / "emu/hefesto-mod.json").read_text(encoding="utf-8"))
    del bruto["lancador"]["atalhos_dos_jogos"]
    (lg.codigo / "emu/hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    _reler()
    assert _os_dele(casa) == []


def test_o_registro_das_extensoes_ilegivel_nao_leva_atalho_nenhum(casa: Path) -> None:
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar()
    registro = instalador.Lugares.do_xdg().registro
    registro.write_text("{torto", encoding="utf-8")
    instalador._copia_do_registro(registro).write_text("{torto", encoding="utf-8")
    _reler()
    assert len(_os_dele(casa)) == 1


def _hefesto_launch(casa: Path) -> Path:
    from hefesto_dualsense4unix.integrations.steam_launch_options import WRAPPER_HOME_RELPATH

    alvo = casa / WRAPPER_HOME_RELPATH
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text("#!/bin/sh\nexec \"$@\"\n", encoding="utf-8")
    alvo.chmod(0o755)
    return alvo


def test_o_atalho_abre_pelo_hefesto_launch_com_a_mesma_linha_da_porta(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from collections.abc import Sequence

    from hefesto_dualsense4unix.integrations import fora_do_servico
    from hefesto_dualsense4unix.mods import porta

    lancador = _hefesto_launch(casa)
    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("zelda", "Zelda"))
    _reler()
    emu = casa.parent / "bin" / "emu"
    exec_ = _campos(_atalho(casa, "zelda"))["Exec"]
    assert exec_ == f"env HEFESTO_JOGO=jogo:emu:zelda {lancador} {emu} zelda"

    abertas: list[tuple[list[str], str | None]] = []

    def abrir(linha: Sequence[str], *, env: dict[str, str], **_kw: Any) -> Any:
        abertas.append((list(linha), env.get("HEFESTO_JOGO")))
        return type("Aberto", (), {"caminho": "x"})()

    monkeypatch.setattr(fora_do_servico, "_a_suite_esta_rodando", lambda: False)
    monkeypatch.setattr(fora_do_servico, "abrir", abrir)
    porta.abrir_pelo_lancador("emu", [str(emu), "zelda"], "zelda")
    termos = _desfazer_o_exec(exec_)
    assert abertas == [(termos[2:], termos[1].partition("=")[2])]


def test_a_chave_fora_da_forma_abre_pelo_hefesto_launch_sem_a_identidade(casa: Path) -> None:
    lancador = str(_hefesto_launch(casa))
    assert atalhos.linha_do_atalho("emu", "a/b", ["/x/emu", "a"]) == [lancador, "/x/emu", "a"]
    assert atalhos.linha_do_atalho("Emu", "a", ["/x/emu", "a"]) == [lancador, "/x/emu", "a"]
    assert atalhos.linha_do_atalho("emu", "a", ["/x/emu", "a"]) == [
        "env", "HEFESTO_JOGO=jogo:emu:a", lancador, "/x/emu", "a"]


def test_o_hefesto_launch_sem_execucao_deixa_o_exec_de_sempre(casa: Path) -> None:
    _hefesto_launch(casa).chmod(0o644)
    assert atalhos.linha_do_atalho("emu", "a", ["/x/emu", "a"]) == ["/x/emu", "a"]


def test_o_atalho_dele_se_regrava_pelo_hefesto_launch_e_o_solto_fica(casa: Path) -> None:
    _extensao(casa)
    _ligar()
    _biblioteca(casa, _jogo("a"), _jogo("b"))
    _reler()
    solto = _atalho(casa, "b")
    editado = solto.read_text(encoding="utf-8") + "# meu\n"
    solto.write_text(editado, encoding="utf-8")
    lancador = _hefesto_launch(casa)
    _reler()
    assert _campos(_atalho(casa, "a"))["Exec"].startswith(f"env HEFESTO_JOGO=jogo:emu:a {lancador} ")
    assert solto.read_text(encoding="utf-8") == editado


def test_o_env_e_o_hefesto_launch_do_atalho_nao_viram_lancador_conhecido(casa: Path) -> None:
    import shutil

    from hefesto_dualsense4unix.integrations import jogos_locais
    from hefesto_dualsense4unix.mods import porta

    lancador = _hefesto_launch(casa)
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar()
    assert _campos(_atalho(casa, "a"))["Exec"].startswith("env ")
    menu = casa / ".local/share/applications"
    (menu / "emu.desktop").unlink()
    (menu / "emu2.desktop").unlink()
    conhecidos = censo.executaveis_dos_atalhos_de_jogo(os.environ["PATH"])
    env = shutil.which("env")
    assert env is not None
    assert Path(os.path.realpath(env)) not in conhecidos
    assert Path(os.path.realpath(lancador)) not in conhecidos
    assert not jogos_locais._leitura_dos_atalhos([menu]).jogos
    for comando in ("env", str(lancador)):
        resolvido = ""
        with contextlib.suppress(ValueError, OSError):
            resolvido = porta.comando_fora_da_caixa(
                comando, porta.caminho_da_sessao(), porta.pastas_que_a_caixa_escreve())
        assert not resolvido
