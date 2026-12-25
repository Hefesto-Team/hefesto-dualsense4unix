from __future__ import annotations

import json
import pathlib
import subprocess
import sys
from functools import cache
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src/hefesto_dualsense4unix/interface"
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(INTERFACE))

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK e o WebKit")

import hefesto_vivo as hv

from hefesto_dualsense4unix.app.textos_de_aplicacao import (
    GUARDADO,
    NADA_ACONTECEU,
    frase_do_desfecho,
)
from hefesto_dualsense4unix.interface import frases_banidas as fb
from hefesto_dualsense4unix.interface import gerar, onde
from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09
from tests.unit import servico_de_mentira

PAGINA = "09-sistema.html"


CAMPO = a09.REGISTRO


FIXTURE = RAIZ / "tests/fixtures/state_full_quatro_controles.json"


STATUS = ("● hefesto-dualsense4unix.service - Hefesto\n"
          "     Loaded: loaded (/usr/lib/systemd/user/hefesto-dualsense4unix.service; enabled; preset: enabled)\n"
          "     Active: active (running)")


def _diario_sintetico(modo: str) -> str:
    linhas = []
    for n, via in ((1, "usb"), (2, "usb"), (3, "bt"), (4, "bt")):
        endereco = f"aa:bb:cc:00:00:0{n}"
        linhas.append(f"backend_conectado uniq={endereco} transport={via} player={n}")
        if modo == "dualsense":
            linhas.append(f"uhid_device_created mac={endereco} transport={via}")
        else:
            linhas.append(f"gamepad_emulado backend=uinput uniq={endereco} modo=xbox")
    return "\n".join(linhas)


@pytest.fixture
def limpo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hv, "_TEXTOS_LIDOS_PELO_FUNIL", {})
    monkeypatch.setattr(hv, "_BANIDAS_JA_DENUNCIADAS", set())
    monkeypatch.setattr(fb, "_CITADOS", {})


@pytest.fixture
def servico(monkeypatch: pytest.MonkeyPatch, limpo: None) -> dict[str, Any]:
    estado: dict[str, Any] = {"modo": "dualsense", "comandos": []}

    def run(argv: Any, *a: Any, **k: Any) -> Any:
        estado["comandos"].append(list(argv))
        if not argv or argv[0] != "journalctl":
            raise AssertionError(f"a régua chamou um comando de verdade: {argv}")
        return SimpleNamespace(stdout=_diario_sintetico(estado["modo"]) + "\n",
                               stderr="", returncode=0)

    monkeypatch.setattr(subprocess, "run", run)
    servico_de_mentira.instalar(
        SimpleNamespace(_systemctl_status_text=lambda unidade: STATUS), monkeypatch,
        so_o_que_declara=True)
    return estado


def _estado() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _painel() -> str:
    return a09._repouso_do_painel(_estado())


@pytest.mark.o_diario_de_verdade
@pytest.mark.parametrize("modo", ["dualsense", "xbox"])
def test_o_diario_citado_nao_denuncia(servico: dict[str, Any], modo: str,
                                      capsys: pytest.CaptureFixture[str]) -> None:
    servico["modo"] = modo
    painel = _painel()
    assert "Registro do serviço" in painel and "uniq=aa:bb:cc" in painel and "; enabled;" in painel
    hv._json({"mesa": {CAMPO: painel}}, pagina=PAGINA)
    erro = capsys.readouterr().err
    assert "[texto banido]" not in erro
    assert [c[0] for c in servico["comandos"]] == ["journalctl"]


