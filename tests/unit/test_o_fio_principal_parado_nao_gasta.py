from __future__ import annotations

import ast
import inspect
import os
import textwrap
from concurrent.futures import Future
import threading
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import acoes_do_gesto as ag
from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import sysfs_leds
from hefesto_dualsense4unix.core.led_control import player_slot_color
from hefesto_dualsense4unix.daemon import ipc_handlers
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.integrations.hotkey_daemon import HotkeyManager
from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense
from hefesto_dualsense4unix.utils import maquina as mq

MACS = [f"AA:BB:CC:00:00:0{n}" for n in (1, 2, 3, 4)]


def _provider(ranks: dict[str, int]) -> Any:
    def provider(uniq: str) -> Any:
        slot = ranks.get(uniq)
        return None if slot is None else bp._DesiredOutput(led=player_slot_color(slot))

    provider.numero_do_slot = ranks.get  # type: ignore[attr-defined]
    provider.uniqs_da_mesa = lambda: list(ranks)  # type: ignore[attr-defined]
    return provider


def _mesa_de_quatro(monkeypatch: pytest.MonkeyPatch) -> tuple[bp.PyDualSenseController, list[int]]:
    ctl = bp.PyDualSenseController()
    ctl._handles = dict.fromkeys(MACS)
    ctl.set_auto_output_provider(_provider({f"aabbcc00000{n}": n for n in (1, 2, 3, 4)}))
    ctl.set_game_authority_provider(lambda: "daemon")
    feitas: list[int] = []
    montar = ctl._mesa_de_cores_locked

    def contada(**kw: Any) -> Any:
        feitas.append(1)
        return montar(**kw)

    monkeypatch.setattr(ctl, "_mesa_de_cores_locked", contada)
    return ctl, feitas


def test_uma_leitura_da_mesa_monta_a_tabela_de_cores_uma_vez(
        monkeypatch: pytest.MonkeyPatch) -> None:
    ctl, feitas = _mesa_de_quatro(monkeypatch)
    with ctl._io_lock:
        soltas = [ctl._merged_desired_for_key(k).led for k in MACS]
    assert len(feitas) == len(MACS)
    feitas.clear()
    with ctl._io_lock, ctl.uma_mesa_de_cores():
        juntas = [ctl._merged_desired_for_key(k).led for k in MACS]
        juntas += [ctl._merged_desired_for_key(k).led for k in MACS]
    assert juntas == soltas * 2, "a tabela de uma vez deu cor diferente da montada a cada chave"
    assert len(feitas) <= 2, f"a mesa de quatro montou a tabela {len(feitas)} vezes numa leitura"
    feitas.clear()
    ctl.reassert_resolved_outputs()
    assert len(feitas) <= 2, "repintar as quatro luzes voltou a montar a tabela por controle"


def _feito(valor: Any) -> Future[Any]:
    futuro: Future[Any] = Future()
    futuro.set_result(valor)
    return futuro


@pytest.mark.parametrize("leitura", [
    lambda c: c.reassert_resolved_outputs(),
    lambda c: c.reescrever_lightbar_por_hidraw(),
    lambda c: c.reafirmar_barra_e_numero([f"aabbcc00000{n}" for n in (1, 2, 3, 4)]),
    lambda c: c.restaurar_lightbar_do_perfil(),
], ids=["reassert", "gatilho_da_cor", "vigia_do_sequestro", "aviso_de_modo_devolve"])
def test_toda_leitura_das_quatro_luzes_monta_a_tabela_uma_vez(
        monkeypatch: pytest.MonkeyPatch, leitura: Any) -> None:
    ctl, feitas = _mesa_de_quatro(monkeypatch)
    ctl._handles = {k: SimpleNamespace(conType="BT") for k in MACS}
    monkeypatch.setattr(bp, "_barra_e_numero_na_vez", lambda *a, **k: (True, None, None))
    monkeypatch.setattr(ctl, "_repintar_a_luz_de_um", lambda *a, **k: None)
    monkeypatch.setattr(ctl, "_repintar_a_luz_de_um_em_futuro",
                        lambda *a, **k: _feito((True, None, None)))
    monkeypatch.setattr(ctl, "_write_partial_output", lambda *a, **k: True)
    leitura(ctl)
    assert 1 <= len(feitas) <= 2, (
        f"a leitura das quatro luzes montou a tabela de cores {len(feitas)} vezes")


