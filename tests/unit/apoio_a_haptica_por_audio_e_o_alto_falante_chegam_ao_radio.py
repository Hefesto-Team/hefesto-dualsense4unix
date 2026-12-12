from __future__ import annotations

import contextlib
import os
import struct
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from tests.unit.apoio_a_haptica_do_radio_obedece_ao_sinal import ServidorDeSom
from tests.unit.apoio_no_modo_xbox_a_haptica_fina import (  # noqa: F401
    _no_radio_os_quatro,
    mesa,
    mundo,
)
from tests.unit.porta_de_mentira import todo_pad_tem_porta

P1, P2, P3, P4 = (f"aa:bb:cc:00:00:2{i}" for i in range(1, 5))
MESA = (P1, P2, P3, P4)
FORJA = "5150"

VOZ = struct.pack("<2h", 12000, -12000)
MOTOR = struct.pack("<4h", 0, 0, 20000, -20000)


def no_do(uniq: str) -> str:
    return f"endpoint::{uniq}"


class FonteDeMentira:
    def __init__(self, largura: int) -> None:
        self.largura = largura
        self.quadro: bytes | None = None
        self.fechada = False
        self.lidos = 0

    def __call__(self, quantos: int) -> bytes:
        if self.fechada:
            return b""
        time.sleep(0.003)
        self.lidos += 1
        quadro = self.quadro or bytes(self.largura)
        return quadro * (quantos // len(quadro))


class _Codificador:
    def __init__(self, *_: Any, **__: Any) -> None:
        pass

    def codificar(self, _pcm: bytes) -> bytes:
        return b"\x01" * af.BYTES_POR_QUADRO_OPUS


class Mesa:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.alto_falante import (
            AltoFalanteSubsystem,
            ControleNaLista,
        )
        from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
        from tests.unit.apoio_haptica_por_radio_01_a_ponte_troca_de_modo import (
            _EndpointDeMentira,
        )

        self.servidor = ServidorDeSom()
        self.ouvido = af.OuvidoDosNos()
        self.fontes: dict[str, FonteDeMentira] = {}
        self.canos: list[tuple[int, int]] = []
        self.parar = threading.Event()
        monkeypatch.setattr(af, "OUVIDO", self.ouvido)
        monkeypatch.setattr(af, "JANELA_DO_SINAL_S", 0.3)
        monkeypatch.setattr(af, "rodar_pactl", self.servidor)
        monkeypatch.setattr(af, "a_ponte_do_radio_pode_subir", lambda: (True, ""))
        monkeypatch.setattr(af, "fonte_do_monitor_do_no", self._fonte)
        monkeypatch.setattr(af, "CodificadorOpus", _Codificador)
        monkeypatch.setattr(eh, "EndpointDeHaptica", _EndpointDeMentira)
        todo_pad_tem_porta(monkeypatch)
        monkeypatch.setattr(eh, "endpoints_de_pe", lambda *a, **k: {})
        monkeypatch.setattr(eh, "varrer_endpoints_orfaos", lambda *a, **k: None)
        self.daemon = SimpleNamespace()
        self.sub = AltoFalanteSubsystem(daemon=self.daemon)
        monkeypatch.setattr(
            AltoFalanteSubsystem, "numero_do_assento", lambda _self, u: MESA.index(u) + 1
        )
        monkeypatch.setattr(AltoFalanteSubsystem, "so_efeitos", lambda _self, _u: False)
        self.sub._abrir_hidraw = self._abrir  # type: ignore[method-assign]
        self._controle = ControleNaLista

    def fonte(self, no: str) -> FonteDeMentira:
        largura = 8 if no.startswith("endpoint::") else 4
        return self.fontes.setdefault(no, FonteDeMentira(largura))

    def _fonte(self, id_do_no: str, **_: Any) -> tuple[Any, Any, str]:
        fonte = self.fonte(id_do_no)
        fonte.fechada = False
        return fonte, None, ""

    def _abrir(self, _caminho: str) -> int:
        leitura, escrita = os.pipe()
        self.canos.append((leitura, escrita))

        def _esvaziar() -> None:
            while not self.parar.is_set():
                try:
                    if not os.read(leitura, 65536):
                        return
                except OSError:
                    return

        threading.Thread(target=_esvaziar, daemon=True).start()
        return escrita

    def controles(self) -> list[Any]:
        return [
            self._controle(uniq=u, caminho=f"/dev/hidraw{30 + MESA.index(u)}", transporte="rádio")
            for u in MESA
        ]

    def abrir_a_sala(self, *quem: str) -> None:
        for uniq in quem:
            self.servidor.tocar(af.nome_do_sink(uniq), FORJA)
            self.servidor.tocar(no_do(uniq), FORJA)

    def volta(self) -> None:
        self.sub._casar_as_pontes(self.controles())

    def ponte(self, uniq: str) -> Any:
        ponte = self.sub._pontes.get(uniq)
        assert ponte is not None, f"o controle {uniq} ficou sem ponte"
        return ponte

    def leva(self, uniq: str) -> bool:
        return self.sub._a_ponte_leva_a_haptica(uniq)

    def no_fio(self, uniq: str) -> tuple[int, int]:
        contagem = self.ponte(uniq).contagem
        return (contagem.quadros_opus, contagem.hapticos_no_fio)

    def esperar_o_fio(self, uniq: str, *, som: bool, haptica: bool, prazo_s: float = 5.0) -> None:
        antes = self.no_fio(uniq)
        fim = time.monotonic() + prazo_s
        while time.monotonic() < fim:
            agora = self.no_fio(uniq)
            mudou = ((agora[0] > antes[0]) is som, (agora[1] > antes[1]) is haptica)
            if all(mudou) and (som or haptica):
                return
            time.sleep(0.02)
        if not som and not haptica:
            agora = self.no_fio(uniq)
            assert agora == antes, f"foi ao fio sem sinal: {antes} -> {agora}"
            return
        raise AssertionError(
            f"no fio de {uniq}: esperado som={som} háptica={haptica}, "
            f"foi {antes} -> {self.no_fio(uniq)}"
        )

    def esperar(self, no: str, valor: bool | None, prazo_s: float = 5.0) -> None:
        fim = time.monotonic() + prazo_s
        while time.monotonic() < fim:
            if self.ouvido.tem_sinal(no) is valor:
                return
            time.sleep(0.01)
        agora = self.ouvido.tem_sinal(no)
        raise AssertionError(f"o ouvido não chegou a {valor!r} em {no}: {agora!r}")

    def fechar(self) -> None:
        for fonte in self.fontes.values():
            fonte.fechada = True
        for ponte in list(self.sub._pontes.values()):
            ponte.descer(esperar_s=2.0)
        self.parar.set()
        for leitura, escrita in self.canos:
            for fd in (escrita, leitura):
                with contextlib.suppress(OSError):
                    os.close(fd)


@pytest.fixture
def sala(monkeypatch: pytest.MonkeyPatch) -> Any:
    m = Mesa(monkeypatch)
    yield m
    m.fechar()


