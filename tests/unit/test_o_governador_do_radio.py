from __future__ import annotations

import asyncio
import contextlib
import fcntl
import functools
import math
import os
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod
from hefesto_dualsense4unix.daemon.subsystems import governador_do_radio as gov
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import ar_do_adaptador as ar
from hefesto_dualsense4unix.integrations import diario_do_radio as diario
from hefesto_dualsense4unix.integrations import radio_da_mesa

ADAPTADOR_A = "aa:bb:cc:00:00:a1"
ADAPTADOR_B = "aa:bb:cc:00:00:b2"
CONTROLE_1 = "aa:bb:cc:00:00:01"
CONTROLE_2 = "aa:bb:cc:00:00:02"
CONTROLE_3 = "aa:bb:cc:00:00:03"
QUADRO_S = 512 / 48000


def _bdaddr(endereco: str) -> bytes:
    return bytes(int(p, 16) for p in endereco.split(":"))[::-1]


class _Kernel:
    def __init__(self) -> None:
        self.adaptadores: dict[int, dict[str, Any]] = {}

    def por(self, hci: int, endereco: str) -> dict[str, Any]:
        self.adaptadores[hci] = {
            "endereco": endereco,
            "c": dict.fromkeys(
                ("err_rx", "err_tx", "cmd_tx", "evt_rx", "acl_tx", "acl_rx",
                 "sco_tx", "sco_rx", "byte_rx", "byte_tx"), 0),
            "enlaces": [(12, CONTROLE_1, ar.TIPO_ACL)],
        }
        return self.adaptadores[hci]

    def ioctl(self, pedido: int, buf: bytearray) -> None:
        if pedido == ar.HCIGETDEVLIST:
            hcis = sorted(self.adaptadores)
            struct.pack_into("<H", buf, 0, len(hcis))
            for i, hci in enumerate(hcis):
                struct.pack_into("<HxxI", buf, 4 + 8 * i, hci, 0)
            return
        hci = struct.unpack_from("<H", buf, 0)[0]
        dado = self.adaptadores[hci]
        if pedido == ar.HCIGETDEVINFO:
            buf[2:10] = f"hci{hci}".encode().ljust(8, b"\0")
            buf[10:16] = _bdaddr(dado["endereco"])
            struct.pack_into("<I", buf, 16, 0x0D)
            struct.pack_into("<HH", buf, 44, 1021, 6)
            ordem = ("err_rx", "err_tx", "cmd_tx", "evt_rx", "acl_tx", "acl_rx",
                     "sco_tx", "sco_rx", "byte_rx", "byte_tx")
            for i, nome in enumerate(ordem):
                struct.pack_into("<I", buf, 52 + 4 * i, dado["c"][nome] % (1 << 32))
            return
        if pedido == ar.HCIGETCONNLIST:
            conexoes = dado["enlaces"]
            struct.pack_into("<H", buf, 2, len(conexoes))
            for i, (handle, endereco, tipo) in enumerate(conexoes):
                base = 4 + 16 * i
                struct.pack_into("<H", buf, base, handle)
                buf[base + 2 : base + 8] = _bdaddr(endereco)
                struct.pack_into("<BBHI", buf, base + 8, tipo, 1, 1, 0x7)
            return
        raise AssertionError(f"ioctl que um medidor não faz: {pedido:#x}")


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


@dataclass
class _Diario:
    entradas: list[dict[str, Any]] = field(default_factory=list)

    def __call__(self, quem: str, o_que: str, por_que: str, **campos: Any) -> None:
        self.entradas.append({"quem": quem, "o_que": o_que, "por_que": por_que, **campos})

    def de(self, o_que: str) -> list[dict[str, Any]]:
        return [e for e in self.entradas if e["o_que"] == o_que]


def _governador(
    kernel: _Kernel | None,
    relogio: _Relogio,
    registro: _Diario,
    *,
    adaptadores: dict[str, str] | None = None,
) -> gov.GovernadorDoRadio:
    medidor = None
    if kernel is not None:
        medidor = ar.MedidorDeAr(
            ar.LeitorDoKernel(ioctl=kernel.ioctl, relogio=relogio), janela_s=gov.PERIODO_S
        )
    onde = adaptadores or {}
    return gov.GovernadorDoRadio(
        n_max=2,
        medidor=medidor,
        adaptador_de=lambda uniq: onde.get(uniq, ADAPTADOR_A),
        registrar=registro,
        relogio=relogio,
    )


def _bomba(vaga: Any, relogio: _Relogio, escritor: Any = None) -> af.BombaDeSomPeloRadio:
    return af.BombaDeSomPeloRadio(
        fonte=lambda n: b"\x00" * n,
        escritor=escritor or (lambda report: len(report)),
        seco=False,
        common=af.common_de_audio(),
        vaga=vaga,
        relogio=relogio,
    )


def _uma_janela(bomba: af.BombaDeSomPeloRadio, relogio: _Relogio, dado: dict[str, Any],
                *, tx_por_quadro: int, rx_por_quadro: int = 8) -> list[bool]:
    saidas: list[bool] = []
    fim = relogio.agora + gov.PERIODO_S
    while relogio.agora < fim:
        saidas.append(bomba.escrever(b"\x35" + b"\x00" * 333))
        dado["c"]["acl_tx"] += tx_por_quadro
        dado["c"]["acl_rx"] += rx_por_quadro
        relogio.agora += QUADRO_S
    return saidas


