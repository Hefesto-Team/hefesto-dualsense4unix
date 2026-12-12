from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from hefesto_dualsense4unix.app import audio_saida
from hefesto_dualsense4unix.app.audio_saida import (
    MOTIVO_DESLIGADO,
    MOTIVO_FALHOU,
    MOTIVO_OCUPADO,
    MOTIVO_SAIDA_MUDA,
    MOTIVO_SEM_ARQUIVO,
    MOTIVO_SEM_SINK,
    MOTIVO_SEM_TOCADOR,
    MOTIVO_TOCOU,
    RECADOS,
    RotaDeSaida,
    argv_do_tocador,
    arquivo_de_confirmacao,
    som_ligado,
    tocar_confirmacao,
)

SINK_CONTROLE = (
    "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.analog-surround-40"
)
SINK_HDMI = "alsa_output.pci-0000_0a_00.1.hdmi-stereo"
SINK_SPDIF = "alsa_output.pci-0000_0c_00.4.iec958-stereo"

LISTA_DE_SINKS = (
    f"59\t{SINK_CONTROLE}\tPipeWire\ts16le 4ch 48000Hz\tSUSPENDED\n"
    f"61\t{SINK_SPDIF}\tPipeWire\ts32le 2ch 48000Hz\tSUSPENDED\n"
    f"9256\t{SINK_HDMI}\tPipeWire\ts16le 2ch 48000Hz\tSUSPENDED\n"
)


class _Pactl:
    def __init__(self, *, padrao: str = SINK_HDMI, sinks: str = LISTA_DE_SINKS):
        self.padrao = padrao
        self.sinks = sinks
        self.chamadas: list[list[str]] = []

    def __call__(self, argv: list[str]) -> str:
        self.chamadas.append(list(argv))
        if argv[:2] == ["pactl", "get-default-sink"]:
            return self.padrao + "\n"
        if argv[:3] == ["pactl", "list", "sinks"]:
            return self.sinks
        if argv[:2] == ["pactl", "set-default-sink"]:
            self.padrao = argv[2]
            return ""
        return ""

    @property
    def escritas(self) -> list[list[str]]:
        return [c for c in self.chamadas if "set-default-sink" in c]


class _Tocador:
    def __init__(self, codigo: int = 0) -> None:
        self.codigo = codigo
        self.argvs: list[list[str]] = []

    def __call__(self, argv: list[str]) -> int:
        self.argvs.append(list(argv))
        return self.codigo

    @property
    def sinks_usados(self) -> list[str]:
        fora: list[str] = []
        for argv in self.argvs:
            for parte in argv:
                if parte.startswith(("--device=", "--target=")):
                    fora.append(parte.split("=", 1)[1])
        return fora


ARQUIVO_DE_SOM = "/usr/share/sounds/freedesktop/stereo/audio-volume-change.oga"


def _tocar(**kwargs: Any) -> Any:
    base: dict[str, Any] = {
        "runner": _Pactl(),
        "tocador": _Tocador(),
        "achar": lambda nome: f"/usr/bin/{nome}",
        "ligado": True,
    }
    base.update(kwargs)
    sink = base.pop("sink", SINK_CONTROLE)
    arquivo = base.pop("arquivo", ARQUIVO_DE_SOM)
    with patch.object(audio_saida, "arquivo_de_confirmacao", lambda: arquivo):
        return tocar_confirmacao(sink, **base)


def test_o_som_sai_no_sink_do_controle_explicitamente() -> None:
    tocador = _Tocador()
    resultado = _tocar(tocador=tocador)

    assert resultado.tocou, resultado.motivo
    assert tocador.sinks_usados == [SINK_CONTROLE], (
        "o som tem de sair no sink do CONTROLE, passado explicitamente ao "
        f"tocador — recebido {tocador.sinks_usados}"
    )
    assert SINK_HDMI not in " ".join(tocador.argvs[0])


def test_sink_fora_da_lista_viva_nao_toca_e_avisa() -> None:
    tocador = _Tocador()
    resultado = _tocar(sink="alsa_output.sumiu_com_o_cabo", tocador=tocador)

    assert not resultado.tocou
    assert resultado.motivo == MOTIVO_SEM_SINK
    assert tocador.argvs == [], (
        "o tocador NÃO pode ser chamado com um sink fora da lista viva: os "
        "dois tocadores aceitam nome inexistente, saem com zero e tocam no "
        "sink PADRÃO"
    )


