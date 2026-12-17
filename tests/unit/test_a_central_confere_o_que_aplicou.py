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
from tests.unit import radio_de_mentira as rm
from tests.unit.radio_de_mentira import AZUL, FONE, QUARTO, SALA, VERMELHO


@pytest.fixture()
def diario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(diario_do_radio.ENV_TRAVA, str(tmp_path / "radio.lock"))
    caminho = tmp_path / "radio-diario.jsonl"
    monkeypatch.setenv(diario_do_radio.ENV_DIARIO, str(caminho))
    return caminho


@pytest.fixture()
def mundo() -> rm.RadioDeMentira:
    radio = rm.RadioDeMentira()
    radio.pareado(SALA, VERMELHO)
    radio.pareado(SALA, AZUL)
    return radio


@pytest.fixture()
def dono(mundo: rm.RadioDeMentira) -> Iterator[bd.DonoVivo]:
    vivo = bd.DonoVivo(mundo)
    assert vivo.ligar()
    yield vivo
    vivo.fechar()


@pytest.fixture()
def relogio() -> rm.Relogio:
    return rm.Relogio()


def _central(
    dono: bd.LeitorDoBluez, mundo: rm.RadioDeMentira, relogio: rm.Relogio, **extra: Any
) -> cr.CentralDoRadio:
    return cr.CentralDoRadio(
        dono=dono,
        onde_esta=mundo.onde_esta,
        movimento=mundo.hz,
        esquecer_na_ponte=mundo.esquecer_na_ponte,
        relogio=relogio,
        dormir=relogio.dormir,
        sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"},
        **extra,
    )


def _aplicar_que_falha(
    mundo: rm.RadioDeMentira, relogio: rm.Relogio, central: cr.CentralDoRadio
) -> cr.Movimento:
    mundo.pair_mente = True
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    return central.mover(VERMELHO, QUARTO)


def _da_central(diario: Path) -> list[str]:
    alvo = {cr.MOVEU_O_APARELHO, cr.O_APARELHO_NAO_CHEGOU}
    return [e["o_que"] for e in diario_do_radio.ler(caminhos=[diario]) if e["o_que"] in alvo]


def test_o_aplicar_que_falha_fica_esperando_e_nao_diz_chegou(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio)

    feito = _aplicar_que_falha(mundo, relogio, central)

    assert mundo.objeto(QUARTO, VERMELHO)["Paired"] is True, "o BlueZ disse que deu"
    assert (feito.estado, feito.motivo) == (cr.ESPERANDO, cr.MOTIVO_SEM_CONFIRMACAO)
    assert feito.passo == cr.PASSO_CONFERINDO
    assert feito.estado != cr.CHEGOU
    assert feito.origens_esquecidas is True
    assert mundo.lapides == [(SALA, VERMELHO)], "UMA lápide: a da origem, antes do gesto"
    assert _da_central(diario) == []


