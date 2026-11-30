"""O layout montado em outro programa vira perfil (29/11/2026).

A sprint O-LAYOUT-DE-OUTRO-PROGRAMA-VIRA-PERFIL-01. Um layout da Steam de exemplo (A trocado por B,
giro como analógico) vira remapeamento e movimento no perfil; um XML do DS4Windows de exemplo vira
botões, luz e zona morta; o «Importar» do rodapé aceita o XML. Layout vazio, ilegível ou de fora
do que o perfil entende não cria seção nenhuma. Nada leva o endereço de controle algum: as seções
valem para o perfil, nos quatro controles. Na janela dos impedimentos da aba Experimental, o jogo
que saiu do Steam Input mostra o resumo do layout e o «Levar ao perfil».

MORDIDAS: sem a conferência do layout vazio nasce seção; sem o filtro do ativador cheio o toque
longo entra; sem o limpa-colisão o remapeamento reprova no schema; sem a recusa da declaração de
tipo o XML com entidade é lido; sem a leitura ANTES da cura o jogo perde a linha; sem o botão do
desenho a janela não leva ao perfil. Os arquivos de prova têm a forma que a Steam e o DS4Windows
gravam (a ligação «xinput_button B, , », o preset dos grupos ligados, ``<Cross>B Button</Cross>``):
sem ler a ligação como a Steam a grava, sem deixar o grupo inativo de fora, sem a saída pelo nome
do Xbox, sem deixar de fora a troca presa ao ``Trigger`` e sem deixar de fora o layout do Switch,
a régua reprova.
"""
from __future__ import annotations

import json
import pathlib
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import layout_de_outro_programa as lop
from hefesto_dualsense4unix.profiles.schema import Profile

INTERFACE = pathlib.Path(__file__).resolve().parents[2] / "src/hefesto_dualsense4unix/interface"


def _entrada(nome: str, destino: str, ativador: str = "Full_Press",
             tipo: str = "xinput_button") -> str:
    return f'''
\t\t\t"{nome}"
\t\t\t{{
\t\t\t\t"activators"
\t\t\t\t{{
\t\t\t\t\t"{ativador}"
\t\t\t\t\t{{
\t\t\t\t\t\t"bindings"
\t\t\t\t\t\t{{
\t\t\t\t\t\t\t"binding"\t\t"{tipo} {destino}, , "
\t\t\t\t\t\t}}
\t\t\t\t\t}}
\t\t\t\t}}
\t\t\t}}'''


def _grupo(ident: str, modo: str, entradas: str = "") -> str:
    corpo = f'\n\t\t"inputs"\n\t\t{{{entradas}\n\t\t}}' if entradas else ""
    return f'\n\t"group"\n\t{{\n\t\t"id"\t\t"{ident}"\n\t\t"mode"\t\t"{modo}"{corpo}\n\t}}'


def _vdf(entradas: str = "", modo_do_giro: str = "gyro_to_joystick_camera",
         estado_do_giro: str = "gyro active", mais: str = "", ligacoes: str = "") -> str:
    """O VDF na forma em que a Steam o grava: grupos, e o ``preset`` que diz quais estão ligados."""
    giro = _grupo("7", modo_do_giro) if modo_do_giro else ""
    preset = (f'\n\t"preset"\n\t{{\n\t\t"id"\t\t"0"\n\t\t"name"\t\t"Default"'
              f'\n\t\t"group_source_bindings"\n\t\t{{'
              f'\n\t\t\t"0"\t\t"button_diamond active"'
              f'\n\t\t\t"7"\t\t"{estado_do_giro}"{ligacoes}\n\t\t}}\n\t}}')
    return (f'"controller_mappings"\n{{\n\t"version"\t\t"3"'
            f'{_grupo("0", "four_buttons", entradas)}{giro}{mais}{preset}\n}}\n')


A_POR_B = _entrada("button_a", "B") + _entrada("button_b", "A")


