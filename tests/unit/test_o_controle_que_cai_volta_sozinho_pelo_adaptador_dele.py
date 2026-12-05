"""O-CONTROLE-QUE-CAI-VOLTA-SOZINHO-PELO-ADAPTADOR-DELE-01 — as réguas.

O controle pareado e confiável que está fora é chamado de volta pela faxina da central, pelo
adaptador do vínculo, com recuo, um ``Connect`` por vez. Nenhuma chave muda.
Só se chama quem ESTE PC perdeu (O-RELIGADOR-SO-RELIGA-QUEM-ESTE-PC-PERDEU-01): a queda dele ou o
rádio que o derrubou; o pareado que está em outro host fica lá.
MORDIDAS: ``caminhos_para_conectar`` sem filtro reprova o vínculo em dois adaptadores; tirar a
junção de ``dualsenses_do_radio`` reprova as duas linhas; tirar o ``self.religar()`` da faxina
reprova a queda na faxina; devolver o pedido de todo caído na volta do rádio ou na subida reprova
os casos do outro host.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from structlog.testing import capture_logs

from hefesto_dualsense4unix.integrations import bluez_dbus as bd
from hefesto_dualsense4unix.integrations import central_do_radio as cr
from hefesto_dualsense4unix.integrations import diario_do_radio
from hefesto_dualsense4unix.integrations import gesto_de_pareamento as gp
from hefesto_dualsense4unix.integrations import gesto_de_reconexao as gr
from hefesto_dualsense4unix.interface.pacotes import perfil
from tests.unit import radio_de_mentira as rm
from tests.unit.radio_de_mentira import AZUL, QUARTO, ROXO, SALA, VARANDA, VERDE, VERMELHO

_DORMINDO = bd.Escrita(False, "org.bluez.Error.Failed", "br-connection-page-timeout")
_CHAVE_VELHA = bd.Escrita(False, "org.bluez.Error.AuthenticationFailed", "Authentication Failed")
_NOUTRO_HOST = bd.Escrita(False, "org.bluez.Error.Failed", "br-connection-refused")
_NA_ORDEM_DE_P1_A_P4 = (VERMELHO, AZUL, VERDE, ROXO)


class _Radio(rm.RadioDeMentira):
    """O rádio de mentira com a resposta do ``Connect`` de quem dorme e da chave velha."""

    def __init__(self, **k: Any) -> None:
        super().__init__(**k)
        self.dormindo: set[str] = set()
        self.chave_velha: set[str] = set()
        self.noutro_host: set[str] = set()
        self.no_connect: list[bool] = []

    def _no_aparelho(self, caminho: str, metodo: str) -> bd.Escrita:
        aparelho = bd.endereco_do_aparelho(caminho) or ""
        if metodo == "Connect":
            self.no_connect.append(bd.a_trava_esta_tomada())
            for grupo, resposta in ((self.noutro_host, _NOUTRO_HOST), (self.dormindo, _DORMINDO),
                                    (self.chave_velha, _CHAVE_VELHA)):
                if aparelho in grupo:
                    self.linha_do_tempo.append(
                        ("Connect", self._endereco_do_hci(caminho.rsplit("/", 1)[0]), aparelho))
                    return resposta
        return super()._no_aparelho(caminho, metodo)

    def connects(self) -> list[tuple[str, str]]:
        return [(onde, quem) for tipo, onde, quem in self.linha_do_tempo if tipo == "Connect"]


@pytest.fixture()
def diario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(diario_do_radio.ENV_TRAVA, str(tmp_path / "radio.lock"))
    caminho = tmp_path / "radio-diario.jsonl"
    monkeypatch.setenv(diario_do_radio.ENV_DIARIO, str(caminho))
    return caminho


@pytest.fixture()
def mundo() -> _Radio:
    return _Radio()


@pytest.fixture()
def relogio() -> rm.Relogio:
    return rm.Relogio()


@pytest.fixture()
def dono(mundo: _Radio) -> Iterator[bd.DonoVivo]:
    vivo = bd.DonoVivo(mundo)
    yield vivo
    vivo.fechar()


@pytest.fixture()
def no_cabo() -> set[str]:
    return set()


def _central(
    dono: bd.DonoVivo, mundo: _Radio, relogio: rm.Relogio, no_cabo: set[str] | None = None,
) -> cr.CentralDoRadio:
    assert dono.ligar()
    cabo = no_cabo if no_cabo is not None else set()
    return cr.CentralDoRadio(
        dono=dono, onde_esta=mundo.onde_esta, movimento=mundo.hz,
        no_kernel=lambda aparelho: aparelho in cabo, relogio=relogio, dormir=relogio.dormir,
        sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"})


def _andar(central: cr.CentralDoRadio, relogio: rm.Relogio, segundos: int) -> list[float]:
    """Uma volta por segundo: os segundos em que a volta chamou alguém, desde o gatilho."""
    central.religar()
    inicio = relogio.agora
    chamou: list[float] = []
    for _ in range(segundos):
        relogio.dormir(1.0)
        if central.religar() is not None:
            chamou.append(relogio.agora - inicio)
    return chamou


def _no(adaptador: str, aparelho: str) -> str:
    return rm.no_de(adaptador, aparelho)


@pytest.mark.parametrize("onde_ele_mora,sobra", [(SALA, QUARTO), (QUARTO, SALA)])
def test_o_vinculo_em_dois_adaptadores_conecta_no_segundo_se_o_primeiro_falha(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
    onde_ele_mora: str, sobra: str,
) -> None:
    mundo.pareado(sobra, VERMELHO, conectado=False, host=False)
    mundo.pareado(onde_ele_mora, VERMELHO, conectado=False)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)

    _andar(central, relogio, 6)

    assert mundo.onde_esta(rm.uniq(VERMELHO)) == onde_ele_mora
    assert mundo.connects()[-1] == (onde_ele_mora, VERMELHO)
    assert len(mundo.connects()) == len(set(mundo.connects())), "dois Connect no mesmo hci"


def test_o_adaptador_em_que_ele_estava_no_ar_vem_primeiro(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False, host=False)
    mundo.pareado(QUARTO, VERMELHO, conectado=True)
    central = _central(dono, mundo, relogio)
    central._onde_caiu[VERMELHO] = QUARTO
    mundo.dormindo.add(VERMELHO)
    _mexer(dono, VERMELHO)
    mundo.desligar(VERMELHO)

    _andar(central, relogio, 6)

    assert [onde for onde, _ in mundo.connects()] == [QUARTO, SALA]


def test_quem_nao_esta_pareado_ali_nunca_e_chamado_ali(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False, host=False)
    mundo.pareado(QUARTO, VERMELHO, conectado=False)
    mundo.mesa[_no(SALA, VERMELHO)][bd.APARELHO]["Paired"] = False
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)

    _andar(central, relogio, 6)

    assert mundo.connects() == [(QUARTO, VERMELHO)]


def test_adaptador_desligado_nao_e_candidato(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False, host=False)
    mundo.pareado(QUARTO, VERMELHO, conectado=False)
    mundo.mesa[rm.HCIS[SALA]][bd.ADAPTADOR]["Powered"] = False
    assert dono.ligar()

    assert dono.caminhos_para_conectar(VERMELHO) == (_no(QUARTO, VERMELHO),)


def test_dois_adaptadores_com_o_mesmo_endereco_dao_uma_tentativa_em_cada_hci(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    """Clones com o mesmo endereço: o caminho é o nó, nunca o endereço do adaptador."""
    gemeo = "/org/bluez/hci5"
    mundo.mesa[gemeo] = {bd.ADAPTADOR: dict(mundo.mesa[rm.HCIS[SALA]][bd.ADAPTADOR])}
    mundo.pareado(SALA, VERMELHO, conectado=False, host=False)
    no_do_gemeo = f"{gemeo}/dev_{VERMELHO.replace(':', '_').upper()}"
    mundo.mesa[no_do_gemeo] = {bd.APARELHO: dict(mundo.mesa[_no(SALA, VERMELHO)][bd.APARELHO])}
    assert dono.ligar()

    assert sorted(dono.caminhos_para_conectar(VERMELHO) or ()) == sorted(
        [no_do_gemeo, _no(SALA, VERMELHO)])


def test_no_tempo_o_recuo_vai_ate_a_janela_e_o_segundo_gatilho_reabre(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False)
    mundo.dormindo.add(VERMELHO)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)

    chamou = _andar(central, relogio, 720)

    assert chamou == [5.0, 20.0, 65.0, 185.0, 305.0, 425.0, 545.0]
    assert not central._chamadas, "a janela não fechou"

    central.pedir_o_religador(VERMELHO)
    assert _andar(central, relogio, 21) == [5.0, 20.0]


@pytest.mark.parametrize("onde", ["mesa", "cabo", "bluez", "nao_sei"])
def test_quem_esta_no_ar_ou_no_cabo_nao_recebe_connect(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio, no_cabo: set[str],
    onde: str,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=onde == "bluez")
    central = _central(dono, mundo, relogio, no_cabo)
    if onde == "mesa":
        central._onde_esta = lambda _u: SALA
    elif onde == "cabo":
        no_cabo.add(VERMELHO)
    elif onde == "nao_sei":
        central._no_kernel = lambda _a: None
    central.pedir_o_religador(VERMELHO)

    _andar(central, relogio, 70)

    assert mundo.connects() == []


def _mexer(dono: bd.DonoVivo, aparelho: str) -> None:
    """O laço leu o controle com um botão mexido: ele estava em uso quando saiu."""
    dono._vaga.observar({aparelho.lower(): frozenset({"cross"})})


@pytest.mark.parametrize("razao,gesto,chama", [
    (bd.RAZAO_TIMEOUT, False, True),
    ("", False, False),
    (bd.RAZAO_DO_CONTROLE, False, False),
    (bd.RAZAO_DAQUI, False, False),
    (bd.RAZAO_TIMEOUT, True, False),
])
def test_a_queda_chama_de_volta_e_o_gesto_nao(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
    monkeypatch: pytest.MonkeyPatch, razao: str, gesto: bool, chama: bool,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=True)
    central = _central(dono, mundo, relogio)
    if gesto:
        monkeypatch.setattr(dono._vaga, "tomar", lambda _a: True)
    if razao:
        mundo._emitir(bd.Sinal("desconectou", caminho=_no(SALA, VERMELHO), razao=razao))
    mundo.desligar(VERMELHO)

    _andar(central, relogio, 6)

    assert mundo.connects() == ([(SALA, VERMELHO)] if chama else [])
    assert (mundo.onde_esta(rm.uniq(VERMELHO)) == SALA) is chama


def test_a_queda_logo_depois_do_aviso_nao_se_perde_com_o_kernel_atrasado(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio, no_cabo: set[str],
) -> None:
    """O ``hidraw`` sai depois do ``Connected`` no BlueZ: a janela abre do mesmo jeito."""
    mundo.pareado(SALA, VERMELHO, conectado=True)
    central = _central(dono, mundo, relogio, no_cabo)
    no_cabo.add(VERMELHO)
    _mexer(dono, VERMELHO)
    mundo.desligar(VERMELHO)
    central.religar()
    no_cabo.clear()

    _andar(central, relogio, 6)

    assert mundo.connects() == [(SALA, VERMELHO)]


def _o_bluetoothd_recomeca(mundo: _Radio, dono: bd.DonoVivo, *derrubados: str) -> None:
    """O ``bluetoothd`` sai e volta, e o elo de quem estava no ar aqui cai com ele."""
    for aparelho in derrubados:
        mundo.fisicos[aparelho].conectado_em = ""
        for caminho, objeto in mundo.mesa.items():
            if bd.APARELHO in objeto and bd.endereco_do_aparelho(caminho) == aparelho:
                objeto[bd.APARELHO]["Connected"] = False
    mundo.reiniciar_o_bluetoothd()
    prazo = time.monotonic() + 5.0
    while dono.adaptadores() is None and time.monotonic() < prazo:
        time.sleep(0.01)


def test_o_bluetoothd_que_recomeca_religa_so_quem_estava_aqui(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    """O AZUL é pareado aqui e está em outro host: o ``Connect`` daqui o tiraria de lá.

    D-0412-O-RELIGADOR-SO-RELIGA-QUEM-ESTE-PC-PERDEU.
    """
    mundo.pareado(SALA, VERMELHO, conectado=True)
    mundo.pareado(QUARTO, AZUL, conectado=False)
    central = _central(dono, mundo, relogio)
    central.religar()
    relogio.dormir(1.0)

    _o_bluetoothd_recomeca(mundo, dono, VERMELHO)
    with capture_logs() as linhas:
        _andar(central, relogio, 30)

    assert mundo.connects() == [(SALA, VERMELHO)]
    assert [(e["aparelho"], e["por_que"]) for e in linhas
            if e["event"] == "central_religador_pulou"] == [
        (cr.mascarar(AZUL), "não estava no ar aqui quando o rádio mudou")]


def test_o_adaptador_que_sai_e_volta_religa_so_quem_estava_nele(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.pareado(QUARTO, VERMELHO, conectado=True)
    mundo.pareado(SALA, AZUL, conectado=False)
    central = _central(dono, mundo, relogio)
    central.religar()
    relogio.dormir(1.0)

    mundo.desligar(VERMELHO)
    mundo._mudar(rm.HCIS[QUARTO], bd.ADAPTADOR, "Powered", False)
    central.religar()
    relogio.dormir(40.0)
    central.religar()
    mundo._mudar(rm.HCIS[QUARTO], bd.ADAPTADOR, "Powered", True)

    assert _andar(central, relogio, 30) == [5.0]
    assert mundo.connects() == [(QUARTO, VERMELHO)]


def test_o_adaptador_novo_nao_chama_quem_esta_em_outro_host(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.mesa[rm.HCIS[VARANDA]][bd.ADAPTADOR]["Powered"] = False
    mundo.pareado(SALA, VERMELHO, conectado=True)
    mundo.pareado(QUARTO, AZUL, conectado=False)
    central = _central(dono, mundo, relogio)
    central.religar()

    mundo._mudar(rm.HCIS[VARANDA], bd.ADAPTADOR, "Powered", True)

    assert _andar(central, relogio, 30) == []
    assert mundo.connects() == []


def test_o_segundo_evento_do_radio_reabre_a_janela_de_quem_ele_perdeu(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.mesa[rm.HCIS[VARANDA]][bd.ADAPTADOR]["Powered"] = False
    mundo.pareado(SALA, VERMELHO, conectado=True)
    mundo.pareado(QUARTO, AZUL, conectado=False)
    mundo.dormindo.add(VERMELHO)
    central = _central(dono, mundo, relogio)
    central.religar()
    relogio.dormir(1.0)
    _o_bluetoothd_recomeca(mundo, dono, VERMELHO)
    assert _andar(central, relogio, 10) == [5.0]

    mundo._mudar(rm.HCIS[VARANDA], bd.ADAPTADOR, "Powered", True)

    assert _andar(central, relogio, 6) == [5.0]
    assert {quem for _, quem in mundo.connects()} == {VERMELHO}


@pytest.mark.parametrize("como", ["pelo_controle", "muito_antes"])
def test_quem_saiu_antes_do_evento_nao_e_chamado_pelo_radio(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio, como: str,
) -> None:
    """O controle que foi para o outro PC, ou que saiu bem antes, não caiu pelo rádio daqui."""
    mundo.pareado(SALA, VERMELHO, conectado=True)
    central = _central(dono, mundo, relogio)
    central.religar()
    if como == "pelo_controle":
        mundo._emitir(bd.Sinal(
            "desconectou", caminho=_no(SALA, VERMELHO), razao=bd.RAZAO_DO_CONTROLE))
    mundo.desligar(VERMELHO)
    relogio.dormir(2.0 if como == "pelo_controle" else 8 * 60.0)
    central.religar()

    _o_bluetoothd_recomeca(mundo, dono)

    assert _andar(central, relogio, 30) == []
    assert mundo.connects() == []


@pytest.mark.parametrize("como", ["jogou_muito", "saiu_e_voltou"])
def test_quem_joga_aqui_ha_muito_tempo_volta_depois_do_radio(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio, como: str,
) -> None:
    """Quem joga aqui há dez minutos, ou saiu e voltou a este PC, é deste PC quando o rádio cai.

    D-0412-O-RELIGADOR-SO-RELIGA-QUEM-ESTE-PC-PERDEU: o «no ar aqui» se renova a cada volta.
    """
    mundo.pareado(SALA, VERMELHO, conectado=True)
    mundo.pareado(QUARTO, AZUL, conectado=False)
    central = _central(dono, mundo, relogio)
    central.religar()
    if como == "saiu_e_voltou":
        mundo._emitir(bd.Sinal(
            "desconectou", caminho=_no(SALA, VERMELHO), razao=bd.RAZAO_DO_CONTROLE))
        mundo.desligar(VERMELHO)
        relogio.dormir(60.0)
        central.religar()
        mundo.fisicos[VERMELHO].conectado_em = SALA
        mundo._mudar(_no(SALA, VERMELHO), bd.APARELHO, "Connected", True)
    _andar(central, relogio, 10 * 60)

    _o_bluetoothd_recomeca(mundo, dono, VERMELHO)

    assert _andar(central, relogio, 10) == [5.0]
    assert mundo.connects() == [(SALA, VERMELHO)]


def test_quem_responde_ligado_noutro_aparelho_sai_da_janela(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    """Perdido aqui e, dentro da janela, ligado noutro host: o ``Connection refused`` a fecha.

    Medido em 04/12/2026: o controle preso a outro host recusa o ``Connect`` (111). Chamar de novo
    é puxá-lo de lá. D-0412-O-RELIGADOR-SO-RELIGA-QUEM-ESTE-PC-PERDEU.
    """
    mundo.mesa[rm.HCIS[VARANDA]][bd.ADAPTADOR]["Powered"] = False
    mundo.pareado(SALA, VERMELHO, conectado=True)
    mundo.dormindo.add(VERMELHO)
    central = _central(dono, mundo, relogio)
    central.religar()
    relogio.dormir(1.0)
    _o_bluetoothd_recomeca(mundo, dono, VERMELHO)
    assert _andar(central, relogio, 10) == [5.0]

    mundo.noutro_host.add(VERMELHO)
    with capture_logs() as linhas:
        assert _andar(central, relogio, 700) == [10.0]

    assert not central._chamadas
    assert [e["por_que"] for e in linhas if e["event"] == "central_religador_largou"] == [
        "ligado noutro aparelho"]
    mundo._mudar(rm.HCIS[VARANDA], bd.ADAPTADOR, "Powered", True)
    assert _andar(central, relogio, 30) == []


def test_quem_volta_e_sai_por_vontade_dentro_da_janela_nao_e_chamado(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    """Perdido pelo rádio, volta pelo PS e sai pelo controle (foi para outro aparelho) antes da
    primeira tentativa: a janela fecha e nenhum ``Connect`` o puxa de lá.

    D-0412-O-RELIGADOR-SO-RELIGA-QUEM-ESTE-PC-PERDEU.
    """
    mundo.pareado(SALA, VERMELHO, conectado=True)
    central = _central(dono, mundo, relogio)
    central.religar()
    relogio.dormir(1.0)
    _o_bluetoothd_recomeca(mundo, dono, VERMELHO)
    central.religar()
    assert VERMELHO in central._chamadas

    relogio.dormir(2.0)
    mundo.fisicos[VERMELHO].conectado_em = SALA
    mundo._mudar(_no(SALA, VERMELHO), bd.APARELHO, "Connected", True)
    central.religar()
    mundo._emitir(bd.Sinal(
        "desconectou", caminho=_no(SALA, VERMELHO), razao=bd.RAZAO_DO_CONTROLE))
    mundo.desligar(VERMELHO)

    assert _andar(central, relogio, 700) == []
    assert mundo.connects() == []


def test_o_daemon_que_sobe_nao_chama_e_a_faxina_chama_a_queda(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    """O daemon que sobe não sabe quem este PC perdeu: na dúvida, não chama.

    D-0412-O-RELIGADOR-SO-RELIGA-QUEM-ESTE-PC-PERDEU, sobre a D-2511.
    """
    mundo.pareado(SALA, VERMELHO, conectado=False)
    mundo.pareado(QUARTO, AZUL, conectado=True)
    central = _central(dono, mundo, relogio)
    central.comecar_a_faxina(60.0, passo_s=0.01)
    try:
        for _ in range(20):
            relogio.agora += 1.0
            time.sleep(0.02)
        assert mundo.connects() == []

        mundo._emitir(bd.Sinal("desconectou", caminho=_no(QUARTO, AZUL), razao=bd.RAZAO_TIMEOUT))
        mundo.desligar(AZUL)
        prazo = time.monotonic() + 5.0
        while not mundo.connects() and time.monotonic() < prazo:
            relogio.agora += 1.0
            time.sleep(0.02)
    finally:
        central.fechar()

    assert mundo.connects() == [(QUARTO, AZUL)]
    assert mundo.onde_esta(rm.uniq(AZUL)) == QUARTO


def test_a_chave_velha_para_e_fica_no_diario_com_o_texto_do_bluez(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False)
    mundo.chave_velha.add(VERMELHO)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)

    assert _andar(central, relogio, 70) == [5.0]
    assert not central._chamadas

    linhas = [e for e in diario_do_radio.ler(caminhos=[diario]) if e.get("chamada") == "Connect"]
    assert len(linhas) == 1
    assert linhas[0]["quem"] == cr.QUEM
    assert linhas[0]["depois"] == {
        "feita": False, "erro": _CHAVE_VELHA.erro, "mensagem": _CHAVE_VELHA.mensagem,
        "motivo": bd.MOTIVO_CHAVE_VELHA}


def test_dormindo_num_e_chave_velha_no_outro_segue_chamando(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio, monkeypatch: Any,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False)
    mundo.pareado(QUARTO, VERMELHO, conectado=False, host=False)
    respostas = iter([_DORMINDO, _CHAVE_VELHA] * 8)
    monkeypatch.setattr(dono, "conectar", lambda *_a, **_k: next(respostas))
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)

    assert _andar(central, relogio, 21) == [5.0, 20.0]


def test_o_connect_vai_sob_a_trava_comum(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)

    _andar(central, relogio, 6)

    assert mundo.no_connect == [True]


def test_com_a_trava_ocupada_a_tentativa_espera_a_vez(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)
    monkeypatch.setattr(cr, "ESPERA_DA_TRAVA_DO_RELIGADOR_S", 0.01)
    solta, pegou = threading.Event(), threading.Event()

    def outro_gesto() -> None:
        with diario_do_radio.trava_do_radio("outro", prazo_s=1.0):
            pegou.set()
            solta.wait(5.0)

    fio = threading.Thread(target=outro_gesto)
    fio.start()
    pegou.wait(5.0)
    try:
        assert _andar(central, relogio, 6) == []
        assert mundo.connects() == []
        assert central._chamadas[VERMELHO].passo == 0
    finally:
        solta.set()
        fio.join(5.0)

    assert central.religar() == VERMELHO
    assert mundo.connects() == [(SALA, VERMELHO)]


def test_com_um_movimento_em_curso_o_religador_espera(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)
    with monkeypatch.context() as ocupada:
        ocupada.setattr(central, "_ocupada", lambda: True)

        assert _andar(central, relogio, 6) == []
        assert mundo.connects() == []
        assert central._chamadas[VERMELHO].passo == 0

    assert central.religar() == VERMELHO


def test_com_a_busca_aberta_o_religador_espera(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)
    central._janela_da_busca = object()  # type: ignore[assignment]

    assert _andar(central, relogio, 6) == []


def test_a_lista_da_janela_fechada_nao_segura_quem_caiu(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    """A lista que a janela pede só anda com a janela aberta: fechada, a queda não a muda."""
    mundo.pareado(SALA, VERMELHO, conectado=True)
    central = _central(dono, mundo, relogio)
    central.conhecer([{"uniq": rm.uniq(VERMELHO), "connected": True}])
    mundo._emitir(bd.Sinal("desconectou", caminho=_no(SALA, VERMELHO), razao=bd.RAZAO_TIMEOUT))
    mundo.desligar(VERMELHO)

    _andar(central, relogio, 6)

    assert mundo.connects() == [(SALA, VERMELHO)]
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == SALA


@pytest.mark.parametrize("sem_adaptador,com_adaptador", [(VERMELHO, AZUL), (AZUL, VERMELHO)])
def test_quem_nao_tem_adaptador_ligado_nao_segura_a_vez_dos_outros(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
    sem_adaptador: str, com_adaptador: str,
) -> None:
    mundo.pareado(SALA, sem_adaptador, conectado=False)
    mundo.pareado(QUARTO, com_adaptador, conectado=False)
    mundo.mesa[rm.HCIS[SALA]][bd.ADAPTADOR]["Powered"] = False
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(sem_adaptador, com_adaptador)

    _andar(central, relogio, 8)

    assert mundo.connects() == [(QUARTO, com_adaptador)]


def test_quem_voltou_pelo_ps_e_saiu_por_gesto_nao_e_chamado(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False)
    mundo.dormindo.add(VERMELHO)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)
    assert _andar(central, relogio, 6) == [5.0]

    mundo._mudar(_no(SALA, VERMELHO), bd.APARELHO, "Connected", True)
    central.religar()
    assert not central._chamadas

    mundo._emitir(bd.Sinal(
        "desconectou", caminho=_no(SALA, VERMELHO), razao=bd.RAZAO_DO_CONTROLE))
    mundo._mudar(_no(SALA, VERMELHO), bd.APARELHO, "Connected", False)

    assert _andar(central, relogio, 30) == []


@pytest.mark.parametrize("sobra,mora", [(SALA, QUARTO), (QUARTO, SALA)])
def test_a_queda_lembra_o_adaptador_em_que_ele_estava_pelo_aviso(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio, sobra: str, mora: str,
) -> None:
    mundo.pareado(sobra, VERMELHO, conectado=False, host=False)
    mundo.pareado(mora, VERMELHO, conectado=True)
    central = _central(dono, mundo, relogio)
    mundo.dormindo.add(VERMELHO)
    mundo._emitir(bd.Sinal("desconectou", caminho=_no(mora, VERMELHO), razao=bd.RAZAO_TIMEOUT))
    mundo.desligar(VERMELHO)

    _andar(central, relogio, 6)

    assert [onde for onde, _ in mundo.connects()] == [mora, sobra]


@pytest.mark.parametrize("sobra,mora", [(SALA, QUARTO), (QUARTO, SALA)])
def test_o_adaptador_que_o_kernel_lembrou_vem_primeiro(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio, sobra: str, mora: str,
) -> None:
    mundo.pareado(sobra, VERMELHO, conectado=False, host=False)
    mundo.pareado(mora, VERMELHO, conectado=True)
    central = _central(dono, mundo, relogio)
    central._lembrar_onde_estao()
    mundo.dormindo.add(VERMELHO)
    mundo.desligar(VERMELHO)
    central.religar()
    central._onde_caiu.clear()
    central.pedir_o_religador(VERMELHO)

    _andar(central, relogio, 6)

    assert [onde for onde, _ in mundo.connects()] == [mora, sobra]


@pytest.mark.parametrize("campo", ["Paired", "Trusted", "Bonded"])
def test_so_o_pareado_e_confiavel_e_chamado(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio, campo: str,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False)
    mundo.mesa[_no(SALA, VERMELHO)][bd.APARELHO][campo] = False
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)

    _andar(central, relogio, 70)

    assert mundo.connects() == []


def test_o_que_nao_e_controle_nunca_e_chamado(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.pareado(SALA, VERMELHO, conectado=False, classe=rm.CLASSE_DE_FONE)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)

    _andar(central, relogio, 70)

    assert mundo.connects() == []


def test_o_controle_sem_classe_entra_pelo_icone(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    """O Xbox de hoje fala LE: o BlueZ não dá ``Class``, só o ``Icon``."""
    mundo.pareado(SALA, VERMELHO, conectado=False, classe=None, icone=cr.ICONE_DE_CONTROLE)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERMELHO)

    _andar(central, relogio, 6)

    assert mundo.connects() == [(SALA, VERMELHO)]


_MESAS = {
    "3 cabos e 1 rádio": (("cabo", "cabo", "cabo", "radio"), SALA),
    "1 cabo e 3 rádios": (("radio", "cabo", "radio", "radio"), QUARTO),
    "2 e 2": (("cabo", "radio", "radio", "cabo"), VARANDA),
    "4 rádios": (("radio", "radio", "radio", "radio"), SALA),
}


@pytest.mark.parametrize("mesa", _MESAS)
def test_os_quatro_juntos_um_connect_por_volta_e_so_quem_esta_no_radio(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio, no_cabo: set[str],
    mesa: str,
) -> None:
    transportes, adaptador = _MESAS[mesa]
    pelo_radio = []
    for aparelho, transporte in zip(_NA_ORDEM_DE_P1_A_P4, transportes, strict=True):
        mundo.pareado(adaptador, aparelho, conectado=False)
        if transporte == "cabo":
            no_cabo.add(aparelho)
        else:
            pelo_radio.append(aparelho)
    central = _central(dono, mundo, relogio, no_cabo)
    central.pedir_o_religador(*_NA_ORDEM_DE_P1_A_P4)

    voltas = []
    for _ in range(12):
        relogio.dormir(1.0)
        antes = len(mundo.connects())
        central.religar()
        voltas.append(len(mundo.connects()) - antes)

    assert max(voltas) == 1, voltas
    assert sorted(quem for _, quem in mundo.connects()) == sorted(pelo_radio)
    for aparelho in pelo_radio:
        assert mundo.onde_esta(rm.uniq(aparelho)) == adaptador


def test_so_o_p3_de_pe_e_a_ordem_de_chegada_nao_conta(
    diario: Path, mundo: _Radio, dono: bd.DonoVivo, relogio: rm.Relogio,
) -> None:
    mundo.pareado(SALA, VERDE, conectado=True)
    mundo.pareado(QUARTO, VERMELHO, conectado=False)
    central = _central(dono, mundo, relogio)
    central.pedir_o_religador(VERDE, VERMELHO)
    mundo.dormindo.add(VERMELHO)

    _andar(central, relogio, 6)

    assert mundo.connects() == [(QUARTO, VERMELHO)]


class TestOGestoDeReconectar:
    @pytest.fixture(autouse=True)
    def _sem_kernel(
        self, diario: Path, dono: bd.DonoVivo, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(gr, "tem_hid_no_kernel", lambda _m: False)
        monkeypatch.setattr(bd, "dono", lambda: dono)

    def test_a_lista_traz_cada_controle_uma_vez(self, mundo: _Radio, dono: bd.DonoVivo) -> None:
        mundo.pareado(SALA, VERMELHO, conectado=False, host=False)
        mundo.pareado(QUARTO, VERMELHO, conectado=True)
        mundo.pareado(SALA, AZUL, conectado=False)
        assert dono.ligar()

        assert sorted(gr.dualsenses_do_radio()) == [(VERMELHO, True), (AZUL, False)]

    def test_quem_nao_respondeu_nao_vira_fora(self) -> None:
        assert gr._juntar_o_conectado(False, None) is None
        assert gr._juntar_o_conectado(None, True) is True
        assert gr._juntar_o_conectado(False, False) is False

    def test_o_gesto_acha_o_adaptador_certo(self, mundo: _Radio, dono: bd.DonoVivo) -> None:
        mundo.pareado(SALA, VERMELHO, conectado=False, host=False)
        mundo.pareado(QUARTO, VERMELHO, conectado=False)
        assert dono.ligar()

        assert gr.reconectar(VERMELHO).estado == gr.ESTADO_VOLTOU
        assert mundo.onde_esta(rm.uniq(VERMELHO)) == QUARTO

    def test_o_gesto_nao_chama_quem_nao_esta_pareado_em_lugar_nenhum(
        self, mundo: _Radio, dono: bd.DonoVivo,
    ) -> None:
        mundo.pareado(SALA, VERMELHO, conectado=False)
        mundo.mesa[_no(SALA, VERMELHO)][bd.APARELHO]["Paired"] = False
        assert dono.ligar()

        assert gr.reconectar(VERMELHO).estado == gr.ESTADO_SEM_ALVO
        assert mundo.connects() == []

    def test_o_elo_morto_cai_no_no_conectado(self, mundo: _Radio, dono: bd.DonoVivo) -> None:
        mundo.pareado(SALA, VERMELHO, conectado=False, host=False)
        mundo.pareado(QUARTO, VERMELHO, conectado=True)
        assert dono.ligar()

        assert gr.caminho_do_controle(VERMELHO) == _no(QUARTO, VERMELHO)
        assert gr.esta_conectado(VERMELHO) is True
        assert gr.reconectar(VERMELHO).estado == gr.ESTADO_VOLTOU
        assert mundo.metodos("Disconnect")[0][0] == _no(QUARTO, VERMELHO)

    def test_o_motivo_vai_ao_diario_de_quem_reconecta(
        self, diario: Path, mundo: _Radio, dono: bd.DonoVivo,
    ) -> None:
        mundo.pareado(SALA, VERMELHO, conectado=False)
        mundo.dormindo.add(VERMELHO)
        assert dono.ligar()

        assert gr.reconectar(VERMELHO).estado == gr.ESTADO_SO_O_PS

        linha = [e for e in diario_do_radio.ler(caminhos=[diario])
                 if e.get("chamada") == "Connect"][-1]
        assert linha["quem"] == gr.QUEM
        assert linha["depois"]["mensagem"] == _DORMINDO.mensagem
        assert linha["depois"]["motivo"] == bd.MOTIVO_DORMINDO


def test_o_radio_de_volta_nao_tenta_o_mesmo_controle_duas_vezes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chamados: list[str] = []

    def reconectar(mac: str, **_k: Any) -> gr.Resultado:
        chamados.append(mac)
        return gr.Resultado(gr.ESTADO_VOLTOU, gr.FRASE_VOLTOU, mac)

    monkeypatch.setattr(gr, "dualsenses_do_radio", lambda **_k: [
        (VERMELHO, True), (VERMELHO, True), (AZUL, True)])
    monkeypatch.setattr(gr, "reconectar", reconectar)

    class Ctx:
        mesa: list[dict[str, str]] = []  # noqa: RUF012

    assert perfil.o_radio_de_volta(Ctx()) == (2, 0)
    assert chamados == [VERMELHO, AZUL]


def test_o_reconectar_nao_chama_quem_nao_esta_ligado_a_este_pc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O «Reconectar controles» só toca o elo que o BlueZ diz ligado aqui: o pareado fora do ar
    pode estar noutro computador, e o ``Connect`` daqui o tiraria de lá.

    D-0412-O-RECONECTAR-SO-TOCA-O-ELO-DESTE-PC.
    """
    chamados: list[str] = []

    def reconectar(mac: str, **_k: Any) -> gr.Resultado:
        chamados.append(mac)
        return gr.Resultado(gr.ESTADO_VOLTOU, gr.FRASE_VOLTOU, mac)

    monkeypatch.setattr(gr, "dualsenses_do_radio", lambda **_k: [
        (VERMELHO, True), (AZUL, False), (VERDE, None)])
    monkeypatch.setattr(gr, "reconectar", reconectar)

    class Ctx:
        mesa: list[dict[str, str]] = []  # noqa: RUF012

    assert perfil.o_radio_de_volta(Ctx()) == (1, 0)
    assert chamados == [VERMELHO]


