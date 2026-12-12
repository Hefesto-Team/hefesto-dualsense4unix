from __future__ import annotations

from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import audio_control as ac
from hefesto_dualsense4unix.profiles.schema import ProfileMicConfig


_SOURCES_COM_CABO = (
    "42\talsa_input.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.analog-stereo\tPipeWire\ts16le 1ch 48000Hz\tSUSPENDED\n"
    "43\talsa_input.pci-0000_0c_00.4.analog-stereo\tPipeWire\ts32le 2ch\tRUNNING\n"
)
_SOURCES_COM_PONTE_BT = (
    "43\talsa_input.pci-0000_0c_00.4.analog-stereo\tPipeWire\ts32le 2ch\tRUNNING\n"
    "108048\thefesto_dualsense_bt_aabbcc\tPipeWire\ts16le 1ch 48000Hz\tRUNNING\n"
)
_SOURCES_COM_CABO_REAL = (
    "19596\talsa_input.pci-0000_0c_00.4.analog-stereo\tPipeWire\ts32le 2ch\tRUNNING\n"
    "121464\talsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.analog-surround-40.monitor\tPipeWire\ts16le 4ch\tSUSPENDED\n"
    "121465\talsa_input.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.iec958-stereo\tPipeWire\ts16le 2ch\tSUSPENDED\n"
)
_SOURCES_SEM_CONTROLE = (
    "19595\talsa_output.pci-0000_0c_00.4.iec958-stereo.monitor\tPipeWire\ts32le\tSUSPENDED\n"
    "19596\talsa_input.pci-0000_0c_00.4.analog-stereo\tPipeWire\ts32le 2ch\tRUNNING\n"
)


class _Rodado:
    def __init__(self, saidas: dict[str, str]) -> None:
        self.saidas = saidas
        self.chamadas: list[list[str]] = []

    def __call__(self, argv: list[str], **kwargs: Any) -> Any:
        self.chamadas.append(list(argv))
        chave = " ".join(argv[:2])
        texto = self.saidas.get(chave, "")

        class _R:
            stdout = texto
            stderr = ""
            returncode = 0

        return _R()


@pytest.fixture()
def rodado(monkeypatch: pytest.MonkeyPatch) -> _Rodado:
    r = _Rodado({})
    monkeypatch.setattr(ac.subprocess, "run", r)
    return r