def test_o_acl_tx_preso_faz_a_bomba_ceder_em_ate_250_ms() -> None:
    relogio, registro, kernel = _Relogio(), _Diario(), _Kernel()
    dado = kernel.por(0, ADAPTADOR_A)
    governador = _governador(kernel, relogio, registro)
    vaga = governador.pedir_vaga(CONTROLE_1, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu("som")
    bomba = _bomba(vaga, relogio)
    governador.tique()

    _uma_janela(bomba, relogio, dado, tx_por_quadro=1)
    governador.tique()
    assert vaga.cedendo is False, "o governador cedeu sobre um adaptador que escoa"

    inicio = relogio.agora
    _uma_janela(bomba, relogio, dado, tx_por_quadro=0)
    governador.tique()
    decidiu_em = relogio.agora - inicio
    assert vaga.cedendo is True, "250 ms de escrita sem acl_tx e o governador não cedeu"
    assert decidiu_em <= gov.PERIODO_S + QUADRO_S, decidiu_em

    escritas_antes = bomba.contagem.escritas_aceitas_pelo_kernel
    _uma_janela(bomba, relogio, dado, tx_por_quadro=0)
    assert bomba.contagem.quadros_cedidos_ao_governador >= 20, bomba.contagem
    assert bomba.contagem.escritas_aceitas_pelo_kernel == escritas_antes, (
        "a bomba escreveu com o governador mandando ceder"
    )
    assert [e["adaptador"] for e in registro.de(gov.CEDEU_NA_FONTE)] == [ADAPTADOR_A]


def test_o_adaptador_que_volta_a_escoar_devolve_a_escrita_e_a_borda_sai_uma_vez() -> None:
    relogio, registro, kernel = _Relogio(), _Diario(), _Kernel()
    dado = kernel.por(0, ADAPTADOR_A)
    governador = _governador(kernel, relogio, registro)
    vaga = governador.pedir_vaga(CONTROLE_1, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu()
    bomba = _bomba(vaga, relogio)
    governador.tique()
    _uma_janela(bomba, relogio, dado, tx_por_quadro=0)
    governador.tique()
    assert vaga.cedendo is True
    _uma_janela(bomba, relogio, dado, tx_por_quadro=2)
    governador.tique()
    assert vaga.cedendo is False, "o adaptador escoou e as pontes seguiram cedendo"
    assert len(registro.de(gov.CEDEU_NA_FONTE)) == 1
    assert len(registro.de(gov.VOLTOU_A_ESCREVER)) == 1


class _AdaptadorQueEscoaDuas:
    def __init__(self, capacidade: int = 47) -> None:
        self.capacidade = capacidade
        self.fila = 0
        self.saiu = 0

    def janela(self, escritas: int) -> None:
        self.fila += escritas
        self.saiu = min(self.fila, self.capacidade)
        self.fila -= self.saiu

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        return {
            ADAPTADOR_A: ar.ArDoAdaptador(
                hci=0, endereco=ADAPTADOR_A, entrada_por_s=700.0,
                saida_por_s=self.saiu / gov.PERIODO_S, janela_s=gov.PERIODO_S, conexoes=(),
            )
        }


def test_tres_pontes_que_alternam_nao_enchem_o_diario() -> None:
    relogio, registro = _Relogio(), _Diario()
    medidor = _AdaptadorQueEscoaDuas()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        medidor=medidor, adaptador_de=lambda _u: ADAPTADOR_A,
        registrar=registro, relogio=relogio,
    )
    governador.tique()
    vagas = []
    for uniq in (CONTROLE_1, CONTROLE_2, CONTROLE_3):
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
        vagas.append(vaga)
    episodios, cedendo_antes, sobra = 0, False, 0.0
    for _ in range(1200):
        sobra += 23.4
        por_ponte, sobra = int(sobra), sobra - int(sobra)
        escritas = 0
        for vaga in vagas:
            if not vaga.cedendo:
                for _ in range(por_ponte):
                    vaga.contar_escrita()
                escritas += por_ponte
        medidor.janela(escritas)
        relogio.agora += gov.PERIODO_S
        governador.tique()
        cedendo = governador.publicar()[ADAPTADOR_A]["cedendo"]
        if cedendo and not cedendo_antes:
            episodios += 1
        cedendo_antes = cedendo
    cedeu = registro.de(gov.CEDEU_NA_FONTE)
    assert episodios > 6, f"o dublê não repetiu o episódio ({episodios})"
    assert len(cedeu) <= 6, f"{len(cedeu)} bordas em cinco minutos: o diário gira e perde o resto"
    assert len(registro.de(gov.VOLTOU_A_ESCREVER)) in (len(cedeu), len(cedeu) - 1)
    contados = sum(1 + e["antes"]["episodios_calados"] for e in cedeu)
    calados_agora = governador._bordas_no_diario[ADAPTADOR_A].calados
    assert contados + calados_agora == episodios, "episódio calado que o diário não contou"
    assert not any(v.derrubar for v in vagas), "o engasgo da R4 virou queda"


@dataclass
class _MedidorQueNaoSabe:
    endereco: str = ADAPTADOR_A

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        return {
            self.endereco: ar.ArDoAdaptador(
                hci=0, endereco=self.endereco, entrada_por_s=None,
                saida_por_s=None, janela_s=0.25, motivo=ar.CONTADOR_PARADO,
            )
        }


def test_saida_que_nao_se_sabe_nao_vira_deficit() -> None:
    relogio, registro = _Relogio(), _Diario()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        medidor=_MedidorQueNaoSabe(),
        adaptador_de=lambda _u: ADAPTADOR_A,
        registrar=registro,
        relogio=relogio,
    )
    vaga = governador.pedir_vaga(CONTROLE_1, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu()
    for _ in range(8):
        for _ in range(24):
            vaga.contar_escrita()
        relogio.agora += gov.PERIODO_S
        governador.tique()
    assert vaga.cedendo is False
    assert registro.de(gov.CEDEU_NA_FONTE) == []
    assert governador.publicar()[ADAPTADOR_A]["fila"] is None, "«não sei» publicado como número"


@dataclass
class _MedidorQueTroca:
    endereco: str = ADAPTADOR_A
    sabe: bool = True

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        if self.sabe:
            return {
                self.endereco: ar.ArDoAdaptador(
                    hci=0, endereco=self.endereco, entrada_por_s=700.0,
                    saida_por_s=0.0, janela_s=gov.PERIODO_S, conexoes=(),
                )
            }
        return _MedidorQueNaoSabe(self.endereco).amostrar()


def test_nao_sei_nao_anda_o_relogio_do_teto() -> None:
    relogio, registro = _Relogio(), _Diario()
    medidor = _MedidorQueTroca()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        medidor=medidor,
        adaptador_de=lambda _u: ADAPTADOR_A,
        registrar=registro,
        relogio=relogio,
    )
    vaga = governador.pedir_vaga(CONTROLE_1, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu()
    for _ in range(24):
        vaga.contar_escrita()
    relogio.agora += gov.PERIODO_S
    governador.tique()
    assert vaga.cedendo is True, "24 escritas sem nada no ar e o governador não cedeu"

    medidor.sabe = False
    for _ in range(16):
        relogio.agora += gov.PERIODO_S
        governador.tique()
    assert vaga.derrubar is False, "o «não sei» derrubou as pontes como se fosse parada"
    assert registro.de(gov.FILA_PARADA) == []
    assert vaga.cedendo is True, "o «não sei» mudou a decisão sem medida"

    medidor.sabe = True
    for _ in range(12):
        relogio.agora += gov.PERIODO_S
        governador.tique()
    assert vaga.derrubar is True, "o teto parou de valer sobre a parada medida"
    [parada] = registro.de(gov.FILA_PARADA)
    assert gov.TETO_DE_CEDER_S < parada["depois"]["cedeu_s"] <= gov.TETO_DE_CEDER_S + 0.5


def test_o_adaptador_que_nao_escoa_cai_no_teto_e_espera_para_religar() -> None:
    relogio, registro, kernel = _Relogio(), _Diario(), _Kernel()
    dado = kernel.por(0, ADAPTADOR_A)
    governador = _governador(kernel, relogio, registro)
    vaga = governador.pedir_vaga(CONTROLE_1, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu()
    bomba = _bomba(vaga, relogio)
    governador.tique()
    caiu = False
    for _ in range(20):
        saidas = _uma_janela(bomba, relogio, dado, tx_por_quadro=0)
        governador.tique()
        if False in saidas:
            caiu = True
            break
    assert caiu, "o governador cedeu cinco segundos sem derrubar a ponte"
    assert bomba.fila_parada is True
    [parada] = registro.de(gov.FILA_PARADA)
    assert (parada["adaptador"], parada["familia"]) == (ADAPTADOR_A, "2")
    assert parada["por_que"] == (
        f"o adaptador {ADAPTADOR_A} não pôs no ar o que as pontes escreveram"
    )
    assert "bluetoothd" not in parada["por_que"], "afirmou o bluetoothd sem olhar para ele"
    vaga.soltar(af.MOTIVO_FILA_PARADA)
    recusa = governador.pedir_vaga(CONTROLE_1, "som")
    assert isinstance(recusa, gov.Recusa) and recusa.motivo == gov.MOTIVO_PARADO
    relogio.agora += gov.ESPERA_DA_FILA_PARADA_S + 0.1
    assert isinstance(governador.pedir_vaga(CONTROLE_1, "som"), gov.Vaga)


def _cano_que_enche() -> tuple[int, int]:
    leitura, escrita = os.pipe()
    with contextlib.suppress(OSError):
        fcntl.fcntl(escrita, 1031, 4096)
    fcntl.fcntl(escrita, fcntl.F_SETFL, fcntl.fcntl(escrita, fcntl.F_GETFL) | os.O_NONBLOCK)
    return leitura, escrita


class _CodificadorDeMentira:
    def __init__(self, **_kw: Any) -> None:
        pass

    def codificar(self, _pcm: bytes) -> bytes:
        return b"\x01" * af.BYTES_POR_QUADRO_OPUS


def test_o_escritor_que_so_devolve_eagain_derruba_a_ponte_em_dois_segundos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(af, "a_ponte_do_radio_pode_subir", lambda: (True, ""))
    monkeypatch.setattr(af, "CodificadorOpus", _CodificadorDeMentira)
    caminho = tmp_path / "diario.jsonl"
    relogio = _Relogio()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        adaptador_de=lambda _u: ADAPTADOR_A,
        registrar=functools.partial(diario.registrar, caminho=caminho),
        relogio=relogio,
    )
    vaga = governador.pedir_vaga(CONTROLE_1, "som")
    assert isinstance(vaga, gov.Vaga)
    leitura, escrita = _cano_que_enche()
    try:
        ponte = af.PonteDeSomPorRadio(
            uniq=CONTROLE_1,
            abrir_hidraw=lambda: escrita,
            fonte_de_pcm=af.fonte_com_ritmo(
                lambda n: (b"\x00\x10" * n)[:n], ms_por_report=10
            ),
            vaga=vaga,
        )
        inicio = time.monotonic()
        assert ponte.subir() is True, ponte.motivo
        prazo = inicio + 6.0
        while not ponte.terminou_sozinha() and time.monotonic() < prazo:
            time.sleep(0.02)
        durou = time.monotonic() - inicio
        assert ponte.terminou_sozinha(), "a ponte cedeu seis segundos sem cair"
        assert af.TETO_DE_CEDER_S < durou < af.TETO_DE_CEDER_S + 2.0, durou
        assert ponte.motivo == af.MOTIVO_FILA_PARADA
        assert vaga.solta is True, "a ponte caiu e a vaga ficou ocupando o adaptador"
    finally:
        os.close(leitura)
    entradas = diario.ler(caminhos=[caminho])
    o_que = [(e["o_que"], e.get("adaptador")) for e in entradas]
    assert o_que == [
        (diario.PONTE_SUBIU, ADAPTADOR_A),
        (gov.FILA_PARADA, ADAPTADOR_A),
        (diario.PONTE_DESCEU, ADAPTADOR_A),
    ], o_que
    [parada] = [e for e in entradas if e["o_que"] == gov.FILA_PARADA]
    assert (parada["familia"], parada["depois"]["pelo"]) == ("2B", "kernel")
    assert parada["por_que"] == f"o bluetoothd não drena o adaptador {ADAPTADOR_A}"


def _dois_adaptadores_de_pe(relogio: _Relogio, registro: _Diario,
                            onde: dict[str, str]) -> gov.GovernadorDoRadio:
    kernel = _Kernel()
    kernel.por(0, ADAPTADOR_A)
    kernel.por(1, ADAPTADOR_B)
    governador = _governador(kernel, relogio, registro, adaptadores=onde)
    governador.tique()
    return governador


def test_a_terceira_ponte_pergunta_e_ligar_aqui_a_sobe_marcada() -> None:
    relogio, registro = _Relogio(), _Diario()
    onde = {CONTROLE_1: ADAPTADOR_A, CONTROLE_2: ADAPTADOR_A, CONTROLE_3: ADAPTADOR_A}
    governador = _dois_adaptadores_de_pe(relogio, registro, onde)
    for uniq in (CONTROLE_1, CONTROLE_2):
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga) and not vaga.alem_do_limite
        vaga.subiu()

    recusa = governador.pedir_vaga(CONTROLE_3, "haptica")
    assert isinstance(recusa, gov.Recusa), "a terceira ponte subiu sem perguntar"
    assert (recusa.motivo, recusa.vagas) == (gov.MOTIVO_CHEIO, (ADAPTADOR_B,))
    assert recusa.frase == (
        "Este adaptador já tem 2 controles com som ou vibração. Há vaga em outro adaptador."
    )
    assert isinstance(governador.pedir_vaga(CONTROLE_3, "haptica"), gov.Recusa)
    assert len(registro.de(gov.ADAPTADOR_CHEIO)) == 1, "a pergunta repetida encheu o diário"
    [pedido] = governador.publicar()[ADAPTADOR_A]["pedidos"]
    assert pedido == {"uniq": CONTROLE_3, "tipo": "vibracao", "vagas": [ADAPTADOR_B]}

    assert governador.ligar_aqui(CONTROLE_3) is True
    vaga = governador.pedir_vaga(CONTROLE_3, "haptica")
    assert isinstance(vaga, gov.Vaga) and vaga.alem_do_limite is True
    vaga.subiu("vibracao")
    publicado = governador.publicar()[ADAPTADOR_A]
    assert publicado["pedidos"] == []
    assert [p["alem_do_limite"] for p in publicado["pontes"]] == [False, False, True]
    [subida] = [e for e in registro.de(diario.PONTE_SUBIU) if e["controle"] == CONTROLE_3]
    assert subida["alem_do_limite"] is True
    assert subida["frase"] == "3 pontes num adaptador (limite 2)."
    assert subida["por_que"] == "o usuário ligou além do limite"


