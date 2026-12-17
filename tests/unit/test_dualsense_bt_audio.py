from __future__ import annotations

import os
import socket
import threading
import time
from pathlib import Path

import pytest

from hefesto_dualsense4unix.core.ds_output_report import (
    BT_CRC_SEED,
    BT_INPUT_CRC_SEED,
    bt_crc32,
)
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as bt
from hefesto_dualsense4unix.integrations import microfone_filtrado
from tests.unit import pactl_json_de_mentira as pj


def _report_de_audio(quadro: bytes, *, seq: int = 0, crc_ok: bool = True) -> bytes:
    raw = bytearray(bt.INPUT_REPORT_BT_SIZE)
    raw[0] = bt.INPUT_REPORT_BT
    raw[1] = ((seq & 0x0F) << 4) | bt.INPUT_FLAG_AUDIO
    raw[bt.MIC_OPUS_OFFSET : bt.MIC_OPUS_OFFSET + len(quadro)] = quadro
    crc = bt_crc32(raw[:74], seed=BT_INPUT_CRC_SEED)
    if not crc_ok:
        crc ^= 0xFFFF
    raw[74:78] = (crc & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes(raw)


def _report_de_input(status: int = 0, *, seq: int = 0) -> bytes:
    raw = bytearray(bt.INPUT_REPORT_BT_SIZE)
    raw[0] = bt.INPUT_REPORT_BT
    raw[1] = ((seq & 0x0F) << 4) | bt.INPUT_FLAG_HID
    raw[bt.INPUT_OFFSET_AUDIO_STATUS] = status
    raw[74:78] = bt_crc32(raw[:74], seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(raw)


class _DecodadorFalso:

    def __init__(self, *, falha: bool = False) -> None:
        self.quadros: list[bytes] = []
        self.falha = falha
        self.fechado = False

    def decodificar(self, quadro: bytes) -> bytes | None:
        self.quadros.append(quadro)
        if self.falha:
            return None
        return b"\x00\x01" * bt.MIC_AMOSTRAS_POR_QUADRO

    def close(self) -> None:
        self.fechado = True


class _SourceFalsa:

    def __init__(self, *, aceita: bool = True) -> None:
        self.pcm: list[bytes] = []
        self.aceita = aceita
        self.descartes = 0
        self.iniciada = False
        self.parada = False

    def iniciar(self) -> bool:
        self.iniciada = True
        return True

    def parar(self) -> None:
        self.parada = True

    def escrever(self, pcm: bytes) -> bool:
        if not self.aceita:
            self.descartes += 1
            return False
        self.pcm.append(pcm)
        return True


def test_pedido_de_mic_tem_o_tamanho_do_report_descriptor() -> None:
    assert len(bt.montar_pedido_de_mic(True)) == 142
    assert bt.AUDIO_OUTPUT_REPORT_LEN == 142


def test_pedido_de_mic_carrega_o_bloco_tlv_de_audiocontrol() -> None:
    pkt = bt.montar_pedido_de_mic(True, seq=5)
    assert pkt[0] == bt.AUDIO_OUTPUT_REPORT_ID == 0x32
    assert pkt[1] == 5 << 4
    assert pkt[2] == bt.BLOCO_AUDIO_CONTROL | bt.BLOCO_PRESENTE == 0x91
    assert pkt[3] == 1
    assert pkt[4] == bt.AUDIO_CONTROL_MIC_ON == 0b011


def test_pedido_de_desligar_muda_so_o_bit_zero() -> None:
    liga = bt.montar_pedido_de_mic(True, seq=0)
    desliga = bt.montar_pedido_de_mic(False, seq=0)
    assert liga[4] ^ desliga[4] == 0b001
    assert liga[:4] == desliga[:4]
    assert liga[5:138] == desliga[5:138]


def test_pedido_de_mic_tem_crc_de_output_valido() -> None:
    pkt = bt.montar_pedido_de_mic(True, seq=3)
    esperado = bt_crc32(pkt[:138], seed=BT_CRC_SEED)
    assert int.from_bytes(pkt[138:142], "little") == esperado


def test_seq_do_pedido_e_mascarado_em_quatro_bits() -> None:
    assert bt.montar_pedido_de_mic(True, seq=16)[1] == 0
    assert bt.montar_pedido_de_mic(True, seq=15)[1] == 0xF0


def test_pedido_de_mic_nunca_usa_o_report_id_do_kernel() -> None:
    for ligar in (True, False):
        assert bt.montar_pedido_de_mic(ligar)[0] != bt.INPUT_REPORT_BT


def test_extrai_71_bytes_de_opus_do_report_de_audio() -> None:
    quadro = bytes(range(bt.MIC_OPUS_LEN))
    assert bt.frame_opus_do_report(_report_de_audio(quadro)) == quadro


def test_janela_do_opus_encaixa_exatamente_antes_do_crc() -> None:
    assert bt.MIC_OPUS_OFFSET + bt.MIC_OPUS_LEN == bt.INPUT_REPORT_BT_SIZE - 4


def test_report_sem_o_bit_de_audio_nao_e_quadro() -> None:
    assert bt.frame_opus_do_report(_report_de_input()) is None
    assert not bt.eh_report_de_audio(_report_de_input())


def test_report_com_crc_quebrado_e_descartado() -> None:
    ruim = _report_de_audio(bytes(bt.MIC_OPUS_LEN), crc_ok=False)
    assert bt.frame_opus_do_report(ruim) is None


def test_report_de_tamanho_errado_e_descartado() -> None:
    bom = _report_de_audio(bytes(bt.MIC_OPUS_LEN))
    assert bt.frame_opus_do_report(bom[:-1]) is None
    assert bt.frame_opus_do_report(bom + b"\x00") is None


def test_report_de_outro_id_e_descartado() -> None:
    outro = bytearray(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
    outro[0] = 0x01
    assert bt.frame_opus_do_report(bytes(outro)) is None


def test_status_de_audio_le_mudo_e_fone() -> None:
    assert bt.status_de_audio(_report_de_input(bt.STATUS_MIC_MUDO)) == bt.STATUS_MIC_MUDO
    lido = bt.status_de_audio(_report_de_input(bt.STATUS_FONE_PLUGADO))
    assert lido is not None and lido & bt.STATUS_FONE_PLUGADO


def test_status_de_audio_recusa_o_pacote_de_audio() -> None:
    assert bt.status_de_audio(_report_de_audio(bytes(bt.MIC_OPUS_LEN))) is None


def _sysfs_falso(tmp_path, nome: str, uevent: str):  # type: ignore[no-untyped-def]
    no = tmp_path / nome / "device"
    no.mkdir(parents=True)
    (no / "uevent").write_text(uevent, encoding="utf-8")


def test_descobre_so_dualsense_em_bluetooth(tmp_path) -> None:  # type: ignore[no-untyped-def]
    _sysfs_falso(
        tmp_path,
        "hidraw6",
        "DRIVER=playstation\nHID_ID=0005:0000054C:00000CE6\n"
        "HID_PHYS=aa:bb:cc:00:00:c4\nHID_UNIQ=aa:bb:cc:00:00:f0\n",
    )
    _sysfs_falso(
        tmp_path, "hidraw1", "HID_ID=0003:0000054C:00000CE6\nHID_UNIQ=aa:bb:cc:dd:ee:ff\n"
    )
    _sysfs_falso(tmp_path, "hidraw2", "HID_ID=0005:0000057E:00002009\nHID_UNIQ=1\n")

    achados = bt.nos_dualsense_bluetooth(str(tmp_path))
    assert [n.caminho for n in achados] == ["/dev/hidraw6"]
    assert achados[0].uniq == "aa:bb:cc:00:00:f0"


def test_vpad_do_hefesto_nunca_entra(tmp_path) -> None:  # type: ignore[no-untyped-def]
    _sysfs_falso(
        tmp_path,
        "hidraw3",
        "HID_ID=0005:0000054C:00000DF2\nHID_PHYS=hefesto-vpad\nHID_UNIQ=02:fe:00:00:00:01\n",
    )
    assert bt.nos_dualsense_bluetooth(str(tmp_path)) == []


def test_sysfs_ausente_devolve_lista_vazia() -> None:
    assert bt.nos_dualsense_bluetooth("/nao/existe/mesmo") == []


def test_nome_curto_e_a_marca_do_aparelho() -> None:
    no = bt.NoDualSenseBT(caminho="/dev/hidraw6", uniq="aa:bb:cc:00:00:f0", produto=0x0CE6)
    assert no.nome_curto == bt.marca_do_aparelho("aa:bb:cc:00:00:f0")
    assert no.nome_curto.startswith("APARELHO")
    assert "0000f0" not in no.nome_curto.lower()


def test_nome_curto_sem_uniq_cai_no_no() -> None:
    no = bt.NoDualSenseBT(caminho="/dev/hidraw9", uniq="", produto=0x0CE6)
    assert no.nome_curto == "hidraw9"


class _ParDeSockets:

    def __init__(self) -> None:
        self.nosso, self.controle = socket.socketpair(
            socket.AF_UNIX, socket.SOCK_SEQPACKET
        )
        self.escritos: list[bytes] = []
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._coletar, daemon=True)
        self._thread.start()

    def opener(self, _caminho: str) -> int:
        return os.dup(self.nosso.fileno())

    def emitir(self, report: bytes) -> None:
        self.controle.sendall(report)

    def _coletar(self) -> None:
        self.controle.settimeout(0.1)
        while not self._parar.is_set():
            try:
                dado = self.controle.recv(4096)
            except (TimeoutError, OSError):
                continue
            if not dado:
                return
            self.escritos.append(dado)

    def fechar(self) -> None:
        self._parar.set()
        self._thread.join(timeout=1.0)
        self.nosso.close()
        self.controle.close()


@pytest.fixture()
def par():  # type: ignore[no-untyped-def]
    p = _ParDeSockets()
    yield p
    p.fechar()


def _esperar(cond, prazo: float = 2.0) -> bool:  # type: ignore[no-untyped-def]
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_ponte_decodifica_e_publica_o_audio(par) -> None:  # type: ignore[no-untyped-def]
    dec, src = _DecodadorFalso(), _SourceFalsa()
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:00:00:f0", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=dec, source=src
    )
    assert ponte.iniciar()
    try:
        quadro = bytes(range(bt.MIC_OPUS_LEN))
        for i in range(3):
            par.emitir(_report_de_audio(quadro, seq=i))
        assert _esperar(lambda: len(src.pcm) >= 3), "o PCM não chegou na source"
        assert dec.quadros == [quadro] * 3
        assert len(src.pcm[0]) == bt.MIC_BYTES_POR_QUADRO
        assert ponte.estatistica().quadros_audio == 3
    finally:
        ponte.parar()


def test_ponte_liga_o_mic_no_start_e_desliga_no_stop(par) -> None:  # type: ignore[no-untyped-def]
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=_DecodadorFalso(), source=_SourceFalsa()
    )
    assert ponte.iniciar()
    assert _esperar(lambda: bool(par.escritos))
    primeiro = par.escritos[0]
    assert primeiro[0] == bt.AUDIO_OUTPUT_REPORT_ID
    assert primeiro[4] == bt.AUDIO_CONTROL_MIC_ON

    ponte.parar()
    assert _esperar(lambda: len(par.escritos) >= 2)
    assert par.escritos[-1][4] == bt.AUDIO_CONTROL_MIC_OFF


