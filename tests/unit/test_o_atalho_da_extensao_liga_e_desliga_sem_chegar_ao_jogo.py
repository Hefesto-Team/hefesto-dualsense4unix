from __future__ import annotations

import asyncio
import json
import pathlib
import time
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import ativacao_de_botao as ab
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.subsystems import gamepad
from hefesto_dualsense4unix.daemon.subsystems.hotkey import start_hotkey_manager
from hefesto_dualsense4unix.integrations import hotkey_daemon
from hefesto_dualsense4unix.mods import manifesto as mf
from hefesto_dualsense4unix.mods import opcoes
from hefesto_dualsense4unix.mods.instalador import (
    Entrada,
    Lugares,
    gravar_registro,
    manifesto_instalado,
)
from hefesto_dualsense4unix.mods.supervisor import Supervisor

P1 = "aabbcc000001"
P2 = "aabbcc000002"
TIQUE = 1 / 60
MOD = "autoclique"
LIGADA = {"id": "ligada", "rotulo": "Ligada", "tipo": "ligado", "padrao": True}  # (noqa-acento)
ATALHO = {"id": "atalho", "rotulo": "Ligar e desligar com", "tipo": "atalho",
          "padrao": {"botoes": ["create"], "gesto": "Aperto longo"},  # (noqa-acento)
          "gestos": ["Aperto longo", "Aperto curto"], "so_o_longo": ["ps"]}


def _instalar(lar: Lugares, mod_id: str = MOD, *, ligada_em: str = "2026-12-08T10:00:00",
              atalho: dict | None = None) -> None:
    pasta = lar.codigo / mod_id
    pasta.mkdir(parents=True)
    corpo = {"id": mod_id, "nome": mod_id.capitalize(), "api": ">=1,<3",
             "versao": "0.1",  # (noqa-acento)
             "licenca": "MIT", "tipos": ["tema"], "tema": {},
             "permissoes": ["publicar:acessorios.estado"],  # (noqa-acento)
             "opcoes": [LIGADA, {**ATALHO, **(atalho or {})}], "chave": "ligada"}  # (noqa-acento)
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    registro = {}
    if lar.registro.is_file():
        from hefesto_dualsense4unix.mods.instalador import ler_registro

        registro = ler_registro(lar.registro)
    registro[mod_id] = Entrada(id=mod_id, nome=mod_id, versao="0.1", origem="local",
                               endereco=str(pasta), ligada=True, ligada_em=ligada_em)
    gravar_registro(lar.registro, registro)


@pytest.fixture
def lar(tmp_path: pathlib.Path) -> Lugares:
    return Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                   registro=tmp_path / "config" / "mods.json",
                   estado=tmp_path / "run" / "mods-estado.json")


