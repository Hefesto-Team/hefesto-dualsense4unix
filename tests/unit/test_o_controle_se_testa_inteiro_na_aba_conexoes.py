"""O teste do controle: as medidas que a janela da aba Conexões mostra, em funções puras.

D-2409-O-HEFESTO-NUNCA-GRAVA-A-CALIBRACAO: o desvio do analógico se corrige no computador, pela
zona morta do perfil, nunca no controle. Aqui moram as medidas (o repouso do analógico e a zona
morta que o cobre, o curso do gatilho, os botões vistos) e o conselho do firmware, que só o
doctor diz: a janela mostra a versão lida e nada mais.

A janela «Testar o controle» (desenho A de 19/11/2026) acumula o `inputs` do controle escolhido
a cada tique: o repouso dos 3 primeiros segundos, o curso dos gatilhos, os botões e os dedos.

AS MORDIDAS: trocar o limiar do desvio, zerar a proposta, tirar a margem ou trocar o limite do
firmware reprova uma destas réguas; deixar o repouso crescer depois dos 3 s, responder zero
onde não se leu ou gravar o número do clique reprova as da janela.
"""
from __future__ import annotations

import math
import pathlib
import re
from typing import Any

import pytest

from hefesto_dualsense4unix.cli.cmd_doctor import _linhas_do_firmware
from hefesto_dualsense4unix.core import curva_do_analogico as curva
from hefesto_dualsense4unix.core.backend_pydualsense import (
    LIMITE_DA_VIBRACAO_V2,
    conselho_do_firmware,
)

DECISAO = "D-2409-O-HEFESTO-NUNCA-GRAVA-A-CALIBRACAO"


def _repouso_a(bytes_de_desvio: int, n: int = 60) -> list[tuple[int, int]]:
    """Amostras de um analógico solto que descansa alguns bytes longe do centro, no eixo x."""
    return [(curva.CENTRO + bytes_de_desvio, curva.CENTRO)] * n


def test_o_repouso_a_6_por_cento_propoe_zona_morta_de_8() -> None:
    desvio = curva.desvio_do_repouso(_repouso_a(7))
    assert desvio is not None and 5.0 <= desvio <= 6.0, DECISAO
    assert curva.proposta_de_zona_morta(desvio) == 8
    assert curva.proposta_de_zona_morta(6.0) == 8


def test_o_analogico_centrado_nao_propoe_nada() -> None:
    centrado = [(128, 128), (129, 128), (128, 127), (127, 128)] * 20
    desvio = curva.desvio_do_repouso(centrado)
    assert desvio is not None and desvio < curva.LIMIAR_DO_DESVIO
    assert curva.proposta_de_zona_morta(desvio) is None


def test_o_limiar_separa_o_que_se_propoe_do_que_nao() -> None:
    assert curva.proposta_de_zona_morta(curva.LIMIAR_DO_DESVIO - 0.01) is None
    assert curva.proposta_de_zona_morta(curva.LIMIAR_DO_DESVIO) == (
        math.ceil(curva.LIMIAR_DO_DESVIO) + curva.MARGEM_DA_ZONA_MORTA)


def test_a_proposta_nunca_passa_do_teto_da_faixa() -> None:
    assert curva.proposta_de_zona_morta(80.0) == curva.FAIXA_DA_ZONA_MORTA[1]


def test_sem_amostra_nao_ha_medida_nem_proposta() -> None:
    assert curva.desvio_do_repouso([]) is None
    assert curva.proposta_de_zona_morta(None) is None


def test_o_toque_solto_no_meio_do_repouso_nao_contamina_a_medida() -> None:
    amostras = _repouso_a(1, 100) + [(255, 128)] * 3
    desvio = curva.desvio_do_repouso(amostras)
    assert desvio is not None and desvio < curva.LIMIAR_DO_DESVIO