def _xml(corpo: str = "") -> str:
    return f'<?xml version="1.0" encoding="utf-8"?>\n<DS4Windows>{corpo}</DS4Windows>'


XML_DE_EXEMPLO = _xml(
    "<Color>10,200,30</Color><LSDeadZone>13</LSDeadZone><RSDeadZone>6</RSDeadZone>"
    "<Control><Button><Cross>B Button</Cross><Circle>A Button</Circle>"
    "<DpadUp>Up Button</DpadUp></Button><Key /><Macro /></Control>")

BASE = {"name": "Jogo", "version": 1, "match": {"type": "any"}}


class TestOLayoutDaSteam:
    def test_a_trocada_por_b_e_o_giro_como_analogico(self) -> None:
        layout = lop.layout_da_steam(_vdf(A_POR_B))
        assert dict(layout.remapeamento) == {"cross": "circle", "circle": "cross"}
        assert layout.giro_no_analogico and not layout.vazio
        assert layout.resumo() == "Cruz ↔ Círculo · mira no giro"
        perfil = Profile.model_validate(layout.aplicar(BASE))
        assert perfil.remapeamento == {"cross": "circle", "circle": "cross"}
        assert perfil.movimento is not None and perfil.movimento.destino == "analogico_direito"

    def test_o_giro_sozinho_e_o_botao_sozinho_valem_cada_um(self) -> None:
        so_giro = lop.layout_da_steam(_vdf())
        assert so_giro.giro_no_analogico and not so_giro.remapeamento
        assert so_giro.resumo() == "mira no giro"
        so_botao = lop.layout_da_steam(_vdf(_entrada("button_x", "Y"), modo_do_giro=""))
        assert dict(so_botao.remapeamento) == {"square": "triangle"}
        assert not so_botao.giro_no_analogico and so_botao.resumo() == "Quadrado → Triângulo"

    @pytest.mark.parametrize("texto", [
        "", "isto não é VDF", '"controller_mappings"\n{\n}\n', '"outra_coisa"\n{\n}\n',
        _vdf(modo_do_giro=""), _vdf(_entrada("button_a", "A"), modo_do_giro=""),
        _vdf(_entrada("button_a", "B", ativador="Long_Press"), modo_do_giro=""),
        _vdf(_entrada("button_a", "KEY_B", tipo="key_press"), modo_do_giro=""),
        _vdf(_entrada("button_a", "B", tipo="mouse_button"), modo_do_giro=""),
        '"controller_mappings"\n{\n\t"group"\n',
    ])
    def test_layout_vazio_nao_cria_secao(self, texto: str) -> None:
        layout = lop.layout_da_steam(texto)
        assert layout.vazio and not layout.remapeamento
        assert layout.aplicar(BASE) == BASE
        assert layout.resumo() == ""

    def test_duas_entradas_no_mesmo_botao_ficam_com_a_primeira_e_o_perfil_valida(self) -> None:
        entradas = _entrada("button_a", "B") + _entrada("button_x", "B")
        layout = lop.layout_da_steam(_vdf(entradas, modo_do_giro=""))
        assert dict(layout.remapeamento) == {"cross": "circle"}
        Profile.model_validate(layout.aplicar(BASE))

    def test_o_layout_nao_leva_endereco_de_controle_nenhum(self) -> None:
        dados = lop.layout_da_steam(_vdf(A_POR_B)).aplicar(BASE)
        assert "controllers" not in dados
        assert set(dados) <= {"name", "version", "match", "remapeamento", "movimento"}

    def test_o_grupo_inativo_e_a_troca_de_modo_nao_contam(self) -> None:
        inativo = _grupo("3", "four_buttons", _entrada("button_a", "Y"))
        so_segurando = _vdf(modo_do_giro="", mais=inativo,
                            ligacoes='\n\t\t\t"3"\t\t"button_diamond active modeshift"')
        assert lop.layout_da_steam(so_segurando).vazio
        fora = _vdf(A_POR_B, mais=inativo, estado_do_giro="gyro inactive",
                    ligacoes='\n\t\t\t"3"\t\t"button_diamond inactive"')
        layout = lop.layout_da_steam(fora)
        assert dict(layout.remapeamento) == {"cross": "circle", "circle": "cross"}
        assert not layout.giro_no_analogico

    def test_sem_o_preset_nenhum_grupo_esta_ligado(self) -> None:
        sem = _vdf(A_POR_B).split('\n\t"preset"')[0] + "\n}\n"
        assert lop.layout_da_steam(sem).vazio

    def test_options_e_create_pela_fileira_de_cima(self) -> None:
        cima = _grupo("7", "switches", _entrada("button_escape", "select")
                      + _entrada("button_menu", "start"))
        layout = lop.layout_da_steam(_vdf(modo_do_giro="", mais=cima))
        assert dict(layout.remapeamento) == {"options": "create", "create": "options"}

    def test_o_resumo_corta_no_teto_e_diz_quantos_ficaram(self) -> None:
        layout = lop.LayoutDeFora(lop.ORIGEM_STEAM, {"cross": "circle", "square": "triangle",
                                                     "l1": "r1", "dpad_up": "dpad_down"})
        assert layout.resumo() == "Cruz → Círculo · Quadrado → Triângulo · L1 → R1 · +1"


