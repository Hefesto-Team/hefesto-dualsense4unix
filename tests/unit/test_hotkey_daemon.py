from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from hefesto_dualsense4unix.core.ativacao_de_botao import FAIXA_DO_LONGO_MS
from hefesto_dualsense4unix.daemon.subsystems.gamepad import sem_o_gesto_do_ps
from hefesto_dualsense4unix.integrations.hotkey_daemon import (
    DEFAULT_BUFFER_MS,
    HotkeyConfig,
    HotkeyManager,
    quem_faz_o_gesto,
)

UM = "aabbcc000001"
OUTRO = "aabbcc000002"


def test_combo_nao_dispara_antes_do_buffer():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("next"))

    assert mgr.observe(["ps", "dpad_up"], now=0.0) is None
    assert fired == []

    assert mgr.observe(["ps", "dpad_up"], now=0.1) is None
    assert fired == []


def test_combo_dispara_apos_buffer():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("next"))

    mgr.observe(["ps", "dpad_up"], now=0.0)
    result = mgr.observe(["ps", "dpad_up"], now=0.2)
    assert result == "next"
    assert fired == ["next"]


def test_combo_so_dispara_uma_vez_enquanto_segurado():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"))
    mgr.observe(["ps", "dpad_up"], now=0.0)
    mgr.observe(["ps", "dpad_up"], now=0.2)
    mgr.observe(["ps", "dpad_up"], now=0.3)
    mgr.observe(["ps", "dpad_up"], now=0.5)
    assert fired == ["n"]


def test_combo_pode_redisparar_apos_release():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"))
    mgr.observe(["ps", "dpad_up"], now=0.0)
    mgr.observe(["ps", "dpad_up"], now=0.2)
    mgr.observe([], now=0.25)
    mgr.observe(["ps", "dpad_up"], now=0.3)
    mgr.observe(["ps", "dpad_up"], now=0.5)
    assert fired == ["n", "n"]


def test_combo_prev_separado():
    hits = {"next": 0, "prev": 0}
    mgr = HotkeyManager(
        on_next=lambda: hits.__setitem__("next", hits["next"] + 1),
        on_prev=lambda: hits.__setitem__("prev", hits["prev"] + 1),
    )
    mgr.observe(["ps", "dpad_down"], now=0.0)
    mgr.observe(["ps", "dpad_down"], now=0.2)
    assert hits == {"next": 0, "prev": 1}


def test_botao_solo_nao_dispara():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"))
    for t in (0.0, 0.1, 0.2, 0.3):
        mgr.observe(["ps"], now=t)
    assert fired == []


def _ao_jogo(mgr: HotkeyManager | None, botoes: frozenset[str]) -> frozenset[str]:
    return sem_o_gesto_do_ps(SimpleNamespace(_hotkey_manager=mgr), UM, botoes)


def test_sem_gerente_de_atalhos_o_jogo_recebe_tudo():
    botoes = frozenset({"ps", "dpad_up"})
    assert _ao_jogo(None, botoes) is botoes


def test_o_combo_cala_o_direcional_e_deixa_o_ps():
    assert _ao_jogo(HotkeyManager(), frozenset({"ps", "dpad_up"})) == {"ps"}


def test_botao_solo_chega_ao_jogo_intacto():
    botoes = frozenset({"cross"})
    assert _ao_jogo(HotkeyManager(), botoes) is botoes


def test_passthrough_in_emulation_entrega_o_combo_ao_jogo():
    mgr = HotkeyManager(config=HotkeyConfig(passthrough_in_emulation=True))
    assert _ao_jogo(mgr, frozenset({"ps", "dpad_up"})) == {"ps", "dpad_up"}


def test_config_customizado():
    mgr = HotkeyManager(
        config=HotkeyConfig(buffer_ms=50, next_profile=("l1", "r1"))
    )
    fired = []
    mgr.on_next = lambda: fired.append("n")
    mgr.observe(["l1", "r1"], now=0.0)
    mgr.observe(["l1", "r1"], now=0.08)
    assert fired == ["n"]


def test_default_buffer_configuracao():
    assert DEFAULT_BUFFER_MS == 150
    cfg = HotkeyConfig()
    assert cfg.buffer_ms == 150


