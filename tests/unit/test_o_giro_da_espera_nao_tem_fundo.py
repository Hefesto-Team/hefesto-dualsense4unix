from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.janela`, que carrega o GTK")

from hefesto_dualsense4unix.interface import janela as jn

from gi.repository import Gtk  # isort: skip

CENARIO = (200, 40, 120)
LARGURA, ALTURA = 400, 300


class _PaginaQueSoPintaInteira(Gtk.DrawingArea):
    def __init__(self) -> None:
        super().__init__()
        self.set_size_request(LARGURA, ALTURA)
        self.connect("draw", self._pintar)

    def get_zoom_level(self) -> float:
        return 1.0

    def _pintar(self, _area: Any, cr: Any) -> bool:
        x0, y0, x1, y1 = cr.clip_extents()
        if x1 - x0 >= LARGURA and y1 - y0 >= ALTURA:
            cr.set_source_rgb(*(c / 255 for c in CENARIO))
            cr.paint()
        return False


def _rodar(segundos: float) -> None:
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.005)


@pytest.fixture
def cena() -> Iterator[tuple[Any, Any]]:
    pagina = _PaginaQueSoPintaInteira()
    giro = jn.GiroDaEspera(pagina)
    janela = Gtk.OffscreenWindow()
    janela.add(getattr(giro, "camada", pagina))
    janela.show_all()
    _rodar(0.1)
    try:
        yield janela, giro
    finally:
        giro.soltar()
        janela.destroy()


def _cores_em_volta_do_centro(janela: Any) -> list[tuple[int, int, int]]:
    foto = janela.get_pixbuf()
    cru, passo, canais = foto.get_pixels(), foto.get_rowstride(), foto.get_n_channels()
    meio = jn.TAMANHO_DO_GIRO_PX // 2
    cx, cy = LARGURA // 2, ALTURA // 2 + jn.DESCIDA_DO_CENTRO_PX
    return [tuple(cru[y * passo + x * canais:][:3])
            for y in range(cy - meio, cy + meio) for x in range(cx - meio, cx + meio)]


def test_o_giro_aparece_sobre_o_cenario_sem_quadrado_em_volta(cena: tuple[Any, Any]) -> None:
    janela, giro = cena
    giro._mostrar()
    _rodar(0.3)
    cores = _cores_em_volta_do_centro(janela)
    assert giro.visivel
    assert cores[0] == cores[-1] == CENARIO, (cores[0], cores[-1])
    assert len(set(cores)) > 1, "o giro não foi desenhado"
    giro.soltar()
    _rodar(0.1)
    assert set(_cores_em_volta_do_centro(janela)) == {CENARIO}, "o giro ficou na tela"
