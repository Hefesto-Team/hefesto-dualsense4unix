from __future__ import annotations

import importlib.util
import os
import re
import socket
import subprocess
from pathlib import Path
import pathlib
import sys
import pytest

from hefesto_dualsense4unix.utils import maquina
from hefesto_dualsense4unix.utils.xdg_paths import ipc_socket_path


RAIZ = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"


CLASSES = ("funcional", "desenho", "texto", "homonimo")


INVENTARIO = {
    "kytyps5": {"interface/desenho_da_experimental.py": "desenho"},
    "mgba": {"interface/desenho_da_experimental.py": "desenho"},
    "dolphin": {"interface/desenho_da_experimental.py": "desenho"},
    "retroarch": {
        "interface/aba10.py": "desenho",
        "interface/desenho_da_experimental.py": "desenho",
    },
    "lutris": {
        "integrations/camadas_vulkan.py": "funcional",
        "integrations/cura_por_estrada.py": "funcional",
        "integrations/lista_de_exclusao.py": "funcional",
        "integrations/quem_o_jogo_le.py": "funcional",
        "interface/aba10.py": "desenho",
        "interface/desenho_da_experimental.py": "desenho",
    },
    "azahar": {},
    "itch": {
        "integrations/quem_o_jogo_le.py": "funcional",
    },
    "gerenciador-de-tema": {"interface/desenho_da_experimental.py": "desenho"},
    "auto-clique": {"core/acessivel.py": "homonimo"},
    "imersao": {
        "interface/desenho_da_experimental.py": "desenho",
        "daemon/subsystems/tato_vivo.py": "homonimo",
        "interface/aba03.py": "homonimo",
        "interface/pacotes/a03_gatilhos.py": "homonimo",
        "interface/pacotes/a05_vibracao.py": "homonimo",
        "interface/pacotes/camada.py": "homonimo",
        "interface/pacotes/meus_efeitos.py": "homonimo",
        "profiles/efeitos_de_imersao.py": "homonimo",
        "profiles/estilos_de_jogo.py": "homonimo",
        "profiles/perfis_da_comunidade.py": "homonimo",
    },
    "heroic": {
        "app/actions/pecas_do_atualizador.py": "texto",
        "integrations/camadas_vulkan.py": "funcional",
        "integrations/censo_dos_lancadores.py": "funcional",
        "integrations/contratos_de_fora.py": "funcional",
        "integrations/cura_por_estrada.py": "funcional",
        "integrations/lista_de_exclusao.py": "funcional",
        "integrations/proton_pin.py": "funcional",
        "integrations/quem_o_jogo_le.py": "funcional",
        "interface/aba09.py": "desenho",
        "interface/aba10.py": "desenho",
        "interface/desenho_da_experimental.py": "desenho",
        "interface/desenho_dos_lancadores.py": "funcional",
        "utils/memoria_dos_controles.py": "funcional",
    },
    "umu": {
        "app/actions/pecas_do_atualizador.py": "funcional",
        "daemon/subsystems/identidade_do_jogo.py": "funcional",
        "integrations/censo_dos_lancadores.py": "funcional",
        "integrations/identidade_de_janela.py": "funcional",
        "integrations/proton_pin.py": "funcional",
        "interface/aba09.py": "desenho",
        "interface/atualizacoes.py": "desenho",
        "interface/desenho_da_experimental.py": "desenho",
        "interface/desenho_dos_lancadores.py": "desenho",
    },
}


TETO_FUNCIONAL = {
    "imersao": 0, "lutris": 4, "retroarch": 0, "dolphin": 0, "mgba": 0, "kytyps5": 0,
    "azahar": 0, "itch": 1, "gerenciador-de-tema": 0, "auto-clique": 0, "heroic": 9, "umu": 5,
}


