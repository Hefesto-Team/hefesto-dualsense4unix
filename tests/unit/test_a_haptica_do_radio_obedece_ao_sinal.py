"""A-HAPTICA-DO-RADIO-OBEDECE-AO-SINAL-DO-JOGO-01 — o rádio só leva o que tem sinal."""

from __future__ import annotations

import errno
import os
import struct
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import haptica_bt

#: O ``0x36`` com o ``0x10`` em todo quadro: a háptica em [76], os dados em [78].
TAMANHO_036 = af.TAMANHO_DO_DEGRAU[af.DEGRAU_COMBINADO]
BLOCO_036 = slice(78, 78 + af.BYTES_DO_BLOCO_HAPTICO)


def _bloco_de_pcm(*, canais_com_sinal: tuple[int, ...] = (), amplitude: int = 20000) -> bytes:
    """512 quadros de quatro canais s16le: o que um bloco háptico consome."""
    quadro = [0, 0, 0, 0]
    for canal in canais_com_sinal:
        quadro[canal - 1] = amplitude
    return struct.pack("<4h", *quadro) * af.QUADROS_POR_BLOCO_HAPTICO


SILENCIO = _bloco_de_pcm()
MOTOR = _bloco_de_pcm(canais_com_sinal=(3, 4))


def _fonte(blocos: list[bytes]) -> Any:
    """A fonte do monitor: um bloco por leitura, e ``b""`` quando o jogo fecha."""
    fila = list(blocos)

    def _ler(_quantos: int) -> bytes:
        return fila.pop(0) if fila else b""

    return _ler


def _bomba_da_haptica(blocos: list[bytes], *, so_com_sinal: bool = True) -> tuple[Any, list[bytes]]:
    escritas: list[bytes] = []

    def _escritor(report: bytes) -> int:
        escritas.append(report)
        return len(report)

    bomba = af.BombaDeSomPeloRadio(
        fonte=bytes,
        fonte_haptica=_fonte(blocos),
        escritor=_escritor,
        seco=False,
        so_com_sinal=so_com_sinal,
    )
    return bomba, escritas


class TestORadioSoLevaOQueTemSinal:
    def test_o_silencio_exato_do_jogo_nao_manda_nada(self) -> None:
        """O menu do FICTICIO03: o fluxo existe, e o rádio fica livre."""
        bomba, escritas = _bomba_da_haptica([SILENCIO] * 8)
        bomba.rodar(segundos=10)
        assert escritas == [], f"o silêncio foi ao rádio: {len(escritas)} reports"
        assert bomba.contagem.reports_calados == 8
        assert bomba.contagem.reports_montados == 0

    def test_o_sinal_vai_no_bloco_dele_e_um_silencio_fecha(self) -> None:
        """Dois blocos com motor no meio de silêncio: vão os dois e UM silêncio."""
        bomba, escritas = _bomba_da_haptica(
            [SILENCIO, SILENCIO, MOTOR, MOTOR, SILENCIO, SILENCIO, SILENCIO]
        )
        bomba.rodar(segundos=10)
        assert len(escritas) == 3, f"eram 2 com sinal e 1 silêncio: {len(escritas)}"
        assert all(len(r) == TAMANHO_036 for r in escritas)
        assert escritas[0][BLOCO_036] != bytes(64), "o primeiro bloco com sinal saiu mudo"
        assert escritas[1][BLOCO_036] != bytes(64)
        assert escritas[2][BLOCO_036] == haptica_bt.bloco_de_silencio(), (
            "depois do último sinal tem de ir o bloco de silêncio"
        )
        assert bomba.contagem.reports_calados == 4

    def test_a_sequencia_so_anda_com_o_que_foi(self) -> None:
        """Para o firmware, o fluxo PAUSOU: o nibble e o contador seguem de onde pararam."""
        bomba, escritas = _bomba_da_haptica(
            [MOTOR, SILENCIO, SILENCIO, SILENCIO, SILENCIO, MOTOR, SILENCIO]
        )
        bomba.rodar(segundos=10)
        assert [r[1] >> 4 for r in escritas] == [0, 1, 2, 3]
        assert [r[10] for r in escritas] == [0, 1, 2, 3], "o contador de quadros pulou"

    def test_o_ensaio_de_bancada_segue_mandando_o_que_pediu(self) -> None:
        """A bomba nasce sem o critério: o ensaio manda silêncio de propósito."""
        bomba, escritas = _bomba_da_haptica([SILENCIO] * 3, so_com_sinal=False)
        bomba.rodar(segundos=10)
        assert len(escritas) == 3


