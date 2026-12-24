from __future__ import annotations

import asyncio
import json
import time
import types
from pathlib import Path
from typing import Any

import pytest

from tests.unit.sino_do_mic_de_mentira import ComSinoDoMic

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon import connection, lifecycle
from hefesto_dualsense4unix.daemon.lifecycle import INPUT_GRACE_SEC
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.daemon.subsystems.bt_mic import (
    BtMicSubsystem,
    RegistroDePedidosDeCanal,
)
from hefesto_dualsense4unix.integrations import eleicao_de_microfone as elm
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import MatchManual, Profile
from hefesto_dualsense4unix.testing.fake_controller import FakeController
from hefesto_dualsense4unix.utils import maquina
from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

P1 = "aabbcc000011"
P2 = "aabbcc000022"
P3 = "aabbcc000033"
P4 = "aabbcc000044"
OS_QUATRO = (P1, P2, P3, P4)

FREESTYLE = "Freestyle"

ESPERA_DAS_GUARDAS_S: float = INPUT_GRACE_SEC + hotkey.MIC_SOSSEGO_S + 0.15


class _Resultado:
    def __init__(self, *, ok: bool, ativo: str | None = None, motivo: str = "") -> None:
        self.ok = ok
        self.ativo = ativo
        self.motivo = motivo


class _Eleitor:
    def __init__(self, *, elege_ok: bool = True) -> None:
        self.eleito: str | None = None
        self.fonte_do_eleito: str | None = None
        self._elege_ok = elege_ok

    def eleger_o_controle(self, uniq: str, conectados: list[str]) -> _Resultado:
        del conectados
        if not self._elege_ok:
            return _Resultado(ok=False, motivo="o ensaio recusou de propósito")
        self.eleito = uniq
        self.fonte_do_eleito = f"hefesto_mic_{uniq[-6:]}"
        return _Resultado(ok=True, ativo=self.fonte_do_eleito)

    def devolver_o_microfone(self) -> _Resultado:
        self.eleito = None
        self.fonte_do_eleito = None
        return _Resultado(ok=True, ativo="mic_da_placa_mae")

    def passar_o_padrao(
        self, no_ar: list[str], conectados: list[str], calou: str | None = None
    ) -> _Resultado:
        for candidato in no_ar:
            passado = self.eleger_o_controle(candidato, conectados)
            if passado.ok:
                return passado
        return self.devolver_o_microfone()

    def eleger_por_uniq(self, uniq: str, **_kw: Any) -> _Resultado:
        return self.eleger_o_controle(uniq, [])


class _Kernel(ComSinoDoMic, FakeController):  # type: ignore[misc]

    def __init__(
        self, uniqs: tuple[str, ...] = (P4,), *, transportes: tuple[str, ...] = ()
    ) -> None:
        super().__init__()
        self.connect()
        self.uniqs = list(uniqs)
        self.transportes = dict(zip(uniqs, transportes or ("usb",) * len(uniqs), strict=False))
        self._kernel_mudo = dict.fromkeys(uniqs, False)
        self._firmware_mudo = dict.fromkeys(uniqs, False)
        self._seq = dict.fromkeys(uniqs, 0)
        self._pedido: dict[str, bool] = {}
        self._posse: dict[str, bool] = {}
        self.escritas_do_mudo: list[tuple[bool | None, str | None]] = []
        self.varreduras: list[float] = []
        self.apertos = 0

    def apertar(self, uniq: str) -> None:
        self.apertos += 1
        self._pedido[uniq] = not self._firmware_mudo[uniq]
        self._posse.pop(uniq, None)
        self._seq[uniq] += 1
        self._kernel_mudo[uniq] = not self._kernel_mudo[uniq]
        self._firmware_mudo[uniq] = self._kernel_mudo[uniq]
        self.tocar_o_sino_do_mic()

    def bordas_do_mic(self) -> dict[str, tuple[int, bool, float | None]]:
        self.varreduras.append(time.monotonic())
        return {
            u: (self._seq[u], self._pedido.get(u, self._firmware_mudo[u]), None)
            for u in self.uniqs
        }

    def audio_status_for(self, uniq: str | None = None) -> dict[str, bool] | None:
        uniq = norm_mac(str(uniq or "")) or uniq
        if uniq not in self._firmware_mudo:
            return None
        return {"fone_plugado": False, "mic_externo": False,
                "mic_mudo": self._firmware_mudo[uniq]}

    def set_microphone_mute(self, muted: bool | None, *, uniq: str | None = None) -> bool:
        uniq = norm_mac(str(uniq or "")) or uniq
        self.escritas_do_mudo.append((muted, uniq))
        if uniq not in self._firmware_mudo:
            return False
        if muted is None:
            self._posse.pop(uniq, None)
        else:
            self._posse[uniq] = bool(muted)
            self._firmware_mudo[uniq] = bool(muted)
            self._kernel_mudo[uniq] = bool(muted)
        return True

    def microphone_mute_for(self, uniq: str | None = None) -> bool | None:
        uniq = norm_mac(str(uniq or "")) or uniq
        return self._posse.get(str(uniq))

    def report(self, uniq: str) -> None:
        if uniq in self._posse:
            self._firmware_mudo[uniq] = self._posse[uniq]
            self._kernel_mudo[uniq] = self._posse[uniq]

    def set_mic_led(self, aceso: bool, *, uniq: str | None = None) -> None:
        self.mic_led_history.append(bool(aceso))

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [{"uniq": u, "connected": True, "transport": self.transportes.get(u, "usb")}
                for u in self.uniqs]

    def alvos_conectados(self) -> dict[str, str | None]:
        return {f"hidraw{i}": u for i, u in enumerate(self.uniqs)}

    def mudo_no_firmware(self, uniq: str) -> bool:
        return self._firmware_mudo[uniq]

    def mudos_escritos(self, uniq: str) -> list[bool | None]:
        return [m for m, u in self.escritas_do_mudo if u == uniq]