class TestOLayoutDoDS4Windows:
    def test_o_xml_de_exemplo_vira_botoes_luz_e_zona_morta(self) -> None:
        layout = lop.layout_do_ds4windows(XML_DE_EXEMPLO)
        assert dict(layout.remapeamento) == {"cross": "circle", "circle": "cross"}
        assert layout.luz == (10, 200, 30)
        assert layout.zona_morta == 10
        perfil = Profile.model_validate(layout.aplicar(BASE))
        assert perfil.leds.lightbar == (10, 200, 30)
        assert perfil.analogicos is not None and perfil.analogicos.zona_morta == 10
        assert perfil.remapeamento == {"cross": "circle", "circle": "cross"}

    def test_a_luz_pelos_tres_campos_e_a_zona_morta_tem_teto(self) -> None:
        layout = lop.layout_do_ds4windows(
            _xml("<Red>1</Red><Green>2</Green><Blue>3</Blue><LSDeadZone>127</LSDeadZone>"))
        assert layout.luz == (1, 2, 3) and layout.zona_morta == 50

    @pytest.mark.parametrize("texto", [
        "", "nem XML", "<DS4Windows>", _xml(), _xml("<Control><Button /></Control>"),
        _xml("<Color>999,0,0</Color>"), _xml("<LSDeadZone>0</LSDeadZone>"),
        _xml("<Control><Button><Cross>A Button</Cross></Button></Control>"),
        _xml("<Control><Button><Cross>Circle</Cross></Button></Control>"),
        _xml('<Control><Button><Cross Trigger="5">B Button</Cross></Button></Control>'),
        _xml("<ShiftControl><Button><Cross>B Button</Cross></Button></ShiftControl>"),
    ])
    def test_xml_sem_nada_que_o_perfil_entenda_e_vazio(self, texto: str) -> None:
        layout = lop.layout_do_ds4windows(texto)
        assert layout.vazio and layout.aplicar(BASE) == BASE

    def test_declaracao_de_tipo_ou_entidade_e_recusada_antes_de_ler(self) -> None:
        bomba = ('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "10,200,30">]>'
                 '<DS4Windows><Color>&a;</Color></DS4Windows>')
        assert lop.layout_do_ds4windows(bomba).vazio
        assert not lop.e_perfil_do_ds4windows(bomba)

    def test_so_a_raiz_do_ds4windows_conta(self) -> None:
        assert lop.e_perfil_do_ds4windows(XML_DE_EXEMPLO)
        assert not lop.e_perfil_do_ds4windows("<Outro><Color>1,2,3</Color></Outro>")
        assert not lop.e_perfil_do_ds4windows('{"name": "x"}')

    def test_perfil_do_layout_vazio_recusa(self) -> None:
        with pytest.raises(ValueError, match="não traz"):
            lop.perfil_do_layout(lop.LayoutDeFora(lop.ORIGEM_DS4WINDOWS), "x")