def test_o_ps_de_um_e_o_r3_de_outro_nao_sao_um_combo():
    fired = []
    mgr = HotkeyManager(on_next_bridge=lambda: fired.append("ponte"))
    for t in (0.0, 0.2, 0.4):
        mgr.observe(["ps"], now=t, de=UM)
        mgr.observe(["r3"], now=t, de=OUTRO)
    assert fired == []


def test_o_mesmo_combo_em_dois_controles_dispara_nos_dois():
    fired = []
    mgr = HotkeyManager(on_next_bridge=lambda: fired.append(quem_faz_o_gesto()))
    for t in (0.0, 0.2, 0.4):
        mgr.observe(["ps", "r3"], now=t, de=UM)
        mgr.observe(["ps", "r3"], now=t, de=OUTRO)
    assert fired == [UM, OUTRO]


def test_o_ato_sabe_de_quem_e_o_gesto_e_fora_dele_ninguem():
    vistos = []
    mgr = HotkeyManager(on_ps_solo=lambda: vistos.append(quem_faz_o_gesto()))
    mgr.observe(["ps"], now=0.0, de=OUTRO)
    mgr.observe([], now=0.1, de=OUTRO)
    assert vistos == [OUTRO]
    assert quem_faz_o_gesto() is None


def test_o_ato_que_e_tarefa_leva_o_controle_que_fez_o_gesto():
    vistos = []

    async def _ato():
        await asyncio.sleep(0)
        vistos.append(quem_faz_o_gesto())

    async def _laco():
        mgr = HotkeyManager(on_next_mask=_ato)
        mgr.observe(["ps", "l3"], now=0.0, de=OUTRO)
        mgr.observe(["ps", "l3"], now=0.2, de=OUTRO)
        mgr.observe(["ps"], now=0.2, de=UM)
        for _ in range(3):
            await asyncio.sleep(0)

    asyncio.run(_laco())
    assert vistos == [OUTRO]


def test_o_aperto_de_quem_saiu_e_esquecido():
    fired = []
    mgr = HotkeyManager(on_ps_solo=lambda: fired.append("ps_solo"))
    mgr.observe(["ps"], now=0.0, de=OUTRO)
    mgr.soltar_quem_saiu([UM])
    mgr.observe([], now=0.1, de=OUTRO)
    assert fired == []


def test_sem_de_o_aperto_e_o_de_sempre():
    fired = []
    mgr = HotkeyManager(on_next_bridge=lambda: fired.append(quem_faz_o_gesto()))
    mgr.observe(["ps", "r3"], now=0.0)
    mgr.observe(["ps", "r3"], now=0.2)
    assert fired == [None]


def _o_toque(mgr: HotkeyManager, botao: str, *, ps_antes: float, toque_ms: int, de: str = UM,
             passo: float = 0.02) -> float:
    t = 0.0
    while t < ps_antes:
        mgr.observe(["ps"], now=t, de=de)
        t += passo
    fim = t + toque_ms / 1000
    while t < fim - 1e-9:
        mgr.observe(["ps", botao], now=t, de=de)
        t += passo
    mgr.observe(["ps"], now=t, de=de)
    mgr.observe([], now=t + passo, de=de)
    return t


@pytest.mark.parametrize("toque_ms", [20, 60, 100, 140])
def test_o_toque_curto_com_o_ps_segurado_troca(toque_ms):
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"), on_ps_solo=lambda: fired.append("solo"))
    _o_toque(mgr, "dpad_up", ps_antes=0.4, toque_ms=toque_ms)
    assert fired == ["n"], f"toque de {toque_ms} ms com o PS segurado: {fired}"


def test_o_toque_curto_com_o_ps_segurado_dispara_so_uma_vez_e_o_ps_nao_abre_a_steam():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"), on_ps_solo=lambda: fired.append("solo"))
    _o_toque(mgr, "dpad_up", ps_antes=0.4, toque_ms=140)
    assert fired == ["n"]


@pytest.mark.parametrize("toque_ms", [20, 60, 100, 140])
def test_os_dois_que_chegam_juntos_seguem_amortecidos(toque_ms):
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"))
    _o_toque(mgr, "dpad_up", ps_antes=0.0, toque_ms=toque_ms)
    assert fired == [], f"os dois juntos por {toque_ms} ms dispararam: {fired}"


