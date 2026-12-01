"""As entradas de cada controle da mesa: o primário pelo último estado, os do coop pelo leitor.

É o que a fonte do som do tato vivo olha para saber se a mão mexeu. MORDIDA: troque
`primary_uniq` por outro nome de campo, ou deixe de ler o leitor do jogador, e a prova reprova.
"""

from __future__ import annotations

from types import SimpleNamespace

from hefesto_dualsense4unix.daemon.subsystems.entradas_do_controle import (
    Entrada,
    entradas_do_daemon,
)

P1 = "aa:bb:cc:00:00:01"
P2 = "aa:bb:cc:00:00:02"


def test_as_entradas_do_daemon_trazem_o_primario_e_os_do_coop() -> None:
    foto = SimpleNamespace(
        buttons_pressed=frozenset({"l1"}), lx=10, ly=20, rx=30, ry=40, l2_raw=50, r2_raw=60)
    daemon = SimpleNamespace(
        controller=SimpleNamespace(primary_uniq=P1),
        _last_state=SimpleNamespace(
            buttons_pressed=frozenset({"cross"}), raw_lx=1, raw_ly=2, raw_rx=3, raw_ry=4,
            l2_raw=5, r2_raw=6),
        _coop_manager=SimpleNamespace(_players={P2: SimpleNamespace(
            reader=SimpleNamespace(snapshot=lambda: foto))}),
    )
    um, dois = entradas_do_daemon(daemon)
    assert (um.uniq, um.botoes, um.lx, um.l2) == (P1, frozenset({"cross"}), 1, 5)
    assert (dois.uniq, dois.botoes, dois.ly, dois.r2) == (P2, frozenset({"l1"}), 20, 60)


def test_o_leitor_que_falha_deixa_o_jogador_de_fora_e_o_resto_segue() -> None:
    def quebra() -> object:
        raise OSError("sem leitura")

    daemon = SimpleNamespace(
        controller=SimpleNamespace(primary_uniq=P1),
        _last_state=SimpleNamespace(buttons_pressed=(), raw_lx=300, l2_raw="x"),
        _coop_manager=SimpleNamespace(_players={P2: SimpleNamespace(
            reader=SimpleNamespace(snapshot=quebra))}),
    )
    assert entradas_do_daemon(daemon) == [Entrada(P1, frozenset(), 255, 128, 128, 128, 0, 0)]
