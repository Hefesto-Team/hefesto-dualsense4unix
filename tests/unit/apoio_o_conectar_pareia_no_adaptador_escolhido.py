from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import bluez_dbus as bd
from hefesto_dualsense4unix.integrations import central_do_radio as cr
from hefesto_dualsense4unix.integrations import diario_do_radio
from hefesto_dualsense4unix.integrations import gesto_de_pareamento as gp
from tests.unit import radio_de_mentira as rm
from tests.unit.radio_de_mentira import AZUL, QUARTO, SALA, VARANDA, VERDE, VERMELHO

PAGINA = "08-conexoes.html"
ADAPTADORES = (SALA, QUARTO, VARANDA)


def id_da_tela(endereco: str) -> str:
    return endereco.replace(":", "").upper()


class PonteQueVaiAoDaemon:
    def __init__(self, central: cr.CentralDoRadio) -> None:
        from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

        class _Daemon(IpcHandlersMixin):
            pass

        self.eu = _Daemon()
        self.eu.daemon = SimpleNamespace(_central_do_radio=central)  # type: ignore[attr-defined]
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, timeout: float | None = None, **params: Any) -> Any:
        tratadores = {"radio.mover": self.eu._handle_radio_mover,
                      "radio.busca.set": self.eu._handle_radio_busca_set}
        assert metodo in tratadores, f"método que esta régua não esperava: {metodo}"
        self.chamadas.append((metodo, dict(params)))
        return asyncio.run(tratadores[metodo](params))


class Ensaio:
    def __init__(self, a08: Any, monkeypatch: pytest.MonkeyPatch, mundo: rm.RadioDeMentira,
                 relogio: rm.Relogio, *, ordem: tuple[str, ...] = ADAPTADORES,
                 jogadores: dict[str, int] | None = None) -> None:
        from hefesto_dualsense4unix.interface.pacotes import em_fundo
        self.a08, self.mundo, self.relogio = a08, mundo, relogio
        self.jogadores = jogadores or {}
        self.dono = bd.DonoVivo(mundo)
        assert self.dono.ligar()
        self.central = cr.CentralDoRadio(
            dono=self.dono, onde_esta=mundo.onde_esta, movimento=mundo.hz,
            esquecer_na_ponte=mundo.esquecer_na_ponte, relogio=relogio,
            dormir=relogio.dormir, sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"})
        self.ponte = PonteQueVaiAoDaemon(self.central)
        monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: (
            tuple(self.dono.adaptadores() or ()), tuple(self.dono.aparelhos() or ())))
        monkeypatch.setattr(a08, "_ordem_gravada", lambda: [id_da_tela(e) for e in ordem])

        def esquecer(lugar: str, aparelho: str) -> Any:
            return gp.esquecer_o_pareamento(
                a08._com_dois_pontos(lugar), a08._com_dois_pontos(aparelho), dono=self.dono,
                esquecer_na_ponte=mundo.esquecer_na_ponte, quem="tela")

        monkeypatch.setattr(a08, "_esquecer_o_pareamento", esquecer)

    def estado(self) -> dict[str, Any]:
        controles = [
            {"uniq": rm.uniq(f.endereco), "transport": "bt", "connected": True,
             "adaptador": f.conectado_em, "hz_movimento": 150.0, "hz_voz": 0.0,
             "ponte_do_radio": "som", "audio": {"mic_mudo": True}}
            for f in self.mundo.fisicos.values() if f.conectado_em]
        return {"controllers": controles,
                "radio_central": self.central.publicar(controles)}

    def ctx(self) -> Any:
        from hefesto_dualsense4unix.interface.pacotes import Contexto

        estado = self.estado()
        mesa = [{"uniq": c["uniq"], "cor": "", "nome": "",
                 "jogador": self.jogadores.get(c["uniq"])} for c in estado["controllers"]]
        return Contexto(state=estado, conectados=list(estado["controllers"]), mesa=mesa)

    def tique(self) -> dict[str, Any]:
        from hefesto_dualsense4unix.interface.pacotes import em_fundo
        em_fundo.esquecer("bluez")
        return dict(self.a08.campos_do_radio(self.ctx()))

    def cena(self) -> dict[str, Any]:
        self.tique()
        return dict(self.a08._CENA_NA_TELA)

    def gesto(self, nome: str, **clique: Any) -> Any:
        from hefesto_dualsense4unix.interface.pacotes import GESTOS

        return GESTOS[(PAGINA, nome)](self.ctx(), clique, self.ponte)

    def esperar_a_central(self, teto: float = 15.0, de: str | None = None) -> None:
        fim = time.monotonic() + teto
        while time.monotonic() < fim:
            movimentos = self.central.movimentos()
            chegou = de is None or any(m.aparelho == de for m in movimentos)
            if (movimentos and chegou and not any(m.em_curso for m in movimentos)
                    and not self._fios_vivos()):
                return
            time.sleep(0.01)
        raise AssertionError(f"a central não terminou: {self.central.movimentos()} "
                             f"(fios vivos: {self._fios_vivos()})")

    def esperar_o_movimento_de(self, aparelho: str, teto: float = 15.0) -> None:
        fim = time.monotonic() + teto
        while time.monotonic() < fim:
            if any(m.aparelho == aparelho for m in self.central.movimentos()):
                return
            time.sleep(0.01)
        raise AssertionError(f"o movimento de {aparelho} não nasceu: {self.central.movimentos()}")

    def _fios_vivos(self) -> list[str]:
        from hefesto_dualsense4unix.integrations import central_do_radio as cr

        with self.central._tranca:
            fios = list(self.central._fios.items())
        return [chave for chave, fio in fios
                if chave != cr._FIO_DA_FAXINA and fio.is_alive()]

    def fechar(self) -> None:
        self.central.fechar(espera=5.0)
        self.dono.fechar()


