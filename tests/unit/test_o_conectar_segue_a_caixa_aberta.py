from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import bluez_dbus as bd
from hefesto_dualsense4unix.integrations import central_do_radio as cr
from hefesto_dualsense4unix.integrations import diario_do_radio
from hefesto_dualsense4unix.integrations import gesto_de_pareamento as gp
from tests.unit import radio_de_mentira as rm
from tests.unit.radio_de_mentira import AZUL, QUARTO, ROXO, SALA, VARANDA, VERDE, VERMELHO
from tests.unit.apoio_a_caixa_fica_onde_foi_aberta import CHIP, _cartao
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import (
    Ensaio,
    BuscaDePe,
    PonteQueVaiAoDaemon,
    id_da_tela,
    mundo_da_madrugada,
    onde_buscou,
    onde_pareou,
    preparar_a_tela,
    preparar_o_diario,
)

TRES = (SALA, QUARTO, VARANDA)
PARES = [(busca, chip) for busca in TRES for chip in TRES if busca != chip]
MOVERES = [(destino, chip) for destino in (QUARTO, VARANDA) for chip in TRES if chip != destino]
FORA_DA_MAQUINA = "aa:bb:cc:00:00:d4"


@pytest.fixture()
def diario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return preparar_o_diario(tmp_path, monkeypatch)


@pytest.fixture()
def a08(monkeypatch: pytest.MonkeyPatch) -> Any:
    return preparar_a_tela(monkeypatch)


class Mesa:
    def __init__(self, mundo: rm.RadioDeMentira, **extra: Any) -> None:
        self.mundo, self.relogio = mundo, rm.Relogio()
        self.dono = bd.DonoVivo(mundo)
        assert self.dono.ligar()
        self.central = cr.CentralDoRadio(
            dono=self.dono, onde_esta=mundo.onde_esta, movimento=mundo.hz,
            esquecer_na_ponte=mundo.esquecer_na_ponte, relogio=self.relogio,
            dormir=self.relogio.dormir, sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"},
            **extra)
        self.ponte = PonteQueVaiAoDaemon(self.central)

    def chip(self, destino: str) -> dict[str, Any]:
        resposta = self.ponte.resultado("radio.mover", destino=destino)
        assert isinstance(resposta, dict)
        return resposta

    def no_gesto(self) -> cr.Movimento:
        (movimento,) = [m for m in self.central.movimentos() if m.em_curso]
        assert movimento.passo == cr.PASSO_GESTO, movimento
        return movimento

    def esperar(self, teto: float = 15.0) -> tuple[cr.Movimento, ...]:
        fim = time.monotonic() + teto
        while time.monotonic() < fim:
            movimentos = self.central.movimentos()
            if movimentos and not any(m.em_curso for m in movimentos):
                return movimentos
            time.sleep(0.01)
        raise AssertionError(f"a central não terminou: {self.central.movimentos()}")

    def de(self, aparelho: str) -> cr.Movimento:
        movimento = self.central.movimento_de(aparelho)
        assert movimento is not None, self.central.movimentos()
        return movimento

    def objeto(self, adaptador: str, aparelho: str) -> dict[str, Any]:
        objeto = self.mundo.objeto(adaptador, aparelho)
        assert objeto is not None, (adaptador, aparelho)
        return objeto

    def fechar(self) -> None:
        self.central.fechar(espera=5.0)
        self.dono.fechar()


@pytest.fixture()
def fechar() -> Iterator[list[Any]]:
    abertos: list[Any] = []
    yield abertos
    for coisa in reversed(abertos):
        coisa()


def _a_janela_de_cada_um_fechou(mundo: rm.RadioDeMentira) -> None:
    for adaptador in TRES:
        assert mundo.propriedade_do_adaptador(adaptador, "Discovering") is False, adaptador
        assert mundo.propriedade_do_adaptador(adaptador, "Pairable") is False, adaptador


def _o_conectar_no_gesto(mesa: Mesa, busca: BuscaDePe, onde: str) -> cr.Movimento:
    assert mesa.central.comecar_a_conectar(onde).estado == cr.ESPERANDO
    assert busca.dentro.wait(5.0), "a central não abriu a janela"
    movimento = mesa.no_gesto()
    assert (movimento.aparelho, movimento.destino) == (cr.CONECTANDO, onde)
    return movimento


def _o_mover_no_gesto(mesa: Mesa, busca: BuscaDePe, destino: str) -> cr.Movimento:
    assert mesa.central.comecar_a_mover(VERMELHO, destino).estado == cr.ESPERANDO
    assert busca.dentro.wait(5.0), "a central não abriu a janela"
    movimento = mesa.no_gesto()
    assert (movimento.aparelho, movimento.destino, movimento.origens) == (
        VERMELHO, destino, (SALA,))
    return movimento


