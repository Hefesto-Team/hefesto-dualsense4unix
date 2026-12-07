"""O estilo pedido vem da extensão que o traz: instalar a extensão cria o estilo, ligada o mostra.

D-0612-O-ESTILO-PEDIDO-VEM-DA-EXTENSAO-QUE-O-TRAZ: o catálogo de fábrica não tem estilo pedido; o
manifesto declara o estilo inteiro, e a lista da Perfis e os moldes da Navegação e do Mapa o
oferecem só com a extensão ligada; o perfil que o guarda segue mostrando-o, e sem a extensão a
chave fica e o estilo fica vazio (D-3010-O-ESTILO-PEDIDO-SO-APARECE-COM-A-EXTENSAO-LIGADA).

MORDIDAS (06/12/2026): o estilo de volta ao catálogo, o ``trazer`` que não troca, o
``estilos_pedidos`` que lê a desligada, o ``moldes_a_vista`` sem os trazidos e cada recusa
arrancada reprovam o seu caso.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.interface.pacotes import Contexto, a06_navegacao, a10_perfis
from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.manifesto import (
    Manifesto,
    ManifestoRecusadoError,
    estilos_pedidos,
    ler_manifesto,
)
from hefesto_dualsense4unix.profiles import estilos_de_jogo, loader
from hefesto_dualsense4unix.profiles.schema import MatchCriteria, Profile

from tests.unit.estilo_trazido_de_mentira import CHAVE, DECLARADO, ROTULO, esquecer, trazidos

NOITE = "Noite"
TARDE = "Tarde"
BASE: dict[str, Any] = {"id": "pede", "nome": "Pede", "api": ">=2,<3", "tipos": ["tema"],
                        "tema": {}}
BASE["versao"] = "1.0.0"  # (noqa-acento)
BASE["licenca"] = "MIT"


class PonteDeMentira:
    def profile_switch(self, nome: str) -> bool:
        return True

    def profile_reaplicar(self, nome: str, *, prender: bool = False) -> bool:
        return True

    def chamar(self, metodo: str, *a: Any, **kw: Any) -> Any:
        return True

    def resultado(self, metodo: str, *a: Any, **kw: Any) -> Any:
        return {}


@pytest.fixture
def lg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[instalador.Lugares]:
    lugares = instalador.Lugares(codigo=tmp_path / "codigo",  # (noqa-acento)
                                 dados=tmp_path / "dados", registro=tmp_path / "mods.json",
                                 estado=tmp_path / "estado.json")
    monkeypatch.setattr(instalador.Lugares, "do_xdg", classmethod(lambda cls: lugares))
    for nome, valor in (("_ESCOLHIDO", ""), ("_ARMADO", None), ("_PROCURA", ""),
                        ("_PINTADO_PARA", ""), ("_ULTIMO_TIQUE", 0.0),
                        ("_RECUSA_DO_JOGO", ("", ""))):
        monkeypatch.setattr(a10_perfis, nome, valor, raising=False)
    monkeypatch.setattr(a13, "_EDITANDO", {}, raising=False)
    esquecer()
    yield lugares
    esquecer()


def _instalada(lg: instalador.Lugares, *, estilos: list[Any] | None = None,
               ligada: bool = True, mod_id: str = "pede") -> None:
    pasta = lg.codigo / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    manifesto = {**BASE, "id": mod_id, "estilos": [DECLARADO] if estilos is None else estilos}
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    registro = instalador.ler_registro(lg.registro)
    registro[mod_id] = instalador.Entrada(
        id=mod_id, nome="Pede", versao="1.0.0", origem="local", endereco=str(pasta),
        permissoes_aceitas=[], ligada=ligada, ligada_em="2026-10-30T10:00:00")
    instalador.gravar_registro(lg.registro, registro)


def _ctx() -> Contexto:
    return Contexto(state={"active_profile": NOITE}, mesa=[], conectados=[], estados={})


def _desinstalada(lg: instalador.Lugares, mod_id: str = "pede") -> None:
    registro = instalador.ler_registro(lg.registro)
    registro.pop(mod_id, None)
    instalador.gravar_registro(lg.registro, registro)


def _o_disco() -> None:
    loader.save_profile(Profile(name=NOITE, match=MatchCriteria(window_class=["noite"]),
                                estilo=CHAVE), origem="régua")
    loader.save_profile(Profile(name=TARDE, match=MatchCriteria(window_class=["tarde"])),
                        origem="régua")


def _opcoes_do_estilo(nome: str) -> list[tuple[str, str]]:
    a10_perfis.selecionar(_ctx(), {"hefPerfil": nome}, PonteDeMentira())
    bloco = a10_perfis.pacote(_ctx())["blocos"][a10_perfis.SELETOR_DOS_ESTILOS]
    return re.findall(r"<option([^>]*)>([^<]*)</option>", bloco)


def _rotulos(opcoes: list[tuple[str, str]]) -> list[str]:
    return [texto for _atr, texto in opcoes]


def _escolhido(opcoes: list[tuple[str, str]]) -> list[str]:
    return [texto for atr, texto in opcoes if "selected" in atr]


def test_o_manifesto_aceita_o_estilo_que_se_declara() -> None:
    declarados = Manifesto.model_validate({**BASE, "estilos": [DECLARADO]}).estilos
    assert [e.chave for e in declarados] == [CHAVE]
    assert declarados[0].estilo().familia == tuple(DECLARADO["cor"])
    assert Manifesto.model_validate(BASE).estilos == [], "sem o campo, nenhum pedido"


@pytest.mark.parametrize(("estilos", "frase"), [
    ([CHAVE], "o estilo se declara inteiro"),
    ([{**DECLARADO, "chave": "fps"}], "«fps» já é um estilo do Hefesto"),
    ([{**DECLARADO, "chave": "arco"}], "«arco» já é um estilo do Hefesto"),
    ([{**DECLARADO, "rotulo": "Terror"}], "o rótulo «Terror» já é de um estilo do Hefesto"),
    ([{**DECLARADO, "gatilho": "Catapulta"}], "gatilho fora da lista"),
    ([{**DECLARADO, "cor": [300, 0, 0]}], "três números de 0 a 255"),
    ([{**DECLARADO, "cor": [0, 0, 0]}], "não separa quatro unidades"),
    ([{**DECLARADO, "botoes": {}}], "sem molde, omita o campo"),
    ([{**DECLARADO, "botoes": {"cross": "BTN_QUE_NAO_EXISTE"}}], "fora do que um perfil aceita"),
    ([DECLARADO, DECLARADO], "estilo repetido"),
    ([{**DECLARADO, "chaves_antigas": ["fps"]}], "«fps» já é um estilo do Hefesto"),
    ([{**DECLARADO, "chaves_antigas": [CHAVE]}], "a chave antiga é a própria chave"),
    ([{**DECLARADO, "chaves_antigas": ["quieto", "quieto"]}], "chave antiga repetida"),
    ([{**DECLARADO, "chaves_antigas": ["Quieto!"]}], "chave fora da forma"),
])
def test_o_manifesto_recusa(tmp_path: Path, estilos: list[Any], frase: str) -> None:
    (tmp_path / "hefesto-mod.json").write_text(json.dumps({**BASE, "estilos": estilos}),
                                               encoding="utf-8")
    with pytest.raises(ManifestoRecusadoError, match=re.escape(frase)):
        ler_manifesto(tmp_path)


def test_o_catalogo_de_fabrica_nao_tem_estilo_pedido() -> None:
    """D-0612-O-ESTILO-PEDIDO-VEM-DA-EXTENSAO-QUE-O-TRAZ: o Hefesto sozinho não traz nenhum."""
    assert [e.chave for e in estilos_de_jogo.ESTILOS if e.so_quando_pedido] == []
    assert not [m.chave for m in loader.MOLDES_DE_PERFIL if m.so_com_o_estilo]


def test_instalar_cria_o_estilo_e_desinstalar_o_esvazia(lg: instalador.Lugares) -> None:
    """D-0612-O-ESTILO-PEDIDO-VEM-DA-EXTENSAO-QUE-O-TRAZ."""
    estilos_pedidos()
    assert CHAVE not in estilos_de_jogo.POR_CHAVE, "sem extensão, o estilo não existe"
    _instalada(lg, ligada=False)
    estilos_pedidos()
    trazido = estilos_de_jogo.POR_CHAVE[CHAVE]
    assert trazido.rotulo == ROTULO and estilos_de_jogo.POR_ROTULO[ROTULO] is trazido
    assert estilos_de_jogo.estilo_que_pinta(CHAVE) is trazido
    assert loader.MOLDE_POR_CHAVE[CHAVE].so_com_o_estilo == CHAVE
    _desinstalada(lg)
    estilos_pedidos()
    assert CHAVE not in estilos_de_jogo.POR_CHAVE and ROTULO not in estilos_de_jogo.POR_ROTULO
    assert CHAVE not in loader.MOLDE_POR_CHAVE
    assert estilos_de_jogo.estilo_que_pinta(CHAVE) is None, "sem a extensão, o estilo fica vazio"


def test_so_a_extensao_ligada_pede(lg: instalador.Lugares) -> None:
    """D-3010-O-ESTILO-PEDIDO-SO-APARECE-COM-A-EXTENSAO-LIGADA."""
    assert estilos_pedidos() == frozenset(), "sem extensão, nada se pede"
    _instalada(lg, ligada=False)
    assert estilos_pedidos() == frozenset(), "a desligada esconde igual à desinstalada"
    _instalada(lg)
    assert estilos_pedidos() == {CHAVE}
    _instalada(lg, estilos=[])
    assert estilos_pedidos() == frozenset(), "o manifesto novo, sem o pedido, esconde de novo"
    assert CHAVE not in estilos_de_jogo.POR_CHAVE, "o manifesto novo, sem o estilo, o tira"


def test_o_manifesto_que_nao_abre_nao_pede(lg: instalador.Lugares) -> None:
    _instalada(lg)
    (lg.codigo / "pede" / "hefesto-mod.json").write_text("{", encoding="utf-8")
    assert estilos_pedidos() == frozenset()


def test_sem_extensao_a_lista_nao_oferece_o_estilo(lg: instalador.Lugares) -> None:
    _o_disco()
    opcoes = _opcoes_do_estilo(TARDE)
    assert ROTULO not in _rotulos(opcoes)
    assert _rotulos(opcoes)[:2] == ["—", "Nativo"] and _rotulos(opcoes)[-1] == "Personalizado"
    assert _escolhido(opcoes) == ["—"], "sem estilo guardado, o travessão abre a lista"
    assert 'data-dica="O jogo decide"' in opcoes[1][0]


def test_com_a_extensao_ligada_a_lista_oferece_e_desligada_esconde(
        lg: instalador.Lugares) -> None:
    """D-3010-O-ESTILO-PEDIDO-SO-APARECE-COM-A-EXTENSAO-LIGADA."""
    _o_disco()
    _instalada(lg)
    rotulos = _rotulos(_opcoes_do_estilo(TARDE))
    assert ROTULO in rotulos and rotulos[-1] == "Personalizado", "o trazido fecha antes do seu"
    _instalada(lg, ligada=False)
    assert ROTULO not in _rotulos(_opcoes_do_estilo(TARDE))


def test_o_perfil_que_guarda_o_estilo_o_mostra_com_a_extensao_desligada(
        lg: instalador.Lugares) -> None:
    """D-3010-O-PERFIL-QUE-GUARDA-O-ESTILO-PEDIDO-O-MANTEM."""
    _o_disco()
    _instalada(lg, ligada=False)
    assert loader.load_profile(NOITE).estilo == CHAVE, "a escolha de quem usa não se apaga"
    opcoes = _opcoes_do_estilo(NOITE)
    assert _escolhido(opcoes) == [ROTULO], "a tela diz o estilo que o perfil guarda"
    assert ROTULO not in _rotulos(_opcoes_do_estilo(TARDE)), "o estilo vazou para outro perfil"


def test_sem_a_extensao_o_perfil_guarda_a_chave_e_o_estilo_fica_vazio(
        lg: instalador.Lugares) -> None:
    """D-0612-O-ESTILO-PEDIDO-VEM-DA-EXTENSAO-QUE-O-TRAZ: nada se apaga, nada se inventa."""
    _o_disco()
    assert loader.load_profile(NOITE).estilo == CHAVE
    opcoes = _opcoes_do_estilo(NOITE)
    assert ROTULO not in _rotulos(opcoes) and _escolhido(opcoes) == ["—"]
    _instalada(lg)
    assert _escolhido(_opcoes_do_estilo(NOITE)) == [ROTULO], "reinstalada, a escolha volta"


def test_o_gesto_recusa_o_estilo_sem_a_extensao_ligada(lg: instalador.Lugares) -> None:
    _o_disco()
    a10_perfis.selecionar(_ctx(), {"hefPerfil": TARDE}, PonteDeMentira())
    with pytest.raises(RuntimeError, match="não é um dos estilos de jogo"):
        a10_perfis.editor_estilo(_ctx(), {"valor": ROTULO}, PonteDeMentira())
    _instalada(lg, ligada=False)
    with pytest.raises(RuntimeError, match="só aparece com a extensão"):
        a10_perfis.editor_estilo(_ctx(), {"valor": ROTULO}, PonteDeMentira())
    assert loader.load_profile(TARDE).estilo is None


def test_o_gesto_grava_o_estilo_com_a_extensao(lg: instalador.Lugares) -> None:
    _o_disco()
    _instalada(lg)
    a10_perfis.selecionar(_ctx(), {"hefPerfil": TARDE}, PonteDeMentira())
    a10_perfis.editor_estilo(_ctx(), {"valor": ROTULO}, PonteDeMentira())
    assert loader.load_profile(TARDE).estilo == CHAVE


def test_trocar_o_estilo_do_perfil_com_a_extensao_desligada_o_tira_da_lista(
        lg: instalador.Lugares) -> None:
    """D-3010-O-PERFIL-QUE-GUARDA-O-ESTILO-PEDIDO-O-MANTEM."""
    _o_disco()
    _instalada(lg, ligada=False)
    a10_perfis.selecionar(_ctx(), {"hefPerfil": NOITE}, PonteDeMentira())
    a10_perfis.editor_estilo(_ctx(), {"valor": "Terror"}, PonteDeMentira())
    assert loader.load_profile(NOITE).estilo == "terror"
    opcoes = _opcoes_do_estilo(NOITE)
    assert ROTULO not in _rotulos(opcoes) and _escolhido(opcoes) == ["Terror"]


def _moldes(html: str) -> list[str]:
    grupo = re.search(r'<optgroup label="Moldes">(.*?)</optgroup>', html, flags=re.S)
    return re.findall(r">([^<]+)</option>", grupo.group(1) if grupo else html)


def _moldes_do_mapa(ctx: Contexto) -> list[str]:
    """Os moldes que a porta do Mapa aceita agora, pelo nome."""
    return [m.nome for m in a13._moldes_a_vista(ctx.state.get("active_profile"))]


def test_o_molde_do_mapa_so_aparece_com_a_extensao(lg: instalador.Lugares) -> None:
    ctx = _ctx()
    assert ROTULO not in _moldes_do_mapa(ctx)
    assert not a13._chave_valida(ctx, f"{a13.MOLDE}{CHAVE}")
    _instalada(lg)
    assert ROTULO in _moldes_do_mapa(ctx)
    assert a13._chave_valida(ctx, f"{a13.MOLDE}{CHAVE}")


def test_o_molde_da_navegacao_so_aparece_com_a_extensao_ou_escolhido(
        lg: instalador.Lugares) -> None:
    molde = f"{a06_navegacao.PREFIXO_DO_MOLDE}{CHAVE}"
    outro = f"{a06_navegacao.PREFIXO_DO_MOLDE}point_and_click"
    assert ROTULO not in _moldes(a06_navegacao._opcoes_dos_moldes(outro))
    with pytest.raises(ValueError, match="não existe"):
        a06_navegacao.point_and_click_perfil(Contexto(state={}, mesa=[], conectados=[],
                                                      estados={}),
                                             {"valor": molde}, PonteDeMentira())
    _instalada(lg, ligada=False)
    assert ROTULO in _moldes(a06_navegacao._opcoes_dos_moldes(molde)), (
        "o molde já escolhido sumiu da lista")
    with pytest.raises(ValueError, match="só aparece com a extensão"):
        a06_navegacao.point_and_click_perfil(Contexto(state={}, mesa=[], conectados=[],
                                                      estados={}),
                                             {"valor": molde}, PonteDeMentira())
    _instalada(lg)
    assert ROTULO in _moldes(a06_navegacao._opcoes_dos_moldes(outro))
    a06_navegacao.point_and_click_perfil(Contexto(state={}, mesa=[], conectados=[], estados={}),
                                         {"valor": molde}, PonteDeMentira())
    a06_navegacao._A_MAQUINA = None
    assert a06_navegacao._o_point_and_click_de_hoje() == molde


def test_o_mapa_abre_no_molde_que_a_navegacao_guarda_com_a_extensao_desligada(
        lg: instalador.Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-3010-O-PERFIL-QUE-GUARDA-O-ESTILO-PEDIDO-O-MANTEM: o molde escolhido na Navegação segue
    na lista do Mapa, que é a página que o «Point and click» da Navegação abre (fora do jogo, nele;
    com jogo ativo, no jogo, pela D-0112-O-POINT-AND-CLICK-DO-JOGO-MORA-NO-JOGO)."""
    _instalada(lg, ligada=False)
    molde = f"{a13.MOLDE}{CHAVE}"
    monkeypatch.setattr(a06_navegacao, "_o_point_and_click_de_hoje",
                        lambda ativo=None: molde)
    ctx = _ctx()
    fora = Contexto(state={"active_profile": loader.NOME_DO_PADRAO}, mesa=[], conectados=[],
                    estados={})
    assert a13._chave_do_point_and_click(fora) == molde, "o Mapa abriu em outro perfil"
    assert a13._chave_do_point_and_click(ctx) == a13.NAV, "com jogo ativo, o Mapa abre no jogo"
    assert ROTULO in _moldes_do_mapa(ctx)
    a13.mapa_perfil(ctx, {"valor": molde}, PonteDeMentira())
    monkeypatch.setattr(a06_navegacao, "_o_point_and_click_de_hoje",
                        lambda ativo=None: f"{a13.MOLDE}point_and_click")
    a13._EDITANDO.clear()
    assert ROTULO not in _moldes_do_mapa(ctx)
    with pytest.raises(RuntimeError, match="não conheço o perfil"):
        a13.mapa_perfil(ctx, {"valor": molde}, PonteDeMentira())


