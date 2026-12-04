"""O receptor 2.4G na aba Conexões — O-RECEPTOR-2-4G-SE-RECONHECE-E-DIZ-QUANDO-SOFRE-01.

A cena é de mentira; o que se mede é o HTML que a aba recebe, o gesto que a página manda e o
cartão que sai. Nenhum evdev, nenhum ``maquina.json`` de verdade: a gravação da banda é injetada.

MORDIDAS, uma por vez: o botão «Descobrir» da linha sem faixa; o selo da saúde na linha; o passo
do gesto; a gravação da banda achada; o cartão «Teclado errando»; a etiqueta do painel.
"""

from __future__ import annotations

import random
import re
import time
from types import SimpleNamespace
from typing import Any

import pytest

from tests.unit import radio_de_mentira as rm  # noqa: F401


from hefesto_dualsense4unix.integrations import censo_do_barramento
from hefesto_dualsense4unix.integrations import receptor_sem_fio as rx
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from hefesto_dualsense4unix.interface.pacotes import em_fundo

ADAPTADOR = "AA:BB:CC:00:00:0A"
_RELER_DE_VERDADE = a08._reler_a_declaracao


@pytest.fixture(autouse=True)
def _uma_leitura_por_medida(monkeypatch: pytest.MonkeyPatch) -> None:
    """Estas réguas medem os passos do gesto, uma leitura por medida; as esperas longas de cada
    medida (19/10/2026) mordem em ``test_a_faixa_do_teclado_se_acha.py``."""
    monkeypatch.setattr(rx, "ESPERA_ATE_O_MAPA_SOLTAR_S", rx.ESPERA_DA_MEDIDA_S)
    monkeypatch.setattr(rx, "ESPERA_ATE_O_MAPA_MUDAR_S", rx.ESPERA_DA_MEDIDA_S)


def _cena(vizinhos: list[dict[str, Any]]) -> dict[str, Any]:
    lug = {"id": "L1", "lugar": "L1", "nome": "Esquerda", "entrada": "Entrada 15",
           "sabido": True, "face": "", "hub": False, "varrendo": False, "junto": "",
           "usb3": False, "conectando": False, "chegou": [], "quedas": []}
    return {
        "lido": True, "lugares": [lug], "aparelhos": [], "enlaces": {}, "evitados": [],
        "canais_medidos": {"L1": True}, "vizinhos": vizinhos, "wifi": [], "portas": [],
        "pedido": None, "proposta": None, "ocupado": False, "aberto": None, "perto": [],
        "procurando": a08.PROCURAR_DESLIGADO,
    }


def _receptor(ident: str, tipo: str, *, banda: list[int] | None = None,
              saude: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"id": ident, "tipo": tipo, "nome": tipo.capitalize(), "sugestao": "",
            "sugestao_tipo": "", "no": "", "lido": "", "produto": "", "receptor": True,
            "banda": banda, "saude": saude}


def _saude(presas: int = 0, buracos: int = 0, lendo: bool = True) -> dict[str, Any]:
    return {"teclas_presas": presas, "buracos": buracos, "janela_s": 3600, "lendo": lendo}


def _linha(html: str, ident: str) -> str:
    achada = re.search(rf'<div class="ar-linha" data-id="{ident}".*?</div></div>', html, re.S)
    assert achada, ident
    return achada.group(0)


@pytest.fixture(autouse=True)
def _descoberta_limpa() -> Any:
    a08._DESCOBERTA.cancelar()
    gravados: list[Any] = []
    antes = a08._GRAVAR_A_BANDA, a08._reler_a_declaracao
    na_tela = a08._CENA_NA_TELA
    a08._GRAVAR_A_BANDA = gravados.append  # type: ignore[assignment]
    a08._reler_a_declaracao = lambda: None  # type: ignore[assignment]
    a08._gravados_da_banda = gravados  # type: ignore[attr-defined]
    yield gravados
    a08._GRAVAR_A_BANDA, a08._reler_a_declaracao = antes
    a08._CENA_NA_TELA = na_tela
    a08._DESCOBERTA.cancelar()


def test_o_receptor_sem_faixa_diz_que_nao_foi_descoberto_e_traz_o_botao_descobrir() -> None:
    html = a08.html_dos_canais(_cena([_receptor("aaaa:bbbb", "mouse")]))
    linha = _linha(html, "aaaa:bbbb")
    assert "ainda não foi descoberta" in linha
    assert re.search(r'<button class="ar-faixa sem descobrir" type="button" '
                     r'data-gesto="receptor-descobrir" data-alvo="aaaa:bbbb" '
                     r'title="Faixa ainda não descoberta · clique para descobrir"', linha)
    assert f"<span>{a08.DESCOBRIR_A_FAIXA}</span>" in linha
    assert re.search(rf'aria-label="{a08.DESCOBRIR_A_FAIXA} · [^"]+">', linha), linha
    ponto = linha.split('class="ar-estado"')[1]
    assert "<button" not in ponto and "data-gesto" not in ponto, "o ponto voltou a ser o gesto"


