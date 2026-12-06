"""As caixas por cima da aba (a atualização e os primeiros passos) se releem pelo evento.

Medido em 06/12/2026 (interface-06): cada caixa soltava um fio a cada 0,5 s em toda aba (4 fios
novos por segundo na janela), lendo o andamento, a escolha, a conferência e o `/proc/locks` inteiro,
e o registro da instalação, a marca e o boot.

MORDIDAS: a caixa que volta ao relógio de 0,5 s lê 60 vezes em 30 s; sem o vigia das pastas o
arquivo do motor não repinta; sem o prazo a pergunta não abre; sem a rede da fila a fila que
morre sem gravar fica na caixa; o Mapear sem a rede dele não se relê.
"""
from __future__ import annotations

import time
import types
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.integrations import registro_da_instalacao as rdi
from hefesto_dualsense4unix.interface.pacotes import atualizacoes as gestos
from hefesto_dualsense4unix.interface.pacotes import primeiros_passos as pp

ANDAMENTO = {"inicio": 1000.0, "pecas": [
    {"id": "kernel", "nome": "Kernel", "de": "7.2.15", "para": "7.2.18", "etapas": {},
     "pct": 55, "selo": "aplicando", "motivo": "", "contagens": []}],
    "total": {"feitas": 0, "de": 1, "pct": 55, "falhas": 0},
    "reinicio": {"etapas": {}, "pct": 0, "selo": "fila"}}


class _Relogio:
    def __init__(self) -> None:
        self.mono = 5000.0
        self.parede = 2_000_000_000.0

    def andar(self, s: float) -> None:
        self.mono += s
        self.parede += s


class _Ponte:
    def __init__(self) -> None:
        self.scripts: list[str] = []

    def rodar(self, script: str) -> None:
        self.scripts.append(script)


@pytest.fixture
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var, sub in (("XDG_CONFIG_HOME", "c"), ("XDG_STATE_HOME", "s"), ("XDG_CACHE_HOME", "k"),
                     ("XDG_DATA_HOME", "d"), ("XDG_RUNTIME_DIR", "r")):
        (tmp_path / sub).mkdir()
        monkeypatch.setenv(var, str(tmp_path / sub))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(gestos, "TELA", {**gestos.TELA, "vista": "", "perguntou": False,
                                         "escondida": 0.0, "sujo": True, "enviado": "",
                                         "aba": "", "vez": 0, "calculado": None,
                                         "calculando": False, "prazo": None, "rede_em": None,
                                         "do_ctx": None, "vigiado": False})
    monkeypatch.setattr(pp, "TELA", {**pp.TELA, "aberta": False, "decidido": False, "passo": 1,
                                     "calada": False, "entradas": False, "mapeando": False,
                                     "enviado": "", "aba": "", "sujo": True, "vez": 0,
                                     "calculado": None, "calculando": False, "lido_em": 0.0,
                                     "vigiado": False})
    monkeypatch.setattr(rdi, "boot_de_agora", lambda raiz=None: "boot-a")
    monkeypatch.setattr(gestos, "_o_reinicio", lambda _a, _r: "")
    return tmp_path


@pytest.fixture
def relogio(monkeypatch: pytest.MonkeyPatch) -> _Relogio:
    r = _Relogio()
    falso = types.SimpleNamespace(
        **{n: getattr(time, n) for n in dir(time) if not n.startswith("_")})
    falso.monotonic = lambda: r.mono
    falso.time = lambda: r.parede
    monkeypatch.setattr(gestos, "time", falso)
    monkeypatch.setattr(pp, "time", falso)
    return r


def _contar(monkeypatch: pytest.MonkeyPatch, dono: Any, nome: str,
            valor: Callable[[], Any] | None = None) -> list[int]:
    lidas: list[int] = []
    original = getattr(dono, nome)

    def contado(*a: Any, **k: Any) -> Any:
        lidas.append(1)
        return valor() if valor is not None else original(*a, **k)

    monkeypatch.setattr(dono, nome, contado)
    return lidas


def _tiques(relogio: _Relogio | None, pintar: Callable[..., None], ponte: _Ponte, s: float,
            pagina: str = "04-gatilhos.html") -> None:
    for _ in range(int(s * 10)):
        pintar(ponte, pagina, None, em_fundo=False)
        if relogio is not None:
            relogio.andar(0.1)


def _esperar_o_vigia(ate: Callable[[], bool], teto_s: float = 3.0) -> None:
    from gi.repository import GLib

    contexto = GLib.MainContext.default()
    fim = time.monotonic() + teto_s
    while not ate() and time.monotonic() < fim:
        contexto.iteration(False)
        time.sleep(0.01)


