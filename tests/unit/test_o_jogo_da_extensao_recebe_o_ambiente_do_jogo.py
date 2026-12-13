from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import tempfile
import threading
from collections.abc import Iterator, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.integrations import fora_do_servico
from hefesto_dualsense4unix.integrations.steam_launch_options import WRAPPER_HOME_RELPATH
from hefesto_dualsense4unix.mods import porta as porta_mod
from tests.unit.test_a_porta_abre_o_jogo_e_ajusta_por_controle import (
    JOGO as JOGO_DO_HOOKSHOT,
)
from tests.unit.test_a_porta_abre_o_jogo_e_ajusta_por_controle import (  # noqa: F401
    _entrar,
    _porta,
    lancador,
)

_RAIZ = Path(__file__).resolve().parents[2]
_WRAPPER = _RAIZ / "assets" / "hefesto-launch.sh"
_SONDA = 'printf "IGNORE=%s|HIDAPI=%s|JOGO=%s\\n" ' \
         '"$SDL_GAMECONTROLLER_IGNORE_DEVICES" "$SDL_JOYSTICK_HIDAPI" "${HEFESTO_JOGO:-}"'
JOGO = "jogo:azahar:zelda-oot.3ds"


class _Servico:

    def __init__(self, caminho: Path) -> None:
        self.pedidos: list[dict[str, Any]] = []
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(caminho))
        self._sock.listen(4)
        self._parar = threading.Event()
        self._fio = threading.Thread(target=self._servir, daemon=True)
        self._fio.start()

    def _servir(self) -> None:
        while not self._parar.is_set():
            try:
                self._sock.settimeout(0.2)
                con, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with con:
                try:
                    con.settimeout(1.0)
                    pedido = json.loads(con.recv(65536).decode("utf-8"))
                    self.pedidos.append(pedido.get("params", {}))
                    resposta = {"jsonrpc": "2.0", "id": pedido.get("id"),
                                "result": {"connected": True}}
                    con.sendall(json.dumps(resposta).encode("utf-8") + b"\n")
                except (OSError, ValueError):
                    pass

    def parar(self) -> None:
        self._parar.set()
        self._sock.close()
        self._fio.join(timeout=2)