def _a_steam_do_jogo(casa: pathlib.Path, appid: str, arquivos: dict[str, str]) -> None:
    raiz = casa / ".steam/steam"
    conta = raiz / "userdata/1001/config"
    conta.mkdir(parents=True, exist_ok=True)
    (conta / "localconfig.vdf").write_text('"UserLocalConfigStore"\n{\n}\n', encoding="utf-8")
    pasta = raiz / "steamapps/common/Steam Controller Configs/1001/config" / appid
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, texto in arquivos.items():
        (pasta / nome).write_text(texto, encoding="utf-8")


class TestOLayoutDoJogoNaSteam:
    def test_acha_o_layout_na_pasta_do_jogo_pela_preferencia(self, tmp_path: pathlib.Path) -> None:
        _a_steam_do_jogo(tmp_path, "4242", {
            "controller_xboxone.vdf": _vdf(_entrada("button_x", "Y"), modo_do_giro=""),
            "controller_ps5.vdf": _vdf(A_POR_B),
        })
        layout = lop.layout_do_jogo("4242", tmp_path)
        assert layout.resumo() == "Cruz ↔ Círculo · mira no giro"

    def test_o_layout_de_outro_controle_fica_de_fora(self, tmp_path: pathlib.Path) -> None:
        _a_steam_do_jogo(tmp_path, "4243", {
            "controller_switch_pro.vdf": _vdf(A_POR_B),
            "controller_mobile_touch.vdf": _vdf(A_POR_B),
        })
        assert lop.layout_do_jogo("4243", tmp_path).vazio

    def test_jogo_sem_pasta_ou_com_arquivo_vazio_e_layout_vazio(
            self, tmp_path: pathlib.Path) -> None:
        _a_steam_do_jogo(tmp_path, "1", {"controller_ps5.vdf": "lixo"})
        assert lop.layout_do_jogo("1", tmp_path).vazio
        assert lop.layout_do_jogo("2", tmp_path).vazio
        assert lop.layout_do_jogo("../x", tmp_path).vazio


class TestLevarAoPerfilDoJogo:
    def test_o_perfil_do_jogo_ganha_so_as_secoes_do_layout(self) -> None:
        from hefesto_dualsense4unix.profiles import loader

        antes = Profile.model_validate({
            "name": "Jogo Um", "version": 1, "priority": 9,
            "match": {"type": "criteria", "window_class": ["steam_app_4242"]}})
        loader.save_profile(antes, origem="régua")
        layout = lop.layout_da_steam(_vdf(A_POR_B))
        assert lop.levar_ao_perfil_do_jogo("4242", layout, "Jogo Um") == "Jogo Um"
        depois = loader.load_profile("Jogo Um")
        assert depois.remapeamento == {"cross": "circle", "circle": "cross"}
        assert depois.movimento is not None and depois.movimento.destino == "analogico_direito"
        assert depois.priority == 9 and depois.controllers is None

    def test_jogo_sem_perfil_ganha_um_que_casa_so_com_ele(self) -> None:
        from hefesto_dualsense4unix.profiles import loader

        layout = lop.layout_da_steam(_vdf(A_POR_B))
        nome = lop.levar_ao_perfil_do_jogo("777", layout, "Jogo Novo")
        perfil = loader.load_profile(nome)
        assert perfil.name == "Jogo Novo" and perfil.match.window_class == ["steam_app_777"]
        assert perfil.remapeamento == {"cross": "circle", "circle": "cross"}

    def test_layout_vazio_recusa_e_nao_grava(self) -> None:
        from hefesto_dualsense4unix.profiles import loader

        with pytest.raises(ValueError, match="não traz"):
            lop.levar_ao_perfil_do_jogo("888", lop.layout_da_steam(""), "Nada")
        assert loader.perfil_em_disco("Nada") is None


