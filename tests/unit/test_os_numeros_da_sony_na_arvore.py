"""Os números da Sony e os ajudantes copiados têm um dono só, medido na árvore (13/10/2026).

Cinco curas, cada uma com a asserção que a segura sobre o código de verdade:

1. o VID/PID mora em `core/numeros_da_sony.py`, e o `launch_env` monta as envs com o par do dono;
2. o leitor de texto do `/sys` é um (`utils/texto_do_sysfs.ler_texto`), e nenhuma cópia volta;
3. a chamada ao daemon dos comandos `controller`, `coop`, `gamepad` e `mouse` é uma;
4. a regra do `custom_mult` e o multiplicador da política fixa são um, no `schema`;
5. os quatro invólucros do `lifecycle` sem chamador não voltam.

Roda no portão `numeros-da-sony-na-arvore`, de entrada `src/**`. A mordida das réguas está em
`test_os_numeros_da_sony_tem_um_dono.py`. Nenhum aparelho, nenhum daemon: função pura ou leitura
do código.
"""
from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core import numeros_da_sony as dono
from hefesto_dualsense4unix.utils.texto_do_sysfs import ler_texto
from tests.unit.test_os_numeros_da_sony_tem_um_dono import (
    COPIAS_DA_CHAMADA,
    _copias_da_chamada,
    _copias_do_leitor,
)

RAIZ = Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "hefesto_dualsense4unix"


def test_o_dono_diz_os_numeros_do_dualsense() -> None:
    assert dono.VENDOR_SONY == 0x054C
    assert dono.PID_DUALSENSE == 0x0CE6
    assert dono.PID_DUALSENSE_EDGE == 0x0DF2
    assert sorted(dono.PIDS_DUALSENSE) == [0x0CE6, 0x0DF2]
    assert dono.PID_DO_PAD_VIRTUAL == 0x0DF2
    assert dono.PAR_DUALSENSE_FISICO == (0x054C, 0x0CE6)


def test_o_dono_concorda_com_as_constantes_que_ainda_nao_migraram() -> None:
    """Enquanto os módulos não importam do dono, o literal deles não pode divergir dele."""
    from hefesto_dualsense4unix.core import evdev_reader
    from hefesto_dualsense4unix.integrations import pad_usb, uhid_gamepad, uinput_gamepad

    assert evdev_reader.DUALSENSE_VENDOR == dono.VENDOR_SONY
    assert set(evdev_reader.DUALSENSE_PIDS) == set(dono.PIDS_DUALSENSE)
    assert uhid_gamepad.DUALSENSE_VENDOR == dono.VENDOR_SONY
    assert uhid_gamepad.DUALSENSE_PRODUCT == dono.PID_DUALSENSE
    assert uhid_gamepad.VPAD_PRODUCT == dono.PID_DO_PAD_VIRTUAL
    assert uinput_gamepad.DUALSENSE_PRODUCT == dono.PID_DUALSENSE
    assert uinput_gamepad.DUALSENSE_EDGE_PRODUCT == dono.PID_DUALSENSE_EDGE
    assert pad_usb.VENDOR_SONY == dono.VENDOR_SONY
    assert uhid_gamepad.VPAD_HID_PHYS == dono.HID_PHYS_DO_PAD
    assert pad_usb.VPAD_HID_PHYS == dono.HID_PHYS_DO_PAD


def test_o_dono_diz_as_formas_em_texto_e_os_pares_dos_outros_fabricantes() -> None:
    assert dono.VID_SONY_TEXTO == "054c"
    assert dono.PAR_DUALSENSE_TEXTO == "054c:0ce6"
    assert dono.PAR_DUALSENSE_EDGE_TEXTO == "054c:0df2"
    assert {"0ce6", "0df2", "05c4", "09cc"} == dono.PIDS_DE_CONTROLE_DA_SONY_TEXTO
    assert dono.PAR_XBOX360 == (0x045E, 0x028E)
    assert dono.PAR_XBOX360_TEXTO == "045e:028e"
    assert dono.PAR_NINTENDO_PRO == (0x057E, 0x2009)
    assert dono.PAR_NINTENDO_PRO_TEXTO == "057e:2009"
    assert dono.PREFIXO_DO_UNIQ_DO_PAD == "02fe"
    assert dono.PREFIXO_DO_MAC_DO_PAD == "02:fe"


