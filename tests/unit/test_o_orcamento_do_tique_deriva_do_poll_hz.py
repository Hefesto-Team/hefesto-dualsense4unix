"""O orçamento do tique é o período do `poll_hz` que o serviço roda, e a taxa padrão é uma só.

O medidor contava estouro contra 16,7 ms fixos: com `--poll-hz 30` o laço gastava 20 ms (dentro
do período) e o contador `poll.tique.estouros` mentia, e com 120 Hz deixava passar 12 ms (acima
do período de 8,3 ms). Hoje o orçamento é `orcamento_do_tique_s(poll_hz)`, e `DEFAULT_POLL_HZ`
mora em `core/taxa_do_laco.py`; o serviço, o cursor do mouse e a opção `--poll-hz` leem dele.

MORDIDA: devolver o `0.0167` fixo ao medidor reprova `test_o_estouro_segue_o_poll_hz`; escrever
`60` de novo na opção ou no cursor reprova `test_a_taxa_padrao_tem_um_dono`.
"""
from __future__ import annotations

import ast
import pathlib

import pytest

from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon import lifecycle as lc

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "hefesto_dualsense4unix"


@pytest.mark.parametrize(
    ("hz", "orcamento"), [(60, 0.0167), (30, 0.0333), (120, 0.0083), (0, 1.0), (1000, 0.001)]
)
def test_o_orcamento_e_o_periodo(hz: int, orcamento: float) -> None:
    from hefesto_dualsense4unix.core.taxa_do_laco import orcamento_do_tique_s

    assert orcamento_do_tique_s(hz) == orcamento


@pytest.mark.parametrize(
    ("hz", "duracao_s", "estourou"),
    [(60, 0.012, False), (60, 0.020, True), (30, 0.020, False), (30, 0.040, True),
     (120, 0.006, False), (120, 0.012, True)],
)
def test_o_estouro_segue_o_poll_hz(hz: int, duracao_s: float, estourou: bool) -> None:
    store = StateStore()
    lc._MedidorDoTique(store, poll_hz=hz).registrar(duracao_s, [])
    assert store.snapshot().counters.get("poll.tique.estouros", 0) == (1 if estourou else 0)


def test_o_medidor_sem_taxa_vale_o_padrao() -> None:
    store = StateStore()
    medidor = lc._MedidorDoTique(store)
    medidor.registrar(0.020, [])
    medidor.registrar(0.012, [])
    assert store.snapshot().counters["poll.tique.estouros"] == 1


def test_o_laco_entrega_o_poll_hz_ao_medidor() -> None:
    fonte = (SRC / "daemon" / "lifecycle.py").read_text(encoding="utf-8")
    chamadas = [
        no for no in ast.walk(ast.parse(fonte))
        if isinstance(no, ast.Call) and getattr(no.func, "id", "") == "_MedidorDoTique"
    ]
    assert chamadas
    assert all("poll_hz" in {k.arg for k in c.keywords} for c in chamadas)


def test_a_taxa_padrao_tem_um_dono() -> None:
    from hefesto_dualsense4unix.core import taxa_do_laco
    from hefesto_dualsense4unix.integrations import uinput_mouse

    assert taxa_do_laco.DEFAULT_POLL_HZ == 60
    assert lc.DEFAULT_POLL_HZ is uinput_mouse.DEFAULT_POLL_HZ is taxa_do_laco.DEFAULT_POLL_HZ
    fora = []
    for arquivo in sorted(SRC.rglob("*.py")):
        if arquivo == SRC / "core" / "taxa_do_laco.py":
            continue
        for no in ast.parse(arquivo.read_text(encoding="utf-8")).body:
            alvos = no.targets if isinstance(no, ast.Assign) else (
                [no.target] if isinstance(no, ast.AnnAssign) else [])
            fora += [f"{arquivo.relative_to(RAIZ)}:{no.lineno}" for a in alvos
                     if isinstance(a, ast.Name) and a.id == "DEFAULT_POLL_HZ"]
    assert fora == [], fora


def test_a_opcao_poll_hz_nasce_sem_numero_e_o_servico_vale_o_padrao() -> None:
    import typer.main

    from hefesto_dualsense4unix.cli.app import app
    from hefesto_dualsense4unix.core.taxa_do_laco import DEFAULT_POLL_HZ
    from hefesto_dualsense4unix.daemon.main import montar_a_configuracao

    comando = typer.main.get_command(app)
    daemon = comando.commands["daemon"].commands["start"]
    opcao = next(p for p in daemon.params if p.name == "poll_hz")
    assert opcao.default is None
    assert montar_a_configuracao(None).poll_hz == DEFAULT_POLL_HZ
    assert "Option(60," not in (SRC / "cli" / "app.py").read_text(encoding="utf-8")
