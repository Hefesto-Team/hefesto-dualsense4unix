"""O broker entrega só as teclas declaradas do acionador, e a lista do root só cresce com a senha.

O-BROKER-ENTREGA-SO-AS-TECLAS-DECLARADAS-DO-ACIONADOR-01
(D-2811-O-BROKER-RETRANSMITE-SO-AS-TECLAS-DECLARADAS e
D-2811-O-APRENDER-A-TECLA-PEDE-A-SENHA-E-VALE-UMA-TECLA): o fd do ``eventN`` fica no broker, que
o lê e manda ao cliente, por um ``socketpair``, só os eventos das teclas da lista do root. A lista
guarda a chave e os códigos; a tecla nova entra pelo bilhete que o ``pkexec`` abre (uma tecla,
dois minutos); o install não semeia a lista, e o uninstall a preserva sem ``--purge-config``.
Tudo num ``/dev/input`` e ``/sys`` de mentira, com um pipe no lugar do nó.

MORDIDAS: devolver o fd cru em ``_cmd_open_acionador``, tirar o filtro das teclas em
``RetransmissorDoAcionador._do_no``, tirar ``aprender_a_tecla``, devolver a semeadura no install.
"""

from __future__ import annotations

import contextlib
import errno
import json
import os
import re
import socket
import stat
import struct
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.broker import hidraw_broker as hb
from hefesto_dualsense4unix.utils import maquina
from tests.unit import test_o_acionador_le_o_aparelho_declarado_sem_o_grupo_input as leitura

RAIZ = Path(__file__).resolve().parents[2]
CHAVE = leitura.CHAVE
QUADRO = struct.Struct("llHHi")
EV_KEY, EV_SYN = 1, 0
SYN_REPORT, SYN_DROPPED = 0, 3
TECLA_A, TECLA_B, TECLA_FORA = 30, 31, 44


class _OpsDePipe(hb.FsAclOps):
    """O ``FsAclOps`` com um pipe no lugar do nó: o teste escreve os eventos, o broker lê."""

    def __init__(self, mesa: leitura._Mesa) -> None:
        super().__init__(dev_input_root=str(mesa.dev), sys_class_input=str(mesa.sys))
        self.escritas: list[int] = []
        self.prisoes: list[bool] = []
        self.no_do_kernel: set[int] = set()

    def open_acionador(self, node: str, base: str, chave: str) -> int:
        leitura_, escrita = os.pipe()
        self.escritas.append(escrita)
        return leitura_

    def prender_acionador(self, fd: int, prender: bool) -> None:
        self.prisoes.append(prender)

    def teclas_apertadas(self, fd: int) -> set[int]:
        return set(self.no_do_kernel)

    def escrever(self, *eventos: tuple[int, int, int]) -> None:
        dado = b"".join(QUADRO.pack(1, 2, tipo, codigo, valor) for tipo, codigo, valor in eventos)
        os.write(self.escritas[-1], dado)

    def fechar_tudo(self) -> None:
        for fd in self.escritas:
            with contextlib.suppress(OSError):
                os.close(fd)


class _Cena:
    def __init__(self, tmp_path: Path, linhas_da_lista: list[str]) -> None:
        self.mesa = leitura._Mesa(tmp_path)
        self.no = self.mesa.no("event3")
        self.lista = self.mesa.autorizados
        self.escrever_a_lista(linhas_da_lista)
        self.ops = _OpsDePipe(self.mesa)
        self.estado = self.mesa.broker()
        self.estado._ops = self.ops
        self.aberturas: list[socket.socket] = []

    def escrever_a_lista(self, linhas: list[str]) -> None:
        self.lista.write_text("".join(f"{linha}\n" for linha in linhas), encoding="ascii")
        self.lista.chmod(0o644)

    def pedir(self, *, aprender: bool = False) -> tuple[dict[str, Any], int | None]:
        pedido: dict[str, Any] = {"cmd": "open", "node": self.no, "acionador": CHAVE}
        if aprender:
            pedido["aprender"] = True
        resposta, fd = self.estado.handle_line(1, leitura.UID, json.dumps(pedido).encode())
        return dict(resposta), fd

    def abrir(self, *, aprender: bool = False) -> tuple[maquina.AparelhoRetransmitido, Any]:
        resposta, fd = self.pedir(aprender=aprender)
        assert resposta["ok"] and fd is not None, resposta
        (_rid, relay), = self.estado.retransmissores_novos()
        return maquina.AparelhoRetransmitido(socket.socket(fileno=fd), self.no), relay

    def encerrar(self) -> None:
        self.estado.soltar_os_retransmissores()
        self.ops.fechar_tudo()