def test_quem_copiava_a_identidade_passou_a_importar_o_dono() -> None:
    from hefesto_dualsense4unix.broker import hidraw_broker
    from hefesto_dualsense4unix.core import evdev_reader
    from hefesto_dualsense4unix.daemon import launch_env
    from hefesto_dualsense4unix.integrations import (
        censo_do_barramento,
        kernel_cmdline,
        pad_usb,
        uinput_gamepad,
    )

    assert launch_env.PAR_DA_MASCARA["xbox"] is dono.PAR_XBOX360
    assert launch_env.PAR_DA_MASCARA["nintendo"] is dono.PAR_NINTENDO_PRO
    assert (uinput_gamepad.XBOX360_VENDOR, uinput_gamepad.XBOX360_PRODUCT) == dono.PAR_XBOX360
    nintendo = (uinput_gamepad.NINTENDO_VENDOR, uinput_gamepad.NINTENDO_PROCON_PRODUCT)
    assert nintendo == dono.PAR_NINTENDO_PRO
    prefixo = dono.PREFIXO_DO_UNIQ_DO_PAD
    assert hidraw_broker.VPAD_UNIQ_PREFIX == pad_usb.VPAD_UNIQ_PREFIXO == prefixo
    from hefesto_dualsense4unix.core import faixa_sintetica
    from hefesto_dualsense4unix.integrations import uhid_gamepad
    from hefesto_dualsense4unix.profiles import schema

    assert uhid_gamepad.VPAD_MAC_PREFIXO is dono.PREFIXO_DO_MAC_DO_PAD
    assert schema.chave_do_jogador(3) == uhid_gamepad.player_mac(3).replace(":", "")
    assert f"{prefixo}00" in faixa_sintetica.FAIXAS_SINTETICAS
    assert hidraw_broker.PHYS_VENDOR == dono.VENDOR_SONY
    assert hidraw_broker.PHYS_PRODUCT == dono.PID_DUALSENSE
    assert hidraw_broker.VPAD_PRODUCT == dono.PID_DUALSENSE_EDGE
    assert hidraw_broker.VPAD_PHYS_PREFIX == dono.HID_PHYS_DO_PAD
    from hefesto_dualsense4unix.integrations import audio_ks_dualsense

    assert audio_ks_dualsense.VID_SONY == dono.VENDOR_SONY
    assert set(audio_ks_dualsense.MODELOS) == set(dono.PIDS_DUALSENSE)
    from hefesto_dualsense4unix.integrations import (
        exame_da_mesa,
        quem_o_jogo_le,
        steam_launch_options,
    )

    assert exame_da_mesa.VID_DA_SONY == dono.VID_SONY_TEXTO
    assert {
        dono.VID_SONY_TEXTO,
        dono.VID_NINTENDO_TEXTO,
        dono.VID_MICROSOFT_TEXTO,
    } <= exame_da_mesa.VIDS_DE_CONTROLE
    assert quem_o_jogo_le.PHYS_DO_VPAD == dono.HID_PHYS_DO_PAD
    assert (
        f"0x{dono.VENDOR_SONY:04x}/0x{dono.PID_DUALSENSE:04x}"
    ) == steam_launch_options.IGNORE_PAR_HEFESTO
    assert set(evdev_reader.DUALSENSE_PIDS) == set(dono.PIDS_DUALSENSE)
    assert censo_do_barramento.PIDS_DE_CONTROLE_DA_SONY == dono.PIDS_DE_CONTROLE_DA_SONY_TEXTO
    assert (f"{dono.PAR_DUALSENSE_TEXTO}:gn",) == kernel_cmdline.HEFESTO_QUIRK_IDS
    assert (f"{dono.PAR_DUALSENSE_EDGE_TEXTO}:gn",) == kernel_cmdline.HEFESTO_QUIRK_IDS_VELHOS


