"""O Diagnóstico da aba Conexões procura, por controle, o que o Hefesto já sabe medir.

D-3011-O-TESTE-VIRA-DIAGNOSTICO: firmware (limite da vibração nova e tabela com fonte), repouso dos
analógicos, curso dos gatilhos, bateria, leituras por segundo, háptica, luz e som, iguais em todo
modo, cabo e rádio, de P1 a P4. «Corrigir» só onde há correção (a zona morta, D-2409).

AS MORDIDAS: o não lido em «Tudo certo», a tabela sem fonte comparada, a zona do clique gravada,
o endereço copiado, o «Testar à mão» que recusa com o Diagnóstico aberto ou a procura de um
controle mandada a outro reprova uma destas réguas.
"""
from __future__ import annotations

from typing import Any

import pytest

from hefesto_dualsense4unix.core.backend_pydualsense import LIMITE_DA_VIBRACAO_V2

MESA = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")
NOMES = ("Cosmic Red", "Starlight Blue", "White", "Galactic Purple")


@pytest.fixture
def a08() -> Any:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes.a08_conexoes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    a08_conexoes._DIAGNOSTICO = None
    a08_conexoes._TESTE = None
    a08_conexoes._COMO_ATUALIZAR_ABERTO = False
    yield a08_conexoes
    a08_conexoes._DIAGNOSTICO = None
    a08_conexoes._TESTE = None
    a08_conexoes._COMO_ATUALIZAR_ABERTO = False


def _entrada(uniq: str, via: str, *, lx: int = 128, rx: int = 128, l2: int = 0, r2: int = 0,
             **mais: Any) -> dict[str, Any]:
    inputs = {"lx": lx, "ly": 128, "rx": rx, "ry": 128, "l2_raw": l2, "r2_raw": r2,
              "buttons": []}
    return {"uniq": uniq, "transport": via, "connected": True, "inputs": inputs, **mais}


def _ctx(*entradas: dict[str, Any]) -> Any:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    mesa = [{"uniq": e["uniq"], "pref": f"p{MESA.index(e['uniq']) + 1}",
             "nome": NOMES[MESA.index(e["uniq"])], "cor": "", "via": e["transport"].upper()}
            for e in entradas]
    return Contexto(state={}, mesa=mesa, conectados=list(entradas))


def _completa(uniq: str, via: str, **mais: Any) -> dict[str, Any]:
    base = {"firmware": LIMITE_DA_VIBRACAO_V2 - 1, "battery_pct": 80,
            "battery_state": "descarregando", "hz_movimento": 250.0, "haptica_alcanca": True,
            "lightbar_rgb": [0, 0, 255], "speaker": {"muted": False}}
    base.update(mais)
    return _entrada(uniq, via, **base)


def _procurar(a08: Any, uniq: str, via: str, *, lx: int = 128, l2: int = 255,
              **mais: Any) -> Any:
    a08.comecar_o_diagnostico(uniq, agora=0.0)
    entrada = _completa(uniq, via, lx=lx, l2=l2, r2=l2, **mais)
    for t in range(30):
        a08.acumular_o_diagnostico(entrada, t * 0.1)
    return a08.ficha_do_diagnostico(a08._DIAGNOSTICO, entrada, "x", agora=3.5)


def _por_titulo(ficha: Any) -> dict[str, Any]:
    return {i.titulo: i for i in ficha.itens}


