"""A chave da extensão diz quando a porta recusa (29/11/2026).

A sprint A-CHAVE-DA-EXTENSAO-DIZ-QUANDO-A-PORTA-RECUSA-01, decisão
D-2911-A-CHAVE-DA-EXTENSAO-DIZ-BARRADA (a validar pelo usuário). Em 02/11, 9513 ``haptica.tocar``
foram recusados em 40 minutos com o cartão verde: a porta não contava recusa, e a chave só
via o processo. Aqui, com a porta, o socket, o supervisor e o arquivo do estado de verdade:

1. 20 recusas em 60 s deixam a chave da extensão «Barrada», laranja, com a contagem e a última
   recusa na dica; 19 não acendem, e um gesto isolado nunca;
2. 60 s sem recusa devolvem o verde;
3. recusas de um controle só (P1 a P4, cabo e rádio) acendem igual, e os outros três seguem
   tocando;
4. a chave de uma extensão não acende pela recusa de outra, e desligada não acende.
"""

from __future__ import annotations

import asyncio
import os
import pathlib
import time
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07
from hefesto_dualsense4unix.mods.instalador import Lugares, ler_estado
from hefesto_dualsense4unix.mods.porta import (
    JANELA_DAS_RECUSAS_S,
    PISO_DAS_RECUSAS,
    recusas_da_linha,
)
from hefesto_dualsense4unix.mods.supervisor import EstadoDaModificacao, Supervisor
from tests.unit.test_a_coluna_agora_e_o_parar_tudo_vem_do_servico import curto  # noqa: F401
from tests.unit.test_a_porta_entrega_as_entradas_de_cada_controle import _Extensao
from tests.unit.test_o_movimento_chega_as_extensoes import MESAS, UNIQS

PERMISSOES = ["escrever:luz"]


class _Relogios:
    """O monotônico e o de parede da porta, andando juntos e só quando o teste manda."""

    def __init__(self) -> None:
        self.t = 1000.0
        self.parede = time.time()

    def __call__(self) -> float:
        return self.t

    def agora(self) -> float:
        return self.parede

    def andar(self, segundos: float) -> None:
        self.t += segundos
        self.parede += segundos


def _supervisor(curto: pathlib.Path, relogios: _Relogios, o_jogo: Any) -> Supervisor:  # noqa: F811
    lar = Lugares(curto / "cod", curto / "dados", curto / "registro.json",
                  curto / "estado.json")

    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    sup = Supervisor(EventBus(), escritor=escritor, o_jogo_escreve=o_jogo,
                     uniq_do_posto=lambda: UNIQS[0], lugares=lar, porta=curto / "mods.sock",
                     procurar_bwrap=False, procurar_proxy_dbus=False)
    sup.porta._relogio = relogios
    sup.porta._parede = relogios.agora
    for mod in ("exemplo", "outra"):
        sup._estados[mod] = EstadoDaModificacao("rodando", pid=os.getpid())
    return sup


async def _entrar(sup: Supervisor, curto: pathlib.Path, ficha: str, mod: str) -> _Extensao:  # noqa: F811
    sup.porta.registrar(ficha, mod, os.getpid(), PERMISSOES)
    ext = _Extensao(curto / "mods.sock")
    ola = await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": ficha})
    assert "result" in ola, ola
    return ext


async def _pedir_luz(ext: _Extensao, uniq: str, vezes: int) -> list[dict[str, Any]]:
    return [await asyncio.to_thread(ext.pedir, "luz.set", {"uniq": uniq, "rgb": [9, 9, 9]})
            for _ in range(vezes)]


async def _esperar_o_arquivo(sup: Supervisor, mod: str, total: int) -> dict[str, Any]:
    prazo = time.monotonic() + 3.0
    while time.monotonic() < prazo:
        linha = ler_estado(sup.lugares.estado).get(mod, {})
        if (linha.get("recusas") or {}).get("total") == total:
            return linha
        await asyncio.sleep(0.05)
    return ler_estado(sup.lugares.estado).get(mod, {})


def _item(linha: dict[str, Any], *, ligada: bool = True) -> a07._Instalada:
    entrada = SimpleNamespace(id="exemplo", nome="Minha extensão", origem="oficial",
                              versao="0.1.0", ligada=ligada)
    return a07._Instalada(entrada, None, str(linha.get("estado") or ""), "", "",
                          linha.get("recusas"))


def _chave(linha: dict[str, Any], relogios: _Relogios, monkeypatch: pytest.MonkeyPatch,
           *, ligada: bool = True) -> str:
    monkeypatch.setattr(time, "time", relogios.agora)
    return exp.extensao_html(a07._extensao_de(_item(linha, ligada=ligada)))


def _a_chave(html: str) -> str:
    inicio = html.index('<span class="nj-tog')
    return html[inicio:html.index("</span></span>", inicio) + len("</span></span>")]