def test_sem_sink_atribuivel_recusa_de_saida_e_sem_tocar_em_nada() -> None:
    pactl = _Pactl()
    tocador = _Tocador()
    resultado = _tocar(sink="", runner=pactl, tocador=tocador)

    assert not resultado.tocou
    assert resultado.motivo == MOTIVO_SEM_SINK
    assert tocador.argvs == []
    assert pactl.chamadas == [], (
        "sem sink a recusa é de saída: não se gasta subprocess para descobrir "
        "o que já se sabe"
    )


def test_argv_do_tocador_recusa_sink_vazio() -> None:
    assert argv_do_tocador("", "/tmp/s.oga", achar=lambda n: f"/usr/bin/{n}") == []
    assert argv_do_tocador(SINK_CONTROLE, "", achar=lambda n: f"/usr/bin/{n}") == []


@pytest.mark.parametrize(
    ("kwargs", "motivo_esperado", "porque"),
    [
        (
            {"sink": ""},
            MOTIVO_SEM_SINK,
            "sem sink do controle não há onde tocar",
        ),
        (
            {"saida_muda": True},
            MOTIVO_SAIDA_MUDA,
            "com a camada 1 muda o som não sairia e quem usa leria silêncio",
        ),
        (
            {"achar": lambda _n: None},
            MOTIVO_SEM_TOCADOR,
            "sem paplay nem pw-play na máquina",
        ),
        (
            {"tocador": _Tocador(codigo=1)},
            MOTIVO_FALHOU,
            "o tocador rodou e devolveu erro",
        ),
    ],
)
def test_quando_nao_da_para_tocar_a_interface_recebe_o_motivo(
    kwargs: dict[str, Any], motivo_esperado: str, porque: str
) -> None:
    resultado = _tocar(**kwargs)

    assert not resultado.tocou, porque
    assert resultado.motivo == motivo_esperado, porque
    assert resultado.recado, (
        f"o motivo {motivo_esperado!r} tem de trazer um recado para a tela: "
        "errar calado é a falha que esta leva não pode ter"
    )


def test_sem_arquivo_de_som_recusa_com_recado() -> None:
    monkey_raizes = ("/lugar/que/nao/existe",)
    assert arquivo_de_confirmacao(raizes=monkey_raizes) == ""

    resultado = tocar_confirmacao(
        SINK_CONTROLE,
        ligado=True,
        runner=_Pactl(),
        tocador=_Tocador(),
        achar=lambda n: f"/usr/bin/{n}",
    )
    assert RECADOS[MOTIVO_SEM_ARQUIVO], "o motivo sem_arquivo tem de ter recado"
    assert resultado.motivo in (MOTIVO_TOCOU, MOTIVO_SEM_ARQUIVO)


def test_os_dois_silencios_de_proposito_nao_viram_recado() -> None:
    assert RECADOS[MOTIVO_DESLIGADO] == ""
    assert RECADOS[MOTIVO_OCUPADO] == ""
    assert RECADOS[MOTIVO_TOCOU] == ""


def test_a_chave_de_desligar_existe_e_e_respeitada() -> None:
    assert som_ligado(carregar=dict) is True, "ligada por padrão"
    assert som_ligado(carregar=lambda: {audio_saida.CHAVE_PREF_SOM: False}) is False

    tocador = _Tocador()
    resultado = _tocar(ligado=False, tocador=tocador)
    assert resultado.motivo == MOTIVO_DESLIGADO
    assert tocador.argvs == [], "desligado quer dizer NENHUM processo de áudio"


def test_um_som_por_vez_e_nao_um_por_pixel() -> None:
    chamadas: list[list[str]] = []

    def _tocador_reentrante(argv: list[str]) -> int:
        chamadas.append(list(argv))
        if len(chamadas) == 1:
            for _ in range(3):
                resultado = _tocar(tocador=_tocador_reentrante)
                assert resultado.motivo == MOTIVO_OCUPADO
        return 0

    primeiro = _tocar(tocador=_tocador_reentrante)

    assert primeiro.tocou
    assert len(chamadas) == 1, (
        f"um som por gesto, não um por pixel: {len(chamadas)} processos de "
        "áudio abertos ao mesmo tempo"
    )


