"""LUZ-DO-MIC-01, PEÇA C — a luz do microfone diz QUEM TE ESCUTA."""

from __future__ import annotations

import asyncio
import contextlib
import sys
import threading
import time
import types
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.daemon.subsystems import luz_do_mic as mod

UM = "aabbcc0000f1"
OUTRO = "aabbcc0000f2"


class _Controle:
    """Backend dublado com as QUATRO portas que o laço toca."""

    def __init__(
        self,
        *,
        uniqs: list[str],
        mudo: dict[str, bool | None] | None = None,
        bateria: dict[str, int] | None = None,
    ) -> None:
        self.uniqs = list(uniqs)
        self.mudo: dict[str, bool | None] = mudo or {}
        self.bateria: dict[str, int] = bateria or {}
        self.conectados: set[str] = set(uniqs)
        self.posse: dict[str, bool | None] = {}
        self.escritas: list[tuple[str | None, int | None]] = []
        self.escritas_na_volta: list[int] = []
        self.escritas_esmagadas: list[Any] = []
        self.mudos_escritos: list[Any] = []
        self.voltas = 0

    def set_microphone_led(self, aceso: bool | int | None, *, uniq: str | None = None) -> bool:
        self.escritas.append((uniq, aceso))
        self.escritas_na_volta.append(self.voltas)
        return True

    def microphone_mute_for(self, uniq: str | None = None) -> bool | None:
        return self.posse.get(uniq if uniq is not None else "")

    def set_mic_led(self, aceso: Any, *, uniq: str | None = None) -> bool:
        self.escritas_esmagadas.append((uniq, aceso))
        return True

    def set_microphone_mute(self, muted: Any, *, uniq: str | None = None) -> bool:
        self.mudos_escritos.append((uniq, muted))
        return True

    def audio_status_for(self, uniq: str | None = None) -> dict[str, bool] | None:
        valor = self.mudo.get(uniq if uniq is not None else "")
        if valor is None:
            return None
        return {"fone_plugado": False, "mic_externo": False, "mic_mudo": valor}

    def describe_controllers(self) -> list[dict[str, object]]:
        self.voltas += 1
        return [
            {
                "index": i,
                "connected": u in self.conectados,
                "transport": "usb",
                "is_primary": i == 0,
                "uniq": u,
                "battery_pct": self.bateria.get(u),
            }
            for i, u in enumerate(self.uniqs)
        ]


class _Daemon:
    def __init__(self, controller: _Controle) -> None:
        self.bus = EventBus()
        self.controller = controller
        self._parando = False
        self._tasks: list[asyncio.Task[Any]] = []
        self.no_executor: list[str] = []

    def _is_stopping(self) -> bool:
        return self._parando

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        self.no_executor.append(getattr(fn, "__name__", str(fn)))
        await asyncio.sleep(0)
        return fn(*args)


@pytest.fixture(autouse=True)
def _ensaio(monkeypatch: pytest.MonkeyPatch) -> None:
    """Encolhe as cadências, e deixa o MUNDO do lado de fora."""
    monkeypatch.setattr(mod, "REDE_S", 0.001)
    monkeypatch.setattr(mod, "SEM_RETRATO_S", 0.001)
    monkeypatch.setattr(mod, "SEM_RESPOSTA_ATE_SOLTAR_S", 0.05)
    monkeypatch.setattr(mod, "_fontes_para", lambda _uniqs, _mesa: {})
    for caminho in (mod.MODULO_DE_QUEM_OUVE, mod.MODULO_DO_NIVEL):
        monkeypatch.setitem(sys.modules, caminho, types.ModuleType(caminho))


class _MedidorFalso:
    """Dublê da PEÇA B **com a forma real**: `seguir` + `captando` + `parar`."""

    def __init__(self, responder: Any) -> None:
        self._responder = responder
        self.seguidos: list[dict[str, str]] = []
        self.parado = False

    def seguir(self, alvos: Any) -> None:
        self.seguidos.append(dict(alvos))

    def captando(self) -> dict[str, Any]:
        seguidos = list(self.seguidos[-1]) if self.seguidos else []
        return {u: v for u, v in self._responder(seguidos).items() if u in seguidos}

    def parar(self) -> None:
        self.parado = True


def _pecas(
    monkeypatch: pytest.MonkeyPatch,
    *,
    ouvintes: Any = None,
    captando: Any = None,
) -> _MedidorFalso | None:
    """Planta as peças A e B em `sys.modules`, do jeito que o laço as procura."""
    def _fontes_para(uniqs: list[str], _mesa: list[str]) -> dict[str, str]:
        return {u: f"fonte-de-{u}" for u in uniqs}

    monkeypatch.setattr(mod, "_fontes_para", _fontes_para)
    if ouvintes is not None:
        peca_a = types.ModuleType(mod.MODULO_DE_QUEM_OUVE)
        peca_a.quem_ouve_agora = ouvintes  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, mod.MODULO_DE_QUEM_OUVE, peca_a)
    if captando is None:
        return None
    medidor = _MedidorFalso(captando)
    peca_b = types.ModuleType(mod.MODULO_DO_NIVEL)
    peca_b.NivelDoMicrofone = lambda: medidor  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, mod.MODULO_DO_NIVEL, peca_b)
    return medidor