@pytest.mark.parametrize(("onde_busca", "chip"), PARES)
def test_o_chip_leva_a_busca_do_conectar_para_o_adaptador_dele(
    diario: Path, fechar: list[Any], onde_busca: str, chip: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, onde_busca)

    resposta = mesa.chip(chip)
    assert resposta["status"] == "ok", resposta
    assert (resposta["movimento"]["aparelho"], resposta["movimento"]["destino"]) == (
        cr.CONECTANDO, chip)

    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, chip), fim
    assert onde_buscou(mesa.mundo) == [rm.HCIS[onde_busca], rm.HCIS[chip]]
    assert onde_pareou(mesa.mundo) == [rm.HCIS[chip]]
    assert mesa.mundo.onde_esta(rm.uniq(VERDE)) == chip
    _a_janela_de_cada_um_fechou(mesa.mundo)


def test_a_janela_e_o_prazo_recomecam_no_destino_novo(diario: Path, fechar: list[Any]) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    fins: list[cr.Movimento] = []
    fio = threading.Thread(target=lambda: fins.append(mesa.central.conectar(SALA)),
                           name="hefesto-central-mover")
    fio.start()
    fechar.append(lambda: fio.join(timeout=15.0))
    assert busca.dentro.wait(5.0), "a central não abriu a janela"
    antes = mesa.no_gesto()
    mesa.relogio.agora = antes.comecou + 50.0

    assert mesa.chip(VARANDA)["status"] == "ok"
    mesa.mundo.pair_mente = True
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE, depois_de=25.0)
    busca.soltar()
    fio.join(timeout=15.0)

    (pendente,) = fins
    assert (pendente.estado, pendente.passo, pendente.motivo, pendente.destino) == (
        cr.ESPERANDO, cr.PASSO_CONFERINDO, cr.MOTIVO_SEM_CONFIRMACAO, VARANDA), pendente
    assert pendente.comecou >= antes.comecou + 50.0, "o prazo não recomeçou com a janela"
    assert pendente.quando > antes.quando, "o «quando» da tela não recomeçou"
    assert onde_pareou(mesa.mundo) == [rm.HCIS[VARANDA]]


@pytest.mark.parametrize(("onde_busca", "chip"), PARES)
def test_o_ultimo_clique_do_usuario_vence(
    diario: Path, fechar: list[Any], onde_busca: str, chip: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, onde_busca)
    terceiro = next(a for a in TRES if a not in (onde_busca, chip))

    assert mesa.chip(chip)["status"] == "ok"
    assert mesa.chip(onde_busca)["status"] == "ok"
    assert mesa.chip(chip)["status"] == "ok"
    assert mesa.chip(terceiro)["status"] == "ok"
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.destino) == (cr.CHEGOU, terceiro), fim
    assert onde_buscou(mesa.mundo) == [rm.HCIS[onde_busca], rm.HCIS[terceiro]]


def test_o_chip_no_ultimo_instante_da_janela_ainda_leva_a_busca(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    antes = _o_conectar_no_gesto(mesa, busca, SALA)
    mesa.relogio.agora = antes.comecou + gp.SEGUNDOS_MAX

    assert mesa.chip(QUARTO)["status"] == "ok"
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, QUARTO), fim
    assert onde_buscou(mesa.mundo) == [rm.HCIS[SALA], rm.HCIS[QUARTO]]


def test_o_controle_que_aparece_junto_com_o_chip_pareia_no_adaptador_do_chip(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, SALA)

    assert mesa.chip(QUARTO)["status"] == "ok"
    mesa.mundo.segurar_ps_create(VERDE)
    assert mesa.mundo.objeto(SALA, VERDE) is not None, "a janela da sala não o achou"
    mesa.relogio.agendar(1.0, rm.o_clique_no_parear(mesa.central, VERDE))
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, QUARTO), fim
    assert onde_pareou(mesa.mundo) == [rm.HCIS[QUARTO]]


class JanelaDePe:
    @property
    def aberta(self) -> bool:
        return True

    def abrir_a_janela(self) -> str:
        return ""

    def candidatos(self) -> tuple[Any, ...]:
        return ()

    def parear(self, endereco: str) -> gp.Resultado:
        raise AssertionError("esta régua não pareia")

    def fechar(self) -> None:
        return None


def test_a_janela_que_um_pedido_desfeito_interrompeu_recomeca(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    no_gesto = mesa.central._guardar(cr.Movimento(
        cr.CONECTANDO, SALA, cr.ESPERANDO, cr.PASSO_GESTO, comecou=mesa.relogio()))
    comeco = mesa.relogio()
    assert mesa.central._sem_gesto(no_gesto, JanelaDePe(), comeco, gp.SEGUNDOS_MAX) is None
    assert mesa.central.movimentos() == (no_gesto,)

    mesa.relogio.agora = comeco + gp.SEGUNDOS_MAX
    fim = mesa.central._sem_gesto(no_gesto, JanelaDePe(), comeco, gp.SEGUNDOS_MAX)
    assert fim is not None and (fim.estado, fim.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_SEM_GESTO)


def test_voltar_ao_chip_da_busca_desfaz_o_pedido(diario: Path, fechar: list[Any]) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, QUARTO)

    assert mesa.chip(VARANDA)["status"] == "ok"
    assert mesa.chip(QUARTO)["status"] == "ok"
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.destino) == (cr.CHEGOU, QUARTO), fim
    assert onde_buscou(mesa.mundo) == [rm.HCIS[QUARTO]], "a janela andou sem pedido"


