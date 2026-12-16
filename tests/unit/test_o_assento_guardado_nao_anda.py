from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from hefesto_dualsense4unix.core.backend_pydualsense import (
    PRIMARIO_RESERVA_SEC,
    PyDualSenseController,
)
from hefesto_dualsense4unix.core.led_control import (
    player_led_pattern,
    player_slot_color,
)
from hefesto_dualsense4unix.daemon.ipc_handlers import (
    IpcHandlersMixin,
    _NumeroAlvoAusenteError,
    _NumeroForaDaMesaError,
)
from hefesto_dualsense4unix.daemon.subsystems import external_identity as ei_mod
from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
from hefesto_dualsense4unix.daemon.subsystems.coop import (
    CoopManager,
    planejar_a_ordem,
)
from hefesto_dualsense4unix.daemon.subsystems.external_identity import (
    ExternalIdentityRegistry,
    ExternalLedSync,
)
from hefesto_dualsense4unix.daemon.subsystems.identity import (
    ControllerIdentityRegistry,
    make_auto_output_provider,
    prazo_do_lugar_guardado,
)
from tests.unit.apoio_backend_multi_controller import _FakeHandle, _null_evdev

KEYS = (
    "AA:BB:CC:00:00:01",
    "AA:BB:CC:00:00:02",
    "AA:BB:CC:00:00:03",
    "AA:BB:CC:00:00:04",
)
TRANSPORTE = ("USB", "USB", "BT", "BT")
UNIQS = tuple(k.replace(":", "").lower() for k in KEYS)
P1, P2, P3, P4 = UNIQS
EXTERNO = "aabbcc0000fe"

BOOT = "boot-teste-o-assento-guardado"

VINTE_SEGUNDOS = 20.0


class Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos

    def passar_o_prazo(self) -> None:
        self.avancar(prazo_do_lugar_guardado() + 1.0)


@pytest.fixture
def config_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    def fake_config_dir(ensure: bool = False) -> Path:
        if ensure:
            tmp_path.mkdir(parents=True, exist_ok=True)
        return tmp_path

    monkeypatch.setattr(xdg_paths, "config_dir", fake_config_dir)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: BOOT)
    monkeypatch.setattr(ei_mod, "_read_boot_id", lambda: BOOT)
    return tmp_path


class Mesa:
    def __init__(self, transportes: tuple[str, ...] = TRANSPORTE) -> None:
        self.transportes = transportes
        self.relogio = Relogio()
        self.reg = ControllerIdentityRegistry(clock=self.relogio)
        self.backend = PyDualSenseController(evdev_reader=_null_evdev())
        self.handles = {
            key: _FakeHandle(transport_name=nome)
            for key, nome in zip(KEYS, transportes, strict=True)
        }
        self.backend._handles = {}  # type: ignore[assignment]
        self.backend.set_auto_output_provider(make_auto_output_provider(self.reg))
        for key in KEYS:
            self.backend._handles[key] = self.handles[key]  # type: ignore[index]
            self.tique()
            self.relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)
        self.backend._primary_key = KEYS[0]
        self.reg.liberar_as_lampadas()

    def tique(self) -> None:
        self.reg.sync_connected(
            [
                str(info["uniq"])
                for info in self.backend.describe_controllers()
                if info.get("connected") and isinstance(info.get("uniq"), str)
            ]
        )

    def sai(self, indice: int) -> None:
        key = KEYS[indice]
        if self.transportes[indice] == "USB":
            del self.backend._handles[key]  # type: ignore[attr-defined]
        else:
            self.handles[key].connected = False
        self.tique()

    def volta(self, indice: int) -> None:
        key = KEYS[indice]
        self.handles[key].connected = True
        self.backend._handles[key] = self.handles[key]  # type: ignore[index]
        self.tique()

    def tela(self) -> dict[str, int]:
        return self.reg.numeros_da_mesa()

    def player_slot(self, uniq: str) -> int | None:
        handlers = IpcHandlersMixin.__new__(IpcHandlersMixin)
        handlers.daemon = SimpleNamespace(identity_registry=self.reg)  # type: ignore[attr-defined]
        return handlers._player_slot_for(uniq)

    def volta_antes_do_tique(self, indice: int) -> None:
        key = KEYS[indice]
        self.handles[key].connected = True
        self.backend._handles[key] = self.handles[key]  # type: ignore[index]

    def cartas(self, leitura: str) -> dict[str, int]:
        handlers = IpcHandlersMixin.__new__(IpcHandlersMixin)
        handlers.daemon = SimpleNamespace(identity_registry=self.reg)  # type: ignore[attr-defined]
        handlers.controller = self.backend  # type: ignore[attr-defined]
        entradas = [
            e for e in self.backend.describe_controllers()
            if e.get("connected") and isinstance(e.get("uniq"), str)
        ]
        if leitura == "estado":
            handlers._enrich_controllers_per_controller(entradas, None, entradas=False)
        else:
            handlers._carimbar_o_numero(entradas)
        return {str(e["uniq"]): e["player_slot"] for e in entradas}

    def aparelho(self) -> dict[str, tuple[object, object]]:
        fora: dict[str, tuple[object, object]] = {}
        for key in self.backend._handles:  # type: ignore[attr-defined]
            if not self.handles[key].connected:
                continue
            saida = self.backend._merged_desired_for_key(key)
            fora[self.backend._key_to_uniq(key) or key] = (saida.player_leds, saida.led)
        return fora


