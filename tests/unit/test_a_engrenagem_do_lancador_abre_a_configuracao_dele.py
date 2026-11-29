"""A engrenagem do lançador abre a configuração dele.

Sprint A-ENGRENAGEM-DO-LANCADOR-ABRE-A-CONFIGURACAO-DELE-01.

O bloco ``lancador`` do manifesto ganha o comando de configuração, que a engrenagem abre. A
extensão de lançador que não tem opções e declara a configuração ganha a engrenagem com a dica
«Abrir a configuração do <nome>»; a que não tem nenhuma das duas, sem opções nem configuração,
não ganha engrenagem. O comando entra no «sim» como «Abrir fora da caixa». Genérico: nenhuma
prova cita extensão de verdade, e nenhum programa abre (o ``Popen`` é um dublê).

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- a engrenagem desenhada sempre (``if False`` no ``_engrenagem_da_extensao``) reprova
  ``test_a_extensao_sem_opcoes_e_sem_configuracao_nao_tem_engrenagem``;
- o ``_o_que_a_engrenagem_abre`` que devolve sempre ``(True, False)`` reprova
  ``test_o_quadro_do_produto_so_traz_a_engrenagem_de_quem_tem_o_que_abrir``;
- o comando de configuração tirado do ``alcances_do_sim`` reprova
  ``test_o_comando_de_configuracao_entra_no_sim_como_abrir_fora_da_caixa``;
- o ``_conferir_a_configuracao`` arrancado do ``censo_dos_lancadores`` reprova
  ``test_o_censo_recusa_a_configuracao_que_nao_e_um_comando``;
- o ``permissoes_novas`` arrancado do ``_o_que_impede_a_configuracao`` (o comando de configuração
  é um dos pedidos do «sim», e o alcance aceito se confere por ele) reprova
  ``test_a_extensao_sem_o_sim_nao_abre_a_configuracao``,
  ``test_o_comando_que_mudou_depois_do_sim_nao_abre``,
  ``test_o_alcance_que_falta_no_registro_nao_abre`` e a permissão nova de
  ``test_o_sim_que_nao_esta_em_dia_nao_abre_e_fica_sem_a_engrenagem`` (o comando rodava fora da
  caixa sem o «sim»);
- o ``aviso_por_ver`` arrancado reprova o aviso de
  ``test_o_sim_que_nao_esta_em_dia_nao_abre_e_fica_sem_a_engrenagem``; o ``espera_o_sim``
  arrancado reprova ``test_a_extensao_esperando_o_sim_fica_sem_a_engrenagem``;
- a conferência da entrada ligada arrancada reprova
  ``test_a_extensao_desligada_nao_abre_e_fica_sem_a_engrenagem``;
- o ``_conferir_a_configuracao`` arrancado do clique reprova
  ``test_o_caminho_plantado_depois_do_sim_nao_abre`` (o ``..`` e o absoluto);
- o ``resolver_a_configuracao`` que volta a achar o nome nu na pasta da extensão reprova
  ``test_o_nome_nu_nunca_e_o_arquivo_da_extensao``; o que segue o link para fora reprova
  ``test_o_arquivo_da_extensao_vem_so_pelo_caminho_explicito``;
- o ``_conferir_a_configuracao`` sem a regra do ``./caminho`` reprova o ``bin/conf`` de
  ``test_o_censo_recusa_a_configuracao_que_nao_e_um_comando``; sem o ``isprintable``, a quebra de
  linha no argumento;
- o ``env=dict(os.environ)`` de volta reprova
  ``test_o_programa_de_configuracao_roda_com_o_ambiente_minimo``;
- o desenho que esquece o ``_o_que_impede_a_configuracao`` reprova
  ``test_a_extensao_desligada_nao_abre_e_fica_sem_a_engrenagem``;
- o ``parar_tudo`` tirado do ``tem_o_que_ajustar`` reprova
  ``test_o_parar_tudo_sozinho_conta_como_o_que_ajustar`` e
  ``test_a_extensao_com_parar_tudo_e_sem_opcoes_segue_com_a_janela`` (a extensão sem opções e com
  o «Parar tudo» perdia a engrenagem, e o «Parar tudo», que só a janela tem, ficava sem caminho).
"""
from __future__ import annotations