def test_o_pedido_que_a_busca_nao_atendeu_nao_vale_para_a_proxima(
    diario: Path, fechar: list[Any],
) -> None:
    mundo = mundo_da_madrugada()
    mundo.pareado(VARANDA, ROXO, conectado=False)
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, SALA)

    assert mesa.chip(QUARTO)["status"] == "ok"
    mundo.apertar_ps(ROXO)
    busca.soltar()
    (voltou,) = mesa.esperar()
    assert (voltou.estado, voltou.motivo, voltou.aparelho) == (
        cr.CHEGOU, cr.MOTIVO_PELO_PAREAMENTO_ANTIGO, ROXO), voltou

    rm.o_usuario_pareia(mesa.relogio, mundo, mesa.central, VERDE)
    fim = mesa.central.conectar(VARANDA)
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, VARANDA), fim
    assert onde_buscou(mundo) == [rm.HCIS[SALA], rm.HCIS[VARANDA]]


@pytest.mark.parametrize(("onde_busca", "chip"), PARES)
def test_a_tela_mostra_a_busca_no_adaptador_do_chip(
    diario: Path, a08: Any, monkeypatch: pytest.MonkeyPatch, onde_busca: str, chip: str,
) -> None:
    mundo = mundo_da_madrugada()
    relogio = rm.Relogio()
    ensaio = Ensaio(a08, monkeypatch, mundo, relogio)
    busca = BuscaDePe(relogio)
    try:
        ensaio.cena()
        ensaio.gesto("escolher-adaptador", alvo=id_da_tela(onde_busca))
        assert busca.dentro.wait(5.0), "a central não abriu a janela"

        ensaio.cena()
        assert ensaio.gesto("escolher-adaptador", alvo=id_da_tela(chip)) == {"armou": True}
        assert ensaio.ponte.chamadas[-1] == ("radio.mover", {"destino": id_da_tela(chip)})
        de_pe = BuscaDePe(relogio)
        busca.soltar()
        assert de_pe.dentro.wait(5.0), "a janela nova não abriu"
        busca = de_pe
        assert onde_buscou(mundo) == [rm.HCIS[onde_busca], rm.HCIS[chip]]

        campos = ensaio.tique()
        cena = dict(a08._CENA_NA_TELA)
        assert cena["ocupado"] is True
        assert cena["aberto"] == cena["destino_do_conectar"] == id_da_tela(chip)
        acesos = [lid for aceso, lid in CHIP.findall(campos["radio-moldes"]) if aceso == "true"]
        assert acesos == [id_da_tela(chip)]
        _a_busca_acende_so_no(campos, a08, chip)
    finally:
        busca.soltar()
        ensaio.fechar()


@pytest.mark.parametrize(("destino", "chip"), MOVERES)
def test_o_chip_leva_o_mover_do_mesmo_controle(
    diario: Path, fechar: list[Any], destino: str, chip: str,
) -> None:
    mundo = mundo_da_madrugada()
    mundo.escrever(rm.no_de(SALA, VERMELHO), bd.APARELHO, "Alias", "s", "Lia", espera=1.0)
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_mover_no_gesto(mesa, busca, destino)

    resposta = mesa.chip(chip)
    assert resposta["status"] == "ok", resposta
    assert (resposta["movimento"]["aparelho"], resposta["movimento"]["destino"]) == (
        VERMELHO, chip)

    mesa.relogio.agendar(1.0, lambda: mundo.segurar_ps_create(VERDE))
    mesa.relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERMELHO, chip), fim
    assert chip not in fim.origens, "o destino novo ficou como origem"
    assert fim.nome == "Lia"
    assert [(c.rsplit("/", 1)[0], bd.endereco_do_aparelho(c)) for c, _a in mundo.metodos("Pair")
            ] == [(rm.HCIS[chip], VERMELHO)]
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == chip
    assert mesa.objeto(chip, VERMELHO)["Alias"] == "Lia"
    assert onde_buscou(mundo) == [rm.HCIS[destino], rm.HCIS[chip]]
    _a_janela_de_cada_um_fechou(mundo)


def test_o_mesmo_controle_pedido_de_novo_tambem_segue_a_caixa(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_mover_no_gesto(mesa, busca, QUARTO)

    resposta = mesa.ponte.resultado("radio.mover", aparelho=rm.uniq(VERMELHO), destino=VARANDA)
    assert resposta["status"] == "ok", resposta
    mesa.relogio.agendar(2.0, lambda: mesa.mundo.segurar_ps_create(VERMELHO))
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERMELHO, VARANDA), fim


