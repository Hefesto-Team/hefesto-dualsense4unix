from __future__ import annotations

from types import SimpleNamespace

import pytest

from hefesto_dualsense4unix.core import roteador_de_movimento as rot
from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.profiles.schema import ProfileMovimentoConfig

_P1, _P2 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"
_GRAVIDADE = (0.0, 1.0, 0.0)
_TIQUE_S = 1.0 / 60.0
_GIRO_REAL = 30.0
_VIES = (0.0, 1.5, 0.0)


class _Mouse:
    def __init__(self) -> None:
        self.x = 0.0
        self.y = 0.0

    def emit_gyro_move(self, dx: float, dy: float) -> None:
        self.x += dx
        self.y += dy


class _Hub:
    def __init__(self, vies: dict[str, tuple[float, float, float]]) -> None:
        self.vies = vies
        self.real: dict[str, float] = dict.fromkeys(vies, 0.0)
        self.acumulado: dict[str, list[float]] = {u: [0.0, 0.0, 0.0] for u in vies}
        self.segundos: dict[str, float] = dict.fromkeys(vies, 0.0)

    def _cru(self, u: str) -> tuple[float, float, float]:
        v = self.vies[u]
        return (v[0], v[1] + self.real[u], v[2])

    def passar(self, segundos: float) -> None:
        for u in self.vies:
            for i, g in enumerate(self._cru(u)):
                self.acumulado[u][i] += g * segundos
            self.segundos[u] += segundos

    def aceleracao_do_movimento(self, _u: str) -> tuple[float, float, float]:
        return _GRAVIDADE

    def velocidade_do_movimento(self, u: str) -> tuple[float, float, float] | None:
        return self._cru(u) if u in self.vies else None

    def angulo_do_movimento(
        self, u: str
    ) -> tuple[tuple[float, float, float], float] | None:
        if u not in self.vies:
            return None
        a = self.acumulado[u]
        s = self.segundos[u]
        self.acumulado[u] = [0.0, 0.0, 0.0]
        self.segundos[u] = 0.0
        return (a[0], a[1], a[2]), s


class _Ensaio:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, vies: dict[str, tuple[float, float, float]],
                 zeros: dict[str, tuple[float, float, float]],
                 na_navegacao: bool = False) -> None:
        self.agora = 1000.0
        monkeypatch.setattr(gp, "time", SimpleNamespace(monotonic=lambda: self.agora))
        monkeypatch.setattr(REGISTRO, "estado", lambda _u: SimpleNamespace(
            giroscopio=True, acelerometro=True))
        self.store = SimpleNamespace()
        base = rot.montar(ProfileMovimentoConfig.model_validate(
            {"destino": rot.DESTINO_ANALOGICO_DIREITO}))
        self.na_navegacao = na_navegacao
        self.arranjo = base if na_navegacao else rot.para_o_cursor(base)
        rot.definir_ativo(self.store, self.arranjo)
        for u, z in zeros.items():
            rot.definir_o_zero(self.store, u, rot.ZeroDoControle(giro=z))
        self.hub = _Hub(vies)
        self.mouses = {u: _Mouse() for u in vies}

    def tique(self, uniq: str) -> None:
        self.agora += _TIQUE_S
        self.hub.passar(_TIQUE_S)
        daemon = SimpleNamespace(_garantir_sensor_hub=lambda: self.hub, store=self.store,
                                 _mouse_device=self.mouses[uniq])
        gp.aplicar_o_movimento(daemon, self.arranjo, uniq=uniq, lx=128, ly=128, rx=128,
                               ry=128, botoes=frozenset(), na_navegacao=self.na_navegacao)

    def ida_e_volta(self, uniq: str) -> tuple[float, float]:
        self.tique(uniq)
        self.hub.real[uniq] = _GIRO_REAL
        for _ in range(60):
            self.tique(uniq)
        na_ida = self.mouses[uniq].x
        self.hub.real[uniq] = -_GIRO_REAL
        for _ in range(60):
            self.tique(uniq)
        return na_ida, self.mouses[uniq].x


