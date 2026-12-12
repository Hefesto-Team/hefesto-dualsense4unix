from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.app.actions.base import WidgetAccessMixin
from hefesto_dualsense4unix.app.alvo_de_edicao import AlvoDeEdicao, alvo_de_edicao
from hefesto_dualsense4unix.app.textos_de_aplicacao import (
    alvo_fora_da_mesa,
    coop_manda_nas_luzes,
    frase_de_guardado,
    frase_do_desfecho,
)

_AVISO_HEFESTO_DESLIGADO = (
    "Não consegui aplicar a cor — o Hefesto pode estar desligado "
    "(ligue na aba Sistema)"
)

_TOAST_COR_ENVIADA = "Cor enviada ao controle ({pct}% de brilho)"

_ASSUNTO_COR = "Cor ({pct}% de brilho)"


_AVISO_MESMO_DESENHO_NOS_QUATRO = (
    "O mesmo desenho foi para os {n} controles ligados."
)


def frase_do_envio(
    assunto: str,
    enviado: str,
    corpo: Any,
    host: Any,
    *,
    coop_aplica: bool = False,
) -> str:
    frase = frase_do_desfecho(
        assunto, corpo, host, coop_aplica=coop_aplica, nativo_aplica=False
    )
    return enviado if frase.startswith(f"{assunto} aplicado") else frase


class LightbarActionsMixin(WidgetAccessMixin):
    _current_rgb: tuple[int, int, int] = (255, 128, 0)
    _current_brightness: float = 1.0
    _pending_brightness: float = 1.0
    _refresh_guard: bool = False
    _brilho_pendente: bool = False
    _soltar_fiado: bool = False

    def _uniqs_conectados(self) -> list[str]:
        mapa = getattr(self, "_target_uniq_by_index", None)
        if not isinstance(mapa, dict):
            return []
        vistos: set[str] = set()
        saida: list[str] = []
        for _idx, uniq in sorted(mapa.items(), key=lambda kv: kv[0]):
            if isinstance(uniq, str) and uniq and uniq not in vistos:
                vistos.add(uniq)
                saida.append(uniq)
        return saida

    def _edit_uniq(self) -> AlvoDeEdicao:
        return alvo_de_edicao(self)


    def _msg_do_desenho(
        self,
        *,
        ok: bool,
        motivo: str | None,
        corpo: dict[str, Any] | None,
        descricao: str,
        feito: str,
        fazer: str,
    ) -> str:
        if not ok:
            return motivo or (
                f"Não consegui {fazer} o desenho das luzes — o Hefesto pode "
                "estar desligado (ligue na aba Sistema)"
            )
        assunto = f"Desenho das luzes ({descricao})"
        enviado = f"Desenho das luzes {feito} — {descricao}"
        if coop_manda_nas_luzes(self):
            frase = frase_de_guardado(
                assunto,
                alvo_ausente=alvo_fora_da_mesa(self),
                coop=True,
            ) or enviado
        else:
            frase = frase_do_envio(assunto, enviado, corpo, self, coop_aplica=True)
        quantos = self._quantos_recebem_o_desenho()
        if quantos >= 2:
            frase = f"{frase} {_AVISO_MESMO_DESENHO_NOS_QUATRO.format(n=quantos)}"
        return frase

    def _quantos_recebem_o_desenho(self) -> int:
        estado_alvo = self._edit_uniq()
        if estado_alvo.desconhecido or estado_alvo.uniq is not None:
            return 0
        return len(self._uniqs_conectados())

    @staticmethod
    def _descreve_player_leds(bits: list[bool] | tuple[bool, ...]) -> str:
        acesos = [str(i) for i, ligado in enumerate(bits, start=1) if ligado]
        if not acesos:
            return "todos os LEDs apagados"
        if len(acesos) == 1:
            return f"LED aceso: {acesos[0]}"
        return "LEDs acesos: " + ", ".join(acesos[:-1]) + " e " + acesos[-1]
