from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import evdev_reader as er_mod
from hefesto_dualsense4unix.daemon.subsystems import external_identity as ei_mod
from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
from hefesto_dualsense4unix.daemon.subsystems.external_identity import (
    LED_MIN_INTERVAL_SEC,
    ExternalIdentityRegistry,
    ExternalImuEnabler,
    ExternalLedSync,
)

MAC_A = "aa:bb:cc:00:be:ef"
MAC_B = "aa:bb:cc:00:be:f0"
MAC_DS = "aa:bb:cc:00:00:01"
MAC_DS_B = "aa:bb:cc:00:00:02"
MAC_DS_C = "aa:bb:cc:00:00:03"

_KEY_A = MAC_A.replace(":", "")

BOOT = "boot-atual"


@pytest.fixture(autouse=True)
def _hermetico(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    target = tmp_path / "config"

    def fake_config_dir(ensure: bool = False) -> Path:
        if ensure:
            target.mkdir(parents=True, exist_ok=True)
        return target

    monkeypatch.setattr(xdg_paths, "config_dir", fake_config_dir)
    monkeypatch.setattr(ei_mod, "_read_boot_id", lambda: BOOT)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: BOOT)
    return target


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora

    def passar_o_prazo(self) -> None:
        self.agora += id_mod.prazo_do_lugar_guardado() + 1.0


def _arquivo(tmp_path: Path) -> Path:
    return tmp_path / "config" / "controllers.json"


def _fila_no_disco(tmp_path: Path, kind: str) -> dict[str, int]:
    dados = json.loads(_arquivo(tmp_path).read_text(encoding="utf-8"))
    return {
        str(e["addr"]): int(e["rank"])
        for e in dados[id_mod.ORDER_FIELD]
        if isinstance(e, dict) and e.get("kind") == kind
    }


def _gravar_fila(
    tmp_path: Path,
    *,
    dualsense: dict[str, int] | None = None,
    externos: dict[str, int] | None = None,
    version: object = None,
    boot: str = BOOT,
) -> None:
    entradas: list[dict[str, object]] = [
        {"addr": addr, "kind": id_mod.KIND_DUALSENSE, "rank": rank}
        for addr, rank in (dualsense or {}).items()
    ]
    entradas += [
        {"addr": addr, "kind": id_mod.KIND_EXTERNAL, "rank": rank}
        for addr, rank in (externos or {}).items()
    ]
    _arquivo(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    _arquivo(tmp_path).write_text(
        json.dumps(
            {
                "version": (
                    id_mod.CONTROLLERS_SCHEMA_VERSION if version is None else version
                ),
                "boot_id": boot,
                id_mod.ORDER_FIELD: entradas,
            }
        ),
        encoding="utf-8",
    )


def test_slot_comeca_acima_da_reserva_dos_dualsense() -> None:
    r = ExternalIdentityRegistry()
    assert r.slot_for(MAC_A, reserve=2) == 3
    assert r.slot_for(MAC_B, reserve=2) == 4
    assert r.slot_for(MAC_A, reserve=2) == 3


def test_disconnect_reserva_e_replug_recupera_o_numero() -> None:
    r = ExternalIdentityRegistry()
    assert r.slot_for(MAC_A, reserve=1) == 2
    r.sync_connected([])
    assert r.peek(MAC_A) == 2, "a reserva mantém o número do uniq"
    r.sync_connected([MAC_A])
    assert r.slot_for(MAC_A, reserve=1) == 2


def test_reserva_maior_depois_nao_renumera_slot_ja_atribuido() -> None:
    r = ExternalIdentityRegistry()
    assert r.slot_for(MAC_A, reserve=1) == 2
    assert r.slot_for(MAC_A, reserve=5) == 2
    assert r.slot_for(MAC_B, reserve=5) == 6


def test_dualsense_novo_nao_colide_com_slot_de_externo() -> None:
    ds = id_mod.ControllerIdentityRegistry()
    ext = ExternalIdentityRegistry()
    ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))

    assert ds.slot_for(MAC_DS) == 1
    assert ds.slot_for(MAC_DS_B) == 2
    assert ext.slot_for(MAC_A, reserve=2) == 3
    assert ds.slot_for(MAC_DS_C) == 4
    assert ds.slot_for(MAC_DS) == 1
    assert ds.slot_for(MAC_DS_B) == 2
    assert ext.peek(MAC_A) == 3


def test_peek_e_leitura_pura() -> None:
    r = ExternalIdentityRegistry()
    assert r.peek(MAC_A) is None
    assert r.snapshot() == {}, "peek jamais atribui slot"
    assert r.peek(None) is None
    assert r.peek("") is None


def test_compact_reescreve_so_as_chaves_do_mapping() -> None:
    r = ExternalIdentityRegistry()
    r.slot_for(MAC_A, reserve=0)
    r.slot_for(MAC_B, reserve=0)
    key_a, key_b = MAC_A.replace(":", ""), MAC_B.replace(":", "")
    r.compact({key_a: 5, "aabbcc00ff00": 9})
    assert r.snapshot() == {key_a: 5, key_b: 2}


