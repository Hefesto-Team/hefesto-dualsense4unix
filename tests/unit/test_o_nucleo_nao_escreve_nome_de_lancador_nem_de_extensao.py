from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import identidade_do_jogo as ij
from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import quem_o_jogo_le
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import Lugares
from hefesto_dualsense4unix.profiles.steam_app import e_janela_de_lancador

RAIZ = Path(__file__).resolve().parents[2]
BLOCO = {"rotulo": "Lançador de mentira", "comandos": ["lancador-de-mentira"],
         "janelas_do_programa": ["org.mentira.Lancador"], "processos": ["emu-de-mentira"],
         "assinatura": "MENTIRA_GAME_ID"}


def _plantar(tmp_path: Path, bloco: dict[str, Any], *, ligada: bool = True) -> Lugares:
    lg = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                 registro=tmp_path / "config" / "mods.json",
                 estado=tmp_path / "run" / "mods-estado.json")
    pasta = lg.codigo / "mentira"
    pasta.mkdir(parents=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps({
        "id": "mentira", "nome": "Mentira", "versao": "0.1", "api": ">=1,<3",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],  # (noqa-acento)
        "lancador": bloco}), encoding="utf-8")
    instalador.gravar_registro(lg.registro, {"mentira": instalador.Entrada(
        id="mentira", nome="Mentira", versao="0.1", origem="local", endereco=str(pasta),
        permissoes_aceitas=["lancador"], ligada=ligada)})
    return lg