@pytest.mark.parametrize("escrita,motivo", [
    (bd.Escrita(True), ""),
    (bd.Escrita(False, "org.bluez.Error.Failed", "br-connection-create-socket"),
     bd.MOTIVO_DORMINDO),
    (bd.Escrita(False, "org.bluez.Error.Failed", "Page Timeout"), bd.MOTIVO_DORMINDO),
    (bd.Escrita(False, "org.bluez.Error.Failed", "Host is down"), bd.MOTIVO_DORMINDO),
    (bd.Escrita(False, "", "Timeout was reached"), bd.MOTIVO_DORMINDO),
    (bd.Escrita(False, "org.freedesktop.DBus.Error.NoReply", ""), bd.MOTIVO_DORMINDO),
    (bd.Escrita(False, "org.bluez.Error.AuthenticationFailed", ""), bd.MOTIVO_CHAVE_VELHA),
    (bd.Escrita(False, "org.bluez.Error.Failed", "br-connection-key-missing"),
     bd.MOTIVO_CHAVE_VELHA),
    (bd.Escrita(False, "org.bluez.Error.AlreadyConnected", ""), bd.MOTIVO_JA_CONECTADO),
    (bd.Escrita(False, "org.bluez.Error.Failed", "br-connection-refused"), bd.MOTIVO_NOUTRO_HOST),
    (bd.Escrita(False, "org.bluez.Error.Failed", "Connection refused (111)"),
     bd.MOTIVO_NOUTRO_HOST),
    (bd.Escrita(False, "org.bluez.Error.NotReady", "Resource Not Ready"), bd.MOTIVO_ADAPTADOR),
    (bd.Escrita(False, "org.bluez.Error.Failed", ""), bd.MOTIVO_ADAPTADOR),
])
def test_o_motivo_do_connect(escrita: bd.Escrita, motivo: str) -> None:
    assert bd.motivo_do_connect(escrita) == motivo