def test_sem_ar_no_adaptador_a_ponte_espera_calada_e_volta_sozinha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    relogio, registro = _Relogio(), _Diario()
    onde = {CONTROLE_1: ADAPTADOR_A, CONTROLE_2: ADAPTADOR_A}
    governador = _dois_adaptadores_de_pe(relogio, registro, onde)
    tetos = {ADAPTADOR_A: 0, ADAPTADOR_B: 2}
    monkeypatch.setattr(governador, "_n_max_de", lambda endereco: tetos[endereco])
    avisados: list[str] = []
    governador.ao_autorizar = avisados.append

    for _ in range(2):
        recusa = governador.pedir_vaga(CONTROLE_1, "som")
        assert isinstance(recusa, gov.Recusa), "a ponte subiu num adaptador sem ar"
        assert (recusa.motivo, recusa.n_max, recusa.vagas) == (gov.MOTIVO_SEM_AR, 0, (ADAPTADOR_B,))
        assert recusa.frase == "", f"a recusa sem ar ganhou frase de tela: {recusa.frase!r}"
    publicado = governador.publicar()[ADAPTADOR_A]
    assert publicado["pedidos"] == [], "o adaptador sem ar virou pergunta na tela"
    assert publicado["sem_ar"] == [CONTROLE_1]
    assert registro.de(gov.ADAPTADOR_CHEIO) == []
    [escrito] = registro.de(gov.SEM_AR_PARA_A_PONTE)
    assert (escrito["controle"], escrito["adaptador"]) == (CONTROLE_1, ADAPTADOR_A)
    assert escrito["por_que"].endswith("que comporta 0") and escrito["frase"] == ""

    governador.tique()
    assert avisados == [], "a ponte foi acordada com o adaptador ainda sem ar"
    tetos[ADAPTADOR_A] = 1
    governador.tique()
    assert avisados == [CONTROLE_1], "o ar voltou e ninguém acordou a ponte"
    vaga = governador.pedir_vaga(CONTROLE_1, "som")
    assert isinstance(vaga, gov.Vaga) and vaga.alem_do_limite is False
    vaga.subiu()
    assert governador.publicar()[ADAPTADOR_A]["sem_ar"] == []

    cheio = governador.pedir_vaga(CONTROLE_2, "som")
    assert isinstance(cheio, gov.Recusa) and cheio.motivo == gov.MOTIVO_CHEIO
    assert cheio.frase.startswith("Este adaptador já tem 1 controle com som ou vibração."), (
        f"com teto de um, a frase conta um controle: {cheio.frase}")
    [pedido] = governador.publicar()[ADAPTADOR_A]["pedidos"]
    assert pedido == {"uniq": CONTROLE_2, "tipo": "som", "vagas": [ADAPTADOR_B]}
    assert len(registro.de(gov.ADAPTADOR_CHEIO)) == 1