def _arquivos_que_citam(nome: str) -> set[str]:
    padrao = re.compile(rf"\b{re.escape(nome)}\b", re.IGNORECASE)
    achados = set()
    for arquivo in RAIZ.rglob("*.py"):
        relativo = arquivo.relative_to(RAIZ)
        if "mods" in relativo.parts:
            continue
        if padrao.search(arquivo.read_text(encoding="utf-8", errors="replace")):
            achados.add(relativo.as_posix())
    return achados


def test_todo_arquivo_que_cita_esta_no_inventario():
    novos = {n: sorted(_arquivos_que_citam(n) - set(INVENTARIO[n])) for n in INVENTARIO}
    novos = {n: a for n, a in novos.items() if a}
    assert not novos


def test_o_inventario_nao_guarda_arquivo_que_ja_nao_cita():
    sobras = {n: sorted(set(INVENTARIO[n]) - _arquivos_que_citam(n)) for n in INVENTARIO}
    sobras = {n: a for n, a in sobras.items() if a}
    assert not sobras


def test_toda_linha_do_inventario_tem_uma_das_classes():
    tortas = {(n, a, c) for n, linhas in INVENTARIO.items() for a, c in linhas.items()
              if c not in CLASSES}
    assert not tortas


def test_a_citacao_funcional_so_cai_e_o_teto_acompanha():
    medido = {n: sum(1 for c in linhas.values() if c == "funcional")
              for n, linhas in INVENTARIO.items()}
    assert medido == TETO_FUNCIONAL


RAIZ_botoes = pathlib.Path(__file__).resolve().parents[2]


sys.path.insert(0, str(RAIZ_botoes / "src/hefesto_dualsense4unix/interface"))


UNIQ = "aa:bb:cc:00:00:01"


FALSO = {"uniq": UNIQ, "player": 1, "connected": True, "transport": "usb",
         "battery_pct": 95, "lightbar_rgb": [0, 0, 255], "is_primary": True,
         "inputs": {}, "audio": {"mic_mudo": False},
         "speaker": {"volume": 100, "muted": False}}


MESA = [{"pref": "p1", "jogador": 1, "uniq": UNIQ, "nome": "Régua",
         "via": "USB", "cor": "starlight-blue", "mascara": "DualSense"}]


def _pacotes():
    import importlib

    fora = []
    for arq in sorted((RAIZ_botoes /
    "src/hefesto_dualsense4unix/interface/pacotes").glob("a[0-9][0-9]_*.py")):
        fora.append((arq.stem, importlib.import_module(f"pacotes.{arq.stem}")))
    return fora


def _provas():
    for nome, mod in _pacotes():
        for prova in getattr(mod, "PROVAS", ()):
            yield nome, prova


class PonteDeMentira:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, nome: str):
        def registrar(*args, **kwargs):
            self.chamadas.append((nome, args, kwargs))
            duas = (nome.endswith("_set") and "identity" in nome) or nome.endswith(
                "_detalhado"
            )
            return (True, None) if duas else True
        return registrar


@pytest.fixture
def _perfil_ativo_no_disco() -> None:
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import MatchManual, Profile
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    profiles_dir().mkdir(parents=True, exist_ok=True)
    for nome in ("regua", "Ensaio"):
        loader.save_profile(Profile(name=nome, match=MatchManual()), origem="regua")
    for _, mod in _pacotes():
        esquecer = getattr(mod, "esquecer_o_rascunho", None)
        if callable(esquecer):
            esquecer()


@pytest.fixture(scope="module")
def pac():
    import pacotes

    return pacotes


@pytest.fixture
def ctx(pac):
    return pac.Contexto(state={"active_profile": "regua"}, mesa=MESA,
                        conectados=[FALSO], estados={})


def _clique(**extra) -> dict:
    base = {"controle": "p1", "uniq": UNIQ, "texto": "Régua"}
    return {**base, **extra}


