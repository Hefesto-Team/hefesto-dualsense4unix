from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import home_actions
from hefesto_dualsense4unix.app.actions.jogar import painel
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.daemon.subsystems.coop import PEDIDO_DE_RECONECTAR
from hefesto_dualsense4unix.integrations import registro_da_instalacao as rdi
from hefesto_dualsense4unix.interface import aba01, gerar, mesa_viva, onde, pacotes
from hefesto_dualsense4unix.interface.folha_da_casa import FOLHA_DA_CASA
from hefesto_dualsense4unix.interface.pacotes import a01_jogar as jogar
from hefesto_dualsense4unix.interface.pacotes import perfil
from hefesto_dualsense4unix.interface.pacotes import primeiros_passos as pp
from hefesto_dualsense4unix.mods import tema as temas
from tests.unit.apoio_a_conexoes_cabe_na_tela import _no_webkit

TRANSPORTES = ("usb", "bt")
JOGADORES = (1, 2, 3, 4)
MODOS = (modos.NO_SERVICO_DUALSENSE, modos.NO_SERVICO_XBOX, modos.NO_SERVICO_NAVEGACAO)
COM_PAD = (modos.NO_SERVICO_DUALSENSE, modos.NO_SERVICO_XBOX)
PAGINA = jogar.PAGINA
GRUPO = "o grupo hefesto (o acesso ao controle virtual)"
PREFIXO = home_actions.DIVERGENCIA_DO_PERFIL_PREFIXO

em_todo_controle = pytest.mark.parametrize(
    ("transporte", "jogador"), [(t, j) for t in TRANSPORTES for j in JOGADORES])


def _uniq(jogador: int) -> str:
    return f"aa:bb:cc:00:00:0{jogador}"


def _emulacao(modo: str) -> dict[str, Any]:
    if modo == modos.NO_SERVICO_NAVEGACAO:
        return {"enabled": False, "flavor": modos.NO_SERVICO_DUALSENSE}
    return {"enabled": True, "flavor": modo}


def _mesa(transporte: str = "usb", jogador: int = 1,
          modo: str = modos.NO_SERVICO_DUALSENSE, **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "connected": True,
        "native_mode": False,
        "paused": False,
        "gamepad_emulation": _emulacao(modo),
        "controllers": [{"uniq": _uniq(jogador), "connected": True, "is_primary": True,
                         "player_slot": jogador, "transport": transporte}],
    }
    base.update(extra)
    return base


def _textos(state: dict[str, Any]) -> list[str]:
    ctx = pacotes.Contexto(state=state, mesa=[], conectados=[], estados={})
    return [str(a["texto"]) for a in jogar.coluna_de_atencao(ctx)]


def _com_divergencia(transporte: str = "usb", jogador: int = 1, **extra: Any) -> dict[str, Any]:
    alarme = {"appid": "424242", "profile": "Ficticio03", "mascara_perfil": "xbox",
              "mascara_viva": "dualsense", "motivo": "jogo_aberto", "em_cena": True}
    alarme.update(extra)
    return _mesa(transporte, jogador, gamepad_emulation={
        "enabled": True, "flavor": "dualsense", "mascara_divergente": alarme})


def _da_origem(state: dict[str, Any]) -> list[str]:
    return [t for t in _textos(state) if t.startswith("Quem pôs")]


O_RECONECTAR_PEDE_O_RENASCER = "D-2012-O-RECONECTAR-COM-O-JOGO-ABERTO-RECRIA-OS-PADS-NA-ORDEM"

class _Ponte:
    def __init__(self, respostas: dict[str, Any] | None = None) -> None:
        self.respostas = respostas or {}
        self.chamadas: list[str] = []
        self.pedidos: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, **params: Any) -> Any:
        self.chamadas.append(metodo)
        self.pedidos.append((metodo, params))
        valor = self.respostas.get(metodo)
        if isinstance(valor, Exception):
            raise valor
        return valor

    def chamar(self, metodo: str, **_: Any) -> bool:
        self.chamadas.append(metodo)
        return True


@pytest.fixture(autouse=True)
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setattr(pp, "TELA", {**pp.TELA, "aberta": False, "decidido": False, "passo": 1,
                                     "calada": False, "entradas": False, "mapeando": False,
                                     "enviado": "", "aba": "", "sujo": True, "vez": 0,
                                     "calculado": None, "calculando": False})
    monkeypatch.setattr(rdi, "boot_de_agora", lambda raiz=None: "boot-a")
    for nome in ("mapear-comecar", "mapear-parar"):
        monkeypatch.setitem(pacotes.GESTOS, ("08-conexoes.html", nome), lambda ctx, o, p: None)
    return casa


def _instalar(reinicio: list[str], tmp_path: Path) -> None:
    raiz = tmp_path / "raiz"
    (raiz / "etc/udev/rules.d").mkdir(parents=True, exist_ok=True)
    (raiz / rdi.REGRA_DO_CABO).write_text("x")
    (raiz / rdi.REGRA_DO_VIRTUAL).write_text("x")
    registro = rdi.montar([], reinicio, [], "reiniciar" if reinicio else "pronto", raiz=raiz)
    registro.boot = "boot-a"
    rdi.gravar(registro)


def _gesto(nome: str, ponte: Any = None) -> Any:
    fn = pacotes.gesto_da_pagina(PAGINA, nome)
    assert fn is not None, nome
    return fn(pacotes.Contexto(state={}), {}, ponte)


def _com_um_controle(transporte: str = "usb", jogador: int = 1) -> pacotes.Contexto:
    controle = {"index": 0, "connected": True, "transport": transporte, "is_primary": True,
                "uniq": _uniq(jogador), "player": jogador, "player_slot": jogador,
                "battery_pct": 80}
    state = {"active_profile": "Padrão", "controllers": [controle]}
    mesa = mesa_viva.mesa_do_estado(state, {})
    return pacotes.Contexto(state=state, mesa=mesa, conectados=[controle], estados={},
                            externos=[{"nome": "externo"}], escolhido=mesa[0]["pref"])