def test_outro_estilo_de_outra_extensao_funciona_igual(lg: instalador.Lugares) -> None:
    _o_disco()
    outro = {**DECLARADO, "chave": "calmo", "rotulo": "Calmo", "cor": [40, 120, 255]}
    outro.pop("botoes")
    _instalada(lg, estilos=[outro], mod_id="outra")
    assert estilos_pedidos() == {"calmo"}
    rotulos = _rotulos(_opcoes_do_estilo(TARDE))
    assert "Calmo" in rotulos and ROTULO not in rotulos
    a10_perfis.editor_estilo(_ctx(), {"valor": "Calmo"}, PonteDeMentira())
    assert loader.load_profile(TARDE).estilo == "calmo"
    _instalada(lg, estilos=[outro], mod_id="outra", ligada=False)
    a10_perfis.selecionar(_ctx(), {"hefPerfil": NOITE}, PonteDeMentira())
    with pytest.raises(RuntimeError, match="só aparece com a extensão"):
        a10_perfis.editor_estilo(_ctx(), {"valor": "Calmo"}, PonteDeMentira())


def test_duas_extensoes_com_o_mesmo_estilo_nao_duplicam(lg: instalador.Lugares) -> None:
    _o_disco()
    _instalada(lg, mod_id="pede")
    _instalada(lg, mod_id="segunda")
    assert estilos_pedidos() == {CHAVE}
    assert _rotulos(_opcoes_do_estilo(TARDE)).count(ROTULO) == 1
    assert _moldes_do_mapa(_ctx()).count(ROTULO) == 1
    _instalada(lg, mod_id="pede", ligada=False)
    assert ROTULO in _rotulos(_opcoes_do_estilo(TARDE)), "a outra ligada ainda pede"
    _instalada(lg, mod_id="segunda", ligada=False)
    assert ROTULO not in _rotulos(_opcoes_do_estilo(TARDE))