def preparar_o_diario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(diario_do_radio.ENV_TRAVA, str(tmp_path / "radio.lock"))
    caminho = tmp_path / "radio-diario.jsonl"
    monkeypatch.setenv(diario_do_radio.ENV_DIARIO, str(caminho))
    return caminho


def preparar_a_tela(monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.interface.pacotes import em_fundo
    from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(a08_conexoes, "_ABERTO", {})
    monkeypatch.setattr(a08_conexoes, "_FECHADOS", set())
    monkeypatch.setattr(a08_conexoes, "_CENA_NA_TELA", {})
    monkeypatch.setattr(a08_conexoes, "_DISPENSADOS", set())
    monkeypatch.setattr(a08_conexoes, "_SALA_NA_TELA", {})
    monkeypatch.setattr(a08_conexoes, "_CHEGADAS", {})
    monkeypatch.setattr(a08_conexoes, "_NIVEL_NA_TELA", {})
    monkeypatch.setattr(a08_conexoes, "_mesa_do_radio", lambda recarregar=False: Mesa())
    monkeypatch.setattr(a08_conexoes, "_ler_a_maquina", lambda: (MaquinaConfig(), {}))
    return a08_conexoes


@pytest.fixture()
def diario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return preparar_o_diario(tmp_path, monkeypatch)


@pytest.fixture()
def a08(monkeypatch: pytest.MonkeyPatch) -> Any:
    return preparar_a_tela(monkeypatch)


def mundo_da_madrugada() -> rm.RadioDeMentira:
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, VERMELHO)
    mundo.pareado(SALA, AZUL)
    mundo.fisicos[VERDE] = rm.Fisico(VERDE, rm.CLASSE_DE_CONTROLE)
    return mundo


class BuscaDePe:
    def __init__(self, relogio: rm.Relogio) -> None:
        self.portao = threading.Event()
        self.dentro = threading.Event()
        relogio.durante = self._segurar

    def _segurar(self) -> None:
        if self.portao.is_set() or threading.current_thread().name != "hefesto-central-mover":
            return
        self.dentro.set()
        self.portao.wait(30.0)

    def soltar(self) -> None:
        self.portao.set()


def onde_buscou(mundo: rm.RadioDeMentira) -> list[str]:
    return [c for c, _a in mundo.metodos("StartDiscovery")]


def onde_pareou(mundo: rm.RadioDeMentira) -> list[str]:
    return [c.rsplit("/", 1)[0] for c, _a in mundo.metodos("Pair")]


JOGADORES = {
    "vermelho-p1": {rm.uniq(VERMELHO): 1, rm.uniq(AZUL): 2},
    "vermelho-p4": {rm.uniq(VERMELHO): 4, rm.uniq(AZUL): 3},
}


