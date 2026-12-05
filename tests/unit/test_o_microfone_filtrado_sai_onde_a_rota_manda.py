"""A voz filtrada é a fonte de cada controle, e o 🎙 toca onde a rota do cartão manda."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import (
    canal_do_microfone,
    fontes_de_captura,
    laco_de_audio,
    microfone_filtrado,
    monitor_do_microfone,
)
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
    PRIORIDADE_SESSAO_DA_PONTE,
    marca_do_aparelho,
)
from tests.unit import pactl_json_de_mentira as pj

MESA = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "02:fe:00:00:00:03", "02:fe:00:00:00:04")


def _cru(uniq: str) -> str:
    return f"hefesto_mic_{marca_do_aparelho(uniq)}"


def _voz(uniq: str) -> str:
    return f"hefesto_mic_voz_{marca_do_aparelho(uniq)}"


class _Processo:
    """Um processo de mentira que responde como o `Popen` de verdade."""

    def __init__(self, argv: list[str]) -> None:
        self.argv = argv
        self.codigo: int | None = None

    def poll(self) -> int | None:
        return self.codigo

    def terminate(self) -> None:
        self.codigo = 0

    def kill(self) -> None:
        self.codigo = -9

    def wait(self, timeout: float | None = None) -> int:
        if self.codigo is None:
            self.codigo = 0
        return self.codigo


class _Source:
    def __init__(self, nome: str, descricao: str) -> None:
        self.nome = nome
        self.descricao = descricao
        self.parado = False

    def iniciar(self) -> bool:
        return True

    def parar(self) -> None:
        self.parado = True


@pytest.fixture
def filtros(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Os filtros nascem num lançador de mentira; a tabela começa e termina vazia."""
    lancados: list[_Processo] = []

    def lancar(argv: list[str]) -> _Processo:
        proc = _Processo(list(argv))
        lancados.append(proc)
        return proc

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(microfone_filtrado, "_lancar_processo", lancar)
    monkeypatch.setattr(microfone_filtrado.shutil, "which", lambda _n: "/usr/bin/pipewire")
    monkeypatch.setattr(canal_do_microfone, "_passar_a_escolha_do_usuario", lambda *_a: None)
    monkeypatch.setattr(canal_do_microfone, "_a_palavra_do_usuario", lambda _u: None)
    microfone_filtrado.fechar_todos()
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    yield lancados
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    microfone_filtrado.fechar_todos()


def _abrir(uniq: str, descricao: str = "Microfone do Controle 1") -> Any:
    return canal_do_microfone.abrir(
        uniq, descricao, fabrica=_Source, rodar=lambda _argv: True)


def _conf(proc: _Processo) -> str:
    return Path(proc.argv[-1]).read_text(encoding="utf-8")


class TestAVozFiltradaEAFonteDoControle:
    """MORDIDA: tire a regra da voz de `escolher_fonte` e o cru volta a ser o eleito."""

    def test_a_voz_vence_o_cru_do_mesmo_controle(self) -> None:
        """D-1611-O-MICROFONE-SAI-FILTRADO-E-PELA-ROTA: o jogo grava a voz, não o cru."""
        uniq = MESA[0]
        fontes = [_cru(uniq), _voz(uniq)]
        assert fontes_de_captura.escolher_fonte(fontes, uniq, list(MESA)) == _voz(uniq)
        assert fontes_de_captura.escolher_fonte(fontes[::-1], uniq, list(MESA)) == _voz(uniq)

    def test_sem_a_voz_o_cru_responde(self) -> None:
        uniq = MESA[1]
        assert fontes_de_captura.escolher_fonte([_cru(uniq)], uniq, list(MESA)) == _cru(uniq)

    @pytest.mark.parametrize("quem", range(4))
    def test_quatro_controles_cada_um_com_a_sua_voz(self, quem: int) -> None:
        fontes = [n for u in MESA for n in (_cru(u), _voz(u))]
        uniq = MESA[quem]
        assert fontes_de_captura.escolher_fonte(fontes, uniq, list(MESA)) == _voz(uniq)

    def test_a_voz_de_outro_controle_nunca_e_desta(self) -> None:
        assert fontes_de_captura.escolher_fonte([_voz(MESA[1])], MESA[0], [MESA[0]]) is None

    def test_a_lista_de_fontes_ve_a_voz_e_a_nativa_nao_a_confunde(self) -> None:
        curta = f"1\t{_cru(MESA[0])}\tx\ts16le\tRUNNING\n2\t{_voz(MESA[0])}\tx\tf32le\tIDLE\n"
        assert fontes_de_captura.fontes_dualsense(curta) == [_cru(MESA[0]), _voz(MESA[0])]
        assert fontes_de_captura.fontes_nativas(curta) == []
        assert fontes_de_captura.identidade_no_nome(_voz(MESA[0])) == marca_do_aparelho(MESA[0])

    def test_o_nivel_le_o_cru(self) -> None:
        from hefesto_dualsense4unix.interface.pacotes import a02_controles

        entrada = {"audio": {"canal_fonte": _voz(MESA[2])}}
        assert a02_controles.no_do_nivel(entrada) == _cru(MESA[2])
        assert fontes_de_captura.fonte_crua_da_voz("alsa_input.x") == "alsa_input.x"


class TestOFiltroDoPipeWire:
    def test_o_conf_e_o_echo_cancel_com_supressao_de_ruido(self) -> None:
        cru = _cru(MESA[0])
        conf = microfone_filtrado.conf_do_filtro(cru, "Microfone do Controle 1")
        assert "libpipewire-module-echo-cancel" in conf
        assert "library.name = aec/libspa-aec-webrtc" in conf
        assert "webrtc.noise_suppression = true" in conf
        assert "monitor.mode = true" in conf
        assert f'target.object = "{cru}"' in conf
        assert "node.dont-fallback = true" in conf
        assert "node.dont-reconnect" not in conf, (
            "a entrada com dont-reconnect não se religa ao cru que nasce depois da entrada nem "
            "depois de o WirePlumber reiniciar: a voz limpa sai em silêncio digital")
        assert f'node.name = "{_voz(MESA[0])}"' in conf
        assert "media.class = Audio/Source" in conf
        assert f"priority.session = {PRIORIDADE_SESSAO_DA_PONTE + 1}" in conf
        assert conf.count('hefesto.papel = "voz-filtrada"') == 2

    def test_sem_marca_nao_ha_filtro(self) -> None:
        assert microfone_filtrado.conf_do_filtro("alsa_input.x", "x") == ""
        assert microfone_filtrado.abrir(MESA[0], "alsa_input.x", "x") == ""


