"""O-DESLIGADO-DEIXA-O-JOGO-DECIDIR-01 — o gatilho: UMA entrada, que diz o que faz.

A foto de 03/10/2026 ~18h20 (aba Gatilhos, P1, L2): a lista do modo oferecia
`—` e `Desligado`, que pareciam a mesma entrada. A regra de produto, ~18h15:
os controles obedecem quando o jogo manda, e na ausência disso o perfil ganha.
Então o «Desligado» do gatilho é «O jogo decide» (desde 06/10/2026, por ordem de produto, o rótulo
é o «—», o nenhum efeito de toda lista; a regra é a mesma): sem jogo pintando, o
gatilho fica como o controle vem de fábrica (`trigger.reset`), e o que o jogo
pintar chega. A chave no perfil continua `Off` (a forma do perfil não muda); o
lado do daemon, que não trava o campo quando ele é `Off`, é do conjunto Microfone.

AS MORDIDAS:

* devolva o rótulo «Desligado» ao «—» (`ROTULO_DO_SEM_IMERSAO` do pacote) →
  `test_ha_uma_entrada_de_o_jogo_decide_e_nenhuma_de_desligado` reprova;
* devolva o `—` escondido ao lado do nenhum efeito → `test_o_travessao_e_uma_linha_so_da_lista`
  reprova, nos oito campos e na lista que o pacote monta;
* troque o `Off` do gesto por `trigger_set` → a prova do gesto em `a03.PROVAS`
  (`test_os_botoes_tem_dono`) reprova;
* devolva o `return` puro da graça em `uhid_gamepad._replicate_from_output` →
  `test_o_jogo_decide_o_efeito_da_graca_chega_e_o_perfil_nao_o_apaga` reprova.
"""
from __future__ import annotations

import pathlib
import re
import sys
from typing import Any

import pytest

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import trigger_effects
from hefesto_dualsense4unix.integrations.uhid_gamepad import (
    UHID_OPEN,
    UHID_START,
    UhidDualSense,
)
from tests.unit.test_o_jogo_manda_e_na_ausencia_o_perfil_ganha import (
    BLOCO_DO_JOGO,
    EFEITO_DO_PERFIL,
    MAC_1,
    SEM_EFEITO,
    UNIQ_1,
    _controle,
)
from tests.unit.test_uhid_replica import (
    _blueprint,
    _Clock,
    _edge_report,
    _evento,
    _FakeFd,
    _output_event,
)
from tests.unit.uhid_de_mentira import trocar_o_os_do_uhid

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

_SELECT = re.compile(r'<select[^>]*class="g2-imersao"[^>]*>(?P<dentro>.*?)</select>', re.S)
_OPCAO = re.compile(r"<option(?P<attrs>[^>]*)>(?P<texto>[^<]*)</option>")


def _listas_do_ensaio() -> list[str]:
    from hefesto_dualsense4unix.interface import onde

    doc = onde.pagina("03-gatilhos.html").read_text(encoding="utf-8")
    return [m.group("dentro") for m in _SELECT.finditer(doc)]


def _listas_do_pacote() -> list[str]:
    import pacotes  # noqa: F401
    from pacotes import a03_gatilhos

    return [a03_gatilhos.html_das_opcoes_de_imersao()]


def _visiveis(dentro: str) -> list[str]:
    """O que a lista MOSTRA: as opções sem `hidden`."""
    return [m.group("texto") for m in _OPCAO.finditer(dentro)
            if "hidden" not in m.group("attrs")]


@pytest.mark.parametrize("fonte", [_listas_do_ensaio, _listas_do_pacote])
def test_ha_uma_entrada_de_o_jogo_decide_e_nenhuma_de_desligado(fonte) -> None:
    listas = fonte()
    assert listas, "nenhuma lista de modo encontrada"
    for dentro in listas:
        vistas = _visiveis(dentro)
        assert vistas.count("—") == 1 and "Sem efeito" not in vistas, vistas
        assert len(vistas) > 10, "a lista do efeito do gatilho veio vazia"
        assert "Desligado" not in vistas, (
            "o «Desligado» voltou à lista: o gatilho tem duas palavras para a mesma coisa")