def test_o_destino_novo_nao_vira_origem(diario: Path, fechar: list[Any]) -> None:
    mundo = mundo_da_madrugada()
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    fins: list[cr.Movimento] = []
    fio = threading.Thread(target=lambda: fins.append(mesa.central.mover(VERMELHO, QUARTO)),
                           name="hefesto-central-mover")
    fio.start()
    assert busca.dentro.wait(5.0)
    assert mesa.chip(SALA)["status"] == "ok"
    mundo.fisicos[VERMELHO].hz = 0.0
    mesa.relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    busca.soltar()
    fio.join(timeout=15.0)

    (pendente,) = fins
    assert (pendente.estado, pendente.passo, pendente.destino) == (
        cr.ESPERANDO, cr.PASSO_CONFERINDO, SALA), pendente
    assert SALA not in pendente.origens
    mesa.central.vigiar()
    assert mesa.de(VERMELHO).estado == cr.ESPERANDO, "a vigia disse «voltou»"
    mundo.fisicos[VERMELHO].hz = 250.0
    mesa.central.vigiar()
    fim = mesa.de(VERMELHO)
    assert (fim.estado, fim.destino) == (cr.CHEGOU, SALA), fim


def test_outro_aparelho_e_adaptador_fora_da_maquina_seguem_recusados(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_mover_no_gesto(mesa, busca, QUARTO)

    assert mesa.ponte.resultado("radio.mover", aparelho=rm.uniq(AZUL),
                                destino=VARANDA)["status"] == "ocupado"
    assert mesa.chip(FORA_DA_MAQUINA)["status"] == "ocupado"
    busca.soltar()
    mesa.esperar()
    assert onde_buscou(mesa.mundo) == [rm.HCIS[QUARTO]]

    mesa2 = Mesa(mundo_da_madrugada())
    fechar.append(mesa2.fechar)
    busca2 = BuscaDePe(mesa2.relogio)
    fechar.append(busca2.soltar)
    _o_conectar_no_gesto(mesa2, busca2, QUARTO)
    assert mesa2.ponte.resultado("radio.mover", aparelho=rm.uniq(AZUL),
                                 destino=VARANDA)["status"] == "ocupado"
    busca2.soltar()
    mesa2.esperar()
    assert onde_buscou(mesa2.mundo) == [rm.HCIS[QUARTO]]


@pytest.mark.parametrize("passo", [cr.PASSO_PAREANDO, cr.PASSO_CONFERINDO])
def test_depois_do_gesto_o_destino_nao_muda(diario: Path, fechar: list[Any], passo: str) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    em_voo = mesa.central._guardar(cr.Movimento(
        VERDE, QUARTO, cr.ESPERANDO, passo, pareou_no_destino=passo == cr.PASSO_CONFERINDO,
        comecou=mesa.relogio()))
    assert mesa.chip(VARANDA)["status"] == "ocupado"
    assert mesa.central.movimento_de(VERDE) == em_voo


def _o_verde_pareou_e_nao_conectou(mesa: Mesa, destino: str) -> cr.Movimento:
    mesa.mundo.pair_mente = True
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    feito = mesa.central.conectar(destino)
    assert (feito.estado, feito.passo, feito.aparelho) == (
        cr.ESPERANDO, cr.PASSO_CONFERINDO, VERDE)
    assert mesa.objeto(destino, VERDE)["Paired"] is True
    return feito


def _sem_a_trava(trabalho: Any) -> None:
    with diario_do_radio.trava_do_radio("vigia"):
        fio = threading.Thread(target=trabalho, name="hefesto-central-vigia")
        fio.start()
        fio.join(timeout=10.0)
        assert not fio.is_alive()


@pytest.mark.parametrize("destino", TRES)
def test_o_nao_chegou_sem_a_trava_deve_a_meia_chave_e_o_usuario_sai_na_faxina(
    diario: Path, fechar: list[Any], destino: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2)
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, destino)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S

    _sem_a_trava(mesa.central.vigiar)
    fim = mesa.de(VERDE)
    assert (fim.estado, fim.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_PRAZO)
    assert not mesa.central.em_curso
    assert mesa.mundo.lapides == [], "a chave saiu sem a trava"

    assert mesa.central.tirar_as_meias_chaves() == ((destino, VERDE),)
    assert mesa.mundo.objeto(destino, VERDE) is None, "a meia chave ficou no adaptador"
    assert mesa.mundo.lapides == [(destino, VERDE)]
    assert mesa.mundo.objeto(SALA, VERMELHO) is not None
    assert mesa.mundo.objeto(SALA, AZUL) is not None
    assert mesa.central.tirar_as_meias_chaves() == (), "a mesma chave saiu duas vezes"


class NomesEmMemoria:
    def ler(self) -> dict[str, str]:
        return {}

    def gravar(self, aparelho: str, nome: str | None) -> bool:
        return True


def test_o_fio_da_faxina_paga_a_meia_chave_devida_sozinho(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2, nomes=NomesEmMemoria())
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, VARANDA)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S
    _sem_a_trava(mesa.central.vigiar)
    assert mesa.mundo.objeto(VARANDA, VERDE) is not None

    mesa.central.comecar_a_faxina(intervalo_s=60.0)
    fim = time.monotonic() + 10.0
    while mesa.mundo.objeto(VARANDA, VERDE) is not None and time.monotonic() < fim:
        time.sleep(0.05)
    assert mesa.mundo.objeto(VARANDA, VERDE) is None, "o fio da faxina não pagou a dívida"
    assert mesa.mundo.lapides == [(VARANDA, VERDE)]


