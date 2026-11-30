"""OS-MEUS-TOQUES-SE-ESCOLHEM-NA-ABA-VIBRACAO-01: o motor dos meus toques ganha tela e IPC.

Decisão tomada pelo padrão de quem usa, a validar:
D-2911-OS-MEUS-TOQUES-DE-CADA-CONTROLE-VALEM-POR-ELE. A tela da Vibração escolhe por controle, e o
que a tela diz é o que o aparelho faz: a seção da peça mora no ``rumble`` da peça, em
``meus_toques``, e vale inteira para a peça; a peça que não escolheu segue o ``meus_toques`` do
perfil. Cada gesto da janela grava na hora (``perfil.meus_toques.set``); o «Cancelar» devolve o
que valia quando a janela abriu.

1. ``perfil.meus_toques.set`` está no ``_handlers`` e grava no perfil ou na peça, partindo do que o
   perfil diz, sem regravar o que não mudou e recusando o que o modelo recusa;
2. o motor (``MeusToques``) lê o ajuste de cada controle: o dele, ou o do perfil;
3. os gestos da aba chamam o método com o modo, a força e a fonte do controle do clique, e o
   «Cancelar» devolve o estado de antes de abrir;
4. cada gesto tem elemento na página, e a página tem a linha e uma janela por controle.

MORDIDAS (feitas na entrega, com o md5 conferido na volta): o gesto ``meus-toques-modo`` arrancado
reprova (3) e (4); o ``ajuste_de`` que devolve sempre o do perfil reprova (2); a gravação da peça no
perfil inteiro reprova (1).

Endereços de rádio: a faixa SINTÉTICA da casa (``aa:bb:cc``), nunca um OUI real.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.subsystems.meus_toques import (
    Ajuste,
    ajuste_do_perfil,
    ajustes_por_controle,
)
from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05
from hefesto_dualsense4unix.profiles import loader as loader_module
from hefesto_dualsense4unix.profiles.schema import ControllerOverrides, Profile
from tests.unit.test_os_meus_toques_vibram_o_controle import (
    Mesa,
    _andar,
    _meus,
    _parado,
)

_P1, _P2 = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02")
_CHAVE = {u: norm_mac(u) for u in (_P1, _P2)}
_RAIZ = Path(__file__).resolve().parents[2]
_PAGINA = "05-vibracao.html"
_MOCKUP = _RAIZ / "mockup" / _PAGINA
_GESTOS = ("meus-toques-modo", "meus-toques-forca", "meus-toques-fonte",
           "meus-toques-ajustar", "meus-toques-cancelar", "meus-toques-guardar")


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Diretório de perfis isolado: nada toca o `~/.config` de ninguém."""
    from hefesto_dualsense4unix.utils import xdg_paths

    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _dir)
    monkeypatch.setattr(xdg_paths, "profiles_dir", _dir)
    return alvo


def _servidor(tmp_path: Path) -> Any:
    """O `Daemon` e o `IpcServer` do produto, com o perfil «Ensaio» ativo no disco."""
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.manager import ProfileManager
    from hefesto_dualsense4unix.profiles.schema import MatchAny
    from hefesto_dualsense4unix.testing import FakeController

    controle = FakeController(transport="bt")  # type: ignore[arg-type]
    controle.primary_uniq = _P1  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle)
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(controller=controle, store=daemon.store, profile_manager=gerente,
                         socket_path=tmp_path / "toques.sock", daemon=daemon)
    daemon._ipc_server = servidor
    perfil = Profile(name="Ensaio", match=MatchAny(type="any"))
    save_profile(perfil)
    servidor.store.set_active_profile(perfil.name)
    return servidor


def _chama(servidor: Any, **params: Any) -> dict[str, Any]:
    return asyncio.run(servidor._handlers["perfil.meus_toques.set"](params))


def _do_disco() -> Profile:
    return loader_module.load_profile("Ensaio")


def _da_peca(uniq: str) -> Any:
    dele = (_do_disco().controllers or {}).get(_CHAVE[uniq])
    return dele.rumble.meus_toques if dele is not None and dele.rumble is not None else None


def test_o_metodo_esta_no_dicionario_do_servidor(perfis: Path, tmp_path: Path) -> None:
    assert "perfil.meus_toques.set" in _servidor(tmp_path)._handlers