@pytest.fixture
def ligada(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Lugares:
    lg = _plantar(tmp_path, BLOCO)
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    return lg


def test_a_janela_do_programa_da_extensao_nunca_ativa_perfil(ligada: Lugares) -> None:
    assert e_janela_de_lancador("org.mentira.Lancador")
    assert e_janela_de_lancador("ORG.MENTIRA.LANCADOR")
    assert not e_janela_de_lancador("emu-de-mentira")


def test_o_processo_da_extensao_vira_emulador_no_jogo_identidade(ligada: Lugares) -> None:
    assert ij.emulador_de(["/opt/mentira/emu-de-mentira"]) == "mentira"
    carga = ij.identidade(None, jogo="jogo:mentira:rom-1", executavel="/opt/emu-de-mentira")
    assert (carga["emulador"], carga["loja"]) == ("mentira", "mentira")


def test_a_assinatura_da_extensao_marca_o_jogo(ligada: Lugares, tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    (proc / "77").mkdir(parents=True)
    (proc / "77" / "environ").write_bytes(b"HOME=/x\0MENTIRA_GAME_ID=9\0")
    assert quem_o_jogo_le._assinatura_de_jogo(str(proc), 77) == "MENTIRA_GAME_ID"


def test_a_extensao_desligada_nao_ensina_nada(tmp_path: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    lg = _plantar(tmp_path, BLOCO, ligada=False)
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    assert not e_janela_de_lancador("org.mentira.Lancador")
    assert ij.emulador_de(["emu-de-mentira"]) is None


@pytest.mark.parametrize(("campo", "valor"), [
    ("janelas_do_programa", "steam"), ("processos", [1]), ("assinatura", "A=B"),
    ("assinatura", ["X"]), ("processos", [f"p{i}" for i in range(17)])])
def test_o_campo_torto_recusa_o_bloco(tmp_path: Path, campo: str, valor: Any) -> None:
    with pytest.raises(ValueError, match=campo):
        censo.lancador_da_modificacao("mentira", {**BLOCO, campo: valor}, tmp_path)


def test_os_de_fabrica_declaram_a_janela_do_programa() -> None:
    declarado = censo.o_que_os_lancadores_declaram(Lugares(
        codigo=Path("/nao/existe"), dados=Path("/nao/existe"),  # (noqa-acento)
        registro=Path("/nao/existe/mods.json"), estado=Path("/nao/existe/e.json")))
    assert {"steam", "steamwebhelper", "com.valvesoftware.steam", "heroic",
            "com.heroicgameslauncher.hgl", "bottles", "com.usebottles.bottles",
            } <= declarado.janelas_do_programa


def test_o_lancador_sem_cartao_mora_so_na_pasta_de_fabrica() -> None:
    pacote = RAIZ / "src" / "hefesto_dualsense4unix"
    nomes = {f.bloco.chave for f in censo.SEM_CARTAO}
    assert "bottles" in nomes
    achados = [f"{arquivo.relative_to(pacote)}: {nome}" for arquivo in sorted(pacote.rglob("*.py"))
               if not arquivo.is_relative_to(censo.PASTA_DE_FABRICA)
               for nome in nomes if nome in arquivo.read_text(encoding="utf-8").casefold()]
    assert not achados, "o nome do lançador voltou ao núcleo"


@pytest.mark.parametrize(("argv", "funcao"), [
    (["/usr/bin/bottles"], "lançador"), (["python3", "/app/bin/bottles"], "lançador"),
    (["/usr/bin/bottles-cli", "run"], "lançador"), (["/opt/jogo/frasco"], None)])
def test_o_programa_do_lancador_de_fabrica_nao_conta_como_jogo(
        argv: list[str], funcao: str | None) -> None:
    from hefesto_dualsense4unix.integrations import jogos_locais

    assert quem_o_jogo_le._funcao(Path(argv[0]).name, " ".join(argv)) == funcao
    assert jogos_locais._e_atalho_para_outro_programa(" ".join(argv)) is (funcao is not None)


def test_sem_a_pasta_de_fabrica_o_censo_segue_importavel(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    ambiente = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(RAIZ / "src"),
                "HEFESTO_LANCADORES_DE_FABRICA": str(tmp_path / "nao-existe")}
    feito = subprocess.run(
        [sys.executable, "-c", "from hefesto_dualsense4unix.integrations import "
         "censo_dos_lancadores as c; print(sorted(c._DO_PACOTE.janelas_do_programa))"],
        env=ambiente, capture_output=True, text=True, timeout=60, check=False)
    assert (feito.returncode, feito.stdout.strip()) == (0, "[]"), feito.stderr[-2000:]


def test_a_lista_fixa_nao_repete_a_janela_que_o_de_fabrica_declara() -> None:
    from hefesto_dualsense4unix.profiles import steam_app

    declarado = censo._o_que_o_pacote_declara().janelas_do_programa
    assert {"steam", "heroic"} <= declarado
    assert not declarado & steam_app.JANELAS_DAS_EXTENSOES_SEM_O_CAMPO


def test_o_programa_do_lancador_da_extensao_ligada_nao_conta_como_jogo(ligada: Lugares) -> None:
    assert quem_o_jogo_le._funcao(
        "org.mentira.Lancador", "/usr/bin/org.mentira.Lancador") == "lançador"
    assert quem_o_jogo_le._funcao("python3", "python3 /opt/ORG.MENTIRA.LANCADOR") == "lançador"
    assert quem_o_jogo_le._funcao("jogo-de-mentira", "/opt/jogo-de-mentira") is None


def test_o_programa_da_extensao_desligada_segue_sem_funcao(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lg = _plantar(tmp_path, BLOCO, ligada=False)
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    assert quem_o_jogo_le._funcao(
        "org.mentira.Lancador", "/usr/bin/org.mentira.Lancador") is None


def test_o_modulo_solto_segue_decidindo_sem_o_pacote(tmp_path: Path) -> None:
    import subprocess
    import sys

    arquivo = RAIZ / "src" / "hefesto_dualsense4unix" / "integrations" / "quem_o_jogo_le.py"
    roteiro = (
        "import importlib.util, sys; "
        "e = importlib.util.spec_from_file_location('q', sys.argv[1]); "
        "m = importlib.util.module_from_spec(e); sys.modules['q'] = m; "
        "e.loader.exec_module(m); "
        "print(m._funcao('heroic', '/usr/bin/heroic'), m._funcao('x', '/opt/x'))")
    feito = subprocess.run([sys.executable, "-I", "-c", roteiro, str(arquivo)],
                           capture_output=True, text=True, timeout=60, check=False, cwd=tmp_path)
    assert (feito.returncode, feito.stdout.strip()) == (0, "lançador None"), feito.stderr[-2000:]
