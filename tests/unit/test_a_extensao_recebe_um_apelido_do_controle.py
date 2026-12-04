"""A extensão recebe um apelido do controle, e nada do que a porta entrega leva o ``uniq`` nem
forma de endereço: resposta, evento ou erro (A-EXTENSAO-RECEBE-UM-APELIDO-DO-CONTROLE-01 e
O-ENDERECO-DO-CONTROLE-NAO-SAI-PELA-PORTA-EM-RESPOSTA-EVENTO-NEM-ERRO-01).

MORDIDAS (26/11/2026 e 03/12/2026): o ``na_linha`` trocando só o valor da chave ``uniq`` (o
resultado, o erro, o evento e o controle que saiu); o escritor da fixture em ``{"status": "ok"}``
(``aplicado_em`` com o apelido); o ``_enviar`` sem a marca de quem não se apresentou; o achador
sem consumir o escape; o ``_despachar`` sem a volta (a luz no controle certo); o supervisor sem
``apelidos``; o ``_enviar`` que entrega a linha crua quando a porta não tem ``apelidos``; o
achador sem os doze hex colados (04/12/2026: o controle que acaba de chegar sai cru).
"""
from __future__ import annotations

import ast
import asyncio
import json
import os
import re
import textwrap
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.mods import porta as porta_mod
from hefesto_dualsense4unix.mods import supervisor as sup
from hefesto_dualsense4unix.mods.instalador import Lugares
from hefesto_dualsense4unix.mods.porta import (
    _ESCRITAS,
    APELIDO_SEM_EXTENSAO,
    PREFIXO_DO_APELIDO,
    Apelidos,
    Porta,
    chave_dos_apelidos,
    sem_endereco,
)
from tests.unit import test_as_modificacoes_rodam_fora_do_daemon as _base

_Cliente, curto = _base._Cliente, _base.curto
UM, DOIS, TRES = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03"
SEM_FORMA = "controle-sem-endereço"
MESA = [UM, DOIS, TRES, SEM_FORMA]
ADAPTADOR = "02:fe:00:00:00:0a"
COLADOS = ("aabbcc0000a1", "aabbcc0000a2", "000000000012")
FORMA_DE_ENDERECO = re.compile(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}")
LER_A_CONEXAO = "ler:conexao"  # (noqa-acento)
PERMISSOES = [LER_A_CONEXAO, *(f"escrever:{canal}" for canal, _m, _t in _ESCRITAS.values())]
TOMA: dict[str, dict[str, Any]] = {
    "luz.set": {"rgb": [1, 2, 3]},
    "vibracao.set": {"fraco": 10, "forte": 20},
    "gatilho.set": {"lado": "direito", "modo": "Feedback", "params": [3, 8]},
}
SOLTA: dict[str, dict[str, Any]] = {
    "luz.set": {"rgb": [0, 0, 0]},
    "vibracao.set": {"fraco": 0, "forte": 0},
    "gatilho.set": {"lado": "direito", "modo": "Off"},
}
Pedir = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


class _Cena:
    """A porta com quatro controles e o escritor que responde como o serviço: o controle que
    recebeu a escrita vai em ``aplicado_em``; o que soltou ou não está ligado, em
    ``guardado_em``; com ``erro``, a frase do serviço cita o controle."""

    def __init__(self, com_apelidos: bool = True) -> None:
        self.com_apelidos = com_apelidos
        self.ligados = list(MESA)
        self.escritas: list[tuple[str, dict[str, Any]]] = []
        self.erro = False
        self.porta: Porta | None = None

    async def escritor(self, metodo: str, pedido: dict[str, Any]) -> Any:
        self.escritas.append((metodo, pedido))
        alvo = pedido["uniq"]
        if self.erro:
            raise ValueError(f"{metodo}: o controle {alvo} não está ligado")
        palavra = "escreveu" if alvo in self.ligados and not pedido.get("soltar") else "registrado"
        aplicado_em, guardado_em = IpcHandlersMixin._destinos_por_uniq(palavra, alvo)
        return {"status": "ok", "aplicado_em": aplicado_em, "guardado_em": guardado_em}

    def controles(self) -> list[dict[str, Any]]:
        return [{"uniq": u, "jogador": n} for n, u in enumerate(self.ligados, 1)]

    async def abrir(self, curto: Path, chave: Path) -> Porta:
        fonte = tv.FonteDeFora(tv.Teto(), modo_de=lambda _u: tv.MODO_DUALSENSE)
        porta = Porta(curto / "mods.sock", EventBus(), escritor=self.escritor,
                      o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: UM,
                      controles=self.controles, arbitro=lambda: fonte,
                      apelidos=Apelidos(lambda: chave_dos_apelidos(chave),
                                        lambda: list(self.ligados))
                      if self.com_apelidos else None)
        await porta.iniciar()
        porta.registrar("ficha-a", "ext-a", os.getpid(), PERMISSOES)
        porta.registrar("ficha-b", "ext-b", os.getpid(), PERMISSOES)
        self.porta = porta
        return porta