import json
import pathlib
import subprocess
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.integrations.censo_dos_lancadores import lancador_da_modificacao
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods.manifesto import (
    PREFIXO_DO_COMANDO,
    alcances_do_sim,
    configuracao_do_lancador,
    ler_manifesto,
    tem_o_que_ajustar,
)
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    _a07,
    _instalar,
    ctx,
    lar,
)
from tests.unit.test_a_coluna_agora_e_o_parar_tudo_vem_do_servico import _Ponte

COMANDO = ["retroarch", "--menu"]
JANELA = "#modificacao"  # (noqa-acento)


def _fonte(base: pathlib.Path, mod_id: str, *, configuracao: Any = COMANDO,
           opcoes: list[dict[str, Any]] | None = None) -> pathlib.Path:
    pasta = base / "fonte" / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    bloco: dict[str, Any] = {"rotulo": mod_id.capitalize(), "comandos": [mod_id]}
    if configuracao is not None:
        bloco["configuracao"] = configuracao  # (noqa-acento)
    manifesto = {"id": mod_id, "nome": mod_id.capitalize(), "versao": "0.1",  # (noqa-acento)
                 "api": ">=1,<3", "licenca": "MIT", "tipos": ["lancador"],
                 "permissoes": ["lancador"],  # (noqa-acento)
                 "descricao": "Os jogos dele na fila.",  # (noqa-acento)
                 "lancador": bloco, "opcoes": opcoes or []}  # (noqa-acento)
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return pasta


def _ext(**campos: Any) -> exp.Extensao:
    return exp.Extensao("retroarch", "RetroArch", "Os jogos dele.", JANELA, **campos)


def test_o_lancador_com_configuracao_abre_a_do_programa_com_a_dica_do_desenho() -> None:
    html = exp.extensao_html(_ext(abre_a_configuracao=True))
    assert 'data-gesto="abrir-a-configuracao-do-lancador"' in html
    assert 'data-dica="Abrir a configuração do RetroArch"' in html
    assert f'href="{JANELA}"' not in html, "a engrenagem não abre a janela das opções"


def test_a_extensao_com_opcoes_segue_com_a_janela_das_opcoes() -> None:
    html = exp.extensao_html(_ext())
    assert 'data-gesto="configurar-modificacao"' in html
    assert 'data-dica="Configurações: RetroArch"' in html


def test_a_extensao_sem_opcoes_e_sem_configuracao_nao_tem_engrenagem() -> None:
    """D-2911-A-ENGRENAGEM-SO-EXISTE-ONDE-HA-O-QUE-ABRIR."""
    html = exp.extensao_html(_ext(ajustavel=False))
    assert "ext-conf" not in html and "configurar-modificacao" not in html
    assert "abrir-a-configuracao-do-lancador" not in html


def test_o_desenho_da_07_traz_as_tres_formas_da_engrenagem() -> None:
    html = exp.extensoes_html()
    assert "Abrir a configuração do KytyPS5" in html
    assert "Configurações: Minha extensão" in html
    contador = html[html.index('data-modificacao="contador"'):]
    assert "ext-conf" not in contador[:contador.index("ext-mais")]


def test_o_comando_de_configuracao_entra_no_sim_como_abrir_fora_da_caixa(tmp_path) -> None:
    manifesto = ler_manifesto(_fonte(tmp_path, "retroarch"), exigir_api=False)
    assert configuracao_do_lancador(manifesto) == tuple(COMANDO)
    assert PREFIXO_DO_COMANDO + "retroarch --menu" in alcances_do_sim(manifesto)


def test_o_manifesto_sem_configuracao_nao_pede_comando_a_mais(tmp_path) -> None:
    manifesto = ler_manifesto(_fonte(tmp_path, "lutris", configuracao=None), exigir_api=False)
    assert configuracao_do_lancador(manifesto) == ()
    assert len(alcances_do_sim(manifesto)) == 1, "só o comando que lista os jogos"


@pytest.mark.parametrize("ruim", ["retroarch", [], [""], ["/usr/bin/retroarch"], ["../fora"],
                                  [1], ["a"] * 9, ["bin/conf"], ["./bin/../../fora"],
                                  ["retroarch", "--menu\nrm"]])
def test_o_censo_recusa_a_configuracao_que_nao_e_um_comando(ruim, tmp_path) -> None:
    pasta = _fonte(tmp_path, "retroarch", configuracao=ruim)
    bloco = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))["lancador"]
    with pytest.raises(ValueError, match="configuracao"):  # (noqa-acento)
        lancador_da_modificacao("retroarch", bloco, pasta)


