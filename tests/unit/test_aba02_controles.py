from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import re
import runpy
import struct
import threading
import time
from datetime import datetime
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.app import audio_saida
from hefesto_dualsense4unix.integrations import ondas_de_som
from hefesto_dualsense4unix.interface import gerar, mesa_viva, onde, pacotes
from hefesto_dualsense4unix.interface.cartao_do_controle import frase_do_alvo_do_mic
from hefesto_dualsense4unix.interface.pacotes import ALVOS_QUE_O_TRAVESSAO_NAO_ATENDE
from hefesto_dualsense4unix.interface.pacotes import a02_controles as a02
from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13
from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle_tripode as tripode
from hefesto_dualsense4unix.interface.pacotes import ponte as _ponte
from hefesto_dualsense4unix.utils import catalogo_do_tripode, repo_files, ultimos_minutos

RAIZ = pathlib.Path(__file__).resolve().parents[2]
PAGINA = a02.PAGINA
TRANSPORTES = ("usb", "bt")
JOGADORES = (1, 2, 3, 4)
em_todo_controle = pytest.mark.parametrize(
    ("transporte", "jogador"), [(t, j) for t in TRANSPORTES for j in JOGADORES])


def _uniq(jogador: int) -> str:
    return f"aa:bb:cc:00:00:0{jogador}"


def _chave(jogador: int) -> str:
    return _uniq(jogador).replace(":", "")


def _lido(transporte: str = "usb", jogador: int = 1) -> dict[str, Any]:
    return {
        "uniq": _uniq(jogador), "transport": transporte, "battery_pct": 95,
        "player_slot": jogador, "vpad_backend": "uhid",
        "inputs": {
            "buttons": ["cross", "r1"], "l2_raw": 200, "r2_raw": 12,
            "lx": 125, "ly": 121, "rx": 128, "ry": 125,
            "gyro": {"x": -0.24, "y": -412.0, "z": 0.0},
            "accel": {"x": 0.116, "y": 0.948, "z": 0.204},
        },
    }


def _sem_leitura(transporte: str = "bt", jogador: int = 2) -> dict[str, Any]:
    return {"uniq": _uniq(jogador), "transport": transporte, "battery_pct": 15,
            "player_slot": jogador, "vpad_backend": "uhid"}


CABO = _lido()


def test_o_byte_da_rota_que_muda_pede_leitura_nova(monkeypatch: pytest.MonkeyPatch) -> None:
    lidas: list[Any] = []

    def ler(entradas: Any, na_mesa: Any) -> dict[str, Any]:
        lidas.append(entradas)
        return dict(entradas)

    monkeypatch.setattr(a02, "_ler_a_camada_1", ler)
    monkeypatch.setattr(a02, "_ler_o_sono", lambda novo: {})
    monkeypatch.setattr(a02.audio_saida, "regra_nunca_dorme_instalada", lambda: True)
    monkeypatch.setattr(a02.fios, "soltar", lambda nome, fazer: fazer())
    monkeypatch.setattr(a02, "_CAMADA_1_LIDA_DE", [None])
    monkeypatch.setattr(a02, "_CAMADA_1", {})
    mesa = ("p1", "p2")
    a02.reler_o_som_na_proxima_pintura()

    a02._camada_1((("p1", 0), ("p2", 0)), mesa, 7)
    a02._camada_1((("p1", 0), ("p2", 0)), mesa, 7)
    assert len(lidas) == 1

    assert a02._camada_1((("p1", 0), ("p2", 2)), mesa, 7)["p2"] == 2
    assert len(lidas) == 2


GLIFOS = [
    "cross", "circle", "square", "triangle",
    "dpad_up", "dpad_down", "dpad_left", "dpad_right",
    "l1", "r1", "l2", "r2",
    "share", "options", "ps", "touchpad",
]
EIXOS = [
    f"{fam}-{e}{suf}"
    for fam in ("giro", "accel")
    for e in ("x", "y", "z")
    for suf in ("", "-neg", "-pos", "-cor")
]


@em_todo_controle
def test_os_glifos_acendem_os_apertados_e_apagam_o_resto(transporte: str, jogador: int) -> None:
    v = a02.leitura_viva(_lido(transporte, jogador))
    acesos = {n for n in GLIFOS if v[f"glifo-{n}"]}
    assert acesos == {"cross", "r1", "l2"}


def test_o_limiar_de_l2_e_o_do_produto_e_nao_um_maior_que_zero() -> None:
    from hefesto_dualsense4unix.core.ativacao_de_botao import LIMIAR_DO_GATILHO

    entrada = {"inputs": {"buttons": [], "l2_raw": LIMIAR_DO_GATILHO - 1}}
    assert a02.leitura_viva(entrada)["glifo-l2"] == ""
    entrada["inputs"]["l2_raw"] = LIMIAR_DO_GATILHO
    assert a02.leitura_viva(entrada)["glifo-l2"]


def test_o_share_acende_com_o_nome_que_o_daemon_publica() -> None:
    v = a02.leitura_viva({"inputs": {"buttons": ["create"]}})
    assert v["glifo-share"], "o glifo do `share` fica morto sem o remendo do nome"


@em_todo_controle
def test_os_gatilhos_dizem_a_frase_da_gtk_e_a_barra_acompanha(transporte: str, jogador: int) -> None:
    v = a02.leitura_viva(_lido(transporte, jogador))
    assert v["l2-num"] == "200 / 255"
    assert v["r2-num"] == "12 / 255"
    assert v["l2-barra"] == 200 * 100 // 255
    assert v["r2-barra"] == 12 * 100 // 255


def test_os_analogicos_usam_a_frase_do_produto() -> None:
    from hefesto_dualsense4unix.interface.cartao_do_controle import _markup_xy

    v = a02.leitura_viva(CABO)
    assert v["xy-l"] == _markup_xy(125, 121).replace("\n", "<br>")
    assert v["xy-r"] == _markup_xy(128, 125).replace("\n", "<br>")


def test_o_zero_do_analogico_e_o_extremo_e_nao_o_centro() -> None:
    v = a02.leitura_viva({"inputs": {"lx": 0, "ly": 0}})
    assert v["xy-l"].startswith("X:  0"), v["xy-l"]


def test_os_sensores_usam_a_grafia_de_largura_fixa_da_gtk() -> None:
    from hefesto_dualsense4unix.interface.sensores import texto_eixo, texto_eixo_g

    v = a02.leitura_viva(CABO)
    assert v["giro-y"] == texto_eixo(-412.0)
    assert v["accel-y"] == texto_eixo_g(0.948)


def test_a_barra_negativa_cresce_para_a_esquerda_e_a_positiva_para_a_direita() -> None:
    v = a02.leitura_viva(CABO)
    assert float(v["giro-y-neg"]) > 0 and v["giro-y-pos"] == "0"
    assert v["accel-y-neg"] == "0" and float(v["accel-y-pos"]) > 0


def test_a_cor_da_barra_sai_do_dono_e_nao_daqui() -> None:
    v = a02.leitura_viva(CABO)
    assert v["giro-y-cor"] == "var(--red)"
    assert v["accel-y-cor"] == "var(--green)"
    assert v["giro-z-cor"] == mesa_viva._barra_bipolar(0.0, 500.0)["background"]


@em_todo_controle
def test_sem_leitor_tudo_volta_ao_repouso_e_nao_ao_desenho(transporte: str, jogador: int) -> None:
    v = a02.leitura_viva(_sem_leitura(transporte, jogador))
    assert not [n for n in GLIFOS if v[f"glifo-{n}"]], "um glifo ficou aceso sem leitor"
    assert v["l2-num"] == "0 / 255" and v["l2-barra"] == 0
    assert v["r2-num"] == "0 / 255" and v["r2-barra"] == 0
    assert v["xy-l"].endswith("Y:128") and v["xy-r"].endswith("Y:128")
    for campo in EIXOS:
        if campo.endswith(("-neg", "-pos")):
            assert v[campo] == "0", f"{campo} afirma uma barra sem leitura"
        elif not campo.endswith("-cor"):
            assert v[campo] == "—", f"{campo} mostra número sem leitura"


def test_o_sensor_ausente_e_diferente_do_sensor_em_zero() -> None:
    ausente = a02.leitura_viva({"inputs": {"buttons": []}})
    em_zero = a02.leitura_viva({"inputs": {"gyro": {"x": 0.0, "y": 0.0, "z": 0.0}}})
    assert ausente["giro-x"] == "—"
    assert em_zero["giro-x"].strip() == "+0.0"