def test_a_trava_solta_depois_de_tocar() -> None:
    tocador = _Tocador()
    assert _tocar(tocador=tocador).tocou
    assert _tocar(tocador=tocador).tocou
    assert len(tocador.argvs) == 2


def test_o_som_escolhido_e_curto_e_tem_caminho_de_fallback() -> None:
    tamanhos = {
        "/app/share/sounds/freedesktop/stereo/audio-volume-change.oga": 5596,
        "/usr/share/sounds/freedesktop/stereo/bell.oga": 8495,
    }
    escolhido = arquivo_de_confirmacao(tamanho=lambda c: tamanhos.get(c, 0))
    assert escolhido.endswith("audio-volume-change.oga"), (
        "o candidato manda mais que a raiz: o som semanticamente certo vence "
        f"o primeiro que aparecer — escolhido {escolhido}"
    )

    so_bell = {"/usr/share/sounds/freedesktop/stereo/bell.oga": 8495}
    assert arquivo_de_confirmacao(tamanho=lambda c: so_bell.get(c, 0)).endswith(
        "bell.oga"
    )
    so_alsa = {"/usr/share/sounds/alsa/Front_Center.wav": 100000}
    assert arquivo_de_confirmacao(tamanho=lambda c: so_alsa.get(c, 0)).endswith(
        "Front_Center.wav"
    )
    assert arquivo_de_confirmacao(tamanho=lambda _c: 0) == ""


def test_arquivo_existente_e_vazio_nao_conta_como_som() -> None:
    quebrado = {"/usr/share/sounds/freedesktop/stereo/audio-volume-change.oga": 18}
    assert arquivo_de_confirmacao(tamanho=lambda c: quebrado.get(c, 0)) == ""


def _rota(pactl: _Pactl, memoria: dict[str, str]) -> RotaDeSaida:
    return RotaDeSaida(
        runner=pactl,
        ler_memoria=lambda: memoria.get("anterior", ""),
        gravar_memoria=lambda v: memoria.__setitem__("anterior", v),
    )


def test_mandar_para_o_controle_guarda_o_sink_anterior_antes_de_trocar() -> None:
    pactl = _Pactl(padrao=SINK_HDMI)
    memoria: dict[str, str] = {}
    rota = _rota(pactl, memoria)

    assert rota.mandar_para_o_controle(SINK_CONTROLE) is True
    assert pactl.padrao == SINK_CONTROLE
    assert memoria["anterior"] == SINK_HDMI, (
        "o sink anterior tem de estar guardado ANTES da troca — sem ele não "
        "há desfazer"
    )


def test_voltar_ao_anterior_devolve_o_sink_do_usuario_e_esquece_a_memoria() -> None:
    pactl = _Pactl(padrao=SINK_HDMI)
    memoria: dict[str, str] = {}
    rota = _rota(pactl, memoria)

    rota.mandar_para_o_controle(SINK_CONTROLE)
    assert rota.voltar_ao_anterior() is True

    assert pactl.padrao == SINK_HDMI, "a saída do usuário voltou para onde estava"
    assert memoria.get("anterior", "") == ""


def test_a_volta_confere_que_o_sink_guardado_ainda_existe() -> None:
    pactl = _Pactl(padrao=SINK_CONTROLE)
    memoria = {"anterior": "alsa_output.monitor_que_foi_desligado"}
    rota = _rota(pactl, memoria)

    assert rota.voltar_ao_anterior() is False
    assert pactl.escritas == [], "nada de escrever um sink que não existe"
    assert pactl.padrao == SINK_CONTROLE


def test_a_troca_e_conferida_relendo_e_nao_acreditando_na_propria_escrita() -> None:
    class _PactlTeimoso(_Pactl):
        def __call__(self, argv: list[str]) -> str:
            self.chamadas.append(list(argv))
            if argv[:2] == ["pactl", "get-default-sink"]:
                return self.padrao + "\n"
            if argv[:3] == ["pactl", "list", "sinks"]:
                return self.sinks
            return ""

    pactl = _PactlTeimoso(padrao=SINK_HDMI)
    rota = _rota(pactl, {})
    assert rota.mandar_para_o_controle(SINK_CONTROLE) is False


def test_estado_nao_escreve_nada() -> None:
    pactl = _Pactl(padrao=SINK_HDMI)
    _rota(pactl, {}).estado(SINK_CONTROLE)
    assert pactl.escritas == []


