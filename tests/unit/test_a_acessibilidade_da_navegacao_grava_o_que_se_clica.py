"""A janela Acessibilidade da Navegação grava o que se clica.

A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-O-QUE-SE-CLICA-01. A janela nasceu apagada (18 `inert`, 28
`disabled`, nenhum gesto) com o motor e o IPC prontos. Agora cada linha que tem motor leva
`data-gesto`; o clique mexe num rascunho que a tela pinta, e o «Guardar» grava o que mudou: com
«Em todo perfil» aceso, no padrão do computador (e o serviço reaplica o perfil); apagado, no
`perfil.ativacao.set` e no `perfil.analogicos.set` da peça do «Para»; o giroscópio, no `mira.set`.
Só a linha «Trocar de lado com», que nenhum motor atende, segue apagada, com a dica.

Estas provas usam o servidor do produto de verdade (o `IpcServer` com o `ProfileManager`), num
diretório de perfis isolado: o que o gesto grava é lido de volta do disco.

MORDIDAS (rodadas e relatadas na entrega): arrancar um `data-gesto` do gerador, tirar o `grava`
do «Guardar» do gesto, o «Guardar» que manda o campo errado e o gesto que grava antes do
«Guardar» reprovam.
"""

from __future__ import annotations

import asyncio
import pathlib
import re
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
MOCKUP = RAIZ / "mockup" / "06-navegacao.html"
_P1, _P2, _P3, _P4 = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03",
                      "aa:bb:cc:00:00:04")
_CHAVE_DO_P2 = _P2.replace(":", "")
PAGINA = "06-navegacao.html"


def _janela() -> str:
    bruto = MOCKUP.read_text(encoding="utf-8")
    sem = re.sub(r"<(style|script)\b[^>]*>.*?</\1>", "", bruto, flags=re.S)
    inicio = sem.index('id="acessibilidade"')
    return sem[inicio:sem.index("</body>", inicio)]


def _pacotes() -> Any:
    import hefesto_dualsense4unix

    interface = str(pathlib.Path(hefesto_dualsense4unix.__file__).parent / "interface")
    if interface not in sys.path:
        sys.path.insert(0, interface)
    import pacotes
    import pacotes.a06_navegacao as a06

    a06._AC_RASCUNHO.clear()
    a06._AC_ESCOPO.clear()
    a06._AC_QUEM["uniq"] = ""
    return pacotes, a06


class _Ponte:
    """A ponte do gesto sobre o servidor do produto: cada `resultado` chega ao handler real."""

    def __init__(self, servidor: Any) -> None:
        self.servidor = servidor
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, **params: Any) -> Any:
        self.chamadas.append((metodo, dict(params)))
        if metodo not in self.servidor._handlers:
            return {"status": "metodo_ausente"}
        return asyncio.run(self.servidor._handlers[metodo](dict(params)))

    def profile_reaplicar(self, nome: str, **params: Any) -> Any:
        return self.resultado("profile.reaplicar", name=nome, **params)

    def chamar(self, metodo: str, **params: Any) -> Any:
        self.chamadas.append((metodo, dict(params)))
        return None

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"o gesto da Acessibilidade chamou `{nome}`, que não é do desenho")


def _servidor(tmp_path: pathlib.Path) -> Any:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.manager import ProfileManager
    from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile
    from hefesto_dualsense4unix.testing import FakeController

    controle = FakeController(transport="bt")  # type: ignore[arg-type]
    controle.primary_uniq = _P1  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle)
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(controller=controle, store=daemon.store, profile_manager=gerente,
                         socket_path=tmp_path / "ac.sock", daemon=daemon)
    daemon._ipc_server = servidor
    perfil = Profile(name="Ensaio", match=MatchAny(type="any"))
    save_profile(perfil)
    servidor.store.set_active_profile(perfil.name)
    return servidor


def _do_disco(nome: str = "Ensaio") -> Any:
    from hefesto_dualsense4unix.profiles.loader import load_profile

    return load_profile(nome)