def test_a_conferencia_espera_os_dez_segundos_e_nao_mais(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    assert cr.CONFERIR_S == 10.0
    central = _central(dono, mundo, relogio)
    mundo.pair_mente = True
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    antes = relogio.agora

    central.mover(VERMELHO, QUARTO)

    conferencia = relogio.agora - antes - 2.0
    assert cr.CONFERIR_S <= conferencia <= cr.CONFERIR_S + cr.PASSO_S


def test_o_hid_phys_que_confirma_depois_vira_chegou_e_so_entao_a_origem_sai(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio)
    _aplicar_que_falha(mundo, relogio, central)
    central.vigiar()
    assert central.movimento_de(VERMELHO).estado == cr.ESPERANDO
    assert mundo.lapides == [(SALA, VERMELHO)]

    mundo.fisicos[VERMELHO].host = QUARTO
    mundo.apertar_ps(VERMELHO)
    central.vigiar()

    feito = central.movimento_de(VERMELHO)
    assert (feito.estado, feito.passo) == (cr.CHEGOU, cr.PASSO_FIM)
    assert mundo.lapides == [(SALA, VERMELHO)]
    assert mundo.objeto(SALA, VERMELHO) is None
    assert mundo.objeto(SALA, AZUL) is not None
    assert _da_central(diario) == [cr.MOVEU_O_APARELHO]


def test_o_controle_nao_tem_como_voltar_para_a_origem(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio)
    _aplicar_que_falha(mundo, relogio, central)

    mundo.apertar_ps(VERMELHO)
    assert mundo.voltar_sozinho(VERMELHO) == ""
    central.vigiar()

    feito = central.movimento_de(VERMELHO)
    assert feito.estado == cr.ESPERANDO
    assert mundo.onde_esta(rm.uniq(VERMELHO)) != SALA
    assert _da_central(diario) == []


def test_o_esperando_que_passa_do_prazo_nao_chegou(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio)
    feito = _aplicar_que_falha(mundo, relogio, central)

    relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S - 1
    central.vigiar()
    assert central.movimento_de(VERMELHO).estado == cr.ESPERANDO

    relogio.agora += 2
    central.vigiar()
    feito = central.movimento_de(VERMELHO)
    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_PRAZO)
    assert mundo.lapides == [(SALA, VERMELHO), (QUARTO, VERMELHO)]
    assert mundo.objeto(QUARTO, VERMELHO) is None


def test_hid_phys_sem_movimento_nao_e_chegada(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    mundo.fisicos[VERMELHO].hz = 0.0
    central = _central(dono, mundo, relogio)
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    feito = central.mover(VERMELHO, QUARTO)

    assert mundo.onde_esta(rm.uniq(VERMELHO)) == QUARTO
    assert feito.estado == cr.ESPERANDO
    assert mundo.lapides == [(SALA, VERMELHO)]


def test_o_fone_confere_pelo_connected_do_destino(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    mundo.pareado(SALA, FONE, classe=rm.CLASSE_DE_FONE)
    dono._fotografar()
    central = _central(dono, mundo, relogio)
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(FONE))

    feito = central.mover(FONE, QUARTO)

    assert feito.e_controle is False
    assert feito.estado == cr.CHEGOU
    assert mundo.objeto(QUARTO, FONE)["Connected"] is True
    assert mundo.lapides == [(SALA, FONE)]


def test_o_fone_pareado_que_nao_conecta_no_destino_fica_esperando(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    mundo.pareado(SALA, FONE, classe=rm.CLASSE_DE_FONE)
    dono._fotografar()
    mundo.pair_mente = True
    central = _central(dono, mundo, relogio)
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(FONE))

    feito = central.mover(FONE, QUARTO)

    assert mundo.objeto(QUARTO, FONE)["Paired"] is True, "o BlueZ disse que deu"
    assert mundo.objeto(QUARTO, FONE)["Connected"] is False
    assert (feito.estado, feito.motivo) == (cr.ESPERANDO, cr.MOTIVO_SEM_CONFIRMACAO)
    assert mundo.lapides == [(SALA, FONE)]


def test_sem_bluez_e_nao_sei_e_nada_se_escreve(
    diario: Path, mundo: rm.RadioDeMentira, relogio: rm.Relogio
) -> None:
    mundo.bluez_de_pe = False
    vivo = bd.DonoVivo(mundo)
    assert vivo.ligar()
    central = _central(vivo, mundo, relogio)

    feito = central.mover(VERMELHO, QUARTO)

    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_SEM_BLUEZ)
    assert mundo.chamadas == [] and mundo.escritas == []
    vivo.fechar()


def test_a_webcam_nao_se_move(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio)

    nao_conhecido = central.mover("aa:bb:cc:00:00:9e", QUARTO)
    sem_forma = central.mover("/dev/video0", QUARTO)

    assert nao_conhecido.motivo == cr.MOTIVO_FORA_DO_RADIO
    assert sem_forma.motivo == cr.MOTIVO_FORA_DO_RADIO
    assert mundo.chamadas == [] and mundo.escritas == []


