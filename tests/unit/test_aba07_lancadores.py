from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import sys
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.integrations.censo_dos_lancadores import lancador_da_modificacao
from hefesto_dualsense4unix.integrations import impedimentos_da_steam as imp
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.desenho_da_experimental import janela_pintada
from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07
from hefesto_dualsense4unix.mods.manifesto import (
    PREFIXO_DO_COMANDO,
    alcances_do_sim,
    configuracao_do_lancador,
    ler_manifesto,
    tem_o_que_ajustar,
)
from tests.conftest import exigir_gi_real

RAIZ = pathlib.Path(__file__).resolve().parents[2]
MOCKUP = RAIZ / "src/hefesto_dualsense4unix/interface/paginas" / "07-lancadores.html"
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
CHROME = pathlib.Path("/usr/bin/google-chrome")
LARGURAS = ((1212, 809), (1918, 840), (1212, 740))


def _hv() -> Any:
    exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK e o WebKit")
    from hefesto_dualsense4unix.interface import hefesto_vivo

    return hefesto_vivo


def test_o_gerador_confere_o_proprio_desenho() -> None:
    r = subprocess.run([sys.executable, str(INTERFACE / "aba07.py"), "--conferir", str(MOCKUP)],
                       capture_output=True, text=True, cwd=str(INTERFACE), check=False)
    assert r.returncode == 0


@pytest.fixture(scope="module")
def navegador():
    if not CHROME.exists():
        pytest.skip("sem o Chrome do sistema")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        yield nav
        nav.close()


@pytest.mark.parametrize(("larg", "alt"), LARGURAS)
def test_a_aba_e_as_janelas_cabem_sem_rolagem_vertical(navegador, larg, alt) -> None:
    pg = navegador.new_page(viewport={"width": larg, "height": alt})
    try:
        pg.goto(MOCKUP.as_uri())
        m = pg.evaluate("""() => { const d = document.documentElement;
          return {alto: d.scrollHeight, cabe: d.clientHeight,
                  largo: d.scrollWidth > d.clientWidth + 1}; }""")
        assert m["alto"] <= m["cabe"] + 1 and not m["largo"]
        for ancora in ("modificacao", "lanc-conf", "impedimentos"):
            pg.goto(f"{MOCKUP.as_uri()}#{ancora}")
            dentro = pg.evaluate("""(a) => { const r = document.getElementById(a);
              const cx = r.querySelector('.tn-cx').getBoundingClientRect();
              const roladores = [r, ...r.querySelectorAll('*')].filter(e =>
                e.scrollHeight > e.clientHeight + 1 && e.clientHeight > 0 &&
                ['auto', 'scroll'].includes(getComputedStyle(e).overflowY)).length;
              return {topo: cx.top, fundo: cx.bottom, alto: innerHeight, roladores}; }""", ancora)
            assert dentro["topo"] >= 0 and dentro["fundo"] <= dentro["alto"] + 1
            assert dentro["roladores"] == 0
    finally:
        pg.close()


@pytest.mark.parametrize(("larg", "alt"), LARGURAS)
def test_a_janela_da_extensao_com_tres_grupos_vai_em_duas_colunas(navegador, larg, alt) -> None:
    sys.path.insert(0, str(INTERFACE))
    sem_agora = exp.modificacao_miolo_html("Minha extensão", exp.OPCOES_DO_DESENHO, mod="exemplo")
    pg = navegador.new_page(viewport={"width": larg, "height": alt})
    try:
        pg.goto(f"{MOCKUP.as_uri()}#modificacao")
        pg.evaluate("h => { document.getElementById('mod-janela').innerHTML = h; }", sem_agora)
        m = pg.evaluate("""() => { const j = document.getElementById('mod-janela');
          const g = j.querySelector('.ky-grade');
          const c = j.querySelector('.tn-corpo').getBoundingClientRect();
          return {cartoes: g.querySelectorAll(':scope > .ac-card').length,
                  colunas: getComputedStyle(g).gridTemplateColumns.split(' ').length,
                  fundo: Math.max(...[...g.children].map(e => e.getBoundingClientRect().bottom)),
                  corpo: c.bottom}; }""")
        assert m["cartoes"] >= 3
        assert m["colunas"] == 2 and m["fundo"] <= m["corpo"] + 1
    finally:
        pg.close()



def _a07():
    return a07


def _ponte_do_servico() -> Any:
    from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import _Ponte

    return _Ponte()


@pytest.fixture
def lar(tmp_path, monkeypatch):
    from hefesto_dualsense4unix.mods.instalador import Lugares

    lg = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",
                 registro=tmp_path / "config" / "mods.json",
                 estado=tmp_path / "run" / "mods-estado.json")
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    monkeypatch.setattr(a07.VIGIA, "_disparar", lambda: None)
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    a07._ESCOLHA.limpar()
    yield lg
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    a07._ESCOLHA.limpar()


@pytest.fixture
def ctx():
    return pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})


def _fonte(tmp_path: pathlib.Path, mod_id: str = "toque", *, nome: str = "Toque",
           permissoes: tuple[str, ...] = (), opcoes: list | None = None,
           extra: dict | None = None) -> pathlib.Path:
    pasta = tmp_path / "fonte" / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    manifesto = {"id": mod_id, "nome": nome, "versao": "0.1",
                 "api": ">=1,<3",
                 "licenca": "MIT", "tipos": ["tema"], "tema": {},
                 "permissoes": list(permissoes),
                 "descricao": "Muda um detalhe.",
                 "opcoes": opcoes or [], **(extra or {})}
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return pasta


class _Ponte:
    def __init__(self, escolha: str | None = None) -> None:
        self.escolha = escolha

    def escolher_arquivo(self, titulo: str, padrao: str = "", sugestao: str = "") -> str | None:
        return self.escolha


def _instalar(ctx, pasta: pathlib.Path) -> dict:
    return a07.instalar_modificacao(ctx, {"forma": {"mod-endereco": str(pasta)}}, _Ponte())


def _entrada(lar, mod_id: str):
    from hefesto_dualsense4unix.mods.instalador import ler_registro

    return ler_registro(lar.registro).get(mod_id)


def test_instalar_pelo_endereco_nao_liga_e_pinta_a_linha(lar, ctx, tmp_path) -> None:
    carga = _instalar(ctx, _fonte(tmp_path))
    assert "Toque instalada" in carga["recado"]
    entrada = _entrada(lar, "toque")
    assert entrada is not None and entrada.ligada is False
    assert 'data-modificacao="toque"' in carga["blocos"][".ext-lista"]
    assert carga["mesa"]["mod-conta"] == "1 instalada"


def test_instalar_sem_endereco_recusa_dizendo(lar, ctx) -> None:
    with pytest.raises(RuntimeError, match="Digite o endereço"):
        a07.instalar_modificacao(ctx, {"forma": {"mod-endereco": "   "}}, _Ponte())
    assert _entrada(lar, "toque") is None


def test_escolher_a_pasta_instala_o_manifesto_apontado(lar, ctx, tmp_path) -> None:
    pasta = _fonte(tmp_path)
    carga = a07.escolher_arquivo_da_modificacao(
        ctx, {}, _Ponte(str(pasta / "hefesto-mod.json")))
    assert "Toque instalada" in carga["recado"] and _entrada(lar, "toque") is not None
    assert a07.escolher_arquivo_da_modificacao(ctx, {}, _Ponte(None)) is None
    with pytest.raises(RuntimeError, match=r"hefesto-mod\.json"):
        a07.escolher_arquivo_da_modificacao(ctx, {}, _Ponte(str(pasta / "LEIA.txt")))


def test_a_recusa_da_infra_chega_como_frase(lar, ctx, tmp_path) -> None:
    from hefesto_dualsense4unix.mods.instalador import FRASE_SEM_EXTENSAO

    with pytest.raises(RuntimeError, match=re.escape(FRASE_SEM_EXTENSAO)):
        _instalar(ctx, tmp_path / "nao-existe")


def test_o_nome_de_terceiros_vai_escapado_para_a_linha(lar, ctx, tmp_path) -> None:
    carga = _instalar(ctx, _fonte(tmp_path, nome="<b>Ops</b>"))
    html = carga["blocos"][".ext-lista"]
    assert "<b>Ops</b>" not in html and "&lt;b&gt;Ops" in html


def test_ligar_com_permissao_nova_mostra_antes_e_liga_no_segundo(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path, permissoes=("rede:local",)))
    primeiro = a07.ver_o_sim_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert primeiro.get("armou") is True and "recado" not in primeiro
    assert "Usar a rede desta casa" in primeiro["blocos"]["#sim-janela"]
    assert _entrada(lar, "toque").ligada is False
    segundo = a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert "ligada" in segundo["recado"] and _entrada(lar, "toque").ligada is True
    assert "data-menu=" not in segundo["blocos"][".ext-lista"]
    terceiro = a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert "desligada" in terceiro["recado"] and _entrada(lar, "toque").ligada is False


def test_o_sim_da_chave_mostra_o_vid_pid_e_grava_o_aparelho_aceito(lar, ctx, tmp_path) -> None:
    aparelho = {"classe": "hidraw", "vid": "1a86", "pid": "e429", "nome": "Adaptador"}
    _instalar(ctx, _fonte(tmp_path, permissoes=("aparelhos",),
                               extra={"aparelhos": [aparelho]}))
    primeiro = a07.ver_o_sim_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert primeiro.get("armou") is True
    assert "Abrir «Adaptador» (hidraw 1a86:e429" in primeiro["blocos"]["#sim-janela"]
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert _entrada(lar, "toque").aparelhos_aceitos == ["hidraw:1a86:e429"]


def test_o_sys_se_le_no_clique_e_a_pintura_so_repete(lar, ctx, tmp_path, monkeypatch) -> None:
    from hefesto_dualsense4unix.mods import supervisor

    lidos: list[str] = []

    def nome(classe: str, vid: str, pid: str, *_a: object, **_k: object) -> str:
        lidos.append(f"{vid}:{pid}")
        return "Adaptador de mentira"

    monkeypatch.setattr(supervisor, "nome_no_sys", nome)
    aparelho = {"classe": "hidraw", "vid": "1a86", "pid": "e429", "nome": "Adaptador"}
    _instalar(ctx, _fonte(tmp_path, permissoes=("aparelhos",),
                               extra={"aparelhos": [aparelho]}))
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    a07.mais_da_modificacao(ctx, {"v": "toque:" + a07.exp.ACOES_DO_MENU[1][0]}, _Ponte())
    assert lidos == ["1a86:e429", "1a86:e429"]
    for _ in range(5):
        html = a07._a_pintura_agora(ctx)["blocos"][".ext-lista"]
        assert "ligado agora: «Adaptador de mentira»" in html
    assert lidos == ["1a86:e429", "1a86:e429"]