def test_o_receptor_com_a_faixa_medida_pinta_a_banda_e_diz_descoberto() -> None:
    """A faixa medida se pinta, e a dica do ícone diz «descoberto», como a do Wi-Fi diz a banda
    (O-RECEPTOR-DESCOBERTO-SE-DIZ-NA-DICA-DO-ICONE-01, 04/12/2026: a palavra não chegava a lugar
    nenhum, e esta régua não a conferia).

    MORDIDA (04/12/2026, md5 conferido): sem o ``sub`` no ``_rotulo_do_vizinho`` → reprova."""
    html = a08.html_dos_canais(_cena([_receptor("aaaa:bbbb", "teclado", banda=[18, 35])]))
    linha = _linha(html, "aaaa:bbbb")
    assert linha.count('class="b"') >= 17 and "receptor-descobrir" not in linha
    dica = re.search(r'class="rotulo vizinho" title="([^"]*)"', linha)
    assert dica and dica.group(1).startswith("Receptor 2,4G · descoberto · "), linha[:400]


def test_o_selo_do_teclado_diz_as_teclas_presas_e_o_do_mouse_diz_sem_falhas() -> None:
    cena = _cena([_receptor("aaaa:bbbb", "teclado", banda=[18, 35], saude=_saude(presas=3)),
                  _receptor("cccc:dddd", "mouse", saude=_saude())])
    html = a08.html_dos_canais(cena)
    teclado, mouse = _linha(html, "aaaa:bbbb"), _linha(html, "cccc:dddd")
    assert '<span class="ar-selo sofrendo"' in teclado and "3 teclas presas" in teclado
    assert "em 1 h" in teclado
    assert '<span class="ar-selo boa"' in mouse and "Sem falhas" in mouse
    assert "receptor-descobrir" in mouse


def test_sem_leitura_do_evdev_a_linha_nao_inventa_selo() -> None:
    cena = _cena([_receptor("aaaa:bbbb", "teclado", saude=None),
                  _receptor("cccc:dddd", "mouse", saude=_saude(lendo=False))])
    html = a08.html_dos_canais(cena)
    for ident in ("aaaa:bbbb", "cccc:dddd"):
        assert not re.search(r"ar-selo (boa|apertada|sofrendo)", _linha(html, ident)), ident


def test_o_receptor_sem_tipo_declarado_ganha_o_descobrir_pelo_que_o_kernel_leu() -> None:
    """Sem tipo declarado, a linha nasce da leitura do kernel; sem leitura nenhuma, o rádio sem
    nome também tem linha e o «Descobrir».

    Prova da D-0212-O-RADIO-SEM-NOME-VIRA-LINHA-E-GANHA-O-DESCOBRIR, que revoga a
    D-0212-O-RADIO-SEM-NOME-NAO-VIRA-LINHA."""
    lido = {**_receptor("aaaa:bbbb", ""), "sugestao": "Mouse", "sugestao_tipo": "mouse",
            "lido": "Mouse"}
    html = a08.html_dos_canais(_cena([lido]))
    assert "receptor-descobrir" in _linha(html, "aaaa:bbbb")
    sem_nome = a08.html_dos_canais(_cena([_receptor("aaaa:bbbb", "")]))
    assert "receptor-descobrir" in _linha(sem_nome, "aaaa:bbbb")


def _clicar(chave: str = "aaaa:bbbb") -> None:
    a08.receptor_descobrir(SimpleNamespace(), {"alvo": chave}, None)  # type: ignore[arg-type]


def _na_tela(*receptores: dict[str, Any], tirado: dict[str, Any] | None = None) -> dict[str, Any]:
    cena = _cena(list(receptores))
    cena["descobrindo_ausente"] = tirado
    a08._CENA_NA_TELA = cena
    return cena


