from __future__ import annotations

import asyncio
from array import array
from types import MappingProxyType, SimpleNamespace
from typing import Any, cast

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon import ganho_da_haptica
from hefesto_dualsense4unix.daemon.protocolo_do_ipc import CODE_INVALID_PARAMS
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.mods.manifesto import o_que_a_permissao_deixa, permissao_valida
from hefesto_dualsense4unix.mods.porta import (
    CODE_O_JOGO_ESCREVE,
    CODE_SEM_PERMISSAO,
    Porta,
    _Credencial,
)
from tests.unit import apoio_o_gatilho_toca_o_tipo_no_lado_dele as mesa_mod
from tests.unit import apoio_o_servico_em_repouso_espera_quem_consome as repouso_mod
from tests.unit.apoio_a_porta_liga_o_som_no_corpo import _pela_porta
from tests.unit.apelidos_de_mentira import ApelidosQueLembram

P = mesa_mod.P
EXT = tv.PREFIXO_DA_EXTENSAO + "vibra"
GOLPE = {"golpes": [[0, 1000, 60, 1.0]], "repete": False}


class _Tocador(mesa_mod._Tocador):
    def __init__(self) -> None:
        super().__init__()
        self.corpo: list[tuple[str, int]] = []
        self.nivel = (0, 0)
        self.dono = ""
        self.vivo = False

    def levar(self, fraco: int, forte: int, **_kw: Any) -> None:
        self.nivel = (fraco, forte)

    def calar(self) -> None:
        self.nivel = (0, 0)

    def levar_o_corpo(
        self, amostras: array[float], lado: str, *, sink: str, dono: str, fonte: str = ""
    ) -> None:
        self.corpo.append((lado, len(amostras)))


class _Cena:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, **mesa: Any) -> None:
        monkeypatch.setattr(mesa_mod, "_Tocador", _Tocador)
        self.mesa = mesa_mod._Mesa(monkeypatch, **mesa)
        self.tocadores = cast("dict[str, _Tocador]", self.mesa.tocadores)
        self.fonte = tv.ligar_a_fonte_de_fora(self.mesa.daemon, self.mesa.motor.de_fora)
        monkeypatch.setattr(self.fonte, "secao_cala", lambda _origem, _canal, _uniq: False)
        self.levar_o_rumble: list[tuple[str, int, int]] = []
        original = self.mesa.alto.levar_o_rumble

        def espiar(uniq: str, fraco: int, forte: int, **kw: Any) -> bool:
            self.levar_o_rumble.append((uniq, fraco, forte))
            return original(uniq, fraco, forte, **kw)

        monkeypatch.setattr(self.mesa.alto, "levar_o_rumble", espiar)
        self.fonte.registrar(EXT, "golpe", tv.padrao_de(GOLPE))

    def tocar(self, uniq: str, lado: str = tv.LADO_ESQUERDO, ate_s: float = 1.0) -> None:
        assert self.fonte.tocar(EXT, uniq, lado, "golpe", 1.0, None, 0.0, ate_s).vale

    def andar(self, de: float, ate: float) -> None:
        t = de
        while t <= ate + 1e-9:
            self.fonte.andar(t)
            t += tv.INTERVALO_S

    def motores(self, uniq: str) -> list[tuple[int, int]]:
        return [(forte, fraco) for u, fraco, forte in self.mesa.backend.rumble if u == uniq]

    def cede(self, uniq: str, cedendo: bool) -> None:
        alto = self.mesa.alto
        alto._vaga_da_ponte = MappingProxyType(
            {**alto._vaga_da_ponte, uniq: SimpleNamespace(cedendo=cedendo)})


def _radio(monkeypatch: pytest.MonkeyPatch, **mesa: Any) -> _Cena:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.RADIO_COM_PONTE}, **mesa)
    cena.cede(P[0], False)
    return cena


def test_o_radio_que_passa_a_ceder_no_meio_do_toque_cai_no_motor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _radio(monkeypatch)
    cena.tocar(P[0])
    cena.andar(0.0, 0.2)
    assert cena.tocadores[P[0]].corpo, "com fatia o toque vai pelo corpo"
    assert not any(cena.motores(P[0]))
    cena.cede(P[0], True)
    cena.andar(0.3, 0.6)
    assert (P[0], 0, 255) in cena.levar_o_rumble, "o rádio sem fatia deixou o toque mudo"