@pytest.mark.parametrize("via", ["usb", "bt"])
@pytest.mark.parametrize("uniq", MESA)
def test_a_procura_e_a_mesma_em_todo_lugar_cabo_e_radio(a08: Any, uniq: str, via: str) -> None:
    """D-3011-O-TESTE-VIRA-DIAGNOSTICO: a mesma procura de P1 a P4, no cabo e no rádio."""
    ficha = _procurar(a08, uniq, via, lx=135)
    itens = _por_titulo(ficha)
    assert a08.resumo_do_diagnostico(ficha) == "2 coisas pedem atenção"
    firmware = itens[f"Firmware 0x{LIMITE_DA_VIBRACAO_V2 - 1:04x}"]
    assert firmware.estado == a08.AVISO and firmware.botao == "Como atualizar"
    assert f"0x{LIMITE_DA_VIBRACAO_V2:04x}" in firmware.texto
    esquerdo = itens["Analógico esquerdo"]
    assert esquerdo.estado == a08.AVISO and esquerdo.botao == "Corrigir"
    assert "6% de desvio" in esquerdo.texto
    assert itens["Analógico direito e gatilhos"].estado == a08.CERTO_NO_DIAGNOSTICO
    assert ficha.zona_morta == 8
    via_dita = "USB" if via == "usb" else "Bluetooth"
    assert itens["Conexão"].texto == f"{via_dita}, 250 leituras por segundo"


def test_o_modo_do_jogo_nao_muda_a_procura(a08: Any) -> None:
    dualsense = _procurar(a08, MESA[0], "bt", lx=135, mascara="DualSense")
    xbox = _procurar(a08, MESA[0], "bt", lx=135, mascara="Xbox",
                     o_que_o_jogo_ve={"modelo": "xbox"})
    assert dualsense.itens == xbox.itens


def test_o_que_nao_se_leu_nunca_entra_em_tudo_certo(a08: Any) -> None:
    ficha = a08.ficha_do_diagnostico(None, {}, "x", agora=10.0)
    estados = {i.titulo: i.estado for i in ficha.itens}
    certos = [t for t, e in estados.items() if e == a08.CERTO_NO_DIAGNOSTICO]
    assert certos == [], certos
    assert estados["Firmware"] == a08.A_CONFERIR
    assert estados["Bateria"] == a08.A_CONFERIR
    assert estados["Conexão"] == a08.A_CONFERIR
    html = a08.html_do_diagnostico_da_ficha(ficha)
    assert "Tudo certo" not in html and "Para conferir" in html


def test_antes_dos_tres_segundos_ainda_se_procura(a08: Any) -> None:
    a08.comecar_o_diagnostico(MESA[1], agora=0.0)
    entrada = _completa(MESA[1], "bt", firmware=LIMITE_DA_VIBRACAO_V2, lx=135)
    a08.acumular_o_diagnostico(entrada, 0.5)
    ficha = a08.ficha_do_diagnostico(a08._DIAGNOSTICO, entrada, "x", agora=1.0)
    assert ficha.procurando and a08.resumo_do_diagnostico(ficha) == a08.PROCURANDO
    assert _por_titulo(ficha)["Analógico esquerdo"].estado == a08.A_CONFERIR
    assert ficha.zona_morta is None


def test_o_gatilho_que_nao_foi_ate_o_fim_se_confere_e_nao_se_aprova(a08: Any) -> None:
    ficha = _procurar(a08, MESA[2], "usb", l2=0)
    itens = _por_titulo(ficha)
    assert itens["Gatilhos"].estado == a08.A_CONFERIR
    assert itens["Analógicos"].estado == a08.CERTO_NO_DIAGNOSTICO
    assert "gatilhos" not in itens["Analógicos"].titulo


def test_a_zona_que_ja_cobre_o_desvio_nao_pede_correcao(a08: Any) -> None:
    a08.comecar_o_diagnostico(MESA[0], agora=0.0)
    entrada = _completa(MESA[0], "usb", lx=135)
    for t in range(30):
        a08.acumular_o_diagnostico(entrada, t * 0.1)
    ficha = a08.ficha_do_diagnostico(a08._DIAGNOSTICO, entrada, "x", 4.0, zona_atual=8)
    assert ficha.zona_morta is None
    assert not [i for i in ficha.itens if i.gesto == "diagnostico-corrigir"]


TABELA = """# comentário
modelo,mais_nova_conhecida,conferida_em,fonte
dualsense,0x0630,01/12/2026,lido de um controle atualizado pelo PS5
dualsense-edge,0x0700,,
"""