def test_a_proposta_cobre_o_repouso_quando_aplicada_como_zona_morta() -> None:
    amostras = _repouso_a(7)
    zona = curva.proposta_de_zona_morta(curva.desvio_do_repouso(amostras))
    assert zona is not None
    moldada = curva.Curva(zona_interna=zona / 100.0)
    assert {curva.moldar(moldada, x, y) for x, y in amostras} == {(curva.CENTRO, curva.CENTRO)}


def test_o_curso_do_gatilho_e_o_maior_valor_visto() -> None:
    assert curva.curso_do_gatilho([]) == 0
    assert curva.curso_do_gatilho([0, 40, 200, 90]) == 200
    assert curva.curso_do_gatilho([0, 300]) == curva.GATILHO_NO_FIM


def test_os_botoes_vistos_contam_so_os_do_teste() -> None:
    vistos, total = curva.botoes_vistos([{"cross", "l1"}, {"cross"}, {"touchpad", "ps"}])
    assert (vistos, total) == (3, len(curva.BOTOES_DO_TESTE)) and total == 17


@pytest.mark.parametrize("lida", [LIMITE_DA_VIBRACAO_V2, LIMITE_DA_VIBRACAO_V2 + 1, 0x0300])
def test_firmware_no_limite_ou_acima_nao_aconselha(lida: int) -> None:
    assert conselho_do_firmware(lida, edge=False) is None


@pytest.mark.parametrize("lida", [LIMITE_DA_VIBRACAO_V2 - 1, 0x0100])
def test_firmware_abaixo_do_limite_mostra_o_conselho(lida: int) -> None:
    conselho = conselho_do_firmware(lida, edge=False)
    assert conselho is not None
    assert f"0x{lida:04x}" in conselho and "PS5" in conselho and "nunca atualiza" in conselho


def test_o_edge_e_a_versao_nao_lida_nunca_aconselham() -> None:
    assert conselho_do_firmware(0x0001, edge=True) is None
    assert conselho_do_firmware(None, edge=False) is None


def test_o_doctor_diz_o_mesmo_conselho_do_teste() -> None:
    antigo = LIMITE_DA_VIBRACAO_V2 - 1
    linhas = _linhas_do_firmware(
        [{"connected": True, "numero": 1, "transport": "usb", "firmware": antigo}])
    conselho = conselho_do_firmware(antigo, edge=False)
    assert linhas == [("[WARN]", f"controle 1 (cabo): {conselho}")]
    novo = _linhas_do_firmware(
        [{"connected": True, "numero": 2, "transport": "bt", "firmware": LIMITE_DA_VIBRACAO_V2}])
    assert novo[0][0] == "[ OK ]"


P1 = "aa:bb:cc:00:00:01"
P2 = "aa:bb:cc:00:00:02"
MOCKUP = pathlib.Path(__file__).resolve().parents[2] / "mockup" / "08-conexoes.html"


@pytest.fixture
def a08() -> Any:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes.a08_conexoes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    a08_conexoes._TESTE = None
    yield a08_conexoes
    a08_conexoes._TESTE = None


def _entrada(uniq: str, via: str, *, lx: int = 128, rx: int = 128, l2: int = 0, r2: int = 0,
             botoes: tuple[str, ...] = (), dedos: int | None = None, **mais: Any) -> dict[str, Any]:
    inputs: dict[str, Any] = {"lx": lx, "ly": 128, "rx": rx, "ry": 128, "l2_raw": l2,
                              "r2_raw": r2, "buttons": list(botoes)}
    if dedos is not None:
        inputs["touchpad"] = {"pontos": [{"x": 100 * i, "y": 100} for i in range(dedos)]}
    return {"uniq": uniq, "transport": via, "connected": True, "inputs": inputs, **mais}