def test_o_ps_segurado_por_menos_que_o_buffer_ainda_amortece():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"))
    _o_toque(mgr, "dpad_up", ps_antes=0.1, toque_ms=60)
    assert fired == []


def test_o_ps_de_um_controle_nao_adianta_o_acorde_de_outro():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append(quem_faz_o_gesto()))
    for t in (0.0, 0.2, 0.4):
        mgr.observe(["ps"], now=t, de=UM)
    mgr.observe(["dpad_up"], now=0.4, de=OUTRO)
    mgr.observe(["ps", "dpad_up"], now=0.42, de=OUTRO)
    mgr.observe([], now=0.46, de=OUTRO)
    assert fired == []


def test_o_toque_curto_troca_nos_dois_controles_cada_um_com_o_seu_ps():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append(quem_faz_o_gesto()))
    for de in (UM, OUTRO):
        _o_toque(mgr, "dpad_up", ps_antes=0.4, toque_ms=60, de=de)
    assert fired == [UM, OUTRO]


TERCEIRO = "aabbcc000003"
QUARTO = "aabbcc000004"
TIQUE = 1 / 60


class _Saidas:
    def __init__(self) -> None:
        self.de: list[str | None] = []
        self.solos = 0

    def saida(self) -> None:
        self.de.append(quem_faz_o_gesto())

    def solo(self) -> None:
        self.solos += 1


def _gerente(saidas: _Saidas, **campos) -> HotkeyManager:
    return HotkeyManager(on_saida=saidas.saida, on_ps_solo=saidas.solo, on_next=lambda: None,
                         on_next_bridge=lambda: None, on_modo_jogo=lambda: None, **campos)


def _segurar(mgr: HotkeyManager, s: float, *, de: str = UM, t: float = 0.0,
             solto_antes: bool = True, parceiro: tuple[str, float, float] | None = None,
             ) -> tuple[float, list[str | None]]:
    if solto_antes:
        mgr.observe([], now=t, de=de)
        t += TIQUE
    inicio, eventos = t, []
    while t - inicio < s - 1e-9:
        botoes = ["ps"]
        if parceiro is not None and parceiro[1] <= t - inicio < parceiro[2]:
            botoes.append(parceiro[0])
        eventos.append(mgr.observe(botoes, now=t, de=de))
        t += TIQUE
    mgr.observe([], now=t, de=de)
    return t, eventos


@pytest.mark.parametrize("segura_s", [2.05, 3.0, 4.9])
@pytest.mark.parametrize("teto_ms", [700, 0], ids=["teto-de-fabrica", "teto-zero"])
def test_o_ps_solto_entre_2_s_e_o_desligar_do_radio_sai_uma_vez_e_nao_abre_a_steam(
        teto_ms, segura_s):
    saidas = _Saidas()
    mgr = _gerente(saidas, config=HotkeyConfig(ps_toque_curto_teto_ms=teto_ms))
    _, eventos = _segurar(mgr, segura_s)
    assert "ps_saida" not in eventos, "a saída disparou com o PS ainda apertado"
    assert saidas.de == [UM], saidas.de
    assert saidas.solos == 0, "a soltura da saída abriu a Steam"


def test_o_ps_segurado_ate_o_radio_desligar_o_controle_nao_pausa():
    saidas = _Saidas()
    mgr = _gerente(saidas)
    mgr.observe([], now=0.0, de=UM)
    t = TIQUE
    while t < 5.06:
        assert mgr.observe(["ps"], now=t, de=UM) != "ps_saida", t
        t += TIQUE
    mgr.soltar_quem_saiu([])
    assert saidas.de == [], "o controle que se desligou pausou o mouse e o teclado"
    _segurar(mgr, 5.06, t=10.0)
    assert saidas.de == [], "a soltura depois do desligar pausou"


@pytest.mark.parametrize(("segura_s", "solos"), [(0.3, 1), (0.72, 0), (1.2, 0), (1.9, 0)])
def test_as_faixas_vizinhas_do_ps_seguem_como_eram(segura_s, solos):
    saidas = _Saidas()
    mgr = _gerente(saidas, config=HotkeyConfig(ps_toque_curto_teto_ms=700))
    _segurar(mgr, segura_s)
    assert (saidas.de, saidas.solos) == ([], solos)