def test_sem_vaga_em_lugar_nenhum_a_ponte_sobe_marcada_e_o_diario_diz() -> None:
    relogio, registro = _Relogio(), _Diario()
    onde = {
        CONTROLE_1: ADAPTADOR_A, CONTROLE_2: ADAPTADOR_A, CONTROLE_3: ADAPTADOR_A,
        "aa:bb:cc:00:00:04": ADAPTADOR_B, "aa:bb:cc:00:00:05": ADAPTADOR_B,
    }
    governador = _dois_adaptadores_de_pe(relogio, registro, onde)
    for uniq in (CONTROLE_1, CONTROLE_2, "aa:bb:cc:00:00:04", "aa:bb:cc:00:00:05"):
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
    vaga = governador.pedir_vaga(CONTROLE_3, "som")
    assert isinstance(vaga, gov.Vaga), "sem vaga em lugar nenhum, a ponte foi recusada"
    assert vaga.alem_do_limite is True
    assert registro.de(gov.ADAPTADOR_CHEIO) == [], "perguntou mover sem ter para onde"
    vaga.subiu()
    [subida] = [e for e in registro.de(diario.PONTE_SUBIU) if e["controle"] == CONTROLE_3]
    assert subida["alem_do_limite"] is True
    assert subida["por_que"] == "não há vaga em outro adaptador"
    assert "ligou" not in subida["por_que"], "o diário atribuiu uma escolha a quem usa"


def test_a_ponte_que_desce_devolve_a_vaga() -> None:
    relogio, registro = _Relogio(), _Diario()
    onde = {CONTROLE_1: ADAPTADOR_A, CONTROLE_2: ADAPTADOR_A, CONTROLE_3: ADAPTADOR_A}
    governador = _dois_adaptadores_de_pe(relogio, registro, onde)
    vagas = [governador.pedir_vaga(u, "som") for u in (CONTROLE_1, CONTROLE_2)]
    for vaga in vagas:
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
    vagas[0].soltar("sem som")
    vagas[0].soltar("sem som")
    terceira = governador.pedir_vaga(CONTROLE_3, "som")
    assert isinstance(terceira, gov.Vaga) and not terceira.alem_do_limite
    assert len(registro.de(diario.PONTE_DESCEU)) == 1


def test_as_pontes_no_diario_dizem_controle_adaptador_e_tipo(tmp_path: Path) -> None:
    caminho = tmp_path / "diario.jsonl"
    relogio = _Relogio()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        adaptador_de=lambda _u: ADAPTADOR_A,
        registrar=functools.partial(diario.registrar, caminho=caminho),
        relogio=relogio,
    )
    for uniq in (CONTROLE_1, CONTROLE_2, CONTROLE_3):
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
    de_pe = diario.pontes_de_pe(diario.ler(caminhos=[caminho]), math.inf)
    assert de_pe == {ADAPTADOR_A: {(u, "som") for u in (CONTROLE_1, CONTROLE_2, CONTROLE_3)}}


def test_o_limite_de_pontes_tem_um_dono_so() -> None:
    assert gov.GovernadorDoRadio().n_max == radio_da_mesa.PONTES_POR_ADAPTADOR_MEDIDO


def test_no_modo_falso_o_governador_nao_mede_o_ar() -> None:
    governador = gov.GovernadorDoRadio.de_producao()
    governador.iniciar()
    try:
        assert governador.ultima_amostra() is None
        assert governador._thread is None
    finally:
        governador.parar()


class _SubsystemComGovernador:
    def __init__(self, amostra: dict[str, Any]) -> None:
        self.governador = type(
            "G", (), {
                "ultima_amostra": lambda _s: dict(amostra),
                "publicar": lambda _s: {ADAPTADOR_A: {"cedendo": True}},
                "tetos": lambda _s: {ADAPTADOR_A: 2},
            },
        )()

    def pontes_de_pe(self) -> dict[str, str]:
        return {}


@pytest.mark.asyncio
async def test_o_state_full_le_a_amostra_do_governador() -> None:
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.testing import FakeController

    daemon = Daemon(controller=FakeController(transport="bt"))
    daemon.controller.describe_controllers = lambda: []  # type: ignore[attr-defined]
    daemon._alto_falante_subsystem = _SubsystemComGovernador({
        ADAPTADOR_A: ar.ArDoAdaptador(
            hci=0, endereco=ADAPTADOR_A, entrada_por_s=640.0, saida_por_s=190.0,
            janela_s=0.25, conexoes=(),
        ),
    })

    class _Handlers(IpcHandlersMixin):
        def __init__(self, alvo: Any) -> None:
            self.daemon = alvo
            self.store = alvo.store
            self.controller = alvo.controller

    handlers = _Handlers(daemon)
    handlers._afh_lido_em = time.monotonic()  # type: ignore[attr-defined]
    payload = await handlers._handle_daemon_state_full({})  # type: ignore[attr-defined]
    assert handlers._medidor_de_ar is None, "o state_full nasceu com um medidor próprio"
    a = payload["radio_ar"][ADAPTADOR_A]
    assert (a["entrada_por_s"], a["saida_por_s"]) == (640.0, 190.0)
    assert a["n_max"] == 2, "o orçamento de ar refez a conta em vez de ler o teto do governador"
    assert payload["radio_governador"] == {ADAPTADOR_A: {"cedendo": True}}


