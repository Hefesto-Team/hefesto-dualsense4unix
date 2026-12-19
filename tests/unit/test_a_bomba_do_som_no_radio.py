from __future__ import annotations

import fcntl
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


def _tom(amplitude: float, segundos: float, taxa: int = 48000) -> bytes:
    return b"".join(
        struct.pack("<ff", *(2 * [amplitude * math.sin(2 * math.pi * 440 * i / taxa)]))
        for i in range(int(taxa * segundos))
    )


def _fonte_de_bytes(dados: bytes) -> Any:
    resto = {"dados": dados}

    def _ler(quantos: int) -> bytes:
        pedaco, resto["dados"] = resto["dados"][:quantos], resto["dados"][quantos:]
        return pedaco

    return _ler


def _tocar(flutuante: bytes) -> tuple[list[float], list[int]]:
    fonte = af.fonte_limitada(_fonte_de_bytes(flutuante), taxa=48000)
    saida = b""
    while pedaco := fonte(1920):
        saida += pedaco
    entrou = [v[0] for v in struct.iter_unpack("<f", flutuante)]
    return entrou, [v[0] for v in struct.iter_unpack("<h", saida)]


class TestOVolumeAcimaDeCemNaoCortaNoTeto:
    def test_o_gravador_do_no_grava_em_ponto_flutuante(self) -> None:
        formatos = {m for _binario, modelo in af.GRAVADORES_DO_MONITOR for m in modelo
                    if m.startswith("--format=")}
        assert formatos == {"--format=f32", "--format=float32le"}

    def test_o_que_passa_do_teto_sai_inteiro_e_mais_baixo(self) -> None:
        entrou, saiu = _tocar(_tom(2.7, 1.0))
        assert len(saiu) == len(entrou)
        firme = slice(2 * 960, None)
        no_teto = sum(1 for v in saiu[firme] if abs(v) >= 32767)
        assert no_teto < len(saiu[firme]) // 100, no_teto
        produto = sum(a * b for a, b in zip(entrou[firme], saiu[firme], strict=True))
        norma = math.sqrt(sum(a * a for a in entrou[firme]) * sum(b * b for b in saiu[firme]))
        assert produto / norma > 0.999, produto / norma
        assert max(abs(v) for v in saiu[firme]) > 30000

    def test_dentro_da_faixa_o_som_sai_como_veio(self) -> None:
        entrou, saiu = _tocar(_tom(0.8, 0.2))
        assert saiu == [round(v * 32767.0) for v in entrou]

    def test_depois_do_pico_o_ganho_volta_aos_poucos(self) -> None:
        entrou, saiu = _tocar(_tom(2.7, 0.2) + _tom(0.5, 1.0))
        logo_depois = saiu[2 * 9600: 2 * 9600 + 960]
        assert max(abs(v) for v in logo_depois) < 0.5 * 32767 * 0.6
        assert saiu[-960:] == [round(v * 32767.0) for v in entrou[-960:]]

    def test_fonte_seca_e_leitura_quebrada_nao_levantam(self) -> None:
        assert af.fonte_limitada(_fonte_de_bytes(b""), taxa=48000)(1920) == b""
        assert af.fonte_limitada(_fonte_de_bytes(_tom(0.5, 0.001) + b"\x00\x01\x02"), taxa=48000)(
            1920) == b"".join(struct.pack("<h", round(v[0] * 32767.0))
                              for v in struct.iter_unpack("<f", _tom(0.5, 0.001)))
        ruim = struct.pack("<ffff", float("nan"), float("inf"), float("-inf"), 0.25)
        assert struct.unpack("<hhhh", af.fonte_limitada(_fonte_de_bytes(ruim), taxa=48000)(8)) == (
            0, 32767, -32767, 8192)

    def test_a_fonte_do_no_ja_vem_limitada(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(af.shutil, "which", lambda nome: f"/usr/bin/{nome}")
        monkeypatch.setattr(af, "o_servidor_e_o_pipewire", lambda: True)
        monkeypatch.setattr(af, "serial_do_no", lambda _no: 41)
        monkeypatch.setattr(af, "conferir_o_alvo_do_gravador", lambda _rotulo: "hefesto_som_0000ab")
        leitura, escrita = os.pipe()
        os.write(escrita, _tom(2.7, 0.05))
        os.close(escrita)

        class _Gravador:
            stdout = os.fdopen(leitura, "rb", buffering=0)

        try:
            fonte, _proc, motivo = af.fonte_do_monitor_do_no(
                "hefesto_som_0000ab", uniq="aa:bb:cc:00:00:01", abrir=lambda _argv: _Gravador())
            assert fonte is not None, motivo
            pcm = fonte(1920)
        finally:
            _Gravador.stdout.close()
        assert len(pcm) == 1920
        assert pcm == af.fonte_limitada(
            _fonte_de_bytes(_tom(2.7, 0.05)), taxa=af.taxa_da_fonte("som"))(1920)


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


_BLOCO_DA_CAIXA = af.BYTES_POR_LEITURA_DA_CAIXA
_SOM_DA_CAIXA = struct.pack("<2h", 9000, -9000) * (_BLOCO_DA_CAIXA // 4)


class _SeparadorQuePassa:
    def processar(self, pcm: bytes) -> bytes:
        return pcm


def _fora_do_laco(
    monkeypatch: pytest.MonkeyPatch, bloco: bytes, sobra_ms: int, rajada: int, quantos: int = 200
) -> int:
    ler_o_cano = af.som_esperando_no_cano
    leitura, escrita = os.pipe()
    fcntl.fcntl(escrita, fcntl.F_SETPIPE_SZ, 1 << 20)
    lidos = {"n": 0}

    def _fonte(_quantos: int) -> bytes:
        lidos["n"] += 1
        return bloco if lidos["n"] <= quantos else b""

    def _esperando(_fd: int) -> int:
        antes = lidos["n"] - 1
        fora = antes * _BLOCO_DA_CAIXA - ler_o_cano(leitura)
        firme = max(0, sobra_ms * _BLOCO_DA_CAIXA // 10 - fora)
        return firme + _BLOCO_DA_CAIXA * (antes % rajada)

    monkeypatch.setattr(af, "som_esperando_no_cano", _esperando)
    caixa = af.CaixaQueSeparaNoCabo(uniq="aa:bb:cc:00:00:01", no="no", sink="placa")
    try:
        caixa._laco(_fonte, escrita, _SeparadorQuePassa(), threading.Event())
        return (quantos * _BLOCO_DA_CAIXA - ler_o_cano(leitura)) * 10 // _BLOCO_DA_CAIXA
    finally:
        os.close(leitura)
        os.close(escrita)


class TestACaixaDoCaboTocaInteiraENaHora:
    def test_o_tocador_da_caixa_e_o_que_guarda_folga_no_servidor(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(af, "o_servidor_e_o_pipewire", lambda *_a, **_k: True)
        os_dois = af.argv_do_tocador_da_caixa(
            "placa", "rotulo", achar=lambda nome: f"/usr/bin/{nome}", serial_de=lambda _s: 7
        )
        assert os_dois[0] == "pacat", "o `pw-cat` lê o cano na hora do ciclo e toca buraco"
        assert "--device=placa" in os_dois
        assert f"--latency-msec={af.LATENCIA_DO_TOCADOR_DA_CAIXA_MS}" in os_dois
        for recuo in af.RECUO_PROIBIDO_DA_CAIXA:
            assert f"--property={recuo}" in os_dois
        so_o_outro = af.argv_do_tocador_da_caixa(
            "placa",
            "rotulo",
            achar=lambda nome: None if nome == "pacat" else f"/usr/bin/{nome}",
            serial_de=lambda _s: 7,
        )
        assert so_o_outro[:1] == ["pw-cat"] and "--target=7" in so_o_outro
        assert af.argv_do_tocador_da_caixa("placa", "rotulo", achar=lambda _n: None) == []

    @pytest.mark.parametrize(
        ("bloco", "sobra_ms", "rajada", "fora_ms"),
        [
            (bytes(_BLOCO_DA_CAIXA), 150, 4, 150),
            (_SOM_DA_CAIXA, 150, 4, 120),
            (_SOM_DA_CAIXA, 30, 4, 0),
            (bytes(_BLOCO_DA_CAIXA), 0, 4, 0),
            (bytes(_BLOCO_DA_CAIXA), 0, 17, 0),
        ],
        ids=[
            "o atraso da parada volta inteiro no silêncio",
            "o som que toca só é cortado acima do teto",
            "abaixo do teto o som que toca não é cortado",
            "a rajada do gravador não é sobra",
            "nem a rajada de 170 ms",
        ],
    )
    def test_a_sobra_firme_no_cano_do_tocador_sai_e_o_resto_toca(
        self,
        monkeypatch: pytest.MonkeyPatch,
        bloco: bytes,
        sobra_ms: int,
        rajada: int,
        fora_ms: int,
    ) -> None:
        assert _fora_do_laco(monkeypatch, bloco, sobra_ms, rajada) == fora_ms

    def test_o_cano_diz_quanto_som_espera_nele(self) -> None:
        leitura, escrita = os.pipe()
        try:
            assert af.som_esperando_no_cano(leitura) == 0
            os.write(escrita, bytes(_BLOCO_DA_CAIXA))
            assert af.som_esperando_no_cano(escrita) == _BLOCO_DA_CAIXA
        finally:
            os.close(leitura)
            os.close(escrita)
        assert af.som_esperando_no_cano(escrita) == 0


def _blocos_numerados(quantos: int) -> list[bytes]:
    return [struct.pack("<2h", n + 1, -(n + 1)) * (_BLOCO_DA_CAIXA // 4) for n in range(quantos)]


def _o_que_o_laco_escreve(blocos: list[bytes], espera: Any) -> bytes:
    leitura, escrita = os.pipe()
    fcntl.fcntl(escrita, fcntl.F_SETPIPE_SZ, 1 << 20)
    fila = iter(blocos)
    caixa = af.CaixaQueSeparaNoCabo(uniq="aa:bb:cc:00:00:01", no="no", sink="placa", espera=espera)
    try:
        caixa._laco(lambda _q: next(fila, b""), escrita, _SeparadorQuePassa(), threading.Event())
        os.close(escrita)
        escrita = -1
        saiu = b""
        while pedaco := os.read(leitura, 1 << 20):
            saiu += pedaco
        return saiu
    finally:
        os.close(leitura)
        if escrita >= 0:
            os.close(escrita)


class TestOCaboEsperaORadioParaTocarEmPasso:
    @pytest.fixture(autouse=True)
    def _sem_marca_de_outro_teste(self) -> Any:
        af.marcar_o_radio_junto(False)
        yield
        af.marcar_o_radio_junto(False)

    def test_sem_controle_no_radio_o_cabo_nao_espera(self) -> None:
        assert af.espera_do_cabo_em_bytes() == 0
        blocos = _blocos_numerados(30)
        assert _o_que_o_laco_escreve(blocos, af.espera_do_cabo_em_bytes) == b"".join(blocos)

    def test_com_controle_no_radio_o_cabo_toca_atrasado_o_tanto_do_radio(self) -> None:
        af.marcar_o_radio_junto(True)
        atraso = af.ATRASO_DO_CABO_COM_RADIO_MS // 10
        assert af.espera_do_cabo_em_bytes() == atraso * _BLOCO_DA_CAIXA
        assert 100 <= af.ATRASO_DO_CABO_COM_RADIO_MS <= 180, "medido: o rádio chega 134 a 148 ms depois"
        blocos = _blocos_numerados(40)
        saiu = _o_que_o_laco_escreve(blocos, af.espera_do_cabo_em_bytes)
        assert saiu == b"".join(blocos[: 40 - atraso]), "o som sai inteiro, na ordem, só mais tarde"

    def test_o_radio_que_chega_e_sai_no_meio_do_som_muda_a_espera(self) -> None:
        espera = af.EsperaDoCabo()
        blocos = _blocos_numerados(60)
        alvo = 14 * _BLOCO_DA_CAIXA
        saiu = [espera.passar(b, 0) for b in blocos[:5]]
        assert saiu == blocos[:5]
        saiu = [espera.passar(b, alvo) for b in blocos[5:30]]
        assert saiu[:14] == [b""] * 14, "enquanto a espera enche, o cabo cala"
        assert saiu[14:] == blocos[5:16], "depois toca o mesmo som, 140 ms atrás"
        saiu = [espera.passar(b, 0) for b in blocos[30:35]]
        assert saiu == blocos[30:35], "sem rádio, o cabo volta à hora, sem tocar o guardado de uma vez"

    def test_o_servico_marca_o_radio_pelo_que_esta_ligado(self) -> None:
        from types import SimpleNamespace

        from hefesto_dualsense4unix.daemon.subsystems.alto_falante import AltoFalanteSubsystem

        som = AltoFalanteSubsystem.__new__(AltoFalanteSubsystem)
        cabo = SimpleNamespace(uniq="aa:bb:cc:00:00:01", transporte="usb")
        radio = SimpleNamespace(uniq="aa:bb:cc:00:00:02", transporte="bt")
        som._marcar_os_do_radio([cabo, radio])
        assert af.espera_do_cabo_em_bytes() > 0
        som._marcar_os_do_radio([cabo])
        assert af.espera_do_cabo_em_bytes() == 0
        som._marcar_os_do_radio([radio])
        assert af.espera_do_cabo_em_bytes() > 0
        som._marcar_os_do_radio([])
        assert af.espera_do_cabo_em_bytes() == 0

    def test_o_radio_com_o_alto_falante_em_zero_nao_atrasa_o_cabo(self) -> None:
        from types import SimpleNamespace

        from hefesto_dualsense4unix.daemon.subsystems.alto_falante import AltoFalanteSubsystem
        from hefesto_dualsense4unix.integrations import audio_control

        som = AltoFalanteSubsystem.__new__(AltoFalanteSubsystem)
        mudo = SimpleNamespace(uniq="aa:bb:cc:00:00:02", transporte="bt")
        outro = SimpleNamespace(uniq="aa:bb:cc:00:00:03", transporte="bt")
        audio_control.esquecer_os_volumes_dos_controles()
        try:
            audio_control.guardar_o_volume_do_controle(mudo.uniq, 0)
            som._marcar_os_do_radio([mudo])
            assert af.espera_do_cabo_em_bytes() == 0, "rádio calado na tela não segura o cabo"
            som._marcar_os_do_radio([mudo, outro])
            assert af.espera_do_cabo_em_bytes() > 0, "sem volume guardado vale o do jogo: toca"
            audio_control.guardar_o_volume_do_controle(mudo.uniq, 40)
            som._marcar_os_do_radio([mudo])
            assert af.espera_do_cabo_em_bytes() > 0
        finally:
            audio_control.esquecer_os_volumes_dos_controles()


class _CaixaDeMentira:
    def __init__(self, sobe: bool) -> None:
        self.sobe = sobe
        self.feitas: list[Any] = []

    def __call__(self, **pedido: Any) -> Any:
        from types import SimpleNamespace

        caixa = SimpleNamespace(
            **pedido, motivo="", viva=lambda: self.sobe, subir=lambda: self.sobe, descer=lambda: None
        )
        self.feitas.append(caixa)
        return caixa


def _fio_direto(no: Any, rota: Any) -> bool:
    direto = af.argv_para_ligar_o_no(no.nome, "placa")
    return direto in af.argv_das_rotas(no.nome, rota)


class TestOSomDoPcInteiroNoCaboPassaPelaCaixa:
    @pytest.mark.parametrize("so_efeitos", [False, True], ids=["o PC inteiro", "só os efeitos"])
    def test_com_a_caixa_de_pe_nao_sobe_fio_direto_do_no_a_placa(self, so_efeitos: bool) -> None:
        rota = af.RotaDoNo(True, sink="placa", por_onde=af.POR_CABO, so_efeitos=so_efeitos)
        fabrica = _CaixaDeMentira(sobe=True)
        no = af.SinkVirtualPipeWire(uniq="aa:bb:cc:00:00:01", runner=lambda _a: "", rota=rota, caixa=fabrica)
        efetiva = no._casar_a_caixa(rota)
        assert len(fabrica.feitas) == 1 and fabrica.feitas[0].sink == "placa"
        assert not _fio_direto(no, efetiva), "o fio direto passa fora do limitador e da espera"
        assert fabrica.feitas[0].so_efeitos() is so_efeitos

    def test_trocar_o_modo_nao_derruba_a_caixa_e_o_separador_segue_a_rota(self) -> None:
        from dataclasses import replace

        rota = af.RotaDoNo(True, sink="placa", por_onde=af.POR_CABO, so_efeitos=True)
        fabrica = _CaixaDeMentira(sobe=True)
        no = af.SinkVirtualPipeWire(uniq="aa:bb:cc:00:00:01", runner=lambda _a: "", rota=rota, caixa=fabrica)
        no._casar_a_caixa(rota)
        inteiro = replace(rota, so_efeitos=False)
        no.rota = inteiro
        efetiva = no._casar_a_caixa(inteiro)
        assert len(fabrica.feitas) == 1, "a caixa é a mesma nos dois modos"
        assert fabrica.feitas[0].so_efeitos() is False
        assert not _fio_direto(no, efetiva)

    def test_a_caixa_que_nao_sobe_devolve_o_fio_direto(self) -> None:
        rota = af.RotaDoNo(True, sink="placa", por_onde=af.POR_CABO, so_efeitos=False)
        no = af.SinkVirtualPipeWire(
            uniq="aa:bb:cc:00:00:01", runner=lambda _a: "", rota=rota, caixa=_CaixaDeMentira(sobe=False)
        )
        assert _fio_direto(no, no._casar_a_caixa(rota)), "sem a caixa, o som ainda chega à placa"
        assert _fio_direto(no, no._casar_a_caixa(rota)), "e segue chegando enquanto dura a recusa"

    def test_o_radio_nao_ganha_caixa(self) -> None:
        rota = af.RotaDoNo(True, por_onde=af.POR_RADIO)
        fabrica = _CaixaDeMentira(sobe=True)
        no = af.SinkVirtualPipeWire(uniq="aa:bb:cc:00:00:02", runner=lambda _a: "", rota=rota, caixa=fabrica)
        assert no._casar_a_caixa(rota) == rota and not fabrica.feitas


def _instalar_pipewire_falso(pasta: Any, *, aceita_raw: bool) -> Any:
    import subprocess

    ajuda = "  --raw  modo cru\n" if aceita_raw else "  --rate  taxa\n"
    exige = "1" if aceita_raw else "0"
    corpo = (
        "#!/bin/sh\n"
        'for arg in "$@"; do\n'
        '  if [ "$arg" = "--help" ]; then\n'
        f'    printf "%s" "{ajuda}"\n'
        "    exit 0\n"
        "  fi\n"
        "done\n"
        "tem_raw=0\n"
        "gravar=0\n"
        'case "$0" in *pw-record) gravar=1 ;; esac\n'
        'for arg in "$@"; do\n'
        '  [ "$arg" = "--" ] && break\n'
        '  [ "$arg" = "-" ] && continue\n'
        '  [ "$arg" = "--record" ] && gravar=1\n'
        '  if [ "$arg" = "--"raw ]; then\n'
        "    tem_raw=1\n"
        "  fi\n"
        "done\n"
        f'if [ "{exige}" = "0" ] && [ "$tem_raw" = "1" ]; then\n'
        '  echo "unrecognized option --raw" >&2\n'
        "  exit 1\n"
        "fi\n"
        f'if [ "{exige}" = "1" ] && [ "$tem_raw" = "0" ]; then\n'
        '  echo "faltou --raw" >&2\n'
        "  exit 1\n"
        "fi\n"
        'if [ "$gravar" = "1" ]; then\n'
        '  printf "\\0\\0\\0\\0\\0\\0\\0\\0"\n'
        "else\n"
        "  cat >/dev/null\n"
        "fi\n"
    )
    for nome in ("pw-record", "pw-cat"):
        alvo = pasta / nome
        alvo.write_text(corpo, encoding="utf-8")
        alvo.chmod(0o755)

    def _achar(nome: str) -> str | None:
        candidato = pasta / nome
        return str(candidato) if candidato.is_file() else None

    def _executar(argv: list[str], entrada: bytes = b"") -> subprocess.CompletedProcess[bytes]:
        real = [str(pasta / argv[0]), *argv[1:]]
        return subprocess.run(real, input=entrada, capture_output=True, timeout=5, check=False)

    return _achar, _executar


class TestOPipeWireSemOpcaoRawNaoMorreNaPartida:
    @pytest.mark.parametrize("aceita_raw", [False, True], ids=["pipewire-1.0", "pipewire-1.2+"])
    def test_gravadores_e_tocadores_funcionam_com_e_sem_raw(
        self, tmp_path: Any, monkeypatch: pytest.MonkeyPatch, aceita_raw: bool
    ) -> None:
        from hefesto_dualsense4unix.integrations import (
            endpoint_de_haptica as eh,
            transiente_do_jogo as tj,
        )

        achar, executar = _instalar_pipewire_falso(tmp_path, aceita_raw=aceita_raw)
        monkeypatch.setattr(af, "o_servidor_e_o_pipewire", lambda *_a, **_k: True)
        monkeypatch.setattr(af, "serial_do_no", lambda _no: 77)
        monkeypatch.setattr(eh, "o_servidor_e_o_pipewire", lambda *_a, **_k: True)
        monkeypatch.setattr(eh, "serial_do_no", lambda _no: 77)
        fluxo = tj.FluxoDoJogo(indice=3, serial=77, nome="Jogo", pid=1234)
        comandos = [
            (af.argv_do_gravador("hefesto_som_0000ab", achar=achar), True),
            (af.argv_do_tocador_da_caixa("placa", "hefesto-caixa", achar=achar, serial_de=lambda _s: 77), False),
            (tj.argv_do_ouvido(fluxo, pipewire=True, achar=achar), True),
            (tj.argv_do_estalo("placa", "hefesto-estalo", serial=77, achar=achar), False),
            (eh.argv_do_tocador("placa", "hefesto-haptica", achar=achar), False),
        ]
        for argv, grava in comandos:
            assert argv
            assert ("--raw" in argv) is aceita_raw
            feito = executar(argv, b"" if grava else b"\x00" * 64)
            assert feito.returncode == 0, feito.stderr.decode("utf-8", "replace")
            if grava:
                assert len(feito.stdout) == 8

    @pytest.mark.parametrize("aceita_raw", [False, True])
    def test_binario_elf_decide_sem_abrir_subprocesso(
        self, tmp_path: Any, monkeypatch: pytest.MonkeyPatch, aceita_raw: bool
    ) -> None:
        from hefesto_dualsense4unix.integrations import porta_do_som

        elf = tmp_path / "pw-cat"
        conteudo = b"\x7fELF" + (b"\x00" * 128) + (b"--raw\x00" if aceita_raw else b"--rate\x00")
        elf.write_bytes(conteudo)
        monkeypatch.setattr(
            porta_do_som.subprocess,
            "run",
            lambda *_a, **_k: pytest.fail("ELF não precisa abrir subprocesso"),
        )
        assert porta_do_som.aceita_raw_no_pipewire("pw-cat", lambda _n: str(elf)) is aceita_raw