def test_o_gesto_anda_pelo_censo_e_a_linha_fica_na_tela_com_o_receptor_tirado() -> None:
    """O único clique é o «Descobrir»: tirar e pôr o receptor é o que anda os passos."""
    mouse = _receptor("aaaa:bbbb", "mouse")
    cena = _na_tela(mouse)
    _clicar()
    html = _linha(a08.html_dos_canais(cena), "aaaa:bbbb")
    assert "Tire o receptor da porta" in html and "Já tirei" not in html
    assert "ar-descobrir" not in html
    _clicar()
    assert a08._DESCOBERTA.passo == rx.PASSO_TIRE
    a08._andar_a_descoberta({}, 1000.0, False)
    assert a08._DESCOBERTA.passo == rx.PASSO_MEDINDO_SEM
    fora = _cena([])
    fora["descobrindo_ausente"] = mouse
    html = _linha(a08.html_dos_canais(fora), "aaaa:bbbb")
    assert "Medindo sem ele…" in html and "ar-descobrir" not in html
    a08._andar_a_descoberta({}, a08._DESCOBERTA.desde + rx.ESPERA_DA_MEDIDA_S, False)
    assert a08._DESCOBERTA.passo == rx.PASSO_PONHA
    html = _linha(a08.html_dos_canais(fora), "aaaa:bbbb")
    assert "Ponha o receptor de volta" in html and "Já pus" not in html
    a08._andar_a_descoberta({}, a08._DESCOBERTA.desde + 1, True)
    assert a08._DESCOBERTA.passo == rx.PASSO_MEDINDO_COM


def _marcas_na_fronteira(prazo: float, vezes: int = 2000) -> tuple[int, list[float]]:
    """``vezes`` marcas sorteadas: metade na faixa do ``time.monotonic()``, metade logo abaixo de
    uma potência de dois, onde ``marca + prazo`` muda de expoente e ``(marca + prazo) - marca`` sai
    menor que ``prazo`` (25/10/2026: 8 em 100 000 sorteios uniformes; aqui, a metade)."""
    semente = random.randrange(2**32)
    sorteio = random.Random(semente)
    marcas = [2.0 ** sorteio.randint(6, 40) - sorteio.uniform(0.0, prazo) if i % 2 == 0
              else sorteio.uniform(1.0, 1e7) for i in range(vezes)]
    return semente, marcas


def test_o_prazo_do_gesto_vence_na_hora_marcada_para_qualquer_desde() -> None:
    """Cada prazo do gesto vence em ``desde + ESPERA`` exato, seja qual for o ``desde``."""
    semente, marcas = _marcas_na_fronteira(rx.ESPERA_DA_MEDIDA_S)
    mapa = {ADAPTADOR: [1, 2, 3]}
    for desde in marcas:
        g = rx.Descoberta()
        g.iniciar("aaaa:bbbb", desde)
        g.andar(desde + rx.ESPERA_DO_GESTO_S, dict, None)
        assert not g.ativa, f"o gesto parado não se desfez (semente {semente}, desde {desde!r})"
        g.iniciar("aaaa:bbbb", desde)
        g.andar(desde, lambda: mapa, False)
        assert g.passo == rx.PASSO_MEDINDO_SEM
        g.andar(desde + rx.ESPERA_DA_MEDIDA_S, lambda: mapa, False)
        assert g.passo == rx.PASSO_PONHA, (
            f"a medida sem ele não fechou (semente {semente}, desde {desde!r})")
        g.andar(desde, lambda: mapa, True)
        assert g.passo == rx.PASSO_MEDINDO_COM
        g.andar(desde + rx.ESPERA_DA_MEDIDA_S, lambda: mapa, True)
        assert (g.passo, g.causa) == (rx.PASSO_NADA, rx.CAUSA_SEM_MUDANCA), (
            f"a medida com ele não fechou (semente {semente}, desde {desde!r})")


def test_a_tecla_presa_e_a_janela_vencem_na_hora_marcada_para_qualquer_instante() -> None:
    semente, marcas = _marcas_na_fronteira(rx.PRESA_APOS_S)
    for aperto in marcas:
        contador = rx.ContadorDaSaude(sal=0)
        contador.tecla(1, 30, aperto)
        contador.tecla(2, 30, aperto + rx.PRESA_APOS_S)
        assert contador.saude(aperto + rx.PRESA_APOS_S).teclas_presas == 1, (
            f"a tecla presa não contou (semente {semente}, aperto {aperto!r})")
    semente, marcas = _marcas_na_fronteira(float(rx.JANELA_S))
    for presa in marcas:
        contador = rx.ContadorDaSaude(sal=0)
        contador.tecla(1, 30, presa - 2 * rx.PRESA_APOS_S)
        contador.tecla(2, 30, presa)
        assert contador.saude(presa + rx.JANELA_S).teclas_presas == 1, (
            f"a presa saiu da janela antes da hora (semente {semente}, presa {presa!r})")
        assert contador.saude(presa + rx.JANELA_S + 1).teclas_presas == 0