class _DonoQueChega:
    """O ``Device1`` que a varredura publica aos poucos."""

    atende_o_proprio_pareamento = True

    def __init__(self, depois_de: int) -> None:
        self.perguntas = 0
        self.depois_de = depois_de

    def caminho_do_aparelho(self, _alvo: str, *, adaptador: str | None = None) -> str | None:
        self.perguntas += 1
        return "/org/bluez/hci7/dev_X" if self.perguntas > self.depois_de else None

    def parear(self, no: str, **_k: Any) -> bd.Escrita:
        return bd.Escrita(True)


def _janela_aberta(dono: Any) -> gp.JanelaDeBusca:
    janela = gp.JanelaDeBusca(SALA, 5, dono=dono)
    janela._dono = dono
    janela._fim = time.monotonic() + 60.0
    return janela


def test_o_parear_espera_o_objeto_chegar(
    diario: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gp, "PASSO_DA_ESPERA_DO_OBJETO_S", 0.01)
    dono = _DonoQueChega(depois_de=3)

    desfecho = _janela_aberta(dono)._parear_pelo_dono(dono, VERMELHO, "x")

    assert desfecho.estado == gp.ESTADO_PAREOU
    assert dono.perguntas == 4


def test_o_parear_desiste_no_prazo(diario: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gp, "PASSO_DA_ESPERA_DO_OBJETO_S", 0.01)
    monkeypatch.setattr(gp, "ESPERA_DO_OBJETO_S", 0.05)
    dono = _DonoQueChega(depois_de=10_000)

    assert _janela_aberta(dono)._parear_pelo_dono(dono, VERMELHO, "x").estado == gp.ESTADO_NAO_DEU


def test_a_janela_que_fecha_nao_espera_o_objeto(
    diario: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    dono = _DonoQueChega(depois_de=10_000)
    janela = _janela_aberta(dono)
    janela._fechada = True
    t0 = time.monotonic()

    assert janela._esperar_o_objeto(dono, VERMELHO) is None
    assert time.monotonic() - t0 < 1.0
