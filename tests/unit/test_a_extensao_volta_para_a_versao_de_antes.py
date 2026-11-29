"""A extensão volta para a versão de antes (29/11/2026).

A sprint A-EXTENSAO-VOLTA-PARA-A-VERSAO-DE-ANTES-01. D-2911-A-EXTENSAO-VOLTA-PARA-A-VERSAO-DE-ANTES:
a atualização já guardava a pasta anterior (uma só), mas só a queda ao abrir a devolvia, e a
estável soltava o aceite de antes. Agora o comando ``mod voltar <id>`` devolve a guardada, com o
registro, e a versão provada guarda o aceite para isso. Os repositórios são ``git init`` locais
abertos por ``file://``, num lar de mentira: nenhuma prova fala com a rede, com o serviço do
usuário, com um jogo nem com um aparelho (a volta só toca o código e o registro da extensão).

Medida de antes da cura: não havia ``voltar`` no instalador nem no ``mod``; a versão provada
tinha ``aceite_anterior`` vazio.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas): ``_trocar_o_codigo`` apagando a
guarda reprova o voltar e a guarda; o ``dar_por_provada`` soltando o aceite reprova a volta
depois da prova; sem a marca de troca e a espera, a volta com a extensão ligada deixa o processo
velho vivo; sem o commit esperando, a atualização sozinha desfaz a volta; sem religar a que
esperava o «sim», a de antes volta desligada, esperando um «sim» que já tinha.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from typer.testing import CliRunner

from hefesto_dualsense4unix.cli.cmd_mod import app
from hefesto_dualsense4unix.mods import instalador, opcoes
from hefesto_dualsense4unix.mods.instalador import (
    InstalacaoRecusadaError,
    Lugares,
    commit_novo,
    gravar_registro,
    ler_registro,
    manifesto_instalado,
)
from tests.unit import test_a_atualizacao_da_extensao_espera_o_jogo_e_volta_se_cair as _vizinho

curto, lar, remoto = _vizinho.curto, _vizinho.lar, _vizinho.remoto
_ate, _instalar_ligada = _vizinho._ate, _vizinho._instalar_ligada
_publicar, _rodando = _vizinho._publicar, _vizinho._rodando
_supervisor_rapido = _vizinho._supervisor_rapido
_publicar_com = _vizinho._publicar_com

_ACEITE_DA_NOVA = _vizinho._ACEITE_DA_NOVA
_atualizar_e_dar_o_sim_a_nova = _vizinho._atualizar_e_dar_o_sim_a_nova


def _codigo(lar: Lugares) -> str:
    return (lar.codigo / "exemplo" / "mod.py").read_text("utf-8")


def test_atualizar_e_voltar_devolve_codigo_versao_aceite_e_opcoes(
        lar: Lugares, remoto: Path) -> None:
    """Prova da D-2911-A-EXTENSAO-VOLTA-PARA-A-VERSAO-DE-ANTES."""
    _instalar_ligada(lar, remoto, ligada=False)
    de_antes = ler_registro(lar.registro)["exemplo"]
    codigo_de_antes = _codigo(lar)
    guardada = opcoes.caminho("exemplo", lar)
    guardada.parent.mkdir(parents=True, exist_ok=True)
    guardada.write_text(json.dumps({"ligado": True}), encoding="utf-8")
    _publicar_com(remoto, "0.2.0", "print('v2')\n")
    instalador.atualizar("exemplo", lugares=lar)
    assert _codigo(lar) == "print('v2')\n"
    registro = ler_registro(lar.registro)
    for campo, valor in _ACEITE_DA_NOVA.items():
        setattr(registro["exemplo"], campo, valor)
    gravar_registro(lar.registro, registro)

    volta = instalador.voltar("exemplo", lugares=lar)

    assert (volta.versao, volta.commit) == ("0.1.0", de_antes.commit)
    assert _codigo(lar) == codigo_de_antes
    assert manifesto_instalado("exemplo", lugares=lar).versao == "0.1.0"
    gravada = ler_registro(lar.registro)["exemplo"]
    assert {c: getattr(gravada, c) for c in _ACEITE_DA_NOVA} == {
        c: getattr(de_antes, c) for c in _ACEITE_DA_NOVA}, "a permissão nova ficou"
    assert json.loads(guardada.read_text("utf-8")) == {"ligado": True}
    assert not (lar.codigo / ".exemplo.anterior").exists()
    assert gravada.versao_esperando == "0.2.0" and not gravada.em_prova


def test_voltar_de_novo_nao_ha_e_nada_muda(lar: Lugares, remoto: Path) -> None:
    _instalar_ligada(lar, remoto, ligada=False)
    _publicar(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar)
    instalador.voltar("exemplo", lugares=lar)
    antes = (lar.registro.read_bytes(), _codigo(lar))
    try:
        instalador.voltar("exemplo", lugares=lar)
    except InstalacaoRecusadaError as exc:
        assert "não tem versão de antes" in str(exc)
    else:
        raise AssertionError("voltou duas vezes")
    assert (lar.registro.read_bytes(), _codigo(lar)) == antes


def test_a_extensao_sem_atualizacao_ou_fora_do_registro_recusa_com_frase(
        lar: Lugares, remoto: Path) -> None:
    _instalar_ligada(lar, remoto, ligada=False)
    for alvo, frase in (("exemplo", "não tem versão de antes"), ("outra", "não está instalada")):
        try:
            instalador.voltar(alvo, lugares=lar)
        except InstalacaoRecusadaError as exc:
            assert frase in str(exc)
        else:
            raise AssertionError(alvo)


def test_a_versao_provada_guarda_o_aceite_e_a_volta_o_devolve(
        lar: Lugares, remoto: Path) -> None:
    de_antes, nova = _atualizar_e_dar_o_sim_a_nova(lar, remoto)
    instalador.dar_por_provada(lar, "exemplo", nova)
    provada = ler_registro(lar.registro)["exemplo"]
    assert not provada.em_prova and provada.aceite_anterior is not None
    instalador.voltar("exemplo", lugares=lar)
    gravada = ler_registro(lar.registro)["exemplo"]
    assert {c: getattr(gravada, c) for c in _ACEITE_DA_NOVA} == de_antes
    assert gravada.aceite_anterior is None


def test_sem_o_aceite_guardado_a_volta_so_mantem_o_que_a_de_antes_pedia(
        lar: Lugares, remoto: Path) -> None:
    _instalar_ligada(lar, remoto, ligada=False)
    _publicar(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar)
    registro = ler_registro(lar.registro)
    registro["exemplo"].aceite_anterior = None
    registro["exemplo"].permissoes_aceitas = ["ler:estado", "bluetooth", "rede"]
    gravar_registro(lar.registro, registro)
    instalador.voltar("exemplo", lugares=lar)
    assert ler_registro(lar.registro)["exemplo"].permissoes_aceitas == ["ler:estado"]


def test_a_atualizacao_sozinha_nao_desfaz_a_volta(
        lar: Lugares, remoto: Path, monkeypatch) -> None:
    _instalar_ligada(lar, remoto, ligada=False)
    nova = _publicar(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar)
    volta = instalador.voltar("exemplo", lugares=lar)
    monkeypatch.setattr(instalador, "perguntar_ao_remoto",
                        lambda e, r: instalador.RespostaDoRemoto(nova))
    assert volta.commit_esperando == nova
    assert commit_novo(ler_registro(lar.registro)["exemplo"], lugares=lar) is None


def test_a_volta_nao_mexe_na_linha_de_outra_extensao(lar: Lugares, remoto: Path) -> None:
    _instalar_ligada(lar, remoto, ligada=False)
    registro = ler_registro(lar.registro)
    vizinha = registro["exemplo"].model_copy(update={"id": "vizinha", "nome": "Vizinha"})
    registro["vizinha"] = vizinha
    gravar_registro(lar.registro, registro)
    _publicar(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar)
    antes = ler_registro(lar.registro)["vizinha"].model_dump()
    instalador.voltar("exemplo", lugares=lar)
    assert ler_registro(lar.registro)["vizinha"].model_dump() == antes


def test_ligada_a_volta_para_a_atual_e_o_servico_reabre_a_guardada_uma_vez(
        lar: Lugares, remoto: Path, monkeypatch) -> None:
    _instalar_ligada(lar, remoto, atualiza_sozinha=False)

    async def corrida() -> None:
        sup = _supervisor_rapido(lar)
        await sup.iniciar()
        try:
            await _ate(lambda: _rodando(sup))
            pid_um = sup.pid_de("exemplo")
            _publicar_com(remoto, "0.2.0", _vizinho._vizinho._O_FILHO + "#2\n")
            await asyncio.to_thread(instalador.atualizar, "exemplo", lugares=lar)
            await _ate(lambda: _rodando(sup) and sup.pid_de("exemplo") != pid_um)
            pid_dois = sup.pid_de("exemplo")
            vivo_na_troca: list[bool] = []
            de_verdade = instalador._devolver_a_guardada

            def espia(*args, **kwargs) -> None:
                vivo_na_troca.append(instalador._pid_vivo(pid_dois))
                de_verdade(*args, **kwargs)

            monkeypatch.setattr(instalador, "_devolver_a_guardada", espia)
            volta = await asyncio.to_thread(instalador.voltar, "exemplo", lugares=lar)
            assert volta.ligada and volta.versao == "0.1.0" and not volta.em_troca
            assert vivo_na_troca == [False], "o código trocou com o processo de agora vivo"
            await _ate(lambda: _rodando(sup) and sup.pid_de("exemplo") not in (pid_um, pid_dois))
            pids = {sup.pid_de("exemplo")}
            for _ in range(30):
                await asyncio.sleep(0.03)
                pids.add(sup.pid_de("exemplo"))
            assert len(pids) == 1, f"reabriu mais de uma vez: {pids}"
            assert "#2" not in _codigo(lar)
        finally:
            await sup.parar()

    asyncio.run(corrida())


def test_o_comando_mod_voltar_diz_a_frase_e_recusa_sem_guarda(
        lar: Lugares, remoto: Path) -> None:
    _instalar_ligada(lar, remoto, ligada=False)
    sem = CliRunner().invoke(app, ["voltar", "exemplo"])
    assert sem.exit_code == 1 and "não tem versão de antes" in sem.output
    _publicar(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar)
    feito = CliRunner().invoke(app, ["voltar", "exemplo"])
    assert feito.exit_code == 0, feito.output
    assert "voltou para a versão 0.1.0" in feito.output
    assert ler_registro(lar.registro)["exemplo"].versao == "0.1.0"


def test_a_volta_da_que_espera_o_sim_devolve_a_de_antes_ligada(
        lar: Lugares, remoto: Path) -> None:
    _instalar_ligada(lar, remoto)
    _publicar(remoto, "0.2.0", permissoes=("ler:estado", "rede:internet"))
    feito = instalador.atualizar("exemplo", lugares=lar)
    nova = ler_registro(lar.registro)["exemplo"]
    assert feito.permissoes_novas == ["rede:internet"]
    assert not nova.ligada and nova.espera_o_sim

    instalador.voltar("exemplo", lugares=lar)

    gravada = ler_registro(lar.registro)["exemplo"]
    assert gravada.versao == "0.1.0" and gravada.permissoes_aceitas == ["ler:estado"]
    assert gravada.ligada and not gravada.espera_o_sim, "a de antes esperou o sim que já tinha"


def test_a_volta_da_que_espera_o_sim_sem_o_aceite_guardado_segue_esperando(
        lar: Lugares, remoto: Path) -> None:
    _instalar_ligada(lar, remoto)
    _publicar(remoto, "0.2.0", permissoes=("ler:estado", "rede:internet"))
    instalador.atualizar("exemplo", lugares=lar)
    registro = ler_registro(lar.registro)
    registro["exemplo"].aceite_anterior = None
    registro["exemplo"].permissoes_aceitas = []
    gravar_registro(lar.registro, registro)

    instalador.voltar("exemplo", lugares=lar)

    gravada = ler_registro(lar.registro)["exemplo"]
    assert gravada.versao == "0.1.0" and not gravada.ligada and gravada.espera_o_sim


def test_a_volta_anota_o_gesto_antes_de_marcar_a_troca_e_recusa_se_a_atual_nao_para(
        lar: Lugares, remoto: Path, monkeypatch) -> None:
    _instalar_ligada(lar, remoto)
    _publicar(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar)
    gravacoes: list[str] = []
    de_verdade = instalador.mudar_o_registro

    def espia(*args, **kwargs):
        diario = lar.diario_dos_gestos
        gravacoes.append(diario.read_text("utf-8") if diario.exists() else "")
        return de_verdade(*args, **kwargs)

    monkeypatch.setattr(instalador, "mudar_o_registro", espia)
    monkeypatch.setattr(instalador, "esperar_parar", lambda *_a, **_k: False)
    try:
        instalador.voltar("exemplo", lugares=lar, por="comando")
    except InstalacaoRecusadaError as exc:
        assert "não parou" in str(exc)
    else:
        raise AssertionError("voltou com a versão de agora viva")
    assert gravacoes and all(
        "[gesto] mod voltar exemplo por=comando" in g for g in gravacoes), gravacoes
    gravada = ler_registro(lar.registro)["exemplo"]
    assert gravada.versao == "0.2.0" and gravada.ligada and not gravada.em_troca
    assert (lar.codigo / ".exemplo.anterior").is_dir()
