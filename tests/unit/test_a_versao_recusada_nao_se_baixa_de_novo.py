"""A versão recusada não se baixa de novo.

Sprint A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO-01.
Decisão D-2911-A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO.

Medido em 29/11/2026, em lar de mentira, com a versão 0.2.0 trazendo um campo que este Hefesto não
conhece: a recusa do manifesto da versão nova acontecia antes do ``_marcar_a_espera``, o registro
ficava sem ``commit_esperando`` nem motivo, o ``commit_novo`` devolvia o mesmo commit a cada volta
e o supervisor voltava em 10 minutos. Três voltas, três clones, três recusas. A cura grava a marca
na recusa, o supervisor volta no intervalo da extensão (seis horas de fábrica) e a frase da porta
vem antes da do campo desconhecido.

Os repositórios são ``git init`` locais, abertos por ``file://``, num lar de mentira: nenhuma prova
fala com a rede de fora, com o serviço nem com um jogo.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- a marca tirada do ``atualizar`` reprova
  ``test_a_recusa_do_manifesto_grava_o_commit_e_o_motivo`` e
  ``test_tres_voltas_do_supervisor_clonam_uma_vez``;
- a volta do supervisor virada para a espera curta reprova
  ``test_a_recusa_do_manifesto_volta_no_intervalo_e_a_falta_de_rede_na_espera_curta``;
- a faixa da porta lida depois do ``model_validate`` reprova
  ``test_a_porta_acima_com_campo_novo_recusa_falando_da_porta``;
- o ``VersaoRecusadaError`` do lançador virado em recusa comum reprova
  ``test_a_recusa_do_lancador_da_versao_nova_tambem_fica_marcada``;
- o ``commit_novo`` que ignora o Hefesto da recusa reprova
  ``test_o_hefesto_novo_volta_a_tentar_a_versao_recusada``.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import pytest

import hefesto_dualsense4unix
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import (
    InstalacaoRecusadaError,
    Lugares,
    atualizar,
    commit_novo,
    ler_registro,
)
from hefesto_dualsense4unix.mods.manifesto import (
    API_DAS_MODIFICACOES,
    ManifestoRecusadoError,
    ler_manifesto,
)
from tests.unit import test_a_extensao_instalada_pelo_git_se_atualiza_sozinha as _vizinho

curto, lar, remoto = _vizinho.curto, _vizinho.lar, _vizinho.remoto
_instalar_ligada, _publicar = _vizinho._instalar_ligada, _vizinho._publicar
_supervisor_rapido = _vizinho._supervisor_rapido

_DO_FUTURO = {"hefesto": "99.0", "campo_do_futuro": {"x": 1}}
_FRASE_DO_FUTURO = "«Exemplo» pede o Hefesto 99.0 ou mais novo."


@pytest.fixture
def clones(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Um dublê que conta cada ``_clonar`` e chama o verdadeiro."""
    contados: list[str] = []
    verdadeiro = instalador._clonar

    def contando(endereco: str, ref: str | None, destino: Path) -> str:
        contados.append(endereco)
        return verdadeiro(endereco, ref, destino)

    monkeypatch.setattr(instalador, "_clonar", contando)
    return contados


def test_a_recusa_do_manifesto_grava_o_commit_e_o_motivo(
    lar: Lugares, remoto: Path, clones: list[str]
) -> None:
    """D-2911-A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO: o commit recusado fica marcado."""
    _instalar_ligada(lar, remoto)
    antes = len(clones)
    ruim = _publicar(remoto, "0.2.0", **_DO_FUTURO)
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        atualizar("exemplo", lugares=lar, sozinha=True)
    assert recusa.value.frase == _FRASE_DO_FUTURO
    entrada = ler_registro(lar.registro)["exemplo"]
    assert (entrada.commit_esperando, entrada.versao_esperando) == (ruim, "0.2.0")
    assert entrada.motivo_da_espera == "A 0.2.0 pede o Hefesto 99.0 ou mais novo."
    assert entrada.versao == "0.1.0" and entrada.ligada
    assert commit_novo(entrada, lugares=lar) is None, "o commit recusado voltou a ser oferecido"
    assert len(clones) - antes == 1