def _secao() -> tuple[str, str]:
    fora = jogar.pacote(pacotes.Contexto(state={}))
    return (fora[jogar.CAMPO_DOS_PRIMEIROS_PASSOS],
            fora[jogar.CAMPO_DO_TEXTO_DOS_PRIMEIROS_PASSOS])


def _depois_do_fazer_depois(reinicio: list[str], tmp_path: Path) -> None:
    _instalar(reinicio, tmp_path)
    pp.conteudo(PAGINA)
    _gesto("bv-depois")


@pytest.mark.parametrize("fonte", [
    "home_actions.texto_do_desktop_sem_emulacao",
    "painel.aviso_do_grab_dobrado",
    "home_actions._reconciliar_gate_text",
    "painel.aviso_da_origem_do_modo",
])
def test_o_aviso_que_o_servico_publica_esta_na_lista_da_tela(fonte: str) -> None:
    assert fonte in {a.nome for a in painel.AVISOS_DA_TELA}
    assert callable(getattr(jogar, "_aviso_da_divergencia_de_mascara", None))


def test_todo_selo_esta_na_escada_da_gravidade() -> None:
    selos = [a.selo for a in painel.AVISOS_DA_TELA]
    selos += [str(a["selo"]) for a in jogar.coluna_de_atencao(
        pacotes.Contexto(state=_com_divergencia(), mesa=[], conectados=[], estados={}))]
    fora = [s for s in selos if s not in jogar.ORDEM_DA_GRAVIDADE and not s.startswith("+")]
    assert fora == [], f"selos fora da escada somem atrás do +N: {sorted(set(fora))}"


@em_todo_controle
@pytest.mark.parametrize(("modo", "mouse", "teclado", "fala"), [
    (modos.NO_SERVICO_NAVEGACAO, False, False, True),
    (modos.NO_SERVICO_NAVEGACAO, True, True, False),
    (modos.NO_SERVICO_DUALSENSE, False, False, False),
    (modos.NO_SERVICO_XBOX, False, False, False),
])
def test_so_o_desktop_sem_mouse_nem_teclado_avisa(
        transporte: str, jogador: int, modo: str, mouse: bool, teclado: bool, fala: bool) -> None:
    textos = _textos(_mesa(transporte, jogador, modo, mouse_emulation={"enabled": mouse},
                           keyboard_emulation={"enabled": teclado}))
    assert (home_actions.TEXTO_DESKTOP_SEM_MOUSE_NEM_TECLADO in textos) is fala
    for frase in (home_actions.TEXTO_DESKTOP_SEM_MOUSE, home_actions.TEXTO_DESKTOP_SEM_TECLADO):
        assert frase not in textos


@em_todo_controle
@pytest.mark.parametrize("modo", COM_PAD)
def test_o_grab_dobrado_diz_a_linha_e_o_porque(transporte: str, jogador: int, modo: str) -> None:
    textos = _textos(_mesa(transporte, jogador, modo, primary_grab_state="failed"))
    frase = next(t for t in textos if home_actions.AVISO_DE_GRAB_LINHA in t)
    assert home_actions.AVISO_DE_GRAB_PORQUE in frase


@em_todo_controle
@pytest.mark.parametrize(("extra", "porque"), [
    ({"primary_grab_state": "off"}, "só `failed` acende"),
    ({"primary_grab_state": "pending"}, "`pending` é quem ainda não abriu o dispositivo"),
    ({"primary_grab_state": "failed",
      "gamepad_emulation": {"enabled": False, "flavor": "dualsense"}},
     "sem gamepad do Hefesto não há segundo dispositivo para dobrar"),
    ({"primary_grab_state": "failed", "controllers": "saiu"},
     "controle que saiu da sala não dobra botão de jogo nenhum"),
    ({"primary_grab_state": "failed", "controllers": "secundario"}, "o aviso é do primário"),
])
def test_o_grab_dobrado_cala_quando_um_termo_muda(
        transporte: str, jogador: int, extra: dict[str, Any], porque: str) -> None:
    extra = dict(extra)
    caso = extra.get("controllers")
    if caso:
        extra["controllers"] = [{"uniq": _uniq(jogador), "transport": transporte,
                                 "connected": caso != "saiu", "is_primary": caso == "saiu"}]
    textos = _textos(_mesa(transporte, jogador, **extra))
    assert not any(home_actions.AVISO_DE_GRAB_LINHA in t for t in textos), porque


@em_todo_controle
@pytest.mark.parametrize("modo", MODOS)
def test_com_jogo_em_cena_a_dica_do_reconectar_aparece(
        transporte: str, jogador: int, modo: str) -> None:
    textos = _textos(_mesa(transporte, jogador, modo, game_signal={"authority": "game"}))
    assert home_actions.RECONCILIAR_JOGO_ABERTO_TEXT in textos


@pytest.mark.parametrize("sinal", [None, {}, {"authority": "desktop"}, {"authority": None}, "nada"])
def test_sem_jogo_em_cena_a_dica_cala(sinal: Any) -> None:
    assert home_actions.RECONCILIAR_JOGO_ABERTO_TEXT not in _textos(_mesa(game_signal=sinal))


@em_todo_controle
def test_a_divergencia_de_mascara_chega_a_coluna_sem_markup(transporte: str, jogador: int) -> None:
    textos = _textos(_com_divergencia(transporte, jogador))
    frase = next((t for t in textos if t.startswith(PREFIXO)), "")
    assert frase, "a divergência de máscara não chegou à coluna Atenção"
    assert "Ficticio03" in frase
    assert "você escolheu" not in frase
    assert not any("<span" in t or "</span>" in t for t in textos)


@em_todo_controle
def test_com_jogo_em_cena_quem_espera_e_o_perfil(transporte: str, jogador: int) -> None:
    textos = _textos({
        **_com_divergencia(transporte, jogador), "game_signal": {"authority": "game"}})
    frase = next((t for t in textos if t.startswith(PREFIXO)), "")
    assert "O perfil espera o jogo fechar; o modo escolhido aqui vale na hora." in frase
    assert "a escolha vale quando o jogo fechar" not in frase