def test_atualizar_com_aparelho_novo_arma_a_chave_com_ele(lar, ctx, tmp_path) -> None:
    antigo = {"classe": "hidraw", "vid": "1915", "pid": "520a", "nome": "Antigo"}
    novo = {"classe": "hidraw", "vid": "1a86", "pid": "e429", "nome": "Novo"}
    pasta = _fonte(tmp_path, permissoes=("aparelhos",), extra={"aparelhos": [antigo]})
    _instalar(ctx, pasta)
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert _entrada(lar, "toque").ligada is False
    manifesto = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))
    manifesto["versao"], manifesto["aparelhos"] = "0.2", [antigo, novo]
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    feito = a07.mais_da_modificacao(ctx, {"v": "toque:atualizar"}, _Ponte())
    assert "permissão nova" in feito["recado"]
    assert "(hidraw 1a86:e429" in feito["blocos"][".ext-lista"]
    assert "Aceitar e ligar" in feito["blocos"][".ext-lista"]
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    entrada = _entrada(lar, "toque")
    assert entrada.ligada is True
    assert entrada.aparelhos_aceitos == ["hidraw:1915:520a", "hidraw:1a86:e429"]


_AVISO = "Não é afiliada à marca. Jogue só o que você comprou."


def test_o_instalar_da_tela_deixa_o_aviso_para_o_sim_da_chave(lar, ctx, tmp_path) -> None:
    feito = _instalar(ctx, _fonte(tmp_path, extra={"aviso": _AVISO}))
    assert "Toque instalada" in feito["recado"]
    entrada = _entrada(lar, "toque")
    assert entrada.ligada is False and entrada.aviso_aceito == ""
    primeiro = a07.ver_o_sim_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert primeiro.get("armou") is True and _AVISO in primeiro["blocos"]["#sim-janela"]
    assert _entrada(lar, "toque").ligada is False
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    entrada = _entrada(lar, "toque")
    assert entrada.ligada is True and entrada.aviso_aceito == _AVISO


def test_o_aviso_nao_aceito_vem_primeiro_no_sim_do_ligar(lar, ctx, tmp_path) -> None:
    from hefesto_dualsense4unix.mods.instalador import instalar

    instalar(str(_fonte(tmp_path, permissoes=("rede:local",), extra={"aviso": _AVISO})))
    primeiro = a07.ver_o_sim_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    lista = primeiro["blocos"]["#sim-janela"]
    assert primeiro.get("armou") is True and _AVISO in lista
    assert lista.index(_AVISO) < lista.index("Usar a rede desta casa")
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    entrada = _entrada(lar, "toque")
    assert entrada.ligada is True and entrada.aviso_aceito == _AVISO


def test_ligar_sem_permissao_nova_liga_no_primeiro_clique(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path))
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert _entrada(lar, "toque").ligada is True


def test_ligar_o_que_nao_esta_instalado_recusa(lar, ctx) -> None:
    with pytest.raises(RuntimeError, match="não está instalada"):
        a07.ligar_modificacao(ctx, {"v": "fantasma"}, _Ponte())
    with pytest.raises(ValueError, match="de qual extensão"):
        a07.ligar_modificacao(ctx, {}, _Ponte())


_OPCOES = [
    {"id": "quando", "rotulo": "Quando", "tipo": "escolha",
     "escolhas": ["Sempre", "Nunca"], "padrao": "Sempre"},
    {"id": "avisar", "rotulo": "Avisar", "tipo": "ligado"},
    {"id": "teto", "rotulo": "Teto", "tipo": "numero", "padrao": 50},
]


def test_a_janela_da_extensao_traz_o_valor_de_agora_de_cada_opcao(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path, opcoes=_OPCOES))
    carga = a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte())
    janela = janela_pintada(carga["blocos"])
    assert 'Toque<span class="mj-do-jogo"> · Todo jogo' in janela and "<select" in janela
    assert 'value="50"' in janela and "Nunca" in janela


def _guardado(lar) -> dict:
    arquivo = lar.da_pessoa / "toque" / "opcoes.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def test_a_opcao_mudada_grava_na_hora(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path, opcoes=_OPCOES))
    a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte())
    carga = a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:quando", "valor": "Nunca", "evento": "change"}, _Ponte())
    assert "<option selected>Nunca" in janela_pintada(carga["blocos"])
    assert _guardado(lar) == {"quando": "Nunca", "avisar": False, "teto": 50.0}
    assert a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:quando", "valor": "Sempre", "evento": "click"}, _Ponte()) is None
    janela = a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte())["blocos"]["#mod-janela"]
    assert "<option selected>Nunca" in janela


def test_a_chave_de_ligado_vira_no_clique_e_o_numero_valida(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path, opcoes=_OPCOES))
    a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte())
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:avisar", "evento": "click"}, _Ponte())
    assert _guardado(lar)["avisar"] is True
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:avisar", "evento": "click"}, _Ponte())
    assert _guardado(lar)["avisar"] is False
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:avisar", "evento": "click"}, _Ponte())
    antes = _guardado(lar)
    assert antes["avisar"] is True
    with pytest.raises(RuntimeError, match="pede um número"):
        a07.guardar_opcao_da_modificacao(
            ctx, {"v": "toque:teto", "valor": "muito", "evento": "change"}, _Ponte())
    with pytest.raises(RuntimeError, match="escolhas"):
        a07.guardar_opcao_da_modificacao(
            ctx, {"v": "toque:quando", "valor": "Talvez", "evento": "change"}, _Ponte())
    with pytest.raises(RuntimeError, match="não tem essa opção"):
        a07.guardar_opcao_da_modificacao(
            ctx, {"v": "toque:inventada", "valor": "x", "evento": "change"}, _Ponte())
    assert _guardado(lar) == antes


def test_o_menu_abre_mostra_as_permissoes_e_fecha(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path, permissoes=("rede:local",)))
    aberto = a07.mais_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert "Ver permissões" in aberto["blocos"][".ext-lista"]
    pedido = {"v": "toque:permissoes"}
    com_permissoes = a07.mais_da_modificacao(ctx, pedido, _Ponte())
    assert "Usar a rede desta casa" in com_permissoes["blocos"][".ext-lista"]
    fechado = a07.mais_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert "data-menu=" not in fechado["blocos"][".ext-lista"]


def test_remover_pede_o_segundo_clique_e_apaga_o_codigo_e_os_dados(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path, opcoes=_OPCOES))
    a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte())
    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:avisar", "evento": "click"}, _Ponte())
    assert _guardado(lar)["avisar"] is True
    primeiro = a07.mais_da_modificacao(ctx, {"v": "toque:remover"}, _Ponte())
    assert primeiro.get("armou") is True and "recado" not in primeiro
    assert "Confirmar remoção" in primeiro["blocos"][".ext-lista"]
    assert _entrada(lar, "toque") is not None
    de_novo = a07.mais_da_modificacao(ctx, {"v": "toque:remover"}, _Ponte())
    assert de_novo.get("armou") is True and _entrada(lar, "toque") is not None
    segundo = a07.mais_da_modificacao(
        ctx, {"v": f"toque:{exp.ACAO_DA_CONFIRMACAO}"}, _Ponte())
    assert segundo["recado"] == "Toque removida."
    assert _entrada(lar, "toque") is None
    assert not (lar.codigo / "toque").exists() and not (lar.dados / "toque").exists()
    assert not (lar.da_pessoa / "toque").exists()
    assert "Nenhuma extensão instalada" in segundo["blocos"][".ext-lista"]


def test_atualizar_baixa_de_novo_do_endereco_gravado(lar, ctx, tmp_path) -> None:
    pasta = _fonte(tmp_path)
    _instalar(ctx, pasta)
    manifesto = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))
    manifesto["versao"] = "0.2"
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    feito = a07.mais_da_modificacao(ctx, {"v": "toque:atualizar"}, _Ponte())
    assert "atualizada para a versão 0.2" in feito["recado"]
    assert _entrada(lar, "toque").versao == "0.2"
    shutil.rmtree(pasta)


def test_acao_inventada_do_menu_recusa(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path))
    with pytest.raises(RuntimeError, match="não existe"):
        a07.mais_da_modificacao(ctx, {"v": "toque:formatar"}, _Ponte())


def _dois_impedimentos():
    return (imp.Impedimento("111", "Jogo Um", imp.ENTRADA),
            imp.Impedimento("222", "Jogo Dois", imp.PROTON))


def test_ver_impedimentos_sonda_e_lista_uma_linha_por_jogo(lar, ctx, monkeypatch) -> None:
    monkeypatch.setattr(a07, "_sondar_a_steam", _dois_impedimentos)
    carga = a07.ver_impedimentos(ctx, {"v": "steam"}, _Ponte())
    janela = carga["blocos"]["#imp-janela"]
    assert "Jogo Um" in janela and "Jogo Dois" in janela and "2 jogos com impedimento" in janela
    assert 'data-v="entrada:111"' in janela and 'data-v="proton:222"' in janela
    with pytest.raises(RuntimeError, match="Só a Steam"):
        a07.ver_impedimentos(ctx, {"v": "heroic"}, _Ponte())


def test_resolver_um_cura_so_aquele_jogo_e_repinta(lar, ctx, monkeypatch) -> None:
    restam = list(_dois_impedimentos())
    curados: list[list[str]] = []
    monkeypatch.setattr(a07, "_sondar_a_steam", lambda: tuple(restam))

    def curar(alvo, *, home=None):
        curados.append([i.chave for i in alvo])
        for i in alvo:
            restam.remove(i)
        return "Resolvido: Jogo Um."

    monkeypatch.setattr(imp, "curar", curar)
    a07.ver_impedimentos(ctx, {"v": "steam"}, _Ponte())
    carga = a07.resolver_impedimento(ctx, {"v": "entrada:111"}, _Ponte())
    assert curados == [["entrada:111"]]
    assert carga["recado"] == "Resolvido: Jogo Um."
    assert "Jogo Um" not in carga["blocos"]["#imp-janela"]
    assert "Jogo Dois" in carga["blocos"]["#imp-janela"]


