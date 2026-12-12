from __future__ import annotations

import json
import shutil
import subprocess
import sys
import types
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.interface import hefesto_vivo as hv

PAGINA = "01-jogar.html"


class _Ponte:
    def __init__(self, respostas: dict[str, Any]) -> None:
        self.respostas = respostas
        self.perguntas: list[str] = []

    def perguntar(self, js: str, resposta: Any) -> None:
        self.perguntas.append(js)
        for alvo, valor in self.respostas.items():
            if json.dumps(alvo, ensure_ascii=False) in js:
                resposta(valor, None)
                return

    def rodar(self, script: str) -> None:
        raise AssertionError("o clique voltou a ser disparo mudo: `rodar` não lê resposta")


def _piloto(gestos: str = "", respostas: dict[str, Any] | None = None, pagina: str = PAGINA
            ) -> types.SimpleNamespace:
    lista = [g.strip() for g in gestos.split(",") if g.strip()]
    return types.SimpleNamespace(
        pagina=pagina, pronto=True, relatou=False, foto=None,
        args=types.SimpleNamespace(prova_clique=gestos, incluir_perigosos=False, foto=None,
                                   espera=0),
        ponte=_Ponte(respostas or {}),
        alvos_sem_elemento=[], _cliques_pendentes=list(lista),
        _onde_clicou={}, desfechos={}, provas=[], _mesa_de_agora=[],
        _estado_vivo=types.SimpleNamespace(parar=lambda: None),
        voltas=0, visitadas=[], pinturas={}, tiques={}, trocas={}, gestos=None,
        recusados=[], custos=[], custo_do_ipc=[],
        _pulados_por_voo=0, _pulados_por_custo=0,
        _sem_eco_da_pagina=lambda: set(),
        _depois_do_gesto=lambda: False,
        _proximo_da_fila=lambda: False,
    )


@pytest.fixture
def relogio(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, Any]]:
    agendados: list[tuple[int, Any]] = []
    monkeypatch.setattr(
        hv, "GLib",
        types.SimpleNamespace(timeout_add=lambda ms, fn: agendados.append((ms, fn)) or 1))
    monkeypatch.setattr(hv.mesa_viva, "estado_do_daemon", lambda: {})
    monkeypatch.setattr(hv.pacotes, "largar_o_que_as_abas_seguram", lambda _p: None)
    monkeypatch.setitem(sys.modules, "pacotes",
                        types.SimpleNamespace(ponte=types.SimpleNamespace(teto=lambda _m: 0.0)))
    return agendados


def _clicar_os_gestos(piloto: types.SimpleNamespace, agendados: list[tuple[int, Any]]) -> None:
    assert hv.Piloto._provar_cliques(piloto) is False
    for _ms, fn in list(agendados):
        fn()


def _relato(piloto: types.SimpleNamespace, capsys: pytest.CaptureFixture[str]) -> tuple[str, Any]:
    codigo: Any = None
    try:
        hv.Piloto._relatar(piloto)
    except SystemExit as saiu:
        codigo = saiu.code
    return capsys.readouterr().out, codigo


NODE = shutil.which("node")


def _roda_no_node(pedido: str, elementos: list[dict[str, Any]], molde: str = "") -> dict[str, Any]:
    script = hv.TOCAR + (molde % json.dumps(pedido) if molde else hv.SELETOR % json.dumps(pedido))
    programa = f"""
    const toques = [];
    const ELEMENTOS = {json.dumps(elementos)}.map(e => ({{
      dataset: e.dataset, tagName: 'BUTTON', gesto: e.gesto,
      click: function(){{ toques.push(this.gesto); }},
    }}));
    global.window = {{}};
    global.document = {{querySelectorAll: function(sel){{
      return ELEMENTOS.filter(e => sel.indexOf('[data-gesto="' + e.gesto + '"]') >= 0);
    }}}};
    const resposta = require('vm').runInThisContext({json.dumps(script)});
    console.log(JSON.stringify({{resposta: resposta === undefined ? null : resposta, toques}}));
    """
    fora = subprocess.run([NODE or "node", "-e", programa], capture_output=True, text=True,
                          timeout=30, check=True)
    return dict(json.loads(fora.stdout))


@pytest.mark.skipif(NODE is None, reason="o script do clique roda no node")
def test_o_script_do_clique_responde_achou_quando_tocou() -> None:
    fora = _roda_no_node("inocuo", [{"gesto": "inocuo", "dataset": {}}])
    assert fora["resposta"] == "achou"
    assert fora["toques"] == ["inocuo"]