@dataclass
class _Controle:
    uniq: str
    caminho: str = "/dev/hidraw9"
    transporte: str = "bluetooth"


class _PonteDeMentira:
    criadas: ClassVar[list[Any]] = []

    def __init__(self, **kw: Any) -> None:
        self.uniq = kw["uniq"]
        self.vaga = kw.get("vaga")
        self.motivo = ""
        self.desceu = False
        _PonteDeMentira.criadas.append(self)

    def subir(self) -> bool:
        if self.vaga is not None:
            self.vaga.subiu("som")
        return True

    def descer(self, **_: Any) -> bool:
        self.desceu = True
        if self.vaga is not None:
            self.vaga.soltar("desceu")
        return True

    def esta_de_pe(self) -> bool:
        return not self.desceu

    def terminou_sozinha(self) -> bool:
        return False


@pytest.fixture
def som(monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
    from hefesto_dualsense4unix.integrations import filho_de_som as fs

    _PonteDeMentira.criadas = []
    gravadores: list[str] = []

    def _fonte(no: str, **_kw: Any) -> tuple[Any, str, str]:
        gravadores.append(no)
        return (lambda _n: b""), f"gravador:{no}", ""

    monkeypatch.setattr(af, "sink_esta_tocando", lambda nome, *_a, **_k: True)
    monkeypatch.setattr(af, "PonteDeSomPorRadio", _PonteDeMentira)
    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _fonte)
    monkeypatch.setattr(fs, "derrubar_leitor_de_pipe", lambda *_a, **_k: None)
    monkeypatch.setattr(eh, "endpoints_de_pe", lambda *a, **k: {})
    monkeypatch.setattr(eh, "varrer_endpoints_orfaos", lambda *a, **k: None)
    monkeypatch.setattr(af, "sinks_com_motores", lambda *a, **k: [])
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_donos_dos_fluxos", lambda self: frozenset())

    class _Ger:
        def reconciliar(self, *_a: Any, **_k: Any) -> None:
            return None

        def dormir(self, _s: float) -> bool:
            return False

        def parar(self) -> None:
            return None

    sub = mod.AltoFalanteSubsystem(gerenciador=_Ger(), fonte_de_controles=lambda: [])
    sub.governador = _dois_adaptadores_de_pe(_Relogio(), _Diario(), {})
    return sub, gravadores


def test_a_terceira_espera_a_resposta_sem_gravador_e_sem_derrubar_o_no(som: Any) -> None:
    sub, gravadores = som
    sub._casar_as_pontes([_Controle(u) for u in (CONTROLE_1, CONTROLE_2, CONTROLE_3)])
    assert sorted(sub._pontes) == [CONTROLE_1, CONTROLE_2]
    assert af.nome_do_sink(CONTROLE_3) not in gravadores, (
        "o gravador da terceira subiu para esperar uma resposta"
    )
    assert CONTROLE_3 not in sub._ponte_recusada, "a pergunta virou recusa e apagaria o nó"
    assert sub._esperando_vaga == frozenset({(CONTROLE_3, "som")})


