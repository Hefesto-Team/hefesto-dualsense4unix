from __future__ import annotations

import itertools
import json
import os
import struct
import subprocess
import sys
import threading
import time
import zlib
from multiprocessing import Pipe
from pathlib import Path
from time import monotonic, sleep
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

CASA_RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CASA_RAIZ / "scripts"))

from bancada import comparar, controle as ct, gravador as gr, jogo, olhos, operar, pousado, som
from bancada.contrato import (
    Aparelho, CENARIOS, Cenario, Espera, Estimulo, Leitura, Observador, Passo, a_promover, julgar, ler_cenario, ler_recibos,
    recibos_das_voltas, soma_do_modelo,
)
from bancada.rodar import Ensaio, NAO_MEDIDO, PASSOU, Pecas, REPROVOU, juntar

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.integrations import alto_falante_bt as _som_bt, hidraw_broker_client, pad_usb
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import frame_opus_do_report


CONTROLE_CORPOS = pytest.mark.parametrize("transporte", ["cabo", "radio"])
CONTROLE_MODELOS = pytest.mark.parametrize("modelo", ["dualsense", "edge", "dualshock4"])
CONTROLE_MAC = "02:fe:00:00:00:1e"
CONTROLE_AVESSO = bytes.fromhex(CONTROLE_MAC.replace(":", ""))[::-1]
CONTROLE_DS = ("dualsense", "radio")


def _controle_crc(cru, semente=rep.BT_INPUT_CRC_SEED):
    return int.from_bytes(cru[-4:], "little") == rep.bt_crc32(cru[:-4], seed=semente)


def _controle_m(botao, modelo=""):
    return ct.montar_miolo(modelo, ct.Estado(botoes={botao} - {""}), 1, 0)


@pytest.fixture
def controle_a():
    mesa = ct.ControlesVirtuais()

    def montar(*aparelhos):
        mesa.montar(Cenario("", (), "simulado", aparelhos or (Aparelho(1, "radio"),), ()))
        return mesa

    yield montar
    mesa.desmontar()


def _controle(mesa, faz, em=1, por_s=0.0, **valores):
    mesa.fazer(Passo(f"controle.{faz}", em, valores, por_s=por_s))
    sleep(0.02)


def _controle_q(mesa, por_s):
    desde = monotonic()
    sleep(por_s)
    return [q for t, q in tuple(mesa.controles[1].fio.quadros) if t >= desde]


def _controle_le(mesa, lugar=1):
    a, fio = mesa.controles[lugar].aparelho, mesa.controles[lugar].fio
    return ct.ler_miolo(a.modelo, gr.miolo_do_relatorio(a.modelo, a.transporte, fio.quadros[-1][1]))


@pytest.mark.parametrize(("botao", "byte", "valor"), [
    ("cross", 8, 0x28), ("dpad_left", 8, 6), ("mic_btn", 10, 4), ("traseira_direita", 10, 0x80)])
def test_controle_o_botao_sai_no_bit(botao, byte, valor):
    cabo, radio = (ct.envelopar("edge", t, _controle_m(botao, "edge"), 1) for t in ("cabo", "radio"))
    assert [cabo[0], len(cabo), cabo[byte]] == [1, 64, valor] and _controle_crc(radio)
    assert [radio[0], len(radio), radio[byte + 1]] == [0x31, 78, valor]


@CONTROLE_CORPOS
@CONTROLE_MODELOS
def test_controle_o_gesto_chega(controle_a, modelo, transporte):
    m = controle_a(Aparelho(1, transporte, modelo), Aparelho(2, "cabo"))
    _controle(m, "botao", 2, 0.05, botao="circle")
    assert {q[8] >> 4 for _, q in tuple(m.controles[2].fio.quadros)} == {0, 4} and not _controle_le(m, 2).botoes
    for faz, valores in (
        ("botao", {"botao": ["cross", "dpad_up"], "segura": 1}), ("eixo", {"lx": 3, "ry": 250}), ("gatilho", {"l2": 200}),
        ("toque", {"dedos": [[300, 200], [1500, 900]]}), ("giro", {"x": -5000}), ("aceleracao", {"z": 4000}),
        ("bateria", {"nivel": 3, "carga": "carregando"}), ("mudo", {}), ("fone", {"microfone": True})):
        _controle(m, faz, **valores)
    e = _controle_le(m)
    assert e.botoes == {"cross", "dpad_up", "l2_btn"} and e.dedos == [(300, 200), (1500, 900)]
    assert [e.eixos[n] for n in ("lx", "ry", "l2")] == [3, 250, 200] and (e.giro[0], e.aceleracao[2], e.nivel, e.carga) == (-5000, 4000, 3, "carregando")
    assert e.fone and e.microfone and e.mudo is (modelo != "dualshock4")
    _controle(m, "solta")
    assert not _controle_le(m).botoes


@CONTROLE_CORPOS
@CONTROLE_MODELOS
def test_controle_a_origem(modelo, transporte):
    corpo = ct.ler_corpo(modelo, transporte)
    publicas = ("captura real", "fonte pública")
    assert corpo.origem.startswith(publicas)
    for r in corpo.respostas.values():
        assert r.origem.startswith("suposta" if modelo == "edge" else publicas)
        vestida = r.vestida(CONTROLE_MAC)
        assert not r.crc or _controle_crc(vestida, rep.BT_FEATURE_CRC_SEED)
        assert r.endereco is None or vestida[1:7] == CONTROLE_AVESSO


def test_controle_e_fisico():
    for bus, onde in ((5, "/devices/virtual/misc/uhid/5"), (3, "/devices/platform/vhci_hcd.0/1-5")):
        assert not pad_usb.e_pad_nosso(onde, phys=ct.ADAPTADORES[0], uniq=ct.endereco_do_lugar(1), bus=bus, ler=lambda _: "")


def test_controle_so_na_vm(tmp_path, monkeypatch):
    linha = tmp_path / "x"
    linha.write_text("virtme")
    ct.exigir_a_vm(linha)
    linha.write_text("")
    monkeypatch.setattr(ct, "exigir_a_vm", lambda exigir=ct.exigir_a_vm: exigir(linha))
    monkeypatch.setattr(ct.subprocess, "run", None)
    for fio in (ct.FioUhid(), ct.FioGadget()):
        with pytest.raises(ct.ForaDaVmError):
            fio.ligar(None, "", 4, print, print)
    ordem, fio._porta = [], 4
    fio._largar = lambda: ordem.append("fecha")
    fio._soltar_a_porta = ordem.append
    fio.desligar()
    assert ordem == ["fecha", 4]


def test_controle_as_falhas(controle_a):
    m = controle_a()
    _controle(m, "buraco", ms=200)
    assert not _controle_q(m, 0.13) and _controle_q(m, 0.2)
    _controle(m, "silencio")
    assert not _controle_q(m, 0.1)
    _controle(m, "silencio", liga=False)
    _controle(m, "perda", perde=3, de_cada=4)
    assert {(b[8] - a[8]) % 256 for a, b in itertools.pairwise(_controle_q(m, 0.3))} == {4}
    _controle(m, "perda", perde=0, de_cada=1)
    _controle(m, "atraso", ms=200)
    _controle(m, "botao", botao="cross", segura=True)
    assert not any(q[9] & 0x20 for q in _controle_q(m, 0.1))
    sleep(0.2)
    assert _controle_le(m).botoes == {"cross"}
    _controle(m, "crc_ruim", quantos=5)
    assert sum(not _controle_crc(q) for q in _controle_q(m, 0.5)) == 5


def test_controle_volta_em_porta_que_o_produto_nao_ocupa(tmp_path, monkeypatch):
    estado = tmp_path / "status"
    fora = {3: "006", 7: "006"}
    estado.write_text("hub port sta spd dev sockfd local_busid\n" + "".join(
        f"hs  {p:04d} {fora.get(p, '004')} 000 00000000 000000 0-0\n" for p in range(ct.PORTAS)))
    ocupadas = ct.portas_ocupadas(estado)
    monkeypatch.setattr(ct, "portas_ocupadas", lambda: ocupadas)
    assert ocupadas == {3, 7}
    assert ct.outra_porta(4, {4, 5, 6}) == 1
    assert ct.outra_porta(4, {1, 4, 5, 6}) == 2
    with pytest.raises(RuntimeError):
        ct.outra_porta(4, {0, 1, 2, 4, 5, 6})


def test_controle_no_radio_nao_guarda_porta_do_cabo(controle_a):
    m = controle_a(Aparelho(1, "cabo"))
    _controle(m, "chega", 2, transporte="radio")
    _controle(m, "chega", 3, transporte="cabo")
    assert m.portas_do_cabo() == {m.controles[1].porta, m.controles[3].porta}


def test_controle_chega_sai_e_volta(controle_a):
    m = controle_a(Aparelho(1, "cabo"))
    _controle(m, "chega", 2, transporte="radio", modelo="edge")
    c = m.controles[1]
    porta = c.porta
    for como, outra, via in (({}, 0, "cabo"), ({"porta": "outra"}, 1, "cabo"), ({"transporte": "radio"}, 1, "radio")):
        _controle(m, "sai")
        assert not c.presente and m.controles[2].presente and ct.escritos()[-1].tipo == "saiu"
        _controle(m, "volta", **como)
        assert (c.porta != porta, c.fio.corpo.transporte) == (outra, via)
    _controle(m, "sai", None)
    _controle(m, "juntos", None, quais=[1, 2])
    assert abs(c.fio.quadros[0][0] - m.controles[2].fio.quadros[0][0]) < 0.1