def test_mudo_pct_mede_o_ciclo_de_trabalho_do_gating() -> None:
    assert bt.EstatisticaMic().mudo_pct == 0.0
    st = bt.EstatisticaMic(quadros_input=4, input_mudos=3)
    assert st.mudo_pct == 75.0


def test_ponte_conta_os_reports_mudos(par) -> None:  # type: ignore[no-untyped-def]
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=_DecodadorFalso(), source=_SourceFalsa()
    )
    assert ponte.iniciar()
    try:
        for _ in range(3):
            par.emitir(_report_de_input(bt.STATUS_MIC_MUDO))
        par.emitir(_report_de_input(0))
        assert _esperar(lambda: ponte.estatistica().quadros_input == 4)
        assert ponte.estatistica().input_mudos == 3
        assert ponte.estatistica().mudo_pct == 75.0
    finally:
        ponte.parar()


def test_ponte_le_o_mute_do_botao_fisico(par) -> None:  # type: ignore[no-untyped-def]
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=_DecodadorFalso(), source=_SourceFalsa()
    )
    assert ponte.iniciar()
    try:
        par.emitir(_report_de_input(bt.STATUS_MIC_MUDO))
        assert _esperar(lambda: ponte.estatistica().mudo is True)
        par.emitir(_report_de_input(0))
        assert _esperar(lambda: ponte.estatistica().mudo is False)
    finally:
        ponte.parar()


