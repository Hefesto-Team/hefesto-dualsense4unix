from __future__ import annotations

import contextlib
import json
import pathlib
import re
import shutil
import socket
import tempfile
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest
from pydantic import ValidationError

from hefesto_dualsense4unix.app import ipc_bridge
from hefesto_dualsense4unix.cli import ipc_client
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.interface.pacotes import ponte
from hefesto_dualsense4unix.mods import porta as modulo_da_porta
from hefesto_dualsense4unix.mods.manifesto import Acao, AcoesDosAparelhos, Opcao
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import ctx, lar  # noqa: F401
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    _Ponte,
    janela,
)

SITUACAO = "situacao"
OPCAO = "opcao"
PADRAO = "padrao"
ACOES = "acoes"
ID_DO_CORACAO = "coracao"
VEREDITO = {"controles": [{"uniq": "aa:bb:cc:00:00:91", "nome": "Cosmic Red", "tocou": True,
                           "motivo": None}]}


@pytest.fixture
def curto() -> Iterator[pathlib.Path]:
    pasta = pathlib.Path(tempfile.mkdtemp(prefix="jm"))
    try:
        yield pasta
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


class _ServicoLento:
    def __init__(self, caminho: pathlib.Path, atraso: float) -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(str(caminho))
        self.sock.listen(4)
        self.atraso = atraso
        self.vivo = True
        self.fio = threading.Thread(target=self._atender, daemon=True)
        self.fio.start()

    def _atender(self) -> None:
        self.sock.settimeout(0.2)
        while self.vivo:
            try:
                con, _ = self.sock.accept()
            except (TimeoutError, OSError):
                continue
            with con:
                arquivo = con.makefile("rb")
                linha = arquivo.readline()
                if not linha:
                    continue
                pedido = json.loads(linha)
                time.sleep(self.atraso)
                corpo = {"enviada": True, "respondeu": True, "resposta": VEREDITO}
                resposta = {"jsonrpc": "2.0", "id": pedido["id"], "result": corpo}
                with contextlib.suppress(OSError):
                    con.sendall(json.dumps(resposta).encode() + b"\n")

    def fechar(self) -> None:
        self.vivo = False
        self.fio.join(2)
        self.sock.close()


def _com_o_servico(curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
                   atraso: float) -> tuple[bool, str | None, Any]:
    caminho = curto / "s"
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: caminho)
    servico = _ServicoLento(caminho, atraso)
    try:
        return ponte.chamar_com_o_corpo("mods.acao", mod="imersao", acao="testar_golpe")
    finally:
        servico.fechar()


def test_o_teto_do_mods_acao_cobre_o_prazo_da_resposta_lido_da_porta(
        monkeypatch: pytest.MonkeyPatch) -> None:
    assert ipc_bridge.teto("mods.acao") > modulo_da_porta.PRAZO_DA_RESPOSTA_S
    monkeypatch.setattr(modulo_da_porta, "PRAZO_DA_RESPOSTA_S", 3.0)
    assert ipc_bridge.teto("mods.acao") == 3.0 + ipc_bridge.FOLGA_DA_RESPOSTA_DA_EXTENSAO_S
    assert ipc_bridge.teto("mods.agora") == ipc_bridge.TETO_PADRAO_S