async def _rodar(
    daemon: _Daemon, *, voltas: int, entre: Any = None
) -> list[tuple[str | None, int | None]]:
    """Sobe o laço, deixa dar `voltas` consultas, e o derruba pelo cancelamento."""
    tarefa = asyncio.create_task(mod.luz_do_mic_loop(daemon))
    controle = daemon.controller
    try:
        while controle.voltas < voltas:
            await asyncio.sleep(0.002)
            if entre is not None:
                entre(controle.voltas)
        em_voo = list(controle.escritas)
    finally:
        tarefa.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await tarefa
    return em_voo


@pytest.mark.parametrize(
    ("mudo", "captando", "bateria", "esperado"),
    [
        (True, True, 5, mod.APAGADA),
        (True, None, None, mod.APAGADA),
        (False, True, 29, mod.PISCANDO_LENTO),
        (False, True, 30, mod.PISCANDO),
        (False, True, 80, mod.PISCANDO),
        (False, True, None, mod.PISCANDO),
        (False, False, 10, mod.ACESA),
        (False, None, 4, mod.ACESA),
        (False, False, 90, mod.ACESA),
        (False, None, None, mod.ACESA),
    ],
)
def test_a_precedencia_e_a_da_sprint(
    mudo: bool | None,
    captando: bool | None,
    bateria: int | None,
    esperado: int,
) -> None:
    """O pisca é o som captado, com ou sem quem ouça.

    O-MICROFONE-GANHA-O-MODO-E-A-LUZ-QUE-PULSA-01.
    """
    assert mod.decidir(mudo=mudo, captando=captando, bateria_pct=bateria) == esperado


@pytest.mark.parametrize("captando", [True, False, None])
def test_nao_sei_nao_e_zero(captando: bool | None) -> None:
    """`None` é *"não escreva"*, e ele NÃO pode virar `APAGADA` por descuido."""
    assert mod.decidir(mudo=None, captando=captando, bateria_pct=None) is None


def test_o_produto_nao_inventa_um_quinto_estado() -> None:
    """A faixa é `0..3` e `decidir` nunca sai da faixa (§4 da sprint)."""
    saidas = {
        mod.decidir(mudo=m, captando=c, bateria_pct=b)
        for m in (True, False, None)
        for c in (True, False, None)
        for b in (None, 0, 29, 30, 100)
    }
    assert saidas <= {None, 0, 1, 2, 3}


def test_com_o_mic_ligado_e_ninguem_gravando_a_luz_acende() -> None:
    """A decisão de 19/09, na menor forma possível: ligado e em silêncio, acesa parada."""
    assert mod.decidir(mudo=False, captando=False, bateria_pct=100) == mod.ACESA


def test_so_o_mudo_apaga_a_luz() -> None:
    """Varredura: nenhuma combinação SEM `mudo is True` devolve `APAGADA`."""
    acesos = {
        (c, b): mod.decidir(mudo=False, captando=c, bateria_pct=b)
        for c in (True, False, None)
        for b in (None, 0, 29, 30, 100)
    }
    apagados = [k for k, v in acesos.items() if v == mod.APAGADA]
    assert not apagados, (
        f"com o microfone LIGADO, estes arranjos ainda apagam a luz: "
        f"{[repr(k) for k in apagados]}"
    )
    assert mod.decidir(mudo=True, captando=True, bateria_pct=5) == mod.APAGADA


