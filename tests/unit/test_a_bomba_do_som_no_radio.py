from __future__ import annotations

import math
import os
import struct
import threading
import time
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import alto_falante_bt as af


def _pcm(quantos: int) -> bytes:
    amostras: list[int] = []
    for i in range(quantos // 4):
        valor = int(12000 * math.sin(2 * math.pi * 440 * i / af.TAXA_DO_ENCODER))
        amostras.extend((valor, valor))
    return struct.pack(f"<{len(amostras)}h", *amostras)


def _fonte_infinita() -> Any:
    def _ler(quantos: int) -> bytes:
        return _pcm(quantos)

    return _ler


def _relogio(passo: float = 0.01) -> Any:
    estado = {"t": 0.0}

    def _agora() -> float:
        estado["t"] += passo
        return estado["t"]

    return _agora


_TAMANHO_DO_SOM = af.TAMANHO_DO_DEGRAU[0x35]


class TestOContadorDaVoltaEhOQueOFirmwareExige:
    def test_o_nibble_gira_e_da_a_volta(self) -> None:
        bomba = af.BombaDeSomPeloRadio(fonte=_fonte_infinita())
        vistos = [(bomba.um_report() or b"\x00\x00")[1] >> 4 for _ in range(20)]
        assert vistos[: af.VOLTA_DA_SEQUENCIA] == list(range(af.VOLTA_DA_SEQUENCIA))
        assert vistos[af.VOLTA_DA_SEQUENCIA :] == [0, 1, 2, 3]

    def test_o_crc_acompanha_a_sequencia(self) -> None:
        bomba = af.BombaDeSomPeloRadio(fonte=_fonte_infinita())
        primeiro = bomba.um_report() or b""
        segundo = bomba.um_report() or b""
        assert primeiro[-4:] != segundo[-4:]


class TestALeituraCurtaEhContadaNuncaEngolida:
    def test_completa_com_silencio_e_conta(self) -> None:
        pedacos = [_pcm(1000), b""]

        def _fonte(_quantos: int) -> bytes:
            return pedacos.pop(0) if pedacos else b""

        bomba = af.BombaDeSomPeloRadio(fonte=_fonte)
        report = bomba.um_report()
        assert report is not None and len(report) == _TAMANHO_DO_SOM
        assert bomba.contagem.pcm_curto == 1
        assert bomba.contagem.pcm_lido == 1000
        assert bomba.um_report() is None, "fonte seca tem de parar o laço, não travar"


class TestSecoNaoEscreveUmByte:
    def test_seco_ignora_o_escritor(self) -> None:
        def _bomba_atomica(_dados: bytes) -> int:
            raise AssertionError("o modo seco escreveu no aparelho")

        bomba = af.BombaDeSomPeloRadio(
            fonte=_fonte_infinita(), escritor=_bomba_atomica, seco=True
        )
        bomba.rodar(segundos=0.05, agora=_relogio())
        assert bomba.contagem.escritas_aceitas_pelo_kernel == 0
        assert bomba.contagem.reports_montados > 0, "seca a bomba ainda faz a conta inteira"

    def test_molhado_sem_escritor_continua_seco(self) -> None:
        bomba = af.BombaDeSomPeloRadio(
            fonte=_fonte_infinita(), escritor=None, seco=False
        )
        assert bomba.seco is True
        bomba.rodar(segundos=0.05, agora=_relogio())
        assert bomba.contagem.escritas_aceitas_pelo_kernel == 0


class TestAEscritaRecusadaEhContadaNaoEhCrash:
    def test_conta_aceitas_e_recusadas(self) -> None:
        chamadas = {"n": 0}

        def _escritor(dados: bytes) -> int:
            chamadas["n"] += 1
            if chamadas["n"] > 2:
                raise OSError(22, "Invalid argument")
            return len(dados)

        bomba = af.BombaDeSomPeloRadio(
            fonte=_fonte_infinita(), escritor=_escritor, seco=False
        )
        contagem = bomba.rodar(segundos=1.0, agora=_relogio())
        assert contagem.escritas_aceitas_pelo_kernel == 2
        assert contagem.escritas_recusadas == 1
        assert contagem.bytes_escritos == 2 * _TAMANHO_DO_SOM


class TestONomeDoNumeroEhARessalva:
    def test_o_relatorio_diz_que_o_kernel_nao_e_o_firmware(self) -> None:
        linhas = "\n".join(af.ContagemDaBomba().linhas())
        assert "ACEITAS PELO KERNEL" in linhas
        assert "NÃO é 'o firmware obedeceu'" in linhas
        assert "Quem mede som é a orelha" in linhas

    def test_o_campo_se_chama_pelo_que_ele_mede(self) -> None:
        assert hasattr(af.ContagemDaBomba(), "escritas_aceitas_pelo_kernel")
        assert not hasattr(af.ContagemDaBomba(), "reports_entregues")


class TestAFonteLeAteCompletar:
    def test_junta_os_pedacos(self) -> None:
        leitura, escrita = os.pipe()
        dados = _pcm(af.BYTES_DE_PCM_POR_QUADRO)
        metade = len(dados) // 2
        pronto = threading.Event()

        def _gotejar() -> None:
            os.write(escrita, dados[:metade])
            pronto.set()
            time.sleep(0.05)
            os.write(escrita, dados[metade:])
            os.close(escrita)

        goteira = threading.Thread(target=_gotejar, daemon=True)
        goteira.start()
        try:
            pronto.wait(timeout=2.0)
            assert len(af.fonte_de_arquivo(leitura)(len(dados))) == len(dados)
        finally:
            goteira.join(timeout=2.0)
            os.close(leitura)

    def test_fonte_seca_devolve_vazio(self) -> None:
        leitura, escrita = os.pipe()
        os.close(escrita)
        try:
            assert af.fonte_de_arquivo(leitura)(1920) == b""
        finally:
            os.close(leitura)


class TestOGravadorNaoCaiNaFontePadrao:
    def test_fonte_vazia_nao_gera_comando(self) -> None:
        assert af.argv_do_gravador("") == []

    def test_a_fonte_vai_como_argumento_proprio(self) -> None:
        argv = af.argv_do_gravador("hefesto_som_0000ab")
        if not argv:
            pytest.skip("nem pw-record nem parec nesta máquina")
        assert any("hefesto_som_0000ab" in a for a in argv)
        assert all(" " not in a or a.startswith("--") for a in argv), (
            "nada de shell=True: o nome vai inteiro, num argumento só"
        )


    @pytest.mark.parametrize("pipewire", [True, False])
    def test_o_gravador_da_ponte_nunca_troca_a_fonte_que_sumiu_pela_saida_padrao(
        self, monkeypatch: pytest.MonkeyPatch, pipewire: bool
    ) -> None:
        monkeypatch.setattr(af.shutil, "which", lambda nome: f"/usr/bin/{nome}")
        monkeypatch.setattr(af, "o_servidor_e_o_pipewire", lambda: pipewire)
        monkeypatch.setattr(af, "serial_do_no", lambda _no: 41)
        pedidos: list[list[str]] = []

        def _lancar(argv: list[str]) -> None:
            pedidos.append(argv)
            raise OSError("o ensaio só quer o pedido")

        af.fonte_do_monitor_do_no("hefesto_som_0000ab", uniq="aa:bb:cc:00:00:01", abrir=_lancar)
        [argv] = pedidos
        assert argv[0] == ("pw-record" if pipewire else "parec")
        pedido = " ".join(argv).replace("--property=", "").split()
        assert {"node.dont-fallback=true", "node.dont-reconnect=true"} <= set(pedido)


class TestORitmoImpedeAInundacao:
    def test_cada_quadro_tem_prazo_e_o_prazo_nao_deriva(self) -> None:
        agora = {"t": 0.0}
        sonos: list[float] = []

        def _agora() -> float:
            return agora["t"]

        def _dormir(quanto: float) -> None:
            sonos.append(round(quanto, 6))
            agora["t"] += quanto

        def _fonte(_n: int) -> bytes:
            agora["t"] += 0.004
            return b"x"

        ler = af.fonte_com_ritmo(
            _fonte, ms_por_report=10, agora=_agora, dormir=_dormir
        )
        for _ in range(5):
            ler(1)
        assert sonos == [0.006, 0.006, 0.006, 0.006], sonos

    def test_quadro_atrasado_nao_dorme(self) -> None:
        agora = {"t": 0.0}
        sonos: list[float] = []

        def _fonte(_n: int) -> bytes:
            agora["t"] += 0.050
            return b"x"

        ler = af.fonte_com_ritmo(
            _fonte,
            ms_por_report=10,
            agora=lambda: agora["t"],
            dormir=sonos.append,
        )
        for _ in range(3):
            ler(1)
        assert sonos == [], "quadro atrasado não pode dormir"


class TestABombaNaoEscolheOArranjo:
    def test_a_bomba_nao_aceita_arranjo_e_escreve_o_que_cabe(self) -> None:
        with pytest.raises(TypeError):
            af.BombaDeSomPeloRadio(  # type: ignore[call-arg]
                arranjo=af.ARRANJO_DS5DONGLE, fonte=_fonte_infinita()
            )
        report = af.BombaDeSomPeloRadio(fonte=_fonte_infinita()).um_report() or b""
        assert report[:1] == bytes((0x35,))
        assert len(report) == _TAMANHO_DO_SOM

    def test_os_dois_continuam_registrados_sem_escolha(self) -> None:
        assert {a.nome for a in af.ARRANJOS} == {"ds5dongle", "senshi"}
        for arr in af.ARRANJOS:
            assert "NÃO medido" in arr.de_onde_sei


