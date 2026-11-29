"""O D-Bus do BlueZ tem UM dono — BLUEZ-UM-DONO-01 (23/09/2026)."""

from __future__ import annotations

import ast
import contextlib
import io
import os
import re
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import bluez_dbus as bd
from hefesto_dualsense4unix.integrations import contratos_de_fora as cf
from hefesto_dualsense4unix.integrations import diario_do_radio, varredura_do_radio
from hefesto_dualsense4unix.integrations import gesto_de_pareamento as gp
from hefesto_dualsense4unix.integrations import gesto_de_reconexao as reconexao
from tests.unit import bluez_de_mentira as bm

RAIZ = Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "hefesto_dualsense4unix"
DONO = SRC / "integrations" / "bluez_dbus.py"


@pytest.fixture()
def barramento() -> bm.BarramentoDeMentira:
    return bm.BarramentoDeMentira()


@pytest.fixture()
def vivo(barramento: bm.BarramentoDeMentira) -> bd.DonoVivo:
    dono = bd.DonoVivo(barramento)
    assert dono.ligar()
    return dono


@pytest.fixture()
def sem_subprocesso(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Qualquer subprocesso aberto pelo dono vira uma anotação — e uma falha."""
    abertos: list[Any] = []

    def anotar(*args: Any, **kwargs: Any) -> Any:
        abertos.append(args)
        raise AssertionError("o dono abriu um subprocesso")

    monkeypatch.setattr(bd.subprocess, "run", anotar)
    return abertos


@pytest.fixture()
def trava_de_mentira(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    caminho = tmp_path / "radio.lock"
    monkeypatch.setenv(diario_do_radio.ENV_TRAVA, str(caminho))
    monkeypatch.setenv(diario_do_radio.ENV_DIARIO, str(tmp_path / "radio-diario.jsonl"))
    return caminho


def test_o_sinal_muda_a_leitura_sem_subprocesso_novo(
    vivo: bd.DonoVivo,
    barramento: bm.BarramentoDeMentira,
    sem_subprocesso: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A prova da sprint: ``Discovering=true`` chega por sinal e a varredura o lê.

    MORDIDA: faça o ``_aplicar`` do dono ignorar o ``mudou`` — a segunda
    leitura continua dizendo que ninguém varre.
    """
    monkeypatch.setattr(bd, "_DONO", vivo)

    antes = varredura_do_radio.quem_esta_varrendo()
    assert antes.sei and antes.varrendo == frozenset()

    barramento.emitir(
        bd.Sinal("mudou", caminho=bm.HCI, interface=bd.ADAPTADOR, mudadas={"Discovering": True})
    )
    depois = varredura_do_radio.quem_esta_varrendo()

    assert depois.varrendo == frozenset({bm.ADAPTADOR})
    assert sem_subprocesso == []


def test_o_aparelho_que_entra_e_o_que_sai_mudam_a_arvore(
    vivo: bd.DonoVivo, barramento: bm.BarramentoDeMentira
) -> None:
    novo = bm.no_de("aa:bb:cc:00:00:44")
    barramento.emitir(
        bd.Sinal("entrou", caminho=novo, propriedades={bd.APARELHO: {"Paired": False}})
    )
    assert novo in (vivo.caminhos() or ())

    barramento.emitir(bd.Sinal("saiu", caminho=novo, interfaces_que_sairam=(bd.APARELHO,)))
    assert novo not in (vivo.caminhos() or ())


def test_o_sinal_que_chega_durante_a_foto_nao_se_perde(
    barramento: bm.BarramentoDeMentira,
) -> None:
    """A foto é do instante em que o BlueZ respondeu; o sinal que chega enquanto"""
    dono = bd.DonoVivo(barramento)

    def no_meio() -> None:
        barramento.emitir(
            bd.Sinal("mudou", caminho=bm.HCI, interface=bd.ADAPTADOR,
                     mudadas={"Discovering": True})
        )

    barramento.durante_a_foto = no_meio
    assert dono.ligar()
    assert dono.propriedade(bm.HCI, bd.ADAPTADOR, "Discovering") is True


def test_o_bluetoothd_que_sai_vira_nao_sei_e_o_que_volta_refotografa(
    vivo: bd.DonoVivo, barramento: bm.BarramentoDeMentira, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ausência é resposta: sem ``bluetoothd`` a árvore é ``None``, nunca vazia."""
    monkeypatch.setattr(bd, "_DONO", vivo)
    barramento.bluez_de_pe = False
    barramento.emitir(bd.Sinal("dono", dono_novo=""))

    assert vivo.caminhos() is None
    assert not varredura_do_radio.quem_esta_varrendo().sei

    barramento.bluez_de_pe = True
    barramento.emitir(bd.Sinal("dono", dono_novo=":1.99"))
    assert bm.esperar(lambda: vivo.caminhos() is not None)


def test_a_foto_que_falhou_com_o_bluez_de_pe_e_tirada_de_novo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Um ``GetManagedObjects`` que estourou o prazo não cega o dono para sempre."""
    monkeypatch.setattr(bd, "REFOTOGRAFAR_S", 0.0)
    barramento = bm.BarramentoDeMentira()
    barramento.fotos_que_falham = 1
    dono = bd.DonoVivo(barramento)
    assert dono.ligar()

    assert dono.caminhos() is None, "sem foto é 'não sei', nunca a árvore vazia"
    assert bm.esperar(lambda: dono.caminhos() is not None)
    assert bm.HCI in (dono.caminhos() or ())


def test_sem_dono_do_org_bluez_a_foto_nao_e_pedida(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sem ``bluetoothd`` no barramento, pedir a foto ATIVARIA o serviço"""
    monkeypatch.setattr(bd, "REFOTOGRAFAR_S", 0.0)
    barramento = bm.BarramentoDeMentira()
    barramento.bluez_de_pe = False
    dono = bd.DonoVivo(barramento)
    assert dono.ligar()
    assert barramento.fotos == 1

    for _ in range(3):
        assert dono.caminhos() is None
    time.sleep(0.2)
    assert barramento.fotos == 1


_ARGUMENTOS_DE_ESCRITA: dict[str, tuple[Any, ...]] = {
    "chamar": (bm.no_de(bm.CONTROLE), bd.APARELHO, "Connect"),
    "escrever_propriedade": (bm.HCI, bd.ADAPTADOR, "Alias", "s", "x"),
    "escrever_alias": (bm.HCI, "x"),
    "conectar": (bm.no_de(bm.CONTROLE),),
    "desconectar": (bm.no_de(bm.CONTROLE),),
    "remover_aparelho": (bm.no_de(bm.CONTROLE),),
    "confiar": (bm.no_de(bm.CONTROLE),),
    "parear": (bm.no_de(bm.CONTROLE),),
    "comecar_busca": (bm.HCI,),
    "parar_busca": (bm.HCI,),
    "acordar": (),
}


def test_toda_escrita_tem_argumento_de_prova() -> None:
    """Uma escrita nova sem linha aqui é uma escrita que a guarda não mede."""
    assert set(_ARGUMENTOS_DE_ESCRITA) == set(bd.ESCRITAS)


def _publicos(classe: type) -> set[str]:
    return {
        nome
        for nome in dir(classe)
        if not nome.startswith("_") and callable(getattr(classe, nome))
    }


def _sem_classificacao(*classes: type) -> set[str]:
    conhecidos = set(bd.ESCRITAS) | set(bd.LEITURAS) | set(bd.CICLO)
    return set().union(*(_publicos(c) for c in classes)) - conhecidos


def test_todo_metodo_publico_do_dono_e_leitura_escrita_ou_ciclo() -> None:
    """Um método público novo que escreve e não está em ``ESCRITAS`` escaparia"""
    assert _sem_classificacao(bd.LeitorDoBluez, bd.PeloBusctl, bd.DonoVivo) == set()

    class ComUmAMais(bd.DonoVivo):
        def religar_tudo(self) -> None:
            return None

    assert _sem_classificacao(ComUmAMais) == {"religar_tudo"}


@pytest.mark.parametrize("nome", bd.ESCRITAS)
def test_sob_a_suite_toda_escrita_no_bluez_de_verdade_recusa(
    nome: str, sem_subprocesso: list[Any]
) -> None:
    """A borda: o BlueZ do SISTEMA (pelo Gio ou pelo ``busctl``) recusa tudo."""
    sistema = bm.BarramentoDeMentira(e_do_sistema=True)
    vivo = bd.DonoVivo(sistema)
    assert vivo.ligar()
    for leitor in (vivo, bd.PeloBusctl()):
        escrita = getattr(leitor, nome)(*_ARGUMENTOS_DE_ESCRITA[nome])
        if nome in ("comecar_busca", "parar_busca") and isinstance(leitor, bd.PeloBusctl):
            assert escrita.erro == bd.SEM_BARRAMENTO
            continue
        assert escrita.erro == bd.RECUSA_DA_SUITE, (nome, type(leitor).__name__, escrita)
    assert sistema.chamadas == [] and sistema.escritas == []
    assert sem_subprocesso == []


def test_a_guarda_recusa_o_sistema_e_nao_o_barramento_de_mentira(
    barramento: bm.BarramentoDeMentira, vivo: bd.DonoVivo, trava_de_mentira: Path
) -> None:
    """A guarda recusa o SISTEMA, não o dublê — senão nenhuma régua exercitaria a lógica."""
    assert vivo.desconectar(bm.no_de(bm.CONTROLE)).feita
    assert barramento.metodos() == ["Disconnect"]


def test_sob_a_suite_o_busctl_do_sistema_nao_responde_nem_a_leitura(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uma régua que lê o barramento DO USUÁRIO mede a máquina, não o produto."""
    if bd.shutil.which(bd.FERRAMENTA, path=bd._PATH_DO_SISTEMA) is not None:
        monkeypatch.setenv("PATH", bd._PATH_DO_SISTEMA)
        assert bd.busctl(["tree", bd.SERVICO, "--list"]) is None

    pasta = tmp_path / "bin"
    pasta.mkdir()
    falso = pasta / bd.FERRAMENTA
    falso.write_text("#!/usr/bin/env bash\necho /org/bluez/hci9\n", encoding="utf-8")
    falso.chmod(0o755)
    monkeypatch.setenv("PATH", f"{pasta}{os.pathsep}{bd._PATH_DO_SISTEMA}")
    assert bd.busctl(["tree", bd.SERVICO, "--list"]) == "/org/bluez/hci9\n"
    assert bd.busctl(["call", bd.SERVICO, bm.HCI, bd.ADAPTADOR, "StartDiscovery"]) is None


def test_o_busctl_so_escreve_de_dentro_da_borda(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, trava_de_mentira: Path
) -> None:
    """Um executor novo que chamasse ``bd.busctl(["call", …])`` direto pularia a"""
    pasta = tmp_path / "bin"
    pasta.mkdir()
    anotado = tmp_path / "chamadas.txt"
    falso = pasta / bd.FERRAMENTA
    falso.write_text(f"#!/bin/sh\necho \"$*\" >> '{anotado}'\n", encoding="utf-8")
    falso.chmod(0o755)
    monkeypatch.setenv("PATH", str(pasta))
    monkeypatch.setattr(bd, "a_suite_esta_rodando", lambda: False)
    no = bm.no_de(bm.CONTROLE)

    assert bd.busctl(["call", bd.SERVICO, no, bd.APARELHO, "Disconnect"]) is None
    assert not anotado.exists(), "a escrita direta saiu sem trava e sem diário"

    escrita = bd.PeloBusctl().desconectar(no, quem="régua")
    assert escrita.feita, escrita
    assert anotado.read_text(encoding="utf-8").split() == [
        "call", bd.SERVICO, no, bd.APARELHO, "Disconnect", "--auto-start=no"
    ]


@pytest.mark.skipif(not bm.ha_dbus_daemon(), reason="sem Gio nesta máquina")
def test_o_barramento_mudo_nao_deixa_fio_pendurado(tmp_path: Path) -> None:
    """Um barramento que aceita a conexão e não responde o aperto de mão."""
    mudo = tmp_path / "mudo"
    servidor = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    servidor.bind(str(mudo))
    servidor.listen(1)
    try:
        barramento = bd.BarramentoGio(f"unix:path={mudo}")
        assert barramento.abrir(espera=0.3) is False
        assert barramento._fio is not None
        barramento._fio.join(timeout=3)
        assert not barramento._fio.is_alive(), "o fio ficou preso no barramento mudo"
    finally:
        servidor.close()


def test_sob_a_suite_o_dono_do_processo_nunca_e_o_vivo_do_sistema() -> None:
    assert isinstance(bd.dono(), bd.PeloBusctl)
    assert bd.enderecos_pelo_kernel() is None
    assert bd.lugares_dos_adaptadores() == {}


def test_sob_a_suite_o_gio_nao_abre_o_barramento_de_sistema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A guarda do ``busctl`` cobria a leitura; a do Gio faltava."""
    nasceram: list[str] = []

    def viver_de_mentira(self: bd.BarramentoGio) -> None:
        nasceram.append("fio")
        self._pronto.set()

    monkeypatch.setattr(bd.BarramentoGio, "_viver", viver_de_mentira)
    barramento = bd.BarramentoGio()

    assert barramento.abrir(espera=0.5) is False
    assert "suíte" in barramento.erro
    assert nasceram == [] and barramento._fio is None


def test_a_porta_de_fuga_e_declarada(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(bd.RADIO_DE_VERDADE_NA_SUITE, "1")
    assert bd.a_suite_esta_rodando() is False


def _segurar_a_trava(segundos: float, pronto: threading.Event, soltou: list[float]) -> None:
    with diario_do_radio.trava_do_radio("watchdog-de-mentira", prazo_s=1.0):
        pronto.set()
        time.sleep(segundos)
        soltou.append(time.monotonic())


def test_a_escrita_espera_o_motor_que_esta_com_a_trava(
    vivo: bd.DonoVivo, barramento: bm.BarramentoDeMentira, trava_de_mentira: Path
) -> None:
    """O watchdog com a trava, e o nosso ``Disconnect`` só sai quando ele solta."""
    pronto = threading.Event()
    soltou: list[float] = []
    outro = threading.Thread(target=_segurar_a_trava, args=(0.4, pronto, soltou))
    outro.start()
    assert pronto.wait(2)
    escrita = vivo.desconectar(bm.no_de(bm.CONTROLE), quem="régua")
    outro.join()

    assert escrita.feita
    ((_c, _i, metodo, _a, quando),) = barramento.chamadas
    assert metodo == "Disconnect"
    assert quando >= soltou[0], "o Disconnect saiu com a trava na mão de outro motor"
    esperas = [e for e in diario_do_radio.ler() if e["o_que"] == diario_do_radio.ESPEROU_A_TRAVA]
    assert esperas and esperas[-1]["quem"] == "régua"


def test_trava_que_nao_vem_no_prazo_e_recusa_sem_tocar_no_bluez(
    vivo: bd.DonoVivo,
    barramento: bm.BarramentoDeMentira,
    trava_de_mentira: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(diario_do_radio, "PRAZO_DA_TRAVA_S", 0.1)
    pronto = threading.Event()
    outro = threading.Thread(target=_segurar_a_trava, args=(0.6, pronto, []))
    outro.start()
    assert pronto.wait(2)
    escrita = vivo.conectar(bm.no_de(bm.CONTROLE))
    outro.join()

    assert escrita.erro == bd.TRAVA_OCUPADA and escrita.nem_tentou
    assert barramento.chamadas == []


def test_o_stop_discovery_solta_o_radio_sem_esperar_ninguem(
    vivo: bd.DonoVivo,
    barramento: bm.BarramentoDeMentira,
    trava_de_mentira: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A exceção declarada: parar a busca nunca espera a trava."""
    assert frozenset({"StopDiscovery"}) == bd.METODOS_SEM_TRAVA
    monkeypatch.setattr(diario_do_radio, "PRAZO_DA_TRAVA_S", 0.1)
    pronto = threading.Event()
    outro = threading.Thread(target=_segurar_a_trava, args=(0.6, pronto, []))
    outro.start()
    assert pronto.wait(2)
    escrita = vivo.parar_busca(bm.HCI)
    outro.join()

    assert escrita.feita
    assert barramento.metodos() == ["StopDiscovery"]


def test_a_trava_e_reentrante_no_mesmo_fio(
    vivo: bd.DonoVivo,
    barramento: bm.BarramentoDeMentira,
    trava_de_mentira: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O motor que segura o gesto inteiro passa pela borda a cada escrita."""
    monkeypatch.setattr(diario_do_radio, "PRAZO_DA_TRAVA_S", 0.2)
    with bd.na_trava("gesto-inteiro"):
        assert vivo.desconectar(bm.no_de(bm.CONTROLE)).feita
        assert vivo.conectar(bm.no_de(bm.CONTROLE)).feita
    assert barramento.metodos() == ["Disconnect", "Connect"]


@pytest.fixture()
def travas_pegas(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Quem pegou a trava do rádio de verdade — o atalho reentrante não conta."""
    pegas: list[str] = []
    original = diario_do_radio.trava_do_radio

    @contextlib.contextmanager
    def contando(quem: str, **kwargs: Any) -> Iterator[float]:
        pegas.append(quem)
        with original(quem, **kwargs) as espera:
            yield espera

    monkeypatch.setattr(diario_do_radio, "trava_do_radio", contando)
    return pegas


def test_o_reconectar_segura_uma_trava_so_do_disconnect_ao_connect(
    trava_de_mentira: Path, travas_pegas: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Decidido: o botão «Reconectar controles» entra na trava — e o"""
    barramento = bm.BarramentoDeMentira()
    barramento.mesa[bm.no_de(bm.CONTROLE)][bd.APARELHO]["Connected"] = True
    dono = bd.DonoVivo(barramento)
    assert dono.ligar()
    monkeypatch.setattr(bd, "_DONO", dono)

    desfecho = reconexao.reconectar(bm.CONTROLE)

    assert desfecho.estado == reconexao.ESTADO_VOLTOU
    assert barramento.metodos() == ["Disconnect", "Connect"]
    assert travas_pegas == [reconexao.QUEM]


def test_o_parear_pelo_dono_segura_uma_trava_so_do_pair_ao_trusted(
    vivo: bd.DonoVivo,
    barramento: bm.BarramentoDeMentira,
    trava_de_mentira: Path,
    travas_pegas: list[str],
) -> None:
    """MORDIDA: tire o ``na_trava`` de ``DonoVivo.parear`` — duas pegas, e o"""
    assert vivo.parear(bm.no_de(bm.CONTROLE), quem=gp.QUEM).feita
    assert barramento.metodos() == ["RegisterAgent", "Pair"]
    assert travas_pegas == [gp.QUEM]


class _ProcessoVivo:
    """A busca da ponte, de pé até alguém fechá-la."""

    def __init__(self) -> None:
        self.stdin = io.StringIO()
        self.stdout = io.StringIO("")
        self.stderr = io.StringIO("")

    def poll(self) -> int | None:
        return 0 if self.stdin.closed else None

    def wait(self, timeout: float | None = None) -> int:
        assert self.stdin.closed, "esperou a ponte sem soltar o stdin"
        return 0


def test_o_parear_pela_ponte_espera_a_trava(
    trava_de_mentira: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O piso também entra na fila: a ponte root não pareia no meio de outro motor."""
    monkeypatch.setattr(diario_do_radio, "PRAZO_DA_TRAVA_S", 0.1)
    corridas: list[Any] = []

    def correr(argumentos: Any) -> tuple[int, str]:
        corridas.append(argumentos)
        return 0, ""

    janela = gp.JanelaDeBusca(bm.ADAPTADOR, 5, abrir=lambda _a: _ProcessoVivo(), correr=correr)
    assert not janela.pelo_dono
    assert janela.abrir_a_janela() == ""
    pronto = threading.Event()
    outro = threading.Thread(target=_segurar_a_trava, args=(0.6, pronto, []))
    outro.start()
    assert pronto.wait(2)
    desfecho = janela.parear(bm.CONTROLE)
    outro.join()
    janela.fechar()

    assert desfecho.estado == gp.ESTADO_NAO_DEU
    assert corridas == []


def test_a_busca_da_ponte_so_nasce_com_a_trava(
    trava_de_mentira: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Decisão de produto: o ``descobrir`` do piso entra na trava — a busca"""
    monkeypatch.setattr(diario_do_radio, "PRAZO_DA_TRAVA_S", 0.1)
    abertas: list[Any] = []

    def abrir(argumentos: Any) -> _ProcessoVivo:
        abertas.append(argumentos)
        return _ProcessoVivo()

    janela = gp.JanelaDeBusca(bm.ADAPTADOR, 5, abrir=abrir, correr=lambda _a: (0, ""))
    assert not janela.pelo_dono
    pronto = threading.Event()
    outro = threading.Thread(target=_segurar_a_trava, args=(0.6, pronto, []))
    outro.start()
    assert pronto.wait(2)
    motivo = janela.abrir_a_janela()
    outro.join()
    janela.fechar()

    assert motivo, "a busca abriu com a trava na mão de outro motor"
    assert abertas == []


def test_a_janela_pelo_dono_fecha_sozinha_quando_o_tempo_acaba(
    vivo: bd.DonoVivo, barramento: bm.BarramentoDeMentira, trava_de_mentira: Path
) -> None:
    """A busca é da conexão do dono, que vive o processo inteiro: sem o relógio,"""
    janela = gp.JanelaDeBusca(bm.ADAPTADOR, 5, dono=vivo)
    assert janela.pelo_dono
    janela.segundos = 0.2
    assert janela.abrir_a_janela() == ""
    assert "StartDiscovery" in barramento.metodos()

    assert bm.esperar(lambda: "StopDiscovery" in barramento.metodos())
    assert not janela.aberta


def test_fechar_colhe_os_achados_antes_de_parar_a_busca(
    vivo: bd.DonoVivo, barramento: bm.BarramentoDeMentira, trava_de_mentira: Path
) -> None:
    """Sem a busca, o BlueZ recolhe os aparelhos que a busca achou e ninguém pareou:"""
    janela = gp.JanelaDeBusca(bm.ADAPTADOR, 5, dono=vivo)
    assert janela.abrir_a_janela() == ""
    tardio = "aa:bb:cc:00:00:55"
    barramento.emitir(
        bd.Sinal("entrou", caminho=bm.no_de(tardio),
                 propriedades={bd.APARELHO: {"Class": 9480, "Alias": "DualSense"}})
    )
    janela.fechar()
    barramento.emitir(
        bd.Sinal("saiu", caminho=bm.no_de(tardio), interfaces_que_sairam=(bd.APARELHO,))
    )

    assert "StopDiscovery" in barramento.metodos()
    assert tardio in {c.endereco for c in janela.candidatos()}


def test_a_escrita_que_muda_o_radio_vai_ao_diario_e_o_nome_nao(
    vivo: bd.DonoVivo, trava_de_mentira: Path
) -> None:
    vivo.desconectar(bm.no_de(bm.CONTROLE), quem="reconectar")
    vivo.escrever_alias(bm.HCI, "Sofá")

    linhas = [e for e in diario_do_radio.ler() if e["o_que"] == bd.ESCREVEU_NO_BLUEZ]
    assert len(linhas) == 1, linhas
    (linha,) = linhas
    assert linha["quem"] == "reconectar"
    assert linha["chamada"] == "Disconnect"
    assert linha["controle"] == bm.CONTROLE
    assert linha["hci"] == "hci9"
    assert linha["depois"]["feita"] is True


_SO_DO_BLUEZ = frozenset({"bluetoothctl"})
_DO_BARRAMENTO = frozenset({"busctl", "gdbus", "dbus-send"})
_FERRAMENTAS = _SO_DO_BLUEZ | _DO_BARRAMENTO

_NOME_DO_BLUEZ = re.compile(r"org\.bluez(\.[A-Za-z0-9_]+)*")

_COMECA_COM_O_NOME_DO_BLUEZ = re.compile(r"^org\.bluez(?:\.|$)")
_COMECA_COM_A_FERRAMENTA = re.compile(r"^(busctl|bluetoothctl|gdbus|dbus-send)(?:\s|$)")
_NOME_NO_BARRAMENTO = re.compile(r"org\.[A-Za-z0-9_]+(\.[A-Za-z0-9_]+)+")


def _docstrings(arvore: ast.AST) -> set[int]:
    ids: set[int] = set()
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            corpo = no.body
            primeiro = corpo[0] if corpo else None
            if isinstance(primeiro, ast.Expr) and isinstance(primeiro.value, ast.Constant):
                ids.add(id(primeiro.value))
    return ids


def _fala_o_nome_do_bluez(valor: str) -> bool:
    return bool(_NOME_DO_BLUEZ.fullmatch(valor) or _COMECA_COM_O_NOME_DO_BLUEZ.match(valor))


def _destinos_declarados(arvore: ast.Module) -> dict[str, str]:
    """Os destinos D-Bus que o módulo declara por inteiro na raiz: variável -> nome no barramento.

    Só conta a tupla ``(nome, /caminho, …)`` de literais, como ``_KWIN_TECLADO``.
    """
    destinos: dict[str, str] = {}
    for no in arvore.body:
        if isinstance(no, ast.Assign) and len(no.targets) == 1:
            alvo: ast.expr | None = no.targets[0]
        elif isinstance(no, ast.AnnAssign):
            alvo = no.target
        else:
            continue
        valor = no.value
        if not isinstance(alvo, ast.Name) or not isinstance(valor, ast.Tuple):
            continue
        itens = [
            i.value for i in valor.elts if isinstance(i, ast.Constant) and isinstance(i.value, str)
        ]
        if (
            len(itens) == len(valor.elts)
            and len(itens) >= 2
            and _NOME_NO_BARRAMENTO.fullmatch(itens[0])
            and itens[1].startswith("/")
        ):
            destinos[alvo.id] = itens[0]
    return destinos


def _conversas_com_outro_destino(arvore: ast.Module, destinos: dict[str, str]) -> set[int]:
    """Os literais que estão num argv (lista ou tupla) que leva um destino declarado.

    O argv leva o destino pelo ``*VARIAVEL`` da tupla declarada ou pelo nome no barramento escrito.
    """
    nomes = set(destinos.values())
    ids: set[int] = set()
    for no in ast.walk(arvore):
        if not isinstance(no, (ast.List, ast.Tuple)):
            continue
        leva = any(
            (isinstance(e, ast.Starred) and isinstance(e.value, ast.Name)
             and e.value.id in destinos)
            or (isinstance(e, ast.Constant) and e.value in nomes)
            for e in no.elts
        )
        if leva:
            ids.update(id(e) for e in no.elts)
    return ids


def _argvs(arvore: ast.Module) -> set[int]:
    return {
        id(e)
        for no in ast.walk(arvore)
        if isinstance(no, (ast.List, ast.Tuple))
        for e in no.elts
    }


def segundos_donos(fonte: str) -> list[tuple[int, str]]:
    """Os literais que falam com o BlueZ num arquivo. Docstring e comentário não.

    A régua julga pelo destino da conversa: o nome ``org.bluez`` e o caminho dele reprovam
    onde estiverem, e o programa que só fala com o BlueZ também. Uma ferramenta genérica do
    barramento (``busctl``, ``gdbus``, ``dbus-send``) reprova a menos que o módulo não nomeie
    o BlueZ em lugar nenhum e declare por inteiro outro destino (nome, caminho); num argv,
    o literal passa só se aquele argv leva esse destino; fora de argv (o nome dado ao
    ``which``), basta a declaração.
    """
    arvore = ast.parse(fonte)
    docs = _docstrings(arvore)
    literais = [
        (no, no.lineno, no.value.strip())
        for no in ast.walk(arvore)
        if isinstance(no, ast.Constant) and isinstance(no.value, str) and id(no) not in docs
    ]
    nomeia_o_bluez = any(
        _fala_o_nome_do_bluez(v) or "org.bluez" in v or "/org/bluez" in v
        for _n, _l, v in literais
    )
    destinos = {} if nomeia_o_bluez else _destinos_declarados(arvore)
    com_destino = _conversas_com_outro_destino(arvore, destinos)
    em_argv = _argvs(arvore)
    achados: list[tuple[int, str]] = []
    for no, linha, valor in literais:
        if _fala_o_nome_do_bluez(valor):
            achados.append((linha, valor))
            continue
        casou = _COMECA_COM_A_FERRAMENTA.match(valor)
        if valor in _FERRAMENTAS:
            ferramenta = valor
        elif casou:
            ferramenta = casou.group(1)
        else:
            continue
        conversa_com_outro = id(no) in com_destino or (
            id(no) not in em_argv and valor == ferramenta
        )
        if ferramenta in _DO_BARRAMENTO and destinos and conversa_com_outro:
            continue
        achados.append((linha, valor))
    return achados


def test_a_regua_de_dono_morde_um_executor_novo() -> None:
    """MORDIDA embutida: um executor novo, escrito como os nove de antes, reprova."""
    novo = (
        "import subprocess\n"
        "def espiar(caminho):\n"
        "    '''Lê o org.bluez pelo busctl — isto é docstring e não conta.'''\n"
        "    return subprocess.run(['busctl', 'get-property', 'org.bluez', caminho,\n"
        "                           'org.bluez.Device1', 'Connected'])\n"
    )
    assert [v for _l, v in segundos_donos(novo)] == [
        "busctl", "org.bluez", "org.bluez.Device1"
    ]


def test_a_regua_de_dono_morde_a_linha_inteira_e_a_f_string() -> None:
    """As duas formas que o ``fullmatch`` deixava passar, achadas na conferência."""
    novo = (
        "import subprocess\n"
        "SEM_BLUEZ = 'o `org.bluez` não respondeu no barramento'\n"
        "def derrubar(caminho, interface):\n"
        "    subprocess.run(f'busctl call org.bluez {caminho} Disconnect', shell=True)\n"
        "    return f'org.bluez.{interface}'\n"
    )
    assert sorted(v for _l, v in segundos_donos(novo)) == ["busctl call org.bluez", "org.bluez."]


def test_a_regua_julga_pelo_destino_e_nao_pelo_nome_do_programa() -> None:
    """O ``busctl`` que fala com o KWin não é um segundo dono do BlueZ; os outros três são."""
    kwin = (
        "_KWIN = ('org.kde.KWin', '/VirtualKeyboard', 'org.kde.kwin.VirtualKeyboard')\n"
        "def aberto():\n"
        "    return ['busctl', '--user', 'get-property', *_KWIN, 'visible']\n"
    )
    assert segundos_donos(kwin) == []
    sem_destino = "def aberto():\n    return ['busctl', '--user', 'tree', 'x']\n"
    assert [v for _l, v in segundos_donos(sem_destino)] == ["busctl"]
    com_bluez = kwin + "def derrubar(n):\n    return ['busctl', 'call', 'org.bluez', n]\n"
    assert sorted(v for _l, v in segundos_donos(com_bluez)) == ["busctl", "busctl", "org.bluez"]
    so_bluez = kwin + "def parear():\n    return ['bluetoothctl', 'pair']\n"
    assert [v for _l, v in segundos_donos(so_bluez)] == ["bluetoothctl"]


def test_a_isencao_vale_para_a_conversa_e_nao_para_o_modulo() -> None:
    """Outro ``busctl`` no módulo do KWin, sem o destino declarado no argv, reprova."""
    kwin = (
        "import shutil\n"
        "_KWIN = ('org.kde.KWin', '/VirtualKeyboard', 'org.kde.kwin.VirtualKeyboard')\n"
        "_FERRAMENTA = {'kwin': 'busctl'}\n"
        "def aberto():\n"
        "    shutil.which(_FERRAMENTA['kwin'])\n"
        "    return ['busctl', '--user', 'get-property', *_KWIN, 'visible']\n"
    )
    assert segundos_donos(kwin) == []
    destino_de_fora = kwin + (
        "def derrubar(destino, caminho):\n"
        "    return ['busctl', '--system', 'call', destino, caminho, 'Disconnect']\n"
    )
    assert [v for _l, v in segundos_donos(destino_de_fora)] == ["busctl"]
    pelo_caminho = kwin + "_ADAPTADOR = '/org/bluez/hci0'\n"
    assert [v for _l, v in segundos_donos(pelo_caminho)] == ["busctl", "busctl"]


def test_ninguem_fala_com_o_bluez_fora_do_dono() -> None:
    """Um ``busctl`` ou um ``org.bluez`` em ``src/`` fora de ``bluez_dbus.py`` reprova."""
    fora: list[str] = []
    for arquivo in sorted(SRC.rglob("*.py")):
        if arquivo == DONO:
            continue
        for linha, valor in segundos_donos(arquivo.read_text(encoding="utf-8")):
            fora.append(f"{arquivo.relative_to(RAIZ)}:{linha}: {valor!r}")
    assert fora == [], "segundo dono do BlueZ:\n" + "\n".join(fora)


def test_o_dono_tem_os_nomes_que_a_regua_procura() -> None:
    """Sem isto, a régua acima passaria sobre um dono que não os tem."""
    assert {v for _l, v in segundos_donos(DONO.read_text(encoding="utf-8"))} >= {
        "busctl", "org.bluez", "org.bluez.Adapter1", "org.bluez.Device1", "org.bluez.Agent1",
    }


class _KernelDeMentira:
    """O ``LeitorDoKernel`` do AR-MEDIDO-01, com o que o ioctl responderia."""

    class _Leitura:
        def __init__(self, endereco: str) -> None:
            self.endereco = endereco

    def __init__(self, enderecos: dict[int, str]) -> None:
        self._enderecos = enderecos

    def adaptadores(self) -> list[int]:
        return sorted(self._enderecos)

    def ler(self, numero: int) -> Any:
        return self._Leitura(self._enderecos[numero])


def test_o_endereco_do_adaptador_vem_do_kernel() -> None:
    """O texto é do terceiro, o número é do kernel — e o kernel ganha."""
    kernel = bd.enderecos_pelo_kernel(_KernelDeMentira({9: "aa:bb:cc:00:00:99"}))
    assert kernel == {"hci9": "aa:bb:cc:00:00:99"}

    barramento = bm.BarramentoDeMentira()
    dono = bd.DonoVivo(barramento, kernel=lambda: kernel)
    assert dono.ligar()
    assert dono.endereco_do_adaptador(bm.HCI) == "aa:bb:cc:00:00:99"

    sem_kernel = bd.DonoVivo(bm.BarramentoDeMentira())
    assert sem_kernel.ligar()
    assert sem_kernel.endereco_do_adaptador(bm.HCI) == bm.ADAPTADOR


def test_o_lugar_e_o_caminho_pci_e_as_portas() -> None:
    assert bd.lugar_de("0000:0c:00.3", "1.1.4") == "pci-0000:0c:00.3-usb-0:1.1.4"
    assert bd.lugar_de("0000:0c:00.3", "") == "pci-0000:0c:00.3"
    assert bd.lugar_de("", "1.4") == ""


def test_o_lugar_sai_no_adaptador_do_dono() -> None:
    dono = bd.DonoVivo(bm.BarramentoDeMentira(), lugares=lambda: {"hci9": "pci-x-usb-0:1.4"})
    assert dono.ligar()
    (adaptador,) = dono.adaptadores() or ()
    assert adaptador.lugar == "pci-x-usb-0:1.4"
    assert adaptador.endereco == bm.ADAPTADOR


def test_trocar_o_dongle_de_porta_e_percebido_e_dito(
    tmp_path: Path, trava_de_mentira: Path
) -> None:
    """D3: o nome segue o LUGAR. Mudar de porta é percebido e vai ao diário."""
    lugares = {"hci9": "pci-0000:0c:00.3-usb-0:1.2"}
    dono = bd.DonoVivo(bm.BarramentoDeMentira(), lugares=lambda: dict(lugares))
    assert dono.ligar()
    memoria = tmp_path / "lugares.json"

    assert dono.conferir_os_lugares(memoria=memoria) == ()
    lugares["hci9"] = "pci-0000:0c:00.3-usb-0:1.4"
    (mudanca,) = dono.conferir_os_lugares(memoria=memoria)

    assert mudanca.tipo == "mudou_de_porta"
    assert mudanca.lugar_antigo == "pci-0000:0c:00.3-usb-0:1.2"
    linhas = [e for e in diario_do_radio.ler() if e["o_que"] == bd.MUDOU_DE_LUGAR]
    assert linhas and linhas[-1]["frase"] == "Este adaptador mudou de porta."
    assert dono.conferir_os_lugares(memoria=memoria) == (), "a mesma mudança dita duas vezes"


def test_dongle_trocado_na_mesma_porta_e_outra_frase() -> None:
    (mudanca,) = bd.perceber_as_mudancas({"p1": "aa:bb:cc:00:00:01"}, {"p1": "aa:bb:cc:00:00:02"})
    assert mudanca.tipo == "trocado"
    assert mudanca.frase == "O adaptador desta porta foi trocado."
    assert bd.perceber_as_mudancas({}, {"p1": "aa:bb:cc:00:00:01"}) == ()


@pytest.mark.parametrize(
    ("bruto", "valor"),
    [
        ('{"type":"s","data":"Nintendo Estacao-T1"}', "Nintendo Estacao-T1"),
        ('s "Nintendo Estacao-T1"', "Nintendo Estacao-T1"),
        ('{"type":"b","data":true}', True),
        ("b false", False),
        ("u 9480", 9480),
        ("", None),
        (None, None),
    ],
)
def test_o_desembrulho_nao_mutila_nome_com_espaco(bruto: str | None, valor: Any) -> None:
    assert bd.desembrulhar(bruto) == valor


def _sonda_com(arvore: str | None) -> cf.Resultado:
    """A ``_sonda_bluez`` sobre um ``busctl`` de mentira que responde ``arvore`` (ou falha).

    Só a pergunta exata recebe a árvore: sem o ``--list`` o ``busctl`` real devolve a árvore
    desenhada (``└─/org/bluez``), e um dublê que responde a qualquer pergunta esconderia isso.
    """
    pergunta = [bd.FERRAMENTA, "--system", "tree", bd.SERVICO, "--list"]

    def rodar(argv: Any) -> Any:
        if arvore is None or list(argv) != pergunta:
            return (1, "")
        return (0, arvore)

    return cf._sonda_bluez(cf.Ambiente(rodar=rodar))


def test_a_sonda_do_bluez_pergunta_ao_dono_pela_raiz_e_pelo_filho() -> None:
    assert _sonda_com("/org/bluez\n/org/bluez/hci9\n").estado == cf.OK
    assert _sonda_com("/org/bluez/hci9\n").estado == cf.OK


@pytest.mark.parametrize("arvore", ["/x/org/bluez\n", "/org/bluezfalso\n", "", None])
def test_a_sonda_do_bluez_nao_aceita_caminho_que_so_contem_a_raiz(arvore: str | None) -> None:
    """MORDIDA: devolver o ``in`` aprova ``/x/org/bluez`` e reprova esta."""
    assert _sonda_com(arvore).estado == cf.QUEBROU


_ISENTOS_DO_CAMINHO: dict[str, str] = {}


def caminhos_do_bluez(fonte: str) -> list[tuple[int, str]]:
    """Os literais de caminho ``/org/bluez`` em código. Docstring e comentário não."""
    arvore = ast.parse(fonte)
    docs = _docstrings(arvore)
    return [
        (no.lineno, no.value.strip())
        for no in ast.walk(arvore)
        if isinstance(no, ast.Constant)
        and isinstance(no.value, str)
        and id(no) not in docs
        and "/org/bluez" in no.value
    ]


def _com_caminho_fora_do_dono(isentos: dict[str, str]) -> tuple[list[str], list[str]]:
    novos: list[str] = []
    achados: set[str] = set()
    for arquivo in sorted(SRC.rglob("*.py")):
        if arquivo == DONO:
            continue
        chave = arquivo.relative_to(SRC).as_posix()
        for linha, valor in caminhos_do_bluez(arquivo.read_text(encoding="utf-8")):
            achados.add(chave)
            if chave not in isentos:
                novos.append(f"{chave}:{linha}: {valor!r}")
    velhos = sorted(set(isentos) - achados)
    return novos, velhos


def test_a_regua_de_caminho_morde_um_re_compile_novo() -> None:
    novo = (
        "import re\n"
        "def f():\n"
        "    \'\'\'/org/bluez/hci0 em docstring não conta.\'\'\'\n"
        "N = re.compile(r\"^/org/bluez/hci\")\n"
        "M = f\"/org/bluez/{1}\"\n"
    )
    assert [v for _l, v in caminhos_do_bluez(novo)] == ["^/org/bluez/hci", "/org/bluez/"]


def test_ninguem_le_o_caminho_do_bluez_fora_do_dono() -> None:
    """Um quinto arquivo com o literal reprova; a isenção declara a razão do que resta."""
    assert all(_ISENTOS_DO_CAMINHO.values())
    novos, velhos = _com_caminho_fora_do_dono(_ISENTOS_DO_CAMINHO)
    assert novos == [], "segundo conhecedor do caminho do BlueZ:\n" + "\n".join(novos)
    assert velhos == [], f"isenção sem o literal (a tabela não envelhece): {velhos}"


def test_a_tabela_de_isencao_do_caminho_morde() -> None:
    """MORDIDA: tabela vazia reprova com o nome que resta; entrada sem literal reprova."""
    novos, _velhos = _com_caminho_fora_do_dono({})
    assert sorted({n.split(":")[0] for n in novos}) == sorted(_ISENTOS_DO_CAMINHO)
    _novos, velhos = _com_caminho_fora_do_dono(
        {**_ISENTOS_DO_CAMINHO, "integrations/contratos_de_fora.py": "sem literal"}
    )
    assert velhos == ["integrations/contratos_de_fora.py"]


@pytest.mark.parametrize(
    ("caminho", "esperado"),
    [
        ("/org/bluez/hci0", "hci0"),
        ("/org/bluez/hci12", "hci12"),
        ("/org/bluez/hci0/dev_AA_BB_CC_00_00_FF", None),
        ("/org/bluez", None),
        ("/x/org/bluez/hci0", None),
        ("/org/bluez/hci0/", None),
        ("/org/bluez/hci0\n", None),
    ],
)
def test_o_dono_diz_o_hci_so_do_caminho_de_adaptador(caminho: str, esperado: str | None) -> None:
    """O adaptador é a ÚNICA forma que responde; o nó de aparelho, a raiz e o ``\\n`` no fim não."""
    assert bd.hci_do_adaptador(caminho) == esperado


@pytest.mark.parametrize(
    ("caminho", "esperado"),
    [
        ("/org/bluez/hci0/dev_AA_BB_CC_00_00_FF", "hci0"),
        ("/org/bluez/hci12/dev_aa_bb_cc_00_00_ff", "hci12"),
        ("/org/bluez/hci0/dev_AA_BB_CC_00_00_FF/sep1", None),
        ("/org/bluez/hci0/dev_AA_BB_CC", None),
        ("/org/bluez/hci0", None),
        ("/x/org/bluez/hci0/dev_AA_BB_CC_00_00_FF", None),
        ("/org/bluez/hci0/dev_AA_BB_CC_00_00_FF\n", None),
    ],
)
def test_o_dono_diz_o_hci_do_caminho_de_aparelho(caminho: str, esperado: str | None) -> None:
    """O ``conexao_zumbi`` pergunta aqui o adaptador do nó; o endpoint e o nó parcial não têm."""
    assert bd.hci_do_aparelho(caminho) == esperado


def test_o_zumbi_pergunta_ao_dono_o_no_do_aparelho() -> None:
    """``enderecos_que_o_bluez_conhece`` lê só nó de aparelho, pelo dono do caminho."""
    from hefesto_dualsense4unix.integrations import conexao_zumbi as cz

    arvore = "\n".join(
        [
            "/org/bluez",
            "/org/bluez/hci0",
            "/org/bluez/hci0/dev_AA_BB_CC_00_00_FF",
            "/org/bluez/hci0/dev_AA_BB_CC_00_00_FF/sep1",
            "/org/bluez/hci1/dev_02_FE_00_00_00_01",
            "/org/bluez/hci1/dev_02_FE_00",
        ]
    )

    def executor(argv: Any) -> str:
        return arvore if "tree" in list(argv) else ""

    assert cz.enderecos_que_o_bluez_conhece(executor=executor) == {
        ("hci0", "aa:bb:cc:00:00:ff"),
        ("hci1", "02:fe:00:00:00:01"),
    }