def test_a_tabela_so_vale_com_fonte(a08: Any) -> None:
    assert a08.firmware_mais_novo_conhecido(False, TABELA) == 0x0630
    assert a08.firmware_mais_novo_conhecido(True, TABELA) is None
    assert a08.firmware_mais_novo_conhecido(False, "modelo,mais_nova_conhecida,conferida_em,"
                                                   "fonte\ndualsense,,,\n") is None


def test_toda_linha_preenchida_da_tabela_do_produto_tem_fonte(a08: Any) -> None:
    import csv
    import pathlib

    caminho = pathlib.Path(__file__).resolve().parents[2] / a08.TABELA_DO_FIRMWARE
    linhas = [ln for ln in caminho.read_text(encoding="utf-8").splitlines()
              if ln.strip() and not ln.startswith("#")]
    modelos = set()
    for linha in csv.DictReader(linhas):
        modelos.add(linha["modelo"])
        if linha["mais_nova_conhecida"].strip():
            assert linha["fonte"].strip() and linha["conferida_em"].strip(), linha
            int(linha["mais_nova_conhecida"], 16)
    assert modelos == {"dualsense", "dualsense-edge"}


def test_o_firmware_mais_velho_que_o_da_tabela_avisa_e_o_igual_fica_certo(a08: Any) -> None:
    velho = a08.ficha_do_diagnostico(None, {"firmware": 0x0620}, "x", 0, mais_nova=0x0630)
    igual = a08.ficha_do_diagnostico(None, {"firmware": 0x0630}, "x", 0, mais_nova=0x0630)
    sem_tabela = a08.ficha_do_diagnostico(None, {"firmware": 0x0630}, "x", 0)
    edge = a08.ficha_do_diagnostico(None, {"firmware": 1, "edge": True}, "x", 0)
    assert _por_titulo(velho)["Firmware 0x0620"].estado == a08.AVISO
    assert "Há a 0x0630" in _por_titulo(velho)["Firmware 0x0620"].texto
    assert _por_titulo(igual)["Firmware 0x0630"].estado == a08.CERTO_NO_DIAGNOSTICO
    assert _por_titulo(sem_tabela)["Firmware 0x0630"].estado == a08.CERTO_NO_DIAGNOSTICO
    assert _por_titulo(edge)["Firmware 0x0001"].estado == a08.CERTO_NO_DIAGNOSTICO


def test_a_bateria_acabando_avisa_e_a_que_carrega_nao(a08: Any) -> None:
    acabando = a08.ficha_do_diagnostico(
        None, {"battery_pct": 20, "battery_state": "descarregando", "transport": "bt"}, "x", 0)
    no_cabo = a08.ficha_do_diagnostico(
        None, {"battery_pct": 20, "battery_state": "carregando", "transport": "usb"}, "x", 0)
    assert _por_titulo(acabando)["Bateria"].estado == a08.AVISO
    assert _por_titulo(no_cabo)["Bateria"].estado == a08.CERTO_NO_DIAGNOSTICO
    assert _por_titulo(no_cabo)["Bateria"].texto == "20%, carregando"


def test_o_radio_que_engasga_e_a_haptica_que_nao_chega_avisam(a08: Any) -> None:
    ficha = a08.ficha_do_diagnostico(
        None, {"transport": "bt", "hz_movimento": 40.0, "haptica_alcanca": False,
               "lightbar_disputada": True}, "x", 0)
    itens = _por_titulo(ficha)
    assert itens["Conexão"].estado == a08.AVISO
    assert itens["Háptica"].estado == a08.AVISO
    assert itens["Luz"].estado == a08.AVISO
    assert itens["Motores"].gesto == "diagnostico-motores"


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


def _examinado(a08: Any, uniq: str, x: int) -> Any:
    entradas = [_completa(u, "bt" if i % 2 else "usb", lx=x if u == uniq else 128)
                for i, u in enumerate(MESA)]
    ctx = _ctx(*entradas)
    a08.diagnostico(ctx, {"uniq": uniq}, _Ponte())
    a08._DIAGNOSTICO.desde -= 10
    for _ in range(20):
        for e in entradas:
            a08.acumular_o_diagnostico(e, a08._DIAGNOSTICO.desde + 1)
    return ctx