def test_no_perfil_a_secao_grava_e_o_campo_omitido_nao_mexe(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor(tmp_path)
    corpo = _chama(servidor, modo="jogo_e_meus_toques", forca=60)
    assert corpo["status"] == "ok" and corpo["gravado"] is True, corpo
    _chama(servidor, botoes=False)
    secao = _do_disco().meus_toques
    assert (secao.modo, secao.forca, secao.botoes) == ("jogo_e_meus_toques", 60, False)
    assert _chama(servidor, botoes=False)["gravado"] is False, "o mesmo pedido regravou o arquivo"
    assert not (_do_disco().controllers or {}), "a escolha do perfil vazou para uma peça"


def test_na_peca_a_secao_mora_no_rumble_da_peca_e_parte_do_perfil(
    perfis: Path, tmp_path: Path
) -> None:
    servidor = _servidor(tmp_path)
    _chama(servidor, modo="so_o_jogo", forca=60)
    corpo = _chama(servidor, uniq=_P2, modo="jogo_e_meus_toques")
    assert corpo["status"] == "ok" and corpo["gravado"] is True, corpo
    propria = _da_peca(_P2)
    assert (propria.modo, propria.forca) == ("jogo_e_meus_toques", 60), (
        "a peça parte do que o perfil diz: a força do perfil não pode voltar ao de fábrica")
    assert _da_peca(_P1) is None
    assert _do_disco().meus_toques.modo == "so_o_jogo", "a peça gravou no perfil inteiro"
    _chama(servidor, uniq=_P2, touchpad={"leitura": "pelos_lados"})
    _chama(servidor, uniq=_P2, touchpad={"clique": False})
    toque = _da_peca(_P2).touchpad
    assert (toque.leitura, toque.clique) == ("pelos_lados", False), (
        "o touchpad se junta campo a campo, não se troca por inteiro")


def test_o_pedido_que_o_modelo_recusa_nao_grava(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor(tmp_path)
    antes = (perfis / "ensaio.json").read_bytes()
    with pytest.raises(ValueError, match="recusado"):
        _chama(servidor, uniq=_P1, modo="sempre")
    with pytest.raises(ValueError, match="recusado"):
        _chama(servidor, forca=250)
    with pytest.raises(ValueError, match="não conhece"):
        _chama(servidor, uniq=_P1, brilho=3)
    assert (perfis / "ensaio.json").read_bytes() == antes


def test_a_peca_so_entra_pelo_endereco_de_radio(perfis: Path, tmp_path: Path) -> None:
    corpo = _chama(_servidor(tmp_path), uniq="nao-e-um-endereco", modo="so_meus_toques")
    assert corpo["status"] == "sem_endereco", corpo


def test_o_motor_le_o_ajuste_de_cada_controle() -> None:
    """P2 escolheu «jogo e meus toques» e o perfil diz «só o jogo»: só o P2 vibra a cada entrada."""
    mesa = Mesa()
    meus = _meus(mesa, modo="so_o_jogo")
    meus.ajustar(Ajuste(modo="so_o_jogo"), {
        _CHAVE[_P2]: Ajuste(modo="jogo_e_meus_toques", analogicos="posicao")})
    assert meus.precisa_andar() is True, "o laço precisa andar por causa do controle que escolheu"
    _andar(meus, mesa, lambda t: [_parado(_P1, lx=255)(t), _parado(_P2, lx=255)(t)],
           mesa.agora + 0.1)
    assert mesa.de(_P1) == [], "o P1 segue o perfil, que só quer o jogo"
    assert mesa.de(_P2), "o P2 escolheu os toques e não vibrou"


def test_o_controle_pode_calar_o_que_o_perfil_liga() -> None:
    """Prova da D-2911-OS-MEUS-TOQUES-VALEM-POR-CONTROLE."""
    mesa = Mesa()
    meus = _meus(mesa, modo="jogo_e_meus_toques")
    meus.ajustar(Ajuste(modo="jogo_e_meus_toques", analogicos="posicao"),
                 {_CHAVE[_P1]: Ajuste(modo="so_o_jogo")})
    _andar(meus, mesa, lambda t: [_parado(_P1, lx=255)(t), _parado(_P2, lx=255)(t)],
           mesa.agora + 0.1)
    assert mesa.de(_P1) == [] and mesa.de(_P2)
    assert meus.misturar_o_jogo(_P1, (200, 200)) is None, "o P1 pediu só o jogo"


def test_o_ajuste_do_controle_sai_do_perfil_no_disco(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor(tmp_path)
    _chama(servidor, uniq=_P1, modo="so_meus_toques", forca=45)
    por_controle = ajustes_por_controle(_do_disco())
    assert set(por_controle) == {_CHAVE[_P1]}
    assert (por_controle[_CHAVE[_P1]].modo, por_controle[_CHAVE[_P1]].forca) == (
        "so_meus_toques", 45)
    assert ajuste_do_perfil(_do_disco()).modo == "so_o_jogo"


def test_o_schema_conhece_a_secao_da_peca_e_nao_a_escreve_vazia() -> None:
    vazio = ControllerOverrides.model_validate({"rumble": {"policy": "max"}}).model_dump()
    assert "meus_toques" not in vazio["rumble"], "peça sem escolha não pode ganhar a chave"
    com = ControllerOverrides.model_validate(
        {"rumble": {"meus_toques": {"modo": "so_meus_toques"}}})
    assert com.rumble.meus_toques.modo == "so_meus_toques"


class _Ponte:
    """A ponte do app com o handler de verdade do daemon por trás (o disco é o de prova)."""

    def __init__(self, servidor: Any) -> None:
        self.servidor = servidor
        self.pedidos: list[dict[str, Any]] = []

    def perfil_meus_toques_set_detalhado(self, **k: Any) -> tuple[bool, str | None, Any]:
        self.pedidos.append(k)
        try:
            return True, None, _chama(self.servidor, **k)
        except ValueError as recusa:
            return False, str(recusa), None


def _ctx() -> pacotes.Contexto:
    controle: dict[str, Any] = {"uniq": _P2, "connected": True, "player": 2, "transport": "bt"}
    state: dict[str, Any] = {
        "controllers": [controle], "rumble_policy": "max", "active_profile": "Ensaio"}
    item = {"uniq": _P2, "pref": "p2", "jogador": 2, "nome": "Prova", "cor": "",
            "transporte": "bt", "via": "radio", "alvo": True, "mascara": "dualsense"}
    return pacotes.Contexto(state=state, mesa=[item], conectados=[controle],
                            estados={}, externos=[])


def _gesto(nome: str) -> Any:
    return pacotes.gesto_da_pagina(_PAGINA, nome)


def test_os_gestos_gravam_no_controle_do_clique(perfis: Path, tmp_path: Path) -> None:
    ponte = _Ponte(_servidor(tmp_path))
    _gesto("meus-toques-modo")(_ctx(), {"uniq": _P2, "valor": "jogo_e_meus_toques"}, ponte)
    _gesto("meus-toques-forca")(_ctx(), {"uniq": _P2, "valor": "60"}, ponte)
    _gesto("meus-toques-fonte")(_ctx(), {"uniq": _P2, "v": "botoes"}, ponte)
    _gesto("meus-toques-fonte")(_ctx(), {"uniq": _P2, "v": "touchpad"}, ponte)
    _gesto("meus-toques-fonte")(_ctx(), {"uniq": _P2, "v": "analogicos"}, ponte)
    propria = _da_peca(_P2)
    assert (propria.modo, propria.forca, propria.botoes, propria.analogicos) == (
        "jogo_e_meus_toques", 60, False, "desligado")
    assert propria.touchpad.leitura == "pelos_lados"
    assert all(p["uniq"] == _P2 for p in ponte.pedidos)
    assert _da_peca(_P1) is None
    _gesto("meus-toques-fonte")(_ctx(), {"uniq": _P2, "v": "touchpad"}, ponte)
    assert _da_peca(_P2).touchpad.leitura == "desligado", "o chip ligado desliga ao ser tocado"


def test_o_cancelar_devolve_o_que_valia_quando_a_janela_abriu(
    perfis: Path, tmp_path: Path
) -> None:
    ponte = _Ponte(_servidor(tmp_path))
    _gesto("meus-toques-modo")(_ctx(), {"uniq": _P2, "valor": "jogo_e_meus_toques"}, ponte)
    _gesto("meus-toques-forca")(_ctx(), {"uniq": _P2, "valor": "40"}, ponte)
    _gesto("meus-toques-ajustar")(_ctx(), {"uniq": _P2}, ponte)
    _gesto("meus-toques-forca")(_ctx(), {"uniq": _P2, "valor": "90"}, ponte)
    _gesto("meus-toques-fonte")(_ctx(), {"uniq": _P2, "v": "gatilhos"}, ponte)
    assert (_da_peca(_P2).forca, _da_peca(_P2).gatilhos) == (90, False)
    _gesto("meus-toques-cancelar")(_ctx(), {"uniq": _P2}, ponte)
    voltou = _da_peca(_P2)
    assert (voltou.modo, voltou.forca, voltou.gatilhos) == ("jogo_e_meus_toques", 40, True)


def test_o_guardar_deixa_o_que_ficou_e_o_cancelar_seguinte_nao_desfaz(
    perfis: Path, tmp_path: Path
) -> None:
    ponte = _Ponte(_servidor(tmp_path))
    _gesto("meus-toques-ajustar")(_ctx(), {"uniq": _P2}, ponte)
    _gesto("meus-toques-forca")(_ctx(), {"uniq": _P2, "valor": "70"}, ponte)
    _gesto("meus-toques-guardar")(_ctx(), {"uniq": _P2}, ponte)
    chamadas = len(ponte.pedidos)
    _gesto("meus-toques-cancelar")(_ctx(), {"uniq": _P2}, ponte)
    assert len(ponte.pedidos) == chamadas and _da_peca(_P2).forca == 70


def test_abrir_e_cancelar_sem_mudar_nada_deixa_o_controle_seguindo_o_perfil(
    perfis: Path, tmp_path: Path
) -> None:
    """MORDIDA: o «Cancelar» que grava sempre congela no controle uma cópia do perfil."""
    servidor = _servidor(tmp_path)
    ponte = _Ponte(servidor)
    _chama(servidor, modo="jogo_e_meus_toques", forca=50)
    _gesto("meus-toques-ajustar")(_ctx(), {"uniq": _P2}, ponte)
    _gesto("meus-toques-cancelar")(_ctx(), {"uniq": _P2}, ponte)
    assert ponte.pedidos == [] and _da_peca(_P2) is None
    _chama(servidor, forca=80)
    assert ajustes_por_controle(_do_disco()) == {}, "o controle deixou de seguir o perfil"


def test_cancelar_depois_de_mexer_devolve_o_controle_que_seguia_o_perfil_ao_perfil(
    perfis: Path, tmp_path: Path
) -> None:
    """Prova da D-2911-OS-MEUS-TOQUES-VALEM-POR-CONTROLE. MORDIDA: o «Cancelar» que regrava os
    valores do perfil na peça (o `**pedido` sempre) deixa a seção da peça e reprova aqui."""
    servidor = _servidor(tmp_path)
    ponte = _Ponte(servidor)
    _chama(servidor, modo="jogo_e_meus_toques", forca=50)
    _gesto("meus-toques-ajustar")(_ctx(), {"uniq": _P2}, ponte)
    _gesto("meus-toques-fonte")(_ctx(), {"uniq": _P2, "v": "gatilhos"}, ponte)
    _gesto("meus-toques-forca")(_ctx(), {"uniq": _P2, "valor": "90"}, ponte)
    assert _da_peca(_P2) is not None, "a janela cria a seção da peça ao primeiro toque"
    _gesto("meus-toques-cancelar")(_ctx(), {"uniq": _P2}, ponte)
    assert _da_peca(_P2) is None
    assert str(_CHAVE[_P2]) not in (_do_disco().controllers or {}), "a peça ficou sem nada"
    _chama(servidor, forca=80)
    assert ajustes_por_controle(_do_disco()) == {}, "o controle deixou de seguir o perfil"
    assert ajuste_do_perfil(_do_disco()).forca == 80


def test_cancelar_do_controle_que_tinha_toques_proprios_os_devolve_como_estavam(
    perfis: Path, tmp_path: Path
) -> None:
    servidor = _servidor(tmp_path)
    ponte = _Ponte(servidor)
    _chama(servidor, modo="so_o_jogo", forca=50)
    _gesto("meus-toques-modo")(_ctx(), {"uniq": _P2, "valor": "so_meus_toques"}, ponte)
    _gesto("meus-toques-forca")(_ctx(), {"uniq": _P2, "valor": "30"}, ponte)
    antes = ajustes_por_controle(_do_disco())[str(_CHAVE[_P2])]
    _gesto("meus-toques-ajustar")(_ctx(), {"uniq": _P2}, ponte)
    _gesto("meus-toques-modo")(_ctx(), {"uniq": _P2, "valor": "jogo_e_meus_toques"}, ponte)
    _gesto("meus-toques-fonte")(_ctx(), {"uniq": _P2, "v": "botoes"}, ponte)
    _gesto("meus-toques-cancelar")(_ctx(), {"uniq": _P2}, ponte)
    assert ajustes_por_controle(_do_disco())[str(_CHAVE[_P2])] == antes
    assert _da_peca(_P2) is not None, "quem tinha seção própria continua com a seção"


def test_o_ipc_solta_a_secao_da_peca_e_guarda_o_resto_do_rumble(
    perfis: Path, tmp_path: Path
) -> None:
    from hefesto_dualsense4unix.profiles.loader import save_profile

    servidor = _servidor(tmp_path)
    perfil = _do_disco()
    save_profile(perfil.model_copy(update={"controllers": {
        str(_CHAVE[_P1]): ControllerOverrides.model_validate({"rumble": {"policy": "max"}})}}))
    _chama(servidor, uniq=_P1, modo="so_meus_toques")
    _chama(servidor, uniq=_P2, modo="so_meus_toques")
    assert set(ajustes_por_controle(_do_disco())) == {str(_CHAVE[_P1]), str(_CHAVE[_P2])}

    corpo = _chama(servidor, uniq=_P1, seguir_o_perfil=True)
    assert corpo["status"] == "ok" and corpo["gravado"] is True, corpo
    corpo = _chama(servidor, uniq=_P2, seguir_o_perfil=True)
    assert corpo["status"] == "ok" and corpo["gravado"] is True, corpo

    controllers = _do_disco().controllers or {}
    assert ajustes_por_controle(_do_disco()) == {}
    resto = controllers[str(_CHAVE[_P1])].rumble
    assert resto is not None and resto.policy == "max", "o resto do rumble da peça ficou"
    assert resto.meus_toques is None
    assert str(_CHAVE[_P2]) not in controllers, "a peça sem mais nada perde a entrada"


def test_o_ipc_soltar_a_peca_que_ja_segue_o_perfil_nao_regrava(
    perfis: Path, tmp_path: Path
) -> None:
    servidor = _servidor(tmp_path)
    antes = (perfis / "ensaio.json").read_bytes()
    corpo = _chama(servidor, uniq=_P2, seguir_o_perfil=True)
    assert corpo["status"] == "ok" and corpo["gravado"] is False, corpo
    assert (perfis / "ensaio.json").read_bytes() == antes


def test_o_ipc_seguir_o_perfil_vem_sozinho_com_o_endereco_da_peca(
    perfis: Path, tmp_path: Path
) -> None:
    servidor = _servidor(tmp_path)
    _chama(servidor, uniq=_P2, modo="so_meus_toques")
    antes = (perfis / "ensaio.json").read_bytes()
    with pytest.raises(ValueError, match="sozinho"):
        _chama(servidor, uniq=_P2, seguir_o_perfil=True, forca=10)
    with pytest.raises(ValueError, match="só aceita true"):
        _chama(servidor, uniq=_P2, seguir_o_perfil=False)
    with pytest.raises(ValueError, match="exige o 'uniq'"):
        _chama(servidor, seguir_o_perfil=True)
    assert _chama(servidor, uniq="nao-e-um-endereco",
                  seguir_o_perfil=True)["status"] == "sem_endereco"
    assert (perfis / "ensaio.json").read_bytes() == antes


def test_o_gesto_sem_controle_e_o_valor_fora_da_lista_sao_recusados(
    perfis: Path, tmp_path: Path
) -> None:
    ponte = _Ponte(_servidor(tmp_path))
    with pytest.raises(RuntimeError, match="coluna do controle"):
        _gesto("meus-toques-modo")(_ctx(), {"valor": "so_meus_toques"}, ponte)
    with pytest.raises(RuntimeError, match="uma das opções"):
        _gesto("meus-toques-modo")(_ctx(), {"uniq": _P2, "valor": "sempre"}, ponte)
    with pytest.raises(RuntimeError, match="quatro fontes"):
        _gesto("meus-toques-fonte")(_ctx(), {"uniq": _P2, "v": "teclado"}, ponte)
    assert ponte.pedidos == []


def test_a_tela_pinta_o_que_o_perfil_diz_de_cada_controle(perfis: Path, tmp_path: Path) -> None:
    ponte = _Ponte(_servidor(tmp_path))
    _chama(ponte.servidor, modo="so_o_jogo", forca=55)
    coluna = a05.pacote(_ctx())["colunas"][_P2]
    assert coluna["meus-toques-escolha"] == "so_o_jogo", "sem escolha própria, vale a do perfil"
    assert coluna["meus-toques-forca-pos"] == "55"
    _gesto("meus-toques-modo")(_ctx(), {"uniq": _P2, "valor": "so_meus_toques"}, ponte)
    _gesto("meus-toques-fonte")(_ctx(), {"uniq": _P2, "v": "gatilhos"}, ponte)
    coluna = a05.pacote(_ctx())["colunas"][_P2]
    assert coluna["meus-toques-escolha"] == "so_meus_toques"
    assert coluna["meus-toques-gatilhos"] == "" and coluna["meus-toques-botoes"] == "1"
    assert coluna["meus-toques-forca-num"] == "55"
    assert coluna["meus-toques-titulo"] == "Meus toques · Prova"


def test_cada_gesto_tem_elemento_na_pagina_e_a_pagina_tem_uma_janela_por_controle() -> None:
    html = _MOCKUP.read_text(encoding="utf-8")
    for nome in _GESTOS:
        assert pacotes.gesto_da_pagina(_PAGINA, nome) is not None, f"{nome}: sem quem atenda"
        assert f'data-gesto="{nome}"' in html, f"{nome}: sem elemento na página"
    assert html.count('class="tela-nova" id="meus-toques-p') == 4
    for pref in ("p1", "p2", "p3", "p4"):
        assert f'href="#meus-toques-{pref}"' in html, f"o «Ajustar» do {pref} não abre a janela"
    rotulos = [r for r in html.split('<div class="rotulos">', 1)[1]
               .split('<div class="ctrl', 1)[0].split('class="sec-rot"')]
    assert any(">Meus toques<" in r for r in rotulos), "a faixa «Meus toques» saiu dos rótulos"


def test_a_ponte_do_app_tem_o_metodo_e_a_aba_o_pede() -> None:
    from hefesto_dualsense4unix.app import ipc_bridge

    assert callable(ipc_bridge.perfil_meus_toques_set_detalhado)
    assert "perfil_meus_toques_set_detalhado" in a05.PONTE


def test_o_daemon_que_recusa_sem_dizer_por_que_deixa_a_frase_da_tela(
    perfis: Path, tmp_path: Path
) -> None:
    class _Muda(_Ponte):
        def perfil_meus_toques_set_detalhado(self, **k: Any) -> tuple[bool, str | None, Any]:
            return True, None, {"status": "recusado"}

    with pytest.raises(RuntimeError, match="Os meus toques não mudaram"):
        _gesto("meus-toques-modo")(
            _ctx(), {"uniq": _P2, "valor": "so_meus_toques"}, _Muda(_servidor(tmp_path)))
    with pytest.raises(RuntimeError, match="Escolha um perfil"):
        class _Sem(_Ponte):
            def perfil_meus_toques_set_detalhado(
                self, **k: Any
            ) -> tuple[bool, str | None, Any]:
                return True, None, {"status": "sem_perfil"}

        _gesto("meus-toques-modo")(
            _ctx(), {"uniq": _P2, "valor": "so_meus_toques"}, _Sem(_servidor(tmp_path)))
