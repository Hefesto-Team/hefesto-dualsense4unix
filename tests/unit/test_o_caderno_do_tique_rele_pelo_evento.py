"""O caderno do tique relê a porta do perfil quando a pasta muda, e o perfil lido não se copia.

Medido em 06/12/2026 (fundo-12): o fio `hefesto-caderno-do-tique` a 30,6 trocas/s, relendo o perfil
da luz a cada 0,5 s e a receita do tato a cada 1 s, com duas cópias profundas do perfil por segundo.

MORDIDAS: o caderno sem a ficha das pastas relê no período; a porta da luz (ou a da preferência do
pad, na pasta da configuração) sem `muda_com` volta ao período; o `perfil_em_disco` com a cópia de
volta copia a cada leitura; o `_vence` sem a rede (com o fio acordando no teto de 0,25 s) relê no
período.
"""
from __future__ import annotations

import ast
import asyncio
import os
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from hefesto_dualsense4unix.core import o_dono_do_evento as ode
from hefesto_dualsense4unix.daemon import caderno_do_tique as ct
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.daemon.subsystems import luz_animada, tato_vivo
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.loader import save_profile
from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile
from hefesto_dualsense4unix.utils.xdg_paths import config_dir

RAIZ = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"

SO_LEEM = frozenset({
    "daemon/ganho_da_haptica.py", "daemon/subsystems/volta_dos_acessorios.py",
    "daemon/subsystems/autoswitch.py", "daemon/subsystems/luz_animada.py",
    "daemon/subsystems/tato_vivo.py", "profiles/autoswitch.py",
    "interface/pacotes/atualizacoes.py",
})


@pytest.fixture
def dono(tmp_path: Path) -> Iterator[ode.DonoDoEvento]:
    (tmp_path / "e").mkdir()
    (tmp_path / "n").mkdir()
    assert ode.armar(entradas=str(tmp_path / "e"), nos=str(tmp_path / "n"))
    try:
        armado = ode.dono_armado()
        assert armado is not None
        yield armado
    finally:
        ode.desarmar()


@pytest.fixture
def caderno() -> Iterator[ct.CadernoDoTique]:
    laco = asyncio.new_event_loop()
    caderno = ct.CadernoDoTique(laco)
    try:
        yield caderno
    finally:
        laco.close()
        caderno._acordar.set()


def _porta(caderno: ct.CadernoDoTique, pasta: Path | None) -> list[float]:
    lidas: list[float] = []

    def ler() -> int:
        lidas.append(time.monotonic())
        return len(lidas)

    caderno.resposta("perfil", "doom", ler, 0.2, None, () if pasta is None else (str(pasta),))
    return lidas


def test_a_porta_da_pasta_rele_na_geracao_nova_e_na_rede(
    dono: ode.DonoDoEvento, caderno: ct.CadernoDoTique, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ct, "REDE_DA_PORTA_PELO_EVENTO_S", 1.0)
    monkeypatch.setattr(ct, "TETO_DA_ESPERA_S", 0.25)
    pasta = tmp_path / "perfis"
    pasta.mkdir()
    lidas = _porta(caderno, pasta)
    time.sleep(0.6)
    assert len(lidas) == 1, f"{len(lidas)} leituras em 0,6 s sem a pasta mudar (período 0,2 s)"
    (pasta / "doom.json").write_text("{}")
    t0 = time.monotonic()
    dono.drenar()
    while len(lidas) < 2 and time.monotonic() - t0 < 1.0:
        time.sleep(0.005)
    assert len(lidas) == 2 and lidas[1] - t0 < 0.05, "a geração nova não releu na hora"
    time.sleep(0.5)
    assert len(lidas) == 2
    time.sleep(0.7)
    assert len(lidas) == 3, "a rede não releu"


def test_sem_o_dono_a_porta_segue_o_periodo(caderno: ct.CadernoDoTique, tmp_path: Path) -> None:
    lidas = _porta(caderno, tmp_path)
    time.sleep(0.5)
    assert len(lidas) >= 2


def test_a_luz_o_tato_e_o_pad_dizem_as_pastas_que_leem(monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: list[tuple[str, ...]] = []

    def no_caderno(_d: object, _p: str, _q: object, _l: object, **kw: object) -> None:
        pedidos.append(kw.get("muda_com", ()))  # type: ignore[arg-type]

    monkeypatch.setattr(luz_animada, "no_caderno", no_caderno)
    monkeypatch.setattr(tato_vivo, "no_caderno", no_caderno)
    monkeypatch.setattr(ct, "no_caderno", no_caderno)
    daemon = threading.local()
    luz_animada.perfil_ativo(daemon)
    tato_vivo.receita_ativa(daemon)
    lifecycle._a_preferencia_do_pad(daemon)
    assert pedidos == [loader.pastas_do_perfil_que_vale()] * 2 + [(str(config_dir()),)], (
        "a porta que lê da pasta não diz a pasta: relê a cada período, e não na mudança da pasta")


def test_o_perfil_lido_nao_se_copia_e_ninguem_o_edita(
    dono: ode.DonoDoEvento, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pasta = tmp_path / "perfis"
    pasta.mkdir()
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: pasta)
    loader._PERFIS_PELA_ASSINATURA.esquecer()
    save_profile(Profile(name="doom", match=MatchAny(), priority=10))
    velho = time.time() - 60
    os.utime(pasta / "doom.json", (velho, velho))
    copias: list[int] = []
    copiar = Profile.model_copy

    def contar(self: Profile, *a: object, **k: object) -> Profile:
        copias.append(1)
        return copiar(self, *a, **k)  # type: ignore[arg-type]

    monkeypatch.setattr(Profile, "model_copy", contar)
    primeiro = loader.perfil_em_disco("doom")
    assert primeiro is not None
    copias.clear()
    assert loader.perfil_em_disco("doom") is primeiro and copias == []
    antes = primeiro.model_dump()
    luz_animada._ler_o_perfil_ativo("doom")
    tato_vivo._ler_a_receita("doom")
    assert primeiro.model_dump() == antes, "quem leu a instância guardada a editou"
    time.sleep(0.01)
    save_profile(Profile(name="doom", match=MatchAny(), priority=20))
    novo = loader.perfil_em_disco("doom")
    assert novo is not primeiro and novo is not None and novo.priority == 20
    loader._PERFIS_PELA_ASSINATURA.esquecer()


def test_todo_chamador_do_perfil_em_disco_so_le() -> None:
    chamadores: set[str] = set()
    for arquivo in RAIZ.rglob("*.py"):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if isinstance(no, ast.Call) and getattr(no.func, "id", "") == "perfil_em_disco":
                chamadores.add(arquivo.relative_to(RAIZ).as_posix())
    novos = sorted(chamadores - SO_LEEM)
    assert not novos, f"chamador novo do perfil_em_disco: decida se edita (copiar=True): {novos}"