def test_a_extensao_que_responde_em_0_6_s_chega_a_janela(
        curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ok, motivo, corpo = _com_o_servico(curto, monkeypatch, 0.6)
    assert ok and motivo is None
    assert corpo == {"enviada": True, "respondeu": True, "resposta": VEREDITO}


PILULA = re.compile(r'<span class="est est-(\w+) fx-pilula"( data-situacao="(\w+)")?[^>]*><i></i>'
                    r'([^<]+)</span>')


def _faixa(situacao: dict[str, Any] | None, **estado: Any) -> str:
    base: dict[str, Any] = {"ligado": True, **estado}
    if situacao is not None:
        base[SITUACAO] = situacao
    return exp.faixa_html(["controle", "linhas"], base)


def test_a_faixa_diz_tocando_calado_com_o_motivo_ou_esperando() -> None:
    motivo = "No Modo Nativo o jogo fala direto com o controle"
    calado = _faixa({"estado": "calado", "frase": motivo},
                    linhas=[{"rotulo": "Sentem", "valor": "Cosmic Red"}])
    pilula = PILULA.search(calado)
    assert pilula and pilula.group(1, 3, 4) == ("laranja", "calado", "Calado")
    assert '<div class="fx-l1">No Modo Nativo o jogo fala direto com o controle</div>' in calado
    assert '<span class="fx-par"><span>Sentem</span>Cosmic Red</span>' in calado
    tocando = PILULA.search(_faixa({"estado": "tocando", "frase": "Ficticio07"}))
    assert tocando and tocando.group(1, 4) == ("verde", "Tocando")
    esperando = _faixa({"estado": "esperando", "frase": None})
    assert PILULA.search(esperando).group(4) == "Esperando um jogo"  # type: ignore[union-attr]
    assert "fx-l1" not in esperando
    assert PILULA.search(_faixa(None)).group(4) == "Ligada"  # type: ignore[union-attr]
    parada = exp.faixa_html(["controle", "linhas"], {"ligado": False,
                                                     SITUACAO: {"estado": "tocando"}})
    assert "Tocando" not in parada and "Parada" in parada
    assert "vermelho" not in calado


def test_a_faixa_mostra_as_tres_ultimas_escritas_com_o_canal_e_ha_quanto_tempo() -> None:
    estado = {"ligado": True, "ao_vivo": {
        "controles": [{"jogador": 1, "cor": "white"}, {"jogador": 2, "cor": "cosmic-red"}],
        "escritas": [{"canal": "haptica", "controle": 0, "ha_ms": 200},
                     {"canal": "luz", "controle": 1, "ha_ms": 2400},
                     {"canal": "vibracao", "controle": 1, "ha_ms": 900},
                     {"canal": "som", "controle": 0, "ha_ms": 5000, "todos": True},
                     {"canal": "inventado", "controle": 0, "ha_ms": 10}]}}
    html = exp.faixa_html(["controle", "linhas"], estado)
    itens = re.findall(r'<span class="fx-ev[^"]*"><b>([^<]+)</b>([^<]+)<i>([^<]+)</i>', html)
    assert [(c, q) for c, _n, q in itens] == [("Vibração fina", "Agora"), ("Motores", "Agora"),
                                              ("Barra de luz", "2 s")]
    assert len(itens) == exp.ULTIMAS_DA_FAIXA
    assert "fx-feed" not in exp.faixa_html(["linhas"], estado), "sem o controle, sem as escritas"


def test_a_janela_sem_coluna_tem_a_faixa_no_alto_e_a_do_nivel_segue_com_a_coluna() -> None:
    estado = {"ligado": True, SITUACAO: {"estado": "tocando", "frase": "Ficticio07"}}
    sem = exp.modificacao_miolo_html("Modo imersão", [], mod="imersao",
                                     agora=("controle", "linhas"), estado=estado)
    assert '<div class="ja-faixa-estado" id="mod-agora">' in sem and "com-estado" in sem
    assert 'class="ja-agora"' not in sem and "Nível" not in sem
    com = exp.modificacao_miolo_html("Toque", [], mod="toque", agora=("nivel", "linhas"),
                                     estado={"ligado": True, "nivel": 4})
    assert 'class="ja-agora" id="mod-agora"' in com and "ja-faixa-estado" not in com


def test_o_veredito_fala_pela_cor_do_plastico_e_nunca_pelo_uniq() -> None:
    uniq = "aa:bb:cc:00:00:92"
    assert exp.veredito_da_resposta(VEREDITO) == exp.Veredito("Tocou no Cosmic Red.", True)
    misto = exp.veredito_da_resposta({"controles": [
        {"uniq": uniq, "nome": "White", "tocou": True, "motivo": None},
        {"uniq": uniq, "nome": "Starlight Blue", "tocou": False,
         "motivo": "o controle está desligado na extensão"}]})
    assert misto == exp.Veredito("Tocou no White. Não tocou no Starlight Blue: o controle está "
                                 "desligado na extensão.", False)
    sem_nome = exp.veredito_da_resposta({"controles": [{"uniq": uniq, "tocou": False}]})
    assert sem_nome is not None and uniq not in sem_nome.frase
    assert sem_nome.frase == f"Não tocou no {exp.NOME_SEM_PLASTICO}."
    assert exp.veredito_da_resposta({"controles": []}) == exp.Veredito(
        exp.NENHUM_CONTROLE_SENTE, False)
    assert exp.veredito_da_resposta("tocou") is None
    assert 'class="mj-veredito nao"' in exp.veredito_html(misto)


CORACAO = exp.OpcaoDaJanela("imersao", ID_DO_CORACAO, "Coração", "ligado", True, grupo="Efeitos",
                            cartao="Coração", marca="Terror")
GOLPE = exp.OpcaoDaJanela("imersao", "golpe", "Golpe com lado", "ligado", True, grupo="Efeitos",
                          cartao="Golpe com lado")
TESTAR = (exp.AcaoDaJanela("testar_coracao", "Testar", "Efeitos", "testar", "Coração"),
          exp.AcaoDaJanela("ver", "Ver a tela", "Efeitos"))


def test_o_testar_mora_no_pe_do_cartao_e_a_marca_no_titulo() -> None:
    vereditos = {"testar_coracao": exp.Veredito("Tocou no Cosmic Red.", True)}
    html = exp.modificacao_miolo_html("Modo imersão", [CORACAO, GOLPE], mod="imersao",
                                      acoes=TESTAR, abas=("Efeitos",), vereditos=vereditos)
    pe = re.search(r'<div class="mj-ct-pe" id="mod-acoes-c-coracao">(.*?)</div></div>', html)
    assert pe and 'data-v="imersao:testar_coracao"' in pe.group(1)
    assert '<span class="mj-veredito ok"' in pe.group(1) and "Tocou no Cosmic Red." in pe.group(1)
    assert html.count('data-v="imersao:testar_coracao"') == 1, "o Testar repetido na barra"
    assert 'data-v="imersao:ver"' in html
    assert html.count('<span class="mj-marca">Terror</span>') == 1
    assert "mod-acoes-c-golpe-com-lado" not in html
    assert exp.acoes_por_aba([CORACAO], TESTAR, None, abas=("Efeitos",)) == {0: (TESTAR[1],)}
    assert exp.id_do_cartao("Impacto nos gatilhos") == "mod-acoes-c-impacto-nos-gatilhos"


def test_cada_sentido_mostra_o_medidor_do_que_le_e_o_que_nao_le_diz_por_que() -> None:
    estado = {"ligado": True, "leituras": [
        {OPCAO: "som", "nivel": 65, "frase": None, "cego": False},
        {OPCAO: "parado", "nivel": None, "frase": "Este ajuste não usa", "cego": True}]}
    opcoes = [exp.OpcaoDaJanela("imersao", i, r, "ligado", True, grupo="Sentir",
                                cartao="O que ele escuta")
              for i, r in (("som", "Som"), ("parado", "Parado"), ("golpe", "Golpe"))]
    html = exp.modificacao_miolo_html("Modo imersão", opcoes, mod="imersao", estado=estado,
                                      agora=("controle", "linhas"), abas=("Sentir",))
    som = re.search(r'<span class="mj-leitura" id="mod-leitura-som">(.*?)</span></span>', html)
    assert som and 'role="meter"' in som.group(1) and 'aria-valuenow="65"' in som.group(1)
    assert 'id="mod-leitura-parado"><span class="mj-lt-frase cego">Este ajuste não usa' in html
    assert "mod-leitura-golpe" not in html
    assert 'aria-valuenow="0"' in exp.leitura_html({"nivel": 80, "cego": True})
    assert exp.leitura_html(None) == ""


def test_so_a_leitura_de_uma_opcao_do_manifesto_vira_seletor_do_tique() -> None:
    from types import SimpleNamespace

    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores
    manifesto = SimpleNamespace(opcoes=[SimpleNamespace(id="som", tipo="ligado", canal=None)])
    estado = {"ligado": True, "leituras": [{OPCAO: "som", "nivel": 10},
                                           {OPCAO: "fora_do_manifesto", "nivel": 20}]}
    blocos = a07_lancadores._blocos_dos_sentidos(manifesto, estado)
    assert list(blocos) == ["#mod-leitura-som"]


def test_a_trilha_do_canal_nao_veste_a_classe_do_controle_livre() -> None:
    html = exp.trilha_html([0.0, 1.0])
    assert html.count("<b") == exp.PONTOS_DA_TRILHA
    assert html.endswith('<b class="chegou" style="height:100%"></b>')
    assert 'class="vivo"' not in html and "#mod-janela .vivo {" in exp.CSS


def test_a_porta_aceita_a_situacao_e_as_leituras_e_recusa_o_torto() -> None:
    aceito = modulo_da_porta.estado_dos_acessorios("imersao", {
        "ligado": True, SITUACAO: {"estado": "calado", "frase": " A intensidade está em zero "},
        "leituras": [{OPCAO: "sentido_som", "nivel": 40}]})
    assert aceito[SITUACAO] == {"estado": "calado", "frase": "A intensidade está em zero"}
    assert aceito["leituras"] == [{OPCAO: "sentido_som", "nivel": 40, "frase": None,
                                   "cego": False}]
    for torto in ({SITUACAO: {"estado": "vermelho"}}, {SITUACAO: "tocando"},
                  {SITUACAO: {"estado": "calado", "frase": "x" * 121}},
                  {"leituras": [{OPCAO: "som", "nivel": 101}]},
                  {"leituras": [{OPCAO: "som", "nivel": True}]},
                  {"leituras": [{OPCAO: "", "nivel": 1}]}, {"leituras": "som"},
                  {"leituras": [{OPCAO: 'som"],#mod-janela [x', "nivel": 1}]},
                  {"leituras": [{OPCAO: "Som de fora", "nivel": 1}]}):
        with pytest.raises(modulo_da_porta.RecusaError):
            modulo_da_porta.estado_dos_acessorios("imersao", {"ligado": True, **torto})


def test_o_manifesto_aceita_o_cartao_da_acao_e_a_marca_da_opcao() -> None:
    assert Acao(id="testar_coracao", rotulo="Testar", grupo="Efeitos", cartao="Coração").cartao \
        == "Coração"
    marca = Opcao.model_validate({"id": ID_DO_CORACAO, "rotulo": "Coração", "tipo": "ligado",
                                  PADRAO: True, "marca": "Terror"})
    assert marca.marca == "Terror"
    with pytest.raises(ValidationError):
        Opcao.model_validate({"id": ID_DO_CORACAO, "rotulo": "Coração", "tipo": "ligado",
                              PADRAO: True, "marca": "x" * 13})
    with pytest.raises(ValidationError, match="não declara grupo nem cartao"):
        AcoesDosAparelhos.model_validate({ACOES: [{"id": "ligar", "rotulo": "Ligar",
                                                     "cartao": "Coração"}]})


class _PonteQueResponde(_Ponte):
    def __init__(self, corpo: dict[str, Any]) -> None:
        super().__init__({"ligado": True, SITUACAO: {"estado": "tocando", "frase": "Ficticio07"},
                          "serie": 1})
        self.corpo = corpo

    def chamar_com_o_corpo(self, metodo: str, **params: Any) -> tuple[bool, str | None, Any]:
        self.chamadas.append((metodo, params))
        return True, None, self.corpo


@pytest.mark.parametrize("corpo, frase", [
    ({"enviada": True, "respondeu": True, "resposta": VEREDITO}, "Tocou no Cosmic Red."),
    ({"enviada": True, "respondeu": False}, exp.SEM_RESPOSTA_A_TEMPO)])
def test_o_clique_no_testar_poe_o_veredito_no_cartao(janela: Any, ctx: Any,
                                                     corpo: dict[str, Any], frase: str) -> None:
    a07, instalar, abrir = janela
    instalar(agora=["controle", "linhas"], abas=["Efeitos"],
             opcoes=[{"id": ID_DO_CORACAO, "rotulo": "Coração", "tipo": "ligado", PADRAO: True,
                      "grupo": "Efeitos", "cartao": "Coração", "marca": "Terror"}],
             acoes=[{"id": "testar_coracao", "rotulo": "Testar", "grupo": "Efeitos",
                     "icone": "testar", "cartao": "Coração"}])
    p = _PonteQueResponde(corpo)
    abrir(p)
    a07.acao_da_modificacao(ctx, {"v": "toque:testar_coracao"}, p)
    assert [x for m, x in p.chamadas if m == "mods.acao"] == [
        {"mod": "toque", "acao": "testar_coracao"}]
    a07._AGORA.ler("toque", p)
    tique = a07._com_os_aparelhos({"blocos": {}})["blocos"]
    assert frase in tique["#mod-acoes-c-coracao"], "o veredito não chegou ao cartão no tique"
    html = a07._MEXIDA.html_mod
    pe = re.search(r'id="mod-acoes-c-coracao">(.*?)</div>', html, re.S)
    assert pe and frase in pe.group(1), "a janela redesenhada não tem o veredito no cartão"
    assert "aa:bb:cc" not in html + "".join(tique.values())
    assert '<div class="ja-faixa-estado" id="mod-agora">' in html and "Ficticio07" in html


SENTIDOS = [exp.OpcaoDaJanela("imersao", i, r, "ligado", True, grupo="Sentir",
                              cartao="O que ele escuta") for i, r in (("som", "Som"),
                                                                       ("parado", "Parado"))]


def test_o_cartao_de_chaves_com_botao_nao_vira_a_fileira_e_o_botao_fica() -> None:
    ver = (exp.AcaoDaJanela("ver_a_tela", "Ver a tela", "Sentir", "ligar", "O que ele escuta"),)
    for estado in (None, {"ligado": False}):
        html = exp.modificacao_miolo_html("Modo imersão", SENTIDOS, mod="imersao", estado=estado,
                                          agora=("controle", "linhas"), acoes=ver,
                                          abas=("Sentir",), chave=True)
        assert html.count('data-v="imersao:ver_a_tela"') == 1, "o botão do cartão sumiu"
        assert 'id="mod-acoes-c-o-que-ele-escuta"' in html and "mj-fileira" not in html
    solta = (exp.AcaoDaJanela("ver_a_tela", "Ver a tela", "Sentir"),)
    sem_botao = exp.modificacao_miolo_html("Modo imersão", SENTIDOS, mod="imersao", estado=None,
                                           agora=("controle", "linhas"), acoes=solta,
                                           abas=("Sentir",), chave=True)
    assert "mj-fileira" in sem_botao and 'data-v="imersao:ver_a_tela"' in sem_botao


def test_a_resposta_fora_da_forma_do_veredito_nao_diz_que_a_extensao_calou(
        janela: Any, ctx: Any) -> None:
    a07, instalar, abrir = janela
    instalar(agora=["controle", "linhas"], abas=["Efeitos"],
             opcoes=[{"id": ID_DO_CORACAO, "rotulo": "Coração", "tipo": "ligado", PADRAO: True,
                      "grupo": "Efeitos", "cartao": "Coração"}],
             acoes=[{"id": "testar_coracao", "rotulo": "Testar", "grupo": "Efeitos",
                     "icone": "testar", "responde": True, "cartao": "Coração"}])
    p = _PonteQueResponde({"enviada": True, "respondeu": True, "resposta": VEREDITO})
    abrir(p)
    a07.acao_da_modificacao(ctx, {"v": "toque:testar_coracao"}, p)
    assert "Tocou no Cosmic Red." in a07._MEXIDA.html_mod
    p.corpo = {"enviada": True, "respondeu": True, "resposta": {"feito": True}}
    a07.acao_da_modificacao(ctx, {"v": "toque:testar_coracao"}, p)
    html = a07._MEXIDA.html_mod
    assert exp.SEM_RESPOSTA_A_TEMPO not in html and "Tocou no Cosmic Red." not in html


def test_calada_a_faixa_nao_mostra_as_escritas_e_esperando_mostra_o_que_o_testar_tocou() -> None:
    ao_vivo = {"controles": [{"jogador": 1, "cor": "white"}],
               "escritas": [{"canal": "haptica", "controle": 0, "ha_ms": 200}]}
    lembradas = [exp.Ultima("haptica", "White", 100)]
    for situacao, mostra in (("tocando", True), ("calado", False), ("esperando", True),
                             (None, True)):
        base: dict[str, Any] = {"ligado": True, "ao_vivo": ao_vivo}
        if situacao is not None:
            base[SITUACAO] = {"estado": situacao, "frase": None}
        for ultimas in (None, lembradas):
            html = exp.faixa_html(["controle", "linhas"], base, ultimas=ultimas)
            assert ("fx-feed" in html) is mostra, (situacao, ultimas)


VISTAS_DA_SENTIR = {"1918": (1918, 840), "1212": (1212, 810), "950": (950, 810),
                    "950-zoom": (950, 810)}
DESENHADAS = ("#ff79c6", "#bd93f9", "#50fa7b", "#f1c97a", 'fill="#f8f8f2"')
SENTE_DO_MOLDE = (("canal_haptica", "Vibração fina", "haptica"), ("canal_motor", "Motores", "vibracao"),
                  ("canal_gatilho", "Gatilhos", "gatilho"), ("canal_luz", "Barra de luz", "luz"),
                  ("canal_leds", "Luzes de jogador", "leds"), ("canal_som", "Alto-falante", "som"))
ESCUTA_DO_MOLDE = (("sentido_som", "Som do jogo", "som"),
                   ("sentido_vibracao", "Vibração do jogo", "vibracao"),
                   ("sentido_microfone", "Microfone", "microfone"),
                   ("sentido_parado", "Controle parado", "mira"),
                   ("sentido_golpe", "Golpe no gatilho", "gatilho"))
SENTIR_MEDIDA = r"""(function(){
  const j = document.getElementById('mod-janela'), mk = j && j.querySelector('.mk');
  if (!mk) { return JSON.stringify({painel: false}); }
  const cx = mk.getBoundingClientRect(), tela = mk.parentElement, jr = j.getBoundingClientRect();
  const todos = Array.from(mk.querySelectorAll('*')).filter(e => !(e instanceof SVGElement));
  const estoura = todos.filter(e => (e.children.length && getComputedStyle(e).overflow !== 'visible'
      && (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1))
      || (e.matches('.mk-op, .mj-fc, .mk-nome, .mk-tit, .mk-par > span, .btn')
          && e.scrollWidth > e.clientWidth + 1))
    .map(e => e.className + ' ' + e.textContent.trim().slice(0, 20) + ' ' + e.scrollWidth + '>' + e.clientWidth);
  const sai = todos.filter(e => { const r = e.getBoundingClientRect();
      return r.width && (r.right > cx.right + 1 || r.bottom > cx.bottom + 1 || r.left < cx.left - 1); })
    .map(e => { const r = e.getBoundingClientRect();
      return e.className + ' ' + e.textContent.trim().slice(0, 20) + ' ' + [r.left, r.right, r.bottom, cx.left, cx.right, cx.bottom].map(Math.round); });
  const vermelho = todos.filter(e => !e.matches('.tira-luz') && ['color', 'backgroundColor', 'borderTopColor'].some(p => {
      const m = getComputedStyle(e)[p].match(/\d+/g) || [];
      return m.length >= 3 && +m[0] > 200 && +m[1] < 90 && +m[2] < 90; })).map(e => e.className);
  const acesa = f => DESENHADAS.some(c => f.innerHTML.includes(c)) || !!f.querySelector('.acesa');
  const vibra = mk.querySelector('.mk-q-escuta .mk-cab .mk-vibra');
  const blocos = Array.from(mk.querySelectorAll(':scope > .mk-bloco')).map(e => e.getBoundingClientRect());
  return JSON.stringify({
    painel: true, blocos: blocos.map(r => [r.top, r.width]), estoura: estoura, sai: sai, vermelho: vermelho,
    rola: tela.scrollHeight > tela.clientHeight + 1, janela_cabe: jr.bottom <= innerHeight && jr.right <= innerWidth,
    pilulas: Array.from(mk.querySelectorAll('.mk-q-sente > .mj-fc')).map(e => e.textContent),
    quadros: Array.from(mk.querySelectorAll('.mk-grade-sente > .mk-q')).map(q => {
      const r = q.getBoundingClientRect();
      return {pilulas: Array.from(q.querySelectorAll(':scope > .mj-fc')).map(e => e.textContent),
              caixa: [r.left, r.top, r.right, r.bottom]}; }),
    luzes: Array.from(mk.querySelectorAll('.mk-q-luz .mk-luzes > .aceso')).map(a => ({
      tiras: a.querySelectorAll(':scope > .tira-luz').length,
      lampadas: a.querySelectorAll('.luzinhas > i').length,
      acesas: a.querySelectorAll('.luzinhas > i.on').length,
      tinta: Array.from(a.querySelectorAll(':scope > .tira-luz')).map(t => t.style.background)})),
    chaves: Array.from(mk.querySelectorAll('.mk-q-escuta .mk-cab > .nj-tog')).length,
    acesas: Array.from(mk.querySelectorAll('.mk-fig')).map(acesa),
    tem_rolagem: Array.from(mk.querySelectorAll('.mk-fig, .mk-luzes')).filter(e => e.scrollHeight > e.clientHeight + 1).length,
    faixa: Array.from(mk.querySelectorAll('.mk-jogo > .mk-par > span:first-child')).map(e => e.textContent),
    acoes: Array.from(mk.querySelectorAll('.mk-jogo .mk-acoes button')).map(e => e.textContent.trim()),
    vibra: vibra && {dono: vibra.closest('.mk-q').querySelector('.mk-nome').textContent,
                     raio: parseFloat(getComputedStyle(vibra).borderTopLeftRadius),
                     borda: parseFloat(getComputedStyle(vibra).borderTopWidth),
                     gestos: Array.from(vibra.querySelectorAll('button')).map(b => b.dataset.gesto + '=' + b.dataset.v),
                     acesos: Array.from(vibra.querySelectorAll('.mk-op.on')).map(b => b.textContent)},
    infinitas: document.getAnimations().filter(a => a.effect && a.effect.getComputedTiming().iterations === Infinity
      && mk.contains(a.effect.target)).length
  });
})()""".replace("DESENHADAS", json.dumps(list(DESENHADAS)))


def _parado(estado: dict[str, Any]) -> dict[str, Any]:
    return {**estado, "situacao": {"estado": "esperando", "frase": None},
            "leituras": [{OPCAO: x[OPCAO], **({"nivel": 0} if "nivel" in x else {})}
                         for x in estado["leituras"]],
            "ao_vivo": {**estado["ao_vivo"], "escritas": []}}


@pytest.fixture(scope="module")
def sentir_no_webkit(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    from hefesto_dualsense4unix.interface import janela_do_imersao as ji
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.folha_da_casa import tamanho_que_cabe
    from tests.unit.apoio_a_conexoes_cabe_na_tela import _no_webkit

    if not onde.pagina("07-lancadores.html").exists():
        pytest.skip("a 07 não foi gerada")
    pasta = tmp_path_factory.mktemp("sentir")
    (pasta / "assets").symlink_to(onde.pagina("07-lancadores.html").parents[1] / "assets")
    (pasta / "paginas").mkdir()
    original, lidos = ji.mesa, {}
    try:
        for nome, mesa in (("jogando", original), ("parado", lambda n=4: _parado(original(n)))):
            ji.mesa = mesa
            pagina = pasta / "paginas" / f"{nome}.html"
            pagina.write_text(ji.pagina("Sentir"), encoding="utf-8")
            for rotulo, (largura, altura) in VISTAS_DA_SENTIR.items():
                zoom = tamanho_que_cabe(100, largura, altura) if rotulo.endswith("zoom") else 100
                vista = (largura * 100 // zoom, altura * 100 // zoom)
                lidos[nome, rotulo] = _no_webkit(pagina, vista, [SENTIR_MEDIDA])[-1]
    finally:
        ji.mesa = original
    return lidos


@pytest.mark.parametrize("cena", [(n, v) for n in ("jogando", "parado") for v in VISTAS_DA_SENTIR],
                         ids=lambda c: "-".join(c))
def test_a_sentir_segue_o_desenho_escolhido_e_cabe_sem_rolar(sentir_no_webkit: dict,
                                                              cena: tuple[str, str]) -> None:
    lido = sentir_no_webkit[cena]
    assert lido["painel"], "a aba Sentir não virou o painel de peças"
    assert not lido["estoura"] and not lido["sai"], (lido["estoura"], lido["sai"])
    assert not lido["rola"] and lido["janela_cabe"]
    assert not lido["vermelho"] and lido["infinitas"] == 0
    assert lido["pilulas"] == [r for _i, r, _c in SENTE_DO_MOLDE] and lido["chaves"] == 5
    quadros = lido["quadros"]
    assert [q["pilulas"] for q in quadros] == [["Vibração fina"], ["Motores"], ["Gatilhos"],
                                               ["Barra de luz", "Luzes de jogador"],
                                               ["Alto-falante"]], quadros
    cima, baixo = quadros[:3], quadros[3:]
    assert len({round(q["caixa"][1]) for q in cima}) == 1 and len({round(q["caixa"][1]) for q in baixo}) == 1
    assert abs(cima[0]["caixa"][0] - baixo[0]["caixa"][0]) < 1 and abs(cima[-1]["caixa"][2] - baixo[-1]["caixa"][2]) < 1
    luz, falante = baixo
    assert luz["caixa"][2] - luz["caixa"][0] > 1.5 * (falante["caixa"][2] - falante["caixa"][0]), baixo
    assert len(lido["luzes"]) == 4 and all(a["tiras"] == 2 and a["lampadas"] == 5 for a in lido["luzes"])
    assert lido["tem_rolagem"] == 0
    (alto, largo), (alto2, largo2) = lido["blocos"]
    assert alto == alto2 and abs(largo - largo2) < 1, lido["blocos"]
    assert lido["faixa"][:3] == ["Ajuste", "Estilo", "Intensidade"]
    assert lido["acoes"] == ["Ver a tela", "Parar de ver"]
    vibra = lido["vibra"]
    assert vibra["dono"] == "Som do jogo" and vibra["raio"] > 0 and vibra["borda"] > 0
    assert vibra["gestos"] == [f"{exp.GESTO_DO_VIBRA_COM}=imersao:so_efeitos",
                               f"{exp.GESTO_DO_VIBRA_COM}=imersao:efeitos_e_musica"]
    assert vibra["acesos"] == ["Efeitos e música"]
    if cena[0] == "parado":
        assert not any(lido["acesas"]), "peça acesa sem jogo"
    else:
        assert lido["acesas"][0] and lido["acesas"][3] and lido["acesas"][5], lido["acesas"]
        assert not lido["acesas"][1] and not lido["acesas"][2], "peça acesa sem escrita do canal dela"
        assert [bool(a["tinta"][0]) and "panel" not in a["tinta"][0] for a in lido["luzes"]] == [
            False, True, False, False], lido["luzes"]
        assert not any(a["acesas"] for a in lido["luzes"]), "luz de jogador acesa sem escrita nas luzes"


def test_a_chave_desligada_apaga_a_peca_mesmo_com_a_escrita_chegando() -> None:
    estado = {"ligado": True, "ao_vivo": {"controles": [{"jogador": 1, "cor": "White"}],
                                         "escritas": [{"canal": c, "controle": 0, "ha_ms": 50}
                                                      for _i, _r, c in SENTE_DO_MOLDE]},
              "leituras": [{OPCAO: i, "nivel": 90} for i, _r, _c in ESCUTA_DO_MOLDE]}

    def opcoes(valor: bool) -> list[exp.OpcaoDaJanela]:
        return [exp.OpcaoDaJanela("imersao", i, r, "ligado", valor, grupo="Sentir", cartao=cartao,
                                  canal=c)
                for cartao, lista in (("O que o controle sente", SENTE_DO_MOLDE),
                                      ("O que ele escuta", ESCUTA_DO_MOLDE))
                for i, r, c in lista] + [
            exp.OpcaoDaJanela("imersao", "estilo", "Estilo", "escolha", "Terror", grupo="Sentir",
                              cartao="Este jogo")]

    for valor in (True, False):
        html = exp.modificacao_miolo_html("Modo imersão", opcoes(valor), mod="imersao",
                                          estado=estado, abas=("Sentir",), acoes=(exp.AcaoDaJanela(
                                              "ver_a_tela", "Ver a tela", "Sentir", "ligar",
                                              "O que ele escuta"),))
        figuras = _figuras(html)
        assert len(figuras) == 10
        acesas = [any(c in f for c in DESENHADAS) or "acesa" in f for f in figuras]
        assert acesas == [valor] * 10, (valor, acesas)
        assert html.count(" apagada") == (0 if valor else 10)


def _figuras(html: str) -> list[str]:
    return [p.split('class="mk-q', 1)[0] for p in html.split('id="mod-figura-')[1:]]


def _luz_de(estado: dict[str, Any], barra: bool = True, luzes: bool = True,
            tintas: dict[int, str] | None = None) -> list[tuple[str, int]]:
    html = exp.figura_da_luz(estado, tintas or {}, barra, luzes)
    linhas = html.split('<div class="aceso')[1:]
    return [(re.findall(r'class="tira-luz esq"[^>]*style="background:([^;]+);', a)[0],
             a.count('<i class="on">')) for a in linhas]


def test_a_barra_e_as_luzes_de_jogador_acendem_so_com_a_escrita_delas_e_no_controle_dela() -> None:
    def estado(*escritas: dict[str, Any]) -> dict[str, Any]:
        return {"ligado": True, "ao_vivo": {"controles": [{"jogador": 1}, {"jogador": 2}],
                                           "escritas": list(escritas)}}

    apagada = "var(--panel)"
    assert _luz_de(estado()) == [(apagada, 0), (apagada, 0)]
    so_a_barra = estado({"canal": "luz", "controle": 1, "ha_ms": 40})
    assert _luz_de(so_a_barra, tintas={2: "#123456"}) == [(apagada, 0), ("#123456", 0)]
    assert _luz_de(so_a_barra, barra=False) == [(apagada, 0), (apagada, 0)]
    so_as_luzes = estado({"canal": "leds", "controle": 0, "ha_ms": 40})
    assert _luz_de(so_as_luzes) == [(apagada, 1), (apagada, 0)]
    assert _luz_de(so_as_luzes, luzes=False) == [(apagada, 0), (apagada, 0)]
    todos = estado({"canal": "luz", "todos": True, "ha_ms": 40}, {"canal": "leds", "todos": True, "ha_ms": 40})
    assert [t != apagada and n > 0 for t, n in _luz_de(todos)] == [True, True]
    velha = estado({"canal": "luz", "controle": 0, "ha_ms": exp.JANELA_DA_ESCRITA_MS})
    assert _luz_de(velha) == [(apagada, 0), (apagada, 0)]
    assert _luz_de({**so_a_barra, "ligado": False}) == [(apagada, 0), (apagada, 0)]


def test_cada_peca_mostra_o_lado_e_a_forca_que_a_escrita_levou() -> None:
    def estado(*escritas: dict[str, Any]) -> dict[str, Any]:
        return {"ligado": True, "ao_vivo": {"controles": [{"jogador": 1}, {"jogador": 2}],
                                           "escritas": list(escritas)}}

    def raios(html: str) -> list[int]:
        return [int(r) for r in re.findall(r'r="(\d+)" fill="#ff79c6"', html)]

    def figura(e: dict[str, Any], canal: str) -> str:
        return exp.figura_do_que_sente(canal, exp.forcas_do_estado(e).get(canal, 0.0),
                                       exp.lados_do_estado(e).get(canal))

    motores = estado({"canal": "vibracao", "controle": 1, "ha_ms": 0,
                      "valor": {"esquerdo": 1.0, "direito": 0.2}})
    assert raios(figura(motores, "vibracao")) == [44, 9]
    gatilhos = estado({"canal": "gatilho", "controle": 0, "ha_ms": 0,
                       "valor": {"l2": 0.8, "r2": 0.0}})
    arcos = figura(gatilhos, "gatilho")
    assert arcos.count('stroke="#ff79c6"') == 1 and arcos.count('fill="#f8f8f2" stroke') == 1
    luz = estado({"canal": "luz", "controle": 1, "ha_ms": 0,
                  "valor": {"cor": "#ff8c00", "brilho": 0.6}},
                 {"canal": "leds", "controle": 0, "ha_ms": 0, "valor": {"mascara": 0b00011}})
    assert _luz_de(luz, tintas={2: "#123456"}) == [("var(--panel)", 2), ("#FF8C00", 0)]
    html = exp.figura_da_luz(luz, {}, True, True)
    assert "background:#FF8C00;color:#FF8C00;opacity:0.6" in html
    assert re.findall(r"<i(?: class=\"on\")?></i>", html.split('<div class="aceso')[1])[:2] == [
        '<i class="on"></i>', '<i class="on"></i>'], "a máscara acende os dois pontos da esquerda"
    apagada = estado({"canal": "luz", "controle": 0, "ha_ms": 0, "valor": {"cor": "#FF8C00",
                                                                         "brilho": 0}})
    assert _luz_de(apagada)[0][0] == "var(--panel)", "brilho zero escrito é barra apagada"
    sem = estado(*[{"canal": c, "controle": 0, "ha_ms": 0} for c in ("vibracao", "gatilho", "som")])
    for canal in ("vibracao", "gatilho", "som"):
        assert figura(sem, canal) == exp.figura_do_que_sente(canal, 1.0), canal
    misto = estado({"canal": "vibracao", "controle": 0, "ha_ms": 0,
                    "valor": {"esquerdo": 0.0, "direito": 0.2}},
                   {"canal": "vibracao", "controle": 1, "ha_ms": 0})
    assert raios(figura(misto, "vibracao")) == [44, 44], "a escrita sem o valor conta como antes"
    torto = estado({"canal": "vibracao", "controle": 0, "ha_ms": 0,
                    "valor": {"esquerdo": 7, "direito": "x", "cor": "azul", "mascara": True}})
    assert figura(torto, "vibracao") == exp.figura_do_que_sente("vibracao", 1.0)


def test_a_cor_da_barra_vem_do_controle_e_a_luz_apagada_nao_vale() -> None:
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    state = {"controllers": [
        {"uniq": "aa:bb:cc:00:00:01", "player_slot": 1, "lightbar_rgb": [0, 128, 255], "lightbar_on": True},
        {"uniq": "aa:bb:cc:00:00:02", "player_slot": 2, "lightbar_rgb": [10, 20, 30], "lightbar_on": False},
        {"uniq": "aa:bb:cc:00:00:03", "player_slot": 3, "lightbar_rgb": None}]}
    assert a07._tintas_da_mesa(state) == {1: "#0080FF"}


def test_o_vibra_com_grava_pelo_gesto_dos_motores_e_mostra_o_que_o_servico_guardou(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS_QUE_MEXEM

    a07, instalar, abrir = janela
    sentir = [{"id": i, "rotulo": r, "tipo": "ligado", PADRAO: True, "grupo": "Sentir",
               "cartao": cartao, "canal": c}
              for cartao, lista in (("O que o controle sente", SENTE_DO_MOLDE),
                                    ("O que ele escuta", ESCUTA_DO_MOLDE)) for i, r, c in lista]
    instalar(agora=["controle", "linhas"], abas=["Sentir"], opcoes=sentir,
             acoes=[{"id": "ver_a_tela", "rotulo": "Ver a tela", "grupo": "Sentir",
                     "icone": "ligar", "cartao": "O que ele escuta"}])
    guardado: dict[str, dict[str, Any]] = {}
    monkeypatch.setattr(a07.perfil, "ativo_que_vale", lambda _nome: {"controllers": {
        u: {"rumble": {"vibra_com": v}} for u, v in guardado.items()}})

    class _Servico(_Ponte):
        def rumble_motores_set(self, **params: Any) -> tuple[bool, dict[str, Any]]:
            self.chamadas.append(("rumble.motores.set", params))
            guardado[params["uniq"]] = params["vibra_com"]
            return True, {"status": "ok", "vibra_com": params["vibra_com"]}

    p = _Servico()
    abrir(p)
    assert 'id="mod-vibra-com"' in a07._MEXIDA.html_mod
    with pytest.raises(RuntimeError, match="Nenhum controle"):
        a07.vibra_com_da_modificacao(ctx, {"v": "toque:so_efeitos"}, p)
    ctx.state["controllers"] = [{"uniq": "aa:bb:cc:00:00:01"}, {"uniq": "aa:bb:cc:00:00:02"}]
    a07.vibra_com_da_modificacao(ctx, {"v": "toque:so_efeitos"}, p)
    assert [x for m, x in p.chamadas if m == "rumble.motores.set"] == [
        {"vibra_com": "so_efeitos", "uniq": "aa:bb:cc:00:00:01"},
        {"vibra_com": "so_efeitos", "uniq": "aa:bb:cc:00:00:02"}]
    assert GESTOS_QUE_MEXEM[("07-lancadores.html", exp.GESTO_DO_VIBRA_COM)] == "rumble_motores_set"
    a07._resposta(None, ctx.state)
    tique = a07._com_os_aparelhos({"blocos": {}})["blocos"]["#mod-vibra-com"]
    assert re.findall(r'class="mk-op on"[^>]*>([^<]+)', tique) == ["Só efeitos"]
    guardado["aa:bb:cc:00:00:02"] = "efeitos_e_musica"
    a07._resposta(None, ctx.state)
    tique = a07._com_os_aparelhos({"blocos": {}})["blocos"]["#mod-vibra-com"]
    assert re.findall(r'class="mk-op on"[^>]*>([^<]+)', tique) == ["Só efeitos", "Efeitos e música"]
    with pytest.raises(RuntimeError, match="não é uma escolha"):
        a07.vibra_com_da_modificacao(ctx, {"v": "toque:tudo_alto"}, p)
