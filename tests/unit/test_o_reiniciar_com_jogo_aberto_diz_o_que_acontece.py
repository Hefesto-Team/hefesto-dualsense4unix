from __future__ import annotations

from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import reposicao_dos_lancadores as rl

_RAIZ = Path(__file__).resolve().parents[2]


def test_com_jogo_aberto_a_frase_diz_que_os_controles_do_jogo_ficam() -> None:
    frase = rl.frase_do_recibo(rl.Recibo(barrado_por_jogo=True))
    assert "sem tirar os controles do jogo" in frase
    assert "próximo" not in frase
    assert frase == "Tem jogo aberto: o serviço voltou sem tirar os controles do jogo."


def test_com_jogo_aberto_o_recibo_nao_vira_recado_na_tela() -> None:
    assert rl.Recibo(barrado_por_jogo=True).falhou is False


@pytest.mark.parametrize("recibo,frase", [
    (rl.Recibo(), "Nenhum lançador estava aberto — não havia o que repor."),
    (rl.Recibo(estavam_abertos=("Steam",), repostos=("Steam",)), "Fechei e reabri: Steam."),
])
def test_sem_jogo_a_frase_nao_muda(recibo: rl.Recibo, frase: str) -> None:
    assert rl.frase_do_recibo(recibo) == frase


def test_a_frase_com_jogo_aberto_so_vale_com_o_deposito_e_a_graca() -> None:
    from hefesto_dualsense4unix.broker import hidraw_broker

    unit = (_RAIZ / "assets" / "hefesto-dualsense4unix.service").read_text(encoding="utf-8")
    linhas = {
        chave.strip(): valor.strip()
        for chave, _, valor in (
            linha.partition("=") for linha in unit.splitlines()
            if linha and not linha.startswith("#") and "=" in linha
        )
    }
    assert int(linhas.get("FileDescriptorStoreMax", "0")) >= 12
    assert linhas.get("FileDescriptorStorePreserve") == "restart"
    assert hidraw_broker.GRACA_DO_PAD_USB_S >= 15.0