def _a07() -> Any:
    sys.path.insert(0, str(INTERFACE))
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores

    return a07_lancadores


@pytest.fixture
def janela(monkeypatch: pytest.MonkeyPatch):
    from hefesto_dualsense4unix.integrations import impedimentos_da_steam as imp

    a07 = _a07()
    monkeypatch.setattr(a07.VIGIA, "_disparar", lambda: None)
    a07._MEXIDA.limpar()
    restam = [imp.Impedimento("4242", "Jogo Um", imp.ENTRADA),
              imp.Impedimento("222", "Jogo Dois", imp.PROTON)]
    lidos: list[str] = []
    monkeypatch.setattr(a07, "_sondar_a_steam", lambda: tuple(restam))
    monkeypatch.setattr(a07, "_montar_a_conf", lambda *_a, **_k: None)
    monkeypatch.setattr(a07, "_a_pintura_agora", lambda ctx: {"blocos": {
        "#imp-janela": a07._MEXIDA.html_imp}})

    def curar(alvo, *, home=None):
        for i in alvo:
            restam.remove(i)
        return "Resolvido."

    def ler(appid: str, home: Any = None) -> Any:
        lidos.append(appid)
        return lop.layout_da_steam(_vdf(A_POR_B))

    monkeypatch.setattr(imp, "curar", curar)
    monkeypatch.setattr(lop, "layout_do_jogo", ler)
    yield SimpleNamespace(a07=a07, restam=restam, lidos=lidos)
    a07._MEXIDA.limpar()


def _ponte_de_mentira() -> Any:
    return SimpleNamespace(profile_reaplicar=lambda *_a, **_k: {}, chamar=lambda *_a, **_k: True)


def _ctx() -> Any:
    sys.path.insert(0, str(INTERFACE))
    import pacotes

    return pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})


class TestAJanelaDosImpedimentosLevaOLayout:
    def test_o_jogo_que_sai_do_steam_input_mostra_o_layout_e_o_botao(self, janela) -> None:
        a07, ctx = janela.a07, _ctx()
        a07.ver_impedimentos(ctx, {"v": "steam"}, SimpleNamespace())
        carga = a07.resolver_impedimento(ctx, {"v": "entrada:4242"}, SimpleNamespace())
        html = carga["blocos"]["#imp-janela"]
        assert janela.lidos == ["4242"], "o layout não foi lido antes da cura"
        assert "Cruz ↔ Círculo · mira no giro" in html
        assert 'data-gesto="layout-da-steam-no-perfil" data-v="entrada:4242"' in html
        assert ">Levar ao perfil<" in html
        assert "Leva a troca de botões e a mira ao perfil do Jogo Um" in html
        assert "Para mantê-lo inteiro, use o modo Steam Input" in html
        assert "Jogo Dois" in html and 'data-gesto="resolver-impedimento"' in html

    def test_o_gesto_leva_ao_perfil_e_a_linha_sai_sem_recado(self, janela) -> None:
        from hefesto_dualsense4unix.profiles import loader

        a07, ctx = janela.a07, _ctx()
        a07.resolver_impedimento(ctx, {"v": "entrada:4242"}, SimpleNamespace())
        carga = a07.layout_da_steam_no_perfil(ctx, {"v": "entrada:4242"}, _ponte_de_mentira())
        assert "recado" not in carga
        assert "Levar ao perfil" not in carga["blocos"]["#imp-janela"]
        perfil = next(p for p in loader.load_all_profiles()
                      if "steam_app_4242" in (getattr(p.match, "window_class", None) or []))
        assert perfil.remapeamento == {"cross": "circle", "circle": "cross"}
        with pytest.raises(RuntimeError, match="já foi levado"):
            a07.layout_da_steam_no_perfil(ctx, {"v": "entrada:4242"}, _ponte_de_mentira())

    def test_sem_layout_o_jogo_sai_da_lista_como_sempre(self, janela, monkeypatch) -> None:
        a07, ctx = janela.a07, _ctx()
        monkeypatch.setattr(lop, "layout_do_jogo", lambda *_a, **_k: lop.layout_da_steam(""))
        carga = a07.resolver_impedimento(ctx, {"v": "entrada:4242"}, SimpleNamespace())
        assert "Jogo Um" not in carga["blocos"]["#imp-janela"]
        assert "Levar ao perfil" not in carga["blocos"]["#imp-janela"]

    def test_a_leitura_que_falha_nao_atrapalha_a_cura(self, janela, monkeypatch) -> None:
        a07, ctx = janela.a07, _ctx()

        def quebra(*_a: Any, **_k: Any) -> Any:
            raise OSError("pasta sem leitura")

        monkeypatch.setattr(lop, "layout_do_jogo", quebra)
        carga = a07.resolver_impedimento(ctx, {"v": "entrada:4242"}, SimpleNamespace())
        assert carga["recado"] == "Resolvido." and not a07._MEXIDA.layouts

    def test_o_proton_nao_tem_layout_para_levar(self, janela) -> None:
        a07, ctx = janela.a07, _ctx()
        a07.resolver_impedimento(ctx, {"v": "proton:222"}, SimpleNamespace())
        assert janela.lidos == [] and not a07._MEXIDA.layouts