def test_o_jogo_no_endpoint_cai_nos_lados_e_nunca_apaga_o_rumble_do_jogo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    tocador = cena.tocadores[P[0]]
    cena.tocar(P[0], tv.LADO_DIREITO)
    cena.andar(0.0, 0.1)
    corpo_antes = len(tocador.corpo)
    assert corpo_antes and not tocador.lados
    cena.mesa.alto._aparelhos_com_jogo = frozenset({cena.mesa.alto._aparelho_de[P[0]]})
    cena.andar(0.2, 0.5)
    assert len(tocador.corpo) == corpo_antes, "o corpo seguiu tocando por cima do jogo"
    assert (0, 255) in tocador.lados, "o toque da extensão sumiu com o jogo no endpoint"
    assert cena.levar_o_rumble == [], "caiu por levar_o_rumble e apagou o rumble do jogo"
    assert not any(cena.motores(P[0]))
    cena.mesa.alto._aparelhos_com_jogo = frozenset()
    cena.andar(0.6, 0.7)
    assert tocador.lados[-1] == (0, 0), "o jogo saiu do endpoint e o nível dos lados ficou"
    assert len(tocador.corpo) > corpo_antes, "o toque não voltou ao corpo"


def test_ao_fim_do_toque_o_nivel_dos_lados_volta_a_zero_e_o_outro_lado_segue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    tocador = cena.tocadores[P[0]]
    cena.mesa.alto._aparelhos_com_jogo = frozenset({cena.mesa.alto._aparelho_de[P[0]]})
    cena.tocar(P[0], tv.LADO_ESQUERDO, ate_s=0.3)
    cena.tocar(P[0], tv.LADO_DIREITO, ate_s=1.0)
    cena.andar(0.0, 0.2)
    assert tocador.lados[-1] == (255, 255)
    cena.andar(0.3, 0.5)
    assert tocador.lados[-1] == (0, 255), "o lado que acabou segurou o outro, ou ficou preso"
    cena.andar(0.6, 1.2)
    assert tocador.lados[-1] == (0, 0), "o motor ficou preso depois do último toque"


def test_o_toque_nos_lados_soma_ao_padrao_do_gatilho_e_nao_o_apaga(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    tocador = cena.tocadores[P[0]]
    cena.mesa.alto._aparelhos_com_jogo = frozenset({cena.mesa.alto._aparelho_de[P[0]]})
    gatilho = tv.saida_dos_padroes(cena.mesa.daemon)
    cena.tocar(P[0], tv.LADO_DIREITO, ate_s=0.3)
    gatilho(P[0], 0, 120)
    cena.andar(0.0, 0.2)
    assert tocador.lados[-1] == (120, 255), "o toque apagou o padrão do gatilho, ou o contrário"
    cena.andar(0.3, 0.5)
    assert tocador.lados[-1] == (120, 0), "o fim do toque calou o padrão do gatilho"
    gatilho(P[0], 0, 0)
    assert tocador.lados[-1] == (0, 0)


@pytest.mark.parametrize("quando", ["forca_zero", "nativo"])
def test_forca_zero_e_modo_nativo_nao_caem_em_nenhum_caminho(
    monkeypatch: pytest.MonkeyPatch, quando: str,
) -> None:
    nativo = quando == "nativo"
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO},
                 chip=mesa_mod.NATIVO if nativo else mesa_mod.SONY,
                 forca=0 if quando == "forca_zero" else 80)
    tocador = cena.tocadores[P[0]]
    cena.mesa.alto._aparelhos_com_jogo = frozenset()
    if nativo:
        assert not cena.fonte.tocar(EXT, P[0], tv.LADO_ESQUERDO, "golpe", 1.0, None, 0.0, 1.0).vale
    else:
        cena.tocar(P[0])
    cena.andar(0.0, 0.5)
    assert not tocador.corpo and not tocador.lados
    assert not any(cena.motores(P[0])) and cena.levar_o_rumble == []


def _haptica_do_jogo(cena: _Cena, *uniqs: str) -> None:
    alto = cena.mesa.alto
    marcas = frozenset(alto._aparelho_de[u] for u in uniqs)
    alto._aparelhos_com_jogo = alto._aparelhos_com_haptica_do_jogo = marcas