def test_a_tabela_da_vez_morre_no_fim_e_nao_vaza_para_outro_fio(
        monkeypatch: pytest.MonkeyPatch) -> None:
    ctl, feitas = _mesa_de_quatro(monkeypatch)
    vistas: list[Any] = []
    with ctl._io_lock, ctl.uma_mesa_de_cores():
        ctl._merged_desired_for_key(MACS[0])
        outro = threading.Thread(target=lambda: vistas.append(
            ctl._cores_da_mesa_locked(incluir_coop=True)))
        outro.start()
        outro.join()
    assert len(feitas) == 2, "o outro fio leu a tabela guardada da vez alheia"
    assert ctl._mesa_da_vez is None
    ctl.set_auto_output_provider(_provider({f"aabbcc00000{n}": 5 - n for n in (1, 2, 3, 4)}))
    with ctl._io_lock:
        assert ctl._merged_desired_for_key(MACS[0]).led == player_slot_color(4), (
            "a cor trocada depois da leitura não chegou: a tabela velha ficou")


def test_o_pedido_inteiro_da_janela_le_a_mesa_numa_vez_so() -> None:
    ctl = bp.PyDualSenseController()
    dentro: list[Any] = []
    falso = SimpleNamespace(
        controller=ctl,
        _enriquecer_e_medir_o_ar_com_uma_mesa=lambda *a, **k: dentro.append(ctl._mesa_da_vez))
    ipc_handlers.IpcHandlersMixin._enriquecer_e_medir_o_ar(falso, {}, [], None)  # type: ignore[arg-type]
    assert dentro and dentro[0] is not None, "o enriquecimento roda fora da tabela de uma vez"
    assert ctl._mesa_da_vez is None
    sem_mesa = SimpleNamespace(
        controller=object(),
        _enriquecer_e_medir_o_ar_com_uma_mesa=lambda *a, **k: dentro.append("ok"))
    ipc_handlers.IpcHandlersMixin._enriquecer_e_medir_o_ar(sem_mesa, {}, [], None)  # type: ignore[arg-type]
    assert dentro[-1] == "ok", "controle sem a tabela de uma vez deixou de ser enriquecido"


@pytest.fixture
def pad() -> Iterator[tuple[UhidDualSense, list[bytes], list[int]]]:
    p = UhidDualSense(player=2, blueprint=None)
    p._fd = os.open(os.devnull, os.O_WRONLY)
    enviados: list[bytes] = []
    codificados: list[int] = []
    enviar, codificar = p.send_report, p._encode_body

    def gravar(report: bytes) -> bool:
        enviados.append(bytes(report))
        return enviar(report)

    def contar() -> bytearray:
        codificados.append(1)
        return codificar()

    p.send_report = gravar  # type: ignore[method-assign]
    p._encode_body = contar  # type: ignore[method-assign]
    try:
        yield p, enviados, codificados
    finally:
        os.close(p._fd)
        p._fd = None


def test_o_pad_parado_nao_recodifica_e_o_aperto_chega(
        pad: tuple[UhidDualSense, list[bytes], list[int]]) -> None:
    p, enviados, codificados = pad
    p.forward_buttons(frozenset({"cross"}))
    p.forward_buttons(frozenset({"cross"}))
    assert len(enviados) == 1
    codificados.clear()
    for _ in range(60):
        p.forward_buttons(frozenset({"cross"}))
    assert codificados == [], f"o pad parado recodificou o relato {len(codificados)} vezes"
    assert len(enviados) == 1
    apertados = frozenset({"circle", "dpad_up"})
    mudancas = (
        lambda: p.forward_buttons(frozenset()),
        lambda: p.forward_buttons(apertados),
        lambda: p.forward_battery(40, charging=True),
        lambda: p.forward_jack(0x01),
        lambda: p.forward_mic_button(True),
        lambda: p.forward_touchpad_click(True),
    )
    for n, mudar in enumerate(mudancas, start=2):
        p.forward_buttons(p._buttons)
        mudar()
        assert len(enviados) == n, f"a mudança {n - 1} de entrada deixou de virar relato"
    p._last_body = None
    p.forward_buttons(apertados)
    assert len(enviados) == len(mudancas) + 2, "o pad renascido não reenvia o estado"


