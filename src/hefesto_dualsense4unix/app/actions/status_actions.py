from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from hefesto_dualsense4unix.app import mesa
from hefesto_dualsense4unix.app.actions.base import (
    WidgetAccessMixin,
)
from hefesto_dualsense4unix.app.alvo_de_edicao import (
    AlvoDeEdicao,
)
from hefesto_dualsense4unix.interface.cartao_do_controle import (
    ALL_BUTTONS,
    GRID_BOTOES,
)
from hefesto_dualsense4unix.utils.i18n import _
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


MINUTOS_ENTRE_TENTATIVAS = 2


def texto_de_controle_nao_adotado(state: dict[str, Any] | None) -> str:
    if not isinstance(state, dict):
        return ""
    bloco = state.get("controles_sem_driver")
    if not isinstance(bloco, dict):
        return ""
    quantos = bloco.get("quantidade")
    if not isinstance(quantos, int) or isinstance(quantos, bool) or quantos <= 0:
        return ""
    if quantos == 1:
        return _(
            "Um controle está ligado, mas o sistema não conseguiu entregá-lo "
            "ao Hefesto — ele acende e não aparece aqui. O Hefesto tenta "
            "trazê-lo sozinho, e a próxima tentativa é em até {min} minutos. "
            "Se ele não voltar, desligue o controle segurando o botão PS por "
            "10 segundos e ligue de novo."
        ).format(min=MINUTOS_ENTRE_TENTATIVAS)
    return _(
        "{n} controles estão ligados, mas o sistema não conseguiu entregá-los "
        "ao Hefesto — eles acendem e não aparecem aqui. O Hefesto tenta "
        "trazê-los sozinho, e a próxima tentativa é em até {min} minutos. Se "
        "eles não voltarem, desligue cada um segurando o botão PS por 10 "
        "segundos e ligue de novo."
    ).format(n=quantos, min=MINUTOS_ENTRE_TENTATIVAS)


class StatusActionsMixin(WidgetAccessMixin):
    _reconnect_state: str = "online"
    _consecutive_failures: int = 0
    _first_poll_succeeded: bool = False
    _live_inflight: bool = False
    _profile_inflight: bool = False
    _reconnect_inflight: bool = False
    _profile_falhas_seguidas: int = 0
    _status_cards: dict[tuple[Any, ...], Any]
    _status_card_keys: list[tuple[Any, ...]]
    _target_combo: Any
    _target_combo_rows: list[tuple[str, int | None]]
    _target_combo_updating: bool
    _target_combo_visible: bool
    _target_combo_active: int
    _target_buttons: list[Any]
    _external_buttons: list[Any]
    _externals: list[dict[str, Any]]
    _externals_fetch_ts: float = 0.0
    _externals_inflight: bool = False
    _externals_sig: tuple[str, ...] | None = None
    _alvo_de_edicao: AlvoDeEdicao
    _target_uniq_by_index: dict[int, str | None]
    _target_label_by_index: dict[int, str]
    _edit_badge: Any = None
    _target_strip: Any = None
    _numero_faixa: Any = None
    _numero_box: Any = None
    _numero_botoes: list[Any]
    _numero_total: int = 0
    _numero_updating: bool = False
    _numero_visivel: bool = False
    _edit_target_slot: int | None = None
    _target_slot_by_index: dict[int, int | None]
    _coop_ligado: bool = False
    _modo_nativo_ligado: bool = False
    _rumble_badge: Any = None
    _mic_monitor: Any = None
    _banner_nao_adotado: Any = None


    _no_jogo_paineis: Any = None
    _no_jogo_keys: Any = None
    _no_jogo_slot: Any = None
    _no_jogo_contexto: Any = None
    _no_jogo_recado: Any = None
    _no_jogo_perfil: Any = None
    _no_jogo_vazio: Any = None


    _rota_de_som: Any = None
    _rota_inflight: bool = False
    _rota_sink: str = ""
    _canais_de_som: Mapping[str, str] = {}
    _regra_do_sono: bool | None = None
    _ultimo_estado_global: dict[str, str] = {}  # noqa: RUF012

    @staticmethod
    def _bateria_da_mesa(state: dict[str, Any]) -> tuple[float, str]:
        bruto = state.get("battery_pct")
        tem_numero = isinstance(bruto, (int, float)) and not isinstance(bruto, bool)
        mesa_publicada = isinstance(state.get("controllers"), list)
        if mesa_publicada and not StatusActionsMixin._connected_controllers(state):
            return (0.0, "— %")
        if not tem_numero:
            return (0.0, "— %")
        assert isinstance(bruto, (int, float))
        return (bruto / 100, f"{bruto} %")


    @staticmethod
    def _por_numero_de_identidade(
        conectados: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:

        def _chave(entry: dict[str, Any]) -> tuple[int, int]:
            slot = entry.get("player_slot")
            if isinstance(slot, int) and not isinstance(slot, bool):
                return (0, slot)
            return (1, 0)

        return sorted(conectados, key=_chave)


    @staticmethod
    def _connected_controllers(state: dict[str, Any]) -> list[dict[str, Any]]:
        return mesa.controles_conectados(state)


__all__ = [
    "ALL_BUTTONS",
    "GRID_BOTOES",
    "MINUTOS_ENTRE_TENTATIVAS",
    "StatusActionsMixin",
    "texto_de_controle_nao_adotado",
]