def test_o_jogo_com_haptica_propria_cala_o_toque_da_extensao_so_no_controle_dele(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.RADIO_COM_PONTE})
    cena.cede(P[1], False)
    meu, outro = cena.tocadores[P[0]], cena.tocadores[P[1]]
    cena.tocar(P[0], tv.LADO_DIREITO)
    cena.tocar(P[1], tv.LADO_DIREITO)
    cena.andar(0.0, 0.1)
    assert meu.corpo and outro.corpo
    corpo_antes, outro_antes = len(meu.corpo), len(outro.corpo)
    _haptica_do_jogo(cena, P[0])
    cena.andar(0.2, 0.5)
    assert len(meu.corpo) == corpo_antes, "o toque da extensão somou à háptica do jogo"
    assert not any(meu.lados), "o toque caiu nos lados por cima da háptica do jogo"
    assert cena.levar_o_rumble == [] and not any(cena.motores(P[0]))
    assert len(outro.corpo) > outro_antes, "o jogo de um controle calou o toque do outro"
    recusa = cena.fonte.tocar(EXT, P[0], tv.LADO_ESQUERDO, "golpe", 1.0, None, 0.6, 1.0)
    assert (recusa.vale, recusa.motivo) == (False, tv.MOTIVO_HAPTICA_DO_JOGO)
    _haptica_do_jogo(cena)
    cena.tocar(P[0], tv.LADO_DIREITO)
    cena.andar(0.6, 0.8)
    assert len(meu.corpo) > corpo_antes, "o fluxo do jogo saiu e o toque não voltou"


def test_a_vibracao_da_extensao_cede_a_haptica_do_jogo_e_solta_o_que_ja_vibrava(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.CABO})
    devolvidos: list[str] = []
    assert cena.fonte.pedir(EXT, "vibracao", P[0], {tv.LADO_ESQUERDO: 0.8}, 0.0, ate_s=60.0,
                            ao_vencer=lambda: devolvidos.append(P[0])).vale
    _haptica_do_jogo(cena, P[0])
    cena.fonte.andar(0.1)
    assert devolvidos == [P[0]], "a vibração pedida antes do jogo seguiu por cima da dele"

    async def roteiro(pedir: Any) -> list[dict[str, Any]]:
        return [await pedir("vibracao.set", {"uniq": u, "fraco": 0, "forte": 200}) for u in P[:2]]

    recusada, aceita = _pela_porta(cena.fonte, roteiro, ["escrever:vibracao"])
    assert recusada["error"]["data"] == {
        "vence": tv.ORIGEM_DO_JOGO, "canal": "vibracao", "motivo": tv.MOTIVO_HAPTICA_DO_JOGO}
    assert aceita["result"] == {"status": "ok"}


def _quatro(monkeypatch: pytest.MonkeyPatch) -> _Cena:
    cena = _Cena(monkeypatch, conexoes={
        P[0]: mesa_mod.CABO, P[1]: mesa_mod.CABO, P[2]: mesa_mod.RADIO_COM_PONTE,
        P[3]: mesa_mod.CABO}, familias={P[3]: mesa_mod.PRO})
    monkeypatch.setattr(
        ganho_da_haptica.GANHO, "pct", lambda uniq: 0 if uniq == P[1] else 80)
    cena.cede(P[2], False)
    return cena


def test_a_resposta_do_corpo_ligar_diz_o_desfecho_de_cada_controle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _quatro(monkeypatch)
    cena.cede(P[2], True)

    async def roteiro(pedir: Any) -> list[dict[str, Any]]:
        return [(await pedir("corpo.ligar", {"uniq": u, "som_no_corpo": 0.5, "ate_ms": 500}))
                ["result"] for u in P]

    respostas = _pela_porta(cena.fonte, roteiro, ["escrever:corpo"])
    assert respostas == [
        {"status": "ok", "corpo": "tocando"},
        {"status": "ok", "corpo": "cedeu", "motivo": "forca_zero"},
        {"status": "ok", "corpo": "cedeu", "motivo": "radio_cede"},
        {"status": "ok", "corpo": "cedeu", "motivo": "sem_endpoint"},
    ]