def lampada(numero: int) -> tuple[object, object]:
    return (player_led_pattern(numero), player_slot_color(numero))


TRANSPORTES_DO_P2 = pytest.mark.parametrize(
    "transporte_do_p2", ["USB", "BT"], ids=["p2-no-cabo", "p2-no-radio"]
)


@pytest.mark.usefixtures("config_isolado")
class TestALinha17:
    @staticmethod
    def _mesa(transporte_do_p2: str) -> Mesa:
        return Mesa(("USB", transporte_do_p2, "BT", "BT"))

    @TRANSPORTES_DO_P2
    def test_o_p2_fora_a_20_s_os_outros_tres_nao_andam(
        self, transporte_do_p2: str
    ) -> None:
        mesa = self._mesa(transporte_do_p2)
        mesa.sai(1)
        mesa.relogio.avancar(VINTE_SEGUNDOS)
        mesa.tique()

        assert mesa.tela() == {P1: 1, P3: 3, P4: 4}, "a tela fechou a fila"
        assert [mesa.player_slot(u) for u in (P1, P3, P4)] == [1, 3, 4]
        mesa.reg.liberar_as_lampadas()
        assert mesa.aparelho() == {P1: lampada(1), P3: lampada(3), P4: lampada(4)}

    @TRANSPORTES_DO_P2
    def test_o_p2_volta_como_p2(
        self, transporte_do_p2: str
    ) -> None:
        mesa = self._mesa(transporte_do_p2)
        mesa.sai(1)
        mesa.relogio.avancar(VINTE_SEGUNDOS)
        mesa.volta(1)

        assert mesa.tela() == {P1: 1, P2: 2, P3: 3, P4: 4}
        assert mesa.aparelho() == {
            P1: lampada(1), P2: lampada(2), P3: lampada(3), P4: lampada(4)
        }

    @TRANSPORTES_DO_P2
    def test_depois_do_prazo_a_num01_volta(
        self, transporte_do_p2: str
    ) -> None:
        mesa = self._mesa(transporte_do_p2)
        mesa.sai(1)
        mesa.relogio.passar_o_prazo()
        mesa.tique()

        assert mesa.tela() == {P1: 1, P3: 2, P4: 3}, "o prazo passou e a fila não fechou"
        assert mesa.aparelho()[P4] == lampada(4)
        mesa.reg.liberar_as_lampadas()
        assert mesa.aparelho() == {P1: lampada(1), P3: lampada(2), P4: lampada(3)}

        mesa.volta(1)
        assert mesa.tela() == {P1: 1, P3: 2, P4: 3, P2: 4}, "quem voltou empurrou quem ficou"
        mesa.reg.liberar_as_lampadas()
        assert mesa.aparelho() == {
            P1: lampada(1), P3: lampada(2), P4: lampada(3), P2: lampada(4)
        }
        assert [mesa.reg.numero_de_jogador(u) for u in (P1, P2, P3, P4)] == [1, 4, 2, 3]

        mesa.sai(2)
        mesa.relogio.avancar(VINTE_SEGUNDOS)
        mesa.tique()
        assert mesa.tela() == {P1: 1, P4: 3, P2: 4}, "dentro do prazo alguém andou"
        mesa.relogio.passar_o_prazo()
        mesa.tique()
        assert mesa.tela() == {P1: 1, P4: 2, P2: 3}, "o prazo passou e a fila não fechou"

    def test_o_prazo_e_o_do_posto_de_primario(self) -> None:
        assert prazo_do_lugar_guardado() == PRIMARIO_RESERVA_SEC
        assert prazo_do_lugar_guardado() > VINTE_SEGUNDOS, (
            "a linha 17 mede 20 s — o prazo tem de cobrir o gesto")