def test_resolver_todos_cura_a_lista_inteira(lar, ctx, monkeypatch) -> None:
    restam = list(_dois_impedimentos())
    curados: list[list[str]] = []
    monkeypatch.setattr(a07, "_sondar_a_steam", lambda: tuple(restam))

    def curar(alvo, *, home=None):
        curados.append([i.chave for i in alvo])
        restam.clear()
        return "Resolvido."

    monkeypatch.setattr(imp, "curar", curar)
    carga = a07.resolver_todos_os_impedimentos(ctx, {}, _Ponte())
    assert curados == [["entrada:111", "proton:222"]]
    assert "Nenhum jogo com impedimento" in carga["blocos"]["#imp-janela"]


def test_com_a_steam_aberta_a_cura_recusa_dizendo(lar, ctx, monkeypatch) -> None:
    from hefesto_dualsense4unix.integrations import steam_input_ponte as sip

    monkeypatch.setattr(a07, "_sondar_a_steam", _dois_impedimentos)
    monkeypatch.setattr(imp, "_com_o_steam_input_ligado", lambda home: ["111"])
    monkeypatch.setattr(sip, "ler_allowlist", lambda: [])
    monkeypatch.setattr(sip, "garantir_fora_da_lista_desligado",
                        lambda home, **kw: ("steam_aberta", []))
    with pytest.raises(RuntimeError, match="Feche a Steam"):
        a07.resolver_impedimento(ctx, {"v": "entrada:111"}, _Ponte())


def test_o_impedimento_que_ja_foi_resolvido_nao_vira_cura_cega(lar, ctx, monkeypatch) -> None:
    monkeypatch.setattr(a07, "_sondar_a_steam", lambda: ())
    with pytest.raises(RuntimeError, match="já foi resolvido"):
        a07.resolver_impedimento(ctx, {"v": "entrada:111"}, _Ponte())


def test_a_sondagem_nunca_levanta_e_nomeia_o_jogo(monkeypatch) -> None:
    def estoura(home):
        raise OSError("sem vdf")

    monkeypatch.setattr(imp, "_com_o_steam_input_ligado", estoura)
    monkeypatch.setattr(imp, "_fora_do_proton_fixado", lambda home: ["222"])
    monkeypatch.setattr(imp, "_nome", lambda appid, home: f"Jogo {appid}")
    achados = imp.sondar(pathlib.Path("/nao/existe"))
    assert [(i.chave, i.jogo) for i in achados] == [("proton:222", "Jogo 222")]


O_VIGIA_RODA_COM_O_PYTHON_DO_SISTEMA = "D-2211-O-VIGIA-DA-STEAM-QUE-FALHA-TERMINA-FALHADO"
_UNIDADE_DO_GUARDA = RAIZ / "assets" / "hefesto-steam-input-guard.service"
_PROGRAMAS_DO_GUARDA = {
    "__SENTINELA__": ("sentinela_do_wrapper.py", True),
    "__OPCOES_POR_JOGO__": ("opcoes_por_jogo.py", True),
    "__SHADERS_DA_STEAM__": ("shaders_da_steam.py", False),
}
_DA_PONTE = (("--estado",), ("--ligar", "--dry-run"), ("--desligar-fora-da-lista", "--dry-run"))


def _passos_do_guarda() -> list[tuple[str, tuple[str, ...]]]:
    unidade = _UNIDADE_DO_GUARDA.read_text(encoding="utf-8")
    passos = [("steam_input_ponte.py", gesto) for gesto in _DA_PONTE]
    for marca, gestos in re.findall(r"python3 (__[A-Z_]+__)((?: --[a-z-]+)*)", unidade):
        arquivo, tem_ensaio = _PROGRAMAS_DO_GUARDA[marca]
        passos.append((arquivo, (*gestos.split(), *(("--dry-run",) if tem_ensaio else ()))))
    return passos


def test_os_programas_do_guarda_rodam_so_com_a_biblioteca_padrao(tmp_path) -> None:
    ponte = (RAIZ / "scripts" / "disable_steam_input.sh").read_text(encoding="utf-8")
    assert "integrations/steam_input_ponte.py" in ponte and 'python3 "${PONTE_PY}"' in ponte
    passos = _passos_do_guarda()
    assert {a for a, _ in passos} == {"steam_input_ponte.py", *(a for a, _ in _PROGRAMAS_DO_GUARDA.values())}
    integracoes = RAIZ / "src" / "hefesto_dualsense4unix" / "integrations"
    ambiente = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    for arquivo, gestos in passos:
        feito = subprocess.run(
            [sys.executable, "-S", "-E", "-s", str(integracoes / arquivo), *gestos],
            env=ambiente, cwd=tmp_path, capture_output=True, text=True, timeout=60)
        saida = feito.stdout + feito.stderr
        assert feito.returncode in (0, 3) and "Traceback" not in saida, (
            O_VIGIA_RODA_COM_O_PYTHON_DO_SISTEMA, arquivo, gestos, saida[-600:])


class _Seletor(_Ponte):
    def __init__(self, escolha: str | None = None) -> None:
        super().__init__(escolha)
        self.chamadas: list[dict] = []

    def machine_declare(self, maquina: dict) -> tuple[bool, None]:
        self.chamadas.append(maquina)
        return True, None


@pytest.fixture
def casa(tmp_path, monkeypatch) -> pathlib.Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / ".local/share"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "usr/share"))
    monkeypatch.setattr(pathlib.Path, "home", lambda: tmp_path)
    (tmp_path / ".local/share/applications").mkdir(parents=True)
    (tmp_path / "usr/share/applications").mkdir(parents=True)
    return tmp_path


def test_configurar_o_lancador_abre_a_janela_igual_para_todos(lar, ctx, casa, monkeypatch) -> None:
    from hefesto_dualsense4unix.integrations import steam_launch_options

    monkeypatch.setattr(a07, "_sondar_a_steam", _dois_impedimentos)
    monkeypatch.setattr(steam_launch_options, "pastas_steamapps",
                        lambda home=None: [casa / "Jogos/SteamLibrary/steamapps"])
    steam = a07.configurar_lancador(ctx, {"v": "steam"}, _Ponte())
    janela = steam["blocos"]["#lanc-janela"]
    assert "Configurar · Steam" in janela and "Como entrou" in janela
    assert "2 jogos com impedimento" in janela and 'data-gesto="ver-impedimentos"' in janela
    assert "<span>Pastas dos jogos</span>" in janela
    assert "<code>~/Jogos/SteamLibrary</code>" in janela
    assert 'data-gesto="escolher-o-lancador" data-v="steam">Escolher o arquivo…' in janela
    assert 'class="nj-tog ligado"' in janela and 'data-linha="perfil-por-jogo"' in janela
    rodape = janela.split('class="tn-rod"')[1]
    assert '<a class="btn" href="#">Cancelar</a>' in rodape
    assert 'data-gesto="guardar-lancador" data-hef-forma="lanc-janela" data-v="steam"' in rodape
    topo = janela.split('class="tn-corpo"')[0]
    assert 'class="ext-mais"' in topo and 'class="btn mini apagado"' in topo
    assert topo.count("data-gesto=") == 1
    assert 'class="ext-menu ext-pop"' in topo
    aberto = a07.mais_da_modificacao(ctx, {"v": "steam"}, _Ponte())["blocos"]["#lanc-janela"]
    assert 'class="ext-menu ext-pop aberto"' in aberto.split('class="tn-corpo"')[0]
    flatpak = a07.configurar_lancador(ctx, {"v": "flatpak"}, _Ponte())["blocos"]["#lanc-janela"]
    assert "ver-impedimentos" not in flatpak and "Pastas dos jogos" not in flatpak
    assert "perfil-por-jogo" not in flatpak
    heroic = a07.configurar_lancador(ctx, {"v": "heroic"}, _Ponte())["blocos"]["#lanc-janela"]
    assert "perfil-por-jogo" in heroic
    with pytest.raises(RuntimeError, match="Não conheço"):
        a07.configurar_lancador(ctx, {"v": "inventado"}, _Ponte())


def test_o_escolher_espera_o_guardar_e_o_guardar_grava_o_atalho_e_a_chave(
        lar, ctx, casa) -> None:
    atalho = casa / ".local/share/applications/com.heroicgameslauncher.hgl.desktop"
    atalho.write_text("[Desktop Entry]\nName=Heroic\n", encoding="utf-8")
    p = _Seletor(str(atalho))
    a07.configurar_lancador(ctx, {"v": "heroic"}, p)
    carga = a07.escolher_o_lancador(ctx, {"v": "heroic"}, p)
    assert ">~/.local/share/applications/com.heroicgameslauncher.hgl.desktop</code>" in (
        carga["blocos"]["#lanc-janela"])
    assert p.chamadas == []
    feito = a07.guardar_lancador(
        ctx, {"v": "heroic", "forma": {"perfil-por-jogo": "Desligado"}}, p)
    assert p.chamadas[0] == {"lancadores": {"heroic": {
        "rotulo": "Heroic (Epic · GOG)", "atalhos": ["com.heroicgameslauncher.hgl"]}}}
    assert p.chamadas[1] == {"perfil_por_jogo": {"heroic": False}}
    assert len(p.chamadas) == 2 and "recado" in feito
    assert a07._PARA_QUEM == "" and a07._MEXIDA.onde_escolhido == ""
    p.chamadas.clear()
    a07.guardar_lancador(ctx, {"v": "heroic", "forma": {"perfil-por-jogo": "Ligado"}}, p)
    assert p.chamadas == []


def test_o_escolher_fora_das_pastas_recusa_e_o_cancelar_esquece(lar, ctx, casa) -> None:
    fora = casa / "Downloads/Heroic.desktop"
    fora.parent.mkdir()
    fora.write_text("[Desktop Entry]\nName=Heroic\n", encoding="utf-8")
    p = _Seletor(str(fora))
    a07.configurar_lancador(ctx, {"v": "heroic"}, p)
    with pytest.raises(RuntimeError, match="fora das pastas"):
        a07.escolher_o_lancador(ctx, {"v": "heroic"}, p)
    assert a07._MEXIDA.onde_escolhido == ""
    with pytest.raises(RuntimeError, match="Abra o «Configurar»"):
        a07.escolher_o_lancador(ctx, {"v": "steam"}, p)
    dentro = casa / ".local/share/applications/Heroic.desktop"
    dentro.write_text("[Desktop Entry]\nName=Heroic\n", encoding="utf-8")
    p.escolha = str(dentro)
    a07.escolher_o_lancador(ctx, {"v": "heroic"}, p)
    assert a07._MEXIDA.onde_escolhido == str(dentro)
    a07.configurar_lancador(ctx, {"v": "heroic"}, p)
    assert a07._MEXIDA.onde_escolhido == ""
    a07.guardar_lancador(ctx, {"v": "heroic", "forma": {}}, p)
    assert p.chamadas == []
    assert a07.escolher_o_lancador(ctx, {"v": "heroic"}, _Seletor(None)) is None