@pytest.mark.parametrize("uniq", MESA)
def test_corrigir_grava_a_zona_da_medida_na_peca_do_examinado(
        a08: Any, monkeypatch: pytest.MonkeyPatch, uniq: str) -> None:
    monkeypatch.setattr(a08, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08, uniq, 135)
    p = _Ponte()
    a08.diagnostico_corrigir(ctx, {"valor": "40"}, p)
    assert p.chamadas == [("resultado", ("perfil.analogicos.set",),
                           {"zona_morta": 8, "uniq": uniq})]


def test_corrigir_sem_desvio_nao_grava(a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08, MESA[3], 128)
    p = _Ponte()
    with pytest.raises(RuntimeError):
        a08.diagnostico_corrigir(ctx, {}, p)
    assert p.chamadas == []


def test_o_clique_solto_no_cartao_recusa(a08: Any) -> None:
    with pytest.raises(ValueError, match="em qual controle"):
        a08.diagnostico(_ctx(_completa(MESA[0], "usb")), {}, _Ponte())


def test_testar_a_mao_abre_o_teste_no_controle_examinado(a08: Any) -> None:
    ctx = _examinado(a08, MESA[2], 128)
    a08.testar_controle(ctx, {}, _Ponte())
    assert a08._TESTE is not None and a08._TESTE.uniq == MESA[2]


def test_testar_a_mao_sem_diagnostico_aberto_recusa(a08: Any) -> None:
    with pytest.raises(ValueError, match="em qual controle"):
        a08.testar_controle(_ctx(_completa(MESA[0], "usb")), {}, _Ponte())


def test_procurar_de_novo_zera_a_medida_do_mesmo_controle(a08: Any) -> None:
    ctx = _examinado(a08, MESA[1], 135)
    a08.diagnostico_de_novo(ctx, {}, _Ponte())
    m = a08._DIAGNOSTICO
    assert m.uniq == MESA[1] and not m.leu and m.repouso_e == []


def test_o_seletor_troca_o_examinado_e_a_procura_comeca_do_zero(a08: Any) -> None:
    ctx = _examinado(a08, MESA[0], 135)
    a08.diagnostico_quem(ctx, {"valor": "aabbcc000004"}, _Ponte())
    assert a08._DIAGNOSTICO.uniq == MESA[3] and not a08._DIAGNOSTICO.leu
    campos = a08.campos_do_diagnostico(ctx, agora=a08._DIAGNOSTICO.desde + 0.1)
    assert '<option value="aabbcc000004" selected>Galactic Purple · BT</option>' in campos[
        "diagnostico-quem"]
    assert a08._DIAGNOSTICO.leu
    assert "aa:bb:cc" not in campos["diagnostico-lista"]


def test_como_atualizar_diz_onde_a_atualizacao_se_faz(a08: Any) -> None:
    ctx = _examinado(a08, MESA[0], 128)
    antes = a08.campos_do_diagnostico(ctx)["diagnostico-lista"]
    a08.diagnostico_firmware(ctx, {}, _Ponte())
    depois = a08.campos_do_diagnostico(ctx)["diagnostico-lista"]
    assert "não grava firmware" not in antes and "não grava firmware" in depois
    assert "PlayStation Accessories" in depois


def test_vibrar_do_diagnostico_toca_os_dois_motores_do_examinado(
        a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08, "_dormir_no_teste", lambda s: None)
    ctx = _examinado(a08, MESA[1], 128)
    p = _Ponte()
    a08.diagnostico_motores(ctx, {}, p)
    forca = a08.FORCA_DO_TESTE_DOS_MOTORES
    assert p.chamadas == [
        ("rumble_set_checked", (0, forca), {"uniq": MESA[1]}),
        ("rumble_set_checked", (forca, 0), {"uniq": MESA[1]}),
        ("rumble_stop_checked", (), {"uniq": MESA[1]}),
        ("rumble_passthrough", (True,), {"uniq": MESA[1]}),
    ]