def _correr(curto: Path, roteiro: Callable[[_Cena, Any, Pedir, list[str]], Awaitable[Any]],
            *, ficha: str = "ficha-a", cena: _Cena | None = None,
            chave: Path | None = None) -> Any:
    """Abre a porta, apresenta ``ficha`` e roda o roteiro com os apelidos da lista lida."""
    async def corrida() -> Any:
        mesa = cena or _Cena()
        porta = await mesa.abrir(curto, chave or curto / "chave")
        cliente = _Cliente(curto / "mods.sock")

        async def pedir(metodo: str, params: dict[str, Any]) -> dict[str, Any]:
            return await asyncio.to_thread(cliente.pedir, metodo, params)

        try:
            await pedir("mod.ola", {"ficha": ficha})
            lida = await pedir("controles.lista", {})
            return await roteiro(mesa, cliente, pedir,
                                 [c["uniq"] for c in lida["result"]["controles"]])
        finally:
            cliente.fechar()
            await porta.parar()

    return asyncio.run(corrida())


def _lista(curto: Path, chave: Path, ficha: str) -> list[str]:
    async def roteiro(_m: _Cena, _c: Any, _p: Pedir, apelidos: list[str]) -> list[str]:
        return apelidos

    lida: list[str] = _correr(curto, roteiro, ficha=ficha, chave=chave)
    return lida


def _limpa(linha: str) -> None:
    assert not FORMA_DE_ENDERECO.search(linha), linha
    assert not any(uniq in linha for uniq in MESA), linha


def test_cada_extensao_tem_o_seu_apelido_e_ele_sobrevive_ao_reinicio(curto: Path) -> None:
    """D-2611-O-APELIDO-DO-CONTROLE-SAI-DE-UMA-CHAVE-DA-CASA."""
    chave = curto / "config" / "mods-apelidos.chave"
    da_a, da_b = _lista(curto, chave, "ficha-a"), _lista(curto, chave, "ficha-b")
    assert len(da_a) == len(MESA) and len(set(da_a)) == len(MESA)
    assert all(a.startswith(PREFIXO_DO_APELIDO) for a in [*da_a, *da_b])
    assert set(da_a).isdisjoint(da_b)
    assert _lista(curto, chave, "ficha-a") == da_a, "o apelido mudou ao reabrir a porta"
    assert chave.stat().st_mode & 0o777 == 0o600