class _FluxoDeMentira:
    def __init__(self) -> None:
        self._r, self._w = os.pipe()
        self._abertos = [self._r, self._w]
        self.parado = False

    @property
    def fd(self) -> int:
        return self._r

    def vivo(self) -> bool:
        return not self.parado

    def parar(self) -> None:
        self.parado = True
        while self._abertos:
            os.close(self._abertos.pop())

    def fechar_a_escrita(self) -> None:
        self._abertos.remove(self._w)
        os.close(self._w)

    def manda(self, *picos: float) -> None:
        os.write(self._w, b"".join(struct.pack("<f", p) for p in picos))


@pytest.fixture
def medidor() -> Any:
    fluxos: dict[str, _FluxoDeMentira] = {}
    relogio = [1000.0]

    def abrir(no: str, uniq: str) -> _FluxoDeMentira:
        fluxos[no] = _FluxoDeMentira()
        return fluxos[no]

    m = ondas_de_som.OndasDeSom(
        abrir=abrir, agora=lambda: relogio[0], automatico=False
    )
    ondas_de_som.ligar(True)
    try:
        yield m, fluxos, relogio
    finally:
        m.parar()
        ondas_de_som.ligar(False)


def test_o_medidor_traduz_o_pico_em_altura(medidor: Any) -> None:
    m, fluxos, _ = medidor
    m.seguir({"no": "uniq"})
    m.bombear(timeout_s=0)
    fluxos["no"].manda(*([0.0] * 14))
    m.bombear(timeout_s=0.2)
    silencio = m.alturas("no")
    assert silencio == tuple([ondas_de_som.PISO_PCT] * 14), silencio

    fluxos["no"].manda(*([1.0] * 14))
    m.bombear(timeout_s=0.2)
    cheio = m.alturas("no")
    assert cheio == tuple([100] * 14), cheio

    fluxos["no"].manda(*([0.0164] * 14))
    m.bombear(timeout_s=0.2)
    meio = m.alturas("no")
    assert meio is not None
    assert 40 <= meio[0] <= 60, meio


def test_o_medidor_desligado_nao_abre_nada() -> None:
    abriu: list[str] = []

    def abrir(no: str, uniq: str) -> None:
        abriu.append(no)
        return None

    ondas_de_som.ligar(False)
    m = ondas_de_som.OndasDeSom(abrir=abrir, automatico=False)
    m.seguir({"no": "uniq"})
    m.bombear(timeout_s=0)
    assert abriu == [], abriu
    assert m.alturas("no") is None


def test_sem_leitura_nunca_vira_silencio(medidor: Any) -> None:
    m, fluxos, relogio = medidor
    m.seguir({"no": "uniq"})
    m.bombear(timeout_s=0)
    assert m.alturas("no") is None, "fluxo recém-aberto ainda não mediu nada"

    fluxos["no"].manda(*([0.3] * 14))
    m.bombear(timeout_s=0.2)
    assert m.alturas("no") is not None

    relogio[0] += ondas_de_som.MUDEZ_S + 1.0
    assert m.alturas("no") is None


def test_o_que_sai_da_lista_e_fechado(medidor: Any) -> None:
    m, fluxos, _ = medidor
    m.seguir({"a": "u", "b": "u"})
    m.bombear(timeout_s=0)
    assert not fluxos["a"].parado and not fluxos["b"].parado
    m.seguir({"a": "u"})
    m.bombear(timeout_s=0)
    assert fluxos["b"].parado, "o nó que saiu da lista continuou aberto"
    assert not fluxos["a"].parado


def test_o_leitor_que_morre_com_o_no_reabre_no_mesmo_no(medidor: Any) -> None:
    m, fluxos, relogio = medidor
    m.seguir({"hefesto_mic_aparelho01": "u"})
    m.bombear(timeout_s=0)
    primeiro = fluxos["hefesto_mic_aparelho01"]
    primeiro.fechar_a_escrita()
    m.bombear(timeout_s=0.2)
    m.bombear(timeout_s=0)
    assert m.alturas("hefesto_mic_aparelho01") is None
    assert fluxos["hefesto_mic_aparelho01"] is primeiro, "reabriu sem esperar"
    relogio[0] += ondas_de_som._ESPERA_APOS_MORTE_S + 0.1
    m.bombear(timeout_s=0)
    novo = fluxos["hefesto_mic_aparelho01"]
    assert novo is not primeiro and not novo.parado
    novo.manda(*([1.0] * 14))
    m.bombear(timeout_s=0.2)
    assert m.alturas("hefesto_mic_aparelho01") == tuple([100] * 14)


def _publicado() -> str:
    return onde.pagina(PAGINA, publicado=True).read_text(encoding="utf-8")


def test_cada_barrinha_tem_endereco_e_o_alvo_altura() -> None:
    doc = _publicado()
    for lado in (a02.LADO_MIC, a02.LADO_ALTO):
        for i in range(ondas_de_som.BARRAS):
            alvo = f'data-campo="{lado}-onda-{i}" data-hef-alvo="altura"'
            assert alvo in doc, f"a página publicada não tem {alvo}"
        assert f'data-campo="{lado}-onda-lida"' in doc


def test_o_selo_da_leitura_acende_a_classe_sem_leitura() -> None:
    doc = _publicado()
    assert 'data-hef-classe="sem-leitura"' in doc
    assert 'data-hef-quando="nao"' in doc
    assert re.search(r"\.onda\.sem-leitura i\{[^}]*height:16% !important", doc), (
        "a folha não achata a onda sem leitura"
    )


def test_o_lugar_vazio_nao_mostra_onda_do_desenho() -> None:
    doc = _publicado()
    assert re.search(
        r'\.ctl\[data-conectado="nao"\] \.onda i\{[^}]*height:16% !important', doc
    ), "o lugar vazio continua com a onda do desenho"


def test_a_dica_do_cartao_segue_quem_esta_no_lugar(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a02, "_ENDERECOS", None)
    ctl = [{"uniq": _uniq(n), "transport": via} for n, via in enumerate(("usb", "bt", "usb", "bt"), 1)]
    ctx = pacotes.Contexto(state={}, estados={}, externos=[], conectados=ctl,
                           mesa=[{"uniq": c["uniq"], "jogador": n, "pref": f"p{n}"} for n, c in enumerate(ctl, 1)])
    lido = a02.pacote(ctx)
    assert [c["card-abre"] for c in lido["cards"].values()] == [a02.ABRE_O_CARD] * 4
    assert lido[pacotes.LUGAR_VAZIO]["card-abre"] == a02.LUGAR_VAZIO_AQUI
    rotulos = re.findall(r'<label class="faixa" for="c-p\d" ([^>]*)>', _publicado())
    assert len(rotulos) == 4
    assert all('data-campo="card-abre" data-hef-alvo="atributo" data-hef-atributo="data-dica"' in r for r in rotulos)


def test_altura_esta_entre_os_alvos_que_o_travessao_nao_atende() -> None:
    assert "altura" in ALVOS_QUE_O_TRAVESSAO_NAO_ATENDE


def test_sem_leitura_emite_o_piso_e_nunca_o_vazio() -> None:
    campos = a02.campos_da_onda(a02.LADO_MIC, None)
    assert campos["mic-onda-lida"] == "nao"
    for i in range(ondas_de_som.BARRAS):
        valor = campos[f"mic-onda-{i}"]
        assert valor == ondas_de_som.PISO_PCT, (
            f"mic-onda-{i} saiu {valor!r} — o vazio vira '—%', que o CSSOM "
            "descarta, e a altura do DESENHO fica no atributo"
        )


def test_com_leitura_o_selo_diz_sim_e_as_alturas_passam() -> None:
    lidas = tuple(range(16, 16 + ondas_de_som.BARRAS))
    campos = a02.campos_da_onda(a02.LADO_ALTO, lidas)
    assert campos["alto-onda-lida"] == "sim"
    assert tuple(campos[f"alto-onda-{i}"] for i in range(len(lidas))) == lidas


def test_o_alto_falante_mudo_achata_a_onda_sem_apagar_a_leitura() -> None:
    lidas = tuple([90] * ondas_de_som.BARRAS)
    campos = a02.campos_da_onda(a02.LADO_ALTO, lidas, mudo=True)
    assert campos["alto-onda-lida"] == "sim"
    assert all(
        campos[f"alto-onda-{i}"] == ondas_de_som.PISO_PCT
        for i in range(ondas_de_som.BARRAS)
    ), campos