def test_a_ponte_sem_ar_espera_sem_motivo_de_tela_e_a_cheia_diz_o_dela(
    som: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub, gravadores = som
    tetos = {ADAPTADOR_A: 0, ADAPTADOR_B: 2}
    monkeypatch.setattr(sub.governador, "_n_max_de", lambda endereco: tetos[endereco])
    sub._casar_as_pontes([_Controle(CONTROLE_1)])
    assert CONTROLE_1 not in sub._pontes and af.nome_do_sink(CONTROLE_1) not in gravadores
    assert sub._esperando_vaga == frozenset({(CONTROLE_1, "som")})
    assert not sub.por_que_sem_ponte(CONTROLE_1), (
        f"a espera do ar chegou à tela: {sub.por_que_sem_ponte(CONTROLE_1)!r}"
    )
    tetos[ADAPTADOR_A] = 1
    sub._casar_as_pontes([_Controle(u) for u in (CONTROLE_1, CONTROLE_2)])
    assert sorted(sub._pontes) == [CONTROLE_1], "o ar voltou e a ponte não subiu"
    assert "já tem 1 controle com som" in str(sub.por_que_sem_ponte(CONTROLE_2)), (
        "o adaptador cheio perdeu a frase")


def test_quem_espera_vaga_nao_acorda_a_volta_e_a_resposta_acorda(
    som: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub, _ = som
    monkeypatch.setattr(
        af, "sinks_que_tocam", lambda nomes: {n for n in nomes if n == af.nome_do_sink(CONTROLE_3)}
    )
    sub._no_radio = frozenset({CONTROLE_3})
    sub._o_que_a_volta_viu = sub._o_que_a_mesa_do_som_diz()
    sub._esperando_vaga = frozenset({(CONTROLE_3, "som")})
    assert sub._a_mesa_do_som_mudou() is False
    assert sub._volta_pedida is False
    sub._esquecer_a_espera(CONTROLE_3)
    assert sub._volta_pedida is True and sub._acordar.is_set()


def test_a_ponte_que_terminou_sozinha_sai_e_a_sob_demanda_religa(som: Any) -> None:
    sub, _ = som
    sub._casar_as_pontes([_Controle(CONTROLE_1)])
    primeira = sub._pontes[CONTROLE_1]
    primeira.terminou_sozinha = lambda: True  # type: ignore[method-assign]
    primeira.vaga.soltar(af.MOTIVO_FILA_PARADA)
    sub._casar_as_pontes([_Controle(CONTROLE_1)])
    assert sub._pontes[CONTROLE_1] is not primeira, (
        "a ponte morta ficou no lugar e a ponte sob demanda não religou"
    )


@pytest.mark.asyncio
async def test_o_ipc_ligar_aqui_responde_pelo_governador() -> None:
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

    relogio, registro = _Relogio(), _Diario()
    onde = {CONTROLE_1: ADAPTADOR_A, CONTROLE_2: ADAPTADOR_A, CONTROLE_3: ADAPTADOR_A}
    governador = _dois_adaptadores_de_pe(relogio, registro, onde)
    for uniq in (CONTROLE_1, CONTROLE_2):
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
    assert isinstance(governador.pedir_vaga(CONTROLE_3, "som"), gov.Recusa)

    class _Handlers(IpcHandlersMixin):
        def __init__(self, alvo: Any) -> None:
            self.daemon = alvo

    handlers = _Handlers(
        SimpleNamespace(_alto_falante_subsystem=SimpleNamespace(governador=governador))
    )
    resposta = await handlers._handle_radio_ponte_ligar_aqui({"uniq": CONTROLE_3})
    assert resposta == {"status": "ok", "uniq": CONTROLE_3}
    vaga = governador.pedir_vaga(CONTROLE_3, "som")
    assert isinstance(vaga, gov.Vaga), "a resposta «Ligar aqui» veio e a ponte seguiu recusada"
    assert vaga.alem_do_limite is True and vaga.por_escolha_do_usuario is True

    with pytest.raises(ValueError):
        await handlers._handle_radio_ponte_ligar_aqui({})
    sem = _Handlers(SimpleNamespace(_alto_falante_subsystem=None))
    assert (await sem._handle_radio_ponte_ligar_aqui({"uniq": CONTROLE_3}))["status"] == (
        "sem_governador"
    )


def test_o_start_liga_o_aviso_e_o_ligar_aqui_acaba_a_espera(
    som: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub, _ = som
    governador = sub.governador
    sub.governador = None
    sub._governador_injetado = governador
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_loop", lambda self: None)

    class _Ctx:
        controller = None
        store = None

    try:
        asyncio.run(sub.start(_Ctx()))
        assert sub.governador is governador

        sub._casar_as_pontes([_Controle(u) for u in (CONTROLE_1, CONTROLE_2, CONTROLE_3)])
        assert sub._esperando_vaga == frozenset({(CONTROLE_3, "som")})
        assert governador.ligar_aqui(CONTROLE_3.replace(":", "").upper()) is True
        assert sub._esperando_vaga == frozenset(), "a resposta veio e o controle seguiu esperando"
        sub._casar_as_pontes([_Controle(u) for u in (CONTROLE_1, CONTROLE_2, CONTROLE_3)])
        assert sorted(sub._pontes) == [CONTROLE_1, CONTROLE_2, CONTROLE_3]
        assert sub._pontes[CONTROLE_3].vaga.alem_do_limite is True
    finally:
        asyncio.run(sub.stop())


def test_a_ponte_que_nao_subiu_devolve_a_vaga_ao_descer(monkeypatch: pytest.MonkeyPatch) -> None:
    relogio, registro = _Relogio(), _Diario()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        adaptador_de=lambda _u: ADAPTADOR_A, registrar=registro, relogio=relogio
    )
    vaga = governador.pedir_vaga(CONTROLE_1, "som")
    assert isinstance(vaga, gov.Vaga)
    monkeypatch.setattr(af, "a_ponte_do_radio_pode_subir", lambda: (False, "sem opus"))
    ponte = af.PonteDeSomPorRadio(
        uniq=CONTROLE_1, abrir_hidraw=lambda: None, fonte_de_pcm=lambda n: b"", vaga=vaga
    )
    assert ponte.subir() is False
    ponte.descer()
    assert vaga.solta is True, "a ponte que nunca subiu segurou a vaga"
    assert governador.publicar() == {}, "o adaptador seguiu com uma vaga de ninguém"
    assert registro.de(diario.PONTE_DESCEU) == [], "desceu no diário o que nunca subiu"


def test_sem_fonte_o_subsystem_devolve_a_vaga(som: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    sub, _ = som
    fonte_de_verdade = af.fonte_do_monitor_do_no

    def _sem_fonte_no_3(no: str, **kw: Any) -> tuple[Any, Any, str]:
        if no == af.nome_do_sink(CONTROLE_3):
            return None, None, "o gravador não subiu"
        return fonte_de_verdade(no, **kw)

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _sem_fonte_no_3)
    sub._casar_as_pontes([_Controle(CONTROLE_1), _Controle(CONTROLE_3)])
    assert sorted(sub._pontes) == [CONTROLE_1]
    sub._casar_as_pontes([_Controle(CONTROLE_1), _Controle(CONTROLE_2)])
    assert sorted(sub._pontes) == [CONTROLE_1, CONTROLE_2], (
        "a vaga do controle sem fonte ficou presa e o segundo ouviu «cheio»"
    )
    assert sub._esperando_vaga == frozenset()


def _tres_pontes_num_adaptador_que_escoa_duas(
    tipos: tuple[str, str, str], janelas: int = 40,
) -> tuple[list[gov.Vaga], list[dict[str, tuple[bool, bool]]]]:
    relogio, registro = _Relogio(), _Diario()
    medidor = _AdaptadorQueEscoaDuas()
    governador = gov.GovernadorDoRadio(
        n_max=2, medidor=medidor, adaptador_de=lambda _u: ADAPTADOR_A,
        registrar=registro, relogio=relogio,
    )
    governador.tique()
    vagas = []
    for uniq, tipo in zip((CONTROLE_1, CONTROLE_2, CONTROLE_3), tipos, strict=True):
        vaga = governador.pedir_vaga(uniq, tipo)
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
        vagas.append(vaga)
    vistas: list[dict[str, tuple[bool, bool]]] = []
    for _ in range(janelas):
        escritas = 0
        for vaga in vagas:
            if not vaga.cedendo:
                por_ponte = 12 if vaga.no_degrau else 23
                for _ in range(por_ponte):
                    vaga.contar_escrita()
                escritas += por_ponte
        medidor.janela(escritas)
        relogio.agora += gov.PERIODO_S
        governador.tique()
        vistas.append({v.uniq: (v.cedendo, v.no_degrau) for v in vagas})
    return vagas, vistas


_TIPOS = (gov.TIPO_SOM, gov.TIPO_VIBRACAO, gov.TIPO_VIBRACAO)


def test_com_o_degrau_desligado_quem_nao_cabe_cede_inteiro() -> None:
    assert radio_da_mesa.DEGRAU_DO_MEIO_LIGADO is False
    _vagas, vistas = _tres_pontes_num_adaptador_que_escoa_duas(_TIPOS)
    assert any(c for janela in vistas for c, _d in janela.values()), "ninguém cedeu"
    assert not any(d for janela in vistas for _c, d in janela.values()), (
        "uma ponte ficou no degrau com o interruptor desligado")


def test_com_o_degrau_ligado_a_vibracao_cede_a_taxa_antes_do_corte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(radio_da_mesa, "DEGRAU_DO_MEIO_LIGADO", True)
    vagas, vistas = _tres_pontes_num_adaptador_que_escoa_duas(_TIPOS)
    por_uniq = {v.uniq: v.tipo for v in vagas}
    no_degrau = {u for janela in vistas for u, (_c, d) in janela.items() if d}
    cederam = {u for janela in vistas for u, (c, _d) in janela.items() if c}
    assert no_degrau, "nenhuma ponte de vibração ficou no degrau"
    assert all(por_uniq[u] == gov.TIPO_VIBRACAO for u in no_degrau), no_degrau
    assert all(por_uniq[u] == gov.TIPO_SOM for u in cederam), (
        f"ponte de vibração cedeu inteira com o degrau ligado: {cederam}")
    for janela in vistas:
        assert not any(c and d for c, d in janela.values()), "no degrau E calada na mesma vez"


@pytest.mark.parametrize("tipos", [
    (gov.TIPO_VIBRACAO, gov.TIPO_SOM, gov.TIPO_VIBRACAO),
    (gov.TIPO_VIBRACAO, gov.TIPO_VIBRACAO, gov.TIPO_SOM),
])
def test_o_degrau_e_pelo_tipo_da_ponte_e_nunca_pela_ordem_de_chegada(
    monkeypatch: pytest.MonkeyPatch, tipos: tuple[str, str, str],
) -> None:
    monkeypatch.setattr(radio_da_mesa, "DEGRAU_DO_MEIO_LIGADO", True)
    vagas, vistas = _tres_pontes_num_adaptador_que_escoa_duas(tipos)
    por_uniq = {v.uniq: v.tipo for v in vagas}
    no_degrau = {u for janela in vistas for u, (_c, d) in janela.items() if d}
    assert no_degrau
    assert {por_uniq[u] for u in no_degrau} == {gov.TIPO_VIBRACAO}


_AMOSTRAS_C4 = Path(__file__).resolve().parents[1] / "fixtures" / "a_ponte_em_fatias_no_ar"
_JANELAS_POR_LINHA = 8
_CONTROLES_DO_A = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(0x11, 0x15))
_CONTROLES_DO_B = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(0x21, 0x25))