def _vale(nome: str = "Ensaio") -> Any:
    """O perfil como o serviço o aplica: o arquivo com o padrão do computador por baixo."""
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import carregar_o_que_vale

    return carregar_o_que_vale(nome)


def _do_computador(secao: str) -> Any:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador

    return getattr(o_computador().global_, secao, None)


class _Mesa:
    def __init__(self, tmp_path: pathlib.Path) -> None:
        self.pacotes, self.a06 = _pacotes()
        self.servidor = _servidor(tmp_path)
        self.ponte = _Ponte(self.servidor)
        lugares = [{"uniq": _P1, "pref": "p1", "nome": "Um", "jogador": 1, "is_primary": True},
                   {"uniq": _P2, "pref": "p2", "nome": "Dois", "jogador": 2},
                   {"uniq": _P3, "pref": "p3", "nome": "Três", "jogador": 3},
                   {"uniq": _P4, "pref": "p4", "nome": "Quatro", "jogador": 4}]
        self.ctx = self.pacotes.Contexto(
            state={"active_profile": "Ensaio"}, mesa=lugares, conectados=lugares, estados={})

    def clica(self, gesto: str, **o: Any) -> dict[str, Any]:
        fn = self.pacotes.gesto_da_pagina(PAGINA, gesto)
        assert fn is not None, f"o gesto {gesto!r} não tem dono"
        return fn(self.ctx, o, self.ponte) or {}

    def liga(self, campo: str, chip: str) -> dict[str, Any]:
        return self.clica("ac-liga", ac=campo, v=chip)

    def passo(self, campo: str, sentido: str, vezes: int = 1) -> None:
        for _ in range(vezes):
            self.clica("ac-passo", ac=campo, v=sentido)

    def pintura(self) -> dict[str, str]:
        return self.a06._pinta_acessibilidade(self.ctx)


def test_toda_linha_com_motor_tem_gesto_e_so_a_sem_motor_segue_apagada() -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    a janela acende, menos o que o motor não atende.
    """
    tela = _janela()
    linhas = tela.split('<div class="ac2"')[1:]
    assert len(linhas) == 17, len(linhas)
    apagadas = [linha for linha in linhas if "inert" in linha.split('<div class="ac2"')[0]
                or "opacity:.4" in linha[:40]]
    assert len(apagadas) == 1 and "Trocar de lado com" in apagadas[0], apagadas
    assert tela.count(" inert") == 1, "só a linha sem motor fica inerte"
    for tag in re.findall(r"<(?:button|select|input)\b[^>]*>", tela):
        if "disabled" in tag:
            assert "data-gesto" not in tag, tag
        else:
            assert "data-gesto" in tag or 'href="#"' in tag or "tn-x" in tag, (
                f"um controle vivo da Acessibilidade ficou sem gesto: {tag}")
    rodape = tela[tela.index('class="tn-rod"'):]
    for rotulo, gesto in (("Voltar ao padrão", "ac-padrao"), ("Guardar", "ac-guarda")):
        tag = re.search(rf'<button[^>]*data-gesto="{gesto}"[^>]*>{rotulo}</button>', rodape)
        assert tag and "aria-disabled" not in tag.group(0), f"o «{rotulo}» não está vivo"
    assert re.search(r'<a class="btn" href="#" data-gesto="ac-cancela">Cancelar</a>', rodape)
    assert "aria-disabled" not in tela and "disabled" not in re.sub(
        r'<select class="campo-linha" disabled>', "", tela)


def test_todo_gesto_e_todo_endereco_da_janela_tem_dono() -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    página e pacote falam dos mesmos nomes.
    """
    pacotes, a06 = _pacotes()
    tela = _janela()
    for gesto in set(re.findall(r'data-gesto="(ac-[a-z]+)"', tela)):
        assert pacotes.gesto_da_pagina(PAGINA, gesto) is not None, gesto
    ctx = pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})
    enderecos = set(re.findall(r'data-campo="(ac-[^"]+)"', tela))
    pintados = set(a06._pinta_acessibilidade(ctx))
    assert pintados <= enderecos, sorted(pintados - enderecos)
    assert enderecos <= pintados, sorted(enderecos - pintados)


