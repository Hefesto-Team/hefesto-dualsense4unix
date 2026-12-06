"""A borda do botão de microfone, COM ENDEREÇO — e o que a borda faz na mesa.

MIC-DA-MESA-ELEICAO-01 (01/09/2026). Este é o dono do *"quem apertou"*.

O PROBLEMA, e ele não é de preferência. O `hid-playstation` **consome** o botão
do microfone: a borda não vira evento evdev, o driver alterna `ds->mic_muted`
por conta própria e escreve o LED junto. Então não existe "botão do mic" com
endereço em lugar nenhum do produto:

* `EventTopic.BUTTON_DOWN` **não carrega `uniq`** — é contrato de perfil e de
  plugin, e dar-lhe um endereço quebraria os dois;
* `read_state()` só enxerga o PRIMÁRIO — numa mesa de quatro, três apertos
  ficariam sem dono.

O que existe é o report cru que cada controle entrega pelo PRÓPRIO fd — e nele
o bit do botão (`buttons[2]` bit 2) chega mesmo com o kernel consumindo a
borda. **A identidade vem do fd, não do report** — e é isso que
`backend.bordas_do_mic()` devolve.

**O GESTO É O BOTÃO, E NÃO O BIT DE MUDO — O-BOTAO-DO-MIC-SO-OBEDECE-A-MAO-01
(28/09/2026).** Até então a borda era a virada do bit `STATUS_MIC_MUDO` de
`status[1]`, a CONSEQUÊNCIA de um aperto — e esse bit vira com qualquer um que
escreva o mudo no firmware. Na sessão do usuário de 28/09 o branco teve três bordas
que ninguém deu, e cada uma elegeu o microfone da máquina e gravou o perfil
do usuário (*«eu não apertei o botão do Mic»*). O porquê inteiro está em
`core/backend_pydualsense._registrar_borda_do_mic`.

AS DUAS GUARDAS SÃO REUSADAS, NÃO REINVENTADAS. O sossego
(`hotkey.MIC_SOSSEGO_S`) e a carência pós-conexão (`lifecycle.INPUT_GRACE_SEC`)
existem por defeito medido. Escrever um debounce novo aqui criaria a segunda
régua sobre o mesmo estado, que é o defeito que esta casa já pagou onze vezes.

A JANELA DE SOSSEGO (MIC-REPIQUE-01, 19/08/2026) — a análise inteira, que
DESCEU DO `mic_button_loop` junto com a guarda, porque a análise continua valendo
palavra por palavra e o que mudou foi só o laço onde a guarda mora.

O journal da noite de 18→19/08 tem três `mic_hotkey_toggle` em 2,5 s às
01:52:27 — `muted=False`, `muted=True`, `muted=False`. Isso não é mão humana, e
o produto não tinha defesa nenhuma: toda a proteção estava terceirizada para o
debounce de 200 ms do antigo controle do mudo do sistema, que é inútil aqui por três
motivos, cada um verificável no fonte da época:

1. **O relógio dele começa no INÍCIO da chamada** (o instante era gravado ANTES
   dos subprocessos). Como a chamada roda `wpctl`/`pactl` com `timeout=2.0`,
   a chamada pode levar segundos — e quando termina o debounce já expirou faz tempo.
   A janela efetiva é ``max(0, 0.2 - duração)``, ou seja: ZERO sempre que o
   áudio demora.
2. **Ele protege a coisa errada.** 200 ms é medida de teclinha repicando; do
   outro lado está um estado LATCHED do sistema inteiro, invisível para quem
   está de controle na mão dentro de um jogo.
3. **Ele não sabe de onde vieram as bordas.** Esta casa já documentou o
   **micBtn fantasma** ao (re)conectar (`INPUT_GRACE_SEC`) e já pegou áudio do
   próprio microfone sendo lido como estado de botão (commit `702f5b6`).

A guarda daqui não precisa saber qual das fontes disparou: a guarda é contada a
partir do último gesto ACEITO e engole tudo que chegar dentro de
`MIC_SOSSEGO_S`. O preço de um falso engolir é um toque ignorado — visível e
refazível num segundo; o preço de um falso gesto era a usuária muda no jogo sem
saber, e passa a ser o microfone do sistema trocando sozinho.

**O QUE MUDOU NA GUARDA, e é por causa do endereço:** o sossego passou a ser
POR CONTROLE. Ele era um relógio SÓ porque o gesto era um só (o mudo do
sistema); com quatro na mesa, uma janela global faria dois jogadores que
apertam junto virarem um gesto, e o do segundo sumiria calado.
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:  # pragma: no cover
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)


def _bordas(backend: Any) -> dict[str, tuple[Any, ...]]:
    """`backend.bordas_do_mic()` quando o backend sabe responder; `{}` senão.

    Toma o `_io_lock` e o mapa da posse, que qualquer fio pode segurar: o laço só a chama por
    `asyncio.to_thread` (O-LACO-NAO-ESPERA-A-TRAVA-DE-ESCRITA-NAS-BORDAS-DO-MICROFONE-01).
    """
    ler = getattr(backend, "bordas_do_mic", None)
    if not callable(ler):
        return {}
    try:
        valor = ler()
    except Exception as exc:  # pragma: no cover
        logger.warning("mic_da_mesa_leitura_falhou", err=str(exc))
        return {}
    return valor if isinstance(valor, dict) else {}


async def mic_da_mesa_loop(daemon: DaemonProtocol) -> None:
    """Vê as bordas por `uniq`, aplica as guardas, publica `MIC_DA_MESA`. Não escreve nada.

    Quem elege é `integrations/eleicao_de_microfone.py` e quem acende é `backend.set_mic_led`.
    A primeira leitura de cada controle não dispara (a carência: o contador do hotplug não é
    gesto). Lê na subida e depois de cada sino do backend (``ouvir_o_mic``: o aperto, o bit de
    mudo, o controle que entra ou sai) ou conexão que muda; backend sem sino só nessas duas.
    """
    from hefesto_dualsense4unix.core.events import EventTopic
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import _acordar_com

    laco = asyncio.get_running_loop()
    relogio = laco.time
    sino = asyncio.Event()

    def _tocar() -> None:
        with contextlib.suppress(RuntimeError):
            laco.call_soon_threadsafe(sino.set)

    visto: dict[str, int] = {}
    ultimo_por_uniq: dict[str, float] = {}
    nasceu_em = relogio()
    repiques = 0
    ouvido: Any = None
    desfazer: Any = None
    inscrever = getattr(daemon.bus, "subscribe", None)
    filas = [
        (topico, inscrever(topico))
        for topico in (EventTopic.CONTROLLER_CONNECTED, EventTopic.CONTROLLER_DISCONNECTED)
        if callable(inscrever)
    ]
    for _topico, fila in filas:
        _acordar_com(fila, sino.set)
    try:
        while not daemon._is_stopping():
            for _topico, fila in filas:
                while not fila.empty():
                    fila.get_nowait()
            backend = getattr(daemon, "controller", None)
            if backend is not ouvido:
                if callable(desfazer):
                    desfazer()
                ouvir = getattr(backend, "ouvir_o_mic", None)
                desfazer = ouvir(_tocar) if callable(ouvir) else None
                ouvido = backend
            if backend is not None:
                repiques = await _uma_leitura(
                    daemon, backend, relogio(), nasceu_em, visto, ultimo_por_uniq, repiques
                )
            await sino.wait()
            sino.clear()
    finally:
        if callable(desfazer):
            desfazer()
        for topico, fila in filas:
            daemon.bus.unsubscribe(topico, fila)


async def _uma_leitura(
    daemon: DaemonProtocol,
    backend: Any,
    agora: float,
    nasceu_em: float,
    visto: dict[str, int],
    ultimo_por_uniq: dict[str, float],
    repiques: int,
) -> int:
    """Uma leitura das bordas e as guardas de sempre (carência, sossego por controle)."""
    from hefesto_dualsense4unix.daemon.lifecycle import INPUT_GRACE_SEC
    from hefesto_dualsense4unix.daemon.subsystems.hotkey import MIC_SOSSEGO_S

    atual = await asyncio.to_thread(_bordas, backend)
    for uniq in list(visto):
        if uniq not in atual:
            visto.pop(uniq, None)
            ultimo_por_uniq.pop(uniq, None)
    for uniq, borda in atual.items():
        seq, mudo, quando = borda[:3]
        em_voo = bool(borda[3]) if len(borda) > 3 else False
        anterior = visto.get(uniq)
        visto[uniq] = seq
        if anterior is None or seq == anterior:
            continue
        if (agora - nasceu_em) < INPUT_GRACE_SEC:
            logger.debug("mic_da_mesa_carencia", uniq=uniq)
            continue
        desde = agora - ultimo_por_uniq.get(uniq, float("-inf"))
        if desde < MIC_SOSSEGO_S:
            repiques += 1
            logger.debug(
                "mic_da_mesa_repique_engolido", uniq=uniq, desde_s=round(desde, 3)
            )
            continue
        ultimo_por_uniq[uniq] = agora
        logger.info(
            "mic_da_mesa_borda",
            uniq=uniq,
            mudo=mudo,
            seq=seq,
            repiques_engolidos=repiques,
        )
        repiques = 0
        daemon.bus.publish(
            _TOPICO,
            {"uniq": uniq, "mudo": mudo, "seq": seq, "em": quando, "em_voo": em_voo},
        )
    return repiques


def start_mic_da_mesa(daemon: DaemonProtocol) -> None:
    """Sobe o laço das bordas. Idempotente do ponto de vista do chamador."""
    task = asyncio.create_task(mic_da_mesa_loop(daemon), name="mic_da_mesa_loop")
    daemon._tasks.append(task)
    logger.info("mic_da_mesa_iniciado")


def _topico() -> str:
    from hefesto_dualsense4unix.core.events import EventTopic

    return str(EventTopic.MIC_DA_MESA)


_TOPICO = _topico()


__all__ = ["mic_da_mesa_loop", "start_mic_da_mesa"]
