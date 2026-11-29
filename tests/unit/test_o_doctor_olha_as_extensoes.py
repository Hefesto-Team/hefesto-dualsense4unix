"""O doctor olha as extensões.

Sprint O-DOCTOR-OLHA-AS-EXTENSOES-01. Decisão D-2911-O-DOCTOR-OLHA-AS-EXTENSOES.

Medido em 06/11/2026: o doctor não dizia nada de extensão, o ``mod listar`` dizia ``desligada``
com o motivo vazio («você desligou» e «falta aceitar» liam-se igual) e os contadores da fonte de
fora, que só existem dentro do serviço, não chegavam ao doctor. A cura: um dono da frase de cada
estado (``cmd_mod.situacao_da_extensao``), lido pelo ``mod listar`` e pelo bloco «extensões» do
doctor (ligada e viva, parada, desligada por gesto em tal data, à espera do «sim», a conta de
recusas da porta por motivo); o laço do tato sobe ao store a conta da fonte de fora (o mesmo
caminho da conta do corpo) e o doctor a diz, do serviço todo; e o bloco traz a caixa (bwrap,
pasta, xdg-dbus-proxy), com o comando que instala quando falta. O doctor só lê: nada de escrita,
nem de sudo.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``mod listar`` com a conta repetida noutro dono (o ``situacao_da_extensao`` trocado por um
  texto fixo ali) reprova ``test_o_listar_e_o_doctor_leem_do_mesmo_dono``;
- o ``quando_foi_o_gesto`` que devolve vazio reprova
  ``test_a_desligada_por_gesto_diz_quando_nos_dois``;
- o ``entrada.espera_o_sim or`` e a conta do manifesto tirados reprovam
  ``test_a_que_espera_o_sim_diz_que_espera_nos_dois``;
- a linha da fonte de fora fora do ``_daemon_checks`` reprova
  ``test_o_doctor_diz_a_conta_da_fonte_de_fora_que_o_servico_subiu``;
- o laço do tato sem a subida (o ``andar`` direto da fonte de fora) reprova
  ``test_o_laco_do_tato_sobe_a_conta_da_fonte_de_fora_ao_store``;
- a subida que soma o total em vez da diferença reprova
  ``test_a_subida_leva_so_a_diferenca_ao_store``;
- a linha do ``pasta`` tirada reprova ``test_a_caixa_sem_pasta_vem_em_aviso_com_o_comando``;
- o ``sudo apt install`` fixo no lugar do ``gesto_de_instalar`` reprova
  ``test_o_gesto_de_instalar_a_caixa_e_o_desta_instalacao`` (dnf, pacman e o genérico);
- o ``_limpo`` arrancado reprova ``test_o_nome_e_a_linha_de_fora_saem_sem_caractere_de_controle``.
"""
from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli import cmd_doctor
from hefesto_dualsense4unix.cli import cmd_mod as cm
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from tests.unit import test_a_aba_lancadores_ganha_as_modificacoes as base
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (
    _a07,
    _fonte,
    _instalar,
    _Ponte,
)

ctx = base.ctx
lar = base.lar

_AGORA = 1_000_000.0


def _estado(lar: Any, **linhas: dict[str, Any]) -> None:
    lar.estado.parent.mkdir(parents=True, exist_ok=True)
    lar.estado.write_text(json.dumps({"mods": linhas}), encoding="utf-8")


def _doctor(agora: float | None = None) -> list[tuple[str, str]]:
    return cmd_doctor._linhas_das_extensoes(agora)


def _listar() -> str:
    import re

    saida = CliRunner().invoke(cm.app, ["listar"], env={"COLUMNS": "400"})
    assert saida.exit_code == 0, saida.output
    return re.sub(r"\s+", " ", saida.output)


def _instalada(a07: Any, ctx: Any, tmp_path: Any, mod_id: str = "toque", **mais: Any) -> None:
    _instalar(a07, ctx, _fonte(tmp_path, mod_id, nome=mod_id.capitalize(), **mais))