def test_clicar_so_mexe_no_rascunho_e_o_guardar_grava_o_que_mudou(tmp_path: pathlib.Path) -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    o L1 alterna e o tremor de 120 ms chegam ao perfil.
    """
    m = _Mesa(tmp_path)
    eco = m.liga("ativacao.alternar", "l1")
    assert eco["mesa"]["ac-ativacao-alternar-l1"] == "sim"
    m.passo("ativacao.repique_ms", "+", 12)
    assert m.pintura()["ac-ativacao-repique_ms"] == "120"
    assert m.ponte.chamadas == [], "um clique foi ao Hefesto antes do «Guardar»"
    assert _do_disco().ativacao is None
    m.clica("ac-guarda")
    metodos = [metodo for metodo, _ in m.ponte.chamadas]
    assert "profile.reaplicar" in metodos and "perfil.ativacao.set" not in metodos, metodos
    ativacao = _vale().ativacao
    assert ativacao.alternar == ["l1"] and ativacao.repique_ms == 120
    assert _do_computador("ativacao").repique_ms == 120  # (noqa-acento)
    assert m.a06._AC_RASCUNHO == {}
    assert m.pintura()["ac-ativacao-alternar-l1"] == "sim"


def test_cada_controle_manda_o_campo_certo(tmp_path: pathlib.Path) -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    os doze ajustes do perfil chegam ao disco.
    """
    m = _Mesa(tmp_path)
    m.liga("ativacao.repetir", "direcional")
    m.liga("ativacao.travar", "r2")
    m.passo("ativacao.longo_ms", "+", 3)
    m.passo("ativacao.duplo_ms", "-", 1)
    m.passo("ativacao.repete_apos_ms", "+", 2)
    m.passo("ativacao.repete_por_segundo", "+", 4)
    m.passo("ativacao.aperto_minimo_ms", "+", 5)
    m.clica("ac-liga", ac="ativacao.ps_travado_ms")
    m.passo("analogicos.zona_morta", "+", 2)
    m.passo("analogicos.sensibilidade", "-", 2)
    m.clica("ac-escolhe", ac="analogicos.curva", v="precisa")
    m.liga("analogicos.inverter", "y")
    m.clica("ac-escolhe", ac="analogicos.mao", v="direita")
    m.clica("ac-guarda")
    ativacao, analogicos = _vale().ativacao, _vale().analogicos
    assert ativacao.repetir == ["dpad_up", "dpad_down", "dpad_left", "dpad_right"]
    assert ativacao.travar == ["r2"]
    assert (ativacao.longo_ms, ativacao.duplo_ms, ativacao.repete_apos_ms) == (800, 200, 700)
    assert (ativacao.repete_por_segundo, ativacao.aperto_minimo_ms) == (10, 50)
    assert ativacao.ps_travado_ms == 600
    assert (analogicos.zona_morta, analogicos.sensibilidade) == (10, 90)
    assert analogicos.curva == "precisa"
    assert analogicos.inverter == ["ly", "ry"] and analogicos.mao == "direita"
    assert analogicos.trocar is False