def test_o_no_de_saida_e_o_monitor_do_sink_do_controle(monkeypatch: Any) -> None:
    class _Lida:
        sink_do_controle = "alsa_output.um_sink"

    monkeypatch.setitem(a02._CAMADA_1, "uniq", _Lida())
    assert a02.no_do_alto_falante("uniq") == "alsa_output.um_sink.monitor"
    assert a02.no_do_alto_falante("outro") == "", "sem camada 1 lida, não se sabe"


def test_o_no_de_entrada_vem_do_daemon_e_nao_e_inventado() -> None:
    com = {"audio": {"canal_fonte": "alsa_input.um_mic"}}
    assert a02.no_do_microfone(com) == "alsa_input.um_mic"
    assert a02.no_do_microfone({"audio": {}}) == ""
    assert a02.no_do_microfone({}) == ""


def test_o_gerador_sem_lado_continua_sem_endereco() -> None:
    caminho = RAIZ / "src/hefesto_dualsense4unix/interface/aba02.py"
    spec = importlib.util.spec_from_file_location("_aba02_para_o_teste", caminho)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert "data-campo" not in mod.onda([50, 60])
    assert 'data-campo="mic-onda-0"' in mod.onda([50, 60], lado="mic")


P1 = _uniq(1)
CHAVE_P1 = _chave(1)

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

def _dele(uniq: str = P1, transporte: str = "usb") -> dict[str, Any]:
    return {"uniq": uniq, "transport": transporte, "connected": True, "inputs": {},
            "audio": {"mic_mudo": False},
            "speaker": {"volume": 100, "muted": False, "rota": 2}}


def _ctx(*entradas: dict[str, Any]) -> Any:
    return pacotes.Contexto(state={"active_profile": NOME}, mesa=[],
                            conectados=list(entradas) or [_dele()], estados={})


def _gesto(nome: str) -> Any:
    if nome == "mudo":
        return a02.mudo
    fn = pacotes.gesto_da_pagina("01-jogar.html", nome)
    assert fn is not None, f"01-jogar.html:{nome} não tem dono"
    return fn


@em_todo_controle
def test_o_mudo_confessa_quando_o_alvo_nao_foi_honrado(
    casa: Any, transporte: str, jogador: int
) -> None:
    antes = _bytes_do_perfil()
    p = PonteQueDizDeQuem({"status": "ok", "por_uniq": False})
    uniq = _uniq(jogador)

    with pytest.raises(RuntimeError) as erro:
        _gesto("mudo")(_ctx(_dele(uniq, transporte)), {"uniq": uniq, "mudo": "microfone"}, p)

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
@em_todo_controle
def test_os_tres_gestos_do_alto_falante_confirmam_com_som(
    casa: Any, som: list[tuple[str, Any]], gesto: str, clique: dict[str, Any],
    transporte: str, jogador: int,
) -> None:
    uniq = _uniq(jogador)
    _gesto(gesto)(_ctx(_dele(uniq, transporte)), {"uniq": uniq, **clique}, PonteQueDizDeQuem())

    assert som == [(SINK, None)], (
        f"o gesto {gesto!r} não confirmou com som: {som!r}. O registrador de "
        f"volume não tem leitura de volta hoje — sem o som quem usa mexe e não tem "
        f"como saber que a mudança valeu"
    )


@em_todo_controle
def test_o_volume_padrao_tira_o_mudo_do_controle_e_do_perfil(
    casa: Any, som: list[tuple[str, Any]], transporte: str, jogador: int,
) -> None:
    uniq = _uniq(jogador)
    ctx = _ctx(_dele(uniq, transporte))
    a02._lembrar_do_som(ctx, uniq, speaker={"volume": 102, "muted": True})
    ponte = PonteQueDizDeQuem()
    _gesto("volume-padrao")(ctx, {"uniq": uniq}, ponte)

    assert [k.get("muted") for n, k in ponte.chamadas if n == "speaker_set"] == [False]
    assert _do_controle(a02.norm_mac(uniq))["speaker"]["muted"] is False, (
        "o som voltou no controle e o perfil seguiu mudo: a próxima aplicação cala de novo")