@pytest.fixture
def casa(tmp_path: Path) -> Iterator[SimpleNamespace]:
    runtime = tmp_path / "rt"
    (runtime / "hefesto-dualsense4unix").mkdir(parents=True)
    mudos = runtime / "mudos"
    mudos.mkdir()
    for nome in ("system76-power", "busctl", "dbus-send"):
        (mudos / nome).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (mudos / nome).chmod(0o755)
    estado = tmp_path / "estado"
    pasta = estado / "hefesto-dualsense4unix" / "launch_env"
    pasta.mkdir(parents=True)
    (pasta / "default.env").write_text(
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6\n", encoding="utf-8")
    servico = _Servico(runtime / "hefesto-dualsense4unix" / "hefesto-dualsense4unix.sock")
    env = {"PATH": f"{mudos}:{os.environ.get('PATH', '/usr/bin:/bin')}",
           "HOME": str(tmp_path / "casa"), "XDG_RUNTIME_DIR": str(runtime),
           "XDG_STATE_HOME": str(estado), "XDG_CONFIG_HOME": str(tmp_path / "config")}
    try:
        yield SimpleNamespace(servico=servico, env=env, pasta=pasta, tmp=tmp_path)
    finally:
        servico.parar()


def _lancar(casa: SimpleNamespace, extra: dict[str, str]) -> str:
    feito = subprocess.run(
        ["sh", str(_WRAPPER), "sh", "-c", _SONDA], env={**casa.env, **extra},
        capture_output=True, text=True, timeout=15, check=False)
    assert feito.returncode == 0, feito.stderr
    return feito.stdout.strip()


def test_a_identidade_tem_uma_forma_so() -> None:
    assert le.jogo_de_fora("azahar", "zelda-oot.3ds") == JOGO
    for mod_id, chave in (("Azahar", "x"), ("azahar", "a/b"), ("azahar", "../x"),
                          ("azahar", "a:b"), ("azahar", ".oculto"), ("azahar", "a\nb"),
                          ("azahar", "x" * 121), ("a" * 33, "x"), ("azahar", "")):
        assert le.jogo_de_fora(mod_id, chave) is None, (mod_id, chave)


def test_o_jogo_da_extensao_pede_o_ambiente_da_chave_e_nasce_com_o_do_modo(
        casa: SimpleNamespace) -> None:
    saida = _lancar(casa, {"HEFESTO_JOGO": JOGO})
    assert casa.servico.pedidos[0] == {"jogo": JOGO}
    assert saida == "IGNORE=0x054c/0x0ce6|HIDAPI=|JOGO=", "a identidade passou adiante, ao jogo"


def test_o_arquivo_da_chave_vence_o_padrao(casa: SimpleNamespace) -> None:
    (casa.pasta / f"{JOGO}.env").write_text("SDL_JOYSTICK_HIDAPI=0\n", encoding="utf-8")
    assert _lancar(casa, {"HEFESTO_JOGO": JOGO}) == "IGNORE=|HIDAPI=0|JOGO="


def test_sem_nenhuma_das_duas_sai_como_hoje(casa: SimpleNamespace) -> None:
    assert _lancar(casa, {}) == "IGNORE=|HIDAPI=|JOGO="
    assert casa.servico.pedidos == []


@pytest.mark.parametrize("torta", [
    "jogo:Azahar:x", "jogo:azahar:a/b", "jogo:azahar:../x", "jogo:azahar:a:b",
    "jogo:azahar:.oculto", "jogo:azahar:", "jogo::x", "steam_app_1", "jogo:azahar:a b",
    "jogo:" + "a" * 33 + ":x", "jogo:azahar:" + "x" * 121,
])
def test_a_identidade_torta_nao_pede_nada(casa: SimpleNamespace, torta: str) -> None:
    assert _lancar(casa, {"HEFESTO_JOGO": torta}).startswith("IGNORE=|HIDAPI=|")
    assert casa.servico.pedidos == []


def test_a_steam_vence_a_identidade_da_extensao(casa: SimpleNamespace) -> None:
    _lancar(casa, {"SteamAppId": "42", "HEFESTO_JOGO": JOGO})
    assert casa.servico.pedidos[0] == {"appid": 42}


def test_a_lista_de_exclusao_e_a_memoria_leem_a_mesma_chave(casa: SimpleNamespace) -> None:
    config = Path(casa.env["XDG_CONFIG_HOME"]) / "hefesto-dualsense4unix"
    config.mkdir(parents=True)
    (config / "lista_de_exclusao.json").write_text(
        json.dumps({"jogos": [{"chave": JOGO}]}, indent=1), encoding="utf-8")
    assert _lancar(casa, {"HEFESTO_JOGO": JOGO}) == "IGNORE=|HIDAPI=|JOGO="
    assert casa.servico.pedidos == []


def test_o_lancador_abrir_entrega_a_chave_ao_hefesto_launch(
        casa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    casa_de_mentira = Path(casa.env["HOME"])
    wrapper = casa_de_mentira / WRAPPER_HOME_RELPATH
    wrapper.parent.mkdir(parents=True)
    wrapper.write_bytes(_WRAPPER.read_bytes())
    wrapper.chmod(0o755)
    for nome, valor in casa.env.items():
        monkeypatch.setenv(nome, valor)
    monkeypatch.delenv("SteamAppId", raising=False)
    monkeypatch.setenv("HEFESTO_JOGO", "jogo:outra:velho")
    monkeypatch.setattr(fora_do_servico, "_a_suite_esta_rodando", lambda: False)
    saidas: list[str] = []

    def abrir(linha: Sequence[str], *, env: dict[str, str], **_kw: Any) -> Any:
        assert list(linha) == [str(wrapper), "true"]
        feito = subprocess.run([linha[0], "sh", "-c", _SONDA], env=env, capture_output=True,
                               text=True, timeout=15, check=False)
        saidas.append(feito.stdout.strip())
        return SimpleNamespace(caminho="direto")

    monkeypatch.setattr(fora_do_servico, "abrir", abrir)
    assert porta_mod.abrir_pelo_lancador("azahar", ["true"], "zelda-oot.3ds") == "direto"
    assert casa.servico.pedidos == [{"jogo": JOGO}]
    assert saidas == ["IGNORE=0x054c/0x0ce6|HIDAPI=|JOGO="]
    casa.servico.pedidos.clear()
    porta_mod.abrir_pelo_lancador("azahar", ["true"], "a/b")
    assert casa.servico.pedidos == [], "a chave torta abriu com a identidade velha do serviço"


def test_a_porta_entrega_a_chave_do_jogo_ao_abridor(lancador: str) -> None:
    pedidos: list[tuple[str, list[str], str]] = []

    def abridor(mod_id: str, argv: Sequence[str], chave: str = "") -> str:
        pedidos.append((mod_id, list(argv), chave))
        return "unidade"

    async def corrida() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="pj") as pasta:
            caminho = Path(pasta) / "m.sock"
            porta = await _porta(caminho, abridor)  # type: ignore[arg-type]
            com = await _entrar(porta, caminho, "f-c", "hook",
                                ["lancador", "pedir:lancador.abrir"])
            try:
                await asyncio.to_thread(com.pedir, "lancador.jogos", {"jogos": [JOGO_DO_HOOKSHOT]})
                resposta: dict[str, Any] = await asyncio.to_thread(
                    com.pedir, "lancador.abrir", {"chave": "zelda"})
                return resposta
            finally:
                com.fechar()
                await porta.parar()

    assert asyncio.run(corrida())["result"] == {"aberto": True, "chave": "zelda"}
    assert pedidos == [("hook", [lancador], "zelda")]