def test_a_linha_do_receptor_tirado_so_existe_enquanto_o_gesto_esta_em_curso() -> None:
    a08._DESCOBERTA.cancelar()
    assert a08._o_receptor_tirado([]) is None
    a08._VISTO_NO_GESTO["aaaa:bbbb"] = _receptor("aaaa:bbbb", "mouse")
    a08._DESCOBERTA.iniciar("aaaa:bbbb", 0.0)
    assert a08._o_receptor_tirado([])["id"] == "aaaa:bbbb"  # type: ignore[index]
    assert a08._o_receptor_tirado([_receptor("aaaa:bbbb", "mouse")]) is None


def test_a_cena_inteira_anda_o_gesto_pelo_censo_e_guarda_a_linha_do_receptor_tirado(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Do censo de mentira até a linha: o receptor sai da mesa e o gesto o segue sem clique."""
    from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa, RadioUsb
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig
    from hefesto_dualsense4unix.interface import pacotes

    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    for nome in ("_ABERTO", "_CENA_NA_TELA", "_NIVEL_NA_TELA", "_VISTO_NO_GESTO"):
        monkeypatch.setattr(a08, nome, {})
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    receptor = RadioUsb(no="3-1.4", vid="aaaa", pid="bbbb", busnum=3, devpath="1.4")
    na_mesa: dict[str, Any] = {"mesa": Mesa(radios=(receptor,))}
    monkeypatch.setattr(a08, "_mesa_do_radio", lambda recarregar=False: na_mesa["mesa"])
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((), ()))
    monkeypatch.setattr(a08, "_ler_a_maquina", lambda: (MaquinaConfig(), {}))
    monkeypatch.setattr(a08, "_ler_o_wifi", lambda: None)
    monkeypatch.setattr(a08, "_ler_os_zumbis", lambda: {})
    monkeypatch.setattr(a08, "_lido_do_kernel", lambda no: "Mouse")

    def _cena_agora() -> dict[str, Any]:
        contexto = pacotes.Contexto(state={"controllers": []}, mesa=[], conectados=[])
        return a08.cena_do_radio(contexto)

    a08._DESCOBERTA.iniciar("aaaa:bbbb", time.monotonic())
    cena = _cena_agora()
    assert a08._DESCOBERTA.passo == rx.PASSO_TIRE and cena["descobrindo_ausente"] is None
    na_mesa["mesa"] = Mesa()
    cena = _cena_agora()
    assert a08._DESCOBERTA.passo == rx.PASSO_MEDINDO_SEM, "o censo anda o passo, sem clique"
    assert cena["descobrindo_ausente"]["id"] == "aaaa:bbbb"
    assert [o.id for o, _r in a08._os_outros_radios(cena)] == ["aaaa:bbbb"], "a linha segue na tela"
    na_mesa["mesa"] = Mesa(radios=(receptor,))
    cena = _cena_agora()
    assert a08._DESCOBERTA.passo == rx.PASSO_TIRE and cena["descobrindo_ausente"] is None


def test_o_censo_da_porta_se_rele_so_enquanto_o_gesto_anda(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Com a leitura de VERDADE (`_mesa_do_radio`, lida uma vez e no «Examinar»): o gesto em curso
    relê a porta, e o receptor tirado faz o passo andar; sem gesto, nenhuma releitura a mais."""
    from hefesto_dualsense4unix.integrations import mesa_de_radio
    from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa, RadioUsb
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    for nome in ("_ABERTO", "_CENA_NA_TELA", "_NIVEL_NA_TELA", "_VISTO_NO_GESTO"):
        monkeypatch.setattr(a08, nome, {})
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    monkeypatch.setattr(a08, "RELER_A_PORTA_NO_GESTO_S", 0.0)
    monkeypatch.setattr(a08, "_MESA_DO_RADIO", None)
    receptor = RadioUsb(no="3-1.4", vid="aaaa", pid="bbbb", busnum=3, devpath="1.4")
    na_porta: dict[str, Any] = {"mesa": Mesa(radios=(receptor,)), "leituras": 0}

    def ler_a_mesa(**_k: Any) -> Any:
        na_porta["leituras"] += 1
        return na_porta["mesa"]

    monkeypatch.setattr(mesa_de_radio, "ler_a_mesa", ler_a_mesa)
    monkeypatch.setattr(censo_do_barramento, "ler_o_barramento", censo_do_barramento.Censo)
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((), ()))
    monkeypatch.setattr(a08, "_ler_a_maquina", lambda: (MaquinaConfig(), {}))
    monkeypatch.setattr(a08, "_ler_o_wifi", lambda: None)
    monkeypatch.setattr(a08, "_ler_os_zumbis", lambda: {})
    monkeypatch.setattr(a08, "_lido_do_kernel", lambda no: "Mouse")

    def _cena_agora() -> dict[str, Any]:
        contexto = pacotes.Contexto(state={"controllers": []}, mesa=[], conectados=[])
        return a08.cena_do_radio(contexto)

    a08._DESCOBERTA.cancelar()
    _cena_agora()
    _cena_agora()
    assert na_porta["leituras"] == 1, "sem gesto, a porta é lida uma vez (o «Examinar» relê)"
    a08._DESCOBERTA.iniciar("aaaa:bbbb", time.monotonic())
    _cena_agora()
    assert a08._DESCOBERTA.passo == rx.PASSO_TIRE
    na_porta["mesa"] = Mesa()
    _cena_agora()
    assert a08._DESCOBERTA.passo == rx.PASSO_MEDINDO_SEM, (
        "a porta lida uma vez não viu o receptor sair: o gesto ficaria no «Tire» até se desfazer")
    a08._DESCOBERTA.cancelar()