@pytest.mark.asyncio
async def test_o_laco_acende_na_mesa_do_usuario_e_publica_a_sala_vazia(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O laço inteiro, no arranjo de uso — e o journal tinha `estado=0`."""
    mod._OUVINTES.clear()
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 100})
    _pecas(monkeypatch, ouvintes=lambda _u: {UM: []}, captando=lambda _u: {UM: False})

    em_voo = await _rodar(_Daemon(controle), voltas=60)

    escritas = [v for u, v in em_voo if u == UM and v is not None]
    assert escritas == [mod.ACESA], (
        f"a luz do microfone devia ACENDER e ficar; o laço escreveu "
        f"{escritas}"
    )
    assert mod.estado_da_luz_do_mic(UM) == mod.ACESA
    assert mod.quem_ouve_este_mic(UM) == []


@pytest.mark.asyncio
async def test_escreve_so_na_mudanca_ao_longo_de_centenas_de_tiques(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Estado parado por ~300 voltas = UMA escrita. É o guarda do `3d9bb7e`."""
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    _pecas(monkeypatch, ouvintes=lambda _u: {UM: ["chrome"]}, captando=lambda _u: {UM: False})
    daemon = _Daemon(controle)

    em_voo = await _rodar(daemon, voltas=300)

    assert controle.voltas >= 300, "o laço tem de ter rodado muito, não uma vez"
    assert em_voo == [(UM, mod.ACESA)], (
        f"esperava UMA escrita em ~{controle.voltas // 2} tiques, "
        f"vieram {len(em_voo)}: {em_voo[:8]}"
    )


@pytest.mark.asyncio
async def test_o_pisca_nao_vira_martelo_quando_o_usuario_fala_sem_parar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Quem usa fala por centenas de tiques seguidos: `2` é escrito UMA vez."""
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    _pecas(
        monkeypatch,
        ouvintes=lambda _u: {UM: ["obs"]},
        captando=lambda _u: {UM: True},
    )
    daemon = _Daemon(controle)

    em_voo = await _rodar(daemon, voltas=300)

    assert em_voo == [(UM, mod.PISCANDO)]


@pytest.mark.asyncio
async def test_cada_virada_de_estado_vale_uma_escrita_e_so_uma(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Quatro viradas ao longo do tempo = quatro escritas, na ordem certa."""
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    estado = {"ouve": False, "fala": False}
    _pecas(
        monkeypatch,
        ouvintes=lambda _u: {UM: ["chrome"] if estado["ouve"] else []},
        captando=lambda _u: {UM: estado["fala"]},
    )
    daemon = _Daemon(controle)

    def virar(voltas: int) -> None:
        if voltas > 60:
            estado["ouve"] = True
        if voltas > 120:
            estado["fala"] = True
        if voltas > 180:
            controle.bateria[UM] = 12
        if voltas > 240:
            controle.mudo[UM] = True

    em_voo = await _rodar(daemon, voltas=320, entre=virar)

    escritas_do_laco = [v for _u, v in em_voo if v is not None]
    assert escritas_do_laco == [
        mod.ACESA,
        mod.PISCANDO,
        mod.PISCANDO_LENTO,
        mod.APAGADA,
    ]


@pytest.mark.asyncio
async def test_o_nivel_chega_inteiro_pelo_caminho_que_carrega_o_nivel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`2` e `3` saem como `2` e `3`, e `set_mic_led` NUNCA é chamado."""
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 10})
    _pecas(
        monkeypatch,
        ouvintes=lambda _u: {UM: ["chrome"]},
        captando=lambda _u: {UM: True},
    )
    daemon = _Daemon(controle)

    await _rodar(daemon, voltas=60)

    assert (UM, mod.PISCANDO_LENTO) in controle.escritas
    assert controle.escritas_esmagadas == [], (
        "o laço escreveu por `set_mic_led`, que esmaga o nível em bool"
    )


@pytest.mark.asyncio
async def test_o_laco_nunca_toca_o_mudo(monkeypatch: pytest.MonkeyPatch) -> None:
    """O `common[9]` é campo de outro dono, com bit de autorização separado."""
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    estado = {"ouve": True}
    _pecas(
        monkeypatch,
        ouvintes=lambda _u: {UM: ["chrome"] if estado["ouve"] else []},
        captando=lambda _u: {UM: estado["ouve"]},
    )
    daemon = _Daemon(controle)

    def virar(voltas: int) -> None:
        estado["ouve"] = voltas % 80 < 40

    await _rodar(daemon, voltas=200, entre=virar)

    assert controle.mudos_escritos == []


@pytest.mark.asyncio
async def test_o_desligamento_solta_numa_chamada_so_e_o_backend_repinta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O microfone está MUDO: a posse volta com a luz ACESA — o contrário do que pintamos."""
    controle = _Controle(uniqs=[UM], mudo={UM: True}, bateria={UM: 90})
    _pecas(monkeypatch, ouvintes=lambda _u: {UM: ["chrome"]}, captando=lambda _u: {UM: True})
    daemon = _Daemon(controle)

    await _rodar(daemon, voltas=60)

    assert controle.escritas[0] == (UM, mod.APAGADA), "muda = apagada, enquanto é nossa"
    assert controle.escritas[-1] == (UM, None), (
        "a posse volta numa chamada só: o backend repinta na língua do kernel e solta"
    )


@pytest.mark.asyncio
async def test_o_desligamento_devolve_a_posse_de_todos_os_controles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mesa de dois: os dois voltam ao kernel, nenhum fica para trás."""
    controle = _Controle(
        uniqs=[UM, OUTRO], mudo={UM: False, OUTRO: False}, bateria={UM: 90, OUTRO: 90}
    )
    _pecas(
        monkeypatch,
        ouvintes=lambda _u: {UM: ["chrome"], OUTRO: ["obs"]},
        captando=lambda _u: {UM: False, OUTRO: False},
    )
    daemon = _Daemon(controle)

    await _rodar(daemon, voltas=60)

    soltos = [uniq for uniq, valor in controle.escritas if valor is None]
    assert sorted(soltos) == sorted([UM, OUTRO])


@pytest.mark.asyncio
async def test_quando_para_de_saber_a_luz_volta_ao_botao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No RÁDIO a PEÇA A cai no meio da sessão: a luz sai do `2` e volta ao `1` do botão.

    Ali só se mede quem tem ouvinte (`_a_medir`), então sem a PEÇA A o medidor larga o controle.
    Nem fica travada no piscar, nem devolve a posse ao kernel, que pintaria a
    luz apagada sobre o microfone ligado.
    """
    monkeypatch.setattr(mod, "_transportes", lambda _b: {UM: "bt"})
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    estado = {"viva": True}

    def peca_a(_uniqs: Any) -> dict[str, list[str]] | None:
        return {UM: ["chrome"]} if estado["viva"] else None

    _pecas(monkeypatch, ouvintes=peca_a, captando=lambda _u: {UM: True})
    daemon = _Daemon(controle)

    def derrubar_a_peca_a(voltas: int) -> None:
        if voltas > 60:
            estado["viva"] = False

    em_voo = await _rodar(daemon, voltas=400, entre=derrubar_a_peca_a)

    assert em_voo[0] == (UM, mod.PISCANDO)
    assert em_voo[-1] == (UM, mod.ACESA), (
        f"a luz ficou em {em_voo[-1]!r} com o microfone ligado"
    )
    assert (UM, None) not in em_voo, "a posse voltou ao kernel no meio da sessão"


@pytest.mark.asyncio
async def test_sem_as_pecas_irmas_a_luz_segue_o_botao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Nem PEÇA A nem PEÇA B no ar: o botão manda, acesa e depois apagada."""
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    _pecas(monkeypatch)
    daemon = _Daemon(controle)

    def emudecer(voltas: int) -> None:
        if voltas > 60:
            controle.mudo[UM] = True

    em_voo = await _rodar(daemon, voltas=200, entre=emudecer)

    escritas_do_laco = [e for e in em_voo if e[1] is not None]
    assert escritas_do_laco[0] == (UM, mod.ACESA), (
        "sem a PEÇA A o microfone ligado ainda acende"
    )
    assert escritas_do_laco[-1] == (UM, mod.APAGADA)
    assert {v for _u, v in escritas_do_laco} <= {mod.ACESA, mod.APAGADA}, (
        "sem as peças irmãs o laço não pode AFIRMAR que alguém está ouvindo"
    )


@pytest.mark.asyncio
async def test_sem_a_peca_b_a_luz_acende_fixa_e_nunca_pisca(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PEÇA A sim, PEÇA B não: `0` e `1` completos, sem inventar o `2`."""
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 5})
    _pecas(monkeypatch, ouvintes=lambda _u: {UM: ["chrome"]})
    daemon = _Daemon(controle)

    await _rodar(daemon, voltas=200)

    valores = {v for _u, v in controle.escritas if v is not None}
    assert mod.ACESA in valores
    assert mod.PISCANDO not in valores
    assert mod.PISCANDO_LENTO not in valores