def _lido(aparelho: maquina.AparelhoRetransmitido) -> list[tuple[int, int, int]]:
    achados: list[tuple[int, int, int]] = []
    while (ev := aparelho.read_one()) is not None:
        achados.append((ev.type, ev.code, ev.value))
    return achados


@pytest.fixture
def cena(tmp_path: Path):  # type: ignore[no-untyped-def]
    vivas: list[_Cena] = []

    def nova(linhas: list[str]) -> _Cena:
        c = _Cena(tmp_path, linhas)
        vivas.append(c)
        return c

    yield nova
    for c in vivas:
        c.encerrar()


def test_o_cliente_recebe_so_as_teclas_declaradas(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A},{TECLA_B}"])
    aparelho, relay = c.abrir()
    c.ops.escrever((EV_KEY, TECLA_FORA, 1), (EV_SYN, SYN_REPORT, 0),
                   (EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0),
                   (EV_KEY, TECLA_FORA, 0), (EV_SYN, SYN_REPORT, 0),
                   (EV_KEY, TECLA_B, 1), (EV_KEY, TECLA_B, 0), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert _lido(aparelho) == [
        (EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0),
        (EV_KEY, TECLA_B, 1), (EV_KEY, TECLA_B, 0), (EV_SYN, SYN_REPORT, 0)]
    assert aparelho.active_keys() == [TECLA_A]


def test_o_pedido_nao_manda_fd_de_evdev_e_o_laco_real_alimenta_o_fluxo(
        cena: Any, tmp_path: Path) -> None:
    """Pelo ``Broker`` de verdade e um ``SCM_RIGHTS`` de verdade: o único fd é o do socket."""
    c = cena([f"{CHAVE} {TECLA_A}"])
    nosso, do_cliente = socket.socketpair()
    broker = hb.Broker(c.estado, peercred_fn=lambda _s: (os.getpid(), leitura.UID, 0),
                       log=lambda *_a, **_k: None)
    assert broker.register_client(nosso) is not None
    do_cliente.send(json.dumps({"cmd": "open", "node": c.no, "acionador": CHAVE}).encode() + b"\n")
    broker.step(1.0)
    _dado, ancilar, _flags, _addr = do_cliente.recvmsg(4096, socket.CMSG_SPACE(4 * 4))
    fds = [fd for nivel, tipo, bruto in ancilar
           if (nivel, tipo) == (socket.SOL_SOCKET, socket.SCM_RIGHTS)
           for (fd,) in struct.iter_unpack("i", bruto[:len(bruto) - len(bruto) % 4])]
    assert len(fds) == 1
    modo = os.fstat(fds[0]).st_mode
    assert stat.S_ISSOCK(modo) and not stat.S_ISCHR(modo)
    aparelho = maquina.AparelhoRetransmitido(socket.socket(fileno=fds[0]), c.no)

    c.ops.escrever((EV_KEY, TECLA_A, 1), (EV_KEY, TECLA_FORA, 1), (EV_SYN, SYN_REPORT, 0))
    broker.step(1.0)
    assert _lido(aparelho) == [(EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0)]
    aparelho.close()
    broker.step(1.0)
    assert c.estado.retransmissor(1) is None, "o fim do socket do cliente tem de fechar o nó"
    c.estado.soltar_os_retransmissores()


def test_o_bilhete_ensina_uma_tecla_e_se_gasta(cena: Any) -> None:
    c = cena([f"{CHAVE} aprende={int(time.time()) + 60}"])
    aparelho, relay = c.abrir(aprender=True)
    c.ops.escrever((EV_KEY, TECLA_FORA, 1), (EV_SYN, SYN_REPORT, 0),
                   (EV_KEY, TECLA_FORA, 0), (EV_SYN, SYN_REPORT, 0),
                   (EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert _lido(aparelho) == [
        (EV_KEY, TECLA_FORA, 1), (EV_SYN, SYN_REPORT, 0),
        (EV_KEY, TECLA_FORA, 0), (EV_SYN, SYN_REPORT, 0)]
    assert hb.ler_a_lista_dos_acionadores(str(c.lista))[CHAVE] == hb.AutorizacaoDoAcionador(
        frozenset({TECLA_FORA}), None)
    c.ops.escrever((EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert _lido(aparelho) == []
    assert c.lista.read_text(encoding="ascii") == f"{CHAVE} {TECLA_FORA}\n"


def test_o_fluxo_de_uso_nao_aprende_nem_com_o_bilhete_de_pe(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A} aprende={int(time.time()) + 60}"])
    aparelho, relay = c.abrir()
    c.ops.escrever((EV_KEY, TECLA_FORA, 1), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert _lido(aparelho) == []
    assert c.lista.read_text(encoding="ascii").split()[1] == str(TECLA_A)
    assert hb.ler_a_lista_dos_acionadores(str(c.lista))[CHAVE].teclas == {TECLA_A}


@pytest.mark.parametrize("linha", [
    f"{CHAVE} {TECLA_A}", f"{CHAVE} aprende=1", f"{CHAVE}"], ids=["so-teclas", "vencido", "nu"])
def test_aprender_sem_o_bilhete_de_pe_e_recusado(cena: Any, linha: str) -> None:
    c = cena([linha])
    resposta, fd = c.pedir(aprender=True)
    assert fd is None and resposta["error"] == "reject_nao_autorizado", resposta


def test_so_o_bilhete_sem_teclas_nao_serve_o_uso_normal(cena: Any) -> None:
    c = cena([f"{CHAVE} aprende={int(time.time()) + 60}"])
    resposta, fd = c.pedir()
    assert fd is None and resposta["error"] == "reject_nao_autorizado", resposta


def test_o_syn_dropped_e_resolvido_no_broker_e_o_cliente_nunca_o_ve(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A},{TECLA_B}"])
    aparelho, relay = c.abrir()
    c.ops.escrever((EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert _lido(aparelho) == [(EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0)]

    c.ops.no_do_kernel = {TECLA_B, TECLA_FORA}
    c.ops.escrever((EV_SYN, SYN_DROPPED, 0), (EV_KEY, TECLA_FORA, 0), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    recebido = _lido(aparelho)
    assert (EV_SYN, SYN_DROPPED, 0) not in recebido
    assert recebido == [(EV_KEY, TECLA_A, 0), (EV_KEY, TECLA_B, 1), (EV_SYN, SYN_REPORT, 0)]
    assert aparelho.active_keys() == [TECLA_B]


def test_tirar_a_chave_da_lista_encerra_o_fluxo(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    aparelho, relay = c.abrir()
    agora = {"t": time.time()}
    relay._relogio = lambda: agora["t"]
    c.ops.escrever((EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0))
    assert relay.andar()
    assert hb.retirar_o_acionador_autorizado(CHAVE, str(c.lista))
    agora["t"] += hb.RELER_A_LISTA_A_CADA_S + 1
    c.ops.escrever((EV_KEY, TECLA_A, 0), (EV_SYN, SYN_REPORT, 0))
    assert not relay.andar()
    assert _lido(aparelho)[:2] == [(EV_KEY, TECLA_A, 1), (EV_SYN, SYN_REPORT, 0)]


def test_o_cliente_prende_e_solta_o_teclado_pelo_socket(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    aparelho, relay = c.abrir()
    aparelho.grab()
    assert relay.andar()
    aparelho.ungrab()
    assert relay.andar()
    assert c.ops.prisoes == [True, False]


def test_o_fim_do_fluxo_levanta_oserror_no_cliente(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    aparelho, relay = c.abrir()
    relay.fechar()
    with pytest.raises(OSError) as erro:
        aparelho.read_one()
    assert erro.value.errno == errno.ENODEV
    aparelho.close()


def test_o_aparelho_que_sai_do_nó_encerra_o_fluxo(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    _aparelho, relay = c.abrir()
    os.close(c.ops.escritas[-1])
    assert not relay.andar()


def test_o_fd_servido_que_nao_e_o_fluxo_e_recusado_no_cliente() -> None:
    leitura_, escrita = os.pipe()
    os.close(escrita)
    with pytest.raises(OSError) as erro:
        maquina._aparelho_retransmitido(leitura_, "/dev/input/event3")
    assert erro.value.errno in (errno.EPROTOTYPE, errno.ENOTSOCK)
    os.close(leitura_)


def test_o_socket_de_outro_tipo_recusado_fica_aberto_para_quem_chamou_fechar() -> None:
    """Quem chama fecha o fd na recusa; fechar aqui também fecharia duas vezes o mesmo número."""
    errado, par = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    fd = errado.detach()
    try:
        with pytest.raises(OSError) as erro:
            maquina._aparelho_retransmitido(fd, "/dev/input/event3")
        assert erro.value.errno == errno.EPROTOTYPE
        assert stat.S_ISSOCK(os.fstat(fd).st_mode), "a recusa fechou o fd que é de quem chamou"
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)
        par.close()


def _broker_com_fluxo(c: Any) -> tuple[hb.Broker, socket.socket, maquina.AparelhoRetransmitido]:
    broker = hb.Broker(c.estado, peercred_fn=lambda _s: (os.getpid(), leitura.UID, 0),
                       log=lambda *_a, **_k: None)
    nosso, do_cliente = socket.socketpair()
    assert broker.register_client(nosso) is not None
    do_cliente.send(json.dumps({"cmd": "open", "node": c.no, "acionador": CHAVE}).encode() + b"\n")
    broker.step(1.0)
    _dado, ancilar, _flags, _addr = do_cliente.recvmsg(4096, socket.CMSG_SPACE(4))
    (fd,) = struct.unpack("i", ancilar[0][2][:4])
    return broker, do_cliente, maquina.AparelhoRetransmitido(socket.socket(fileno=fd), c.no)


def test_a_troca_de_usuario_fecha_o_fluxo_da_conta_que_ficou_atras(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    broker, conexao, aparelho = _broker_com_fluxo(c)
    try:
        c.estado.allowed_uid = None
        broker._soltar_quem_ficou_atras(leitura.UID + 1)
        assert c.estado.retransmissor(1) is None, "o fluxo da conta que ficou atrás seguiu vivo"
        with pytest.raises(OSError):
            aparelho.read_one()
    finally:
        aparelho.close()
        conexao.close()


def test_o_tique_da_troca_fecha_o_fluxo_mesmo_sem_conexao_nenhuma(
        cena: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    broker, conexao, aparelho = _broker_com_fluxo(c)
    try:
        conexao.close()
        broker.step(1.0)
        assert not broker._peer_uids and c.estado.retransmissor(1) is not None
        monkeypatch.setattr(broker, "_ficou_atras", lambda uid, *_a: uid == leitura.UID)
        broker._soltar_na_troca()
        assert c.estado.retransmissor(1) is None, "o fluxo sem conexão escapou do tique da troca"
    finally:
        aparelho.close()


def test_a_troca_poupa_o_fluxo_da_conta_da_frente(cena: Any) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    broker, conexao, aparelho = _broker_com_fluxo(c)
    try:
        c.estado.allowed_uid = None
        broker._soltar_quem_ficou_atras(leitura.UID)
        assert c.estado.retransmissor(1) is not None
    finally:
        aparelho.close()
        conexao.close()


def test_o_cliente_que_recebe_o_fd_errado_o_fecha_e_diz_a_frase_do_aparelho(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import evdev

    mesa = leitura._Mesa(tmp_path)
    mesa.no("event3")
    monkeypatch.setattr(maquina, "RAIZ_DAS_ENTRADAS", str(mesa.sys))
    monkeypatch.setattr(evdev, "InputDevice", leitura._recusar)
    leitura_, escrita = os.pipe()
    os.close(escrita)
    with pytest.raises(maquina.AparelhoNaoAbreError):
        maquina.abrir_o_aparelho_de_entrada(
            "event3", pedir_ao_broker=lambda _n, _c: (leitura_, ""))
    with pytest.raises(OSError):
        os.fstat(leitura_)


def test_o_teto_de_fluxos_recusa_o_de_alem(cena: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    c = cena([f"{CHAVE} {TECLA_A}"])
    monkeypatch.setattr(hb, "MAXIMO_DE_RETRANSMISSORES", 1)
    _aparelho, _relay = c.abrir()
    resposta, fd = c.pedir()
    assert fd is None and resposta["error"] == "reject_demais_acionadores"


def test_as_teclas_apertadas_do_kernel_saem_do_mapa_de_bits(
        monkeypatch: pytest.MonkeyPatch) -> None:
    def ioctl(_fd: int, _pedido: int, buf: bytearray, _mut: bool) -> None:
        buf[TECLA_A // 8] |= 1 << (TECLA_A % 8)
        buf[0x2FE // 8] |= 1 << (0x2FE % 8)

    monkeypatch.setattr(hb.fcntl, "ioctl", ioctl)
    assert hb.FsAclOps.teclas_apertadas(0) == {TECLA_A, 0x2FE}


def test_a_lista_le_as_teclas_o_bilhete_e_ignora_o_lixo(tmp_path: Path) -> None:
    lista = tmp_path / "autorizados"
    lista.write_text(
        f"{CHAVE} 30,31 aprende=99\nlixo\n046d:c31c:0123abcd 5 900 x\n0000:0000:00000000 1000\n",
        encoding="ascii")
    lista.chmod(0o644)
    lido = hb.ler_a_lista_dos_acionadores(str(lista))
    assert lido[CHAVE] == hb.AutorizacaoDoAcionador(frozenset({30, 31}), 99.0)
    assert lido["046d:c31c:0123abcd"].teclas == {5}
    assert lido["0000:0000:00000000"].teclas == frozenset()
    assert not lido[CHAVE].aprende(100.0) and lido[CHAVE].aprende(98.0)


def test_aprender_a_tecla_respeita_o_teto_e_o_bilhete(tmp_path: Path) -> None:
    lista = tmp_path / "autorizados"
    cheias = ",".join(str(n) for n in range(hb.MAXIMO_DE_TECLAS_DO_ACIONADOR))
    lista.write_text(f"{CHAVE} {cheias} aprende=2000\n", encoding="ascii")
    lista.chmod(0o644)
    assert not hb.aprender_a_tecla(CHAVE, 700, str(lista), 1000.0)
    assert not hb.aprender_a_tecla(CHAVE, 5, str(lista), 3000.0)
    assert hb.aprender_a_tecla(CHAVE, 5, str(lista), 1000.0)
    assert "aprende" not in lista.read_text(encoding="ascii")
    assert not hb.aprender_a_tecla(CHAVE, 6, str(lista), 1000.0)


def test_autorizar_com_teclas_passa_a_chave_e_os_codigos_pelo_stdin(tmp_path: Path) -> None:
    ajudante = tmp_path / "acionador-raiz"
    ajudante.write_text("#!/bin/sh\n")
    ajudante.chmod(0o755)
    chamadas: list[str] = []

    def rodar(_argv: list[str], **kw: Any) -> Any:
        chamadas.append(kw["input"])
        return SimpleNamespace(returncode=0)

    assert maquina.autorizar_o_acionador(
        CHAVE, [31, 30, 30], pkexec="/usr/bin/pkexec", ajudante=str(ajudante),
        rodar=rodar) is None
    assert chamadas == [f"{CHAVE} 30,31\n"]
    for torta in ([], [768], [-1], list(range(65))):
        assert maquina.autorizar_o_acionador(
            CHAVE, torta, pkexec="/usr/bin/pkexec", ajudante=str(ajudante),
            rodar=rodar) == maquina.FRASE_O_APARELHO_NAO_ABRE
    assert len(chamadas) == 1


def test_o_pedido_de_aprender_so_vai_ao_broker_quando_o_clique_pede(
        monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: list[tuple[str, str, bool]] = []

    class _Cliente:
        def __init__(self, **_kw: Any) -> None:
            pass

        def abrir_acionador(self, no: str, chave: str, *, aprender: bool = False) -> Any:
            pedidos.append((no, chave, aprender))
            return None, "recusado"

        def close(self) -> None:
            pass

    import hefesto_dualsense4unix.integrations.hidraw_broker_client as cliente

    monkeypatch.setattr(cliente, "HidrawBrokerClient", _Cliente)
    assert maquina._pedir_o_acionador_ao_broker("/dev/input/event3", CHAVE) == (None, "recusado")
    maquina._pedir_o_acionador_ao_broker("/dev/input/event3", CHAVE, True)
    assert [p[2] for p in pedidos] == [False, True]


def test_esperar_a_proxima_tecla_abre_o_aparelho_para_aprender(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
    from tests.unit import test_os_acionadores_usb_entram_como_botoes as usb

    usb._cena(a08, monkeypatch, usb._declarado())
    monkeypatch.setattr(a08, "_RAIZ_DAS_ENTRADAS", str(usb._sys_de_mentira(tmp_path / "input")))
    chamadas: list[tuple[str, dict[str, Any]]] = []

    def abrir(evento: str, **kw: Any) -> Any:
        chamadas.append((evento, kw))
        return SimpleNamespace(fd=-1, close=lambda: None)

    monkeypatch.setattr(maquina, "abrir_o_aparelho_de_entrada", abrir)
    monkeypatch.setattr(a08, "_ABRIR_O_EVENTO", None)
    monkeypatch.setattr(a08.fios, "soltar", lambda *_a: None)
    a08.usar_como_botoes(None, {"alvo": usb.CHAVE}, None)
    assert a08.acionador_nova_tecla(None, {}, None) == {"armou": True}
    assert chamadas == [("event7", {"aprender": True})]


def _trecho_do_uninstall() -> str:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    marca = '        if [[ "${KEEP_CONFIG}" -eq 1 ]]; then\n            log "preservando a lista'
    inicio = texto.index(marca)
    fim = texto.index("\n        fi\n", inicio) + len("\n        fi\n")
    return texto[inicio:fim]


@pytest.mark.parametrize(("keep", "apaga"), [(1, False), (0, True)])
def test_o_uninstall_preserva_a_lista_sem_purge_config(keep: int, apaga: bool) -> None:
    roteiro = (
        "log() { :; }\nsudo() { printf '%s\\n' \"$*\"; }\n"
        f"KEEP_CONFIG={keep}\n{_trecho_do_uninstall()}")
    feito = subprocess.run(["bash", "-c", roteiro], capture_output=True, text=True, check=False,
                           timeout=30)
    assert feito.returncode == 0, feito.stderr
    assert ("rm -rf /var/lib/hefesto-dualsense4unix/acionadores" in feito.stdout) is apaga
    assert not re.search(r"^\s*sudo rm -rf /var/lib/hefesto-dualsense4unix/acionadores",
                         (RAIZ / "uninstall.sh").read_text(encoding="utf-8").replace(
                             _trecho_do_uninstall(), ""), re.M)


def test_o_install_nao_le_o_maquina_json_para_a_lista_do_root() -> None:
    camada = (RAIZ / "scripts" / "lib" / "camada_de_maquina.sh").read_text(encoding="utf-8")
    assert "semear" not in camada and "_chaves_dos_acionadores_declarados" not in camada
    ajudante = (RAIZ / "scripts" / "hefesto_acionador_raiz.sh").read_text(encoding="utf-8")
    assert "semear" not in ajudante