def test_o_mais_do_configurar_e_o_da_extensao_e_some_com_o_usuario(lar, ctx, monkeypatch) -> None:
    html = exp.lanc_conf_miolo_html(exp.Conf(
        "kytyps5", "KytyPS5", "Como extensão", "", "", modificacao="kytyps5",
        menu=exp.menu_html("kytyps5", remover=True, fecha=True)))
    topo = html.split('class="tn-corpo"')[0]
    assert 'data-gesto="mais-da-modificacao" data-v="kytyps5"' in topo
    assert 'class="ext-menu ext-pop aberto"' in topo
    assert ('<a class="btn mini" href="#" data-gesto="mais-da-modificacao" '
            f'data-v="kytyps5:{exp.ACAO_DA_CONFIRMACAO}" data-onde="conf">Confirmar remoção</a>') in topo
    assert f'data-fecha="kytyps5:{exp.ACAO_DE_FECHAR}" data-onde="conf"' in topo
    assert topo.count(f'data-onde="{exp.ONDE_DA_CONF}"') == 7
    assert "escolher-o-lancador" not in html

    montadas: list[str] = []

    def montar(chave, state=None):
        montadas.append(chave)
        if len(montadas) > 1:
            raise RuntimeError("Não conheço esse lançador. Nada foi alterado.")

    monkeypatch.setattr(a07, "_montar_a_conf", montar)
    monkeypatch.setattr(a07, "_mexer_na_modificacao", lambda mod_id, acao: "Toque removida.")
    a07._MEXIDA.conf, a07._MEXIDA.conf_da_modificacao = "kytyps5", "toque"
    a07.mais_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert montadas == ["kytyps5"]
    a07.mais_da_modificacao(ctx, {"v": f"toque:{exp.ACAO_DA_CONFIRMACAO}"}, _Ponte())
    assert a07._MEXIDA.conf == "" and a07._MEXIDA.html_conf == ""
    a07._MEXIDA.conf, a07._MEXIDA.conf_da_modificacao = "steam", ""
    a07.mais_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert len(montadas) == 2


def test_o_mais_da_janela_nao_abre_o_menu_da_linha_atras_do_usuario(lar, ctx, monkeypatch) -> None:
    from types import SimpleNamespace

    monkeypatch.setattr(a07, "_montar_a_conf", lambda chave, state=None: None)
    a07._MEXIDA.conf, a07._MEXIDA.conf_da_modificacao = "kytyps5", "toque"
    item = a07._Instalada(manifesto=None, entrada=SimpleNamespace(
        id="toque", nome="Toque", versao="1.0", origem="oficial", ligada=True,
        permissoes_aceitas=[], aparelhos_aceitos=None, alcances_aceitos=None))
    monkeypatch.setattr(a07, "_a_instalada", lambda mod_id: item)
    a07.mais_da_modificacao(ctx, {"v": "toque", "onde": exp.ONDE_DA_CONF}, _Ponte())
    assert a07._MEXIDA.menu == "toque" and a07._MEXIDA.menu_na_conf
    assert a07._extensao_de(item).menu == ""
    ver = "toque:" + exp.ACOES_DO_MENU[1][0]
    a07.mais_da_modificacao(ctx, {"v": ver, "onde": exp.ONDE_DA_CONF}, _Ponte())
    assert a07._extensao_de(item).menu == ""
    a07.mais_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert a07._extensao_de(item).menu
    assert not a07._MEXIDA.menu_na_conf


def test_a_chave_desligada_tira_os_jogos_daquele_lancador_da_semeadura(
        casa, tmp_path, monkeypatch) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
    from hefesto_dualsense4unix.integrations import jogos_locais
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina, gravar_maquina

    assert censo.lancador_do_jogo("steam") == "steam"
    assert censo.lancador_do_jogo("desktop", "9900620") == "steam"
    assert censo.lancador_do_jogo("desktop", "") == ""
    assert censo.lancador_do_jogo("heroic") == "heroic"
    assert censo.lancador_do_jogo("lutris") == ""
    assert {"steam", "heroic"} <= censo.LANCADORES_COM_JOGOS
    bloco = censo.LancadorDaModificacao(chave="lutris", rotulo="Lutris")
    monkeypatch.setattr(censo, "lancadores_das_extensoes",
                        lambda lugares=None: (censo.LancadorDaExtensao(bloco),))
    assert censo.lancador_do_jogo("lutris") == "lutris"
    assert "lutris" in censo.lancadores_com_jogos()
    assert "flatpak" not in censo.LANCADORES_COM_JOGOS

    with pytest.raises(ValueError):
        gravar_maquina({"perfil_por_jogo": {"A Steam": False}})
    gravar_maquina({"perfil_por_jogo": {"lutris": False}})
    assert carregar_maquina().perfil_por_jogo == {"lutris": False}
    assert loader.lancadores_sem_perfil_por_jogo() == frozenset({"lutris"})

    jogos = [jogos_locais.JogoLocal("9900620", "Portal Dois", "steam"),
             jogos_locais.JogoLocal("", "Celeste", "lutris", lancador="Lutris", chave="celeste")]
    monkeypatch.setattr(jogos_locais, "jogos_da_biblioteca_steam", lambda home=None: jogos[:1])
    monkeypatch.setattr(
        jogos_locais, "leitura_das_janelas",
        lambda home=None, pastas=None: jogos_locais.LeituraDosJogos(jogos[1:], False))
    destino = tmp_path / "perfis"
    feito = loader.semear_perfis_dos_jogos(dest_dir=destino, home=casa)
    assert len(feito.criados) == 1 and len(feito.linhas) == 1
    gravar_maquina({"perfil_por_jogo": {"lutris": True}})
    assert len(loader.semear_perfis_dos_jogos(dest_dir=destino, home=casa).criados) == 1


def test_identificar_diz_o_que_achou_ou_como_ensinar(lar, ctx, monkeypatch) -> None:
    achou = desenho.Leitura(onde_estao=(("flatpak", "/usr/bin/flatpak"), ("heroic", "")))
    monkeypatch.setattr(a07.VIGIA, "ler", lambda: achou)
    monkeypatch.setattr(a07.VIGIA, "esquecer", lambda: None)
    dito = a07.identificar_lancador(ctx, {"v": "flatpak"}, _Ponte())["recado"]
    assert dito.startswith("Achei Flatpak") and "/usr/bin/flatpak" in dito
    with pytest.raises(RuntimeError, match=r"^Não achei Heroic.*Adicionar um lançador"):
        a07.identificar_lancador(ctx, {"v": "heroic"}, _Ponte())
    with pytest.raises(RuntimeError, match="Não conheço"):
        a07.identificar_lancador(ctx, {"v": "inventado"}, _Ponte())


def test_criar_perfil_do_jogo_marca_tem_perfil_e_mantem_a_janela(lar, ctx, monkeypatch) -> None:
    jogos = (desenho.JogoParaEscolher(chave="steam_app_1", nome="Um"),
             desenho.JogoParaEscolher(chave="steam_app_2", nome="Dois"))
    a07._ESCOLHA.modo, a07._ESCOLHA.lancador = desenho.CRIAR_PERFIL, "steam"
    a07._ESCOLHA.jogos = jogos
    feitos: list[str] = []
    com_perfil: set[str] = set()
    monkeypatch.setattr(a07, "_perfis_que_casam", lambda: (set(com_perfil), set()))

    def criar(ctx_, p, jogo):
        feitos.append(jogo.chave)
        com_perfil.add(jogo.chave)
        return f"Perfil de {jogo.nome} criado."

    monkeypatch.setattr(a07, "_criar_o_perfil_de", criar)
    carga = a07.criar_perfil_do_jogo(ctx, {"v": "steam_app_1"}, _Ponte())
    assert feitos == ["steam_app_1"] and carga["recado"] == "Perfil de Um criado."
    miolo = carga["blocos"]["#lanc-escolha"]
    assert miolo.count("Tem perfil") == 1 and 'data-v="steam_app_2"' in miolo
    assert 'data-v="steam_app_1"' not in miolo
    with pytest.raises(RuntimeError, match="não está mais na lista"):
        a07.criar_perfil_do_jogo(ctx, {"v": "steam_app_9"}, _Ponte())


_EM_GRUPOS = [
    {"id": "teto", "rotulo": "Teto", "tipo": "numero", "grupo": "Segurança",
     "padrao": 50},
    {"id": "gesto", "rotulo": "Gesto", "tipo": "ligado", "grupo": "Gestos"},
    {"id": "luz", "rotulo": "Cor da luz", "tipo": "cor", "grupo": "Luz",
     "padrao": "#00AAFF"},
]


def _manifesto_de(**campos) -> object:
    from hefesto_dualsense4unix.mods.manifesto import Manifesto

    base = {"id": "toque", "nome": "Toque", "versao": "0.1", "api": ">=1,<3",
            "licenca": "MIT", "tipos": ["tema"], "tema": {}}
    return Manifesto.model_validate({**base, **campos})


def test_o_manifesto_aceita_grupo_cor_agora_e_parar_tudo() -> None:
    m = _manifesto_de(opcoes=_EM_GRUPOS, agora=["nivel", "perfil", "aparelhos"], parar_tudo=True,
                      permissoes=["ler:acessorios.gesto"])
    assert [o.grupo for o in m.opcoes] == ["Segurança", "Gestos", "Luz"]
    assert m.agora == ["nivel", "perfil", "aparelhos"] and m.parar_tudo is True


def test_o_manifesto_recusa_o_agora_sem_a_permissao_do_retorno() -> None:
    import pydantic

    assert _manifesto_de(parar_tudo=True).parar_tudo is True
    with pytest.raises(pydantic.ValidationError, match=r"publicar:acessorios\.estado"):
        _manifesto_de(agora=["nivel"])
    with pytest.raises(pydantic.ValidationError):
        _manifesto_de(agora=["nivel", "nivel"],
                      permissoes=["ler:acessorios.gesto"])
    with pytest.raises(pydantic.ValidationError):
        _manifesto_de(agora=["temperatura"],
                      permissoes=["ler:acessorios.gesto"])


def test_a_opcao_de_cor_recusa_o_padrao_que_nao_e_hexa() -> None:
    import pydantic

    with pytest.raises(pydantic.ValidationError, match="#rrggbb"):
        _manifesto_de(opcoes=[
            {"id": "luz", "rotulo": "Luz", "tipo": "cor", "padrao": "azul"}])