def test_nada_que_vai_a_extensao_tem_forma_de_endereco(curto: Path) -> None:
    """Para cada escrita da tabela e para cada um dos quatro controles: o resultado de tomar,
    o de soltar e o erro do serviço; e o evento com o controle em lista, em chave de
    dicionário e no meio de um texto. Método novo na tabela entra sozinho e cobra o pedido."""
    assert set(TOMA) == set(SOLTA) == set(_ESCRITAS), "falta o pedido de um método de escrita"

    async def roteiro(mesa: _Cena, cliente: Any, pedir: Pedir,
                      apelidos: list[str]) -> list[str]:
        linhas: list[str] = []
        for metodo in _ESCRITAS:
            for n, apelido in enumerate(apelidos):
                tomada = await pedir(metodo, {"uniq": apelido, **TOMA[metodo]})
                assert tomada["result"]["aplicado_em"] == [apelido], (metodo, n, tomada)
                solta = await pedir(metodo, {"uniq": apelido, **SOLTA[metodo]})
                assert "error" not in solta, (metodo, n, solta)
                mesa.erro = True
                recusa = await pedir(metodo, {"uniq": apelido, **TOMA[metodo]})
                mesa.erro = False
                assert apelido in recusa["error"]["message"], (metodo, n, recusa)
                linhas += [json.dumps(r, ensure_ascii=False) for r in (tomada, solta, recusa)]
        assert any(p.get("soltar") for _m, p in mesa.escritas), "nenhum soltar chegou ao serviço"
        assert mesa.porta is not None
        for uniq in MESA:
            assert mesa.porta._avisar_a("ext-a", "teste", {
                "uniq": DOIS, "aplicado_em": [uniq], "por_controle": {uniq: 1},
                "frase": f"o controle {uniq} saiu\n{uniq}", "caixa": uniq.upper()})
            linhas.append((await asyncio.to_thread(cliente.arquivo.readline)).decode())
        return linhas

    linhas = _correr(curto, roteiro)
    assert len(linhas) == len(_ESCRITAS) * len(MESA) * 3 + len(MESA)
    for linha in linhas:
        _limpa(linha)
        json.loads(linha)
    evento = json.loads(linhas[-len(MESA)])["params"]["dados"]
    um = evento["aplicado_em"][0]
    assert um.startswith(PREFIXO_DO_APELIDO) and list(evento["por_controle"]) == [um]
    assert evento["frase"] == f"o controle {um} saiu\n{um}" and evento["caixa"] == um


def test_a_luz_com_o_apelido_chega_ao_controle_certo(curto: Path) -> None:
    """O apelido que sai em ``aplicado_em`` é o da extensão que pediu, igual ao da lista lida
    por essa extensão e diferente do da outra; lido dali, serve de ``uniq`` no pedido seguinte."""
    cena = _Cena()

    async def roteiro(_m: _Cena, _c: Any, pedir: Pedir, apelidos: list[str]) -> list[str]:
        for n, apelido in enumerate(apelidos):
            feita = await pedir("luz.set", {"uniq": apelido, "rgb": [1, 2, 3]})
            assert feita["result"]["aplicado_em"] == [apelido], (n, feita)
            assert feita["result"]["guardado_em"] == []
            de_novo = await pedir("luz.set", {
                "uniq": feita["result"]["aplicado_em"][0], "rgb": [4, 5, 6]})
            assert de_novo["result"]["aplicado_em"] == [apelido], (n, de_novo)
        return apelidos

    da_a = _correr(curto, roteiro, cena=cena)
    assert [p["uniq"] for m, p in cena.escritas if m == "led.set"] == [
        u for u in MESA for _ in range(2)], cena.escritas
    cena.escritas.clear()
    da_b = _correr(curto, roteiro, ficha="ficha-b", cena=cena)
    assert set(da_a).isdisjoint(da_b)
    assert [p["uniq"] for m, p in cena.escritas if m == "led.set"] == [
        u for u in MESA for _ in range(2)], cena.escritas


def test_o_controle_que_saiu_e_o_endereco_de_fora_saem_como_apelido(curto: Path) -> None:
    """D-0312-O-ENDERECO-DESCONHECIDO-SAI-COMO-APELIDO-E-NAO-COMO-ERRO: o controle que saiu
    volta em ``guardado_em`` com o apelido que a extensão já tinha, e o endereço que nunca foi
    de controle (o de um adaptador) sai como um apelido que não volta a nada."""
    async def roteiro(mesa: _Cena, cliente: Any, pedir: Pedir,
                      apelidos: list[str]) -> list[str]:
        mesa.ligados.remove(TRES)
        guardada = await pedir("luz.set", {"uniq": apelidos[2], "rgb": [1, 2, 3]})
        assert guardada["result"]["aplicado_em"] == [], guardada
        assert guardada["result"]["guardado_em"] == [apelidos[2]], guardada
        assert mesa.escritas[-1][1]["uniq"] == TRES
        assert mesa.porta is not None
        assert mesa.porta._avisar_a("ext-a", "teste", {"adaptador": ADAPTADOR})
        evento = (await asyncio.to_thread(cliente.arquivo.readline)).decode()
        de_fora = json.loads(evento)["params"]["dados"]["adaptador"]
        assert de_fora.startswith(PREFIXO_DO_APELIDO) and de_fora not in apelidos, evento
        perdido = await pedir("luz.set", {"uniq": de_fora, "rgb": [1, 2, 3]})
        assert mesa.escritas[-1][1]["uniq"] == de_fora, perdido
        return [json.dumps(guardada), evento, json.dumps(perdido)]

    for linha in _correr(curto, roteiro):
        _limpa(linha)