def test_o_jogo_no_endpoint_e_o_controle_sem_aparelho_chegam_na_resposta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _quatro(monkeypatch)
    alto = cena.mesa.alto
    alto._aparelhos_com_jogo = frozenset({alto._aparelho_de[P[0]]})
    alto._aparelho_de = MappingProxyType(
        {u: m for u, m in alto._aparelho_de.items() if u != P[2]})

    async def roteiro(pedir: Any) -> list[dict[str, Any]]:
        return [(await pedir("corpo.ligar", {"uniq": u, "som_no_corpo": 0.5, "ate_ms": 500}))
                ["result"] for u in (P[0], P[2])] + [
            await pedir("corpo.ligar", {"uniq": P[0], "gatilhos": {"tipo": "tranco", "forca": 0.5},
                                        "ate_ms": 500})]

    jogo, sem_aparelho, so_gatilhos = _pela_porta(cena.fonte, roteiro, ["escrever:corpo"])
    assert jogo == {"status": "ok", "corpo": "cedeu", "motivo": "jogo_no_endpoint"}
    assert sem_aparelho == {"status": "ok", "corpo": "cedeu", "motivo": "sem_aparelho"}
    assert so_gatilhos["result"] == {"status": "ok"}, "sem Som no corpo pedido não há desfecho"


def test_os_quatro_juntos_cada_um_cai_pelo_seu_caminho(monkeypatch: pytest.MonkeyPatch) -> None:
    cena = _quatro(monkeypatch)
    for uniq in P:
        cena.tocar(uniq)
    cena.andar(0.0, 0.2)
    cena.cede(P[2], True)
    cena.andar(0.3, 0.5)
    t = cena.tocadores
    assert t[P[0]].corpo and not any(cena.motores(P[0]))
    assert not t[P[1]].corpo and not any(cena.motores(P[1])), "a Força 0 caiu no motor"
    assert (P[2], 0, 255) in cena.levar_o_rumble
    assert not any(cena.motores(P[3])), "o Pro não tem corpo e não leva a queda"


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def _chave(uniq: str | None) -> str:
    return norm_mac(uniq or "") or ""


class _Caixa:
    def __init__(self, estado: dict[str, dict[str, Any]]) -> None:
        self.estado = {_chave(u): dict(e) for u, e in estado.items()}
        self.escritas: list[tuple[str, int, bool]] = []
        self.soltas: list[str] = []
        self.fora: set[str] = set()

    def de(self, uniq: str) -> dict[str, Any]:
        return self.estado[_chave(uniq)]

    def poe(self, uniq: str, estado: dict[str, Any]) -> None:
        self.estado[_chave(uniq)] = estado

    def speaker_state_for(self, uniq: str | None = None) -> dict[str, Any] | None:
        achado = None if _chave(uniq) in self.fora else self.estado.get(_chave(uniq))
        return None if achado is None else dict(achado)

    def set_speaker_volume(
        self, volume: int | None = None, *, muted: bool | None = None, uniq: str | None = None,
        rota: int | None = None,
    ) -> bool:
        assert uniq is not None and volume is not None
        if _chave(uniq) in self.fora:
            return False
        self.estado[_chave(uniq)] = {"volume": volume, "muted": bool(muted) or volume == 0}
        self.escritas.append((_chave(uniq), volume, bool(muted)))
        return True

    def release_speaker_volume(self, *, uniq: str | None = None) -> bool:
        assert uniq is not None
        self.estado.pop(_chave(uniq), None)
        self.soltas.append(_chave(uniq))
        return True


def _com_caixa(
    monkeypatch: pytest.MonkeyPatch, cena: _Cena, estado: dict[str, dict[str, Any]],
) -> tuple[_Caixa, _Relogio]:
    caixa = _Caixa(estado)
    for nome in ("speaker_state_for", "set_speaker_volume", "release_speaker_volume"):
        monkeypatch.setattr(cena.mesa.backend, nome, getattr(caixa, nome), raising=False)
    relogio = _Relogio()
    cena.fonte.relogio = relogio
    return caixa, relogio


def _pedir(cena: _Cena, uniq: str, ate_ms: int = 2000, **pedido: Any) -> None:
    cena.fonte.alto_falante.pedir(
        tv.PREFIXO_DA_EXTENSAO + "baixinho", uniq, tv.PedidoDoAltoFalante(**pedido), ate_ms)
    cena.fonte.andar(0.0)