def _linhas_da_amostra(nome: str) -> list[dict[str, Any]]:
    import json

    texto = (_AMOSTRAS_C4 / nome).read_text(encoding="utf-8")
    return [json.loads(linha) for linha in texto.splitlines() if linha.strip()]


class _MedidorDasAmostras:

    def __init__(self, formacoes: dict[str, tuple[str, ...]]) -> None:
        self.formacoes = dict(formacoes)
        self.linha: dict[str, dict[str, Any] | None] = dict.fromkeys(formacoes)

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        saida = {}
        for hci, (endereco, controles) in enumerate(self.formacoes.items()):
            linha = self.linha.get(endereco)
            enlaces = tuple(
                ar.Enlace(handle=10 + i, endereco=c, tipo=ar.TIPO_ACL, saida=True, estado=1,
                          link_mode=0)
                for i, c in enumerate(controles))
            saida[endereco] = ar.ArDoAdaptador(
                hci=hci, endereco=endereco,
                entrada_por_s=None if linha is None else linha["acl_rx_por_s"],
                saida_por_s=None if linha is None else linha["acl_tx_por_s"],
                janela_s=gov.PERIODO_S, conexoes=enlaces)
        return saida


def _quem_escreve(linha: dict[str, Any]) -> int:
    if linha.get("valida", True):
        return round(float(linha["pontes_de_pe"] or 0))
    return round(float(linha["acl_tx_por_s"] or 0.0) / radio_da_mesa.HZ_DA_PONTE)


class _MesaDasAmostras:

    def __init__(self, formacoes: dict[str, tuple[str, ...]], *,
                 tipos: tuple[str, ...] = ("som", "vibracao", "som", "vibracao")) -> None:
        self.relogio, self.registro = _Relogio(), _Diario()
        self.medidor = _MedidorDasAmostras(formacoes)
        onde = {c: e for e, cs in formacoes.items() for c in cs}
        self.governador = gov.GovernadorDoRadio(
            medidor=self.medidor, adaptador_de=lambda uniq: onde.get(uniq, ""),
            registrar=self.registro, relogio=self.relogio)
        self.tipos = tipos
        self.vagas: dict[str, list[gov.Vaga]] = {e: [] for e in formacoes}
        self.caidas: list[str] = []
        self.governador.tique()

    def _vagas_para(self, endereco: str, quantas: int) -> list[gov.Vaga]:
        vagas = self.vagas[endereco]
        controles = self.medidor.formacoes[endereco]
        while len(vagas) < quantas:
            uniq = controles[len(vagas)]
            vaga = self.governador.pedir_vaga(uniq, self.tipos[len(vagas) % len(self.tipos)])
            if not isinstance(vaga, gov.Vaga):
                assert self.governador.ligar_aqui(uniq)
                vaga = self.governador.pedir_vaga(uniq, self.tipos[len(vagas)])
            assert isinstance(vaga, gov.Vaga), vaga
            vaga.subiu()
            vagas.append(vaga)
        return vagas

    def tocar(self, linhas: dict[str, dict[str, Any] | None], janelas: int = _JANELAS_POR_LINHA,
              ) -> None:
        for _ in range(janelas):
            for endereco, linha in linhas.items():
                self.medidor.linha[endereco] = linha
                if linha is None:
                    continue
                de_pe = round(float(linha["pontes_de_pe"] or 0))
                vagas = self._vagas_para(endereco, de_pe)
                escrevem = _quem_escreve(linha)
                for i, vaga in enumerate(vagas):
                    if i < escrevem and not vaga.cedendo:
                        for _ in range(23):
                            vaga.contar_escrita()
                        if i == 0:
                            vaga.contar_escrita()
            self.relogio.agora += gov.PERIODO_S
            self.governador.tique()
            self.caidas += [v.uniq for vs in self.vagas.values() for v in vs if v.derrubar]

    def publicado(self, endereco: str) -> dict[str, Any]:
        publicado: dict[str, Any] | None = self.governador.publicar().get(endereco)
        if publicado is None:
            return {"n_max": self.governador.tetos()[endereco], "medida": None}
        return publicado


def _a_base(mesa: _MesaDasAmostras, endereco: str, ate_pontes: int = 3) -> None:
    for linha in _linhas_da_amostra("c4-base-0212.jsonl"):
        if linha["pontes"] <= ate_pontes:
            mesa.tocar({endereco: linha})


def test_a_base_baixa_o_teto_para_dois_e_ninguem_cai() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A)
    publicado = mesa.publicado(ADAPTADOR_A)
    assert publicado["n_max"] == 2, publicado
    assert publicado["medida"]["teto_corrigido"] == 2
    vagas = mesa.vagas[ADAPTADOR_A]
    assert [v.alem_do_limite for v in vagas] == [False, False, True]
    assert not mesa.caidas, "o teto medido derrubou ponte"


def test_a_janela_invalida_da_base_nao_entra_como_quatro_pontes() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A, ate_pontes=4)
    medida = mesa.publicado(ADAPTADOR_A)["medida"]
    assert medida["pontes_escrevendo"] == 3, medida
    assert mesa.publicado(ADAPTADOR_A)["n_max"] == 2
    assert not mesa.caidas