def test_o_resultado_copiado_nao_leva_o_endereco(a08: Any,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import area_de_transferencia

    copiado: list[str] = []
    monkeypatch.setattr(area_de_transferencia, "por", lambda t: copiado.append(t) or True)
    monkeypatch.setattr(a08, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08, MESA[1], 135)
    a08.diagnostico_copiar(ctx, {}, _Ponte())
    assert copiado and copiado[0].startswith("Diagnóstico · Starlight Blue")
    assert "Analógico esquerdo: Parado, marca 6% de desvio" in copiado[0]
    assert "aa:bb:cc" not in copiado[0].lower() and "aabbcc" not in copiado[0].lower()


def test_o_resultado_copiado_passa_pela_mascara_mesmo_com_endereco_no_nome(
        a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import area_de_transferencia

    copiado: list[str] = []
    monkeypatch.setattr(area_de_transferencia, "por", lambda t: copiado.append(t) or True)
    monkeypatch.setattr(a08, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08, MESA[1], 135)
    ctx.mesa[1]["nome"] = "Starlight Blue 02:fe:00:12:34:56"
    a08.diagnostico_copiar(ctx, {}, _Ponte())
    assert copiado and "Starlight Blue" in copiado[0]
    assert "12:34:56" not in copiado[0] and "02:fe:00:12" not in copiado[0].lower()


def test_a_janela_desenhada_sai_do_mesmo_dono_que_pinta(a08: Any) -> None:
    """D-3011-A-JANELA-DO-DIAGNOSTICO-COMO-DESENHADA: o mockup traz a janela que o pacote pinta."""
    import pathlib

    pagina = (pathlib.Path(__file__).resolve().parents[2] / "mockup"
              / "08-conexoes.html").read_text(encoding="utf-8")
    m, _ = a08.medida_do_ensaio()
    ficha = a08.ficha_do_diagnostico(m, a08.entrada_do_ensaio_do_diagnostico(), "Cosmic Red",
                                     a08.SEGUNDOS_DO_REPOUSO)
    assert a08.html_do_diagnostico_da_ficha(ficha) in pagina
    for campo in a08.CAMPOS_DO_DIAGNOSTICO:
        assert pagina.count(f'data-campo="{campo}"') == 1, campo


def test_a_procura_de_um_controle_nunca_le_os_outros_da_mesa(a08: Any) -> None:
    entradas = [_completa(u, "bt" if i % 2 else "usb", lx=128 if i == 0 else 135,
                          l2=255, r2=255) for i, u in enumerate(MESA)]
    ctx = _ctx(*entradas)
    a08.comecar_o_diagnostico(MESA[0], agora=0.0)
    for t in range(40):
        campos = a08.campos_do_diagnostico(ctx, agora=t * 0.1)
    assert a08._DIAGNOSTICO.uniq == MESA[0]
    assert '<option value="aabbcc000001" selected>' in campos["diagnostico-quem"]
    assert "de desvio" not in campos["diagnostico-lista"]
    assert "Analógicos e gatilhos" in campos["diagnostico-lista"]


def test_a_janela_nao_e_de_cartao_nenhum_e_o_testar_a_mao_segue_o_examinado(a08: Any) -> None:
    import pathlib

    pagina = (pathlib.Path(__file__).resolve().parents[2] / "mockup"
              / "08-conexoes.html").read_text(encoding="utf-8")
    assert pagina.count('id="diagnostico" data-controle=""') == 1, (
        "sem o dono vazio, o clique dentro da janela leva o controle escolhido no topo, e o "
        "«Testar à mão» abre em outro controle")
    assert 'id="diagnostico" data-controle=""' in a08.html_do_diagnostico({}), (
        "o gerador da janela perdeu o dono vazio")