class TestOImportarDoRodapeAceitaOXml:
    @staticmethod
    def _ponte(caminho: pathlib.Path) -> Any:
        return SimpleNamespace(
            escolher_arquivo=lambda *_a, **_k: str(caminho),
            chamar=lambda *_a, **_k: True, resultado=lambda *_a, **_k: {})

    def test_o_xml_do_ds4windows_vira_o_perfil_com_o_nome_do_arquivo(
            self, tmp_path: pathlib.Path) -> None:
        from hefesto_dualsense4unix.interface.pacotes import Contexto, rodape
        from hefesto_dualsense4unix.profiles import loader

        arquivo = tmp_path / "Meu Perfil.xml"
        arquivo.write_text(XML_DE_EXEMPLO, encoding="utf-8")
        ctx = Contexto(state={"active_profile": ""}, mesa=[], conectados=[], estados={})
        rodape.importar(ctx, {}, self._ponte(arquivo))
        perfil = loader.load_profile("Meu Perfil")
        assert perfil.remapeamento == {"cross": "circle", "circle": "cross"}
        assert perfil.leds.lightbar == (10, 200, 30)
        assert perfil.analogicos is not None and perfil.analogicos.zona_morta == 10

    def test_o_xml_sem_nada_que_o_perfil_entenda_recusa_e_nao_grava(
            self, tmp_path: pathlib.Path) -> None:
        from hefesto_dualsense4unix.interface.pacotes import Contexto, rodape
        from hefesto_dualsense4unix.profiles import loader

        arquivo = tmp_path / "Vazio.xml"
        arquivo.write_text(_xml(), encoding="utf-8")
        ctx = Contexto(state={"active_profile": ""}, mesa=[], conectados=[], estados={})
        with pytest.raises(ValueError, match="não é um perfil do Hefesto"):
            rodape.importar(ctx, {}, self._ponte(arquivo))
        assert loader.perfil_em_disco("Vazio") is None

    def test_o_json_do_hefesto_continua_entrando(self, tmp_path: pathlib.Path) -> None:
        from hefesto_dualsense4unix.interface.pacotes import Contexto, rodape
        from hefesto_dualsense4unix.profiles import loader

        arquivo = tmp_path / "de-fora.json"
        arquivo.write_text(json.dumps({"name": "Corrida Z", "version": 1,
                                       "match": {"type": "any"}, "priority": 5}), encoding="utf-8")
        ctx = Contexto(state={"active_profile": ""}, mesa=[], conectados=[], estados={})
        rodape.importar(ctx, {}, self._ponte(arquivo))
        assert loader.load_profile("Corrida Z").priority == 5

    def test_o_seletor_deixa_escolher_qualquer_arquivo(self, tmp_path: pathlib.Path) -> None:
        from hefesto_dualsense4unix.interface.pacotes import Contexto, rodape

        padroes: list[str] = []

        def escolher(titulo: str, padrao: str = "", **_k: Any) -> None:
            padroes.append(padrao)

        ponte = SimpleNamespace(escolher_arquivo=escolher)
        rodape.importar(Contexto(state={}, mesa=[], conectados=[], estados={}), {}, ponte)
        assert padroes == ["*"]