def test_o_censo_aceita_a_configuracao_em_forma_de_comando(tmp_path) -> None:
    pasta = _fonte(tmp_path, "retroarch")
    bloco = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))["lancador"]
    assert lancador_da_modificacao("retroarch", bloco, pasta).chave == "retroarch"


def test_tem_o_que_ajustar_conta_opcoes_e_nao_conta_o_lancador_sozinho(tmp_path) -> None:
    sem = ler_manifesto(_fonte(tmp_path, "lutris"), exigir_api=False)
    com = ler_manifesto(_fonte(tmp_path, "heroic", opcoes=[
        {"id": "avisar", "rotulo": "Avisar", "tipo": "ligado"}]), exigir_api=False)
    assert not tem_o_que_ajustar(sem) and tem_o_que_ajustar(com)


def _fonte_com_parar_tudo(base: pathlib.Path, mod_id: str, **campos: Any) -> pathlib.Path:
    pasta = _fonte(base, mod_id, **campos)
    arquivo = pasta / "hefesto-mod.json"
    manifesto = json.loads(arquivo.read_text(encoding="utf-8"))
    manifesto["parar_tudo"] = True
    arquivo.write_text(json.dumps(manifesto), encoding="utf-8")
    return pasta


def test_o_parar_tudo_sozinho_conta_como_o_que_ajustar(tmp_path) -> None:
    manifesto = ler_manifesto(_fonte_com_parar_tudo(tmp_path, "lutris", configuracao=None),
                              exigir_api=False)
    assert tem_o_que_ajustar(manifesto), "o «Parar tudo» mora na janela das opções"


def _quadro(a07: Any, ctx: Any) -> str:  # noqa: F811
    blocos = a07._resposta(a07.VIGIA.agora(), ctx.state)["blocos"]
    return "".join(str(v) for v in blocos.values())


def test_o_quadro_do_produto_so_traz_a_engrenagem_de_quem_tem_o_que_abrir(
        lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch"))
    _instalar(a07, ctx, _fonte(tmp_path, "lutris", configuracao=None))
    _instalar(a07, ctx, _fonte(tmp_path, "heroic", configuracao=None, opcoes=[
        {"id": "avisar", "rotulo": "Avisar", "tipo": "ligado"}]))
    _ligar(lar, "retroarch")
    a07.REGISTRO.esquecer()
    quadro = _quadro(a07, ctx)

    def linha(mod: str) -> str:
        i = quadro.index(f'data-modificacao="{mod}"')
        return quadro[i:quadro.index("ext-mais", i)]

    assert "abrir-a-configuracao-do-lancador" in linha("retroarch")
    assert "ext-conf" not in linha("lutris")
    assert 'data-gesto="configurar-modificacao"' in linha("heroic")


def test_a_extensao_com_parar_tudo_e_sem_opcoes_segue_com_a_janela(
        lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte_com_parar_tudo(tmp_path, "lutris", configuracao=None))
    _instalar(a07, ctx, _fonte_com_parar_tudo(tmp_path, "retroarch"))
    quadro = _quadro(a07, ctx)

    def linha(mod: str) -> str:
        i = quadro.index(f'data-modificacao="{mod}"')
        return quadro[i:quadro.index("ext-mais", i)]

    for mod in ("lutris", "retroarch"):
        assert 'data-gesto="configurar-modificacao"' in linha(mod), (
            f"{mod}: sem a engrenagem da janela, o «Parar tudo» fica sem caminho")


def _ligar(lar, mod_id: str) -> None:  # noqa: F811
    from hefesto_dualsense4unix.mods.instalador import ligar, manifesto_instalado
    from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim

    manifesto = manifesto_instalado(mod_id, lugares=lar)
    ligar(mod_id, permissoes_vistas=pedidos_do_sim(manifesto), aviso_visto=manifesto.aviso or "",
          lugares=lar)


class _Popen:
    chamadas: ClassVar[list[dict[str, Any]]] = []

    def __init__(self, argv: list[str], **kw: Any) -> None:
        self.chamadas.append({"argv": argv, **kw})


def test_o_clique_na_engrenagem_abre_o_comando_da_extensao_solto_da_interface(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    saida = a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _Ponte())
    assert saida["recado"] == "Abri a configuração de Retroarch."
    (chamada,) = _Popen.chamadas
    assert chamada["argv"] == ["/usr/bin/retroarch", "--menu"]
    assert chamada["start_new_session"] is True
    assert chamada["cwd"] == a07._lugares().codigo / "retroarch"


def test_o_clique_numa_extensao_sem_configuracao_recusa_e_nada_abre(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "lutris", configuracao=None))
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    with pytest.raises(RuntimeError, match="não declara uma configuração"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "lutris"}, _Ponte())
    assert _Popen.chamadas == []