@pytest.mark.parametrize("destino", TRES)
def test_a_meia_chave_devida_sai_antes_do_conectar_seguinte_ali(
    diario: Path, fechar: list[Any], destino: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2)
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, destino)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S
    _sem_a_trava(mesa.central.vigiar)
    assert mesa.de(VERDE).estado == cr.NAO_CHEGOU

    mesa.mundo.pair_mente = False
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    fim = mesa.central.conectar(destino)
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, destino), fim
    assert mesa.mundo.lapides == [(destino, VERDE)]
    assert mesa.mundo.onde_esta(rm.uniq(VERDE)) == destino


@pytest.mark.parametrize("quem", ["conectar", "mover"])
@pytest.mark.parametrize("destino", (QUARTO, VARANDA))
def test_o_falhou_depois_do_pair_tira_a_meia_chave(
    diario: Path, fechar: list[Any], destino: str, quem: str,
) -> None:
    mundo = mundo_da_madrugada()
    mundo.pair_mente = True
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)

    def quebrou(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("o BlueZ caiu no meio")

    mesa.central._dar_o_nome = quebrou  # type: ignore[method-assign]
    alvo = VERDE if quem == "conectar" else VERMELHO
    rm.o_usuario_pareia(mesa.relogio, mundo, mesa.central, alvo)
    fim = (mesa.central.conectar(destino) if quem == "conectar"
           else mesa.central.mover(VERMELHO, destino))
    assert (fim.estado, fim.motivo, fim.aparelho) == (cr.NAO_CHEGOU, cr.MOTIVO_FALHOU, alvo)
    assert mundo.objeto(destino, alvo) is None, "a meia chave ficou no destino"
    assert (destino, alvo) in mundo.lapides
    assert mesa.central.tirar_as_meias_chaves() == ()


def test_a_vigia_que_levanta_no_prazo_deve_a_meia_chave(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, QUARTO)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S

    def quebrou(*_a: Any, **_k: Any) -> bool:
        raise RuntimeError("o BlueZ caiu no meio")

    mesa.central._chegou = quebrou  # type: ignore[method-assign]
    mesa.central.vigiar()
    fim = mesa.de(VERDE)
    assert (fim.estado, fim.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_PRAZO)
    assert mesa.central.tirar_as_meias_chaves() == ((QUARTO, VERDE),)
    assert mesa.mundo.objeto(QUARTO, VERDE) is None


def test_a_chave_devida_de_quem_conectou_depois_nao_sai(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2)
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, QUARTO)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S
    _sem_a_trava(mesa.central.vigiar)

    mesa.mundo.fisicos[VERDE].host = QUARTO
    mesa.mundo.apertar_ps(VERDE)
    assert mesa.mundo.onde_esta(rm.uniq(VERDE)) == QUARTO
    assert mesa.central.tirar_as_meias_chaves() == ()
    assert mesa.mundo.objeto(QUARTO, VERDE) is not None and mesa.mundo.lapides == []


@pytest.mark.parametrize("quem", ["conectar", "mover"])
def test_a_janela_de_antes_fecha_no_pedido_sem_esperar_o_gesto(
    diario: Path, fechar: list[Any], quem: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    if quem == "conectar":
        _o_conectar_no_gesto(mesa, busca, QUARTO)
    else:
        _o_mover_no_gesto(mesa, busca, QUARTO)

    assert mesa.chip(VARANDA)["status"] == "ok"
    de_pe = BuscaDePe(mesa.relogio)
    fechar.append(de_pe.soltar)
    busca.soltar()
    assert de_pe.dentro.wait(5.0), "a janela nova não abriu"
    assert onde_buscou(mesa.mundo) == [rm.HCIS[QUARTO], rm.HCIS[VARANDA]]
    assert mesa.mundo.propriedade_do_adaptador(QUARTO, "Discovering") is False
    assert mesa.mundo.propriedade_do_adaptador(VARANDA, "Discovering") is True
    assert mesa.no_gesto().destino == VARANDA


class PonteQueSegura:
    def __init__(self, mundo: rm.RadioDeMentira, onde: str) -> None:
        self.mundo, self.onde = mundo, onde
        self.dentro, self.portao = threading.Event(), threading.Event()

    def __call__(self, adaptador: str, aparelho: str) -> tuple[bool, str]:
        if adaptador == self.onde and not self.portao.is_set():
            self.dentro.set()
            self.portao.wait(30.0)
        return self.mundo.esquecer_na_ponte(adaptador, aparelho)

    def soltar(self) -> None:
        self.portao.set()


@pytest.mark.parametrize(("passo", "segura_em", "buscou"), [
    (cr.PASSO_PREPARANDO, QUARTO, [VARANDA]),
    (cr.PASSO_DESLIGANDO, SALA, [QUARTO, VARANDA]),
])
def test_o_chip_antes_do_gesto_leva_o_mover_e_so_pareia_no_destino_novo(
    diario: Path, fechar: list[Any], passo: str, segura_em: str, buscou: list[str],
) -> None:
    mundo = mundo_da_madrugada()
    mundo.pareado(QUARTO, VERMELHO, conectado=False, host=False)
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    ponte = PonteQueSegura(mundo, segura_em)
    fechar.append(ponte.soltar)
    mesa.central._esquecer_na_ponte = ponte
    assert mesa.central.comecar_a_mover(VERMELHO, QUARTO).estado == cr.ESPERANDO
    assert ponte.dentro.wait(5.0), "o «Mover» não chegou ao passo"
    assert mesa.de(VERMELHO).passo == passo

    resposta = mesa.chip(VARANDA)
    assert resposta["status"] == "ok", resposta
    mesa.relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    ponte.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERMELHO, VARANDA), fim
    assert onde_buscou(mundo) == [rm.HCIS[b] for b in buscou]
    buscas = [(m, onde) for m, onde, _q in mundo.linha_do_tempo
              if m in ("StartDiscovery", "StopDiscovery")]
    for antes in buscou[:-1]:
        assert buscas.index(("StopDiscovery", antes)) < buscas.index(("StartDiscovery", VARANDA))
    assert onde_pareou(mundo) == [rm.HCIS[VARANDA]]
    assert mundo.objeto(QUARTO, VERMELHO) is None and mundo.objeto(SALA, VERMELHO) is None