class TestOArquivoQueNaoAbreDizOQueEngoliu:
    """O-EXCEPT-QUE-ENGOLE-DO-KIT-DO-MICROFONE-E-DO-LAYOUT-DIZ-O-QUE-ENGOLIU-01 (29/11/2026).

    O layout da Steam que não abre vai ao diário com o nome do arquivo e a causa, e o seguinte da
    preferência é lido. A leitura do byte da luz não depende de exceção. MORDIDAS: voltar o
    ``except OSError: continue`` apaga a linha do diário; voltar o ``try/except ValueError`` do
    byte faz a catraca ``remendos-de-sintoma`` contar de novo.
    """

    def test_o_arquivo_que_nao_abre_vai_ao_diario_e_o_outro_layout_entra(
            self, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from structlog.testing import capture_logs

        pasta = tmp_path / "jogo"
        pasta.mkdir()
        (pasta / "controller_ps5.vdf").write_text(_vdf(A_POR_B), encoding="utf-8")
        (pasta / "controller_xboxone.vdf").write_text(
            _vdf(_entrada("button_x", "Y"), modo_do_giro=""), encoding="utf-8")
        abrir = open

        def abre(arquivo: Any, *a: Any, **k: Any) -> Any:
            if pathlib.Path(arquivo).name == "controller_ps5.vdf":
                raise PermissionError(13, "Permissão negada")
            return abrir(arquivo, *a, **k)

        monkeypatch.setattr(lop, "open", abre, raising=False)
        with capture_logs() as linhas:
            layout = lop.layout_do_jogo_na_steam(pasta)
        assert not layout.vazio and layout.remapeamento.get("square") == "triangle"
        achada = [x for x in linhas if x["event"] == "layout_de_fora_arquivo_nao_abriu"]
        assert len(achada) == 1
        assert achada[0]["arquivo"] == "controller_ps5.vdf"
        assert achada[0]["erro"] == "Permissão negada" and achada[0]["log_level"] == "warning"

    @pytest.mark.parametrize(("texto", "esperado"), [
        ("0", 0), (" 12 ", 12), ("255", 255), ("256", None), ("-1", None), ("", None),
        ("abc", None), ("1.5", None), ("٣", None)])
    def test_o_byte_da_luz_nasce_sem_excecao(self, texto: str, esperado: int | None) -> None:
        assert lop._byte(texto) == esperado

    def test_a_catraca_nao_conta_remendo_no_layout(self) -> None:
        import importlib.util

        raiz = pathlib.Path(__file__).resolve().parents[2]
        espec = importlib.util.spec_from_file_location(
            "check_a_origem_do_layout", raiz / "scripts" / "check_a_origem.py")
        assert espec is not None and espec.loader is not None
        regua = importlib.util.module_from_spec(espec)
        espec.loader.exec_module(regua)
        fonte = (raiz / "src/hefesto_dualsense4unix/integrations/layout_de_outro_programa.py")
        achados = [a for a in regua.remendos(fonte.read_text(encoding="utf-8"))
                   if a[1] == "except-que-so-engole"]
        assert achados == []