def test_o_estilo_torto_recusa_so_aquela_extensao(lg: instalador.Lugares) -> None:
    _o_disco()
    _instalada(lg, estilos=[{**DECLARADO, "chave": "fps"}], mod_id="torta")
    with pytest.raises(ManifestoRecusadoError, match="«fps» já é um estilo do Hefesto"):
        ler_manifesto(lg.codigo / "torta")
    assert estilos_pedidos() == frozenset()
    assert ROTULO not in _rotulos(_opcoes_do_estilo(TARDE))
    _instalada(lg, mod_id="pede")
    assert estilos_pedidos() == {CHAVE}, "a extensão torta derrubou o pedido da outra"
    assert ROTULO in _rotulos(_opcoes_do_estilo(TARDE))


def test_o_cli_guarda_o_estilo_do_json_sem_a_extensao(
        lg: instalador.Lugares, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """O `profile apply --file` é o arquivo do perfil: guarda o estilo, como a decisão manda."""
    from typer.testing import CliRunner

    import hefesto_dualsense4unix.app.ipc_bridge as ponte
    from hefesto_dualsense4unix.cli.app import app

    monkeypatch.setattr(ponte, "_run_call", lambda *a, **kw: {"active_profile": "Noite JSON"})
    corpo = tmp_path / "noite.json"
    corpo.write_text(json.dumps({"name": "Noite JSON", "match": {"type": "manual"},
                                 "estilo": CHAVE}), encoding="utf-8")
    saida = CliRunner().invoke(app, ["profile", "apply", "--file", str(corpo)])
    assert saida.exit_code == 0, saida.output
    assert loader.load_profile("Noite JSON").estilo == CHAVE
    _instalada(lg, ligada=False)
    assert _escolhido(_opcoes_do_estilo("Noite JSON")) == [ROTULO]


def test_o_estilo_trazido_sem_timbre_cala_o_timbre_e_o_outro_o_toca() -> None:
    """O ``sem_timbre`` do manifesto é o que o Retrô é no catálogo: o rumble fica no seno."""
    from hefesto_dualsense4unix.integrations import classe_do_rumble as classes
    from hefesto_dualsense4unix.profiles import formas_de_haptica as formas

    com_timbre = {**DECLARADO, "chave": "calmo", "rotulo": "Calmo", "cor": [40, 120, 255],
                  "sem_timbre": False}
    with trazidos(DECLARADO, com_timbre):
        assert formas.timbre_do_rumble(CHAVE, formas.IMPACTO, classes.GOLPE) is None
        assert formas.timbre_do_rumble("calmo", formas.IMPACTO, classes.GOLPE) == "golpe:impacto"


ANTIGA = "quieto"


def test_o_perfil_com_a_chave_antiga_segue_no_estilo_que_a_declara(
        lg: instalador.Lugares) -> None:
    """D-0612-O-ESTILO-TRAZIDO-GUARDA-AS-CHAVES-ANTIGAS: o alias mora no manifesto da extensão."""
    from hefesto_dualsense4unix.mods.porta import _estilo_do_catalogo

    loader.save_profile(Profile(name=NOITE, match=MatchCriteria(window_class=["noite"]),
                                estilo=ANTIGA), origem="régua")
    _instalada(lg)
    estilos_pedidos()
    assert estilos_de_jogo.chave_do_catalogo(ANTIGA) == ANTIGA, "sem o alias, nada muda"
    assert ANTIGA not in estilos_de_jogo.POR_CHAVE
    assert _escolhido(_opcoes_do_estilo(NOITE)) == ["—"]
    _instalada(lg, estilos=[{**DECLARADO, "chaves_antigas": [ANTIGA]}])
    estilos_pedidos()
    assert estilos_de_jogo.chave_do_catalogo(ANTIGA) == CHAVE
    assert estilos_de_jogo.POR_CHAVE[ANTIGA] is estilos_de_jogo.POR_CHAVE[CHAVE]
    assert _estilo_do_catalogo(ANTIGA) == CHAVE, "o jogo.estilo diz a chave de hoje"
    assert _escolhido(_opcoes_do_estilo(NOITE)) == [ROTULO], "o perfil velho segue no estilo"
    assert loader.load_profile(NOITE).estilo == ANTIGA, "o arquivo do perfil não se reescreve"
    _desinstalada(lg)
    estilos_pedidos()
    assert ANTIGA not in estilos_de_jogo.POR_CHAVE
    assert estilos_de_jogo.chave_do_catalogo(ANTIGA) == ANTIGA
