"""O-DEGRAU-DO-MEIO-E-A-FRASE-DA-FAIXA-SE-LIGAM-DEPOIS-DA-B9-01: a frase da faixa se liga na 08.

D-2911-A-FRASE-DA-FAIXA-DIZ-A-CAUSA-MEDIDA: quando o «Descobrir a faixa» termina sem faixa, a
linha do receptor diz a causa medida (`receptor_sem_fio.frase_do_fim`) no lugar da frase
genérica, com o mesmo «Tentar de novo» e a explicação na dica (o desenho escolhido, opção A). A
causa é do receptor do gesto: a linha de outro receptor segue oferecendo o «Descobrir a faixa».

O degrau do meio (`radio_da_mesa.ordem_de_ceder`) segue desligado: ele espera a medida de a
ponte do firmware tocar os dois blocos por relatório, e a taxa que cede não tem
quem a aplique na ponte; por isso a entrada dele fica no `_SEM_CAMINHO_HOJE`, dita no relato.

A MORDIDA (executada, com o md5 conferido na volta): o `_o_fim_da_descoberta` devolvendo `""`
→ as réguas de causa reprovam, e a linha volta à frase genérica.
"""

from __future__ import annotations

import re

import pytest

from hefesto_dualsense4unix.integrations import receptor_sem_fio as rx
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from tests.unit.test_o_receptor_2_4g_na_aba_conexoes import (  # noqa: F401
    _cena,
    _clicar,
    _descoberta_limpa,
    _evitados,
    _linha,
    _na_tela,
    _receptor,
    _uma_leitura_por_medida,
)

CHAVE = "aaaa:bbbb"
GENERICA = "Precisa de um aparelho no Bluetooth"
CAUSAS = {
    rx.CAUSA_SALTA: (
        "Salta de canal: passa pela faixa toda",
        "Ele troca de canal o tempo todo, então não tem uma faixa só. Clique para medir de novo.",
    ),
    rx.CAUSA_SEM_MUDANCA: (
        "O mapa de canais não mudou com ele",
        "O mapa de canais não mudou com ele. Clique para medir de novo.",
    ),
    rx.CAUSA_SEM_MAPA: ("Precisa de um aparelho no Bluetooth para medir", a08.FAIXA_NAO_ACHADA),
}


def _terminar_sem_faixa(causa: str) -> None:
    d = a08._DESCOBERTA
    d.chave, d.passo, d.causa = CHAVE, rx.PASSO_NADA, causa


@pytest.mark.parametrize("causa", sorted(CAUSAS))
def test_a_linha_diz_a_causa_medida_com_o_mesmo_tentar_de_novo(causa: str) -> None:
    """Prova da D-2911-A-FRASE-DA-FAIXA-DIZ-A-CAUSA-MEDIDA."""
    frase, dica = CAUSAS[causa]
    _terminar_sem_faixa(causa)

    linha = _linha(a08.html_dos_canais(_cena([_receptor(CHAVE, "mouse")])), CHAVE)

    assert f"<span>{frase} · Tentar de novo</span>" in linha
    assert f'title="{dica}"' in linha
    assert re.search(rf'aria-label="{re.escape(frase)} · Tentar de novo · [^"]+"', linha), linha
    assert 'data-gesto="receptor-descobrir"' in linha


def test_a_causa_dita_nao_traz_a_frase_generica_no_rotulo() -> None:
    _terminar_sem_faixa(rx.CAUSA_SALTA)

    linha = _linha(a08.html_dos_canais(_cena([_receptor(CHAVE, "mouse")])), CHAVE)

    assert f"<span>{GENERICA}" not in linha


def test_a_causa_e_do_receptor_do_gesto_e_o_outro_segue_oferecendo_o_descobrir() -> None:
    _terminar_sem_faixa(rx.CAUSA_SALTA)
    cena = _cena([_receptor(CHAVE, "mouse"), _receptor("cccc:dddd", "teclado")])

    html = a08.html_dos_canais(cena)

    assert "Salta de canal" in _linha(html, CHAVE)
    outra = _linha(html, "cccc:dddd")
    assert "Salta de canal" not in outra
    assert f"<span>{a08.DESCOBRIR_A_FAIXA}</span>" in outra


def test_sem_causa_dita_a_linha_cai_na_frase_de_sempre() -> None:
    _terminar_sem_faixa("")

    linha = _linha(a08.html_dos_canais(_cena([_receptor(CHAVE, "mouse")])), CHAVE)

    assert f"<span>{a08.TENTAR_DE_NOVO}</span>" in linha
    assert a08.FAIXA_NAO_ACHADA in linha


def test_o_gesto_inteiro_que_termina_saltando_chega_na_linha() -> None:
    _na_tela(_receptor(CHAVE, "mouse"))
    _clicar(CHAVE)
    a08._andar_a_descoberta({}, 1.0, False)
    desde = a08._DESCOBERTA.desde
    sem = _evitados(*range(49, 71))
    a08._andar_a_descoberta(sem, desde + rx.ESPERA_DA_MEDIDA_S, False)
    a08._andar_a_descoberta(sem, desde + rx.ESPERA_DA_MEDIDA_S + 1, True)
    desde = a08._DESCOBERTA.desde
    com = _evitados(*range(49, 71), *range(0, 40, 3))
    a08._andar_a_descoberta(com, desde + rx.ESPERA_DA_MEDIDA_S, True)

    assert a08._DESCOBERTA.passo == rx.PASSO_NADA
    assert a08._DESCOBERTA.causa == rx.CAUSA_SALTA
    linha = _linha(a08.html_dos_canais(_cena([_receptor(CHAVE, "mouse")])), CHAVE)
    assert "<span>Salta de canal: passa pela faixa toda · Tentar de novo</span>" in linha


def test_o_degrau_do_meio_segue_desligado_ate_a_medida_do_firmware() -> None:
    from hefesto_dualsense4unix.integrations import radio_da_mesa

    assert radio_da_mesa.DEGRAU_DO_MEIO_LIGADO is False