class TestOCriterioEDoArranjo:
    """Canais 3-4 na háptica, 1-2 no som — nunca um canal fixo."""

    def _bomba_do_som(self, pcm: list[bytes]) -> tuple[Any, list[bytes]]:
        escritas: list[bytes] = []

        class _Codificador:
            def codificar(self, _pcm: bytes) -> bytes:
                return b"\x01" * af.BYTES_POR_QUADRO_OPUS

        def _escritor(report: bytes) -> int:
            escritas.append(report)
            return len(report)

        bomba = af.BombaDeSomPeloRadio(
            fonte=_fonte(pcm),
            escritor=_escritor,
            seco=False,
            codificador=_Codificador(),
            so_com_sinal=True,
        )
        return bomba, escritas

    def test_o_alto_falante_com_som_nos_canais_1_e_2_manda(self) -> None:
        """O nó de som tem dois canais — os 1-2 da sprint —, e é o que o bloco de som leva."""
        voz = struct.pack("<2h", 12000, -12000) * af.AMOSTRAS_POR_QUADRO
        mudo = bytes(af.BYTES_DE_PCM_POR_QUADRO)
        bomba, escritas = self._bomba_do_som([mudo, voz, voz, mudo, mudo])
        bomba.rodar(segundos=10)
        assert len(escritas) == 3, f"eram 2 com som e 1 silêncio: {len(escritas)}"
        assert all(r[0] == af.DEGRAU_COMBINADO for r in escritas)

    def test_o_alto_falante_mudo_nao_manda(self) -> None:
        mudo = bytes(af.BYTES_DE_PCM_POR_QUADRO)
        bomba, escritas = self._bomba_do_som([mudo] * 5)
        bomba.rodar(segundos=10)
        assert escritas == []

    def test_a_voz_do_jogo_nao_liga_os_motores(self) -> None:
        """Na háptica, sinal só nos canais 1-2 do endpoint é a voz: o motor não vai.

        Desde O-SOM-QUE-O-JOGO-MANDA-AO-CONTROLE-TOCA-TAMBEM-PELO-RADIO-01 a
        voz vai ao alto-falante (o relatório sai com o som), e o bloco da
        háptica continua de fora.
        """
        voz = _bloco_de_pcm(canais_com_sinal=(1, 2))
        bomba, escritas = _bomba_da_haptica([voz] * 4)
        bomba.rodar(segundos=10)
        assert bomba.contagem.hapticos_no_fio == 0, "a voz da frente virou vibração"
        assert bomba.contagem.quadros_com_frente == 4
        assert len(escritas) == 4 and bomba.contagem.quadros_opus == 4


def _ler_tudo(fd: int) -> bytes:
    pedacos = []
    os.set_blocking(fd, False)
    while True:
        try:
            pedaco = os.read(fd, 65536)
        except BlockingIOError:
            break
        if not pedaco:
            break
        pedacos.append(pedaco)
    return b"".join(pedacos)


def _esperar_a_corrida(ponte: Any, prazo_s: float = 10.0) -> None:
    import time

    fim = time.monotonic() + prazo_s
    while ponte._corrida_viva() and time.monotonic() < fim:
        time.sleep(0.01)
    assert not ponte._corrida_viva(), "a fonte secou e a ponte não terminou"