@pytest.mark.skipif(NODE is None, reason="o script do clique roda no node")
@pytest.mark.parametrize("pedido", ["nao-existe", "inocuo@sem-linha", "inocuo@sem-linha=2"])
def test_o_script_do_clique_confessa_o_alvo_que_a_pagina_nao_tem(pedido: str) -> None:
    fora = _roda_no_node(pedido, [{"gesto": "inocuo", "dataset": {"linha": "outra"}}])
    assert fora["resposta"] == hv.NAO_ACHEI, (
        f"o script não confessou o alvo ausente de {pedido!r}: {fora['resposta']!r}")
    assert fora["toques"] == []


@pytest.mark.skipif(NODE is None, reason="o script do clique roda no node")
def test_o_clique_do_aparelho_responde_a_mesma_frase_ao_alvo_ausente() -> None:
    molde = hv.CLIQUE_COM_ALVO.replace("%s, %s", "%s, []")
    fora = _roda_no_node("fantasma", [{"gesto": "inocuo", "dataset": {}}], molde)
    assert fora["resposta"] == hv.NAO_ACHEI
    assert fora["toques"] == []


def test_o_script_e_o_clique_do_aparelho_dizem_a_mesma_frase() -> None:
    assert hv.NAO_ACHEI == "NAO ACHEI NA PAGINA"
    assert f"'{hv.NAO_ACHEI}'" in hv.SELETOR
    assert f"'{hv.NAO_ACHEI}'" in hv.CLIQUE_COM_ALVO
    assert "return 'achou'" in hv.SELETOR
    assert "if(el)t.tocar" not in hv.SELETOR


def test_o_clique_pergunta_e_nao_dispara(relogio: list[tuple[int, Any]]) -> None:
    piloto = _piloto("inocuo", {"inocuo": "achou"})
    _clicar_os_gestos(piloto, relogio)
    assert len(piloto.ponte.perguntas) == 1
    assert hv.SELETOR.split("%s")[0] in piloto.ponte.perguntas[0]


def test_um_gesto_sem_alvo_reprova_com_o_nome(
        relogio: list[tuple[int, Any]], capsys: pytest.CaptureFixture[str]) -> None:
    piloto = _piloto("nao-existe", {"nao-existe": hv.NAO_ACHEI})
    _clicar_os_gestos(piloto, relogio)
    assert piloto.alvos_sem_elemento == [
        hv.AlvoSemElemento("nao-existe", PAGINA, "gesto")]
    texto, codigo = _relato(piloto, capsys)
    assert f"REPROVA: o alvo «nao-existe» não existe em {PAGINA}" in texto
    assert codigo == 1


def test_dois_gestos_um_com_alvo_e_um_sem_reprova_so_pelo_segundo(
        relogio: list[tuple[int, Any]], capsys: pytest.CaptureFixture[str]) -> None:
    piloto = _piloto("inocuo,fantasma", {"inocuo": "achou", "fantasma": hv.NAO_ACHEI})
    _clicar_os_gestos(piloto, relogio)
    texto, codigo = _relato(piloto, capsys)
    assert "REPROVA: o alvo «fantasma»" in texto
    assert "«inocuo»" not in texto
    assert texto.count("REPROVA:") == 1
    assert codigo == 1


def test_o_gesto_com_alvo_sozinho_nao_reprova_e_sai_zero(
        relogio: list[tuple[int, Any]], capsys: pytest.CaptureFixture[str]) -> None:
    piloto = _piloto("inocuo", {"inocuo": "achou"})
    _clicar_os_gestos(piloto, relogio)
    assert piloto.alvos_sem_elemento == []
    assert piloto._cliques_pendentes == []
    texto, codigo = _relato(piloto, capsys)
    assert "REPROVA" not in texto
    assert codigo is None


def test_a_forma_gesto_linha_valor_sem_a_linha_nomeia_o_pedido_inteiro(
        relogio: list[tuple[int, Any]], capsys: pytest.CaptureFixture[str]) -> None:
    pedido = "inocuo@sem-linha=2"
    piloto = _piloto(pedido, {pedido: hv.NAO_ACHEI})
    _clicar_os_gestos(piloto, relogio)
    assert piloto.alvos_sem_elemento[0].forma == "gesto@linha=valor"
    texto, codigo = _relato(piloto, capsys)
    assert f"REPROVA: o alvo «{pedido}» não existe em {PAGINA}" in texto
    assert codigo == 1


@pytest.mark.parametrize("pedido,forma", [
    ("inocuo", "gesto"), ("inocuo@linha", "gesto@linha"),
    ("inocuo@linha=valor", "gesto@linha=valor")])