@pytest.mark.asyncio
async def test_uma_peca_que_quebra_ao_importar_nao_derruba_o_laco(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Peça irmã que levanta no `import` degrada, não derruba o subsistema."""
    controle = _Controle(uniqs=[UM], mudo={UM: True}, bateria={UM: 90})

    def explodir(_uniqs: Any) -> dict[str, Any]:
        raise RuntimeError("o pactl sumiu")

    _pecas(monkeypatch, ouvintes=explodir, captando=explodir)
    daemon = _Daemon(controle)

    await _rodar(daemon, voltas=120)

    assert (UM, mod.APAGADA) in controle.escritas
    assert controle.voltas >= 120, "o laço morreu no meio"


@pytest.mark.asyncio
async def test_um_backend_sem_a_porta_do_led_nao_derruba_o_laco() -> None:
    """`FakeController` e backends legados não declaram `set_microphone_led`."""

    class _Legado:
        def __init__(self) -> None:
            self.voltas = 0
            self.escritas: list[Any] = []

        def audio_status_for(self, uniq: str | None = None) -> dict[str, bool]:
            del uniq
            return {"fone_plugado": False, "mic_externo": False, "mic_mudo": True}

        def describe_controllers(self) -> list[dict[str, object]]:
            self.voltas += 1
            return [{"index": 0, "connected": True, "uniq": UM, "battery_pct": 90}]

    legado = _Legado()
    daemon = _Daemon(legado)  # type: ignore[arg-type]
    await _rodar(daemon, voltas=80)  # type: ignore[arg-type]
    assert legado.voltas >= 80


@pytest.mark.asyncio
async def test_a_borda_do_botao_e_segurada_ate_o_ato_e_o_laco_reescreve_uma_vez(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A eleição escreve no MESMO byte; o laço espera o ato e reescreve UMA vez."""
    monkeypatch.setattr(mod, "SEGURA_A_BORDA_S", 30.0)
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    _pecas(monkeypatch, ouvintes=lambda _u: {UM: ["chrome"]}, captando=lambda _u: {UM: False})
    daemon = _Daemon(controle)

    marcas: dict[str, int] = {}

    def bater_no_botao(voltas: int) -> None:
        if voltas >= 100 and "borda" not in marcas:
            marcas["borda"] = voltas
            daemon.bus.publish(
                str(EventTopic.MIC_DA_MESA), {"uniq": UM, "mudo": False, "seq": 7}
            )
        if voltas >= 200 and "ato" not in marcas:
            marcas["ato"] = voltas
            controle.posse[UM] = False

    em_voo = await _rodar(daemon, voltas=300, entre=bater_no_botao)

    escritas_do_laco = [e for e in em_voo if e[1] is not None]
    assert escritas_do_laco == [(UM, mod.ACESA), (UM, mod.ACESA)], (
        "depois da borda o laço tem de repor o valor dele — exatamente uma vez"
    )
    reescrita = controle.escritas_na_volta[1]
    assert reescrita >= marcas["ato"], (
        f"a reescrita saiu na volta {reescrita}, antes do ato (volta {marcas['ato']})"
    )


@pytest.mark.asyncio
async def test_o_controle_que_sai_da_mesa_perde_a_memoria(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Na reconexão o handle é NOVO e não lembra do que escrevemos no velho."""
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    _pecas(monkeypatch, ouvintes=lambda _u: {UM: ["chrome"]}, captando=lambda _u: {UM: False})
    daemon = _Daemon(controle)

    def tirar_e_por(voltas: int) -> None:
        if 100 <= voltas < 200:
            controle.conectados.discard(UM)
        elif voltas >= 200:
            controle.conectados.add(UM)

    em_voo = await _rodar(daemon, voltas=400, entre=tirar_e_por)

    escritas_do_laco = [e for e in em_voo if e[1] is not None]
    assert escritas_do_laco == [(UM, mod.ACESA), (UM, mod.ACESA)]
    assert controle.escritas.count((UM, None)) <= 1, (
        "o laço tentou devolver a posse de um controle que não está na mesa"
    )


@pytest.mark.asyncio
async def test_a_mesa_indecifravel_nao_faz_o_laco_soltar_ninguem() -> None:
    """Backend que não sabe listar = *"não perguntei"*, não *"a mesa esvaziou"*."""

    class _Mudo:
        def __init__(self) -> None:
            self.voltas = 0
            self.escritas: list[Any] = []

        def set_microphone_led(self, aceso: Any, *, uniq: str | None = None) -> bool:
            self.escritas.append((uniq, aceso))
            return True

        def describe_controllers(self) -> Any:
            self.voltas += 1
            return "não sei responder"

    backend = _Mudo()
    daemon = _Daemon(backend)  # type: ignore[arg-type]
    await _rodar(daemon, voltas=80)  # type: ignore[arg-type]
    assert backend.escritas == []


@pytest.mark.asyncio
async def test_o_starter_pendura_a_task_no_daemon() -> None:
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    daemon = _Daemon(controle)
    mod.start_luz_do_mic(daemon)  # type: ignore[arg-type]
    try:
        assert len(daemon._tasks) == 1
        assert daemon._tasks[0].get_name() == "luz_do_mic_loop"
    finally:
        daemon._tasks[0].cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await daemon._tasks[0]


def test_o_ciclo_de_vida_sobe_a_luz_do_mic() -> None:
    """O laço tem de estar LIGADO — um subsistema que ninguém sobe não existe."""
    import inspect

    import hefesto_dualsense4unix.daemon.subsystems as lista

    [passo] = [p for p in lista.SUBSYSTEM_REGISTRY if p.nome == "luz_do_mic"]
    assert passo.partida is not None
    assert "start_luz_do_mic" in inspect.getsource(lista._luz_do_mic)


def test_a_junta_com_as_pecas_irmas_existe_de_verdade() -> None:
    """Os nomes que o laço procura EXISTEM nos módulos de verdade."""
    import importlib

    for caminho in (mod.MODULO_DE_QUEM_OUVE, mod.MODULO_DO_NIVEL):
        sys.modules.pop(caminho, None)

    peca_a = importlib.import_module(mod.MODULO_DE_QUEM_OUVE)
    achada = getattr(peca_a, mod.NOME_DE_QUEM_OUVE, None)
    assert callable(achada), (
        f"a PEÇA A não publica `{mod.NOME_DE_QUEM_OUVE}` — a junta está morta e "
        f"a luz fica apagada para sempre, sem erro e sem log"
    )

    peca_b = importlib.import_module(mod.MODULO_DO_NIVEL)
    classe = getattr(peca_b, mod.NOME_DO_MEDIDOR, None)
    assert callable(classe), (
        f"a PEÇA B não publica `{mod.NOME_DO_MEDIDOR}` — sem a peça os estados "
        f"`2` e `3` são inalcançáveis"
    )
    for metodo in ("seguir", "captando", "parar"):
        assert callable(getattr(classe, metodo, None)), (
            f"`{mod.NOME_DO_MEDIDOR}.{metodo}` sumiu; o laço dirige o medidor "
            f"por estes três e PARA por `parar` — sem ele o `parec` vaza"
        )


@pytest.mark.asyncio
async def test_o_medidor_e_parado_no_desligamento(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O medidor segura `parec` VIVO: não pará-lo prende o microfone do usuário.

    Medido neste ensaio em 03/09/2026: um `parec` órfão ficou 25 minutos
    segurando a fonte de captura do DualSense em RUNNING. Ele tem o stdout em
    `/dev/null`, logo nunca toma `SIGPIPE`, e nasce num cgroup que não é unit
    do Hefesto — um `systemctl --user stop` do daemon não o recolhe.

    O derrube aqui é o do produto: `cancel()` e `await`, como o
    `connection.shutdown` faz.
    """
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    medidor = _pecas(
        monkeypatch,
        ouvintes=lambda _u: {UM: ["chrome"]},
        captando=lambda _u: {UM: True},
    )
    assert medidor is not None
    daemon = _Daemon(controle)

    await _rodar(daemon, voltas=60)

    assert medidor.parado, (
        "o laço morreu sem parar o medidor — os `parec` ficam vivos segurando "
        "a fonte de captura aberta, e ninguém os recolhe"
    )


@pytest.mark.asyncio
async def test_no_radio_o_medidor_so_segue_quem_tem_ouvinte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No RÁDIO só quem tem ouvinte é medido: medir abriria a ponte e o áudio pelo adaptador.

    O cabo mede todo microfone ligado (O-MICROFONE-GANHA-O-MODO-E-A-LUZ-QUE-PULSA-01); a régua
    dele mora em `test_o_microfone_ganha_o_modo_e_a_luz.py`.
    """
    monkeypatch.setattr(mod, "_transportes", lambda _b: {UM: "bt", OUTRO: "bt"})
    controle = _Controle(uniqs=[UM, OUTRO], mudo={UM: False, OUTRO: False}, bateria={})
    medidor = _pecas(
        monkeypatch,
        ouvintes=lambda _u: {UM: ["chrome"], OUTRO: []},
        captando=lambda seguidos: dict.fromkeys(seguidos, True),
    )
    assert medidor is not None
    daemon = _Daemon(controle)

    em_voo = await _rodar(daemon, voltas=120)

    assert medidor.seguidos, "o medidor nunca foi instruído"
    for alvos in medidor.seguidos:
        assert OUTRO not in alvos, (
            f"o laço mandou medir {OUTRO}, que não tem ouvinte nenhum: "
            f"{alvos}"
        )
    assert any(UM in alvos for alvos in medidor.seguidos)

    escritos = {u: v for u, v in em_voo if v is not None}
    assert escritos.get(UM) == mod.PISCANDO
    assert escritos.get(OUTRO) == mod.ACESA


@pytest.mark.asyncio
async def test_com_ninguem_ouvindo_o_medidor_nem_nasce(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Custo zero com a sala vazia no RÁDIO: nem thread, nem `parec`, nem processo."""
    monkeypatch.setattr(mod, "_transportes", lambda _b: {UM: "bt"})
    nascidos: list[Any] = []
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})

    def _fontes_para(uniqs: list[str], _mesa: list[str]) -> dict[str, str]:
        return {u: f"fonte-de-{u}" for u in uniqs}

    monkeypatch.setattr(mod, "_fontes_para", _fontes_para)
    peca_a = types.ModuleType(mod.MODULO_DE_QUEM_OUVE)
    peca_a.quem_ouve_agora = lambda _u: {UM: []}  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, mod.MODULO_DE_QUEM_OUVE, peca_a)

    def _nascer() -> Any:
        medidor = _MedidorFalso(lambda _s: {})
        nascidos.append(medidor)
        return medidor

    peca_b = types.ModuleType(mod.MODULO_DO_NIVEL)
    peca_b.NivelDoMicrofone = _nascer  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, mod.MODULO_DO_NIVEL, peca_b)

    daemon = _Daemon(controle)
    await _rodar(daemon, voltas=150)

    assert nascidos == [], (
        "o medidor nasceu com ninguém ouvindo — é uma thread e um `parec` "
        "pagos para responder uma pergunta que a §1.1 já respondeu"
    )