def test_destino_que_nao_esta_na_mesa_nao_abre_janela(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio)

    feito = central.mover(VERMELHO, "aa:bb:cc:00:00:d4")

    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_SEM_DESTINO)
    assert mundo.metodos("StartDiscovery") == []


def test_o_movimento_em_nao_sei_nao_apaga_a_conexao_viva_do_destino(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    nao_sei = {"agora": False}

    def movimento(u: str) -> float | None:
        return None if nao_sei["agora"] else mundo.hz(u)

    central = cr.CentralDoRadio(
        dono=dono,
        onde_esta=mundo.onde_esta,
        movimento=movimento,
        esquecer_na_ponte=mundo.esquecer_na_ponte,
        relogio=relogio,
        dormir=relogio.dormir,
        sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"},
    )
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    assert central.mover(VERMELHO, QUARTO).estado == cr.CHEGOU
    chamadas, escritas = len(mundo.chamadas), len(mundo.escritas)

    nao_sei["agora"] = True
    de_novo = central.mover(VERMELHO, QUARTO)

    assert mundo.objeto(QUARTO, VERMELHO) is not None, "a conexão viva do quarto saiu"
    assert mundo.objeto(QUARTO, VERMELHO)["Paired"] is True
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == QUARTO
    assert mundo.lapides == [(SALA, VERMELHO)], "uma lápide a mais: o quarto foi esquecido"
    assert mundo.chamadas[chamadas:] == [] and mundo.escritas[escritas:] == []
    assert (de_novo.estado, de_novo.motivo) == (cr.ESPERANDO, cr.MOTIVO_SEM_CONFIRMACAO)
    nao_sei["agora"] = False
    central.vigiar()
    feito = central.movimento_de(VERMELHO)
    assert (feito.estado, feito.motivo) == (cr.CHEGOU, cr.MOTIVO_JA_ESTAVA)
    assert _da_central(diario) == [cr.MOVEU_O_APARELHO], "nada se moveu na segunda vez"


def _onde_esta_que_quebra(mundo: rm.RadioDeMentira, quebrado: dict[str, bool]) -> Any:
    def onde_esta(u: str) -> str:
        if quebrado["sim"]:
            raise RuntimeError("o sysfs sumiu sob a mão")
        return mundo.onde_esta(u)

    return onde_esta


def test_um_erro_no_meio_do_mover_nao_emperra_a_central(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    quebrado = {"sim": True}
    central = _central(dono, mundo, relogio)
    central._onde_esta = _onde_esta_que_quebra(mundo, quebrado)

    feito = central.mover(VERMELHO, QUARTO)

    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_FALHOU)
    assert central.em_curso is False, "a central ficou emperrada num «esperando» morto"
    assert mundo.lapides == [] and mundo.objeto(SALA, VERMELHO) is not None
    quebrado["sim"] = False
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    assert central.mover(VERMELHO, QUARTO).estado == cr.CHEGOU


def test_um_erro_na_vigia_nao_segura_o_esperando_alem_do_prazo(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    quebrado = {"sim": False}
    central = _central(dono, mundo, relogio)
    central._onde_esta = _onde_esta_que_quebra(mundo, quebrado)
    feito = _aplicar_que_falha(mundo, relogio, central)
    assert feito.estado == cr.ESPERANDO

    quebrado["sim"] = True
    relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S + 1
    central.vigiar()

    feito = central.movimento_de(VERMELHO)
    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_PRAZO)
    assert mundo.lapides == [(SALA, VERMELHO)]


def test_sem_o_agente_proprio_o_piso_atende_o_pair(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    mundo.exportar_da = False
    central = _central(dono, mundo, relogio)
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    feito = central.mover(VERMELHO, QUARTO)

    assert feito.estado == cr.CHEGOU
    assert mundo.o_padrao_atendeu == [rm.no_de(QUARTO, VERMELHO)]
    assert mundo.o_nosso_atendeu == []
    assert mundo.objeto(QUARTO, VERMELHO)["Trusted"] is True


def test_o_publicado_so_tem_os_tres_estados_e_nenhum_texto_de_tela(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio)
    central.mover("aa:bb:cc:00:00:9e", QUARTO)
    _aplicar_que_falha(mundo, relogio, central)

    publicado = central.publicar()

    assert publicado["em_curso"] is True
    assert publicado["proposta"] is None
    estados = {m["estado"] for m in publicado["movimentos"]}
    assert estados <= set(cr.ESTADOS)
    assert estados == {cr.ESPERANDO, cr.NAO_CHEGOU}
    for movimento in publicado["movimentos"]:
        assert set(movimento) == {
            "aparelho", "destino", "estado", "passo", "motivo", "origens", "e_controle",
            "classe", "modalias", "icone", "nome", "quando", "prazo_desde",
        }


class _LeitorLento(bd.LeitorDoBluez):
    def __init__(self) -> None:
        self.solta = threading.Event()
        self.fotos = 0

    def pode_perguntar(self) -> bool:
        return True

    def adaptadores(self) -> tuple[bd.AdaptadorDoBluez, ...] | None:
        self.fotos += 1
        self.solta.wait(5)
        return (bd.AdaptadorDoBluez("/org/bluez/hci8", "hci8", QUARTO),)


def test_o_publicar_nao_abre_o_dono_antes_de_ligar(
    diario: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pedidos: list[str] = []

    def nao_abra() -> bd.LeitorDoBluez:
        pedidos.append(threading.current_thread().name)
        return _LeitorLento()

    monkeypatch.setattr(bd, "dono", nao_abra)
    central = cr.CentralDoRadio()

    assert central.publicar([]) == {"movimentos": [], "em_curso": False, "proposta": None,
                                    "busca": None, "pedindo": []}
    assert not _esperar(lambda: bool(pedidos), teto=0.3), "o state_full abriu o dono do BlueZ"


def test_pelo_caminho_de_reserva_o_tique_nao_espera_a_foto(diario: Path) -> None:
    lento = _LeitorLento()
    central = cr.CentralDoRadio(dono=lento, sysfs={"listar": lambda _p: [], "raiz": "/x"})
    antes = time.monotonic()

    central.publicar([])

    assert time.monotonic() - antes < 1.0, "o tique esperou a foto do rádio"
    lento.solta.set()
    assert _esperar(lambda: central._adaptadores_em_cache is not None)
    assert lento.fotos == 1


def test_depois_de_ligar_o_tique_nao_reabre_o_dono(
    diario: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fios: list[str] = []
    lento = _LeitorLento()
    lento.solta.set()

    def dono_que_abre() -> bd.LeitorDoBluez:
        fios.append(threading.current_thread().name)
        return lento

    monkeypatch.setattr(bd, "dono", dono_que_abre)
    central = cr.CentralDoRadio(sysfs={"listar": lambda _p: [], "raiz": "/x"})
    central._ligada = True

    central.publicar([])

    assert threading.current_thread().name not in fios, "o tique abriu o dono"
    assert _esperar(lambda: central._adaptadores_em_cache is not None)
    assert fios, "a foto não se refez no fio"


def _esperar(condicao: Any, teto: float = 3.0) -> bool:
    fim = time.monotonic() + teto
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.01)
    return bool(condicao())


def test_sob_a_suite_o_esquecer_nao_chama_a_ponte_de_verdade(
    diario: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pedidos: list[Any] = []

    def correr(pedido: Any) -> tuple[int, str]:
        pedidos.append(pedido)
        return 0, ""

    monkeypatch.setattr(cr, "_correr_a_ponte", correr)

    fez, motivo = cr.esquecer_pela_ponte(SALA, VERMELHO)

    assert fez is False and "suíte" in motivo
    assert pedidos == []


def test_sob_a_suite_a_janela_pela_ponte_nao_chama_sudo(
    diario: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import gesto_de_pareamento as gp

    pedidos: list[Any] = []

    def abrir(pedido: Any) -> Any:
        pedidos.append(pedido)
        raise OSError("dublê: nada roda")

    monkeypatch.setattr(gp, "_abrir_de_verdade", abrir)
    leitor = bd.pelo_executor(lambda _argumentos: None)
    assert leitor.atende_o_proprio_pareamento is False
    assert cr.CentralDoRadio()._abrir_janela is cr._janela_de_busca

    janela = cr._janela_de_busca(QUARTO, 30, leitor)

    assert janela.abrir_a_janela(), "a janela da ponte abriu sob a suíte"
    assert pedidos == []


class _JanelaQueNaoAbre:
    aberta = False

    def abrir_a_janela(self) -> str:
        return "o BlueZ não abriu a busca: org.bluez.Error.InProgress"

    def candidatos(self) -> tuple[Any, ...]:
        return ()

    def parear(self, endereco: str) -> Any:
        raise AssertionError("não se pareia sem janela")

    def fechar(self) -> None:
        return None


def test_o_mover_que_nao_abre_a_janela_no_destino_nao_toca_na_origem(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio,
                       abrir_janela=lambda _d, _s, _dono: _JanelaQueNaoAbre())

    feito = central.mover(VERMELHO, QUARTO)

    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_SEM_JANELA)
    assert feito.origens_esquecidas is False
    assert mundo.lapides == []
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == SALA
    assert mundo.objeto(SALA, VERMELHO)["Connected"] is True
    tocados = [m for _c, _i, m, _a in mundo.chamadas if m in ("Disconnect", "RemoveDevice")]
    assert tocados == []


def test_o_mover_abre_a_janela_antes_de_desligar_e_esquecer_a_origem(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio)
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    central.mover(VERMELHO, QUARTO)

    ordem = [(t, onde) for t, onde, _q in mundo.linha_do_tempo
             if t in ("StartDiscovery", "RemoveDevice")]
    assert ordem[:2] == [("StartDiscovery", QUARTO), ("RemoveDevice", SALA)]


@pytest.mark.parametrize("conectar", [False, True], ids=["mover", "conectar"])
def test_a_busca_no_adaptador_que_carrega_controle_nao_derruba_quem_esta_nele(
    diario: Path, mundo: rm.RadioDeMentira, relogio: rm.Relogio, conectar: bool,
) -> None:
    mundo.pareado(QUARTO, rm.VERDE)
    mundo.firmware_fragil.add(QUARTO)
    dono = bd.DonoVivo(mundo)
    assert dono.ligar()
    central = _central(dono, mundo, relogio)
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    try:
        if conectar:
            central.conectar(QUARTO)
        else:
            central.mover(VERMELHO, QUARTO)
    finally:
        dono.fechar()

    assert mundo.quedas == []
    assert mundo.filtros[QUARTO] == bd.TRANSPORTE_CLASSICO
    assert mundo.onde_esta(rm.uniq(rm.VERDE)) == QUARTO


def test_a_busca_no_adaptador_vazio_procura_em_todo_transporte(
    diario: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio)

    central.conectar(QUARTO)

    assert mundo.filtros[QUARTO] == bd.TRANSPORTE_QUALQUER


def test_o_filtro_da_busca_vira_a_variante_que_o_bluez_le() -> None:
    glib = pytest.importorskip("gi.repository.GLib")
    argumentos = ({"Transport": bd.Variante("s", bd.TRANSPORTE_CLASSICO)},)

    variante = glib.Variant("(a{sv})", bd._em_variantes(glib, argumentos))

    assert variante.unpack() == ({"Transport": "bredr"},)