def test_controle_que_sai_do_radio_nao_toma_a_porta_da_placa_do_computador(controle_a, monkeypatch):
    m = controle_a(Aparelho(1, "radio"))
    c = m.controles[1]
    minha = c.porta
    monkeypatch.setattr(ct, "portas_ocupadas", lambda: {minha})
    _controle(m, "sai")
    _controle(m, "volta", transporte="cabo")
    assert c.porta != minha and c.fio.corpo.transporte == "cabo"


def test_controle_que_volta_pelo_radio_nao_procura_porta(controle_a, monkeypatch):
    m = controle_a(Aparelho(1, "radio"), Aparelho(2, "radio"))
    monkeypatch.setattr(ct, "portas_ocupadas", lambda: set(range(8)))
    for faz, valores in (("volta", {}), ("volta", {"porta": "outra"}), ("juntos", {})):
        _controle(m, "sai", 1)
        _controle(m, "sai", 2)
        _controle(m, faz, 1, **valores)
        if faz == "volta":
            _controle(m, faz, 2, **valores)
        assert [m.controles[n].fio.corpo.transporte for n in (1, 2)] == ["radio", "radio"]


def test_controle_a_resposta_falha(controle_a):
    m = controle_a()
    responder = m.controles[1].fio.responder
    certa, _ = responder(5)
    for modo, quer in (("curta", (certa[:8], 0)), ("lenta", (certa, 1)), ("ausente", (None, 0)), ("muda", None),
                       ("trocada", (b"\x80" + certa[1:], 0)), ("certa", (certa, 0))):
        _controle(m, "resposta", id="05", modo=modo)
        assert responder(5) == quer
    escrever = m.controles[1].fio.escrever
    escrever("saida", b"a")
    desde = monotonic()
    escrever("feature", b"b")
    assert [(e.em, e.tipo, e.dados) for e in ct.escritos(desde)] == [(1, "feature", b"b")]


def test_controle_o_gravador_espera():
    botoes = [b for n, b in ((250, ""), (50, "circle"), (250, ""), (50, "cross"), (900, "")) for _ in range(n)]
    fonte = ((n / 250, _controle_m(b)) for n, b in enumerate(botoes))
    vistos = [ct.ler_miolo("", m).botoes for _, m in gr.gravar_pedido(gr.ROTEIRO[1], "", fonte).quadros]
    assert {"cross"} in vistos and {"circle"} not in vistos and not vistos[0] and not vistos[-1]


def test_controle_identidade(tmp_path):
    miolo, avesso = bytes(63), CONTROLE_AVESSO
    voz = bytearray(ct.envelopar("", "radio", miolo, 1))
    voz[1] |= 2
    assert gr.miolo_do_relatorio(*CONTROLE_DS, ct.assinar(voz, ct.SEMENTE_ENTRADA)) is None
    base = ct.ler_corpo(*CONTROLE_DS).respostas
    par = gr.forjar_resposta(9, b"\t" + avesso + b"\b%\0" + avesso + bytes(4), base[9])
    assert avesso not in par and gr.forjar_resposta(32, b" " * 64, base[32])[32:44] == bytes(12)
    fita = ct.Fita(*CONTROLE_DS, "x", b"x", {9: par}, {"x": ct.Trecho("x", ((0, miolo),))})
    gr.gravar_fita(tmp_path / "a", fita, {CONTROLE_MAC})
    assert ct.ler_fita(tmp_path / "a") == fita
    for vaza in (avesso, avesso[::-1]):
        with pytest.raises(ValueError, match="endereço"):
            gr.gravar_fita(tmp_path / "b", ct.replace(fita, respostas={9: vaza}), {CONTROLE_MAC})
    assert not (tmp_path / "b").exists()


def test_controle_o_gravador_so_le(tmp_path, monkeypatch):
    a = tmp_path / "hidraw9/device"
    a.mkdir(parents=True)
    no = a / "hidraw9"
    no.touch()
    (a / "report_descriptor").touch()
    (a / "uevent").write_text("HID_ID=5:54C:CE6\nHID_UNIQ=aa:bb:cc:00:00:1e\n")
    modos, abrir = [], os.open
    monkeypatch.setattr(gr.os, "open", lambda c, modo: modos.append(modo & os.O_ACCMODE) or abrir(c, modo))
    lido = gr.AparelhoDeVerdade(str(no), tmp_path)
    assert (lido.modelo, lido.transporte, modos) == (*CONTROLE_DS, [os.O_RDONLY])
    (a / "uevent").write_text(f"HID_ID=5:54C:CE6\nHID_UNIQ={CONTROLE_MAC}\n")
    with pytest.raises(ValueError, match="virtual do Hefesto"):
        gr.AparelhoDeVerdade(str(no), tmp_path)
    no.chmod(0)
    monkeypatch.setattr(hidraw_broker_client, "abrir_hidraw", lambda _no, escrita: SimpleNamespace(fd=[lido.fd, -1][escrita]))
    assert gr.abrir_para_ler(str(no)) == lido.fd
    lido.descritor = b""
    monkeypatch.setattr(gr, "pedidos_do_modelo", lambda *_: [])
    assert gr.rodar(lido, tmp_path / "x/y", dizer=str) == 0 and [*(tmp_path / "x/y").iterdir()]
    os.close(lido.fd)
    for veio in (41, 64):
        monkeypatch.setattr(gr.fcntl, "ioctl", lambda _, pedido, *__, veio=veio: min(veio, pedido >> 16 & 0x3FFF))
        assert len(gr.ler_resposta(0, 5)) == veio


def test_controle_a_gravacao_toca(controle_a, tmp_path, monkeypatch):
    m = controle_a()
    monkeypatch.setattr(ct, "GRAVACOES", tmp_path)
    gr.gravar_fita(tmp_path / "a", ct.Fita(*CONTROLE_DS, "x", b"", {}, {}), ())
    with pytest.raises(ValueError, match="gravação"):
        _controle(m, "chega", 2, gravacao="a")
    with pytest.raises(NotImplementedError):
        _controle(m, "pareia")
    desde = monotonic()
    m.controles[1].tocar(ct.Trecho("", tuple((i * 4000, _controle_m("square")) for i in range(50))), "")
    assert 0.18 < monotonic() - desde < 0.6
    todos = [q for _, q in m.controles[1].fio.quadros]
    seqs = [q[13:17][::-1] for q in todos]
    assert sum(q[9] & 0x10 > 0 for q in todos) == 50 and seqs == sorted({*seqs})


OLHOS_CENA = Cenario("x", (), "simulado", (), ())
OLHOS_P3 = "DualSense Wireless Controller (Hefesto P3)"
OLHOS_LUZ = jogo.do_common(cor=(1, 2, 3))


def _olhos_crc(semente, corpo):
    return corpo + struct.pack("<I", zlib.crc32(bytes([semente]) + corpo) & 0xFFFFFFFF)


OLHOS_VIAS = {"cabo": lambda c: bytes(rep.build_usb_report(c)), "radio": lambda c: bytes(rep.build_bt_report(c, seq=3)),
              "radio-do-sdl": lambda c: _olhos_crc(0xA2, (b"\x31\x02" + c).ljust(74, b"\0"))}


def _olhos_e(em, instante, tipo, dados=b""):
    return SimpleNamespace(**locals())


def _olhos_abre(olho):
    olho.comecar(OLHOS_CENA)
    return olho


def _olhos_um(olho, canal, em=None):
    ls = olho.ler(canal, em, 0.0)
    return ls[-1].valor if ls else None


@pytest.mark.parametrize("via", OLHOS_VIAS)
def test_olhos_leem_o_que_volta_ao_controle(via):
    c = bytearray(jogo.do_common(vibra=(200, 80), cor=(18, 52, 86), gatilho=("direito", jogo.bloco_do_efeito("Weapon", [2, 5, 200]))))
    c[1] |= rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE | rep.VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE
    c[8], c[43] = 2, sum(1 << i for i, acesa in enumerate(olhos.player_led_pattern(2)) if acesa)
    bom = OLHOS_VIAS[via](bytes(c))
    ruim = bom[:9] if via == "cabo" else bom[:-1] + b"\0"
    fila = []
    olho = _olhos_abre(olhos.OlhoDoControle(lambda desde: [e for e in fila if e.instante >= desde]))
    agora = time.monotonic()
    for em, dados in ((3, ruim), (2, bom)):
        fila.append(_olhos_e(em, agora + em, "saida", dados))
        assert (_olhos_um(olho, "luz.barra", em) is None) == (em == 3)
    assert [_olhos_um(olho, x, 2) for x in (
        "vibracao", "vibracao.fraca", "luz.barra", "luz.jogador", "luz.mudo", "gatilho", "saida.recusada")] == [
        200, 80, "#123456", 2, "piscando", "direito arma", None]
    fila += [_olhos_e(2, agora + 4, "saiu"), _olhos_e(2, agora + 5, "saida", OLHOS_VIAS[via](OLHOS_LUZ))]
    assert _olhos_um(olho, "saida.recusada", 3) and len(olho.ler("vibracao", 2, 0.0)) == 1


def test_olhos_a_luz_solta_no_radio_nao_fica_com_a_cor_de_antes():
    olho, solta = _olhos_abre(olhos.OlhoDoControle(lambda desde: [])), bytearray(rep.COMMON_LEN)
    solta[1] = rep.VALID_FLAG1_RELEASE_LEDS
    for via, fica in (("cabo", "#010203"), ("radio", "solta")):
        for c in (OLHOS_LUZ, bytes(solta)):
            olho.recebeu(1, OLHOS_VIAS[via](c), 1.0)
        assert (_olhos_um(olho, "luz.barra"), olho.controles[1].sente["luz.barra"]) == (fica, fica)
    assert olho.controles[1].sente["luz.jogador"] == 0


