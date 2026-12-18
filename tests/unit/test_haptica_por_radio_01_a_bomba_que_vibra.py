from __future__ import annotations

import struct

import pytest

from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations.haptica_bt import ConversorDeHaptica

_CABECA_MEDIDA = bytes.fromhex("32 10 91 07 fe 00 00 00 00 ff 01 92 40".replace(" ", ""))


def _pcm(quadros: int, *, canal: int, amplitude: int = 20000) -> bytes:
    dados = bytearray()
    for n in range(quadros):
        for c in range(4):
            v = amplitude if (c == canal and (n // 240) % 2 == 0) else 0
            dados += struct.pack("<h", v)
    return bytes(dados)


def _fonte_de(dados: bytes):
    estado = {"i": 0}

    def ler(quantos: int) -> bytes:
        i = estado["i"]
        pedaco = dados[i : i + quantos]
        estado["i"] = i + len(pedaco)
        return pedaco

    return ler


def _escritor_para(escritas: list[bytes]):
    def escrever(report: bytes) -> int:
        escritas.append(report)
        return len(report)

    return escrever


def _bomba(dados: bytes, *, fonte_do_som: bytes | None = None, **kw):
    escritas: list[bytes] = []
    bomba = af.BombaDeSomPeloRadio(
        fonte=bytes if fonte_do_som is None else _fonte_de(fonte_do_som),
        fonte_haptica=_fonte_de(dados),
        escritor=_escritor_para(escritas),
        seco=False,
        **kw,
    )
    return bomba, escritas


def _so_a_haptica(bloco: bytes, *, contador: int = 1, seq: int = 1) -> bytes:
    return af.montar_relatorio_combinado(
        seq=seq,
        controle=af.controle_de_audio_035(contador_de_quadros=contador),
        common=bytes(af.COMMON_LEN),
        haptico=bloco,
    )


def test_o_report_da_haptica_leva_os_blocos_que_vibraram_na_mao() -> None:
    report = _so_a_haptica(bytes(range(64)))
    assert len(report) == af.TAMANHO_DO_DEGRAU[0x33]
    assert report[:2] == bytes((0x33, 0x10))
    assert report[2:11] == _CABECA_MEDIDA[2:11], "o 0x11 é o mesmo que vibrou no 0x32"
    assert report[11:13] == bytes((0x90, 63)), "o 0x10 vai em todo quadro"
    assert report[76:78] == bytes((0x92, 0x40)), "a háptica, SIMPLES — não a dobrada 0xD2"
    assert report[78:142] == bytes(range(64)), "o bloco vai em [78..141]"
    assert report[142:-4] == bytes(len(report) - 142 - 4), "sem som, o resto fica zerado"


def test_o_crc_e_o_do_produto_e_fecha() -> None:
    report = _so_a_haptica(bytes(64), contador=9, seq=3)
    esperado = af.bt_crc32(report[:-4], seed=af.BT_CRC_SEED)
    assert report[-4:] == esperado.to_bytes(4, "little")


def test_sem_o_0x10_a_bomba_nao_monta() -> None:
    bomba, _ = _bomba(_pcm(512, canal=2))
    report = bomba.um_report() or b""
    assert report[11] == 0x90, "a bomba montou o quadro sem o 0x10"
    assert report[76] == 0x92


def test_um_report_por_bloco_e_a_fonte_e_o_relogio() -> None:
    bomba, _ = _bomba(_pcm(512 * 3, canal=2))
    for _ in range(3):
        assert bomba.um_report() is not None
    assert bomba.um_report() is None, "a fonte secou: o laço para sem exceção"
    assert bomba.contagem.blocos_hapticos == 3


def test_o_pico_e_os_mudos_separam_o_jogo_quieto_da_ponte_morta() -> None:
    bomba, _ = _bomba(_pcm(512 * 2, canal=2) + bytes(512 * 2 * 8))
    while bomba.um_report() is not None:
        pass
    assert bomba.contagem.blocos_hapticos == 4
    assert bomba.contagem.hapticos_mudos == 2, "os dois últimos são silêncio"
    assert bomba.contagem.pico_haptico > 60


def test_a_voz_do_jogo_nao_vai_para_os_motores() -> None:
    bomba, _ = _bomba(_pcm(512 * 2, canal=0) + _pcm(512 * 2, canal=1))
    while bomba.um_report() is not None:
        pass
    assert bomba.contagem.blocos_hapticos == 4
    assert bomba.contagem.hapticos_mudos == 4


def test_a_sequencia_anda_e_o_contador_de_quadros_tambem() -> None:
    bomba, escritas = _bomba(_pcm(512 * 3, canal=3))
    while True:
        r = bomba.um_report()
        if r is None:
            break
        bomba.escrever(r)
    assert [e[1] >> 4 for e in escritas] == [0, 1, 2]
    assert [e[10] for e in escritas] == [0, 1, 2]


def test_o_microfone_e_perguntado_a_cada_report() -> None:
    respostas = iter([True, False, True])
    bomba, escritas = _bomba(_pcm(512 * 3, canal=2), com_microfone=lambda: next(respostas))
    while True:
        r = bomba.um_report()
        if r is None:
            break
        bomba.escrever(r)
    assert [e[4] for e in escritas] == [af.ENABLES_COM_MIC, af.ENABLES_SEM_MIC,
                                        af.ENABLES_COM_MIC]


def test_seca_a_bomba_nao_escreve_um_byte() -> None:
    escritas: list[bytes] = []
    bomba = af.BombaDeSomPeloRadio(
        fonte=bytes,
        fonte_haptica=_fonte_de(_pcm(512, canal=2)),
        escritor=_escritor_para(escritas),
        seco=True,
    )
    assert bomba.escrever(bomba.um_report() or b"") is True
    assert escritas == []
    assert bomba.contagem.escritas_aceitas_pelo_kernel == 0


def test_sem_fonte_de_haptica_a_bomba_de_som_segue_como_antes() -> None:
    bomba = af.BombaDeSomPeloRadio(fonte=lambda _n: b"")
    assert bomba.fonte_haptica is None
    assert bomba.um_report() is None
    assert bomba.bytes_de_pcm_por_report == af.BYTES_DE_PCM_POR_QUADRO


def test_o_intervalo_e_o_medido_do_radio() -> None:
    bomba, _ = _bomba(b"")
    assert bomba.intervalo_de_envio_s == pytest.approx(512 / 48000)
    assert af.QUADROS_POR_BLOCO_HAPTICO * 2 * af.CANAIS_DA_HAPTICA == 4096


def test_o_conversor_e_preguicoso() -> None:
    bomba, _ = _bomba(_pcm(512, canal=2))
    assert bomba._conversor is None
    bomba.um_report()
    assert isinstance(bomba._conversor, ConversorDeHaptica)


def _com_os_dois(som: bytes, haptica: int) -> list[bytes]:
    bomba, _ = _bomba(_pcm(len(som) // 4, canal=2, amplitude=haptica), fonte_do_som=som,
                      so_com_sinal=True)
    saidas: list[bytes] = []
    while (report := bomba.um_report()) is not None:
        if report:
            saidas.append(report)
    return saidas


def _som(quadros: int, valor: int) -> bytes:
    return valor.to_bytes(2, "little", signed=True) * (2 * quadros)


def test_o_som_que_ninguem_ouve_nao_ocupa_o_radio_e_a_vibracao_segue() -> None:
    saidas = _com_os_dois(_som(512 * 20, af.PICO_INAUDIVEL - 1), 9000)
    assert len(saidas) >= 15
    assert {(r[0], len(r)) for r in saidas} == {(0x33, 206)}


def test_o_som_audivel_vai_com_a_vibracao_no_relatorio_inteiro() -> None:
    saidas = _com_os_dois(_som(512 * 20, -af.PICO_INAUDIVEL), 9000)
    assert len(saidas) >= 15
    assert {(r[0], len(r)) for r in saidas} == {(0x36, 398)}


def test_o_fim_do_som_toca_inteiro_antes_de_o_radio_calar() -> None:
    cauda = af.QUADROS_DA_CAUDA_DO_SOM
    saidas = _com_os_dois(_som(480 * 2, 4000) + _som(480 * (cauda + 20), 1), 0)
    com_som = [r for r in saidas if r[0] >= 0x35]
    assert cauda <= len(com_som) <= cauda + 4


class _CodificadorQueMarca:
    def codificar(self, pcm: bytes) -> bytes:
        return bytes((1 if any(pcm) else 0,)) * af.BYTES_POR_QUADRO_OPUS


_SOM_MARCADO = bytes((1,)) * af.BYTES_POR_QUADRO_OPUS


def _volta_do_som(calados: int, *, antes: int = 2, haptica: int | None = None):
    quadros = antes + af.QUADROS_DA_CAUDA_DO_SOM + calados + 2
    som = (
        _som(480 * antes, 4000)
        + _som(480 * (af.QUADROS_DA_CAUDA_DO_SOM + calados), 0)
        + _som(480 * 2, 4000)
    )
    escritas: list[bytes] = []
    bomba = af.BombaDeSomPeloRadio(
        fonte=_fonte_de(som),
        fonte_haptica=(
            None if haptica is None
            else _fonte_de(_pcm(512 * quadros, canal=2, amplitude=haptica))
        ),
        escritor=_escritor_para(escritas),
        seco=False,
        so_com_sinal=True,
        codificador=_CodificadorQueMarca(),
    )
    while (report := bomba.um_report()) is not None:
        if report:
            bomba.escrever(report)
    return escritas, bomba.contagem


@pytest.mark.parametrize(
    ("calados", "repostos"),
    [
        (1, 1),
        (5, 5),
        (af.QUADROS_GUARDADOS_PELO_CONTROLE, af.QUADROS_GUARDADOS_PELO_CONTROLE),
        (af.QUADROS_GUARDADOS_PELO_CONTROLE + 1, 0),
        (200, 0),
    ],
)
def test_a_pausa_curta_volta_com_o_silencio_que_o_radio_calou(
    calados: int, repostos: int
) -> None:
    escritas, contagem = _volta_do_som(calados)
    cauda = af.QUADROS_DA_CAUDA_DO_SOM
    assert [_SOM_MARCADO in r for r in escritas] == (
        [True] * 2 + [False] * (cauda + repostos) + [True] * 2
    ), "o silêncio calado numa pausa curta volta antes do som, na conta certa"
    assert contagem.quadros_repostos == repostos
    assert contagem.reports_calados == calados, "a pausa segue calada enquanto dura"
    assert [r[1] >> 4 for r in escritas] == [n & 0x0F for n in range(len(escritas))]


def test_o_som_que_ainda_nao_tocou_nao_repoe_silencio() -> None:
    escritas, contagem = _volta_do_som(5, antes=0)
    assert [_SOM_MARCADO in r for r in escritas] == [True] * 2
    assert contagem.quadros_repostos == 0


def test_a_pausa_curta_com_a_vibracao_no_ar_repoe_so_o_som() -> None:
    escritas, contagem = _volta_do_som(5, haptica=9000)
    cauda = af.QUADROS_DA_CAUDA_DO_SOM
    assert [r[0] for r in escritas] == (
        [0x36] * (2 + cauda) + [0x33] * 5 + [af.MENOR_DEGRAU_DO_SOM] * 5 + [0x36] * 2
    ), "a vibração segue no ritmo dela e o silêncio reposto vai sem bloco de háptica"
    assert contagem.quadros_repostos == 5


def test_a_vibracao_que_ninguem_sente_nao_ocupa_o_radio() -> None:
    um_passo = 32768 // 127
    assert _com_os_dois(_som(512 * 20, 0), um_passo) == []
    assert len(_com_os_dois(_som(512 * 20, 0), um_passo * 3)) >= 15
