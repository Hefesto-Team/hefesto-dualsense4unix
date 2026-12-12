from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any

import pytest


from hefesto_dualsense4unix.interface.pacotes import Contexto, a10_perfis
from hefesto_dualsense4unix.profiles import estilos_de_jogo, loader
from hefesto_dualsense4unix.profiles.schema import MatchAny, MatchCriteria, Profile
from hefesto_dualsense4unix.utils import session

FREESTYLE = loader.NOME_DO_PADRAO
CORRIDA = "Corrida"
AVATAR = "Avatar Legends"


class PonteDeMentira:
    def __init__(self) -> None:
        self.chamadas: list[str] = []

    def profile_switch(self, nome: str) -> bool:
        self.chamadas.append(f"profile_switch:{nome}")
        return True

    def profile_reaplicar(self, nome: str, *, prender: bool = False) -> bool:
        self.chamadas.append(f"profile_reaplicar:{nome}")
        return True

    def chamar(self, metodo: str, *a: Any, **kw: Any) -> Any:
        self.chamadas.append(f"chamar:{metodo}")
        return True

    def resultado(self, metodo: str, *a: Any, **kw: Any) -> Any:
        self.chamadas.append(f"resultado:{metodo}")
        return {}


@pytest.fixture(autouse=True)
def _memoria_limpa(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a10_perfis, "_ESCOLHIDO", "", raising=False)
    monkeypatch.setattr(a10_perfis, "_ARMADO", None, raising=False)
    monkeypatch.setattr(a10_perfis, "_PROCURA", "", raising=False)


def _o_disco(*, so_o_freestyle: bool = False) -> Path:
    loader.save_profile(Profile(name=FREESTYLE, match=MatchAny()), origem="régua")
    if not so_o_freestyle:
        for prioridade in (59, 60):
            loader.save_profile(
                Profile(name=CORRIDA, match=MatchCriteria(window_class=["corrida"]),
                        priority=prioridade), origem="régua")
    session.save_freestyle_ligado(True)
    return loader.profiles_dir() / f"{loader.SLUG_DO_PADRAO}.json"


def _ctx() -> Contexto:
    state = {"active_profile": FREESTYLE, "freestyle_ligado": True,
             "window_detect_last_class": "corrida_jogo"}
    return Contexto(state=state, mesa=[], conectados=[], estados={})


def _estilo_que_grava() -> str:
    return next(e.rotulo for e in estilos_de_jogo.ESTILOS if e.chave not in estilos_de_jogo.SEM_COR)


def _aberto_no_editor() -> str:
    html = a10_perfis.pacote(_ctx())["blocos"].get(a10_perfis.SELETOR_DA_LISTA, "")
    marcadas = [x.split('data-hef-perfil="')[1].split('"')[0]
                for x in html.splitlines() if 'aria-selected="true"' in x]
    assert len(marcadas) == 1, f"o editor deve abrir numa linha só: {marcadas!r}"
    return marcadas[0]


GESTOS: dict[str, tuple[Any, dict[str, Any]]] = {
    "perfis.renomear": (a10_perfis.perfis_renomear, {"valor": "Corrida 2"}),
    "editor.estilo": (a10_perfis.editor_estilo, {"valor": _estilo_que_grava()}),
    "editor.jogo": (a10_perfis.editor_jogo, {"valor": "corrida.exe"}),
    "duplicar": (a10_perfis.duplicar, {}),
    "voltar-a-de-ontem": (a10_perfis.voltar_a_de_ontem, {}),
}


@pytest.fixture
def alvos(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    lidos: list[str] = []
    ler, restaurar = loader.load_profile, loader.restaurar_do_historico

    def _ler(nome: str, *a: Any, **kw: Any) -> Any:
        lidos.append(nome)
        return ler(nome, *a, **kw)

    def _restaurar(nome: str, *a: Any, **kw: Any) -> Any:
        lidos.append(nome)
        return restaurar(nome, *a, **kw)

    monkeypatch.setattr(loader, "load_profile", _ler)
    monkeypatch.setattr(loader, "restaurar_do_historico", _restaurar)
    return lidos


@pytest.mark.parametrize("gesto", list(GESTOS))
def test_o_gesto_mira_o_perfil_que_o_editor_pinta(gesto: str, alvos: list[str]) -> None:
    arquivo = _o_disco()
    antes = arquivo.read_bytes()
    pintado = _aberto_no_editor()
    assert pintado == CORRIDA, f"o editor abriu em {pintado!r}, e a lista só tem a Corrida"

    funcao, o = GESTOS[gesto]
    alvos.clear()
    with contextlib.suppress(RuntimeError):
        funcao(_ctx(), dict(o), PonteDeMentira())

    assert alvos, f"{gesto}: o gesto não leu perfil nenhum do disco"
    releitura_do_novo = {o["valor"]} if gesto == "perfis.renomear" else set()
    assert set(alvos) - releitura_do_novo == {pintado}, (
        f"{gesto}: o editor mostra {pintado!r} e o gesto leu {alvos!r} do disco")
    assert arquivo.is_file(), f"{gesto}: o freestyle.json sumiu do disco"
    assert arquivo.read_bytes() == antes, f"{gesto}: o freestyle.json mudou"


def test_renomear_renomeia_a_corrida_e_o_freestyle_fica() -> None:
    arquivo = _o_disco()
    antes = arquivo.read_bytes()

    resposta = a10_perfis.perfis_renomear(_ctx(), {"valor": "Corrida 2"}, PonteDeMentira())

    nomes = {p.name for p in loader.load_all_profiles()}
    assert nomes == {FREESTYLE, "Corrida 2"}, f"o disco ficou com {sorted(nomes)}"
    assert arquivo.read_bytes() == antes
    assert resposta is not None
    assert FREESTYLE not in str(resposta), f"a frase fala do Freestyle: {resposta!r}"


def test_a_linha_clicada_continua_sendo_o_alvo(alvos: list[str]) -> None:
    _o_disco()
    loader.save_profile(Profile(name=AVATAR, match=MatchCriteria(window_class=["avatar"])),
                        origem="régua")
    a10_perfis.selecionar(_ctx(), {"hefPerfil": AVATAR}, PonteDeMentira())

    assert _aberto_no_editor() == AVATAR
    alvos.clear()
    a10_perfis.editor_estilo(_ctx(), {"valor": _estilo_que_grava()}, PonteDeMentira())
    assert alvos == [AVATAR]
    assert loader.load_profile(AVATAR).estilo is not None


def test_so_o_freestyle_no_disco_e_recusa(alvos: list[str]) -> None:
    arquivo = _o_disco(so_o_freestyle=True)
    antes = arquivo.read_bytes()

    with pytest.raises(RuntimeError, match="escolha um perfil"):
        a10_perfis.perfis_renomear(_ctx(), {"valor": "Outro"}, PonteDeMentira())
    with pytest.raises(RuntimeError, match="escolha um perfil"):
        a10_perfis.voltar_a_de_ontem(_ctx(), {}, PonteDeMentira())

    assert alvos == []
    assert arquivo.read_bytes() == antes
