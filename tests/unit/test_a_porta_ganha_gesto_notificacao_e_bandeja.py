from __future__ import annotations

import asyncio
import json
import os
import pathlib
import re
import shutil
import socket
import sys
import tempfile
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

from hefesto_dualsense4unix.core import acoes_do_gesto as ag
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.manifesto import (
    Manifesto,
    ManifestoRecusadoError,
    gestos_das_extensoes,
    ler_manifesto,
    o_que_a_permissao_deixa,
    permissao_valida,
)
from hefesto_dualsense4unix.mods.porta import EVENTO_DO_GESTO, Porta
from hefesto_dualsense4unix.utils import maquina as mq
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from tests.unit.test_mouse_e_teclado import CONTROLES
from tests.unit.test_mouse_e_teclado import _daemon_k18 as _daemon

MOD = "luz"
TOKEN = ag.ato_da_extensao(MOD)
PAGINA = RAIZ / "src/hefesto_dualsense4unix/interface/paginas/06-navegacao.html"


def _bruto(**extra: Any) -> dict[str, Any]:
    return {"id": MOD, "nome": "Luz da sala", "versao": "0.1", "api": ">=1,<3",  # (noqa-acento)
            "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["luz.py"]},
            "permissoes": ["gesto"], "gesto": {"rotulo": "Acender a luz"},  # (noqa-acento)
            **extra}


def test_o_manifesto_aceita_o_gesto_com_a_permissao() -> None:
    m = Manifesto.model_validate(_bruto())
    assert m.gesto is not None and m.gesto.rotulo == "Acender a luz"
    assert permissao_valida("gesto")
    assert o_que_a_permissao_deixa("gesto") != "gesto", "a permissão nova não tem a frase do sim"


def _sem(campo: str) -> Any:
    return lambda d: d.pop(campo)


@pytest.mark.parametrize(("mexer", "frase"), [
    (lambda d: d.update(permissoes=[]), "o gesto pede a permissão gesto"),
    (_sem("gesto"), "a permissão gesto pede o bloco gesto"),
    (lambda d: d.update(tipos=["tema"], tema={}, processo=None) or d.pop("processo"),
     "pede o bloco processo"),
    (lambda d: d["gesto"].update(rotulo="Acender <b>a luz</b>"), "marcação"),
    (lambda d: d["gesto"].update(rotulo="Acender\na luz"), "caractere de controle"),
    (lambda d: d["gesto"].update(rotulo="Acender‮a luz"), "caractere de controle"),
    (lambda d: d["gesto"].update(rotulo="   "), "uma linha de texto"),
    (lambda d: d["gesto"].update(rotulo="A" * 31), "gesto.rotulo"),
    (lambda d: d["gesto"].update(combo=["ps", "cross"]), "gesto.combo"),
])
def test_o_manifesto_torto_e_recusado(tmp_path: pathlib.Path, mexer: Any, frase: str) -> None:
    bruto = _bruto()
    mexer(bruto)
    (tmp_path / "hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    with pytest.raises(ManifestoRecusadoError) as recusa:
        ler_manifesto(tmp_path)
    assert frase in recusa.value.frase, recusa.value.frase


@pytest.fixture
def lar(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[instalador.Lugares]:
    lg = instalador.Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                            registro=tmp_path / "config" / "mods.json",
                            estado=tmp_path / "run" / "mods-estado.json")
    monkeypatch.setattr(instalador.Lugares, "do_xdg", classmethod(lambda cls: lg))
    a06._A_MAQUINA = None
    yield lg
    a06._A_MAQUINA = None


def _instalar(lg: instalador.Lugares, mod_id: str = MOD, *, ligada: bool = True,
              aceitas: tuple[str, ...] = ("gesto",), **extra: Any) -> None:
    pasta = lg.codigo / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    bruto = {**_bruto(**extra), "id": mod_id}
    (pasta / "hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    registro = instalador.ler_registro(lg.registro)
    registro[mod_id] = instalador.Entrada(
        id=mod_id, nome=bruto["nome"], versao="0.1", origem="local", endereco=str(pasta),
        permissoes_aceitas=list(aceitas), ligada=ligada)
    instalador.gravar_registro(lg.registro, registro)


def _tirar(lg: instalador.Lugares, mod_id: str = MOD) -> None:
    registro = instalador.ler_registro(lg.registro)
    registro.pop(mod_id)
    instalador.gravar_registro(lg.registro, registro)
    shutil.rmtree(lg.codigo / mod_id)


def _opcoes_da_lista(chave: str = "ps_l3") -> list[tuple[str, str, str]]:
    import pacotes

    ctx = pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})
    blocos = a06.pacote(ctx)["blocos"]
    miolo = blocos[f'select[data-gesto="acao-do-gesto"][data-linha="{chave}"]']
    return [(g, v, t) for g, v, t in re.findall(
        r'<optgroup label="([^"]*)"><option value="([^"]*)">([^<]*)</option></optgroup>', miolo)]