def test_um_botao_um_modo_e_a_mao_e_a_troca_se_excluem(tmp_path: pathlib.Path) -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    o botão que muda de modo sai do outro, na mesma volta.
    """
    m = _Mesa(tmp_path)
    m.liga("ativacao.alternar", "l1")
    m.clica("ac-guarda")
    m.liga("ativacao.travar", "l1")
    assert m.pintura()["ac-ativacao-alternar-l1"] == ""
    assert m.pintura()["ac-ativacao-travar-l1"] == "sim"
    m.clica("ac-guarda")
    ativacao = _vale().ativacao
    assert ativacao.alternar == [] and ativacao.travar == ["l1"]
    m.clica("ac-escolhe", ac="analogicos.mao", v="esquerda")
    m.liga("analogicos.trocar", "lados")
    assert m.pintura()["ac-analogicos-mao"] == "desligada"
    m.clica("ac-escolhe", ac="analogicos.mao", v="esquerda")
    assert m.pintura()["ac-analogicos-trocar-lados"] == ""


def test_o_pedido_que_o_perfil_recusa_sobe_dito_e_o_rascunho_fica(tmp_path: pathlib.Path) -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    botão com dois modos diz qual e não some.
    """
    m = _Mesa(tmp_path)
    asyncio.run(m.servidor._handlers["perfil.ativacao.set"](
        {"longo": {"cross": "circle"}}))
    m.ponte.chamadas.clear()
    m.liga("ativacao.alternar", "cross")
    with pytest.raises(RuntimeError, match="cross"):
        m.clica("ac-guarda")
    assert m.a06._AC_RASCUNHO, "o rascunho sumiu junto com a recusa"
    assert m.ponte.chamadas == [], "a seção inválida foi ao Hefesto"


def test_voltar_ao_padrao_enche_o_rascunho_e_so_o_guardar_devolve_a_fabrica(
    tmp_path: pathlib.Path,
) -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    «Voltar ao padrão» só vale depois do «Guardar».
    """
    m = _Mesa(tmp_path)
    m.liga("ativacao.alternar", "r1")
    m.passo("analogicos.zona_morta", "+", 3)
    m.clica("ac-guarda")
    assert _vale().analogicos.zona_morta == 15
    m.clica("ac-padrao")
    assert _vale().analogicos.zona_morta == 15, "o «Voltar ao padrão» gravou sem o «Guardar»"
    assert m.pintura()["ac-analogicos-zona_morta"] == "0"
    m.clica("ac-guarda")
    ativacao, analogicos = _vale().ativacao, _vale().analogicos
    assert ativacao is None or ativacao.alternar == []
    assert analogicos is None or analogicos.zona_morta == 0


def test_cancelar_larga_o_rascunho(tmp_path: pathlib.Path) -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    o «Cancelar» e o «fechar» devolvem o que o perfil diz.
    """
    m = _Mesa(tmp_path)
    m.liga("ativacao.alternar", "l2")
    assert m.pintura()["ac-ativacao-alternar-l2"] == "sim"
    m.clica("ac-cancela")
    assert m.pintura()["ac-ativacao-alternar-l2"] == ""
    assert m.ponte.chamadas == [] and _do_disco().ativacao is None
    assert _do_computador("ativacao") is None  # (noqa-acento)


def test_em_todo_perfil_aceso_vale_em_todo_perfil_e_apagado_so_na_peca_do_para(
    tmp_path: pathlib.Path,
) -> None:
    """D-2611-EM-TODO-PERFIL-GRAVA-NO-PADRAO-DO-COMPUTADOR:
    aceso, o «Guardar» vale num perfil que a janela nunca viu; apagado, só na peça do «Para».
    """
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.schema import (
        MatchAny,
        Profile,
        ProfileAtivacaoConfig,
    )

    save_profile(Profile(name="Outro", match=MatchAny(type="any")))
    m = _Mesa(tmp_path)
    m.liga("ativacao.alternar", "l1")
    m.clica("ac-guarda")
    assert _vale("Outro").ativacao.alternar == ["l1"], "o «Em todo perfil» ficou só no ativo"
    assert _vale().ativacao.alternar == ["l1"] and not _vale().controllers
    eco = m.clica("ac-escopo")
    assert eco["mesa"]["ac-todo-perfil"] == "" and eco["mesa"]["ac-todo-perfil-txt"] == "Não"
    m.liga("ativacao.alternar", "r1")
    m.clica("ac-guarda")
    assert m.ponte.chamadas[-1][1]["uniq"] == _P1
    assert _vale("Outro").ativacao.alternar == ["l1"], "a escolha da peça vazou para todo perfil"
    dele = (_do_disco().controllers or {})["aabbcc000001"]
    assert dele.ativacao.alternar == ["l1", "r1"]
    assert m.pintura()["ac-ativacao-alternar-r1"] == "sim"
    ensaio = _do_disco()
    propria = ProfileAtivacaoConfig(alternar=[], travar=["l2"])
    save_profile(ensaio.model_copy(update={
        "ativacao": propria, "controllers": None}))  # (noqa-acento)
    m.clica("ac-escopo")
    m.liga("ativacao.alternar", "l2")
    m.clica("ac-guarda")
    assert _vale().ativacao.alternar == ["l2"] and _vale().ativacao.travar == []
    assert _vale("Outro").ativacao.alternar == ["l2"]
    assert _do_disco().ativacao.alternar == ["l2"], "o perfil com a seção dele não recebeu"
    assert "profile.reaplicar" in [metodo for metodo, _ in m.ponte.chamadas[-3:]]