@pytest.mark.usefixtures("config_isolado")
class TestOsQuatroLugares:
    @pytest.mark.parametrize("quem_sai", [0, 1, 2, 3], ids=["p1", "p2", "p3", "p4"])
    def test_dentro_do_prazo_ninguem_anda_e_depois_a_fila_fecha(
        self, quem_sai: int
    ) -> None:
        mesa = Mesa()
        mesa.sai(quem_sai)
        mesa.relogio.avancar(VINTE_SEGUNDOS)
        mesa.tique()

        ficaram = [u for i, u in enumerate(UNIQS) if i != quem_sai]
        assert mesa.tela() == {u: UNIQS.index(u) + 1 for u in ficaram}
        assert mesa.reg.slot_for(UNIQS[quem_sai], assign=False) == quem_sai + 1, (
            "o lugar guardado é o dele")

        mesa.relogio.passar_o_prazo()
        assert mesa.tela() == {u: n for n, u in enumerate(ficaram, start=1)}

    def test_quatro_saem_e_o_primeiro_a_voltar_nao_rouba_o_1(self) -> None:
        mesa = Mesa()
        for indice in range(4):
            mesa.sai(indice)
        mesa.relogio.avancar(VINTE_SEGUNDOS)
        mesa.volta(2)
        assert mesa.tela() == {P3: 3}


@pytest.mark.usefixtures("config_isolado")
class TestAMesaMista:
    @staticmethod
    def _mista(relogio: Relogio) -> tuple[ControllerIdentityRegistry, ExternalIdentityRegistry]:
        ds = ControllerIdentityRegistry(clock=relogio)
        ext = ExternalIdentityRegistry(clock=relogio)
        ExternalLedSync(SimpleNamespace(identity_registry=ds), ext)
        ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
        ds.sync_connected([P1, P2])
        relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)
        piso = max(ds.snapshot().values())
        assert ext.slot_for(EXTERNO, reserve=piso) == 3
        ext.sync_connected([EXTERNO])
        return ds, ext

    def test_o_dualsense_sai_e_o_externo_nao_anda(self) -> None:
        relogio = Relogio()
        ds, ext = self._mista(relogio)
        ds.sync_connected([P1])
        relogio.avancar(VINTE_SEGUNDOS)
        assert ext.peek(EXTERNO) == 3, "o externo andou com o P2 fora"

        relogio.passar_o_prazo()
        assert ext.peek(EXTERNO) == 2

    def test_o_externo_sai_e_o_dualsense_depois_dele_nao_anda(self) -> None:
        relogio = Relogio()
        ds, ext = self._mista(relogio)
        ds.sync_connected([P1, P2, P3])
        assert ds.numeros_da_mesa()[P3] == 4
        ext.sync_connected([])
        relogio.avancar(VINTE_SEGUNDOS)
        assert ds.numeros_da_mesa()[P3] == 4, "o DualSense andou com o externo fora"

        relogio.passar_o_prazo()
        assert ds.numeros_da_mesa()[P3] == 3


@pytest.mark.usefixtures("config_isolado")
class TestQuemNaoGuardaLugar:
    def test_o_controle_sem_mac_nao_guarda_lugar(self) -> None:
        relogio = Relogio()
        reg = ControllerIdentityRegistry(clock=relogio)
        sem_mac = "/dev/hidraw7"
        reg.sync_connected([P1, sem_mac])
        relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)
        reg.sync_connected([P1, sem_mac, P3])
        reg.sync_connected([P1, P3])
        assert reg.numeros_da_mesa() == {P1: 1, P3: 2}
        assert reg.guardados() == {}