class _Servico:

    def __init__(self, lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
        async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
            return {"status": "ok"}

        self.sup = Supervisor(EventBus(), escritor=escritor, o_jogo_escreve=lambda u, c: False,
                              uniq_do_posto=lambda: P1, lugares=lar,
                              porta=lar.registro.parent / "mods.sock",
                              procurar_bwrap=False, procurar_proxy_dbus=False)
        self.paradas: list[str] = []
        monkeypatch.setattr(self.sup.porta, "parar_tudo",
                            lambda mod: self.paradas.append(mod) or True)
        self.daemon = SimpleNamespace(store=SimpleNamespace(), _mods_supervisor=self.sup,
                                      _native_mode=False, _maquina=None,
                                      config=SimpleNamespace(ps_button_action="steam"))
        start_hotkey_manager(self.daemon)
        self.gerente: hotkey_daemon.HotkeyManager = self.daemon._hotkey_manager
        self.t = 0.0
        monkeypatch.setattr(gamepad, "_agora", lambda: self.t)
        self.lar = lar

    def esperar_os_atalhos(self, quantos: int = 1) -> None:
        prazo = time.monotonic() + 5.0
        while time.monotonic() < prazo:
            self.sup._vigia_dos_atalhos.conferida_em = float("-inf")
            if len(self.sup.atalhos_de_agora()) == quantos:
                self.gerente.atalhos_das_extensoes()
                return
            time.sleep(0.02)
        raise AssertionError(f"os atalhos não montaram: {self.sup.atalhos_de_agora()}")

    def tique(self, de: str, botoes: set[str]) -> frozenset[str]:
        cru = frozenset(botoes)
        self.gerente.observe(cru, now=self.t, de=de)
        if not ab.alguma(self.daemon.store):
            return cru
        return gamepad.ativar_o_botao(self.daemon.store, de, cru, 0, 0, frozenset())[0]

    async def apertar(self, de: str, botao: str, s: float, depois_s: float = 0.2) -> list[bool]:
        chegou = [botao in self.tique(de, set())]
        self.t += TIQUE
        inicio = self.t
        while self.t - inicio < s - 1e-9:
            chegou.append(botao in self.tique(de, {botao}))
            self.t += TIQUE
        fim = self.t + depois_s
        while self.t < fim:
            chegou.append(botao in self.tique(de, set()))
            self.t += TIQUE
        for _ in range(50):
            tarefas = set(self.gerente._tarefas)
            if not tarefas:
                break
            await asyncio.wait(tarefas, timeout=2.0)
        return chegou

    def chave(self) -> bool:
        manifesto = manifesto_instalado(MOD, lugares=self.lar)
        return opcoes.ler(manifesto, self.lar)["ligada"] is True


def test_as_palavras_do_gesto_sao_as_do_manifesto() -> None:
    assert (ab.APERTO_LONGO, ab.APERTO_CURTO) == mf.GESTOS_DO_ATALHO
    assert (hotkey_daemon.APERTO_LONGO, hotkey_daemon.APERTO_CURTO) == mf.GESTOS_DO_ATALHO


def test_o_create_segurado_no_p2_desliga_e_liga_a_chave_sem_chegar_ao_jogo(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    _instalar(lar)
    servico = _Servico(lar, monkeypatch)
    servico.esperar_os_atalhos()

    async def corrida() -> tuple[list[bool], bool, list[bool], bool]:
        servico.tique(P1, set())
        primeira = await servico.apertar(P2, "create", 0.8)
        depois_da_primeira = servico.chave()
        segunda = await servico.apertar(P2, "create", 0.8)
        return primeira, depois_da_primeira, segunda, servico.chave()

    primeira, depois_da_primeira, segunda, depois_da_segunda = asyncio.run(corrida())
    assert depois_da_primeira is False, "o Create segurado não desligou a chave"
    assert servico.paradas == [MOD], "o desligar não mandou o para"
    assert depois_da_segunda is True, "o Create segurado de novo não ligou a chave"
    assert not any(primeira) and not any(segunda), "o Create segurado chegou ao pad virtual"


def test_o_create_tocado_curto_chega_ao_pad_como_um_toque_atrasado(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    _instalar(lar)
    servico = _Servico(lar, monkeypatch)
    servico.esperar_os_atalhos()
    chegou = asyncio.run(servico.apertar(P2, "create", 0.2))
    segurado = round(0.2 / TIQUE)
    assert not any(chegou[: 1 + segurado]), "o toque chegou antes da soltura"
    assert any(chegou[1 + segurado:]), "o toque curto não chegou ao pad virtual"
    assert sum(chegou) * TIQUE <= ab.PULSO_S + TIQUE, "o toque virou um aperto longo no jogo"
    assert servico.chave() is True and servico.paradas == []


def test_no_modo_nativo_o_atalho_e_ouvido_e_nada_muda(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    _instalar(lar)
    servico = _Servico(lar, monkeypatch)
    servico.esperar_os_atalhos()
    servico.daemon._native_mode = True
    asyncio.run(servico.apertar(P2, "create", 0.8))
    assert servico.chave() is True and servico.paradas == []


def test_o_ps_segurado_ate_a_saida_deixa_a_extensao_desligada(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    _instalar(lar, atalho={"padrao": {"botoes": ["ps"], "gesto": "Aperto longo"}})  # (noqa-acento)
    servico = _Servico(lar, monkeypatch)
    manifesto = manifesto_instalado(MOD, lugares=lar)
    opcoes.guardar(manifesto, "ligada", False, lar)
    servico.esperar_os_atalhos()
    suspensos: list[bool] = []
    servico.daemon.set_emulation_suppressed = lambda *a, **k: suspensos.append(True)

    async def corrida() -> tuple[bool, list[str], bool]:
        await servico.apertar(P2, "ps", 2.5)
        depois_da_saida, paradas = servico.chave(), list(servico.paradas)
        await servico.apertar(P2, "ps", 1.0)
        return depois_da_saida, paradas, servico.chave()

    depois_da_saida, paradas, depois_de_1_s = asyncio.run(corrida())
    assert suspensos == [True], "a saída não suspendeu"
    assert depois_da_saida is False and paradas == [MOD], (
        "a saída de emergência deixou ligada a extensão que o atalho ligou no mesmo aperto")
    assert depois_de_1_s is True, "o PS de 1 s não ligou a chave"


def test_dois_atalhos_no_mesmo_botao_vale_o_da_ligada_primeiro(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    _instalar(lar, MOD, ligada_em="2026-12-08T11:00:00")
    _instalar(lar, "zeta", ligada_em="2026-12-08T10:00:00")
    servico = _Servico(lar, monkeypatch)
    servico.esperar_os_atalhos()
    assert dict(servico.sup.atalhos_de_agora()) == {("create", "Aperto longo"): "zeta"}


def test_o_atalho_regravado_vale_sem_religar(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    _instalar(lar)
    servico = _Servico(lar, monkeypatch)
    servico.esperar_os_atalhos()
    manifesto = manifesto_instalado(MOD, lugares=lar)
    opcoes.guardar(manifesto, "atalho", {"botoes": ["l1"], "gesto": "Aperto curto"}, lar)
    prazo = time.monotonic() + 5.0
    while time.monotonic() < prazo:
        servico.sup._vigia_dos_atalhos.conferida_em = float("-inf")
        if dict(servico.sup.atalhos_de_agora()) == {("l1", "Aperto curto"): MOD}:
            break
        time.sleep(0.02)
    assert dict(servico.sup.atalhos_de_agora()) == {("l1", "Aperto curto"): MOD}


def _par(atalhos: dict[tuple[str, str], str]) -> tuple[Any, hotkey_daemon.HotkeyManager, list]:
    store = SimpleNamespace()
    ab.definir_os_atalhos(store, atalhos)
    feitos: list[tuple[str, float]] = []
    tempo = [0.0]
    gerente = hotkey_daemon.HotkeyManager(
        on_next=lambda: None, atalhos_das_extensoes=lambda: atalhos,
        on_atalho_da_extensao=lambda de, mod, **_k: feitos.append((mod, tempo[0])),
        prazo_do_longo_s=lambda de: ab.longo_s_de(store, de))
    return store, gerente, feitos


def _correr(maos: list[set[str]], atalhos: dict[tuple[str, str], str],
            espaco: str = "") -> tuple[list[frozenset[str]], list[str]]:
    store, gerente, feitos = _par(atalhos)
    jogo = []
    for i, mao in enumerate([set(), *maos, *([set()] * 12)]):
        t = i * TIQUE
        gerente.observe(frozenset(mao), now=t, de=P2)
        jogo.append(ab.traduzir(store, P2, frozenset(mao), 0, 0, t, espaco=espaco)[0])
    return jogo, [m for m, _ in feitos]


def _ticks(s: float) -> int:
    return round(s / TIQUE)


@pytest.mark.parametrize(("nome", "tiques", "atalho_feito", "ao_jogo"), [
    ("segurado sozinho", [{"create"}] * _ticks(0.8), ["a"], set()),
    ("tocado", [{"create"}] * _ticks(0.2), [], {"create"}),
    ("outro botão no meio",
     [{"create"}] * 10 + [{"create", "cross"}] * 30, [], {"create", "cross"}),
    ("chega apertado (sem tique solto antes)", None, [], {"create"}),
    ("o Cross solto e de volta no meio",
     [{"cross"}] * 3 + [{"cross", "create"}] * 8 + [{"create"}] * 3
     + [{"cross", "create"}] * 40, [], {"create", "cross"}),
    ("dois atalhos, o segundo no meio do primeiro",
     [{"create"}] * 10 + [{"create", "l1"}] * 40, [], {"create", "l1"}),
    ("o segundo atalho com o primeiro já disparado",
     [{"l1"}] * 40 + [{"l1", "create"}] * 40, ["b"], {"create"}),
])
def test_cada_aperto_ou_faz_o_atalho_ou_chega_ao_jogo(nome, tiques, atalho_feito, ao_jogo):
    atalhos = {("create", "Aperto longo"): "a", ("l1", "Aperto longo"): "b"}  # (noqa-acento)
    if tiques is None:
        store, gerente, feitos = _par(atalhos)
        jogo = []
        for i in range(_ticks(1.0)):
            gerente.observe(frozenset({"create"}), now=i * TIQUE, de=P2)
            jogo.append(ab.traduzir(store, P2, frozenset({"create"}), 0, 0, i * TIQUE)[0])
        feito = [m for m, _ in feitos]
        assert all("create" in j for j in jogo), f"{nome}: o aperto que chega apertado é do jogo"
    else:
        jogo, feito = _correr(tiques, atalhos)
    assert feito == atalho_feito, f"{nome}: {feito}"
    chegaram = set().union(*jogo) & {"create", "l1", "cross"}
    assert chegaram == ao_jogo, f"{nome}: chegou ao jogo {chegaram}"


def test_o_botao_do_atalho_cancelado_chega_segurado_desde_o_outro():
    jogo, feito = _correr([{"create"}] * 10 + [{"create", "cross"}] * 30,
                          {("create", "Aperto longo"): "a"})  # (noqa-acento)
    assert feito == []
    assert not any("create" in j for j in jogo[:11]), "o Create chegou antes do Cross"
    assert all("create" in j for j in jogo[11:41]), "o Create cancelado não chegou segurado"


def test_a_tabela_do_computador_tambem_cala_o_botao_do_atalho(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import mouse

    store = SimpleNamespace()
    ab.definir_os_atalhos(store, {("create", "Aperto longo"): "a"})  # (noqa-acento)
    agora = [0.0]
    monkeypatch.setattr(mouse, "_agora", lambda: agora[0])
    assert ab.alguma(store), "a tabela pula o modo quando nada o liga"

    def correr(segurado: int) -> list[bool]:
        saida = []
        for mao in [set(), *[{"create"}] * segurado, *[set()] * 10]:
            saida.append("create" in mouse._com_o_modo(store, P1, frozenset(mao), 0, 0)[0])
            agora[0] += TIQUE
        return saida

    assert not any(correr(_ticks(0.8))), "o Create segurado chegou à tabela"
    tocado = correr(_ticks(0.2))
    assert any(tocado) and not any(tocado[: 1 + _ticks(0.2)]), "o toque não chegou depois"