def test_a_forma_do_endereco_pedido(pedido: str, forma: str) -> None:
    assert hv._forma_do_endereco(pedido) == forma


def test_o_clique_sem_resposta_na_hora_de_fechar_reprova(
        relogio: list[tuple[int, Any]], capsys: pytest.CaptureFixture[str]) -> None:
    piloto = _piloto("mudo")
    _clicar_os_gestos(piloto, relogio)
    texto, codigo = _relato(piloto, capsys)
    assert "REPROVA: a prova fechou antes de a página responder o clique em «mudo»" in texto
    assert codigo == 1


def test_o_clique_que_falhou_fica_pendente_e_reprova(
        capsys: pytest.CaptureFixture[str]) -> None:
    alvos: list[hv.AlvoSemElemento] = []
    pendentes = ["inocuo"]
    hv._a_resposta_do_clique(alvos, pendentes, PAGINA, "inocuo", None, RuntimeError("morreu"))
    assert pendentes == ["inocuo"] and alvos == []
    assert "REPROVA: a prova fechou antes" in hv._reprovas_dos_alvos(alvos, pendentes)[0]
    assert "morreu" in capsys.readouterr().err


def test_o_alvo_repetido_entra_uma_vez_por_pagina() -> None:
    alvos: list[hv.AlvoSemElemento] = []
    for _ in range(3):
        assert hv._registrar_o_alvo_sem_elemento(alvos, PAGINA, "fantasma", hv.NAO_ACHEI)
    assert hv._registrar_o_alvo_sem_elemento(alvos, "02-controles.html", "fantasma",
                                             hv.NAO_ACHEI)
    assert not hv._registrar_o_alvo_sem_elemento(alvos, PAGINA, "inocuo", "no bloco de p1")
    assert [a.pagina for a in alvos] == [PAGINA, "02-controles.html"]


def test_a_prova_no_aparelho_manda_o_alvo_sem_elemento_para_o_mesmo_registro(
        relogio: list[tuple[int, Any]], capsys: pytest.CaptureFixture[str]) -> None:
    piloto = _piloto("", {"fantasma": hv.NAO_ACHEI})
    piloto._mesa_de_agora = []
    hv.Piloto._um_botao(piloto, "fantasma")
    assert piloto.alvos_sem_elemento == [
        hv.AlvoSemElemento("fantasma", PAGINA, "gesto")]
    assert piloto._onde_clicou["fantasma"] == hv.NAO_ACHEI
    hv.Piloto._depois_do_gesto(piloto)
    saida_do_gesto = capsys.readouterr().out
    assert "DISSE APLICADO E NADA MUDOU" not in saida_do_gesto
    assert "ALVO SEM ELEMENTO" in saida_do_gesto
    texto, codigo = _relato(piloto, capsys)
    assert "DISSE APLICADO E NADA MUDOU" not in texto
    assert "sem efeito e sem `SEM_ECO`" not in texto
    assert "REPROVA: o alvo «fantasma» não existe em " + PAGINA in texto
    assert codigo == 1


def test_a_prova_no_aparelho_com_alvo_continua_como_estava(
        relogio: list[tuple[int, Any]], capsys: pytest.CaptureFixture[str]) -> None:
    piloto = _piloto("", {"inocuo": "no bloco de p1"})
    hv.Piloto._um_botao(piloto, "inocuo")
    hv.Piloto._depois_do_gesto(piloto)
    saida_do_gesto = capsys.readouterr().out
    assert "DISSE APLICADO E NADA MUDOU" in saida_do_gesto
    texto, codigo = _relato(piloto, capsys)
    assert "REPROVA" not in texto
    assert codigo is None


@pytest.mark.parametrize("relatou", [False, True])
def test_o_fim_do_processo_sai_com_um_quando_o_registro_nao_esta_vazio(
        relatou: bool, capsys: pytest.CaptureFixture[str]) -> None:
    piloto = types.SimpleNamespace(
        relatou=relatou, _cliques_pendentes=[],
        alvos_sem_elemento=[hv.AlvoSemElemento("fantasma", PAGINA, "gesto")])
    with pytest.raises(SystemExit) as saiu:
        hv._sair_se_o_alvo_faltou(piloto)
    assert saiu.value.code == 1
    erro = capsys.readouterr().err
    assert ("REPROVA: o alvo «fantasma»" in erro) is not relatou


def test_o_fim_do_processo_com_o_registro_vazio_segue() -> None:
    piloto = types.SimpleNamespace(relatou=False, _cliques_pendentes=[], alvos_sem_elemento=[])
    hv._sair_se_o_alvo_faltou(piloto)