def test_a_janela_com_tres_grupos_desenha_um_cartao_por_grupo_e_a_cor(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path, opcoes=_EM_GRUPOS))
    janela = a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte())["blocos"]["#mod-janela"]
    titulos = re.findall(r'<span class="ac-tit">([^<]*)</span>', janela)
    assert titulos == ["Segurança", "Gestos", "Luz"]
    assert "mg-aba" not in janela and 'type="radio"' not in janela
    assert 'type="color"' in janela and 'value="#00aaff"' in janela
    topo = janela.split('class="tn-corpo"')[0]
    assert '<span class="tn-tit">Toque<span class="mj-do-jogo"> · Todo jogo</span></span>' in topo
    assert "<select" not in topo, "o topo não tem seletor de jogo"
    assert 'class="tn-rod"' not in janela and ">Guardar</a>" not in janela
    assert re.search(r'<a class="tn-x" href="#"[^>]*data-gesto="cancelar-modificacao" '
                     r'data-v="toque">', janela)


def test_um_grupo_so_desenha_um_cartao(lar, ctx, tmp_path) -> None:
    unico = [{**o, "grupo": "Tudo"} for o in _OPCOES]
    _instalar(ctx, _fonte(tmp_path, opcoes=unico))
    janela = a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte())["blocos"]["#mod-janela"]
    assert re.findall(r'<span class="ac-tit">([^<]*)</span>', janela) == ["Tudo"]
    assert "mg-aba" not in janela and "<select" in janela


def test_guardar_a_cor_valida_e_normaliza(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path, opcoes=_EM_GRUPOS))
    a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte())
    carga = a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:luz", "valor": "#FF8800", "evento": "change"}, _Ponte())
    assert 'value="#ff8800"' in janela_pintada(carga["blocos"])
    assert _guardado(lar)["luz"] == "#ff8800"
    with pytest.raises(RuntimeError, match="#rrggbb"):
        a07.guardar_opcao_da_modificacao(
            ctx, {"v": "toque:luz", "valor": "vermelho", "evento": "change"}, _Ponte())


A_COR_NASCE_NO_JOGADOR = "D-2112-A-LUZ-DO-DANO-NASCE-NA-COR-DO-JOGADOR-MAIS-FORTE"


def test_a_cor_que_nasce_no_jogador_mostra_a_do_menor_jogador_mais_forte_e_a_escolha_vence(
        lar, ctx, tmp_path) -> None:
    import pydantic

    from hefesto_dualsense4unix.mods import opcoes
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError
    from hefesto_dualsense4unix.mods.manifesto import COR_DO_JOGADOR

    do_jogador = [{**_EM_GRUPOS[2], "padrao": COR_DO_JOGADOR}]
    m = _manifesto_de(opcoes=do_jogador)
    assert opcoes.padrao_de(m.opcoes[0]) == COR_DO_JOGADOR
    with pytest.raises(InstalacaoRecusadaError, match="#rrggbb"):
        opcoes.validar(_manifesto_de(opcoes=_EM_GRUPOS[2:]).opcoes[0], COR_DO_JOGADOR)
    with pytest.raises(pydantic.ValidationError, match="#rrggbb"):
        _manifesto_de(opcoes=[{**_EM_GRUPOS[2], "padrao": "do jogador"}])
    _instalar(ctx, _fonte(tmp_path, opcoes=do_jogador))
    janela = a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte())["blocos"]["#mod-janela"]
    assert 'type="color"' in janela and 'value="#4d4dff"' in janela, A_COR_NASCE_NO_JOGADOR
    pintada_pelo_jogo = [255, 128, 0]
    for mesa, amostra in (([(3, "#4DFF4D"), (2, None)], "#ff4d4d"), ([(3, "#4DFF4D")], "#4dff4d")):
        a07._resposta(a07.VIGIA.agora(), {"controllers": [
            {"player_slot": n, "lightbar_rgb": pintada_pelo_jogo, "luz_forte_do_jogador": forte}
            for n, forte in mesa]})
        a07._montar_a_janela_da_extensao("toque")
        assert f'value="{amostra}"' in a07._MEXIDA.html_mod, mesa
    assert _guardado(lar) == {}
    carga = a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:luz", "valor": "#FF0000", "evento": "change"}, _Ponte())
    assert 'value="#ff0000"' in janela_pintada(carga["blocos"])
    assert _guardado(lar)["luz"] == "#ff0000"


def test_a_linha_da_fila_so_leva_a_contagem_e_a_frase_do_cartao_velho_fica_fora() -> None:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import FRASE_NUNCA_ABERTO
    from hefesto_dualsense4unix.interface import desenho_dos_lancadores as dl


    def lanc(jogos: str, presente: bool = True) -> dl.Lancador:
        return dl.Lancador(chave="heroic", nome="Heroic", selo="", jogos=jogos, diz="",
                           presente=presente)

    assert a07._jogos_da_fila(lanc("22 jogos instalados")) == "22 jogos"
    assert a07._jogos_da_fila(lanc("1 jogo instalado")) == "1 jogo"
    assert a07._jogos_da_fila(lanc(FRASE_NUNCA_ABERTO.format(nome="Heroic"))) == ""
    assert a07._jogos_da_fila(lanc("22 jogos instalados", presente=False)) == ""
    assert a07._jogos_da_fila(lanc("12 jogos na biblioteca · 2 instalados")) == "2 jogos"
    assert a07._jogos_da_fila(lanc("3 jogos na biblioteca · 1 instalado")) == "1 jogo"


def test_o_mais_do_configurar_da_extensao_fica_ao_lado_do_x_aberto_ou_fechado(navegador) -> None:
    base = exp.Conf(chave="kyty", nome="Kyty", entrou="Como extensão", onde="", jogos="3 jogos",
                    modificacao="kyty")
    menu = exp.menu_html("kyty", ["Acrescentar um lançador de jogos."], fecha=True)
    pg = navegador.new_page(viewport={"width": 1212, "height": 800})
    try:
        pg.goto(f"{MOCKUP.as_uri()}#lanc-conf")
        trocou = pg.evaluate("""(folha) => {
          const s = document.querySelector('style');
          const i = s.textContent.indexOf(folha.slice(0, 120));
          if (i < 0) return false;
          s.textContent = s.textContent.slice(0, i) + folha; return true; }""", exp.CSS)
        assert trocou
        caixas = []
        for conf in (base, base._replace(menu=menu)):
            caixas.append(pg.evaluate("""(miolo) => {
              const cx = document.getElementById('lanc-janela');
              cx.innerHTML = miolo;
              const topo = cx.querySelector('.tn-topo');
              const r = s => topo.querySelector(s).getBoundingClientRect();
              const pop = topo.querySelector('.ext-pop');
              return {mais: r('.ext-mais').right, mais_esq: r('.ext-mais').left, x: r('.tn-x').left,
                      pop: pop ? pop.getBoundingClientRect().right : null}; }""",
                exp.lanc_conf_miolo_html(conf)))
        fechado, aberto = caixas
        assert aberto["pop"] is not None and aberto["pop"] <= aberto["mais_esq"]
        assert fechado["x"] - fechado["mais"] <= 16
        assert abs(fechado["mais"] - aberto["mais"]) <= 1
    finally:
        pg.close()


O_MENU_FECHA_POR_FORA = "D-2012-O-MENU-DA-EXTENSAO-FECHA-PELO-CLIQUE-FORA-E-PELO-ESC"
O_MENU_NAO_COBRE_O_MAIS = "D-2012-O-MENU-QUE-NAO-CABE-EMBAIXO-NEM-EM-CIMA-VAI-AO-LADO-DO-MAIS"
O_CONFIRMAR_NASCE_LONGE = "D-2012-O-CONFIRMAR-REMOCAO-NASCE-NA-PONTA-LONGE-DO-REMOVER"
_PERMISSOES_LONGAS = [f"Saber a coisa número {i} que o jogo pede a cada controle, com uma frase "
                      "comprida que quebra em duas linhas." for i in range(26)]


def test_o_fechar_do_menu_fecha_so_o_menu_aberto_e_desarma_o_remover(lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte(tmp_path, permissoes=("rede:local",)))
    fechar = f"toque:{exp.ACAO_DE_FECHAR}"
    a07.mais_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    a07.mais_da_modificacao(ctx, {"v": "toque:permissoes"}, _Ponte())
    a07.mais_da_modificacao(ctx, {"v": "toque:remover"}, _Ponte())
    outro = a07.mais_da_modificacao(ctx, {"v": fechar, "onde": exp.ONDE_DA_CONF}, _Ponte())
    assert "Usar a rede desta casa" in outro["blocos"][".ext-lista"]
    fechado = a07.mais_da_modificacao(ctx, {"v": fechar}, _Ponte())
    assert "data-menu=" not in fechado["blocos"][".ext-lista"]
    assert (a07._MEXIDA.menu, a07._MEXIDA.permissoes, a07._MEXIDA.remover) == ("", "", "")
    a07.mais_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert a07._MEXIDA.menu == "toque"
    a07.mais_da_modificacao(ctx, {"v": f"luz:{exp.ACAO_DE_FECHAR}"}, _Ponte())
    assert a07._MEXIDA.menu == "toque"
    a07.mais_da_modificacao(ctx, {"v": "toque:" + exp.ACAO_DA_CONFIRMACAO}, _Ponte())
    assert _entrada(lar, "toque") is not None and a07._MEXIDA.remover == "toque"


def _cartoes_da_direita(menu: str) -> str:
    vizinha = exp.extensao_html(exp.Extensao("vizinha", "Vizinha", "Outra extensão.", JANELA))
    alvo = exp.extensao_html(exp.Extensao("imersao", "Modo imersão", "O jogo chega ao controle.",
                                          JANELA, menu=menu))
    return vizinha + alvo


_MEDIR_O_MENU = """() => {
  const card = document.querySelector('.ext-lista .ext[data-modificacao="imersao"]');
  const mais = card.querySelector('.ext-mais'), menu = card.querySelector('.ext-pop.aberto');
  const m = mais.getBoundingClientRect(), r = menu.getBoundingClientRect();
  const lista = document.querySelector('.ext-lista').getBoundingClientRect();
  const no_mais = document.elementFromPoint(m.left + m.width / 2, m.top + m.height / 2);
  return {direita: card.getBoundingClientRect().left > lista.left + lista.width / 2,
          livre: no_mais === mais || mais.contains(no_mais),
          dentro: r.top >= 0 && r.left >= 0 && r.bottom <= innerHeight && r.right <= innerWidth,
          alto: r.height}; }"""

_O_CANAL = """() => { window.__mandados = [];
  window.webkit = {messageHandlers: {hefesto: {postMessage: m => window.__mandados.push(JSON.parse(m))}}}; }"""