def test_em_todo_perfil_o_botao_que_muda_de_modo_sai_do_outro_no_computador(
    tmp_path: pathlib.Path,
) -> None:
    """D-2611-EM-TODO-PERFIL-GRAVA-NO-PADRAO-DO-COMPUTADOR:
    o perfil ativo que esconde o «Botão que trava» do computador não deixa o L1 em dois modos lá.
    """
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile, ProfileAtivacaoConfig

    save_profile(Profile(name="Outro", match=MatchAny(type="any")))
    m = _Mesa(tmp_path)
    m.liga("ativacao.travar", "l1")
    m.clica("ac-guarda")
    propria = ProfileAtivacaoConfig(travar=[])
    save_profile(_do_disco().model_copy(update={"ativacao": propria}))  # (noqa-acento)
    assert m.pintura()["ac-ativacao-travar-l1"] == ""
    m.liga("ativacao.alternar", "l1")
    m.clica("ac-guarda")
    outro = _vale("Outro").ativacao
    assert outro.alternar == ["l1"] and outro.travar == [], "o L1 ficou em dois modos no computador"


def test_o_giroscopio_vai_ao_mira_set_do_controle_do_para(tmp_path: pathlib.Path) -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    o giro e o gatilho chegam ao `mira.set` da peça.
    """
    m = _Mesa(tmp_path)
    m.clica("ac-escolhe", ac="giro.lado", v="analogico_esquerdo")
    m.clica("ac-escolhe", ac="giro.gatilho", v="l2")
    m.clica("ac-guarda")
    metodo, pedido = m.ponte.chamadas[-1]
    assert metodo == "mira.set"
    assert pedido == {"uniq": _P1, "ligada": True, "lado": "analogico_esquerdo", "gatilho": "l2"}


def test_sem_controle_o_giro_nao_finge_guardar(tmp_path: pathlib.Path) -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    sem controle o giroscópio recusa dizendo.
    """
    m = _Mesa(tmp_path)
    m.ctx.mesa.clear()
    m.ctx.conectados.clear()
    m.clica("ac-escolhe", ac="giro.lado", v="analogico_direito")
    with pytest.raises(RuntimeError, match="controle"):
        m.clica("ac-guarda")
    assert m.ponte.chamadas == []