def test_o_ato_aparece_e_some_na_lista_da_06(lar: instalador.Lugares) -> None:
    assert _opcoes_da_lista() == []
    _instalar(lar)
    assert gestos_das_extensoes() == ({"mod": MOD, "nome": "Luz da sala",
                                       "rotulo": "Acender a luz"},)
    for chave in ag.TODOS_OS_GESTOS:
        if chave != ag.GESTO_DO_PS:
            assert _opcoes_da_lista(chave) == [("Luz da sala", TOKEN, "Acender a luz")], chave
    _instalar(lar, "outra", aceitas=())
    assert [v for _g, v, _t in _opcoes_da_lista()] == [TOKEN], "sem o «sim», o gesto não vale"
    _instalar(lar, ligada=False)
    assert _opcoes_da_lista() == [], "a desligada ainda oferece o gesto"
    _instalar(lar)
    assert _opcoes_da_lista() != []
    _tirar(lar)
    assert _opcoes_da_lista() == [], "a removida ainda oferece o gesto"


def test_o_nome_e_o_rotulo_saem_escapados(lar: instalador.Lugares) -> None:
    _instalar(lar, nome="Luz & <sala>", gesto={"rotulo": "Piscar & \"já\""})
    miolo = a06._blocos_dos_gestos()['select[data-gesto="acao-do-gesto"][data-linha="ps_l3"]']
    assert '<optgroup label="Luz &amp; &lt;sala&gt;">' in miolo, miolo
    assert ">Piscar &amp; \"já\"</option>" in miolo, miolo
    assert "<sala>" not in miolo


def test_sem_extensao_a_lista_e_a_da_pagina_publicada() -> None:
    doc = PAGINA.read_text(encoding="utf-8")
    vistas = re.findall(r'<select\b[^>]*data-gesto="acao-do-gesto"[^>]*data-linha="([^"]+)"[^>]*>'
                        r"(.*?)</select>", doc, re.S)
    assert {c for c, _m in vistas} == set(ag.TODOS_OS_GESTOS) - {ag.GESTO_DO_PS}
    for chave, miolo in vistas:
        assert a06.opcoes_da_lista_do_gesto(chave) == miolo.replace(" selected", ""), chave


class _Ponte:
    def __init__(self) -> None:
        self.declarados: list[dict[str, Any]] = []

    def machine_declare(self, dados: dict[str, Any]) -> bool:
        self.declarados.append(dados)
        return bool(mq.gravar_maquina(dados))

    def escolher_arquivo(self, *_a: Any, **_k: Any) -> None:
        raise AssertionError("o gesto da extensão abriu o seletor do script")


def _clicar(ponte: _Ponte, chave: str, valor: str, rotulo: str = "Acender a luz") -> None:
    fn = getattr(a06.acao_do_gesto, "__wrapped__", a06.acao_do_gesto)
    fn(SimpleNamespace(state={}), {"linha": chave, "rotulo": rotulo, "valor": valor}, ponte)