def test_o_mover_que_muda_de_destino_tira_a_sobra_dele_no_destino_novo(
    diario: Path, fechar: list[Any],
) -> None:
    mundo = mundo_da_madrugada()
    mundo._achar(VARANDA, mundo.fisicos[VERMELHO])
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_mover_no_gesto(mesa, busca, QUARTO)

    assert mesa.chip(VARANDA)["status"] == "ok"
    mesa.relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERMELHO, VARANDA), fim
    assert onde_pareou(mundo) == [rm.HCIS[VARANDA]]


def test_o_conectar_que_muda_de_destino_ignora_o_que_o_destino_novo_ja_conhecia(
    diario: Path, fechar: list[Any],
) -> None:
    mundo = mundo_da_madrugada()
    mundo.fisicos[ROXO] = rm.Fisico(ROXO, rm.CLASSE_DE_CONTROLE)
    mundo._achar(VARANDA, mundo.fisicos[ROXO])
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, QUARTO)

    assert mesa.chip(VARANDA)["status"] == "ok"
    rm.o_usuario_pareia(mesa.relogio, mundo, mesa.central, VERDE)
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, VARANDA), fim
    assert [bd.endereco_do_aparelho(c) for c, _a in mundo.metodos("Pair")] == [VERDE]


@pytest.mark.parametrize(("onde_busca", "chip"), PARES)
def test_o_clique_de_volta_pela_tela_desfaz_o_pedido_que_a_busca_ainda_nao_levou(
    diario: Path, a08: Any, monkeypatch: pytest.MonkeyPatch, onde_busca: str, chip: str,
) -> None:
    mundo = mundo_da_madrugada()
    relogio = rm.Relogio()
    ensaio = Ensaio(a08, monkeypatch, mundo, relogio)
    busca = BuscaDePe(relogio)
    try:
        ensaio.cena()
        ensaio.gesto("escolher-adaptador", alvo=id_da_tela(onde_busca))
        assert busca.dentro.wait(5.0), "a central não abriu a janela"
        ensaio.cena()
        assert ensaio.gesto("escolher-adaptador", alvo=id_da_tela(chip)) == {"armou": True}

        campos = ensaio.tique()
        _a_busca_acende_so_no(campos, a08, chip)

        assert ensaio.gesto("escolher-adaptador", alvo=id_da_tela(onde_busca)) == {
            "armou": True}
        assert ensaio.ponte.chamadas[-1] == (
            "radio.mover", {"destino": id_da_tela(onde_busca)}), "o clique de volta não chegou"
        rm.o_usuario_pareia(relogio, mundo, ensaio.central, VERDE)
        busca.soltar()
        ensaio.esperar_a_central()
        assert onde_buscou(mundo) == [rm.HCIS[onde_busca]], "a busca foi para o chip desfeito"
        assert onde_pareou(mundo) == [rm.HCIS[onde_busca]]
        assert ensaio.cena()["aberto"] == id_da_tela(onde_busca)
    finally:
        busca.soltar()
        ensaio.fechar()


def _a_busca_acende_so_no(campos: dict[str, Any], a08: Any, adaptador: str) -> None:
    ids = [lug["id"] for lug in a08._CENA_NA_TELA["lugares"]]
    assert campos["radio-conectando"] == [
        "sim" if lid == id_da_tela(adaptador) else "" for lid in ids]
    for outro in TRES:
        cartao = _cartao(campos["radio-sala"], id_da_tela(outro))
        assert ("buscando" in cartao.split('"', 2)[1].split()) == (outro == adaptador), outro


