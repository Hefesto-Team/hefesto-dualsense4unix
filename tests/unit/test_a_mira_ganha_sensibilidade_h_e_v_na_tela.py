"""A mira ganha horizontal e vertical na tela: duas barras empilhadas no «O quanto um gesto anda».

D-0512-A-MIRA-PARTE-O-GESTO-EM-DUAS-BARRAS. MORDIDAS: o gesto da horizontal gravar nos dois
eixos reprova; a barra única de volta ao gerador reprova; o `sensibilidade` de volta ao `mira.set`
reprova; o resumo da 10 com o número único reprova; o protocolo com o `sensibilidade` como
deslizante, ou com uma chave a mais ou a menos na resposta e no bloco `mira`, reprova.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core import roteador_de_movimento as rot
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile
from hefesto_dualsense4unix.testing import FakeController

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface"))

P1, P2, P3, P4 = (f"aa:bb:cc:00:00:0{n}" for n in range(1, 5))


class _Ponte:
    def __init__(self) -> None:
        self.pedidos: list[dict[str, Any]] = []

    def mira_set_detalhado(self, **campos: Any) -> dict[str, Any]:
        self.pedidos.append(campos)
        return {"status": "ok"}


def _desliza(gesto: str, uniq: str, valor: int) -> list[dict[str, Any]]:
    import pacotes

    ponte = _Ponte()
    fn = pacotes.gesto_da_pagina("calibrar-sensores.html", gesto)
    assert fn is not None, gesto
    fn(None, {"uniq": uniq, "valor": str(valor), "tipo": "input",  # type: ignore[arg-type]
              "evento": "input"}, ponte)
    return ponte.pedidos


@pytest.mark.parametrize("uniq", [P1, P2, P3, P4])
@pytest.mark.parametrize(
    ("gesto", "valor", "campos"),
    [
        ("mira-sensibilidade-h", 7, {"sensibilidade_h": 7}),
        ("mira-sensibilidade-v", 0, {"sensibilidade_v": 0}),
    ],
)
def test_cada_gesto_grava_o_seu_campo_na_peca_certa(
    uniq: str, gesto: str, valor: int, campos: dict[str, Any]
) -> None:
    """D-0512-A-MIRA-PARTE-O-GESTO-EM-DUAS-BARRAS: cada barra grava só o seu eixo, na peça certa."""
    assert _desliza(gesto, uniq, valor) == [{"uniq": uniq, **campos}]


@pytest.mark.parametrize("gesto", ["mira-sensibilidade-h", "mira-sensibilidade-v"])
def test_o_eixo_recusa_fora_de_0_a_10(gesto: str) -> None:
    with pytest.raises(ValueError, match="fora de 0-10"):
        _desliza(gesto, P2, 11)


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        return alvo

    monkeypatch.setattr(loader, "profiles_dir", _dir)
    return alvo


def _servidor(tmp_path: Path) -> IpcServer:
    loader.save_profile(Profile(name="Ensaio", match=MatchAny(type="any")))
    controle = FakeController(transport="usb")  # type: ignore[arg-type]
    controle.primary_uniq = P1  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle)
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(
        controller=controle, store=daemon.store, profile_manager=gerente,
        socket_path=tmp_path / "t.sock", daemon=daemon,
    )
    daemon.store.set_active_profile("Ensaio")
    return servidor


def test_a_horizontal_do_p2_nao_muda_o_p1_e_volta_pelo_outro_transporte(
    perfis: Path, tmp_path: Path
) -> None:
    servidor = _servidor(tmp_path)
    asyncio.run(servidor._handlers["mira.set"]({"uniq": P2, "sensibilidade_h": 9}))
    assert rot.parametros_da_peca(servidor.store, P2).sensibilidade_h == 9
    assert rot.parametros_da_peca(servidor.store, P2).sensibilidade_v == rot.SENSIBILIDADE_PADRAO
    assert rot.parametros_da_peca(servidor.store, P1).sensibilidade_h == rot.SENSIBILIDADE_PADRAO
    outra_grafia = P2.replace(":", "").upper()
    assert rot.parametros_da_peca(servidor.store, outra_grafia).sensibilidade_h == 9
    gravado = loader.load_profile("Ensaio").controllers["aabbcc000002"].movimento
    assert gravado.model_fields_set == {"sensibilidade_h"}


def _mockup() -> str:
    return (RAIZ / "mockup" / "calibrar-sensores.html").read_text(encoding="utf-8")


def test_a_linha_do_gesto_tem_duas_barras_com_as_palavras_do_inverter() -> None:
    """D-0512-A-MIRA-PARTE-O-GESTO-EM-DUAS-BARRAS: o título fica, e a coluna ganha duas barras."""
    import re

    import calibrar

    doc = _mockup()
    colunas = re.findall(r'<div class="mira"[^>]*data-controle="(p\d)">(.*?)\n          </div>',
                         doc, re.S)
    assert colunas, "o mockup não tem a coluna da mira"
    minimo, maximo, nasce = calibrar.EIXO_DA_MIRA
    for pref, coluna in colunas:
        linha = re.search(r'<div class="desl"><span class="r">([^<]+)</span>'
                          r'<span class="eixos">(.*?)</span></div>', coluna)
        assert linha and linha.group(1) == calibrar.ROTULO_SENSIBILIDADE, pref
        barras = re.findall(r'<label class="eixo" data-dica="([^"]+)"><span class="r">([^<]+)'
                            r'</span><input class="trilho" type="range" min="(\d+)" max="(\d+)"'
                            r' step="1" value="(\d+)" data-gesto="([a-z-]+)"', linha.group(2))
        assert [(r, g) for _d, r, _a, _b, _v, g in barras] == [
            (calibrar.INVERTER[0][1], "mira-sensibilidade-h"),
            (calibrar.INVERTER[1][1], "mira-sensibilidade-v"),
        ], (pref, barras)
        for dica, _r, de, ate, valor, _g in barras:
            assert dica.startswith("Em 0, a mira não anda"), dica
            assert (int(de), int(ate), int(valor)) == (minimo, maximo, nasce)
    assert (minimo, maximo) == (0, 10)


def test_os_desenhos_recusados_e_a_barra_unica_nao_voltam() -> None:
    """Nada dos desenhos a e b de 19/11, e a fita do alto segue com os três passos."""
    import calibrar

    doc = _mockup()
    for gesto in ("mira-sensibilidade", "mira-inicio", "mira-velocidade", "calibrar-sinal",
                  "calibrar-rampa"):
        assert f'data-gesto="{gesto}"' not in doc, gesto
    for resto in ('id="v-sinal"', "Horizontal", "Vertical", "Início do analógico",
                  "Velocidade do jogo", "°/s"):
        assert resto not in doc, resto
    assert not (RAIZ / "mockup" / "escolha" / "calibrar-sensores-b.html").exists()
    for _rid, rotulo, _dica in calibrar.PASSOS:
        assert f"<b>{rotulo}</b>" in doc, rotulo
    import pacotes

    for gesto in ("mira-sensibilidade", "mira-inicio", "mira-velocidade", "calibrar-sinal",
                  "calibrar-rampa"):
        assert pacotes.gesto_da_pagina("calibrar-sensores.html", gesto) is None, gesto


def _ctx(entradas: list[dict[str, Any]]) -> Any:
    import pacotes

    mesa = [{"pref": f"p{n}", "uniq": e["uniq"], "jogador": n, "cor": "cosmic-red",
             "nome": "Cosmic Red", "via": "USB"} for n, e in enumerate(entradas, 1)]
    return pacotes.Contexto(state={}, mesa=mesa, conectados=entradas, estados={})


def _entrada(uniq: str, h: int, v: int) -> dict[str, Any]:
    return {"uniq": uniq, "is_primary": False, "connected": True, "inputs": {},
            "mira": {"sensibilidade_h": h, "sensibilidade_v": v,
                     "zona_morta_graus_s": 3.0, "gatilho": None}}


def test_cada_jogador_ve_os_seus_dois_numeros(monkeypatch: pytest.MonkeyPatch) -> None:
    """D-0512-A-MIRA-PARTE-O-GESTO-EM-DUAS-BARRAS: P1 a P4, cada um com o seu par."""
    import pacotes.a11_calibrar_sensores as a11

    pares = {P1: (0, 9), P2: (8, 0), P3: (3, 6), P4: (10, 1)}
    corpo = a11.pacote(_ctx([_entrada(u, h, v) for u, (h, v) in pares.items()]))
    html = corpo["blocos"][a11.BLOCO_DAS_MIRAS]
    for n, (h, v) in enumerate(pares.values(), 1):
        coluna = corpo["colunas"][f"p{n}"]
        assert (coluna["mira-sensibilidade-h"], coluna["mira-sensibilidade-h-num"]) == (str(h),) * 2
        assert (coluna["mira-sensibilidade-v"], coluna["mira-sensibilidade-v-num"]) == (str(v),) * 2
        assert "mira-sensibilidade" not in coluna and "mira-sensibilidade-num" not in coluna
        for chave in coluna:
            if chave.startswith("mira-"):
                assert f'data-campo="{chave}"' in html, chave
    sem = a11.pacote(_ctx([{"uniq": P1, "connected": True, "inputs": {}}]))["colunas"]["p1"]
    assert sem["mira-sensibilidade-h-num"] == sem["mira-sensibilidade-v-num"] == "—"
    assert "mira-sensibilidade-h" not in sem, "sem leitura, o polegar fica onde está"


def test_o_numero_unico_saiu_da_ponte_e_do_mira_set(perfis: Path, tmp_path: Path) -> None:
    """D-0512-A-MIRA-PARTE-O-GESTO-EM-DUAS-BARRAS: o `sensibilidade` sai da ponte e do serviço."""
    import inspect

    from hefesto_dualsense4unix.app import ipc_bridge

    assert "sensibilidade" not in inspect.signature(ipc_bridge.mira_set_detalhado).parameters
    servidor = _servidor(tmp_path)
    with pytest.raises(ValueError, match=r"não conhece \['sensibilidade'\]"):
        asyncio.run(servidor._handlers["mira.set"]({"uniq": P2, "sensibilidade": 8}))
    assert not loader.load_profile("Ensaio").controllers
    corpo = asyncio.run(servidor._handlers["mira.set"]({"uniq": P2, "sensibilidade_v": 3}))
    estado = [{"uniq": P2}]
    servidor._merge_mira(estado)
    assert "sensibilidade" not in corpo and "sensibilidade" not in estado[0]["mira"]


def _secao_do_mira_set() -> str:
    doc = (RAIZ / "docs" / "protocol" / "ipc-unix-socket.md").read_text(encoding="utf-8")
    return doc.split("### `mira.set`", 1)[1].split("\n### ", 1)[0]


def _chaves(trecho: str) -> set[str]:
    import re

    return set(re.findall(r"[a-z_]+", trecho))


def test_o_protocolo_diz_as_duas_barras_e_a_forma_do_mira_set_e_do_state_full(
    perfis: Path, tmp_path: Path
) -> None:
    """A seção do `mira.set` diz as duas barras, e a resposta e o bloco `mira` são os do real."""
    import re

    import calibrar

    secao = _secao_do_mira_set()
    prosa = [" ".join(p.split()) for p in re.split(r"\n\s*\n", secao)
             if not p.lstrip().startswith("|")]
    texto = " ".join(prosa)
    for _gesto, rotulo, chave, _dica in calibrar.EIXOS_DA_MIRA:
        assert f"`{chave}`" in texto and f"«{rotulo}»" in texto, chave
    for paragrafo in prosa:
        if "`sensibilidade`" in paragrafo:
            assert "recusado" in paragrafo, paragrafo[:160]
    linha = next(ln for ln in secao.splitlines() if ln.startswith("| `mira.set`"))
    resposta_no_doc = _chaves(linha.rsplit("|", 2)[-2])
    lido = " ".join(texto.split("`mira: {", 1)[1].split("}`", 1)[:1])
    servidor = _servidor(tmp_path)
    corpo = asyncio.run(servidor._handlers["mira.set"]({"uniq": P2, "sensibilidade_h": 2}))
    estado = [{"uniq": P2}]
    servidor._merge_mira(estado)
    assert resposta_no_doc == set(corpo), resposta_no_doc ^ set(corpo)
    assert _chaves(lido) == set(estado[0]["mira"]) - {"motivo"}, (
        _chaves(lido) ^ set(estado[0]["mira"]))


def test_o_resumo_da_10_diz_os_dois_eixos_com_as_palavras_da_calibrar() -> None:
    """A dica da 10 diz o mesmo par que a Calibrar mostra, e não o número único de antes."""
    from pacotes import a10_perfis

    bloco = {"sensibilidade_h": 0, "sensibilidade_v": 7, "zona_morta_graus_s": 3.0,
             "gatilho": None}
    assert a10_perfis._dica_do_agora("movimento", {"mira": bloco}) == (
        "O quanto um gesto anda: esquerda e direita 0, cima e baixo 7 • "
        "Ignorar tremor até: 3 graus/s • Só enquanto eu segurar: Sempre")


def test_o_perfil_antigo_abre_com_h_e_v_iguais_ao_numero_unico_gravado_uma_vez(
    tmp_path: Path,
) -> None:
    """D-0512-A-MIRA-PARTE-O-GESTO-EM-DUAS-BARRAS: o número único gravado vira H = V, uma vez.

    A tabela é a da leitura (`sensibilidade_da_mira_nova`): o que a pessoa sentia não muda.
    """
    import inspect
    import json

    from hefesto_dualsense4unix.profiles.schema import sensibilidade_da_mira_nova

    antiga = {"destino": "analogico_direito", "sensibilidade": 9, "eixo_horizontal": "yaw",
              "zona_morta_graus_s": 7.0, "teto_graus_s": 220.0, "gatilho": None}
    velho = Profile(name="Velho", match=MatchAny(type="any")).model_dump(mode="json")
    velho["movimento"] = antiga
    velho["controllers"] = {"aabbcc000001": {"movimento": {**antiga, "sensibilidade": 3}},
                            "aabbcc000002": {"movimento": {**antiga, "sensibilidade": 6}},
                            "aabbcc000003": {"sensores": {}}}
    (tmp_path / "velho.json").write_text(json.dumps(velho), encoding="utf-8")
    novo = Profile(name="Novo", match=MatchAny(type="any")).model_dump(mode="json")
    novo["movimento"] = {"destino": "analogico_direito", "sensibilidade_h": 2,
                         "sensibilidade_v": 9}
    (tmp_path / "novo.json").write_text(json.dumps(novo), encoding="utf-8")
    bytes_do_novo = (tmp_path / "novo.json").read_bytes()
    sentido_antes = Profile.model_validate(velho)

    assert loader.a_mira_antiga_vai_aos_dois_eixos(tmp_path) == ["velho.json"]
    gravado = json.loads((tmp_path / "velho.json").read_text(encoding="utf-8"))
    for secao, numero in ((gravado["movimento"], 9),
                          (gravado["controllers"]["aabbcc000001"]["movimento"], 3),
                          (gravado["controllers"]["aabbcc000002"]["movimento"], 6)):
        esperado = sensibilidade_da_mira_nova(numero)
        assert (secao["sensibilidade_h"], secao["sensibilidade_v"]) == (esperado, esperado)
        assert "sensibilidade" not in secao and "teto_graus_s" not in secao
        assert secao["zona_morta_graus_s"] == 7.0
    assert gravado["controllers"]["aabbcc000003"] == {"sensores": {}}
    assert Profile.model_validate(gravado) == sentido_antes, "o que a pessoa sentia mudou"
    assert list((tmp_path / ".historico").rglob("*")), "a versão de antes não foi guardada"

    depois = (tmp_path / "velho.json").read_bytes()
    assert loader.a_mira_antiga_vai_aos_dois_eixos(tmp_path) == []
    assert (tmp_path / "velho.json").read_bytes() == depois, "regravou uma segunda vez"
    assert (tmp_path / "novo.json").read_bytes() == bytes_do_novo
    assert "a_mira_antiga_vai_aos_dois_eixos()" in inspect.getsource(loader._maybe_seed_presets)