def test_a_ponte_do_produto_so_escreve_o_que_tem_sinal(monkeypatch: pytest.MonkeyPatch) -> None:
    """A ponte de verdade, com o laço de verdade, num fd de mentira no lugar do hidraw."""
    monkeypatch.setattr(af, "a_ponte_do_radio_pode_subir", lambda: (True, ""))
    leitura, escrita = os.pipe()
    try:
        ponte = af.PonteDeSomPorRadio(
            uniq="aa:bb:cc:00:00:03",
            abrir_hidraw=lambda: escrita,
            fonte_de_pcm=bytes,
            fonte_de_haptica=_fonte([SILENCIO] * 5 + [MOTOR] + [SILENCIO] * 5),
        )
        assert ponte.subir() is True, ponte.motivo
        _esperar_a_corrida(ponte)
        escrito = _ler_tudo(leitura)
    finally:
        os.close(leitura)
    assert len(escrito) == 2 * TAMANHO_036, (
        f"eram o sinal e um silêncio; foram {len(escrito) / TAMANHO_036:.1f} reports"
    )
    assert ponte.contagem is not None and ponte.contagem.reports_calados == 9


class ServidorDeSom:
    """O ``pipewire-pulse`` de mentira, pelas leituras curtas que o produto faz."""

    def __init__(self) -> None:
        self._indices: dict[str, int] = {}
        self.fluxos: list[tuple[str, str]] = []
        self.clientes: set[str] = set()
        self.mudo = False
        self.perguntas: list[tuple[str, ...]] = []

    def _indice(self, sink: str) -> int:
        return self._indices.setdefault(sink, 700 + len(self._indices))

    def tocar(self, sink: str, cliente: str) -> None:
        """Um fluxo do ``cliente`` no ``sink`` (o cliente ``-`` é um módulo)."""
        self._indice(sink)
        self.fluxos.append((sink, cliente))
        if cliente != "-":
            self.clientes.add(cliente)

    def calar(self, cliente: str) -> None:
        """O cliente fecha os fluxos dele e segue conectado."""
        self.fluxos = [(s, c) for s, c in self.fluxos if c != cliente]

    def desconectar(self, cliente: str) -> None:
        """O programa fechou: os fluxos e a conexão dele saem."""
        self.calar(cliente)
        self.clientes.discard(cliente)

    def __call__(self, argv: list[str]) -> str | None:
        self.perguntas.append(tuple(argv))
        if self.mudo:
            return None
        if argv == ["pactl", "list", "short", "sinks"]:
            return "".join(
                f"{i}\t{nome}\tPipeWire\tfloat32le 4ch 48000Hz\tRUNNING\n"
                for nome, i in self._indices.items()
            )
        if argv == ["pactl", "list", "short", "sink-inputs"]:
            return "".join(
                f"{900 + k}\t{self._indices[sink]}\t{cliente}\tPipeWire\tfloat32le 4ch 48000Hz\n"
                for k, (sink, cliente) in enumerate(self.fluxos)
            )
        if argv == ["pactl", "list", "short", "clients"]:
            return "".join(f"{c}\tPipeWire\twine64-preloader\n" for c in sorted(self.clientes))
        return None


def test_o_servidor_de_mentira_fala_o_formato_que_o_retrato_sintetiza() -> None:
    """O dublê não é mais frouxo que o real: a linha curta dos fluxos é a do retrato."""
    from hefesto_dualsense4unix.integrations import retrato_do_som as rs

    servidor = ServidorDeSom()
    servidor.tocar("endpoint::p3", "4243")
    curto = servidor(["pactl", "list", "short", "sink-inputs"])
    assert curto is not None
    sintetizado = rs.curto_dos_fluxos(
        [rs.Fluxo(indice=900, alvo="700", cliente="4243", driver="PipeWire",
                  formato="float32le 4ch 48000Hz")]
    )
    assert curto == sintetizado
    sem_cliente = rs.curto_dos_fluxos([rs.Fluxo(indice=1, alvo="700", cliente="n/a")])
    assert sem_cliente.split("\t")[2] == af.SEM_CLIENTE