class TestOFiltroNasceEMorreComOCanal:
    """MORDIDA: tire o `_filtrar` de `canal_do_microfone.abrir` e o filtro não nasce."""

    def test_o_canal_sobe_a_voz_filtrada(self, filtros: list[_Processo]) -> None:
        uniq = MESA[0]
        assert _abrir(uniq) is not None
        assert len(filtros) == 1
        assert filtros[0].argv[:2] == ["pipewire", "-c"]
        assert f'target.object = "{_cru(uniq)}"' in _conf(filtros[0])
        assert microfone_filtrado.voz_de(uniq) == _voz(uniq)

    def test_fechar_o_canal_mata_o_filtro_e_apaga_o_conf(self, filtros: list[_Processo]) -> None:
        uniq = MESA[1]
        _abrir(uniq)
        conf = Path(filtros[0].argv[-1])
        assert canal_do_microfone.fechar(uniq)
        assert filtros[0].codigo is not None
        assert not conf.exists()
        assert microfone_filtrado.voz_de(uniq) == ""

    def test_quatro_controles_quatro_filtros(self, filtros: list[_Processo]) -> None:
        for uniq in MESA:
            _abrir(uniq)
        assert microfone_filtrado.de_pe() == {u: _voz(u) for u in MESA}
        canal_do_microfone.fechar(MESA[2])
        assert set(microfone_filtrado.de_pe()) == {MESA[0], MESA[1], MESA[3]}
        _abrir(MESA[2])
        assert microfone_filtrado.voz_de(MESA[2]) == _voz(MESA[2])

    def test_renomear_renasce_a_voz_com_o_rotulo_novo(self, filtros: list[_Processo]) -> None:
        uniq = MESA[3]
        _abrir(uniq, "Microfone do Controle 4")
        canal_do_microfone.renomear(uniq, "Microfone do Controle 2", fabrica=_Source,
                                    rodar=lambda _argv: True)
        assert filtros[0].codigo is not None
        assert "Microfone do Controle 2 (voz limpa)" in _conf(filtros[-1])

    def test_filtro_que_morre_devolve_o_cru(self, filtros: list[_Processo]) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        filtros[0].codigo = 1
        assert microfone_filtrado.voz_de(uniq) == ""


