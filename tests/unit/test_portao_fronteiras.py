from __future__ import annotations

import re
from pathlib import Path
import pathlib
import sys
import pytest


RAIZ = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"


CLASSES = ("funcional", "desenho", "texto", "homonimo")


INVENTARIO = {
    "kytyps5": {"interface/desenho_da_experimental.py": "desenho"},
    "mgba": {
        "daemon/subsystems/identidade_do_jogo.py": "funcional",
        "interface/desenho_da_experimental.py": "desenho",
        "utils/memoria_dos_controles.py": "texto",
    },
    "dolphin": {
        "daemon/subsystems/identidade_do_jogo.py": "funcional",
        "interface/desenho_da_experimental.py": "desenho",
        "utils/memoria_dos_controles.py": "texto",
    },
    "retroarch": {
        "daemon/subsystems/identidade_do_jogo.py": "funcional",
        "interface/aba10.py": "desenho",
        "interface/desenho_da_experimental.py": "desenho",
        "utils/memoria_dos_controles.py": "texto",
    },
    "lutris": {
        "integrations/camadas_vulkan.py": "funcional",
        "integrations/cura_por_estrada.py": "funcional",
        "integrations/lista_de_exclusao.py": "funcional",
        "integrations/quem_o_jogo_le.py": "funcional",
        "profiles/steam_app.py": "funcional",
        "interface/aba10.py": "desenho",
        "interface/desenho_da_experimental.py": "desenho",
        "utils/memoria_dos_controles.py": "texto",
    },
    "azahar": {"daemon/subsystems/identidade_do_jogo.py": "funcional"},
    "itch": {
        "integrations/quem_o_jogo_le.py": "funcional",
        "profiles/steam_app.py": "funcional",
    },
    "gerenciador-de-tema": {"interface/desenho_da_experimental.py": "desenho"},
    "auto-clique": {"core/acessivel.py": "homonimo"},
    "imersao": {
        "profiles/o_jogo_que_passa_ao_modo_da_extensao.py": "funcional",
        "interface/desenho_da_experimental.py": "desenho",
        "interface/hefesto_vivo.py": "desenho",
        "interface/janela_do_imersao.py": "desenho",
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
}


TETO_FUNCIONAL = {
    "imersao": 1, "lutris": 5, "retroarch": 1, "dolphin": 1, "mgba": 1, "kytyps5": 0,
    "azahar": 1, "itch": 2, "gerenciador-de-tema": 0, "auto-clique": 0,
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
        pytest.skip(f"{nome} ainda não declarou PISO_DA_ABA — aba não ligada")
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
        pytest.skip("a aba Sistema não tem mais botão sem motor — apague esta régua")
    for nome in sem_motor:
        assert pac.gesto_da_pagina(a09_sistema.PAGINA, nome) is None