def test_compact_persiste_no_disco_quando_muda(tmp_path: Path) -> None:
    r = ExternalIdentityRegistry()
    r.slot_for(MAC_A, reserve=0)
    r.sync_connected([MAC_A])
    key_a = MAC_A.replace(":", "")
    r.compact({key_a: 7})
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {key_a: 7}


def test_identidade_sem_mac_e_volatil_nunca_persistida(tmp_path: Path) -> None:
    r = ExternalIdentityRegistry()
    assert r.slot_for("path:/dev/input/event9", reserve=0) == 1
    r.slot_for(MAC_A, reserve=0)
    r.sync_connected([MAC_A])
    assert list(_fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL)) == [
        MAC_A.replace(":", "")
    ]


def test_persistencia_atravessa_o_boot_e_so_o_schema_renumera(
    tmp_path: Path,
) -> None:
    r = ExternalIdentityRegistry()
    r.slot_for(MAC_A, reserve=2)
    r.sync_connected([MAC_A])

    novo = ExternalIdentityRegistry()
    novo.load()
    assert novo.snapshot() == {_KEY_A: 3}, "restart do daemon preserva o lugar"
    assert novo.slot_for(MAC_A, reserve=2) == 3

    data = json.loads(_arquivo(tmp_path).read_text(encoding="utf-8"))
    data["boot_id"] = "boot-antigo"
    _arquivo(tmp_path).write_text(json.dumps(data), encoding="utf-8")
    outro_boot = ExternalIdentityRegistry()
    outro_boot.load()
    assert outro_boot.snapshot() == {_KEY_A: 3}

    data["version"] = 0
    _arquivo(tmp_path).write_text(json.dumps(data), encoding="utf-8")
    frio = ExternalIdentityRegistry()
    frio.load()
    assert frio.snapshot() == {}
    assert frio.peek(MAC_A) is None


def test_schema_antigo_nao_ressuscita_pelo_save_do_outro_lado(
    tmp_path: Path,
) -> None:
    _gravar_fila(
        tmp_path,
        dualsense={MAC_DS.replace(":", ""): 2},
        externos={_KEY_A: 1},
        version=2,
    )

    ds = id_mod.ControllerIdentityRegistry()
    ds.load()
    ext = ExternalIdentityRegistry()
    ext.load()
    assert ds.snapshot() == {} and ext.snapshot() == {}, "schema velho recusado"

    ds.sync_connected([MAC_DS])
    data = json.loads(_arquivo(tmp_path).read_text(encoding="utf-8"))
    assert data["version"] == id_mod.CONTROLLERS_SCHEMA_VERSION
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {}, (
        "a fila velha do outro registro não pode ser recarimbada"
    )

    ds2 = id_mod.ControllerIdentityRegistry()
    ds2.load()
    ext2 = ExternalIdentityRegistry()
    ext2.load()
    assert ds2.snapshot() == {MAC_DS.replace(":", ""): 1}
    assert ext2.snapshot() == {}
    assert ext2.slot_for(MAC_A, reserve=1) == 2


def test_os_dois_registros_gravam_a_mesma_versao_de_schema(tmp_path: Path) -> None:
    ext = ExternalIdentityRegistry()
    ext.slot_for(MAC_A, reserve=0)
    ext.sync_connected([MAC_A])
    data = json.loads(_arquivo(tmp_path).read_text(encoding="utf-8"))
    assert data["version"] == id_mod.CONTROLLERS_SCHEMA_VERSION

    ds = id_mod.ControllerIdentityRegistry()
    ds.sync_connected([MAC_DS])
    data = json.loads(_arquivo(tmp_path).read_text(encoding="utf-8"))
    assert data["version"] == id_mod.CONTROLLERS_SCHEMA_VERSION
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {_KEY_A: 1}, (
        "as entradas do outro registro foram preservadas"
    )


def test_namespaces_coexistem_no_mesmo_arquivo(tmp_path: Path) -> None:
    ds = id_mod.ControllerIdentityRegistry()
    ds.slot_for(MAC_DS)
    ds.sync_connected([MAC_DS])

    ext = ExternalIdentityRegistry()
    ext.slot_for(MAC_A, reserve=1)
    ext.sync_connected([MAC_A])

    assert _fila_no_disco(tmp_path, id_mod.KIND_DUALSENSE) == {
        MAC_DS.replace(":", ""): 1
    }
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {
        MAC_A.replace(":", ""): 2
    }

    ds2 = id_mod.ControllerIdentityRegistry()
    ds2.load()
    ds2.slot_for(MAC_DS)
    ds2.sync_connected([MAC_DS])
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {
        MAC_A.replace(":", ""): 2
    }
    assert _fila_no_disco(tmp_path, id_mod.KIND_DUALSENSE) == {
        MAC_DS.replace(":", ""): 1
    }


def _entry(uniq: str | None, hidraw: str | None, path: str) -> dict[str, Any]:
    return {
        "name": "Nintendo Co., Ltd. Pro Controller",
        "vid": "057e",
        "pid": "2009",
        "bus": "bluetooth",
        "uniq": uniq,
        "driver": "nintendo",
        "evdev_path": path,
        "hidraw": hidraw,
    }