@pytest.mark.usefixtures("config_isolado")
class TestOGestoDoUsuarioTrocaSobreOQueOUsuarioVe:
    def test_o_3_para_o_p4_troca_o_p3_e_o_p4_e_mais_ninguem(self) -> None:
        mesa = Mesa()
        mesa.sai(1)
        assert mesa.tela() == {P1: 1, P3: 3, P4: 4}

        IpcHandlersMixin._set_number_locked(mesa.reg, None, P4, 3)

        assert mesa.tela() == {P1: 1, P3: 4, P4: 3}, "a troca não foi a da tela"
        assert P2 in mesa.reg.guardados(), "o clique fechou o lugar de quem saiu"

    def test_o_4_que_um_ligado_tem_e_troca_e_nao_recusa(self) -> None:
        mesa = Mesa()
        mesa.sai(1)

        IpcHandlersMixin._set_number_locked(mesa.reg, None, P3, 4)

        assert mesa.tela() == {P1: 1, P3: 4, P4: 3}

    def test_o_lugar_vazio_e_troca_com_quem_saiu(self) -> None:
        mesa = Mesa()
        mesa.sai(1)

        IpcHandlersMixin._set_number_locked(mesa.reg, None, P4, 2)

        assert mesa.tela() == {P1: 1, P3: 3, P4: 2}, "alguém além do P4 andou"
        mesa.volta(1)
        assert mesa.tela() == {P1: 1, P2: 4, P3: 3, P4: 2}

    def test_o_numero_que_so_o_lugar_guardado_tem_acima_da_conta_e_recusado(
        self,
    ) -> None:
        mesa = Mesa()
        mesa.sai(3)

        with pytest.raises(_NumeroForaDaMesaError):
            IpcHandlersMixin._set_number_locked(mesa.reg, None, P1, 4)

        assert mesa.tela() == {P1: 1, P2: 2, P3: 3}
        assert P4 in mesa.reg.guardados()

    def test_quem_saiu_nao_e_alvo_do_clique(self) -> None:
        mesa = Mesa()
        mesa.sai(1)

        with pytest.raises(_NumeroAlvoAusenteError):
            IpcHandlersMixin._set_number_locked(mesa.reg, None, P2, 1)

        assert mesa.tela() == {P1: 1, P3: 3, P4: 4}

    def test_a_troca_sobrevive_ao_congelamento_da_mesa(self) -> None:
        mesa = Mesa()
        mesa.sai(1)
        IpcHandlersMixin._set_number_locked(mesa.reg, None, P4, 3)

        mesa.relogio.avancar(id_mod.JANELA_MESA_ESTAVEL_SEC + 1.0)
        mesa.tique()

        assert mesa.tela() == {P1: 1, P3: 4, P4: 3}

    def test_a_troca_com_o_externo_guardado(self) -> None:
        relogio = Relogio()
        ds, ext = TestAMesaMista._mista(relogio)
        ds.sync_connected([P1, P2, P3])
        ext.sync_connected([])
        assert ds.numeros_da_mesa()[P3] == 4

        IpcHandlersMixin._set_number_locked(ds, ext, P3, 3)

        assert ds.numeros_da_mesa()[P3] == 3, "o pedido foi o 3 e a tela mostra outro"
        ext.sync_connected([EXTERNO])
        assert ext.peek(EXTERNO) == 4, "o externo não voltou para o lugar trocado"

    def test_a_troca_de_dois_nao_mexe_em_quem_esta_atras_do_externo_guardado(
        self,
    ) -> None:
        relogio = Relogio()
        ds, ext = TestAMesaMista._mista(relogio)
        ds.sync_connected([P1, P2, P3])
        ext.sync_connected([])
        assert ds.numeros_da_mesa() == {P1: 1, P2: 2, P3: 4}

        IpcHandlersMixin._set_number_locked(ds, ext, P2, 1)

        assert ds.numeros_da_mesa() == {P1: 2, P2: 1, P3: 4}, "o P3 andou"

    def test_renumerar_solta_o_lugar_guardado(self) -> None:
        mesa = Mesa()
        mesa.sai(1)

        IpcHandlersMixin._renumber_locked(mesa.reg, None)

        assert mesa.tela() == {P1: 1, P3: 2, P4: 3}
        assert mesa.reg.guardados() == {}

    def test_renumerar_solta_tambem_o_lugar_do_externo(self) -> None:
        relogio = Relogio()
        ds, ext = TestAMesaMista._mista(relogio)
        ds.sync_connected([P1, P2, P3])
        ext.sync_connected([])

        IpcHandlersMixin._renumber_locked(ds, ext)

        assert ds.numeros_da_mesa()[P3] == 3
        assert ext.lugares_da_mesa() == set(), "o lugar do externo ficou guardado"