def test_o_clique_que_nao_diz_o_ajuste_ou_o_valor_recusa(tmp_path: pathlib.Path) -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    o `data-ac` e o `data-v` são conferidos.
    """
    m = _Mesa(tmp_path)
    for gesto, o in (("ac-liga", {}), ("ac-liga", {"ac": "ativacao.alternar", "v": "xis"}),
                     ("ac-passo", {"ac": "ativacao.longo_ms", "v": "?"}),
                     ("ac-escolhe", {"ac": "analogicos.curva", "v": "torta"}),
                     ("ac-escolhe", {"ac": "analogicos.mao", "v": "nenhuma"})):
        with pytest.raises(ValueError):
            m.clica(gesto, **o)


def test_as_faixas_da_janela_sao_as_do_perfil() -> None:
    """D-2611-A-ACESSIBILIDADE-DA-NAVEGACAO-GRAVA-NO-GUARDAR:
    o passo nunca sai da faixa que o perfil aceita.
    """
    from hefesto_dualsense4unix.profiles.schema import (
        ProfileAnalogicosConfig,
        ProfileAtivacaoConfig,
    )

    a06 = _pacotes()[1]
    for chave, (_passo, minimo, maximo, _un) in a06.AC_PASSOS.items():
        secao, _, campo = chave.partition(".")
        ativa = secao == "ativacao"  # (noqa-acento)
        modelo = ProfileAtivacaoConfig if ativa else ProfileAnalogicosConfig
        padrao = modelo().model_dump()
        modelo.model_validate({**padrao, campo: minimo})
        modelo.model_validate({**padrao, campo: maximo})
        with pytest.raises(ValueError):
            modelo.model_validate({**padrao, campo: maximo + 1})
        assert a06.AC_DE_FABRICA[chave] == padrao[campo], chave


def _chave(uniq: str) -> str:
    return uniq.replace(":", "")


def test_o_para_tem_um_chip_por_controle_ligado_com_a_borda_do_plastico() -> None:
    """D-0512-O-PARA-DA-ACESSIBILIDADE-TEM-UM-CHIP-POR-CONTROLE: um chip por controle, com gesto."""
    tela = _janela()
    para = tela[tela.index('data-bloco="para-quem"'):tela.index('class="chave-jogo')]
    chips = re.findall(r'<span class="chip plastico[^"]*"[^>]*>', para)
    from hefesto_dualsense4unix.interface.monta import CONECTADOS

    assert len(chips) == len(CONECTADOS) >= 2, chips
    for chip, lugar in zip(chips, CONECTADOS, strict=True):
        assert 'data-gesto="ac-quem"' in chip and f'data-v="{lugar["pref"]}"' in chip, chip
        assert "--plastico:#" in chip, f"o chip sem a cor do plástico: {chip}"
    assert sum(" on" in c for c in chips) == 1
    pagina = MOCKUP.read_text(encoding="utf-8")
    assert '<a class="btn roxo" href="#acessibilidade" data-gesto="ac-abre">' in pagina


def test_o_p3_abre_a_janela_e_guarda_so_na_peca_dele(tmp_path: pathlib.Path) -> None:
    """D-0512-O-PARA-DA-ACESSIBILIDADE-TEM-UM-CHIP-POR-CONTROLE: a janela é de quem a abriu."""
    m = _Mesa(tmp_path)
    m.clica("ac-abre", pelo="p3")
    assert ' on" ' in m.a06.chips_de_quem_navega(m.ctx.mesa, m.a06._controle_da_janela(m.ctx)) \
        .split('data-v="p3"')[0].rsplit("<span", 1)[-1]
    m.clica("ac-escopo")
    m.liga("ativacao.alternar", "l1")
    m.clica("ac-escolhe", ac="giro.lado", v="analogico_direito")
    m.clica("ac-guarda")
    dele = (_do_disco().controllers or {})
    assert dele[_chave(_P3)].ativacao.alternar == ["l1"]
    assert _chave(_P1) not in dele, "a peça do P1 mudou com a janela do P3"
    assert ("mira.set", {"uniq": _P3, "ligada": True, "lado": "analogico_direito"}) in \
        m.ponte.chamadas


def test_pelo_mouse_a_janela_abre_no_primario(tmp_path: pathlib.Path) -> None:
    m = _Mesa(tmp_path)
    m.clica("ac-quem", v="p4")
    m.clica("ac-abre", pelo="")
    assert m.a06._controle_da_janela(m.ctx) == _P1


def test_a_troca_de_chip_guarda_o_rascunho_e_o_guardar_grava_os_dois(
    tmp_path: pathlib.Path,
) -> None:
    m = _Mesa(tmp_path)
    m.clica("ac-abre", pelo="p2")
    m.clica("ac-escopo")
    m.liga("ativacao.alternar", "r1")
    m.clica("ac-quem", v="p4")
    assert m.pintura()["ac-ativacao-alternar-r1"] == "", "o rascunho do P2 vazou para o P4"
    assert m.pintura()["ac-todo-perfil"] == "sim", "o «Em todo perfil» do P2 vazou para o P4"
    m.clica("ac-escopo")
    m.liga("ativacao.travar", "l2")
    m.clica("ac-quem", v="p2")
    assert m.pintura()["ac-ativacao-alternar-r1"] == "sim", "o rascunho do P2 se perdeu na troca"
    assert m.ponte.chamadas == []
    m.clica("ac-guarda")
    dele = _do_disco().controllers or {}
    assert dele[_chave(_P2)].ativacao.alternar == ["r1"]
    assert dele[_chave(_P4)].ativacao.travar == ["l2"]
    assert m.a06._AC_RASCUNHO == {}


def test_o_cancelar_descarta_o_rascunho_de_todo_controle(tmp_path: pathlib.Path) -> None:
    m = _Mesa(tmp_path)
    m.clica("ac-quem", v="p2")
    m.liga("ativacao.alternar", "r1")
    m.clica("ac-quem", v="p3")
    m.liga("ativacao.alternar", "l1")
    m.clica("ac-cancela")
    m.clica("ac-guarda")
    assert m.ponte.chamadas == [] and _do_disco().ativacao is None
    m.clica("ac-quem", v="p2")
    assert m.pintura()["ac-ativacao-alternar-r1"] == ""


def test_o_chip_de_quem_nao_esta_ligado_recusa(tmp_path: pathlib.Path) -> None:
    m = _Mesa(tmp_path)
    with pytest.raises(ValueError):
        m.clica("ac-quem", v="p9")



PAGINA_DO_PELO = """<!doctype html><meta charset="utf-8"><body>
<a class="btn roxo" href="#acessibilidade" data-gesto="ac-abre">Acessibilidade</a>
<script>
  window.recebidos = [];
  window.webkit = {messageHandlers: {hefesto: {postMessage: function(m){
    const o = JSON.parse(m); if (o.gesto) window.recebidos.push(o.gesto + ':' + o.pelo);
  }}}};
