"""MIC-DA-MESA-ELEICAO-01 — o IPC da devolução, a tela na ausência, e o gesto.

Três réguas, três defeitos diferentes:

* **`mic.led.set`** é a porta de emergência da inversão. A devolução de posse
  por-byte já existia, já era testada e **não tinha um único chamador de
  produção** — tomada a posse do LED numa sessão, a posse só caía quando o handle
  morresse. Confundir `false` com `null` foi o defeito do `3d9bb7e`, no byte
  vizinho; por isso a chave é obrigatória.

* **A tela não mente na ausência.** O byte de áudio é atributo de INSTÂNCIA do
  handle: no hotplug-out o handle morre, o novo nasce sem leitura e a chave
  `audio` SOME do `state_full`. `bool(None)` é `False`, que o selo pintava como
  ATIVO — o controle que acabou de cair anunciando que está no ar.

* **O gesto exige endereço.** Sem `uniq` não se elege "o primeiro": numa mesa
  de quatro isso elegeria sempre o mesmo.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any, ClassVar

import pytest

_TELA = str(Path(__file__).resolve().parents[2] / "scripts" / "tela")
if _TELA not in sys.path:
    sys.path.insert(0, _TELA)


class _ControllerFalso:
    def __init__(self) -> None:
        self.pedidos: list[tuple[Any, Any]] = []

    def set_microphone_led(self, aceso: bool | None, *, uniq: str | None = None) -> bool:
        self.pedidos.append((aceso, uniq))
        return True


class _Handlers:
    """O mixin de handlers com o mínimo que `mic.led.set` toca."""

    def __init__(self) -> None:
        from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

        self._mixin = IpcHandlersMixin
        self.controller = _ControllerFalso()

    async def chamar(self, params: dict[str, Any]) -> dict[str, Any]:
        return await self._mixin._handle_mic_led_set(self, params)  # type: ignore[arg-type]


def test_aceso_null_devolve_a_posse_ao_kernel() -> None:
    """`null` chega ao backend como `None` — nunca como `False`."""
    h = _Handlers()
    r = asyncio.run(h.chamar({"aceso": None}))

    assert h.controller.pedidos == [(None, None)]
    assert r == {"status": "ok", "aceso": None}


def test_aceso_false_e_uma_ordem_e_continua_valendo() -> None:
    """A metade que prova que a régua não confunde os dois no outro sentido."""
    h = _Handlers()
    asyncio.run(h.chamar({"aceso": False, "uniq": "aabbcc000002"}))
    assert h.controller.pedidos == [(False, "aabbcc000002")]


def test_a_chave_omitida_levanta_erro_de_parametro() -> None:
    """No molde do `mic.set`: omitir a chave não pode virar um `False` calado."""
    h = _Handlers()
    with pytest.raises(ValueError, match="obrigatório"):
        asyncio.run(h.chamar({}))
    assert h.controller.pedidos == []


def test_mic_led_set_esta_registrado_no_dispatcher() -> None:
    """O handler existir e não estar na tabela seria um método invisível."""
    import inspect

    from hefesto_dualsense4unix.daemon import ipc_server

    fonte = inspect.getsource(ipc_server)
    assert '"mic.led.set": self._handle_mic_led_set' in fonte


def test_o_selo_pinta_desconhecido_quando_o_state_full_nao_traz_audio() -> None:
    """CURA A ARRANCAR: voltar `DESLIGADO if mudo else ATIVO` sem o `sabemos`."""
    import casamento
    from hefesto_dualsense4unix.interface.pacotes import a02_controles

    class _Ctx:
        conectados: ClassVar[list[Any]] = [casamento.FALSO_SEM_AUDIO]
        mesa: ClassVar[list[Any]] = casamento.MESA_FALSA

    saida = a02_controles.pacote(_Ctx())  # type: ignore[arg-type]
    card = saida["cards"][casamento.FALSO["uniq"]]
    assert card["mic-selo"] == "—", "sem leitura, o selo diz NÃO SEI"


def test_o_selo_continua_dizendo_a_verdade_quando_ha_leitura() -> None:
    """A metade que prova que a cura não é "nunca mais mostra nada"."""
    import casamento
    from hefesto_dualsense4unix.interface.pacotes import a02_controles

    com_o_canal = {**casamento.FALSO,
                   "audio": {**(casamento.FALSO.get("audio") or {}),
                             "canal_ativo": True, "canal_mudo": False}}

    class _Ctx:
        conectados: ClassVar[list[Any]] = [com_o_canal]
        mesa: ClassVar[list[Any]] = casamento.MESA_FALSA

    saida = a02_controles.pacote(_Ctx())  # type: ignore[arg-type]
    assert saida["cards"][casamento.FALSO["uniq"]]["mic-selo"] == "ATIVO"


def test_o_dublê_da_ausencia_realmente_nao_tem_a_chave() -> None:
    """Sem isto a régua de cima passaria por acidente."""
    import casamento

    assert "audio" not in casamento.FALSO_SEM_AUDIO
    assert "audio" in casamento.FALSO


def test_o_estado_do_card_diz_quando_nao_leu() -> None:
    """`estado_do_card` sem a chave `audio`: `mic_sabemos` tem de ser falso."""
    import casamento

    from hefesto_dualsense4unix.interface import mesa_viva

    sem = mesa_viva.estado_do_card(casamento.FALSO_SEM_AUDIO)
    com = mesa_viva.estado_do_card(casamento.FALSO)

    assert sem["mic_sabemos"] is False
    assert com["mic_sabemos"] is True
    assert sem["mic_mudo"] is False, (
        "o valor continua sendo False — o que muda é SABERMOS que não é leitura"
    )


def test_o_selo_do_mic_tem_tres_estados_e_um_dono_so() -> None:
    """O selo do card, medido pelo COMPORTAMENTO — e nos DOIS pintores."""
    from hefesto_dualsense4unix.interface import mesa_viva

    assert mesa_viva.selo_do_mic(False, False) == "—", (
        "sem leitura, a tela tem de dizer que não sabe — pintar ATIVO é o "
        "controle que acabou de cair anunciando que está no ar"
    )
    assert mesa_viva.selo_do_mic(True, False) == "—"
    assert mesa_viva.selo_do_mic(False, True) == "ATIVO"
    assert mesa_viva.selo_do_mic(True, True) == mesa_viva.DESLIGADO


def test_o_pintor_da_aba_chama_o_dono_do_selo() -> None:
    """O pintor não pode voltar a escrever o ternário do selo por conta própria.

    O dono do selo do microfone é `a02_controles.selo_composto` (as quatro faces): o pacote da
    aba o chama, e não decide `ATIVO` sozinho. Até 29/11/2026 havia um segundo pintor, o piloto
    antigo da 02, e a régua olhava os dois; ele se aposentou e a régua ficou com o que existe.
    """
    from hefesto_dualsense4unix.interface.pacotes import a02_controles

    alvo, nome = a02_controles.pacote, "pacotes/a02_controles.py"
    codigo = alvo.__code__
    constantes = {c for c in codigo.co_consts if isinstance(c, str)}
    constantes.discard(alvo.__doc__)

    assert "selo_composto" in set(codigo.co_names), f"{nome} não chama o dono do selo"
    assert "ATIVO" not in constantes, (
        f"{nome} voltou a decidir o selo por conta própria — duas versões "
        "vivas do mesmo ternário é o defeito que a casa mata"
    )


def _card_da_aba(entrada: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Os campos que o PACOTE DA ABA (o pintor de produção) escreve para esta entrada.

    Sem PipeWire: a camada 1 do som é trocada por uma tabela vazia, como na régua da aba 02, e
    os endereços são os do desenho publicado de hoje (o pacote só escreve o que a página tem).
    """
    import re

    interface = str(Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
                    / "interface")
    if interface not in sys.path:
        sys.path.insert(0, interface)
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.pacotes import Contexto
    from hefesto_dualsense4unix.interface.pacotes import a02_controles as a02

    monkeypatch.setattr(a02, "_CAMADA_1", {})
    monkeypatch.setattr(a02, "_CAMADA_1_EM_VOO", [True])
    monkeypatch.setattr(a02, "_CAMADA_1_QUANDO", [0.0])
    pagina = onde.pagina("01-jogar.html", publicado=True).read_text(encoding="utf-8")
    monkeypatch.setattr(a02, "_ENDERECOS", frozenset(re.findall(r'data-campo="([^"]+)"', pagina)))
    fora = a02.pacote(Contexto(state={}, mesa=[], conectados=[entrada], estados={}))
    return dict(fora["cards"][str(entrada["uniq"])])