class TestODonoDoFluxo:
    def test_os_donos_sao_os_clientes_que_tocam_nos_pedidos(self) -> None:
        servidor = ServidorDeSom()
        servidor.tocar("endpoint::p1", "4243")
        servidor.tocar("endpoint::p2", "4243")
        servidor.tocar("hefesto_som_000001", "77")
        servidor.tocar("endpoint::p4", "-")
        assert af.donos_dos_fluxos(["endpoint::p1", "endpoint::p2", "endpoint::p4"], servidor) == {
            "4243"
        }, "o módulo sem cliente virou dono, ou o fluxo de outro nó entrou"
        assert af.clientes_conectados(servidor) == {"4243", "77"}

    def test_o_servidor_mudo_e_nao_sei(self) -> None:
        servidor = ServidorDeSom()
        servidor.mudo = True
        assert af.donos_dos_fluxos(["endpoint::p1"], servidor) is None
        assert af.clientes_conectados(servidor) is None
        assert af.sinks_que_tocam(["endpoint::p1"], servidor) is None

    def test_sem_nada_a_perguntar_nao_pergunta(self) -> None:
        servidor = ServidorDeSom()
        assert af.donos_dos_fluxos([], servidor) == frozenset()
        assert servidor.perguntas == []


P1, P2, P3, P4 = (f"aa:bb:cc:00:00:0{i}" for i in range(1, 5))
MESA = (P1, P2, P3, P4)


def no_do(uniq: str) -> str:
    """O endpoint do APARELHO deste controle — o dublê de ``_EndpointDeMentira``."""
    return f"endpoint::{uniq}"
JOGO = "4243"


