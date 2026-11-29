"""O clone de quem usa segue a tag assinada mais nova; o ``dev`` é escolha, e o Hefesto volta.

D-2911-O-CLONE-SEGUE-A-VERSAO-PUBLICADA-E-O-DEV-E-ESCOLHA: no canal ``publicado`` (o padrão) o alvo
é o commit da tag assinada mais nova que o ``HEAD`` alcança por avanço; no canal ``dev``, a ponta do
ramo. D-2911-O-HEFESTO-VOLTA-A-VERSAO-PUBLICADA-ANTERIOR: no canal publicado a peça Hefesto ganha o
«Voltar» ao commit de antes do avanço, com a cópia da configuração, e a versão que saiu fica
segurada até sair outra (nota à D-0811-O-HEFESTO-SE-ATUALIZA-INTEIRO-VOLTA-1: o motivo de o voltar
ficar de fora era o próximo puxar do ``dev``, que num canal por tag não existe).

Repositório de mentira em ``tmp_path``, chaves ``ed25519`` geradas no teste, o ``git`` real com a
configuração global e a do sistema desligadas e nenhuma rede: o remoto é um repositório nu local.
O lar é de mentira (``XDG_*``), e a escolha de quem usa mora no ``atualizador.json`` dele.
"""
from __future__ import annotations

import json
import socket
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa
from hefesto_dualsense4unix.app.actions import versao_ao_abrir as va
from tests.unit import test_o_avanco_do_dev_so_com_commit_assinado as assinado

Casa = assinado.Casa
casa = assinado.casa
base = assinado.base
_chave = assinado._chave
_git = assinado._git


@pytest.fixture(autouse=True)
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pasta = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_CACHE_HOME", ".cache"),
                     ("XDG_DATA_HOME", ".local/share")):
        (pasta / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(pasta / sub))
    monkeypatch.setenv("HOME", str(pasta))
    return pasta


@pytest.fixture(autouse=True)
def sem_rede(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[object]]:
    pedidos: list[object] = []
    conectar = socket.socket.connect

    def _conectar(sock: socket.socket, endereco: Any) -> None:
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            pedidos.append(endereco)
            raise OSError(f"o teste foi à rede: {endereco}")
        conectar(sock, endereco)

    monkeypatch.setattr(socket.socket, "connect", _conectar)
    yield pedidos
    assert not pedidos, f"o teste foi à rede: {pedidos}"


DA_CASA: Any = object()


def _publicar_versao(casa: Casa, versao: str, caminho: str, *, bump: bool = True) -> str:
    if bump:
        casa.escrever("pyproject.toml", f'version = "{versao}"\n')
    return casa.publicar(casa.chave, caminho, f"{versao}\n")


def _etiquetar(casa: Casa, nome: str, chave: Path | None) -> None:
    if chave is None:
        _git(casa.autor, "tag", "-a", "-m", nome, nome)
    else:
        _git(casa.autor, "-c", "gpg.format=ssh", "-c", f"user.signingkey={chave}",
             "tag", "-s", "-m", nome, nome)
    _git(casa.autor, "push", "-q", "origin", nome)


def _versao(casa: Casa, versao: str, chave: Any = DA_CASA, caminho: str = "src/um.py",
            *, bump: bool = True) -> str:
    commit = _publicar_versao(casa, versao, caminho, bump=bump)
    _etiquetar(casa, f"v{versao}", casa.chave if chave is DA_CASA else chave)
    return commit


def _baixar(casa: Casa, canal: str, segurada: str = "") -> str | None:
    return va.baixar(casa.clone, jogo_aberto=lambda: False, canal=canal, segurada=segurada)


def _avancar(casa: Casa, alvo: str) -> list[str]:
    pedidos: list[str] = []
    assert va.aplicar(casa.clone, alvo, jogo_aberto=lambda: False,
                      disparar=lambda _i: pedidos.append("serviço"),
                      instalar=lambda _r: pedidos.append("install"))
    return pedidos