def test_os_reports_tem_dois_donos_e_quem_copiava_importa() -> None:
    from hefesto_dualsense4unix.core import (
        backend_pydualsense,
        ds_output_report,
        physical_report_reader,
    )
    from hefesto_dualsense4unix.core.backend_pydualsense import ConnectionType
    from hefesto_dualsense4unix.integrations import (
        alto_falante_bt,
        dualsense_bt_audio,
        uhid_gamepad,
    )

    leitor = physical_report_reader
    saida = ds_output_report
    entrada = (leitor.INPUT_REPORT_USB, leitor.INPUT_REPORT_BT, leitor.INPUT_REPORT_BT_SIZE)
    assert entrada == (0x01, 0x31, 78)
    assert (saida.USB_REPORT_ID, saida.BT_REPORT_ID) == (0x02, 0x31)
    assert (saida.USB_REPORT_LEN, saida.BT_REPORT_LEN) == (64, 78)
    assert (saida.AUDIO_OUTPUT_REPORT_ID, saida.AUDIO_OUTPUT_REPORT_LEN) == (0x32, 142)
    assert dualsense_bt_audio.INPUT_REPORT_BT == leitor.INPUT_REPORT_BT
    assert dualsense_bt_audio.INPUT_REPORT_BT_SIZE == leitor.INPUT_REPORT_BT_SIZE
    assert dualsense_bt_audio.AUDIO_OUTPUT_REPORT_ID == saida.AUDIO_OUTPUT_REPORT_ID
    assert dualsense_bt_audio.AUDIO_OUTPUT_REPORT_LEN == saida.AUDIO_OUTPUT_REPORT_LEN
    assert backend_pydualsense.COMPRIMENTO_DO_REPORT == {
        ConnectionType.USB: saida.USB_REPORT_LEN,
        ConnectionType.BT: saida.BT_REPORT_LEN,
    }
    assert uhid_gamepad._FEATURE_SIZES == (
        (leitor.CALIBRATION_FEATURE_ID, leitor.CALIBRATION_FEATURE_SIZE),
        (leitor.MAC_FEATURE_ID, leitor.MAC_FEATURE_SIZE),
        (leitor.FIRMWARE_FEATURE_ID, leitor.FIRMWARE_FEATURE_SIZE),
    )
    assert uhid_gamepad._STATUS_OFFSET == leitor.BATTERY_STATUS_OFFSET
    assert uhid_gamepad._BUTTONS2_OFFSET == leitor.BUTTONS2_OFFSET
    assert uhid_gamepad._STATUS1_OFFSET == leitor.JACK_STATUS_OFFSET
    assert alto_falante_bt.TAMANHO_DO_DEGRAU[saida.BT_REPORT_ID] == saida.BT_REPORT_LEN
    degraus = alto_falante_bt.TAMANHO_DO_DEGRAU
    assert degraus[saida.AUDIO_OUTPUT_REPORT_ID] == saida.AUDIO_OUTPUT_REPORT_LEN
    assert alto_falante_bt.DEGRAU_DO_KERNEL == saida.BT_REPORT_ID