def test_o_pendrive_espetado_com_a_janela_aberta_nao_entra_no_ar_na_volta_a_aba(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """O aparelho só de cabo espetado depois da primeira leitura: a volta à aba relê a mesa do
    rádio e, junto, o censo que diz o que o nó é; o pendrive não vira rádio «Não identificado».
    MORDIDA: sem o `_ler_o_censo_agora()` no `_mesa_do_radio(recarregar=True)`, o nó novo é
    julgado pelo censo da primeira leitura, volta sem palavra do kernel e ganha linha no ar."""
    from hefesto_dualsense4unix.integrations import mesa_de_radio
    from hefesto_dualsense4unix.integrations.censo_do_barramento import Aparelho, Censo
    from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa, RadioUsb
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    for nome in ("_ABERTO", "_CENA_NA_TELA", "_NIVEL_NA_TELA", "_VISTO_NO_GESTO"):
        monkeypatch.setattr(a08, nome, {})
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    monkeypatch.setattr(a08, "_MESA_DO_RADIO", None)
    monkeypatch.setattr(a08, "_CENSO", None)
    no = "/s/3-4.1.3"
    pendrive = RadioUsb(no=no, vid="abcd", pid="1234", busnum=3, devpath="4.1.3")
    no_censo = Aparelho(no=no, nome_do_kernel="3-4.1.3", vid="abcd", pid="1234",
                        produto="Pendrive", especie="Armazenamento",
                        grau=censo_do_barramento.GRAU_LIDO)
    mouse = RadioUsb(no="/s/3-1.4", vid="aaaa", pid="bbbb", busnum=3, devpath="1.4")
    porta: dict[str, Any] = {"mesa": Mesa(radios=(mouse,)), "censo": Censo(aparelhos=(
        Aparelho(no=mouse.no, nome_do_kernel="3-1.4", receptor=True),))}
    monkeypatch.setattr(mesa_de_radio, "ler_a_mesa", lambda **_k: porta["mesa"])
    monkeypatch.setattr(censo_do_barramento, "ler_o_barramento", lambda **_k: porta["censo"])
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((), ()))
    monkeypatch.setattr(a08, "_ler_a_maquina", lambda: (MaquinaConfig(), {}))
    monkeypatch.setattr(a08, "_ler_o_wifi", lambda: None)
    monkeypatch.setattr(a08, "_ler_os_zumbis", lambda: {})
    a08._DESCOBERTA.cancelar()

    def _cena_agora() -> dict[str, Any]:
        contexto = pacotes.Contexto(state={"controllers": []}, mesa=[], conectados=[])
        return a08.cena_do_radio(contexto)

    assert [v["id"] for v in _cena_agora()["vizinhos"]] == ["aaaa:bbbb"]
    porta["mesa"] = Mesa(radios=(mouse, pendrive))
    porta["censo"] = Censo(aparelhos=(*porta["censo"].aparelhos, no_censo))
    a08._mesa_do_radio(recarregar=True)
    cena = _cena_agora()
    assert [v["lido"] for v in cena["vizinhos"]] == ["", "Armazenamento"], cena["vizinhos"]
    no_ar = [o.id for o, _r in a08._os_outros_radios(cena)]
    assert no_ar == ["aaaa:bbbb"], f"o pendrive ganhou linha no ar: {no_ar}"


def test_so_o_receptor_que_esta_na_tela_se_descobre() -> None:
    a08._CENA_NA_TELA.clear()
    a08._CENA_NA_TELA.update(_cena([_receptor("aaaa:bbbb", "mouse")]))
    with pytest.raises(ValueError, match="não é um receptor que está na tela"):
        _clicar("ffff:0000")
    a08._CENA_NA_TELA.update(_cena([{**_receptor("aaaa:bbbb", "mouse"), "receptor": False}]))
    with pytest.raises(ValueError, match="não é um receptor"):
        _clicar("aaaa:bbbb")