class TestAchaAFonteNosDoisTransportes:
    def test_cada_marca_da_lista_e_necessaria(self, rodado: _Rodado) -> None:
        for marca in ac._MARCAS_DA_FONTE_DO_CONTROLE:
            outras = [m for m in ac._MARCAS_DA_FONTE_DO_CONTROLE if m != marca]
            assert not any(o in marca for o in outras), (
                f"a marca {marca!r} é coberta por outra da lista — redundante"
            )

    def test_no_cabo_acha_o_source_alsa_do_controle(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_CABO
        achado = ac.fonte_de_captura_do_controle()
        assert achado is not None
        assert "DualSense_Wireless_Controller" in achado

    def test_o_monitor_do_alto_falante_nao_e_o_microfone(
        self, rodado: _Rodado
    ) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_CABO_REAL
        achado = ac.fonte_de_captura_do_controle()
        assert achado is not None
        assert ".monitor" not in achado, "pegou o eco da saída, não o microfone"
        assert achado.startswith("alsa_input."), achado

    def test_no_radio_acha_o_source_da_ponte(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_PONTE_BT
        assert ac.fonte_de_captura_do_controle() == "hefesto_dualsense_bt_aabbcc"

    def test_sem_controle_devolve_none(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_SEM_CONTROLE
        assert ac.fonte_de_captura_do_controle() is None


class TestDefinirVolume:
    def test_sem_fonte_nao_manda_nada_e_devolve_false(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_SEM_CONTROLE
        assert ac.definir_volume_da_captura(
            60, fonte=ac.fonte_de_captura_do_controle()) is False
        assert not [c for c in rodado.chamadas if "set-source-volume" in c]

    def test_com_fonte_manda_o_por_cento_na_fonte_certa(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_PONTE_BT
        assert ac.definir_volume_da_captura(
            70, fonte=ac.fonte_de_captura_do_controle()) is True
        (cmd,) = [c for c in rodado.chamadas if "set-source-volume" in c]
        assert cmd[2] == "hefesto_dualsense_bt_aabbcc"
        assert cmd[3] == "70%"

    @pytest.mark.parametrize(("pedido", "esperado"), [(-5, "0%"), (150, "100%")])
    def test_o_valor_e_grampeado_em_0_100(
        self, rodado: _Rodado, pedido: int, esperado: str
    ) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_PONTE_BT
        ac.definir_volume_da_captura(
            pedido, fonte=ac.fonte_de_captura_do_controle())
        (cmd,) = [c for c in rodado.chamadas if "set-source-volume" in c]
        assert cmd[3] == esperado

    def test_pactl_ausente_nao_levanta(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def _boom(*_a: object, **_k: object) -> Any:
            raise FileNotFoundError("pactl")

        monkeypatch.setattr(ac.subprocess, "run", _boom)
        assert ac.fonte_de_captura_do_controle() is None
        assert ac.definir_volume_da_captura(50, fonte=None) is False
        assert ac.volume_da_captura(fonte=None) is None


class TestLerOVolume:
    def test_le_o_por_cento_da_saida(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_PONTE_BT
        rodado.saidas["pactl get-source-volume"] = (
            "Volume: mono: 32768 /  50% / -18,06 dB\n"
        )
        assert ac.volume_da_captura(
            fonte=ac.fonte_de_captura_do_controle()) == 50


class TestOPerfilLembra:
    def test_volume_e_mudo_sao_campos_do_perfil(self) -> None:
        mic = ProfileMicConfig(button_toggles_system=True, volume=70, muted=False)
        assert mic.volume == 70
        assert mic.muted is False

    def test_perfil_sem_opiniao_nao_toma_a_posse(self) -> None:
        mic = ProfileMicConfig(button_toggles_system=True)
        assert mic.volume is None and mic.muted is None

    def test_a_escala_do_mic_nao_e_a_do_alto_falante(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ProfileMicConfig(button_toggles_system=True, volume=255)


class TestOMicChegaAoRascunho:
    def test_perfil_sem_secao_mic_continua_sem_ganhar_uma(self) -> None:
        from hefesto_dualsense4unix.app.draft_config import DraftConfig

        assert DraftConfig().to_profile("intocado").mic is None


_ROTAS_DE_ATIVACAO: tuple[str, ...] = (
    "src/hefesto_dualsense4unix/daemon/lifecycle.py",
    "src/hefesto_dualsense4unix/daemon/connection.py",
    "src/hefesto_dualsense4unix/daemon/subsystems/ipc.py",
    "src/hefesto_dualsense4unix/daemon/subsystems/hotkey.py",
    "src/hefesto_dualsense4unix/daemon/subsystems/autoswitch.py",
)

_SEM_MIC_HOJE: dict[str, tuple[int, str]] = {
}


class TestOApplierDoMicEstaFiado:
    def _fonte(self, caminho: str) -> str:
        from pathlib import Path

        raiz = Path(__file__).resolve().parents[2]
        return (raiz / caminho).read_text(encoding="utf-8")

    def test_toda_rota_com_speaker_applier_tambem_tem_o_do_mic(self) -> None:
        faltando: list[str] = []
        for caminho in _ROTAS_DE_ATIVACAO:
            fonte = self._fonte(caminho)
            n_speaker = fonte.count("speaker_applier=")
            n_mic = fonte.count("mic_applier=")
            folga = _SEM_MIC_HOJE.get(caminho, (0, ""))[0]
            if n_mic < n_speaker - folga:
                faltando.append(f"{caminho} ({n_mic} de {n_speaker - folga})")
        assert not faltando, (
            "rotas de ativação que injetam o applier do alto-falante e NÃO o "
            f"do microfone: {faltando}. O perfil guarda o microfone e ninguém "
            "o aplica por esse caminho — a classe de defeito 'a casa sabe e o "
            "produto não faz'."
        )

    def test_a_lacuna_conhecida_nao_envelhece_calada(self) -> None:
        for caminho, (folga, razao) in _SEM_MIC_HOJE.items():
            assert len(razao) > 120, f"a razão de {caminho} é curta demais"
            fonte = self._fonte(caminho)
            n_speaker = fonte.count("speaker_applier=")
            n_mic = fonte.count("mic_applier=")
            assert n_speaker - n_mic == folga, (
                f"{caminho} declara {folga} injeção(ões) sem o `mic_applier` e "
                f"tem {n_speaker - n_mic}. Se a lacuna foi fechada, apague a "
                "entrada de _SEM_MIC_HOJE; se cresceu, alguém injetou o "
                "alto-falante numa rota nova e esqueceu o microfone."
            )