@pytest.mark.usefixtures("config_isolado")
class TestGenteNovaRefazAMesa:
    NOVO_KEY = "AA:BB:CC:00:00:05"
    NOVO = "aabbcc000005"

    def _chega_o_novo(self, mesa: Mesa, *, tique: bool = True) -> None:
        mesa.handles[self.NOVO_KEY] = _FakeHandle(transport_name="BT")
        mesa.backend._handles[self.NOVO_KEY] = mesa.handles[self.NOVO_KEY]  # type: ignore[index]
        if tique:
            mesa.tique()

    @pytest.mark.parametrize("quem_sai", [0, 1, 2, 3], ids=["p1", "p2", "p3", "p4"])
    def test_a_mesa_cheia_nao_da_o_5_a_quem_chega(self, quem_sai: int) -> None:
        mesa = Mesa()
        mesa.sai(quem_sai)
        mesa.relogio.avancar(5.0)
        self._chega_o_novo(mesa)

        tela = mesa.tela()
        assert sorted(tela.values()) == [1, 2, 3, 4], f"a mesa não fechou: {tela}"
        assert tela[self.NOVO] == 4
        assert mesa.reg.guardados() == {}
        mesa.reg.liberar_as_lampadas()
        assert mesa.aparelho()[self.NOVO] == lampada(4)

    def test_o_novo_que_o_provider_poe_antes_do_tique_que_ve_a_saida(self) -> None:
        mesa = Mesa()
        del mesa.backend._handles[KEYS[1]]  # type: ignore[attr-defined]
        self._chega_o_novo(mesa, tique=False)
        mesa.backend._merged_desired_for_key(self.NOVO_KEY)
        mesa.tique()

        assert mesa.tela() == {P1: 1, P3: 2, P4: 3, self.NOVO: 4}
        assert mesa.reg.guardados() == {}

    def test_o_novo_que_o_provider_poe_com_o_lugar_ja_guardado(self) -> None:
        mesa = Mesa()
        mesa.sai(1)
        assert P2 in mesa.reg.guardados()
        self._chega_o_novo(mesa, tique=False)

        mesa.backend._merged_desired_for_key(self.NOVO_KEY)

        assert mesa.tela() == {P1: 1, P3: 2, P4: 3, self.NOVO: 4}
        assert mesa.reg.guardados() == {}

    def test_o_controle_sem_serial_que_volta_nao_e_gente_nova(self) -> None:
        relogio = Relogio()
        reg = ControllerIdentityRegistry(clock=relogio)
        cru = "/dev/hidraw9"
        reg.set_cracha_provider(lambda u: KEYS[1] if u == cru else None)
        mesa: list[str] = []
        for uniq in (P1, cru, P3, P4):
            mesa.append(uniq)
            reg.sync_connected(mesa)
            relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)
        assert reg.numeros_da_mesa() == {P1: 1, P2: 2, P3: 3, P4: 4}

        reg.sync_connected([P1, P3, P4])
        reg.slot_for(cru, autoridade_de_presenca=False)

        numeros = reg.numeros_da_mesa()
        assert (numeros[P3], numeros[P4]) == (3, 4), "o caminho cru soltou o lugar"
        reg.sync_connected([P1, cru, P3, P4])
        assert reg.numeros_da_mesa() == {P1: 1, P2: 2, P3: 3, P4: 4}

    def test_quem_so_volta_nao_e_gente_nova(self) -> None:
        mesa = Mesa()
        mesa.sai(1)
        mesa.sai(2)
        mesa.relogio.avancar(5.0)
        mesa.volta(2)

        assert mesa.tela() == {P1: 1, P3: 3, P4: 4}, "a volta do P3 soltou o lugar do P2"
        assert P2 in mesa.reg.guardados()

    def test_o_externo_novo_refaz_a_mesa_dos_dualsense(self) -> None:
        relogio = Relogio()
        ds = ControllerIdentityRegistry(clock=relogio)
        ext = ExternalIdentityRegistry(clock=relogio)
        ExternalLedSync(SimpleNamespace(identity_registry=ds), ext)
        ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
        ds.sync_connected([P1, P2, P3])
        relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)
        ds.sync_connected([P1, P3])
        assert ds.numeros_da_mesa() == {P1: 1, P3: 3}

        ext.sync_connected([EXTERNO])
        ext.slot_for(EXTERNO, reserve=max(ds.snapshot().values()))

        assert ds.numeros_da_mesa() == {P1: 1, P3: 2}
        assert ext.peek(EXTERNO) == 3, "o externo novo nasceu atrás do buraco"

    def test_o_dualsense_novo_refaz_a_mesa_dos_externos(self) -> None:
        relogio = Relogio()
        ds, ext = TestAMesaMista._mista(relogio)
        ext.sync_connected([])
        relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)

        ds.sync_connected([P1, P2, P3])

        assert ds.numeros_da_mesa()[P3] == 3, "o DualSense novo nasceu atrás do buraco"
        assert ext.lugares_da_mesa() == set()