@pytest.mark.parametrize("parceiro", ["dpad_up", "r3", "options", "cross"])
def test_o_acorde_ou_outro_botao_no_mesmo_aperto_cancela_a_saida(parceiro):
    saidas = _Saidas()
    mgr = _gerente(saidas)
    _segurar(mgr, 3.0, parceiro=(parceiro, 0.4, 0.8))
    assert saidas.de == [], f"PS + {parceiro} e o PS segurado: {saidas.de}"
    _segurar(mgr, 2.2, t=10.0)
    assert saidas.de == [UM], "o aperto seguinte, sozinho, não saiu"


def test_o_ps_que_chega_apertado_nao_sai_ate_ser_visto_solto():
    saidas = _Saidas()
    mgr = _gerente(saidas)
    t, _ = _segurar(mgr, 3.0, solto_antes=False)
    assert saidas.de == [], "o PS que já chegou apertado saiu"
    _segurar(mgr, 2.2, t=t + TIQUE)
    assert saidas.de == [UM]


def test_a_mao_que_nao_veio_de_leitura_nao_arma_a_saida():
    saidas = _Saidas()
    mgr = _gerente(saidas)
    mgr.observe([], now=0.0, de=UM, lido=False)
    _segurar(mgr, 3.0, t=TIQUE, solto_antes=False)
    assert saidas.de == []
    mgr.observe([], now=5.0, de=UM)
    mgr.soltar_quem_saiu([])
    _segurar(mgr, 3.0, t=6.0, solto_antes=False)
    assert saidas.de == [], "o controle que voltou com o PS apertado saiu"


def test_o_toque_com_o_ps_travado_nao_dispara_a_saida():
    saidas = _Saidas()
    mgr = _gerente(saidas, ps_travado_de=lambda _de: 3000)
    t, _ = _segurar(mgr, 0.1)
    while t < 4.0:
        t += TIQUE
        mgr.observe([], now=t, de=UM)
    assert saidas.de == []
    assert saidas.solos == 1, "a janela fechou sem o PS sozinho"


def test_cada_controle_tem_o_proprio_prazo_e_o_ato_sabe_de_quem_e():
    saidas = _Saidas()
    mgr = _gerente(saidas)
    quatro = (UM, OUTRO, TERCEIRO, QUARTO)
    for de in quatro:
        mgr.observe([], now=0.0, de=de)
    t = TIQUE
    while t < 1.2:
        for de in (UM, OUTRO):
            mgr.observe(["ps"], now=t, de=de)
        t += TIQUE
    for de in (UM, OUTRO):
        mgr.observe([], now=t, de=de)
    assert saidas.de == []
    inicio = t + TIQUE
    t = inicio
    while t - inicio < 2.2:
        for de in quatro:
            mgr.observe(["ps"], now=t, de=de)
        t += TIQUE
    for de in quatro:
        mgr.observe([], now=t, de=de)
    assert saidas.de == list(quatro), saidas.de


def test_os_tempos_do_ps_se_cobram_entre_si():
    from hefesto_dualsense4unix.integrations.hotkey_daemon import (
        DEFAULT_PS_SAIDA_MS,
        DEFAULT_PS_TOQUE_CURTO_TETO_MS,
        PS_DESLIGA_PELO_RADIO_MS,
    )

    prazo = HotkeyConfig().ps_saida_ms
    assert prazo == DEFAULT_PS_SAIDA_MS
    assert DEFAULT_PS_TOQUE_CURTO_TETO_MS < prazo <= PS_DESLIGA_PELO_RADIO_MS - 2000
    for longo_ms in FAIXA_DO_LONGO_MS:
        mgr = HotkeyManager(prazo_do_longo_s=lambda _de, ms=longo_ms: ms / 1000)
        no_ps = mgr.prazo_do_atalho_s("ps", UM) * 1000
        assert DEFAULT_PS_TOQUE_CURTO_TETO_MS <= no_ps < prazo, (longo_ms, no_ps)


def test_o_prazo_zero_desliga_a_saida():
    saidas = _Saidas()
    mgr = _gerente(saidas, config=HotkeyConfig(ps_saida_ms=0))
    _segurar(mgr, 3.0)
    assert saidas.de == []