def test_tres_voltas_do_supervisor_clonam_uma_vez(
    lar: Lugares, remoto: Path, clones: list[str]
) -> None:
    """D-2911-A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO: a segunda volta não clona.

    D-1911-O-QUE-O-HEFESTO-BAIXA-TEM-DONO-E-PRAZO.
    """
    _instalar_ligada(lar, remoto, intervalo_da_atualizacao_s=0.0)
    antes = len(clones)
    _publicar(remoto, "0.2.0", **_DO_FUTURO)
    sup = _supervisor_rapido(lar)

    async def corrida() -> None:
        for _ in range(3):
            entrada = ler_registro(lar.registro)["exemplo"]
            assert await sup.atualizar_sozinha(entrada) is False

    asyncio.run(corrida())
    assert len(clones) - antes == 1, "a versão recusada foi baixada de novo"


def test_um_commit_mais_novo_volta_a_ser_tentado(
    lar: Lugares, remoto: Path, clones: list[str]
) -> None:
    """D-2911-A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO: a marca vale para aquele commit só."""
    _instalar_ligada(lar, remoto, intervalo_da_atualizacao_s=0.0)
    _publicar(remoto, "0.2.0", **_DO_FUTURO)
    sup = _supervisor_rapido(lar)

    async def corrida() -> bool:
        assert await sup.atualizar_sozinha(ler_registro(lar.registro)["exemplo"]) is False
        boa = _publicar(remoto, "0.3.0")
        entrada = ler_registro(lar.registro)["exemplo"]
        assert commit_novo(entrada, lugares=lar) == boa
        return await sup.atualizar_sozinha(entrada)

    assert asyncio.run(corrida()) is True
    entrada = ler_registro(lar.registro)["exemplo"]
    assert entrada.versao == "0.3.0" and entrada.versao_esperando == ""
    assert entrada.commit_esperando == "" and entrada.motivo_da_espera == ""