def test_o_radio_sem_nome_que_esta_na_tela_se_descobre() -> None:
    """O rádio que nem o censo dá por receptor nem o kernel nomeia aceita o clique do «Descobrir».

    MORDIDA: tirar de `_se_descobre` o caso do rádio sem nome."""
    _na_tela({**_receptor("aaaa:bbbb", ""), "receptor": False})
    _clicar()
    assert a08._DESCOBERTA.chave == "aaaa:bbbb" and a08._DESCOBERTA.ativa


@pytest.mark.parametrize("especie", sorted(censo_do_barramento.ESPECIES_SO_DE_CABO))
def test_o_aparelho_so_de_cabo_nao_entra_no_ar_nem_se_descobre(especie: str) -> None:
    """Prova da D-0312-O-APARELHO-SO-DE-CABO-NAO-ENTRA-NO-AR: o pendrive e a impressora que o
    kernel leu não ganham linha nem «Descobrir a faixa»; o tipo declarado e o receptor do censo
    vencem a leitura, e a espécie que pode irradiar segue com a linha.
    MORDIDA: sem o caso do `lido` no `_nao_e_sem_fio`, o pendrive ganha a linha e o fluxo."""
    de_cabo = {**_receptor("aaaa:bbbb", ""), "receptor": False, "lido": especie,
               "produto": "Aparelho de cabo"}
    declarado = {**de_cabo, "id": "cccc:dddd", "tipo": "mouse"}
    do_censo = {**de_cabo, "id": "eeee:ffff", "receptor": True}
    pode_irradiar = {**de_cabo, "id": "1111:2222", "lido": "Aparelho de entrada"}
    html = a08.html_dos_canais(_na_tela(de_cabo, declarado, do_censo, pode_irradiar))
    assert 'data-id="aaaa:bbbb"' not in html, f"«{especie}» ganhou linha no ar"
    for fica in ("cccc:dddd", "eeee:ffff", "1111:2222"):
        assert f'data-id="{fica}"' in html, fica
    with pytest.raises(ValueError, match="não é um receptor"):
        _clicar("aaaa:bbbb")
    _clicar("1111:2222")
    assert a08._DESCOBERTA.chave == "1111:2222"


def test_as_especies_so_de_cabo_sao_as_que_o_censo_le_e_nenhuma_irradia() -> None:
    """Prova da D-0312-O-APARELHO-SO-DE-CABO-NAO-ENTRA-NO-AR: o conjunto é o que o censo lê do
    kernel por estas seis classes, com a palavra de cada uma."""
    assert set(censo_do_barramento.ESPECIES_SO_DE_CABO) == {
        "Impressora", "Armazenamento", "Cartão inteligente", "Painel de vídeo", "Ponte USB-C",
        "Diagnóstico"}
    for classe in ("07", "08", "0b", "11", "12", "dc"):
        assert censo_do_barramento._especie(classe, "00", "00") == (
            censo_do_barramento._ESPECIE_POR_CLASSE[classe], censo_do_barramento.GRAU_LIDO)


def _evitados(*canais: int) -> dict[str, Any]:
    return {ADAPTADOR: {"canais_evitados": list(canais)}}


def test_a_banda_achada_e_guardada_uma_vez_com_o_dia(_descoberta_limpa: list[Any]) -> None:
    _na_tela(_receptor("aaaa:bbbb", "mouse"))
    _clicar()
    a08._andar_a_descoberta({}, 1.0, False)
    desde = a08._DESCOBERTA.desde
    sem = _evitados(*range(49, 71))
    a08._andar_a_descoberta(sem, desde + rx.ESPERA_DA_MEDIDA_S, False)
    assert a08._DESCOBERTA.passo == rx.PASSO_PONHA
    a08._andar_a_descoberta(sem, desde + rx.ESPERA_DA_MEDIDA_S + 1, True)
    desde = a08._DESCOBERTA.desde
    com = _evitados(*range(49, 71), *range(18, 35))
    a08._andar_a_descoberta(com, desde + rx.ESPERA_DA_MEDIDA_S, True)
    a08._andar_a_descoberta(com, desde + rx.ESPERA_DA_MEDIDA_S + 2, True)
    assert a08._DESCOBERTA.passo == rx.PASSO_ACHOU
    assert len(_descoberta_limpa) == 1, "guarda uma vez só"
    (declaracao,) = _descoberta_limpa
    corpo = declaracao["radios"]["aaaa:bbbb"]
    assert corpo["banda"] == [18, 35] and re.fullmatch(r"\d{4}-\d{2}-\d{2}", corpo["banda_em"])