@pytest.mark.parametrize("fonte", [_listas_do_ensaio, _listas_do_pacote])
def test_o_travessao_e_uma_linha_so_da_lista(fonte) -> None:
    """O «—» é o nenhum efeito: uma linha que se vê e se escolhe, e o lugar vazio a mostra."""
    for dentro in fonte():
        travessoes = [m for m in _OPCAO.finditer(dentro) if m.group("texto") == "—"]
        assert len(travessoes) == 1
        atributos = travessoes[0].group("attrs")
        assert 'value="sem_efeito"' in atributos, atributos
        assert "hidden" not in atributos and "disabled" not in atributos, atributos
        assert _visiveis(dentro).count("—") == 1


def test_o_gesto_e_o_rotulo_falam_a_mesma_coisa() -> None:
    import pacotes  # noqa: F401
    from pacotes import a03_gatilhos

    assert a03_gatilhos._rotulo_do_modo("Off") == a03_gatilhos.ROTULO_DO_JOGO_DECIDE
    assert "Desligado" not in a03_gatilhos.descricao_do_modo("Off")
    assert a03_gatilhos._rotulo_do_modo("Rigid") == "Rígido"



@pytest.fixture()
def fake_uhid(monkeypatch: pytest.MonkeyPatch) -> _FakeFd:
    fake = _FakeFd()

    def _write(data: bytes) -> int:
        fake.writes.append(data)
        return len(data)

    def _read() -> bytes:
        if not fake.reads:
            raise BlockingIOError
        return fake.reads.pop(0)

    trocar_o_os_do_uhid(monkeypatch, ao_escrever=_write, ao_ler=_read)
    return fake


def _vpad_ligado_ao_fisico(
    fake: _FakeFd, campos_do_perfil: dict[str, Any]
) -> tuple[bp.PyDualSenseController, Any, UhidDualSense, _Clock]:
    ctl, _no, handle = _controle(campos_do_usuario=campos_do_perfil)
    clock = _Clock()

    def _no_fisico(lado: str, bloco: bytes) -> None:
        ctl.set_game_trigger_for(MAC_1, "left" if lado == "left" else "right", bloco)

    pad = UhidDualSense(
        player=1, blueprint=_blueprint(), time_fn=clock, sleep_fn=lambda _s: None,
        trigger_sink=_no_fisico,
    )
    assert pad.start() is True
    fake.reads.append(_evento(UHID_START))
    fake.reads.append(_evento(UHID_OPEN))
    pad.pump_ff()
    return ctl, handle, pad, clock


def _o_jogo_escreve(fake: _FakeFd, pad: UhidDualSense, bloco: bytes) -> None:
    fake.reads.append(_output_event(_edge_report(flag0=0x04, trigger_r=bloco)))
    pad.pump_ff()


def test_o_jogo_decide_o_efeito_da_graca_chega_e_o_perfil_nao_o_apaga(
    fake_uhid: _FakeFd,
) -> None:
    """MORDIDA: a graça que descarta e o físico nunca tem o bloco (o jogo calou)."""
    ctl, handle, pad, clock = _vpad_ligado_ao_fisico(
        fake_uhid, {"trigger_right": trigger_effects.off()})
    clock.t = 0.2
    _o_jogo_escreve(fake_uhid, pad, BLOCO_DO_JOGO)
    assert handle._raw_trigger_right is None

    clock.t = 0.6
    pad.pump_ff()
    assert handle._raw_trigger_right == BLOCO_DO_JOGO

    with ctl._io_lock:
        ctl._desired_by_uniq[UNIQ_1] = bp._DesiredOutput(trigger_right=trigger_effects.off())
        ctl._stamp_owner_locked(UNIQ_1, ("trigger_right",), bp._LAYER_PROFILE)
    clock.t = 5.0
    pad.pump_ff()
    assert handle._raw_trigger_right == BLOCO_DO_JOGO


def test_o_sem_efeito_da_graca_e_ausencia_e_o_perfil_vale(fake_uhid: _FakeFd) -> None:
    ctl, handle, pad, clock = _vpad_ligado_ao_fisico(
        fake_uhid, {"trigger_right": EFEITO_DO_PERFIL})
    clock.t = 0.2
    _o_jogo_escreve(fake_uhid, pad, SEM_EFEITO)
    clock.t = 0.6
    pad.pump_ff()

    assert handle._raw_trigger_right is None
    with ctl._io_lock:
        assert ctl._merged_desired_for_key(MAC_1).trigger_right == EFEITO_DO_PERFIL