@pytest.mark.usefixtures("_perfil_ativo_no_disco")
def test_o_inventario_le_os_metodos_do_daemon():
    from tests.unit import inventario_do_daemon as daemon

    m = daemon.metodos()
    assert len(m) >= 39
    assert "identity.number.set" in m
    assert daemon.parametros("led.set") == ("camada", "soltar", "rgb", "brightness", "uniq")


@pytest.mark.usefixtures("_perfil_ativo_no_disco")
def test_nenhum_pacote_cita_metodo_que_o_daemon_nao_atende(pac):
    import importlib

    from tests.unit import inventario_do_daemon as daemon

    usados: set[str] = set()
    for arq in sorted((RAIZ_botoes /
    "src/hefesto_dualsense4unix/interface/pacotes").glob("a[0-9][0-9]_*.py")):
        mod = importlib.import_module(f"pacotes.{arq.stem}")
        usados |= set(getattr(mod, "METODOS", set()))
    inventados = daemon.confere(usados)
    assert inventados == []


@pytest.mark.usefixtures("_perfil_ativo_no_disco")
@pytest.mark.parametrize("nome", [n for n, _ in _pacotes()])
def test_a_aba_tem_o_piso_de_gestos(pac, nome):
    import importlib

    mod = importlib.import_module(f"pacotes.{nome}")
    piso = getattr(mod, "PISO_DA_ABA", 0)
    if not piso:
        pytest.skip(f"não se aplica: {nome} ainda não declarou PISO_DA_ABA — aba não ligada")
    pagina = getattr(mod, "PAGINA", "")
    assert pagina
    quantos = sum(1 for (p, _) in pac.GESTOS if p == pagina)
    assert quantos >= piso


@pytest.mark.usefixtures("_perfil_ativo_no_disco")
@pytest.mark.parametrize(
    ("pacote", "prova"), list(_provas()),
    ids=lambda x: x if isinstance(x, str) else x.get("gesto", "?"))
def test_o_gesto_chama_a_funcao_certa(pac, ctx, pacote, prova):
    fn = pac.gesto_da_pagina(prova["pagina"], prova["gesto"])
    assert fn is not None

    p = PonteDeMentira()
    fn(ctx, _clique(**prova.get("clique", {})), p)

    assert p.chamadas

    esperado = prova["chama"]
    nomes = [c[0] for c in p.chamadas]
    assert nomes == [e[0] for e in esperado]
    for (_, a, kw), (_, args, kwargs) in zip(p.chamadas, esperado, strict=True):
        assert a == tuple(args)
        for chave, valor in kwargs.items():
            assert kw.get(chave) == valor


@pytest.mark.usefixtures("_perfil_ativo_no_disco")
def test_nenhum_gesto_chama_funcao_que_a_ponte_nao_tem():
    import importlib

    from pacotes import ponte

    for arq in sorted((RAIZ_botoes /
    "src/hefesto_dualsense4unix/interface/pacotes").glob("a[0-9][0-9]_*.py")):
        mod = importlib.import_module(f"pacotes.{arq.stem}")
        for nome in sorted(getattr(mod, "PONTE", set())):
            assert hasattr(ponte, nome)


@pytest.mark.usefixtures("_perfil_ativo_no_disco")
def test_o_gesto_recusa_o_clique_sem_controle(pac, ctx):
    fn = pac.gesto_da_pagina("04-iluminacao.html", "cor")
    p = PonteDeMentira()
    with pytest.raises(ValueError):
        fn(ctx, {"controle": "", "uniq": "", "hex": "#FF8000"}, p)
    assert p.chamadas == []


@pytest.mark.usefixtures("_perfil_ativo_no_disco")
def test_um_botao_sem_dono_devolve_none(pac):
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema

    sem_motor = sorted(a09_sistema.SEM_MOTOR)
    if not sem_motor:
        pytest.skip("não se aplica: a aba Sistema não tem mais botão sem motor — apague esta régua")
    for nome in sem_motor:
        assert pac.gesto_da_pagina(a09_sistema.PAGINA, nome) is None