def test_a_fonte_pedida_vale_por_cima_da_da_tela_e_solta_sem_apagar_a_da_tela(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    _com_caixa(monkeypatch, cena, {})
    alto = cena.mesa.alto
    assert alto.escolher_a_fonte(P[0], "mix")
    _pedir(cena, P[0], fonte=tv.FONTE_JOGO)
    assert alto.fonte_escolhida(P[0]) == "sfx", "o pedido da extensão não valeu"
    _pedir(cena, P[0])
    assert alto.fonte_escolhida(P[0]) == "mix", "o pedido solto apagou a escolha da tela"
    assert alto._fonte_viva[P[0].replace(":", "")] == "mix"


def test_o_volume_pedido_volta_ao_que_estava_ao_soltar_ao_vencer_o_prazo_e_na_saida(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.CABO,
                                        P[2]: mesa_mod.CABO})
    caixa, relogio = _com_caixa(monkeypatch, cena, {
        P[0]: {"volume": 255, "muted": False}, P[1]: {"volume": 200, "muted": False},
        P[2]: {"volume": 90, "muted": True}})
    for uniq in P[:3]:
        _pedir(cena, uniq, volume=0.2, fonte=tv.FONTE_JOGO)
    assert [caixa.de(u)["volume"] for u in P[:3]] == [51, 51, 51]
    assert not cena.fonte.ociosa(), "o laço repousou com pedido de alto-falante vivo"
    _pedir(cena, P[0])
    relogio.agora += 3.0
    cena.fonte.andar(1.0)
    cena.fonte.esquecer(tv.PREFIXO_DA_EXTENSAO + "baixinho")
    cena.fonte.andar(2.0)
    assert [caixa.de(u) for u in P[:3]] == [
        {"volume": 255, "muted": False}, {"volume": 200, "muted": False},
        {"volume": 90, "muted": True}], "o volume ficou preso"
    assert caixa.soltas == []
    assert cena.fonte.ociosa(), "o laço não repousou depois de soltar tudo"


def test_o_volume_que_a_tela_mexeu_no_meio_do_pedido_fica(monkeypatch: pytest.MonkeyPatch) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.CABO})
    caixa, _ = _com_caixa(monkeypatch, cena, {
        P[0]: {"volume": 255, "muted": False}, P[1]: {"volume": 255, "muted": False}})
    _pedir(cena, P[0], volume=0.2)
    _pedir(cena, P[1], volume=0.2)
    caixa.poe(P[0], {"volume": 130, "muted": False})
    caixa.poe(P[1], {"volume": 51, "muted": True})
    _pedir(cena, P[0])
    _pedir(cena, P[1])
    assert caixa.de(P[0]) == {"volume": 130, "muted": False}, "desfez o volume da tela"
    assert caixa.de(P[1]) == {"volume": 51, "muted": True}, "desmutou o que a tela mutou"


def test_o_controle_sem_volume_conhecido_devolve_a_posse_ao_soltar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    caixa, _ = _com_caixa(monkeypatch, cena, {})
    _pedir(cena, P[0], volume=0.5)
    assert caixa.de(P[0])["volume"] == 128
    _pedir(cena, P[0])
    assert caixa.soltas == [_chave(P[0])] and _chave(P[0]) not in caixa.estado


def test_duas_extensoes_no_mesmo_controle_valem_a_fonte_mais_larga_e_o_volume_mais_alto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    caixa, _ = _com_caixa(monkeypatch, cena, {P[0]: {"volume": 255, "muted": False}})
    a, b = tv.PREFIXO_DA_EXTENSAO + "a", tv.PREFIXO_DA_EXTENSAO + "b"
    cena.fonte.alto_falante.pedir(a, P[0], tv.PedidoDoAltoFalante("jogo", 0.2), 2000)
    cena.fonte.alto_falante.pedir(b, P[0], tv.PedidoDoAltoFalante("tudo", 0.6), 2000)
    cena.fonte.andar(0.0)
    assert cena.mesa.alto.fonte_escolhida(P[0]) == "mix" and caixa.de(P[0])["volume"] == 153
    cena.fonte.esquecer(b)
    cena.fonte.andar(1.0)
    assert cena.mesa.alto.fonte_escolhida(P[0]) == "sfx" and caixa.de(P[0])["volume"] == 51
    cena.fonte.esquecer(a)
    cena.fonte.andar(2.0)
    assert caixa.de(P[0])["volume"] == 255