def test_nao_achar_a_faixa_nao_grava_nada_e_a_linha_oferece_de_novo(
        _descoberta_limpa: list[Any]) -> None:
    cena = _na_tela(_receptor("aaaa:bbbb", "mouse"))
    _clicar()
    a08._andar_a_descoberta({}, 1.0, False)
    a08._andar_a_descoberta(_evitados(), a08._DESCOBERTA.desde + rx.ESPERA_DA_MEDIDA_S, False)
    a08._andar_a_descoberta(_evitados(), a08._DESCOBERTA.desde + 1, True)
    a08._andar_a_descoberta(_evitados(), a08._DESCOBERTA.desde + rx.ESPERA_DA_MEDIDA_S, True)
    assert a08._DESCOBERTA.passo == rx.PASSO_NADA and _descoberta_limpa == []
    linha = _linha(a08.html_dos_canais(cena), "aaaa:bbbb")
    frase = rx.FRASE_DA_CAUSA[rx.CAUSA_SEM_MUDANCA]
    assert a08.DICA_DO_FIM_DA_DESCOBERTA[rx.CAUSA_SEM_MUDANCA] in linha
    assert 'data-gesto="receptor-descobrir"' in linha
    assert f"<span>{frase} · {a08.TENTAR_DE_NOVO_SO}</span>" in linha
    assert f'aria-label="{frase} · {a08.TENTAR_DE_NOVO_SO} · ' in linha, "o nome perdeu o rótulo"


def test_a_faixa_medida_vai_ao_maquina_json_e_volta_pintada_na_linha_do_receptor(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """De ponta a ponta, com o `maquina.json` de verdade (no lar isolado da suíte): o «Descobrir»
    mede a faixa por eliminação, grava, e a cena seguinte pinta a linha do receptor com os canais
    medidos, no mesmo trilho dos controles (o acréscimo de 06/10/2026)."""
    import json

    from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa, RadioUsb
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina

    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    for nome in ("_ABERTO", "_CENA_NA_TELA", "_NIVEL_NA_TELA", "_VISTO_NO_GESTO"):
        monkeypatch.setattr(a08, nome, {})
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    monkeypatch.setattr(a08, "_GRAVAR_A_BANDA", None)
    monkeypatch.setattr(a08, "_reler_a_declaracao", _RELER_DE_VERDADE)
    monkeypatch.setattr(a08, "_DECLARACAO", None)
    receptor = RadioUsb(no="3-1.4", vid="aaaa", pid="bbbb", busnum=3, devpath="1.4")
    monkeypatch.setattr(a08, "_mesa_do_radio", lambda recarregar=False: Mesa(radios=(receptor,)))
    monkeypatch.setattr(a08, "_e_um_receptor", lambda no: True)
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((), ()))
    monkeypatch.setattr(a08, "_ler_o_wifi", lambda: None)
    monkeypatch.setattr(a08, "_ler_os_zumbis", lambda: {})
    monkeypatch.setattr(a08, "_lido_do_kernel", lambda no: "Mouse")

    def _a_linha_agora() -> str:
        contexto = pacotes.Contexto(state={"controllers": []}, mesa=[], conectados=[])
        vizinhos = a08.cena_do_radio(contexto)["vizinhos"]
        return _linha(a08.html_dos_canais(_cena(vizinhos)), "aaaa:bbbb")

    antes = _a_linha_agora()
    assert "receptor-descobrir" in antes and 'class="b"' not in antes
    a08._DESCOBERTA.iniciar("aaaa:bbbb", 0.0)
    a08._andar_a_descoberta({}, 1.0, False)
    sem = _evitados(*range(49, 71))
    a08._andar_a_descoberta(sem, a08._DESCOBERTA.desde + rx.ESPERA_DA_MEDIDA_S, False)
    a08._andar_a_descoberta(sem, a08._DESCOBERTA.desde + 1, True)
    com = _evitados(*range(49, 71), *range(18, 35))
    a08._andar_a_descoberta(com, a08._DESCOBERTA.desde + rx.ESPERA_DA_MEDIDA_S, True)
    a08._andar_a_descoberta(com, a08._DESCOBERTA.desde + 2, True)
    assert a08._DESCOBERTA.passo == rx.PASSO_ACHOU
    gravado = json.loads(caminho_da_maquina().read_text(encoding="utf-8"))
    assert gravado["mesa"]["radios"]["aaaa:bbbb"]["banda"] == [18, 35]
    a08._DESCOBERTA.cancelar()
    depois = _a_linha_agora()
    canais = [int(c) for c in re.findall(r'<i class="b" title="Canal (\d+)', depois)]
    assert canais == list(range(18, 35)), canais
    assert "receptor-descobrir" not in depois and a08.FAIXA_NAO_DESCOBERTA not in depois


