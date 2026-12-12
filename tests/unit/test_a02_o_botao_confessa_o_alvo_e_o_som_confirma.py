from __future__ import annotations

import pathlib
import sys
import threading
import time
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

from hefesto_dualsense4unix.app import audio_saida
from hefesto_dualsense4unix.interface.cartao_do_controle import (
    frase_do_alvo_do_mic,
)

P1 = "aa:bb:cc:00:00:01"
CHAVE_P1 = "aabbcc000001"

NOME = "Regua da confissao"

SINK = ("alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
        "Controller-00.analog-surround-40")


class PonteQueDizDeQuem:
    def __init__(self, corpo: dict[str, Any] | None = None) -> None:
        self.corpo = corpo if corpo is not None else {"status": "ok"}
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def mic_canal_set_detalhado(self, *a: Any, **k: Any) -> dict[str, Any] | None:
        self.chamadas.append(("mic_canal_set_detalhado", dict(k)))
        return self.corpo

    def __getattr__(self, nome: str) -> Any:
        def registrar(*a: Any, **k: Any) -> Any:
            self.chamadas.append((nome, dict(k)))
            return True

        return registrar

    @property
    def nomes(self) -> list[str]:
        return [c[0] for c in self.chamadas]


@pytest.fixture
def casa(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> pathlib.Path:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import MatchManual, Profile
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    profiles_dir().mkdir(parents=True, exist_ok=True)
    loader.save_profile(Profile(name=NOME, match=MatchManual()), origem="regua")
    return profiles_dir()


@pytest.fixture
def som(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    import pacotes.a02_controles as a02

    tocados: list[tuple[str, Any]] = []

    def espiao(sink: str, **k: Any) -> Any:
        tocados.append((sink, k.get("saida_muda")))
        return None

    monkeypatch.setattr(a02.audio_saida, "tocar_confirmacao", espiao)
    monkeypatch.setattr(a02, "_fora_do_voo", lambda fn: fn())
    monkeypatch.setattr(a02, "_sink_para_o_som", lambda uniq, na_mesa: SINK)
    return tocados


def _arquivo_do_perfil() -> pathlib.Path | None:
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    for alvo in sorted(profiles_dir().glob("*.json")):
        return alvo
    return None


def _bytes_do_perfil() -> bytes:
    from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina

    alvo = _arquivo_do_perfil()
    maquina = caminho_da_maquina()
    return ((alvo.read_bytes() if alvo is not None else b"")
            + (maquina.read_bytes() if maquina.exists() else b""))


def _do_controle(uniq_chave: str) -> dict[str, Any]:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
        carregar_o_que_vale,
    )

    try:
        vista = carregar_o_que_vale(NOME)
    except FileNotFoundError:
        return {}
    bloco = (vista.controllers or {}).get(uniq_chave)
    return bloco.model_dump(mode="json", exclude_unset=True) if bloco is not None else {}

def _dele(uniq: str = P1) -> dict[str, Any]:
    return {"uniq": uniq, "transport": "usb", "connected": True, "inputs": {},
            "audio": {"mic_mudo": False},
            "speaker": {"volume": 100, "muted": False, "rota": 2}}


def _ctx(*entradas: dict[str, Any]) -> Any:
    import pacotes

    return pacotes.Contexto(state={"active_profile": NOME}, mesa=[],
                            conectados=list(entradas) or [_dele()], estados={})


def _gesto(nome: str) -> Any:
    import pacotes
    import pacotes.a02_controles

    if nome == "mudo":
        return pacotes.a02_controles.mudo
    fn = pacotes.gesto_da_pagina("01-jogar.html", nome)
    assert fn is not None, f"01-jogar.html:{nome} não tem dono"
    return fn


def test_o_mudo_confessa_quando_o_alvo_nao_foi_honrado(casa: Any) -> None:
    antes = _bytes_do_perfil()
    p = PonteQueDizDeQuem({"status": "ok", "por_uniq": False})

    with pytest.raises(RuntimeError) as erro:
        _gesto("mudo")(_ctx(), {"uniq": P1, "mudo": "microfone"}, p)

    assert str(erro.value) == frase_do_alvo_do_mic(False), (
        "o gesto do mudo não confessou o alvo — o pedido caiu na rota global e "
        "o botão voltou como sucesso"
    )
    assert p.nomes == ["mic_canal_set_detalhado"], (
        f"o gesto pediu mais que o ato ao daemon: {p.nomes!r}"
    )
    assert _bytes_do_perfil() == antes, (
        "o perfil mudou com o alvo NÃO honrado — o disco passou a guardar um "
        "mudo que este controle nunca teve"
    )


@pytest.mark.parametrize(
    ("rotulo", "corpo"),
    [
        ("honrado", {"status": "ok", "por_uniq": True}),
        ("desconhecido", {"status": "ok", "por_uniq": None}),
        ("o daemon não disse nada a respeito", {"status": "ok"}),
    ],
)
def test_o_mudo_nao_acusa_quando_honrou_nem_quando_nao_sabe(
    casa: Any, rotulo: str, corpo: dict[str, Any]
) -> None:
    p = PonteQueDizDeQuem(corpo)
    _gesto("mudo")(_ctx(), {"uniq": P1, "mudo": "microfone"}, p)

    assert p.nomes == ["mic_canal_set_detalhado"], (
        f"com o alvo {rotulo}, o gesto não chegou ao ato: {p.nomes!r}"
    )
    assert "mic" not in _do_controle(CHAVE_P1), (
        f"com o alvo {rotulo}, o gesto gravou o mudo no perfil — o mudo é do "
        "controle, e quem o grava é o ato"
    )


def test_a_frase_da_confissao_e_a_do_dono(casa: Any) -> None:
    p = PonteQueDizDeQuem({"status": "ok", "por_uniq": False})
    with pytest.raises(RuntimeError) as erro:
        _gesto("mudo")(_ctx(), {"uniq": P1, "mudo": "microfone"}, p)

    assert str(erro.value) == frase_do_alvo_do_mic(False)
    assert frase_do_alvo_do_mic(True) == frase_do_alvo_do_mic(None) == "", (
        "o dono passou a acusar sobre 'honrado' ou sobre 'não sei' — os dois "
        "gestos desta aba que o consultam mudam de comportamento junto"
    )


def test_a_metade_do_ato_continua_falando_antes_da_confissao(casa: Any) -> None:
    motivo = "o canal deste controle não foi tocado"
    p = PonteQueDizDeQuem(
        {"status": "incompleto", "motivo": motivo, "por_uniq": False}
    )
    with pytest.raises(RuntimeError) as erro:
        _gesto("mudo")(_ctx(), {"uniq": P1, "mudo": "microfone"}, p)

    assert str(erro.value) == motivo, (
        "a confissão do alvo passou na frente da metade que faltou — quem está "
        "com o controle na mão perdeu a notícia de qual metade do ato não deu"
    )


def test_o_ato_do_microfone_ainda_nao_diz_de_quem_e_o_microfone() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
        AtoDoMicrofone,
        MetadeDoAto,
    )

    corpo = AtoDoMicrofone(
        uniq=P1,
        ligado=True,
        canal_no_sistema=MetadeDoAto(True),
        firmware=MetadeDoAto(True),
    ).como_corpo()

    assert "por_uniq" not in corpo, (
        "`mic.canal.set` passou a dizer DE QUEM foi o microfone. A confissão do "
        "gesto `mudo` deixou de ser inerte — e a frase do dono fala de VOLUME. "
        "Antes de deixar isto chegar à tela, a frase precisa de decisão "
        "de produto: ver `TEXTO_MIC_ALVO_NAO_HONRADO` e a entrega da "
        "A-CONFISSAO-NO-BOTAO-01"
    )