def test_quatro_controles_cada_um_com_o_seu_pedido_e_o_pro_cede_sem_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _quatro(monkeypatch)
    caixa, _ = _com_caixa(monkeypatch, cena, {u: {"volume": 255, "muted": False} for u in P})

    async def roteiro(pedir: Any) -> list[Any]:
        respostas = [await pedir("alto_falante.ligar", {
            "uniq": u, "fonte": "tudo" if i % 2 else "jogo", "volume": 0.1 * (i + 1),
            "ate_ms": 2000})for i, u in enumerate(P)]
        cena.fonte.andar(0.0)
        respostas.append({u: dict(caixa.de(u)) for u in P})
        return respostas

    *respostas, estado = _pela_porta(cena.fonte, roteiro, ["escrever:alto_falante"])
    assert [r["result"] for r in respostas] == [
        {"status": "ok", "alto_falante": "valendo"}, {"status": "ok", "alto_falante": "valendo"},
        {"status": "ok", "alto_falante": "valendo"},
        {"status": "ok", "alto_falante": "cedeu", "motivo": "sem_endpoint"}]
    assert [estado[u]["volume"] for u in P] == [26, 51, 77, 255], "o Pro não tem alto-falante nosso"
    assert cena.mesa.alto._fonte_pedida.keys() == {_chave(u) for u in P[:3]}
    assert [cena.mesa.alto.fonte_escolhida(u) for u in P[:3]] == ["sfx", "mix", "sfx"]
    cena.fonte.andar(1.0)
    assert [caixa.de(u)["volume"] for u in P] == [255, 255, 255, 255], (
        "a porta fechou e a extensão saiu: o volume tinha de voltar")
    assert [cena.mesa.alto.fonte_escolhida(u) for u in P[:3]] == ["sfx"] * 3


def test_a_porta_recusa_sem_permissao_no_nativo_e_com_pedido_torto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO}, chip=mesa_mod.NATIVO)
    _com_caixa(monkeypatch, cena, {P[0]: {"volume": 255, "muted": False}})
    pedido = {"uniq": P[0], "volume": 0.5, "ate_ms": 500}

    async def roteiro(pedir: Any) -> list[dict[str, Any]]:
        return [await pedir("alto_falante.ligar", pedido),
                await pedir("alto_falante.ligar", {**pedido, "fonte": "mix"}),
                await pedir("alto_falante.ligar", {"uniq": P[0], "volume": 0.5})]

    nativo, torta, sem_prazo = _pela_porta(cena.fonte, roteiro, ["escrever:alto_falante"])
    assert nativo["error"]["code"] == CODE_O_JOGO_ESCREVE
    assert [torta["error"]["code"], sem_prazo["error"]["code"]] == [CODE_INVALID_PARAMS] * 2

    async def sem_a_permissao(pedir: Any) -> list[dict[str, Any]]:
        return [await pedir("alto_falante.ligar", pedido)]

    (recusa,) = _pela_porta(cena.fonte, sem_a_permissao, ["escrever:corpo"])
    assert recusa["error"]["code"] == CODE_SEM_PERMISSAO
    assert not cena.fonte.alto_falante.em_curso()


def test_o_volume_fora_de_zero_a_um_e_a_fonte_torta_recusam_com_a_frase(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    _com_caixa(monkeypatch, cena, {P[0]: {"volume": 255, "muted": False}})

    async def roteiro(pedir: Any) -> list[dict[str, Any]]:
        base = {"uniq": P[0], "ate_ms": 500}
        return [await pedir("alto_falante.ligar", {**base, "volume": 2}),
                await pedir("alto_falante.ligar", {**base, "fonte": "mix"}),
                await pedir("alto_falante.ligar", {**base, "ate_ms": 20000, "volume": 0.5})]

    alto, torta, longa = _pela_porta(cena.fonte, roteiro, ["escrever:alto_falante"])
    assert [r["error"]["code"] for r in (alto, torta, longa)] == [CODE_INVALID_PARAMS] * 3
    assert "volume" in alto["error"]["message"] and "jogo ou tudo" in torta["error"]["message"]


def test_a_permissao_nova_tem_frase_para_quem_instala() -> None:
    assert permissao_valida("escrever:alto_falante")
    assert o_que_a_permissao_deixa("escrever:alto_falante") != "escrever:alto_falante"


def test_o_controle_sem_aparelho_cede_sem_aparelho_e_nada_se_escreve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    caixa, _ = _com_caixa(monkeypatch, cena, {P[0]: {"volume": 255, "muted": False}})
    alto = cena.mesa.alto
    alto._aparelho_de = MappingProxyType({})

    async def roteiro(pedir: Any) -> list[Any]:
        resposta = await pedir("alto_falante.ligar", {"uniq": P[0], "volume": 0.1, "ate_ms": 500})
        cena.fonte.andar(0.0)
        return [resposta, caixa.escritas]

    resposta, escritas = _pela_porta(cena.fonte, roteiro, ["escrever:alto_falante"])
    assert resposta["result"] == {
        "status": "ok", "alto_falante": "cedeu", "motivo": "sem_aparelho"}
    assert escritas == []


def test_o_volume_zero_da_extensao_volta_ao_que_estava_ao_soltar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.RADIO_COM_PONTE})
    cena.cede(P[1], False)
    caixa, _ = _com_caixa(monkeypatch, cena, {
        P[0]: {"volume": 200, "muted": False}, P[1]: {"volume": 90, "muted": True}})
    for uniq in P[:2]:
        _pedir(cena, uniq, volume=0.0)
    assert [caixa.de(u) for u in P[:2]] == [{"volume": 0, "muted": True}] * 2
    for uniq in P[:2]:
        _pedir(cena, uniq)
    assert [caixa.de(u) for u in P[:2]] == [
        {"volume": 200, "muted": False}, {"volume": 90, "muted": True}], (
        "o volume 0 da extensão ficou preso depois de soltar")