def test_a_banda_declarada_se_le_do_maquina_json() -> None:
    declaracao = SimpleNamespace(mesa=SimpleNamespace(radios={
        "aaaa:bbbb": SimpleNamespace(banda=[18, 35]), "cccc:dddd": SimpleNamespace(banda=None)}))
    assert a08._banda_declarada(declaracao, "aaaa:bbbb") == [18, 35]
    assert a08._banda_declarada(declaracao, "cccc:dddd") is None
    assert a08._banda_declarada(declaracao, "0000:1111") is None
    assert a08._banda_declarada(None, "aaaa:bbbb") is None


def test_o_teclado_que_sofre_vira_o_cartao_teclado_errando_com_um_botao() -> None:
    cena = _cena([_receptor("aaaa:bbbb", "teclado", saude=_saude(presas=3))])
    (dica,) = a08._a_dica_do_receptor(cena)
    assert dica.titulo == "Teclado errando" and dica.chave == "receptor-sofrendo:teclado"
    assert "possível interferência" in dica.porque and "confirmada" not in dica.porque
    assert dica.detalhe == "3 teclas presas em 1 h"
    painel = a08._o_painel_das_dicas([], cena)
    assert [d.titulo for d in painel.visiveis] == ["Teclado errando"]


def test_uma_tecla_presa_so_aperta_e_nao_vira_cartao() -> None:
    cena = _cena([_receptor("aaaa:bbbb", "teclado", saude=_saude(presas=1)),
                  _receptor("cccc:dddd", "mouse", saude=_saude(buracos=3)),
                  _receptor("eeee:ffff", "mouse", saude=None)])
    assert a08._a_dica_do_receptor(cena) == []


def test_o_mouse_que_engasga_vira_o_cartao_mouse_engasgando() -> None:
    cena = _cena([_receptor("cccc:dddd", "mouse", saude=_saude(buracos=25))])
    (dica,) = a08._a_dica_do_receptor(cena)
    assert dica.titulo == "Mouse engasgando"


def test_o_aparelho_receptor_leva_a_marca_de_receptor() -> None:
    from hefesto_dualsense4unix.integrations.censo_do_barramento import Aparelho
    from hefesto_dualsense4unix.interface import arranjo_desta_maquina as adm

    receptor = Aparelho(no="/s/1-6", nome_do_kernel="1-6", vid="aaaa", pid="bbbb",
                        velocidade_mbps=12.0, especie="Mouse", receptor=True)
    comum = Aparelho(no="/s/1-7", nome_do_kernel="1-7", velocidade_mbps=12.0, especie="Mouse")
    corpo = adm._aparelho(SimpleNamespace(tipo="Mouse", nome="x", classe="mouse"), "x",
                          do_censo=receptor)
    assert corpo["receptor"] is True
    assert "receptor" not in adm._aparelho(SimpleNamespace(tipo="Mouse", nome="x", classe="mouse"),
                                           "x", do_censo=comum)


def test_o_gesto_esta_registrado_e_diz_porque_nao_tem_eco() -> None:
    from hefesto_dualsense4unix.interface.pacotes import gesto_da_pagina

    fn = gesto_da_pagina("08-conexoes.html", "receptor-descobrir")
    assert fn is not None and fn.__name__ == "receptor_descobrir", fn
    assert fn.__module__.rsplit(".", 1)[-1] == "a08_conexoes", fn.__module__
    assert "receptor-descobrir" in a08.RAZAO_DO_SEM_ECO


def test_o_vizinho_da_cena_so_e_receptor_quando_o_censo_diz(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations.censo_do_barramento import Aparelho, Censo

    censo = Censo(aparelhos=(
        Aparelho(no="/s/1-6", nome_do_kernel="1-6", receptor=True),
        Aparelho(no="/s/1-7", nome_do_kernel="1-7")))
    monkeypatch.setattr(a08, "_censo", lambda recarregar=False: censo)
    assert a08._e_um_receptor("/s/1-6") is True
    assert a08._e_um_receptor("/s/1-7") is False
    assert a08._e_um_receptor("") is False


def test_o_mockup_traz_o_exemplo_do_desenho_do_receptor() -> None:
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[2]
    pagina = (raiz / "mockup/08-conexoes.html").read_text(encoding="utf-8")
    assert 'data-gesto="receptor-descobrir"' in pagina and "3 teclas presas" in pagina