@pytest.mark.asyncio
async def test_o_pactl_nunca_roda_no_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O que fala com o mundo vai para o executor, e a régua nomeia quem foi."""
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    _pecas(
        monkeypatch,
        ouvintes=lambda _u: {UM: ["chrome"]},
        captando=lambda seguidos: dict.fromkeys(seguidos, True),
    )
    daemon = _Daemon(controle)

    await _rodar(daemon, voltas=80)

    assert "_quem_ouve" in daemon.no_executor, (
        "a PEÇA A foi chamada de dentro do event loop: até 9 s de daemon "
        "congelado por leitura"
    )
    assert "_fontes_para" in daemon.no_executor, (
        "a resolução de fonte (dois `pactl`) rodou no event loop"
    )


class _RetratoParado:
    """O retrato do som vivo e parado: a marca só anda no ``mudar()`` do teste."""

    vivo = True

    def __init__(self) -> None:
        self.n = 0
        self._esperas: list[asyncio.Event] = []

    def marca(self, _tipos: Any = None) -> int:
        return self.n

    async def esperar_async(self, desde: int, prazo: float, _tipos: Any = None) -> int:
        if self.n != desde:
            return self.n
        evento = asyncio.Event()
        self._esperas.append(evento)
        try:
            with contextlib.suppress(TimeoutError, asyncio.TimeoutError):
                await asyncio.wait_for(evento.wait(), prazo)
        finally:
            self._esperas.remove(evento)
        return self.n

    def mudar(self) -> None:
        self.n += 1
        for evento in list(self._esperas):
            evento.set()


class _MedidorQueAvisa(_MedidorFalso):
    """A PEÇA B com o aviso do próprio fio: ``ao_mudar`` e ``avisar_os_picos``."""

    def __init__(self, responder: Any) -> None:
        super().__init__(responder)
        self.avisos: list[Any] = []
        self.picos_pedidos: list[float | None] = []

    def ao_mudar(self, aviso: Any) -> Any:
        self.avisos.append(aviso)
        return lambda: self.avisos.remove(aviso)

    def avisar_os_picos(self, a_cada_s: float | None) -> None:
        self.picos_pedidos.append(a_cada_s)

    def virar_de_outro_fio(self, responder: Any) -> None:
        def _no_fio() -> None:
            self._responder = responder
            for aviso in list(self.avisos):
                aviso()

        fio = threading.Thread(target=_no_fio)
        fio.start()
        fio.join()


@pytest.fixture
def retrato_parado(monkeypatch: pytest.MonkeyPatch) -> _RetratoParado:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    retrato = _RetratoParado()
    monkeypatch.setattr(retrato_do_som, "RETRATO", retrato)
    monkeypatch.setattr(mod, "REDE_S", 30.0)
    monkeypatch.setattr(mod, "SEM_RETRATO_S", 1.0)
    return retrato


def _pecas_que_avisam(
    monkeypatch: pytest.MonkeyPatch, perguntas: list[int], captando: Any
) -> _MedidorQueAvisa:
    def _ouvintes(_uniqs: Any) -> dict[str, list[str]]:
        perguntas.append(1)
        return {UM: ["chrome"]}

    _pecas(monkeypatch, ouvintes=_ouvintes)
    medidor = _MedidorQueAvisa(captando)
    peca_b = types.ModuleType(mod.MODULO_DO_NIVEL)
    peca_b.NivelDoMicrofone = lambda: medidor  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, mod.MODULO_DO_NIVEL, peca_b)
    return medidor


@contextlib.asynccontextmanager
async def _no_ar(daemon: _Daemon) -> Any:
    tarefa = asyncio.create_task(mod.luz_do_mic_loop(daemon))  # type: ignore[arg-type]
    try:
        await asyncio.sleep(0.1)
        yield tarefa
    finally:
        tarefa.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await tarefa


@pytest.mark.asyncio
async def test_sem_evento_o_laco_dorme_tres_segundos_sem_decidir(
    monkeypatch: pytest.MonkeyPatch, retrato_parado: _RetratoParado
) -> None:
    """A-LUZ-DO-MICROFONE-ACORDA-PELO-QUE-MUDA-01. MORDIDA: o relógio de 0,25 s de volta."""
    perguntas: list[int] = []
    _pecas_que_avisam(monkeypatch, perguntas, lambda s: dict.fromkeys(s, False))
    decisoes: list[int] = []
    decidir = mod.decidir

    def _contando(**kw: Any) -> Any:
        decisoes.append(1)
        return decidir(**kw)

    monkeypatch.setattr(mod, "decidir", _contando)
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    async with _no_ar(_Daemon(controle)):
        depois_da_primeira = len(decisoes)
        await asyncio.sleep(3.0)
        assert len(decisoes) == depois_da_primeira, "o laço decidiu sem evento"
    assert perguntas == [1]
    assert controle.escritas == [(UM, mod.ACESA), (UM, None)]


@pytest.mark.asyncio
async def test_quem_ouve_so_se_pergunta_quando_a_marca_do_retrato_muda(
    monkeypatch: pytest.MonkeyPatch, retrato_parado: _RetratoParado
) -> None:
    """Voltas acordadas pela bateria não perguntam. MORDIDA: o ``or … >= 1,0`` de volta."""
    perguntas: list[int] = []
    _pecas_que_avisam(monkeypatch, perguntas, lambda s: dict.fromkeys(s, False))
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    daemon = _Daemon(controle)
    async with _no_ar(daemon):
        voltas = controle.voltas
        for _ in range(6):
            daemon.bus.publish(str(EventTopic.BATTERY_CHANGE), {"uniq": UM, "pct": 90})
            await asyncio.sleep(0.3)
        assert controle.voltas >= voltas + 6, "a bateria não acordou a luz"
        assert len(perguntas) == 1
        retrato_parado.mudar()
        await asyncio.sleep(0.1)
        assert len(perguntas) == 2


@pytest.mark.asyncio
async def test_o_captando_que_vira_no_fio_do_medidor_pisca_a_luz_na_hora(
    monkeypatch: pytest.MonkeyPatch, retrato_parado: _RetratoParado
) -> None:
    """MORDIDA: o aviso do medidor fora do sino da luz (a luz só repinta na rede)."""
    perguntas: list[int] = []
    medidor = _pecas_que_avisam(monkeypatch, perguntas, lambda s: dict.fromkeys(s, False))
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    escrito_em: list[tuple[Any, float]] = []
    escrever = controle.set_microphone_led

    def _com_hora(valor: Any, *, uniq: str | None = None) -> bool:
        escrito_em.append((valor, time.monotonic()))
        return escrever(valor, uniq=uniq)

    controle.set_microphone_led = _com_hora  # type: ignore[method-assign]
    async with _no_ar(_Daemon(controle)):
        assert [v for v, _ in escrito_em] == [mod.ACESA]
        virou = time.monotonic()
        medidor.virar_de_outro_fio(lambda s: dict.fromkeys(s, True))
        for _ in range(100):
            if len(escrito_em) > 1:
                break
            await asyncio.sleep(0.002)
    assert escrito_em[1][0] == mod.PISCANDO
    assert escrito_em[1][1] - virou < 0.05


@pytest.mark.asyncio
async def test_a_borda_acorda_a_luz_e_o_prazo_da_borda_a_reescreve(
    monkeypatch: pytest.MonkeyPatch, retrato_parado: _RetratoParado
) -> None:
    """MORDIDA: o `SEGURA_A_BORDA_S` fora das horas do laço (a reescrita espera a rede)."""
    monkeypatch.setattr(mod, "SEGURA_A_BORDA_S", 0.3)
    perguntas: list[int] = []
    _pecas_que_avisam(monkeypatch, perguntas, lambda s: dict.fromkeys(s, False))
    controle = _Controle(uniqs=[UM], mudo={UM: False}, bateria={UM: 90})
    daemon = _Daemon(controle)
    async with _no_ar(daemon):
        voltas = controle.voltas
        borda = time.monotonic()
        daemon.bus.publish(str(EventTopic.MIC_DA_MESA), {"uniq": UM, "mudo": False, "seq": 1})
        await asyncio.sleep(0.05)
        assert controle.voltas > voltas, "a borda não acordou a luz"
        assert len(controle.escritas) == 1, "a luz escreveu em cima da eleição"
        while len(controle.escritas) < 2 and time.monotonic() - borda < 1.0:
            await asyncio.sleep(0.005)
        reescrita = time.monotonic() - borda
    assert controle.escritas[:2] == [(UM, mod.ACESA), (UM, mod.ACESA)]
    assert 0.3 <= reescrita < 0.45, reescrita


class _ServicoComDoisFios:
    def __init__(self, *, com_fundo: bool) -> None:
        self.fundo: list[str] = []
        self.entrada: list[str] = []
        if com_fundo:
            self._run_fundo = self._fundo

    async def _fundo(self, fn: Any, *args: Any) -> Any:
        self.fundo.append(fn.__name__)
        return fn(*args)

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        self.entrada.append(fn.__name__)
        return fn(*args)


@pytest.mark.parametrize("com_fundo", [True, False])
def test_a_sonda_da_luz_vai_ao_fio_de_fundo_quando_o_servico_o_tem(com_fundo: bool) -> None:
    """MORDIDA: o `_fora_do_laco` de volta ao `_run_blocking` (o pool da entrada)."""
    servico = _ServicoComDoisFios(com_fundo=com_fundo)

    def _sonda(x: int) -> int:
        return x + 1

    assert asyncio.run(mod._fora_do_laco(servico, _sonda, 1)) == 2
    if com_fundo:
        assert (servico.fundo, servico.entrada) == (["_sonda"], [])
    else:
        assert (servico.fundo, servico.entrada) == ([], ["_sonda"])


def test_o_medidor_de_verdade_avisa_a_troca_do_captando_e_os_picos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O fio do `NivelDoMicrofone` toca o aviso na troca, e não a cada dado igual."""
    for caminho in (mod.MODULO_DO_NIVEL, mod.MODULO_DE_QUEM_OUVE):
        monkeypatch.delitem(sys.modules, caminho)
    from hefesto_dualsense4unix.integrations.nivel_do_microfone import NivelDoMicrofone
    from tests.unit.test_nivel_do_microfone import _alimentar, _Fabrica, _Relogio

    fabrica, relogio = _Fabrica(), _Relogio()
    avisos: list[int] = []
    with NivelDoMicrofone(abrir=fabrica, agora=relogio, automatico=False) as medidor:
        desfazer = medidor.ao_mudar(lambda: avisos.append(1))
        medidor.seguir({UM: "alsa_input.exemplo"})
        medidor.bombear(timeout_s=0.0)
        assert len(avisos) == 1, "o «não sei» do canal novo é a primeira resposta"
        _alimentar(medidor, relogio, {0: 0.30}, fabrica)
        assert medidor.captando() == {UM: True}
        assert 2 <= len(avisos) <= 3, "cada troca (não sei, calado, falando) é um aviso"
        trocas = len(avisos)
        _alimentar(medidor, relogio, {0: 0.30}, fabrica, voltas=10)
        assert len(avisos) == trocas, "dado igual não avisa"
        medidor.avisar_os_picos(0.0)
        _alimentar(medidor, relogio, {0: 0.30}, fabrica, voltas=3)
        assert len(avisos) == trocas + 3
        desfazer()
        _alimentar(medidor, relogio, {0: 0.30}, fabrica, voltas=3)
        assert len(avisos) == trocas + 3