def test_quem_nao_se_apresentou_recebe_a_marca_fixa(curto: Path) -> None:
    async def corrida() -> str:
        porta = await _Cena().abrir(curto, curto / "chave")
        cliente = _Cliente(curto / "mods.sock")
        try:
            pedido = {"jsonrpc": "2.0", "id": f"pedido de {UM}", "method": "controles.lista"}
            cliente.sock.sendall(json.dumps(pedido).encode() + b"\n")
            linha: bytes = await asyncio.to_thread(cliente.arquivo.readline)
            return linha.decode()
        finally:
            cliente.fechar()
            await porta.parar()

    linha = asyncio.run(corrida())
    _limpa(linha)
    assert json.loads(linha)["id"] == f"pedido de {APELIDO_SEM_EXTENSAO}", linha


def test_a_troca_nao_quebra_o_escape_do_json(tmp_path: Path) -> None:
    """O trecho com forma de endereço que começa dentro de um escape do JSON (``\\b``,
    ``\\f``, ``\\u001f``) não é trocado pela metade, e o ``uniq`` sem forma de endereço sai
    trocado como palavra inteira, até colado num escape; a palavra maior que o contém fica."""
    apelidos = Apelidos(lambda: chave_dos_apelidos(tmp_path / "chave"), lambda: list(MESA))
    sem_forma = apelidos.de("ext-a", SEM_FORMA)
    cauda = UM[1:] + ":22"
    textos = {
        "\b" + cauda: "\ba:" + apelidos.de("ext-a", cauda[2:]),
        "\f" + cauda: "\fa:" + apelidos.de("ext-a", cauda[2:]),
        "\x1f" + cauda: "\x1fa:" + apelidos.de("ext-a", cauda[2:]),
        "barra \\" + UM: "barra \\" + apelidos.de("ext-a", UM),
        f'aspas "{UM}"': f'aspas "{apelidos.de("ext-a", UM)}"',
        f"linha\n{SEM_FORMA}\t{SEM_FORMA}": f"linha\n{sem_forma}\t{sem_forma}",
        f"{SEM_FORMA}-2 e x{SEM_FORMA}": f"{SEM_FORMA}-2 e x{SEM_FORMA}",
    }
    linha = json.dumps({"textos": list(textos), **{t: 1 for t in textos}}, ensure_ascii=False)
    saida = json.loads(apelidos.na_linha("ext-a", linha.encode()))
    assert saida["textos"] == list(textos.values())
    assert list(saida)[1:] == list(textos.values())


def test_o_controle_que_acaba_de_chegar_sai_trocado_na_forma_do_servico(
        tmp_path: Path, monkeypatch: Any) -> None:
    """O ``uniq`` do serviço são doze hex colados (``norm_mac``): o controle que chega entre duas
    leituras da lista sai trocado já na primeira linha, em chave e em texto, com o apelido que a
    lista dará, com letra ou só com algarismos; o número de doze algarismos que não é controle e
    o hex maior ou colado a um traço (o fim de um UUID) ficam como estão."""
    monkeypatch.setattr(porta_mod, "VALIDADE_DOS_CONTROLES_S", 3600.0)
    ligados = [COLADOS[0]]
    apelidos = Apelidos(lambda: chave_dos_apelidos(tmp_path / "chave"), lambda: list(ligados))
    apelidos.na_linha("ext-a", b"{}")
    ligados += COLADOS[1:]
    linha = json.dumps({"dados": {u: {"jogador": n} for n, u in enumerate(ligados, 1)},
                        "frase": f"{COLADOS[1].upper()} chegou", "ns": 123456000000,
                        "fica": f"x-{COLADOS[1]} {COLADOS[1]}0"}).encode()
    saida = json.loads(apelidos.na_linha("ext-a", linha))
    esperados = [apelidos.de("ext-a", u) for u in ligados]
    assert list(saida["dados"]) == esperados, saida
    assert saida["frase"] == f"{esperados[1]} chegou", saida
    assert saida["ns"] == 123456000000 and saida["fica"] == f"x-{COLADOS[1]} {COLADOS[1]}0"
    assert sem_endereco(json.dumps([COLADOS[1], COLADOS[1].upper()]).encode()) == json.dumps(
        [APELIDO_SEM_EXTENSAO] * 2).encode()