def _ctx(a08: Any, *entradas: dict[str, Any]) -> Any:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    nomes = {P1: ("Cosmic Red", "cosmic-red"), P2: ("Starlight Blue", "starlight-blue")}
    mesa = [{"uniq": e["uniq"], "pref": f"p{i}", "nome": nomes[e["uniq"]][0],
             "cor": nomes[e["uniq"]][1], "via": e["transport"].upper()}
            for i, e in enumerate(entradas, 1)]
    return Contexto(state={}, mesa=mesa, conectados=list(entradas))


def _valores(ficha: Any) -> dict[str, str]:
    return {ln.rotulo or ln.gesto: ln.valor for ln in ficha.linhas}


@pytest.mark.parametrize(("uniq", "via"), [(P1, "usb"), (P2, "bt")])
def test_a_janela_mede_o_repouso_e_propoe_a_zona_morta_em_qualquer_controle(
        a08: Any, uniq: str, via: str) -> None:
    outro = P2 if uniq == P1 else P1
    a08.comecar_o_teste(uniq, agora=0.0)
    for t in range(30):
        a08.acumular_o_teste(_entrada(uniq, via, lx=135), t * 0.1)
        a08.acumular_o_teste(_entrada(outro, "usb", lx=128), t * 0.1)
    ficha = a08.ficha_do_teste(a08._TESTE, _entrada(uniq, via), "x", agora=3.5)
    valores = _valores(ficha)
    assert valores["Analógico esquerdo"] == "Desvio de 6%", DECISAO
    assert valores["teste-zona-morta"] == "Usar zona morta de 8%"
    assert valores["Analógico direito"] == "Desvio de 0%"
    assert ficha.zona_morta == 8


def test_antes_dos_tres_segundos_o_desvio_e_travessao_e_nunca_zero(a08: Any) -> None:
    a08.comecar_o_teste(P1, agora=0.0)
    a08.acumular_o_teste(_entrada(P1, "usb", lx=135), 0.5)
    valores = _valores(a08.ficha_do_teste(a08._TESTE, _entrada(P1, "usb"), "x", agora=1.0))
    assert valores["Analógico esquerdo"] == a08.TRAVESSAO_DA_LINHA
    assert "teste-zona-morta" not in valores


def test_o_que_se_mexe_depois_do_repouso_nao_entra_no_desvio(a08: Any) -> None:
    a08.comecar_o_teste(P1, agora=0.0)
    for t in range(30):
        a08.acumular_o_teste(_entrada(P1, "usb"), t * 0.1)
    for t in range(40, 80):
        a08.acumular_o_teste(_entrada(P1, "usb", lx=255, l2=255, r2=255,
                                      botoes=("cross", "l2_btn", "create")), t * 0.1)
    ficha = a08.ficha_do_teste(a08._TESTE, _entrada(P1, "usb"), "x", agora=8.0)
    valores = _valores(ficha)
    assert valores["Analógico esquerdo"] == "Desvio de 0%"
    assert valores["Gatilhos"] == "L2 255 · R2 255"
    assert valores["Botões"] == f"3 de {len(curva.BOTOES_DO_TESTE)}"
    css = a08.css_dos_vistos(ficha.vistos)
    assert css.count("#testar-controle #tc-") == 6
    assert "#testar-controle #tc-l2 .peca" in css and "#testar-controle #tc-share .peca" in css
    assert css.endswith(a08.COR_DO_VISTO)


def test_sem_leitura_do_controle_nada_vira_zero(a08: Any) -> None:
    a08.comecar_o_teste(P1, agora=0.0)
    a08.acumular_o_teste({"uniq": P1, "inputs": None}, 0.1)
    valores = _valores(a08.ficha_do_teste(a08._TESTE, {"uniq": P1}, "x", agora=9.0))
    nada = a08.TRAVESSAO_DA_LINHA
    for rotulo in ("Analógico esquerdo", "Analógico direito", "Gatilhos", "Botões", "Touchpad",
                   "Bateria", "Firmware"):
        assert valores[rotulo] == nada, rotulo