def _a_07_com(pg: Any, cartoes: str) -> None:
    pg.goto(MOCKUP.as_uri())
    pg.evaluate("h => { document.querySelector('.ext-lista').innerHTML = h; }", cartoes)
    pg.wait_for_timeout(50)


@pytest.mark.parametrize(("larg", "alt"), LARGURAS)
def test_o_menu_com_as_permissoes_nao_cobre_o_mais_e_fecha_por_fora_e_pelo_esc(
        navegador, lar, ctx, tmp_path, larg, alt) -> None:
    assert O_MENU_FECHA_POR_FORA and O_MENU_NAO_COBRE_O_MAIS
    menu = exp.menu_html("imersao", _PERMISSOES_LONGAS)
    pg = navegador.new_page(viewport={"width": larg, "height": alt})
    try:
        _a_07_com(pg, _cartoes_da_direita(menu))
        medida = pg.evaluate(_MEDIR_O_MENU)
        assert medida["direita"] and medida["alto"] > alt / 2
        assert medida["livre"] and medida["dentro"]
        pg.evaluate(_O_CANAL)
        pg.mouse.click(larg / 2, alt - 100)
        pg.evaluate("() => document.activeElement && document.activeElement.blur()")
        pg.keyboard.press("Escape")
        mandados = pg.evaluate("() => window.__mandados")
        dentro = pg.evaluate("""() => { const m = document.querySelector('.ext-pop.aberto');
          m.querySelector('.ext-perm').dispatchEvent(new MouseEvent('click', {bubbles: true}));
          document.querySelector('.ext[data-modificacao="imersao"] .ext-mais').dispatchEvent(
            new MouseEvent('click', {bubbles: true}));
          return window.__mandados.length; }""")
    finally:
        pg.close()
    fecho = {"gesto": "mais-da-modificacao", "v": f"imersao:{exp.ACAO_DE_FECHAR}",
             "pagina": MOCKUP.name}
    assert mandados == [fecho, fecho] and dentro == 2
    _instalar(ctx, _fonte(tmp_path, "imersao", nome="Modo imersão", permissoes=("rede:local",)))
    a07.mais_da_modificacao(ctx, {"v": "imersao"}, _Ponte())
    a07.mais_da_modificacao(ctx, {"v": "imersao:permissoes"}, _Ponte())
    fechado = a07.mais_da_modificacao(ctx, mandados[0], _Ponte())
    assert "data-menu=" not in fechado["blocos"][".ext-lista"]


@pytest.mark.parametrize(("larg", "alt"), LARGURAS)
def test_o_menu_na_coluna_da_esquerda_tambem_nao_cobre_o_mais(navegador, larg, alt) -> None:
    assert O_MENU_NAO_COBRE_O_MAIS
    alvo = exp.extensao_html(exp.Extensao("imersao", "Modo imersão", "O jogo chega ao controle.",
                                          JANELA, menu=exp.menu_html("imersao", _PERMISSOES_LONGAS)))
    vizinha = exp.extensao_html(exp.Extensao("vizinha", "Vizinha", "Outra extensão.", JANELA))
    pg = navegador.new_page(viewport={"width": larg, "height": alt})
    try:
        _a_07_com(pg, alvo + vizinha)
        medida = pg.evaluate(_MEDIR_O_MENU)
    finally:
        pg.close()
    assert not medida["direita"] and medida["alto"] > alt / 2
    assert medida["livre"] and medida["dentro"]


def test_o_menu_mais_alto_que_a_janela_cabe_nela_e_mostra_a_ultima_permissao(navegador) -> None:
    assert O_MENU_NAO_COBRE_O_MAIS
    menu = exp.menu_html("imersao", _PERMISSOES_LONGAS * 3)
    pg = navegador.new_page(viewport={"width": 1212, "height": 740})
    try:
        _a_07_com(pg, _cartoes_da_direita(menu))
        medida = pg.evaluate(_MEDIR_O_MENU)
        ultima = pg.evaluate("""() => { const m = document.querySelector('.ext-pop.aberto');
          m.scrollTop = m.scrollHeight;
          const u = m.querySelector('.ext-perm > span:last-child').getBoundingClientRect();
          return u.top >= 0 && u.bottom <= innerHeight; }""")
    finally:
        pg.close()
    assert medida["livre"] and medida["dentro"] and ultima


@pytest.mark.parametrize("quantas", [3, 26])
def test_o_menu_da_janela_configurar_fica_ao_lado_do_mais_e_dentro_da_janela(
        navegador, quantas) -> None:
    assert O_MENU_NAO_COBRE_O_MAIS
    conf = exp.Conf(chave="kyty", nome="Kyty", entrou="Como extensão", onde="", jogos="3 jogos",
                    modificacao="kyty",
                    menu=exp.menu_html("kyty", _PERMISSOES_LONGAS[:quantas], fecha=True))
    pg = navegador.new_page(viewport={"width": 1212, "height": 740})
    try:
        pg.goto(f"{MOCKUP.as_uri()}#lanc-conf")
        pg.evaluate("h => { document.getElementById('lanc-janela').innerHTML = h; }",
                    exp.lanc_conf_miolo_html(conf))
        pg.wait_for_timeout(50)
        m = pg.evaluate("""() => { const j = document.getElementById('lanc-janela');
          const r = j.querySelector('.ext-pop.aberto').getBoundingClientRect();
          const b = j.querySelector('.ext-mais').getBoundingClientRect();
          const e = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
          return {livre: !!e && e.classList.contains('ext-mais'), ao_lado: r.right <= b.left,
                  dentro: r.top >= 0 && r.bottom <= innerHeight}; }""")
    finally:
        pg.close()
    assert m == {"livre": True, "ao_lado": True, "dentro": True}


def test_o_esc_com_o_menu_da_janela_aberto_fecha_so_o_menu(navegador) -> None:
    conf = exp.Conf(chave="kyty", nome="Kyty", entrou="Como extensão", onde="", jogos="3 jogos",
                    modificacao="kyty", menu=exp.menu_html("kyty", ["Acrescentar um lançador."],
                                                           fecha=True))
    pg = navegador.new_page(viewport={"width": 1212, "height": 800})
    try:
        pg.goto(f"{MOCKUP.as_uri()}#lanc-conf")
        pg.evaluate("h => { document.getElementById('lanc-janela').innerHTML = h; }",
                    exp.lanc_conf_miolo_html(conf))
        pg.evaluate(_O_CANAL)
        pg.keyboard.press("Escape")
        lido = pg.evaluate("() => ({hash: location.hash, mandados: window.__mandados})")
    finally:
        pg.close()
    assert lido["hash"] == "#lanc-conf"
    assert lido["mandados"] == [{"gesto": "mais-da-modificacao", "v": f"kyty:{exp.ACAO_DE_FECHAR}",
                                 "pagina": MOCKUP.name, "onde": exp.ONDE_DA_CONF}]


def test_o_esc_com_o_diario_na_frente_fecha_o_diario_e_o_menu_atras(navegador) -> None:
    assert O_MENU_FECHA_POR_FORA
    pg = navegador.new_page(viewport={"width": 1212, "height": 809})
    try:
        _a_07_com(pg, _cartoes_da_direita(exp.menu_html("imersao", _PERMISSOES_LONGAS[:3])))
        pg.evaluate(_O_CANAL)
        pg.evaluate(f"() => {{ location.hash = '{exp.JANELA_DO_DIARIO}'; }}")
        pg.wait_for_timeout(50)
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(50)
        lido = pg.evaluate("() => ({hash: location.hash, mandados: window.__mandados})")
    finally:
        pg.close()
    assert lido == {"hash": "", "mandados": [{"gesto": "mais-da-modificacao",
                                              "v": f"imersao:{exp.ACAO_DE_FECHAR}",
                                              "pagina": MOCKUP.name}]}


@pytest.mark.parametrize("permissoes", [None, _PERMISSOES_LONGAS[:3], _PERMISSOES_LONGAS])
def test_o_segundo_clique_no_ponto_do_remover_nunca_cai_no_confirmar(navegador, permissoes) -> None:
    assert O_CONFIRMAR_NASCE_LONGE
    pg = navegador.new_page(viewport={"width": 1212, "height": 809})
    try:
        _a_07_com(pg, _cartoes_da_direita(exp.menu_html("imersao", permissoes)))
        ponto = pg.evaluate("""() => { const r = document.querySelector(
          '.ext-pop.aberto [data-v="imersao:remover"]').getBoundingClientRect();
          return [r.left + r.width / 2, r.top + r.height / 2]; }""")
        _a_07_com(pg, _cartoes_da_direita(exp.menu_html("imersao", permissoes, remover=True)))
        no_ponto = pg.evaluate("""([x, y]) => { const e = document.elementFromPoint(x, y);
          const b = e && e.closest('[data-v]'); return b ? b.dataset.v : ''; }""", ponto)
        rotulos = pg.evaluate("""() => [...document.querySelectorAll(
          '.ext-pop.aberto .btn')].map(b => b.textContent)""")
    finally:
        pg.close()
    assert no_ponto != f"imersao:{exp.ACAO_DA_CONFIRMACAO}"
    assert rotulos[0] == exp.ROTULO_DA_CONFIRMACAO and rotulos[-1] == "Remover"


COMANDO = ["retroarch", "--menu"]
JANELA = "#modificacao"


def _fonte_do_lancador(base: pathlib.Path, mod_id: str, *, configuracao: Any = COMANDO,
           opcoes: list[dict[str, Any]] | None = None) -> pathlib.Path:
    pasta = base / "fonte" / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    bloco: dict[str, Any] = {"rotulo": mod_id.capitalize(), "comandos": [mod_id]}
    if configuracao is not None:
        bloco["configuracao"] = configuracao
    manifesto = {"id": mod_id, "nome": mod_id.capitalize(), "versao": "0.1",
                 "api": ">=1,<3", "licenca": "MIT", "tipos": ["lancador"],
                 "permissoes": ["lancador"],
                 "descricao": "Os jogos dele na fila.",
                 "lancador": bloco, "opcoes": opcoes or []}
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return pasta


def _ext(**campos: Any) -> exp.Extensao:
    return exp.Extensao("retroarch", "RetroArch", "Os jogos dele.", JANELA, **campos)


def test_o_lancador_com_configuracao_abre_a_do_programa_com_a_dica_do_desenho() -> None:
    html = exp.extensao_html(_ext(abre_a_configuracao=True))
    assert 'data-gesto="abrir-a-configuracao-do-lancador"' in html
    assert 'data-dica="Abrir a configuração do RetroArch"' in html
    assert f'href="{JANELA}"' not in html