def test_o_apelido_guardado_antes_do_reinicio_ainda_acha_o_controle(tmp_path: Path) -> None:
    chave = tmp_path / "chave"
    guardado = Apelidos(lambda: chave_dos_apelidos(chave)).de("ext-a", DOIS)
    depois = Apelidos(lambda: chave_dos_apelidos(chave), lambda: [UM, DOIS])
    assert depois.uniq_de("ext-a", guardado) == DOIS
    assert depois.uniq_de("ext-b", guardado) == guardado, "o apelido de outra extensão não vale"
    assert depois.de("ext-a", "todos") == "todos" and depois.de("ext-a", "") == ""


def test_o_texto_num_campo_uniq_nao_faz_a_volta_crescer(tmp_path: Path) -> None:
    """O que uma extensão publica num ``uniq`` chega às outras pelo ``_enviar``: a volta guarda só
    os controles de verdade, e o serviço não cresce com o que a extensão inventa."""
    apelidos = Apelidos(lambda: chave_dos_apelidos(tmp_path / "chave"), lambda: [UM, DOIS])
    for n in range(500):
        apelidos.na_linha("ext-b", json.dumps({"uniq": f"inventado-{n}"}).encode())
    assert apelidos.uniq_de("ext-b", apelidos.de("ext-b", DOIS)) == DOIS
    assert len(apelidos._de_volta) == 2


def test_a_porta_do_servico_da_apelidos(tmp_path: Path) -> None:
    lg = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                 registro=tmp_path / "config" / "mods.json", estado=tmp_path / "estado.json")

    async def escritor(_metodo: str, _pedido: dict[str, Any]) -> Any:
        return {}

    supervisor = sup.Supervisor(
        EventBus(), lugares=lg, porta=tmp_path / "mods.sock", escritor=escritor,
        o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: UM)
    apelidos = supervisor.porta.apelidos
    assert apelidos is not None
    assert apelidos.de("ext-a", UM).startswith(PREFIXO_DO_APELIDO)
    assert (tmp_path / "config" / sup.CHAVE_DOS_APELIDOS).is_file()


def test_a_porta_sem_apelidos_falha_fechada(curto: Path) -> None:
    """A porta montada sem ``apelidos`` não tem como apelidar e não entrega a linha como veio: a
    lista, o resultado e o erro de cada escrita e o evento saem com a marca fixa no lugar de todo
    trecho com forma de endereço."""
    async def roteiro(mesa: _Cena, cliente: Any, pedir: Pedir, lidos: list[str]) -> list[str]:
        assert lidos.count(APELIDO_SEM_EXTENSAO) == 3, lidos
        linhas = [json.dumps(lidos)]
        for metodo in _ESCRITAS:
            linhas.append(json.dumps(await pedir(metodo, {"uniq": UM, **TOMA[metodo]})))
            mesa.erro = True
            linhas.append(json.dumps(await pedir(metodo, {"uniq": DOIS, **TOMA[metodo]})))
            mesa.erro = False
        assert mesa.porta is not None and mesa.porta._avisar_a("ext-a", "teste", {
            "uniq": UM, "aplicado_em": [DOIS], "frase": f"o controle {TRES} saiu"})
        linhas.append((await asyncio.to_thread(cliente.arquivo.readline)).decode())
        return linhas

    linhas = _correr(curto, roteiro, cena=_Cena(com_apelidos=False))
    assert len(linhas) == 2 * len(_ESCRITAS) + 2
    for linha in linhas:
        assert not FORMA_DE_ENDERECO.search(linha), linha
    assert APELIDO_SEM_EXTENSAO in linhas[1] and APELIDO_SEM_EXTENSAO in linhas[2], linhas[1:3]


