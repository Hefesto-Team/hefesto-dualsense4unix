from __future__ import annotations

import asyncio
import hashlib
import math
from array import array
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.profiles import formas_de_haptica as formas
from hefesto_dualsense4unix.profiles import loader as loader_module
from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc
from hefesto_dualsense4unix.profiles.loader import save_profile
from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale
from hefesto_dualsense4unix.profiles.schema import (
    HAPTICA_PCT_PADRAO,
    MOTOR_PCT_PADRAO,
    ControllerOverrides,
    ControllerRumbleOverride,
    MatchAny,
    Profile,
)
from hefesto_dualsense4unix.utils import xdg_paths
from tests.unit.apoio_cada_motor_tem_o_seu_multiplicador import BRANCO, _Handlers

QUATRO = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")
TAXA = formas.TAXA
PEDACO = round(0.04 * TAXA)
EXPLOSAO_S = 2.1
GOLPES_S = (0.6, 1.3, 3.0)
DURACAO_S = 4.0


def _envelope(t: np.ndarray, inicio: float, tau: float) -> np.ndarray:
    d = t - inicio
    return np.where(d >= 0, np.exp(-np.clip(d, 0, None) / tau), 0.0)


def _musica(t: np.ndarray) -> np.ndarray:
    acorde = sum(0.06 * np.sin(2 * np.pi * f * t) for f in (220.0, 277.2, 329.6, 440.0))
    return acorde + 0.12 * np.sin(2 * np.pi * (55.0 + 27.5 * (np.floor(t) % 2)) * t)


def _efeitos(t: np.ndarray) -> np.ndarray:
    ruido = np.random.default_rng(11)
    sinal = np.zeros_like(t)
    for inicio in GOLPES_S:
        sinal += 0.5 * _envelope(t, inicio, 0.04) * ruido.standard_normal(len(t))
        sinal += 0.4 * _envelope(t, inicio, 0.08) * np.sin(2 * np.pi * 70.0 * (t - inicio))
    return sinal + _envelope(t, EXPLOSAO_S, 0.6) * (
        0.5 * np.sin(2 * np.pi * 45.0 * (t - EXPLOSAO_S)) + 0.2 * ruido.standard_normal(len(t)))


def _pcm(sinal: np.ndarray) -> bytes:
    quadros = np.stack([sinal, sinal], axis=1)
    return np.clip(np.rint(quadros * 32767), -32768, 32767).astype("<i2").tobytes()


def _cena(nome: str) -> bytes:
    t = np.arange(int(TAXA * DURACAO_S)) / TAXA
    return _pcm({"musica": _musica, "efeitos": _efeitos}[nome](t))


class _AltoFalante:
    def __init__(self) -> None:
        self.recebido: dict[str, array[float]] = {}

    def o_jogo_manda_a_haptica(self, _uniq: str) -> bool:
        return False

    def tocar_o_corpo(
        self, uniq: str, amostras: Any, lado: str = "centro", *, fonte: str = ""
    ) -> bool:
        self.recebido.setdefault(uniq, array("f")).extend(amostras)
        return True


class _Pad:
    backend = "uinput"
    game_open = True
    ff_last_sent = (0, 0)
    ff_nao_nulo_count = 0

    def __init__(self) -> None:
        self.visto_ha_s: dict[str, float] = {}


def _mesa(
    monkeypatch: pytest.MonkeyPatch, vibra_com: dict[str, str],
    donos: tuple[str, ...] = QUATRO, pedidos: tuple[str, ...] = (),
) -> Any:
    receita = tv.Receita(som_no_corpo_escolhido=True)
    monkeypatch.setattr(tv, "receita_ativa", lambda _d: receita)
    monkeypatch.setattr(tv, "estilo_ativo", lambda _d: None)
    monkeypatch.setattr(tv, "_controle_na_economia", lambda _u: False)
    monkeypatch.setattr(tv, "escolhas_ativas", lambda _d: {
        u.replace(":", ""): formas.SOM_NO_CORPO for u in donos})
    monkeypatch.setattr(tv, "vibra_com_ativa", lambda _d: {
        u.replace(":", ""): v for u, v in vibra_com.items()})
    pads = {u: _Pad() for u in QUATRO}
    leitor = SimpleNamespace(snapshot=lambda: SimpleNamespace(
        l2_raw=0, r2_raw=0, buttons_pressed=frozenset(), lx=128, ly=128, rx=128, ry=128))
    alto_falante = _AltoFalante()
    daemon = SimpleNamespace(
        controller=SimpleNamespace(primary_uniq=QUATRO[0]),
        _last_state=SimpleNamespace(l2_raw=0, r2_raw=0, buttons_pressed=frozenset(),
                                    raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128),
        _gamepad_device=pads[QUATRO[0]],
        _coop_manager=SimpleNamespace(_players={
            u: SimpleNamespace(vpad=pads[u], reader=leitor) for u in QUATRO[1:]}),
        _alto_falante_subsystem=alto_falante,
        display_authority="game",
    )
    motor = tv.TatoVivo(tv.atuadores_de_producao(daemon))
    motor.haptica_do_jogo = tv.haptica_do_jogo_do(daemon)
    daemon._tato_vivo = motor
    motor.ouvido = SimpleNamespace(comecar=lambda: None, tirar=lambda: [], ouvindo=True)
    for uniq in pedidos:
        motor.de_fora.corpo.pedir("imersao", uniq, tv.PedidoDoCorpo(som_no_corpo=0.6), 10_000)
    passo = tv.Passo(daemon, motor)
    passo(0.0)
    return SimpleNamespace(passo=passo, alto_falante=alto_falante)