</script></body>"""


def test_a_carga_diz_qual_controle_abriu_a_janela(tmp_path: pathlib.Path) -> None:
    """O X da Interna leva o assento de quem apertou no ``pelo``; o mouse leva vazio."""
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    chrome = pathlib.Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("sem o Chrome do sistema: a régua não tem motor")
    playwright = pytest.importorskip("playwright.sync_api")
    arquivo = tmp_path / "pelo.html"
    arquivo.write_text(PAGINA_DO_PELO, encoding="utf-8")
    with playwright.sync_playwright() as pw:
        motor = pw.chromium.launch(executable_path=str(chrome), args=["--no-sandbox"])
        try:
            pg = motor.new_page(viewport={"width": 800, "height": 600})
            pg.goto(arquivo.as_uri())
            assert pg.evaluate(hv.BOOTSTRAP) == "ok"
            pg.evaluate("() => { " + hv.NAV_INSTALAR + " }")
            pg.click("a")
            endereco = pg.evaluate("() => JSON.parse(window.__hefNav.ler()).caixas[0].endereco")
            pg.evaluate("(e) => window.__hefNav.aplicar("
                        "[{op: 'clicar', endereco: e, pref: 'p3'}], [])", endereco)
            pg.click("a")
            assert pg.evaluate("window.recebidos") == ["ac-abre:", "ac-abre:p3", "ac-abre:"]
        finally:
            motor.close()
