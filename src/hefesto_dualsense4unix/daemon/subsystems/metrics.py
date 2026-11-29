"""Subsystem de métricas Prometheus — HTTP exposition text format (sem dep externa)."""
from __future__ import annotations

import asyncio
import http.server
import socketserver
import threading
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.numero_do_ambiente import numero_do_ambiente

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.context import DaemonContext
    from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig

logger = get_logger(__name__)

_BIND_HOST = "127.0.0.1"

PRAZO_DO_CLIENTE_S = 2.0
PRAZO_DA_PARADA_S = 2.0

ENV_METRICS_PORT = "HEFESTO_DUALSENSE4UNIX_METRICS_PORT"

_LabeledSeries = list[tuple[dict[str, str], int | float]]


def _porta_efetiva(porta_da_config: int) -> int:
    """A porta do endpoint, com a variável de ambiente vencendo a config."""
    return numero_do_ambiente(ENV_METRICS_PORT, porta_da_config, piso=1, teto=65535)


def _format_counter(name: str, help_text: str, value: int | float) -> str:
    """Formata um contador simples em Prometheus text exposition."""
    return (
        f"# HELP {name} {help_text}\n"
        f"# TYPE {name} counter\n"
        f"{name} {value}\n"
    )


def _format_gauge(name: str, help_text: str, value: int | float) -> str:
    """Formata um gauge simples em Prometheus text exposition."""
    return (
        f"# HELP {name} {help_text}\n"
        f"# TYPE {name} gauge\n"
        f"{name} {value}\n"
    )


def _render_labeled(
    name: str, help_text: str, metric_type: str, series: _LabeledSeries
) -> str:
    """Renderiza uma família de métricas com labels em text exposition."""
    lines: list[str] = [
        f"# HELP {name} {help_text}",
        f"# TYPE {name} {metric_type}",
    ]
    for label_dict, value in series:
        label_str = ",".join(f'{k}="{v}"' for k, v in label_dict.items())
        lines.append(f"{name}{{{label_str}}} {value}")
    lines.append("")
    return "\n".join(lines)