def test_olhos_leem_a_licenca_e_a_haptica():
    olho, sem = _olhos_abre(olhos.OlhoDoControle(lambda desde: [])), bytearray(rep.COMMON_LEN)
    sem[3] = 90
    olho.recebeu(1, bytes(rep.build_usb_report(sem)), 1.0)
    assert (_olhos_um(olho, "vibracao"), _olhos_um(olho, "vibracao.sem_licenca")) == (None, 90)
    agora = time.monotonic()
    motor = [jogo.do_common(vibra=x) for x in ((9, 7), (0, 0))]
    for ha, dados, parada in ((9, motor[0], 0), (6, OLHOS_LUZ, 6), (3, OLHOS_LUZ, 6), (2, motor[1], 6)):
        olho.recebeu(1, bytes(rep.build_usb_report(dados)), agora - ha)
        assert parada <= (_olhos_um(olho, "vibracao.parada") or 0) <= parada + 1
    assert [x.valor for x in olho.ler("vibracao", 1, 0.0)] == [9, 0, 0]
    corpo = bytes([0x36, 0x10, 0x80 | olhos.BLOCO_HAPTICA, 64]) + bytes([40, 246]) * 32
    olho.recebeu(1, _olhos_crc(0xA2, corpo.ljust(394, b"\0")), 2.0)
    assert [_olhos_um(olho, f"haptica{x}") for x in ("", ".esquerda", ".direita")] == [40, 40, 10]


@pytest.mark.parametrize("via", OLHOS_VIAS)
@pytest.mark.parametrize(("flags0", "flag2", "vibra"), [
    (0x01, 0, False), (0x02, 0, False), (0, 0x04, False), (0x01, 0x04, False), (0x03, 0, True), (0x02, 0x04, True)])
def test_olhos_so_dao_vibracao_na_chave_de_modo_medida_no_aparelho(via, flags0, flag2, vibra):
    olho, c = _olhos_abre(olhos.OlhoDoControle(lambda desde: [])), bytearray(rep.COMMON_LEN)
    c[0], c[2], c[3], c[rep.COMMON_VALID_FLAG2] = flags0, 80, 200, flag2
    olho.recebeu(1, OLHOS_VIAS[via](bytes(c)), 1.0)
    assert [_olhos_um(olho, x) for x in ("vibracao", "vibracao.sem_licenca")] == ([200, None] if vibra else [None, 200])


def test_olhos_acusam_troca_preso_dobro_e_atraso():
    olho = _olhos_abre(olhos.OlhoDoJogo())

    def diz(tipo, t, jogador, no):
        olho.do_jogo(locals() | {"nome": "cross"})

    diz("botao", 10.012, 2, "b")
    assert not julgar(Espera("jogo.botao", 1, igual="cross"), olho.ler("jogo.botao", 1, 0.0)).passou
    assert [_olhos_um(olho, x) for x in ("jogo.jogador", "jogo.preso", "jogo.dobro")] == [2, 1, None]
    assert olho.ler("jogo.atraso", None, 10.0)[0].valor == 12.0
    diz("solto", 10.5, 2, "b")
    diz("botao", 11.0, 1, "a")
    diz("botao", 11.004, 3, "c")
    assert (_olhos_um(olho, "jogo.preso", 2), _olhos_um(olho, "jogo.dobro", 3)) == (0, "cross")


def _olhos_entrada(via="cabo", *, botoes=8, lx=128, giro=0, z=8192, efeito=0, dedo=0x80, bateria=0):
    c = bytearray(63)
    c[:4], c[7], c[32], c[36], c[47], c[52] = bytes([lx, 128, 128, 128]), botoes, dedo, 0x80, efeito, bateria
    struct.pack_into("<6h", c, 15, giro, 0, 0, 0, 0, z)
    return b"\x01" + bytes(c) if via == "cabo" else _olhos_crc(0xA1, b"\x31\x01" + bytes(c) + bytes(9))


@pytest.mark.parametrize("via", ["cabo", "radio"])
def test_olhos_o_jogo_le_o_pad_pelo_hidraw(via):
    ditas = []
    leitor = jogo.LeitorHidraw(lambda tipo, jogador, nome="", valor=None, **_: ditas.append((jogador, tipo, nome or valor)))
    le, vem = os.pipe()
    leitor._no_do_fd[le] = "a"
    jogo.obedecer(leitor, {"faz": "vibra", "em": 3})
    leitor.abrir_pad("a", OLHOS_P3)
    for como in ({"botoes": 0x28, "lx": 255, "giro": 16384, "dedo": 1, "bateria": 7}, {}):
        os.write(vem, _olhos_entrada(via, **como))
        leitor.ler(le)
    os.close(vem)
    leitor.ler(le)
    dados = struct.pack("<B11h", 5, *(0,) * 3, *(8000, -8000) * 3, 500, 500)
    assert [jogo.giro_da_calibracao(x)[0] for x in (dados, b"")] == [0.0625, 2000 / 32767]
    assert ditas.pop(0)[:2] == (3, "recusa") and ditas == [(3, *x) for x in (
        ("controle", "dualsense"), ("botao", "cross"), ("eixo", "lx"), ("giro", 1000.0), ("toque", 1), ("bateria", 75),
        ("solto", "cross"), ("eixo", "lx"), ("giro", 0.0), ("toque", 0), ("bateria", 5), ("controle", "saiu"))]


def test_olhos_o_jogo_numera_pelo_lugar_do_pad():
    ditas = []
    leitor = jogo.LeitorEvdev(lambda tipo, nome="", **_: ditas.append((tipo, nome)) if tipo == "botao" else None)
    fisico = leitor.abrir_pad("a", "DualSense Wireless Controller")
    nosso = leitor.abrir_pad("b", OLHOS_P3.replace("P3", "P1"))
    assert (nosso.jogador, fisico.jogador) == (1, 2)
    for pad, marca in ((nosso, jogo.SONY), (fisico, jogo.MICROSOFT)):
        leitor._do_pad(SimpleNamespace(path=pad.no, info=SimpleNamespace(vendor=marca)), pad, SimpleNamespace(type=1, code=0x133, value=1), 1.0)
    assert ditas == [("botao", "triangle"), ("botao", "square")]


def test_olhos_o_posto_na_lista_do_jogo_nao_e_o_numero_do_nome(monkeypatch):
    olho = _olhos_abre(olhos.OlhoDoJogo())
    leitor = jogo.LeitorEvdev(lambda tipo, **resto: olho.do_jogo({"tipo": tipo, "t": 1.0, **resto}))
    nomes = {"event10": OLHOS_P3.replace("P3", "P1"), "event2": OLHOS_P3.replace("P3", "P2"), "event3": "Controle de fora"}
    monkeypatch.setattr(jogo, "nome_do_no", lambda no: nomes[no])
    monkeypatch.setattr(jogo.fcntl, "ioctl", lambda *_: 0)
    monkeypatch.setattr(leitor, "_evdev", SimpleNamespace(list_devices=lambda: list(nomes), InputDevice=lambda no: SimpleNamespace(
        path=no, name=nomes[no], fd=int(no[5:]), capabilities=lambda **_: {1: [0x130], 3: [0]})))
    monkeypatch.setattr(leitor, "_ja_apertado", lambda *_: None)
    monkeypatch.setattr(leitor, "fds", list)
    monkeypatch.setattr(leitor, "fechar", lambda: None)
    monkeypatch.setattr(jogo.Path, "write_text", lambda *_, **__: 0)
    le, escreve = os.pipe()
    os.close(escreve)
    assert jogo.jogar(leitor, le) == 0
    os.close(le)
    assert [(x.em, x.valor) for x in olho.ler("jogo.ordem", None, 0.0)] == [(1, 2), (2, 1), (3, None)]
    assert [x.valor for x in olho.ler("jogo.ordem", 2, 0.0)] == [1]
    olho.do_jogo({"tipo": "morreu", "t": 2.0, "valor": 0})
    assert not olho.ler("jogo.ordem", None, 0.0)


def test_olhos_o_jogo_diz_de_novo_o_pad_trocado_no_mesmo_numero(monkeypatch):
    ditas, (le, escreve), voltas = [], os.pipe(), iter((True, False, True))
    leitor = jogo.Leitor(lambda tipo, *_, **resto: ditas.append(resto["valor"]) if tipo == "le" else None)
    leitor.fds, leitor.bater, leitor.fechar = list, lambda: None, lambda: None

    def revistar():
        if (trocou := next(voltas, None)) is None:
            monkeypatch.setattr(jogo, "REVISTA_S", 60.0)
            os.close(escreve)
        for no in ("a", "b") if trocou else ():
            leitor.pads.pop(no, None)
            leitor.abrir_pad(no, OLHOS_P3)

    leitor.revistar = revistar
    monkeypatch.setattr(jogo, "REVISTA_S", 0.0)
    monkeypatch.setattr(jogo.Path, "write_text", lambda *_, **__: 0)
    assert jogo.jogar(leitor, le) == 0
    os.close(le)
    assert ditas == [2, 2]


OLHOS_NETO = """
import sys
print('{"tipo": "le", "t": 1, "valor": 2}', flush=True)
for linha in sys.stdin: sys.exit(3 if "fecha_mal" in linha else 0)
"""