def _e_a_porta(funcao: ast.expr, da_porta: set[str]) -> bool:
    """A chamada é a ``Porta`` do serviço: pelo nome, ou pelo módulo ``mods.porta`` importado
    (a ``Porta`` do kit da extensão é outra classe)."""
    if isinstance(funcao, ast.Name):
        return funcao.id == "Porta"
    return (isinstance(funcao, ast.Attribute) and funcao.attr == "Porta"
            and isinstance(funcao.value, ast.Name) and funcao.value.id in da_porta)


def _montagens_sem_apelidos(raiz: Path) -> tuple[list[str], list[str]]:
    """Cada chamada a ``Porta(...)`` sob ``raiz``, no código e no texto de um roteiro que roda
    noutro processo, e as que não passam ``apelidos`` por nome (só por ``**`` ou com ``None``),
    mais o import da ``Porta`` com outro nome."""
    montagens: list[str] = []
    sem: list[str] = []
    for arquivo in sorted(raiz.rglob("*.py")):
        fonte = arquivo.read_text(encoding="utf-8")
        if "Porta" not in fonte:
            continue
        arvore = ast.parse(fonte)
        arvores = [(0, arvore)]
        da_porta = {a.asname or a.name for no in ast.walk(arvore) if isinstance(no, ast.ImportFrom)
                    and no.module == "hefesto_dualsense4unix.mods" for a in no.names
                    if a.name == "porta"}
        for no in ast.walk(arvore):
            if isinstance(no, ast.Constant) and isinstance(no.value, str) and "Porta(" in no.value:
                try:
                    arvores.append((no.lineno - 1, ast.parse(textwrap.dedent(no.value))))
                except SyntaxError:
                    continue
        for desvio, raiz_da_arvore in arvores:
            for no in ast.walk(raiz_da_arvore):
                lugar = f"{arquivo.relative_to(raiz)}:{desvio + getattr(no, 'lineno', 0)}"
                if isinstance(no, ast.ImportFrom) and any(
                        a.name == "Porta" and a.asname for a in no.names):
                    sem.append(f"{lugar} importa a Porta com outro nome")
                if not isinstance(no, ast.Call) or not _e_a_porta(no.func, da_porta):
                    continue
                montagens.append(lugar)
                dado = [k.value for k in no.keywords if k.arg == "apelidos"]
                if not dado or (isinstance(dado[0], ast.Constant) and dado[0].value is None):
                    sem.append(f"{lugar} monta a porta sem apelidos")
    return montagens, sem


def test_todo_lugar_do_servico_que_monta_a_porta_da_apelidos() -> None:
    """Toda chamada a ``Porta(...)`` no código do serviço passa ``apelidos`` por nome, nunca
    ``None`` nem por ``**``: sem eles, a porta falha fechada e a extensão recebe a marca fixa no
    lugar de cada controle. Nenhum arquivo importa a ``Porta`` com outro nome."""
    montagens, sem = _montagens_sem_apelidos(Path(sup.__file__).resolve().parents[1])
    assert montagens, "nenhum lugar do serviço monta a porta: a régua não lê nada"
    assert not sem, sem


def test_todo_teste_monta_a_porta_como_o_servico() -> None:
    """Todo teste monta a ``Porta`` com ``apelidos``, como o serviço: o teste que cobra o ``uniq``
    cru da porta sem apelidos é o vazamento escrito. Só a falha fechada desta seção monta sem
    eles, por expressão (``_Cena(com_apelidos=False)``); quem mede a entrega usa
    ``tests/unit/apelidos_de_mentira.py``."""
    montagens, sem = _montagens_sem_apelidos(Path(__file__).resolve().parents[1])
    assert len(montagens) > 40, f"a régua leu {len(montagens)} montagens: perdeu os testes"
    assert not sem, sem