def test_dois_dedos_no_touchpad_se_marcam(a08: Any) -> None:
    a08.comecar_o_teste(P1, agora=0.0)
    a08.acumular_o_teste(_entrada(P1, "bt", dedos=1), 0.1)
    assert _valores(a08.ficha_do_teste(a08._TESTE, {}, "x", 0.2))["Touchpad"] == "—"
    a08.acumular_o_teste(_entrada(P1, "bt", dedos=2), 0.3)
    a08.acumular_o_teste(_entrada(P1, "bt", dedos=0), 0.4)
    assert _valores(a08.ficha_do_teste(a08._TESTE, {}, "x", 0.5))["Touchpad"] == "Dois dedos"


def test_a_zona_que_ja_cobre_o_desvio_nao_se_propoe_de_novo(a08: Any) -> None:
    a08.comecar_o_teste(P1, agora=0.0)
    for t in range(30):
        a08.acumular_o_teste(_entrada(P1, "usb", rx=135), t * 0.1)
    ficha = a08.ficha_do_teste(a08._TESTE, {}, "x", 4.0, zona_atual=8)
    assert ficha.zona_morta is None
    assert "teste-zona-morta" not in _valores(ficha)


def test_o_firmware_da_janela_so_mostra_a_versao(a08: Any) -> None:
    ficha = a08.ficha_do_teste(None, {"firmware": LIMITE_DA_VIBRACAO_V2 - 1}, "x", 0)
    antigo = _valores(ficha)
    novo = _valores(a08.ficha_do_teste(None, {"firmware": LIMITE_DA_VIBRACAO_V2}, "x", 0))
    edge = _valores(a08.ficha_do_teste(None, {"firmware": 1, "edge": True}, "x", 0))
    linha = next(ln for ln in ficha.linhas if ln.rotulo == "Firmware")
    assert not linha.aviso and not linha.dica
    assert antigo["Firmware"] == f"0x{LIMITE_DA_VIBRACAO_V2 - 1:04x}"
    assert novo["Firmware"] == f"0x{LIMITE_DA_VIBRACAO_V2:04x}"
    assert edge["Firmware"] == "0x0001"


def test_os_campos_vivos_seguem_o_controle_escolhido_no_rotulo_do_plastico(a08: Any) -> None:
    ctx = _ctx(a08, _entrada(P1, "usb", battery_pct=80), _entrada(P2, "bt", battery_pct=64))
    a08.comecar_o_teste(P2, agora=0.0)
    campos = a08.campos_do_teste(ctx, agora=0.1)
    assert '<option value="aabbcc000002" selected>Starlight Blue</option>' in campos["teste-quem"]
    assert '<option value="aabbcc000001">Cosmic Red</option>' in campos["teste-quem"]
    assert campos["teste-desenho"] == "starlight-blue"
    assert "<b>64%</b>" in campos["teste-lista"]
    assert "aa:bb:cc" not in campos["teste-lista"]


class _Ponte:
    def __init__(self, resposta: Any = None) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.resposta = resposta if resposta is not None else {"status": "ok"}

    def __getattr__(self, nome: str) -> Any:
        def chamar(*args: Any, **kwargs: Any) -> Any:
            self.chamadas.append((nome, args, kwargs))
            if nome == "resultado":
                return self.resposta
            return (True, None) if nome.endswith("_checked") else True
        return chamar


def _medido(a08: Any, uniq: str, x: int) -> Any:
    ctx = _ctx(a08, _entrada(P1, "usb"), _entrada(P2, "bt"))
    a08.testar_controle(ctx, {"uniq": uniq}, _Ponte())
    a08._TESTE.desde -= 10
    for _ in range(20):
        a08.acumular_o_teste(_entrada(uniq, "bt", lx=x), a08._TESTE.desde + 1)
    return ctx