@pytest.mark.parametrize(("emulacao", "porque"), [
    ({"mascara_divergente": {"mascara_perfil": "xbox", "mascara_viva": "xbox"}}, "máscaras iguais"),
    ({"mascara_divergente": {"mascara_perfil": None, "mascara_viva": "dualsense"}}, "falta ponta"),
    ({"mascara_divergente": {"mascara_perfil": "xbox", "mascara_viva": ""}}, "falta ponta"),
    ({"mascara_divergente": None, "mascara_divergencias": []}, "sem alarme"),
    ({"mascara_divergente": None, "mascara_divergencias": [
        {"appid": "1", "profile": "P", "mascara_perfil": "xbox", "mascara_viva": "dualsense",
         "motivo": "x", "em_cena": False}]}, "a lista irmã não acende"),
])
def test_a_divergencia_cala_sem_o_alarme_inteiro(emulacao: dict[str, Any], porque: str) -> None:
    alarme = emulacao.get("mascara_divergente")
    if alarme:
        emulacao = {**emulacao, "mascara_divergente": {
            "appid": "424242", "profile": "Ficticio03", "motivo": "jogo_aberto",
            "em_cena": True, **alarme}}
    state = _mesa(gamepad_emulation={"enabled": True, "flavor": "dualsense", **emulacao})
    assert not any(t.startswith(PREFIXO) for t in _textos(state)), porque


@em_todo_controle
def test_o_modo_ligado_pelo_perfil_se_declara(transporte: str, jogador: int) -> None:
    nativo = _mesa(transporte, jogador, native_mode=True, native_mode_origin="profile",
                   gamepad_emulation={"enabled": False, "flavor": "dualsense"})
    assert f"«{painel.ROTULO_DO_NATIVO_NA_ORIGEM}»" in _da_origem(nativo)[0]
    xbox = _mesa(transporte, jogador, mode_from_profile="gamepad",
                 gamepad_emulation={"enabled": True, "flavor": "xbox", "caminho": "xbox"})
    assert "«Xbox»" in _da_origem(xbox)[0]
    juntas = _mesa(transporte, jogador, native_mode=True, native_mode_origin="profile",
                   mode_from_profile="gamepad")
    assert painel.SEPARADOR_DA_ORIGEM in _da_origem(juntas)[0]


@pytest.mark.parametrize(("extra", "porque"), [
    ({}, "o estado normal não tem origem de perfil"),
    ({"native_mode": True, "native_mode_origin": "manual"}, "origem manual não é perfil"),
    ({"native_mode": False, "native_mode_origin": "profile"}, "sem o modo de pé não há o que dizer"),
    ({"mode_from_profile": "native"}, "o ramo do nativo já responde por isso"),
])
def test_a_origem_cala_quando_o_perfil_nao_ligou(extra: dict[str, Any], porque: str) -> None:
    assert _da_origem(_mesa(**extra)) == [], porque


@em_todo_controle
def test_o_reconectar_vai_na_ordem_e_o_numero_novo_nao_vira_recado(
        transporte: str, jogador: int) -> None:
    p = _Ponte({"coop.sync": {"status": "ok", "players": 3, "active": True},
                "identity.renumber": {"ok": True, "renumbered": {_uniq(jogador): 1, "bb": 2}}})
    ctx = pacotes.Contexto(state=_mesa(transporte, jogador), mesa=[], conectados=[], estados={})
    assert jogar.reconectar(ctx, {}, p) is None
    assert p.chamadas == ["coop.sync", "identity.renumber"]
    assert p.pedidos[0] == ("coop.sync", {PEDIDO_DE_RECONECTAR: True}), O_RECONECTAR_PEDE_O_RENASCER