def _o_bluetoothd_sai(mundo: rm.RadioDeMentira) -> None:
    mundo.bluez_de_pe = False
    mundo._emitir(bd.Sinal("dono", dono_novo=""))


def _o_bluetoothd_volta(mesa: Mesa) -> None:
    mesa.mundo.bluez_de_pe = True
    mesa.mundo._emitir(bd.Sinal("dono", dono_novo=rm.RadioDeMentira.DONO_DO_BLUEZ))
    fim = time.monotonic() + 5.0
    while mesa.dono.caminhos() is None and time.monotonic() < fim:
        time.sleep(0.01)
    assert mesa.dono.caminhos() is not None, "o dono não refotografou"


@pytest.mark.parametrize("quando_cala", ["no_veredito", "no_pagamento"])
def test_nao_sei_do_radio_nao_paga_a_meia_chave(
    diario: Path, fechar: list[Any], quando_cala: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2)
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, QUARTO)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S
    if quando_cala == "no_veredito":
        _o_bluetoothd_sai(mesa.mundo)
        mesa.central.vigiar()
    else:
        _sem_a_trava(mesa.central.vigiar)
        _o_bluetoothd_sai(mesa.mundo)
        assert mesa.central.tirar_as_meias_chaves() == ()
    fim = mesa.de(VERDE)
    assert (fim.estado, fim.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_PRAZO)
    assert mesa.mundo.lapides == []

    _o_bluetoothd_volta(mesa)
    assert mesa.central.tirar_as_meias_chaves() == ((QUARTO, VERDE),)
    assert mesa.mundo.objeto(QUARTO, VERDE) is None, "a meia chave ficou no adaptador"
    assert mesa.mundo.lapides == [(QUARTO, VERDE)]


def test_a_chave_que_nao_sumiu_nao_conta_como_paga(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2)
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, QUARTO)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S
    _sem_a_trava(mesa.central.vigiar)

    mesa.central._esquecer = lambda _dono, _adaptador, _aparelho: False  # type: ignore[method-assign,assignment]
    assert mesa.central.tirar_as_meias_chaves() == ()
    assert mesa.mundo.objeto(QUARTO, VERDE) is not None
    del mesa.central._esquecer
    assert mesa.central.tirar_as_meias_chaves() == ((QUARTO, VERDE),)
    assert mesa.mundo.objeto(QUARTO, VERDE) is None
    pagas = [e for e in diario_do_radio.ler(caminhos=[diario])
             if e["o_que"] == cr.ESQUECEU_A_MEIA_CHAVE]
    assert len(pagas) == 1, pagas


class TentativaPresa:
    def __init__(self, mesa: Any, motivo: str) -> None:
        self.central, self.motivo = mesa.central, motivo
        self.dentro, self.portao = threading.Event(), threading.Event()
        self.janela = threading.Event()
        mesa.relogio.durante = self._segurar

    def _segurar(self) -> None:
        if threading.current_thread().name != "hefesto-central-mover":
            return
        if self.dentro.is_set() and any(
                m.em_curso and m.passo == cr.PASSO_GESTO for m in self.central.movimentos()):
            self.janela.wait(30.0)
            return
        if self.portao.is_set():
            return
        if any(m.em_curso and m.passo == cr.PASSO_CONFERINDO and m.motivo == self.motivo
               for m in self.central.movimentos()):
            self.dentro.set()
            self.portao.wait(30.0)

    def soltar(self) -> None:
        self.portao.set()
        self.janela.set()


def _a_tentativa_presa(mesa: Any, motivo: str, onde: str, fechar: list[Any]) -> TentativaPresa:
    mesa.mundo.pair_mente = True
    presa = TentativaPresa(mesa, motivo)
    fechar.append(presa.soltar)
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    assert mesa.central.comecar_a_conectar(onde).estado == cr.ESPERANDO
    assert presa.dentro.wait(5.0), mesa.central.movimentos()
    mesa.mundo.pair_mente = False
    return presa


MOMENTOS = {"conferindo": "", "sem-confirmacao": cr.MOTIVO_SEM_CONFIRMACAO}


@pytest.mark.parametrize("motivo", MOMENTOS.values(), ids=MOMENTOS.keys())
@pytest.mark.parametrize("pedido", ["chip", "procurar"])
@pytest.mark.parametrize(("onde", "outro"), PARES)
def test_escolher_outro_adaptador_larga_a_tentativa_presa(
    diario: Path, fechar: list[Any], onde: str, outro: str, pedido: str, motivo: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    presa = _a_tentativa_presa(mesa, motivo, onde, fechar)
    threading.Timer(0.05, presa.portao.set).start()
    if pedido == "chip":
        assert mesa.chip(outro)["status"] == "ok"
    else:
        resposta = mesa.ponte.resultado("radio.busca.set", ligada=True, destino=outro)
        assert resposta["status"] == "ok", resposta
        assert resposta["busca"]["adaptador"] == outro
    mesa.mundo.desligar(VERDE)
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    presa.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, outro), fim
    assert onde_buscou(mesa.mundo) == [rm.HCIS[onde], rm.HCIS[outro]]
    assert mesa.mundo.objeto(onde, VERDE) is None, "a meia chave ficou no adaptador largado"