def test_o_som_nao_segura_o_botao_em_voo(casa: Any,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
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


def _telas_do_desenho() -> Any:
    spec = importlib.util.spec_from_file_location("_telas_para_o_teste", RAIZ / "scripts" / "design_telas.py")
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


TELAS = _telas_do_desenho()


def navegador_das_telas() -> pathlib.Path:
    return pathlib.Path(TELAS._navegador() or RAIZ / "sem-navegador")


CHROME = navegador_das_telas()
SEM_NAVEGADOR = f"nenhum destes navegadores: {', '.join(TELAS.NAVEGADORES)}"


def test_as_reguas_de_tela_acham_o_navegador_de_outro_nome(tmp_path, monkeypatch) -> None:
    chromium = tmp_path / "chromium"
    chromium.touch(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert runpy.run_path(__file__)["CHROME"] == chromium
    chromium.unlink()
    assert not runpy.run_path(__file__)["CHROME"].exists()


def test_nenhum_teste_escreve_o_caminho_de_um_navegador() -> None:
    fixo = re.compile(rf"""["']/[^"'\s]*/(?:{'|'.join(TELAS.NAVEGADORES)})["']""")
    com = {a.name for a in (RAIZ / "tests" / "unit").glob("*.py") if fixo.search(a.read_text(encoding="utf-8"))}
    assert not com, f"caminho fixo de navegador em {sorted(com)}: leia de navegador_das_telas()"


def _desenho_do_glifo(nome: str) -> list[str]:
    from hefesto_dualsense4unix.utils.repo_files import encontrar_glifo

    arquivo = encontrar_glifo(f"{nome}.svg")
    assert arquivo is not None, f"o glifo {nome}.svg sumiu de assets/glyphs"
    return re.findall(r'\sd="([^"]+)"', arquivo.read_text(encoding="utf-8"))


def _bootstrap_do_piloto() -> str:
    import ast

    fonte = (RAIZ / "src/hefesto_dualsense4unix/interface/hefesto_vivo.py").read_text(encoding="utf-8")
    for no in ast.parse(fonte).body:
        if isinstance(no, ast.Assign) and any(getattr(a, "id", "") == "BOOTSTRAP" for a in no.targets):
            return str(ast.literal_eval(no.value))
    raise AssertionError("o piloto perdeu o BOOTSTRAP")


def _cartoes(doc: str) -> list[str]:
    return re.split(r'<div class="ctl card[^"]*" data-controle="', doc)[1:]


def _elementos(trecho: str, tag: str) -> list[str]:
    return re.findall(rf"<{tag}\b[^>]*/>", trecho)


def test_o_touchpad_a_luz_e_o_led_moram_numa_caixa_so_e_num_svg_so_com_os_glifos_da_casa() -> None:
    from hefesto_dualsense4unix.interface import aba02

    doc = _publicado()
    cartoes = _cartoes(doc)
    contorno, *laterais = _desenho_do_glifo("lightbar")
    assert cartoes and len(laterais) == 2
    for cartao in cartoes:
        coluna = cartao.split('<div class="card-corpo">', 1)[1].split('<div class="moldura">', 1)[0]
        assert coluna.count('class="moldura') == 1 and 'class="moldura touchp"' in coluna, (
            "o touchpad, a barra de luz e o LED do jogador voltaram a ser caixas separadas")
        assert 'class="moldura luz"' not in cartao and 'class="moldura led"' not in cartao
        titulo = coluna.split('<div class="rot rot-linha">', 1)[1].split("</div>", 1)[0]
        assert titulo.startswith("Touchpad") and 'data-gesto="touchpad"' in titulo
        assert 'data-campo="luz-hex"' not in cartao and not re.search(r">[^<]*#[0-9a-fA-F]{6}\b", coluna), (
            "o código da cor da luz voltou ao cartão do touchpad")
        abre_o_desenho = re.search(r'<div class="desenho"[^>]*>', coluna).group(0)
        assert 'data-campo="luz-porque"' in abre_o_desenho and 'data-hef-atributo="data-dica"' in abre_o_desenho, (
            f"o desenho não explica quem manda na luz: {abre_o_desenho}")
        desenho = coluna.split(abre_o_desenho, 1)[1]
        svg = desenho.split("<svg", 1)[1].split("</svg>", 1)[0]
        assert coluna.count("<svg") == 1, "o desenho do touchpad, da barra e do LED não é um SVG só"
        barra = svg.split('class="barra-luz"', 1)[1].split("</g>", 1)[0]
        led = svg.split('class="luzinhas"', 1)[1].split("</g>", 1)[0]
        pontos = svg.split('class="pontos-do-toque"', 1)[1].split("</g>", 1)[0]
        assert 'data-campo="luz-cor" data-hef-alvo="cor"' in barra and all(d in barra for d in laterais), (
            "as laterais da barra de luz saíram do lightbar.svg da casa ou da cor da barra")
        assert contorno in svg and (contorno in barra) == aba02.A_BARRA_ACENDE_O_CONTORNO, (
            "o contorno do lightbar.svg não está onde a escolha A_BARRA_ACENDE_O_CONTORNO manda")
        assert re.findall(r'<circle data-regiao="([a-z]+)"', pontos) == ["esquerda", "meio", "direita"]
        assert len(_elementos(led, "rect")) == 5 and 'data-campo="lampadas" data-hef-alvo="html"' in led
        assert not _elementos(barra, "rect") and not _elementos(led, "path"), (
            "o LED do jogador e a barra de luz se misturaram no desenho")
        assert svg.index('class="barra-luz"') < svg.index('class="luzinhas"')
        for lado, glifo in (("l", "stick_l"), ("r", "stick_r")):
            rot = a02.ROTULO_DO_CLIQUE[lado]
            marca = (f'data-campo="{rot.lower()}" data-hef-alvo="classe" '
                     f'data-hef-quando="{a02.CLICADO % rot}"')
            assert marca in cartao, f"o {rot} não acende pelo clique que a carga manda"
            trecho = cartao.split(marca, 1)[1].split("</svg>", 1)[0]
            assert all(d in trecho for d in _desenho_do_glifo(glifo)), f"o {rot} não usa o {glifo}.svg"
        assert 'class="rotl"' not in cartao and "<i class=\"on\"></i>" not in cartao


LARGURAS_DA_JANELA = (1212, 1280, 1920)


@pytest.mark.skipif(not CHROME.exists(), reason=SEM_NAVEGADOR)
def test_o_touchpad_o_l3_e_o_r3_acendem_so_com_o_estado_vivo() -> None:
    from playwright.sync_api import sync_playwright

    from hefesto_dualsense4unix.interface import aba02
    from hefesto_dualsense4unix.interface.monta import PADRAO_JOGADOR, lampadas_do_jogador

    ler = """() => {
      const c = document.querySelector('.ctl.card[data-controle="p1"]');
      const cor = el => getComputedStyle(el).fill;
      const caixa = el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
      const leds = [...c.querySelectorAll('.luzinhas rect')];
      const tp = c.querySelector('.moldura.touchp');
      const s = getComputedStyle(tp);
      const botao = tp.querySelector('.todo-sw-toque');
      const estava = botao.classList.contains('off');
      const botoes = [false, true].map(off => { botao.classList.toggle('off', off); return caixa(botao); });
      botao.classList.toggle('off', estava);
      return {
        cartao: caixa(tp), botoes, texto: tp.innerText, dica: tp.querySelector('.desenho').dataset.dica,
        pontos: [...c.querySelectorAll('.desenho circle[data-regiao]')].map(cor),
        l3: c.querySelector('[data-campo="l3"]').classList.contains('on'),
        r3: c.querySelector('[data-campo="r3"]').classList.contains('on'),
        corL3: getComputedStyle(c.querySelector('[data-campo="l3"]')).color,
        laterais: [...c.querySelectorAll('.barra-luz path')].map(cor),
        contorno: cor(c.querySelector('.desenho path')),
        leds: leds.map(r => r.classList.contains('on') ? '1' : '0').join(''),
        led_tinta: leds.map(cor),
        unico: caixa(c.querySelector('.unico')), desenho: caixa(c.querySelector('.desenho')),
        largura: tp.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight),
        rola: document.querySelector('.quadro-corpo').scrollHeight > document.querySelector('.quadro-corpo').clientHeight,
      };
    }"""
    cor_da_barra = "#f1a33c"
    quem_manda = a02.luz_porque(a02.ROTULO_DA_LUZ_APAGADA, None)
    pintado = {}
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        for largura in LARGURAS_DA_JANELA:
            pg = nav.new_page(viewport={"width": largura, "height": 900})
            pg.goto(onde.pagina(PAGINA, publicado=True).as_uri())
            pg.evaluate(_bootstrap_do_piloto())
            apagado = {"touch-regiao": "", "l3": a02.ROTULO_DO_CLIQUE["l"], "r3": a02.ROTULO_DO_CLIQUE["r"]}
            pg.evaluate("p => window.__hef.pintar({colunas: {p1: p}})", apagado)
            antes = pg.evaluate(ler)
            pg.evaluate("p => window.__hef.pintar({colunas: {p1: p}})", {
                "touch-regiao": "meio", "l3": a02.CLICADO % a02.ROTULO_DO_CLIQUE["l"],
                "r3": a02.ROTULO_DO_CLIQUE["r"], "luz-cor": cor_da_barra, "lampadas": lampadas_do_jogador(3),
                "luz-porque": quem_manda})
            pintado[largura] = pg.evaluate(ler)
            pg.close()
        nav.close()
    depois = pintado[LARGURAS_DA_JANELA[0]]
    assert not antes["l3"] and not antes["r3"] and len(set(antes["pontos"])) == 1, (
        f"uma peça aparece acesa sem ser apertada: {antes}")
    assert depois["l3"] and not depois["r3"], depois
    assert depois["corL3"] != antes["corL3"], "o L3 apertado não muda de cor"
    esq, meio, dire = depois["pontos"]
    assert meio != esq and esq == dire == antes["pontos"][0], (
        f"o dedo no meio não acende só o ponto do meio: {depois['pontos']}")
    barra = "rgb(241, 163, 60)"
    assert depois["laterais"] == [barra, barra], f"as laterais não seguem a cor da barra: {depois['laterais']}"
    assert (depois["contorno"] == barra) == aba02.A_BARRA_ACENDE_O_CONTORNO, (
        f"o contorno não segue a escolha A_BARRA_ACENDE_O_CONTORNO: {depois['contorno']}")
    assert depois["leds"] == "".join("1" if n in PADRAO_JOGADOR[3] else "0" for n in "12345"), (
        f"o LED do jogador não acende o jogador 3 pelo estado vivo: {depois['leds']}")
    assert barra not in depois["led_tinta"], f"o LED do jogador pinta com a cor da barra: {depois['led_tinta']}"
    assert len(set(depois["led_tinta"])) == 2, f"o LED aceso e o apagado têm a mesma tinta: {depois['led_tinta']}"
    for largura, lido in pintado.items():
        u, d = lido["unico"], lido["desenho"]
        altura_de_antes = int(lido["largura"] * 9 / 16) + aba02.ALTURA_DA_LUZ_E_DO_LED_DE_ANTES
        assert u[3] - u[1] >= altura_de_antes - 1 and (
            largura != max(LARGURAS_DA_JANELA) or u[3] - u[1] <= altura_de_antes + 1), (
            f"em {largura} px a caixa tem {u[3] - u[1]:.0f} px e as três de antes somavam {altura_de_antes}")
        assert u[0] - 0.5 <= d[0] and d[2] <= u[2] + 0.5 and u[1] - 0.5 <= d[1] and d[3] <= u[3] + 0.5, (
            f"em {largura} px o desenho sai da caixa: {d} em {u}")
        assert abs((d[2] - d[0]) - (u[2] - u[0])) <= 1 or abs((d[3] - d[1]) - (u[3] - u[1])) <= 1, (
            f"em {largura} px o desenho não cresce até a caixa: {d} em {u}")
        assert not lido["rola"], f"em {largura} px a aba rola"
        c = lido["cartao"]
        for estado, b in zip(("Ligado", "Desligado"), lido["botoes"], strict=True):
            assert c[0] <= b[0] and b[2] <= c[2] and c[1] <= b[1] and b[3] <= d[1], (
                f"em {largura} px o botão do touchpad em {estado} sai do cartão: {b} em {c}")
        assert "#" not in lido["texto"] and lido["dica"] == quem_manda, (
            f"em {largura} px o cartão mostra o código da cor ou o desenho não diz quem manda na luz: {lido}")


@pytest.mark.skipif(not CHROME.exists(), reason=SEM_NAVEGADOR)
def test_o_card_aberto_tem_na_vista_do_desenho_a_altura_da_conta_do_molde() -> None:
    from playwright.sync_api import sync_playwright

    from hefesto_dualsense4unix.interface import aba02
    from hefesto_dualsense4unix.interface.folha_da_casa import VISTA_DO_DESENHO

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        pg = nav.new_page(viewport=dict(zip(("width", "height"), VISTA_DO_DESENHO, strict=True)))
        pg.goto(onde.pagina(PAGINA, publicado=True).as_uri())
        altura = pg.evaluate("() => document.querySelector('.ctl.card[data-controle=\"p1\"]').getBoundingClientRect().height")
        nav.close()
    assert abs(altura - aba02.ALTURA_DO_CARD) <= 1, (
        f"o card mede {altura:.0f} px na vista do desenho e a conta do molde parte de {aba02.ALTURA_DO_CARD}")


def test_o_microfone_e_o_alto_falante_usam_os_glifos_da_casa() -> None:
    doc = _publicado()
    for cartao in _cartoes(doc):
        for classe, glifo in (("mic-glifo", "mic"), ("mudo-i", "mic")):
            assert f'class="{classe}' in cartao
            trecho = cartao.split(f'class="{classe}', 1)[1].split("</svg>", 1)[0]
            assert all(d in trecho for d in _desenho_do_glifo(glifo)), (
                f"o {classe!r} não usa o {glifo}.svg da casa")
    from hefesto_dualsense4unix.interface import aba02

    alto = _desenho_do_glifo("alto-falante")
    assert all(d in aba02.ALTO_SVG for d in alto) and all(d in doc for d in alto), (
        "o alto-falante não usa o alto-falante.svg da casa")
    assert "🎙" not in doc, "o emoji do microfone voltou no lugar do glifo"


MIC_DO_P1 = (("08-conexoes.html", "custo-mic", {"alvo": _uniq(1)}),
             ("01-jogar.html", "volume", {"uniq": _uniq(1), "volume": "microfone", "valor": "40"}),
             ("01-jogar.html", "mic-retorno", {"uniq": _uniq(1)}))


@pytest.mark.parametrize("preso", MIC_DO_P1, ids=lambda g: g[1])
def test_o_microfone_preso_nao_segura_o_resto_e_guarda_a_ordem_dele(preso):
    solta, ordem = threading.Event(), []
    fios = [pacotes.despachar(*preso, lambda: solta.wait(20) and ordem.append("preso"))]
    fios += [pacotes.despachar(*g, lambda n=g[1]: ordem.append(n)) for g in MIC_DO_P1]
    try:
        for pagina, nome, o in (
                ("01-jogar.html", "volume", {"uniq": _uniq(1), "volume": "alto-falante", "valor": "40"}),
                ("05-vibracao.html", "lado", {"uniq": _uniq(1), "lado": "e"}),
                ("08-conexoes.html", "custo-mic", {"alvo": _uniq(2)}),
                ("06-navegacao.html", "vel-cursor", {})):
            fio = pacotes.despachar(pagina, nome, o, lambda: None)
            fio.join(5)
            assert not fio.is_alive(), f"{nome} esperou atrás de {preso[1]}"
        assert ordem == []
    finally:
        solta.set()
    for fio in fios:
        fio.join(5)
    assert ordem == ["preso", *(g[1] for g in MIC_DO_P1)]


def test_o_volume_do_microfone_fala_com_o_controle_ja_e_grava_na_vez_de_quem_grava(monkeypatch):
    solta, feito = threading.Event(), []
    monkeypatch.setattr(a02, "_lembrar_do_som", lambda *_a, **k: feito.append(k["mic"]))
    ponte = SimpleNamespace(mic_volume_set_detalhado=lambda v, uniq: feito.append(v) or {
        "status": "ok"})
    pagina, nome, o = MIC_DO_P1[1]
    acao = pacotes.gesto_da_pagina(pagina, nome)
    na_frente = pacotes.na_fila([pacotes.FILA_DE_QUEM_GRAVA], lambda: solta.wait(20))
    ctx_vazio = pacotes.Contexto(state={}, mesa=[], conectados=[], estados={}, externos=[])
    fio = pacotes.despachar(pagina, nome, o, lambda: acao(ctx_vazio, o, ponte))
    fio.join(0.5)
    assert (feito, fio.is_alive()) == ([40], True)
    solta.set()
    na_frente.join(5)
    fio.join(5)
    assert feito == [40, {"volume": 40}]


def test_fechar_a_janela_espera_o_volume_do_microfone_se_gravar_e_nao_passa_do_prazo():
    solta, feito = threading.Event(), []
    fio = pacotes.despachar(*MIC_DO_P1[1], lambda: solta.wait(20) and feito.append("gravou"))
    comeco = time.monotonic()
    pacotes.largar_o_que_as_abas_seguram(None, esperar_s=0.2)
    assert (feito, fio.is_alive()) == ([], True) and 0.2 <= time.monotonic() - comeco < 5
    threading.Timer(0.2, solta.set).start()
    pacotes.largar_o_que_as_abas_seguram(None, esperar_s=10)
    assert feito == ["gravou"]
    fio.join(5)


def _fios(estados: str, *modos: str, fios: tuple[str, ...] = ("cabo", "radio")) -> str:
    pares = [f"{m}/{f}" for m in modos or ("",) for f in fios]
    return " ".join(f"{p}={('Falta', 'Pronto', 'Fiel')[int(e)]}" for p, e in zip(pares, estados, strict=True))


OS_MODOS = ("dualsense", "xbox", "navegacao")
DO_CATALOGO = [
    ("luz.cor", "recurso", "Falta", "Luz", "Barra de luz", _fios("110000", *OS_MODOS), "um dois"),
    ("luz.udev", "recurso", "Pronto", "Luz", "Luzes do sistema", _fios("111", *OS_MODOS, fios=("radio",)), "um"),
    ("modo.xbox", "modo", "Fiel", "Modos", "Xbox", _fios("22"), ""),
    ("ipc.led.set", "ipc", "Falta", "Serviço", "led.set", "", ""),
    *((f"tela.x.peca-{n}", "tela", "Falta", "Janela", f"peca-{n}", "", "") for n in range(25)),
]


@pytest.fixture
def no_tripode(tmp_path, monkeypatch):
    def por(linhas):
        arquivo = tmp_path / catalogo_do_tripode.MAPA
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text("chave,classe,estado,grupo,rotulo,quadro,cenarios,pares,modos,transportes,falta,conferida\n"
                           + "".join(",".join(x) + ",,,,,\n" for x in linhas), encoding="utf-8")

    monkeypatch.setattr(repo_files, "bases_de_instalacao", lambda: (tmp_path,))
    por(DO_CATALOGO)
    monkeypatch.setattr(tripode, "caminho_do_registro", lambda: tmp_path / "registro.log")
    vars(tripode._VISTA).update(vars(tripode.Vista()))
    vars(tripode._CORRIDA).update(vars(tripode.Corrida()))
    tripode._FICHAS.clear()
    a13._ao_abrir()
    yield por
    vars(tripode._VISTA).update(vars(tripode.Vista()))
    a13._ao_abrir()


def _no_mapa(gesto: str = "", linha: str = "", mesa: tuple[dict[str, Any], ...] = ()) -> dict[str, str]:
    ctx = pacotes.Contexto(state={}, mesa=list(mesa), conectados=[], estados={}, externos=[])
    if gesto:
        feito = pacotes.gesto_da_pagina(a13.PAGINA, gesto)(ctx, {"linha": linha}, None)["mesa"]
        assert feito.items() <= pacotes.pacote_da_pagina(a13.PAGINA, ctx)["mesa"].items()
    return pacotes.pacote_da_pagina(a13.PAGINA, ctx)["mesa"]


def _os_nomes(mesa: dict[str, str]) -> list[str]:
    return re.findall(r'class="b2-nm"[^>]*>([^<]+)<', mesa["tripode-esq"] + mesa["tripode-dir"])


def _dito(mesa: dict[str, str], campo: str = "tripode-baixo") -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", mesa[campo]).split())


def test_o_tripode_junta_o_catalogo_inteiro_nos_vinte_e_dois_grupos():
    a13._ao_abrir()
    mesa, catalogo = _no_mapa(), catalogo_do_tripode.ler_o_catalogo()
    assert _os_nomes(mesa) == list(tripode.GRUPOS) and len(tripode.GRUPOS) == 22
    assert set(catalogo.por_grupo) == set(tripode.GRUPOS)
    assert sum(c.total for c in catalogo.conta_do_grupo.values()) == len(catalogo.chaves)
    ditos = [int(n) for n in re.findall(r"\d+", _dito(mesa, "tripode-legenda"))]
    assert sum(ditos) == len(catalogo.chaves) and _dito(mesa).startswith(f"No catálogo {sum(ditos)} itens")
    faltam = re.findall(r'class="tp-num">(\d+)<', mesa["tripode-esq"] + mesa["tripode-dir"])
    assert sum(map(int, faltam)) == ditos[2]


def test_tocar_no_grupo_mostra_os_itens_dele_e_a_segunda_pagina_nao_repete_a_primeira(no_tripode):
    assert _dito(_no_mapa()) == "No catálogo 29 itens 1 já começado"
    assert _dito(_no_mapa(), "tripode-legenda") == "Fiel 1 Pronto 1 Falta 27"
    luz = _no_mapa("tripode-grupo", "Luz")
    assert _os_nomes(luz) == ["Barra de luz", "Luzes do sistema"] and _dito(luz) == "Luz 1 em Falta 1 já começado"
    assert "tripode-pagina" not in luz["tripode-dir"]
    uma = _no_mapa("tripode-grupo", "Janela")
    outra = _no_mapa("tripode-pagina", re.findall(r'data-linha="(\d)" aria-label="Próxima', uma["tripode-dir"])[0])
    assert (len(_os_nomes(uma)), len(_os_nomes(outra))) == (22, 3) and not set(_os_nomes(uma)) & set(_os_nomes(outra))
    assert ("1 de 2" in uma["tripode-dir"], "2 de 2" in outra["tripode-dir"]) == (True, True)
    assert outra["tripode-esq"].count('translate="no"') == 3 and "translate" not in luz["tripode-esq"]
    assert len(_os_nomes(_no_mapa("tripode-grupo"))) == 22


@pytest.mark.parametrize(("grupo", "chave", "casas", "dito"), [
    ("Luz", "luz.cor", 6, "Barra de luz Pronto em 2 de 6 2 cenários DualSense Xbox Navegação USB Pronto Falta Falta BT Pronto Falta Falta"),
    ("Luz", "luz.udev", 3, "Luzes do sistema Pronto em 3 de 3 1 cenário DualSense Xbox Navegação BT Pronto Pronto Pronto"),
    ("Modos", "modo.xbox", 2, "Xbox Pronto em 2 de 2 0 cenário USB Fiel BT Fiel"),
    ("Serviço", "ipc.led.set", 0, "led.set Falta 0 cenário")])
def test_a_linha_abre_o_quadro_com_as_casas_que_a_chave_tem(no_tripode, grupo, chave, casas, dito):
    _no_mapa("tripode-grupo", grupo)
    aberto = _no_mapa("tripode-item", chave)
    assert aberto["tripode-baixo"].count("tp-est") == casas and _dito(aberto) == dito
    assert (aberto["tripode-esq"] + aberto["tripode-dir"]).count('data-estado="on"') == 1
    assert "tp-quadro" not in _no_mapa("tripode-item", chave)["tripode-baixo"]


def test_trocar_de_face_guarda_a_edicao_e_abrir_a_pagina_volta_ao_mapa(no_tripode):
    a13._estado()["edicoes"]["cross"] = ("acao", "KEY_ESC")
    assert _no_mapa("tripode-face", "tripode")["tripode-face"] == "tripode"
    mesa = _no_mapa("tripode-face", "mapa")
    assert (mesa["tripode-face"], mesa["atual-cross"]) == ("mapa", "acao:KEY_ESC")
    _no_mapa("tripode-face", "tripode")
    pacotes.a_aba_abriu(a13.PAGINA)
    assert _no_mapa()["tripode-face"] == "mapa"
    for gesto in ("tripode-face", "tripode-grupo"):
        with pytest.raises(ValueError, match="não conheço"):
            _no_mapa(gesto, "outra")


def test_o_catalogo_se_rele_quando_muda_e_sem_ele_os_grupos_saem_sem_conta(no_tripode, tmp_path):
    antes = catalogo_do_tripode.catalogo_em_dia()
    assert catalogo_do_tripode.catalogo_em_dia() is antes
    no_tripode(DO_CATALOGO[:3])
    os.utime(tmp_path / catalogo_do_tripode.MAPA, ns=(1, 1))
    assert _dito(_no_mapa()) == "No catálogo 3 itens 1 já começado"
    (tmp_path / catalogo_do_tripode.MAPA).unlink()
    mesa = _no_mapa()
    assert _os_nomes(mesa) == list(tripode.GRUPOS) and mesa["tripode-baixo"] == ""
    assert _dito(mesa, "tripode-legenda") == "Fiel Pronto Falta"
    assert not re.search(r"data-gesto|width:|\d+<", mesa["tripode-esq"] + mesa["tripode-dir"])


def test_o_tripode_esconde_o_que_e_do_mapa_e_todo_nome_cabe_na_menor_janela(monkeypatch):
    from tests.unit.test_aba03_gatilhos import O_QUE_NAO_CABE, _na_menor_janela

    a13._ao_abrir()
    um_trecho = ultimos_minutos.Trecho(tuple(_feito("trocou", n % 4 + 1, "radio") for n in range(40)))
    catalogo, vistas = catalogo_do_tripode.ler_o_catalogo(), [_no_mapa("tripode-face", "tripode")]
    for grupo, chaves in catalogo.por_grupo.items():
        for pagina, inicio in enumerate(range(0, len(chaves), tripode.POR_PAGINA), 1):
            _no_mapa("tripode-grupo", grupo)
            _no_mapa("tripode-pagina", str(pagina))
            vistas.append(_no_mapa("tripode-item", max(chaves[inicio:inicio + 22], key=lambda c: len(c.rotulo)).chave))
    monkeypatch.setattr(tripode, "trecho_em_dia", lambda _registro: um_trecho)
    quatro = _mesa_de(*((n, "USB", "white") for n in range(1, 5)))
    outras = [_no_mapa("tripode-visao", visao, quatro) for visao in ("agora", "quatro")]
    outras += [_no_mapa("tripode-item", "audio.alto_falante", quatro)]
    outras += [_no_mapa("tripode-visao", "agora", quatro), _no_mapa("tripode-item", "audio.alto_falante", quatro)]
    outras += [_no_mapa("tripode-defeitos"), *(_no_mapa("tripode-defeitos-pagina", str(n)) for n in range(2, -(-len(catalogo.defeitos) // 12) + 1))]
    vars(tripode._VISTA).update(vars(tripode.Vista()))
    a13._ao_abrir()
    vistas += outras
    so_dele = json.dumps([{k: v for k, v in vista.items() if k.startswith("tripode-")} for vista in vistas])
    leitura = """(function(){ const fora = new Set(), corpo = document.querySelector('.corpo'); let linhas = 0, mapa = 0; const vistas = [], defeitos = [];
      const ve = s => [...document.querySelectorAll(s)].filter(e => e.getClientRects().length).length;
      for (const mesa of VISTAS) {
        for (const [k, v] of Object.entries(mesa)) for (const el of document.querySelectorAll('[data-campo="' + k + '"]')) {
          if (el.dataset.hefAlvo === 'html') el.innerHTML = v;
          if (el.dataset.hefAlvo === 'atributo' && v) el.setAttribute(el.dataset.hefAtributo, v);
          else if (el.dataset.hefAlvo === 'atributo') el.removeAttribute(el.dataset.hefAtributo); }
        JSON.parse(CABE).fora.forEach(x => fora.add(x));
        if (corpo.scrollHeight > corpo.clientHeight) fora.add('rola');
        linhas += ve('.tp-linha'); mapa += ve('[data-b], .mc-rod:not(.tp-rod), #modelo, .sel2');
        if (mesa['tripode-visao'] !== 'estado') vistas.push([ve('.tp-fato'), ve('.tp-um'), ve('.mc-desenho'), ve('.tp-quadro')]);
        if (ve('.tp-def')) defeitos.push([ve('.tp-def .l:not(.cab)'), ve('.mc-desenho')]); }
      return JSON.stringify({fora: [...fora], linhas, mapa, vistas, defeitos}); })()""".replace("VISTAS", so_dele).replace("CABE", O_QUE_NAO_CABE)
    lido = _na_menor_janela(monkeypatch, a13.PAGINA, leitura)
    cenarios = {nome for c in catalogo.chaves for nome in c.cenarios.split()}
    assert [x for x in lido.pop("fora") if x not in cenarios or len(x) < 45] == []
    cheias, resto = divmod(len(catalogo.defeitos), 12)
    assert lido.pop("defeitos") == [[12, 0]] * cheias + [[resto, 0]] * bool(resto)
    assert lido == {"linhas": len(catalogo.chaves) + 22 * (6 + cheias + bool(resto)), "mapa": 0, "vistas": [
        [tripode.CABEM_NOS_FATOS, 0, 1, 0], [0, 4, 0, 0], [0, 4, 0, 1], [tripode.CABEM_NOS_FATOS, 0, 1, 0], [0, 0, 1, 1]]}


def _mesa_de(*quais: tuple[int, str, str]) -> tuple[dict[str, Any], ...]:
    return tuple({"pref": f"p{n}", "jogador": n, "uniq": _uniq(n), "via": via, "cor": cor, "nome": cor}
                 for n, via, cor in quais)


def _feito(que: str, numero: int, fio: str, minuto: int = 0) -> ultimos_minutos.Acontecimento:
    return ultimos_minutos.Acontecimento(datetime(2026, 12, 28, 21, minuto), que, quem=ultimos_minutos.Quem(
        numero, fio, "dualsense"))


def _ligar(mesa: tuple[dict[str, Any], ...]) -> None:
    tripode.lembrar_das_fichas(pacotes.Contexto(state={}, mesa=list(mesa)), None)


def _no_registro(tmp_path: pathlib.Path, *linhas: dict[str, Any]) -> None:
    (tmp_path / ultimos_minutos.NOME_DO_ARQUIVO).write_text("".join(json.dumps({
        "v": 1, "tipo": "borda", "n": n, "quando": datetime(2026, 12, 28, 21, n).astimezone().isoformat(), "em": None,
        "valores": {}, "origem": "fora", "evento": "x", **linha}) + "\n" for n, linha in enumerate(linhas)))


def _foto_de(tipo: str, *quais: tuple[int, str]) -> dict[str, Any]:
    return {"tipo": tipo, "aparelhos": [
        {"em": n, "transporte": fio, "modelo": "dualsense", "jogador": n} for n, fio in quais]}


VAI_E_VEM = (_foto_de("foto", (1, "cabo"), (2, "radio")), {"estimulo": "controle.sai", "em": 2},
             _foto_de("lugares", (1, "cabo")), {"estimulo": "servico.modo", "valores": {"modo": "mouse_teclado"}},
             {"estimulo": "controle.volta", "em": 2, "valores": {"transporte": "radio"}},
             _foto_de("lugares", (1, "cabo"), (2, "radio")), {"estimulo": "jogo.abre"})


def test_agora_lista_do_mais_novo_ao_mais_velho_e_a_linha_troca_pelo_quadro(no_tripode, tmp_path):
    from hefesto_dualsense4unix.interface import mapa_do_tripode

    catalogo = catalogo_do_tripode.ler_o_catalogo((pathlib.Path(tripode.__file__).parents[4],))
    linhas = (*mapa_do_tripode.o_que_ele_faz(), *mapa_do_tripode.o_que_ele_recebe())
    assert len(linhas) == 22 and [c for _, c in linhas if c not in catalogo.por_chave] == [mapa_do_tripode.SEM_CHAVE]
    _no_registro(tmp_path, *VAI_E_VEM)
    assert _dito(_no_mapa("tripode-visao", "agora")) == "Últimos minutos 0 acontecimento", "com o Mapa aberto o registro não se lê"
    mesa = _no_mapa("tripode-face", "tripode")
    assert _os_nomes(mesa) == [nome for nome, _ in linhas] and _dito(mesa, "tripode-legenda") == "Fiel Pronto Falta"
    assert _dito(mesa) == ("Últimos minutos 4 acontecimentos Desde 21:01 21:06 Jogo abriu 21:04 Voltou 2 • BT "
                           "21:03 Modo Navegação 21:01 Saiu 2 • BT")
    assert (mesa["tripode-visao"], mesa["tripode-roteiro"]) == ("agora", "Últimos minutos")
    assert _dito(_no_mapa("tripode-item", mapa_do_tripode.SEM_CHAVE)) == "Desligar Falta"
    no_tripode([("luz.lightbar.cor", *DO_CATALOGO[0][1:])])
    aberto = _no_mapa("tripode-item", "luz.lightbar.cor")
    assert _dito(aberto).startswith("Barra de luz Pronto em 2 de 6 2 cenários") and "tp-quadro" in aberto["tripode-baixo"]
    assert "tp-fato" in _no_mapa("tripode-item", "luz.lightbar.cor")["tripode-baixo"]
    a13._ao_abrir()
    assert _no_mapa("tripode-face", "tripode")["tripode-visao"] == "agora"
    _no_registro(tmp_path)
    assert _dito(_no_mapa()) == "Últimos minutos 0 acontecimento"
    with pytest.raises(ValueError, match="não conheço"):
        _no_mapa("tripode-visao", "outra")


def test_os_quatro_apaga_quem_saiu_e_a_cor_nunca_se_adivinha(no_tripode, tmp_path, monkeypatch):
    monkeypatch.setattr(a13, "_luz", lambda *_: "#0000ff")
    todos = _mesa_de((1, "USB", "cosmic-red"), (2, "BT", "white"))
    _ligar(todos)
    _no_registro(tmp_path, *VAI_E_VEM[:3])
    _no_mapa("tripode-face", "tripode")

    def ver(mesa=todos[:1]):
        visto = _no_mapa("tripode-visao", "quatro", mesa)
        return visto, [(visto[f"tripode-lugar-{n}"], visto[f"tripode-cor-{n}"], _dito(visto, f"tripode-dito-{n}")) for n in (1, 2, 3)]

    visto, lugares = ver()
    assert lugares == [("ligado on", "cosmic-red", "1 • USB &nbsp;"), ("saiu", "white", "2 • BT Saiu às 21:01"), ("", "", "")]
    assert _dito(visto) == "Últimos minutos 1 ligado O 2 saiu às 21:01"
    assert visto["tripode-luz-1"] and not visto["tripode-luz-2"]
    ctx = pacotes.Contexto(state={}, mesa=list(todos[:1]))
    chips = pacotes.pacote_da_pagina(a13.PAGINA, ctx)["blocos"][a13.BLOCO_DOS_CONTROLES]
    assert chips.count("<button") == 2 and "disabled" in chips and tripode.monta.cor_da_zona("white") in chips
    _no_registro(tmp_path, *VAI_E_VEM)
    visto, lugares = ver(todos)
    assert lugares[1] == ("ligado", "white", "2 • BT Voltou às 21:04") and _dito(visto) == "Últimos minutos 2 ligados"
    assert tripode.chips_de_quem_saiu(pacotes.Contexto(state={}, mesa=list(todos))) == ""
    _no_registro(tmp_path, _foto_de("foto", (1, "cabo"), (2, "cabo")), {"estimulo": "controle.sai", "em": 2})
    assert ver()[1][1] == ("saiu", "", "2 • USB Saiu às 21:01"), "o fio não bate: a borda fica neutra"
    _no_registro(tmp_path, *VAI_E_VEM[:3])
    _ligar(({**todos[1], "uniq": _uniq(3), "cor": "cosmic-red"},))
    assert ver()[1][1][1] == "", "dois controles com o mesmo número e o mesmo fio não dizem de quem é a cor"
    tripode._FICHAS.clear()
    _ligar(todos)
    _ligar(({**todos[1], "uniq": _uniq(3), "cor": ""},))
    assert ver()[1][1][1] == "", "quem saiu sem cor lida não ganha a de quem teve o número antes"


def _tocar(gesto: str, p: Any = None) -> Any:
    ctx = pacotes.Contexto(state={}, mesa=[])
    return pacotes.gesto_da_pagina(a13.PAGINA, gesto)(ctx, {}, p)


def _apagado(gesto: str) -> bool:
    (botao,) = re.findall(rf'<button [^>]*data-gesto="{gesto}"[^>]*>', _no_mapa()["tripode-rodape"])
    return " disabled" in botao


def test_copiar_e_gravar_levam_o_que_a_visao_mostra(no_tripode, tmp_path, monkeypatch):
    copiado: list[str] = []
    monkeypatch.setattr(tripode.area_de_transferencia, "por", lambda texto: copiado.append(texto) or True)
    destino = tmp_path / "roteiro.json"
    _no_mapa("tripode-face", "tripode")
    assert _apagado("tripode-gravar") and _dito(_no_mapa(), "tripode-roteiro") == "Nenhum"
    _no_registro(tmp_path, *VAI_E_VEM)
    assert not _apagado("tripode-gravar")
    _tocar("tripode-copiar")
    _no_mapa("tripode-grupo", "Luz")
    _no_mapa("tripode-item", "luz.cor")
    _tocar("tripode-copiar")
    (tmp_path / tripode.A_PORTA_DA_BANCADA).parent.mkdir(parents=True)
    (tmp_path / tripode.A_PORTA_DA_BANCADA).touch()
    assert _dito(_no_mapa(), "tripode-roteiro") == "um"
    _tocar("tripode-copiar")
    _no_mapa("tripode-visao", "agora")
    _tocar("tripode-copiar")
    assert copiado == ["hefesto-dualsense4unix tripode listar"] * 2 + [
        "python3 scripts/bancada/tripode.py rodar um", "hefesto-dualsense4unix tripode repetir"]
    monkeypatch.setattr(tripode.area_de_transferencia, "por", lambda _texto: False)
    with pytest.raises(RuntimeError, match="transferência"):
        _tocar("tripode-copiar")
    antes = sorted(tmp_path.rglob("*"))
    _tocar("tripode-gravar", SimpleNamespace(salvar_arquivo=lambda *_a, **_k: None))
    assert sorted(tmp_path.rglob("*")) == antes, "cancelar não escreve nada"
    _tocar("tripode-gravar", SimpleNamespace(salvar_arquivo=lambda *_a, **_k: str(destino)))
    gravado = json.loads(destino.read_text(encoding="utf-8"))
    assert list(gravado) == ["mesa", "roteiro"]
    assert [x["faz"] for x in gravado["roteiro"] if x["faz"] != "tempo.passa"] == [
        "servico.sobe", "controle.sai", "servico.modo", "controle.volta", "jogo.abre"]


def test_rodar_so_acende_com_a_bancada_e_diz_os_tres_vereditos(no_tripode, tmp_path):
    _no_mapa("tripode-face", "tripode")
    _no_mapa("tripode-grupo", "Luz")
    _no_mapa("tripode-item", "luz.cor")
    assert _apagado("tripode-rodar")
    porta, solta = tmp_path / tripode.A_PORTA_DA_BANCADA, tmp_path / "solta"
    porta.parent.mkdir(parents=True)
    porta.write_text("import pathlib, sys, time\nassert sys.argv[1:] == ['rodar', 'um']\n"
                     f"while not pathlib.Path({str(solta)!r}).exists(): time.sleep(.01)\n"
                     f"sys.exit(int(pathlib.Path({str(solta)!r}).read_text()))\n")
    for saida, veredito in ((0, "Passou"), (1, "Não passou"), (76, "Não medido")):
        assert not _apagado("tripode-rodar")
        _tocar("tripode-rodar")
        assert _apagado("tripode-rodar") and "tp-gira" in _no_mapa()["tripode-rodape"]
        solta.with_suffix(".x").write_text(str(saida))
        solta.with_suffix(".x").rename(solta)
        ate = time.monotonic() + 20
        while tripode._CORRIDA.rodando and time.monotonic() < ate:
            time.sleep(.01)
        assert _dito(_no_mapa()).startswith(f"Barra de luz {veredito} 2 cenários DualSense")
        solta.unlink()
    _no_mapa("tripode-visao", "agora")
    assert _apagado("tripode-rodar")


def test_a_capsula_troca_o_desenho_pela_lista_de_defeitos_e_o_escolhido_vira_o_roteiro(no_tripode, tmp_path, monkeypatch):
    def lista(mesa: dict[str, str]) -> list[tuple[str, int]]:
        return [(nome, 4 - resto.count("nao")) for nome, resto in re.findall(
            r'class="l(?: on)?" data-gesto="tripode-defeito"[^>]*><span>([^<]+)</span>(.*?)</button>', mesa["tripode-defeitos"])]

    arquivo, copiado = tmp_path / catalogo_do_tripode.DEFEITOS, []
    monkeypatch.setattr(tripode.area_de_transferencia, "por", lambda texto: copiado.append(texto) or True)
    _no_mapa("tripode-face", "tripode")
    _no_mapa("tripode-visao", "agora")
    mesa = _no_mapa("tripode-defeitos")
    assert (mesa["tripode-defeitos"], mesa["tripode-visao"], len(_os_nomes(mesa))) == ("", "agora", 22)
    passos = [(4, "Zebra"), (0, "Rosa"), (0, "Amora"), *((2, f"Meio {n:02}") for n in range(11))]
    arquivo.write_text("defeito,nome,cenario,repete,curado,provado,guardado\n" + "".join(
        f"o {nome},{nome},cena-{nome}," + ",".join(["sim"] * n + [""] * (4 - n)) + "\n" for n, nome in passos), encoding="utf-8")
    mesa = _no_mapa("tripode-defeitos")
    assert mesa["tripode-visao"] == "estado" and "Botões" in _os_nomes(mesa) and _dito(mesa, "tripode-legenda") == "Fiel Pronto Falta"
    assert lista(mesa) == [("Amora", 0), ("Rosa", 0), *((f"Meio {n:02}", 2) for n in range(10))]
    assert re.sub(r"\W+", " ", _dito(mesa)) == "14 defeitos 1 de 2 1 completo"
    mesa = _no_mapa("tripode-defeitos-pagina", "2")
    assert lista(mesa) == [("Meio 10", 2), ("Zebra", 4)] and _apagado("tripode-rodar")
    (tmp_path / tripode.A_PORTA_DA_BANCADA).parent.mkdir(parents=True)
    (tmp_path / tripode.A_PORTA_DA_BANCADA).touch()
    mesa = _no_mapa("tripode-defeito", "o Zebra")
    assert (mesa["tripode-roteiro"], mesa["tripode-defeitos"].count("l on")) == ("Zebra", 1) and not _apagado("tripode-rodar")
    _tocar("tripode-copiar")
    vars(tripode._CORRIDA).update(cenario="cena-Zebra", saida=tripode.PASSOU)
    assert re.sub(r"\W+", " ", _dito(_no_mapa())) == "14 defeitos 2 de 2 Passou"
    mesa = _no_mapa("tripode-defeitos")
    assert (mesa["tripode-defeitos"], mesa["tripode-roteiro"], _dito(mesa)) == ("", "Zebra", "Zebra Passou")
    for gesto, linha, nomes, roteiro in (("tripode-visao", "estado", 22, "Zebra"), ("tripode-item", "desligar", 22, "Zebra"),
                                         ("tripode-item", "luz.cor", 2, "um")):
        assert _no_mapa("tripode-defeitos")["tripode-defeitos"]
        mesa = _no_mapa(gesto, linha)
        assert (mesa["tripode-defeitos"], len(_os_nomes(mesa)), _dito(mesa, "tripode-roteiro")) == ("", nomes, roteiro), linha
    _tocar("tripode-copiar")
    assert copiado == [f"python3 scripts/bancada/tripode.py rodar {cena}" for cena in ("cena-Zebra", "um")]
    _no_mapa("tripode-defeitos")
    arquivo.unlink()
    assert _no_mapa()["tripode-defeitos"] == "" and len(_os_nomes(_no_mapa())) == 2


def test_com_as_pilulas_o_titulo_fica_numa_linha_e_os_nomes_compridos_saem_inteiros():
    from tests.unit import apoio_a_conexoes_cabe_na_tela as tela

    leitura = """(function(){ const chips = [...document.querySelectorAll('.mc-chips .chip')], g = document.createRange();
      const por = nomes => nomes.forEach((n, i) => { chips[i].firstChild.nodeValue = n + ' '; });
      const passa = c => { g.selectNodeContents(c); const e = getComputedStyle(c);
        return g.getBoundingClientRect().width > c.clientWidth - parseFloat(e.paddingLeft) - parseFloat(e.paddingRight) + .5; };
      por(['30th Anniversary', 'Midnight Black', 'Grey Camouflage', 'Volcanic Red']);
      const cortados = chips.filter(passa).length;
      por(['God of War 20th Anniversary', 'Midnight Black', 'Grey Camouflage', 'Volcanic Red']);
      return JSON.stringify({chips: chips.length, cortados, alto: document.querySelector('.mc-topo').offsetHeight}); })()"""
    gerar.garantir()
    lido = tela._no_webkit(onde.PUBLICADO / a13.PAGINA, (1212, 809), [leitura])[0]
    assert lido == {"chips": 4, "cortados": 0, "alto": 55}