def test_a_zona_morta_vai_a_peca_do_controle_medido_pelo_perfil(
        a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08, P2, 135)
    p = _Ponte()
    a08.teste_zona_morta(ctx, {"valor": "40"}, p)
    assert p.chamadas == [("resultado", ("perfil.analogicos.set",),
                           {"zona_morta": 8, "uniq": P2})], DECISAO


def test_a_zona_morta_recusada_diz_o_motivo(a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08, P1, 135)
    with pytest.raises(RuntimeError, match="sem perfil"):
        a08.teste_zona_morta(ctx, {}, _Ponte({"status": "sem_perfil", "motivo": "sem perfil"}))


def test_o_analogico_centrado_nao_grava_zona_morta(a08: Any,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08, P1, 128)
    p = _Ponte()
    with pytest.raises(RuntimeError):
        a08.teste_zona_morta(ctx, {}, p)
    assert p.chamadas == []


def test_vibrar_toca_o_esquerdo_depois_o_direito_e_devolve_ao_jogo(
        a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08, "_dormir_no_teste", lambda s: None)
    ctx = _medido(a08, P2, 128)
    p = _Ponte()
    a08.teste_motores(ctx, {}, p)
    forca = a08.FORCA_DO_TESTE_DOS_MOTORES
    assert p.chamadas == [
        ("rumble_set_checked", (0, forca), {"uniq": P2}),
        ("rumble_set_checked", (forca, 0), {"uniq": P2}),
        ("rumble_stop_checked", (), {"uniq": P2}),
        ("rumble_passthrough", (True,), {"uniq": P2}),
    ]


def test_a_ficha_copiada_nao_leva_o_endereco(a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import area_de_transferencia

    copiado: list[str] = []
    monkeypatch.setattr(area_de_transferencia, "por", lambda t: copiado.append(t) or True)
    monkeypatch.setattr(a08, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08, P2, 135)
    a08.teste_copiar(ctx, {}, _Ponte())
    assert copiado and "Starlight Blue" in copiado[0]
    assert "Analógico esquerdo: Desvio de 6%" in copiado[0]
    assert "aa:bb:cc" not in copiado[0].lower() and "aabbcc" not in copiado[0].lower()


def test_o_desenho_tem_o_diagnostico_nos_quatro_cartoes_e_a_janela_do_teste() -> None:
    pagina = MOCKUP.read_text(encoding="utf-8")
    assert pagina.count('data-gesto="testar-controle"') == 1, "só o «Testar à mão» do Diagnóstico"
    assert pagina.count('data-gesto="diagnostico"') == 4, "o botão do pé do cartão, em cada um"
    assert ">Testar o controle</a>" not in pagina, "a linha «Teste» do cartão saiu"
    assert pagina.count('id="testar-controle"') == 1
    for campo in ("teste-quem", "teste-lista", "teste-brilho", "teste-desenho"):
        assert f'data-campo="{campo}"' in pagina, campo
    janela = pagina[pagina.index('id="testar-controle"'):]
    janela = janela[:janela.index("</div></div>\n")]
    da_janela = re.findall(r'\sid="([^"]+)"', janela)
    todos = re.findall(r'\sid="([^"]+)"', pagina)
    assert da_janela and all(i.startswith("tc-") for i in da_janela)
    assert not [i for i in da_janela if todos.count(i) > 1]
    assert "acionador-botao" not in janela
    comeco = janela.index('data-campo="teste-lista"')
    lista = janela[comeco:janela.index('data-gesto="teste-copiar"')]
    assert "Alto-falante" not in lista and "Microfone" not in lista


def test_a_leitura_torta_nao_entra_na_medida(a08: Any) -> None:
    a08.comecar_o_teste(P1, agora=0.0)
    torta = _entrada(P1, "usb")
    torta["inputs"]["lx"] = "135"
    a08.acumular_o_teste(torta, 0.1)
    torta["inputs"]["lx"] = True
    a08.acumular_o_teste(torta, 0.2)
    assert not a08._TESTE.leu and a08._TESTE.repouso_e == []