CONFERIDOR = RAIZ.parents[1] / "scripts" / "check_o_arquivo_citado_existe.py"


def _o_conferidor():
    molde = importlib.util.spec_from_file_location("check_o_arquivo_citado_existe", CONFERIDOR)
    conferidor = importlib.util.module_from_spec(molde)
    molde.loader.exec_module(conferidor)
    return conferidor


def test_a_fonte_externa_citada_sem_credito_no_notice_e_acusada():
    conferidor = _o_conferidor()
    textos = {
        "docs/protocol/som.md": "O som é o de `https://github.com/fulana/som-do-controle/blob/main/a.c`.\n"
                                "https://gitlab.exemplo.org/dita/radio/-/a.c e https://gitlab.com/api/v4/x\n",
        "src/pacote/servico.py": 'F = "beltrano/gatilho@0a1b2c3 a.c:12"\nG = "https://gist.github.com/ciclana/ab12"\n'
                                 'W = "https://controles.fandom.com/wiki/X"\nC = "https://github.com/Hefesto-Team/x"\n',
    }
    creditos = "https://github.com/fulana/som-do-controle\nBeltrano/Gatilho\ndita/radio\nciclana/ab12\ncontroles.fandom.com/wiki\n"
    assert conferidor.fontes_sem_credito(textos, creditos) == []
    assert conferidor.fontes_sem_credito(textos, "fulana/som-do-controle-2\n") == [
        f"{onde}: a fonte {fonte} não está nos créditos do NOTICE" for onde, fonte in (
            ("docs/protocol/som.md:1", "fulana/som-do-controle"), ("docs/protocol/som.md:2", "dita/radio"),
            ("src/pacote/servico.py:1", "beltrano/gatilho"),
            ("src/pacote/servico.py:2", "ciclana/ab12"), ("src/pacote/servico.py:3", "controles.fandom.com"),
        )]


def test_o_nome_agradecido_no_readme_sem_endereco_ou_licenca_no_notice_e_acusado():
    conferidor = _o_conferidor()
    readme = ("## Quem abriu o caminho\n\nObrigado.\n\n- O som: Fulana (som-um), beltrano e\n  a Wiki de Teste.\n"
              "- ciclano e tocador.\n\nA lista está no NOTICE.\n\n## Licença\n")
    notice = ("CRÉDITOS: TESTE\n\n  - som-um, de Fulana (MIT): o som.\n    https://exemplo.org/som\n"
              "  - Wiki de Teste, de Beltrano (CC BY-SA): https://exemplo.org/wiki\n{}\nMATERIAL DE FORA\n")
    jogos = "  - tocador-de-jogos (GPL-3.0): {}\n  - ciclano{}: https://exemplo.org/c\n"
    assert conferidor.nomes_do_readme_sem_credito(
        readme, notice.format(jogos.format("https://exemplo.org/t", " (sem licença declarada)"))) == []
    assert conferidor.nomes_do_readme_sem_credito(readme, notice.format(jogos.format("o jogo", ""))) == [
        f"README.md: {nome} não está no NOTICE com endereço e licença" for nome in ("ciclano", "tocador")]
    selo = "\n[![som-um, de {}](https://selos.exemplo/a-b)]({})\n\n## Licença\n"
    com_selo = readme.replace("\n## Licença\n", selo.format("Fulana", "https://exemplo.org/som"))
    inteiro = notice.format(jogos.format("https://exemplo.org/t", " (sem licença declarada)"))
    assert conferidor.nomes_do_readme_sem_credito(com_selo, inteiro) == []
    assert conferidor.nomes_do_readme_sem_credito(
        readme.replace("\n## Licença\n", selo.format("Sicrana", "https://exemplo.org/outro")), inteiro) == [
        "README.md: Sicrana não está no NOTICE com endereço e licença",
        "README.md: o selo de som-um, de Sicrana leva a https://exemplo.org/outro, que não está no NOTICE"]
    oculto = readme.replace("\n- ciclano", "\n<!-- a rever:\n- Sicrana.\n--!>\n- ciclano")
    assert conferidor.nomes_do_readme_sem_credito(oculto, inteiro) == []
    assert conferidor.nomes_do_readme_sem_credito("", notice) == [
        "README.md: falta «Quem abriu o caminho», ou faltam os créditos do NOTICE"]