def _tocar(mesa: Any, pcm: bytes) -> dict[str, np.ndarray]:
    agora = 0.0
    for de in range(0, len(pcm), PEDACO * 4):
        mesa.passo.alimentar_o_corpo(pcm[de:de + PEDACO * 4])
        agora += tv.INTERVALO_S
        mesa.passo(agora)
    return {u: np.asarray(a, dtype=float) for u, a in mesa.alto_falante.recebido.items()}


def _o_caminho_de_antes(pcm: bytes) -> bytes:
    filtro, teto = formas.FiltroDoCorpo(), formas.TetoDoCorpo()
    saida = array("f")
    for de in range(0, len(pcm), PEDACO * 4):
        saida.extend(teto.passar(filtro.processar(pcm[de:de + PEDACO * 4])))
    return saida.tobytes()


def _rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0


def _db(janelas: tuple[tuple[float, float], ...], a: np.ndarray, b: np.ndarray) -> float:
    def energia(x: np.ndarray) -> float:
        return math.sqrt(sum(_rms(x[int(i * TAXA):int(f * TAXA)]) ** 2 for i, f in janelas))
    return 20 * math.log10(energia(a) / energia(b))


@pytest.mark.parametrize("vibra_com", [{}, {u: formas.VIBRA_COM_TUDO for u in QUATRO}])
def test_no_padrao_os_quatro_recebem_o_corpo_byte_a_byte_igual_ao_de_antes(
    monkeypatch: pytest.MonkeyPatch, vibra_com: dict[str, str],
) -> None:
    pcm = _cena("musica")[: int(TAXA * 1.0) * 4] + _cena("efeitos")[: int(TAXA * 1.0) * 4]
    recebido = _tocar(_mesa(monkeypatch, vibra_com), pcm)
    esperado = hashlib.md5(_o_caminho_de_antes(pcm)).hexdigest()
    assert sorted(recebido) == sorted(QUATRO)
    for uniq in QUATRO:
        assert hashlib.md5(recebido[uniq].astype(np.float32).tobytes()).hexdigest() == esperado


def test_so_efeitos_tira_a_musica_so_de_quem_escolheu_e_a_explosao_segue_inteira(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    escolha = {QUATRO[0]: formas.VIBRA_COM_SO_EFEITOS, QUATRO[2]: formas.VIBRA_COM_SO_EFEITOS,
               QUATRO[3]: formas.VIBRA_COM_TUDO}
    musica = _tocar(_mesa(monkeypatch, escolha), _cena("musica"))
    for so in (QUATRO[0], QUATRO[2]):
        for tudo in (QUATRO[1], QUATRO[3]):
            assert _rms(musica[so]) < 0.1 * _rms(musica[tudo]), (so, tudo)
    efeitos = _tocar(_mesa(monkeypatch, escolha), _cena("efeitos"))
    explosao = ((EXPLOSAO_S, EXPLOSAO_S + 0.7),)
    golpes = tuple((g, g + 0.25) for g in GOLPES_S)
    for so in (QUATRO[0], QUATRO[2]):
        assert _db(explosao, efeitos[so], efeitos[QUATRO[1]]) > -1.0
        assert _db(golpes, efeitos[so], efeitos[QUATRO[1]]) > -1.0


def test_o_corpo_pedido_pela_extensao_segue_a_escolha_de_cada_controle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    escolha = {QUATRO[3]: formas.VIBRA_COM_SO_EFEITOS}
    musica = _tocar(_mesa(monkeypatch, escolha, donos=QUATRO[:2], pedidos=QUATRO[2:]),
                    _cena("musica"))
    assert sorted(musica) == sorted(QUATRO)
    assert _rms(musica[QUATRO[3]]) < 0.1 * _rms(musica[QUATRO[2]])
    assert _rms(musica[QUATRO[2]]) == pytest.approx(0.6 * _rms(musica[QUATRO[1]]), rel=1e-3)


def test_a_escolha_de_quem_nao_toca_nao_liga_o_separador(monkeypatch: pytest.MonkeyPatch) -> None:
    fora = "aa:bb:cc:00:00:09"
    pcm = _cena("musica")[: int(TAXA * 1.0) * 4]
    mesa = _mesa(monkeypatch, {fora: formas.VIBRA_COM_SO_EFEITOS})
    recebido = _tocar(mesa, pcm)
    esperado = hashlib.md5(_o_caminho_de_antes(pcm)).hexdigest()
    assert mesa.passo._filtro_so_dos_efeitos is None
    for uniq in QUATRO:
        assert hashlib.md5(recebido[uniq].astype(np.float32).tobytes()).hexdigest() == esperado


def test_o_perfil_guarda_a_escolha_por_controle() -> None:
    perfil = Profile(name="Ensaio", match=MatchAny(), controllers={
        QUATRO[0]: ControllerOverrides(rumble=ControllerRumbleOverride(
            vibra_com=formas.VIBRA_COM_SO_EFEITOS)),
        QUATRO[1]: ControllerOverrides(rumble=ControllerRumbleOverride(vibra_com="musica")),
    })
    assert tv.vibra_com_do_perfil(perfil) == {
        QUATRO[0].replace(":", ""): formas.VIBRA_COM_SO_EFEITOS}
    assert "vibra_com" not in ControllerRumbleOverride(vibra_com="musica").model_dump()
    assert ControllerRumbleOverride(vibra_com=formas.VIBRA_COM_SO_EFEITOS).model_dump()[
        "vibra_com"] == formas.VIBRA_COM_SO_EFEITOS


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _dir)
    monkeypatch.setattr(xdg_paths, "profiles_dir", _dir)
    return alvo