def test_quadro_com_crc_ruim_conta_como_invalido_e_nao_publica(par) -> None:  # type: ignore[no-untyped-def]
    dec, src = _DecodadorFalso(), _SourceFalsa()
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no, opener=par.opener, decodificador=dec, source=src)
    assert ponte.iniciar()
    try:
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN), crc_ok=False))
        assert _esperar(lambda: ponte.estatistica().quadros_invalidos == 1)
        assert src.pcm == []
        assert dec.quadros == []
    finally:
        ponte.parar()


def test_decodificador_que_recusa_o_quadro_nao_publica_lixo(par) -> None:  # type: ignore[no-untyped-def]
    dec, src = _DecodadorFalso(falha=True), _SourceFalsa()
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no, opener=par.opener, decodificador=dec, source=src)
    assert ponte.iniciar()
    try:
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
        assert _esperar(lambda: ponte.estatistica().quadros_invalidos == 1)
        assert src.pcm == []
    finally:
        ponte.parar()


def test_ponte_nao_sobe_sem_libopus(par, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]

    def _sem_opus(*_a: object, **_k: object) -> None:
        raise bt.OpusIndisponivelError("teste")

    monkeypatch.setattr(bt, "DecodadorOpus", _sem_opus)
    src = _SourceFalsa()
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no, opener=par.opener, source=src)
    assert ponte.iniciar() is False
    assert src.iniciada is False


def test_ponte_nao_sobe_sem_hidraw() -> None:
    def _sem_fd(_caminho: str) -> int:
        raise OSError(13, "EACCES")

    src = _SourceFalsa()
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=_sem_fd, decodificador=_DecodadorFalso(), source=src
    )
    assert ponte.iniciar() is False
    assert src.iniciada is False


def test_parar_e_idempotente(par) -> None:  # type: ignore[no-untyped-def]
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=_DecodadorFalso(), source=_SourceFalsa()
    )
    assert ponte.iniciar()
    ponte.parar()
    ponte.parar()


def test_descartes_vem_da_source_e_nao_sao_somados(par) -> None:  # type: ignore[no-untyped-def]
    src = _SourceFalsa(aceita=False)
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=_DecodadorFalso(), source=src
    )
    assert ponte.iniciar()
    try:
        for i in range(2):
            par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN), seq=i))
        assert _esperar(lambda: ponte.estatistica().quadros_descartados == 2)
        assert ponte.estatistica().quadros_descartados == 2
    finally:
        ponte.parar()


class _SourceComOuvinte(_SourceFalsa):

    def __init__(self, estado: str) -> None:
        super().__init__()
        self.estado_agora = estado

    def estado(self) -> str:
        return self.estado_agora