def test_a_de_2_4_ghz_fica_em_quatro_e_o_custo_segue_a_medida() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A: _CONTROLES_DO_A})
    linhas = _linhas_da_amostra("c4-wifi24-0212.jsonl")
    medidas: dict[int, dict[str, Any]] = {}
    for linha in linhas[:5]:
        mesa.tocar({ADAPTADOR_A: linha})
        publicado = mesa.publicado(ADAPTADOR_A)
        assert publicado["n_max"] == 4, (linha["pontes"], publicado)
        if linha["pontes"]:
            medidas[linha["pontes"]] = publicado["medida"]
    livre = linhas[0]["acl_rx_por_s"]
    for pontes, escreveram in ((3, 3), (4, 3)):
        agora = linhas[pontes]["acl_rx_por_s"]
        assert medidas[pontes]["pontes_escrevendo"] == escreveram, medidas[pontes]
        esperado = radio_da_mesa.custo_por_ponte(livre, agora, escreveram)
        assert medidas[pontes]["custo_por_ponte"] == pytest.approx(esperado, abs=0.1)
    assert medidas[3]["custo_por_ponte"] == pytest.approx(187, rel=0.03)
    assert all(abs(m["custo_por_ponte"] - radio_da_mesa.CUSTO_DA_PONTE_FATIAS_S) > 15
               for m in medidas.values())
    assert not mesa.caidas


def test_uma_janela_ruim_no_meio_de_boas_nao_muda_o_teto() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A: _CONTROLES_DO_A})
    linhas = _linhas_da_amostra("c4-wifi24-0212.jsonl")
    tres = next(li for li in linhas if li["pontes"] == 3)
    for linha in linhas:
        if linha["pontes"] < 3:
            mesa.tocar({ADAPTADOR_A: linha})
    ruim = dict(tres, acl_rx_por_s=400.0)
    for _ in range(3):
        mesa.tocar({ADAPTADOR_A: tres}, janelas=3)
        mesa.tocar({ADAPTADOR_A: ruim}, janelas=1)
    assert mesa.publicado(ADAPTADOR_A)["n_max"] == 4


@pytest.mark.parametrize("tipos", [
    ("som", "vibracao", "som", "vibracao"), ("vibracao", "vibracao", "som", "som")])
@pytest.mark.parametrize("a_base_primeiro", [True, False])
def test_dois_adaptadores_cada_um_com_o_seu_teto(
    tipos: tuple[str, ...], a_base_primeiro: bool,
) -> None:
    mesa = _MesaDasAmostras(
        {ADAPTADOR_A: _CONTROLES_DO_A, ADAPTADOR_B: _CONTROLES_DO_B}, tipos=tipos)
    base = [li for li in _linhas_da_amostra("c4-base-0212.jsonl") if li["pontes"] <= 3]
    wifi = _linhas_da_amostra("c4-wifi24-0212.jsonl")[:5]
    for i in range(max(len(base), len(wifi))):
        linha_a = base[i] if i < len(base) else base[-1]
        linha_b = wifi[i] if i < len(wifi) else wifi[-1]
        ordem = ({ADAPTADOR_A: linha_a, ADAPTADOR_B: linha_b} if a_base_primeiro
                 else {ADAPTADOR_B: linha_b, ADAPTADOR_A: linha_a})
        mesa.tocar(ordem)
    assert mesa.publicado(ADAPTADOR_A)["n_max"] == 2
    assert mesa.publicado(ADAPTADOR_B)["n_max"] == 4
    assert mesa.governador.tetos() == {ADAPTADOR_A: 2, ADAPTADOR_B: 4}
    assert not mesa.caidas


def test_o_controle_que_sai_devolve_a_previsao() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A)
    assert mesa.publicado(ADAPTADOR_A)["n_max"] == 2
    mesa.medidor.formacoes[ADAPTADOR_A] = _CONTROLES_DO_A[:3]
    mesa.tocar({ADAPTADOR_A: None}, janelas=1)
    mesa.medidor.linha[ADAPTADOR_A] = {"acl_rx_por_s": 540.0, "acl_tx_por_s": 0.0,
                                       "pontes_de_pe": 0}
    mesa.relogio.agora += gov.PERIODO_S
    mesa.governador.tique()
    assert mesa.publicado(ADAPTADOR_A)["medida"]["teto_corrigido"] is None
    assert mesa.publicado(ADAPTADOR_A)["n_max"] > 2


def test_o_prazo_vencido_devolve_a_previsao() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A)
    assert mesa.publicado(ADAPTADOR_A)["n_max"] == 2
    mesa.relogio.agora += radio_da_mesa.VALIDADE_DA_CORRECAO_DO_TETO_S + 1.0
    assert mesa.publicado(ADAPTADOR_A)["n_max"] == 4


def test_o_prazo_que_vence_na_leitura_tira_a_marca_na_janela_seguinte() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A)
    vagas = mesa.vagas[ADAPTADOR_A]
    assert [v.alem_do_limite for v in vagas] == [False, False, True]
    mesa.relogio.agora += radio_da_mesa.VALIDADE_DA_CORRECAO_DO_TETO_S + 1.0
    assert mesa.publicado(ADAPTADOR_A)["n_max"] == 4
    tres = next(li for li in _linhas_da_amostra("c4-base-0212.jsonl") if li["pontes"] == 3)
    mesa.tocar({ADAPTADOR_A: tres}, janelas=1)
    assert mesa.publicado(ADAPTADOR_A)["n_max"] == 4
    assert [v.alem_do_limite for v in vagas] == [False, False, False]
    assert not mesa.caidas


def test_a_entrada_de_volta_ao_piso_com_as_mesmas_pontes_devolve_a_previsao() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A)
    vagas = mesa.vagas[ADAPTADOR_A]
    assert mesa.publicado(ADAPTADOR_A)["n_max"] == 2
    tres = next(li for li in _linhas_da_amostra("c4-wifi24-0212.jsonl") if li["pontes"] == 3)
    mesa.tocar({ADAPTADOR_A: tres})
    assert mesa.publicado(ADAPTADOR_A)["medida"]["teto_corrigido"] is None
    assert mesa.publicado(ADAPTADOR_A)["n_max"] == 4
    assert [v.alem_do_limite for v in vagas] == [False, False, False]
    assert not mesa.caidas


def test_o_servico_que_acabou_de_subir_responde_a_previsao_e_nao_derruba() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A: _CONTROLES_DO_A})
    publicado = mesa.governador.publicar()
    assert publicado == {} or publicado[ADAPTADOR_A]["n_max"] == 4
    previsao = radio_da_mesa.n_max_do_adaptador(4)
    assert mesa.governador.tetos() == {ADAPTADOR_A: previsao} and previsao == 4
    assert not mesa.caidas


def test_o_orcamento_publica_o_n_max_do_governador_com_e_sem_medida() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A: _CONTROLES_DO_A})
    controles = [{"uniq": c, "transport": "bt", "adaptador": ADAPTADOR_A, "connected": True}
                 for c in _CONTROLES_DO_A]
    sem = radio_da_mesa.orcamento_por_adaptador(controles, n_max_medido=mesa.governador.tetos())
    assert sem[ADAPTADOR_A].n_max == mesa.publicado(ADAPTADOR_A)["n_max"] == 4
    _a_base(mesa, ADAPTADOR_A)
    com = radio_da_mesa.orcamento_por_adaptador(controles, n_max_medido=mesa.governador.tetos())
    assert com[ADAPTADOR_A].n_max == mesa.publicado(ADAPTADOR_A)["n_max"] == 2