class MesaDeQuatro:
    """``_casar_as_pontes`` do produto, com a ``PonteDeSomPorRadio`` e a bomba de verdade."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, sinal: dict[str, list[bytes]]) -> None:
        from types import SimpleNamespace

        from hefesto_dualsense4unix.daemon.subsystems.alto_falante import (
            AltoFalanteSubsystem,
            ControleNaLista,
        )
        from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
        from tests.unit.test_haptica_por_radio_01_a_ponte_troca_de_modo import (
            _EndpointDeMentira,
        )

        self.servidor = ServidorDeSom()
        self.sinal = sinal
        self.canos: dict[str, int] = {}
        monkeypatch.setattr(af, "rodar_pactl", self.servidor)
        monkeypatch.setattr(af, "a_ponte_do_radio_pode_subir", lambda: (True, ""))
        monkeypatch.setattr(af, "fonte_do_monitor_do_no", self._fonte)
        monkeypatch.setattr(eh, "EndpointDeHaptica", _EndpointDeMentira)
        monkeypatch.setattr(
            eh,
            "ancoras",
            lambda *a, **k: [eh.Ancora(syspath=f"/d/{i}", declarado=f"/d/{i}/i:1.0")
                             for i in range(4)],
        )
        monkeypatch.setattr(eh, "endpoints_de_pe", lambda *a, **k: {})
        monkeypatch.setattr(eh, "varrer_endpoints_orfaos", lambda *a, **k: None)
        self.daemon = SimpleNamespace()
        self.sub = AltoFalanteSubsystem(daemon=self.daemon)
        monkeypatch.setattr(
            AltoFalanteSubsystem, "numero_do_assento", lambda _self, u: MESA.index(u) + 1
        )
        self.sub._abrir_hidraw = self._abrir  # type: ignore[method-assign]
        self._controle = ControleNaLista

    def controles(self, ordem: tuple[str, ...] = MESA) -> list[Any]:
        return [
            self._controle(uniq=u, caminho=f"/dev/hidraw{10 + MESA.index(u)}", transporte="rádio")
            for u in ordem
        ]

    def _fonte(self, id_do_no: str, **kw: Any) -> tuple[Any, Any, str]:
        if kw.get("papel") == "haptica":
            uniq = id_do_no.removeprefix("endpoint::")
            return _fonte(self.sinal.get(uniq, [])), None, ""
        return bytes, None, ""

    def _abrir(self, caminho: str) -> int:
        leitura, escrita = os.pipe()
        self.canos[caminho] = leitura
        return escrita

    def o_jogo_abre(self) -> None:
        """O jogo abre um fluxo em cada um dos quatro endpoints — medido em 27/09."""
        for uniq in MESA:
            self.servidor.tocar(no_do(uniq), JOGO)

    def mexer(self, *quem: str) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.quem_mexe import quem_mexe_de

        marcas = quem_mexe_de(self.daemon)
        assert marcas is not None and marcas.jogo_aberto, "a partida não abriu"
        for uniq in quem:
            marcas.marcar(uniq)

    def reports_por_controle(self) -> dict[str, int]:
        """Espera as pontes terminarem (o jogo fechou o monitor) e conta o que foi ao fio."""
        for ponte in list(self.sub._pontes.values()):
            _esperar_a_corrida(ponte)
        contagem = {}
        for uniq in MESA:
            leitura = self.canos.pop(f"/dev/hidraw{10 + MESA.index(uniq)}", None)
            if leitura is None:
                contagem[uniq] = 0
                continue
            try:
                escrito = _ler_tudo(leitura)
            finally:
                os.close(leitura)
            assert len(escrito) % TAMANHO_036 == 0, "um report saiu cortado"
            contagem[uniq] = len(escrito) // TAMANHO_036
        return contagem

    def fechar(self) -> None:
        for ponte in list(self.sub._pontes.values()):
            ponte.descer(esperar_s=2.0)
        for leitura in self.canos.values():
            os.close(leitura)
        self.canos.clear()


@pytest.fixture
def mesa_de_quatro(monkeypatch: pytest.MonkeyPatch) -> Any:
    criadas: list[MesaDeQuatro] = []

    def _nova(sinal: dict[str, list[bytes]]) -> MesaDeQuatro:
        mesa = MesaDeQuatro(monkeypatch, sinal)
        criadas.append(mesa)
        return mesa

    yield _nova
    for mesa in criadas:
        mesa.fechar()


_ORDENS = list(__import__("itertools").permutations(MESA))


@pytest.mark.parametrize("ordem", _ORDENS, ids=["-".join(u[-1] for u in o) for o in _ORDENS])
def test_so_o_endpoint_com_sinal_manda_em_toda_ordem_de_conexao(
    mesa_de_quatro: Any, ordem: tuple[str, ...]
) -> None:
    """Quatro jogando, o jogo manda vibração só ao P3: só o P3 vai ao rádio."""
    mudo = [SILENCIO] * 4
    mesa = mesa_de_quatro({P1: mudo, P2: mudo, P3: [SILENCIO, MOTOR, SILENCIO, SILENCIO], P4: mudo})
    mesa.o_jogo_abre()
    mesa.sub._casar_as_pontes(mesa.controles(ordem))
    assert mesa.sub._pontes == {}, "ninguém mexeu, e uma ponte subiu"
    mesa.mexer(*MESA)
    mesa.sub._casar_as_pontes(mesa.controles(ordem))
    assert sorted(mesa.sub._pontes) == sorted(MESA)
    assert mesa.reports_por_controle() == {P1: 0, P2: 0, P3: 2, P4: 0}


def test_o_jogo_que_espelha_vibra_so_quem_esta_com_o_controle_na_mao(mesa_de_quatro: Any) -> None:
    """A noite de 27/09: o FICTICIO03 mandou a mesma vibração aos quatro. Vale a (b) dela."""
    tiro = [SILENCIO, MOTOR, MOTOR, SILENCIO]
    mesa = mesa_de_quatro({u: list(tiro) for u in MESA})
    mesa.o_jogo_abre()
    mesa.sub._casar_as_pontes(mesa.controles())
    mesa.mexer(P2)
    mesa.sub._casar_as_pontes(mesa.controles())
    assert sorted(mesa.sub._pontes) == [P2]
    assert mesa.reports_por_controle() == {P1: 0, P2: 3, P3: 0, P4: 0}


def test_no_menu_nenhum_report_vai_ao_radio(mesa_de_quatro: Any) -> None:
    """A prova 2 da sprint, na mesa de mentira: o jogo no menu, os quatro jogando."""
    mesa = mesa_de_quatro({u: [SILENCIO] * 12 for u in MESA})
    mesa.o_jogo_abre()
    mesa.sub._casar_as_pontes(mesa.controles())
    mesa.mexer(*MESA)
    mesa.sub._casar_as_pontes(mesa.controles())
    assert sorted(mesa.sub._pontes) == sorted(MESA)
    assert mesa.reports_por_controle() == dict.fromkeys(MESA, 0)


class TestAPartidaEODonoDoFluxo:
    def test_o_processo_auxiliar_da_steam_nao_abre_a_partida(
        self, mesa_de_quatro: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Um ``run`` do GE-Proton com ``STEAM_COMPAT_DATA_PATH`` e sem fluxo: nada abre."""
        from hefesto_dualsense4unix.daemon.subsystems.quem_mexe import quem_mexe_de
        from hefesto_dualsense4unix.integrations import quem_o_jogo_le as qjl

        monkeypatch.setattr(qjl, "pids_de_jogo", lambda *_a, **_k: {5555})
        mesa = mesa_de_quatro({})
        mesa.sub._casar_as_pontes(mesa.controles())
        marcas = quem_mexe_de(mesa.daemon)
        assert marcas is not None
        assert marcas.jogo_aberto is False, "o processo auxiliar abriu a partida"
        mesa.o_jogo_abre()
        mesa.sub._casar_as_pontes(mesa.controles())
        assert marcas.jogo_aberto is True, "o fluxo do jogo no endpoint não abriu a partida"

    def test_donos_alternados_nao_zeram_a_marca(self) -> None:
        """Os donos A, B, A, B — os dois vivos: a marca de quem joga não zera."""
        from hefesto_dualsense4unix.daemon.subsystems.quem_mexe import QuemMexe

        marcas = QuemMexe()
        vivos = lambda donos: frozenset(donos)  # noqa: E731 - os dois seguem conectados
        marcas.acompanhar_o_jogo({"A"}, vivos=vivos)
        marcas.marcar(P1)
        for dono in ("B", "A", "B", "A", "B"):
            marcas.acompanhar_o_jogo({dono}, vivos=vivos)
            assert marcas.joga(P1), f"a marca zerou quando o dono virou {dono}"

    def test_o_dono_que_sai_e_o_outro_que_chega_e_outro_jogo(self) -> None:
        """Se nenhum dono de antes segue conectado, o dono novo é outro jogo."""
        from hefesto_dualsense4unix.daemon.subsystems.quem_mexe import QuemMexe

        marcas = QuemMexe()
        conectados = {"A"}
        vivos = lambda donos: frozenset(d for d in donos if d in conectados)  # noqa: E731
        marcas.acompanhar_o_jogo({"A"}, vivos=vivos)
        marcas.marcar(P1)
        conectados = {"B"}
        marcas.acompanhar_o_jogo({"B"}, vivos=vivos)
        assert marcas.jogo_aberto and not marcas.joga(P1), "a marca do jogo de antes valeu no novo"

    def test_o_jogo_que_fecha_o_fluxo_e_segue_vivo_e_a_mesma_partida(self) -> None:
        """O GE remira a háptica a cada hotplug de endpoint: o fluxo some e volta."""
        from hefesto_dualsense4unix.daemon.subsystems.quem_mexe import QuemMexe

        marcas = QuemMexe()
        vivos = lambda donos: frozenset(donos)  # noqa: E731
        marcas.acompanhar_o_jogo({"A"}, vivos=vivos)
        marcas.marcar(P3)
        marcas.acompanhar_o_jogo(set(), vivos=vivos)
        assert marcas.jogo_aberto and marcas.joga(P3)
        marcas.acompanhar_o_jogo(set(), vivos=lambda _d: frozenset())
        assert not marcas.jogo_aberto and not marcas.joga(P3), "o jogo fechou e a partida seguiu"

    def test_na_duvida_a_partida_nao_muda(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.quem_mexe import QuemMexe

        marcas = QuemMexe()
        marcas.acompanhar_o_jogo({"A"}, vivos=lambda _d: None)
        marcas.marcar(P2)
        marcas.acompanhar_o_jogo({"B"}, vivos=lambda _d: None)
        marcas.acompanhar_o_jogo(set(), vivos=lambda _d: None)
        assert marcas.jogo_aberto and marcas.joga(P2)


class TestAVoltaAcordaPeloAviso:
    def test_quem_entra_na_partida_acorda_a_volta(self, mesa_de_quatro: Any) -> None:
        """O primeiro toque de um controle pede a volta — a ponte dele sobe na hora."""
        mesa = mesa_de_quatro({})
        mesa.sub._ouvir_quem_entra_na_partida(mesa.sub._acordar_a_volta)
        mesa.o_jogo_abre()
        mesa.sub._casar_as_pontes(mesa.controles())
        assert not mesa.sub._acordar.is_set()
        mesa.mexer(P4)
        assert mesa.sub._volta_pedida is True
        assert mesa.sub._acordar.is_set()

    def test_sem_mudanca_a_espera_nao_pergunta_nada_ao_servidor(
        self, mesa_de_quatro: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A prova 5 da sprint, na régua: parado, o daemon não pergunta ao servidor."""
        import time

        from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod

        monkeypatch.setattr(mod, "RECONCILIA_S", 1.2)
        mesa = mesa_de_quatro({})
        mesa.o_jogo_abre()
        mesa.sub._casar_as_pontes(mesa.controles())
        mesa.sub._o_que_a_volta_viu = mesa.sub._o_que_a_mesa_do_som_diz()
        antes = len(mesa.servidor.perguntas)

        class _Ger:
            def dormir(self, _s: float) -> bool:
                return False

        inicio = time.monotonic()
        assert mesa.sub._esperar_a_mesa_do_som(_Ger()) is False
        assert time.monotonic() - inicio >= 1.0, "a espera voltou antes do relógio sem aviso"
        assert mesa.servidor.perguntas[antes:] == [], "a espera parada perguntou ao servidor"

    def test_a_tentativa_que_falhou_nao_prende_a_volta_num_laco(
        self, mesa_de_quatro: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A ponte que não sobe (sem fonte) não faz a volta acordar de novo."""
        from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod

        monkeypatch.setattr(mod, "RECONCILIA_S", 0.5)
        mesa = mesa_de_quatro({})
        monkeypatch.setattr(
            af, "fonte_do_monitor_do_no", lambda _no, **_k: (None, None, "sem gravador")
        )
        mesa.o_jogo_abre()
        mesa.sub._casar_as_pontes(mesa.controles())
        mesa.mexer(P1)
        mesa.sub._o_que_a_volta_viu = mesa.sub._o_que_a_mesa_do_som_diz()
        mesa.sub._casar_as_pontes(mesa.controles())
        assert mesa.sub._pontes == {}, "sem fonte, a ponte subiu"
        olhadas: list[int] = []
        verdadeira = mesa.sub._a_mesa_do_som_mudou

        def _contada() -> bool:
            olhadas.append(1)
            return verdadeira()

        mesa.sub._a_mesa_do_som_mudou = _contada  # type: ignore[method-assign]
        mesa.sub._volta_pedida = False
        mesa.sub._acordar.set()

        class _Ger:
            def dormir(self, _s: float) -> bool:
                return False

        assert mesa.sub._esperar_a_mesa_do_som(_Ger()) is False
        assert len(olhadas) == 1, f"a falha prendeu a volta: {len(olhadas)} olhadas"


def _fila_cheia(_report: bytes) -> int:
    """O ``bluetoothd`` sem drenar: toda escrita volta com a fila cheia."""
    raise OSError(errno.EAGAIN, "fila cheia")


def _bomba_de_relogio(blocos: list[bytes], agora: list[float]) -> Any:
    return af.BombaDeSomPeloRadio(
        fonte=bytes,
        fonte_haptica=_fonte(blocos),
        escritor=_fila_cheia,
        seco=False,
        relogio=lambda: agora[0],
        so_com_sinal=True,
    )


def test_a_pausa_do_jogo_nao_conta_no_teto_de_ceder() -> None:
    """Um tiro com a fila cheia, dez segundos de cena quieta e outro tiro: a ponte segue."""
    agora = [0.0]
    bomba = _bomba_de_relogio([MOTOR, SILENCIO, SILENCIO, SILENCIO, MOTOR], agora)
    for _ in range(2):
        report = bomba.um_report()
        assert report and bomba.escrever(report) is True
        agora[0] += 0.01
    assert bomba.um_report() == b"" and bomba.um_report() == b""
    agora[0] = 10.0
    report = bomba.um_report()
    assert report
    assert bomba.escrever(report) is True, "a pausa do jogo contou como adaptador parado"
    assert bomba.fila_parada is False


def test_os_tiros_com_o_adaptador_parado_derrubam_a_ponte() -> None:
    """Tiros curtos com respiros entre eles, e a fila cheia o tempo todo: a ponte cai."""
    quadro = 512 / 48000
    agora = [0.0]
    bomba = _bomba_de_relogio(([MOTOR] * 10 + [SILENCIO] * 30) * 40, agora)
    tentando = 0.0
    while True:
        agora[0] += quadro
        report = bomba.um_report()
        assert report is not None, "a fila parada nunca derrubou a ponte"
        if not report:
            continue
        if not bomba.escrever(report):
            break
        tentando += quadro
    assert bomba.fila_parada is True
    assert tentando >= af.TETO_DE_CEDER_S - 2 * quadro, (
        f"a ponte caiu com {tentando:.2f} s de tentativa, antes do teto"
    )


def test_o_start_liga_o_ouvinte_e_o_aviso_e_o_stop_desliga(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cura escrita e nunca ligada é o defeito mais caro desta casa."""
    import asyncio
    from types import SimpleNamespace

    from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod
    from hefesto_dualsense4unix.daemon.subsystems.quem_mexe import quem_mexe_de

    class _Gerenciador:
        def reconciliar(self, *_a: Any, **_k: Any) -> None:
            return None

        def dormir(self, _s: float) -> bool:
            return False

        def parar(self) -> None:
            return None

    class _Governador:
        ao_autorizar: Any = None

        def iniciar(self) -> None:
            return None

        def parar(self, *_a: Any, **_k: Any) -> None:
            return None

    class _Ctx:
        controller = None
        store = None

    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_reconciliar", lambda self, _g: None)
    daemon = SimpleNamespace()
    sub = mod.AltoFalanteSubsystem(
        gerenciador=_Gerenciador(),
        fonte_de_controles=lambda: [],
        daemon=daemon,
        governador=_Governador(),
    )
    try:
        asyncio.run(sub.start(_Ctx()))
        ouvinte = sub._ouvinte
        assert ouvinte is not None and ouvinte.is_alive(), "o start não subiu o ouvinte"
        assert ouvinte.name == "hefesto-som-fluxos"
        marcas = quem_mexe_de(daemon)
        assert marcas is not None
        assert marcas.ao_marcar == sub._acordar_a_volta, (
            "o start não entregou à partida quem acordar no primeiro toque"
        )
    finally:
        asyncio.run(sub.stop())
    assert not ouvinte.is_alive(), "o stop deixou o ouvinte de pé"
    assert marcas.ao_marcar is None, "o stop deixou a partida acordando um subsystem parado"


def test_a_volta_guarda_o_que_leu_e_a_espera_so_acorda_pela_mudanca(
    mesa_de_quatro: Any,
) -> None:
    """A volta anota os fluxos que leu ao começar, e a espera compara com isso."""

    class _Gerenciador:
        def reconciliar(self, *_a: Any, **_k: Any) -> None:
            return None

    mesa = mesa_de_quatro({})
    mesa.sub._fonte = mesa.controles
    mesa.sub._reconciliar(_Gerenciador())
    assert sorted(e.uniq for e in mesa.sub._endpoints.values()) == sorted(MESA), (
        "a volta não publicou os endpoints dos aparelhos"
    )
    assert mesa.sub._a_mesa_do_som_mudou() is False, "a mesa parada acordou a volta"
    mesa.servidor.tocar("alsa_output.fone_dela", "77")
    assert mesa.sub._a_mesa_do_som_mudou() is False, "o fluxo de fora da mesa acordou a volta"
    mesa.o_jogo_abre()
    assert mesa.sub._a_mesa_do_som_mudou() is True, "o fluxo do jogo não acordou a volta"
    mesa.sub._reconciliar(_Gerenciador())
    assert mesa.sub._a_mesa_do_som_mudou() is False, "a volta não anotou o que leu"