def test_salvar_e_aplicar_reconciliam_sem_pedir_o_renascer_dos_pads(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(perfil, "o_radio_de_volta", lambda ctx: (0, 0))
    p = _Ponte({"coop.sync": {"status": "ok", "players": 2, "active": True},
                "identity.renumber": {"ok": True, "renumbered": {}}})
    ctx = pacotes.Contexto(state=_mesa(), mesa=[], conectados=[], estados={})
    perfil.a_volta_do_perfil(ctx, p)
    assert ("coop.sync", {}) in p.pedidos, O_RECONECTAR_PEDE_O_RENASCER
    assert all(PEDIDO_DE_RECONECTAR not in params for _, params in p.pedidos), (
        O_RECONECTAR_PEDE_O_RENASCER
    )


@pytest.mark.parametrize(("renumerar", "recado"), [
    ({"ok": False, "reason": "sessao_de_jogo_aberta"}, None),
    ({"ok": True, "renumbered": {}}, None),
    (RuntimeError("o daemon não respondeu"), painel._NAO_CONFERIU),
])
def test_o_acabamento_do_reconectar_so_fala_quando_nao_conferiu(
        renumerar: Any, recado: str | None) -> None:
    p = _Ponte({"coop.sync": {"players": 2}, "identity.renumber": renumerar})
    ctx = pacotes.Contexto(state=_mesa(), mesa=[], conectados=[], estados={})
    fora = jogar.reconectar(ctx, {}, p)
    assert (fora or {}).get("recado") == recado


def test_sem_o_primeiro_passo_o_reconectar_recusa_dizendo() -> None:
    p = _Ponte({"coop.sync": RuntimeError("o daemon não respondeu")})
    ctx = pacotes.Contexto(state=_mesa(), mesa=[], conectados=[], estados={})
    with pytest.raises(RuntimeError) as erro:
        jogar.reconectar(ctx, {}, p)
    frase = painel.RECONECTAR_SEM_SERVICO
    assert str(erro.value) == frase
    assert "identity.renumber" not in p.chamadas
    assert "não reconectei" not in frase.lower() and "nada" not in frase.lower()


def test_a_prova_do_reconectar_pede_o_corpo_e_nao_o_bool() -> None:
    prova = next(p for p in jogar.PROVAS if p["gesto"] == "reconectar")
    assert [c[0] for c in prova["chama"]] == ["resultado", "resultado"]
    assert "resultado" in jogar.PONTE


@pytest.mark.parametrize("transporte", TRANSPORTES)
def test_o_aviso_do_nativo_diz_o_nome_da_posicao_na_jogar(transporte: str) -> None:
    controles = [{"uniq": _uniq(j), "connected": True, "player_slot": j, "transport": transporte}
                 for j in (1, 2)]
    frase = painel.aviso_do_modo_nativo(_mesa(native_mode=True, controllers=controles))
    assert frase, "dois controles no nativo e o aviso calou"
    desligado = next(rot for chave, _modo, rot, _dica in aba01.INTERRUPTOR if chave == "desligado")
    assert f"«{desligado}»" in frase
    assert "Conexão Nativa" not in frase


@em_todo_controle
def test_sem_os_primeiros_passos_a_jogar_le_os_controles(transporte: str, jogador: int) -> None:
    assert _secao()[0] == jogar.PRIMEIROS_PASSOS_PRONTOS
    ctx = _com_um_controle(transporte, jogador)
    assert pacotes.contexto_da_aba(PAGINA, ctx) is ctx


@em_todo_controle
def test_o_fazer_depois_poe_a_secao_e_esvazia_os_controles(
        transporte: str, jogador: int, tmp_path: Path) -> None:
    _depois_do_fazer_depois([], tmp_path)
    assert _secao() == (jogar.PRIMEIROS_PASSOS_FALTANDO, pp.FALTA_MEDIR)
    vazio = pacotes.contexto_da_aba(PAGINA, _com_um_controle(transporte, jogador))
    assert vazio.state["controllers"] == [] and vazio.state["active_profile"] == "Padrão"
    assert (vazio.mesa, vazio.conectados, vazio.externos, vazio.escolhido) == ([], [], [], "")
    carga = pacotes.pacote_da_pagina(PAGINA, vazio) or {}
    assert not carga.get("cartoes") and _uniq(jogador) not in repr(carga)


def test_o_ja_medi_todas_conclui_e_os_controles_voltam(tmp_path: Path) -> None:
    _depois_do_fazer_depois([], tmp_path)
    _gesto("bv-medi-todas")
    assert _secao()[0] == jogar.PRIMEIROS_PASSOS_PRONTOS
    ctx = _com_um_controle()
    assert pacotes.contexto_da_aba(PAGINA, ctx) is ctx


def test_o_reinicio_entra_na_frase_e_nao_segura_a_secao(tmp_path: Path) -> None:
    _depois_do_fazer_depois([GRUPO], tmp_path)
    assert _secao() == (jogar.PRIMEIROS_PASSOS_FALTANDO, pp.FALTA_MEDIR_E_REINICIAR)
    pp.marcar(entradas=True)
    assert _secao()[0] == jogar.PRIMEIROS_PASSOS_PRONTOS


@pytest.mark.parametrize("gesto", ["modo-xbox", "modo-dualsense", "modo-navegacao", "hefesto"])
def test_os_gestos_da_jogar_esperam_os_primeiros_passos(gesto: str, tmp_path: Path) -> None:
    _depois_do_fazer_depois([], tmp_path)
    ponte = _Ponte()
    with pytest.raises(RuntimeError, match=pacotes.FRASE_DA_ESPERA):
        _gesto(gesto, ponte)
    assert ponte.chamadas == []


def test_concluidos_os_primeiros_passos_o_gesto_chega_ao_servico(tmp_path: Path) -> None:
    _depois_do_fazer_depois([], tmp_path)
    _gesto("bv-medi-todas")
    ponte = _Ponte()
    _gesto("modo-xbox", ponte)
    assert "gamepad.emulation.set" in ponte.chamadas


@pytest.mark.parametrize("pagina", ["02-controles.html", "05-vibracao.html", "08-conexoes.html"])
def test_so_a_jogar_espera(pagina: str, tmp_path: Path) -> None:
    _depois_do_fazer_depois([], tmp_path)
    ctx = _com_um_controle()
    assert pacotes.contexto_da_aba(pagina, ctx) is ctx


def test_o_apagado_da_espera_nao_prende_a_memoria_da_placa() -> None:
    regra = aba01.CSS.split(".pp-intro:not(.pronto)) > .quadro{", 1)[1].split("}", 1)[0]
    assert "pointer-events:none" in regra and "filter" not in regra
    assert "<filter" not in aba01.MIOLO


def test_o_disco_que_nao_se_le_nao_prende_a_jogar(monkeypatch: pytest.MonkeyPatch) -> None:
    def quebrado() -> str:
        raise OSError("disco")

    monkeypatch.setattr(pp, "falta_na_jogar", quebrado)
    assert _secao()[0] == jogar.PRIMEIROS_PASSOS_PRONTOS
    ctx = _com_um_controle()
    assert pacotes.contexto_da_aba(PAGINA, ctx) is ctx


A_USB_C_E_DO_KERNEL = "D-2112-A-USB-C-SE-DESENHA-PELO-CONECTOR-QUE-O-KERNEL-AFIRMA"
O_RAIO_E_DA_CARGA_DE_AGORA = "D-2112-O-RAIO-E-DA-USB-C-QUE-RECEBE-ENERGIA-COM-PARCEIRO"
O_SELO_DIZ_O_LADO = "D-2112-O-SELO-DA-LISTA-DIZ-O-LADO-NUMA-PALAVRA"
DESENHO_DA_USB_C = 'class="tc"'
RAIO_DA_CARGA = 'class="raio"'
SELO_DO_LADO = 'class="lado"'
QUEM_RECEBE = "source [sink]"
QUEM_DA = "[source] sink"


def _gabinete(raiz: Path, papel: str | None, parceiro: bool) -> Path:
    from hefesto_dualsense4unix.integrations import entradas_do_gabinete as gab

    lista = raiz / "bus" / "usb" / "devices"
    lista.mkdir(parents=True)
    hub = raiz / "devices" / "pci0000:00" / "0000:00:14.0" / "usb3"
    interface = hub / "3-0:1.0"
    for numero in (1, 2):
        no = interface / f"usb3-port{numero}"
        no.mkdir(parents=True)
        (no / "state").write_text(gab.ESTADO_VAZIO + "\n")
    (hub / "speed").write_text("5000\n")
    (lista / "usb3").symlink_to(hub)
    (lista / "3-0:1.0").symlink_to(interface)
    if papel is not None:
        typec = raiz / "devices" / "platform" / "USBC000:00" / "typec" / "port0"
        typec.mkdir(parents=True)
        (typec / "power_role").write_text(papel + "\n")
        if parceiro:
            (typec / "port0-partner").mkdir()
            (typec / "port0-partner" / "uevent").write_text("DEVTYPE=typec_partner\n")
        (interface / "usb3-port2" / "connector").symlink_to(typec)
    return lista


def _linhas_da_lista(lista: Path, lugar: str = "") -> dict[str, str]:
    from hefesto_dualsense4unix.integrations import entradas_do_gabinete as gab
    from hefesto_dualsense4unix.interface import primeiros_passos as tela

    portas = [{"numero": str(n), "nome": "USB-C" if n == 1 else "", "nos": [f"usb3-port{n}"],
               "lugar_no_gabinete": lugar, "usb": "3.0", "storm": 0} for n in (1, 2)]
    medidas = gab.com_a_usb_c(portas, gab.listar_entradas(raiz_usb=str(lista)))
    return {str(p["numero"]): tela.html_da_lista([p]) for p in medidas}


@pytest.mark.parametrize(("papel", "parceiro", "raio"), [
    (QUEM_RECEBE, True, True),
    ("[sink]", True, True),
    (QUEM_DA, True, False),
    (QUEM_RECEBE, False, False),
])
def test_a_usb_c_se_desenha_pelo_conector_e_o_raio_pela_carga(
        papel: str, parceiro: bool, raio: bool, tmp_path: Path) -> None:
    linhas = _linhas_da_lista(_gabinete(tmp_path, papel, parceiro))
    assert DESENHO_DA_USB_C in linhas["2"], (A_USB_C_E_DO_KERNEL, linhas["2"])
    assert DESENHO_DA_USB_C not in linhas["1"], (
        f"{A_USB_C_E_DO_KERNEL}: o nome «USB-C» sem `connector` ganhou o desenho")
    assert (RAIO_DA_CARGA in linhas["2"]) is raio, (O_RAIO_E_DA_CARGA_DE_AGORA, papel, parceiro)
    assert RAIO_DA_CARGA not in linhas["1"]


def test_sem_usb_c_a_lista_nao_desenha_porta_nenhuma(tmp_path: Path) -> None:
    linhas = _linhas_da_lista(_gabinete(tmp_path, None, False))
    assert not any(DESENHO_DA_USB_C in h or RAIO_DA_CARGA in h for h in linhas.values()), linhas


@pytest.mark.parametrize(("lugar", "selo"), [
    ("Frente do gabinete", "Frente"),
    ("Num hub ou extensão", "Hub"),
    ("No monitor", "Monitor"),
    ("Traseira, a de cima", "Traseira, a de cima"),
    ("Direita do gabinete", "Direita"),
    ("", None),
])
def test_o_selo_do_lado_sai_do_lugar_medido(lugar: str, selo: str | None, tmp_path: Path) -> None:
    linhas = _linhas_da_lista(_gabinete(tmp_path, QUEM_RECEBE, True), lugar)
    for linha in linhas.values():
        if selo is None:
            assert SELO_DO_LADO not in linha, (O_SELO_DIZ_O_LADO, linha)
        else:
            assert f'<span class="lado">{selo}</span>' in linha, (O_SELO_DIZ_O_LADO, linha)


def test_a_lista_do_disco_leva_os_nos_ate_o_desenho(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from hefesto_dualsense4unix.integrations import entradas_do_gabinete as gab
    from hefesto_dualsense4unix.utils import maquina
    from hefesto_dualsense4unix.utils.maquina import FaceDeclarada, MapaDaMesa, PortaDeclarada

    lista = _gabinete(tmp_path / "sys", QUEM_RECEBE, True)
    mapa = MapaDaMesa(faces=[FaceDeclarada(nome="Lateral do gabinete", portas=["1", "2"])],
                      portas={"1": PortaDeclarada(nos=["usb3-port1"], usb=3),
                              "2": PortaDeclarada(nos=["usb3-port2"], usb=3)})
    monkeypatch.setattr(maquina, "carregar_maquina", lambda *a, **k: SimpleNamespace(mapa=mapa))
    lido = gab.listar_entradas
    monkeypatch.setattr(gab, "listar_entradas", lambda **k: lido(raiz_usb=str(lista)))
    html = pp._entradas().lista
    linhas = html.split("</li>")
    assert DESENHO_DA_USB_C in linhas[1] and RAIO_DA_CARGA in linhas[1], (
        A_USB_C_E_DO_KERNEL, html)
    assert DESENHO_DA_USB_C not in linhas[0], html
    assert html.count('<span class="lado">Lateral</span>') == 2, (O_SELO_DIZ_O_LADO, html)


def test_todo_lugar_que_a_medida_oferece_tem_selo_de_uma_palavra(tmp_path: Path) -> None:
    from hefesto_dualsense4unix.integrations.entrada_a_entrada import FACES, LUGARES_DA_PORTA

    for numero, lugar in enumerate(dict.fromkeys(LUGARES_DA_PORTA + FACES)):
        linhas = _linhas_da_lista(_gabinete(tmp_path / str(numero), None, False), lugar)
        selo = linhas["1"].split('<span class="lado">', 1)[1].split("</span>", 1)[0]
        assert selo and " " not in selo, (O_SELO_DIZ_O_LADO, lugar, selo)


O_NOME_CEDE = "D-2112-O-NOME-LONGO-CEDE-E-O-SELO-E-O-DESENHO-NAO-ENCOLHEM"
NOME_LONGO = "Frente de cima, a do lado do botão power"
VISTAS_DO_SELO = ((1212, 809), (1918, 840))
PORTAS_DE_NOME_LONGO = (
    {"numero": "6", "nome": NOME_LONGO, "lugar_no_gabinete": "Na escrivaninha", "usb": "3.0",
     "hub": "", "storm": 0, "usb_c": True, "carregando": True},
    {"numero": "7", "nome": NOME_LONGO, "lugar_no_gabinete": "Esquerda do gabinete", "usb": "2.0",
     "hub": "1-4", "storm": 3, "usb_c": True},
    {"numero": "8", "nome": NOME_LONGO, "lugar_no_gabinete": "Lateral do gabinete",
     "sem_resposta": True},
)
SONDA_DO_SELO = r"""
import json, pathlib, sys
from hefesto_dualsense4unix.utils.tela_de_mentira import garantir_tela_de_mentira
garantir_tela_de_mentira(anunciar=False)
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk
from hefesto_dualsense4unix.interface.folha_da_casa import tamanho_que_cabe
from hefesto_dualsense4unix.interface.janela import PonteDaTela

PEDIDO = json.loads(sys.stdin.read())
PRONTA = ("location.protocol === 'file:' && document.readyState === 'complete'"
          " && document.fonts.status === 'loaded' ? 'ok' : ''")

def perguntar(ponte, js):
    caixa = {}
    ponte.perguntar(js, lambda v, e: caixa.update(v=v, e=repr(e) if e else ""))
    fim = GLib.get_monotonic_time() + 8_000_000
    while "v" not in caixa and GLib.get_monotonic_time() < fim:
        Gtk.main_iteration_do(False)
    return {"erro": caixa["e"]} if caixa.get("e") else caixa.get("v")

saida = {}
for largura, altura, *tema in PEDIDO["vistas"]:
    ponte = PonteDaTela(**({"tema_de_cores": tema[0]} if tema else {"folha": None}))
    ponte.view.set_zoom_level(tamanho_que_cabe(100, largura, altura) / 100)
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(largura, altura)
    janela.add(ponte.view)
    janela.show_all()
    ponte.view.load_uri(pathlib.Path(sys.argv[1]).as_uri())
    fim = GLib.get_monotonic_time() + 30_000_000
    while perguntar(ponte, PRONTA) != "ok" and GLib.get_monotonic_time() < fim:
        pass
    if PEDIDO.get("caixa"):
        perguntar(ponte, PEDIDO["caixa"])
    saida[f"{largura}x{altura}" + (" claro" if tema and tema[0] else "")] = perguntar(ponte, PEDIDO["ler"])
    janela.destroy()
print(json.dumps(saida))
"""
LER_AS_LINHAS = """(function(){
  const fora = [];
  for (const [onde, sel] of [['cartão', '#hef-passos-pagina .bv-feitas'],
                             ['caixa', '#hef-passos .bv-feitas']]) {
    const ul = document.querySelector(sel);
    if (!ul) { fora.push({onde: onde, falta: location.href + ' ' + document.readyState}); continue; }
    const u = ul.getBoundingClientRect();
    for (const li of ul.querySelectorAll('li:not(.vazio)')) {
      fora.push({onde: onde, rola: ul.scrollWidth > ul.clientWidth + 1,
                 de: u.left, ate: u.left + ul.clientWidth,
                 pecas: [...li.children].map(c => {
                   const r = c.getBoundingClientRect();
                   return {classe: c.className || c.tagName.toLowerCase(), texto: c.textContent,
                           de: r.left, ate: r.right, largura: r.width,
                           cortada: c.scrollWidth > c.clientWidth + 1,
                           encolhe: getComputedStyle(c).flexShrink};
                 })});
    }
  }
  return JSON.stringify(fora);
})()"""


def _sondar(arquivo: Path, pedido: dict[str, Any]) -> dict[str, Any]:
    import os
    import subprocess
    import sys

    from tests.conftest import a_sonda_do_webkit_subiu

    filho = subprocess.run([sys.executable, "-c", SONDA_DO_SELO, str(arquivo)],
                           input=json.dumps(pedido), capture_output=True, text=True, timeout=300,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    a_sonda_do_webkit_subiu(filho)
    lido = json.loads(filho.stdout.strip().splitlines()[-1])
    return {vista: json.loads(linhas) for vista, linhas in lido.items()}


def _as_linhas_no_webkit(tmp_path: Path) -> dict[str, list[dict[str, Any]]]:
    from dataclasses import replace

    from hefesto_dualsense4unix.interface import pagina_dos_primeiros_passos as pagina
    from hefesto_dualsense4unix.interface import primeiros_passos as tela

    portas = (*pagina.PORTAS_DE_EXEMPLO, *PORTAS_DE_NOME_LONGO)
    v = replace(pagina.EXEMPLO, entradas=tela.Entradas(
        lista=tela.html_da_lista(portas), conta=tela.conta_das_medidas(portas)))
    (tmp_path / "assets").symlink_to(onde.AQUI / "assets")
    (tmp_path / "paginas").mkdir()
    arquivo = tmp_path / "paginas" / tela.PAGINA
    arquivo.write_text(pagina.documento(v), encoding="utf-8")
    return _sondar(arquivo, {"vistas": VISTAS_DO_SELO, "ler": LER_AS_LINHAS,
                             "caixa": tela.js_da_caixa(tela.janela_das_entradas(v))})


def test_o_nome_longo_cede_e_o_selo_e_o_desenho_ficam_inteiros(tmp_path: Path) -> None:
    for vista, linhas in _as_linhas_no_webkit(tmp_path).items():
        assert {linha["onde"] for linha in linhas if not linha.get("falta")} == {
            "cartão", "caixa"}, (vista, linhas)
        longas = 0
        for linha in linhas:
            assert not linha["rola"], (O_NOME_CEDE, vista, linha)
            nome, *resto = linha["pecas"]
            assert nome["classe"] == "b", (vista, linha)
            for peca in linha["pecas"]:
                assert linha["de"] - 0.5 <= peca["de"] and peca["ate"] <= linha["ate"] + 0.5, (
                    O_NOME_CEDE, vista, linha["onde"], peca)
            for peca in resto:
                assert peca["encolhe"] == "0" and not peca["cortada"], (
                    O_NOME_CEDE, vista, linha["onde"], peca)
            if nome["texto"] == NOME_LONGO:
                longas += 1
                assert nome["cortada"], (O_NOME_CEDE, vista, linha["onde"], nome)
                lado = next(p for p in resto if p["classe"] == "lado")
                assert lado["texto"] in ("Escrivaninha", "Esquerda", "Lateral"), lado
        assert longas == 2 * len(PORTAS_DE_NOME_LONGO), (vista, longas)


A_ESPERA_SE_LE = "A-JOGAR-ESPERA-OS-PRIMEIROS-PASSOS-SEM-PERDER-O-CONTRASTE-01"
O_CHIP_SEGUE_O_TEMA = "O-NAVEGACAO-ACESA-SE-LE-NO-CLARO-01"
VISTAS_DA_JOGAR = ((606, 404), (1212, 809), (1920, 1080))
CHIPS_DE_COR = ((".hef-modo", "navegacao"), (".so-desligado", "nativo"), (".so-desligado", "steam"))
CLARO = (":root{--app-bg:#eef0f5;--panel:#ffffff;--elevated:#f5f6fa;--border-sutil:#e1e4ec;"
         "--border-forte:#c5c9d6;--fg:#1c1e29;--texto-suave:#383c4c;--texto-mudo:#545a70;--comment:#4a5486;"
         "--green:#1d7a3c;--cyan:#006d85;--purple:#6a3dc2;--orange:#a35200;--pink:#ad2f6c;--red:#c01f2e;"
         "--yellow:#7a6400;--fundo-da-pagina:#dde1ea}")
LER_A_JOGAR = r"""(function(chips){
  function rgba(cor){
    var m = /^rgba?\(([^)]+)\)/.exec(cor), n = m && m[1].split(/[ ,\/]+/).map(parseFloat);
    if(n) return [n[0], n[1], n[2], n.length > 3 ? n[3] : 1];
    m = /^color\(srgb ([^)]+)\)/.exec(cor); n = m && m[1].split(/[ \/]+/).map(parseFloat);
    if(n) return [n[0]*255, n[1]*255, n[2]*255, n.length > 3 ? n[3] : 1];
    throw new Error('cor que a régua não lê: ' + cor);
  }
  function sobre(c, f, a){ a = a === undefined ? c[3] : a; return [0, 1, 2].map(function(i){ return c[i]*a + f[i]*(1 - a); }); }
  function cinza(s){
    if(s.filter === 'none') return 0;
    var g = /^grayscale\(([\d.]+)\)$/.exec(s.filter), u = /^url\("?#([^")]+)"?\)$/.exec(s.filter),
        m = u && document.querySelector('#' + u[1] + ' feColorMatrix[type="saturate"]');
    if(g) return Math.min(1, parseFloat(g[1]));
    if(m) return 1 - parseFloat(m.getAttribute('values'));
    throw new Error('filtro que a régua não lê: ' + s.filter);
  }
  function luz(c){ var v = c.map(function(x){ x /= 255; return x <= .03928 ? x/12.92 : Math.pow((x + .055)/1.055, 2.4); });
    return .2126*v[0] + .7152*v[1] + .0722*v[2]; }
  function visto(el){
    var cadeia = []; for(var e = el; e; e = e.parentElement) cadeia.unshift(e);
    function pintar(i, atras){
      var s = getComputedStyle(cadeia[i]), veu = getComputedStyle(cadeia[i], '::after'), dentro = sobre(rgba(s.backgroundColor), atras),
          par = i === cadeia.length - 1 ? [sobre(rgba(s.color), dentro), dentro] : pintar(i + 1, dentro), q = cinza(s);
      if(veu.content !== 'none' && veu.position === 'absolute' && veu.top === '0px' && veu.bottom === '0px')
        par = par.map(function(c){ return sobre(rgba(veu.backgroundColor), c); });
      return par.map(function(c){ var y = .2126*c[0] + .7152*c[1] + .0722*c[2];
        return sobre(c.map(function(x){ return x + (y - x)*q; }), atras, parseFloat(s.opacity)); });
    }
    var par = pintar(0, [255, 255, 255]), a = luz(par[0]), b = luz(par[1]);
    return {razao: (Math.max(a, b) + .05)/(Math.min(a, b) + .05), letra: par[0].map(Math.round), fundo: par[1].map(Math.round)};
  }
  function ler(){
    return {titulos: Array.from(document.querySelectorAll('.miolo > .quadro .quadro-titulo')).map(function(t){
        var v = visto(t); v.texto = t.textContent.trim(); return v; }),
      cliques: Array.from(document.querySelectorAll('.miolo > .quadro [data-gesto], .miolo > .quadro a[href], .miolo > .quadro label')).map(function(e){
        var r = e.getBoundingClientRect(), a = r.width && document.elementFromPoint(r.left + r.width/2, r.top + r.height/2);
        return a && a.closest('.miolo') ? {chegou: !!a.closest('.quadro'), cursor: getComputedStyle(a).cursor} : null; }).filter(Boolean)};
  }
  try {
    var saida = {espera: ler()};
    document.body.classList.add('nativo');
    saida.espera.cliques = saida.espera.cliques.concat(ler().cliques);
    document.body.classList.remove('nativo');
    document.querySelector('.miolo > .pp-intro').classList.add('pronto');
    saida.pronta = ler();
    saida.chips = chips.map(function(c){
      var chip = document.querySelector(c[0] + ' .degrau[data-hef-quando="' + c[1] + '"]');
      Array.from(chip.parentElement.children).forEach(function(i){ i.classList.toggle('on', i === chip); });
      var v = visto(chip.querySelector('.rot-do-modo') || chip);
      v.chave = c[1]; v.borda = rgba(getComputedStyle(chip).borderTopColor).slice(0, 3).map(Math.round); return v; });
    return JSON.stringify(saida);
  } catch(erro){ return JSON.stringify({erro: String(erro)}); }
})"""


@functools.cache
def _a_jogar_nos_dois_temas() -> dict[str, Any]:
    gerar.garantir()
    vistas = [(*vista, tema) for vista in VISTAS_DA_JOGAR for tema in ("", temas.validar(CLARO).folha)]
    lido = _sondar(onde.PUBLICADO / "01-jogar.html", {"vistas": vistas, "ler": f"{LER_A_JOGAR}({json.dumps(CHIPS_DE_COR)})"})
    assert len(lido) == len(vistas) and not any("erro" in v for v in lido.values()), lido
    return lido


def test_a_jogar_que_espera_os_primeiros_passos_se_le_e_nao_se_clica() -> None:
    for vista, lido in _a_jogar_nos_dois_temas().items():
        espera, pronta = lido["espera"], lido["pronta"]
        assert len(espera["titulos"]) >= 2, (A_ESPERA_SE_LE, vista, espera)
        assert all(t["razao"] >= 4.5 for t in espera["titulos"]), (A_ESPERA_SE_LE, vista, espera["titulos"])
        assert len(espera["cliques"]) >= 4, (A_ESPERA_SE_LE, vista, espera)
        assert {(c["chegou"], c["cursor"]) for c in espera["cliques"]} == {(False, "not-allowed")}, (A_ESPERA_SE_LE, vista)
        assert any(c["chegou"] for c in pronta["cliques"]), (A_ESPERA_SE_LE, vista, pronta["cliques"])


def test_o_chip_aceso_segue_a_cor_do_tema_e_se_le_no_claro() -> None:
    for vista, lido in _a_jogar_nos_dois_temas().items():
        assert [c["chave"] for c in lido["chips"]] == [chave for _, chave in CHIPS_DE_COR]
        for chip in lido["chips"]:
            assert chip["razao"] >= 4.5, (O_CHIP_SEGUE_O_TEMA, vista, chip)
            if "claro" not in vista:
                assert chip["borda"] == list(modos.POR_CHAVE[chip["chave"]].cor), (O_CHIP_SEGUE_O_TEMA, vista, chip)


QUANTO_A_PAGINA_ROLA = """(function(){
  var r = document.scrollingElement, c = document.querySelector('.bv-pag').getBoundingClientRect();
  r.scrollTop = 9999;
  return JSON.stringify({rola: r.scrollTop, sobra: r.scrollHeight - innerHeight, folgas: [c.top, innerHeight - c.bottom]});
})()"""


@pytest.mark.parametrize("vista", [(1212, 809), (606, 404)])
def test_a_pagina_dos_primeiros_passos_tem_a_altura_da_janela(vista: tuple[int, int], tmp_path: Path) -> None:
    from hefesto_dualsense4unix.interface import pagina_dos_primeiros_passos as pagina

    gerar.garantir()
    solta = tmp_path / pagina.PAGINA
    solta.write_text(pagina.documento(), encoding="utf-8")
    lido = _no_webkit(solta, vista, [QUANTO_A_PAGINA_ROLA])[0]
    assert (lido["rola"], lido["sobra"]) == (0, 0), lido
    assert lido["folgas"] == [16, 16], lido


AS_BARRAS_DO_MICROFONE = """(function(){
  var o = Array.prototype.filter.call(document.querySelectorAll('.moldura[data-bloco="microfone"] .onda'),
    function(e){ return e.getBoundingClientRect().height > 0; })[0], h = o.getBoundingClientRect().height;
  return JSON.stringify({barras: Array.prototype.map.call(o.children, function(b){
    return [b.getBoundingClientRect().height / h, parseFloat(b.style.height) / 100]; })});
})()"""


@pytest.mark.parametrize("vista", [(1212, 809), (1634, 912)])
def test_a_onda_do_microfone_tem_barras_em_toda_altura_de_cartao(vista: tuple[int, int]) -> None:
    gerar.garantir()
    barras = _no_webkit(onde.PUBLICADO / "01-jogar.html", vista,
                        [AS_BARRAS_DO_MICROFONE])[0]["barras"]
    assert len(barras) == 14
    assert all(abs(vista_ - pedida) < 0.02 for vista_, pedida in barras), barras


O_CARTAO_QUE_CHEGA = """(function(){
  var folha = document.createElement('style'); folha.textContent = %s; document.head.appendChild(folha);
  return JSON.stringify({fileiras: Array.prototype.map.call(document.querySelectorAll('.escada'), function(e){
    var c = e.querySelector('.degrau.on'), ler = function(){ var g = getComputedStyle(c, '::after');
      return [g.content !== 'none' && g.backgroundImage !== 'none' && parseFloat(g.width) > 0,
              getComputedStyle(c).opacity]; };
    c.classList.add('hef-em-voo'); var parado = ler();
    if(e.dataset.campo === %s) e.classList.add(e.dataset.hefClasse);
    return {parado: parado, chegando: ler(), quando: e.dataset.hefQuando}; })});
})()"""


def test_o_cartao_do_modo_que_chega_gira_e_fica_inteiro_nas_duas_fileiras() -> None:
    gerar.garantir()
    lido = _no_webkit(onde.PUBLICADO / "01-jogar.html", (1212, 809), [
        O_CARTAO_QUE_CHEGA % (json.dumps(FOLHA_DA_CASA), json.dumps(jogar.CAMPO_DO_MODO_QUE_CHEGA))])[0]["fileiras"]
    assert lido == [{"parado": [False, "0.6"], "chegando": [True, "1"],
                     "quando": jogar.MODO_CHEGANDO}] * 2