class MetricsCollector:
    """Coleta métricas do StateStore e do estado do controller."""

    def __init__(
        self,
        store: Any,
        controller: Any,
        bus: Any = None,
        daemon: Any = None,
    ) -> None:
        self._store = store
        self._controller = controller
        self._bus = bus
        self._daemon = daemon

    def _controles(self, snap: Any) -> list[tuple[int, str, bool, int | float]]:
        """Um item por controle: ``(jogador, transporte, conectado, bateria)``.

        A fonte é a do ``daemon.state_full`` (``describe_controllers``, só getattrs
        baratos, sem HID) e o número é o do cartão «Controle N» da janela: o slot
        da sessão e, sem ele, a posição. Sem a fonte (backend sem a lista), cai no
        controle do topo do store, como `jogador="1"`.
        """
        describe = getattr(self._controller, "describe_controllers", None)
        entradas: list[dict[str, Any]] = []
        if callable(describe):
            try:
                bruto = describe()
            except Exception as exc:
                logger.debug("metrics_describe_controllers_falhou", err=str(exc))
                bruto = None
            if isinstance(bruto, list):
                entradas = [e for e in bruto if isinstance(e, dict)]
        if not entradas:
            conectado = snap.controller is not None
            transporte = (
                getattr(snap.controller, "transport", "usb") or "usb"
                if conectado
                else "unknown"
            )
            bateria = snap.last_battery_pct if snap.last_battery_pct is not None else -1
            return [(1, str(transporte), conectado, bateria)]

        from hefesto_dualsense4unix.daemon.ipc_handlers import _numero_de_exibicao

        itens: dict[int, tuple[int, str, bool, int | float]] = {}
        for entrada in entradas:
            if self._daemon is not None and "player_slot" not in entrada:
                entrada = {**entrada, "player_slot": self._slot_de(entrada.get("uniq"))}
            jogador = _numero_de_exibicao(entrada)
            conectado = bool(entrada.get("connected"))
            transporte = str(entrada.get("transport") or "unknown")
            bateria = entrada.get("battery_pct")
            valor: int | float = (
                bateria
                if conectado and isinstance(bateria, (int, float)) and not isinstance(bateria, bool)
                else -1
            )
            itens.setdefault(jogador, (jogador, transporte, conectado, valor))
        return [itens[j] for j in sorted(itens)]

    def _slot_de(self, uniq: Any) -> int | None:
        """Slot de sessão do controle `uniq` (leitura pura, sem atribuir)."""
        if not isinstance(uniq, str):
            return None
        registro = getattr(self._daemon, "identity_registry", None)
        slot_de = getattr(registro, "slot_for", None)
        if not callable(slot_de):
            return None
        try:
            bruto = slot_de(uniq, assign=False)
        except Exception as exc:
            logger.debug("metrics_slot_falhou", err=str(exc))
            return None
        if isinstance(bruto, int) and not isinstance(bruto, bool):
            return bruto
        return None

    def collect(self) -> str:
        """Gera o payload completo em Prometheus text exposition format."""
        snap = self._store.snapshot()
        counters = snap.counters

        parts: list[str] = []

        parts.append(
            _format_counter(
                "hefesto_poll_ticks_total",
                "Total de ticks do poll loop",
                counters.get("poll.tick", 0),
            )
        )

        controles = self._controles(snap)
        parts.append(
            _render_labeled(
                "hefesto_controller_connected",
                "1 se o controle do jogador está conectado, 0 caso contrário",
                "gauge",
                [
                    ({"jogador": str(j), "transport": t}, 1 if ok else 0)
                    for j, t, ok, _bat in controles
                ],
            )
        )

        parts.append(
            _render_labeled(
                "hefesto_battery_pct",
                "Nível de bateria do controle do jogador em porcentagem (-1 se desconhecido)",
                "gauge",
                [({"jogador": str(j)}, bat) for j, _t, _ok, bat in controles],
            )
        )

        ipc_series: _LabeledSeries = []
        for key, value in counters.items():
            if key.startswith("ipc.") and key.count(".") >= 2:
                rest = key[len("ipc."):]
                last_dot = rest.rfind(".")
                method = rest[:last_dot]
                status = rest[last_dot + 1:]
                ipc_series.append(({"method": method, "status": status}, value))

        if ipc_series:
            parts.append(
                _render_labeled(
                    "hefesto_ipc_requests_total",
                    "Requisições IPC recebidas por método e status",
                    "counter",
                    ipc_series,
                )
            )
        else:
            parts.append(
                _format_counter(
                    "hefesto_ipc_requests_total",
                    "Requisições IPC recebidas",
                    0,
                )
            )

        udp_accepted = counters.get("udp.accepted", 0)
        udp_limited = counters.get("udp.rate_limited", 0)
        parts.append(
            _render_labeled(
                "hefesto_udp_packets_total",
                "Pacotes UDP recebidos por resultado",
                "counter",
                [
                    ({"result": "accepted"}, udp_accepted),
                    ({"result": "rate_limited"}, udp_limited),
                ],
            )
        )

        contagem_do_bus = (
            self._bus.contagem_por_topico() if self._bus is not None else {}
        )
        event_series: _LabeledSeries = [
            ({"topic": topico}, valor) for topico, valor in sorted(contagem_do_bus.items())
        ]

        if event_series:
            parts.append(
                _render_labeled(
                    "hefesto_events_dispatched_total",
                    "Eventos publicados no bus por tópico",
                    "counter",
                    event_series,
                )
            )
        else:
            parts.append(
                _format_counter(
                    "hefesto_events_dispatched_total",
                    "Eventos publicados no bus",
                    0,
                )
            )

        parts.append(
            _format_counter(
                "hefesto_button_down_emitted_total",
                "Total de eventos de botão pressionado emitidos",
                counters.get("button.down.emitted", 0),
            )
        )
        parts.append(
            _format_counter(
                "hefesto_button_up_emitted_total",
                "Total de eventos de botão liberado emitidos",
                counters.get("button.up.emitted", 0),
            )
        )

        return "\n".join(parts)