@pytest.fixture()
def led_escritas(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    monkeypatch.setattr(ei_mod, "EXTERNAL_PLAYER_LED_ENABLED", True)
    escritas: list[tuple[str, int]] = []
    monkeypatch.setattr(
        leds_mod,
        "apply_player_number",
        lambda hidraw, slot, *a, **k: (escritas.append((hidraw, slot)), True)[1],
    )
    return escritas


def _sync(
    monkeypatch: pytest.MonkeyPatch,
    inventario: list[dict[str, Any]],
    *,
    ds_slots: dict[str, int] | None = None,
    authority: str | None = None,
    auto_enabled: bool = True,
) -> ExternalLedSync:
    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [dict(e) for e in inventario],
    )
    identity_registry = SimpleNamespace(
        snapshot=lambda: dict(ds_slots or {}), auto_enabled=auto_enabled
    )
    daemon_kwargs: dict[str, Any] = {"identity_registry": identity_registry}
    if authority is not None:
        daemon_kwargs["display_authority"] = authority
    daemon = SimpleNamespace(**daemon_kwargs)
    return ExternalLedSync(daemon, ExternalIdentityRegistry())


def test_tick_escreve_uma_vez_e_cacheia_por_valor(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        ds_slots={"m1": 1, "m2": 2},
    )

    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 3)]

    for i in range(1, 6):
        sync.tick(now=float(i * 10))
    assert led_escritas == [("/dev/hidraw6", 3)], (
        "poll repetido sem mudança não pode escrever LED de novo"
    )


