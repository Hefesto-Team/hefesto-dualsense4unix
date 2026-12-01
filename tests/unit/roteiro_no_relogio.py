"""O que os roteiros do piloto no WebKit dividem: o tempo anda pelo relógio do piloto.

Os roteiros de `test_a_recusa_chega_ao_cartao` e dos arquivos irmãos esperavam 20 s de parede
(`GLib.timeout_add` encadeado) para ver o que o piloto faz em 20 s do SEU relógio. O piloto recebe
o relógio e o agendador do tique (`Piloto(relogio=, agendar=)`); aqui o tempo anda quando o roteiro
manda, e entre um passo e o outro o laço do GTK roda até as respostas do WebKit chegarem: o que o
roteiro vê é o que o piloto desenhou naquele instante, sem depender da carga da máquina.
O `LeitorDoEstado` é a exceção: lê num fio próprio, na parede. Quem troca a mesa no meio do roteiro
espera o leitor trazê-la (`esperar_o_leitor`) antes de andar o relógio.
Sem prefixo `test_` (como `janela_aberta_comum.py`): quem o importa roda em processo próprio.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import pytest

from tests.unit.test_o_fio_da_janela_nunca_espera import (
    _a_interface_no_relogio,
    _RelogioDeMentira,
)

PASSO_S = 0.05

TETO_REAL_DE_UMA_ESPERA_S = 30.0


class Roteiro:
    """O relógio de mentira, o laço do GTK e as perguntas ao WebKit que ainda não voltaram."""

    def __init__(self, gtk: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        from gi.repository import GLib

        self.gtk = gtk
        self.relogio = _RelogioDeMentira()
        self.pendentes = 0
        self.ocupado: Callable[[], bool] = lambda: False
        self._acordador = GLib.timeout_add(20, lambda: True)
        self._glib = GLib
        _a_interface_no_relogio(monkeypatch, self.relogio)

    def fechar(self) -> None:
        self._glib.source_remove(self._acordador)

    def drenar_ate(self, condicao: Callable[[], bool]) -> bool:
        """Roda o laço do GTK até a condição valer; o teto real só impede o roteiro de pendurar."""
        fim = time.perf_counter() + TETO_REAL_DE_UMA_ESPERA_S
        while not condicao():
            if time.perf_counter() > fim:
                return False
            self.gtk.main_iteration_do(True)
        while self.gtk.events_pending():
            self.gtk.main_iteration_do(False)
        return True

    def assentar(self) -> None:
        """Espera, em tempo real, as respostas do WebKit e a pintura que o piloto pediu."""
        assert self.drenar_ate(lambda: self.pendentes == 0 and not self.ocupado()), (
            "o WebKit não respondeu dentro do teto real do roteiro")

    def perguntar(self, ponte: Any, js: str, ao_ler: Callable[[Any, Any], None]) -> None:
        """A pergunta ao WebKit; o roteiro só anda quando a resposta voltar."""
        self.pendentes += 1

        def voltou(valor: Any, erro: Any) -> None:
            self.pendentes -= 1
            ao_ler(valor, erro)

        ponte.perguntar(js, voltou)

    def esperar_o_leitor(self, leitor: Any, estado: Any) -> None:
        """Roda o laço até o `LeitorDoEstado` trazer `estado`: o fio anda na parede."""
        assert self.drenar_ate(lambda: leitor.ultimo()[0] is estado), (
            "o leitor do estado não trouxe a mesa nova dentro do teto real do roteiro")

    def esperar(self, segundos: float) -> None:
        """Anda `segundos` do relógio do piloto, tique a tique, sem pular nenhum."""
        restante = segundos
        while restante > 1e-9:
            passo = min(PASSO_S, restante)
            self.relogio.andar(passo)
            restante -= passo
            self.assentar()
        self.assentar()