def _o_que_vale_para_o_branco() -> ControllerOverrides | None:
    vale = o_que_vale(loader_module.load_profile("Ensaio"))
    return (vale.controllers or {}).get(opc.chave_no_perfil(vale, BRANCO))


def _rumble_do_disco() -> ControllerRumbleOverride | None:
    dele = _o_que_vale_para_o_branco()
    return dele.rumble if dele is not None else None


def test_o_servico_grava_a_escolha_e_o_padrao_apaga_a_chave(perfis: Path) -> None:
    save_profile(Profile(name="Ensaio", match=MatchAny()))
    h = _Handlers(ativo="Ensaio", primario=BRANCO)
    resposta = asyncio.run(h._handle_rumble_motores_set(
        {"uniq": BRANCO, "vibra_com": formas.VIBRA_COM_SO_EFEITOS}))
    assert resposta["vibra_com"] == formas.VIBRA_COM_SO_EFEITOS
    rumble = _rumble_do_disco()
    assert rumble is not None and rumble.vibra_com == formas.VIBRA_COM_SO_EFEITOS
    resposta = asyncio.run(h._handle_rumble_motores_set(
        {"uniq": BRANCO, "vibra_com": formas.VIBRA_COM_TUDO}))
    assert resposta["vibra_com"] == formas.VIBRA_COM_TUDO
    rumble = _rumble_do_disco()
    assert rumble is None or rumble.vibra_com is None
    with pytest.raises(ValueError, match="vibra_com"):
        asyncio.run(h._handle_rumble_motores_set({"uniq": BRANCO, "vibra_com": "musica"}))


def test_o_gesto_no_jogo_vence_o_computador_ate_com_o_valor_de_fabrica(perfis: Path) -> None:
    save_profile(Profile(name="Ensaio", match=MatchAny()))
    opc.gravar("vibracao", {"rumble": {
        "haptica": 100, "motor_forte_pct": 60, "vibra_com": formas.VIBRA_COM_SO_EFEITOS}},
        uniq=BRANCO)
    opc.gravar("sensores", {"sensores": {"giroscopio": False}}, uniq=BRANCO)
    herdado = _o_que_vale_para_o_branco()
    assert herdado is not None and herdado.rumble is not None and herdado.sensores is not None
    assert (herdado.rumble.haptica, herdado.rumble.motor_forte_pct) == (100, 60)
    assert herdado.sensores.giroscopio is False

    h = _Handlers(ativo="Ensaio", primario=BRANCO)
    resposta = asyncio.run(h._handle_rumble_motores_set({
        "uniq": BRANCO, "haptica_pct": HAPTICA_PCT_PADRAO, "forte_pct": MOTOR_PCT_PADRAO,
        "vibra_com": formas.VIBRA_COM_TUDO}))
    assert resposta["gravado"] is True
    assert (resposta["haptica_pct"], resposta["vibra_com"]) == (
        HAPTICA_PCT_PADRAO, formas.VIBRA_COM_TUDO)
    vale = _rumble_do_disco()
    assert vale is not None
    assert (vale.haptica, vale.motor_forte_pct, vale.vibra_com) == (
        HAPTICA_PCT_PADRAO, MOTOR_PCT_PADRAO, formas.VIBRA_COM_TUDO), (
        "o gesto respondeu o valor de fábrica e o do computador seguiu valendo no jogo")

    asyncio.run(h._handle_sensor_set({"uniq": BRANCO, "giroscopio": True}))
    dele = _o_que_vale_para_o_branco()
    assert dele is not None and dele.sensores is not None
    assert dele.sensores.giroscopio is True, "o giroscópio ligado no jogo voltou ao do computador"

    do_computador = opc.o_computador().controles[opc.chave(BRANCO) or ""]
    assert do_computador.rumble is not None and do_computador.rumble.haptica == 100
    assert do_computador.sensores is not None and do_computador.sensores.giroscopio is False
