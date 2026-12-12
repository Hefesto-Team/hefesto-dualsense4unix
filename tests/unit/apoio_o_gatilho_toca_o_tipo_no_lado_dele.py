from __future__ import annotations

from types import MappingProxyType, SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import ganho_da_haptica
from hefesto_dualsense4unix.daemon.subsystems import alto_falante as af
from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao as pv
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv

P = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(1, 5))
CABO, RADIO_COM_PONTE, RADIO_SEM_PONTE = "cabo", "radio_com_ponte", "radio_sem_ponte"
CALADO, RUMBLE, ENDPOINT = "calado", "rumble", "endpoint"
SONY, XBOX, NINTENDO, STEAM, NAVEGACAO, NATIVO = (
    "dualsense", "xbox", "nintendo", "steam", "navegacao", "nativo")
DUALSENSE, EDGE, PRO, OITO_BITDO = "dualsense", "edge", "pro", "8bitdo"
APPID = 9900010
_RECEITA = tv.Receita(padroes_escolhidos=True)


class _Tocador:
    def __init__(self) -> None:
        self.lados: list[tuple[int, int]] = []

    def levar_os_lados(self, esquerdo: int, direito: int, *, sink: str, dono: str) -> None:
        self.lados.append((esquerdo, direito))


class _Backend:
    primary_uniq: str | None = None

    def __init__(self) -> None:
        self.rumble: list[tuple[str, int, int]] = []

    def set_rumble_for(self, uniq: str, fraco: int, forte: int) -> bool:
        self.rumble.append((uniq, fraco, forte))
        return True


def _pad(chip: str, *, jogo: str = CALADO) -> Any:
    backend = {SONY: "uhid", XBOX: "uinput", NINTENDO: "uinput"}.get(chip)
    if backend is None:
        return None
    visto = {"rumble": 0.1} if jogo == RUMBLE else {}
    if jogo == ENDPOINT:
        visto = {"audio_do_jogo": 0.1}
    return SimpleNamespace(backend=backend, game_open=True, visto_ha_s=visto)


class _Cabo:
    def __init__(self, donos: dict[str, str]) -> None:
        self.donos = donos

    def aparelhos(self) -> dict[str, Any]:
        return {m: SimpleNamespace(dono=d) for m, d in self.donos.items()}

    def leva_os_motores(self, _marca: str) -> bool:
        return True


