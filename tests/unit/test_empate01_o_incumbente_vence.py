"""EMPATE-01 — o desempate entre perfis deixa de ser a ordem do alfabeto.

O caso REAL, medido no disco dela em 27/07:

    ficticio03.json    name="Ficticio03"    match:any    priority 5
    ficticio03_2.json   name="Ficticio03_2"   match:any    priority 5

Os dois arquivos são idênticos fora o campo `name`. Os dois empatam na chave
de ordenação `(not e_catch_all, priority)`. E o desempate não era escolha de
ninguém:

  - `loader.load_all_profiles` entrega em `sorted(directory.glob("*.json"))`;
  - `manager.select_for_window_ex` ordenava com `sort(..., reverse=True)`, que
    é ESTÁVEL e preserva a ordem de entrada entre empatados;
  - logo, quem vencia era quem tinha o nome de ARQUIVO mais cedo no alfabeto.

Resultado: vencia o `Ficticio03`. O perfil que ela deixou ativo era o
`Ficticio03_2`. É um mecanismo direto para a queixa mais antiga desta casa — *"a
config que eu deixo nunca é respeitada"*.

O terceiro termo agora é declarado: **em empate, o incumbente continua**.

NOTA DATADA — 01/10/2026 (`D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-DELA`, item 5): o
`match any` saiu da seleção automática — ele só entra pela mão dela —, então o
empate entre dois «Sempre» não acontece mais. O desempate continua valendo entre
REGRAS de mesma prioridade, e é isso que estas réguas medem agora: os dois
gêmeos casam a mesma janela por `window_class` (`_REGRA_DO_DESKTOP`).
"""
from __future__ import annotations

import types
from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles import loader as loader_module
from hefesto_dualsense4unix.profiles.loader import save_profile
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import (
    MatchAny,
    MatchCriteria,
    Profile,
)
from hefesto_dualsense4unix.testing import FakeController

WM_DESKTOP = "firefox"
#: A regra que os gêmeos dividem (ver a nota datada no topo).
_REGRA_DO_DESKTOP = MatchCriteria(window_class=[WM_DESKTOP])


@pytest.fixture
def isolated_profiles_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "profiles"
    target.mkdir()

    def fake_profiles_dir(ensure: bool = False) -> Path:
        if ensure:
            target.mkdir(parents=True, exist_ok=True)
        return target

    monkeypatch.setattr(loader_module, "profiles_dir", fake_profiles_dir)
    return target


def _manager(ativo: str | None) -> ProfileManager:
    controller = FakeController()
    controller.connect()
    store = StateStore()
    if ativo is not None:
        store.set_active_profile(ativo)
    return ProfileManager(controller=controller, store=store)


def _semear_o_disco_dela() -> None:
    """Os dois `Ficticio03` como estão no disco: gêmeos, empatados em 5."""
    save_profile(Profile(name="Ficticio03", match=_REGRA_DO_DESKTOP, priority=5))
    save_profile(Profile(name="Ficticio03_2", match=_REGRA_DO_DESKTOP, priority=5))