@pytest.fixture()
def retrato(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    from hefesto_dualsense4unix.integrations import retrato_do_som

    vez = [0]
    novo = retrato_do_som.RetratoDoSom(
        ler=lambda argv: f"vez {vez[0]}" if "short" in argv else None
    )
    novo.reler(["sources"])
    novo.assumir(None)
    monkeypatch.setattr(retrato_do_som, "RETRATO", novo)

    def mudar() -> None:
        vez[0] += 1
        novo.reler(["sources"])

    novo.mudar = mudar  # type: ignore[attr-defined]
    return novo


@pytest.fixture()
def retrato_morto(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    from hefesto_dualsense4unix.integrations import retrato_do_som

    novo = retrato_do_som.RetratoDoSom(ler=lambda argv: None)
    monkeypatch.setattr(retrato_do_som, "RETRATO", novo)
    return novo


def _ponte_com(par: _ParDeSockets, src: _SourceFalsa, final: str) -> bt.PonteMicBluetooth:
    no = bt.NoDualSenseBT(
        caminho=f"/dev/hidraw{final}", uniq=f"aa:bb:cc:00:00:{final}", produto=0x0CE6
    )
    return bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=_DecodadorFalso(), source=src
    )


def _pedidos_de_ligar(par: _ParDeSockets) -> int:
    return sum(1 for p in par.escritos if p[4] == bt.AUDIO_CONTROL_MIC_ON)


def test_sem_ouvinte_a_ponte_do_radio_nao_le_relato_e_a_com_ouvinte_le(retrato, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    quieto, ouvido = _ParDeSockets(), _ParDeSockets()
    p1 = _ponte_com(quieto, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "01")
    p2 = _ponte_com(ouvido, _SourceComOuvinte(bt.ESTADO_COM_OUVINTE), "02")
    assert p1.iniciar() and p2.iniciar()
    try:
        for _ in range(40):
            quieto.emitir(_report_de_input(bt.STATUS_MIC_MUDO))
            ouvido.emitir(_report_de_input(0))
        assert _esperar(lambda: p2.estatistica().quadros_input == 40)
        time.sleep(0.2)
        assert p1.estatistica().quadros_input == 0
        assert _pedidos_de_ligar(quieto) == 0
        retrato.mudar()
        assert _esperar(lambda: p1.estatistica().mudo is True)
        assert p1.estatistica().quadros_input == 40
        assert _pedidos_de_ligar(quieto) == 0
    finally:
        p1.parar()
        p2.parar()
        quieto.fechar()
        ouvido.fechar()


def test_o_ouvinte_que_chega_acorda_a_ponte_pelo_evento_e_a_fala_entra(par, retrato) -> None:  # type: ignore[no-untyped-def]
    src = _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE)
    ponte = _ponte_com(par, src, "03")
    assert ponte.iniciar()
    try:
        time.sleep(0.05)
        src.estado_agora = bt.ESTADO_COM_OUVINTE
        retrato.mudar()
        assert _esperar(lambda: _pedidos_de_ligar(par) == 1, prazo=0.4)
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
        assert _esperar(lambda: len(src.pcm) == 1, prazo=0.4)
        assert ponte.mic_no_ar
    finally:
        ponte.parar()


def test_a_palavra_do_usuario_acorda_a_ponte_que_dorme(par, retrato) -> None:  # type: ignore[no-untyped-def]
    ponte = _ponte_com(par, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "04")
    assert ponte.iniciar()
    try:
        time.sleep(0.05)
        ponte.dizer_o_pedido_do_usuario(True)
        assert _esperar(lambda: _pedidos_de_ligar(par) == 1, prazo=0.5)
    finally:
        ponte.parar()


def test_a_ponte_que_dorme_para_sem_esperar_a_guarda(par, retrato) -> None:  # type: ignore[no-untyped-def]
    ponte = _ponte_com(par, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "05")
    assert ponte.iniciar()
    time.sleep(0.05)
    comeco = time.monotonic()
    ponte.parar()
    assert time.monotonic() - comeco < 0.5


def test_o_controle_que_sai_enquanto_a_ponte_dorme_derruba_a_ponte(par, retrato_morto) -> None:  # type: ignore[no-untyped-def]
    ponte = _ponte_com(par, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "06")
    assert ponte.iniciar()
    try:
        par.controle.close()
        assert _esperar(ponte.terminou_sozinha, prazo=3.0)
    finally:
        ponte.parar()


class _SourceQueDemoraAResponder(_SourceComOuvinte):

    def __init__(self) -> None:
        super().__init__(bt.ESTADO_SEM_OUVINTE)
        self.vezes = 0
        self.segurando = threading.Event()
        self.solta = threading.Event()

    def estado(self) -> str:
        self.vezes += 1
        if self.vezes == 2:
            self.segurando.set()
            self.solta.wait(5.0)
        return self.estado_agora


def test_o_parar_que_chega_enquanto_a_ponte_olha_a_fonte_nao_perde_o_acordar(par, retrato, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    src = _SourceQueDemoraAResponder()
    ponte = _ponte_com(par, src, "07")
    assert ponte.iniciar()
    assert src.segurando.wait(2.0)
    duracao: list[float] = []

    def parar() -> None:
        comeco = time.monotonic()
        ponte.parar()
        duracao.append(time.monotonic() - comeco)

    fio = threading.Thread(target=parar, daemon=True)
    fio.start()
    assert _esperar(ponte._parar_evt.is_set)
    time.sleep(0.1)
    src.solta.set()
    fio.join(5.0)
    assert duracao and duracao[0] < 1.0


def test_o_parar_entre_o_ultimo_olhar_e_o_sono_nao_perde_o_acordar(par, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from hefesto_dualsense4unix.integrations import retrato_do_som

    segurando, solta = threading.Event(), threading.Event()

    class _RetratoQueDemora(retrato_do_som.RetratoDoSom):
        @property
        def vivo(self) -> bool:
            if threading.current_thread().name.startswith("hefesto-btmic-"):
                segurando.set()
                solta.wait(5.0)
            return True

    monkeypatch.setattr(retrato_do_som, "RETRATO", _RetratoQueDemora(ler=lambda argv: None))
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    ponte = _ponte_com(par, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "0a")
    assert ponte.iniciar()
    assert segurando.wait(2.0)
    duracao: list[float] = []

    def parar() -> None:
        comeco = time.monotonic()
        ponte.parar()
        duracao.append(time.monotonic() - comeco)

    fio = threading.Thread(target=parar, daemon=True)
    fio.start()
    assert _esperar(ponte._parar_evt.is_set)
    time.sleep(0.1)
    solta.set()
    fio.join(5.0)
    assert duracao and duracao[0] < 1.0


def test_o_audio_velho_do_descritor_nao_chega_ao_proximo_ouvinte(par, retrato, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    src = _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE)
    ponte = _ponte_com(par, src, "08")
    assert ponte.iniciar()
    try:
        time.sleep(0.05)
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
        par.emitir(_report_de_input(0))
        retrato.mudar()
        assert _esperar(lambda: ponte.estatistica().quadros_input == 1)
        assert src.pcm == []
        src.estado_agora = bt.ESTADO_COM_OUVINTE
        retrato.mudar()
        assert _esperar(lambda: _pedidos_de_ligar(par) == 1)
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
        assert _esperar(lambda: len(src.pcm) == 1)
    finally:
        ponte.parar()


def test_o_aviso_que_nao_muda_o_ouvinte_nao_faz_a_ponte_ler(par, retrato, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    ponte = _ponte_com(par, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "09")
    assert ponte.iniciar()
    try:
        time.sleep(0.05)
        par.emitir(_report_de_input(0))
        retrato.acordar()
        time.sleep(0.3)
        assert ponte.estatistica().quadros_input == 0
        retrato.mudar()
        assert _esperar(lambda: ponte.estatistica().quadros_input == 1)
    finally:
        ponte.parar()


class _RunnerFalso:
    def __init__(self, modulos: str = "") -> None:
        self.chamadas: list[list[str]] = []
        self.modulos = modulos

    def __call__(self, argv: list[str]) -> str | None:
        self.chamadas.append(argv)
        if argv == ["pactl", "list", "modules", "short"]:
            return self.modulos
        return ""


class _Filho:
    pid = 4242

    def __init__(self) -> None:
        self.terminado = False

    def poll(self) -> int | None:
        return 0 if self.terminado else None

    def terminate(self) -> None:
        self.terminado = True

    def kill(self) -> None:
        self.terminado = True

    def wait(self, timeout: float | None = None) -> int:
        return 0


class _Lancador:
    def __init__(self, *, cria_a_fifo: bool = True) -> None:
        self.lancados: list[list[str]] = []
        self.filhos: list[_Filho] = []
        self.cria_a_fifo = cria_a_fifo

    def __call__(self, argv: list[str]) -> _Filho:
        self.lancados.append(list(argv))
        if self.cria_a_fifo:
            os.mkfifo(argv[2][: -len(".conf")] + ".fifo")
        self.filhos.append(_Filho())
        return self.filhos[-1]


def _fonte(monkeypatch, tmp_path, nome: str = "hef_teste", modulos: str = ""):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(bt.shutil, "which", lambda n: f"/usr/bin/{n}")
    monkeypatch.setattr(bt.SourceVirtualPipeWire, "_abrir_fifo", lambda self: True)
    runner, lancar = _RunnerFalso(modulos=modulos), _Lancador()
    src = bt.SourceVirtualPipeWire(nome=nome, descricao="Teste", runner=runner, lancar=lancar)
    return src, runner, lancar


def test_a_fonte_virtual_nao_carrega_modulo_no_servidor(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pedidos: list[list[str]] = []
    lancados: list[list[str]] = []

    def runner(argv: list[str]) -> str:
        pedidos.append(list(argv))
        return ""

    def lancar(argv: list[str]) -> _Filho:
        lancados.append(list(argv))
        return _Filho()

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(bt.shutil, "which", lambda nome: f"/usr/bin/{nome}")
    monkeypatch.setattr(bt, "_orfaos_se_o_pactl_responde", lambda fonte: [])
    monkeypatch.setattr(bt, "_ESPERA_PELA_FIFO_S", 0.0)
    monkeypatch.setattr(bt.SourceVirtualPipeWire, "_abrir_fifo", lambda self: True)
    fonte = bt.SourceVirtualPipeWire(nome="hefesto_mic_teste", descricao="Teste", runner=runner, lancar=lancar)
    assert fonte.iniciar()
    assert not any("load-module" in a for a in pedidos), pedidos
    assert lancados and lancados[0][:2] == ["pipewire", "-c"]
    with open(lancados[0][2], encoding="utf-8") as arquivo:
        conf = arquivo.read()
    assert "libpipewire-module-pipe-tunnel" in conf and "hefesto_mic_teste" in conf
    fonte.parar()


def test_o_conf_do_filho_leva_o_formato_e_o_nome_do_mic(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    assert src.iniciar() is True
    [[programa, opcao, caminho]] = lancar.lancados
    assert (programa, opcao) == ("pipewire", "-c")
    with open(caminho, encoding="utf-8") as arquivo:
        conf = arquivo.read()
    fifo = caminho[: -len(".conf")] + ".fifo"
    assert caminho.endswith("/hefesto-hef_teste.conf")
    assert "tunnel.mode = source" in conf
    assert f'pipe.filename = "{fifo}"' in conf
    assert f"audio.rate = {bt.MIC_TAXA_HZ} audio.channels = {bt.MIC_CANAIS}" in conf
    assert 'node.name = "hef_teste"' in conf and 'node.description = "Teste"' in conf
    assert f'priority.session = "{bt.PRIORIDADE_SESSAO_DA_PONTE}"' in conf
    assert src.module_id == "4242"
    src.parar()
    assert lancar.filhos[0].terminado
    assert not os.path.exists(caminho) and not os.path.exists(fifo)


_MODULOS_COM_ORFAO = (
    "536870912\tmodule-null-sink\tsink_name=hefesto_som_0000f0\t\n"
    "536870919\tmodule-pipe-source\tsource_name=hefesto_mic_0000f0"
    " file=/run/user/1000/hefesto-hefesto_mic_0000f0.fifo format=s16le"
    " rate=48000 channels=1 source_properties=\"device.description='Microfone"
    " DualSense BT' priority.session=1500\"\t\n"
    "536870920\tmodule-pipe-source\tsource_name=hefesto_mic_c311f01"
    " file=/tmp/outro.fifo format=s16le rate=48000 channels=1\t\n"
)


def test_o_modulo_antigo_com_o_mesmo_nome_e_derrubado_antes_do_filho(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    src, runner, lancar = _fonte(monkeypatch, tmp_path, "hefesto_mic_0000f0", _MODULOS_COM_ORFAO)
    assert src.iniciar() is True
    assert ["pactl", "unload-module", "536870919"] in runner.chamadas, "o órfão ficou de pé"
    assert ["pactl", "unload-module", "536870920"] not in runner.chamadas
    assert ["pactl", "unload-module", "536870912"] not in runner.chamadas
    assert len(lancar.lancados) == 1
    src.parar()


def test_o_filho_orfao_so_morre_sem_pai_do_hefesto(tmp_path) -> None:  # type: ignore[no-untyped-def]
    conf = "/run/user/1000/hefesto-hefesto_mic_0000f0.conf"

    def processo(pid: int, pai: int, argv: list[str]) -> None:
        pasta = tmp_path / str(pid)
        pasta.mkdir()
        (pasta / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
        (pasta / "stat").write_text(f"{pid} (x y) S {pai} 1 1\n", encoding="utf-8")

    processo(10, 1, ["/usr/lib/systemd/systemd", "--user"])
    processo(20, 1, ["python3", "-m", "hefesto_dualsense4unix", "daemon"])
    processo(30, 10, ["/usr/bin/pipewire", "-c", conf])
    processo(31, 20, ["pipewire", "-c", conf])
    processo(32, 10, ["pipewire", "-c", conf + ".outro"])
    processo(33, os.getpid(), ["pipewire", "-c", conf])
    assert bt.filhos_orfaos(conf, raiz=tmp_path) == [30]


def test_o_filho_que_morre_renasce_com_espera_que_dobra(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    relogio = [1000.0]
    monkeypatch.setattr(bt.time, "monotonic", lambda: relogio[0])
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    runner_fontes = "1\thef_teste\tPipeWire\ts16le 1ch 48000Hz\tIDLE"
    monkeypatch.setattr(src, "runner", lambda argv: runner_fontes)
    assert src.iniciar() is True
    assert src.no_ar() is True
    lancar.filhos[-1].terminado = True
    assert src.no_ar() is False
    esperas = []
    for _ in range(6):
        assert src.renascer() is True
        lancar.filhos[-1].terminado = True
        assert src.renascer() is False, "renasceu sem esperar"
        esperas.append(src._proxima - relogio[0])
        relogio[0] = src._proxima
    assert esperas == [5.0, 10.0, 20.0, 40.0, 60.0, 60.0]
    relogio[0] += 2 * bt.RECUO_TETO_S + 1
    assert src.renascer() is True
    assert src._proxima - relogio[0] == 5.0
    src.parar()


def test_o_filho_que_morre_sozinho_fica_no_diario_uma_vez_com_o_codigo(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    from structlog.testing import capture_logs

    relogio = [1000.0]
    monkeypatch.setattr(bt.time, "monotonic", lambda: relogio[0])
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    monkeypatch.setattr(src, "runner", lambda argv: "1\thef_teste\tPipeWire\ts16le 1ch 48000Hz\tIDLE")
    assert src.iniciar() is True
    relogio[0] += 2.5
    lancar.filhos[-1].terminado = True
    with capture_logs() as linhas:
        assert src.no_ar() is False
        assert src.no_ar() is False
    mortes = [linha for linha in linhas if linha["event"] == "bt_mic_filho_morreu"]
    assert [(m["rc"], m["viveu_s"], m["log_level"]) for m in mortes] == [(0, 2.5, "warning")], (
        "o filho que morre sozinho sumia calado do diário")
    src.parar()


def test_o_filho_de_verdade_que_cai_antes_do_piso_e_colhido_e_renasce(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    import subprocess
    import sys

    from structlog.testing import capture_logs

    src, _runner, _lancar = _fonte(monkeypatch, tmp_path)
    monkeypatch.setattr(src, "runner", lambda argv: "1\thef_teste\tPipeWire\ts16le 1ch 48000Hz\tIDLE")
    filhos: list[subprocess.Popen[bytes]] = []

    def lancar(argv: list[str]) -> subprocess.Popen[bytes]:
        os.mkfifo(argv[2][: -len(".conf")] + ".fifo")
        filhos.append(subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(7)"]))
        return filhos[-1]

    src._lancar = lancar
    assert src.iniciar() is True
    pid = filhos[0].pid
    estado = Path(f"/proc/{pid}/stat")
    prazo = time.monotonic() + 5
    while estado.exists() and estado.read_text().rsplit(")", 1)[1].split()[0] != "Z":
        assert time.monotonic() < prazo, "o filho não saiu"
        time.sleep(0.01)
    with capture_logs() as linhas:
        assert src.no_ar() is False, "o filho morto antes do piso de 5 s ficava como nó que ainda vai chegar"
    assert not estado.exists(), "o filho morto ficou zumbi"
    assert [(m["rc"], m["log_level"]) for m in linhas if m["event"] == "bt_mic_filho_morreu"] == [(7, "warning")]
    assert src.renascer() is True
    assert len(filhos) == 2 and src._processo is filhos[1]
    src.parar()
    assert filhos[1].poll() is not None


def test_o_no_que_ainda_nao_apareceu_e_a_espera_nao_contam_como_sumico(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    relogio = [1000.0]
    monkeypatch.setattr(bt.time, "monotonic", lambda: relogio[0])
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    monkeypatch.setattr(src, "runner", lambda argv: "")
    assert src.iniciar() is True
    assert src.no_ar() is None, "o filho acabou de nascer e o nó ainda não chegou à lista: não é sumiço"
    relogio[0] += bt.RECUO_PISO_S
    assert src.no_ar() is False, "o filho vivo sem nó depois da carência é sumiço"
    assert src.renascer() is True
    lancar.filhos[-1].terminado = True
    assert src.no_ar() is None, "dentro da espera o canal não é desmontado de novo"
    assert len(lancar.lancados) == 2
    relogio[0] = src._proxima
    assert src.no_ar() is False
    assert src.renascer() is True
    src.parar()


def test_o_filho_orfao_morre_pelo_pid_antes_de_o_novo_nascer(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    src, _runner, _lancar = _fonte(monkeypatch, tmp_path)
    passos: list[object] = []
    vivos = {777}
    monkeypatch.setattr(bt, "filhos_orfaos", lambda conf: sorted(vivos) if conf.endswith("/hefesto-hef_teste.conf") else [])
    monkeypatch.setattr(bt.os, "kill", lambda pid, sinal: (passos.append((pid, sinal)), vivos.discard(pid)))
    lancar_de_antes = src._lancar
    src._lancar = lambda argv: (passos.append("filho"), lancar_de_antes(argv))[1]
    assert src.iniciar() is True
    assert passos == [(777, bt.signal.SIGTERM), "filho"]
    src.parar()


def _orfao_que_sai_devagar(monkeypatch, src, lancar, *, ouve_o_term: bool = True):  # type: ignore[no-untyped-def]
    fifo = Path(src._caminho_do_fifo())
    os.mkfifo(fifo)
    vivos, sinais, passos = {777}, [], []
    monkeypatch.setattr(bt, "filhos_orfaos", lambda conf: sorted(vivos))
    monkeypatch.setattr(bt.os, "kill", lambda pid, sinal: sinais.append((pid, sinal)))

    def o_tempo_passa(_segundos: float = 0.0) -> None:
        if not vivos or not sinais or (not ouve_o_term and sinais[-1][1] != bt.signal.SIGKILL):
            return
        vivos.clear()
        passos.append("órfão saiu")
        if sinais[-1][1] == bt.signal.SIGTERM:
            fifo.unlink(missing_ok=True)

    def o_filho_novo_nasce(argv: list[str]) -> _Filho:
        passos.append("filho")
        filho = lancar(argv)
        o_tempo_passa()
        return filho

    monkeypatch.setattr(bt.time, "sleep", o_tempo_passa)
    src._lancar = o_filho_novo_nasce
    return fifo, sinais, passos


def test_o_orfao_que_sai_devagar_nao_apaga_a_fifo_do_filho_novo(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    fifo, sinais, passos = _orfao_que_sai_devagar(monkeypatch, src, lancar)
    assert src.iniciar() is True
    assert passos == ["órfão saiu", "filho"], "o filho novo nasceu antes de o órfão sair"
    assert fifo.exists(), "o órfão, ao sair, apagou a FIFO que o filho novo já usa"
    assert sinais == [(777, bt.signal.SIGTERM)]
    src.parar()


def test_o_orfao_que_nao_ouve_o_term_leva_o_kill_antes_do_filho_novo(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "_ESPERA_PELO_ORFAO_S", 0.1)
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    fifo, sinais, passos = _orfao_que_sai_devagar(monkeypatch, src, lancar, ouve_o_term=False)
    assert src.iniciar() is True
    assert sinais == [(777, bt.signal.SIGTERM), (777, bt.signal.SIGKILL)]
    assert passos == ["órfão saiu", "filho"]
    assert fifo.exists(), "a FIFO velha que o KILL deixa não impede a nova"
    src.parar()


def test_o_filho_que_nao_sobe_nao_deixa_resto(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    src, _runner, _lancar = _fonte(monkeypatch, tmp_path)

    def nao_sobe(argv: list[str]) -> _Filho:
        raise FileNotFoundError(argv[0])

    src._lancar = nao_sobe
    assert src.iniciar() is False
    assert src.module_id is None
    assert list(tmp_path.rglob("hefesto-hef_teste.*")) == []


def test_a_fifo_que_ainda_nao_tem_leitor_espera_o_filho_abrir(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(bt.shutil, "which", lambda n: f"/usr/bin/{n}")
    lancar, leitores = _Lancador(), []
    src = bt.SourceVirtualPipeWire(nome="hef_teste", descricao="Teste", runner=_RunnerFalso(), lancar=lancar)

    def o_filho_abre_a_leitura(_segundos: float) -> None:
        if not leitores:
            fifo = lancar.lancados[0][2][: -len(".conf")] + ".fifo"
            leitores.append(os.open(fifo, os.O_RDONLY | os.O_NONBLOCK))

    monkeypatch.setattr(bt.time, "sleep", o_filho_abre_a_leitura)
    try:
        assert src.iniciar() is True, "a FIFO criada e ainda sem leitor derrubou o filho que estava subindo"
        assert src.escrever(b"\0\0") is True
    finally:
        src.parar()
        for fd in leitores:
            os.close(fd)


def test_o_conf_guarda_o_acento_do_nome_sem_escape() -> None:
    conf = bt.conf_da_fonte("hef_teste", "/run/é.fifo", 48000, 1, bt.propriedades_da_source("Microfone do João"))
    assert 'node.description = "Microfone do João"' in conf
    assert 'pipe.filename = "/run/é.fifo"' in conf


def test_source_sem_pactl_nao_tenta_nada(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt.shutil, "which", lambda _n: None)
    runner, lancar = _RunnerFalso(), _Lancador()
    src = bt.SourceVirtualPipeWire(nome="hef_teste", descricao="Teste", runner=runner, lancar=lancar)
    assert src.iniciar() is False
    assert runner.chamadas == []
    assert lancar.lancados == []


def test_escrita_no_fifo_nunca_bloqueia(tmp_path) -> None:  # type: ignore[no-untyped-def]
    fifo = tmp_path / "f"
    os.mkfifo(fifo)
    leitor = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
    try:
        src = bt.SourceVirtualPipeWire(nome="hef_teste", descricao="Teste")
        src._fifo = str(fifo)
        assert src.escrever(b"\x00" * 64) is True
        for _ in range(4096):
            src.escrever(b"\x00" * 4096)
        assert src.descartes > 0
        src.parar()
    finally:
        os.close(leitor)


CANAL_CRU = "hefesto_mic_aabbcc000001"
O_FILTRO = microfone_filtrado.entrada_do_filtro(CANAL_CRU)


def _servidor(*, voz: str | None, ouvem: tuple[tuple[str, bool], ...]):  # type: ignore[no-untyped-def]
    def pactl(argv: list[str]) -> str:
        if pj.e_lista_json(argv, "source-outputs"):
            return pj.texto(*(
                pj.fluxo(90 + i, 7, tipo="source", corked=pausado, props={"node.name": nome})
                for i, (nome, pausado) in enumerate(ouvem)
            ), pj.fluxo(99, 8, tipo="source", props={"node.name": "outra-fonte"}))
        linhas = [f"7\t{CANAL_CRU}\tPipeWire\ts16le 1ch 48000Hz\tRUNNING"]
        if voz is not None:
            nome = microfone_filtrado.nome_da_voz(CANAL_CRU)
            linhas.append(f"9\t{nome}\tPipeWire\tfloat32le 1ch 48000Hz\t{voz}")
        return "\n".join(linhas)

    return pactl


@pytest.mark.parametrize(("voz", "ouvem", "liga"), [
    ("IDLE", ((O_FILTRO, False),), False),
    ("SUSPENDED", ((O_FILTRO, False), ("jogo", True)), False),
    ("RUNNING", ((O_FILTRO, False),), True),
    ("IDLE", ((O_FILTRO, False), ("jogo", False)), True),
    (None, (("jogo", False),), True),
    ("IDLE", (), True),
])
def test_o_filtro_da_casa_sozinho_nao_liga_o_microfone_pelo_radio(
    voz: str | None, ouvem: tuple[tuple[str, bool], ...], liga: bool
) -> None:
    source = bt.SourceVirtualPipeWire(
        nome=CANAL_CRU, descricao="Teste", runner=_servidor(voz=voz, ouvem=ouvem))
    source._processo = _Filho()
    ponte = bt.PonteMicBluetooth(
        bt.NoDualSenseBT(caminho="/dev/null", uniq="aa:bb:cc:00:00:01", produto=0x0CE6),
        source=source)
    assert ponte._talvez_seguir_a_source(agora=10.0) is liga


class _PonteFalsa:
    def __init__(self, no: bt.NoDualSenseBT, *, sobe: bool = True) -> None:
        self.no = no
        self.sobe = sobe
        self.parada = False

    def iniciar(self) -> bool:
        return self.sobe

    def parar(self) -> None:
        self.parada = True


def _no(caminho: str) -> bt.NoDualSenseBT:
    return bt.NoDualSenseBT(caminho=caminho, uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)


def test_gerenciador_sobe_uma_ponte_por_controle() -> None:
    g = bt.GerenciadorMicBluetooth(fabrica=_PonteFalsa)
    g.reconciliar([_no("/dev/hidraw6"), _no("/dev/hidraw7")])
    assert sorted(g.pontes) == ["/dev/hidraw6", "/dev/hidraw7"]


def test_gerenciador_e_idempotente() -> None:
    g = bt.GerenciadorMicBluetooth(fabrica=_PonteFalsa)
    g.reconciliar([_no("/dev/hidraw6")])
    primeira = g.pontes["/dev/hidraw6"]
    g.reconciliar([_no("/dev/hidraw6")])
    assert g.pontes["/dev/hidraw6"] is primeira


def test_gerenciador_derruba_a_ponte_do_controle_que_sumiu() -> None:
    g = bt.GerenciadorMicBluetooth(fabrica=_PonteFalsa)
    g.reconciliar([_no("/dev/hidraw6")])
    ponte = g.pontes["/dev/hidraw6"]
    g.reconciliar([])
    assert g.pontes == {}
    assert ponte.parada is True


def test_gerenciador_nao_guarda_ponte_que_nao_subiu() -> None:
    g = bt.GerenciadorMicBluetooth(
        fabrica=lambda no: _PonteFalsa(no, sobe=False)
    )
    g.reconciliar([_no("/dev/hidraw6")])
    assert g.pontes == {}


def test_gerenciador_sobrevive_a_ponte_que_levanta() -> None:
    def _explode(_no: bt.NoDualSenseBT) -> object:
        raise RuntimeError("boom")

    g = bt.GerenciadorMicBluetooth(fabrica=_explode)
    g.reconciliar([_no("/dev/hidraw6")])
    assert g.pontes == {}


def test_dormir_acorda_no_parar() -> None:
    g = bt.GerenciadorMicBluetooth(fabrica=_PonteFalsa)
    t0 = time.monotonic()
    threading.Timer(0.05, g.parar).start()
    assert g.dormir(5.0) is True
    assert time.monotonic() - t0 < 2.0


def test_diagnostico_sem_controle_nao_esta_pronto() -> None:
    d = bt.Diagnostico(controles=[], libopus="1.4", pactl=True, pipe_source=True, broker=True)
    assert d.pronto is False
    assert any("Bluetooth" in i for i in d.impedimentos)


def test_diagnostico_sem_libopus_diz_o_que_instalar() -> None:
    from hefesto_dualsense4unix.integrations import storm_doctor

    d = bt.Diagnostico(
        controles=[_no("/dev/hidraw6")],
        libopus=None,
        pactl=True,
        pipe_source=True,
        broker=True,
    )
    assert d.pronto is False
    gestos = {
        storm_doctor.gesto_de_instalar(chave)
        for chave in storm_doctor.PACOTE_POR_FORMATO
    }
    assert any(any(gesto in linha for gesto in gestos) for linha in d.impedimentos)


def test_diagnostico_completo_esta_pronto() -> None:
    d = bt.Diagnostico(
        controles=[_no("/dev/hidraw6")],
        libopus="libopus 1.4",
        pactl=True,
        pipe_source=True,
        broker=True,
    )
    assert d.pronto is True
    assert d.impedimentos == []


class _ConfigFalsa:

    def __init__(self, **campos: object) -> None:
        self.__dict__.update(campos)


class _GerenciadorFalso:
    def __init__(self) -> None:
        self.reconciliacoes = 0
        self.parado = False
        self.ultimos_nos: object = None
        self._evt = threading.Event()

    def reconciliar(self, nos: object = None) -> None:
        self.reconciliacoes += 1
        self.ultimos_nos = nos

    def dormir(self, _s: float) -> bool:
        return self._evt.wait(0.01)

    def parar(self) -> None:
        self.parado = True
        self._evt.set()


def test_o_microfone_do_controle_nasce_no_ar_e_a_recusa_o_cala() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.bt_mic import (
        BtMicSubsystem,
        RegistroDePedidosDeCanal,
    )

    class _No:
        uniq = "aabbcc000001"
        caminho = "/dev/hidraw9"

    subsystem = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    subsystem._config = _ConfigFalsa()
    assert [n.uniq for n in subsystem.alvos([_No()])] == ["aabbcc000001"]

    calado = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    calado._config = _ConfigFalsa(
        bt_mic_recusados=lambda: frozenset({"aabbcc000001"})
    )
    assert calado.alvos([_No()]) == []


def test_o_subsystem_esta_sempre_de_pe() -> None:
    from hefesto_dualsense4unix.daemon.subsystems import bt_mic

    assert bt_mic.BtMicSubsystem().is_enabled(_ConfigFalsa()) is True


def test_o_por_controle_vale_pelo_lado_da_recusa() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.bt_mic import (
        BtMicSubsystem,
        RegistroDePedidosDeCanal,
    )

    class _No:
        def __init__(self, uniq: str) -> None:
            self.uniq = uniq
            self.caminho = f"/dev/{uniq}"

    nos = [_No("aabbcc000001"), _No("aabbcc000002")]

    todos = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    todos._config = _ConfigFalsa(bt_mic_recusados=frozenset)
    assert sorted(n.uniq for n in todos.alvos(nos)) == [
        "aabbcc000001", "aabbcc000002",
    ]

    um = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    um._config = _ConfigFalsa(
        bt_mic_recusados=lambda: frozenset({"aabbcc000002"})
    )
    assert [no.uniq for no in um.alvos(nos)] == ["aabbcc000001"]


@pytest.mark.asyncio
async def test_subsystem_sobe_e_para_o_gerenciador() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem

    g = _GerenciadorFalso()
    sub = BtMicSubsystem(gerenciador=g)
    await sub.start(None)  # type: ignore[arg-type]
    assert _esperar(lambda: g.reconciliacoes >= 1)
    await sub.stop()
    assert g.parado is True
    await sub.stop()