@pytest.mark.parametrize("navegacao", [False, True], ids=["primário", "modo-mouse"])
def test_ida_e_volta_com_o_zero_guardado_devolve_o_cursor_ao_lugar(
        monkeypatch: pytest.MonkeyPatch, navegacao: bool) -> None:
    b = _Ensaio(monkeypatch, {_P1: _VIES}, {_P1: _VIES}, navegacao)
    ida, soma = b.ida_e_volta(_P1)
    assert abs(ida) > 100.0, f"a ida quase não andou ({ida}): a régua mede outra coisa"
    assert abs(soma) < 0.02 * abs(ida), (
        f"o cursor voltou deslocado {soma:.1f} px de {ida:.1f} px: o ângulo não desconta o zero")


@pytest.mark.parametrize("navegacao", [False, True], ids=["primário", "modo-mouse"])
def test_sem_zero_guardado_os_pixels_sao_os_de_hoje(
        monkeypatch: pytest.MonkeyPatch, navegacao: bool) -> None:
    b = _Ensaio(monkeypatch, {_P1: _VIES}, {}, navegacao)
    ida, soma = b.ida_e_volta(_P1)
    esperado = rot.pixels((0.0, _VIES[1] * 2.0, 0.0), b.arranjo)[0]
    assert soma == pytest.approx(esperado, rel=0.05), (soma, esperado)
    assert abs(soma) > 0.02 * abs(ida), "sem zero o viés devia continuar na soma"


@pytest.mark.parametrize("navegacao", [False, True], ids=["primário", "modo-mouse"])
def test_cada_controle_desconta_o_proprio_vies(
        monkeypatch: pytest.MonkeyPatch, navegacao: bool) -> None:
    vies_p2 = (0.0, -2.5, 0.0)
    b = _Ensaio(monkeypatch, {_P1: _VIES, _P2: vies_p2}, {_P2: vies_p2}, navegacao)
    _, soma_p1 = b.ida_e_volta(_P1)
    ida_p2, soma_p2 = b.ida_e_volta(_P2)
    assert abs(soma_p2) < 0.02 * abs(ida_p2), soma_p2
    assert abs(soma_p1) > 0.1 * abs(ida_p2), (
        "o P1 não tem zero guardado e andou como o P2 calibrado")


def test_o_desconto_vale_nos_tres_eixos_do_giro() -> None:
    dono = SimpleNamespace()
    zero = (0.6, -2.4, 1.1)
    rot.definir_o_zero(dono, _P1, rot.ZeroDoControle(giro=zero))
    assert rot.angulo_do_tique(dono, _P1, (9.0, 9.0, 9.0), 10.0) is None
    descontado = rot.angulo_do_tique(dono, _P1, (9.0, 9.0, 9.0), 10.25)
    assert descontado == pytest.approx(
        (9.0 - 0.6 * 0.25, 9.0 + 2.4 * 0.25, 9.0 - 1.1 * 0.25))


def test_sem_zero_o_angulo_e_o_mesmo_objeto_e_o_acumulado_segue_descartado() -> None:
    dono = SimpleNamespace()
    angulo = (1.0, 2.0, 3.0)
    assert rot.angulo_do_tique(dono, _P1, angulo, 5.0) is None
    assert rot.angulo_do_tique(dono, _P1, angulo, 5.1) is angulo
    assert rot.angulo_do_tique(dono, _P1, angulo, 9.0) is None, "o silêncio longo é acumulado"


def test_o_ultimo_instante_da_drenagem_avanca_mesmo_sem_zero() -> None:
    dono = SimpleNamespace()
    rot.angulo_do_tique(dono, _P1, (0.0, 0.0, 0.0), 1.0)
    rot.angulo_do_tique(dono, _P1, (0.0, 0.0, 0.0), 1.2)
    rot.definir_o_zero(dono, _P1, rot.ZeroDoControle(giro=(0.0, 1.0, 0.0)))
    saida = rot.angulo_do_tique(dono, _P1, (0.0, 5.0, 0.0), 1.3)
    assert saida == pytest.approx((0.0, 5.0 - 0.1, 0.0))