class TestOCasoRealDosDoisFicticio03:
    def test_o_ativo_continua_valendo(self, isolated_profiles_dir: Path) -> None:
        """O caso medido, inteiro: ativo = Ficticio03_2, vencedor = Ficticio03_2.

        Com a cura arrancada, o vencedor é `Ficticio03` — o alfabeto.
        """
        _semear_o_disco_dela()
        escolhido = _manager("Ficticio03_2").select_for_window({"wm_class": WM_DESKTOP})

        assert escolhido is not None
        assert escolhido.name == "Ficticio03_2", (
            "o perfil que ela deixou ativo foi derrubado por um empate que "
            "ninguém escolheu: ficticio03.json vem antes de ficticio03_2.json no "
            "glob, e era só isso que decidia"
        )

    def test_o_outro_lado_do_empate_tambem_vale(
        self, isolated_profiles_dir: Path
    ) -> None:
        """Com `Ficticio03` ativo, é ele quem fica — o critério não tem lado.

        Este é o par do teste acima: se a cura fosse "o último do alfabeto" (ou
        qualquer outra reordenação cega), este ficaria vermelho.
        """
        _semear_o_disco_dela()
        escolhido = _manager("Ficticio03").select_for_window({"wm_class": WM_DESKTOP})

        assert escolhido is not None
        assert escolhido.name == "Ficticio03"

    def test_renomear_o_arquivo_nao_muda_o_vencedor(
        self, isolated_profiles_dir: Path
    ) -> None:
        """A mordida do E4 da sprint: o teste não pode estar travando o alfabeto.

        O perdedor histórico ganha um nome que vem ANTES no alfabeto. Se a
        escolha ainda fosse a ordem de arquivo, o vencedor mudaria.
        """
        save_profile(Profile(name="Ficticio03", match=_REGRA_DO_DESKTOP, priority=5))
        save_profile(Profile(name="Aaa Ficticio03_2", match=_REGRA_DO_DESKTOP, priority=5))

        escolhido = _manager("Aaa Ficticio03_2").select_for_window(
            {"wm_class": WM_DESKTOP}
        )

        assert escolhido is not None
        assert escolhido.name == "Aaa Ficticio03_2"

    def test_sem_incumbente_o_comportamento_historico_fica(
        self, isolated_profiles_dir: Path
    ) -> None:
        """Nenhum perfil ativo: nada muda — segue o primeiro da ordem de carga.

        Deliberado. O incumbente é um terceiro termo, não uma reordenação: sem
        ele não há critério novo, e inventar um mudaria comportamento já
        validado sem ninguém ter pedido.
        """
        _semear_o_disco_dela()
        escolhido = _manager(None).select_for_window({"wm_class": WM_DESKTOP})

        assert escolhido is not None
        assert escolhido.name == "Ficticio03"

    def test_incumbente_fora_do_empate_nao_muda_nada(
        self, isolated_profiles_dir: Path
    ) -> None:
        """Ativo que não é candidato não desempata coisa nenhuma."""
        _semear_o_disco_dela()
        save_profile(
            Profile(
                name="Jogo",
                match=MatchCriteria(window_class=["outra_coisa"]),
                priority=90,
            )
        )
        escolhido = _manager("Jogo").select_for_window({"wm_class": WM_DESKTOP})

        assert escolhido is not None
        assert escolhido.name == "Ficticio03"

    def test_o_incumbente_nao_fura_prioridade(
        self, isolated_profiles_dir: Path
    ) -> None:
        """O terceiro termo é TERCEIRO: só age quando os dois primeiros empatam.

        Um perfil ativo de prioridade menor NÃO segura o lugar contra um de
        prioridade maior — senão o incumbente viraria um cadeado, e a escala de
        prioridade deixaria de significar o que diz.
        """
        save_profile(Profile(name="Baixo", match=_REGRA_DO_DESKTOP, priority=5))
        save_profile(Profile(name="Alto", match=_REGRA_DO_DESKTOP, priority=80))

        escolhido = _manager("Baixo").select_for_window({"wm_class": WM_DESKTOP})

        assert escolhido is not None
        assert escolhido.name == "Alto"

    def test_o_incumbente_nao_fura_especificidade(
        self, isolated_profiles_dir: Path
    ) -> None:
        """Nem contra a regra específica (R-01), que vem antes de tudo."""
        save_profile(Profile(name="Ficticio03_2", match=MatchAny(), priority=100))
        save_profile(
            Profile(
                name="Regra do jogo",
                match=MatchCriteria(window_class=[WM_DESKTOP]),
                priority=0,
            )
        )

        escolhido = _manager("Ficticio03_2").select_for_window({"wm_class": WM_DESKTOP})

        assert escolhido is not None
        assert escolhido.name == "Regra do jogo"

    def test_desempata_por_slug_e_nao_por_string_crua(
        self, isolated_profiles_dir: Path
    ) -> None:
        """R-10: a identidade do perfil em disco é o SLUG.

        O `active_profile` do store guarda o nome de EXIBIÇÃO. Comparar string
        crua deixaria "Navegação" e "Navegacao" como perfis diferentes — a
        mesma classe de bug que já custou um arquivo sobrescrito em silêncio.
        """
        save_profile(Profile(name="Aaa", match=_REGRA_DO_DESKTOP, priority=5))
        save_profile(Profile(name="Navegação", match=_REGRA_DO_DESKTOP, priority=5))

        escolhido = _manager("Navegacao").select_for_window({"wm_class": WM_DESKTOP})

        assert escolhido is not None
        assert escolhido.name == "Navegação"


class TestOSegundoSeletorTambemSabeQuemEstaAtivo:
    """O sinal de jogo tem um seletor PRÓPRIO (`Daemon._manager_de_selecao`).

    Ele nascia com um `StateStore` novo e vazio. Curar só o seletor do
    autoswitch deixaria o caminho do sinal de jogo continuar decidindo no
    alfabeto — dois seletores, uma cura só, e a metade não curada é a que roda
    com o jogo aberto.
    """

    def test_o_seletor_de_leitura_recebe_o_store_do_daemon(self) -> None:
        from hefesto_dualsense4unix.daemon.lifecycle import Daemon

        store = StateStore()
        store.set_active_profile("Ficticio03_2")
        falso_daemon = types.SimpleNamespace(
            _profile_selector=None,
            controller=FakeController(),
            store=store,
        )

        manager = Daemon._manager_de_selecao(falso_daemon)

        assert manager.store is store
        assert manager._nome_do_incumbente() == "Ficticio03_2"


class TestOEmpateDeixaDeSerMudo:
    """E1 da sprint: hoje o empate não deixa rastro nenhum no journal."""

    def test_loga_uma_vez_e_diz_quem_ganhou(
        self, isolated_profiles_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.profiles import manager as manager_mod

        registros: list[tuple[str, dict[str, object]]] = []

        def fake_info(evento: str, **kw: object) -> None:
            registros.append((evento, kw))

        monkeypatch.setattr(manager_mod.logger, "info", fake_info)
        _semear_o_disco_dela()
        gerente = _manager("Ficticio03_2")

        for _ in range(5):
            gerente.select_for_window({"wm_class": WM_DESKTOP})

        empates = [kw for evento, kw in registros if evento == "profile_select_empate_resolvido"]
        assert len(empates) == 1, (
            "a seleção roda a 2 Hz e o empate dela é permanente — sem dedup "
            "isto viraria milhares de linhas por hora no journal"
        )
        assert empates[0]["vencedor"] == "Ficticio03_2"
        assert empates[0]["empatados"] == ["Ficticio03", "Ficticio03_2"]
