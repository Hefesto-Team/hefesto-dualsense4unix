from __future__ import annotations

from typing import ClassVar

from hefesto_dualsense4unix.app.textos_de_aplicacao import (
    GUARDADO,
    NADA_ACONTECEU,
    frase_do_desfecho,
)


class _HostNaMesa:
    _edit_target_uniq = None
    _coop_ligado = False
    _modo_nativo_ligado = False


class _HostAlvoFora:
    _edit_target_uniq = "aa:bb:cc:00:00:01"
    _edit_target_label = "Controle 2 (BT)"
    _target_uniq_by_index: ClassVar[dict[int, str]] = {0: "aa:bb:cc:00:00:02"}
    _coop_ligado = False
    _modo_nativo_ligado = False


CORPO_MESA_VAZIA = {"status": "ok", "aplicado_em": [], "guardado_em": []}


def test_z1_t1_corpo_vazio_diz_que_nada_aconteceu_mesmo_com_host_dizendo_mesa_cheia() -> None:
    msg = frase_do_desfecho("Gatilho esquerdo (L2): Rigid", CORPO_MESA_VAZIA, _HostNaMesa())
    assert NADA_ACONTECEU in msg
    assert "aplicado" not in msg


def test_z1_t1_mordida_sem_o_passo_2_a_mesa_vazia_minta_de_novo() -> None:
    def frase_sem_a_cura(assunto: str, corpo: object, host: object) -> str:
        if getattr(host, "_modo_nativo_ligado", False):
            return f"{assunto} guardado"
        if getattr(host, "_edit_target_uniq", None):
            return f"{assunto} guardado"
        return f"{assunto} aplicado"

    msg = frase_sem_a_cura("Gatilho esquerdo (L2): Rigid", CORPO_MESA_VAZIA, _HostNaMesa())
    assert msg.endswith("aplicado")


def test_z1_t1_recusado_no_corpo_usa_o_motivo_do_daemon() -> None:
    corpo = {"status": "recusado", "motivo": "Fim <= Início"}
    msg = frase_do_desfecho("Gatilho esquerdo (L2): Rigid", corpo, _HostNaMesa())
    assert "Fim <= Início" in msg


def test_z1_t1_status_ok_com_motivo_nao_e_recusa() -> None:
    corpo = {"status": "ok", "motivo": "o jogo pode seguir vibrando pelo hidraw"}
    msg = frase_do_desfecho("Vibração", corpo, _HostNaMesa())
    assert "o jogo pode seguir vibrando pelo hidraw" in msg
    assert "recusado" not in msg


def test_z1_t1_aplicado_em_um_so_destino_fica_byte_a_byte_igual_ao_de_hoje() -> None:
    corpo = {"status": "ok", "aplicado_em": ["aa:bb:cc:00:00:01"], "guardado_em": []}
    msg = frase_do_desfecho("Gatilho esquerdo (L2): Rigid", corpo, _HostNaMesa())
    assert msg == "Gatilho esquerdo (L2): Rigid aplicado"


def test_z1_t1_aplicado_em_varios_destinos_nomeia_quantos() -> None:
    corpo = {
        "status": "ok",
        "aplicado_em": ["aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"],
        "guardado_em": [],
    }
    msg = frase_do_desfecho("Cor (50%)", corpo, _HostNaMesa())
    assert "2 controles" in msg


def test_z1_t1_guardado_em_usa_as_razoes_do_host_como_porque() -> None:
    corpo = {"status": "ok", "aplicado_em": [], "guardado_em": ["aa:bb:cc:00:00:01"]}
    msg = frase_do_desfecho("Gatilho esquerdo (L2): Rigid", corpo, _HostAlvoFora())
    assert GUARDADO in msg
    assert "Controle 2" in msg


def test_z1_t1_coop_so_entra_quando_coop_aplica_e_verdade() -> None:
    class _HostCoopLigado:
        _edit_target_uniq = None
        _coop_ligado = True
        _modo_nativo_ligado = True

    corpo = {"status": "ok", "aplicado_em": [], "guardado_em": ["aa:bb:cc:00:00:01"]}
    msg = frase_do_desfecho("Gatilho esquerdo (L2): Rigid", corpo, _HostCoopLigado())
    assert "co-op" not in msg
    assert "Modo Nativo" in msg or "nativo" in msg.lower()


def test_z1_t1_coop_entra_quando_coop_aplica_e_o_chamador_pede() -> None:
    class _HostCoopLigado:
        _edit_target_uniq = None
        _coop_ligado = True
        _modo_nativo_ligado = False

    corpo = {"status": "ok", "aplicado_em": [], "guardado_em": ["aa:bb:cc:00:00:01"]}
    msg = frase_do_desfecho(
        "5 LEDs de jogador", corpo, _HostCoopLigado(), coop_aplica=True
    )
    assert "co-op" in msg


def test_z1_t1_corpo_ausente_cai_na_heuristica_de_hoje() -> None:
    msg = frase_do_desfecho("Gatilho esquerdo (L2): Rigid", None, _HostAlvoFora())
    assert GUARDADO in msg
    assert "Controle 2" in msg

    msg2 = frase_do_desfecho("Gatilho esquerdo (L2): Rigid", None, _HostNaMesa())
    assert msg2 == "Gatilho esquerdo (L2): Rigid aplicado"