def test_tick_rate_limita_por_dispositivo(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    sync = _sync(monkeypatch, [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")])
    tentativas: list[float] = []

    def falha(_hidraw: str, _slot: int, *a: Any, **k: Any) -> bool:
        tentativas.append(1.0)
        return False

    monkeypatch.setattr(leds_mod, "apply_player_number", falha)
    sync.tick(now=0.0)
    sync.tick(now=LED_MIN_INTERVAL_SEC / 2)
    assert len(tentativas) == 1
    sync.tick(now=LED_MIN_INTERVAL_SEC + 0.1)
    assert len(tentativas) == 2


def test_tick_replug_com_hidraw_novo_reescreve(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    inventario = [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")]
    sync = _sync(monkeypatch, inventario)
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]

    monkeypatch.setattr(er_mod, "discover_external_gamepads", lambda: [])
    sync.tick(now=10.0)
    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [_entry(MAC_A, "/dev/hidraw9", "/dev/input/event300")],
    )
    sync.tick(now=20.0)
    assert led_escritas == [("/dev/hidraw6", 1), ("/dev/hidraw9", 1)], (
        "mesmo slot (reserva por uniq), nó novo reescrito"
    )


def test_tick_telemetria_external_led_written(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    eventos: list[tuple[str, dict[str, Any]]] = []

    class _SpyLogger:
        def info(self, evento: str, **kw: Any) -> None:
            eventos.append((evento, kw))

        def debug(self, *_a: Any, **_kw: Any) -> None: ...

        def warning(self, *_a: Any, **_kw: Any) -> None: ...

    monkeypatch.setattr(ei_mod, "logger", _SpyLogger())
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        ds_slots={"m1": 1},
    )
    sync.tick(now=0.0)

    escritos = [kw for ev, kw in eventos if ev == "external_led_written"]
    assert escritos == [{"slot": 2, "uniq": MAC_A, "hidraw": "/dev/hidraw6"}]


def test_externo_sem_mac_gui_bate_com_led_do_tick(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    import hefesto_dualsense4unix.daemon.ipc_handlers as ih_mod

    ds_snapshot = {"dsa": 1, "dsb": 2}
    monkeypatch.setattr(
        er_mod,
        "_evdev_owner_dir",
        lambda _p: "/sys/devices/usb1/1-2/1-2:1.0/0003:057E:2009.0004",
    )
    inventario = [_entry(None, "/dev/hidraw6", "/dev/input/event261")]
    sync = _sync(monkeypatch, inventario, ds_slots=ds_snapshot)

    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 3)]

    monkeypatch.setattr(ih_mod, "_steam_hidraw_holders", lambda: {})
    inv = ih_mod._external_inventory(
        dualsense_count=1, slot_resolver=sync._registry.peek
    )
    assert inv[0]["player_slot"] == 3, "GUI deve exibir o MESMO número do LED"


def test_externo_nao_rouba_o_slot_1_dos_dualsense_presentes(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    ds = id_mod.ControllerIdentityRegistry()
    ext = ExternalIdentityRegistry()
    ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
    )
    sync = ExternalLedSync(SimpleNamespace(identity_registry=ds), ext)

    ds.sync_connected([MAC_DS, MAC_DS_B])
    sync.tick(now=0.0)

    assert ds.snapshot() == {
        MAC_DS.replace(":", ""): 1,
        MAC_DS_B.replace(":", ""): 2,
    }, "os DualSense ocupam 1..N — existe Controle 1"
    assert ext.snapshot() == {_KEY_A: 3}, "o externo CONTINUA a contagem"
    assert led_escritas == [("/dev/hidraw6", 3)], "o LED bate com o número"


MAC_SINTETIZADO = "02:fe:00:20:09:03"
_KEY_SINTETIZADO = MAC_SINTETIZADO.replace(":", "")


def test_identidade_sintetizada_ganha_numero_mas_nunca_vai_ao_disco(
    tmp_path: Path,
) -> None:
    r = ExternalIdentityRegistry()
    assert r.slot_for(MAC_SINTETIZADO, reserve=2) == 3, "na mesa, tem número"
    r.slot_for(MAC_A, reserve=2)
    r.sync_connected([MAC_SINTETIZADO, MAC_A])

    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {_KEY_A: 4}, (
        "só MAC de hardware persiste; o sintético fica na sessão"
    )


def test_load_expulsa_identidade_sintetizada_ja_gravada(tmp_path: Path) -> None:
    _gravar_fila(
        tmp_path,
        dualsense={MAC_DS.replace(":", ""): 1, MAC_DS_B.replace(":", ""): 2},
        externos={_KEY_A: 3, _KEY_SINTETIZADO: 4},
    )

    ext = ExternalIdentityRegistry()
    ext.load()
    assert ext.snapshot() == {_KEY_A: 3}, "o fantasma não volta do disco"
    assert ext.peek(MAC_SINTETIZADO) is None

    ds = id_mod.ControllerIdentityRegistry()
    ds.load()
    assert ds.snapshot() == {
        MAC_DS.replace(":", ""): 1,
        MAC_DS_B.replace(":", ""): 2,
    }, "os DualSense certos NÃO são renumerados pela cura"

    ext.sync_connected([MAC_A])
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {_KEY_A: 3}
    assert _fila_no_disco(tmp_path, id_mod.KIND_DUALSENSE) == {
        MAC_DS.replace(":", ""): 1,
        MAC_DS_B.replace(":", ""): 2,
    }, "as entradas do outro registro sobrevivem à migração"


def test_identidade_sintetizada_ausente_solta_o_slot() -> None:
    r = ExternalIdentityRegistry()
    assert r.slot_for(MAC_SINTETIZADO, reserve=2) == 3
    r.sync_connected([MAC_SINTETIZADO])

    r.sync_connected([])
    assert r.peek(MAC_SINTETIZADO) == 3, "uma ausência só não renumera nada"

    r.sync_connected([])
    assert r.snapshot() == {}, "o slot volta para o pote"

    assert r.slot_for(MAC_B, reserve=2) == 3


def test_poda_nao_toca_reserva_de_mac_de_hardware() -> None:
    relogio = _Relogio()
    r = ExternalIdentityRegistry(clock=relogio)
    assert r.slot_for(MAC_A, reserve=2) == 3
    for _ in range(20):
        r.sync_connected([])
    assert r.snapshot() == {_KEY_A: 3}, "MAC de hardware ausente mantém o lugar"
    relogio.passar_o_prazo()
    assert r.slot_for(MAC_B, reserve=2) == 3
    assert r.snapshot()[MAC_B.replace(":", "")] == 4, "ninguém herda o lugar"


def test_dois_aparelhos_do_mesmo_oui_nunca_se_fundem() -> None:
    relogio = _Relogio()
    r = ExternalIdentityRegistry(clock=relogio)
    assert MAC_A[:8] == MAC_B[:8], "mesma OUI, aparelhos distintos"
    assert r.slot_for(MAC_A, reserve=2) == 3
    r.sync_connected([MAC_A])
    r.sync_connected([])
    relogio.passar_o_prazo()
    assert r.slot_for(MAC_B, reserve=2) == 3, "B é o 3 porque A não está na mesa"
    assert r.snapshot() == {_KEY_A: 3, MAC_B.replace(":", ""): 4}, (
        "o segundo NÃO herda o lugar 3 do primeiro"
    )


def test_quatro_controles_e_o_fantasma_do_outro_modo_ninguem_no_slot_5(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    led_escritas: list[tuple[str, int]],
) -> None:
    _gravar_fila(
        tmp_path,
        dualsense={MAC_DS.replace(":", ""): 1, MAC_DS_B.replace(":", ""): 2},
        externos={_KEY_A: 3, _KEY_SINTETIZADO: 4},
    )

    ds = id_mod.ControllerIdentityRegistry()
    ds.load()
    ext = ExternalIdentityRegistry()
    ext.load()
    ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [
            _entry(MAC_A, "/dev/hidraw0", "/dev/input/event2"),
            _entry(MAC_B, "/dev/hidraw8", "/dev/input/event259"),
        ],
    )
    sync = ExternalLedSync(SimpleNamespace(identity_registry=ds), ext)

    ds.sync_connected([MAC_DS, MAC_DS_B])
    sync.tick(now=0.0)

    numeros = sorted(ds.snapshot().values()) + sorted(ext.snapshot().values())
    assert numeros == [1, 2, 3, 4], (
        "4 controles na mesa ocupam 1..4 — ninguém no slot 5"
    )
    assert ext.peek(MAC_B) == 4
    assert led_escritas == [("/dev/hidraw0", 3), ("/dev/hidraw8", 4)]

    sync.tick(now=LED_MIN_INTERVAL_SEC * 2)
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {
        _KEY_A: 3,
        MAC_B.replace(":", ""): 4,
    }


def test_externo_sem_mac_conta_como_conectado(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    dono = "/sys/devices/usb1/1-2/1-2:1.0/0003:057E:2009.0004"
    monkeypatch.setattr(er_mod, "_evdev_owner_dir", lambda _p: dono)
    inventario = [_entry(None, "/dev/hidraw6", "/dev/input/event261")]
    sync = _sync(monkeypatch, inventario)
    for i in range(4):
        sync.tick(now=float(i * 10))

    key = f"dev:{dono}"
    assert sync._registry.snapshot() == {key: 1}, "o slot não some sob poda"
    assert sync._registry.snapshot_connected() == {key}
    assert sync._registry._volatile_absences == {}, (
        "quem está PRESENTE nunca arma o contador de ausências"
    )
    assert led_escritas == [("/dev/hidraw6", 1)], "e o LED não pisca de número"


def test_tick_enumeracao_quebrada_nao_derruba(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    def explode() -> list[dict[str, Any]]:
        raise RuntimeError("evdev sumiu")

    monkeypatch.setattr(er_mod, "discover_external_gamepads", explode)
    sync = ExternalLedSync(SimpleNamespace(), ExternalIdentityRegistry())
    sync.tick(now=0.0)
    assert led_escritas == []


VID_NINTENDO = 0x057E
PID_PRO_CONTROLLER = 0x2009
BUS_USB = 0x03

DONO_PRO = "/sys/devices/usb1/1-2/1-2:1.0/0003:057E:2009.0001"
DONO_CLONE = "/sys/devices/usb1/1-6/1-6:1.0/0003:057E:2009.0006"


def _uniq_sintetico(vid: int, pid: int, bus: int) -> str:
    octetos = (0x02, vid >> 8, vid & 0xFF, pid >> 8, pid & 0xFF, bus)
    return ":".join(f"{b:02X}" for b in octetos)


def _entry_degradado(path: str, hidraw: str) -> dict[str, Any]:
    entry = _entry(
        _uniq_sintetico(VID_NINTENDO, PID_PRO_CONTROLLER, BUS_USB), hidraw, path
    )
    entry["bus"] = "usb"
    return entry


def _donos(monkeypatch: pytest.MonkeyPatch, mapa: dict[str, str]) -> None:
    monkeypatch.setattr(er_mod, "_evdev_owner_dir", lambda p: mapa.get(p))


def test_identity_for_entry_e_a_mesma_chave_da_deduplicacao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    node_pro = "/dev/input/event30"
    node_clone = "/dev/input/event34"
    node_irmao = "/dev/input/event31"
    _donos(
        monkeypatch,
        {node_pro: DONO_PRO, node_irmao: DONO_PRO, node_clone: DONO_CLONE},
    )
    pro = _entry_degradado(node_pro, "/dev/hidraw2")
    clone = _entry_degradado(node_clone, "/dev/hidraw5")
    irmao = _entry_degradado(node_irmao, "/dev/hidraw2")

    assert pro["uniq"] == clone["uniq"], "premissa: o kernel dá o MESMO endereço"
    assert ei_mod.identity_for_entry(pro) == f"dev:{DONO_PRO}"
    assert ei_mod.identity_for_entry(pro) != ei_mod.identity_for_entry(clone)
    assert ei_mod.identity_for_entry(irmao) == ei_mod.identity_for_entry(pro)
    real = _entry(MAC_A, "/dev/hidraw2", node_clone)
    assert ei_mod.identity_for_entry(real) == _KEY_A
    carimbada = {**pro, ei_mod.EXTERNAL_IDENTITY_FIELD: "dev:veio-pronta"}
    assert ei_mod.identity_for_entry(carimbada) == "dev:veio-pronta"


def test_dois_clones_degradados_recebem_slots_e_leds_distintos(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    node_pro = "/dev/input/event30"
    node_clone = "/dev/input/event34"
    _donos(monkeypatch, {node_pro: DONO_PRO, node_clone: DONO_CLONE})
    inventario = [
        _entry_degradado(node_pro, "/dev/hidraw2"),
        _entry_degradado(node_clone, "/dev/hidraw5"),
    ]
    sync = _sync(monkeypatch, inventario)

    sync.tick(now=0.0)

    assert sync._registry.snapshot() == {
        f"dev:{DONO_PRO}": 1,
        f"dev:{DONO_CLONE}": 2,
    }, "dois aparelhos, dois slots"
    assert led_escritas == [("/dev/hidraw2", 1), ("/dev/hidraw5", 2)], (
        "e cada LED acende o SEU número"
    )


def test_clones_degradados_seguem_volateis_e_nunca_vao_ao_disco(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    node_pro = "/dev/input/event30"
    node_clone = "/dev/input/event34"
    _donos(monkeypatch, {node_pro: DONO_PRO, node_clone: DONO_CLONE})
    inventario = [
        _entry_degradado(node_pro, "/dev/hidraw2"),
        _entry_degradado(node_clone, "/dev/hidraw5"),
    ]
    sync = _sync(monkeypatch, inventario)

    sync.tick(now=0.0)
    sync.tick(now=LED_MIN_INTERVAL_SEC * 2)

    assert sorted(sync._registry.snapshot().values()) == [1, 2]
    assert not _arquivo(tmp_path).exists(), (
        "identidade de sessão jamais vai ao controllers.json"
    )


def test_dois_clones_degradados_chegam_distintos_na_gui(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    import hefesto_dualsense4unix.daemon.ipc_handlers as ih_mod
    from hefesto_dualsense4unix.app.actions.external_controllers import (
        external_key,
        slot_of,
    )

    node_pro = "/dev/input/event30"
    node_clone = "/dev/input/event34"
    _donos(monkeypatch, {node_pro: DONO_PRO, node_clone: DONO_CLONE})
    inventario = [
        _entry_degradado(node_pro, "/dev/hidraw2"),
        _entry_degradado(node_clone, "/dev/hidraw5"),
    ]
    sync = _sync(monkeypatch, inventario)
    sync.tick(now=0.0)

    monkeypatch.setattr(ih_mod, "_steam_hidraw_holders", lambda: {})
    inv = ih_mod._external_inventory(
        dualsense_count=0, slot_resolver=sync._registry.peek
    )

    assert [(e["hidraw"], slot_of(e, 0, i)) for i, e in enumerate(inv)] == (
        led_escritas
    )
    chaves = [external_key(e) for e in inv]
    assert len(set(chaves)) == 2
    achado = next(e for e in inv if external_key(e) == chaves[1])
    assert achado["hidraw"] == "/dev/hidraw5"


def test_um_aparelho_que_troca_de_node_nao_vira_controle_novo(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    dono = DONO_PRO
    primeiro = "/dev/input/event41"
    irmao = "/dev/input/event42"
    _donos(monkeypatch, {primeiro: dono, irmao: dono})
    sync = _sync(monkeypatch, [_entry(None, "/dev/hidraw2", primeiro)])
    sync.tick(now=0.0)

    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [_entry(None, "/dev/hidraw2", irmao)],
    )
    sync.tick(now=LED_MIN_INTERVAL_SEC * 2)

    assert sync._registry.snapshot() == {f"dev:{dono}": 1}, "continua UM aparelho"
    assert led_escritas == [("/dev/hidraw2", 1)], "sem renumerar, sem repintar"


def test_sem_fiacao_authority_ausente_e_byte_identico_ao_head(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    sync = _sync(monkeypatch, [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")])
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]
    sync.tick(now=10.0)
    assert led_escritas == [("/dev/hidraw6", 1)], "sem mudança, sem escrita"


def test_daemon_repinta_escritor_estrangeiro_detectado_por_classe_led(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, led_escritas: list[tuple[str, int]]
) -> None:
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    inst = "0003:057E:2009.000E"
    leds_root = tmp_path / "leds"
    for i in range(1, 5):
        node = leds_root / f"{inst}:green:player-{i}"
        node.mkdir(parents=True)
        (node / "brightness").write_text("0", encoding="ascii")
    monkeypatch.setattr(leds_mod, "LEDS_ROOT", str(leds_root))
    monkeypatch.setattr(leds_mod, "hid_instance_for_hidraw", lambda h: inst)

    eventos: list[tuple[str, dict[str, Any]]] = []

    class _SpyLogger:
        def info(self, evento: str, **kw: Any) -> None:
            eventos.append((evento, kw))

        def debug(self, *_a: Any, **_kw: Any) -> None: ...

        def warning(self, *_a: Any, **_kw: Any) -> None: ...

    monkeypatch.setattr(ei_mod, "logger", _SpyLogger())

    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        authority="daemon",
    )
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]

    for i, aceso in enumerate(["1", "0", "1", "0"], start=1):
        (leds_root / f"{inst}:green:player-{i}" / "brightness").write_text(
            aceso, encoding="ascii"
        )

    sync.tick(now=0.5)
    assert led_escritas == [("/dev/hidraw6", 1)], "<2s não repinta"

    sync.tick(now=2.1)
    assert led_escritas == [("/dev/hidraw6", 1), ("/dev/hidraw6", 1)]
    repintados = [kw for ev, kw in eventos if ev == "external_led_repintado"]
    assert repintados == [{"uniq": MAC_A, "intruso": -1}]


def test_daemon_leitura_falha_e_skip_como_hoje(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    monkeypatch.setattr(leds_mod, "hid_instance_for_hidraw", lambda h: None)
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        authority="daemon",
    )
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]
    sync.tick(now=10.0)
    assert led_escritas == [("/dev/hidraw6", 1)], "sem leitura, sem repaint"


def test_authority_game_numera_device_novo_mas_nao_corrige_cacheado(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        authority="game",
    )
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]

    sync._last_value[(MAC_A, "/dev/hidraw6")] = 99

    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [
            _entry(MAC_A, "/dev/hidraw6", "/dev/input/event261"),
            _entry(MAC_B, "/dev/hidraw7", "/dev/input/event262"),
        ],
    )
    sync.tick(now=5.0)
    assert led_escritas == [("/dev/hidraw6", 1), ("/dev/hidraw7", 2)], (
        "A cacheado (mesmo com cache divergente) fica intocado; B novo numera"
    )


def test_queda_game_para_daemon_reacende_incondicionalmente(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        authority="game",
    )
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]

    sync.tick(now=0.1)
    assert led_escritas == [("/dev/hidraw6", 1)]

    sync._daemon.display_authority = "daemon"
    sync.tick(now=0.2)
    assert led_escritas == [("/dev/hidraw6", 1), ("/dev/hidraw6", 1)]


def test_auto_numbers_off_para_de_escrever_e_limpa_cache(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    sync = _sync(monkeypatch, [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")])
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]

    sync._daemon.identity_registry.auto_numbers_enabled = False
    sync.tick(now=1.0)
    assert led_escritas == [("/dev/hidraw6", 1)], "OFF: zero escritas novas"
    assert sync._last_value == {}, "cache limpo enquanto OFF"

    sync._daemon.identity_registry.auto_numbers_enabled = True
    sync.tick(now=1.5)
    assert led_escritas == [("/dev/hidraw6", 1), ("/dev/hidraw6", 1)], (
        "OFF->ON reescreve"
    )


def test_auto_colors_off_nao_congela_a_numeracao_dos_externos(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        ds_slots={"m1": 1, "m2": 2},
        auto_enabled=False,
    )
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 3)], "cor OFF não cala o número"
    assert sync._registry.snapshot() == {_KEY_A: 3}


def test_numeracao_off_ainda_atribui_o_slot(
    monkeypatch: pytest.MonkeyPatch, led_escritas: list[tuple[str, int]]
) -> None:
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        ds_slots={"m1": 1},
    )
    sync._daemon.identity_registry.auto_numbers_enabled = False
    sync.tick(now=0.0)
    assert led_escritas == [], "numeração OFF: nenhuma escrita de LED"
    assert sync._registry.snapshot() == {_KEY_A: 2}, "mas o slot foi atribuído"


def test_wire_external_registry_exige_identity_registry() -> None:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
    from hefesto_dualsense4unix.testing import FakeController

    daemon = Daemon(
        controller=FakeController(transport="usb"),
        config=DaemonConfig(ipc_enabled=False, udp_enabled=False),
    )
    assert daemon.identity_registry is None
    daemon._wire_external_registry()
    assert daemon.external_registry is None
    assert daemon._external_led_sync is None


async def test_sync_external_leds_e_noop_sem_fiacao() -> None:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
    from hefesto_dualsense4unix.testing import FakeController

    daemon = Daemon(
        controller=FakeController(transport="usb"),
        config=DaemonConfig(ipc_enabled=False, udp_enabled=False),
    )
    await daemon._sync_external_leds()


MAC_NINTENDO_FAKE = "aa:bb:cc:00:99:01"

MAC_CLONE_8BITDO = "e4:17:d8:00:00:09"


def _imu_entry(uniq: str | None, hidraw: str | None, *, bus: str = "usb") -> dict[str, Any]:
    return {
        "name": "Nintendo Co., Ltd. Pro Controller",
        "vid": "057e",
        "pid": "2009",
        "bus": bus,
        "uniq": uniq,
        "driver": "nintendo",
        "evdev_path": "/dev/input/event7",
        "hidraw": hidraw,
    }


@pytest.fixture()
def oui_nintendo_forjada() -> str:
    from hefesto_dualsense4unix.core.linhagem_nintendo import e_pro_genuino

    assert e_pro_genuino(
        uniq=MAC_NINTENDO_FAKE,
        nome="Nintendo Co., Ltd. Pro Controller",
        vid="057e",
        pid="2009",
    ), "a faixa forjada tem de passar pelo predicado REAL, sem desvio nenhum"
    return "aabbcc"


@pytest.fixture()
def imu_escritas(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    chamadas: list[tuple[str, int]] = []

    def _fake(hidraw: str, *, packet_num: int = 0) -> bool:
        chamadas.append((hidraw, packet_num))
        return True

    monkeypatch.setattr(leds_mod, "enable_imu", _fake)
    return chamadas


class TestExternalImuEnabler:
    def test_oui_nintendo_real_usb_envia_uma_vez(
        self, oui_nintendo_forjada: str, imu_escritas: list[tuple[str, int]]
    ) -> None:
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == [("/dev/hidraw5", 0)]
        enabler.tick(inventario, now=100.0)
        enabler.tick(inventario, now=200.0)
        assert imu_escritas == [("/dev/hidraw5", 0)]

    def test_faixa_do_clone_zero_escrita(
        self, oui_nintendo_forjada: str, imu_escritas: list[tuple[str, int]]
    ) -> None:
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_CLONE_8BITDO, "/dev/hidraw5", bus="usb")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == []

    def test_bus_bluetooth_zero_escrita_fase1(
        self, oui_nintendo_forjada: str, imu_escritas: list[tuple[str, int]]
    ) -> None:
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="bluetooth")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == []

    def test_sem_uniq_zero_escrita(
        self, oui_nintendo_forjada: str, imu_escritas: list[tuple[str, int]]
    ) -> None:
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(None, "/dev/hidraw5", bus="usb")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == []

    def test_sem_hidraw_zero_escrita(
        self, oui_nintendo_forjada: str, imu_escritas: list[tuple[str, int]]
    ) -> None:
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_NINTENDO_FAKE, None, bus="usb")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == []

    def test_backoff_no_maximo_duas_tentativas_espacadas(
        self, oui_nintendo_forjada: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import hefesto_dualsense4unix.core.external_leds as leds_mod

        tentativas: list[float] = []

        def _falha(hidraw: str, *, packet_num: int = 0) -> bool:
            tentativas.append(1.0)
            return False

        monkeypatch.setattr(leds_mod, "enable_imu", _falha)
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")]

        enabler.tick(inventario, now=0.0)
        assert len(tentativas) == 1
        enabler.tick(inventario, now=1.0)
        assert len(tentativas) == 1
        enabler.tick(inventario, now=2.5)
        assert len(tentativas) == 2
        enabler.tick(inventario, now=100.0)
        assert len(tentativas) == 2

    def test_replug_reinicia_a_adocao(
        self, oui_nintendo_forjada: str, imu_escritas: list[tuple[str, int]]
    ) -> None:
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == [("/dev/hidraw5", 0)]

        enabler.tick([], now=10.0)
        enabler.tick(inventario, now=20.0)
        assert imu_escritas == [("/dev/hidraw5", 0), ("/dev/hidraw5", 0)]

    def test_telemetria_enviado_e_falhou(
        self, oui_nintendo_forjada: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        eventos: list[tuple[str, dict[str, Any]]] = []

        class _SpyLogger:
            def info(self, evento: str, **kw: Any) -> None:
                eventos.append(("info", evento, kw))

            def warning(self, evento: str, **kw: Any) -> None:
                eventos.append(("warning", evento, kw))

            def debug(self, *_a: Any, **_kw: Any) -> None: ...

        monkeypatch.setattr(ei_mod, "logger", _SpyLogger())

        import hefesto_dualsense4unix.core.external_leds as leds_mod

        monkeypatch.setattr(leds_mod, "enable_imu", lambda hidraw, **k: True)
        ok_enabler = ExternalImuEnabler()
        ok_enabler.tick(
            [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")], now=0.0
        )
        sucesso = [
            kw
            for nivel, ev, kw in eventos
            if nivel == "info" and ev == "external_imu_enable_enviado"
        ]
        assert sucesso == [
            {"uniq": "aabbcc009901", "bus": "usb", "tentativa": 1}
        ]

        eventos.clear()
        monkeypatch.setattr(leds_mod, "enable_imu", lambda hidraw, **k: False)
        falha_enabler = ExternalImuEnabler()
        falha_enabler.tick(
            [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")], now=0.0
        )
        falha = [
            kw
            for nivel, ev, kw in eventos
            if nivel == "warning" and ev == "external_imu_enable_falhou"
        ]
        assert falha == [{"uniq": "aabbcc009901", "bus": "usb", "tentativa": 1}]

    def test_enable_imu_explode_nunca_propaga(
        self, oui_nintendo_forjada: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import hefesto_dualsense4unix.core.external_leds as leds_mod

        def _explode(hidraw: str, **k: Any) -> bool:
            raise OSError("EIO")

        monkeypatch.setattr(leds_mod, "enable_imu", _explode)
        enabler = ExternalImuEnabler()
        enabler.tick(
            [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")], now=0.0
        )

    def test_tick_enumeracao_vazia_nao_levanta(self, oui_nintendo_forjada: str) -> None:
        ExternalImuEnabler().tick([], now=0.0)


class TestExternalLedSyncChamaImuEnabler:
    def test_tick_do_led_sync_dispara_enable_imu(
        self,
        monkeypatch: pytest.MonkeyPatch,
        oui_nintendo_forjada: str,
        imu_escritas: list[tuple[str, int]],
        led_escritas: list[tuple[str, int]],
    ) -> None:
        sync = _sync(
            monkeypatch,
            [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")],
        )
        sync.tick(now=0.0)
        assert imu_escritas == [("/dev/hidraw5", 0)]
        assert led_escritas == [("/dev/hidraw5", 1)]

    def test_auto_player_colors_off_nao_bloqueia_o_enable_imu(
        self,
        monkeypatch: pytest.MonkeyPatch,
        oui_nintendo_forjada: str,
        imu_escritas: list[tuple[str, int]],
    ) -> None:
        sync = _sync(
            monkeypatch,
            [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")],
            auto_enabled=False,
        )
        sync.tick(now=0.0)
        assert imu_escritas == [("/dev/hidraw5", 0)]
