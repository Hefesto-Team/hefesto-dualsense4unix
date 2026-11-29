"""O-TATO-VIVO-CABE-NO-RADIO-01: o tiro e a luz cedem ao governador do rádio, por controle.

Decisão proposta (29/11/2026, por delegação, a validar):
``D-2911-O-TATO-VIVO-CEDE-AO-RADIO-POR-CONTROLE``: com a ponte do rádio de um controle cedendo
ao governador, o evento novo não abre escrita ``0x31`` naquele controle nos canais do gatilho
(arma e rajada), da luz e dos motores; a cessão é por controle, nunca global, e o que já está
escrito segue a sua volta. No cabo não há fatia e nada muda.

**A causa, lida no fonte:** só o caminho do dedo (``AtuadorDoDedo``) consultava ``radio_cede``;
a arma, a luz e os padrões dos motores escreviam um ``0x31`` a cada evento com a ponte já no
teto. A cura está no funil do motor (``TatoVivo.tique``), que cobre todo atuador que declara
``cede_ao_radio``.

Sem aparelho: o relógio é injetado e o backend é de mentira. Endereços da faixa forjada.
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core.trigger_effects import TriggerMode
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as bta

P1 = "aa:bb:cc:00:00:41"
P2 = "aa:bb:cc:00:00:42"
P3 = "aa:bb:cc:00:00:43"
P4 = "aa:bb:cc:00:00:44"
QUATRO = (P1, P2, P3, P4)
COR = (0, 0, 160)
_RECEITA = tv.Receita(
    gatilho_no_ritmo=True, reacao_ao_tiro="pulsa", padroes_escolhidos=True
)


class Mesa:
    """Os três backends que o tiro toca, anotando quem escreveu em quem."""

    def __init__(self) -> None:
        self.blocos: list[tuple[str, str]] = []
        self.cores: list[tuple[str, tuple[int, int, int]]] = []
        self.motores: list[tuple[str, int, int]] = []
        self.devolvidas: list[str] = []
        self.cedem: set[str] = set()

    def gatilho(self, uniq: str, lado: str, _bloco: bytes) -> bool:
        self.blocos.append((uniq, lado))
        return True

    def pintar(self, uniq: str, cor: tuple[int, int, int]) -> bool:
        self.cores.append((uniq, cor))
        return True

    def cor_de(self, _uniq: str) -> tuple[int, int, int]:
        return COR

    def devolver(self, uniq: str) -> bool:
        self.devolvidas.append(uniq)
        return True

    def escrever_motores(self, uniq: str, fraco: int, forte: int) -> bool:
        self.motores.append((uniq, fraco, forte))
        return True

    def quem_escreveu(self) -> set[str]:
        return (
            {u for u, _ in self.blocos}
            | {u for u, _ in self.cores}
            | {u for u, *_ in self.motores}
        )


def _motor(mesa: Mesa) -> tv.TatoVivo:
    motor = tv.TatoVivo([
        tv.AtuadorDoGatilho(mesa.gatilho, mesa.devolver),
        tv.AtuadorDaLuz(mesa.pintar, mesa.cor_de, mesa.devolver),
        tv.AtuadorDosMotores(
            mesa.escrever_motores,
            lambda _u: "ressoar",
            lambda _u: 1.0,
        ),
    ])
    motor.radio_cede = lambda uniq: uniq in mesa.cedem
    return motor


def _jogo_calado(_uniq: str) -> tv.EstadoDoCanal:
    return tv.EstadoDoCanal(modo=tv.MODO_XBOX, ha_jogo=True)


def _atirar(motor: tv.TatoVivo, uniqs: tuple[str, ...], agora: float) -> None:
    for uniq in uniqs:
        motor.anotar(tv.Evento(agora, uniq, tv.TIPO_DEDO, tv.LADO_DIREITO))
    motor.tique(agora, _jogo_calado, _RECEITA, uniqs=uniqs)


def _correr(motor: tv.TatoVivo, uniqs: tuple[str, ...], de: float, ate: float) -> None:
    t = de
    while t <= ate:
        motor.tique(t, _jogo_calado, _RECEITA, uniqs=uniqs)
        t = round(t + tv.INTERVALO_S, 6)


def test_sem_cessao_os_quatro_escrevem_o_gatilho_a_luz_e_os_motores() -> None:
    """A régua não fica cega: sem ninguém cedendo, o tiro escreve nos três canais."""
    mesa = Mesa()
    _atirar(_motor(mesa), QUATRO, 0.0)
    assert {u for u, _ in mesa.blocos} == set(QUATRO)
    assert {u for u, _ in mesa.cores} == set(QUATRO)
    assert {u for u, *_ in mesa.motores} == set(QUATRO)


def test_o_controle_que_cede_nao_recebe_0x31_e_os_outros_seguem() -> None:
    """D-2911-O-TATO-VIVO-CEDE-AO-RADIO-POR-CONTROLE:
    MORDIDA: tire ``cede_ao_radio`` dos atuadores (ou o filtro do ``tique``) e veja P2 e P4."""
    mesa = Mesa()
    mesa.cedem = {P2, P4}
    motor = _motor(mesa)
    _atirar(motor, QUATRO, 0.0)
    assert mesa.quem_escreveu() == {P1, P3}
    assert motor.contadores["recusas_do_radio"] == 2 * 3


def test_a_cessao_e_por_controle_e_volta_quando_o_radio_respira() -> None:
    mesa = Mesa()
    mesa.cedem = {P2}
    motor = _motor(mesa)
    _atirar(motor, (P1, P2), 0.0)
    assert mesa.quem_escreveu() == {P1}
    mesa.cedem = set()
    _atirar(motor, (P1, P2), 3.0)
    assert {u for u, _ in mesa.blocos} == {P1, P2}
    assert {u for u, _ in mesa.cores} == {P1, P2}


def test_a_recusa_do_radio_nao_gasta_o_teto_do_controle() -> None:
    mesa = Mesa()
    mesa.cedem = {P2}
    motor = _motor(mesa)
    for i in range(tv.TETO_POR_CONTROLE + 5):
        _atirar(motor, (P2,), i * 0.001)
    assert motor.contadores["recusas_do_teto"] == 0
    assert motor.contadores["recusas_do_radio"] > 0
    assert mesa.quem_escreveu() == set()


def test_o_que_ja_estava_escrito_volta_mesmo_com_o_radio_cedendo() -> None:
    """A cessão só fecha a porta de entrada: o padrão acaba em zero e a luz devolve a cor."""
    mesa = Mesa()
    motor = _motor(mesa)
    _atirar(motor, (P1,), 0.0)
    assert mesa.motores and mesa.cores
    mesa.cedem = {P1}
    _correr(motor, (P1,), tv.INTERVALO_S, 3.0)
    assert mesa.motores[-1] == (P1, 0, 0), "o motor ficou ligado"
    assert P1 in mesa.devolvidas, "a luz não voltou ao perfil"
    assert motor.pendentes == {}


def test_o_dedo_segue_com_a_cessao_dele_e_o_funil_nao_a_conta_duas_vezes() -> None:
    """O dedo tem a cessão dele: o funil não conta o atuador que não declara ``cede_ao_radio``."""
    assert tv.AtuadorDoDedo.__dict__.get("cede_ao_radio") is None
    for classe in (tv.AtuadorDoGatilho, tv.AtuadorDaLuz, tv.AtuadorDosMotores):
        assert classe.cede_ao_radio is True


class _CorpoDeMentira:
    """Um canal que não escreve ``0x31`` (o corpo pelo tocador) e não declara ``cede_ao_radio``."""

    canal = tv.CANAL_HAPTICA

    def __init__(self) -> None:
        self.tocou: list[str] = []

    def responde_a(self, _evento: tv.Evento, _receita: tv.Receita) -> bool:
        return True

    def escrever(self, evento: tv.Evento, _receita: tv.Receita, _agora: float) -> float | None:
        self.tocou.append(evento.uniq)
        return None

    def devolver(self, _uniq: str, _agora: float) -> None:
        return None


def test_o_funil_so_tira_quem_declara_ceder() -> None:
    """MORDIDA: tire de ``pedem`` todo atuador quando o rádio cede e o corpo cala junto."""
    mesa = Mesa()
    corpo = _CorpoDeMentira()
    motor = _motor(mesa)
    motor.atuadores.append(corpo)
    mesa.cedem = {P2}
    _atirar(motor, (P1, P2), 0.0)
    assert corpo.tocou == [P1, P2]
    assert mesa.quem_escreveu() == {P1}


def test_radio_que_nao_responde_conta_como_nao_cedendo() -> None:
    mesa = Mesa()
    motor = _motor(mesa)

    def quebrado(_uniq: str) -> bool:
        raise RuntimeError("o governador caiu")

    motor.radio_cede = quebrado
    _atirar(motor, (P1,), 0.0)
    assert mesa.quem_escreveu() == {P1}


def _daemon_de_mentira(cedendo: set[str]) -> Any:
    alto_falante = SimpleNamespace(
        _chave_do_rumble=lambda uniq: None if uniq == P4 else uniq,
        _o_radio_cede=lambda chave: chave in cedendo,
    )
    return SimpleNamespace(_alto_falante_subsystem=alto_falante)


@pytest.mark.parametrize("uniq", QUATRO)
def test_a_cessao_de_producao_pergunta_ao_alto_falante_pela_chave_do_controle(uniq: str) -> None:
    cede = tv.radio_cede_do(_daemon_de_mentira({P1, P2, P3, P4}))
    assert cede(uniq) is (uniq != P4), "o controle sem chave na mesa nunca cede"


def test_sem_alto_falante_a_cessao_de_producao_nunca_cede() -> None:
    assert tv.radio_cede_do(SimpleNamespace())(P1) is False


def test_o_motor_de_producao_sobe_com_a_cessao_ligada() -> None:
    """O fio entre o funil e o governador: ``start_tato_vivo`` liga ``radio_cede`` no motor."""
    daemon = SimpleNamespace(_tasks=[], **vars(_daemon_de_mentira({P1})))

    async def subir() -> Any:
        tv.start_tato_vivo(daemon)
        for tarefa in daemon._tasks:
            tarefa.cancel()
        await asyncio.gather(*daemon._tasks, return_exceptions=True)
        return daemon._tato_vivo

    motor = asyncio.run(subir())
    assert motor.radio_cede(P1) is True
    assert motor.radio_cede(P2) is False


RAIZ = Path(__file__).resolve().parents[2]
ENSAIOS = RAIZ / "scripts" / "ensaios"
TAG_ESTADO = af.tag_tlv(bta.BLOCO_SET_STATE)


def _instrumento() -> ModuleType:
    if str(ENSAIOS) not in sys.path:
        sys.path.insert(0, str(ENSAIOS))
    apelido = "instrumento_o_tato_vivo_no_bloco_da_ponte"
    especie = importlib.util.spec_from_file_location(
        apelido, ENSAIOS / "o_tato_vivo_no_bloco_da_ponte.py"
    )
    assert especie is not None and especie.loader is not None
    modulo = importlib.util.module_from_spec(especie)
    sys.modules[apelido] = modulo
    especie.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def ens() -> ModuleType:
    return _instrumento()


def _common_do_0x36(quadro: bytes) -> bytes | None:
    pos = af.POS_TAG_CONTROLE_COMBINADO
    fim = len(quadro) - af.CRC_BYTES
    while pos < fim and quadro[pos]:
        tamanho = quadro[pos + 1]
        if quadro[pos] == TAG_ESTADO:
            return bytes(quadro[pos + 2 : pos + 2 + tamanho])
        pos += 2 + tamanho
    return None


class Firmware:
    """O aparelho de mentira: lê o ``0x31`` e o ``0x36`` com o CRC e as validades que o real lê.

    ``le_o_0x10_do_0x36=False`` é o firmware que ignora o gatilho dentro do ``0x36``.
    """

    def __init__(
        self, *, le_o_0x10_do_0x36: bool = True, engole_crc: bool = False,
        cego: bool = False, surdo_ao_0x31: bool = False,
    ) -> None:
        self.le_o_0x10_do_0x36 = le_o_0x10_do_0x36
        self.engole_crc = engole_crc
        self.cego = cego
        self.surdo_ao_0x31 = surdo_ao_0x31
        self.efeito = 0
        self.escritos: list[bytes] = []

    def _aplicar(self, common: bytes) -> None:
        if common[0] & rep.VALID_FLAG0_RIGHT_TRIGGER_FFB:
            self.efeito = 0x2 if common[10] == TriggerMode.WEAPON else 0x0

    def escrever(self, saida: bytes) -> None:
        self.escritos.append(saida)
        if saida[0] == rep.BT_REPORT_ID:
            assert len(saida) == rep.BT_REPORT_LEN
            if self.surdo_ao_0x31:
                return
            crc = int.from_bytes(saida[-4:], "little")
            if crc != rep.bt_crc32(saida[:-4]) and not self.engole_crc:
                return
            self._aplicar(saida[3 : 3 + rep.COMMON_LEN])
            return
        assert saida[0] == af.DEGRAU_COMBINADO
        crc = int.from_bytes(saida[-4:], "little")
        if crc != rep.bt_crc32(saida[:-4], seed=rep.BT_CRC_SEED) and not self.engole_crc:
            return
        common = _common_do_0x36(saida)
        if self.le_o_0x10_do_0x36 and common is not None:
            self._aplicar(common[: rep.COMMON_LEN])

    def ler_efeito(self, espera: float) -> int | None:
        entrada = bytearray(rep.BT_REPORT_LEN)
        entrada[0] = rep.BT_REPORT_ID
        entrada[2 + 47] = 0 if self.cego else self.efeito
        entrada[-4:] = rep.bt_crc32(
            entrada[:-4], seed=rep.BT_INPUT_CRC_SEED
        ).to_bytes(4, "little")
        _ens()
        efeito: int | None = sys.modules["a_sequencia_do_radio"].efeito_do_r2(bytes(entrada))
        return efeito


def _ens() -> ModuleType:
    return sys.modules.get("instrumento_o_tato_vivo_no_bloco_da_ponte") or _instrumento()


def test_o_aparelho_que_le_o_0x10_do_0x36_obedece(ens: ModuleType) -> None:
    medida = ens.medir(Firmware(), espera=0)
    assert medida.instrumento_vale
    assert medida.veredito == ens.OBEDECE


def test_o_aparelho_que_ignora_o_0x10_do_0x36_nao_obedece(ens: ModuleType) -> None:
    medida = ens.medir(Firmware(le_o_0x10_do_0x36=False), espera=0)
    assert medida.instrumento_vale
    assert medida.veredito == ens.NAO_OBEDECE


@pytest.mark.parametrize(
    "firmware",
    [Firmware(engole_crc=True), Firmware(cego=True), Firmware(surdo_ao_0x31=True)],
    ids=["engole-o-crc", "cego", "positivo-mudo"],
)
def test_instrumento_que_nao_separa_os_pontos_e_inconclusivo(
    ens: ModuleType, firmware: Firmware
) -> None:
    assert ens.medir(firmware, espera=0).veredito == ens.INCONCLUSIVO


def test_o_controle_negativo_sai_com_o_crc_estragado_e_so_ele(ens: ModuleType) -> None:
    """MORDIDA: tire o ``pkt[-1] ^= 0xFF`` de ``quadro_0x36`` e o negativo sai com o CRC certo."""
    firmware = Firmware()
    medida = ens.medir(firmware, espera=0)
    assert medida.crc_do_negativo_errado
    estragados = [
        q for q in firmware.escritos
        if q[0] == af.DEGRAU_COMBINADO
        and int.from_bytes(q[-4:], "little") != rep.bt_crc32(q[:-4], seed=rep.BT_CRC_SEED)
    ]
    assert len(estragados) == 1


def test_o_quadro_do_caso_leva_o_r2_no_0x10_e_o_crc_certo(ens: ModuleType) -> None:
    quadro = ens.quadro_0x36(True, 12)
    assert len(quadro) == af.TAMANHO_DO_DEGRAU[af.DEGRAU_COMBINADO]
    assert ens.crc_do_0x36_confere(quadro)
    common = _common_do_0x36(quadro)
    assert common is not None
    assert common[0] & rep.VALID_FLAG0_RIGHT_TRIGGER_FFB
    assert common[10] == TriggerMode.WEAPON
    desligado = _common_do_0x36(ens.quadro_0x36(False, 13))
    assert desligado is not None and desligado[10] != TriggerMode.WEAPON


def test_o_gatilho_termina_desligado_mesmo_se_a_medida_falha(ens: ModuleType) -> None:
    class Quebra(Firmware):
        def ler_efeito(self, espera: float) -> int | None:
            if len(self.escritos) >= 4:
                raise OSError("o rádio caiu")
            return super().ler_efeito(espera)

    firmware = Quebra()
    with pytest.raises(OSError):
        ens.medir(firmware, espera=0)
    assert firmware.escritos[-1][0] == rep.BT_REPORT_ID
    assert firmware.efeito == 0


def test_o_em_seco_sai_antes_de_tocar_o_aparelho(
    ens: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """MORDIDA: leve o ``if args.em_seco`` para depois do cabeçalho e o broker é tocado."""

    def tocou(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("o em seco tocou o broker, o daemon ou a mesa")

    for nome in ("abrir_no_hidraw", "cabecalho_do_instrumento", "estado_do_daemon",
                 "alvos_da_mesa"):
        monkeypatch.setattr(ens, nome, tocou)
    monkeypatch.setattr(sys, "argv", ["o_tato_vivo_no_bloco_da_ponte.py", "--em-seco"])
    assert ens.main() == 0
    quadros = [linha for linha in capsys.readouterr().out.splitlines() if " id 0x" in linha]
    assert [linha.rsplit("CRC", 1)[1].strip() for linha in quadros] == [
        "certo", "certo", "ERRADO", "certo"]