class TestAEleicaoEsperaAVoz:
    """MORDIDA: tire o `_a_voz_falta` de `_canal_no_ar` e a eleição fica com o cru."""

    def test_o_cru_chega_antes_e_a_eleicao_espera_a_voz(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        uniq = MESA[0]
        voltas = [[_cru(uniq)], [_cru(uniq)], [_cru(uniq), _voz(uniq)]]

        def agora() -> list[str]:
            return voltas.pop(0) if len(voltas) > 1 else voltas[0]

        monkeypatch.setattr(el, "fontes_de_captura_agora", agora)
        monkeypatch.setattr(el, "casamento_usb_agora", lambda _c: None)
        monkeypatch.setattr(microfone_filtrado, "voz_de", lambda _u: _voz(uniq))
        monkeypatch.setattr(RETRATO, "esperar", lambda marca, *_a, **_k: marca)
        fontes, _usb = el.EleitorDeMicrofone()._canal_no_ar(uniq, [uniq])
        assert fontes_de_captura.escolher_fonte(fontes, uniq, [uniq]) == _voz(uniq)

    def test_sem_filtro_a_eleicao_nao_espera(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el

        uniq = MESA[1]
        monkeypatch.setattr(el, "fontes_de_captura_agora", lambda: [_cru(uniq)])
        monkeypatch.setattr(el, "casamento_usb_agora", lambda _c: None)
        monkeypatch.setattr(microfone_filtrado, "voz_de", lambda _u: "")
        fontes, _usb = el.EleitorDeMicrofone()._canal_no_ar(uniq, [uniq])
        assert fontes == [_cru(uniq)]


SINK_P1 = "alsa_output.usb-Sony_DualSense-00.analog-surround-40"
SINK_P2 = "alsa_output.usb-Sony_DualSense-00.2.analog-surround-40"
SINK_PC = "alsa_output.pci-0000_0c_00.4.analog-stereo"
SINK_TV = "alsa_output.pci-0000_0a_00.1.hdmi-stereo"
DE_CONTROLE = {SINK_P1, SINK_P2}


def _destino(rota: str, sink: str, padrao: str, anterior: str = "",
             sinks: tuple[str, ...] = (SINK_P1, SINK_P2, SINK_PC)) -> str:
    return monitor_do_microfone.destino_da_rota(
        rota, sink_do_controle=sink, sink_padrao=padrao, anterior=anterior,
        saidas_medidas=sinks, e_de_controle=DE_CONTROLE.__contains__)


class TestODestinoDaRota:
    def test_tudo_no_controle_toca_no_alto_falante_dele(self) -> None:
        assert _destino("pc", SINK_P1, SINK_P1) == SINK_P1

    @pytest.mark.parametrize("rota", ["nada", "jogo", ""])
    def test_as_outras_rotas_tocam_no_pc(self, rota: str) -> None:
        assert _destino(rota, SINK_P1, SINK_TV) == SINK_TV

    def test_o_pc_tomado_por_outro_controle_volta_a_saida_guardada(self) -> None:
        assert _destino("nada", SINK_P1, SINK_P2, anterior=SINK_TV) == SINK_TV

    def test_sem_memoria_vai_a_primeira_saida_que_nao_e_de_controle(self) -> None:
        sinks = (SINK_P1, "hefesto_som_X", SINK_P2, SINK_PC)
        assert _destino("jogo", SINK_P1, SINK_P2, sinks=sinks) == SINK_PC

    def test_no_radio_sem_saida_propria_o_pc_responde(self) -> None:
        assert _destino("pc", "", SINK_TV) == SINK_TV


@pytest.fixture
def lacos(monkeypatch: pytest.MonkeyPatch):
    nascidos: list[_Processo] = []

    def popen(argv: list[str], *_a: Any, **_k: Any) -> _Processo:
        proc = _Processo(list(argv))
        nascidos.append(proc)
        return proc

    monkeypatch.setattr(laco_de_audio.subprocess, "Popen", popen)
    monkeypatch.setattr(laco_de_audio.shutil, "which", lambda _n: "/usr/bin/pw-loopback")
    monitor_do_microfone.desligar_todos()
    yield nascidos
    monitor_do_microfone.desligar_todos()


def _tocando_em(proc: _Processo) -> str:
    return proc.argv[proc.argv.index("--playback") + 1] if "--playback" in proc.argv else ""


class TestORetornoSegueARota:
    """MORDIDA: faça `Lacos.seguir` devolver False sem religar e o retorno fica no lugar velho."""

    def test_seguir_troca_a_saida_e_mantem_a_captura(self, lacos: list[_Processo]) -> None:
        uniq = MESA[0]
        assert monitor_do_microfone.ligar(uniq, _voz(uniq), destino=SINK_TV)
        assert monitor_do_microfone.seguir(uniq, SINK_P1)
        assert lacos[0].codigo is not None
        assert _tocando_em(lacos[-1]) == SINK_P1
        assert lacos[-1].argv[lacos[-1].argv.index("--capture") + 1] == _voz(uniq)
        assert not monitor_do_microfone.seguir(uniq, SINK_P1)
        assert len(lacos) == 2

    def test_sem_retorno_de_pe_nao_se_liga_nada(self, lacos: list[_Processo]) -> None:
        assert not monitor_do_microfone.seguir(MESA[1], SINK_P1)
        assert lacos == []


class _Ctx:
    def __init__(self, conectados: list[dict[str, Any]]) -> None:
        self.conectados = conectados

    def por_uniq(self, uniq: str) -> dict[str, Any]:
        return next((c for c in self.conectados if c.get("uniq") == uniq), {})


def _entrada(uniq: str, rota: str) -> dict[str, Any]:
    from hefesto_dualsense4unix.interface.pacotes import a02_controles

    byte = {v: k for k, v in a02_controles.NOME_DO_BOTAO_DA_ROTA.items()}[rota]
    return {"uniq": uniq, "speaker": {"rota": byte},
            "audio": {"mic_mudo": False, "canal_ativo": True, "canal_mudo": False}}


@pytest.fixture
def gesto(monkeypatch: pytest.MonkeyPatch, lacos: list[_Processo]):
    """O 🎙 da aba com o `pactl` de mentira: P1 no cabo, a TV como saída do PC."""
    from hefesto_dualsense4unix.app import audio_saida
    from hefesto_dualsense4unix.interface.pacotes import a02_controles

    estado: dict[str, Any] = {"saida": SINK_TV, "lista": (SINK_P1, SINK_P2, SINK_TV), "json": ""}

    def ler(argv: list[str]) -> str:
        if argv[1:] == ["get-default-sink"]:
            return estado["saida"] + "\n"
        if argv[1:] == ["list", "sinks", "short"]:
            return "".join(f"{i}\t{s}\tPipeWire\ts16le 2ch 48000Hz\tIDLE\n"
                           for i, s in enumerate(estado["lista"]))
        if argv[1:] == ["--format=json", "list", "sinks"]:
            return estado["json"]
        return ""

    monkeypatch.setattr(audio_saida, "rodar_leitura", ler)
    monkeypatch.setattr(audio_saida, "_ler_anterior", lambda: "")
    monkeypatch.setattr(audio_saida, "e_saida_de_controle",
                        lambda nome, _lista: nome in DE_CONTROLE)
    monkeypatch.setattr(a02_controles, "_sink_para_o_som",
                        lambda uniq, _m: {MESA[0]: SINK_P1, MESA[1]: SINK_P2}.get(uniq, ""))
    monkeypatch.setattr(a02_controles.teste_do_microfone, "fonte_do_controle",
                        lambda uniq, **_k: _voz(uniq))
    monkeypatch.setattr(a02_controles.fios, "soltar",
                        lambda _nome, alvo, *args: alvo(*args))
    a02_controles._CAMADA_1.clear()
    a02_controles._ROTA_DO_RETORNO.clear()
    yield a02_controles, estado
    a02_controles._CAMADA_1.clear()
    a02_controles._ROTA_DO_RETORNO.clear()


class TestOGestoDoMicrofone:
    """MORDIDA: tire o `destino=` do `ligar` do gesto e o retorno volta à saída padrão."""

    def test_rota_no_controle_o_retorno_sai_no_controle(self, gesto, lacos) -> None:
        a02, _ = gesto
        ctx = _Ctx([_entrada(MESA[0], "pc")])
        a02.mic_retorno(ctx, {"uniq": MESA[0]}, None)
        assert _tocando_em(lacos[-1]) == SINK_P1
        assert lacos[-1].argv[lacos[-1].argv.index("--capture") + 1] == _voz(MESA[0])

    def test_rota_no_pc_o_retorno_sai_no_pc(self, gesto, lacos) -> None:
        a02, _ = gesto
        a02.mic_retorno(_Ctx([_entrada(MESA[0], "nada")]), {"uniq": MESA[0]}, None)
        assert _tocando_em(lacos[-1]) == SINK_TV

    def test_a_saida_do_pc_presa_em_outro_controle_nao_leva_o_retorno(self, gesto, lacos) -> None:
        a02, estado = gesto
        estado["saida"] = SINK_P2
        ctx = _Ctx([_entrada(MESA[0], "jogo"), _entrada(MESA[1], "pc")])
        a02.mic_retorno(ctx, {"uniq": MESA[0]}, None)
        assert _tocando_em(lacos[-1]) == SINK_TV

    def test_a_rota_que_troca_leva_o_retorno_junto(self, gesto, lacos) -> None:
        a02, _ = gesto
        entrada = _entrada(MESA[0], "nada")
        ctx = _Ctx([entrada])
        a02.mic_retorno(ctx, {"uniq": MESA[0]}, None)
        a02._seguir_o_retorno(ctx.conectados, (MESA[0],))
        assert _tocando_em(lacos[-1]) == SINK_TV
        entrada["speaker"] = _entrada(MESA[0], "pc")["speaker"]
        a02._seguir_o_retorno(ctx.conectados, (MESA[0],))
        assert _tocando_em(lacos[-1]) == SINK_P1
        assert sum(p.codigo is None for p in lacos) == 1


SINK_SPDIF = "alsa_output.pci-0000_0c_00.4.iec958-stereo"


def _json_dos_sinks(portas: dict[str, tuple[str, int]]) -> str:
    import json

    return json.dumps([
        {"name": nome, "active_port": "saida", "properties": {"priority.session": str(prio)},
         "ports": [{"name": "saida", "availability": disponivel}]}
        for nome, (disponivel, prio) in portas.items()])


class TestORetornoSemMemoriaVaiASaidaMedida:
    """MORDIDA: passe ao `destino_da_rota` a lista crua dos sinks e o retorno cai na S/PDIF."""

    @pytest.mark.parametrize("quem", range(4))
    def test_com_o_pc_preso_em_outro_controle_o_retorno_vai_a_porta_ligada(
        self, gesto, lacos, quem: int
    ) -> None:
        a02, estado = gesto
        uniq = MESA[quem]
        dono = MESA[1] if quem != 1 else MESA[0]
        estado["saida"] = SAIDA_DE_CADA_UM[dono]
        estado["lista"] = (SINK_SPDIF, SINK_P1, SINK_P2, SINK_TV)
        estado["json"] = _json_dos_sinks(
            {SINK_SPDIF: ("availability unknown", 736), SINK_TV: ("available", 696)})
        ctx = _Ctx([_entrada(u, "pc" if u == dono else "jogo") for u in MESA])
        a02.mic_retorno(ctx, {"uniq": uniq}, None)
        assert _tocando_em(lacos[-1]) == SINK_TV, "o retorno foi à primeira saída da lista"


SAIDA_DE_CADA_UM = {MESA[0]: SINK_P1, MESA[1]: SINK_P2, MESA[2]: SINK_TV, MESA[3]: SINK_TV}


class TestOGestoEmTodaAMesa:
    """Os quatro jogadores, no cabo (P1, P2) e no rádio sem saída própria (P3, P4)."""

    @pytest.mark.parametrize("quem", range(4))
    def test_rota_no_controle_em_cada_jogador(self, gesto, lacos, quem: int) -> None:
        a02, _ = gesto
        uniq = MESA[quem]
        ctx = _Ctx([_entrada(u, "pc" if u == uniq else "nada") for u in MESA])
        a02.mic_retorno(ctx, {"uniq": uniq}, None)
        assert _tocando_em(lacos[-1]) == SAIDA_DE_CADA_UM[uniq]
        assert lacos[-1].argv[lacos[-1].argv.index("--capture") + 1] == _voz(uniq)

    @pytest.mark.parametrize("quem", range(4))
    def test_o_pc_preso_no_controle_de_outro_nao_leva_o_retorno(
        self, gesto, lacos, quem: int
    ) -> None:
        a02, estado = gesto
        uniq = MESA[quem]
        dono = MESA[1] if quem != 1 else MESA[0]
        estado["saida"] = SAIDA_DE_CADA_UM[dono]
        ctx = _Ctx([_entrada(u, "pc" if u == dono else "jogo") for u in MESA])
        a02.mic_retorno(ctx, {"uniq": uniq}, None)
        assert _tocando_em(lacos[-1]) == SINK_TV


class TestOCliqueQueApagaVenceATroca:
    """MORDIDA: tire a guarda do `desligar` em `Lacos.seguir` e o retorno apagado reacende."""

    def test_o_retorno_apagado_no_meio_da_troca_fica_apagado(
        self, lacos: list[_Processo], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        uniq = MESA[2]
        familia = monitor_do_microfone._LACOS
        assert monitor_do_microfone.ligar(uniq, _voz(uniq), destino=SINK_TV)
        real = familia.desligar

        def o_clique_chega_antes(chave: str) -> bool:
            real(chave)
            return real(chave)

        monkeypatch.setattr(familia, "desligar", o_clique_chega_antes)
        assert not monitor_do_microfone.seguir(uniq, SINK_P1)
        assert len(lacos) == 1
        assert not monitor_do_microfone.esta_ligado(uniq)


class TestQuemGravaOCruAcendeALuz:
    """MORDIDA: tire o cru de `_os_nos_que_carregam_a_voz` e quem grava o cru some da luz."""

    @pytest.mark.parametrize("quem", range(4))
    def test_a_voz_e_o_cru_carregam_a_voz(self, quem: int) -> None:
        from hefesto_dualsense4unix.integrations import quem_ouve_o_microfone as qo

        uniq = MESA[quem]
        fontes = [n for u in MESA for n in (_cru(u), _voz(u))]
        nos = qo._os_nos_que_carregam_a_voz(_voz(uniq), fontes, uniq, list(MESA), None)
        assert _voz(uniq) in nos
        assert _cru(uniq) in nos
        assert all(marca_do_aparelho(uniq) in no for no in nos)

    def test_sem_a_voz_o_cru_entra_uma_vez_so(self) -> None:
        from hefesto_dualsense4unix.integrations import quem_ouve_o_microfone as qo

        uniq = MESA[0]
        nos = qo._os_nos_que_carregam_a_voz(_cru(uniq), [_cru(uniq)], uniq, [uniq], None)
        assert nos == [_cru(uniq)]


WEBCAM = "alsa_input.usb-Logitech_Webcam-02.analog-stereo"


class _Servidor:
    """O servidor de som de mentira: a fonte padrão, a escolha gravada e a lista de fontes."""

    def __init__(self, ativa: str, gravada: str | None, fontes: list[str]) -> None:
        self.ativa = ativa
        self.gravada = gravada
        self.fontes = fontes
        self.escritas: list[str] = []

    def rodar(self, argv: list[str]) -> tuple[int, str]:
        if argv[1:] == ["get-default-source"]:
            return 0, self.ativa
        if argv[1:] == ["list", "sources"] or argv[1:] == ["list", "sources", "short"]:
            return 0, "".join(f"{i}\t{n}\tPipeWire\ts16le 1ch 48000Hz\tIDLE\n"
                              for i, n in enumerate(self.fontes))
        if argv[1] == "set-default-source":
            self.ativa = self.gravada = argv[2]
            self.escritas.append(argv[2])
            return 0, ""
        return 127, ""


@pytest.fixture
def servidor(monkeypatch: pytest.MonkeyPatch):
    from hefesto_dualsense4unix.core import system_check
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el

    def montar(ativa: str, gravada: str | None, fontes: list[str]) -> _Servidor:
        falso = _Servidor(ativa, gravada, fontes)
        monkeypatch.setattr(el, "_rodar", falso.rodar)
        monkeypatch.setattr(system_check, "fonte_configurada_do_wireplumber",
                            lambda: falso.gravada)
        return falso

    return montar


def _nas_fontes(*uniqs: str, com_voz: bool = True) -> list[str]:
    return [n for u in uniqs for n in ((_cru(u), _voz(u)) if com_voz else (_cru(u),))]


class TestOPadraoGravadoNoCruPassaAVoz:
    """O-MICROFONE-FILTRADO-SAI-ONDE-A-ROTA-MANDA-01, anexo de 19/11/2026.

    MORDIDAS: sem a passagem o padrão fica no cru; sem a conferência «é o cru DESTE controle» o
    padrão de outra fonte é tocado; sem esperar a voz entrar na lista o `pactl` recusa o nome; sem
    a memória da subida a volta seguinte desfaz o cru que a pessoa escolheu.
    """

    @pytest.mark.parametrize("quem", range(4))
    def test_padrao_no_cru_do_controle_passa_a_voz_dele(
            self, filtros: list[_Processo], servidor, quem: int) -> None:
        uniq = MESA[quem]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [uniq]
        assert sv.escritas == [_voz(uniq)] and sv.ativa == _voz(uniq)

    def test_so_a_escolha_gravada_no_cru_tambem_passa(
            self, filtros: list[_Processo], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(WEBCAM, _cru(uniq), _nas_fontes(uniq))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [uniq]
        assert sv.escritas == [_voz(uniq)]

    def test_padrao_de_outra_fonte_nao_se_toca(
            self, filtros: list[_Processo], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(WEBCAM, WEBCAM, [*_nas_fontes(uniq), WEBCAM])
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.escritas == [] and sv.ativa == WEBCAM

    def test_padrao_no_cru_de_outro_controle_nao_vai_para_a_voz_deste(
            self, filtros: list[_Processo], servidor) -> None:
        _abrir(MESA[0])
        sv = servidor(_cru(MESA[1]), _cru(MESA[1]), _nas_fontes(MESA[0], MESA[1]))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.escritas == []

    def test_a_mesa_dos_quatro_mexe_so_no_dono_do_padrao(
            self, filtros: list[_Processo], servidor) -> None:
        for uniq in MESA:
            _abrir(uniq, f"Microfone do Controle {MESA.index(uniq) + 1}")
        sv = servidor(_cru(MESA[2]), _cru(MESA[2]), _nas_fontes(*MESA))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [MESA[2]]
        assert sv.escritas == [_voz(MESA[2])]

    def test_a_voz_que_ainda_nao_chegou_a_lista_espera(
            self, filtros: list[_Processo], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq, com_voz=False))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [] and sv.escritas == []
        sv.fontes = _nas_fontes(uniq)
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [uniq]

    def test_a_segunda_volta_nao_escreve_de_novo(
            self, filtros: list[_Processo], servidor) -> None:
        uniq = MESA[1]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        canal_do_microfone.acertar_o_padrao_da_voz()
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.escritas == [_voz(uniq)]

    def test_o_cru_que_a_pessoa_escolhe_depois_fica(
            self, filtros: list[_Processo], servidor) -> None:
        uniq = MESA[2]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        canal_do_microfone.acertar_o_padrao_da_voz()
        sv.ativa = sv.gravada = _cru(uniq)
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.ativa == _cru(uniq) and sv.escritas == [_voz(uniq)]

    def test_o_canal_que_volta_acerta_de_novo(
            self, filtros: list[_Processo], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        canal_do_microfone.acertar_o_padrao_da_voz()
        canal_do_microfone.fechar(uniq)
        sv.ativa = sv.gravada = _cru(uniq)
        _abrir(uniq)
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [uniq]
        assert sv.escritas == [_voz(uniq), _voz(uniq)]

    def test_o_filtro_que_cai_devolve_o_padrao_ao_cru(
            self, filtros: list[_Processo], servidor) -> None:
        uniq = MESA[3]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        canal_do_microfone.acertar_o_padrao_da_voz()
        assert sv.ativa == _voz(uniq)
        filtros[0].codigo = 1
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [uniq]
        assert sv.ativa == _cru(uniq) and sv.escritas == [_voz(uniq), _cru(uniq)]

    def test_filtro_que_cai_com_o_padrao_em_outra_fonte_nao_toca_em_nada(
            self, filtros: list[_Processo], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(WEBCAM, WEBCAM, [*_nas_fontes(uniq, com_voz=False), WEBCAM])
        filtros[0].codigo = 1
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [] and sv.escritas == []

    def test_sem_canal_de_pe_nao_se_pergunta_nada(self, filtros: list[_Processo], servidor) -> None:
        sv = servidor(_cru(MESA[0]), _cru(MESA[0]), _nas_fontes(MESA[0]))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [] and sv.escritas == []

    def test_a_volta_do_servico_chama_o_acerto(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem

        chamadas: list[str] = []
        monkeypatch.setattr(canal_do_microfone, "reerguer_o_que_sumiu", lambda: [])
        monkeypatch.setattr(canal_do_microfone, "acertar_o_padrao_da_voz",
                            lambda: chamadas.append("acertou") or [])
        BtMicSubsystem.__new__(BtMicSubsystem)._reerguer_os_canais()
        assert chamadas == ["acertou"]


class TestOExceptQueEngoleDizOQueEngoliu:
    """O-EXCEPT-QUE-ENGOLE-DO-KIT-DO-MICROFONE-E-DO-LAYOUT-DIZ-O-QUE-ENGOLIU-01 (29/11/2026).

    A passagem da escolha, o acerto do padrão da voz, o censo de USB e a leitura do padrão não
    engolem calados: cada falha vai ao diário com a causa, e o resto segue. MORDIDAS: voltar o
    ``suppress(Exception)`` ou o ``except`` sem registro apaga a linha do diário e a catraca
    ``remendos-de-sintoma`` conta de novo.
    """

    def test_a_passagem_da_escolha_que_falha_vai_ao_diario(
            self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el

        def quebra(*_a: object, **_k: object) -> bool:
            raise RuntimeError("wpctl sumiu")

        monkeypatch.setattr(el, "passar_a_escolha_gravada_ao_nome_novo", quebra)
        with caplog.at_level("WARNING"):
            canal_do_microfone._passar_a_escolha_do_usuario(MESA[0], _cru(MESA[0]))
        registro = [r for r in caplog.records
                    if r.getMessage() == "canal_do_mic_escolha_nao_passou_ao_nome_novo"]
        assert registro and registro[0].exc_info is not None
        assert "wpctl sumiu" in str(registro[0].exc_info[1])

    def test_o_padrao_que_nao_passa_vai_ao_diario_e_o_controle_seguinte_passa(
            self, filtros: list[_Processo], servidor, caplog: pytest.LogCaptureFixture) -> None:
        primeiro, segundo = MESA[0], MESA[1]
        _abrir(primeiro)
        _abrir(segundo)
        servidor(_cru(segundo), _cru(segundo), _nas_fontes(primeiro, segundo))
        vistos: list[str] = []

        def passar(uniq: str, origem: str, destino: str) -> bool:
            vistos.append(uniq)
            if uniq == primeiro:
                raise OSError("pactl caiu")
            return True

        with caplog.at_level("WARNING"):
            passaram = canal_do_microfone.acertar_o_padrao_da_voz(passar=passar)
        assert vistos == [primeiro, segundo] and passaram == [segundo]
        assert any(r.getMessage() == "canal_do_mic_padrao_da_voz_nao_passou"
                   and r.exc_info is not None and "pactl caiu" in str(r.exc_info[1])
                   and getattr(r, "origem", None) == _cru(primeiro)
                   and getattr(r, "destino", None) == _voz(primeiro)
                   for r in caplog.records)

    def test_o_censo_de_usb_que_nao_monta_diz_a_causa_e_devolve_nao_sei(
            self, monkeypatch: pytest.MonkeyPatch) -> None:
        from structlog.testing import capture_logs

        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el
        from hefesto_dualsense4unix.integrations import porta_do_som, usb_pai

        def quebra(*_a: object, **_k: object) -> dict[str, str]:
            raise PermissionError("sem acesso ao sysfs")

        monkeypatch.setattr(el, "_ler", lambda _a: (0, ""))
        monkeypatch.setattr(porta_do_som, "sysfs_por_no", lambda *_a, **_k: {"no": "x"})
        monkeypatch.setattr(usb_pai, "usb_pai_por_uniq", quebra)
        with capture_logs() as linhas:
            assert el.casamento_usb_agora([MESA[0]]) is None
        achada = [x for x in linhas if x["event"] == "eleicao_mic_censo_de_usb_nao_montou"]
        assert achada and achada[0]["log_level"] == "warning" and achada[0]["exc_info"] is True

    def test_a_leitura_do_padrao_que_falha_diz_e_a_outra_leitura_responde(self) -> None:
        from structlog.testing import capture_logs

        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el

        def quebra() -> str | None:
            raise OSError("pactl não responde")

        with capture_logs() as linhas:
            assert el._o_padrao_e("fonte-x", quebra, lambda: "fonte-x") is True
            assert el._o_padrao_e("fonte-x", quebra, lambda: None) is False
        falhas = [x for x in linhas if x["event"] == "eleicao_mic_leitura_do_padrao_falhou"]
        assert len(falhas) == 2 and all(x["log_level"] == "warning" for x in falhas)

    def test_a_catraca_nao_conta_remendo_no_canal_nem_na_eleicao(self) -> None:
        import importlib.util

        raiz = Path(__file__).resolve().parents[2]
        espec = importlib.util.spec_from_file_location(
            "check_a_origem_do_microfone", raiz / "scripts" / "check_a_origem.py")
        assert espec is not None and espec.loader is not None
        regua = importlib.util.module_from_spec(espec)
        espec.loader.exec_module(regua)
        pacote = raiz / "src" / "hefesto_dualsense4unix" / "integrations"
        for nome in ("canal_do_microfone.py", "eleicao_de_microfone.py"):
            achados = [a for a in regua.remendos((pacote / nome).read_text(encoding="utf-8"))
                       if a[1] == "except-que-so-engole"]
            assert achados == [], (nome, achados)


class _WirePlumber:
    """O servidor de mentira com a política medida em 04/12/2026 (PipeWire 1.6.8, WirePlumber 0.5).

    A entrada do filtro com o cru na lista se liga a ele ao nascer. Sem o cru, a entrada com
    ``node.dont-reconnect`` lê o microfone do computador até o cru aparecer, e então passa a ele;
    com ``node.dont-fallback`` o módulo do filtro morre calado (o processo segue vivo, sem nó
    nenhum). O link que falha quando o WirePlumber reinicia («1 of 1 PipeWire links failed to
    activate») deixa a entrada sem o cru.
    """

    SEM_FONTE = 4294967295
    MIC_DO_PC = "alsa_input.pci-0000_75_00.6.analog-stereo"

    def __init__(self) -> None:
        self.fontes: dict[str, int] = {self.MIC_DO_PC: 50}
        self.entradas: dict[str, tuple[str, int]] = {}
        self.leram_o_pc: list[str] = []
        self.lancados: list[_Processo] = []
        self.atraso = False
        self._proximo = 100

    def _indice(self) -> int:
        self._proximo += 1
        return self._proximo

    def cru_aparece(self, nome: str) -> None:
        self.fontes[nome] = self._indice()
        for entrada, (alvo, _ligada) in list(self.entradas.items()):
            if alvo == nome:
                self.entradas[entrada] = (alvo, self.fontes[nome])

    def falhar_o_link(self, uniq: str) -> None:
        entrada = f"hefesto-voz-entrada-{marca_do_aparelho(uniq)}"
        self.entradas[entrada] = (self.entradas[entrada][0], self.SEM_FONTE)

    def lancar(self, argv: list[str]) -> _Processo:
        proc = _Processo(list(argv))
        self.lancados.append(proc)
        conf = Path(argv[-1]).read_text(encoding="utf-8")
        captura = next(ln for ln in conf.splitlines() if "capture.props" in ln)
        entrada = captura.split('node.name = "')[1].split('"')[0]
        alvo = captura.split('target.object = "')[1].split('"')[0]
        if self.atraso:
            ligada = self.SEM_FONTE
        elif alvo in self.fontes:
            ligada = self.fontes[alvo]
        elif "node.dont-fallback = true" in captura:
            return proc
        else:
            ligada = self.fontes[self.MIC_DO_PC]
            self.leram_o_pc.append(entrada)
        self.entradas[entrada] = (alvo, ligada)
        voz = next(ln for ln in conf.splitlines() if "source.props" in ln)
        self.fontes[voz.split('node.name = "')[1].split('"')[0]] = self._indice()
        return proc

    def ligada(self, uniq: str) -> bool:
        entrada = f"hefesto-voz-entrada-{marca_do_aparelho(uniq)}"
        if entrada not in self.entradas:
            return False
        alvo, ligada = self.entradas[entrada]
        return ligada == self.fontes.get(alvo)

    def pactl(self, argv: list[str]) -> str | None:
        if argv == ["pactl", "--format=json", "list", "source-outputs"]:
            return pj.texto(*(
                pj.fluxo(i, ligada, tipo="source", props={"node.name": entrada})
                for i, (entrada, (_alvo, ligada)) in enumerate(self.entradas.items())))
        if argv == ["pactl", "--format=json", "list", "sources"]:
            return pj.texto(*(pj.no(i, nome) for nome, i in self.fontes.items()))
        if argv[:4] == ["pactl", "list", "sources", "short"]:
            return "".join(f"{i}\t{n}\tPipeWire\ts16le\tIDLE\n" for n, i in self.fontes.items())
        return None


class _SourceNoServidor(_Source):
    """O canal cru: publicado no servidor só quando o teste diz que ele apareceu."""

    servidor: _WirePlumber

    def no_ar(self) -> bool:
        return True

    def fonte_no_ar(self, nome: str) -> bool:
        return nome in self.servidor.fontes


@pytest.fixture
def wireplumber(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    from hefesto_dualsense4unix.integrations import alto_falante_bt

    servidor = _WirePlumber()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(microfone_filtrado, "_lancar_processo", servidor.lancar)
    monkeypatch.setattr(microfone_filtrado.shutil, "which", lambda _n: "/usr/bin/pipewire")
    monkeypatch.setattr(alto_falante_bt, "rodar_pactl", servidor.pactl)
    monkeypatch.setattr(canal_do_microfone, "_passar_a_escolha_do_usuario", lambda *_a: None)
    monkeypatch.setattr(canal_do_microfone, "_a_palavra_do_usuario", lambda _u: None)
    monkeypatch.setattr(_SourceNoServidor, "servidor", servidor, raising=False)
    microfone_filtrado.fechar_todos()
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    yield servidor
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    microfone_filtrado.fechar_todos()


def _abrir_o_canal(uniq: str) -> None:
    canal_do_microfone.abrir(uniq, "Microfone do Controle 1", fabrica=_SourceNoServidor,
                             rodar=lambda _argv: True)


class TestAVozLimpaSeReligaAoCanalCru:
    """A voz limpa nunca lê o microfone do computador e volta ao cru quando fica sem ele.

    MORDIDAS: com ``node.dont-reconnect`` no lugar de ``node.dont-fallback`` a entrada que nasce
    antes do cru lê o microfone do computador; sem a voz que nunca apareceu e sem o link na
    pergunta de ``voz_no_ar`` a volta deixa a voz muda; sem a carência a volta derruba a voz
    recém-nascida.
    """

    @pytest.mark.parametrize("quem", range(4))
    def test_o_filtro_que_nasce_antes_do_cru_nunca_le_o_pc_e_volta_ao_cru(
        self, wireplumber, monkeypatch: pytest.MonkeyPatch, quem: int
    ) -> None:
        uniq = MESA[quem]
        _abrir_o_canal(uniq)
        wireplumber.cru_aparece(_cru(uniq))
        assert wireplumber.leram_o_pc == [], "a voz limpa leu o microfone do computador"
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", 0.0)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 2
        assert wireplumber.ligada(uniq), "o filtro morto ao nascer não voltou"
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 2, "a voz religada foi refeita de novo"

    @pytest.mark.parametrize("quem", range(4))
    def test_a_entrada_sem_o_cru_derruba_e_sobe_o_filtro(
        self, wireplumber, monkeypatch: pytest.MonkeyPatch, quem: int
    ) -> None:
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", 0.0)
        for uniq in MESA:
            wireplumber.cru_aparece(_cru(uniq))
            _abrir_o_canal(uniq)
        wireplumber.falhar_o_link(MESA[quem])
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 5, "a voz muda ficou de pé, ou a volta mexeu em outra"
        assert wireplumber.lancados[quem].codigo is not None
        assert wireplumber.ligada(MESA[quem])
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 5, "a voz religada foi refeita de novo"

    def test_a_voz_que_nunca_se_liga_se_refaz_com_espera_que_dobra(
        self, wireplumber, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A-VOZ-LIMPA-QUE-NAO-SE-LIGA-SE-REFAZ-COM-ESPERA-QUE-CRESCE-01: sem laço de 5 s.

        O servidor em que a voz nunca aparece (o cru que não chega, o som que não é o PipeWire)
        refaz o filtro com a carência dobrando a cada queda, até o teto; a voz ligada zera a conta,
        e o canal que fecha também.
        """
        carencia = 0.15
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", carencia)
        monkeypatch.setattr(microfone_filtrado, "_TETO_DA_ESPERA_S", carencia * 4)
        assert [microfone_filtrado._carencia(n) for n in (0, 1, 2, 3, 40)] == [
            carencia, carencia * 2, carencia * 4, carencia * 4, carencia * 4]
        uniq = MESA[0]
        _abrir_o_canal(uniq)
        time.sleep(carencia * 1.2)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 2
        time.sleep(carencia * 0.5)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 2, "o filtro seguinte não esperou a carência dobrada"
        time.sleep(carencia * 1.7)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 3
        wireplumber.cru_aparece(_cru(uniq))
        time.sleep(carencia * 4.2)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 4 and wireplumber.ligada(uniq)
        time.sleep(carencia * 4.2)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert microfone_filtrado._QUEDAS_SEGUIDAS == {}, "a voz ligada não zerou a conta"
        microfone_filtrado._QUEDAS_SEGUIDAS[uniq] = 5
        canal_do_microfone.fechar(uniq)
        assert microfone_filtrado._QUEDAS_SEGUIDAS == {}, "o canal fechado guardou a conta"

    def test_o_filtro_que_morre_ao_nascer_tambem_espera_a_carencia_dobrada(
        self, wireplumber, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A-VOZ-LIMPA-QUE-NAO-SE-LIGA-SE-REFAZ-COM-ESPERA-QUE-CRESCE-01: o `pipewire -c` que sai
        logo (sem o módulo do filtro, sem o servidor) não se relança a cada volta; o que já teve
        a voz na lista e morre volta na hora."""
        carencia = 0.15
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", carencia)
        lancar = wireplumber.lancar

        def morre_ao_nascer(argv: list[str]) -> _Processo:
            proc = lancar(argv)
            proc.codigo = 1
            return proc

        monkeypatch.setattr(microfone_filtrado, "_lancar_processo", morre_ao_nascer)
        uniq = MESA[1]
        wireplumber.cru_aparece(_cru(uniq))
        _abrir_o_canal(uniq)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 1, "o morto ao nascer voltou sem a carência"
        time.sleep(carencia * 1.2)
        canal_do_microfone.reerguer_o_que_sumiu()
        time.sleep(carencia * 0.5)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 2, "o segundo morto não esperou a carência dobrada"
        monkeypatch.setattr(microfone_filtrado, "_lancar_processo", lancar)
        time.sleep(carencia * 1.7)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 3 and wireplumber.ligada(uniq)
        assert microfone_filtrado.voz_no_ar(uniq, lambda _n: True, lambda _c: True) is True
        wireplumber.lancados[-1].codigo = 1
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 4, "o filtro que já teve voz e morreu esperou"

    def test_com_o_link_a_volta_nao_mexe(self, wireplumber, monkeypatch) -> None:
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", 0.0)
        wireplumber.cru_aparece(_cru(MESA[0]))
        _abrir_o_canal(MESA[0])
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 1

    @pytest.mark.parametrize("com_o_cru", [True, False])
    def test_na_carencia_do_nascimento_a_volta_nao_mexe(self, wireplumber, com_o_cru) -> None:
        if com_o_cru:
            wireplumber.cru_aparece(_cru(MESA[0]))
        wireplumber.atraso = True
        _abrir_o_canal(MESA[0])
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 1, "a voz recém-nascida foi refeita antes do link"

    def test_a_entrada_ligada_a_outra_fonte_nao_esta_ligada_ao_cru(self) -> None:
        from hefesto_dualsense4unix.integrations.porta_do_som import fluxos_do_texto, nos_do_texto

        cru = _cru(MESA[0])
        nos = nos_do_texto(pj.texto(pj.no(5, cru), pj.no(9, _WirePlumber.MIC_DO_PC)))
        entrada = {"node.name": microfone_filtrado.entrada_do_filtro(cru)}

        def com(alvo: int) -> Any:
            return fluxos_do_texto(pj.texto(pj.fluxo(1, alvo, tipo="source", props=entrada)))

        assert microfone_filtrado.entrada_ligada(cru, com(5), nos) is True
        assert microfone_filtrado.entrada_ligada(cru, com(9), nos) is False
        assert microfone_filtrado.entrada_ligada(cru, com(_WirePlumber.SEM_FONTE), nos) is False
        assert microfone_filtrado.entrada_ligada(cru, (), nos) is None