class _Mesa:
    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, *, estilo: str | None = None, chip: str = SONY,
        conexoes: dict[str, str] | None = None, familias: dict[str, str] | None = None,
        forca: int = 80, jogo: str = CALADO, primario: str | None = None,
    ) -> None:
        conexoes = conexoes or {P[0]: CABO}
        familias = familias or {}
        monkeypatch.setattr(tv, "estilo_ativo", lambda _d: estilo)
        monkeypatch.setattr(tv, "_barras_dos_motores", lambda _d, _u: (100, 100))
        monkeypatch.setattr(ganho_da_haptica.GANHO, "pct", lambda _u: self.forca)
        self.forca = forca
        self.backend = _Backend()
        self.alto = af.AltoFalanteSubsystem()
        self.tocadores: dict[str, _Tocador] = {}
        self.no: list[tuple[str, int, int]] = []
        self._ligar_as_rotas(conexoes, familias, jogo)
        self.pads = {u: _pad(chip, jogo=jogo) for u in conexoes}
        primeiro = primario or next(iter(conexoes))
        self.backend.primary_uniq = primeiro
        jogadores = {
            u: SimpleNamespace(
                reader=SimpleNamespace(snapshot=lambda: None),
                vpad=self.pads[u], motion_reader=None,
                externo=familias.get(u) in (PRO, OITO_BITDO))
            for u in conexoes if u != primeiro
        }
        self.daemon = SimpleNamespace(
            controller=self.backend, _gamepad_device=self.pads[primeiro],
            _last_state=None, _motion_reader=None,
            _coop_manager=SimpleNamespace(_players=jogadores),
            _alto_falante_subsystem=self.alto,
            is_native_mode=lambda: chip in (STEAM, NATIVO),
            appid_em_cena=APPID,
        )
        self.tipos: dict[str, str | None] = {}
        self.jogo_aberto = True
        saida = tv.saida_dos_padroes(self.daemon)
        self.atuador = tv.AtuadorDosMotores(
            saida, lambda u: pv.padrao_que_vale(self.tipos.get(u), estilo),
            lambda _u: 1.0, lambda: estilo, saida.largar)
        self.motor = tv.TatoVivo([self.atuador])
        if chip == STEAM:
            self.motor.steam_input = frozenset({APPID})
        self.daemon._tato_vivo = self.motor
        monkeypatch.setattr(
            "hefesto_dualsense4unix.daemon.subsystems.gamepad.vibrar_o_externo",
            lambda _d, _m, u, fraco, forte: self.no.append((u, fraco, forte)) or (fraco, forte))

    def _ligar_as_rotas(
        self, conexoes: dict[str, str], familias: dict[str, str], jogo: str
    ) -> None:
        aparelhos: dict[str, str] = {}
        cabos: dict[str, str] = {}
        tocadores: dict[str, Any] = {}
        for uniq, conexao in conexoes.items():
            if familias.get(uniq) in (PRO, OITO_BITDO):
                continue
            marca = f"m{uniq[-2:]}"
            aparelhos[uniq] = marca
            nome = f"hefesto_haptica_{marca}"
            self.alto._endpoints[marca] = SimpleNamespace(module_id=1, nome=nome)
            self.tocadores[uniq] = tocadores[marca] = _Tocador()
            if conexao == CABO:
                cabos[marca] = uniq
            elif conexao == RADIO_COM_PONTE:
                self.alto._pontes[uniq] = SimpleNamespace(esta_de_pe=lambda: True)
                self.alto._leva_da_ponte = MappingProxyType(
                    {**self.alto._leva_da_ponte, uniq: True})
                self.alto._endpoint_da_ponte = MappingProxyType(
                    {**self.alto._endpoint_da_ponte, uniq: nome})
        self.alto._aparelho_de = MappingProxyType(aparelhos)
        self.alto._tocadores = MappingProxyType(tocadores)
        self.alto._cabo = _Cabo(cabos)
        if jogo == ENDPOINT:
            self.alto._aparelhos_com_jogo = frozenset(aparelhos.values())

    def estado_de(self, uniq: str) -> tv.EstadoDoCanal | None:
        for controle in tv.controles_do_daemon(self.daemon):
            if controle.uniq == uniq:
                return tv.estado_do_controle(controle, self.jogo_aberto, motores_no_audio=(
                    tv.rota_do_padrao(self.daemon, uniq) == pv.ROTA_AUDIO))
        return None

    def evento(self, uniq: str, lado: str, tipo: str = tv.TIPO_DEDO, t: float = 0.0) -> None:
        self.motor.anotar(tv.Evento(t, uniq, tipo, lado, 1.0))

    def correr(self, ate: float, desde: float = 0.0, receita: tv.Receita = _RECEITA) -> None:
        uniqs = tuple(c.uniq for c in tv.controles_do_daemon(self.daemon))
        t = desde
        while t <= ate + 1e-9:
            self.motor.tique(t, self.estado_de, receita, uniqs=uniqs)
            t += tv.INTERVALO_S

    def saidas(self, uniq: str) -> list[tuple[int, int]]:
        tocador = self.tocadores.get(uniq)
        pcm = list(tocador.lados) if tocador is not None else []
        report = [(forte, fraco) for u, fraco, forte in self.backend.rumble if u == uniq]
        no = [(forte, fraco) for u, fraco, forte in self.no if u == uniq]
        return pcm + report + no


MESAS = (
    (CABO, CABO, CABO, CABO),
    (CABO, CABO, CABO, RADIO_COM_PONTE),
    (RADIO_SEM_PONTE, CABO, RADIO_COM_PONTE, CABO),
    (CABO, RADIO_COM_PONTE, RADIO_COM_PONTE, RADIO_SEM_PONTE),
    (RADIO_COM_PONTE, RADIO_SEM_PONTE, RADIO_COM_PONTE, RADIO_SEM_PONTE),
)