@pytest.mark.usefixtures("config_isolado")
class TestOJogoNaoPerdeOControleDeQuemFicou:
    VPAD_DO_P1 = "vpad-do-p1"

    @staticmethod
    def _cartas(reg: ControllerIdentityRegistry, *uniqs: str) -> dict[str, int]:
        coop = CoopManager.__new__(CoopManager)
        coop._daemon = SimpleNamespace(identity_registry=reg)  # type: ignore[attr-defined]
        return {u: coop._numero_da_carta(u) for u in uniqs}  # type: ignore[misc]

    def test_o_p2_sai_com_o_jogo_aberto_e_ninguem_e_recriado(self) -> None:
        mesa = Mesa()
        mesa.sai(1)
        cartas = self._cartas(mesa.reg, P1, P3, P4)
        cartas[self.VPAD_DO_P1] = cartas.pop(P1)
        sentados = {0: self.VPAD_DO_P1, 2: P3, 3: P4}
        assert planejar_a_ordem(sentados, cartas) == ([], True)

        mesa.volta(1)
        cartas = {self.VPAD_DO_P1: 1, **self._cartas(mesa.reg, P2, P3, P4)}
        assert planejar_a_ordem(sentados, cartas, [P2]) == ([], True), (
            "o P2 volta no lugar dele sem derrubar o P3 nem o P4")

    def test_o_p1_sai_e_o_vpad_do_p1_segue_com_quem_ficou(self) -> None:
        mesa = Mesa()
        mesa.sai(0)
        cartas = self._cartas(mesa.reg, P2, P3, P4)
        cartas[self.VPAD_DO_P1] = cartas.pop(P2)
        assert cartas == {self.VPAD_DO_P1: 2, P3: 3, P4: 4}
        sentados = {0: self.VPAD_DO_P1, 2: P3, 3: P4}
        assert planejar_a_ordem(sentados, cartas) == ([], True)


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("leitura", ["estado", "lista"])
@pytest.mark.parametrize("voltam", [(0,), (1,), (2,), (3,), (0, 2), (1, 2, 3)],
                         ids=["p1", "p2", "p3", "p4", "p1-p3", "p2-p3-p4"])
@pytest.mark.parametrize("transportes", [TRANSPORTE, ("BT", "USB", "USB", "BT")],
                         ids=["cabo-primeiro", "radio-primeiro"])
def test_quem_volta_depois_do_prazo_nao_repete_carta_antes_do_tique(
    voltam: tuple[int, ...], leitura: str, transportes: tuple[str, ...]
) -> None:
    mesa = Mesa(transportes)
    for indice in voltam:
        mesa.sai(indice)
    mesa.relogio.passar_o_prazo()
    mesa.tique()
    mesa.reg.liberar_as_lampadas()
    for indice in voltam:
        mesa.volta_antes_do_tique(indice)

    antes = mesa.cartas(leitura)
    assert sorted(antes.values()) == [1, 2, 3, 4], f"carta repetida antes do tique: {antes}"
    mesa.tique()
    assert mesa.cartas(leitura) == antes, "a carta andou no tique"


class _SomQueOuve:
    def __init__(self) -> None:
        self.trocados: list[tuple[str, ...]] = []

    def a_tela_trocou(self, chaves: tuple[str, ...]) -> None:
        self.trocados.append(tuple(chaves))


def _o_que_cada_um_diz(mesa: Mesa) -> dict[str, tuple[int | None, int | None, int | None]]:
    from hefesto_dualsense4unix.daemon.subsystems.base import numero_do_assento_na_mesa

    daemon = SimpleNamespace(identity_registry=mesa.reg)
    conectados = [e for e in mesa.backend.describe_controllers() if e.get("connected")]
    tela = mesa.cartas("estado")
    luz = {
        u: next((n for n in range(1, 8) if player_led_pattern(n) == bits), None)
        for u, (bits, _cor) in mesa.aparelho().items()
    }
    return {
        str(e["uniq"]): (
            tela.get(str(e["uniq"])),
            luz.get(str(e["uniq"])),
            numero_do_assento_na_mesa(conectados, str(e["uniq"]), daemon=daemon),
        )
        for e in conectados
    }


def _uma_voz_so(mesa: Mesa, passo: str) -> None:
    vozes = _o_que_cada_um_diz(mesa)
    for uniq, (tela, luz, vez) in vozes.items():
        assert tela == luz == vez, f"{passo}: {uniq} tela={tela} luz={luz} nós={vez}"
    numeros = [tela for tela, _luz, _vez in vozes.values()]
    assert len(set(numeros)) == len(numeros), f"{passo}: número repetido {vozes}"