def test_escolher_o_ato_na_lista_grava_o_token(lar: instalador.Lugares) -> None:
    _instalar(lar)
    ponte = _Ponte()
    _clicar(ponte, "ps_l3", TOKEN)
    assert ponte.declarados == [{"gestos": {"ps_l3": {"faz": TOKEN}}}]
    assert mq.carregar_maquina().gestos["ps_l3"].faz == TOKEN
    a06._A_MAQUINA = None
    assert a06._o_que_os_gestos_fazem()[a06.PREFIXO_DO_GESTO + "ps_l3"] == TOKEN
    with pytest.raises(ValueError):
        _clicar(ponte, "ps_l3", ag.ato_da_extensao("ninguem"))
    with pytest.raises(ValueError):
        _clicar(ponte, ag.GESTO_DO_PS, TOKEN)
    assert len(ponte.declarados) == 1, "o ato de extensão fora da lista foi gravado"


def test_a_extensao_desligada_volta_o_gesto_a_nada(lar: instalador.Lugares) -> None:
    _instalar(lar)
    assert mq.gravar_maquina({"gestos": {"ps_l3": {"faz": TOKEN}, "ps_cross": {"faz": TOKEN}}})
    maquina = mq.carregar_maquina()
    assert ag.tabela(maquina, {MOD})["ps_l3"].faz == TOKEN
    assert ag.tabela(maquina, set())["ps_l3"].faz == ag.NADA
    assert ag.tabela(maquina, set())["ps_cross"].faz == ag.NADA
    assert ag.tabela(maquina)["ps_l3"].faz == TOKEN, "sem a lista, a tabela guarda o gravado"
    a06._A_MAQUINA = None
    assert a06._o_que_os_gestos_fazem()[a06.PREFIXO_DO_GESTO + "ps_l3"] == TOKEN
    _instalar(lar, ligada=False)
    pintado = a06._o_que_os_gestos_fazem()
    assert pintado[a06.PREFIXO_DO_GESTO + "ps_l3"] == ag.rotulo(ag.NADA)
    assert pintado[a06.PREFIXO_DO_GESTO + "ps_cross"] == ag.rotulo(ag.NADA)
    assert pintado[a06.PREFIXO_DA_VALIDADE + "ps_cross"] == "sim", "o gesto novo sumiu da tabela"
    _tirar(lar)
    assert a06._o_que_os_gestos_fazem()[a06.PREFIXO_DO_GESTO + "ps_l3"] == ag.rotulo(ag.NADA)


def test_a_maquina_guarda_so_o_ato_de_extensao_bem_formado() -> None:
    assert mq.MaquinaConfig.model_validate({"gestos": {"ps_l3": {"faz": TOKEN}}})
    prefixo = ag.PREFIXO_DA_EXTENSAO
    for torto in (prefixo, prefixo + "../x", prefixo + "Luz", prefixo + "a" * 33):
        with pytest.raises(ValueError):
            mq.MaquinaConfig.model_validate({"gestos": {"ps_l3": {"faz": torto}}})
    with pytest.raises(ValueError, match="PS sozinho"):
        mq.MaquinaConfig.model_validate({"gestos": {ag.GESTO_DO_PS: {"faz": TOKEN}}})
    assert mq.gravar_maquina({"gestos": {"ps_l3": {"faz": TOKEN}}})
    caminho = mq.caminho_da_maquina()
    bruto = json.loads(caminho.read_text(encoding="utf-8"))
    bruto["gestos"][ag.GESTO_DO_PS] = {"faz": TOKEN}
    caminho.write_text(json.dumps(bruto), encoding="utf-8")
    forjada = mq.carregar_maquina()
    assert ag.tabela(forjada)[ag.GESTO_DO_PS].faz != TOKEN, "o PS sozinho tomou o ato forjado"
    assert ag.tabela(forjada)["ps_l3"].faz == TOKEN
    assert ag.combos_ativos({"gestos": {"ps_cross": {"faz": TOKEN}}})["ps_cross"] == ("ps", "cross")
    assert TOKEN not in ag.fabrica_da_maquina(None).values(), "o ato da extensão ganhou combo"