@pytest.mark.parametrize(("fim", "codigo"), [("jogo.some", -9), ("jogo.fecha", 0), ("jogo.fecha_mal", 3)])
def test_olhos_o_jogo_acaba(fim, codigo):
    olho = _olhos_abre(olhos.OlhoDoJogo())
    peca = jogo.JogoDeMentira((sys.executable, "-c", OLHOS_NETO), olho.do_jogo)
    peca.montar(OLHOS_CENA)
    peca.fazer(Passo("jogo.abre"))
    assert _olhos_um(olho, "jogo.le") == 2
    peca.fazer(Passo(fim))
    peca.desmontar()
    assert (_olhos_um(olho, "jogo.morreu"), jogo.APPID) == (codigo, "9912345")


def test_olhos_leem_o_estado_do_servico(monkeypatch):
    resta = [{"rumble_ff": {"per_vpad": [{"player": 2, "motion_streaming": True}]},
              "gamepad_emulation": {"enabled": True, "flavor": "xbox", "caminho": "xbox"}, "controllers": [
        {"connected": True, "player": 1, "transport": "usb", "uniq": "aabbcc000001"},
        {"connected": False, "player": 3, "transport": "bt", "uniq": "aabbcc000003"}]}]
    monkeypatch.setattr(olhos, "lugares_da_mesa", lambda: {"aabbcc000001": 1, "aabbcc000003": 3})
    monkeypatch.setattr(olhos, "INTERVALO_DO_SERVICO_S", 0.01)
    monkeypatch.setattr(olhos, "perguntar_ao_servico", lambda onde, entradas, saude: (
        resta.pop() if resta and not (entradas or saude) else json.loads("calado")))
    olho = _olhos_abre(olhos.OlhoDoIpc("x"))
    fim = time.monotonic() + 5.0
    while _olhos_um(olho, "ipc.estado") != "calado" and time.monotonic() < fim:
        time.sleep(0.01)
    olho.parar()
    assert [x.valor for x in olho.ler("ipc.estado", None, 0.0)][:2] == ["vivo", "calado"]
    assert [_olhos_um(olho, f"ipc.{x}", n) for x, n in (("controles", None), ("modo", None), ("transporte", 1), ("transporte", 3), ("movimento", 2))] == [
        1, "xbox", "cabo", None, True]


def test_olhos_o_jogador_do_estado_e_do_aparelho_e_nao_do_numero(monkeypatch):
    mesa = SimpleNamespace(controles={n: SimpleNamespace(endereco=ct.endereco_do_lugar(n)) for n in (1, 2)})
    monkeypatch.setattr(ct, "na_mesa", lambda: mesa)

    def lidas(*numeros):
        liga = [{"connected": True, "player": n, "transport": "usb", "battery_pct": 10 * n, "uniq": ct.endereco_do_lugar(lugar).replace(":", "")}
                for lugar, n in enumerate(numeros, 1)]
        return [Leitura(*x, 0.0) for x in olhos.do_estado({"controllers": liga}, olhos.lugares_da_mesa())]

    def julga(lidos):
        return julgar(Espera("ipc.jogador", 2, 2), [x for x in lidos if (x.canal, x.em) == ("ipc.jogador", 2)]).estado

    assert (julga(lidas(1, 2)), julga(lidas(2, 1))) == (PASSOU, REPROVOU)
    assert [(x.em, x.valor) for x in lidas(2, 1) if x.canal == "ipc.bateria"] == [(1, 20), (2, 10)]
    assert [x.valor for x in lidas(1, 2, 3) if x.canal == "ipc.sem_lugar"] == [f"{ct.endereco_do_lugar(3).replace(':', '')} é o jogador 3"]


def test_olhos_fora_da_vm_nada_abrem(monkeypatch):
    monkeypatch.setattr(olhos, "na_maquina_virtual", lambda: False)
    monkeypatch.setattr(jogo, "abrir_leitor", lambda jeito: pytest.fail("abriu"))
    monkeypatch.setattr(sys, "argv", ["jogo.py"])
    with pytest.raises(RuntimeError):
        _olhos_abre(olhos.OlhoDoIpc())
    assert jogo.main() == 97


def _olhos_pousar(via="cabo", treme=(0, 0), arma=99.0, hz=250.0, mexe=False, buraco=99.0):
    olho = pousado.OlhoPousado()
    olho.pousadas[1] = pousado.Pousada(pousado.comum.CABO if via == "cabo" else pousado.comum.RADIO)
    for i in range(int(8 * hz)):
        t = i / hz
        ruido = (900 if treme[0] <= t < treme[1] or (mexe and 1.0 < t < 1.3) else 8) * (1 if i % 2 else -1)
        if not buraco <= t < buraco + 0.2:
            olho.recebeu(1, _olhos_entrada(via, z=8192 + ruido, efeito=0x02 if t >= arma else 0), 100.0 + t)
    return olho


@pytest.mark.parametrize("via", ["cabo", "radio"])
def test_olhos_o_pousado_julga_o_que_mede(via):
    sim, nao, vazio, cabo = pousado.APROVADO, pousado.REPROVADO, pousado.NAO_MEDIDO, via == "cabo"
    for mede, veredito, como in (
            ("vibracao", sim, {"treme": (3, 5)}), ("vibracao", nao, {}), ("vibracao", nao, {"treme": (3, 9)}),
            ("vibracao", vazio, {"treme": (3, 5), "mexe": True}), ("gatilho", sim, {"arma": 3}), ("gatilho", nao, {}),
            ("gatilho", vazio, {"arma": 0}), ("taxa", sim, {}), ("taxa", nao, {"hz": 200 if cabo else 30}),
            ("taxa", nao if cabo else sim, {"buraco": 4})):
        assert pousado.MEDIDAS[mede][0](_olhos_pousar(via, **como), 1)[0] == veredito, (mede, como)


def test_olhos_o_pousado_so_abre_para_ler():
    def abre(_, *, escrita):
        raise OSError(str(escrita))

    olho = pousado.OlhoPousado()
    olho.abrir([SimpleNamespace(caminho_hidraw="", hidraw="", transporte=pousado.comum.CABO, mac="aa:bb:cc:00:00:01", e_vpad=False)], abre)
    olho.parar()
    assert olho.erros == {1: "False"}
    for em in (None, 1, 2):
        with pytest.raises(RuntimeError):
            olho.ler("entrada.taxa", em, 0.0)


class _OlhosServicoDaLuz:
    def __init__(self, jogo=False, mic="ok", mudo=""):
        self.pedidos, self.numeros, self.jogo, self.mic, self.mudo, self.agora = [], {}, jogo, mic, mudo, 50.0
        self.extensao = {}

    def pedir(self, metodo, **params):
        self.agora += 0.001
        if metodo == "daemon.state_full":
            acesas = self.numeros if self.jogo else {**self.numeros, **self.extensao}
            return {"controllers": [{"uniq": u, "luzes_do_numero": list(b)} for u, b in acesas.items()]}
        self.pedidos.append((metodo, params))
        assert metodo == "mic.led.set" or params["camada"] == "extensao"
        if metodo == "led.player_set":
            if params.get("soltar"):
                del self.extensao[params["uniq"]]
            else:
                self.extensao[params["uniq"]] = params["bits"]
        return {"status": self.mic if params.get("aceso") is False else "ok",
                "aplicado_em": [] if metodo == self.mudo else [params["uniq"]]}

    def dormir(self, segundos):
        self.agora += segundos

    def filmar(self, monkeypatch, vias):
        monkeypatch.setenv("BANCADA_POUSADO", "1")
        mesa = [SimpleNamespace(mac=f"02:fe:00:00:00:0{n}", transporte=via) for n, via in enumerate(vias, 1)]
        self.numeros = {f"02fe0000000{n}": [n == 1, False, True, False, False] for n in range(1, len(vias) + 1)}
        luz = pousado.LuzPousada(self.pedir, lambda: mesa, self.dormir, lambda: self.agora)
        cena = ler_cenario(CENARIOS / "calibracao-das-luzes-com-marca-de-sincronia.json")
        ensaio = Ensaio(cena, Pecas([luz], [pousado.OlhoDoFilme()]), lambda: self.agora, self.dormir)
        return cena, ensaio.rodar()[0]


@pytest.mark.parametrize("vias", [("cabo",), ("radio",), ("cabo", "radio", "radio", "cabo")])
def test_olhos_a_calibracao_pede_as_luzes_na_ordem_com_o_clarao_entre_as_partes(monkeypatch, vias):
    servico, lugares = _OlhosServicoDaLuz(), range(1, len(vias) + 1)
    cena, juizo = servico.filmar(monkeypatch, vias)
    assert juizo.passou, juizo.porque
    filme = juizo.visto[-1].valor
    assert [x[1:] for x in filme] == [
        [n, luz, [*p.valores[luz], p.valores.get("brilho", 1.0)] if luz == "barra" else p.valores[luz]]
        for p in cena.roteiro if isinstance(p, Passo) for luz in ("barra", "jogador", "microfone") if luz in p.valores
        for n in lugares]
    for lugar in lugares:
        meu, partes, claroes = [x for x in filme if x[1] == lugar], [], 0
        for (quando, _, luz, valor), (depois, _, _, seguinte) in itertools.pairwise(meu):
            assert depois > quando
            if valor == [255, 255, 255, 1.0] and depois - quando < 1:
                assert seguinte == [0, 0, 0, 1.0]
                claroes += 1
            elif claroes and valor != [0, 0, 0, 1.0]:
                partes.append((luz, claroes))
                claroes = 0
        assert partes == [("barra", 3), ("jogador", 1), ("microfone", 1)]
        assert min(b[0] - a[0] for a, b in itertools.pairwise(meu[2:])) > 0.3
    assert 330 < filme[-1][0] < 390
    assert not servico.extensao
    assert {(m, p["uniq"]) for m, p in servico.pedidos[-3 * len(vias):]
            if p.get("soltar") or p.get("aceso", 0) is None} == {
                (m, u) for m in ("led.set", "led.player_set", "mic.led.set") for u in servico.numeros}