def test_a_frase_do_produto_no_mesmo_campo_continua_lida(
        servico: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    diario = a09._diario()
    painel = "O gesto mexeu no uinput do controle.\n\nRegistro do serviço\n" + diario
    hv._json({"mesa": {CAMPO: painel}}, pagina=PAGINA)
    erro = capsys.readouterr().err
    assert f"[texto banido] 'uinput' em {PAGINA} · {CAMPO}" in erro
    assert "'MAC'" not in erro and "'uniq'" not in erro


def test_a_denuncia_diz_a_pagina_e_o_campo(
        limpo: None, capsys: pytest.CaptureFixture[str]) -> None:
    hv._json({"colunas": {"p1": {"aviso-texto": ["o hidraw caiu"]}}},
             pagina="02-controles.html")
    erro = capsys.readouterr().err
    assert "[texto banido] 'hidraw' em 02-controles.html · aviso-texto" in erro


def test_dois_trechos_no_mesmo_valor_saem_os_dois(
        limpo: None, capsys: pytest.CaptureFixture[str]) -> None:
    hv._json({"mesa": {"aviso": "o MAC e o uniq do controle"}}, pagina=PAGINA)
    erro = capsys.readouterr().err
    assert f"'MAC' em {PAGINA} · aviso" in erro
    assert f"'uniq' em {PAGINA} · aviso" in erro


def test_dois_donos_da_mesma_palavra_saem_os_dois(
        limpo: None, capsys: pytest.CaptureFixture[str]) -> None:
    hv._json({"mesa": {"a": "o MAC do controle"}}, pagina=PAGINA)
    hv._json({"mesa": {"b": "outro MAC"}}, pagina=PAGINA)
    hv._json({"mesa": {"b": "outro MAC, de novo"}}, pagina=PAGINA)
    erro = capsys.readouterr().err
    assert f"'MAC' em {PAGINA} · a" in erro
    assert f"'MAC' em {PAGINA} · b" in erro
    assert erro.count("[texto banido]") == 2


def test_a_citacao_nao_muda_um_byte(servico: dict[str, Any],
                                    monkeypatch: pytest.MonkeyPatch) -> None:
    marcado = _painel()
    carga = {"mesa": {CAMPO: marcado}}
    assert hv._json(carga, pagina=PAGINA) == json.dumps(
        carga, ensure_ascii=False, default=str)

    copiado: list[str] = []
    monkeypatch.setattr(a09, "_por_na_area_de_transferencia",
                        lambda texto: copiado.append(texto) or True)
    monkeypatch.setattr(a09, "_faixa_lenta", lambda *a, **k: (
        None, None, None, None, _painel()))
    monkeypatch.setattr(a09, "_PAINEL", [None])
    ctx = Contexto(state=_estado(), mesa=[], conectados=[], estados={})
    a09.copiar_registro(ctx, {}, None)

    monkeypatch.setattr(fb, "citar", lambda texto: texto)
    sem_marca = _painel()
    assert marcado == sem_marca
    a09.copiar_registro(ctx, {}, None)
    assert len(copiado) == 2 and copiado[0] == copiado[1]


@pytest.mark.o_diario_de_verdade
def test_as_frases_do_produto_no_diario_nao_sao_citacao(
        servico: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(
        stdout="", stderr="", returncode=0))
    vazio = a09._diario()
    assert vazio.endswith("está vazio.")
    assert vazio not in fb.citados()


def test_o_funil_sem_pagina_continua_devolvendo_o_mesmo_json(limpo: None) -> None:
    carga = {"mesa": {"a": "é", "b": [1, None, "x"]}, "fita": ""}
    assert hv._json(carga) == json.dumps(carga, ensure_ascii=False, default=str)


AS_14_PAGINAS = sorted({*gerar.PAGINAS.values(), "mapa-do-radio.html"})
TETO_DO_INGLES_QUE_PASSA = 26
ATRIBUTOS_COM_FRASE = (
    "title", "placeholder", "aria-label", "label", "alt", "data-dica", "data-hef-dica", "data-dica-aceso",
    "data-dica-apagado", "data-titulo", "data-on", "data-off", "data-sim", "data-outro", "data-sistema",
    "data-extensao", "data-hef-em-voo")
O_QUE_PASSA_E_NAO_ESTA_NO_TEXTO_DAS_PAGINAS = {
    "Steam Controller": "app/actions/external_controllers.py",
    "scripts": "app/actions/daemon_actions.py",
    "rumble antigo": "profiles/formas_de_haptica.py",
    "dongles": "interface/moldes/mapa-das-portas.html",
    "notebook": "interface/moldes/mapa-das-portas.html",
    "sticks": "interface/paginas/mapa-do-radio.html",
    "check-up": "interface/paginas/mapa-do-radio.html",
}


@cache
def _visivel(pagina: str) -> str:
    return " ".join(fb.texto_visivel((onde.PUBLICADO / pagina).read_text(encoding="utf-8")).split())


@pytest.mark.parametrize("pagina", AS_14_PAGINAS)
def test_a_pagina_de_hoje_nao_tem_ingles_fora_da_lista(
        pagina: str, limpo: None, capsys: pytest.CaptureFixture[str]) -> None:
    visivel = _visivel(pagina)
    assert len(AS_14_PAGINAS) == 14 and fb.ingles_em(visivel) is None
    assert fb.ingles_em(f'{visivel} <a data-dica="Apply now">Ok</a>') == "Apply"
    hv._json({"modo": "Bow", "colunas": {"p1": {"aviso-texto": "Linha\nApply the\tprofile", "html": (
        '<button type="button" class="on" data-modo="Bow">Arco de flecha</button>')}}}, pagina=pagina)
    erro = capsys.readouterr().err
    assert f"[texto banido] 'Apply' em {pagina} · aviso-texto" in erro
    assert f"[texto banido] 'profile' em {pagina} · aviso-texto" in erro
    assert erro.count("[texto banido]") == 2


def test_o_leitor_le_todo_atributo_que_leva_frase() -> None:
    for atributo in ATRIBUTOS_COM_FRASE:
        assert fb.ingles_em(f'<a {atributo}="Save it" data-v="Save" class="save">Ok</a>') == "Save", atributo
    assert fb.ingles_em('<a value="Save it" data-v="Save" class="save">Ok</a>') is None


def test_o_ingles_que_passa_guarda_palavra_da_lista_e_so_encolhe() -> None:
    nomes = [n for do_motivo in fb.INGLES_QUE_PASSA.values() for n in do_motivo]
    assert len(nomes) == len(set(nomes)) <= TETO_DO_INGLES_QUE_PASSA
    for nome in nomes:
        assert fb.ingles_em(f"O {nome} da tela") is None, nome
        assert any(fb._borda(p).search(nome) for p in fb.INGLES_NA_TELA), f"{nome!r} não guarda nada"
    assert fb.ingles_em("O controller da tela, «o Controller citado» e o Pro Controller") == "controller"
    assert fb.ingles_em("Players") == "Players" and fb.ingles_em("hefesto.service") is None


def test_o_ingles_que_passa_ainda_esta_no_produto() -> None:
    na_tela = " ".join(_visivel(pagina) for pagina in AS_14_PAGINAS)
    nomes = [n for do_motivo in fb.INGLES_QUE_PASSA.values() for n in do_motivo]
    assert set(O_QUE_PASSA_E_NAO_ESTA_NO_TEXTO_DAS_PAGINAS) <= set(nomes)
    for nome in nomes:
        fonte = O_QUE_PASSA_E_NAO_ESTA_NO_TEXTO_DAS_PAGINAS.get(nome)
        if fonte is None:
            assert fb._borda(nome).search(na_tela), f"{nome!r} saiu da tela: sai também da lista do que passa"
        else:
            texto = (RAIZ / "src/hefesto_dualsense4unix" / fonte).read_text(encoding="utf-8")
            assert fb._borda(nome).search(texto) and not fb._borda(nome).search(na_tela), nome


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
