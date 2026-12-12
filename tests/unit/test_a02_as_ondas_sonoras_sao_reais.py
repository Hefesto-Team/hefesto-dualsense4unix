from __future__ import annotations

import re
import struct
from pathlib import Path
from typing import Any

import pytest


from hefesto_dualsense4unix.integrations import ondas_de_som
from hefesto_dualsense4unix.interface import onde
from hefesto_dualsense4unix.interface.pacotes import (
    ALVOS_QUE_O_TRAVESSAO_NAO_ATENDE,
)
from hefesto_dualsense4unix.interface.pacotes import a02_controles as a02

PAGINA = a02.PAGINA


class _FluxoDeMentira:
    def __init__(self) -> None:
        import os

        self._r, self._w = os.pipe()
        self.parado = False

    @property
    def fd(self) -> int:
        return self._r

    def vivo(self) -> bool:
        return not self.parado

    def parar(self) -> None:
        import contextlib
        import os

        self.parado = True
        for fd in (self._r, self._w):
            with contextlib.suppress(OSError):
                os.close(fd)

    def manda(self, *picos: float) -> None:
        import os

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
    import os

    m, fluxos, relogio = medidor
    m.seguir({"hefesto_mic_aparelho01": "u"})
    m.bombear(timeout_s=0)
    primeiro = fluxos["hefesto_mic_aparelho01"]
    os.close(primeiro._w)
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
    import importlib.util

    caminho = (
        Path(__file__).resolve().parents[2]
        / "src/hefesto_dualsense4unix/interface/aba02.py"
    )
    spec = importlib.util.spec_from_file_location("_aba02_para_o_teste", caminho)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert "data-campo" not in mod.onda([50, 60])
    assert 'data-campo="mic-onda-0"' in mod.onda([50, 60], lado="mic")