async def _corrida(curto: pathlib.Path, vezes: int, uniq: str, o_jogo: Any,  # noqa: F811
                   relogios: _Relogios, depois: Any = None) -> dict[str, Any]:
    sup = _supervisor(curto, relogios, o_jogo)
    await sup.porta.iniciar()
    ext = await _entrar(sup, curto, "ficha", "exemplo")
    try:
        respostas = await _pedir_luz(ext, uniq, vezes)
        linha = await _esperar_o_arquivo(sup, "exemplo", vezes)
        extra = await depois(sup, ext) if depois else None
        return {"respostas": respostas, "linha": linha, "extra": extra,
                "conta": sup.porta.recusas_de("exemplo")}
    finally:
        ext.fechar()
        await sup.parar()


def _o_jogo_escreve_em(uniq: str) -> Any:
    return lambda alvo, canal: alvo == uniq


def test_a_porta_conta_cada_recusa_por_extensao_e_por_motivo(
    curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    relogios = _Relogios()
    r = asyncio.run(_corrida(curto, PISO_DAS_RECUSAS, UNIQS[0], _o_jogo_escreve_em(UNIQS[0]),
                             relogios))
    assert all("error" in x for x in r["respostas"]), r["respostas"][:1]
    conta = r["conta"]
    assert conta is not None and conta.total == PISO_DAS_RECUSAS, conta
    assert list(conta.por_motivo.values()) == [PISO_DAS_RECUSAS]
    assert "jogo" in conta.ultima, conta.ultima
    assert r["linha"]["recusas"]["total"] == PISO_DAS_RECUSAS, "o arquivo não recebeu a conta"
    assert r["linha"]["recusas"]["frase"] == conta.ultima


def test_vinte_recusas_acendem_a_chave_barrada_com_a_dica(
    curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    """Prova da D-2911-A-CHAVE-DA-EXTENSAO-DIZ-BARRADA."""
    relogios = _Relogios()
    r = asyncio.run(_corrida(curto, PISO_DAS_RECUSAS, UNIQS[0], _o_jogo_escreve_em(UNIQS[0]),
                             relogios))
    chave = _a_chave(_chave(r["linha"], relogios, monkeypatch))
    assert 'class="nj-tog ligado aviso"' in chave, chave
    assert '<span class="txt">Barrada</span>' in chave, chave
    assert f"{PISO_DAS_RECUSAS} pedidos recusados no último minuto. O último, " in chave, chave
    assert r["linha"]["recusas"]["frase"].rstrip(".") in chave, chave


@pytest.mark.parametrize("vezes", [1, PISO_DAS_RECUSAS - 1])
def test_recusa_de_um_gesto_isolado_nao_acende(
    curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch, vezes: int,  # noqa: F811
) -> None:
    relogios = _Relogios()
    r = asyncio.run(_corrida(curto, vezes, UNIQS[0], _o_jogo_escreve_em(UNIQS[0]), relogios))
    assert r["linha"]["recusas"]["total"] == vezes
    chave = _a_chave(_chave(r["linha"], relogios, monkeypatch))
    assert 'class="nj-tog ligado"' in chave and "Ligada" in chave, chave
    assert "aviso" not in chave and "Barrada" not in chave, chave


def test_sessenta_segundos_sem_recusa_devolvem_o_verde(
    curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    relogios = _Relogios()
    r = asyncio.run(_corrida(curto, PISO_DAS_RECUSAS, UNIQS[0], _o_jogo_escreve_em(UNIQS[0]),
                             relogios))
    relogios.andar(JANELA_DAS_RECUSAS_S - 0.5)
    assert "Barrada" in _chave(r["linha"], relogios, monkeypatch), "apagou antes de 60 s"
    relogios.andar(0.5)
    chave = _a_chave(_chave(r["linha"], relogios, monkeypatch))
    assert "Ligada" in chave and "aviso" not in chave, chave
    assert recusas_da_linha(r["linha"]["recusas"], relogios.agora()) is None


def test_a_recusa_velha_sai_da_conta_da_porta(
    curto: pathlib.Path,  # noqa: F811
) -> None:
    relogios = _Relogios()

    async def depois(sup: Supervisor, ext: _Extensao) -> Any:
        relogios.andar(JANELA_DAS_RECUSAS_S)
        return sup.porta.recusas_de("exemplo")

    r = asyncio.run(_corrida(curto, PISO_DAS_RECUSAS, UNIQS[0], _o_jogo_escreve_em(UNIQS[0]),
                             relogios, depois))
    assert r["extra"] is None, "a recusa de 60 s atrás seguiu na conta"


@pytest.mark.parametrize("mesa", list(MESAS))
@pytest.mark.parametrize("barrado", range(4))
def test_recusas_de_um_controle_acendem_igual_e_os_outros_seguem_tocando(
    curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch, mesa: str, barrado: int,  # noqa: F811
) -> None:
    """Cada um dos quatro controles, na mesa de cabos e rádios: a conta é da extensão, e o
    controle que a porta não recusa recebe a luz."""
    relogios = _Relogios()
    uniq = UNIQS[barrado]
    outros = [u for u in UNIQS[: len(MESAS[mesa])] if u != uniq]

    async def depois(sup: Supervisor, ext: _Extensao) -> Any:
        return {u: await _pedir_luz(ext, u, 1) for u in outros}

    r = asyncio.run(_corrida(curto, PISO_DAS_RECUSAS, uniq, _o_jogo_escreve_em(uniq),
                             relogios, depois))
    assert "Barrada" in _chave(r["linha"], relogios, monkeypatch)
    for outro, (resposta,) in r["extra"].items():
        assert "result" in resposta, (outro, resposta)
    assert r["conta"].total == PISO_DAS_RECUSAS, "a luz dos outros entrou na conta"


def test_a_recusa_de_uma_extensao_nao_acende_a_chave_da_outra(
    curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    relogios = _Relogios()

    async def depois(sup: Supervisor, ext: _Extensao) -> Any:
        outra = await _entrar(sup, curto, "outra-ficha", "outra")
        try:
            await _pedir_luz(outra, UNIQS[1], 3)
        finally:
            outra.fechar()
        return sup.porta.recusas_de("outra")

    r = asyncio.run(_corrida(curto, PISO_DAS_RECUSAS, UNIQS[0], _o_jogo_escreve_em(UNIQS[0]),
                             relogios, depois))
    assert r["conta"].total == PISO_DAS_RECUSAS and r["extra"] is None
    assert "Barrada" in _chave(r["linha"], relogios, monkeypatch)


def test_extensao_desligada_nao_acende(
    curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    relogios = _Relogios()
    r = asyncio.run(_corrida(curto, PISO_DAS_RECUSAS, UNIQS[0], _o_jogo_escreve_em(UNIQS[0]),
                             relogios))
    chave = _a_chave(_chave(r["linha"], relogios, monkeypatch, ligada=False))
    assert "Desligada" in chave and "aviso" not in chave, chave


def test_o_processo_que_caiu_vence_a_barrada(
    curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    relogios = _Relogios()
    r = asyncio.run(_corrida(curto, PISO_DAS_RECUSAS, UNIQS[0], _o_jogo_escreve_em(UNIQS[0]),
                             relogios))
    chave = _a_chave(_chave({**r["linha"], "estado": "parou"}, relogios, monkeypatch))
    assert "Caiu" in chave and "Barrada" not in chave, chave


def test_linha_do_estado_que_nao_se_le_nao_acende() -> None:
    agora = time.time()
    bom = {"total": 30, "por_motivo": {"-32014": 30}, "frase": "x", "motivo": -32014,
           "em": agora}
    assert recusas_da_linha(bom, agora) is not None
    ruins: list[Any] = [None, [], {}, {**bom, "total": "30"}, {**bom, "total": True},
              {**bom, "em": "agora"}, {**bom, "frase": 3}, {**bom, "motivo": None}]
    for ruim in ruins:
        assert recusas_da_linha(ruim, agora) is None, ruim


def test_a_chave_barrada_tem_o_desenho_escolhido() -> None:
    """O desenho A: «Barrada» na classe ``aviso``, e o CSS é o do desenho (laranja)."""
    css = (pathlib.Path(exp.__file__).parent / "experimental" / "experimental.css").read_text(
        encoding="utf-8")
    assert ".nj-tog.ligado.aviso { border-color:var(--orange)" in css
    assert ".nj-tog.ligado.aviso .pino { background:transparent" in css


def test_a_aba_le_a_conta_pelo_arquivo_que_o_supervisor_grava(
    curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    """O fio inteiro: o arquivo que o supervisor grava chega à linha da aba pelo leitor do
    registro (``_ler_as_instaladas``), e a chave acende por ele."""
    from hefesto_dualsense4unix.mods import instalador

    relogios = _Relogios()
    entrada = SimpleNamespace(id="exemplo", nome="Minha extensão", origem="oficial",
                              versao="0.1.0", ligada=True)

    async def depois(sup: Supervisor, ext: _Extensao) -> Any:
        monkeypatch.setattr(a07, "_lugares", lambda: sup.lugares)
        monkeypatch.setattr(instalador, "ler_registro", lambda caminho: {"exemplo": entrada})
        return a07._ler_as_instaladas()

    r = asyncio.run(_corrida(curto, PISO_DAS_RECUSAS, UNIQS[0], _o_jogo_escreve_em(UNIQS[0]),
                             relogios, depois))
    (item,) = r["extra"]
    assert item.recusas == r["linha"]["recusas"], "a aba não leu a conta do arquivo"
    monkeypatch.setattr(time, "time", relogios.agora)
    chave = _a_chave(exp.extensao_html(a07._extensao_de(item)))
    assert '<span class="txt">Barrada</span>' in chave, chave