LONGO = "Aperto longo"
CURTO = "Aperto curto"


class _Gestos:

    def __init__(self) -> None:
        self.feitos: list[tuple[str, str | None, str, bool]] = []

    def saida(self) -> None:
        self.feitos.append(("saida", quem_faz_o_gesto(), "", False))

    def solo(self) -> None:
        self.feitos.append(("steam", quem_faz_o_gesto(), "", False))

    def atalho(self, de: str | None, mod: str, *, so_desligar: bool = False) -> None:
        self.feitos.append(("atalho", de, mod, so_desligar))

    def de(self, ato: str) -> list[tuple[str, str | None, str, bool]]:
        return [f for f in self.feitos if f[0] == ato]


def _com_atalho(gestos: _Gestos, mapa: dict | None = None, *, longo_s: float = 0.5,
                **campos) -> HotkeyManager:
    atalhos = {("ps", LONGO): "autoclique"} if mapa is None else mapa
    return HotkeyManager(
        on_saida=gestos.saida, on_ps_solo=gestos.solo, on_next=lambda: None,
        atalhos_das_extensoes=lambda: atalhos, on_atalho_da_extensao=gestos.atalho,
        prazo_do_longo_s=lambda _de: longo_s, **campos)


def _apertar(mgr: HotkeyManager, botao: str, s: float, *, de: str = UM, t: float = 0.0,
             solto_antes: bool = True, parceiro: tuple[str, float, float] | None = None,
             ) -> tuple[float, dict[str, float]]:
    if solto_antes:
        mgr.observe([], now=t, de=de)
        t += TIQUE
    inicio, quando = t, {}
    while t - inicio < s - 1e-9:
        botoes = [botao]
        if parceiro is not None and parceiro[1] <= t - inicio < parceiro[2]:
            botoes.append(parceiro[0])
        evento = mgr.observe(botoes, now=t, de=de)
        if evento:
            quando.setdefault(evento, t - inicio)
        t += TIQUE
    evento = mgr.observe([], now=t, de=de)
    if evento:
        quando.setdefault(evento, t - inicio)
    return t, quando


@pytest.mark.parametrize(("longo_s", "prazo_s"), [(0.5, 0.7), (0.8, 0.8)])
def test_o_ps_segurado_dispara_o_atalho_uma_vez_no_prazo_e_nao_abre_a_steam(longo_s, prazo_s):
    gestos = _Gestos()
    mgr = _com_atalho(gestos, longo_s=longo_s)
    _, quando = _apertar(mgr, "ps", 1.0)
    assert gestos.de("atalho") == [("atalho", UM, "autoclique", False)], gestos.feitos
    assert prazo_s <= quando["atalho_da_extensao"] < prazo_s + TIQUE + 1e-9, quando
    assert gestos.de("steam") == [] and gestos.de("saida") == [], gestos.feitos


def test_o_toque_curto_do_ps_segue_abrindo_a_steam_com_o_atalho_gravado():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 0.3)
    assert [f[0] for f in gestos.feitos] == ["steam"]


def test_a_saida_vence_o_atalho_do_mesmo_aperto_e_a_extensao_termina_desligada():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 2.5)
    assert gestos.feitos == [
        ("atalho", UM, "autoclique", False),
        ("saida", UM, "", False),
        ("atalho", UM, "autoclique", True),
    ], gestos.feitos


def test_sem_atalho_disparado_a_saida_nao_mexe_na_extensao():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 2.5, parceiro=("cross", 0.2, 0.3))
    assert gestos.feitos == [], "o outro botão cancela o atalho e a saída do aperto"
    gestos = _Gestos()
    mgr = _com_atalho(gestos, mapa={("create", LONGO): "autoclique"})
    _apertar(mgr, "ps", 2.5)
    assert gestos.feitos == [("saida", UM, "", False)], gestos.feitos