def test_procurar_no_mesmo_adaptador_recomeca_quem_ficou_sem_confirmacao(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    presa = _a_tentativa_presa(mesa, cr.MOTIVO_SEM_CONFIRMACAO, SALA, fechar)
    threading.Timer(0.05, presa.soltar).start()
    resposta = mesa.ponte.resultado("radio.busca.set", ligada=True, destino=SALA)
    assert resposta["status"] == "ok", resposta
    assert onde_buscou(mesa.mundo) == [rm.HCIS[SALA], rm.HCIS[SALA]]


def test_o_mesmo_pedido_nao_derruba_quem_esta_chegando(
    diario: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    _a_tentativa_presa(mesa, "", SALA, fechar)
    antes = mesa.de(VERDE)
    assert mesa.central.comecar_a_mover(VERDE, SALA) == antes
    assert mesa.chip(SALA)["status"] == "ocupado"
    assert mesa.de(VERDE) == antes


def test_chamar_a_chave_nova_nao_segura_a_trava_do_radio(
    diario: Path, fechar: list[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    esperas: list[float] = []
    conectar = mesa.dono.conectar

    def anotar(caminho: str, *, espera: float = bd.ESPERA_DO_CONNECT_S, quem: str = "") -> Any:
        esperas.append(espera)
        return conectar(caminho, espera=espera, quem=quem)

    monkeypatch.setattr(mesa.dono, "conectar", anotar)
    mesa.mundo.pair_mente = True
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    mesa.central.comecar_a_conectar(SALA)
    mesa.esperar()
    assert esperas, "a central não chamou a chave nova"
    assert max(esperas) < cr.PRAZO_DA_TRAVA_DO_GESTO_S, esperas


@pytest.mark.parametrize("caixa", TRES)
def test_a_caixa_vazia_se_abre_e_vira_o_destino(
    diario: Path, a08: Any, monkeypatch: pytest.MonkeyPatch, caixa: str,
) -> None:
    mundo = mundo_da_madrugada()
    relogio = rm.Relogio()
    ensaio = Ensaio(a08, monkeypatch, mundo, relogio)
    busca = BuscaDePe(relogio)
    try:
        cena = ensaio.cena()
        for lug in cena["lugares"]:
            assert " disabled" not in a08.html_do_lugar(lug, cena), lug["id"]
        lug = next(lg for lg in cena["lugares"] if lg["id"] == id_da_tela(caixa))
        if 'aria-expanded="true"' in a08.html_do_lugar(lug, cena):
            ensaio.gesto("abrir-adaptador", alvo=id_da_tela(caixa))
            assert id_da_tela(caixa) in ensaio.cena()["fechados"], "a seta não fechou a caixa"
        ensaio.gesto("abrir-adaptador", alvo=id_da_tela(caixa))
        cena = ensaio.cena()
        assert a08.o_lugar_aberto(cena) == cena["destino_do_conectar"] == id_da_tela(caixa)
        ensaio.gesto("conectar-aparelho")
        assert busca.dentro.wait(5.0), "a central não abriu a janela"
        assert onde_buscou(mundo) == [rm.HCIS[caixa]]
    finally:
        busca.soltar()
        ensaio.fechar()


@pytest.mark.parametrize("chip", TRES)
def test_o_chip_sem_busca_de_pe_liga_a_busca_nele(
    diario: Path, a08: Any, monkeypatch: pytest.MonkeyPatch, chip: str,
) -> None:
    mundo = mundo_da_madrugada()
    relogio = rm.Relogio()
    ensaio = Ensaio(a08, monkeypatch, mundo, relogio)
    busca = BuscaDePe(relogio)
    try:
        ensaio.cena()
        assert ensaio.gesto("escolher-adaptador", alvo=id_da_tela(chip)) == {"armou": True}
        assert busca.dentro.wait(5.0), "a central não abriu a janela"
        cena = ensaio.cena()
        assert cena["procurando"] == a08.PROCURAR_LIGADO
        assert a08.SEGURE in a08._molde_do_conectar(cena)
        assert onde_buscou(mundo) == [rm.HCIS[chip]]
    finally:
        busca.soltar()
        ensaio.fechar()


def test_nenhum_chip_fica_morto_com_a_tentativa_presa(
    diario: Path, a08: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ensaio = Ensaio(a08, monkeypatch, mundo_da_madrugada(), rm.Relogio())
    try:
        ensaio.central._guardar(cr.Movimento(
            VERDE, SALA, cr.ESPERANDO, cr.PASSO_CONFERINDO, motivo=cr.MOTIVO_SEM_CONFIRMACAO,
            e_controle=True, quando=time.time()))
        moldes = ensaio.tique()["radio-moldes"]
        assert len(CHIP.findall(moldes)) == len(TRES)
        assert moldes.count('data-gesto="escolher-adaptador"') == len(TRES)
        assert 'aria-disabled="true"' not in moldes
    finally:
        ensaio.fechar()