def test_toda_entrada_do_relato_do_pad_entra_na_comparacao() -> None:
    def lidos(funcao: Any) -> set[str]:
        arvore = ast.parse(textwrap.dedent(inspect.getsource(funcao)))
        return {n.attr for n in ast.walk(arvore)
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                and n.value.id == "self" and not callable(getattr(UhidDualSense, n.attr, None))}

    arvore = ast.parse(textwrap.dedent(inspect.getsource(UhidDualSense._emit_if_changed)))
    chave = next(n.value for n in ast.walk(arvore) if isinstance(n, ast.Assign)
                 and any(isinstance(a, ast.Name) and a.id == "entrada" for a in n.targets))
    comparados = {n.attr for n in ast.walk(chave) if isinstance(n, ast.Attribute)}
    faltam = lidos(UhidDualSense._encode_body) - comparados
    assert not faltam, f"o relato do pad lê {sorted(faltam)} sem que a comparação o veja"


def test_norm_mac_guarda_o_endereco_ja_normalizado() -> None:
    sysfs_leds.norm_mac.cache_clear()
    for _ in range(60):
        assert sysfs_leds.norm_mac("AA:BB:CC:00:00:01") == "aabbcc000001"
    info = sysfs_leds.norm_mac.cache_info()
    assert info.misses == 1 and info.hits == 59, "o endereço igual foi normalizado de novo"
    assert sysfs_leds.norm_mac(None) is None and sysfs_leds.norm_mac("") is None


def _daemon(gestos: dict[str, Any] | None = None) -> Any:
    return SimpleNamespace(_maquina=mq.MaquinaConfig.model_validate({"gestos": gestos or {}}))


def test_a_tabela_dos_gestos_so_se_refaz_quando_a_maquina_ou_o_foco_mudam(
        monkeypatch: pytest.MonkeyPatch) -> None:
    feitas: list[int] = []
    ativos = ag.combos_ativos
    monkeypatch.setattr(ag, "combos_ativos", lambda m: feitas.append(1) or ativos(m))
    d = _daemon()
    primeira = hotkey._os_combos_da_maquina(d)
    for _ in range(60):
        assert hotkey._os_combos_da_maquina(d) == primeira
    assert len(feitas) == 1, f"a tabela dos gestos foi refeita {len(feitas)} vezes sem mudar nada"
    hotkey._os_combos_da_maquina(d).clear()
    assert hotkey._os_combos_da_maquina(d) == primeira, "quem chama estragou a tabela guardada"
    d._maquina = mq.MaquinaConfig.model_validate(
        {"gestos": {"ps_cima": {"faz": "nada", "removido": True}}})
    assert "ps_cima" not in hotkey._os_combos_da_maquina(d), "a máquina nova não chegou ao gesto"
    foco = {"vivo": False}
    monkeypatch.setattr(hotkey_nav(), "da_navegacao",
                        lambda _d: SimpleNamespace(foco_vivo=lambda: foco["vivo"]))
    sem_foco = hotkey._os_combos_da_maquina(d)
    foco["vivo"] = True
    com_foco = hotkey._os_combos_da_maquina(d)
    assert set(com_foco) - set(sem_foco) == {"ps_triangle"}, (
        "a janela na frente não devolveu a trava da navegação ao gesto")


def hotkey_nav() -> Any:
    from hefesto_dualsense4unix.daemon.subsystems import navegacao_interna
    return navegacao_interna


def test_o_gerente_dos_atalhos_nao_refaz_os_combos_a_cada_relato() -> None:
    da_maquina = {"tabela": {"ps_cima": ("ps", "dpad_up")}}
    lidos: list[int] = []

    def combos() -> dict[str, tuple[str, ...]]:
        lidos.append(1)
        return da_maquina["tabela"]

    mgr = HotkeyManager(combos_da_maquina=combos)
    primeiro = mgr._combos_configurados()
    assert set(primeiro) == {"next"}
    assert mgr._combos_configurados() is not mgr._combos_configurados()
    feitos = mgr._combos_feitos
    for _ in range(60):
        assert mgr._combos_configurados() == primeiro
    assert mgr._combos_feitos is feitos, "os combos iguais foram refeitos a cada relato"
    da_maquina["tabela"] = {"ps_baixo": ("ps", "dpad_down")}
    assert set(mgr._combos_configurados()) == {"prev"}, (
        "a tabela nova da máquina não chegou ao gerente")
    da_maquina["tabela"] = {"ps_cima": ("ps", "dpad_up")}
    assert mgr._combos_configurados() == primeiro
    mgr.config.next_profile = ("ps", "cross")
    assert mgr._combos_configurados()["next"] == frozenset({"ps", "cross"}), (
        "o combo trocado na configuração ficou velho")
    assert len(lidos) > 60, "o gerente deixou de perguntar à máquina a cada relato"