def test_a_extensao_com_opcoes_segue_com_a_janela_das_opcoes() -> None:
    html = exp.extensao_html(_ext())
    assert 'data-gesto="configurar-modificacao"' in html
    assert 'data-dica="Configurações: RetroArch"' in html


def test_a_extensao_sem_opcoes_e_sem_configuracao_nao_tem_engrenagem() -> None:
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
    manifesto = ler_manifesto(_fonte_do_lancador(tmp_path, "retroarch"), exigir_api=False)
    assert configuracao_do_lancador(manifesto) == tuple(COMANDO)
    assert PREFIXO_DO_COMANDO + "retroarch --menu" in alcances_do_sim(manifesto)


def test_o_manifesto_sem_configuracao_nao_pede_comando_a_mais(tmp_path) -> None:
    manifesto = ler_manifesto(_fonte_do_lancador(tmp_path, "lutris", configuracao=None), exigir_api=False)
    assert configuracao_do_lancador(manifesto) == ()
    assert len(alcances_do_sim(manifesto)) == 1


@pytest.mark.parametrize("ruim", ["retroarch", [], [""], ["/usr/bin/retroarch"], ["../fora"],
                                  [1], ["a"] * 9, ["bin/conf"], ["./bin/../../fora"],
                                  ["retroarch", "--menu\nrm"]])
def test_o_censo_recusa_a_configuracao_que_nao_e_um_comando(ruim, tmp_path) -> None:
    pasta = _fonte_do_lancador(tmp_path, "retroarch", configuracao=ruim)
    bloco = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))["lancador"]
    with pytest.raises(ValueError, match="configuracao"):
        lancador_da_modificacao("retroarch", bloco, pasta)


def test_o_censo_aceita_a_configuracao_em_forma_de_comando(tmp_path) -> None:
    pasta = _fonte_do_lancador(tmp_path, "retroarch")
    bloco = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))["lancador"]
    assert lancador_da_modificacao("retroarch", bloco, pasta).chave == "retroarch"


def test_tem_o_que_ajustar_conta_opcoes_e_nao_conta_o_lancador_sozinho(tmp_path) -> None:
    sem = ler_manifesto(_fonte_do_lancador(tmp_path, "lutris"), exigir_api=False)
    com = ler_manifesto(_fonte_do_lancador(tmp_path, "heroic", opcoes=[
        {"id": "avisar", "rotulo": "Avisar", "tipo": "ligado"}]), exigir_api=False)
    assert not tem_o_que_ajustar(sem) and tem_o_que_ajustar(com)


def _fonte_com_parar_tudo(base: pathlib.Path, mod_id: str, **campos: Any) -> pathlib.Path:
    pasta = _fonte_do_lancador(base, mod_id, **campos)
    arquivo = pasta / "hefesto-mod.json"
    manifesto = json.loads(arquivo.read_text(encoding="utf-8"))
    manifesto["parar_tudo"] = True
    arquivo.write_text(json.dumps(manifesto), encoding="utf-8")
    return pasta


def test_o_parar_tudo_sozinho_conta_como_o_que_ajustar(tmp_path) -> None:
    manifesto = ler_manifesto(_fonte_com_parar_tudo(tmp_path, "lutris", configuracao=None),
                              exigir_api=False)
    assert tem_o_que_ajustar(manifesto)


def _quadro(ctx: Any) -> str:
    blocos = a07._resposta(a07.VIGIA.agora(), ctx.state)["blocos"]
    return "".join(str(v) for v in blocos.values())


def test_o_quadro_do_produto_so_traz_a_engrenagem_de_quem_tem_o_que_abrir(
        lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch"))
    _instalar(ctx, _fonte_do_lancador(tmp_path, "lutris", configuracao=None))
    _instalar(ctx, _fonte_do_lancador(tmp_path, "heroic", configuracao=None, opcoes=[
        {"id": "avisar", "rotulo": "Avisar", "tipo": "ligado"}]))
    _ligar(lar, "retroarch")
    a07.REGISTRO.esquecer()
    quadro = _quadro(ctx)

    def linha(mod: str) -> str:
        i = quadro.index(f'data-modificacao="{mod}"')
        return quadro[i:quadro.index("ext-mais", i)]

    assert "abrir-a-configuracao-do-lancador" in linha("retroarch")
    assert "ext-conf" not in linha("lutris")
    assert 'data-gesto="configurar-modificacao"' in linha("heroic")


def test_a_extensao_com_parar_tudo_e_sem_opcoes_segue_com_a_janela(
        lar, ctx, tmp_path) -> None:
    _instalar(ctx, _fonte_com_parar_tudo(tmp_path, "lutris", configuracao=None))
    _instalar(ctx, _fonte_com_parar_tudo(tmp_path, "retroarch"))
    quadro = _quadro(ctx)

    def linha(mod: str) -> str:
        i = quadro.index(f'data-modificacao="{mod}"')
        return quadro[i:quadro.index("ext-mais", i)]

    for mod in ("lutris", "retroarch"):
        assert 'data-gesto="configurar-modificacao"' in linha(mod)


def _ligar(lar, mod_id: str) -> None:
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
        lar, ctx, tmp_path, monkeypatch) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    saida = a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _ponte_do_servico())
    assert saida["recado"] == "Abri a configuração de Retroarch."
    (chamada,) = _Popen.chamadas
    assert chamada["argv"] == ["/usr/bin/retroarch", "--menu"]
    assert chamada["start_new_session"] is True
    assert chamada["cwd"] == a07._lugares().codigo / "retroarch"


def test_o_clique_numa_extensao_sem_configuracao_recusa_e_nada_abre(
        lar, ctx, tmp_path, monkeypatch) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "lutris", configuracao=None))
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    with pytest.raises(RuntimeError, match="não declara uma configuração"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "lutris"}, _ponte_do_servico())
    assert _Popen.chamadas == []


def test_o_programa_que_nao_existe_recusa_dizendo_qual(
        lar, ctx, tmp_path, monkeypatch) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch", configuracao=["nao-existe-aqui"]))
    _ligar(lar, "retroarch")
    monkeypatch.setattr("shutil.which", lambda nome, **kw: None)
    with pytest.raises(RuntimeError, match="nao-existe-aqui"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _ponte_do_servico())


def test_a_extensao_sem_o_sim_nao_abre_a_configuracao(
        lar, ctx, tmp_path, monkeypatch) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch"))
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    with pytest.raises(RuntimeError, match="espera o «Aceitar e ligar» antes de abrir"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _ponte_do_servico())
    assert _Popen.chamadas == []


def test_o_comando_que_mudou_depois_do_sim_nao_abre(
        lar, ctx, tmp_path, monkeypatch) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    instalado = lar.codigo / "retroarch" / "hefesto-mod.json"
    manifesto = json.loads(instalado.read_text(encoding="utf-8"))
    manifesto["lancador"]["configuracao"] = ["outro", "--tudo"]
    instalado.write_text(json.dumps(manifesto), encoding="utf-8")
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    with pytest.raises(RuntimeError, match="espera o «Aceitar e ligar» antes de abrir"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _ponte_do_servico())
    assert _Popen.chamadas == []


def test_o_gesto_entra_na_lista_dos_que_gravam_e_dos_sem_eco() -> None:
    assert exp.GESTO_DA_CONFIGURACAO_DO_LANCADOR in a07.SEM_ECO
    assert ("07-lancadores.html", exp.GESTO_DA_CONFIGURACAO_DO_LANCADOR) in pacotes.perigosos()


def _linha_do_quadro(ctx: Any, mod: str) -> str:
    a07.REGISTRO.esquecer()
    quadro = _quadro(ctx)
    i = quadro.index(f'data-modificacao="{mod}"')
    return quadro[i:quadro.index("ext-mais", i)]


def _clique_que_recusa(ctx: Any, monkeypatch: Any, frase: str) -> None:
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    with pytest.raises(RuntimeError, match=frase):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _ponte_do_servico())
    assert _Popen.chamadas == []


def _mudar_o_instalado(lar: Any, **campos: Any) -> None:
    instalado = lar.codigo / "retroarch" / "hefesto-mod.json"
    manifesto = json.loads(instalado.read_text(encoding="utf-8"))
    for chave, valor in campos.items():
        if chave == "configuracao":
            manifesto["lancador"][chave] = valor
        else:
            manifesto[chave] = valor
    instalado.write_text(json.dumps(manifesto), encoding="utf-8")


def _mudar_a_entrada(lar: Any, **campos: Any) -> None:
    from hefesto_dualsense4unix.mods.instalador import mudar_o_registro

    def _muda(registro: dict[str, Any]) -> None:
        for chave, valor in campos.items():
            setattr(registro["retroarch"], chave, valor)

    mudar_o_registro(lar, _muda)


def test_a_extensao_desligada_nao_abre_e_fica_sem_a_engrenagem(
        lar, ctx, tmp_path, monkeypatch) -> None:
    from hefesto_dualsense4unix.mods.instalador import desligar

    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    assert "abrir-a-configuracao-do-lancador" in _linha_do_quadro(ctx, "retroarch")
    desligar("retroarch", lugares=lar)
    _clique_que_recusa(ctx, monkeypatch, "Retroarch está desligada")
    assert "ext-conf" not in _linha_do_quadro(ctx, "retroarch")


def test_a_extensao_esperando_o_sim_fica_sem_a_engrenagem(
        lar, ctx, tmp_path, monkeypatch) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch"))
    assert "ext-conf" not in _linha_do_quadro(ctx, "retroarch")
    _ligar(lar, "retroarch")
    _mudar_a_entrada(lar, espera_o_sim=True)
    _clique_que_recusa(ctx, monkeypatch, "espera o «Aceitar e ligar» antes de abrir")
    assert "ext-conf" not in _linha_do_quadro(ctx, "retroarch")


@pytest.mark.parametrize("mudanca", [
    {"permissoes": ["lancador", "rede:local"]},
    {"aviso": "Esta versão apaga a configuração do programa."},
])
def test_o_sim_que_nao_esta_em_dia_nao_abre_e_fica_sem_a_engrenagem(
        mudanca, lar, ctx, tmp_path, monkeypatch) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    _mudar_o_instalado(lar, **mudanca)
    _clique_que_recusa(ctx, monkeypatch, "espera o «Aceitar e ligar» antes de abrir")
    assert "ext-conf" not in _linha_do_quadro(ctx, "retroarch")