def _entrada(audio: dict[str, Any] | None, toques: list[dict[str, int]] | None = None) -> dict:
    import casamento

    entrada = {**casamento.FALSO}
    if audio is None:
        entrada.pop("audio")
    else:
        entrada["audio"] = audio
    entrada["inputs"] = {**entrada["inputs"], "touchpad": {
        "width": 1920, "height": 1080, "x": 0, "y": 0, "touching": bool(toques),
        "pontos": toques or []}}
    return entrada


def test_a_aba_diz_calado_quando_o_canal_esta_inativo_e_o_firmware_vivo(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """O-PILOTO-ANTIGO-DA-02-PERGUNTA-O-SELO-AO-PACOTE-01: as quatro faces, não o byte só.

    Firmware vivo (`mic_mudo` falso) com o canal do PipeWire inativo é CALADO no pacote da aba.
    O piloto antigo lia só o byte e dizia ATIVO; a régua agora mede o pintor que sobrou.
    """
    from hefesto_dualsense4unix.interface import mesa_viva

    audio = {"mic_mudo": False, "mic_mudo_desejado": None, "canal_ativo": False,
             "canal_mudo": False}
    assert _card_da_aba(_entrada(audio), monkeypatch)["mic-selo"] == mesa_viva.DESLIGADO
    vivo = {**audio, "canal_ativo": True}
    assert _card_da_aba(_entrada(vivo), monkeypatch)["mic-selo"] == "ATIVO"


def test_a_aba_diz_nao_sei_sem_a_chave_audio(monkeypatch: pytest.MonkeyPatch) -> None:
    """A ausência da leitura não vira ATIVO, nem pelo pacote da aba."""
    assert _card_da_aba(_entrada(None), monkeypatch)["mic-selo"] == "—"


def test_a_aba_pinta_os_dois_dedos_pelo_dono(monkeypatch: pytest.MonkeyPatch) -> None:
    """Os dois pontos do touchpad vêm de `dedos_do_controle`: sem dedo, o ponto apaga."""
    from hefesto_dualsense4unix.interface.pacotes import a02_controles as a02

    pontos = [{"x": 480, "y": 270}, {"x": 1440, "y": 810}]
    dois = _card_da_aba(_entrada({"mic_mudo": False}, pontos), monkeypatch)
    assert dois["touch-ponto"] == "sim" and dois["touch-ponto-2"] == "sim", dois
    assert dois["pos-touch"] == a02.texto_da_posicao((25.0, 25.0)), dois["pos-touch"]
    assert dois["pos-touch-2"] == a02.texto_da_posicao((75.0, 75.0)), dois["pos-touch-2"]
    um = _card_da_aba(_entrada({"mic_mudo": False}, [{"x": 480, "y": 270}]), monkeypatch)
    assert um["touch-ponto"] == "sim" and um["touch-ponto-2"] != "sim", um
    nenhum = _card_da_aba(_entrada({"mic_mudo": False}), monkeypatch)
    assert nenhum["touch-ponto"] != "sim" and nenhum["touch-ponto-2"] != "sim", nenhum


def test_mesa_viva_publica_o_terceiro_estado() -> None:
    """`mic_sabemos` é o que permite à tela escolher entre três, e não dois."""
    import inspect

    from hefesto_dualsense4unix.interface import mesa_viva

    fonte = inspect.getsource(mesa_viva)
    assert '"mic_sabemos": mic_sabemos' in fonte
    assert 'mic_sabemos = isinstance(audio.get("mic_mudo"), bool)' in fonte


def _nomes_do_laco() -> frozenset[str]:
    """Os nomes que o laço do mic REALMENTE toca — código, nunca prosa."""
    from hefesto_dualsense4unix.daemon.subsystems import hotkey

    nomes: set[str] = set()
    for fn in (hotkey.mic_button_loop, hotkey._eleger_ou_devolver):
        c = fn.__code__
        nomes.update(c.co_names)
        nomes.update(c.co_varnames)
        for const in c.co_consts:
            if const is fn.__doc__:
                continue
            if isinstance(const, str):
                nomes.add(const)
            elif hasattr(const, "co_names"):
                nomes.update(const.co_names)
                nomes.update(
                    k for k in const.co_consts if isinstance(k, str)
                )
    return frozenset(nomes)


def test_o_laco_recusa_a_borda_sem_uniq() -> None:
    """CURA A ARRANCAR: cair no primário quando a borda não diz o controle."""
    nomes = _nomes_do_laco()
    assert "MIC_DA_MESA" in nomes, "o laço lê o tópico COM endereço"
    assert "BUTTON_DOWN" not in nomes, "o BUTTON_DOWN não carrega uniq"

    assert "mic_da_mesa_sem_endereco" in nomes


def test_o_toggle_global_de_mute_saiu_do_gesto() -> None:
    """`toggle_default_source_mute` opera em `@DEFAULT_AUDIO_SOURCE@` — global.

    E a guarda `fonte_padrao_e_o_controle` pergunta por SUBSTRING "dualsense":
    responde "é ALGUM DualSense", nunca "é ESTE". Numa mesa de quatro os quatro
    respondem `True`. As duas saíram; se voltarem, esta régua reprova.
    """
    nomes = _nomes_do_laco()
    assert "toggle_default_source_mute" not in nomes
    assert "fonte_padrao_e_o_controle" not in nomes
    assert "set_mic_led" in nomes, "e o que ficou foi a LUZ, com endereço"


class _Resultado:
    """O que `eleger_o_controle`/`devolver_o_microfone` devolvem."""

    def __init__(self, *, ok: bool, ativo: str, motivo: str) -> None:
        self.ok = ok
        self.ativo = ativo
        self.motivo = motivo


class _EleitorDublado:
    """`EleitorDeMicrofone` de ensaio: guarda o que lhe pediram."""

    def __init__(self) -> None:
        self.chamadas: list[tuple[str, Any]] = []
        self.eleito: str | None = None

    def eleger_o_controle(self, uniq: str, conectados: list[str]) -> _Resultado:
        self.chamadas.append(("eleger", uniq))
        self.eleito = uniq
        return _Resultado(ok=True, ativo=f"mic_de_{uniq}", motivo="")

    def devolver_o_microfone(self) -> _Resultado:
        self.chamadas.append(("devolver", None))
        self.eleito = None
        return _Resultado(ok=True, ativo="mic_da_placa_mae", motivo="")

    def passar_o_padrao(
        self, no_ar: list[str], conectados: list[str], calou: str | None = None
    ) -> _Resultado:
        """A pergunta de `EleitorDeMicrofone.passar_o_padrao`: quem está no ar,"""
        for candidato in no_ar:
            passado = self.eleger_o_controle(candidato, conectados)
            if passado.ok:
                return passado
        return self.devolver_o_microfone()


class _BackendDaMesa:
    """Backend com dois controles na mesa e o LED de cada um."""

    def __init__(self, uniqs: tuple[str, ...]) -> None:
        self._uniqs = uniqs
        self.leds: dict[str, bool] = {}

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [{"uniq": u} for u in self._uniqs]

    def set_mic_led(self, aceso: bool, *, uniq: str | None = None) -> None:
        self.leds[uniq or "<sem endereço>"] = bool(aceso)


class _ConfigDoGesto:
    mic_button_toggles_system = True


class _DaemonDoGesto:
    def __init__(self, backend: _BackendDaMesa) -> None:
        from hefesto_dualsense4unix.core.events import EventBus

        self.bus = EventBus()
        self.config = _ConfigDoGesto()
        self.controller = backend
        self._eleitor_de_microfone = _EleitorDublado()
        self._parando = False

    def _is_stopping(self) -> bool:
        return self._parando

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        await asyncio.sleep(0)
        return fn(*args)


_J1 = "aabbcc000011"
_J2 = "aabbcc000022"


async def _rodar_o_gesto(daemon: _DaemonDoGesto, bordas: list[dict[str, Any]]) -> None:
    """Sobe o `mic_button_loop`, publica as bordas, drena e derruba."""
    from hefesto_dualsense4unix.core.events import EventTopic
    from hefesto_dualsense4unix.daemon.subsystems import hotkey

    tarefa = asyncio.create_task(hotkey.mic_button_loop(daemon))  # type: ignore[arg-type]
    try:
        for _ in range(10):
            await asyncio.sleep(0.005)
            if daemon.bus.subscriber_count(EventTopic.MIC_DA_MESA):
                break
        assert daemon.bus.subscriber_count(EventTopic.MIC_DA_MESA) == 1

        for borda in bordas:
            daemon.bus.publish(EventTopic.MIC_DA_MESA, borda)
            for _ in range(20):
                await asyncio.sleep(0.005)
    finally:
        daemon._parando = True
        tarefa.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarefa


@pytest.mark.asyncio
async def test_o_botao_elege_o_controle_que_apertou_e_nao_o_primeiro_da_mesa() -> None:
    """O CORAÇÃO DA ONDA, medido: o Jogador 2 aperta, o Jogador 2 é eleito."""
    backend = _BackendDaMesa((_J1, _J2))
    daemon = _DaemonDoGesto(backend)

    await _rodar_o_gesto(daemon, [{"uniq": _J2, "mudo": False}])

    eleitor = daemon._eleitor_de_microfone
    assert eleitor.chamadas == [("eleger", _J2)], (
        "o botão do Jogador 2 elegeu outro controle — é a mesa de quatro "
        f"elegendo sempre o mesmo: {eleitor.chamadas}"
    )
    assert backend.leds == {_J2: True}, (
        "o LED tem de acender no plástico de quem apertou, e só nele: "
        f"{backend.leds}"
    )


@pytest.mark.asyncio
async def test_a_borda_sem_endereco_nao_elege_ninguem() -> None:
    """A recusa é ATO: eleitor nenhum é chamado, LED nenhum acende."""
    backend = _BackendDaMesa((_J1, _J2))
    daemon = _DaemonDoGesto(backend)

    await _rodar_o_gesto(daemon, [{"uniq": "", "mudo": False}, {"mudo": False}])

    assert daemon._eleitor_de_microfone.chamadas == [], (
        "uma borda sem endereço elegeu alguém — é o gesto de um jogador virando "
        "eleição de outro"
    )
    assert backend.leds == {}, "e nenhum plástico pode acender por isso"


@pytest.mark.asyncio
async def test_o_mudo_de_quem_nao_elegeu_nao_tira_o_microfone_de_quem_elegeu() -> None:
    """A MESA DE QUATRO, na cena que o usuário nomeou — e era alcançável no 1º toque."""
    backend = _BackendDaMesa((_J1, _J2))
    daemon = _DaemonDoGesto(backend)

    await _rodar_o_gesto(
        daemon,
        [
            {"uniq": _J1, "mudo": False},
            {"uniq": _J2, "mudo": True},
        ],
    )

    eleitor = daemon._eleitor_de_microfone
    assert ("devolver", None) not in eleitor.chamadas, (
        "o mudo do Jogador 2 devolveu o microfone da MESA — tirou o padrão do "
        f"sistema da Jogadora 1, que nunca o soltou: {eleitor.chamadas}"
    )
    assert eleitor.eleito == _J1, "e a J1 continua sendo quem está com o mic"
    assert backend.leds[_J1] is True, (
        "o LED da J1 tem de continuar aceso — a J1 continua no ar"
    )
    assert backend.leds[_J2] is False, (
        "e o do J2 apaga: o mudo do firmware é dele, a luz é dele"
    )


@pytest.mark.asyncio
async def test_o_eleito_que_vai_a_mudo_devolve_de_verdade() -> None:
    """A outra metade: uma cura que mata o caminho de volta não é cura."""
    backend = _BackendDaMesa((_J1, _J2))
    daemon = _DaemonDoGesto(backend)

    await _rodar_o_gesto(
        daemon,
        [
            {"uniq": _J1, "mudo": False},
            {"uniq": _J1, "mudo": True},
        ],
    )

    eleitor = daemon._eleitor_de_microfone
    assert eleitor.chamadas == [("eleger", _J1), ("devolver", None)]
    assert eleitor.eleito is None, "a posse cai quando o eleito devolve"
    assert backend.leds[_J1] is False, "e o plástico apaga junto"


@pytest.mark.asyncio
async def test_sem_ninguem_eleito_o_mudo_nao_reelege_a_melhor_fonte() -> None:
    """Não se devolve o que não se tomou."""
    backend = _BackendDaMesa((_J1, _J2))
    daemon = _DaemonDoGesto(backend)

    await _rodar_o_gesto(daemon, [{"uniq": _J2, "mudo": True}])

    cegas = [c for c in daemon._eleitor_de_microfone.chamadas if c[0] == "devolver"]
    assert cegas == [], (
        "um mudo sem eleição prévia caiu em `devolver_o_microfone()`, que "
        f"escolhe a melhor fonte sozinho e troca o padrão do usuário: {cegas}"
    )
    escolhidos = {c[1] for c in daemon._eleitor_de_microfone.chamadas if c[0] == "eleger"}
    assert escolhidos <= {_J2}, (
        "a eleição alcançou um controle que NÃO apertou o botão: "
        f"{escolhidos - {_J2}}"
    )
    assert backend.leds == {_J2: True}, (
        "só a luz de quem apertou, e ACESA: ele acabou de entrar no ar"
    )


def test_o_pacote_pinta_os_dedos_pelos_enderecos_que_a_pagina_tem() -> None:
    """O pacote escreve `pos-touch` e `touch-ponto` (os dois), e a página os tem, com `posicao`."""
    import re
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix" / "interface"
    pagina = (raiz / "paginas" / "01-jogar.html").read_text(encoding="utf-8")  # (noqa-acento)
    for campo in ("pos-touch", "pos-touch-2", "touch-ponto", "touch-ponto-2"):
        assert f'data-campo="{campo}"' in pagina, f"a página perdeu o endereço `{campo}`"
    assert re.search(r'data-campo="pos-touch" data-hef-alvo="posicao"', pagina), (
        "o endereço do dedo deixou de ser do alvo `posicao`: o pacote escreve `x,y` e a página "
        "não o lê")
    fonte = (raiz / "pacotes" / "a02_controles.py").read_text(encoding="utf-8")
    assert '"touch-ponto": toque_ponto' in fonte and '"touch-ponto-2": toque_ponto2' in fonte
    assert "'.touch .ponto'" not in fonte, "o pacote voltou ao endereço que a página não tem"