def test_o_controle_que_sai_e_volta_recebe_o_pedido_de_novo_e_solta_no_que_era(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.RADIO_COM_PONTE})
    cena.cede(P[1], False)
    caixa, _ = _com_caixa(monkeypatch, cena, {
        P[0]: {"volume": 200, "muted": False}, P[1]: {"volume": 180, "muted": False}})
    for uniq in P[:2]:
        _pedir(cena, uniq, ate_ms=10000, volume=0.2, fonte=tv.FONTE_TUDO)
    jogadores = cena.mesa.daemon._coop_manager._players
    jogador = jogadores.pop(P[1])
    caixa.fora.add(_chave(P[1]))
    cena.fonte.andar(1.0)
    jogadores[P[1]] = jogador
    caixa.fora.discard(_chave(P[1]))
    caixa.poe(P[1], {"volume": 255, "muted": False})
    cena.fonte.andar(2.0)
    assert [caixa.de(u)["volume"] for u in P[:2]] == [51, 51], (
        "o controle que voltou ficou no volume da adoção")
    assert cena.mesa.alto.fonte_escolhida(P[1]) == "mix"
    for uniq in P[:2]:
        _pedir(cena, uniq)
    assert [caixa.de(u)["volume"] for u in P[:2]] == [200, 180]
    assert [cena.mesa.alto.fonte_escolhida(u) for u in P[:2]] == ["sfx", "sfx"]


def test_o_pedido_do_alto_falante_acorda_o_laco_de_repouso(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    async def roteiro(mesa: Any) -> list[int]:
        contas = []
        for uniq in repouso_mod.UNIQS:
            await asyncio.sleep(0.4)
            mesa.motor.de_fora.alto_falante.pedir(
                repouso_mod.EXT, uniq, tv.PedidoDoAltoFalante(tv.FONTE_JOGO, 0.2), 200)
            contas.append(await mesa.contar(0.15))
        return contas

    contas = repouso_mod._correr(roteiro, monkeypatch)
    assert all(c >= 4 for c in contas), f"o pedido esperou o passo de repouso ({contas} tiques)"


def test_o_controle_que_cede_nao_acende_o_som_na_janela(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any,
) -> None:
    cena = _quatro(monkeypatch)
    _com_caixa(monkeypatch, cena, {u: {"volume": 255, "muted": False} for u in P})

    async def escritor(_m: str, _p: dict[str, Any]) -> Any:
        return {"status": "ok"}

    porta = Porta(tmp_path / "m.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P[0],
                  arbitro=lambda: cena.fonte, apelidos=ApelidosQueLembram())
    sessao = _Credencial("baixinho", 1, frozenset({"escrever:alto_falante"}))
    respostas = [porta._ligar_o_alto_falante(sessao, {"uniq": u, "volume": 0.2, "ate_ms": 500})
                 for u in (P[3], P[0])]
    assert [r.get("alto_falante") for r in respostas] == ["cedeu", "valendo"]
    assert set(porta._escritas["baixinho"]) == {P[0]}, "o Pro cedeu e a janela acendeu o som nele"