@pytest.mark.parametrize("como, diz", [
    ({"jogo": True}, "jogo aberto"), ({"mic": "microfone_aberto"}, "mudo"), ({"mudo": "led.player_set"}, "não escreveu")])
def test_olhos_a_luz_que_o_servico_nao_obedece_para_no_comeco_e_volta(monkeypatch, como, diz):
    servico = _OlhosServicoDaLuz(**como)
    _, juizo = servico.filmar(monkeypatch, ("cabo", "radio"))
    assert juizo.estado == NAO_MEDIDO and diz in juizo.porque
    assert servico.agora < 60 and not servico.extensao
    assert [p["uniq"] for m, p in servico.pedidos if m == "led.set" and p.get("soltar")] == ["02fe00000002", "02fe00000001"]


SOM_NA_VM = Cenario("x", (), "kernel", (Aparelho(1), Aparelho(2, "radio")), (Passo("som.toca"),))


def _som_pcm(sinal: str, **v: Any) -> np.ndarray:
    return som.em_16_bits(som.sinal(sinal, **v))


@pytest.fixture
def som_mesa(monkeypatch: pytest.MonkeyPatch) -> som.Mesa:
    nova = som.Mesa()
    monkeypatch.setattr(som, "MESA", nova)
    monkeypatch.setattr(som.time, "sleep", lambda _s: None)
    return nova


def _som_fita(x: np.ndarray, canais: int) -> som.Fita:
    fita, cheio = som.Fita(canais), np.zeros((len(x), canais), "<i2")
    cheio[:, :x.shape[1]] = x
    fita.anotar(cheio.tobytes(), 100.0 + len(x) / som.TAXA)
    return fita


def _som_placa(x: np.ndarray) -> Any:
    return SimpleNamespace(tocou=_som_fita(x, 4).trecho, porta=0)


def _som_toque(em: int, sinal: str, tocando: bool = False, **v: Any) -> tuple[Any, ...]:
    return (em, {"sinal": sinal, **v}, som.sinal(sinal, **v),
            SimpleNamespace(comeco=100.0, acabou=float("inf") if tocando else 0.0,
                      tocando=lambda: tocando))


def _som_le(canal: str, em: int | None = 1) -> list[Any]:
    (ouve := som.Ouve()).comecar(SOM_NA_VM)
    return [x.valor for x in ouve.ler(canal, em, 0.0)]


@pytest.mark.parametrize("nome", ["tom", "varredura", "musica", "voz", "estereo", "surround", "quatro"])
def test_som_inteiro_mede_limpo_e_cada_estrago_aparece(nome: str) -> None:
    x = _som_pcm(nome)
    b = som.medir(x, referencia=x)
    assert b["fundo"] == b["estalo"] == b["corte_ms"] == som.estalos(x[1000:]) == 0
    y = x // 2
    y[[20000, 40000, 60000]] += 3500
    assert som.estalos(y) == 3
    assert som.fundo_de_escala(np.clip(x.astype(int) * 30, -32767, 32767).astype("<i2")) > 1000


def test_som_curto_nao_diz_que_nao_houve_estalo(monkeypatch: pytest.MonkeyPatch) -> None:
    longo = np.tile(som.tom(s=1.0)[:, None], 2)
    longo[24000] = 1.0
    curto = longo[22080:25920].copy()
    curto[1000:1200] = 0
    mudo = np.zeros_like(longo)
    um_lado = np.c_[som.tom(s=1.0), mudo[:, 1]]
    um_lado[24000:24010, 1] = 0.01
    assert [som.medir(x).get("estalo") for x in (longo, curto, mudo, mudo[:100], um_lado)] == [1, None, 0, None, None]
    assert som.estalos(np.c_[longo[:, 0], um_lado[:, 1]]) == 1
    monkeypatch.setattr(som, "MESA", SimpleNamespace(toques=[_som_toque(1, "tom")], saida=lambda *_: (0.0, curto, mudo)))
    with pytest.raises(ValueError, match="som de menos de 85 ms"):
        _som_le("som.estalo")