def test_o_canal_publicado_vai_a_tag_e_o_dev_vai_a_ponta(casa: Casa) -> None:
    """D-2911-O-CLONE-SEGUE-A-VERSAO-PUBLICADA-E-O-DEV-E-ESCOLHA."""
    publicada = _versao(casa, "1.0.0")
    ponta = casa.publicar(casa.chave, "src/dois.py")

    assert _baixar(casa, at.CANAL_PUBLICADO) == publicada
    assert va.ler_a_baixa()["tag"] == "v1.0.0"
    assert _baixar(casa, at.CANAL_DEV) == ponta
    assert "tag" not in va.ler_a_baixa()


def test_a_tag_mais_nova_vale_por_partes_e_nao_por_texto(casa: Casa) -> None:
    _versao(casa, "0.9.5.9")
    nova = _versao(casa, "0.9.5.10")

    assert _baixar(casa, at.CANAL_PUBLICADO) == nova
    assert va.ler_a_baixa()["tag"] == "v0.9.5.10"


def test_a_tag_antiga_sem_assinatura_de_numero_maior_nao_esconde_a_nova(casa: Casa) -> None:
    """O remoto do projeto guarda ``v1.0.0`` a ``v4.0.0`` sem assinatura (a ``v3.12.0`` leve), de
    antes da numeração de agora, e o ``HEAD`` já tem todas: o número maior não diz que a nova
    chegou."""
    _etiquetar(casa, "v4.0.0", None)
    _git(casa.autor, "tag", "v3.12.0")
    _git(casa.autor, "push", "-q", "origin", "v3.12.0")
    nova = _versao(casa, "0.9.5.5")

    assert _baixar(casa, at.CANAL_PUBLICADO) == nova
    assert va.ler_a_baixa()["tag"] == "v0.9.5.5"
    _avancar_para(casa, nova)
    assert _baixar(casa, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.ATUAL


def test_o_clone_na_tag_ou_a_frente_da_tag_nao_volta_nem_baixa(
        casa: Casa) -> None:
    publicada = _versao(casa, "1.0.0")
    _avancar_para(casa, publicada)
    assert _baixar(casa, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.ATUAL

    ponta = casa.publicar(casa.chave, "src/dois.py")
    _avancar_para(casa, ponta)
    assert _baixar(casa, at.CANAL_PUBLICADO) is None
    assert casa.topo() == ponta
    assert va.ler_a_baixa()["veredito"] == va.ATUAL


def _avancar_para(casa: Casa, alvo: str) -> None:
    _git(casa.clone, "fetch", "-q", "origin", "dev")
    _avancar(casa, alvo)


def test_a_tag_sem_assinatura_nao_esconde_a_assinada_mais_velha(casa: Casa) -> None:
    velha = _versao(casa, "1.0.0")
    _versao(casa, "1.1.0", None, "src/dois.py")

    assert _baixar(casa, at.CANAL_PUBLICADO) == velha
    assert va.ler_a_baixa()["tag"] == "v1.0.0"


def test_so_com_tag_sem_assinatura_ou_de_chave_de_fora_o_clone_fica_como_esta(
        casa: Casa, base: Path) -> None:
    antes = casa.topo()
    _versao(casa, "1.0.0", None)
    _versao(casa, "1.1.0", _chave(base, "de-fora"), "src/dois.py")

    assert _baixar(casa, at.CANAL_PUBLICADO) is None
    assert casa.topo() == antes
    baixa = va.ler_a_baixa()
    assert baixa["veredito"] == va.SEM_A_ASSINATURA
    pendencia = va.pendencia_do_install()
    assert pendencia is not None and va.SEM_ASSINATURA in pendencia[1]


def test_a_tag_leve_nao_tem_assinatura_e_nao_vale(casa: Casa) -> None:
    _publicar_versao(casa, "1.0.0", "src/um.py")
    _git(casa.autor, "tag", "v1.0.0")
    _git(casa.autor, "push", "-q", "origin", "v1.0.0")

    assert _baixar(casa, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.SEM_A_ASSINATURA


def test_a_tag_assinada_que_volta_com_nome_de_outra_nao_vale(casa: Casa) -> None:
    publicada = _versao(casa, "1.0.0")
    _git(casa.autor, "push", "-q", "origin", "refs/tags/v1.0.0:refs/tags/v2.0.0")

    assert _baixar(casa, at.CANAL_PUBLICADO) == publicada
    assert va.ler_a_baixa()["tag"] == "v1.0.0"


def test_o_commit_da_faixa_sem_assinatura_segura_a_tag(casa: Casa) -> None:
    antes = casa.topo()
    casa.publicar(None, "src/solto.py")
    _etiquetar(casa, "v1.0.0", casa.chave)

    assert _baixar(casa, at.CANAL_PUBLICADO) is None
    assert casa.topo() == antes
    assert va.ler_a_baixa()["veredito"] == va.SEM_A_ASSINATURA


def test_sem_tag_publicada_o_clone_diz_que_nao_ha_versao(casa: Casa) -> None:
    casa.publicar(casa.chave, "src/um.py")

    assert _baixar(casa, at.CANAL_PUBLICADO) is None
    baixa = va.ler_a_baixa()
    assert baixa["veredito"] == va.SEM_PUBLICADA
    assert "versão publicada" in baixa["motivo"]


def test_a_tag_que_o_remoto_apagou_deixa_de_valer(casa: Casa) -> None:
    _versao(casa, "1.0.0")
    assert _baixar(casa, at.CANAL_PUBLICADO) is not None
    _git(casa.autor, "push", "-q", "origin", ":refs/tags/v1.0.0")

    assert _baixar(casa, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.SEM_PUBLICADA


def test_a_versao_segurada_nao_volta_ate_sair_outra(casa: Casa) -> None:
    _versao(casa, "1.0.0")

    assert _baixar(casa, at.CANAL_PUBLICADO, "1.0.0") is None
    assert va.ler_a_baixa()["segurada"] is True
    nova = _versao(casa, "1.1.0", caminho="src/dois.py")
    assert _baixar(casa, at.CANAL_PUBLICADO, "1.0.0") == nova


def test_o_padrao_e_as_versoes_publicadas_e_o_dev_se_escolhe(lar: Path) -> None:
    assert at.ler_a_escolha().canal == at.CANAL_PUBLICADO == at.CANAL_PADRAO
    assert va.o_canal() == at.CANAL_PUBLICADO

    at.mudar_a_escolha(canal=at.CANAL_DEV)
    assert va.o_canal() == at.CANAL_DEV
    at.mudar_a_escolha(canal="de-outro-mundo", sozinho=True)
    assert va.o_canal() == at.CANAL_DEV
    arquivo = at._config() / at.ARQUIVO_DA_ESCOLHA
    assert json.loads(arquivo.read_text(encoding="utf-8"))["canal"] == at.CANAL_DEV
    arquivo.write_text(json.dumps({"canal": "de-outro-mundo"}), encoding="utf-8")
    assert at.ler_a_escolha().canal == at.CANAL_PUBLICADO


def test_o_gesto_de_linha_de_comando_le_e_muda_o_canal(
        capsys: pytest.CaptureFixture[str]) -> None:
    assert at.main(["--canal"]) == 0
    assert capsys.readouterr().out.strip() == at.CANAL_PUBLICADO
    assert at.main(["--canal", "dev"]) == 0
    assert capsys.readouterr().out.strip() == at.CANAL_DEV
    assert at.main(["--canal", "outro"]) == 2
    assert at.ler_a_escolha().canal == at.CANAL_DEV


def test_a_janela_e_a_fila_baixam_pelo_canal_escolhido(
        casa: Casa, monkeypatch: pytest.MonkeyPatch) -> None:
    """Os dois chamadores do ``baixar`` passam o canal da escolha: o gesto de um só não basta."""
    visto: list[str] = []
    def _baixar_falso(_raiz: Path, **k: Any) -> None:
        visto.append(k["canal"])

    monkeypatch.setattr(va, "baixar", _baixar_falso)
    monkeypatch.setattr(va, "_a_suite_esta_rodando", lambda: False)
    monkeypatch.setattr("atexit.register", lambda _f: None)
    monkeypatch.setattr(pa, "RAIZ_DO_REPOSITORIO", casa.clone)
    monkeypatch.setattr(va, "por_que_nao", lambda *_a, **_k: "")

    for canal in (at.CANAL_PUBLICADO, at.CANAL_DEV):
        at.mudar_a_escolha(canal=canal)
        fio = va.baixar_ao_abrir(casa.clone)
        assert fio is not None
        fio.join(5)
        with pytest.raises(at.EtapaFalhouError):
            pa._baixar_o_hefesto(at.Passo(), {})
    assert visto == [at.CANAL_PUBLICADO, at.CANAL_PUBLICADO, at.CANAL_DEV, at.CANAL_DEV]


def _a_peca(casa: Casa, monkeypatch: pytest.MonkeyPatch) -> at.Peca:
    monkeypatch.setattr(pa, "RAIZ_DO_REPOSITORIO", casa.clone)
    return next(p for p in pa.registro() if p.id == "hefesto")


def _a_peca_volta(casa: Casa, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """O que a fila de verdade faz depois de baixar e aplicar: guarda a anterior da peça e,
    pedido o voltar, devolve o clone. Devolve o que o install e o serviço fizeram."""
    peca = _a_peca(casa, monkeypatch)
    feitos: list[str] = []
    def _instalar_falso(_raiz: Path) -> str:
        feitos.append("install")
        return ""

    def _reiniciar_falso() -> bool:
        feitos.append("serviço")
        return True

    monkeypatch.setattr(va, "_rodar_o_install", _instalar_falso)
    monkeypatch.setattr(va, "_install_em_curso", lambda: False)
    monkeypatch.setattr(va, "_jogo_aberto", lambda: False)
    monkeypatch.setattr(at, "_reiniciar_o_servico", _reiniciar_falso)
    assert at.voltar("hefesto", lista=[peca], jogo_aberto=lambda: False) == ""
    return feitos


def test_o_hefesto_volta_a_versao_de_antes_e_a_que_saiu_fica_segurada(
        casa: Casa, monkeypatch: pytest.MonkeyPatch) -> None:
    primeira = _versao(casa, "1.0.0", caminho="src/um.py")
    _avancar_para(casa, primeira)
    segunda = _versao(casa, "1.1.0", caminho="install.sh")
    assert _baixar(casa, at.CANAL_PUBLICADO) == segunda
    _avancar_para(casa, segunda)
    peca = _a_peca(casa, monkeypatch)
    anterior = at.anteriores_a_mostrar([peca])["hefesto"]
    assert (anterior["anterior"], anterior["agora"]) == ("1.0.0", "1.1.0")

    feitos = _a_peca_volta(casa, monkeypatch)

    assert casa.topo() == primeira
    assert feitos == ["install"]
    assert at.ler_a_escolha().seguradas["hefesto"] == "1.1.0"
    assert "hefesto" not in at.anteriores_a_mostrar([peca])
    assert va.baixar(casa.clone, jogo_aberto=lambda: False, canal=at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["segurada"] is True
    terceira = _versao(casa, "1.2.0", caminho="src/tres.py")
    assert _baixar(casa, at.CANAL_PUBLICADO, "1.1.0") == terceira


def test_o_voltar_so_pede_o_servico_quando_a_faixa_so_mexe_no_servico(
        casa: Casa, monkeypatch: pytest.MonkeyPatch) -> None:
    primeira = _versao(casa, "1.0.0", caminho="src/um.py")
    _avancar_para(casa, primeira)
    segunda = _versao(casa, "1.1.0", caminho="src/dois.py", bump=False)
    _avancar_para(casa, segunda)

    assert _a_peca_volta(casa, monkeypatch) == ["serviço"]
    assert casa.topo() == primeira


def test_o_voltar_guarda_a_configuracao_quando_a_faixa_mexe_em_perfis(
        casa: Casa, lar: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    perfil = at._config() / "profiles" / "meu.json"
    perfil.parent.mkdir(parents=True)
    perfil.write_text('{"nome": "meu"}\n', encoding="utf-8")
    primeira = _versao(casa, "1.0.0")
    _avancar_para(casa, primeira)
    segunda = _versao(casa, "1.1.0", caminho="src/hefesto_dualsense4unix/profiles/novo.json")
    _avancar_para(casa, segunda)
    copias = va._estado_da_baixa().parent / va.PASTA_DAS_COPIAS
    guardadas = len(list(copias.iterdir())) if copias.is_dir() else 0

    _a_peca_volta(casa, monkeypatch)

    assert len(list(copias.iterdir())) == guardadas + 1
    assert casa.topo() == primeira


def test_o_voltar_recusa_arvore_com_mudanca_e_nao_mexe_em_nada(
        casa: Casa, monkeypatch: pytest.MonkeyPatch) -> None:
    primeira = _versao(casa, "1.0.0")
    _avancar_para(casa, primeira)
    segunda = _versao(casa, "1.1.0", caminho="src/dois.py")
    _avancar_para(casa, segunda)
    (casa.clone / "src" / "um.py").write_text("trabalho de quem usa\n", encoding="utf-8")
    peca = _a_peca(casa, monkeypatch)
    monkeypatch.setattr(va, "_install_em_curso", lambda: False)

    porque = at.voltar("hefesto", lista=[peca], jogo_aberto=lambda: False)

    assert "mudança" in porque
    assert casa.topo() == segunda
    assert (casa.clone / "src" / "um.py").read_text(encoding="utf-8") == "trabalho de quem usa\n"
    assert "hefesto" in at.anteriores_a_mostrar([peca])


def test_o_voltar_recusa_com_jogo_aberto(casa: Casa, monkeypatch: pytest.MonkeyPatch) -> None:
    _avancar_para(casa, _versao(casa, "1.0.0"))
    segunda = _versao(casa, "1.1.0", caminho="src/dois.py")
    _avancar_para(casa, segunda)
    peca = _a_peca(casa, monkeypatch)

    assert at.voltar("hefesto", lista=[peca], jogo_aberto=lambda: True) == "há um jogo aberto"
    assert casa.topo() == segunda


def test_no_canal_do_dev_o_voltar_nao_se_oferece(
        casa: Casa, monkeypatch: pytest.MonkeyPatch) -> None:
    _avancar_para(casa, _versao(casa, "1.0.0"))
    _avancar_para(casa, _versao(casa, "1.1.0", caminho="src/dois.py"))
    peca = _a_peca(casa, monkeypatch)
    assert "hefesto" in at.anteriores_a_mostrar([peca])

    at.mudar_a_escolha(canal=at.CANAL_DEV)

    assert "hefesto" not in at.anteriores_a_mostrar([peca])
    assert at.voltar("hefesto", lista=[peca], jogo_aberto=lambda: False) == "sem versão anterior"


def test_a_anterior_so_vale_enquanto_o_clone_esta_no_commit_que_o_avanco_trouxe(
        casa: Casa, monkeypatch: pytest.MonkeyPatch) -> None:
    _avancar_para(casa, _versao(casa, "1.0.0"))
    segunda = _versao(casa, "1.1.0", caminho="src/dois.py")
    _avancar_para(casa, segunda)
    peca = _a_peca(casa, monkeypatch)
    assert "hefesto" in at.anteriores_a_mostrar([peca])

    ponta = casa.publicar(casa.chave, "src/tres.py")
    _git(casa.clone, "fetch", "-q", "origin", "dev")
    _git(casa.clone, "merge", "-q", "--ff-only", ponta)

    assert "hefesto" not in at.anteriores_a_mostrar([peca])
    with pytest.raises(ValueError, match="sem versão anterior"):
        va.voltar_a(casa.clone, jogo_aberto=lambda: False)
    assert casa.topo() == ponta