def test_o_launch_env_monta_as_envs_com_o_par_do_dono(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon import launch_env

    assert launch_env.PAR_DUALSENSE_FISICO is dono.PAR_DUALSENSE_FISICO

    monkeypatch.setattr(dono, "PAR_DUALSENSE_FISICO", (0x1234, 0x5678))
    nome = "launch_env_com_o_dono_trocado"
    spec = importlib.util.spec_from_file_location(nome, launch_env.__file__)
    assert spec is not None and spec.loader is not None
    copia = importlib.util.module_from_spec(spec)
    sys.modules[nome] = copia
    try:
        spec.loader.exec_module(copia)
    finally:
        sys.modules.pop(nome, None)

    assert copia.PAR_DUALSENSE_FISICO == (0x1234, 0x5678)
    assert "0x1234/0x5678" in copia._IGNORE_VALUE
    assert copia._DISABLE_HIDRAW_VALUE == "0x1234/0x5678"
    assert "0x054c" not in copia._IGNORE_VALUE.lower().replace("0x054c/0x0ce6", "")



def test_o_leitor_unico_devolve_o_texto_e_vazio_em_qualquer_erro(tmp_path: Path) -> None:
    arquivo = tmp_path / "uevent"
    arquivo.write_bytes(b"HID_ID=0003\xff\n")

    assert ler_texto(str(arquivo)).startswith("HID_ID=0003")
    assert ler_texto(str(tmp_path / "sumiu")) == ""
    assert ler_texto(str(tmp_path)) == ""


VARIANTES_DO_LEITOR = {
    "integrations/censo_do_gabinete.py::_ler_texto": "abre com errors='ignore'",
    "daemon/battery_journal.py::_ler_texto": "recebe Path e devolve None: «sumiu» não é «vazio»",
    "integrations/pad_usb.py::_ler_atributo": "devolve o texto sem as pontas (`.strip()`)",
    "integrations/no_do_vpad.py::_texto_do_sysfs": "devolve o texto sem as pontas (`.strip()`)",
    "integrations/faixa_do_wifi.py::_ler_arquivo": "devolve o texto sem as pontas (`.strip()`)",
    "integrations/sinal_da_barra.py::_ler": "abre sem errors='replace' e devolve sem as pontas",
}


def test_nenhuma_copia_do_leitor_de_texto_mora_em_src() -> None:
    assert _copias_do_leitor(SRC) == []


def test_as_sete_integracoes_importam_o_leitor_unico() -> None:
    nomes = (
        "apelido_do_dongle", "censo_do_barramento", "cor_do_plastico", "entradas_do_gabinete",
        "mesa_de_radio", "radio_da_mesa", "usb_pai",
    )
    for nome in nomes:
        texto = (SRC / "integrations" / f"{nome}.py").read_text(encoding="utf-8")
        assert "from hefesto_dualsense4unix.utils.texto_do_sysfs import ler_texto" in texto, nome
        assert "def _ler_texto" not in texto, nome


def test_as_variantes_declaradas_existem_e_nao_sao_a_copia() -> None:
    for chave in VARIANTES_DO_LEITOR:
        relativo, nome = chave.split("::")
        arvore = ast.parse((SRC / relativo).read_text(encoding="utf-8"))
        nomes = {n.name for n in ast.walk(arvore) if isinstance(n, ast.FunctionDef)}
        assert nome in nomes, f"a variante {chave} saiu: tire-a da lista"


def test_so_a_copia_declarada_repete_o_corpo_da_chamada_ao_daemon() -> None:
    assert _copias_da_chamada(SRC / "cli") == set(COPIAS_DA_CHAMADA)


@pytest.mark.parametrize("comando", ["cmd_controller", "cmd_coop", "cmd_gamepad", "cmd_mouse"])
def test_os_quatro_comandos_chamam_pelo_dono(comando: str) -> None:
    texto = (SRC / "cli" / f"{comando}.py").read_text(encoding="utf-8")

    assert "from hefesto_dualsense4unix.cli.chamada_ao_daemon import chamar_o_daemon" in texto
    assert "def _call_sync" not in texto


def test_o_dono_da_chamada_responde_o_prazo_a_recusa_e_o_daemon_fora(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io

    import typer
    from rich.console import Console

    from hefesto_dualsense4unix.app import ipc_bridge
    from hefesto_dualsense4unix.cli.chamada_ao_daemon import chamar_o_daemon
    from hefesto_dualsense4unix.cli.chamada_ao_servico import FRASE_DO_SERVICO_PARADO
    from hefesto_dualsense4unix.cli.ipc_client import IpcError

    def com(excecao: BaseException | None, devolve: Any = None) -> None:
        def _falso(*_a: Any, **_k: Any) -> Any:
            if excecao is not None:
                raise excecao
            return devolve

        monkeypatch.setattr(ipc_bridge, "_run_call", _falso)

    saida = io.StringIO()
    console = Console(file=saida, width=200, no_color=True)

    com(None, {"ok": True})
    assert chamar_o_daemon(console, "daemon.state_full") == {"ok": True}

    com(IpcError(-32000, "não quero"))
    with pytest.raises(typer.Exit) as recusa:
        chamar_o_daemon(console, "coop.set", {"enabled": True})
    assert recusa.value.exit_code == 2
    assert "o serviço recusou o pedido" in saida.getvalue()

    com(ConnectionRefusedError("sem socket"))
    with pytest.raises(typer.Exit) as fora:
        chamar_o_daemon(console, "daemon.state_full")
    assert fora.value.exit_code == 3
    assert FRASE_DO_SERVICO_PARADO in saida.getvalue()


def test_as_duas_bordas_do_custom_mult_chamam_a_mesma_regra() -> None:
    from pydantic import ValidationError

    from hefesto_dualsense4unix.profiles import schema

    for classe in (schema.RumbleConfig, schema.ControllerRumbleOverride):
        assert classe(policy="custom", custom_mult=1.5).custom_mult == 1.5
        with pytest.raises(ValidationError, match="fora de"):
            classe(policy="custom", custom_mult=schema.RUMBLE_CUSTOM_MULT_MAX + 0.1)
        with pytest.raises(ValidationError, match="só é válido com policy='custom'"):
            classe(policy="max", custom_mult=1.0)

    for nome in ("RumbleConfig", "ControllerRumbleOverride"):
        arvore = ast.parse((SRC / "profiles" / "schema.py").read_text(encoding="utf-8"))
        classe = next(
            n for n in arvore.body if isinstance(n, ast.ClassDef) and n.name == nome
        )
        validador = next(
            n for n in classe.body
            if isinstance(n, ast.FunctionDef) and n.name == "_validate_custom_mult"
        )
        chamadas = [
            n.func.id for n in ast.walk(validador)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        ]
        assert "_conferir_custom_mult" in chamadas, nome
        assert not any(isinstance(n, ast.Raise) for n in ast.walk(validador)), nome


def test_o_manager_importa_o_multiplicador_do_schema() -> None:
    from hefesto_dualsense4unix.profiles import manager, schema

    assert manager._mult_da_vibracao is schema._mult_da_vibracao
    assert not hasattr(manager, "_mult_da_politica")
    assert schema._mult_da_vibracao("custom", 1.25) == 1.25
    assert schema._mult_da_vibracao("auto", None) is None
    assert schema._mult_da_vibracao(None, 1.0) is None
    assert schema._mult_da_vibracao("max", None) is not None


INVOLUCROS_MORTOS = (
    "_stop_hotkey_manager", "_stop_mouse_emulation", "_start_mic_hotkey", "_stop_plugins",
)


@pytest.mark.parametrize("nome", INVOLUCROS_MORTOS)
def test_o_invólucro_sem_chamador_nao_volta_ao_lifecycle(nome: str) -> None:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon

    assert not hasattr(Daemon, nome)
    achados = subprocess.run(
        ["git", "grep", "-l", "-w", nome, "--", "src", "tests", "scripts"],
        capture_output=True, text=True, check=False, cwd=RAIZ,
    )
    assert achados.stdout.split() in ([], ["tests/unit/test_os_numeros_da_sony_na_arvore.py"])