def test_a_caixa_da_atualizacao_nao_le_sem_evento(
    lar: Path, relogio: _Relogio, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(at, "hora_da_pergunta", lambda _agora=None: False)
    lidas = _contar(monkeypatch, at, "ler_o_andamento")
    _contar(monkeypatch, at, "em_curso", lambda: False)
    _tiques(relogio, gestos.pintar, _Ponte(), 30.0)
    assert len(lidas) == 1, f"{len(lidas)} leituras do motor em 30 s sem evento"


def test_o_arquivo_do_motor_que_muda_repinta(lar: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(at, "hora_da_pergunta", lambda _agora=None: False)
    lidas = _contar(monkeypatch, at, "ler_o_andamento")
    _contar(monkeypatch, at, "em_curso", lambda: False)
    ponte = _Ponte()
    _tiques(None, gestos.pintar, ponte, 0.2)
    assert len(lidas) == 1
    (lar / "s" / "hefesto-dualsense4unix" / at.ARQUIVO_DO_ANDAMENTO).write_text("{}")
    _esperar_o_vigia(lambda: bool(gestos.TELA["sujo"]))
    _tiques(None, gestos.pintar, ponte, 0.2)
    assert len(lidas) == 2, "o arquivo do motor mudou e a caixa não se releu"


def test_a_pergunta_abre_no_prazo_sem_relogio_de_meio_segundo(
    lar: Path, relogio: _Relogio, monkeypatch: pytest.MonkeyPatch,
) -> None:
    vence = relogio.parede + 5.0
    monkeypatch.setattr(at, "ler_a_escolha", lambda: at.Escolha(
        sozinho=False, dias=1, perguntada_em=vence - at.DIA_S))
    monkeypatch.setattr(at, "hora_da_pergunta",
                        lambda agora=None: (agora or 0.0) >= vence)
    monkeypatch.setattr(gestos, "conferencia_vista", lambda: {"pecas": []})
    lidas = _contar(monkeypatch, at, "ler_o_andamento")
    _contar(monkeypatch, at, "em_curso", lambda: False)
    _tiques(relogio, gestos.pintar, _Ponte(), 4.0)
    assert len(lidas) == 1 and gestos.TELA["vista"] == ""
    _tiques(relogio, gestos.pintar, _Ponte(), 6.0)
    assert gestos.TELA["vista"] == "pergunta", "o prazo venceu e a pergunta não abriu"
    assert len(lidas) == 2


def test_a_fila_que_morre_sem_gravar_sai_da_caixa(
    lar: Path, relogio: _Relogio, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(at, "hora_da_pergunta", lambda _agora=None: False)
    rodando = {"sim": True}
    andamento = {**ANDAMENTO, "inicio": relogio.parede - 10}
    lidas = _contar(monkeypatch, at, "ler_o_andamento", lambda: andamento)
    _contar(monkeypatch, at, "em_curso", lambda: rodando["sim"])
    ponte = _Ponte()
    _tiques(relogio, gestos.pintar, ponte, 0.3)
    assert len(ponte.scripts) == 1 and "atualizacoes-parar" in ponte.scripts[0]
    rodando["sim"] = False
    _tiques(relogio, gestos.pintar, ponte, 2.2)
    assert len(ponte.scripts) == 2 and "atualizacoes-parar" not in ponte.scripts[1], (
        "a fila acabou sem gravar e a caixa seguiu dizendo que roda")
    antes = len(lidas)
    _tiques(relogio, gestos.pintar, ponte, 30.0)
    assert len(lidas) == antes, "fora da fila em curso, a caixa releu sem evento"


def test_os_primeiros_passos_nao_leem_sem_evento(
    lar: Path, relogio: _Relogio, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lidas = _contar(monkeypatch, rdi, "ler")
    _tiques(relogio, pp.pintar, _Ponte(), 30.0)
    assert len(lidas) == 1, f"{len(lidas)} leituras do registro em 30 s sem evento"


def test_a_marca_que_muda_repinta_os_primeiros_passos(
    lar: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lidas = _contar(monkeypatch, rdi, "ler")
    ponte = _Ponte()
    _tiques(None, pp.pintar, ponte, 0.2)
    assert len(lidas) == 1
    destino = pp.caminho_da_marca()
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("{}")
    _esperar_o_vigia(lambda: bool(pp.TELA["sujo"]))
    _tiques(None, pp.pintar, ponte, 0.2)
    assert len(lidas) == 2, "a marca mudou e a caixa não se releu"


def test_o_mapear_aberto_se_rele_e_o_fechado_nao(
    lar: Path, relogio: _Relogio, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lidas = _contar(monkeypatch, rdi, "ler")
    pp.TELA["mapeando"] = True
    _tiques(relogio, pp.pintar, _Ponte(), 5.0)
    assert 9 <= len(lidas) <= 11, f"{len(lidas)} leituras em 5 s com o Mapear aberto"
    pp.TELA["mapeando"] = False
    antes = len(lidas)
    _tiques(relogio, pp.pintar, _Ponte(), 5.0)
    assert len(lidas) == antes