def _make_handler(collector: MetricsCollector) -> type[http.server.BaseHTTPRequestHandler]:
    """Retorna uma classe de handler com o collector embutido via closure."""

    class _MetricsHandler(http.server.BaseHTTPRequestHandler):
        """Handler HTTP que serve o endpoint /metrics."""

        timeout = PRAZO_DO_CLIENTE_S

        def do_GET(self) -> None:
            if self.path == "/metrics":
                try:
                    payload = collector.collect().encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                except Exception as exc:
                    logger.warning("metrics_handler_error", err=str(exc))
                    self.send_error(500, str(exc))
            else:
                self.send_error(404, "somente /metrics está disponível")

        def log_message(self, fmt: str, *args: Any) -> None:
            """Silencia logs do http.server para não poluir structlog."""

    return _MetricsHandler


class _ServidorDeMetricas(socketserver.ThreadingTCPServer):
    """``ThreadingTCPServer`` que religa a porta em ``TIME_WAIT``.

    Cada conexão tem a sua thread, de fundo e sem ser esperada no ``server_close``: um cliente
    que conecta e não diz nada não segura os pedidos seguintes nem a parada, e o handler o solta
    em ``PRAZO_DO_CLIENTE_S``.

    O ``allow_reuse_address`` tem de existir ANTES do bind, e o bind é do
    construtor: atribuído à instância depois dele, não muda nada, e o daemon que
    reinicia com uma conexão da porta ainda em ``TIME_WAIT`` sobe sem métricas.
    """

    allow_reuse_address = True
    daemon_threads = True
    block_on_close = False


class MetricsSubsystem:
    """Subsystem que expõe métricas em formato Prometheus via HTTP."""

    name = "metrics"

    def __init__(self, daemon: Any = None) -> None:
        self._daemon = daemon
        self._server: socketserver.TCPServer | None = None
        self._thread: threading.Thread | None = None

    async def start(self, ctx: DaemonContext) -> None:
        """Inicia o servidor HTTP de métricas em thread daemon."""
        cfg = ctx.config
        port: int = _porta_efetiva(getattr(cfg, "metrics_port", 9090))
        collector = MetricsCollector(
            store=ctx.store,
            controller=ctx.controller,
            bus=ctx.bus,
            daemon=self._daemon,
        )
        handler_cls = _make_handler(collector)

        try:
            server = _ServidorDeMetricas((_BIND_HOST, port), handler_cls)
        except OSError as exc:
            logger.warning(
                "metrics_bind_failed",
                host=_BIND_HOST,
                port=port,
                err=str(exc),
            )
            return

        self._server = server
        self._thread = threading.Thread(
            target=server.serve_forever,
            daemon=True,
            name=f"hefesto-metrics-{port}",
        )
        self._thread.start()
        logger.info("metrics_subsystem_started", host=_BIND_HOST, port=port)

    async def stop(self) -> None:
        """Para o servidor HTTP sem esperar cliente algum, fora do laço do serviço. Idempotente."""
        servidor, self._server = self._server, None
        fio, self._thread = self._thread, None
        if servidor is not None:
            try:
                await asyncio.wait_for(
                    asyncio.to_thread(servidor.shutdown), timeout=PRAZO_DA_PARADA_S
                )
            except asyncio.TimeoutError:
                logger.warning("metrics_stop_timeout", prazo_s=PRAZO_DA_PARADA_S)
            except Exception as exc:
                logger.warning("metrics_stop_error", err=str(exc))
            try:
                servidor.server_close()
            except Exception as exc:
                logger.warning("metrics_stop_error", err=str(exc))
        if fio is not None:
            await asyncio.to_thread(fio.join, PRAZO_DA_PARADA_S)
        logger.info("metrics_subsystem_stopped")

    def is_enabled(self, config: DaemonConfig) -> bool:
        """Habilitado só com ``metrics_enabled`` — a mão é ``hefesto metrics ligar``."""
        return bool(getattr(config, "metrics_enabled", False))


__all__ = ["MetricsCollector", "MetricsSubsystem"]