MODOS_DA_LUZ = ("automatico", "personalizado", "perfil-do-jogo", "o-jogo-escreve")


def _no_modo(mesa: Mesa, modo: str) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import gamepad

    from hefesto_dualsense4unix.core.controller import OutputSpec

    if modo == "personalizado":
        mesa.reg.configure(enabled=False)
    if modo == "perfil-do-jogo":
        mesa.backend.apply_output_defaults(OutputSpec(player_leds=player_led_pattern(4)))
    if modo == "o-jogo-escreve":
        daemon = SimpleNamespace(
            controller=mesa.backend, identity_registry=mesa.reg, display_authority="game")
        for uniq in UNIQS:
            gamepad.apply_game_player_leds(daemon, player_led_pattern(4), target_uniq=uniq)  # type: ignore[arg-type]


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("modo", MODOS_DA_LUZ)
@pytest.mark.parametrize(
    "transportes",
    [("USB", "USB", "BT", "BT"), ("BT", "USB", "BT", "USB"), ("USB",) * 4, ("BT",) * 4],
    ids=["cabo-cabo-radio-radio", "misturada", "so-cabo", "so-radio"],
)
@pytest.mark.parametrize("primeiro", range(4))
def test_a_tela_a_luz_e_a_ordem_dos_nos_dizem_o_mesmo_numero(
    transportes: tuple[str, ...], primeiro: int, modo: str
) -> None:
    mesa = Mesa(transportes)
    _no_modo(mesa, modo)
    segundo = (primeiro + 2) % 4
    _uma_voz_so(mesa, "mesa cheia")
    mesa.sai(primeiro)
    _uma_voz_so(mesa, "saiu um")
    mesa.relogio.passar_o_prazo()
    mesa.tique()
    _uma_voz_so(mesa, "o prazo passou antes da cor")
    mesa.reg.liberar_as_lampadas()
    _uma_voz_so(mesa, "a cor chegou")
    mesa.volta(primeiro)
    mesa.reg.liberar_as_lampadas()
    _uma_voz_so(mesa, "voltou e a cor chegou")
    mesa.sai(segundo)
    _uma_voz_so(mesa, "outro saiu")
    mesa.relogio.passar_o_prazo()
    mesa.tique()
    mesa.reg.liberar_as_lampadas()
    _uma_voz_so(mesa, "a mesa assentou")


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("alvo, numero", [(3, 1), (1, 4), (2, 1)])
def test_a_troca_na_tela_vale_na_hora_e_so_para_os_trocados(alvo: int, numero: int) -> None:
    mesa = Mesa()
    mesa.sai(0)
    mesa.relogio.passar_o_prazo()
    mesa.tique()
    mesa.reg.liberar_as_lampadas()
    mesa.volta(0)
    mesa.reg.liberar_as_lampadas()
    antes = _o_que_cada_um_diz(mesa)
    som = _SomQueOuve()
    from hefesto_dualsense4unix.daemon.subsystems.base import a_troca_da_tela_vale_na_hora

    daemon = SimpleNamespace(identity_registry=mesa.reg, _alto_falante_subsystem=som)
    mudou = IpcHandlersMixin._set_number_locked(mesa.reg, None, UNIQS[alvo], numero)
    a_troca_da_tela_vale_na_hora(daemon, mesa.reg, mudou)

    depois = _o_que_cada_um_diz(mesa)
    _uma_voz_so(mesa, "logo depois da troca")
    assert depois[UNIQS[alvo]][0] == numero, (antes, depois)
    trocados = {u for u in depois if depois[u] != antes[u]}
    assert len(trocados) == 2 and UNIQS[alvo] in trocados, (antes, depois)
    assert som.trocados and {
        "".join(c for c in k.lower() if c in "0123456789abcdef") for k in som.trocados[-1]
    } == trocados