def test_o_notice_credita_toda_fonte_que_o_codigo_e_o_protocolo_citam():
    saida = subprocess.run([sys.executable, str(CONFERIDOR)], capture_output=True, text=True, check=False)
    assert "NOTICE" not in saida.stdout, saida.stdout[-2000:]
    assert saida.returncode == 0, (saida.stdout + saida.stderr)[-2000:]


SEM_O_LAR = (
    "import sys, pytest, tests.conftest as c\n"
    "def cheio(*_a): raise OSError(28, 'disco cheio')\n"
    "c._espelhar_o_lar = cheio\n"
    "sys.exit(pytest.main(sys.argv[1:]))\n"
)


def test_a_sonda_grava_e_fala_so_no_lar_do_caso():
    with socket.socket(socket.AF_UNIX) as fio, pytest.raises(OSError):
        fio.connect(str(ipc_socket_path()))
    assert maquina.gravar_o_nome_do_controle(UNIQ, "Régua")


def _a_sonda_no_lar_de_verdade(tmp_path, monkeypatch, *comando):
    lar, run = tmp_path / "lar", tmp_path / "run"
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    porta = ipc_socket_path()
    porta.parent.mkdir(parents=True, exist_ok=True)
    lar.mkdir()
    ambiente = {n: v for n, v in os.environ.items() if not re.match(r"XDG_\w+_HOME$|PYTEST_|HEFESTO_SEM_", n)}
    with socket.socket(socket.AF_UNIX) as servico:
        servico.bind(str(porta))
        servico.listen()
        servico.setblocking(False)
        feito = subprocess.run(
            [sys.executable, *comando, "-q", "-p", "no:cacheprovider",
             "tests/unit/test_portao_fronteiras.py::test_a_sonda_grava_e_fala_so_no_lar_do_caso"],
            cwd=RAIZ_botoes, env={**ambiente, "HOME": str(lar)}, capture_output=True, text=True, timeout=240)
        with pytest.raises(BlockingIOError):
            servico.accept()
    assert [p for p in lar.rglob("*") if "hefesto" in p.name] == []
    return feito


def test_sem_o_conftest_o_teste_nao_grava_no_lar_nem_fala_com_o_servico(tmp_path, monkeypatch):
    feito = _a_sonda_no_lar_de_verdade(tmp_path, monkeypatch, "-m", "pytest", "--noconftest")
    assert "a suíte não escreve no lar real" in feito.stdout, feito.stdout + feito.stderr
    assert "1 failed" in feito.stdout


def test_o_lar_de_mentira_que_nao_se_monta_para_a_sessao(tmp_path, monkeypatch):
    feito = _a_sonda_no_lar_de_verdade(tmp_path, monkeypatch, "-c", SEM_O_LAR)
    assert "nenhum teste roda no lar de verdade" in feito.stdout + feito.stderr
    assert (feito.returncode, "passed" in feito.stdout) == (pytest.ExitCode.USAGE_ERROR, False)


def test_o_filho_que_nasce_sem_o_lar_recebe_o_do_caso():
    nomes = ("HOME", "XDG_RUNTIME_DIR")
    feito = subprocess.run(["/usr/bin/env"], env={"PATH": "/usr/bin"}, capture_output=True, text=True, check=True)
    assert {f"{n}={os.environ[n]}" for n in nomes} <= set(feito.stdout.splitlines())
