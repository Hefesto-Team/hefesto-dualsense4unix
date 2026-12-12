from __future__ import annotations

import asyncio
import pathlib
import re
import sys
from types import SimpleNamespace
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
for _p in (str(RAIZ / "src"), str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from hefesto_dualsense4unix.core.led_control import player_slot_color

MACS = [f"AA:BB:CC:00:00:0{n}" for n in (1, 2, 3, 4)]
UNIQS = [m.replace(":", "").lower() for m in MACS]
PREFS = ("p1", "p2", "p3", "p4")
VIAS = ("usb", "usb", "bt", "bt")
NOME = "regua-marca"
GLOBAL = (40, 80, 180)
BRILHO_GLOBAL = 0.82
LARANJA = (255, 128, 0)
BRANCO = (255, 255, 255)
COR_DELE = {1: player_slot_color(1), 2: LARANJA, 3: BRANCO, 4: player_slot_color(4)}


def _hexa(rgb: Any) -> str:
    return "#" + "".join(f"{int(c):02X}" for c in tuple(rgb)[:3])


@pytest.fixture
def a04():
    from pacotes import a04_iluminacao

    return a04_iluminacao


@pytest.fixture
def pac():
    import pacotes

    return pacotes


def _handle_falso() -> Any:
    from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

    return SimpleNamespace(
        connected=True, triggerL=DSTrigger(), triggerR=DSTrigger(),
        light=DSLight(), audio=DSAudio(),
        _raw_trigger_left=None, _raw_trigger_right=None)


def _no(raiz: pathlib.Path, n: int) -> Any:
    from hefesto_dualsense4unix.core.sysfs_leds import SysfsLedNode

    base = raiz / "sys" / f"ds{n}"
    ind = base / "rgb:indicator"
    ind.mkdir(parents=True, exist_ok=True)
    (ind / "multi_intensity").write_text("0 0 0\n")
    (ind / "brightness").write_text("0\n")
    jogadores = []
    for j in range(1, 6):
        d = base / f"white:player-{j}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "brightness").write_text("0\n")
        jogadores.append(str(d))
    return SysfsLedNode(str(ind), jogadores)


class PonteDoDaemon:
    def __init__(self, mesa: Mesa) -> None:
        self.mesa = mesa
        self.enviados: list[dict[str, Any]] = []

    def led_set_detalhado(self, rgb: Any, brightness: float | None = None,
                          uniq: str | None = None) -> dict[str, Any]:
        from hefesto_dualsense4unix.app.ipc_bridge import _payload_led_set

        payload = _payload_led_set(tuple(rgb), brightness, uniq)
        self.enviados.append(payload)
        return self.mesa.rodar(self.mesa.server._handle_led_set(payload))

    def __getattr__(self, nome: str) -> Any:
        raise AttributeError(f"a régua não previu a aba chamar a ponte em {nome!r}")


class Mesa:
    def __init__(self, raiz: pathlib.Path, pac: Any, a04: Any, *,
                 alvo: str = "todos") -> None:
        from hefesto_dualsense4unix.core import backend_pydualsense as bp
        from hefesto_dualsense4unix.core.controller import ControllerState
        from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
        from hefesto_dualsense4unix.daemon.state_store import StateStore
        from hefesto_dualsense4unix.daemon.subsystems.identity import (
            get_identity_registry,
            make_auto_output_provider,
        )
        from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile
        from hefesto_dualsense4unix.profiles.manager import ProfileManager
        from hefesto_dualsense4unix.profiles.schema import LedsConfig, MatchAny, Profile

        self.pac, self.a04 = pac, a04
        self.loop = asyncio.new_event_loop()
        save_profile(Profile(
            name=NOME, match=MatchAny(),
            leds=LedsConfig(lightbar=GLOBAL, lightbar_brightness=BRILHO_GLOBAL,
                            auto_player_colors=True)), origem="regua")
        registro = get_identity_registry()
        registro.sync_connected(UNIQS)
        registro.liberar_as_lampadas()
        from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

        leitor = EvdevReader(device_path=raiz / "sem-evdev")
        leitor._device_path = None
        self.ctl = bp.PyDualSenseController(evdev_reader=leitor)
        self.ctl._handles = {m: _handle_falso() for m in MACS}
        self.ctl._sysfs = {m: _no(raiz, n) for n, m in enumerate(MACS, start=1)}
        self.ctl.set_auto_output_provider(make_auto_output_provider(registro))
        self.ctl.set_game_authority_provider(lambda: "daemon")
        store = StateStore()
        store.update_controller_state(ControllerState(
            battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="usb"))
        self.pm = ProfileManager(controller=self.ctl, store=store)
        self._perfil = lambda: load_profile(NOME)
        self.pm.apply(self._perfil(), origin="system")
        self.server = IpcServer(controller=self.ctl, store=store,
                                profile_manager=self.pm,
                                socket_path=raiz / "nao-abre.sock")
        self.ponte = PonteDoDaemon(self)
        self.alvo = alvo
        self.rodar(self.server._handle_controller_target_set(
            {"index": None} if alvo == "todos" else {"uniq": UNIQS[1]}))
        self.clicar_no_tom(2, LARANJA)
        self.clicar_no_tom(3, BRANCO)

    def rodar(self, corotina: Any) -> Any:
        return self.loop.run_until_complete(corotina)

    def fechar(self) -> None:
        self.loop.close()

    def reaplicar_o_perfil(self) -> None:
        self.pm.apply(self._perfil(), origin="system")

    def publicado(self) -> list[dict[str, Any]]:
        from hefesto_dualsense4unix.daemon import ipc_handlers as ih

        self.server._lightbar_read_cache = {}
        nos: dict[str, Any] = {}
        escritos: dict[str, Any] = {}
        for chave, no in self.ctl._sysfs.items():
            u = ih._norm_uniq(chave)
            if u is not None and no is not None:
                nos[u] = no
        for chave, cru in (getattr(self.ctl, "_sysfs_written", None) or {}).items():
            u = ih._norm_uniq(chave)
            rgb = ih._rgb_or_none(cru)
            if u is not None and rgb is not None:
                escritos[u] = rgb
        saida = []
        for i, (u, via) in enumerate(zip(UNIQS, VIAS, strict=True)):
            rgb, aceso, fonte = self.server._lightbar_for_uniq(u, nos, escritos)
            saida.append({
                "uniq": u, "index": i, "player": i + 1, "player_slot": i + 1,
                "connected": True, "is_primary": i == 0, "transport": via,
                "lightbar_rgb": list(rgb) if rgb is not None else None,
                "lightbar_on": aceso, "lightbar_source": fonte,
                "lightbar_disputada": False,
            })
        return saida

    def ctx(self, conectados: list[dict[str, Any]] | None = None) -> Any:
        conectados = self.publicado() if conectados is None else conectados
        mesa = [{"pref": p, "uniq": u, "jogador": n, "cor": "white",
                 "nome": "DualSense", "via": v.upper(), "transporte": v}
                for n, (p, u, v) in enumerate(zip(PREFS, UNIQS, VIAS, strict=True), 1)]
        return self.pac.Contexto(
            state={"active_profile": NOME, "controllers": conectados,
                   "output_target_index": None if self.alvo == "todos" else 1},
            mesa=mesa, conectados=conectados, estados={})

    def gravar_o_brilho(self, n: int, fracao: float) -> None:
        from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile

        prof = load_profile(NOME)
        chave = self.a04.chave_do_override(UNIQS[n - 1])
        dele = prof.controllers[chave]
        leds = dele.leds.model_copy(update={"lightbar_brightness": fracao})
        save_profile(prof.model_copy(update={"controllers": {
            **prof.controllers, chave: dele.model_copy(update={"leds": leds})}}),
            origem="regua")

    def clicar_no_tom(self, n: int, rgb: tuple[int, int, int]) -> None:
        self.a04.cor(self.ctx(), {"uniq": UNIQS[n - 1], "hex": _hexa(rgb)[1:],
                                  "tipo": "button", "evento": "click"}, self.ponte)

    def fossilizar(self, n: int, escolhida_para: int, *, reaplicar: bool = True) -> None:
        from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile

        prof = load_profile(NOME)
        chave = self.a04.chave_do_override(UNIQS[n - 1])
        dele = prof.controllers[chave]
        leds = dele.leds.model_copy(update={
            "lightbar": player_slot_color(escolhida_para), "lightbar_para_o_numero": None})
        save_profile(prof.model_copy(update={"controllers": {
            **prof.controllers, chave: dele.model_copy(update={"leds": leds})}}),
            origem="regua")
        if reaplicar:
            self.pm.apply(self._perfil(), origin="manual")

    def carimbar_para(self, n: int, escolhida_para: int, *, reaplicar: bool = True) -> None:
        from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile

        prof = load_profile(NOME)
        chave = self.a04.chave_do_override(UNIQS[n - 1])
        dele = prof.controllers[chave]
        leds = dele.leds.model_copy(update={"lightbar_para_o_numero": escolhida_para})
        save_profile(prof.model_copy(update={"controllers": {
            **prof.controllers, chave: dele.model_copy(update={"leds": leds})}}),
            origem="regua")
        if reaplicar:
            self.pm.apply(self._perfil(), origin="manual")

    def gravar_sem_procedencia(self, n: int, rgb: tuple[int, int, int]) -> None:
        from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile
        from hefesto_dualsense4unix.profiles.schema import ControllerOverrides, LedsConfig

        prof = load_profile(NOME)
        chave = self.a04.chave_do_override(UNIQS[n - 1])
        dele = prof.controllers.get(chave) or ControllerOverrides()
        save_profile(prof.model_copy(update={"controllers": {
            **prof.controllers,
            chave: dele.model_copy(update={"leds": LedsConfig(lightbar=rgb)})}}),
            origem="regua")
        self.pm.apply(self._perfil(), origin="manual")

    def desligar_a_paleta(self, global_rgb: tuple[int, int, int]) -> None:
        from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile

        prof = load_profile(NOME)
        leds = prof.leds.model_copy(update={"auto_player_colors": False,
                                            "lightbar": global_rgb})
        save_profile(prof.model_copy(update={"leds": leds}), origem="regua")
        self.pm.apply(self._perfil(), origin="manual")

    def soltar(self, n: int, pct: int,
               tique: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        antes = self.publicado() if tique is None else tique
        self.a04.brilho(self.ctx(antes), {"uniq": UNIQS[n - 1], "valor": str(pct),
                                          "tipo": "input", "evento": "change"},
                        self.ponte)
        return antes

    def fora_do_lugar(self, conectados: list[dict[str, Any]] | None = None,
                      cores: dict[int, tuple[int, int, int]] | None = None) -> list[str]:
        cor_de = COR_DELE if cores is None else cores
        pacote = self.a04.pacote(self.ctx(conectados))
        guia = [_hexa(t) for t in self.a04.tons_da_guia()]
        erros = []
        for n, u in enumerate(UNIQS, start=1):
            coluna = pacote["colunas"][u]
            casas = re.findall(r'<button class="([^"]*)"', coluna["tons"])
            assert len(casas) == len(guia), "a fileira não tem as casas da guia"
            borda = [guia[i] for i, c in enumerate(casas) if "on" in c.split()]
            xis = sorted(guia[i] for i, c in enumerate(casas) if "tomado" in c.split())
            dele = _hexa(cor_de[n])
            dos_outros = sorted(_hexa(cor_de[k]) for k in cor_de if k != n)
            if borda != [dele]:
                erros.append(f"P{n}: a borda está em {borda}, e a cor dele é {dele}")
            if xis != dos_outros:
                erros.append(f"P{n}: o X está em {xis}, e as dos outros são {dos_outros}")
            if coluna["hex"] != dele:
                erros.append(f"P{n}: a caixa diz {coluna['hex']}, e a cor dele é {dele}")
        return erros