def test_o_programa_que_nao_existe_recusa_dizendo_qual(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch", configuracao=["nao-existe-aqui"]))
    _ligar(lar, "retroarch")
    monkeypatch.setattr("shutil.which", lambda nome, **kw: None)
    with pytest.raises(RuntimeError, match="nao-existe-aqui"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _Ponte())


def test_a_extensao_sem_o_sim_nao_abre_a_configuracao(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch"))
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    with pytest.raises(RuntimeError, match="espera o «Aceitar e ligar» antes de abrir"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _Ponte())
    assert _Popen.chamadas == [], "o comando rodou fora da caixa sem o «sim»"


def test_o_comando_que_mudou_depois_do_sim_nao_abre(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    instalado = lar.codigo / "retroarch" / "hefesto-mod.json"
    manifesto = json.loads(instalado.read_text(encoding="utf-8"))
    manifesto["lancador"]["configuracao"] = ["outro", "--tudo"]  # (noqa-acento)
    instalado.write_text(json.dumps(manifesto), encoding="utf-8")
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    with pytest.raises(RuntimeError, match="espera o «Aceitar e ligar» antes de abrir"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _Ponte())
    assert _Popen.chamadas == []


def test_o_gesto_entra_na_lista_dos_que_gravam_e_dos_sem_eco() -> None:
    a07 = _a07()
    assert exp.GESTO_DA_CONFIGURACAO_DO_LANCADOR in a07.SEM_ECO
    from hefesto_dualsense4unix.interface import pacotes

    assert ("07-lancadores.html", exp.GESTO_DA_CONFIGURACAO_DO_LANCADOR) in pacotes.perigosos()


def _linha_do_quadro(a07: Any, ctx: Any, mod: str) -> str:  # noqa: F811
    a07.REGISTRO.esquecer()
    quadro = _quadro(a07, ctx)
    i = quadro.index(f'data-modificacao="{mod}"')
    return quadro[i:quadro.index("ext-mais", i)]


def _clique_que_recusa(a07: Any, ctx: Any, monkeypatch: Any, frase: str) -> None:  # noqa: F811
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    with pytest.raises(RuntimeError, match=frase):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _Ponte())
    assert _Popen.chamadas == [], "o comando rodou fora da caixa"


def _mudar_o_instalado(lar: Any, **campos: Any) -> None:  # noqa: F811
    instalado = lar.codigo / "retroarch" / "hefesto-mod.json"
    manifesto = json.loads(instalado.read_text(encoding="utf-8"))
    for chave, valor in campos.items():
        if chave == "configuracao":  # (noqa-acento)
            manifesto["lancador"][chave] = valor
        else:
            manifesto[chave] = valor
    instalado.write_text(json.dumps(manifesto), encoding="utf-8")


def _mudar_a_entrada(lar: Any, **campos: Any) -> None:  # noqa: F811
    from hefesto_dualsense4unix.mods.instalador import mudar_o_registro

    def _muda(registro: dict[str, Any]) -> None:
        for chave, valor in campos.items():
            setattr(registro["retroarch"], chave, valor)

    mudar_o_registro(lar, _muda)


def test_a_extensao_desligada_nao_abre_e_fica_sem_a_engrenagem(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    from hefesto_dualsense4unix.mods.instalador import desligar

    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    assert "abrir-a-configuracao-do-lancador" in _linha_do_quadro(a07, ctx, "retroarch")
    desligar("retroarch", lugares=lar)
    _clique_que_recusa(a07, ctx, monkeypatch, "Retroarch está desligada")
    assert "ext-conf" not in _linha_do_quadro(a07, ctx, "retroarch")


def test_a_extensao_esperando_o_sim_fica_sem_a_engrenagem(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch"))
    assert "ext-conf" not in _linha_do_quadro(a07, ctx, "retroarch")
    _ligar(lar, "retroarch")
    _mudar_a_entrada(lar, espera_o_sim=True)
    _clique_que_recusa(a07, ctx, monkeypatch, "espera o «Aceitar e ligar» antes de abrir")
    assert "ext-conf" not in _linha_do_quadro(a07, ctx, "retroarch")


@pytest.mark.parametrize("mudanca", [
    {"permissoes": ["lancador", "rede:local"]},  # (noqa-acento)
    {"aviso": "Esta versão apaga a configuração do programa."},  # (noqa-acento)
])
def test_o_sim_que_nao_esta_em_dia_nao_abre_e_fica_sem_a_engrenagem(
        mudanca, lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    _mudar_o_instalado(lar, **mudanca)
    _clique_que_recusa(a07, ctx, monkeypatch, "espera o «Aceitar e ligar» antes de abrir")
    assert "ext-conf" not in _linha_do_quadro(a07, ctx, "retroarch")


def test_o_alcance_que_falta_no_registro_nao_abre(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    _mudar_a_entrada(lar, alcances_aceitos=[PREFIXO_DO_COMANDO + "retroarch"])
    _clique_que_recusa(a07, ctx, monkeypatch, "espera o «Aceitar e ligar» antes de abrir")


@pytest.mark.parametrize("plantado", [["../fora", "--x"], ["/usr/bin/fora"]])
def test_o_caminho_plantado_depois_do_sim_nao_abre(
        plantado, lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    _mudar_o_instalado(lar, configuracao=plantado)
    _mudar_a_entrada(lar, alcances_aceitos=[
        PREFIXO_DO_COMANDO + "retroarch", PREFIXO_DO_COMANDO + " ".join(plantado)])
    _clique_que_recusa(a07, ctx, monkeypatch, "aponta para fora da extensão")


def test_o_nome_nu_nunca_e_o_arquivo_da_extensao(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    fonte = _fonte(tmp_path, "retroarch")
    (fonte / "retroarch").write_text("#!/bin/sh\n", encoding="utf-8")
    (fonte / "retroarch").chmod(0o755)
    _instalar(a07, ctx, fonte)
    _ligar(lar, "retroarch")
    assert (lar.codigo / "retroarch" / "retroarch").is_file()
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: None)
    with pytest.raises(RuntimeError, match="Não achei o programa de configuração"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _Ponte())
    assert _Popen.chamadas == [], "o nome nu rodou o arquivo da extensão"
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _Ponte())
    assert _Popen.chamadas[-1]["argv"] == ["/usr/bin/retroarch", "--menu"]


def test_o_arquivo_da_extensao_vem_so_pelo_caminho_explicito(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    from hefesto_dualsense4unix.mods.manifesto import o_que_a_permissao_deixa

    a07 = _a07()
    fonte = _fonte(tmp_path, "retroarch", configuracao=["./bin/conf", "--menu"])
    (fonte / "bin").mkdir()
    (fonte / "bin" / "conf").write_text("#!/bin/sh\n", encoding="utf-8")
    (fonte / "bin" / "fora").symlink_to("/bin/sh")
    _instalar(a07, ctx, fonte)
    manifesto = ler_manifesto(lar.codigo / "retroarch", exigir_api=False)
    frase = o_que_a_permissao_deixa(PREFIXO_DO_COMANDO + "./bin/conf --menu")
    assert "./bin/conf --menu" in frase
    assert PREFIXO_DO_COMANDO + "./bin/conf --menu" in alcances_do_sim(manifesto)
    _ligar(lar, "retroarch")
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _Ponte())
    assert _Popen.chamadas[-1]["argv"] == [str(lar.codigo / "retroarch" / "bin" / "conf"),
                                          "--menu"]
    _mudar_o_instalado(lar, configuracao=["./bin/fora"])
    _mudar_a_entrada(lar, alcances_aceitos=[
        PREFIXO_DO_COMANDO + "retroarch", PREFIXO_DO_COMANDO + "./bin/fora"])
    _Popen.chamadas = []
    with pytest.raises(RuntimeError, match="Não achei o programa de configuração"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _Ponte())
    assert _Popen.chamadas == [], "o link para fora da extensão rodou"


def test_o_programa_de_configuracao_roda_com_o_ambiente_minimo(
        lar, ctx, tmp_path, monkeypatch) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    monkeypatch.setenv("LD_PRELOAD", "/tmp/injeta.so")
    monkeypatch.setenv("PYTHONPATH", "/em/outra/arvore")
    monkeypatch.setenv("DISPLAY", ":9")
    monkeypatch.setenv("PATH", "relativo::/usr/bin")
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _Ponte())
    ambiente = _Popen.chamadas[-1]["env"]
    assert "LD_PRELOAD" not in ambiente and "PYTHONPATH" not in ambiente
    assert ambiente["DISPLAY"] == ":9" and ambiente["PATH"] == "/usr/bin"
