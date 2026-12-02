"""D-O-GESTO-DA-PONTE-E-UNIVERSAL-NAO-APRENDE-POR-JOGO (29/08/2026).

NOTA DATADA, 01/12/2026: o PS + R3 gira a barra inteira da aba Jogar (Sony DualSense, Xbox,
Navegação, Nativo, Steam Input, Nintendo Pro); a sequência de cada jogo é essa, com ou sem
carimbo.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import hotkey as hk
from hefesto_dualsense4unix.integrations import ponte_escada as pe
from hefesto_dualsense4unix.integrations import ponte_tentativa as pt

APPID = 4242
EPOCH = 1

QUATRO_JOGOS = [
    ("ficticio03", "dualsense", True),
    ("jogo_ficticio_b", "dualsense", True),
    ("ficticio11", "dualsense", True),
    ("ficticio07", "dualsense", False),
]


class _FakeDevice:
    def __init__(self, flavor: str) -> None:
        self.flavor = flavor


class _FakeStore:
    def __init__(self) -> None:
        self.native_mode_active = False

    def bump(self, chave: str) -> None:
        pass


class _Daemon:
    """Daemon dublado. Não toca aparelho, não toca disco, não toca perfil."""

    def __init__(self, flavor: str) -> None:
        self.controller = SimpleNamespace()
        self.store = _FakeStore()
        self.display_authority = "game"
        self.config = SimpleNamespace(gamepad_caminho=None)
        self._mascara = flavor
        self._gamepad_device: Any = _FakeDevice(flavor)
        self.pedidos: list[tuple[bool, str | None, str, str | None]] = []
        self.outros: list[str] = []

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)

    def set_native_mode(self, enabled: bool, *, origin: str, grava_o_modo: Any = False,
                        **_: Any) -> bool:
        self.outros.append("nativo" if enabled else "sai_do_nativo")
        self.store.native_mode_active = enabled
        if enabled:
            self._gamepad_device = None
        return enabled

    def escolher_o_modo_unico(self, modo: str, *, porta: Any) -> str:
        self.outros.append(modo)
        self.store.native_mode_active = False
        self._gamepad_device = _FakeDevice(modo)
        self.config.gamepad_flavor = modo
        self.config.gamepad_caminho = None
        return "aplicado"

    def set_gamepad_emulation(
        self,
        enabled: bool,
        flavor: str | None = None,
        *,
        origin: str = "manual",
        caminho: str | None = None,
        grava_o_modo: Any = False,
    ) -> bool:
        self.pedidos.append((enabled, flavor, origin, caminho))
        if enabled:
            self.config.gamepad_caminho = caminho or self.config.gamepad_caminho
            self._gamepad_device = _FakeDevice(flavor or self._mascara)
        else:
            self._gamepad_device = None
        return True

    def set_mouse_emulation(self, enabled: bool, *, origin: str = "profile") -> bool:
        return enabled

    def set_keyboard_emulation(self, enabled: bool) -> bool:
        return enabled

    def set_emulation_suppressed(self, value: bool | None = None) -> bool:
        return bool(value)


@pytest.fixture(autouse=True)
def _sem_relogio(monkeypatch: pytest.MonkeyPatch) -> None:
    """Zera a lightbar: estes testes medem DECISÃO, não relógio de pulso."""
    monkeypatch.setattr(hk, "PULSO_SEG", 0.0)


@pytest.fixture(autouse=True)
def _appid_fixo(monkeypatch: pytest.MonkeyPatch) -> None:
    """O gesto sozinho não sabe em que jogo está; quem sabe é o wrapper. A lista é de mentira."""
    monkeypatch.setattr(hk, "_appid_do_jogo_do_wrapper", lambda: APPID)
    lista: set[str] = set()
    monkeypatch.setattr(hk, "_o_jogo_na_lista_do_steam_input",
                        lambda appid: appid is not None and str(appid) in lista)

    def _segue(_daemon: Any, appid: Any, alvo: str) -> None:
        if appid is not None:
            (lista.add if alvo == hk.MODO_STEAM_INPUT else lista.discard)(str(appid))

    monkeypatch.setattr(hk, "_a_steam_segue_o_modo", _segue)


def _abrir_como_no_lancamento(daemon: _Daemon, flavor: str, *, carimbo: bool) -> None:
    """Põe o daemon no estado em que `arm_launch_profile` o deixaria."""
    if carimbo:
        return
    pt.comecar(
        daemon,
        appid=APPID,
        epoch=EPOCH,
        ponte_do_perfil=pe.Ponte(pe.KIND_GAMEPAD, flavor),
        confirmada=None,
        jogo_vivo=True,
        agora=0.0,
    )


async def _apertar(daemon: _Daemon, vezes: int) -> list[str]:
    """Aperta `PS + R3` e devolve a ponte de pé depois de cada aperto."""
    cb = hk.build_next_bridge_callback(daemon)  # type: ignore[arg-type]
    saida = []
    for _ in range(vezes):
        await cb()
        saida.append(hk.modo_da_barra(daemon, APPID))  # type: ignore[arg-type]
    return saida


class TestOGestoSeComportaIgual:
    @pytest.mark.asyncio
    async def test_as_quatro_sequencias_convergem(self) -> None:
        """Os quatro jogos do usuário, quatro apertos cada, a MESMA sequência."""
        sequencias: dict[str, list[str]] = {}
        for nome, flavor, carimbo in QUATRO_JOGOS:
            d = _Daemon(flavor)
            _abrir_como_no_lancamento(d, flavor, carimbo=carimbo)
            sequencias[nome] = await _apertar(d, 6)

        esperado = ["xbox", "mouse_teclado", "nativo", "steam_input", "nintendo", "dualsense"]
        assert sequencias["ficticio07"] == esperado, (
            "o jogo SEM carimbo divergiu — é o defeito que se chamou de "
            f"gambiarra. Sequências: {sequencias}"
        )
        assert len(set(map(tuple, sequencias.values()))) == 1, (
            "o gesto se comportou diferente conforme o jogo tivesse carimbo: "
            f"{sequencias}"
        )

    @pytest.mark.asyncio
    async def test_nenhum_aperto_e_comido(self) -> None:
        """Toda apertada troca o modo. Seis apertos, seis trocas.

        É a régua direta do que o gesto serve para fazer: testar a ponte sem
        fechar o jogo. Um aperto que não troca nada é um teste que quem usa não
        consegue fazer.

        MORDE qualquer `return` antecipado em `_ciclar_ponte` antes do
        `_aplicar_ponte` — inclusive o ramo `PASSO_PAROU` que existia até hoje.
        """
        for nome, flavor, carimbo in QUATRO_JOGOS:
            d = _Daemon(flavor)
            _abrir_como_no_lancamento(d, flavor, carimbo=carimbo)
            await _apertar(d, 6)
            trocas = len(d.pedidos) + len(d.outros)
            assert trocas == 6, f"{nome}: {trocas} trocas em 6 apertos — aperto(s) comido(s)"


class TestOPuloSeAnuncia:
    @pytest.mark.asyncio
    async def test_sem_jogo_o_steam_input_pulado_pisca_a_cor_dele(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Sem jogo da vez o Steam Input não vale para ninguém: o gesto o pula e diz pela luz."""
        pintadas: list[tuple[int, int, int]] = []

        async def _espiao(daemon: Any, cores: list[Any]) -> None:
            pintadas.extend(cor for cor, _ in cores)

        monkeypatch.setattr(hk, "_sinalizar_lightbar", _espiao)
        monkeypatch.setattr(hk, "_appid_do_jogo_do_wrapper", lambda: None)

        d = _Daemon("dualsense")
        d.store.native_mode_active = True
        d._gamepad_device = None
        await hk.build_next_bridge_callback(d)()  # type: ignore[arg-type]

        assert hk.CORES_DO_MODO[hk.MODO_STEAM_INPUT] in pintadas, (
            "o Steam Input foi pulado sem aviso a quem usa")
        assert d.outros == [hk.MODO_NINTENDO], d.outros

    @pytest.mark.asyncio
    async def test_o_journal_diz_qual_degrau_e_quanto_ele_custa(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """`ponte_escada_pulou_o_degrau_caro`, com o preço de cada um."""
        avisos: list[tuple[str, dict[str, Any]]] = []
        monkeypatch.setattr(
            pt.logger,
            "warning",
            lambda evento, **kw: avisos.append((evento, kw)),
        )

        d = _Daemon("dualsense")
        _abrir_como_no_lancamento(d, "dualsense", carimbo=False)
        await _apertar(d, 2)

        pulados = [kw for evento, kw in avisos if evento == "ponte_escada_pulou_o_degrau_caro"]
        assert [kw["pulado"] for kw in pulados] == [
            "native/-",
            "gamepad/dualsense+steam_input",
        ], f"o journal não anunciou os dois degraus pulados: {avisos}"
        assert [kw["preco"] for kw in pulados] == [  # (noqa-acento)
            pe.SUBIR_REABRINDO_O_JOGO,
            pe.SUBIR_FECHANDO_A_STEAM,
        ], "não disse quanto cada degrau custa"


class TestONativoNaoSePerdeEleMudaDeLugar:
    def test_a_escada_do_lancamento_nao_foi_tocada(self) -> None:
        """A cura mexe no GESTO e em nada mais. A prova, degrau a degrau."""
        assert [d.ponte.chave for d in pe.ESCADA] == [
            "gamepad/dualsense",
            "gamepad/xbox",
            "native/-",
            "gamepad/dualsense+steam_input",
        ], "a ESCADA mudou — a cura era para ser só no gesto"
        assert pe.como_subir(pe.ESCADA[2], jogo_vivo=False) == pe.SUBIR_AGORA
        assert pe.como_subir(pe.ESCADA[2], jogo_vivo=True) == (
            pe.SUBIR_REABRINDO_O_JOGO
        )
        assert pt.comecar(
            _Daemon("dualsense"),
            appid=APPID,
            epoch=EPOCH,
            ponte_do_perfil=None,
            confirmada=None,
            jogo_vivo=False,
            agora=0.0,
        ).armar == pe.ESCADA[0], "o lançamento parou de armar o primeiro degrau"

    def test_achado_o_nativo_nao_e_armado_por_caminho_nenhum(self) -> None:
        """MEDIDO em 30/08/2026, e NÃO consertado: o registro do buraco."""
        armados = []
        for ponte in (
            pe.Ponte(pe.KIND_GAMEPAD, pe.MASCARA_DUALSENSE),
            pe.Ponte(pe.KIND_GAMEPAD, pe.MASCARA_XBOX),
            pe.Ponte(pe.KIND_NATIVE),
        ):
            comeco = pt.comecar(
                _Daemon("dualsense"),
                appid=APPID,
                epoch=EPOCH,
                ponte_do_perfil=ponte,
                confirmada=None,
                jogo_vivo=False,
                agora=0.0,
            )
            armados.append((comeco.motivo, comeco.armar))

        assert all(motivo == pt.COMECO_PERFIL_MANDA for motivo, _ in armados)
        assert all(armar is None for _, armar in armados), (
            "o ramo `perfil manda` passou a armar — o buraco foi fechado. "
            "Apague este teste e atualize o cabeçalho de `ponte_tentativa`."
        )

    @pytest.mark.asyncio
    async def test_a_ponte_de_pe_e_guardada_para_o_lancamento_seguinte(self) -> None:
        """É ISTO que torna o pulo seguro, e é a metade de `50f2c9c6` que fica."""
        d = _Daemon("dualsense")
        _abrir_como_no_lancamento(d, "dualsense", carimbo=False)
        await _apertar(d, 2)

        guardado = pt.gesto_em_curso(d)
        assert guardado is not None, "a ponte de pé evaporou com a tentativa"
        assert guardado.a_registrar is True, "não vai chegar ao perfil"
        assert guardado.ponte == pe.Ponte(pe.KIND_GAMEPAD, pe.MASCARA_XBOX), (
            f"guardou a ponte errada: {guardado.ponte.chave}"
        )


class TestARéguaViveNoTempo:
    @pytest.mark.asyncio
    async def test_o_pulo_alinha_o_modo_e_nao_carimba_nem_depois_dos_181s(
        self,
    ) -> None:
        """O tique roda até t+181 s, e o carimbo NÃO pode nascer."""
        d = _Daemon("dualsense")
        _abrir_como_no_lancamento(d, "dualsense", carimbo=False)
        await _apertar(d, 2)

        alinhados: list[pe.Ponte] = []
        carimbados: list[pe.Ponte] = []
        for segundo in range(182):
            t = float(segundo)
            resultado = pt.tique(d, jogo_vivo=True, agora=t)
            if resultado.alinhar is not None:
                alinhados.append(resultado.alinhar)
            if resultado.carimbar is not None:
                carimbados.append(resultado.carimbar)

        assert alinhados == [pe.Ponte(pe.KIND_GAMEPAD, pe.MASCARA_XBOX)], (
            f"o `mode` tinha de ser alinhado UMA vez, com `xbox`: {alinhados}"
        )
        assert carimbados == [], (
            "o produto carimbou sozinho um degrau que ninguém confirmou — "
            f"e com isso matou o caminho para o Modo Nativo: {carimbados}"
        )