def test_o_hefesto_novo_volta_a_tentar_a_versao_recusada(
    lar: Lugares, remoto: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-2911-A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO: depois de atualizar o Hefesto, a vigia baixa
    a versão que o Hefesto de antes recusou, sem o «Atualizar»."""
    _instalar_ligada(lar, remoto, intervalo_da_atualizacao_s=0.0)
    ruim = _publicar(remoto, "0.2.0", hefesto="99.0")
    sup = _supervisor_rapido(lar)

    async def volta() -> bool:
        return await sup.atualizar_sozinha(ler_registro(lar.registro)["exemplo"])

    assert asyncio.run(volta()) is False
    entrada = ler_registro(lar.registro)["exemplo"]
    assert entrada.hefesto_da_recusa == hefesto_dualsense4unix.__version__
    assert commit_novo(entrada, lugares=lar) is None
    monkeypatch.setattr(hefesto_dualsense4unix, "__version__", "99.0")
    assert commit_novo(entrada, lugares=lar) == ruim
    assert asyncio.run(volta()) is True
    entrada = ler_registro(lar.registro)["exemplo"]
    assert (entrada.versao, entrada.commit_esperando, entrada.hefesto_da_recusa) == (
        "0.2.0", "", "")


def test_a_recusa_do_manifesto_volta_no_intervalo_e_a_falta_de_rede_na_espera_curta(
    lar: Lugares, remoto: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-2911-A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO: seis horas para a recusa, dez minutos
    (a espera curta) para a falta de resposta do git."""
    _instalar_ligada(lar, remoto, intervalo_da_atualizacao_s=6 * 3600.0)
    _publicar(remoto, "0.2.0", **_DO_FUTURO)
    sup = _supervisor_rapido(lar)
    sup.espera_depois_da_falha_s = 600.0

    async def volta() -> float:
        agora = time.monotonic()
        await sup.atualizar_sozinha(ler_registro(lar.registro)["exemplo"])
        return sup._proxima_conferencia["exemplo"] - agora

    assert asyncio.run(volta()) > 6 * 3600.0 - 5.0, "a recusa do manifesto voltou cedo"

    monkeypatch.setattr(
        instalador, "perguntar_ao_remoto",
        lambda endereco, ref: instalador.RespostaDoRemoto(None, motivo="sem rede"))
    assert 590.0 < asyncio.run(volta()) <= 600.0 + 5.0


def test_a_recusa_do_lancador_da_versao_nova_tambem_fica_marcada(
    lar: Lugares, remoto: Path, clones: list[str]
) -> None:
    """D-2911-A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO: o conteúdo do commit recusa igual sempre."""
    _instalar_ligada(lar, remoto)
    ruim = _publicar(remoto, "0.2.0", tipos=["processo", "lancador"])
    with pytest.raises(InstalacaoRecusadaError):
        atualizar("exemplo", lugares=lar, sozinha=True)
    entrada = ler_registro(lar.registro)["exemplo"]
    assert entrada.commit_esperando == ruim and "lancador" in entrada.motivo_da_espera
    assert commit_novo(entrada, lugares=lar) is None


def test_o_atualizar_da_pessoa_tambem_marca(
    lar: Lugares, remoto: Path, clones: list[str]
) -> None:
    """D-2911-A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO: o mesmo gesto, sem a vigia."""
    _instalar_ligada(lar, remoto)
    ruim = _publicar(remoto, "0.2.0", **_DO_FUTURO)
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        atualizar("exemplo", lugares=lar)
    assert recusa.value.frase == _FRASE_DO_FUTURO
    assert ler_registro(lar.registro)["exemplo"].commit_esperando == ruim


def _manifesto_cru(**mais: Any) -> dict[str, Any]:
    base = {"id": "exemplo", "nome": "Exemplo", "versao": "2.0",  # (noqa-acento)
            "licenca": "MIT", "tipos": ["processo"],
            "processo": {"executar": ["python3", "mod.py"]}}
    return {**base, **mais}


def test_a_porta_acima_com_campo_novo_recusa_falando_da_porta(tmp_path: Path) -> None:
    """D-2911-A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO: a faixa da porta se lê antes dos campos."""
    (tmp_path / "hefesto-mod.json").write_text(json.dumps(
        _manifesto_cru(api=">=3", campo_do_futuro={"x": 1})), encoding="utf-8")
    with pytest.raises(ManifestoRecusadoError) as recusa:
        ler_manifesto(tmp_path)
    assert recusa.value.frase == (
        f"«Exemplo» pede a porta >=3, e este Hefesto fala a {API_DAS_MODIFICACOES}.")
    assert recusa.value.versao == "2.0"


def test_a_porta_ilegivel_ou_dentro_da_faixa_deixa_o_esquema_falar(tmp_path: Path) -> None:
    """D-2911-A-VERSAO-RECUSADA-NAO-SE-BAIXA-DE-NOVO: só a faixa acima da porta barra antes."""
    for api, mais in ((">=1,<3", {"campo_do_futuro": 1}), ("abc", {})):
        (tmp_path / "hefesto-mod.json").write_text(
            json.dumps(_manifesto_cru(api=api, **mais)), encoding="utf-8")
        with pytest.raises(ManifestoRecusadoError) as recusa:
            ler_manifesto(tmp_path)
        assert "pede a porta" not in recusa.value.frase


@pytest.mark.parametrize("faixa", [">=" + "9" * 5000, ">=" + chr(0x0663), "==" + chr(0xFF11)])
def test_a_faixa_torta_da_porta_nao_derruba_a_leitura(faixa: str) -> None:
    """A faixa com dígitos demais ou de outro alfabeto não passa na régua e não levanta erro cru."""
    from hefesto_dualsense4unix.mods import manifesto

    assert manifesto._CLAUSULA_DA_FAIXA.match(faixa) is None
    manifesto._recusar_a_porta_nova({"api": faixa})
