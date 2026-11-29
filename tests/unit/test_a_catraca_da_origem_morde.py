"""A catraca da origem tem de MORDER: dois números que só descem, e o peso que o portão chama."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
PORTAO = RAIZ / "scripts" / "check_a_origem.py"

DONO = "src/hefesto_dualsense4unix/dono.py"
FORA = "src/hefesto_dualsense4unix/aba.py"

_CABECALHO = "comportamento,aba,dono,onde_html,veredito,economia_linhas,razao\n"
_EIXOS = ("transporte", "modo", "mascara", "jogador", "modelo")


def _modulo():
    spec = importlib.util.spec_from_file_location("_portao_a_origem", PORTAO)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_portao_a_origem"] = mod
    spec.loader.exec_module(mod)
    return mod


def _escreve(raiz: Path, rel: str, texto: str) -> None:
    destino = raiz / rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(texto, encoding="utf-8")


@pytest.fixture
def arvore(tmp_path):
    """Uma árvore mínima, sem git: dono de cada eixo, teto gravado e peso de orçamento folgado."""
    linhas = "".join(
        f'eixo.{e}/dono,,dono.py:Dono,,EIXO,,"o dono do eixo {e} nesta árvore"\n'
        for e in _EIXOS)
    _escreve(tmp_path, "docs/data/donos-de-comportamento.csv", _CABECALHO + linhas)
    _escreve(tmp_path, DONO, "class Dono:\n    pass\n")
    _escreve(tmp_path, FORA, "def f(x):\n    return x\n")
    mod = _modulo()

    def rodar(*extra: str) -> int:
        return mod.main(["--raiz", str(tmp_path), *extra])

    assert rodar("--aceitar") == 0
    peso = mod._o_peso()
    assert peso.main(["--raiz", str(tmp_path), "--aceitar", "peso"]) == 0
    caderno = tmp_path / "docs/data/o-peso.json"
    dados = json.loads(caderno.read_text(encoding="utf-8"))
    dados["orcamento"] = {"id": "D-UMA-DECISAO", "tokens_por_leva": 10_000_000, "folga_pct": 0}
    caderno.write_text(json.dumps(dados), encoding="utf-8")
    return tmp_path, mod, rodar


def _teto(raiz: Path, nome: str) -> dict:
    registro = json.loads((raiz / "docs/data/a-catraca-da-origem.json").read_text())
    return registro["medidas"][nome]


def test_a_arvore_de_partida_passa(arvore):
    _raiz, _mod, rodar = arvore
    assert rodar() == 0


def test_ramo_por_transporte_fora_do_dono_reprova(arvore):
    raiz, _mod, rodar = arvore
    _escreve(raiz, FORA,
             'def f(c):\n    if c.transporte == "bt":\n        return 1\n    return 0\n')
    assert rodar() == 1


def test_o_mesmo_ramo_no_dono_passa(arvore):
    raiz, _mod, rodar = arvore
    _escreve(raiz, DONO, (
        'class Dono:\n    def f(self, c):\n        if c.transporte == "bt":\n'
        "            return 1\n"))
    assert rodar() == 0


@pytest.mark.parametrize("ramo", [
    'if modo == "xbox":\n        return 1',
    'if mascara in ("dualsense", "xbox360"):\n        return 1',
    "if jogador == 1:\n        return 1",
    "if vid == 0x054C:\n        return 1",
    'x = 1 if via == "usb" else 0',
])
def test_cada_eixo_e_medido(arvore, ramo):
    raiz, _mod, rodar = arvore
    _escreve(raiz, FORA, f"def f(modo, mascara, jogador, vid, via):\n    {ramo}\n    return 0\n")
    assert rodar() == 1


@pytest.mark.parametrize("ramo", [
    'RADIO = "bt"\n\n\ndef f(c):\n    if c.transporte == RADIO:\n        return 1\n    return 0\n',
    'VID_SONY: int = 0x054C\n\n\ndef f(vid):\n    return 1 if vid == VID_SONY else 0\n',
])
def test_a_constante_com_nome_continua_constante(arvore, ramo):
    """Dar nome à constante não tira o ramo da conta: era o desvio mais barato."""
    raiz, _mod, rodar = arvore
    _escreve(raiz, FORA, ramo)
    assert rodar() == 1


def test_comentario_e_string_nao_contam(arvore):
    raiz, _mod, rodar = arvore
    _escreve(raiz, FORA, (
        'def f(x):\n    # if transporte == "bt":\n    msg = "if transporte == \'bt\'"\n'
        '    """if modo == \\"xbox\\": """\n    return msg\n'))
    assert rodar() == 0


def test_constante_fora_do_vocabulario_nao_conta(arvore):
    raiz, _mod, rodar = arvore
    _escreve(raiz, FORA, "def f(modo):\n    if modo != 432:\n        return 1\n    return 0\n")
    assert rodar() == 0


def test_eixo_sem_dono_declarado_recusa(arvore):
    raiz, _mod, rodar = arvore
    csv_ = raiz / "docs/data/donos-de-comportamento.csv"
    csv_.write_text("".join(
        linha for linha in csv_.read_text().splitlines(keepends=True)
        if "eixo.modelo" not in linha))
    assert rodar() == 2


@pytest.mark.parametrize("remendo", [
    "time.sleep(0.5)",
    "client.pedir(timeout=5)",
    "try:\n        pass\n    except OSError:\n        pass",
])
def test_remendo_novo_reprova(arvore, remendo):
    raiz, _mod, rodar = arvore
    _escreve(raiz, FORA, f"import time\n\n\ndef f(client):\n    {remendo}\n")
    assert rodar() == 1


def test_laco_de_nova_tentativa_reprova(arvore):
    raiz, _mod, rodar = arvore
    _escreve(raiz, FORA, (
        "import time\n\n\ndef f():\n    for _ in range(3):\n        try:\n"
        "            return g()\n        except OSError as e:\n            log(e)\n"
        "        time.sleep(1)\n"))
    assert rodar() == 1


def test_remendo_que_sai_desce_o_teto_sozinho(arvore):
    raiz, _mod, rodar = arvore
    _escreve(raiz, FORA, "import time\n\n\ndef f():\n    time.sleep(1)\n    time.sleep(2)\n")
    assert rodar("--forcar-piso", "remendos-de-sintoma", "dois remendos de partida") == 0
    assert _teto(raiz, "remendos-de-sintoma")["por_item"] == {"aba.py": 2}
    _escreve(raiz, FORA, "import time\n\n\ndef f():\n    time.sleep(1)\n")
    assert rodar() == 0
    assert _teto(raiz, "remendos-de-sintoma")["por_item"] == {"aba.py": 1}


def test_o_remendo_novo_nao_se_esconde_atras_de_um_velho_que_saiu(arvore):
    raiz, _mod, rodar = arvore
    _escreve(raiz, FORA, "import time\n\n\ndef f():\n    time.sleep(1)\n")
    assert rodar("--forcar-piso", "remendos-de-sintoma", "um remendo de partida") == 0
    _escreve(raiz, FORA, "def f():\n    return 1\n")
    _escreve(raiz, "src/hefesto_dualsense4unix/outro.py",
             "import time\n\n\ndef g():\n    time.sleep(1)\n")
    assert rodar() == 1


@pytest.mark.parametrize("fonte", [
    "import contextlib\n\n\ndef f():\n    with contextlib.suppress(Exception):\n        g()\n",
    "from contextlib import suppress\n\n\ndef f():\n    with suppress(BaseException):\n"
    "        g()\n",
    "import contextlib\n\n\nasync def f():\n    async with contextlib.suppress(Exception):\n"
    "        await g()\n",
])
def test_o_suppress_que_engole_tudo_conta_um(fonte):
    """``with suppress(Exception)`` é o ``except Exception: pass`` escrito como ``with``."""
    assert _modulo().remendos(fonte) == [(5, "except-que-so-engole")]


def test_o_suppress_de_excecao_nomeada_nao_conta():
    fonte = "import contextlib\n\n\ndef f():\n    with contextlib.suppress(OSError):\n        g()\n"
    assert _modulo().remendos(fonte) == []


def test_trocar_o_except_pelo_suppress_nao_baixa_a_conta(arvore):
    """A porta que a forma equivalente abria: zerar o remendo sem mudar o comportamento."""
    raiz, _mod, rodar = arvore
    _escreve(raiz, FORA, "def f():\n    try:\n        g()\n    except Exception:\n        pass\n")
    assert rodar("--forcar-piso", "remendos-de-sintoma", "um remendo de partida") == 0
    _escreve(raiz, FORA, (
        "import contextlib\n\n\ndef f():\n    with contextlib.suppress(Exception):\n"
        "        g()\n"))
    assert rodar() == 0
    assert _teto(raiz, "remendos-de-sintoma")["por_item"] == {"aba.py": 1}
    _escreve(raiz, FORA, (
        "import contextlib\n\n\ndef f():\n    with contextlib.suppress(Exception):\n"
        "        g()\n    with contextlib.suppress(Exception):\n        h()\n"))
    assert rodar() == 1


def test_com_o_detector_desligado_os_tres_casos_passam(arvore, monkeypatch):
    """Sem o detector de AST, os casos 1 e 2 passam: é ele que morde, e o teste acima prova."""
    raiz, mod, rodar = arvore
    _escreve(raiz, FORA, (
        'import time\n\n\ndef f(c):\n    time.sleep(0.5)\n'
        '    if c.transporte == "bt":\n        return 1\n    return 0\n'))
    assert rodar() == 1
    monkeypatch.setattr(mod, "ramos_de_eixo", lambda fonte: [])
    monkeypatch.setattr(mod, "remendos", lambda fonte: [])
    assert rodar() == 0


def test_os_donos_da_casa_declaram_os_cinco_eixos():
    mod = _modulo()
    donos = mod.donos_dos_eixos(RAIZ)
    assert set(donos) == set(_EIXOS)
    for eixo, arquivos in donos.items():
        for arquivo in arquivos:
            assert (RAIZ / mod.PACOTE / arquivo).exists(), f"o dono de {eixo} sumiu: {arquivo}"


def test_o_fecho_so_confere_e_commita_a_descida() -> None:
    fecho = RAIZ / "docs/process/ferramentas-da-leva/fecho.sh"
    if not fecho.is_file():
        pytest.skip("o fecho.sh mora em docs/process, que o git ignora: clone limpo não o tem")
    texto = fecho.read_text(encoding="utf-8")
    assert "registrar-subida" not in texto
    assert "docs/data/o-peso.json" in texto
