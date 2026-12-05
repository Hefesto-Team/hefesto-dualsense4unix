"""O gesto busca o perfil da comunidade, e ele chega só ao jogo que não tem escolha aqui.

Sprint A-PONTE-DA-COMUNIDADE-CHEGA-AO-JOGO-QUE-ABRE-SEM-PERFIL-01. Decisão:
D-0512-OS-PERFIS-DA-COMUNIDADE-MORAM-NAS-RECEITAS-E-SE-BUSCAM-PELO-GESTO. Contrato:
`perfis_da_comunidade.buscar_o_perfil_da_comunidade` confere o índice assinado do repositório
das receitas, baixa só o perfil do appid, o entrega a `loader.aplicar_a_ponte_da_comunidade` e
põe o appid na lista do Steam Input quando a ponte pede; jogo com escolha aqui não baixa nada, e
rede caída ou índice ilegível não escrevem nada. O repositório é um dublê em memória, sem rede.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
from collections.abc import Callable
from typing import Any

import pytest
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli.app import app
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles import perfis_da_comunidade as pc
from tests.unit.test_a_vitrine_das_extensoes import OUTRA, SEMENTE, assinar, chave_publica

RAIZ = pathlib.Path(__file__).resolve().parents[2]
APPID = "42"
CHAVE = f"steam_app_{APPID}"
ARQUIVO = f"perfis/{CHAVE}/jogo-ensaio.json"
DATA = "indice 2026-12-05T12:00:00Z"
CABECALHO_DA_PESSOA = "# a minha lista\n7\n"


def _perfil_de_fora(**mais: Any) -> dict[str, Any]:
    dados: dict[str, Any] = {
        "name": "Jogo Ensaio",
        "version": 1,
        "match": {"type": "criteria", "window_class": [CHAVE]},
        "ponte": {"kind": "gamepad", "gamepad_flavor": "xbox", "steam_input": True},
    }
    dados.update(mais)
    return dados


class Repositorio:
    """O repositório das receitas em memória: o índice assinado, os arquivos e os pedidos."""

    def __init__(self, perfil: dict[str, Any] | None = None, *, confianca: str = DATA,
                 semente: bytes = SEMENTE, soma: str | None = None) -> None:
        bruto = json.dumps(perfil or _perfil_de_fora()).encode()
        indice = json.dumps({"formato": 1, "receitas": [], "perfis": [{
            "chave": CHAVE, "arquivo": ARQUIVO, "tamanho": len(bruto),
            "sha256": soma or hashlib.sha256(bruto).hexdigest(),
        }]}).encode()
        self.arquivos = {pc.ARQUIVO_DO_INDICE: indice,
                         pc.ARQUIVO_DA_ASSINATURA: assinar(semente, indice, confianca),
                         ARQUIVO: bruto}
        self.pedidos: list[str] = []

    def baixar(self, endereco: str, teto: int) -> bytes:
        assert endereco.startswith(pc.ENDERECO)
        relativo = endereco[len(pc.ENDERECO):]
        self.pedidos.append(relativo)
        return self.arquivos[relativo][:teto]


@pytest.fixture(autouse=True)
def _a_chave_do_dubla(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pc, "CHAVE_PUBLICA", chave_publica(SEMENTE))


@pytest.fixture
def casa(tmp_path: pathlib.Path) -> dict[str, pathlib.Path]:
    perfis = tmp_path / "profiles"
    perfis.mkdir()
    lista = tmp_path / "steam_input_apps.txt"
    lista.write_text(CABECALHO_DA_PESSOA, encoding="utf-8")
    return {"perfis": perfis, "lista": lista, "home": tmp_path / "lar"}


def _buscar(
    casa: dict[str, pathlib.Path], baixar: Callable[[str, int], bytes]
) -> pc.BuscaDaComunidade:
    return pc.buscar_o_perfil_da_comunidade(
        APPID, baixar=baixar, dest_dir=casa["perfis"], home=casa["home"],
        lista_do_steam_input=casa["lista"])


def _gravado(casa: dict[str, pathlib.Path], arquivo: str) -> dict[str, Any]:
    return json.loads((casa["perfis"] / arquivo).read_text(encoding="utf-8"))


def _escrever(casa: dict[str, pathlib.Path], arquivo: str, dados: dict[str, Any]) -> bytes:
    caminho = casa["perfis"] / arquivo
    caminho.write_text(json.dumps(dados, indent=2) + "\n", encoding="utf-8")
    return caminho.read_bytes()


def test_o_jogo_sem_perfil_ganha_o_modo_e_a_lista_do_steam_input(casa: dict[str, Any]) -> None:
    """D-0512-OS-PERFIS-DA-COMUNIDADE-MORAM-NAS-RECEITAS-E-SE-BUSCAM-PELO-GESTO: o gesto aplica."""
    repo = Repositorio()
    busca = _buscar(casa, repo.baixar)
    assert busca.desfecho == "criada"
    assert _gravado(casa, busca.arquivo)["mode"] == {"kind": "gamepad", "gamepad_flavor": "xbox"}
    assert busca.lista_do_steam_input == "adicionado"
    texto = casa["lista"].read_text(encoding="utf-8")
    assert texto.startswith(CABECALHO_DA_PESSOA)
    assert texto.splitlines()[-1] == APPID
    assert repo.pedidos == [pc.ARQUIVO_DO_INDICE, pc.ARQUIVO_DA_ASSINATURA, ARQUIVO]


def test_sem_steam_input_a_lista_fica_como_estava(casa: dict[str, Any]) -> None:
    repo = Repositorio(_perfil_de_fora(ponte={"kind": "desktop"}))
    busca = _buscar(casa, repo.baixar)
    assert busca.desfecho == "criada"
    assert casa["lista"].read_text(encoding="utf-8") == CABECALHO_DA_PESSOA


def test_o_nome_e_o_que_a_biblioteca_daqui_conhece(casa: dict[str, Any]) -> None:
    steamapps = casa["home"] / ".local/share/Steam/steamapps"
    steamapps.mkdir(parents=True)
    (steamapps / f"appmanifest_{APPID}.acf").write_text(
        '"AppState"\n{\n\t"appid"\t\t"42"\n\t"name"\t\t"Nome Daqui"\n}\n', encoding="utf-8")
    busca = _buscar(casa, Repositorio().baixar)
    assert _gravado(casa, busca.arquivo)["name"] == "Nome Daqui"


def test_sem_a_biblioteca_vale_o_nome_de_fora(casa: dict[str, Any]) -> None:
    busca = _buscar(casa, Repositorio().baixar)
    assert _gravado(casa, busca.arquivo)["name"] == "Jogo Ensaio"


def test_as_secoes_de_jogo_chegam_com_a_ponte(casa: dict[str, Any]) -> None:
    gatilhos = {"left": {"mode": "Rigid", "params": [5, 200]},
                "right": {"mode": "Pulse", "params": []}}
    perfil = _perfil_de_fora(triggers=gatilhos, remapeamento={"cross": "circle"},
                             movimento={"destino": "analogico_esquerdo"})
    busca = _buscar(casa, Repositorio(perfil).baixar)
    gravado = _gravado(casa, busca.arquivo)
    assert gravado["triggers"]["left"]["mode"] == "Rigid"
    assert gravado["remapeamento"] == {"cross": "circle"}
    assert gravado["movimento"]["destino"] == "analogico_esquerdo"
    assert "leds" not in gravado


@pytest.mark.parametrize("local", [
    {"mode": {"kind": "desktop"}},
    {"ponte": {"kind": "native"}},
    {"leds": {"lightbar": [1, 2, 3]}},
])
def test_o_jogo_com_escolha_aqui_nao_baixa_nem_muda(
    casa: dict[str, Any], local: dict[str, Any]
) -> None:
    antes = _escrever(casa, "meu.json", {
        "name": "Meu", "match": {"type": "criteria", "window_class": [CHAVE]},
        "priority": 80, **local,
    })
    repo = Repositorio()
    busca = _buscar(casa, repo.baixar)
    assert busca.desfecho in ("ja_tem_ponte", "ja_tem_perfil")
    assert (casa["perfis"] / "meu.json").read_bytes() == antes
    assert repo.pedidos == []
    assert casa["lista"].read_text(encoding="utf-8") == CABECALHO_DA_PESSOA


def test_dois_perfis_do_jogo_nao_baixam_nem_mudam(casa: dict[str, Any]) -> None:
    jogo = {"type": "criteria", "window_class": [CHAVE]}
    antes = {n: _escrever(casa, n, {"name": n, "match": jogo, "priority": 80})
             for n in ("a.json", "b.json")}
    repo = Repositorio()
    assert _buscar(casa, repo.baixar).desfecho == "ja_tem_perfil"
    assert {n: (casa["perfis"] / n).read_bytes() for n in antes} == antes
    assert repo.pedidos == []


def test_o_perfil_de_fabrica_ganha_o_modo(casa: dict[str, Any]) -> None:
    _escrever(casa, "meu.json", {
        "name": "Meu", "match": {"type": "criteria", "window_class": [CHAVE]}, "priority": 80,
    })
    busca = _buscar(casa, Repositorio().baixar)
    assert (busca.desfecho, busca.arquivo) == ("aplicada", "meu.json")
    assert _gravado(casa, "meu.json")["mode"]["kind"] == "gamepad"


@pytest.mark.parametrize("repo", [
    Repositorio(semente=OUTRA),
    Repositorio(confianca="sem data"),
    Repositorio(soma="0" * 64),
], ids=["outra-chave", "sem-data", "soma-trocada"])
def test_o_indice_que_nao_confere_nao_escreve_nada(
    casa: dict[str, Any], repo: Repositorio
) -> None:
    """D-0512-OS-PERFIS-DA-COMUNIDADE-MORAM-NAS-RECEITAS-E-SE-BUSCAM-PELO-GESTO: só o assinado."""
    busca = _buscar(casa, repo.baixar)
    assert busca.desfecho == "indice_recusado"
    assert list(casa["perfis"].iterdir()) == []
    assert casa["lista"].read_text(encoding="utf-8") == CABECALHO_DA_PESSOA


def test_o_corpo_trocado_depois_da_assinatura_nao_entra(casa: dict[str, Any]) -> None:
    repo = Repositorio()
    repo.arquivos[pc.ARQUIVO_DO_INDICE] = repo.arquivos[pc.ARQUIVO_DO_INDICE].replace(
        b'"receitas": []', b'"receitas": [] ')
    assert _buscar(casa, repo.baixar).desfecho == "indice_recusado"
    assert list(casa["perfis"].iterdir()) == []


def test_a_rede_caida_nao_escreve_nada(casa: dict[str, Any]) -> None:
    def sem_rede(endereco: str, teto: int) -> bytes:
        raise OSError("sem rede")

    assert _buscar(casa, sem_rede).desfecho == "sem_rede"
    assert list(casa["perfis"].iterdir()) == []
    assert casa["lista"].read_text(encoding="utf-8") == CABECALHO_DA_PESSOA


@pytest.mark.parametrize("perfil", [
    _perfil_de_fora(match={"type": "criteria", "window_class": ["steam_app_7"]}),
    _perfil_de_fora(controllers={"aabbcc00000a": {}}),
], ids=["outro-jogo", "com-endereco"])
def test_o_perfil_torto_nao_entra(casa: dict[str, Any], perfil: dict[str, Any]) -> None:
    assert _buscar(casa, Repositorio(perfil).baixar).desfecho == "recusada"
    assert list(casa["perfis"].iterdir()) == []


def test_o_jogo_que_a_comunidade_nao_tem_fica_como_esta(casa: dict[str, Any]) -> None:
    repo = Repositorio()
    busca = pc.buscar_o_perfil_da_comunidade(
        "7", baixar=repo.baixar, dest_dir=casa["perfis"], lista_do_steam_input=casa["lista"])
    assert busca.desfecho == "nao_publicado"
    assert repo.pedidos == [pc.ARQUIVO_DO_INDICE, pc.ARQUIVO_DA_ASSINATURA]


def test_a_busca_nao_guarda_o_que_baixou(
    casa: dict[str, Any], tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-1911-O-QUE-O-HEFESTO-BAIXA-TEM-DONO-E-PRAZO: o índice e o perfil vivem só no gesto."""
    for var in ("XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(var, str(tmp_path / var.lower()))
    def arquivos() -> set[str]:
        return {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}

    antes = arquivos()
    busca = _buscar(casa, Repositorio().baixar)
    novos = arquivos() - antes - {f"profiles/{busca.arquivo}"}
    assert novos <= {"profiles/.perfis_de_jogo_semeados.lock"}, novos


@pytest.mark.parametrize("hostil", ["../../etc", "42/../7", "\u0664\u0662", "4\u00b2",
                                    "1" * 11, "", "steam_app_42"])
def test_o_appid_que_nao_e_da_steam_nao_baixa(casa: dict[str, Any], hostil: str) -> None:
    repo = Repositorio()
    busca = pc.buscar_o_perfil_da_comunidade(
        hostil, baixar=repo.baixar, dest_dir=casa["perfis"], lista_do_steam_input=casa["lista"])
    assert busca.desfecho == "recusada"
    assert repo.pedidos == []
    assert list(casa["perfis"].iterdir()) == []


def test_o_gesto_mora_no_menu_do_importar_e_nao_em_botao_novo() -> None:
    """D-0512-OS-PERFIS-DA-COMUNIDADE-MORAM-NAS-RECEITAS-E-SE-BUSCAM-PELO-GESTO: no Importar."""
    html = (RAIZ / "mockup" / "10-perfis.html").read_text(encoding="utf-8")
    gestos = re.findall(r'<button[^>]*data-(?:hef-)?gesto="comunidade"[^>]*>([^<]*)</button>', html)
    assert gestos == ["Da comunidade"]
    menu = html[html.index("id = 'menu-importar'"):]
    menu = menu[:menu.index("document.body.append(m)")]
    assert 'data-gesto="importar"' in menu and 'data-gesto="comunidade"' in menu
    assert html.count('data-hef-gesto="comunidade"') == 0


def test_a_chave_publica_das_receitas_mora_num_lugar_so() -> None:
    """A chave que confere o índice das receitas é a da vitrine, escrita uma vez só em `src/`."""
    chave = re.compile(r"RW[A-Za-z0-9+/]{54}")
    copias = sorted(str(p.relative_to(RAIZ)) for p in (RAIZ / "src").rglob("*.py")
                    if chave.search(p.read_text(encoding="utf-8")))
    assert copias == ["src/hefesto_dualsense4unix/mods/vitrine.py"]
    assert "from hefesto_dualsense4unix.mods.vitrine import CHAVE_PUBLICA" in pathlib.Path(
        pc.__file__).read_text(encoding="utf-8")


def test_a_busca_so_baixa_do_repositorio_das_receitas() -> None:
    with pytest.raises(ValueError):
        pc.baixar_da_internet("https://example.invalid/indice.json", 10)


def test_toda_frase_da_busca_tem_desfecho() -> None:
    assert set(pc.FRASES_DA_BUSCA) == set(pc.DesfechoDaBusca.__args__)  # type: ignore[attr-defined]


def test_o_gesto_da_linha_de_comando_busca_e_aplica(
    casa: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-0512-OS-PERFIS-DA-COMUNIDADE-MORAM-NAS-RECEITAS-E-SE-BUSCAM-PELO-GESTO: o gesto existe."""
    repo = Repositorio()
    monkeypatch.setattr(pc, "baixar_da_internet", repo.baixar)
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: casa["perfis"])
    resultado = CliRunner().invoke(app, ["profile", "comunidade", APPID])
    assert resultado.exit_code == 0, resultado.output
    assert pc.FRASES_DA_BUSCA["criada"] in resultado.output
    assert len(list(casa["perfis"].glob("*.json"))) == 1


def test_nada_busca_a_comunidade_sem_o_gesto() -> None:
    """D-0512-OS-PERFIS-DA-COMUNIDADE-MORAM-NAS-RECEITAS-E-SE-BUSCAM-PELO-GESTO: só o gesto."""
    src = RAIZ / "src" / "hefesto_dualsense4unix"
    chamadores = sorted(
        str(p.relative_to(src)) for p in src.rglob("*.py")
        if "buscar_o_perfil_da_comunidade(" in p.read_text(encoding="utf-8")
        and p.name != "perfis_da_comunidade.py"
    )
    assert chamadores == ["cli/cmd_profile.py", "interface/pacotes/a10_perfis.py"]


def test_da_comunidade_no_importar_busca_o_jogo_do_editor(
    casa: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-0512-OS-PERFIS-DA-COMUNIDADE-MORAM-NAS-RECEITAS-E-SE-BUSCAM-PELO-GESTO: o item da 10."""
    from hefesto_dualsense4unix.interface.pacotes import a10_perfis

    _escrever(casa, "meu.json", {
        "name": "Meu", "match": {"type": "criteria", "window_class": [CHAVE]}, "priority": 80,
    })
    repo = Repositorio()
    monkeypatch.setattr(pc, "baixar_da_internet", repo.baixar)
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: casa["perfis"])
    monkeypatch.setattr(a10_perfis, "_perfil_do_editor", lambda ctx: "Meu")
    resposta = a10_perfis.comunidade(None, {}, None)  # type: ignore[arg-type]
    assert resposta["relato"] == pc.FRASES_DA_BUSCA["aplicada"]
    assert _gravado(casa, "meu.json")["mode"]["kind"] == "gamepad"


def test_da_comunidade_recusa_o_perfil_que_nao_e_de_um_jogo_da_steam(
    casa: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a10_perfis

    _escrever(casa, "universal.json", {"name": "Universal", "match": {"type": "any"}})
    repo = Repositorio()
    monkeypatch.setattr(pc, "baixar_da_internet", repo.baixar)
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: casa["perfis"])
    monkeypatch.setattr(a10_perfis, "_perfil_do_editor", lambda ctx: "Universal")
    with pytest.raises(RuntimeError, match=a10_perfis.FRASE_SEM_JOGO_DA_STEAM):
        a10_perfis.comunidade(None, {}, None)  # type: ignore[arg-type]
    assert repo.pedidos == []