def test_saida_e_volta_de_outro_nao_contam_como_troca_na_tela() -> None:
    import ast

    import hefesto_dualsense4unix as pacote

    raiz = Path(pacote.__file__).parent
    alvo = "a_troca_da_tela_vale_na_hora"
    chamadas: list[tuple[str, str]] = []

    def _olhar(no: ast.AST, arquivo: str, dono: str, nomes: set[str]) -> None:
        if isinstance(no, ast.FunctionDef | ast.AsyncFunctionDef):
            dono = no.name
        if (
            (isinstance(no, ast.Name) and no.id in nomes)
            or (isinstance(no, ast.Attribute) and no.attr == alvo)
            or (isinstance(no, ast.Constant) and no.value == alvo)
        ):
            chamadas.append((arquivo, dono))
        for filho in ast.iter_child_nodes(no):
            _olhar(filho, arquivo, dono, nomes)

    for fonte in sorted(raiz.rglob("*.py")):
        arvore = ast.parse(fonte.read_text(encoding="utf-8"))
        nomes = {alvo} | {
            apelido.asname for no in ast.walk(arvore) if isinstance(no, ast.ImportFrom)
            for apelido in no.names if apelido.name == alvo and apelido.asname
        }
        _olhar(arvore, fonte.relative_to(raiz).as_posix(), "", nomes)
    assert chamadas == [("daemon/ipc_handlers.py", "_handle_identity_number_set")], chamadas


DICA_DO_JOGADOR = (
    "Dá o número do jogador a este controle, o das cinco luzinhas. "
    "Dar um número que já é de outro faz os dois trocarem"
)


def test_a_dica_do_jogador_nao_diz_que_o_jogo_manda_no_numero() -> None:
    import hefesto_dualsense4unix.interface as interface

    raiz = Path(interface.__file__).parent
    fontes = [raiz / "aba04.py", *(p for p in [raiz / "paginas" / "04-iluminacao.html"] if p.exists())]
    for fonte in fontes:
        texto = fonte.read_text(encoding="utf-8")
        assert f'data-dica="{DICA_DO_JOGADOR}"' in texto, fonte
        assert "jogo acender" not in texto, f"{fonte}: a tela voltou a dizer que o jogo manda no número"


class _PonteDaTela:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple[object, ...]]] = []

    def __getattr__(self, nome: str) -> object:
        def _anotar(*args: object, **_kw: object) -> object:
            self.chamadas.append((nome, args))
            if nome == "identity_number_set":
                return True, ""
            return True

        return _anotar


@pytest.mark.parametrize("modo_da_luz", ["automatico", "personalizado"])
def test_o_numero_da_aba_iluminacao_vale_tambem_no_modo_automatico(
    monkeypatch: pytest.MonkeyPatch, modo_da_luz: str
) -> None:
    import sys

    interface = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix" / "interface"
    monkeypatch.syspath_prepend(str(interface))
    sys.modules.pop("pacotes", None)
    import pacotes
    from pacotes import a04_iluminacao

    monkeypatch.setattr(a04_iluminacao.perfil, "ativo_que_vale",
                        lambda _nome: {"leds": {"modo": modo_da_luz}})
    ctx = pacotes.Contexto(state={"active_profile": "jogo", "coop": {"players": 2}},
                           mesa=[], conectados=[], estados={})
    ponte = _PonteDaTela()

    a04_iluminacao.player(ctx, {"uniq": "aa:bb:cc:00:00:02", "player": "1"}, ponte)

    assert ("identity_number_set", ("aa:bb:cc:00:00:02", 1)) in ponte.chamadas
    if modo_da_luz == "automatico":
        with pytest.raises(RuntimeError, match="modo automático"):
            a04_iluminacao._nao_no_automatico(ctx)


def test_o_modo_automatico_da_luz_apaga_a_coluna_menos_o_numero_do_jogador() -> None:
    import html
    import re

    import hefesto_dualsense4unix.interface as interface

    raiz = Path(interface.__file__).parent
    pagina = raiz / "paginas" / "04-iluminacao.html"
    if not pagina.exists():
        pytest.skip("a página 04 não foi gerada nesta árvore")
    texto = pagina.read_text(encoding="utf-8")
    governos = {html.unescape(g) for g in re.findall(r'data-governa="([^"]*)"', texto)}
    governos |= set(re.findall(r'\[data-campo="modo-da-luz-ext"\][^{]*:is\(([^{]*)\)\{', texto))
    assert governos == {".luz-grade .ctrl > :not(.players)"}, governos
    coluna = texto.split('<div class="ctrl" data-controle="p1"', 1)[1].split(
        '<div class="ctrl" data-controle="p2"', 1)[0]
    filhos = re.findall(r'\n {0,12}<div class="([^"]+)"', coluna)
    assert "players" in filhos and len(filhos) > 1, filhos
    assert 'data-gesto="player"' in coluna.split('<div class="players"', 1)[1].split("</div>", 1)[0]