@pytest.fixture
def curto() -> Iterator[pathlib.Path]:
    base = "/var/tmp" if os.access("/var/tmp", os.W_OK) else None
    pasta = pathlib.Path(tempfile.mkdtemp(prefix="hg", dir=base))
    try:
        yield pasta
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


class _Extensao:

    def __init__(self, caminho: pathlib.Path, ficha: str) -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(str(caminho))
        self.arquivo = self.sock.makefile("rb")
        self.sock.sendall(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "mod.ola",
                                      "params": {"ficha": ficha}}).encode() + b"\n")
        resposta = json.loads(self.arquivo.readline())
        assert "result" in resposta, resposta

    def esperar_evento(self, segundos: float) -> dict[str, Any] | None:
        self.sock.settimeout(segundos)
        try:
            linha = self.arquivo.readline()
        except (TimeoutError, OSError):
            return None
        finally:
            self.sock.settimeout(None)
        return json.loads(linha) if linha else None

    def fechar(self) -> None:
        self.arquivo.close()
        self.sock.close()


async def _porta(curto: pathlib.Path, permissoes: list[str]) -> Porta:
    async def escritor(_metodo: str, _pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    porta = Porta(curto / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: CONTROLES[0][0],
                  apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha-luz", MOD, os.getpid(), permissoes)
    porta.registrar("ficha-outra", "outra", os.getpid(), ["gesto"])
    return porta


def _segurar(mgr: Any, botoes: tuple[str, ...], de: str, t0: float) -> None:
    mgr.observe(list(botoes), now=t0, de=de)
    mgr.observe(list(botoes), now=t0 + 0.2, de=de)
    mgr.observe([], now=t0 + 0.3, de=de)


MODOS = {
    hotkey.PONTE_DUALSENSE: (SimpleNamespace(flavor="dualsense"), "dualsense"),
    hotkey.PONTE_XBOX: (SimpleNamespace(flavor="xbox360"), "xbox"),
    hotkey.PONTE_MOUSE_TECLADO: (None, None),
}


@pytest.mark.parametrize("modo", list(MODOS))
def test_o_aperto_de_cada_controle_chega_a_extensao(curto: pathlib.Path, modo: str,
                                                    lar: instalador.Lugares) -> None:
    _instalar(lar)

    async def corrida() -> list[dict[str, Any]]:
        porta = await _porta(curto, ["gesto"])
        luz = await asyncio.to_thread(_Extensao, curto / "mods.sock", "ficha-luz")
        outra = await asyncio.to_thread(_Extensao, curto / "mods.sock", "ficha-outra")
        d = _daemon({"ps_l3": {"faz": TOKEN}})
        d._mods_supervisor = SimpleNamespace(porta=porta)
        d._gamepad_device, d.config.gamepad_caminho = MODOS[modo]
        assert hotkey.ponte_atual(d) == modo
        hotkey.start_hotkey_manager(d)
        chegados: list[dict[str, Any]] = []
        try:
            for i, (mac, _via, _n) in enumerate(CONTROLES):
                _segurar(d._hotkey_manager, ("ps", "l3"), mac, t0=float(i))
                chegou = await asyncio.to_thread(luz.esperar_evento, 2.0)
                assert chegou is not None, f"o gesto do controle {mac} não chegou"
                chegados.append(chegou["params"])
            vazou = await asyncio.to_thread(outra.esperar_evento, 0.3)
            assert vazou is None, f"a outra extensão recebeu o gesto: {vazou}"
        finally:
            luz.fechar()
            outra.fechar()
            await porta.parar()
        return chegados

    chegados = asyncio.run(corrida())
    assert [c["nome"] for c in chegados] == [EVENTO_DO_GESTO] * 4
    assert [c["dados"] for c in chegados] == [
        {"mod": MOD, "jogador": n, "transporte": via} for _mac, via, n in CONTROLES]
    assert not any("aa:bb:cc" in json.dumps(c) for c in chegados), "o endereço saiu pela porta"


def test_sem_a_permissao_o_aperto_nao_chega(curto: pathlib.Path) -> None:
    async def corrida() -> None:
        porta = await _porta(curto, ["ler:acessorios.gesto"])
        luz = await asyncio.to_thread(_Extensao, curto / "mods.sock", "ficha-luz")
        try:
            assert porta.gesto(MOD, jogador=1, transporte="usb") is False
            assert porta.gesto("ninguem", jogador=1, transporte="usb") is False
            assert await asyncio.to_thread(luz.esperar_evento, 0.3) is None
        finally:
            luz.fechar()
            await porta.parar()

    asyncio.run(corrida())


def test_sem_a_extensao_na_porta_o_gesto_nao_faz_nada(lar: instalador.Lugares) -> None:
    _instalar(lar)
    d = _daemon({"ps_l3": {"faz": TOKEN}})
    atos = hotkey._AtosDoGesto(d)
    assert atos.fazer("ps_l3", atos.escolha("ps_l3"), CONTROLES[1][0]) is None
    assert d.chamados == []
    pedidos: list[tuple[str, Any, Any]] = []
    d._mods_supervisor = SimpleNamespace(porta=SimpleNamespace(
        gesto=lambda mod, *, jogador, transporte: pedidos.append((mod, jogador, transporte))))
    atos.fazer("ps_l3", atos.escolha("ps_l3"), CONTROLES[1][0])
    assert pedidos == [(MOD, 2, "bt")]


def test_no_modo_nativo_o_ato_da_extensao_espera(lar: instalador.Lugares) -> None:
    _instalar(lar)
    d = _daemon({"ps_l3": {"faz": TOKEN}})
    d._mods_supervisor, pedidos = _porta_que_anota()
    atos = hotkey._AtosDoGesto(d)
    d._native_mode = True
    for mac, _via, _n in CONTROLES:
        atos.fazer("ps_l3", atos.escolha("ps_l3"), mac)
    assert pedidos == [], f"no Modo Nativo a porta recebeu {pedidos}"
    d._native_mode = False
    atos.fazer("ps_l3", atos.escolha("ps_l3"), CONTROLES[3][0])
    assert pedidos == [MOD]


def _porta_que_anota() -> tuple[Any, list[str]]:
    pedidos: list[str] = []
    porta = SimpleNamespace(gesto=lambda mod, *, jogador, transporte: pedidos.append(mod) or True)
    return SimpleNamespace(porta=porta), pedidos


@pytest.mark.parametrize("caso", ["ninguem", "desligada", "sem-o-sim", "sem-gesto"])
def test_o_servico_so_atende_a_extensao_que_oferece_o_gesto(
        lar: instalador.Lugares, caso: str) -> None:
    _instalar(lar)
    if caso == "desligada":
        _instalar(lar, "outra", ligada=False)
    elif caso == "sem-o-sim":
        _instalar(lar, "outra", aceitas=())
    elif caso == "sem-gesto":
        _instalar(lar, "outra", permissoes=[], gesto=None)
    alvo = "ninguem" if caso == "ninguem" else "outra"
    d = _daemon({"ps_l3": {"faz": ag.ato_da_extensao(alvo)}, "ps_cross": {"faz": TOKEN}})
    d._mods_supervisor, pedidos = _porta_que_anota()
    atos = hotkey._AtosDoGesto(d)
    assert atos.escolha("ps_l3").faz == ag.NADA, caso
    assert atos.resumo()["ps_l3"] == ag.NADA
    atos.fazer("ps_l3", atos.escolha("ps_l3"), CONTROLES[0][0])
    atos.fazer("ps_cross", atos.escolha("ps_cross"), CONTROLES[0][0])
    assert pedidos == [MOD], f"{caso}: a porta recebeu {pedidos}"