def test_o_alcance_que_falta_no_registro_nao_abre(
        lar, ctx, tmp_path, monkeypatch) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    _mudar_a_entrada(lar, alcances_aceitos=[PREFIXO_DO_COMANDO + "retroarch"])
    _clique_que_recusa(ctx, monkeypatch, "espera o «Aceitar e ligar» antes de abrir")


@pytest.mark.parametrize("plantado", [["../fora", "--x"], ["/usr/bin/fora"]])
def test_o_caminho_plantado_depois_do_sim_nao_abre(
        plantado, lar, ctx, tmp_path, monkeypatch) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    _mudar_o_instalado(lar, configuracao=plantado)
    _mudar_a_entrada(lar, alcances_aceitos=[
        PREFIXO_DO_COMANDO + "retroarch", PREFIXO_DO_COMANDO + " ".join(plantado)])
    _clique_que_recusa(ctx, monkeypatch, "aponta para fora da extensão")


def test_o_nome_nu_nunca_e_o_arquivo_da_extensao(
        lar, ctx, tmp_path, monkeypatch) -> None:
    fonte = _fonte_do_lancador(tmp_path, "retroarch")
    (fonte / "retroarch").write_text("#!/bin/sh\n", encoding="utf-8")
    (fonte / "retroarch").chmod(0o755)
    _instalar(ctx, fonte)
    _ligar(lar, "retroarch")
    assert (lar.codigo / "retroarch" / "retroarch").is_file()
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: None)
    with pytest.raises(RuntimeError, match="Não achei o programa de configuração"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _ponte_do_servico())
    assert _Popen.chamadas == []
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _ponte_do_servico())
    assert _Popen.chamadas[-1]["argv"] == ["/usr/bin/retroarch", "--menu"]


def test_o_arquivo_da_extensao_vem_so_pelo_caminho_explicito(
        lar, ctx, tmp_path, monkeypatch) -> None:
    from hefesto_dualsense4unix.mods.manifesto import o_que_a_permissao_deixa

    fonte = _fonte_do_lancador(tmp_path, "retroarch", configuracao=["./bin/conf", "--menu"])
    (fonte / "bin").mkdir()
    (fonte / "bin" / "conf").write_text("#!/bin/sh\n", encoding="utf-8")
    (fonte / "bin" / "fora").symlink_to("/bin/sh")
    _instalar(ctx, fonte)
    manifesto = ler_manifesto(lar.codigo / "retroarch", exigir_api=False)
    frase = o_que_a_permissao_deixa(PREFIXO_DO_COMANDO + "./bin/conf --menu")
    assert "./bin/conf --menu" in frase
    assert PREFIXO_DO_COMANDO + "./bin/conf --menu" in alcances_do_sim(manifesto)
    _ligar(lar, "retroarch")
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _ponte_do_servico())
    assert _Popen.chamadas[-1]["argv"] == [str(lar.codigo / "retroarch" / "bin" / "conf"),
                                          "--menu"]
    _mudar_o_instalado(lar, configuracao=["./bin/fora"])
    _mudar_a_entrada(lar, alcances_aceitos=[
        PREFIXO_DO_COMANDO + "retroarch", PREFIXO_DO_COMANDO + "./bin/fora"])
    _Popen.chamadas = []
    with pytest.raises(RuntimeError, match="Não achei o programa de configuração"):
        a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _ponte_do_servico())
    assert _Popen.chamadas == []


def test_o_programa_de_configuracao_roda_com_o_ambiente_minimo(
        lar, ctx, tmp_path, monkeypatch) -> None:
    _instalar(ctx, _fonte_do_lancador(tmp_path, "retroarch"))
    _ligar(lar, "retroarch")
    monkeypatch.setenv("LD_PRELOAD", "/tmp/injeta.so")
    monkeypatch.setenv("PYTHONPATH", "/em/outra/arvore")
    monkeypatch.setenv("DISPLAY", ":9")
    monkeypatch.setenv("PATH", "relativo::/usr/bin")
    _Popen.chamadas = []
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    monkeypatch.setattr("shutil.which", lambda nome, **kw: f"/usr/bin/{nome}")
    a07.abrir_a_configuracao_do_lancador(ctx, {"v": "retroarch"}, _ponte_do_servico())
    ambiente = _Popen.chamadas[-1]["env"]
    assert "LD_PRELOAD" not in ambiente and "PYTHONPATH" not in ambiente
    assert ambiente["DISPLAY"] == ":9" and ambiente["PATH"] == "/usr/bin"


class _SeletorDoNome:
    def __init__(self, escolha: str | None) -> None:
        self.escolha = escolha
        self.pedidos: list[str] = []
        self.chamadas: list[dict[str, Any]] = []

    def escolher_arquivo(self, titulo: str, padrao: str = "*", **extra: Any) -> str | None:
        self.pedidos.append(titulo)
        return self.escolha

    def machine_declare(self, maquina: dict[str, Any]) -> tuple[bool, None]:
        self.chamadas.append(maquina)
        return True, None


def _lar(monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / ".local/share"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "usr/share"))
    monkeypatch.setattr(pathlib.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(a07, "_PARA_QUEM", "")


def _procurar(ctx: Any, p: _SeletorDoNome, forma: dict[str, str]) -> Any:
    return a07.procurar_o_arquivo(
        ctx, {"gesto": desenho.PROCURAR_O_ARQUIVO, "forma": forma}, p)


@pytest.mark.parametrize("forma", [{}, {desenho.NOVO_ROTULO: ""}, {desenho.NOVO_ROTULO: "   "},
                                   {desenho.NOVO_ROTULO: "···"}])
def test_sem_o_nome_o_seletor_nao_abre(
        ctx: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path,
        forma: dict[str, str]) -> None:
    _lar(monkeypatch, tmp_path)
    p = _SeletorDoNome(str(tmp_path / "x.desktop"))
    with pytest.raises(a07.RecusaNoCampoError) as caiu:
        _procurar(ctx, p, forma)
    assert p.pedidos == []
    assert p.chamadas == []
    assert caiu.value.campo == desenho.NOVO_ROTULO
    assert str(caiu.value) == a07.NOME_ANTES_DO_ARQUIVO == (
        "Diga como ele se chama antes de escolher o arquivo")


def test_com_o_nome_dito_o_seletor_abre_como_sempre(
        ctx: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
    _lar(monkeypatch, tmp_path)
    p = _SeletorDoNome(None)
    assert _procurar(ctx, p, {desenho.NOVO_ROTULO: "Ryujinx"}) is None
    assert len(p.pedidos) == 1


def test_o_botao_de_um_cartao_ja_diz_o_nome_e_o_seletor_abre(
        ctx: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
    _lar(monkeypatch, tmp_path)
    p = _SeletorDoNome(None)
    a07.adicionar_lancador(ctx, {"gesto": desenho.ADICIONAR, "v": "heroic"}, p)
    assert _procurar(ctx, p, {}) is None
    assert len(p.pedidos) == 1


def _piloto() -> Any:
    piloto = object.__new__(_hv().Piloto)
    piloto._pintada = "algo"
    piloto.pagina = "07-lancadores.html"
    piloto.js_pedidos = []
    piloto._js = piloto.js_pedidos.append
    return piloto


def test_o_piloto_leva_o_foco_ao_campo_da_recusa_que_aponta_um_e_cala_a_frase(
        capsys: pytest.CaptureFixture[str]) -> None:
    piloto = _piloto()
    _hv().a_recusa_volta(piloto, "07-lancadores.html", "procurar-o-arquivo", "",
                      a07.RecusaNoCampoError(a07.NOME_ANTES_DO_ARQUIVO, desenho.NOVO_ROTULO))
    (js,) = piloto.js_pedidos
    assert "focoNoCampo" in js and desenho.NOVO_ROTULO in js
    assert a07.NOME_ANTES_DO_ARQUIVO not in js
    assert a07.NOME_ANTES_DO_ARQUIVO in capsys.readouterr().err


def test_a_recusa_comum_segue_so_pelo_botao() -> None:
    piloto = _piloto()
    _hv().a_recusa_volta(piloto, "07-lancadores.html", "adicionar-lancador", "",
                      ValueError("Diga como ele se chama — é o nome."))
    assert piloto.js_pedidos == []


def _a_funcao_da_pagina() -> str:
    achou = re.search(r"window\.__hef\.focoNoCampo = function.*?\n  \};", _hv().BOOTSTRAP, re.S)
    assert achou
    return achou.group(0)


def test_a_pagina_foca_o_campo_sem_frase_na_dica_e_o_solta_ao_digitar() -> None:
    from gi.repository import GLib, Gtk, WebKit2

    campo = (INTERFACE / "experimental" / "novo-lancador.html").read_text(encoding="utf-8")
    html = f"<!doctype html><html><body>{campo}</body></html>"
    view = WebKit2.WebView()
    janela = Gtk.OffscreenWindow()
    janela.add(view)
    janela.set_default_size(900, 700)
    janela.show_all()
    carregou: list[bool] = []
    view.connect("load-changed",
                 lambda _v, ev: carregou.append(ev == WebKit2.LoadEvent.FINISHED))
    view.load_html(html, "file:///")
    contexto = GLib.MainContext.default()

    def bombear(ate: Any, prazo: float = 10.0) -> bool:
        import time

        fim = time.monotonic() + prazo
        while not ate() and time.monotonic() < fim:
            contexto.iteration(False)
            time.sleep(0.005)
        return bool(ate())

    assert bombear(lambda: True in carregou)

    def rodar(script: str) -> str:
        saida: list[str] = []
        view.run_javascript(
            script, None,
            lambda v, r: saida.append(v.run_javascript_finish(r).get_js_value().to_string()))
        assert bombear(lambda: bool(saida))
        return saida[0]

    rodar("window.__hef = {};" + _a_funcao_da_pagina() + ";'pronto'")
    achou = rodar(f"String(window.__hef.focoNoCampo({desenho.NOVO_ROTULO!r}))")
    assert achou == "1"
    leitura = rodar("JSON.stringify({foco: document.activeElement.dataset.linha,"
                    " invalido: document.activeElement.getAttribute('aria-invalid'),"
                    " dica: document.activeElement.getAttribute('data-dica')})")
    esperado = f'{{"foco":"{desenho.NOVO_ROTULO}","invalido":"true","dica":null}}'
    assert leitura == esperado
    rodar("String(document.activeElement.dispatchEvent(new Event('input', {bubbles: true})))")
    leitura = rodar("JSON.stringify({invalido: document.activeElement.hasAttribute("
                    "'aria-invalid'), dica: document.activeElement.hasAttribute('data-dica')})")
    assert leitura == '{"invalido":false,"dica":false}'
    assert rodar("String(window.__hef.focoNoCampo('nao-existe'))") == "0"