def test_som_que_corta_e_frequencia_que_falta_aparecem() -> None:
    tom = _som_pcm("tom")
    x = tom.copy()
    x[30000:30480] = 0
    assert 8 <= som.cortes_ms(x, referencia=tom) <= 10
    assert [som.cortes_ms(tom[n:], referencia=tom) // 30 for n in (480, 1776, 24000)] == [0, 1, 16]
    todo = som.varredura()
    f = np.fft.rfft(todo)
    f[np.fft.rfftfreq(len(todo), 1 / som.TAXA) > 5000] = 0
    assert min(som.bandas_que_faltam(todo, np.fft.irfft(f, len(todo)))) > 5000


def test_som_se_segue_com_o_relogio_do_radio_diferente() -> None:
    voz = som.voz()
    chegou = np.r_[np.zeros(4800), som.reamostrar(voz, 48000, 48010) * 0.5]
    atraso, ganho, parecido = som.seguir(voz, chegou)
    assert atraso == pytest.approx(4800, abs=48)
    assert ganho == pytest.approx(0.5, abs=0.05)
    assert parecido > 0.9


def _som_escritos(x: np.ndarray, h: bytes) -> list[tuple[float, bytes]]:
    pcm, combinado = som.em_16_bits(x), _som_bt.RelatorioCombinado()
    with _som_bt.CodificadorOpus() as codec:
        return [(100.0 + i / 45000, combinado.relatorio_do_quadro(
            quadro_de_som=codec.codificar(pcm[i:i+480].tobytes()), haptico=h))
            for i in range(0, len(pcm) - 479, 480)]


def test_som_do_radio_sai_dos_relatorios_do_produto(som_mesa: Any, monkeypatch: Any) -> None:
    escritos = _som_escritos(som.sinal("estereo"), bytes((64, 0)) * 32)
    lido = som.SomDoRadio(escritos)
    assert (lido.crc_errado, lido.perdidos, lido.quadros) == (0, 0, 200)
    assert som.tons_por_canal(lido.som, som.TONS["estereo"], som.TAXA) == [440.0, 880.0]
    assert lido.haptica[:, 0].min() > 0.4
    assert not lido.haptica[:, 1].any()
    assert som.SomDoRadio(escritos[:50] + escritos[52:]).perdidos == 2
    assert som.SomDoRadio([(t, c[:-1] + bytes((c[-1] ^ 1,))) for t, c in escritos[:4]]).crc_errado == 4
    som_mesa.toques = [_som_toque(2, "varredura", s=2.0)]
    no_ar = som.reamostrar(som.sinal("varredura", s=2.0), 48000, 45000)
    monkeypatch.setattr(som_mesa, "placa", lambda _lugar: None)
    monkeypatch.setattr(som_mesa, "escritos", lambda *_a: _som_escritos(no_ar, bytes(64)))
    assert _som_le("som.semelhanca", 2)[0] > 0.97
    assert _som_le("som.falta_hz", 2) == [0]
    assert _som_le("som.nivel", 2)[0] == pytest.approx(-6, abs=0.5)
    voz = som.relatorio_do_microfone(b"\x7f" * 60, 17)
    assert (len(voz), voz[1]) == (78, 0x12)
    assert frame_opus_do_report(voz) == (b"\x7f" * 60).ljust(71, b"\0")


@pytest.mark.parametrize(("nome", "dono"), [
    ("alsa_output.usb-Sony_DualSense_Wireless_Controller-00.x", "controle"), ("hefesto_som_APARELHO", "controle"),
    ("alsa_output.pci-0000_00_1f.3.analog-stereo", "computador"), ("auto_null", "nenhum"),
    ("alsa_output.usb-Bancada_Outra_Saida_do_Computador-00.x", "outra")])
def test_som_diz_de_quem_e_a_saida_e_a_fonte_padrao(nome: str, dono: str, monkeypatch: Any) -> None:
    monkeypatch.setattr(som, "pactl", lambda *_a: nome + "\n")
    assert _som_le("som.saida_padrao", None) == _som_le("som.fonte_padrao", None) == [dono]


def test_som_so_se_le_quando_acaba_e_o_silencio_e_leitura(som_mesa: som.Mesa) -> None:
    assert isinstance(som.ESTIMULOS[0](), Estimulo) and isinstance(som.OBSERVADORES[0](), Observador)
    for sinal, nivel in (("tom", -6.0), ("silencio", -120.0)):
        som_mesa.placas[1] = _som_placa(_som_pcm(sinal))
        for tocando, lido in ((True, []), (False, [nivel])):
            som_mesa.toques = [_som_toque(1, sinal, tocando=tocando)]
            assert _som_le("som.nivel") == lido


def test_som_trocado_de_canal_e_som_do_vizinho_aparecem(som_mesa: som.Mesa) -> None:
    som_mesa.toques = [_som_toque(1, "quatro")]
    for ordem, tons in (([0, 1], [440.0, 880.0]), ([1, 0], [880.0, 440.0])):
        som_mesa.placas[1] = _som_placa(_som_pcm("quatro")[:, [*ordem, 2, 3]])
        assert _som_le("som.canais") == [[*tons, 160.0, 240.0]]
    assert _som_le("haptica.nivel")[0] > -7
    som_mesa.toques = [_som_toque(1, "tom", hz=500.0), _som_toque(2, "tom", hz=700.0)]
    meu, vizinho = _som_pcm("tom", hz=500.0), _som_pcm("tom", hz=700.0)
    som_mesa.placas = {1: _som_placa(meu), 2: _som_placa(vizinho)}
    assert _som_le("som.vazamento_db")[0] < -90
    som_mesa.placas[1] = _som_placa(meu + vizinho // 100)
    assert -48 < _som_le("som.vazamento_db")[0] < -44


def test_som_da_voz_diz_a_fonte_e_o_que_vazou(som_mesa: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(som_mesa, "donos", lambda _tipo: {"pc": 0, "um": 1})
    monkeypatch.setattr(som_mesa, "no", lambda *_a: "um")
    monkeypatch.setattr(som.time, "monotonic", lambda: 200.0)
    mudo = np.zeros_like(voz := som.sinal("voz"))

    def _fala(x: np.ndarray, pc: np.ndarray, um: np.ndarray) -> None:
        som_mesa.fala = (1, x, 100.0, [SimpleNamespace(fonte=n, fita=_som_fita(som.em_16_bits(y), 2))
                                       for n, y in (("pc", pc), ("um", um))], "canal")

    _fala(voz, mudo, np.r_[mudo[:4800], voz])
    assert _som_le("microfone.fonte") == [[1]]
    assert _som_le("microfone.atraso_ms")[0] == pytest.approx(100, abs=5)
    assert _som_le("microfone.no_pc") == [-120.0]
    _fala(voz, mudo, voz * np.random.default_rng(1).choice([-1, 1], voz.shape) / 4)
    assert _som_le("microfone.nivel")[0] == pytest.approx(-12, abs=1)
    _fala(voz, voz / 10, voz)
    assert _som_le("microfone.fonte") == [[0, 1]]
    assert _som_le("microfone.no_pc")[0] == pytest.approx(-20, abs=0.5)
    _fala(mudo, mudo, mudo)
    assert _som_le("microfone.sobra_ms") == [0]
    _fala(mudo, mudo, np.r_[som.sinal("tom", s=0.3), mudo])
    assert _som_le("microfone.sobra_ms")[0] == pytest.approx(300, abs=5)


def test_som_do_computador_so_perde_a_porta_para_o_controle_de_cabo(som_mesa: som.Mesa, monkeypatch: Any) -> None:
    ligadas: list[int] = []
    monkeypatch.setattr(som, "exigir_a_vm", lambda: None)
    monkeypatch.setattr(som.subprocess, "run", lambda *_a, **_k: None)
    monkeypatch.setattr(som, "PlacaUsb", lambda **_k: SimpleNamespace(ligar=ligadas.append))
    monkeypatch.setattr(som, "VozDoRadio", lambda _m: SimpleNamespace())
    monkeypatch.setattr(som.Toca, "_esperar_os_nos", lambda *_a: None)
    for via, esperadas in (("radio", [7, 6]), ("cabo", [])):
        ligadas.clear()
        mesa = {n: SimpleNamespace(porta=p, aparelho=Aparelho(n, via), _mandar=None) for n, p in ((3, 6), (4, 7))}
        monkeypatch.setattr(som_mesa, "controles", lambda m=mesa: m)
        monkeypatch.setattr(som_mesa, "placa", lambda n, v=via: v == "cabo")
        som.Toca().montar(SOM_NA_VM)
        assert ligadas == esperadas


@pytest.mark.parametrize("ep", [0, 1, 4])
def test_som_o_pedido_cancelado_nunca_recebe_o_dado_depois_do_cancelamento(ep: int, monkeypatch: Any) -> None:
    devolver: list[Any] = []
    servidor = som.ServidorUsb(b"", ("a", "b"), (1, 2), lambda _n, volta: devolver.append(volta), lambda *_a: None)
    respondendo, original = threading.Event(), servidor._responder

    def devagar(*a: Any) -> None:
        respondendo.set()
        threading.Event().wait(0.1)
        original(*a)

    monkeypatch.setattr(servidor, "_responder", devagar)
    if ep == 0:
        servidor._feature(5, 9, 4)
        alvo = lambda: devolver[0]((b"abcd", 0.0))  # noqa: E731
    elif ep == 4:
        servidor._entrada(5)
        alvo = lambda: servidor._entrada(quadro=b"abcd")  # noqa: E731
    else:
        servidor._pedidos[5] = (1, b"abcd", [(0, 4, 0, 0)])
        servidor._fila.append((0.0, 5, 1))
        servidor.viva, alvo = True, servidor._entregar
    fio = threading.Thread(target=alvo, daemon=True)
    fio.start()
    assert respondendo.wait(2.0)
    servidor._deles.sendall(struct.pack(">6I24x", 2, 6, 0, 0, 0, 5))
    servidor._um_pedido()
    servidor.viva = False
    fio.join(2.0)
    comandos, cru = [], servidor._deles.recv(4096)
    while cru:
        comando, seq = struct.unpack(">2I", cru[:8])
        comandos.append((comando, seq))
        cru = cru[48 + (len(cru) - 96 if comando == 3 else 0):]
    servidor.desligar()
    assert comandos == [(3, 5), (4, 6)]


def test_som_fora_da_maquina_virtual_nada_se_liga(monkeypatch: Any) -> None:
    monkeypatch.setattr(som, "na_vm", lambda: False)
    for nome in ("run", "Popen"):
        monkeypatch.setattr(subprocess, nome, lambda *_a, **_k: pytest.fail("rodou um programa"))
    for ligar in (lambda: som.PlacaUsb().ligar(1), lambda: som.Toca().montar(SOM_NA_VM),
                  lambda: som.FioDaPlaca().ligar(None, "", 1, lambda _n: None, lambda *_a: None),
                  lambda: som.Toca().fazer(Passo("som.reinicia")), lambda: som.ServidorUsb(
                      b"", som.NOMES_DO_CONTROLE, som.ID_DO_CONTROLE, print, print).ligar(1)):
        with pytest.raises(SystemExit) as saida:
            ligar()
        assert saida.value.code == 97


def test_som_pousado_nao_abre_o_microfone_sem_pedir(monkeypatch: Any) -> None:
    pedidos, abertas = set[str](), list[str]()
    nomes = {"sinks": ["alsa_output.usb-DualSense.x", "alsa_output.pci.y"],
             "sources": ["alsa_output.usb-DualSense.x.monitor", "alsa_input.usb-DualSense.z"]}

    def _pactl(*argv: str) -> str:
        pedidos.add(argv[0])
        return "".join(f"1\t{n}\tPipeWire\n" for n in (nomes[argv[1]] if argv[0] == "list" else ()))

    def _captura(fonte: str, canais: int) -> Any:
        abertas.append(fonte)
        return SimpleNamespace(fonte=fonte, fita=_som_fita(np.zeros((480, canais)), canais), parar=lambda: None)

    monkeypatch.setattr(som, "pactl", _pactl)
    monkeypatch.setattr(som, "Captura", _captura)
    assert len(som.pousado(0.0, False)["nos"]) == 1
    assert abertas == ["alsa_output.usb-DualSense.x.monitor"]
    assert pedidos == {"list", "get-default-sink", "get-default-source"}


def test_som_nos_cenarios_so_usa_o_que_a_peca_tem() -> None:
    meus = [c for c in CENARIOS.glob("*.json") if c.stem.split("-")[0] in ("som", "voz", "microfone")]
    assert len(meus) >= 19
    for caminho in meus:
        cenario = ler_cenario(caminho)
        assert (cenario.id, cenario.nivel) == (caminho.stem, "kernel")
        for item in cenario.roteiro:
            assert (item.faz in {*som.Toca.gestos, "controle.sai", "controle.volta", "servico.modo", "tempo.passa"}
                    if isinstance(item, Passo) else item.canal in som.Ouve.canais | {"ipc.modo"})


def test_som_o_que_se_escreve_no_controle_de_cabo_chega_com_o_tipo_e_os_bytes() -> None:
    aqui, la = Pipe()
    servidor = object.__new__(som.ServidorUsb)
    servidor._ouvir = lambda *recado: la.send(("saida", *recado))
    servidor._responder = lambda *_a: None
    pedido = struct.pack(">10I8x", 1, 7, 0, 0, 3, 0, 3, 0, 0, 0)
    fila = [pedido, b"\x02ab"]
    servidor._ler = lambda _n: fila.pop(0)
    servidor._um_pedido()
    for valor, dados in ((0x0202, b"\x02cd"), (0x0308, b"\x08ef")):
        servidor._controle(struct.pack("<BBHHH", 0x21, 9, valor, 3, len(dados)), dados)
    la.close()
    ouvidos = list[tuple[str, bytes]]()
    placa = som.PlacaUsb(ouvir=lambda tipo, dados: ouvidos.append((tipo, dados)))
    placa._linha = aqui
    placa._escutar()
    assert ouvidos == [("saida", b"\x02ab"), ("saida", b"\x02cd"), ("feature", b"\x08ef")]


def test_som_a_mesa_sem_o_som_do_computador_guarda_o_do_controle(monkeypatch):
    fora: list[int] = []
    placas = {n: SimpleNamespace(desligar=lambda n=n: fora.append(n)) for n in (0, 1, 9)}
    monkeypatch.setattr(som, "MESA", SimpleNamespace(placas=placas, controles=lambda: {1: None}))
    monkeypatch.setattr(som, "exigir_a_vm", lambda: None)
    som.Toca().fazer(Passo("mesa.sem_som_do_computador"))
    assert (fora, list(placas)) == ([0, 9], [1])


@pytest.mark.parametrize(("saida", "lugar"), [("outra", 9), ("computador", 0)])
def test_som_a_saida_do_computador_some_e_volta_e_so_ela(saida: str, lugar: int, som_mesa: Any, monkeypatch: Any) -> None:
    de_pe, ajustes = {0: 7, 1: 5, 9: 6}, []

    def placa(porta: int = -1, **_k: Any) -> Any:
        nova = SimpleNamespace(porta=porta, desligar=lambda: de_pe.pop(next(n for n, p in de_pe.items() if p == nova.porta)))
        nova.ligar = lambda porta: (setattr(nova, "porta", porta), de_pe.update({lugar: porta}))
        return nova

    som_mesa.placas = {n: placa(porta) for n, porta in de_pe.items()}
    antes, toca = dict(som_mesa.placas), som.Toca()
    monkeypatch.setattr(som, "exigir_a_vm", lambda: None)
    monkeypatch.setattr(som, "PlacaUsb", placa)
    monkeypatch.setattr(som, "pactl", lambda *a: ajustes.append(a))
    monkeypatch.setattr(som_mesa, "no", lambda tipo, n, _qual="": f"{tipo}-{n}" if n in de_pe else "")
    with pytest.raises(ValueError, match="a saída é uma de"):
        toca.fazer(Passo("som.saida_some", valores={"saida": "tv"}))
    with pytest.raises(RuntimeError, match="já está de pé"):
        toca.fazer(Passo("som.saida_volta", valores={"saida": saida}))
    toca.fazer(Passo("som.saida_some", valores={"saida": saida}))
    assert (sorted(de_pe), sorted(som_mesa.placas)) == (sorted({0, 1, 9} - {lugar}),) * 2
    with pytest.raises(RuntimeError, match="já sumiu"):
        toca.fazer(Passo("som.saida_some", valores={"saida": saida}))
    toca.fazer(Passo("som.saida_volta", valores={"saida": saida}))
    assert de_pe == {0: 7, 1: 5, 9: 6}
    assert {n for n, x in som_mesa.placas.items() if x is not antes[n]} == {lugar}
    assert ajustes == [("set-sink-volume", f"sinks-{lugar}", "100%"), ("set-source-volume", f"sources-{lugar}", "100%")]
    toca.desmontar()
    assert sorted(de_pe) == sorted({0, 1, 9} - {lugar})


AR_CORPO = ct.ler_corpo("dualsense", "radio")
AR_MAC = "02:fe:00:00:00:0a"


def _ar_escrita(luz=1):
    saida = bytearray(78)
    saida[0:5], saida[6], saida[46] = b"\x31\x00\x10\x03\x10", 200, luz
    return ct.assinar(saida, 0xA2)


def _ar_lado(ly=128, crc="certo", luz=1, dobra=b"", descritor=AR_CORPO.descritor):
    estados = [ct.Estado(), ct.Estado(botoes={"cross"}, eixos={**ct.Estado().eixos, "ly": ly})]
    return comparar.Lado(
        "", "dualsense", "radio", descritor, {n: dobra + r.vestida(AR_MAC) for n, r in AR_CORPO.respostas.items()},
        [[(i * 4000, ct.montar_miolo("dualsense", estados[i > 5], i, i)) for i in range(12)]],
        [{"em": 1, "aos_s": 0.1, "tipo": "saida", "hex": _ar_escrita(luz).hex(), "crc": crc}])


def test_ar_comparar_reprova_o_resto():
    a, igual = _ar_lado(), _ar_lado()
    igual.respostas[9] = AR_CORPO.respostas[9].vestida("02:fe:00:00:00:0b")
    igual.trechos[0] = [(q + 9, m[:6] + b"\x07" + m[7:]) for q, m in igual.trechos[0]]
    da_unidade = {5: range(1, 36), 32: (*range(1, 20), *range(22, 32), 44, 45, *range(48, 60))}
    for n, onde in da_unidade.items():
        igual.respostas[n] = bytes(b ^ (i in onde) for i, b in enumerate(igual.respostas[n]))
        for i in {*range(len(igual.respostas[n]) - 4)} - {*onde, *(range(32, 44) if n == 32 else ())}:
            torta = bytes(b ^ (j == i) for j, b in enumerate(a.respostas[n]))
            assert comparar.do_corpo(a, comparar.Lado("", "", "radio", a.descritor, {**a.respostas, n: torta}))
    certo = comparar.comparar(a, igual)
    assert certo["veredito"] == "passou" and certo["normalizado"] == comparar.NORMAS
    for muda, parte in (({"dobra": b"\x05"}, "corpo"), ({"descritor": b"\x06"}, "corpo"), ({"ly": 0}, "entrada"),
                        ({"crc": "errado"}, "escritos"), ({"luz": 2}, "escritos")):
        visto = comparar.comparar(a, _ar_lado(**muda))
        assert visto["veredito"] == "reprovou" and [*visto["diferencas"]] == [parte]


@pytest.fixture
def ar_conferencia(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado"))
    monkeypatch.setattr(comparar, "CENARIOS", tmp_path)
    monkeypatch.setattr(comparar, "o_commit", lambda: "0123456789")
    cru = {"id": "um", "prova": ["roteiro-1"], "nivel": "kernel", "roteiro": [{"canal": "x", "igual": 1}],
           "mesa": [{"lugar": 1, "transporte": "radio"}, {"lugar": 2, "transporte": "radio"}]}
    (tmp_path / "um.json").write_text(json.dumps(cru))

    def fita(nome, origem="captura real: 2026-12-28", versao=0x0630, sem_a_20=False, produto="", **muda):
        lado = _ar_lado(**muda)
        respostas = {f"{n:02x}": d for n, d in lado.respostas.items() if not (sem_a_20 and n == 0x20)}
        if "20" in respostas:
            respostas["20"] = respostas["20"][:44] + versao.to_bytes(2, "little") + respostas["20"][46:]
        (tmp_path / nome).write_text(json.dumps({
            "modelo": lado.modelo, "transporte": lado.transporte, "origem": origem, "produto": produto,
            "descritor": lado.descritor.hex(),
            "respostas": {n: d.hex() for n, d in respostas.items()},
            "trechos": {nome: [[q, m.hex()] for q, m in lado.trechos[0]]}}))
        return str(tmp_path / nome)

    def conferir(*fitas, origem="controle virtual pelo fio uhid", produto=""):
        rc = comparar.main([*fitas, fita("modelo", origem, produto=produto or soma_do_modelo()), "--partes", "corpo,entrada",
                            "--cenario", "um", "--kernel", "7.2.15-x"])
        return rc, ler_recibos(recibos_das_voltas()).get(("um", "aparelho"))

    return SimpleNamespace(fita=fita, conferir=conferir)


def test_ar_a_conferencia_contra_o_aparelho_e_recibo_que_o_contrato_promove(ar_conferencia):
    fita, conferir = ar_conferencia.fita, ar_conferencia.conferir
    rc, recibo = conferir(*(fita(f"a{n}") for n in range(3)))
    somas = {"um": recibo["soma"]}
    assert rc == 0 and {**recibo, "data": ""} == {
        "cenario": "um", "soma": recibo["soma"], "lado": "aparelho", "produto": soma_do_modelo(), "estado": "passou",
        "voltas": "3", "data": "", "onde": "gravador: corpo, entrada", "commit": "0123456789", "kernel": "7.2.15-x",
        "firmware": "0x0630"}
    assert a_promover({("um", "aparelho"): recibo}, {}, somas, SimpleNamespace(e_o_de_hoje=lambda r: r["produto"] == soma_do_modelo()))
    assert conferir(fita("a0"))[1]["voltas"] == "1"
    rc, recibo = conferir(fita("a0"), fita("a1", ly=0), fita("a2"))
    assert rc == 1 and (recibo["estado"], recibo["firmware"]) == ("reprovou", "0x0630")
    rc, recibo = conferir(fita("a0", sem_a_20=True))
    assert rc == 76 and (recibo["estado"], recibo["firmware"]) == ("não medido", "")
    assert conferir(fita("a0"), fita("a1", sem_a_20=True))[0] == 76
    rc, recibo = conferir(fita("a0", ly=0), fita("a1", sem_a_20=True))
    assert rc == 1 and (recibo["estado"], recibo["firmware"]) == ("reprovou", "0x0630")


@pytest.mark.parametrize("ruim", ["virtual", "repetida", "firmwares", "sem commit"])
def test_ar_a_conferencia_que_nao_vale_nao_vira_recibo(ar_conferencia, monkeypatch, ruim):
    fita = ar_conferencia.fita
    if ruim == "sem commit":
        monkeypatch.setattr(comparar, "o_commit", lambda: "")
    fitas = {"virtual": [fita("v", "controle virtual: 2026-12-28")], "repetida": [fita("a"), fita("a")],
             "firmwares": [fita("a"), fita("b", versao=0x0640)], "sem commit": [fita("a")]}[ruim]
    assert ar_conferencia.conferir(*fitas) == (0 if ruim == "sem commit" else comparar.INVALIDO, None)


@pytest.mark.parametrize("do_modelo", [{"origem": "captura real: 2026-12-28"}, {"produto": "velha"}])
def test_ar_a_fita_do_modelo_e_do_controle_virtual_de_agora(ar_conferencia, do_modelo):
    assert ar_conferencia.conferir(ar_conferencia.fita("a"), **do_modelo) == (comparar.INVALIDO, None)


def test_ar_a_fita_do_operar_diz_com_que_modelo_foi_gravada(monkeypatch):
    monkeypatch.setattr(gr, "AparelhoDeVerdade", lambda no: SimpleNamespace(
        modelo="dualsense", transporte="radio", descritor=b"", respostas=dict, miolos=lambda: iter(()), fd=os.open(os.devnull, 0)))
    fita = operar.Leitor(1, "/dev/hidraw9", "controle virtual pelo fio uhid").parar()
    assert comparar.da_fita(fita).produto == soma_do_modelo()


def test_controle_solta_o_aparelho_antes_da_porta(tmp_path):
    vhci, ordem = tmp_path / "vhci_hcd.0", []
    vhci.mkdir()

    def soltar(aparelhos):
        ordem.append((aparelhos, (vhci / "detach").exists()))

    fio = ct.FioGadget()
    fio._ops = SimpleNamespace(
        raizes=SimpleNamespace(plataforma=str(tmp_path)), porta_livre=lambda porta: porta,
        _aparelhos_da_porta=lambda porta: [f"3-{porta + 1}"], _soltar_do_host=soltar)
    fio._soltar_a_porta(4)
    assert ordem == [(["3-5"], False)]
    assert (vhci / "detach").read_text() == "4"


def _relatorio(fio: str, flags0: int, motor: int, flag2: int = 0) -> Any:
    comum = bytearray(rep.COMMON_LEN)
    comum[0], comum[2], comum[3], comum[38] = flags0, motor, motor, flag2
    return olhos.abrir_saida(OLHOS_VIAS[fio](bytes(comum)))


@pytest.mark.parametrize("fio", OLHOS_VIAS)
def test_corpo_o_motor_so_obedece_aos_bytes_na_chave_de_modo_medida_no_aparelho(fio: str) -> None:
    from bancada import corpo

    medido_em_2812 = [
        (0x00, 200, 0, False), (0x03, 200, 0, True), (0x00, 200, 0, False), (0x03, 200, 0, True),
        (0x00, 200, 0x04, False), (0x03, 0, 0, False), (0x01, 200, 0, False), (0x03, 0, 0, False),
        (0x02, 200, 0, False), (0x03, 0, 0, False), (0x00, 200, 0x04, False), (0x03, 0, 0, False),
        (0x02, 200, 0x04, True), (0x03, 0, 0, False), (0x01, 200, 0x04, False), (0x03, 0, 0, False),
        (0xFE, 200, 0, False), (0xFE, 0, 0, False), (0xFE, 200, 0x04, True), (0xFC, 200, 0, False),
    ]
    c = corpo.Corpo()
    for passo, (flags0, motor, flag2, vibrou) in enumerate(medido_em_2812):
        sentido = c.escrito(float(passo), _relatorio(fio, flags0, motor, flag2))
        assert sentido is not None and sentido.vibra is vibrou, (fio, passo)
        assert c.vibrou_entre(passo + 0.1, passo + 0.9) is vibrou
    assert c.escrito(99.0, olhos.Saida("radio")) is None


def test_corpo_com_o_som_nos_motores_o_pedido_sem_os_bits_so_vibra_se_o_som_chegar() -> None:
    from bancada import corpo

    sem_a_cura = corpo.sentir([(0.0, _relatorio("cabo", 0xFC, 90))])
    assert sem_a_cura.vibrou_entre(0.0, 6.0) is False
    com_a_cura = corpo.sentir([(0.0, _relatorio("cabo", 0xFC, 90))])
    com_a_cura.som_dos_motores(0.1, 0.35, 0.35)
    assert com_a_cura.vibrou_entre(0.0, 6.0) and com_a_cura.historia[-1].modo == corpo.PELO_SOM
    assert com_a_cura.escrito(0.2, _relatorio("cabo", 0xFE, 0, 0x04)).vibra is False


def test_corpo_o_som_acima_do_fundo_de_escala_corta() -> None:
    from bancada import corpo

    c = corpo.Corpo()
    assert c.som_dos_motores(0.0, 0.9, 0.9).cortou is False
    forte = c.som_dos_motores(0.1, 1.89, 1.89)
    assert forte.cortou and forte.motor_direito == forte.motor_esquerdo == 1.0


def _sente(monkeypatch: Any, fila: list[Any], placas: dict[int, Any]) -> Any:
    from bancada import sente

    monkeypatch.setattr(som, "MESA", SimpleNamespace(controles=lambda: {1: None, 2: None}, placa=placas.get))
    olho = sente.OlhoDoCorpo(lambda desde: [e for e in fila if e.instante >= desde])
    olho.comecar(OLHOS_CENA)
    olho._desde = olho._comeco = 0.0
    return olho


def _sente_lidas(olho: Any, canal: str, em: int = 1, desde: float = 0.0) -> list[Any]:
    return [(round(x.instante, 2), x.valor) for x in olho.ler(f"sente.{canal}", em, desde)]


@pytest.mark.parametrize("via", OLHOS_VIAS)
def test_sente_o_motor_pelos_bytes_e_a_escrita_recusada_nao_move_o_corpo(via: str, monkeypatch: Any) -> None:
    bom, um_bit = (bytearray(jogo.do_common(vibra=(255, 51))) for _ in range(2))
    um_bit[0], um_bit[rep.COMMON_VALID_FLAG2] = rep.VALID_FLAG0_HAPTICS_SELECT, 0
    vibra, sem_licenca = (OLHOS_VIAS[via](bytes(c)) for c in (bom, um_bit))
    ruim = vibra[:9] if via == "cabo" else vibra[:-1] + bytes((vibra[-1] ^ 1,))
    olho = _sente(monkeypatch, [_olhos_e(1, 1.0, "saida", ruim), _olhos_e(1, 2.0, "saida", sem_licenca),
                                _olhos_e(1, 3.0, "saida", vibra), _olhos_e(1, 4.0, "saiu")], {})
    assert _sente_lidas(olho, "vibra") == [(2.0, False), (3.0, True), (4.0, False)]
    assert _sente_lidas(olho, "motor.esquerdo") == [(2.0, 0.0), (3.0, 1.0), (4.0, 0.0)]
    assert _sente_lidas(olho, "motor.direito", desde=3.5) == [(3.5, 0.2), (4.0, 0.0)]
    assert _sente_lidas(olho, "vibra", em=2) == []


@pytest.mark.parametrize("via", ["cabo", "radio"])
def test_sente_o_som_dos_motores_o_corte_e_o_silencio_de_quem_parou(via: str, monkeypatch: Any) -> None:
    calado, meio, cheio = [(0, 0)] * 32, [(64, 0), (0, 32)] * 16, [(0, 127)] * 4 + [(0, 0)] * 28
    fila, fita = [], som.Fita(som.CANAIS_DA_PLACA)
    for instante, lados in ((1.0, calado), (1.05, meio), (1.1, cheio), (5.0, meio)):
        if via == "cabo":
            fita.anotar(np.array([(9999, 9999, *lado) for lado in np.array(lados) * 32767 // 127], "<i2").tobytes(), instante)
        else:
            cru = b"".join(struct.pack("bb", *lado) for lado in lados)
            corpo = bytes([0x36, 0x10, olhos.BLOCO_PRESENTE | olhos.BLOCO_HAPTICA, 64]) + cru
            fila.append(_olhos_e(1, instante, "saida", _olhos_crc(0xA2, corpo.ljust(394, b"\0"))))
    olho = _sente(monkeypatch, fila, {1: SimpleNamespace(viva=True, pedacos=fita.pedacos)} if via == "cabo" else {})
    assert _sente_lidas(olho, "vibra") == [(1.0, False), (1.05, True), (1.2, False), (5.0, True), (5.1, False)]
    assert _sente_lidas(olho, "corta") == [(1.0, False), (1.1, True), (1.2, False)]
    assert _sente_lidas(olho, "motor.direito") == [
        (1.0, 0.0), (1.05, 0.252), (1.1, 1.0), (1.2, 0.0), (5.0, 0.252), (5.1, 0.0)]
    assert _sente_lidas(olho, "motor.esquerdo", desde=4.0) == [(4.0, 0.0), (5.0, 0.504), (5.1, 0.0)]


def test_sente_so_diz_o_estado_do_instante_pedido_depois_de_ele_chegar(monkeypatch: Any) -> None:
    vibra = OLHOS_VIAS["cabo"](jogo.do_common(vibra=(255, 51)))
    fila = [_olhos_e(1, 1.0, "saida", vibra), _olhos_e(2, 1.5, "saida", vibra)]
    olho = _sente(monkeypatch, fila, {2: SimpleNamespace(viva=False)})
    assert _sente_lidas(olho, "vibra") == [(1.0, True)]
    parou = time.monotonic()
    fila.append(_olhos_e(1, parou, "saiu"))
    assert [[x.valor for x in olho.ler("sente.vibra", em, parou + 1e-6)] for em in (1, 2)] == [[False], [True]]


def test_sente_entra_nos_cenarios() -> None:
    donos = [x for x in juntar().observadores if "sente.vibra" in x.canais]
    assert [type(x).__name__ for x in donos] == ["OlhoDoCorpo"]