@pytest.mark.parametrize("parceiro", ["cross", "dpad_up", "r3"])
def test_outro_botao_ou_o_acorde_no_mesmo_aperto_cancela_o_atalho(parceiro):
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 1.2, parceiro=(parceiro, 0.2, 0.4))
    assert gestos.de("atalho") == [], f"PS + {parceiro}: {gestos.feitos}"
    _apertar(mgr, "ps", 1.0, t=5.0)
    assert len(gestos.de("atalho")) == 1, "o aperto seguinte, sozinho, não disparou"


def test_o_ps_que_chega_apertado_nao_dispara_o_atalho_ate_ser_visto_solto():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    t, _ = _apertar(mgr, "ps", 1.2, solto_antes=False)
    assert gestos.feitos == []
    _apertar(mgr, "ps", 1.0, t=t + TIQUE)
    assert len(gestos.de("atalho")) == 1


def test_a_mao_que_nao_veio_de_leitura_nao_arma_o_atalho():
    gestos = _Gestos()
    mgr = _com_atalho(gestos, mapa={("create", LONGO): "autoclique"})
    mgr.observe([], now=0.0, de=UM, lido=False)
    _apertar(mgr, "create", 1.0, t=TIQUE, solto_antes=False)
    assert gestos.feitos == []


def test_quatro_controles_cada_um_com_o_proprio_aperto_do_atalho():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    quatro = (UM, OUTRO, TERCEIRO, QUARTO)
    for de in quatro:
        mgr.observe([], now=0.0, de=de)
    t = TIQUE
    while t < 0.6:
        for de in (UM, OUTRO):
            mgr.observe(["ps"], now=t, de=de)
        t += TIQUE
    for de in (UM, OUTRO):
        mgr.observe([], now=t, de=de)
    assert gestos.de("atalho") == [], "600 ms em dois controles somaram"
    gestos.feitos.clear()
    inicio = t = t + TIQUE
    while t - inicio < 1.0:
        for de in quatro:
            mgr.observe(["ps"], now=t, de=de)
        t += TIQUE
    for de in quatro:
        mgr.observe([], now=t, de=de)
    assert [f[1] for f in gestos.de("atalho")] == list(quatro), gestos.feitos
    assert gestos.de("steam") == []


def test_o_atalho_noutro_botao_dispara_no_longo_e_no_curto():
    gestos = _Gestos()
    mgr = _com_atalho(gestos, mapa={("create", LONGO): "a", ("l2", CURTO): "b"})
    _, quando = _apertar(mgr, "create", 0.8)
    assert gestos.de("atalho") == [("atalho", UM, "a", False)]
    assert 0.5 <= quando["atalho_da_extensao"] < 0.5 + TIQUE + 1e-9
    _, quando = _apertar(mgr, "l2_btn", 0.2, t=2.0)
    assert gestos.de("atalho")[1:] == [("atalho", UM, "b", False)]
    assert quando["atalho_da_extensao"] >= 0.2 - 1e-9, "o curto disparou antes da soltura"
    _apertar(mgr, "l2_btn", 0.8, t=4.0)
    assert len(gestos.de("atalho")) == 2, "o curto segurado além do prazo disparou"


def test_o_ps_so_aceita_o_aperto_longo():
    gestos = _Gestos()
    mgr = _com_atalho(gestos, mapa={("ps", CURTO): "a"})
    _apertar(mgr, "ps", 0.3)
    assert [f[0] for f in gestos.feitos] == ["steam"]


def test_o_botao_que_solta_e_volta_no_meio_do_aperto_cancela_o_atalho():
    gestos = _Gestos()
    mgr = _com_atalho(gestos, mapa={("create", LONGO): "a"})
    mgr.observe(["cross"], now=0.0, de=UM)
    t = TIQUE
    while t < 1.0:
        cross = [] if 0.2 <= t < 0.3 else ["cross"]
        mgr.observe(["create", *cross], now=t, de=UM)
        t += TIQUE
    mgr.observe([], now=t, de=UM)
    assert gestos.feitos == [], gestos.feitos


def test_o_ps_segurado_alem_do_desligar_do_radio_deixa_a_extensao_desligada():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 5.5)
    assert gestos.feitos == [
        ("atalho", UM, "autoclique", False),
        ("atalho", UM, "autoclique", True),
    ], gestos.feitos
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 1.8)
    assert gestos.feitos == [("atalho", UM, "autoclique", False)], (
        "abaixo do prazo da saída o atalho fica como deixou")