class _Config:
    mic_button_toggles_system = True

    def __init__(self) -> None:
        self.bt_mic_recusados: Any = lambda: frozenset()


class _Daemon:
    def __init__(self, backend: _Kernel, store: StateStore, eleitor: _Eleitor) -> None:
        self.bus = EventBus()
        self.config = _Config()
        self.controller = backend
        self.store = store
        self._eleitor_de_microfone = eleitor
        self._tasks: list[asyncio.Task[Any]] = []
        self._parando = False
        self.apply_profile_mic = types.MethodType(lifecycle.Daemon.apply_profile_mic, self)

    def _is_stopping(self) -> bool:
        return self._parando

    def is_paused(self) -> bool:
        return False

    def is_native_mode(self) -> bool:
        return False

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        await asyncio.sleep(0)
        return fn(*args)


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    profiles_dir(ensure=True)
    registro = RegistroDePedidosDeCanal()
    sub = BtMicSubsystem(registro=registro)
    monkeypatch.setattr(elm, "outra_captura_elegivel", lambda *_a: None)
    anterior_pedidor = elm.registrar_pedidor_de_canal(sub.pedir_canal)
    anteriores = elm.registrar_dizedor_do_no_ar(
        sub.no_ar, sub.esquecer_a_palavra, sub.palavra_no_ar
    )
    monkeypatch.setattr(
        hotkey, "_ler_o_canal",
        lambda uniq: {"fonte": f"hefesto_mic_{uniq[-6:]}", "canal_ativo": False,
                      "canal_mudo": False, "volume_captura": 100},
    )

    class Casa:
        subsystem = sub

        def perfil(self, nome: str, *, mic: dict[str, Any] | None = None,
                   por_peca: dict[str, Any] | None = None) -> None:
            dados: dict[str, Any] = {"name": nome, "match": MatchManual()}
            if mic is not None:
                dados["mic"] = {"button_toggles_system": True, **mic}
            if por_peca is not None:
                dados["controllers"] = por_peca
            loader.save_profile(Profile(**dados), origem="regua")

        def mic_no_disco(self, nome: str, uniq: str) -> dict[str, Any] | None:
            arquivo = profiles_dir() / f"{nome.lower()}.json"
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
            dele = (dados.get("controllers") or {}).get(uniq) or {}
            mic = dele.get("mic")
            return mic if isinstance(mic, dict) else None

        def calar_no_dono(self, *uniqs: str) -> None:
            for uniq in uniqs:
                assert maquina.gravar_o_mudo_do_microfone(uniq, True)

        def mudo_no_dono(self, uniq: str) -> bool | None:
            return maquina.mudo_do_microfone(uniq)

        def daemon(self, uniqs: tuple[str, ...] = (P4,), *, ativo: str = FREESTYLE,
                   store: StateStore | None = None, elege_ok: bool = True,
                   transportes: tuple[str, ...] = ()) -> _Daemon:
            if store is None:
                store = StateStore()
                store.set_active_profile(ativo)
            d = _Daemon(_Kernel(uniqs, transportes=transportes), store, _Eleitor(elege_ok=elege_ok))
            sub._config = d.config
            return d

    try:
        yield Casa()
    finally:
        elm.registrar_pedidor_de_canal(anterior_pedidor)
        elm.registrar_dizedor_do_no_ar(*anteriores)


async def _drenar(segundos: float) -> None:
    fim = asyncio.get_running_loop().time() + segundos
    while asyncio.get_running_loop().time() < fim:
        await asyncio.sleep(0.01)


async def _ate(condicao: Any, teto_s: float, porque: str) -> None:
    fim = asyncio.get_running_loop().time() + teto_s
    while not condicao():
        assert asyncio.get_running_loop().time() < fim, porque
        await asyncio.sleep(0.005)


async def _reconectar(daemon: _Daemon, uniq: str) -> bool:
    daemon.controller._firmware_mudo[uniq] = False
    daemon.controller._kernel_mudo[uniq] = False
    daemon.controller._posse.pop(uniq, None)
    await connection.reapply_mic_after_connect(daemon, uniq=uniq)
    return bool(await hotkey.nascer_no_ar(daemon, uniq))