@pytest.mark.parametrize(
    ("gesto", "clique"),
    [
        ("volume", {"volume": "alto-falante", "valor": "42"}),
        ("volume-padrao", {}),
        ("rota", {"rota": "jogo"}),
    ],
)
def test_os_tres_gestos_do_alto_falante_confirmam_com_som(
    casa: Any, som: list[tuple[str, Any]], gesto: str, clique: dict[str, Any]
) -> None:
    _gesto(gesto)(_ctx(), {"uniq": P1, **clique}, PonteQueDizDeQuem())

    assert som == [(SINK, None)], (
        f"o gesto {gesto!r} não confirmou com som: {som!r}. O registrador de "
        f"volume não tem leitura de volta hoje — sem o som quem usa mexe e não tem "
        f"como saber que a mudança valeu"
    )


def test_o_som_nao_segura_o_botao_em_voo(casa: Any,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    import pacotes.a02_controles as a02

    tocados: list[str] = []
    monkeypatch.setattr(
        a02.audio_saida, "tocar_confirmacao",
        lambda sink, **k: tocados.append(sink))
    monkeypatch.setattr(a02, "_sink_para_o_som", lambda uniq, na_mesa: SINK)
    guardadas: list[Any] = []
    monkeypatch.setattr(a02, "_fora_do_voo", guardadas.append)

    _gesto("volume")(
        _ctx(), {"uniq": P1, "volume": "alto-falante", "valor": "42"},
        PonteQueDizDeQuem())

    assert tocados == [], (
        "o som tocou dentro do corpo do gesto — o botão fica em voo e a piscada "
        "verde espera o tocador"
    )
    assert len(guardadas) == 1, (
        "o gesto não passou o som pelo ponto de injeção `_fora_do_voo`"
    )


def test_o_som_que_falha_nao_derruba_o_volume(
    casa: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pacotes.a02_controles as a02

    def explode(_sink: str, **_k: Any) -> Any:
        raise OSError("o tocador sumiu no meio")

    monkeypatch.setattr(a02.audio_saida, "tocar_confirmacao", explode)
    monkeypatch.setattr(a02, "_fora_do_voo", lambda fn: fn())
    monkeypatch.setattr(a02, "_sink_para_o_som", lambda uniq, na_mesa: SINK)

    _gesto("volume")(
        _ctx(), {"uniq": P1, "volume": "alto-falante", "valor": "42"},
        PonteQueDizDeQuem())

    assert _do_controle(CHAVE_P1).get("speaker", {}).get("volume") is not None, (
        "o som que falhou levou a gravação do volume junto"
    )


def test_a_chave_do_usuario_desliga_o_som_e_o_gesto_nao_recusa(
    casa: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pacotes.a02_controles as a02

    passos: list[Any] = []
    monkeypatch.setattr(audio_saida, "_carregar_prefs",
                        lambda: {audio_saida.CHAVE_PREF_SOM: False})
    monkeypatch.setattr(audio_saida, "_rodar_tocador",
                        lambda argv: passos.append(argv) or 0)
    monkeypatch.setattr(audio_saida, "rodar_leitura",
                        lambda argv: passos.append(argv) or "")
    monkeypatch.setattr(a02, "_fora_do_voo", lambda fn: fn())
    monkeypatch.setattr(a02, "_sink_para_o_som", lambda uniq, na_mesa: SINK)

    _gesto("volume")(
        _ctx(), {"uniq": P1, "volume": "alto-falante", "valor": "42"},
        PonteQueDizDeQuem())

    assert passos == [], (
        f"com a chave DESLIGADA o produto foi ao sistema de áudio: "
        f"{passos!r}"
    )
    assert _do_controle(CHAVE_P1).get("speaker", {}).get("volume") is not None, (
        "a chave do som desligada recusou o gesto do volume"
    )


def _seletor_do_piloto(*_a: Any, **_k: Any) -> None:
    return None


class TestAGuardaDaMaquinaDoUsuario:
    def test_sem_a_janela_de_pe_o_som_nao_nasce(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import pacotes.a02_controles as a02
        from pacotes import ponte as _ponte

        assert not _ponte.dentro_da_janela(), (
            "a régua acha que há janela de pé — sem isso a régua não mede nada"
        )
        correu = threading.Event()
        a02._fora_do_voo(correu.set)
        assert not correu.wait(0.3), (
            "o som nasceu SEM janela: numa régua com `pactl` dublado isto chega "
            "ao `paplay` e toca no alto-falante do controle do usuário"
        )

        monkeypatch.setattr(_ponte, "escolher_arquivo", _seletor_do_piloto)
        assert _ponte.dentro_da_janela()
        a02._fora_do_voo(correu.set)
        assert correu.wait(3.0), (
            "com a janela de pé o som deixou de nascer — a guarda passou a "
            "desligar o produto em vez de proteger a máquina de quem usa"
        )

    def test_o_cenario_que_tocava_som_de_verdade(
        self, casa: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:

        def pactl(argv: list[str]) -> str:
            if argv[:2] == ["pactl", "get-default-sink"]:
                return "alsa_output.pci-0000_00_1f.3.analog-stereo\n"
            if argv[:4] == ["pactl", "list", "sinks", "short"]:
                return f"0\t{SINK}\tmodule\ts16le 2ch 48000Hz\tSUSPENDED\n"
            return ""

        tocou: list[Any] = []
        monkeypatch.setattr(audio_saida, "rodar_leitura", pactl)
        monkeypatch.setattr(audio_saida, "_rodar_tocador",
                            lambda argv: tocou.append(argv) or 0)

        _gesto("rota")(_ctx(), {"uniq": P1, "rota": "jogo"}, PonteQueDizDeQuem())
        time.sleep(0.3)

        assert tocou == [], (
            f"a suíte chegou ao tocador de áudio de verdade: {tocou!r}. O sink "
            f"casou pela regra do um-para-um sobre uma lista de mentira, e o "
            f"`paplay` não estava dublado"
        )


def test_o_sink_sai_do_cache_da_camada_1_e_nunca_do_padrao(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    import pacotes.a02_controles as a02

    monkeypatch.setitem(a02._CAMADA_1, P1, type("L", (), {
        "sink_do_controle": SINK})())
    assert a02._sink_para_o_som(P1, (P1,)) == SINK

    a02._CAMADA_1.pop(P1, None)
    monkeypatch.setattr(a02.audio_saida, "sink_do_controle",
                        lambda uniq, mesa: "")
    assert a02._sink_para_o_som(P1, (P1,)) == "", (
        "sem sink conhecido o caminho do som inventou um nome — e um nome "
        "inventado toca no sink PADRÃO do sistema"
    )