def test_a_ligada_e_viva_diz_viva_nos_dois(lar, ctx, tmp_path) -> None:
    """D-2911-O-DOCTOR-OLHA-AS-EXTENSOES."""
    a07 = _a07()
    _instalada(a07, ctx, tmp_path)
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    _estado(lar, toque={"estado": "rodando", "pid": 1234})
    assert ("[ OK ]", "extensão Toque (toque): ligada e viva") in _doctor()
    assert "toque" in _listar() and "rodando" in _listar()


def test_a_ligada_que_parou_diz_o_motivo_e_a_ultima_linha(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    _instalada(a07, ctx, tmp_path)
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    _estado(lar, toque={"estado": "parou", "motivo": "Caiu (código 1).",
                        "ultima_linha": "ModuleNotFoundError: websockets"})
    tag, frase = next(x for x in _doctor() if "(toque)" in x[1])
    assert tag == "[WARN]"
    assert frase.endswith("ligada, mas o processo parou: Caiu (código 1). "
                          "ModuleNotFoundError: websockets")
    assert "parou" in _listar()


def test_a_desligada_por_gesto_diz_quando_nos_dois(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    _instalada(a07, ctx, tmp_path)
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    quando = time.strftime("%d/%m %H:%M")
    assert ("[INFO]", f"extensão Toque (toque): desligada por gesto em {quando}") in _doctor()
    assert f"desligada por gesto em {quando}" in _listar()


def test_a_que_espera_o_sim_diz_que_espera_nos_dois(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    _instalada(a07, ctx, tmp_path, permissoes=("ler:estado",))
    (_tag, frase) = next(x for x in _doctor() if "(toque)" in x[1])
    assert "espera o sim" in frase
    assert "espera o sim" in _listar() and "por gesto" not in _listar()


def test_a_instalada_sem_pedido_diz_que_nao_foi_ligada(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    _instalada(a07, ctx, tmp_path)
    esperada = ("[INFO]", "extensão Toque (toque): desligada, instalada e ainda não ligada")
    assert esperada in _doctor()


def test_o_preparo_que_falhou_vira_aviso(lar, ctx, tmp_path) -> None:
    from hefesto_dualsense4unix.mods.instalador import mudar_o_registro

    a07 = _a07()
    _instalada(a07, ctx, tmp_path)

    def _falha(registro: dict[str, Any]) -> None:
        registro["toque"].motivo_do_preparo = "O preparo de «Toque» falhou (código 3): sem rede."

    mudar_o_registro(lar, _falha)
    assert ("[WARN]", "extensão Toque (toque): desligada, o preparo falhou: O preparo de «Toque» "
            "falhou (código 3): sem rede.") in _doctor()


def test_a_conta_da_porta_sai_por_motivo_e_sem_endereco(lar, ctx, tmp_path) -> None:
    """Mesa mista: o pedido recusado de um controle no rádio não leva o endereço dele."""
    a07 = _a07()
    _instalada(a07, ctx, tmp_path)
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    _estado(lar, toque={"estado": "rodando", "recusas": {
        "total": 31, "por_motivo": {"-32010": 25, "-32014": 6}, "motivo": -32010, "em": _AGORA - 5,
        "frase": "falta a permissão escrever:luz no controle AA:BB:CC:DD:EE:03."}})
    linhas = _doctor(_AGORA)
    (_tag, frase) = next(x for x in linhas if "recusou" in x[1])
    assert "31 pedidos no último minuto" in frase
    assert "sem a permissão 25" in frase and "passou do teto da porta 6" in frase
    assert "AA:BB:CC:DD:EE:03" not in frase and "aa:bb:cc:dd:ee:03" not in frase.lower()
    assert "00:00" in frase, "o endereço sai na máscara da casa, não some calado"


def test_a_conta_velha_ou_abaixo_do_piso_nao_vira_linha(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    _instalada(a07, ctx, tmp_path)
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    velha = {"total": 31, "por_motivo": {"-32010": 31}, "motivo": -32010, "em": _AGORA - 600,
             "frase": "x"}
    _estado(lar, toque={"estado": "rodando", "recusas": velha})
    assert not any("recusou" in f for _t, f in _doctor(_AGORA))


def test_o_listar_e_o_doctor_leem_do_mesmo_dono(
        lar, ctx, tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Trocar a frase no dono troca nos dois: nenhum repete a conta."""
    a07 = _a07()
    _instalada(a07, ctx, tmp_path)
    monkeypatch.setattr(cm, "situacao_da_extensao",
                        lambda *a, **k: cm.Situacao("[INFO]", "FRASE DO DONO"))
    assert any("FRASE DO DONO" in f for _t, f in _doctor())
    assert "FRASE DO DONO" in _listar()


def test_sem_extensao_o_bloco_diz_que_nao_ha(lar) -> None:
    assert _doctor() == [("[INFO]", "extensões: nenhuma instalada")]


def test_a_caixa_sem_pasta_vem_em_aviso_com_o_comando(monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    from hefesto_dualsense4unix.mods import supervisor

    from hefesto_dualsense4unix.integrations import storm_doctor

    monkeypatch.setattr(shutil, "which", lambda programa: f"/usr/bin/{programa}")
    monkeypatch.setattr(supervisor, "rede_propria_da_caixa", lambda: None)
    monkeypatch.setattr(storm_doctor, "esta_instalacao_e_um_checkout", lambda: False)
    monkeypatch.setattr(storm_doctor, "_dono_do_arquivo", lambda _c: storm_doctor.FORMATO_DEBIAN)
    avisos = [(tag, f) for tag, f in cmd_doctor._linhas_da_caixa() if tag == "[WARN]"]
    assert len(avisos) == 1 and "falta o pasta" in avisos[0][1]
    assert avisos[0][1].endswith("rode sudo apt install passt")
    assert sum(tag == "[ OK ]" for tag, _f in cmd_doctor._linhas_da_caixa()) == 2


@pytest.mark.parametrize(("formato", "gesto"), [
    ("fedora", "rode sudo dnf install bubblewrap"),
    ("arch", "rode sudo pacman -S bubblewrap"),
    ("debian", "rode sudo apt install bubblewrap"),
    ("desconhecido", "instale a caixa das extensões (o bwrap) pelo gerenciador de pacotes da sua "
                     "distribuição"),
])
def test_o_gesto_de_instalar_a_caixa_e_o_desta_instalacao(
        monkeypatch: pytest.MonkeyPatch, formato: str, gesto: str) -> None:
    """Qualquer computador: o comando é o da distribuição que instalou o Hefesto, pelo dono da
    frase (``storm_doctor.gesto_de_instalar``), e nunca o ``apt`` de uma só."""
    import shutil

    from hefesto_dualsense4unix.integrations import storm_doctor
    from hefesto_dualsense4unix.mods import supervisor

    monkeypatch.setattr(shutil, "which", lambda p: None if p == "bwrap" else f"/usr/bin/{p}")
    monkeypatch.setattr(supervisor, "rede_propria_da_caixa", lambda: "/usr/bin/pasta")
    monkeypatch.setattr(storm_doctor, "esta_instalacao_e_um_checkout", lambda: False)
    monkeypatch.setattr(storm_doctor, "_dono_do_arquivo", lambda _c: formato)
    avisos = [f for tag, f in cmd_doctor._linhas_da_caixa() if tag == "[WARN]"]
    assert len(avisos) == 1 and avisos[0].endswith(gesto), avisos


def test_a_caixa_inteira_diz_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    from hefesto_dualsense4unix.mods import supervisor

    monkeypatch.setattr(shutil, "which", lambda programa: f"/usr/bin/{programa}")
    monkeypatch.setattr(supervisor, "rede_propria_da_caixa", lambda: "/usr/bin/pasta")
    assert {tag for tag, _f in cmd_doctor._linhas_da_caixa()} == {"[ OK ]"}


def test_o_nome_e_a_linha_de_fora_saem_sem_caractere_de_controle(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    _instalada(a07, ctx, tmp_path)
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    _estado(lar, toque={"estado": "parou", "ultima_linha": "\x1b[2Jlimpou a tela\x07"})
    texto = " ".join(f for _t, f in _doctor())
    assert "\x1b" not in texto and "\x07" not in texto and "limpou a tela" in texto


def test_a_linha_da_fonte_de_fora_diz_so_numeros() -> None:
    contas = {"fonte_de_fora.pedidos": 40, "fonte_de_fora.escritas": 31,
              "fonte_de_fora.recusas_do_modo": 2, "fonte_de_fora.recusas_do_teto": 5,
              "fonte_de_fora.mais_fracos": 2, "fonte_de_fora.pelo_motor": 1}
    assert cmd_doctor._linhas_da_fonte_de_fora(contas) == [("[ OK ]", (
        "extensões, pedidos ao serviço: 40 pedidos, 31 escritas; seguraram: "
        "o modo do controle 2, o teto 5, um pedido mais forte 2"))]
    assert cmd_doctor._linhas_da_fonte_de_fora({"fonte_de_fora.pedidos": 0}) == []
    assert cmd_doctor._linhas_da_fonte_de_fora({"fonte_de_fora.pedidos": "AA:BB:CC:00:00:FF"}) == []
    assert cmd_doctor._linhas_da_fonte_de_fora({}) == []
    assert cmd_doctor._linhas_da_fonte_de_fora(None) == []


class _Loja:
    def __init__(self) -> None:
        self.contas: dict[str, int] = {}

    def bump(self, chave: str, delta: int = 1) -> int:
        self.contas[chave] = self.contas.get(chave, 0) + delta
        return self.contas[chave]


def test_a_subida_leva_so_a_diferenca_ao_store() -> None:
    motor = tv.TatoVivo([])
    loja = _Loja()
    subida = tv.SubidaDaFonteDeFora(motor.de_fora, loja.bump)
    motor.de_fora.contadores.update(pedidos=3, escritas=2)
    subida.andar()
    subida.andar()
    assert loja.contas == {"fonte_de_fora.pedidos": 3, "fonte_de_fora.escritas": 2}
    motor.de_fora.contadores["pedidos"] = 5
    subida.andar()
    assert loja.contas == {"fonte_de_fora.pedidos": 5, "fonte_de_fora.escritas": 2}


def test_o_laco_do_tato_sobe_a_conta_da_fonte_de_fora_ao_store(
        monkeypatch: pytest.MonkeyPatch) -> None:
    async def corrida() -> dict[str, int]:
        motor = tv.TatoVivo([])
        motor.de_fora.contadores.update(pedidos=7, recusas_do_teto=1)
        loja = _Loja()
        tiques: list[float] = []
        monkeypatch.setattr(tv.Passo, "ocioso", lambda _p: False)
        monkeypatch.setattr(tv.Passo, "__call__", lambda _p, agora: tiques.append(agora) or 0)
        parar = asyncio.Event()
        daemon = SimpleNamespace(_is_stopping=parar.is_set, bus=None, store=loja)
        motor.ouvido = SimpleNamespace(parar=lambda: None)
        tarefa = asyncio.create_task(tv.tato_vivo_loop(daemon, motor))
        for _ in range(2000):
            if len(tiques) >= 5:
                break
            await asyncio.sleep(0.005)
        parar.set()
        await asyncio.wait_for(tarefa, 3.0)
        return loja.contas

    esperado = {"fonte_de_fora.pedidos": 7, "fonte_de_fora.recusas_do_teto": 1}
    assert asyncio.run(corrida()) == esperado


class _Cliente:
    def __init__(self, contadores: dict[str, int]) -> None:
        self._contadores = contadores

    async def __aenter__(self) -> _Cliente:
        return self

    async def __aexit__(self, *_a: object) -> bool:
        return False

    async def call(self, metodo: str, params: Any = None) -> Any:
        return {
            "daemon.status": {}, "profile.list": {"profiles": []},
            "daemon.state_full": {"counters": self._contadores},
            "controller.list": {"controllers": []},
        }[metodo]


def test_o_doctor_diz_a_conta_da_fonte_de_fora_que_o_servico_subiu(
        monkeypatch: pytest.MonkeyPatch) -> None:
    contas = {"fonte_de_fora.pedidos": 9, "fonte_de_fora.escritas": 8}
    monkeypatch.setattr(cmd_doctor.IpcClient, "connect", lambda *_a, **_k: _Cliente(contas))
    linhas = asyncio.run(cmd_doctor._daemon_checks())
    dita = "extensões, pedidos ao serviço: 9 pedidos, 8 escritas"
    assert any(f.startswith(dita) for _t, f in linhas)
